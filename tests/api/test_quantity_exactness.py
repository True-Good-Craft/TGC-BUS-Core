# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Exact stored quantities through the recipe, invoice, stock and ledger routes."""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.api


def _item(client, name: str, dimension: str, unit: str) -> int:
    response = client.post("/app/items", json={"name": name, "dimension": dimension, "uom": unit})
    assert response.status_code == 200, response.text
    body = response.json()
    return int((body.get("item") or body)["id"])


def _recipe(client, dimension: str, unit: str, quantity: str) -> tuple[int, int]:
    """A recipe whose output and single component both use `quantity`. Returns (recipe, component)."""
    output = _item(client, "Output", dimension, unit)
    component = _item(client, "Component", dimension, unit)
    response = client.post(
        "/app/recipes",
        json={
            "name": "Exact recipe",
            "output_item_id": output,
            "quantity_decimal": quantity,
            "uom": unit,
            "items": [{"item_id": component, "quantity_decimal": quantity, "uom": unit}],
        },
    )
    assert response.status_code == 200, response.text
    return int(response.json()["id"]), component


def _stored(bus_client, recipe_id: int) -> tuple[int, list[int]]:
    models = bus_client["recipes"]
    with bus_client["engine"].SessionLocal() as db:
        recipe = db.get(models.Recipe, recipe_id)
        rows = db.query(models.RecipeItem).filter(models.RecipeItem.recipe_id == recipe_id).all()
        return int(recipe.output_qty), [int(row.qty_required) for row in rows]


def _unchanged_editor_payload(detail: dict) -> dict:
    """The fields the recipe editor sends back when nothing is edited."""
    return {
        "name": detail["name"],
        "output_item_id": detail["output_item_id"],
        "quantity_decimal": detail["quantity_decimal"],
        "uom": detail["uom"],
        "archived": detail["archived"],
        "notes": detail["notes"],
        "items": [
            {key: line[key] for key in ("item_id", "quantity_decimal", "uom", "optional", "sort")}
            for line in detail["items"]
        ],
    }


@pytest.mark.parametrize(
    ("dimension", "unit", "quantity", "base"),
    [
        ("weight", "kg", "0.125", 125_000),
        ("area", "m2", "0.0125", 12_500),
        ("count", "ea", "0.125", 125),
        ("weight", "kg", "0.000001", 1),
        ("volume", "m3", "0.000000001", 1),
        ("weight", "kg", "9007199254.740993", 9_007_199_254_740_993),
        ("weight", "kg", "10", 10_000_000),
    ],
    ids=["kg", "m2", "ea", "1mg", "1mm3-in-m3", "above-2**53", "whole-unchanged"],
)
def test_recipe_reads_exactly_and_unchanged_saves_keep_stored_integers(
    bus_client, dimension, unit, quantity, base
):
    client = bus_client["client"]
    recipe_id, _ = _recipe(client, dimension, unit, quantity)
    assert _stored(bus_client, recipe_id) == (base, [base])

    reads = []
    for _ in range(2):
        detail = client.get(f"/app/recipes/{recipe_id}").json()
        listed = next(row for row in client.get("/app/recipes").json() if row["id"] == recipe_id)
        reads.append((detail["quantity_decimal"], detail["items"][0]["quantity_decimal"], listed["quantity_decimal"]))
        saved = client.put(f"/app/recipes/{recipe_id}", json=_unchanged_editor_payload(detail))
        assert saved.status_code == 200, saved.text
        assert _stored(bus_client, recipe_id) == (base, [base])

    assert reads == [(quantity, quantity, quantity)] * 2


def test_recipe_update_keeps_an_omitted_output_quantity_and_applies_a_supplied_one(bus_client):
    client = bus_client["client"]
    recipe_id, component = _recipe(client, "weight", "kg", "0.125")
    lines = [{"item_id": component, "quantity_decimal": "0.125", "uom": "kg"}]

    renamed = client.put(f"/app/recipes/{recipe_id}", json={"name": "Renamed", "items": lines})
    assert renamed.status_code == 200, renamed.text
    assert _stored(bus_client, recipe_id) == (125_000, [125_000])

    changed = client.put(
        f"/app/recipes/{recipe_id}", json={"quantity_decimal": "0.135", "uom": "kg", "items": lines}
    )
    assert changed.status_code == 200, changed.text
    assert _stored(bus_client, recipe_id) == (135_000, [125_000])


def _invoice_from_job(bus_client, quantity: str, dimension: str, unit: str, unit_price_cents: int):
    client = bus_client["client"]
    with bus_client["engine"].SessionLocal() as db:
        contact = bus_client["models"].Vendor(name="Synthetic Contact", role="contact", is_vendor=0)
        db.add(contact)
        db.commit()
        contact_id = int(contact.id)
    job = client.post("/app/jobs", json={"title": "Synthetic Job", "contact_id": contact_id})
    assert job.status_code == 200, job.text
    line = client.post(
        f"/app/jobs/{job.json()['id']}/lines",
        json={
            "line_type": "product",
            "description": "Synthetic line",
            "item_id": _item(client, "Part", dimension, unit),
            "quantity_decimal": quantity,
            "uom": unit,
            "unit_price_cents": unit_price_cents,
        },
    )
    assert line.status_code == 200, line.text
    invoice = client.post(f"/app/jobs/{job.json()['id']}/invoice", json={"tax_rate_percent": "13"})
    assert invoice.status_code == 200, invoice.text
    return line.json(), invoice.json()


@pytest.mark.parametrize(
    ("quantity", "dimension", "unit", "price", "base", "subtotal", "total"),
    [
        ("0.125", "weight", "kg", 10_000, 125_000, 1_250, 1_413),
        ("0.135", "weight", "kg", 10_000, 135_000, 1_350, 1_526),
        ("1.2345", "weight", "kg", 10_000, 1_234_500, 12_345, 13_950),
        ("0.0000125", "volume", "m3", 100_000_000, 12_500, 1_250, 1_413),
        ("10", "weight", "kg", 10_000, 10_000_000, 100_000, 113_000),
    ],
    ids=["underbilling", "overbilling", "over-3-decimals", "over-6-decimals", "whole-unchanged"],
)
def test_invoice_from_job_bills_the_exact_quantity(
    bus_client, quantity, dimension, unit, price, base, subtotal, total
):
    job_line, invoice = _invoice_from_job(bus_client, quantity, dimension, unit, price)

    assert job_line["qty_base"] == base
    billed = invoice["lines"][0]
    assert (billed["quantity_decimal"], billed["line_subtotal_cents"], invoice["total_cents"]) == (
        quantity,
        subtotal,
        total,
    )


def test_exact_job_quantity_reaches_the_printed_invoice_and_the_payment(bus_client):
    client = bus_client["client"]
    _, invoice = _invoice_from_job(bus_client, "1.2345", "weight", "kg", 10_000)

    printed = client.get(f"/app/invoices/{invoice['id']}/print").text
    assert "<td>1.2345</td><td>kg</td>" in printed
    assert "CAD $123.45" in printed
    assert "CAD $139.50" in printed

    assert client.post(f"/app/invoices/{invoice['id']}/issue", json={}).status_code == 200
    paid = client.post(f"/app/invoices/{invoice['id']}/mark-paid", json={})
    assert paid.status_code == 200, paid.text
    with bus_client["engine"].SessionLocal() as db:
        event = db.get(bus_client["models"].CashEvent, paid.json()["paid_cash_event_id"])
        assert int(event.amount_cents) == 13_950


def _move(client, direction: str, item_id: int, quantity: str, unit: str) -> None:
    body = {"item_id": item_id, "quantity_decimal": quantity, "uom": unit}
    body.update({"unit_cost_cents": 100} if direction == "in" else {"reason": "other"})
    response = client.post(f"/app/stock/{direction}", json=body)
    assert response.status_code == 200, response.text


@pytest.mark.parametrize(
    ("dimension", "unit", "stock_in", "stock_out", "on_hand", "history"),
    [
        ("weight", "kg", "0.5", "0.125", "0.375", ["-0.125", "0.5"]),
        ("volume", "m3", "0.000000002", "0.000000001", "0.000000001", ["-0.000000001", "0.000000002"]),
        ("weight", "kg", "9007199254.740993", "0.000001", "9007199254.740992",
         ["-0.000001", "9007199254.740993"]),
        ("weight", "kg", "10", None, "10.00", ["10"]),
    ],
    ids=["fraction", "1mm3-in-m3", "above-2**53", "whole-unchanged"],
)
def test_stock_display_and_ledger_history_are_exact(
    bus_client, dimension, unit, stock_in, stock_out, on_hand, history
):
    client = bus_client["client"]
    item_id = _item(client, "Stocked", dimension, unit)
    _move(client, "in", item_id, stock_in, unit)
    if stock_out is not None:
        _move(client, "out", item_id, stock_out, unit)

    detail = client.get(f"/app/items/{item_id}").json()
    listed = next(row for row in client.get("/app/items").json() if row["id"] == item_id)
    movements = client.get(f"/app/ledger/history?item_id={item_id}").json()["movements"]

    assert detail["stock_on_hand_display"]["value"] == on_hand
    assert listed["stock_on_hand_display"]["value"] == on_hand
    assert [row["quantity_decimal"] for row in movements] == history
