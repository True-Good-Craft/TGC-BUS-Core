# 01_SYSTEM_MAP

Start here to locate the runtime component that owns a workflow. [SOT](SOT.md) governs behavior. [AGENTS](AGENTS.md) defines the authority order and approval gates. [Change history](CHANGELOG.md) records revisions.

| Question | Reference |
| --- | --- |
| Which handler and UI screen use this route? | [Route map](02_API_AND_UI_CONTRACT_MAP.md) and [HTTP contracts](API_CONTRACT.md) |
| Where does the data live? | [Data and configuration](03_DATA_CONFIG_AND_STATE_MODEL.md) |
| Which guard enforces access? | [Security and trust](04_SECURITY_TRUST_AND_OPERATIONS.md) |
| How does a build reach the launcher? | [Release and update flow](05_RELEASE_UPDATE_AND_DEPLOYMENT_FLOW.md) |
| Which diagnostic actions change evidence? | [Operations](OPERATIONS.md) |

## Project identity

- BUS Core is the sovereign local-first business utility runtime with a FastAPI backend and a static SPA frontend.
- Repository evidence shows active domains for inventory, ledger/stock, recipes, manufacturing, contacts/vendors, jobs, invoices, finance, backups/imports, local file readers, and default-on / opt-out update checks.
- Native runtime is Windows-first (`launcher.py`, `BUS-Core.spec`); container runtime also exists (`Dockerfile`, `docker-compose.yml`) and defaults to host-loopback publishing.

## System Authority Map

| Concern | Status | Authority location | Notes |
| --- | --- | --- | --- |
| Runtime HTTP surface | Canonical | `core/api/http.py::create_app()` and mounted routers | Referenced by `Dockerfile`, `docker-compose.yml`, `launcher.py`, and dev/smoke helper `scripts/launch.ps1`. |
| Native app entry | Canonical | `launcher.py` | Only supported native entry; starts BUS Core locally, opens `/ui/shell.html`, and manages tray lifecycle. |
| DB/app ownership | Canonical | `launcher.py` preflight plus app-level lock | Prevents two live BUS Core owners of the same DB/app root; verified next-start version handoff is evaluated only after this lock. |
| Container entry | Canonical | `Dockerfile` command `uvicorn core.api.http:create_app --factory`; `docker-compose.yml` publishes `127.0.0.1:8765:8765` by default | Only supported container entry; same HTTP surface as native runtime. Container-internal `0.0.0.0` bind is acceptable, but default host exposure is loopback-only. |
| Dev/smoke HTTP launcher | Secondary | `scripts/launch.ps1` | Scripted helper for smoke/dev automation against `core.api.http:create_app`; not a supported native runtime entry. |
| UI routing / boot | Canonical | `core/ui/app.js`, `core/ui/shell.html` | Hash routes, onboarding redirects, version badge, startup update check. |
| API contract | Canonical | Mounted routes in `core/api/http.py` and `core/api/routes/*` | Indexed in `02_API_AND_UI_CONTRACT_MAP.md`; detailed endpoint contracts in `API_CONTRACT.md`. |
| Persistence schema | Canonical | `core/appdb/models.py`, `core/appdb/models_recipes.py`, `core/appdb/models_jobs.py`, `core/appdb/models_invoices.py`, `core/api/http.py::startup_migrations()` | SQLAlchemy models and additive startup migrations own schema evolution. |
| Job commitment truth | Canonical | `core/appdb/models_jobs.py`, `core/services/jobs.py`, `core/api/routes/jobs.py` | Local demand, line, status, and timeline notes only; never mutates stock, FIFO, manufacturing, or cash, and delegates draft billing to Invoices (`SOT.md` §9, `API_CONTRACT.md`). |
| Invoice truth | Canonical | `core/appdb/models_invoices.py`, `core/services/invoices.py`, `core/api/routes/invoices.py` | Local invoice headers/lines/statuses are Core-owned. Invoice lines are billing records only, and paid invoices create one invoice-linked sale `CashEvent`; email, payment links, portals, sync, recurring billing, reminders, and automation remain outside Core. |
| UI theme variants | Presentation-only | `core/ui/js/theme.js`, `core/ui/js/cards/settings.js`, `core/ui/css/app.css` | The existing Settings theme dropdown is the only selector. Variant choice lives in browser `localStorage` as `bus.ui.themeVariant` and must not become backend config or business authority. |
| Durable settings config | Canonical | `%LOCALAPPDATA%\BUSCore\config.json` via `core/config/manager.py` | Root config is the single app-runtime settings authority; `%LOCALAPPDATA%\BUSCore\app\config.json` is legacy compatibility input only. |
| Session/auth authority | Mode-dependent | `core/api/http.py::session_guard`, `core.api.http.require_token_ctx`, `core/api/routes/auth.py` | The user count selects local bootstrap or DB-backed sessions. See [session handling](04_SECURITY_TRUST_AND_OPERATIONS.md#auth-token-and-session-handling). |
| Update check behavior | Canonical | `core/api/routes/update.py`, `core/services/update.py`, `core/config/manager.py` | Exact GET is public non-staging discovery. It preserves unsigned-manifest compatibility but performs an outbound request and changes local/remote evidence when executed. UI contract lives in `core/ui/js/update-check.js`. |
| Product telemetry | Canonical transport/state boundary | `core/telemetry/client.py`, `core/api/routes/telemetry.py` | Consent-gated schema-1.0 events use a bounded local queue and exact Lighthouse acknowledgement, independently of update-route analytics. Four repeatable restore/import events are authorized in SOT §10. For delivery details, see `OPERATIONS.md`. |
| Manifest authenticity, staging, and handoff | Manual staging | [Release and verification components](05_RELEASE_UPDATE_AND_DEPLOYMENT_FLOW.md#version-and-update-authority-matrix) | Publication signs the manifest. Staging verifies the artifact. The launcher evaluates ready versions after acquiring the DB lock. |
| Release version | Canonical | `core/version.py` | `VERSION` is the strict SemVer release authority; `INTERNAL_VERSION` is the working revision. |

## Top-level Repository Skeleton

| Path | Main ownership |
| --- | --- |
| `core/` | Product code: backend, frontend, DB schema, services, runtime, plugins. |
| `tgc/` | App state, tokens, settings, logging, compatibility shims. |
| `config/` | Repository-shipped policy config. |
| `data/` | Repo-local state directory. A `settings_plugins.json` from an earlier version may remain there, unused. |
| `plugins/`, `plugins_user/` | A package marker and a placeholder only. No plugin implementations ship and startup discovers none. The sandbox runner still resolves transform plugins under `plugins/`. |
| `scripts/` | Build, smoke, launch, release, seed helpers. |
| `docs/` | Secondary docs; not primary authority over code. |
| `.github/` | CI/publish workflows and build/release agent instructions. |
| `license/` | Runtime-served EULA/license assets. |

## Runtime Components

| Component | Status | Owner / entry | Talks to |
| --- | --- | --- | --- |
| FastAPI app | Canonical | `core/api/http.py` | SQLite, journals, secrets, broker, UI static assets, update manifest host. |
| Native launcher | Canonical | `launcher.py` | FastAPI app, browser, local port and native Windows tray via `core/runtime/windows_tray.py`. |
| SPA shell | Canonical | `core/ui/shell.html`, `core/ui/app.js` | `/session/token`, `/app/*`, `/openapi.json`, `/license/EULA.md`. |
| SQLite persistence | Canonical | `core/appdb/engine.py`, `core/appdb/models*.py` | AppData DB files or `BUS_DB` override. |
| Journals / logs | Canonical | `core/journal/*`, `core/api/http.py`, `tgc/logging_setup.py` | `%LOCALAPPDATA%\BUSCore\app\data\journals`, runtime log files. |
| Broker / providers | Canonical | `core/domain/bootstrap.py`, `core/domain/broker.py` | Provider registry. No provider is registered, so the `local.files.read` capability reports blocked. Local file routes use the reader and organizer modules. |
| Update check path | Canonical | `core/services/update.py` | Hosted manifest URL from config; supports backward-compatible signed manifest shapes. |
| Product telemetry path | Canonical transport | `core/telemetry/client.py` | Fixed Lighthouse HTTPS endpoint, code-level allowlist, local queue/state/dead letter, and exact acknowledgement. The implemented allowlist includes four repeatable restore/import outcomes authorized by SOT §10. |
| Removed legacy entry surfaces | Resolved | `app.py`, `tgc/http.py`, `core/main.py`, `tgc_controller.spec` | Deleted to prevent parallel runtime/package authority. |
| Removed console presentation | Resolved | `core/menu_spec.py`, `core/menu_render.py`, `core/plugins_hub.py`, `core/runtime_state.py`, `core/brand.py`, `core/system_check.py`, `core/config_validate.py` | No entry point ran them. The tray's **Show Console** action belongs to the launcher and is unaffected. |

## Startup and Request Skeleton

### Startup path

1. Native path: `launcher.py` prepares runtime dirs, acquires DB/app ownership, evaluates eligible verified-ready versions according to launch policy, then either hands off or calls `build_app()`, starts Uvicorn on `127.0.0.1:<port>`, and opens `/ui/shell.html`.
2. App build: `build_app()` creates `CoreAlpha`, sets `RUN_ID`, writes `session_token.txt`, sets `LOG_FILE`, and logs the trust banner.
3. App init: `create_app()` attaches `AppState`, mounts domain routers, and exposes static assets.
4. Lifespan: `startup_migrations()`, `_buscore_writeflag_startup()`, `ensure_core_initialized()`.
5. DB startup: demo DB may be seeded via `scripts/dev_seed.py`; declared tables and additive schema patches are ensured.

### Request path

1. `session_guard` allows public/bootstrap paths and the exact public `GET /app/update/check` exception without a cookie-backed session. For protected routes, zero auth users preserves legacy `bus_session`; one or more auth users requires a valid DB-backed `bus_auth_session` and attaches auth user/session context to `request.state`.
2. Correlation and maintenance middleware run before handlers.
3. Route handlers resolve DB sessions, services, and broker/providers as needed.
4. Domain mutations may write DB rows, journal entries, audit records, and runtime logs.
5. Exception handlers normalize error envelopes; request logging appends `[request]` lines.

### UI boot path

1. `DOMContentLoaded` binds update controls and invokes the one public startup update-check owner; the backend enforces saved startup policy and per-launch deduplication without an `/app/config` pre-read.
2. UI refreshes `/auth/state`; claimed mode without a current session shows login before normal protected app mounting.
3. Normal app mounting obtains mode-appropriate session state and reads `/openapi.json` for version display.
4. Initial route redirect checks `/app/system/state` once protected app access is available.
5. Demo mode plus missing local onboarding flag redirects to `#/welcome`; first-run disclosure governs product telemetry independently of the update-route GET.

## Component Interaction Edges

| Component | Direct dependencies | Owning files |
| --- | --- | --- |
| UI shell | Session bootstrap, system state, config, update check, domain APIs | `core/ui/app.js`, `core/ui/js/cards/*` |
| Inventory UI | Items, stock mutation, finance refund, vendor/contact lookup | `core/ui/js/cards/inventory.js`, `core/ui/js/api/canonical.js` |
| Manufacturing UI | Recipes, manufacture, ledger history | `core/ui/js/cards/manufacturing.js` |
| Jobs UI | Jobs CRUD/status/lines/events, contact lookup & quick-create, item/recipe lookup, active invoice lookup & draft handoff (Home also reads `/app/jobs*` for its read-only Jobs Pressure board) | `core/ui/js/cards/jobs.js`, `core/ui/js/cards/home.js` |
| Invoices UI | Invoice list/detail, draft lines, issue, paid, void, print, contact/job lookup | `core/ui/js/cards/invoices.js` |
| Settings/Admin UI | Config, update check, DB export/import | `core/ui/js/cards/settings.js`, `core/ui/js/cards/admin.js` |
| HTTP app | DB engine, journals, secrets, broker, capability registry | `core/api/http.py` |
| `CoreAlpha` | Policy engine, journal manager, broker, capability registry | `core/runtime/core_alpha.py` |
| Broker | Provider registry (none registered) | `core/domain/broker.py` |

## Trust Boundaries

| Boundary | Status | What crosses it |
| --- | --- | --- |
| Browser UI <-> local FastAPI | Canonical | Session cookie, same-origin SPA API calls, static assets. Default CORS is limited to explicit loopback origins only for local/dev browser-origin access. |
| FastAPI <-> local DB/files | Canonical | DB writes, exports/imports, journals, logs, secrets, config. |
| FastAPI <-> OS actions | Canonical | Tray/browser launch, Explorer open, process exit/restart, local path validation. |
| FastAPI <-> external network | Canonical | Configured update-manifest and declared artifact fetches, and fixed Lighthouse product telemetry. No route or startup step calls Google. All remain optional to normal local operation. |
| Docker host publish <-> local network | Canonical default | Compose publishes BUS Core to `127.0.0.1` only. LAN/public exposure is unsafe by default and requires explicit advanced operator action plus stronger access controls. |
| Runtime authority | Canonical | `launcher.py` (native), `core/api/http.py::create_app()` (HTTP surface), and Docker `uvicorn core.api.http:create_app --factory` are the only supported runtime paths. |

## Coupling Hotspots

| Hotspot | Status | Why it matters | Own in |
| --- | --- | --- | --- |
| Config authority (`config.json` vs `app\\config.json`) | Resolved | `%LOCALAPPDATA%\BUSCore\config.json` is canonical; `%LOCALAPPDATA%\BUSCore\app\config.json` is legacy compatibility input only. | `03_DATA_CONFIG_AND_STATE_MODEL.md` |
| Session/token split | Mode-dependent | `core.api.http` validates sessions. `tgc.security.require_token_ctx` is a compatibility wrapper. `AppState.tokens` serves unclaimed mode only. | [Session authorities](04_SECURITY_TRUST_AND_OPERATIONS.md#authorities) |
| Update trust | Partial | Discovery accepts unsigned manifests. Staging requires a trusted signature. | [Update flow](05_RELEASE_UPDATE_AND_DEPLOYMENT_FLOW.md#observed-update-check-flow) |
| Invoice boundaries | Canonical | Billing lines cannot move stock. Payment records one invoice-linked sale. | [Domain rules](SOT.md#1-identity--purpose) |
| Repo-local mutable state | Drifted | Some live state is stored in repo `data/` instead of AppData. | `03_DATA_CONFIG_AND_STATE_MODEL.md` |
| Placeholder UI | Drifted | `#/runs` and `#/import` are placeholders. Settings owns restore. Transaction stubs have no mounted widget. | [Screen inventory](02_API_AND_UI_CONTRACT_MAP.md#frontend-route-screen-and-consumer-map) |
| Runtime authority | Canonical | Legacy alternate entry surfaces were removed; `scripts/launch.ps1` remains dev/smoke-only around the canonical factory. | This file |

## Freeze Notes

Path resolution spans `core/appdata/paths.py` and `core/config/paths.py`. Refresh after changes to entrypoints, the SPA shell, router mounts, runtime services, external dependencies, startup order, trust boundaries or storage ownership.
