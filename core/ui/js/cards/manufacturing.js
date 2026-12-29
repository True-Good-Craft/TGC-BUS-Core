// Copyright (C) 2025-2026 True Good Craft
// SPDX-License-Identifier: AGPL-3.0-or-later
// Manufacturing Runs & History Card

import { apiGetJson, ensureToken } from '../api.js';
import { RecipesAPI } from '../api/recipes.js';
import * as canonical from '../api/canonical.js';
import { fromBaseQty, fmtQty, dimensionForUnit } from '../lib/units.js';
import { formatOnHandDisplay } from '../lib/item-display.js';

function el(tag, attrs = {}, children = []) {
  const node = document.createElement(tag);
  Object.entries(attrs).forEach(([k, v]) => {
    if (k === 'class') node.className = v;
    else if (k === 'text') node.textContent = v;
    else node.setAttribute(k, v);
  });
  (Array.isArray(children) ? children : [children]).forEach((child) => {
    if (child === null || child === undefined) return;
    node.append(child);
  });
  return node;
}

let _state = {
  recipes: [],
  selectedRecipe: null,
  items: [],
  itemById: new Map(),
};

const recipeNameCache = (window._recipeNameCache = window._recipeNameCache || Object.create(null));

function fmtHumanQty(value, uom) {
  const normalizedUom = String(uom || '').trim();
  return `${String(value ?? '0')}${normalizedUom ? ` ${normalizedUom}` : ''}`;
}

function toDecimalString(value) {
  const raw = String(value ?? '').trim().replace(/,/g, '');
  if (!raw || raw === '.' || raw === '-.') return '0';
  return raw.startsWith('.') ? `0${raw}` : raw;
}

function decimalToNumber(value) {
  const parsed = Number(toDecimalString(value));
  return Number.isFinite(parsed) ? parsed : NaN;
}

function scaleQuantityDecimal(value, factor) {
  const qty = decimalToNumber(value);
  if (!Number.isFinite(qty)) return '0';
  return toDecimalString(String(qty * factor));
}

async function refreshItemStockMap() {
  const items = await apiGetJson('/app/items');
  _state.items = Array.isArray(items) ? items : [];
  _state.itemById = new Map(_state.items.map((item) => [String(item?.id), item]));
  return _state.itemById;
}

function itemForStock(recipeItem) {
  const id = recipeItem?.item_id ?? recipeItem?.item?.id;
  if (id != null && _state.itemById?.has(String(id))) {
    return _state.itemById.get(String(id));
  }
  return recipeItem?.item || null;
}

function outputItemForStock(recipe) {
  const id = recipe?.output_item_id ?? recipe?.output_item?.id;
  if (id != null && _state.itemById?.has(String(id))) {
    return _state.itemById.get(String(id));
  }
  return recipe?.output_item || null;
}

function stockText(item) {
  return formatOnHandDisplay(item, { fallback: 'Unknown', allowLegacyFallbacks: false });
}

function displayUnitForItem(item, fallback = '') {
  return (
    item?.stock_on_hand_display?.unit ||
    item?.display_unit ||
    item?.unit ||
    item?.uom ||
    fallback ||
    ''
  );
}

function displayBaseQty(qtyBase, item, fallbackUnit = '') {
  const unit = displayUnitForItem(item, fallbackUnit);
  const dim = item?.dimension || dimensionForUnit(unit) || 'count';
  const numericBase = Number(qtyBase ?? 0);
  if (!Number.isFinite(numericBase)) return `0${unit ? ` ${unit}` : ''}`;
  let value = numericBase;
  try {
    value = dim === 'count' && String(unit || item?.uom || 'ea').toLowerCase() === 'ea'
      ? numericBase / 1000
      : fromBaseQty(numericBase, unit || item?.uom || 'ea', dim);
  } catch {
    value = numericBase;
  }
  const rounded = Math.round(Number(value) * 1000) / 1000;
  const text = Number.isInteger(rounded) ? String(rounded) : String(rounded).replace(/0+$/, '').replace(/\.$/, '');
  return `${text}${unit ? ` ${unit}` : ''}`;
}

function formatShortageLine(shortage) {
  const itemId = shortage?.item_id ?? shortage?.component ?? null;
  const item = itemId != null && _state.itemById?.has(String(itemId)) ? _state.itemById.get(String(itemId)) : null;
  const name = item?.name || (itemId != null ? `Item #${itemId}` : 'Required item');
  const required = shortage?.required ?? 0;
  const available = shortage?.available ?? shortage?.on_hand ?? 0;
  const missing = shortage?.missing ?? Math.max(0, Number(required || 0) - Number(available || 0));
  const unit = displayUnitForItem(item, shortage?.uom);
  return `Not enough ${name}: need ${displayBaseQty(required, item, unit)}, have ${displayBaseQty(available, item, unit)}, missing ${displayBaseQty(missing, item, unit)}.`;
}

function formatManufactureError(err) {
  const payload = err?.payload || err?.data || {};
  const detail = payload?.detail ?? payload;
  if (detail && typeof detail === 'object' && detail.error === 'insufficient_stock' && Array.isArray(detail.shortages)) {
    return detail.shortages.map(formatShortageLine).join(' ');
  }
  if (detail?.message) return String(detail.message);
  if (typeof detail === 'string') return detail;
  if (payload?.error) return String(payload.error);
  return err?.message || 'Run failed.';
}

function _runConfirmText({ recipeName, outputQty, adhoc }) {
  const title = adhoc ? 'Confirm Ad-hoc Manufacturing Run' : 'Confirm Manufacturing Run';
  const name = recipeName ? `Recipe: ${recipeName}` : 'Recipe: (unknown)';
  const qty = `Output Qty: ${outputQty}`;
  return `${title}\n\n${name}\n${qty}\n\nThis will update stock (FIFO). Proceed?`;
}

export async function mountManufacturing() {
  await ensureToken();
  _state = { recipes: [], selectedRecipe: null, items: [], itemById: new Map() };
  const container = document.querySelector('[data-tab-panel="manufacturing"]');
  if (!container) return;

  container.innerHTML = '';
  container.classList.add('manufacturing-shell');

  const grid = el('div', { class: 'manufacturing-grid' });
  const leftPanel = el('div', { class: 'manufacturing-panel-left' });
  const rightPanel = el('div', { class: 'manufacturing-panel-right' });

  grid.append(leftPanel, rightPanel);
  container.append(grid);

  await renderNewRunForm(leftPanel);
  await renderHistoryList(rightPanel);
}

export function unmountManufacturing() {
  _state = { recipes: [], selectedRecipe: null, items: [], itemById: new Map() };
  const container = document.querySelector('[data-tab-panel="manufacturing"]');
  if (container) container.innerHTML = '';
}

async function renderNewRunForm(parent) {
  try {
    const [list] = await Promise.all([
      RecipesAPI.list(),
      refreshItemStockMap().catch(() => new Map()),
    ]);
    _state.recipes = (list || []).filter((r) => !r.archived);
  } catch {
    parent.append(el('div', { class: 'error' }, 'Failed to load recipes.'));
    return;
  }

  const card = el('div', { class: 'card' });
  const headerRow = el('div', { class: 'mfg-header-row' }, [
    el('h1', { text: 'New Manufacturing Run' }),
    el('a', { href: '#/recipes', class: 'btn small mfg-manage-recipes' }, 'Manage Recipes'),
  ]);

  const formGrid = el('div', { class: 'form-grid mfg-form-grid' });

  const recipeSelect = el('select', { id: 'run-recipe', class: 'mfg-select' });
  recipeSelect.append(el('option', { value: '' }, '— Select Recipe —'));
  _state.recipes.forEach((r) => {
    const id = r.id ?? r.recipe_id;
    const nm = r.name ?? r.title ?? r.label ?? r.recipe_name ?? r.slug;
    if (id != null && nm) recipeNameCache[String(id)] = String(nm);
    recipeSelect.append(el('option', { value: r.id }, r.name));
  });

  formGrid.append(el('label', { class: 'mfg-field' }, [el('div', { class: 'mfg-label', text: 'Recipe' }), recipeSelect]));

  const qtyInput = el('input', {
    id: 'run-qty',
    class: 'mfg-select',
    type: 'number',
    min: '0.001',
    step: '0.001',
    value: '1',
  });
  formGrid.append(el('label', { class: 'mfg-field' }, [el('div', { class: 'mfg-label', text: 'Output Quantity' }), qtyInput]));

  const tableContainer = el('div', { class: 'projection-table mfg-projection-wrap' });
  const table = el('table', { class: 'mfg-projection-table' });
  const thead = el('thead', {}, [
    el('tr', { class: 'mfg-projection-head' }, [
      el('th', { text: 'Item' }),
      el('th', { text: 'Role' }),
      el('th', { class: 'mfg-col-right', text: 'Stock' }),
      el('th', { class: 'mfg-col-right', text: 'Change' }),
    ]),
  ]);
  const tbody = el('tbody');
  table.append(thead, tbody);
  tableContainer.append(table);

  const emptyMsg = el('div', { class: 'mfg-empty-msg', text: 'Select a recipe to view projection.' });
  tableContainer.append(emptyMsg);

  const btnRow = el('div', { class: 'mfg-btn-row' });
  const statusMsg = el('span', { class: 'mfg-status-msg', 'data-tone': 'neutral', role: 'status', 'aria-live': 'polite' });
  const runBtn = el('button', { class: 'btn primary mfg-run-btn', disabled: 'true' }, 'Run Production');
  btnRow.append(statusMsg, runBtn);

  card.append(headerRow, formGrid, tableContainer, btnRow);
  parent.append(card);

  const setProjectionVisible = (visible) => {
    table.classList.toggle('hidden', !visible);
    emptyMsg.classList.toggle('hidden', visible);
  };

  const setStatus = (text = '', tone = 'neutral') => {
    statusMsg.textContent = text;
    statusMsg.dataset.tone = tone;
  };

  setProjectionVisible(false);

  const updateProjection = async () => {
    const rid = recipeSelect.value;
    if (!rid) {
      tbody.innerHTML = '';
      setProjectionVisible(false);
      runBtn.disabled = true;
      _state.selectedRecipe = null;
      return;
    }

    try {
      const fullRecipe = await RecipesAPI.get(rid);
      if (fullRecipe?.archived) {
        setStatus('This recipe is archived and cannot be run.', 'error');
        tbody.innerHTML = '';
        setProjectionVisible(false);
        runBtn.disabled = true;
        _state.selectedRecipe = null;
        return;
      }

      _state.selectedRecipe = fullRecipe;
      tbody.innerHTML = '';
      setProjectionVisible(true);
      runBtn.disabled = false;
      setStatus('', 'neutral');

      const baseOutput = decimalToNumber(fullRecipe.quantity_decimal || '1');
      const requestedOutput = decimalToNumber(qtyInput.value || fullRecipe.quantity_decimal || '1');
      if (Number.isFinite(baseOutput) && baseOutput > 0 && Number.isFinite(requestedOutput) && requestedOutput > 0) {
        const factor = requestedOutput / baseOutput;
        const projectedShortages = [];

        (fullRecipe.items || []).forEach((ri) => {
          const row = el('tr', { class: 'mfg-projection-row' });
          const item = itemForStock(ri);
          const stock = stockText(item);
          const scaledChange = scaleQuantityDecimal(ri.quantity_decimal || '0', factor);
          const change = fmtHumanQty(`-${scaledChange}`, ri.uom || ri.item?.uom);
          const required = decimalToNumber(scaledChange);
          const available = decimalToNumber(item?.stock_on_hand_display?.value);
          const componentUnit = String(ri.uom || ri.item?.uom || '').trim().toLowerCase();
          const stockUnit = String(item?.stock_on_hand_display?.unit || item?.uom || '').trim().toLowerCase();
          const shortage = !(ri.optional ?? ri.is_optional)
            && componentUnit === stockUnit
            && Number.isFinite(required)
            && Number.isFinite(available)
            && required > available;
          if (shortage) {
            row.classList.add('mfg-projection-row--shortage');
            projectedShortages.push(
              `${ri.item?.name || `Item #${ri.item_id}`} is short by ${fmtHumanQty(toDecimalString(String(required - available)), componentUnit)}`,
            );
          }
          row.append(
            el('td', { text: ri.item?.name || `Item #${ri.item_id}` }),
            el('td', { class: shortage ? 'mfg-shortage-cell' : 'mfg-muted-cell', text: shortage ? 'Shortage' : ((ri.optional ?? ri.is_optional) ? 'Optional' : 'Input') }),
            el('td', { class: 'mfg-col-right', text: stock }),
            el('td', { class: 'mfg-col-right', text: change }),
          );
          tbody.append(row);
        });

        if (projectedShortages.length) {
          setStatus(`Projected shortage: ${projectedShortages.join('; ')}. Running will be blocked without changing stock.`, 'error');
        }

        if (fullRecipe.output_item_id) {
          const row = el('tr', { class: 'mfg-projection-row' });
          const outputItem = outputItemForStock(fullRecipe);
          row.append(
            el('td', { text: fullRecipe.output_item?.name || `Item #${fullRecipe.output_item_id}` }),
            el('td', { class: 'mfg-output-cell', text: 'Output' }),
            el('td', { class: 'mfg-col-right', text: stockText(outputItem) }),
            el('td', { class: 'mfg-col-right mfg-output-cell', text: fmtHumanQty(toDecimalString(qtyInput.value || fullRecipe.quantity_decimal || '1'), fullRecipe.uom || fullRecipe.output_item?.uom) }),
          );
          tbody.append(row);
        }
        return;
      }

      setStatus('Output quantity must be a positive number.', 'error');
      runBtn.disabled = true;

      (fullRecipe.items || []).forEach((ri) => {
        const row = el('tr', { class: 'mfg-projection-row' });
        const item = itemForStock(ri);
        const stock = stockText(item);
        const change = fmtHumanQty(`-${ri.quantity_decimal || '0'}`, ri.uom || ri.item?.uom);
        row.append(
          el('td', { text: ri.item?.name || `Item #${ri.item_id}` }),
          el('td', { class: 'mfg-muted-cell', text: (ri.optional ?? ri.is_optional) ? 'Optional' : 'Input' }),
          el('td', { class: 'mfg-col-right', text: stock }),
          el('td', { class: 'mfg-col-right', text: change }),
        );
        tbody.append(row);
      });

    } catch {
      setStatus('Error calculating projection.', 'error');
    }
  };

  recipeSelect.addEventListener('change', updateProjection);
  qtyInput.addEventListener('input', updateProjection);

  runBtn.addEventListener('click', async () => {
    if (!_state.selectedRecipe) return;
    try {
      const recipeId = Number(_state.selectedRecipe.id);
      if (!Number.isInteger(recipeId) || recipeId <= 0) throw new Error('Select a valid recipe.');
      const qtyDecimal = toDecimalString(qtyInput.value || '0');
      const qtyNumber = decimalToNumber(qtyDecimal);
      if (!Number.isFinite(qtyNumber) || qtyNumber <= 0) {
        setStatus('Output quantity must be a positive number.', 'error');
        return;
      }

      const outputUom = String(
        _state.selectedRecipe?.uom ||
        _state.selectedRecipe?.output_item?.uom ||
        _state.selectedRecipe?.output_item?.display_unit ||
        ''
      ).trim();
      if (!outputUom) {
        setStatus('Missing output unit (uom). Cannot run manufacturing.', 'error');
        runBtn.disabled = false;
        runBtn.textContent = 'Run Production';
        return;
      }
      const payload = {
        recipe_id: recipeId,
        quantity_decimal: qtyDecimal,
        uom: outputUom,
      };

      const recipeName = (
        _state.selectedRecipe.name ||
        _state.selectedRecipe.title ||
        _state.selectedRecipe.label ||
        document.querySelector('#run-recipe option:checked')?.textContent ||
        ''
      );
      const ok = window.confirm(_runConfirmText({ recipeName, outputQty: `${payload.quantity_decimal} ${payload.uom}`, adhoc: false }));
      if (!ok) return;

      runBtn.disabled = true;
      runBtn.textContent = 'Processing...';
      setStatus('', 'neutral');

      await canonical.manufactureRecipe(payload);

      setStatus('Run Complete!', 'success');
      await refreshItemStockMap().catch(() => new Map());
      await updateProjection();
      await loadRecentRuns30d();
      runBtn.textContent = 'Run Production';
      runBtn.disabled = false;
    } catch (e) {
      const payload = e?.payload || e?.data || {};
      setStatus(formatManufactureError(e), 'error');
      runBtn.disabled = false;
      runBtn.textContent = 'Run Production';
    }
  });
}

async function renderHistoryList(parent) {
  const card = el('div', { class: 'card' });
  card.append(el('h2', { text: 'Recent Runs (30d)' }));

  const list = el('div', { id: 'mf-recent-panel', class: 'history-list mfg-recent-panel' });
  card.append(list);
  parent.append(card);

  await loadRecentRuns30d();
}

export function buildRecentRunRow(run) {
  const ts = run?.created_at || '';
  const d = ts ? new Date(ts) : null;
  const dateStr = d ? d.toLocaleDateString() : '';
  const rid = run?.source_id ? String(run.source_id) : null;
  const recipeName = rid
    ? `Run #${rid}`
    : (run?.source_kind ? String(run.source_kind) : '(manufacture)');
  const qty = fmtHumanQty(run?.quantity_decimal, run?.uom);
  const row = el('div', { class: 'mf-runs-grid mf-runs-row' });
  row.append(
    el('div', { title: recipeName, text: recipeName }),
    el('div', { text: dateStr }),
    el('div', { text: qty }),
  );
  return row;
}

async function loadRecentRuns30d() {
  const panel = document.getElementById('mf-recent-panel');
  if (!panel) return;

  panel.innerHTML = `
    <div class="mf-runs-grid mf-runs-head">
      <div>Run</div><div>Date</div><div>Qty</div>
    </div>
    <div id="mf-runs-body"></div>
  `;
  const body = panel.querySelector('#mf-runs-body');

  try {
    const ledger = await canonical.ledgerHistory({ limit: 200 });
    const rows = Array.isArray(ledger?.movements) ? ledger.movements : [];
    const runs = rows.filter((r) => String(r.source_kind || '').toLowerCase().includes('manufact'));

    if (!runs.length) {
      body.innerHTML = '<div class="mf-runs-empty">No runs in the last 30 days.</div>';
      return;
    }

    const groupedRuns = [];
    const runBySourceId = new Map();
    runs.forEach((r) => {
      const sourceId = r.source_id ? String(r.source_id) : '';
      if (!sourceId) {
        groupedRuns.push(r);
        return;
      }
      if (!runBySourceId.has(sourceId)) {
        runBySourceId.set(sourceId, r);
        groupedRuns.push(r);
        return;
      }
      const existing = runBySourceId.get(sourceId);
      const existingTs = Date.parse(existing?.created_at || '');
      const candidateTs = Date.parse(r?.created_at || '');
      if (Number.isFinite(candidateTs) && (!Number.isFinite(existingTs) || candidateTs > existingTs)) {
        runBySourceId.set(sourceId, r);
        const idx = groupedRuns.indexOf(existing);
        if (idx >= 0) groupedRuns[idx] = r;
      }
    });

    const frag = document.createDocumentFragment();
    groupedRuns.forEach((r) => {
      frag.appendChild(buildRecentRunRow(r));
    });
    body.replaceChildren(frag);
  } catch {
    body.innerHTML = '<div class="mf-runs-empty">Failed to load recent runs.</div>';
  }
}
