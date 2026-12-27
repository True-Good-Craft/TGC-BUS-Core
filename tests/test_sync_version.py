# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Behaviour of scripts/sync_version.py on disposable mirror trees.

Every write happens under ``tmp_path``. The only case that reads the real checkout runs
``check``. Case IDs (V1-V20) follow the C04 verification matrix.
"""
from __future__ import annotations

import io
import os
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_DIR = REPO_ROOT / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))  # the tool imports its sibling validator by name
try:
    import sync_version as tool
finally:
    sys.path.remove(str(SCRIPT_DIR))

pytestmark = pytest.mark.integration

SOURCE, PYPROJECT, SOT, WINDOWS, SHELL = tool.SOURCE, *tool.TARGETS

WINDOWS_TEXT = """VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=(1, 4, 4, 0),
    prodvers=(1, 4, 4, 0),
    mask=0x3f
  ),
  kids=[
    StringFileInfo([
      StringTable(
        '040904B0',
        [
          StringStruct('CompanyName', 'Fixture Company'),
          StringStruct('FileVersion', '1.4.4'),
          StringStruct('LegalCopyright', 'Copyright (c) 2026 Fixture Company'),
          StringStruct('ProductVersion', '1.4.4')
        ]
      )
    ])
  ]
)
"""

FILES = {
    SOURCE: '# Canonical version.\nVERSION = "1.4.4"\nINTERNAL_VERSION = "1.4.4.17"\n',
    PYPROJECT: (
        '[build-system]\nrequires = ["setuptools==1.0.0"]\n\n'
        '[project]\nname = "fixture"\nversion = "1.4.4"\ndependencies = [\n    "example>=1.4.3",\n]\n'
    ),
    SOT: (
        "# SOT\n\n**Version:** v1.4.4 **Updated:** 2026-01-02 **Status:** Stable\n\n---\n\n"
        "## History\n\nRelease v1.2.1 superseded v1.2.0.\n**Version:** v1.0.0 (historical)\n"
    ),
    WINDOWS: WINDOWS_TEXT,
    SHELL: (
        "<!DOCTYPE html>\n<head>\n"
        '  <link rel="icon" type="image/svg+xml" href="favicon.svg?v=buscore-8">\n'
        '  <link rel="stylesheet" href="/ui/css/app.css?v=buscore-1.4.4">\n'
        "</head>\n<body>\n"
        '  <script type="module" src="/ui/app.js?v=buscore-1.4.4"></script>\n'
        "</body>\n"
    ),
}

# field name: (file, current text, stale text)
MIRRORS = {
    "project.version": (PYPROJECT, 'version = "1.4.4"', 'version = "1.4.3"'),
    "header version": (SOT, "**Version:** v1.4.4", "**Version:** v1.4.3"),
    "filevers": (WINDOWS, "filevers=(1, 4, 4, 0)", "filevers=(1, 4, 3, 0)"),
    "prodvers": (WINDOWS, "prodvers=(1, 4, 4, 0)", "prodvers=(1, 4, 3, 0)"),
    "FileVersion": (WINDOWS, "'FileVersion', '1.4.4'", "'FileVersion', '1.4.3'"),
    "ProductVersion": (WINDOWS, "'ProductVersion', '1.4.4'", "'ProductVersion', '1.4.3'"),
    "app.css token": (SHELL, "app.css?v=buscore-1.4.4", "app.css?v=buscore-1.4.3"),
    "app.js token": (SHELL, "app.js?v=buscore-1.4.4", "app.js?v=buscore-1.4.3"),
}


@pytest.fixture(autouse=True)
def _never_default_to_the_real_checkout(monkeypatch, tmp_path):
    monkeypatch.setattr(tool, "ROOT", tmp_path / "no-root-given")


def encode(path: str, text: str, newline: str = "\r\n", bom: bool | None = None, final: bool = True) -> bytes:
    """Mimic the Windows checkout: CRLF everywhere and a BOM on the Windows version file."""
    lines = text.split("\n")[:-1]
    endings = [("\r\n" if number % 2 else "\n") if newline == "mixed" else newline for number in range(len(lines))]
    if not final:
        endings[-1] = ""
    body = "".join(line + end for line, end in zip(lines, endings))
    if bom or (bom is None and path == WINDOWS):
        body = "\ufeff" + body
    return body.encode("utf-8")


def build(root: Path, files: dict[str, str] | None = None, **style) -> Path:
    for path, text in (files or FILES).items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(encode(path, text, **style))
    return root


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    return build(tmp_path / "tree")


def edit(root: Path, path: str, old: str, new: str) -> None:
    data = (root / path).read_bytes()
    assert data.count(old.encode("utf-8")) == 1, (path, old)
    (root / path).write_bytes(data.replace(old.encode("utf-8"), new.encode("utf-8")))


def make_stale(root: Path, *names: str) -> None:
    for name in names or MIRRORS:
        path, current, old = MIRRORS[name]
        edit(root, path, current, old)


def contents(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def stamps(root: Path) -> dict[str, tuple[int, bytes]]:
    return {name: ((root / name).stat().st_mtime_ns, data) for name, data in contents(root).items()}


def run(capsys, root: Path, mode: str) -> tuple[int, str, str]:
    capsys.readouterr()
    code = tool.main([mode], root=root)
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def assert_refused(capsys, root: Path, expected: str) -> None:
    before = stamps(root)
    for mode in ("check", "preview", "apply"):
        code, out, err = run(capsys, root, mode)
        assert (code, out) == (2, ""), (mode, err)
        assert "Nothing was written" in err and expected in err, err
    assert stamps(root) == before


# V1
def test_current_values_need_no_write(capsys, tree):
    before = stamps(tree)

    assert run(capsys, tree, "check") == (0, "In sync: 8 fields match VERSION 1.4.4.\n", "")
    assert run(capsys, tree, "preview") == (0, "", "")
    assert run(capsys, tree, "apply") == (0, "Nothing to change: 8 fields match VERSION 1.4.4.\n", "")
    assert stamps(tree) == before


# V2
@pytest.mark.parametrize("name", list(MIRRORS))
def test_each_stale_field_is_reported_and_fixed_alone(capsys, tree, name):
    current = contents(tree)
    make_stale(tree, name)
    before = stamps(tree)
    path = MIRRORS[name][0]

    code, out, _ = run(capsys, tree, "check")
    findings = out.splitlines()[:-1]
    assert code == 1 and len(findings) == 1
    assert findings[0].startswith(f"{path}:") and f" {name}: found " in findings[0]

    assert run(capsys, tree, "apply")[0] == 0
    assert contents(tree) == current
    after = stamps(tree)
    assert {file for file in before if before[file] != after[file]} == {path}


# V3
def test_all_stale_fields_are_reported_in_a_fixed_order(capsys, tree):
    current = contents(tree)
    make_stale(tree)

    code, out, _ = run(capsys, tree, "check")
    lines = out.splitlines()
    assert code == 1
    assert [line.split(": found ")[0].split(" ", 1)[1] for line in lines[:-1]] == list(MIRRORS)
    assert "SOT.md:3 header version: found 1.4.3, expected 1.4.4" in lines
    assert "scripts/_win_version_info.txt:3 filevers: found (1, 4, 3, 0), expected (1, 4, 4, 0)" in lines

    assert run(capsys, tree, "apply")[0] == 0
    assert contents(tree) == current
    assert run(capsys, tree, "check")[0] == 0


# V4
@pytest.mark.parametrize("name", list(MIRRORS))
def test_a_missing_field_stops_every_write(capsys, tree, name):
    path, current, _ = MIRRORS[name]
    other = next(candidate for candidate, value in MIRRORS.items() if value[0] != path)
    make_stale(tree, other)
    edit(tree, path, current, "")

    assert_refused(capsys, tree, f"{name}: not found")


@pytest.mark.parametrize("path", [SOURCE, *tool.TARGETS])
def test_a_missing_file_stops_every_write(capsys, tree, path):
    make_stale(tree, "project.version" if path != PYPROJECT else "app.js token")
    (tree / path).unlink()

    assert_refused(capsys, tree, f"{path}: missing or not a regular file")


def test_a_directory_in_place_of_a_target_is_refused(capsys, tree):
    (tree / SOT).unlink()
    (tree / SOT).mkdir()

    assert_refused(capsys, tree, "SOT.md: missing or not a regular file")


def test_every_unreadable_field_is_listed_together(capsys, tree):
    edit(tree, WINDOWS, "filevers=(1, 4, 4, 0)", "")
    edit(tree, SHELL, "app.js?v=buscore-1.4.4", "app.js")

    code, _, err = run(capsys, tree, "apply")

    assert code == 2 and "filevers: not found" in err and "app.js token: unreadable value" in err


# V5
@pytest.mark.parametrize("name", list(MIRRORS))
def test_a_repeated_field_is_ambiguous(capsys, tree, name):
    path, current, _ = MIRRORS[name]
    snippets = {
        "project.version": f"{current}\r\n# pad\r\nversion = 'x'",
        "header version": f"{current} {current}",
        "FileVersion": f"{current}), StringStruct({current}",
        "ProductVersion": f"{current}), StringStruct({current}",
        "app.css token": f'{current}">\r\n  <!-- <link href="/ui/css/{current}"> --',
        "app.js token": f'{current}"></script>\r\n  <!-- <script src="/ui/{current}"> --',
    }
    make_stale(tree, "filevers" if name != "filevers" else "app.js token")
    edit(tree, path, current, snippets.get(name, f"{current}, {current}"))

    expected = "pyproject.toml: not valid TOML" if name == "project.version" else f"{name}: found 2 times"
    assert_refused(capsys, tree, expected)


def test_a_second_project_table_is_refused(capsys, tree):
    edit(tree, PYPROJECT, "[build-system]", "[project]\r\n\r\n[build-system]")

    assert_refused(capsys, tree, "pyproject.toml: not valid TOML")


def test_a_version_key_outside_the_project_table_is_not_a_target(capsys, tree):
    edit(tree, PYPROJECT, 'requires = ["setuptools==1.0.0"]', 'version = "0.0.1"')

    assert run(capsys, tree, "check")[0] == 0


def test_a_project_version_the_text_rule_cannot_see_fails_the_self_check(capsys, tree):
    edit(tree, PYPROJECT, 'version = "1.4.4"', '"version" = "1.4.3"\r\nnote = """\r\nversion = "1.4.4"\r\n"""')

    assert_refused(capsys, tree, "failed their self-check")


@pytest.mark.parametrize(("path", "old", "new", "expected"), [
    (SOT, "v1.4.4 **", "v1.4.4-rc1 **", "header version: unreadable value"),
    (PYPROJECT, 'version = "1.4.4"', "version = '1.4.4'", "project.version: unreadable value"),
    (WINDOWS, "filevers=(1, 4, 4, 0)", "filevers=(1, 4, 4)", "filevers: unreadable value"),
    (WINDOWS, "prodvers=(1, 4, 4, 0)", "prodvers=(1, 4, 04, 0)", "prodvers: unreadable value"),
    (SHELL, "app.css?v=buscore-1.4.4", "app.css?v=buscore-8", "app.css token: unreadable value"),
])
def test_a_malformed_value_is_refused(capsys, tree, path, old, new, expected):
    edit(tree, path, old, new)

    assert_refused(capsys, tree, expected)


# V6
@pytest.mark.parametrize(("source", "expected"), [
    ('INTERNAL_VERSION = "1.4.4.0"\n', "VERSION is missing"),
    ('VERSION = "1.4.4"\nVERSION = "1.4.5"\n', "assigned more than once"),
    ('VERSION = "1.4"\n', "cannot be synchronized"),
    ('VERSION = "1.4.4-rc1"\n', "cannot be synchronized"),
    ('VERSION = "01.4.4"\n', "cannot be synchronized"),
    ('VERSION = "1.4.65536"\n', "cannot be synchronized"),
    ("VERSION = (\n", "not valid Python"),
])
def test_an_unusable_version_is_refused(capsys, tree, source, expected):
    make_stale(tree, "app.js token")
    (tree / SOURCE).write_bytes(source.encode("utf-8"))

    assert_refused(capsys, tree, expected)


def test_the_largest_windows_version_part_is_accepted(capsys, tree):
    edit(tree, SOURCE, 'VERSION = "1.4.4"\r\n', 'VERSION = "65535.0.0"\r\n')

    assert run(capsys, tree, "apply")[0] == 0
    assert "filevers=(65535, 0, 0, 0)" in (tree / WINDOWS).read_text(encoding="utf-8-sig")


def test_the_version_file_is_parsed_and_never_executed(capsys, tree):
    marker = tree / "executed"
    with (tree / SOURCE).open("a", encoding="utf-8") as stream:
        stream.write(f"open({str(marker)!r}, 'w').close()\n")

    assert run(capsys, tree, "apply")[0] == 0
    assert not marker.exists()


# V7
@pytest.mark.parametrize("name", ["filevers", "prodvers"])
def test_a_nonzero_fourth_number_is_stale(capsys, tree, name):
    current = contents(tree)
    edit(tree, WINDOWS, f"{name}=(1, 4, 4, 0)", f"{name}=(1, 4, 4, 17)")

    code, out, _ = run(capsys, tree, "check")
    assert code == 1 and f"{name}: found (1, 4, 4, 17), expected (1, 4, 4, 0)" in out
    assert run(capsys, tree, "apply")[0] == 0
    assert contents(tree) == current


# V8
@pytest.mark.parametrize("internal", ["1.4.4.99", "2.0.0.0"])
def test_an_internal_revision_alone_rewrites_nothing(capsys, tree, internal):
    edit(tree, SOURCE, "1.4.4.17", internal)
    before = stamps(tree)

    assert run(capsys, tree, "check")[0] == 0
    assert run(capsys, tree, "apply")[0] == 0
    assert stamps(tree) == before


# V9
def test_a_half_updated_tree_converges_and_a_second_apply_is_a_no_op(capsys, tree):
    current = contents(tree)
    make_stale(tree, "header version", "prodvers", "app.js token")

    assert run(capsys, tree, "apply")[0] == 0
    assert contents(tree) == current
    before = stamps(tree)
    assert run(capsys, tree, "apply") == (0, "Nothing to change: 8 fields match VERSION 1.4.4.\n", "")
    assert stamps(tree) == before


# V10
def test_unrelated_owner_edits_survive(capsys, tmp_path):
    edited = dict(FILES)
    edited[SHELL] = edited[SHELL].replace("favicon.svg?v=buscore-8", "favicon.svg?v=buscore-9   ")
    edited[SOT] = edited[SOT].replace("2026-01-02", "2030-12-31") + "Uncommitted owner note, v1.4.3.\n"
    edited[PYPROJECT] = edited[PYPROJECT].replace('"example>=1.4.3",', '"example>=1.4.3",\n    "other==1.4.3",')
    edited[WINDOWS] = edited[WINDOWS].replace("2026 Fixture Company", "2031 Other Company")
    root = build(tmp_path / "tree", edited)
    current = contents(root)
    make_stale(root)

    assert run(capsys, root, "apply")[0] == 0
    assert contents(root) == current


# V11
@pytest.mark.parametrize("newline", ["\n", "\r\n", "mixed"], ids=["lf", "crlf", "mixed"])
@pytest.mark.parametrize("bom", [False, True], ids=["no-bom", "bom"])
@pytest.mark.parametrize("final", [False, True], ids=["no-final-newline", "final-newline"])
def test_encoding_and_line_endings_are_preserved(capsys, tmp_path, newline, bom, final):
    files = dict(FILES)
    files[SOT] = files[SOT].replace("Stable", "Stable \u2014 caf\u00e9")
    root = build(tmp_path / "tree", files, newline=newline, bom=bom, final=final)
    current = contents(root)
    make_stale(root)

    assert run(capsys, root, "apply")[0] == 0
    assert contents(root) == current


def test_preview_survives_a_narrow_console_encoding(monkeypatch, tmp_path):
    files = dict(FILES)
    files[SOT] = files[SOT].replace("Stable", "Stable \u2014 caf\u00e9")
    root = build(tmp_path / "tree", files)
    make_stale(root, "header version")
    buffer = io.BytesIO()
    stream = io.TextIOWrapper(buffer, encoding="ascii", newline="\n")
    monkeypatch.setattr(sys, "stdout", stream)

    code = tool.main(["preview"], root=root)
    stream.flush()

    assert code == 0 and b"\\u2014 caf\\xe9" in buffer.getvalue()


# V12
@pytest.mark.parametrize("path", [SOURCE, *tool.TARGETS])
def test_invalid_utf8_is_refused(capsys, tree, path):
    make_stale(tree, "project.version")
    with (tree / path).open("ab") as stream:
        stream.write(b"\xff")

    assert_refused(capsys, tree, f"{path}: not valid UTF-8")


# V13
def test_check_and_preview_never_write_and_preview_is_stable(capsys, tree):
    make_stale(tree, "header version")
    before = stamps(tree)

    assert run(capsys, tree, "check")[0] == 1
    first = run(capsys, tree, "preview")
    assert run(capsys, tree, "preview") == first
    assert stamps(tree) == before
    assert first == (
        0,
        "--- a/SOT.md\n+++ b/SOT.md\n@@ -3 +3 @@\n"
        "-**Version:** v1.4.3 **Updated:** 2026-01-02 **Status:** Stable\n"
        "+**Version:** v1.4.4 **Updated:** 2026-01-02 **Status:** Stable\n",
        "",
    )


def fail_replacements(patch, calls_to_fail, before_call=None):
    """Raise from the numbered os.replace calls. ``before_call`` runs ahead of each call."""
    real, calls = os.replace, []

    def replace(source, target):
        calls.append(target)
        if before_call:
            before_call(len(calls))
        if len(calls) in calls_to_fail:
            raise PermissionError(13, "file is locked")
        real(source, target)

    patch.setattr(tool.os, "replace", replace)


# V14
@pytest.mark.parametrize(("owner", "function"), [("tempfile", "mkstemp"), ("os", "fsync")])
def test_a_staging_failure_leaves_every_file_alone(capsys, monkeypatch, tree, owner, function):
    make_stale(tree)
    before = stamps(tree)
    module = getattr(tool, owner)
    real, calls = getattr(module, function), []

    def fail_third(*args, **kwargs):
        calls.append(args)
        if len(calls) == 3:
            raise OSError(28, "no space left")
        return real(*args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(module, function, fail_third)
        code, out, err = run(capsys, tree, "apply")

    assert (code, out) == (3, "")
    assert "no space left" in err and "No file was left changed" in err
    assert stamps(tree) == before


# V15
@pytest.mark.parametrize("failing", [1, 2, 3, 4])
def test_a_replacement_failure_restores_earlier_files(capsys, monkeypatch, tree, failing):
    make_stale(tree)
    before = contents(tree)

    with monkeypatch.context() as patch:
        fail_replacements(patch, {failing})
        code, out, err = run(capsys, tree, "apply")

    assert (code, out) == (3, "")
    assert f"{tool.TARGETS[failing - 1]}: PermissionError" in err and "No file was left changed" in err
    assert contents(tree) == before


# V16
def test_a_failed_restore_is_reported_and_the_next_apply_converges(capsys, monkeypatch, tree):
    current = contents(tree)
    make_stale(tree)

    with monkeypatch.context() as patch:
        fail_replacements(patch, {2, 3})
        code, _, err = run(capsys, tree, "apply")

    assert code == 3 and "- pyproject.toml: could not be restored (PermissionError)." in err
    assert (tree / PYPROJECT).read_bytes() == current[PYPROJECT]
    assert set(contents(tree)) == set(current)
    assert run(capsys, tree, "apply")[0] == 0
    assert contents(tree) == current


def test_restore_does_not_overwrite_a_later_independent_edit(capsys, monkeypatch, tree):
    make_stale(tree)
    stale = contents(tree)

    def edit_first_file(call):
        if call == 2:
            with (tree / PYPROJECT).open("ab") as stream:
                stream.write(b"# independent edit\r\n")

    with monkeypatch.context() as patch:
        fail_replacements(patch, {2}, edit_first_file)
        code, _, err = run(capsys, tree, "apply")

    assert code == 3 and "- pyproject.toml: edited after apply wrote it, so it was left as found." in err
    assert (tree / PYPROJECT).read_bytes().endswith(b'"example>=1.4.3",\r\n]\r\n# independent edit\r\n')
    assert b'version = "1.4.4"' in (tree / PYPROJECT).read_bytes()
    assert {name: data for name, data in contents(tree).items() if name != PYPROJECT} == {
        name: data for name, data in stale.items() if name != PYPROJECT
    }


# V17
@pytest.mark.parametrize("path", [SOURCE, SOT, SHELL])
def test_an_edit_made_during_staging_stops_every_replacement(capsys, monkeypatch, tree, path):
    make_stale(tree)
    expected = contents(tree)
    expected[path] += b"# independent edit\r\n"
    real, calls = os.fsync, []

    def edit_then_sync(handle):
        calls.append(handle)
        if len(calls) == 1:
            (tree / path).write_bytes(expected[path])
        real(handle)

    with monkeypatch.context() as patch:
        patch.setattr(tool.os, "fsync", edit_then_sync)
        code, _, err = run(capsys, tree, "apply")

    assert code == 3 and f"{path} changed after it was read" in err
    assert contents(tree) == expected


@pytest.mark.parametrize("path", [SOURCE, SHELL])
def test_an_edit_made_between_replacements_is_kept_and_the_rest_restored(capsys, monkeypatch, tree, path):
    make_stale(tree)
    expected = contents(tree)
    expected[path] += b"# independent edit\r\n"

    def edit_later_file(call):
        if call == 1:
            (tree / path).write_bytes(expected[path])

    with monkeypatch.context() as patch:
        fail_replacements(patch, set(), edit_later_file)
        code, _, err = run(capsys, tree, "apply")

    assert code == 3 and f"{path} changed after it was read" in err
    assert contents(tree) == expected


def test_a_read_only_target_never_leaves_temporary_files(capsys, tree):
    make_stale(tree)
    stale = contents(tree)
    (tree / SOT).chmod(stat.S_IREAD)
    try:
        code, _, err = run(capsys, tree, "apply")
    finally:
        (tree / SOT).chmod(stat.S_IWRITE | stat.S_IREAD)

    assert set(contents(tree)) == set(stale)
    if os.name == "nt":  # Windows refuses to replace a read-only file.
        assert code == 3 and "SOT.md: PermissionError" in err
        assert contents(tree) == stale
    else:
        assert code == 0


# V18
def writer_output(version: str, year: str) -> str:
    """Render the version file template that scripts/build_core.ps1 writes."""
    script = (REPO_ROOT / "scripts" / "build_core.ps1").read_text(encoding="utf-8-sig")
    match = re.search(
        r'@"\n(VSVersionInfo\(.*?\n)"@ \| Set-Content -Encoding UTF8 \$versionFile',
        script.replace("\r\n", "\n"),
        re.DOTALL,
    )
    assert match, "build_core.ps1 no longer writes the version file the way this test expects"
    major, minor, patch = version.split(".")
    values = {
        "VMAJOR": major, "VMINOR": minor, "VPATCH": patch, "Version": version, "year": year,
        "Company": "Fixture Company", "Desc": "Fixture", "Name": "BUS-Core", "Product": "Fixture",
    }
    return re.sub(r"\$(\w+)", lambda found: values[found.group(1)], match.group(1))


def test_an_override_build_is_reported_and_only_its_versions_restored(capsys, tree):
    (tree / WINDOWS).write_bytes(encode(WINDOWS, writer_output("9.8.7", "2031")))

    code, out, _ = run(capsys, tree, "check")
    assert code == 1 and len(out.splitlines()) == 5
    assert run(capsys, tree, "apply")[0] == 0
    assert (tree / WINDOWS).read_bytes() == encode(WINDOWS, writer_output("1.4.4", "2031"))


# V19
@pytest.mark.parametrize("argv", [
    [], ["bump"], ["apply", "1.4.5"], ["apply", "--version", "1.4.5"], ["check", "--root", "."],
])
def test_there_is_no_implicit_apply_or_version_argument(tree, argv):
    make_stale(tree)
    before = stamps(tree)

    with pytest.raises(SystemExit) as exit_info:
        tool.main(argv, root=tree)

    assert exit_info.value.code == 2
    assert stamps(tree) == before


def test_command_line_modes_and_exit_codes(tree):
    for name in ("sync_version.py", "validate_version_governance.py"):
        shutil.copyfile(SCRIPT_DIR / name, tree / "scripts" / name)
    make_stale(tree, "app.css token")

    def cli(*args):
        return subprocess.run(
            [sys.executable, str(tree / "scripts" / "sync_version.py"), *args],
            cwd=tree.parent,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            capture_output=True,
            text=True,
            check=False,
        )

    assert [cli(mode).returncode for mode in ("check", "preview", "check", "apply", "check")] == [1, 0, 1, 0, 0]
    assert cli().returncode == 2
    (tree / SOT).unlink()
    assert cli("apply").returncode == 2


# V20
def test_the_repository_mirrors_match_the_canonical_version(capsys):
    code, out, err = run(capsys, REPO_ROOT, "check")

    assert code == 0, out + err
