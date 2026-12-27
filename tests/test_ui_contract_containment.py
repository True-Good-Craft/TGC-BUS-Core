# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Regression tests for the UI audit's static endpoint containment section."""

import pytest

from scripts.ui_contract_audit import containment_section

pytestmark = pytest.mark.unit

CLIENT = "core/ui/js/auth.js"
ENDPOINTS = ("/auth/state", "/auth/setup-owner", "/auth/login", "/auth/logout", "/auth/me")


def client_text(exclude=None):
    return "\n".join(f"call('{key}');" for key in ENDPOINTS if key != exclude)


def test_valid_mixed_quotes_count_each_line_once():
    text = client_text().replace("'/auth/me'", '"/auth/me"') + ' + "/auth/me"'
    section, count = containment_section({r".\core\ui\js\auth.js": text})
    assert count == 0
    assert [s for s in section if s.startswith("### ")] == [
        f"### {key} (1 matches)" for key in ENDPOINTS
    ]


@pytest.mark.parametrize("endpoint", ENDPOINTS)
def test_missing_exact_literal_fails(endpoint):
    text = client_text(endpoint) + f"\n'{endpoint}/extra' + '{endpoint}?x' + `{endpoint}`"
    section, count = containment_section({CLIENT: text})
    assert count == 1
    assert f"### {endpoint} (0 matches)" in section


@pytest.mark.parametrize("endpoint", ENDPOINTS)
def test_extra_occurrences_fail_once_per_endpoint(endpoint):
    line = rf'call("{endpoint}"); // a\b'
    sources = {CLIENT: client_text(), "core/ui/js/z.js": line, "core/ui/js/auth.js.bak": "\n" + line}
    section, count = containment_section(sources)
    assert count == 1
    assert f"### {endpoint} (3 matches)" in section
    assert section.index(f"core/ui/js/auth.js.bak:2:{line}") < section.index(f"core/ui/js/z.js:1:{line}")
    assert not any(s.startswith(CLIENT + ":") and endpoint in s for s in section)


def test_outside_only_and_missing_endpoints_are_counted():
    section, count = containment_section({"core/ui/js/cards/auth.js": "'/auth/state' + '/auth/me'"})
    assert count == 5
    assert section.count("**FAIL** - no exact auth endpoint string found.") == 3
    assert sum("found outside" in line for line in section) == 2
