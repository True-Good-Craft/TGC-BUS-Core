# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.api


@pytest.mark.parametrize("host", ["127.0.0.1:8765", "localhost:8765", "localhost:9000"])
def test_local_bootstrap(bus_client, host):
    client = TestClient(bus_client["api_http"].APP, base_url=f"http://{host}")
    response = client.get("/session/token")
    assert response.status_code == 200
    assert "bus_session" in response.cookies


@pytest.mark.parametrize("dev", ["0", "1"])
def test_host_guard_precedes_bootstrap_auth_and_cors(bus_client_factory, dev):
    with bus_client_factory(bus_dev=dev) as bus:
        client = bus["client"]
        for host in ("outside.invalid:8765", "localhost.example", "127.0.0.1.example", ""):
            for path in ("/session/token", "/health", "/auth/state", "/app/telemetry/status"):
                response = client.get(path, headers={"Host": host}, follow_redirects=False)
                assert response.status_code == 400
                assert "set-cookie" not in response.headers
        response = client.options(
            "/health",
            headers={
                "Host": "outside.invalid",
                "Origin": "http://localhost:8765",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert response.status_code == 400
        assert "access-control-allow-origin" not in response.headers
