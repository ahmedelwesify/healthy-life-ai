"""Explainable nutrition scoring.

The score is deliberately simple arithmetic with published thresholds, not a
black box: a student team has to defend it in a discussion, and a user should be
able to see why a dish scored 62 instead of 80. Every component is returned.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.data.catalog import Dish

# Reference thresholds per 100 kcal, so the score does not simply punish big portions.
PROTEIN_GOOD_G_PER_100KCAL = 10.0  # ~40% of energy from protein
FIBER_GOOD_G_PER_100KCAL = 2.5
SUGAR_HIGH_G_PER_100KCAL = 10.0
SODIUM_HIGH_MG_PER_100KCAL = 400.0


@dataclass(frozen=True)
class ScorePart:
    name: str
    points: float
    max_points: float
    detail: str


@dataclass(frozen=True)
class HealthScore:
    score: int
    label: str
    parts: list[ScorePart]


def health_score(dish: Dish) -> HealthScore:
    return health_score_from_values(
        kcal=dish.kcal_100g,
        protein_g=dish.protein_100g,
        fiber_g=dish.fiber_100g,
        sugar_g=dish.sugar_100g,
        sodium_mg=dish.sodium_mg_100g,
        is_fried=dish.is_fried,
    )


def health_score_from_values(
    *,
    kcal: float,
    protein_g: float | None,
    fiber_g: float | None,
    sugar_g: float | None,
    sodium_mg: float | None,
    is_fried: bool = False,
) -> HealthScore:
    """Same arithmetic for a catalog dish or a packaged product's label.

    Missing label fields score as zero rather than guessing a value, and the missing
    pieces are named in the returned parts so the app can say what it did not know.
    """

    kcal = max(kcal, 1.0)
    per_100kcal = 100.0 / kcal

    protein_density = (protein_g or 0.0) * per_100kcal
    fiber_density = (fiber_g or 0.0) * per_100kcal
    sugar_density = (sugar_g or 0.0) * per_100kcal
    sodium_density = (sodium_mg or 0.0) * per_100kcal

    parts: list[ScorePart] = []

    p_points = 30.0 * min(protein_density / PROTEIN_GOOD_G_PER_100KCAL, 1.0)
    parts.append(ScorePart("protein", round(p_points, 1), 30.0, f"{protein_density:.1f} g protein per 100 kcal"))

    f_points = 25.0 * min(fiber_density / FIBER_GOOD_G_PER_100KCAL, 1.0)
    parts.append(ScorePart("fiber", round(f_points, 1), 25.0, f"{fiber_density:.1f} g fiber per 100 kcal"))

    s_penalty = 25.0 * min(sugar_density / SUGAR_HIGH_G_PER_100KCAL, 1.0)
    parts.append(ScorePart("sugar_penalty", -round(s_penalty, 1), 25.0, f"{sugar_density:.1f} g sugar per 100 kcal"))

    n_penalty = 15.0 * min(sodium_density / SODIUM_HIGH_MG_PER_100KCAL, 1.0)
    parts.append(ScorePart("sodium_penalty", -round(n_penalty, 1), 15.0, f"{sodium_density:.0f} mg sodium per 100 kcal"))

    fried_penalty = 10.0 if is_fried else 0.0
    parts.append(ScorePart("fried_penalty", -fried_penalty, 10.0, "fried" if is_fried else "not fried"))

    for name, value in (("protein", protein_g), ("fiber", fiber_g), ("sugar", sugar_g), ("sodium", sodium_mg)):
        if value is None:
            parts.append(ScorePart(f"{name}_missing", 0.0, 0.0, "not on the label; scored as zero"))

    # Baseline 40 keeps an average dish in the 40-70 band instead of bottoming out.
    raw = 40.0 + sum(part.points for part in parts)
    score = int(round(min(max(raw, 0.0), 100.0)))

    if score >= 75:
        label = "excellent"
    elif score >= 60:
        label = "good"
    elif score >= 45:
        label = "ok"
    else:
        label = "limit"

    return HealthScore(score=score, label=label, parts=parts)


def warnings_for(dish: Dish, nutrition: dict[str, float]) -> list[str]:
    """Short, specific, non-alarmist notes the app can show under a result."""

    notes: list[str] = []
    if nutrition["sodium_mg"] >= 900:
        notes.append(f"High salt: {nutrition['sodium_mg']:.0f} mg sodium in this portion.")
    if nutrition["sugar_g"] >= 25:
        notes.append(f"High sugar: {nutrition['sugar_g']:.0f} g in this portion.")
    if dish.is_fried:
        notes.append("Fried food: baking or grilling the same dish cuts a lot of calories.")
    if nutrition["kcal"] >= 800:
        notes.append("Large portion: over a third of a 2000 kcal day in one plate.")
    if nutrition["fiber_g"] >= 6:
        notes.append(f"Good fiber: {nutrition['fiber_g']:.0f} g, about a quarter of the daily target.")
    return notes
