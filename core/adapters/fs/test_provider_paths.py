# SPDX-License-Identifier: AGPL-3.0-or-later
# TGC BUS Core (Business Utility System Core)
# Copyright (C) 2025 True Good Craft
#
# This file is part of TGC BUS Core.
#
# TGC BUS Core is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# TGC BUS Core is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with TGC BUS Core.  If not, see <https://www.gnu.org/licenses/>.

import pytest

from core.adapters.fs.provider import _is_under_root

pytestmark = pytest.mark.unit


def test_is_under_root_same_drive():
    assert _is_under_root(r"D:\\root\\child\\file.txt", r"D:\\root")


def test_is_under_root_different_drive():
    assert not _is_under_root(r"C:\\other\\file.txt", r"D:\\root")


def test_is_under_root_unc_share():
    assert _is_under_root(r"\\srv\share\root\dir", r"\\srv\share\root")


def test_is_under_root_boundary():
    assert not _is_under_root(r"D:\\root2", r"D:\\root")
