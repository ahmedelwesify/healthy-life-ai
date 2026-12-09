"""Matching a symptom to common over-the-counter options.

Two rules hold the whole feature together:

* it never prescribes: no dose, no "take this", no treatment plan, and
* it never answers a question that needs a prescription. Anything in
  :data:`app.data.medicines.PRESCRIPTION_PATTERNS` is a doctor's question, and
  the answer says so.
"""

from __future__ import annotations

import re

from app.data.medicines import NEEDS, PRESCRIPTION_PATTERNS, Need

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
    "الحالة دي مش في الدليل. اسأل الصيدلي وهو هيرشحلك المناسب، ولو الأعراض شديدة أو مستمرة روح لطبيب."
)
NO_MATCH_EN = (
    "This is not in the guide. Ask the pharmacist and they will suggest what suits you; if the symptoms are "
    "severe or keep going, see a doctor."
)

#: Arabic letters that look different but read the same, so a query matches.
_AR_NORMALIZE = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ى": "ي", "ة": "ه", "ـ": ""})
_TASHKEEL = re.compile(r"[\u064B-\u0652\u0670]")


def _normalize(text: str) -> str:
    cleaned = _TASHKEEL.sub("", (text or "").lower())
    return cleaned.translate(_AR_NORMALIZE)


def _keyword_hits(keyword: str, query: str) -> bool:
    if re.search(r"[a-z]", keyword):
        return re.search(rf"(?<![a-z0-9]){re.escape(keyword)}(?![a-z0-9])", query) is not None
    return keyword in query


def _score(need: Need, query: str) -> float:
    score = 0.0
    for keyword in need.keywords:
        normalized = _normalize(keyword)
        if _keyword_hits(normalized, query):
            # A longer phrase is a more specific match than a short word.
            score += 1.0 + len(normalized) / 20.0
    return score


def _option_payload(option) -> dict:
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
        "otc": True,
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
    }


def _prescription_hit(query: str) -> tuple[str, str] | None:
    for pattern, message_en, message_ar in PRESCRIPTION_PATTERNS:
        if re.search(pattern, query, re.I):
            return message_en, message_ar
    return None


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
        return {
            **base,
            "status": "no_match",
            "needs": [],
            "message_en": NO_MATCH_EN,
            "message_ar": NO_MATCH_AR,
            "suggestions": [{"id": need.id, "title_en": need.title_en, "title_ar": need.title_ar} for need in NEEDS[:10]],
        }

    return {
        **base,
        "status": "ok",
        "needs": [_need_payload(need) for _, need in scored[:3]],
        "matched": [need.id for _, need in scored[:3]],
    }
