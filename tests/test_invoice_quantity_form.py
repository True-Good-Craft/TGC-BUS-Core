# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The invoice line form must accept and submit any exact stored quantity and unit."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration


REPO_ROOT = Path(__file__).resolve().parents[1]


# Runs the real renderLineForm and saveLine from invoices.js against a minimal DOM.
# `constraintError` applies the HTML rules that would block a number input's form submission.
# Imports from lib/units.js resolve to the real module, and only for the names invoices.js imports.
HARNESS = r"""
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

class TestNode {
  constructor(tagName) {
    this.tagName = tagName;
    this.children = [];
    this.attributes = {};
    this.listeners = {};
    this.dataset = {};
    this.classList = { add() {}, remove() {} };
  }
  append(...children) { this.children.push(...children); }
  setAttribute(name, value) { this.attributes[name] = String(value); }
  getAttribute(name) { return this.attributes[name] ?? null; }
  addEventListener(type, listener) { this.listeners[type] = listener; }
  get value() {
    if (this.tagName === 'select') {
      const chosen = this.children.find((option) => option.selected) ?? this.children[0];
      return chosen?.getAttribute('value') ?? '';
    }
    return this._value ?? this.getAttribute('value') ?? '';
  }
  set value(next) {
    if (this.tagName === 'select') {
      this.children.forEach((option) => { option.selected = option.getAttribute('value') === String(next); });
    } else this._value = String(next);
  }
  all() { return [this, ...this.children.filter((c) => c instanceof TestNode).flatMap((c) => c.all())]; }
  querySelector() { return null; }
}

const named = (form, name) => form.all().find((node) => node.getAttribute('name') === name);

class TestFormData {
  constructor(form) { this.form = form; }
  get(name) {
    const node = named(this.form, name);
    if (!node || node.disabled) return null;
    if (node.getAttribute('type') === 'checkbox') return node.checked ? 'on' : null;
    return node.value;
  }
}

const scaled = (text) => {
  const [whole, fraction = ''] = text.replace('-', '').split('.');
  const units = BigInt(whole || '0') * 10n ** 20n + BigInt(fraction.padEnd(20, '0'));
  return text.startsWith('-') ? -units : units;
};

function constraintError(input) {
  const value = input.value;
  if (value === '') return null;
  if (!/^-?(\d+(\.\d+)?|\.\d+)$/.test(value)) return 'badInput';
  const min = input.getAttribute('min');
  if (min !== null && scaled(value) < scaled(min)) return 'rangeUnderflow';
  const step = input.getAttribute('step');
  if (step === 'any') return null;
  const size = scaled(step !== null && Number(step) > 0 ? step : '1');
  return (scaled(value) - scaled(min ?? '0')) % size === 0n ? null : 'stepMismatch';
}

const sent = [];
const context = {
  assert,
  constraintError,
  named,
  sent,
  write: (text) => process.stdout.write(text),
  FormData: TestFormData,
  document: { createElement: (tag) => new TestNode(tag), querySelector: () => null, body: new TestNode('body') },
  window: {},
  setTimeout: () => {},
  apiGet: async () => [],
  apiPatch: async (url, payload) => { sent.push({ method: 'PATCH', url, payload }); },
  apiPost: async (url, payload) => { sent.push({ method: 'POST', url, payload }); },
};

const original = fs.readFileSync('core/ui/js/cards/invoices.js', 'utf8');
const units = await import('./core/ui/js/lib/units.js');
for (const [, names] of original.matchAll(/^import \{([^}]*)\} from '\.\.\/lib\/units\.js';/gm)) {
  for (const name of names.split(',').map((entry) => entry.trim())) context[name] = units[name];
}

const source = original
  .replace(/^import .*$/gm, '')
  .replace(/^export default .*$/gm, '')
  .replace(/^export /gm, '');
"""


def _run_form(driver: str) -> str:
    script = f"{HARNESS}\nawait vm.runInNewContext(source + {json.dumps(driver)}, context);\n"
    result = subprocess.run(
        ["node", "--input-type=module", "-"],
        input=script,
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


EXACT_QUANTITY_DRIVER = r"""
(async () => {
  const submit = async (form) => {
    const quantity = named(form, 'quantity_decimal');
    assert.equal(constraintError(quantity), null, 'quantity ' + quantity.value + ' is blocked by the form');
    sent.length = 0;
    await form.listeners.submit({ preventDefault() {} });
    assert.equal(sent.length, 1);
    return sent[0];
  };

  // Editing: each stored quantity is prefilled, accepted and submitted unchanged.
  for (const stored of ['0.125', '1.2345', '0.0000125', '0.000000001', '9007199254.740993', '10']) {
    const line = { id: 3, line_type: 'product', description: 'Line', quantity_decimal: stored,
      uom: 'kg', unit_price_cents: 10000, taxable: true, sort_order: 0 };
    state.lineEditId = line.id;
    const form = renderLineForm({ id: 7, status: 'draft', lines: [line] });
    assert.equal(named(form, 'quantity_decimal').value, stored);
    const request = await submit(form);
    assert.equal(request.method, 'PATCH');
    assert.equal(request.url, '/app/invoices/7/lines/3');
    assert.equal(request.payload.quantity_decimal, stored);
  }

  // Adding: a typed fraction is accepted and sent as typed; negatives stay blocked.
  state.lineEditId = null;
  const form = renderLineForm({ id: 7, status: 'draft', lines: [] });
  named(form, 'description').value = 'Typed';
  named(form, 'quantity_decimal').value = '0.0125';
  const request = await submit(form);
  assert.equal(request.method, 'POST');
  assert.equal(request.payload.quantity_decimal, '0.0125');
  named(form, 'quantity_decimal').value = '-0.125';
  assert.equal(constraintError(named(form, 'quantity_decimal')), 'rangeUnderflow');
})();
"""


def test_invoice_line_form_accepts_and_submits_exact_quantities() -> None:
    _run_form(EXACT_QUANTITY_DRIVER)


# Opens each requested line of a real invoice in the editor, applies the edits and saves it.
EDIT_DRIVER = r"""
(async () => {
  const results = [];
  for (const [lineId, changes] of edits) {
    state.lineEditId = lineId;
    const form = renderLineForm(invoice);
    for (const [name, value] of Object.entries(changes)) named(form, name).value = value;
    assert.equal(constraintError(named(form, 'quantity_decimal')), null);
    assert.equal(constraintError(named(form, 'unit_price')), null);
    sent.length = 0;
    await form.listeners.submit({ preventDefault() {} });
    assert.equal(sent.length, 1);
    assert.equal(sent[0].method, 'PATCH');
    const options = named(form, 'uom').children.map((option) => option.getAttribute('value'));
    results.push({ url: sent[0].url, payload: sent[0].payload, options });
  }
  write(JSON.stringify(results));
})();
"""


def _editor_saves(invoice: dict, edits: list[tuple[int, dict[str, str]]]) -> list[dict]:
    data = f"const invoice = {json.dumps(invoice)};\nconst edits = {json.dumps(edits)};\n"
    return json.loads(_run_form(data + EDIT_DRIVER))


def _ok(response) -> dict:
    assert response.status_code in (200, 201), response.text
    return response.json()


def _invoice(client, invoice_id: int) -> dict:
    return _ok(client.get(f"/app/invoices/{invoice_id}"))


def _without_timestamps(line: dict) -> dict:
    return {key: value for key, value in line.items() if key != "updated_at"}


def _totals(invoice: dict) -> tuple[int, int, int]:
    return invoice["subtotal_cents"], invoice["tax_cents"], invoice["total_cents"]


def _job_invoice(client, dimension: str, unit: str, quantity: str, price_cents: int) -> tuple[dict, int, int]:
    contact = _ok(client.post("/app/contacts", json={"name": "Unit Customer"}))
    item = _ok(client.post("/app/items", json={"name": "Unit Stock", "dimension": dimension, "uom": unit}))
    item_id = int((item.get("item") or item)["id"])
    job = _ok(client.post("/app/jobs", json={"title": "Unit Job", "contact_id": contact["id"]}))
    job_line = _ok(client.post(f"/app/jobs/{job['id']}/lines", json={
        "line_type": "product", "description": "Measured stock", "item_id": item_id,
        "quantity_decimal": quantity, "uom": unit, "unit_price_cents": price_cents, "sort_order": 3,
    }))
    invoice = _ok(client.post(f"/app/jobs/{job['id']}/invoice", json={"tax_rate_percent": "13"}))
    return invoice, int(job_line["id"]), item_id


@pytest.mark.parametrize(
    "dimension,unit,quantity,price_cents,totals",
    [
        ("weight", "mg", "250", 29, (7250, 943, 8193)),
        ("area", "mm2", "375", 7, (2625, 341, 2966)),
        ("volume", "m3", "0.125", 12345, (1543, 201, 1744)),
        ("volume", "cm3", "2.5", 199, (498, 65, 563)),
        ("volume", "mm3", "125", 9, (1125, 146, 1271)),
    ],
    ids=["mg", "mm2", "m3", "cm3", "mm3"],
)
def test_job_derived_line_keeps_its_unit_through_the_editor(
    bus_client, dimension, unit, quantity, price_cents, totals
) -> None:
    client = bus_client["client"]
    invoice, job_line_id, item_id = _job_invoice(client, dimension, unit, quantity, price_cents)
    (line,) = invoice["lines"]
    assert (line["quantity_decimal"], line["uom"], line["unit_price_cents"]) == (quantity, unit, price_cents)
    assert (line["job_line_id"], line["item_id"], line["taxable"], line["sort_order"]) == (job_line_id, item_id, True, 3)
    assert (line["line_subtotal_cents"], _totals(invoice)) == (totals[0], totals)

    (save,) = _editor_saves(invoice, [(line["id"], {})])
    _ok(client.patch(save["url"], json=save["payload"]))
    assert save["payload"]["uom"] == unit
    reloaded = _invoice(client, invoice["id"])
    assert _without_timestamps(reloaded["lines"][0]) == _without_timestamps(line)
    assert _totals(reloaded) == totals

    (save,) = _editor_saves(reloaded, [(line["id"], {"quantity_decimal": "2.375", "unit_price": "1.99"})])
    _ok(client.patch(save["url"], json=save["payload"]))
    edited = _invoice(client, invoice["id"])
    assert _without_timestamps(edited["lines"][0]) == {
        **_without_timestamps(line),
        "quantity_decimal": "2.375",
        "unit_price_cents": 199,
        "line_subtotal_cents": 473,
    }
    assert _totals(edited) == (473, 61, 534)


def test_previously_offered_units_and_unitless_line_are_unchanged_by_the_editor(bus_client) -> None:
    client = bus_client["client"]
    contact = _ok(client.post("/app/contacts", json={"name": "Unit Customer"}))
    invoice = _ok(client.post("/app/invoices", json={"contact_id": contact["id"], "tax_rate_percent": "13"}))
    units = ["ea", "hr", "day", "kg", "g", "lb", "m", "cm", "mm", "m2", "cm2", "l", "ml", None]
    for position, unit in enumerate(units):
        _ok(client.post(f"/app/invoices/{invoice['id']}/lines", json={
            "line_type": "service", "description": f"Line {position}", "uom": unit,
            "quantity_decimal": "1.5" if unit else None, "unit_price_cents": 200, "sort_order": position,
        }))
    before = _invoice(client, invoice["id"])
    assert _totals(before) == (3900, 507, 4407)

    saves = _editor_saves(before, [(line["id"], {}) for line in before["lines"]])
    for save in saves:
        _ok(client.patch(save["url"], json=save["payload"]))
    after = _invoice(client, invoice["id"])

    assert [save["payload"]["uom"] for save in saves] == units
    assert [_without_timestamps(line) for line in after["lines"]] == [
        _without_timestamps(line) for line in before["lines"]
    ]
    assert _totals(after) == (3900, 507, 4407)
    assert saves[0]["options"] == [
        "", "ea", "hr", "day", "kg", "g", "mg", "lb", "m", "cm", "mm",
        "m2", "cm2", "mm2", "l", "ml", "m3", "cm3", "mm3",
    ]


def test_copied_unit_without_quantity_is_not_silently_erased(bus_client) -> None:
    client = bus_client["client"]
    invoice, _, _ = _job_invoice(client, "weight", "mg", None, 7)
    (line,) = invoice["lines"]
    assert (line["quantity_decimal"], line["uom"]) == (None, "mg")
    before = _invoice(client, invoice["id"])["lines"]

    unchanged, completed = _editor_saves(invoice, [(line["id"], {}), (line["id"], {"quantity_decimal": "5"})])
    refused = client.patch(unchanged["url"], json=unchanged["payload"])
    assert (refused.status_code, refused.json()["detail"]["message"]) == (400, "uom_requires_quantity_decimal")
    assert _invoice(client, invoice["id"])["lines"] == before

    saved = _ok(client.patch(completed["url"], json=completed["payload"]))
    assert (saved["quantity_decimal"], saved["uom"], saved["line_subtotal_cents"]) == ("5", "mg", 35)


def test_editor_save_still_requires_a_unit_and_a_draft_invoice(bus_client) -> None:
    client = bus_client["client"]
    invoice, _, _ = _job_invoice(client, "area", "mm2", "375", 7)
    line_id = invoice["lines"][0]["id"]
    before = _invoice(client, invoice["id"])["lines"]

    no_unit, unchanged = _editor_saves(invoice, [(line_id, {"uom": ""}), (line_id, {"quantity_decimal": "400"})])
    refused = client.patch(no_unit["url"], json=no_unit["payload"])
    assert (refused.status_code, refused.json()["detail"]["message"]) == (400, "uom_required")

    for action, code in (("issue", "invoice_edit_forbidden_after_issue"),
                         ("mark-paid", "invoice_edit_forbidden_after_paid")):
        _ok(client.post(f"/app/invoices/{invoice['id']}/{action}", json={}))
        refused = client.patch(unchanged["url"], json=unchanged["payload"])
        assert (refused.status_code, refused.json()["detail"]["message"]) == (400, code)
    assert _invoice(client, invoice["id"])["lines"] == before
