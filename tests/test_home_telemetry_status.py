# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Home header and System Trust panel show telemetry as On, Off or Unavailable.

The real home.js runs in Node against a very small DOM. Telemetry status
answers come from the real route wherever the state can be produced.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from tests.api.test_telemetry_reporting import CONSENTED, persist_telemetry, stub_telemetry_client
from tests.auth.test_auth_permissions import OPERATOR_ROLE_KEY, _create_user_with_role, _login, _setup_owner

pytestmark = pytest.mark.integration

REPO_ROOT = Path(__file__).resolve().parents[1]

HARNESS = r"""
import { readFileSync } from 'node:fs';

class El {
  constructor(tag, attrs = {}) { this.tag = tag; this.attrs = attrs; this.nodes = []; this.classList = { add() {}, remove() {} }; }
  get textContent() { return this.nodes.map((n) => (n instanceof El ? n.textContent : n)).join(''); }
  set textContent(value) { this.nodes = [String(value)]; }
  set innerHTML(html) {
    this.nodes = [];
    const open = [this];
    for (const [token, close, tag, attrs] of String(html).matchAll(/<\/([\w-]+)>|<([\w-]+)([^>]*)>|[^<]+/g)) {
      const parent = open[open.length - 1];
      if (close) open.pop();
      else if (tag) {
        const pairs = [...attrs.matchAll(/([\w-]+)(?:="([^"]*)")?/g)].map((m) => [m[1], m[2] ?? '']);
        const el = new El(tag, Object.fromEntries(pairs));
        parent.nodes.push(el);
        if (!['input', 'br', 'img'].includes(tag)) open.push(el);
      } else parent.nodes.push(token);
    }
  }
  matches(selector) {
    if (selector[0] === '#') return this.attrs.id === selector.slice(1);
    if (selector[0] === '.') return (this.attrs.class ?? '').split(' ').includes(selector.slice(1));
    const attr = selector.match(/^\[([\w-]+)(?:="(.*)")?\]$/);
    if (attr) return attr[1] in this.attrs && (attr[2] === undefined || this.attrs[attr[1]] === attr[2]);
    return this.tag === selector;
  }
  querySelectorAll(selector) {
    return this.nodes.filter((n) => n instanceof El)
      .flatMap((n) => [...(n.matches(selector) ? [n] : []), ...n.querySelectorAll(selector)]);
  }
  querySelector(selector) { return this.querySelectorAll(selector)[0] ?? null; }
  getAttribute(name) { return this.attrs[name] ?? null; }
  addEventListener() {}
}

let read;
let statusReads;
const answer = (url) => {
  if (url === '/app/telemetry/status') { statusReads += 1; return read; }
  const bodies = {
    '/openapi.json': { info: { version: '0.0.0' } },
    '/app/system/state': { counts: {} },
    '/app/db/exports': { exports: [] },
    '/app/jobs': [],
  };
  return url in bodies ? { status: 200, body: bodies[url] } : { status: 404, body: {} };
};
const rawFetch = async (url) => {
  const r = answer(url);
  if (r.hang) return new Promise(() => {});
  if (r.network) throw new TypeError('Failed to fetch');
  return { ok: r.status < 400, status: r.status, json: async () => r.body };
};
const apiGetJson = async (url) => {
  const response = await rawFetch(url);
  if (!response.ok) throw Object.assign(new Error('request failed'), { status: response.status });
  return response.json();
};
globalThis.stubs = {
  rawFetch,
  apiGet: apiGetJson,
  apiGetJson,
  getAuthState: async () => ({}),
  currentStartupUpdateResult: () => { if (JOB.loadFails) throw new Error('home data failed'); return null; },
};

const host = new El('div', { 'data-role': 'home-screen' });
const page = new El('html');
page.nodes.push(host);
globalThis.document = { title: '', querySelector: (selector) => page.querySelector(selector) };
globalThis.localStorage = { getItem: () => null, setItem() {} };

const source = readFileSync('core/ui/js/cards/home.js', 'utf8')
  .replace(/^import \{([^}]*)\} from '[^']*';/gm, 'const {$1} = globalThis.stubs;');
const home = await import(`data:text/javascript;charset=utf-8,${encodeURIComponent(source)}`);

const text = (node) => node.textContent.trim();
const panelRows = (label) => host.querySelectorAll('.bus-home-status-row')
  .filter((row) => text(row.querySelector('span')) === label)
  .map((row) => row.querySelector('strong'));

const renders = [];
for (read of JOB.reads) {
  statusReads = 0;
  home.mountHome();
  for (let i = 0; i < 30; i += 1) await new Promise((resolve) => setTimeout(resolve, 0));
  renders.push({
    header: host.querySelectorAll('.bus-home-meta-row').map(text)
      .filter((t) => t.startsWith('Telemetry:')).map((t) => t.slice('Telemetry:'.length).trim()),
    panel: panelRows('Telemetry').map((el) => [text(el), el.getAttribute('data-tone')]),
    backup: panelRows('Backup').map(text),
    statusReads,
  });
}
process.stdout.write(JSON.stringify(renders));
"""


def _render(*reads, load_fails: bool = False) -> list[dict]:
    """Mount Home once per status answer, in one JavaScript module instance."""
    job = {"reads": list(reads), "loadFails": load_fails}
    done = subprocess.run(
        ["node", "--input-type=module"],
        cwd=REPO_ROOT,
        input=f"const JOB = {json.dumps(job)};\n{HARNESS}",
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def _status(client) -> dict:
    response = client.get("/app/telemetry/status")
    return {"status": response.status_code, "body": response.json()}


def _shown(value: str) -> tuple:
    # Header text, then panel text with no tone: every value is presented neutrally.
    return ([value], [[value, None]])


def test_home_follows_effective_consent_without_restart(bus_client, monkeypatch):
    telemetry, _ = stub_telemetry_client(monkeypatch)
    client = bus_client["client"]
    # A recorded delivery failure must not change what consent permits.
    telemetry.state_path.parent.mkdir(parents=True, exist_ok=True)
    telemetry.state_path.write_text(json.dumps({"last_error_category": "offline"}), encoding="utf-8")
    reads = [_status(client)]  # fresh default: enabled, not yet acknowledged
    for enabled in (True, False):
        assert client.post("/app/telemetry/preference", json={"enabled": enabled}).status_code == 200
        reads.append(_status(client))
    assert reads[1]["body"]["last_error_category"] == "offline"

    renders = _render(*reads)

    assert [(r["header"], r["panel"]) for r in renders] == [_shown("Off"), _shown("On"), _shown("Off")]
    assert [r["statusReads"] for r in renders] == [1, 1, 1]


@pytest.mark.parametrize("failure", ["unreadable-status", "operator-403", "server-500", "network-error", "no-state-in-answer"])
def test_home_is_unavailable_when_status_cannot_be_read(bus_client, monkeypatch, failure):
    stub_telemetry_client(monkeypatch)
    persist_telemetry(bus_client, CONSENTED)
    if failure == "unreadable-status":
        persist_telemetry(bus_client, {"enabled": "maybe", "disclosure_acknowledged": True})
        read = _status(bus_client["client"])
        assert read["body"]["last_error_category"] == "status_unavailable"
    elif failure == "operator-403":
        _setup_owner(bus_client["client"])
        _create_user_with_role(bus_client, "operator", OPERATOR_ROLE_KEY)
        operator = _login(bus_client, "operator")
        assert operator.get("/transparency.report").status_code == 403
        read = _status(operator)
        assert read["status"] == 403
    elif failure == "server-500":
        read = {"status": 500, "body": {"detail": "internal_error"}}
    elif failure == "no-state-in-answer":
        # A successful answer that does not say on or off must not be read as Off.
        read = {"status": 200, "body": {}}
    else:
        read = {"network": True}

    [render] = _render(read)

    assert (render["header"], render["panel"]) == _shown("Unavailable")
    # The rest of Home still loads; a telemetry failure must not drop it to the fallback.
    assert render["backup"] == ["No export found"]


def test_home_fallback_render_shows_unavailable():
    [render] = _render({"status": 200, "body": {"enabled": True, "last_error_category": None}}, load_fails=True)
    assert (render["header"], render["panel"]) == _shown("Unavailable")
    assert render["backup"] == ["Unavailable"]


def test_home_does_not_claim_off_before_status_is_read():
    [render] = _render({"hang": True})
    assert (render["header"], render["panel"]) == (["..."], [])
