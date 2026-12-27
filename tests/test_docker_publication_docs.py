# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Operator documents name the identifiers the Docker publication workflow uses.

Workflow triggers, authorization and tags are covered by test_docker_publication.py.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(name):
    return (ROOT / name).read_text(encoding="utf-8")


WORKFLOW = _read(".github/workflows/publish-image.yml")
IMAGES = set(re.findall(r"(ghcr\.io/[\w./-]+):", WORKFLOW))


def test_release_document_procedure_matches_the_workflow():
    name = re.search(r"^name: (.+)$", WORKFLOW, re.MULTILINE).group(1).strip()
    variables = set(re.findall(r"\bvars\.(\w+)", WORKFLOW))
    document = _read("05_RELEASE_UPDATE_AND_DEPLOYMENT_FLOW.md")
    section = document.split("\n### Docker image publication\n")[1].split("\n## ")[0]

    assert name in section
    assert variables and all(variable in section for variable in variables)
    assert len(IMAGES) == 1
    assert all(image + ":latest" in section for image in IMAGES)


def test_readme_pulls_the_published_image():
    assert set(re.findall(r"ghcr\.io/[\w-]+/[\w-]+", _read("README.md"))) == IMAGES
