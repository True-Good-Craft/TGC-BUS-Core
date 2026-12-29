# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath

from validate_version_governance import INTERNAL_RE, read_version_constant


REPO_ROOT = Path(__file__).resolve().parents[1]
EXCLUDED_FILES = {
    "CHANGELOG.md",
    "SOT.md",
    "README.md",
    "01_SYSTEM_MAP.md",
    "02_API_AND_UI_CONTRACT_MAP.md",
    "03_DATA_CONFIG_AND_STATE_MODEL.md",
    "04_SECURITY_TRUST_AND_OPERATIONS.md",
    "05_RELEASE_UPDATE_AND_DEPLOYMENT_FLOW.md",
    "API_CONTRACT.md",
}
DOC_ONLY_ROOTS = {"docs", "license"}
CONTROL_EXTENSIONS = {".py", ".ps1", ".yml", ".yaml", ".toml", ".spec", ".js", ".html", ".css"}
CONTROL_PREFIXES = ("core/", "scripts/", ".github/workflows/")
VERSION_PATH = "core/version.py"

# Pin-only exception (SOT.md section 3). Both lists are closed.
PIN_WORKFLOWS = {".github/workflows/ci.yml", ".github/workflows/governance-guard.yml"}
PIN_PYPROJECT = "pyproject.toml"
USES_PIN_RE = re.compile(
    r"(?P<prefix> *(?:- )?uses: )"
    r"(?P<action>[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+)"
    r"@(?P<sha>[0-9a-f]{40})"
    r"(?P<gap> +# )"
    r"v(?P<version>[0-9]+(?:\.[0-9]+){0,2})"
)
BUILD_PIN_RE = re.compile(r'"([A-Za-z0-9][A-Za-z0-9._-]*)==([0-9]+(?:\.[0-9]+)*)"')
# The only YAML accepted when locating step pins. Anything else is ambiguous.
YAML_LINE_RE = re.compile(r"(?P<indent> *)(?P<dash>- )?(?P<body>\S.*)")
YAML_KEY_RE = re.compile(r"(?P<key>[A-Za-z0-9_.-]+):(?: +(?P<value>.*))?")
YAML_QUOTED = r""""(?:[^"\\]|\\.)*"|'(?:[^']|'')*'"""
YAML_FLOW_ITEM = rf"(?:{YAML_QUOTED}|[A-Za-z0-9_./*-]+)"
YAML_BLOCK_RE = re.compile(r"[|>][+-]?(?: +#.*)?")
YAML_VALUE_RE = re.compile(
    rf"(?:(?:{YAML_QUOTED}|\{{\}}|\[ *(?:{YAML_FLOW_ITEM}(?: *, *{YAML_FLOW_ITEM})* *)?\])(?: +#.*)?"
    r"""|[^\s"'\[\]{}|>&*!%@`#,?:-].*)"""
)


def git(*args: str) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, check=False)


def git_output(*args: str) -> bytes:
    result = git(*args)
    if result.returncode != 0:
        stderr = result.stderr.decode("utf-8", "replace").strip() or "git command failed"
        raise RuntimeError(f"git {' '.join(args)} failed: {stderr}")
    return result.stdout


def run_git(*args: str) -> list[str]:
    output = git_output(*args).decode("utf-8", "replace")
    return [line.strip() for line in output.splitlines() if line.strip()]


def normalize_paths(paths: list[str]) -> list[str]:
    normalized = set()
    for path in paths:
        candidate = path.replace("\\", "/")
        if candidate.startswith("./"):
            candidate = candidate[2:]
        if candidate:
            normalized.add(candidate)
    return sorted(normalized)


def resolve_merge_base(base_ref: str) -> str:
    try:
        commit = run_git("rev-parse", "--verify", f"{base_ref}^{{commit}}")[0]
    except RuntimeError as exc:
        raise RuntimeError(f"invalid base ref {base_ref!r}. {exc}") from exc
    result = git("merge-base", commit, "HEAD")
    if result.returncode == 1:
        raise RuntimeError(f"no merge base between {base_ref!r} and HEAD.")
    if result.returncode != 0:
        stderr = result.stderr.decode("utf-8", "replace").strip()
        raise RuntimeError(f"git merge-base failed: {stderr}")
    return result.stdout.decode("ascii").strip()


def collect_changed_files(merge_base: str | None) -> list[str]:
    # --no-renames lists both the old and the new path of a move.
    if merge_base:
        return normalize_paths(
            run_git("diff", "--no-renames", "--name-only", merge_base, "HEAD", "--")
        )

    changed = set(run_git("diff", "--no-renames", "--name-only", "HEAD", "--"))
    changed.update(run_git("ls-files", "--others", "--exclude-standard"))
    return normalize_paths(list(changed))


def read_committed_version_file(revision: str) -> str:
    # ls-tree establishes absence, so a failed read is never reported as a missing file.
    if not run_git("ls-tree", revision, "--", VERSION_PATH):
        raise ValueError(f"{VERSION_PATH} does not exist.")
    try:
        return git_output("cat-file", "blob", f"{revision}:{VERSION_PATH}").decode("utf-8-sig")
    except (RuntimeError, UnicodeDecodeError) as exc:
        raise ValueError(f"{VERSION_PATH} is unreadable. {exc}") from exc


def read_worktree_version_file() -> str:
    try:
        return (REPO_ROOT / VERSION_PATH).read_text(encoding="utf-8-sig")
    except FileNotFoundError as exc:
        raise ValueError(f"{VERSION_PATH} does not exist.") from exc
    except (OSError, UnicodeDecodeError) as exc:
        raise ValueError(f"{VERSION_PATH} is unreadable ({type(exc).__name__}).") from exc


def parse_revision(source: str) -> tuple[str, tuple[int, ...]]:
    value = read_version_constant(source, "INTERNAL_VERSION")
    if not INTERNAL_RE.fullmatch(value):
        raise ValueError(f"INTERNAL_VERSION must be X.Y.Z.R, found {value!r}.")
    return value, tuple(int(part) for part in value.split("."))


def step_pin_lines(lines: list[str]) -> set[int] | None:
    """Return the indexes of ``uses:`` lines that belong to a job step.

    Returns None when any line falls outside the small YAML subset read here, such as
    a string or flow collection continued onto another line, an anchor or a tab.
    """
    found: set[int] = set()
    stack: list[tuple[int, str, bool]] = []  # column, key or "-", has an inline value
    block_column: int | None = None
    for index, line in enumerate(lines):
        indent = len(line) - len(line.lstrip(" "))
        if block_column is not None:
            if not line.strip() or indent > block_column:
                continue
            block_column = None
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = YAML_LINE_RE.fullmatch(line.rstrip(" "))
        if not match:
            return None
        dash, body = match["dash"], match["body"]
        while stack and (
            stack[-1][0] > indent
            or (stack[-1][0] == indent and (not dash or stack[-1][1] == "-"))
        ):
            stack.pop()
        if stack and stack[-1][2]:
            return None
        column = indent
        if dash:
            stack.append((indent, "-", False))
            column += len(dash)
        entry = YAML_KEY_RE.fullmatch(body)
        if not entry:
            if not dash or not YAML_VALUE_RE.fullmatch(body):
                return None
            stack[-1] = (indent, "-", True)
            continue
        value = entry["value"] or ""
        if value.startswith("#"):
            value = ""
        if YAML_BLOCK_RE.fullmatch(value):
            block_column = column
        elif value and not YAML_VALUE_RE.fullmatch(value):
            return None
        stack.append((column, entry["key"], bool(value)))
        names = [name for _, name, _ in stack]
        if (
            len(names) == 5
            and (names[0], names[2], names[3], names[4]) == ("jobs", "steps", "-", "uses")
            and names[1] != "-"
            and stack[0][0] == 0
            and column == stack[3][0] + 2
        ):
            found.add(index)
    return found


def advances_within_major(before: str, after: str) -> bool:
    old = [int(part) for part in before.split(".")]
    new = [int(part) for part in after.split(".")]
    width = max(len(old), len(new))
    old += [0] * (width - len(old))
    new += [0] * (width - len(new))
    return old[0] == new[0] and new > old


def is_workflow_pin_update(before: str, after: str) -> bool:
    old, new = before.split("\n"), after.split("\n")
    if len(old) != len(new):
        return False
    old_steps, new_steps = step_pin_lines(old), step_pin_lines(new)
    if old_steps is None or new_steps is None:
        return False
    changed = [index for index in range(len(old)) if old[index] != new[index]]
    for index in changed:
        was, now = USES_PIN_RE.fullmatch(old[index]), USES_PIN_RE.fullmatch(new[index])
        if not (was and now and index in old_steps and index in new_steps):
            return False
        if was.group("prefix", "action", "gap") != now.group("prefix", "action", "gap"):
            return False
        if was["sha"] == now["sha"] or was["version"].count(".") != now["version"].count("."):
            return False
        if not advances_within_major(was["version"], now["version"]):
            return False
    return bool(changed)


def is_build_pin_update(before: str, after: str) -> bool:
    try:
        import tomllib  # Python 3.11+. Without it the change follows normal governance.
    except ImportError:
        return False

    old, new = before.split("\n"), after.split("\n")
    if len(old) != len(new):
        return False
    changed = [(was, now) for was, now in zip(old, new) if was != now]
    if len(changed) != 1:
        return False
    was, now = changed[0]
    if not was.startswith("requires = [") or (
        BUILD_PIN_RE.sub(r'"\1=="', was) != BUILD_PIN_RE.sub(r'"\1=="', now)
    ):
        return False

    # The parsed documents prove the line is [build-system] requires and nothing else moved.
    old_pins, new_pins = BUILD_PIN_RE.findall(was), BUILD_PIN_RE.findall(now)
    try:
        old_doc, new_doc = tomllib.loads(before), tomllib.loads(after)
        old_requires = old_doc["build-system"].pop("requires")
        new_requires = new_doc["build-system"].pop("requires")
    except (ValueError, KeyError, TypeError, AttributeError):
        return False
    return (
        old_doc == new_doc
        and old_requires == [f"{name}=={version}" for name, version in old_pins]
        and new_requires == [f"{name}=={version}" for name, version in new_pins]
        and all(
            old_version == new_version or advances_within_major(old_version, new_version)
            for (_, old_version), (_, new_version) in zip(old_pins, new_pins)
        )
    )


def is_pin_only_update(merge_base: str | None, changed_files: list[str]) -> bool:
    """True when every changed path is an in-place edit of eligible version pins."""
    if not set(changed_files) <= PIN_WORKFLOWS | {PIN_PYPROJECT}:
        return False
    revisions = (merge_base, "HEAD") if merge_base else ("HEAD",)
    modified = set()
    for line in run_git("diff", "--no-renames", "--raw", *revisions, "--"):
        fields, path = line.split("\t", 1)
        old_mode, new_mode, _, _, status = fields.lstrip(":").split()
        if (old_mode, new_mode, status) == ("100644", "100644", "M"):
            modified.add(path)
    if modified != set(changed_files):
        return False

    for path in changed_files:
        try:
            old = git_output("cat-file", "blob", f"{revisions[0]}:{path}")
            if merge_base:
                new = git_output("cat-file", "blob", f"HEAD:{path}")
            else:
                new = (REPO_ROOT / path).read_bytes()
                if b"\r" not in old:  # a CRLF checkout of an LF blob is not a change
                    new = new.replace(b"\r\n", b"\n")
            before, after = old.decode("utf-8"), new.decode("utf-8")
        except (OSError, UnicodeDecodeError):
            return False
        # Rejects tabs, carriage returns, a byte order mark and unusual line separators.
        if not all(char == "\n" or char.isprintable() for char in before + after):
            return False
        check = is_build_pin_update if path == PIN_PYPROJECT else is_workflow_pin_update
        if not check(before, after):
            return False
    return True


def check_revision(
    merge_base: str | None, *, require_advance: bool = True
) -> tuple[list[str], str]:
    """Require a valid candidate revision greater than the baseline revision.

    A pin-only update keeps the validity checks and passes ``require_advance=False``.
    Returns the errors and, when there are none, a "before to after" summary.
    """
    errors: list[str] = []
    before = after = None
    before_label = f"merge base {merge_base[:12]}" if merge_base else "HEAD"
    after_label = "HEAD" if merge_base else "working tree"

    try:
        before = parse_revision(read_committed_version_file(merge_base or "HEAD"))
    except ValueError as exc:
        errors.append(
            f"Baseline ({before_label}): {exc} A baseline without a readable revision "
            "needs an explicit owner exception."
        )

    try:
        source = (
            read_committed_version_file("HEAD") if merge_base else read_worktree_version_file()
        )
        after = parse_revision(source)
        version = read_version_constant(source, "VERSION")
        if after[0].rsplit(".", 1)[0] != version:
            errors.append(
                f"Candidate ({after_label}): INTERNAL_VERSION must be {version}.R "
                f"to match VERSION, found {after[0]!r}."
            )
    except ValueError as exc:
        errors.append(f"Candidate ({after_label}): {exc}")

    if require_advance and before and after and after[1] <= before[1]:
        errors.append(
            f"INTERNAL_VERSION must be greater than {before[0]} ({before_label}), "
            f"found {after[0]} ({after_label})."
        )
    summary = f"{before[0]} to {after[0]}" if before and after and not errors else ""
    return errors, summary


def is_doc_only(path: str) -> bool:
    if path in EXCLUDED_FILES:
        return True
    parts = PurePosixPath(path).parts
    return bool(parts) and parts[0] in DOC_ONLY_ROOTS


def is_control_surface(path: str) -> bool:
    if is_doc_only(path):
        return False
    if path == "launcher.py":
        return True
    if path.startswith(CONTROL_PREFIXES):
        return True
    return PurePosixPath(path).suffix.lower() in CONTROL_EXTENSIONS


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Enforce changelog/version traceability for control-surface changes."
    )
    parser.add_argument(
        "--base-ref",
        help="Optional git base ref or commit. When provided, validates the diff from base-ref to HEAD.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        merge_base = resolve_merge_base(args.base_ref) if args.base_ref else None
        changed_files = collect_changed_files(merge_base)
        control_files = [path for path in changed_files if is_control_surface(path)]
        if not control_files:
            scope = f" relative to {args.base_ref}...HEAD" if args.base_ref else " relative to HEAD"
            print(f"No code/control-surface changes detected{scope}.")
            return 0
        pin_only = is_pin_only_update(merge_base, changed_files)
        errors, summary = check_revision(merge_base, require_advance=not pin_only)
    except RuntimeError as exc:
        print(f"Change-trace validation failed: {exc}", file=sys.stderr)
        return 1

    if not pin_only and "CHANGELOG.md" not in changed_files:
        errors.insert(0, "CHANGELOG.md must be updated in the same diff.")

    if errors:
        print("Version governance violation.", file=sys.stderr)
        print("Code/control surfaces changed:", file=sys.stderr)
        for path in control_files:
            print(f"- {path}", file=sys.stderr)
        print("This repository requires traceability for meaningful repo changes:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    if pin_only:
        print(
            "Change-trace validation passed: pin-only update of "
            f"{', '.join(control_files)}. CHANGELOG.md and an INTERNAL_VERSION "
            "advance are not required."
        )
        return 0

    print(
        "Change-trace validation passed: CHANGELOG.md is updated and "
        f"INTERNAL_VERSION advances from {summary}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())