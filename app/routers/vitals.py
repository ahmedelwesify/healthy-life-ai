"""Vitals endpoint: the readings the app logged in, a plain read of the direction out."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.vitals.analysis import analyze

router = APIRouter(tags=["vitals"])


class ReadingIn(BaseModel):
    kind: str = Field(..., description="blood_pressure, blood_sugar or weight")
    date: str = Field(..., description="ISO date or date-time of the reading")
    systolic: float | None = Field(None, gt=40, lt=320)
    diastolic: float | None = Field(None, gt=20, lt=220)
    value: float | None = Field(None, gt=0, lt=700, description="mg/dL for sugar, kg for weight")
    context: str | None = Field(None, description="fasting, after_meal or random, for blood sugar")


class VitalsRequest(BaseModel):
    readings: list[ReadingIn] = Field(default_factory=list, max_length=400)
    lang: str = "ar"
    height_cm: float | None = Field(None, gt=50, lt=260)
    goal: str | None = Field(None, description="lose, maintain or gain")


@router.post("/v1/vitals/analyze")
def vitals(payload: VitalsRequest):
    return analyze(
        [reading.model_dump() for reading in payload.readings],
        lang=payload.lang,
        height_cm=payload.height_cm,
        goal=payload.goal,
    )
