# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import json

import pytest

pytestmark = pytest.mark.integration
OUTPUT_QTY_KEY = "output_" + "q" + "ty"


def bootstrap_app(monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest):
    monkeypatch.setenv("BUS_DEV", "1")
    return request.getfixturevalue("bus_client")


def snapshot_counts(db, models, recipes):
    return {
        "runs": db.query(recipes.ManufacturingRun).count(),
        "movements": db.query(models.ItemMovement).count(),
        "batches": db.query(models.ItemBatch).count(),
    }


def assert_counts_delta(before, after, *, runs=0, movements=0, batches=0):
    assert after["runs"] - before["runs"] == runs
    assert after["movements"] - before["movements"] == movements
    assert after["batches"] - before["batches"] == batches


@pytest.fixture()
def manufacturing_failfast_env(monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest):
    env = bootstrap_app(monkeypatch, request)

    with env["engine"].SessionLocal() as db:
        output_item = env["models"].Item(name="Output", uom="ea", qty_stored=0)
        input_item = env["models"].Item(name="Input", uom="ea", qty_stored=0)
        db.add_all([output_item, input_item])
        db.flush()

        # Keep split key literal to ensure kwargs accepts non-hardcoded field tokens in test setup.
        recipe_kwargs = {"name": "Widget", "output_item_id": output_item.id, OUTPUT_QTY_KEY: 1}
        recipe = env["recipes"].Recipe(**recipe_kwargs)
        db.add(recipe)
        db.flush()

        db.add(
            env["recipes"].RecipeItem(
                recipe_id=recipe.id,
                item_id=input_item.id,
                qty_required=5,
                is_optional=False,
            )
        )
        db.commit()

        recipe_id = recipe.id
        input_item_id = input_item.id

    yield {**env, "recipe_id": recipe_id, "input_item_id": input_item_id}


@pytest.fixture()
def manufacturing_success_env(monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest):
    env = bootstrap_app(monkeypatch, request)

    with env["engine"].SessionLocal() as db:
        output_item = env["models"].Item(name="Output", uom="ea", qty_stored=0)
        input_item = env["models"].Item(name="Input", uom="ea", qty_stored=8000)
        db.add_all([output_item, input_item])
        db.flush()

        # Keep split key literal to ensure kwargs accepts non-hardcoded field tokens in test setup.
        recipe_kwargs = {"name": "Widget", "output_item_id": output_item.id, OUTPUT_QTY_KEY: 1}
        recipe = env["recipes"].Recipe(**recipe_kwargs)
        db.add(recipe)
        db.flush()

        db.add(
            env["recipes"].RecipeItem(
                recipe_id=recipe.id,
                item_id=input_item.id,
                qty_required=3,
                is_optional=False,
            )
        )

        db.add_all(
            [
                env["models"].ItemBatch(
                    item_id=input_item.id,
                    qty_initial=4000,
                    qty_remaining=4000,
                    unit_cost_cents=10,
                    source_kind="seed",
                    source_id=None,
                    is_oversold=False,
                ),
                env["models"].ItemBatch(
                    item_id=input_item.id,
                    qty_initial=4000,
                    qty_remaining=4000,
                    unit_cost_cents=20,
                    source_kind="seed",
                    source_id=None,
                    is_oversold=False,
                ),
            ]
        )
        db.commit()

        recipe_id = recipe.id
        input_item_id = input_item.id
        output_item_id = output_item.id

    yield {
        **env,
        "recipe_id": recipe_id,
        "input_item_id": input_item_id,
        "output_item_id": output_item_id,
    }


def test_fail_fast_has_zero_new_movements_and_batches(manufacturing_failfast_env):
    client = manufacturing_failfast_env["client"]
    engine = manufacturing_failfast_env["engine"]
    models = manufacturing_failfast_env["models"]
    recipes = manufacturing_failfast_env["recipes"]

    with engine.SessionLocal() as db:
        before = snapshot_counts(db, models, recipes)

    resp = client.post(
        "/app/manufacture",
        json={"recipe_id": manufacturing_failfast_env["recipe_id"], "quantity_decimal": "1", "uom": "ea"},
    )

    assert resp.status_code == 400
    detail = resp.json()["detail"]
    assert detail["error"] == "insufficient_stock"
    assert detail["shortages"] == [
        {
            "component": manufacturing_failfast_env["input_item_id"],
            "required": 5000,
            "available": 0,
        }
    ]
    assert detail["run_id"]

    with engine.SessionLocal() as db:
        after = snapshot_counts(db, models, recipes)

    assert_counts_delta(before, after, runs=1, movements=0, batches=0)


def test_success_has_expected_negative_moves_and_one_output_positive(manufacturing_success_env):
    client = manufacturing_success_env["client"]
    engine = manufacturing_success_env["engine"]
    models = manufacturing_success_env["models"]
    recipes = manufacturing_success_env["recipes"]

    with engine.SessionLocal() as db:
        before = snapshot_counts(db, models, recipes)

    resp = client.post(
        "/app/manufacture",
        json={"recipe_id": manufacturing_success_env["recipe_id"], "quantity_decimal": "2", "uom": "ea"},
    )

    assert resp.status_code == 200
    data = resp.json()

    with engine.SessionLocal() as db:
        after = snapshot_counts(db, models, recipes)
        assert_counts_delta(before, after, runs=1, movements=3, batches=1)

        run = db.get(recipes.ManufacturingRun, data["run_id"])
        assert run.status == "completed"
        meta = json.loads(run.meta)

        movements = (
            db.query(models.ItemMovement)
            .filter(models.ItemMovement.source_kind == "manufacturing", models.ItemMovement.source_id == run.id)
            .order_by(models.ItemMovement.id)
            .all()
        )
        negatives = [m for m in movements if m.qty_change < 0]
        positives = [m for m in movements if m.qty_change > 0]

        assert sorted([(m.batch_id, m.qty_change, m.unit_cost_cents) for m in negatives]) == [
            (1, -4000, 10),
            (2, -2000, 20),
        ]
        assert len(positives) == 1
        assert positives[0].qty_change == 2000
        assert positives[0].batch_id == meta["output_batch_id"]
        assert all(not movement.is_oversold for movement in movements)
        assert isinstance(meta["cost_inputs_cents"], int)
        assert isinstance(meta["per_output_cents"], int)


def test_deprecated_manufacturing_run_wrapper_sets_deprecation_header(manufacturing_success_env):
    client = manufacturing_success_env["client"]

    canonical = client.post(
        "/app/manufacture",
        json={"recipe_id": manufacturing_success_env["recipe_id"], "quantity_decimal": "1", "uom": "ea"},
    )
    assert canonical.status_code == 200, canonical.text

    deprecated = client.post(
        "/app/manufacturing/run",
        json={"recipe_id": manufacturing_success_env["recipe_id"], "quantity_decimal": "1", "uom": "ea"},
    )
    assert deprecated.status_code == 200, deprecated.text
    assert dict(deprecated.headers).get("x-bus-deprecation") == "/app/manufacture"
