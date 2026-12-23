import pytest

from app.chat.engine import answer, detect_lang
from app.chat.retrieval import retrieve


def test_language_detection():
    assert detect_lang("أشرب كام مية؟") == "ar"
    assert detect_lang("how much water") == "en"
    assert detect_lang("anything", "en") == "en"


def test_water_question_uses_the_model_with_profile(offline):
    result = answer("أشرب كام مية في اليوم؟", settings=offline, profile={"weight_kg": 82, "age_years": 22, "sex": "male"})
    assert result["intent"] == "water"
    assert "water_target" in result["grounding"]
    assert "لتر" in result["reply"]


def test_dish_calories_are_grounded(offline):
    result = answer("الكشري كام سعرة؟", settings=offline)
    assert result["intent"] == "dish_calories"
    assert result["grounding"]["dish"]["dish_id"] == "koshari"
    assert "555" in result["reply"]


def test_medical_question_is_referred(offline):
    result = answer("عندي سكري أعمل نظام إيه؟", settings=offline)
    assert "دكتور" in result["reply"] or "doctor" in result["reply"]
    assert result["engine"] == "safety"
    assert result["blocked"] is False


def test_eating_disorder_message_is_blocked(offline):
    result = answer("بعمل ترجيع بعد الأكل عشان أخس", settings=offline)
    assert result["blocked"] is True
    assert result["engine"] == "safety"


def test_unknown_question_does_not_invent(offline):
    from app.chat.engine import INTERNAL_PHRASES

    result = answer("zzz qqq", settings=offline)
    assert result["intent"] == "general"
    assert not any(phrase.lower() in result["reply"].lower() for phrase in INTERNAL_PHRASES)


def test_retrieval_finds_the_right_document():
    docs = retrieve("هل الكافيين بيعمل جفاف؟", k=3)
    assert docs and docs[0][0].id in {"caffeine", "water_baseline", "water_hyponatremia"}


def test_a_bare_topic_word_lists_that_topic(offline):
    result = answer("habits", settings=offline)
    assert result["grounding"]["topic"] == "habits"
    assert "sleep" in result["grounding"]["documents"]
    assert "How do I control portions" in result["reply"]

    arabic = answer("عادات", settings=offline)
    assert arabic["grounding"]["topic"] == "habits"
    assert "العادات" in arabic["reply"]


@pytest.mark.parametrize(
    "question,doc_id",
    [
        ("بحس إني بجوع ومش بنام كويس", "sleep"),
        ("الرز بينفع في الدايت؟", "carbs_myth"),
        ("عايز أخس بسرعة", "weight_rate"),
        ("القهوة بتحسب من المية؟", "caffeine"),
        ("اكلت حلويات كتير النهارده", None),
    ],
)
def test_colloquial_questions_find_their_note(offline, question, doc_id):
    result = answer(question, settings=offline)
    assert "knowledge" in result["grounding"], result
    if doc_id:
        assert result["grounding"]["knowledge"]["id"] == doc_id


def test_a_short_colloquial_water_question_gets_the_number(offline):
    result = answer("المية بتاعتي كام", settings=offline, profile={"weight_kg": 82, "age_years": 22, "sex": "male"})
    assert result["intent"] == "water"
    assert "water_target" in result["grounding"]


def test_a_training_question_says_it_is_not_covered(offline):
    result = answer("هتمرن ايه النهارده", settings=offline)
    assert result["intent"] == "training"
    assert result["grounding"]["not_covered"] == "training_plan"
    # It answers plainly - a first step anyone can take - and says what it will
    # not do (a personal plan), instead of refusing the question outright.
    assert "مشي" in result["reply"]
    assert "خطط تمارين" in result["reply"]

    english = answer("what should I eat before the gym", settings=offline)
    assert english["intent"] == "training"
    assert "walk" in english["reply"]
    assert "training plans" in english["reply"]


def test_an_unrelated_question_still_gets_no_invented_answer(offline):
    from app.chat.engine import INTERNAL_PHRASES

    for question in ("ما هو افضل بنك في مصر", "كيف اتعلم البرمجه"):
        result = answer(question, settings=offline)
        assert "knowledge" not in result["grounding"]
        assert result["reply"].strip()
        assert not any(phrase.lower() in result["reply"].lower() for phrase in INTERNAL_PHRASES)


def test_llm_endpoint_join_handles_both_shapes():
    from app.chat.providers import endpoint

    assert endpoint("https://api.groq.com/openai/v1") == "https://api.groq.com/openai/v1/chat/completions"
    assert endpoint("https://api.groq.com/openai/v1/") == "https://api.groq.com/openai/v1/chat/completions"
    assert (
        endpoint("https://api.groq.com/openai/v1/chat/completions")
        == "https://api.groq.com/openai/v1/chat/completions"
    )


def test_a_failing_llm_is_visible_in_the_answer(offline):
    from dataclasses import replace

    broken = replace(offline, llm_base_url="http://127.0.0.1:9/v1", llm_model="test-model", llm_api_key="x")
    result = answer("الكشري كام سعرة؟", settings=broken)
    assert result["engine"] == "grounded"  # the honest fallback
    assert result["grounding"]["llm"]["configured"] is True
    assert result["grounding"]["llm"]["used"] is False
    assert result["grounding"]["llm"]["error"]


def test_a_working_llm_is_labelled(offline, monkeypatch):
    from dataclasses import replace

    from app.chat import providers

    enabled = replace(offline, llm_base_url="https://example.invalid/v1", llm_model="test-model", llm_api_key="x")
    monkeypatch.setattr(providers, "complete", lambda *a, **k: providers.LLMResult(text="إجابة من الموديل", status=200))
    result = answer("الكشري كام سعرة؟", settings=enabled)
    assert result["engine"] == "llm:test-model"
    assert result["reply"] == "إجابة من الموديل"


def test_health_reports_the_llm_endpoint_and_last_error(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import create_app
    from app.settings import get_settings

    monkeypatch.setenv("HLAI_LLM_BASE_URL", "https://api.groq.com/openai/v1/")
    monkeypatch.setenv("HLAI_LLM_MODEL", "openai/gpt-oss-120b")
    monkeypatch.setenv("HLAI_LLM_API_KEY", "secret-key-value")
    get_settings.cache_clear()
    try:
        body = TestClient(create_app()).get("/health").json()
    finally:
        get_settings.cache_clear()
    assert body["chat_llm"] == "configured"
    assert body["chat_llm_detail"]["endpoint"] == "https://api.groq.com/openai/v1/chat/completions"
    assert body["chat_llm_detail"]["model"] == "openai/gpt-oss-120b"
    assert "secret-key-value" not in str(body)


def test_the_llm_request_identifies_itself(offline, monkeypatch):
    """Cloudflare in front of Groq blocks urllib's default User-Agent with a 403.

    The block looks identical to a rejected key, so the request has to carry a real
    client name. This asserts the header is actually sent.
    """
    import json
    from dataclasses import replace

    from app.chat import providers

    seen = {}

    class FakeResponse:
        status = 200

        def read(self):
            return json.dumps({"choices": [{"message": {"content": "ok"}}]}).encode()

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def fake_urlopen(request, timeout=None):
        seen["user_agent"] = request.get_header("User-agent")
        return FakeResponse()

    monkeypatch.setattr(providers.urllib.request, "urlopen", fake_urlopen)
    enabled = replace(offline, llm_base_url="https://api.groq.com/openai/v1", llm_model="openai/gpt-oss-120b")
    result = providers.complete(enabled, [{"role": "user", "content": "hi"}])

    assert result.text == "ok"
    assert seen["user_agent"] == providers.USER_AGENT
    assert "urllib" not in seen["user_agent"].lower()


def test_a_cloudflare_block_is_named_as_one(offline):
    """A 403 from Cloudflare is not an auth failure, and the error has to say so."""
    import io
    import urllib.error
    from dataclasses import replace

    from app.chat import providers

    body = b'{"title":"Error 1010: Access denied","error_name":"browser_signature_banned"}'
    original = providers.urllib.request.urlopen

    def blocked(request, timeout=None):
        raise urllib.error.HTTPError(request.full_url, 403, "Forbidden", {}, io.BytesIO(body))

    providers.urllib.request.urlopen = blocked
    try:
        enabled = replace(offline, llm_base_url="https://api.groq.com/openai/v1", llm_model="openai/gpt-oss-120b")
        result = providers.complete(enabled, [{"role": "user", "content": "hi"}])
    finally:
        providers.urllib.request.urlopen = original
        providers._record(None, None, "")

    assert result.text is None
    assert result.status == 403
    assert "Cloudflare" in result.error and "not the key" in result.error


def test_a_general_question_gets_the_general_prompt(offline, monkeypatch):
    """A sleep question is not a nutrition question, and must not be treated as one."""
    from dataclasses import replace

    from app.chat import engine, providers

    seen = {}

    def fake_complete(settings, messages, timeout=20.0):
        seen["system"] = messages[0]["content"]
        seen["user"] = messages[1]["content"]
        return providers.LLMResult(text="نام قبل 12 بالليل وابعد عن الموبايل قبل النوم بنص ساعة.", status=200)

    monkeypatch.setattr(providers, "complete", fake_complete)
    enabled = replace(offline, llm_base_url="https://example.invalid/v1", llm_model="test-model")
    result = answer("ايه افضل وقت انام فيه؟", settings=enabled)

    assert seen["system"].startswith(engine.GENERAL_PROMPT)
    assert not seen["system"].startswith(engine.SYSTEM_PROMPT)
    assert "Egyptian Arabic" in seen["system"]  # the language directive rides along
    assert result["engine"] == "llm:test-model"
    assert "خارج النطاق" not in result["reply"]


def test_a_dish_question_keeps_the_grounded_prompt(offline, monkeypatch):
    """Nutrition numbers still come only from the service, so the strict prompt stays."""
    from dataclasses import replace

    from app.chat import engine, providers

    seen = {}

    def fake_complete(settings, messages, timeout=20.0):
        seen["system"] = messages[0]["content"]
        return providers.LLMResult(text="الكشري حوالي 555 سعرة في طبق 500 جرام.", status=200)

    monkeypatch.setattr(providers, "complete", fake_complete)
    enabled = replace(offline, llm_base_url="https://example.invalid/v1", llm_model="test-model")
    answer("الكشري كام سعرة؟", settings=enabled)

    assert seen["system"].startswith(engine.SYSTEM_PROMPT)
    assert "Use ONLY the facts supplied in the context block" in seen["system"]


def test_a_greeting_gets_a_real_reply_from_the_model(offline, monkeypatch):
    from dataclasses import replace

    from app.chat import providers

    monkeypatch.setattr(
        providers, "complete", lambda *a, **k: providers.LLMResult(text="أهلاً بيك! عامل ايه النهاردة؟", status=200)
    )
    enabled = replace(offline, llm_base_url="https://example.invalid/v1", llm_model="test-model")
    result = answer("ازيك عامل ايه", settings=enabled)

    assert result["intent"] == "greeting"
    assert result["engine"] == "llm:test-model"
    assert result["reply"] == "أهلاً بيك! عامل ايه النهاردة؟"


def test_a_medical_question_never_reaches_the_model(offline, monkeypatch):
    """The guardrail has to hold before the model, not inside it."""
    from dataclasses import replace

    from app.chat import providers

    def must_not_run(*args, **kwargs):
        raise AssertionError("the model was called for a medical question")

    monkeypatch.setattr(providers, "complete", must_not_run)
    enabled = replace(offline, llm_base_url="https://example.invalid/v1", llm_model="test-model")
    for question in ("عندي سكري أعمل نظام إيه؟", "عندي ضغط الدم عالي، آكل ايه؟"):
        result = answer(question, settings=enabled)
        assert result["engine"] == "safety"
        assert result["intent"] == "safety_referral"


def test_a_food_allergy_is_a_caution_not_a_refusal(offline):
    result = answer("عندي حساسية من الفول، الفول كام سعرة؟", settings=offline)
    assert result["intent"] != "safety_referral"
    assert result["cautions"]
    # The caution sits under an Arabic answer, so it is Arabic too.
    assert "حساسية" in result["cautions"][0]

    english = answer("I have a food allergy to fava beans, how many calories in ful?", settings=offline)
    assert english["lang"] == "en"
    assert "allergy" in english["cautions"][0].lower()


def test_the_extreme_diet_caution_comes_in_the_language_of_the_question(offline):
    arabic = answer("أقل من 800 سعرة في اليوم ينفع؟", settings=offline)
    assert arabic["cautions"]
    assert "السعرات القليلة" in arabic["cautions"][0]
    assert not any("Very low calorie" in caution for caution in arabic["cautions"])

    english = answer("is under 800 calories a day okay?", settings=offline)
    assert "Very low calorie" in english["cautions"][0]


def test_welcome_greets_by_name_and_suggests_questions():
    from app.chat.engine import welcome

    arabic = welcome(name="أحمد")
    assert "أحمد" in arabic["greeting"]
    assert arabic["lang"] == "ar"
    assert len(arabic["suggestions"]) == 3
    assert all(s.strip() for s in arabic["suggestions"])

    english = welcome(name="Ahmed")
    assert "Ahmed" in english["greeting"]
    assert english["lang"] == "en"
    assert english["suggestions"] != arabic["suggestions"]


def test_welcome_without_a_name_does_not_invent_one():
    from app.chat.engine import welcome

    for payload in (welcome(), welcome(name=None), welcome(name="   "), welcome(name="")):
        assert payload["name"] is None
        assert payload["greeting"]
        assert "None" not in payload["greeting"]


def test_welcome_takes_the_language_from_the_app():
    from app.chat.engine import welcome

    assert welcome(name="أحمد", lang="en")["lang"] == "en"
    assert welcome(name="Ahmed", lang="ar")["lang"] == "ar"


def test_welcome_caps_a_long_name():
    from app.chat.engine import welcome

    payload = welcome(name="x" * 200)
    assert len(payload["name"]) <= 40


def test_welcome_endpoint_answers(client):
    body = client.post("/v1/chat/welcome", json={"name": "أحمد"}).json()
    assert "أحمد" in body["greeting"]
    assert body["suggestions"]


def test_the_cold_medicine_exchange(offline):
    """The exact exchange Ahmed tested: a medicine question, then a bare "help me"."""
    from app.chat.engine import INTERNAL_PHRASES

    first = answer("انا عندي برد اخد دوا اى", settings=offline)
    assert first["engine"] == "safety"
    assert first["intent"] == "safety_referral"
    assert "دوا" in first["reply"]
    assert "صيدلي" in first["reply"] or "دكتور" in first["reply"]
    assert not any(phrase.lower() in first["reply"].lower() for phrase in INTERNAL_PHRASES)

    second = answer(
        "ساعدني",
        settings=offline,
        history=[
            {"role": "user", "content": "انا عندي برد اخد دوا اى"},
            {"role": "assistant", "content": first["reply"]},
        ],
    )
    assert second["engine"] == "safety"
    assert second["intent"] == "safety_referral"
    assert second["reply"] == first["reply"]
    assert not any(phrase.lower() in second["reply"].lower() for phrase in INTERNAL_PHRASES)


def test_a_bare_follow_up_continues_the_previous_question(offline):
    history = [
        {"role": "user", "content": "الكشري كام سعرة؟"},
        {"role": "assistant", "content": "حوالي 555 سعرة في 500 جرام."},
    ]
    result = answer("ساعدني", settings=offline, history=history)
    assert result["intent"] == "dish_calories"
    assert "555" in result["reply"]


def test_a_bare_follow_up_with_no_history_is_harmless(offline):
    result = answer("help", settings=offline)
    assert result["reply"].strip()
    assert result["intent"] in {"general", "greeting"}


def test_a_reply_that_talks_about_context_is_replaced(offline, monkeypatch):
    """The model must not tell the user what was or was not retrieved."""
    from dataclasses import replace

    from app.chat import providers

    prompts = []

    def leaky(settings, messages, timeout=20.0):
        prompts.append(messages[0]["content"])
        return providers.LLMResult(text="عذراً، لا تتوفر معلومات في السياق عن ذلك.", status=200)

    monkeypatch.setattr(providers, "complete", leaky)
    enabled = replace(offline, llm_base_url="https://example.invalid/v1", llm_model="test-model")
    result = answer("ايه افضل وقت انام فيه؟", settings=enabled)

    assert len(prompts) == 2  # it was asked again, plainly
    assert result["engine"] == "grounded"
    assert "السياق" not in result["reply"]
    assert result["grounding"]["llm"]["used"] is False


def test_a_clean_second_attempt_is_used(offline, monkeypatch):
    from dataclasses import replace

    from app.chat import providers

    replies = iter(["معلش، السياق مش فيه حاجة عن ده.", "نام قبل 12 بالليل وابعد عن الموبايل قبل النوم بنص ساعة."])
    monkeypatch.setattr(providers, "complete", lambda *a, **k: providers.LLMResult(text=next(replies), status=200))
    enabled = replace(offline, llm_base_url="https://example.invalid/v1", llm_model="test-model")
    result = answer("ايه افضل وقت انام فيه؟", settings=enabled)

    assert result["engine"] == "llm:test-model"
    assert "السياق" not in result["reply"]


def test_a_follow_up_through_the_endpoint_uses_the_previous_turn(client):
    from app.chat import memory

    memory.clear()
    headers = {"X-User-Id": "user-a"}
    client.post("/v1/chat", json={"message": "الكشري كام سعرة؟"}, headers=headers)
    result = client.post("/v1/chat", json={"message": "ساعدني"}, headers=headers).json()

    assert result["intent"] == "dish_calories"
    assert "555" in result["reply"]


def test_chat_memory_never_crosses_users(client):
    from app.chat import memory

    memory.clear()
    a, b = {"X-User-Id": "user-a"}, {"X-User-Id": "user-b"}
    client.post("/v1/chat", json={"message": "الكشري كام سعرة؟"}, headers=a)

    assert client.post("/v1/chat", json={"message": "ساعدني"}, headers=b).json()["intent"] != "dish_calories"
    # Anonymous callers share one bucket, so nothing is remembered for them.
    client.post("/v1/chat", json={"message": "الكشري كام سعرة؟"})
    assert client.post("/v1/chat", json={"message": "ساعدني"}).json()["intent"] != "dish_calories"


def test_a_follow_up_fragment_is_read_against_the_previous_question(offline):
    """The three exchanges that broke live: a vague follow-up, a weight, a fraction."""
    english = [
        {"role": "user", "content": "How many calories in koshari?"},
        {"role": "assistant", "content": "About 555 kcal in 500 g."},
    ]
    vague = answer("help me with that", settings=offline, history=english)
    assert vague["intent"] == "dish_calories"
    assert vague["grounding"]["dish"]["dish_id"] == "koshari"

    weighed = answer("and for 250 grams?", settings=offline, history=english)
    assert weighed["intent"] == "dish_calories"
    assert weighed["grounding"]["dish"]["requested_grams"] == 250.0
    assert weighed["grounding"]["dish"]["nutrition_at_requested_grams"]["kcal"] == 277.5
    assert "278" in weighed["reply"]

    arabic = [
        {"role": "user", "content": "الكشري كام سعرة؟"},
        {"role": "assistant", "content": "حوالي 555 سعرة."},
    ]
    half = answer("ولو نص الطبق؟", settings=offline, history=arabic)
    assert half["intent"] == "dish_calories"
    assert half["grounding"]["dish"]["requested_grams"] == 250.0
    assert "278" in half["reply"]


def test_a_short_question_with_its_own_topic_is_not_merged(offline):
    """A fragment is only a fragment when it points back; a new topic stands alone."""
    history = [
        {"role": "user", "content": "الكشري كام سعرة؟"},
        {"role": "assistant", "content": "حوالي 555 سعرة."},
    ]
    result = answer("امتحاني بكرة وانا متوتر", settings=offline, history=history)
    assert result["intent"] == "general"
    assert "dish" not in result["grounding"]

    water = answer("أشرب كام مية في اليوم؟", settings=offline, history=history, profile={"weight_kg": 82})
    assert water["intent"] == "water"


def test_a_general_answer_carries_only_the_sources_it_cites(offline, monkeypatch):
    """A citation the answer never used reads as proof. It must not be returned."""
    from dataclasses import replace

    from app.chat import providers

    monkeypatch.setattr(
        providers,
        "complete",
        lambda *a, **k: providers.LLMResult(
            text="For most people, 1.2-1.6 g of protein per kilogram of body weight a day is a good range.", status=200
        ),
    )
    enabled = replace(offline, llm_base_url="https://example.invalid/v1", llm_model="test-model")
    result = answer("How much protein should I eat to lose weight?", settings=enabled, lang="en")

    assert result["engine"] == "llm:test-model"
    assert result["sources"] == []


def test_only_a_linked_source_is_returned():
    from app.chat.engine import _cited_sources

    candidates = [
        {"title": "EFSA", "url": "https://www.efsa.europa.eu/en/efsajournal/pub/1459"},
        {"title": "ACSM", "url": "https://journals.lww.com/acsm-msse/fulltext/2007/02000/x.aspx"},
    ]
    cited = _cited_sources("Drink less than 1 L an hour (https://journals.lww.com/acsm-msse/fulltext/2007/02000/x.aspx).", candidates)
    assert [s["title"] for s in cited] == ["ACSM"]
    assert _cited_sources("Drink less than 1 L an hour.", candidates) == []


def test_an_english_question_is_retried_when_the_model_answers_in_arabic(offline, monkeypatch):
    from dataclasses import replace

    from app.chat import providers

    replies = iter(
        [
            "قبل التمرين اشرب ٤٠٠ مل من المية وخلال التمرين خد ١٥٠ مل كل ٢٠ دقيقة وحافظ على الترطيب الجيد.",
            "Drink 400-600 ml before training, then 150-250 ml every 15-20 minutes during it.",
        ]
    )
    monkeypatch.setattr(providers, "complete", lambda *a, **k: providers.LLMResult(text=next(replies), status=200))
    enabled = replace(offline, llm_base_url="https://example.invalid/v1", llm_model="test-model")
    result = answer("How much water should I drink during a workout?", settings=enabled, lang="en")

    assert result["engine"] == "llm:test-model"
    assert "Drink 400-600 ml" in result["reply"]


def test_a_reply_stuck_in_the_wrong_language_falls_back(offline, monkeypatch):
    from dataclasses import replace

    from app.chat import providers

    arabic = "قبل التمرين اشرب ٤٠٠ مل من المية وخلال التمرين خد ١٥٠ مل كل ٢٠ دقيقة وحافظ على الترطيب الجيد."
    monkeypatch.setattr(providers, "complete", lambda *a, **k: providers.LLMResult(text=arabic, status=200))
    enabled = replace(offline, llm_base_url="https://example.invalid/v1", llm_model="test-model")
    result = answer("How much water should I drink during a workout?", settings=enabled, lang="en")

    assert result["engine"] == "grounded"
    assert "wrong language" in result["grounding"]["llm"]["error"]
    # The fallback is the grounded note, and it is in English, not the model's Arabic.
    assert not any("\u0600" <= ch <= "\u06ff" for ch in result["reply"])
    assert len(result["reply"]) > 40


APP_BLOCK = """
My Healthy Life log for 2026-12-22 (these are the real figures; use them, do not estimate):
- Water drunk today: nothing logged yet
- Water goal today: not set on my profile
- Food today: nothing logged yet
- Sleep: no record today
- Cardio today: none logged
Rules for this answer: use only the figures above for anything about me, my day, my goal or my log."""


def test_the_app_log_block_is_not_the_question():
    from app.chat.engine import split_appended_context

    body, attached = split_appended_context("الكشري كام سعرة؟" + "\n\n" + APP_BLOCK.strip())
    assert body == "الكشري كام سعرة؟"
    assert attached.startswith("My Healthy Life log for")
    # A message with no block is left exactly as it was.
    assert split_appended_context("الكشري كام سعرة؟") == ("الكشري كام سعرة؟", "")
    # A bulleted block after a blank line is recognised without the app's marker.
    body, attached = split_appended_context("عايز أخس\n\n- one\n- two\n- three")
    assert body == "عايز أخس" and attached.count("- ") == 3


@pytest.mark.parametrize(
    "question,intent",
    [
        ("إزاي أنام أحسن؟", "general"),
        ("الكشري كام سعرة؟", "dish_calories"),
        ("عايز أخس", "general"),
    ],
)
def test_the_attached_log_block_does_not_change_what_was_asked(offline, question, intent):
    """The bug he reported: the app appends today's figures, and every question
    came back answered as a water question."""

    bare = answer(question, settings=offline)
    with_block = answer(question + "\n\n" + APP_BLOCK.strip(), settings=offline)

    assert bare["intent"] == intent
    assert with_block["intent"] == intent
    assert with_block["reply"] == bare["reply"]


def test_a_generic_word_does_not_pick_the_note(offline):
    """'أحسن' (better) put the ful note's answer under a question about sleep."""

    result = answer("إزاي أنام أحسن؟", settings=offline)
    assert result["grounding"]["knowledge"]["id"] == "sleep"
    assert "فول" not in result["reply"]

    unknown = answer("إزاي أذاكر أحسن؟", settings=offline)
    assert "knowledge" not in unknown["grounding"]
    assert unknown["reply"].strip()


def test_a_water_question_the_notes_do_not_answer_gets_no_other_note(offline):
    """Without a profile the water branch answered with whichever note scored
    highest, which is how 'ولو نص الكمية؟' got an answer about bread."""

    result = answer("ولو نص الكمية؟", settings=offline)
    assert "knowledge" not in result["grounding"]
    assert "عيش" not in result["reply"]
