# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Drift guard: one version source, no semver in UI JS, no outdated release information."""
import re
import tomllib
from pathlib import Path

import pytest

from core.version import INTERNAL_VERSION, VERSION

pytestmark = pytest.mark.unit

REPO_ROOT = Path(__file__).parent.parent
UI_JS_DIR = REPO_ROOT / "core" / "ui" / "js"
SEMVER_RE = re.compile(r"\b\d+\.\d+\.\d+\b")
STRICT_VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")
INTERNAL_VERSION_RE = re.compile(r"^\d+\.\d+\.\d+\.\d+$")


def test_version_has_strict_semver_format():
    """Public VERSION must remain strict X.Y.Z."""
    assert STRICT_VERSION_RE.match(VERSION), (
        f"core/version.py VERSION={VERSION!r} must be strict X.Y.Z."
    )


def test_internal_version_has_expected_four_part_format():
    """Internal working version must remain X.Y.Z.R."""
    assert INTERNAL_VERSION_RE.match(INTERNAL_VERSION), (
        f"core/version.py INTERNAL_VERSION={INTERNAL_VERSION!r} must be X.Y.Z.R."
    )
    assert INTERNAL_VERSION.startswith(f"{VERSION}."), (
        f"INTERNAL_VERSION={INTERNAL_VERSION!r} must extend VERSION={VERSION!r}."
    )


def test_pyproject_version_matches_canonical():
    """pyproject.toml [project] version must equal core.version.VERSION."""
    data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    declared = data["project"]["version"]
    assert declared == VERSION, (
        f"pyproject.toml version={declared!r} does not match core/version.py VERSION={VERSION!r}. "
        "Update pyproject.toml to match core/version.py."
    )


def test_no_hardcoded_semver_in_ui_js():
    """No semver literals in runtime UI JS (changelog/docs are not here)."""
    violations: list[str] = []
    for js_file in UI_JS_DIR.rglob("*.js"):
        text = js_file.read_text(encoding="utf-8", errors="replace")
        for lineno, line in enumerate(text.splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith("//") or stripped.startswith("*"):
                continue
            for m in SEMVER_RE.finditer(line):
                violations.append(f"{js_file.relative_to(UI_JS_DIR)}:{lineno}: {m.group()!r}")
    assert not violations, (
        "Hardcoded semver literals found in core/ui/js/ — remove them:\n"
        + "\n".join(violations)
    )


def test_release_update_surfaces_use_public_version_only():
    update_route = (REPO_ROOT / "core" / "api" / "routes" / "update.py").read_text(encoding="utf-8")
    update_service = (REPO_ROOT / "core" / "services" / "update.py").read_text(encoding="utf-8")
    workflow = (REPO_ROOT / ".github" / "workflows" / "release-mirror.yml").read_text(encoding="utf-8")

    assert "INTERNAL_VERSION" not in update_route
    assert "INTERNAL_VERSION" not in update_service
    assert "INTERNAL_VERSION" not in workflow
    assert "from core.version import VERSION as CURRENT_VERSION" in update_route
    assert "from core.version import VERSION as CURRENT_VERSION" in update_service


def test_release_mirror_reads_canonical_version_and_checks_tag_match():
    workflow = (REPO_ROOT / ".github" / "workflows" / "release-mirror.yml").read_text(encoding="utf-8")

    assert "core/version.py" in workflow, (
        "release-mirror workflow must read VERSION from core/version.py."
    )
    assert "does not match core/version.py VERSION" in workflow, (
        "release-mirror workflow must hard-fail when the release tag does not match the canonical VERSION."
    )
    assert "Validate release ref target" in workflow, (
        "release-mirror workflow must validate that a release tag targets the intended default-branch commit."
    )
    assert "DEFAULT_BRANCH_SHA" in workflow and "TAG_SHA" in workflow, (
        "release-mirror workflow must compare the release tag target with the default branch before mirroring."
    )
    assert "Publish the release only after the version bump is on the default branch" in workflow, (
        "release-mirror workflow must explain how to repair a tag created from the wrong commit."
    )
    assert '--arg version "$CANONICAL_VERSION"' in workflow, (
        "release-mirror manifest latest.version must come from the canonical VERSION, not from tag parsing."
    )
    assert 'EXPECTED_ASSET_NAME=BUS-Core-${CANONICAL_VERSION}.zip' in workflow, (
        "release-mirror workflow must target the canonical public ZIP artifact name."
    )
    assert 'startswith("BUS-Core-")' in workflow and 'endswith(".zip")' in workflow, (
        "release-mirror workflow history selection must only include canonical BUS-Core ZIP assets."
    )
    assert 'EXPECTED_ASSET_NAME=BUS-Core-${CANONICAL_VERSION}.exe' not in workflow, (
        "release-mirror workflow must not expect the stale BUS-Core EXE public asset name."
    )


def test_release_check_validates_current_canonical_chain():
    script = (REPO_ROOT / "scripts" / "release-check.ps1").read_text(encoding="utf-8")

    assert "build-windows.ps1" not in script, (
        "scripts/release-check.ps1 must not reference the removed build-windows.ps1 helper."
    )
    assert "build_core.ps1" in script, (
        "scripts/release-check.ps1 must call the canonical build_core.ps1 script."
    )
    assert "smoke_isolated.ps1" in script, (
        "scripts/release-check.ps1 must run the canonical isolated smoke script."
    )
    assert "Smoke script failed:" in script, (
        "scripts/release-check.ps1 must hard-fail when smoke_isolated.ps1 exits non-zero."
    )
    assert "Build script failed:" in script, (
        "scripts/release-check.ps1 must hard-fail when build_core.ps1 exits non-zero."
    )
    assert "BUS-Core.exe" in script and "BUS-Core-{0}.exe" in script, (
        "scripts/release-check.ps1 must assert the real current build artifact names."
    )
    assert "requirements-windows.lock.txt" in script, (
        "release-check must install the governed Windows runtime/build graph."
    )
    assert "requirements-test-windows.lock.txt" in script, (
        "release-check must install the governed test graph."
    )
    assert script.count("--require-hashes") >= 2, (
        "release-check must hash-verify both governed dependency graphs."
    )
    assert "Release check requires Python 3.11.x" in script, (
        "release-check must reject a non-canonical Windows build interpreter."
    )
    assert "buscore-release-check-{0}" in script and "[guid]::NewGuid()" in script, (
        "release-check must create a unique clean environment instead of mutating the user's venv."
    )
    assert "@('-m', 'venv', $TempVenvRoot)" in script, (
        "release-check must build inside a fresh Python 3.11 virtual environment."
    )
    assert "Remove-Item -Path $TempVenvRoot -Recurse -Force" in script, (
        "release-check must remove only its exact temporary environment in finally."
    )
    assert "'-m', 'pytest', '-q'" in script, (
        "release-check must run the test suite before building."
    )
    assert "validate_version_governance.py" in script and "validate_change_trace.py" in script, (
        "release-check must run both governance validations before building."
    )
    assert "'-PythonPath', $VenvPython" in script, (
        "release-check smoke must use the same governed Python environment as the build."
    )
    assert "[switch]$Release" in script and "'-Release'" in script, (
        "release-check must expose and forward an explicit signed-release mode."
    )
    assert "BUS-Core-{0}.zip" in script and "Get-AuthenticodeSignature" in script, (
        "signed-release mode must independently assert the bundle and signer."
    )


def test_governance_wrapper_rejects_an_unusable_repo_venv_before_fallback():
    script = (REPO_ROOT / "scripts" / "governance-check.ps1").read_text(encoding="utf-8")

    assert "Test-Path $python -PathType Leaf" in script
    assert '& $python -c "import sys"' in script
    assert "catch" in script and "$venvUsable = $false" in script
    assert 'Get-Command "python" -CommandType Application -ErrorAction Stop' in script
    assert "validate_version_governance.py" in script
    assert "validate_change_trace.py" in script


# Release information. Both rules only read text. Neither says whether a version is published.
PRODUCT_CLAIM_DOCS = ("README.md", "SOT.md")
PRODUCT_VERSION_RE = re.compile(
    r"\bBUS[ -]Core(?:\*\*)?[ \t]+[vV]?(?P<version>\d+\.\d+\.\d+)(?!\.?\d)"
)
# A version counts as a current claim only in these shapes, so history can still name old releases.
CURRENT_AFTER_RE = re.compile(
    r"(?:\*\*)?(?:['\u2019]s\b|[ \t]+(?:(?:now|currently)[ \t]+)?"
    r"(?:includes|supports|makes|provides|ships|uses|offers|adds|requires|runs"
    r"|has(?![ \t]+been\b)|is(?![ \t]+(?:superseded|retired|deprecated|no[ \t]+longer)\b))\b)"
)
CURRENT_BEFORE_RE = re.compile(
    r"\b(?:current|latest)(?:[ \t]+(?:public|stable))?(?:[ \t]+(?:release|version))?"
    r"(?:[ \t]+is|:)?[ \t]+(?:\*\*)?(?:TGC[ \t]+)?$",
    re.IGNORECASE,
)
HISTORICAL_RE = re.compile(
    r"\b(?:since|as of|before|after|until|from|in|with|prior to)[ \t]+(?:\*\*)?(?:TGC[ \t]+)?$"
    r"|\b(?:historical(?:ly)?|previously|formerly)\b",
    re.IGNORECASE,
)
SENTENCE_END_RE = re.compile(r"(?<=[.!?])[ \t]+")
FENCE_RE = re.compile(r" {0,3}(`{3,}|~{3,})")
CODE_SPAN_RE = re.compile(r"(`+)(.+?)\1")
H2_RE = re.compile(r" {0,3}##(?:[ \t]|$)")
UNRELEASED_H2_RE = re.compile(r" {0,3}##[ \t]+\[?Unreleased\b", re.IGNORECASE)


def _prose_lines(text: str):
    """Yield (line number, line) for Markdown outside code blocks and code examples."""
    fence = ""
    indented_code = False
    previous_blank = True
    for number, line in enumerate(text.splitlines(), 1):
        marker = FENCE_RE.match(line)
        if fence:
            if marker and marker.group(1).startswith(fence) and not line[marker.end():].strip():
                fence = ""
            continue
        if marker:
            fence = marker.group(1)
            continue
        blank = not line.strip()
        if not blank:
            indented_code = line.startswith(("    ", "\t")) and (indented_code or previous_blank)
        previous_blank = blank
        if indented_code:
            continue
        # A code span naming the product is an example. Other spans keep their text.
        yield number, CODE_SPAN_RE.sub(lambda m: " " if "BUS" in m.group(2) else m.group(2), line)


def product_claim_errors(path: str, text: str, version: str) -> list[str]:
    errors = []
    for number, line in _prose_lines(text):
        for match in PRODUCT_VERSION_RE.finditer(line):
            found = match.group("version")
            sentence = SENTENCE_END_RE.split(line[: match.start()])[-1]
            if found == version or HISTORICAL_RE.search(sentence):
                continue
            if CURRENT_AFTER_RE.match(line, match.end()) or CURRENT_BEFORE_RE.search(sentence):
                errors.append(
                    f"{path}:{number}: product version claim: found {found}, expected {version}. "
                    "Update or remove the number."
                )
    return errors


def unreleased_heading_errors(path: str, text: str) -> list[str]:
    headings = [
        (number, bool(UNRELEASED_H2_RE.match(line)))
        for number, line in _prose_lines(text)
        if H2_RE.match(line)
    ]
    unreleased = [number for number, is_unreleased in headings if is_unreleased]
    if not unreleased:
        return [f"{path}: no Unreleased H2 heading. Add '## [Unreleased]' above the releases."]
    errors = []
    if not headings[0][1]:
        errors.append(f"{path}:{headings[0][0]}: the first H2 heading must be Unreleased.")
    errors.extend(
        f"{path}:{number}: duplicate Unreleased heading (first at line {unreleased[0]}). Retitle it."
        for number in unreleased[1:]
    )
    return errors


@pytest.mark.parametrize(
    "line",
    [
        "BUS Core v1.4.3 includes an optional client.",
        "* Telemetry: BUS Core v1.4.3's client is optional.",
        "BUS Core v1.4.3 makes optional update checks.",
        "**BUS Core** v1.4.3 supports Docker.",
        "**BUS Core v1.4.3** is the newest build.",
        "The current release is BUS-Core 1.4.3.",
        "BUS Core `v1.4.3` includes a client.",
        "Backups changed since v1.2.0. BUS Core v1.4.3 includes them.",
    ],
)
def test_outdated_current_product_claim_is_reported(line):
    assert product_claim_errors("DOC.md", f"# Title\n\n{line}\n", "9.8.7") == [
        "DOC.md:3: product version claim: found 1.4.3, expected 9.8.7. Update or remove the number."
    ]


@pytest.mark.parametrize(
    "text",
    [
        "BUS Core v9.8.7 includes a client.",
        "Since BUS Core v1.3.0, backups are encrypted.",
        "In BUS Core v1.2.0's installer the EXE was unsigned.",
        "BUS Core v1.2.0 was unsigned.",
        "BUS Core v1.2.0 is superseded by v1.2.1.",
        "Historically, BUS Core v1.2.0 uses an unsigned EXE.",
        "## BUS Core v1.3.0 release notes",
        "Release `v1.2.0` is superseded by `v1.2.1`.",
        "Lighthouse 1.27.0 is verified. Python 3.12 is used. BUS Core uses SQLite.",
        "BUS Core v1.4.3.2 includes an internal revision.",
        "Write `BUS Core v1.4.3 includes` as the example.",
        "```text\nBUS Core v1.4.3 includes a client.\n```",
        "~~~~\n~~~\nBUS Core v1.4.3 includes a client.\n~~~~",
        "Example:\n\n    BUS Core v1.4.3 includes a client.",
    ],
)
def test_history_examples_and_other_numbers_are_not_claims(text):
    assert product_claim_errors("DOC.md", text, "9.8.7") == []


@pytest.mark.parametrize(
    "text",
    [
        "## [Unreleased]\n\n## [9.8.7] - 2030-01-02\n\n## [9.8.6] - 2030-01-01\n",
        # Release headings are deliberately not compared with VERSION.
        "## [Unreleased]\n\n## [1.0.0]\n\n## [1.0.0]\n\n## Historical development notes\n",
        "## [Unreleased]\n\n### Unreleased follow-ups\n\n```md\n## [Unreleased]\n```\n",
    ],
)
def test_one_leading_unreleased_heading_is_accepted(text):
    assert unreleased_heading_errors("LOG.md", text) == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "## [Unreleased]\n## [9.8.7]\n## [Unreleased]\n",
            ["LOG.md:3: duplicate Unreleased heading (first at line 1). Retitle it."],
        ),
        ("## [9.8.7]\n## [Unreleased]\n", ["LOG.md:1: the first H2 heading must be Unreleased."]),
        (
            "# Changelog\n\n```md\n## [Unreleased]\n```\n## [9.8.7]\n",
            ["LOG.md: no Unreleased H2 heading. Add '## [Unreleased]' above the releases."],
        ),
    ],
)
def test_unreleased_heading_problems_are_reported(text, expected):
    assert unreleased_heading_errors("LOG.md", text) == expected


@pytest.mark.parametrize("path", PRODUCT_CLAIM_DOCS)
def test_repository_documents_have_no_outdated_product_claim(path):
    text = (REPO_ROOT / path).read_text(encoding="utf-8")
    assert product_claim_errors(path, text, VERSION) == []


def test_repository_changelog_has_one_leading_unreleased_heading():
    text = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert unreleased_heading_errors("CHANGELOG.md", text) == []
