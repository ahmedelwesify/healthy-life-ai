"""Barcode lookup endpoint: packaged product in, nutrition out."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.barcode.off import UpstreamError
from app.barcode.service import InvalidBarcode, lookup

router = APIRouter(tags=["barcode"])


class BarcodeRequest(BaseModel):
    barcode: str = Field(..., min_length=6, max_length=20, description="Digits printed under the bars")
    grams: float | None = Field(None, gt=0, le=5000, description="Weighed portion, if known")


def _run(request: Request, barcode: str, grams: float | None) -> dict:
    try:
        return lookup(barcode, request.app.state.settings, grams=grams)
    except InvalidBarcode as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except UpstreamError as error:
        raise HTTPException(status_code=502, detail=f"Barcode database unavailable: {error}") from error


@router.post("/v1/barcode/lookup")
def lookup_barcode(payload: BarcodeRequest, request: Request):
    return _run(request, payload.barcode, payload.grams)


@router.get("/v1/barcode/{barcode}")
def lookup_barcode_get(barcode: str, request: Request, grams: float | None = None):
    return _run(request, barcode, grams)
