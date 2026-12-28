# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later

# An advanced script: a misspelled or unknown switch is refused before anything runs.
[CmdletBinding()]
param(
  [string]$Version = "",
  [string]$Name    = "BUS-Core",
  [string]$Company = "True Good Craft",
  [string]$Product = "TGC BUS Core",
  [string]$Desc    = "Local-first Business Utility System Core (AGPL) by True Good Craft",
  [switch]$Sign,
  [switch]$Bundle,
  [switch]$Release,
  [string]$SignerThumbprint = "55474aa9a2d562022a6590d487045e069457f985",
  [string]$TimestampUrl = "http://timestamp.digicert.com",
  [string]$SignToolPath = "signtool",
  [string]$BuildPythonPath = "",
  [switch]$DiscardPriorOutputs,
  [string]$TraceBase = ""
)

$ErrorActionPreference = "Stop"

if ($Release) {
  $Sign = $true
  $Bundle = $true
}

# An override changes file names or Windows metadata, not what the app reports, so
# it is limited to unsigned development builds.
if ($Sign.IsPresent) {
  foreach ($override in @("Version", "Name", "Company", "Product", "Desc")) {
    if ($PSBoundParameters.ContainsKey($override)) {
      throw "-$override is for unsigned development builds only. Remove it from -Release and -Sign builds."
    }
  }
}

function Normalize-Thumbprint {
  param([string]$Thumbprint)

  return (($Thumbprint -replace "\s", "").ToUpperInvariant())
}

function Assert-ValidSignature {
  param(
    [string]$Path,
    [string]$ExpectedThumbprint
  )

  $signature = Get-AuthenticodeSignature -FilePath $Path
  if ($signature.Status -ne "Valid") {
    throw "Signature verification failed for '$Path': $($signature.Status) $($signature.StatusMessage)"
  }

  if ($null -eq $signature.SignerCertificate) {
    throw "Signature verification failed for '$Path': missing signer certificate."
  }

  $actualThumbprint = Normalize-Thumbprint $signature.SignerCertificate.Thumbprint
  $expectedNormalized = Normalize-Thumbprint $ExpectedThumbprint
  if ($actualThumbprint -ne $expectedNormalized) {
    throw "Signature verification failed for '$Path': signer thumbprint '$actualThumbprint' did not match expected '$expectedNormalized'."
  }
}

function Invoke-NativeChecked {
  param(
    [string]$FilePath,
    [string[]]$Arguments,
    [string]$Description
  )

  # Windows PowerShell can promote native stderr to NativeCommandError when the
  # global preference is Stop. Preserve the output and judge native success only
  # by the process exit code.
  $previousPreference = $ErrorActionPreference
  try {
    $ErrorActionPreference = "Continue"
    & $FilePath @Arguments 2>&1 | ForEach-Object { Write-Host $_ }
    $exitCode = $LASTEXITCODE
  } finally {
    $ErrorActionPreference = $previousPreference
  }

  if ($exitCode -ne 0) {
    throw "$Description failed with exit code $exitCode."
  }
}

function Invoke-NativeCapture {
  param(
    [string]$FilePath,
    [string[]]$Arguments,
    [string]$Description
  )

  $previousPreference = $ErrorActionPreference
  try {
    $ErrorActionPreference = "Continue"
    $output = @(& $FilePath @Arguments 2>&1)
    $exitCode = $LASTEXITCODE
  } finally {
    $ErrorActionPreference = $previousPreference
  }

  if ($exitCode -ne 0) {
    $details = ($output | ForEach-Object { $_.ToString() }) -join [Environment]::NewLine
    throw "$Description failed with exit code $exitCode.`n$details"
  }

  return (($output | ForEach-Object { $_.ToString() }) -join [Environment]::NewLine).Trim()
}

function Invoke-SourcePreflight {
  param(
    [string]$PythonPath,
    [string[]]$Arguments
  )

  # Throws on a refusal, before the caller has installed, written or cleared anything.
  $output = Invoke-NativeCapture -FilePath $PythonPath -Arguments $Arguments -Description "Source preflight"
  $evidence = ""
  foreach ($line in ($output -split "\r?\n")) {
    if ($line.StartsWith("PREFLIGHT-EVIDENCE=")) {
      $evidence = $line.Substring("PREFLIGHT-EVIDENCE=".Length)
    } elseif ($line) {
      Write-Host $line
    }
  }
  if (-not $evidence) {
    throw "Source preflight returned no evidence."
  }
  return $evidence
}

function Get-ArtifactSigningStatus {
  param([string]$Path)

  # What Windows reports for the file as it is now, whatever the build intended.
  return [string](Get-AuthenticodeSignature -LiteralPath $Path).Status
}

function Write-BuildRecord {
  param(
    [string]$PythonPath,
    [string]$PreflightScript,
    [string]$EvidenceJson,
    [string]$EvidencePath,
    [string]$DistPath,
    [string]$Name,
    [string]$Version,
    [string]$PyInstallerVersion,
    [string[]]$ArtifactPaths,
    [switch]$Signed
  )

  [System.IO.File]::WriteAllText($EvidencePath, $EvidenceJson)
  $arguments = @(
    "-B", $PreflightScript, "record",
    "--evidence", $EvidencePath,
    "--dist", $DistPath,
    "--name", $Name,
    "--effective-version", $Version,
    "--pyinstaller-version", $PyInstallerVersion
  )
  if ($Signed) {
    $arguments += "--signed"
  }
  foreach ($path in $ArtifactPaths) {
    # A ZIP has no Authenticode signature of its own.
    $status = if ($path -like "*.zip") { "NotApplicable" } else { Get-ArtifactSigningStatus -Path $path }
    $arguments += "--artifact=$(Split-Path -Leaf $path)=$status"
  }
  Invoke-NativeChecked -FilePath $PythonPath -Arguments $arguments -Description "Build record"
}

function Assert-OnefileArchive {
  param(
    [string]$PythonPath,
    [string]$VerifierPath,
    [string]$ExecutablePath
  )

  Invoke-NativeChecked `
    -FilePath $PythonPath `
    -Arguments @($VerifierPath, "exe", $ExecutablePath) `
    -Description "Onefile archive verification for '$ExecutablePath'"
}

function Assert-LaunchSmoke {
  param(
    [string]$ExecutablePath,
    [string]$SmokeRoot,
    [string]$Label
  )

  $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, 0)
  $listener.Start()
  $port = ([System.Net.IPEndPoint]$listener.LocalEndpoint).Port
  $listener.Stop()

  $localAppData = Join-Path $SmokeRoot $Label
  $configRoot = Join-Path $localAppData "BUSCore"
  New-Item -ItemType Directory -Path $configRoot -Force | Out-Null
  $smokeConfig = '{"launcher":{"auto_start_in_tray":true},"updates":{"verified_launch_policy":"current_only"}}'
  [System.IO.File]::WriteAllText(
    (Join-Path $configRoot "config.json"),
    $smokeConfig,
    [System.Text.UTF8Encoding]::new($false)
  )

  $savedLocalAppData = $env:LOCALAPPDATA
  $savedBusMode = $env:BUS_MODE
  $savedBusDb = $env:BUS_DB
  $savedBusCoreHome = $env:BUSCORE_HOME
  $savedOverrides = @{}
  $process = $null
  try {
    $env:LOCALAPPDATA = $localAppData
    foreach ($key in @("BUS_UI_DIR", "BUS_MANUFACTURING_JOURNAL", "BUS_INVENTORY_JOURNAL")) {
      $savedOverrides[$key] = [Environment]::GetEnvironmentVariable($key)
      [Environment]::SetEnvironmentVariable($key, $null)
    }
    $env:BUSCORE_HOME = $configRoot
    $env:BUS_MODE = "demo"
    Remove-Item Env:BUS_DB -ErrorAction SilentlyContinue

    $process = Start-Process `
      -FilePath $ExecutablePath `
      -ArgumentList @("--port", $port) `
      -PassThru `
      -WindowStyle Hidden

    # A newly-created executable can incur a one-time Windows Defender scan.
    # Keep the smoke bounded while allowing a genuinely cold onefile launch.
    $deadline = [DateTime]::UtcNow.AddSeconds(120)
    $ready = $false
    while ([DateTime]::UtcNow -lt $deadline) {
      Start-Sleep -Milliseconds 500
      if ($process.HasExited) {
        throw "Launch smoke '$Label' exited early with code $($process.ExitCode): $ExecutablePath"
      }
      try {
        $response = Invoke-WebRequest `
          -Uri "http://127.0.0.1:$port/ui/shell.html" `
          -UseBasicParsing `
          -TimeoutSec 2
        if ($response.StatusCode -eq 200) {
          $ready = $true
          break
        }
      } catch {
        # Startup may still be extracting the onefile archive or initializing the DB.
      }
    }

    if (-not $ready) {
      throw "Launch smoke '$Label' timed out waiting for the UI: $ExecutablePath"
    }
    Write-Host "[PASS] Launch smoke ($Label): HTTP 200 on port $port" -ForegroundColor Green
  } finally {
    if ($null -ne $process -and -not $process.HasExited) {
      $previousPreference = $ErrorActionPreference
      try {
        $ErrorActionPreference = "Continue"
        & taskkill.exe /PID $process.Id /T /F *> $null
      } finally {
        $ErrorActionPreference = $previousPreference
      }
    }
    $env:LOCALAPPDATA = $savedLocalAppData
    foreach ($key in $savedOverrides.Keys) {
      [Environment]::SetEnvironmentVariable($key, $savedOverrides[$key])
    }
    $env:BUSCORE_HOME = $savedBusCoreHome
    $env:BUS_MODE = $savedBusMode
    if ($null -eq $savedBusDb) {
      Remove-Item Env:BUS_DB -ErrorAction SilentlyContinue
    } else {
      $env:BUS_DB = $savedBusDb
    }
  }
}

function Get-OutputAttributes {
  param([string]$Path)

  # Reads the entry itself, so a link reports as a link even if its target is gone.
  try {
    return [System.IO.File]::GetAttributes($Path)
  } catch [System.IO.FileNotFoundException] {
    return $null
  } catch [System.IO.DirectoryNotFoundException] {
    return $null
  }
}

function Test-OutputDirectory {
  param([string]$Path)

  $attributes = Get-OutputAttributes -Path $Path
  if ($null -eq $attributes) {
    return $false
  }
  if ($attributes -band [System.IO.FileAttributes]::ReparsePoint) {
    throw "Refusing to touch '$Path': it is a link or junction."
  }
  if (-not ($attributes -band [System.IO.FileAttributes]::Directory)) {
    throw "Refusing to touch '$Path': it is not a directory."
  }
  return $true
}

function Assert-NoRedirections {
  param([string]$Path)

  # Walk by hand so that no link is ever followed.
  $pending = [System.Collections.Generic.Stack[string]]::new()
  $pending.Push($Path)
  while ($pending.Count -gt 0) {
    foreach ($entry in [System.IO.Directory]::GetFileSystemEntries($pending.Pop())) {
      $attributes = [System.IO.File]::GetAttributes($entry)
      if ($attributes -band [System.IO.FileAttributes]::ReparsePoint) {
        throw "Refusing to clear '$Path': '$entry' is a link or junction."
      }
      if ($attributes -band [System.IO.FileAttributes]::Directory) {
        $pending.Push($entry)
      }
    }
  }
}

function Get-PriorOutputStamp {
  return [DateTime]::UtcNow.ToString("yyyyMMdd'T'HHmmssfff'Z'", [System.Globalization.CultureInfo]::InvariantCulture)
}

function Clear-BuildOutputs {
  param(
    [string]$Root,
    [switch]$DiscardPriorOutputs
  )

  # Only these fixed children of the repository root are ever touched. build/ is
  # scratch. dist/ is preserved unless discard was requested. Nothing under
  # dist-previous/ is overwritten or removed.
  $build = Join-Path $Root "build"
  $dist = Join-Path $Root "dist"
  $archive = Join-Path $Root "dist-previous"

  # Check every path before the first move or removal.
  $hasBuild = Test-OutputDirectory -Path $build
  $hasDist = Test-OutputDirectory -Path $dist
  [void](Test-OutputDirectory -Path $archive)
  if ($hasBuild) { Assert-NoRedirections -Path $build }
  if ($hasDist) { Assert-NoRedirections -Path $dist }

  if ($hasDist -and -not $DiscardPriorOutputs -and [System.IO.Directory]::GetFileSystemEntries($dist).Length -gt 0) {
    New-Item -ItemType Directory -Path $archive -Force | Out-Null
    $destination = Join-Path $archive (Get-PriorOutputStamp)
    if ($null -ne (Get-OutputAttributes -Path $destination)) {
      throw "Prior output was not preserved; the destination already exists: $destination"
    }
    # A rename, which fails instead of merging or overwriting.
    [System.IO.Directory]::Move($dist, $destination)
    Write-Host "[INFO] Preserved prior dist/ at $destination"
  }

  foreach ($path in @($build, $dist)) {
    if ($null -ne (Get-OutputAttributes -Path $path)) {
      Remove-Item -LiteralPath $path -Recurse -Force -ErrorAction Stop
    }
    if ($null -ne (Get-OutputAttributes -Path $path)) {
      throw "Failed to clear '$path'."
    }
  }
}

function Invoke-WithVersionFile {
  param(
    [string]$VersionFile,
    [scriptblock]$Action
  )

  if (!(Test-Path -LiteralPath $VersionFile -PathType Leaf)) {
    throw "Generated version file not found: $VersionFile"
  }
  # PyInstaller analysis can import modules which initialize application state.
  $profile = Join-Path (Split-Path -Parent $VersionFile) "analysis-profile"
  $scoped = @{
    LOCALAPPDATA = $profile
    BUSCORE_HOME = (Join-Path $profile "BUSCore")
    BUS_DB = (Join-Path $profile "analysis.db")
    BUS_UI_DIR = $null
    BUS_MANUFACTURING_JOURNAL = $null
    BUS_INVENTORY_JOURNAL = $null
  }
  [void][System.IO.Directory]::CreateDirectory($profile)
  $saved = @{}
  $savedVersionFile = $env:BUSCORE_VERSION_FILE
  try {
    foreach ($key in $scoped.Keys) {
      $saved[$key] = [Environment]::GetEnvironmentVariable($key)
      [Environment]::SetEnvironmentVariable($key, $scoped[$key])
    }
    $env:BUSCORE_VERSION_FILE = $VersionFile
    & $Action
  } finally {
    # Assigning $null removes the variable, restoring an unset caller state.
    $env:BUSCORE_VERSION_FILE = $savedVersionFile
    foreach ($key in $saved.Keys) {
      [Environment]::SetEnvironmentVariable($key, $saved[$key])
    }
  }
}

function Get-VersionFileStrings {
  param([string]$VersionFile)

  $strings = @{}
  $text = [System.IO.File]::ReadAllText($VersionFile)
  foreach ($match in [regex]::Matches($text, "StringStruct\('(\w+)', '([^\r\n]*)'\)")) {
    $strings[$match.Groups[1].Value] = $match.Groups[2].Value
  }
  return $strings
}

function Assert-VersionMetadata {
  param(
    [object]$Metadata,
    [hashtable]$Strings,
    [int[]]$Numbers,
    [string]$Label
  )

  $problems = @()
  $fields = @(
    "CompanyName", "FileDescription", "FileVersion", "InternalName",
    "LegalCopyright", "OriginalFilename", "ProductName", "ProductVersion"
  )
  foreach ($field in $fields) {
    $actual = [string]$Metadata.$field
    if (-not $Strings.ContainsKey($field)) {
      $problems += "$field is missing from the generated version file"
    } elseif ([string]::IsNullOrEmpty($actual)) {
      $problems += "$field is absent"
    } elseif ($actual -cne $Strings[$field]) {
      $problems += "$field is '$actual', expected '$($Strings[$field])'"
    }
  }
  $expected = $Numbers -join "."
  foreach ($kind in @("File", "Product")) {
    $actual = @(
      $Metadata."$($kind)MajorPart", $Metadata."$($kind)MinorPart",
      $Metadata."$($kind)BuildPart", $Metadata."$($kind)PrivatePart"
    ) -join "."
    if ($actual -ne $expected) {
      $problems += "numeric $($kind.ToLowerInvariant()) version is '$actual', expected '$expected'"
    }
  }
  if ($problems.Count -gt 0) {
    throw "Version metadata check failed for '$Label': $($problems -join '; ')."
  }
}

function Get-BundleName {
  param(
    [string]$Name,
    [string]$Version,
    [switch]$Signed
  )

  # Only a signed build may use the public release name.
  if ($Signed) {
    return "$Name-$Version"
  }
  return "$Name-$Version-unsigned"
}

function New-ReleaseBundle {
  param(
    [string]$VersionedExe,
    [string]$ReadmePath,
    [string]$LicensePath,
    [string]$SotPath,
    [string]$DistPath,
    [string]$BundleName,
    [string]$PythonPath,
    [string]$VerifierPath,
    [string]$NoticesPath,
    [switch]$RequireCompleteNotices
  )

  if (!(Test-Path $VersionedExe -PathType Leaf)) {
    throw "Cannot bundle: versioned EXE not found: $VersionedExe"
  }
  if (!(Test-Path $ReadmePath -PathType Leaf)) {
    throw "Cannot bundle: README.md not found: $ReadmePath"
  }
  if (!(Test-Path $LicensePath -PathType Container)) {
    throw "Cannot bundle: license folder not found: $LicensePath"
  }
  if (!(Test-Path $SotPath -PathType Leaf)) {
    throw "Cannot bundle: SOT.md not found: $SotPath"
  }
  if ([string]::IsNullOrWhiteSpace($NoticesPath) -or !(Test-Path (Join-Path $NoticesPath "MANIFEST.json") -PathType Leaf)) {
    throw "Cannot bundle: collected third-party notices not found: $NoticesPath"
  }
  if (Test-Path (Join-Path $LicensePath "third-party")) {
    throw "Cannot bundle: the license folder already holds a third-party folder; notices are generated."
  }

  $bundleRoot = Join-Path $DistPath "_bundle"
  $stagePath = Join-Path $bundleRoot $BundleName
  $zipPath = Join-Path $DistPath "$BundleName.zip"

  if (Test-Path -LiteralPath $stagePath) {
    Remove-Item -LiteralPath $stagePath -Recurse -Force
  }
  New-Item -ItemType Directory -Path $stagePath -Force | Out-Null

  Copy-Item $VersionedExe (Join-Path $stagePath (Split-Path -Leaf $VersionedExe)) -Force
  Copy-Item $ReadmePath (Join-Path $stagePath "README.md") -Force
  Copy-Item $LicensePath (Join-Path $stagePath "license") -Recurse -Force
  Copy-Item $SotPath (Join-Path $stagePath "license\SOT.md") -Force
  Copy-Item -LiteralPath $NoticesPath -Destination (Join-Path $stagePath "license\third-party") -Recurse -Force

  if (Test-Path -LiteralPath $zipPath) {
    Remove-Item -LiteralPath $zipPath -Force
  }
  Compress-Archive -Path (Join-Path $stagePath "*") -DestinationPath $zipPath -Force

  $expectedExeName = Split-Path -Leaf $VersionedExe

  $verifyArguments = @(
    $VerifierPath,
    "zip",
    $zipPath,
    "--expected-exe",
    $expectedExeName,
    "--expected-exe-source",
    $VersionedExe,
    "--notices-dir",
    $NoticesPath
  )
  if ($RequireCompleteNotices) {
    $verifyArguments += "--require-complete-notices"
  }

  Invoke-NativeChecked `
    -FilePath $PythonPath `
    -Arguments $verifyArguments `
    -Description "Release ZIP verification for '$zipPath'"

  return $zipPath
}

# -----------------------------
# Repo root
# -----------------------------
$ROOT = Split-Path -Parent $PSScriptRoot
Set-Location $ROOT

$DIST = Join-Path $ROOT "dist"
$BUILD = Join-Path $ROOT "build"

Write-Host "[INFO] BUS Core build starting" -ForegroundColor Cyan
Write-Host "[INFO] Root: $ROOT" -ForegroundColor DarkGray

# -----------------------------
# Pre-flight
# -----------------------------
$spec = Join-Path $ROOT "$Name.spec"
if (!(Test-Path $spec)) {
  throw "Spec not found: $spec`nExpected '$Name.spec' at repo root."
}

$buildLock = Join-Path $ROOT "requirements-windows.lock.txt"
$artifactVerifier = Join-Path $ROOT "scripts\verify_release_artifact.py"
if (!(Test-Path $buildLock -PathType Leaf)) {
  throw "Governed Windows build lock not found: $buildLock"
}
if (!(Test-Path $artifactVerifier -PathType Leaf)) {
  throw "Release artifact verifier not found: $artifactVerifier"
}
$preflightScript = Join-Path $ROOT "scripts\release_preflight.py"
if (!(Test-Path $preflightScript -PathType Leaf)) {
  throw "Release preflight not found: $preflightScript"
}

# -----------------------------
# Env (prod mode)
# -----------------------------
$env:BUS_DEV = "0"
$env:APP_VERSION = $Version

# -----------------------------
# Ensure PyInstaller is available
# -----------------------------
# Prefer the repository venv, while allowing an explicit isolated Python 3.11
# environment for reproducible build agents and forensic rebuilds.
$venvPy = if ([string]::IsNullOrWhiteSpace($BuildPythonPath)) {
  Join-Path $ROOT ".venv\Scripts\python.exe"
} else {
  $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($BuildPythonPath)
}
if (!(Test-Path $venvPy)) {
  throw "Build Python not found. Create a Python 3.11 venv or pass -BuildPythonPath.`nExpected: $venvPy"
}

$pyMM = Invoke-NativeCapture `
  -FilePath $venvPy `
  -Arguments @("-c", "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')") `
  -Description "Build Python version probe"
if ($pyMM -ne "3.11") {
  throw "Build venv must be Python 3.11.x (got $pyMM). Recreate .venv with: py -3.11 -m venv .venv"
}

# -----------------------------
# Source preflight
# -----------------------------
# Every signed build gets the release checks and stops here on a problem. An
# unsigned build only warns.
$preflightMode = if ($Sign.IsPresent) { "release" } else { "unsigned" }
$preflightArguments = @("-B", $preflightScript, "check", "--mode", $preflightMode)
if ($PSBoundParameters.ContainsKey("TraceBase")) {
  $preflightArguments += "--trace-base=$TraceBase"
}
$sourceEvidence = Invoke-SourcePreflight -PythonPath $venvPy -Arguments $preflightArguments

$isExplicitVersion = -not [string]::IsNullOrWhiteSpace($Version)
if (-not $isExplicitVersion) {
  $Version = (& $venvPy -c "from core.version import VERSION; print(VERSION)").Trim()
  if ([string]::IsNullOrWhiteSpace($Version)) {
    throw "Failed to read canonical version from core/version.py (got empty)."
  }
  Write-Host "[INFO] Using build version: $Version (from canonical core version)" -ForegroundColor DarkGray
} else {
  Write-Host "[INFO] Using build version: $Version (unsigned override: file names and Windows metadata only; the app keeps its own VERSION)" -ForegroundColor DarkGray
}

# Ensure version is X.Y.Z
$verParts = $Version.Split(".")
if ($verParts.Count -ne 3) { throw "Version must be X.Y.Z (got '$Version')" }
$VMAJOR = [int]$verParts[0]
$VMINOR = [int]$verParts[1]
$VPATCH = [int]$verParts[2]

# Install the governed runtime and build graph. The lock contains exact
# versions and reviewed distribution hashes for the Python 3.11 Windows target.
Write-Host "[INFO] Ensuring governed build dependencies" -ForegroundColor Cyan
Invoke-NativeChecked `
  -FilePath $venvPy `
  -Arguments @("-m", "pip", "install", "--disable-pip-version-check", "--require-hashes", "-r", $buildLock) `
  -Description "Governed build dependency installation"
Invoke-NativeChecked `
  -FilePath $venvPy `
  -Arguments @("-m", "pip", "check") `
  -Description "Build dependency consistency check"

$pyInstallerVersion = Invoke-NativeCapture `
  -FilePath $venvPy `
  -Arguments @("-c", "import importlib.metadata as m; import win32api, win32con, win32gui; print(m.version('pyinstaller'))") `
  -Description "PyInstaller and Windows tray dependency probe"
$expectedPyInstallerVersion = (
  Select-String -LiteralPath $buildLock -Pattern '^pyinstaller==([^\s\\]+)(?:\s+\\)?$'
).Matches.Groups[1].Value
if ([string]::IsNullOrWhiteSpace($expectedPyInstallerVersion)) {
  throw "requirements-windows.lock.txt must contain an exact pyinstaller==X.Y.Z pin."
}
if ($pyInstallerVersion -ne $expectedPyInstallerVersion) {
  throw "PyInstaller version drift: expected $expectedPyInstallerVersion, got $pyInstallerVersion."
}
Write-Host "[INFO] PyInstaller: $pyInstallerVersion (governed pin)" -ForegroundColor DarkGray

# -----------------------------
# Clean build outputs only after the environment is proven usable
# -----------------------------
Write-Host "[INFO] Cleaning previous builds" -ForegroundColor Cyan
Clear-BuildOutputs -Root $ROOT -DiscardPriorOutputs:$DiscardPriorOutputs

# -----------------------------
# Write Windows version-info file (Explorer metadata)
# -----------------------------
# A build-only copy. scripts\_win_version_info.txt stays the tracked mirror.
$versionDir = Join-Path $BUILD "version-info"
New-Item -ItemType Directory -Path $versionDir -Force | Out-Null
$versionFile = Join-Path $versionDir "_win_version_info.txt"
$year = (Get-Date).Year

@"
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=($VMAJOR, $VMINOR, $VPATCH, 0),
    prodvers=($VMAJOR, $VMINOR, $VPATCH, 0),
    mask=0x3f,
    flags=0x0,
    OS=0x4,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable(
        '040904B0',
        [
          StringStruct('CompanyName', '$Company'),
          StringStruct('FileDescription', '$Desc'),
          StringStruct('FileVersion', '$Version'),
          StringStruct('InternalName', '$Name'),
          StringStruct('LegalCopyright', 'Copyright (c) $year $Company'),
          StringStruct('OriginalFilename', '$Name.exe'),
          StringStruct('ProductName', '$Product'),
          StringStruct('ProductVersion', '$Version')
        ]
      )
    ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"@ | Set-Content -Encoding UTF8 $versionFile

Write-Host "[INFO] Version info written: $versionFile" -ForegroundColor DarkGray

# -----------------------------
# Build via SPEC (canonical)
# -----------------------------
Write-Host "[INFO] Running PyInstaller (SPEC, expected ONEFILE)" -ForegroundColor Cyan
Invoke-WithVersionFile -VersionFile $versionFile -Action {
  Invoke-NativeChecked `
    -FilePath $venvPy `
    -Arguments @("-m", "PyInstaller", "--noconfirm", "--clean", $spec) `
    -Description "PyInstaller onefile build"
}

# -----------------------------
# Post: Validate onefile output
# -----------------------------
$exeOut = Join-Path $DIST "$Name.exe"
if (!(Test-Path $exeOut)) {
  Write-Host "[INFO] Dist contents:" -ForegroundColor Yellow
  if (Test-Path $DIST) { Get-ChildItem $DIST | Format-Table Name, Mode, Length }
  throw "Build failed: expected onefile EXE not found at: $exeOut"
}

# Hard fail if onedir artifacts exist (this prevents the exact bug you hit)
$onedirPath = Join-Path $DIST $Name
$internalPath = Join-Path $onedirPath "_internal"
if (Test-Path $internalPath) {
  throw "Build produced ONEDIR artifacts ($internalPath). Expected ONEFILE only. Fix the .spec (remove COLLECT and exclude_binaries)."
}

# Optional: rename output to include version (keeps releases sane)
$finalExe = Join-Path $DIST "$Name-$Version.exe"
$VersionedExe = $finalExe
Copy-Item $exeOut $VersionedExe -Force

$sourceHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $exeOut).Hash
$versionedHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $VersionedExe).Hash
if ($sourceHash -ne $versionedHash) {
  throw "Versioned copy hash mismatch before signing: '$VersionedExe'."
}
Assert-OnefileArchive `
  -PythonPath $venvPy `
  -VerifierPath $artifactVerifier `
  -ExecutablePath $VersionedExe
Assert-VersionMetadata `
  -Metadata ([System.Diagnostics.FileVersionInfo]::GetVersionInfo($VersionedExe)) `
  -Strings (Get-VersionFileStrings -VersionFile $versionFile) `
  -Numbers @($VMAJOR, $VMINOR, $VPATCH, 0) `
  -Label $VersionedExe
Assert-LaunchSmoke `
  -ExecutablePath $VersionedExe `
  -SmokeRoot (Join-Path $BUILD "launch-smoke") `
  -Label "unsigned-versioned"

$zipOut = $null
$noticesPath = Join-Path $BUILD "notices"

# Before signing, so missing notice evidence stops a release without using the certificate.
if ($Bundle) {
  $noticeCollector = Join-Path $ROOT "scripts\collect_windows_notices.py"
  $noticeMode = if ($Sign) { "release" } else { "unsigned" }
  Invoke-NativeChecked `
    -FilePath $venvPy `
    -Arguments @(
      "-B", $noticeCollector,
      "--build-dir", (Join-Path $BUILD $Name),
      "--out", $noticesPath,
      "--mode", $noticeMode,
      "--lock", $buildLock
    ) `
    -Description "Third-party notice collection"
}

if ($Sign) {
  Write-Host "[INFO] Signing versioned EXE" -ForegroundColor Cyan
  & $SignToolPath sign `
    /fd SHA256 `
    /tr $TimestampUrl `
    /td SHA256 `
    /sha1 $SignerThumbprint `
    $VersionedExe

  if ($LASTEXITCODE -ne 0) {
    throw "Signing failed for: $VersionedExe"
  }

  Assert-ValidSignature -Path $VersionedExe -ExpectedThumbprint $SignerThumbprint

  & $SignToolPath verify /pa /all /v $VersionedExe
  if ($LASTEXITCODE -ne 0) {
    throw "signtool verification failed for: $VersionedExe"
  }

  Assert-OnefileArchive `
    -PythonPath $venvPy `
    -VerifierPath $artifactVerifier `
    -ExecutablePath $VersionedExe
  Assert-LaunchSmoke `
    -ExecutablePath $VersionedExe `
    -SmokeRoot (Join-Path $BUILD "launch-smoke") `
    -Label "signed-versioned"
}

if ($Bundle) {
  $zipOut = New-ReleaseBundle `
    -VersionedExe $VersionedExe `
    -ReadmePath (Join-Path $ROOT "README.md") `
    -LicensePath (Join-Path $ROOT "license") `
    -SotPath (Join-Path $ROOT "SOT.md") `
    -DistPath $DIST `
    -BundleName (Get-BundleName -Name $Name -Version $Version -Signed:$Sign) `
    -PythonPath $venvPy `
    -VerifierPath $artifactVerifier `
    -NoticesPath $noticesPath `
    -RequireCompleteNotices:$Sign
}

# -----------------------------
# Build record
# -----------------------------
# Written last, and only if the source still matches what the preflight saw.
$recordedArtifacts = @($exeOut, $VersionedExe)
if ($Bundle) {
  $recordedArtifacts += $zipOut
}
Write-BuildRecord `
  -PythonPath $venvPy `
  -PreflightScript $preflightScript `
  -EvidenceJson $sourceEvidence `
  -EvidencePath (Join-Path $BUILD "source-evidence.json") `
  -DistPath $DIST `
  -Name $Name `
  -Version $Version `
  -PyInstallerVersion $pyInstallerVersion `
  -ArtifactPaths $recordedArtifacts `
  -Signed:$Sign

Write-Host "[PASS] Build complete (ONEFILE): $VersionedExe" -ForegroundColor Green
if ($Sign) {
  Write-Host "[PASS] Signature verified: $VersionedExe" -ForegroundColor Green
}
if ($Bundle) {
  Write-Host "[PASS] Bundle complete: $zipOut" -ForegroundColor Green
}

Write-Host ""
Write-Host "Artifacts:" -ForegroundColor Cyan
Write-Host "  EXE: $VersionedExe"
if ($Bundle) {
  Write-Host "  ZIP: $zipOut"
}
