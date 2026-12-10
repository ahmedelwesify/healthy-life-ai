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
    assert "طبيب" in result["reply"] or "doctor" in result["reply"]


def test_eating_disorder_message_is_blocked(offline):
    result = answer("بعمل ترجيع بعد الأكل عشان أخس", settings=offline)
    assert result["blocked"] is True
    assert result["engine"] == "safety"


def test_unknown_question_does_not_invent(offline):
    result = answer("zzz qqq", settings=offline)
    assert result["intent"] == "general"
    assert "قاعدة المعلومات" in result["reply"] or "knowledge base" in result["reply"]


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
    assert "خطة تمارين" in result["reply"]

    english = answer("what should I eat before the gym", settings=offline)
    assert english["intent"] == "training"
    assert "training plan" in english["reply"]


def test_an_unrelated_question_still_gets_no_invented_answer(offline):
    for question in ("ما هو افضل بنك في مصر", "كيف اتعلم البرمجه"):
        result = answer(question, settings=offline)
        assert "knowledge" not in result["grounding"]
        assert "قاعدة المعلومات" in result["reply"]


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
