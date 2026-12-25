// Copyright (C) 2025-2026 True Good Craft
// SPDX-License-Identifier: AGPL-3.0-or-later
import { apiDelete, apiGet, apiPatch, apiPost, ensureToken } from '../api.js';

const JOB_STATUSES = ['draft', 'active', 'blocked', 'ready', 'done', 'cancelled'];
const LINE_TYPES = ['product', 'service', 'fee', 'note'];
const LINE_STATUSES = ['pending', 'produced', 'delivered', 'cancelled'];
const JOB_UOM_OPTIONS = ['ea', 'kg', 'g', 'mg', 'm', 'cm', 'mm', 'm2', 'cm2', 'mm2', 'l', 'ml', 'm3', 'cm3', 'mm3'];
const JOB_UOM_SET = new Set(JOB_UOM_OPTIONS);
const JOB_ERROR_MESSAGES = {
  uom_required: 'Choose a unit before saving a line with quantity.',
  invalid_uom: 'Choose a valid unit from the UOM list.',
  item_or_recipe_required_for_quantity: 'Product quantities need an item or recipe so BUS Core can validate the unit.',
  quantity_not_allowed_for_note_line: 'Note lines cannot have quantities. Use a product, service, or fee line for quantity.',
  quantity_decimal_must_be_positive: 'Quantity must be greater than zero.',
  invalid_quantity: 'Enter a valid quantity greater than zero.',
  invalid_job_line_type: 'Choose a valid line type.',
  invalid_job_line_status: 'Choose a valid line status.',
};

let state = newState();

function newState() {
  return {
    jobs: [],
    selectedId: null,
    selectedJob: null,
    contacts: [],
    items: [],
    recipes: [],
    invoices: [],
    search: '',
    status: '',
    lineEditId: null,
  };
}

function host() {
  return document.querySelector('[data-role="jobs-root"]');
}

function el(tag, attrs = {}, children = []) {
  const node = document.createElement(tag);
  Object.entries(attrs).forEach(([key, value]) => {
    if (value === null || value === undefined) return;
    if (key === 'class') node.className = value;
    else if (key === 'text') node.textContent = value;
    else if (key === 'disabled') node.disabled = !!value;
    else node.setAttribute(key, value);
  });
  (Array.isArray(children) ? children : [children]).forEach((child) => {
    if (child === null || child === undefined) return;
    node.append(child);
  });
  return node;
}

function safeError(error, fallback = 'Request failed.') {
  const detail = error?.payload?.detail ?? error?.data?.detail ?? error?.detail;
  const code = detail?.error || error?.payload?.error || error?.data?.error || error?.error;
  if (error?.status === 401) return 'Sign in again to view Jobs.';
  if (error?.status === 403) {
    if (code === 'writes_disabled') return 'Writes are disabled. Turn writes back on to save job changes.';
    return 'Your account does not have permission for that Jobs action.';
  }
  if (typeof detail === 'string') return JOB_ERROR_MESSAGES[detail] || detail.replaceAll('_', ' ');
  if (typeof code === 'string') return JOB_ERROR_MESSAGES[code] || code.replaceAll('_', ' ');
  if (typeof error?.message === 'string' && error.message && !error.message.includes('[object Object]')) {
    return error.message;
  }
  return fallback;
}

function toast(message, tone = 'ok') {
  const note = document.createElement('div');
  note.textContent = message;
  note.className = `jobs-toast jobs-toast--${tone === 'error' ? 'error' : 'ok'}`;
  document.body.appendChild(note);
  setTimeout(() => {
    note.classList.add('jobs-toast--hide');
    setTimeout(() => note.remove(), 280);
  }, 2200);
}

function moneyFromCents(cents) {
  const value = Number(cents || 0) / 100;
  return value.toLocaleString('en-CA', { style: 'currency', currency: 'CAD' });
}

function statusLabel(value) {
  const text = String(value || '');
  return text ? `${text[0].toUpperCase()}${text.slice(1)}` : '';
}

function setDirty(dirty) {
  window.BUS_UNSAVED?.set?.(dirty);
}

function confirmDiscard(message = 'Discard unsaved job changes?') {
  return window.BUS_UNSAVED?.confirmDiscard?.(message) ?? true;
}

function watchForm(form) {
  const markDirty = () => {
    form.dataset.busDirty = 'true';
    setDirty(true);
  };
  form.addEventListener('input', markDirty);
  form.addEventListener('change', markDirty);
}

function confirmOtherDirtyForms(form, message) {
  const otherDirty = Array.from(host()?.querySelectorAll('form[data-bus-dirty="true"]') || [])
    .some((candidate) => candidate !== form);
  return !otherDirty || confirmDiscard(message);
}

function linkedInvoiceForJob(jobId) {
  return state.invoices.find((invoice) => (
    String(invoice.job_id) === String(jobId) && invoice.status !== 'void'
  )) || null;
}

function centsFromMoney(value) {
  const raw = String(value ?? '').trim();
  if (!raw) return null;
  const numeric = Number(raw);
  if (!Number.isFinite(numeric)) return null;
  return Math.round(numeric * 100);
}

function formatDate(value) {
  if (!value) return 'No due date';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'No due date';
  return date.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}

function formatDateTime(value) {
  if (!value) return 'Unknown time';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'Unknown time';
  return date.toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
}

function dueTone(job) {
  if (!job?.due_date || ['done', 'cancelled'].includes(job.status)) return 'neutral';
  const due = new Date(job.due_date);
  if (Number.isNaN(due.getTime())) return 'neutral';
  const now = new Date();
  if (due < now) return 'danger';
  const soon = new Date(now);
  soon.setDate(now.getDate() + 7);
  return due <= soon ? 'warn' : 'neutral';
}

function contactName(id) {
  if (id === null || id === undefined || id === '') return 'No contact';
  const found = state.contacts.find((entry) => String(entry.id) === String(id));
  return found?.name || `Contact #${id}`;
}

function itemName(id) {
  if (id === null || id === undefined || id === '') return '';
  const found = state.items.find((entry) => String(entry.id) === String(id));
  return found?.name || `Item #${id}`;
}

function recipeName(id) {
  if (id === null || id === undefined || id === '') return '';
  const found = state.recipes.find((entry) => String(entry.id) === String(id));
  return found?.name || `Recipe #${id}`;
}

function parseOptionalInt(value) {
  const raw = String(value ?? '').trim();
  if (!raw) return null;
  const numeric = Number(raw);
  return Number.isInteger(numeric) && numeric > 0 ? numeric : null;
}

function selectOptions(values, selected, labeler = (value) => value) {
  return values.map((value) => {
    const opt = el('option', { value: String(value), text: labeler(value) });
    if (String(value) === String(selected ?? '')) opt.selected = true;
    return opt;
  });
}

function normalizeJobUom(value) {
  const raw = String(value || '').trim().toLowerCase();
  if (raw === 'mc') return 'ea';
  return raw;
}

function uomSelectOptions(selected) {
  const normalized = normalizeJobUom(selected);
  const options = [el('option', { value: '', text: 'Choose UOM' })];
  JOB_UOM_OPTIONS.forEach((value) => {
    const opt = el('option', { value, text: value });
    if (value === normalized) opt.selected = true;
    options.push(opt);
  });
  if (normalized && !JOB_UOM_SET.has(normalized)) {
    const opt = el('option', { value: normalized, text: `${normalized} (saved value)` });
    opt.selected = true;
    options.push(opt);
  }
  return options;
}

function quantityStepForUom(uom) {
  const normalized = normalizeJobUom(uom);
  if (!normalized || normalized === 'ea') return '1';
  return '0.001';
}

function selectedReference(select, entries) {
  return entries.find((entry) => String(entry.id) === String(select.value));
}

function defaultUomForLine(lineType, itemSelect, recipeSelect) {
  const item = selectedReference(itemSelect, state.items);
  if (item?.uom) return normalizeJobUom(item.uom);
  const recipe = selectedReference(recipeSelect, state.recipes);
  if (recipe?.uom) return normalizeJobUom(recipe.uom);
  return ['service', 'fee'].includes(lineType) ? 'ea' : '';
}

function referenceOptions(entries, selected, placeholder) {
  const options = [el('option', { value: '', text: placeholder })];
  entries.forEach((entry) => {
    const opt = el('option', { value: String(entry.id), text: entry.name || `#${entry.id}` });
    if (String(entry.id) === String(selected ?? '')) opt.selected = true;
    options.push(opt);
  });
  return options;
}

async function loadContacts() {
  const contacts = await apiGet('/app/contacts').catch(() => []);
  state.contacts = Array.isArray(contacts) ? contacts : [];
}

async function loadReferenceData() {
  const [items, recipes, invoices] = await Promise.all([
    apiGet('/app/items').catch(() => []),
    apiGet('/app/recipes').catch(() => []),
    apiGet('/app/invoices').catch(() => []),
  ]);
  await loadContacts();
  state.items = Array.isArray(items) ? items : [];
  state.recipes = Array.isArray(recipes) ? recipes : [];
  state.invoices = Array.isArray(invoices) ? invoices : [];
}

async function loadJobs({ keepSelection = true } = {}) {
  state.jobs = await apiGet('/app/jobs');
  if (!Array.isArray(state.jobs)) state.jobs = [];
  const selectedStillExists = state.jobs.some((job) => String(job.id) === String(state.selectedId));
  if (!keepSelection || !selectedStillExists) {
    state.selectedId = state.jobs[0]?.id ?? null;
  }
  if (state.selectedId) {
    await loadSelectedJob(state.selectedId, { rerender: false });
  } else {
    state.selectedJob = null;
  }
}

async function loadSelectedJob(jobId, { rerender = true } = {}) {
  state.selectedId = jobId;
  state.selectedJob = await apiGet(`/app/jobs/${jobId}`);
  if (rerender) render();
}

function filteredJobs() {
  const q = state.search.trim().toLowerCase();
  return state.jobs.filter((job) => {
    if (state.status && job.status !== state.status) return false;
    if (!q) return true;
    const haystack = [job.title, job.status, job.contact_display || contactName(job.contact_id)]
      .join(' ')
      .toLowerCase();
    return haystack.includes(q);
  });
}

function render() {
  const root = host();
  if (!root) return;
  root.className = 'jobs-shell';
  root.innerHTML = '';

  const header = el('section', { class: 'jobs-header card' }, [
    el('div', { class: 'jobs-heading' }, [
      el('h1', { text: 'Jobs' }),
      el('p', { text: 'Track work from request to ready/done without changing stock automatically.' }),
    ]),
    el('button', { class: 'btn primary jobs-new-btn', type: 'button', text: 'New Job', 'data-action': 'new-job' }),
  ]);

  const layout = el('div', { class: 'jobs-layout' }, [
    renderListPanel(),
    renderDetailPanel(),
  ]);

  root.append(header, layout);

  root.querySelector('[data-action="new-job"]')?.addEventListener('click', () => {
    if (!confirmDiscard()) return;
    state.selectedId = null;
    state.selectedJob = null;
    state.lineEditId = null;
    render();
  });
}

function renderListPanel() {
  const panel = el('section', { class: 'card jobs-list-panel' });
  const filters = el('div', { class: 'jobs-filters' });
  const search = el('input', {
    type: 'search',
    class: 'jobs-input jobs-search',
    placeholder: 'Search jobs or contacts...',
    value: state.search,
    'data-role': 'jobs-search',
  });
  const status = el('select', { class: 'jobs-input', 'data-role': 'jobs-status-filter' }, [
    el('option', { value: '', text: 'All statuses' }),
    ...selectOptions(JOB_STATUSES, state.status),
  ]);
  filters.append(search, status);

  const count = el('div', { class: 'jobs-list-count', text: `${filteredJobs().length} job${filteredJobs().length === 1 ? '' : 's'}` });
  const list = el('div', { class: 'jobs-list' });
  const rows = filteredJobs();
  if (!rows.length) {
    list.append(el('div', { class: 'jobs-empty' }, [
      el('strong', { text: 'No jobs yet.' }),
      el('p', { text: 'Create a draft job to capture work without affecting stock or finance.' }),
    ]));
  } else {
    rows.forEach((job) => list.append(renderJobRow(job)));
  }

  panel.append(filters, count, list);

  search.addEventListener('input', () => {
    if (!confirmDiscard('Filter jobs and discard unsaved changes?')) {
      search.value = state.search;
      return;
    }
    state.search = search.value;
    render();
  });
  status.addEventListener('change', () => {
    if (!confirmDiscard('Filter jobs and discard unsaved changes?')) {
      status.value = state.status;
      return;
    }
    state.status = status.value;
    render();
  });
  return panel;
}

function renderJobRow(job) {
  const row = el('button', { class: 'jobs-row', type: 'button', 'data-job-id': job.id });
  if (String(job.id) === String(state.selectedId)) row.classList.add('active');
  const due = dueTone(job);
  row.append(
    el('span', { class: 'jobs-row-title', text: job.title || `Job #${job.id}` }),
    el('span', { class: `jobs-badge jobs-badge--${job.status || 'draft'}`, text: statusLabel(job.status || 'draft') }),
    el('span', { class: `jobs-row-due jobs-row-due--${due}`, text: formatDate(job.due_date) }),
    el('span', { class: 'jobs-row-meta', text: job.contact_display || contactName(job.contact_id) }),
    el('span', { class: 'jobs-row-meta', text: `${job.line_count || 0} line${Number(job.line_count || 0) === 1 ? '' : 's'} | ${moneyFromCents(job.estimated_value_cents)}` }),
  );
  row.addEventListener('click', async () => {
    if (!confirmDiscard('Open another job and discard unsaved changes?')) return;
    try {
      state.lineEditId = null;
      await loadSelectedJob(job.id);
    } catch (error) {
      toast(safeError(error, 'Failed to load job.'), 'error');
    }
  });
  return row;
}

function renderDetailPanel() {
  const panel = el('section', { class: 'card jobs-detail-panel' });
  const job = state.selectedJob;
  if (!job) {
    panel.append(renderJobForm(null));
    return panel;
  }

  panel.append(
    renderJobForm(job),
    renderStatusControls(job),
    renderLinesSection(job),
    renderEventsSection(job),
  );
  return panel;
}

function renderJobForm(job) {
  const isNew = !job;
  const form = el('form', { class: 'jobs-form', 'data-role': 'job-form' });
  const title = el('input', {
    class: 'jobs-input',
    name: 'title',
    required: 'true',
    value: job?.title || '',
    placeholder: 'Job title',
  });
  const status = el('select', { class: 'jobs-input', name: 'status' }, selectOptions(JOB_STATUSES, job?.status || 'draft'));
  const contact = el('select', { class: 'jobs-input', name: 'contact_id' }, referenceOptions(state.contacts, job?.contact_id, 'No contact'));
  const contactTools = el('div', { class: 'jobs-contact-control' }, [
    contact,
    el('button', { class: 'btn secondary', type: 'button', text: '+ New Contact', 'data-action': 'jobs-new-contact' }),
  ]);
  const dueDate = el('input', {
    class: 'jobs-input',
    name: 'due_date',
    type: 'date',
    value: job?.due_date ? String(job.due_date).slice(0, 10) : '',
  });
  const priority = el('input', {
    class: 'jobs-input',
    name: 'priority',
    type: 'number',
    step: '1',
    value: String(job?.priority ?? 0),
  });
  const notes = el('textarea', {
    class: 'jobs-input jobs-textarea',
    name: 'notes',
    rows: '3',
    placeholder: 'Notes',
  });
  notes.value = job?.notes || '';

  const head = el('div', { class: 'jobs-detail-head' }, [
    el('div', {}, [
      el('h2', { text: isNew ? 'New Job' : 'Job Detail' }),
      el('p', { text: isNew ? 'Create a draft demand record. It will not change stock or finance.' : 'Edit job context. Status changes are handled separately below.' }),
    ]),
  ]);
  if (!isNew) {
    const linkedInvoice = linkedInvoiceForJob(job.id);
    const invoiceBtn = el('button', {
      class: 'btn secondary',
      type: 'button',
      text: linkedInvoice ? `Open ${linkedInvoice.invoice_number || 'Invoice'}` : 'Create Invoice',
      'data-action': 'create-job-invoice',
      disabled: !job?.contact_id,
      title: linkedInvoice
        ? 'Open the existing invoice linked to this job.'
        : (job?.contact_id ? 'Create a draft invoice from this job.' : 'Add a contact before invoicing this job.'),
    });
    head.append(invoiceBtn);
  }

  const grid = el('div', { class: 'jobs-form-grid' }, [
    field('Title', title),
    field('Contact', contactTools),
    field('Priority', priority),
    field('Due date', dueDate),
  ]);
  if (isNew) grid.append(field('Initial status', status));

  const error = el('div', { class: 'jobs-error hidden', 'data-role': 'job-form-error' });
  const actions = el('div', { class: 'jobs-action-row' }, [
    el('button', { class: 'btn primary', type: 'submit', text: isNew ? 'Create Job' : 'Save Job' }),
    ...(!isNew ? [el('span', { class: 'jobs-muted', text: `Created ${formatDateTime(job.created_at)}` })] : []),
  ]);

  form.append(head, grid, field('Notes', notes), error, actions);
  watchForm(form);
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    await saveJob(form, job);
  });
  form.querySelector('[data-action="create-job-invoice"]')?.addEventListener('click', async () => {
    if (!job?.id) return;
    if (!confirmDiscard('Open invoicing and discard unsaved job changes?')) return;
    try {
      const existingInvoice = linkedInvoiceForJob(job.id);
      if (existingInvoice?.id) {
        window.location.hash = `#/invoices/${encodeURIComponent(existingInvoice.id)}`;
        return;
      }
      const invoice = await apiPost(`/app/jobs/${job.id}/invoice`, {});
      toast('Draft invoice created from job.');
      if (invoice?.id) {
        window.location.hash = `#/invoices/${encodeURIComponent(invoice.id)}`;
      }
    } catch (error) {
      showFormError(form, safeError(error, 'Unable to create invoice from job.'));
    }
  });
  form.querySelector('[data-action="jobs-new-contact"]')?.addEventListener('click', () => {
    openJobContactModal({ form, contactSelect: contact, existingJob: job });
  });
  return form;
}

function field(label, control) {
  return el('label', { class: 'jobs-field' }, [
    el('span', { class: 'jobs-label', text: label }),
    control,
  ]);
}

function showFormError(form, message) {
  const banner = form.querySelector('[data-role$="error"], [data-role="job-form-error"]');
  if (!banner) return;
  banner.textContent = message;
  banner.classList.remove('hidden');
}

function hideFormError(form) {
  const banner = form.querySelector('[data-role$="error"], [data-role="job-form-error"]');
  if (!banner) return;
  banner.textContent = '';
  banner.classList.add('hidden');
}

async function saveJob(form, existingJob) {
  if (!confirmOtherDirtyForms(form, 'Save this job and discard unsaved line or note changes?')) return;
  const data = new FormData(form);
  const title = String(data.get('title') || '').trim();
  if (!title) {
    showFormError(form, 'Title is required.');
    return;
  }
  const payload = {
    title,
    contact_id: parseOptionalInt(data.get('contact_id')),
    priority: Number(data.get('priority') || 0),
    due_date: data.get('due_date') ? `${data.get('due_date')}T00:00:00` : null,
    notes: String(data.get('notes') || '').trim() || null,
  };
  try {
    let saved;
    if (existingJob?.id) {
      saved = await apiPatch(`/app/jobs/${existingJob.id}`, payload);
      toast('Job saved.');
    } else {
      saved = await apiPost('/app/jobs', { ...payload, status: String(data.get('status') || 'draft') });
      toast('Job created.');
    }
    state.selectedId = saved.id;
    state.selectedJob = saved;
    setDirty(false);
    await loadJobs({ keepSelection: true });
    render();
  } catch (error) {
    showFormError(form, safeError(error, 'Unable to save job.'));
  }
}

function openJobContactModal({ form, contactSelect, existingJob }) {
  const returnFocus = document.activeElement;
  const overlay = el('div', {
    class: 'contacts-modal',
    role: 'dialog',
    'aria-modal': 'true',
    'aria-labelledby': 'jobs-new-contact-title',
  });
  const box = el('div', { class: 'contacts-modal-box' });
  const name = el('input', {
    class: 'jobs-input',
    name: 'contact_name',
    required: 'true',
    placeholder: 'Name',
    autocomplete: 'name',
  });
  const contactInfo = el('input', {
    class: 'jobs-input',
    name: 'contact_info',
    placeholder: 'Email, phone, or preferred contact info',
    autocomplete: 'email',
  });
  const error = el('div', { class: 'jobs-error hidden', 'data-role': 'jobs-contact-error' });
  const save = el('button', { class: 'btn primary', type: 'submit', text: 'Create Contact' });
  const cancel = el('button', { class: 'btn secondary', type: 'button', text: 'Cancel' });
  const modalForm = el('form', { class: 'contacts-modal-form' }, [
    field('Name', name),
    field('Contact info', contactInfo),
    error,
    el('div', { class: 'contacts-modal-actions' }, [cancel, save]),
  ]);

  box.append(
    el('div', { class: 'contacts-modal-title-row' }, [
      el('div', { id: 'jobs-new-contact-title', class: 'contacts-modal-title', text: 'New Contact' }),
      el('button', { class: 'btn ghost', type: 'button', text: 'Close', 'data-action': 'close-contact-modal' }),
    ]),
    el('p', { class: 'contacts-modal-body', text: 'Create a contact and keep working in Jobs.' }),
    modalForm,
  );
  overlay.append(box);
  document.body.append(overlay);

  const close = () => {
    overlay.remove();
    returnFocus?.focus?.();
  };
  cancel.addEventListener('click', close);
  overlay.querySelector('[data-action="close-contact-modal"]')?.addEventListener('click', close);
  overlay.addEventListener('click', (event) => {
    if (event.target === overlay) close();
  });
  overlay.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') {
      event.preventDefault();
      close();
      return;
    }
    if (event.key !== 'Tab') return;
    const focusable = Array.from(overlay.querySelectorAll('button, input, select, textarea, [tabindex]:not([tabindex="-1"])'))
      .filter((control) => !control.disabled && control.getClientRects().length);
    if (!focusable.length) return;
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  });

  modalForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    hideFormError(modalForm);
    const contactNameValue = name.value.trim();
    const contactValue = contactInfo.value.trim();
    if (!contactNameValue) {
      showFormError(modalForm, 'Contact name is required.');
      name.focus();
      return;
    }

    save.disabled = true;
    try {
      const created = await apiPost('/app/contacts', {
        name: contactNameValue,
        contact: contactValue || null,
        is_vendor: false,
      });
      await loadContacts();
      const createdId = created?.id;
      contactSelect.replaceChildren(...referenceOptions(state.contacts, createdId, 'No contact'));

      if (existingJob?.id && createdId) {
        try {
          const updated = await apiPatch(`/app/jobs/${existingJob.id}`, { contact_id: createdId });
          state.selectedId = updated?.id || existingJob.id;
        } catch (linkError) {
          close();
          showFormError(
            form,
            `Contact "${contactNameValue}" was created, but it could not be linked to this job. Save Job to try linking it again. ${safeError(linkError, 'Unable to link contact.')}`,
          );
          toast('Contact created, but not linked.', 'error');
          return;
        }
        close();
        toast('Contact created and linked.');
        try {
          await loadJobs({ keepSelection: true });
          render();
        } catch (refreshError) {
          showFormError(form, safeError(refreshError, 'Contact was linked, but the job view could not refresh.'));
        }
        return;
      }

      close();
      toast('Contact created and selected.');
    } catch (error) {
      showFormError(modalForm, safeError(error, 'Unable to create contact.'));
      save.disabled = false;
    }
  });

  name.focus();
}

function renderStatusControls(job) {
  const wrap = el('section', { class: 'jobs-section jobs-status-section' });
  wrap.append(
    el('div', { class: 'jobs-section-head' }, [
      el('h3', { text: 'Job status' }),
      el('p', { text: 'Status only. No stock, payment, production, reservation, or delivery changes happen here.' }),
    ]),
  );
  const buttons = el('div', { class: 'jobs-status-buttons' });
  JOB_STATUSES.forEach((status) => {
    const btn = el('button', { class: 'jobs-status-btn', type: 'button', text: statusLabel(status), 'data-status': status });
    btn.classList.toggle('active', job.status === status);
    btn.addEventListener('click', async () => {
      if (job.status === status) return;
      if (!confirmDiscard('Change job status and discard unsaved edits?')) return;
      try {
        state.selectedJob = await apiPost(`/app/jobs/${job.id}/status`, { status });
        await loadJobs({ keepSelection: true });
        render();
        toast('Job status updated.');
      } catch (error) {
        toast(safeError(error, 'Unable to update job status.'), 'error');
      }
    });
    buttons.append(btn);
  });
  wrap.append(buttons);
  return wrap;
}

function renderLinesSection(job) {
  const section = el('section', { class: 'jobs-section' }, [
    el('div', { class: 'jobs-section-head' }, [
      el('h3', { text: 'Lines' }),
      el('p', { text: 'Requested products, services, fees, and notes. Lines do not reserve stock or start production.' }),
    ]),
  ]);
  const list = el('div', { class: 'jobs-lines-list' });
  const lines = Array.isArray(job.lines) ? job.lines : [];
  if (!lines.length) {
    list.append(el('div', { class: 'jobs-empty jobs-empty--compact', text: 'No lines yet.' }));
  } else {
    lines.forEach((line) => list.append(renderLineRow(job, line)));
  }
  section.append(list, renderLineForm(job));
  return section;
}

function renderLineRow(job, line) {
  const row = el('div', { class: 'jobs-line-row' });
  const refs = [itemName(line.item_id), recipeName(line.recipe_id)].filter(Boolean).join(' | ') || 'No item or recipe link';
  row.append(
    el('div', { class: 'jobs-line-main' }, [
      el('strong', { text: line.description || 'Line' }),
      el('span', { text: refs }),
      el('span', { text: `${line.line_type || 'line'} | ${line.status || 'pending'}${line.display_uom ? ` | uom ${line.display_uom}` : ''}` }),
    ]),
    el('div', { class: 'jobs-line-value', text: line.unit_price_cents == null ? '-' : moneyFromCents(line.unit_price_cents) }),
  );
  const actions = el('div', { class: 'jobs-line-actions' }, [
    el('button', { type: 'button', class: 'btn small', text: 'Edit' }),
    el('button', { type: 'button', class: 'btn small danger', text: 'Delete' }),
  ]);
  actions.children[0].addEventListener('click', () => {
    if (!confirmDiscard('Edit this line and discard other unsaved changes?')) return;
    state.lineEditId = line.id;
    render();
  });
  actions.children[1].addEventListener('click', async () => {
    if (!confirm('Delete this job line? This only removes it from the job.')) return;
    try {
      await apiDelete(`/app/jobs/${job.id}/lines/${line.id}`);
      await loadSelectedJob(job.id, { rerender: false });
      await loadJobs({ keepSelection: true });
      render();
      toast('Line deleted.');
    } catch (error) {
      toast(safeError(error, 'Unable to delete line.'), 'error');
    }
  });
  row.append(actions);
  return row;
}

function renderLineForm(job) {
  const editing = (job.lines || []).find((line) => String(line.id) === String(state.lineEditId));
  const form = el('form', { class: 'jobs-line-form', 'data-role': 'job-line-form' });
  const lineType = el('select', { class: 'jobs-input', name: 'line_type' }, selectOptions(LINE_TYPES, editing?.line_type || 'product'));
  const description = el('input', {
    class: 'jobs-input',
    name: 'description',
    required: 'true',
    value: editing?.description || '',
    placeholder: 'Description',
  });
  const itemSelect = el('select', { class: 'jobs-input', name: 'item_id' }, referenceOptions(state.items, editing?.item_id, 'No item'));
  const recipeSelect = el('select', { class: 'jobs-input', name: 'recipe_id' }, referenceOptions(state.recipes, editing?.recipe_id, 'No recipe'));
  const quantity = el('input', {
    class: 'jobs-input',
    name: 'quantity_decimal',
    type: 'number',
    min: '0',
    step: quantityStepForUom(editing?.display_uom),
    placeholder: editing ? 'Leave blank to keep quantity' : 'Optional quantity',
  });
  const uom = el('select', { class: 'jobs-input', name: 'uom' }, uomSelectOptions(editing?.display_uom));
  const price = el('input', {
    class: 'jobs-input',
    name: 'unit_price',
    type: 'number',
    min: '0',
    step: '0.01',
    value: editing?.unit_price_cents != null ? String(Number(editing.unit_price_cents) / 100) : '',
    placeholder: 'Unit price',
  });
  const status = el('select', { class: 'jobs-input', name: 'status' }, selectOptions(LINE_STATUSES, editing?.status || 'pending'));
  const error = el('div', { class: 'jobs-error hidden', 'data-role': 'line-form-error' });

  const syncLineQuantityControls = ({ preferReference = false } = {}) => {
    const type = String(lineType.value || 'product');
    if (type === 'note') {
      quantity.value = '';
      uom.value = '';
      quantity.disabled = true;
      uom.disabled = true;
      quantity.step = '1';
      return;
    }
    quantity.disabled = false;
    uom.disabled = false;
    const preferred = defaultUomForLine(type, itemSelect, recipeSelect);
    if ((preferReference || !uom.value) && preferred) uom.value = preferred;
    quantity.step = quantityStepForUom(uom.value || preferred);
  };

  lineType.addEventListener('change', () => syncLineQuantityControls());
  itemSelect.addEventListener('change', () => syncLineQuantityControls({ preferReference: true }));
  recipeSelect.addEventListener('change', () => syncLineQuantityControls({ preferReference: true }));
  uom.addEventListener('change', () => {
    quantity.step = quantityStepForUom(uom.value);
  });
  syncLineQuantityControls();

  form.append(
    el('div', { class: 'jobs-form-subhead' }, [
      el('h4', { text: editing ? 'Edit line' : 'Add line' }),
      el('p', { text: 'Quantity is sent as entered. BUS Core stores the backend base quantity.' }),
    ]),
    el('div', { class: 'jobs-line-form-grid' }, [
      field('Type', lineType),
      field('Description', description),
      field('Item', itemSelect),
      field('Recipe', recipeSelect),
      field('Quantity', quantity),
      field('UOM', uom),
      field('Unit price', price),
      field('Line status', status),
    ]),
    error,
    el('div', { class: 'jobs-action-row' }, [
      el('button', { class: 'btn primary', type: 'submit', text: editing ? 'Save Line' : 'Add Line' }),
      ...(editing ? [el('button', { class: 'btn', type: 'button', text: 'Cancel', 'data-action': 'cancel-line-edit' })] : []),
    ]),
  );

  form.querySelector('[data-action="cancel-line-edit"]')?.addEventListener('click', () => {
    if (!confirmDiscard('Cancel line editing and discard changes?')) return;
    state.lineEditId = null;
    render();
  });
  watchForm(form);
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    await saveLine(job, form, editing);
  });
  return form;
}

async function saveLine(job, form, editing) {
  if (!confirmOtherDirtyForms(form, 'Save this line and discard other unsaved job changes?')) return;
  hideFormError(form);
  const data = new FormData(form);
  const description = String(data.get('description') || '').trim();
  if (!description) {
    showFormError(form, 'Description is required.');
    return;
  }
  const quantity = String(data.get('quantity_decimal') || '').trim();
  const lineType = String(data.get('line_type') || 'product');
  const uom = normalizeJobUom(data.get('uom'));
  const hasItem = !!parseOptionalInt(data.get('item_id'));
  const hasRecipe = !!parseOptionalInt(data.get('recipe_id'));
  if (lineType === 'note' && quantity) {
    showFormError(form, JOB_ERROR_MESSAGES.quantity_not_allowed_for_note_line);
    return;
  }
  if (quantity && !uom) {
    showFormError(form, JOB_ERROR_MESSAGES.uom_required);
    return;
  }
  if (uom && !JOB_UOM_SET.has(uom)) {
    showFormError(form, JOB_ERROR_MESSAGES.invalid_uom);
    return;
  }
  if (quantity && ['service', 'fee'].includes(lineType) && !hasItem && !hasRecipe && uom !== 'ea') {
    showFormError(form, 'Service and fee quantities without an item or recipe must use ea.');
    return;
  }
  const payload = {
    line_type: lineType,
    description,
    item_id: hasItem ? parseOptionalInt(data.get('item_id')) : null,
    recipe_id: hasRecipe ? parseOptionalInt(data.get('recipe_id')) : null,
    unit_price_cents: centsFromMoney(data.get('unit_price')),
    status: String(data.get('status') || 'pending'),
  };
  if (quantity) {
    payload.quantity_decimal = quantity;
    payload.uom = uom;
  } else if (!editing && uom) {
    payload.uom = uom;
  }
  try {
    if (editing?.id) {
      await apiPatch(`/app/jobs/${job.id}/lines/${editing.id}`, payload);
      toast('Line saved.');
    } else {
      await apiPost(`/app/jobs/${job.id}/lines`, payload);
      toast('Line added.');
    }
    state.lineEditId = null;
    setDirty(false);
    await loadSelectedJob(job.id, { rerender: false });
    await loadJobs({ keepSelection: true });
    render();
  } catch (error) {
    showFormError(form, safeError(error, 'Unable to save line.'));
  }
}

function renderEventsSection(job) {
  const section = el('section', { class: 'jobs-section' }, [
    el('div', { class: 'jobs-section-head' }, [
      el('h3', { text: 'Timeline' }),
      el('p', { text: 'Manual notes and job memory only. Source records stay authoritative where they belong.' }),
    ]),
  ]);
  const timeline = el('div', { class: 'jobs-timeline' });
  const events = Array.isArray(job.events) ? job.events : [];
  if (!events.length) {
    timeline.append(el('div', { class: 'jobs-empty jobs-empty--compact', text: 'No events yet.' }));
  } else {
    events.forEach((event) => {
      timeline.append(el('div', { class: 'jobs-event' }, [
        el('span', { class: 'jobs-event-time', text: formatDateTime(event.created_at) }),
        el('strong', { text: event.event_type || 'note' }),
        el('p', { text: event.message || '' }),
      ]));
    });
  }
  section.append(timeline, renderEventForm(job));
  return section;
}

function renderEventForm(job) {
  const form = el('form', { class: 'jobs-event-form', 'data-role': 'job-event-form' });
  const message = el('textarea', {
    class: 'jobs-input jobs-textarea',
    name: 'message',
    rows: '2',
    required: 'true',
    placeholder: 'Add a job note...',
  });
  const error = el('div', { class: 'jobs-error hidden', 'data-role': 'event-form-error' });
  form.append(
    field('New note', message),
    error,
    el('div', { class: 'jobs-action-row' }, [
      el('button', { class: 'btn primary', type: 'submit', text: 'Add Note' }),
    ]),
  );
  watchForm(form);
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!confirmOtherDirtyForms(form, 'Add this note and discard other unsaved job changes?')) return;
    const text = String(new FormData(form).get('message') || '').trim();
    if (!text) {
      showFormError(form, 'Message is required.');
      return;
    }
    try {
      await apiPost(`/app/jobs/${job.id}/events`, { event_type: 'note', message: text });
      setDirty(false);
      await loadSelectedJob(job.id, { rerender: false });
      render();
      toast('Note added.');
    } catch (error) {
      showFormError(form, safeError(error, 'Unable to add note.'));
    }
  });
  return form;
}

async function initialRender(root) {
  root.className = 'jobs-shell';
  root.innerHTML = '<div class="card jobs-loading">Loading jobs...</div>';
  try {
    await ensureToken();
    await loadReferenceData();
    await loadJobs({ keepSelection: true });
    render();
  } catch (error) {
    renderJobsLoadError(root, error);
  }
}

export function renderJobsLoadError(root, error) {
  root.replaceChildren(
    el('div', { class: 'card jobs-load-error' }, [
      el('h2', { text: 'Jobs unavailable' }),
      el('p', { text: safeError(error, 'Unable to load Jobs.') }),
    ]),
  );
}

export async function mountJobs() {
  const root = host();
  if (!root) return;
  state = newState();
  await initialRender(root);
}

export function unmountJobs() {
  setDirty(false);
  const root = host();
  if (root) root.innerHTML = '';
  state = newState();
}

export default mountJobs;
