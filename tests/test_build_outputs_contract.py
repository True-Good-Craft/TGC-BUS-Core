# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Offline fixtures for the Windows build's version file and prior-output handling.

Nothing here builds or launches anything, and nothing touches the repository's
build/ or dist/. PowerShell cases run functions taken from scripts/build_core.ps1,
or a copy of the script with a stand-in interpreter, inside ``tmp_path``.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration

REPO_ROOT = Path(__file__).resolve().parents[1]
BUILD_SCRIPT = REPO_ROOT / "scripts" / "build_core.ps1"
WINDOWS_ONLY = pytest.mark.skipif(sys.platform != "win32", reason="runs Windows PowerShell")

LOAD_FUNCTIONS = r'''
$ErrorActionPreference = "Stop"
$ast = [System.Management.Automation.Language.Parser]::ParseFile($env:BUILD_SCRIPT, [ref]$null, [ref]$null)
$isFunction = { param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] }
foreach ($definition in $ast.FindAll($isFunction, $false)) {
  . ([scriptblock]::Create($definition.Extent.Text))
}
'''


def _script_text(name: str) -> str:
    return (REPO_ROOT / "scripts" / name).read_text(encoding="utf-8-sig").replace("\r\n", "\n")


def _powershell(tmp_path: Path, body: str, **variables: str) -> tuple[int, str]:
    """Run a PowerShell body with a small environment. Errors come back unwrapped."""
    harness = tmp_path / "harness.ps1"
    harness.write_text(
        "try {\n" + body + "\n} catch {\n"
        '  [Console]::Out.WriteLine("CAUGHT: " + $_.Exception.Message)\n'
        "  exit 1\n}\nexit 0\n",
        encoding="utf-8-sig",
    )
    system32 = Path(os.environ["SystemRoot"]) / "System32"
    dropped = {"PSMODULEPATH", "BUSCORE_VERSION_FILE", "BUS_UI_DIR", "BUS_DB", "BUSCORE_HOME", "BUS_DEV"}
    env = {key: value for key, value in os.environ.items() if key.upper() not in dropped}
    env.update(BUILD_SCRIPT=str(BUILD_SCRIPT), TEMP=str(tmp_path), TMP=str(tmp_path), **variables)
    result = subprocess.run(
        [
            str(system32 / "WindowsPowerShell" / "v1.0" / "powershell.exe"),
            "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(harness),
        ],
        cwd=tmp_path, env=env, stdin=subprocess.DEVNULL,
        capture_output=True, text=True, errors="replace", timeout=90,
    )
    return result.returncode, result.stdout + result.stderr


def _contents(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def _write(path: Path, data: bytes = b"x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


# --- D04a: the spec's version file -------------------------------------------------


def _spec_version_argument(root: Path) -> str:
    """Execute BUS-Core.spec with stand-ins for the PyInstaller names."""
    captured: dict[str, object] = {}

    class _Analysis:
        def __init__(self, *args, **kwargs):
            self.pure = self.scripts = self.binaries = self.datas = []

    namespace = {
        "SPECPATH": str(root),
        "Analysis": _Analysis,
        "PYZ": lambda *args, **kwargs: None,
        "EXE": lambda *args, **kwargs: captured.update(kwargs),
    }
    source = (REPO_ROOT / "BUS-Core.spec").read_text(encoding="utf-8")
    exec(compile(source, "BUS-Core.spec", "exec"), namespace)
    return str(captured["version"])


def test_direct_spec_use_reads_the_tracked_mirror(tmp_path, monkeypatch):
    monkeypatch.delenv("BUSCORE_VERSION_FILE", raising=False)

    assert Path(_spec_version_argument(tmp_path)) == tmp_path.resolve() / "scripts" / "_win_version_info.txt"


def test_scripted_build_reads_the_named_file(tmp_path, monkeypatch):
    generated = _write(tmp_path / "build" / "version-info" / "_win_version_info.txt")
    monkeypatch.setenv("BUSCORE_VERSION_FILE", str(generated))

    assert Path(_spec_version_argument(tmp_path)) == generated


def test_a_missing_named_file_is_not_replaced_by_the_mirror(tmp_path, monkeypatch):
    _write(tmp_path / "scripts" / "_win_version_info.txt")
    monkeypatch.setenv("BUSCORE_VERSION_FILE", str(tmp_path / "absent.txt"))

    with pytest.raises(FileNotFoundError, match="BUSCORE_VERSION_FILE"):
        _spec_version_argument(tmp_path)


# --- D04a: script wiring -------------------------------------------------------------


def test_the_build_never_names_the_tracked_mirror_as_a_target():
    script = _script_text("build_core.ps1")
    code = "\n".join(line for line in script.splitlines() if not line.lstrip().startswith("#"))

    assert "scripts\\_win_version_info.txt" not in code
    assert '$versionDir = Join-Path $BUILD "version-info"' in code
    cleanup = code.index("Clear-BuildOutputs -Root $ROOT -DiscardPriorOutputs:$DiscardPriorOutputs")
    generated = code.index("Set-Content -Encoding UTF8 $versionFile")
    build = code.index("Invoke-WithVersionFile -VersionFile $versionFile")
    hashed = code.index("Versioned copy hash mismatch")
    checked = code.index("Assert-VersionMetadata `\n  -Metadata")
    smoke = code.index('-Label "unsigned-versioned"')
    assert cleanup < generated < build < hashed < checked < smoke < code.index("if ($Sign) {\n  Write-Host")


@WINDOWS_ONLY
@pytest.mark.parametrize("flag", ["-Release", "-Sign"])
def test_an_override_is_refused_for_signed_builds_before_anything(tmp_path, flag):
    tree = tmp_path / "tree"
    _write(tree / "scripts" / "build_core.ps1", BUILD_SCRIPT.read_bytes())
    _write(tree / "dist" / "keep.txt")
    before = _contents(tree)

    code, output = _powershell(tmp_path, f"& $env:TARGET {flag} -Version 9.9.9",
                               TARGET=str(tree / "scripts" / "build_core.ps1"))

    assert code == 1 and "unsigned development builds only" in output, output
    assert _contents(tree) == before


@WINDOWS_ONLY
def test_an_unsigned_override_passes_the_guard(tmp_path):
    # The copy has no spec, so it stops at the first preflight check.
    tree = tmp_path / "tree"
    _write(tree / "scripts" / "build_core.ps1", BUILD_SCRIPT.read_bytes())

    code, output = _powershell(tmp_path, "& $env:TARGET -Version 9.9.9",
                               TARGET=str(tree / "scripts" / "build_core.ps1"))

    assert code == 1 and "Spec not found" in output, output


@WINDOWS_ONLY
@pytest.mark.parametrize("previous", ["", "caller-value"])
@pytest.mark.parametrize("fails", [False, True])
def test_the_version_variable_is_restored(tmp_path, previous, fails):
    generated = _write(tmp_path / "generated.txt")
    body = LOAD_FUNCTIONS + r'''
$env:BUSCORE_HOME = "caller-home"
$env:BUS_DB = "caller-db"
$env:BUS_UI_DIR = "caller-ui"
$before = $env:LOCALAPPDATA
if ($env:PREVIOUS) { $env:BUSCORE_VERSION_FILE = $env:PREVIOUS }
try {
  Invoke-WithVersionFile -VersionFile $env:GENERATED -Action {
    $expected = Join-Path (Split-Path -Parent $env:GENERATED) "analysis-profile"
    if ($env:LOCALAPPDATA -ne $expected -or $env:BUSCORE_HOME -ne (Join-Path $expected "BUSCore") -or
        $env:BUS_DB -ne (Join-Path $expected "analysis.db") -or $env:BUS_UI_DIR) { throw "unisolated" }
    [Console]::Out.WriteLine("DURING=" + $env:BUSCORE_VERSION_FILE)
    if ($env:FAILS -eq "1") { throw "action failed" }
  }
} catch { [Console]::Out.WriteLine("ACTION: " + $_.Exception.Message) }
if ($env:LOCALAPPDATA -ne $before -or $env:BUSCORE_HOME -ne "caller-home" -or
    $env:BUS_DB -ne "caller-db" -or $env:BUS_UI_DIR -ne "caller-ui") { exit 7 }
[Console]::Out.WriteLine("AFTER=" + [string](Test-Path Env:BUSCORE_VERSION_FILE) + ":" + $env:BUSCORE_VERSION_FILE)
'''
    code, output = _powershell(tmp_path, body, PREVIOUS=previous, GENERATED=str(generated),
                               FAILS="1" if fails else "0")

    assert code == 0, output
    assert f"DURING={generated}" in output
    assert f"AFTER={bool(previous)}:{previous}" in output
    assert ("ACTION: action failed" in output) is fails


@WINDOWS_ONLY
def test_a_missing_version_file_stops_before_the_action(tmp_path):
    body = LOAD_FUNCTIONS + r'''
Invoke-WithVersionFile -VersionFile $env:GENERATED -Action { [Console]::Out.WriteLine("RAN") }
'''
    code, output = _powershell(tmp_path, body, GENERATED=str(tmp_path / "absent.txt"))

    assert code == 1 and "Generated version file not found" in output and "RAN" not in output, output


# --- D04a: metadata check on synthetic metadata ----------------------------------


def _rendered(version: str, year: str) -> str:
    """The version file that scripts/build_core.ps1 would write."""
    template = re.search(r'@"\n(VSVersionInfo\(.*?\n)"@ \| Set-Content', _script_text("build_core.ps1"), re.DOTALL)
    assert template
    major, minor, patch = version.split(".")
    values = {
        "VMAJOR": major, "VMINOR": minor, "VPATCH": patch, "Version": version, "year": year,
        "Company": "Fixture Company", "Desc": "Fixture (AGPL)", "Name": "BUS-Core", "Product": "Fixture",
    }
    return re.sub(r"\$(\w+)", lambda found: values[found.group(1)], template.group(1))


CHECK_METADATA = LOAD_FUNCTIONS + r'''
$metadata = [ordered]@{
  CompanyName = "Fixture Company"; FileDescription = "Fixture (AGPL)"; FileVersion = "9.8.7"
  InternalName = "BUS-Core"; LegalCopyright = "Copyright (c) 2027 Fixture Company"
  OriginalFilename = "BUS-Core.exe"; ProductName = "Fixture"; ProductVersion = "9.8.7"
  FileMajorPart = 9; FileMinorPart = 8; FileBuildPart = 7; FilePrivatePart = 0
  ProductMajorPart = 9; ProductMinorPart = 8; ProductBuildPart = 7; ProductPrivatePart = 0
}
if ($env:FIELD) { $metadata[$env:FIELD] = $env:VALUE }
Assert-VersionMetadata -Metadata ([pscustomobject]$metadata) `
  -Strings (Get-VersionFileStrings -VersionFile $env:VERSION_FILE) -Numbers @(9, 8, 7, 0) -Label "fixture.exe"
'''


@WINDOWS_ONLY
@pytest.mark.parametrize(
    ("field", "value", "problem"),
    [
        ("", "", None),
        ("LegalCopyright", "Copyright (c) 2026 Fixture Company", "LegalCopyright is"),
        ("FileVersion", "1.4.4", "FileVersion is '1.4.4', expected '9.8.7'"),
        ("ProductName", "", "ProductName is absent"),
        ("FilePrivatePart", "1", "numeric file version is '9.8.7.1'"),
        ("ProductBuildPart", "6", "numeric product version is '9.8.6.0'"),
    ],
)
def test_built_metadata_must_match_the_generated_file(tmp_path, field, value, problem):
    # 2027 while the tracked mirror still says 2026: the year comes from the generated file.
    version_file = _write(tmp_path / "v.txt", _rendered("9.8.7", "2027").encode("utf-8-sig"))

    code, output = _powershell(tmp_path, CHECK_METADATA, FIELD=field, VALUE=value, VERSION_FILE=str(version_file))

    if problem is None:
        assert code == 0, output
    else:
        assert code == 1 and problem in output, output


@WINDOWS_ONLY
def test_a_template_without_a_field_is_refused(tmp_path):
    text = _rendered("9.8.7", "2027").replace("StringStruct('ProductName', 'Fixture'),", "")
    version_file = _write(tmp_path / "v.txt", text.encode("utf-8"))

    code, output = _powershell(tmp_path, CHECK_METADATA, VERSION_FILE=str(version_file))

    assert code == 1 and "ProductName is missing from the generated version file" in output, output


# --- D04a and D04b: the whole script against a stand-in interpreter -------------

STAND_IN = r'''
$joined = $args -join " "
if ($joined -like "*release_preflight.py*") {
  'PREFLIGHT-EVIDENCE={"schema":1}'
  exit 0
}
if ($args[0] -eq "-c") {
  if ($joined -like "*version_info*") { "3.11" }
  elseif ($joined -like "*core.version*") { "1.4.4" }
  else { "6.21.0" }
  exit 0
}
if ($args[1] -eq "PyInstaller") {
  $tree = $PSScriptRoot
  [IO.File]::WriteAllText((Join-Path $tree "seen.txt"), $env:BUSCORE_VERSION_FILE)
  New-Item -ItemType Directory -Path (Join-Path $tree "dist") -Force | Out-Null
  [IO.File]::WriteAllText((Join-Path $tree "dist\BUS-Core.exe"), "not an executable")
}
exit 0
'''


@WINDOWS_ONLY
def test_the_scripted_flow_stops_at_an_unversioned_executable(tmp_path):
    tree = tmp_path / "tree"
    _write(tree / "scripts" / "build_core.ps1", BUILD_SCRIPT.read_bytes())
    _write(tree / "scripts" / "verify_release_artifact.py")
    _write(tree / "scripts" / "release_preflight.py")
    mirror = _write(tree / "scripts" / "_win_version_info.txt", b"tracked mirror")
    _write(tree / "BUS-Core.spec")
    _write(tree / "requirements-windows.lock.txt", b"pyinstaller==6.21.0 \\\n")
    _write(tree / "stand-in.ps1", STAND_IN.encode("ascii"))
    _write(tree / "dist" / "old.txt", b"prior output")

    code, output = _powershell(
        tmp_path, "& $env:TARGET -BuildPythonPath $env:STAND_IN",
        TARGET=str(tree / "scripts" / "build_core.ps1"), STAND_IN=str(tree / "stand-in.ps1"),
    )

    assert code == 1 and "Version metadata check failed" in output, output
    assert "CompanyName is absent" in output
    generated = tree / "build" / "version-info" / "_win_version_info.txt"
    assert Path((tree / "seen.txt").read_text(encoding="utf-8")) == generated
    text = generated.read_text(encoding="utf-8-sig")
    assert "'FileVersion', '1.4.4'" in text and f"Copyright (c) {datetime.now().year} " in text
    assert mirror.read_bytes() == b"tracked mirror"
    preserved = list((tree / "dist-previous").iterdir())
    assert len(preserved) == 1 and _contents(preserved[0]) == {"old.txt": b"prior output"}
    assert not (tree / "build" / "launch-smoke").exists()


# --- D04b: preservation and cleanup ------------------------------------------------

CLEAR = LOAD_FUNCTIONS + r'''
if ($env:STAMP) { function Get-PriorOutputStamp { return $env:STAMP } }
Clear-BuildOutputs -Root $env:TREE -DiscardPriorOutputs:($env:DISCARD -eq "1")
'''


def _clear(tmp_path: Path, tree: Path, *, discard: bool = False, stamp: str = "") -> tuple[int, str]:
    return _powershell(tmp_path, CLEAR, TREE=str(tree), DISCARD="1" if discard else "0", STAMP=stamp)


def _outputs(tmp_path: Path) -> Path:
    tree = tmp_path / "tree"
    _write(tree / "build" / "BUS-Core" / "warn.txt")
    _write(tree / "dist" / "BUS-Core-1.0.0.exe", b"exe")
    _write(tree / "dist" / "_bundle" / "deep" / "license" / "SOT.md", b"sot")
    _write(tree / "dist-previous" / "older" / "kept.zip", b"older")
    return tree


@WINDOWS_ONLY
def test_no_prior_output_creates_nothing(tmp_path):
    tree = tmp_path / "tree"
    tree.mkdir()

    code, output = _clear(tmp_path, tree)

    assert code == 0, output
    assert list(tree.iterdir()) == []


@WINDOWS_ONLY
def test_an_empty_dist_is_not_archived(tmp_path):
    tree = tmp_path / "tree"
    (tree / "dist").mkdir(parents=True)

    code, output = _clear(tmp_path, tree)

    assert code == 0, output
    assert list(tree.iterdir()) == []


@WINDOWS_ONLY
def test_prior_dist_is_preserved_whole_and_older_backups_stay(tmp_path):
    tree = _outputs(tmp_path)
    prior = _contents(tree / "dist")

    code, output = _clear(tmp_path, tree)

    assert code == 0, output
    assert not (tree / "dist").exists() and not (tree / "build").exists()
    archive = tree / "dist-previous"
    new = [p for p in archive.iterdir() if p.name != "older"]
    assert len(new) == 1 and re.fullmatch(r"\d{8}T\d{9}Z", new[0].name)
    assert _contents(new[0]) == prior
    assert _contents(archive / "older") == {"kept.zip": b"older"}


@WINDOWS_ONLY
def test_discard_removes_current_outputs_only(tmp_path):
    tree = _outputs(tmp_path)

    code, output = _clear(tmp_path, tree, discard=True)

    assert code == 0, output
    assert not (tree / "dist").exists() and not (tree / "build").exists()
    assert _contents(tree / "dist-previous") == {"older/kept.zip": b"older"}


@WINDOWS_ONLY
def test_a_destination_collision_changes_nothing(tmp_path):
    tree = _outputs(tmp_path)
    before = _contents(tree)

    code, output = _clear(tmp_path, tree, stamp="older")

    assert code == 1 and "destination already exists" in output, output
    assert _contents(tree) == before


@WINDOWS_ONLY
def test_a_failed_preservation_changes_nothing(tmp_path):
    tree = _outputs(tmp_path)
    before = _contents(tree)

    # Windows will not rename a folder while a file inside it is open.
    with (tree / "dist" / "BUS-Core-1.0.0.exe").open("rb"):
        code, output = _clear(tmp_path, tree)

    assert code == 1, output
    assert _contents(tree) == before


@WINDOWS_ONLY
def test_a_failed_cleanup_stops(tmp_path):
    tree = _outputs(tmp_path)

    with (tree / "build" / "BUS-Core" / "warn.txt").open("rb"):
        code, output = _clear(tmp_path, tree)

    assert code == 1, output
    assert (tree / "build" / "BUS-Core" / "warn.txt").exists()
    assert (tree / "dist-previous" / "older" / "kept.zip").exists()
    assert len(list((tree / "dist-previous").iterdir())) == 2


@WINDOWS_ONLY
@pytest.mark.parametrize("link", ["build", "dist", "dist-previous", "build/inner", "dist/inner"])
@pytest.mark.parametrize("discard", [False, True])
def test_a_junction_is_refused_before_any_change(tmp_path, link, discard):
    tree = tmp_path / "tree"
    for name in ("build", "dist", "dist-previous"):
        if name != link:
            _write(tree / name / "file.txt", name.encode())
    outside = tmp_path / "outside"
    _write(outside / "precious.txt", b"precious")
    junction = tree / link
    subprocess.run(
        [os.environ.get("COMSPEC", "cmd.exe"), "/c", "mklink", "/J", str(junction), str(outside)],
        check=True, capture_output=True,
    )
    try:
        before = {name: _contents(tree / name) for name in ("build", "dist") if name != link}

        code, output = _clear(tmp_path, tree, discard=discard)

        assert code == 1 and "link or junction" in output, output
        assert _contents(outside) == {"precious.txt": b"precious"}
        for name, contents in before.items():
            if not link.startswith(name):
                assert _contents(tree / name) == contents
            else:
                assert (tree / name / "file.txt").read_bytes() == name.encode()
    finally:
        os.rmdir(junction)


@WINDOWS_ONLY
def test_a_file_where_a_folder_belongs_is_refused(tmp_path):
    tree = tmp_path / "tree"
    _write(tree / "build" / "file.txt")
    _write(tree / "dist", b"a file")

    code, output = _clear(tmp_path, tree, discard=True)

    assert code == 1 and "not a directory" in output, output
    assert (tree / "dist").read_bytes() == b"a file" and (tree / "build" / "file.txt").exists()


@WINDOWS_ONLY
@pytest.mark.parametrize("requested", [False, True])
def test_the_release_gate_forwards_the_discard_switch(tmp_path, requested):
    script = _script_text("release-check.ps1")
    start = script.index("  $BuildArguments = @(")
    end = script.index('  Write-Host ("[INFO] Running canonical')
    body = (
        "$BuildScript = 'build.ps1'; $VenvPython = 'python.exe'; $Release = $false\n"
        f"$DiscardPriorOutputs = ${str(requested).lower()}\n"
        + script[start:end]
        + '\n[Console]::Out.WriteLine("ARGS=" + ($BuildArguments -join "|"))'
    )

    code, output = _powershell(tmp_path, body)

    assert code == 0, output
    assert ("|-DiscardPriorOutputs" in output) is requested


def test_the_discard_switch_is_declared_and_backups_are_ignored():
    assert "[switch]$DiscardPriorOutputs" in _script_text("build_core.ps1")
    assert "[switch]$DiscardPriorOutputs" in _script_text("release-check.ps1")
    for name in (".gitignore", ".dockerignore"):
        assert "dist-previous/" in (REPO_ROOT / name).read_text(encoding="utf-8").splitlines()


def test_nothing_in_the_build_scripts_removes_the_backups():
    for name in ("build_core.ps1", "release-check.ps1"):
        for line in _script_text(name).splitlines():
            if "Remove-Item" in line:
                assert "archive" not in line.lower() and "dist-previous" not in line
