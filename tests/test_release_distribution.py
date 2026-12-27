# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Release distribution checks against synthetic saved evidence.

Every input is written under ``tmp_path``. Nothing is requested, built or published.
"""
from __future__ import annotations

import ast
import hashlib
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

# The scripts import each other by module name, as they do when run directly.
SCRIPT_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))
try:
    import release_distribution
    import release_preflight
finally:
    sys.path.remove(str(SCRIPT_DIR))

from core.services.update import _resolve_manifest_release

pytestmark = pytest.mark.integration

V = "2.3.4"
ZIP = f"BUS-Core-{V}.zip"
EXE = f"BUS-Core-{V}.exe"
URL = f"https://lighthouse.buscore.ca/releases/{ZIP}"
PAGE = f"https://github.com/True-Good-Craft/TGC-BUS-Core/releases/tag/v{V}"
COMMIT = "a" * 40
OTHER = "b" * 40
SIGNED = b"MZ synthetic signed executable"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _zip(entries: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return buffer.getvalue()


class Evidence:
    """One consistent release. Tests change a part and save it."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.zip = _zip({EXE: SIGNED, "README.md": b"r", "license/SOT.md": b"s"})
        dist = folder / "dist"
        dist.mkdir()
        (dist / "BUS-Core.exe").write_bytes(b"MZ unsigned")
        (dist / EXE).write_bytes(SIGNED)
        (dist / ZIP).write_bytes(self.zip)
        artifacts = release_preflight.describe_artifacts(
            dist, "BUS-Core", V, True,
            {"BUS-Core.exe": "NotSigned", EXE: "Valid", ZIP: "NotApplicable"},
        )
        self.record = {
            "schema": 1, "mode": "release", "signed": True, "public_version": V, "effective_version": V,
            "source": {
                "status": "clean", "commit": COMMIT, "changed_paths": [],
                "ignored_bundled_paths": [], "hidden_paths": [],
            },
            "artifacts": artifacts,
        }
        self.tag = f"{COMMIT}\trefs/tags/v{V}\n"
        self.release = {
            "tag_name": f"v{V}", "draft": False, "prerelease": False, "html_url": PAGE,
            "assets": [{"name": ZIP, "size": len(self.zip), "digest": f"sha256:{_sha(self.zip)}"}],
        }
        # The shape the mirror workflow writes.
        self.manifest = {
            "min_supported": V,
            "latest": {
                "version": V, "release_notes_url": PAGE, "size_bytes": len(self.zip),
                "download": {"url": URL, "sha256": _sha(self.zip), "size_bytes": len(self.zip)},
            },
            "history": [
                {"version": V, "url": URL, "release_notes_url": PAGE, "size_bytes": len(self.zip),
                 "sha256": _sha(self.zip)},
                {"version": "2.3.3", "url": URL.replace(V, "2.3.3"), "size_bytes": 5},
            ],
        }
        self.download = self.zip
        self.asset: bytes | None = None
        self.omit: set[str] = set()

    def arguments(self) -> list[str]:
        saved = {
            "record": json.dumps(self.record), "tag-ref": self.tag, "release": json.dumps(self.release),
            "manifest": self.manifest if isinstance(self.manifest, bytes) else json.dumps(self.manifest),
            "download": self.download, "asset": self.asset,
        }
        arguments = ["verify", "--version", V]
        for name, content in saved.items():
            if content is None or name in self.omit:
                if name == "record":
                    arguments.append("--without-record")
                continue
            path = self.folder / f"{name}.saved"
            path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
            arguments += [f"--{name}", str(path)]
        return arguments


@pytest.fixture
def evidence(tmp_path) -> Evidence:
    return Evidence(tmp_path)


def _run(evidence: Evidence, capsys) -> tuple[int, str]:
    code = release_distribution.main(evidence.arguments())
    return code, capsys.readouterr().out


def _snapshot(folder: Path) -> dict[str, tuple]:
    return {
        path.relative_to(folder).as_posix(): (path.stat().st_mtime_ns, path.stat().st_size)
        for path in folder.rglob("*")
    }


def test_matching_evidence_is_consistent_and_nothing_is_written(evidence, capsys):
    arguments = evidence.arguments()
    before = _snapshot(evidence.folder)

    code = release_distribution.main(arguments)
    output = capsys.readouterr().out

    assert code == 0 and "[CONSISTENT]" in output, output
    assert f"resolves to the recorded commit {COMMIT}" in output and "matches the build record" in output
    assert "Signatures were not verified" in output and "what is hosted now" in output
    assert _snapshot(evidence.folder) == before


def test_the_command_runs_on_its_own(evidence):
    result = subprocess.run(
        [sys.executable, "-B", str(SCRIPT_DIR / "release_distribution.py"), *evidence.arguments()],
        cwd=evidence.folder, capture_output=True, text=True, timeout=60,
    )

    assert result.returncode == 0, result.stdout + result.stderr


def test_the_synthetic_manifest_is_one_clients_accept(evidence):
    release = _resolve_manifest_release(evidence.manifest, "stable")

    assert (release.version, release.download_url) == (V, URL)
    assert (release.declared_sha256, release.declared_size_bytes) == (_sha(evidence.zip), len(evidence.zip))


def test_an_annotated_tag_resolves_to_its_commit(evidence, capsys):
    evidence.tag = f"{OTHER}\trefs/tags/v{V}\n{COMMIT}\trefs/tags/v{V}^{{}}\n"

    code, output = _run(evidence, capsys)

    assert code == 0, output


def test_evidence_saved_by_windows_powershell_is_read(evidence, capsys):
    arguments = evidence.arguments()
    for name in ("tag-ref", "release"):
        path = evidence.folder / f"{name}.saved"
        path.write_bytes(path.read_text(encoding="utf-8").encode("utf-16"))

    code = release_distribution.main(arguments)

    assert code == 0, capsys.readouterr().out


def test_an_asset_file_stands_in_for_an_absent_digest(evidence, capsys):
    del evidence.release["assets"][0]["digest"]
    code, output = _run(evidence, capsys)
    assert code == 2 and "no SHA-256 digest" in output, output

    evidence.asset = evidence.zip
    code, output = _run(evidence, capsys)
    assert code == 0, output

    evidence.asset = evidence.zip + b"x"
    code, output = _run(evidence, capsys)
    assert code == 1 and "release asset file" in output, output


def _record(key, value):
    return lambda e: e.record.__setitem__(key, value)


def _source(key, value):
    return lambda e: e.record["source"].__setitem__(key, value)


def _release(key, value):
    return lambda e: e.release.__setitem__(key, value)


def _asset(key, value):
    return lambda e: e.release["assets"][0].__setitem__(key, value)


def _latest(key, value):
    return lambda e: e.manifest["latest"].__setitem__(key, value)


def _manifest_download(key, value):
    return lambda e: e.manifest["latest"]["download"].__setitem__(key, value)


def _set(name, value):
    return lambda e: setattr(e, name, value(e) if callable(value) else value)


def _extra_asset(name):
    return lambda e: e.release["assets"].append({"name": name, "size": 1})


def _repeated_record_artifact(e):
    e.record["artifacts"].append(dict(e.record["artifacts"][-1]))


def _repeated_history(e):
    e.manifest["history"].append(dict(e.manifest["history"][0]))


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (_record("mode", "unsigned"), "Build record mode"),
        (_record("signed", False), "Build record signed"),
        (_record("public_version", "2.3.5"), "Build record public_version"),
        (_record("effective_version", "9.9.9"), "Build record effective_version"),
        (_source("status", "dirty"), "Build record source status"),
        (_source("changed_paths", ["core/app.py"]), "changed_paths is not empty"),
        (_source("commit", OTHER), f"the record names {OTHER}"),
        (_repeated_record_artifact, "more than once"),
        (_set("tag", f"{OTHER}\trefs/tags/v{V}\n"), "resolves to " + OTHER),
        (_set("tag", f"{COMMIT}\trefs/tags/v{V}\n" * 2), "more than once"),
        (_release("tag_name", "v2.3.5"), "Release tag_name"),
        (_release("draft", True), "Release draft"),
        (_release("prerelease", True), "Release prerelease"),
        (_release("html_url", PAGE + "x"), "Release page"),
        (_release("assets", []), "is not attached"),
        (_asset("size", 1), "ZIP size in bytes differs"),
        (_asset("digest", "sha256:" + "0" * 64), "ZIP SHA-256 differs"),
        (_extra_asset(ZIP), "more than once"),
        (_extra_asset(ZIP.lower()), "more than once"),
        (_extra_asset(f"BUS-Core-{V}-unsigned.zip"), "also has"),
        (_manifest_download("url", URL + "?x"), "latest.download.url"),
        (_manifest_download("sha256", "0" * 64), "ZIP SHA-256 differs"),
        (_manifest_download("sha256", "nonsense"), "is not a SHA-256"),
        (_manifest_download("size_bytes", 1), "ZIP size in bytes differs"),
        (_latest("size_bytes", 1), "ZIP size in bytes differs"),
        (_latest("release_notes_url", PAGE + "x"), "release_notes_url"),
        (_latest("version", "2.3"), "is not X.Y.Z"),
        (_repeated_history, "history lists"),
        (lambda e: e.manifest["history"][0].__setitem__("url", URL + "x"), "history url"),
        (lambda e: e.manifest["history"][0].__setitem__("sha256", "0" * 64), "ZIP SHA-256 differs"),
        (lambda e: e.manifest.__setitem__("channel", "test"), "channel other than stable"),
        (_set("manifest", lambda e: json.dumps(e.manifest).encode() + b" " * 65_536), "Clients read at most"),
        (_set("manifest", lambda e: b'{"latest": 1, "latest": 2}'), "repeats the key"),
        (_set("download", lambda e: e.zip + b"x"), "ZIP size in bytes differs"),
        (_set("download", b"not a zip"), "not a readable ZIP"),
        (_set("download", _zip({EXE: b"MZ other"})), "differs from the build record"),
        (_set("download", _zip({EXE: SIGNED, "extra.exe": b"x"})), "exactly one executable"),
        (_set("download", _zip({"license/" + EXE: SIGNED})), "exactly one executable"),
        (_set("download", _zip({EXE: SIGNED, EXE.lower(): SIGNED})), "repeated entry names"),
    ],
)
def test_conflicting_evidence_is_reported(evidence, capsys, change, message):
    change(evidence)

    code, output = _run(evidence, capsys)

    assert code == 1 and "[CONFLICT]" in output and message in output, output


@pytest.mark.parametrize("name", ["tag-ref", "release", "manifest", "download"])
def test_absent_evidence_is_incomplete_not_a_conflict(evidence, capsys, name):
    evidence.omit.add(name)

    code, output = _run(evidence, capsys)

    assert code == 2 and "[MISSING]" in output and "[CONFLICT]" not in output, output


@pytest.mark.parametrize(
    "change",
    [
        _set("tag", f"{COMMIT}\trefs/heads/main\n"),
        _set("manifest", lambda e: json.dumps(e.manifest).encode("utf-16")),
        _set("manifest", b"<html>"),
        lambda e: e.release.pop("assets"),
        lambda e: e.manifest["latest"].pop("download"),
        lambda e: e.record.pop("artifacts"),
        lambda e: e.record.pop("mode"),
        lambda e: e.record.pop("public_version"),
        lambda e: e.record["source"].pop("status"),
        lambda e: e.manifest["history"][0].pop("url"),
        lambda e: e.record["source"].pop("commit"),
    ],
)
def test_unusable_evidence_is_incomplete(evidence, capsys, change):
    change(evidence)

    code, output = _run(evidence, capsys)

    assert code == 2 and "[CONFLICT]" not in output, output


def _manifest_names(evidence, version):
    evidence.manifest["latest"]["version"] = version
    evidence.manifest["history"] = evidence.manifest["history"][:1]


@pytest.mark.parametrize(
    ("version", "code", "tag"), [("2.3.3", 3, "[STALE]"), ("2.10.0", 4, "[SUPERSEDED]")]
)
def test_a_manifest_on_another_version_is_stale_or_superseded(evidence, capsys, version, code, tag):
    _manifest_names(evidence, version)

    result, output = _run(evidence, capsys)

    assert result == code and tag in output and "[CONFLICT]" not in output, output


def test_a_conflict_outranks_a_stale_manifest(evidence, capsys):
    _manifest_names(evidence, "2.3.3")
    evidence.release["draft"] = True

    code, output = _run(evidence, capsys)

    assert code == 1 and "[STALE]" in output, output


def test_a_release_without_a_record_never_passes(evidence, capsys):
    evidence.omit.add("record")

    code, output = _run(evidence, capsys)
    assert code == 2 and "No build record" in output and "[CONSISTENT]" not in output, output
    assert "No record to compare" in output

    evidence.release["assets"][0]["digest"] = "sha256:" + "0" * 64
    code, output = _run(evidence, capsys)
    assert code == 1 and "ZIP SHA-256 differs" in output, output


def test_a_record_or_the_partial_mode_must_be_named(evidence):
    with pytest.raises(SystemExit) as stopped:
        release_distribution.main(["verify", "--version", V])

    assert stopped.value.code == 2


def test_the_distribution_script_has_no_network_imports():
    tree = ast.parse((SCRIPT_DIR / "release_distribution.py").read_text(encoding="utf-8"))
    imported = {
        name.split(".")[0]
        for node in ast.walk(tree)
        for name in (
            [alias.name for alias in node.names] if isinstance(node, ast.Import)
            else [node.module or ""] if isinstance(node, ast.ImportFrom) else []
        )
    }

    assert not imported & {"socket", "urllib", "http", "ssl", "ftplib", "requests", "httpx", "core"}
