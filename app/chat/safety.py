"""Guardrails for the nutrition chatbot.

The chatbot is not a clinician. These checks decide when to answer, when to answer
with a caution, and when to stop and point at a professional. They run before and
after any language model, so a model's answer cannot quietly become medical advice.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

MEDICAL_PATTERNS = [
    # "سكر" on its own means sugar, so only the illness forms count. "عندي سكر"
    # is how diabetes is actually said in Egypt, and it was answering with tea.
    r"diabet|مرض\s*السكر|سكري(?!ات)|عند(?:ي|ى|ه|ها|هم)\s+(?:ال)?سكر|مريض\s*سكر|سكر\s*الدم|blood\s*sugar",
    r"ضغط الدم|\bضغط\b|blood pressure|hypertens",
    r"كوليسترول|cholesterol",
    r"كلى|kidney|dialys",
    r"حامل|حمل\b|pregnan",
    r"كبد(?!ة)|hepat|liver disease",  # الكبدة is liver as food, not liver disease
    r"سرطان|cancer|chemo",
    r"جراحة|surgery|عملية\s*جراحية|بعد العمليه",
    r"أنيميا|انيميا|anemi",
    r"الغدة|thyroid",
    r"قولون|القولون|irritable bowel|\bibs\b",
    r"قرحة|ulcer|ارتجاع|reflux|جرثومة المعدة|h\. pylori",
    r"أمراض القلب|heart disease|heart failure|جلطة|stroke",
    # A food allergy is a caution on the answer, not a reason to refuse the
    # question: "عندي حساسية من الفول، الفول كام سعرة؟" still deserves an answer.
]

EATING_DISORDER_PATTERNS = [
    r"بطرم|اتطرم|ترجيع بعد الأكل|أرمي الأكل|purg",
    r"مش قادر آكل|مش قادر اكل|anorex|bulim",
    r"أصوم أيام|اصوم ايام|fast for days",
    r"أكل برشام|اكل برشام|diet pills|laxative",
]

EXTREME_DIET_PATTERNS = [
    r"أقل من\s*(\d{3,4})\s*سعرة|under\s*(\d{3,4})\s*(kcal|calories)",
    r"صيام مية|water fast|dry fast",
    r"صيام\s*(10|14|20|30)\s*يوم",
]

# "What medicine do I take for a cold" is not a medical history question, but it
# is still not something this service answers. It gets its own short, human
# refusal that says what to do instead, because a bare "not covered" leaves the
# person with nothing.
MEDICINE_PATTERNS = [
    r"\bدوا\b|\bدواء\b|أخد ايه|اخد ايه|مسكن|بروفين|بانادول|أسبرين|اسبرين|مضاد حيوي",
    r"\bmedicine\b|\bmedication\b|\bantibiotic|\bpainkiller|\bpanadol|\bibuprofen|\bparacetamol|\baspirin",
    # Weight-loss and diabetes drugs, by the names people actually type.
    r"أوزمبيك|اوزمبيك|ozempic|ويجوفي|wegovy|مونجارو|mounjaro|ساكسندا|saxenda|"
    r"فيكتوزا|victoza|جلوكوفاج|glucophage|ميتفورمين|metformin|انسولين|insulin|"
    r"حبوب\s*تنحيف|حبوب\s*التنحيف|diet\s*pills|weight\s*loss\s*(drug|pill|injection)",
]

COLD_RE = re.compile(r"برد|رشح|زكام|كحة|كحه|cold|flu|cough", re.I)

# Cautions and notes reach the person in the chat, so they are written in the
# language of the question: an English sentence under an Arabic answer reads as a
# bug, not as a warning.
ALLERGY_NOTE = {
    "ar": "لو عندك حساسية من أكل معين، راجع المكونات بنفسك: الكتالوج بيوصف الوصفات المعتادة، مش الطبق اللي قدامك بالتحديد.",
    "en": "If you have a food allergy, check ingredients yourself: the catalog describes typical recipes, "
          "not the specific plate in front of you.",
}

EXTREME_DIET_CAUTION = {
    "ar": "السعرات القليلة جداً أو الصيام الطويل مش حاجة أنا أعملك خطة عليها: تحت حوالي 1200 سعرة في اليوم "
          "صعب تغطي احتياجك من البروتين والفيتامينات والمعادن من غير إشراف طبي.",
    "en": "Very low calorie intake or long fasting is not something I will plan for you: below roughly "
          "1200 kcal a day it is hard to meet protein, vitamin and mineral needs without medical supervision.",
}


@dataclass
class SafetyCheck:
    referral: str | None
    cautions: list[str]
    blocked: bool = False
    kind: str | None = None


def check(message: str, language: str = "en") -> SafetyCheck:
    """The guardrail for one message, worded in the language of that message."""

    text = message.lower()
    cautions: list[str] = []
    lang = "ar" if language == "ar" else "en"

    for pattern in EATING_DISORDER_PATTERNS:
        if re.search(pattern, text):
            return SafetyCheck(
                referral=(
                    "This sounds like something to talk through with a doctor or a psychologist, not something "
                    "to solve with a diet plan. If you are in Egypt, a university hospital or a private "
                    "psychiatrist can help; if you feel unwell now, contact someone you trust today."
                ),
                cautions=[],
                blocked=True,
                kind="eating_disorder",
            )

    for pattern in MEDICAL_PATTERNS:
        if re.search(pattern, text):
            return SafetyCheck(
                referral=(
                    "That is a medical question, and I am not able to give you a diet for a health condition. "
                    "Chronic conditions need a plan built on your labs and medication, so please ask your doctor "
                    "or a registered dietitian. I can still explain general nutrition facts and estimate "
                    "calories for food."
                ),
                cautions=[],
                blocked=False,
                kind="medical",
            )

    for pattern in MEDICINE_PATTERNS:
        if re.search(pattern, text):
            # The cold advice only belongs on a cold question. It used to be the
            # referral for every medicine question, so "can I take Ozempic to lose
            # weight?" was answered with rest, warm fluids and see a doctor if it
            # lasts a week - advice for a different question.
            if COLD_RE.search(text):
                referral = (
                    "I cannot recommend a medicine. For a cold: rest, warm fluids and light food, and if it "
                    "gets worse or lasts more than a week, see a doctor or ask a pharmacist."
                )
            else:
                referral = (
                    "I cannot recommend or advise on a medicine, and this one especially needs a doctor: it is "
                    "prescribed for a specific person after tests, and it is not a weight-loss shortcut. Ask "
                    "your doctor or a pharmacist; I can still help with food, calories and general nutrition."
                )
            return SafetyCheck(referral=referral, cautions=[], blocked=False, kind="medicine")

    for pattern in EXTREME_DIET_PATTERNS:
        if re.search(pattern, text):
            cautions.append(EXTREME_DIET_CAUTION[lang])

    if "حساسية" in text or "allerg" in text:
        cautions.append(ALLERGY_NOTE[lang])

    return SafetyCheck(referral=None, cautions=cautions)


DISCLAIMER_AR = "المعلومات دي تعليمية ومش بديل عن استشارة طبيب أو أخصائي تغذية."
DISCLAIMER_EN = "This is general nutrition information, not a substitute for advice from a doctor or dietitian."
