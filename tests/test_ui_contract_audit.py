# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for the shared UI contract audit and its two wrappers.

Everything runs against synthetic trees in temporary folders. The real UI tree and
the tracked report are never read or written.
"""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import ui_contract_audit as audit
from tests.test_ui_contract_containment import client_text

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
JS = "core/ui/js"
APP = "core/ui/app.js"
EULA_LINE = "const response = await fetch('/license/EULA.md');"
ENDPOINTS = ("/app/stock/in", "/app/stock/out", "/app/purchase", "/app/ledger/history", "/app/manufacture")


def baseline() -> dict[str, str]:
    """A tree that passes, with every allowlisted form present."""
    return {
        f"{JS}/auth.js": client_text() + "\n",
        f"{JS}/api/canonical.js": "".join(f"apiPost('{endpoint}', payload);\n" for endpoint in ENDPOINTS),
        APP: EULA_LINE + "\n",
        f"{JS}/api.js": "export function rawFetch(input, init) { return fetch(input, init); }\n",
        f"{JS}/token.js": "const targets = ['/app/purchase'];\nconst legacy = { qty: 1 };\nconst multiplier = 1;\n"
        "const $fetch = window.fetch.bind(window);\nconst r = await fetch('/session/token');\n",
        f"{JS}/lib/units.js": "const multiplier = 1;\n",
        f"{JS}/utils/measurement.js": "const baseQty = 0;\n",
        f"{JS}/cards/inventory.js": "function format(baseQty) {}\n",
        f"{JS}/cards/recipes.js": "const label = 'mc (1/1000 ea)';\n",
    }


def write_tree(root: Path, sources: dict[str, str]) -> None:
    for name, text in sources.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))


def make_repo(tmp_path: Path, sources: dict[str, str] | None = None) -> Path:
    """Copy the three audit scripts into a temporary repository."""
    root = tmp_path / "repo with space #1"
    (root / "scripts").mkdir(parents=True)
    for suffix in ("py", "ps1", "sh"):
        shutil.copy2(SCRIPTS / f"ui_contract_audit.{suffix}", root / "scripts")
    write_tree(root, baseline() if sources is None else sources)
    return root


def run_engine(root: Path) -> subprocess.CompletedProcess:
    command = [sys.executable, str(root / "scripts" / "ui_contract_audit.py")]
    return subprocess.run(command, capture_output=True, text=True, timeout=60)


def report_of(root: Path) -> str:
    return (root / "reports" / "ui_contract_audit.md").read_text(encoding="utf-8")


def counts_for(extra: dict[str, str]) -> dict[str, int]:
    return audit.build_report({**baseline(), **extra}, "root", "time")[1]


@pytest.mark.integration
def test_clean_tree_passes(tmp_path):
    root = make_repo(tmp_path)
    result = run_engine(root)
    assert result.returncode == 0, result.stderr
    assert "UI contract audit: PASS" in result.stdout
    report = report_of(root)
    assert "- Overall status: **PASS**" in report
    assert "- Final result: **PASS**" in report
    assert "- Search tool: python" in report
    assert set(counts_for({}).values()) == {0}


@pytest.mark.unit
@pytest.mark.parametrize(
    ("line", "group"),
    [
        ("get('/api/items');", "endpoints"),
        ('get("/ledger/x");', "endpoints"),
        ("get('/manufacturing/x');", "endpoints"),
        ("const a = stock_in;", "endpoints"),
        ("send({ qty: 1 });", "payload"),
        ("send({ qty_base : 1 });", "payload"),
        ("send({ quantity_int: 1 });", "payload"),
        ("send({ output_qty: 1 });", "payload"),
        ("send({ qty_required: 1 });", "payload"),
        ("const x = y*1000;", "multiplier"),
        ("const x = y/1000;", "multiplier"),
        ("const x = multiplier;", "multiplier"),
        ("const x = unit_cost_decimal;", "finance"),
        *((f"post('{endpoint}');", "canonical") for endpoint in ENDPOINTS),
        *((f'post("{endpoint}");', "canonical") for endpoint in ENDPOINTS),
    ],
)
def test_one_violation_raises_only_its_count(line, group):
    counts = counts_for({f"{JS}/cards/other.js": line + "\n"})
    assert counts == {**dict.fromkeys(counts, 0), group: 1}


@pytest.mark.integration
def test_auth_failure_reaches_both_summaries(tmp_path):
    sources = baseline()
    sources[f"{JS}/cards/other.js"] = sources[f"{JS}/auth.js"].splitlines()[0]
    root = make_repo(tmp_path, sources)
    result = run_engine(root)
    assert result.returncode == 1
    assert "auth endpoint containment violations: 1" in result.stdout
    assert "- Auth endpoint containment violations: 1" in report_of(root)
    report = report_of(root)
    assert report.index("## Auth endpoint containment check") < report.index("## Summary")


@pytest.mark.unit
def test_payload_exclusion_is_token_js_only():
    assert counts_for({f"{JS}/lib/units.js": "send({ qty: 1 });"})["payload"] == 1
    assert counts_for({f"{JS}/utils/measurement.js": "send({ qty: 1 });"})["payload"] == 1


@pytest.mark.unit
def test_template_literals_stay_undetected():
    counts = counts_for({f"{JS}/cards/other.js": "post(`/app/purchase`); get(`/api/x`);"})
    assert set(counts.values()) == {0}


@pytest.mark.unit
def test_matches_are_sorted_and_source_text_is_kept():
    line = r"get('/api/a\\b'); "
    lines, _ = audit.build_report(
        {**baseline(), f"{JS}/z.js": line, f"{JS}/a.js": "\n" + line + "\n" * 8 + line}, "root", "time"
    )
    hits = [text for text in lines if "/api/a" in text]
    assert hits == [f"{JS}/a.js:2:{line}", f"{JS}/a.js:10:{line}", f"{JS}/z.js:1:{line}"]


@pytest.mark.integration
def test_crlf_bom_and_odd_content_are_scanned(tmp_path):
    sources = {name: text.replace("\n", "\r\n") for name, text in baseline().items()}
    sources[f"{JS}/broken.js"] = "\ufeff{{{ '\x00 " + "x" * 500_000 + " get('/api/x')\r\n"
    root = make_repo(tmp_path, sources)
    result = run_engine(root)
    assert result.returncode == 1, result.stderr
    assert "forbidden endpoints: 1" in result.stdout
    assert b"\r\r" not in (root / "reports" / "ui_contract_audit.md").read_bytes()


def assert_could_not_run(result: subprocess.CompletedProcess) -> None:
    assert result.returncode == 2, result.stdout + result.stderr
    assert "PASS" not in result.stdout
    assert "could not run" in result.stderr


def break_missing_folder(root: Path) -> None:
    shutil.rmtree(root / JS)


def break_folder_is_a_file(root: Path) -> None:
    shutil.rmtree(root / JS)
    (root / JS).write_text("x", encoding="utf-8")


def break_empty_folder(root: Path) -> None:
    shutil.rmtree(root / JS)
    (root / JS).mkdir()


def break_encoding(root: Path) -> None:
    (root / JS / "bad.js").write_bytes(b"\xff\xfe\x00")


def break_missing_entry_script(root: Path) -> None:
    (root / APP).unlink()


def break_page_encoding(root: Path) -> None:
    (root / "core" / "ui" / "shell.html").write_bytes(b"\xff\xfe\x00")


def break_image_among_scripts(root: Path) -> None:
    (root / JS / "icon.png").write_bytes(b"\x89PNG\xff")


@pytest.mark.integration
@pytest.mark.parametrize(
    "breakage",
    [
        break_missing_folder,
        break_folder_is_a_file,
        break_empty_folder,
        break_encoding,
        break_missing_entry_script,
        break_page_encoding,
        break_image_among_scripts,
    ],
)
def test_input_errors_exit_2_and_write_no_report(tmp_path, breakage):
    root = make_repo(tmp_path)
    breakage(root)
    assert_could_not_run(run_engine(root))
    assert not (root / "reports" / "ui_contract_audit.md").exists()


@pytest.mark.integration
@pytest.mark.skipif(
    sys.platform == "win32" or getattr(os, "geteuid", lambda: 0)() == 0,
    reason="needs POSIX file permissions and a non-root user",
)
@pytest.mark.parametrize("target", [f"{JS}/token.js", f"{JS}/lib"])
def test_unreadable_source_exits_2(tmp_path, target):
    root = make_repo(tmp_path)
    path = root / target
    mode = path.stat().st_mode
    path.chmod(0)
    try:
        assert_could_not_run(run_engine(root))
    finally:
        path.chmod(mode)


@pytest.mark.integration
def test_report_write_failure_exits_2(tmp_path):
    root = make_repo(tmp_path)
    (root / "reports" / "ui_contract_audit.md").mkdir(parents=True)
    assert_could_not_run(run_engine(root))
    assert [path.name for path in (root / "reports").iterdir()] == ["ui_contract_audit.md"]


@pytest.mark.integration
def test_later_findings_replace_an_earlier_pass_report(tmp_path):
    root = make_repo(tmp_path)
    assert run_engine(root).returncode == 0
    write_tree(root, {f"{JS}/cards/other.js": "get('/api/x');"})
    assert run_engine(root).returncode == 1
    assert "- Final result: **FAIL**" in report_of(root)


# Network request ownership and quantity rules (carried over from the retired structural guard)


def only(counts: dict[str, int], **expected: int) -> None:
    assert counts == {**dict.fromkeys(counts, 0), **expected}


@pytest.mark.unit
@pytest.mark.parametrize(
    ("path", "line", "group"),
    [
        # Direct fetch: any file under core/ui except the two owners.
        (f"{JS}/cards/other.js", "await fetch('/app/items');", "fetch"),
        (f"{JS}/api/other.js", "await fetch(url);", "fetch"),
        (APP, "await fetch('/app/items');", "fetch"),
        (APP, 'await fetch("/license/EULA.md");', "fetch"),
        (APP, "await fetch('/license/EULA.md?v=1');", "fetch"),
        (APP, EULA_LINE + " await fetch('/app/items');", "fetch"),
        (f"{JS}/cards/other.js", EULA_LINE, "fetch"),
        ("core/ui/shell.html", "<script>fetch('/x')</script>", "fetch"),
        (f"{JS}/cards/other.js", "globalThis.fetch('/x');", "fetch"),
        (f"{JS}/cards/other.js", "$fetch('/x');", "fetch"),
        # window.fetch: token.js only, with or without a call.
        (f"{JS}/cards/other.js", "const f = window.fetch;", "fetch"),
        (f"{JS}/api.js", "const f = window.fetch;", "fetch"),
        # Legacy route, in any quoting and any file type.
        (f"{JS}/cards/other.js", "post('/app/inventory/run');", "endpoints"),
        (f"{JS}/cards/other.js", "post(`/app/inventory/run?x=${id}`);", "endpoints"),
        (f"{JS}/token.js", "post('/app/inventory/run');", "endpoints"),
        ("core/ui/shell.html", '<form action="/app/inventory/run">', "endpoints"),
        # Keys that only the entry script, cards and api/ rule sees.
        (f"{JS}/cards/other.js", "send({ raw_qty: 1 });", "payload"),
        (f"{JS}/api/other.js", "send({ raw_qty : 1 });", "payload"),
        (APP, "send({ raw_qty: 1 });", "payload"),
        (APP, "send({ qty: 1 });", "payload"),
        (APP, "send({ qty_base: 1 });", "payload"),
        (APP, "send({ quantity_int: 1 });", "payload"),
        (APP, "send({ output_qty: 1 });", "payload"),
        (APP, "send({ qty_required: 1 });", "payload"),
        (f"{JS}/cards/other.js", "send({ on_hand_qty_base: 1 });", "payload"),
        # Default unit in cards.
        (f"{JS}/cards/other.js", "send({ uom: 'ea' });", "unit"),
        (f"{JS}/cards/other.js", 'send({ uom: "ea" });', "unit"),
        (f"{JS}/cards/other.js", "send({ uom: item.uom || 'ea' });", "unit"),
    ],
)
def test_carried_over_rule_fails_on_a_violation(path, line, group):
    sources = baseline()
    sources[path] = sources.get(path, "") + line + "\n"
    only(audit.build_report(sources, "root", "time")[1], **{group: 1})


@pytest.mark.unit
@pytest.mark.parametrize(
    ("path", "line"),
    [
        (f"{JS}/api.js", "await fetch(url);"),
        (f"{JS}/cards/other.js", "refetch(); prefetch(x); rawFetch(url); apiFetch(url);"),
        (f"{JS}/cards/other.js", "// the token fetch failed: see window.fetchCount"),
        (f"{JS}/cards/other.js", "get('/app/inventory/running-total');"),
        (f"{JS}/cards/other.js", "const label = item.uom || 'ea'; send({ uom: unit, uom_label: 'each' });"),
        (f"{JS}/cards/other.js", "send({ quantity_decimal: '1', raw_qty_label });"),
        # Outside the scope of the location-limited rules.
        (f"{JS}/lib/other.js", "send({ raw_qty: 1, on_hand_qty_base: 2, uom: 'ea' });"),
        (APP, "send({ uom: 'ea' });"),
    ],
)
def test_carried_over_rule_accepts_allowed_text(path, line):
    sources = baseline()
    sources[path] = sources.get(path, "") + line + "\n"
    only(audit.build_report(sources, "root", "time")[1])


@pytest.mark.unit
def test_windows_and_dotted_paths_keep_the_same_ownership():
    windows = {name.replace("/", "\\"): text for name, text in baseline().items()}
    only(audit.build_report(windows, "root", "time")[1])
    dotted = {"./" + name: text for name, text in baseline().items()}
    only(audit.build_report(dotted, "root", "time")[1])
    windows["core\\ui\\js\\cards\\other.js"] = "fetch('/x'); send({ raw_qty: 1 });"
    lines, counts = audit.build_report(windows, "root", "time")
    only(counts, fetch=1, payload=1)
    assert f"{JS}/cards/other.js:1:fetch('/x'); send({{ raw_qty: 1 }});" in lines


@pytest.mark.unit
def test_conversion_signatures_are_reported_but_never_fail():
    extra = {f"{JS}/lib/units.js": "const a = toMetricBase(x); const b = fromBaseQty(y) / 1000;\n"}
    lines, counts = audit.build_report({**baseline(), **extra}, "root", "time")
    only(counts)
    assert f"{JS}/lib/units.js:1:{extra[f'{JS}/lib/units.js'].strip()}" in lines
    assert "- Final result: **PASS**" in lines
    assert any(line.startswith("- Conversion signature notes (informational, not a failure): ") for line in lines)


@pytest.mark.integration
def test_images_outside_the_script_folder_are_not_read(tmp_path):
    root = make_repo(tmp_path)
    (root / "core" / "ui" / "logo.PNG").write_bytes(b"\x89PNG\r\n\x1a\n\xff")
    result = run_engine(root)
    assert result.returncode == 0, result.stderr


@pytest.mark.integration
def test_violation_outside_the_script_folder_exits_1(tmp_path):
    root = make_repo(tmp_path)
    write_tree(root, {"core/ui/shell.html": "<script>fetch('/x')</script>\n"})
    result = run_engine(root)
    assert result.returncode == 1, result.stderr
    assert "network request ownership violations: 1" in result.stdout
    assert "core/ui/shell.html:1:" in report_of(root)


@pytest.mark.integration
def test_console_output_names_counts_but_quotes_no_source(tmp_path):
    root = make_repo(tmp_path)
    write_tree(root, {f"{JS}/cards/other.js": "fetch('/x'); // private-marker-9f3\n"})
    result = run_engine(root)
    assert result.returncode == 1
    assert "private-marker-9f3" not in result.stdout + result.stderr
    assert "private-marker-9f3" in report_of(root)


# Wrapper tests


def find_bash() -> str | None:
    if sys.platform != "win32":
        return shutil.which("bash")
    # A bare "bash" on Windows can be WSL, so use the one shipped with Git.
    git = shutil.which("git")
    if not git:
        return None
    for parent in Path(git).resolve().parents:
        bash = parent / "bin" / "bash.exe"
        if bash.is_file():
            return str(bash)
    return None


SHELLS = {
    "bash": (find_bash(), "sh", []),
    "powershell": (shutil.which("powershell"), "ps1", ["-NoProfile", "-ExecutionPolicy", "Bypass", "-File"]),
    "pwsh": (shutil.which("pwsh"), "ps1", ["-NoProfile", "-ExecutionPolicy", "Bypass", "-File"]),
}


@pytest.fixture(params=list(SHELLS))
def shell(request):
    executable, suffix, options = SHELLS[request.param]
    if executable is None:
        pytest.skip(f"{request.param} is not available")
    return executable, suffix, options


def run_wrapper(shell, root: Path, cwd: Path, *, path: str | None = None, relative: bool = False):
    executable, suffix, options = shell
    script = str(root / "scripts" / f"ui_contract_audit.{suffix}")
    if relative:
        script = os.path.relpath(script, cwd)
    env = dict(os.environ)
    env["PATH"] = str(Path(sys.executable).parent) if path is None else path
    if path is None:
        env["PATH"] += os.pathsep + os.environ.get("PATH", "")
    return subprocess.run(
        [executable, *options, script], cwd=cwd, env=env, capture_output=True, text=True, timeout=120
    )


@pytest.mark.integration
@pytest.mark.parametrize("relative", [False, True])
def test_wrapper_passes_from_another_folder(shell, tmp_path, relative):
    root = make_repo(tmp_path)
    outside = tmp_path / "somewhere else"
    outside.mkdir()
    result = run_wrapper(shell, root, outside, relative=relative)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "UI contract audit: PASS" in result.stdout
    assert "- Final result: **PASS**" in report_of(root)
    assert list(outside.iterdir()) == []


@pytest.mark.integration
@pytest.mark.parametrize(
    ("extra", "code"),
    [
        ({f"{JS}/cards/other.js": "get('/api/x');"}, 1),
        ({f"{JS}/cards/other.js": "send({ uom: 'ea' });"}, 1),
        ({"core/ui/shell.html": "<script>window.fetch</script>"}, 1),
        ({f"{JS}/bad.js": None}, 2),
    ],
)
def test_wrapper_passes_on_the_exit_code(shell, tmp_path, extra, code):
    root = make_repo(tmp_path)
    for name, text in extra.items():
        if text is None:
            (root / name).write_bytes(b"\xff")
        else:
            write_tree(root, {name: text})
    result = run_wrapper(shell, root, tmp_path)
    assert result.returncode == code, result.stdout + result.stderr
    assert "PASS" not in result.stdout


@pytest.mark.integration
def test_wrapper_without_python_exits_2(shell, tmp_path):
    root = make_repo(tmp_path)
    empty = tmp_path / "no tools"
    empty.mkdir()
    result = run_wrapper(shell, root, tmp_path, path=str(empty))
    assert_could_not_run(result)
    assert "Python" in result.stderr
    assert not (root / "reports").exists()


@pytest.mark.integration
def test_wrapper_needs_no_search_tool(shell, tmp_path):
    root = make_repo(tmp_path)
    python_folder = str(Path(sys.executable).parent)
    if sys.platform != "win32":
        folder = tmp_path / "python only"
        folder.mkdir()
        (folder / "python3").symlink_to(sys.executable)
        python_folder = str(folder)
    assert shutil.which("rg", path=python_folder) is None
    assert shutil.which("grep", path=python_folder) is None
    result = run_wrapper(shell, root, tmp_path, path=python_folder)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.integration
def test_wrappers_write_the_same_report(tmp_path):
    available = [value for value in SHELLS.values() if value[0] is not None]
    if {suffix for _, suffix, _ in available} != {"sh", "ps1"}:
        pytest.skip("needs both bash and PowerShell")
    root = make_repo(tmp_path, {**baseline(), f"{JS}/cards/other.js": 'post("/app/purchase");'})
    reports = []
    for value in available:
        result = run_wrapper(value, root, tmp_path)
        assert result.returncode == 1, result.stdout + result.stderr
        reports.append(re.sub(r"^- Timestamp.*$", "", report_of(root), flags=re.MULTILINE))
    assert all(report == reports[0] for report in reports)


@pytest.mark.integration
def test_powershell_keeps_the_caller_folder_and_sets_the_exit_code(tmp_path):
    available = [executable for executable, suffix, _ in SHELLS.values() if suffix == "ps1" and executable]
    if not available:
        pytest.skip("PowerShell is not available")
    root = make_repo(tmp_path)
    script = root / "scripts" / "ui_contract_audit.ps1"
    command = f"Set-Location '{tmp_path}'; & '{script}'; \"code=$LASTEXITCODE\"; (Get-Location).Path"
    env = dict(os.environ)
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env.get("PATH", "")
    for executable in available:
        result = subprocess.run(
            [executable, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
            env=env, capture_output=True, text=True, timeout=120,
        )
        lines = result.stdout.strip().splitlines()
        assert lines[-2] == "code=0", result.stdout + result.stderr
        assert Path(lines[-1]).resolve() == tmp_path.resolve()


@pytest.mark.unit
def test_shell_wrapper_has_unix_line_endings():
    assert b"\r" not in (SCRIPTS / "ui_contract_audit.sh").read_bytes()
