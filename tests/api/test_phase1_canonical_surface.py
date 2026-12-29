# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later

from __future__ import annotations

from pathlib import Path

import pytest


@pytest.mark.api
def test_canonical_endpoints_exist(bus_client):
    app = bus_client["api_http"].APP
    openapi_paths = app.openapi().get("paths", {})
    routes = {
        (method.upper(), path)
        for path, operations in openapi_paths.items()
        for method in operations
        if method.lower() in {"get", "post", "put", "patch", "delete"}
    }
    targets = {
        ("POST", "/app/stock/in"),
        ("POST", "/app/stock/out"),
        ("POST", "/app/purchase"),
        ("GET", "/app/ledger/history"),
        ("POST", "/app/manufacture"),
        ("GET", "/app/jobs"),
        ("POST", "/app/jobs"),
        ("GET", "/app/jobs/{job_id}"),
        ("PATCH", "/app/jobs/{job_id}"),
        ("GET", "/app/invoices"),
        ("POST", "/app/invoices"),
        ("GET", "/app/invoices/{invoice_id}"),
        ("PATCH", "/app/invoices/{invoice_id}"),
        ("POST", "/app/jobs/{job_id}/invoice"),
        ("POST", "/app/invoices/{invoice_id}/lines"),
        ("PATCH", "/app/invoices/{invoice_id}/lines/{line_id}"),
        ("DELETE", "/app/invoices/{invoice_id}/lines/{line_id}"),
        ("POST", "/app/invoices/{invoice_id}/issue"),
        ("POST", "/app/invoices/{invoice_id}/mark-paid"),
        ("POST", "/app/invoices/{invoice_id}/void"),
        ("POST", "/app/jobs/{job_id}/lines"),
        ("PATCH", "/app/jobs/{job_id}/lines/{line_id}"),
        ("DELETE", "/app/jobs/{job_id}/lines/{line_id}"),
        ("POST", "/app/jobs/{job_id}/events"),
        ("POST", "/app/jobs/{job_id}/status"),
    }
    missing = targets - routes
    assert not missing, f"canonical routes missing from OpenAPI: {sorted(missing)}"


@pytest.mark.api
def test_legacy_wrappers_emit_deprecation_header(bus_client, monkeypatch):
    client = bus_client["client"]

    movements = client.get("/app/ledger/movements")
    assert dict(movements.headers).get("x-bus-deprecation") == "/app/ledger/history"

    import core.api.routes.manufacturing as manufacturing_routes

    async def _fake_canonical(**_kwargs):
        return {"ok": True}

    monkeypatch.setattr(manufacturing_routes, "canonical_manufacture", _fake_canonical)
    run_resp = client.post("/app/manufacturing/run", json={"quantity_decimal": "1", "uom": "ea", "recipe_id": 1})
    assert dict(run_resp.headers).get("x-bus-deprecation") == "/app/manufacture"


@pytest.mark.api
def test_manufacture_rejects_legacy_quantity_key(bus_client):
    client = bus_client["client"]
    resp = client.post("/app/manufacture", json={"quantity": "1", "uom": "ea", "recipe_id": 1})
    assert resp.status_code == 400
    assert resp.json()["detail"]["error"] == "legacy_quantity_keys_forbidden"
    assert "quantity" in resp.json()["detail"]["keys"]


@pytest.mark.api
def test_ledger_purchase_wrapper_defaults_uom_for_non_count_item(bus_client):
    client = bus_client["client"]
    engine = bus_client["engine"]
    models = bus_client["models"]

    with engine.SessionLocal() as db:
        item = models.Item(name="Flour", uom="kg", dimension="weight", qty_stored=0)
        db.add(item)
        db.commit()
        item_id = int(item.id)

    resp = client.post(
        "/app/ledger/purchase",
        json={"item_id": item_id, "qty": 2, "unit_cost_cents": 500, "source_id": "po-weight"},
    )
    assert resp.status_code == 200, resp.text
    assert dict(resp.headers).get("x-bus-deprecation") == "/app/purchase"


@pytest.mark.api
def test_canonical_stock_endpoints_invalid_uom_400(bus_client):
    client = bus_client["client"]
    engine = bus_client["engine"]
    models = bus_client["models"]

    with engine.SessionLocal() as db:
        item = models.Item(name="Salt", uom="g", dimension="weight", qty_stored=0)
        db.add(item)
        db.commit()
        item_id = int(item.id)

    resp = client.post(
        "/app/stock/in",
        json={"item_id": item_id, "quantity_decimal": "1", "uom": "nope", "unit_cost_cents": 10},
    )
    assert resp.status_code == 400


@pytest.mark.unit
def test_route_modules_forbid_mutation_primitives():
    route_dir = Path("core/api/routes")
    bad_tokens = ("add_batch", "fifo_consume", "append_inventory")
    offenders = []
    for py_file in route_dir.glob("*.py"):
        text = py_file.read_text(encoding="utf-8", errors="replace")
        for token in bad_tokens:
            if token in text:
                offenders.append(f"{py_file}:{token}")
    assert not offenders, f"Forbidden mutation primitives found: {offenders}"


@pytest.mark.unit
def test_jobs_phase1_forbids_authority_mutation_primitives():
    checked_files = [Path("core/api/routes/jobs.py"), Path("core/services/jobs.py")]
    bad_tokens = (
        "add_batch",
        "fifo_consume",
        "append_inventory",
        "perform_stock_out",
        "perform_stock_in",
        "perform_purchase",
        "ItemMovement",
        "CashEvent",
        "ManufacturingRun",
    )
    offenders = []
    for py_file in checked_files:
        text = py_file.read_text(encoding="utf-8", errors="replace")
        for token in bad_tokens:
            if token in text:
                offenders.append(f"{py_file}:{token}")
    assert not offenders, f"Jobs Phase 1 must stay non-authoritative: {offenders}"


@pytest.mark.unit
def test_route_modules_forbid_uom_guessing():
    route_dir = Path("core/api/routes")
    bad_tokens = ('setdefault("uom"', 'uom = "mc"', 'uom = "ea"')
    offenders = []
    for py_file in route_dir.glob("*.py"):
        text = py_file.read_text(encoding="utf-8", errors="replace")
        for token in bad_tokens:
            if token in text:
                offenders.append(f"{py_file}:{token}")
    assert not offenders, f"Forbidden UOM guessing found: {offenders}"


@pytest.mark.unit
def test_legacy_home_transaction_widget_is_not_mounted():
    app_js = Path("core/ui/app.js").read_text(encoding="utf-8")

    assert not Path("core/ui/js/cards/home_donuts.js").exists()
    assert "home_donuts" not in app_js
