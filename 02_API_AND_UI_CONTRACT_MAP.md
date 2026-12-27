# 02_API_AND_UI_CONTRACT_MAP

- Document purpose: Route-discovery, handler-location, UI-consumer, and screen-to-API relationship index for BUS Core.
- Primary authority basis: Mounted routers in `core/api/http.py`, `core/api/routes/*`, `core/reader/api.py`, `core/organizer/api.py`, and SPA modules in `core/ui/app.js` and `core/ui/js/**/*`.
- Contract authority split: Detailed request/response schemas, query parameters, validation rules, error codes, and deprecation headers live in [API_CONTRACT.md](API_CONTRACT.md). Domain invariants live in [SOT.md](SOT.md); auth/session enforcement details live in `04_SECURITY_TRUST_AND_OPERATIONS.md`.
- Refresh triggers: Route additions/removals, router remounting, SPA route changes, or UI-to-API consumer changes.
- Key dependent files / modules: `core/api/http.py`, `core/api/routes/*`, `core/reader/api.py`, `core/organizer/api.py`, `core/ui/shell.html`, `core/ui/app.js`, `core/ui/js/**/*`.

## Key Discovery & Drift Pointers

Static inventory for A05: 164 application registrations, 162 distinct method/path pairs after counting `GET /` and `GET /app/logs` once each. Includes both contact facades and conditional development routes. Counts exclude two static mounts, four framework documentation paths and implicit middleware responses. Grouped rows summarize related operations. Use the [contract](API_CONTRACT.md) for exact method/path combinations.

- **Canonical business & account surfaces:** `/auth/*` and `/app/*` routes listed as `Canonical` below are the supported application surfaces; full endpoint contracts and known implementation discrepancies live in `API_CONTRACT.md` (§2, §6) and `SOT.md` (§6–§10).
- **Name collisions & non-mounted paths:** `GET /app/logs` serves the inventory-movement UI feed (`core/api/routes/logs_api.py`), whereas `GET /logs` serves the runtime text log tail (`core/api/http.py`). Raw `/app/backup` and `/app.db` are not mounted (`#/settings` Administration uses `/app/db/export` and `/app/db/import/*`).
- **Unmounted helper modules:** `core/api/routes/dev_dbinfo.py` (`GET /dev/db-info`) and `core/dev/db_where.py` (`GET /db/where`) are not registered on the FastAPI app (`GET /dev/db/where` in `core/api/routes/dev.py` is the mounted route).
- **Placeholder & stub surfaces:** SPA routes `#/runs` and `#/import` render placeholders (`core/ui/app.js`), and `GET /app/transactions*` are backend stubs (`core/api/routes/transactions.py`) with no mounted SPA consumer.

## Public, Bootstrap, and `/auth/*` Route Index

| Method | Path | Tier | Guard Summary | Role | Handler |
| --- | --- | --- | --- | --- | --- |
| `GET` | `/` | Canonical | Public | Versioned shell redirect. | `core/api/http.py` |
| `GET` | `/ui/*`, `/ui/index.html` | Static | Public | SPA assets and legacy HTML refresh stub. | `core/api/http.py`, `core/ui/index.html` |
| `GET` | `/license/*` | Static | Session | Legal and operator documents. | `core/api/http.py` |
| `GET` | `/openapi.json`, `/docs`, `/docs/oauth2-redirect`, `/redoc` | Framework | Session for `/redoc`, otherwise public | API discovery. | FastAPI in `core/api/http.py` |
| `GET` | `/ui` | Secondary | `session_guard` (not in `PUBLIC_PATHS`; see `API_CONTRACT.md` §6) | `307` redirect to `/ui/shell.html?v=buscore-<VERSION>`. | `core/api/http.py` |
| `GET` | `/favicon.ico` | Canonical | Public | Bundled `Logo.ico` response. | `core/api/http.py` |
| `GET` | `/ui/plugins/{plugin_id}`, `/ui/plugins/{plugin_id}/{resource_path:path}` | Secondary | Public prefix | Plugin handlers follow static mount. See contract §6. | `core/api/http.py` |
| `GET` | `/health` | Canonical | Public (`PUBLIC_PATHS`) | Minimal reachability and `VERSION` probe. | `core/api/http.py` |
| `GET` | `/session/token` | Canonical | Public (`PUBLIC_PATHS`) | Unclaimed `bus_session` bootstrap (`401 login_required` once claimed). | `core/api/http.py` |
| `GET` | `/auth/state` | Canonical | Public (`PUBLIC_PATHS`) | Claimed/unclaimed auth bootstrap and role seeding. | `core/api/routes/auth.py` |
| `POST` | `/auth/setup-owner` | Canonical | Public (`PUBLIC_PATHS`; zero-user gate) | One-way initial owner claim and recovery-code generation. | `core/api/routes/auth.py` |
| `POST` | `/auth/login` | Canonical | Public (`PUBLIC_PATHS`) | Credential verification and `bus_auth_session` creation. | `core/api/routes/auth.py` |
| `POST` | `/auth/recover` | Canonical | Public (`PUBLIC_PATHS`; rate-limited) | One-time recovery-code password reset and session revocation. | `core/api/routes/auth.py` |
| `POST` | `/auth/recovery-codes/regenerate` | Canonical | Claimed session + `users.manage` | Invalidate unused recovery codes and issue new set. | `core/api/routes/auth.py` |
| `POST` | `/auth/logout` | Canonical | Public (`PUBLIC_PATHS`) | Revoke current `bus_auth_session` and clear cookie. | `core/api/routes/auth.py` |
| `GET` | `/auth/me` | Canonical | Public (`PUBLIC_PATHS`; `401` if claimed & unauthenticated) | Current auth mode and user/permissions lookup. | `core/api/routes/auth.py` |

## Canonical `/app/*` Route Index

### Config, telemetry, update, system, account management, and backup/restore

| Method | Path | Guard Summary | Role | Handler |
| --- | --- | --- | --- | --- |
| `GET` | `/app/config` | Token + `settings.read` | Read runtime config. | `core/api/routes/config.py` |
| `POST` | `/app/config` | Token + `settings.manage` + `require_writes` | Save runtime config. | `core/api/routes/config.py` |
| `POST` | `/app/telemetry/preference` | Token + `settings.manage` (no write gate) | Persist telemetry disclosure/opt-in/opt-out. | `core/api/routes/telemetry.py` |
| `GET` | `/app/telemetry/status` | Token + `settings.read` | Local telemetry queue/counter snapshot. | `core/api/routes/telemetry.py` |
| `GET` | `/app/update/check` | Public `GET` exception + Origin guard | Startup/manual update discovery (evidence-mutating). | `core/api/routes/update.py` |
| `POST` | `/app/update/stage` | Token + `updates.stage` + `require_writes` | Manual signed-manifest update verification and staging. | `core/api/routes/update.py` |
| `GET` | `/app/system/state` | Token + `system.read` | Bus mode, first-run, counts, and build/schema probe. | `core/api/routes/system_state.py` |
| `POST` | `/app/system/start-fresh` | Token + `system.admin` + `require_writes` (+ owner password if claimed) | Snapshot and reset `prod.db`. | `core/api/routes/system_state.py` |
| `GET`, `POST` | `/app/users` | Token + `users.read` (`GET`) / `users.manage` + `require_writes` (`POST`) | List or create claimed-mode users. | `core/api/routes/users.py` |
| `GET`, `PATCH` | `/app/users/{user_id}` | Token + `users.read` (`GET`) / `users.manage` + `require_writes` (`PATCH`) | Read or update claimed-mode user under owner invariant. | `core/api/routes/users.py` |
| `POST` | `/app/users/{user_id}/disable`, `/app/users/{user_id}/enable`, `/app/users/{user_id}/reset-password` | Token + `users.manage` + `require_writes` | Disable/enable user or reset password. | `core/api/routes/users.py` |
| `GET` | `/app/roles` | Token + `users.read` | List system roles and permissions. | `core/api/routes/users.py` |
| `PATCH` | `/app/users/{user_id}/roles` | Token + `users.manage` + `require_writes` | Replace user role assignments under owner invariant. | `core/api/routes/users.py` |
| `GET`, `POST` | `/app/sessions`, `/app/sessions/{session_id}/revoke` | Token + `sessions.manage` (+ `require_writes` on `POST`) | List or revoke claimed-mode sessions. | `core/api/routes/users.py` |
| `GET` | `/app/audit` | Token + `audit.read` | List redacted auth/user audit events. | `core/api/routes/users.py` |
| `POST`, `GET` | `/app/db/export`, `/app/db/exports` | Token + `backup.export` + `require_writes` | Create or list encrypted `.db.gcm` exports. | `core/api/http.py` |
| `POST` | `/app/db/import/upload`, `/app/db/import/preview`, `/app/db/import/commit` | Token + `backup.restore` + `require_writes` | Stage, preview, or commit encrypted DB restore. | `core/api/http.py` |

### Catalog, contacts, recipes, jobs, invoices, stock, manufacturing, finance, and logs

| Method | Path | Guard Summary | Role | Handler |
| --- | --- | --- | --- | --- |
| `GET` | `/app/items`, `/app/items/{item_id}` | Token + `inventory.read` | List items or read item detail + FIFO batches. | `core/api/routes/items.py` |
| `POST`, `PUT`, `DELETE` | `/app/items`, `/app/items/{item_id}` | Token + `inventory.write` + `require_writes` + owner commit | Create, update, or delete/archive item metadata. | `core/api/routes/items.py` |
| `GET` | `/app/vendors`, `/app/vendors/{id}`, `/app/contacts`, `/app/contacts/{id}` | Token + `contacts.read` | List or read vendor/contact/org facade records. | `core/api/routes/vendors.py` |
| `POST`, `PUT`, `DELETE` | `/app/vendors*`, `/app/contacts*` | Token + `contacts.write` + `require_write_access` + owner commit | Create (`201`), update, or delete (`204`) vendor/contact. | `core/api/routes/vendors.py` |
| `GET` | `/app/recipes`, `/app/recipes/{rid}` | Token + `recipes.read` | List recipes or read recipe detail. | `core/api/routes/recipes.py` |
| `POST`, `PUT`, `DELETE` | `/app/recipes`, `/app/recipes/{rid}`, `/app/recipes/{recipe_id}` | Token + `recipes.write` + `require_writes` + owner commit | Create, update, or delete recipe. | `core/api/routes/recipes.py` |
| `GET` | `/app/jobs`, `/app/jobs/{job_id}` | Token + `jobs.read` | List jobs or read job detail, lines, and events. | `core/api/routes/jobs.py` |
| `POST`, `PATCH` | `/app/jobs`, `/app/jobs/{job_id}` | Token + `jobs.write` + `require_writes` + owner commit | Create job or update job header (`status` rejected on `PATCH`). | `core/api/routes/jobs.py` |
| `POST`, `PATCH`, `DELETE` | `/app/jobs/{job_id}/lines`, `/app/jobs/{job_id}/lines/{line_id}` | Token + `jobs.write` + `require_writes` + owner commit | Create, update, or delete job line (`qty_base` storage). | `core/api/routes/jobs.py` |
| `POST` | `/app/jobs/{job_id}/events` | Token + `jobs.write` + `require_writes` + owner commit | Append reference-only job timeline event/note. | `core/api/routes/jobs.py` |
| `POST` | `/app/jobs/{job_id}/status` | Token + `jobs.write` + `require_writes` + owner commit | Transition job status and evaluate `first_job_completed`. | `core/api/routes/jobs.py` |
| `POST` | `/app/jobs/{job_id}/invoice` | Token + `jobs.write` + `require_writes` | Idempotently create or reopen active invoice for job. | `core/api/routes/jobs.py` |
| `GET` | `/app/invoices`, `/app/invoices/{invoice_id}`, `/app/invoices/{invoice_id}/print` | Token + `invoices.read` | List invoices, read detail, or render printable HTML. | `core/api/routes/invoices.py` |
| `POST`, `PATCH`, `DELETE` | `/app/invoices`, `/app/invoices/{invoice_id}`, `/app/invoices/{invoice_id}/lines`, `/app/invoices/{invoice_id}/lines/{line_id}` | Token + `invoices.write` + `require_writes` | Create/edit draft invoice headers and billing lines. | `core/api/routes/invoices.py` |
| `POST` | `/app/invoices/{invoice_id}/issue`, `/app/invoices/{invoice_id}/mark-paid`, `/app/invoices/{invoice_id}/void` | Token + `invoices.write` + `require_writes` | Issue invoice, record single payment `CashEvent`, or void. | `core/api/routes/invoices.py` |
| `POST` | `/app/purchase`, `/app/stock/in`, `/app/stock/out` | Token + `inventory.write` + `require_writes` | Canonical purchase, stock-in, and FIFO stock-out mutations. | `core/api/routes/ledger_api.py` |
| `GET` | `/app/ledger/history` | Token + `inventory.read` | Canonical movement history read surface. | `core/api/routes/ledger_api.py` |
| `POST` | `/app/manufacture` | Token + `manufacturing.run` + `require_writes` + owner commit | Canonical atomic manufacturing execution. | `core/api/routes/manufacturing.py` |
| `POST` | `/app/finance/expense`, `/app/finance/refund` | Token + `finance.write` + `require_writes` | Record expense or refund (+ optional restock). | `core/api/routes/finance_api.py` |
| `GET` | `/app/finance/profit`, `/app/finance/summary`, `/app/finance/transactions` | Token + `finance.read` | Date-window profit, KPI summary, and mixed transaction feed. | `core/api/routes/finance_api.py` |
| `GET` | `/app/finance/export.csv` | Token + `finance.read` | Bookkeeping download. [Export contract](API_CONTRACT.md#canonical-finance-csv-export-and-app-event-feed). | `core/api/routes/finance_api.py`, `core/services/finance_export.py` |
| `GET` | `/app/logs` | Token + `logs.read` | Cursor-paginated inventory movement feed for `#/logs`. | `core/api/routes/logs_api.py` |

## Operational Protected Non-`/app` and Dev Route Index

| Method | Path(s) | Tier | Guard Summary | Handler |
| --- | --- | --- | --- | --- |
| `GET`, `POST`, `DELETE` | `/settings/google` | Operational | Token + `settings.read` (`GET`) / `settings.manage` + `require_writes` (`POST\|DELETE`) | `core/api/http.py` |
| `GET`, `POST` | `/settings/reader` | Operational | Token + `settings.read` (`GET`) / `settings.manage` + `require_writes` (`POST`) | `core/api/http.py` |
| `POST`, `GET` | `/oauth/google/start`, `/oauth/google/revoke`, `/oauth/google/status`, `/oauth/google/callback` | Operational | Token + `settings.manage` (`start`/`revoke`), `settings.read` (`status`); `session_guard` + signed `state` (`callback`) | `core/api/http.py` |
| `POST`, `GET` | `/catalog/open`, `/catalog/next`, `/catalog/close`, `/index/state`, `/index/status`, `/drive/available_drives` | Operational | Token (+ `require_writes` on `POST` routes; no `require_permission`) | `core/api/http.py` |
| `GET`, `POST` | `/policy` | Operational | Token + `settings.read` (`GET`) / `settings.manage` + `require_writes` (`POST`) | `core/api/http.py` |
| `GET`, `POST` | `/plans`, `/plans/{plan_id}`, `/plans/{plan_id}/preview`, `/plans/{plan_id}/commit`, `/plans/{plan_id}/export` | Operational | Token + `system.admin` (+ `require_writes` on `POST`; `+ owner commit` on `commit`) | `core/api/http.py` |
| `GET`, `POST` | `/plugins`, `/plugins/{service_id}/read`, `/plugins/{pid}/enable`, `/probe` | Operational | Token + `settings.read` (`GET /plugins`) / `system.admin` + `require_writes` (`POST`) | `core/api/http.py` |
| `GET`, `POST` | `/capabilities`, `/transparency.report`, `/execTransform`, `/policy.simulate`, `/nodes.manifest.sync` | Operational | Token + `settings.read` (`GET`) / `system.admin` + `require_writes` (`POST`) | `core/api/http.py` |
| `GET` | `/logs` | Operational | Token + `logs.read` | `core/api/http.py` |
| `GET`, `POST` | `/local/available_drives`, `/local/validate_path`, `/open/local`, `/server/restart` | Operational | Token + `system.admin` (+ `require_writes` on `POST`) | `core/api/http.py` |
| `POST` | `/reader/local/resolve_ids`, `/reader/local/resolve_paths` | Operational | Token only (no `require_permission`) | `core/reader/api.py` |
| `POST` | `/organizer/duplicates/plan`, `/organizer/rename/plan` | Operational | Token only (no `require_permission` or `require_writes`; see `API_CONTRACT.md` §6) | `core/organizer/api.py` |
| `GET`, `POST` | `/health/detailed`, `/dev/paths`, `/dev/journal/info`, `/dev/ping_plugin`, `/dev/writes` (`GET\|POST`), `/dev/db/where`, `/app/ledger/debug/db` | Secondary (Dev) | Session + development mode. See contract §5 for guard order. | `core/api/http.py`, `core/api/routes/dev.py`, `core/api/routes/ledger_api.py` |

## Legacy, Compatibility, Stub, and Secondary `/app/*` Route Index

| Method | Path(s) | Status | Canonical Replacement / Notes | Handler |
| --- | --- | --- | --- | --- |
| `POST` | `/app/manufacturing/run` | Compatibility wrapper (`X-BUS-Deprecation`) | `POST /app/manufacture` | `core/api/routes/manufacturing.py` |
| `POST` | `/app/ledger/purchase` | Compatibility wrapper (`X-BUS-Deprecation`) | `POST /app/purchase` | `core/api/routes/ledger_api.py` |
| `POST` | `/app/ledger/stock/out` | Compatibility wrapper (`X-BUS-Deprecation`) | `POST /app/stock/out` | `core/api/routes/ledger_api.py` |
| `POST` | `/app/ledger/stock_in`, `/app/stock_in` | Compatibility wrapper (`X-BUS-Deprecation`) | `POST /app/stock/in` | `core/api/routes/ledger_api.py` |
| `GET` | `/app/movements`, `/app/ledger/movements` | Compatibility wrapper (`X-BUS-Deprecation`) | `GET /app/ledger/history` | `core/api/routes/ledger_api.py` |
| `GET` | `/app/valuation`, `/app/ledger/valuation` | Legacy dual-mount (no deprecation header) | Non-canonical valuation; see `API_CONTRACT.md` §6. | `core/api/routes/ledger_api.py` |
| `POST` | `/app/consume`, `/app/ledger/consume` | Legacy dual-mount (no deprecation header) | Non-canonical base-int stock-out; prefer `POST /app/stock/out`. | `core/api/routes/ledger_api.py` |
| `POST` | `/app/adjust`, `/app/ledger/adjust` | Legacy dual-mount (no deprecation header) | Non-canonical base-int adjustment; prefer canonical stock routes. | `core/api/routes/ledger_api.py` |
| `POST` | `/app/inventory/run` | Legacy non-canonical | Direct `items.qty_stored` delta path outside batch/ledger authority. | `core/api/http.py` |
| `GET` | `/app/manufacturing/runs`, `/app/manufacturing/history` | Legacy non-canonical | Journal-backed recent runs (`manufacturing.jsonl`). | `core/api/routes/manufacturing.py` |
| `GET` | `/app/ledger/health` | Secondary diagnostic | Checks `items.qty_stored` schema presence. | `core/api/routes/ledger_api.py` |
| `GET` | `/app/transactions/summary`, `/app/transactions` | Drifted stubs | Placeholder `{ stub: true }` responses; unmounted in SPA. | `core/api/routes/transactions.py` |

## Frontend Route, Screen, and Consumer Map

| Hash Route | Status | Screen / Behavior | Owning UI Modules | Direct Backend API Consumers |
| --- | --- | --- | --- | --- |
| *(Boot / chrome / auth)* | Canonical | Startup update check, auth gate/login/claim/recovery, first-run telemetry disclosure, version read | `core/ui/app.js`, `core/ui/js/auth.js`, `core/ui/js/auth-ui.js`, `core/ui/js/update-check.js`, `core/ui/js/telemetry.js`, `core/ui/js/token.js` | `/app/update/check?source=startup`, `/auth/state`, `/auth/setup-owner`, `/auth/login`, `/auth/recover`, `/auth/logout`, `/auth/me`, `/session/token`, `/openapi.json`, `/app/system/state`, `/app/config`, `/app/telemetry/preference` |
| `#/welcome` | Canonical | Onboarding wizard, EULA gate, and Start Fresh transition | `core/ui/app.js` | `/app/system/state`, `/app/system/start-fresh`, `/license/EULA.md` |
| `#/home` | Canonical (telemetry label drift) | Shop Bench, notices, and read-only Jobs Pressure board (`Telemetry: Off` is hardcoded) | `core/ui/js/cards/home.js` | `/openapi.json`, `/app/system/state`, `/app/db/exports`, `/app/jobs`, `/app/jobs/{id}`, `/license/LICENSE.md` |
| `#/inventory`, `#/inventory/{id}` | Canonical | Items, FIFO batches, stock in/out, purchases, refunds, vendor quick-create | `core/ui/js/cards/inventory.js`, `core/ui/js/api/canonical.js` | `/app/items`, `/app/items/{id}`, `/app/stock/in`, `/app/stock/out`, `/app/purchase`, `/app/finance/refund`, `/app/vendors?is_vendor=true`, `/app/contacts?is_vendor=true`, `/app/contacts` (`POST`) |
| `#/manufacturing` | Canonical | Recipe/output run execution and recent movement lookup | `core/ui/js/cards/manufacturing.js`, `core/ui/js/api/recipes.js`, `core/ui/js/api/canonical.js` | `/app/items`, `/app/recipes`, `/app/recipes/{id}`, `/app/manufacture`, `/app/ledger/history` |
| `#/recipes`, `#/recipes/{id}` | Canonical | Recipe list/detail and component editor | `core/ui/js/cards/recipes.js`, `core/ui/js/api/recipes.js` | `/app/items`, `/app/recipes`, `/app/recipes/{id}` |
| `#/contacts`, `#/contacts/{id}` | Canonical | Vendors, contacts, and organizations | `core/ui/js/cards/vendors.js` | `/app/vendors`, `/app/vendors/{id}`, `/app/contacts`, `/app/contacts/{id}` |
| `#/jobs` | Canonical | Work commitments, lines, status, timeline notes, contact quick-create, invoice handoff (`#/jobs/{id}` not registered) | `core/ui/js/cards/jobs.js` | `/app/jobs`, `/app/jobs/{id}`, `/app/jobs/{id}/lines`, `/app/jobs/{id}/lines/{line_id}`, `/app/jobs/{id}/events`, `/app/jobs/{id}/status`, `/app/jobs/{id}/invoice`, `/app/contacts`, `/app/items`, `/app/recipes`, `/app/invoices` |
| `#/invoices`, `#/invoices/{id}` | Canonical | Draft/issued/paid/void invoices and printable HTML | `core/ui/js/cards/invoices.js` | `/app/invoices`, `/app/invoices/{id}`, `/app/invoices/{id}/lines`, `/app/invoices/{id}/lines/{line_id}`, `/app/invoices/{id}/issue`, `/app/invoices/{id}/mark-paid`, `/app/invoices/{id}/void`, `/app/invoices/{id}/print`, `/app/contacts`, `/app/jobs` |
| `#/finance` | Canonical | Finance KPIs, mixed transactions, and CSV export (generic profile and selected dates) | `core/ui/js/cards/finance.js` | `/app/finance/summary`, `/app/finance/transactions`, `/app/finance/export.csv` *(no SPA consumer for `/app/finance/profit`)* |
| `#/logs` | Canonical | Cursor-paginated inventory movement feed | `core/ui/js/logs.js` | `/app/logs` |
| `#/settings` | Canonical | Runtime config, theme, telemetry, manual update check/stage, and encrypted DB export/import | `core/ui/js/cards/settings.js`, `core/ui/js/cards/admin.js`, `core/ui/js/update-check.js` | `/app/config`, `/app/system/state`, `/app/telemetry/preference`, `/app/update/check?source=manual`, `/app/update/stage`, `/app/db/export`, `/app/db/exports`, `/app/db/import/upload`, `/app/db/import/preview`, `/app/db/import/commit` *(no SPA consumer for `/app/telemetry/status`)* |
| `#/security` | Canonical | Account claim, recovery-code regeneration, users, roles, sessions, and audit | `core/ui/js/security.js`, `core/ui/js/auth.js` | `/auth/state`, `/auth/recovery-codes/regenerate`, `/app/users`, `/app/users/{id}`, `/app/users/{id}/disable`, `/app/users/{id}/enable`, `/app/users/{id}/reset-password`, `/app/roles`, `/app/users/{id}/roles`, `/app/sessions`, `/app/sessions/{id}/revoke`, `/app/audit` |
| `#/runs`, `#/import` | Drifted | Placeholder cards only (real import UI lives in `#/settings`) | `core/ui/app.js` | None |
| `#/`, empty hash, `#/admin`, `#/dashboard`, `#/items*`, `#/vendors*` | Canonical / Legacy aliases | Boot normalizes empty hash to `#/home`; legacy hashes redirect to `#/settings`, `#/home`, `#/inventory*`, `#/contacts*` | `core/ui/app.js` | Redirects before mounting target screen |

## UI handoffs

- The sidebar handles startup and manual checks. Home reuses the startup result. A manual Update action stages the artifact for later launcher handoff. See [update flow](05_RELEASE_UPDATE_AND_DEPLOYMENT_FLOW.md#observed-update-check-flow).
- `core/ui/js/telemetry.js` shows authorized operators the disclosure and reports failed saves. Settings sends a preference only on an explicit sharing choice.
- In the tables, Token means the mode-appropriate session described in [the contract](API_CONTRACT.md#1-route-tiers-and-auth-reality). Claimed mode requires a database-backed session.

## Freeze Notes

- Refresh on: mounted route changes, wrapper removals, SPA screen/consumer changes, or route-guard changes.
- UI contract audit: `scripts/ui_contract_audit.ps1` and `scripts/ui_contract_audit.sh` are wrappers for `scripts/ui_contract_audit.py` (Python 3.9 or newer required). It checks the text of `core/ui/js` for: legacy `/api/`, `/ledger/` and `/manufacturing/` strings and legacy tokens; legacy quantity payload keys (only `token.js` excluded); UI multipliers (whole files `token.js`, `lib/units.js`, `utils/measurement.js`, `cards/inventory.js` and `cards/recipes.js` excluded); the legacy finance field `unit_cost_decimal`; stock, purchase, ledger-history and manufacture endpoints outside `api/canonical.js` and `token.js`; and auth endpoints outside `auth.js` or missing from it. It does not scan `core/ui/app.js`. Report: `reports/ui_contract_audit.md` (generated on each run, not tracked). Exit codes: `0` pass, `1` findings, `2` could not run.
- OpenAPI hygiene: dual-mounted handlers (such as `GET /app/logs`) must declare unique `operation_id` values so `/openapi.json` stays collision-free.
