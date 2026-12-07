"""Targets, weekly meal plans and swaps."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.food.swaps import suggest
from app.planning.energy import compute as compute_targets
from app.planning.meal_plan import PlanOptions, build

router = APIRouter(tags=["planning"])


class TargetsRequest(BaseModel):
    weight_kg: float = Field(gt=0, le=300)
    height_cm: float = Field(ge=100, le=250)
    age_years: float = Field(ge=14, le=100)
    sex: str = "male"
    activity_level: str = Field("moderate", description="sedentary, light, moderate, active, very_active")
    goal: str = Field("lose", description="lose, maintain, gain")


@router.post("/v1/plan/targets")
def targets(payload: TargetsRequest):
    return compute_targets(**payload.model_dump()).as_dict()


class PlanRequest(TargetsRequest):
    days: int = Field(7, ge=1, le=14)
    pattern: str = Field("standard", description="standard or ramadan")
    vegetarian: bool = False
    avoid_fried: bool = False
    no_dairy: bool = False
    dislikes: list[str] = Field(default_factory=list)
    budget: bool = False
    seed: int = 7


@router.post("/v1/plan/weekly")
def weekly_plan(payload: PlanRequest):
    targets_obj = compute_targets(
        weight_kg=payload.weight_kg,
        height_cm=payload.height_cm,
        age_years=payload.age_years,
        sex=payload.sex,
        activity_level=payload.activity_level,
        goal=payload.goal,
    )
    options = PlanOptions(
        days=payload.days,
        pattern=payload.pattern,
        vegetarian=payload.vegetarian,
        avoid_fried=payload.avoid_fried,
        no_dairy=payload.no_dairy,
        dislikes=payload.dislikes,
        budget=payload.budget,
        seed=payload.seed,
    )
    return build(targets_obj, options)


class SwapRequest(BaseModel):
    dish_id: str | None = None
    query: str | None = None


@router.post("/v1/swaps")
def swaps(payload: SwapRequest):
    if not payload.dish_id and not payload.query:
        raise HTTPException(status_code=422, detail="Send dish_id or query.")
    try:
        results = suggest(dish_id=payload.dish_id, query=payload.query)
    except KeyError as error:
        raise HTTPException(status_code=404, detail=f"Unknown dish_id: {error.args[0]}") from error
    return {"count": len(results), "swaps": [swap.__dict__ for swap in results]}
