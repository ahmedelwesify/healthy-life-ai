"""The nutrition chatbot.

Two engines, one answer shape:

* **grounded** (default, no key needed): intent detection, then an answer built
  from the service's own data - the dish catalog, the hydration model, the meal
  planner, the food log - plus BM25 retrieval over the curated knowledge base.
  Numbers therefore always come from the same code the endpoints use.
* **llm** (optional): the same context is handed to an OpenAI-compatible model for
  freer phrasing. If it fails or is not configured, the grounded answer is used.

Either way the safety layer runs first and its referral survives the model, so no
answer drifts into medical advice.
"""

from __future__ import annotations

import re

from app.chat import providers, safety
from app.chat.retrieval import best, documents, documents_for_topic, retrieve, topic_for
from app.data.catalog import Dish, search, search_scored
from app.food.scoring import health_score
from app.settings import Settings
from app.water.model import compute as compute_water

ARABIC_RE = re.compile(r"[\u0600-\u06FF]")

WATER_RE = re.compile(r"\bماء\b|\bأشرب\b|\bاشرب\b|\bشربت\b|\bبشرب\b|\bسوائل\b|\bwater\b|hydrat|\bdrink", re.I)
# "مية" is Egyptian for both "water" and "a hundred" (مية جرام = 100 g), so it only
# counts as water next to a drink verb or a liquid unit.
# No leading \b: "المية" carries the definite article, and an Arabic word
# boundary does not fall between "ال" and "مية".
MIYA_RE = re.compile(r"مي(ة|ه|اه)\b", re.I)
# "مية جرام" is a hundred grams, not water.
MASS_RE = re.compile(r"جرام|\bجم\b|كيلو|\bgram|\d\s*g\b", re.I)
# "القهوة بتحسب من المية؟" is a question about coffee, and the caffeine note owns it.
CAFFEINE_RE = re.compile(r"قهوة|قهوه|شاي|كافيين|coffee|tea|caffeine", re.I)
DRINK_CONTEXT_RE = re.compile(
    r"شرب|أشرب|اشرب|بشرب|كوباية|كوبايه|كوب\b|لتر|ازازة|قزازة|بريزة|\bمج\b|glass|cup|drank|drink",
    re.I,
)
PLAN_RE = re.compile(r"خط(ة|ه)|نظام\s*غذائ|وجبات|meal\s*plan|diet\s*plan|أكل\s*الأسبوع|اكل الاسبوع", re.I)
PROGRESS_RE = re.compile(r"تقدمي|وزني|نزلت|خسيت|زودت|progress|my weight|plateau|ثبات", re.I)
SWAP_RE = re.compile(r"بديل|أحسن من|احسن من|swap|healthier|أخف من|اخف من", re.I)
CALORIE_RE = re.compile(r"سعر|كالوري|calorie|kcal|كام", re.I)
GREETING_RE = re.compile(r"^(hi|hello|hey|سلام|أهلا|اهلا|ازيك|إزيك|صباح|مساء)\b", re.I)
# Training and exercise. The knowledge base has no workout plan, only how much to
# drink during a workout, so these questions get an honest "not covered" answer
# instead of a nutrition note that happens to mention exercise.
TRAINING_RE = re.compile(
    r"تمرين|تمارين|اتمرن|أتمرن|هتمرن|بتمرن|جيم|رياضة|رياضه|كارديو|حديد|\bجري\b|\bمشي\b|"
    r"\bworkout|workouts|training|\bgym\b|cardio|exercise|\brun\b|\brunning\b|\bwalk\b|\bwalking\b",
    re.I,
)

TOPIC_LABELS = {
    "dish": ("الأطباق", "dishes"),
    "water": ("المية", "water"),
    "macros": ("الماكروز", "macros"),
    "habits": ("العادات", "habits"),
    "myths": ("الخرافات", "myths"),
    "ramadan": ("رمضان", "Ramadan"),
    "safety": ("الأمان", "safety"),
    "weight": ("الوزن", "weight"),
}


def detect_lang(text: str, requested: str | None = None) -> str:
    if requested in {"ar", "en"}:
        return requested
    arabic = len(ARABIC_RE.findall(text))
    latin = len(re.findall(r"[A-Za-z]", text))
    if arabic == 0 and latin == 0:
        return "ar"
    return "ar" if arabic >= latin * 0.5 else "en"


def _mentions_water(message: str) -> bool:
    if WATER_RE.search(message):
        return True
    if not MIYA_RE.search(message):
        return False
    if CAFFEINE_RE.search(message) and not DRINK_CONTEXT_RE.search(message):
        return False
    # "مية" alone is water ("المية بتاعتي كام"); next to a mass unit it is a
    # hundred grams, which the dish branch handles.
    return bool(DRINK_CONTEXT_RE.search(message)) or not MASS_RE.search(message)


def _intent(message: str) -> str:
    if GREETING_RE.search(message.strip()):
        return "greeting"
    if _mentions_water(message):
        return "water"
    if TRAINING_RE.search(message):
        return "training"
    if PLAN_RE.search(message):
        return "plan"
    if PROGRESS_RE.search(message):
        return "progress"
    if SWAP_RE.search(message):
        return "swap"
    # Only treat a dish as named when a token really matched a dish name
    # (score >= 2), not when the user said "protein" and a tag matched.
    named = [item for item in search_scored(message, limit=1) if item[0] >= 2.0]
    if named and CALORIE_RE.search(message):
        return "dish_calories"
    if named:
        return "dish_info"
    return "general"


def _dish_sentence(dish: Dish, lang: str, grams: float | None = None) -> str:
    grams = grams or dish.typical_portion_g
    nutrition = dish.nutrition(grams)
    score = health_score(dish)
    if lang == "ar":
        return (
            f"{dish.name_ar}: حوالي {nutrition['kcal']:.0f} سعرة في {grams:.0f} جرام "
            f"(بروتين {nutrition['protein_g']:.0f} جم، كارب {nutrition['carbs_g']:.0f} جم، "
            f"دهون {nutrition['fat_g']:.0f} جم، ألياف {nutrition['fiber_g']:.0f} جم). "
            f"تقييم الجودة الغذائية {score.score}/100 ({score.label})."
        )
    return (
        f"{dish.name_en}: about {nutrition['kcal']:.0f} kcal in {grams:.0f} g "
        f"(protein {nutrition['protein_g']:.0f} g, carbs {nutrition['carbs_g']:.0f} g, "
        f"fat {nutrition['fat_g']:.0f} g, fiber {nutrition['fiber_g']:.0f} g). "
        f"Nutrition score {score.score}/100 ({score.label})."
    )


def _water_sentence(target: dict, lang: str) -> str:
    low, high = target["range_l"]
    if lang == "ar":
        text = (
            f"هدفك حوالي {target['drinking_water_l']:.1f} لتر مية شرب في اليوم "
            f"(المدى {low:.1f}-{high:.1f}). ده غير حوالي 20% من الماء اللي بييجي من الأكل."
        )
        if target.get("adherence"):
            text += " " + target["adherence"]["note"]
        return text
    text = (
        f"Your drinking-water target is about {target['drinking_water_l']:.1f} L a day "
        f"(range {low:.1f}-{high:.1f}), on top of the roughly 20% of water that comes from food."
    )
    if target.get("adherence"):
        text += " " + target["adherence"]["note"]
    return text


def _profile_water_target(profile: dict | None) -> dict | None:
    if not profile or not profile.get("weight_kg"):
        return None
    try:
        target = compute_water(
            weight_kg=float(profile["weight_kg"]),
            age_years=float(profile.get("age_years", 25)),
            sex=str(profile.get("sex", "male")),
            height_cm=profile.get("height_cm"),
            activity_minutes=float(profile.get("activity_minutes", 0) or 0),
            activity_intensity=str(profile.get("activity_intensity", "moderate")),
            steps=profile.get("steps"),
            temperature_c=profile.get("temperature_c"),
            humidity_pct=profile.get("humidity_pct"),
            pregnant=bool(profile.get("pregnant", False)),
            lactating=bool(profile.get("lactating", False)),
            kidney_disease=bool(profile.get("kidney_disease", False)),
            heart_failure=bool(profile.get("heart_failure", False)),
            recent_intake_l_per_day=profile.get("recent_intake_l_per_day"),
            urine_color=profile.get("urine_color"),
        )
    except (TypeError, ValueError):
        return None
    return target.as_dict()


def _grounded_answer(
    message: str, intent: str, lang: str, profile: dict | None, today: dict | None
) -> tuple[str, dict, list[dict]]:
    """Deterministic answer built from the service's own models and data."""

    grounding: dict = {}
    sources: list[dict] = []

    if intent == "greeting":
        if lang == "ar":
            return (
                "أهلاً. اسألني عن سعرات أي طبق مصري، هدف المية بتاعك، أو خطة أكل للأسبوع. "
                "ممكن كمان تصوّر أكلتك وأنا أحسبها.",
                {},
                [],
            )
        return (
            "Hello. Ask me about the calories in any Egyptian dish, your water target, or a weekly meal plan. "
            "You can also send a photo of your plate.",
            {},
            [],
        )

    if intent == "water":
        target = _profile_water_target(profile)
        if target:
            grounding["water_target"] = target
            text = _water_sentence(target, lang)
            if today and today.get("water_ml") is not None:
                text += (
                    f" شربت النهاردة {today['water_ml']:.0f} مل."
                    if lang == "ar"
                    else f" You have logged {today['water_ml']:.0f} ml today."
                )
            return text, grounding, target.get("references", [])
        docs = retrieve(message, k=2)
        if docs:
            doc = docs[0][0]
            grounding["knowledge"] = {"id": doc.id}
            return doc.answer(lang), grounding, list(doc.sources)

    if intent in {"dish_calories", "dish_info"}:
        matches = search(message, limit=2)
        if matches:
            dish = matches[0]
            grounding["dish"] = {
                "dish_id": dish.id,
                "name_en": dish.name_en,
                "name_ar": dish.name_ar,
                "kcal_100g": dish.kcal_100g,
                "typical_portion_g": dish.typical_portion_g,
            }
            sources.append({"title": dish.source_name, "url": dish.source_url})
            text = _dish_sentence(dish, lang)
            if len(matches) > 1:
                other = matches[1]
                text += (
                    f" ولو تقصد {other.name_ar}: حوالي {other.kcal_100g:.0f} سعرة لكل 100 جرام."
                    if lang == "ar"
                    else f" If you meant {other.name_en}: about {other.kcal_100g:.0f} kcal per 100 g."
                )
            return text, grounding, sources

    if intent == "swap":
        from app.food.swaps import suggest

        matches = search(message, limit=1)
        if matches:
            swaps = suggest(matches[0].id)
            if swaps:
                grounding["swaps"] = [s.__dict__ for s in swaps]
                lines = []
                seen_reasons: set[str] = set()
                for swap in swaps:
                    if swap.reason in seen_reasons:
                        continue
                    seen_reasons.add(swap.reason)
                    if lang == "ar":
                        lines.append(f"بدل {matches[0].name_ar}: {swap.reason}")
                    else:
                        lines.append(f"Instead of {matches[0].name_en}: {swap.reason}")
                    if len(lines) == 2:
                        break
                return " ".join(lines), grounding, []

    if intent == "progress" and today:
        grounding["today"] = today
        if lang == "ar":
            return (
                f"سجلت النهاردة {today.get('kcal', 0):.0f} سعرة، بروتين {today.get('protein_g', 0):.0f} جرام. "
                "لو عايز توقع للوزن، سجل وزنك كل يوم لمدة أسبوعين وأنا أحسبلك الاتجاه.",
                grounding,
                [],
            )
        return (
            f"Today you logged {today.get('kcal', 0):.0f} kcal and {today.get('protein_g', 0):.0f} g protein. "
            "For a weight forecast, log your weight daily for about two weeks and I will work out the trend.",
            grounding,
            [],
        )

    if intent == "plan":
        if lang == "ar":
            return (
                "أقدر أعملك خطة أسبوع من الأكل المصري على مقاس سعراتك. ابعتلي وزنك وطولك وسنك وجنسك، "
                "وهل عايز تخس ولا تحافظ ولا تزود، وأنا أطلعلك الخطة.",
                {},
                [],
            )
        return (
            "I can build a week of Egyptian meals sized to your calories. Send weight, height, age, sex and "
            "whether you want to lose, maintain or gain, and I will build the week for you.",
            {},
            [],
        )

    if intent == "training":
        related = [doc for doc in (documents_for_topic("water") + documents_for_topic("macros"))
                   if "exercise" in {t.lower() for t in doc.tags} or "تمرين" in doc.tags]
        if lang == "ar":
            reply = (
                "مفيش عندي خطة تمارين في قاعدة المعلومات، ومش هألفلك واحدة من غير مصدر. "
                "اللي عندي عن الرياضة حاجتين بس: كمية المية اللي تشربها أثناء التمرين، "
                "وكمية البروتين اللي بيساعد العضل. تحب أسألك عن أي واحدة فيهم؟"
            )
        else:
            reply = (
                "I do not have a training plan in the knowledge base, and I will not invent one. "
                "What I do have about exercise is two things: how much to drink during a workout, "
                "and how much protein supports muscle. Ask me about either."
            )
        grounding["not_covered"] = "training_plan"
        sources: list[dict] = []
        for doc in related:
            grounding.setdefault("related", []).append(doc.id)
            for source in doc.sources:
                if source not in sources:
                    sources.append(source)
        return reply, grounding, sources[:4]

    topic = topic_for(message) if intent == "general" else None
    if topic:
        notes = documents_for_topic(topic)
        if notes:
            label_ar, label_en = TOPIC_LABELS.get(topic, (topic, topic))
            grounding["topic"] = topic
            grounding["documents"] = [doc.id for doc in notes]
            if lang == "ar":
                lines = [f"في موضوع «{label_ar}» عندي {len(notes)} ملاحظة من مصادر. دي أسئلتها:"]
                lines += [f"{index}. {doc.question_ar}" for index, doc in enumerate(notes[:6], start=1)]
                lines.append("اسألني عن أي واحدة بالتفصيل.")
                reply = "\n".join(lines)
            else:
                lines = [f"On {label_en} I have {len(notes)} sourced notes. Their questions are:"]
                lines += [f"{index}. {doc.question_en}" for index, doc in enumerate(notes[:6], start=1)]
                lines.append("Ask me about any of them and I will give you the answer with its source.")
                reply = "\n".join(lines)
            sources = []
            for doc in notes:
                for source in doc.sources:
                    if source not in sources:
                        sources.append(source)
            return reply, grounding, sources[:5]

    found = best(message)
    if found:
        grounding["knowledge"] = {"id": found.doc.id, "score": found.score, "coverage": found.coverage}
        return found.doc.answer(lang), grounding, list(found.doc.sources)

    if lang == "ar":
        return (
            "مش عندي إجابة مؤكدة للسؤال ده في قاعدة المعلومات. أقدر أساعدك في: سعرات الأطباق المصرية، "
            "هدف المية، خطة أكل أسبوعية، بدائل صحية، ومتابعة السجل.",
            {},
            [],
        )
    return (
        "I do not have a sourced answer for that in the knowledge base. I can help with Egyptian dish "
        "calories, your water target, a weekly meal plan, healthier swaps, and your food log.",
        {},
        [],
    )


SYSTEM_PROMPT = (
    "You are the nutrition assistant inside Healthy Life, an Egyptian health app. "
    "Answer in the language the user wrote in (Arabic or English). "
    "Be concrete, short and warm; two to five sentences. "
    "Use ONLY the facts supplied in the context block: dish numbers, water target, log totals, and the "
    "retrieved knowledge notes with their sources. If the context does not cover the question, say so and "
    "offer what you can do instead. "
    "Never give a diet for a medical condition, never recommend supplements or medication, never promise a "
    "weight outcome, and never suggest intake below 1200 kcal a day. "
    "Do not invent dish names, calories or numbers."
)


def answer(
    message: str,
    *,
    settings: Settings,
    lang: str | None = None,
    profile: dict | None = None,
    today: dict | None = None,
) -> dict:
    language = detect_lang(message, lang)
    check = safety.check(message)

    if check.blocked and check.referral:
        return {
            "reply": check.referral,
            "lang": language,
            "intent": "safety_referral",
            "engine": "safety",
            "sources": [],
            "grounding": {},
            "cautions": [],
            "disclaimers": [safety.DISCLAIMER_AR if language == "ar" else safety.DISCLAIMER_EN],
            "blocked": True,
        }

    intent = _intent(message)
    reply, grounding, sources = _grounded_answer(message, intent, language, profile, today)
    engine = "grounded"

    if settings.llm_enabled and intent not in {"greeting", "safety_referral"}:
        docs = retrieve(message, k=3)
        context_lines = [f"- {d.id}: {d.answer(language)}" for d, _ in docs]
        if grounding:
            context_lines.append(f"- computed service data: {grounding}")
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    f"Context:\n" + "\n".join(context_lines) + f"\n\nUser question: {message}"
                ),
            },
        ]
        result = providers.complete(settings, messages)
        if result.text:
            reply = result.text
            engine = f"llm:{settings.llm_model}"
            sources = sources or [dict(s) for d, _ in docs[:1] for s in d.sources]
        else:
            # Configured but unanswered: say so in the response instead of letting
            # it look like a normal grounded answer.
            grounding["llm"] = {
                "configured": True,
                "used": False,
                "error": result.error,
                "status": result.status,
                "url": result.url,
            }

    cautions = list(check.cautions)
    if check.referral:
        cautions.append(check.referral)

    return {
        "reply": reply,
        "lang": language,
        "intent": intent,
        "engine": engine,
        "sources": sources,
        "grounding": grounding,
        "cautions": cautions,
        "disclaimers": [safety.DISCLAIMER_AR if language == "ar" else safety.DISCLAIMER_EN],
        "blocked": False,
    }


def topics() -> list[str]:
    return sorted({doc.topic for doc in documents()})
