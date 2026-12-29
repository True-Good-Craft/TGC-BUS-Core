# Changelog

## [Unreleased]

### Foxtrot F05 validation error feedback (1.4.4.70)
- Recipe and invoice saves now show actionable validation messages instead of generic `bad_request` / `bad request` when the API rejects a submission in normal runtime mode.
- Both screens now unwrap the normalized error envelope (`detail.message`) and map backend validation codes to clear guidance while keeping entered form data intact for correction, and fall back to a safe generic message on unexpected or unavailable responses.
- Backend API validation rules, error envelopes, persistence semantics, invoice math, stored data and the schema are unchanged. Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.69` to `1.4.4.70`.

### Foxtrot F04 recipe update semantics (1.4.4.69)
- **API compatibility change:** `PUT /app/recipes/{rid}` without `items` (or with `null`) now keeps the components. It had deleted them all, including on a rename or archive. To remove every component, send `"items": []`. A supplied list still replaces them.
- `PUT` now refuses `uom` without `quantity_decimal` (2 kg had become 2 g) and an output of zero or less, including a tiny value such as `0.0004` ea that stores as zero. An unreadable quantity or a unit of the wrong dimension is now `400` instead of `500`. A refused request changes nothing.
- `POST`, stored records and the schema are unchanged, and no record is repaired. Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.68` to `1.4.4.69`.

### Foxtrot F04 recipe editor data preservation (1.4.4.68)
- Opening `#/recipes/<id>` directly now loads the full recipe. It had shown no components, so adding one and saving replaced all the stored ones.
- Saved notes now show in the editor. Typing had replaced them unseen. You can now clear a note.
- While a recipe is loading, or after loading fails, there is nothing to save. A late reply no longer replaces the recipe you have since opened, and a second save after "Saved" no longer sends the old values.
- An unchanged save keeps the stored name, note and component order values. Archived items a recipe already uses are shown, and `mc` quantities display exactly.
- The list API, stored data and the schema are unchanged. Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.67` to `1.4.4.68`.

### Foxtrot F03 invoice line units (1.4.4.67)
- The invoice line editor now offers mg, mm2, m3, cm3 and mm3. Editing a job-derived line in one of these units had opened with no unit, and Save was refused. An unchanged save keeps the quantity, unit, price and totals.
- A copied line that has one of these units but no quantity is no longer saved with its unit silently removed. Save is now refused until you clear the unit or enter a quantity, as it already was for units such as g and ea.
- Invoice validation, draft-only editing, stored data and the schema are unchanged. Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.66` to `1.4.4.67`.

### Foxtrot CF-02 telemetry status reporting (1.4.4.66)
- Home and `/transparency.report` now show the actual telemetry state instead of always saying off: On, Off or Unavailable. On means your choice permits sharing, not that anything was delivered. An unacknowledged choice shows Off. Unavailable means the state could not be read or your account may not read it. One exception: if the settings file itself cannot be read or is not valid JSON, it is loaded as defaults and shows Off.
- The Home row is now shown neutrally for every value.
- Consent, permissions, collection, queueing and delivery are unchanged, as is the Settings screen. Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.65` to `1.4.4.66`.

### Foxtrot CF-01 exact quantity read-back (1.4.4.65)
- Stored quantities now read back exactly. They had been rounded to two decimals, so 0.125 kg read as 0.12, saving an unchanged recipe changed its quantities, and an invoice made from a job billed the rounded quantity (too little or too much).
- This covers recipes, stock on hand, ledger history and job-derived invoice lines. Values that were already exact keep the same format. Returned strings can now have more than two decimals.
- The invoice line form accepts any fractional quantity.
- Stored base quantities, write rounding, money rounding and the schema are unchanged, with no migration. Records already saved with rounded figures are not corrected.
- `SOT.md` §4 now states the read-back rule. Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.64` to `1.4.4.65`.

### Echo PR 575 release test fixture (1.4.4.64)
- The disposable repository used by the release preflight and handoff tests now supplies notice texts for code inside the Python runtime as placeholders marked synthetic, for whichever interpreter runs the tests. It had copied the Windows evidence for CPython 3.11.9, so 33 tests that need a releasable source failed on Linux, which runs 3.12.
- New tests check that missing and mismatched inputs are still refused, and that the tracked evidence is still refused for another interpreter.
- Tests and documentation only. The notice collector, preflight, build and gate scripts, tracked notice evidence, dependency locks, signing rules and CI are unchanged. Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.63` to `1.4.4.64`.

### Echo E08 repository governance (1.4.4.63)
- Established branch, worktree and pull request lifecycle rules with separate publication approval.
- Documented when complete CI results on the reviewed revision satisfy full-suite verification for documentation and CI wiring.

### Echo CI UI contract audit (1.4.4.62)
- CI now runs `scripts/ui_contract_audit.py` once per workflow run, in the Linux job before dependencies and tests. Findings, or an audit that cannot run, fail that job. The report is not uploaded.
- Triggers, permissions, job names, tests, release and publication are unchanged. No application behavior changed. Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.61` to `1.4.4.62`.

### Echo Docker build context (1.4.4.61)
- Excluded local environments, test workspaces, databases, backups, private plugin files and common key formats from the Docker build context. Existing images and runtime volumes are unchanged.

### Echo C4 one UI contract audit (1.4.4.60)
- `scripts/ui_contract_audit.py` now carries the checks of the old structural guard: direct `fetch` and `window.fetch` ownership, the legacy `/app/inventory/run` route, `raw_qty` and prefixed quantity keys (including in `app.js`), and a default `ea` unit in cards. Conversion signatures are listed without failing the audit. A missing `core/ui/app.js` now stops the audit with exit `2`.
- Removed `scripts/ui_phaseA_structural_guard.sh`, which nothing ran. It remains in commit `a043c7f`.
- No UI or application behavior changed, and the audit is still not part of CI or the release gate. Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.59` to `1.4.4.60`.

### Echo C3 Known Limits and historical cleanup (1.4.4.59)
- The page behind **Known Limits** on Home now opens with the current limits of BUS Core 1.4.4 and ways around them, covering sign-in, jobs, invoices, inventory, Home and backups. The maintainer worksheet follows it under its own heading, now with sign-in, jobs and invoice steps; every box is still unchecked. The link and the screens are unchanged.
- Removed `docs/releases/lazorallthecore-community-polish.md`, which had been folded into the [1.3.2 release notes](docs/releases/v1.3.2.md). It remains in commit `a043c7f`.
- No application behavior changed. Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.58` to `1.4.4.59`.

### Echo C2 executable size trial (1.4.4.58)
- Excluded `pytest`, `_pytest` and `pygments` from the Windows executable. The release environment installs them for the test run, and only optional imports in `httpx` and `anyio` reached them.
- The application started on a disposable database and ran an update check through a fake transport with the three made unimportable. No build has run, so the size change, the packed module list and a packaged start are not yet confirmed. Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.57` to `1.4.4.58`.

### Echo C2 notice texts and early check (1.4.4.57)
- Added the upstream licence and notice texts for the code that ships without package metadata: the runtime's OpenSSL, SQLite, Expat, zlib, libmpdec and XZ, OpenSSL 4.0.1 and the Rust crates and standard library inside `cryptography` and `pydantic-core`. They are under `scripts/notice_sources/`, byte for byte, with hashes and origins.
- The source preflight and plan mode now check those inputs without a build. Unconfirmed evidence is listed, not hidden. The check of the finished build is unchanged and no build has run yet. Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.56` to `1.4.4.57`.

### Echo C2 image metadata and credit (1.4.4.56)
- Removed the design-tool text metadata, which carried account identifiers, from seven sidebar icons. Image data, size, density and transparency are unchanged. Earlier releases and Git history still hold the old files.
- Added the artwork credit to the maintainer notice. Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.55` to `1.4.4.56`.

### Echo C2 Windows third-party notices (1.4.4.55)
- A bundled Windows build now collects the licence and notice texts of what it actually packs into `license/third-party/` in the ZIP, offline and unchanged, and ZIP verification rejects missing, altered or unlisted notices and more than 256 entries.
- A signed build now stops before signing when required notice evidence is missing or mismatched. No texts are supplied yet for some runtime and compiled libraries, so the next signed build stops until they are.
- Existing distributed documents, signing and update handoff are unchanged. No build was run. Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.54` to `1.4.4.55`.

### Echo C1 follow-up: archive flag upgrade and migration retirement (1.4.4.54)
- Startup now adds `items.is_archived` to a database created before 0.12.0, with the model's non-null false default. Before this, item and recipe requests on such a database failed. Existing rows and values are kept. This sets no supported-version floor and converts nothing else.
- Removed four hand-run migration scripts that nothing called (two under `core/appdb/migrations/`, two SQL files under `migrations/`). Startup never ran them; they remain in commit `ba50b37`. `core/appdb/ensure.py` is held.
- Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.53` to `1.4.4.54`.

### Echo C1 test isolation (1.4.4.53)
- Load the authentication store after the test client resets the database models so the two account-state checks can run independently of test collection order.

### Echo C1 upgrade and restore evidence (1.4.4.52)
- Added tests showing that a synthetic database with the 1.4.2 to 1.4.4 schema needs no schema change, keeps its rows across two startups, and survives a backup, restore and restart. Added the frozen schema fixture they use.
- Tests only. No application, schema or migration change, no new supported-version floor, and public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.51` to `1.4.4.52`.

### Echo B6 discovery cleanup (1.4.4.51)
- Removed the disconnected plugin discovery modules and their import allowlist. Replaced loader-only tests with a startup check using a discoverable sample plugin. The separate transform sandbox and Windows release signing are unchanged.

### Repository hygiene, Echo B6 second batch (1.4.4.50)
- Removed the disconnected legacy plugin launcher, loader, runtime and API modules, the `load_core_config` helper, and the unused plugin registry module and `config/plugins.json`. Nothing reached them; no behavior changes.
- The newer plugin loader, security controls and their tests are unchanged and await separate review.
- Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.49` to `1.4.4.50`.

### Repository hygiene, Echo B6 first batch (1.4.4.49)
- Removed the abandoned plugin implementations and template in `plugins/` and `core/plugins_builtin/`. Nothing loaded them; no behavior changes.
- Kept the `plugins/__init__.py` package marker for the retained sandbox runner. Plugin loader modules are not retired in this batch.
- Corrected the transparency report and configuration wording in the current maps and data lifecycle notes.
- Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.48` to `1.4.4.49`.

### Repository hygiene, Echo B5e (1.4.4.48)
- Removed the unused provider adapters in `core/adapters/`, the catalog manager and the provider probe, with the `CatalogManager` and `PROBE_TIMEOUT_SEC` exports. Nothing in the application used them; no behavior changes.
- Retired the four containment tests of the removed filesystem helper. The selector tests now use `tests/test_path_safety.py` and `core/utils/pathsafe.py` at the same tiers.
- Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.47` to `1.4.4.48`.

### Repository hygiene, Echo B5d (1.4.4.47)
- **Plugins are no longer loaded.** Startup does not discover or run code from `plugins/`, `plugins_user/` or the built-in plugin folders. A plugin placed there has no effect.
- **Removed API routes:** `GET /plugins`, `POST /plugins/{service_id}/read`, `POST /plugins/{pid}/enable`, `POST /probe` and `/ui/plugins/*`. No screen called them.
- `/capabilities` and `/transparency.report` keep their shape; the enabled-plugin list is empty. The local reader, organizer, plan, import and transform routes behave as before.
- Plugin folders and settings files are left in place. Loader modules, plugin trees and the sandbox and transform routes are held for separate review.
- Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.46` to `1.4.4.47`.

### Echo B5c API coverage (1.4.4.46)
- Retired three tests of the removed Google delete and revoke handlers. The OpenAPI check now verifies that Google routes are absent and local drive discovery and both reporting endpoints remain documented.

### Repository hygiene, Echo B5c (1.4.4.45)
- **Removed API routes:** `GET /drive/available_drives`, `GET`/`POST`/`DELETE /settings/google`, `POST /oauth/google/start`, `GET /oauth/google/callback`, `POST /oauth/google/revoke` and `GET /oauth/google/status`. No screen called them.
- **You can no longer delete or revoke Google values in BUS Core.** A client ID, client secret and refresh token saved earlier are left in local secret storage and are no longer read at startup. Local storage is separate from authorization at Google: revoke access from the Google account's third-party connections page.
- `/capabilities` and `/transparency.report` keep their shape and no longer list the Google sign-in or Drive entries.
- Removed the Google status parameter from the session-contract test; its assertions and the `/policy` case are unchanged.
- Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.44` to `1.4.4.45`.

### Echo UI cleanup (1.4.4.44)
- Removed the dormant JavaScript router and its three unused route files. Added checks for live route normalization and extended session coverage to GET /policy.

### Repository hygiene, Echo B5 first batch (1.4.4.43)
- **Removed API routes:** `POST /catalog/open`, `POST /catalog/next`, `POST /catalog/close`, `GET /index/state`, `POST /index/state` and `GET /index/status`. No screen called them. Anyone calling them directly now gets no such route. The three catalog routes already failed with a server error.
- Retired the background indexer and its startup and shutdown steps. No indexing provider was registered, so it had nothing to index. Database import no longer stops and restarts it; locking, handle disposal, file replacement, journal archiving and error responses are unchanged.
- An existing `data/index_state.json` is not deleted, read or written. `BUS_DISABLE_INDEX` no longer has any effect.
- Removed two unused UI files, `js/lib/unit-preferences.js` and `assets/sidebar-icon-sheet.png`.
- Removed indexer-only test setup. No assertion changed.
- Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.42` to `1.4.4.43`.

### Repository hygiene, Echo B3 and B4 (1.4.4.42)
- Retired the old console menu and plugin hub (`core/menu_spec.py`, `core/menu_render.py`, `core/plugins_hub.py`) and the modules only they or nothing used (`core/runtime_state.py`, `core/brand.py`, `core/system_check.py`, `core/config_validate.py`). No entry point ran them. The tray's Show Console action is unchanged.
- Retired `core/retention.py`, which pruned old run folders and truncated logs but had no caller. Removing it changes no pruning behavior and deletes no data.
- Retired `tests/test_retention.py` (two tests) with it. The test selector and its tests no longer use retention as an example owner; one parameter case is gone.
- Kept `load_core_config`, `core/plugin_manager.py`, `core/plugin_api.py` and `core/_internal/runtime.py`: they are tied to the isolation, signing and permission code held for separate review. Stored files are unchanged, including `data/plugins_state.json`, which is still read.
- Registered routes and the API schema's operation list were the same before and after. Retired files remain in Git history at commit `cf660f2`.
- Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.41` to `1.4.4.42`.

### Repository hygiene, Echo Wave B first batch (1.4.4.41)
- Retired the command dispatcher (`core/bus/`) and its action card planner (`core/action_cards/planner.py`). The dispatcher could not be imported and nothing loaded it. The action card model stays because `core/policy/approvals.py` imports it.
- Retired `core/audit.py` and the empty `core/audit/` package. Their only importer was the dispatcher. Authentication audit (`core/auth/audit.py`) is unchanged.
- Retired two modules that duplicated active ones: `core/config.py`, which the `core.config` package always shadowed, and `core/settings/reader.py`, whose two functions `core.settings` no longer re-exports. Active settings code, paths and stored files are unchanged.
- Registered routes and the API schema's operation list were the same before and after. Retired files remain in Git history at commit `d20a77f`.
- Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.40` to `1.4.4.41`.

### Repository hygiene, Echo Wave A (1.4.4.40)
- Moved the four local-root containment tests from `core/adapters/fs/` to `tests/test_provider_paths.py`, unchanged. The test selector no longer special-cases the old path.
- Retired `tests/test_master_index.py` and `tests/test_sheets_index.py`. They imported `tgc` modules that are not in the repository, so their 19 test definitions never ran.
- Retired three unused development helpers: `scripts/validate_finance_flow.py`, `scripts/verify_db.ps1` and `scripts/db_reset.py`. `core/appdb/ensure.py` and all databases and migrations are unchanged.
- The UI contract audit report is no longer tracked. The audit still writes `reports/ui_contract_audit.md`.
- `.gitignore` now covers SQLite sidecar files, `data/index_state.json`, its temporary file, `data/settings_plugins.json` and the audit report.
- Retired files remain in Git history; commit `d20a77f` holds the last copy of each.
- No product behavior, workflow or build change. Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.39` to `1.4.4.40`.

### Windows fixture environment (1.4.4.39)
- Run launcher recorder tests from temporary PowerShell files with the same Windows environment isolation as the missing-environment tests. Retain all checks and timeout bounds.

### Windows launcher test stability (1.4.4.38)
- Isolate the optional Git scan in the disposable launcher fixtures. Close standard input and use the same bounded Windows startup timeout across cases. Database and launcher assertions are unchanged.

### Packaging analysis isolation (1.4.4.37)
- Redirect application state created by PyInstaller analysis to a scratch profile and restore the caller environment even if analysis fails.

### Isolate smoke verification (1.4.4.36)
- The isolated source helper checks disposable paths and a per-run health marker before sending smoke requests under a unique loopback URL prefix.
- The frozen launch check sets BUSCORE_HOME to its own profile. Both helpers clear inherited journal and UI overrides for the child and restore them on exit.

### Gate receipt and publication handoff (1.4.4.35)
- A passed `release-check.ps1 -Release` writes a receipt beside the build record, after its last check. Each release attempt first renames an earlier receipt, so a failed attempt leaves none in place. Direct builds, plans and unsigned gates write none.
- `scripts/release_distribution.py handoff` compares the receipt, record, artifact bytes and `HEAD`, then writes a request under the ignored `publication/<VERSION>/`. It publishes and contacts nothing, and a request is not an approval.
- Checked with disposable repositories and stand-ins only. No real gate, build or signing was run. Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.34` to `1.4.4.35`.

### Offline distribution check (1.4.4.34)
- `scripts/release_distribution.py verify` compares a release's build record, tag, release metadata, manifest and downloaded ZIP from saved files. It keeps conflicting, missing, stale and superseded evidence apart, and a release without a build record can never pass.
- It makes no requests and verifies no signature. Tested with synthetic files only; the hosted formats are not yet confirmed. Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.33` to `1.4.4.34`.

### Stricter build entry points (1.4.4.33)
- `scripts/build_core.ps1` refuses unknown switches, so a misspelling such as `-Relese` no longer produces an unsigned build that reports success. Signed builds also refuse `-Name`, `-Company`, `-Product` and `-Desc`, as they already refused `-Version`.
- An unsigned bundle is now `dist/BUS-Core-<VERSION>-unsigned.zip`. Only a signed build writes the public release name. The build record check follows the same names.
- The two agent briefs no longer say that a push to `main` publishes Docker images or that a build replaces `dist/`. The release flow document lists the phases and commands.
- Checked with disposable repositories and stand-ins only. No real build or signing was run. Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.32` to `1.4.4.33`.

### Release checks for every signed build (1.4.4.32)
- `scripts/build_core.ps1 -Sign` without `-Bundle` now gets the same checks as `-Release`: it also refuses a `v<VERSION>` tag at another commit, a missing `[VERSION]` changelog section and entries under `[Unreleased]`. The preflight's separate `signed` mode is removed.
- Checked with disposable repositories and a stand-in interpreter only. No real build or signing was run. Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.31` to `1.4.4.32`.

### Read-only release plan (1.4.4.31)
- `scripts/release-check.ps1 -Plan [-Release] [-TraceBase <revision>]` reports blockers, proposed checks, output effects, needed approvals and the evidence that still needs execution, then exits before any setup. Exit code 0 is ready, 1 blocked and 2 unable to determine.
- It writes nothing. There is no resume feature.
- Checked with disposable repositories and a stand-in interpreter only. The plan was not run against the real checkout. Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.30` to `1.4.4.31`.

### Windows build record (1.4.4.30)
- A successful build now writes `dist/BUS-Core-<version>.build.json` beside the artifacts: source commit and state, trace base, versions, lock digest, tool versions, and the size, SHA-256 and signature status of each artifact.
- The build reads the source again before writing it, and fails without a record if the source changed, a signature status contradicts the build or the ZIP holds a different executable.
- Checked with synthetic outputs and disposable repositories only. No real build was run. Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.29` to `1.4.4.30`.

### Source preflight and release trace base (1.4.4.29)
- Added `scripts/release_preflight.py`, a read-only check that `scripts/release-check.ps1` and `scripts/build_core.ps1` run before any install, write or cleanup.
- `-Sign` and `-Release` now refuse a dirty or hidden working-tree state, ignored files in bundled folders, shallow or missing history, a failed change trace, and failed version mirror or lock checks. Release outputs also require an unused `v<VERSION>` tag, a `[VERSION]` changelog section and an empty `[Unreleased]`. Unsigned builds warn and continue.
- The change trace now compares the highest stable tag below `VERSION` with `HEAD`, or the revision given to the new `-TraceBase` parameter. Before, it compared nothing on a clean checkout.
- The release gate also runs `sync_version.py check` and `refresh_locks.py check`.
- Checked with disposable repositories and a stand-in interpreter only. The real gate and build were not run. Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.28` to `1.4.4.29`.

### Release operator sequence (1.4.4.28)
- The release flow document now lists the owner decisions and operator steps for a Windows release, separates unsigned bundles from signed release outputs that share a file name, and says what to do after a failure. There is no resume.
- Publication safeguards (F62) are recorded as unresolved.
- `CONTRIBUTING.md` no longer says that a push to `main` publishes Docker images.
- Documentation only. Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.27` to `1.4.4.28`.

### Windows build metadata, prior outputs and archive checks (1.4.4.27)
- The build writes its Windows version file to `build/version-info/` and no longer rewrites the tracked `scripts/_win_version_info.txt`. `BUS-Core.spec` reads the file named by `BUSCORE_VERSION_FILE`, or the tracked file in a direct spec build, and fails if the named file is missing.
- The build now reads the versioned executable's version resource and stops if the numeric or text fields are absent or differ from the generated file.
- `-Version` is for unsigned development builds. `-Release` and `-Sign` now refuse it.
- A non-empty `dist/` is moved to `dist-previous/<UTC time>/` instead of being deleted. `-DiscardPriorOutputs`, also on `release-check.ps1`, discards the current `dist/` only. The build stops on a link or junction, a failed move or a failed cleanup.
- Removed a repeated inspection of the unsigned executable. The ZIP entry rules now live in `scripts/verify_release_artifact.py`, which also refuses repeated and case-variant required entries and extra empty folders.
- Checked with offline fixtures only. No real build was run. Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.26` to `1.4.4.27`.

### Windows path properties and offline update checks (1.4.4.26)
- Generate valid Windows filenames for positive filesystem properties. Keep hostile payload and traversal inputs unrestricted by the filename filter.
- Stub manifest transport in the update contract and owner permission tests. Both tests require the service to reach the stub.
- Clarify development database scope and warn against running write-producing smoke checks on normal application data.

### Retired the launch helper's -Smoke switch (1.4.4.25)
- `scripts/launch.ps1 -Smoke` now exits 1 with guidance before changing anything or checking Python, also with `-Quiet`, `-DbPath` or `-Reload`. `-Smoke:$false` launches as before.
- The old check ran `smoke.ps1` only after the helper's own server had stopped, so it could not test that server and could reach another one on the same port.
- Use `scripts/smoke_isolated.ps1`, which runs against a temporary database. Normal helper launches, database selection, the isolated helper and `smoke.ps1` are unchanged. Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.24` to `1.4.4.25`.

### Development database selection (1.4.4.24)
- scripts/launch.ps1 now passes an absolute BUS_DB to the server, preferring -DbPath over inherited BUS_DB and otherwise using the repository data/app.db. The previous helper could silently use the normal application database.
- The helper restores BUS_DB on exit. Native startup, isolated smoke and the order of -Smoke checks are unchanged.

### Prepared Windows environment for smoke and dev helpers (1.4.4.23)
- `scripts/launch.ps1` no longer creates `.venv` or installs packages. It stops with setup steps unless the repository `.venv` can import `fastapi` and `uvicorn`, also under `-Quiet`. An existing `.venv\.req.hash` is left in place and ignored.
- `scripts/smoke_isolated.ps1`, and so `run-smoke.bat`, starts the server directly from that `.venv`, or from `-PythonPath`, after the same check and with `PYTHONUTF8=1`.
- The launcher's missing-dependency message now points to the prepared environment instructions instead of an unhashed install.
- Documented one-time setup, reinstalling after lock changes, the limits of the check and the tested Python versions in `README.md`, `docs/windows-runbook.md`, `CONTRIBUTING.md` and `SOT.md` section 2.
- Database selection and `-Smoke` ordering in `launch.ps1` are unchanged and recorded as open limits. No dependency, lock or workflow changed. Neither helper was run against a real environment. Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.22` to `1.4.4.23`.

### Stop CI on a failed locked install (1.4.4.22)
- Use Bash with immediate error handling for the shared Windows and Linux install step. A later successful pip check can no longer hide a failed runtime or test install.
- Added a workflow regression check. Package inputs, locks and public version remain unchanged.

### Dependency lock refresh tool (1.4.4.21)
- Added `scripts/refresh_locks.py` with an offline `check`, and `preview` and `apply` modes that resolve all five locks with uv 0.11.33 against one cutoff, validate them together, and keep existing pins unless an upgrade is named.
- Replaced copied version numbers in the dependency and release build contract tests with input-to-lock checks. Required package names, exact pins, target-specific presence and absence, hashes and the workflow assertions are still checked, and a new test keeps the `pyproject.toml` build pins in step with `requirements-build.txt`.
- Updated `docs/dependency-management.md` and `SOT.md` section 3.
- No input, lock, workflow or dependency changed. `preview` and `apply` have only run against a fake resolver. Public version 1.4.4 is unchanged. Internal revision advanced from `1.4.4.20` to `1.4.4.21`.

### Docker publication (1.4.4.20)
- Pull requests build the image without publishing. Merging to main no longer updates GHCR.
- The owner manually publishes latest and a commit SHA tag from main. Configure the repository Actions variable `BUS_CORE_DOCKER_PUBLISHER` with the owner's GitHub login before first use.

### One shared UI contract audit (1.4.4.19)
- Replaced the separate PowerShell and Bash audit rules with `scripts/ui_contract_audit.py`. `scripts/ui_contract_audit.ps1` and `scripts/ui_contract_audit.sh` keep their names and report path and are now wrappers. Python is required.
- Exit codes are now `0` pass, `1` findings and `2` could not run. A missing or unreadable source no longer passes.
- The Bash entry point now runs the auth endpoint containment check, and its payload-key check excludes only `token.js`, as the PowerShell audit did.
- The report follows the PowerShell layout, lists the rules instead of search commands, sorts matches and keeps matched source text unaltered.
- Added tests for the rules, both wrappers and containment. No rule or scanned folder was added; the structural guard, UI and CI are unchanged.
- Application behavior and public version 1.4.4 are unchanged. Internal revision advanced from `1.4.4.18` to `1.4.4.19`.

### Release documentation hygiene and drift checks (1.4.4.18)
- Relabelled the second `Unreleased` heading in this file as historical development notes, keeping its contents, and removed the relative "Previous Release" label from 1.0.3.
- Removed the outdated "What Changed Since Laser Everything" section, the screenshot-refresh notice and the then empty Interface Gallery heading from `README.md`.
- Removed two redundant product version numbers from `SOT.md` prose and set its `Updated` date to the date of this edit. No application policy changed.
- Added two read-only checks to `tests/test_version_drift.py`: outdated current `BUS Core vX.Y.Z` claims in `README.md` and `SOT.md`, and exactly one leading `Unreleased` heading in this file. Release headings are not compared with `VERSION`, and neither check says whether a version is published.
- Application behavior and public version 1.4.4 are unchanged. Internal revision advanced from `1.4.4.17` to `1.4.4.18`.

### Public version synchronization (1.4.4.17)
- Added `scripts/sync_version.py` with read-only `check` and `preview` modes and an explicit `apply` mode for the public version mirrors of `core/version.py` `VERSION`. It changes only stale values and writes nothing when a value is missing, repeated or malformed.
- Added fixture tests, including one that checks the repository's own mirrors, so the full suite now fails on stale Windows `filevers` or `prodvers` values. Updated `SOT.md` §3.
- Mirror values, validators, workflows, build scripts and application behavior are unchanged. Public version remains 1.4.4. Internal revision advanced from `1.4.4.16` to `1.4.4.17`.

### Version authority documentation (1.4.4.16)
- Documented `core/version.py` as the sole version authority, the `.0` start for each new public version, the public version mirrors and their checks, and the Windows version metadata file as a build-written mirror.
- Documentation only. Mirrors, checks, workflows and application behavior are unchanged. Public version remains 1.4.4. Internal revision advanced from `1.4.4.15` to `1.4.4.16`.

### Pin-only update trace exception (1.4.4.15)
- The change-trace guard no longer requires a changelog entry or internal revision advance when every changed path is a pure version-pin update: job-step `uses:` pins in `ci.yml` and `governance-guard.yml`, and exact `[build-system] requires` pins in `pyproject.toml`, each advancing within the same major. Mixed, ambiguous or structural changes and all other files follow the existing rules. Author identity is not used.
- Test layers: text-matching rules are unit tests of the guard's own functions (`tests/test_validate_change_trace_pins.py`); eligibility, Git states and the wiring to those rules are tested end to end in disposable repositories.
- Added positive and negative fixture tests, aligned `AGENTS.md` §6 with the exception and updated `SOT.md` §3. Workflows, dependencies, Dependabot settings and application behavior are unchanged. Public version remains 1.4.4. Internal revision advanced from `1.4.4.14` to `1.4.4.15`.

### Internal revision increase enforcement (1.4.4.14)
- The change-trace guard now compares `INTERNAL_VERSION` values. A code or control-surface change fails unless the revision is numerically greater than the baseline, so an unchanged, lower or comment-only edit of `core/version.py` no longer passes. Both paths of a moved file count.
- Both version guards read the values without executing the file, reject missing, duplicate, malformed or unreadable assignments, and require `INTERNAL_VERSION` to extend `VERSION`.
- Added behaviour tests on disposable Git repositories and updated `SOT.md` §3. Application behavior and public version 1.4.4 remain unchanged. Internal revision advanced from `1.4.4.13` to `1.4.4.14`.

### Local test selection and security checks (1.4.4.13)
- Documented risk-based local checks and added an advisory path-based test selector with a full-suite fallback for unknown coverage. Existing smoke classifications and release gates remain in place.
- Consolidated Bandit reporting and enforcement into one scan. Low findings remain visible. Medium and High findings, invalid results and scan errors block the check. Dependency audits are unchanged.
- Added unit coverage for both scripts. Application behavior, fixture isolation and public version 1.4.4 remain unchanged.

### Smoke test classification reconciliation (1.4.4.12)
- Reclassified the two genuine representative end-to-end pytest capability workflows (`tests/smoke/test_lazorallthecore_workflow.py::test_lazorallthecore_first_workflow_smoke` and `tests/backup/test_smoke_backup_restore.py::test_export_preview_commit_restores_and_archives`) from `integration` to `smoke`, retaining `integration` on ORM-seeded manufacturing persistence checks (`tests/smoke/test_manufacturing_flow.py`) and the `#`-character URI path regression (`tests/backup/test_smoke_backup_restore.py::test_export_preview_commit_handles_uri_reserved_appdata_path`) and keeping static smoke-script checks (`tests/test_smoke_isolation_contract.py`) as `unit`.
- Updated `docs/TESTING_POLICY.md`, `SOT.md` §§3 and 11, `tests/RUNNING_TESTS.md`, and `tests/TEST_PLAN.md` to distinguish `integration`, in-process `pytest.mark.smoke`, out-of-process isolated source smoke (`scripts/smoke_isolated.ps1`), and packaged executable launch smoke (`Assert-LaunchSmoke`), preserving advisory marker status and unchanged CI/release gates.
- No test assertions, test IDs, fixture behavior, smoke harnesses, or application behavior changed. Internal revision advanced from `1.4.4.11` to `1.4.4.12`. Public version remains `1.4.4`.

### Test classification (1.4.4.11)
- Added primary pytest categories to 52 previously unmarked files under `tests/` and `core/adapters/fs/test_provider_paths.py`. Mixed modules use per-test markers. Updated the testing policy and SOT §3 to preserve risk-based selection and full CI coverage.
- No test assertions, fixture behavior, smoke classifications or application behavior changed. Internal revision advanced from `1.4.4.10` to `1.4.4.11`. Public version remains `1.4.4`.

### Telemetry consent and disclosures (1.4.4.10)
- Retained and authorized the four repeatable restore/import events. Updated the first-run and Settings disclosures, packaged privacy notice and document checks. Opt-out blocks new emissions and flush starts. Cleanup is best effort and an active batch can continue.
- Claimed users need `settings.manage` to change the installation preference. Status remains readable with `settings.read`. Authorized opt-out and unclaimed access remain available with business writes disabled. General Settings saves no longer submit the preference. Disclosure failures are visible.
- Updated SOT §§7 and 10, the API and architecture references, operator guidance and regression tests. Internal revision advanced from `1.4.4.9` to `1.4.4.10`. Public version remains `1.4.4`.

### Public documentation alignment (1.4.4.9)
- Updated `README.md` for packaged and source Windows setup, persistent Docker storage, account setup, job and invoice boundaries, backups and separate update/telemetry controls.
- Aligned `SECURITY.md` with local access and CI audit coverage and `CONTRIBUTING.md` with the task-specific reading policy. No runtime, legal document or external service changes.
- Advanced the internal revision from `1.4.4.8` to `1.4.4.9`. Public version remains `1.4.4`.

### Task-specific reading policy (1.4.4.8)
- Updated `AGENTS.md` §2 to route work by domain and linked it from `SOT.md` §3. Agents combine relevant sections for cross-domain work and expand their reading when scope changes. Full diagnostic and Windows build prerequisites, authority order, approval gates and conflict handling remain in force.
- Advanced the internal revision from `1.4.4.7` to `1.4.4.8`. Public version remains `1.4.4`. No application behavior change.

### Architecture map consolidation (1.4.4.7)
- Made `01_SYSTEM_MAP.md` the navigation index for runtime components, state, enforcement and delivery. Consolidated repeated auth descriptions in maps 03 and 04, moved the enforcement table under its own heading and separated cache verification stages from publication rules in map 05.
- Kept the A05 API contract and route index, domain rules, reading requirements and document checks unchanged. Internal revision advanced from `1.4.4.6` to `1.4.4.7`. Public version remains `1.4.4`. No behavior change.

### API contract reconciliation (1.4.4.6)
- Reconciled 162 distinct application method/path pairs in `API_CONTRACT.md` and `02_API_AND_UI_CONTRACT_MAP.md`. Separated detailed contracts from route and SPA discovery, including authentication, account management, finance CSV export and compatibility routes. Preserved the ten Jobs contracts.
- Aligned the API references in `01_SYSTEM_MAP.md` and `05_RELEASE_UPDATE_AND_DEPLOYMENT_FLOW.md`. Recorded registration order, legacy inventory, operational permission and export date risks for independent review.
- Advanced `INTERNAL_VERSION` from `1.4.4.5` to `1.4.4.6`. Public `VERSION` remains `1.4.4`. No behavior change.

### Jobs authority and transaction governance (1.4.4.5)
- Updated `SOT.md` Section 6 to establish explicit route-or-domain-service transaction ownership and subordinate helper composability (D6), recording verified owners alongside pre-commit `inventory.jsonl`, implicit rollback, and concurrent sequence/payment handling discrepancies.
- Documented implemented Jobs work-commitment authority, lifecycle/quantity invariants, read-only Home Jobs Pressure boundaries, and unapproved implementation discrepancies (D1–D5, D7–D8) in `SOT.md` Section 9, all 10 `/app/jobs*` endpoints in `API_CONTRACT.md`, and synchronized index entries across `01_SYSTEM_MAP.md`–`04_SECURITY_TRUST_AND_OPERATIONS.md`.
- Archived `docs/plans/JOB_TRACKING_RESEARCH_AND_IMPLEMENTATION_PLAN.md` to `docs/history/JOB_TRACKING_RESEARCH_AND_IMPLEMENTATION_PLAN.md` with a non-authoritative provenance header preserving historical research, unimplemented Phases 3–6, and original proposals verbatim.
- Bumped `INTERNAL_VERSION` from `1.4.4.4` to `1.4.4.5`; public `VERSION` remains `1.4.4` and runtime behavior is unchanged.

### Internal SOT consolidation (1.4.4.4)
- Established sequential top-level section numbering (`1`–`14`) in `SOT.md`, resolving the duplicate Section 4 heading and updating internal references and archived provenance pointers in `docs/history/`.
- Consolidated duplicated telemetry, release/update (`Release and Update Boundary`, `Update Check System`, `Secure Update Foundation`), and authentication (`User Accounts & Claimed Owner Security Model`) contracts in `SOT.md` into single authoritative sections with cross-references while preserving all active requirements, drift notes, and automated document-truth assertions.
- Preserved completed authentication phase-rollout and `2026-04-25` secure-update milestone narratives verbatim in `docs/history/SOT-DELTAS.md`.
- Bumped `INTERNAL_VERSION` from `1.4.4.3` to `1.4.4.4`; public `VERSION` remains `1.4.4` and runtime behavior is unchanged.

### Historical documentation consolidation (1.4.4.3)
- Archived superseded historical documents (`docs/LEDGER.md`, `docs/recipes-unit-aware.md`, `docs/ui_phaseA_postwork.md`, `docs/capabilities.md`, `docs/security/2026-08-25-vulnerability-remediation.md`) into `docs/history/` with provenance and current-authority headers, removing obsolete client-side base-unit conversion and repo-local `BUS_DB=data/app.db` instructions from active discovery paths.
- Moved the retired `.github/agents/UI Pass.agent.md` tombstone out of active `.github/agents/` discovery to `docs/history/ui-pass-agent-tombstone.md`.
- Retained `docs/plans/JOB_TRACKING_RESEARCH_AND_IMPLEMENTATION_PLAN.md` unchanged pending an owner authority decision to promote implemented Jobs invariants and `/app/jobs` contracts into `SOT.md` and `API_CONTRACT.md`.
- Bumped `INTERNAL_VERSION` from `1.4.4.2` to `1.4.4.3`; public `VERSION` remains `1.4.4` and runtime behavior is unchanged.

### Documentation governance (1.4.4.2)
- Relocated historical v0.11/v0.12 `SoT DELTA` / `SoT Delta` development records and `2026-04-24` update-bridge phase snapshots verbatim from `SOT.md` into `docs/history/SOT-DELTAS.md`, preserving chronology and provenance while consolidating their still-active invariants into `SOT.md`.
- Updated `SOT.md` and `AGENTS.md` so archived historical provenance is omitted from routine agent orientation and consulted only when investigating historical commit/branch rationale or legacy compatibility origins.
- Bumped `INTERNAL_VERSION` from `1.4.4.1` to `1.4.4.2`; public `VERSION` remains `1.4.4` and runtime behavior is unchanged.

## [1.4.4] - 2026-12-25

### Release preparation
- Internal revision 1.4.4.1 validates native folder components and resolved link destinations. Backup uploads return only defined response fields and public error codes.
- Promoted public `VERSION` from `1.4.3` to `1.4.4` and set `INTERNAL_VERSION` to `1.4.4.0`. Synchronized the Windows version resource, package metadata, SOT, documentation and UI cache keys.
- Replaced the Start Fresh browser prompt with a masked password dialog, and made a rejected owner password report itself as incorrect.
- Logged a warning when a saved `local_roots` entry is ignored because it is no longer allowed.
- Added `.gitattributes` text normalization, corrected the SPDX hint in `scripts/launch.ps1`, and removed stale references to deleted files.
- See [release notes](docs/releases/v1.4.4.md) for upgrade guidance.

### Security hardening (1.4.3.1)
- Added browser `Origin` and `Sec-Fetch-Site` validation ahead of `session_guard` on state-changing HTTP methods (`POST`, `PUT`, `PATCH`, `DELETE`) and `GET /app/update/check`, rejecting cross-port localhost and cross-site browser requests with HTTP 403 while preserving pre-login same-origin startup update checks and local CLI requests.
- Removed the unauthenticated `/brand` static mount of the repository root, served `/favicon.ico` from bundled `core/ui/Logo.ico`, and updated in-app Help, Changelog, and Getting Started links to canonical GitHub repository and wiki URLs.
- Enforced in-memory `BUSCDBK\0` encrypted container header validation and a 512 MiB ceiling in `stage_uploaded_backup()` before writing to `EXPORTS_DIR`, normalizing staged filenames to `.db.gcm`.
- Enforced a fail-closed `local_roots` denylist across `core/settings/reader_state.py` and `/settings/reader`, replaced lexical path checks in `core/plans/commit.py` with `resolve_path_under_roots()`, and rejected `HARDLINK` plan commit actions.
- Hardened `POST /app/system/start-fresh` to create a timestamped SQLite backup snapshot before resetting an existing production database and to fail closed with HTTP 409 (`owner_confirmation_required`) when the target production database has claimed users unless confirmed with an enabled owner password.

### Licensing consolidation and repository hygiene (1.4.3.1)
- Consolidated repository licensing on `AGPL-3.0-or-later` under `True Good Craft`: moved the root license text to `LICENSE.txt`, restored verbatim FSF AGPLv3 text in `license/LICENSE.md`, removed conflicting PolyForm (`core/LICENSE`, `core/NOTICE`, `core/__init__.py`) and Apache-2.0 (`plugins/*/LICENSE`) notices, and updated `license/COMMERCIAL-LICENSE.md` to clarify free commercial use under AGPLv3 alongside optional custom commercial licensing.
- Moved capability manifest `"license"` metadata (`AGPL-3.0-or-later`) inside `CapabilityRegistry._manifest_dict()` prior to HMAC signing so emitted manifests pass `validate_signature()`.
- Expanded `license/THIRD_PARTY_LICENSES.md` across the locked Linux and Windows dependency graphs, removed broken `scripts/tools/add_license_headers.py`, updated `scripts/add_spdx_headers.py` and `scripts/check_spdx_headers.py`, and synchronized two-line `True Good Craft` + `AGPL-3.0-or-later` headers across first-party code files.
- Renamed `license/CONTRIBUTING.MD` to `license/CONTRIBUTING.md` without conflicting DCO rules, standardized `.github/agents/*.agent.md` filenames, updated `core/brand.py` and `pyproject.toml` (`tgc-bus-core`), added `.editorconfig`, removed duplicate root `COMMERCIAL-LICENSE.md` and `TRADEMARKS.md`, and retired unused legacy files (`core/branding_check.py`, `core/ui/js/cards/tools.js`, `core/ui/js/utils/parser.js`, `migrations/*.sql`, `docs/zero-license-core.md`, `docs/legacy/`, and `reports/release_agent_handoff_pr478.md`).
- Bumped `INTERNAL_VERSION` from `1.4.3.0` to `1.4.3.1`; public `VERSION` remains `1.4.3`.

## [1.4.3] - 2026-12-25

### Release preparation
- Promoted public `VERSION` from `1.4.2` to `1.4.3` and reset `INTERNAL_VERSION` from `1.4.2.5` to `1.4.3.0`. Synchronized the Windows version resource, package metadata, SOT, documentation and UI cache keys.
- See [release notes](docs/releases/v1.4.3.md) for upgrade guidance. Earlier working revisions below record the version at the time of each change.

### Native launcher
- Switched the Windows tray and executable icon to a bundled ICO and the existing pywin32 bindings. Double-click opens the dashboard. The tray menu retains dashboard, console and quit actions.
- Removed Pillow and pystray from runtime and build requirements, including the Pillow dependency flagged by CVE-2026-137940. Regenerated both hash locks with uv 0.11.33, removing unused six and Linux python-xlib.

### Security
- Restricted incoming HTTP hostnames to localhost and 127.0.0.1 for native and Docker installations. Custom deployment hostnames now receive HTTP 400.

### November maintenance pass
- Cleared GHSA-xmj3-9gf7-h52w reported by the blocking Windows locked dependency audit by moving the pinned build toolchain `setuptools` 84.0.0 → 84.1.0 in `requirements-build.txt` and `pyproject.toml`, and refreshing only that package in `requirements-windows.lock.txt` with `uv pip compile --upgrade-package setuptools`. No runtime package changed.
- Applied the SHA-pinned GitHub Actions patch/minor bumps from Dependabot #554 (`actions/setup-python` v7.1.0, `docker/login-action` v4.7.0, `github/codeql-action/upload-sarif` v4.39.1) with the traceability that Dependabot cannot supply.
- Deliberately deferred the broad Dependabot #555 runtime refresh: its FastAPI 0.162 lock again fails `--require-hashes` installs on an unpinned `opentelemetry-api` dependency, it moves SQLAlchemy to 2.1 and PyInstaller to 6.22, and it raises the documented security floors in `requirements.txt` without an advisory.
- Bumped the internal working revision from `1.4.2.2` to `1.4.2.3`; public `VERSION` remains `1.4.2`.

### October maintenance pass
- Cleared every advisory reported by the blocking locked dependency audit by refreshing only the affected packages in the Linux and Windows runtime locks with `uv pip compile --upgrade-package`: `urllib3` 2.7.0 → 2.8.0 (PYSEC-2026-4175/4176/4177), `certifi` 2026.7.22 → 2026.10.19 (PYSEC-2026-4320), and `Pillow` 12.3.0 → 13.0.0 (35 advisories fixed only in 13.0.0). Direct floors are now `urllib3>=2.8.0,<3` and `Pillow>=13.0.0,<14`; no other runtime package changed.
- Pillow 13 is a major-version bump. Core uses it only for the launcher tray icon (`Image.open` on the bundled logo and the `Image.new` fallback), both verified under 13.0.0; a Windows tray launch should still be checked on the next release build.
- Applied the SHA-pinned GitHub Actions patch/minor bumps from Dependabot #550 (`docker/setup-buildx-action` v4.4.1, `docker/build-push-action` v7.4.0, `actions/setup-node` v7.1.0, `ossf/scorecard-action` v2.5.0, `actions/upload-artifact` v7.0.2, `github/codeql-action/upload-sarif` v4.39.0) with the traceability that Dependabot cannot supply.
- Deliberately deferred the broad Dependabot #549 runtime refresh (its FastAPI 0.143 lock fails `--require-hashes` installs on an unpinned `opentelemetry-api` dependency and it moves SQLAlchemy to 2.1) and the #548 container move to Python 3.14 (outside the reviewed 3.12/3.11 lock graphs).
- Bumped the internal working revision from `1.4.2.1` to `1.4.2.2`; public `VERSION` remains `1.4.2`.

### Telemetry transport identity
- Added the explicit `User-Agent: BUS-Core/<VERSION>` header to the immutable Lighthouse telemetry request so Cloudflare receives an honest product identity instead of urllib's generic Python identity.
- Added a transport-level regression test for both required telemetry headers without changing authentication, payload contents, user tracking, opt-out behavior, or the audited endpoint.

### Risk-based verification policy
- Replaced the stale contribution checklist with a four-level, change-risk testing policy in `docs/TESTING_POLICY.md`; routine approved local changes use targeted tests and escalate to broader suites when scope or boundary risk warrants it.
- Reconciled the older cleanup plan with current release hardening: active locked Linux/Windows `ci.yml` remains canonical, the obsolete `build-test.yml` remains removed, and security-audit triggers stay broad until required-check behavior is explicitly verified.
- Made the lightweight governance helper fall back to an available `python` when a stale `.venv` launcher exists but cannot run.
- Kept source-level business-flow smoke and frozen-executable launch smoke as distinct release evidence instead of repeating them on ordinary edits.
- Left generated `TGC-COMPLIANCE.md` unchanged; projecting the new testing-policy authority requires the separately owned `tgc-ops` update already recorded below as remaining work.
- Bumped the internal working revision from `1.4.2.0` to `1.4.2.1`; public `VERSION` remains `1.4.2`.

## [1.4.2] - 2026-08-26

### Canonical analytics operations and documentation alignment
- Added root `AGENTS.md` governance and a canonical `OPERATIONS.md` runbook for repeatable, side-effect-aware BUS Core, Lighthouse, and Agent Smith diagnosis with explicit access levels and `ACCESS_BLOCKED` reporting.
- Documented the two independent Lighthouse fact streams, exact product-event acknowledgement and trigger-driven retry behavior, local telemetry state semantics, delivery-proof levels, known non-authoritative UI/report surfaces, and cross-service ownership boundaries.
- Corrected the exact public `GET /app/update/check` contract and clarified that non-staging discovery still writes request evidence, performs an outbound fetch, can change Lighthouse evidence, may enqueue product telemetry, and retries best-effort first-check persistence on each performed check until a write succeeds.
- Reconciled current manual signed staging and policy-controlled next-start handoff with stale historical/future wording, including the keyed ready-state write authority and active legacy-state fallback; corrected the development variable to `BUS_DEV`; and limited `/health` and `/transparency.report` diagnostic claims to implemented reality.
- Reconciled API guard/write-gate documentation, including the SOT's narrow telemetry-preference exception, telemetry preference/status contracts, AppData lifecycle paths, legacy runbook guidance, and repository agent approval gates without changing runtime behavior.
- Documented the release-trigger/manual-backfill distinction and deprecated manual `tag` input fallback, non-transactional R2/manifest publication order, main-push GHCR/wiki side effects, and the build gate's prior-output replacement, package-index, local-launch, certificate-provider, and timestamp-service interactions.
- Scoped update-request privacy claims to Core-generated parameters, hardened the local JSON inspection recipe, and recorded unresolved code/SOT drift for repeatable restore/import events, silent first-run consent-save failure, packaged privacy/wiki/release-note text, and the separately owned `tgc-ops` compliance projection.
- No runtime behavior, deployment, migration, publication, or external system changed in this documentation/governance bundle.

### Security and supply-chain hardening
- Replaced route-hash, manufacturing-history, and Jobs error-message HTML interpolation with text-safe DOM construction and added hostile-payload regression tests.
- Made capability, secret, settings, database, and configuration state honor explicit BUS Core runtime roots before legacy home-directory fallbacks; secret-file paths now resolve at use time so state cannot drift across roots.
- Raised vulnerable dependency floors, added reviewed Python 3.12 Linux and Python 3.11 Windows hash locks, pinned the container base image by digest, and added grouped low-noise Dependabot updates.
- Restored active Linux/Windows CI, made locked dependency audits blocking, SHA-pinned GitHub Actions, and narrowed publishing permissions to the jobs that require them.
- Corrected isolated-smoke cleanup to use the API's display quantity/unit contract, verify zero inventory, report archived history truthfully, expose cleanup errors, and run explicitly in production mode.
- Added a clean, hash-locked Python 3.11 release-check environment with test, governance, isolated-smoke, unsigned-build, and explicit signed-release gates without changing the tagged publication workflow.
- Bounded restored scrypt password-hash parameters before expensive work and added Hypothesis properties for password hashes, root-confined paths and RIDs, signed manifests, ZIP entries, backup headers, and unit conversions.
- Added separate hash-locked Linux/Windows test-tool graphs and dependency auditing for pytest and Hypothesis.
- Added two bounded Linux Atheris harnesses for manifest parsing/trust and path/ZIP-entry validation, with deterministic CI runs, fail-closed invalid-Unicode handling, and a separately audited hash-locked fuzz-tool graph.
- Prepared these security and supply-chain changes for the owner-approved `1.4.2` release boundary.

### Release identity
- Selected public version `1.4.2`, reset `INTERNAL_VERSION` to `1.4.2.0`, and synchronized governed runtime, package, Windows, SOT, UI cache-token, Home update-card, wiki, changelog, and release-note surfaces.
- Expected public artifact name is `BUS-Core-1.4.2.zip`. Build, signing, commit, tag, GitHub release creation, Lighthouse/R2 mirroring, manifest publication, container publication, and deployment remain owner-controlled and are not performed by this preparation pass.

### Known remaining work — not shipped in 1.4.2
- Resolve the authority conflict for repeatable `restore_attempted`, `restore_completed`, `import_completed`, and `import_failed` telemetry events: either remove them as a code-conformance fix or approve a complete behavior/SOT/changelog/privacy/test contract change.
- Replace Home and `/transparency.report` hardcoded telemetry-off claims with authoritative local status, and make first-run disclosure visibly retry or report a telemetry-preference save failure instead of silently dismissing.
- Reconcile `license/PRIVACY.md` and its tests with implemented opt-out semantics: best-effort queue/dead-letter clearing, retained cumulative state, and inability to cancel an already in-flight sender request.
- Correct stale code/test descriptions that call `GET /app/update/check` read-only or describe only three response fields / an active-install proxy; the implemented nine-field, evidence-mutating contract is already documented in the SOT and operator runbook.
- Update the estate-owned `tgc-ops` projection and regenerate `TGC-COMPLIANCE.md` so its authority-document inventory includes the new governance and operations documents; do not hand-edit the generated snapshot in this repository.
- Decide separately whether non-staging update discovery should require signed manifests, whether optional restart orchestration should be added, and whether the Docker lane needs a governed release-hardening process.
- Review `buscore-site` privacy/support wording before any telemetry-behavior change so the native client, public pages, Lighthouse contract, and Agent Smith diagnostics remain synchronized across repositories.

## [1.4.1] - 2026-08-03

### Acknowledged minimal product signals and single-owner update checks
- Made the sidebar startup controller the only automatic update-check owner, removed Home's duplicate request, and added backend `source=startup|manual` enforcement so saved `updates.enabled` and `updates.check_on_startup` policy applies to startup while manual checks remain available.
- Added per-launch startup-check deduplication and additive response diagnostics (`check_source`, `check_performed`, `skip_reason`) without changing the aggregate-safe outbound tuple (`current_version`, `channel`, `first_check`) or making `first_check` version-aware.
- Changed telemetry delivery to require Lighthouse acknowledgement of the exact event ID before removing a queued event or completing its milestone; added pending, acknowledged, rejected, dead-letter, last-success, status, and error-category diagnostics at `GET /app/telemetry/status`.
- Removed repeated module-open telemetry and its in-app event endpoint.
- Limited product signals to acknowledged first launch, once-per-version `version_first_seen`, startup/manual update checks, verified `update_staged`, reliability events, and locally deduplicated first successful use for stock, contacts, recipes, manufacturing, jobs, invoicing, finance, and backup export.
- Removed the persistent installation identifier from outbound payloads. Events now contain only event ID/name, client timestamp, app version, release channel, and coarse OS category.
- Recorded that the compatible Lighthouse 1.27.0 receiver and migration 0015 are deployed and production-verified before this BUS Core client release.
- Bumped the internal working revision to `1.4.0.2`; public version remained `1.4.0` during development.

### Release build integrity
- Fixed the Windows release build so missing runtime/build dependencies and any non-zero PyInstaller exit fail before a launcher-only artifact can be copied, signed, or bundled.
- Made the onefile contract explicit, pinned the tested PyInstaller toolchain, and added structural CArchive, unsigned/signed launch-smoke, hash, and final-ZIP verification gates.
- Added focused regression coverage for the expected build mode, governed dependencies, embedded runtime, launch ordering, and rejection of launcher-only ZIPs.
- Bumped the internal working revision to `1.4.0.1`; public version remained `1.4.0` during development.

### Release identity
- Selected public version `1.4.1`, reset `INTERNAL_VERSION` to `1.4.1.0`, and synchronized governed package, Windows, SOT, UI cache-token, Home update-card, wiki, changelog, and release-note surfaces.
- Made the documented `pytest -q` gate collision-safe for same-named test modules, kept ignored local tools outside source-policy scans, and updated packaged-document assertions to the deployed Lighthouse contract.
- Expected public artifact name is `BUS-Core-1.4.1.zip`; no tag, build, signature, publication, deployment, or release is part of this preparation pass.

## [1.4.0] - 2026-07-13

### Release-blocker closure
- Enforced at most one non-void invoice per job with a migration-safe partial unique index, idempotent create-from-job behavior, stable manual-link conflicts, and concurrency coverage.
- Made note invoice lines server-canonical non-financial records and recalculated cleared quantities to zero before issue or payment.
- Removed quantity mutation from item metadata routes, keeping stock changes behind canonical batch/movement/journal services.
- Rejected negative and non-finite prices at item, job, invoice, conversion, purchase, stock-in, and stock-out fallback boundaries before partial mutation.
- Rebuilt the shared API fixture around one lifespan-managed production graph, canonical startup migrations, hermetic runtime paths, mounted-router isolation, and repeated-client identity checks.
- Removed stale packaged API/changelog/README copies, synchronized retained privacy/update truth, and added staged-package drift coverage.

### Release identity
- Selected public version `1.4.0`, reset `INTERNAL_VERSION` to `1.4.0.0`, and updated governed package, Windows, SOT, UI cache-token, Home update-card, and release-note surfaces.
- Expected public artifact name is `BUS-Core-1.4.0.zip`; no tag, publication, deployment, or release is part of this cleanup pass.

### Complete release-test gate repair
- Made shared API tests deterministic in production mode unless a test explicitly opts into development behavior, preserving the documented sanitized error envelope regardless of the caller's shell environment.
- Replaced stale Contacts and desktop-lifecycle setup with the canonical isolated application fixture and added fresh-database regression coverage for invoice tables and `document_sequences` seeding.
- Made verified-update handoff tests derive a version newer than the current public version instead of relying on the obsolete `1.2.3` fixture.
- Added the canonical `SOT.md` to embedded and ZIP release packaging under `license/SOT.md`, with packaging assertions that fail if it is omitted.
- Bumped internal working revision to `1.3.2.8`; public version remains `1.3.2`.

### Final pre-release workflow and UI pass
- Restored the Jobs-to-Invoices action, opening an existing linked invoice when present to avoid accidental duplicates.
- Added route titles and scroll reset, compact narrow-screen navigation, visible keyboard focus, keyboard-operable rows, explicit empty states, accessible quick-create dialogs, and unsaved-change protection.
- Made manufacturing shortages visible before submission while preserving the backend as the transaction authority.
- Clarified CAD throughout operational screens and invoice printouts, improved narrow invoice printing, and aligned telemetry help links to the canonical public route.
- Repaired cross-shell UI contract-audit parity and expanded regression coverage for the release-critical workflows.
- Bumped internal working revision to `1.3.2.7`; public version remains `1.3.2`.

### Security Audit CI repair
- Documented and narrowly suppressed Bandit B310 at the product-telemetry `urlopen` call because its destination is the immutable audited HTTPS Lighthouse endpoint, not user-controlled input.
- Added regression coverage for the exact telemetry scheme, host, path, and absence of credentials, query, or fragment.
- Bumped internal working revision to `1.3.2.6`; public version remains `1.3.2` and telemetry behavior is unchanged.

### Managed BUS public inquiry link
- Added a modest Settings link to the deployed TGC Managed BUS inquiry path with source/campaign attribution.
- States plainly that TGC can host, update, back up, monitor, and support BUS Core while the complete free self-managed application remains available.
- Updated the telemetry explanation link to the canonical public `/telemetry` route without changing product telemetry behavior.
- Bumped internal working revision to `1.3.2.5`; public version remains `1.3.2`.

### Optional Product Telemetry Client

- Added a strict Lighthouse schema-1.0 client with a random locally generated UUIDv4 installation identifier; no hardware, username, filesystem, account, or machine-derived identity is used.
- Added first-run disclosure and a Settings control. Product telemetry sends nothing before disclosure acknowledgement or while disabled; opting out clears the unsent queue.
- Added exact allowlisted installation/release, coarse module-use, first-workflow-milestone, backup/restore/import, and reliability events without detailed click tracking.
- Added a 100-event local queue, stable event IDs for retry deduplication, at most three delivery attempts, bounded two-second requests, safe 4xx/older-server handling, and fail-open local operation.
- Added strict payload tests proving arbitrary fields and business content cannot enter serialization, plus identifier persistence, opt-out, outage, retry, version/channel, milestone-deduplication, and compatibility coverage.
- Kept public `VERSION` at `1.3.2` and bumped `INTERNAL_VERSION` from `1.3.2.3` to `1.3.2.4`. Release remains gated on Lighthouse 1.22.0 migration/deployment and production-payload verification.

### Product and Privacy Direction Alignment

- Reframed BUS Core as maintained manufacturing operations software with two operating choices: free self-managed BUS Core and the upcoming paid TGC Managed BUS service.
- Retired current-documentation claims that Core is feature-frozen, that new product work belongs to a separate Pro product, or that BUS Core has an absolute "no telemetry" posture.
- Established the pre-client baseline that published v1.3.2 outbound behavior remains limited to version-aware update checks; the optional client implemented later in this Unreleased section does not change that published release truth.
- Defined the telemetry boundary later implemented below: versioned Lighthouse allowlists, clear disclosure and control, non-blocking failure behavior, and an absolute prohibition on business-content payloads.
- Bumped `INTERNAL_VERSION` from `1.3.2.1` to `1.3.2.2`; public `VERSION` remains `1.3.2`.

### Ecosystem Truth Reconciliation

- Clarified that Lighthouse's versioned allowlisted telemetry contract is implemented but not production-deployed or verified; the later client work in this Unreleased section remains release-gated on that deployment.
- Aligned privacy, security, release, and operator guidance around the same shipped boundary: optional version-aware update checks only, no business-content payloads, and no telemetry dependency for normal self-managed operation.
- Clarified that Self-Managed BUS Core remains complete and subscription-free and that the upcoming, not-yet-generally-available TGC Managed BUS service operates the same foundation rather than a divergent fork.
- Marked the original Lighthouse v1 aggregate-only SOT delta as preserved history so its superseded storage and identifier limits are not mistaken for the current repository-implemented contract.
- Bumped `INTERNAL_VERSION` from `1.3.2.2` to `1.3.2.3`; public `VERSION` remains `1.3.2`.

### Update-Check Analytics Repair (privacy-safe)

- The outbound update-check request to Lighthouse now sends three aggregate-safe query params — `current_version`, `channel`, and `first_check` — making the active-install proxy real and adding a first-seen vs repeat-check split with no identity tracking.
- `first_check=true` is sent only on the first version-aware update check for a local profile and `first_check=false` thereafter, backed by a single local boolean `update_check_first_reported` in `%LOCALAPPDATA%\BUSCore\config.json`. The flag is recorded after the request attempt finishes (even on error/failure) so a flaky network cannot inflate first-seen counts.
- Existing query params on a configured `manifest_url` are preserved; app-provided values win on key collision; an invalid/missing version is omitted rather than blocking the check; an invalid channel falls back to `stable`.
- No identity-bearing data is added: no install/device/user id, hostname, username, machine fingerprint, or dedupe/persistent-client token. The `/app/update/check` response contract, enable/disable and startup behavior, manifest/signature trust, and staging/download/install paths are unchanged.

## [1.3.2] - 2026-06-20

### LazoralltheCore / Laser Everything Community Polish Patch

- Completed the Laser Everything/community feedback polish pass without expanding Core into new product domains.
- Clarified Product, Recipe, and Output Item/Output Product wording across the first inventory-to-manufacturing workflow.
- Updated Stock Out so sale price starts from the selected product price where available, shows the usual price, and warns non-blockingly below the usual price.
- Made manufacturing and stock-out shortages human-readable with item names and need/have/missing quantities.
- Displayed manufacturing history labels as `Run #N` and added common Finance date presets.
- Strengthened Start Fresh and demo safety copy so operators know demo data is separate and real-shop data should be backed up first.
- Added `vendor_id` to item responses for reliable item-form vendor preservation and rejected negative Stock Out sale unit prices.

### Reliability and Test Closure

- Fixed backup/restore SQLite URI handling for Windows paths containing spaces or `#`, with export/preview/commit regression coverage.
- Reconciled the intentionally hardened `/dev/writes` CORS/session test contract without changing runtime auth, CORS, local-only, or write-gate behavior.
- Fixed route/security test isolation so module reloads and synthetic FastAPI app state no longer make combined security suites order-dependent.

### Release and Stability Boundary

- Bumped public `VERSION` from `1.3.1` to `1.3.2` and reset `INTERNAL_VERSION` from `1.3.1.1` to `1.3.2.0` for the owner-approved public release boundary.
- Updated package metadata, Windows version metadata, SOT header, shell asset cache-busting tokens, Home's Latest Update card, and official release notes for expected tag `v1.3.2`.
- Core is now feature-frozen and stability-focused. It remains maintained local-first, open-source infrastructure with no forced cloud and no telemetry.
- Future Core updates will focus on bug fixes, safety, security/trust, backup and data protection, tester blockers, update/release reliability, small UX clarification, and documentation. New major workflow or domain expansion moves to BUS Pro discovery.
- Still not included: full POS, full accounting, QuickBooks/Wave sync, automatic reorder, full job scheduling, cloud accounts, cloud sync, telemetry, payment links, customer portals, or recurring billing.

### Operator Wiki Documentation

- Expanded the BUS Core Wiki with operator-focused getting-started, first-shop workflow, inventory, recipes, manufacturing, Finance, backup/restore, local-first trust, updates, troubleshooting, and product-boundary guidance.
- Cross-linked the Wiki around the verified v1.3.2 material-to-product workflow and replaced stale draft wording without changing runtime, API, security, update, backup/restore, or data behavior.
- Bumped `INTERNAL_VERSION` from `1.3.2.0` to `1.3.2.1` for the documentation trace while leaving public `VERSION` at `1.3.2`.

## [1.3.1] - 2026-06-18

### Release Guard Fix

- Bumped public `VERSION` from `1.3.0` to `1.3.1` and reset `INTERNAL_VERSION` from `1.3.0.1` to `1.3.1.0` after the failed `v1.3.0` release tag was created from a commit that still reported `VERSION = "1.2.4"`.
- Updated package metadata, Windows version metadata, SOT header, shell CSS/JS cache-busting tokens, and GitHub release notes for `v1.3.1`.
- Hardened `.github/workflows/release-mirror.yml` so published release runs fetch full history and fail unless the release tag resolves to the checked-out commit and the current default-branch commit before any mirror/upload work starts.
- Extended version-drift tests to require the release-mirror workflow's default-branch/tag-target guard and explicit repair guidance.

## [1.3.0] - 2026-06-18

### Invoice Truth MVP

- Added local invoice authority in Core with DB-backed invoices and invoice lines, additive startup schema materialization, invoice permissions, and focused API coverage.
- Added canonical invoice API routes under `/app/invoices` for listing, creating, updating drafts, adding/updating/deleting draft lines, issuing, marking paid, voiding, and reading invoice detail.
- Added local printable invoice HTML at `/app/invoices/{invoice_id}/print` for browser print or save-to-PDF workflows without adding a PDF dependency.
- Added a dedicated `#/invoices` screen with list/detail workflow, manual draft invoice creation, tax-rate and taxable-line controls, totals display, status badges, issue/mark-paid/void actions, and print access.
- Added a Jobs action that creates a draft invoice from a job and opens it directly in the invoice editor.
- Added invoice read/write permissions and route guard coverage so claimed-mode navigation and backend permission checks stay aligned.
- Preserved the local-first scope: no email sending, payment links, customer portal, accounting sync, recurring billing, reminders, or Pro automation were added.

### Theme Variants Spike

- Added a UI-only theme manager in `core/ui/js/theme.js` using localStorage key `bus.ui.themeVariant`.
- Reused the existing Settings theme dropdown as the single theme selector and added four variants: BUS Core Default / Forge Dark, Clean Light, Workshop Slate, and High Contrast.
- Applied themes through `document.documentElement.dataset.busTheme` / `data-bus-theme` and CSS variables, with startup bootstrap to minimize first-paint flicker.
- Preserved backward compatibility for legacy theme values: `dark`, `system`, `current`, and `default` map to Forge Dark; `light` maps to Clean Light.
- Kept the current Forge Dark appearance as the default and avoided duplicate theme switchers, backend config changes, telemetry, CDNs, or asset changes for the theme spike.

### Release Hygiene

- Bumped public `VERSION` from `1.2.4` to `1.3.0` and reset `INTERNAL_VERSION` from `1.2.4.3` to `1.3.0.0` for the combined Invoice Truth MVP and UI theme release boundary.
- Updated package and Windows version metadata mirrors to `1.3.0`.
- Updated Home's Latest Update card, README feature framing, API/UI contract docs, SOT version header, and generated GitHub release notes for `v1.3.0`.
- Removed the accidentally tracked vendored GitHub CLI files from `.tools/` and ignored `.tools/` for future local tooling.
- Added the Invoices sidebar icon mapping and release-tree icon asset.
- Added UI cache-busting for the native launcher, root/UI redirects, shell CSS/JS asset URLs, and `/ui/*` response headers so browser tabs fetch the current frontend after an app update without requiring a manual hard reload.
- Bumped `INTERNAL_VERSION` from `1.3.0.0` to `1.3.0.1` for the browser cache-busting release fix without changing public `VERSION`.

## [1.2.4] - 2026-06-17

### Jobs Workflow Polish

- Hardened Jobs line entry so service and fee quantity defaults use `ea`, invalid UOM values are blocked, backend line quantity failures return stable validation codes, and the UI shows actionable validation messages instead of raw request failures.
- Fixed desktop shell scroll ownership so `#main` is the primary scroll container and the document body does not create a competing vertical scrollbar at browser zoom levels such as 125%.
- Added a minimal Jobs-local contact quick-create flow that uses the existing Contacts facade, selects the new contact for unsaved jobs, and links it immediately for existing jobs.
- Added a stronger Home-screen Discord call-to-action under Support Development and gave the Jobs sidebar tab a dedicated icon that matches the existing nav treatment.
- Bumped `VERSION` from `1.2.3` to `1.2.4` and reset `INTERNAL_VERSION` from `1.2.3.4` to `1.2.4.0` for the owner-approved release boundary.

## [1.2.3] - 2026-06-01

### Home Release Polish

- Polished the Home screen for the public release with a clearer alert strip, focused Shop Bench, separate Jobs Pressure board, and right-side System Trust, Latest Update, Support Development, and Help & Community sections.
- Added operator-facing Home links for support, docs, bug reports, Discord, license, data safety, known limits, and the full changelog without changing local-first data authority.
- Included Job Tracking Phase 1 and Phase 2 in the release boundary: additive Jobs backend tables/APIs, the `#/jobs` operator screen, and a read-only Home Jobs Pressure board with no stock, cash, manufacturing, or quantity-conversion side effects.
- Refreshed claimed-mode role defaults through `/auth/state` so existing owner/operator/viewer roles pick up Jobs permissions and authorized users keep the Jobs sidebar item after SPA auth boot.
- `scripts/build_core.ps1` release mode now supports signing and bundling in addition to the existing one-file build path.
- `scripts/build_core.ps1 -Release` builds `dist/BUS-Core-1.2.3.exe`, signs the versioned EXE, verifies Authenticode validity and signer thumbprint `55474AA9A2D562022A6590D487045E069457F985`, verifies the timestamped signature, and creates the canonical release ZIP `dist/BUS-Core-1.2.3.zip`.
- The canonical `BUS-Core-1.2.3.zip` release bundle contains only `BUS-Core-1.2.3.exe`, `README.md`, and `license/` at the ZIP root.
- No signing password or PIN is stored in the repo or script; the operator enters any required credential through the Windows certificate provider / signing prompt flow.
- Bumped `VERSION` from `1.2.2` to `1.2.3` and reset `INTERNAL_VERSION` from `1.2.2.3` to `1.2.3.0` for the owner-approved public release boundary.

## [1.2.2] - 2026-05-19

### Fixed

- Fixed Add Item regression coverage for weight-based units of measure such as `mg`, `g`, and `kg`, including filament-style gram stock-in to canonical `mg` base units.
- Fixed update checks being blocked by the claimed-mode login gate by making exact `GET /app/update/check` public while keeping protected `/app` routes private.
- Re-enabled the one-shot automatic update check through the public read-only check path so login boot does not request a legacy session token or `/app/config` before authentication.
- Removed the defunct Home transaction widget so claimed-mode login no longer triggers pre-auth `/app/transactions*` requests.

### Changed

- Bumped `VERSION` from `1.2.1` to `1.2.2` and reset `INTERNAL_VERSION` from `1.2.1.1` to `1.2.2.0` for the owner-approved scoped hotfix release boundary.

## [1.2.1] - 2026-05-13

### Changed

- Supersedes `v1.2.0`; the `v1.2.0` release/tag/artifact must not be reused for the corrected Windows release artifact.
- No major product feature delta from `v1.2.0` is intended; this release exists to replace the unsigned `v1.2.0` Windows artifact with a properly signed release artifact.
- Bumped `VERSION` from `1.2.0` to `1.2.1` and reset `INTERNAL_VERSION` from `1.2.0.0` to `1.2.1.0` for the corrected release boundary.

### Security / Update Safety

- The updater correctly rejected the unsigned `v1.2.0` Windows artifact with Authenticode status `NotSigned`.
- The signature validation guard remains active and must not be bypassed; unsigned update artifacts must continue to fail closed.

## [1.2.0] - 2026-05-13

### Fixed
- Fixed cached update handoff when BUS Core is already running from a previously staged verified update.
- Multiple `verified_ready` update artifacts can now coexist safely in version+sha keyed cache state.
- Manual staging now checks the exact manifest latest version and `sha256` before returning `already_ready`, instead of treating any ready artifact as sufficient.
- Launcher handoff now scans verified-ready records, filters to versions newer than the running `VERSION`, and chooses the newest eligible SemVer version.
- Running executables are not overwritten or deleted during update staging, and older verified-ready cached versions do not block newer updates.

### Changed
- Bumped `VERSION` from `1.1.1` to `1.2.0` and reset `INTERNAL_VERSION` from `1.1.1.15` to `1.2.0.0` for the verified update-cache handoff release, reflecting the complexity of the cache-state and launcher-handoff changes.

## [1.0.4] - 2026-04-24

### Changed
- Bumped `VERSION` from `1.0.3` to `1.0.4`
- Bumped `INTERNAL_VERSION` from `1.0.3.3` to `1.0.4.0`

## [1.0.3]
- Bumped `VERSION` from `1.0.2` to `1.0.3`

## Historical development notes

### Changed
- Bumped `INTERNAL_VERSION` from `1.1.1.14` to `1.1.1.15` for the recovery UI entry-point patch without changing public `VERSION`.
- Added minimal claimed-mode recovery UI: login now exposes a recovery form for the existing `/auth/recover` backend route, validates password confirmation client-side, shows generic recovery failures, and returns to login with a success message without storing recovery data.
- Added Security UI recovery-code regeneration for users with management authority, using the existing `/auth/recovery-codes/regenerate` backend route, warning before invalidating old unused codes, showing new codes once, and clearing them after confirmation.
- Bumped `INTERNAL_VERSION` from `1.1.1.13` to `1.1.1.14` for release-blocker hardening without changing public `VERSION`.
- Added owner recovery and recovery-code regeneration API behavior: recovery codes remain long-lived until used/regenerated, are stored only as hashes, burn on successful use, revoke existing sessions, require login after reset, write audit events, and use generic recovery failure responses with DB-backed failed-attempt rate limiting.
- Hardened auth sessions with explicit 12-hour idle timeout, 30-day max age, and throttled `last_seen_at` touch behavior.
- Updated the Security UI to refresh in-memory auth state after permission/session-sensitive management actions and handle `401`/`403` responses without storing authority in browser storage.
- Fixed duplicate OpenAPI operation IDs for the logs route and added an OpenAPI schema uniqueness regression test.
- Bumped `INTERNAL_VERSION` from `1.1.1.12` to `1.1.1.13` for the Phase 7 auth/security hardening and release-readiness audit without changing public `VERSION`.
- Hardened auth/user-account release readiness with an explicit minimum password length, route-level password-policy errors, expanded cookie/session/permission/owner-invariant/UI-storage tests, and an OS-stable UI contract audit that keeps legacy endpoint and canonical-containment guardrails active with documented allowlists for known compatibility code.
- Bumped `INTERNAL_VERSION` from `1.1.1.11` to `1.1.1.12` for the Phase 6 claim/login/logout and Security UI pass without changing public `VERSION`.
- Added frontend auth boot, owner-claim, recovery-code display, login/logout, current-user chrome, permission-aware navigation hiding, and `#/security` user/session/audit management UI on top of the existing backend auth APIs while preserving unclaimed local mode and avoiding localStorage auth authority.
- Bumped `INTERNAL_VERSION` from `1.1.1.10` to `1.1.1.11` for the Phase 5 claimed-mode user, role, session, and audit management API without changing public `VERSION`.
- Added the backend-only `/app/users`, `/app/roles`, `/app/sessions`, and `/app/audit` management surface with route-local `users.read`, `users.manage`, `sessions.manage`, and `audit.read` permissions, write gates on mutations, last-enabled-owner invariant enforcement, session revocation for disabled/reset users, and audit events for user/session management actions.
- Bumped `INTERNAL_VERSION` from `1.1.1.9` to `1.1.1.10` for the Phase 4 route-local claimed-mode permission dependency pass without changing public `VERSION`.
- Added claimed-mode route-local permission dependencies for covered protected route families, including inventory/items, ledger/stock, recipes, manufacturing, vendors/contacts, finance, logs, config/update/system, backup/import/export, and practical sensitive utility routes while preserving unclaimed-mode legacy local behavior and existing write/owner gates.
- Bumped `INTERNAL_VERSION` from `1.1.1.8` to `1.1.1.9` for the Phase 3 claimed-mode global auth gate cutover without changing public `VERSION`.
- Cut over the global HTTP auth gate so unclaimed mode preserves legacy local `bus_session` behavior, claimed mode requires valid DB-backed `bus_auth_session` for protected routes, `/session/token` returns `login_required` in claimed mode, and bootstrap auth routes stay reachable without adding UI, user-management routes, route-local permissions, default users, or business-logic changes.
- Bumped `INTERNAL_VERSION` from `1.1.1.7` to `1.1.1.8` for the Phase 2 auth account-lifecycle route surface without changing public `VERSION`.
- Added DB-backed `/auth/state`, `/auth/setup-owner`, `/auth/login`, `/auth/logout`, and `/auth/me` routes with owner setup, login/logout session creation/revocation, one-time recovery-code generation/storage-by-hash, and auth audit events while leaving `session_guard`, `/session/token`, existing `/app/*` permissions, UI, and default-user creation unchanged.
- Bumped `INTERNAL_VERSION` from `1.1.1.6` to `1.1.1.7` for the Phase 1 DB-backed auth schema and low-level service skeleton without changing public `VERSION`.
- Added auth/user-account ORM tables and pure helper modules for future claimed/unclaimed auth while leaving `/session/token`, session middleware, route permissions, UI, and default-user creation unchanged.
- Bumped `INTERNAL_VERSION` from `1.1.1.5` to `1.1.1.6` for the Phase 0 auth/user accounts governance authorization pass without changing public `VERSION`.
- Authorized the planned local-first user account model in governance docs: zero-user unclaimed mode, one-or-more-user claimed mode, no default usable admin, one-way owner setup, DB-backed auth state, route-local auditable permissions, last-enabled-owner invariants, recovery-code rules, and claimed-mode audit expectations.
- Bumped `INTERNAL_VERSION` from `1.1.1.4` to `1.1.1.5` for Patch 1D test write-gate AppData isolation without changing public `VERSION`.
- Isolated the shared API test client `LOCALAPPDATA` under pytest temp directories so write-gate setup/teardown cannot mutate the user's real `%LOCALAPPDATA%\BUSCore\config.json`.
- Added regression coverage proving a sentinel real AppData config remains unchanged while the isolated test config receives `dev.writes_enabled` updates.
- Bumped `INTERNAL_VERSION` from `1.1.1.3` to `1.1.1.4` for Patch 1C purchase truth and finance export UI wiring without changing public `VERSION`.
- Added Inventory UI wiring to record purchases through `/app/purchase` using canonical `quantity_decimal` + `uom` fields, purchase category, and optional notes while keeping Add Batch as a separate stock-in action.
- Added Finance UI CSV export through `/app/finance/export.csv?profile=generic` using the active date range, with no accounting OAuth, account mapping, item import, or schema changes.
- Bumped `INTERNAL_VERSION` from `1.1.1.2` to `1.1.1.3` for Patch 1B finance CSV export backend support without changing public `VERSION`.
- Added read-only `/app/finance/export.csv` for generic CAD finance CSV export using existing cash and legacy inferred purchase truth.
- Kept the finance export backend-only with no accounting OAuth, account mapping, item import, or schema column/table changes.
- Bumped `INTERNAL_VERSION` from `1.1.1.1` to `1.1.1.2` for Patch 1A purchase truth backend foundation without changing public `VERSION`.
- Made `/app/purchase` emit cash-backed purchase expense events linked to inventory batches/movements by shared `source_id`, while keeping legacy movement-only purchase history visible as `purchase_inferred`.
- Added idempotent source-id lookup indexes for purchase transaction deduplication without adding schema columns or tables.
- Bumped `INTERNAL_VERSION` from `1.1.1.0` to `1.1.1.1` for the wiki publishing/docs pass without changing public `VERSION`.
- Bumped `VERSION` from `1.1.0` to `1.1.1` and reset `INTERNAL_VERSION` from `1.1.0.14` to `1.1.1.0` for the next governed update cut.

### Fixed
- Removed import-time diagnostic prints from runtime modules and narrowed item price-decimal fallback handling without changing API contracts.
- Remediated documented empty exception handlers with narrow catches, safe type-only journal logging, controlled secret-delete failures, and explicit non-fatal intent comments.
- Removed confirmed unused imports across core modules, scripts, plugins, and tests without changing runtime behavior.
- Shaped remaining import preview, import commit, and transform simulation responses to suppress raw exception/debug/path detail, and set CI workflow permissions to explicit read-only contents access.
- Hardened Organizer duplicate scanning and rename planning so start paths, quarantine destinations, walked files, and generated names must resolve under configured local filesystem roots before filesystem access.
- Reduced exception-detail exposure in protected plan commit/export, restore commit, and dev diagnostic responses by returning controlled error codes instead of raw exception strings.
- Tightened the shared safe-path helper so untrusted input rejects `~`, traversal segments, UNC/device prefixes, and drive-relative forms before concrete path construction, while keeping explicit allowed-root containment as the final authority check.
- Hardened sandbox transform execution so subprocess argv is fixed to BUS Core-owned arguments only and dynamic transform data is passed through stdin JSON with controlled malformed-request handling.
- Hardened the legacy compatibility router so route dispatch is allowlisted and prototype-safe, with unknown or malicious-looking routes falling back safely to `/home`.
- Replaced admin restore/import preview `innerHTML` rendering with text-safe DOM construction so preview metadata is rendered as text rather than reinterpreted as markup.
- Added shared safe path resolution for import/export, local-open, local-validate, and plugin UI asset paths so user-controlled path values must resolve under explicit allowed roots before filesystem or OS-open use.
- Fixed Manufacturing stock display so recipe input/output rows show current on-hand inventory values instead of `—`.
- Aligned Manufacturing stock rendering with Inventory's item display helper.
- Fixed item-entry workflow so adding a vendor from the item form preserves current item fields.
- Added in-form vendor creation flow that returns to the item form and selects the newly created vendor.

### Added
- Added GitHub Sponsors funding metadata and documented BUS Core support links in the README and transparency docs.
- Added a `/wiki` user-help skeleton for beta/setup/operator guidance and `.github/workflows/publish-wiki.yml` to publish that folder to the GitHub Wiki on `main` pushes touching wiki content.
- Added a swallowed-exception governance policy and source guard test that rejects undocumented empty exception handlers.
- Added `.github/workflows/security-audit.yml` with Bandit source scanning, Medium/High Bandit CI failure, Low-severity advisory reporting, and advisory `pip-audit` evidence against `requirements.txt`.
- Added tracked governance summary for the completed security hardening pass: route-local guard consistency, Docker loopback default, loopback-only CORS, signed-manifest update staging, active security-audit workflow, and the local post-hardening OWASP 2025 reassessment. The OWASP report itself remains a local ignored report and is not release evidence on its own.
- Added explicit remaining-work framing for security governance: structured security audit events, dependency lockfile / blocking dependency audit, backup/restore safeguards, fallback secrets hardening, plugin/provider trust boundaries, and no LAN/public/multi-user hosting claim.
- Added update-staging signature-enforcement tests covering unsigned, trusted signed, bad-signature, unknown-key, explicit unsigned opt-out, and unchanged read-only update-check behavior.
- Added a focused CORS loopback policy test that source-checks the FastAPI middleware configuration and verifies allowed loopback, rejected untrusted-origin, no-wildcard, and same-origin unaffected behavior.
- Added a Docker loopback binding governance test that fails if default Compose publishing regresses to bare `8765:8765` and allows LAN exposure only in explicitly named, documented unsafe/advanced override files.
- Added route-guard consistency regression coverage for scoped ledger, finance, config, update, and app-log routes, including source-level mutation/read guard checks plus anonymous and writes-disabled API checks.
- Added secure-update foundation documentation for the post-v1.0.4 bridge work: DB/app ownership locking, local update cache/state scaffolding, Ed25519 manifest trust primitives, embedded backward-compatible manifest signatures, the pinned production manifest public-key policy, the release-side `scripts/sign_manifest.py` helper, and release-mirror manifest signing before upload.
- Added `scripts/validate_version_governance.py` to machine-check `pyproject.toml`, `SOT.md`, and `scripts/_win_version_info.txt` against the canonical values in `core/version.py`.
- Added `scripts/validate_change_trace.py`, `scripts/governance-check.ps1`, and `.github/workflows/governance-guard.yml` so code/control-surface changes fail hard unless `CHANGELOG.md` and `core/version.py` are part of the same change set.
- Added fortheemperor UI authority freeze documentation capturing canonical UI styling authority, active module standardization status, completed parity remediation scope, and deferred follow-on work.
- Added config-authority drift guards that assert `%LOCALAPPDATA%\BUSCore\config.json` is the canonical app-runtime config file, `%LOCALAPPDATA%\BUSCore\app\config.json` is legacy compatibility input only, and startup/write-policy code follows that contract.
- Added targeted config behavior tests for canonical write-gate persistence, canonical policy persistence, and one-way legacy fallback reads.
- Added release/update drift guards that verify release tooling reads `core/version.py`, targets the canonical public `BUS-Core-<VERSION>.zip` artifact name, and keeps `INTERNAL_VERSION` out of public SemVer consumers.
- Added auth-authority drift guards that verify `core.api.http` remains the canonical validator path, `tgc.security.require_token_ctx` is compatibility-only, and the authority docs stay aligned.
- Added update channel/config hardening for the manual update-check path: allowed channels are `stable`, `test`, `partner-3dque`, `lts-1.1`, and `security-hotfix`; missing channel defaults to `stable`; unsafe manifest URL schemes and local/private manifest hosts remain rejected outside explicit dev mode.
- Added manifest schema validation for supported legacy, canonical `latest`, `channels.<channel>`, and top-level channel-keyed manifest shapes while preserving the six-field `/app/update/check` response.
- Added internal `ManifestRelease` metadata carry-forward so validated manifest-provided `sha256`, `size_bytes`, release notes, signature URL, artifact kind/type/platform, publisher, and signer fields can be retained as declared metadata for future verification work.
- Added an internal update-artifact download helper that caches release ZIPs under `%LOCALAPPDATA%\BUSCore\updates\downloads\`, requires manifest-declared `sha256`, enforces `size_bytes` when present, verifies the downloaded ZIP hash against signed manifest metadata, and records `hash_verified` state only.
- Added a safe ZIP extraction helper that unpacks `hash_verified` artifacts into `%LOCALAPPDATA%\BUSCore\updates\versions\<version>\` via a temporary extraction directory, rejects zip-slip / absolute-path / escaping / suspicious ZIP entries, requires exactly one `.exe` candidate, and records `extracted` state only.
- Added Windows EXE trust verification for extracted update artifacts: the verifier requires Authenticode `Status == Valid`, True Good Craft signer-subject matching, and the pinned production signer thumbprint `55474AA9A2D562022A6590D487045E069457F985`, then records conservative `exe_verified` state only.
- Added a narrow `verified_ready` promotion helper that writes `verified_ready` only when `hash_verified`, `extracted`, and `exe_verified` all agree on version/channel/hash/path data and the cached ZIP, extracted version directory, and extracted EXE still exist inside the confined update-cache roots.

### Changed
- Bumped `INTERNAL_VERSION` from `1.1.0.13` to `1.1.0.14` for the bounded reliability cleanup pass without changing public `VERSION`.
- Bumped `INTERNAL_VERSION` from `1.1.0.12` to `1.1.0.13` for the empty-except remediation and governance pass without changing public `VERSION`.
- Bumped `INTERNAL_VERSION` from `1.1.0.11` to `1.1.0.12` for the unused-import cleanup pass without changing public `VERSION`.
- Bumped `INTERNAL_VERSION` from `1.1.0.10` to `1.1.0.11` for the remaining information-exposure and CI workflow-permissions hardening pass without changing public `VERSION`.
- Bumped `INTERNAL_VERSION` from `1.1.0.9` to `1.1.0.10` for the Organizer path-injection hardening pass without changing public `VERSION`.
- Bumped `INTERNAL_VERSION` from `1.1.0.8` to `1.1.0.9` for the information-exposure hardening pass without changing public `VERSION`.
- Bumped `INTERNAL_VERSION` from `1.1.0.7` to `1.1.0.8` for the shared path-sanitizer follow-up hardening pass without changing public `VERSION`.
- Bumped `INTERNAL_VERSION` from `1.1.0.6` to `1.1.0.7` for the pre-PR security hardening governance/docs pass without changing public `VERSION`.
- Bumped `INTERNAL_VERSION` from `1.1.0.5` to `1.1.0.6` for the Manufacturing/Inventory UI correctness patch without changing public `VERSION`.
- Bumped `INTERNAL_VERSION` from `1.1.0.4` to `1.1.0.5` for security-tooling workflow governance without changing public `VERSION`.
- Required signed manifests for the default `/app/update/stage` service path while leaving read-only `/app/update/check` unsigned-manifest compatibility unchanged.
- Bumped `INTERNAL_VERSION` from `1.1.0.3` to `1.1.0.4` for update-staging signed-manifest enforcement without changing public `VERSION`.
- Restricted default FastAPI CORS from wildcard origins/methods to explicit loopback origins and explicit methods/headers, aligning browser-origin policy with BUS Core's local-first trust model.
- Bumped `INTERNAL_VERSION` from `1.1.0.2` to `1.1.0.3` for CORS loopback restriction without changing public `VERSION`.
- Hardened Docker Compose default exposure to publish BUS Core on host loopback only (`127.0.0.1:8765:8765`) while preserving the container-internal Uvicorn bind, and updated runtime/security/release docs to state LAN/public exposure is unsafe by default.
- Bumped `INTERNAL_VERSION` from `1.1.0.1` to `1.1.0.2` for Docker loopback exposure hardening without changing public `VERSION`.
- Added explicit route-local session-token dependencies to sensitive ledger, finance, config, update-check, and app-log reads; added explicit route-local token + write-gate dependencies to ledger, finance, config, and update-stage mutations without changing payload contracts or public `VERSION`.
- Reconciled stale `pyproject.toml` and `SOT.md` public-version mirrors to the existing canonical `VERSION` value `1.1.0` from `core/version.py`.
- Bumped `INTERNAL_VERSION` from `1.1.0.0` to `1.1.0.1` for the route-local guard consistency patch without changing public `VERSION`.
- Sidebar update UX now uses a manual `Update` button instead of a raw download link as the primary action; it calls `POST /app/update/stage` only on user click, shows in-progress status, and reports verified-ready restart guidance without forcing restart.
- Updated security/release docs (`README.md`, `04_SECURITY_TRUST_AND_OPERATIONS.md`, `05_RELEASE_UPDATE_AND_DEPLOYMENT_FLOW.md`) to reflect current behavior accurately: `/app/update/check` remains read-only, manual `/app/update/stage` performs trusted staging, launcher policy-based handoff occurs after DB lock on next start, and there is no overwrite, forced restart, or startup auto-stage.
- Bumped `INTERNAL_VERSION` from `1.0.4.4` to `1.0.4.5` for the EXE trust, `verified_ready`, and targeted governance/docs pass without changing public `VERSION`.
- Bumped `INTERNAL_VERSION` from `1.0.4.2` to `1.0.4.3` for the release-mirror tooling separation and manifest-signing script import-path hardening without changing public `VERSION`.
- Updated `.github/workflows/release-mirror.yml` to separate tooling checkout (`tooling_ref`) from release identity (`release_tag`), enabling manual `workflow_dispatch` backfills to use current signing tooling while mirroring historical releases like `v1.0.4`.
- Added `workflow_dispatch` inputs `release_tag` and `tooling_ref` to release-mirror workflow; `release_tag` specifies the historical release to mirror, `tooling_ref` (default: `main`) specifies the repo ref to checkout for current `scripts/sign_manifest.py` and other tooling.
- Added pre-sign debug step to release-mirror workflow that verifies `scripts/sign_manifest.py` exists before signing, failing with a clear error message if the checked-out `tooling_ref` is missing the signing script.
- Added PYTHONPATH environment variable to release-mirror signing step to ensure core module imports resolve correctly in GitHub Actions.
- Added repo-root sys.path bootstrap to `scripts/sign_manifest.py` so it can be run directly from shell or CI without requiring PYTHONPATH to be preset, allowing `from core.runtime.manifest_trust import ...` to succeed.
- Updated `05_RELEASE_UPDATE_AND_DEPLOYMENT_FLOW.md` release-flow documentation to reflect that manual `workflow_dispatch` backfills validate `release_tag` as strict `vX.Y.Z` and derive manifest versioning from that requested tag instead of from the checked-out tooling ref.
- Bumped `INTERNAL_VERSION` from `1.0.4.1` to `1.0.4.2` for the secure-update foundation governance/signing-pipeline alignment pass without changing public `VERSION`.
- Documented that the release mirror now signs generated `stable.json` into `stable.signed.json` with `BUSCORE_MANIFEST_SIGNING_PRIVATE_KEY`, verifies backward-compatible `latest.version` / `latest.download.url` plus Ed25519 signature metadata, verifies against Core's pinned public key policy, and publishes the signed manifest in place as `manifest/core/stable.json`.
- Clarified secure-update limits: read-only update-check unsigned compatibility remains available, manual update staging now requires trusted signed manifests, internal helpers support hash-verified ZIP download, safe extraction, EXE Authenticode/publisher/thumbprint verification, and conservative `verified_ready` promotion inside the local update cache, but there is still no forced restart or auto-apply behavior.
- Added launcher-level DB ownership preflight so duplicate native launches are rejected before migrations, server bind, or browser open while retaining the app-level startup guard for server-only entrypoints.
- Bumped `INTERNAL_VERSION` from `1.0.4.0` to `1.0.4.1` for the DB ownership/single-instance launcher hardening without changing public `VERSION`.
- Bumped `INTERNAL_VERSION` from `1.0.3.2` to `1.0.3.3` for the final pre-release update-hardening governance pass without changing public `VERSION`.
- Corrected release mirror asset naming authority from `TGC-BUS-Core-<VERSION>.zip` to `BUS-Core-<VERSION>.zip` so release download, R2 mirror path, and manifest `latest.download.url` naming are aligned with the canonical artifact convention.
- Documented this release as an update-chain hardening bridge release: manifest compatibility is preserved for existing clients using top-level `latest.version` and `latest.download.url`, while new clients can consume channel-aware/additive metadata.
- Hardened non-stable update channel behavior so partner/test/LTS/security-hotfix lanes require explicit channel entries and do not silently fall back to public channel-less stable/latest manifests.
- Hardened manifest metadata handling so optional `sha256`, `size_bytes`, `release_notes_url`, `signature_url`, artifact token fields, publisher, and signer metadata are validated for shape when present and retained internally as declared values only.
- Restored the API error-code contract for blocked localhost/private/link-local/loopback/unspecified manifest URLs: policy-denied hosts return `manifest_url_not_allowed`, while malformed URLs and bad schemes remain `invalid_manifest_url`.
- Documented Phase 0A update-check behavior correction: update checks are default-on / opt-out, startup checks are one-shot and gated by `updates.enabled !== false` plus `updates.check_on_startup !== false`, manual "Check now" remains available, and hidden 15-minute polling/localStorage stale tracking has been removed.
- Corrected release-pipeline documentation to state current limits plainly: BUS Core does not auto-download/install/stage updates, does not verify artifact hash/signature/publisher/size yet, code signing remains manual post-build, release automation publishes the stable lane only, and Docker images are currently GHCR `latest` plus commit-SHA tags without SemVer tags, signing, SBOM/provenance, scanning, or formal Docker update policy.
- Corrected the Bandit remediation audit log: `pyproject.toml` currently has no `[tool.bandit]` baseline, so previous wording that claimed one was added was documentation drift.
- Bumped `INTERNAL_VERSION` from `1.0.3.1` to `1.0.3.2` for the RID security hardening governance-alignment pass without changing public `VERSION`.
- Hardened local RID handling as boundary-adjacent integrity logic: new RID generation now emits `local:v2:<sig32>:<payload>` using a stronger signature construction.
- Preserved backward compatibility for valid standing legacy RIDs (`local:<sig10>:<payload>`) via old-read/new-write behavior.
- Tightened commit path authority so when `src_id` / `dst_parent_id` are present, RID resolution is authoritative and invalid RID values fail closed instead of silently downgrading to raw-path fallback.
- Added strict RID parsing and payload validation (grammar, prefix/version, signature shape, URL-safe Base64 decode, UTF-8 decode, root match, traversal/escape, ambiguous root handling) with explicit fail-closed outcomes.
- Resolved Bandit `B324` in `core/reader/ids.py` via real hardening (no suppression, no `usedforsecurity=False` workaround).
- Reconciled `pyproject.toml` and `scripts/_win_version_info.txt` to the canonical public `VERSION` value `1.0.3` from `core/version.py`.
- Bumped `INTERNAL_VERSION` from `1.0.3.0` to `1.0.3.1` for this governance/build-enforcement repository change.
- Updated the release and agent governance docs to reference the new hard validation scripts and workflow instead of prose-only policy.
- Completed a docs-only governance and stability realignment across SOT, system maps, contract docs, release docs, and README so BUS Core is described consistently as the sovereign local trust anchor rather than an expansion-stage product.
- Corrected the stale `SOT.md` header from `v1.0.2` to `v1.0.3` to match the canonical release authority in `core/version.py`.
- Final fortheemperor cleanup: aligned `dev.writes_enabled` config-model default with fresh-install write-enabled truth, removed active Settings ownership of `close_to_tray`, stubbed Theme control to honest system-only mode, and strengthened sidebar BUS Core brand composition.
- Bumped `INTERNAL_VERSION` from `1.0.2.9` to `1.0.2.10` without changing public `VERSION`.
- Completed fortheemperor UI authority cleanup and route/module standardization passes across settings, contacts/vendors, manufacturing, inventory, and recipes using narrow reviewable changes.
- Completed contract-to-form parity remediation scopes for inventory, contacts, manufacturing, and recipes.
- Updated Recipes count-unit presentation policy so internal base unit `mc` is UI-hidden and operator-facing selectors present `ea`, while preserving backend/storage authority.
- Recorded write-gate operator-control finding: persisted `dev.writes_enabled` authority exists, while active UI has no direct writes toggle exposure.
- Removed dead UI card modules: `core/ui/js/cards/dev.js`, `core/ui/js/cards/fixkit.js`, `core/ui/js/cards/organizer.js`, `core/ui/js/cards/tasks.js`, `core/ui/js/cards/writes.js`.
- Bumped `INTERNAL_VERSION` from `1.0.2.8` to `1.0.2.9` without changing public `VERSION`.
- Bumped `INTERNAL_VERSION` from `1.0.2.7` to `1.0.2.8` without changing public `VERSION`.
- Normalized `/app/system/state` and `/app/system/start-fresh` internal failures to return stable structured error envelopes instead of raw string details.
- Made the Home transaction dashboard disclose placeholder-only data whenever `/app/transactions*` still returns stub responses, instead of rendering stub-backed widgets as if they were live business data.
- Aligned manufacturing journaling with the canonical journal authority so runtime writes, restore/archive behavior, and isolated smoke all use `BUS_MANUFACTURING_JOURNAL` or the shared runtime `JOURNAL_DIR` instead of a separate LOCALAPPDATA-only path.
- Refreshed `scripts/_win_version_info.txt` to canonical `1.0.2` metadata so the tracked Windows version-info template matches the current build output.
- Corrected the release validation helpers so `smoke_isolated.ps1` quotes the dev-helper launch path under spaced Windows repo roots, auto-selects a free local port when `8765` is already occupied, `scripts/smoke.ps1` honors the wrapper's `%LOCALAPPDATA%` isolation path and `BUS_DB`-derived journal location, and `scripts/release-check.ps1` now hard-fails when smoke or build exits non-zero.
- Bumped `INTERNAL_VERSION` from `1.0.2.6` to `1.0.2.7` without changing public `VERSION`.
- Reconciled `API_CONTRACT.md` against the live runtime so canonical business routes, supported operational protected routes, and secondary or legacy or drifted routes are documented as separate tiers.
- Corrected the declared contract for update check, system state, finance, item archive-delete behavior, canonical ledger history, and manufacturing run responses to match the current mounted surface and tests.
- Documented the current auth truth plainly where supported routes depend on middleware protection or lack a route-local write gate, rather than implying a cleaner authority model than the runtime actually uses.
- Bumped `INTERNAL_VERSION` from `1.0.2.5` to `1.0.2.6` without changing public `VERSION`.
- Reconciled auth validator authority so `core.api.http` owns protected-route validation, `AppState.tokens` is the canonical runtime token source, and `tgc.security.require_token_ctx` now delegates as a compatibility wrapper.
- Demoted `SESSION_TOKEN` and `session_token.txt` to secondary bootstrap/runtime mirrors instead of the normal request-validation authority.
- Reconciled config authority so `%LOCALAPPDATA%\BUSCore\config.json` is the single app-runtime settings authority, while `%LOCALAPPDATA%\BUSCore\app\config.json` is read only as a one-way legacy fallback for recognized older keys.
- Moved durable `writes_enabled`, `role`, and `plan_only` persistence under the canonical root config file without changing public `/app/config` or `/policy` route shapes.
- Aligned `SOT.md`, the config/security authority maps, and the Settings UI copy with the exact canonical Windows path strings the config-authority drift guards enforce.
- Reconciled release authority so `.github/workflows/release-mirror.yml` reads `core/version.py`, fails unless the release tag equals `v{VERSION}`, and publishes manifest `latest.version` from canonical `VERSION`.
- Repaired `scripts/release-check.ps1` to validate the real current release chain: `smoke_isolated.ps1`, `build_core.ps1`, and the expected `dist/BUS-Core.exe` plus `dist/BUS-Core-<VERSION>.exe` artifacts.
- Aligned release/update documentation and README wording with actual behavior: Lighthouse remains the default manifest URL, checksum metadata may be published, and the app does not verify checksum, signature, publisher, or artifact size before surfacing `download_url`.

### Tests
- Added focused coverage for safe import preview/commit response shaping and sanitized transform proposal/policy output.
- Added focused Organizer path-safety coverage for valid in-root planning, traversal/start-path rejection, drive/UNC/device/null-byte rejection, malicious normalized-name rejection, and source guard checks.
- Added focused coverage for protected response sanitization and dev diagnostic route gating.
- Extended path-safety regression coverage for drive-relative, UNC/device, double-slash, tilde, and valid absolute in-root path handling.
- Added focused regression coverage for sandbox command construction, legacy router dispatch, admin preview rendering, and path traversal/outside-root rejection.
- Passed `node --check core/ui/js/cards/manufacturing.js`.
- Passed `node --check core/ui/js/cards/inventory.js`.
- Passed `node --check core/ui/js/lib/item-display.js`.
- Passed `git diff --check -- core/ui/js/lib/item-display.js core/ui/js/cards/inventory.js core/ui/js/cards/manufacturing.js`.
- Smoke was reported green for this focused UI correctness patch.
- UI contract audit was not completed: `scripts/ui_contract_audit.ps1` currently fails to parse at line 103, and `scripts/ui_contract_audit.sh` currently fails under bash because CRLF leaves `set: pipefail\r: invalid option name`.
- Added focused update-policy and manifest-validation coverage for allowed/rejected channels, stable backward compatibility, non-stable channel isolation, invalid metadata rejection, declared metadata retention, and the localhost/private-host error-code contract.
- Added targeted RID security coverage in `tests/test_reader_rid_security.py` for legacy compatibility, v2 resolution, malformed/tampered rejection, and mixed legacy/v2 commit-reader flows.
- Added Phase D validation coverage asserting the Home dashboard keeps explicit placeholder disclosure while it still depends on `/app/transactions*` stub routes.
- Extended config drift coverage to assert canonical path ownership, one-way legacy fallback behavior, and config startup wiring.
- Added auth-authority coverage for wrapper delegation, runtime-token precedence, configured session cookie extraction, shared route protection behavior, and code/docs drift alignment.
- Extended version drift coverage to assert release workflow tag/version checks, canonical asset naming, and truthful `release-check.ps1` wiring.

## [0.11.1] - 2026-03-08

### Changed
- Bumped the core patch version from `0.11.0` to `0.11.1`.
- Added this changelog entry to summarize the version bump update.

## [1.0.0] - 2026-03-05

### Added
- First-run onboarding wizard
- Demo dataset environment
- EULA acceptance with scroll lock
- Inventory batch visualization
- Settings UI grouping
- Backup + restore

### Fixed
- Inventory quantity rendering
- Batch remaining/original display
- EULA file path resolution

### Notes
BUS Core v1.0.0 marks the first stable release of the local-first shop ERP system.
## [1.0.0] - 2026-03-04

BUS Core v1.0.0 establishes the platform as a **local-first manufacturing ledger kernel** with deterministic database behavior, onboarding workflow, and controlled update signaling.

This release marks the first stable version of BUS Core.

### Added

- Deterministic first-run onboarding wizard.
- Mandatory EULA acceptance gate during onboarding.
- Demo environment using a pre-seeded demo database.
- "Start Fresh Shop" action to transition from demo environment to production database.
- System runtime mode support (`demo` vs `production`).
- Settings-based update check (manual; current startup-check default is documented under `[Unreleased]`).
- Semantic versioning for BUS Core releases.
- Public API contract documentation.

### Changed

- Canonical UI routing stabilized in `core/ui/app.js`.
- First-run logic now relies on backend `/app/system/state`.
- Initial database state detection standardized.

### Fixed

- Hash routing suppression bug causing the first click to be ignored.
- Wizard redirect logic when default route already present.

### Notes

BUS Core remains:

- Local-first
- Offline-capable
- Zero telemetry
- Deterministic database behavior

Future releases will prioritize stability, bug fixes, and incremental polish rather than feature expansion.

### Added
- Initial update check system with `/app/update/check` for manifest-based version checks and normalized six-field response surface.

### Security
- Hardened update manifest fetch path with deterministic SSRF guards, redirect rejection (`follow_redirects=False`), JSON-only validation, and streaming 64KB size cap enforcement.

### UX
- Settings now supports manual "Check now" with conditional Download action, plus optional startup update notice when both update config gates allow it.
- launcher: open /ui/shell.html without a hash to preserve deterministic first-run onboarding routing.

### Tests
- Added/updated update-check coverage for streaming size cap enforcement, strict SemVer handling, manifest URL validation and SSRF cases, redirect/content-type behavior, and response contract key stability.
- Finance page (`#/finance`) with KPI summary and transaction history.

### API
- Added finance read endpoints: `/app/finance/summary` and `/app/finance/transactions`.

### Correctness
- Enforced sales aggregation barriers by `source_id` and stock-authority COGS derivation from sold stock movements.
- Added double-count guard regression test for repeated summary reads.

### Tests
- Added `tests/api/test_finance_double_count_guard.py` and expanded finance suite coverage across summary, transactions, stock-authority, and validation scenarios.

- First-run onboarding wizard (`#/welcome`) with deterministic backend boot probe.

### API
- Added `/app/system/state` for first-run detection and readiness reporting.

### UX
- Auto-launch onboarding only on clean DB; Settings button to re-run onboarding.

### Tests
- Added/updated `system_state` tests covering empty/non-empty/status and canonical failure envelope.

## [0.12.0] — 2026-03-04 — Finance Stabilization & Archive Model

### Added
- `items.is_archived` column (additive, non-breaking).
- Archive semantics for Items.
- Smoke isolation wrapper (`scripts/smoke_isolated.ps1`).

### Changed
- `DELETE /app/items/{id}` now archives items with history instead of returning `409`.
- `GET /app/items` excludes archived items by default.
- Optional `?include_archived=true` query parameter added for full item listings.

### Fixed
- Prevented orphaned finance history via hard delete path by archiving when history exists.
- Ensured smoke tests cannot mutate working database by forcing temporary `BUS_DB` in smoke wrapper.

### Security / Integrity
- Ledger invariants preserved.
- Finance remains fail-closed for missing Item resolution.

## [0.11.0] — 2026-02-25 — System Normalisation

### Added
- **Canonical Unit Model**: All inventory quantities are now stored as integer base units (milli-count `mc` for count dimension; `1 ea = 1000 mc`). The canonical helper `normalize_quantity_to_base_int()` is the single authority for all unit conversions. Hardcoded multipliers outside this helper are non-compliant.
- **Cost Authority Rule**: `unit_cost_cents` is always cost-per-human-unit (`item.uom`). Multiplying `unit_cost_cents` by base quantities directly is forbidden. General and manufacturing cost formulas now convert base→human before applying costs.
- **Recipes v2 Contract**: Recipe payloads accept and respond with v2 fields; legacy `qty_base` keys are rejected.
- **Ledger History v2 Response**: `/app/ledger/history` returns human-readable fields (`quantity_decimal`, `uom`) by default; raw base fields hidden unless `?include_base=true`.
- **Finance Refund v2 Contract**: Refund endpoint enforces v2 payload; legacy `qty_base` on refund is rejected.
- **API Governance Document**: Added `API_CONTRACT.md` as the authoritative API contract reference.
- **UI Deep-link Routing (Phase B)**:
  - `index.html` de-brained to a redirect stub; single SPA authority is `shell.html` / `app.js`.
  - Legacy `router.js` disabled by default.
  - `app.js`: `normalizeHash`, alias redirects (`#/dashboard→#/home`, `#/items→#/inventory`, `#/vendors→#/contacts`), `BUS_ROUTE` param capture, dedicated 404 page.
  - Deep-links for `#/inventory/<id>`, `#/contacts/<id>`, `#/recipes/<id>` (happy path + not-found redirect).
- **Inventory UX Polish**: Dimension-safe UOM dropdown filtering; remaining qty display without legacy int reconstruction; metadata-only save; warn-on-blank-quantity.
- **Audit Tooling**: `scripts/ui_contract_audit.sh` and `scripts/ui_phaseA_structural_guard.sh` hardened (path normalisation, controlled exclusions, zero false positives).
- **Test Coverage**: Phase 2A/2B/2D regression suites; smoke harness deterministic with canonical stock-in/out seeding; FIFO ordering assertions; count items with explicit `uom=ea`.
- **Launcher**: Tray icon now uses `core/ui/Logo.png` via pystray for correct Windows tray display.

### Changed
- Manufacturing service: output quantities and all intermediate values use base-integer arithmetic. `float()` removed from cost path; `Decimal` used throughout for round-half-up cost authority.
- Manufacturing costing: per-output unit cost computed as `round_half_up_cents(total_input_cost_cents / human_output_qty)`. Division by base output quantity forbidden.
- Smoke harness: replaced `/app/adjust` seeding with canonical `/app/stock/in` and `/app/stock/out` v2 contracts; deterministic end-to-end runs green.
- SOT.md: sealed with Phase 0–1 authority locks and Phase 2A–2D verification evidence.

### Breaking Changes
- **`qty_base` keys removed from Recipes, Ledger, and Finance (Refund) responses**. Consumers must migrate to `quantity_decimal` + `uom` fields. See Migration Notes below.
- **Base unit for count is `mc` (milli-count), NOT `ea`**. Any code that assumed `ea` as storage base with multiplier=1 is non-compliant. Use `normalize_quantity_to_base_int()`.
- **Manufacturing endpoint rejects legacy `quantity` key**. Use `quantity_decimal` + `uom` in all manufacture run payloads.

### Migration Notes
1. **Recipes payload**: Replace `qty_base: <int>` with `quantity_decimal: "<decimal>"` + `uom: "<uom>"` in recipe component definitions.
2. **Ledger history clients**: Default response no longer includes `qty_change` (base int). Use `quantity_decimal` + `uom`. Pass `?include_base=true` if base fields are required for internal audit.
3. **Finance refund**: Remove `qty_base` from refund payloads. Use `quantity_decimal` + `uom`.
4. **Count inventory**: Any client computing `qty * price` directly must call the backend cost API. Count items use `mc` base; 1 unit = 1000 mc in storage.
5. **Manufacturing runs**: Replace `quantity` payload key with `quantity_decimal` (string decimal) + `uom`.

## [0.10.1] — 2026-02-10
### Added
- Registered pytest markers in `pytest.ini` for `unit`, `api`, `integration`, `smoke`, and `slow`.
- Added `tests/TEST_PLAN.md` and `tests/RUNNING_TESTS.md` to document coverage and test execution.
- Added a high-signal finance invariant test for refund cash-only behavior.

### Changed
- Hardened plugin import-guard tests to use tmp-path plugin roots and avoid repository pollution.
- Reduced duplicated smoke assertions in manufacturing flow tests while preserving core invariants.
- Strengthened inventory journal purchase assertions by validating `qty_stored` updates.
- Marked index/path tests as `unit` and removed brittle path bootstrap setup.

## [0.8.8] — 2025-12-08
### Changed
- Windows restore: reliable on SQLite/Windows via lazy SQLAlchemy engine (NullPool), indexer worker-only, explicit stop around restore, WAL checkpoint + handle disposal, bounded exclusive check, atomic replace (MoveFileEx), and journal archive/recreate. Returns `{ "restart_required": true }` on success.
- Smoke harness: commit uses authenticated WebSession (no background job cookie loss); fast fail for restore lock contention; deterministic end-to-end run now green.
- Logging: clear `[restore] …` breadcrumbs; consistent request log lines.

### Fixed
- Restore 401 during `/app/db/import/commit` when executed from background jobs (cookies lost). Smoke now maintains session and validates error envelope shapes.

### Removed
- Redundant/stale dev scripts and assets (see repo pruning below).

## [0.8.7] — 2025-12-08
### Changed
- Error UX: all non-2xx responses are visible; `400` keeps dialogs open (field errors), `5xx/timeout` shows persistent banner; unified error parsing for string/object/list variants.

## [0.8.6] — deferred
- Routing/deep-links polish moved to last pre-0.9 batch (UI).

## v0.8.3
- Journals append only after database commits; restore archives and recreates journals.
- Password-based AES-GCM exports to `%LOCALAPPDATA%/BUSCore/exports` with preview/commit restore flow.
- Admin UI card for export/restore plus smoke coverage for reversible restores.

## v0.8.2
- Single-run POST contract for manufacturing runs.
- Fail-fast manufacturing (shortages=400, no writes).
- Atomic commit on success.
- Output costing rule (round-half-up).
- Manufacturing never oversells.
- Adjustments aligned to FIFO semantics.

## v0.8.1
- Core is tierless; removed all licensing logic and Pro gating.
- `/health` is tier-blind: returns only `{ ok, version }`.
- Deleted `/dev/license` and license.json handling.
- Removed Pro-only features (RFQ, batch automation, scheduled runs).
- **UI:** Removed license/tier badge and all “Pro/Upgrade” wording.
