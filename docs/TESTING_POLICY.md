# BUS Core Risk-Based Testing Policy

## Purpose

BUS Core uses proportional verification. After validation scope is approved under `AGENTS.md`, run the smallest check set that can catch a plausible regression from the current change, then escalate when scope or risk increases. This policy selects scope; it does not itself authorize tests, runtime launch, network access, builds, signing, or publication. Do not run the full suite or build an executable merely by habit.

This policy governs local development and agent verification. Release gates remain mandatory at the release boundary.

## Risk levels

Use the highest applicable level. Start with the intended change and the behavior it can affect. Count distinct runtime files added, changed, deleted or renamed across the whole task. Count a rename once. Include client assets that ship with the app. A routine internal revision bump and changelog entry do not turn a documentation edit into a runtime change.

| Level | Choose this level when | Minimum verification within approved scope |
| --- | --- | --- |
| T0 — documentation | Only prose, comments, screenshots or non-runtime assets change. | Review the diff and verify affected claims, links and examples. Run applicable document-truth tests. |
| T1 — localized | One component, at most three runtime files, no critical boundary and a focused regression target. Includes an isolated test-only change. | Run directly affected test files and the new or changed regression case. Check visible changes in the affected screen when authorized. |
| T2 — cross-component | Four to ten runtime files, multiple components, a shared contract, or a known impact that one focused test cannot cover. | Run affected component and API suites, their shared contract tests and governance checks. Include integration coverage for data crossing storage, filesystem or service boundaries. |
| T3 — critical or release | More than ten runtime files, any critical boundary below, a public version change or a release candidate. | Run full pytest from the repository root and governance checks. Add the applicable checks below. |

Critical boundaries from SOT §3 override file counts. These include migrations, authentication and permissions, inventory or finance authority, backup and restore, update trust, filesystem and security boundaries, dependencies, and CI, governance, security, build or release workflows. A single permission change is T3. Editing prose about an existing permission without changing its meaning can be T0.

- Run `scripts/governance-check.ps1` whenever governed authority or version files change, including routine internal revision bumps.
- For T3 security or dependency changes, include Bandit and the applicable dependency audits. Use isolated source smoke for critical business flows and release candidates.
- For build or release changes, follow the applicable build, packaging, signing and frozen-launch checks. The Release threshold below governs release candidates. Each action still requires its own approved scope.

## Selection rules

1. Identify the affected behavior, its owner and consumers, and a plausible failure. Check the task diff against its starting state. Keep unrelated work separate. Reassess when scope grows.
2. Choose the highest matching level. If impact is bounded but the focused target is insufficient, expand to T2. If ownership is still uncertain, use the full suite. Escalate to T3 if a critical boundary cannot be ruled out.
3. Select by path and behavior. Include tests outside `tests/` when relevant. Markers are advisory. An empty selection, unexpected skip or collection error leaves a coverage gap. Investigate it and expand the selection as needed.
4. A focused passing run cannot override a failure. Reproduce the failure, fix it or record evidence that it is unrelated. Broader breakage requires broader verification. When a full run already covers a target on the same revision and environment, reuse that result unless a distinct execution mode is required.
5. Record the level and reason, commands run, outcomes, skips and uncovered risks. If a required check needs missing access, report the blocked check and the smallest approval needed. Keep the original risk level.

### Selection examples

| Change | Starting scope |
| --- | --- |
| Packaged privacy wording only | T0. Review the claim against the implementation and run `tests/test_packaged_document_truth.py`. A consent enforcement change is T3. |
| Settings support-link copy only | T1. Run `tests/test_managed_bus_link.py` and inspect the rendered link. |
| Localized UI styling | T1 if confined to one screen. Check layout and interaction at affected sizes. A shared stylesheet affecting multiple screens is T2. |
| System-state display field shared by the API and UI | T2. Start with `tests/api/test_system_state.py`, then cover each affected consumer and its contract. |
| New permission on one endpoint | T3. Add focused allow and deny cases, then run the complete gate for that risk. |
| Broad marker-only revision | T2 when affected modules are known. Compare node IDs, category coverage and skips before and after. Run the affected modules. Changing CI selection is T3. |

## Check ownership and duplication

| Check | What it proves | When to run |
| --- | --- | --- |
| Focused unit/API test | The changed behavior and regression contract. | T1 and above. |
| Affected component/integration suite | Interactions inside the impacted domain. | T2 and above. |
| Pytest smoke (`-m smoke`) | Representative end-to-end business capabilities work across primary components in-process. | Optional fast sanity check during T2/T3 triage; included in full pytest. |
| Full pytest | Repository-wide Python regression confidence. | T3 and release candidates. |
| Governance guard | Version mirrors and change traceability. | Meaningful control changes; always in CI. |
| Security audit | Static Python security findings and dependency advisories. | Security/dependency/source changes in CI; explicitly for T3 security work. |
| Isolated source smoke | End-to-end business flows against a disposable out-of-process runtime. | Relevant T3 changes and release candidates. |
| Frozen-executable launch smoke | The packaged onefile executable actually starts and serves the UI. | Build/release changes and release candidates only. |
| Signing/ZIP verification | Publisher identity and public artifact structure. | Release mode only. |

Pytest smoke (`-m smoke`), isolated source smoke, and frozen-executable launch smoke must not be conflated or substituted for one another:

- **Pytest smoke (`pytest.mark.smoke`)** runs inside the pytest process (`TestClient` or direct service orchestration with per-test fixture overrides such as `PRAGMA synchronous=OFF`). It is appropriate as a quick local sanity check that representative critical business workflows connect cleanly across domains, or alongside focused T2/T3 domain tests, before running heavier checks. It cannot replace either release smoke gate because it does not spawn an external server process, bind loopback TCP sockets, exercise live HTTP session transport or maintenance-mode process lifecycle, or validate PyInstaller packaging.
- **Isolated source smoke (`scripts/smoke_isolated.ps1` → `scripts/smoke.ps1`)** launches an out-of-process Uvicorn server from source against disposable `%LOCALAPPDATA%` / `BUS_DB` directories and exercises live HTTP cookie sessions, core business mutations, and encrypted backup/restore over loopback TCP.
- **Frozen-executable launch smoke (`Assert-LaunchSmoke` in `scripts/build_core.ps1`)** executes the built onefile `BUS-Core-<VERSION>.exe` in isolated demo state and verifies archive extraction, `launcher.py` startup, port binding, and `/ui/shell.html` HTTP `200` delivery.

Source smoke and frozen-executable launch smoke remain out of routine T1/T2 edits.

## Category definitions

Every collected pytest case carries exactly one primary category from `pytest.ini` (`unit`, `api`, `integration`, or `smoke`). Secondary modifiers such as `slow` and `bus_dev` remain separate. Use module-level `pytestmark` for uniform modules and per-test decorators for mixed modules.

- **`unit`:** Isolated logic, narrow contracts, and static source/script assertions (including static checks on smoke or release scripts such as `tests/test_smoke_isolation_contract.py`).
- **`api`:** HTTP request/response shapes, endpoint validation, permission gates, and route-level contracts. An isolated database fixture alone does not make a route contract an integration test.
- **`integration`:** Interactions across components, services, persistence, filesystem, or database boundaries—including tests that seed ORM tables directly to verify internal FIFO/ledger rows, cross-module visibility or idempotency invariants, single-stage backup/config persistence, or filesystem/URI edge cases.
- **`smoke` (`pytest.mark.smoke`):** High-level representative workflows demonstrating that a critical business capability works end-to-end across its primary components without ORM-seeding shortcuts for intermediate workflow steps. Do not classify a test as `smoke` merely because its path or name contains `smoke` (for example, `tests/smoke/test_manufacturing_flow.py` or URI-encoding regressions in `tests/backup/test_smoke_backup_restore.py`).

Marker-only selection (`pytest -m ...`) remains advisory pending deterministic test-selection tooling. Select local verification by changed paths, affected behavior, and T0–T3 risk level rather than relying on marker filters as a compliance gate.

## Current cleanup decisions

- Keep active `.github/workflows/ci.yml` as the canonical locked Linux/Windows full-suite gate with bounded Linux fuzz coverage. The obsolete `.github/workflows/build-test.yml` remains removed.
- Keep `.github/workflows/governance-guard.yml` active on every push/pull request because it is quick and enforces repository traceability.
- Keep `.github/workflows/security-audit.yml` on broad push/pull-request triggers until required-check and branch-protection behavior is explicitly verified; path filtering must not strand a required check in a pending state.
- The Linux job of `ci.yml` runs the static UI contract audit once per workflow run, before dependency installation. Findings or an incomplete audit fail the job.
- Proportional local test selection does not weaken or bypass the active CI gates.
- Check collection from the repository root, including tests outside `tests/`. Review skipped modules separately. Do not use marker-only selection as a compliance gate or infer release smoke coverage from filenames.

## Local test selection

From the repository root, use `python scripts/select_tests.py --worktree` for staged, unstaged and untracked changes against HEAD. In a shared working tree, supply all paths for the assignment explicitly, including both sides of renames. For example, `python scripts/select_tests.py core/runtime/windows_tray.py tests/test_windows_tray.py` prints a JSON plan. It does not execute tests or grant access.

- Treat the reported level as a **floor**. A permission change in an otherwise familiar route still requires `--minimum T3`. Include every affected consumer and apply the risk rules above. Only use `--internal-bump` with an explicit path list after verifying the sole version edit is INTERNAL_VERSION.
- The small source-to-test map covers selected local components. Unknown paths, missing test targets and critical paths default to the full suite. An empty or invalid input fails without a recommendation. Test categories are advisory.
- Commands are argument lists. Review them and any additional screen, security, smoke or release checks before running. No local plan replaces CI.

### Evidence for documentation and CI wiring

Name the affected behavior and exact local checks in the assignment. Run relevant assertions and governance checks locally. For a document link, verify its target. For CI wiring, check the changed step, failure handling and actual workflow consumers. Avoid rerunning an entire validator module when only one case reads the changed input.

The selector floor still applies. For a comparison limited to documentation or test/check wiring in `ci.yml` or `governance-guard.yml` and their wiring tests, both completed green Linux and Windows CI jobs may satisfy the T3 full-pytest obligation before merge. Permit only accompanying changelog and internal revision bookkeeping. Require proof that both jobs executed the full suite on the exact reviewed SHA. Record the SHA, run links, results and skips. A reviewed merge result must match the current head and base. A governance workflow edit also requires its own passing run.

Do not count cancelled, partial, skipped-suite, stale or unrelated runs. Recheck after changes. No exception for changes to triggers, permissions, secrets, dependencies, locks, application code, tooling logic, publication or release controls. Keep all other T3, security and release-gate checks. Without valid CI evidence the full-suite obligation remains open. This rule does not authorize a push.

## Release threshold

A public release candidate requires all of the following to pass in the intended Python/build environment:

1. focused tests added for the release's fixes;
2. `scripts/release-check.ps1 -Release`, which aggregates the clean locked environment, compilation, full pytest, governance, isolated source smoke, signed build, frozen-executable launch, signature, archive, and ZIP assertions; and
3. the separately owner-controlled publication checks.

Keep the evidence summary in the release notes. Ordinary change notes need only record the selected risk level and commands actually run.
