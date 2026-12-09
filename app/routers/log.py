"""Food log, insights and progress forecasting."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.data.catalog import get_dish
from app.security import CurrentUser
from app.planning.energy import compute as compute_targets
from app.tracking.forecast import forecast
from app.tracking.insights import summarize
from app.tracking.store import Store

router = APIRouter(tags=["log"])


class MealRequest(BaseModel):
    dish_id: str
    grams: float | None = Field(None, gt=0, le=3000)
    portion_multiplier: float = Field(1.0, ge=0.25, le=4.0)
    day: str | None = None
    source: str = Field("manual", description="manual, photo, plan")


@router.post("/v1/log/meal")
def log_meal(payload: MealRequest, request: Request, user_id: str = CurrentUser):
    dish = get_dish(payload.dish_id)
    if dish is None:
        raise HTTPException(status_code=422, detail=f"Unknown dish_id: {payload.dish_id}")
    grams = payload.grams or dish.typical_portion_g * payload.portion_multiplier
    nutrition = dish.nutrition(grams)
    store: Store = request.app.state.store
    entry = store.add_meal(
        dish_id=dish.id,
        name_en=dish.name_en,
        grams=grams,
        nutrition=nutrition,
        day=payload.day,
        source=payload.source,
        user_id=user_id,
    )
    return {"entry": entry, "day_totals": store.day_summary(payload.day, user_id=user_id)}


@router.get("/v1/log/day")
def day(request: Request, day: str | None = None, user_id: str = CurrentUser):
    store: Store = request.app.state.store
    return {
        "summary": store.day_summary(day, user_id=user_id),
        "meals": store.day_meals(day, user_id=user_id)
        if day
        else store.day_meals(__import__("datetime").date.today().isoformat(), user_id=user_id),
    }


class WeightRequest(BaseModel):
    kg: float = Field(gt=20, le=400)
    day: str | None = None


@router.post("/v1/log/weight")
def log_weight(payload: WeightRequest, request: Request, user_id: str = CurrentUser):
    store: Store = request.app.state.store
    return {"entry": store.add_weight(payload.kg, payload.day, user_id=user_id)}


class InsightsRequest(BaseModel):
    weight_kg: float | None = Field(None, gt=0, le=300)
    height_cm: float | None = Field(None, ge=100, le=250)
    age_years: float | None = Field(None, ge=14, le=100)
    sex: str = "male"
    activity_level: str = "moderate"
    goal: str = "lose"
    days: int = Field(7, ge=1, le=90)


@router.post("/v1/log/insights")
def insights(payload: InsightsRequest, request: Request, user_id: str = CurrentUser):
    store: Store = request.app.state.store
    targets = None
    if payload.weight_kg and payload.height_cm and payload.age_years:
        targets = compute_targets(
            weight_kg=payload.weight_kg,
            height_cm=payload.height_cm,
            age_years=payload.age_years,
            sex=payload.sex,
            activity_level=payload.activity_level,
            goal=payload.goal,
        )
    return summarize(store, targets, days=payload.days, user_id=user_id)


class ForecastRequest(BaseModel):
    tdee_kcal: float | None = Field(None, gt=500, le=8000)
    avg_intake_kcal: float | None = Field(None, gt=0, le=8000)
    goal_weight_kg: float | None = Field(None, gt=20, le=400)
    horizon_weeks: int = Field(4, ge=1, le=26)


@router.post("/v1/progress/forecast")
def progress_forecast(payload: ForecastRequest, request: Request, user_id: str = CurrentUser):
    store: Store = request.app.state.store
    return forecast(
        store.weights(user_id=user_id),
        tdee_kcal=payload.tdee_kcal,
        avg_intake_kcal=payload.avg_intake_kcal,
        goal_weight_kg=payload.goal_weight_kg,
        horizon_weeks=payload.horizon_weeks,
    )
