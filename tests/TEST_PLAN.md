# BUS Core Test Plan (Coverage Matrix)

## Scope
This plan documents **business invariants and API contracts** covered by the suite, and explicitly omits low-value checks.

## What we test
- **Inventory / Ledger invariants**
  - FIFO consumption behavior.
  - Positive/negative adjustments and shortage envelopes.
  - Purchase creates inventory batch and journal entry.
- **Manufacturing invariants**
  - Atomic transaction rollback on failure.
  - Fail-fast insufficient-stock behavior.
  - Costing calculations and output batch cost.
  - Journal append failures do not roll back committed DB work.
  - Manufacturing movements never set oversold flag.
- **Finance v1 contracts**
  - Sale records cash event and links movement source IDs.
  - Refund validation (restock requires cost/related context).
  - Refund without restock records cash-only event.
  - Profit-window bounds are correct.
- **Backup / restore invariants**
  - Export artifact integrity and naming.
  - Preview rejects incompatible schema.
  - Commit restores DB and archives journals.
- **Contacts API**
  - Read/create/filter contract behavior.
- **Plugin discovery security guard**
  - Internal-core imports are rejected.
  - Non-plugin interfaces are ignored.

## What we intentionally do NOT test
- Framework internals (FastAPI/SQLAlchemy internals).
- Third-party SDK behavior (Google/Notion libraries themselves).
- Redundant permutations that assert identical invariants.
- Incidental log strings and unrelated implementation details.

## Coverage matrix
| Feature / invariant | Primary tests |
|---|---|
| FIFO adjustment correctness + shortage detail | `tests/adjustments/test_fifo_adjustments.py` |
| Inventory journaling + purchase/stock-out contract | `tests/journal/test_inventory_journal.py` |
| Manufacturing atomic rollback | `tests/manufacturing/test_atomic_success.py` |
| Manufacturing fail-fast error contract | `tests/manufacturing/test_fail_fast.py` |
| Manufacturing costing math | `tests/manufacturing/test_costing.py` |
| Manufacturing journal append no-rollback behavior | `tests/manufacturing/test_journal_ordering.py` |
| Manufacturing oversell guard | `tests/manufacturing/test_no_oversell.py` |
| Manufacturing route/FIFO persistence integration | `tests/smoke/test_manufacturing_flow.py` |
| End-to-end shop workflow smoke | `tests/smoke/test_lazorallthecore_workflow.py` |
| Error envelope shape normalization | `tests/api/test_error_shapes.py` |
| Manufacturing run request contract validation | `tests/api/test_manufacturing_run_contract.py` |
| Finance linkage/refund/profit contracts | `tests/api/test_finance_v1.py` |
| Backup export/restore round-trip | `tests/backup/test_export.py`, `tests/backup/test_restore.py`, `tests/backup/test_smoke_backup_restore.py` |
| 1.4.2 to 1.4.4 database: current startup, item query and backup/restore keep schema and rows (synthetic, release-derived) | `tests/test_release_upgrade_restore.py` |
| Pre-0.12.0 database gains `items.is_archived` at startup, keeping rows and later flag values | `tests/test_item_archived_upgrade.py` |
| Windows third-party notices: shipped components only, unchanged texts, release stop on missing evidence, ZIP checks (synthetic); early source check and tracked texts | `tests/test_windows_notices.py`, `tests/test_release_preflight.py` |
| Release preflight and handoff fixtures use synthetic notice texts for the running interpreter, never the tracked runtime evidence; tracked evidence is still refused for another interpreter | `tests/test_release_preflight.py`, `tests/test_release_handoff.py` |
| UI images carry no text metadata and keep their credit | `tests/test_ui_asset_metadata.py` |
| Test tooling is excluded from the Windows executable and not imported by shipped source | `tests/test_release_build_contract.py` |
| Contacts API behavior | `tests/test_contacts.py` |
| UI contract audit: endpoint, payload, unit and network request ownership rules, exit codes and wrappers (synthetic trees) | `tests/test_ui_contract_audit.py`, `tests/test_ui_contract_containment.py` |
| CI runs the UI contract audit once, before tests, without ignoring failure or uploading the report | `tests/test_ci_ui_audit.py` |
| No plugin routes or startup discovery, including a discoverable test plugin | `tests/test_openapi_hygiene.py` |
| Local filesystem root containment | `tests/test_path_safety.py`, `tests/test_reader_rid_security.py`, `tests/test_organizer_path_safety.py` |
| DB path env handling | `tests/test_db_paths.py` |
