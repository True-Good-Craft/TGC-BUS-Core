# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later

# Wrapper only. The rules, report and exit codes live in ui_contract_audit.py.
# Native tool output must not turn into a PowerShell error; exit codes are checked instead.
$ErrorActionPreference = 'Continue'
$code = 2

try {
  $Root = Split-Path -Parent $PSScriptRoot
  $candidates = @(
    (Join-Path $Root '.venv\Scripts\python.exe'),
    (Join-Path $Root '.venv/bin/python'),
    'python',
    'python3'
  )
  $python = $null
  foreach ($candidate in $candidates) {
    $command = Get-Command $candidate -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($null -eq $command) { continue }
    $global:LASTEXITCODE = 1
    try { & $command.Source -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' *> $null } catch { continue }
    if ($global:LASTEXITCODE -eq 0) { $python = $command.Source; break }
  }

  if ($null -eq $python) {
    [Console]::Error.WriteLine('UI contract audit could not run: Python 3.9 or newer was not found in .venv or on PATH.')
  } else {
    $global:LASTEXITCODE = 2
    & $python (Join-Path $PSScriptRoot 'ui_contract_audit.py')
    if ($global:LASTEXITCODE -eq 0 -or $global:LASTEXITCODE -eq 1) { $code = $global:LASTEXITCODE }
  }
} catch {
  [Console]::Error.WriteLine("UI contract audit could not run: $_")
}

exit $code
