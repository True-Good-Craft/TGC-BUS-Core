# TGC BUS Core — Unified Source of Truth

**Version:** v1.4.4 **Updated:** 2026-12-28 **Status:** Stable **Authority:** `core/version.py` is the version authority. If this document, code, tests, or operator documentation disagree, stop and report the drift; do not silently choose an authority or rewrite intent. Conformance requires an owner-approved synchronized change bundle.

---

## 1. Identity & Purpose

* **Company:** True Good Craft (TGC).
* **Product:** TGC BUS Core (Business Utility System).
* **Audience:** Small manufacturers, production shops, makers, and practical operators who need dependable control of inventory, recipes/BOMs, manufacturing, jobs, invoices, costs, and operating records.
* **Constitutional doctrine:** BUS Core Self-Managed is the sovereign customer-operated system of record. It MUST remain fully usable on local or self-hosted infrastructure without a subscription or forced cloud dependency. TGC Managed BUS is the optional commercial operating model in which True Good Craft hosts and manages an isolated BUS deployment for the customer.
* **Trust posture:** Predictability, stability, operator safety, and long-term reliability are first-order product requirements. Feature growth does not outrank trust preservation.
* **Authority boundary:** Core owns the canonical business logic, durable data model, and operator-safe base workflows. Hosting, authentication, backups, monitoring, migration, integrations, and bounded support may be added around Core for a managed deployment, but MUST NOT supersede Core or create a divergent product fork.
* **Invoice authority:** Core owns local invoice truth. At most one non-void invoice may link to a job; the database partial unique index is the concurrency authority and create-from-job reopens the existing active invoice. Note lines are non-financial, with null quantity/price, non-taxable state, and zero subtotal. Invoice lines are billing records only and MUST NOT become inventory mutation authority. Invoice payment truth is exactly one local `CashEvent` with `kind="sale"`, `category="invoice"`, `source_kind="invoice"`, and `source_id="invoice:{id}"`. Pro-owned sending, payment links, portals, sync, recurring billing, reminders, and automation remain outside Core.
* **Inventory and price authority:** Item metadata creation starts stock at zero and metadata routes MUST NOT assign `qty` or `qty_stored`; every quantity change flows through canonical batch, movement, and journal mutation services. Item, job-line, invoice-line, purchase, and sale prices MUST be finite and non-negative before any durable or journal mutation. Zero price remains valid.
* **Theme authority:** Core UI theme variants are presentation-only state. The active selector is the existing Settings theme dropdown, the selected variant is stored in browser `localStorage` key `bus.ui.themeVariant`, and CSS variables own the visual authority. Theme state MUST NOT become backend config, auth, business, inventory, finance, or release-update authority.
* **Product framing:** Core is the product and trust anchor, not a crippled free tier. The system must remain complete and useful on its own. The canonical offer is: run BUS Core yourself for free, or have True Good Craft host and manage it for you.

### Approved transition direction

* Manufacturing operations software for small shops is the primary product position.
* BUS Core Self-Managed is free, open-source, local or self-hosted, customer-operated, portable, and requires no subscription.
* TGC Managed BUS is an optional paid, manually provisioned service for isolated hosting, browser access, authentication, updates, backups, monitoring, recovery, and bounded support. Its canonical public intake is `https://buscore.ca/managed-bus-inquiry`.
* Managed BUS is not represented as a generally available production service until a working intake and credible single-customer deployment baseline exist.
* Absolute "no telemetry" claims are retired. BUS Core includes an optional, disclosed, fail-open Lighthouse schema-1.0 product-telemetry client that emits no persistent installation identifier and prohibits all business content; full consent, payload, queue/retry, acknowledgement, diagnostic, and drift rules are governed in Section 10 (`Telemetry & Analytics Operations Contract`).

---

## 2. Architecture & Deployment

### Technical Stack

* **Backend:** Python / FastAPI using a factory callable (`core.api.http:create_app`). Tested versions are Python 3.11 for native Windows and release builds, and Python 3.12 for Linux CI and Docker. Other versions are unverified; the runtime entry and source helpers add no interpreter version gate.
* **Database:** SQLite via SQLAlchemy ORM.
* **UI:** Single-page application (SPA) shell (`core/ui/shell.html`) with modular JS cards, auth bootstrap/login/claim flow, and a permission-aware `#/security` management route for users, sessions, and audit.
* **Server:** Uvicorn at `127.0.0.1:8765` (native local) or `0.0.0.0:8765` inside the Docker container, with default Docker Compose host publishing restricted to `127.0.0.1:8765:8765`. Browser CORS defaults are loopback-only (`http://127.0.0.1:8765`, `http://localhost:8765`); wildcard CORS is not part of the supported default runtime.

### Deployment Modes

* **Native Windows:** Uses `%LOCALAPPDATA%\BUSCore\` for DB, config, and journals. Launch via `launcher.py` (or the thin wrapper `Run Core.bat`). Canonical browser-open entry URL is `/ui/shell.html` with no hash fragment (`launcher.py`, `scripts/up.ps1`, and `scripts/up.sh` must not pre-seed `#/home` or any route hash, while manual deep links with hashes remain supported). The native Windows notification-area tray uses `core/runtime/windows_tray.py` and `pywin32` with `core/ui/Logo.ico` (falling back to the shared Windows icon with a warning if icon load fails; Docker and source development mode do not initialize a tray). Double-click opens the dashboard; the tray menu provides `Open Dashboard`, `Show Console`, and `Quit BUS Core`; Explorer restart restores the icon; quit requests server shutdown before forcing exit after a bounded wait.
* **Docker publication:** Pull requests build only. A push to main does not publish. For a public release or an explicitly approved interim build, the owner manually dispatches `publish-image.yml` on main. Set the repository Actions variable `BUS_CORE_DOCKER_PUBLISHER` to the owner's GitHub login. Both the original and rerun actors must match. GHCR receives `latest` and the commit SHA. `latest` means the last intentionally published Docker build and can lag main. Windows publication is independent.
* **Docker:** Uses `python:3.12-slim`. Persistence via volume mounted at `/data` (e.g., `BUS_DB=/data/app.db`). Runs as non-root `appuser`. Docker Compose is loopback-only by default and must not publish BUS Core to LAN/public interfaces without explicit operator action and stronger access controls.
* **Docker build context:** Keep local data, backups, private keys, development environments and test workspaces out of the build context. Maintain `.dockerignore` alongside new generated paths. Preserve the tracked application and configuration inputs.
* **Dev/smoke helper:** `scripts/launch.ps1` runs the same `core.api.http:create_app` factory for scripted local checks only; it is not the supported native app entry.
* **Prepared Windows source environment:** The operator creates the repository `.venv` and installs the hash-locked Windows requirements into it, and repeats that install after lock changes. `scripts/launch.ps1` and `scripts/smoke_isolated.ps1` (and so `run-smoke.bat`) MUST NOT create an environment or install packages. Each checks, before creating state, probing a port or starting the server, that its interpreter exists and imports `fastapi` and `uvicorn`, and otherwise exits nonzero with setup guidance. Smoke uses `.venv` unless `-PythonPath` names another interpreter. The check does not detect a stale or partial environment. Build and release gates keep their explicit hash-locked installs.
* **Development database:** For development, `scripts\launch.ps1` uses the first available database path in this order: `-DbPath`, `BUS_DB`, then `data\app.db`. Relative paths resolve from the repository root. Use only development databases for overrides. The helper restores the caller’s BUS_DB on exit. `-Smoke` is retired: the switch stays declared, and the helper exits 1 with guidance before any side effect, whatever else is passed. For isolated source smoke use `scripts/smoke_isolated.ps1`, which runs against a temporary database; `-DbPath`, `-Reload` and `-Quiet` do not carry over to it.

### Startup schema upgrade

* `startup_migrations()` in `core/api/http.py` is the only automatic schema upgrade path. It creates missing tables and then applies additive column and index patches. There is no separate migration runner, and no script has to be run by hand.
* A database without `items.is_archived` (created before 0.12.0) gains it as `BOOLEAN NOT NULL DEFAULT '0'`, the model's definition. Existing rows are not archived, and a database that already has the column keeps its values.
* This sets no supported-version floor. Databases that still use `items.qty` and `items.unit` are not converted.
* `core/appdb/ensure.py` is a hand-run development helper that startup does not call. It is held pending review of its other column additions.

---

## 3. Version Authority & Governance

### Canonical Version Fields

* **Canonical source:** `core/version.py` is the sole authority for `VERSION` and `INTERNAL_VERSION`.
* **`VERSION`:** Canonical public/release/runtime version and MUST remain strict SemVer `X.Y.Z`.
* **`INTERNAL_VERSION`:** Internal working revision and MUST use `X.Y.Z.R`, where `X.Y.Z` equals `VERSION`.
* **Initialization rule:** Each new public `VERSION` `X.Y.Z` starts `INTERNAL_VERSION` at `X.Y.Z.0`, and later internal revisions advance with the same prefix. This sets the starting value only. A comparison that spans several commits need not end at `.0`.

### Public Version Mirrors

These follow `VERSION` and are not a second authority:

* `pyproject.toml` `[project].version`, the `SOT.md` header version (`vX.Y.Z`), and the Windows `FileVersion` and `ProductVersion` strings in `scripts/_win_version_info.txt` MUST equal `VERSION`. `scripts/validate_version_governance.py` checks them.
* The `app.css` and `app.js` cache tokens in `core/ui/shell.html` (`?v=buscore-X.Y.Z`) track `VERSION`. `tests/test_ui_router_security.py` checks them.
* Windows `filevers` and `prodvers` are `(X,Y,Z,0)`. The final zero is independent of the internal revision. `tests/test_sync_version.py` checks them against the repository.
* FastAPI consumes `VERSION` directly.
* `scripts/_win_version_info.txt` is the tracked mirror and a Windows build MUST NOT rewrite it. `scripts/build_core.ps1` generates a build-only copy, with the build year, under `build/version-info/` and names it to `BUS-Core.spec` through `BUSCORE_VERSION_FILE` for the PyInstaller call only. A direct spec build reads the tracked file. A named file that is missing is an error.
* `scripts/sync_version.py` covers the eight mirror values above. It reads `VERSION` without importing it. `check` and `preview` write nothing. `apply` rewrites only stale values, never `core/version.py`, the SOT date or other prose, and it does not choose or approve a `VERSION`. It requires three numbers from 0 to 65535 without leading zeros, which is stricter than the validator, and writes nothing if any value is missing, repeated or malformed. If a write fails, it restores replaced files that have not changed since and reports any that need review. Do not run `apply` during a Windows build.

### Authority Rules

* Only the owner may intentionally bump `VERSION`.
* Agents MUST NOT bump `VERSION` without explicit owner instruction.
* Owner approval for a `VERSION` change is policy. No automated guard compares `VERSION` with a baseline or checks who changed it.
* Agents MAY bump only `INTERNAL_VERSION`, and MUST do so on meaningful repo changes. The one exception is the pin-only update defined under Repository Governance and Operations Authority below.
* Meaningful agent changes MUST also update `CHANGELOG.md`, this SOT when behavior/contracts/authority change, and any governance docs affected by version-policy changes.

### Repository Governance and Operations Authority

* Root `AGENTS.md` is the mandatory repository work-control entry point. Its task-specific reading policy (repository `AGENTS.md` section 2) selects relevant sections without changing authority or approval scope. It defines approval gates, drift-stop behavior, cross-service boundaries, and required reporting.
* Root `OPERATIONS.md` is the canonical repeatable diagnostic procedure subordinate to this SOT. Analytics or Lighthouse diagnosis MUST use its access levels, side-effect classifications, signal separation, `ACCESS_BLOCKED` procedure, and evidence report format.
* Repository inspection does not authorize local AppData reads, runtime launch, loopback HTTP calls, outbound probes, tests, builds, commits, pushes, publication, deployment, or secret access. Those actions require explicit scope.
* A friendly label such as "health," "status," "check," or HTTP `GET` does not establish zero mutation. Diagnostic actions MUST be classified from implementation effects before use.

### Repository Lifecycle Authority

* Keep `main` as the only permanent branch. Use short-lived branches for scoped work. Keep automatic head-branch deletion off.
* Obtain separate owner authorization for branch or worktree housekeeping, pull request disposition and publication. Identify the affected refs or request and reviewed commit IDs. A changed tip requires renewed review. A merge that publishes wiki content also requires publication approval.
* Immediately before acting, check live GitHub refs, protections, open requests and the current default branch. Check local tips and all worktrees. Hold if evidence is missing, stale or ambiguous. Remote-tracking refs alone are insufficient.
* Never delete a default, protected or checked-out branch, or a branch used as the head or base of an open request. Require the exact tip to be an ancestor of current main or, after a squash or rebase, the recorded head of a pull request merged into main with equivalent work verified. Preserve unique work.
* Record names and full commit IDs before cleanup. Use an explicit lease on the verified remote tip. Delete local branches with `git branch -d` from up-to-date main. Stop on refusal. Force operations and pruning require separate explicit approval. Confirm missing worktrees are permanently gone before pruning.
* Flag inactive unmerged branches and open requests at 30 days and request owner disposition at 90 days. Age never authorizes deletion or closure. Preserve request history, link replacements when closing superseded work and manage dependency branches through their requests. Preserve existing tags and published releases. Never move or recreate published tags.

### Security hardening traceability (RID boundary token)

* RID/root-signature path token handling is treated as boundary-adjacent integrity logic because it participates in allowed-root path resolution used by runtime commit flows.
* RID compatibility posture is old-read/new-write: valid legacy `local:<sig10>:<payload>` values remain accepted for compatibility, while new RID generation emits hardened `local:v2:<sig32>:<payload>` values.
* RID parsing/resolution MUST be strict and fail-closed (malformed grammar, bad prefix/version, bad signature shape, invalid payload decoding, root mismatch, traversal/escape, ambiguous root match).
* When RID fields are present in plan actions (`src_id`, `dst_parent_id`), invalid RID values MUST NOT silently downgrade into unsafe raw-path fallback for that field.
* Security hardening that changes boundary behavior must be mirrored into `CHANGELOG.md`, `SOT.md`, and affected governance/security docs to prevent policy drift.
* Current hardening posture also treats sandbox command construction, admin preview DOM rendering, and import/local path resolution as boundary-sensitive surfaces: sandbox subprocess argv must remain BUS Core-owned and fixed, untrusted preview metadata must render as text, backup uploads must validate the `BUSCDBK\0` encrypted container header in memory before staging to `EXPORTS_DIR`, `local_roots` must validate native components and resolved destinations, exclude OS/startup/runtime/repository/dot-config directories, and plan/import/local filesystem paths must resolve through `resolve_path_under_roots` before use (`HARDLINK` plan actions remain disabled). Claimed-mode user/permission and `localStorage` auth boundaries are governed in Section 10.
* `scripts/validate_change_trace.py` is the hard traceability guard: if code/control surfaces change, both `CHANGELOG.md` and `core/version.py` MUST be in the same diff, and `INTERNAL_VERSION` MUST be bumped for meaningful repo changes. For a covered change the guard requires a strictly greater `INTERNAL_VERSION` than the baseline, comparing the four parts as integers across the whole diff; gaps are allowed, and a revert advances the revision. Local mode compares `HEAD` with the final working-tree contents, including untracked files. `--base-ref` compares the merge base of that ref and `HEAD` with the committed `HEAD`. A moved file counts at both paths. A missing, malformed, duplicate or unreadable revision fails, including a baseline without one, which needs an explicit owner exception. A checkout with no changes and no base ref passes without comparing any history. Paths the guard does not cover do not waive the bump rule above.
* **Pin-only update exception (owner-approved):** A comparison that is a pure pin update needs no `CHANGELOG.md` entry and no `INTERNAL_VERSION` advance. It uses the same comparison endpoints as above, and every changed path MUST be an in-place modification of a regular file among `.github/workflows/ci.yml`, `.github/workflows/governance-guard.yml` and `pyproject.toml`; any other, added, deleted, renamed, mode-changed or untracked path removes the exception. In the two workflows the line count is unchanged and every changed line is a job-step `uses:` pin with the same indentation, action path and comment spacing, a different full 40-hex commit SHA, and a higher `# vX[.Y[.Z]]` comment with the same precision and major version. In `pyproject.toml` only the single-line `[build-system] requires` array may change: exact `==` pins advance within the same major, with names, operators, order, layout and every other field unchanged (this check needs Python 3.11 or later). Everything else, including other workflows, mixed changes and YAML or TOML the guard cannot read unambiguously, follows the normal rules. The decision uses file content only, never the author or branch. A version comment does not authenticate its SHA, so review of the pin remains required. Version-file validity checks and all other verification are unaffected.
* `.github/workflows/security-audit.yml` is the canonical security-tooling workflow. It runs a single Bandit scan through `scripts/check_bandit.py` against `core`, `tgc`, `scripts`, `fuzz`, and `launcher.py`; Medium/High findings fail CI while Low findings remain visible advisory output. Missing, inconsistent or incomplete scan reports fail the job. Hash-locked Linux/Windows runtime, test, and fuzz dependency audits are blocking.
* Windows and Linux CI must stop the shared dependency installation step on the first failed command, including either hash-locked install. A subsequent successful pip check cannot override an installation failure.
* `scripts/refresh_locks.py` is the refresh procedure for the five hash-locked requirement files. `check` is offline and needs no uv. `preview` and `apply` need uv 0.11.33 and the package index, so each needs explicit approval. All five resolve against one cutoff and are validated together before any is written. `apply` rolls back caught replacement failures but is not crash-atomic. `check` does not prove that hashes match the index or that the transitive set is complete. A refresh is verified by native installs on both platforms, is never a pin-only update, and records its actual cutoff in `CHANGELOG.md`. Commands: `docs/dependency-management.md`.

### Risk-based verification authority

* `docs/TESTING_POLICY.md` is the local test-selection authority after execution scope is approved under `AGENTS.md`; it grants no independent authority to run tests, launch runtime, use the network, build, sign, or publish. Verification is proportional to change risk, with T0 documentation, T1 localized, T2 cross-component, and T3 critical/release levels.
* Critical migration, auth/permission, inventory/finance authority, backup/restore, update trust, filesystem/security boundary, dependency, CI/governance/security/release workflow, and public-version changes are T3 regardless of diff size.
* Full pytest, isolated source smoke, frozen-executable launch smoke, signing, and ZIP verification remain mandatory release evidence aggregated by the approved `scripts/release-check.ps1 -Release` gate, but they are not routine per-edit requirements.
* The isolated source smoke and frozen-executable smoke are intentionally separate because they prove out-of-process business-flow behavior and packaged-runtime startup respectively; in-process `pytest.mark.smoke` workflows remain part of pytest and cannot substitute for either release smoke gate.
* Test categories (`unit`, `api`, `integration`, `smoke`) remain advisory after classification. Affected behavior, risk level and focused path ownership govern local selection. CI and release gates remain unchanged.

### Release and Update Boundary

* Strict SemVer consumers MUST continue reading `VERSION` only; `INTERNAL_VERSION` is excluded from release tags, manifest generation, `latest.version`, update-check comparison logic, and all strict SemVer validation paths.
* `scripts/validate_version_governance.py` machine-checks the version mirrors, the `INTERNAL_VERSION` format and its `VERSION` prefix, and `.github/workflows/governance-guard.yml` runs both governance validators on `push`, `pull_request`, and `workflow_dispatch`.
* Release-triggered publication requires the release tag to equal `v{VERSION}` and resolve to the current default-branch commit, with manifest `latest.version` read from `core/version.py::VERSION`; `.github/workflows/release-mirror.yml` machine-checks both conditions before publishing manifest metadata. An explicitly owner-approved manual `workflow_dispatch` is a historical-backfill exception: it runs current default-branch tooling, accepts canonical input `release_tag` or deprecated compatibility input `tag`, requires strict `vX.Y.Z`, derives mirrored `latest.version` and asset identity from that validated tag without changing the current checkout's `VERSION`, and intentionally skips the release-trigger tag/`VERSION` and tag-target checks.
* Canonical public release artifact naming MUST be `BUS-Core-<VERSION>.zip`; manifest download URLs MUST be absolute Lighthouse URLs in the form `https://lighthouse.buscore.ca/releases/BUS-Core-<VERSION>.zip`.
* Release `v1.2.0` is superseded by `v1.2.1` because the published Windows artifact was unsigned. The `v1.2.1` Windows EXE MUST be Authenticode-signed before upload/publication, and the update path MUST continue rejecting unsigned artifacts.
* Current release automation publishes the `stable` manifest lane only (`updates.channel` exists in Core config, but no workflow currently publishes multi-channel manifests). Current and future manifests MUST preserve backward compatibility for deployed Core clients by keeping top-level `latest.version` and `latest.download.url`; additive metadata, a `channels` map (`channels.stable` SHOULD mirror top-level `latest` unless a release owner documents a divergence), and the top-level embedded `signature` object are allowed.
* `.github/workflows/release-mirror.yml` is the manifest signing authority for release publication. Manifest authenticity uses Ed25519 over deterministic canonical JSON with top-level `signature` removed; Core pins production public key ID `bus-core-prod-ed25519-2026-04-25`, while the private key MUST NOT be committed and lives in GitHub secret `BUSCORE_MANIFEST_SIGNING_PRIVATE_KEY`. The workflow generates `stable.json`, signs `stable.signed.json` via `scripts/sign_manifest.py` (which has no publishing side effects and removes any prior top-level `signature` before signing), fails if `BUSCORE_MANIFEST_SIGNING_PRIVATE_KEY` is missing, verifies backward-compatible fields plus `signature.alg` / `signature.key_id` and the embedded signature against Core's pinned public key policy, and uploads `manifest/core/stable.json`. Lighthouse serves/proxies the signed manifest without owning signing authority.
* Release-mirror publication is ordered but not transactional: the versioned R2 release asset is uploaded before manifest signing/verification and stable-manifest overwrite. A later failure can leave a release object without a corresponding stable-manifest update, and manual backfill dispatch can repoint stable `latest` to an older tag. Failure reconciliation, deletion, or republishing is a separate production mutation requiring explicit owner approval; automation MUST NOT improvise rollback.
* Client-side update discovery, allowed update channels, signed-manifest staging, ZIP/EXE verification, local update cache stages, DB/app ownership locking, and next-start launcher handoff are governed in Section 9 (`Update Check System`).
* `scripts/release-check.ps1` is the governed clean Windows validation/evidence entry point. It creates a temporary Python 3.11 environment, may contact configured package indexes while installing hash-locked runtime/test inputs, runs compilation, tests, governance checks, isolated local launch smoke, and then invokes `scripts/build_core.ps1`. Default mode produces an unsigned developer build; `-Release` is separately approval-gated signing/bundling work that accesses the Windows certificate provider and configured timestamp service.
* `scripts/release_preflight.py` is the read-only source preflight. `scripts/build_core.ps1` runs it before any install, write or cleanup, and `scripts/release-check.ps1` runs it before creating its environment. It installs, fetches and writes nothing.
  * It records `HEAD` and its tree. It reports staged, modified and untracked paths, ignored files under `core`, `tgc` and `license` other than `__pycache__` bytecode, and `assume-unchanged` or `skip-worktree` entries.
  * The trace base is the highest numeric stable `vX.Y.Z` tag below `VERSION`. It must resolve to a commit that is a strict ancestor of `HEAD`. There is no fallback to a lower tag or to no base. `-TraceBase <revision>` names it instead, for a first release or a missing or unsuitable tag, under the same ancestor rule.
  * Every signed build (`-Sign`, with or without `-Bundle`, and `-Release`) refuses a dirty source, a shallow or grafted repository, missing Git evidence, an unusable trace base, or a failed change trace, version governance, `sync_version.py check` or `refresh_locks.py check`. There is no dirty override. The lock check needs `packaging` in the interpreter, so use a prepared environment.
  * It checks third-party notice inputs (see the notice rules in §3): every signed build refuses a missing, altered or wrong-version input, and unsigned builds warn.
  * Every signed build also refuses an existing `v<VERSION>` tag at another commit, a `CHANGELOG.md` without exactly one `[<VERSION>]` section, and entries under `[Unreleased]`.
  * Unsigned builds continue with warnings and record the source as `dirty`, or `unknown` without Git evidence, never as clean. An explicit `-TraceBase` must still be usable.
  * The release gate runs `sync_version.py check` and `refresh_locks.py check` in both modes, and in release mode also runs the change trace against the trace base.
* After the last artifact is written, `scripts/build_core.ps1` reads the source again. If `HEAD`, the tree, the changed, ignored or hidden entries, or the content of any of them differ from the preflight, the build fails and no record is written. A change made and undone during the build is not detected.
  * On success it writes `dist/<name>-<version>.build.json` through a temporary file, outside the ZIP. Fields: UTC time, preflight mode, signed or unsigned, public `VERSION`, effective build version, `INTERNAL_VERSION`, source status, commit, tree, changed, ignored and hidden paths, trace base ref and commit, SHA-256 of `requirements-windows.lock.txt`, Python and PyInstaller versions, and name, size, SHA-256 and signature status of each artifact. It holds no absolute paths or environment values.
  * Signature status is what Windows reports for each executable. `dist/<name>.exe` is never recorded as signed, and the ZIP is marked as carrying no signature, with the status of the executable inside it. A status that contradicts the kind of build, or a ZIP holding a different executable, fails the build.
  * The record ties bytes to a commit. It does not show that a rebuild gives the same bytes, that the release gate passed or that anything was published.
* `scripts/release-check.ps1 -Plan [-Release] [-TraceBase <revision>]` reports the same source and trace decisions, the other gate checks, what would happen to `build/` and `dist/`, the stages with their approvals and the evidence that still needs execution. It exits before the environment is created and creates, installs, launches, contacts and writes nothing, including when it fails. It exits 0 when ready, 1 when blocked and 2 when it cannot tell. Ready means a run could start, not that a build passed. There is no resume.
* Only a passed `scripts/release-check.ps1 -Release` writes `dist/BUS-Core-<VERSION>.gate.json`, after its last check, through a temporary file. It binds the gate run, start and pass times, version, source commit and build record SHA-256. A release attempt first renames any earlier receipt. Direct builds, plans and unsigned gates write none.
  * `scripts/release_distribution.py handoff --version X.Y.Z` compares the receipt, record, current `dist/` bytes, the executable inside the ZIP and `HEAD`, then writes a new request under `publication/<VERSION>/`, which is ignored by Git and Docker. Earlier requests are never replaced.
  * A request is not an approval or proof of authenticity. Neither command publishes, pushes, tags or contacts anything.
* `scripts/release_distribution.py verify` compares saved release evidence: the build record, resolved tag lines, GitHub release JSON, the manifest and the downloaded ZIP. It reads only the files named, makes no requests, runs no Git and writes nothing.
  * It exits 0 consistent, 1 conflicting, 2 incomplete, 3 when the manifest still names an older version and 4 when it names a newer one. Repeated names, keys or entries are conflicts. The ZIP must hold exactly one executable matching the record.
  * `--without-record` is a partial check for releases without a build record and never returns 0. No result verifies a signature or shows current hosted state.
* `scripts/build_core.ps1` is the canonical local Windows build implementation. Every build runs the hash-locked install command against `requirements-windows.lock.txt`, including builds invoked by the release gate. Only after environment validation does it clear the repository `build/` scratch folder and `dist/`. A non-empty `dist/` is first moved to a new `dist-previous/<UTC time>/` folder; `-DiscardPriorOutputs` removes the current `dist/` instead and requires explicit owner authorization. The build never overwrites or removes anything under `dist-previous/`, and stops on a link or junction in these folders, a failed move, an existing destination or a failed cleanup. Unknown or misspelled switches are refused before anything runs. `-Version`, `-Name`, `-Company`, `-Product` and `-Desc` are for unsigned development builds only: they change file names or Windows metadata, not what the app reports, and `-Release` and `-Sign` refuse them. `-Bundle` without signing writes `dist/BUS-Core-<VERSION>-unsigned.zip`; only a signed build writes `dist/BUS-Core-<VERSION>.zip`. Before signing or bundling, the build stops unless the versioned executable's numeric file and product versions equal `X.Y.Z.0` and its version strings match the generated file. An approved build must still state whether prior artifacts are preserved or discarded. Without release flags it builds the onefile EXE, keeps `dist/BUS-Core.exe`, and copies `dist/BUS-Core-<VERSION>.exe`. With `-Release`, it signs only `dist/BUS-Core-<VERSION>.exe`, verifies Authenticode validity and signer thumbprint `55474AA9A2D562022A6590D487045E069457F985`, and bundles `dist/BUS-Core-<VERSION>.zip`.
* The canonical public release ZIP (`BUS-Core-<VERSION>.zip`) opens directly to the signed versioned EXE, `README.md`, and `license/`; `license/SOT.md` is copied from the canonical root `SOT.md` during packaging so the operational authority ships without maintaining a divergent source duplicate. The build script adds no evidence files, checksums, release reports, or other extras to the bundle. Its build record is a separate file beside the ZIP. Code-signing credential material is never stored, encoded, or automated in the repo; any required password, PIN, or hardware-token prompt is entered interactively through Windows / `signtool`.
* **Third-party notices (Windows ZIP):** A bundled build MUST generate `license/third-party/` in the ZIP from the files actually packed into the executable, using only locally installed or supplied texts. `scripts/collect_windows_notices.py` reads the PyInstaller tables, copies each component's licence, notice and attribution files byte for byte, and writes `NOTICES.md` and `MANIFEST.json` with versions, hashes and sources. `scripts/windows_notice_sources.json` names the code that has no package metadata and records, for each supplied text under `scripts/notice_sources/`, its label, SHA-256, version and upstream origin. No licence text is written or inferred, and the generated folder is never written into the tracked `license/`.
  * A signed bundle MUST stop, before signing, when required evidence is missing, altered, mismatched or cannot be attributed to a component. An unsigned bundle is still written, marked incomplete with each problem listed.
  * A shipped package that the build lock does not pin keeps its notices and is reported; it does not stop the build.
  * The source preflight and plan mode MUST check the supplied inputs without a build and without writing: a signed build is refused, and an unsigned one warned, when one is missing, altered or for another version. This check never replaces the check of the finished build.
  * Evidence that is not confirmed MUST stay visible in the preflight output and in the bundle's `NOTICES.md` and `MANIFEST.json`, and MUST NOT be presented as verified coverage. It is not a missing input and does not stop a build.
  * ZIP verification MUST reject notices that are missing, altered or unlisted, incomplete notices in a signed bundle, and more than 256 ZIP entries, which is the most an installed updater extracts.
  * The notices travel in the ZIP, not inside the executable. A complete result is evidence about local files, not a legal conclusion.
* **Test tooling in the executable:** `BUS-Core.spec` excludes `pytest`, `_pytest` and `pygments`, which the release build environment installs beside the runtime. No application code may require them; `httpx` and `anyio` import them only optionally.
* **UI image assets:** Tracked PNG files under `core/ui` MUST carry no text metadata chunks (`tEXt`, `zTXt`, `iTXt`), which can hold design-tool account identifiers. Their credit is in `license/MAINTAINER_NOTICE.md`: "Images and icons in core/ui: created by True Good Craft with AI assistance."
* Docker is a separate deployment lane. `.github/workflows/publish-image.yml` publishes GHCR `latest` and commit-SHA image tags only; it does not publish SemVer tags, sign images, generate SBOM/provenance, scan images, or define a formal Docker update policy. Default Compose networking remains host-loopback only because the local session bootstrap model is not designed for multi-user network hosting.

---

## 4. Canonical Unit Model & Storage Contract

### Storage Layer (Absolute)

* All inventory quantities MUST be stored internally as integer base units.
* This applies to `ItemBatch.qty_remaining`, `ItemMovement.qty_change`, `ManufacturingRun.output_qty_base`, FIFO allocations, and Journal records.
* No floats, no Decimals, and no human units may be persisted.

### Canonical Base Units by Dimension

* Length → `mm`.
* Area → `mm2`.
* Volume → `mm3`.
* Weight → `mg`.
* Count → `mc` (milli-count).

### Count Dimension Rule (Critical)

* The base unit for count is `mc` (milli-count) across the system.
* 1 `ea` = 1000 `mc`.
* `ea` MUST NEVER be used as a storage base. Any code assuming `ea` is base=1 is non-compliant.

### Human Units (UI Input/Output)

* Permitted human units include `mm`, `cm`, `m` (length); `mm2`, `cm2`, `m2` (area); `mm3`, `cm3`, `ml`, `l` (volume); `mg`, `g`, `kg` (weight); and `mc`, `ea` (count).

### UI Count Presentation Policy

* `mc` remains a canonical backend/storage-supported count unit.
* User-facing UI selectors should treat `mc` as internal-only and present operator-facing count units (for example `ea`) unless an explicit advanced/internal workflow is intended.
* Hiding `mc` in UI presentation MUST NOT change backend unit authority, conversion rules, or API contract support for `mc`.

### Normalization Authority

* All quantity writes MUST pass through the canonical backend helper: `normalize_quantity_to_base_int(quantity_decimal: str, uom: str, dimension: str) -> int`.
* This helper is the single authority for unit conversion. It must use Decimal arithmetic, apply canonical multipliers, use `ROUND_HALF_UP` to the nearest base integer, and return an `int`.
* No backend code may multiply by hardcoded 100, 1000, or 1e outside this canonical helper.

### Read-Back Authority

* Converting a stored base quantity to a human quantity MUST be exact: the base integer divided by the canonical multiplier, with no rounding. This covers API reads, the values screens prefill from those reads, and quantities snapshotted into records such as job-derived invoice lines. `from_base_qty` is the conversion authority.
* Reading a quantity and saving it unchanged MUST store the same base integer.
* Serialized quantities use plain decimal notation, never exponent form. `from_base_qty` pads to two decimal places only where that changes no value, so values that were already exact keep their format; a surface may strip trailing zeros.
* This does not change write-side `ROUND_HALF_UP` (Normalization Authority above) or money rounding (Section 5).
* Records saved from rounded reads before internal revision `1.4.4.65` are not corrected automatically. Assessing or repairing them needs separate owner approval.
* **Known limit (current implementation):** some screen formatters in `inventory.js`, `manufacturing.js` and `finance.js` still shorten a displayed quantity (generally to three decimals). They are display only and MUST NOT feed a write. `lib/item-display.js` reads an on-hand value as a floating-point number for the Inventory and Manufacturing tables, so a very small quantity shows in exponent form (for example `1e-9`) and a very long one loses digits there. The recipe editor in `recipes.js` converts `mc` items to `ea` exactly, on the digits.

### UI Drift Prevention

* The UI MUST NOT contain hardcoded unit multipliers.
* The UI MUST NOT store base unit integers client-side.
* All multipliers live exclusively in backend conversion logic.
* UI action flows (inventory stock-out, refund, purchase, manufacturing) MUST NOT guess or default missing UoM values to `ea`; missing UoM fails closed (`UoM missing; cannot proceed.`), and purchase `unit_cost_cents` is included only when finite.
* The invoice line editor MUST offer every metric unit named by the shared list in `core/ui/js/lib/units.js`, plus the invoice-only `hr`, `day` and `lb`, so that editing a job-derived line keeps its unit. Rejected invoice and invoice-line saves MUST unwrap normalized API error envelopes (`detail.message`) into actionable feedback and fall back safely on unexpected failures while keeping form inputs intact.
* **Known limit (current implementation):** the job API also accepts `mc` for counted quantities, which the shared list does not name. An invoice line in `mc`, or in any other unit outside the editor's list, opens with no unit: with a quantity, it cannot be saved until a unit is chosen; without one, saving it clears the unit. The invoice line API requires a unit with a quantity but does not check the unit's spelling.

---

## 5. Cost Authority & Valuation

### The `unit_cost_cents` Domain

* `unit_cost_cents` is ALWAYS defined as integer cents per HUMAN UNIT (`item.uom`).
* It is NEVER cost per base unit.
* For example, if `item.uom` = "ea", `unit_cost_cents` is the cost per 1 ea. If `item.uom` = "g" or "ml", it is the cost per 1 g or 1 ml.
* Base units are storage-only constructs and must not be used as a costing domain.

### Cost Calculation Formulas

* **General Cost:** Base quantities must first be converted to human quantities (`human_qty_decimal`). Cost is then calculated as `round_half_up_cents(unit_cost_cents * human_qty_decimal)`. Multiplying `unit_cost_cents` by base quantities directly is strictly prohibited.
* **Manufacturing Cost:** Convert each consumed base quantity to a human quantity exactly once, multiply by `unit_cost_cents`, and sum to find total input costs in cents. Per-output unit cost is `round_half_up_cents(total_input_cost_cents / human_output_qty)`. Division by base output quantity is forbidden.
* **Finance COGS:** Convert movement base quantity to human quantity, then multiply by `unit_cost_cents`.

### Inventory & FIFO Rules

* **FIFO Authority:** The oldest batches are consumed first; `unit_cost_cents` is copied 1:1 from batch to movement.
* **Valuation:** Inventory Value = `qty_on_hand` × `last_known_unit_cost`.
* Operations mutating both inventory and cash MUST occur inside a single DB transaction.
* **Finance & Purchase Truth:** Units sold and COGS are derived from stock movements (`ItemMovement` with `source_kind="sold"`). Sale `CashEvent` rows (`kind="sale"`) are grouped by `source_id`, and finance transaction ordering uses parsed timestamps with deterministic tie-breakers. Finance aggregation fails closed when `Item` resolution fails (returning HTTP 400 `item_not_found`; orphaned history is never silently skipped). `POST /app/purchase` records inventory truth (`ItemBatch`, `ItemMovement`, inventory journal) and cash truth (`CashEvent` with `kind="expense"`, `source_kind="purchase"`) under one shared `source_id`; `GET /app/finance/transactions` surfaces cash-backed purchases as `kind="purchase"` and suppresses matching movement-inferred rows by `source_id`, while legacy movement-only purchase history remains `kind="purchase_inferred"`. `POST /app/stock/in` (`Add Batch`) remains stock-in only and does not create purchase cash truth.

---

## 6. Service Layer & Mutation Authority

### Single Mutation Entry Rule

* All inventory-affecting operations MUST enter the system through a single service-layer mutation authority (e.g., `perform_stock_in`).
* Routes MUST NOT directly mutate inventory quantities, allocate FIFO, update `qty_stored`, or append journal entries.
* Inventory mutations are centralized in `core/services/stock_mutation.py` (routes must not call ledger primitives such as `add_batch`, `fifo_consume`, or `append_inventory`, and must not guess UoM defaults; drift-guard tests enforce this boundary).
* **Explicit Transaction Ownership & Composability:** Every atomic business operation MUST have exactly one explicitly designated transaction owner, residing at either the HTTP route boundary or the domain-service orchestration boundary for that complete business operation. Subordinate operations and composable mutation helpers—including FIFO/ledger primitives (`add_batch`, `fifo_consume`), stock/purchase mutation helpers (`perform_stock_in_base`, `perform_stock_out_base`, `perform_purchase_base` in `core/services/stock_mutation.py`), read-only shortage validation (`validate_run`), job-event append (`_add_event`), and invoice sequence/totals helpers (`generate_invoice_number`, `recalculate_invoice_totals`)—MUST participate in the owning transaction (`flush()` is permitted only to materialize generated IDs or row totals within the active transaction) and MUST NOT independently `commit()`, `rollback()`, or open conflicting transaction blocks. Verified current owners are route handlers for stock/ledger (`POST /app/purchase`, `POST /app/stock/in`, `POST /app/stock/out`, `/consume`, `/adjust`), finance (`POST /app/finance/expense`, and `POST /app/finance/refund` via `with db.begin():`), catalog CRUD (`items`, `vendors`/`contacts`, `recipes`), and failed manufacturing shortage recording (`_record_failed_run`), and domain-service entrypoints for Jobs (`core/services/jobs.py`), Invoices and Job-to-Invoice conversion (`core/services/invoices.py`), and successful manufacturing runs (`core/manufacturing/service.py::execute_run_txn`). For `sold` stock-out, `effective_source_id` (caller-provided `ref`/`source_id` or generated UUID when omitted) MUST correlate FIFO/movements, `CashEvent`, and inventory journal `source_id` identically.
* **Known Transaction Discrepancies (Explicit):** (1) `core/services/stock_mutation.py` currently appends `inventory.jsonl` inside subordinate helpers before the caller commits, so a subsequent DB rollback can leave an unbacked journal line (unlike post-commit `manufacturing.jsonl` appends); (2) `core/services/jobs.py` and non-`IntegrityError` paths in `core/services/invoices.py` rely on FastAPI `get_session()` close-time rollback after intermediate `db.flush()` (including `generate_invoice_number` flushing ahead of tax-rate validation) rather than explicit `except: db.rollback()`, making multi-call Python reuse of one `Session` across caught exceptions unsafe; and (3) `mark_invoice_paid` relies on `ux_cash_events_invoice_source` to block duplicate invoice `CashEvent`s under concurrency without catching `IntegrityError` to return an idempotent `200`, while concurrent distinct-job `generate_invoice_number` collisions are not retry-wrapped.

### Service Boundary Contract

* All inventory-mutating service functions must accept human quantities from the API layer, immediately normalize them to base int, and use base int for all internal comparisons and math.
* Ambiguous variable names are forbidden; strict naming using `qty_base` or `qty_human` is required.
* No float arithmetic or epsilon comparisons are allowed. No variable may ambiguously represent both human and base units.

---

## 7. API Routing & Payload Contracts

### Payload Shape Authority

* All inventory-affecting endpoints, recipe endpoints (`/app/recipes`), job-line endpoints (`/app/jobs/{job_id}/lines`), and finance refund endpoints (`/app/finance/refund`) MUST accept human `quantity_decimal` (string) and `uom` (string) (optional/nullable on job lines and forbidden on `note` lines).
* Endpoints MUST reject legacy quantity fields such as `qty`, `qty_base`, `quantity_int`, `quantity`, `raw_qty`, `output_qty`, and `qty_required` with HTTP 400 (`legacy_quantity_keys_forbidden`).

### Canonical API Surface

* **Inventory & Ledger:** `POST /app/stock/in`, `POST /app/stock/out`, `POST /app/purchase`, `GET /app/ledger/history`.
* **Manufacturing:** `POST /app/manufacture`.
* **Jobs & Invoices:** `/app/jobs*` (work-commitment CRUD, lines, reference events, status transitions, and `POST /app/jobs/{job_id}/invoice` draft-invoice handoff) and `/app/invoices*` (draft CRUD, lines, issue, mark-paid, void, and local HTML print); full endpoint contracts live in `API_CONTRACT.md`.
* **Finance Read & Export:** `GET /app/finance/profit`, `GET /app/finance/summary`, `GET /app/finance/transactions`, and read-only generic bookkeeping CSV export `GET /app/finance/export.csv?profile=generic` (`CAD` default currency, sourced from `CashEvent` rows plus unbacked `purchase_inferred` `ItemMovement` rows).
* **Item Deletion & Archiving (`DELETE /app/items/{id}`):** Dual-mode contract: when no dependent history exists, hard-deletes and returns `{ "ok": true }`; when history exists (`ItemMovement`, `CashEvent`, `ManufacturingRun`), archives the item (`is_archived = true`) and idempotently returns `{ "archived": true }` (hard delete and ledger cascade delete are forbidden). `GET /app/items` excludes archived items unless `include_archived=true`, while `GET /app/items/{id}` continues resolving archived items for finance, ledger, and historical joins.
* UI MUST use only canonical paths. `GET /app/ledger/history` is the canonical read surface for movement history: it returns human `quantity_decimal` and `uom` fields and hides base `qty_change` by default unless `include_base=1` or `BUS_DEV=1`.
* Mounted routes and dual-mounted handlers MUST maintain unique OpenAPI operation IDs (`operation_id` hygiene).
* Legacy endpoints may exist only as non-authoritative compatibility wrappers governed by `Legacy Endpoint Deprecation Policy` below.

### Route-Local Protection Rule

* Sensitive `/app/*` reads MUST declare an explicit route-local session-token dependency unless the route is intentionally documented as public.
* Sensitive `/app/*` mutations MUST declare explicit route-local session-token and write-gate dependencies. The sole current narrow exception is `POST /app/telemetry/preference`: it requires the mode-appropriate session plus `settings.manage` in claimed mode and preserves unclaimed local access. It omits the business write gate so an authorized operator can always opt out. Reading status requires `settings.read`. General Settings saves must not acknowledge disclosure or change telemetry implicitly. This exception does not generalize to other mutations; generic `POST /app/config` remains `settings.manage` plus write-gated. Global session middleware remains defense-in-depth, not the only authority.
* Owner commit enforcement MUST be added only where the existing domain policy requires it; adding owner commit to a domain that did not previously require it is a behavior/authority change.

### Legacy Endpoint Deprecation Policy

* Legacy endpoints (e.g., `/app/stock_in`) MUST be treated as deprecated compatibility layers.
* Wrappers MAY ONLY translate payload keys, cast types, perform at most a read-only default-UoM lookup where legacy compatibility requires it, delegate to the canonical handler, emit `X-BUS-Deprecation: <canonical endpoint path>`, and return the result unmodified. They MUST NOT normalize quantities, apply multipliers, call FIFO/ledger primitives, or mutate the database.

### UI Routes (SPA)

* `core/ui/shell.html` + `core/ui/app.js` is the single SPA router authority (`core/ui/index.html` is a redirect stub to `shell.html`). The dormant router and its three route modules have been removed (only the live router handles navigation). Supports deep-link routes (`#/inventory/<id>`, `#/contacts/<id>`, `#/recipes/<id>`, `#/invoices/<id>`; `#/jobs/<id>` is not registered), legacy hash alias redirects (`#/dashboard`→`#/home`, `#/items`→`#/inventory`, `#/vendors`→`#/contacts`), and dedicated 404 recovery to `#/home`.
* `#/welcome`: Onboarding wizard.
* `#/home`: Dashboard and read-only Jobs Pressure board (must fit one screen without scrolling).
* `#/jobs` & `#/invoices`: Local work commitments and local billing/invoicing.
* `#/finance`: Profit/loss and cashflow.
* `#/inventory`: Items and batch management.

---

## 8. Manufacturing (Recipes & Runs)

### Definitions

* **Recipes:** Definitions for production (Canonical term: "Recipes," not "Blueprints").
* **Recipe editor (`core/ui/js/cards/recipes.js`):** A saved recipe, whether opened from the list or by `#/recipes/{id}`, MUST be loaded from `GET /app/recipes/{rid}` before the editor shows it. No saveable form exists while that load is pending or after it fails, and a late response MUST NOT replace what the user has since selected. An untouched name or note is not rewritten on save. An emptied note is sent as `""`, which clears it. Archived items that the recipe already uses are shown and are not offered elsewhere. Rejected saves MUST unwrap normalized API error envelopes (`detail.message`) into actionable feedback and fall back safely on unexpected failures while keeping form inputs intact.
* **Recipe updates:** `PUT /app/recipes/{rid}` keeps the stored value of every omitted or `null` field. `items` omitted or `null` leaves the components untouched, `[]` removes them all and a list replaces them. `uom` without `quantity_decimal` is refused, and a supplied output quantity MUST convert to more than zero base units. A refused request MUST change nothing.
* **Known limit (current implementation):** changing `output_item_id` to an item of another dimension without `quantity_decimal` keeps the stored base number, which then means a different amount.

### Shortage Contract (Deterministic)

* `validate_run(session, body)` is the authoritative shortage validation path. It converts requested output (`quantity_decimal` + `uom`) to `output_qty_base` (`int`), scales recipe component quantities via `Decimal` ratio quantized once with `ROUND_HALF_UP`, compares required base quantities to on-hand base quantities (`max(required_base - on_hand_base, 0)`), and performs NO writes or inventory mutations.
* Shortage comparison must strictly be `if on_hand_base < required_base:` using integer operands. Float comparisons are forbidden.
* If shortages exist, a failed `ManufacturingRun` record MUST be created, and the API MUST return HTTP 400 with the payload `{ "error": "insufficient_stock", "shortages": [...], "run_id": <failed run id> }`. HTTP 200 responses on shortage conditions are prohibited.
* Manufacturing logic MUST NOT auto-adjust inventory, top-up components, retry, or convert shortages into partial executions.

### Execution & Atomicity

* `execute_run_txn(...)` MUST record all input movements, create output batches, persist `manufacturing_runs.output_qty` and manufacturing journal quantities as base integers (`output_qty_base`, `consumed_qty_base`), complete in a single transaction, and calculate output costs natively while canonical JSON responses expose human quantities only.

---

## 9. Feature Systems

### Jobs & Work-Commitment System

* **Purpose, quotation & contact model:** Canonical term: **Job** (not "Work Order" or "Quote"). A Job (`jobs`, `job_lines`, `job_events` in `core/appdb/models_jobs.py`) is a local-first demand and work-commitment authority tracking requested work, at most one optional customer contact (`Job.contact_id` → `vendors.id`), priority, due date, notes, and operator status (`draft`, `active`, `blocked`, `ready`, `done`, `cancelled`). `draft` Jobs capture unconfirmed or quoted work without a separate Quote entity.
* **Domain non-mutation boundary:** Jobs owns work-commitment headers, lines, and job-timeline notes only. Creating, editing, or transitioning a Job or JobLine MUST NOT mutate `items.qty_stored`, `item_batches`, `item_movements`, `manufacturing_runs`, `cash_events`, or domain `.jsonl` journals, and MUST NOT reserve stock. Future Job-line manufacturing and delivery execution routes (`/manufacture`, `/deliver`) are unimplemented (`404`).
* **Job lines, quantities, prices & events:** `JobLine` supports `line_type` in `product|service|fee|note` and `status` in `pending|produced|delivered|cancelled`. Non-null `quantity_decimal` requires `uom`, is forbidden on `note` lines, resolves dimension from the referenced `Item` or `Recipe` output item (or `count`/`ea` for unlinked `service`/`fee` lines; `product` quantities require an `Item` or `Recipe`), and normalizes via `normalize_quantity_to_base_int` to positive integer `qty_base` + `display_uom`. Changing `item_id` or `recipe_id` while `qty_base` is populated requires resupplying `quantity_decimal`. `unit_price_cents` must be a finite non-negative integer (`0` valid). Mutations append `job.*` `JobEvent` rows in the same service transaction; manual events (`POST /app/jobs/{job_id}/events`) are reference-only memory and do not validate or mutate external `source_kind`/`source_id` records.
* **Status lifecycle, milestone & invoice delegation:** Header `PATCH /app/jobs/{job_id}` rejects `status` updates (`400 use_status_endpoint`); transitions use `POST /app/jobs/{job_id}/status`, setting `closed_at` on `done`/`cancelled` and clearing `closed_at` when reopened. Transitioning to `done` triggers the one-time `first_job_completed` workflow-milestone candidate under Section 10 consent rules. Jobs have no hard-delete route or `is_archived` flag. `POST /app/jobs/{job_id}/invoice` delegates draft invoice creation to `core/services/invoices.py`: requires `job.contact_id`, idempotently returns any existing non-void linked `Invoice` (`200`, concurrency-guarded by `ux_invoices_active_job`, whereas manual `/app/invoices` link conflicts return `409`), and snapshots non-`cancelled` `product`/`service`/`fee` lines (`note` and `cancelled` lines excluded) so subsequent Job edits do not mutate existing invoices.
* **Permissions & UI/Home boundaries:** `/app/jobs*` reads require session auth and `jobs.read` (`owner`, `operator`, `viewer`); direct Job/line/event/status mutations require session auth, `jobs.write` (`owner`, `operator`), `require_writes`, and `require_owner_commit`. `#/jobs` (`core/ui/js/cards/jobs.js`) is gated by `jobs.read`, preserves backend quantity authority without client-side base-unit conversion, and calls only `/app/jobs*`, `/app/contacts` (lookup and quick-create), `/app/items`, `/app/recipes`, and `/app/invoices` (active-link lookup). The Home **Jobs Pressure** board (`core/ui/js/cards/home.js`) is strictly read-only (`blocked` reflects manual Job status, not automated stock-shortage evaluation).
* **Known Jobs discrepancies (current implementation, pending owner decision):** (1) `estimated_value_cents` currently sums `JobLine.unit_price_cents` directly without multiplying by human quantity or excluding `cancelled`/`note` lines, Job `note` lines do not clear/forbid `unit_price_cents`, and Home `Active value` sums `estimated_value_cents` across all non-closed jobs (`draft`, `active`, `blocked`, `ready`); (2) `JobLine` responses serialize `qty_base` and `display_uom` without derived `quantity_decimal`, preventing `#/jobs` from displaying or prefilling saved line quantities; (3) `POST /app/jobs/{job_id}/invoice` checks `jobs.write` + `require_writes` without `invoices.write` or `require_owner_commit`, writes no `JobEvent`, and allows invoicing/editing on `done`/`cancelled` jobs; and (4) `DELETE /app/items/{id}`, `DELETE /app/contacts/{id}`, and `DELETE /app/recipes/{id}` do not guard or null `Job`/`JobLine`/`Invoice` references (deleted item/recipe causes `_job_line_quantity_decimal` to fall back to `qty_base / 1000`; deleted contact causes `/app/invoices/{id}/print` to return `404`), while `GET /app/system/state` `COUNT_KEYS` and backup `import_preview` row counts exclude `jobs` and `invoices`.

### Update Check System

* **Default-on / opt-out & manual checks:** Missing `updates.enabled` and `updates.check_on_startup` default to `true`. The sidebar startup controller is the single automatic owner (`GET /app/update/check?source=startup`); the backend enforces both saved settings and executes at most one startup check per app launch, while Home issues no check. Manual "Check now" always calls `GET /app/update/check?source=manual` regardless of automatic-check settings. There is no hidden periodic update polling loop, no `localStorage` stale/success timestamp tracking, and a non-blocking banner appears when an update is found.
* **Config & URL/channel hardening:** `%LOCALAPPDATA%\BUSCore\config.json` is the canonical app-runtime config file (`%LOCALAPPDATA%\BUSCore\app\config.json` is legacy compatibility input only for recognized older keys when canonical values are absent). Under `updates` (`enabled`, `channel`, `manifest_url`, `check_on_startup`), default `manifest_url` is `https://lighthouse.buscore.ca/update/check`, strict SemVer is required, fetches time out at 4 seconds, HTTP redirects are not followed (`3xx` treated as error), and streaming reads cap at 64 KB (`65536` bytes). Missing `updates.channel` defaults to `stable`; allowed channels are `stable`, `test`, `partner-3dque`, `lts-1.1`, and `security-hotfix` (invalid channels are rejected on save and safely loaded as `stable`). `updates.manifest_url` allows only `http(s)` schemes, requires HTTPS outside explicit dev/test allowance, and blocks localhost/private/link-local/loopback/unspecified hosts outside `BUS_DEV=1` or `BUS_ALLOW_DEV_UPDATE_MANIFEST_URLS=1` (blocked hosts return `manifest_url_not_allowed`; malformed URLs and bad schemes return `invalid_manifest_url`). BUS Core Lighthouse (`https://lighthouse.buscore.ca`: `GET /update/check`, `GET /download/latest`, and schema-1.0 receiver) is optional and MUST NEVER be required for normal local operation.
* **Outbound params, response diagnostics & side effects:** Exact `GET /app/update/check` is intentionally public with no route-local permission dependency. It returns the six normalized release fields plus `check_source`, `check_performed`, and nullable `skip_reason`. Outbound requests append `current_version` (runtime `VERSION`, omitted if not strict SemVer), `channel` (validated lane or `stable`), and installation-level `first_check` (backed by top-level boolean `update_check_first_reported`, never reset for a version, surviving settings saves, and carrying no identity). Pre-existing URL query params are preserved with app-provided keys winning on collision; Core-generated fields add no install/device/user ID, hostname, username, fingerprint, or persistent token, whereas operator-configured URL userinfo and extra query params remain unsanitized trust-sensitive data (extra params or custom hosts yield zero Lighthouse route count). A performed check writes the request log, fetches the manifest, may enqueue product telemetry when consented, and—while `update_check_first_reported` remains false—sends `first_check=true` and retries a best-effort config write even on error (sending `false` without rewriting once persisted). Never use this route as a passive probe.
* **Manifest validation, authenticity & staging boundary:** Supported manifest shapes are legacy direct stable manifests, canonical top-level `latest`, `channels.<channel>`, top-level channel-keyed entries, signature envelopes, and backward-compatible embedded Ed25519 signatures (see Section 3 for release signing and pinned public key `bus-core-prod-ed25519-2026-04-25`). Non-stable channels require an explicit channel-specific entry and MUST NOT fall back to channel-less public `stable`/`latest` metadata. Optional artifact metadata (`sha256`, `size_bytes`, `release_notes_url`, `signature_url`, artifact kind/type/platform, publisher, signer) is shape-validated when present. Non-staging `/app/update/check` preserves unsigned-manifest compatibility and does not verify artifact hash, signature, publisher, or size before surfacing `download_url`. BUS Core never auto-downloads, auto-installs, auto-stages, forces restart, or silently applies updates; explicit user-triggered `POST /app/update/stage` requires a trusted signed manifest.
* **Local update cache, verification stages & next-start handoff:** `%LOCALAPPDATA%\BUSCore\updates\` contains `manifests\`, `downloads\`, `versions\`, and `updates\state.json`. During manual staging: `hash_verified` confirms a downloaded ZIP in `updates\downloads\` matched signed manifest `sha256` (and optional `size_bytes`); `extracted` confirms safe unpacking into `updates\versions\<version>\` via a temporary extraction directory while rejecting unsafe archive contents and zero/multiple EXE candidates; `exe_verified` confirms extracted EXE Authenticode, publisher, and pinned-thumbprint trust. Version+sha keyed `verified_ready_versions` is the current write authority and is promoted before restart guidance only when `hash_verified`, `extracted`, `exe_verified`, version/channel/hash/path consistency, and confined-file existence all agree. Legacy `verified_ready` remains an active read/handoff fallback (merged in validation, included without duplication in enumeration, and used in exact lookup). DB/app ownership locking (launcher preflight before browser open/Uvicorn bind plus defense-in-depth app lock) prevents multiple live owners of the same DB/app root; verified handoff runs after DB lock on next start, filters verified-ready records newer than running `VERSION`, and selects the newest eligible SemVer candidate per configured launch policy without overwriting the running EXE.

### Onboarding & Demo

* **Runtime database modes:** BUS Core supports `demo` mode (fresh-install default backed by a deterministic pre-seeded demo SQLite DB, active onboarding wizard, and visible demo banner; demo seeding aborts if existing data is present) and `prod` mode (standard production SQLite DB with onboarding wizard and demo indicators disabled).
* **System state probe (`GET /app/system/state`):** System emptiness and readiness are determined strictly by the backend, returning `bus_mode`, `is_first_run` (`true` only when all tracked `COUNT_KEYS` are `0`), `counts`, `demo_allowed` (mirrors `is_first_run`), `basis`, `build.version`, `build.internal_version`, `build.schema_version`, and `status` (`"empty"` when `is_first_run`, `"needs_migration"` when data is non-empty and `schema_version == "baseline"`, `"ready"` otherwise; backend failures raise `"system_state_unavailable"`).
* **Welcome & mandatory EULA gate:** First-run routing in SPA boot redirects to `#/welcome` when `is_first_run` is `true` and `localStorage["bus.onboarding.completed"]` is unset (failing soft on probe errors; Settings exposes **Run onboarding** to clear `bus.onboarding.completed`). Onboarding dynamically fetches `/license/EULA.md`, unlocks acceptance once scrolled to the end (or when content fits without scrolling), and persists acceptance in `localStorage["buscore.eulaAccepted"]`. **Start Fresh Shop** (`POST /app/system/start-fresh`, governed in Section 10) transitions to a clean `prod` database.

---

## 10. Security & Diagnostics

* **HTTP Host authority:** Before CORS and session handling, accept only `localhost` and `127.0.0.1` as request hostnames, independent of port, account state, and development mode. Reject other hostnames with HTTP 400 without issuing cookies or redirecting. This does not replace loopback binding or authentication.
* **Browser Origin and Fetch-Metadata guard:** Ahead of `session_guard`, state-changing methods (`POST`, `PUT`, `PATCH`, `DELETE`) and `GET /app/update/check` reject browser requests whose `Origin` does not match the exact target `scheme://host:port` (including cross-port localhost origins and `Origin: null`) or whose `Sec-Fetch-Site` is not `same-origin` or `none`, returning HTTP 403 (`origin_not_allowed`). Headerless non-browser local clients remain supported. The repository root MUST NOT be statically mounted at `/brand`.
* **Start-fresh reset protection:** `POST /app/system/start-fresh` snapshots any existing non-empty production SQLite database before reset and returns HTTP 409 (`owner_confirmation_required`) when `prod.db` has claimed users unless verified with an enabled owner password. Snapshots are unencrypted, stored in `backups/` beside the database, and never removed automatically. A failed snapshot aborts the reset before any database file is deleted.
* **Validator Authority:** `core.api.http` (`session_guard`, `validate_session_token`, `require_token_ctx`) is the canonical protected-route validator. `tgc.security.require_token_ctx` is a compatibility wrapper and must delegate to the canonical path.
* **Token Mirrors:** `SESSION_TOKEN` and `session_token.txt` are secondary/bootstrap mirrors and are not the canonical runtime validation authority.
* **Dev Mode & `/dev/*` Guarding:** `BUS_DEV=1` exposes dev-only surfaces and detailed error traces, but does NOT bypass session auth. When `BUS_DEV` is not `1`, `/dev/*` routes MUST return `404` to stay hidden; when `BUS_DEV=1`, `/dev/*` routes still require a valid session cookie. `GET /health/detailed` follows the same dev-only policy even though it is not under `/dev/*`.
* **Backups:** Encrypted AES-GCM backups. Restore process triggers maintenance mode and journal archiving.

### User Accounts & Claimed Owner Security Model

* **Unclaimed vs. claimed modes:** **Unclaimed mode** exists when the canonical auth user table has zero users: BUS Core remains usable in local-first simple mode without mandatory account setup, the UI may show a non-blocking "Secure this BUS Core" option, `GET /session/token` returns the runtime token and sets `bus_session`, and route-local permission checks safely no-op. **Claimed mode** begins when one or more real users exist: protected routes require login resolved to a real current user via DB-backed `bus_auth_session`, legacy `bus_session` is rejected as `/app/*` authority, `GET /session/token` returns `login_required` (never granting app access, minting identity, refreshing usable `bus_session` authority, or bypassing login), and exact public exceptions including `GET /app/update/check` bypass the global session requirement.
* **Account & owner invariants:** No default or hidden usable admin/owner account may be created (`admin` / `admin`, blank username, blank password, and passwords below the configured minimum are forbidden). `POST /auth/setup-owner` is one-way and succeeds only while zero auth users exist, rejecting permanently thereafter unless the DB is deliberately reset or restored. Once claimed, BUS Core MUST always retain at least one enabled owner; a central backend user-management invariant helper must block disabling, deleting, or removing owner role/authority from the last enabled owner.
* **Session lifecycle:** Claimed-mode `bus_auth_session` rows are invalid when revoked, past `expires_at`, older than the 30-day maximum age, or idle for more than 12 hours. Valid sessions update `last_seen_at` only after the configured touch interval to avoid writing on every request. Refresh tokens are not used; re-login creates a new session.
* **Permission enforcement & UI state boundary:** User, role, permission, recovery, and session authority MUST remain DB-backed canonical state (`/auth/state`, `/auth/setup-owner`, `/auth/login`, `/auth/logout`, `/auth/me`, `/app/users`, `/app/roles`, `/app/sessions`, `/app/audit`). Covered protected routes enforce auditable route-local dependencies (`require_permission("inventory.read")`, `require_permission("users.manage")`, `require_permission("audit.read")`, etc.) with global middleware as defense-in-depth; UI hiding/revealing navigation and `#/security` controls is convenience only. UI flows MUST NOT store passwords, recovery codes, session tokens, or auth/permission authority in `localStorage` or `sessionStorage` (`localStorage` may hold presentation hints only), and the SPA must refresh in-memory auth state after user, role, session, password, or recovery-code management actions without reload.
* **Recovery codes & UI flows:** Owner setup generates one-time recovery codes (shown once, stored only as hashes, single-use, audited on use, and long-lived until used or regenerated). `/auth/recover` enforces DB-backed 15-minute failed-attempt rate limiting, returns the same generic error across username/code/used/lockout failures, and on success burns the code, resets the password, clears `must_change_password`, revokes that user's sessions, requires normal login afterward, and logs `auth.recovery_used` without secret detail. `/auth/recovery-codes/regenerate` requires claimed `users.manage` authority, invalidates unused old recovery codes for the selected user/current owner, returns new plaintext codes once, stores hashes only, and logs `auth.recovery_codes_regenerated` without plaintext detail. Claimed login UI exposes `/auth/recover` (validating password confirmation locally, showing generic failure text, and returning to login without auto-login), and `#/security` exposes regeneration with an invalidation warning and show-once clearing after operator confirmation.
* **Security audit events:** Claimed-mode actions writing audit events include owner setup, login success/failure, logout, recovery use/regeneration, user created/updated/disabled/enabled, password reset, roles changed, and session revoked. Broader runtime audit expansion (backup export/restore, config changes, finance/inventory writes, manufacturing runs, and system restart/start-fresh) remains future work.

### Telemetry & Analytics Operations Contract

* **Telemetry boundary & payload rules:** Business analytics remain local to the SQLite DB. BUS Core's optional schema-1.0 client is disclosed on first run, controllable in Settings with meaningful opt-out, bounded, fail-open/non-blocking, and authorized to emit only Lighthouse-allowlisted first-launch, once-per-version release adoption, startup/manual update check, verified update staging, reliability, one-time major-area first-success events and the repeatable restore/import events `restore_attempted`, `restore_completed`, `import_completed` and `import_failed` with the exact schema-1.0 common context. Outbound payloads contain no persistent installation identifier, and module opens, active-day signals, returning-installation measures, sessions, engagement, retention, and cross-day profiles are prohibited. Business and machine-identifying content—including customer, supplier, employee, item, recipe, invoice, quantity, financial, document, raw database, filepath, and machine-fingerprint data—MUST NOT enter product telemetry. The schema-1.0 receiver/migration baseline was deployed and production-verified at Lighthouse 1.27.0 with migration 0015; Lighthouse's own SOT governs its current deployed version, and any BUS Core tag or public release remains owner-controlled.
* **Signal separation:** Update-route `GET` evidence and schema-1.0 product-event `POST` evidence are independent. They MUST NOT be added, substituted, or interpreted as people, authenticated clients, unique installations, adoption, engagement, retention, or per-install completeness.
* **Consent, destination & transport identity:** Product delivery targets immutable `https://lighthouse.buscore.ca/telemetry/v1/events` with `User-Agent: BUS-Core/<VERSION>` (transport product/version identity only—not authentication, a user identifier, or payload tracking) and requires both `telemetry.enabled` and `telemetry.disclosure_acknowledged`. `BUS_DEV=1`, release channel, a custom update-manifest URL, and the public-site `dev_mode` cookie do not suppress or reroute the native client.
* **Local queue, acknowledgement & retry:** `%LOCALAPPDATA%\BUSCore\state\telemetry_state.json`, `telemetry_queue.json` (100-event local queue), and `telemetry_dead_letter.json` (bounded to newest 100 records) are the local delivery authorities; state counters are cumulative and records have no time-based expiry. Completing an event or milestone requires HTTP 2xx plus its exact event ID in `acknowledged_event_ids`. Delivery makes at most three trigger-driven attempts: a worker processes currently eligible events without scheduling itself to wake for future eligibility (requiring a later emit, startup, or explicit internal flush), and shutdown does not flush or join the daemon worker. Disabling telemetry blocks new emits/new flush starts and retains state counters/milestones while attempting best-effort replacement of queue and dead-letter contents with empty arrays; it does not cancel a sender request already in flight.
* **Status route & diagnostic access:** `GET /app/telemetry/status` requires the mode-appropriate session and `settings.read`; it exposes local pending, acknowledged, rejected, dead-letter, last-success, status, and error-category diagnostics without flushing or contacting Lighthouse (request-logged; claimed auth may touch `last_seen_at`, and counts are local evidence rather than a live receiver probe). `OPERATIONS.md` is the required access, side-effect, delivery-proof, `ACCESS_BLOCKED`, and morning-alert runbook: repository reads are the zero-mutation default, direct AppData reads require local-state scope, and starting Core, `GET /app/update/check`, preference writes, internal flushes, and update staging MUST NOT be used as passive probes.
* **Disclosure and status:** The first-run prompt is available to authorized operators. Failed saves must be visible and retryable. Home (header and System Trust panel) and `/transparency.report` MUST report the sender's own effective state, `telemetry_status().enabled`: **On** when consent permits sending (`enabled` and `disclosure_acknowledged`), **Off** otherwise, including an unacknowledged preference, and **Unavailable** when the state cannot be read (including `status_unavailable`) or, on Home, the request fails or the user lacks `settings.read`. The report values are `on`, `off` and `unavailable`, and the report route keeps its own `settings.read` gate. Presentation is neutral. On means consent permits sending, not that anything was delivered; delivery evidence follows `OPERATIONS.md`. Reading either surface MUST NOT change consent, queue or delivery state. `/health` proves only process reachability and public version. **Current exception:** a `config.json` that cannot be read or is not valid JSON is loaded as defaults, so both surfaces show **Off** (consent is not in effect, so nothing is sent) rather than Unavailable. Unavailable covers a stored telemetry value that can be read but is invalid. Changing this means changing the config reader and needs owner approval.

### Instrumentation & Exception Policies

* **Diagnostic Instrumentation Policy:** Temporary diagnostic instrumentation (e.g., debug prints, route dumps) MUST NOT exist in production code. Debug-only tracking variables must be removed before merge.
* **Swallowed Exception Policy:** Empty `except: pass` handlers are not allowed by default. Intentional non-fatal handlers are limited to best-effort cleanup, optional platform/UI behavior, cache invalidation, telemetry-free journal side effects, config/tracker cleanup, and migration/compatibility fallbacks; each must use a narrow exception type where practical plus safe type-only logging or an explanatory comment. Raw exception details, sensitive paths, secrets, tokens, passwords, and DB URLs must not be returned to clients or logged from these paths. Security/auth/write/restore/update failures must fail closed or return controlled errors unless the failure is explicitly non-critical cleanup or an already-missing resource condition. Best-effort telemetry opt-out cleanup failure MUST NOT permit new emits or new flush starts, but an already in-flight sender request is not cancelled and the preference response is not proof that pending/dead-letter clearing writes succeeded.

---

## 11. Testing Levels & Determinism Contracts

### Testing Architecture

* **Pytest Suite (`unit`, `api`, `integration`, `smoke`):** Every collected pytest case carries one primary category—isolated logic and static contract checks (`unit`), HTTP route/validation contracts (`api`), cross-component/persistence/filesystem interactions (`integration`), or representative multi-component capability workflows (`smoke`)—executed in-process with isolated per-test state.
* **Isolated Source Smoke (`scripts/smoke_isolated.ps1` → `scripts/smoke.ps1`):** Requires loopback, a run-specific health response and a scoped URL for every test request. The adapter verifies disposable database and home paths before loading the app. PyInstaller analysis uses a scratch application profile under build/version-info and restores caller settings on exit. Frozen launch checks set BUSCORE_HOME under their own temporary profile. Both helpers clear inherited UI and journal overrides and restore them on exit. The source smoke spawns a disposable out-of-process Uvicorn runtime and exercises canonical `/app/*` HTTP workflows, ledger/FIFO cost propagation, shortage `400` responses, and encrypted backup/restore over loopback TCP.
* **Packaged Executable Launch Smoke (`Assert-LaunchSmoke` in `scripts/build_core.ps1`):** Boots the built PyInstaller onefile executable against isolated demo state and verifies archive extraction, launcher startup, and `/ui/shell.html` serving.
* **Transactional Integrity:** Enforces that manufacturing runs are atomic, restore processes enforce exclusive DB handles, and no partial writes are permitted on shortages.

### Smoke Test Determinism Rule

* Smoke harnesses (`scripts/smoke.ps1`, `scripts/smoke_isolated.ps1`) MUST use canonical `/app/*` endpoints and canonical `quantity_decimal` + `uom` payloads only (no legacy endpoints or deprecated quantity keys), and `scripts/smoke_isolated.ps1` forces a temporary `BUS_DB` path so working databases cannot be mutated.
* Smoke tests MUST NOT auto-adjust stock to recover from failures or retry runs by mutating inventory. Smoke must never alter business state to satisfy expected outcomes.
* Shortage tests MUST use impossible deterministic quantities (e.g., `1000000`) to guarantee shortage regardless of prior test state. Shortage tests MUST execute after successful manufacturing cases in the canonical flow.
* Shared pytest fixtures (`bus_client`) MUST isolate `%LOCALAPPDATA%`, `BUSCORE_HOME`, `BUS_DB`, and journal paths to temporary per-test directories before BUS config or write-state modules load so real operator AppData is never mutated; the local `_httpx_stub` test shim preserves caller-provided `Content-Type` headers.

### UI Contract Audit

* `scripts/ui_contract_audit.py` is the single implementation of the static UI contract audit. `scripts/ui_contract_audit.ps1` and `scripts/ui_contract_audit.sh` are wrappers and MUST NOT carry rules of their own. Python is required. The rules are summarized in the Freeze Notes of `02_API_AND_UI_CONTRACT_MAP.md`.
* Exit codes are `0` for a completed pass, `1` for completed findings and `2` when the audit could not run, including missing Python, a missing `core/ui/js` folder or `core/ui/app.js`, an unreadable or non-UTF-8 source, no source files and a report that cannot be written. An exit of `2` reports no result, and any earlier `reports/ui_contract_audit.md` left in place MUST NOT be read as current.
* The audit is also the only static check of UI network request ownership: direct `fetch` belongs to `js/api.js` and `js/token.js`, apart from the entry script's exact packaged EULA read; `window.fetch` belongs to `js/token.js`; and no UI file may name the legacy `/app/inventory/run` route. It replaces the retired `scripts/ui_phaseA_structural_guard.sh`.
* The audit checks source text only. A pass is not evidence of runtime UI behavior. `.github/workflows/ci.yml` runs it once per workflow run, on the Linux matrix job after Python setup and before dependency installation and tests; exit `1` or `2` fails that job and skips its later steps, while the Windows job continues. CI prints counts only and MUST NOT upload the report, which quotes source lines. The release gate does not run it.
* `reports/ui_contract_audit.md` is generated output. It records the run time and local repository path, is not tracked, and `.gitignore` names that exact path. The audit creates `reports/` when needed.

---

## 12. System Invariants & Non-Compliance Definitions

The following are strictly considered regressions or architectural drift and MUST be corrected immediately upon discovery:

* **Storage & Units:** UI-side unit multipliers, base units stored client-side, storing the count dimension as `ea` base=1, or storing non-integer (float/Decimal) quantities in DB.
* **Costing & Math:** Multiplying `unit_cost_cents` by base quantities, dividing cents by base quantities to derive unit costs, introducing fractional cents, or using float arithmetic for cost math.
* **Manufacturing Logic:** Shortages returning HTTP 200, float quantities in shortage payloads, float calculations in inventory comparisons, partial manufacturing executions on insufficient stock, or manufacturing retrying internally.
* **Architecture:** Business logic inside legacy wrappers, duplicate endpoints lacking deprecation headers, bypassing the canonical service boundary, or using ambiguous quantity variable names (like `qty` or `amount` instead of `qty_base`/`qty_human`).

---

## 13. UI Authority Freeze (fortheemperor)

### Canonical UI Authority Status

* `core/ui/css/app.css` is the canonical styling authority for shared shell, cards, forms, buttons, status, and page composition patterns.
* `core/ui/shell.html` remains primarily structural and route-hosting; meaningful style authority has been substantially reduced via staged migration.
* `core/ui/app.js` and route cards should render semantic class hooks and avoid new inline presentation authority.

### Active Module Standardization Snapshot

* Standardized for presentation authority: settings, contacts/vendors, recipes, finance, logs.
* Partially standardized with scoped deferred work: inventory, manufacturing.

### Legacy/Removal Truth

* Removed dead modules: `core/ui/js/cards/dev.js`, `core/ui/js/cards/fixkit.js`, `core/ui/js/cards/home_donuts.js`, `core/ui/js/cards/organizer.js`, `core/ui/js/cards/tasks.js`, `core/ui/js/cards/tools.js`, `core/ui/js/cards/writes.js`.
* Removed unused backend modules: `core/bus/`, `core/action_cards/planner.py`, `core/audit.py` with `core/audit/`, `core/config.py` and `core/settings/reader.py`. `core.config` is the `core/config/` package, reader settings belong to `core/settings/reader_state.py`, and authentication audit belongs to `core/auth/audit.py`.
* Removed the unreachable console presentation and orchestration modules `core/menu_spec.py`, `core/menu_render.py`, `core/plugins_hub.py`, `core/runtime_state.py`, `core/brand.py`, `core/system_check.py` and `core/config_validate.py`, and the uncalled run-folder and log pruning module `core/retention.py`. None had a runtime caller, so startup, routes and file handling are unchanged. The tray's Show Console action is the launcher's console window and is not part of this removal.
* Removed the provider catalog routes (`/catalog/open`, `/catalog/next`, `/catalog/close`), the index routes (`/index/state`, `/index/status`) and the background indexer in `core/api/http.py`. Startup no longer runs an index check and database import no longer stops or restarts an indexer. Import locking, database handle disposal, file replacement, journal archiving and error responses are unchanged. An existing `data/index_state.json` is left in place and unused. Plugin, reader and local path routes are not part of this removal.
* Removed the unused UI files `core/ui/js/lib/unit-preferences.js` and `core/ui/assets/sidebar-icon-sheet.png`.
* Removed the Google integration surface: `GET /drive/available_drives`, `/settings/google` (`GET`, `POST`, `DELETE`), `/oauth/google/*` and the `auth.google.oauth` and `drive.files.read` capability entries. Startup no longer reads Google secrets. Values saved by earlier versions are preserved; the application has no delete or revoke path, and local storage is separate from authorization at Google. `/capabilities` and `/transparency.report` keep their schemas. Plugin and adapter code is not part of this removal.
* Removed plugin routes and startup discovery: `GET /plugins`, `POST /plugins/{service_id}/read`, `POST /plugins/{pid}/enable`, `POST /probe` and `/ui/plugins/*`. Startup no longer imports code from `plugins/`, `plugins_user/` or `core/plugins_builtin/`, and no owner or customer plugin is supported. User plugin folders and settings files are left in place. `/capabilities` keeps the core `local.files.read` entry and `/transparency.report` reports an empty `enabled_plugins` list. The local reader, organizer and plan routes are unchanged. The sandbox and transform routes remain pending separate review.
* Removed the unused provider adapters (`core/adapters/`), the catalog manager (`core/domain/catalog.py`) and the provider probe (`core/runtime/probe.py`), with their package exports. No runtime code registered or imported them, so routes, capabilities and file access are unchanged. Local file access stays with the reader, organizer and shared path-safety modules.
* Removed the abandoned plugin implementations and template under `plugins/` and `core/plugins_builtin/`. A clean checkout, and an image built from it, carries no plugin implementation. `plugins/__init__.py` stays so the retained sandbox runner resolves the `plugins` name only inside the repository. Routes, reports and the transform response are unchanged; the shipped policy still denies transforms.
* Removed the disconnected legacy launch chain (`core/isolate.py`, `core/plugin_manager.py`, `core/_internal/runtime.py`, `core/plugin_api.py`), the `load_core_config` helper, and the unused plugin registry (`core/registry/plugins_json.py`, `config/plugins.json`). No entry point reached them. Application configuration, policy, capabilities, startup and transform behavior are unchanged. A `core_config.json` file beside the database is left in place; only the removed helper read it. The unused discovery modules and their import allowlist have also been retired. CoreAlpha must ignore plugin directories at startup. The separate sandbox runner and its controls remain in place.
* Removed four hand-run migration scripts that nothing called: `core/appdb/migrations/2025_11_30_int_measurements.py`, `core/appdb/migrations/2025_12_01_ledger_batches.py`, `migrations/2025-11-contacts-flags.sql` and `migrations/2025-12-manufacturing-no-oversell.sql`. Startup never applied their `qty`/`unit` conversion, `ux_movements_source` index or oversell triggers, and nothing replaces them. They remain in commit `ba50b37`.

### Contract-to-Form Parity Truth (Completed Modules)

* Inventory parity remediation completed for documented Step 1 scope (quantity intent correction, sold non-count guard, cents normalization, vendor coercion).
* Contacts parity remediation completed for documented Step 2 scope (name-only required parity, organization controls, role-derivation alignment).
* Manufacturing parity remediation completed for documented Step 3 scope (run quantity input and structured shortage/error display), while ad-hoc UI remains intentionally deferred.
* Recipes parity remediation completed for documented Step 4 scope (item-compatible UOM selection, strict numeric validation, safer backend error rendering, explicit component-row policy).

### Write Gate Authority Finding

* Runtime write blocking is enforced by backend gate authority (`require_write_access` / `require_writes`) with persisted authority via `dev.writes_enabled` and startup runtime resolution.
* Fresh-install default truth is write-enabled unless explicitly overridden by persisted config (`dev.writes_enabled`) or environment read-only controls.
* Active UI does not expose a direct writes toggle control even though persisted authority exists.

### Deferred Follow-on Work (Explicit)

* Small Settings pass: admin/export-restore guard/error-display polish where contract-backed.
* Active Settings UI no longer owns `close_to_tray`; launcher close behavior remains compatibility config only unless explicitly reintroduced.
* Theme control now ships as a UI-only selector in Settings with Forge Dark default, Clean Light, Workshop Slate, and High Contrast variants. It remains presentation-only browser state.
* Update-check display/settings logic cleanup pass (UI behavior/presentation-level only).
* Legacy/quarantine resolution decisions and implementation for remaining deferred cards (`tools`, `backup`).
* UI-vs-backend count-unit authority reconciliation follow-up for `core/ui/js/lib/units.js` vs canonical backend/SOT count base model.

---

## 14. Historical Development Records

* Historical v0.11/v0.12 `SoT DELTA` / `SoT Delta` session records, verification outputs, `2026-04-24` and `2026-04-25` update-milestone records, completed authentication phase narratives, and pre-1.0 / Patch 1A–1D transition logs are archived verbatim in [`docs/history/SOT-DELTAS.md`](docs/history/SOT-DELTAS.md) in the source repository (packaged release bundles ship only this active `SOT.md` at `license/SOT.md`).
* All still-active normative requirements from those historical records are consolidated into Sections 1–13 above. Where any archived record conflicts with this document, this active `SOT.md` governs.
* Do not read `docs/history/SOT-DELTAS.md` during routine development or agent orientation. Consult it only when tracing commit/branch provenance, pre-v1.3 contract evolution, or the origin of a legacy compatibility rule.
