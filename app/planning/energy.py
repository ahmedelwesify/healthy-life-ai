"""Energy and macro targets.

Mifflin-St Jeor for resting energy, an activity multiplier for total daily
expenditure, a goal adjustment, and macro targets with a protein floor. All
constants are named so the numbers can be defended in a viva.
"""

from __future__ import annotations

from dataclasses import dataclass

ACTIVITY_FACTORS = {
    "sedentary": 1.2,
    "light": 1.375,
    "moderate": 1.55,
    "active": 1.725,
    "very_active": 1.9,
}

GOAL_DELTA_KCAL = {"lose": -500, "maintain": 0, "gain": 300}

# Never plan below these without medical supervision.
MIN_KCAL = {"male": 1500.0, "female": 1200.0}

# The app's own backend owns the profile targets, so these constants follow its
# convention rather than a second opinion: 2.0 g of protein per kg of body weight
# and 25% of calories from fat, whatever the goal. The two services must agree to
# the gram, or the plan screen and the AI's daily plan show different numbers for
# the same person.
PROTEIN_G_PER_KG = {"lose": 2.0, "maintain": 2.0, "gain": 2.0}
FAT_SHARE_OF_KCAL = 0.25
MIN_FAT_G_PER_KG = 0.6
KCAL_PER_KG_FAT = 7700.0


@dataclass(frozen=True)
class Targets:
    bmr_kcal: float
    tdee_kcal: float
    target_kcal: float
    protein_g: float
    fat_g: float
    carbs_g: float
    fiber_g: float
    bmi: float | None
    bmi_category: str | None
    healthy_weight_range_kg: tuple[float, float] | None
    expected_rate_kg_per_week: float
    notes: list[str]

    def as_dict(self) -> dict:
        return {
            "bmr_kcal": round(self.bmr_kcal),
            "tdee_kcal": round(self.tdee_kcal),
            "target_kcal": round(self.target_kcal),
            "protein_g": round(self.protein_g),
            "fat_g": round(self.fat_g),
            "carbs_g": round(self.carbs_g),
            "fiber_g": round(self.fiber_g),
            "bmi": None if self.bmi is None else round(self.bmi, 1),
            "bmi_category": self.bmi_category,
            "healthy_weight_range_kg": None
            if self.healthy_weight_range_kg is None
            else [round(self.healthy_weight_range_kg[0], 1), round(self.healthy_weight_range_kg[1], 1)],
            "expected_rate_kg_per_week": round(self.expected_rate_kg_per_week, 2),
            "notes": self.notes,
        }


def _bmi_category(bmi: float) -> str:
    if bmi < 18.5:
        return "underweight"
    if bmi < 25:
        return "normal"
    if bmi < 30:
        return "overweight"
    return "obese"


def compute(
    *,
    weight_kg: float,
    height_cm: float,
    age_years: float,
    sex: str = "male",
    activity_level: str = "moderate",
    goal: str = "lose",
) -> Targets:
    sex_key = "female" if sex.lower().startswith(("f", "أن", "ان")) else "male"
    bmr = 10 * weight_kg + 6.25 * height_cm - 5 * age_years + (5 if sex_key == "male" else -161)
    factor = ACTIVITY_FACTORS.get(activity_level.lower(), 1.55)
    tdee = bmr * factor

    notes: list[str] = []
    goal_key = goal if goal in GOAL_DELTA_KCAL else "maintain"
    raw_target = tdee + GOAL_DELTA_KCAL[goal_key]
    floor = MIN_KCAL[sex_key]
    if raw_target < floor:
        notes.append(
            f"Target raised to {floor:.0f} kcal: below that it is very hard to cover protein, vitamins and "
            "minerals, so the deficit comes from activity instead."
        )
        raw_target = floor
    target_kcal = raw_target

    bmi = weight_kg / ((height_cm / 100.0) ** 2)
    healthy = (18.5 * (height_cm / 100.0) ** 2, 24.9 * (height_cm / 100.0) ** 2)
    if bmi >= 30:
        notes.append(
            "BMI above 30: a doctor should review the plan, and protein is set on lean body mass in clinical "
            "practice. Use this as a starting point only."
        )
    if bmi < 18.5 and goal_key == "lose":
        notes.append("BMI under 18.5: losing more weight is not advised. The plan aims at maintenance or gain.")

    protein_g = PROTEIN_G_PER_KG[goal_key] * weight_kg
    fat_g = max(target_kcal * FAT_SHARE_OF_KCAL / 9.0, MIN_FAT_G_PER_KG * weight_kg)

    # Protein, fat and carbs have to add up to the calorie target, not past it.
    # At a high bodyweight the protein target and the fat minimum pass the target
    # on their own, so fat gives way first (it can run lower than protein safely),
    # and protein is trimmed only once fat already sits on its minimum.
    fat_floor_kcal = MIN_FAT_G_PER_KG * weight_kg * 9.0
    if protein_g * 4.0 + fat_g * 9.0 > target_kcal:
        room_after_protein = target_kcal - protein_g * 4.0
        if room_after_protein >= fat_floor_kcal:
            fat_g = room_after_protein / 9.0
            notes.append(
                f"Fat set to {fat_g:.0f} g: at {weight_kg:.0f} kg the protein target leaves exactly that much room "
                "in the calorie target."
            )
        else:
            fat_g = MIN_FAT_G_PER_KG * weight_kg
            protein_g = max(target_kcal - fat_floor_kcal, 0.0) / 4.0
            notes.append(
                f"Protein set to {protein_g:.0f} g: at {weight_kg:.0f} kg protein at the goal's ratio and fat at "
                f"{MIN_FAT_G_PER_KG:.1f} g/kg do not fit {target_kcal:.0f} kcal together."
            )

    # Carbs take exactly what protein and fat leave. The 50 g comfort minimum
    # that used to sit here pushed the three macros past the calorie target
    # whenever protein and fat left less than 200 kcal, so it is gone.
    remaining_kcal = target_kcal - protein_g * 4.0 - fat_g * 9.0
    carbs_g = max(remaining_kcal / 4.0, 0.0)
    fiber_g = 14.0 * target_kcal / 1000.0

    expected_rate = (target_kcal - tdee) * 7.0 / KCAL_PER_KG_FAT

    return Targets(
        bmr_kcal=bmr,
        tdee_kcal=tdee,
        target_kcal=target_kcal,
        protein_g=protein_g,
        fat_g=fat_g,
        carbs_g=carbs_g,
        fiber_g=fiber_g,
        bmi=bmi,
        bmi_category=_bmi_category(bmi),
        healthy_weight_range_kg=healthy,
        expected_rate_kg_per_week=expected_rate,
        notes=notes,
    )
