# Contributing

## Governance first

Follow the [repository lifecycle authority](SOT.md#repository-lifecycle-authority) for branches, worktrees, pull requests, tags and publication.

1. Read [AGENTS.md](AGENTS.md) in full and check the latest [Unreleased entry](CHANGELOG.md#unreleased).
2. Use the [reading policy](AGENTS.md#2-required-read-order) to select [SOT](SOT.md) sections, maps and contracts. Combine rows when the change crosses domains.
3. Read [Operations](OPERATIONS.md) in full before analytics, update checks, Lighthouse or incident diagnosis. Follow the build prerequisites in AGENTS before any approved Windows build.
4. Verify the exact branch, commit, and worktree state; preserve unrelated owner changes.
5. Classify the work as a conformance fix, an approved behavior change, or a future proposal.

Do not silently resolve SOT/code conflicts. Report the evidence and stop until intent is approved.

## Change bundle

Every meaningful repository change must update `CHANGELOG.md` and bump `INTERNAL_VERSION` in `core/version.py`. Update `SOT.md` and affected contracts/maps whenever behavior, authority, storage, security, API, or operational meaning changes. Public `VERSION` is owner-controlled.

Behavior changes require implementation, focused tests, SOT, changelog, internal version, and affected operator/contract docs in one reviewable bundle. Documentation must not describe proposed behavior as shipped.

## Validation

Use the risk-based policy in [`docs/TESTING_POLICY.md`](docs/TESTING_POLICY.md) to select proportional tests after validation scope is approved. Ordinary local work should run the smallest checks that directly exercise the changed behavior; critical boundaries and release candidates escalate to the full chain. This local selection policy does not reduce the complete cross-platform gate run by active GitHub CI.

Behavior changes require focused regression coverage. `scripts\governance-check.ps1` is the convenience wrapper for the two static validators below and falls back to an available `python` when the repository `.venv` launcher exists but cannot run.

The static governance checks are:

```powershell
python scripts\validate_version_governance.py
python scripts\validate_change_trace.py
```

The governed Windows release-readiness gate is `scripts\release-check.ps1`. It creates a clean dependency environment, may contact configured package indexes, and runs compilation, tests, governance, isolated local launch smoke, and build work. Its build implementation deletes the scratch `build/` folder and moves a non-empty `dist/` to `dist-previous/`. Pass `-DiscardPriorOutputs` only with explicit authorization to delete the current `dist/`; record the preserve/discard decision first. See [build outputs and recovery](05_RELEASE_UPDATE_AND_DEPLOYMENT_FLOW.md#build-outputs-and-recovery). `scripts\release-check.ps1 -Plan` (with `-Release` and `-TraceBase` as needed) reports blockers, effects and needed approvals without changing anything ([plan mode](05_RELEASE_UPDATE_AND_DEPLOYMENT_FLOW.md#plan-mode)). A passed release run writes a gate receipt, which `scripts\release_distribution.py handoff` needs before it writes a local publication request ([gate receipt and handoff](05_RELEASE_UPDATE_AND_DEPLOYMENT_FLOW.md#gate-receipt-and-handoff)). Before the gate creates anything it runs the [source preflight](05_RELEASE_UPDATE_AND_DEPLOYMENT_FLOW.md#source-preflight); release mode refuses a source that is not clean and traceable, and the unsigned mode warns. The gate is mutating, can be lengthy, and is not a read-only diagnostic. Run it only when that validation/build scope is approved. Its release/signing mode requires separate explicit owner approval and accesses the Windows certificate provider plus configured timestamp service.

Do not run `scripts\smoke.ps1` against a running application. It writes test records to whichever server answers. Reserve `scripts\smoke_isolated.ps1` for approved runs after verifying that the target is disposable. There is no canonical `buscore-smoke.ps1`.

`scripts\smoke_isolated.ps1` and `scripts\launch.ps1` use an already prepared `.venv` (or, for smoke, `-PythonPath`) and never install dependencies. Prepare it once and repeat the hash-locked install after lock changes, as described in [README, Run Natively (Windows)](README.md#run-natively-windows). The helpers only check that `fastapi` and `uvicorn` import. For development, `scripts\launch.ps1` uses the first available database path in this order: `-DbPath`, `BUS_DB`, then `data\app.db`. Relative paths resolve from the repository root. Use only development databases for overrides.

Record commands, results, skipped gates, and environmental blockers. Do not claim a gate passed when it was not run.

## External actions

New documentation files added under `docs/` should use lowercase `kebab-case.md` filenames (leave existing referenced filenames in place to preserve historical and test links).

No contribution request implicitly authorizes a commit, push, PR, tag, build/sign, release-mirror dispatch, wiki publication, container publication, deployment, migration, or secret operation. These require explicit owner approval. A push to `main` publishes no Docker image (images are published only by [manual owner publication](05_RELEASE_UPDATE_AND_DEPLOYMENT_FLOW.md#docker-image-publication)), qualifying wiki-path changes pushed to `main` publish the public wiki, and release-mirror dispatch uploads R2 content before later manifest signing/verification and stable-manifest overwrite. Release publication is not atomic; cleanup or reconciliation after partial failure requires separate approval.

Completion reports must use the fields required by `AGENTS.md`.
