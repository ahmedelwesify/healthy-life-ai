"""Egyptian Arabic voice-log parsing.

The hard part of voice logging is not the transcription, it is turning "أكلت نص طبق
كشري وشربت كوبايتين" into a dish id, a portion and a water volume. That work happens
here, in pure Python with no model, so it can be tested exhaustively and so the same
code handles typed text, which is what the app can fall back to when a phone cannot
record.

Handles: Egyptian colloquial verbs, Arabic-Indic digits, numbers written as words
(واحد .. عشرة, عشرين, نص, ربع, كوبايتين, كوبين), portion words (طبق, ساندوتش, كوباية,
لتر, مل), and both "أكلت" and "شربت" in one sentence.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.data.catalog import search_scored

ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")

EAT_WORDS = ("اكلت", "أكلت", "كلت", "اكل", "أكل", "فطرت", "اتغديت", "اتعشيت", "تغديت", "تعشيت", "ate", "eat", "had")
DRINK_WORDS = ("شربت", "شرب", "دخلت", "drank", "drink", "had water")

# Numbers as words, Egyptian pronunciation first.
NUMBER_WORDS: dict[str, float] = {
    "نص": 0.5, "نصف": 0.5, "ربع": 0.25, "تلت": 1 / 3, "ثلت": 1 / 3,
    "واحد": 1, "واحدة": 1, "اتنين": 2, "اثنين": 2, "اتنتين": 2, "تنين": 2,
    "تلاتة": 3, "ثلاثة": 3, "تلات": 3, "اربع": 4, "اربعة": 4, "أربعة": 4,
    "خمسة": 5, "خمس": 5, "ستة": 6, "ست": 6, "سبعة": 7, "سبع": 7,
    "تمانية": 8, "ثمانية": 8, "تسعة": 9, "تسع": 9, "عشرة": 10, "عشر": 10,
    "عشرين": 20, "تلاتين": 30, "ثلاثين": 30,
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "half": 0.5, "quarter": 0.25,
}

# Dual forms carry the number inside the word.
DUAL_WORDS: dict[str, float] = {"كوبايتين": 2, "كوبين": 2, "لترين": 2, "طبقين": 2, "ساندوتشين": 2, "كوبايتن": 2}

UNIT_ML: dict[str, float] = {
    "لتر": 1000, "liter": 1000, "litre": 1000, "l": 1000,
    "مل": 1, "ملي": 1, "ml": 1, "مليلتر": 1,
    "كوباية": 250, "كوبايه": 250, "كوب": 250, "glass": 250, "cup": 250,
    "كبايه": 250, "مج": 250,
    "قزازة": 600, "بريزة": 330, "ازازة": 600, "can": 330, "bottle": 600,
}

PORTION_MULTIPLIER: dict[str, float] = {
    "نص طبق": 0.5, "نصف طبق": 0.5, "طبق صغير": 0.7, "طبق كبير": 1.3,
    "ساندوتش": 0.6, "ساندوتشين": 1.2, "حتة": 0.5, "حته": 0.5, "لقمة": 0.2,
}


@dataclass
class ParsedLog:
    action: str  # meal | water | unknown
    dish_id: str | None = None
    dish_name: str | None = None
    grams: float | None = None
    ml: float | None = None
    quantity_source: str | None = None  # spoken | default | unit
    confidence: float = 0.0
    needs_clarification: bool = False
    message_ar: str = ""
    message_en: str = ""
    matched: list[str] = field(default_factory=list)
    # Nutrition for the portion above, in the same shape /food/predict returns.
    # None for water and for anything the parser could not name.
    nutrition: dict | None = None

    def as_dict(self) -> dict:
        return {
            "action": self.action,
            "dish_id": self.dish_id,
            "dish_name": self.dish_name,
            "grams": self.grams,
            "ml": self.ml,
            "quantity_source": self.quantity_source,
            "confidence": round(self.confidence, 2),
            "needs_clarification": self.needs_clarification,
            "message_ar": self.message_ar,
            "message_en": self.message_en,
            "matched": self.matched,
            "nutrition": self.nutrition,
        }


def normalize(text: str) -> str:
    text = text.translate(ARABIC_DIGITS).lower()
    for src, dst in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ى", "ي"), ("ة", "ه"), ("ؤ", "و"), ("ئ", "ي")):
        text = text.replace(src, dst)
    return re.sub(r"\s+", " ", text).strip()


def _number_near(tokens: list[str], index: int) -> float | None:
    """Look one or two tokens around a unit for a spoken quantity."""

    for offset in (-1, -2, 1):
        position = index + offset
        if 0 <= position < len(tokens):
            token = tokens[position]
            if token in DUAL_WORDS:
                return DUAL_WORDS[token]
            if token in NUMBER_WORDS:
                return NUMBER_WORDS[token]
            try:
                return float(token)
            except ValueError:
                continue
    return None


def parse_water(text: str) -> ParsedLog | None:
    tokens = normalize(text).split()
    for index, token in enumerate(tokens):
        if token in {"لتر", "liter", "litre", "مل", "ملي", "ml", "مليلتر"}:
            quantity = _number_near(tokens, index)
            unit_ml = UNIT_ML.get(token, 1000)
            if quantity is None:
                # "شربت لتر" means a whole litre; "شربت مل" alone is meaningless.
                if token in {"مل", "ملي", "ml"}:
                    continue
                quantity, source = 1.0, "default"
            else:
                source = "spoken"
            ml = quantity * unit_ml
            return ParsedLog(
                action="water",
                ml=round(ml),
                quantity_source=source,
                confidence=0.9 if source == "spoken" else 0.6,
                message_ar=f"سجلت {round(ml)} مل مية.",
                message_en=f"Logged {round(ml)} ml of water.",
                matched=[token],
            )
        if token in DUAL_WORDS and any(unit in token for unit in ("كوب", "لتر", "ازاز", "قزاز")):
            base = 250 if "كوب" in token else (1000 if "لتر" in token else 600)
            ml = DUAL_WORDS[token] * base
            return ParsedLog(
                action="water",
                ml=round(ml),
                quantity_source="spoken",
                confidence=0.85,
                message_ar=f"سجلت {round(ml)} مل مية.",
                message_en=f"Logged {round(ml)} ml of water.",
                matched=[token],
            )
        if token in {"كوباية", "كوبايه", "كوب", "كبايه", "مج", "glass", "cup", "قزازة", "بريزة", "ازازة", "can", "bottle"}:
            quantity = _number_near(tokens, index)
            if quantity is None:
                # "كوبايتين" style dual form
                quantity = DUAL_WORDS.get(token, 1.0)
                source = "spoken" if token in DUAL_WORDS else "default"
            else:
                source = "spoken"
            ml = quantity * UNIT_ML[token]
            return ParsedLog(
                action="water",
                ml=round(ml),
                quantity_source=source,
                confidence=0.85,
                message_ar=f"سجلت {round(ml)} مل مية.",
                message_en=f"Logged {round(ml)} ml of water.",
                matched=[token],
            )
    return None


def parse_meal(text: str) -> ParsedLog | None:
    normalized = normalize(text)
    scored = [(score, dish) for score, dish in search_scored(normalized, limit=4) if score >= 2.0]
    if not scored:
        return None

    # When two dishes are named ("فول وطعمية"), the one spoken first is usually the
    # main item, so position in the sentence breaks the tie.
    def _position(item):
        _, candidate = item
        positions = []
        for name in (candidate.name_ar, candidate.name_en):
            index = normalized.find(normalize(name))
            if index >= 0:
                positions.append(index)
            for token in normalize(name).split():
                token_index = normalized.find(token)
                if len(token) > 2 and token_index >= 0:
                    positions.append(token_index)
        return min(positions) if positions else 10_000

    scored.sort(key=lambda item: (-item[0], _position(item)))
    score, dish = scored[0]


    multiplier = 1.0
    source = "default"
    matched = [dish.id]
    for phrase, value in PORTION_MULTIPLIER.items():
        if phrase in normalized:
            multiplier = value
            source = "spoken"
            matched.append(phrase)
            break
    if source == "default":
        # "طبقين كشري", "نص" anywhere near the dish
        tokens = normalized.split()
        for token in tokens:
            if token in DUAL_WORDS:
                multiplier = DUAL_WORDS[token] * 0.9
                source = "spoken"
                matched.append(token)
                break
            if token in {"نص", "نصف"}:
                multiplier = 0.5
                source = "spoken"
                matched.append(token)
                break

    grams = round(dish.typical_portion_g * multiplier)
    confidence = 0.85 if score >= 3.0 else 0.7
    return ParsedLog(
        action="meal",
        dish_id=dish.id,
        dish_name=dish.name_en,
        grams=grams,
        quantity_source=source,
        confidence=confidence,
        message_ar=f"سجلت {dish.name_ar} حوالي {grams} جرام.",
        message_en=f"Logged {dish.name_en}, about {grams} g.",
        matched=matched,
        # The catalog already holds per-100 g numbers for every dish it can name,
        # so a caller never has to guess calories for a meal it parsed.
        nutrition=dish.nutrition(grams),
    )


def parse(text: str) -> ParsedLog:
    """Parse one utterance into a meal log, a water log, or a clarification request."""

    normalized = normalize(text)
    if not normalized:
        return ParsedLog(
            action="unknown",
            needs_clarification=True,
            message_ar="مسعتش حاجة، جرب تاني.",
            message_en="I did not catch that, try again.",
        )

    tokens = normalized.split()
    wants_drink = any(word in tokens for word in DRINK_WORDS)
    wants_eat = any(word in tokens for word in EAT_WORDS)

    water = parse_water(normalized)
    meal = parse_meal(normalized)

    if meal and water:
        # Both in one sentence: log the meal and tell the user to log the water
        # separately, rather than silently dropping half the sentence.
        meal.needs_clarification = True
        meal.message_ar += " سمعت كلام عن المية كمان، سجله لوحده."
        meal.message_en += " I also heard water; log that separately."
        return meal
    if meal and (wants_eat or not water):
        return meal
    if water:
        return water
    if wants_drink:
        # "شربت مية" with no quantity: one glass, flagged as an assumption.
        return ParsedLog(
            action="water",
            ml=250,
            quantity_source="default",
            confidence=0.5,
            message_ar="سجلت كوباية مية (250 مل). قولي الكمية لو مختلفة.",
            message_en="Logged one glass of water (250 ml). Tell me the amount if it was different.",
            matched=["مية"],
        )

    return ParsedLog(
        action="unknown",
        needs_clarification=True,
        confidence=0.2,
        message_ar="مش فاهم أكلت إيه. قولي مثلاً: أكلت طبق كشري، أو شربت نص لتر مية.",
        message_en="I could not tell what you ate. Try: I ate a plate of koshari, or I drank half a litre of water.",
    )
