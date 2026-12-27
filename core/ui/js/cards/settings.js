// Copyright (C) 2025-2026 True Good Craft
// SPDX-License-Identifier: AGPL-3.0-or-later
import { apiGet, apiPost, ensureToken } from '../api.js';
import { mountAdmin } from './admin.js';
import { THEME_OPTIONS, applyTheme, getStoredThemeValue, normalizeTheme } from '../theme.js';

export async function settingsCard(el) {
  el.innerHTML = '<div class="settings-loading">Loading settings...</div>';

  let config = {};
  try {
    await ensureToken();
    config = await apiGet('/app/config');
  } catch (e) {
    console.error('Failed to load config', e);
    el.innerHTML = `
      <div class="card">
        <div class="card-title">Error</div>
        <p>Failed to load settings. Ensure server is running.</p>
      </div>`;
    return;
  }

  const launcher = config.launcher || {};
  const ui = config.ui || {};
  const backup = config.backup || {};
  const updates = config.updates || {};
  const telemetry = config.telemetry || {};
  const updatesEnabledAtLoad = updates.enabled !== false;
  const startupChecksEnabledAtLoad = updates.check_on_startup !== false;
  let systemState = {};
  try {
    systemState = await apiGet('/app/system/state');
  } catch (e) {
    console.warn('Failed to load system state for settings', e);
  }
  const isDemoMode = systemState?.bus_mode === 'demo';
  const onboardingHelp = isDemoMode
    ? 'Restart the demo onboarding walkthrough from Settings.'
    : 'Demo onboarding is only available in demo mode. For live-shop setup, open Getting Started.';
  const onboardingAction = isDemoMode ? 'Run demo onboarding' : 'Open Getting Started';

  el.innerHTML = '';
  const root = document.createElement('div');
  root.className = 'card settings-shell';

  root.innerHTML = `
    <header class="settings-page-header">
      <h1 class="card-title settings-page-title">Settings</h1>
      <p class="settings-page-kicker">Configure system behavior, updates, and recovery controls.</p>
    </header>

    <section class="settings-primary-section">
      <div class="settings-section-head">
        <h2 class="settings-section-title">Primary Settings</h2>
      </div>

      <div class="settings-grid settings-grid--primary">
      <div class="settings-card settings-card--primary">
        <h3>System</h3>
        <label for="setting-theme" class="settings-label">Theme</label>
        <select id="setting-theme" class="settings-select">
          ${THEME_OPTIONS.map((theme) => `<option value="${theme.value}">${theme.label}</option>`).join('')}
        </select>
        <p class="settings-subtext">Theme selection is local to this browser and applies immediately.</p>
        <label class="settings-label">Launcher Behavior</label>
        <div class="settings-stack">
          <label class="settings-check-row">
            <input type="checkbox" id="setting-start-tray" class="settings-check">
            <span>Start in Tray (do not open browser on launch)</span>
          </label>
        </div>
      </div>

      <div class="settings-card settings-card--primary">
        <h3>Updates</h3>
        <div class="settings-stack">
          <label class="settings-check-row">
            <input type="checkbox" id="setting-updates-enabled" class="settings-check">
            <span>Enable update checks</span>
          </label>
          <p class="settings-subtext">Startup checks run once per launch. Version status and manual "Check now" live in the sidebar.</p>
        </div>
      </div>

      <div class="settings-card settings-card--primary">
        <h3>Interface</h3>
        <label class="settings-check-row settings-check-row-strong">
          <input type="checkbox" data-role="american-mode" class="settings-check">
          <span>American mode (Imperial units)</span>
        </label>
        <p class="sub settings-subtext">Show inches/feet, ounces, and fluid ounces in the UI. Values are converted to metric before saving.</p>
      </div>

      <div class="settings-card settings-card--primary">
        <h3>Privacy &amp; telemetry</h3>
        <p class="settings-subtext">Optional events include app version, channel, OS category, event name, ID and time, first-use milestones, updates, reliability, and repeated restore attempts, restore completions and import successes or failures. No persistent installation ID or business content is included.</p>
        <p class="settings-subtext">Turning this off stops new events and new delivery batches. An active batch may continue. Clearing pending and failed events is best effort. Counters remain.</p>
        <p id="telemetry-preference-status" role="status"></p>
        <div id="telemetry-actions" hidden>
          <button type="button" class="btn btn-secondary" id="setting-telemetry-disabled">Don't share</button>
          <button type="button" class="btn btn-primary" id="setting-telemetry-enabled">Share limited telemetry</button>
        </div>
        <p class="settings-subtext"><a href="https://buscore.ca/telemetry" target="_blank" rel="noopener noreferrer">Read about telemetry</a></p>
      </div>

      <div class="settings-card settings-card--primary">
        <h3>Managed BUS</h3>
        <p class="settings-subtext">Have TGC manage BUS for you. True Good Craft can host, update, back up, monitor, and support BUS Core. The free self-managed application remains complete.</p>
        <p class="settings-subtext"><a href="https://buscore.ca/managed-bus-inquiry?src=buscore-settings&amp;utm_source=bus-core&amp;utm_medium=app-link&amp;utm_campaign=managed-bus" target="_blank" rel="noopener noreferrer">Discuss TGC Managed BUS</a></p>
      </div>

      <div class="settings-card settings-card--primary">
        <h3>Data Management</h3>
        <label for="setting-backup-dir" class="settings-label">Backup Directory</label>
        <input type="text" id="setting-backup-dir" readonly class="settings-input-readonly" value="">
        <div class="settings-help-text">To change this path, edit %LOCALAPPDATA%\\BUSCore\\config.json directly.</div>
      </div>
      </div>

      <div class="settings-save-row">
        <button id="btn-save" class="btn btn-primary settings-btn-save">Save Changes</button>
        <span id="save-feedback" class="settings-save-feedback">Saved. Restart required for launcher changes.</span>
      </div>
    </section>

    <section class="settings-operational-section">
      <div class="settings-section-head settings-section-head--operational">
        <h2 class="settings-section-title">Operational Controls</h2>
      </div>

      <div class="settings-card settings-card--operational">
        <h3 class="settings-section-title">Onboarding</h3>
        <p class="settings-subtext">${onboardingHelp}</p>
        <div class="settings-action-row">
          <button type="button" data-action="run-onboarding" class="btn btn-secondary">${onboardingAction}</button>
        </div>
      </div>

      <div class="settings-card settings-card--operational">
        <h3 class="settings-section-title">Security</h3>
        <p class="settings-subtext">Claim owner setup, current user, users, roles, sessions, and audit controls are available from Security when permitted.</p>
        <div class="settings-action-row">
          <a class="btn btn-secondary" href="#/security">Open Security</a>
        </div>
      </div>

      <div class="settings-card settings-card--operational">
        <h3 class="settings-section-title">Administration</h3>
        <div data-role="admin-section" class="settings-admin-host"></div>
      </div>
    </section>
  `;

  el.appendChild(root);

  const americanToggle = root.querySelector('[data-role="american-mode"]');
  if (americanToggle) {
    americanToggle.checked = !!(window.BUS_UNITS && window.BUS_UNITS.american);
    americanToggle.addEventListener('change', () => {
      if (window.BUS_UNITS) window.BUS_UNITS.american = americanToggle.checked;
    });
  }

  root.querySelector('[data-action="run-onboarding"]')?.addEventListener('click', () => {
    if (!isDemoMode) {
      window.open('https://github.com/True-Good-Craft/TGC-BUS-Core/wiki/Getting-Started', '_blank', 'noopener,noreferrer');
      return;
    }
    try {
      if (window.BUS_ONBOARDING?.clear) {
        window.BUS_ONBOARDING.clear();
      } else {
        localStorage.removeItem('bus.onboarding.completed');
      }
    } catch {}
    window.location.hash = '#/welcome';
  });

  const adminHost = root.querySelector('[data-role="admin-section"]');
  if (adminHost) {
    mountAdmin(adminHost);
  }

  // Populate
  const themeSelect = root.querySelector('#setting-theme');
  const configuredTheme = ui.theme || ui.style || ui.themeVariant;
  const selectedTheme = normalizeTheme(getStoredThemeValue() || configuredTheme);
  themeSelect.value = selectedTheme;
  applyTheme(selectedTheme, { persist: false });

  root.querySelector('#setting-start-tray').checked = !!launcher.auto_start_in_tray;
  root.querySelector('#setting-backup-dir').value = backup.default_directory || '';
  root.querySelector('#setting-updates-enabled').checked = updatesEnabledAtLoad;
  const canManage = window.BUS_AUTH?.hasPermission?.('settings.manage') === true;
  const status = root.querySelector('#telemetry-preference-status');
  const actions = root.querySelector('#telemetry-actions');
  const share = root.querySelector('#setting-telemetry-enabled');
  const decline = root.querySelector('#setting-telemetry-disabled');
  actions.hidden = !canManage;
  function showPreference(enabled) {
    status.textContent = enabled === null ? 'No choice recorded. Sharing is off.'
      : enabled ? 'Sharing is on.' : 'Sharing is off.';
    if (!canManage) status.textContent += ' Only settings managers can change this choice.';
    share.disabled = enabled === true;
    decline.disabled = enabled === false;
  }
  showPreference(telemetry.disclosure_acknowledged === true ? telemetry.enabled === true : null);
  async function chooseTelemetry(enabled) {
    if (!canManage) return;
    share.disabled = decline.disabled = true;
    try {
      const result = await apiPost('/app/telemetry/preference', { enabled });
      showPreference(result.enabled);
    } catch {
      status.textContent = 'Could not confirm the telemetry choice. Retry or reload Settings.';
      share.disabled = decline.disabled = false;
    }
  }
  share.addEventListener('click', () => chooseTelemetry(true));
  decline.addEventListener('click', () => chooseTelemetry(false));

  // Handlers
  const btnSave = root.querySelector('#btn-save');
  btnSave.disabled = !canManage;
  const feedback = root.querySelector('#save-feedback');

  themeSelect?.addEventListener('change', () => {
    applyTheme(themeSelect.value);
  });

  btnSave.onclick = async () => {
    btnSave.disabled = true;
    const originalText = btnSave.textContent;
    btnSave.textContent = 'Saving...';

    const autoUpdatesEnabled = root.querySelector('#setting-updates-enabled').checked;
    const checkOnStartup = autoUpdatesEnabled
      ? (updatesEnabledAtLoad ? startupChecksEnabledAtLoad : true)
      : false;

    const payload = {
      ui: {
        theme: ui.theme || 'system',
      },
      launcher: {
        auto_start_in_tray: root.querySelector('#setting-start-tray').checked,
      },
      updates: {
        enabled: autoUpdatesEnabled,
        check_on_startup: checkOnStartup,
      },
    };

    try {
      await ensureToken();
      const res = await apiPost('/app/config', payload);
      if (res.ok) {
        feedback.style.opacity = '1';
        setTimeout(() => { feedback.style.opacity = '0'; }, 4000);
      }
    } catch (e) {
      console.error(e);
      alert('Failed to save settings.');
    } finally {
      btnSave.disabled = false;
      btnSave.textContent = originalText;
    }
  };
}
