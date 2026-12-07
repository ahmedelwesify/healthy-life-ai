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
    kcal = max(dish.kcal_100g, 1.0)
    per_100kcal = 100.0 / kcal

    protein_density = dish.protein_100g * per_100kcal
    fiber_density = dish.fiber_100g * per_100kcal
    sugar_density = dish.sugar_100g * per_100kcal
    sodium_density = dish.sodium_mg_100g * per_100kcal

    parts: list[ScorePart] = []

    p_points = 30.0 * min(protein_density / PROTEIN_GOOD_G_PER_100KCAL, 1.0)
    parts.append(ScorePart("protein", round(p_points, 1), 30.0, f"{protein_density:.1f} g protein per 100 kcal"))

    f_points = 25.0 * min(fiber_density / FIBER_GOOD_G_PER_100KCAL, 1.0)
    parts.append(ScorePart("fiber", round(f_points, 1), 25.0, f"{fiber_density:.1f} g fiber per 100 kcal"))

    s_penalty = 25.0 * min(sugar_density / SUGAR_HIGH_G_PER_100KCAL, 1.0)
    parts.append(ScorePart("sugar_penalty", -round(s_penalty, 1), 25.0, f"{sugar_density:.1f} g sugar per 100 kcal"))

    n_penalty = 15.0 * min(sodium_density / SODIUM_HIGH_MG_PER_100KCAL, 1.0)
    parts.append(ScorePart("sodium_penalty", -round(n_penalty, 1), 15.0, f"{sodium_density:.0f} mg sodium per 100 kcal"))

    fried_penalty = 10.0 if dish.is_fried else 0.0
    parts.append(ScorePart("fried_penalty", -fried_penalty, 10.0, "fried" if dish.is_fried else "not fried"))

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
