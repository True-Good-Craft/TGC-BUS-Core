# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Source preflight against disposable Git repositories.

Every fixture is a copy of the files the checks read, committed under ``tmp_path``.
Wrapper cases run copies of the build scripts with a stand-in interpreter that
passes only the preflight to real Python. Nothing is built, installed or fetched.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.validate_version_governance import read_version_constant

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
    "scripts/validate_change_trace.py",
    "scripts/validate_version_governance.py",
    "scripts/sync_version.py",
    "scripts/refresh_locks.py",
    *sorted(path.name for path in REPO_ROOT.glob("requirements*.txt")),
)
UNRELEASED = "# Changelog\n\n## [Unreleased]\n\n"
RELEASED = f"## [{VERSION}] - 2027-01-01\n- Release entry.\n"


def _version_py(revision: int) -> str:
    return f'VERSION = "{VERSION}"\nINTERNAL_VERSION = "{VERSION}.{revision}"\n'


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

    def create(self) -> "Repo":
        self.root.mkdir()
        self.git("init", "-q")
        self.git("symbolic-ref", "HEAD", "refs/heads/main")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("config", "core.autocrlf", "false")
        for name in COPIED:
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(REPO_ROOT / name, self.root / name)
        self.write(".gitignore", "__pycache__/\n*.pyc\n*.log\n.env\ndist/\nbuild/\ndist-previous/\n")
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

    code, output, evidence = repo.preflight("signed")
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

    code, output, evidence = repo.preflight("signed")
    assert code == 2 and "Git evidence is unavailable" in output and evidence is None, output

    code, output, evidence = repo.preflight("unsigned")
    assert code == 0, output
    assert evidence["source"] == {"status": "unknown"} and "Working tree is clean" not in output


def test_a_shallow_history_is_refused(repo):
    head = repo.git("rev-parse", "HEAD")
    (repo.root / ".git" / "shallow").write_text(head + "\n", encoding="ascii")

    code, output, _ = repo.preflight("signed")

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

    code, output, _ = repo.preflight("signed")

    assert code == 1 and "'v0.9.5' is not an ancestor of HEAD. Pass -TraceBase." in output, output


def test_a_base_tag_at_head_compares_nothing(repo):
    repo.git("tag", "v0.9.5", "HEAD")

    code, output, _ = repo.preflight("signed")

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

    code, output, _ = repo.preflight("signed", f"--trace-base={BASE_TAG}")

    assert code == 1 and "ambiguous" in output, output


def test_an_existing_candidate_tag_elsewhere_blocks_a_release_only(repo):
    repo.git("tag", f"v{VERSION}", "HEAD")
    code, output, _ = repo.preflight("release")
    assert code == 0, output  # a rebuild of the tagged commit

    repo.bump(3)
    repo.commit("after the release")

    code, output, _ = repo.preflight("release")
    assert code == 1 and f"Tag v{VERSION} already exists at another commit" in output, output
    code, output, evidence = repo.preflight("signed")
    assert code == 0 and evidence["trace_base"]["ref"] == BASE_TAG, output


@pytest.mark.parametrize(
    ("changelog", "message"),
    [
        ("# Changelog\n\n## [Unreleased]\n\n- pending\n\n" + RELEASED, "entries under Unreleased"),
        (UNRELEASED + "## [0.9.0] - 2026-01-01\n", f"exactly one [{VERSION}] section, found 0"),
        (UNRELEASED + RELEASED + RELEASED, "found 2"),
    ],
)
def test_the_changelog_is_checked_for_a_release_only(repo, changelog, message):
    repo.write("core/version.py", _version_py(3))
    repo.write("CHANGELOG.md", changelog)
    repo.commit("changelog")

    code, output, _ = repo.preflight("release")
    assert code == 1 and message in output, output
    code, output, _ = repo.preflight("signed")
    assert code == 0, output


def test_a_failed_release_range_trace(repo):
    # The revision goes back to the base value, so the range has no advance.
    repo.bump(1)
    repo.commit("revision not advanced")

    code, output, _ = repo.preflight("signed")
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

    code, output, _ = repo.preflight("signed")

    assert code == 1 and message in output, output


def test_a_missing_check_script_is_not_skipped(repo):
    (repo.root / "scripts" / "sync_version.py").unlink()
    repo.bump(3)
    repo.commit("removed")

    code, output, _ = repo.preflight("signed")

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


@WINDOWS_ONLY
def test_sign_with_bundle_gets_the_release_checks(repo):
    _with_build_scripts(repo).git("tag", f"v{VERSION}", BASE_TAG + "^{commit}")

    code, output, calls = _wrapper(repo, "build_core.ps1", "-Sign", "-Bundle")
    assert code != 0 and "already exists at another commit" in output, output
    assert len(calls) == 1 and _untouched(repo)

    code, output, calls = _wrapper(repo, "build_core.ps1", "-Sign")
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


def test_the_gate_wires_the_base_and_both_checks():
    script = (REPO_ROOT / "scripts" / "release-check.ps1").read_text(encoding="utf-8")

    preflight = script.index("-Description 'Source preflight'")
    assert preflight < script.index("'-m', 'venv'")
    assert "'--base-ref', $SourceEvidence.trace_base.commit" in script
    assert "'sync_version.py'), 'check'" in script and "'refresh_locks.py'), 'check'" in script
    assert "$BuildArguments += @('-TraceBase', $TraceBase)" in script
