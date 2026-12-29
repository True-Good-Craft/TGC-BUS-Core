# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Recipe and invoice validation rejections must show actionable feedback, not 'bad_request'."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration

REPO_ROOT = Path(__file__).resolve().parents[1]


def _ok(response):
    assert response.status_code in (200, 201), response.text
    return response.json()


def _capture_error(response) -> dict:
    assert response.status_code >= 400, f"Expected error response, got {response.status_code}: {response.text}"
    try:
        body = response.json()
    except Exception:
        body = response.text
    return {"status": response.status_code, "body": body, "statusText": response.reason_phrase or ""}


def _run_node(script: str, payload: dict) -> dict:
    result = subprocess.run(
        ["node", "--input-type=module", "--eval", script],
        input=json.dumps(payload),
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert result.returncode == 0, f"Node harness failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    return json.loads(result.stdout)


RECIPE_HARNESS = r"""
import fs from 'node:fs';
import vm from 'node:vm';

const input = JSON.parse(fs.readFileSync(0, 'utf8'));

class TestNode {
  constructor(tag) {
    Object.assign(this, { tagName: tag, children: [], attributes: {}, listeners: {}, dataset: {}, _text: '' });
    this.classList = {
      add: (...names) => { this.className = [this.className, ...names].join(' ').trim(); },
      remove: (...names) => {
        const drop = new Set(names);
        this.className = this.className.split(/\s+/).filter((c) => c && !drop.has(c)).join(' ');
      },
    };
  }
  get className() { return this.attributes.class ?? ''; }
  set className(next) { this.attributes.class = String(next); }
  setAttribute(name, value) { this.attributes[name] = String(value); }
  getAttribute(name) { return this.attributes[name] ?? null; }
  append(...children) {
    for (const child of children) {
      this.children.push(child);
      if (this.tagName === 'select' && child.attributes?.selected !== undefined) this._selected = child;
    }
  }
  get lastChild() { return this.children[this.children.length - 1]; }
  set innerHTML(_) { this.children = []; this._text = ''; this._selected = undefined; }
  get textContent() {
    return this._text + this.children.map((c) => (c instanceof TestNode ? c.textContent : c)).join('');
  }
  set textContent(next) { this.children = []; this._text = String(next); }
  get selectedOption() {
    if (this._selected === null) return undefined;
    if (this.children.includes(this._selected)) return this._selected;
    return this.children.find((option) => option.attributes?.disabled === undefined);
  }
  get value() {
    if (this.tagName === 'select') return this.selectedOption?.attributes?.value ?? '';
    if (this.tagName === 'textarea') return this._value ?? '';
    return this._value ?? this.attributes.value ?? '';
  }
  set value(next) {
    if (this.tagName === 'select') {
      this._selected = this.children.find((option) => option.attributes?.value === String(next)) ?? null;
    } else this._value = String(next);
  }
  addEventListener(type, listener) { this.listeners[type] = listener; }
  all(test) {
    return this.children.filter((c) => c instanceof TestNode)
      .flatMap((c) => [...(test(c) ? [c] : []), ...c.all(test)]);
  }
  byClass(name) { return this.all((n) => n.className.split(/\s+/).includes(name)); }
  byTag(tag) { return this.all((n) => n.tagName === tag); }
}

// Extract real buildError from api.js so error objects match live browser runtime exactly.
const apiSrc = fs.readFileSync('core/ui/js/api.js', 'utf8')
  .replace(/^import .*$/gm, '')
  .replace(/^export \{[^}]*\};?$/gm, '')
  .replace(/^export /gm, '');
const apiCtx = { Headers, fetch: async () => { throw new Error('unused'); } };
vm.runInNewContext(apiSrc + '\nthis._buildError = buildError;', apiCtx);
const buildError = apiCtx._buildError;

const container = new TestNode('div');
const server = input.server;
const putErrors = [...(input.putErrors || [])];

const context = {
  window: { location: { hash: '' } },
  document: { createElement: (tag) => new TestNode(tag), querySelector: () => container },
  alert: () => {},
  confirm: () => true,
  ensureToken: async () => {},
  apiGet: async (url) => JSON.parse(JSON.stringify(server[url])),
  apiPost: async (url, payload) => {
    if (input.postError) {
      throw buildError(input.postError.status, input.postError.body, input.postError.statusText);
    }
    return JSON.parse(JSON.stringify({ id: 99, ...payload }));
  },
  apiPut: async (url, payload) => {
    if (putErrors.length) {
      const err = putErrors.shift();
      throw buildError(err.status, err.body, err.statusText);
    }
    server[url] = { ...server[url], ...payload };
    return JSON.parse(JSON.stringify(server[url]));
  },
  apiDelete: async () => ({ ok: true }),
  settle: () => new Promise((resolve) => setImmediate(resolve)),
  buildError,
  input,
  container,
  write: (v) => process.stdout.write(JSON.stringify(v)),
};

const source = ['core/ui/js/api/recipes.js', 'core/ui/js/cards/recipes.js']
  .map((p) => fs.readFileSync(p, 'utf8').replace(/^import .*$/gm, '').replace(/^export /gm, ''))
  .join('\n');

const driver = `
(async () => {
  await mountRecipes();
  const row = container.byClass('recipe-row')[0];
  void row.onclick();
  await settle();

  const panel = () => container.byClass('recipes-editor-panel')[0];
  const inputs = () => panel().byTag('input');
  const statusEl = () => panel().byClass('recipes-status')[0];

  // Attempt saving with a tiny output quantity (0.0004 ea -> API rejects with 400).
  const [, outQtyInput] = inputs();
  outQtyInput.value = '0.0004';
  outQtyInput.listeners.input();
  void panel().byClass('recipes-save-btn')[0].onclick();
  await settle();

  const rejectedStatus = statusEl().textContent;
  const rejectedTone = statusEl().dataset.tone;
  const preservedQty = inputs()[1].value;
  const preservedName = inputs()[0].value;

  // Correct quantity to a valid value and save again.
  inputs()[1].value = '2';
  inputs()[1].listeners.input();
  void panel().byClass('recipes-save-btn')[0].onclick();
  await settle();
  const savedStatus = statusEl().textContent;
  const savedTone = statusEl().dataset.tone;

  // Format each real API error envelope directly via formatRecipeError.
  const formatted = {};
  for (const [key, spec] of Object.entries(input.directErrors || {})) {
    const err = spec.rawType === 'network'
      ? new TypeError('Failed to fetch')
      : spec.rawType === 'null'
        ? null
        : buildError(spec.status, spec.body, spec.statusText);
    formatted[key] = formatRecipeError(err);
  }

  write({ rejectedStatus, rejectedTone, preservedQty, preservedName, savedStatus, savedTone, formatted });
})();
`;

await vm.runInNewContext(source + driver, context);
"""


INVOICE_HARNESS = r"""
import fs from 'node:fs';
import vm from 'node:vm';

const input = JSON.parse(fs.readFileSync(0, 'utf8'));

class TestNode {
  constructor(tagName) {
    this.tagName = tagName;
    this.children = [];
    this.attributes = {};
    this.listeners = {};
    this.dataset = {};
    this._text = '';
    this._classes = new Set();
    this.classList = {
      add: (...names) => names.forEach((n) => this._classes.add(n)),
      remove: (...names) => names.forEach((n) => this._classes.delete(n)),
      contains: (n) => this._classes.has(n),
    };
  }
  get className() { return Array.from(this._classes).join(' '); }
  set className(val) { this._classes = new Set(String(val || '').split(/\s+/).filter(Boolean)); }
  get textContent() { return this._text; }
  set textContent(val) { this._text = String(val); }
  append(...children) { this.children.push(...children); }
  appendChild(child) { this.children.push(child); return child; }
  remove() {}
  replaceChildren(...children) { this.children = [...children]; }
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
  querySelector(selector) {
    if (selector.includes('error')) {
      return this.all().find((n) => String(n.getAttribute('data-role') || '').endsWith('error')) || null;
    }
    return null;
  }
  querySelectorAll() { return []; }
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

const apiSrc = fs.readFileSync('core/ui/js/api.js', 'utf8')
  .replace(/^import .*$/gm, '')
  .replace(/^export \{[^}]*\};?$/gm, '')
  .replace(/^export /gm, '');
const apiCtx = { Headers, fetch: async () => { throw new Error('unused'); } };
vm.runInNewContext(apiSrc + '\nthis._buildError = buildError;', apiCtx);
const buildError = apiCtx._buildError;

const postQueue = [...(input.postQueue || [])];
const patchQueue = [...(input.patchQueue || [])];

const context = {
  named,
  input,
  buildError,
  write: (v) => process.stdout.write(JSON.stringify(v)),
  FormData: TestFormData,
  document: {
    createElement: (tag) => new TestNode(tag),
    querySelector: () => null,
    body: new TestNode('body'),
  },
  window: {},
  setTimeout: () => {},
  apiGet: async (url) => (url.includes('/lines') ? [] : input.invoice),
  apiPost: async () => {
    const next = postQueue.shift();
    if (next && next.error) {
      throw buildError(next.error.status, next.error.body, next.error.statusText);
    }
    return { id: 101 };
  },
  apiPatch: async () => {
    const next = patchQueue.shift();
    if (next && next.error) {
      throw buildError(next.error.status, next.error.body, next.error.statusText);
    }
    return { id: 101 };
  },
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

const driver = `
(async () => {
  // 1. Add line: quantity set without unit -> API 400 uom_required.
  state.lineEditId = null;
  const addForm = renderLineForm(input.invoice);
  named(addForm, 'description').value = 'Custom Bracket';
  named(addForm, 'quantity_decimal').value = '2';
  named(addForm, 'uom').value = '';
  await addForm.listeners.submit({ preventDefault() {} });
  const addBanner = addForm.querySelector('[data-role$="error"]');
  const addError = {
    text: addBanner.textContent,
    hidden: addBanner.classList.contains('hidden'),
    preservedDescription: named(addForm, 'description').value,
    preservedQty: named(addForm, 'quantity_decimal').value,
  };

  // 2. Edit line: unit set without quantity -> API 400 uom_requires_quantity_decimal.
  state.lineEditId = input.invoice.lines[0].id;
  const editForm = renderLineForm(input.invoice);
  named(editForm, 'quantity_decimal').value = '';
  named(editForm, 'uom').value = 'mg';
  await editForm.listeners.submit({ preventDefault() {} });
  const editBanner = editForm.querySelector('[data-role$="error"]');
  const editError = {
    text: editBanner.textContent,
    hidden: editBanner.classList.contains('hidden'),
    preservedUom: named(editForm, 'uom').value,
  };

  // 3. Valid add line submission continues to work cleanly.
  state.lineEditId = null;
  const validForm = renderLineForm(input.invoice);
  named(validForm, 'description').value = 'Design work';
  named(validForm, 'quantity_decimal').value = '2.5';
  named(validForm, 'uom').value = 'hr';
  named(validForm, 'unit_price').value = '10.00';
  await validForm.listeners.submit({ preventDefault() {} });
  const validBanner = validForm.querySelector('[data-role$="error"]');
  const validResult = {
    text: validBanner.textContent,
    hidden: validBanner.classList.contains('hidden'),
  };

  // 4. Direct safeError formatting of real API responses and fallback cases.
  const formatted = {};
  for (const [key, spec] of Object.entries(input.directErrors || {})) {
    const err = spec.rawType === 'network'
      ? new TypeError('Failed to fetch')
      : spec.rawType === 'null'
        ? null
        : buildError(spec.status, spec.body, spec.statusText);
    formatted[key] = safeError(err, spec.fallback || 'Unable to save line.');
  }

  write({ addError, editError, validResult, formatted });
})();
`;

await vm.runInNewContext(source + driver, context);
"""


def _seed_recipe(client) -> tuple[dict, int]:
    out_item = _ok(client.post("/app/items", json={"name": "Widget", "dimension": "count", "uom": "ea", "is_product": True}))
    out_id = int((out_item.get("item") or out_item)["id"])
    comp_item = _ok(client.post("/app/items", json={"name": "Resin", "dimension": "weight", "uom": "g"}))
    comp_id = int((comp_item.get("item") or comp_item)["id"])
    recipe = _ok(
        client.post(
            "/app/recipes",
            json={
                "name": "Widget Recipe",
                "output_item_id": out_id,
                "quantity_decimal": "1",
                "uom": "ea",
                "items": [{"item_id": comp_id, "quantity_decimal": "5", "uom": "g", "sort": 0}],
            },
        )
    )
    rid = int(recipe["id"])
    server = {
        "/app/items": _ok(client.get("/app/items")),
        "/app/items?include_archived=true": _ok(client.get("/app/items?include_archived=true")),
        "/app/recipes": _ok(client.get("/app/recipes")),
        f"/app/recipes/{rid}": _ok(client.get(f"/app/recipes/{rid}")),
    }
    return server, rid


def test_recipe_editor_reports_real_api_validation_errors(bus_client) -> None:
    client = bus_client["client"]
    server, rid = _seed_recipe(client)

    # Capture real production-mode API error responses (BUS_DEV != 1).
    tiny_output_err = _capture_error(client.put(f"/app/recipes/{rid}", json={"quantity_decimal": "0.0004", "uom": "ea"}))
    zero_output_err = _capture_error(client.put(f"/app/recipes/{rid}", json={"quantity_decimal": "0", "uom": "ea"}))
    missing_qty_err = _capture_error(client.put(f"/app/recipes/{rid}", json={"uom": "ea"}))
    wrong_uom_err = _capture_error(client.put(f"/app/recipes/{rid}", json={"quantity_decimal": "1", "uom": "kg"}))
    bad_qty_err = _capture_error(client.put(f"/app/recipes/{rid}", json={"quantity_decimal": "abc", "uom": "ea"}))

    # Confirm the API still emits the normalized production envelope with detail.error == "bad_request".
    assert tiny_output_err["body"]["detail"]["error"] == "bad_request"
    assert tiny_output_err["body"]["detail"]["message"] == "quantity_decimal must be > 0"

    result = _run_node(
        RECIPE_HARNESS,
        {
            "server": server,
            "putErrors": [tiny_output_err],
            "directErrors": {
                "tiny_output": tiny_output_err,
                "zero_output": zero_output_err,
                "missing_qty": missing_qty_err,
                "wrong_uom": wrong_uom_err,
                "bad_qty": bad_qty_err,
                "dev_string_detail": {"status": 400, "body": {"detail": "quantity_decimal must be > 0"}, "statusText": "Bad Request"},
            },
        },
    )

    # Rejected editor save must show actionable feedback, never "bad_request", and keep form values.
    assert result["rejectedTone"] == "error"
    assert "bad_request" not in result["rejectedStatus"].lower()
    assert "bad request" not in result["rejectedStatus"].lower()
    assert "greater than zero" in result["rejectedStatus"].lower()
    assert result["preservedQty"] == "0.0004"
    assert result["preservedName"] == "Widget Recipe"

    # Subsequent valid save continues to work.
    assert result["savedStatus"] == "Saved"
    assert result["savedTone"] == "success"

    # Every API validation rejection maps to a clear, actionable message.
    fmt = result["formatted"]
    for key, msg in fmt.items():
        assert "bad_request" not in msg.lower(), f"{key} leaked bad_request: {msg!r}"
        assert "bad request" not in msg.lower(), f"{key} leaked bad request: {msg!r}"
    assert "greater than zero" in fmt["zero_output"].lower()
    assert "quantity" in fmt["missing_qty"].lower() and "unit" in fmt["missing_qty"].lower()
    assert "unit" in fmt["wrong_uom"].lower()
    assert "quantity" in fmt["bad_qty"].lower()
    assert "greater than zero" in fmt["dev_string_detail"].lower()


def test_invoice_line_form_reports_real_api_validation_errors(bus_client) -> None:
    client = bus_client["client"]
    contact = _ok(client.post("/app/contacts", json={"name": "Billing Client"}))
    invoice = _ok(client.post("/app/invoices", json={"contact_id": contact["id"], "tax_rate_percent": "13"}))
    line = _ok(
        client.post(
            f"/app/invoices/{invoice['id']}/lines",
            json={
                "line_type": "product",
                "description": "Measured Stock",
                "quantity_decimal": "10",
                "uom": "mg",
                "unit_price_cents": 500,
                "taxable": True,
            },
        )
    )
    invoice_detail = _ok(client.get(f"/app/invoices/{invoice['id']}"))

    # Capture real production-mode API validation rejections.
    uom_required_err = _capture_error(
        client.post(
            f"/app/invoices/{invoice['id']}/lines",
            json={"line_type": "service", "description": "Custom Bracket", "quantity_decimal": "2", "uom": None},
        )
    )
    uom_without_qty_err = _capture_error(
        client.patch(
            f"/app/invoices/{invoice['id']}/lines/{line['id']}",
            json={"quantity_decimal": None, "uom": "mg"},
        )
    )
    negative_qty_err = _capture_error(
        client.post(
            f"/app/invoices/{invoice['id']}/lines",
            json={"line_type": "service", "description": "Bad Qty", "quantity_decimal": "-1", "uom": "ea"},
        )
    )
    negative_price_err = _capture_error(
        client.post(
            f"/app/invoices/{invoice['id']}/lines",
            json={"line_type": "service", "description": "Bad Price", "unit_price_cents": -100},
        )
    )
    empty_inv = _ok(client.post("/app/invoices", json={"contact_id": contact["id"]}))
    issue_empty_err = _capture_error(client.post(f"/app/invoices/{empty_inv['id']}/issue", json={}))

    # Confirm the API emits the normalized production envelope with detail.error == "bad_request".
    assert uom_required_err["body"]["detail"] == {"error": "bad_request", "message": "uom_required"}
    assert uom_without_qty_err["body"]["detail"] == {"error": "bad_request", "message": "uom_requires_quantity_decimal"}

    result = _run_node(
        INVOICE_HARNESS,
        {
            "invoice": invoice_detail,
            "postQueue": [{"error": uom_required_err}, {}],
            "patchQueue": [{"error": uom_without_qty_err}],
            "directErrors": {
                "negative_qty": negative_qty_err,
                "negative_price": negative_price_err,
                "issue_empty": issue_empty_err,
                "dev_string_detail": {"status": 400, "body": {"detail": "uom_required"}, "statusText": "Bad Request"},
            },
        },
    )

    # Quantity without unit -> actionable message, form values preserved.
    assert result["addError"]["hidden"] is False
    assert result["addError"]["text"] == "Choose a unit when quantity is set."
    assert result["addError"]["preservedDescription"] == "Custom Bracket"
    assert result["addError"]["preservedQty"] == "2"

    # Unit without quantity -> actionable message, form value preserved.
    assert result["editError"]["hidden"] is False
    assert result["editError"]["text"] == "Clear the unit or enter a quantity."
    assert result["editError"]["preservedUom"] == "mg"

    # Valid submission succeeds cleanly.
    assert result["validResult"]["hidden"] is True
    assert result["validResult"]["text"] == ""

    # Other API validation rejections map cleanly without "bad request".
    fmt = result["formatted"]
    assert fmt["negative_qty"] == "Enter a valid quantity."
    assert fmt["negative_price"] == "Enter a valid non-negative unit price."
    assert fmt["issue_empty"] == "Add at least one line before issuing the invoice."
    assert fmt["dev_string_detail"] == "Choose a unit when quantity is set."


def test_unexpected_and_unavailable_error_responses_use_safe_fallback(bus_client) -> None:
    client = bus_client["client"]
    server, rid = _seed_recipe(client)
    contact = _ok(client.post("/app/contacts", json={"name": "Fallback Client"}))
    invoice = _ok(client.post("/app/invoices", json={"contact_id": contact["id"]}))
    invoice_detail = _ok(client.get(f"/app/invoices/{invoice['id']}"))

    # Real FastAPI RequestValidationError in prod mode (missing required body field on invoice line).
    validation_err = _capture_error(client.post(f"/app/invoices/{invoice['id']}/lines", json={}))
    assert validation_err["body"]["detail"]["error"] == "validation_error"

    common_cases = {
        "internal_500": {"status": 500, "body": {"detail": {"error": "internal_error", "message": None}}, "statusText": "Internal Server Error"},
        "bare_bad_request": {"status": 400, "body": {"detail": {"error": "bad_request", "message": None}}, "statusText": "Bad Request"},
        "validation_err": validation_err,
        "html_502": {"status": 502, "body": "<html><body>502 Bad Gateway</body></html>", "statusText": "Bad Gateway"},
        "network_err": {"rawType": "network"},
        "null_err": {"rawType": "null"},
        "writes_disabled": {"status": 403, "body": {"detail": {"error": "writes_disabled", "message": None}}, "statusText": "Forbidden"},
        "auth_required": {"status": 401, "body": {"detail": {"error": "auth_required", "message": None}}, "statusText": "Unauthorized"},
    }

    recipe_res = _run_node(RECIPE_HARNESS, {"server": server, "putErrors": [], "directErrors": common_cases})
    invoice_res = _run_node(
        INVOICE_HARNESS,
        {
            "invoice": {**invoice_detail, "lines": [{"id": 1, "line_type": "service", "description": "x", "quantity_decimal": "1", "uom": "ea", "unit_price_cents": 100, "taxable": True, "sort_order": 0}]},
            "postQueue": [{}, {}],
            "patchQueue": [{}],
            "directErrors": common_cases,
        },
    )

    for surface, formatted in (("recipes", recipe_res["formatted"]), ("invoices", invoice_res["formatted"])):
        for key in ("internal_500", "bare_bad_request", "html_502", "network_err", "null_err"):
            msg = formatted[key]
            assert msg, f"{surface}.{key} returned empty message"
            for forbidden in ("bad_request", "bad request", "internal_error", "internal error", "[object object]", "<html", "failed to fetch"):
                assert forbidden not in msg.lower(), f"{surface}.{key} leaked {forbidden!r}: {msg!r}"
        assert "validation_error" not in formatted["validation_err"].lower()
        assert "validation error" not in formatted["validation_err"].lower()
        assert "writes are disabled" in formatted["writes_disabled"].lower()
        assert "sign in" in formatted["auth_required"].lower()
