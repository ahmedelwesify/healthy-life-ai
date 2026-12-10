"""Egyptian Arabic voice-log parsing.

The hard part of voice logging is not the transcription, it is turning "أكلت نص طبق
كشري وشربت كوبايتين" into a dish id, a portion and a water volume. That work happens
here, in pure Python with no model, so it can be tested exhaustively and so the same
code handles typed text, which is what the app can fall back to when a phone cannot
record.

Handles: Egyptian colloquial verbs, Arabic-Indic digits, numbers written as words
(واحد .. عشرة, عشرين, نص, ربع, كوبايتين, كوبين), portion words (طبق, ساندوتش, كوباية,
لتر, مل), and both "أكلت" and "شربت" in one sentence.

A sentence can name more than one food ("اكلت طعمية وعيش وفول") and every food named
is returned in ``items``. A quantity is only marked as spoken when the sentence
actually gave one; otherwise the portion is the catalog's typical portion, flagged
as an estimate with its basis, so nothing is presented as the user's own number.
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
    # Last, so the more specific phrases above win: "طبق" on its own is one
    # typical plate, which is what the catalog's portion already is.
    "طبق": 1.0, "plate": 1.0, "bowl": 1.0,
}


@dataclass
class ParsedItem:
    """One food named in the sentence, with the portion that goes with it."""

    dish_id: str
    name_ar: str
    name_en: str
    grams: float
    # spoken: the sentence gave a quantity or portion. estimate: it did not, so
    # this is the catalog's typical portion and the caller must show it as one.
    quantity_source: str
    quantity_basis: str
    nutrition: dict

    @property
    def is_estimate(self) -> bool:
        return self.quantity_source != "spoken"

    def as_dict(self) -> dict:
        return {
            "dish_id": self.dish_id,
            "dish_name": self.name_en,
            "dish_name_ar": self.name_ar,
            "grams": self.grams,
            "quantity_source": self.quantity_source,
            "quantity_basis": self.quantity_basis,
            "quantity_is_estimate": self.is_estimate,
            "nutrition": self.nutrition,
        }


@dataclass
class ParsedLog:
    action: str  # meal | water | unknown
    # The first food named, kept at the top level so an existing client that reads
    # one dish keeps working. ``items`` holds every food the sentence named.
    dish_id: str | None = None
    dish_name: str | None = None
    grams: float | None = None
    ml: float | None = None
    quantity_source: str | None = None  # spoken | estimate | default
    quantity_basis: str | None = None
    quantity_is_estimate: bool = False
    confidence: float = 0.0
    needs_clarification: bool = False
    message_ar: str = ""
    message_en: str = ""
    matched: list[str] = field(default_factory=list)
    # Nutrition for the portion above, in the same shape /food/predict returns.
    # None for water and for anything the parser could not name.
    nutrition: dict | None = None
    items: list[ParsedItem] = field(default_factory=list)
    totals: dict | None = None

    def as_dict(self) -> dict:
        return {
            "action": self.action,
            "dish_id": self.dish_id,
            "dish_name": self.dish_name,
            "grams": self.grams,
            "ml": self.ml,
            "quantity_source": self.quantity_source,
            "quantity_basis": self.quantity_basis,
            "quantity_is_estimate": self.quantity_is_estimate,
            "confidence": round(self.confidence, 2),
            "needs_clarification": self.needs_clarification,
            "message_ar": self.message_ar,
            "message_en": self.message_en,
            "matched": self.matched,
            "nutrition": self.nutrition,
            "items": [item.as_dict() for item in self.items],
            "totals": self.totals,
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


def _named_dishes(normalized: str, tokens: list[str]):
    """Every catalog dish the sentence names, in the order it was spoken."""

    found: list[tuple[int, object]] = []
    seen: set[str] = set()
    for score, dish in search_scored(normalized, limit=12):
        if score < 2.0 or dish.id in seen:
            continue
        position: int | None = None
        for name in (dish.name_ar, dish.name_en):
            normalised_name = normalize(name)
            if normalised_name and normalised_name in normalized:
                first = normalised_name.split()[0]
                position = tokens.index(first) if first in tokens else normalized.find(normalised_name)
                break
        if position is None:
            # A short form, and possibly with a conjunction stuck to it: "وعيش" for
            # "عيش بلدي", "وفول" for "فول مدمس".
            for name in (dish.name_ar, dish.name_en):
                for piece in normalize(name).split():
                    if len(piece) <= 2:
                        continue
                    for index, token in enumerate(tokens):
                        if piece in token:
                            position = index
                            break
                    if position is not None:
                        break
                if position is not None:
                    break
        if position is None:
            continue
        seen.add(dish.id)
        found.append((position, dish))
    found.sort(key=lambda item: item[0])
    return found


def _portion(tokens: list[str], index: int, lower: int, upper: int) -> tuple[float, str, str]:
    """The multiplier for one dish, and where it came from.

    Returns (multiplier, source, basis). ``source`` is "spoken" only when the
    sentence itself carried a quantity or a portion word for this dish; otherwise
    the caller must present the result as an estimate.
    """

    window = tokens[max(lower, index - 4) : min(upper, index + 3)]
    # Dual forms carry the number inside the word ("طبقين" = two plates), so they
    # are read before the phrase list, where "طبق" would otherwise match them.
    for token in window:
        if token in DUAL_WORDS:
            return DUAL_WORDS[token] * 0.9, "spoken", f"قال: {token}"
    for phrase, value in PORTION_MULTIPLIER.items():
        words = phrase.split()
        if len(words) == 1:
            if words[0] in window:
                return value, "spoken", f"قال: {phrase}"
            continue
        for start in range(len(window) - len(words) + 1):
            if window[start : start + len(words)] == words:
                return value, "spoken", f"قال: {phrase}"
    for token in window:
        if token in {"نص", "نصف"}:
            return 0.5, "spoken", "قال: نص"
        if token in NUMBER_WORDS:
            return NUMBER_WORDS[token], "spoken", f"قال: {token}"
    return 1.0, "estimate", "الحصة المعتادة في الكتالوج، مش رقم قاله المستخدم"


def _join_items(items: list[ParsedItem], lang: str) -> str:
    parts = []
    for item in items:
        name = item.name_ar if lang == "ar" else item.name_en
        grams = f"{item.grams:.0f}"
        if item.is_estimate:
            parts.append(f"{name} (تقديري {grams} جرام)" if lang == "ar" else f"{name} (estimated {grams} g)")
        else:
            parts.append(f"{name} ({item.quantity_basis.replace('قال: ', '')}، {grams} جرام)" if lang == "ar" else f"{name} ({grams} g, as you said)")
    return "، ".join(parts) if lang == "ar" else ", ".join(parts)


def parse_meal(text: str) -> ParsedLog | None:
    normalized = normalize(text)
    tokens = normalized.split()
    named = _named_dishes(normalized, tokens)
    if not named:
        return None

    items: list[ParsedItem] = []
    matched: list[str] = []
    for order, (position, dish) in enumerate(named):
        lower = named[order - 1][0] + 1 if order else 0
        upper = named[order + 1][0] if order + 1 < len(named) else len(tokens)
        multiplier, source, basis = _portion(tokens, position, lower, upper)
        grams = float(round(dish.typical_portion_g * multiplier))
        items.append(
            ParsedItem(
                dish_id=dish.id,
                name_ar=dish.name_ar,
                name_en=dish.name_en,
                grams=grams,
                quantity_source=source,
                quantity_basis=basis,
                nutrition=dish.nutrition(grams),
            )
        )
        matched.append(dish.id)
        if source == "spoken":
            matched.append(basis.replace("قال: ", ""))

    totals = {
        key: round(sum(item.nutrition[key] for item in items), 1)
        for key in ("grams", "kcal", "protein_g", "carbs_g", "fat_g", "fiber_g", "sugar_g", "sodium_mg")
    }
    estimates = [item for item in items if item.is_estimate]

    if len(items) == 1:
        item = items[0]
        if item.is_estimate:
            message_ar = (
                f"سجلت {item.name_ar}، والوزن تقديري {item.grams:.0f} جرام "
                f"(الحصة المعتادة في الكتالوج). عدّله لو الكمية مختلفة."
            )
            message_en = (
                f"Logged {item.name_en}, estimated at {item.grams:.0f} g "
                f"(the catalog's typical portion). Correct it if your portion was different."
            )
        else:
            message_ar = f"سجلت {item.name_ar} {item.grams:.0f} جرام."
            message_en = f"Logged {item.name_en}, {item.grams:.0f} g."
    else:
        count = len(items)
        message_ar = f"سجلت {count} أكلات: {_join_items(items, 'ar')}."
        message_en = f"Logged {count} foods: {_join_items(items, 'en')}."
        if estimates:
            message_ar += " اللي مكتوب جنبه «تقديري» وزنه من الحصة المعتادة في الكتالوج، مش رقم قلته؛ عدّله لو مختلف."
            message_en += (
                " The ones marked estimated use the catalog's typical portion, not a number you said; "
                "correct any that were different."
            )

    first = items[0]
    return ParsedLog(
        action="meal",
        dish_id=first.dish_id,
        dish_name=first.name_en,
        grams=first.grams,
        quantity_source=first.quantity_source,
        quantity_basis=first.quantity_basis,
        quantity_is_estimate=first.is_estimate,
        confidence=0.85 if len(items) == 1 else 0.8,
        message_ar=message_ar,
        message_en=message_en,
        matched=matched,
        nutrition=first.nutrition,
        items=items,
        totals=totals,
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
