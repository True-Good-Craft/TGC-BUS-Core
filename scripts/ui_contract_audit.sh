#!/usr/bin/env bash
# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later

# Wrapper only. The rules, report and exit codes live in ui_contract_audit.py.
set -u

source_path="${BASH_SOURCE[0]//\\//}"
case "$source_path" in
  */*) source_dir="${source_path%/*}" ;;
  *) source_dir="." ;;
esac
SCRIPT_DIR="$(cd "$source_dir" && pwd)" || exit 2
ROOT_DIR="${SCRIPT_DIR%/*}"

for python in "$ROOT_DIR/.venv/bin/python" "$ROOT_DIR/.venv/Scripts/python.exe" python3 python; do
  if "$python" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1; then
    "$python" "$SCRIPT_DIR/ui_contract_audit.py"
    status=$?
    case "$status" in
      0 | 1) exit "$status" ;;
      *) exit 2 ;;
    esac
  fi
done

echo 'UI contract audit could not run: Python 3.9 or newer was not found in .venv or on PATH.' >&2
exit 2
