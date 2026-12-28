# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The invoice line form must accept and submit any exact stored quantity."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration


REPO_ROOT = Path(__file__).resolve().parents[1]


# Runs the real renderLineForm and saveLine from invoices.js against a minimal DOM.
# `constraintError` applies the HTML rules that would block a number input's form submission.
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
  set value(next) { this._value = String(next); }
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
  FormData: TestFormData,
  document: { createElement: (tag) => new TestNode(tag), querySelector: () => null, body: new TestNode('body') },
  window: {},
  setTimeout: () => {},
  apiGet: async () => [],
  apiPatch: async (url, payload) => { sent.push({ method: 'PATCH', url, payload }); },
  apiPost: async (url, payload) => { sent.push({ method: 'POST', url, payload }); },
};

const source = fs.readFileSync('core/ui/js/cards/invoices.js', 'utf8')
  .replace(/^import .*$/gm, '')
  .replace(/^export default .*$/gm, '')
  .replace(/^export /gm, '');

const driver = `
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
`;

await vm.runInNewContext(source + driver, context);
"""


def test_invoice_line_form_accepts_and_submits_exact_quantities() -> None:
    result = subprocess.run(
        ["node", "--input-type=module", "-"],
        input=HARNESS,
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
