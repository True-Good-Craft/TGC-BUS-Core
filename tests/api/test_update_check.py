# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import json
import time
import pytest
from _httpx_stub import Client as StubHttpxClient
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from core.config.manager import Config, UpdatesConfig
from core.runtime.manifest_keys import ManifestPublicKeyPolicy, PRODUCTION_MANIFEST_PUBLIC_KEY_ID, active_manifest_public_keys
from core.runtime.manifest_trust import canonicalize_manifest_payload
from core.services.update import REQUEST_TIMEOUT_SECONDS, UpdateService

pytestmark = pytest.mark.api


EXPECTED_KEYS = {
    "current_version",
    "latest_version",
    "update_available",
    "download_url",
    "error_code",
    "error_message",
    "check_source",
    "check_performed",
    "skip_reason",
}


class _StreamResponse:
    def __init__(self, *, status_code: int = 200, headers: dict[str, str] | None = None, chunks: list[bytes] | None = None):
        self.status_code = status_code
        self.headers = headers or {"content-type": "application/json"}
        self._chunks = chunks or []

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError("http error")

    def iter_bytes(self):
        for chunk in self._chunks:
            yield chunk


class _StreamContext:
    def __init__(self, response: _StreamResponse):
        self._response = response

    def __enter__(self):
        return self._response

    def __exit__(self, exc_type, exc, tb):
        return False


def _set_updates(monkeypatch: pytest.MonkeyPatch, *, enabled: bool, channel: str = "stable", manifest_url: str = "https://example.test/manifest.json") -> None:
    from core.api.routes import update as update_routes

    updates = UpdatesConfig.model_construct(
        enabled=enabled,
        channel=channel,
        manifest_url=manifest_url,
        check_on_startup=True,
    )
    cfg = Config.model_construct(updates=updates)
    monkeypatch.setattr(update_routes, "load_config", lambda: cfg)


def _assert_contract(body: dict) -> None:
    assert set(body.keys()) == EXPECTED_KEYS


def _force_client_stream_fallback(monkeypatch: pytest.MonkeyPatch, update_module) -> None:
    monkeypatch.setattr(update_module.httpx, "Client", StubHttpxClient, raising=False)


def _signed_embedded_manifest(payload: dict, *, key_id: str) -> tuple[dict, bytes]:
    private_key = Ed25519PrivateKey.generate()
    public_bytes = private_key.public_key().public_bytes(encoding=Encoding.Raw, format=PublicFormat.Raw)
    signature = private_key.sign(canonicalize_manifest_payload(payload))
    import base64

    manifest = dict(payload)
    manifest["signature"] = {
        "alg": "Ed25519",
        "key_id": key_id,
        "sig": base64.b64encode(signature).decode("ascii"),
    }
    return manifest, public_bytes


def test_update_check_works_even_when_updates_disabled(bus_client, monkeypatch: pytest.MonkeyPatch):
    from core.api.routes import update as update_routes

    _set_updates(monkeypatch, enabled=False)
    service = UpdateService(fetch_manifest=lambda _url, _timeout: {"version": "9.9.9", "download_url": "https://example.test/dl"})
    monkeypatch.setattr(update_routes, "get_update_service", lambda: service)

    response = bus_client["client"].get("/app/update/check")

    assert response.status_code == 200
    body = response.json()
    _assert_contract(body)
    assert body["error_code"] is None
    assert body["update_available"] is True
    assert body["download_url"] == "https://example.test/dl"


def test_get_update_service_uses_active_manifest_public_keys_and_keeps_enforcement_off(monkeypatch: pytest.MonkeyPatch):
    from core.api.routes import update as update_routes

    private_key = Ed25519PrivateKey.generate()
    public_bytes = private_key.public_key().public_bytes(encoding=Encoding.Raw, format=PublicFormat.Raw)
    expected = {PRODUCTION_MANIFEST_PUBLIC_KEY_ID: public_bytes}
    monkeypatch.setattr(
        update_routes,
        "active_manifest_public_keys",
        lambda: active_manifest_public_keys(
            (ManifestPublicKeyPolicy(key_id=PRODUCTION_MANIFEST_PUBLIC_KEY_ID, public_key=public_bytes),)
        ),
    )

    service = update_routes.get_update_service()

    assert service._trusted_manifest_public_keys == expected
    assert service._require_signed_manifest is False


def test_update_check_accepts_valid_signed_manifest_with_active_key_map(bus_client, monkeypatch: pytest.MonkeyPatch):
    from core.api.routes import update as update_routes
    from core.services import update as update_module

    _set_updates(monkeypatch, enabled=True)
    payload = {
        "latest": {
            "version": "9.9.9",
            "download": {"url": "https://example.test/signed-dl"},
        }
    }
    manifest, public_bytes = _signed_embedded_manifest(payload, key_id=PRODUCTION_MANIFEST_PUBLIC_KEY_ID)
    body_bytes = json.dumps(manifest).encode("utf-8")

    def _fake_stream(_method, _url, **_kwargs):
        response = _StreamResponse(
            status_code=200,
            headers={"content-type": "application/json", "content-length": str(len(body_bytes))},
            chunks=[body_bytes],
        )
        return _StreamContext(response)

    _force_client_stream_fallback(monkeypatch, update_module)
    monkeypatch.setattr(update_module.httpx, "stream", _fake_stream, raising=False)
    monkeypatch.setattr(
        update_routes,
        "active_manifest_public_keys",
        lambda: active_manifest_public_keys(
            (ManifestPublicKeyPolicy(key_id=PRODUCTION_MANIFEST_PUBLIC_KEY_ID, public_key=public_bytes),)
        ),
    )

    response = bus_client["client"].get("/app/update/check")

    body = response.json()
    _assert_contract(body)
    assert body["error_code"] is None
    assert body["update_available"] is True
    assert body["download_url"] == "https://example.test/signed-dl"


def test_update_check_invalid_scheme_rejected_no_network_call(bus_client, monkeypatch: pytest.MonkeyPatch):
    from core.api.routes import update as update_routes

    called = {"count": 0}
    monkeypatch.setenv("BUS_DEV", "0")

    def _fetch(_url: str, _timeout: float):
        called["count"] += 1
        return {"version": "1.0.0"}

    _set_updates(monkeypatch, enabled=True, manifest_url="file:///etc/passwd")
    monkeypatch.setattr(update_routes, "get_update_service", lambda: UpdateService(fetch_manifest=_fetch))

    response = bus_client["client"].get("/app/update/check")

    assert response.status_code == 200
    body = response.json()
    _assert_contract(body)
    assert body["error_code"] == "invalid_manifest_url"
    assert called["count"] == 0


def test_update_check_data_scheme_rejected(bus_client, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("BUS_DEV", "0")
    _set_updates(monkeypatch, enabled=True, manifest_url="data:application/json,{}")

    response = bus_client["client"].get("/app/update/check")

    assert response.status_code == 200
    body = response.json()
    _assert_contract(body)
    assert body["error_code"] == "invalid_manifest_url"


def test_update_check_localhost_rejected(bus_client, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("BUS_DEV", "0")
    _set_updates(monkeypatch, enabled=True, manifest_url="http://localhost/manifest.json")

    response = bus_client["client"].get("/app/update/check")

    assert response.status_code == 200
    body = response.json()
    _assert_contract(body)
    assert body["error_code"] == "manifest_url_not_allowed"


def test_update_check_private_literal_ip_rejected(bus_client, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("BUS_DEV", "0")
    _set_updates(monkeypatch, enabled=True, manifest_url="http://192.168.1.10/manifest.json")

    response = bus_client["client"].get("/app/update/check")

    assert response.status_code == 200
    body = response.json()
    _assert_contract(body)
    assert body["error_code"] == "manifest_url_not_allowed"


def test_hostname_allowed(bus_client, monkeypatch: pytest.MonkeyPatch):
    from core.services import update as update_module

    _set_updates(monkeypatch, enabled=True, manifest_url="https://example.com/manifest.json")
    called = {"count": 0}

    def _fake_stream(_method, _url, **_kwargs):
        called["count"] += 1
        time.sleep(0.002)
        body = json.dumps({"version": "9.9.9", "download_url": "https://example.test/dl"}).encode()
        response = _StreamResponse(
            status_code=200,
            headers={"content-type": "application/json", "content-length": str(len(body))},
            chunks=[body],
        )
        return _StreamContext(response)

    _force_client_stream_fallback(monkeypatch, update_module)
    monkeypatch.setattr(update_module.httpx, "stream", _fake_stream, raising=False)

    started = time.perf_counter()
    response = bus_client["client"].get("/app/update/check")
    elapsed_ms = (time.perf_counter() - started) * 1000.0

    assert response.status_code == 200
    body = response.json()
    _assert_contract(body)
    assert called["count"] == 1
    assert body["error_code"] is None
    assert elapsed_ms > 1.0


def test_update_check_redirect_treated_as_network_error(bus_client, monkeypatch: pytest.MonkeyPatch):
    from core.services import update as update_module

    _set_updates(monkeypatch, enabled=True)

    def _fake_stream(_method, _url, **_kwargs):
        response = _StreamResponse(status_code=302, headers={"content-type": "application/json"}, chunks=[b"{}"])
        return _StreamContext(response)

    _force_client_stream_fallback(monkeypatch, update_module)
    monkeypatch.setattr(update_module.httpx, "stream", _fake_stream, raising=False)

    response = bus_client["client"].get("/app/update/check")

    assert response.status_code == 200
    body = response.json()
    _assert_contract(body)
    assert body["error_code"] == "network_error"


def test_update_check_stream_over_limit_rejected(bus_client, monkeypatch: pytest.MonkeyPatch):
    from core.services import update as update_module

    _set_updates(monkeypatch, enabled=True)
    payload = b"a" * 40000

    def _fake_stream(_method, _url, **_kwargs):
        response = _StreamResponse(
            status_code=200,
            headers={"content-type": "application/json"},
            chunks=[b"{\"version\":\"1.2.3\",\"pad\":\"", payload, payload, b"\"}"],
        )
        return _StreamContext(response)

    _force_client_stream_fallback(monkeypatch, update_module)
    monkeypatch.setattr(update_module.httpx, "stream", _fake_stream, raising=False)

    response = bus_client["client"].get("/app/update/check")

    body = response.json()
    _assert_contract(body)
    assert body["error_code"] == "manifest_too_large"


def test_update_check_download_url_surfaced_when_update_available(bus_client, monkeypatch: pytest.MonkeyPatch):
    from core.api.routes import update as update_routes

    _set_updates(monkeypatch, enabled=True)
    service = UpdateService(fetch_manifest=lambda _url, _timeout: {"version": "9.9.9", "download_url": "https://example.test/dl"})
    monkeypatch.setattr(update_routes, "get_update_service", lambda: service)

    response = bus_client["client"].get("/app/update/check")

    body = response.json()
    _assert_contract(body)
    assert body["update_available"] is True
    assert body["download_url"] == "https://example.test/dl"


def test_update_check_wrong_content_type_rejected(bus_client, monkeypatch: pytest.MonkeyPatch):
    from core.services import update as update_module

    _set_updates(monkeypatch, enabled=True)

    def _fake_stream(_method, _url, **_kwargs):
        response = _StreamResponse(status_code=200, headers={"content-type": "text/html"}, chunks=[b"<html></html>"])
        return _StreamContext(response)

    _force_client_stream_fallback(monkeypatch, update_module)
    monkeypatch.setattr(update_module.httpx, "stream", _fake_stream, raising=False)

    response = bus_client["client"].get("/app/update/check")

    body = response.json()
    _assert_contract(body)
    assert body["error_code"] == "invalid_manifest"


def test_update_check_follow_redirects_disabled_and_timeout_configured(bus_client, monkeypatch: pytest.MonkeyPatch):
    from core.services import update as update_module

    _set_updates(monkeypatch, enabled=True)
    seen = {}

    def _fake_stream(_method, _url, **kwargs):
        seen.update(kwargs)
        body = json.dumps({"version": "0.11.0", "download_url": "https://example.test/dl"}).encode()
        response = _StreamResponse(
            status_code=200,
            headers={"content-type": "application/json", "content-length": str(len(body))},
            chunks=[body],
        )
        return _StreamContext(response)

    _force_client_stream_fallback(monkeypatch, update_module)
    monkeypatch.setattr(update_module.httpx, "stream", _fake_stream, raising=False)

    response = bus_client["client"].get("/app/update/check")

    assert response.status_code == 200
    body = response.json()
    _assert_contract(body)
    assert seen.get("follow_redirects") is False
    assert "timeout" in seen


def test_update_check_injected_fetch_receives_hard_timeout(bus_client, monkeypatch: pytest.MonkeyPatch):
    from core.api.routes import update as update_routes

    _set_updates(monkeypatch, enabled=True)

    seen_timeout: list[float] = []

    def _fetch(_url: str, timeout_s: float):
        seen_timeout.append(timeout_s)
        return {"version": "0.11.0", "download_url": "https://example.test/dl"}

    service = UpdateService(fetch_manifest=_fetch)
    monkeypatch.setattr(update_routes, "get_update_service", lambda: service)

    response = bus_client["client"].get("/app/update/check")

    assert response.status_code == 200
    assert seen_timeout == [REQUEST_TIMEOUT_SECONDS]


def test_channel_manifest_selects_requested_partner_channel(bus_client, monkeypatch: pytest.MonkeyPatch):
    from core.api.routes import update as update_routes

    _set_updates(monkeypatch, enabled=True, channel="partner-3dque")
    service = UpdateService(
        fetch_manifest=lambda _url, _timeout: {
            "channels": {
                "stable": {
                    "latest": {
                        "version": "9.8.0",
                        "download": {"url": "https://example.test/stable-dl"},
                    },
                },
                "partner-3dque": {
                    "latest": {
                        "version": "9.9.9",
                        "download": {"url": "https://example.test/partner-dl"},
                    },
                },
            }
        }
    )
    monkeypatch.setattr(update_routes, "get_update_service", lambda: service)

    response = bus_client["client"].get("/app/update/check")

    body = response.json()
    _assert_contract(body)
    assert body["error_code"] is None
    assert body["update_available"] is True
    assert body["download_url"] == "https://example.test/partner-dl"


def test_partner_channel_does_not_fall_back_to_channel_less_public_latest(bus_client, monkeypatch: pytest.MonkeyPatch):
    from core.api.routes import update as update_routes

    _set_updates(monkeypatch, enabled=True, channel="partner-3dque")
    service = UpdateService(
        fetch_manifest=lambda _url, _timeout: {
            "latest": {
                "version": "9.9.9",
                "download": {"url": "https://example.test/public-stable-dl"},
            },
        }
    )
    monkeypatch.setattr(update_routes, "get_update_service", lambda: service)

    response = bus_client["client"].get("/app/update/check")

    body = response.json()
    _assert_contract(body)
    assert body["error_code"] == "channel_not_found"
    assert body["update_available"] is False
    assert body["download_url"] is None


def test_canonical_manifest_shape_update_available(bus_client, monkeypatch: pytest.MonkeyPatch):
    from core.api.routes import update as update_routes

    _set_updates(monkeypatch, enabled=True)
    service = UpdateService(
        fetch_manifest=lambda _url, _timeout: {
            "min_supported": "0.1.0",
            "latest": {
                "version": "9.9.9",
                "release_notes_url": "https://example.test/release-notes",
                "size_bytes": 12345,
                "download": {
                    "url": "https://example.test/canonical-dl",
                    "sha256": "a" * 64,
                    "size_bytes": 12345,
                },
            },
        }
    )
    monkeypatch.setattr(update_routes, "get_update_service", lambda: service)

    response = bus_client["client"].get("/app/update/check")

    assert response.status_code == 200
    body = response.json()
    _assert_contract(body)
    assert body["error_code"] is None
    assert body["update_available"] is True
    assert body["download_url"] == "https://example.test/canonical-dl"


def test_canonical_manifest_no_update(bus_client, monkeypatch: pytest.MonkeyPatch):
    from core.api.routes import update as update_routes
    from core.version import VERSION as CURRENT_VERSION

    _set_updates(monkeypatch, enabled=True)
    service = UpdateService(
        fetch_manifest=lambda _url, _timeout: {
            "min_supported": "0.1.0",
            "latest": {
                "version": CURRENT_VERSION,
                "download": {
                    "url": "https://example.test/canonical-dl",
                },
            },
        }
    )
    monkeypatch.setattr(update_routes, "get_update_service", lambda: service)

    response = bus_client["client"].get("/app/update/check")

    assert response.status_code == 200
    body = response.json()
    _assert_contract(body)
    assert body["error_code"] is None
    assert body["update_available"] is False
    assert body["download_url"] is None


def test_canonical_manifest_missing_download(bus_client, monkeypatch: pytest.MonkeyPatch):
    from core.api.routes import update as update_routes

    _set_updates(monkeypatch, enabled=True)
    service = UpdateService(
        fetch_manifest=lambda _url, _timeout: {
            "min_supported": "0.1.0",
            "latest": {
                "version": "9.9.9",
            },
        }
    )
    monkeypatch.setattr(update_routes, "get_update_service", lambda: service)

    response = bus_client["client"].get("/app/update/check")

    assert response.status_code == 200
    body = response.json()
    _assert_contract(body)
    assert body["error_code"] == "invalid_manifest"
