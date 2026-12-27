# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later

from __future__ import annotations

import importlib
from pathlib import Path

import pytest

from tests.conftest import reset_bus_modules

pytestmark = pytest.mark.integration


@pytest.fixture()
def modules(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "lad"))
    monkeypatch.setenv("BUS_DB", str(tmp_path / "lad" / "app" / "app.db"))

    reset_bus_modules(
        [
            "core.utils.export",
            "core.utils.pathsafe",
            "core.config.paths",
            "core.backup.crypto",
        ]
    )

    crypto = importlib.import_module("core.backup.crypto")
    export = importlib.import_module("core.utils.export")
    crypto = importlib.reload(crypto)
    export = importlib.reload(export)
    return export, crypto


@pytest.mark.parametrize(
    "dangerous_path",
    [
        "../escape.db.gcm",
        "..\\escape.db.gcm",
        "/etc/passwd",
        r"C:\Windows\System32\drivers\etc\hosts",
        r"C:Windows\System32",
        r"\\server\share\file",
        r"\\?\C:\Windows\bad",
        "//server/share/file",
        "~/.ssh/id_rsa",
        "bad\x00name",
    ],
)
def test_import_preview_and_commit_reject_paths_outside_exports(modules, dangerous_path: str):
    export_module, _crypto = modules

    preview = export_module.import_preview(dangerous_path, "pw")
    commit = export_module.import_commit(dangerous_path, "pw")

    assert preview == {"ok": False, "error": "path_out_of_roots"}
    assert commit == {"ok": False, "error": "path_out_of_roots"}


def test_stage_uploaded_backup_rejects_non_container_without_writing_disk(modules):
    export_module, _crypto = modules
    exports_dir = export_module.EXPORTS_DIR
    before = list(exports_dir.iterdir()) if exports_dir.exists() else []

    res = export_module.stage_uploaded_backup("payload.bat", b"@echo off\r\ncalc.exe\r\n")

    assert res == {"ok": False, "error": "bad_container"}
    after = list(exports_dir.iterdir()) if exports_dir.exists() else []
    assert after == before


def test_stage_uploaded_backup_normalizes_extension_for_valid_container(modules):
    export_module, crypto = modules
    blob, _ = crypto.encrypt_bytes("pw", b"SQLite format 3\x00")

    res = export_module.stage_uploaded_backup("startup.cmd", blob)

    assert res["ok"] is True
    staged_path = Path(str(res["path"]))
    assert staged_path.exists()
    assert staged_path.name.endswith(".db.gcm")
    assert not staged_path.name.endswith(".cmd")
