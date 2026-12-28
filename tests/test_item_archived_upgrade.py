# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Startup upgrade of a database created before 0.12.0, which has no items.is_archived.

The database is synthetic: the release fixture without the column and without
the tables added after 0.12.0.
"""
from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from tests.test_release_upgrade_restore import SCHEMA_SQL, SEED, _assert_healthy, _start

pytestmark = pytest.mark.integration

OLD_TABLES = ("vendors", "items", "item_batches", "item_movements", "recipes", "recipe_items",
              "manufacturing_runs", "cash_events")
# Dependants first.
NEWER_TABLES = (
    "invoice_lines", "invoices", "document_sequences", "job_events", "job_lines", "jobs",
    "auth_sessions", "auth_recovery_codes", "auth_recovery_attempts", "auth_audit_events",
    "auth_role_permissions", "auth_user_roles", "auth_roles", "auth_users",
)


def _build_pre_012_database(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as con:
        con.executescript(SCHEMA_SQL.read_text(encoding="utf-8"))
        for table in NEWER_TABLES:
            con.execute(f"DROP TABLE {table}")
        for table in OLD_TABLES:
            columns, rows = SEED[table]
            names = ", ".join(f'"{column}"' for column in columns)
            marks = ", ".join("?" for _ in columns)
            con.executemany(f"INSERT INTO {table} ({names}) VALUES ({marks})", rows)
        con.execute("ALTER TABLE items DROP COLUMN is_archived")
        con.commit()


def _old_rows(path: Path) -> dict[str, list[tuple]]:
    """Every value the old database held, leaving out the column it did not have."""
    with closing(sqlite3.connect(path)) as con:
        result = {}
        for table in OLD_TABLES:
            names = ", ".join(f'"{column}"' for column in SEED[table][0] if column != "is_archived")
            result[table] = con.execute(f"SELECT {names} FROM {table} ORDER BY 1").fetchall()
        return result


def _item_columns(path: Path) -> dict[str, tuple]:
    """name -> (type, notnull, default, primary key)."""
    with closing(sqlite3.connect(path)) as con:
        return {row[1]: tuple(row[2:]) for row in con.execute("PRAGMA table_info('items')")}


def _archive_flags(path: Path) -> list[tuple]:
    with closing(sqlite3.connect(path)) as con:
        return con.execute("SELECT id, is_archived FROM items ORDER BY id").fetchall()


def _get(env, url: str, **params):
    response = env["client"].get(url, params=params)
    assert response.status_code == 200, f"{url}: {response.text}"
    return response.json()


def test_startup_adds_the_item_archive_flag_to_a_pre_012_database(bus_client_factory, tmp_path):
    old = tmp_path / "old" / "app.db"
    _build_pre_012_database(old)
    assert "is_archived" not in _item_columns(old)
    old_rows = _old_rows(old)

    with _start(bus_client_factory, "old") as env:
        assert sorted(item["id"] for item in _get(env, "/app/items")) == [101, 102, 103]
        assert _get(env, "/app/items/103")["name"] == "Retired Part"
        assert sorted(recipe["id"] for recipe in _get(env, "/app/recipes")) == [351, 352]
        assert _get(env, "/app/recipes/351")["id"] == 351
        _get(env, "/app/system/state")

    assert _archive_flags(old) == [(101, 0), (102, 0), (103, 0)]
    assert _old_rows(old) == old_rows
    _assert_healthy(old)

    # A flag set after the upgrade must survive the next start.
    with closing(sqlite3.connect(old)) as con:
        con.execute("UPDATE items SET is_archived = 1 WHERE id = 103")
        con.commit()

    with _start(bus_client_factory, "old") as env:
        assert sorted(item["id"] for item in _get(env, "/app/items")) == [101, 102]
        everything = _get(env, "/app/items", include_archived="true")
        assert sorted(item["id"] for item in everything) == [101, 102, 103]
        assert _get(env, "/app/items/103")["id"] == 103
        assert _get(env, "/app/recipes/351")["id"] == 351

    assert _archive_flags(old) == [(101, 0), (102, 0), (103, 1)]
    assert _old_rows(old) == old_rows
    _assert_healthy(old)

    with _start(bus_client_factory, "fresh"):
        pass
    assert _item_columns(old) == _item_columns(tmp_path / "fresh" / "app.db")
