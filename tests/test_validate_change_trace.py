# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Behaviour of the change-trace and version guards against disposable Git repositories.

Every Git command and validator run here is confined to a repository created under
``tmp_path``. Case IDs (A1-A15, S1-S5, B1-B4) follow the C01 acceptance matrix.
"""
from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration

SCRIPT_DIR = Path(__file__).resolve().parents[1] / "scripts"
TRACE = "validate_change_trace.py"
FORMAT = "validate_version_governance.py"
BASE = "1.4.4.13"


def version_py(internal: str = BASE, public: str = "1.4.4") -> str:
    return f'# Canonical version.\nVERSION = "{public}"\nINTERNAL_VERSION = "{internal}"\n'


class Repo:
    def __init__(self, holder: Path) -> None:
        self.root = holder / "repo"
        self.env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
        (holder / "gitconfig").write_text("", encoding="utf-8")
        self.env.update(
            GIT_CONFIG_GLOBAL=str(holder / "gitconfig"),
            GIT_CONFIG_NOSYSTEM="1",
            GIT_CEILING_DIRECTORIES=str(holder),
            HOME=str(holder),
            PYTHONDONTWRITEBYTECODE="1",
        )
        self.root.mkdir()
        self.git("init", "-q")
        assert Path(self.git("rev-parse", "--show-toplevel")).resolve() == self.root.resolve()
        self.git("symbolic-ref", "HEAD", "refs/heads/main")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("config", "core.autocrlf", "false")

        self.write(".gitignore", "__pycache__/\n")
        self.write("core/version.py", version_py())
        self.write("core/app.py", "VALUE = 1\n")
        self.write("CHANGELOG.md", "# Changelog\n")
        self.mirrors("1.4.4")
        for name in (TRACE, FORMAT):
            (self.root / "scripts").mkdir(exist_ok=True)
            shutil.copyfile(SCRIPT_DIR / name, self.root / "scripts" / name)
        self.base = self.commit("base")

    def git(self, *args: str) -> str:
        result = subprocess.run(
            ["git", *args], cwd=self.root, env=self.env, capture_output=True, text=True, check=True
        )
        return result.stdout.strip()

    def write(self, path: str, text: str) -> None:
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text.encode("utf-8"))

    def mirrors(self, public: str) -> None:
        self.write("SOT.md", f"# SOT\n\n**Version:** v{public}\n")
        self.write("pyproject.toml", f'[project]\nname = "fixture"\nversion = "{public}"\n')
        self.write(
            "scripts/_win_version_info.txt",
            f"StringStruct('FileVersion', '{public}')\nStringStruct('ProductVersion', '{public}')\n",
        )

    def bump(self, internal: str, public: str = "1.4.4") -> None:
        self.write("core/version.py", version_py(internal, public))

    def change(self, internal: str | None = "1.4.4.14", *, changelog: bool = True) -> None:
        """Edit a control file, the changelog and (unless None) the revision."""
        app = self.root / "core" / "app.py"
        self.write("core/app.py", app.read_text(encoding="utf-8") + "# edit\n")
        if changelog:
            log = self.root / "CHANGELOG.md"
            self.write("CHANGELOG.md", log.read_text(encoding="utf-8") + "- entry\n")
        if internal is not None:
            self.bump(internal)

    def commit(self, message: str) -> str:
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def run(self, script: str, *args: str) -> tuple[int, str]:
        result = subprocess.run(
            [sys.executable, str(self.root / "scripts" / script), *args],
            cwd=self.root,
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )
        output = result.stdout + result.stderr
        assert "Traceback" not in output, output
        return result.returncode, output

    def passes(self, *args: str, script: str = TRACE) -> str:
        code, output = self.run(script, *args)
        assert code == 0, output
        return output

    def fails(self, expected: str, *args: str, script: str = TRACE) -> str:
        code, output = self.run(script, *args)
        assert code == 1 and expected in output, output
        return output


@pytest.fixture()
def repo(tmp_path: Path):
    fixture = Repo(tmp_path)
    yield fixture
    # Git objects are read-only; Windows cannot delete them until they are writable.
    for path in fixture.root.rglob("*"):
        if path.is_file():
            path.chmod(path.stat().st_mode | stat.S_IWRITE)


# --- Acceptance matrix A: revision values (local mode) ---------------------


def test_a1_unchanged_revision_fails(repo):
    repo.change(internal=None)
    repo.fails("must be greater than 1.4.4.13")
    repo.passes(script=FORMAT)


@pytest.mark.parametrize("suffix", ["# comment only\n", "\n\n"], ids=["comment", "whitespace"])
def test_a2_edited_version_file_without_increase_fails(repo, suffix):
    repo.write("core/version.py", version_py() + suffix)
    repo.write("CHANGELOG.md", "# Changelog\n- entry\n")
    repo.fails("must be greater than 1.4.4.13")


def test_a2_public_version_only_edit_fails(repo):
    repo.change(internal=None)
    repo.bump(BASE, public="1.4.5")
    repo.mirrors("1.4.5")
    repo.fails("must be 1.4.5.R")
    repo.fails("must be 1.4.5.R", script=FORMAT)


@pytest.mark.parametrize("revision", ["1.4.4.14", "1.4.4.16"], ids=["A3-plus-one", "A4-skipped"])
def test_a3_a4_increase_passes(repo, revision):
    repo.change(revision)
    assert f"1.4.4.13 to {revision}" in repo.passes()
    repo.passes(script=FORMAT)


@pytest.mark.parametrize("revision", ["1.4.4.12", "1.4.4.013"], ids=["A5-decrease", "leading-zero"])
def test_a5_not_numerically_greater_fails(repo, revision):
    repo.change(revision)
    repo.fails("must be greater than 1.4.4.13")


@pytest.mark.parametrize(
    "before, after, ok", [("1.4.4.9", "1.4.4.10", True), ("1.4.4.10", "1.4.4.9", False)]
)
def test_a6_components_compare_as_integers(repo, before, after, ok):
    repo.bump(before)
    repo.commit("baseline revision")
    repo.change(after)
    if ok:
        repo.passes()
    else:
        repo.fails(f"must be greater than {before}")


def test_a7_public_release_rollover_passes(repo):
    repo.change(internal=None)
    repo.bump("1.4.5.0", public="1.4.5")
    repo.mirrors("1.4.5")
    repo.passes()
    repo.passes(script=FORMAT)


MALFORMED = {
    "three-part": ('INTERNAL_VERSION = "1.4.4"\n', "must be X.Y.Z.R"),
    "letter": ('INTERNAL_VERSION = "1.4.4.x"\n', "must be X.Y.Z.R"),
    "single-quotes": ("INTERNAL_VERSION = '1.4.4.14'\n", "top-level line written as"),
    "trailing-comment": ('INTERNAL_VERSION = "1.4.4.14"  # note\n', "top-level line written as"),
    "computed": ('INTERNAL_VERSION = "1.4.4" + ".14"\n', "top-level line written as"),
    "indented": ('if True:\n    INTERNAL_VERSION = "1.4.4.14"\n', "top-level line written as"),
    "docstring-only": ('"""\nINTERNAL_VERSION = "1.4.4.14"\n"""\n', "INTERNAL_VERSION is missing"),
    "A9-missing": ("", "INTERNAL_VERSION is missing"),
    "syntax-error": ('INTERNAL_VERSION = "1.4.4.14\n', "not valid Python"),
    "A10-twice": (
        'INTERNAL_VERSION = "1.4.4.14"\nINTERNAL_VERSION = "1.4.4.1"\n',
        "assigned more than once",
    ),
    "A10-annotated": (
        'INTERNAL_VERSION = "1.4.4.14"\nINTERNAL_VERSION: str = "1.4.4.1"\n',
        "assigned more than once",
    ),
    "A10-conditional": (
        'INTERNAL_VERSION = "1.4.4.14"\nif True:\n    INTERNAL_VERSION = "1.4.4.1"\n',
        "assigned more than once",
    ),
    "A10-augmented": (
        'INTERNAL_VERSION = "1.4.4.14"\nINTERNAL_VERSION += ".1"\n',
        "assigned more than once",
    ),
    "A10-imported": (
        'INTERNAL_VERSION = "1.4.4.14"\nfrom os import sep as INTERNAL_VERSION\n',
        "assigned more than once",
    ),
}


@pytest.mark.parametrize("assignment, message", MALFORMED.values(), ids=MALFORMED.keys())
def test_a8_a9_a10_bad_candidate_fails_both_guards(repo, assignment, message):
    repo.change(internal=None)
    repo.write("core/version.py", 'VERSION = "1.4.4"\n' + assignment)
    repo.fails(message)
    repo.fails(message, script=FORMAT)


def test_a9_deleted_version_file_fails_cleanly(repo):
    repo.change(internal=None)
    (repo.root / "core" / "version.py").unlink()
    repo.fails("core/version.py does not exist")
    repo.fails("file is missing", script=FORMAT)


def test_undecodable_version_file_fails_as_unreadable(repo):
    repo.change(internal=None)
    (repo.root / "core" / "version.py").write_bytes(b"\xff\xfe\x00")
    repo.fails("core/version.py is unreadable")
    repo.fails("file is unreadable", script=FORMAT)


@pytest.mark.parametrize(
    "baseline, message",
    [
        ('INTERNAL_VERSION = "1.4.4"\n', "must be X.Y.Z.R"),
        ('VERSION = "1.4.4"\n', "INTERNAL_VERSION is missing"),
        (None, "core/version.py does not exist"),
    ],
    ids=["malformed", "no-revision", "no-file"],
)
def test_a11_unusable_baseline_fails(repo, baseline, message):
    if baseline is None:
        (repo.root / "core" / "version.py").unlink()
    else:
        repo.write("core/version.py", baseline)
    base = repo.commit("unusable baseline")
    repo.change("1.4.4.14")
    output = repo.fails(message)
    assert "owner exception" in output
    repo.commit("candidate")
    repo.fails(message, "--base-ref", base)


def test_git_read_error_is_not_reported_as_a_missing_file(repo):
    blob = repo.git("rev-parse", "HEAD:core/version.py")
    repo.change("1.4.4.14")
    repo.commit("change")
    loose = repo.root / ".git" / "objects" / blob[:2] / blob[2:]
    loose.chmod(stat.S_IWRITE | stat.S_IREAD)
    loose.unlink()
    output = repo.fails("core/version.py is unreadable", "--base-ref", repo.base)
    assert "does not exist" not in output


def test_a12_wrong_prefix_fails_both_guards(repo):
    repo.change("1.4.5.14")
    repo.fails("must be 1.4.4.R")
    repo.fails("must be 1.4.4.R", script=FORMAT)


@pytest.mark.parametrize(
    "steps",
    [["1.4.4.14", "1.4.4.15"], ["1.4.4.12", "1.4.4.14"], ["1.4.4.15", "1.4.4.15", "1.4.4.14"]],
    ids=["A13-several-bumps", "A14-intermediate-decrease", "A14-intermediate-repeat"],
)
def test_a13_a14_only_the_diff_endpoints_are_compared(repo, steps):
    for revision in steps:
        repo.change(revision)
        repo.commit(revision)
    repo.passes("--base-ref", repo.base)


def test_a15_earlier_uncommitted_bump_covers_a_later_edit(repo):
    repo.change("1.4.4.14")
    repo.change(internal=None)
    repo.passes()


def test_validators_do_not_execute_the_version_file(repo):
    repo.change(internal=None)
    repo.write("core/version.py", version_py("1.4.4.14") + 'open("executed", "w").close()\n')
    repo.passes()
    repo.passes(script=FORMAT)
    assert not (repo.root / "executed").exists()


# --- Paths, renames and the changelog --------------------------------------


def test_missing_changelog_fails(repo):
    repo.change("1.4.4.14", changelog=False)
    repo.fails("CHANGELOG.md must be updated")


@pytest.mark.parametrize(
    "path",
    ["SOT.md", "docs/guide.md", "docs/tool.py", "license/NOTICE.md", "AGENTS.md",
     "Dockerfile", "requirements.txt"],
)
def test_exempt_and_uncovered_paths_need_no_bump(repo, path):
    before = (repo.root / path).read_text(encoding="utf-8") if (repo.root / path).exists() else ""
    repo.write(path, before + "more\n")
    assert "No code/control-surface changes" in repo.passes()


@pytest.mark.parametrize("committed", [False, True], ids=["local", "base-ref"])
def test_rename_into_docs_counts_the_old_path(repo, committed):
    repo.git("config", "diff.renames", "true")
    (repo.root / "docs").mkdir(exist_ok=True)
    repo.git("mv", "core/app.py", "docs/app.py")
    args: tuple[str, ...] = ()
    if committed:
        repo.commit("move")
        args = ("--base-ref", repo.base)
    output = repo.fails("must be greater than", *args)
    assert "- core/app.py" in output


# --- Staged, unstaged and untracked (local mode) ---------------------------


@pytest.mark.parametrize("staged", [False, True], ids=["unstaged", "staged"])
def test_s1_bump_passes_locally_and_is_invisible_to_base_ref(repo, staged):
    repo.change("1.4.4.14")
    if staged:
        repo.git("add", "-A")
    repo.passes()
    assert "No code/control-surface changes" in repo.passes("--base-ref", "HEAD")


@pytest.mark.parametrize(
    "stage",
    [["core/version.py", "CHANGELOG.md"], ["core/app.py"]],
    ids=["S2-bump-staged", "S3-control-staged"],
)
def test_s2_s3_partial_staging_is_judged_on_the_working_tree(repo, stage):
    repo.change("1.4.4.14")
    repo.git("add", *stage)
    repo.passes()


def test_s4_staged_bump_reverted_on_disk_fails(repo):
    repo.change("1.4.4.14")
    repo.git("add", "-A")
    repo.bump(BASE)
    repo.fails("must be greater than 1.4.4.13")


def test_s4_change_fully_reverted_on_disk_has_nothing_to_check(repo):
    repo.change("1.4.4.14")
    repo.git("add", "-A")
    repo.git("restore", "--source=HEAD", "--worktree", ".")
    assert "No code/control-surface changes" in repo.passes()


def test_s5_untracked_control_file_needs_a_bump(repo):
    repo.write("core/new.py", "VALUE = 2\n")
    output = repo.fails("must be greater than 1.4.4.13")
    assert "- core/new.py" in output
    repo.write("CHANGELOG.md", "# Changelog\n- entry\n")
    repo.bump("1.4.4.14")
    repo.passes()


# --- Base-ref mode ---------------------------------------------------------


def test_b1_committed_increase_passes(repo):
    repo.change("1.4.4.14")
    repo.commit("change")
    repo.passes("--base-ref", repo.base)
    assert "No code/control-surface changes" in repo.passes()


@pytest.mark.parametrize(
    "source",
    [version_py("1.4.4.12"), version_py() + "# comment only\n"],
    ids=["downgrade", "comment-only"],
)
def test_b2_committed_version_edit_without_increase_fails(repo, source):
    repo.write("core/version.py", source)
    repo.write("CHANGELOG.md", "# Changelog\n- entry\n")
    repo.commit("edit")
    repo.fails("must be greater than 1.4.4.13", "--base-ref", repo.base)


def test_b3_uncommitted_bump_does_not_count_for_base_ref(repo):
    repo.change(internal=None)
    repo.commit("change without bump")
    repo.bump("1.4.4.14")
    repo.fails("must be greater than", "--base-ref", repo.base)


def test_b3_base_ref_ignores_a_dirty_working_tree(repo):
    repo.change("1.4.4.14")
    repo.commit("change")
    repo.write("core/version.py", "not python (\n")
    repo.passes("--base-ref", repo.base)


def test_b4_invalid_base_ref_fails(repo):
    repo.fails("invalid base ref", "--base-ref", "no-such-ref")


def test_b4_missing_merge_base_fails(repo):
    repo.git("checkout", "-q", "--orphan", "unrelated")
    repo.commit("unrelated history")
    repo.fails("no merge base", "--base-ref", "main")


@pytest.mark.parametrize("revision, ok", [("1.4.4.14", True), (None, False)])
def test_divergent_branches_compare_with_the_merge_base(repo, revision, ok):
    repo.git("checkout", "-q", "-b", "feature")
    repo.git("checkout", "-q", "main")
    repo.write("core/main_only.py", "VALUE = 3\n")
    repo.bump("1.4.4.20")
    repo.commit("main moves on")
    repo.git("checkout", "-q", "feature")
    repo.change(revision)
    repo.commit("feature")
    if ok:
        assert "1.4.4.13 to 1.4.4.14" in repo.passes("--base-ref", "main")
    else:
        output = repo.fails("must be greater than 1.4.4.13", "--base-ref", "main")
        assert "main_only" not in output


def test_clean_tree_passes_without_a_historical_comparison(repo):
    assert "No code/control-surface changes" in repo.passes()
    assert "No code/control-surface changes" in repo.passes("--base-ref", "HEAD")
    repo.passes(script=FORMAT)
