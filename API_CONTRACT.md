# BUS Core API Contract
Status: Authoritative HTTP endpoint contract

All HTTP routes, including public endpoints and preflight requests, require a `Host` hostname of `localhost` or `127.0.0.1`; other hostnames receive HTTP 400 (plain text) before authentication, without redirects or session cookies (port may vary). State-changing methods (`POST`, `PUT`, `PATCH`, `DELETE`) and `GET /app/update/check` additionally validate browser `Origin` (exact `scheme://host:port` match) and `Sec-Fetch-Site` (`same-origin` or `none`), returning HTTP 403 (`origin_not_allowed`) on cross-port or cross-site browser requests while allowing headerless local CLI callers. The correlation middleware adds `X-Request-ID` on return. Earlier rejections can bypass it. During backup restore (`app.state.maintenance = True`), requests reaching the maintenance guard outside `MAINT_ALLOW` (`/session/token`, `/openapi.json`, `/app/db/import/preview`, `/app/db/import/commit`) return HTTP 503 (`maintenance`).

[SOT](SOT.md) governs domain invariants. The [route map](02_API_AND_UI_CONTRACT_MAP.md) identifies handlers and UI consumers. Sections 4–5 describe operational and secondary interfaces without extending application compatibility guarantees.

## 1. Route Tiers and Auth Reality

- **Canonical routes:** `/auth/*` account/session lifecycle routes and `/app/*` business, operator, user-management, and backup/restore routes that the SPA and external callers should treat as authoritative.
- **Supported operational routes:** Protected non-`/app` admin, local-root, plan, capability, and runtime control surfaces.
- **Secondary, legacy, compatibility, stubbed, and dev-only routes:** Mounted non-canonical surfaces retained for compatibility or diagnostics; new callers must not target them.
- **Session modes (`session_guard`):** With zero `auth_users` rows (**unclaimed mode**), `GET /session/token` returns `{ "token": "<token>" }` and sets `bus_session`, and route-local `require_permission(...)` checks synthesize local owner permissions. With one or more `auth_users` rows (**claimed mode**), `GET /session/token` returns HTTP 401 `{ "error": "login_required" }`, legacy `bus_session` is rejected as `/app/*` authority, and protected routes require a valid DB-backed `bus_auth_session` cookie (HTTP 401 `{ "error": "auth_required" }` when missing/expired/idle/revoked; HTTP 403 `permission_denied` when lacking the required route-local permission). Auth-gate DB failures fail closed with HTTP 503 (`auth_unavailable`).
- **Write & owner-commit gates:** Sensitive business/admin mutations enforce `require_writes` / `require_write_access` (HTTP 403 `writes_disabled` when writes are off; `POST /app/telemetry/preference` and `POST /auth/recovery-codes/regenerate` intentionally omit it). Route-local `require_owner_commit` applies to item, vendor/contact, recipe, manufacture, `POST /plans/{plan_id}/commit`, and direct job/job-line/job-event/job-status mutations (`POST /app/jobs/{job_id}/invoice` and `/app/invoices*` do not apply owner commit; strict role/plan blocking activates only when `BUS_POLICY_ENFORCE=1`).
- **Error sanitization:** When `BUS_DEV != 1`, `HTTPException` and `RequestValidationError` responses are normalized into controlled error envelopes (`400` on validation errors) and unhandled exceptions return HTTP 500 (`internal_error`).

## 2. Canonical Routes

### Bootstrap, static assets, and auth lifecycle

- `GET /session/token` — Public (`PUBLIC_PATHS`). Unclaimed mode returns `{ "token": "<token>" }` and sets the `HttpOnly` session cookie; claimed mode returns HTTP 401 `{ "error": "login_required" }`.
- `GET /health` — Public (`PUBLIC_PATHS`). Minimal reachability probe returning `{ "ok": true, "version": "<VERSION>" }`.
- `GET /` — Public 307 to `/ui/shell.html?v=buscore-<VERSION>`. Bare `GET /ui` requires a session before the same redirect.
- `GET /favicon.ico` serves the public icon. The public `/ui/*` static mount serves the SPA with caching disabled. `GET /ui/index.html` has a static refresh stub targeting `./shell.html`. See §6 for the shadowed index handler. Static `/license/*` requires a session.
- Framework documentation (outside the application API): `GET /openapi.json`, `GET /docs` and `GET /docs/oauth2-redirect` are public. The default `GET /redoc` path is session-gated.
- `GET /auth/state` — Public (`PUBLIC_PATHS`). Returns `{ mode, owner_exists, setup_available, login_required, current_user }`; seeds default system roles and touches valid `bus_auth_session` in claimed mode.
- `POST /auth/setup-owner` — Public (`PUBLIC_PATHS`), one-way while zero auth users exist (`409 owner_setup_unavailable` once claimed). Body: `{ username, password, display_name?, email?, business_name? }`. Validates username (`400 username_required`) and password policy (`400`), creates enabled owner + 10 hashed single-use recovery codes + `bus_auth_session` cookie, audits `auth.owner_setup`, and returns `{ ok: true, mode: "claimed", user: { id, username, roles: ["owner"] }, recovery_codes: [...] }`.
- `POST /auth/login` — Public (`PUBLIC_PATHS`). Body: `{ username, password }`. Returns `409 setup_required` when unclaimed, `401 invalid_credentials` or `403 user_disabled` (auditing `auth.login_failed`), or sets `bus_auth_session`, audits `auth.login_success`, and returns `{ ok: true, user }`.
- `POST /auth/recover` — Public (`PUBLIC_PATHS`). Body: `{ username, recovery_code, new_password }`. Returns `409 claimed_mode_required` when unclaimed, validates `new_password` (`400`), enforces DB-backed 5-failure / 15-minute lockout per `(username_norm, client_key)`, and returns generic `401 { "error": "recovery_failed" }` across bad user/code/used/locked states. On success, burns the code, resets password, clears `must_change_password`, revokes active sessions, clears `bus_auth_session`, audits `auth.recovery_used`, and returns `{ ok: true, login_required: true }`.
- `POST /auth/recovery-codes/regenerate` — Claimed `bus_auth_session` + `users.manage` (no write gate; `409 claimed_mode_required`, `404 user_not_found`). Body: `{ user_id? }` (defaults to caller). Invalidates unused codes, stores 10 new hashes, audits `auth.recovery_codes_regenerated`, and returns `{ ok: true, user_id, recovery_codes }` once.
- `POST /auth/logout` — Public (`PUBLIC_PATHS`). Revokes active `bus_auth_session` if present, audits `auth.logout`, clears `bus_auth_session` cookie, and returns `{ ok: true }`.
- `GET /auth/me` — Public (`PUBLIC_PATHS`). Unclaimed returns `{ mode: "unclaimed", current_user: null }`; claimed returns `401 { "error": "auth_required" }` without a valid session or `{ mode: "claimed", current_user }` when authenticated.

### Config, telemetry, update, system, account management, and backup/restore

- `GET /app/config` — Session auth + `settings.read`. Returns the canonical runtime config object.
- `POST /app/config` — Session auth + `settings.manage` + `require_writes`. Validates update/config schema (`400` `{ code, message }`). Updates `app.state.allow_writes` immediately when `dev.writes_enabled` is supplied; telemetry fields apply the same best-effort startup-emit or queue/dead-letter clearing side effects as `/app/telemetry/preference`. Returns `{ ok: true, restart_required: <bool> }` (`false` for telemetry or `dev.writes_enabled` updates; `true` otherwise).
- `POST /app/telemetry/preference` — Session auth + `settings.manage` (deliberately omits `require_writes`). Strict body `{ enabled: <bool> }` (`extra="forbid"`). Persists `telemetry.enabled` + `disclosure_acknowledged=true`; enabling attempts eligible startup milestones, while disabling blocks new emits/flushes and best-effort clears pending/dead-letter arrays without cancelling in-flight requests. Returns `{ ok: true, enabled }`.
- `GET /app/telemetry/status` — Session auth + `settings.read`. Local read-only delivery snapshot (`enabled`, current `pending_count`, cumulative acknowledgement/rejection/dead-letter counts, `last_successful_delivery_at`, `last_status`, `last_error_category`; fallback fields become `null` with `status_unavailable`). Never flushes or contacts Lighthouse.
- `GET /app/update/check?source=startup|manual` — Intentional public `GET` exception (`PUBLIC_GET_PATHS`; no token/permission dependency, browser-Origin guarded). `source` defaults to `manual` (always runs); `startup` enforces saved policy and runs at most once per launch (`skip_reason`: `already_checked_this_launch`, `updates_disabled`, `startup_check_disabled`, `update_config_unavailable`). Performed checks write request logs, fetch configured manifest with `current_version`, `channel`, and installation-level `first_check` (retrying best-effort config persistence while `update_check_first_reported` is false), and may emit telemetry. Returns `{ current_version, latest_version, update_available, download_url, error_code, error_message, check_source, check_performed, skip_reason }`.
- `POST /app/update/stage` — Session auth + `updates.stage` + `require_writes`. Runs manual signed-manifest verification, ZIP hash/size check, confined extraction, and Authenticode/thumbprint check, promoting `verified_ready_versions` (and compatibility `verified_ready`) without overwriting the running EXE or forcing restart. Returns `{ ok, status, current_version, latest_version, exe_path, restart_available, error_code, error_message }`.
- `GET /app/system/state` — Session auth + `system.read`. Returns `{ bus_mode, is_first_run, counts, demo_allowed, basis, build: { version, internal_version, schema_version }, status }` (`COUNT_KEYS`: `items`, `vendors`, `recipes`, `movements`, `cash_events`, `manufacturing_runs`; `500 system_state_unavailable` on DB failure).
- `POST /app/system/start-fresh` — Session auth + `system.admin` + `require_writes`. Optional body `{ owner_password? }` (required when `prod.db` has claimed users or fails with `409 owner_confirmation_required`). Snapshots non-empty `prod.db` to `backups/pre-start-fresh-*.db`, switches mode to `prod`, recreates empty `prod.db`, and returns `{ ok: true, restart_required: true }`.
- `GET /app/users`, `GET /app/users/{user_id}` — Session auth + `users.read` (`409 claimed_mode_required` if unclaimed; `404 user_not_found`). Return `{ users: [...] }` and `{ user }` (`id`, `username`, `display_name`, `email`, `is_enabled`, `must_change_password`, `roles`, `created_at`, `updated_at`, `last_login_at`; never password hashes).
- `POST /app/users` — Session auth + `users.manage` + `require_writes` (`409 claimed_mode_required`). Body: `{ username, password, display_name?, email?, roles=[], must_change_password=true }` (empty `roles` defaults to `["viewer"]`; `400 username_required` / password error / `unknown_role`; `409 username_exists`). Audits `user.created`; returns `{ ok: true, user }`.
- `PATCH /app/users/{user_id}` — Session auth + `users.manage` + `require_writes`. Body: `{ display_name?, email?, is_enabled?, must_change_password? }`. Disabling checks last-enabled-owner (`409 last_enabled_owner`) and revokes active sessions. Audits `user.updated`; returns `{ ok: true, user }`.
- `POST /app/users/{user_id}/disable`, `POST /app/users/{user_id}/enable` — Session auth + `users.manage` + `require_writes`. `disable` enforces `409 last_enabled_owner`, revokes active sessions, audits `user.disabled`, and returns `{ ok: true, user, revoked_sessions }`; `enable` audits `user.enabled` and returns `{ ok: true, user }`.
- `POST /app/users/{user_id}/reset-password` — Session auth + `users.manage` + `require_writes`. Body: `{ new_password, must_change_password=true, revoke_sessions=true }`. Validates password policy (`400`), audits `user.password_reset`, and returns `{ ok: true, user, revoked_sessions }`.
- `GET /app/roles`, `PATCH /app/users/{user_id}/roles` — Claimed mode. `GET /app/roles` (`users.read`) returns `{ roles: [{ key, name, permissions }] }`. `PATCH` (`users.manage` + `require_writes`, body `{ roles: [...] }`, empty defaults to `["viewer"]`, `400 unknown_role`, `409 last_enabled_owner`) replaces roles, audits `user.roles_changed`, and returns `{ ok: true, user }`.
- `GET /app/sessions`, `POST /app/sessions/{session_id}/revoke` — Claimed mode + `sessions.manage` (`revoke` also requires `require_writes`). `GET` (`limit` `1..500`, default `100`) returns `{ sessions: [{ id, user_id, username, created_at, expires_at, last_seen_at, revoked_at }] }`. `POST` (`404 session_not_found`) revokes idempotently, audits `session.revoked`, and returns `{ ok: true, session: { id, revoked_at } }`.
- `GET /app/audit` — Claimed mode + `audit.read`. Query: `limit` (`1..500`, default `100`), optional `action`, `actor_user_id`, `target_type`. Returns `{ events: [...] }` with secret/password/token/hash/recovery detail keys stripped.
- `POST /app/db/export`, `GET /app/db/exports` — Session auth + `backup.export` + `require_writes`. `export` requires `{ password }` (`400 password_required` / `missing_db` / `export_failed`), writes an encrypted `.db.gcm` under `EXPORTS_DIR`, evaluates `first_backup_exported` / `backup_failure` telemetry, and returns `{ ok: true, path, bytes_written, kdf }`. `exports` returns `{ ok: true, exports: [{ name, path, modified, bytes }] }`.
- `POST /app/db/import/upload` — Session auth + `backup.restore` + `require_writes`. Multipart `file` upload capped at `512 MiB` with in-memory `BUSCDBK\0` header check (`400` `bad_container`, `incompatible_schema`, `upload_too_large`, `upload_failed`). Stages normalized `upload-*.db.gcm` under `EXPORTS_DIR` and returns `{ ok: true, path, bytes_written }`.
- `POST /app/db/import/preview`, `POST /app/db/import/commit` — Session auth + `backup.restore` + `require_writes` (both permitted in `MAINT_ALLOW`). Body: `{ path, password }` (`path` confined under `EXPORTS_DIR`; `400` `path_out_of_roots`, `cannot_read_file`, `bad_container`, `decrypt_failed`, `password_required`, `incompatible_schema`, plus `preview_failed` / `commit_failed`). `preview` returns `{ ok: true, table_counts, schema_version }`. `commit` acquires `restore_lock` (`409 restore_in_progress`), enters maintenance mode, swaps DB and archives journals, emits restore/import telemetry candidates, and returns `{ ok: true, replaced, restart_required }`.

### Jobs

- `GET /app/jobs`
  - List local jobs ordered by `priority DESC, due_date ASC, id DESC`.
  - Optional query filters: `status` (`draft|active|blocked|ready|done|cancelled`; invalid values return `400` `invalid_job_status`), `contact_id`, `q` (case-insensitive match across job title, notes, contact name, and contact info).
  - Requires mode-appropriate session auth and `jobs.read`.
  - Returns summary objects with `id`, `title`, `status`, `priority`, `due_date`, `contact_id`, `contact_display`, `line_count`, `estimated_value_cents` (currently implemented as the direct sum of non-null `JobLine.unit_price_cents` across all lines on the job without quantity multiplication or cancelled/note-line exclusion), `created_at`, `updated_at`, and `closed_at`.

- `POST /app/jobs`
  - Create a local job and append an initial `job.created` `JobEvent` in one service transaction.
  - Requires mode-appropriate session auth, `jobs.write`, `require_writes`, and `require_owner_commit`.
  - Request body: required non-empty `title` (`400` `title_required`), optional `contact_id` (`404` `contact_not_found`), `status` (defaults to `"draft"`; `400` `invalid_job_status`), `priority` (defaults to `0`), optional `due_date`, optional `notes`.
  - Sets `closed_at` immediately when created in `done` or `cancelled`. Does not mutate stock, manufacturing, or finance state.
  - Returns full job detail (`notes`, ordered `lines[]`, ordered `events[]`).

- `GET /app/jobs/{job_id}`
  - Read full job detail, including `notes`, `lines[]` (`sort_order, id`), and `events[]` (`created_at, id`).
  - Requires mode-appropriate session auth and `jobs.read`.
  - Returns `404` `job_not_found` when missing.

- `PATCH /app/jobs/{job_id}`
  - Partial update of job header fields (`title`, `contact_id`, `priority`, `due_date`, `notes`), appending a `job.updated` `JobEvent`.
  - Requires mode-appropriate session auth, `jobs.write`, `require_writes`, and `require_owner_commit`.
  - Passing `status` is rejected with `400` `use_status_endpoint` (after status validation); status changes must use `POST /app/jobs/{job_id}/status`. Missing job or contact returns `404` (`job_not_found` / `contact_not_found`).
  - Returns full job detail.

- `POST /app/jobs/{job_id}/lines`
  - Add a `JobLine` and append a `job.line_created` `JobEvent` without reserving or mutating inventory.
  - Requires mode-appropriate session auth, `jobs.write`, `require_writes`, and `require_owner_commit`.
  - Rejects legacy quantity keys (`400` `legacy_quantity_keys_forbidden`).
  - Request body: `line_type` (`product|service|fee|note`; `400` `invalid_job_line_type`), required `description` (`400` `description_required`), optional `item_id` (`404` `item_not_found`), optional `recipe_id` (`404` `recipe_not_found`), optional `quantity_decimal`, optional `uom`, optional `unit_price_cents` (finite non-negative integer; `400` `unit_price_cents_invalid`), `status` (defaults to `"pending"`; `pending|produced|delivered|cancelled`; `400` `invalid_job_line_status`), `sort_order` (defaults to `0`).
  - Quantity normalization: when `quantity_decimal` is non-null, `uom` is required (`400` `uom_required`), `note` lines are rejected (`400` `quantity_not_allowed_for_note_line`), `product` lines require `item_id` or `recipe_id` (`400` `item_or_recipe_required_for_quantity`), unlinked `service`/`fee` lines allow `uom="ea"` only (`400` `invalid_uom`), linked lines validate `uom` against the item or recipe output item dimension (`400` `invalid_uom` / `400` `recipe_output_item_not_found`), and positive integer `qty_base` is persisted (`400` `invalid_quantity` / `400` `quantity_decimal_must_be_positive`).
  - Returns serialized line with `id`, `job_id`, `item_id`, `recipe_id`, `line_type`, `description`, `qty_base`, `display_uom`, `unit_price_cents`, `status`, `sort_order`, `created_at`, and `updated_at` (`quantity_decimal` is not serialized on read).

- `PATCH /app/jobs/{job_id}/lines/{line_id}`
  - Partial update of an existing `JobLine`, appending `job.line_updated`.
  - Requires mode-appropriate session auth, `jobs.write`, `require_writes`, and `require_owner_commit`.
  - Rejects legacy quantity keys (`400` `legacy_quantity_keys_forbidden`). Returns `404` `job_line_not_found` if missing or belonging to another job.
  - Changing `item_id` or `recipe_id` when `qty_base` is already set without providing `quantity_decimal` returns `400` `quantity_required_when_quantity_authority_changes`. Passing `quantity_decimal: null` clears `qty_base`.
  - Returns the serialized `JobLine` (`qty_base`, `display_uom`).

- `DELETE /app/jobs/{job_id}/lines/{line_id}`
  - Hard-delete a `JobLine` and append `job.line_deleted`.
  - Requires mode-appropriate session auth, `jobs.write`, `require_writes`, and `require_owner_commit`.
  - Returns `404` `job_line_not_found` when missing, or `{ "ok": true, "deleted": <line_id> }` on success. (No `DELETE /app/jobs/{job_id}` route exists.)

- `POST /app/jobs/{job_id}/events`
  - Append a manual/reference `JobEvent` to the job timeline.
  - Requires mode-appropriate session auth, `jobs.write`, `require_writes`, and `require_owner_commit`.
  - Request body: required `event_type` (`400` `event_type_required`), required `message` (`400` `message_required`), optional `source_kind`, optional `source_id`, optional JSON-serializable `meta` (`400` `meta_must_be_json`).
  - Reference-only: does not validate or mutate referenced stock, manufacturing, or finance rows. Returns serialized `JobEvent`.

- `POST /app/jobs/{job_id}/status`
  - Transition a job's `status` (`draft|active|blocked|ready|done|cancelled`; `400` `invalid_job_status`) and append `job.status_changed` with `meta` (`previous_status`, `status`).
  - Requires mode-appropriate session auth, `jobs.write`, `require_writes`, and `require_owner_commit`.
  - Sets `closed_at` when entering `done` or `cancelled`, clears `closed_at` when reopened to a non-closed status, and never mutates stock, manufacturing, or cash state. When transitioning to `done`, triggers non-blocking evaluation of the one-time `first_job_completed` product-telemetry milestone.
  - Returns full job detail.

- `POST /app/jobs/{job_id}/invoice`
  - Create or reopen the active local `Invoice` for a job via `core/services/invoices.py::create_invoice_from_job`.
  - Requires mode-appropriate session auth, `jobs.write`, and `require_writes` (currently does not require `invoices.write` or `require_owner_commit`).
  - Optional request body: `due_date` (defaults to `job.due_date`), `tax_rate_percent` (`400` `tax_rate_percent_invalid` / `tax_rate_basis_points_invalid`), `notes`.
  - Fails with `404` `invoice_job_not_found` when the job does not exist, `400` `invoice_job_contact_required` when `job.contact_id` is null, or `400` `unit_price_cents_invalid` if a billable job line contains an invalid price.
  - Idempotency & concurrency: if a non-void invoice is already linked to `job_id`, returns that existing invoice (`200` with `lines[]`) rather than `409` (concurrent races are resolved via `ux_invoices_active_job`; manual `POST /app/invoices` and `PATCH /app/invoices/{id}` return `409` `invoice_job_active_exists`). Otherwise allocates `INV-<n>`, creates a `draft` invoice snapshotting non-`cancelled` `product`, `service`, and `fee` `JobLine`s (`note` and `cancelled` lines excluded; `taxable: true`; `job_line_id` populated), and returns invoice detail without writing a `JobEvent`. Later job edits do not mutate existing invoice lines.

### Invoices

- `GET /app/invoices` — Session auth + `invoices.read`. Optional query filters: `status` (`draft|issued|paid|void`; `400 invalid_invoice_status`), `contact_id`, `job_id`. Returns summary array ordered by `id DESC`.
- `POST /app/invoices` — Session auth + `invoices.write` + `require_writes`. Body: `{ contact_id, job_id?, due_date?, tax_rate_percent?, notes? }` (`400 invoice_contact_required`, `404 invoice_contact_not_found` / `invoice_job_not_found`, `400 tax_rate_percent_invalid` / `tax_rate_basis_points_invalid`). A `job_id` already linked to a non-void invoice returns `409` `{ error: "invoice_job_active_exists", message, invoice_id }`, enforced under concurrency by `ux_invoices_active_job`. Allocates `INV-<n>` and returns `draft` invoice detail with `lines[]`.
- `GET /app/invoices/{invoice_id}` — Session auth + `invoices.read` (`404 invoice_not_found`). Returns header, totals (`subtotal_cents`, `tax_cents`, `total_cents`, `tax_rate_percent`, `paid_cash_event_id`), and ordered `lines[]`.
- `GET /app/invoices/{invoice_id}/print` — Session auth + `invoices.read`. Returns escaped local `text/html` (`CAD` formatting) for browser print / save-to-PDF without PDF/email/payment side effects (`404` if invoice, contact, or linked job row is missing).
- `PATCH /app/invoices/{invoice_id}` — Session auth + `invoices.write` + `require_writes`. Draft-only (`400` `invoice_edit_forbidden_after_issue` / `invoice_edit_forbidden_after_paid` / `invoice_edit_forbidden_after_void`); updates `contact_id`, `job_id` (`409 invoice_job_active_exists` on active conflict), `due_date`, `tax_rate_percent`, `notes`, recalculates totals, and returns detail.
- `POST /app/invoices/{invoice_id}/lines`, `PATCH /app/invoices/{invoice_id}/lines/{line_id}`, `DELETE /app/invoices/{invoice_id}/lines/{line_id}` — Session auth + `invoices.write` + `require_writes` (draft-only). Billing records only; never mutate inventory. Line fields: `line_type` (`product|service|fee|note`; `400 invalid_invoice_line_type`), required `description`, `quantity_decimal` (`>= 0`; requires `uom` when set; `uom` without quantity fails with `400 uom_requires_quantity_decimal`), `uom`, finite non-negative `unit_price_cents` (`400 unit_price_cents_invalid`), `taxable` (default `true`), `sort_order` (default `0`), optional `item_id` (`404 invoice_item_not_found`), optional `job_line_id` (`404 invoice_job_line_not_found`). `note` lines clear `quantity_decimal`, `uom`, `unit_price_cents` to `null`, `taxable` to `false`, and `line_subtotal_cents` to `0`. `DELETE` returns `{ ok: true, deleted: <line_id> }`.
- `POST /app/invoices/{invoice_id}/issue` — Session auth + `invoices.write` + `require_writes`. Requires at least one line (`400 invoice_issue_requires_line`; forbidden after `paid`/`void`); body `{ issue_date? }`; sets `status="issued"`, recalculates totals, evaluates `first_invoice_issued` milestone, and returns detail.
- `POST /app/invoices/{invoice_id}/mark-paid` — Session auth + `invoices.write` + `require_writes`. Requires `issued` (or already `paid` idempotent return; `400 invoice_payment_requires_issue` on `draft`, `400 invoice_void_cannot_be_paid` on `void`); body `{ paid_at?, notes? }`; creates exactly one `CashEvent` (`kind="sale"`, `category="invoice"`, `source_kind="invoice"`, `source_id="invoice:<id>"`, `amount_cents=total_cents`), sets `status="paid"` + `paid_cash_event_id`, and returns detail.
- `POST /app/invoices/{invoice_id}/void` — Session auth + `invoices.write` + `require_writes`. Forbidden after `paid` (`400 invoice_paid_cannot_be_void`); sets `status="void"` + `voided_at` (releasing `ux_invoices_active_job`) and returns detail.

### Items, vendors, contacts, and recipes

- `GET /app/items`, `GET /app/items/{item_id}` — Session auth + `inventory.read`. `GET /app/items` excludes archived items unless `include_archived=true` and returns item rows with `dimension`, `uom`, `vendor_id`/`vendor`, `stock_on_hand_int`, `stock_on_hand_display`, and `fifo_unit_cost_*`. `GET /app/items/{item_id}` (`404`) remains readable when archived and adds `batches_summary`.
- `POST /app/items`, `PUT /app/items/{item_id}` — Session auth + `inventory.write` + `require_writes` + `require_owner_commit`. Metadata fields (`name`, `sku`, `dimension`, `uom`, `price`/`price_decimal`, `notes`, `vendor_id`, `location`, `item_type`/`type`, `is_product`; `POST` also supports UI fallback upsert by `id`). Stock starts at `0`; `qty` and `qty_stored` are rejected (`400 inventory_quantity_requires_stock_movement`); prices must be finite and `>= 0` (`400 item_price_invalid`).
- `DELETE /app/items/{item_id}` — Session auth + `inventory.write` + `require_writes` + `require_owner_commit`. Archives (`{ "archived": true }`) when `ItemMovement`, `CashEvent`, or `ManufacturingRun` rows exist; otherwise deletes dependent `ItemBatch` rows and hard-deletes the item (`{ "ok": true }`).
- `GET|POST /app/vendors`, `GET|PUT|DELETE /app/vendors/{id}`, `GET|POST /app/contacts`, `GET|PUT|DELETE /app/contacts/{id}` — Shared `vendors` table facade (`vendors` defaults `is_vendor=true`, `contacts` defaults `is_vendor=false`). Reads require session auth + `contacts.read` (filters: `q`, `role`, `role_in`, `is_vendor`, `is_org`, `organization_id`). Writes require session auth + `contacts.write` + `require_write_access` + `require_owner_commit` (`POST` returns `201`; `DELETE` supports `cascade_children=true` on organizations and returns `204 No Content`).
  - Create requires `name`. Partial PUT accepts the same fields, all optional: `name`, `contact`, `role`, `is_vendor`, `is_org`, `organization_id`, `meta`. A contact object becomes trimmed email and phone joined by ` | `. Reads and successful saves return these fields plus `id` and `created_at` (array for list). Missing detail, update or delete targets return 404.
- `GET /app/recipes`, `GET /app/recipes/{rid}` — Session auth + `recipes.read`. List returns summaries (`id`, `name`, `code`, `output_item_id`, `quantity_decimal`, `uom`, `archived`, `notes`); detail (`404`) adds `items[]` (`quantity_decimal`, `uom`, `optional`, `sort`, `item`) and `output_item`.
- `POST /app/recipes`, `PUT /app/recipes/{rid}`, `DELETE /app/recipes/{recipe_id}` — Session auth + `recipes.write` + `require_writes` + `require_owner_commit` (writes `recipes.jsonl`; `POST /app/recipes` evaluates `first_recipe_created`). Create/update reject legacy quantity keys (`400 legacy_quantity_keys_forbidden`) and require positive `quantity_decimal` + `uom` at top level and in `items[]`. `DELETE` nulls `ManufacturingRun.recipe_id`, deletes `RecipeItem` rows and `Recipe`, and returns `{ ok: true, deleted: <recipe_id> }`.

### Canonical stock, ledger, and manufacturing

- `POST /app/purchase` — Session auth + `inventory.write` + `require_writes`. Rejects legacy quantity keys; body `{ item_id, quantity_decimal, uom, unit_cost_cents (>= 0), source_id?, category?, notes?, created_at? }`. Creates FIFO `ItemBatch`, `ItemMovement` and `CashEvent` (`kind="expense"`, `source_kind="purchase"`) in one database transaction; returns `{ ok: true, source_id, batch_ids, cash_event_ids }`.
- `POST /app/stock/in` — Session auth + `inventory.write` + `require_writes`. Rejects legacy quantity keys; body `{ item_id, quantity_decimal, uom, unit_cost_cents? (default 0, >= 0), source_id? }`. Stock-in only (no `CashEvent`); evaluates `first_stock_recorded`; returns `{ ok: true, batch_id }`.
- `POST /app/stock/out` — Session auth + `inventory.write` + `require_writes`. Rejects legacy quantity keys; body `{ item_id, quantity_decimal, uom, reason (default "sold", "sold"|"loss"|"theft"|"other"), note?, record_cash_event=true, sell_unit_price_cents? (>= 0) }`. Consumes FIFO (`400 { shortages }` on shortage); when `reason="sold"` and `record_cash_event=true` (count items only; `400 sold_cash_event_count_only`), records correlated sale `CashEvent`; returns `{ ok: true, lines }`.
- `GET /app/ledger/history` — Session auth + `inventory.read`. Query: `item_id?`, `limit=100`, `include_base=false`. Returns `{ movements: [{ id, item_id, batch_id, quantity_decimal, uom, unit_cost_cents, source_kind, source_id, is_oversold, created_at }] }`, adding `qty_change` only when `include_base=true` or `BUS_DEV=1`.
- `POST /app/manufacture` — Session auth + `manufacturing.run` + `require_writes` + `require_owner_commit`. Rejects legacy quantity keys and list payloads; requires `quantity_decimal`, `uom`, and either `recipe_id` (non-archived) or ad-hoc `output_item_id` + `components[]`. Shortages persist a failed `ManufacturingRun` and return `400` `{ error: "insufficient_stock", message, shortages, run_id }`. Success executes atomically, appends `manufacturing.jsonl`, evaluates `first_manufacturing_run_completed`, and returns `{ ok: true, status: "completed", run_id, output_unit_cost_cents }`.

### Canonical finance, CSV export, and app event feed

- `POST /app/finance/expense` — Session auth + `finance.write` + `require_writes`. Body: `{ amount_cents (> 0), category?, notes?, created_at? }`. Writes negative `CashEvent` (`kind="expense"`, `source_kind="expense"`), evaluates `first_finance_entry_recorded`, and returns `{ ok: true, id }`.
- `POST /app/finance/refund` — Session auth + `finance.write` + `require_writes`. Rejects legacy quantity keys; body `{ item_id, refund_amount_cents (> 0), quantity_decimal, uom, restock_inventory, related_source_id?, restock_unit_cost_cents?, category?, notes?, created_at? }` (`400 restock_unit_cost_required_without_related_source_id` when restocking without either a related source or an explicit unit cost. A supplied source must match outgoing movements for the item or restocking fails with `400 related_source_id_not_found_for_item`. Matching movements determine weighted unit cost). Atomically records negative refund `CashEvent` and optional restock batch/movement, evaluates `first_finance_entry_recorded`, and returns a generated `source_id` in `{ ok: true, source_id }`.
- `GET /app/finance/profit` — Session auth + `finance.read`. Required query `from=YYYY-MM-DD`, `to=YYYY-MM-DD` (`400` on invalid format or orphaned movement item). Returns `{ gross_sales_cents, returns_cents, net_sales_cents, cogs_cents, gross_profit_cents, from, to }`.
- `GET /app/finance/summary` — Session auth + `finance.read`. Required query `from=YYYY-MM-DD`, `to=YYYY-MM-DD` (`400` `invalid_date_format` / `invalid_date_range`). Returns `{ gross_sales_cents, returns_cents, net_sales_cents, cogs_cents, gross_profit_cents, expenses_cents, net_profit_cents, runs_count, units_produced, units_sold, from, to }`.
- `GET /app/finance/transactions` — Session auth + `finance.read`. Required query `from=YYYY-MM-DD`, `to=YYYY-MM-DD`, optional `limit` (`1..500`, default `100`). Returns `{ from, to, limit, count, transactions }`; supported transaction `kind` values are `sale`, `refund`, `expense`, `purchase`, `manufacturing_run`, and `purchase_inferred`.
- `GET /app/finance/export.csv` — Session, `require_token_ctx` and `finance.read`. Read-only, no write gate.
  - Optional `profile` defaults to `generic`, the only accepted value. Profile validation runs first. HTTP 400 returns `{"detail":{"error":"unsupported_export_profile","profile":<value>}}` for other values.
  - Optional `from` and `to` use `YYYY-MM-DD`. Missing or empty bounds are open. Both queries filter stored `created_at` from midnight through, but excluding, midnight after the last day. Invalid dates or reversed bounds return HTTP 400 `{"detail":{"error":"invalid_date"}}`.
  - HTTP 200 streams `text/csv` with LF terminators and `Content-Disposition: attachment; filename="BUS-Core-Finance-Export-generic-{from}-to-{to}.csv"`. Each absent bound becomes `all`. Even empty results include this header in order:
    `date,bus_event_id,kind,source_kind,source_id,description,amount_cents,amount,currency,category,suggested_account,item_id,item_name,quantity_decimal,uom,unit_amount_cents,notes`.
  - Every row uses `CAD` without conversion or currency selection. `amount` renders signed cents divided by 100 with two decimal places. All matching cash events come first (purchase expenses display as `purchase`). Then come `purchase_inferred` rows for positive purchase movements joined to items with no source ID or no matching purchase expense by source ID across all dates. Each group sorts by `created_at`, then ID, ascending.
- `GET /app/logs` — Session auth + `logs.read` (dual-mounted with unique `operation_id`s `list_app_logs` / `list_public_app_logs`). Query: `limit` (`10..1000`, default `200`), optional `cursor_id`, optional `item_id`. Returns inventory movement feed `{ events, next_cursor_id }` (distinct from text log tail `GET /logs`).

## 3. Quantity and Response Semantics Locked by Current Runtime

- Canonical input quantity fields are `quantity_decimal` and `uom`.
- Legacy quantity keys (`qty`, `qty_base`, `quantity_int`, `quantity`, `output_qty`, `qty_required`, `raw_qty`) are rejected with `400` (`legacy_quantity_keys_forbidden`) on canonical stock, purchase, manufacture, recipe, job-line (`POST /app/jobs/{job_id}/lines`, `PATCH /app/jobs/{job_id}/lines/{line_id}`), and finance refund payloads.
- Quantity validation is server-side against the authority item's dimension (`404 item_not_found` when missing; `400` on invalid quantity/unit or shortage).
- Returned human quantities are exact (`SOT.md` §4, Read-Back Authority): recipe `quantity_decimal`, item `stock_on_hand_display.value`, ledger history `quantity_decimal` and job-derived invoice line `quantity_decimal` are never rounded and never use exponent form. Clients MUST NOT assume a fixed number of decimal places. `stock_on_hand_display.value` keeps at least two decimals; the others strip trailing zeros.
- `GET /app/ledger/history` exposes human `quantity_decimal` + `uom` and hides `qty_change` unless `include_base=true` or `BUS_DEV=1`. `/app/jobs/{job_id}` and `/app/jobs/{job_id}/lines*` currently serialize stored `qty_base` and `display_uom` without derived `quantity_decimal`.

## 4. Supported Operational Protected Surface

All routes below require mode-appropriate session auth (`session_guard` + `require_token_ctx`):

- **Settings, capabilities, and transparency:**
  - `settings.read`: `GET /settings/reader`, `GET /policy`, `GET /capabilities`, `GET /transparency.report` (policy/path/capability report; `enabled_plugins` is always empty; `telemetry` is `on`, `off` or `unavailable` from effective consent and says nothing about delivery, see `SOT.md` §10).
  - `settings.manage` + `require_writes`: `POST /settings/reader` (enforces fail-closed `local_roots` denylist), `POST /policy`.
- **Plans, transforms, local-root inspection, and runtime control:**
  - `system.admin` (read): `GET /plans`, `GET /plans/{plan_id}`, `GET /local/available_drives`, `GET /local/validate_path` (`?path=...`, confined to allowed `local_roots`).
  - `system.admin` + `require_writes`: `POST /plans`, `POST /plans/{plan_id}/preview`, `POST /plans/{plan_id}/commit` (**also enforces `require_owner_commit`**; resolves paths under `local_roots` and rejects `HARDLINK`), `POST /plans/{plan_id}/export`, `POST /execTransform`, `POST /policy.simulate`, `POST /nodes.manifest.sync`, `POST /open/local` (`local:` RID required), `POST /server/restart`.
  - `logs.read`: `GET /logs` (last 200 lines of runtime text log).
- **Reader and organizer (deferred route-local permission vocabulary — `require_token_ctx` without `require_permission`):**
  - `require_token_ctx` only: `POST /reader/local/resolve_ids`, `POST /reader/local/resolve_paths`, `POST /organizer/duplicates/plan`, `POST /organizer/rename/plan` (see Section 6 regarding organizer write-gate omission).

## 5. Secondary, Legacy, Stubbed, and Dev-Only Routes

- **Compatibility wrappers emitting `X-BUS-Deprecation`:** Session required. Movement reads require `inventory.read`. Stock and purchase writes require `inventory.write` and `require_writes`. Manufacturing requires `manufacturing.run`, `require_writes` and `require_owner_commit`.
  - `POST /app/manufacturing/run` → `X-BUS-Deprecation: /app/manufacture`
  - `POST /app/ledger/purchase` → `X-BUS-Deprecation: /app/purchase`
  - `POST /app/ledger/stock/out` → `X-BUS-Deprecation: /app/stock/out`
  - `POST /app/ledger/stock_in`, `POST /app/stock_in` → `X-BUS-Deprecation: /app/stock/in`
  - `GET /app/movements`, `GET /app/ledger/movements` → `X-BUS-Deprecation: /app/ledger/history`
- **Dual-mounted legacy ledger routes (currently omit `X-BUS-Deprecation`):**
  - `GET /app/valuation` and `GET /app/ledger/valuation` (`inventory.read`; legacy non-canonical valuation).
  - `POST /app/consume` and `POST /app/ledger/consume` (`inventory.write` + `require_writes`; legacy base-int stock-out).
  - `POST /app/adjust` and `POST /app/ledger/adjust` (`inventory.write` + `require_writes`; legacy base-int adjustment).
- **Other legacy / secondary routes:**
  - `POST /app/inventory/run` (`inventory.write` + `require_writes`; legacy direct `items.qty_stored` float-delta SQL path bypassing `ItemBatch`/`ItemMovement`).
  - `GET /app/manufacturing/runs`, `GET /app/manufacturing/history` (`manufacturing.read`; journal-backed recent runs over `days=1..365`).
  - `GET /app/ledger/health` (`inventory.read`; secondary `items.qty_stored` column check).
- **Mounted stubs:** `GET /app/transactions/summary` and `GET /app/transactions` (`session_guard` only; return `{ stub: true, ... }` placeholder payloads).
- **Dev-only routes (session required when enabled, `404` when disabled at the dev check. Outside `/dev/*`, session or permission rejection can occur first):** `GET /health/detailed`, `GET /dev/paths`, `GET /dev/journal/info`, `GET /dev/ping_plugin`, `GET /dev/writes`, `POST /dev/writes` (stub returning `404`), `GET /dev/db/where`, and `GET /app/ledger/debug/db` (`inventory.read`). *(Unmounted helper files `core/api/routes/dev_dbinfo.py` and `core/dev/db_where.py` are not registered on the FastAPI app.)*
- **Removed in internal revision 1.4.4.43:** `POST /catalog/open`, `POST /catalog/next`, `POST /catalog/close`, `GET /index/state`, `POST /index/state` and `GET /index/status` are no longer registered, for direct API callers too. No replacement exists. The background indexer behind the index routes is gone.
- **Removed in internal revision 1.4.4.45:** `GET /drive/available_drives`; `GET`, `POST` and `DELETE /settings/google`; and `/oauth/google/start`, `/callback`, `/revoke` and `/status` are no longer registered. No replacement exists, so the application cannot delete or revoke Google values saved by an earlier version. `GET /capabilities` keeps its schema and no longer lists `auth.google.oauth` or `drive.files.read`; `/transparency.report` follows it.
- **Removed in internal revision 1.4.4.47:** `GET /plugins`; `POST /plugins/{service_id}/read` and `/plugins/{pid}/enable`; `POST /probe`; and `GET /ui/plugins/{plugin_id}` with its asset path. Startup no longer discovers or loads plugins. `/capabilities` and `/transparency.report` keep their shapes.

## 6. Unresolved Contract Discrepancies

- **Transaction boundaries** (`SOT.md` §6): `core/services/stock_mutation.py` can append inventory journal entries before database commit. A journal line alone cannot prove a purchase or restock committed. In `core/services/invoices.py`, sequential payment retries and concurrent submissions differ. Unique constraints protect payment identity, but competing calls can fail instead of both returning success. Review journal timing and invoice concurrency independently.

- **Legacy dual-mounted routes & valuation math (`SOT.md` §5, §7, §12 vs. `core/api/routes/ledger_api.py` & `core/api/http.py`):** Dual-mounted `/app/ledger/{valuation,consume,adjust}` and `/app/{valuation,consume,adjust}` omit `X-BUS-Deprecation` headers; `/app/valuation` multiplies base `ItemBatch.qty_remaining` directly by human-unit `unit_cost_cents`; and legacy `POST /app/inventory/run` mutates `items.qty_stored` directly with float deltas without `ItemBatch`/`ItemMovement` rows. None are canonical surfaces.
- **Deferred operational guards (`SOT.md` §7, §10 vs. `core/organizer/api.py`, `core/reader/api.py`, `core/api/http.py`):** Reader and organizer routes carry `require_token_ctx` without `require_permission(...)`, and `POST /organizer/duplicates/plan` + `POST /organizer/rename/plan` persist plans (and create `Quarantine/Duplicates` directories) without `require_writes`, allowing claimed `viewer` or read-only sessions to invoke them.
- **Registration order** (`core/api/http.py`): the `/ui` static mount precedes the explicit handler for `GET /ui/index.html`. Expect static lookup to take precedence. Do not depend on a 307 from the index. Verify dispatch separately before changing mount order. Duplicate `GET /` and `GET /app/logs` registrations can obscure handler selection.
- **Export boundary** (`core/services/finance_export.py`): adding a day to `to=9999-12-31` overflows outside the invalid-date handler. Verify and correct separately before relying on a controlled client error at that limit.
- **Backup migration:** Raw `/app/backup` and `/app.db` routes do not exist. Use `POST /app/db/export`.
- **Jobs contract drift (`SOT.md` §9):** Jobs `estimated_value_cents` (sum of `unit_price_cents` without quantity multiplication or `cancelled`/`note` exclusion), `JobLine` read responses (`qty_base` without `quantity_decimal`), and `POST /app/jobs/{job_id}/invoice` (`jobs.write` without `invoices.write` or `require_owner_commit`) reflect current implementation pending separate owner-approved behavior bundles.
