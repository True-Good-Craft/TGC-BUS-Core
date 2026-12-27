# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
import json
from pathlib import Path
from subprocess import CompletedProcess

import pytest

from scripts import check_bandit

pytestmark = pytest.mark.unit


def report(*levels):
    totals = {"loc": 10, **{"SEVERITY." + k: levels.count(k) for k in ("LOW", "MEDIUM", "HIGH")}}
    return {"metrics": {"_totals": totals}, "errors": [], "results": [
        {"filename": "test.py", "line_number": 3, "test_id": "example",
         "issue_confidence": "LOW", "issue_severity": level, "issue_text": "example"}
        for level in levels
    ]}


@pytest.mark.parametrize(("levels", "expected"), [
    ((), 0), (("LOW",), 0), (("MEDIUM",), 1), (("LOW", "HIGH"), 1),
])
def test_single_scan_and_threshold(monkeypatch, levels, expected, capsys):
    calls = []

    def run(args, **kwargs):
        calls.append(args)
        assert args[args.index("--severity-level") + 1] == "low"
        assert args[args.index("--confidence-level") + 1] == "low"
        Path(args[-1]).write_text(json.dumps(report(*levels)), encoding="utf8")
        return CompletedProcess(args, int(bool(levels)))

    monkeypatch.setattr(check_bandit.subprocess, "run", run)
    assert check_bandit.main() == expected
    assert len(calls) == 1
    output = capsys.readouterr().out
    for level in levels:
        assert f'"issue_severity": "{level}"' in output


@pytest.mark.parametrize(("payload", "status"), [
    ("", 0), ("{}", 0), ("invalid", 1), (json.dumps(report()), 1),
    (json.dumps(report("LOW")), 2), (json.dumps(report("OTHER")), 1),
    (json.dumps({**report(), "errors": ["parse failure"]}), 0),
    (json.dumps({**report("HIGH"), "results": []}), 0),
])
def test_errors_block_ci(monkeypatch, payload, status):
    def run(args, **kwargs):
        Path(args[-1]).write_text(payload, encoding="utf8")
        return CompletedProcess(args, status)
    monkeypatch.setattr(check_bandit.subprocess, "run", run)
    assert check_bandit.main() == 2


def test_security_job_invokes_single_scan():
    workflow = (check_bandit.ROOT / ".github/workflows/security-audit.yml").read_text(encoding="utf8")
    job = workflow.split("  dependency-audit:")[0]
    assert job.count("python scripts/check_bandit.py") == 1
    assert "bandit -r" not in job
    assert "continue-on-error" not in job
