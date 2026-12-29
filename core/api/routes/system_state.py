# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from contextlib import closing
import os
import sqlite3
import time
from pathlib import Path
from typing import Dict, List

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from core.appdata.paths import db_path_for_mode, resolve_bus_mode, set_bus_mode
from core.appdb.engine import dispose_engine, get_engine, get_session
from core.appdb.migrate import ensure_vendors_flags
from core.appdb.models import Base, CashEvent, Item, ItemMovement, Vendor
from core.appdb.models_recipes import ManufacturingRun, Recipe
from core.auth.dependencies import require_permission
from core.auth.passwords import verify_password
from core.auth.permissions import OWNER_ROLE_KEY, PERMISSION_SYSTEM_ADMIN, PERMISSION_SYSTEM_READ
from core.backup.restore_commit import close_all_db_handles, wal_checkpoint
from core.config.writes import require_writes
from core.version import INTERNAL_VERSION
from tgc.security import require_token_ctx

router = APIRouter(prefix="/system", tags=["system"])

COUNT_KEYS = (
    "items",
    "vendors",
    "recipes",
    "movements",
    "cash_events",
    "manufacturing_runs",
)


class StartFreshRequest(BaseModel):
    owner_password: str | None = None


@router.get("/state")
def get_system_state(
    request: Request,
    db: Session = Depends(get_session),
    _permission=Depends(require_permission(PERMISSION_SYSTEM_READ)),
    _token: str = Depends(require_token_ctx),
) -> Dict[str, object]:
    count_queries = {
        "items": lambda: db.query(Item).count(),
        "vendors": lambda: db.query(Vendor).count(),
        "recipes": lambda: db.query(Recipe).count(),
        "movements": lambda: db.query(ItemMovement).count(),
        "cash_events": lambda: db.query(CashEvent).count(),
        "manufacturing_runs": lambda: db.query(ManufacturingRun).count(),
    }
    try:
        counts = {key: int(count_queries[key]()) for key in COUNT_KEYS}
        version = request.app.version if getattr(request.app, "version", None) else "unknown"
        schema_version = "baseline"
        table_row = db.execute(
            text(
                "SELECT name FROM sqlite_master "
                "WHERE type='table' AND name IN ('alembic_version','schema_migrations') "
                "ORDER BY CASE name WHEN 'alembic_version' THEN 0 ELSE 1 END LIMIT 1"
            )
        ).fetchone()
        if table_row:
            table_name = str(table_row[0])
            if table_name == "alembic_version":
                ver_row = db.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).fetchone()
                if ver_row and ver_row[0] is not None:
                    schema_version = str(ver_row[0])
            elif table_name == "schema_migrations":
                ver_row = db.execute(text("SELECT version FROM schema_migrations ORDER BY version DESC LIMIT 1")).fetchone()
                if ver_row and ver_row[0] is not None:
                    schema_version = str(ver_row[0])
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail={"error": "bad_request", "message": "system_state_unavailable"},
        ) from exc

    bus_mode = resolve_bus_mode()
    demo_mode = bus_mode == "demo"
    is_first_run = all(int(counts[key]) == 0 for key in COUNT_KEYS)
    basis: List[str] = [key for key in COUNT_KEYS if int(counts[key]) > 0]
    status = "ready"
    if is_first_run:
        status = "empty"
    elif str(schema_version) == "baseline":
        status = "needs_migration"

    return {
        "bus_mode": bus_mode,
        "is_first_run": is_first_run,
        "counts": counts,
        "demo_allowed": demo_mode,
        "basis": basis,
        "build": {
            "version": str(version),
            "internal_version": str(INTERNAL_VERSION),
            "schema_version": str(schema_version),
        },
        "status": status,
    }


def _verify_claimed_prod_reset(prod_db: Path, owner_password: str | None) -> bool:
    """Return True if prod_db is unclaimed OR owner_password matches an enabled owner."""
    if not prod_db.exists() or prod_db.stat().st_size == 0:
        return True
    with closing(sqlite3.connect(str(prod_db), timeout=10)) as con:
        has_table = con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='auth_users' LIMIT 1"
        ).fetchone()
        if not has_table:
            return True
        user_count_row = con.execute("SELECT COUNT(1) FROM auth_users").fetchone()
        user_count = int(user_count_row[0]) if user_count_row else 0
        if user_count == 0:
            return True
        if not owner_password:
            return False
        owner_hashes = con.execute(
            """
            SELECT u.password_hash
            FROM auth_users u
            JOIN auth_user_roles ur ON ur.user_id = u.id
            JOIN auth_roles r ON r.id = ur.role_id
            WHERE u.is_enabled = 1 AND r.key = ?
            """,
            (OWNER_ROLE_KEY,),
        ).fetchall()
    return any(verify_password(owner_password, str(row[0] or "")) for row in owner_hashes)


def _snapshot_existing_prod_db(prod_db: Path) -> Path | None:
    if not prod_db.exists() or prod_db.stat().st_size == 0:
        return None
    backup_dir = prod_db.parent / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d-%H%M%S", time.localtime())
    snapshot_path = backup_dir / f"pre-start-fresh-{ts}.db"
    suffix = 1
    while snapshot_path.exists():
        snapshot_path = backup_dir / f"pre-start-fresh-{ts}-{suffix}.db"
        suffix += 1
    with closing(sqlite3.connect(str(prod_db), timeout=10)) as src, closing(sqlite3.connect(str(snapshot_path))) as dst:
        src.backup(dst)
    return snapshot_path


def _resolve_prod_reset_target() -> Path:
    env_db = os.environ.get("BUS_DB", "").strip()
    if env_db:
        return Path(env_db).resolve()
    return Path(db_path_for_mode("prod"))


@router.post("/start-fresh")
def start_fresh_shop(
    payload: StartFreshRequest | None = Body(default=None),
    db: Session = Depends(get_session),
    _permission=Depends(require_permission(PERMISSION_SYSTEM_ADMIN)),
    _token: str = Depends(require_token_ctx),
    _writes: None = Depends(require_writes),
) -> Dict[str, object]:
    prod_db = _resolve_prod_reset_target()
    owner_password = payload.owner_password if payload is not None else None
    try:
        authorized = _verify_claimed_prod_reset(prod_db, owner_password)
    except sqlite3.Error as exc:
        raise HTTPException(
            status_code=500,
            detail={"error": "bad_request", "message": "start_fresh_failed"},
        ) from exc

    if not authorized:
        raise HTTPException(
            status_code=409,
            detail={
                "error": "owner_confirmation_required",
                "message": "Production database is claimed; owner password confirmation is required to reset.",
            },
        )

    try:
        db.close()
        if prod_db.exists():
            wal_checkpoint(prod_db)
        _snapshot_existing_prod_db(prod_db)
        set_bus_mode("prod")

        close_all_db_handles(dispose_engine)

        for suffix in ("", "-wal", "-shm", "-journal"):
            candidate = Path(f"{prod_db}{suffix}")
            candidate.unlink(missing_ok=True)

        engine = get_engine()
        Base.metadata.create_all(bind=engine)
        ensure_vendors_flags(engine)
        dispose_engine()
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail={"error": "bad_request", "message": "start_fresh_failed"},
        ) from exc

    return {
        "ok": True,
        "restart_required": True,
    }
