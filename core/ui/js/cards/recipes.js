// Copyright (C) 2025-2026 True Good Craft
// SPDX-License-Identifier: AGPL-3.0-or-later
import { apiGet, ensureToken } from '../api.js';
import { RecipesAPI } from '../api/recipes.js';

function el(tag, attrs = {}, children = []) {
  const node = document.createElement(tag);
  Object.entries(attrs).forEach(([k, v]) => {
    if (v == null) return;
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

let _items = [];
let _recipes = [];
let _activeId = null;
let _draft = null;
// A response is applied only if the screen (_mountSeq) or editor (_viewSeq) has not moved on since its request.
let _mountSeq = 0;
let _viewSeq = 0;

const UOMS_BY_DIMENSION = {
  length: ['mm', 'cm', 'm'],
  area: ['mm2', 'cm2', 'm2'],
  volume: ['mm3', 'cm3', 'ml', 'l', 'm3'],
  weight: ['mg', 'g', 'kg'],
  count: ['ea'],
};

function findItem(itemId) {
  const matches = (i) => String(i.id) === String(itemId);
  return _items.find(matches) || _draft?.unlisted?.find(matches);
}

// Archived items are absent from the item list: offer one only where it is already selected.
function itemChoices(selectedId) {
  if (selectedId == null || _items.some((i) => String(i.id) === String(selectedId))) return [..._items];
  return [..._items, findItem(selectedId) || { id: selectedId, type: 'unavailable' }];
}

function itemKindLabel(item) {
  if (item?.is_product) return 'Product';
  const rawType = String(item?.type || item?.item_type || '').trim();
  if (rawType) return rawType;
  return 'Material';
}

function itemOptionLabel(item) {
  const name = item?.name || `Item #${item?.id ?? '?'}`;
  return `${name} (${itemKindLabel(item)})`;
}

function recipeItemSortKey(item, output = false) {
  const kind = itemKindLabel(item).toLowerCase();
  const rank = output
    ? (item?.is_product ? 0 : kind.includes('product') ? 1 : 2)
    : (item?.is_product ? 2 : kind.includes('component') ? 1 : 0);
  return `${rank}:${String(item?.name || '').toLowerCase()}`;
}

function decimalString(v) {
  const s = String(v ?? '').trim().replace(/,/g, '');
  if (s === '' || s === '.' || s === '-.') return '0';
  return s.startsWith('.') ? `0${s}` : s;
}

// Exact division by 1000 on the digits; floating point would show 9 mc as 0.009000000000000001 ea.
function thousandthsToUnits(value) {
  const match = /^(-?)(\d*)(?:\.(\d*))?$/.exec(String(value ?? '').trim());
  if (!match) return decimalString(value);
  const [, sign, whole, fraction = ''] = match;
  const digits = whole.padStart(4, '0');
  const units = digits.slice(0, -3).replace(/^0+(?=\d)/, '');
  const thousandths = `${digits.slice(-3)}${fraction}`.replace(/0+$/, '');
  return `${sign}${units}${thousandths ? `.${thousandths}` : ''}`;
}

function toUiCountUom(uom) {
  return String(uom || '').trim().toLowerCase() === 'mc' ? 'ea' : String(uom || '').trim();
}

function toUiCountQuantity(quantityDecimal, uom) {
  return String(uom || '').trim().toLowerCase() === 'mc'
    ? thousandthsToUnits(quantityDecimal)
    : String(quantityDecimal ?? '');
}

function normalizeDimension(dim) {
  const d = String(dim || '').trim().toLowerCase();
  if (d === 'mass') return 'weight';
  return d;
}

function uomOptionsForItem(item) {
  const dim = normalizeDimension(item?.dimension) || 'count';
  const options = [...(UOMS_BY_DIMENSION[dim] || ['ea'])];
  const itemUom = toUiCountUom(item?.uom);
  if (itemUom && !options.includes(itemUom)) options.unshift(itemUom);
  return options;
}

function setSelectOptions(selectEl, options, selectedValue, placeholder = null) {
  selectEl.innerHTML = '';
  if (placeholder !== null) {
    selectEl.append(el('option', { value: '' }, placeholder));
  }
  options.forEach((u) => {
    const label = u === 'mc' ? 'mc (1/1000 ea)' : u;
    selectEl.append(el('option', { value: u }, label));
  });

  if (selectedValue && options.includes(selectedValue)) {
    selectEl.value = selectedValue;
  } else if (placeholder !== null) {
    selectEl.value = '';
  } else if (options.length) {
    selectEl.value = options[0];
  }
}

function isStrictPositiveDecimal(value) {
  const raw = String(value ?? '').trim().replace(/,/g, '');
  if (!raw) return false;
  if (!/^(?:\d+|\d*\.\d+)$/.test(raw)) return false;
  const n = Number(raw);
  return Number.isFinite(n) && n > 0;
}

const RECIPE_ERROR_MESSAGES = {
  'quantity_decimal must be > 0': 'Quantity must be greater than zero and large enough to store in the selected unit.',
  'quantity_decimal is required when uom is supplied': 'Enter a quantity when a unit is selected.',
  invalid_quantity: 'Enter a valid numeric quantity.',
  invalid_uom: 'Selected unit is not valid for the chosen item.',
  legacy_quantity_keys_forbidden: 'Quantity format is not supported. Reload the page and try again.',
  'output item not found': 'Selected output product could not be found.',
  'recipe not found': 'Recipe could not be found. Refresh the list and try again.',
  'Not Found': 'Recipe could not be found. Refresh the list and try again.',
};

function formatRecipeError(e, fallback = 'Unable to save recipe. Please try again.') {
  const data = e?.data ?? e?.payload ?? {};
  const detail = data?.detail ?? e?.detail;
  const rawCode = (detail && typeof detail === 'object' ? detail.error : null) || data?.error || e?.error;
  const code = typeof rawCode === 'string' ? rawCode.trim() : '';
  const detailMessage = typeof detail === 'string'
    ? detail.trim()
    : (detail && typeof detail === 'object' && typeof detail.message === 'string' ? detail.message.trim() : '');

  if (e?.status === 401 || code === 'auth_required' || code === 'login_required' || code === 'unauthorized') {
    return 'Sign in again to manage recipes.';
  }
  if (e?.status === 403) {
    if (code === 'writes_disabled') return 'Writes are disabled. Turn writes back on to save recipe changes.';
    return 'Your account does not have permission for that recipe action.';
  }
  if (e?.status >= 500 || code === 'internal_error') {
    return fallback;
  }
  if (detailMessage) {
    if (RECIPE_ERROR_MESSAGES[detailMessage]) return RECIPE_ERROR_MESSAGES[detailMessage];
    if (detailMessage.startsWith('item_not_found:')) {
      return 'One of the selected materials or components could not be found.';
    }
  }
  if (code && code !== 'bad_request' && RECIPE_ERROR_MESSAGES[code]) {
    return RECIPE_ERROR_MESSAGES[code];
  }
  if (code === 'validation_error' || Array.isArray(detail)) {
    return 'Check the recipe fields and enter valid values before saving.';
  }
  return fallback;
}

function newRecipeDraft() {
  return {
    id: null,
    name: '',
    output_item_id: null,
    quantity_decimal: '1',
    uom: '',
    archived: false,
    notes: '',
    items: [],
  };
}

function blankRecipeItem(sort = 0) {
  return {
    item_id: null,
    quantity_decimal: '',
    uom: '',
    optional: false,
    sort,
  };
}

function normalizeRecipe(data) {
  const outputUomRaw = data.uom || '';
  const outputUomUi = toUiCountUom(outputUomRaw);
  return {
    id: data.id,
    name: data.name || '',
    output_item_id: data.output_item_id ?? null,
    quantity_decimal: data.quantity_decimal ? toUiCountQuantity(String(data.quantity_decimal), outputUomRaw) : '1',
    uom: outputUomUi || '',
    archived: data.archived === true || data.is_archived === true,
    notes: data.notes || '',
    // What was loaded, so that an untouched name or note is not rewritten on save.
    loadedName: data.name || '',
    loadedNotes: data.notes || '',
    items: (data.items || []).map((it, idx) => ({
      item_id: it.item_id ?? null,
      quantity_decimal: it.quantity_decimal != null ? toUiCountQuantity(String(it.quantity_decimal), it.uom || it.item?.uom) : '',
      uom: toUiCountUom(it.uom || (it.item?.uom || '')),
      optional: it.optional === true || it.is_optional === true,
      sort: Number.isFinite(it.sort ?? it.sort_order) ? (it.sort ?? it.sort_order) : idx,
    })),
  };
}

async function refreshData() {
  const mount = _mountSeq;
  const items = await apiGet('/app/items');
  const recipes = await RecipesAPI.list();
  if (mount !== _mountSeq) return;
  _items = items;
  _recipes = recipes;
  window.__recipes = _recipes;
}

// Turns a recipe detail response into a draft, fetching any archived item it refers to.
async function draftFromDetail(data, known = []) {
  const draft = normalizeRecipe(data);
  const used = [draft.output_item_id, ...draft.items.map((it) => it.item_id)].filter((id) => id != null).map(String);
  const listed = new Set(_items.map((i) => String(i.id)));
  const unlisted = used.filter((id) => !listed.has(id));
  let others = known;
  if (unlisted.some((id) => !others.some((i) => String(i.id) === id))) {
    others = await apiGet('/app/items?include_archived=true');
  }
  draft.unlisted = others.filter((i) => unlisted.includes(String(i.id)));
  return draft;
}

// The only way a saved recipe reaches the editor: no form exists until the whole detail has arrived.
async function openRecipe(id, listPanel, editorPanel) {
  const view = ++_viewSeq;
  _activeId = id;
  _draft = null;
  renderMessage(editorPanel, 'Loading recipe…');
  let draft;
  try {
    draft = await draftFromDetail(await RecipesAPI.get(id));
  } catch {
    if (view === _viewSeq) renderMessage(editorPanel, 'Failed to load recipe. Select it again to retry.');
    return;
  }
  if (view !== _viewSeq) return;
  _draft = draft;
  renderEditor(editorPanel, listPanel);
}

async function handleRecipesDeepLink(listPanel, editorPanel) {
  const r = window.BUS_ROUTE;
  if (!r || r.base !== '#/recipes' || !r.id) return;
  const id = String(r.id);
  window.BUS_ROUTE = { ...r, id: null };

  const it = _recipes.find((x) => String(x?.id) === id);
  if (!it) {
    alert(`Recipe not found: ${id}`);
    window.location.hash = '#/recipes';
    return;
  }

  _activeId = it.id;
  renderList(listPanel, editorPanel);
  await openRecipe(it.id, listPanel, editorPanel);
}

export async function mountRecipes() {
  const mount = ++_mountSeq;
  _viewSeq += 1;
  await ensureToken();
  const container = document.querySelector('[data-tab-panel="recipes"]');
  if (!container || mount !== _mountSeq) return;
  container.innerHTML = '';
  container.classList.add('recipes-shell');
  _activeId = null;
  _draft = null;

  try {
    await refreshData();
  } catch {
    if (mount === _mountSeq) container.textContent = 'Failed to load recipes.';
    return;
  }
  if (mount !== _mountSeq) return;

  const grid = el('div', { class: 'recipes-grid' });
  const listPanel = el('div', { class: 'card recipes-list-panel' });
  const editorPanel = el('div', { class: 'card recipes-editor-panel' });

  grid.append(listPanel, editorPanel);
  container.append(grid);

  renderList(listPanel, editorPanel);
  renderEmpty(editorPanel);
  await handleRecipesDeepLink(listPanel, editorPanel);
}

export function unmountRecipes() {
  _mountSeq += 1;
  _viewSeq += 1;
  _items = [];
  _recipes = [];
  _activeId = null;
  _draft = null;
  const container = document.querySelector('[data-tab-panel="recipes"]');
  if (container) container.innerHTML = '';
}

function renderList(container, editor) {
  container.innerHTML = '';

  const header = el('div', { class: 'recipes-list-header' }, [
    el('h1', { class: 'recipes-list-title', text: 'Recipes' }),
    el('button', { class: 'btn primary small recipes-new-btn', text: '+ New' }),
  ]);
  header.lastChild.onclick = () => {
    _viewSeq += 1;
    _activeId = null;
    _draft = newRecipeDraft();
    renderEditor(editor, container);
  };

  const search = el('input', {
    type: 'search',
    class: 'recipes-filter-input',
    placeholder: 'Filter...',
  });
  const list = el('div', { class: 'recipes-list' });

  const paint = (term = '') => {
    list.innerHTML = '';
    const q = term.trim().toLowerCase();
    const matches = _recipes.filter((r) => !q || String(r.name || '').toLowerCase().includes(q));
    if (!matches.length) {
      list.append(el('div', {
        class: 'recipes-empty',
        text: q ? 'No recipes match this filter.' : 'No recipes yet. Select + New to define a product recipe.',
      }));
      return;
    }
    matches.forEach((r) => {
        const row = el('div', { class: 'recipe-row', role: 'button', tabindex: '0' }, [
          el('span', { class: 'recipe-row-name', text: r.name }),
          el('span', { class: 'recipe-row-arrow', text: '→' }),
        ]);
        if (r.id === _activeId) row.classList.add('active');
        const openRow = () => openRecipe(r.id, container, editor);
        row.onclick = openRow;
        row.addEventListener('keydown', (event) => {
          if (!['Enter', ' '].includes(event.key)) return;
          event.preventDefault();
          void openRow();
        });
        list.append(row);
      });
  };

  search.addEventListener('input', (e) => paint(e.target.value));
  paint();
  container.append(header, search, list);
}

function renderMessage(editor, text) {
  editor.innerHTML = '';
  editor.append(el('div', { class: 'recipes-empty', text }));
}

function renderEmpty(editor) {
  renderMessage(editor, 'Select a recipe to edit.');
}

function setStatus(statusEl, text = '', tone = 'neutral') {
  statusEl.textContent = text;
  statusEl.dataset.tone = tone;
}

function renderEditor(editor, leftPanel, savedMessage = '') {
  editor.innerHTML = '';
  if (!_draft) {
    renderEmpty(editor);
    return;
  }

  const status = el('div', { class: 'recipes-status', 'data-tone': 'neutral' });
  if (savedMessage) setStatus(status, savedMessage, 'success');

  const nameRow = el('div', { class: 'recipes-row' });
  const nameInput = el('input', {
    type: 'text',
    class: 'recipes-input recipes-input--grow',
    value: _draft.name,
  });
  nameInput.addEventListener('input', () => { _draft.name = nameInput.value; });
  nameRow.append(el('label', { class: 'recipes-row-label', text: 'Name' }), nameInput);

  const outputRow = el('div', { class: 'recipes-row recipes-row--wrap' });
  const outSel = el('select', { id: 'recipe-output', class: 'recipes-input recipes-input--grow' });
  outSel.append(el('option', {
    value: '',
    disabled: 'true',
    selected: _draft.output_item_id == null ? 'selected' : null,
  }, '-- Output product --'));
  itemChoices(_draft.output_item_id)
    .sort((a, b) => recipeItemSortKey(a, true).localeCompare(recipeItemSortKey(b, true)))
    .forEach((i) => outSel.append(el('option', { value: String(i.id) }, itemOptionLabel(i))));
  if (_draft.output_item_id != null) outSel.value = String(_draft.output_item_id);

  const outUomInput = el('select', {
    class: 'recipes-input recipes-input--uom',
  });
  const initialOutItem = findItem(_draft.output_item_id);
  setSelectOptions(outUomInput, uomOptionsForItem(initialOutItem), _draft.uom || initialOutItem?.uom || '', null);
  outUomInput.addEventListener('change', () => { _draft.uom = outUomInput.value; });

  outSel.addEventListener('change', () => {
    const parsed = parseInt(outSel.value, 10);
    _draft.output_item_id = Number.isFinite(parsed) ? parsed : null;
    const outItem = findItem(_draft.output_item_id);
    const preferred = _draft.uom || outItem?.uom || '';
    setSelectOptions(outUomInput, uomOptionsForItem(outItem), preferred, null);
    _draft.uom = outUomInput.value || '';
  });

  const outQtyInput = el('input', {
    type: 'text',
    class: 'recipes-input recipes-input--qty',
    value: _draft.quantity_decimal || '1',
  });
  outQtyInput.addEventListener('input', () => { _draft.quantity_decimal = outQtyInput.value; });

  outputRow.append(
    el('label', { class: 'recipes-row-label', text: 'Output Product' }),
    outSel,
    outQtyInput,
    outUomInput,
  );
  const outputHelp = el('div', { class: 'recipes-help' }, [
    'Product is the inventory item you build or sell. Recipe is the material list that makes it. Output product is the item this recipe adds to stock. If the product is not listed, create it in Inventory first.'
  ]);

  const flagsRow = el('div', { class: 'recipes-flags-row' });
  const archivedToggle = el('input', { type: 'checkbox' });
  archivedToggle.checked = _draft.archived === true;
  archivedToggle.addEventListener('change', () => { _draft.archived = archivedToggle.checked; });
  flagsRow.append(archivedToggle, el('span', { class: 'recipes-flag-label', text: 'Archived' }));

  const notes = el('textarea', { class: 'recipes-textarea', placeholder: 'Notes' });
  // A textarea takes its text from the property; a `value` attribute is ignored.
  notes.value = _draft.notes || '';
  notes.addEventListener('input', () => { _draft.notes = notes.value; });

  const itemsBox = el('div', { class: 'recipes-items-box' });
  const itemsHeader = el('div', { class: 'recipes-items-header' }, [
    el('h4', { class: 'recipes-items-title', text: 'Materials / Components' }),
    el('button', { class: 'btn small recipes-add-item-btn', text: '+ Add' }),
  ]);
  const itemsHelp = el('div', { class: 'recipes-help recipes-help--compact' }, [
    'Choose the raw materials or components consumed when this product is manufactured.'
  ]);

  const table = el('table', { class: 'recipes-items-table' });
  const thead = el('thead', { class: 'recipes-items-thead' }, el('tr', {}, [
    el('th', { class: 'recipes-th-left' }, 'Item'),
    el('th', { class: 'recipes-th-right' }, 'Quantity'),
    el('th', { class: 'recipes-th-right' }, 'UOM'),
    el('th', { class: 'recipes-th-center' }, 'Optional'),
    el('th', { class: 'recipes-th-actions' }, ''),
  ]));
  const tbody = el('tbody');
  table.append(thead, tbody);

  function renderItemRows() {
    tbody.innerHTML = '';
    _draft.items.forEach((ri, idx) => {
      const row = el('tr', { class: 'recipes-item-row' });

      const itemSel = el('select', { class: 'recipes-input recipes-input--full' });
      itemSel.append(el('option', {
        value: '',
        selected: ri.item_id == null ? 'selected' : null,
      }, '-- Select material/component --'));
      itemChoices(ri.item_id)
        .sort((a, b) => recipeItemSortKey(a, false).localeCompare(recipeItemSortKey(b, false)))
        .forEach((i) => itemSel.append(el('option', {
          value: String(i.id),
          selected: String(i.id) === String(ri.item_id) ? 'selected' : null,
        }, itemOptionLabel(i))));
      itemSel.addEventListener('change', () => {
        ri.item_id = itemSel.value ? Number(itemSel.value) : null;
        const meta = findItem(ri.item_id);
        const preferred = meta?.uom || ri.uom || '';
        setSelectOptions(uomInput, uomOptionsForItem(meta), preferred, '— Select —');
        ri.uom = uomInput.value;
      });

      const qtyInput = el('input', {
        type: 'text',
        class: 'recipes-input recipes-input--qty recipes-input--right',
        value: ri.quantity_decimal ?? '',
      });
      qtyInput.addEventListener('input', () => {
        ri.quantity_decimal = qtyInput.value;
      });

      const uomInput = el('select', {
        class: 'recipes-input recipes-input--uom',
      });
      const currentItem = findItem(ri.item_id);
      setSelectOptions(uomInput, uomOptionsForItem(currentItem), ri.uom ?? currentItem?.uom ?? '', '— Select —');
      uomInput.addEventListener('change', () => {
        ri.uom = uomInput.value;
      });

      const optBox = el('input', { type: 'checkbox' });
      optBox.checked = ri.optional === true;
      optBox.addEventListener('change', () => {
        ri.optional = optBox.checked;
      });

      const delBtn = el('button', { class: 'btn small recipes-del-item-btn', text: '✕' });
      delBtn.onclick = () => {
        _draft.items.splice(idx, 1);
        renderItemRows();
      };

      row.append(
        el('td', { class: 'recipes-td' }, itemSel),
        el('td', { class: 'recipes-td recipes-td-right' }, qtyInput),
        el('td', { class: 'recipes-td recipes-td-right' }, uomInput),
        el('td', { class: 'recipes-td recipes-td-center' }, optBox),
        el('td', { class: 'recipes-td recipes-td-right' }, delBtn),
      );
      tbody.append(row);
    });
  }

  itemsHeader.lastChild.onclick = () => {
    _draft.items.push(blankRecipeItem(_draft.items.reduce((next, it) => Math.max(next, it.sort + 1), 0)));
    renderItemRows();
  };

  renderItemRows();
  itemsBox.append(itemsHeader, itemsHelp, table);

  const actions = el('div', { class: 'recipes-actions' });
  const saveBtn = el('button', { class: 'btn primary recipes-save-btn', text: 'Save Recipe' });
  const deleteBtn = el('button', {
    id: 'recipe-delete',
    class: 'btn recipes-delete-btn',
    text: 'Delete',
  });
  deleteBtn.disabled = !_draft.id;

  function serializeDraft() {
    const nameVal = (_draft.name || '').trim();
    const outItemId = Number(_draft.output_item_id);
    const outQtyRaw = String(_draft.quantity_decimal || '').trim();
    const outQty = decimalString(outQtyRaw || '0');
    const outUom = String(_draft.uom || '').trim();
    const itemErrors = [];

    const notes = _draft.notes || '';

    const cleanedItems = (_draft.items || [])
      .map((it, idx) => {
        const itemId = Number(it.item_id);
        const qtyRaw = String(it.quantity_decimal || '').trim();
        const qty = decimalString(qtyRaw || '0');
        const uom = String(it.uom || '').trim();
        if (!Number.isInteger(itemId) || itemId <= 0) itemErrors.push(`Input row ${idx + 1}: select an item.`);
        if (!isStrictPositiveDecimal(qtyRaw)) itemErrors.push(`Input row ${idx + 1}: quantity must be a positive decimal.`);
        if (!uom) itemErrors.push(`Input row ${idx + 1}: UOM is required.`);
        return {
          item_id: itemId,
          quantity_decimal: qty,
          uom,
          optional: it.optional === true,
          sort: it.sort,
        };
      })
      .filter((it) => Number.isInteger(it.item_id) && it.item_id > 0 && Number(it.quantity_decimal) > 0 && it.uom);

    const errors = [];
    if (!nameVal) errors.push('Name is required.');
    if (!Number.isInteger(outItemId) || outItemId <= 0) errors.push('Choose the output product this recipe adds to stock.');
    if (!isStrictPositiveDecimal(outQtyRaw)) errors.push('Output quantity must be a positive decimal.');
    errors.push(...itemErrors);
    // Intentional UI policy: require at least one component row even though backend permits empty items.
    if (cleanedItems.length === 0) errors.push('Add at least one material or component with quantity and uom.');
    if (errors.length) throw new Error(errors.join(' '));

    const payload = {
      name: _draft.name === _draft.loadedName ? _draft.name : nameVal,
      output_item_id: outItemId,
      quantity_decimal: outQty,
      archived: !!_draft.archived,
      items: cleanedItems,
    };
    // On update an omitted note is kept and "" clears it.
    if (!_draft.id) payload.notes = notes.trim() || null;
    else if (notes !== _draft.loadedNotes) payload.notes = notes.trim();
    if (outUom) payload.uom = outUom;
    return payload;
  }

  saveBtn.onclick = async () => {
    setStatus(status, '', 'neutral');
    let payload;
    try {
      payload = serializeDraft();
    } catch (err) {
      setStatus(status, err?.message || 'Please complete required fields.', 'error');
      return;
    }

    // Fixed before the first await: by the time a reply arrives the user may be on another recipe.
    const draft = _draft;
    const mount = _mountSeq;
    const view = _viewSeq;
    try {
      await ensureToken();
      const saved = draft.id ? await RecipesAPI.update(draft.id, payload) : await RecipesAPI.create(payload);
      const detail = saved || await RecipesAPI.get(draft.id);
      // What is now stored, even if the refresh below fails.
      draft.id = detail.id;
      draft.loadedName = detail.name || '';
      draft.loadedNotes = detail.notes || '';
      await refreshData();
      if (mount !== _mountSeq) return;
      const next = view === _viewSeq ? await draftFromDetail(detail, draft.unlisted) : null;
      if (view !== _viewSeq) {
        renderList(leftPanel, editor);
        return;
      }
      _draft = next;
      _activeId = next.id;
      renderList(leftPanel, editor);
      // Redraw, so that the fields on screen write to the draft that the next save reads.
      renderEditor(editor, leftPanel, 'Saved');
    } catch (e) {
      setStatus(status, formatRecipeError(e), 'error');
    }
  };

  deleteBtn.onclick = async () => {
    if (!_draft?.id) return;
    if (!confirm('Delete this recipe? This cannot be undone.')) return;
    setStatus(status, '', 'neutral');
    deleteBtn.disabled = true;
    const resetLabel = deleteBtn.textContent;
    deleteBtn.textContent = 'Deleting...';
    const { id } = _draft;
    const mount = _mountSeq;
    // A save still in flight must not bring the deleted recipe back.
    const view = ++_viewSeq;
    try {
      await ensureToken();
      await RecipesAPI.delete(id);
      await refreshData();
      if (mount !== _mountSeq) return;
      if (view !== _viewSeq) {
        renderList(leftPanel, editor);
        return;
      }
      _activeId = null;
      _draft = null;
      renderList(leftPanel, editor);
      renderEmpty(editor);
      setStatus(status, 'Deleted', 'success');
    } catch (e) {
      setStatus(status, formatRecipeError(e, 'Unable to delete recipe. Please try again.'), 'error');
    } finally {
      deleteBtn.disabled = false;
      deleteBtn.textContent = resetLabel;
    }
  };

  actions.append(saveBtn, deleteBtn);
  editor.append(nameRow, outputRow, outputHelp, flagsRow, notes, itemsBox, actions, status);
}
