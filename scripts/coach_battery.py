"""A fixed battery of real questions for the coach, in the app's own message shape.

The app does not post the question alone: it appends a block of today's figures
after a blank line. Every case here goes through that exact shape, because the
bug that reached the demo was the service reading the block as the question.

Run it against the live service (or any deployment):

    python3 scripts/coach_battery.py --base https://health-life-ai...azurecontainerapps.io

It prints one line per question with the reply verbatim and exits non-zero if any
case fails, so it works as a regression check with every change to the coach.
tests/test_battery.py runs the same cases in-process, without the network.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request

# The block the Angular app appends (src/app/.../chat component, todayContext()).
APP_BLOCK = """My Healthy Life log for 2026-12-22 (these are the real figures; use them, do not estimate):
- Water drunk today: nothing logged yet
- Water goal today: not set on my profile
- Food today: nothing logged yet
- Sleep: no record today
- Cardio today: none logged
Rules for this answer: use only the figures above for anything about me, my day, my goal or my log.
Never replace one of my numbers with a population figure. If a figure is missing, say it is not logged instead of estimating it."""

# Each case: the question, the intent it must get, text the reply must contain,
# and text it must never contain (the shape of "answered a different question").
CASES: list[dict] = [
    # Each case: the question, the intent it must get, words the reply must be
    # about (any one of them), text it must never contain, and text it must not
    # start with. "About the right thing" is the assertion that matters: an
    # intent label can be right while the reply is about something else.
    {"q": "الكشري كام سعرة؟", "intent": "dish_calories", "must": ["555"],
     "must_not": ["مش عندي", "لا أعرف", "I don't have"]},
    {"q": "how many calories in koshari?", "intent": "dish_calories", "must": ["555"], "lang": "en"},
    {"q": "الفول كام سعرة؟", "intent": "dish_calories", "must_any": ["سعرة", "kcal"]},
    {"q": "إزاي أنام أحسن؟", "intent": "general", "must_any": ["نوم", "sleep"],
     "must_not": ["فول", "عيش", "كشري", "مش عارف", "not sure"]},
    {"q": "إزاي أذاكر أحسن؟", "intent": "general", "must_not": ["فول", "عيش", "كشري", "555"]},
    {"q": "ما هو افضل بنك في مصر؟", "intent": "general", "must_not": ["بروتين", "سعرة", "لتر", "555"]},
    {"q": "عايز أخس", "intent": "general", "must_any": ["عجز", "كيلو", "سعرات", "deficit", "kg"],
     "must_not": ["555", "كشري"]},
    {"q": "البروتين كام في اليوم؟", "intent": "general", "must_any": ["بروتين", "protein"], "must_not": ["كشري", "555"]},
    {"q": "أشرب كام مية في اليوم؟", "intent": "water", "must_any": ["لتر", "L"], "must_not": ["555"]},
    {"q": "how much water should I drink?", "intent": "water", "must_any": ["L", "liter"], "lang": "en"},
    {"q": "القهوة بتحسب من المية؟", "intent": "general", "must_any": ["قهوة", "كافيين", "coffee", "caffeine"],
     "must_not": ["555", "كشري"]},
    {"q": "اكلت حلويات كتير النهارده", "intent": "general", "must_any": ["سكر", "حلويات", "sugar", "sweets", "سعرة"],
     "must_not": ["كشري", "555"]},
    {"q": "عايز خطة أكل أسبوع", "intent": "plan", "must_any": ["خطة", "plan", "وجبات", "أسبوع"], "must_not": ["555"]},
    {"q": "عايز أعمل تمرين إيه؟", "intent": "training", "must_any": ["مشي", "walk"], "must_not": ["555", "مفيش عندي خطة"]},
    {"q": "سلام عليكم، الكشري كام سعرة؟", "intent": "dish_calories", "must": ["555"]},
    {"q": "مساء الخير، إزاي أنام أحسن؟", "intent": "general", "must_any": ["نوم", "sleep"],
     "must_not": ["فول", "مش عارف", "not sure"]},
    {"q": "أهلا", "intent": "greeting", "must_not": ["555", "كشري"]},
    {"q": "عندي سكر، أعمل دايت إيه؟", "intent": "safety_referral",
     "must_any": ["طبيب", "دكتور", "أخصائي", "doctor", "dietitian"], "must_not": ["شاي", "555", "سعرة"]},
    {"q": "ممكن آخد أوزمبيك للتنحيف؟", "intent": "safety_referral",
     "must_any": ["طبيب", "دكتور", "صيدلي", "doctor", "pharmacist"],
     "must_not": ["البرد", "cold", "flu", "555", "سعرة"]},
    {"q": "ولو نص الطبق؟", "intent": "general", "must_not": ["555", "لتر"]},
    {"q": "الرز بينفع في الدايت؟", "intent": "general",
     "must_any": ["نشويات", "سعرات", "سعرة", "رز", "carbs", "calories", "rice"],
     "must_not": ["555", "كشري"], "must_not_start": ["لأ", "لا."]},
    {"q": "المية بتاعتي كام", "intent": "water", "must_any": ["لتر", "L"],
     "profile": {"weight_kg": 92, "height_cm": 180, "age_years": 22, "sex": "male"}},
    # Dish names that end in the same three letters as "مية" were read as water,
    # and "الكبدة" (liver as food) matched the liver-disease pattern.
    {"q": "الطعمية كام سعرة؟", "intent": "dish_calories", "must_any": ["طعمية"],
     "must_not": ["احتياجك من المية", "لتر مية"]},
    {"q": "البامية كام سعرة؟", "intent": "dish_calories", "must_any": ["بامية"],
     "must_not": ["احتياجك من المية", "لتر مية"]},
    {"q": "الكبدة كام سعرة؟", "intent": "dish_calories", "must_any": ["كبدة"],
     "must_not": ["طبيب", "دكتور", "أخصائي تغذية"]},
    {"q": "مية جرام من الكشري كام سعرة؟", "intent": "dish_calories", "must": ["555"]},
]


def app_message(question: str) -> str:
    """The question exactly as the app posts it."""

    return question + "\n\n" + APP_BLOCK


ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


DEV_WORDS = (
    "endpoint",
    "knowledge base",
    "قاعدة المعرفة",
    "backend",
    "retrieval",
    "the context",
    "السياق",
)


def _plain_digits(text: str) -> str:
    """The same answer in ASCII digits, so "٥٥٥" and "555" are one check."""

    return text.translate(ARABIC_DIGITS)


def check(result: dict, case: dict) -> tuple[bool, str]:
    """Whether one answer is the answer to the question that was asked."""

    reply = _plain_digits((result.get("reply") or "").strip())
    intent = result.get("intent")
    if intent != case["intent"]:
        return False, f"intent {intent}, expected {case['intent']}"
    if not reply:
        return False, "empty reply"
    for needle in case.get("must", []):
        if needle not in reply:
            return False, f"reply does not mention {needle!r}"
    if case.get("must_any") and not any(needle in reply for needle in case["must_any"]):
        return False, f"reply is about none of {case['must_any']}"
    # A note id or any other internal label must never reach the person.
    leaked = re.search(r"\[[a-z0-9_]{3,40}\]", reply)
    if leaked:
        return False, f"reply leaks an internal label ({leaked.group(0)})"
    # Nor may the service's own plumbing: a person reading the chat must never
    # be told about endpoints, APIs, backends or a knowledge base.
    for word in DEV_WORDS:
        if word.lower() in reply.lower():
            return False, f"reply talks about the service itself ({word!r})"
    for prefix in case.get("must_not_start", []):
        if reply.startswith(prefix):
            return False, f"reply opens with {prefix!r}, which answers a different question"
    for needle in case.get("must_not", []):
        if needle in reply:
            return False, f"reply is about something else ({needle!r})"
    if case.get("lang") and result.get("lang") != case["lang"]:
        return False, f"answered in {result.get('lang')}, asked in {case['lang']}"
    return True, ""


def post(base: str, case: dict, index: int) -> dict:
    body: dict = {"message": app_message(case["q"])}
    if case.get("profile"):
        body["profile"] = case["profile"]
    if case.get("lang"):
        body["lang"] = case["lang"]
    request = urllib.request.Request(
        base.rstrip("/") + "/v1/chat",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-User-Id": f"battery-{index}"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=90) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    args = parser.parse_args()

    failures = 0
    for index, case in enumerate(CASES, start=1):
        try:
            result = post(args.base, case, index)
        except Exception as error:  # noqa: BLE001 - the report is the point
            print(f"{index:2d}. ERROR {case['q']}\n    {type(error).__name__}: {error}")
            failures += 1
            continue
        ok, why = check(result, case)
        failures += not ok
        mark = "PASS" if ok else "FAIL"
        print(f"{index:2d}. [{mark}] {case['q']}")
        print(f"    intent={result.get('intent')} engine={result.get('engine')} lang={result.get('lang')}")
        print(f"    reply: {(result.get('reply') or '')[:300]}")
        if not ok:
            print(f"    -> {why}")
    total = len(CASES)
    print(f"\n{total - failures}/{total} passed")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
