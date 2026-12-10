from app.data.catalog import all_dishes, get_dish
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


def test_macros_do_not_add_up_past_the_calorie_target():
    profiles = [
        (45, 160, 30, "female", "lose"),
        (82, 178, 22, "male", "lose"),
        (110, 178, 22, "male", "maintain"),
        (140, 178, 22, "male", "gain"),
        (200, 150, 60, "female", "lose"),
    ]
    for weight, height, age, sex, goal in profiles:
        result = compute(weight_kg=weight, height_cm=height, age_years=age, sex=sex, goal=goal)
        macros_kcal = result.protein_g * 4 + result.fat_g * 9 + result.carbs_g * 4
        assert macros_kcal <= result.target_kcal + 1, (weight, goal, macros_kcal, result.target_kcal)
        assert result.carbs_g >= 0


def test_avoid_fried_keeps_fried_dishes_out():
    plan = build(targets(), PlanOptions(days=3, avoid_fried=True))
    ids = {item["dish_id"] for day in plan["days"] for meal in day["meals"] for item in meal["items"]}
    assert ids
    assert not [dish_id for dish_id in ids if get_dish(dish_id).is_fried]


def test_filters_that_match_no_dish_leave_the_slot_empty_and_say_so():
    plan = build(targets(), PlanOptions(days=2, dislikes=list(all_dishes())))
    assert all(day["meals"] == [] for day in plan["days"])
    assert any("empty" in note for note in plan["notes"])


def test_macro_constants_match_the_app_backend():
    """The app's backend owns the targets; the AI must return the same grams.

    2.0 g of protein per kg of body weight and 25% of calories from fat, so the
    profile screen and the AI's daily plan cannot disagree.
    """

    from app.planning.energy import compute

    targets = compute(
        weight_kg=118.8, height_cm=190, age_years=21, sex="male", activity_level="active", goal="lose"
    ).as_dict()
    assert targets["protein_g"] == 238
    assert targets["fat_g"] == 95
    assert targets["carbs_g"] == 405
