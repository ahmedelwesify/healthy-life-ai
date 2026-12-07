"""Healthier swaps.

Two layers:

1. A rule table for the swaps people actually make in Egypt (fried to baked,
   white bread to baladi, soda to water). Rules fire on tags and dish ids.
2. A catalog search: for any dish, the highest-scoring dish in the same category
   whose calories per 100 g are lower, so there is always an answer even for a
   dish the rules do not know.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.data.catalog import Dish, all_dishes, get_dish
from app.food.scoring import health_score

RULE_SWAPS: list[dict] = [
    {
        "when_tag": "fried",
        "to": ["grilled_chicken", "koshari", "ful_medames"],
        "reason": "Baked or boiled instead of fried saves roughly 40% of the calories.",
    },
    {
        "when_id": "taameya",
        "to": ["ful_medames", "besara"],
        "reason": "Baked taameya or ful gives the same fava protein without the frying oil.",
    },
    {
        "when_id": "baladi_bread",
        "to": ["baladi_bread"],
        "reason": "Keep the baladi but halve the loaf; quantity is the lever, not the type.",
    },
    {
        "when_id": "soft_drink",
        "to": [],
        "reason": "Water, water with lemon, or unsweetened tea. One can is about 35 g of sugar.",
    },
    {
        "when_id": "tea_sugar",
        "to": [],
        "reason": "Drop the sugar gradually: two spoons, then one, then none.",
    },
    {
        "when_id": "white_rice",
        "to": ["koshari", "bamia"],
        "reason": "Same calories but more fiber and protein when rice comes with lentils or vegetables.",
    },
    {
        "when_id": "fries",
        "to": ["green_salad", "baked_sweet_potato"],
        "reason": "A salad or baked sweet potato on the side instead of fries.",
    },
    {
        "when_id": "white_cheese",
        "to": ["yogurt"],
        "reason": "White cheese is very salty; yogurt gives similar protein with far less sodium.",
    },
    {
        "when_id": "kunafa",
        "to": ["fruit_salad", "mahalabia"],
        "reason": "Halve the piece, or take fruit or mahalabia instead of syrup pastry.",
    },
]


@dataclass(frozen=True)
class Swap:
    from_dish: str
    to_dish: str | None
    to_name: str
    reason: str
    kcal_saved_per_100g: float | None


def _swap_from_dish(dish: Dish) -> list[Swap]:
    base_score = health_score(dish).score
    results: list[Swap] = []
    seen: set[str] = set()

    # Dish-specific rules first: they are the ones a user recognises as advice
    # about the dish in front of them. Tag rules fill in afterwards.
    ordered = sorted(
        RULE_SWAPS,
        key=lambda r: (0 if r.get("when_id") == dish.id else 1),
    )
    for rule in ordered:
        if rule.get("when_id") != dish.id and not (rule.get("when_tag") and rule["when_tag"] in dish.tags):
            continue
        if not rule["to"]:
            results.append(Swap(dish.id, None, rule["reason"].split(".")[0], rule["reason"], None))
            continue
        for target_id in rule["to"]:
            if target_id == dish.id or target_id in seen:
                continue
            target = get_dish(target_id)
            if target is None:
                continue
            seen.add(target_id)
            results.append(
                Swap(
                    from_dish=dish.id,
                    to_dish=target.id,
                    to_name=target.name_en,
                    reason=rule["reason"],
                    kcal_saved_per_100g=round(dish.kcal_100g - target.kcal_100g, 1),
                )
            )

    if len(results) < 3:
        candidates = [
            other
            for other in all_dishes().values()
            if other.category == dish.category
            and other.id != dish.id
            and other.kcal_100g < dish.kcal_100g
            and health_score(other).score > base_score
            and other.id not in seen
        ]
        candidates.sort(key=lambda d: (-health_score(d).score, d.kcal_100g))
        for other in candidates[: 3 - len(results)]:
            seen.add(other.id)
            results.append(
                Swap(
                    from_dish=dish.id,
                    to_dish=other.id,
                    to_name=other.name_en,
                    reason="Same category, fewer calories per 100 g and a better nutrition score.",
                    kcal_saved_per_100g=round(dish.kcal_100g - other.kcal_100g, 1),
                )
            )

    return results[:4]


def suggest(dish_id: str | None = None, query: str | None = None) -> list[Swap]:
    from app.data.catalog import search

    if dish_id:
        dish = get_dish(dish_id)
        if dish is None:
            raise KeyError(dish_id)
        return _swap_from_dish(dish)
    if query:
        matches = search(query, limit=1)
        if not matches:
            return []
        return _swap_from_dish(matches[0])
    return []
