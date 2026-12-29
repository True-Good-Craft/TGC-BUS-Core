# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Upgrade and restore evidence for databases created by BUS Core 1.4.2 to 1.4.4.

The databases here are synthetic. Their schema is release-derived (see the header
of ``fixtures/release_schema_1_4.sql``); they are not historical backups.
"""
from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from tests.conftest import reset_bus_modules

pytestmark = pytest.mark.integration

SCHEMA_SQL = Path(__file__).resolve().parent / "fixtures" / "release_schema_1_4.sql"
BACKUP_PASSWORD = "synthetic-backup-password"
STAMP = "2026-01-15 12:00:00.000000"

# table -> (columns, rows). Non-contiguous IDs make renumbering visible.
SEED: dict[str, tuple[tuple[str, ...], list[tuple]]] = {
    "vendors": (
        ("id", "name", "contact", "role", "is_vendor", "is_org", "organization_id", "meta", "created_at", "kind"),
        [
            (41, "Synthetic Supply", "supply@example.invalid", "vendor", 1, 1, None, '{"note":"synthetic"}', STAMP, "org"),
            (42, "Synthetic Person", None, "contact", 0, 0, 41, "{}", STAMP, "person"),
        ],
    ),
    "items": (
        ("id", "vendor_id", "sku", "name", "uom", "dimension", "qty_stored", "price",
         "is_product", "is_archived", "notes", "item_type", "location", "created_at"),
        [
            (101, 41, "SYN-101", "Synthetic Rod", "mm", "length", 2500, 1.25, 0, 0, "n", "material", "Bay 1", STAMP),
            (102, None, "SYN-102", "Synthetic Widget", "ea", "count", 4000, 12.5, 1, 0, None, "product", None, STAMP),
            (103, 41, "SYN-103", "Retired Part", "g", "weight", 700, 0.0, 0, 1, None, "material", None, STAMP),
        ],
    ),
    "item_batches": (
        ("id", "item_id", "qty_initial", "qty_remaining", "unit_cost_cents", "source_kind", "source_id",
         "is_oversold", "created_at"),
        [
            (201, 101, 3000, 2500, 7, "purchase", "PO-SYN-1", 0, STAMP),
            (202, 102, 4000, 4000, 125, "manufacturing", "401", 0, STAMP),
        ],
    ),
    "item_movements": (
        ("id", "item_id", "batch_id", "qty_change", "unit_cost_cents", "source_kind", "source_id",
         "is_oversold", "created_at"),
        [
            (301, 101, 201, 3000, 7, "purchase", "PO-SYN-1", 0, STAMP),
            (302, 101, 201, -500, 7, "manufacturing", "401", 0, STAMP),
            (303, 102, 202, 4000, 125, "manufacturing", "401", 0, STAMP),
        ],
    ),
    "recipes": (
        ("id", "name", "code", "output_item_id", "output_qty", "archived", "notes", "created_at", "updated_at"),
        [
            (351, "Widget Recipe", "WR-1", 102, 4000, 0, None, STAMP, STAMP),
            (352, "Retired Recipe", None, 102, 1000, 1, None, STAMP, STAMP),
        ],
    ),
    "recipe_items": (
        ("id", "recipe_id", "item_id", "qty_required", "is_optional", "sort_order", "created_at", "updated_at"),
        [(361, 351, 101, 500, 0, 0, STAMP, STAMP)],
    ),
    "manufacturing_runs": (
        ("id", "recipe_id", "output_item_id", "output_qty", "status", "created_at", "executed_at", "notes", "meta"),
        [(401, 351, 102, 4000, "completed", STAMP, STAMP, None, "{}")],
    ),
    "jobs": (
        ("id", "contact_id", "title", "status", "priority", "due_date", "notes", "created_at", "updated_at", "closed_at"),
        [(501, 42, "Synthetic Job", "active", 2, STAMP, None, STAMP, STAMP, None)],
    ),
    "job_lines": (
        ("id", "job_id", "item_id", "recipe_id", "line_type", "description", "qty_base", "display_uom",
         "unit_price_cents", "status", "sort_order", "created_at", "updated_at"),
        [(511, 501, 102, 351, "product", "Widgets", 2000, "ea", 1250, "pending", 0, STAMP, STAMP)],
    ),
    "job_events": (
        ("id", "job_id", "event_type", "message", "source_kind", "source_id", "meta", "created_at"),
        [(521, 501, "created", "Synthetic job created", None, None, None, STAMP)],
    ),
    "cash_events": (
        ("id", "kind", "category", "amount_cents", "item_id", "qty_base", "unit_price_cents",
         "source_kind", "source_id", "related_source_id", "notes", "created_at"),
        [(601, "sale", "invoice", 2500, 102, 2000, 1250, "invoice", "701", None, None, STAMP)],
    ),
    "invoices": (
        ("id", "invoice_number", "contact_id", "job_id", "status", "issue_date", "due_date", "paid_at",
         "voided_at", "tax_rate_basis_points", "subtotal_cents", "tax_cents", "total_cents",
         "paid_cash_event_id", "notes", "created_at", "updated_at"),
        [
            (701, "INV-1001", 42, 501, "paid", STAMP, STAMP, STAMP, None, 0, 2500, 0, 2500, 601, None, STAMP, STAMP),
            (702, "INV-1002", 41, None, "draft", None, None, None, None, 1300, 1000, 130, 1130, None, None, STAMP, STAMP),
        ],
    ),
    "invoice_lines": (
        ("id", "invoice_id", "job_line_id", "item_id", "line_type", "description", "quantity_decimal", "uom",
         "unit_price_cents", "taxable", "line_subtotal_cents", "sort_order", "created_at", "updated_at"),
        [(711, 701, 511, 102, "product", "Widgets", "2", "ea", 1250, 1, 2500, 0, STAMP, STAMP)],
    ),
    "document_sequences": (
        ("key", "next_number", "created_at", "updated_at"),
        [("invoice", 1007, STAMP, STAMP)],
    ),
}


def _build_release_database(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as con:
        con.executescript(SCHEMA_SQL.read_text(encoding="utf-8"))
        for table, (columns, rows) in SEED.items():
            names = ", ".join(f'"{column}"' for column in columns)
            marks = ", ".join("?" for _ in columns)
            con.executemany(f"INSERT INTO {table} ({names}) VALUES ({marks})", rows)
        con.commit()


def _rows(path: Path) -> dict[str, list[tuple]]:
    with closing(sqlite3.connect(path)) as con:
        result = {}
        for table, (columns, _) in SEED.items():
            names = ", ".join(f'"{column}"' for column in columns)
            result[table] = con.execute(f"SELECT {names} FROM {table} ORDER BY 1").fetchall()
        return result


def _schema(path: Path) -> dict[str, dict]:
    """Columns, foreign keys and indexes per table, independent of column order."""
    with closing(sqlite3.connect(path)) as con:
        tables = [row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        result = {}
        for table in tables:
            columns = {row[1]: tuple(row[2:]) for row in con.execute(f"PRAGMA table_info('{table}')")}
            foreign_keys = sorted(tuple(row[2:5]) for row in con.execute(f"PRAGMA foreign_key_list('{table}')"))
            indexes = {
                row[1]: (row[2], tuple(part[2] for part in con.execute(f"PRAGMA index_info('{row[1]}')")))
                for row in con.execute(f"PRAGMA index_list('{table}')")
            }
            result[table] = {"columns": columns, "foreign_keys": foreign_keys, "indexes": indexes}
        return result


def _assert_healthy(path: Path) -> None:
    with closing(sqlite3.connect(path)) as con:
        assert con.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert con.execute("PRAGMA foreign_key_check").fetchall() == []


def _start(bus_client_factory, label: str):
    """Return a context that runs the normal application startup for ``label``."""
    # The export module binds database paths at import, so each start re-imports it.
    reset_bus_modules(["core.utils.export"])
    return bus_client_factory(label)


def _assert_item_query(env, path: Path) -> None:
    assert Path(env["engine"].DB_PATH) == path.resolve()
    client = env["client"]
    active = client.get("/app/items")
    assert active.status_code == 200, active.text
    everything = client.get("/app/items", params={"include_archived": "true"})
    assert everything.status_code == 200, everything.text
    assert sorted(item["id"] for item in active.json()) == [101, 102]
    by_id = {item["id"]: item for item in everything.json()}
    assert sorted(by_id) == [101, 102, 103]
    assert {key: by_id[key]["qty_stored"] for key in by_id} == {101: 2500, 102: 4000, 103: 700}
    assert by_id[101]["vendor_id"] == 41


def test_release_database_needs_the_same_schema_as_a_fresh_install(bus_client_factory, tmp_path):
    fresh = tmp_path / "fresh" / "app.db"
    release = tmp_path / "release" / "app.db"
    _build_release_database(release)

    for label in ("fresh", "release"):
        for _ in range(2):
            with _start(bus_client_factory, label):
                pass

    # A current column or index without an upgrade step would show up here.
    assert _schema(release) == _schema(fresh)
    _assert_healthy(fresh)
    _assert_healthy(release)


def test_release_database_is_unchanged_by_two_startups(bus_client_factory, tmp_path):
    release = tmp_path / "release" / "app.db"
    _build_release_database(release)
    seeded_rows = _rows(release)
    seeded_schema = _schema(release)

    for _ in range(2):
        with _start(bus_client_factory, "release") as env:
            _assert_item_query(env, release)
        assert _rows(release) == seeded_rows
        assert _schema(release) == seeded_schema
        _assert_healthy(release)


def test_release_database_survives_backup_restore_and_restart(bus_client_factory, tmp_path):
    release = tmp_path / "release" / "app.db"
    _build_release_database(release)
    seeded_rows = _rows(release)

    with _start(bus_client_factory, "release") as env:
        client = env["client"]
        exported = client.post("/app/db/export", json={"password": BACKUP_PASSWORD})
        assert exported.status_code == 200, exported.text
        backup = {"path": exported.json()["path"], "password": BACKUP_PASSWORD}

        with closing(sqlite3.connect(release)) as con:
            con.execute("DELETE FROM job_events")
            con.execute("UPDATE items SET qty_stored = 1, is_archived = 1 - is_archived")
            con.execute("UPDATE document_sequences SET next_number = 9999 WHERE key = 'invoice'")
            con.commit()
        assert _rows(release) != seeded_rows

        preview = client.post("/app/db/import/preview", json=backup)
        assert preview.status_code == 200, preview.text
        assert preview.json()["ok"] is True
        committed = client.post("/app/db/import/commit", json=backup)
        assert committed.status_code == 200, committed.text
        assert committed.json()["restart_required"] is True

    assert _rows(release) == seeded_rows

    with _start(bus_client_factory, "release") as env:
        _assert_item_query(env, release)

    assert _rows(release) == seeded_rows
    _assert_healthy(release)
