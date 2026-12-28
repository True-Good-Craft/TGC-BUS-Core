# 03_DATA_CONFIG_AND_STATE_MODEL

Use this map to locate durable, generated and temporary state. Follow [runtime components](01_SYSTEM_MAP.md#runtime-components) to the owning process and [security controls](04_SECURITY_TRUST_AND_OPERATIONS.md) to the access checks.

## State Authority Matrix

Stability in this phase depends on one durable authority per class of state. Durable business and operator state should live in local Core-owned storage, with AppData-backed files and the SQLite database as the primary authorities. Repo-local mutable state is still present in places, but where it exists it should be treated as drift or technical debt rather than the preferred long-term shape.

| State concern | Backing | Status | Authority | Notes |
| --- | --- | --- | --- | --- |
| Inventory, vendors/contacts, ledger, finance, recipes, manufacturing, jobs, invoices | DB-backed | Canonical | SQLite schema in `core/appdb/models.py`, `core/appdb/models_recipes.py`, `core/appdb/models_jobs.py`, and `core/appdb/models_invoices.py` | Main durable business state. |
| DB path selection | Config/env-derived | Canonical | `core/appdata/paths.py::resolve_db_path()` | Uses `BUS_DB` override or bus mode. |
| Bus mode (`demo` / `prod`) | File/env-backed | Canonical | `core/appdata/paths.py::resolve_bus_mode()` | Priority: `bus_mode.json`, env var, flag file, default. |
| App runtime config | File-backed | Canonical | `%LOCALAPPDATA%\BUSCore\config.json` via `core/config/manager.py` | Single durable app-runtime authority for launcher, UI, backup, updates, telemetry consent, write gate, policy fields, and top-level `update_check_first_reported`. |
| Legacy app-local config fallback | File-backed | Legacy | `%LOCALAPPDATA%\BUSCore\app\config.json` via compatibility reads in `core/config/manager.py` | Read-only fallback for recognized old keys (`writes_enabled`, `role`, `plan_only`) when canonical values are absent. |
| Reader roots / Drive include settings | File-backed | Canonical | `%LOCALAPPDATA%\BUSCore\settings_reader.json` via `core/settings/reader_state.py` | Governs local FS behavior. Stored `drive_includes` values are retained and unused by any route. |
| Plugin enabled flags | Repo-local file-backed | Legacy | `data/settings_plugins.json` | No route or startup step reads or writes it. An existing file is left in place. |
| Legacy plugin enable flags | Repo-local file-backed | Legacy | `data/plugins_state.json` via `core/plugins_state.py` | The retained capability runtime can still read it. No app code writes it, and no plugin is loaded for it to apply to. |
| First-run / demo readiness | Derived runtime state | Canonical | `GET /app/system/state` from DB counts + bus mode | UI adds secondary local flags on top. |
| Onboarding complete / EULA accepted / imperial mode | localStorage/UI state | Secondary | `core/ui/app.js` | UI-facing state only; not the source of business truth. |
| Session/auth state | Runtime token or DB session | Mode-dependent | `AppState.tokens`, `session_token.txt`, `auth_sessions` | `tgc.security.require_token_ctx` is a compatibility wrapper over `core.api.http`. See [session storage](#db-backed-auth-state-and-route-surface). |
| UI theme variant | Browser localStorage | Presentation-only | `core/ui/js/theme.js`, `core/ui/js/cards/settings.js`, `core/ui/css/app.css` | Stored as `localStorage["bus.ui.themeVariant"]`; legacy `dark`, `system`, `current`, `default`, and `light` values are normalized client-side. Must not become backend config, auth, business, inventory, finance, or release-update authority. |
| User accounts and identity state | DB-backed | Claimed-mode authority | `core/appdb/models_auth.py`, `core/auth/*`, `core/api/routes/auth.py`, `core/api/routes/users.py` | [Entity summary](#entity-summary) covers users, roles, recovery, sessions and audit. |
| Capability manifest | File-backed generated state | Canonical | `%LOCALAPPDATA%\BUSCore\state\system_manifest.json` | Signed with local HMAC key. |
| Product-telemetry delivery | Three local JSON files | Canonical local client evidence | `core/telemetry/client.py` under `%LOCALAPPDATA%\BUSCore\state` | State counters/milestones are cumulative; queue and dead-letter files are current bounded records. Writes are atomic per file, not transactional across files. |
| Verified update cache | AppData directories + JSON state | Canonical manual staging/next-start evidence | `core/runtime/update_cache.py` under `%LOCALAPPDATA%\BUSCore\updates` | Raw JSON must be validated before interpretation; runtime fallback can mask malformed state as defaults. |

## Persistence model

### Database engine and location

| Concern | Status | Authority | Evidence |
| --- | --- | --- | --- |
| DB engine | Canonical | SQLite via SQLAlchemy | `core/appdb/engine.py`, `core/config/paths.py` |
| Windows production DB | Canonical | `%LOCALAPPDATA%\BUSCore\app\app.db` | `core/appdata/paths.py` |
| Windows demo DB | Canonical | `%LOCALAPPDATA%\BUSCore\app\app_demo.db` | `core/appdata/paths.py` |
| Explicit DB override | Canonical | `BUS_DB` env var | `core/appdata/paths.py` |
| Container DB | Canonical | `/data/app.db` through `BUS_DB=/data/app.db` | `Dockerfile`, `docker-compose.yml` |
| Legacy repo DB migration | Secondary | One-time copy from repo `data/app.db` in prod mode if AppData DB does not exist | `core/appdb/engine.py` |

### Entity summary

| Entity / table | Status | Key fields / invariants |
| --- | --- | --- |
| `vendors` | Canonical | Shared vendor/contact/org table with `role`, `is_vendor`, `is_org`, `organization_id`, `meta`. |
| `items` | Canonical | `dimension` constrained to `length\|area\|volume\|weight\|count`; `qty_stored` base-int; `is_archived` supports soft-retention. |
| `item_batches` | Canonical | FIFO layers with `qty_initial`, `qty_remaining`, `unit_cost_cents`, `source_kind`, `source_id`. |
| `item_movements` | Canonical | Base-int movement history; manufacturing oversell is forbidden by constraint/trigger. |
| `cash_events` | Canonical | Finance ledger with `kind`, `amount_cents`, item linkage, and source correlation. |
| `jobs` | Canonical | Work-commitment headers with optional `contact_id` (`vendors.id`), `status` (`draft\|active\|blocked\|ready\|done\|cancelled`), `priority`, `due_date`, `notes`, and `closed_at`. Non-authoritative over stock, manufacturing, and cash. |
| `job_lines` | Canonical | Work-commitment lines (`product\|service\|fee\|note`, status `pending\|produced\|delivered\|cancelled`) storing base-int `qty_base`, `display_uom`, `unit_price_cents`, and optional `item_id`/`recipe_id` links. |
| `job_events` | Canonical | Job timeline notes and `job.*` lifecycle records with optional reference-only `source_kind`, `source_id`, and JSON `meta`. |
| `invoices` | Canonical | Local invoice header/status truth with contact/job linkage (`ux_invoices_active_job` allows at most one non-void invoice per job), invoice number, issued/due/paid/void timestamps, tax rate, notes, and invoice-linked payment source correlation. |
| `invoice_lines` | Canonical | Billing line records with description, quantity, unit price, taxable flag, optional `item_id`/`job_line_id` linkage, and line ordering. Lines do not mutate inventory. |
| `document_sequences` | Canonical | Monotonic document number counters (seeded with `invoice` starting at `1001`). |
| `recipes` / `recipe_items` | Canonical | Output and component quantities are stored as base-int values. |
| `manufacturing_runs` | Canonical | Execution history with `status`, `output_qty`, `meta`. |
| `auth_users` / user table | Implemented claimed-mode management authority | DB-backed user authority; zero users means unclaimed mode, one or more users means claimed mode. No users are created automatically. User management never returns password hashes, and password inputs must pass the central minimum-length policy before hashing. |
| `auth_roles` / user-role tables | Implemented permission authority | Role and permission authority for route-local checks. At least one enabled owner must always remain once claimed; role changes cannot strip the last enabled owner. |
| `auth_sessions` | Implemented claimed-mode gate and management authority | DB-backed session rows for `bus_auth_session`; `/session/token` remains unclaimed compatibility and returns `login_required` in claimed mode. Session rows are invalid when revoked, expired, older than max age, or idle timed out. Session management can list/revoke rows without returning raw token/hash material. |
| `auth_recovery_codes` | Implemented for owner setup, recovery, and regeneration | Owner setup/regeneration store recovery-code hashes only and return plaintext recovery codes once. Successful recovery burns a code with `used_at`; regeneration marks unused old codes used before creating new hashes. |
| `auth_recovery_attempts` | Implemented recovery rate-limit state | DB-backed failed-attempt counters keyed by normalized username/client key; used for generic recovery lockout windows and cleared on successful recovery. |
| `auth_audit_events` | Implemented for auth and user-management routes | Auth/user-management audit trail for owner setup, login success/failure, logout, user create/update/disable/enable/password reset/role change, and session revoke. Audit listing redacts secret-like detail keys. |

### Schema and migration authority

| Concern | Status | Authority | Notes |
| --- | --- | --- | --- |
| Declared schema | Canonical | `core/appdb/models.py`, `core/appdb/models_recipes.py`, `core/appdb/models_jobs.py`, `core/appdb/models_invoices.py`, `core/appdb/models_auth.py` | Primary table/column contract. |
| Startup schema materialization | Canonical | `Base.metadata.create_all()` in `core/api/http.py::startup_migrations()` | Main runtime migration path. |
| Additive startup patches | Canonical | `_ensure_schema_upgrades()` in `core/api/http.py` | Adds columns (including `items.is_archived` for pre-0.12.0 databases) and indexes, and attempts to make vendor names non-unique. |
| Hand-run development helper | Held for review | `core/appdb/ensure.py` | Startup does not call it. Not part of the upgrade path. |
| Alembic / formal migration runner | Not determined from repository evidence | No `migrations/env.py` or versions tree detected | Formal migration toolchain not present in repo. |

## Storage locations by class

### Canonical AppData-backed durable state

This AppData tree is the intended durable local ownership boundary for Core-managed state on Windows. When state belongs to Core and must persist for operators, AppData-backed storage is the canonical target unless an explicit exception is documented and justified in code.

| Path | Status | Purpose |
| --- | --- | --- |
| `%LOCALAPPDATA%\BUSCore\config.json` | Canonical | Main app-runtime config for UI, launcher, updates, telemetry consent, write gate, policy fields, and top-level first-update-attempt state. |
| `%LOCALAPPDATA%\BUSCore\app\config.json` | Legacy | Non-authoritative compatibility input for recognized pre-reconciliation keys only. |
| `%LOCALAPPDATA%\BUSCore\state\telemetry_state.json` | Canonical local telemetry state | Acknowledged milestone/version deduplication keys, cumulative acknowledgement/rejection/dead-letter counters, and last delivery status/error timestamps. Retained across opt-out and has no time-based expiry; contains no business content or transmitted installation identifier. |
| `%LOCALAPPDATA%\BUSCore\state\telemetry_queue.json` | Canonical pending-delivery state | At most 100 strict-schema records with attempt/eligibility state. Includes future-backoff records; retry is trigger-driven rather than continuously scheduled, and records have no time-based expiry. |
| `%LOCALAPPDATA%\BUSCore\state\telemetry_dead_letter.json` | Canonical bounded failure state | Newest 100 rejected, queue-overflowed, or retry-exhausted records, with count-based but no time-based retention. Best-effort opt-out cleanup overwrites this file and the pending queue with empty arrays but retains cumulative state; file length need not equal `dead_letter_count`. |
| `%LOCALAPPDATA%\BUSCore\updates\state.json` | Canonical update-cache state | Version/hash-keyed current verified-ready write authority plus legacy `verified_ready` compatibility/latest state, which remains an active valid older-state handoff fallback. Validate raw JSON before relying on an empty/default runtime view. |
| `%LOCALAPPDATA%\BUSCore\app\bus_mode.json` | Canonical | Primary persisted bus mode selector. |
| `%LOCALAPPDATA%\BUSCore\app\bus_mode.flag` | Legacy | Alternate bus mode source. |
| `%LOCALAPPDATA%\BUSCore\app\app.db` | Canonical | Production DB. |
| `%LOCALAPPDATA%\BUSCore\app\app_demo.db` | Canonical | Demo DB. |
| `%LOCALAPPDATA%\BUSCore\settings_reader.json` | Canonical | Reader/local-root settings. |
| `%LOCALAPPDATA%\BUSCore\exports\*.db.gcm` | Canonical | Encrypted exports and staged uploads. |
| `%LOCALAPPDATA%\BUSCore\secrets\master.key` | Canonical | Secret-store file fallback key. |
| `%LOCALAPPDATA%\BUSCore\secrets\secrets.json.enc` | Canonical | Encrypted secret-store fallback payload. |
| `%LOCALAPPDATA%\BUSCore\state\system_manifest.json` | Canonical | Signed capability manifest. |
| `%LOCALAPPDATA%\BUSCore\state\capabilities_hmac.key` | Canonical | Capability-manifest signing key. |
| Browser `localStorage["bus.ui.themeVariant"]` | Presentation-only | Selected UI theme variant; not backend state or business authority. |

Telemetry JSON parse failures are treated by current runtime code as empty/default rather than quarantined. Starting BUS Core, emitting an event, or staging an update after a parse failure can overwrite diagnostic evidence. Direct diagnosis must validate raw JSON first and stop on malformed input.

Telemetry state, queue, and dead-letter writes are atomic only per individual file. A crash or swallowed best-effort error can leave them temporarily inconsistent. Interpret current file lengths separately from cumulative counters and never infer acknowledgement from an empty queue alone.

### Repo-local mutable state

These files exist today, but they are not ideal durable authorities. They are best understood as repo-local drift that increases the risk of portability, update, and operator-trust problems.

| Path | Status | Purpose |
| --- | --- | --- |
| `data/index_state.json` | Retired | Written by the removed background indexer. An existing file is left in place and is not read or written. |
| `data/settings_plugins.json` | Legacy | Plugin enabled flags from earlier versions, unused. |
| `data/plugins_state.json` | Legacy | Older plugin enabled flags, read only. |

### Generated artifacts and journals

| Path / artifact | Status | Purpose |
| --- | --- | --- |
| `%LOCALAPPDATA%\BUSCore\app\data\journals\inventory.jsonl` | Canonical | Inventory journal. |
| `%LOCALAPPDATA%\BUSCore\app\data\journals\manufacturing.jsonl` | Canonical | Manufacturing journal and recent-runs source. |
| `%LOCALAPPDATA%\BUSCore\app\data\journals\recipes.jsonl` | Canonical | Recipe mutation journal. |
| `%LOCALAPPDATA%\BUSCore\app\data\journals\plugin_audit.jsonl` | Canonical | Restore/import audit log. |
| `%LOCALAPPDATA%\BUSCore\app\logs\core_<RUN_ID>.log` | Canonical | Runtime request/application log. |
| `dist/`, `build/`, `reports/snapshots/` | Secondary | Build outputs and snapshot artifacts. |
| `artifacts/screenshots/` | Secondary | Ignored local website-presentation captures and validation evidence. The capture-only database and isolated runtime subtree are disposable and removed after each run. |

### Ephemeral runtime state

| State | Status | Authority |
| --- | --- | --- |
| `RUN_ID`, `LOG_FILE` | Canonical | In-process memory in `core/api/http.py` |
| `window.BUS_ROUTE`, `runtimeSystemState` | Secondary | SPA in-memory route/runtime state |
| `startupCheckDone` | Secondary | UI in-memory update-notice guard |
| `app.state.startup_update_check_result` and lock | Canonical per-launch update guard | Backend-enforced one-shot startup check state; resets on application launch and does not affect manual checks. |

## Configuration authorities

| Config authority | Status | Stored keys | Owner |
| --- | --- | --- | --- |
| `%LOCALAPPDATA%\BUSCore\config.json` | Canonical | `launcher.*`, `ui.theme`, `backup.default_directory`, `dev.writes_enabled`, `updates.*`, `telemetry.enabled`, `telemetry.disclosure_acknowledged`, `policy.role`, `policy.plan_only`, top-level `update_check_first_reported` | `core/config/manager.py` |
| `%LOCALAPPDATA%\BUSCore\app\config.json` | Legacy compatibility input | Read-only fallback for `writes_enabled`, `role`, `plan_only` only when canonical values are absent | `core/config/manager.py` compatibility read path |
| `%LOCALAPPDATA%\BUSCore\settings_reader.json` | Canonical | `enabled`, `local_roots`, `drive_includes.*` | `core/settings/reader_state.py` |
| `config/policy.json` | Canonical | `version`, `mode`, `rules[]` | `core/runtime/policy.py` |

## First-run and onboarding authority

| Concern | Status | Authority | Notes |
| --- | --- | --- | --- |
| Demo vs prod mode | Canonical | `resolve_bus_mode()` and `bus_mode.json` | Defaults to demo unless overridden. |
| Demo DB seeding | Canonical | `core/api/http.py::_ensure_demo_seed_database()` | Seeds via `scripts/dev_seed.py`. |
| First-run detection | Canonical | `core/api/routes/system_state.py` | Derived from DB counts across six tables (`items`, `vendors`, `recipes`, `movements`, `cash_events`, `manufacturing_runs`; `jobs` and `invoices` are currently excluded from `COUNT_KEYS`). |
| Onboarding completion flag | Secondary | `localStorage["bus.onboarding.completed"]` | UI-only suppression flag. |
| EULA acceptance flag | Secondary | `localStorage["buscore.eulaAccepted"]` | UI-only acceptance state. |
| Start fresh action | Canonical | `POST /app/system/start-fresh` | Snapshots any existing prod DB to `backups/pre-start-fresh-*.db` beside it, then switches bus mode to prod and recreates prod DB. |

## DB-backed auth state and route surface

For writes from `core/api/routes/jobs.py` and `core/api/routes/invoices.py`, see the transaction owners in [SOT](SOT.md#6-service-layer--mutation-authority). The [entity summary](#entity-summary) lists the tables and their invariants. The [account model](04_SECURITY_TRUST_AND_OPERATIONS.md#claimedunclaimed-account-model) describes enforcement. The [route map](02_API_AND_UI_CONTRACT_MAP.md) connects those checks to the Security screen.

- `core/auth/store.py` reads identity state. No hidden or default administrator may exist. `core/auth/permissions.py` defines permissions.
- `core/auth/sessions.py` handles tokens and hashes. Only unclaimed mode accepts `bus_session`. Claimed sessions end on revocation, `expires_at`, 30 days of age or 12 hours idle. Valid use updates `last_seen_at` only after the touch interval.
- Unused recovery codes remain valid until use or regeneration. `core/auth/audit.py` also records recovery and regeneration without secret detail.
- Browser storage may hold display preferences or setup hints. The database owns identity, permissions, sessions, recovery and audit records.

## Objective state risks

- Canonical: durable app-runtime config authority is `%LOCALAPPDATA%\BUSCore\config.json`; `%LOCALAPPDATA%\BUSCore\app\config.json` remains legacy compatibility input only.
- Narrowed drift: validator authority is canonical in `core.api.http`, but session/auth state still spans cookie, `AppState.tokens`, global `SESSION_TOKEN`, and a token file.
- Canonical boundary: invoice rows are local billing truth, invoice lines are not inventory movements, and invoice payment truth is represented by one invoice-linked sale cash event.
- Drifted: the intended rule is that vendors and contacts may share a name, with IDs giving identity. The ORM declares `vendors.name` unique, and on a database created with that table constraint startup cannot remove it (the drop of its automatic index fails and only a non-unique index is added), so a duplicate name is rejected with an unhandled error. Remediation is pending and separate.
- Secondary: onboarding suppression and EULA acceptance are localStorage flags layered on top of backend first-run truth.
- Presentation-only: selected UI theme variant is browser localStorage state and is intentionally separate from `%LOCALAPPDATA%\BUSCore\config.json`.
- Canonical: runtime schema authority is the code-driven startup logic. The unrun SQL and Python migration scripts have been removed.

## Freeze Notes

- Refresh on: schema changes, path helper changes, config-key additions/removals, onboarding/first-run logic changes, or state-file relocations.
- Fastest invalidators: changing canonical config load rules, moving repo-local state into AppData, changing bus-mode resolution, or replacing startup migration logic.
