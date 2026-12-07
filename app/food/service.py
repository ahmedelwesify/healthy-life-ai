"""The food pipeline: image in, an honest nutrition estimate out.

Order of operations matters and is deliberate:

1. recognise the dish (or accept the user's correction),
2. decide whether the model is actually sure, and say so when it is not,
3. fix the portion, preferring a real weight over any visual guess,
4. compute macros from the catalog,
5. add the things that make the result useful: a health score, warnings, swaps.

Nothing here invents precision. Every number carries where it came from.
"""

from __future__ import annotations

import time
from dataclasses import asdict

from PIL import Image

from app.data.catalog import Dish, get_dish
from app.food.backends import REJECT_LABEL, BackendUnavailable, get_backend
from app.food.portion import estimate
from app.food.scoring import health_score, warnings_for
from app.food.swaps import suggest
from app.settings import Settings

DISCLAIMER = (
    "Nutrition values are estimates from a reference table, not a laboratory measurement. "
    "The photo model does not see hidden oil, sugar or portion weight, so treat the result "
    "as a starting point the user can correct. Not medical or dietetic advice."
)


def _dish_payload(dish: Dish, score: float | None = None) -> dict:
    payload = {
        "dish_id": dish.id,
        "name_en": dish.name_en,
        "name_ar": dish.name_ar,
        "category": dish.category,
        "cuisine": dish.cuisine,
        "tags": list(dish.tags),
        "kcal_100g": dish.kcal_100g,
        "protein_100g": dish.protein_100g,
        "carbs_100g": dish.carbs_100g,
        "fat_100g": dish.fat_100g,
        "typical_portion_g": dish.typical_portion_g,
        "portion_unit": dish.portion_unit,
    }
    if score is not None:
        payload["confidence"] = round(score, 4)
    return payload


def analyze(
    image: Image.Image,
    settings: Settings,
    *,
    dish_id_override: str | None = None,
    grams: float | None = None,
    portion_multiplier: float = 1.0,
    plate_diameter_cm: float | None = None,
    top_k: int = 3,
) -> dict:
    started = time.perf_counter()
    backend = get_backend(settings)

    if dish_id_override and get_dish(dish_id_override) is None:
        raise KeyError(dish_id_override)

    predictions = backend.predict(image, top_k=max(top_k + 2, 4))
    reject_score = next((p.score for p in predictions if p.dish_id == REJECT_LABEL), 0.0)
    candidates = [p for p in predictions if p.dish_id != REJECT_LABEL and get_dish(p.dish_id)]

    if not candidates:
        raise BackendUnavailable("The food model returned no usable dish labels.")

    top = candidates[0]
    runner_up = candidates[1].score if len(candidates) > 1 else 0.0
    margin = top.score - runner_up

    if dish_id_override:
        status = "corrected"
    elif reject_score >= top.score:
        status = "not_food"
    elif top.score < settings.food_min_confidence:
        status = "unsure"
    elif margin < settings.food_min_margin:
        status = "ambiguous"
    else:
        status = "ok"

    chosen_id = dish_id_override or top.dish_id
    dish = get_dish(chosen_id)
    assert dish is not None  # validated above

    portion = estimate(
        dish,
        user_grams=grams,
        portion_multiplier=portion_multiplier,
        plate_diameter_cm=plate_diameter_cm,
    )
    nutrition = dish.nutrition(portion.grams)
    score = health_score(dish)

    candidates_payload = []
    for prediction in candidates[: max(top_k, 1)]:
        candidate = get_dish(prediction.dish_id)
        if candidate is None:
            continue
        candidates_payload.append(_dish_payload(candidate, prediction.score))

    result = {
        "status": status,
        "needs_confirmation": status in {"unsure", "ambiguous", "not_food"},
        "confirmation_ar": (
            "مش متأكد من الطبق. اختار من القائمة أو صوّر تاني."
            if status in {"unsure", "ambiguous", "not_food"}
            else None
        ),
        "confirmation_en": (
            "Not sure which dish this is. Pick from the list or retake the photo."
            if status in {"unsure", "ambiguous", "not_food"}
            else None
        ),
        "dish": _dish_payload(dish),
        "confidence": round(top.score, 4),
        "margin": round(margin, 4),
        "reject_score": round(reject_score, 4),
        "portion": asdict(portion),
        "nutrition": nutrition,
        "health": {
            "score": score.score,
            "label": score.label,
            "parts": [asdict(part) for part in score.parts],
        },
        "percent_of_2000_kcal": round(nutrition["kcal"] / 2000.0 * 100, 1),
        "warnings": warnings_for(dish, nutrition),
        "swaps": [asdict(swap) for swap in suggest(dish.id)],
        "candidates": candidates_payload,
        "provenance": {
            "nutrition_basis": dish.basis,
            "source_name": dish.source_name,
            "source_url": dish.source_url,
            "note": "Catalog values per 100 g as served, multiplied by the estimated portion.",
        },
        "model": backend.info(),
        "latency_ms": int((time.perf_counter() - started) * 1000),
        "disclaimer": DISCLAIMER,
    }
    return result
