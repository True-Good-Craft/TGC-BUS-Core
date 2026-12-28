# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""CI runs the UI contract audit once per workflow run, and a failure stops the job."""

import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"
COMMAND = "python scripts/ui_contract_audit.py"


def ci_text() -> str:
    return (WORKFLOWS / "ci.yml").read_text(encoding="utf-8")


def steps() -> list[str]:
    """The blocks of the only job's step list, in order."""
    return ci_text().split("\n    steps:\n", 1)[1].split("\n      - ")


def test_only_one_workflow_step_runs_the_audit():
    found = {
        path.name: path.read_text(encoding="utf-8").count("ui_contract_audit")
        for path in WORKFLOWS.glob("*.y*ml")
    }
    assert {name: count for name, count in found.items() if count} == {"ci.yml": 1}


def test_the_audit_runs_on_one_matrix_leg_and_cannot_be_ignored():
    step = next(block for block in steps() if COMMAND in block)
    assert step.strip().splitlines() == [
        "name: UI contract audit",
        "        if: matrix.os == 'ubuntu-latest'",
        f"        run: {COMMAND}",
    ]
    assert re.findall(r"^\s+- os: (\S+)$", ci_text(), re.MULTILINE).count("ubuntu-latest") == 1
    assert "continue-on-error" not in ci_text()


def test_the_audit_runs_after_python_setup_and_before_the_expensive_steps():
    names = [block.strip().splitlines()[0].removeprefix("- name: ").removeprefix("name: ") for block in steps()]
    order = [names.index(name) for name in (
        "Set up Python", "UI contract audit", "Install locked runtime and test tooling", "Run tests",
    )]
    assert order == sorted(order)


def test_the_report_with_source_excerpts_is_not_uploaded():
    assert "upload-artifact" not in ci_text()
