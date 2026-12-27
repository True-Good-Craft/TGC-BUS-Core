# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

REPO_ROOT = Path(__file__).resolve().parents[1]
HELPERS = ("launch.ps1", "smoke_isolated.ps1")
WINDOWS_ONLY = pytest.mark.skipif(sys.platform != "win32", reason="runs the PowerShell helpers")


def _helper(name: str) -> str:
    return (REPO_ROOT / "scripts" / name).read_text(encoding="utf-8")


def test_smoke_isolation_wrapper_contract() -> None:
    path = Path("scripts/smoke_isolated.ps1")
    assert path.exists()

    text = path.read_text(encoding="utf-8")
    assert "BUS_DB" in text
    assert "LOCALAPPDATA" in text
    assert "ALLOW_WRITES" in text
    assert "READ_ONLY" in text
    assert "BUS_DEV" in text
    assert "BUSCORE_HOME" in text
    assert "BUS_MODE" in text
    assert "PYTHONPATH" in text
    assert '$env:BUS_DEV = "0"' in text
    assert '$env:BUSCORE_HOME = Join-Path $tempDir "BUSCore"' in text
    assert '$env:BUS_MODE = "prod"' in text
    assert '$env:PYTHONPATH = [string]$repoRoot' in text
    assert '$env:PYTHONUTF8 = "1"' in text
    assert "$hadOriginalBusDev" in text
    assert "$originalBusDev" in text
    assert "$hadOriginalBusCoreHome" in text
    assert "$originalBusCoreHome" in text
    assert "[smoke] BUS_DB ->" in text
    assert "Get-FreeTcpPort" in text
    assert "Test-TcpPortInUse" in text
    assert "Port {0} busy; using isolated port {1}" in text
    assert '[string]$PythonPath = ""' in text
    assert "scripts.smoke_target:create_app" in text
    assert "Smoke Python not found:" in text


@pytest.mark.parametrize(
    ("variable", "saved"),
    [
        ("BUS_DB", "BusDb"),
        ("LOCALAPPDATA", "LocalAppData"),
        ("ALLOW_WRITES", "AllowWrites"),
        ("READ_ONLY", "ReadOnly"),
        ("BUS_DEV", "BusDev"),
        ("BUSCORE_HOME", "BusCoreHome"),
        ("BUS_MODE", "BusMode"),
        ("PYTHONPATH", "PythonPath"),
        ("PYTHONUTF8", "PythonUtf8"),
    ],
)
def test_smoke_restores_each_environment_variable(variable: str, saved: str) -> None:
    text = _helper("smoke_isolated.ps1")

    assert f"$original{saved} = $env:{variable}" in text
    assert f"$env:{variable} = $original{saved}" in text
    assert f"Remove-Item Env:{variable} " in text


def test_smoke_starts_the_selected_interpreter_directly() -> None:
    text = _helper("smoke_isolated.ps1")

    assert "launch.ps1" not in text
    assert '$smokePython = Join-Path $repoRoot ".venv\\Scripts\\python.exe"' in text
    assert "GetUnresolvedProviderPathFromPSPath($PythonPath)" in text
    assert text.count("Start-Process") == 1
    assert "Start-Process -FilePath $smokePython -ArgumentList @(" in text
    assert '"-m", "uvicorn",' in text
    assert '"--factory",' in text

    preflight = text.index("(Test-RuntimeImports $smokePython)")
    for later in ("New-Item -ItemType Directory", "Test-TcpPortInUse -TargetHost", "Start-Process"):
        assert preflight < text.index(later)


@pytest.mark.parametrize("name", HELPERS)
def test_helpers_never_create_or_install_an_environment(name: str) -> None:
    # Comments and printed setup guidance may name the commands; executed lines may not.
    code = "\n".join(
        line for line in _helper(name).splitlines()
        if not line.lstrip().startswith(("#", "Write-Host"))
    )

    for forbidden in ("pip", "-m venv", '"venv"', ".req.hash", "Get-FileHash"):
        assert forbidden not in code
    assert '-c "import fastapi, uvicorn"' in code
    assert ".venv\\Scripts\\python.exe" in code


def _run_copy(tmp_path: Path, name: str, *args: str) -> tuple[subprocess.CompletedProcess[str], Path]:
    """Run a helper from a disposable tree with no interpreter on PATH."""
    tree = tmp_path / "tree"
    (tree / "scripts").mkdir(parents=True)
    shutil.copy2(REPO_ROOT / "scripts" / name, tree / "scripts" / name)
    profile = tmp_path / "profile"
    temp = tmp_path / "temp"
    profile.mkdir()
    temp.mkdir()

    system32 = Path(os.environ["SystemRoot"]) / "System32"
    replaced = {"BUS_UI_DIR", "BUS_DB", "BUS_DEV", "BUSCORE_HOME", "PSMODULEPATH", "PYTHONPATH", "PATH"}
    env = {key: value for key, value in os.environ.items() if key.upper() not in replaced}
    env.update(
        PATH=str(system32),
        TEMP=str(temp),
        TMP=str(temp),
        LOCALAPPDATA=str(profile),
        APPDATA=str(profile),
        USERPROFILE=str(profile),
        PIP_NO_INDEX="1",
        PIP_DISABLE_PIP_VERSION_CHECK="1",
        UV_OFFLINE="1",
    )
    result = subprocess.run(
        [
            str(system32 / "WindowsPowerShell" / "v1.0" / "powershell.exe"),
            "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
            "-File", str(tree / "scripts" / name), *args,
        ],
        cwd=tmp_path, env=env, stdin=subprocess.DEVNULL,
        capture_output=True, text=True, errors="replace", timeout=60,
    )
    return result, tree


def _assert_nothing_was_prepared_or_started(tmp_path: Path, tree: Path) -> None:
    assert not (tree / ".venv").exists()
    assert not (tree / "data").exists()
    assert not list((tmp_path / "temp").glob("buscore-smoke-*"))


@WINDOWS_ONLY
@pytest.mark.parametrize("case", ["default", "inherited", "override", "blocked"])
def test_launch_database_handoff(tmp_path: Path, case: str) -> None:
    """Exercise the helper copy with a recorder instead of Python or a server."""
    tree = tmp_path / "dev tree"
    scripts = tree / "scripts"
    scripts.mkdir(parents=True)
    helper = _helper("launch.ps1").replace(r".venv\Scripts\python.exe", "record.ps1")
    (scripts / "launch.ps1").write_text(helper, encoding="utf-8")
    (tree / "core/api").mkdir(parents=True)
    (tree / "core/api/http.py").touch()
    (tree / "record.ps1").write_text(
        'if ($args[0] -eq "-c") { exit 0 }\n'
        'if ($args[1] -ne "uvicorn") { exit 8 }\n'
        '[IO.File]::WriteAllText($env:CAPTURE, $env:BUS_DB)\n'
        'exit 0\n', encoding="ascii",
    )
    system32 = Path(os.environ["SystemRoot"]) / "System32"
    ps = system32 / "WindowsPowerShell/v1.0"
    capture = tmp_path / "selected.txt"
    env = dict(SystemRoot=str(system32.parent), PATH=f"{system32};{ps}",
               TEMP=str(tmp_path), TMP=str(tmp_path), USERPROFILE=str(tmp_path),
               LOCALAPPDATA=str(tmp_path), APPDATA=str(tmp_path), CAPTURE=str(capture))
    expected = tree / "data/app.db"
    args = ""
    if case != "default":
        env["BUS_DB"] = "inherited/db.sqlite"
        expected = tree / env["BUS_DB"]
    if case in ("override", "blocked"):
        expected = tmp_path / "other folder/test.db"
        env["REQUESTED"] = str(expected)
        args = " -DbPath $env:REQUESTED"
    if case == "blocked":
        expected.parent.touch()
    command = (
        # Git is absent from this fixture's PATH. Avoid command discovery for the optional SPDX scan.
        "function git { return }; "
        "$before = $env:BUS_DB; "
        f"& '.\\dev tree\\scripts\\launch.ps1'{args}; "
        "if ($env:BUS_DB -cne $before) { exit 9 }; exit $LASTEXITCODE"
    )
    result = subprocess.run(
        [str(ps / "powershell.exe"), "-NoProfile", "-NonInteractive", "-ExecutionPolicy",
         "Bypass", "-Command", command], cwd=tmp_path, env=env,
        stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=60,
    )
    if case == "blocked":
        assert result.returncode != 0 and not capture.exists()
        return
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert Path(capture.read_text(encoding="utf-8")) == expected
    assert expected.parent.is_dir() and not expected.exists()


@WINDOWS_ONLY
@pytest.mark.parametrize(
    ("name", "args"),
    [("launch.ps1", ()), ("launch.ps1", ("-Quiet",)), ("smoke_isolated.ps1", ())],
)
def test_missing_venv_fails_with_setup_guidance(tmp_path: Path, name: str, args: tuple[str, ...]) -> None:
    result, tree = _run_copy(tmp_path, name, *args)
    output = result.stdout + result.stderr

    assert result.returncode == 1, output
    assert "A prepared .venv is required" in output
    assert str(Path("tree") / ".venv" / "Scripts" / "python.exe") in output
    assert "--require-hashes -r requirements-windows.lock.txt" in output
    assert "[smoke] BUS_DB" not in output
    _assert_nothing_was_prepared_or_started(tmp_path, tree)


@WINDOWS_ONLY
def test_explicit_interpreter_is_checked_without_a_venv(tmp_path: Path) -> None:
    stub = tmp_path / "stub.cmd"
    stub.write_bytes(b'@echo off\r\necho %*>>"%~dp0calls.txt"\r\nexit /b 1\r\n')

    result, tree = _run_copy(tmp_path, "smoke_isolated.ps1", "-PythonPath", str(stub))
    output = result.stdout + result.stderr

    assert result.returncode == 1, output
    assert "-PythonPath interpreter cannot import fastapi and uvicorn" in output
    assert "A prepared .venv is required" not in output
    # The only call is the import check: the server was never started.
    assert (tmp_path / "calls.txt").read_text().splitlines() == ['-c "import fastapi, uvicorn"']
    _assert_nothing_was_prepared_or_started(tmp_path, tree)


@WINDOWS_ONLY
def test_unknown_explicit_interpreter_is_reported(tmp_path: Path) -> None:
    result, tree = _run_copy(tmp_path, "smoke_isolated.ps1", "-PythonPath", str(tmp_path / "absent.exe"))
    output = result.stdout + result.stderr

    assert result.returncode != 0, output
    assert "Smoke Python not found" in output
    _assert_nothing_was_prepared_or_started(tmp_path, tree)


def test_smoke_switch_stays_declared_and_is_rejected_first() -> None:
    text = _helper("launch.ps1")

    assert "[switch]$Smoke" in text
    assert "Dev/smoke helper" in text
    # The retired delayed check must not come back.
    assert "smoke.ps1" not in text
    assert "pwsh" not in text

    rejection = text.index("if ($Smoke) {")
    for later in ("Push-Location", "$env:", "Test-RuntimeImports", "CreateDirectory", "& $"):
        assert rejection < text.index(later)
    assert "& " not in text[rejection:text.index("exit 1", rejection)]


def _assert_smoke_rejected(result: subprocess.CompletedProcess[str]) -> None:
    output = result.stdout + result.stderr
    assert result.returncode == 1, output
    assert "-Smoke is retired and nothing was started" in output
    assert "temporary database" in output
    assert r".\scripts\smoke_isolated.ps1" in output
    assert "-DbPath, -Reload and -Quiet do not carry over" in output
    assert "A prepared .venv is required" not in output


SMOKE_ARGUMENTS = (
    "-Smoke",
    "-Smoke -Quiet",
    "-Smoke -DbPath requested/dev.db",
    "-Smoke -Reload",
    "-Smoke -Quiet -Reload -DbPath requested/dev.db",
)


@WINDOWS_ONLY
@pytest.mark.parametrize("args", SMOKE_ARGUMENTS)
def test_smoke_switch_is_rejected_without_an_environment(tmp_path: Path, args: str) -> None:
    result, tree = _run_copy(tmp_path, "launch.ps1", *args.split())

    _assert_smoke_rejected(result)
    _assert_nothing_was_prepared_or_started(tmp_path, tree)
    assert sorted(path.name for path in tree.rglob("*")) == ["launch.ps1", "scripts"]


def _run_launch_with_recorder(
    tmp_path: Path, args: str
) -> tuple[subprocess.CompletedProcess[str], Path]:
    """Run a launch.ps1 copy whose interpreter only records how it was called."""
    tree = tmp_path / "dev tree"
    (tree / "scripts").mkdir(parents=True)
    helper = _helper("launch.ps1").replace(r".venv\Scripts\python.exe", "record.ps1")
    (tree / "scripts" / "launch.ps1").write_text(helper, encoding="utf-8")
    (tree / "core/api").mkdir(parents=True)
    (tree / "core/api/http.py").touch()
    (tree / "record.ps1").write_text(
        'Add-Content -LiteralPath $env:CALLS -Value ($args -join " ")\n'
        'if ($args[0] -eq "-c") { exit 0 }\n'
        '[IO.File]::WriteAllText($env:CAPTURE, $env:BUS_DB)\n'
        'exit 0\n', encoding="ascii",
    )
    system32 = Path(os.environ["SystemRoot"]) / "System32"
    ps = system32 / "WindowsPowerShell/v1.0"
    env = dict(SystemRoot=str(system32.parent), PATH=f"{system32};{ps}",
               TEMP=str(tmp_path), TMP=str(tmp_path), USERPROFILE=str(tmp_path),
               LOCALAPPDATA=str(tmp_path), APPDATA=str(tmp_path),
               PIP_NO_INDEX="1", PIP_DISABLE_PIP_VERSION_CHECK="1", UV_OFFLINE="1",
               BUS_DB="inherited/db.sqlite",
               CALLS=str(tmp_path / "calls.txt"), CAPTURE=str(tmp_path / "selected.txt"))
    command = (
        # Git is absent from this fixture's PATH. Avoid command discovery for the optional SPDX scan.
        "function git { return }; "
        "$watched = { @($env:BUS_DB, $env:BUS_DEV, $env:PYTHONUTF8, $env:PYTHONPATH, "
        "(Get-Location).Path) -join '|' }; "
        "$before = & $watched; "
        f"& '.\\dev tree\\scripts\\launch.ps1' {args}; "
        "$code = $LASTEXITCODE; "
        "if ((& $watched) -cne $before) { Write-Output 'CALLER STATE CHANGED' }; "
        "exit $code"
    )
    result = subprocess.run(
        [str(ps / "powershell.exe"), "-NoProfile", "-NonInteractive", "-ExecutionPolicy",
         "Bypass", "-Command", command], cwd=tmp_path, env=env, stdin=subprocess.DEVNULL,
        capture_output=True, text=True, errors="replace", timeout=60,
    )
    return result, tree


@WINDOWS_ONLY
@pytest.mark.parametrize("args", SMOKE_ARGUMENTS)
def test_smoke_switch_is_rejected_before_any_side_effect(tmp_path: Path, args: str) -> None:
    result, tree = _run_launch_with_recorder(tmp_path, args)

    _assert_smoke_rejected(result)
    # No interpreter call at all, not even the import check.
    assert not (tmp_path / "calls.txt").exists()
    assert not (tree / "data").exists()
    assert not (tree / "requested").exists()
    assert "CALLER STATE CHANGED" not in result.stdout


@WINDOWS_ONLY
def test_explicit_smoke_false_launches_normally(tmp_path: Path) -> None:
    result, tree = _run_launch_with_recorder(tmp_path, "-Smoke:$false")
    output = result.stdout + result.stderr

    assert result.returncode == 0, output
    assert "-Smoke is retired" not in output
    assert (tmp_path / "calls.txt").read_text().splitlines() == [
        "-c import fastapi, uvicorn",
        "-m uvicorn core.api.http:create_app --factory --host 127.0.0.1 --port 8765",
    ]
    expected = tree / "inherited/db.sqlite"
    assert Path((tmp_path / "selected.txt").read_text(encoding="utf-8")) == expected


def test_smoke_honors_localappdata_override() -> None:
    text = Path("scripts/smoke.ps1").read_text(encoding="utf-8")

    assert "function Get-LocalAppDataPath" in text
    assert "$env:LOCALAPPDATA" in text
    assert "$localAppData = Get-LocalAppDataPath" in text
    assert "$localAppData = [Environment]::GetFolderPath('LocalApplicationData')" not in text
    assert "$env:BUS_DB" in text
    assert "Split-Path -Parent $env:BUS_DB" in text
    assert "$journalDir = Get-JournalDir" in text


def test_smoke_cleanup_uses_display_quantity_contract() -> None:
    text = Path("scripts/smoke.ps1").read_text(encoding="utf-8")
    cleanup = text.split('Step "10. Cleanup"', maxsplit=1)[1]

    assert "stock_on_hand_display" in cleanup
    assert "cleanup:item:{0}.stock_on_hand_display.value" in cleanup
    assert "uom = $onHandUom" in cleanup
    assert 'Invoke-Json GET ($BaseUrl + "/app/items/$id")' in cleanup
    assert "Archived Item {0} (history preserved)" in cleanup
    assert "[decimal]$current.qty_stored" not in cleanup
    assert 'uom = "ea"' not in cleanup
    assert "Dev Mode: ON" not in text


@pytest.mark.parametrize("route,status", [("/health", 404), ("/_smoke/other/health", 404),
                                            ("/_smoke/current/health", 200),
                                            ("/_smoke/current/app/items", 200)])
def test_smoke_adapter_scopes_requests(route, status):
    import asyncio
    from scripts.smoke_target import scoped_app

    sent = []

    async def send(message):
        sent.append(message)

    async def app(scope, receive, reply):
        assert scope["path"] in ("/health", "/app/items")
        assert scope["raw_path"] == scope["path"].encode()
        await reply({"type": "http.response.start", "status": 200, "headers": []})

    wrapper = scoped_app(app, "current", "proof")
    asyncio.run(wrapper({"type": "http", "path": route, "raw_path": route.encode()}, None, send))
    assert sent[0]["status"] == status
    expected = b"proof" if route == "/_smoke/current/health" else None
    assert dict(sent[0]["headers"]).get(b"x-smoke-run") == expected


@pytest.mark.parametrize("override", ["BUS_DB", "BUSCORE_HOME", "LOCALAPPDATA"])
def test_smoke_adapter_refuses_unrelated_state(tmp_path, monkeypatch, override):
    from uuid import uuid4
    from scripts.smoke_target import create_app

    run = str(uuid4())
    root = tmp_path / ("buscore-smoke-" + run)
    monkeypatch.setenv("BUS_SMOKE_RUN", run)
    monkeypatch.setenv("BUS_SMOKE_PROOF", uuid4().hex)
    monkeypatch.setenv("LOCALAPPDATA", str(root))
    monkeypatch.setenv("BUS_DB", str(root / "app.db"))
    monkeypatch.setenv("BUSCORE_HOME", str(root / "BUSCore"))
    monkeypatch.setenv(override, str(tmp_path / "unrelated"))
    with pytest.raises(RuntimeError, match="disposable"):
        create_app()


def test_smoke_requires_proof_and_isolated_profile():
    helper = _helper("smoke_isolated.ps1")
    assert helper.index('$resp.Headers["X-Smoke-Run"] -ceq $proof') < helper.index("$healthy = $true")
    assert '/_smoke/{2}' in helper and '-BaseUrl $baseUrl' in helper
    build = _helper("build_core.ps1").split("function Assert-LaunchSmoke", 1)[1]
    assert build.index("$env:BUSCORE_HOME = $configRoot") < build.index("$process = Start-Process")
    assert "$env:BUSCORE_HOME = $savedBusCoreHome" in build
    for script in (helper, build):
        assert 'BUS_MANUFACTURING_JOURNAL' in script and 'BUS_INVENTORY_JOURNAL' in script
        assert 'SetEnvironmentVariable($key, $savedOverrides[$key])' in script
