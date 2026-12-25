# 02_API_AND_UI_CONTRACT_MAP

- Document purpose: Operational contract index for backend route surface, frontend screens, and UI/backend dependency edges, used to preserve predictability and expose drift before it becomes silent contract breakage.
- Primary authority basis: Mounted routes in `core/api/http.py`, `core/api/routes/*`, `core/reader/api.py`, `core/organizer/api.py`, and SPA usage in `core/ui/app.js`, `core/ui/js/**/*`.
- Best use: Contract checking, route inventory, UI/backend coherence review, wrapper/drift detection.
- Refresh triggers: Route additions/removals, router remounting, screen changes, payload shape changes, legacy-wrapper cleanup.
- Highest-risk drift areas: Missing backup endpoints, transaction endpoints that remain backend stubs, `/app/logs` vs `/logs` naming collision, invoice payment/inventory authority drift, and any future route-level guard drift.
- Key dependent files / modules: `core/api/http.py`, `core/api/routes/items.py`, `core/api/routes/recipes.py`, `core/api/routes/manufacturing.py`, `core/api/routes/ledger_api.py`, `core/api/routes/finance_api.py`, `core/api/routes/invoices.py`, `core/ui/app.js`, `core/ui/js/theme.js`, `core/ui/js/cards/*`.

## Top Contract Drift Risks

This map exists to keep authority boundaries explicit. Canonical, supported, secondary, and legacy or drifted surfaces are separated so operators and maintainers can see where predictability is guaranteed and where compatibility or debt still exists.

- Aligned: backup UI points operators to the canonical encrypted Settings -> Administration export flow; raw `/app/backup` or `/app.db` routes are not mounted and are not canonical.
- Removed: legacy `core/ui/js/cards/home_donuts.js` is no longer mounted; `/app/transactions/summary` and `/app/transactions` remain backend stubs and must not be called from claimed-mode login.
- Canonical: `/session/token` authority is only `core/api/http.py`; it remains unclaimed-mode compatibility and returns `login_required` in claimed mode rather than minting a legacy app-access bypass.
- Canonical: `/auth/state`, `/auth/setup-owner`, `/auth/login`, `/auth/logout`, `/auth/me`, `/auth/recover`, and `/auth/recovery-codes/regenerate` expose DB-backed auth account lifecycle over `bus_auth_session`. The SPA calls `/auth/state` during boot before protected app mounting, preserves legacy local behavior while unclaimed, requires login UI before normal screens once claimed without a current session, exposes account recovery from the claimed-mode login card, exposes recovery-code regeneration from Security management, and refreshes in-memory auth state after permission/session-sensitive Security UI actions.
- Canonical: `/app/users`, `/app/roles`, `/app/sessions`, and `/app/audit` expose claimed-mode user, role, session, and audit management. The `#/security` UI consumes these routes when permitted; backend route-local permissions remain authoritative and no default users are created.
- Canonical: `/app/invoices` exposes local invoice truth. Invoice lines are billing records only, invoice payment truth is one local invoice-linked sale cash event, and email/payment/customer-portal/accounting automation remains outside Core.
- Drifted: `/app/logs` is the UI event-feed endpoint, while `/logs` is the text runtime log tail; similar names, different contracts.
- Guard posture: Covered protected route families now declare route-local token and permission dependencies. Sensitive mutations retain existing write gates and owner-commit gates where already present; see `04_SECURITY_TRUST_AND_OPERATIONS.md`.
- Password posture: owner setup, user creation, and password reset enforce the central modest minimum password policy from `core/auth/passwords.py` and return controlled `400` errors for blank or too-short passwords.

Phase 5 permission coverage also includes user, role, session, and auth-audit management routes. Phase 6 adds frontend claim/login/logout and Security management screens on top of those routes without changing backend auth authority. Reader, organizer, provider catalog/index/drive scan routes remain intentionally deferred because this phase does not introduce a separate provider/catalog permission vocabulary.

Silent contract drift is a stability risk. The purpose of this document is not to enlarge the declared surface, but to keep the live supported surface explicit and reviewable.

## Public and bootstrap routes

| Method | Path | Status | Purpose | Primary handler |
| --- | --- | --- | --- | --- |
| `GET` | `/` | Canonical | Redirect to `/ui/shell.html`. | `core/api/http.py` |
| `GET` | `/ui` | Canonical | Redirect to SPA shell. | `core/api/http.py` |
| `GET` | `/ui/index.html` | Canonical | Redirect stub to SPA shell. | `core/api/http.py` |
| `GET` | `/favicon.ico` | Canonical | Favicon response. | `core/api/http.py` |
| `GET` | `/health` | Canonical | Minimal health/version response. | `core/api/http.py` |
| `GET` | `/health/detailed` | Secondary | Dev-only detailed health payload. | `core/api/http.py` |
| `GET` | `/dev/paths` | Secondary | Path diagnostics. | `core/api/http.py` |
| `GET` | `/session/token` | Canonical | In unclaimed mode, mint/read current legacy session token and set cookie. In claimed mode, return `login_required` and do not grant app access. | `core/api/http.py` |
| `GET` | `/auth/state` | Canonical auth surface | Return DB-backed claimed/unclaimed auth state; reachable as bootstrap without legacy `bus_session`. | `core/api/routes/auth.py` |
| `POST` | `/auth/setup-owner` | Canonical auth surface | One-way first owner setup when zero auth users exist; creates owner, recovery-code hashes, auth session, and audit event. No default user is created automatically. | `core/api/routes/auth.py` |
| `POST` | `/auth/recover` | Canonical auth surface | Claimed-mode generic recovery; validates password policy, rate-limits failed attempts, burns one recovery code, resets password, revokes sessions, requires login afterward, and audits without returning recovery code material. | `core/api/routes/auth.py` |
| `POST` | `/auth/login` | Canonical auth surface | Validate DB-backed user credentials and create `bus_auth_session`; reachable as bootstrap without legacy `bus_session`. | `core/api/routes/auth.py` |
| `POST` | `/auth/logout` | Canonical auth surface | Revoke the DB-backed auth session if present and clear `bus_auth_session`. | `core/api/routes/auth.py` |
| `GET` | `/auth/me` | Canonical auth surface | Return unclaimed/null state with zero users, 401 without auth in claimed mode, or current DB-backed auth user when `bus_auth_session` is valid. | `core/api/routes/auth.py` |
| `POST` | `/auth/recovery-codes/regenerate` | Canonical auth surface | Claimed `users.manage` action; invalidates unused old recovery codes and returns new plaintext codes once while storing only hashes. | `core/api/routes/auth.py` |
| `GET` | `/ui/plugins/{plugin_id}` | Canonical | Serve plugin UI root asset. | `core/api/http.py` |
| `GET` | `/ui/plugins/{plugin_id}/{resource_path:path}` | Canonical | Serve plugin UI asset path. | `core/api/http.py` |

## Canonical `/app/*` routes

### App/system/config/admin surface

| Method | Path | Status | Guard note | Purpose | Primary handler |
| --- | --- | --- | --- | --- | --- |
| `GET` | `/app/config` | Canonical | Token + `settings.read` | Read runtime UI/update/launcher config. | `core/api/routes/config.py` |
| `POST` | `/app/config` | Canonical | Token + `settings.manage` + `require_writes` | Write runtime UI/update/launcher config. Telemetry fields can best-effort emit eligible startup milestones or clear pending/dead-letter contents. | `core/api/routes/config.py` |
| `POST` | `/app/telemetry/preference` | Canonical current contract | Token + `settings.read`; deliberately no business write gate | Persist disclosure/preference; enable attempts eligible startup milestone emission, while disable blocks new emits/new flush starts and best-effort clears pending/dead-letter contents without cancelling an already in-flight request. | `core/api/routes/telemetry.py` |
| `GET` | `/app/telemetry/status` | Canonical | Token + `settings.read` | Read local delivery snapshot without flushing or contacting Lighthouse. Pending is current queue length; acknowledgement/rejection/dead-letter counts are cumulative. | `core/api/routes/telemetry.py` |
| `GET` | `/app/update/check` | Canonical public exception | No session/token/permission dependency for exact GET | Startup/manual non-staging discovery. A performed check writes request evidence and can change Lighthouse/product-event evidence; while the reported flag remains false, each performed check retries the best-effort config write. | `core/api/routes/update.py` |
| `GET` | `/app/system/state` | Canonical | Token + `system.read` | Return bus mode, first-run, counts, build/schema status. | `core/api/routes/system_state.py` |
| `POST` | `/app/system/start-fresh` | Canonical | Token + `system.admin` + `require_writes` | Snapshot any existing prod DB, switch demo -> prod and initialize fresh prod DB. Returns 409 when the prod DB is claimed and no valid `owner_password` is supplied. | `core/api/routes/system_state.py` |
| `GET` | `/app/users` | Canonical | Token + `users.read` | List DB-backed auth users without password hashes. | `core/api/routes/users.py` |
| `POST` | `/app/users` | Canonical | Token + `users.manage` + `require_writes` | Create a claimed-mode child user and audit `user.created`. | `core/api/routes/users.py` |
| `GET` | `/app/users/{user_id}` | Canonical | Token + `users.read` | Read one DB-backed auth user without password hash. | `core/api/routes/users.py` |
| `PATCH` | `/app/users/{user_id}` | Canonical | Token + `users.manage` + `require_writes` | Update user profile/enabled/password-change state under owner invariant. | `core/api/routes/users.py` |
| `POST` | `/app/users/{user_id}/disable` | Canonical | Token + `users.manage` + `require_writes` | Disable a user, revoke active sessions, and preserve last-owner invariant. | `core/api/routes/users.py` |
| `POST` | `/app/users/{user_id}/enable` | Canonical | Token + `users.manage` + `require_writes` | Re-enable a user. | `core/api/routes/users.py` |
| `POST` | `/app/users/{user_id}/reset-password` | Canonical | Token + `users.manage` + `require_writes` | Hash a new temporary password and optionally revoke sessions. | `core/api/routes/users.py` |
| `GET` | `/app/roles` | Canonical | Token + `users.read` | List system roles and permissions. | `core/api/routes/users.py` |
| `PATCH` | `/app/users/{user_id}/roles` | Canonical | Token + `users.manage` + `require_writes` | Replace user role assignments under owner invariant. | `core/api/routes/users.py` |
| `GET` | `/app/sessions` | Canonical | Token + `sessions.manage` | List active/recent auth sessions without token/hash material. | `core/api/routes/users.py` |
| `POST` | `/app/sessions/{session_id}/revoke` | Canonical | Token + `sessions.manage` + `require_writes` | Revoke an auth session and audit `session.revoked`. | `core/api/routes/users.py` |
| `GET` | `/app/audit` | Canonical | Token + `audit.read` | List auth/user-management audit events with bounded filters. | `core/api/routes/users.py` |
| `POST` | `/app/db/export` | Canonical | Protected router + `require_writes` | Create encrypted DB export. | `core/api/http.py` |
| `GET` | `/app/db/exports` | Canonical | Protected router + `require_writes` | List export files. | `core/api/http.py` |
| `POST` | `/app/db/import/upload` | Canonical | Protected router + `require_writes` | Upload backup file to staging area. | `core/api/http.py` |
| `POST` | `/app/db/import/preview` | Canonical | Protected router + `require_writes` | Preview staged import file. | `core/api/http.py` |
| `POST` | `/app/db/import/commit` | Canonical | Protected router + `require_writes` | Replace live DB from staged backup. | `core/api/http.py` |

### Catalog, contacts, and recipes

| Method | Path | Status | Guard note | Purpose | Primary handler |
| --- | --- | --- | --- | --- | --- |
| `GET` | `/app/items` | Canonical | Token + `inventory.read` | List items with on-hand/FIFO display fields. | `core/api/routes/items.py` |
| `GET` | `/app/items/{item_id}` | Canonical | Explicit token dep | Get item detail plus batch summary. | `core/api/routes/items.py` |
| `POST` | `/app/items` | Canonical | Token + `inventory.write` + `require_writes` + owner commit | Create item. | `core/api/routes/items.py` |
| `PUT` | `/app/items/{item_id}` | Canonical | Explicit token + `require_writes` + owner commit | Update item. | `core/api/routes/items.py` |
| `DELETE` | `/app/items/{item_id}` | Canonical | Explicit token + `require_writes` + owner commit | Delete or archive item. | `core/api/routes/items.py` |
| `GET` | `/app/vendors` | Canonical | Explicit token dep | List vendor/org facade. | `core/api/routes/vendors.py` |
| `GET` | `/app/vendors/{id}` | Canonical | Explicit token dep | Get vendor/org record. | `core/api/routes/vendors.py` |
| `POST` | `/app/vendors` | Canonical | Explicit token + write access + owner commit | Create vendor/org record. | `core/api/routes/vendors.py` |
| `PUT` | `/app/vendors/{id}` | Canonical | Explicit token + write access + owner commit | Update vendor/org record. | `core/api/routes/vendors.py` |
| `DELETE` | `/app/vendors/{id}` | Canonical | Explicit token + write access + owner commit | Delete vendor/org record. | `core/api/routes/vendors.py` |
| `GET` | `/app/contacts` | Canonical | Explicit token dep | List contact facade. | `core/api/routes/vendors.py` |
| `GET` | `/app/contacts/{id}` | Canonical | Explicit token dep | Get contact record. | `core/api/routes/vendors.py` |
| `POST` | `/app/contacts` | Canonical | Explicit token + write access + owner commit | Create contact record. | `core/api/routes/vendors.py` |
| `PUT` | `/app/contacts/{id}` | Canonical | Explicit token + write access + owner commit | Update contact record. | `core/api/routes/vendors.py` |
| `DELETE` | `/app/contacts/{id}` | Canonical | Explicit token + write access + owner commit | Delete contact record. | `core/api/routes/vendors.py` |
| `GET` | `/app/recipes` | Canonical | Explicit token dep | List recipes. | `core/api/routes/recipes.py` |
| `GET` | `/app/recipes/{rid}` | Canonical | Explicit token dep | Get recipe detail. | `core/api/routes/recipes.py` |
| `POST` | `/app/recipes` | Canonical | Explicit token + `require_writes` + owner commit | Create recipe. | `core/api/routes/recipes.py` |
| `PUT` | `/app/recipes/{rid}` | Canonical | Explicit token + `require_writes` + owner commit | Update recipe. | `core/api/routes/recipes.py` |
| `DELETE` | `/app/recipes/{recipe_id}` | Canonical | Explicit token + `require_writes` + owner commit | Delete recipe. | `core/api/routes/recipes.py` |

### Inventory, manufacturing, finance, and logs

| Method | Path | Status | Guard note | Purpose | Primary handler |
| --- | --- | --- | --- | --- | --- |
| `POST` | `/app/manufacture` | Canonical | Explicit token + `require_writes` + owner commit | Canonical manufacturing run. | `core/api/routes/manufacturing.py` |
| `POST` | `/app/purchase` | Canonical | Explicit token + `require_writes` | Canonical purchase/stock-in mutation. | `core/api/routes/ledger_api.py` |
| `POST` | `/app/stock/in` | Canonical | Explicit token + `require_writes` | Canonical stock-in mutation. | `core/api/routes/ledger_api.py` |
| `POST` | `/app/stock/out` | Canonical | Explicit token + `require_writes` | Canonical stock-out mutation. | `core/api/routes/ledger_api.py` |
| `GET` | `/app/ledger/history` | Canonical | Explicit token dep | Canonical movement history. | `core/api/routes/ledger_api.py` |
| `POST` | `/app/finance/expense` | Canonical | Explicit token + `require_writes` | Record expense cash event. | `core/api/routes/finance_api.py` |
| `POST` | `/app/finance/refund` | Canonical | Explicit token + `require_writes` | Record refund and optional restock. | `core/api/routes/finance_api.py` |
| `GET` | `/app/finance/profit` | Canonical | Explicit token dep | Profit snapshot. | `core/api/routes/finance_api.py` |
| `GET` | `/app/finance/summary` | Canonical | Token + `finance.read` | Finance KPI summary. | `core/api/routes/finance_api.py` |
| `GET` | `/app/finance/transactions` | Canonical | Explicit token dep | Mixed transaction feed. | `core/api/routes/finance_api.py` |
| `GET` | `/app/invoices` | Canonical | Token + `invoices.read` | List local invoices with status/contact/job filters. | `core/api/routes/invoices.py` |
| `POST` | `/app/invoices` | Canonical | Token + `invoices.write` + `require_writes` | Create draft invoice. | `core/api/routes/invoices.py` |
| `GET` | `/app/invoices/{invoice_id}` | Canonical | Token + `invoices.read` | Read invoice detail and totals. | `core/api/routes/invoices.py` |
| `GET` | `/app/invoices/{invoice_id}/print` | Canonical | Token + `invoices.read` | Render escaped printable invoice HTML. | `core/api/routes/invoices.py` |
| `PATCH` | `/app/invoices/{invoice_id}` | Canonical | Token + `invoices.write` + `require_writes` | Update draft invoice header fields. | `core/api/routes/invoices.py` |
| `POST` | `/app/invoices/{invoice_id}/lines` | Canonical | Token + `invoices.write` + `require_writes` | Add draft invoice line without inventory mutation. | `core/api/routes/invoices.py` |
| `PATCH` | `/app/invoices/{invoice_id}/lines/{line_id}` | Canonical | Token + `invoices.write` + `require_writes` | Update draft invoice line. | `core/api/routes/invoices.py` |
| `DELETE` | `/app/invoices/{invoice_id}/lines/{line_id}` | Canonical | Token + `invoices.write` + `require_writes` | Delete draft invoice line. | `core/api/routes/invoices.py` |
| `POST` | `/app/invoices/{invoice_id}/issue` | Canonical | Token + `invoices.write` + `require_writes` | Issue draft invoice. | `core/api/routes/invoices.py` |
| `POST` | `/app/invoices/{invoice_id}/mark-paid` | Canonical | Token + `invoices.write` + `require_writes` | Mark issued invoice paid and emit invoice-linked sale cash event. | `core/api/routes/invoices.py` |
| `POST` | `/app/invoices/{invoice_id}/void` | Canonical | Token + `invoices.write` + `require_writes` | Void invoice. | `core/api/routes/invoices.py` |
| `GET` | `/app/logs` | Canonical | Explicit token dep | Inventory/ledger event feed used by UI logs page. | `core/api/routes/logs_api.py` |

## Drifted or non-canonical `/app/*` surfaces

| Method | Path | Status | Why it is not canonical | Primary handler |
| --- | --- | --- | --- | --- |
| `POST` | `/app/inventory/run` | Legacy | Older direct delta mutation outside canonical stock APIs. | `core/api/http.py` |
| `GET` | `/app/transactions/summary` | Drifted | Explicit stub used by home dashboard. | `core/api/routes/transactions.py` |
| `GET` | `/app/transactions` | Drifted | Explicit stub used by home dashboard. | `core/api/routes/transactions.py` |
| `POST` | `/app/consume` | Legacy | Older ledger mutation surface. | `core/api/routes/ledger_api.py` |
| `POST` | `/app/adjust` | Legacy | Older adjustment surface. | `core/api/routes/ledger_api.py` |
| `GET` | `/app/valuation` | Legacy | Older valuation read surface. | `core/api/routes/ledger_api.py` |
| `GET` | `/app/ledger/health` | Secondary | Diagnostic health/desync surface, not the primary business contract. | `core/api/routes/ledger_api.py` |
| `GET` | `/app/ledger/debug/db` | Secondary | Dev-only DB diagnostic. | `core/api/routes/ledger_api.py` |

## Non-`/app` utility, admin, integration, and dev routes

| Method | Path | Status | Purpose | Primary handler |
| --- | --- | --- | --- | --- |
| `GET` | `/settings/google` | Canonical | Read masked Google credential status. | `core/api/http.py` |
| `POST` | `/settings/google` | Canonical | Save Google client credentials. | `core/api/http.py` |
| `DELETE` | `/settings/google` | Canonical | Clear Google credentials/refresh token. | `core/api/http.py` |
| `GET` | `/settings/reader` | Canonical | Read reader/local-root settings. | `core/api/http.py` |
| `POST` | `/settings/reader` | Canonical | Save reader/local-root settings. | `core/api/http.py` |
| `POST` | `/catalog/open` | Canonical | Open provider catalog stream. | `core/api/http.py` |
| `POST` | `/catalog/next` | Canonical | Read next catalog page. | `core/api/http.py` |
| `POST` | `/catalog/close` | Canonical | Close catalog stream. | `core/api/http.py` |
| `GET` | `/index/state` | Canonical | Read persisted index state. | `core/api/http.py` |
| `POST` | `/index/state` | Canonical | Update persisted index state. | `core/api/http.py` |
| `GET` | `/index/status` | Canonical | Compare current provider state vs saved index state. | `core/api/http.py` |
| `GET` | `/drive/available_drives` | Canonical | List Google shared drives. | `core/api/http.py` |
| `GET` | `/policy` | Canonical | Read owner/tester policy model. | `core/api/http.py` |
| `POST` | `/policy` | Canonical | Save owner/tester policy model. | `core/api/http.py` |
| `POST` | `/plans` | Canonical | Create plan. | `core/api/http.py` |
| `GET` | `/plans` | Canonical | List plans. | `core/api/http.py` |
| `GET` | `/plans/{plan_id}` | Canonical | Get plan. | `core/api/http.py` |
| `POST` | `/plans/{plan_id}/preview` | Canonical | Preview plan stats. | `core/api/http.py` |
| `POST` | `/plans/{plan_id}/commit` | Canonical | Commit plan actions. | `core/api/http.py` |
| `POST` | `/plans/{plan_id}/export` | Canonical | Export plan JSON. | `core/api/http.py` |
| `GET` | `/plugins` | Canonical | List loaded plugins/descriptors. | `core/api/http.py` |
| `POST` | `/plugins/{service_id}/read` | Canonical | Plugin read op dispatch. | `core/api/http.py` |
| `POST` | `/plugins/{pid}/enable` | Canonical | Toggle plugin enabled flag. | `core/api/http.py` |
| `POST` | `/probe` | Canonical | Probe providers/plugins. | `core/api/http.py` |
| `GET` | `/capabilities` | Canonical | Return signed capability manifest. | `core/api/http.py` |
| `POST` | `/execTransform` | Canonical | Execute transform proposal path. | `core/api/http.py` |
| `POST` | `/policy.simulate` | Canonical | Evaluate policy decision. | `core/api/http.py` |
| `POST` | `/nodes.manifest.sync` | Canonical | Validate signed manifest payload. | `core/api/http.py` |
| `GET` | `/transparency.report` | Canonical policy/path/plugin report with known telemetry drift | Current payload hardcodes telemetry off; it is not product-telemetry status authority. | `core/api/http.py` |
| `GET` | `/logs` | Canonical | Return text runtime log tail. | `core/api/http.py` |
| `GET` | `/local/available_drives` | Canonical | Enumerate local drives/mounts. | `core/api/http.py` |
| `GET` | `/local/validate_path` | Canonical | Validate local directory path. | `core/api/http.py` |
| `POST` | `/open/local` | Canonical | Open allow-listed local path in OS explorer. | `core/api/http.py` |
| `POST` | `/app/update/stage` | Canonical | Manual trusted staging behind session auth, `updates.stage`, and the write gate; promotes consistent version+sha state into `verified_ready_versions` and updates legacy `verified_ready` as the compatibility/latest record and active older-state fallback. | `core/api/routes/update.py` |
| `POST` | `/server/restart` | Canonical | Exit process for manual restart. | `core/api/http.py` |
| `POST` | `/reader/local/resolve_ids` | Canonical | Map local paths -> reader IDs. | `core/reader/api.py` |
| `POST` | `/reader/local/resolve_paths` | Canonical | Map reader IDs -> local paths. | `core/reader/api.py` |
| `POST` | `/organizer/duplicates/plan` | Canonical | Generate duplicate-move plan. | `core/organizer/api.py` |
| `POST` | `/organizer/rename/plan` | Canonical | Generate rename-normalization plan. | `core/organizer/api.py` |
| `POST` | `/oauth/google/start` | Canonical | Start Google OAuth flow. | `core/api/http.py` |
| `GET` | `/oauth/google/callback` | Canonical | Exchange code for refresh token. | `core/api/http.py` |
| `POST` | `/oauth/google/revoke` | Canonical | Revoke/clear refresh token. | `core/api/http.py` |
| `GET` | `/oauth/google/status` | Canonical | Return Google connection status. | `core/api/http.py` |
| `GET` | `/dev/writes` | Secondary | Dev-only writes-enabled flag; `404` when `BUS_DEV!=1`, session auth required when `BUS_DEV=1`. | `core/api/routes/dev.py` |
| `POST` | `/dev/writes` | Secondary | Stubbed dev endpoint; returns `404`; same dev/auth guard model as other `/dev/*` routes. | `core/api/routes/dev.py` |
| `GET` | `/dev/db/where` | Secondary | Dev-only DB path diagnostic; `404` when `BUS_DEV!=1`, session auth required when `BUS_DEV=1`. | `core/api/routes/dev.py` |
| `GET` | `/dev/paths` | Secondary | Dev-only path diagnostic; `404` when `BUS_DEV!=1`, session auth required when `BUS_DEV=1`. | `core/api/http.py` |
| `GET` | `/dev/journal/info` | Secondary | Tail inventory journal; `404` when `BUS_DEV!=1`, session auth required when `BUS_DEV=1`. | `core/api/http.py` |
| `GET` | `/dev/ping_plugin` | Secondary | Windows sandbox/plugin-host handshake check; `404` when `BUS_DEV!=1`, session auth required when `BUS_DEV=1`. | `core/api/http.py` |

## Legacy wrappers and aliases

| Method | Path | Status | Canonical replacement |
| --- | --- | --- | --- |
| `POST` | `/app/manufacturing/run` | Legacy | `/app/manufacture` |
| `GET` | `/app/manufacturing/runs` | Legacy | No separate canonical replacement; see journal-backed recent runs behavior in `core/api/routes/manufacturing.py`. |
| `GET` | `/app/manufacturing/history` | Legacy | Same behavior as `/app/manufacturing/runs`. |
| `POST` | `/app/ledger/purchase` | Legacy | `/app/purchase` |
| `POST` | `/app/ledger/stock/out` | Legacy | `/app/stock/out` |
| `POST` | `/app/ledger/stock_in` | Legacy | `/app/stock/in` |
| `POST` | `/app/stock_in` | Legacy | `/app/stock/in` |
| `GET` | `/app/movements` | Legacy | `/app/ledger/history` |
| `GET` | `/app/ledger/movements` | Legacy | `/app/ledger/history` |
| `GET` | `/app/ledger/valuation` | Legacy | `/app/valuation` |
| `POST` | `/app/ledger/consume` | Legacy | `/app/consume` |
| `POST` | `/app/ledger/adjust` | Legacy | `/app/adjust` |

## Frontend route and screen inventory

| Hash route | Status | Screen / behavior | Main files |
| --- | --- | --- | --- |
| `#/home` | Canonical with known telemetry display drift | Home dashboard with version badge and static guidance; current Telemetry Off text is hardcoded and must not be used as status evidence. | `core/ui/app.js`, `core/ui/js/cards/home.js` |
| `#/welcome` | Canonical | Onboarding/EULA/demo-mode entry flow. | `core/ui/app.js` |
| `#/inventory` | Canonical | Inventory screen; supports `#/inventory/{id}`. | `core/ui/js/cards/inventory.js` |
| `#/manufacturing` | Canonical | Manufacturing run screen. | `core/ui/js/cards/manufacturing.js` |
| `#/recipes` | Canonical | Recipe screen; supports `#/recipes/{id}`. | `core/ui/js/cards/recipes.js` |
| `#/contacts` | Canonical | Contacts/vendors/orgs screen; supports `#/contacts/{id}`. | `core/ui/js/cards/vendors.js` |
| `#/invoices` | Canonical | Local invoice list/detail editor with draft, issue, paid, void, and print workflows. | `core/ui/app.js`, `core/ui/js/cards/invoices.js` |
| `#/settings` | Canonical | Settings + admin/backup/import/export. | `core/ui/js/cards/settings.js`, `core/ui/js/cards/admin.js` |
| `#/security` | Canonical | Current user, owner claim entry, recovery-code regeneration, users/roles, sessions, and audit management when permitted. | `core/ui/app.js`, `core/ui/js/auth.js`, `core/ui/js/auth-ui.js`, `core/ui/js/security.js` |
| `#/logs` | Canonical | UI event-log screen backed by `/app/logs`. | `core/ui/js/logs.js` |
| `#/finance` | Canonical | Finance KPI + transactions screen. | `core/ui/js/cards/finance.js` |
| `#/runs` | Drifted | Placeholder screen; detail route also normalizes. | `core/ui/app.js` |
| `#/import` | Drifted | Placeholder screen; real import UI is under Settings/Admin. | `core/ui/app.js` |
| `#/`, empty hash | Canonical | Normalized at boot; route table still maps bare root to inventory. | `core/ui/app.js` |
| `#/admin`, `#/dashboard`, `#/items`, `#/vendors` and item/vendor detail aliases | Legacy | Aliases redirected to canonical hash routes. | `core/ui/app.js` |

## Frontend expectations that do not cleanly map to live backend behavior

| UI expectation | Status | Backend reality | Evidence |
| --- | --- | --- | --- |
| Backup export via Settings -> Administration | Canonical | Uses encrypted `/app/db/export`; raw `/app/backup` and `/app.db` are not mounted. | `core/ui/js/cards/admin.js`, route inventory above |
| Home dashboard transaction widgets | Removed | Endpoints exist as backend stubs, but the legacy widget is no longer mounted. | `core/api/routes/transactions.py` |
| Dedicated `#/runs` and `#/import` screens | Drifted | Routes exist in SPA but render placeholders only. | `core/ui/app.js` |
| First-run telemetry choice failure | Drifted | The disclosure catches preference-save failures and dismisses without an error; the unacknowledged preference can therefore prompt again on the next load. A click/dismissal is not persistence proof. | `core/ui/js/telemetry.js`, `core/api/routes/telemetry.py` |

## UI-to-API dependency map

| Screen | Direct API dependencies |
| --- | --- |
| Welcome/onboarding | `/session/token`, `/app/system/state`, `/app/system/start-fresh`, `/license/EULA.md` |
| Auth boot/login/claim/recovery chrome | `/auth/state`, `/auth/setup-owner`, `/auth/recover`, `/auth/login`, `/auth/logout`, `/auth/me` |
| Home | `/openapi.json` |
| Inventory | `/app/items`, `/app/items/{id}`, `/app/stock/in`, `/app/stock/out`, `/app/purchase`, `/app/finance/refund`, `/app/vendors?is_vendor=true`, `/app/contacts?is_vendor=true`, `/app/items/{id}` `DELETE` |
| Manufacturing | `/app/recipes`, `/app/recipes/{id}`, `/app/manufacture`, `/app/ledger/history` |
| Recipes | `/app/items`, `/app/recipes`, `/app/recipes/{id}`, `/app/recipes` `POST`, `/app/recipes/{id}` `PUT|DELETE` |
| Contacts | `/app/vendors?is_org=true`, `/app/vendors?is_vendor=true`, `/app/contacts?...`, `/app/contacts` `POST`, `/app/vendors/{id}` `PUT|DELETE`, `/app/contacts/{id}` `PUT|DELETE` |
| Invoices | `/app/invoices`, `/app/invoices/{invoice_id}`, `/app/invoices/{invoice_id}/lines`, `/app/invoices/{invoice_id}/issue`, `/app/invoices/{invoice_id}/mark-paid`, `/app/invoices/{invoice_id}/void`, `/app/invoices/{invoice_id}/print` |
| App boot / disclosure | `/app/update/check?source=startup`, `/auth/state`, `/session/token`, `/app/config`, `/app/telemetry/preference` |
| Settings | `/app/config`, `/app/telemetry/preference`, `/app/update/check?source=manual`, `/app/update/stage` |
| No mounted UI consumer | `/app/telemetry/status` is an operator/API diagnostic only in the current UI. |
| Settings/Admin | `/app/db/export`, `/app/db/exports`, `/app/db/import/upload`, `/app/db/import/preview`, `/app/db/import/commit` |
| Security | `/auth/state`, `/auth/recovery-codes/regenerate`, `/app/users`, `/app/roles`, `/app/sessions`, `/app/sessions/{id}/revoke`, `/app/audit` |
| Logs | `/app/logs?limit=...&cursor_id=...` |
| Finance | `/app/finance/summary?from=...&to=...`, `/app/finance/transactions?from=...&to=...&limit=100` |

## Update UX and Handoff Notes

- The Settings/sidebar update UX is a manual `Update` button, not a raw download-link primary action.
- `GET /app/update/check` does not stage or launch artifacts, but a performed request is not evidence-neutral: it writes the request log, fetches the configured manifest, can change Lighthouse evidence, and may enqueue product telemetry. While the first-check flag remains false, each performed check retries the best-effort state write; after a write succeeds, later checks do not rewrite it.
- `POST /app/update/stage` performs the trusted staging chain and can promote version+sha keyed `verified_ready_versions`, update legacy `verified_ready` as the compatibility/latest record, and return restart guidance; it does not force restart.
- Launcher handoff evaluates the effective verified-ready record set only on next start, after DB ownership lock, and follows configured verified launch policy. The keyed map is current write authority, but valid legacy-only `verified_ready` state is merged/enumerated as an active compatibility fallback.
- The running EXE is not overwritten; staged versions remain confined under the local update cache until a later launcher handoff.

## Contract-sensitive payloads

| Surface | Status | Key contract |
| --- | --- | --- |
| `/session/token` | Canonical | Returns `{ token }` and sets session cookie. |
| `/app/system/state` | Canonical | Returns `bus_mode`, `is_first_run`, `counts`, `basis`, `build.version`, `build.schema_version`, `status`. |
| `/app/telemetry/preference` | Canonical current contract | Accepts exactly `{ enabled: bool }`; returns `ok` and `enabled`. Uses `settings.read` and intentionally bypasses the business write gate. |
| `/app/telemetry/status` | Canonical | Returns enabled, current pending count, cumulative acknowledged/rejected/dead-letter counts, last success, latest attempted status, and last error category; fallback fields become null with `status_unavailable`. |
| `/app/update/check` | Canonical public exception | Accepts `source=startup|manual`; returns `current_version`, `latest_version`, `update_available`, `download_url`, `error_code`, `error_message`, `check_source`, `check_performed`, `skip_reason`. Non-staging does not mean zero side effects. |
| `/app/items*` | Canonical | Item rows include identity, unit/dimension, FIFO/on-hand display fields, vendor/location/type fields, and detail batch summary. |
| `/app/recipes*` | Canonical | Uses `quantity_decimal` + `uom`; legacy quantity keys are rejected. |
| `/app/manufacture` | Canonical | Requires `quantity_decimal` + `uom`; success returns `ok`, `status`, `run_id`, `output_unit_cost_cents`. |
| `/app/ledger/history` | Canonical | Returns `{ movements: [...] }`; base `qty_change` is hidden unless `include_base=true` or `BUS_DEV=1`. |
| `/app/finance/summary` | Canonical | Returns KPI totals plus `runs_count`, `units_produced`, `units_sold`, `from`, `to`. |
| `/app/finance/transactions` | Canonical | Returns mixed transaction kinds including `sale`, `refund`, `expense`, `manufacturing_run`, `purchase_inferred`. |
| `/app/db/import/*` | Canonical | Upload stages a file path; preview/commit require `{ path, password }`. |

## Freeze Notes

- Refresh on: mounted route changes, wrapper removals, screen rewrites, payload-key changes, or guard-model changes that affect contract assumptions.
- Fastest invalidators: deleting legacy wrappers, implementing real home transactions, adding/removing `/app/*` routes, or replacing the SPA router.
- Check alongside: `04_SECURITY_TRUST_AND_OPERATIONS.md` for guard/enforcement truth and `05_RELEASE_UPDATE_AND_DEPLOYMENT_FLOW.md` for update-check contract details.
- UI contract audit guard scope: `scripts/ui_contract_audit.ps1` checks forbidden quoted legacy endpoint strings, forbidden legacy endpoint tokens, finance legacy fields, and canonical endpoint containment for stock/purchase/ledger/manufacture calls. It normalizes Windows path separators and narrowly allowlists the known imperial-unit compatibility wrapper in `core/ui/js/token.js` plus the recipe unit label in `core/ui/js/cards/recipes.js`; new matches outside those allowlists remain failures.
- OpenAPI hygiene: duplicate route function names or dual-mounted handlers must use explicit unique `operation_id` values so `/openapi.json` stays warning-free and generated clients have stable operation IDs.
