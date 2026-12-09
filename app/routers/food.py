"""Food recognition and nutrition endpoints."""

from __future__ import annotations

from functools import partial

import anyio
from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile

from app.data.catalog import all_dishes, get_dish, search
from app.food.backends import BackendUnavailable, get_backend
from app.food.portion import estimate
from app.food.scoring import health_score, warnings_for
from app.food.service import analyze
from app.food.swaps import suggest
from app.http_utils import load_image

router = APIRouter(tags=["food"])


@router.post("/v1/food/analyze")
async def analyze_food(
    request: Request,
    image: UploadFile = File(..., description="One photo of a plate"),
    dish_id: str | None = Form(None, description="User correction chosen from the top candidates"),
    grams: float | None = Form(None, gt=0, le=3000, description="Weighed portion, if known"),
    portion_multiplier: float = Form(1.0, ge=0.25, le=4.0),
    plate_diameter_cm: float | None = Form(None, ge=10, le=60),
    top_k: int = Form(3, ge=1, le=5),
):
    photo = await load_image(image)
    try:
        # CLIP on CPU takes seconds. Run it off the event loop so the other
        # endpoints keep answering while one photo is being recognised.
        return await anyio.to_thread.run_sync(
            partial(
                analyze,
                photo,
                request.app.state.settings,
                dish_id_override=dish_id,
                grams=grams,
                portion_multiplier=portion_multiplier,
                plate_diameter_cm=plate_diameter_cm,
                top_k=top_k,
            )
        )
    except KeyError as error:
        raise HTTPException(status_code=422, detail=f"Unknown dish_id: {error.args[0]}") from error
    except BackendUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error


@router.post("/v1/food/recognize")
async def recognize_food(
    request: Request,
    image: UploadFile = File(...),
    top_k: int = Form(5, ge=1, le=10),
):
    """Dish candidates only: the cheap call the camera screen uses while framing."""

    photo = await load_image(image)
    try:
        backend = get_backend(request.app.state.settings)
        predictions = await anyio.to_thread.run_sync(partial(backend.predict, photo, top_k=top_k))
    except BackendUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error

    candidates = []
    for prediction in predictions:
        dish = get_dish(prediction.dish_id)
        if dish is None:
            candidates.append({"label": prediction.dish_id, "confidence": round(prediction.score, 4)})
            continue
        candidates.append(
            {
                "dish_id": dish.id,
                "name_en": dish.name_en,
                "name_ar": dish.name_ar,
                "confidence": round(prediction.score, 4),
                "kcal_100g": dish.kcal_100g,
            }
        )
    return {"candidates": candidates, "model": backend.info()}


@router.post("/v1/food/portion")
async def estimate_portion(
    dish_id: str = Form(...),
    grams: float | None = Form(None, gt=0, le=3000),
    portion_multiplier: float = Form(1.0, ge=0.25, le=4.0),
    plate_diameter_cm: float | None = Form(None, ge=10, le=60),
):
    dish = get_dish(dish_id)
    if dish is None:
        raise HTTPException(status_code=422, detail=f"Unknown dish_id: {dish_id}")
    result = estimate(
        dish,
        user_grams=grams,
        portion_multiplier=portion_multiplier,
        plate_diameter_cm=plate_diameter_cm,
    )
    return {
        "dish_id": dish.id,
        "grams": result.grams,
        "method": result.method,
        "confidence": result.confidence,
        "note": result.note,
        "nutrition": dish.nutrition(result.grams),
    }


@router.post("/food/predict", deprecated=True)
async def food_predict_compat(
    request: Request,
    image: UploadFile = File(...),
    portion_multiplier: float = Form(1.0, ge=0.25, le=4.0),
    dish_id_override: str | None = Form(None),
):
    """Compatibility shim for the team's existing app contract.

    Same field names as the earlier service so the frontend keeps working, plus the
    extra fields (macros, health score, warnings) that were not there before.
    """

    photo = await load_image(image)
    try:
        result = await anyio.to_thread.run_sync(
            partial(
                analyze,
                photo,
                request.app.state.settings,
                dish_id_override=dish_id_override,
                portion_multiplier=portion_multiplier,
                top_k=3,
            )
        )
    except KeyError as error:
        raise HTTPException(status_code=422, detail=f"Unknown dish_id_override: {error.args[0]}") from error
    except BackendUnavailable as error:
        raise HTTPException(status_code=503, detail=f"Food model unavailable: {error}") from error

    dish = get_dish(result["dish"]["dish_id"])
    assert dish is not None
    top = result["candidates"][0] if result["candidates"] else None
    return {
        "model": "egyptian_dish_classifier",
        "predicted_dish": top["name_en"] if top else dish.name_en,
        "selected_dish": dish.name_en,
        "dish_id": dish.id,
        "confidence": result["confidence"],
        "portion_multiplier": portion_multiplier,
        "reference_portion_g": dish.typical_portion_g,
        "estimated_portion_g": result["nutrition"]["grams"],
        "estimated_calories_kcal": round(result["nutrition"]["kcal"]),
        "calories_per_100g_reference": dish.kcal_100g,
        "calorie_source": dish.source_name,
        "calorie_source_url": dish.source_url,
        "recipe_note": f"basis: {dish.basis}",
        "top_suggestions": [
            {
                "dish": candidate["name_en"],
                "dish_id": candidate["dish_id"],
                "confidence": candidate["confidence"],
            }
            for candidate in result["candidates"]
        ],
        "estimate_limit": result["disclaimer"],
        "status": result["status"],
        "needs_confirmation": result["needs_confirmation"],
        "nutrition": result["nutrition"],
        "health": result["health"],
        "warnings": result["warnings"],
        "swaps": result["swaps"],
    }


@router.get("/v1/catalog/dishes")
def list_dishes(q: str | None = None, limit: int = 50):
    dishes = search(q, limit=limit) if q else list(all_dishes().values())[:limit]
    return {
        "count": len(dishes),
        "dishes": [
            {
                "dish_id": dish.id,
                "name_en": dish.name_en,
                "name_ar": dish.name_ar,
                "category": dish.category,
                "kcal_100g": dish.kcal_100g,
                "protein_100g": dish.protein_100g,
                "typical_portion_g": dish.typical_portion_g,
                "portion_unit": dish.portion_unit,
                "health_score": health_score(dish).score,
                "tags": list(dish.tags),
            }
            for dish in dishes
        ],
    }


@router.get("/v1/catalog/dishes/{dish_id}")
def dish_detail(dish_id: str, grams: float | None = None):
    dish = get_dish(dish_id)
    if dish is None:
        raise HTTPException(status_code=404, detail=f"Unknown dish_id: {dish_id}")
    portion = grams or dish.typical_portion_g
    nutrition = dish.nutrition(portion)
    score = health_score(dish)
    return {
        "dish_id": dish.id,
        "name_en": dish.name_en,
        "name_ar": dish.name_ar,
        "category": dish.category,
        "cuisine": dish.cuisine,
        "tags": list(dish.tags),
        "per_100g": {
            "kcal": dish.kcal_100g,
            "protein_g": dish.protein_100g,
            "carbs_g": dish.carbs_100g,
            "fat_g": dish.fat_100g,
            "fiber_g": dish.fiber_100g,
            "sugar_g": dish.sugar_100g,
            "sodium_mg": dish.sodium_mg_100g,
        },
        "typical_portion_g": dish.typical_portion_g,
        "portion_unit": dish.portion_unit,
        "nutrition": nutrition,
        "health": {"score": score.score, "label": score.label},
        "warnings": warnings_for(dish, nutrition),
        "swaps": [swap.__dict__ for swap in suggest(dish.id)],
        "source": {"name": dish.source_name, "url": dish.source_url, "basis": dish.basis},
    }
