# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Offline checks for the Docker workflow. Never invoke Docker."""
import os
import shutil
import subprocess
from pathlib import Path
from textwrap import dedent

import pytest

WORKFLOW = (Path(__file__).resolve().parents[1] / ".github/workflows/publish-image.yml").read_text()
HEADER, JOBS = WORKFLOW.split("\njobs:\n")
VERIFY, REST = JOBS.split("\n  authorize:\n")
AUTH, PUBLISH = REST.split("\n  build-and-push:\n")


def test_pull_requests_build_only():
    assert HEADER.split("\non:\n")[1].strip() == "pull_request:\n  workflow_dispatch:\n\npermissions: {}"
    assert "if: github.event_name == 'pull_request'" in VERIFY
    assert "docker/build-push-action@" in VERIFY and "push: false" in VERIFY
    assert "persist-credentials: false" in VERIFY
    for forbidden in ("login-action", "secrets.", "write", "push: true", "outputs:"):
        assert forbidden not in VERIFY


def test_publish_depends_on_dispatch_authorization():
    assert "if: github.event_name == 'workflow_dispatch'" in AUTH
    assert "permissions: {}" in AUTH and "vars.BUS_CORE_DOCKER_PUBLISHER" in AUTH
    assert PUBLISH.startswith("    needs: authorize\n    if: github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/main'\n")
    assert WORKFLOW.count("push: true") == 1 and "push: true" in PUBLISH
    for tag in ("latest", "$"+"{{ github.sha }}"):
        assert "ghcr.io/true-good-craft/tgc-bus-core:" + tag in PUBLISH


@pytest.mark.parametrize("override", [
    {}, {"PUBLISHER": ""}, {"GITHUB_ACTOR": "other"},
    {"GITHUB_TRIGGERING_ACTOR": "other"}, {"GITHUB_REPOSITORY": "other/fork"},
    {"GITHUB_REF": "refs/heads/Main"}, {"GITHUB_REF": "refs/tags/main"},
])
def test_actual_authorization_script(override):
    bash = shutil.which("bash")
    if os.name == "nt":
        git_bash = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Git/bin/bash.exe"
        bash = str(git_bash) if git_bash.is_file() else None
    if not bash:
        pytest.skip("Requires Bash or Git Bash")
    env = dict(os.environ, PUBLISHER="owner", GITHUB_ACTOR="owner",
               GITHUB_TRIGGERING_ACTOR="owner", GITHUB_REF="refs/heads/main",
               GITHUB_REPOSITORY="True-Good-Craft/TGC-BUS-Core")
    env.update(override)
    script = dedent(AUTH.split("        run: |\n")[1])
    result = subprocess.run([bash, "--noprofile", "--norc", "-eu", "-c", script],
                            env=env, capture_output=True, timeout=10)
    assert result.returncode == (1 if override else 0), result.stderr
