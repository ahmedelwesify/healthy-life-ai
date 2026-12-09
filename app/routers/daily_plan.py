"""The daily plan: what is left today, and one dish that closes the gap.

Every number here is either computed by ``app.planning.energy`` (the same targets
the weekly planner uses) or read from the log. Nothing is estimated twice, and an
empty log gets a sentence, not a made-up gap.
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from app.data.catalog import all_dishes
from app.planning.energy import compute as compute_targets
from app.security import CurrentUser

router = APIRouter(tags=["planning"])

DISCLAIMER = (
    "The plan compares what you logged with a target from your profile. It is an "
    "estimate, not medical advice."
)


class LoggedToday(BaseModel):
    """Today's totals as the app has them.

    The app keeps its own food log, so it sends the numbers it already shows
    instead of the service guessing from a different store.
    """

    kcal: float = Field(0, ge=0)
    protein_g: float = Field(0, ge=0)
    carbs_g: float = Field(0, ge=0)
    fat_g: float = Field(0, ge=0)
    water_ml: float = Field(0, ge=0)
    meals: int = Field(0, ge=0)


class DailyPlanRequest(BaseModel):
    weight_kg: float = Field(gt=0, le=300)
    height_cm: float = Field(ge=100, le=250)
    age_years: float = Field(ge=14, le=100)
    sex: str = "male"
    activity_level: str = Field("moderate", description="sedentary, light, moderate, active, very_active")
    goal: str = Field("lose", description="lose, maintain, gain")
    # The app knows the water goal the person chose; the service does not guess one.
    water_target_ml: float | None = Field(None, ge=0, le=10000)
    logged: LoggedToday | None = None
    day: str | None = None


def _suggestion(remaining_kcal: float, remaining_protein_g: float) -> dict | None:
    """One catalog dish that fits what is left and adds the most protein."""

    if remaining_kcal < 120:
        return None

    candidates = [
        dish
        for dish in all_dishes().values()
        if dish.kcal_100g > 0 and dish.protein_100g > 0
    ]
    if not candidates:
        return None

    # Protein per 100 kcal, so a filling dish wins over a small snack.
    candidates.sort(key=lambda dish: dish.protein_100g / dish.kcal_100g, reverse=True)
    dish = candidates[0]

    # A whole portion if it fits, otherwise as much as the remaining calories allow.
    grams = min(dish.typical_portion_g, remaining_kcal / dish.kcal_100g * 100.0)
    # Never more than what is left of the day: the old 30 g floor could push the
    # suggestion past the remaining calories.
    grams = min(max(round(grams / 10.0) * 10.0, 10.0), remaining_kcal / dish.kcal_100g * 100.0)
    grams = round(grams, 1)
    nutrition = dish.nutrition(grams)

    reason_ar = (
        f"{dish.name_ar} فيه {nutrition['protein_g']} جم بروتين بـ{nutrition['kcal']} سعرة، "
        f"بيسد اللي فاضل من البروتين من غير ما يعدي السعرات."
    )
    reason_en = (
        f"{dish.name_en} gives {nutrition['protein_g']} g protein for {nutrition['kcal']} kcal, "
        f"closing the protein gap without going over."
    )

    return {
        "dish_id": dish.id,
        "name_en": dish.name_en,
        "name_ar": dish.name_ar,
        "grams": grams,
        "nutrition": nutrition,
        "reason_ar": reason_ar,
        "reason_en": reason_en,
    }


@router.post("/v1/daily-plan")
def daily_plan(payload: DailyPlanRequest, request: Request, user_id: str = CurrentUser):
    if payload.logged is not None:
        logged = payload.logged.model_dump()
        logged["day"] = payload.day or date.today().isoformat()
    else:
        logged = request.app.state.store.day_summary(payload.day, user_id=user_id)
    targets = compute_targets(
        weight_kg=payload.weight_kg,
        height_cm=payload.height_cm,
        age_years=payload.age_years,
        sex=payload.sex,
        activity_level=payload.activity_level,
        goal=payload.goal,
    ).as_dict()

    has_log = bool(logged["meals"]) or bool(logged["water_ml"])
    day = logged["day"]

    if not has_log:
        return {
            "day": day,
            "has_log": False,
            "logged": logged,
            "targets": targets,
            "remaining": None,
            "suggestion": None,
            "message_ar": "لسه مسجلتش أكل ولا مية النهارده. سجّل وجبة أو كوباية مية وأنا أقولك فاضل إيه.",
            "message_en": "Nothing is logged today yet. Log a meal or a glass of water and I will tell you what is left.",
            "disclaimer": DISCLAIMER,
        }

    remaining_kcal = round(targets["target_kcal"] - logged["kcal"], 1)
    remaining_protein = round(targets["protein_g"] - logged["protein_g"], 1)
    remaining = {
        "kcal": remaining_kcal,
        "protein_g": remaining_protein,
        "carbs_g": round(targets["carbs_g"] - logged["carbs_g"], 1),
        "fat_g": round(targets["fat_g"] - logged["fat_g"], 1),
        "water_ml": None
        if payload.water_target_ml is None
        else round(payload.water_target_ml - logged["water_ml"], 1),
    }

    suggestion = _suggestion(remaining_kcal, remaining_protein) if remaining_kcal > 0 else None

    if remaining_kcal <= 0:
        message_ar = (
            f"وصلت لهدف السعرات النهارده ({targets['target_kcal']} سعرة). "
            "لو لسه جعان، خضار أو زبادي خفيف أحسن من وجبة كاملة."
        )
        message_en = (
            f"You have reached today's calorie target ({targets['target_kcal']} kcal). "
            "If you are still hungry, vegetables or light yoghurt beat a full meal."
        )
    elif suggestion:
        message_ar = (
            f"فاضل لك {remaining_kcal} سعرة و{remaining_protein} جم بروتين. "
            f"أقرب حاجة تناسبك: {suggestion['name_ar']} حوالي {suggestion['grams']} جرام."
        )
        message_en = (
            f"{remaining_kcal} kcal and {remaining_protein} g protein are left. "
            f"The closest fit: {suggestion['name_en']}, about {suggestion['grams']} g."
        )
    else:
        message_ar = f"فاضل لك {remaining_kcal} سعرة و{remaining_protein} جم بروتين."
        message_en = f"{remaining_kcal} kcal and {remaining_protein} g protein are left."

    return {
        "day": day,
        "has_log": True,
        "logged": logged,
        "targets": targets,
        "remaining": remaining,
        "suggestion": suggestion,
        "message_ar": message_ar,
        "message_en": message_en,
        "disclaimer": DISCLAIMER,
    }


__all__ = ["router"]
