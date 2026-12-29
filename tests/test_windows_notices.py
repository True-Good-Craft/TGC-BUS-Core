# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Third-party notice collection and its ZIP checks, on synthetic builds only."""
from __future__ import annotations

import base64
import hashlib
import json
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import collect_windows_notices as notices
from scripts.verify_release_artifact import MAX_ZIP_ENTRIES, VerificationError, _parser, inspect_zip
from tests.test_build_outputs_contract import LOAD_FUNCTIONS, WINDOWS_ONLY, _powershell, _script_text

pytestmark = pytest.mark.integration

REPO_ROOT = Path(__file__).resolve().parents[1]
CPYTHON_LICENSE = b"PSF text\r\nbzip2 section\r\nlibffi section\r\nMicrosoft Distributable Code\r\n"
SUPPLIED = b"Synthetic upstream notice for tests.\n"
EXE = "BUS-Core-9.9.9.exe"


def _write(path: Path, data: bytes | str = b"x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data.encode("utf-8") if isinstance(data, str) else data)
    return path


def _record_hash(data: bytes) -> str:
    return "sha256=" + base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")


def _install(base: Path, name: str, version: str, files: dict[str, bytes], licence: str = "MIT") -> None:
    """A minimal installed distribution below base."""
    info = f"{name.replace('-', '_')}-{version}.dist-info"
    files = {**files, f"{info}/METADATA": f"Name: {name}\nVersion: {version}\nLicense-Expression: {licence}\n".encode()}
    for relative, data in files.items():
        _write(base / relative, data)
    rows = "".join(f"{relative},{_record_hash(data)},{len(data)}\n" for relative, data in files.items())
    _write(base / info / "RECORD", rows + f"{info}/RECORD,,\n")


class Build:
    """A synthetic finished build: installed packages, a Python base and build tables."""

    def __init__(self, tmp_path: Path) -> None:
        self.root = tmp_path / "repo"
        self.site = self.root / ".venv" / "Lib" / "site-packages"
        self.build = self.root / "build" / "BUS-Core"
        self.python = tmp_path / "python"
        _write(self.python / "LICENSE.txt", CPYTHON_LICENSE)

        _install(self.site, "alpha", "1.0", {
            "alpha/__init__.py": b"code",
            "alpha/licenses/_spdx.py": b"code, not a notice",
            "alpha-1.0.dist-info/licenses/LICENSE": b"alpha licence\r\n",
            "alpha-1.0.dist-info/licenses/NOTICE": b"alpha attribution\n",
            "alpha/LICENSE.txt": b"alpha licence\r\n",
        })
        _install(self.site, "outer", "2.0", {"outer/__init__.py": b"code", "outer-2.0.dist-info/LICENSE": b"outer\n"})
        _install(self.site / "outer" / "_vendor", "inner", "3.0", {
            "inner/__init__.py": b"code", "inner-3.0.dist-info/LICENSE": b"inner\n",
        })
        _install(self.site, "pyinstaller", "6.0", {
            "PyInstaller/rthooks/pyi_rth_x.py": b"code", "pyinstaller-6.0.dist-info/COPYING.txt": b"bootloader\n",
        })
        _install(self.site, "testonly", "4.0", {
            "testonly/__init__.py": b"code", "testonly-4.0.dist-info/LICENSE": b"never shipped\n",
        })
        self.lock = _write(self.root / "lock.txt", "alpha==1.0 \\\nouter==2.0\npyinstaller==6.0\ntestonly==4.0\n")

        _write(self.root / "scripts" / "texts" / "openssl" / "LICENSE.txt", SUPPLIED)
        self.sources = self.root / "scripts" / "sources.json"
        self.rules = [
            {"id": "bzip2", "name": "bzip2", "files": ["_bz2.pyd"], "cpython_marker": "bzip2"},
            {"id": "openssl", "name": "OpenSSL", "files": ["libcrypto-*.dll"], "supplied": [{
                "path": "texts/openssl/LICENSE.txt", "sha256": hashlib.sha256(SUPPLIED).hexdigest(),
                "for_version": "3.11.9", "origin": "synthetic",
            }]},
        ]
        self.rows = [
            ("alpha", str(self.site / "alpha" / "__init__.py"), "PYMODULE"),
            ("outer", str(self.site / "outer" / "__init__.py"), "PYMODULE"),
            ("outer._vendor.inner", str(self.site / "outer" / "_vendor" / "inner" / "__init__.py"), "PYMODULE"),
            ("pyi_rth_x", str(self.site / "PyInstaller" / "rthooks" / "pyi_rth_x.py"), "PYSOURCE"),
            ("_bz2.pyd", str(self.python / "DLLs" / "_bz2.pyd"), "EXTENSION"),
            ("libcrypto-3.dll", str(self.python / "DLLs" / "libcrypto-3.dll"), "BINARY"),
            ("core.thing", str(self.root / "core" / "thing.py"), "PYMODULE"),
            ("struct", str(self.build / "localpycs" / "struct.pyc"), "PYMODULE"),
            ("namespace", "-", "PYMODULE"),
        ]

    unconfirmed: list[dict] = []

    def write_sources(self) -> None:
        _write(self.sources, json.dumps({
            "components": self.rules, "unconfirmed": self.unconfirmed, "unresolved_provenance": ["images"],
        }))

    def run(self, out: Path, mode: str = "release") -> int:
        self.write_sources()
        _write(self.build / "PKG-00.toc", repr(("pkg", {"PYZ": False}, self.rows[:1], True)))
        _write(self.build / "PYZ-00.toc", repr(("pyz", self.rows[1:])))
        return notices.main([
            "--build-dir", str(self.build), "--out", str(out), "--mode", mode, "--root", str(self.root),
            "--sources", str(self.sources), "--lock", str(self.lock), "--site-packages", str(self.site),
            "--python-base", str(self.python), "--python-version", "3.11.9",
        ])


@pytest.fixture
def build(tmp_path, monkeypatch):
    monkeypatch.setattr(notices.shutil, "which", lambda name: None)
    return Build(tmp_path)


def _tree(path: Path) -> dict[str, bytes]:
    return {p.relative_to(path).as_posix(): p.read_bytes() for p in path.rglob("*") if p.is_file()}


def _manifest(out: Path) -> dict:
    return json.loads((out / "MANIFEST.json").read_text(encoding="utf-8"))


def test_shipped_components_are_collected_byte_for_byte(build, tmp_path):
    out = tmp_path / "notices"
    assert build.run(out) == 0

    texts = {name: data for name, data in _tree(out).items() if name not in ("MANIFEST.json", "NOTICES.md")}
    assert texts == {
        "alpha-1.0/LICENSE": b"alpha licence\r\n",
        "alpha-1.0/NOTICE": b"alpha attribution\n",
        "outer-2.0/LICENSE": b"outer\n",
        "outer-vendor-inner-3.0/LICENSE": b"inner\n",
        "pyinstaller-6.0/COPYING.txt": b"bootloader\n",
        "cpython-3.11.9/LICENSE.txt": CPYTHON_LICENSE,
        "openssl/LICENSE.txt": SUPPLIED,
    }
    manifest = _manifest(out)
    components = {component["name"]: component for component in manifest["components"]}
    assert manifest["complete"] is True and manifest["problems"] == []
    assert "testonly" not in components and "testonly" not in (out / "NOTICES.md").read_text(encoding="utf-8")
    assert components["inner"]["vendored_in"] == "outer"
    assert components["bzip2"]["covered_by"] == "cpython-3.11.9/LICENSE.txt"
    assert components["openssl"]["origins"] == ["synthetic"]
    assert components["alpha"]["files"][0]["sources"] == [
        "alpha-1.0.dist-info/licenses/LICENSE", "alpha/LICENSE.txt",
    ]
    assert str(tmp_path).replace("\\", "/") not in (out / "MANIFEST.json").read_text(encoding="utf-8")


def test_collection_is_deterministic(build, tmp_path):
    assert build.run(tmp_path / "first") == 0
    build.rows.reverse()
    assert build.run(tmp_path / "second") == 0
    assert _tree(tmp_path / "first") == _tree(tmp_path / "second")


def _no_licence(build):
    _install(build.site, "bare", "1.0", {"bare/__init__.py": b"code"})
    build.lock.write_text(build.lock.read_text() + "bare==1.0\n")
    build.rows.append(("bare", str(build.site / "bare" / "__init__.py"), "PYMODULE"))


def _no_supplied_text(build):
    build.rules[1]["supplied"] = []


def _supplied_for_other_version(build):
    build.rules[1]["supplied"][0]["for_version"] = "3.11.8"


def _supplied_altered(build):
    (build.sources.parent / "texts" / "openssl" / "LICENSE.txt").write_bytes(b"edited\n")


def _installed_licence_altered(build):
    (build.site / "outer-2.0.dist-info" / "LICENSE").write_bytes(b"edited\n")


def _installed_licence_removed(build):
    (build.site / "alpha-1.0.dist-info" / "licenses" / "NOTICE").unlink()


def _lock_disagrees(build):
    build.lock.write_text(build.lock.read_text().replace("outer==2.0", "outer==2.1"))


def _marker_absent(build):
    (build.python / "LICENSE.txt").write_bytes(b"PSF text only\n")


def _library_without_rule(build):
    build.rows.append(("mystery.dll", str(build.python / "DLLs" / "mystery.dll"), "BINARY"))


def _package_without_record(build):
    build.rows.append(("loose", str(build.site / "loose.py"), "PYMODULE"))


def _outside_known_folders(build):
    build.rows.append(("other.dll", str(build.root.parent / "elsewhere" / "other.dll"), "BINARY"))


@pytest.mark.parametrize(
    ("damage", "component", "kind"),
    [
        (_no_licence, "bare-1.0", "missing"),
        (_no_supplied_text, "openssl", "missing"),
        (_supplied_for_other_version, "openssl", "mismatched"),
        (_supplied_altered, "openssl", "mismatched"),
        (_installed_licence_altered, "outer-2.0", "altered"),
        (_installed_licence_removed, "alpha-1.0", "missing"),
        (_lock_disagrees, "outer-2.0", "mismatched"),
        (_marker_absent, "bzip2", "missing"),
        (_library_without_rule, "mystery.dll", "unattributed"),
        (_package_without_record, "loose.py", "unattributed"),
        (_outside_known_folders, "other.dll", "unattributed"),
    ],
)
def test_missing_or_mismatched_evidence_stops_a_release(build, tmp_path, capsys, damage, component, kind):
    damage(build)

    assert build.run(tmp_path / "release") == 1
    assert f"[NOTICES] {component}: {kind}:" in capsys.readouterr().out
    assert not (tmp_path / "release").exists()

    assert build.run(tmp_path / "unsigned", mode="unsigned") == 0
    manifest = _manifest(tmp_path / "unsigned")
    assert manifest["complete"] is False
    assert (component, kind) in {(p["component"], p["kind"]) for p in manifest["problems"]}
    assert "Missing or mismatched evidence" in (tmp_path / "unsigned" / "NOTICES.md").read_text(encoding="utf-8")


def test_a_shipped_package_outside_the_lock_keeps_its_notices(build, tmp_path, capsys):
    build.lock.write_text(build.lock.read_text().replace("outer==2.0\n", ""))

    assert build.run(tmp_path / "notices") == 0
    assert "shipped but not in the build lock: outer 2.0" in capsys.readouterr().out
    assert _manifest(tmp_path / "notices")["not_in_build_lock"] == ["outer 2.0"]
    assert (tmp_path / "notices" / "outer-2.0" / "LICENSE").is_file()


def test_missing_build_tables_and_a_used_output_folder_fail(build, tmp_path):
    used = tmp_path / "used"
    _write(used / "old.txt")
    assert build.run(used) == 1
    assert _tree(used) == {"old.txt": b"x"}

    (build.build / "PKG-00.toc").unlink()
    with pytest.raises(notices.NoticeError, match="PKG-00.toc"):
        notices.read_shipped(build.build)


# --- Shared texts, source readiness and the tracked inputs -------------------------


def test_shared_texts_keep_every_owner_and_unconfirmed_items_stay_visible(build, tmp_path, capsys):
    build.unconfirmed = [
        {"component": "openssl", "detail": "version taken from a build input"},
        {"component": "not-shipped", "detail": "must not appear"},
    ]
    first = build.rules[1]["supplied"][0]
    first["label"] = "crate-a-1.0__LICENSE"
    build.rules[1]["supplied"].append({**first, "label": "crate-b-2.0__LICENSE"})
    build.rules[1]["upstream_version"] = "3.0.13"
    out = tmp_path / "notices"

    assert build.run(out) == 0

    manifest = _manifest(out)
    openssl = {c["name"]: c for c in manifest["components"]}["openssl"]
    assert openssl["files"] == [{
        "path": "openssl/crate-a-1.0__LICENSE", "sha256": first["sha256"],
        "sources": ["crate-a-1.0__LICENSE", "crate-b-2.0__LICENSE"],
    }]
    assert openssl["upstream_version"] == "3.0.13" and openssl["origins"] == ["synthetic"]
    assert manifest["complete"] is True
    assert manifest["unconfirmed"] == [{"component": "openssl", "detail": "version taken from a build input"}]
    index = (out / "NOTICES.md").read_text(encoding="utf-8")
    assert "openssl/crate-a-1.0__LICENSE: crate-a-1.0__LICENSE, crate-b-2.0__LICENSE" in index
    assert "## Unconfirmed evidence" in index and "| OpenSSL | 3.0.13 |" in index
    assert "1 unconfirmed item(s)" in capsys.readouterr().out


def test_a_supplied_path_outside_the_sources_folder_is_refused(build, tmp_path, capsys):
    _write(build.root / "outside.txt", SUPPLIED)
    build.rules[1]["supplied"][0]["path"] = "../outside.txt"

    assert build.run(tmp_path / "release") == 1
    assert "outside the sources folder" in capsys.readouterr().out


def _check(build, capsys) -> tuple[int, str]:
    build.write_sources()
    code = notices.main([
        "--check-sources", "--sources", str(build.sources), "--lock", str(build.lock),
        "--python-base", str(build.python), "--python-version", "3.11.9",
    ])
    return code, capsys.readouterr().out


def _files(path: Path) -> set[str]:
    return {p.relative_to(path).as_posix() for p in path.rglob("*")}


def test_the_source_check_passes_without_a_build_and_writes_nothing(build, tmp_path, capsys):
    build.unconfirmed = [{"component": "openssl", "detail": "not proven"}]
    build.write_sources()
    before = _files(tmp_path)

    code, output = _check(build, capsys)

    assert code == 0, output
    assert "unconfirmed: openssl: not proven" in output and "Only a finished build" in output
    assert _files(tmp_path) == before and not build.build.exists()


def _lock_lacks_the_distribution(build):
    build.rules.append({"id": "beta-compiled", "name": "beta", "distributions": ["beta"], "supplied": []})


def _locked_distribution_has_no_text(build):
    build.rules.append({"id": "alpha-compiled", "name": "alpha", "distributions": ["alpha"], "supplied": []})


def _text_is_for_an_older_pin(build):
    _locked_distribution_has_no_text(build)
    build.rules[-1]["supplied"] = [{**build.rules[1]["supplied"][0], "for_version": "0.9"}]


@pytest.mark.parametrize(
    ("damage", "line"),
    [
        (_no_supplied_text, "openssl: missing: no notice text"),
        (_supplied_for_other_version, "openssl: mismatched:"),
        (_supplied_altered, "openssl: mismatched:"),
        (_lock_lacks_the_distribution, "beta-compiled: missing: the build lock does not pin beta"),
        (_locked_distribution_has_no_text, "alpha-compiled: missing: no notice text"),
        (_text_is_for_an_older_pin, "was supplied for 0.9, the build uses 1.0"),
    ],
)
def test_the_source_check_names_missing_and_stale_inputs(build, capsys, damage, line):
    damage(build)

    code, output = _check(build, capsys)

    assert code == 1 and line in output, output


def test_the_interpreter_sections_are_checked_on_windows(build, capsys):
    _marker_absent(build)

    code, output = _check(build, capsys)

    assert ("bzip2: missing:" in output) is (notices.sys.platform == "win32")
    assert code == (1 if notices.sys.platform == "win32" else 0)


def _tracked_sources() -> dict:
    return json.loads((REPO_ROOT / "scripts" / "windows_notice_sources.json").read_text(encoding="utf-8"))


def test_the_tracked_sources_file_is_usable():
    sources = _tracked_sources()
    identifiers = [rule["id"] for rule in sources["components"]]
    used = set()

    assert len(identifiers) == len(set(identifiers))
    for rule in sources["components"]:
        assert rule["name"] and (rule.get("files") or rule.get("distributions") or rule.get("tool"))
        labels = [supplied["label"] for supplied in rule.get("supplied", [])]
        assert len(labels) == len(set(labels))
        for supplied in rule.get("supplied", []):
            path = REPO_ROOT / "scripts" / supplied["path"]
            assert supplied["path"].startswith("notice_sources/") and ".." not in supplied["path"]
            assert hashlib.sha256(path.read_bytes()).hexdigest() == supplied["sha256"]
            assert supplied["origin"].startswith("https://")
            used.add(path)
    assert {item["component"] for item in sources["unconfirmed"]} <= set(identifiers)
    assert used == {p for p in (REPO_ROOT / "scripts" / "notice_sources").rglob("*") if p.is_file()}


def test_the_tracked_texts_match_the_lock_and_keep_the_two_openssl_apart():
    rules = {rule["id"]: rule for rule in _tracked_sources()["components"]}
    locked = notices._locked_versions(REPO_ROOT / "requirements-windows.lock.txt")

    for distribution in ("cryptography", "pydantic-core"):
        supplied = rules[f"{distribution}-compiled"]["supplied"]
        assert {item["for_version"] for item in supplied} == {locked[distribution]}
        assert any(item["label"].startswith("rust-std-") for item in supplied)
    assert {item["label"].split("__")[0] for item in rules["openssl"]["supplied"]} == {"openssl-3.0.13"}
    assert "openssl-4.0.1__LICENSE.txt" in {item["label"] for item in rules["cryptography-compiled"]["supplied"]}
    assert rules["openssl"]["upstream_version"] == "3.0.13"


def test_the_collected_texts_are_exempt_from_line_ending_conversion():
    attributes = (REPO_ROOT / ".gitattributes").read_text(encoding="utf-8")

    assert "scripts/notice_sources/** -text" in attributes


# --- The ZIP ----------------------------------------------------------------------


def _zip(tmp_path: Path, out: Path, change=None) -> Path:
    entries = {EXE: b"MZ" + b"\0" * 1_100_000, "README.md": b"readme", "license/SOT.md": b"sot"}
    entries.update({f"license/third-party/{name}": data for name, data in _tree(out).items()})
    if change:
        change(entries)
    path = tmp_path / "BUS-Core-9.9.9.zip"
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return path


def _inspect(path: Path, out: Path | None, require: bool = True):
    toc = dict.fromkeys(["launcher", "PYZ.pyz", "python311.dll", "core/ui/shell.html", "license/SOT.md"])
    return inspect_zip(
        path, expected_exe_name=EXE, notices_dir=out, require_complete_notices=require,
        reader_factory=lambda _path: SimpleNamespace(toc=toc),
    )


def test_the_zip_must_hold_the_collected_notices_unchanged(build, tmp_path):
    out = tmp_path / "notices"
    assert build.run(out) == 0

    result = _inspect(_zip(tmp_path, out), out)

    assert result["third_party_notices"] == {"files": 9, "complete": True}


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda e: e.pop("license/third-party/alpha-1.0/NOTICE"), "missing third-party notices"),
        (lambda e: e.pop("license/third-party/MANIFEST.json"), "missing third-party notices"),
        (lambda e: e.update({"license/third-party/alpha-1.0/LICENSE": b"alpha licence\n"}), "altered"),
        (lambda e: e.update({"license/third-party/extra.txt": b"x"}), "unlisted"),
        (lambda e: e.update({"License/Third-Party/ALPHA-1.0/NOTICE": b"x"}), "more than one entry|unexpected root"),
        (lambda e: e.update({f"license/filler-{n}": b"x" for n in range(MAX_ZIP_ENTRIES)}), "at most 256"),
    ],
)
def test_a_missing_or_altered_notice_is_rejected(build, tmp_path, change, message):
    out = tmp_path / "notices"
    assert build.run(out) == 0

    with pytest.raises(VerificationError, match=message):
        _inspect(_zip(tmp_path, out, change), out)


def test_incomplete_or_edited_notices_cannot_verify_as_a_release(build, tmp_path):
    _no_supplied_text(build)
    out = tmp_path / "notices"
    assert build.run(out, mode="unsigned") == 0
    path = _zip(tmp_path, out)

    assert _inspect(path, out, require=False)["third_party_notices"]["complete"] is False
    with pytest.raises(VerificationError, match="incomplete: openssl"):
        _inspect(path, out)
    with pytest.raises(VerificationError, match="no collected notice folder"):
        _inspect(path, None)

    (out / "outer-2.0" / "LICENSE").write_bytes(b"edited after collection\n")
    with pytest.raises(VerificationError, match="differ from their manifest"):
        _inspect(_zip(tmp_path, out), out, require=False)


def test_the_verifier_command_accepts_the_notice_arguments():
    arguments = _parser().parse_args([
        "zip", "release.zip", "--expected-exe", EXE, "--notices-dir", "notices", "--require-complete-notices",
    ])

    assert arguments.notices_dir == Path("notices") and arguments.require_complete_notices is True


def test_the_updater_limit_matches_the_verifier():
    from core.services.update_extract import MAX_ZIP_ENTRY_COUNT

    assert MAX_ZIP_ENTRIES == MAX_ZIP_ENTRY_COUNT


# --- The build script --------------------------------------------------------------


def test_notices_are_collected_before_signing_and_required_for_signed_bundles():
    script = _script_text("build_core.ps1")

    collect = script.index('-Description "Third-party notice collection"')
    assert script.index('-Label "unsigned-versioned"') < collect < script.index("Write-Host \"[INFO] Signing")
    assert '$noticeMode = if ($Sign) { "release" } else { "unsigned" }' in script
    assert "-NoticesPath $noticesPath `\n    -RequireCompleteNotices:$Sign" in script


BUNDLE = LOAD_FUNCTIONS + r'''
New-ReleaseBundle -VersionedExe (Join-Path $env:TREE "BUS-Core-9.9.9.exe") `
  -ReadmePath (Join-Path $env:TREE "README.md") -LicensePath (Join-Path $env:TREE "license") `
  -SotPath (Join-Path $env:TREE "SOT.md") -DistPath (Join-Path $env:TREE "dist") -BundleName "BUS-Core-9.9.9" `
  -PythonPath (Join-Path $env:TREE "stand-in.ps1") -VerifierPath "verifier.py" `
  -NoticesPath (Join-Path $env:TREE "notices") -RequireCompleteNotices:($env:REQUIRE -eq "1")
'''


def _bundle_tree(tmp_path: Path) -> Path:
    tree = tmp_path / "tree"
    for name in (EXE, "README.md", "SOT.md", "license/LICENSE.md", "dist/keep.txt"):
        _write(tree / name)
    _write(tree / "stand-in.ps1", '[IO.File]::WriteAllLines((Join-Path $PSScriptRoot "args.txt"), $args)\nexit 0\n')
    return tree


@WINDOWS_ONLY
@pytest.mark.parametrize("require", ["0", "1"])
def test_the_bundle_carries_the_notices_and_keeps_the_documents(tmp_path, require):
    tree = _bundle_tree(tmp_path)
    _write(tree / "notices" / "MANIFEST.json", b"{}")
    _write(tree / "notices" / "alpha-1.0" / "NOTICE", b"alpha attribution\n")

    code, output = _powershell(tmp_path, BUNDLE, TREE=str(tree), REQUIRE=require)

    assert code == 0, output
    with zipfile.ZipFile(tree / "dist" / "BUS-Core-9.9.9.zip") as archive:
        files = {n.replace("\\", "/"): archive.read(n) for n in archive.namelist() if not n.endswith(("/", "\\"))}
    assert set(files) == {
        EXE, "README.md", "license/LICENSE.md", "license/SOT.md",
        "license/third-party/MANIFEST.json", "license/third-party/alpha-1.0/NOTICE",
    }
    assert files["license/third-party/alpha-1.0/NOTICE"] == b"alpha attribution\n"
    arguments = (tree / "args.txt").read_text(encoding="utf-8-sig").splitlines()
    assert arguments[arguments.index("--notices-dir") + 1] == str(tree / "notices")
    assert ("--require-complete-notices" in arguments) is (require == "1")
    assert not (tree / "license" / "third-party").exists()


@WINDOWS_ONLY
@pytest.mark.parametrize(
    ("present", "message"),
    [([], "collected third-party notices not found"),
     (["notices/MANIFEST.json", "license/third-party/x"], "already holds a third-party folder")],
)
def test_the_bundle_refuses_without_generated_notices(tmp_path, present, message):
    tree = _bundle_tree(tmp_path)
    for name in present:
        _write(tree / name, b"{}")

    code, output = _powershell(tmp_path, BUNDLE, TREE=str(tree), REQUIRE="0")

    assert code == 1 and message in output, output
    assert not (tree / "dist" / "BUS-Core-9.9.9.zip").exists()
