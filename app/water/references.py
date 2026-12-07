"""Published reference values the hydration model is built on.

Keeping the numbers in one module makes them auditable: every adjustment in
``model.py`` points back to an entry here, and every API response can return the
list, so a reviewer can check the model against the literature instead of
trusting a black box.

The model deliberately does NOT predict "how much water people drink" the way the
team's earlier NHANES regression did (that model had R2 about 0.095, because what
people drink is mostly habit). It estimates a *need* and shows its work.
"""

from __future__ import annotations

REFERENCES: list[dict] = [
    {
        "id": "efsa_2010",
        "title": "EFSA Panel on Dietetic Products: Scientific Opinion on Dietary Reference Values for water",
        "year": 2010,
        "url": "https://www.efsa.europa.eu/en/efsajournal/pub/1459",
        "used_for": "Adequate intake of total water by age and sex; +0.3 L pregnancy, +0.7 L lactation; food supplies about 20% of total water.",
    },
    {
        "id": "iom_2004",
        "title": "Institute of Medicine: Dietary Reference Intakes for Water, Potassium, Sodium, Chloride and Sulfate",
        "year": 2004,
        "url": "https://nap.nationalacademies.org/catalog/10925/dietary-reference-intakes-for-water-potassium-sodium-chloride-and-sulfate",
        "used_for": "Total water adequate intake for adults (3.7 L men, 2.7 L women including food) and the note that beverages are about 80% of total intake.",
    },
    {
        "id": "acsm_2007",
        "title": "ACSM Position Stand: Exercise and Fluid Replacement",
        "year": 2007,
        "url": "https://journals.lww.com/acsm-msse/fulltext/2007/02000/exercise_and_fluid_replacement.22.aspx",
        "used_for": "Sweat rates of roughly 0.5-2.0 L per hour depending on intensity and heat; drinking above about 1 L per hour risks hyponatremia.",
    },
    {
        "id": "nam_hydration",
        "title": "National Academy of Medicine: hydration and urine colour guidance",
        "year": 2005,
        "url": "https://www.ncbi.nlm.nih.gov/books/NBK545857/",
        "used_for": "Urine colour as a practical hydration screen (pale straw = well hydrated).",
    },
]

# Adequate intake of TOTAL water (drinks + food) in litres per day, EFSA 2010.
AI_TOTAL_WATER_L: dict[str, float] = {
    "infant_0_1": 0.8,
    "child_1_3": 1.3,
    "child_4_8": 1.6,
    "child_9_13_male": 2.1,
    "child_9_13_female": 1.9,
    "teen_14_18_male": 2.5,
    "teen_14_18_female": 2.0,
    "adult_male": 2.5,
    "adult_female": 2.0,
}

PREGNANCY_ADDITION_L = 0.3
LACTATION_ADDITION_L = 0.7

# EFSA/IOM: about 20% of total water comes from food, so drinks are ~80%.
BEVERAGE_SHARE_OF_TOTAL = 0.8

# Clinical rule of thumb used as a floor for large bodies: 30 ml per kg per day.
ML_PER_KG_FLOOR = 30.0

# Safety limits for healthy adults. ACSM: gastric emptying and kidney excretion
# top out near 1 L per hour; sustained intake above ~4 L/day is not useful and
# can dilute sodium.
MAX_DRINKING_RATE_L_PER_HOUR = 1.0
MAX_TOTAL_WATER_L_PER_DAY = 4.0

# Sweat rate model: litres per hour.
SWEAT_BASE_L_PER_HOUR = 0.40
SWEAT_PER_INTENSITY = 0.60
SWEAT_PER_DEGREE_ABOVE_22C = 0.03
MAX_EXERCISE_ADDITION_L = 2.5

INTENSITY_FACTORS: dict[str, float] = {
    "rest": 0.0,
    "light": 0.25,
    "moderate": 0.50,
    "vigorous": 0.85,
    "very_vigorous": 1.0,
}
