# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
import pytest

from _httpx_stub import Client

pytestmark = pytest.mark.unit


def test_json_request_preserves_caller_content_type_header():
    client = Client(base_url="http://example.test")

    req = client.build_request(
        "POST",
        "/demo",
        json={"ok": True},
        headers={"Content-Type": "application/merge-patch+json"},
    )

    assert req.headers.get("content-type") == "application/merge-patch+json"
