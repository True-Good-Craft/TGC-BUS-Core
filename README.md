# TGC Business Utility System — BUS Core
[![Open BUS Core](https://img.shields.io/badge/Open%20BUS%20Core-Run%20It%20Now-FF6D00?style=for-the-badge&logo=windows&logoColor=white)](https://buscore.ca/?src=github_readme_1)

BUS Core helps small shops track materials, manufacture products from recipes, manage jobs and issue invoices. Run it on your own computer for free. Your records stay portable and the core workflows work offline without a hosted account or subscription.

[Windows download and setup](#installation-windows) · [Docker setup](#run-with-docker) · [Data and backups](#data--persistence) · [Report a vulnerability](https://github.com/True-Good-Craft/TGC-BUS-Core/blob/main/SECURITY.md)

![License](https://img.shields.io/badge/License-AGPLv3-blue.svg)
![Docker](https://img.shields.io/badge/Docker-GHCR-blue?logo=docker)
![Platform](https://img.shields.io/badge/Platform-Windows-blue.svg)
![Status](https://img.shields.io/badge/Status-Stable-brightgreen.svg)
[![Discord](https://img.shields.io/badge/Discord-Join%20Us-7289da.svg)](https://discord.gg/qp3rc5CxdM)
[![Sponsor](https://img.shields.io/badge/Sponsor-GitHub%20Sponsors-24292f.svg?logo=githubsponsors)](https://github.com/sponsors/truegoodcraft)

<a href="https://sourceforge.net/projects/tgc-bus-core/" target="_blank" rel="noopener noreferrer"><img src="https://a.fsdn.com/con/app/syndication/badge_img_direct/oss-rising-star/oss-rising-star/?variant_id=sf" alt="BUS Core is a SourceForge Rising Star (November 2026)" width="72" height="72"/></a>


---

## What Is BUS Core?

BUS Core is the sovereign local system of record for workshops that build real things in small batches.

It is meant to be boring in the right ways: stable, predictable, reviewable, and fully usable on its own.

Core owns the canonical business logic, local data model, and operator-safe base workflows. Managed hosting and services remain optional and must not create a divergent BUS fork.

It replaces:

- Spreadsheets
- Paper logs
- Ad-hoc tracking systems
- Expensive SaaS platforms

With:

- One local database
- Real production costing
- Ledger and movement history
- Complete data ownership

It is built for operators who want control and continuity, not SaaS dependency.

---

## Who BUS Core Is For

- Small manufacturing shops
- Makerspaces
- Custom fabricators
- Repair and prototyping shops
- Solo operators

If you build physical products and want local authority over inventory, costing, and operating records, BUS Core is for you.


Use case example:
https://buscore.ca/use-cases/laser-engraving-shop/?src=github_readme_usecase


---

## What It Tracks

- **Materials & Consumables**  
  Track stock by unit (grams, millimeters, milliliters, each), with batch numbers, cost, and purchase dates.

- **Recipes**  
  Define how materials become products. Costs are calculated using FIFO from real purchase batches.

- **Jobs & Invoices**
  Track customer commitments, line items, status and notes. Creating an invoice from a job opens its existing non-void invoice or creates a draft. You can issue, print, mark paid or void invoices. Job and invoice lines do not move inventory. Marking an invoice paid records a local sale.

- **Manufacturing & Products**
  Manufacture products from recipes, set product prices, and compare real costs to sales.

- **Vendors**  
  Track supplier pricing and purchasing history over time.

BUS Core focuses on operations and production costing.  
It is not a full accounting system—and is not trying to be.

## Product Direction

Self-managed BUS Core includes the complete local workflows. For help with hosting, updates, backups, monitoring and support, [ask True Good Craft about Managed BUS](https://buscore.ca/managed-bus-inquiry). This is an inquiry for a separately scoped service. General production availability has not been announced.

## Still Not Included

BUS Core remains serious manufacturing operations software, not a full accounting suite. It does not include full POS, full accounting, QuickBooks/Wave sync, automatic reorder, full job scheduling, cloud synchronization, payment links, customer portals, or recurring billing.

## Privacy and network activity

**Update checks** are enabled by default. You can turn off automatic checks and still use **Check now**. A performed check contacts the configured manifest service and can affect request counts even when product telemetry is off.

**Product telemetry** is optional. BUS Core waits for disclosure acknowledgement and an enabled preference before sending events. Use the separate sharing buttons in Settings. After owner setup, changing this choice requires `settings.manage`. Authorized opt-out remains available with business writes disabled. Turning telemetry off blocks new events and new delivery batches. Clearing pending and failed events is best effort. An active delivery batch may continue, including a request already in flight. Cumulative counters and milestone history remain.

Events contain a name, event ID, timestamp, app version, release channel and broad operating-system category. They exclude business records, file paths, personal details and persistent installation identifiers. Events cover startup, release adoption, update activity, reliability and first use of major features. Restore attempts, restore completions and import successes or failures can be reported repeatedly. A successful restore can produce both completion events.

Delivery allows up to three attempts when triggered. A queued event needs acknowledgement of its exact ID. Failed events can remain in a bounded local file. Home and the transparency report show telemetry as On, Off or Unavailable. On means your choice permits sharing, not that anything was delivered. See [Operations](https://github.com/True-Good-Craft/TGC-BUS-Core/blob/main/OPERATIONS.md) for status, retry limits and known discrepancies.

---

## Key Features

- **Open Source Core** — AGPLv3 or later
- **Precision Inventory** — FIFO batch valuation with metric units
- **Manufacturing Engine** — Recipe-based builds with atomic commits
- **Jobs & Invoices** — Local job tracking and invoice truth without cloud billing dependency
- **Inventory ledger** — Review recorded stock movements and batch history
- **Local & Private** — SQLite database with password-based encrypted backup export support
- **Theme Variants** — Forge Dark default plus Clean Light, Workshop Slate, and High Contrast UI variants
- **Windows Native, Docker Optional** — Native Windows runtime, container support for other environments

---

## Getting Started

### Prerequisites

- Windows (primary support)
- Linux / macOS (supported via Docker)

---

## Installation (Windows)

1. Download the Windows ZIP from [BUS Core releases](https://github.com/True-Good-Craft/TGC-BUS-Core/releases).
2. Extract the ZIP and run the executable. No installer is required.
3. Open the dashboard from the tray if the browser does not open automatically.

The application runs in the **system tray**.  
Double-click the tray icon to open the dashboard. Right-click for **Open Dashboard**, **Show Console**, or **Quit BUS Core**. The Windows launcher uses the native notification area. Docker runs without a desktop tray.

---

## First use and local accounts

With no users, you can work locally without creating an account. Choose **Secure this BUS Core** to set up the first owner. Save the recovery codes somewhere private when they appear. Each code works once.

After setup, protected screens require a login. The local bootstrap token no longer grants access. Keep the deployment on loopback even after setting up accounts. See [Security Policy](https://github.com/True-Good-Craft/TGC-BUS-Core/blob/main/SECURITY.md) for the access model and reporting instructions.

## Development Mode

Enable development features with the canonical launcher flag or environment variable:

```powershell
$env:BUS_DEV = "1"
python launcher.py --dev
```

On shells that support inline environment assignment:

```bash
BUS_DEV=1 python launcher.py --dev
```

`BUS_DEV=1` exposes development-only surfaces and detailed errors. It does not bypass session authentication and does not suppress or redirect native product telemetry.

Do not run write-producing smoke tests against a running application. They create items, contacts, stock, purchase and manufacturing records on whatever server answers, which can hold your real data. The dedicated isolated helper, `scripts\smoke_isolated.ps1`, is for approved procedures only. It checks a per-run response before testing and uses a separate URL prefix for each disposable server.

Development scripts are included in the source tree.

---

## Architecture

Read [`AGENTS.md`](https://github.com/True-Good-Craft/TGC-BUS-Core/blob/main/AGENTS.md) before repository work, [`SOT.md`](https://github.com/True-Good-Craft/TGC-BUS-Core/blob/main/SOT.md) for canonical behavior and architecture, and [`OPERATIONS.md`](https://github.com/True-Good-Craft/TGC-BUS-Core/blob/main/OPERATIONS.md) for side-effect-aware diagnostics and Lighthouse/telemetry access.

---

## Run with Docker

```bash
docker compose up --build

# or, without Compose:
docker pull ghcr.io/true-good-craft/tgc-bus-core:latest
docker run -d --name bus-core -v bus_core_data:/data -p 127.0.0.1:8765:8765 ghcr.io/true-good-craft/tgc-bus-core:latest
```

Choose one method. Both examples use the same container name and port. Compose and the standalone command use separate named volumes, so switching methods can open an empty database.

`docker compose up --build` builds from your local checkout. The `docker pull` command uses the published image. There, `latest` is the last Docker build the owner intentionally published, for a public release or an approved interim build, so it can lag `main`. Merging to `main` does not publish. Each publication is also tagged with its full commit SHA. Windows releases are published separately.

Publishing does not update a running container. To update, pull the image and recreate the container with the same data volume.

Open BUS Core using `http://localhost:8765` or `http://127.0.0.1:8765` (adjust the port if needed). Custom hostnames, machine names and LAN addresses receive HTTP 400, including for health checks. This applies to Windows and Docker.

Both examples publish the port on host loopback only. Account setup alone does not make LAN or public hosting safe. Non-loopback deployments need separate network and host access controls.

### Auto-Open Scripts

#### Windows

```powershell
scripts\up.ps1
```

#### macOS / Linux

```bash
./scripts/up.sh
```

### Health Check

```bash
curl http://localhost:8765/health
```

`/health` proves only that a process responds with its public version. The request is logged; it does not prove database, telemetry, Lighthouse, or Agent Smith health. Do not start BUS Core merely to obtain this response.

UI:

```
http://localhost:8765/ui/shell.html
```

### Stop

```bash
docker compose down
# or
docker stop bus-core
docker rm bus-core
```

---

## Run Natively (Windows)

For a source checkout, use Python 3.11 on Windows. From the repository root in PowerShell, create an isolated environment and install the [reviewed Windows dependencies](https://github.com/True-Good-Craft/TGC-BUS-Core/blob/main/docs/dependency-management.md).

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --require-hashes -r requirements-windows.lock.txt
python -m pip check
python launcher.py
```

With the environment active, `& ".\Run Core.bat"` also starts the launcher with development mode off.

`launcher.py` is the canonical native entry. It boots the canonical HTTP runtime from `core.api.http:create_app()` and opens `/ui/shell.html`.

UI:

```
http://localhost:8765/ui/shell.html
```

### The prepared `.venv`

- Create `.venv` once. After a lock file changes, for example when you update your checkout, run the `--require-hashes` install again. Nothing detects an out-of-date `.venv` for you.
- The smoke and development helpers (`run-smoke.bat`, `scripts\smoke_isolated.ps1`, `scripts\launch.ps1`) use this `.venv`. They never create it or install into it. `smoke_isolated.ps1 -PythonPath` uses the interpreter you name instead.
- Before starting, the helpers check only that the interpreter exists and can import `fastapi` and `uvicorn`. Passing that check does not show that the environment matches the lock files.
- Tested versions are Python 3.11 for native Windows and release builds, and Python 3.12 for Linux CI and Docker. Other versions are not blocked, but they are unverified.
- The build script and the release gate still install their own hash-locked dependencies as part of an approved build.

> For development, `scripts\launch.ps1` uses the first available database path in this order: `-DbPath`, `BUS_DB`, then `data\app.db`. Relative paths resolve from the repository root. Use only development databases for overrides. `-DbPath` selects only the database. It does not isolate other application state, such as journals or exports.

---
## Data & Persistence

BUS Core stores business records in SQLite. Configuration, journals, logs and update files are separate. Theme preferences live in the browser.

- Windows production defaults to `%LOCALAPPDATA%\BUSCore\app\app.db`. Runtime settings live in `%LOCALAPPDATA%\BUSCore\config.json`.
- Docker sets `BUS_DB=/data/app.db`. Keep the volume mounted at `/data` when replacing the container. Removing the volume deletes the database it contains.

Use **Settings → Administration** for password-encrypted database export and restore. Keep the export and password safe. A database export does not capture every separate file or browser preference. See [Data lifecycle](https://github.com/True-Good-Craft/TGC-BUS-Core/blob/main/docs/DATA_LIFECYCLE.md) for storage details.

---

## Philosophy

BUS Core is built on three principles:

1. Local-first by default
2. Predictable, operator-safe behavior
3. User owns their data and operating continuity

Software for small shops should preserve trust, not manufacture dependency.

---

## Support BUS Core

BUS Core is supported through GitHub Sponsors and the BUS Core support page:

- GitHub Sponsors: https://github.com/sponsors/truegoodcraft
- BUS Core support: https://buscore.ca/support

## Acknowledgements

In November 2026, BUS Core received a [SourceForge](https://sourceforge.net/projects/tgc-bus-core/) Rising Star award. Thank you to everyone who has downloaded, tested, reported bugs, and shared BUS Core with other shops.

## Security & Release Verification

BUS Core runs locally and does not require network access for normal use.

- Windows release builds are produced from `scripts/build_core.ps1` and `BUS-Core.spec`; `-Release` enables Authenticode signing and the verified release ZIP bundle.
- Release mode requires the governed Python 3.11 build environment, the pinned PyInstaller toolchain, a current-user code-signing certificate matching the configured thumbprint, and Windows SDK `signtool`. Pass `-SignToolPath` when `signtool.exe` is not on `PATH`.
- Runtime and release dependencies are installed from platform-specific, hash-locked graphs; see [`docs/dependency-management.md`](https://github.com/True-Good-Craft/TGC-BUS-Core/blob/main/docs/dependency-management.md) for the governed refresh and verification procedure.
- The Windows release gate fails closed unless the onefile archive is complete, unsigned and signed launch smoke succeeds, the signer thumbprint and Authenticode signature verify, copied hashes match, and the final ZIP contains the expected executable and packaged documents.
- Update checks are default-on / opt-out. The sidebar startup controller is the only automatic owner and requests `source=startup`; the backend runs at most one startup check per app launch and enforces both `updates.enabled` and `updates.check_on_startup`. Manual `source=manual` checks remain available regardless of those automatic-check settings.
- The exact `GET /app/update/check` route is currently public. A performed check is non-staging discovery, but it is not a passive diagnostic: it makes the configured outbound request, writes request evidence, can affect Lighthouse count/rate/error evidence, and may enqueue product telemetry. While the first-check flag remains false, each performed check retries its best-effort config write; after a write succeeds, later checks do not rewrite it.
- Update-route analytics and optional product-event delivery are independent Lighthouse signal streams. Neither is a people, authenticated-client, unique-install, adoption, engagement, or retention count.
- BUS Core does not auto-download, auto-install, auto-stage on startup, or force restart.
- The sidebar "Update" button is manual and write-gated. It calls `/app/update/stage` only after the user clicks it.
- The update check path validates manifest URL policy, JSON/content type, payload size, strict SemVer, supported manifest shapes, configured channel selection, optional signed-manifest unwrapping, and optional artifact metadata shape.
- Current manifests must remain backward-compatible for deployed clients by keeping top-level `latest.version` and `latest.download.url`; new clients can additionally read `channels.<channel>`, additive metadata, and the top-level embedded Ed25519 `signature`.
- The release mirror signs the public manifest before upload using a private key stored outside the repo in GitHub secret `BUSCORE_MANIFEST_SIGNING_PRIVATE_KEY`; the matching public key is pinned in Core as `bus-core-prod-ed25519-2026-04-25`.
- Manual update staging now requires trusted signed manifests. Non-staging `/app/update/check` discovery still preserves unsigned-manifest compatibility.
- `/app/update/stage` runs the trusted manual staging chain: signed release selection, hash-verified ZIP download, safe extraction, EXE Authenticode plus True Good Craft signer checks with pinned thumbprint, and conservative version+sha keyed `verified_ready_versions` promotion. Legacy `verified_ready` is the compatibility/latest record and remains an active launcher fallback for valid older state.
- `/app/update/check` does not stage or launch artifacts, but it changes local and remote analytics evidence when a check is performed.
- BUS Core does not overwrite the running EXE. After successful staging, the launcher can hand off on next start (after DB ownership lock) using configured verified launch policy.
- Channel support exists in Core config for `stable`, `test`, `partner-3dque`, `lts-1.1`, and `security-hotfix`, but current release automation publishes the stable manifest lane only.
- BUS Core has DB/app ownership locking to prevent two live owners of the same DB/app root.
- Docker is a separate deployment lane. Docker Compose publishes the app to host loopback only by default; the container-internal Uvicorn bind remains `0.0.0.0` so Docker networking works. GHCR images are published manually, not on merge. They are tagged `latest` and the full commit SHA only; there are no SemVer image tags, image signatures, SBOM/provenance artifacts, image scans, or formal Docker update policy yet.
- See [Release and deployment](https://github.com/True-Good-Craft/TGC-BUS-Core/blob/main/05_RELEASE_UPDATE_AND_DEPLOYMENT_FLOW.md) for build checks and publication boundaries.

Note: Windows Defender or SmartScreen warnings may appear for new releases, especially when a binary is unsigned or has not yet built reputation.

## License

BUS Core is licensed under the GNU AGPLv3 or later.

You are free to use, modify, and self-host it.
If you offer it as a network service, you must provide source access.

See [LICENSE.txt](https://github.com/True-Good-Craft/TGC-BUS-Core/blob/main/LICENSE.txt) for details.

[https://buscore.ca](https://buscore.ca/?src=github_readme_1)

Maintained by True Good Craft (Canada)



