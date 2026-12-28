# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Source preflight, read-only plan and build record for Windows builds.

``check`` reads Git state and version files and runs the offline repository checks. It
installs nothing, fetches nothing and writes nothing to the repository. Its modes are
``unsigned`` (warns about source problems) and ``release``, used for every signed build
(refuses them and also checks the candidate tag and the changelog).

``plan`` adds what the release gate would do to the same decisions, and writes nothing.

``record`` reads the source again after a build. Only if nothing changed and the
artifacts agree does it write one JSON record beside them.

Exit codes: 0 ready, 1 blocked, 2 unable to determine.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import importlib.util
import json
import os
import platform
import re
import stat
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from validate_version_governance import read_version_constant

ROOT = Path(__file__).resolve().parents[1]
READY, BLOCKED, UNKNOWN = 0, 1, 2
MODES = ("unsigned", "release")
# Folders whose files can end up in the frozen executable or the release ZIP.
BUNDLED_ROOTS = ("core", "tgc", "license")
EVIDENCE_PREFIX = "PREFLIGHT-EVIDENCE="
BUILD_LOCK = "requirements-windows.lock.txt"
GATE_INPUTS = (
    "BUS-Core.spec",
    BUILD_LOCK,
    "requirements-test-windows.lock.txt",
    "scripts/build_core.ps1",
    "scripts/release_distribution.py",
    "scripts/smoke_isolated.ps1",
    "scripts/verify_release_artifact.py",
)
# Only the names of these are ever printed.
BUILD_VARIABLES = (
    "BUS_DB", "BUS_DEV", "BUS_UI_DIR", "BUSCORE_HOME", "BUSCORE_VERSION_FILE",
    "PIP_CONFIG_FILE", "PIP_EXTRA_INDEX_URL", "PIP_INDEX_URL", "PIP_NO_INDEX",
    "PYTHONHOME", "PYTHONPATH",
)
NUMBER = r"(0|[1-9][0-9]*)"
VERSION_RE = re.compile(rf"{NUMBER}\.{NUMBER}\.{NUMBER}")
TAG_RE = re.compile(rf"v{VERSION_RE.pattern}")
# A leading letter, digit or underscore keeps a Git option out of an explicit base.
REVISION_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._/~^-]*")
# Variables that would point Git at a different repository or history.
REPOSITORY_VARIABLES = {
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_COMMON_DIR",
    "GIT_DIR",
    "GIT_GRAFT_FILE",
    "GIT_INDEX_FILE",
    "GIT_NAMESPACE",
    "GIT_OBJECT_DIRECTORY",
    "GIT_REPLACE_REF_BASE",
    "GIT_SHALLOW_FILE",
    "GIT_WORK_TREE",
}
# Name, script, arguments. All are offline and write nothing.
REPOSITORY_CHECKS = (
    ("Version governance", "validate_version_governance.py", ()),
    ("Version mirrors", "sync_version.py", ("check",)),
    ("Dependency locks", "refresh_locks.py", ("check",)),
)


class Unreadable(Exception):
    """The evidence cannot be established."""


class Refused(Exception):
    """The evidence is clear and the answer is no."""


def child_environment() -> dict[str, str]:
    """Environment for Git and the check scripts: no writes, fetches or replaced history."""
    env = {k: v for k, v in os.environ.items() if k.upper() not in REPOSITORY_VARIABLES}
    env.update(
        GIT_NO_LAZY_FETCH="1",
        GIT_NO_REPLACE_OBJECTS="1",
        GIT_OPTIONAL_LOCKS="0",
        GIT_TERMINAL_PROMPT="0",
        PYTHONDONTWRITEBYTECODE="1",
    )
    count = env.get("GIT_CONFIG_COUNT", "")
    index = int(count) if count.isdigit() else 0
    for key, value in (
        ("core.fsmonitor", "false"),
        # git diff rewrites a stale index even when optional locks are off.
        ("diff.autoRefreshIndex", "false"),
        ("core.untrackedCache", "false"),
        ("core.warnAmbiguousRefs", "true"),
    ):
        env[f"GIT_CONFIG_KEY_{index}"] = key
        env[f"GIT_CONFIG_VALUE_{index}"] = value
        index += 1
    env["GIT_CONFIG_COUNT"] = str(index)
    return env


def git(root: Path, *args: str, ok: tuple[int, ...] = (0,)) -> subprocess.CompletedProcess[bytes]:
    try:
        result = subprocess.run(
            ["git", *args], cwd=root, env=child_environment(), capture_output=True, check=False
        )
    except OSError as exc:
        raise Unreadable(f"git could not be run ({type(exc).__name__})") from exc
    if result.returncode not in ok:
        lines = result.stderr.decode("utf-8", "replace").strip().splitlines()
        raise Unreadable(f"git {args[0]} failed: {lines[0] if lines else result.returncode}")
    return result


def _text(data: bytes) -> str:
    return data.decode("utf-8", "surrogateescape")


def _records(data: bytes) -> list[str]:
    return [_text(record) for record in data.split(b"\0") if record]


def _one(root: Path, *args: str) -> str:
    return _text(git(root, *args).stdout).strip()


def _digest(path: Path) -> str:
    try:
        if path.is_dir():
            return "directory"
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except FileNotFoundError:
        return "missing"
    except OSError:
        return "unreadable"


def _is_python_cache(relative: str) -> bool:
    path = PurePosixPath(relative)
    return path.parent.name == "__pycache__" and path.suffix in (".pyc", ".pyo")


def read_source(root: Path) -> dict[str, object]:
    """Commit, tree and everything in the working tree that they do not describe."""
    top = _one(root, "rev-parse", "--show-toplevel")
    try:
        same = os.path.samefile(top, root)
    except OSError:
        same = False
    if not same:
        raise Unreadable("this folder is not the root of its own Git working tree")

    head = _one(root, "rev-parse", "--verify", "HEAD^{commit}")
    tree = _one(root, "rev-parse", "--verify", "HEAD^{tree}")
    status = git(
        root, "status", "--porcelain=v1", "-z", "--untracked-files=all",
        "--ignore-submodules=none", "--no-renames",
    )
    changed = [[record[:2], record[3:]] for record in _records(status.stdout)]
    listed = git(root, "ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--", *BUNDLED_ROOTS)
    ignored = [path for path in _records(listed.stdout) if not _is_python_cache(path)]
    # A lower-case tag means assume-unchanged and S means skip-worktree. Status trusts both.
    hidden = [
        record[2:]
        for record in _records(git(root, "ls-files", "-v", "-z").stdout)
        if record[0].islower() or record[0] == "S"
    ]
    paths = sorted({path for _, path in changed} | set(ignored) | set(hidden))
    return {
        "head": head,
        "tree": tree,
        "changed": changed,
        "ignored": ignored,
        "hidden": hidden,
        "digests": {path: _digest(root / path) for path in paths},
    }


def history_problems(root: Path) -> list[str]:
    problems = []
    if _one(root, "rev-parse", "--is-shallow-repository") != "false":
        problems.append("The repository is shallow. Fetch the full history as a separate step.")
    grafts = root / _one(root, "rev-parse", "--git-path", "info/grafts")
    if grafts.is_file() and grafts.stat().st_size:
        problems.append("The repository has grafts, so its history cannot be verified.")
    return problems


def _commit(root: Path, revision: str) -> str:
    result = git(
        root, "rev-parse", "--verify", "--end-of-options", f"{revision}^{{commit}}", ok=(0, 128)
    )
    if result.returncode:
        raise Refused(f"'{revision}' does not resolve to a commit.")
    if b"ambiguous" in result.stderr:
        raise Refused(f"'{revision}' is ambiguous. Use a full ref name or commit ID.")
    return _text(result.stdout).strip()


def _tags(root: Path) -> list[str]:
    refs = git(root, "for-each-ref", "--format=%(refname)", "refs/tags").stdout
    return [line.removeprefix("refs/tags/") for line in _text(refs).splitlines()]


def choose_trace_base(root: Path, version: str, head: str, explicit: str | None) -> tuple[str, str]:
    """The ref and commit the change trace compares against. Never falls back to none."""
    if explicit is None:
        current = tuple(int(part) for part in version.split("."))
        lower = {}
        for name in _tags(root):
            match = TAG_RE.fullmatch(name)
            if match and tuple(int(part) for part in match.groups()) < current:
                lower[tuple(int(part) for part in match.groups())] = name
        if not lower:
            raise Refused(f"No release tag below {version}. Pass -TraceBase.")
        selected = lower[max(lower)]
        revision, advice = f"refs/tags/{selected}", " Pass -TraceBase."
    else:
        if not REVISION_RE.fullmatch(explicit):
            raise Refused(f"'{explicit}' is not an accepted -TraceBase revision.")
        selected = revision = explicit
        advice = ""

    try:
        commit = _commit(root, revision)
    except Refused as exc:
        raise Refused(f"{exc}{advice}") from exc
    if commit == head:
        raise Refused(f"Trace base '{selected}' is HEAD, so it compares nothing.{advice}")
    if git(root, "merge-base", "--is-ancestor", commit, head, ok=(0, 1)).returncode:
        raise Refused(f"Trace base '{selected}' is not an ancestor of HEAD.{advice}")
    return selected, commit


def changelog_problems(text: str, version: str) -> list[str]:
    sections: list[tuple[str, list[str]]] = []
    for line in text.splitlines():
        if line.startswith("## "):
            sections.append((line[3:].strip(), []))
        elif sections:
            sections[-1][1].append(line)

    problems = []
    numbered = re.compile(rf"\[{re.escape(version)}\](\s.*)?")
    found = sum(1 for heading, _ in sections if numbered.fullmatch(heading))
    if found != 1:
        problems.append(f"CHANGELOG.md needs exactly one [{version}] section, found {found}.")
    for heading, body in sections:
        if heading.lstrip("[").lower().startswith("unreleased") and "".join(body).strip():
            problems.append("CHANGELOG.md still has entries under Unreleased.")
    return problems


def run_script(root: Path, script: str, arguments: tuple[str, ...]) -> tuple[int, str]:
    path = root / "scripts" / script
    if not path.is_file():
        return UNKNOWN, f"scripts/{script} is missing"
    if script == "refresh_locks.py" and importlib.util.find_spec("packaging") is None:
        return UNKNOWN, "this interpreter cannot import 'packaging'. Use a prepared environment"
    result = subprocess.run(
        [sys.executable, "-B", str(path), *arguments],
        cwd=root, env=child_environment(), capture_output=True, check=False,
    )
    output = (result.stdout + result.stderr).decode("utf-8", "replace").strip()
    code = result.returncode if result.returncode in (READY, BLOCKED) else UNKNOWN
    return code, output


class Report:
    def __init__(self, mode: str) -> None:
        self.mode = mode
        self.lines: list[str] = []
        self.warnings: list[str] = []
        self.blockers: list[str] = []
        self.unknowns: list[str] = []
        self.evidence: dict[str, object] = {
            "schema": 1,
            "mode": mode,
            "version": None,
            "internal_version": None,
            "source": {"status": "unknown"},
            "trace_base": None,
        }

    def info(self, message: str) -> None:
        self.lines.append(f"[INFO] {message}")

    def problem(self, kind: int, message: str, *, required: bool) -> None:
        if not required:
            tag, target = "WARN", self.warnings
        elif kind == UNKNOWN:
            tag, target = "UNKNOWN", self.unknowns
        else:
            tag, target = "BLOCKED", self.blockers
        target.append(message)
        self.lines.append(f"[{tag}] {message}")

    @property
    def code(self) -> int:
        return BLOCKED if self.blockers else UNKNOWN if self.unknowns else READY


def notice_sources(root: Path, report: Report, *, required: bool) -> None:
    """Show missing or stale third-party notice inputs before anything expensive."""
    code, output = run_script(root, "collect_windows_notices.py", ("--check-sources",))
    for line in output.splitlines():
        if line.startswith("[NOTICES] unconfirmed: "):
            report.problem(BLOCKED, f"Notice evidence not confirmed, {line[23:]}", required=False)
    if code == READY:
        report.info("Third-party notice inputs are present and match. The finished build is still checked.")
    else:
        details = [line for line in output.splitlines() if not line.startswith("[NOTICES] unconfirmed: ")]
        report.problem(code, f"Third-party notice inputs: {' '.join(details)}", required=required)


def _listing(paths: list[str]) -> str:
    shown = ", ".join(paths[:10])
    return shown if len(paths) <= 10 else f"{shown} and {len(paths) - 10} more"


def evaluate(
    root: Path, mode: str, trace_base: str | None = None, *, run_checks: bool | None = None
) -> Report:
    enforce = mode != "unsigned"
    run_checks = enforce if run_checks is None else run_checks
    required = enforce or trace_base is not None
    report = Report(mode)

    version = None
    try:
        source_text = (root / "core" / "version.py").read_text(encoding="utf-8-sig")
        version = read_version_constant(source_text, "VERSION")
        report.evidence["internal_version"] = read_version_constant(source_text, "INTERNAL_VERSION")
        if not VERSION_RE.fullmatch(version):
            raise ValueError(f"VERSION {version!r} is not X.Y.Z")
        report.evidence["version"] = version
    except (OSError, ValueError) as exc:
        version = None
        report.problem(UNKNOWN, f"core/version.py cannot be read: {exc}", required=enforce or run_checks)

    source = None
    try:
        source = read_source(root)
        history = history_problems(root)
    except Unreadable as exc:
        source, history = None, []
        report.problem(
            UNKNOWN, f"Git evidence is unavailable, so the source is not known to be clean: {exc}.",
            required=enforce,
        )

    if source is not None:
        dirty = bool(source["changed"] or source["ignored"] or source["hidden"])
        report.evidence["source"] = {"status": "dirty" if dirty else "clean", **source}
        report.info(f"Source commit {source['head']}, tree {source['tree']}.")
        if not dirty:
            report.info("Working tree is clean.")
        if source["changed"]:
            paths = [path for _, path in source["changed"]]
            report.problem(
                BLOCKED, f"Staged, modified or untracked: {_listing(paths)}.", required=enforce
            )
        if source["ignored"]:
            report.problem(
                BLOCKED, f"Ignored files inside bundled folders: {_listing(source['ignored'])}.",
                required=enforce,
            )
        if source["hidden"]:
            report.problem(
                BLOCKED, f"Entries hidden from status (assume-unchanged or skip-worktree): "
                f"{_listing(source['hidden'])}.", required=enforce,
            )
        for message in history:
            report.problem(BLOCKED, message, required=enforce)

    if source is not None and version is not None:
        try:
            ref, commit = choose_trace_base(root, version, source["head"], trace_base)
        except Refused as exc:
            report.problem(BLOCKED, str(exc), required=required)
        except Unreadable as exc:
            report.problem(UNKNOWN, f"The trace base cannot be verified: {exc}.", required=required)
        else:
            report.evidence["trace_base"] = {"ref": ref, "commit": commit, "required": required}
            report.info(f"Trace base {ref} is {commit}.")
            code, output = run_script(root, "validate_change_trace.py", ("--base-ref", commit))
            if code == READY:
                report.info(f"Change trace against {ref} passed.")
            else:
                report.problem(code, f"Change trace against {ref} failed: {output}", required=required)
    elif trace_base is not None:
        report.problem(UNKNOWN, "-TraceBase cannot be verified.", required=True)

    notice_sources(root, report, required=enforce)

    if run_checks:
        for name, script, arguments in REPOSITORY_CHECKS:
            code, output = run_script(root, script, arguments)
            if code == READY:
                report.info(f"{name} check passed.")
            else:
                report.problem(code, f"{name} check failed: {output}", required=True)

    if mode == "release" and version is not None:
        if source is not None:
            try:
                name = f"v{version}"
                if name in _tags(root) and _commit(root, f"refs/tags/{name}") != source["head"]:
                    report.problem(
                        BLOCKED, f"Tag {name} already exists at another commit. "
                        "A published version is not reused.", required=True,
                    )
            except (Refused, Unreadable) as exc:
                report.problem(UNKNOWN, f"The candidate tag cannot be checked: {exc}", required=True)
        try:
            changelog = (root / "CHANGELOG.md").read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as exc:
            report.problem(UNKNOWN, f"CHANGELOG.md cannot be read: {exc}", required=True)
        else:
            for message in changelog_problems(changelog, version):
                report.problem(BLOCKED, message, required=True)

    report.evidence["warnings"] = report.warnings
    return report


def _is_redirection(details: os.stat_result) -> bool:
    reparse = getattr(details, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    return stat.S_ISLNK(details.st_mode) or bool(reparse)


def _redirections(folder: Path) -> list[Path]:
    """Links and junctions below a folder, without following any of them."""
    found, pending = [], [folder]
    while pending:
        with os.scandir(pending.pop()) as entries:
            for entry in entries:
                details = entry.stat(follow_symlinks=False)
                if _is_redirection(details):
                    found.append(Path(entry.path))
                elif stat.S_ISDIR(details.st_mode):
                    pending.append(Path(entry.path))
    return found


def plan_outputs(root: Path, report: Report, discard: bool) -> None:
    """What the build would do with build/ and dist/. Only lists them."""
    present = {}
    for name in ("build", "dist", "dist-previous"):
        path = root / name
        try:
            details = os.lstat(path)
        except FileNotFoundError:
            continue
        except OSError as exc:
            report.problem(UNKNOWN, f"{name}/ cannot be examined ({type(exc).__name__}).", required=True)
            continue
        if _is_redirection(details):
            report.problem(BLOCKED, f"{name} is a link or junction. The build would stop.", required=True)
        elif not stat.S_ISDIR(details.st_mode):
            report.problem(BLOCKED, f"{name} is not a directory. The build would stop.", required=True)
        else:
            present[name] = path

    for name in ("build", "dist"):
        if name not in present:
            continue
        try:
            links = _redirections(present[name])
            entries = sorted(os.listdir(present[name]))
        except OSError as exc:
            report.problem(UNKNOWN, f"{name}/ cannot be listed ({type(exc).__name__}).", required=True)
            continue
        if links:
            shown = _listing([link.relative_to(root).as_posix() for link in links])
            report.problem(BLOCKED, f"Link or junction inside {name}/: {shown}.", required=True)
        if name == "build":
            report.info("Output: build/ would be deleted, including earlier launch smoke logs.")
        elif not entries:
            report.info("Output: dist/ is empty.")
        elif discard:
            report.info(f"Output: dist/ would be DELETED (-DiscardPriorOutputs): {_listing(entries)}.")
        else:
            report.info(f"Output: dist/ would be moved to a new dist-previous/<UTC time>/: {_listing(entries)}.")
    if "dist" not in present:
        report.info("Output: there is no dist/ to preserve.")


def plan_stages(release: bool) -> list[str]:
    stages = [
        ("Temporary Python 3.11 environment and hash-locked installs", "package index access"),
        ("Compilation and the full test suite", "test execution"),
        ("Governance, change trace, version mirror and lock checks", None),
        ("Isolated source smoke, which starts the app on loopback", "local app launch"),
        ("Install, output cleanup and PyInstaller build", "build, and preserve or discard of dist/"),
        ("Frozen launch smoke, which runs the built executable", "covered by the build approval"),
    ]
    if release:
        stages += [
            ("Signing", "certificate and timestamp access, for every attempt"),
            ("Signed launch smoke, ZIP and signature verification", "covered by the signing approval"),
        ]
    stages.append(("Build record", None))
    if release:
        stages.append(("Release gate receipt, only after every check passed", None))
    return [
        f"Stage {number}: {name}. Approval: {approval or 'none'}."
        for number, (name, approval) in enumerate(stages, 1)
    ]


@contextlib.contextmanager
def _guarded_git_environment():
    """Apply the child environment to Git calls made by an imported script."""
    saved = dict(os.environ)
    guarded = child_environment()
    try:
        os.environ.clear()
        os.environ.update(guarded)
        yield
    finally:
        os.environ.clear()
        os.environ.update(saved)


def working_tree_trace(root: Path, source: dict) -> tuple[int, str]:
    """The decision validate_change_trace.py makes without a base, from read-only status.

    Running that script would let ``git diff`` rewrite a stale index, so this uses its
    rules on the paths the preflight already listed.
    """
    if source.get("status") == "unknown":
        return UNKNOWN, "Git evidence is unavailable"
    if not (root / "scripts" / "validate_change_trace.py").is_file():
        return UNKNOWN, "scripts/validate_change_trace.py is missing"
    import validate_change_trace as trace

    changed = trace.normalize_paths([path for _, path in source["changed"]])
    if not any(trace.is_control_surface(path) for path in changed):
        return READY, ""
    try:
        with _guarded_git_environment():
            pin_only = trace.is_pin_only_update(None, changed)
            errors, _ = trace.check_revision(None, require_advance=not pin_only)
    except RuntimeError as exc:
        return UNKNOWN, str(exc)
    if not pin_only and "CHANGELOG.md" not in changed:
        errors.insert(0, "CHANGELOG.md must be updated in the same diff.")
    return (BLOCKED, " ".join(errors)) if errors else (READY, "")


def plan(root: Path, release: bool, trace_base: str | None, discard: bool) -> Report:
    """The preflight decisions plus the rest of what the gate would check and do."""
    report = evaluate(root, "release" if release else "unsigned", trace_base, run_checks=True)

    code, output = working_tree_trace(root, report.evidence["source"])
    if code == READY:
        report.info("Working-tree change trace passed.")
    else:
        report.problem(code, f"Working-tree change trace failed: {output}", required=True)
    python = platform.python_version()
    if sys.version_info[:2] != (3, 11):
        report.problem(BLOCKED, f"The gate requires Python 3.11, got {python}.", required=True)
    else:
        report.info(f"Interpreter: Python {python}.")
    for name in GATE_INPUTS:
        if not (root / name).is_file():
            report.problem(BLOCKED, f"Missing gate input: {name}.", required=True)

    set_names = [name for name in BUILD_VARIABLES if name in os.environ]
    report.info(f"Build-related environment variables set (names only): {', '.join(set_names) or 'none'}.")
    plan_outputs(root, report, discard)
    if release and any((root / "dist").glob("*.gate.json")):
        report.info("Output: the earlier release receipt in dist/ would be renamed first.")
    for line in plan_stages(release):
        report.info(line)
    signing = ", the signature" if release else ""
    report.info(
        "Not yet shown, because it needs execution: tests, both launch smokes, the build, "
        f"its version metadata and archive{signing} and the build record."
    )
    report.info("The gate publishes nothing. Tagging, release, mirror, Docker and wiki are separate approvals.")
    return report


def run_plan(root: Path, options: argparse.Namespace) -> int:
    mode = "signed release" if options.release else "unsigned developer"
    print(f"Release plan, {mode} mode. Read-only: nothing is created, installed, launched or contacted.")
    try:
        report = plan(root, options.release, options.trace_base, options.discard_prior_outputs)
    except Exception as exc:  # an unexpected failure must not read as blocked or ready
        print(f"[UNDETERMINED] The plan could not be completed ({type(exc).__name__}: {exc}).")
        return UNKNOWN
    print("\n".join(report.lines))
    if report.code == READY:
        print("[READY] No blocker found. This is readiness to start, not a passed build.")
    elif report.code == BLOCKED:
        print(f"[NOT READY] {len(report.blockers)} blocker(s), {len(report.unknowns)} unknown(s).")
    else:
        print(f"[UNDETERMINED] {len(report.unknowns)} item(s) could not be determined.")
    return report.code


def require_unchanged_source(root: Path, recorded: dict) -> None:
    """Refuse if the source differs from what the preflight saw before the build."""
    before = {key: value for key, value in recorded.items() if key != "status"}
    try:
        now = read_source(root)
    except Unreadable as exc:
        if recorded.get("status") == "unknown":
            return
        raise Unreadable(f"the source cannot be read again: {exc}") from exc
    if recorded.get("status") == "unknown":
        raise Refused("Git evidence appeared during the build.")
    changed = sorted(key for key in {*before, *now} if before.get(key) != now.get(key))
    if changed:
        raise Refused(f"The source changed during the build ({', '.join(changed)}).")


def _artifact(dist: Path, name: str, status: str) -> dict[str, object]:
    path = dist / name
    if Path(name).name != name or not path.is_file():
        raise Refused(f"Artifact is missing: {name}")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return {
        "name": name,
        "bytes": path.stat().st_size,
        "sha256": digest.hexdigest(),
        "signature_status": status,
    }


def describe_artifacts(
    dist: Path, name: str, version: str, signed: bool, statuses: dict[str, str]
) -> list[dict[str, object]]:
    """Hash each artifact and refuse any that disagrees with the kind of build."""
    plain, versioned = f"{name}.exe", f"{name}-{version}.exe"
    # Only a signed build may use the public release name.
    bundle = f"{name}-{version}.zip" if signed else f"{name}-{version}-unsigned.zip"
    if not {plain, versioned} <= set(statuses) <= {plain, versioned, bundle}:
        raise Refused(f"Expected {plain}, {versioned} and optionally {bundle}, got {sorted(statuses)}.")
    found = {item: _artifact(dist, item, status) for item, status in statuses.items()}

    if statuses[plain] == "Valid":
        raise Refused(f"{plain} is the unsigned copy but reports a valid signature.")
    if signed and statuses[versioned] != "Valid":
        raise Refused(f"{versioned} was to be signed but reports '{statuses[versioned]}'.")
    if not signed and statuses[versioned] == "Valid":
        raise Refused(f"{versioned} reports a valid signature in an unsigned build.")
    if not signed and found[plain]["sha256"] != found[versioned]["sha256"]:
        raise Refused(f"{versioned} is not a copy of {plain}.")

    if bundle in found:
        try:
            with zipfile.ZipFile(dist / bundle) as archive:
                packed = hashlib.sha256(archive.read(versioned)).hexdigest()
        except (KeyError, OSError, zipfile.BadZipFile) as exc:
            raise Refused(f"{bundle} cannot be read for {versioned} ({type(exc).__name__}).") from exc
        if packed != found[versioned]["sha256"]:
            raise Refused(f"{bundle} holds a different {versioned}.")
        # A ZIP carries no signature of its own. Record what is inside it.
        found[bundle]["signature_status"] = "NotApplicable"
        found[bundle]["executable"] = {"name": versioned, "signature_status": statuses[versioned]}
    return [found[item] for item in (plain, versioned, bundle) if item in found]


def build_record(
    root: Path, evidence: dict, dist: Path, *, name: str, effective_version: str,
    pyinstaller_version: str, signed: bool, statuses: dict[str, str],
) -> dict[str, object]:
    if signed != (evidence["mode"] != "unsigned"):
        raise Refused("The signing state does not match the preflight mode.")
    source = evidence["source"]
    if signed and source.get("status") != "clean":
        raise Refused("A signed build needs a clean source.")
    require_unchanged_source(root, source)
    base = evidence.get("trace_base")
    return {
        "schema": 1,
        "built_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "mode": evidence["mode"],
        "signed": signed,
        "public_version": evidence["version"],
        "effective_version": effective_version,
        "internal_version": evidence["internal_version"],
        "source": {
            "status": source["status"],
            "commit": source.get("head"),
            "tree": source.get("tree"),
            "changed_paths": [path for _, path in source.get("changed", [])],
            "ignored_bundled_paths": source.get("ignored", []),
            "hidden_paths": source.get("hidden", []),
        },
        "trace_base": {"ref": base["ref"], "commit": base["commit"]} if base else None,
        "dependency_lock": {"file": BUILD_LOCK, "sha256": _digest(root / BUILD_LOCK)},
        "tools": {"python": platform.python_version(), "pyinstaller": pyinstaller_version},
        "artifacts": describe_artifacts(dist, name, effective_version, signed, statuses),
    }


def write_record(path: Path, record: dict[str, object]) -> None:
    """Write through a temporary file, so a failure leaves no partial record."""
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(record, stream, indent=2)
            stream.write("\n")
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def record_build(root: Path, options: argparse.Namespace) -> int:
    dist = Path(options.dist)
    target = dist / f"{options.name}-{options.effective_version}.build.json"
    try:
        evidence = json.loads(Path(options.evidence).read_text(encoding="utf-8-sig"))
        statuses = dict(item.rsplit("=", 1) for item in options.artifact)
        record = build_record(
            root, evidence, dist, name=options.name, effective_version=options.effective_version,
            pyinstaller_version=options.pyinstaller_version, signed=options.signed, statuses=statuses,
        )
        write_record(target, record)
    except Refused as exc:
        print(f"[BLOCKED] {exc} No build record was written.")
        return BLOCKED
    except (Unreadable, OSError, ValueError, KeyError, TypeError) as exc:
        print(f"[UNKNOWN] The build cannot be recorded ({type(exc).__name__}: {exc}). No build record was written.")
        return UNKNOWN
    print(f"[INFO] Build record written: {target.name}")
    return READY


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="release_preflight.py", description="Read-only build source preflight.", allow_abbrev=False
    )
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="check the source before a build", allow_abbrev=False)
    check.add_argument("--mode", choices=MODES, required=True)
    check.add_argument("--trace-base")
    planned = commands.add_parser("plan", help="report what the release gate would do", allow_abbrev=False)
    planned.add_argument("--release", action="store_true")
    planned.add_argument("--discard-prior-outputs", action="store_true")
    planned.add_argument("--trace-base")
    record = commands.add_parser("record", help="record a finished build", allow_abbrev=False)
    for option in ("--evidence", "--dist", "--name", "--effective-version", "--pyinstaller-version"):
        record.add_argument(option, required=True)
    record.add_argument("--signed", action="store_true")
    record.add_argument("--artifact", action="append", required=True, metavar="NAME=STATUS")
    return parser


def main(argv: list[str] | None = None, root: Path | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="backslashreplace")
    options = _parser().parse_args(argv)
    if options.command == "record":
        return record_build(root or ROOT, options)
    if options.command == "plan":
        return run_plan(root or ROOT, options)
    report = evaluate(root or ROOT, options.mode, options.trace_base)
    print("\n".join(report.lines))
    if report.code == READY:
        print(EVIDENCE_PREFIX + json.dumps(report.evidence, separators=(",", ":")))
    else:
        print(f"Source preflight refused this {options.mode} build. Nothing was changed.")
    return report.code


if __name__ == "__main__":
    raise SystemExit(main())
