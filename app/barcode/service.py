"""Barcode in, the same nutrition shape the photo endpoint returns.

Deliberate differences from the photo path, because a barcode is not a photo:
the identification is exact (a checksum-validated code), so there is no confidence
guess, but the numbers come from a volunteer-maintained label that may be missing
fields. Missing fields are reported, never filled in.
"""

from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from app.barcode.codes import is_valid_barcode, normalise
from app.barcode.off import Product, UpstreamError, fetch_product
from app.food.scoring import health_score_from_values
from app.settings import Settings

DISCLAIMER = (
    "Values come from the product label as entered in Open Food Facts, a volunteer database, "
    "not from a laboratory measurement of this package. Recipes change: check the pack. "
    "Not medical or dietetic advice."
)


class InvalidBarcode(ValueError):
    pass


def _cache_path(settings: Settings) -> Path:
    path = Path(settings.barcode_cache_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _cache_get(settings: Settings, barcode: str) -> tuple[dict | None, str | None]:
    """Returns (product_dict, fetched_at) or (None, None)."""

    try:
        with sqlite3.connect(_cache_path(settings)) as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS barcode_cache ("
                "barcode TEXT PRIMARY KEY, fetched_at TEXT NOT NULL, product_json TEXT NOT NULL)"
            )
            row = conn.execute(
                "SELECT fetched_at, product_json FROM barcode_cache WHERE barcode = ?", (barcode,)
            ).fetchone()
    except sqlite3.Error:
        return None, None
    if not row:
        return None, None
    fetched_at, payload = row
    try:
        fetched = datetime.fromisoformat(fetched_at)
    except ValueError:
        return None, None
    if fetched.tzinfo is None:
        # A row written by an older build may carry a naive timestamp; it was UTC.
        fetched = fetched.replace(tzinfo=timezone.utc)
    age_days = (datetime.now(timezone.utc) - fetched).total_seconds() / 86400.0
    if age_days > settings.barcode_cache_ttl_days:
        return None, None
    try:
        return json.loads(payload), fetched_at
    except ValueError:
        return None, None


def _cache_put(settings: Settings, barcode: str, product: Product) -> None:
    try:
        with sqlite3.connect(_cache_path(settings)) as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS barcode_cache ("
                "barcode TEXT PRIMARY KEY, fetched_at TEXT NOT NULL, product_json TEXT NOT NULL)"
            )
            conn.execute(
                "INSERT OR REPLACE INTO barcode_cache (barcode, fetched_at, product_json) VALUES (?, ?, ?)",
                (barcode, datetime.now(timezone.utc).isoformat(timespec="seconds"), json.dumps(asdict(product))),
            )
    except sqlite3.Error:
        pass  # a cache that cannot write must not fail the lookup


def _product_from_dict(data: dict) -> Product:
    return Product(**data)


def _product_payload(product: Product) -> dict:
    return {
        "barcode": product.barcode,
        "name": product.name,
        "name_ar": product.name_ar,
        "brands": product.brands,
        "quantity": product.quantity,
        "serving_size": product.serving_size,
        "serving_quantity_g": product.serving_quantity_g,
        "per_100g": {
            "kcal": product.kcal_100g,
            "protein_g": product.protein_100g,
            "carbs_g": product.carbs_100g,
            "fat_g": product.fat_100g,
            "fiber_g": product.fiber_100g,
            "sugar_g": product.sugar_100g,
            "sodium_mg": product.sodium_mg_100g,
        },
        "nutriscore": product.nutriscore,
        "nova_group": product.nova_group,
        "categories": product.categories,
        "image_url": product.image_url,
    }


def _warnings(product: Product, nutrition: dict[str, float] | None, missing: list[str]) -> list[str]:
    notes: list[str] = []
    if missing:
        notes.append("Label is incomplete: " + ", ".join(missing) + " missing, so those parts of the score are zero.")
    if nutrition:
        if nutrition["sodium_mg"] >= 900:
            notes.append(f"High salt: {nutrition['sodium_mg']:.0f} mg sodium in this portion.")
        if nutrition["sugar_g"] >= 25:
            notes.append(f"High sugar: {nutrition['sugar_g']:.0f} g in this portion.")
        if nutrition["kcal"] >= 800:
            notes.append("Large portion: over a third of a 2000 kcal day in one item.")
    if product.nova_group == 4:
        notes.append("Ultra-processed (NOVA group 4).")
    if product.nutriscore and product.nutriscore.upper() in {"D", "E"}:
        notes.append(f"Nutri-Score {product.nutriscore.upper()} on the label.")
    return notes


def lookup(barcode: str, settings: Settings, *, grams: float | None = None) -> dict:
    started = time.perf_counter()
    code = normalise(barcode or "")
    if not is_valid_barcode(code):
        raise InvalidBarcode("That is not a valid EAN/UPC barcode. Scan again or type all the digits.")

    product_dict, fetched_at = _cache_get(settings, code)
    cached = product_dict is not None
    if product_dict is None:
        fetched = fetch_product(code, base_url=settings.off_base_url, timeout=settings.barcode_timeout)
        if fetched is None:
            return {
                "status": "not_found",
                "needs_confirmation": True,
                "barcode": code,
                "product": None,
                "nutrition": None,
                "health": None,
                "warnings": [
                    "This barcode is not in Open Food Facts. Egyptian supermarket own-brands are the usual gap; "
                    "type the nutrition from the pack instead."
                ],
                "provenance": {
                    "source_name": "Open Food Facts",
                    "source_url": f"https://world.openfoodfacts.org/product/{code}",
                    "cached": False,
                },
                "latency_ms": int((time.perf_counter() - started) * 1000),
                "disclaimer": DISCLAIMER,
            }
        _cache_put(settings, code, fetched)
        product_dict = asdict(fetched)
        fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    product = _product_from_dict(product_dict)
    portion_g = grams or product.serving_quantity_g or 100.0
    portion_basis = "weighed" if grams else ("serving_size" if product.serving_quantity_g else "assumed_100g")

    missing = [
        label
        for label, value in (
            ("energy", product.kcal_100g),
            ("protein", product.protein_100g),
            ("carbohydrate", product.carbs_100g),
            ("fat", product.fat_100g),
            ("fiber", product.fiber_100g),
            ("sugar", product.sugar_100g),
            ("sodium", product.sodium_mg_100g),
        )
        if value is None
    ]

    nutrition = None
    health = None
    if product.kcal_100g is not None:
        factor = portion_g / 100.0

        def scaled(value: float | None) -> float | None:
            return None if value is None else round(value * factor, 1)

        nutrition = {
            "grams": round(portion_g, 1),
            "kcal": round(product.kcal_100g * factor, 1),
            "protein_g": scaled(product.protein_100g) or 0.0,
            "carbs_g": scaled(product.carbs_100g) or 0.0,
            "fat_g": scaled(product.fat_100g) or 0.0,
            "fiber_g": scaled(product.fiber_100g) or 0.0,
            "sugar_g": scaled(product.sugar_100g) or 0.0,
            "sodium_mg": scaled(product.sodium_mg_100g) or 0.0,
            "missing": missing,
        }
        score = health_score_from_values(
            kcal=product.kcal_100g,
            protein_g=product.protein_100g,
            fiber_g=product.fiber_100g,
            sugar_g=product.sugar_100g,
            sodium_mg=product.sodium_mg_100g,
        )
        health = {
            "score": score.score,
            "label": score.label,
            "parts": [asdict(part) for part in score.parts],
        }

    status = "ok" if nutrition and not missing else ("incomplete" if nutrition else "incomplete")
    if nutrition is None:
        status = "incomplete"

    return {
        "status": status,
        "needs_confirmation": status != "ok",
        "barcode": code,
        "product": _product_payload(product),
        "portion": {"grams": round(portion_g, 1), "basis": portion_basis, "unit": "g"},
        "nutrition": nutrition,
        "health": health,
        "percent_of_2000_kcal": round(nutrition["kcal"] / 2000.0 * 100, 1) if nutrition else None,
        "warnings": _warnings(product, nutrition, missing),
        "provenance": {
            "nutrition_basis": "product label per 100 g (Open Food Facts), scaled to the portion",
            "source_name": "Open Food Facts",
            "source_url": product.source_url,
            "fetched_at": fetched_at,
            "cached": cached,
            "coverage_note": (
                "Open Food Facts is strongest for international brands sold in Egypt and weak for local "
                "own-brand and traditional products; a miss is normal, not an error."
            ),
        },
        "model": {"name": "openfoodfacts-v2", "version": "no-key public API"},
        "latency_ms": int((time.perf_counter() - started) * 1000),
        "disclaimer": DISCLAIMER,
    }


__all__ = ["InvalidBarcode", "UpstreamError", "lookup"]
