# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
# scripts/launch.ps1
# Development helper for the canonical FastAPI factory, formerly the Dev/smoke helper.
# Its -Smoke switch is retired; scripts\smoke_isolated.ps1 is the smoke helper.
# This is not the supported native app entry; use launcher.py / Run Core.bat.
param(
  [string]$BindHost = "127.0.0.1",
  [int]$Port = 8765,
  [string]$DbPath = $null,
  [switch]$Reload,
  [switch]$Quiet,
  [switch]$Smoke
)

# -Smoke stays declared so that it is rejected rather than silently ignored.
# Reject it before changing location, environment or files, or running anything.
if ($Smoke) {
  # Shown even with -Quiet.
  Write-Host "[launch] -Smoke is retired and nothing was started." -ForegroundColor Red
  Write-Host "Use the dedicated helper, which runs against a temporary database:"
  Write-Host "  .\scripts\smoke_isolated.ps1"
  Write-Host "It accepts -Port, -BindHost and -PythonPath."
  Write-Host "-DbPath, -Reload and -Quiet do not carry over to it."
  exit 1
}

# WinPS 5.1-safe color echo
function Say([string]$Text, [string]$Color = "White") {
  if (-not $Quiet) { Write-Host $Text -ForegroundColor $Color }
}

# Repo root (parent of /scripts)
$scriptDir = Split-Path -Parent $PSCommandPath
$repoRoot  = Resolve-Path (Join-Path $scriptDir "..")
Push-Location $repoRoot

function Test-RuntimeImports([string]$Python) {
  $ErrorActionPreference = "Continue"
  $global:LASTEXITCODE = 1
  try { & $Python -c "import fastapi, uvicorn" *> $null }
  catch { return $false }
  return $LASTEXITCODE -eq 0
}

$originalBusDb = $env:BUS_DB
try {
  # Use the prepared environment only. Check it before any side effect.
  $venvPy = Join-Path $repoRoot ".venv\Scripts\python.exe"
  if (-not ((Test-Path -LiteralPath $venvPy -PathType Leaf) -and (Test-RuntimeImports $venvPy))) {
    # Shown even with -Quiet.
    Write-Host "[launch] A prepared .venv is required. It is missing or cannot import fastapi and uvicorn:" -ForegroundColor Red
    Write-Host "  $venvPy"
    Write-Host "[launch] Nothing was created or installed. Set it up once from the repository root:" -ForegroundColor Yellow
    Write-Host "  py -3.11 -m venv .venv"
    Write-Host "  .\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements-windows.lock.txt"
    Write-Host "See 'Run Natively (Windows)' in README.md."
    exit 1
  }

  # Default BUS_DEV to 0 unless explicitly set
  if (-not $env:BUS_DEV) { $env:BUS_DEV = "0" }

  # Select the database before starting the factory. PowerShell's current
  # location can differ from the process working directory used by .NET.
  if ($PSBoundParameters.ContainsKey('DbPath')) {
    $selectedDb = $DbPath
  } elseif ($originalBusDb) {
    $selectedDb = $originalBusDb
  } else {
    $selectedDb = 'data\app.db'
  }
  if ([string]::IsNullOrWhiteSpace($selectedDb)) {
    throw "The development database path cannot be blank."
  }
  try {
    $appliedDb = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($selectedDb)
    [System.IO.Directory]::CreateDirectory([System.IO.Path]::GetDirectoryName($appliedDb)) | Out-Null
  } catch {
    throw "Cannot prepare the development database path. Launch cancelled. $_"
  }
  $env:BUS_DB = $appliedDb

  $env:PYTHONUTF8 = "1"

  # SPDX header warning (non-fatal)
  try {
    $missing = (git grep -L "SPDX-License-Identifier" -- "*.py" "*.ps1" "*.js" "*.ts" "*.css" "*.html" 2>$null | measure-object -line).Lines
    if ($missing -gt 0) {
      Write-Warning "[license] $missing files missing SPDX headers. Run: python scripts/add_spdx_headers.py"
    }
  } catch {
    Write-Verbose "[license] git not available for SPDX check"
  }

  # Ensure repo root is on PYTHONPATH (so imports work even if caller runs elsewhere)
  $repoRoot = Resolve-Path (Join-Path $PSScriptRoot '..')
  $env:PYTHONPATH = "$repoRoot;$env:PYTHONPATH"

  # Canonical FastAPI entrypoint (factory) for scripted local checks.
  $appModule = 'core.api.http:create_app'
  $appArgs   = @('--factory','--host',$BindHost,'--port',$Port)

  if ($Reload) { $appArgs += "--reload" }

  # Optional safety: verify the file exists before launching
  if (-not (Test-Path (Join-Path $repoRoot 'core\api\http.py'))) {
    Write-Error "Cannot find core\api\http.py under $repoRoot. Aborting."
    exit 1
  }

  # Launch
  Say ("[launch] Starting BUS Core dev helper at http://{0}:{1}" -f $BindHost,$Port) "Green"
  & $venvPy -m uvicorn $appModule @appArgs
  exit $LASTEXITCODE
}
finally {
  $env:BUS_DB = $originalBusDb
  Pop-Location
}

