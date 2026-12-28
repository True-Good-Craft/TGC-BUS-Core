# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Shipped UI images carry no text metadata, which design tools fill with account details."""
from __future__ import annotations

import struct
import zlib
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

REPO_ROOT = Path(__file__).resolve().parents[1]
PNGS = sorted((REPO_ROOT / "core" / "ui").rglob("*.png"))
TEXT_CHUNKS = {b"tEXt", b"zTXt", b"iTXt"}
CREDIT = "Images and icons in core/ui: created by True Good Craft with AI assistance."


def _chunk_types(data: bytes) -> list[bytes]:
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    position, kinds = 8, []
    while position < len(data):
        length, kind = struct.unpack(">I4s", data[position:position + 8])
        body_end = position + 8 + length
        assert struct.unpack(">I", data[body_end:body_end + 4])[0] == zlib.crc32(data[position + 4:body_end])
        kinds.append(kind)
        position = body_end + 4
    assert position == len(data) and kinds[0] == b"IHDR" and kinds[-1] == b"IEND"
    return kinds


def test_ui_images_are_present():
    assert len(PNGS) >= 10


@pytest.mark.parametrize("path", PNGS, ids=lambda path: path.name)
def test_ui_png_is_intact_and_has_no_text_metadata(path):
    assert not TEXT_CHUNKS & set(_chunk_types(path.read_bytes()))


def test_artwork_credit_is_in_the_packaged_notice():
    assert CREDIT in (REPO_ROOT / "license" / "MAINTAINER_NOTICE.md").read_text(encoding="utf-8")
