// Copyright (C) 2025-2026 True Good Craft
// SPDX-License-Identifier: AGPL-3.0-or-later
import { apiDelete, apiGet, apiPost, apiPut } from '../api.js';

export const RecipesAPI = {
  async list() {
    return apiGet('/app/recipes');
  },
  async get(id) {
    return apiGet(`/app/recipes/${encodeURIComponent(id)}`);
  },
  async create(payload) {
    // { name: string, output_item_id?: number }
    return apiPost('/app/recipes', payload);
  },
  async update(id, payload) {
    // Partial update: omitted fields are kept; a supplied items list replaces all components.
    return apiPut(`/app/recipes/${encodeURIComponent(id)}`, payload);
  },
  async delete(id) {
    return apiDelete(`/app/recipes/${encodeURIComponent(id)}`);
  },
  async run() {
    throw new Error('RecipesAPI.run is deprecated. Use canonical.manufactureRecipe() via the canonical API module.');
  },

};
