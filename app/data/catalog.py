"""The dish catalog: one row per dish with nutrition per 100 g and CLIP prompts.

Numbers come from three kinds of source, recorded per row in ``basis``:

* ``usda``    - USDA FoodData Central values for the generic food
* ``dextra``  - DEXTRA's published Egyptian dish calories (the same reference the
                team's earlier food model used)
* ``recipe-estimate`` - computed from a typical Egyptian recipe's ingredients;
                treat as an estimate, not a lab measurement

``docs/NUTRITION_SOURCES.md`` explains how each row was derived and which rows are
estimates. Nothing here is a medical measurement.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent
CATALOG_PATH = DATA_DIR / "dishes.csv"


@dataclass(frozen=True)
class Dish:
    id: str
    name_en: str
    name_ar: str
    category: str
    cuisine: str
    tags: tuple[str, ...]
    kcal_100g: float
    protein_100g: float
    carbs_100g: float
    fat_100g: float
    fiber_100g: float
    sugar_100g: float
    sodium_mg_100g: float
    typical_portion_g: float
    portion_unit: str
    prompt_en: str
    prompt_ar: str
    basis: str
    source_name: str
    source_url: str

    @property
    def is_fried(self) -> bool:
        return "fried" in self.tags

    def nutrition(self, grams: float) -> dict[str, float]:
        factor = grams / 100.0
        return {
            "grams": round(grams, 1),
            "kcal": round(self.kcal_100g * factor, 1),
            "protein_g": round(self.protein_100g * factor, 1),
            "carbs_g": round(self.carbs_100g * factor, 1),
            "fat_g": round(self.fat_100g * factor, 1),
            "fiber_g": round(self.fiber_100g * factor, 1),
            "sugar_g": round(self.sugar_100g * factor, 1),
            "sodium_mg": round(self.sodium_mg_100g * factor, 1),
        }


def _load() -> dict[str, Dish]:
    dishes: dict[str, Dish] = {}
    with CATALOG_PATH.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            dish = Dish(
                id=row["id"],
                name_en=row["name_en"],
                name_ar=row["name_ar"],
                category=row["category"],
                cuisine=row["cuisine"],
                tags=tuple(t for t in row["tags"].split(";") if t),
                kcal_100g=float(row["kcal_100g"]),
                protein_100g=float(row["protein_100g"]),
                carbs_100g=float(row["carbs_100g"]),
                fat_100g=float(row["fat_100g"]),
                fiber_100g=float(row["fiber_100g"]),
                sugar_100g=float(row["sugar_100g"]),
                sodium_mg_100g=float(row["sodium_mg_100g"]),
                typical_portion_g=float(row["typical_portion_g"]),
                portion_unit=row["portion_unit"],
                prompt_en=row["prompt_en"],
                prompt_ar=row["prompt_ar"],
                basis=row["basis"],
                source_name=row["source_name"],
                source_url=row["source_url"],
            )
            dishes[dish.id] = dish
    if not dishes:
        raise RuntimeError(f"Dish catalog is empty: {CATALOG_PATH}")
    return dishes


@lru_cache(maxsize=1)
def all_dishes() -> dict[str, Dish]:
    return _load()


# Ids the earlier nine-dish service used for dishes that are in this catalog under
# another id. The Angular app still ships a few of them in its correction list, so
# they resolve here instead of failing with a 422; every response still carries the
# canonical catalog id.
LEGACY_DISH_IDS: dict[str, str] = {"fattah_beef": "fattah"}


def get_dish(dish_id: str) -> Dish | None:
    dishes = all_dishes()
    dish = dishes.get(dish_id)
    if dish is None and dish_id:
        dish = dishes.get(LEGACY_DISH_IDS.get(dish_id, ""))
    return dish


def by_category(category: str) -> list[Dish]:
    return [d for d in all_dishes().values() if d.category == category]


def _normalize(text: str) -> str:
    text = text.lower().strip()
    for src, dst in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ى", "ي"), ("ة", "ه"), ("ؤ", "و"), ("ئ", "ي")):
        text = text.replace(src, dst)
    return text


AR_PREFIXES = ("وال", "بال", "كال", "فال", "لل", "ال", "و", "ب", "ك", "ف")


def _tokens(text: str) -> list[str]:
    """Tokens plus Arabic-prefix-stripped variants, so "الكشري" finds "كشري"."""

    out: list[str] = []
    for raw in _normalize(text).replace("_", " ").split():
        raw = raw.strip("؟?!.,،:;\"'()")
        if len(raw) < 2:
            continue
        out.append(raw)
        for prefix in AR_PREFIXES:
            if raw.startswith(prefix) and len(raw) - len(prefix) > 2:
                out.append(raw[len(prefix) :])
                break
    return out


def _score_dishes(query: str) -> list[tuple[float, Dish, int, int]]:
    """Score, dish, how many of the question's tokens hit the dish's name, name length.

    A full-phrase hit scores 3; a token that matches a dish name scores 2; a token
    that only matches a tag or category scores 0.75.
    """

    q = _normalize(query).strip(" ؟?!.,،")
    if not q:
        return []
    query_tokens = _tokens(query)
    scored: list[tuple[float, Dish, int, int]] = []
    for dish in all_dishes().values():
        name = _normalize(dish.name_en + " " + dish.name_ar)
        haystack = _normalize(
            " ".join([dish.name_en, dish.name_ar, dish.category, dish.cuisine, " ".join(dish.tags)])
        )
        score = 0.0
        if len(q) > 2 and q in haystack:
            score += 3.0
        name_hits = 0
        for token in query_tokens:
            if token in _tokens(name):
                score += 2.0
                name_hits += 1
            elif token in haystack:
                score += 0.75
        if score:
            # Prefer dishes whose own name matched, then the more specific (shorter) name,
            # so "رز وفراخ" does not land on "شاورما فراخ".
            scored.append((round(score, 2) + 0.1 * name_hits, dish, name_hits, len(name)))
    scored.sort(key=lambda item: (-item[0], item[3], item[1].name_en))
    return scored


def search_scored(query: str, limit: int = 10) -> list[tuple[float, Dish]]:
    """Rank the catalog against a free-text query, bilingual."""

    return [(score, dish) for score, dish, _, _ in _score_dishes(query)[:limit]]


def search_named(query: str, limit: int = 10) -> list[tuple[float, Dish]]:
    """Only the dishes the question actually names.

    Tag hits alone can add up past the "this dish was named" score: "عندي سكر،
    أعمل دايت إيه؟" reached 2.25 on three tag matches and was answered as a plate
    of tea with sugar. A dish counts here only when one of its own name words was
    in the question.
    """

    return [(score, dish) for score, dish, name_hits, _ in _score_dishes(query) if name_hits][:limit]


def search(query: str, limit: int = 10) -> list[Dish]:
    return [dish for _, dish in search_scored(query, limit)]
