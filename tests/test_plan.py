from app.planning.energy import compute
from app.planning.meal_plan import MEAT_DISHES, PlanOptions, build


def targets():
    return compute(weight_kg=82, height_cm=178, age_years=22, sex="male", goal="lose")


def test_targets_have_a_floor_and_macros():
    result = compute(weight_kg=45, height_cm=160, age_years=30, sex="female", goal="lose")
    assert result.target_kcal >= 1200
    assert result.protein_g > 0 and result.fat_g > 0 and result.carbs_g > 0


def test_week_is_built_and_close_to_target():
    plan = build(targets(), PlanOptions(days=7))
    assert len(plan["days"]) == 7
    assert all(day["meals"] and day["totals"]["kcal"] > 0 for day in plan["days"])
    assert plan["summary"]["days_within_5pct_kcal"] >= 4
    assert plan["grocery_list"]


def test_vegetarian_excludes_meat():
    plan = build(targets(), PlanOptions(days=3, vegetarian=True))
    ids = {item["dish_id"] for day in plan["days"] for meal in day["meals"] for item in meal["items"]}
    assert not (ids & MEAT_DISHES)


def test_ramadan_pattern_has_suhoor_and_iftar():
    plan = build(targets(), PlanOptions(days=2, pattern="ramadan"))
    slots = {meal["slot"] for day in plan["days"] for meal in day["meals"]}
    assert {"suhoor", "iftar"} <= slots


def test_deterministic_for_same_seed():
    a = build(targets(), PlanOptions(days=2, seed=3))
    b = build(targets(), PlanOptions(days=2, seed=3))
    assert [i["dish_id"] for i in a["days"][0]["meals"][0]["items"]] == [i["dish_id"] for i in b["days"][0]["meals"][0]["items"]]
