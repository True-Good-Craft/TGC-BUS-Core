# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.api


def _create_count_item(client: TestClient, name: str, price: float = 2.50) -> int:
    r = client.post(
        "/app/items",
        json={"name": name, "dimension": "count", "uom": "ea", "price": price},
    )
    assert r.status_code == 200, r.text
    payload = r.json()
    # Support both shapes:
    # - {"item": {...}}
    # - direct item object {...}
    item_obj = payload.get("item") if isinstance(payload, dict) else None
    if item_obj is None and isinstance(payload, dict) and "id" in payload:
        item_obj = payload
    assert item_obj is not None, f"Unexpected item create response: {payload}"
    return int(item_obj["id"])


def _purchase_count_stock(client: TestClient, item_id: int, qty_each: str, unit_cost_cents: int):
    # Count items use base units (1 ea == 1000 base units). Buying N ea == N*1000 base.
    qty_base = int(qty_each) * 1000
    r = client.post(
        "/app/purchase",
        json={
            "item_id": int(item_id),
            "quantity_decimal": str(qty_base),
            "uom": "mc",
            "unit_cost_cents": int(unit_cost_cents),
            "source_id": "seed",
        },
    )
    assert r.status_code == 200, r.text


def test_sale_records_cash_event_and_links_source_id(bus_client):
    client = bus_client["client"]
    engine_module = bus_client["engine"]
    models = bus_client["models"]

    item_id = _create_count_item(client, "CountItem", price=2.50)
    _purchase_count_stock(client, item_id, qty_each="10", unit_cost_cents=5)

    # Sell 2 ea = 2000 base units; unit price 300 cents => amount 600 cents
    r = client.post(
        "/app/stock/out",
        json={
            "item_id": item_id,
            "quantity_decimal": "2000",
            "uom": "mc",
            "reason": "sold",
            "note": "sale",
            "record_cash_event": True,
            "sell_unit_price_cents": 300,
        },
    )
    assert r.status_code == 200, r.text

    from sqlalchemy.orm import sessionmaker

    SessionLocal = sessionmaker(bind=engine_module.get_engine(), future=True)
    db = SessionLocal()
    try:
        ce = (
            db.query(models.CashEvent)
            .filter(models.CashEvent.kind == "sale")
            .order_by(models.CashEvent.id.desc())
            .first()
        )
        assert ce is not None
        assert int(ce.item_id) == int(item_id)
        assert int(ce.qty_base) == 2000
        assert int(ce.unit_price_cents) == 300
        assert int(ce.amount_cents) == 600
        assert ce.source_id

        moves = db.query(models.ItemMovement).filter(models.ItemMovement.source_id == ce.source_id).all()
        assert moves
        total_qty = sum(int(m.qty_change) for m in moves)
        assert total_qty == -2000
    finally:
        db.close()


def test_purchase_records_cash_event_and_links_source_id(bus_client):
    client = bus_client["client"]
    engine_module = bus_client["engine"]
    models = bus_client["models"]

    item_id = _create_count_item(client, "PurchaseTruthItem", price=1.00)

    purchase = client.post(
        "/app/purchase",
        json={
            "item_id": item_id,
            "quantity_decimal": "2",
            "uom": "ea",
            "unit_cost_cents": 125,
            "category": "hardware",
            "notes": "po truth link",
        },
    )
    assert purchase.status_code == 200, purchase.text
    payload = purchase.json()
    source_id = payload.get("source_id")
    assert source_id
    assert len(payload.get("batch_ids", [])) == 1
    assert len(payload.get("cash_event_ids", [])) == 1

    with engine_module.SessionLocal() as db:
        movements = (
            db.query(models.ItemMovement)
            .filter(models.ItemMovement.source_kind == "purchase")
            .filter(models.ItemMovement.source_id == source_id)
            .all()
        )
        cash_events = (
            db.query(models.CashEvent)
            .filter(models.CashEvent.kind == "expense")
            .filter(models.CashEvent.source_kind == "purchase")
            .filter(models.CashEvent.source_id == source_id)
            .all()
        )
        item = db.get(models.Item, item_id)

        assert len(movements) == 1
        movement = movements[0]
        assert int(movement.qty_change) == 2000

        assert len(cash_events) == 1
        cash_event = cash_events[0]
        assert int(cash_event.amount_cents) == -250
        assert int(cash_event.qty_base) == 2000
        assert int(cash_event.unit_price_cents) == 125
        assert int(cash_event.item_id) == int(item_id)
        assert item is not None
        assert int(item.qty_stored) == 2000


def test_refund_requires_cost_when_restock_true_and_no_related_source_id(bus_client):
    client = bus_client["client"]
    item_id = _create_count_item(client, "RefundItem", price=1.00)

    r = client.post(
        "/app/finance/refund",
        json={
            "item_id": item_id,
            "refund_amount_cents": 100,
            "quantity_decimal": "1",
            "uom": "ea",
            "restock_inventory": True,
            "related_source_id": None,
            "restock_unit_cost_cents": None,
        },
    )
    assert r.status_code in (400, 422)


def test_refund_without_restock_records_cash_event_only(bus_client):
    client = bus_client["client"]
    engine_module = bus_client["engine"]
    models = bus_client["models"]
    item_id = _create_count_item(client, "RefundCashOnly", price=1.00)

    refund = client.post(
        "/app/finance/refund",
        json={
            "item_id": item_id,
            "refund_amount_cents": 250,
            "quantity_decimal": "1",
            "uom": "ea",
            "restock_inventory": False,
            "related_source_id": None,
            "restock_unit_cost_cents": None,
        },
    )
    assert refund.status_code == 200, refund.text

    with engine_module.SessionLocal() as db:
        cash_events = db.query(models.CashEvent).filter(models.CashEvent.kind == "refund").all()
        movements = db.query(models.ItemMovement).filter(models.ItemMovement.source_kind == "refund").all()

    assert len(cash_events) == 1
    assert int(cash_events[0].amount_cents) == -250
    assert movements == []


def test_refund_rejects_legacy_qty_base(bus_client):
    client = bus_client["client"]
    item_id = _create_count_item(client, "RefundLegacyReject", price=1.00)

    resp = client.post(
        "/app/finance/refund",
        json={
            "item_id": item_id,
            "refund_amount_cents": 100,
            "qty_base": 1000,
            "restock_inventory": False,
        },
    )
    assert resp.status_code == 400, resp.text
    payload = resp.json()
    assert payload["detail"]["error"] == "legacy_quantity_keys_forbidden"
    assert "qty_base" in payload["detail"]["keys"]


def test_profit_window_exclusive_upper_bound(bus_client):
    from sqlalchemy.orm import sessionmaker
    engine_module = bus_client["engine"]
    models = bus_client["models"]

    SessionLocal = sessionmaker(bind=engine_module.get_engine(), future=True)

    day = datetime.utcnow().date()
    from_dt = datetime(day.year, day.month, day.day, 0, 0, 0)
    next_dt = from_dt + timedelta(days=1)

    db = SessionLocal()
    try:
        db.add(
            models.CashEvent(
                kind="sale",
                category=None,
                amount_cents=111,
                item_id=None,
                qty_base=None,
                unit_price_cents=None,
                source_kind="sold",
                source_id="t_from",
                related_source_id=None,
                notes=None,
                created_at=from_dt,
            )
        )
        db.add(
            models.CashEvent(
                kind="sale",
                category=None,
                amount_cents=222,
                item_id=None,
                qty_base=None,
                unit_price_cents=None,
                source_kind="sold",
                source_id="t_next",
                related_source_id=None,
                notes=None,
                created_at=next_dt,
            )
        )
        db.commit()
    finally:
        db.close()

    s = day.strftime("%Y-%m-%d")
    pr = bus_client["client"].get(f"/app/finance/profit?from={s}&to={s}")
    assert pr.status_code == 200, pr.text
    j = pr.json()
    assert int(j["gross_sales_cents"]) == 111


def test_profit_cogs_uses_human_unit_cost_not_base_qty(bus_client):
    client = bus_client["client"]

    item_id = _create_count_item(client, "HumanCogsCount", price=1.00)

    purchase = client.post(
        "/app/purchase",
        json={
            "item_id": int(item_id),
            "quantity_decimal": "10000",
            "uom": "mc",
            "unit_cost_cents": 5,
            "source_id": "seed-human-cogs",
        },
    )
    assert purchase.status_code == 200, purchase.text

    sold = client.post(
        "/app/stock/out",
        json={
            "item_id": int(item_id),
            "quantity_decimal": "2000",
            "uom": "mc",
            "reason": "sold",
            "note": "human cogs regression",
            "record_cash_event": True,
            "sell_unit_price_cents": 25,
        },
    )
    assert sold.status_code == 200, sold.text

    day = datetime.utcnow().date().strftime("%Y-%m-%d")
    profit = client.get(f"/app/finance/profit?from={day}&to={day}")
    assert profit.status_code == 200, profit.text
    payload = profit.json()

    assert int(payload["cogs_cents"]) == 10


def test_profit_response_shape_regression_guard(bus_client):
    client = bus_client["client"]
    day = datetime.utcnow().date().strftime("%Y-%m-%d")
    res = client.get(f"/app/finance/profit?from={day}&to={day}")
    assert res.status_code == 200, res.text
    payload = res.json()

    expected_keys = {
        "gross_sales_cents",
        "returns_cents",
        "net_sales_cents",
        "cogs_cents",
        "gross_profit_cents",
        "from",
        "to",
    }
    assert set(payload.keys()) == expected_keys
    assert isinstance(payload["gross_sales_cents"], int)
    assert isinstance(payload["returns_cents"], int)
    assert isinstance(payload["net_sales_cents"], int)
    assert isinstance(payload["cogs_cents"], int)
    assert isinstance(payload["gross_profit_cents"], int)
    assert isinstance(payload["from"], str)
    assert isinstance(payload["to"], str)
