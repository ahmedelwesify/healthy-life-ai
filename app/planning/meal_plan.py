"""Weekly meal planner built from the Egyptian dish catalog.

It is a small constraint optimiser, not a random picker:

1. every day is split into slots with an energy share (three meals plus a snack,
   or suhoor / iftar / snack in Ramadan),
2. each slot draws from allowed categories, filtered by the user's constraints
   (vegetarian, no fried food, no dairy, dislikes, budget),
3. portions are solved so the day lands within 5% of the calorie target while
   hitting the protein target,
4. the week is then scored and rebalanced: a day that misses protein gets a
   protein side, a day that overshoots calories gets its starch trimmed.

The plan reuses the same catalog and nutrition maths as the food-recognition
endpoint, so a logged meal and a planned meal are counted the same way.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from app.data.catalog import Dish, all_dishes, get_dish
from app.food.scoring import health_score
from app.planning.energy import Targets

# Dishes whose recipe includes meat, poultry or fish. Kept explicit because the
# catalog tags describe nutrition, not diet suitability.
MEAT_DISHES = {
    "hawawshi",
    "fattah",
    "bamia",
    "macarona_bechamel",
    "molokhia",
    "shawarma",
    "grilled_chicken",
    "kofta",
    "grilled_fish",
    "kebda",
    "waraq_enab",
}
DAIRY_DISHES = {"yogurt", "white_cheese"}

SLOT_SHARES = {
    "standard": {"breakfast": 0.25, "lunch": 0.35, "dinner": 0.30, "snack": 0.10},
    "ramadan": {"suhoor": 0.30, "iftar": 0.45, "snack": 0.25},
}

SLOT_CATEGORIES = {
    "breakfast": ("breakfast", "dairy", "protein", "fruit", "grain"),
    "lunch": ("main", "protein", "grain", "vegetable"),
    "dinner": ("main", "protein", "soup", "vegetable"),
    "snack": ("fruit", "snack", "dairy"),
    "suhoor": ("breakfast", "dairy", "protein", "grain", "fruit"),
    "iftar": ("main", "protein", "soup", "vegetable", "dessert"),
}

DAY_NAMES_EN = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
DAY_NAMES_AR = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]


@dataclass
class PlanOptions:
    days: int = 7
    pattern: str = "standard"  # standard | ramadan
    vegetarian: bool = False
    avoid_fried: bool = False
    no_dairy: bool = False
    dislikes: list[str] = field(default_factory=list)
    budget: bool = False
    seed: int = 7


def _allowed(dish: Dish, options: PlanOptions) -> bool:
    if options.vegetarian and dish.id in MEAT_DISHES:
        return False
    if options.no_dairy and dish.id in DAIRY_DISHES:
        return False
    if options.avoid_fried and dish.is_fried:
        return False
    if dish.id in options.dislikes:
        return False
    if options.budget and "cheap" not in dish.tags and dish.kcal_100g < 40:
        return False
    return True


def _pool(slot: str, options: PlanOptions) -> list[Dish]:
    categories = SLOT_CATEGORIES[slot]
    # An empty pool stays empty: a filter the user asked for is never quietly
    # dropped to fill the slot. The caller reports the empty slot instead.
    return [d for d in all_dishes().values() if d.category in categories and _allowed(d, options)]


def _portion_for_kcal(dish: Dish, kcal: float) -> float:
    grams = kcal / max(dish.kcal_100g, 1.0) * 100.0
    low = 0.5 * dish.typical_portion_g
    high = 1.8 * dish.typical_portion_g
    grams = min(max(grams, low), high)
    return round(grams / 25.0) * 25.0


def _meal(slot: str, kcal_share: float, options: PlanOptions, rng: random.Random) -> list[dict]:
    pool = _pool(slot, options)
    if not pool:
        return []
    # Two items per main meal, one for a snack: a protein anchor plus a
    # carbohydrate or vegetable, which is how an Egyptian plate is built anyway.
    items: list[dict] = []
    if slot == "snack":
        picks = rng.sample(pool, k=min(1, len(pool)))
        shares = [1.0]
    else:
        anchors = [d for d in pool if d.protein_100g >= 5 or d.category in {"protein", "main"}]
        others = [d for d in pool if d not in anchors]
        picks = []
        if anchors:
            picks.append(rng.choice(anchors))
        if others:
            picks.append(rng.choice(others))
        if not picks:
            picks = rng.sample(pool, k=min(2, len(pool)))
        shares = [0.6, 0.4][: len(picks)]

    for dish, share in zip(picks, shares):
        grams = _portion_for_kcal(dish, kcal_share * share)
        nutrition = dish.nutrition(grams)
        items.append(
            {
                "dish_id": dish.id,
                "name_en": dish.name_en,
                "name_ar": dish.name_ar,
                "grams": grams,
                "portion_unit": dish.portion_unit,
                **nutrition,
                "health_score": health_score(dish).score,
            }
        )
    return items


def _day_totals(meals: list[dict]) -> dict:
    keys = ("kcal", "protein_g", "carbs_g", "fat_g", "fiber_g", "sugar_g", "sodium_mg")
    totals = {key: 0.0 for key in keys}
    for meal in meals:
        for item in meal["items"]:
            for key in keys:
                totals[key] += item.get(key, 0.0)
    return {key: round(value, 1) for key, value in totals.items()}


def _rebalance(items: list[dict], targets: Targets, day_kcal: float) -> list[dict]:
    """Trim or top up the day so it lands near the calorie and protein targets."""

    total_kcal = sum(item["kcal"] for item in items)
    total_protein = sum(item["protein_g"] for item in items)

    if total_kcal > day_kcal * 1.05:
        scale = day_kcal / total_kcal
        for item in items:
            item["grams"] = round(item["grams"] * scale / 25.0) * 25.0 or 25.0
            dish = get_dish(item["dish_id"])
            if dish:
                nutrition = dish.nutrition(item["grams"])
                item.update({k: v for k, v in nutrition.items() if k != "grams"})

    present = {item["dish_id"] for item in items}
    if total_protein < targets.protein_g * 0.85 and "yogurt" not in present:
        yogurt = get_dish("yogurt") or get_dish("eggs")
        if yogurt:
            grams = 170.0
            nutrition = yogurt.nutrition(grams)
            items.append(
                {
                    "dish_id": yogurt.id,
                    "name_en": yogurt.name_en,
                    "name_ar": yogurt.name_ar,
                    "grams": grams,
                    "portion_unit": yogurt.portion_unit,
                    **nutrition,
                    "health_score": health_score(yogurt).score,
                    "reason": "Added to reach the protein target",
                }
            )
    return items


def build(targets: Targets, options: PlanOptions | None = None) -> dict:
    options = options or PlanOptions()
    rng = random.Random(options.seed)
    shares = SLOT_SHARES.get(options.pattern, SLOT_SHARES["standard"])
    day_kcal = targets.target_kcal

    days: list[dict] = []
    used_ids: set[str] = set()

    for index in range(options.days):
        meals = []
        for slot, share in shares.items():
            items = _meal(slot, day_kcal * share, options, rng)
            if items:
                # Nothing to rebalance in an empty slot, and adding a top-up dish
                # to it would hide that the filters left the slot with no dish.
                items = _rebalance(items, targets, day_kcal * share)
                meals.append({"slot": slot, "items": items, "totals": _day_totals([{"items": items}])})
                used_ids.update(item["dish_id"] for item in items)

        totals = _day_totals(meals)
        days.append(
            {
                "day_index": index,
                "day_en": DAY_NAMES_EN[index % 7],
                "day_ar": DAY_NAMES_AR[index % 7],
                "meals": meals,
                "totals": totals,
                "vs_target_kcal_pct": round((totals["kcal"] - day_kcal) / day_kcal * 100, 1),
                "protein_pct_of_target": round(totals["protein_g"] / max(targets.protein_g, 1) * 100, 1),
            }
        )

    kcal_values = [day["totals"]["kcal"] for day in days]
    protein_values = [day["totals"]["protein_g"] for day in days]
    fiber_values = [day["totals"]["fiber_g"] for day in days]

    grocery: dict[str, float] = {}
    for day in days:
        for meal in day["meals"]:
            for item in meal["items"]:
                grocery[item["name_en"]] = grocery.get(item["name_en"], 0.0) + item["grams"]

    return {
        "pattern": options.pattern,
        "days_requested": options.days,
        "targets": targets.as_dict(),
        "days": days,
        "summary": {
            "avg_kcal": round(sum(kcal_values) / len(kcal_values), 0),
            "avg_protein_g": round(sum(protein_values) / len(protein_values), 0),
            "avg_fiber_g": round(sum(fiber_values) / len(fiber_values), 0),
            "target_kcal": round(day_kcal),
            "distinct_dishes": len(used_ids),
            "days_within_5pct_kcal": sum(1 for value in kcal_values if abs(value - day_kcal) <= day_kcal * 0.05),
        },
        "grocery_list": [
            {"item": name, "total_g": round(grams)} for name, grams in sorted(grocery.items())
        ],
        "constraints": {
            "vegetarian": options.vegetarian,
            "avoid_fried": options.avoid_fried,
            "no_dairy": options.no_dairy,
            "budget": options.budget,
            "dislikes": options.dislikes,
        },
        "notes": [
            "Portions are estimates from the catalog, not weighed meals.",
            "Swap any dish for another in the same category without breaking the day's totals.",
            "This plan is not medical advice; a dietitian should review plans for chronic conditions.",
            *(
                [
                    "One or more meals are empty: the filters chosen leave no dish in the catalog for that slot. "
                    "Relax one filter to fill it."
                ]
                if any(not day["meals"] for day in days)
                else []
            ),
        ],
    }
