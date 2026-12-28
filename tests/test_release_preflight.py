# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Source preflight against disposable Git repositories.

Every fixture is a copy of the files the checks read, committed under ``tmp_path``,
except that notice texts for code inside the Python runtime are synthetic placeholders
for the interpreter running the tests.
Wrapper cases run copies of the build scripts with a stand-in interpreter that
passes only the preflight to real Python. Nothing is built, installed or fetched.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime
from pathlib import Path

import pytest

# The scripts import each other by module name, as they do when run directly.
SCRIPT_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))
try:
    import release_preflight
    from validate_version_governance import read_version_constant
finally:
    sys.path.remove(str(SCRIPT_DIR))

pytestmark = pytest.mark.integration

REPO_ROOT = Path(__file__).resolve().parents[1]
WINDOWS_ONLY = pytest.mark.skipif(sys.platform != "win32", reason="runs Windows PowerShell")
VERSION = read_version_constant((REPO_ROOT / "core" / "version.py").read_text(encoding="utf-8"), "VERSION")
BASE_TAG = "v0.9.0"
COPIED = (
    "pyproject.toml",
    "SOT.md",
    "core/ui/shell.html",
    "scripts/_win_version_info.txt",
    "scripts/release_preflight.py",
    "scripts/release_distribution.py",
    "scripts/validate_change_trace.py",
    "scripts/validate_version_governance.py",
    "scripts/sync_version.py",
    "scripts/refresh_locks.py",
    "scripts/collect_windows_notices.py",
    "scripts/windows_notice_sources.json",
    *sorted(
        path.relative_to(REPO_ROOT).as_posix()
        for path in (REPO_ROOT / "scripts" / "notice_sources").rglob("*") if path.is_file()
    ),
    *sorted(path.name for path in REPO_ROOT.glob("requirements*.txt")),
)
UNRELEASED = "# Changelog\n\n## [Unreleased]\n\n"
RELEASED = f"## [{VERSION}] - 2027-01-01\n- Release entry.\n"


def _version_py(revision: int) -> str:
    return f'VERSION = "{VERSION}"\nINTERNAL_VERSION = "{VERSION}.{revision}"\n'


SYNTHETIC_ORIGIN = "synthetic test fixture, not upstream evidence"


def _notice_sources(root: Path) -> dict:
    return json.loads((root / "scripts" / "windows_notice_sources.json").read_text(encoding="utf-8"))


def _write_notice_sources(root: Path, sources: dict) -> None:
    (root / "scripts" / "windows_notice_sources.json").write_bytes(
        (json.dumps(sources, indent=2) + "\n").encode("utf-8")
    )


def _runtime_rules(sources: dict) -> list[dict]:
    """Rules whose supplied texts must name the version of the interpreter."""
    return [rule for rule in sources["components"]
            if (rule.get("files") or rule.get("tool")) and not rule.get("cpython_marker")]


def _synthetic_runtime_notices(root: Path, python_version: str) -> None:
    """Give a disposable repository runtime notice inputs for one interpreter version.

    The tracked texts for code inside the Python runtime were supplied for the Windows
    build interpreter, and the preflight refuses them under any other. The copy gets
    placeholders that say what they are, and loses the tracked texts, so none is
    presented as evidence for another runtime. Texts for locked wheels follow the
    lock, not the interpreter, and stay as tracked. UPX is included so that a host
    with UPX installed gets the same result as one without.
    """
    scripts = root / "scripts"
    sources = _notice_sources(root)
    runtime = _runtime_rules(sources)
    wheel_paths = {item["path"] for rule in sources["components"] if rule not in runtime
                   for item in rule.get("supplied", [])}
    for path in {item["path"] for rule in runtime for item in rule.get("supplied", [])} - wheel_paths:
        (scripts / path).unlink()
    for rule in runtime:
        relative = f"notice_sources/{rule['id']}/SYNTHETIC-TEST-FIXTURE.txt"
        data = (f"SYNTHETIC TEST FIXTURE. Not a licence or notice text.\n"
                f"component: {rule['id']}\ninterpreter: {python_version}\n").encode("utf-8")
        (scripts / relative).parent.mkdir(parents=True, exist_ok=True)
        (scripts / relative).write_bytes(data)
        rule["supplied"] = [{
            "path": relative, "label": f"{rule['id']}__SYNTHETIC-TEST-FIXTURE.txt",
            "sha256": hashlib.sha256(data).hexdigest(), "for_version": python_version,
            "origin": SYNTHETIC_ORIGIN,
        }]
    _write_notice_sources(root, sources)


class Repo:
    """A base commit tagged ``BASE_TAG`` and a releasable candidate at HEAD."""

    def __init__(self, holder: Path) -> None:
        self.holder = holder
        self.root = holder / "repo"
        self.env = {
            key: value for key, value in os.environ.items()
            if not key.upper().startswith("GIT_")
            and key.upper() not in {"BUS_DB", "BUSCORE_HOME", "BUS_UI_DIR", "BUS_DEV", "PSMODULEPATH"}
        }
        (holder / "gitconfig").write_text("", encoding="utf-8")
        self.env.update(
            GIT_CONFIG_GLOBAL=str(holder / "gitconfig"),
            GIT_CONFIG_NOSYSTEM="1",
            GIT_CEILING_DIRECTORIES=str(holder),
            HOME=str(holder),
            PYTHONDONTWRITEBYTECODE="1",
        )

    def create(self, python_version: str | None = None) -> "Repo":
        self.root.mkdir()
        self.git("init", "-q")
        self.git("symbolic-ref", "HEAD", "refs/heads/main")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("config", "core.autocrlf", "false")
        for name in COPIED:
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(REPO_ROOT / name, self.root / name)
        _synthetic_runtime_notices(self.root, python_version or platform.python_version())
        self.write(".gitignore", "__pycache__/\n*.pyc\n*.log\n.env\ndist/\nbuild/\ndist-previous/\npublication/\n")
        self.write("core/version.py", _version_py(1))
        self.write("core/app.py", "VALUE = 1\n")
        self.write("tgc/settings.py", "VALUE = 1\n")
        self.write("license/LICENSE", "text\n")
        self.write("CHANGELOG.md", UNRELEASED)
        self.commit("base")
        self.git("tag", BASE_TAG)
        self.write("core/version.py", _version_py(2))
        self.write("core/app.py", "VALUE = 2\n")
        self.write("CHANGELOG.md", UNRELEASED + RELEASED)
        self.commit("candidate")
        return self

    def git(self, *args: str) -> str:
        result = subprocess.run(
            ["git", *args], cwd=self.root, env=self.env, capture_output=True, text=True, check=True
        )
        return result.stdout.strip()

    def write(self, relative: str, text: str) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
        return path

    def commit(self, message: str) -> str:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")

    def bump(self, revision: int, entry: str = RELEASED + "- More.\n") -> None:
        self.write("core/version.py", _version_py(revision))
        self.write("CHANGELOG.md", UNRELEASED + entry)

    def preflight(self, mode: str, *extra: str) -> tuple[int, str, dict | None]:
        result = subprocess.run(
            [sys.executable, "-B", str(self.root / "scripts" / "release_preflight.py"),
             "check", "--mode", mode, *extra],
            cwd=self.holder, env=self.env, capture_output=True, text=True, errors="replace", timeout=90,
        )
        evidence = None
        for line in result.stdout.splitlines():
            if line.startswith("PREFLIGHT-EVIDENCE="):
                evidence = json.loads(line.split("=", 1)[1])
        return result.returncode, result.stdout + result.stderr, evidence


@pytest.fixture(scope="module")
def template(tmp_path_factory) -> Path:
    holder = tmp_path_factory.mktemp("preflight-template")
    return Repo(holder).create().root


@pytest.fixture
def repo(tmp_path, template) -> Repo:
    fixture = Repo(tmp_path)
    shutil.copytree(template, fixture.root)
    return fixture


def test_a_clean_release_candidate_is_ready(repo):
    code, output, evidence = repo.preflight("release")

    assert code == 0, output
    assert evidence["source"]["status"] == "clean"
    assert evidence["source"]["head"] == repo.git("rev-parse", "HEAD")
    assert evidence["source"]["tree"] == repo.git("rev-parse", "HEAD^{tree}")
    assert evidence["trace_base"] == {
        "ref": BASE_TAG, "commit": repo.git("rev-parse", BASE_TAG), "required": True
    }
    assert (evidence["version"], evidence["internal_version"]) == (VERSION, f"{VERSION}.2")


def _modified(repo):
    repo.write("core/app.py", "VALUE = 3\n")


def _staged(repo):
    repo.write("core/app.py", "VALUE = 3\n")
    repo.git("add", "core/app.py")


def _untracked(repo):
    repo.write("notes.txt", "x\n")


def _ignored_bundled(repo):
    repo.write("core/ui/debug.log", "x\n")


def _sourceless_bytecode(repo):
    repo.write("tgc/extra.pyc", "x")


def _assume_unchanged(repo):
    repo.git("update-index", "--assume-unchanged", "core/app.py")
    repo.write("core/app.py", "VALUE = 3\n")


def _skip_worktree(repo):
    repo.git("update-index", "--skip-worktree", "core/app.py")


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (_modified, "Staged, modified or untracked: core/app.py"),
        (_staged, "Staged, modified or untracked: core/app.py"),
        (_untracked, "Staged, modified or untracked: notes.txt"),
        (_ignored_bundled, "Ignored files inside bundled folders: core/ui/debug.log"),
        (_sourceless_bytecode, "Ignored files inside bundled folders: tgc/extra.pyc"),
        (_assume_unchanged, "hidden from status"),
        (_skip_worktree, "hidden from status"),
    ],
)
def test_signed_builds_refuse_a_dirty_source_and_unsigned_records_it(repo, change, message):
    change(repo)

    code, output, evidence = repo.preflight("release")
    assert code == 1 and message in output and evidence is None, output

    code, output, evidence = repo.preflight("unsigned")
    assert code == 0, output
    assert f"[WARN] " in output and message in output
    assert evidence["source"]["status"] == "dirty"


def test_python_caches_in_bundled_folders_are_allowed(repo):
    repo.write("core/__pycache__/app.cpython-311.pyc", "x")

    code, output, evidence = repo.preflight("release")

    assert code == 0 and evidence["source"]["status"] == "clean", output


def test_missing_git_evidence_is_never_reported_as_clean(repo):
    (repo.root / ".git").rename(repo.holder / "moved-git")

    code, output, evidence = repo.preflight("release")
    assert code == 2 and "Git evidence is unavailable" in output and evidence is None, output

    code, output, evidence = repo.preflight("unsigned")
    assert code == 0, output
    assert evidence["source"] == {"status": "unknown"} and "Working tree is clean" not in output


def test_a_shallow_history_is_refused(repo):
    head = repo.git("rev-parse", "HEAD")
    (repo.root / ".git" / "shallow").write_text(head + "\n", encoding="ascii")

    code, output, _ = repo.preflight("release")

    assert code == 1 and "shallow" in output, output


def test_no_lower_tag_needs_an_explicit_base(repo):
    base = repo.git("rev-parse", BASE_TAG)
    repo.git("tag", "-d", BASE_TAG)

    code, output, _ = repo.preflight("release")
    assert code == 1 and "Pass -TraceBase" in output, output

    code, output, evidence = repo.preflight("release", f"--trace-base={base}")
    assert code == 0 and evidence["trace_base"] == {"ref": base, "commit": base, "required": True}, output


def test_the_highest_lower_stable_tag_is_chosen_numerically(repo):
    # v0.10.0 is above v0.9.0 numerically and below it as text.
    repo.git("tag", "v0.10.0", BASE_TAG)
    repo.git("tag", "-a", "-m", "annotated", "v0.11.0", BASE_TAG)
    repo.git("tag", "v0.99.0-rc1", "HEAD")
    repo.git("tag", "v999.0.0", "HEAD")

    code, output, evidence = repo.preflight("release")

    assert code == 0, output
    assert evidence["trace_base"]["ref"] == "v0.11.0"
    assert evidence["trace_base"]["commit"] == repo.git("rev-parse", f"{BASE_TAG}^{{commit}}")


def _unrelated_commit(repo) -> str:
    return repo.git("commit-tree", "-m", "unrelated", repo.git("rev-parse", "HEAD^{tree}"))


def test_an_unrelated_highest_tag_does_not_fall_back(repo):
    repo.git("tag", "v0.9.5", _unrelated_commit(repo))

    code, output, _ = repo.preflight("release")

    assert code == 1 and "'v0.9.5' is not an ancestor of HEAD. Pass -TraceBase." in output, output


def test_a_base_tag_at_head_compares_nothing(repo):
    repo.git("tag", "v0.9.5", "HEAD")

    code, output, _ = repo.preflight("release")

    assert code == 1 and "compares nothing" in output, output


@pytest.mark.parametrize(
    "explicit",
    ["HEAD", "main", "", "--upload-pack=x", "-h", "no-such-ref", "HEAD..main", "@{-1}", "unrelated"],
)
def test_an_unsafe_explicit_base_is_refused(repo, explicit):
    if explicit == "unrelated":
        explicit = _unrelated_commit(repo)

    for mode in ("release", "unsigned"):
        code, output, evidence = repo.preflight(mode, f"--trace-base={explicit}")

        assert code == 1 and evidence is None, output


def test_an_ambiguous_explicit_base_is_refused(repo):
    repo.git("branch", BASE_TAG, "HEAD~1")

    code, output, _ = repo.preflight("release", f"--trace-base={BASE_TAG}")

    assert code == 1 and "ambiguous" in output, output


def test_an_existing_candidate_tag_elsewhere_blocks_a_signed_build_only(repo):
    repo.git("tag", f"v{VERSION}", "HEAD")
    code, output, _ = repo.preflight("release")
    assert code == 0, output  # a rebuild of the tagged commit

    repo.bump(3)
    repo.commit("after the release")

    code, output, _ = repo.preflight("release")
    assert code == 1 and f"Tag v{VERSION} already exists at another commit" in output, output
    code, output, evidence = repo.preflight("unsigned")
    assert code == 0 and evidence["trace_base"]["ref"] == BASE_TAG, output


@pytest.mark.parametrize(
    ("changelog", "message"),
    [
        ("# Changelog\n\n## [Unreleased]\n\n- pending\n\n" + RELEASED, "entries under Unreleased"),
        (UNRELEASED + "## [0.9.0] - 2026-01-01\n", f"exactly one [{VERSION}] section, found 0"),
        (UNRELEASED + RELEASED + RELEASED, "found 2"),
    ],
)
def test_the_changelog_is_checked_for_a_signed_build_only(repo, changelog, message):
    repo.write("core/version.py", _version_py(3))
    repo.write("CHANGELOG.md", changelog)
    repo.commit("changelog")

    code, output, _ = repo.preflight("release")
    assert code == 1 and message in output, output
    code, output, _ = repo.preflight("unsigned")
    assert code == 0 and message not in output, output


def test_a_failed_release_range_trace(repo):
    # The revision goes back to the base value, so the range has no advance.
    repo.bump(1)
    repo.commit("revision not advanced")

    code, output, _ = repo.preflight("release")
    assert code == 1 and f"Change trace against {BASE_TAG} failed" in output, output

    code, output, evidence = repo.preflight("unsigned")
    assert code == 0 and f"[WARN] Change trace against {BASE_TAG} failed" in output, output
    assert evidence["trace_base"]["required"] is False

    code, output, _ = repo.preflight("unsigned", f"--trace-base={BASE_TAG}")
    assert code == 1 and "failed" in output, output


@pytest.mark.parametrize(
    ("relative", "old", "new", "message"),
    [
        ("core/ui/shell.html", f"?v=buscore-{VERSION}\"", "?v=buscore-0.0.1\"", "Version mirrors check failed"),
        ("requirements.txt", "fastapi", "no-such-package==1\nfastapi", "Dependency locks check failed"),
    ],
)
def test_stale_mirrors_and_locks_block_signed_builds(repo, relative, old, new, message):
    path = repo.root / relative
    text = path.read_text(encoding="utf-8")
    assert old in text
    repo.write(relative, text.replace(old, new, 1))
    repo.bump(3)
    repo.commit("stale")

    code, output, _ = repo.preflight("release")

    assert code == 1 and message in output, output


def _alter_a_notice_text(repo):
    path = sorted((repo.root / "scripts" / "notice_sources" / "openssl").iterdir())[0]
    path.write_bytes(path.read_bytes() + b"edited\n")
    repo.commit("alter a notice text")


def test_a_stale_notice_input_stops_a_signed_build_before_anything_else(repo):
    _alter_a_notice_text(repo)

    code, output, evidence = repo.preflight("release")

    assert code == 1 and evidence is None, output
    assert "Third-party notice inputs:" in output and "openssl: mismatched" in output


def test_a_stale_notice_input_only_warns_an_unsigned_build(repo):
    _alter_a_notice_text(repo)

    code, output, evidence = repo.preflight("unsigned")

    assert code == 0, output
    assert any("openssl: mismatched" in warning for warning in evidence["warnings"])


def test_unconfirmed_notice_evidence_is_reported_without_blocking(repo):
    code, output, evidence = repo.preflight("release")

    assert code == 0, output
    assert "[WARN] Notice evidence not confirmed, xz:" in output
    assert any("Rust standard library" in warning for warning in evidence["warnings"])


# No real interpreter has this version, so it stands for "some other host".
OTHER_PYTHON = "3.99.0"


def _check_sources(repo: Repo, root: Path, python_version: str | None = None) -> tuple[int, set[str], str]:
    """Run a tree's own source check. Returns the exit code and the mismatched rules."""
    result = subprocess.run(
        [sys.executable, "-B", str(root / "scripts" / "collect_windows_notices.py"), "--check-sources",
         *(["--python-version", python_version] if python_version else [])],
        cwd=repo.holder, env=repo.env, capture_output=True, text=True, errors="replace", timeout=90,
    )
    output = result.stdout + result.stderr
    mismatched = {line.split()[1].rstrip(":") for line in output.splitlines() if ": mismatched: " in line}
    return result.returncode, mismatched, output


def test_synthetic_notices_follow_the_interpreter_and_leave_the_wheel_texts(tmp_path):
    repo = Repo(tmp_path).create(python_version=OTHER_PYTHON)
    built, tracked = _notice_sources(repo.root), _notice_sources(REPO_ROOT)
    runtime = _runtime_rules(built)
    interpreted = {rule["id"] for rule in runtime} - {"upx"}  # checked only where UPX is installed

    code, mismatched, output = _check_sources(repo, repo.root, OTHER_PYTHON)
    assert code == 0 and not mismatched, output
    code, mismatched, output = _check_sources(repo, repo.root)
    assert code == 1 and mismatched - {"upx"} == interpreted, output

    assert [rule for rule in built["components"] if rule not in runtime] == [
        rule for rule in tracked["components"] if rule not in _runtime_rules(tracked)
    ]
    for rule in runtime:
        [supplied] = rule["supplied"]
        assert supplied["origin"] == SYNTHETIC_ORIGIN
        folder = repo.root / "scripts" / "notice_sources" / rule["id"]
        assert [path.name for path in folder.iterdir()] == ["SYNTHETIC-TEST-FIXTURE.txt"]
        assert (folder / "SYNTHETIC-TEST-FIXTURE.txt").read_bytes().startswith(b"SYNTHETIC TEST FIXTURE.")


def test_the_tracked_notices_are_still_refused_for_another_interpreter(tmp_path):
    repo = Repo(tmp_path)
    tracked = _runtime_rules(_notice_sources(REPO_ROOT))
    supplied = {rule["id"] for rule in tracked if rule.get("supplied")}
    [build_python] = {item["for_version"] for rule in tracked for item in rule.get("supplied", [])}

    code, mismatched, output = _check_sources(repo, REPO_ROOT, OTHER_PYTHON)
    assert code == 1 and mismatched == supplied, output
    _, mismatched, output = _check_sources(repo, REPO_ROOT, build_python)
    assert not mismatched, output


def test_a_host_with_upx_installed_gets_the_same_fixture_result(repo):
    tools = repo.holder / "tools"
    tools.mkdir()
    upx = tools / ("upx.exe" if sys.platform == "win32" else "upx")
    upx.write_bytes(b"")  # found on PATH, never run
    upx.chmod(0o755)
    repo.env["PATH"] = f"{tools}{os.pathsep}{repo.env['PATH']}"

    code, output, _ = repo.preflight("release")
    assert code == 0, output
    # The tracked inputs have no UPX text, and are refused on such a host.
    code, _, output = _check_sources(repo, REPO_ROOT)
    assert code == 1 and "upx: missing: no notice text supplied for UPX" in output, output


def _edit_notice(repo: Repo, identifier: str, change) -> None:
    sources = _notice_sources(repo.root)
    [rule] = [rule for rule in sources["components"] if rule["id"] == identifier]
    change(rule)
    _write_notice_sources(repo.root, sources)


def _remove_the_text(repo):
    (repo.root / "scripts" / "notice_sources" / "openssl" / "SYNTHETIC-TEST-FIXTURE.txt").unlink()


def _remove_the_entry(repo):
    _edit_notice(repo, "openssl", lambda rule: rule.pop("supplied"))


def _name_another_version(repo):
    _edit_notice(repo, "openssl", lambda rule: rule["supplied"][0].update(for_version=OTHER_PYTHON))


def _remove_the_origin(repo):
    _edit_notice(repo, "openssl", lambda rule: rule["supplied"][0].pop("origin"))


def _key_a_wheel_text_to_the_interpreter(repo):
    _edit_notice(repo, "cryptography-compiled",
                 lambda rule: rule["supplied"][0].update(for_version=platform.python_version()))


@pytest.mark.parametrize(
    ("damage", "message"),
    [
        (_remove_the_text, "openssl: missing: supplied file"),
        (_remove_the_entry, "openssl: missing: no notice text supplied"),
        (_name_another_version, "openssl: mismatched"),
        (_remove_the_origin, "lacks its recorded hash or origin"),
        (_key_a_wheel_text_to_the_interpreter, "cryptography-compiled: mismatched"),
    ],
)
def test_synthetic_notices_do_not_soften_the_preflight(repo, damage, message):
    damage(repo)
    repo.commit("damage a notice input")

    code, output, evidence = repo.preflight("release")

    assert code == 1 and evidence is None and message in output, output


def test_a_missing_check_script_is_not_skipped(repo):
    (repo.root / "scripts" / "sync_version.py").unlink()
    repo.bump(3)
    repo.commit("removed")

    code, output, _ = repo.preflight("release")

    assert code == 2 and "scripts/sync_version.py is missing" in output, output


# --- The build scripts stop before any side effect -----------------------------

STAND_IN = r'''
$joined = $args -join " "
if ($joined -like "*release_preflight.py*") {
  & $env:REAL_PYTHON @args
  exit $LASTEXITCODE
}
Add-Content -LiteralPath $env:CALLS -Value $joined
if ($args[0] -eq "-c") {
  if ($joined -like "*core.version*") { "1.4.4" } else { "3.11" }
  exit 0
}
Write-Output "stand-in stops here"
exit 9
'''


def _wrapper(repo: Repo, script: str, *arguments: str) -> tuple[int, str, list[str]]:
    """Run a fixture copy of a build script. Returns the stand-in's other calls."""
    calls = repo.holder / "calls.txt"
    calls.unlink(missing_ok=True)
    stand_in = repo.holder / "stand-in.ps1"
    stand_in.write_text(STAND_IN, encoding="ascii")
    powershell = Path(os.environ["SystemRoot"]) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    result = subprocess.run(
        [str(powershell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
         "-File", str(repo.root / "scripts" / script), "-BuildPythonPath", str(stand_in), *arguments],
        cwd=repo.holder,
        env={**repo.env, "REAL_PYTHON": sys.executable, "CALLS": str(calls),
             "TEMP": str(repo.holder), "TMP": str(repo.holder)},
        stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=90,
    )
    made = calls.read_text(encoding="utf-8-sig").splitlines() if calls.exists() else []
    return result.returncode, result.stdout + result.stderr, made


def _with_build_scripts(repo: Repo) -> Repo:
    for name in (
        "scripts/build_core.ps1", "scripts/release-check.ps1", "scripts/smoke_isolated.ps1",
        "scripts/verify_release_artifact.py", "BUS-Core.spec",
    ):
        shutil.copyfile(REPO_ROOT / name, repo.root / name)
    repo.bump(3)
    repo.commit("build scripts")
    repo.write("dist/keep.txt", "prior output")
    repo.write("build/keep.txt", "scratch")
    return repo


def _untouched(repo: Repo) -> bool:
    return (
        (repo.root / "dist" / "keep.txt").read_text(encoding="utf-8") == "prior output"
        and (repo.root / "build" / "keep.txt").is_file()
        and not (repo.root / "dist-previous").exists()
    )


@WINDOWS_ONLY
@pytest.mark.parametrize(
    ("script", "arguments"),
    [
        ("build_core.ps1", ("-Release",)),
        ("build_core.ps1", ("-Sign",)),
        ("release-check.ps1", ("-Release",)),
    ],
)
def test_signed_wrappers_refuse_before_any_side_effect(repo, script, arguments):
    _with_build_scripts(repo).write("notes.txt", "x\n")

    code, output, calls = _wrapper(repo, script, *arguments)

    assert code != 0 and "Staged, modified or untracked: notes.txt" in output, output
    # Only the interpreter version probe ran: no venv, install or build.
    assert len(calls) == 1 and calls[0].startswith("-c "), calls
    assert _untouched(repo)


def _used_tag(repo):
    repo.git("tag", f"v{VERSION}", BASE_TAG + "^{commit}")


def _pending_entries(repo):
    repo.write("core/version.py", _version_py(4))
    repo.write("CHANGELOG.md", "# Changelog\n\n## [Unreleased]\n\n- pending\n\n" + RELEASED)
    repo.git("add", "core/version.py", "CHANGELOG.md")
    repo.git("commit", "-q", "-m", "pending entries")


@WINDOWS_ONLY
@pytest.mark.parametrize("arguments", [("-Sign",), ("-Sign", "-Bundle")])
@pytest.mark.parametrize(
    ("change", "message"),
    [(_used_tag, "already exists at another commit"), (_pending_entries, "entries under Unreleased")],
)
def test_every_signed_build_gets_the_tag_and_changelog_rules(repo, arguments, change, message):
    change(_with_build_scripts(repo))

    code, output, calls = _wrapper(repo, "build_core.ps1", *arguments)

    assert code != 0 and message in output, output
    assert len(calls) == 1 and calls[0].startswith("-c "), calls
    assert _untouched(repo)


@WINDOWS_ONLY
def test_a_lone_sign_on_a_releasable_source_passes_the_preflight(repo):
    _with_build_scripts(repo)

    code, output, calls = _wrapper(repo, "build_core.ps1", "-Sign")

    assert "Source preflight refused" not in output, output
    assert any("pip install" in call for call in calls), output


@WINDOWS_ONLY
@pytest.mark.parametrize(("script", "next_call"), [("build_core.ps1", "pip install"), ("release-check.ps1", "-m venv")])
def test_an_unsigned_dirty_tree_warns_and_continues(repo, script, next_call):
    _with_build_scripts(repo).write("notes.txt", "x\n")

    code, output, calls = _wrapper(repo, script)

    assert "[WARN] Staged, modified or untracked: notes.txt" in output, output
    assert any(next_call in call for call in calls), calls


@WINDOWS_ONLY
def test_the_build_script_passes_the_explicit_base_on(repo):
    _with_build_scripts(repo)
    base = repo.git("rev-parse", "HEAD~1")

    code, output, calls = _wrapper(repo, "build_core.ps1", "-Release", "-TraceBase", base)
    assert f"Trace base {base} is {base}." in output and any("pip install" in c for c in calls), output

    code, output, calls = _wrapper(repo, "build_core.ps1", "-Release", "-TraceBase", "HEAD")
    assert code != 0 and "compares nothing" in output and len(calls) == 1, output


# --- The build record ----------------------------------------------------------

EXE = b"MZ synthetic executable"


def _built(repo: Repo, mode: str = "unsigned", version: str = VERSION) -> tuple[Path, dict]:
    """Preflight evidence plus synthetic outputs in an ignored dist/."""
    code, output, evidence = repo.preflight(mode)
    assert code == 0, output
    dist = repo.root / "dist"
    dist.mkdir()
    signed = mode != "unsigned"
    final = EXE + (b" signed" if signed else b"")
    (dist / "BUS-Core.exe").write_bytes(EXE)
    (dist / f"BUS-Core-{version}.exe").write_bytes(final)
    with zipfile.ZipFile(dist / _bundle(mode, version), "w") as archive:
        archive.writestr(f"BUS-Core-{version}.exe", final)
    return dist, evidence


def _bundle(mode: str = "unsigned", version: str = VERSION) -> str:
    return f"BUS-Core-{version}-unsigned.zip" if mode == "unsigned" else f"BUS-Core-{version}.zip"


def _statuses(mode: str = "unsigned", version: str = VERSION) -> dict[str, str]:
    return {
        "BUS-Core.exe": "NotSigned",
        f"BUS-Core-{version}.exe": "NotSigned" if mode == "unsigned" else "Valid",
        _bundle(mode, version): "NotApplicable",
    }


def _record(repo: Repo, evidence: dict, statuses: dict[str, str], *, signed: bool = False,
            version: str = VERSION) -> tuple[int, str, dict | None]:
    source = repo.holder / "evidence.json"
    source.write_text(json.dumps(evidence), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-B", str(repo.root / "scripts" / "release_preflight.py"), "record",
         "--evidence", str(source), "--dist", str(repo.root / "dist"), "--name", "BUS-Core",
         "--effective-version", version, "--pyinstaller-version", "6.21.0",
         *(["--signed"] if signed else []),
         *[f"--artifact={name}={status}" for name, status in statuses.items()]],
        cwd=repo.holder, env=repo.env, capture_output=True, text=True, errors="replace", timeout=90,
    )
    target = repo.root / "dist" / f"BUS-Core-{version}.build.json"
    record = json.loads(target.read_text(encoding="utf-8")) if target.exists() else None
    return result.returncode, result.stdout + result.stderr, record


def _no_record(repo: Repo) -> bool:
    return not [path.name for path in (repo.root / "dist").iterdir() if "build.json" in path.name]


@pytest.mark.parametrize("mode", ["unsigned", "release"])
def test_a_successful_build_is_recorded(repo, mode):
    dist, evidence = _built(repo, mode)
    signed = mode != "unsigned"

    code, output, record = _record(repo, evidence, _statuses(mode), signed=signed)

    assert code == 0, output
    assert record["schema"] == 1 and record["mode"] == mode and record["signed"] is signed
    assert record["public_version"] == record["effective_version"] == VERSION
    assert record["internal_version"] == f"{VERSION}.2"
    assert record["source"] == {
        "status": "clean", "commit": repo.git("rev-parse", "HEAD"),
        "tree": repo.git("rev-parse", "HEAD^{tree}"),
        "changed_paths": [], "ignored_bundled_paths": [], "hidden_paths": [],
    }
    assert record["trace_base"] == {"ref": BASE_TAG, "commit": repo.git("rev-parse", BASE_TAG)}
    lock = (repo.root / "requirements-windows.lock.txt").read_bytes()
    assert record["dependency_lock"]["sha256"] == hashlib.sha256(lock).hexdigest()
    assert record["tools"]["pyinstaller"] == "6.21.0" and record["tools"]["python"].count(".") == 2
    datetime.strptime(record["built_at_utc"], "%Y-%m-%dT%H:%M:%SZ")

    plain, versioned, bundle = record["artifacts"]
    for item in record["artifacts"]:
        data = (dist / item["name"]).read_bytes()
        assert (item["bytes"], item["sha256"]) == (len(data), hashlib.sha256(data).hexdigest())
    assert plain["name"] == "BUS-Core.exe" and plain["signature_status"] == "NotSigned"
    assert versioned["signature_status"] == ("Valid" if signed else "NotSigned")
    assert bundle["signature_status"] == "NotApplicable"
    assert bundle["executable"] == {
        "name": versioned["name"], "signature_status": versioned["signature_status"]
    }
    # No absolute paths or environment values.
    text = (dist / f"BUS-Core-{VERSION}.build.json").read_text(encoding="utf-8")
    assert str(repo.holder) not in text and repo.holder.as_posix() not in text
    assert not list(dist.glob("*.tmp"))


def test_a_dirty_unsigned_build_records_the_changed_paths(repo):
    repo.write("core/app.py", "VALUE = 3\n")
    repo.write("notes.txt", "x\n")
    _, evidence = _built(repo)

    code, output, record = _record(repo, evidence, _statuses())

    assert code == 0, output
    assert record["source"]["status"] == "dirty"
    assert sorted(record["source"]["changed_paths"]) == ["core/app.py", "notes.txt"]


def test_an_override_version_is_recorded_beside_the_public_one(repo):
    _, evidence = _built(repo, version="9.9.9")

    code, output, record = _record(repo, evidence, _statuses(version="9.9.9"), version="9.9.9")

    assert code == 0, output
    assert (record["public_version"], record["effective_version"]) == (VERSION, "9.9.9")


def _new_commit(repo):
    repo.git("commit", "-q", "--allow-empty", "-m", "moved")


def _hide(repo):
    repo.git("update-index", "--assume-unchanged", "core/app.py")


@pytest.mark.parametrize("change", [_modified, _untracked, _ignored_bundled, _new_commit, _hide])
def test_a_source_change_during_the_build_stops_the_record(repo, change):
    _, evidence = _built(repo)
    change(repo)

    code, output, _ = _record(repo, evidence, _statuses())

    assert code == 1 and "changed during the build" in output, output
    assert _no_record(repo)


def test_a_further_edit_to_an_already_dirty_file_is_drift(repo):
    repo.write("core/app.py", "VALUE = 3\n")
    _, evidence = _built(repo)
    repo.write("core/app.py", "VALUE = 4\n")

    code, output, _ = _record(repo, evidence, _statuses())

    assert code == 1 and "(digests)" in output, output
    assert _no_record(repo)


def test_git_evidence_lost_during_the_build_stops_the_record(repo):
    _, evidence = _built(repo)
    (repo.root / ".git").rename(repo.holder / "moved-git")

    code, output, _ = _record(repo, evidence, _statuses())

    assert code == 2 and "cannot be read again" in output, output
    assert _no_record(repo)


@pytest.mark.parametrize(
    ("mode", "override", "message"),
    [
        ("unsigned", {"BUS-Core.exe": "Valid"}, "unsigned copy"),
        ("release", {"BUS-Core.exe": "Valid"}, "unsigned copy"),
        ("release", {f"BUS-Core-{VERSION}.exe": "NotSigned"}, "was to be signed"),
        ("release", {f"BUS-Core-{VERSION}.exe": "HashMismatch"}, "was to be signed"),
        ("unsigned", {f"BUS-Core-{VERSION}.exe": "Valid"}, "in an unsigned build"),
        ("unsigned", {"extra.exe": "NotSigned"}, "Expected"),
    ],
)
def test_a_signing_mismatch_stops_the_record(repo, mode, override, message):
    _, evidence = _built(repo, mode)

    code, output, _ = _record(
        repo, evidence, {**_statuses(mode), **override}, signed=mode != "unsigned"
    )

    assert code == 1 and message in output, output
    assert _no_record(repo)


def _other_versioned(dist):
    (dist / f"BUS-Core-{VERSION}.exe").write_bytes(b"MZ other")


def _missing_bundle(dist):
    (dist / _bundle()).unlink()


def _broken_bundle(dist):
    (dist / _bundle()).write_bytes(b"not a zip")


def _stale_bundle(dist):
    with zipfile.ZipFile(dist / _bundle(), "w") as archive:
        archive.writestr(f"BUS-Core-{VERSION}.exe", b"MZ older")


@pytest.mark.parametrize(
    ("damage", "message"),
    [
        (_other_versioned, "is not a copy of"),
        (_missing_bundle, "Artifact is missing"),
        (_broken_bundle, "cannot be read"),
        (_stale_bundle, "holds a different"),
    ],
)
def test_an_artifact_mismatch_stops_the_record(repo, damage, message):
    dist, evidence = _built(repo)
    damage(dist)

    code, output, _ = _record(repo, evidence, _statuses())

    assert code == 1 and message in output, output
    assert _no_record(repo)


def test_the_signing_state_must_match_the_preflight(repo):
    _, evidence = _built(repo)

    code, output, _ = _record(repo, evidence, _statuses("release"), signed=True)

    assert code == 1 and "does not match the preflight mode" in output, output
    assert _no_record(repo)


def test_a_failed_replacement_leaves_no_record_or_temporary_file(tmp_path, monkeypatch):
    def _fail(*_args):
        raise OSError("replacement failed")

    monkeypatch.setattr(release_preflight.os, "replace", _fail)

    with pytest.raises(OSError, match="replacement failed"):
        release_preflight.write_record(tmp_path / "out.build.json", {"schema": 1})

    assert list(tmp_path.iterdir()) == []


RECORD_HARNESS = r'''
$ErrorActionPreference = "Stop"
$ast = [System.Management.Automation.Language.Parser]::ParseFile($env:BUILD_SCRIPT, [ref]$null, [ref]$null)
$isFunction = { param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] }
foreach ($definition in $ast.FindAll($isFunction, $false)) {
  . ([scriptblock]::Create($definition.Extent.Text))
}
$dist = Join-Path $env:TREE "dist"
Write-BuildRecord -PythonPath $env:REAL_PYTHON `
  -PreflightScript (Join-Path $env:TREE "scripts\release_preflight.py") `
  -EvidenceJson $env:EVIDENCE -EvidencePath $env:EVIDENCE_PATH -DistPath $dist `
  -Name "BUS-Core" -Version $env:VERSION -PyInstallerVersion "6.21.0" `
  -ArtifactPaths @((Join-Path $dist "BUS-Core.exe"), (Join-Path $dist "BUS-Core-$($env:VERSION).exe"), (Join-Path $dist "$(Get-BundleName -Name BUS-Core -Version $env:VERSION).zip"))
'''


@WINDOWS_ONLY
def test_the_build_script_records_through_the_preflight(repo):
    _, evidence = _built(repo)
    harness = repo.holder / "harness.ps1"
    harness.write_text(RECORD_HARNESS, encoding="utf-8-sig")
    powershell = Path(os.environ["SystemRoot"]) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"

    result = subprocess.run(
        [str(powershell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(harness)],
        cwd=repo.holder,
        env={**repo.env, "BUILD_SCRIPT": str(REPO_ROOT / "scripts" / "build_core.ps1"),
             "TREE": str(repo.root), "REAL_PYTHON": sys.executable, "VERSION": VERSION,
             "EVIDENCE": json.dumps(evidence), "EVIDENCE_PATH": str(repo.holder / "source-evidence.json")},
        stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=90,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    record = json.loads((repo.root / "dist" / f"BUS-Core-{VERSION}.build.json").read_text(encoding="utf-8"))
    # Windows reports these synthetic files as something other than a valid signature.
    assert [item["signature_status"] for item in record["artifacts"]][:2] != ["Valid", "Valid"]
    assert "Valid" not in {item["signature_status"] for item in record["artifacts"]}
    # The name the build gives an unsigned ZIP, and the executable inside it.
    bundle = record["artifacts"][-1]
    assert bundle["name"] == f"BUS-Core-{VERSION}-unsigned.zip"
    assert bundle["executable"]["name"] == f"BUS-Core-{VERSION}.exe"


@pytest.mark.parametrize("mode", ["unsigned", "release"])
def test_a_bundle_named_for_the_other_kind_of_build_stops_the_record(repo, mode):
    dist, evidence = _built(repo, mode)
    wrong = _bundle("release" if mode == "unsigned" else "unsigned")
    (dist / _bundle(mode)).rename(dist / wrong)
    statuses = _statuses(mode)
    statuses[wrong] = statuses.pop(_bundle(mode))

    code, output, _ = _record(repo, evidence, statuses, signed=mode != "unsigned")

    assert code == 1 and f"optionally {_bundle(mode)}" in output, output
    assert _no_record(repo)


@WINDOWS_ONLY
@pytest.mark.parametrize("arguments", [("-Relese",), ("-Release", "-Relese"), ("-Bundle", "-Sing")])
def test_an_unknown_switch_is_refused_before_anything(repo, arguments):
    _with_build_scripts(repo)

    code, output, calls = _wrapper(repo, "build_core.ps1", *arguments)

    assert code != 0 and arguments[-1].lstrip("-") in output, output
    assert "BUS Core build starting" not in output and calls == [], output
    assert _untouched(repo)


@WINDOWS_ONLY
@pytest.mark.parametrize("flags", [("-Release",), ("-Sign",), ("-Sign", "-Bundle")])
@pytest.mark.parametrize("override", ["-Version", "-Name", "-Company", "-Product", "-Desc"])
def test_signed_builds_refuse_name_and_metadata_overrides(repo, flags, override):
    _with_build_scripts(repo)

    code, output, calls = _wrapper(repo, "build_core.ps1", *flags, override, "9.9.9")

    assert code != 0 and f"{override} is for unsigned development builds only" in output, output
    assert calls == [] and _untouched(repo)


@WINDOWS_ONLY
def test_an_unsigned_build_still_accepts_metadata_overrides(repo):
    _with_build_scripts(repo)

    _, output, calls = _wrapper(repo, "build_core.ps1", "-Company", "Example")

    assert "unsigned development builds only" not in output, output
    assert any("pip install" in call for call in calls), output


def test_only_the_signed_bundle_takes_the_release_name():
    script = (REPO_ROOT / "scripts" / "build_core.ps1").read_text(encoding="utf-8")

    assert "-BundleName (Get-BundleName -Name $Name -Version $Version -Signed:$Sign)" in script
    assert 'return "$Name-$Version-unsigned"' in script


def test_the_agent_briefs_describe_publication_and_outputs_as_they_are():
    briefs = [path.read_text(encoding="utf-8") for path in (REPO_ROOT / ".github" / "agents").glob("*.md")]

    assert len(briefs) == 2
    for text in briefs:
        assert "recursively replaces" not in text and "dist-previous/" in text
        assert "A push to `main` publishes GHCR images" not in text


def test_the_record_is_the_last_build_step():
    script = (REPO_ROOT / "scripts" / "build_core.ps1").read_text(encoding="utf-8")

    write = script.index("Write-BuildRecord `")
    assert script.index("$zipOut = New-ReleaseBundle") < write < script.index("[PASS] Build complete")
    assert script.index('-Label "signed-versioned"') < write


# --- The read-only plan --------------------------------------------------------


def _planned(repo: Repo) -> Repo:
    _with_build_scripts(repo)
    # A stale stat entry: a Git command that may take locks would rewrite the index.
    os.utime(repo.root / "core" / "app.py", ns=(1_000_000_000, 1_000_000_000))
    return repo


def _snapshot(root: Path) -> dict[str, tuple]:
    """Every file and folder, including .git, with contents and modification times."""
    state: dict[str, tuple] = {}
    for path in root.rglob("*"):
        data = None if path.is_dir() else hashlib.sha256(path.read_bytes()).hexdigest()
        state[path.relative_to(root).as_posix()] = (data, path.stat().st_mtime_ns)
    return state


def _plan(repo: Repo, *arguments: str) -> tuple[int, str]:
    """Run -Plan and require that nothing changed and nothing else was called."""
    before = _snapshot(repo.root)
    code, output, calls = _wrapper(repo, "release-check.ps1", "-Plan", *arguments)
    assert _snapshot(repo.root) == before, output
    assert calls == [], calls
    return code, output


@WINDOWS_ONLY
@pytest.mark.parametrize("arguments", [(), ("-Release",)])
def test_a_ready_plan_writes_nothing(repo, arguments):
    _planned(repo)

    code, output = _plan(repo, *arguments)

    assert code == 0 and "[READY]" in output and "not a passed build" in output, output
    assert f"Trace base {BASE_TAG}" in output and "Dependency locks check passed." in output
    assert "dist/ would be moved to a new dist-previous/<UTC time>/: keep.txt." in output
    assert "build/ would be deleted" in output and "needs execution" in output
    assert ("Stage 7: Signing." in output) is bool(arguments)
    assert "[PASS]" not in output


@WINDOWS_ONLY
def test_the_plan_reports_a_requested_discard_without_doing_it(repo):
    _planned(repo)

    code, output = _plan(repo, "-DiscardPriorOutputs")

    assert code == 0 and "dist/ would be DELETED" in output, output


def _tagged_elsewhere(repo):
    repo.git("tag", f"v{VERSION}", BASE_TAG + "^{commit}")


@WINDOWS_ONLY
@pytest.mark.parametrize(
    ("change", "message"),
    [(_modified, "Staged, modified or untracked"), (_tagged_elsewhere, "already exists at another commit")],
)
def test_a_blocked_plan_writes_nothing(repo, change, message):
    change(_planned(repo))

    code, output = _plan(repo, "-Release")

    assert code == 1 and "[NOT READY]" in output and message in output, output


@WINDOWS_ONLY
def test_an_unsigned_plan_warns_where_the_gate_would(repo):
    _planned(repo).write("notes.txt", "x\n")

    code, output = _plan(repo)

    assert code == 0 and "[WARN] Staged, modified or untracked: notes.txt" in output, output


@WINDOWS_ONLY
def test_an_unsigned_plan_is_blocked_by_an_untraced_code_change(repo):
    _planned(repo).write("core/app.py", "VALUE = 9\n")

    code, output = _plan(repo)

    assert code == 1 and "Working-tree change trace failed" in output, output


@WINDOWS_ONLY
def test_an_unsigned_plan_accepts_a_traced_working_tree_change(repo):
    _planned(repo).write("core/app.py", "VALUE = 9\n")
    repo.bump(4, RELEASED + "- Again.\n")

    code, output = _plan(repo)

    assert code == 0 and "Working-tree change trace passed." in output, output


@WINDOWS_ONLY
def test_a_plan_on_a_pin_file_change_leaves_the_index_alone(repo):
    # Only this path reaches git diff through the imported change-trace rules.
    _planned(repo)
    text = (repo.root / "pyproject.toml").read_text(encoding="utf-8")
    repo.write("pyproject.toml", text + "# edited\n")

    code, output = _plan(repo)

    assert code == 1 and "CHANGELOG.md must be updated" in output, output


@pytest.mark.parametrize(
    ("change", "traced"),
    [(None, False), ("code", False), ("code", True), ("document", False)],
)
def test_the_plan_trace_agrees_with_the_change_trace_script(repo, change, traced):
    if change == "code":
        repo.write("core/app.py", "VALUE = 9\n")
    elif change == "document":
        repo.write("CHANGELOG.md", UNRELEASED)
    if traced:
        repo.bump(3)
    script = subprocess.run(
        [sys.executable, "-B", str(repo.root / "scripts" / "validate_change_trace.py")],
        cwd=repo.root, env=repo.env, capture_output=True, text=True, timeout=90,
    )
    planned = subprocess.run(
        [sys.executable, "-B", str(repo.root / "scripts" / "release_preflight.py"), "plan"],
        cwd=repo.holder, env=repo.env, capture_output=True, text=True, errors="replace", timeout=90,
    )

    assert ("Working-tree change trace passed." in planned.stdout) is (script.returncode == 0), (
        planned.stdout + script.stderr
    )


@WINDOWS_ONLY
def test_an_indeterminate_plan_writes_nothing(repo):
    _planned(repo)
    (repo.root / ".git").rename(repo.holder / "moved-git")

    code, output = _plan(repo, "-Release")

    # The working-tree trace cannot run either, so it is not reported as a pass.
    assert code == 2 and "Git evidence is unavailable" in output, output
    assert "Working-tree change trace passed." not in output and "[READY]" not in output


@WINDOWS_ONLY
def test_a_plan_that_cannot_determine_the_locks_exits_2(repo):
    _planned(repo)
    (repo.root / "scripts" / "refresh_locks.py").write_text("raise SystemExit(2)\n", encoding="utf-8")
    repo.bump(4)
    repo.commit("unreadable locks")

    code, output = _plan(repo, "-Release")

    assert code == 2 and "[UNDETERMINED]" in output, output


@WINDOWS_ONLY
def test_a_missing_interpreter_is_indeterminate(repo):
    _planned(repo)
    before = _snapshot(repo.root)
    powershell = Path(os.environ["SystemRoot"]) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"

    result = subprocess.run(
        [str(powershell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
         str(repo.root / "scripts" / "release-check.ps1"), "-Plan",
         "-BuildPythonPath", str(repo.holder / "absent.exe")],
        cwd=repo.holder, env=repo.env, stdin=subprocess.DEVNULL,
        capture_output=True, text=True, errors="replace", timeout=90,
    )

    assert result.returncode == 2 and "[UNDETERMINED]" in result.stdout, result.stdout + result.stderr
    assert _snapshot(repo.root) == before


@WINDOWS_ONLY
def test_a_junction_in_dist_blocks_the_plan(repo):
    _planned(repo)
    outside = repo.holder / "outside"
    outside.mkdir()
    junction = repo.root / "dist" / "linked"
    subprocess.run(
        [os.environ.get("COMSPEC", "cmd.exe"), "/c", "mklink", "/J", str(junction), str(outside)],
        check=True, capture_output=True,
    )
    try:
        code, output, calls = _wrapper(repo, "release-check.ps1", "-Plan")

        assert code == 1 and "Link or junction inside dist/: dist/linked." in output, output
        assert calls == [] and list(outside.iterdir()) == []
    finally:
        os.rmdir(junction)


def test_the_plan_leaves_the_gate_before_any_setup():
    script = (REPO_ROOT / "scripts" / "release-check.ps1").read_text(encoding="utf-8")

    plan = script.index("if ($Plan) {")
    assert plan < script.index("'-m', 'venv'") and plan < script.index("$PreflightOutput =")


def test_the_gate_wires_the_base_and_both_checks():
    script = (REPO_ROOT / "scripts" / "release-check.ps1").read_text(encoding="utf-8")

    preflight = script.index("-Description 'Source preflight'")
    assert preflight < script.index("'-m', 'venv'")
    assert "'--base-ref', $SourceEvidence.trace_base.commit" in script
    assert "'sync_version.py'), 'check'" in script and "'refresh_locks.py'), 'check'" in script
    assert "$BuildArguments += @('-TraceBase', $TraceBase)" in script
