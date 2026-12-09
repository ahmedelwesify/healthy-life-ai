"""The daily plan: targets minus what is logged, plus one fitting dish."""

from __future__ import annotations

PROFILE = {
    "weight_kg": 82,
    "height_cm": 178,
    "age_years": 22,
    "sex": "male",
    "activity_level": "moderate",
    "goal": "lose",
    "water_target_ml": 3000,
}


def test_daily_plan_says_the_log_is_empty(client):
    # A day nothing was ever logged on: the shared test store keeps today's entries.
    plan = client.post("/v1/daily-plan", json={**PROFILE, "day": "2020-01-01"}).json()

    assert plan["has_log"] is False
    assert plan["remaining"] is None
    assert plan["suggestion"] is None
    assert "مسجلتش" in plan["message_ar"]
    assert plan["targets"]["target_kcal"] > 0


def test_daily_plan_counts_what_is_logged_and_suggests_a_dish(client):
    from app.data.catalog import get_dish

    dish = get_dish("koshari")
    client.app.state.store.add_meal(
        dish_id=dish.id,
        name_en=dish.name_en,
        grams=250,
        nutrition=dish.nutrition(250),
    )
    client.app.state.store.add_water(500)

    plan = client.post("/v1/daily-plan", json=PROFILE).json()

    assert plan["has_log"] is True
    assert plan["remaining"] is not None
    assert plan["remaining"]["kcal"] < plan["targets"]["target_kcal"]
    assert plan["message_ar"]
    if plan["suggestion"]:
        suggestion = plan["suggestion"]
        assert suggestion["dish_id"]
        assert suggestion["nutrition"]["kcal"] <= max(plan["remaining"]["kcal"], 0) + 60
        assert suggestion["grams"] >= 30


def test_daily_plan_rejects_a_profile_it_cannot_use(client):
    assert client.post("/v1/daily-plan", json={**PROFILE, "weight_kg": 0}).status_code == 422


def test_daily_plan_uses_the_totals_the_app_sends(client):
    plan = client.post(
        "/v1/daily-plan",
        json={**PROFILE, "logged": {"kcal": 900, "protein_g": 40, "carbs_g": 90, "fat_g": 30, "water_ml": 500, "meals": 2}},
    ).json()

    assert plan["has_log"] is True
    assert plan["logged"]["kcal"] == 900
    assert plan["remaining"]["kcal"] == round(plan["targets"]["target_kcal"] - 900, 1)
    assert plan["remaining"]["water_ml"] == 2500
