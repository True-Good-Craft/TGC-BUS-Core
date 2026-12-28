# SPDX-License-Identifier: AGPL-3.0-or-later
# TGC BUS Core (Business Utility System Core)
# Copyright (C) 2025 True Good Craft
#
# This file is part of TGC BUS Core.
#
# TGC BUS Core is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# TGC BUS Core is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with TGC BUS Core.  If not, see <https://www.gnu.org/licenses/>.

from __future__ import annotations

import base64
import ctypes
import hmac
import json
import logging
import os
import re
import secrets
import sqlite3
import subprocess
import sys
import threading
import time
import uuid
from contextlib import asynccontextmanager
from ctypes import wintypes
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional
from urllib.parse import urlsplit

from fastapi import FastAPI
from fastapi import (
    APIRouter,
    Body,
    Depends,
    File,
    HTTPException,
    Query,
    Request,
    UploadFile,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.responses import RedirectResponse, Response

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.status import HTTP_401_UNAUTHORIZED
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from core.appdb.engine import DB_PATH as DB_FILE, dispose_engine, get_engine, get_session

from core.services.capabilities import registry
from core.services.capabilities.registry import MANIFEST_PATH
from core.policy.guard import require_owner_commit
from core.policy.model import Policy
from core.policy.store import load_policy, save_policy
from core.config.writes import get_writes_enabled, require_writes
from core.plans.commit import commit_local
from core.plans.model import Plan, PlanStatus
from core.plans.preview import preview_plan
from core.plans.store import get_plan, list_plans, save_plan
from core.runtime.core_alpha import CoreAlpha
from core.runtime.policy import PolicyDecision
from core.version import VERSION
from core.backup.crypto import MAX_BACKUP_UPLOAD_BYTES
from core.utils.export import (
    export_db,
    import_preview as _import_preview,
    import_commit as _import_commit,
    list_exports as _list_exports,
    stage_uploaded_backup,
)
from core.journal.inventory import append_inventory
from tgc.bootstrap_fs import DATA, LOGS
from tgc.state import get_state, init_app_state

from pydantic import BaseModel, Field

from core.domain.bootstrap import get_broker
from core.settings.reader_state import (
    get_allowed_local_roots as _reader_roots,
    is_safe_local_root as _is_safe_local_root,
    load_settings as _reader_load,
    save_settings as _reader_save,
    set_allowed_local_roots as _reader_set_roots,
)
from core.reader.api import router as reader_local_router
from core.organizer.api import router as organizer_router
from core.api.utils.devguard import require_dev, is_dev
from core.api.routes import dev as dev_routes
from core.api.routes import transactions as transactions_routes
from core.api.routes import config as config_routes
from core.api.routes import update as update_routes
from core.api.routes import system_state as system_state_routes
from core.api.routes import telemetry as telemetry_routes
from core.api.routes import auth as auth_routes
from core.api.routes import users as users_routes
from core.auth.dependencies import require_permission
from core.auth.permissions import (
    PERMISSION_BACKUP_EXPORT,
    PERMISSION_BACKUP_RESTORE,
    PERMISSION_INVENTORY_WRITE,
    PERMISSION_LOGS_READ,
    PERMISSION_SETTINGS_MANAGE,
    PERMISSION_SETTINGS_READ,
    PERMISSION_SYSTEM_ADMIN,
)
from core.auth.store import count_auth_users

from core.api.errors import error_envelope, normalize_http_exc, normalize_validation_err
from core.config.paths import (
    APP_DIR,
    BUS_ROOT,
    DATA_DIR,
    JOURNALS_DIR,
    IMPORTS_DIR,
    DB_URL,
)
from core.appdb.migrate import ensure_invoice_bootstrap, ensure_vendors_flags
from core.appdb.models import Base
from core.appdb.paths import ui_dir
from core.appdata.paths import db_path_for_mode, resolve_bus_mode
from core.telemetry import emit_startup_telemetry, emit_telemetry, start_telemetry_flush
from core.runtime.instance_lock import acquire_db_owner_lock
from core.utils.pathsafe import PathSafetyError, resolve_path_under_roots

if os.name == "nt":  # pragma: no cover - windows specific
    from core.broker.pipes import NamedPipeServer
    from core.broker.service import PluginBroker, handle_connection
    from core.win.sandbox import spawn_sandboxed
else:  # pragma: no cover - non-windows fallback
    NamedPipeServer = PluginBroker = handle_connection = spawn_sandboxed = None  # type: ignore[assignment]


logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.startup_update_check_lock = threading.Lock()
    app.state.startup_update_check_result = None
    app.state.db_owner_lock = acquire_db_owner_lock(DB_FILE, app_root=BUS_ROOT, port=None)
    try:
        startup_migrations()
    except Exception:
        emit_telemetry("migration_failure", deduplicate=False)
        emit_telemetry("startup_failure", deduplicate=False)
        raise
    try:
        _buscore_writeflag_startup()
        ensure_core_initialized()
    except Exception:
        emit_telemetry("startup_failure", deduplicate=False)
        raise
    emit_startup_telemetry()
    start_telemetry_flush()
    try:
        yield
    finally:
        lock = getattr(app.state, "db_owner_lock", None)
        if lock is not None:
            lock.release()


app = FastAPI(title="BUS Core", version=VERSION, lifespan=lifespan)

# --- Maintenance / Restore Interlock ---------------------------------------
app.state.maintenance = False
app.state.restore_lock = threading.Lock()

MAINT_ALLOW = {
    "/session/token",
    "/openapi.json",
    "/app/db/import/preview",
    "/app/db/import/commit",
}


@app.exception_handler(HTTPException)
async def _http_exc_handler(request: Request, exc: HTTPException):
    # Dev: return as-is.
    if is_dev():
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
    # Prod: sanitize.
    return JSONResponse(status_code=exc.status_code, content=normalize_http_exc(exc.detail))


@app.exception_handler(RequestValidationError)
async def _validation_exc_handler(request: Request, exc: RequestValidationError):
    if is_dev():
        return JSONResponse(status_code=400, content={"detail": exc.errors()})
    return JSONResponse(status_code=400, content=normalize_validation_err(exc))


@app.exception_handler(Exception)
async def _unhandled_exc_handler(request: Request, exc: Exception):
    emit_telemetry("unhandled_application_error", deduplicate=False)
    try:
        log(
            f'[error] req="{getattr(request.state, "req_id", "-")}" '
            f'path="{request.url.path}" class="{exc.__class__.__name__}"'
        )
    except Exception:  # Non-fatal: error logging must not mask the controlled API response.
        pass
    return JSONResponse(status_code=500, content=error_envelope("internal_error"))


CORRELATION_HEADER = "X-Request-ID"


@app.middleware("http")
async def _correlation(request: Request, call_next):
    req_id = request.headers.get(CORRELATION_HEADER) or uuid.uuid4().hex[:12]
    request.state.req_id = req_id
    response = await call_next(request)
    response.headers[CORRELATION_HEADER] = req_id
    return response


_SUCCESS_MILESTONES = {
    ("POST", "/app/contacts"): "first_contact_created",
    ("POST", "/app/recipes"): "first_recipe_created",
    ("POST", "/app/manufacturing/run"): "first_manufacturing_run_completed",
    ("POST", "/app/manufacture"): "first_manufacturing_run_completed",
    ("POST", "/app/stock/in"): "first_stock_recorded",
    ("POST", "/app/stock_in"): "first_stock_recorded",
    ("POST", "/app/finance/expense"): "first_finance_entry_recorded",
    ("POST", "/app/finance/refund"): "first_finance_entry_recorded",
}


@app.middleware("http")
async def _telemetry_milestones(request: Request, call_next):
    response = await call_next(request)
    event_name = _SUCCESS_MILESTONES.get((request.method.upper(), request.url.path))
    if request.method.upper() == "POST" and request.url.path.startswith("/app/invoices/"):
        if request.url.path.endswith("/issue"):
            event_name = "first_invoice_issued"
    if event_name and response.status_code < 400:
        emit_telemetry(event_name)
    return response


@app.middleware("http")
async def maintenance_guard(request: Request, call_next):
    if getattr(request.app.state, "maintenance", False):
        if request.url.path not in MAINT_ALLOW:
            return JSONResponse({"detail": {"error": "maintenance"}}, status_code=503)
    return await call_next(request)

# ---------------------------------------------------------------------------


UI_DIR = ui_dir()
REPO_ROOT = Path(__file__).resolve().parents[2]

# --- BEGIN UI MOUNT ---
app.mount("/ui", StaticFiles(directory=UI_DIR), name="ui")


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return FileResponse(UI_DIR / "Logo.ico", media_type="image/x-icon")


@app.get("/")
def root():
    return RedirectResponse(url=f"/ui/shell.html?v=buscore-{VERSION}", status_code=307)
# --- END UI MOUNT ---

UI_STATIC_DIR = UI_DIR


def _ensure_schema_upgrades(db: Session) -> None:
    def _col_exists(table: str, col: str) -> bool:
        rows = db.execute(text(f"PRAGMA table_info('{table}')")).fetchall()
        return any(r[1] == col for r in rows)  # r[1] = column name

    def _ensure_column(table: str, column: str, ddl: str) -> None:
        if not _col_exists(table, column):
            db.execute(text(f"ALTER TABLE {table} ADD COLUMN {ddl}"))

    # vendors: additive columns
    if not _col_exists("vendors", "role"):
        db.execute(text("ALTER TABLE vendors ADD COLUMN role TEXT DEFAULT 'vendor'"))
    if not _col_exists("vendors", "kind"):
        db.execute(text("ALTER TABLE vendors ADD COLUMN kind TEXT DEFAULT 'org'"))
    if not _col_exists("vendors", "organization_id"):
        db.execute(text("ALTER TABLE vendors ADD COLUMN organization_id INTEGER"))
    if not _col_exists("vendors", "meta"):
        db.execute(text("ALTER TABLE vendors ADD COLUMN meta TEXT"))

    # items: additive column
    _ensure_column("items", "item_type", "item_type TEXT DEFAULT 'product'")
    _ensure_column("items", "location", "location TEXT")
    # Databases created before 0.12.0 lack the archive flag; same definition as the model.
    _ensure_column("items", "is_archived", "is_archived BOOLEAN NOT NULL DEFAULT '0'")

    # Backfill (idempotent)
    db.execute(text("UPDATE vendors SET role='vendor' WHERE role IS NULL"))
    db.execute(text("UPDATE vendors SET kind='org' WHERE kind IS NULL"))
    db.execute(text("UPDATE vendors SET meta='{}' WHERE meta IS NULL OR trim(meta)=''"))
    db.execute(text("UPDATE items SET item_type='product' WHERE item_type IS NULL OR trim(item_type)=''"))

    # Helpful indexes (idempotent)
    db.execute(text("CREATE INDEX IF NOT EXISTS vendors_role_idx ON vendors(role)"))
    db.execute(text("CREATE INDEX IF NOT EXISTS vendors_kind_idx ON vendors(kind)"))
    db.execute(text("CREATE INDEX IF NOT EXISTS vendors_org_idx  ON vendors(organization_id)"))
    db.execute(text("CREATE INDEX IF NOT EXISTS items_item_type_idx ON items(item_type)"))
    db.execute(text("CREATE INDEX IF NOT EXISTS ix_item_movements_source_id ON item_movements(source_id)"))
    db.execute(text("CREATE INDEX IF NOT EXISTS ix_item_movements_source_kind_source_id ON item_movements(source_kind, source_id)"))
    db.execute(text("CREATE INDEX IF NOT EXISTS ix_cash_events_source_kind_source_id ON cash_events(source_kind, source_id)"))

    # ---- ensure vendors.name is NOT unique (unified Vendors/Contacts table) ----
    # Drop any unique index on vendors(name), then create a non-unique index.
    try:
        idx_list = db.execute(text("PRAGMA index_list('vendors')")).fetchall()
        for row in idx_list:
            # PRAGMA index_list columns: seq, name, unique, origin, partial
            idx_name = row[1]
            is_unique = bool(row[2])
            if not is_unique:
                continue
            cols = db.execute(text(f"PRAGMA index_info('{idx_name}')")).fetchall()
            col_names = [c[2] for c in cols]  # seqno, cid, name
            if len(col_names) == 1 and col_names[0] == "name":
                db.execute(text(f'DROP INDEX IF EXISTS "{idx_name}"'))
        # Ensure a non-unique index exists for performance
        db.execute(text("CREATE INDEX IF NOT EXISTS ix_vendors_name ON vendors(name)"))
    except Exception:
        # As a fallback, try the common SQLAlchemy-generated name directly
        db.execute(text("DROP INDEX IF EXISTS ix_vendors_name"))
        db.execute(text("CREATE INDEX IF NOT EXISTS ix_vendors_name ON vendors(name)"))

    db.commit()


def _ensure_demo_seed_database() -> None:
    if os.environ.get("BUS_DB"):
        return
    if resolve_bus_mode() != "demo":
        return
    demo_db = db_path_for_mode("demo")
    if demo_db.exists():
        return
    from scripts.dev_seed import seed_sqlite_demo_db

    ok = seed_sqlite_demo_db(demo_db)
    if not ok:
        raise RuntimeError("demo_seed_failed")


def startup_migrations():
    _ensure_demo_seed_database()
    engine = get_engine()
    # Ensure all declared tables exist before running additive patches.
    Base.metadata.create_all(bind=engine)
    ensure_vendors_flags(engine)
    ensure_invoice_bootstrap(engine)
    db = next(get_session())
    try:
        _ensure_schema_upgrades(db)
    finally:
        db.close()


def get_db(request: Request) -> Generator[Session, None, None]:
    if getattr(request.app.state, "maintenance", False):
        raise HTTPException(status_code=503, detail={"error": "maintenance"})

    db_gen = get_session()
    db = next(db_gen)
    try:
        yield db
    finally:
        db.close()


def _mark_ui_response_uncacheable(resp: Response) -> None:
    resp.headers["Cache-Control"] = "no-store, max-age=0, must-revalidate"
    resp.headers["Pragma"] = "no-cache"
    resp.headers["Expires"] = "0"


async def _nocache_ui(request: Request, call_next):
    resp = await call_next(request)
    if request.url.path.startswith("/ui/"):
        _mark_ui_response_uncacheable(resp)
    return resp


app.add_middleware(BaseHTTPMiddleware, dispatch=_nocache_ui)

PUBLIC_PATHS = {
    "/",
    "/session/token",
    "/favicon.ico",
    "/health",
    "/openapi.json",
    "/docs",
    "/docs/oauth2-redirect",
    "/auth/state",
    "/auth/login",
    "/auth/setup-owner",
    "/auth/recover",
    "/auth/logout",
    "/auth/me",
}
PUBLIC_GET_PATHS = {
    "/app/update/check",
}
PUBLIC_PREFIXES = (
    "/ui/",
    # "/dev/" removed to enforce middleware auth on dev routes
    "/favicon.ico",
)


def _is_dev_route_path(path: str) -> bool:
    return path == "/dev" or path.startswith("/dev/")

def _buscore_writeflag_startup() -> None:
    from core.config.manager import get_dev_writes_enabled

    persisted = get_dev_writes_enabled()
    effective = get_writes_enabled()
    if persisted is not None:
        source = "config file (dev.writes_enabled)"
    else:
        allow_env = os.getenv("ALLOW_WRITES")
        ro_env = os.getenv("READ_ONLY")
        if allow_env is not None or ro_env is not None:
            source = f"env vars (ALLOW_WRITES={allow_env!r}, READ_ONLY={ro_env!r})"
        else:
            source = "default (no config or env override)"

    app.state.allow_writes = effective
    logger.log(
        logging.WARNING if not effective else logging.INFO,
        "[write-gate] startup: writes_enabled=%s source=%s",
        effective,
        source,
    )


def ensure_core_initialized():
    if CORE is None:
        build_app()


@app.get("/dev/paths")
def dev_paths():
    from core.config import paths

    return {
        **{
            k: str(getattr(paths, k))
            for k in [
                "BUS_ROOT",
                "APP_DIR",
                "DATA_DIR",
                "JOURNALS_DIR",
                "IMPORTS_DIR",
                "UI_DIR",
            ]
        },
        "DB_PATH": str(DB_FILE),
    }


@app.get("/ui", include_in_schema=False)
def ui_root():
    return RedirectResponse(url=f"/ui/shell.html?v=buscore-{VERSION}", status_code=307)


@app.get("/ui/index.html", include_in_schema=False)
def ui_index():
    return RedirectResponse(url=f"/ui/shell.html?v=buscore-{VERSION}", status_code=307)


@app.get("/health")
def health() -> Dict[str, Any]:
    return {"ok": True, "version": VERSION}


def _health_details_payload() -> Dict[str, Any]:
    policy_dict: Dict[str, Any] = {}
    try:
        if CORE and hasattr(CORE, "policy") and hasattr(CORE.policy, "as_dict"):
            policy_dict = CORE.policy.as_dict()
    except NameError:
        policy_dict = {}

    rid = None
    try:
        rid = getattr(CORE, "run_id", None)
    except NameError:
        rid = None
    try:
        rid = rid or RUN_ID
    except NameError:  # Compatibility fallback: RUN_ID may be absent during partial module bootstrap.
        pass
    rid = str(rid or uuid.uuid4())

    return {
        "ok": True,
        "version": VERSION,
        "policy": policy_dict,
        "run-id": rid,
    }


@app.get("/health/detailed")
def health_detailed() -> Dict[str, Any]:
    require_dev()
    return _health_details_payload()


@app.get("/")
def _root():
    return RedirectResponse(url=f"/ui/shell.html?v=buscore-{VERSION}")


TOKEN_FILE = DATA_DIR / "session_token.txt"


def _persist_session_token(token: str) -> str:
    global SESSION_TOKEN
    SESSION_TOKEN = token
    try:
        TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
        TOKEN_FILE.write_text(token, encoding="utf-8")
    except Exception:  # Non-fatal fallback: token remains valid in runtime memory if file persistence fails.
        pass
    return token


def _runtime_session_token() -> str | None:
    state = getattr(app.state, "app_state", None)
    tokens = getattr(state, "tokens", None)
    if tokens is None:
        return None
    try:
        token = tokens.current()
    except Exception:
        return None
    token_text = str(token or "").strip()
    return token_text or None


def _expected_session_token() -> str | None:
    # AppState.tokens is the canonical runtime source. Global/file mirrors remain
    # as bootstrap compatibility only when app state is unavailable.
    runtime_token = _runtime_session_token()
    if runtime_token:
        return runtime_token
    expected = str(SESSION_TOKEN or "").strip()
    if expected:
        return expected
    return _load_or_create_token()


def _load_or_create_token() -> str:
    runtime_token = _runtime_session_token()
    if runtime_token:
        return _persist_session_token(runtime_token)
    try:
        if TOKEN_FILE.exists():
            token = TOKEN_FILE.read_text(encoding="utf-8").strip()
            if token:
                return _persist_session_token(token)
        TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
        tok = secrets.token_urlsafe(32)
        return _persist_session_token(tok)
    except Exception:
        tok = secrets.token_urlsafe(32)
        global SESSION_TOKEN
        SESSION_TOKEN = tok
        return tok

@app.get("/session/token")
def session_token(request: Request):
    state = get_state(request)
    with _auth_gate_db() as db:
        user_count = _auth_user_count_for_gate(db)
        if user_count > 0:
            return JSONResponse({"error": "login_required"}, status_code=HTTP_401_UNAUTHORIZED)

    tok = state.tokens.current()
    _persist_session_token(tok)
    resp = JSONResponse({"token": tok})
    resp.set_cookie(
        key=state.settings.session_cookie_name,
        value=tok,
        httponly=True,
        samesite=(state.settings.same_site or "lax").lower(),
        secure=bool(state.settings.secure_cookie),
        path="/",
    )
    return resp

CORE: CoreAlpha | None = None
RUN_ID: str = ""
SESSION_TOKEN: str = ""
LOG_FILE: Path | None = None


def log(msg: str) -> None:
    line = msg.rstrip()
    try:
        print(line, flush=True)
    except Exception:  # Optional console output; file logging remains authoritative.
        pass
    path = LOG_FILE or (LOGS / "core.log")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")


@app.middleware("http")
async def _request_log_mw(request: Request, call_next):
    start = time.time()
    response = None
    try:
        response = await call_next(request)
        return response
    finally:
        elapsed_ms = int((time.time() - start) * 1000)
        summary = {
            "path": request.url.path,
            "method": request.method,
            "elapsed_ms": elapsed_ms,
            "run_id": RUN_ID,
            "status": getattr(response, "status_code", 0),
        }
        log(f"[request] {json.dumps(summary, separators=(',', ':'))}")


def _require_core() -> CoreAlpha:
    if CORE is None:
        raise HTTPException(status_code=503, detail="core_not_initialized")
    return CORE


def _session_cookie_names(req: Request) -> tuple[str, ...]:
    req_app = req.scope.get("app")
    state = getattr(getattr(req_app, "state", None), "app_state", None)
    settings = getattr(state, "settings", None)
    configured_name = str(getattr(settings, "session_cookie_name", "") or "").strip()
    names: list[str] = []
    for name in (configured_name, "bus_session", "session", "sessionid"):
        if name and name not in names:
            names.append(name)
    return tuple(names)


def _extract_token(req: Request) -> str | None:
    # Cookie-only session per SoT. The configured cookie name stays aligned with
    # the bootstrap route, while legacy fallbacks remain accepted.
    for cookie_name in _session_cookie_names(req):
        token = req.cookies.get(cookie_name)
        if token:
            return token
    return None


def get_session_token(request: Request) -> str | None:
    session = getattr(request.state, "session", None)
    if session:
        return session if isinstance(session, str) else getattr(session, "token", None)
    return _extract_token(request)


def validate_session_token(token: Optional[str]) -> bool:
    if not token:
        return False
    expected = _expected_session_token()
    if not expected:
        return False
    try:
        return hmac.compare_digest(token, expected)
    except Exception:
        return token == expected


def _require_token(token: Optional[str]) -> None:
    if not token or not validate_session_token(token):
        raise HTTPException(status_code=HTTP_401_UNAUTHORIZED, detail={"error": "unauthorized"})


def _claimed_auth_context(request: Request) -> Dict[str, str] | None:
    auth_session = getattr(request.state, "auth_session", None)
    auth_user = getattr(request.state, "auth_user", None)
    if not isinstance(auth_session, dict) or not isinstance(auth_user, dict):
        return None
    session_id = str(auth_session.get("id") or "").strip()
    user_id = str(auth_user.get("id") or "").strip()
    if not session_id or not user_id:
        return None
    return {
        "token": f"auth-session:{session_id}",
        "auth_session_id": session_id,
        "user_id": user_id,
    }


def require_token_ctx(request: Request) -> Dict[str, str]:
    claimed_context = _claimed_auth_context(request)
    if claimed_context is not None:
        return claimed_context
    token = get_session_token(request)
    _require_token(token)
    assert token is not None
    return {"token": token}


def require_token(request: Request) -> str:
    claimed_context = _claimed_auth_context(request)
    if claimed_context is not None:
        return claimed_context["token"]
    token = get_session_token(request)
    _require_token(token)
    assert token is not None
    return token


def require_session_token(request: Request) -> str:
    return require_token(request)


async def _require_session(req: Request):
    token = _extract_token(req)
    if not token:
        return JSONResponse({"error": "unauthorized"}, status_code=HTTP_401_UNAUTHORIZED)
    session = token if validate_session_token(token) else None
    if not session:
        return JSONResponse({"error": "unauthorized"}, status_code=HTTP_401_UNAUTHORIZED)
    req.state.session = session
    return None


def _is_missing_auth_table_error(exc: OperationalError) -> bool:
    text_error = str(exc).lower()
    return "no such table" in text_error and "auth_users" in text_error


class _AuthGateDb:
    def __enter__(self) -> Session:
        self._db_gen = get_session()
        self._db = next(self._db_gen)
        return self._db

    def __exit__(self, exc_type, exc, tb) -> None:
        try:
            self._db.close()
        finally:
            self._db_gen.close()


def _auth_gate_db() -> _AuthGateDb:
    return _AuthGateDb()


def _auth_user_count_for_gate(db: Session) -> int:
    try:
        return count_auth_users(db)
    except OperationalError as exc:
        if _is_missing_auth_table_error(exc):
            return 0
        raise


def _attach_claimed_auth_context(request: Request, auth_session, auth_user) -> None:
    request.state.auth_mode = "claimed"
    request.state.auth_session = {
        "id": int(auth_session.id),
        "user_id": int(auth_session.user_id),
        "expires_at": auth_session.expires_at.isoformat() if auth_session.expires_at else None,
    }
    request.state.auth_user = {
        "id": int(auth_user.id),
        "username": str(auth_user.username),
        "username_norm": str(auth_user.username_norm),
    }


async def _require_claimed_auth_session(request: Request, db: Session):
    auth_session, auth_user = auth_routes._current_session(db, request)
    if auth_session is None or auth_user is None:
        return JSONResponse({"error": "auth_required"}, status_code=HTTP_401_UNAUTHORIZED)
    _attach_claimed_auth_context(request, auth_session, auth_user)
    db.commit()
    return None


@app.middleware("http")
async def session_guard(request: Request, call_next):
    p = request.url.path
    if _is_dev_route_path(p) and not is_dev():
        return JSONResponse(status_code=404, content=normalize_http_exc("Not found"))
    if request.method == "OPTIONS":
        return await call_next(request)
    # Make static UI, session bootstrap, brand assets, and exact read-only public routes public
    if p in PUBLIC_PATHS or (request.method == "GET" and p in PUBLIC_GET_PATHS) or any(
        p.startswith(prefix) for prefix in PUBLIC_PREFIXES
    ):
        return await call_next(request)
    try:
        with _auth_gate_db() as db:
            user_count = _auth_user_count_for_gate(db)
            if user_count == 0:
                request.state.auth_mode = "unclaimed"
                failure = await _require_session(request)
            else:
                failure = await _require_claimed_auth_session(request, db)
            if failure:
                return failure
    except SQLAlchemyError:
        logger.exception("[auth] gate unavailable")
        return JSONResponse({"error": "auth_unavailable"}, status_code=503)
    return await call_next(request)


_MUTATING_HTTP_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def _parse_origin_authority(scheme: str, netloc: str) -> tuple[str, str, int] | None:
    clean_scheme = (scheme or "").strip().lower()
    if clean_scheme not in {"http", "https"} or not netloc:
        return None
    try:
        parsed = urlsplit(f"{clean_scheme}://{netloc}")
        hostname = (parsed.hostname or "").strip().lower()
        port = parsed.port or (443 if clean_scheme == "https" else 80)
    except ValueError:
        return None
    if not hostname or parsed.username or parsed.password:
        return None
    return (clean_scheme, hostname, port)


def _request_has_disallowed_browser_origin(request: Request) -> bool:
    origin = request.headers.get("origin")
    if origin is not None:
        raw_origin = origin.strip()
        if not raw_origin or raw_origin.lower() == "null":
            return True
        parsed_origin = urlsplit(raw_origin)
        if parsed_origin.path not in {"", "/"} or parsed_origin.query or parsed_origin.fragment:
            return True
        origin_auth = _parse_origin_authority(parsed_origin.scheme, parsed_origin.netloc)
        target_auth = _parse_origin_authority(request.url.scheme, request.headers.get("host", ""))
        if origin_auth is None or target_auth is None or origin_auth != target_auth:
            return True

    sec_fetch_site = request.headers.get("sec-fetch-site")
    if sec_fetch_site is not None:
        if sec_fetch_site.strip().lower() not in {"same-origin", "none"}:
            return True

    return False


@app.middleware("http")
async def _origin_csrf_guard(request: Request, call_next):
    method = request.method.upper()
    if method == "OPTIONS":
        return await call_next(request)
    if method in _MUTATING_HTTP_METHODS or (
        method == "GET" and request.url.path in PUBLIC_GET_PATHS
    ):
        if _request_has_disallowed_browser_origin(request):
            return JSONResponse(
                status_code=403,
                content=error_envelope("origin_not_allowed"),
            )
    return await call_next(request)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:8765", "http://localhost:8765"],
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Accept", "Content-Type"],
)


# Register last so host validation runs before CORS and session handling.
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["127.0.0.1", "localhost"],
    www_redirect=False,
)


protected = APIRouter(dependencies=[Depends(require_token_ctx)])
protected.include_router(reader_local_router)
protected.include_router(organizer_router)
from core.api.routes.items import router as items_router
from core.api.routes.vendors import router as vendors_router
from core.api.routes.recipes import router as recipes_router
from core.api.routes.jobs import router as jobs_router
from core.api.routes.invoices import router as invoices_router
from core.api.routes.manufacturing import public_router as manufacturing_public_router, router as manufacturing_router
from core.api.routes import logs_api
from core.api.routes.finance_api import router as finance_router
from core.api.routes.ledger_api import public_router as ledger_public_router, router as ledger_router


def _broker():
    return get_broker()


class ExportReq(BaseModel):
    password: str


class ImportReq(BaseModel):
    password: str
    path: str


IMPORT_ERROR_CODES = {
    "path_out_of_roots",
    "cannot_read_file",
    "bad_container",
    "decrypt_failed",
    "password_required",
    "incompatible_schema",
}

SENSITIVE_RESPONSE_KEYS = {
    "debug",
    "detail",
    "engine_url",
    "error",
    "exception",
    "info",
    "path",
    "raw",
    "stack",
    "trace",
    "traceback",
}

SENSITIVE_RESPONSE_RE = re.compile(
    r"Traceback \(most recent call last\)|raw_exception_detail|[A-Za-z]:[\\/]|\\\\|/home/|/Users/|/\.ssh/|\.db\b",
    re.IGNORECASE,
)


def _safe_string(value: Any, fallback: str = "detail_suppressed") -> str:
    text = str(value)
    return fallback if SENSITIVE_RESPONSE_RE.search(text) else text


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _safe_import_preview_response(result: Dict[str, Any]) -> Dict[str, Any]:
    counts = result.get("table_counts")
    safe_counts: Dict[str, int] = {}
    if isinstance(counts, dict):
        for name, count in counts.items():
            safe_counts[_safe_string(name)] = _safe_int(count)
    schema_version = result.get("schema_version")
    return {
        "ok": True,
        "table_counts": safe_counts,
        "schema_version": schema_version if isinstance(schema_version, int) or schema_version is None else None,
    }


def _safe_import_commit_response(result: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "ok": True,
        "replaced": bool(result.get("replaced")),
        "restart_required": bool(result.get("restart_required")),
    }


def _is_sensitive_response_key(key: Any) -> bool:
    normalized = str(key).strip().lower()
    return normalized in SENSITIVE_RESPONSE_KEYS or any(part in normalized for part in SENSITIVE_RESPONSE_KEYS)


def _safe_public_json(value: Any, *, depth: int = 0) -> Any:
    if depth > 6:
        return "detail_suppressed"
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return _safe_string(value)
    if isinstance(value, list):
        return [_safe_public_json(item, depth=depth + 1) for item in value[:100]]
    if isinstance(value, dict):
        safe: Dict[str, Any] = {}
        for raw_key, raw_value in list(value.items())[:100]:
            if _is_sensitive_response_key(raw_key):
                safe[str(raw_key)] = "detail_suppressed"
                continue
            safe[str(raw_key)] = _safe_public_json(raw_value, depth=depth + 1)
        return safe
    return _safe_string(value)


def _safe_transform_proposal(proposal: Any) -> Dict[str, Any]:
    if proposal is None:
        return {}
    if not isinstance(proposal, dict):
        return {"value": _safe_public_json(proposal)}
    safe = _safe_public_json(proposal)
    return safe if isinstance(safe, dict) else {}


def _safe_policy_reasons(reasons: Any) -> List[str]:
    if not isinstance(reasons, list):
        return []
    return [_safe_string(reason, "policy_detail_suppressed") for reason in reasons[:50]]


def _safe_action_result(result: Any) -> Dict[str, Any]:
    if not isinstance(result, dict):
        return {"status": "error", "error": "action_failed"}
    safe: Dict[str, Any] = {}
    if "action_id" in result:
        safe["action_id"] = result.get("action_id")
    status = str(result.get("status") or "error")
    safe["status"] = status
    if status != "ok" or "error" in result:
        safe["error"] = "action_failed"
    return safe


def _safe_commit_summary(summary: Any) -> Dict[str, Any]:
    if not isinstance(summary, dict):
        return {"ok": False, "results": []}
    results = summary.get("results")
    return {
        "ok": bool(summary.get("ok")),
        "results": [_safe_action_result(item) for item in results] if isinstance(results, list) else [],
    }


def _safe_plan_dump(plan: Plan) -> Dict[str, Any]:
    payload = plan.model_dump(mode="json")
    stats = payload.get("stats")
    if isinstance(stats, dict) and "last_commit" in stats:
        stats["last_commit"] = _safe_commit_summary(stats.get("last_commit"))
    return payload


@protected.post("/app/db/export")
def app_export(
    req: ExportReq,
    _permission=Depends(require_permission(PERMISSION_BACKUP_EXPORT)),
    _writes: None = Depends(require_writes),
):
    if not req.password:
        raise HTTPException(status_code=400, detail={"error": "password_required"})
    try:
        res = export_db(req.password)
    except Exception:
        emit_telemetry("backup_failure", deduplicate=False)
        raise
    if not res.get("ok"):
        emit_telemetry("backup_failure", deduplicate=False)
        raise HTTPException(
            status_code=400,
            detail={"error": res.get("error", "export_failed")},
        )
    emit_telemetry("first_backup_exported")
    return res


@protected.get("/app/db/exports")
def app_exports(
    _permission=Depends(require_permission(PERMISSION_BACKUP_EXPORT)),
    _writes: None = Depends(require_writes),
):
    return {"ok": True, "exports": _list_exports()}


@protected.post("/app/db/import/upload")
async def app_import_upload(
    file: UploadFile = File(...),
    _permission=Depends(require_permission(PERMISSION_BACKUP_RESTORE)),
    _w: None = Depends(require_writes),
):
    data = await file.read(MAX_BACKUP_UPLOAD_BYTES + 1)
    res = stage_uploaded_backup(file.filename, data)
    if not res.get("ok"):
        for code in ("bad_container", "incompatible_schema", "upload_too_large"):
            if res.get("error") == code:
                raise HTTPException(status_code=400, detail={"error": code})
        raise HTTPException(status_code=400, detail={"error": "upload_failed"})
    return {"ok": True, "path": res["path"], "bytes_written": res["bytes_written"]}


@protected.post("/app/db/import/preview")
def app_import_preview(
    req: ImportReq,
    _permission=Depends(require_permission(PERMISSION_BACKUP_RESTORE)),
    _w: None = Depends(require_writes),
):
    res = _import_preview(req.path, req.password)
    if not res.get("ok"):
        err = res.get("error", "preview_failed")
        if err in IMPORT_ERROR_CODES:
            raise HTTPException(status_code=400, detail={"error": err})
        raise HTTPException(status_code=400, detail={"error": "preview_failed"})
    return _safe_import_preview_response(res)


@protected.post("/app/db/import/commit")
def app_import_commit(
    req: ImportReq,
    request: Request,
    _permission=Depends(require_permission(PERMISSION_BACKUP_RESTORE)),
    _w: None = Depends(require_writes),
):
    emit_telemetry("restore_attempted", deduplicate=False)
    app = request.app
    dev = os.environ.get("BUS_DEV") in {"1", "true", "True"}
    _log = lambda s: log(f"[restore] commit: {s}")

    lock = getattr(app.state, "restore_lock", None)
    if lock is not None and not lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail={"error": "restore_in_progress"})

    app.state.maintenance = True
    _log("starting")
    def _dispose_all():
        state = getattr(request.app, "state", None)
        eng = None
        if state is not None:
            state_db = getattr(state, "db", None)
            eng = getattr(state_db, "engine", None) or getattr(state, "engine", None)
        try:
            if eng is not None and hasattr(eng, "dispose"):
                eng.dispose()
        except Exception:  # Best-effort cleanup; engine disposal may already be complete.
            pass
        try:
            dispose_engine()
        except Exception:  # Best-effort restart; restore/import result is already finalized.
            pass

    try:
        res = _import_commit(
            req.path,
            req.password,
            dispose_call=_dispose_all,
            dev_mode=dev,
            log_func=_log,
        )
        if not res.get("ok"):
            err = res.get("error", "commit_failed")
            if err in IMPORT_ERROR_CODES:
                if dev and res.get("info"):
                    _log(f"debug info suppressed from response: {res.get('info')}")
                raise HTTPException(status_code=400, detail={"error": err})
            detail = {"error": "commit_failed"}
            if dev and res.get("info"):
                _log(f"debug info suppressed from response: {res.get('info')}")
            raise HTTPException(status_code=400, detail=detail)
        emit_telemetry("restore_completed", deduplicate=False)
        emit_telemetry("import_completed", deduplicate=False)
        return _safe_import_commit_response(res)
    except HTTPException:
        emit_telemetry("restore_failure", deduplicate=False)
        emit_telemetry("import_failed", deduplicate=False)
        raise
    except Exception:
        emit_telemetry("restore_failure", deduplicate=False)
        emit_telemetry("import_failed", deduplicate=False)
        raise
    finally:
        app.state.maintenance = False
        try:
            if lock is not None and lock.locked():
                lock.release()
        except Exception:  # Best-effort cleanup; lock may already be released by the owner.
            pass


# --- Debug: journal info (auth required; does NOT require writes on) ---
@protected.get("/dev/journal/info", dependencies=[Depends(require_dev)])
def journal_info(n: int = 5):
    journal_path = JOURNALS_DIR / "inventory.jsonl"
    exists = journal_path.exists()
    lines: List[str] = []
    if exists:
        try:
            from collections import deque

            with journal_path.open("r", encoding="utf-8") as handle:
                lines = list(deque(handle, maxlen=max(1, min(int(n), 200))))
        except Exception as exc:
            log(f"[dev.journal.info] read failed: {type(exc).__name__}")
            lines = ["__read_error__"]
    return {
        "BUS_ROOT": str(BUS_ROOT),
        "APP_DIR": str(APP_DIR),
        "DATA_DIR": str(DATA_DIR),
        "JOURNAL_DIR": str(JOURNALS_DIR),
        "inventory_path": str(journal_path),
        "exists": exists,
        "tail": lines,
    }


class InventoryRun(BaseModel):
    inputs: Dict[int, float] = Field(default_factory=dict)
    outputs: Dict[int, float] = Field(default_factory=dict)
    note: Optional[str] = None


def _db_conn() -> sqlite3.Connection:
    DB_FILE.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(DB_FILE), timeout=30)
    con.row_factory = sqlite3.Row
    try:
        con.execute("PRAGMA journal_mode=WAL")
    except sqlite3.DatabaseError:  # Optional SQLite tuning; foreign-key enforcement remains required.
        pass
    con.execute("PRAGMA foreign_keys=ON")
    return con


@app.post("/app/inventory/run")
def inventory_run(
    body: InventoryRun,
    token: str = Depends(require_token),
    _permission=Depends(require_permission(PERMISSION_INVENTORY_WRITE)),
    _writes: None = Depends(require_writes),
):
    inputs = {int(k): float(v) for k, v in (body.inputs or {}).items()}
    outputs = {int(k): float(v) for k, v in (body.outputs or {}).items()}
    ids = set(inputs) | set(outputs)

    deltas: Dict[int, float] = {}
    for iid in ids:
        deltas[iid] = outputs.get(iid, 0.0) - inputs.get(iid, 0.0)

    with _db_conn() as con:
        existing: set[int] = set()
        if ids:
            placeholders = ",".join("?" * len(ids))
            query = f"SELECT id FROM items WHERE id IN ({placeholders})"  # nosec B608
            rows = con.execute(query, list(ids)).fetchall()
            existing = {int(row["id"]) for row in rows}
        missing = sorted(iid for iid in ids if iid not in existing)
        if missing:
            raise HTTPException(
                status_code=400,
                detail={
                    "error": "Invalid IDs",
                    "missing_items": missing,
                    "missing_vendors": [],
                },
            )

        cur = con.cursor()
        try:
            cur.execute("BEGIN")
            for iid, delta in deltas.items():
                cur.execute(
                    "UPDATE items SET qty_stored = COALESCE(qty_stored, 0) + ? WHERE id = ?",
                    (delta, iid),
                )
            con.commit()
        except Exception:
            con.rollback()
            raise

    snapshot_version = int(time.time())
    record = {
        "ts": snapshot_version,
        "op": "inventory_run",
        "inputs": inputs,
        "outputs": outputs,
        "deltas": deltas,
        "note": body.note,
        "snapshot_version": snapshot_version,
    }
    _append_inventory(record)

    return {"ok": True, "deltas": deltas, "snapshot_version": snapshot_version}


def _append_inventory(entry: dict) -> None:
    try:
        append_inventory(entry)
    except Exception:  # pragma: no cover - defensive
        logger.exception("Failed to append inventory journal entry")


@protected.get("/dev/ping_plugin")
def dev_ping_plugin():
    """
    Spawns a sandboxed plugin host that connects over a unique pipe,
    performs hello+ping, then exits. Returns {"ok": true} if handshake worked.
    """

    if (
        os.name != "nt"
        or NamedPipeServer is None
        or PluginBroker is None
        or handle_connection is None
        or spawn_sandboxed is None
    ):
        raise HTTPException(status_code=501, detail="windows_only")

    pipe = r"\\.\pipe\buscore-" + str(uuid.uuid4())
    broker = PluginBroker()
    server = NamedPipeServer(pipe)
    server.start(lambda conn: handle_connection(conn, broker))

    cmd = (
        f'"{sys.executable}" -m tgc.plugin_host.main '
        f'--pipe-name "{pipe}" --plugin-id test'
    )

    ph = th = hjob = None
    try:
        ph, th, hjob = spawn_sandboxed(cmd)
        try:
            import win32con  # type: ignore
            import win32event  # type: ignore
            import win32process  # type: ignore
        except Exception as exc:  # pragma: no cover - missing pywin32
            raise HTTPException(status_code=500, detail="win32_runtime_missing") from exc

        wait_rc = win32event.WaitForSingleObject(ph, 5000)
        # Best-effort: stop server; the job will kill the host on close
        server.stop()
        if wait_rc != win32con.WAIT_OBJECT_0:
            raise HTTPException(status_code=504, detail="plugin_timeout")
        exit_code = win32process.GetExitCodeProcess(ph)
        if exit_code != 0:
            raise HTTPException(status_code=500, detail="plugin_failed")
    finally:
        if os.name == "nt":
            try:
                import win32file  # type: ignore
            except Exception:
                win32file = None  # type: ignore
            if "win32file" in locals() and win32file is not None:  # pragma: no cover - windows only
                for handle in (th, ph, hjob):
                    if handle:
                        try:
                            win32file.CloseHandle(handle)
                        except Exception:  # Best-effort cleanup; Windows handle may already be closed.
                            pass
        server.stop()

    return {"ok": True}


def _decode_local_id(local_id: str) -> str:
    """Decode a local:<b64url(path)> identifier into an absolute path."""

    try:
        b64 = local_id.split(":", 1)[1]
        pad = "=" * (-len(b64) % 4)
        return base64.urlsafe_b64decode(b64 + pad).decode()
    except Exception as exc:  # pragma: no cover - defensive
        raise HTTPException(status_code=400, detail="bad_local_id") from exc


def _allowed_local_path(path: str) -> bool:
    """Return True if the path is within the configured local roots."""

    try:
        _resolve_allowed_local_path(path)
    except HTTPException:
        return False
    return True


def _configured_local_roots() -> list[Path]:
    broker = _broker()
    try:
        settings = broker._catalog._providers["local_fs"]._settings()  # type: ignore[attr-defined]
        raw_roots = settings.get("local_roots", [])
    except Exception:
        raw_roots = []
    return [
        Path(p)
        for p in raw_roots
        if isinstance(p, str) and p.strip() and _is_safe_local_root(p)
    ]


def _resolve_allowed_local_path(path: str) -> Path:
    try:
        return resolve_path_under_roots(path, _configured_local_roots())
    except PathSafetyError as exc:
        if exc.code == "path_empty":
            raise HTTPException(status_code=400, detail="bad_local_path") from exc
        raise HTTPException(status_code=403, detail="path_not_allowed") from exc



def _list_windows_drives() -> List[Dict[str, Any]]:
    drives: List[Dict[str, Any]] = []
    try:
        bitmask = ctypes.windll.kernel32.GetLogicalDrives()
        letters = [chr(ord("A") + i) for i in range(26) if bitmask & (1 << i)]
        get_drive_type_w = ctypes.windll.kernel32.GetDriveTypeW
        drive_types = {
            0: "unknown",
            1: "invalid",
            2: "removable",
            3: "fixed",
            4: "remote",
            5: "cdrom",
            6: "ramdisk",
        }
        get_volume_information_w = ctypes.windll.kernel32.GetVolumeInformationW
        for letter in letters:
            root = f"{letter}:\\"
            dtype = drive_types.get(get_drive_type_w(root), "unknown")
            label_buf = ctypes.create_unicode_buffer(256)
            fs_buf = ctypes.create_unicode_buffer(256)
            serial = wintypes.DWORD()
            max_comp = wintypes.DWORD()
            flags = wintypes.DWORD()
            try:
                ok = get_volume_information_w(
                    root,
                    label_buf,
                    256,
                    ctypes.byref(serial),
                    ctypes.byref(max_comp),
                    ctypes.byref(flags),
                    fs_buf,
                    256,
                )
                label = label_buf.value if ok else ""
            except Exception:  # Optional Windows volume metadata; continue with an empty label.
                label = ""
            drives.append({"path": root, "label": label, "type": dtype})
    except Exception:  # Optional Windows drive enumeration; POSIX mounts and configured roots still work.
        pass
    return drives


def _list_posix_mounts() -> List[Dict[str, Any]]:
    mounts: List[Dict[str, Any]] = []
    try:
        with open("/proc/mounts", "r", encoding="utf-8") as handle:
            seen: set[str] = set()
            for line in handle:
                parts = line.split()
                if len(parts) >= 2:
                    mount_point = parts[1]
                    if mount_point not in seen and (
                        mount_point == "/"
                        or mount_point.startswith("/mnt")
                        or mount_point.startswith("/Volumes")
                    ):
                        seen.add(mount_point)
                        mounts.append({"path": mount_point, "label": "", "type": "mount"})
    except Exception:
        for fallback in ("/", "/mnt", "/Volumes"):
            if os.path.exists(fallback):
                mounts.append({"path": fallback, "label": "", "type": "mount"})
    return mounts


def _with_run_id(payload: Dict[str, Any]) -> Dict[str, Any]:
    payload = dict(payload)
    payload.setdefault("run_id", RUN_ID)
    return payload


@protected.get("/settings/reader", response_model=None)
def get_reader_settings(
    _permission=Depends(require_permission(PERMISSION_SETTINGS_READ)),
) -> Dict[str, Any]:
    return _reader_load()


@protected.post("/settings/reader", response_model=None)
def post_reader_settings(
    payload: Dict[str, Any] = Body(default={}),
    _permission=Depends(require_permission(PERMISSION_SETTINGS_MANAGE)),
    _writes: None = Depends(require_writes),
) -> Dict[str, Any]:  # type: ignore[assignment]
    payload = dict(payload) if isinstance(payload, dict) else {}

    if "local_roots" in payload:
        candidate_roots = payload.pop("local_roots")
        if not isinstance(candidate_roots, list):
            raise HTTPException(status_code=400, detail="local_root_invalid")
        try:
            _reader_set_roots(candidate_roots)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    if payload:
        try:
            _reader_save(payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "settings": _reader_load()}


@protected.get("/policy")
def get_policy(_permission=Depends(require_permission(PERMISSION_SETTINGS_READ))) -> Dict[str, Any]:
    return load_policy().model_dump()


@protected.post("/policy")
def set_policy(
    policy: Policy = Body(...),
    _permission=Depends(require_permission(PERMISSION_SETTINGS_MANAGE)),
    _writes: None = Depends(require_writes),
) -> Dict[str, Any]:
    save_policy(policy)
    return policy.model_dump()


@protected.post("/plans")
def create_plan(
    plan: Plan = Body(...),
    _permission=Depends(require_permission(PERMISSION_SYSTEM_ADMIN)),
    _writes: None = Depends(require_writes),
) -> Dict[str, Any]:
    normalized = plan.model_copy(update={"status": PlanStatus.DRAFT, "stats": {}})
    save_plan(normalized)
    return normalized.model_dump()


@protected.get("/plans")
def plans_index(_permission=Depends(require_permission(PERMISSION_SYSTEM_ADMIN))) -> List[Dict[str, Any]]:
    return list_plans()


@protected.get("/plans/{plan_id}")
def plans_get(
    plan_id: str,
    _permission=Depends(require_permission(PERMISSION_SYSTEM_ADMIN)),
) -> Dict[str, Any]:
    plan = get_plan(plan_id)
    if not plan:
        raise HTTPException(status_code=404, detail="plan_not_found")
    return _safe_plan_dump(plan)


@protected.post("/plans/{plan_id}/preview")
def plans_preview(
    plan_id: str,
    _permission=Depends(require_permission(PERMISSION_SYSTEM_ADMIN)),
    _writes: None = Depends(require_writes),
) -> Dict[str, Any]:
    plan = get_plan(plan_id)
    if not plan:
        raise HTTPException(status_code=404, detail="plan_not_found")
    stats = preview_plan(plan)
    updated = plan.model_copy(update={"status": PlanStatus.PREVIEWED, "stats": stats})
    save_plan(updated)
    return {"ok": True, "stats": stats}


@protected.post("/plans/{plan_id}/commit")
def plans_commit(
    plan_id: str,
    request: Request,
    _permission=Depends(require_permission(PERMISSION_SYSTEM_ADMIN)),
    _writes: None = Depends(require_writes),
) -> Dict[str, Any]:
    plan = get_plan(plan_id)
    if not plan:
        raise HTTPException(status_code=404, detail="plan_not_found")
    require_owner_commit(request)
    summary = commit_local(plan)
    safe_summary = _safe_commit_summary(summary)
    status = PlanStatus.COMMITTED if safe_summary.get("ok") else PlanStatus.FAILED
    stats = dict(plan.stats or {})
    stats["last_commit"] = safe_summary
    updated = plan.model_copy(update={"status": status, "stats": stats})
    save_plan(updated)
    return safe_summary


@protected.post("/plans/{plan_id}/export")
def plans_export(
    plan_id: str,
    _permission=Depends(require_permission(PERMISSION_SYSTEM_ADMIN)),
    _writes: None = Depends(require_writes),
) -> Response:
    plan = get_plan(plan_id)
    if not plan:
        raise HTTPException(status_code=404, detail="plan_not_found")
    return JSONResponse(_safe_plan_dump(plan))


@protected.get("/capabilities")
def get_capabilities(_permission=Depends(require_permission(PERMISSION_SETTINGS_READ))) -> Dict[str, Any]:
    manifest = registry.emit_manifest_async()
    return _with_run_id(manifest)


@protected.post("/execTransform")
def exec_transform(
    body: Dict[str, Any] = Body(...),
    _permission=Depends(require_permission(PERMISSION_SYSTEM_ADMIN)),
    _writes: None = Depends(require_writes),
) -> Dict[str, Any]:
    core = _require_core()
    plugin = str(body.get("plugin") or "").strip()
    fn = str(body.get("fn") or "").strip()
    idempotency_key = str(body.get("idempotency_key") or "").strip()
    if not plugin or not fn or not idempotency_key:
        raise HTTPException(status_code=400, detail="Missing plugin/fn/idempotency_key")
    input_payload = body.get("input") or {}
    limits = body.get("limits") or {}
    outcome = core.transform(
        plugin_id=plugin,
        fn=fn,
        input_payload=input_payload,
        limits=limits,
        idempotency_key=idempotency_key,
    )
    proposal = outcome.get("proposal")
    policy = outcome.get("policy")
    if isinstance(policy, PolicyDecision):
        policy_block = {"decision": _safe_string(policy.decision, "deny"), "reasons": _safe_policy_reasons(list(policy.reasons))}
    elif isinstance(policy, dict):
        policy_block = {
            "decision": _safe_string(policy.get("decision", "deny"), "deny"),
            "reasons": _safe_policy_reasons(policy.get("reasons", [])),
        }
    else:
        policy_block = {"decision": "deny", "reasons": ["unknown_policy"]}
    return _with_run_id({"proposal": _safe_transform_proposal(proposal), "policy": policy_block})


@protected.post("/policy.simulate")
def policy_simulate(
    body: Dict[str, Any] = Body(...),
    _permission=Depends(require_permission(PERMISSION_SYSTEM_ADMIN)),
    _writes: None = Depends(require_writes),
) -> Dict[str, Any]:
    core = _require_core()
    intent = str(body.get("intent") or "").strip()
    metadata = body.get("metadata") or {}
    decision = core.policy.simulate(intent, metadata)
    payload = {
        "decision": decision.decision,
        "reasons": list(decision.reasons),
    }
    return _with_run_id(payload)


@protected.post("/nodes.manifest.sync")
def manifest_sync(
    body: Dict[str, Any] = Body(...),
    _permission=Depends(require_permission(PERMISSION_SYSTEM_ADMIN)),
    _writes: None = Depends(require_writes),
) -> Dict[str, Any]:
    manifest = body.get("manifest")
    if not isinstance(manifest, dict):
        raise HTTPException(status_code=400, detail="invalid_manifest")
    if not registry.validate_signature(manifest):
        raise HTTPException(status_code=400, detail="signature_invalid")
    return _with_run_id({"ok": True})


@protected.get("/transparency.report")
def transparency_report(_permission=Depends(require_permission(PERMISSION_SETTINGS_READ))) -> Dict[str, Any]:
    core = _require_core()
    report = core.transparency_report()
    report["manifest_path"] = str(MANIFEST_PATH)
    return _with_run_id(report)


@protected.get("/logs")
def logs(_permission=Depends(require_permission(PERMISSION_LOGS_READ))) -> Dict[str, Any]:
    path = LOG_FILE or (LOGS / "core.log")
    if not path.exists():
        return _with_run_id({"logs": []})
    lines = path.read_text(encoding="utf-8").splitlines()[-200:]
    return _with_run_id({"logs": lines})


@protected.get("/local/available_drives", response_model=None)
def local_available_drives(_permission=Depends(require_permission(PERMISSION_SYSTEM_ADMIN))) -> Dict[str, Any]:
    if os.name == "nt":
        return {"drives": _list_windows_drives()}
    return {"drives": _list_posix_mounts()}


@protected.get("/local/validate_path", response_model=None)
def local_validate_path(
    path: str = Query(..., min_length=1),
    _permission=Depends(require_permission(PERMISSION_SYSTEM_ADMIN)),
) -> Dict[str, Any]:
    try:
        resolved_path = _resolve_allowed_local_path(path)
    except HTTPException:
        return {"ok": False, "reason": "path_not_allowed"}
    if not resolved_path.exists():
        return {"ok": False, "reason": "not_found", "path": str(resolved_path)}
    if not resolved_path.is_dir():
        return {"ok": False, "reason": "not_directory", "path": str(resolved_path)}
    return {"ok": True, "path": str(resolved_path)}


@protected.post("/open/local", response_model=None)
def open_local(
    payload: Dict[str, Any],
    _permission=Depends(require_permission(PERMISSION_SYSTEM_ADMIN)),
    _writes: None = Depends(require_writes),
) -> Dict[str, Any]:
    """Open a local file or folder in the system file explorer."""

    item_id = payload.get("id") if isinstance(payload, dict) else None
    if not item_id or not isinstance(item_id, str) or not item_id.startswith("local:"):
        raise HTTPException(status_code=400, detail="missing_local_id")

    resolved_path = _resolve_allowed_local_path(_decode_local_id(item_id))
    resolved_path_str = str(resolved_path)

    try:
        if os.name == "nt":
            if resolved_path.is_file():
                subprocess.Popen(["explorer", "/select,", resolved_path_str])
            else:
                os.startfile(resolved_path_str)  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", resolved_path_str])
    except Exception as exc:  # pragma: no cover - platform specific
        raise HTTPException(status_code=500, detail="open_failed") from exc

    return {"ok": True}


@protected.post("/server/restart", response_model=None)
def server_restart(
    _permission=Depends(require_permission(PERMISSION_SYSTEM_ADMIN)),
    _writes: None = Depends(require_writes),
) -> Dict[str, Any]:
    """Exit the running process so it can be restarted manually."""

    try:
        import threading

        threading.Timer(0.25, lambda: os._exit(0)).start()
        return {"ok": True, "message": "Exiting process; restart manually."}
    except Exception as exc:  # pragma: no cover - defensive
        raise HTTPException(status_code=500, detail="restart_failed") from exc


# Dev endpoints: require both auth and dev mode.
app.include_router(
    dev_routes.router,
    dependencies=[Depends(require_token_ctx), Depends(require_dev)],
)

app.include_router(protected)

# Canonical HTTP runtime surface. Native entry is launcher.py; containers use
# `uvicorn core.api.http:create_app --factory`.
def create_app():
    init_app_state(app)
    if not getattr(app.state, "_domain_routes_registered", False):
        app.include_router(items_router, prefix="/app")
        app.include_router(vendors_router, prefix="/app")
        app.include_router(recipes_router, prefix="/app")
        app.include_router(jobs_router, prefix="/app")
        app.include_router(invoices_router, prefix="/app")
        app.include_router(manufacturing_router, prefix="/app")
        app.include_router(manufacturing_public_router, prefix="/app")
        app.include_router(logs_api.public_router)
        app.include_router(logs_api.router)
        app.include_router(ledger_public_router, prefix="/app")
        app.include_router(ledger_router, prefix="/app")
        # Finance v1: MUST be /app/finance/...
        app.include_router(finance_router, prefix="/app")
        app.include_router(transactions_routes.router, prefix="/app")
        app.include_router(config_routes.router, prefix="/app")
        app.include_router(telemetry_routes.router, prefix="/app")
        app.include_router(update_routes.router, prefix="/app")
        app.include_router(system_state_routes.router, prefix="/app")
        app.include_router(users_routes.router, prefix="/app")
        app.include_router(auth_routes.router)
        app.state._domain_routes_registered = True
    return app


# Convenience in-process app instance for launcher/test internals. This is not
# the advertised runtime entry surface.
APP = create_app()

# Resolve license path correctly when running under PyInstaller ONEFILE
BASE_DIR = Path(getattr(sys, "_MEIPASS", Path.cwd()))
LICENSE_DIR = BASE_DIR / "license"

APP.mount("/license", StaticFiles(directory=str(LICENSE_DIR)), name="license")

def build_app():
    global CORE, RUN_ID, SESSION_TOKEN, LOG_FILE
    from core.config.manager import load_config as load_runtime_config

    policy_path = Path("config/policy.json")
    CORE = CoreAlpha(policy_path=policy_path)
    RUN_ID = CORE.run_id
    SESSION_TOKEN = _load_or_create_token()
    DATA.mkdir(parents=True, exist_ok=True)
    CORE.configure_session_token(SESSION_TOKEN)
    app.state.broker = get_broker()
    LOG_FILE = LOGS / f"core_{RUN_ID}.log"
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    telemetry_cfg = load_runtime_config().telemetry
    telemetry_status = (
        "enabled"
        if telemetry_cfg.enabled and telemetry_cfg.disclosure_acknowledged
        else "disabled"
        if telemetry_cfg.disclosure_acknowledged
        else "awaiting_disclosure"
    )
    banner = f"[trust] mode={CORE.policy.mode} telemetry={telemetry_status} data={DATA} logs={LOGS}"
    print(banner)
    log(banner)
    return app, SESSION_TOKEN


__all__ = [
    "app",
    "APP",
    "APP_DIR",
    "DATA_DIR",
    "DB_URL",
    "UI_DIR",
    "UI_STATIC_DIR",
    "build_app",
    "create_app",
    "SESSION_TOKEN",
]
