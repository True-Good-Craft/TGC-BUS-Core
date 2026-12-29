# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import re
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.verify_release_artifact import VerificationError, inspect_executable, inspect_zip


REPO_ROOT = Path(__file__).resolve().parents[1]


def _read(relative: str) -> str:
    return (REPO_ROOT / relative).read_text(encoding="utf-8")


def _complete_toc() -> dict[str, object]:
    return {
        "launcher": object(),
        "PYZ.pyz": object(),
        "python311.dll": object(),
        "core/ui/shell.html": object(),
        "license/SOT.md": object(),
    }


@pytest.mark.unit
def test_spec_explicitly_defines_onefile_release_mode() -> None:
    spec = _read("BUS-Core.spec")

    assert "exclude_binaries=False" in spec
    assert "append_pkg=True" in spec
    assert "COLLECT(" not in spec


@pytest.mark.unit
def test_spec_leaves_test_tooling_out_of_the_executable() -> None:
    block = re.search(r"excludes=\[(.*?)\]", _read("BUS-Core.spec"), re.DOTALL).group(1)
    excluded = set(re.findall(r'"([^"]+)"', re.sub(r"#.*", "", block)))

    assert excluded == {"PIL", "pystray", "pytest", "_pytest", "pygments"}
    imports = re.compile(r"^\s*(?:from|import)\s+(?:pytest|_pytest|pygments)\b", re.MULTILINE)
    shipped = [REPO_ROOT / "launcher.py", *(REPO_ROOT / "core").rglob("*.py"), *(REPO_ROOT / "tgc").rglob("*.py")]
    assert not [path.name for path in shipped if imports.search(path.read_text(encoding="utf-8-sig"))]


@pytest.mark.unit
def test_build_toolchain_is_pinned_and_includes_runtime_requirements() -> None:
    requirements = _read("requirements-build.txt")
    windows_lock = _read("requirements-windows.lock.txt")

    assert "-r requirements.txt" in requirements
    for name in ("pyinstaller", "pyinstaller-hooks-contrib"):
        pin = re.search(rf"^{name}==([0-9][0-9A-Za-z.+!-]*)$", requirements, re.MULTILINE)
        assert pin, f"{name} must be exactly pinned"
        entry = rf"^{name}=={re.escape(pin[1])} \\\n\s+--hash=sha256:[0-9a-f]{{64}}"
        assert re.search(entry, windows_lock, re.MULTILINE), f"{name} pin or hash missing from Windows lock"


@pytest.mark.unit
def test_repository_source_guard_ignores_workspace_tool_environments() -> None:
    source_guard = _read("tests/test_empty_except_guard.py")

    assert '".tools"' in source_guard


@pytest.mark.unit
def test_build_script_fails_closed_around_native_and_artifact_checks() -> None:
    script = _read("scripts/build_core.ps1")

    assert "pip show pyinstaller" not in script
    assert "install --upgrade pyinstaller" not in script
    assert '"--require-hashes", "-r", $buildLock' in script
    assert 'Join-Path $ROOT "requirements-windows.lock.txt"' in script
    assert "Select-String -LiteralPath $buildLock" in script
    assert '[string]$BuildPythonPath = ""' in script
    assert 'Invoke-NativeChecked' in script
    assert 'PyInstaller onefile build' in script
    assert 'Assert-OnefileArchive' in script
    assert 'Assert-LaunchSmoke' in script
    assert script.index('-Label "unsigned-versioned"') < script.index('if ($Sign)')
    assert '-Label "signed-versioned"' in script
    assert 'Release ZIP verification' in script


@pytest.mark.unit
def test_launcher_only_executable_is_rejected(tmp_path: Path) -> None:
    candidate = tmp_path / "BUS-Core.exe"
    candidate.write_bytes(b"MZ" + b"\0" * 300_000)

    with pytest.raises(VerificationError, match="launcher-only"):
        inspect_executable(candidate)


@pytest.mark.unit
def test_complete_embedded_archive_contract_is_accepted(tmp_path: Path) -> None:
    candidate = tmp_path / "BUS-Core.exe"
    candidate.write_bytes(b"MZ" + b"\0" * 1_100_000)

    result = inspect_executable(
        candidate,
        reader_factory=lambda _path: SimpleNamespace(toc=_complete_toc()),
    )

    assert result["bytes"] == candidate.stat().st_size
    assert result["embedded_entries"] == len(_complete_toc())


@pytest.mark.integration
def test_zip_cannot_ship_only_a_launcher(tmp_path: Path) -> None:
    archive_path = tmp_path / "BUS-Core-1.4.0.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("BUS-Core-1.4.0.exe", b"MZ" + b"\0" * 300_000)
        archive.writestr("README.md", "readme")
        archive.writestr("license/SOT.md", "sot")

    with pytest.raises(VerificationError, match="launcher-only"):
        inspect_zip(archive_path, expected_exe_name="BUS-Core-1.4.0.exe")


@pytest.mark.integration
def test_zip_contains_the_verified_executable_and_required_documents(tmp_path: Path) -> None:
    executable = tmp_path / "BUS-Core-1.4.0.exe"
    executable.write_bytes(b"MZ" + b"\0" * 1_100_000)
    archive_path = tmp_path / "BUS-Core-1.4.0.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.write(executable, executable.name)
        archive.writestr("README.md", "readme")
        archive.writestr("license/SOT.md", "sot")

    result = inspect_zip(
        archive_path,
        expected_exe_name=executable.name,
        expected_exe_source=executable,
        reader_factory=lambda _path: SimpleNamespace(toc=_complete_toc()),
    )

    assert result["embedded_executable_bytes"] == executable.stat().st_size
    assert result["files"] == ["BUS-Core-1.4.0.exe", "README.md", "license/SOT.md"]


def _zip(tmp_path: Path, names: list[str]) -> Path:
    """A release ZIP with exactly these stored entry names."""
    path = tmp_path / "BUS-Core-1.4.0.zip"
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in names:
            info = zipfile.ZipInfo("placeholder")
            info.filename = name
            data = b"MZ" + b"\0" * 1_100_000 if name == "BUS-Core-1.4.0.exe" else b"x"
            archive.writestr(info, b"" if name.endswith("/") else data)
    return path


def _inspect(path: Path) -> dict[str, object]:
    return inspect_zip(
        path,
        expected_exe_name="BUS-Core-1.4.0.exe",
        reader_factory=lambda _path: SimpleNamespace(toc=_complete_toc()),
    )


GOOD_ENTRIES = ["BUS-Core-1.4.0.exe", "README.md", "license/SOT.md", "license/LICENSE"]


@pytest.mark.integration
@pytest.mark.parametrize(
    "names",
    [
        GOOD_ENTRIES,
        ["license/", *GOOD_ENTRIES],
        ["BUS-Core-1.4.0.exe", "README.md", "license\\SOT.md"],
    ],
)
def test_zip_accepts_the_release_layout(tmp_path: Path, names: list[str]) -> None:
    assert _inspect(_zip(tmp_path, names))["embedded_executable_bytes"] > 1_000_000


@pytest.mark.integration
@pytest.mark.filterwarnings("ignore:Duplicate name:UserWarning")
@pytest.mark.parametrize(
    "extra",
    [
        "BUS-Core-1.4.0.exe",
        "bus-core-1.4.0.EXE",
        "README.md",
        "readme.md",
        "README.md/",
        "license/SOT.md",
        "license/sot.md",
        "License/SOT.md",
        "license\\SOT.md",
    ],
)
def test_zip_rejects_a_repeated_required_entry(tmp_path: Path, extra: str) -> None:
    with pytest.raises(VerificationError, match="more than one entry"):
        _inspect(_zip(tmp_path, [*GOOD_ENTRIES, extra]))


@pytest.mark.integration
@pytest.mark.parametrize("missing", ["BUS-Core-1.4.0.exe", "README.md", "license/SOT.md"])
def test_zip_rejects_a_missing_required_entry(tmp_path: Path, missing: str) -> None:
    with pytest.raises(VerificationError, match="missing required entries"):
        _inspect(_zip(tmp_path, [name for name in GOOD_ENTRIES if name != missing]))


@pytest.mark.integration
@pytest.mark.parametrize(
    "names",
    [
        ["BUS-Core-1.4.0.exe", "README.md"],
        ["BUS-Core-1.4.0.exe", "readme.md", "license/SOT.md"],
        ["BUS-Core-1.4.0.exe", "README.md", "license/sot.md"],
    ],
)
def test_zip_requires_the_license_folder_and_exact_names(tmp_path: Path, names: list[str]) -> None:
    with pytest.raises(VerificationError, match="missing required entries"):
        _inspect(_zip(tmp_path, names))


@pytest.mark.integration
@pytest.mark.parametrize("extra", ["extra/", "extra\\", "extra/file.txt", "License/other.txt", "/README.md"])
def test_zip_rejects_an_unexpected_root(tmp_path: Path, extra: str) -> None:
    with pytest.raises(VerificationError, match="unexpected root entries|more than one entry"):
        _inspect(_zip(tmp_path, [*GOOD_ENTRIES, extra]))


@pytest.mark.unit
def test_build_script_inspects_the_versioned_executable_after_the_hash_gate() -> None:
    script = _read("scripts/build_core.ps1")

    call = "Assert-OnefileArchive `"
    assert script.count(call) == 2  # the unsigned versioned copy and the signed bytes
    copied = script.index("Copy-Item $exeOut $VersionedExe -Force")
    hashed = script.index("Versioned copy hash mismatch")
    inspected = script.index(call, hashed)
    assert copied < hashed < inspected < script.index('-Label "unsigned-versioned"')
    assert script.index("if ($Sign)") < script.rindex(call)
    assert '"zip",' in script and "--expected-exe-source" in script
