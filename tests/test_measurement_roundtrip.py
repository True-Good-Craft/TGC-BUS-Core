# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Stored base integers must survive conversion to a human quantity and back (SOT section 4)."""

from decimal import Decimal

import pytest

from core.metrics.metric import UNIT_MULTIPLIER, from_base_qty, normalize_quantity_to_base_int

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("base", "dimension", "unit", "shown"),
    [
        # Finer than two decimals, both signs.
        (125_000, "weight", "kg", "0.125"),
        (-125_000, "weight", "kg", "-0.125"),
        # One base unit, plain notation.
        (1, "weight", "kg", "0.000001"),
        (1, "volume", "m3", "0.000000001"),
        # Above 2**53, where binary floating point cannot hold the integer.
        (9_007_199_254_740_993, "weight", "kg", "9007199254.740993"),
        (9_007_199_254_740_993, "weight", "mg", "9007199254740993.00"),
        # Values that are exact at two decimals keep their padded form.
        (10_000_000, "weight", "kg", "10.00"),
        (250_000, "weight", "kg", "0.25"),
        (1_500_000, "weight", "kg", "1.50"),
        (0, "weight", "kg", "0.00"),
    ],
)
def test_from_base_qty_is_exact_and_keeps_two_decimal_padding(base, dimension, unit, shown):
    value = from_base_qty(base, dimension=dimension, unit=unit)

    assert isinstance(value, Decimal)
    assert format(value, "f") == shown


def test_every_unit_round_trips_base_integers():
    for dimension, units in UNIT_MULTIPLIER.items():
        for unit in units:
            for base in (1, -1, 4_000, 1_234_567, -999_999_999_999_999_999):
                shown = format(from_base_qty(base, dimension=dimension, unit=unit), "f")
                stored = normalize_quantity_to_base_int(shown, unit, dimension)
                assert stored == base, f"{base} shown as {shown} {unit} stores {stored}"


def test_writes_still_round_half_up_to_one_base_unit():
    assert normalize_quantity_to_base_int("0.0000025", "kg", "weight") == 3
    assert normalize_quantity_to_base_int("-0.0000025", "kg", "weight") == -3
    assert normalize_quantity_to_base_int("0.0004", "ea", "count") == 0
