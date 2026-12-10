"""Voice logging: Arabic audio in, a meal or water entry written to the log."""

from __future__ import annotations

import anyio
from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field

from app.data.catalog import get_dish
from app.security import CurrentUser
from app.tracking.store import Store
from app.voice.parse import parse
from app.voice.transcribe import AsrUnavailable, AudioUnreadable, available, get_transcriber

router = APIRouter(tags=["voice"])

MAX_AUDIO_BYTES = 10 * 1024 * 1024
def suffix_for(raw: bytes, content_type: str | None) -> str:
    """Pick the file suffix from the bytes, not only from the header.

    Browsers disagree about what they send for a recording: a webm clip can
    arrive as application/octet-stream or with no type at all. The first bytes
    say what the container really is, so they win, and the declared type is the
    fallback.
    """

    head = raw[:16]
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return ".wav"
    if head[:4] == b"OggS":
        return ".ogg"
    if head[:4] == b"\x1aE\xdf\xa3":
        return ".webm"
    if head[4:8] == b"ftyp":
        return ".m4a"
    if head[:3] == b"ID3" or head[:2] == b"\xff\xfb":
        return ".mp3"
    return SUFFIXES.get((content_type or "").split(";")[0], ".wav")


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
    user_id: str = CurrentUser,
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

    suffix = suffix_for(raw, audio.content_type)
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
        total = store.add_water(parsed.ml, day, user_id=user_id)
        result["logged"] = {"type": "water", "ml": parsed.ml, "day_total_ml": total}
    elif parsed.action == "meal" and parsed.items:
        # Every food the sentence named is written, not only the first: one spoken
        # sentence is often a whole meal.
        entries = []
        for item in parsed.items:
            dish = get_dish(item.dish_id)
            if dish is None:
                raise HTTPException(status_code=422, detail=f"Parsed dish not in catalog: {item.dish_id}")
            entries.append(
                store.add_meal(
                    dish_id=dish.id,
                    name_en=dish.name_en,
                    grams=item.grams,
                    nutrition=item.nutrition,
                    day=day,
                    source="voice",
                    confidence=parsed.confidence,
                    user_id=user_id,
                )
            )
        result["logged"] = {
            "type": "meal",
            # "entry" stays for clients that read one line; "entries" is all of them.
            "entry": entries[0],
            "entries": entries,
            "day_totals": store.day_summary(day, user_id=user_id),
        }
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
