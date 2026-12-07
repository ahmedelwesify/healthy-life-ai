"""Hydration endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.tracking.store import Store
from app.water.model import compute, progress

router = APIRouter(tags=["water"])


class WaterRequest(BaseModel):
    weight_kg: float = Field(gt=0, le=300)
    age_years: float = Field(ge=0, le=120)
    sex: str = Field("male", description="male or female")
    height_cm: float | None = Field(None, ge=50, le=250)
    activity_minutes: float = Field(0, ge=0, le=600)
    activity_intensity: str = Field("moderate", description="rest, light, moderate, vigorous, very_vigorous")
    steps: float | None = Field(None, ge=0, le=100000)
    temperature_c: float | None = Field(None, ge=-20, le=55)
    humidity_pct: float | None = Field(None, ge=0, le=100)
    altitude_m: float | None = Field(None, ge=0, le=6000)
    pregnant: bool = False
    lactating: bool = False
    high_protein: bool = False
    high_fiber: bool = False
    kidney_disease: bool = False
    heart_failure: bool = False
    recent_intake_l_per_day: float | None = Field(None, ge=0, le=10)
    urine_color: int | None = Field(None, ge=1, le=8, description="1 pale to 8 dark")


def _compute(payload: WaterRequest):
    return compute(**payload.model_dump())


@router.post("/v1/water/target")
def water_target(payload: WaterRequest):
    return _compute(payload).as_dict()


@router.post("/water/predict", deprecated=True)
def water_predict_compat(payload: WaterRequest):
    """Compatibility shim: same route the app already calls, better model behind it.

    The old service predicted how much plain water people reported drinking on one
    NHANES day (R2 about 0.095). This returns a drinking-water *target* built from
    weight, activity, climate and history, and keeps the old field name so nothing
    breaks on the client.
    """

    target = _compute(payload)
    payload_dict = target.as_dict()
    return {
        "model": "hydration_needs_model",
        "predicted_plain_water_intake_liters_day": payload_dict["drinking_water_l"],
        "total_water_target_liters_day": payload_dict["total_water_l"],
        "range_liters_day": payload_dict["range_l"],
        "target_meaning": (
            "Drinking-water target from EFSA/IOM adequate intake adjusted for body weight, exercise, climate "
            "and life stage; about 20% of total water comes from food."
        ),
        "not_a_medical_requirement": target.status == "ok",
        "status": target.status,
        "components": payload_dict["components"],
        "assumptions": payload_dict["assumptions"],
        "cautions": payload_dict["cautions"],
        "references": payload_dict["references"],
    }


class WaterLogRequest(BaseModel):
    ml: float = Field(gt=0, le=5000)
    day: str | None = Field(None, description="ISO date, defaults to today")


@router.post("/v1/water/log")
def log_water(payload: WaterLogRequest, request: Request):
    store: Store = request.app.state.store
    total = store.add_water(payload.ml, payload.day)
    return {"day": payload.day or "today", "total_ml": total}


@router.get("/v1/water/today")
def water_today(request: Request, day: str | None = None):
    store: Store = request.app.state.store
    consumed = store.get_water(day)
    average = store.water_average(7)
    profile = request.app.state.last_profile if hasattr(request.app.state, "last_profile") else None
    if not profile:
        return {
            "consumed_ml": consumed,
            "target": None,
            "message_en": "Send a weight in /v1/water/target to get a target for this card.",
            "message_ar": "ابعت وزنك على /v1/water/target عشان يطلعلك هدف.",
        }
    target = compute(**profile)
    return {"consumed_ml": consumed, "recent_average_ml": average, "target": target.as_dict(), "progress": progress(consumed, target)}
