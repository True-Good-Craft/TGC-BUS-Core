# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A recipe update changes only what it supplies, and a rejected one changes nothing."""

from __future__ import annotations

import pytest
from sqlalchemy import text

pytestmark = pytest.mark.api

STAMP = "2000-01-01 00:00:00"


def _item(client, name: str, dimension: str, unit: str) -> int:
    response = client.post("/app/items", json={"name": name, "dimension": dimension, "uom": unit})
    assert response.status_code == 200, response.text
    body = response.json()
    return int((body.get("item") or body)["id"])


def _rows(bus_client) -> tuple[list[dict], list[dict]]:
    """Every column of every stored recipe and component row."""
    with bus_client["engine"].SessionLocal() as db:
        return tuple(
            [dict(row) for row in db.execute(text(f"SELECT * FROM {table} ORDER BY id")).mappings()]
            for table in ("recipes", "recipe_items")
        )


def _sql(bus_client, statement: str) -> None:
    with bus_client["engine"].SessionLocal() as db:
        db.execute(text(statement))
        db.commit()


@pytest.fixture()
def stored(bus_client, monkeypatch):
    """A 2 ea recipe with a required and an optional component, stamped so any rewrite shows."""
    client = bus_client["client"]
    # Report an unhandled server error as its 500 response instead of raising it here.
    monkeypatch.setattr(client._transport, "raise_server_exceptions", False)
    output = _item(client, "Output", "count", "ea")
    flour = _item(client, "Flour", "weight", "g")
    label = _item(client, "Label", "count", "ea")
    response = client.post(
        "/app/recipes",
        json={
            "name": "Original",
            "code": "R-1",
            "notes": "keep me",
            "output_item_id": output,
            "quantity_decimal": "2",
            "uom": "ea",
            "items": [
                {"item_id": flour, "quantity_decimal": "12.5", "uom": "g", "sort": 0},
                {"item_id": label, "quantity_decimal": "3", "uom": "ea", "optional": True, "sort": 1},
            ],
        },
    )
    assert response.status_code == 200, response.text
    for table in ("recipes", "recipe_items"):
        _sql(bus_client, f"UPDATE {table} SET created_at = '{STAMP}', updated_at = '{STAMP}'")
    return {"url": f"/app/recipes/{response.json()['id']}", "flour": flour, "label": label}


def _assert_only_recipe_columns_changed(before: dict, after: dict, changes: dict) -> None:
    expected = {**before, **changes}
    if changes:
        expected["updated_at"] = after["updated_at"]
    assert after == expected


@pytest.mark.parametrize(
    ("body", "changes", "stored_output"),
    [
        ({}, {}, 2000),
        ({"archived": True}, {"archived": 1}, 2000),
        ({"name": "Renamed"}, {"name": "Renamed"}, 2000),
        ({"items": None, "quantity_decimal": None, "uom": None}, {}, 2000),
        ({"name": "Renamed", "archived": True}, {"name": "Renamed", "archived": 1}, 0),
    ],
    ids=["empty", "archive-only", "rename-only", "explicit-nulls", "already-zero-output"],
)
def test_omitted_fields_and_components_stay_as_stored(bus_client, stored, body, changes, stored_output):
    _sql(bus_client, f"UPDATE recipes SET output_qty = {stored_output}, updated_at = '{STAMP}'")
    recipes, components = _rows(bus_client)

    response = bus_client["client"].put(stored["url"], json=body)

    assert response.status_code == 200, response.text
    after_recipes, after_components = _rows(bus_client)
    assert after_components == components
    assert after_recipes[0]["output_qty"] == stored_output
    _assert_only_recipe_columns_changed(recipes[0], after_recipes[0], changes)


@pytest.mark.parametrize(
    ("body", "base"),
    [
        ({"quantity_decimal": "3"}, 3000),
        ({"quantity_decimal": "5", "uom": "mc"}, 5),
        ({"quantity_decimal": "0.0005", "uom": "ea"}, 1),
    ],
    ids=["quantity-in-item-unit", "quantity-and-unit", "smallest-fraction"],
)
def test_supplied_output_quantity_is_applied_without_touching_components(bus_client, stored, body, base):
    recipes, components = _rows(bus_client)

    response = bus_client["client"].put(stored["url"], json=body)

    assert response.status_code == 200, response.text
    after_recipes, after_components = _rows(bus_client)
    assert after_components == components
    _assert_only_recipe_columns_changed(recipes[0], after_recipes[0], {"output_qty": base})


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        ([], []),
        ([("label", "4", "ea")], [("label", 4000)]),
    ],
    ids=["empty-list-clears", "list-replaces"],
)
def test_supplied_component_list_replaces_the_stored_one(bus_client, stored, lines, expected):
    items = [{"item_id": stored[key], "quantity_decimal": qty, "uom": unit} for key, qty, unit in lines]

    response = bus_client["client"].put(stored["url"], json={"items": items})

    assert response.status_code == 200, response.text
    _, components = _rows(bus_client)
    assert [(row["item_id"], row["qty_required"]) for row in components] == [
        (stored[key], base) for key, base in expected
    ]


NOT_POSITIVE = "quantity_decimal must be > 0"
LONE_UNIT = "quantity_decimal is required when uom is supplied"


@pytest.mark.parametrize(
    ("body", "status", "message"),
    [
        ({"uom": "mc"}, 400, LONE_UNIT),
        ({"uom": ""}, 400, LONE_UNIT),
        ({"quantity_decimal": "0"}, 400, NOT_POSITIVE),
        ({"quantity_decimal": "-1", "uom": "ea"}, 400, NOT_POSITIVE),
        ({"quantity_decimal": "0.0004", "uom": "ea"}, 400, NOT_POSITIVE),
        ({"quantity_decimal": ""}, 400, "invalid_quantity"),
        ({"quantity_decimal": "abc"}, 400, "invalid_quantity"),
        ({"quantity_decimal": "NaN"}, 400, "invalid_quantity"),
        ({"quantity_decimal": "Infinity"}, 400, "invalid_quantity"),
        ({"quantity_decimal": "1", "uom": "kg"}, 400, "invalid_uom"),
        ({"quantity_decimal": "1", "uom": ""}, 400, "invalid_uom"),
        # Rejected late: the header change and a good first line are already pending.
        ({"items": [("flour", "1", "g"), ("label", "0", "ea")]}, 400, NOT_POSITIVE),
        ({"items": [("flour", "1", "g"), (999999, "1", "ea")]}, 404, "item_not_found:999999"),
    ],
    ids=[
        "lone-unit", "lone-empty-unit", "zero", "negative", "rounds-to-zero", "empty", "not-a-number",
        "nan", "infinity", "wrong-dimension-unit", "empty-unit", "late-bad-quantity", "late-unknown-item",
    ],
)
def test_rejected_update_leaves_every_row_unchanged(bus_client, stored, body, status, message):
    request = {"name": "Changed", "code": "R-2", "notes": "changed", "archived": True, **body}
    if "items" in body:
        request["items"] = [
            {"item_id": stored.get(key, key), "quantity_decimal": qty, "uom": unit}
            for key, qty, unit in body["items"]
        ]
    before = _rows(bus_client)

    response = bus_client["client"].put(stored["url"], json=request)

    assert response.status_code == status, response.text
    assert response.json()["detail"]["message"] == message
    assert _rows(bus_client) == before


@pytest.mark.parametrize("quantity", ["0", "-1", "0.0004"])
def test_create_rejects_non_positive_output(bus_client, quantity):
    client = bus_client["client"]
    output = _item(client, "Output", "count", "ea")

    response = client.post(
        "/app/recipes",
        json={"name": "Nothing", "output_item_id": output, "quantity_decimal": quantity, "uom": "ea"},
    )

    assert response.status_code == 400, response.text
    assert response.json()["detail"]["message"] == NOT_POSITIVE
    assert _rows(bus_client) == ([], [])
