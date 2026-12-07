"""The hydration model.

Inputs are the ones a phone actually has: weight, age, sex, today's exercise, the
weather, and what the user has been drinking. Output is a drinking-water target
with a range, the components that built it, the assumptions, and the safety
limits - because "drink 3 litres" without context is how people end up either
dehydrated or in a hospital with low sodium.

Model shape (all additive, all auditable):

    total  = AI(age, sex)                       # EFSA adequate intake
             floored by 30 ml/kg for large adults
             + exercise sweat loss (ACSM rate model)
             + heat / humidity adjustment
             + altitude adjustment
             + pregnancy / lactation
             + high protein or very high fiber
    drinks = total * 0.8                        # food supplies ~20%
    then: safety caps, drinking-history pacing, urine-colour check
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.water.references import (
    AI_TOTAL_WATER_L,
    BEVERAGE_SHARE_OF_TOTAL,
    INTENSITY_FACTORS,
    LACTATION_ADDITION_L,
    MAX_DRINKING_RATE_L_PER_HOUR,
    MAX_EXERCISE_ADDITION_L,
    MAX_TOTAL_WATER_L_PER_DAY,
    ML_PER_KG_FLOOR,
    PREGNANCY_ADDITION_L,
    REFERENCES,
    SWEAT_BASE_L_PER_HOUR,
    SWEAT_PER_DEGREE_ABOVE_22C,
    SWEAT_PER_INTENSITY,
)


@dataclass
class Component:
    name: str
    liters: float
    basis: str
    note: str = ""


@dataclass
class WaterTarget:
    drinking_water_l: float
    total_water_l: float
    range_l: tuple[float, float]
    components: list[Component] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    cautions: list[str] = field(default_factory=list)
    status: str = "ok"
    adherence: dict | None = None
    references: list[dict] = field(default_factory=lambda: REFERENCES)
    confidence: str = "moderate"

    def as_dict(self) -> dict:
        return {
            "drinking_water_l": round(self.drinking_water_l, 2),
            "total_water_l": round(self.total_water_l, 2),
            "range_l": [round(self.range_l[0], 2), round(self.range_l[1], 2)],
            "status": self.status,
            "confidence": self.confidence,
            "components": [
                {"name": c.name, "liters": round(c.liters, 2), "basis": c.basis, "note": c.note}
                for c in self.components
            ],
            "assumptions": self.assumptions,
            "cautions": self.cautions,
            "adherence": self.adherence,
            "references": self.references,
        }


def _ai_key(age_years: float, sex: str) -> str:
    sex = sex.lower()
    male = sex in {"male", "m", "ذكر", "رجل"}
    if age_years < 1:
        return "infant_0_1"
    if age_years < 4:
        return "child_1_3"
    if age_years < 9:
        return "child_4_8"
    if age_years < 14:
        return "child_9_13_male" if male else "child_9_13_female"
    if age_years < 19:
        return "teen_14_18_male" if male else "teen_14_18_female"
    return "adult_male" if male else "adult_female"


def _sweat_rate(intensity: str, temperature_c: float | None) -> float:
    factor = INTENSITY_FACTORS.get(intensity.lower(), 0.5)
    heat = max(0.0, (temperature_c or 22.0) - 22.0) * SWEAT_PER_DEGREE_ABOVE_22C
    return SWEAT_BASE_L_PER_HOUR + SWEAT_PER_INTENSITY * factor + heat


def compute(
    *,
    weight_kg: float,
    age_years: float,
    sex: str = "male",
    height_cm: float | None = None,
    activity_minutes: float = 0.0,
    activity_intensity: str = "moderate",
    steps: float | None = None,
    temperature_c: float | None = None,
    humidity_pct: float | None = None,
    altitude_m: float | None = None,
    pregnant: bool = False,
    lactating: bool = False,
    high_protein: bool = False,
    high_fiber: bool = False,
    kidney_disease: bool = False,
    heart_failure: bool = False,
    recent_intake_l_per_day: float | None = None,
    urine_color: int | None = None,
) -> WaterTarget:
    components: list[Component] = []
    assumptions: list[str] = []
    cautions: list[str] = []
    status = "ok"

    key = _ai_key(age_years, sex)
    baseline = AI_TOTAL_WATER_L[key]
    components.append(
        Component(
            "adequate_intake",
            baseline,
            f"EFSA 2010 adequate intake, band {key}",
            "Total water from drinks and food for a typical person of this age and sex.",
        )
    )

    total = baseline

    if age_years >= 18:
        weight_floor = weight_kg * ML_PER_KG_FLOOR / 1000.0
        if weight_floor > baseline:
            components.append(
                Component(
                    "body_weight_floor",
                    weight_floor - baseline,
                    "30 ml per kg per day",
                    f"Applies because {weight_kg:.0f} kg is above the reference body size for the baseline.",
                )
            )
            total = weight_floor

    # --- exercise -------------------------------------------------------
    exercise_l = 0.0
    if activity_minutes > 0:
        rate = _sweat_rate(activity_intensity, temperature_c)
        exercise_l = min(rate * activity_minutes / 60.0, MAX_EXERCISE_ADDITION_L)
        components.append(
            Component(
                "exercise_sweat",
                exercise_l,
                "ACSM 2007 sweat-rate model: 0.4 + 0.6 x intensity + 0.03 x (temperature - 22C) L/h",
                f"{activity_minutes:.0f} min at {activity_intensity} intensity, about {rate:.2f} L/h.",
            )
        )
        total += exercise_l
    elif steps and steps >= 8000:
        incidental = min((steps - 8000) / 10000.0 * 0.35, 0.5)
        components.append(
            Component(
                "daily_movement",
                incidental,
                "Incidental sweat and breathing losses from walking volume",
                f"{steps:.0f} steps today.",
            )
        )
        total += incidental

    # --- climate --------------------------------------------------------
    if temperature_c is not None and temperature_c > 28:
        heat_l = min((temperature_c - 28.0) * 0.045, 0.8)
        components.append(
            Component(
                "heat",
                heat_l,
                "Insensible and sweat losses rise with ambient temperature above 28C",
                f"{temperature_c:.0f}C.",
            )
        )
        total += heat_l

    if humidity_pct is not None and humidity_pct >= 70:
        components.append(
            Component(
                "humidity",
                0.15,
                "High humidity reduces sweat evaporation, so more fluid is lost as drip",
                f"{humidity_pct:.0f}% relative humidity.",
            )
        )
        total += 0.15

    if altitude_m is not None and altitude_m >= 2000:
        altitude_l = min(0.3 + (altitude_m - 2000) / 1000.0 * 0.1, 0.6)
        components.append(
            Component(
                "altitude",
                altitude_l,
                "Higher respiratory water loss and urine output at altitude",
                f"{altitude_m:.0f} m.",
            )
        )
        total += altitude_l

    # --- life stage -----------------------------------------------------
    if pregnant:
        components.append(
            Component(
                "pregnancy",
                PREGNANCY_ADDITION_L,
                "EFSA 2010 pregnancy addition",
                "Follow your doctor's advice if you have swelling or blood-pressure issues.",
            )
        )
        total += PREGNANCY_ADDITION_L
        cautions.append(
            "Pregnancy: this is a general reference, not a personal prescription. Your doctor's target wins."
        )

    if lactating:
        components.append(
            Component(
                "lactation",
                LACTATION_ADDITION_L,
                "EFSA 2010 lactation addition",
                "Milk production is roughly 0.7 L per day of water.",
            )
        )
        total += LACTATION_ADDITION_L

    if high_protein:
        components.append(
            Component("high_protein_diet", 0.2, "Extra water for urea excretion on a high-protein diet", "")
        )
        total += 0.2

    if high_fiber:
        components.append(
            Component("high_fiber_diet", 0.2, "Extra water to keep high fiber moving", "")
        )
        total += 0.2

    if age_years < 1:
        assumptions.append(
            "Under one year, milk (breast or formula) supplies almost all water. Do not give extra water "
            "without a paediatrician's advice."
        )
        cautions.append("Infants: ask a paediatrician before giving water.")

    # --- safety caps ----------------------------------------------------
    if kidney_disease or heart_failure:
        status = "consult_clinician"
        cautions.append(
            "Kidney disease or heart failure changes fluid advice completely: a fluid restriction may be "
            "needed. Do not use this target. Ask your doctor."
        )
        total = baseline  # never inflate for these users

    if total > MAX_TOTAL_WATER_L_PER_DAY:
        cautions.append(
            f"Capped at {MAX_TOTAL_WATER_L_PER_DAY:.1f} L/day: sustained intake above this is not useful "
            "and can dilute blood sodium."
        )
        total = MAX_TOTAL_WATER_L_PER_DAY

    drinking = total * BEVERAGE_SHARE_OF_TOTAL
    components.append(
        Component(
            "food_water_offset",
            -(total - drinking),
            "EFSA/IOM: about 20% of total water comes from food",
            "Drinking target is the total minus what a normal diet already supplies.",
        )
    )

    # --- urine colour ---------------------------------------------------
    if urine_color is not None:
        if urine_color >= 6:
            drinking += 0.5
            cautions.append(
                "Dark urine suggests you are already behind today. Add about 0.5 L over the next few hours, "
                "slowly, not all at once."
            )
        elif urine_color >= 4:
            drinking += 0.25
            assumptions.append("Urine colour 4-5: slightly concentrated, so a small top-up was added.")

    # --- drinking history ----------------------------------------------
    adherence: dict | None = None
    if recent_intake_l_per_day is not None and recent_intake_l_per_day >= 0:
        gap = drinking - recent_intake_l_per_day
        if gap > 0.6:
            paced = min(drinking, recent_intake_l_per_day + 0.5)
            adherence = {
                "recent_average_l": round(recent_intake_l_per_day, 2),
                "gap_l": round(gap, 2),
                "advice": "ramp_up",
                "this_week_target_l": round(paced, 2),
                "note": (
                    "You are well below target. Raising intake by more than about 0.5 L at once mostly "
                    "means more bathroom trips, so this week's target steps up gradually."
                ),
            }
        elif gap < -1.0:
            adherence = {
                "recent_average_l": round(recent_intake_l_per_day, 2),
                "gap_l": round(gap, 2),
                "advice": "above_target",
                "this_week_target_l": round(drinking, 2),
                "note": "You are already drinking more than the estimate. No need to push higher.",
            }
        else:
            adherence = {
                "recent_average_l": round(recent_intake_l_per_day, 2),
                "gap_l": round(gap, 2),
                "advice": "on_track",
                "this_week_target_l": round(drinking, 2),
                "note": "Your recent intake is close to the target.",
            }

    low = max(0.5, drinking - 0.3)
    high = min(drinking + 0.3, MAX_TOTAL_WATER_L_PER_DAY)
    if not assumptions:
        assumptions.append(
            "Assumes a mixed diet (about 20% of water from food), no fever, no vomiting or diarrhoea."
        )
    assumptions.append(
        f"Drink at most about {MAX_DRINKING_RATE_L_PER_HOUR:.1f} L per hour; spread intake through the day."
    )
    if height_cm:
        assumptions.append("Height is accepted for future body-composition features but is not used in this model.")

    return WaterTarget(
        drinking_water_l=drinking,
        total_water_l=total,
        range_l=(low, high),
        components=components,
        assumptions=assumptions,
        cautions=cautions,
        status=status,
        adherence=adherence,
    )


def progress(consumed_ml: float, target: WaterTarget) -> dict:
    """Today's progress against the target, for the app's water card."""

    target_ml = target.drinking_water_l * 1000.0
    pct = 0.0 if target_ml <= 0 else consumed_ml / target_ml * 100.0
    remaining = max(0.0, target_ml - consumed_ml)
    if pct >= 100:
        state = "done"
    elif pct >= 60:
        state = "on_track"
    elif pct >= 30:
        state = "behind"
    else:
        state = "low"
    return {
        "consumed_ml": round(consumed_ml),
        "target_ml": round(target_ml),
        "remaining_ml": round(remaining),
        "percent": round(min(pct, 200.0), 1),
        "state": state,
        "message_ar": {
            "done": "خلصت هدف المية النهاردة.",
            "on_track": "ماشي كويس، كمّل.",
            "behind": "لسه محتاج تشرب كوبايتين كمان.",
            "low": "شربت قليل جداً النهاردة، ابدأ بكوباية دلوقتي.",
        }[state],
        "message_en": {
            "done": "You hit today's water target.",
            "on_track": "On track, keep going.",
            "behind": "A bit behind, two more glasses would catch you up.",
            "low": "Very low so far today. Start with one glass now.",
        }[state],
    }
