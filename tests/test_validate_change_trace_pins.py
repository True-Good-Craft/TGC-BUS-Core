# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Text rules of the pin-only exception, checked on the guard's own pure functions.

Git behaviour (eligible paths, modes, renames, untracked files, line endings, encoding,
author) and the wiring from Git to these functions are covered end to end in
``test_validate_change_trace.py``, which shares the samples below.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

SCRIPT_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))  # the guard imports its sibling script by name
try:
    import validate_change_trace as guard
finally:
    sys.path.remove(str(SCRIPT_DIR))

pytestmark = pytest.mark.unit

SHA_A, SHA_B, SHA_C = "a" * 40, "b" * 40, "c" * 40
CHECKOUT = f"actions/checkout@{SHA_A} # v7.0.1"
PYTHON = f"actions/setup-python@{SHA_A} # v7.1.0"
NEW_CHECKOUT = f"actions/checkout@{SHA_B} # v7.1.0"
MAJOR_CHECKOUT = f"actions/checkout@{SHA_B} # v8.0.0"
WORKFLOW = f"""name: CI

on:
  push:
    branches: [ "main" ]
  pull_request:

permissions:
  contents: read

jobs:
  build-test:
    name: Tests (${{{{ matrix.os }}}}, Python 3.12)
    runs-on: ${{{{ matrix.os }}}}
    strategy:
      matrix:
        include:
          - os: ubuntu-latest
            lockfile: ""
    steps:
      # Pinned actions.
      - uses: {CHECKOUT}
        with:
          persist-credentials: false

      - name: Set up Python
        uses: {PYTHON}

      - name: Install
        if: matrix.lockfile != ''
        run: |
          python -m pip install "pip==26.2.1"

          python -m compileall -q core
"""
BUILD = """[build-system]
requires = ["setuptools==84.1.0", "wheel==0.48.0"]
build-backend = "setuptools.build_meta"

[project]
name = "fixture"
version = "1.4.4"
"""


def swap(text: str, old: str, new: str) -> str:
    assert old in text, old
    return text.replace(old, new, 1)


def with_pin(old: str = CHECKOUT, new: str = NEW_CHECKOUT) -> str:
    return swap(WORKFLOW, old, new)


# --- Workflow step pins ----------------------------------------------------


@pytest.mark.parametrize(
    "old, new",
    [(CHECKOUT, NEW_CHECKOUT), (PYTHON, f"actions/setup-python@{SHA_B} # v7.1.1")],
    ids=["dash-uses", "named-step"],
)
def test_step_pin_update_is_accepted(old, new):
    assert guard.is_workflow_pin_update(WORKFLOW, swap(WORKFLOW, old, new)) is True


INELIGIBLE_PINS = {
    "major": MAJOR_CHECKOUT,
    "rollback": f"actions/checkout@{SHA_B} # v7.0.0",
    "same-version": f"actions/checkout@{SHA_B} # v7.0.1",
    "same-sha": f"actions/checkout@{SHA_A} # v7.1.0",
    "precision": f"actions/checkout@{SHA_B} # v7.1",
    "short-sha": "actions/checkout@bbbbbbb # v7.1.0",
    "upper-sha": f"actions/checkout@{'B' * 40} # v7.1.0",
    "tag-ref": "actions/checkout@v7 # v7.1.0",
    "other-action": f"evil/checkout@{SHA_B} # v7.1.0",
    "sub-path": f"actions/checkout/sub@{SHA_B} # v7.1.0",
    "no-comment": f"actions/checkout@{SHA_B}",
    "extra-comment": f"actions/checkout@{SHA_B} # v7.1.0 patched",
    "comment-spacing": f"actions/checkout@{SHA_B}  # v7.1.0",
    "trailing-space": f"actions/checkout@{SHA_B} # v7.1.0 ",
    "quoted": f'"actions/checkout@{SHA_B}" # v7.1.0',
}


@pytest.mark.parametrize("new", INELIGIBLE_PINS.values(), ids=INELIGIBLE_PINS.keys())
def test_ineligible_pin_text_is_rejected(new):
    assert guard.is_workflow_pin_update(WORKFLOW, with_pin(new=new)) is False


MIXED = {
    "permission": lambda: swap(with_pin(), "contents: read", "contents: write"),
    "added-line": lambda: swap(with_pin(), "  pull_request:\n", "  pull_request:\n  schedule:\n"),
    "deleted-line": lambda: swap(with_pin(), "  pull_request:\n", ""),
    "comment-line": lambda: swap(with_pin(), "# Pinned actions.", "# Pinned actions!"),
    "comment-only": lambda: swap(WORKFLOW, "# Pinned actions.", "# Pinned actions!"),
    "command": lambda: swap(with_pin(), "compileall -q core", "compileall core"),
    "indentation": lambda: swap(
        WORKFLOW, f"        uses: {PYTHON}", f"         uses: {PYTHON}"
    ),
    "final-newline": lambda: with_pin().rstrip("\n"),
}


@pytest.mark.parametrize("build", MIXED.values(), ids=MIXED.keys())
def test_mixed_workflow_change_is_rejected(build):
    assert guard.is_workflow_pin_update(WORKFLOW, build()) is False


# Each template holds one line that looks like a step pin but is not one.
LOOKALIKES = {
    "run-block": "jobs:\n  a:\n    steps:\n      - run: |\n          uses: {pin}\n",
    "folded-block": "jobs:\n  a:\n    steps:\n      - run: >-\n\n          - uses: {pin}\n",
    "quoted-multiline": 'jobs:\n  a:\n    steps:\n      - run: "echo\n        uses: {pin}\n        "\n',
    "single-quoted-multiline": "jobs:\n  a:\n    steps:\n      - run: 'echo\n        uses: {pin}\n        '\n",
    "quote-on-next-line": 'jobs:\n  a:\n    steps:\n      - run:\n          "echo\n          uses: {pin}\n          "\n',
    "under-with": "jobs:\n  a:\n    steps:\n      - name: x\n        with:\n          uses: {pin}\n",
    "under-env": "jobs:\n  a:\n    steps:\n      - name: x\n        env:\n          uses: {pin}\n",
    "nested-list": "jobs:\n  a:\n    steps:\n      - with:\n          - uses: {pin}\n",
    "reusable-job": "jobs:\n  a:\n    uses: {pin}\n",
    "outside-jobs": "runs:\n  using: composite\n  steps:\n    - uses: {pin}\n",
    "nested-jobs-key": "x:\n  jobs:\n    a:\n      steps:\n        - uses: {pin}\n",
    "commented": "jobs:\n  a:\n    steps:\n      # - uses: {pin}\n      - run: echo\n",
    "under-scalar": "jobs:\n  a:\n    steps:\n      - run: echo\n          uses: {pin}\n",
    "anchor": "jobs:\n  a: &job\n    steps:\n      - uses: {pin}\n",
    "flow-mapping": "env: {{ A: 1 }}\njobs:\n  a:\n    steps:\n      - uses: {pin}\n",
    "open-flow": "on: [push,\n  pull_request]\njobs:\n  a:\n    steps:\n      - uses: {pin}\n",
    "second-document": "---\njobs:\n  a:\n    steps:\n      - uses: {pin}\n",
}


@pytest.mark.parametrize("template", LOOKALIKES.values(), ids=LOOKALIKES.keys())
def test_lookalike_or_ambiguous_workflow_text_is_rejected(template):
    before, after = template.format(pin=CHECKOUT), template.format(pin=NEW_CHECKOUT)
    assert before != after
    assert guard.is_workflow_pin_update(before, after) is False


def test_the_plain_form_of_the_lookalike_templates_is_accepted():
    """Control: the rejections above are not caused by the minimal document shape."""
    template = "jobs:\n  a:\n    steps:\n      - uses: {pin}\n"
    before, after = template.format(pin=CHECKOUT), template.format(pin=NEW_CHECKOUT)
    assert guard.is_workflow_pin_update(before, after) is True


# Shapes outside jobs.<id>.steps[].uses, or laid out so the reader cannot be sure of them.
NOT_A_STEP_POSITION = {
    "other-root-key": "x:\n  a:\n    steps:\n      - uses: {pin}\n",
    "job-as-list-item": "jobs:\n  - steps:\n      - uses: {pin}\n",
    "indented-root": "  jobs:\n    a:\n      steps:\n        - uses: {pin}\n",
    "misaligned-key": "jobs:\n  a:\n    steps:\n      - name: x\n       uses: {pin}\n",
    "list-under-scalar": "jobs:\n  a:\n    steps: none\n      - uses: {pin}\n",
    "tab-indented-line": "jobs:\n  a:\n    steps:\n\tx: 1\n      - uses: {pin}\n",
}


@pytest.mark.parametrize("template", NOT_A_STEP_POSITION.values(), ids=NOT_A_STEP_POSITION.keys())
def test_pin_outside_a_plain_step_position_is_rejected(template):
    before, after = template.format(pin=CHECKOUT), template.format(pin=NEW_CHECKOUT)
    assert before != after
    assert guard.is_workflow_pin_update(before, after) is False


def test_unchanged_workflow_is_not_a_pin_update():
    assert guard.is_workflow_pin_update(WORKFLOW, WORKFLOW) is False


# --- pyproject build pins --------------------------------------------------


@pytest.mark.parametrize(
    "old, new",
    [
        ("setuptools==84.1.0", "setuptools==84.2.1"),
        ("setuptools==84.1.0", "setuptools==84.2"),
        ('"setuptools==84.1.0", "wheel==0.48.0"', '"setuptools==84.1.1", "wheel==0.49.0"'),
    ],
    ids=["setuptools", "shorter-pin", "two-pins"],
)
def test_build_pin_update_is_accepted(old, new):
    assert guard.is_build_pin_update(BUILD, swap(BUILD, old, new)) is True


BAD_BUILD = {
    "major": ("setuptools==84.1.0", "setuptools==85.0.0"),
    "rollback": ("setuptools==84.1.0", "setuptools==84.0.0"),
    "same-number": ("setuptools==84.1.0", "setuptools==84.1"),
    "one-up-one-down": (
        '"setuptools==84.1.0", "wheel==0.48.0"',
        '"setuptools==84.2.0", "wheel==0.47.0"',
    ),
    "name": ("setuptools==84.1.0", "setuptoolz==84.2.0"),
    "operator": ("setuptools==84.1.0", "setuptools>=84.2.0"),
    "pre-release": ("setuptools==84.1.0", "setuptools==84.2.0rc1"),
    "marker": ('"wheel==0.48.0"', "\"wheel==0.48.0; os_name == 'nt'\""),
    "added": ('"wheel==0.48.0"', '"wheel==0.48.0", "extra==1.0"'),
    "removed": (', "wheel==0.48.0"', ""),
    "reordered": (
        '"setuptools==84.1.0", "wheel==0.48.0"',
        '"wheel==0.48.0", "setuptools==84.2.0"',
    ),
    "spacing": ('"setuptools==84.1.0", ', '"setuptools==84.2.0",'),
    "line-comment": ('"wheel==0.48.0"]', '"wheel==0.49.0"]  # "x==1"'),
    "other-field": ('name = "fixture"', 'name = "other"'),
    "project-version": ('version = "1.4.4"', 'version = "1.4.5"'),
    "backend": ("setuptools.build_meta", "setuptools.build_meta:__legacy__"),
    "malformed": ('"wheel==0.48.0"]', '"wheel==0.49.0"'),
    "duplicate-table": ("[project]", "[build-system]\n[project]"),
}


@pytest.mark.parametrize("old, new", BAD_BUILD.values(), ids=BAD_BUILD.keys())
def test_ineligible_pyproject_change_is_rejected(old, new):
    assert guard.is_build_pin_update(BUILD, swap(BUILD, old, new)) is False


@pytest.mark.parametrize(
    "baseline",
    [
        '[tool.other]\nrequires = ["setuptools==84.1.0"]\n',
        '[tool.other]\ntext = """\n[build-system]\nrequires = ["setuptools==84.1.0"]\n"""\n',
        '[build-system]\nrequires = [\n  "setuptools==84.1.0",\n]\n',
        '[tool.other]\nrequires = ["setuptools==84.1.0"]\n'
        '[build-system]\nrequires = [\n  "setuptools==84.1.0",\n]\n',
    ],
    ids=["other-table", "inside-string", "multi-line-array", "beside-build-system"],
)
def test_unrecognised_requires_layout_is_rejected(baseline):
    after = swap(baseline, "setuptools==84.1.0", "setuptools==84.2.0")
    assert guard.is_build_pin_update(baseline, after) is False


def bumped(text: str) -> str:
    return swap(text, "setuptools==84.1.0", "setuptools==84.2.0")


COMMENTED_BUILD = BUILD + "# note\n"
RANGE_BUILD = swap(BUILD, "wheel==0.48.0", "wheel>=0.48")


@pytest.mark.parametrize(
    "before, after",
    [
        (BUILD, bumped(BUILD) + "\n"),
        (COMMENTED_BUILD, swap(bumped(COMMENTED_BUILD), "# note", "# other")),
        (RANGE_BUILD, bumped(RANGE_BUILD)),
    ],
    ids=["extra-final-line", "second-changed-line", "beside-a-range"],
)
def test_pin_update_with_anything_more_is_rejected(before, after):
    assert guard.is_build_pin_update(before, after) is False
