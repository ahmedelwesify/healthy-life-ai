"""Portion estimation.

An image alone cannot give grams: a bowl of koshari and a bowl of rice look the
same size in pixels at different distances, and depth is missing. So this module
is explicit about how each number was obtained and never pretends to a precision
it does not have:

* ``user_supplied``  - the caller weighed the food. Best possible.
* ``plate_scale``    - the caller sent the plate diameter in cm; the estimate is
  the catalog portion scaled by plate area relative to a 26 cm plate. Coarse,
  about +/-30%.
* ``catalog_typical``- the catalog's typical Egyptian portion, times an optional
  multiplier the user chooses in the UI (0.5 = half, 2 = double).

Every result carries ``confidence`` and ``method`` so the app can show "estimate"
honestly, and the user can correct it with one tap.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.data.catalog import Dish

REFERENCE_PLATE_CM = 26.0


@dataclass(frozen=True)
class PortionEstimate:
    grams: float
    method: str
    confidence: str
    note: str


def estimate(
    dish: Dish,
    *,
    user_grams: float | None = None,
    portion_multiplier: float = 1.0,
    plate_diameter_cm: float | None = None,
) -> PortionEstimate:
    if user_grams and user_grams > 0:
        return PortionEstimate(
            grams=round(user_grams, 1),
            method="user_supplied",
            confidence="high",
            note="Weight supplied by the user, so this is not an estimate.",
        )

    multiplier = min(max(portion_multiplier, 0.25), 4.0)

    if plate_diameter_cm and 10 <= plate_diameter_cm <= 60:
        area_ratio = (plate_diameter_cm / REFERENCE_PLATE_CM) ** 2
        area_ratio = min(max(area_ratio, 0.5), 2.5)
        grams = dish.typical_portion_g * area_ratio * multiplier
        return PortionEstimate(
            grams=round(grams, 1),
            method="plate_scale",
            confidence="low",
            note=(
                f"Scaled from a {REFERENCE_PLATE_CM:.0f} cm reference plate to {plate_diameter_cm:.0f} cm. "
                "Plate size is a rough proxy for food area; expect about 30% error."
            ),
        )

    return PortionEstimate(
        grams=round(dish.typical_portion_g * multiplier, 1),
        method="catalog_typical",
        confidence="low",
        note=(
            f"Typical Egyptian portion of {dish.typical_portion_g:.0f} g "
            f"({dish.portion_unit}) x {multiplier:g}. Let the user adjust, or send grams for a real number."
        ),
    )
