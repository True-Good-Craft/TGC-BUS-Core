# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The release gate receipt and the publication handoff, in disposable repositories.

The gate runs as a copy with stand-ins for its environment, tests, smoke and build.
The synthetic build writes files and a real build record. Nothing is built, signed,
installed or published.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from tests.test_release_preflight import (  # noqa: F401  (template and repo are fixtures)
    BASE_TAG,
    REPO_ROOT,
    VERSION,
    WINDOWS_ONLY,
    Repo,
    _built,
    _record,
    _statuses,
    release_preflight,
    repo,
    template,
)

SCRIPT_DIR = REPO_ROOT / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))
try:
    import release_distribution
finally:
    sys.path.remove(str(SCRIPT_DIR))

pytestmark = pytest.mark.integration

ZIP = f"BUS-Core-{VERSION}.zip"
EXE = f"BUS-Core-{VERSION}.exe"
GATE = f"BUS-Core-{VERSION}.gate.json"
BUILD = f"BUS-Core-{VERSION}.build.json"
EARLY = "2000-01-01T00:00:00Z"


def _tool(repo: Repo, *arguments: str) -> tuple[int, str]:
    result = subprocess.run(
        [sys.executable, "-B", str(repo.root / "scripts" / "release_distribution.py"), *arguments],
        cwd=repo.holder, env=repo.env, capture_output=True, text=True, errors="replace", timeout=90,
    )
    return result.returncode, result.stdout + result.stderr


def _recorded(repo: Repo) -> Path:
    """A synthetic signed release build with its record, and no receipt."""
    dist, evidence = _built(repo, "release")
    code, output, _ = _record(repo, evidence, _statuses("release"), signed=True)
    assert code == 0, output
    return dist


def _receipt(repo: Repo, *, started: str = EARLY, commit: str | None = None) -> tuple[int, str]:
    return _tool(
        repo, "receipt", "--version", VERSION, "--dist", str(repo.root / "dist"),
        "--invocation", "run-1", "--started-utc", started,
        "--commit", commit or repo.git("rev-parse", "HEAD"),
    )


def _passed(repo: Repo) -> Path:
    dist = _recorded(repo)
    code, output = _receipt(repo)
    assert code == 0, output
    return dist


def _handoff(repo: Repo) -> tuple[int, str]:
    return _tool(repo, "handoff", "--version", VERSION)


def _requests(repo: Repo) -> list[Path]:
    return sorted((repo.root / "publication" / VERSION).glob("request-*.json"))


def test_a_passed_gate_and_unchanged_files_make_a_request(repo):
    dist = _passed(repo)

    gate = json.loads((dist / GATE).read_text(encoding="utf-8"))
    assert gate["invocation"] == "run-1" and gate["commit"] == repo.git("rev-parse", "HEAD")
    assert gate["record"] == {"name": BUILD, "sha256": hashlib.sha256((dist / BUILD).read_bytes()).hexdigest()}
    assert gate["gate_started_utc"] <= gate["passed_at_utc"]

    code, output = _handoff(repo)

    assert code == 0 and "not an approval or proof of authenticity" in output, output
    assert "Nothing was published or contacted" in output
    [request] = _requests(repo)
    content = json.loads(request.read_text(encoding="utf-8"))
    data = (dist / ZIP).read_bytes()
    assert content["kind"] == "publication-request" and content["tag"] == f"v{VERSION}"
    assert content["asset"] == {"name": ZIP, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    assert content["commit"] == gate["commit"]
    text = request.read_text(encoding="utf-8")
    assert str(repo.holder) not in text and repo.holder.as_posix() not in text
    # The new folder is ignored, so the source stays clean for the next build.
    assert repo.git("status", "--porcelain", "--untracked-files=all") == ""


def test_a_repeated_handoff_keeps_every_earlier_request(repo):
    _passed(repo)
    assert _handoff(repo)[0] == 0
    [first] = _requests(repo)
    before = first.read_bytes()

    code, output = _handoff(repo)

    assert code == 0 and "[WARN]" not in output, output
    assert len(_requests(repo)) == 2 and first.read_bytes() == before


def test_an_earlier_request_for_other_bytes_and_a_leftover_write_are_reported(repo):
    _passed(repo)
    folder = repo.root / "publication" / VERSION
    folder.mkdir(parents=True)
    (folder / "request-20000101T000000Z-000000000000-1.json").write_text(
        json.dumps({"asset": {"sha256": "0" * 64}}), encoding="utf-8"
    )
    (folder / ".request-interrupted.tmp").write_text("{", encoding="utf-8")

    code, output = _handoff(repo)

    assert code == 0, output
    assert "names a different ZIP" in output and "do not reuse the version" in output
    assert "interrupted write" in output and len(_requests(repo)) == 2


def test_a_direct_build_has_no_receipt_to_hand_off(repo):
    _recorded(repo)

    code, output = _handoff(repo)

    assert code == 1 and "no release gate receipt" in output, output
    assert not (repo.root / "publication").exists()


def _edit_json(path: Path, **changes) -> None:
    content = json.loads(path.read_text(encoding="utf-8"))
    content.update(changes)
    path.write_text(json.dumps(content), encoding="utf-8")


def _changed_record(repo, dist):
    _edit_json(dist / BUILD, internal_version="9.9.9.9")


def _new_record(repo, dist):
    # A later build replaces the record; the old receipt is left behind.
    _edit_json(dist / BUILD, built_at_utc="2099-01-01T00:00:00Z")


def _swapped_zip(repo, dist):
    with zipfile.ZipFile(dist / ZIP, "w") as archive:
        archive.writestr(EXE, b"MZ swapped")


def _changed_exe(repo, dist):
    (dist / EXE).write_bytes(b"MZ changed")


def _missing_zip(repo, dist):
    (dist / ZIP).unlink()


def _other_receipt_version(repo, dist):
    _edit_json(dist / GATE, version="9.9.9")


def _broken_receipt(repo, dist):
    (dist / GATE).write_text("{", encoding="utf-8")


def _head_moved(repo, dist):
    repo.git("commit", "-q", "--allow-empty", "-m", "moved")


@pytest.mark.parametrize(
    ("damage", "message"),
    [
        (_changed_record, "different build record"),
        (_new_record, "different build record"),
        (_swapped_zip, f"{ZIP} in dist/ differs"),
        (_changed_exe, f"{EXE} in dist/ differs"),
        (_missing_zip, "is not a file in dist/"),
        (_other_receipt_version, "not a release gate receipt"),
        (_broken_receipt, "cannot be used"),
        (_head_moved, "HEAD is not the built commit"),
    ],
)
def test_the_handoff_refuses_evidence_that_no_longer_matches(repo, damage, message):
    damage(repo, _passed(repo))

    code, output = _handoff(repo)

    assert code == 1 and message in output, output
    assert not (repo.root / "publication").exists()


def test_a_zip_that_holds_another_executable_is_refused_even_with_a_matching_record(repo):
    dist = _recorded(repo)
    _swapped_zip(repo, dist)
    data = (dist / ZIP).read_bytes()
    record = json.loads((dist / BUILD).read_text(encoding="utf-8"))
    record["artifacts"][-1].update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    (dist / BUILD).write_text(json.dumps(record), encoding="utf-8")

    code, output = _receipt(repo)

    assert code == 1 and "differs from the build record" in output, output
    assert not (dist / GATE).exists()


@pytest.mark.parametrize(
    ("arguments", "change", "message"),
    [
        ({"started": "2099-01-01T00:00:00Z"}, None, "older than this gate run"),
        ({"commit": "c" * 40}, None, "names another commit"),
        ({}, lambda repo: repo.write("notes.txt", "x\n"), "no longer the clean commit"),
        ({}, lambda repo: (repo.root / "dist" / EXE).write_bytes(b"MZ changed"), "differs from the build record"),
        ({}, lambda repo: _edit_json(repo.root / "dist" / BUILD, signed=False), "Build record signed"),
        ({}, lambda repo: (repo.root / "dist" / BUILD).unlink(), "no build record"),
    ],
)
def test_the_receipt_is_refused_without_this_runs_evidence(repo, arguments, change, message):
    dist = _recorded(repo)
    if change:
        change(repo)

    code, output = _receipt(repo, **arguments)

    assert code == 1 and message in output, output
    assert not list(dist.glob("*.gate.json*"))


def test_an_existing_receipt_is_never_replaced(repo):
    dist = _passed(repo)
    before = (dist / GATE).read_bytes()

    code, output = _receipt(repo)

    assert code == 2 and "already exists" in output, output
    assert (dist / GATE).read_bytes() == before and not list(dist.glob("*.tmp"))


def test_an_interrupted_write_leaves_nothing(tmp_path, monkeypatch):
    def _fail(*_args):
        raise OSError("interrupted")

    monkeypatch.setattr(release_distribution.os, "rename", _fail)

    with pytest.raises(OSError, match="interrupted"):
        release_distribution.write_new(tmp_path / "request.json", {"schema": 1})

    assert list(tmp_path.iterdir()) == []


# --- The release gate itself ----------------------------------------------------

GATE_STAND_IN = r'''
$joined = $args -join " "
if ($joined -like "*release_preflight.py*" -or $joined -like "*release_distribution.py*") {
  & $env:REAL_PYTHON @args
  exit $LASTEXITCODE
}
Add-Content -LiteralPath $env:CALLS -Value $joined
if ($env:FAIL_ON -and $joined -like "*$($env:FAIL_ON)*") { exit 9 }
if ($args[0] -eq "-c") {
  if ($joined -like "*core.version*") { $env:FIXTURE_VERSION } else { "3.11" }
}
exit 0
'''

BUILD_STUB = r'''param([string]$BuildPythonPath, [switch]$Release, [string]$SignerThumbprint,
  [string]$TimestampUrl, [string]$SignToolPath, [switch]$DiscardPriorOutputs, [string]$TraceBase)
if ($env:FAIL_ON -eq "build") { exit 9 }
$mode = if ($Release) { "release" } else { "unsigned" }
& $env:REAL_PYTHON -B $env:SYNTHETIC_BUILD (Split-Path -Parent $PSScriptRoot) $mode
exit $LASTEXITCODE
'''

SYNTHETIC_BUILD = r'''
import os, shutil, subprocess, sys, zipfile
from pathlib import Path

root, mode = Path(sys.argv[1]), sys.argv[2]
version = os.environ["FIXTURE_VERSION"]
preflight = str(root / "scripts" / "release_preflight.py")
dist = root / "dist"
if dist.exists():
    (root / "dist-previous").mkdir(exist_ok=True)
    shutil.move(str(dist), str(root / "dist-previous" / "synthetic"))
dist.mkdir()
(root / "build").mkdir(exist_ok=True)

lines = subprocess.run(
    [sys.executable, "-B", preflight, "check", "--mode", mode], capture_output=True, text=True, check=True
).stdout.splitlines()
evidence = root / "build" / "source-evidence.json"
evidence.write_text(next(l for l in lines if l.startswith("PREFLIGHT-EVIDENCE=")).split("=", 1)[1])

signed = mode == "release"
final = b"MZ synthetic" + (b" signed" if signed else b"")
(dist / "BUS-Core.exe").write_bytes(b"MZ synthetic")
(dist / f"BUS-Core-{version}.exe").write_bytes(final)
bundle = f"BUS-Core-{version}.zip" if signed else f"BUS-Core-{version}-unsigned.zip"
with zipfile.ZipFile(dist / bundle, "w") as archive:
    archive.writestr(f"BUS-Core-{version}.exe", final)
statuses = {"BUS-Core.exe": "NotSigned", f"BUS-Core-{version}.exe": "Valid" if signed else "NotSigned",
            bundle: "NotApplicable"}
sys.exit(subprocess.run(
    [sys.executable, "-B", preflight, "record", "--evidence", str(evidence), "--dist", str(dist),
     "--name", "BUS-Core", "--effective-version", version, "--pyinstaller-version", "6.21.0",
     *(["--signed"] if signed else []), *[f"--artifact={k}={v}" for k, v in statuses.items()]]
).returncode)
'''

# Windows reports synthetic files as unsigned, so the gate's own signature check is replaced.
SIGNATURE_STAND_IN = (
    "function Get-AuthenticodeSignature { param([string]$FilePath) "
    "[pscustomobject]@{ Status = $env:SIGNATURE_STATUS; SignerCertificate = "
    "[pscustomobject]@{ Thumbprint = '55474aa9a2d562022a6590d487045e069457f985' } } }"
)


def _gate_fixture(repo: Repo) -> Repo:
    gate = (SCRIPT_DIR / "release-check.ps1").read_text(encoding="utf-8-sig")
    venv = "$VenvPython = Join-Path $TempVenvRoot 'Scripts\\python.exe'"
    assert gate.count(venv) == 1
    repo.write("scripts/release-check.ps1", gate.replace(venv, "$VenvPython = $env:STAND_IN"))
    repo.write("scripts/build_core.ps1", BUILD_STUB)
    repo.write("scripts/smoke_isolated.ps1", "param([string]$PythonPath)\nexit 0\n")
    repo.write("scripts/verify_release_artifact.py", "")
    repo.write("BUS-Core.spec", "")
    repo.bump(3)
    repo.commit("gate with stand-ins")
    (repo.holder / "stand-in.ps1").write_text(GATE_STAND_IN, encoding="ascii")
    (repo.holder / "synthetic_build.py").write_text(SYNTHETIC_BUILD, encoding="utf-8")
    # A receipt left by an earlier successful run.
    repo.write(f"dist/{GATE}", '{"earlier": true}')
    return repo


def _gate(repo: Repo, *arguments: str, fail_on: str = "", signature: str = "Valid") -> tuple[int, str, list[str]]:
    calls = repo.holder / "calls.txt"
    calls.unlink(missing_ok=True)
    stand_in = repo.holder / "stand-in.ps1"
    script = repo.root / "scripts" / "release-check.ps1"
    command = (
        f"{SIGNATURE_STAND_IN}; & '{script}' -BuildPythonPath '{stand_in}' {' '.join(arguments)}; "
        "exit $LASTEXITCODE"
    )
    powershell = Path(os.environ["SystemRoot"]) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    result = subprocess.run(
        [str(powershell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", command],
        cwd=repo.holder,
        env={
            **repo.env, "REAL_PYTHON": sys.executable, "CALLS": str(calls), "STAND_IN": str(stand_in),
            "SYNTHETIC_BUILD": str(repo.holder / "synthetic_build.py"), "FIXTURE_VERSION": VERSION,
            "FAIL_ON": fail_on, "SIGNATURE_STATUS": signature,
            "TEMP": str(repo.holder), "TMP": str(repo.holder),
        },
        stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=180,
    )
    made = calls.read_text(encoding="utf-8-sig").splitlines() if calls.exists() else []
    return result.returncode, result.stdout + result.stderr, made


def _receipts(repo: Repo) -> list[str]:
    """Contents of every receipt still in place, wherever the build moved dist/."""
    return [path.read_text(encoding="utf-8") for path in repo.root.rglob("*.gate.json")]


def _retired(repo: Repo) -> list[Path]:
    return list(repo.root.rglob("*.gate.json.retired-*"))


@WINDOWS_ONLY
def test_a_passed_release_gate_writes_the_receipt_last(repo):
    _gate_fixture(repo)

    code, output, calls = _gate(repo, "-Release")

    assert code == 0 and "[PASS] Release check passed." in output, output
    assert output.index("Build record written") < output.index("Release gate receipt written")
    assert output.index("Release gate receipt written") < output.index("[PASS] Release check passed.")
    # The stages, in order, as far as the stand-in sees them.
    order = ["-m venv", "pip install", "pip check", "compileall", "-m pytest",
             "validate_version_governance.py", "validate_change_trace.py", "sync_version.py", "refresh_locks.py"]
    positions = [next(i for i, call in enumerate(calls) if step in call) for step in order]
    assert positions == sorted(positions), calls
    [current] = _receipts(repo)
    assert json.loads(current)["commit"] == repo.git("rev-parse", "HEAD")
    [retired] = _retired(repo)
    assert retired.read_text(encoding="utf-8") == '{"earlier": true}'

    code, output = _handoff(repo)
    assert code == 0 and len(_requests(repo)) == 1, output


@WINDOWS_ONLY
@pytest.mark.parametrize(
    "failure",
    [
        {"fail_on": "pip check"},
        {"fail_on": "-m pytest"},
        {"fail_on": "refresh_locks"},
        {"fail_on": "build"},
        {"signature": "HashMismatch"},
    ],
    ids=["dependencies", "tests", "locks", "build", "signature-after-build"],
)
def test_a_failed_release_gate_leaves_no_receipt(repo, failure):
    _gate_fixture(repo)

    code, output, _ = _gate(repo, "-Release", **failure)

    assert code != 0 and "[PASS] Release check passed." not in output, output
    assert _receipts(repo) == [] and len(_retired(repo)) == 1
    code, output = _handoff(repo)
    assert code == 1 and "no release gate receipt" in output, output


@WINDOWS_ONLY
def test_a_refused_preflight_still_retires_the_earlier_receipt(repo):
    _gate_fixture(repo).write("notes.txt", "x\n")

    code, output, calls = _gate(repo, "-Release")

    assert code != 0 and "Staged, modified or untracked" in output, output
    assert _receipts(repo) == [] and len(_retired(repo)) == 1
    assert len(calls) == 1, calls


@WINDOWS_ONLY
def test_an_unsigned_gate_writes_no_receipt(repo):
    _gate_fixture(repo)

    code, output, _ = _gate(repo)

    assert code == 0, output
    assert "receipt" not in output.lower()
    # The earlier one moved with the earlier outputs, and was not rewritten.
    assert _receipts(repo) == ['{"earlier": true}'] and not (repo.root / "dist" / GATE).exists()


@WINDOWS_ONLY
def test_a_plan_leaves_the_earlier_receipt_in_place(repo):
    _gate_fixture(repo)

    code, output, calls = _gate(repo, "-Plan", "-Release")

    assert code == 0, output
    assert "would be renamed first" in output and "Release gate receipt" in output
    assert calls == [] and _receipts(repo) == ['{"earlier": true}'] and _retired(repo) == []


def test_only_the_release_gate_asks_for_a_receipt():
    build = (SCRIPT_DIR / "build_core.ps1").read_text(encoding="utf-8")
    gate = (SCRIPT_DIR / "release-check.ps1").read_text(encoding="utf-8")

    assert "release_distribution" not in build and "gate.json" not in build
    assert gate.count("'receipt'") == 1
    assert gate.index("Release artifact signature is not valid") < gate.index("'receipt'")
    assert gate.index("'receipt'") < gate.index("[PASS] Release check passed.")


def test_the_publication_folder_is_ignored():
    for name in (".gitignore", ".dockerignore"):
        assert "publication/" in (REPO_ROOT / name).read_text(encoding="utf-8").splitlines()
