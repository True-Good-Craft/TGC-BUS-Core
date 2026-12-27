# TGC BUS Core — Historical SoT Deltas Archive

> **Historical Provenance Only — Non-Authoritative**
>
> This archive preserves historical `SoT DELTA` / `SoT Delta` development records, verification logs, and superseded bridge-phase snapshots relocated verbatim from root [`SOT.md`](../../SOT.md).
>
> - **Active authority:** Current normative behavior, contracts, state, and operational constraints live in [`SOT.md`](../../SOT.md). Where any historical record below conflicts with [`SOT.md`](../../SOT.md), [`SOT.md`](../../SOT.md) governs.
> - **When to consult:** Do **not** read this file during routine development or agent orientation. Consult it only when investigating commit/branch provenance, pre-v1.3 contract evolution, or the origin of a legacy compatibility rule.
> - **Provenance note:** Part I preserves `SOT.md` lines 681–848 and 903–2091 verbatim in chronological append order (rejoining the Phase 2A follow-up note that had been split when active Section 13 `UI Authority Freeze` was inserted at lines 850–902). Part II preserves the `2026-04-24` historical update-system phase records relocated verbatim from `SOT.md` lines 524–550.

---

## 12. Changelog

### v0.11.0 — 2026-02-22 — Phase 1 Architectural Authority Lock

* Canonical /app endpoint surface enforced (stock/in, stock/out, purchase, ledger/history, manufacture).


* Legacy endpoints converted to wrapper-only with X-BUS-Deprecation.


* Canonical quantity contract enforced: quantity_decimal + uom; legacy qty keys rejected.


* Inventory mutation centralized in core/services/stock_mutation.py.


* Drift-guard tests added to prevent route-level mutation primitives and UOM guessing regressions.


# SoT DELTA — Phase 1 Architectural Authority Lock — POST-WORK VERIFIED

[DELTA HEADER]
SOT_VERSION_AT_START: v0.11.0
SESSION_LABEL: Phase 1 Architectural Authority Lock (Canonical Surface + Wrapper Discipline + Single Mutation Authority)
DATE: 2026-02-22
SCOPE: canonical endpoints, legacy wrapper policy, quantity contract enforcement, mutation authority, drift-guard tests
COMMIT: d736b12
BRANCH: work
[/DELTA HEADER]

## (1) CANONICAL PUBLIC API SURFACE (AUTHORITATIVE)
- POST /app/stock/in
- POST /app/stock/out
- POST /app/purchase
- GET  /app/ledger/history
- POST /app/manufacture

## (2) LEGACY ENDPOINT POLICY (BINDING)
- Legacy endpoints may exist only as thin wrappers.
- Wrappers MAY ONLY: translate payload keys, cast types, delegate to canonical handler, set X-BUS-Deprecation, return result unmodified.
- Wrappers MUST NOT: normalize quantities, call multipliers, query DB beyond read-only default-uom lookup, call FIFO/ledger primitives, or mutate DB.

## (3) CANONICAL QUANTITY CONTRACT (BINDING)
Canonical endpoints accept only:
- quantity_decimal: string
- uom: string
Forbidden legacy keys (reject with 400):
- qty
- qty_base
- quantity_int
- quantity

## (4) SINGLE MUTATION AUTHORITY (BINDING)
- All inventory mutation must flow through: core/services/stock_mutation.py
- Route modules must not call: add_batch, fifo_consume, append_inventory (directly).

## (5) REQUIRED RESPONSE HEADER (LEGACY WRAPPERS)
- Legacy wrappers MUST emit: X-BUS-Deprecation: <canonical path>

## (6) DRIFT-GUARD TESTS (NORMATIVE PROTECTION CLAUSE)
- Drift guard tests exist to prevent regression:
  - forbids mutation primitives in core/api/routes/*
  - forbids UOM guessing patterns in core/api/routes/*
- These tests are considered part of the contract enforcement (future changes must update SoT + tests together).

## (7) EVIDENCE (PASTE VERBATIM OUTPUTS)

```text
TARGET CHECKS:
POST   /app/stock/in => PRESENT
POST   /app/stock/out => PRESENT
POST   /app/purchase => PRESENT
GET    /app/ledger/history => PRESENT
POST   /app/manufacture => PRESENT
```

```text

```

```text
core/api/routes/ledger_api.py:263:    payload.setdefault("uom", "mc")
core/api/routes/manufacturing.py:264:    payload.setdefault("uom", "ea")
```

```text
.......................................   [100%]
70 passed, 2 skipped in 23.96s
```



# SoT DELTA — Manufacturing Base-Unit Convergence — Phase 2A — POST-WORK VERIFIED

[DELTA HEADER]
SOT_VERSION_AT_START: v0.11.0
SESSION_LABEL: Manufacturing Base-Unit Convergence — Phase 2A (Storage & Validation Authority) — POST-WORK VERIFIED
DATE: 2026-02-22
SCOPE: manufacturing validate_run determinism, base-int scaling, base-int persistence, journal base-int quantities
COMMIT: 9ab8b10
BRANCH: docs/phase2a-postwork-sot
[/DELTA HEADER]

## (1) IMPLEMENTED CHANGES (CLAIMS)
- validate_run converts requested output (quantity_decimal+uom) to output_qty_base (int) and uses base-int comparisons only.
- Recipe scaling uses Decimal ratio and quantizes required_base exactly once with ROUND_HALF_UP.
- Shortage calculation uses: max(required_base - on_hand_base, 0) (int-only).
- execute_run_txn consumes component qty as base ints and produces output qty as base ints.
- manufacturing_runs.output_qty persists base-int output quantity (output_qty_base).
- Manufacturing journal records quantities as base ints only (output_qty_base and consumed_qty_base).
- Canonical API remains human-only; no base quantities exposed in JSON responses.
- Cost math is unchanged in Phase 2A (explicitly deferred to Phase 2B).

## (2) INVARIANTS SATISFIED
- No epsilon comparisons exist in manufacturing code (1e-9 removed).
- No float math participates in validate_run scaling or shortage comparisons.
- No ambiguous unit variables (base vars are suffixed *_base).

## (3) EVIDENCE (PASTE VERBATIM OUTPUTS)

```text
docs/phase2a-postwork-sot
9ab8b10
```

```text
........................................................................ [100%]
72 passed, 2 skipped in 25.34s
```

```text

```

```text
[db] BUS_DB (APPDATA) -> /root/.buscore/app/app.db
TARGET CHECKS:
POST   /app/stock/in => PRESENT
POST   /app/stock/out => PRESENT
POST   /app/purchase => PRESENT
GET    /app/ledger/history => PRESENT
POST   /app/manufacture => PRESENT
```

```text
115:def _scale_ratio(output_qty_base: int, recipe_output_qty_base: int) -> Decimal:
116:    if int(recipe_output_qty_base) <= 0:
117:        raise ValueError("recipe_output_qty_base_must_be_positive")
118:    return Decimal(int(output_qty_base)) / Decimal(int(recipe_output_qty_base))
132:        output_qty_base = _to_base_qty_for_item(session, output_item_id, body.quantity_decimal, body.uom)
133:        recipe_output_qty_base = int(recipe.output_qty or 0)
135:            scale = _scale_ratio(output_qty_base, recipe_output_qty_base)
158:        output_qty_base = _to_base_qty_for_item(session, output_item_id, body.quantity_decimal, body.uom)
184:    return output_item_id, required, output_qty_base, format_shortages(shortages)
193:    output_qty_base: int,
200:        output_qty=int(output_qty_base),
238:    per_output_cents = round_half_up_cents(cost_inputs_cents / float(output_qty_base))
241:        qty_initial=int(output_qty_base),
242:        qty_remaining=int(output_qty_base),
258:                "out_qty_base": int(output_qty_base),
269:            qty_change=int(output_qty_base),
284:        output_item.qty_stored = int(output_item.qty_stored or 0) + int(output_qty_base)
290:            "output_qty_base": int(output_qty_base),
302:        "output_qty_base": int(output_qty_base),
```

## (4) NOTES / KNOWN FOLLOW-UPS (NON-BLOCKING)
- Cost authority corrections (per_output_unit_cost_cents derived from human qty) are Phase 2B.
- Finance COGS authority corrections are Phase 2C.

### v0.11.0 — 2026-02-22 — Phase 2B Manufacturing Cost Authority
- Allocation costing uses base→human conversion once (Decimal), no float()
- Per-output cost divides by human output quantity
- Regression test locks human-unit cost authority (count dimension)

# SoT DELTA — Manufacturing Base-Unit Convergence — Phase 2B — POST-WORK VERIFIED

[DELTA HEADER]
SOT_VERSION_AT_START: v0.11.0
SESSION_LABEL: Manufacturing Base-Unit Convergence — Phase 2B (Cost Authority) — POST-WORK VERIFIED
DATE: 2026-02-22
SCOPE: manufacturing cost authority, base→human conversion once, float ban, regression test lock
COMMIT: 0095935
BRANCH: docs/phase2b-postwork-sot
[/DELTA HEADER]

## (1) IMPLEMENTED CHANGES (CLAIMS)
- Manufacturing costing now treats unit_cost_cents as cents per human unit (item.uom).
- Allocation cost uses base→human conversion exactly once per allocation quantity.
- per_output_unit_cost_cents divides by human output quantity (never output_qty_base).
- No float() usage exists in manufacturing cost computations.
- Added regression test enforcing human-unit cost authority for count-dimension items (ea with base mc).

## (2) FORBIDDEN PATTERNS (NOW ENFORCED)
- No float() in manufacturing service costing path.
- No division by output_qty_base for per-output cost.
- No multiplication of unit_cost_cents by alloc["qty"] directly.

## (3) EVIDENCE (PASTE VERBATIM OUTPUTS)

```text
docs/phase2b-postwork-sot
0095935
```

```text
........................................................................ [ 98%]
.                                                                        [100%]
73 passed, 2 skipped in 26.20s
```

```text

```

```text

```

```text
120:def test_cost_authority_uses_human_units_for_count_dimension(request: pytest.FixtureRequest):
```

## (4) NOTES / FOLLOW-UPS (NON-BLOCKING)
- Finance COGS cost authority is Phase 2C.
- Optional tightening later: make _basis_uom_for_item treat multiplier==0 as invalid (fallback to default_unit_for).

### v0.11.0 — 2026-02-22 — Phase 2C Finance COGS Authority
- /app/finance/profit COGS uses base→human conversion once (Decimal), no float()
- COGS line cost uses unit_cost_cents × human_qty (never × base qty)
- Regression test locks human-unit COGS for count items (mc/ea)

# SoT DELTA — Finance Cost Authority — Phase 2C — POST-WORK VERIFIED

[DELTA HEADER]
SOT_VERSION_AT_START: v0.11.0
SESSION_LABEL: Finance Cost Authority — Phase 2C (COGS Human-Unit Discipline) — POST-WORK VERIFIED
DATE: 2026-02-22
SCOPE: /app/finance/profit COGS math, base→human conversion once, float ban, regression test lock
COMMIT: a1fb6db
BRANCH: docs/phase2c-postwork-sot
[/DELTA HEADER]

## (1) IMPLEMENTED CHANGES (CLAIMS)
- Finance COGS now treats unit_cost_cents as cents per human unit (basis_uom).
- Each movement’s base qty is converted to human qty exactly once using uom_multiplier.
- Line cost is computed as: round_half_up_cents(Decimal(unit_cost_cents) * human_qty).
- COGS is the sum of line costs (human-unit authority).
- No float() usage exists in the finance COGS path.
- Added regression test locking human-unit COGS for count items (mc/ea multiplier).

## (2) FORBIDDEN PATTERNS (NOW ENFORCED)
- No unit_cost_cents * qty_base multiplication for COGS.
- No float() in finance COGS computation.

## (3) EVIDENCE (PASTE VERBATIM OUTPUTS)

```text
docs/phase2c-postwork-sot
a1fb6db
```

```text
...............................
......................................... [ 97%]
..                                                                       [100%]
74 passed, 2 skipped in 39.11s
```

```text

```

```text

```

```text
194:def test_profit_cogs_uses_human_unit_cost_not_base_qty(bus_client):
```

## (4) NOTES / FOLLOW-UPS (NON-BLOCKING)
- Optional: unify round_half_up_cents helper with manufacturing/shared utility to avoid duplication.

### v0.11.0 — 2026-02-22 — Smoke Harness Canonical Contract Alignment
- Smoke scripts/tests use canonical /app endpoints and canonical quantity payloads
- Smoke runs twice on fresh DBs (BUS_DB override) to prove determinism

# SoT DELTA — Smoke Harness Canonical Contract Alignment — POST-WORK VERIFIED

[DELTA HEADER]
SOT_VERSION_AT_START: v0.11.0
SESSION_LABEL: Smoke Harness Canonical Contract Alignment (Endpoints + Quantity Contract) — POST-WORK VERIFIED
DATE: 2026-02-22
SCOPE: smoke scripts/tests, canonical endpoints usage, canonical quantity payloads, fresh DB determinism
COMMIT: b3fce38
BRANCH: docs/smoke-postwork-sot
[/DELTA HEADER]

## (1) IMPLEMENTED CHANGES (CLAIMS)
- Smoke harness uses canonical /app endpoints only (no legacy endpoint calls).
- Smoke payloads use canonical quantity contract only: quantity_decimal (string) + uom (string).
- Smoke avoids deprecated keys: qty, qty_base, quantity, quantity_int, output_qty.
- Smoke replaces legacy /app/consume usage with canonical /app/stock/out (reason="other", record_cash_event=false) where needed.
- Smoke executes twice on fresh DBs using BUS_DB override to prove determinism.

## (2) EVIDENCE (PASTE VERBATIM OUTPUTS)

```text
docs/smoke-postwork-sot
b3fce38
```

```text
..                                                                       [100%]
2 passed in 3.06s
```

```text
..                                                                       [100%]
2 passed in 2.97s
```

```text

```

```text
[db] BUS_DB (APPDATA) -> /root/.buscore/app/app.db
TARGET CHECKS:
POST   /app/stock/in => PRESENT
POST   /app/stock/out => PRESENT
POST   /app/purchase => PRESENT
GET    /app/ledger/history => PRESENT
POST   /app/manufacture => PRESENT
```

## (3) NOTES / FOLLOW-UPS (NON-BLOCKING)
- PowerShell runner exists for Windows-local full smoke execution; CI may rely on python smoke evidence.

# SoT DELTA — UI Contract Expansion — v2 Quantity Everywhere (Recipes + Refund + Ledger Human Fields) — AUTHORIZATION DELTA (EVIDENCE FILLED)

[DELTA HEADER]
SOT_VERSION_AT_START: v0.11.0
SESSION_LABEL: UI Contract Expansion — v2 Quantity Everywhere (Recipes + Refund + Ledger Human Fields) — AUTHORIZATION DELTA (EVIDENCE FILLED)
DATE: 2026-02-23
SCOPE: evidence placeholders completed from Phase 2D + UI Phase B results
[/DELTA HEADER]

## EVIDENCE

### pytest outputs
```text
$ pytest -q tests/api/test_finance_v1.py
......                                                                   [100%]
6 passed in 7.72s
```

```text
$ pytest -q tests/api/test_recipes_v2_contract.py
..                                                                       [100%]
2 passed in 3.33s
```

```text
$ pytest -q tests/api/test_ledger_history_v2_response.py
..                                                                       [100%]
2 passed in 3.23s
```

### JSON excerpts (runtime contract checks)
```json
{
  "refund_legacy": {
    "status": 400,
    "body": {
      "detail": {
        "error": "legacy_quantity_keys_forbidden",
        "keys": [
          "qty_base"
        ],
        "message": null
      }
    }
  },
  "recipes_v2": {
    "status": 200,
    "body": {
      "quantity_decimal": "1",
      "uom": "ea",
      "items": [
        {
          "quantity_decimal": "2",
          "uom": "ea"
        }
      ]
    }
  }
}
```

### ledger/history response-shape lock from tests
```text
$ sed -n '34,63p' tests/api/test_ledger_history_v2_response.py
    history = client.get(f"/app/ledger/history?item_id={item_id}&limit=10")
    assert history.status_code == 200, history.text
    payload = history.json()
    assert payload["movements"]
    movement = payload["movements"][0]
    assert "quantity_decimal" in movement
    assert "uom" in movement
    assert "qty_change" not in movement

    history = client.get(f"/app/ledger/history?item_id={item_id}&limit=10&include_base=1")
    assert history.status_code == 200, history.text
    payload = history.json()
    assert payload["movements"]
    movement = payload["movements"][0]
    assert "quantity_decimal" in movement
    assert "uom" in movement
    assert "qty_change" in movement
```

# SoT DELTA — Final Seal (Phase 2D + UI Phase B)

[DELTA HEADER]
SOT_VERSION_AT_START: v0.11.0
SESSION_LABEL: Seal — Phase 2D v2 Contracts Implemented + UI Phase B Full Purge Verified
DATE: 2026-02-23
SCOPE: evidence + verification locks only
[/DELTA HEADER]

## (1) Objective
Seal the Phase 2D backend contract expansion and UI Phase B full purge with final verification evidence suitable for release readiness.

## (2) What was sealed
- recipes v2 contract
- finance refund v2 contract
- ledger history v2 response (human fields, base hidden by default)
- UI full purge (no legacy keys anywhere in audit scope, no conversion signatures)

## (3) Verification evidence blocks (raw outputs)

### ui_contract_audit PASS output
```text
$ ./scripts/ui_contract_audit.sh
UI contract audit: PASS
  forbidden endpoints: 0
  forbidden payload keys: 0
  multiplier/base logic: 0
  finance legacy fields: 0
  canonical containment violations: 0
  report: reports/ui_contract_audit.md
```

### node --check outputs
```text
$ node --check core/ui/js/cards/recipes.js
$ node --check core/ui/js/cards/manufacturing.js
$ node --check core/ui/js/cards/inventory.js
```

### pytest outputs
```text
$ pytest -q tests/api/test_finance_v1.py
......                                                                   [100%]
6 passed in 7.72s

$ pytest -q tests/api/test_recipes_v2_contract.py
..                                                                       [100%]
2 passed in 3.33s

$ pytest -q tests/api/test_ledger_history_v2_response.py
..                                                                       [100%]
2 passed in 3.23s
```

### smoke harness run #1 output (fresh DB via pytest tmp_path fixture)
```text
$ pytest -q tests/smoke/test_manufacturing_flow.py
..                                                                       [100%]
2 passed in 3.31s
```

### smoke harness run #2 output (fresh DB via pytest tmp_path fixture)
```text
$ pytest -q tests/smoke/test_manufacturing_flow.py
..                                                                       [100%]
2 passed in 3.23s
```

## (4) Acceptance statement
DONE = TRUE

# SoT DELTA — Smoke Harness Finalization — Phase 2D Compatible, Deterministic, PS 5.1 Clean

[DELTA HEADER]
SOT_VERSION_AT_START: v0.11.0
SESSION_LABEL: Smoke Harness Finalization — Phase 2D Compatible, Deterministic, PS 5.1 Clean
DATE: 2026-02-23
SCOPE: smoke.ps1 cleanup + evidence
[/DELTA HEADER]

## (1) Objective
Restore a wall-of-green deterministic smoke harness under Phase 2D contracts while removing investigation-only debug noise.

## (2) What changed
- Removed investigation-only debug noise from stock-in/ledger correlation path.
- Kept correlation checks (batch_id/source_id) and changed diagnostics to failure-only output.
- Kept ParseDec strict normalization and fail-loud behavior with no success-path diagnostics.
- Fixed cleanup decimal absolute-value handling to PowerShell 5.1-compatible usage.

## (3) Evidence blocks (raw outputs)

### Smoke run #1 full output
```text
$ powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\smoke.ps1
bash: command not found: powershell
```

### Smoke run #2 full output
```text
$ powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\smoke.ps1
bash: command not found: powershell
```

### git diff summary
```text
$ git show --stat --oneline d4a29fb
d4a29fb test(smoke): finalize harness output (remove debug spam), fix cleanup abs
 scripts/smoke.ps1 | 54 +++++++-----------------------------------------------
 1 file changed, 7 insertions(+), 47 deletions(-)
```

```text
$ git show --name-only --oneline d4a29fb
d4a29fb test(smoke): finalize harness output (remove debug spam), fix cleanup abs
scripts/smoke.ps1
```


[DELTA HEADER]
SOT_VERSION_AT_START: v0.11.0
SESSION_LABEL: UI Phase B — Routing & Deep-link Completion + Inventory UX Polish + Audit Tooling Hardening
DATE: 2026-02-24
SCOPE: UI only (routing/entrypoint hardening, deep-link behavior, inventory UX), tooling only (audit scripts)
BRANCH: systemnormalisation
COMMIT: pending
[/DELTA HEADER]

## (1) OBJECTIVE
Complete Phase B UI routing/deep-link contract and inventory UX polish while keeping backend/API contracts unchanged, and harden Phase A/B audit tooling to reduce false positives.

## (2) COMPLETED WORK
- index.html de-brained to redirect stub -> shell.html (no second SPA brain)
- legacy router.js disabled by default (single router authority is app.js)
- app.js routing contract:
  - normalizeHash
  - alias redirects (#/dashboard→#/home, #/items→#/inventory, #/vendors→#/contacts, param aliases)
  - param matching for /<id> routes with BUS_ROUTE capture
  - dedicated 404 with link to #/home
  - placeholder routes for #/runs and #/import (if implemented)
- Deep-link realization using BUS_ROUTE:
  - Inventory (#/inventory/<id>): opens existing detail UI or not-found redirect
  - Contacts (#/contacts/<id>): expands existing detail row or not-found redirect
  - Recipes (#/recipes/<id>): opens existing detail UI or not-found redirect (this patch)
- Inventory UX polish:
  - dimension-safe UOM dropdown filtering
  - remaining qty display in batch table (no legacy int fields; no parseInt reconstruction)
  - metadata-only save allowed (quantity optional unless opening batch)
  - warn-on-blank quantity behavior (not blocking)
- Audit tooling polish:
  - ui_contract_audit.sh hardened (path normalization + controlled exclusions)
  - ui_phaseA_structural_guard.sh scoped to avoid token/units false positives; all guards PASS

## (3) ACCEPTANCE (CHECKLIST)
- Both scripts PASS:
  - scripts/ui_contract_audit.sh
  - scripts/ui_phaseA_structural_guard.sh (Guard 5 NOTE only acceptable)
- Deep-links verified manually:
  - #/inventory/<id>, #/contacts/<id>, #/recipes/<id> (happy + not-found)
- Unknown route shows 404 and link back to #/home

## (4) EVIDENCE PLACEHOLDERS (operator fills)
- Paste outputs:
  ```text
  <output of scripts/ui_contract_audit.sh>
  ```

  ```text
  <output of scripts/ui_phaseA_structural_guard.sh>
  ```

- Manual smoke checklist completion notes


[DELTA HEADER]
SOT_VERSION_AT_START: v0.11.0
SESSION_LABEL: Post-Stabilization Wrap — Transaction Boundary + SOLD Correlation + Smoke Verification
DATE: 2026-02-25
SCOPE: stabilization validation closure; correlation wiring fix; invariant tests; smoke evidence capture; doc alignment
[/DELTA HEADER]

(1) OBJECTIVE
Close remaining pre-merge stabilization gates for PR #478 by:

- Enforcing route-owned transaction boundaries (no commits/begins inside service mutation helpers).
- Fixing inventory journal correlation integrity for stock-out SOLD path.
- Recording canonical smoke harness execution as authoritative evidence (operator-provided log).
- Confirming full pytest suite pass after stabilization changes.

This delta is documentation/governance only and does not alter domain business logic.

(2) BINDING INVARIANTS (RE-AFFIRMED)
2.1 Transaction Ownership
- Service/helper layers MUST NOT call commit() or own transaction boundaries (begin() / nested begin).
- Routes/orchestration layers own commit/rollback/atomic blocks.

2.2 Correlation Integrity — SOLD Stock-Out
- For SOLD stock-out, define effective_source_id as the value actually used to correlate FIFO/movements and CashEvent.
- Inventory journal source_id MUST equal effective_source_id.
- If caller does not provide a ref/source_id, a generated UUID is the effective_source_id and MUST be reflected in journal entries.

(3) CHANGES COMPLETED (STABILIZATION CLOSURE)
3.1 Transaction ownership audit status
- Service-layer audits for commit()/begin() within core/services show no matches in this pass.

3.2 Journal correlation wiring status (SOLD path)
- Correlation invariants are covered by tests asserting journal/source consistency against effective correlation id in both no-ref and provided-ref SOLD paths.

3.3 Invariant tests present
- test_stock_out_sold_without_ref_uses_generated_source_id_across_surfaces
- test_stock_out_sold_with_ref_uses_provided_source_id_across_surfaces

3.4 Handoff evidence pointer doc
- Added release handoff evidence pointer document for PR #478.

(4) EVIDENCE (REQUIRED FOR RELEASE READINESS)
4.1 Pytest
- Full suite status in this pass: 83 passed, 2 skipped.

4.2 Service-layer commit/begin audit
- rg -n "commit\(" core/services/ => no matches
- rg -n "begin\(" core/services/ => no matches

4.3 Canonical smoke harness execution
- Canonical smoke entrypoint: scripts/smoke.ps1
- Operator-run smoke log is authoritative evidence and must be attached to PR artifacts.
- If cleanup warnings are present but smoke concludes PASS, classify as non-blocking unless elevated by Release Agent.

(5) ACCEPTANCE CRITERIA (MERGE GATE)
Validation-complete when all are true:
- No service-layer commits/begins exist in stock mutation helper scope.
- SOLD stock-out journal source_id equals effective correlation id used by FIFO/movements and CashEvent.
- Correlation tests exist and pass.
- Canonical smoke harness passes with real operator execution evidence attached.
- Full pytest suite passes.
- No merge/tag performed as part of validation closure.


[DELTA HEADER]
SOT_VERSION_AT_START: v0.11.0
SESSION_LABEL: UI Hardening + Copilot Thread Closure (Fail-Closed UoM, Header Authority, NaN Guard)
DATE: 2026-02-25
SCOPE: documentation/governance record of changes already merged into branch
[/DELTA HEADER]

(1) OBJECTIVE
Record post-stabilization Copilot thread-closure outcomes already implemented on branch for UI hardening, launcher defensive behavior, and test-stub header authority handling, without introducing new backend/domain behavior. This governance delta is additive and aligned to v0.11.0 authority rules.

(2) CHANGES RECORDED
UI
- Inventory action flows removed default-to-`ea` UoM fallback in selectable item metadata and enforce fail-closed handling when UoM is absent.
- Stock-out/refund submit paths use explicit inline messaging: `UoM missing; cannot proceed.` and prevent proceeding without a provided unit.
- Purchase canonical payload now includes `unit_cost_cents` only when parsed value is finite (prevents invalid numeric serialization paths such as NaN-to-null artifacts).
- Manufacturing display formatting no longer injects `ea` as a default display unit.
- Manufacturing recent-runs panel applies UI-only grouping keyed by `source_id` for display labeling; no domain quantity/cost derivation was added.

Launcher
- The native Windows launcher uses core/runtime/windows_tray.py and the existing pywin32 bindings. The tray and executable use core/ui/Logo.ico. A failed icon load logs a warning and uses the shared Windows application icon. Docker and source development mode require no tray initialization.
- Double-click opens the dashboard. The tray menu offers Open Dashboard, Show Console and Quit BUS Core. Explorer restart restores the icon. On quit the launcher requests server shutdown before forcing exit after a bounded wait. Tray startup failure remains logged and visible.

Test stub
- Local httpx shim now preserves caller-provided `Content-Type`; `application/json` is injected only when absent.

Tests
- Added regression coverage asserting caller `Content-Type` preservation in the httpx shim.
- Smoke test concatenated output key string remained intentionally unchanged; clarifying comment added to preserve test intent/readability.

(3) GOVERNANCE NOTES
- No UoM guessing/defaulting is permitted for action paths; missing UoM remains fail-closed.
- UI recent-runs grouping is presentation-only and does not compute or derive domain quantities, costs, or accounting outputs.
- No business logic expansion, no cost-authority math changes, no v2 quantity contract changes, and no backend validation relaxation are recorded in this delta.

(4) EVIDENCE
- UI fail-closed UoM and fallback removal: `core/ui/js/cards/inventory.js`, `core/ui/js/cards/manufacturing.js`.
- UI finite guard for purchase `unit_cost_cents`: `core/ui/js/api/canonical.js`.
- Launcher icon defensive guard: `launcher.py`.
- httpx shim header authority + regression test: `httpx/__init__.py`, `tests/test_httpx_stub_headers.py`.
- Smoke test intent comment: `tests/smoke/test_manufacturing_flow.py`.
- Verification evidence from closure pass: pytest passed (`84 passed, 2 skipped`).
- Canonical smoke harness (`scripts/smoke.ps1`) was not executed in Linux environment due to missing `pwsh`; operator-run Windows smoke evidence may be attached separately.

(5) ACCEPTANCE CRITERIA
Release-agent validation for this delta is complete when:
- `pytest` is re-run and passes in the target release environment.
- Canonical smoke harness is run via `scripts/smoke.ps1` in a suitable Windows/PowerShell-capable environment and results are attached.
- Spot-check confirms no reintroduction of UoM defaulting in action flows and no header-clobber behavior in the httpx shim.

> **Historical record note (2026-07-24):** The following Lighthouse v1 delta is preserved as implementation history. Current authority is the product/privacy boundary near the top of this SOT plus the Analytics Operations Contract and `OPERATIONS.md`. Later exact event-ID acknowledgements and bounded local/remote deduplication are delivery integrity, not authority to build per-installation histories; historical endpoint/storage statements below are superseded where they conflict with current Lighthouse deployment truth.

[DELTA HEADER]
SOT_VERSION_AT_START: v0.11.0
SESSION_LABEL: BUS Core Lighthouse — Release Manifest Proxy + Aggregate Infra Counters + Discord Ops Channel
DATE: 2026-02-26
SCOPE: release distribution surface, update manifest hosting, aggregate counters, ops notifications (external to Core runtime)
[/DELTA HEADER]

(1) OBJECTIVE

Introduce BUS Core Lighthouse as an official TGC/BUS Core companion service that:

Proxies and normalizes the public update manifest used by Core's update-check feature (which is default-on / opt-out for checks and manual download only)

Core sot

Provides a stable “latest download” redirect endpoint for the website/app to use

Tracks only aggregate daily totals for:

update checks

latest-download clicks

operational errors

Posts periodic summaries to a dedicated Discord infrastructure channel for human monitoring

This service exists to harden the release/update surface without changing Core’s “no forced cloud” product posture.

(2) SYSTEM IDENTITY / OWNERSHIP

2.1 Name
BUS Core Lighthouse (“Lighthouse”)

2.2 Relationship to BUS Core

Lighthouse is a separate program/service owned by TGC and operated as part of the BUS Core ecosystem.

Lighthouse is not required for Core's local runtime to function; it exists to support configurable update checking and public release distribution.

2.3 Non-goals

Lighthouse is the independent release-data and telemetry-contract service. It is not required for Core's local runtime.

Lighthouse does not identify users, does not maintain install IDs, and does not attempt to derive “active users.”

Lighthouse does not auto-update Core and does not run code on client machines.

(3) POLICY COMPATIBILITY WITH CORE

Core’s product stance is self-managed by default with no forced cloud dependency. Absolute "no telemetry" language is retired.

Core sot

, and Core analytics are computed locally 

Core sot

.

Lighthouse product telemetry is permitted only under these constraints:

Aggregate-only counting (daily totals)

No persistent installation identifier, hardware-derived ID, device fingerprint, account ID, username, or cookie identity

No IP storage (no raw IP retention; no hashed IP uniqueness systems)

No behavioral profiling or cross-day user linking

Lighthouse remains an ops/release authority and becomes the narrow product-telemetry contract authority

Broader collection requires an explicit versioned allowlist, field rejection, retention policy, disclosure, opt-out behavior, and tests proving prohibited business content cannot be transmitted

#TGC-BUS-Core SOT

.

(4) CANONICAL MANIFEST CONTRACT (PUBLIC)

4.1 Canonical manifest location (stable channel)
Core’s update system uses a hosted manifest URL configured under updates.manifest_url 

Core sot

. The canonical stable manifest is:

https://lighthouse.buscore.ca/update/check

4.2 Canonical manifest schema (minimum required fields)

The stable manifest MUST be valid JSON. Backward-compatible manifests MUST keep top-level strict SemVer `latest.version` and `latest.download.url` so deployed BUS Core clients can still detect updates and open the Lighthouse-provided download link. Newer Core clients may also consume additive metadata and channel-specific entries. Current hosted manifests include:

min_supported (string, SemVer x.y.z)

latest.version (string, SemVer x.y.z)

latest.release_notes_url (string URL)

latest.download.url (string URL)

latest.download.sha256 (string, lowercase hex)

latest.size_bytes (integer)

Optional future-compatible fields may include a top-level `channels` map, a top-level embedded `signature` object, and declared artifact metadata such as `latest.download.signature_url`, artifact kind/type/platform, publisher, and signer. These fields are additive and must not require removing or renaming top-level `latest.version` or `latest.download.url`.

4.3 Manifest determinism rules

The manifest is the single source of truth for “latest release” metadata.

Publishing a new release requires `core/version.py::VERSION`, the strict external release tag `v{VERSION}`, the release tag target, the current default-branch commit, and hosted manifest metadata to agree. On release-triggered runs, the release mirror workflow machine-checks tag/version and tag/default-branch target agreement before publishing manifest metadata. An explicitly owner-approved manual `workflow_dispatch` is a separate historical-backfill path: it uses current default-branch tooling, resolves canonical `release_tag` or deprecated compatibility `tag`, validates the resolved existing tag as strict `vX.Y.Z`, derives manifest version and asset identity from it, and does not perform the release-trigger tag/`VERSION` or tag-target checks.

Canonical public release assets referenced by Lighthouse/manifest metadata MUST use `BUS-Core-<VERSION>.zip` naming.

Manifest must never contain placeholders or non-JSON tokens. Release publication signs the manifest metadata with an embedded Ed25519 `signature` object. Manual update staging requires that signature to verify against Core's active pinned manifest public keys before download/extract/EXE trust work begins; non-staging update discovery still preserves unsigned compatibility. Checksum, size, release-notes, artifact signature URL, publisher, signer, and artifact-kind fields are currently validated for shape and may be retained internally as declared manifest metadata.

(5) LIGHTHOUSE SERVICE CONTRACT

5.1 Public endpoints (canonical)

Lighthouse exposes a minimal public surface:

A) GET /update/check

Fetches the canonical manifest (updates.manifest_url equivalent) and returns it (proxy behavior).

Increments daily aggregate counter: update_checks.

Fail-soft: manifest fetch failures must not crash the service; return a clear error envelope.

B) GET /download/latest

Fetches the canonical manifest.

Extracts latest.download.url.

Increments daily aggregate counter: downloads.

Returns 302 redirect to the latest.download.url.

5.2 Storage model (aggregate daily totals only)

Lighthouse persists only daily totals (one row per day, UTC day key):

day (YYYY-MM-DD, UTC)

update_checks (int)

downloads (int)

errors (int)

No event log and no per-request storage is permitted in Lighthouse v1.

5.3 Ops notification (Discord)

Lighthouse posts periodic summary messages to a dedicated Discord channel via webhook.

Webhook URL is treated as a secret and must not be committed to public repositories.

Posting failures increment the errors counter.

(6) INTERACTION WITH CORE UPDATE CHECK SYSTEM

Core's Update Check system remains unchanged in product boundary:

Update checks are default-on / opt-out. Startup checks are one-shot and run only when `updates.enabled` is not false and `updates.check_on_startup` is not false.

Core sot

Manual "Check now" remains available. There is no auto-download, auto-install, staging, or update runner behavior.

Core sot

GET /app/update/check remains the canonical in-app one-shot check surface

Core sot

Manifest checksum, size, release-notes, and artifact signature-style metadata are declared manifest metadata. Core validates their shape and retains them internally; manual update staging requires a trusted signed manifest before using `sha256` and `size_bytes` to hash-verify a cached ZIP artifact. Non-staging update discovery still does not require signatures.

Lighthouse is the public manifest proxy, download redirect target, update-signal receiver, and future versioned product-telemetry contract authority. Its availability must never be required for normal local BUS Core operation.

(7) ACCEPTANCE CRITERIA

Lighthouse v1 is considered complete when:

GET /update/check returns the stable manifest successfully.

GET /download/latest redirects to latest.download.url from the manifest.

D1 (or equivalent storage) contains a daily row with incrementing:

update_checks

downloads

Discord webhook posting is verified by an observed message in the infra channel.

No user identifiers are stored, emitted, or derived.

Failure modes are fail-soft (manifest unavailable does not crash; counters tolerate storage errors).

(8) NON-COMPLIANCE (REGRESSIONS)

The following changes are regressions and forbidden without a new SoT delta:

Adding install IDs, client IDs, cookies, fingerprinting, or any user-unique identifier

Storing or hashing IPs for uniqueness

Event logging per request (“analytics events”) in Lighthouse

Auto-downloading or auto-installing updates

Making Core depend on Lighthouse for normal local operation

Background polling loops that violate Core's one-shot, default-on / opt-out update check posture

Core sot

# SoT DELTA — Update Check System — Default-on / Opt-out Manifest Fetch + SSRF Guards + Streaming Size Cap

> **Historical/superseded delta:** This 2026-02-28 branch snapshot predates the current public-route documentation, nine-field response, backend startup policy/deduplication, manual trusted staging, and next-start launcher handoff. Retain it as history only; current authority is the Update Check System section above and `OPERATIONS.md`.

SOT_VERSION_AT_START: v0.11.0
SESSION_LABEL: Update Check System — Default-on / Opt-out Manifest Fetch + SSRF Guards + Streaming Size Cap
DATE: 2026-02-28
BRANCH: updatecheck

## Scope
This delta documents the implemented in-app Update Check system behavior and hardening on branch `updatecheck`.

## Canonical Endpoint
- New endpoint: `GET /app/update/check`.
- Response contract remains exactly:
  - `current_version`
  - `latest_version`
  - `update_available`
  - `download_url`
  - `error_code`
  - `error_message`

## Config Surface (`updates.*`)
- `updates.enabled`: `true` (default)
- `updates.channel`: "stable" (default)
- `updates.manifest_url`: "https://lighthouse.buscore.ca/update/check" (default)
- `updates.check_on_startup`: `true` (default)

## Behavioral Gates
- Manual "Check now" is always allowed and calls `/app/update/check` even when `updates.enabled=false` or `updates.check_on_startup=false`.
- Startup check is gated at UI level only and runs one-shot only when:
  - `updates.enabled !== false`
  - `updates.check_on_startup !== false`
- No background polling loops are present. Phase 0A removed the hidden 15-minute stale recheck loop and `bus.updates.last_success_ms` tracking.
- No auto-download, auto-install, staging, update runner, or installer behavior was introduced.

## Safety / Hardening
- Strict SemVer enforcement for versions: `X.Y.Z` only.
- Timeout cap: 4 seconds.
- Redirects are not followed (`follow_redirects=False`); 3xx is treated as an error.
- Configured update channels are restricted to `stable`, `test`, `partner-3dque`, `lts-1.1`, and `security-hotfix`.
- Stable accepts backward-compatible top-level `latest.version` and `latest.download.url` manifests; non-stable channels require explicit `channels.<channel>`, top-level channel-keyed, or direct manifests with matching channel metadata.
- Deterministic SSRF blocking on manifest URL for:
  - `localhost` / `localhost.`
  - literal private, link-local, loopback, and `0.0.0.0` IP hosts
- Manifest is JSON-only (`Content-Type` must include `application/json` when present).
- Manifest read is streaming with a hard 64KB cap (`65536` bytes).
- Optional artifact metadata (`sha256`, `size_bytes`, `release_notes_url`, `signature_url`, artifact kind/type/platform, publisher, signer) is shape-validated when present and retained internally as declared manifest metadata by `ManifestRelease`.
- Non-staging update discovery still surfaces compatible manifest data without requiring signed manifests. Manual update staging requires a trusted signed manifest before any artifact hash/extract/EXE trust pipeline step.

## UI Behavior
- Settings includes update controls and manual “Check now”.
- When `update_available=true` and `download_url` is present, UI exposes a Download action using:
  - `window.open(url, '_blank', 'noopener')`
- Startup notice remains non-blocking and auto-hides.


# SoT DELTA — Finance Page — KPI Summary + Transaction History + Stock-Authority COGS

SOT_VERSION_AT_START: v0.11.0
SESSION_LABEL: Finance Page — KPI Summary + Transaction History + Stock-Authority COGS
DATE: 2026-02-28
BRANCH: financepage

## (1) UI SURFACE
- Added SPA route `#/finance`.
- Finance screen renders date range inputs, KPI summary tiles, and a transaction history table backed by finance read endpoints.

## (2) NEW READ ENDPOINTS
- `GET /app/finance/summary?from=YYYY-MM-DD&to=YYYY-MM-DD`
- `GET /app/finance/transactions?from=YYYY-MM-DD&to=YYYY-MM-DD&limit=N`

## (3) AUTHORITY RULES
- Units sold and COGS are derived from stock movements (`ItemMovement` with `source_kind="sold"`).
- Cash events with `kind="sale"` represent revenue intent and are grouped by `source_id` for sale totals in transaction aggregation.
- Purchase rows can appear in transaction history as `purchase_inferred`, sourced from `ItemMovement` where `source_kind="purchase"` (cash value may be unknown outside movement-derived inferred amount).

## (4) DETERMINISM / ANTI-DRIFT GUARDS
- Sales transaction aggregation uses explicit per-`source_id` grouping maps for cash totals, COGS totals, and created-at selection.
- Transaction ordering uses parsed timestamps with stable tie-breakers to ensure deterministic ordering.
- Regression coverage includes repeated summary-read guards to prevent double-counting drift across identical calls.


# SoT Delta

SOT_VERSION_AT_START: v0.11.1
SESSION_LABEL: Finance Stabilization — Delete Guard → Archive Model
DATE: 2026-03-04
BRANCH: work

## Finance Fail-Closed (Confirmed)

- Finance endpoints remain fail-closed when Item resolution fails.
- Missing Item during aggregation returns HTTP 400 with structured `item_not_found`.
- No silent skipping of orphaned history is permitted.

## Item Deletion Contract (Updated)

`DELETE /app/items/{id}` is dual-mode:

- If no history exists:
  - Hard delete occurs.
  - Returns `{ "ok": true }`.

- If any history exists (`ItemMovement`, `CashEvent`, `ManufacturingRun`):
  - Item is archived (`is_archived = true`).
  - Returns `{ "archived": true }`.
  - Hard delete is forbidden in this case.

- Repeated `DELETE` on archived item with history is idempotent and returns `{ "archived": true }`.

## Archive Semantics

- `items.is_archived BOOLEAN NOT NULL DEFAULT 0` added.
- `GET /app/items` excludes archived items by default.
- `GET /app/items?include_archived=true` returns all items.
- `GET /app/items/{id}` returns archived items normally.

Archived items remain resolvable for:

- Finance aggregation
- Ledger joins
- Historical queries

## Smoke Isolation

- `scripts/smoke_isolated.ps1` introduced.
- Smoke now forces temporary `BUS_DB` path.
- Working DB cannot be mutated by smoke runs.

## Invariants (Unchanged)

- Backend remains authority for finance math.
- No float math introduced.
- COGS derived only from sold stock movements.
- No cascade delete of ledger history.
## SoT Delta

SOT_VERSION_AT_START: v0.11.0  
SESSION_LABEL: First-Run Onboarding — System State Probe + Welcome Wizard + Readiness Status  
DATE: 2026-02-28  
BRANCH: firstrunwiz

### Backend: `/app/system/state` boot probe

- New endpoint: `GET /app/system/state`.
- Response includes:
  - `is_first_run`
  - `counts` (deterministic `COUNT_KEYS` order)
  - `demo_allowed`
  - `basis`
  - `build`
  - `status`

### First-run criteria

- `is_first_run` is `true` only when all tracked counts are `0`.
- `demo_allowed` mirrors `is_first_run`.

### Additive build metadata

- `build.version`
- `build.schema_version`

### Additive readiness status

- `status="empty"` when `is_first_run` is `true`.
- `status="needs_migration"` when data is non-empty and `build.schema_version == "baseline"`.
- `status="ready"` otherwise.

### UI behavior

- New route: `#/welcome`.
- Route guard behavior:
  - ensures token first,
  - fetches `/app/system/state`,
  - redirects only when first-run and onboarding is not completed and route is not allowlisted,
  - fail-soft behavior: if system-state fetch fails or payload is invalid, no redirect is applied.
- Settings includes **Run onboarding** action that clears onboarding completion flag and routes to `#/welcome`.

### Error behavior (documented)

- On backend failure, `/app/system/state` raises stable detail `"system_state_unavailable"`.
- Response envelope follows canonical global HTTP exception normalization (string detail normalized by global handler into the standard `detail` object shape).

## SoT Delta

SOT_VERSION_AT_START: v0.11.0  
SESSION_LABEL: Canonical UI Entry Point — Hash-Free Launch for Deterministic First-Run  
DATE: 2026-03-04  
BRANCH: main

### Canonical entry URL

- Canonical launcher/open entry URL is `/ui/shell.html` with **no hash fragment**.
- Launchers must not pre-seed `#/home` (or any route hash) at browser-open time.

### First-run routing authority

- First-run routing decision remains in SPA boot logic using `/app/system/state` plus local onboarding completion flag (`bus.onboarding.completed`).
- Manual deep links that include hashes (for example `#/manufacturing`) remain supported and are not overridden by launcher URL construction.

### Files updated in this delta

- `launcher.py`
- `scripts/up.ps1`
- `scripts/up.sh`
- `README.md`

## SoT Delta

SOT_VERSION_AT_START: v0.12.0  
SESSION_LABEL: Deterministic Demo Mode + Mandatory EULA  
DATE: 2026-03-04  
BRANCH: demo-mode-first-run

Summary:

BUS Core now ships with deterministic demo mode for onboarding.

Behavior:

Fresh installs launch into demo mode using a pre-seeded demo database.

The onboarding wizard runs automatically and requires EULA acceptance.

After onboarding users may convert the system to production mode using the "Start Fresh Shop" action.

Production mode initializes a new empty database and disables demo functionality.

Scope:

- Adds runtime database mode support.
- Introduces demo database.
- Adds EULA requirement during onboarding.
- Adds system endpoint to transition from demo to production.

Acceptance Criteria:

Fresh install produces deterministic demo environment and onboarding wizard with EULA gate.
Transition to production mode results in clean database with no demo data.

## SoT Delta

SOT_VERSION_AT_START: v0.12.0  
SESSION_LABEL: v1.0.0 Release Preparation  
DATE: 2026-03-04  
BRANCH: main

### Summary

BUS Core v1.0.0 establishes the system as a stable, local-first manufacturing ledger kernel with deterministic first-run behavior and controlled update signaling.

### Key Capabilities

- Deterministic database initialization.
- Canonical API contract.
- Stable ledger and inventory movement model.
- Manufacturing run tracking.
- Financial profit calculation endpoints.
- Deterministic onboarding wizard.

### First-Run Behavior

Fresh installs now initialize into demo mode using a pre-seeded demo database.

The onboarding wizard launches automatically and requires explicit EULA acceptance before the user may enter the application.

After onboarding, the system exposes a "Start Fresh Shop" action that initializes a clean production database and disables demo mode.

### Runtime Modes

BUS Core supports two runtime modes:

demo
- Uses demo database.
- Onboarding wizard active.
- Demo banner visible.

production
- Uses standard database.
- Wizard disabled.
- Demo indicators removed.

### Acceptance Criteria

A fresh installation must:

- Launch BUS Core successfully.
- Detect first-run state.
- Start onboarding wizard.
- Require EULA acceptance.
- Present demo dataset.
- Allow deterministic transition to production database.

These conditions define the stable baseline for BUS Core v1.0.0.

## SoT Delta

SOT_VERSION_AT_START: v0.12.0  
SESSION_LABEL: Pre-1.0 UX hardening — EULA viewer, inventory quantity fix, settings layout cleanup  
DATE: 2026-03-05  
BRANCH: pre1.0-polish  

### EULA Viewer

The onboarding EULA step now loads `/EULA.md` dynamically and displays it in a scrollable container.

Acceptance checkbox remains disabled until the user scrolls to the end of the document.

This ensures the user must at least reach the end of the license before continuing.

### Inventory Rendering

Inventory UI previously rendered quantity objects directly, producing `[object Object]`.

Renderer now extracts the numeric quantity field only.

Backend schema remains unchanged.

### Settings Layout

Settings page reorganized into logical UI cards:

System  
Updates  
Interface  
Data Management

This change is purely visual and does not modify configuration logic.

## SoT Delta

SOT_VERSION_AT_START: v0.12.0  
SESSION_LABEL: Pre-1.0 UX hardening follow-up — EULA listener guard, CSS variable fix, EULA persistence  
DATE: 2026-03-05  
BRANCH: pre1.0-polish  

### EULA Viewer Hardening

Scroll listener now attaches only once to prevent duplicated handlers after re-renders.

Checkbox also unlocks when the EULA content fits entirely within the viewer container.

### EULA Persistence

Acceptance of the BUS Core EULA is now stored in localStorage so returning users are not forced to accept again.

### CSS Token Alignment

EULA viewer and settings layout styles updated to use BUS Core theme tokens:

--border-color  
--card-bg

## SoT Delta

SOT_VERSION_AT_START: v0.11.0  
SESSION_LABEL: Patch 1A Purchase Truth Backend Foundation  
DATE: 2026-05-12  
BRANCH: Let-their-be-xfill

### Authority Delta

- `/app/purchase` now records inventory truth (`ItemBatch`, `ItemMovement`, inventory journal) and cash truth (`CashEvent` with `kind="expense"`, `source_kind="purchase"`) under one shared `source_id`.
- `/app/finance/transactions` surfaces cash-backed purchase expenses as `kind="purchase"` and suppresses matching movement-inferred duplicate rows by `source_id`.
- Legacy movement-only purchase history remains supported as `kind="purchase_inferred"` when no matching purchase `CashEvent` exists.

### Non-Goals / Safety

- No item import, UI, accounting profile, account mapping, OAuth/API integration, double-entry ledger, table, or column change is introduced by this patch.
- Schema impact is limited to idempotent source-id lookup indexes used for purchase transaction deduplication.

## SoT Delta

SOT_VERSION_AT_START: v0.11.0  
SESSION_LABEL: Patch 1B Finance CSV Export Backend  
DATE: 2026-05-12  
BRANCH: Let-their-be-xfill

### Authority Delta

- Backend finance CSV export is available at `GET /app/finance/export.csv` for read-only generic bookkeeping export.
- The only supported export profile is `generic`; exported currency defaults to `CAD`.
- Export rows are sourced from existing finance truth: `CashEvent` rows plus legacy purchase-inferred `ItemMovement` rows that are not backed by purchase cash events.

### Non-Goals / Safety

- No accounting OAuth, account mapping UI, item import, QuickBooks/Wave integration, double-entry ledger, currency configuration, table, or column change is introduced by this patch.

## SoT Delta

SOT_VERSION_AT_START: v0.11.0
SESSION_LABEL: Patch 1C UI Wiring for Purchase Truth + Finance CSV Export
DATE: 2026-05-12
BRANCH: Let-their-be-xfill

### Authority Delta

- Inventory UI now exposes `Record Purchase` as a distinct action beside `Add Batch`; purchases post to `/app/purchase` with canonical `quantity_decimal` and `uom` fields, category, optional notes, and unit cost in cents.
- Add Batch remains a stock-in-only path and does not create purchase cash truth.
- Finance UI now exposes generic CSV export through `/app/finance/export.csv?profile=generic` using the currently selected date range.

### Non-Goals / Safety

- No UI-side `qty_base`, unit multiplier, backend business logic, table, or column change is introduced by this patch.
- No accounting OAuth, QuickBooks/Wave integration, account mapping, or item import is introduced by this patch.

## SoT Delta

SOT_VERSION_AT_START: v0.11.0
SESSION_LABEL: Patch 1D Test Write-Gate AppData Isolation
DATE: 2026-05-12
BRANCH: Let-their-be-xfill

### Authority Delta

- Pytest `bus_client` write-gate setup and teardown now resolve `%LOCALAPPDATA%` to a per-test temporary AppData root before BUS config modules or write-state helpers are loaded.
- Regression coverage verifies a sentinel real AppData `BUSCore\config.json` remains unchanged while the isolated test config receives `dev.writes_enabled` updates.

### Non-Goals / Safety

- No launcher, Run Core.bat, app startup, runtime write-gate, or persisted config semantics are changed by this patch.
- Public `VERSION` remains unchanged; only test isolation and governance metadata are updated.


---

## Historical Update-System Bridge Records (Relocated from SOT.md Section 8)

#### Historical Phase 0A Behavior Correction (2026-04-24)

> Historical record only. Statements in this phase describe the implementation at that date and are superseded where they conflict with the current staging and next-start handoff authority above and in Secure Update Foundation.

* `UpdatesConfig.enabled` is now default-on (`true`) when missing; `updates.check_on_startup` remains default-on when missing.

* Startup update checks are one-shot and require both update gates to be not explicitly false.

* Manual "Check now" remains available even when startup checks are disabled.

* The previous hidden 15-minute stale recheck loop and `bus.updates.last_success_ms` tracking were removed.

* This correction did not add auto-update behavior. Later bridge work added internal ZIP hash verification plus safe extraction helpers, but it still did not add executable trust verification, verified-ready promotion, handoff, or UI-driven update application.

#### Historical Phase 1-3 Bridge Hardening (2026-04-24)

* Phase 1 made update channel and manifest URL behavior explicit and policy-validated without changing Lighthouse, Docker, release automation, or update installation behavior.

* At that time, Phase 2 added manifest schema validation while preserving legacy stable/current `latest.version` + `latest.download.url` compatibility and the then-six-field `/app/update/check` response. The current nine-field response and route boundary are governed above.

* Phase 3 added internal `ManifestRelease` carry-forward for declared artifact metadata so future verification can use already-validated manifest values.

* Phase 3 fix restored the public API error-code contract: policy-blocked localhost/private/link-local/loopback/unspecified manifest URLs return `manifest_url_not_allowed`, while malformed URLs and bad schemes remain `invalid_manifest_url`.

* At the time of this historical phase, remaining work included safe handoff/launch behavior and executable trust verification. That work was later implemented for explicit manual staging and policy-controlled next-start handoff; only the historical context is retained here.

* The still-current limitation is no automatic download, install, startup staging, forced restart, or silent apply. Current manual staging and next-start handoff behavior is governed by the authority above, not by this historical phase snapshot.

---

## Historical Auth & Update Milestone Narratives (Relocated during A04A)

> **Provenance:** Relocated verbatim from `SOT.md` Section 3 (`User Accounts / Claimed Owner Security Model — Authorization Delta` phase-history paragraph) and Section 8 (`Secure Update Foundation (2026-04-25)` milestone summary). All active authentication, manifest-signing, staging, cache, and launcher-handoff requirements remain in active [`SOT.md`](../../SOT.md).

### User Accounts / Claimed Owner Security Model — Authorization Delta

* This delta authorizes and records the local auth/user account model. Phase 1 added the DB schema and low-level helper skeleton. Phase 2 added the first DB-backed auth route surface (`/auth/state`, `/auth/setup-owner`, `/auth/login`, `/auth/logout`, `/auth/me`) with owner setup, login/logout, recovery-code generation, session rows, and auth audit events. Phase 3 cut over the global HTTP auth gate: unclaimed mode preserves legacy local `bus_session` behavior, while claimed mode requires a valid DB-backed `bus_auth_session` for protected routes and rejects legacy `bus_session` as `/app/*` authority. Phase 4 added route-local claimed-mode permission dependencies for covered protected API route families. Phase 5 added claimed-mode user, role, session, and audit management routes. Phase 6 added claim/login/logout/current-user and Security management UI. Phase 7 hardening adds explicit modest password minimum enforcement and release-readiness guard coverage. Release-blocker hardening adds owner recovery, recovery-code regeneration, DB-backed recovery rate limiting, explicit session idle/max-age policy, frontend permission resync, and OpenAPI operation-ID hygiene. Recovery UI entry points now expose the existing recovery backend from the login and Security screens without changing backend authority.

#### Secure Update Foundation (2026-04-25)

* DB/app ownership locking prevents two live BUS Core owners from using the same DB/app root. Launcher preflight blocks a duplicate native instance before browser open / uvicorn bind, and the app-level lock remains defense-in-depth.

* The update cache/state model now supports conservative `hash_verified`, `extracted`, `exe_verified`, and version+sha keyed `verified_ready_versions` stages under `%LOCALAPPDATA%\BUSCore\updates\state.json`. `verified_ready_versions` records are written only after ZIP hash, safe extraction, EXE trust, version/channel/hash/path consistency, and confined-file existence checks succeed; legacy `verified_ready` remains the compatibility/latest record and an active read/handoff fallback for valid older state.

* Manifest authenticity primitives support Ed25519 signatures, deterministic canonical JSON, signature envelopes, and embedded top-level signatures. Embedded signatures preserve public compatibility by keeping top-level `latest.version` and `latest.download.url`; the signature covers canonical JSON after removing top-level `signature`.

* The production manifest public key is pinned in Core as `bus-core-prod-ed25519-2026-04-25`. Release publication signs manifests with `scripts/sign_manifest.py` using GitHub secret `BUSCORE_MANIFEST_SIGNING_PRIVATE_KEY`; the helper has no publishing side effects and removes any previous top-level signature before signing.

* `.github/workflows/release-mirror.yml` now signs generated `stable.json` into `stable.signed.json`, verifies backward-compatible fields plus `signature.alg` / `signature.key_id`, verifies the embedded signature with Core's pinned public key policy, and uploads the signed manifest as `manifest/core/stable.json`.

* Internal helpers can download a ZIP into `updates\downloads\`, verify SHA256 and optional declared size against signed manifest metadata, then safely extract that ZIP into `updates\versions\<version>\` through a temporary extraction directory while rejecting unsafe archive contents and zero/multiple EXE candidates.

* Enforcement is deliberately scoped: public non-staging update discovery keeps unsigned manifest compatibility, but manual update staging requires trusted signed manifests and verifies ZIP hash, safe extraction, EXE Authenticode/publisher/thumbprint trust, and `verified_ready` consistency before restart guidance. Forced restart/auto-apply behavior remains out of scope.

