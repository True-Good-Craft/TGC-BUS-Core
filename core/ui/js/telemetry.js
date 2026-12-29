// Copyright (C) 2025-2026 True Good Craft
// SPDX-License-Identifier: AGPL-3.0-or-later

import { apiGet, apiPost } from './api.js';

async function saveChoice(enabled) {
  await apiPost('/app/telemetry/preference', { enabled: !!enabled });
}

export async function showTelemetryDisclosureIfNeeded() {
  if (!window.BUS_AUTH?.hasPermission?.('settings.manage')) return;
  let config;
  try {
    config = await apiGet('/app/config');
  } catch {
    return;
  }
  const telemetry = config?.telemetry || {};
  if (telemetry.disclosure_acknowledged === true) return;

  const dialog = document.createElement('dialog');
  dialog.setAttribute('aria-labelledby', 'telemetry-disclosure-title');
  dialog.style.maxWidth = '620px';
  dialog.style.padding = '1.5rem';
  dialog.innerHTML = `
    <h2 id="telemetry-disclosure-title">Help improve BUS Core</h2>
    <p>BUS Core can send limited technical and product-usage events: app version, release channel, operating-system category, one-time successful feature-use milestones, update results, reliability events, and repeated restore attempts, restore completions and import successes or failures. Events include a name, ID and timestamp.</p>
    <p>It does not send customers, suppliers, employees, item or recipe names, invoice contents, email addresses, documents, file paths, financial values, quantities, database records, usernames, or machine fingerprints.</p>
    <p>Telemetry is optional. Settings managers can change it later. Opting out stops new batches. An active batch may continue and cleanup is best effort. <a href="https://buscore.ca/telemetry" target="_blank" rel="noopener noreferrer">Read about telemetry</a>.</p>
    <p role="alert"></p>
    <div style="display:flex;gap:.75rem;justify-content:flex-end;flex-wrap:wrap">
      <button type="button" class="btn btn-secondary" data-choice="off">Don't share</button>
      <button type="button" class="btn btn-primary" data-choice="on">Share limited telemetry</button>
    </div>`;
  document.body.appendChild(dialog);

  await new Promise((resolve) => {
    const buttons = dialog.querySelectorAll('[data-choice]');
    for (const button of buttons) {
      button.addEventListener('click', async () => {
        buttons.forEach(item => { item.disabled = true; });
        try {
          await saveChoice(button.dataset.choice === 'on');
          dialog.close();
        } catch {
          dialog.querySelector('[role="alert"]').textContent =
            'Could not confirm your choice. Retry or press Escape to continue.';
          buttons.forEach(item => { item.disabled = false; });
        }
      });
    }
    dialog.addEventListener('close', () => {
      dialog.remove();
      resolve();
    }, { once: true });
    if (typeof dialog.showModal === 'function') {
      dialog.showModal();
    } else {
      saveChoice(window.confirm('Share optional usage, update and reliability events, including repeated restore attempts and outcomes and import results? Change this later in Settings.'))
        .catch(() => window.alert('Could not confirm your choice. Retry in Settings.'))
        .finally(resolve);
    }
  });
  dialog.remove();
}
