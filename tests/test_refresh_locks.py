# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Behaviour of scripts/refresh_locks.py on disposable trees with a fake uv.

No case runs uv or uses a network. Every write happens under ``tmp_path``. The only case
that reads the real checkout runs ``check``.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_DIR = REPO_ROOT / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))
try:
    import refresh_locks as tool
finally:
    sys.path.remove(str(SCRIPT_DIR))

pytestmark = pytest.mark.integration

LINUX, WINDOWS, TEST_LINUX, TEST_WINDOWS, FUZZ = (target.lock for target in tool.TARGETS)
INPUTS = {
    "requirements.txt": '# policy\nfastapi>=1,<2  # floor\npywin32>=306 ; platform_system == "Windows"\n',
    "requirements-build.txt": "-r requirements.txt\npyinstaller==6.0\n",
    "requirements-test.txt": "pytest==9.0\n",
    "requirements-fuzz.txt": "atheris==3.0\n",
}
PINS = {
    LINUX: {"fastapi": "1.0"},
    WINDOWS: {"fastapi": "1.0", "pyinstaller": "6.0", "pywin32": "310"},
    TEST_LINUX: {"pytest": "9.0"},
    TEST_WINDOWS: {"pytest": "9.0"},
    FUZZ: {"atheris": "3.0"},
}


def lock(name: str, pins: dict[str, str], digit: str = "a") -> bytes:
    target = next(item for item in tool.TARGETS if item.lock == name)
    entries = "".join(
        f"{package}=={version} \\\n    --hash=sha256:{digit * 64}\n    # via fixture\n"
        for package, version in pins.items()
    )
    return f"{tool.HEADER}\n#    {target.command}\n{entries}".encode()


def crlf(data: bytes) -> bytes:
    return data.replace(b"\n", b"\r\n")


# Changes three locks: a version, a rehash, an addition and a removal.
UPDATE = {
    LINUX: lock(LINUX, {"fastapi": "1.1", "added": "2.0"}),
    WINDOWS: lock(WINDOWS, {"fastapi": "1.1", "pyinstaller": "6.0", "pywin32": "310"}),
    FUZZ: lock(FUZZ, {"atheris": "3.0"}, "b"),
}


class FakeUv:
    """Stands in for subprocess.run. By default it rewrites each seed with CRLF endings."""

    def __init__(self, outputs=None, version="0.11.33", fail_at=None, during=None):
        self.outputs, self.version, self.fail_at, self.during = outputs or {}, version, fail_at, during
        self.calls: list[tuple[list[str], Path, dict, bytes]] = []

    def __call__(self, command, cwd, env, **options):
        assert not options.get("shell")
        if command == ["uv", "--version"]:
            return subprocess.CompletedProcess(command, 0, f"uv {self.version} (fake)\n", "")
        output = Path(command[command.index("--output-file") + 1])
        seed = output.read_bytes()
        self.calls.append((command, cwd, env, seed))
        if len(self.calls) == self.fail_at:
            output.write_bytes(b"partial")
            return subprocess.CompletedProcess(command, 1, "", "no solution found")
        output.write_bytes(self.outputs.get(output.name, crlf(seed)))
        if self.during and len(self.calls) == 3:
            self.during()
        return subprocess.CompletedProcess(command, 0, "", "")


def never(*args, **kwargs):
    raise AssertionError("uv must not run")


@pytest.fixture(autouse=True)
def _no_real_uv_or_checkout(monkeypatch, tmp_path):
    monkeypatch.setattr(tool, "ROOT", tmp_path / "no-root-given")
    monkeypatch.setattr(tool, "subprocess", SimpleNamespace(run=never))


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    root = tmp_path / "tree"
    root.mkdir()
    for name, text in INPUTS.items():
        (root / name).write_bytes(crlf(text.encode()))
    for name, pins in PINS.items():  # mixed endings, like a Windows checkout
        data = lock(name, pins)
        (root / name).write_bytes(data if name in (LINUX, WINDOWS) else crlf(data))
    return root


def stamps(root: Path) -> dict[str, tuple[int, bytes]]:
    return {path.name: (path.stat().st_mtime_ns, path.read_bytes()) for path in root.iterdir()}


def edit(root: Path, name: str, old: str, new: str) -> None:
    data = (root / name).read_bytes()
    assert old.encode() in data, (name, old)
    (root / name).write_bytes(data.replace(old.encode(), new.encode(), 1))


def run(capsys, root: Path, *argv: str, uv=never) -> tuple[int, str]:
    capsys.readouterr()
    code = tool.main(list(argv), root=root, run=uv)
    captured = capsys.readouterr()
    return code, captured.out + captured.err


def test_the_real_checkout_passes_the_offline_check(capsys):
    assert run(capsys, REPO_ROOT, "check") == (0, "OK: 5 locks match their inputs and each other (offline check).\n")


@pytest.mark.parametrize(("name", "old", "new", "code", "expected"), [
    ("requirements.txt", "fastapi>=1,<2", "fastapi>=1.5", 1, "fastapi==1.0 does not satisfy"),
    ("requirements.txt", "fastapi", "-e .\r\nfastapi", 1, "unsupported requirement syntax"),
    ("requirements.txt", "platform_system ==", "platform_machine ==", 1, "unsupported requirement syntax"),
    ("requirements.txt", 'platform_system == "Windows"', 'python_version >= "3.12"', 1, f"{LINUX}: pywin32"),
    ("requirements.txt", "fastapi", "-r requirements-build.txt\r\nfastapi", 1, "recursive -r include"),
    ("requirements-build.txt", "-r requirements.txt", "-r missing.txt", 2, "missing.txt: missing"),
    (WINDOWS, "pywin32==310", "other==310", 1, "pywin32 from requirements-build.txt is not pinned"),
    (WINDOWS, "fastapi==1.0", "fastapi==1.2", 1, "Shared package fastapi has different versions"),
    (LINUX, "sha256:aaaa", "sha256:", 1, "64 lowercase hex"),
    (LINUX, "fastapi==1.0 \\", "fastapi==1.0", 1, "unsupported lock line"),
    (LINUX, "    --hash=sha256:" + "a" * 64 + "\n", "", 1, "fastapi has no hash"),
    (LINUX, "--python-version 3.12", "--python-version 3.13", 1, "header is not canonical"),
])
def test_check_reports_each_defect_offline(capsys, tree, name, old, new, code, expected):
    assert run(capsys, tree, "check")[0] == 0
    edit(tree, name, old, new)

    found, output = run(capsys, tree, "check")

    assert found == code and expected in output, output


def test_preview_compiles_the_matrix_from_seeds_in_a_clean_environment(capsys, tree, monkeypatch):
    monkeypatch.setenv("UV_INDEX_URL", "https://example.invalid/simple")
    monkeypatch.setenv("UV_UPGRADE", "1")
    before, fake = stamps(tree), FakeUv(UPDATE)

    code, output = run(capsys, tree, "preview", uv=fake)

    assert code == 0 and stamps(tree) == before
    matrix = [
        ("requirements.txt", "linux", "3.12"),
        ("requirements-build.txt", "windows", "3.11"),
        ("requirements-test.txt", "linux", "3.12"),
        ("requirements-test.txt", "windows", "3.11"),
        ("requirements-fuzz.txt", "linux", "3.12"),
    ]
    cutoff = re.match(r"Cutoff: (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) ", output)[1]
    for (command, cwd, env, seed), (source, platform, python), name in zip(fake.calls, matrix, PINS, strict=True):
        staged = command[command.index("--output-file") + 1]
        assert command == [
            "uv", "pip", "compile", source, "--python-platform", platform, "--python-version", python,
            "--generate-hashes", "--exclude-newer", cutoff, "--output-file", staged,
        ]
        assert cwd == tree and Path(staged).parent != tree
        assert seed == lock(name, PINS[name])
        assert {key: value for key, value in env.items() if key.startswith("UV_")} == {
            "UV_NO_CONFIG": "1",
            "UV_DEFAULT_INDEX": "https://pypi.org/simple",
            "UV_CUSTOM_COMPILE_COMMAND": lock(name, {}).decode().split("\n")[1].removeprefix("#    "),
        }
    for line in (
        "added added 2.0 (1 hashes)",
        "changed fastapi 1.0 -> 1.1 (hashes +0 -0)",
        "rehashed atheris 3.0 (hashes +1 -1)",
        f"{TEST_LINUX}: unchanged",
    ):
        assert line in output


@pytest.mark.parametrize("options", [
    ["--upgrade"],
    ["--upgrade-package", "fastapi", "--upgrade-package", "pytest"],
])
def test_upgrade_options_and_a_replayed_cutoff_reach_all_five(capsys, tree, options):
    fake = FakeUv()

    assert run(capsys, tree, "preview", "--cutoff", "2026-01-02T03:04:05Z", *options, uv=fake)[0] == 0

    assert len(fake.calls) == 5
    for command, *_ in fake.calls:
        assert command[command.index("--exclude-newer") + 1] == "2026-01-02T03:04:05Z"
        assert command[command.index("--output-file") + 2:] == options


@pytest.mark.parametrize("argv", [
    ["check", "--upgrade"],
    ["preview", "--upgrade", "--upgrade-package", "fastapi"],
    ["apply", "--upgrade-package", "fastapi==2"],
    ["apply", "--cutoff", "yesterday"],
])
def test_bad_usage_is_refused_before_uv_runs(tree, argv):
    with pytest.raises(SystemExit) as raised:
        tool.main(argv, root=tree, run=never)

    assert raised.value.code == 2


def missing_uv(*args, **kwargs):
    raise FileNotFoundError("uv")


@pytest.mark.parametrize("uv", [FakeUv(version="0.11.34"), missing_uv])
def test_any_other_uv_is_refused(capsys, tree, uv):
    before = stamps(tree)

    code, output = run(capsys, tree, "apply", uv=uv)

    assert code == 2 and "0.11.33" in output and stamps(tree) == before
    assert not getattr(uv, "calls", [])


def test_a_line_ending_difference_is_not_a_change(capsys, tree):
    before = stamps(tree)

    code, output = run(capsys, tree, "apply", uv=FakeUv())

    assert code == 0 and output.count(": unchanged") == 5 and stamps(tree) == before


def test_apply_rewrites_only_changed_locks_with_lf(capsys, tree):
    before = stamps(tree)

    code, output = run(capsys, tree, "apply", uv=FakeUv({name: crlf(data) for name, data in UPDATE.items()}))

    after = stamps(tree)
    assert code == 0 and "Replaced 3 of 5 locks." in output
    assert after.keys() == before.keys()
    for name in before:
        assert after[name] == before[name] if name not in UPDATE else after[name][1] == UPDATE[name]
    code, output = run(capsys, tree, "apply", uv=FakeUv({name: lock(name, {**PINS[name]}) for name in (LINUX, WINDOWS)}))
    assert code == 0 and "removed added 2.0" in output


@pytest.mark.parametrize("position", range(1, 6))
def test_a_failure_at_any_resolution_changes_nothing(capsys, tree, position):
    before, fake = stamps(tree), FakeUv(UPDATE, fail_at=position)

    code, output = run(capsys, tree, "apply", uv=fake)

    assert code == 2 and "no solution found" in output and tool.TARGETS[position - 1].lock in output
    assert len(fake.calls) == position and stamps(tree) == before


@pytest.mark.parametrize(("name", "result"), [
    (FUZZ, b""),
    (FUZZ, b"\xff"),
    (FUZZ, lock(FUZZ, {"atheris": "3.0"}).replace(b"#    uv", b"#    other")),
    (FUZZ, lock(FUZZ, {"atheris": "3.0"}).split(b"    --hash")[0]),
    (FUZZ, lock(FUZZ, {"atheris": "4.0"})),
    (WINDOWS, lock(WINDOWS, PINS[LINUX])),
    (WINDOWS, lock(WINDOWS, {**PINS[WINDOWS], "fastapi": "1.3"})),
])
def test_a_malformed_result_changes_nothing(capsys, tree, name, result):
    before = stamps(tree)

    code, output = run(capsys, tree, "apply", uv=FakeUv({**UPDATE, name: result}))

    assert code == 2 and "Nothing was written" in output and stamps(tree) == before


@pytest.mark.parametrize("name", ["requirements.txt", TEST_WINDOWS])
def test_an_edit_during_resolution_stops_the_write(capsys, tree, name):
    path = tree / name
    edited = path.read_bytes() + b"# owner note\n"

    code, output = run(capsys, tree, "apply", uv=FakeUv(UPDATE, during=lambda: path.write_bytes(edited)))

    assert code == 2 and f"{name} changed" in output
    assert path.read_bytes() == edited and (tree / LINUX).read_bytes() == lock(LINUX, PINS[LINUX])


def break_replace(monkeypatch, at: set[int], before_failing=lambda: None):
    """Make the numbered os.replace calls fail."""
    real, count = os.replace, []

    def replace(source, target):
        count.append(target)
        if len(count) in at:
            before_failing()
            raise PermissionError("locked by another process")
        real(source, target)

    monkeypatch.setattr(tool.os, "replace", replace)


def leftovers(root: Path) -> list[Path]:
    return [path for path in root.iterdir() if path.name.startswith(".")]


@pytest.mark.parametrize("position", [1, 2, 3])
def test_a_failed_replacement_restores_every_lock(capsys, tree, monkeypatch, position):
    before = {name: data for name, (_, data) in stamps(tree).items()}
    break_replace(monkeypatch, {position})

    code, output = run(capsys, tree, "apply", uv=FakeUv(UPDATE))

    assert code == 3 and "No file was left changed" in output
    assert {name: data for name, (_, data) in stamps(tree).items()} == before


def test_rollback_keeps_a_later_user_edit_and_the_original_copy(capsys, tree, monkeypatch):
    break_replace(monkeypatch, {2}, lambda: (tree / LINUX).write_bytes(b"owner edit\n"))

    code, output = run(capsys, tree, "apply", uv=FakeUv(UPDATE))

    assert code == 3 and "Recovery is incomplete" in output and "edited after apply" in output
    assert (tree / LINUX).read_bytes() == b"owner edit\n"
    [copy] = leftovers(tree)
    assert copy.read_bytes() == lock(LINUX, PINS[LINUX]) and str(copy) in output


def test_a_failed_restore_keeps_the_original_copy(capsys, tree, monkeypatch):
    break_replace(monkeypatch, {2, 3})

    code, output = run(capsys, tree, "apply", uv=FakeUv(UPDATE))

    assert code == 3 and "not restored" in output
    [copy] = leftovers(tree)
    assert copy.read_bytes() == lock(LINUX, PINS[LINUX]) and str(copy) in output


def test_an_edit_during_replacement_rolls_back(capsys, tree, monkeypatch):
    real = os.replace

    def replace(source, target):
        real(source, target)
        if Path(target).name == LINUX and Path(source).suffix == ".new":
            (tree / "requirements.txt").write_bytes(b"fastapi\n")

    monkeypatch.setattr(tool.os, "replace", replace)

    code, output = run(capsys, tree, "apply", uv=FakeUv(UPDATE))

    assert code == 3 and "requirements.txt changed" in output
    assert (tree / LINUX).read_bytes() == lock(LINUX, PINS[LINUX]) and not leftovers(tree)
