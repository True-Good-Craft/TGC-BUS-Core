# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The recipe editor must never show, or save, less than the stored recipe."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from sqlalchemy import select, update

pytestmark = pytest.mark.integration


REPO_ROOT = Path(__file__).resolve().parents[1]


# Runs the real recipes.js and api/recipes.js against a minimal DOM. `server` maps each URL to the
# response recorded from the real API (a create reply
# is stored under `POST <url>`). A request listed in `holds` waits until the driver answers it.
HARNESS = r"""
import fs from 'node:fs';
import vm from 'node:vm';

class TestNode {
  constructor(tag) {
    Object.assign(this, { tagName: tag, children: [], attributes: {}, listeners: {}, dataset: {}, _text: '' });
    this.classList = { add: (...names) => { this.className = [this.className, ...names].join(' '); } };
  }
  get className() { return this.attributes.class ?? ''; }
  set className(next) { this.attributes.class = String(next); }
  setAttribute(name, value) { this.attributes[name] = String(value); }
  append(...children) {
    for (const child of children) {
      this.children.push(child);
      if (this.tagName === 'select' && child.attributes.selected !== undefined) this._selected = child;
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
    return this.children.find((option) => option.attributes.disabled === undefined);
  }
  get value() {
    if (this.tagName === 'select') return this.selectedOption?.attributes.value ?? '';
    // As in HTML, a textarea takes nothing from a `value` attribute.
    if (this.tagName === 'textarea') return this._value ?? '';
    return this._value ?? this.attributes.value ?? '';
  }
  set value(next) {
    if (this.tagName === 'select') {
      this._selected = this.children.find((option) => option.attributes.value === String(next)) ?? null;
    } else this._value = String(next);
  }
  addEventListener(type, listener) { this.listeners[type] = listener; }
  all(test) {
    return this.children.filter((c) => c instanceof TestNode)
      .flatMap((c) => [...(test(c) ? [c] : []), ...c.all(test)]);
  }
  byClass(name) { return this.all((n) => n.className.split(' ').includes(name)); }
  byTag(tag) { return this.all((n) => n.tagName === tag); }
}

const container = new TestNode('div');
const server = JSON.parse(fs.readFileSync(0, 'utf8'));
const calls = [];
const holds = [];
const held = [];
const clone = (value) => (value === undefined ? value : JSON.parse(JSON.stringify(value)));

const gate = (key, answer) => {
  if (!holds.includes(key)) return Promise.resolve().then(answer);
  return new Promise((resolve, reject) => held.push({
    key, release: () => resolve(answer()), fail: () => reject(new Error('offline')),
  }));
};

const request = (method) => (url, payload) => {
  const body = clone(payload);
  calls.push({ method, url, payload: body });
  return gate(`${method} ${url}`, () => {
    if (method === 'PUT') server[url] = { ...server[url], ...body };
    if (method === 'DELETE') {
      server['/app/recipes'] = server['/app/recipes'].filter((r) => url !== `/app/recipes/${r.id}`);
    }
    return clone(server[method === 'POST' ? `POST ${url}` : url]);
  });
};

// An unhandled load error must fail the assertions, not stop the script.
process.on('unhandledRejection', () => {});

const window = { location: { hash: '' } };
const context = {
  window,
  document: { createElement: (tag) => new TestNode(tag), querySelector: () => container },
  alert: () => {},
  confirm: () => true,
  apiGet: request('GET'),
  apiPost: request('POST'),
  apiPut: request('PUT'),
  apiDelete: request('DELETE'),
  ensureToken: () => gate('TOKEN', () => {}),
  holds,
  calls,
  server,
  container,
  settle: () => new Promise((resolve) => setImmediate(resolve)),
  write: (value) => process.stdout.write(JSON.stringify(value)),
};

// Answers the oldest held request for `key`.
context.answer = async (key, how = 'release') => {
  const index = held.findIndex((entry) => entry.key === key);
  if (index >= 0) held.splice(index, 1)[0][how]();
  await context.settle();
};

const source = ['core/ui/js/api/recipes.js', 'core/ui/js/cards/recipes.js']
  .map((path) => fs.readFileSync(path, 'utf8').replace(/^import .*$/gm, '').replace(/^export /gm, ''))
  .join('\n');
"""


DOM_DRIVER = r"""
const panel = () => container.byClass('recipes-editor-panel')[0];
const click = async (node) => { void node.onclick(); await settle(); };
const openRow = (name) => click(container.byClass('recipe-row').find((row) => row.textContent.startsWith(name)));
const button = (name) => click(panel().byClass(name)[0]);
const save = () => button('recipes-save-btn');
const addRow = () => button('recipes-add-item-btn');
const newRecipe = () => click(container.byClass('recipes-new-btn')[0]);
const openRoute = async (id) => {
  window.BUS_ROUTE = { base: '#/recipes', id: String(id) };
  void mountRecipes();
  await settle();
};
const type = (node, value) => { node.value = value; node.listeners.input(); };
const choose = (node, value) => { node.value = String(value); node.listeners.change(); };
const itemRows = () => panel().byClass('recipes-item-row').map((row) => {
  const [item, uom] = row.byTag('select');
  const [quantity, optional] = row.byTag('input');
  return { item, quantity, uom, optional };
});
const fields = () => {
  const [name, quantity, archived] = panel().byTag('input');
  const [output, uom] = panel().byTag('select');
  return { name, output, quantity, uom, archived, notes: panel().byTag('textarea')[0] };
};
const label = (select) => select.selectedOption?.textContent;
const offered = (select) => select.children.map((option) => option.textContent);
// What the user can read in the form, or null when there is nothing that can be saved.
const form = () => {
  if (!panel()?.byClass('recipes-save-btn').length) return null;
  const f = fields();
  return {
    name: f.name.value, output: label(f.output), quantity: f.quantity.value, uom: f.uom.value,
    archived: f.archived.checked, notes: f.notes.value,
    rows: itemRows().map((r) => [label(r.item), r.quantity.value, r.uom.value, r.optional.checked]),
  };
};
const open = async (entry, id, name) => {
  if (entry === 'direct') return openRoute(id);
  await mountRecipes();
  return openRow(name);
};
"""


def _run_editor(server: dict, driver: str):
    script = (
        f"{HARNESS}\nawait vm.runInNewContext("
        f"source + {json.dumps(DOM_DRIVER)} + {json.dumps(driver)}, context);\n"
    )
    result = subprocess.run(
        ["node", "--input-type=module", "--eval", script],
        input=json.dumps(server),
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def _ok(response):
    assert response.status_code in (200, 201), response.text
    return response.json()


def _seed(env, notes: str | None = "keep me\nsecond line") -> tuple[dict, dict]:
    """Two recipes: one using archived items, one using an item that has since been deleted."""
    client = env["client"]
    items = {}
    for name, dimension, uom, product in [
        ("Old Box", "count", "ea", True), ("Box", "count", "ea", True), ("Resin", "weight", "g", False),
        ("Dot", "count", "mc", False), ("Old Glue", "volume", "ml", False), ("Peg", "count", "ea", False),
        ("Spare", "weight", "g", False),
    ]:
        created = _ok(client.post("/app/items", json={
            "name": name, "dimension": dimension, "uom": uom, "is_product": product,
        }))
        items[name] = int((created.get("item") or created)["id"])

    def line(item: str, quantity: str, uom: str, sort: int, optional: bool = False) -> dict:
        return {"item_id": items[item], "quantity_decimal": quantity, "uom": uom, "optional": optional, "sort": sort}

    alpha = _ok(client.post("/app/recipes", json={
        "name": "Alpha ", "code": "A-1", "output_item_id": items["Old Box"], "quantity_decimal": "2", "uom": "ea",
        "notes": notes,
        "items": [line("Resin", "12.5", "g", 10), line("Dot", "9", "mc", 20, True), line("Old Glue", "0.125", "ml", 30)],
    }))["id"]
    beta = _ok(client.post("/app/recipes", json={
        "name": "Beta", "output_item_id": items["Box"], "quantity_decimal": "1", "uom": "ea",
        "items": [line("Spare", "1", "g", 0), line("Resin", "2", "g", 1)],
    }))["id"]

    item_table = env["models"].Item
    with env["engine"].get_engine().begin() as connection:
        connection.execute(update(item_table).where(item_table.id.in_([items["Old Box"], items["Old Glue"]]))
                           .values(is_archived=True))
    assert _ok(client.delete(f"/app/items/{items['Spare']}")) == {"ok": True}

    server = {url: _ok(client.get(url)) for url in (
        "/app/items", "/app/items?include_archived=true", "/app/recipes",
        f"/app/recipes/{alpha}", f"/app/recipes/{beta}",
    )}
    return server, {"alpha": alpha, "beta": beta, **items}


def _stored(env, recipe_id: int) -> tuple[tuple, list[tuple]]:
    recipes = env["recipes"]
    with env["engine"].get_engine().connect() as connection:
        r, i = recipes.Recipe, recipes.RecipeItem
        recipe = connection.execute(select(
            r.name, r.code, r.output_item_id, r.output_qty, r.archived, r.notes,
        ).where(r.id == recipe_id)).one()
        lines = connection.execute(select(
            i.item_id, i.qty_required, i.is_optional, i.sort_order,
        ).where(i.recipe_id == recipe_id).order_by(i.sort_order)).all()
    return tuple(recipe), [tuple(line) for line in lines]


@pytest.mark.parametrize("entry", ["direct", "click"])
def test_saved_recipe_is_shown_accurately(bus_client, entry) -> None:
    server, ids = _seed(bus_client)
    driver = f"const entry = '{entry}', id = {ids['alpha']};\n" + r"""
    (async () => {
      await open(entry, id, 'Alpha');
      const alpha = form();
      await openRow('Beta');
      const beta = form();
      const offeredToBeta = [...offered(fields().output), ...itemRows().flatMap((r) => offered(r.item))];
      await newRecipe();
      await addRow();
      write({ alpha, beta, offeredToBeta, offeredToNew: [fields().output, itemRows()[0].item].flatMap(offered) });
    })();
    """
    seen = _run_editor(server, driver)

    assert seen["alpha"] == {
        "name": "Alpha ", "output": "Old Box (Product)", "quantity": "2", "uom": "ea", "archived": False,
        "notes": "keep me\nsecond line",
        "rows": [
            ["Resin (Material)", "12.5", "g", False],
            ["Dot (Material)", "0.009", "ea", True],
            ["Old Glue (Material)", "0.125", "ml", False],
        ],
    }
    assert seen["beta"] == {
        "name": "Beta", "output": "Box (Product)", "quantity": "1", "uom": "ea", "archived": False, "notes": "",
        "rows": [[f"Item #{ids['Spare']} (unavailable)", "1", "ea", False], ["Resin (Material)", "2", "g", False]],
    }
    for options in (seen["offeredToBeta"], seen["offeredToNew"]):
        assert "Box (Product)" in options
        assert not [option for option in options if option.startswith("Old ")]


@pytest.mark.parametrize(
    "entry,notes",
    [("direct", "  keep me\nsecond line  "), ("click", None), ("click", "")],
    ids=["direct-padded-note", "click-null-note", "click-empty-note"],
)
def test_unchanged_save_preserves_every_stored_field(bus_client, entry, notes) -> None:
    server, ids = _seed(bus_client, notes)
    expected = (
        ("Alpha ", "A-1", ids["Old Box"], 2000, False, notes),
        [(ids["Resin"], 12500, False, 10), (ids["Dot"], 9, True, 20), (ids["Old Glue"], 125, False, 30)],
    )
    assert _stored(bus_client, ids["alpha"]) == expected

    (sent,) = _run_editor(server, f"const entry = '{entry}', id = {ids['alpha']};\n" + r"""
    (async () => {
      await open(entry, id, 'Alpha');
      await save();
      write(calls.filter((call) => call.method !== 'GET'));
    })();
    """)
    assert (sent["method"], sent["url"]) == ("PUT", f"/app/recipes/{ids['alpha']}")
    _ok(bus_client["client"].put(sent["url"], json=sent["payload"]))
    assert _stored(bus_client, ids["alpha"]) == expected


def test_edits_before_and_after_a_save_are_stored(bus_client) -> None:
    server, ids = _seed(bus_client)
    sent = _run_editor(server, f"const id = {ids['alpha']}, peg = {ids['Peg']};\n" + r"""
    (async () => {
      await openRoute(id);
      type(fields().notes, 'new note');
      await addRow();
      const added = itemRows().at(-1);
      choose(added.item, peg);
      type(added.quantity, '3');
      choose(added.uom, 'ea');
      await save();
      // The form that stays on screen after "Saved" must still be the one that gets saved.
      type(itemRows()[0].quantity, '7.25');
      await save();
      type(fields().notes, '');
      await save();
      write(calls.filter((call) => call.method !== 'GET'));
    })();
    """)
    kept = [(ids["Dot"], 9, True, 20), (ids["Old Glue"], 125, False, 30), (ids["Peg"], 3000, False, 31)]
    expected = [(12500, "new note"), (7250, "new note"), (7250, "")]

    assert len(sent) == len(expected)
    for request, (resin, notes) in zip(sent, expected):
        _ok(bus_client["client"].put(request["url"], json=request["payload"]))
        recipe, lines = _stored(bus_client, ids["alpha"])
        assert recipe == ("Alpha ", "A-1", ids["Old Box"], 2000, False, notes)
        assert lines == [(ids["Resin"], resin, False, 10), *kept]


@pytest.mark.parametrize("entry", ["direct", "click"])
@pytest.mark.parametrize("request_name", ["detail", "archived_items"])
def test_no_saveable_form_while_loading_or_after_a_failed_load(bus_client, entry, request_name) -> None:
    server, ids = _seed(bus_client)
    url = f"/app/recipes/{ids['alpha']}" if request_name == "detail" else "/app/items?include_archived=true"
    seen = _run_editor(server, f"const entry = '{entry}', id = {ids['alpha']}, key = 'GET {url}';\n" + r"""
    (async () => {
      holds.push(key);
      await open(entry, id, 'Alpha');
      const loading = [form(), panel().textContent];
      await answer(key, 'fail');
      const failed = [form(), panel().textContent];
      // Selecting the recipe again retries.
      holds.length = 0;
      await openRow('Alpha');
      write({ loading, failed, retried: form()?.rows.length });
    })();
    """)
    assert seen == {
        "loading": [None, "Loading recipe…"],
        "failed": [None, "Failed to load recipe. Select it again to retry."],
        "retried": 3,
    }


# Each scenario holds one request, moves the user elsewhere and only then answers it.
SCENARIOS = {
    "open_then_open": r"""
      await mountRecipes();
      holds.push(detail); await openRow('Alpha'); await openRow('Beta'); await answer(detail);
    """,
    "open_then_new": r"""
      await mountRecipes();
      holds.push(detail); await openRow('Alpha'); await newRecipe(); await answer(detail);
    """,
    "failed_open_then_open": r"""
      await mountRecipes();
      holds.push(detail); await openRow('Alpha'); await openRow('Beta'); await answer(detail, 'fail');
    """,
    "leave_and_return": r"""
      holds.push(detail); await openRoute(alpha); unmountRecipes(); await mountRecipes(); await answer(detail);
    """,
    "overlapping_mounts": r"""
      holds.push('GET /app/recipes');
      await openRoute(alpha);
      await openRoute(beta);
      holds.length = 0;
      await answer('GET /app/recipes');
      await answer('GET /app/recipes');
    """,
    "switch_before_save_is_sent": r"""
      await mountRecipes(); await openRow('Alpha');
      holds.push('TOKEN'); await save(); holds.length = 0;
      await openRow('Beta');
      await answer('TOKEN');
    """,
    "switch_before_save_returns": r"""
      await mountRecipes(); await openRow('Alpha');
      holds.push(`PUT ${detail.slice(4)}`); await save();
      await openRow('Beta');
      await answer(`PUT ${detail.slice(4)}`);
    """,
    "switch_before_delete_returns": r"""
      await mountRecipes(); await openRow('Alpha');
      holds.push('TOKEN'); await button('recipes-delete-btn'); holds.length = 0;
      await openRow('Beta');
      await answer('TOKEN');
    """,
    "delete_before_save_returns": r"""
      await mountRecipes(); await openRow('Alpha');
      holds.push(`PUT ${detail.slice(4)}`); await save(); holds.length = 0;
      await button('recipes-delete-btn');
      await answer(`PUT ${detail.slice(4)}`);
    """,
}


@pytest.mark.parametrize(
    "scenario,shown,writes",
    [
        ("open_then_open", "Beta", []),
        ("open_then_new", "", []),
        ("failed_open_then_open", "Beta", []),
        ("leave_and_return", None, []),
        ("overlapping_mounts", "Beta", []),
        ("switch_before_save_is_sent", "Beta", [("PUT", "alpha", "Alpha ")]),
        ("switch_before_save_returns", "Beta", [("PUT", "alpha", "Alpha ")]),
        ("switch_before_delete_returns", "Beta", [("DELETE", "alpha", None)]),
        ("delete_before_save_returns", None, [("PUT", "alpha", "Alpha "), ("DELETE", "alpha", None)]),
    ],
)
def test_a_late_response_never_takes_over_the_screen(bus_client, scenario, shown, writes) -> None:
    server, ids = _seed(bus_client)
    driver = (
        f"const alpha = {ids['alpha']}, beta = {ids['beta']}, detail = `GET /app/recipes/${{alpha}}`;\n"
        f"(async () => {{ {SCENARIOS[scenario]}\n"
        "write({ shown: form()?.name ?? null, screens: container.byClass('recipes-grid').length,\n"
        "  writes: calls.filter((call) => call.method !== 'GET') });\n})();\n"
    )
    seen = _run_editor(server, driver)

    assert (seen["shown"], seen["screens"]) == (shown, 1)
    assert [
        (call["method"], call["url"], (call.get("payload") or {}).get("name")) for call in seen["writes"]
    ] == [(method, f"/app/recipes/{ids[recipe]}", name) for method, recipe, name in writes]


def test_a_note_restored_after_a_failed_list_refresh_is_still_sent(bus_client) -> None:
    server, ids = _seed(bus_client, "original")
    sent = _run_editor(server, f"const id = {ids['alpha']};\n" + r"""
    (async () => {
      await openRoute(id);
      type(fields().notes, 'temporary');
      // The note is stored, then the list refresh that follows fails.
      holds.push('GET /app/items');
      await save();
      await answer('GET /app/items', 'fail');
      holds.length = 0;
      type(fields().notes, 'original');
      await save();
      write(calls.filter((call) => call.method !== 'GET'));
    })();
    """)
    for request in sent:
        _ok(bus_client["client"].put(request["url"], json=request["payload"]))
    assert len(sent) == 2
    assert _stored(bus_client, ids["alpha"])[0][-1] == "original"


def test_a_new_recipe_is_created_once_and_later_edits_update_it(bus_client) -> None:
    server, ids = _seed(bus_client)
    created, updated = _run_editor(server, f"const box = {ids['Box']}, peg = {ids['Peg']};\n" + r"""
    (async () => {
      server['POST /app/recipes'] = {
        id: 99, name: 'Gamma', output_item_id: box, quantity_decimal: '1', uom: 'ea', archived: false, notes: null,
        items: [{ item_id: peg, quantity_decimal: '3', uom: 'ea', optional: false, sort: 0 }],
      };
      server['/app/recipes/99'] = server['POST /app/recipes'];
      await mountRecipes();
      await newRecipe();
      type(fields().name, 'Gamma');
      choose(fields().output, box);
      await addRow();
      choose(itemRows()[0].item, peg);
      type(itemRows()[0].quantity, '3');
      choose(itemRows()[0].uom, 'ea');
      await save();
      type(itemRows()[0].quantity, '4');
      await save();
      write(calls.filter((call) => call.method !== 'GET'));
    })();
    """)
    assert [(c["method"], c["url"]) for c in (created, updated)] == [
        ("POST", "/app/recipes"), ("PUT", "/app/recipes/99"),
    ]
    client = bus_client["client"]
    new_id = _ok(client.post(created["url"], json=created["payload"]))["id"]
    _ok(client.put(f"/app/recipes/{new_id}", json=updated["payload"]))
    assert _stored(bus_client, new_id) == (
        ("Gamma", None, ids["Box"], 1000, False, None), [(ids["Peg"], 4000, False, 0)],
    )
