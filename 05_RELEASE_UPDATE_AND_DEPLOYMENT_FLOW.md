# 05_RELEASE_UPDATE_AND_DEPLOYMENT_FLOW

`scripts/validate_change_trace.py` checks revision and changelog coverage. Trace a Windows build through signing, publication, staging and next-start handoff. [Docker deployment](#docker-deployment-boundary) has a separate release path. [Security controls](04_SECURITY_TRUST_AND_OPERATIONS.md) cover enforcement. [Operations](OPERATIONS.md) governs update diagnostics.

## Version and Update Authority Matrix

In the current stabilization phase, trustworthy release infrastructure means operators can tell where version truth lives, what the app validates, and what it does not. Update checks are default-on / opt-out for a one-shot startup notice, manual checks remain available, and the app must stay honest about the limits of current verification.

| Concern | Implemented authority | Doc / tooling assumption | Status | Notes |
| --- | --- | --- | --- | --- |
| Runtime version | `core/version.py` | FastAPI app version, build script read from same source | Canonical | `VERSION` is the owner-controlled public/release SemVer source. |
| Internal working version | `core/version.py` | Internal reports may expose `INTERNAL_VERSION` | Canonical | `INTERNAL_VERSION` is `X.Y.Z.R`, for repo working revisions only, and must not flow into strict SemVer consumers. |
| Package metadata version | `pyproject.toml` | Packaging stub only | Checked mirror | `scripts/validate_version_governance.py` now fails if `pyproject.toml` diverges from canonical `core/version.py::VERSION`. |
| Version-governance mirrors | `scripts/validate_version_governance.py` + `.github/workflows/governance-guard.yml` | `SOT.md`, Windows version metadata, package metadata | Canonical guard | Canonical version mirrors are now machine-checked on push, pull request, and manual workflow runs. |
| Security audit workflow | `.github/workflows/security-audit.yml` | Python/fuzz source and locked dependency evidence | Canonical guard | Bandit Medium/High findings fail CI; hash-locked Linux/Windows runtime, test, and fuzz dependency audits are blocking. |
| Risk-based test selection | `docs/TESTING_POLICY.md` | Local and agent verification scope | Canonical policy | T0-T2 changes use proportional local targets; T3 and release candidates use the full regression chain. Critical-boundary rules override file counts, and CI remains independently governed. |
| Active cross-platform CI | `.github/workflows/ci.yml` | Push, pull request, and manual CI evidence | Canonical guard | Runs locked Linux 3.12 and Windows 3.11 compilation/full pytest plus bounded Linux Atheris harnesses; proportional local selection does not reduce this gate. |
| Release tag boundary | Release-triggered `.github/workflows/release-mirror.yml` checks `tag == v{VERSION}` and release tag target == default-branch commit; manual dispatch is a historical-backfill exception | GitHub release tags | Canonical boundary | Release-triggered publication enforces both checks. An explicitly owner-approved manual dispatch instead validates a requested existing tag as strict `vX.Y.Z` and intentionally skips those release-trigger checks. |
| Published manifest `latest.version` | Release-triggered runs read `core/version.py`; manual backfills parse the requested tag | Hosted manifest consumers | Canonical with explicit exception | New release publication uses canonical `VERSION`. Manual historical backfill derives `latest.version` from the requested tag so current default-branch tooling can mirror an older release. |
| Published manifest signature | `.github/workflows/release-mirror.yml` runs `scripts/sign_manifest.py` | GitHub Actions release workflow | Canonical | Generated `stable.json` is signed into `stable.signed.json`; a missing `BUSCORE_MANIFEST_SIGNING_PRIVATE_KEY` fails before manifest upload, although the versioned R2 release asset may already have been uploaded. |
| Manifest public-key trust policy | `core/runtime/manifest_keys.py` | Core runtime verifier and release workflow verification step | Canonical | Production public key `bus-core-prod-ed25519-2026-04-25` is pinned in Core; private key must never be committed. |
| Update-check route contract | `core/api/routes/update.py` | UI Settings/update notice consumes this response | Canonical public exception | Six normalized release fields plus `check_source`, `check_performed`, and nullable `skip_reason`; exact GET has no auth/permission dependency. |
| Update manifest URL | `%LOCALAPPDATA%\BUSCore\config.json` `updates.manifest_url` | `SOT.md` | Canonical | Code and docs use the Lighthouse endpoint. |
| Manifest `download_url` | `core/services/update.py` extracts and returns it | Compatibility field for check response | Canonical | `/app/update/check` is non-staging discovery with evidence side effects; guarded artifact work uses manual `/app/update/stage`. |
| Staging manifest authenticity | `core/api/routes/update.py` + `core/services/update.py` + `core/runtime/manifest_trust.py` | Manual update staging | Canonical | `/app/update/stage` requires a signed manifest from an active pinned public key before artifact download/extract/EXE trust verification. |
| Manifest checksum / hash | `core/services/update_artifact.py` plus `core/runtime/update_cache.py` | Internal update cache helper | Canonical for staging | Internal download helper requires manifest-declared `sha256`, enforces `size_bytes` when present, verifies the cached ZIP bytes, and records `hash_verified` only after the staging path has selected a trusted signed manifest. |
| Safe extraction stage | `core/services/update_extract.py` plus `core/runtime/update_cache.py` | Guarded manual staging | Canonical staging step | Safely unpacks `hash_verified` ZIPs into `updates\versions\<version>\`, requires exactly one EXE candidate, and records `extracted` only. |
| EXE Authenticode / publisher verification | `core/services/update_exe_trust.py` plus `core/runtime/update_cache.py` | Guarded manual staging | Canonical staging step | Verifies Windows Authenticode validity, True Good Craft signer-subject identity, and the pinned signer thumbprint `55474AA9A2D562022A6590D487045E069457F985`, then records `exe_verified` only. |
| Local update cache/state lifecycle | `core/runtime/update_cache.py` / update state model | Manual staging and next-start handoff | Canonical | `%LOCALAPPDATA%\BUSCore\updates\` holds `manifests\`, `downloads\`, `versions\`, and `state.json`; live conservative stages include `hash_verified`, `extracted`, `exe_verified`, the version+sha keyed current write authority `verified_ready_versions`, and legacy compatibility/latest `verified_ready`, which remains a valid read/handoff fallback. |
| DB/app ownership lock | Launcher preflight plus app-level lock | Current verified handoff prerequisite | Canonical | Same DB/app root cannot have two live BUS Core owners; handoff evaluation occurs after lock acquisition. |
| Manifest channel selection | `core/config/update_policy.py` + `core/services/update.py` | Configured channel decides selected release entry | Canonical | Non-stable channels require explicit channel-specific entries and must not fall back to public latest. |

## Build and package outputs

The Windows build probes pywin32 tray bindings and PyInstaller. BUS-Core.spec embeds core/ui/Logo.ico as the executable icon and includes it in the UI assets for the tray. It excludes the retired PIL and pystray modules even in reused environments. Verify their absence in the frozen archive, tray menu actions, dashboard double-click, icon restoration and bounded shutdown during Windows release validation. It also excludes `pytest`, `_pytest` and `pygments`, which the release environment installs for the test run. The size change, the packed module list and a packaged start are unconfirmed until an approved build.

| Output | Status | Produced by | Destination |
| --- | --- | --- | --- |
| Windows one-file EXE | Canonical | `scripts/build_core.ps1` + `BUS-Core.spec` | `dist/BUS-Core.exe`, copied to `dist/BUS-Core-<VERSION>.exe` |
| Local structural ZIP bundle | Secondary, not a signed public candidate | `scripts/build_core.ps1 -Bundle` | `dist/BUS-Core-<VERSION>-unsigned.zip`; can be structurally checked but is not the governed signed release path |
| Canonical signed public release candidate (ZIP) | Canonical | `scripts/build_core.ps1 -Release`, then separately approved external publication | `dist/BUS-Core-<VERSION>.zip`; release mode signs/verifies before bundling, while publication remains outside the build script |
| Build record | Local evidence, outside the ZIP | `scripts/build_core.ps1`, only on success | `dist/BUS-Core-<VERSION>.build.json` |
| Windows version metadata mirror | Tracked, checked against `VERSION`; not rewritten by builds | Maintained with `scripts/sync_version.py` | `scripts/_win_version_info.txt`, read by a direct spec build |
| Windows version metadata for a build | Build output, not a version authority | `scripts/build_core.ps1` (defaults to `VERSION`; an unsigned `-Version` override can differ) | `build/version-info/_win_version_info.txt` |
| Preserved prior outputs | Kept until the owner removes them | `scripts/build_core.ps1` | `dist-previous/<UTC time>/` |
| Bundled UI/license assets | Canonical | `BUS-Core.spec` | Embedded in PyInstaller artifact |
| Third-party notices | Build output | `scripts/collect_windows_notices.py` | `build/notices/`, then `license/third-party/` in the ZIP only |
| Docker image | Canonical | `Dockerfile`, `.github/workflows/publish-image.yml` | GHCR tags `latest` and `:<sha>`, by [manual owner publication](#docker-image-publication) only |
| Container runtime | Canonical | `docker-compose.yml` | Publishes `127.0.0.1:8765:8765` by default, persists `/data/app.db` |

## Observed Release Flow

1. `core/version.py` is the canonical public version source; runtime and build surfaces read strict SemVer `VERSION`.
2. `v1.2.0` is superseded by `v1.2.1` because the published Windows artifact was unsigned; do not mutate or reuse the `v1.2.0` release/tag/artifact for the corrected release.
3. The `v1.2.1` Windows EXE must be Authenticode-signed before packaging/uploading, and the update path must continue rejecting unsigned artifacts such as the `v1.2.0` artifact that failed with status `NotSigned`.
4. `scripts/build_core.ps1` reads `VERSION` from `core/version.py` unless an explicit override is passed, validates `X.Y.Z`, runs the hash-locked install command on every build (including after the release gate has run its own install), clears `build/` and preserves or discards `dist/` only after environment validation (see [build outputs and recovery](#build-outputs-and-recovery)), writes its own Windows version metadata under `build/version-info/`, builds the one-file EXE, copies `dist/BUS-Core.exe` to `dist/BUS-Core-<VERSION>.exe`, requires identical hashes, inspects the versioned copy and checks its version resource. `-Release` and `-Sign` refuse a `-Version` override. An approved build must decide whether prior outputs are preserved or discarded before execution.
5. Without `-Sign`, `-Bundle`, or `-Release`, the script remains the normal build path and stops after the versioned EXE copy.
6. `scripts/build_core.ps1 -Release` now performs the local release build boundary: it builds the versioned EXE, accesses the Windows certificate provider, contacts the configured timestamp service while signing, signs only `dist/BUS-Core-<VERSION>.exe`, verifies Authenticode validity and the signer thumbprint `55474AA9A2D562022A6590D487045E069457F985`, optionally verifies through `signtool`, and bundles `dist/BUS-Core-<VERSION>.zip`.
7. The release ZIP is created from a clean staging folder and contains only the signed versioned EXE, `README.md`, and `license/` at the ZIP root. Packaging copies the canonical root `SOT.md` to `license/SOT.md`, avoiding a divergent source-tree copy. `scripts/verify_release_artifact.py` then requires exactly one EXE, `README.md` and `license/SOT.md` with those exact names, rejects other root entries including empty folders, inspects the extracted EXE and compares its hash with the release EXE. It also requires the collected [third-party notices](#third-party-notices) unchanged.
8. The script does not store or automate signing passwords/PINs; any required credential entry remains in the Windows certificate-provider / `signtool` prompt flow.
9. GitHub release creation, Lighthouse/R2 mirroring, manifest signing, and manifest publication remain outside `scripts/build_core.ps1`.
10. `scripts/release-check.ps1` is the governed clean Windows gate: it creates a Python 3.11 environment, may contact configured package indexes while installing hash-locked runtime/test graphs, runs compile/tests/governance/isolated local launch smoke, and performs an unsigned build by default or the certificate/timestamp-using signed bundle path only with its separately approved release option.
    - This is release evidence, not the default edit loop. The isolated source smoke verifies its per-run health response and uses a run-specific URL prefix for business flows. PyInstaller analysis confines application state to build/version-info/analysis-profile and restores caller settings. Frozen smoke directs BUSCORE_HOME to its isolated profile. Both smoke paths clear inherited UI and journal overrides during execution; the build path separately proves frozen-executable startup and artifact structure.
11. `.github/workflows/release-mirror.yml` separates tooling checkout from release identity: release-triggered runs check out the published tag, while manual `workflow_dispatch` uses the repository default branch as current tooling and independently mirrors canonical input `release_tag` or deprecated compatibility input `tag` when `release_tag` is absent.
12. For published releases, the workflow fetches full history and fails unless the release tag resolves to the checked-out commit and the current default-branch commit. This prevents publishing a release tag from an older commit after the version bump or release-hygiene commits were left behind.
13. For published releases, the workflow still reads `VERSION` from `core/version.py` and fails unless the release tag exactly equals `v{VERSION}`. For manual backfills, it resolves canonical `release_tag` first and deprecated `tag` only as fallback, validates the resolved value as strict `vX.Y.Z`, derives manifest `latest.version` and expected asset name from it, and uses the same tag for release download and release-notes URL generation.
14. The same workflow downloads the exact `BUS-Core-<VERSION>.zip` release asset, computes `sha256`, uploads the asset to R2 `releases/<asset-name>`, and generates manifest `latest.version` plus an authoritative absolute `latest.download.url` using `https://lighthouse.buscore.ca/releases/BUS-Core-<VERSION>.zip`.
15. Before signing, the workflow now prints the working directory, lists `scripts/`, and fails clearly if `scripts/sign_manifest.py` is missing from the checked-out tooling ref. It then signs generated `stable.json` into `stable.signed.json` with `scripts/sign_manifest.py`, key ID `bus-core-prod-ed25519-2026-04-25`, and GitHub secret `BUSCORE_MANIFEST_SIGNING_PRIVATE_KEY`. If that secret is missing, the workflow fails clearly and does not silently publish an unsigned manifest.
16. The workflow verifies that the signed manifest preserves `latest.version` and `latest.download.url`, contains `signature.alg = Ed25519` and the expected key ID, and verifies the embedded signature using Core's pinned public key policy before upload.
17. The signed manifest is uploaded in place to R2 as `manifest/core/stable.json`. Lighthouse serves/proxies that manifest, but Lighthouse does not own signing authority; the GitHub Actions release workflow does.
18. `.github/workflows/publish-image.yml` remains a separate container-publish workflow and does not govern Windows release/update version authority.

Release-mirror publication is not atomic: the versioned R2 release asset is uploaded before manifest signing/verification and stable-manifest overwrite. A later failure can leave a partial external mutation requiring separately approved reconciliation. Manual release-mirror dispatch is a publishing mutation, not a diagnostic or harmless backfill: it uses current default-branch tooling, uploads release content to R2, and can repoint the stable manifest to an older requested tag. It requires explicit owner approval. A push to `main` does not publish a Docker image (see [Docker image publication](#docker-image-publication)); qualifying wiki-path changes pushed to `main` trigger public wiki publication through `.github/workflows/publish-wiki.yml`.

## Source preflight

`scripts/release_preflight.py` runs before `scripts/release-check.ps1` creates an environment and again before `scripts/build_core.ps1` installs, writes or clears anything. It reads local Git data only and never fetches.

| Condition | Unsigned | Signed (`-Sign`, with or without `-Bundle`, or `-Release`) |
| --- | --- | --- |
| Staged, modified or untracked paths; ignored files under `core`, `tgc` or `license` other than Python caches; `assume-unchanged` or `skip-worktree` entries | Warns, records `dirty` | Refuses |
| No Git evidence | Warns, records `unknown` | Refuses |
| Shallow or grafted history | Warns | Refuses |
| No usable trace base, or the change trace against it fails | Warns | Refuses |
| Version governance, `sync_version.py check` or `refresh_locks.py check` fails | Gate only: fails | Refuses |
| `v<VERSION>` tag at another commit; no single `[VERSION]` changelog section; entries under `[Unreleased]` | Not checked | Refuses |
| A [third-party notice](#third-party-notices) input is missing, altered or for another version | Warns | Refuses |

The trace base is the highest numeric stable `vX.Y.Z` tag below `VERSION`, and it must be a strict ancestor of `HEAD`. If there is no such tag, or it is not an ancestor, pass `-TraceBase <revision>` to either script. A first release needs it. An explicit base that cannot be used is refused in every mode.

Exit code 1 means blocked and 2 means the preflight could not tell. Both stop the build. The lock check needs `packaging`, which the prepared `.venv` has.

## Plan mode

```powershell
scripts\release-check.ps1 -Plan -Release
```

`-Plan`, with optional `-Release` and `-TraceBase <revision>`, reports before anything is set up:

- the source commit, tree state and trace base;
- version governance, version mirrors, locks, change trace and, for `-Release`, the candidate tag and changelog;
- the interpreter version and the names, not values, of build-related environment variables that are set;
- what would happen to `build/` and `dist/`, also with `-DiscardPriorOutputs`;
- the stages, the approval each needs, and the evidence that only execution can give.

It writes nothing. It exits 0 when ready, 1 when blocked and 2 when it cannot tell. Ready is not a passed build, and it grants no approval. The interpreter is the repository `.venv` or `-BuildPythonPath`.

## Build record

A successful `scripts/build_core.ps1` run writes `dist/BUS-Core-<version>.build.json` beside the artifacts. It names the source commit and tree, whether the source was `clean`, `dirty` (with the paths) or `unknown`, the trace base, the public and effective versions, the lock digest, the Python and PyInstaller versions, and the size, SHA-256 and signature status of each artifact. The [SOT](SOT.md#release-and-update-boundary) lists the fields.

The source is read again before the record is written. A change during the build fails it, and so does a signature status or ZIP content that contradicts the build. No record means the artifacts in `dist/` are not evidence of a successful build.

The record is not part of the ZIP and is not uploaded by the mirror. It moves to `dist-previous/` with the other outputs. It does not show that the release gate passed or that the build can be reproduced byte for byte.

## Gate receipt and handoff

A passed `release-check.ps1 -Release` writes `dist/BUS-Core-<VERSION>.gate.json` after its last check. It holds the gate run's ID and start time, the pass time, the version, the source commit and the SHA-256 of the build record. A direct `build_core.ps1` run, a plan and an unsigned gate never write it. Every release attempt first renames an earlier receipt to `*.retired-<time>`, so a failed attempt leaves none in place.

`scripts/release_distribution.py handoff --version X.Y.Z` refuses unless the receipt matches the build record, the record describes a signed release of that version, the files in `dist/` and the executable inside the ZIP still match the record, and `HEAD` is the built commit. It then writes a new `publication/<VERSION>/request-<time>-<digest>-<n>.json` through a temporary file. Earlier requests are kept, and a request naming a different ZIP for the same version is reported. `publication/` is ignored by Git and left out of the Docker context. Exit codes are 0 written, 1 refused and 2 unable to determine.

A receipt and a request guard against mistakes. Anyone who can write the files can forge them. A request is not an approval or proof of authenticity, and nothing is published or contacted.

## Distribution check

`scripts/release_distribution.py verify` compares saved evidence about one release. It makes no requests, runs no Git and writes nothing.

```powershell
python scripts\release_distribution.py verify --version X.Y.Z --record <build.json> --tag-ref tag.txt --release release.json --manifest manifest.json --download BUS-Core-X.Y.Z.zip
```

Saving the inputs is separate work. Each command below reads a hosted service and needs its own approval. Save the files outside the repository, so the source stays clean.

| Input | How to save it |
| --- | --- |
| `--record` | The `.build.json` of the release build. It is local. |
| `--tag-ref` | `git ls-remote --tags origin "refs/tags/vX.Y.Z" "refs/tags/vX.Y.Z^{}"` |
| `--release` | `gh api repos/True-Good-Craft/TGC-BUS-Core/releases/tags/vX.Y.Z` |
| `--manifest` | `curl.exe -o manifest.json https://lighthouse.buscore.ca/update/check`, with no query parameters |
| `--download` | `curl.exe -o BUS-Core-X.Y.Z.zip https://lighthouse.buscore.ca/releases/BUS-Core-X.Y.Z.zip` |
| `--asset` (optional) | The ZIP from the GitHub release. Needed when the release JSON has no `digest`. |

Follow Lighthouse's own access procedure before reading it ([operations](OPERATIONS.md)). The saved formats have not been confirmed against a real hosted read.

| Exit | Result | Meaning |
| --- | --- | --- |
| 0 | Consistent | Record, tag, release, manifest and download agree. |
| 1 | Conflict | Evidence disagrees, or a name appears twice. |
| 2 | Incomplete | Evidence is missing or unreadable. |
| 3 | Stale | The manifest still names an older version. |
| 4 | Superseded | The manifest names a newer version. |

When several apply, the first of conflict, incomplete, stale and superseded is returned. `--without-record` checks a release made before build records existed (1.4.4 and earlier) and can never return 0. No result verifies a signature or shows what is hosted now.

## Build outputs and recovery

- `build/` is scratch. Every build that passes environment validation deletes it, including the previous launch smoke logs. Copy anything you need from it before building.
- A non-empty `dist/` is moved to a new `dist-previous/<UTC time>/` folder. Nothing prunes these folders. `release-check.ps1` preserves them the same way.
- `-DiscardPriorOutputs` deletes the current `dist/` and needs explicit owner authorization for those artifacts. It never authorizes deleting anything under `dist-previous/`, which needs its own authorization.
- To recover, copy the files you need out of the timestamped folder. To restore the whole folder, first move the current `dist/` elsewhere, then copy the backup to `dist/`.
- If the build reports a link or junction, a failed move or a failed cleanup, it has stopped. Close whatever holds the file or remove the link yourself, check both folders, then run it again.

## Release phases and commands

| Phase | Command | External effect |
| --- | --- | --- |
| Plan | `scripts\release-check.ps1 -Plan [-Release]` | None |
| Prepare | `scripts\release-check.ps1` | Package index |
| Sign | `scripts\release-check.ps1 -Release`, one complete run | Package index, certificate, timestamp |
| Hand off | `python scripts\release_distribution.py handoff --version X.Y.Z` | None; writes a local request |
| Publish | By hand, after an explicit owner decision | GitHub release, then the mirror |
| Verify | `python scripts\release_distribution.py verify` on saved files | None; saving the files needs approved hosted reads |

Signing is not a separate step: it happens inside one complete release run. `scripts/build_core.ps1` refuses unknown switches, and signed builds also refuse `-Version`, `-Name`, `-Company`, `-Product` and `-Desc`. `-Release` is the supported spelling for a release; `-Sign` without `-Bundle` stays for compatibility.

## Operator release sequence

This is the order of owner decisions and operator actions for a Windows release. It grants no approval. Each build, signing, publication, hosted check, Docker or wiki action still needs its own explicit owner authorization.

| # | Operator action or decision | Evidence to expect and keep |
| --- | --- | --- |
| 1 | The owner decides the public `VERSION`. Update the mirrors and the changelog, commit, and merge to the default branch. A published version is not reused. | Governance and `sync_version.py check` pass. |
| 2 | Confirm that `HEAD` is the default branch head and that local tags are current. Refreshing tags needs network access. The [source preflight](#source-preflight) checks the tree, the trace base and `v<VERSION>` against local data only. | The commit ID, written down. |
| 2a | Run `scripts\release-check.ps1 -Plan -Release`, which changes nothing. Resolve every blocker. See [plan mode](#plan-mode). | `[READY]`, exit code 0. |
| 3 | The owner decides whether to preserve or discard the current `dist/`. Preserve is the default. | The decision, recorded before running. |
| 4 | The owner approves package index access for the gate. | The approval. |
| 5 | The owner approves release mode, which includes certificate and timestamp access. Run `scripts\release-check.ps1 -Release`. | `[INFO] Source commit`, `[INFO] Trace base`, `[INFO] Canonical VERSION`, and `[INFO] Preserved prior dist/ at` if outputs existed. Any `[BLOCKED]` or `[UNKNOWN]` line stops the run before anything is installed. |
| 6 | Watch the checks that run before signing. | `[PASS] Launch smoke (unsigned-versioned)` and, from the [notice collection](#third-party-notices), `[NOTICES] ... (required inputs present; ...)`. Read the unconfirmed items in `build/notices/NOTICES.md`. Nothing is signed yet. |
| 7 | **Signing.** After `[INFO] Signing versioned EXE`, respond to any prompt from the certificate provider. If it fails or you are unsure, stop. | Nothing is retried automatically. |
| 8 | Watch the checks on the signed file. | `[PASS] Launch smoke (signed-versioned)`, ZIP verification with SHA-256, `[PASS] Signature verified`, `[PASS] Bundle complete`, `[PASS] Release check passed`. |
| 9 | Keep the ZIP, its [build record](#build-record) and the [gate receipt](#gate-receipt-and-handoff). `dist/BUS-Core.exe` stays unsigned and is not distributed. | `[INFO] Build record written` and `[INFO] Release gate receipt written`. The record's commit matches step 2, `signed` is true, and it lists the ZIP SHA-256. |
| 9a | Run `python scripts\release_distribution.py handoff --version X.Y.Z`, which publishes nothing. | `[INFO] Publication request written`, naming the commit, tag and ZIP SHA-256. |
| 10 | **Publication decision.** The owner approves the tag, the GitHub release and the attached ZIP together. Attach the ZIP before publishing. | Publishing the release starts the mirror at once. |
| 11 | Watch the mirror run. Do not push to the default branch between creating the tag and publishing, because the tag must equal the branch head. | Every step of the run passes. |
| 12 | With approval, check the hosted manifest and download. | The hosted version and SHA-256 match step 9. |
| 13 | Decide separately about Docker and the wiki. | Their own runs. |

The workflow starts on `release: published`. Do not assume that marking a release as a pre-release stops it.

### Unsigned bundles and signed release outputs

`scripts/build_core.ps1 -Bundle` without signing writes `dist/BUS-Core-<VERSION>-unsigned.zip`. Only a signed build writes `dist/BUS-Core-<VERSION>.zip`. The name alone is not evidence of signing. Attach only the ZIP from a completed release run, identified by its recorded SHA-256. An unsigned bundle is never a release asset.

### Third-party notices

With `-Bundle` or `-Release`, `scripts/collect_windows_notices.py` runs after the unsigned launch smoke and before signing. It reads `PKG-00.toc` and `PYZ-00.toc` from the build, maps each packed file to an installed distribution, the Python runtime or a component in `scripts/windows_notice_sources.json`, and writes `build/notices/`. The bundle copies that folder to `license/third-party/`, and ZIP verification compares the two.

A signed build stops with `[FAIL] Third-party notices are incomplete` when a required text is missing, altered or for another version, or a packed file cannot be attributed. Each problem is listed on a `[NOTICES]` line. An unsigned build continues and marks the folder incomplete.

To supply a text, put the upstream file unchanged under `scripts/notice_sources/` and add its `path`, `label`, `sha256`, `for_version` and `origin` to that component's `supplied` list. `for_version` is the Python version for runtime libraries and the package version for `cryptography` and `pydantic-core`; `upstream_version` on a runtime library is that library's own version. Do not write or summarise licence text. `.gitattributes` keeps these files byte for byte.

The [source preflight](#source-preflight) and plan mode check the same inputs first, without a build: the hash of each file, its version against the interpreter and the build lock, the interpreter's `LICENSE.txt` sections, and UPX if it is on PATH. `python -B scripts/collect_windows_notices.py --check-sources` runs that check alone. It cannot know what a build will pack, so the check of the finished build decides.

**Unconfirmed evidence** is listed under `unconfirmed` in the sources file, printed as warnings by the preflight and written into `NOTICES.md` and `MANIFEST.json`. It does not stop a build. It covers the XZ version taken from CPython's build input, the libmpdec notice taken from a source header, what the Rust standard library links in, crates without a version tag, the ICU4X tag mapping and three crates with an absent licence text. Accept or close these before a release.

**Not confirmed by any build yet:** no build of this tree has run the collector. Run against the tables of an earlier build, it found every required input; that build packed different project code.

### After a failure

There is no resume. If local preparation or the build fails, start again from the beginning, with a new decision about prior outputs.

If an external step may have succeeded (signing, a tag, a release, an upload or a manifest), do not retry. First establish what is actually published, record it, and get fresh approval for the next external action. Never retry by publishing again automatically, and never use a manual mirror dispatch as a retry: it can point the stable manifest at another version.

### Open: publication safeguards (F62)

Publication safeguards are unresolved and need a separate review. Nothing in this procedure stops an unsigned or replaced asset from being mirrored, makes the asset upload and the manifest update one step, or guards against overlapping or repeated mirror runs. Until that review is done, steps 9, 11 and 12 are manual controls.

## Docker Deployment Boundary

The Dockerfile copies the repository context into `/app`. Docker applies `.dockerignore` independently of Git. Keep local databases, backups, keys and other operator files outside the checkout. The exclusion list covers known paths and formats only. Use a clean checkout for distributable builds.

BUS Core is local-first software. The default Docker Compose runtime publishes the app to host loopback only with `127.0.0.1:8765:8765`; the container-internal Uvicorn bind remains `0.0.0.0` so Docker networking works. BUS Core is not safe for LAN or public exposure by default because `/session/token` is a local bootstrap surface and the default session model is for local loopback use, not multi-user network hosting.

Any non-loopback deployment requires explicit operator action, a clearly named override such as `docker-compose.lan.yml`, and stronger access controls around the host, network, reverse proxy, and session bootstrap path. Bare default host publishing such as `8765:8765` is not permitted in `docker-compose.yml`.

This flow is trustworthy to the extent that version authority is singular and machine-checked, release manifests are signed, and manual staging now fails closed on unsigned or untrusted manifest metadata. It is not yet a fully automated end-to-end updater, and the docs should not imply otherwise.

Manifest compatibility is a release boundary for this bridge release: deployed clients must still find top-level `latest.version` and `latest.download.url`, while newer clients may additionally read additive metadata, `channels.<channel>` entries, and a top-level embedded `signature`. `channels.stable` should mirror top-level `latest` unless a release owner intentionally documents a divergence. The embedded signature covers deterministic canonical JSON of the manifest after removing top-level `signature`.

### Docker image publication

`.github/workflows/publish-image.yml`, shown in GitHub Actions as **Publish Docker image (latest)**, behaves as follows:

- A pull request builds the image and publishes nothing.
- A push or merge to `main` publishes nothing.
- A manual run on `main` pushes `ghcr.io/true-good-craft/tgc-bus-core:latest` and `ghcr.io/true-good-craft/tgc-bus-core:<full commit SHA>`.

`latest` is the last intentionally published Docker build and can lag `main`. Publish only for a public release or an explicitly approved interim build. Windows publication is independent.

Before first use, set the repository Actions variable `BUS_CORE_DOCKER_PUBLISHER` to the owner's GitHub login. The account that started a run, and the account that reruns it, must both match.

Owner procedure:

1. Confirm that the intended commit is the head of `main`.
2. Manually run **Publish Docker image (latest)** on `main`.
3. Verify that `latest` and the commit SHA tag resolve to the same digest for that run.
4. Record the run and the commit SHA.

Do not rerun the publication run of an older release. A rerun publishes that run's commit again and moves `latest` back to it.

Publication does not change any running installation. Operators pull the image and recreate the container separately, keeping the same persistent `/data` volume.

## Observed Update Check Flow

1. The sidebar startup controller calls `GET /app/update/check?source=startup`; the sidebar `Check now` button calls `GET /app/update/check?source=manual`. Home consumes the startup result and does not issue another request.
2. The backend enforces `updates.enabled` and `updates.check_on_startup` for startup requests and executes at most one startup check per app launch. Manual `Check now` remains available regardless of those two automatic-check gates.
3. Route loads the configured `updates.channel` and `updates.manifest_url` from `%LOCALAPPDATA%\BUSCore\config.json`.
4. `UpdateService.check()` validates the current runtime version as strict SemVer.
5. Service validates the manifest URL and configured channel, fetches JSON with timeout and size caps, normalizes supported manifest shapes, supports signed manifest unwrapping when present, validates optional metadata shape, and compares the selected release version against runtime `VERSION`. Non-staging discovery preserves unsigned-manifest compatibility but is not evidence-neutral.
   - The outbound check request appends three aggregate-safe query params to the manifest URL: `current_version` (runtime `VERSION`, omitted if not strict SemVer), `channel` (validated low-cardinality lane, falling back to `stable`), and installation-level `first_check` (`true` while this local profile's reported flag is false, `false` after successful persistence, and never reset for a version). Any pre-existing query params on `updates.manifest_url` are preserved; the app-provided values win on key collision. Core's generated fields add no install/device/user ID, hostname, username, machine fingerprint, or dedupe/persistent-client token, but operator-configured URL userinfo and preserved query extras are not prohibited/sanitized and are trust-sensitive outbound data. `update_check_first_reported` is a single local boolean in `%LOCALAPPDATA%\BUSCore\config.json`; every performed check while it remains false retries the best-effort write, including after request error, and only a successful write makes later checks send false without rewriting.
   - The current Lighthouse aggregate counts only requests with exactly one of each canonical parameter and no extras that also pass receiver validation/rate policy. Extra configured query parameters can still yield a manifest response but zero route count; a custom manifest host yields no Lighthouse route count. `first_check` is a profile flag, not a unique-install count or receipt proof.
6. Route returns normalized release keys `current_version`, `latest_version`, `update_available`, `download_url`, `error_code`, `error_message` plus `check_source`, `check_performed`, and nullable `skip_reason` so callers can distinguish a real check from a policy or same-launch skip.
7. UI shows a manual Update button when `update_available` is true.
8. Clicking Update calls `POST /app/update/stage` (session + `updates.stage` + write-gated), re-fetches the configured manifest without the update-analytics tuple, requires a trusted signed manifest, then performs hash-verified ZIP download, safe extraction, EXE trust verification, and conservative version+sha keyed `verified_ready_versions` promotion. Legacy `verified_ready` is refreshed as the compatibility/latest record and remains an active read/handoff fallback for valid older state.
9. Successful staging reports verified-ready state and instructs restart/reopen; no forced restart endpoint is invoked.
10. On next start, launcher evaluates the effective verified-ready record set after DB lock—keyed records plus any valid non-duplicate legacy `verified_ready` fallback—filters to versions newer than the running `VERSION`, selects the newest eligible SemVer candidate, and applies verified launch policy without overwriting the running EXE.

Update checks are part of the trust model because they are optional and non-blocking. Core remains usable without them, and an unavailable manifest host should not prevent normal local operation.

The update-check parameters are distinct from the broader product-telemetry contract. The client removes a product event and completes a deduplicated milestone only after Lighthouse acknowledges that exact event ID. Release order is mandatory: deploy and verify the compatible Lighthouse receiver before releasing this BUS Core client. The client retains fail-open local operation and prohibits business-content payloads.

## Implemented vs documented vs assumed release/update elements

The [authority matrix](#version-and-update-authority-matrix) identifies version sources, checked mirrors and publication rules. The [update flow](#observed-update-check-flow) covers discovery and staging. `core/services/update_stage.py` coordinates verification. `core/services/update_promote.py` checks the records before promotion. Each cache state identifies the last completed step.

| Cache state | What it establishes |
| --- | --- |
| `hash_verified` | downloaded ZIP matched signed manifest metadata |
| `extracted` | safe ZIP extraction completed, but executable trust is not established until EXE verification succeeds |
| `exe_verified` | extracted EXE passed Authenticode, True Good Craft subject, and pinned-thumbprint checks |
| `verified_ready_versions` | Current write authority keyed by version and SHA, written only when prior cache stages agree and confined files still exist. Legacy `verified_ready` is the compatibility/latest record and remains an active read/handoff fallback for valid older state. |

Release notes are metadata only. Local binary signing runs with `-Sign` or `-Release`. Signing and bundling do not publish a release.

## External infrastructure references

| Reference | Status | Where it appears | Notes |
| --- | --- | --- | --- |
| `https://lighthouse.buscore.ca/update/check` | Canonical | `core/config/manager.py` default updates config, `SOT.md` | Current default update endpoint. |
| `https://lighthouse.buscore.ca/telemetry/v1/events` | Canonical immutable client endpoint | `core/telemetry/client.py`, `SOT.md`, `OPERATIONS.md` | Independent consent-gated product-event stream; not redirected by manifest config. |
| `https://buscore.ca` | Secondary | `README.md` | Public site reference only. |
| GHCR `ghcr.io/true-good-craft/tgc-bus-core` | Canonical | README + publish workflow | Container distribution path. |

## Fragile coupling points

| Coupling point | Status | Why it matters |
| --- | --- | --- |
| `core/version.py` vs docs/governance text | Secondary | Runtime/build/workflow truth is canonical in code; human docs must stay in sync. |
| `scripts/release-check.ps1` vs actual smoke/build chain | Canonical | Helper now validates the real current scripts and artifact names. |
| Governance guard workflow bypass | Narrowed drift | General automation remains sparse, but version and change-trace governance now fail through an active dedicated workflow. |
| Update check and stage split | Canonical | Public `/app/update/check` is non-staging but evidence-mutating; `/app/update/stage` is protected and write-gated trusted staging. |
| Release history in manifest | Narrowed drift | Current release publication is canonical, but history still reflects GitHub release metadata filtered by canonical `BUS-Core-*.zip` assets. |
| Manifest signing key custody | Canonical but operational | Private key lives outside repo in GitHub secret `BUSCORE_MANIFEST_SIGNING_PRIVATE_KEY`; public key is pinned in Core. |

Known remaining release/update work is explicit: deciding whether non-staging discovery should also require signed manifests, adding optional restart orchestration beyond restart/reopen guidance, and Docker release hardening if the container lane needs governed releases. The schema-1.0 receiver/migration baseline was deployed and production-verified at Lighthouse 1.27.0 with migration 0015; Lighthouse's own SOT governs its current deployed version. There is still no auto-install, startup auto-update, or silent background update behavior.

## Freeze Notes

- Refresh on: version bumps, build script/spec changes, update-service changes, manifest URL changes, workflow changes, or signing/validation changes.
- Fastest invalidators: changing the canonical version source, changing release asset naming, weakening staging signed-manifest enforcement, disabling security-audit workflow evidence, adding new artifact trust stages, or rewriting release publication flow.
See [HTTP contracts](API_CONTRACT.md) and [route ownership](02_API_AND_UI_CONTRACT_MAP.md) for the update endpoints.

## Internal Version Boundary

Only `VERSION` participates in update comparisons and new release tags. Keep `INTERNAL_VERSION` out of SemVer consumers. See the [release flow](#observed-release-flow) for tag and branch checks and the manual historical-backfill exception.

## Manifest Key Rotation

- Add the new production public key to `core/runtime/manifest_keys.py` as active.
- Publish manifests signed with the new key ID after clients have the new public key.
- Mark the old key deprecated while older clients migrate.
- Revoke or remove the old key only after supported clients trust the replacement.
