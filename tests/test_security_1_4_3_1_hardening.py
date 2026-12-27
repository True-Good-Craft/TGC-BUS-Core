# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later

from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from core.services.capabilities.registry import CapabilityRegistry
from scripts import check_spdx_headers


def _bootstrap_unclaimed_cookie(client) -> dict[str, str]:
    resp = client.get("/session/token")
    assert resp.status_code == 200
    token = resp.json()["token"]
    return {"Cookie": f"bus_session={token}"}


@pytest.mark.api
@pytest.mark.parametrize(
    "bad_headers",
    [
        {"Origin": "http://127.0.0.1:3000"},
        {"Origin": "http://localhost:3000"},
        {"Origin": "http://evil.example"},
        {"Origin": "null"},
        {"Sec-Fetch-Site": "cross-site"},
        {"Sec-Fetch-Site": "same-site"},
    ],
)
@pytest.mark.parametrize(
    "path",
    [
        "/app/system/start-fresh",
        "/server/restart",
        "/app/update/stage",
        "/auth/logout",
    ],
)
def test_csrf_origin_guard_blocks_cross_port_and_cross_site_posts(bus_client, bad_headers, path):
    client = bus_client["client"]
    cookies = _bootstrap_unclaimed_cookie(client)

    resp = client.post(path, headers={**cookies, **bad_headers})

    assert resp.status_code == 403
    assert resp.json()["detail"]["error"] == "origin_not_allowed"


@pytest.mark.api
def test_csrf_origin_guard_blocks_cross_port_multipart_backup_upload(bus_client):
    client = bus_client["client"]
    cookies = _bootstrap_unclaimed_cookie(client)

    resp = client.post(
        "/app/db/import/upload",
        headers={**cookies, "Origin": "http://127.0.0.1:5173", "Sec-Fetch-Site": "same-site"},
        files={"file": ("backup.db.gcm", b"BUSCDBK\x00" + b"\x01\x02" + b"0" * 64, "application/octet-stream")},
    )

    assert resp.status_code == 403
    assert resp.json()["detail"]["error"] == "origin_not_allowed"


@pytest.mark.api
def test_same_origin_post_is_allowed_by_csrf_guard(bus_client):
    client = bus_client["client"]
    cookies = _bootstrap_unclaimed_cookie(client)
    base = str(client.base_url).rstrip("/")

    resp = client.post(
        "/auth/logout",
        headers={**cookies, "Origin": base, "Sec-Fetch-Site": "same-origin"},
    )

    assert resp.status_code == 200
    assert resp.json() == {"ok": True}


@pytest.mark.api
def test_public_update_check_blocks_cross_site_fetch_metadata_only(bus_client, monkeypatch):
    client = bus_client["client"]
    from core.api.routes import update as update_routes

    monkeypatch.setattr(
        update_routes,
        "_run_update_check",
        lambda source: {
            "current_version": "1.4.3",
            "latest_version": "1.4.3",
            "update_available": False,
            "download_url": None,
            "error_code": None,
            "error_message": None,
            "check_source": source,
            "check_performed": True,
            "skip_reason": None,
        },
    )

    blocked_cross = client.get("/app/update/check?source=manual", headers={"Sec-Fetch-Site": "cross-site"})
    blocked_port = client.get("/app/update/check?source=manual", headers={"Sec-Fetch-Site": "same-site"})
    allowed_same = client.get("/app/update/check?source=startup", headers={"Sec-Fetch-Site": "same-origin"})

    assert blocked_cross.status_code == 403
    assert blocked_port.status_code == 403
    assert allowed_same.status_code == 200


@pytest.mark.api
def test_brand_repo_root_mount_is_removed_and_favicon_works(bus_client):
    client = bus_client["client"]
    cookies = _bootstrap_unclaimed_cookie(client)

    for probe in ("/brand/.env", "/brand/pyproject.toml", "/brand/README.md"):
        anon = client.get(probe)
        authed = client.get(probe, headers=cookies)
        assert anon.status_code in {401, 404}
        assert authed.status_code == 404

    fav = client.get("/favicon.ico")
    assert fav.status_code == 200
    assert fav.content[:4] == b"\x00\x00\x01\x00"


@pytest.mark.api
@pytest.mark.parametrize(
    "forbidden_root",
    [
        r"C:\Windows\System32",
        r"C:\Users\alice\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\Startup",
        r"C:\Users\alice",
        "/",
        "/etc",
        "/home/alice/.ssh",
    ],
)
def test_reader_settings_reject_sensitive_local_roots(bus_client, forbidden_root):
    client = bus_client["client"]
    cookies = _bootstrap_unclaimed_cookie(client)

    resp = client.post(
        "/settings/reader",
        headers=cookies,
        json={"local_roots": [forbidden_root]},
    )

    assert resp.status_code == 400


@pytest.mark.integration
def test_plans_commit_routes_through_pathsafe_and_rejects_hardlink(tmp_path, monkeypatch):
    from core.plans import commit as plan_commit
    from core.plans.model import Action, ActionKind, Plan

    repo_root = Path(__file__).resolve().parents[1]
    commit_source = (repo_root / "core/plans/commit.py").read_text(encoding="utf-8")
    assert "resolve_path_under_roots" in commit_source
    assert "os.path.abspath(" not in commit_source
    assert "os.path.commonpath(" not in commit_source
    assert "os.link(" not in commit_source

    allowed = tmp_path / "allowed"
    allowed.mkdir()
    src = allowed / "a.txt"
    src.write_text("ok", encoding="utf-8")
    monkeypatch.setattr(plan_commit, "get_allowed_local_roots", lambda: [str(allowed)])

    plan = Plan(
        id="hl-1",
        source="test",
        title="hardlink blocked",
        actions=[
            Action(
                id="a1",
                kind=ActionKind.HARDLINK,
                meta={"src_path": str(src), "dst_path": str(allowed / "b.txt")},
            )
        ],
    )
    out = plan_commit.commit_local(plan)
    assert out["ok"] is False
    assert out["results"][0]["status"] == "error"
    assert not (allowed / "b.txt").exists()


@pytest.mark.integration
def test_start_fresh_snapshots_db_and_requires_owner_password_when_claimed(bus_client):
    client = bus_client["client"]
    setup = client.post(
        "/auth/setup-owner",
        json={"username": "jamie", "password": "correct-horse-battery"},
    )
    assert setup.status_code == 200
    auth_cookie = setup.cookies.get("bus_auth_session")
    headers = {"Cookie": f"bus_auth_session={auth_cookie}"}

    # Without owner_password -> 409 fail-closed; claimed owner remains intact.
    denied = client.post("/app/system/start-fresh", headers=headers, json={})
    assert denied.status_code == 409
    assert denied.json()["detail"]["error"] == "owner_confirmation_required"

    wrong_pw = client.post(
        "/app/system/start-fresh",
        headers=headers,
        json={"owner_password": "wrong-password-attempt"},
    )
    assert wrong_pw.status_code == 409

    state_still_claimed = client.get("/auth/state")
    assert state_still_claimed.json()["mode"] == "claimed"

    # With verified owner_password -> pre-reset backup created and reset succeeds.
    from core.appdata.paths import resolve_db_path

    active_db = Path(resolve_db_path())
    approved = client.post(
        "/app/system/start-fresh",
        headers=headers,
        json={"owner_password": "correct-horse-battery"},
    )
    assert approved.status_code == 200
    assert approved.json() == {"ok": True, "restart_required": True}
    backups = list((active_db.parent / "backups").glob("pre-start-fresh-*.db"))
    assert len(backups) >= 1
    assert client.get("/auth/state").json()["mode"] == "unclaimed"


@pytest.mark.integration
def test_start_fresh_keeps_database_when_snapshot_fails(bus_client, monkeypatch):
    from core.api.routes import system_state
    from core.appdata.paths import resolve_db_path

    client = bus_client["client"]
    cookies = _bootstrap_unclaimed_cookie(client)
    active_db = Path(resolve_db_path())
    with closing(sqlite3.connect(active_db)) as con:
        con.execute("CREATE TABLE reset_marker (id INTEGER)")
        con.commit()

    def _fail(_prod_db):
        raise OSError("disk full")

    monkeypatch.setattr(system_state, "_snapshot_existing_prod_db", _fail)
    resp = client.post("/app/system/start-fresh", headers=cookies, json={})

    assert resp.status_code == 500
    with closing(sqlite3.connect(active_db)) as con:
        assert con.execute("SELECT 1 FROM sqlite_master WHERE name = 'reset_marker'").fetchone()


@pytest.mark.unit
def test_disallowed_saved_local_root_is_ignored_with_warning(caplog):
    from core.settings.reader_state import _sanitize_roots

    with caplog.at_level("WARNING", logger="core.settings.reader_state"):
        assert _sanitize_roots(["/etc"]) == []

    assert "local_root_forbidden" in caplog.text


@pytest.mark.unit
def test_capability_manifest_reports_agpl_and_validates_hmac(tmp_path, monkeypatch):
    import importlib

    monkeypatch.setenv("BUSCORE_HOME", str(tmp_path / "bus_home"))
    reg_mod = importlib.import_module("core.services.capabilities.registry")

    monkeypatch.setattr(reg_mod, "MANIFEST_PATH", tmp_path / "bus_home" / "state" / "system_manifest.json")
    monkeypatch.setattr(reg_mod, "KEY_PATH", tmp_path / "bus_home" / "state" / "capabilities_hmac.key")

    reg = CapabilityRegistry()
    emitted = reg.emit_manifest()

    assert emitted["license"] == {
        "core": "AGPL-3.0-or-later",
        "core_url": "https://www.gnu.org/licenses/agpl-3.0.html",
    }
    assert reg.validate_signature(emitted) is True


@pytest.mark.unit
def test_spdx_headers_and_license_consolidation_clean():
    repo_root = Path(__file__).resolve().parents[1]
    assert check_spdx_headers.check_all() == []

    root_license = (repo_root / "LICENSE.txt").read_text(encoding="utf-8")
    packaged_md = (repo_root / "license" / "LICENSE.md").read_text(encoding="utf-8")
    packaged_txt = (repo_root / "license" / "LICENSE-AGPL-3.0.txt").read_text(encoding="utf-8")
    assert root_license.replace("\r\n", "\n") == packaged_md.replace("\r\n", "\n")
    assert root_license.replace("\r\n", "\n") == packaged_txt.replace("\r\n", "\n")
    assert "and/or modify the software." in packaged_md

    assert not (repo_root / "core" / "LICENSE").exists()
    assert not (repo_root / "core" / "NOTICE").exists()
    for plugin in ("google_drive", "notion", "reader"):
        assert not (repo_root / "plugins" / plugin / "LICENSE").exists()


@pytest.mark.unit
def test_local_root_checks_resolved_destination(tmp_path, monkeypatch):
    from core.settings.reader_state import validate_allowed_local_root

    folder = tmp_path / "Shop files"
    assert validate_allowed_local_root(folder) == str(folder.resolve())
    original = Path.resolve
    protected = tmp_path / ".ssh"
    monkeypatch.setattr(Path, "resolve", lambda self, **kw: protected if self == folder else original(self, **kw))
    with pytest.raises(ValueError, match="local_root_forbidden"):
        validate_allowed_local_root(folder)


@pytest.mark.unit
def test_upload_response_is_limited_to_public_fields(monkeypatch):
    import asyncio
    from io import BytesIO
    from fastapi import HTTPException, UploadFile
    from core.api import http

    def upload(result):
        monkeypatch.setattr(http, "stage_uploaded_backup", lambda *_: result)
        return asyncio.run(http.app_import_upload(UploadFile(file=BytesIO(b"test"), filename="test.db.gcm")))

    success = {"ok": True, "path": "test.db.gcm", "bytes_written": 4}
    assert upload(dict(success, debug="private")) == success
    for value, expected in (("private", "upload_failed"), ("incompatible_schema", "incompatible_schema")):
        with pytest.raises(HTTPException) as caught:
            upload({"ok": False, "error": value})
        assert caught.value.status_code == 400
        assert caught.value.detail == {"error": expected}
