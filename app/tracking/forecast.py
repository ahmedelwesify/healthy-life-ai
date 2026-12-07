"""Weight-trend forecasting.

Two independent estimates, shown side by side because they answer different
questions:

* **trend** - exponentially weighted moving average of the weigh-ins, then a
  linear fit over the recent slope. This is what the scale is actually doing;
  daily weight swings with salt and water, so raw weigh-ins are useless alone.
* **energy balance** - (average intake - TDEE) x 7 / 7700 kg per week. This is
  what the plan should produce if adherence holds.

When the two disagree, adherence or logging is off, and the response says so
instead of hiding it. A forecast with three weigh-ins is refused: with that little
data any number would be noise dressed up as science.
"""

from __future__ import annotations

from datetime import date, timedelta
from statistics import pstdev

KCAL_PER_KG = 7700.0
MIN_POINTS = 4


def _ewma(values: list[float], alpha: float = 0.25) -> list[float]:
    out: list[float] = []
    current = values[0]
    for value in values:
        current = alpha * value + (1 - alpha) * current
        out.append(current)
    return out


def _slope_per_day(days: list[int], values: list[float]) -> tuple[float, float]:
    """Least-squares slope and residual standard deviation."""

    n = len(days)
    mean_x = sum(days) / n
    mean_y = sum(values) / n
    denominator = sum((x - mean_x) ** 2 for x in days) or 1.0
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(days, values)) / denominator
    intercept = mean_y - slope * mean_x
    residuals = [y - (intercept + slope * x) for x, y in zip(days, values)]
    return slope, pstdev(residuals) if n > 2 else 0.0


def forecast(
    weights: list[dict],
    *,
    tdee_kcal: float | None = None,
    avg_intake_kcal: float | None = None,
    goal_weight_kg: float | None = None,
    horizon_weeks: int = 4,
) -> dict:
    if len(weights) < MIN_POINTS:
        return {
            "status": "insufficient_data",
            "points": len(weights),
            "needed": MIN_POINTS,
            "message_en": f"Log at least {MIN_POINTS} weigh-ins (about two weeks) before a forecast means anything.",
            "message_ar": f"سجل {MIN_POINTS} قياسات وزن على الأقل (حوالي أسبوعين) قبل ما التوقع يكون له معنى.",
        }

    ordered = sorted(weights, key=lambda row: row["day"])
    start = date.fromisoformat(ordered[0]["day"])
    days = [(date.fromisoformat(row["day"]) - start).days for row in ordered]
    values = [float(row["kg"]) for row in ordered]

    smoothed = _ewma(values)
    slope, residual_sd = _slope_per_day(days, smoothed)
    weekly_rate = slope * 7.0
    current = smoothed[-1]

    energy_rate = None
    if tdee_kcal and avg_intake_kcal is not None:
        energy_rate = (avg_intake_kcal - tdee_kcal) * 7.0 / KCAL_PER_KG

    scenarios = []
    for label, rate in (("current_trend", weekly_rate), ("plan_expectation", energy_rate)):
        if rate is None:
            continue
        points = []
        for week in range(1, horizon_weeks + 1):
            projected = current + rate * week
            band = residual_sd * (week ** 0.5)
            points.append(
                {
                    "week": week,
                    "weight_kg": round(projected, 1),
                    "low_kg": round(projected - 1.96 * band, 1),
                    "high_kg": round(projected + 1.96 * band, 1),
                }
            )
        scenarios.append({"scenario": label, "rate_kg_per_week": round(rate, 2), "points": points})

    goal_eta = None
    if goal_weight_kg is not None and abs(weekly_rate) > 0.05:
        weeks_needed = (goal_weight_kg - current) / weekly_rate
        if weeks_needed > 0:
            goal_eta = {
                "goal_weight_kg": goal_weight_kg,
                "weeks": round(weeks_needed, 1),
                "date": (date.today() + timedelta(weeks=weeks_needed)).isoformat(),
            }

    notes: list[str] = []
    if abs(weekly_rate) > 1.0:
        notes.append(
            "The recent rate is faster than 1 kg per week, which is usually water and glycogen rather than fat. "
            "Do not chase it."
        )
    if energy_rate is not None and abs(energy_rate - weekly_rate) > 0.35:
        notes.append(
            "The scale and the energy balance disagree by more than 0.35 kg per week, so either logging is "
            "incomplete or the TDEE estimate is off. Log for another week before changing anything."
        )
    if len(ordered) < 8:
        notes.append("Fewer than eight weigh-ins: the confidence band is wide on purpose.")

    return {
        "status": "ok",
        "points": len(ordered),
        "current_trend_kg": round(current, 1),
        "latest_kg": round(values[-1], 1),
        "rate_kg_per_week": round(weekly_rate, 2),
        "residual_sd_kg": round(residual_sd, 2),
        "scenarios": scenarios,
        "goal_eta": goal_eta,
        "notes": notes,
        "method": "EWMA (alpha 0.25) + least-squares slope on the smoothed series; 95% band from residual SD.",
    }
