# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Run Bandit once, reporting Low findings and blocking Medium, High or scan errors."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGETS = ("core", "tgc", "scripts", "fuzz", "launcher.py")
EXCLUDES = "tests,build,dist,.venv,.pytest_cache,.tmp_test_deps_*,.tmp_localappdata_*,.gate-pytest-*,.artifacts"


def evaluate(report, status):
    findings = report["results"]
    if not isinstance(findings, list) or report["errors"] != []:
        raise ValueError("Incomplete scan or files skipped due to errors")
    if status != int(bool(findings)):
        raise ValueError("Bandit exit code and report disagree")
    totals = report["metrics"]["_totals"]
    if totals["loc"] <= 0 or totals.get("SEVERITY.UNDEFINED", 0):
        raise ValueError("Empty scan or unknown severity")
    counts = {"LOW": 0, "MEDIUM": 0, "HIGH": 0}
    for finding in findings:
        level = finding["issue_severity"]
        counts[level] += 1
        print(json.dumps({key: finding[key] for key in
                          ("filename", "line_number", "test_id", "issue_severity", "issue_confidence", "issue_text")}))
    if any(totals["SEVERITY." + k] != n for k, n in counts.items()):
        raise ValueError("Report totals disagree with findings")
    print("Bandit counts:", counts)
    return int(bool(counts["MEDIUM"] or counts["HIGH"]))


def main():
    try:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bandit.json"
            result = subprocess.run(
                [sys.executable, "-m", "bandit", "-r", *TARGETS, "-x", EXCLUDES,
                 "--severity-level", "low", "--confidence-level", "low",
                 "--format", "json", "--output", str(path)],
                cwd=ROOT, check=False,
            )
            return evaluate(json.loads(path.read_bytes()), result.returncode)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(f"Bandit verification failed: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
