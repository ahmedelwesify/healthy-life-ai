"""Optional speech-to-text for Arabic voice logging.

Same shape as the food backends: the service runs without it, and the voice endpoint
returns a clear 503 explaining what to install instead of pretending to hear something.

Backends
    faster_whisper  pip install faster-whisper   (recommended: fastest on CPU)
    transformers    transformers + torch, Whisper via pipeline (already installed for CLIP)
    none            disabled

Egyptian Arabic is the target. Whisper handles MSA well and Egyptian colloquial
reasonably at `small` and above; `tiny` is only good enough to prove the pipeline.
Set HLAI_ASR_MODEL accordingly.
"""

from __future__ import annotations

import logging
import os
import tempfile
import threading
from pathlib import Path

log = logging.getLogger(__name__)


class AsrUnavailable(RuntimeError):
    """Speech-to-text is not installed or not configured."""


class AudioUnreadable(ValueError):
    """The upload is not audio this backend can decode."""


class Transcriber:
    def __init__(self, backend: str, model_name: str, language: str = "ar") -> None:
        self.backend = backend
        self.model_id = model_name
        self.language = language
        self._lock = threading.Lock()
        self._model = None

    def _load(self):
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is not None:
                return self._model
            if self.backend == "faster_whisper":
                try:
                    from faster_whisper import WhisperModel
                except ImportError as error:
                    raise AsrUnavailable(
                        "faster-whisper is not installed. Run `pip install faster-whisper`, or set "
                        "HLAI_ASR_BACKEND=transformers, or leave voice logging off."
                    ) from error
                try:
                    self._model = WhisperModel(
                        self._faster_whisper_name(self.model_id), device="cpu", compute_type="int8"
                    )
                except Exception as error:  # a missing model or a bad id is a 503, not a 500
                    raise AsrUnavailable(
                        f"faster-whisper could not load the model {self.model_id!r}: {error}. "
                        "Bake the model into the image, or set HLAI_ASR_MODEL to a local directory."
                    ) from error
            elif self.backend == "transformers":
                try:
                    from transformers import pipeline
                except ImportError as error:
                    raise AsrUnavailable(
                        "transformers is not installed. Run `pip install -r requirements-ai.txt`."
                    ) from error
                self._model = pipeline(
                    "automatic-speech-recognition", model=self.model_id, chunk_length_s=30
                )
            else:
                raise AsrUnavailable(
                    "Voice logging is disabled. Set HLAI_ASR_BACKEND to faster_whisper or transformers."
                )
            return self._model

    @staticmethod
    def _faster_whisper_name(model_id: str) -> str:
        """Map a transformers-style id onto the name faster-whisper expects.

        faster-whisper treats any id containing a slash as a Hugging Face repo id, so the
        transformers default `openai/whisper-small` would be fetched as a repo that holds
        no CTranslate2 weights. A size name (`small`) or a local directory is what it needs.
        """

        name = (model_id or "").strip()
        if name.startswith("openai/whisper-"):
            return name[len("openai/whisper-") :]
        return name

    def transcribe(self, audio: bytes, suffix: str = ".wav") -> dict:
        model = self._load()
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as handle:
            handle.write(audio)
            path = handle.name
        try:
            if self.backend == "faster_whisper":
                segments, info = model.transcribe(path, language=self.language, beam_size=1)
                text = " ".join(segment.text.strip() for segment in segments).strip()
                duration = getattr(info, "duration", None)
            else:
                result = model(path, generate_kwargs={"language": self.language})
                text = (result.get("text") or "").strip()
                duration = None
        except (OSError, ValueError, RuntimeError, IndexError, KeyError) as error:
            # A clip the decoder cannot read is the caller's problem. Anything else
            # (a crash inside the model, a missing file) must stay a server fault, so
            # the except list stays narrow and the cause is logged.
            log.warning("audio decode failed (%s): %s", type(error).__name__, error)
            raise AudioUnreadable(
                "That clip could not be decoded as audio. Send wav, mp3, m4a, ogg or webm."
            ) from error
        finally:
            Path(path).unlink(missing_ok=True)
        return {
            "text": text,
            "backend": self.backend,
            "model": self.model_id,
            "language": self.language,
            "audio_seconds": round(duration, 1) if duration else None,
        }


_cache: dict[str, Transcriber] = {}


def get_transcriber() -> Transcriber:
    backend = os.getenv("HLAI_ASR_BACKEND", "none").strip().lower()
    model = os.getenv("HLAI_ASR_MODEL", "openai/whisper-small").strip()
    language = os.getenv("HLAI_ASR_LANGUAGE", "ar").strip()
    key = f"{backend}:{model}:{language}"
    if key not in _cache:
        _cache[key] = Transcriber(backend, model, language)
    return _cache[key]


def available() -> dict:
    transcriber = get_transcriber()
    info = {"backend": transcriber.backend, "model": transcriber.model_id, "language": transcriber.language}
    if transcriber.backend == "none":
        info["available"] = False
        info["hint"] = "Set HLAI_ASR_BACKEND=faster_whisper (or transformers) to enable voice logging."
        return info
    try:
        if transcriber.backend == "faster_whisper":
            import faster_whisper  # noqa: F401
        else:
            import transformers  # noqa: F401
        info["available"] = True
    except ImportError:
        info["available"] = False
        info["hint"] = f"The {transcriber.backend} package is not installed."
    return info
