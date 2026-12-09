"""Voice logging: Arabic audio in, a meal or water entry written to the log."""

from __future__ import annotations

import anyio
from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field

from app.data.catalog import get_dish
from app.tracking.store import Store
from app.voice.parse import parse
from app.voice.transcribe import AsrUnavailable, AudioUnreadable, available, get_transcriber

router = APIRouter(tags=["voice"])

MAX_AUDIO_BYTES = 10 * 1024 * 1024
SUFFIXES = {
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/mpeg": ".mp3",
    "audio/mp4": ".m4a",
    "audio/ogg": ".ogg",
    "audio/webm": ".webm",
    "video/webm": ".webm",
}


@router.get("/v1/voice/status")
def voice_status():
    return available()


@router.post("/v1/log/voice")
async def log_voice(
    request: Request,
    audio: UploadFile = File(..., description="Short clip, Arabic, one sentence"),
    day: str | None = None,
    dry_run: bool = False,
):
    """Transcribe, parse, and write to the same log the other endpoints use.

    `dry_run=true` returns what would be logged without writing, which is what the
    app should use to show "I heard: أكلت طبق كشري - 555 kcal. Confirm?" before saving.
    """

    raw = await audio.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty audio upload.")
    if len(raw) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Audio too large; maximum 10 MB.")

    suffix = SUFFIXES.get((audio.content_type or "").split(";")[0], ".wav")
    try:
        # Whisper on CPU takes seconds. Run it off the event loop so the food and water
        # endpoints keep answering while a clip is being transcribed.
        transcription = await anyio.to_thread.run_sync(
            lambda: get_transcriber().transcribe(raw, suffix=suffix)
        )
    except AsrUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except AudioUnreadable as error:
        raise HTTPException(status_code=400, detail=str(error)) from error

    parsed = parse(transcription["text"])
    result = {
        "transcription": transcription,
        "parsed": parsed.as_dict(),
        "logged": None,
    }

    if parsed.needs_clarification or parsed.action == "unknown" or dry_run:
        return result

    store: Store = request.app.state.store
    if parsed.action == "water" and parsed.ml:
        total = store.add_water(parsed.ml, day)
        result["logged"] = {"type": "water", "ml": parsed.ml, "day_total_ml": total}
    elif parsed.action == "meal" and parsed.dish_id and parsed.grams:
        dish = get_dish(parsed.dish_id)
        if dish is None:
            raise HTTPException(status_code=422, detail=f"Parsed dish not in catalog: {parsed.dish_id}")
        nutrition = dish.nutrition(parsed.grams)
        entry = store.add_meal(
            dish_id=dish.id,
            name_en=dish.name_en,
            grams=parsed.grams,
            nutrition=nutrition,
            day=day,
            source="voice",
            confidence=parsed.confidence,
        )
        result["logged"] = {"type": "meal", "entry": entry, "day_totals": store.day_summary(day)}
    return result


class ParseRequest(BaseModel):
    text: str = Field(min_length=1, max_length=500)


@router.post("/v1/voice/parse")
def parse_text(payload: ParseRequest):
    """Text-only parser: used by tests and by the app's typed fallback.

    Same code path as the audio endpoint after transcription, so the parsing can be
    tested exhaustively without any audio.
    """

    return parse(payload.text).as_dict()
