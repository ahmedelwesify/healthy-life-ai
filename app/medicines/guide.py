"""Matching a symptom to common over-the-counter options.

Two rules hold the whole feature together:

* it never prescribes: no dose, no "take this", no treatment plan, and
* it never answers a question that needs a prescription. Anything in
  :data:`app.data.medicines.PRESCRIPTION_PATTERNS` is a doctor's question, and
  the answer says so.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from app.data.medicines import CATEGORIES, NEEDS, PRESCRIPTION_PATTERNS, Need

SAFETY_AR = (
    "الدليل ده بيشرح الأدوية الشائعة اللي بتتصرف من غير وصفة وبتستخدم في إيه، ومش بيوصفلك دوا "
    "ولا بيحدد جرعة. الصيدلي هو اللي يقولك المناسب ليك ويأكد الجرعة اللي على العلبة."
)
SAFETY_EN = (
    "This guide explains common medicines sold without a prescription and what each is used for. It does "
    "not prescribe anything and does not set a dose: the pharmacist tells you what suits you and confirms "
    "the dose printed on the box."
)
PHARMACIST_AR = (
    "قبل ما تاخد أي حاجة اسأل الصيدلي واقرا العلبة، خصوصًا لو بتاخد أدوية تانية أو عندك حساسية من دوا "
    "أو مشكلة في الكبد أو الكلى أو الضغط، أو لو أنت حامل أو بترضع."
)
PHARMACIST_EN = (
    "Before you take anything, ask the pharmacist and read the box, especially if you take other medicines, "
    "have a medicine allergy, liver or kidney problems or high blood pressure, or if you are pregnant or "
    "breastfeeding."
)
DISCLAIMER_AR = "المعلومات دي تعليمية ومش بديل عن استشارة طبيب أو صيدلي."
DISCLAIMER_EN = "This is general information, not a substitute for advice from a doctor or pharmacist."
DOCTOR_AR = (
    "الحالة دي محتاجة طبيب: الأدوية اللي بتتوصف مش بتتاخد من دليل، والطبيب هو اللي يحدد الدوا والجرعة "
    "والمدة."
)
DOCTOR_EN = (
    "This needs a doctor: prescription medicines are not chosen from a guide, and a doctor sets the "
    "medicine, the dose and how long to take it."
)
NO_MATCH_AR = (
    "مش لاقي الحالة دي بالظبط، بس اختار من المواضيع تحت أو اسأل الصيدلي وهو هيرشحلك المناسب، ولو الأعراض شديدة أو مستمرة روح لطبيب."
)
NO_MATCH_EN = (
    "No exact match for that. Pick a topic below, or ask the pharmacist, who will suggest what suits you; if the "
    "symptoms are severe or keep going, see a doctor."
)

#: Arabic letters that look different but read the same, so a query matches.
_AR_NORMALIZE = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ى": "ي", "ة": "ه", "ـ": ""})
_TASHKEEL = re.compile(r"[\u064B-\u0652\u0670]")


def _normalize(text: str) -> str:
    cleaned = _TASHKEEL.sub("", (text or "").lower())
    return cleaned.translate(_AR_NORMALIZE)


_AR_LETTER = "\u0621-\u064A"


def _keyword_hits(keyword: str, query: str) -> bool:
    if re.search(r"[a-z]", keyword):
        # A whole word, with an optional plural: "headache" also finds "headaches".
        return re.search(rf"(?<![a-z0-9]){re.escape(keyword)}(?:e?s)?(?![a-z0-9])", query) is not None
    # Arabic: the keyword has to start a word (an attached و ب ل ف ك and ال are allowed),
    # so a short word such as حر does not match inside حرارة.
    return re.search(rf"(?<![{_AR_LETTER}])(?:لل|[والبكف])?(?:ال)?{re.escape(keyword)}", query) is not None


def _score(need: Need, query: str) -> float:
    score = 0.0
    # A need's own title always counts as a keyword, so tapping a title finds that need.
    for keyword in (*need.keywords, need.title_en.lower(), need.title_ar):
        normalized = _normalize(keyword)
        if _keyword_hits(normalized, query):
            # A longer phrase is a more specific match than a short word.
            score += 1.0 + len(normalized) / 20.0
    return score


SELF_CARE_FORM = "Not a medicine"


def _option_payload(option) -> dict:
    self_care = option.form_en == SELF_CARE_FORM
    return {
        "generic_en": option.generic_en,
        "generic_ar": option.generic_ar,
        "brands": list(option.brands),
        "form_en": option.form_en,
        "form_ar": option.form_ar,
        "uses_en": option.uses_en,
        "uses_ar": option.uses_ar,
        "cautions_en": option.cautions_en,
        "cautions_ar": option.cautions_ar,
        # Everything listed is sold without a prescription; a self-care row is not a medicine at all.
        "otc": not self_care,
        "self_care": self_care,
    }


def _need_payload(need: Need) -> dict:
    return {
        "id": need.id,
        "title_en": need.title_en,
        "title_ar": need.title_ar,
        "options": [_option_payload(option) for option in need.options],
        "doctor_if_en": list(need.doctor_if_en),
        "doctor_if_ar": list(need.doctor_if_ar),
        "note_en": need.note_en,
        "note_ar": need.note_ar,
        "category": need.category,
    }


def _prescription_hit(query: str) -> tuple[str, str] | None:
    for pattern, message_en, message_ar in PRESCRIPTION_PATTERNS:
        if re.search(pattern, query, re.I):
            return message_en, message_ar
    return None


#: Words that say "I have a problem" but not which one. They never decide a fuzzy match.
_GENERIC = {
    "pain", "ache", "aches", "medicine", "medication", "drug", "tablet", "pill", "have", "need", "for", "the", "and", "with", "from",
    "الم", "وجع", "دوا", "دواء", "علاج", "ادويه", "عندي", "عايز", "محتاج", "ازاي", "اعالج", "بيوجعني", "في", "من", "مع",
}


def _stem(word: str) -> str:
    """Drops the attached prefix of an Arabic word (و ب ل ف ك and ال) so الودن and ودن compare equal."""
    if re.search(r"[a-z]", word):
        return word
    for prefix in ("وال", "بال", "لل", "فال", "كال", "ال"):
        if word.startswith(prefix) and len(word) - len(prefix) >= 3:
            return word[len(prefix):]
    return word


def _words(text: str) -> list[str]:
    found = re.findall(rf"[a-z]+|[{_AR_LETTER}]+", text)
    return [_stem(word) for word in found if len(word) >= 3 and word not in _GENERIC]


def _vocabulary() -> dict[str, set[str]]:
    raw = {
        need.id: {
            word
            for source in (*need.keywords, need.title_en.lower(), _normalize(need.title_ar))
            for word in _words(_normalize(source))
        }
        for need in NEEDS
    }
    # A word shared by many needs ("skin", "pain") does not point at any one of them.
    counts: dict[str, int] = {}
    for words in raw.values():
        for word in words:
            counts[word] = counts.get(word, 0) + 1
    return {key: {word for word in words if counts[word] <= 3} for key, words in raw.items()}


_VOCAB = _vocabulary()


def _closest(text: str) -> list[Need]:
    """Needs whose words are a near-spelling of the query's words (typos, loose forms).

    Used only when no keyword matched. It never invents: a need is returned only when one
    of its own distinctive words is at least 80% similar to a word the user typed.
    """
    words = _words(text)
    scored: list[tuple[float, int, Need]] = []
    for need in NEEDS:
        ratios = []
        for word in words:
            best = 0.0
            for known in _VOCAB[need.id]:
                if abs(len(word) - len(known)) > 2:
                    continue
                best = max(best, SequenceMatcher(None, word, known).ratio())
            if best >= 0.8:
                ratios.append(best)
        if ratios:
            scored.append((max(ratios), len(ratios), need))
    scored.sort(key=lambda item: (item[1], item[0]), reverse=True)
    return [need for _, _, need in scored[:3]]


def _browse_groups() -> list[dict]:
    """Every need, grouped, so a query with no match still lands on something to tap."""
    groups = []
    for key, title_en, title_ar in CATEGORIES:
        items = [need for need in NEEDS if need.category == key]
        if items:
            groups.append(
                {
                    "id": key,
                    "title_en": title_en,
                    "title_ar": title_ar,
                    "needs": [{"id": n.id, "title_en": n.title_en, "title_ar": n.title_ar} for n in items],
                }
            )
    return groups


def guide(query: str, lang: str = "ar") -> dict:
    """The response body for POST /v1/medicines/guide."""
    text = _normalize(query)
    base = {
        "query": query,
        "lang": lang,
        "safety_ar": SAFETY_AR,
        "safety_en": SAFETY_EN,
        "pharmacist_note_ar": PHARMACIST_AR,
        "pharmacist_note_en": PHARMACIST_EN,
        "disclaimer_ar": DISCLAIMER_AR,
        "disclaimer_en": DISCLAIMER_EN,
        "not_prescriptive": True,
        "no_doses": True,
    }

    prescription = _prescription_hit(text)
    if prescription:
        message_en, message_ar = prescription
        return {
            **base,
            "status": "referral",
            "needs": [],
            "referral_en": message_en,
            "referral_ar": message_ar,
            "doctor_advice_en": DOCTOR_EN,
            "doctor_advice_ar": DOCTOR_AR,
        }

    scored = [(_score(need, text), need) for need in NEEDS]
    scored = [(score, need) for score, need in scored if score > 0]
    scored.sort(key=lambda pair: pair[0], reverse=True)

    if not scored:
        near = _closest(text)
        if near:
            return {
                **base,
                "status": "ok",
                "match": "closest",
                "match_note_en": "No exact match for your words. These are the closest topics; check they are what you meant.",
                "match_note_ar": "مفيش تطابق حرفي مع كلامك. دي أقرب المواضيع، اتأكد إنها اللي تقصده.",
                "needs": [_need_payload(need) for need in near],
                "matched": [need.id for need in near],
            }
        return {
            **base,
            "status": "no_match",
            "needs": [],
            "message_en": NO_MATCH_EN,
            "message_ar": NO_MATCH_AR,
            "suggestions": [{"id": need.id, "title_en": need.title_en, "title_ar": need.title_ar} for need in NEEDS[:12]],
            "groups": _browse_groups(),
        }

    return {
        **base,
        "status": "ok",
        "match": "exact",
        "needs": [_need_payload(need) for _, need in scored[:3]],
        "matched": [need.id for _, need in scored[:3]],
    }
