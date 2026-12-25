# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later

# Start containers and wait until they're healthy (requires HEALTHCHECK)
docker compose up -d --wait
# Open the UI page
Start-Process "http://localhost:8765/ui/shell.html"
