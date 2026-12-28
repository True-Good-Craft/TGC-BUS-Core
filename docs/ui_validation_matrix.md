# BUS Core Known Limits

These notes cover BUS Core 1.4.4. We reviewed the code and tested selected workflows with sample data. A full screen-by-screen review is still pending.

**Record each sale once.** If you use an invoice, record the payment with **Mark Paid**. When the goods leave inventory, use **Stock Out → Other** for those goods. **Stock Out → Sold** records a separate sale, so using it with **Mark Paid** counts the same sale twice.

## Using BUS Core

- **This computer only.** BUS Core opens in a browser on the computer that runs it. Phones and other computers on your network cannot reach it.
- **Canadian dollars only.** Amounts are shown in CAD. There is no currency setting.
- **Not accounting software.** It does not replace bookkeeping, bank reconciliation, payroll or tax filing. See the [Finance Guide](https://github.com/true-good-craft/tgc-bus-core/wiki/Finance-Guide).

## Sign-in

- **No sign-in until you create an owner.** Before then, anyone using this computer can open BUS Core.
- **No password reset by email.** Use a recovery code from "Forgot password?", or have another account that manages users reset your password on the Security page. Keep your recovery codes somewhere safe: they are shown once, and you can make a new set on the Security page while signed in. Five wrong recovery attempts pause recovery for 15 minutes.

## Jobs

- **Jobs do not move stock or money.** Marking a job or line as done, produced or delivered only records status. Record production in Manufacturing, stock leaving in Inventory, and payment in Invoices.
- **Saved line quantities are not shown.** The Jobs screen does not display a line's quantity, and the quantity box is empty when you edit it. Leaving it empty keeps the saved quantity. To check quantities, put them in the description or look at the draft invoice.
- **Job value ignores quantity.** The value shown on a job and "Active value" on Home add up unit prices, including prices on cancelled lines. Before issuing an invoice, check which lines belong on it and compare each line total with the quantity multiplied by the unit price.
- **Jobs cannot be deleted.** Set the status to Cancelled.

## Invoices

- **A price without a quantity counts as zero.** This includes lines copied from a job. Enter both a quantity and a unit for every priced line. For a single flat fee, use a quantity of **1**. Check the draft total before issuing.
- **Mark Paid leaves stock unchanged.** Finance shows no cost of goods for invoiced items. Record stock leaving separately as described above.
- **No partial payments.** Mark Paid records the whole total as one sale. A paid invoice cannot be edited or voided, so check it first.
- **One tax rate per invoice.** Each line is either taxable at that rate or not taxed.
- **No email sending.** Print opens a page you can print or save as PDF from your browser.

## Inventory and records

- **Stock Out "Sold" works only for counted items (each).** For items measured by weight, volume, length or area, bill them on an invoice and remove the stock with reason **Other**.
- **Deleting does not check jobs or invoices.** You can delete a contact, item or recipe that a job or invoice still refers to. Deleting a contact stops its invoices from printing. Keep any record you have used on a job or invoice.
- **Earlier quantity rounding is not corrected.** Up to internal revision 1.4.4.64, quantities were read back rounded to two decimals, for example 0.125 kg as 0.12. Reading did not change saved figures, but a recipe saved again could keep the rounded figure, and later production runs then used it. An invoice made from a job could keep it too. Check recipes and job invoices that use more than two decimals in g, kg, m, m2, ml, cm3, l, m3 or each, and the stock of anything made from an affected recipe.

## Home screen

- **"Telemetry: Off" on Home is fixed text.** It does not reflect your choice. See Settings, under Privacy & telemetry, for the real setting.

## Backups

- **Backups stay on the same computer** unless you copy them elsewhere. On Windows they are in `%LOCALAPPDATA%\BUSCore\exports`.
- **A forgotten backup password cannot be recovered.**
- **A backup holds the database only.** App settings and journal files are not inside it. Restoring archives the current journals and starts empty ones.
- **The restore preview does not list every record type.** For example, it shows no job or invoice counts, although they are in the backup.

More on protecting your records: [Data Safety](DATA_LIFECYCLE.md).

---

# Manual validation worksheet (for maintainers)

This worksheet is for human execution after backend/UI deployment. Users do not need it.
Do not mark a step pass unless network payload + UI behavior are both verified.

## Preconditions

- [ ] App is running and accessible.
- [ ] Browser devtools Network tab open and preserved logs enabled.
- [ ] Logged in with a user role that can perform inventory/manufacturing/finance actions.
- [ ] Test data available: at least one inventory item and one recipe.

---

## Inventory Validation

| Area | Steps | Expected Endpoint | Expected Payload Contract | Result | Notes |
|---|---|---|---|---|---|
| Create Item | Create a new count item from Inventory card. | `/app/items` | Item payload only; no qty legacy mutation keys. | ☐ Pass ☐ Fail | |
| Opening Batch (Add Item flow) | Enable opening batch, enter quantity + unit + cost, save. | `/app/stock/in` | `quantity_decimal` is string; `uom` present; no `qty`/`qty_base`/`quantity_int`. | ☐ Pass ☐ Fail | |
| Opening Batch cost-unit mismatch | Intentionally set different cost unit and item unit (if UI allows). | N/A or blocked | UI should block with validation error; no mutation call sent. | ☐ Pass ☐ Fail | |
| Stock In modal | Open existing item → Add Batch. Submit. | `/app/stock/in` | `item_id`, `quantity_decimal` (string), `uom`; no base conversions. | ☐ Pass ☐ Fail | |
| Stock Out (sold) | Execute stock-out with reason `sold` and price. | `/app/stock/out` | `quantity_decimal` string + `uom`; optional `sell_unit_price_cents`; no `qty`. | ☐ Pass ☐ Fail | |
| Stock Out (loss/theft/other) | Execute non-sold stock-out. | `/app/stock/out` | `quantity_decimal` string + `uom`; reason set; no `qty`. | ☐ Pass ☐ Fail | |
| Refund | Run refund flow from inventory UI. | `/app/finance/refund` | Document observed payload; check for base-unit semantics leakage (do not fix in this pass). | ☐ Pass ☐ Fail | |
| Edit Item | Edit metadata and save. | `/app/items/:id` | No unintended quantity mutation fields introduced. | ☐ Pass ☐ Fail | |

---

## Manufacturing Validation

| Area | Steps | Expected Endpoint | Expected Payload Contract | Result | Notes |
|---|---|---|---|---|---|
| Run recipe success | Select active recipe and click Run Production. | `/app/manufacture` | `recipe_id`, `quantity_decimal` (string), `uom`; no `output_qty`. | ☐ Pass ☐ Fail | |
| Run recipe shortage | Run with insufficient stock. | `/app/manufacture` | Structured shortage error surfaced in UI. | ☐ Pass ☐ Fail | |
| Ad-hoc manufacturing (if exposed) | Trigger ad-hoc flow (if present). | `/app/manufacture` | Output and component quantities use `quantity_decimal` + `uom`. | ☐ Pass ☐ Fail | |
| Recent runs list | Open manufacturing history panel. | Read-only history endpoint(s) | Entries render without base-int leakage in labels. | ☐ Pass ☐ Fail | |

---

## Finance Validation

| Area | Steps | Expected Behavior | Result | Notes |
|---|---|---|---|---|
| Profit report totals | Open finance/profit panel and compare revenue/COGS/margin with known test set. | Values render and update consistently. | ☐ Pass ☐ Fail | |
| Date filtering | Apply range/window filters and verify the summary and transaction list agree. | Correct filtered totals and stable UI state. | ☐ Pass ☐ Fail | |
| Regression spot-check | Navigate Inventory → Manufacturing → Finance repeatedly. | No stale state bleed or stale totals. | ☐ Pass ☐ Fail | |

---

## Ledger Validation

| Area | Steps | Expected Behavior | Result | Notes |
|---|---|---|---|---|
| Ledger history quantity display | Open ledger/history views used by UI. | Human-readable quantity format shown; no exposed base-int UX leakage. | ☐ Pass ☐ Fail | |
| Item-specific history | Filter by item where applicable. | Results align with recent stock in/out/manufacture activity. | ☐ Pass ☐ Fail | |

---

## Sign-in Validation

| Area | Steps | Expected Endpoint | Expected Behavior | Result | Notes |
|---|---|---|---|---|---|
| Create owner | On an unclaimed test install, create the first owner account. | `/auth/setup-owner` | Recovery codes are shown once; continuing opens the app signed in. | ☐ Pass ☐ Fail | |
| Sign in | Sign out, try a wrong password, then the right one. | `/auth/login` | Wrong password is refused with a clear message; right password opens the app. | ☐ Pass ☐ Fail | |
| Recover account | Use "Forgot password?" with one recovery code. | `/auth/recover` | Password changes, the code cannot be reused, and you sign in again. | ☐ Pass ☐ Fail | |

---

## Jobs Validation

| Area | Steps | Expected Endpoint | Expected Behavior | Result | Notes |
|---|---|---|---|---|---|
| Create job and lines | Create a job, add a product line with quantity and price. | `/app/jobs`, `/app/jobs/:id/lines` | Quantity is sent as `quantity_decimal` + `uom`. | ☐ Pass ☐ Fail | |
| Change status | Move the job through statuses. | `/app/jobs/:id/status` | Status updates; stock and finance are unchanged. | ☐ Pass ☐ Fail | |
| Invoice a job | Use "Create Invoice" on a job with a contact. | `/app/jobs/:id/invoice` | A draft invoice opens; pressing again opens the same invoice. | ☐ Pass ☐ Fail | |

---

## Invoice Validation

| Area | Steps | Expected Endpoint | Expected Behavior | Result | Notes |
|---|---|---|---|---|---|
| Draft and issue | Create a draft, add a line, issue it. | `/app/invoices`, `/app/invoices/:id/issue` | Issued invoice is read-only. | ☐ Pass ☐ Fail | |
| Print | Press Print. | `/app/invoices/:id/print` | A printable page opens with the same totals. | ☐ Pass ☐ Fail | |
| Mark paid | Mark an issued invoice paid. | `/app/invoices/:id/mark-paid` | One sale for the invoice total appears in Finance; stock is unchanged. | ☐ Pass ☐ Fail | |
| Void | Void an issued, unpaid invoice. | `/app/invoices/:id/void` | Invoice is kept as void and cannot be paid. | ☐ Pass ☐ Fail | |

---

## Error Surface Audit

- [ ] Trigger validation error (empty quantity / invalid input) and verify clear, non-crashing message.
- [ ] Trigger backend structured error (e.g., shortage) and verify UI shows details without stack traces.
- [ ] Confirm no uncaught exceptions in browser console during inventory/manufacturing workflows.
- [ ] Confirm failed requests preserve form context (no forced route jumps).

## UI State Leakage Stress Navigation

Repeat 3–5 times:
1. Inventory → open modal → cancel.
2. Manufacturing → select recipe → do not run.
3. Finance → apply filter.
4. Return to Inventory and perform stock-out.

Checklist:
- [ ] No duplicate event handlers (single submit per click).
- [ ] No stale modal state reused incorrectly.
- [ ] No cross-card data contamination.
- [ ] No routing/lifecycle breakage observed.

---

## Sign-off

- Tester:
- Date:
- Environment:
- Commit SHA tested:
- Overall outcome: ☐ Pass ☐ Fail
- Follow-up issues:
