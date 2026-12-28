# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later

"""`/transparency.report` states effective telemetry consent: on, off or unavailable."""

from __future__ import annotations

import json

import pytest

pytestmark = pytest.mark.api

CONSENTED = {"enabled": True, "disclosure_acknowledged": True}
# An event still queued from an earlier consented period.
QUEUED = [{"payload": {"event_id": "queued-1", "event_name": "update_check_startup"}, "attempts": 0, "next_attempt_at": 0}]


def stub_telemetry_client(monkeypatch):
    """Real client and real consent getter; the sender records instead of sending."""
    import core.telemetry.client as telemetry_client

    sent: list[str] = []

    def sender(payload):
        sent.append(payload["event_name"])
        return telemetry_client.DeliveryResult(status=202, acknowledged_event_ids=frozenset({payload["event_id"]}))

    client = telemetry_client.TelemetryClient(sender=sender, start_background=False)
    monkeypatch.setattr(telemetry_client, "_default_client", client)
    return client, sent


def config_path(env):
    return env["local_app_data"] / "BUSCore" / "config.json"


def persist_telemetry(env, values) -> None:
    path = config_path(env)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"telemetry": values}), encoding="utf-8")


def _report(client) -> str:
    response = client.get("/transparency.report")
    assert response.status_code == 200, response.text
    return response.json()["telemetry"]


@pytest.mark.parametrize(
    ("persisted", "bus_dev", "expected"),
    [
        pytest.param(None, "0", "off", id="unacknowledged-default"),
        pytest.param(CONSENTED, "0", "on", id="consented"),
        pytest.param(CONSENTED, "1", "on", id="consented-bus-dev"),
        pytest.param({"enabled": False, "disclosure_acknowledged": True}, "0", "off", id="disabled"),
        pytest.param({"enabled": "maybe", "disclosure_acknowledged": True}, "0", "unavailable", id="unreadable-value"),
    ],
)
def test_report_states_effective_consent_and_changes_nothing(
    bus_client_factory, monkeypatch, persisted, bus_dev, expected
):
    with bus_client_factory("state", bus_dev=bus_dev) as env:
        import core.telemetry.client as telemetry_client

        telemetry, sent = stub_telemetry_client(monkeypatch)
        if persisted is not None:
            persist_telemetry(env, persisted)
        telemetry.queue_path.parent.mkdir(parents=True, exist_ok=True)
        telemetry.queue_path.write_text(json.dumps(QUEUED), encoding="utf-8")
        files = (config_path(env), telemetry.queue_path, telemetry.state_path, telemetry.dead_letter_path)
        before = [path.read_bytes() if path.exists() else None for path in files]

        assert _report(env["client"]) == expected

        assert [path.read_bytes() if path.exists() else None for path in files] == before
        assert sent == []
        # "on" means exactly that the client is permitted to deliver.
        telemetry_client.flush_telemetry()
        assert sent == (["update_check_startup"] if expected == "on" else [])


def test_report_follows_preference_changes_without_restart(bus_client, monkeypatch):
    stub_telemetry_client(monkeypatch)
    client = bus_client["client"]
    shown = [_report(client)]
    for enabled in (True, False, True):
        assert client.post("/app/telemetry/preference", json={"enabled": enabled}).status_code == 200
        shown.append(_report(client))
    assert shown == ["off", "on", "off", "on"]


@pytest.mark.parametrize("failing", ["client-status", "telemetry-status"])
def test_report_is_unavailable_when_the_status_read_raises_under_consent(bus_client, monkeypatch, failing):
    import core.telemetry
    import core.telemetry.client as telemetry_client

    telemetry, _ = stub_telemetry_client(monkeypatch)
    persist_telemetry(bus_client, CONSENTED)
    assert bus_client["client"].get("/app/telemetry/status").json()["enabled"] is True

    def broken():
        raise RuntimeError("status read failed")

    if failing == "client-status":
        monkeypatch.setattr(telemetry, "status", broken)
    else:
        monkeypatch.setattr(core.telemetry, "telemetry_status", broken)
        monkeypatch.setattr(telemetry_client, "telemetry_status", broken)

    assert _report(bus_client["client"]) == "unavailable"
