#!/usr/bin/env bash
# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later

set -euo pipefail
docker compose up -d --wait
if command -v open >/dev/null 2>&1; then
  open "http://localhost:8765/ui/shell.html"
else
  xdg-open "http://localhost:8765/ui/shell.html" >/dev/null 2>&1 || true
fi
