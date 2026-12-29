# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = pytest.mark.api


def test_openapi_schema_returns_200_and_has_unique_operation_ids(bus_client):
    response = bus_client["client"].get("/openapi.json")

    assert response.status_code == 200, response.text
    schema = response.json()
    operation_ids: list[str] = []
    for path_item in schema.get("paths", {}).values():
        if not isinstance(path_item, dict):
            continue
        for operation in path_item.values():
            if isinstance(operation, dict) and operation.get("operationId"):
                operation_ids.append(str(operation["operationId"]))

    duplicates = sorted({operation_id for operation_id in operation_ids if operation_ids.count(operation_id) > 1})
    assert duplicates == []


def test_google_integration_retired_but_local_drives_and_reports_remain(bus_client):
    response = bus_client["client"].get("/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    for path in paths:
        assert path.rstrip("/") not in {"/drive/available_drives", "/settings/google"}
        assert not (path + "/").startswith("/oauth/google/")
    for path in ("/local/available_drives", "/capabilities", "/transparency.report"):
        assert "get" in paths[path]


def test_plugin_routes_and_startup_discovery_are_retired(bus_client, monkeypatch, tmp_path):
    import sys
    from importlib import import_module

    from core.runtime.core_alpha import CoreAlpha

    paths = bus_client["client"].get("/openapi.json").json()["paths"]
    for path in paths:
        assert path.rstrip("/") != "/probe"
        assert not (path + "/").startswith(("/plugins/", "/ui/plugins/"))

    # Use a distinct package so the repository's plugins package cannot shadow it.
    root = tmp_path / "startup_probe_plugins"
    sample = root / "sample"
    sample.mkdir(parents=True)
    for package in (root, sample):
        (package / "__init__.py").touch()
    marker = tmp_path / "plugin_loaded"
    source = sample / "plugin.py"
    source.write_text(f"from pathlib import Path\nPath({str(marker)!r}).touch()\n", encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setenv("PLUGINS_DIRS", str(root))
    module = "startup_probe_plugins.sample.plugin"
    try:
        started = CoreAlpha(policy_path=Path("config/policy.json"))
        assert not marker.exists()
        assert started.transparency_report()["enabled_plugins"] == []

        # Positive control: the same environment can import and execute this sample.
        assert Path(import_module(module).__file__) == source
        assert marker.exists()
    finally:
        for name in (module, "startup_probe_plugins.sample", "startup_probe_plugins"):
            sys.modules.pop(name, None)
