# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
import pytest

from scripts import select_tests as selector

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(("path", "level"), [
    ("CHANGELOG.md", "T0"), ("README.md", "T0"),
    ("core/runtime/windows_tray.py", "T1"),
    ("core/ui/css/app.css", "T2"), ("core/api/routes/vendors.py", "T2"),
    ("tests/test_contacts.py", "T1"), ("tests/test_path_safety.py", "T1"),
    ("core/utils/pathsafe.py", "T3"),
    ("tests/conftest.py", "T3"), ("unmapped.py", "T3"),
    ("tests/test_deleted.py", "T3"), ("core/api/routes/auth.py", "T3"),
    ("core/version.py", "T3"), (".github/workflows/ci.yml", "T3"),
    ("core/services/stock_mutation.py", "T3"), ("requirements.txt", "T3"),
])
def test_risk_floor(path, level):
    result = selector.plan([path])
    assert result["level"] == level
    if level == "T3":
        assert result["commands"][0] == ["python", "-m", "pytest", "-q"]


def test_order_duplicates_and_windows_paths():
    paths = ["core/runtime/windows_tray.py", "core/api/routes/vendors.py"]
    result = selector.plan(paths)
    assert result == selector.plan([paths[1], r"core\runtime\windows_tray.py", "./core/runtime/windows_tray.py"])
    assert result["level"] == "T2"
    assert result["commands"][0][4:] == ["tests/api/test_phase1_canonical_surface.py",
                                         "tests/api/test_system_state.py", "tests/test_contacts.py",
                                         "tests/test_windows_tray.py"]


def test_critical_override_and_revision_exception():
    assert selector.plan(["core/runtime/windows_tray.py"], floor=3)["level"] == "T3"
    assert selector.plan(["core/version.py"], internal_bump=True)["level"] == "T0"
    assert selector.plan(["core/version.py", "new.py"], internal_bump=True)["level"] == "T3"


def test_missing_target_escalates(tmp_path):
    source = tmp_path / "core/runtime/windows_tray.py"
    source.parent.mkdir(parents=True)
    source.touch()
    assert selector.plan(["core/runtime/windows_tray.py"], root=tmp_path)["level"] == "T3"


@pytest.mark.parametrize("paths", [[], [""], ["../outside"], ["/tmp/path"], [r"C:\a.py"]])
def test_invalid_scope_is_rejected(paths):
    with pytest.raises(ValueError):
        selector.plan(paths)


def test_all_mapped_targets_exist():
    for table in (selector.DOCS, selector.OWNERS):
        for source, rule in table.items():
            assert (selector.ROOT / source).is_file()
            for path in (rule if table is selector.DOCS else rule[2]):
                assert (selector.ROOT / path).is_file()


def test_worktree_includes_untracked_and_both_sides_of_rename(monkeypatch):
    def fake_run(args, **kwargs):
        assert kwargs["check"]
        if "diff" in args:
            assert "--no-renames" in args
            return selector.subprocess.CompletedProcess(args, 0, b"old.py\0new.py\0")
        return selector.subprocess.CompletedProcess(args, 0, b"file with spaces.py\0")
    monkeypatch.setattr(selector.subprocess, "run", fake_run)
    assert selector.worktree_paths() == ["old.py", "new.py", "file with spaces.py"]


def test_two_components_and_explicit_escalation():
    assert selector.plan(["core/runtime/windows_tray.py", "tests/test_windows_tray.py"])["level"] == "T1"
    assert selector.plan(["core/runtime/windows_tray.py", "tests/test_contacts.py"])["level"] == "T2"
    with pytest.raises(ValueError):
        selector.plan(["README.md"], internal_bump=True)
    assert selector.plan(["README.md"], floor=3)["level"] == "T3"
