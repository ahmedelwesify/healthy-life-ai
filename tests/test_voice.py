import pytest

from app.voice.parse import parse


@pytest.mark.parametrize(
    "text,dish,grams",
    [
        ("أكلت طبق كشري", "koshari", 500),
        ("اكلت نص طبق كشري", "koshari", 250),
        ("كلت ساندوتش فول", "ful_medames", 210),
        ("اكلت طبقين كشري", "koshari", 900),
    ],
)
def test_meal_parsing(text, dish, grams):
    result = parse(text)
    assert result.action == "meal"
    assert result.dish_id == dish
    assert result.grams == grams


@pytest.mark.parametrize(
    "text,ml",
    [
        ("شربت نص لتر", 500),
        ("شربت كوبايتين", 500),
        ("شربت ٥٠٠ مل", 500),
        ("شربت لتر مية", 1000),
        ("I drank 500 ml", 500),
    ],
)
def test_water_parsing(text, ml):
    result = parse(text)
    assert result.action == "water"
    assert result.ml == ml


def test_both_in_one_sentence_keeps_the_meal_and_says_so():
    result = parse("أكلت حواوشي وشربت لتر مية")
    assert result.action == "meal"
    assert result.needs_clarification is True


def test_vague_water_gets_one_glass_flagged():
    result = parse("شربت مية")
    assert result.action == "water"
    assert result.ml == 250
    assert result.quantity_source == "default"


def test_unknown_speech_asks_instead_of_guessing():
    result = parse("عملت حاجة كده")
    assert result.action == "unknown"
    assert result.needs_clarification is True
    assert "قولي" in result.message_ar


def test_voice_endpoint_without_asr_is_explicit(client, monkeypatch):
    monkeypatch.setenv("HLAI_ASR_BACKEND", "none")
    response = client.post("/v1/log/voice", files={"audio": ("a.wav", b"RIFF0000", "audio/wav")})
    assert response.status_code == 503
    assert "HLAI_ASR_BACKEND" in response.json()["detail"]


def test_parse_endpoint_and_status(client):
    assert client.post("/v1/voice/parse", json={"text": "أكلت نص طبق كشري"}).json()["dish_id"] == "koshari"
    assert "available" in client.get("/v1/voice/status").json()
