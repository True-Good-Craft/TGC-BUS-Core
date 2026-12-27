# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
#requires -Version 5.1
param(
  [string]$BindHost = "127.0.0.1",
  [int]$Port = 8765,
  [int]$HealthTimeoutSec = 30,
  [string]$PythonPath = ""
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

function Get-FreeTcpPort {
  $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, 0)
  $listener.Start()
  try {
    return ([System.Net.IPEndPoint]$listener.LocalEndpoint).Port
  }
  finally {
    $listener.Stop()
  }
}

function Test-TcpPortInUse {
  param(
    [string]$TargetHost,
    [int]$Port
  )

  $client = New-Object System.Net.Sockets.TcpClient
  try {
    $async = $client.BeginConnect($TargetHost, $Port, $null, $null)
    if (-not $async.AsyncWaitHandle.WaitOne(250, $false)) {
      return $false
    }
    $client.EndConnect($async) | Out-Null
    return $true
  }
  catch {
    return $false
  }
  finally {
    $client.Close()
  }
}

$scriptDir = Split-Path -Parent $PSCommandPath
$repoRoot = Resolve-Path (Join-Path $scriptDir "..")

function Test-RuntimeImports([string]$Python) {
  $ErrorActionPreference = "Continue"
  $global:LASTEXITCODE = 1
  Push-Location -LiteralPath $repoRoot
  try { & $Python -c "import fastapi, uvicorn" *> $null }
  catch { return $false }
  finally { Pop-Location }
  return $LASTEXITCODE -eq 0
}

# Select and check the interpreter before creating anything, probing ports or
# starting the server. -PythonPath replaces the repository .venv.
$usePythonPath = -not [string]::IsNullOrWhiteSpace($PythonPath)
if ($usePythonPath) {
  $smokePython = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($PythonPath)
  if (!(Test-Path $smokePython -PathType Leaf)) {
    throw "Smoke Python not found: $smokePython"
  }
} else {
  $smokePython = Join-Path $repoRoot ".venv\Scripts\python.exe"
}

if (-not ((Test-Path -LiteralPath $smokePython -PathType Leaf) -and (Test-RuntimeImports $smokePython))) {
  if ($usePythonPath) {
    Write-Host "[smoke] The -PythonPath interpreter cannot import fastapi and uvicorn:" -ForegroundColor Red
    Write-Host "  $smokePython"
    Write-Host "[smoke] Nothing was installed. Prepare that environment from requirements-windows.lock.txt." -ForegroundColor Yellow
  } else {
    Write-Host "[smoke] A prepared .venv is required. It is missing or cannot import fastapi and uvicorn:" -ForegroundColor Red
    Write-Host "  $smokePython"
    Write-Host "[smoke] Nothing was created or installed. Set it up once from the repository root:" -ForegroundColor Yellow
    Write-Host "  py -3.11 -m venv .venv"
    Write-Host "  .\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements-windows.lock.txt"
  }
  Write-Host "See 'Run Natively (Windows)' in README.md."
  exit 1
}

$hadOriginalBusDb = $null -ne (Get-Item Env:BUS_DB -ErrorAction SilentlyContinue)
$originalBusDb = $env:BUS_DB
$hadOriginalLocalAppData = $null -ne (Get-Item Env:LOCALAPPDATA -ErrorAction SilentlyContinue)
$originalLocalAppData = $env:LOCALAPPDATA
$hadOriginalAllowWrites = $null -ne (Get-Item Env:ALLOW_WRITES -ErrorAction SilentlyContinue)
$originalAllowWrites = $env:ALLOW_WRITES
$hadOriginalReadOnly = $null -ne (Get-Item Env:READ_ONLY -ErrorAction SilentlyContinue)
$originalReadOnly = $env:READ_ONLY
$hadOriginalBusDev = $null -ne (Get-Item Env:BUS_DEV -ErrorAction SilentlyContinue)
$originalBusDev = $env:BUS_DEV
$hadOriginalBusCoreHome = $null -ne (Get-Item Env:BUSCORE_HOME -ErrorAction SilentlyContinue)
$originalBusCoreHome = $env:BUSCORE_HOME
$hadOriginalBusMode = $null -ne (Get-Item Env:BUS_MODE -ErrorAction SilentlyContinue)
$originalBusMode = $env:BUS_MODE
$hadOriginalPythonPath = $null -ne (Get-Item Env:PYTHONPATH -ErrorAction SilentlyContinue)
$originalPythonPath = $env:PYTHONPATH
$hadOriginalPythonUtf8 = $null -ne (Get-Item Env:PYTHONUTF8 -ErrorAction SilentlyContinue)
$originalPythonUtf8 = $env:PYTHONUTF8

$guid = [guid]::NewGuid().ToString()
$tempRoot = [System.IO.Path]::GetTempPath()
$tempDir = Join-Path $tempRoot ("buscore-smoke-" + $guid)
$tempDbPath = Join-Path $tempDir "app.db"
New-Item -ItemType Directory -Path $tempDir -Force | Out-Null

$server = $null
$savedOverrides = @{}
$originalProof = $env:BUS_SMOKE_PROOF
$originalRun = $env:BUS_SMOKE_RUN
$proof = [guid]::NewGuid().ToString("N")

try {
  if ($BindHost -notin @("127.0.0.1", "localhost")) {
    throw "Isolated smoke requires a loopback host."
  }
  $BindHost = "127.0.0.1"
  $env:BUS_SMOKE_RUN = $guid
  $env:BUS_SMOKE_PROOF = $proof
  foreach ($key in @("BUS_UI_DIR", "BUS_MANUFACTURING_JOURNAL", "BUS_INVENTORY_JOURNAL")) {
    $savedOverrides[$key] = [Environment]::GetEnvironmentVariable($key)
    [Environment]::SetEnvironmentVariable($key, $null)
  }
  $env:BUS_DB = $tempDbPath
  $env:LOCALAPPDATA = $tempDir
  $env:ALLOW_WRITES = "1"
  $env:READ_ONLY = "0"
  $env:BUS_DEV = "0"
  $env:BUSCORE_HOME = Join-Path $tempDir "BUSCore"
  $env:BUS_MODE = "prod"
  $env:PYTHONPATH = [string]$repoRoot
  $env:PYTHONUTF8 = "1"
  Write-Host ("[smoke] BUS_DB -> {0}" -f $tempDbPath)
  Write-Host "[smoke] BUS_DEV -> 0"
  if (Test-TcpPortInUse -TargetHost $BindHost -Port $Port) {
    $requestedPort = $Port
    $Port = Get-FreeTcpPort
    Write-Host ("[smoke] Port {0} busy; using isolated port {1}" -f $requestedPort, $Port)
  }

  Write-Host ("[smoke] Python -> {0}" -f $smokePython)
  $server = Start-Process -FilePath $smokePython -ArgumentList @(
    "-m", "uvicorn",
    "scripts.smoke_target:create_app",
    "--factory",
    "--host", $BindHost,
    "--port", $Port
  ) -WorkingDirectory $repoRoot -PassThru -WindowStyle Hidden

  $baseUrl = "http://{0}:{1}/_smoke/{2}" -f $BindHost, $Port, $guid
  $healthUrl = "$baseUrl/health"
  $deadline = (Get-Date).AddSeconds($HealthTimeoutSec)
  $healthy = $false

  while ((Get-Date) -lt $deadline) {
    if ($server.HasExited) {
      throw "Server exited before becoming healthy (exit code $($server.ExitCode))."
    }

    try {
      $resp = Invoke-WebRequest -Uri $healthUrl -MaximumRedirection 0 -Method GET -UseBasicParsing -TimeoutSec 2
      if ($resp.StatusCode -eq 200 -and $resp.Headers["X-Smoke-Run"] -ceq $proof) {
        $healthy = $true
        break
      }
    } catch {
      Start-Sleep -Milliseconds 500
    }
  }

  if (-not $healthy) {
    throw "Health check timed out after $HealthTimeoutSec seconds: $healthUrl"
  }

  $smokeScript = Join-Path $scriptDir "smoke.ps1"
  if ($server.HasExited) { throw "Smoke server stopped before handoff." }
  powershell -NoProfile -ExecutionPolicy Bypass -File $smokeScript -BaseUrl $baseUrl
  if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
  }
}
finally {
  if ($server -and -not $server.HasExited) {
    try {
      & taskkill.exe /PID $server.Id /T /F | Out-Null
      if ($LASTEXITCODE -ne 0 -and -not $server.HasExited) { throw "Smoke process tree still running." }
    } catch {
      Write-Warning ("Failed to stop server process {0}: {1}" -f $server.Id, $_)
    }
  }

  foreach ($key in $savedOverrides.Keys) {
    [Environment]::SetEnvironmentVariable($key, $savedOverrides[$key])
  }
  $env:BUS_SMOKE_PROOF = $originalProof
  $env:BUS_SMOKE_RUN = $originalRun
  if ($hadOriginalBusDb) {
    $env:BUS_DB = $originalBusDb
  } else {
    Remove-Item Env:BUS_DB -ErrorAction SilentlyContinue
  }

  if ($hadOriginalLocalAppData) {
    $env:LOCALAPPDATA = $originalLocalAppData
  } else {
    Remove-Item Env:LOCALAPPDATA -ErrorAction SilentlyContinue
  }

  if ($hadOriginalAllowWrites) {
    $env:ALLOW_WRITES = $originalAllowWrites
  } else {
    Remove-Item Env:ALLOW_WRITES -ErrorAction SilentlyContinue
  }

  if ($hadOriginalReadOnly) {
    $env:READ_ONLY = $originalReadOnly
  } else {
    Remove-Item Env:READ_ONLY -ErrorAction SilentlyContinue
  }

  if ($hadOriginalBusDev) {
    $env:BUS_DEV = $originalBusDev
  } else {
    Remove-Item Env:BUS_DEV -ErrorAction SilentlyContinue
  }

  if ($hadOriginalBusCoreHome) {
    $env:BUSCORE_HOME = $originalBusCoreHome
  } else {
    Remove-Item Env:BUSCORE_HOME -ErrorAction SilentlyContinue
  }

  if ($hadOriginalBusMode) {
    $env:BUS_MODE = $originalBusMode
  } else {
    Remove-Item Env:BUS_MODE -ErrorAction SilentlyContinue
  }

  if ($hadOriginalPythonPath) {
    $env:PYTHONPATH = $originalPythonPath
  } else {
    Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
  }

  if ($hadOriginalPythonUtf8) {
    $env:PYTHONUTF8 = $originalPythonUtf8
  } else {
    Remove-Item Env:PYTHONUTF8 -ErrorAction SilentlyContinue
  }

  try {
    if (Test-Path $tempDir) {
      Remove-Item -Path $tempDir -Recurse -Force -ErrorAction SilentlyContinue
    }
  } catch {
    Write-Verbose "Failed to clean temp smoke directory"
  }
}
