"""Reads a lab result: file or typed text in, an explained report out.

Two sources of text:

* a PDF whose text layer can be read (most lab PDFs printed from a portal),
* an image, when a vision-capable LLM is configured, or plain typed text.

The numbers always come from :mod:`app.labs.parser`, never from a language
model, so the value the app shows is the value printed on the report. A photo
with no OCR available does not guess: it answers ``needs_text`` and the app
offers the box to type the values in.
"""

from __future__ import annotations

import base64
import io
import logging
import re

from app.labs.parser import ParsedValue, parse
from app.settings import Settings

log = logging.getLogger(__name__)

MAX_FILE_BYTES = 12 * 1024 * 1024
PDF_TYPES = ("application/pdf",)
IMAGE_TYPES = ("image/jpeg", "image/jpg", "image/png", "image/webp")

DISCLAIMER_AR = (
    "ده شرح تعليمي للأرقام اللي في التحليل، ومش تشخيص ولا بديل عن زيارة الطبيب. "
    "الطبيب هو اللي يقرا التحليل مع تاريخك الصحي والأدوية اللي بتاخدها."
)
DISCLAIMER_EN = (
    "This explains the numbers in the report. It is not a diagnosis and not a substitute for seeing a "
    "doctor, who reads the result with your history and your medicines."
)
NEXT_STEPS_AR = (
    "خد التحليل معاك للطبيب. ولو عندك أي عرض مقلق زي تعب شديد أو دوخة أو ألم في الصدر أو حمى، "
    "متستناش نتيجة تانية وروح له بدري."
)
NEXT_STEPS_EN = (
    "Take the report to your doctor. If you have a worrying symptom such as severe tiredness, dizziness, "
    "chest pain or fever, do not wait for another test: see a doctor soon."
)
NO_VALUES_AR = (
    "مقدرناش نقرا أرقام من الملف ده. اكتب القيم اللي في التحليل في الخانة اللي تحت (اسم التحليل والقيمة "
    "زي ما هما مكتوبين)، وهنشرحهم لك."
)
NO_VALUES_EN = (
    "We could not read numbers from this file. Type the values from the report into the box below "
    "(the test name and the value as printed) and we will explain them."
)


class UnsupportedFile(Exception):
    pass


class FileTooLarge(Exception):
    pass


def _pdf_text(content: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ImportError:  # pragma: no cover - pypdf is in requirements
        log.warning("pypdf is not installed; cannot read a PDF lab report")
        return ""
    try:
        reader = PdfReader(io.BytesIO(content))
        pages = [page.extract_text() or "" for page in reader.pages[:8]]
        return "\n".join(pages)
    except Exception as error:  # pragma: no cover - a broken PDF is data, not a crash
        log.warning("PDF text extraction failed: %s", error)
        return ""


_VISION_PROMPT = (
    "Transcribe every line of this lab result exactly as printed: the test name, the value, the unit and "
    "the reference range. Keep one line per test. Do not translate, do not add comments, do not explain. "
    "If the image is not a lab result, answer with the single word NONE."
)


def _vision_text(content: bytes, mime: str, settings: Settings) -> str:
    """OCR through a configured vision model, when one is available."""
    if not settings.llm_enabled:
        return ""
    import json
    import urllib.error
    import urllib.request

    encoded = base64.b64encode(content).decode("ascii")
    body = json.dumps(
        {
            "model": settings.llm_model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": _VISION_PROMPT},
                        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{encoded}"}},
                    ],
                }
            ],
            "temperature": 0,
            "max_tokens": 1200,
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        settings.llm_base_url.rstrip("/") + "/chat/completions",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {settings.llm_api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            payload = json.loads(response.read().decode("utf-8"))
        text = payload["choices"][0]["message"]["content"] or ""
    except (urllib.error.URLError, KeyError, IndexError, json.JSONDecodeError, TimeoutError) as error:
        log.warning("vision OCR failed, falling back to typed text: %s", error)
        return ""
    if text.strip().upper().startswith("NONE"):
        return ""
    return text


def extract_text(filename: str, mime: str, content: bytes, settings: Settings) -> tuple[str, str]:
    """(text, source) for an upload. Raises when the type is not supported."""
    if len(content) > MAX_FILE_BYTES:
        raise FileTooLarge("The file is larger than 12 MB.")
    lowered = (filename or "").lower()
    kind = (mime or "").lower()

    if kind in PDF_TYPES or lowered.endswith(".pdf"):
        return _pdf_text(content), "pdf"
    if kind in IMAGE_TYPES or re.search(r"\.(jpe?g|png|webp)$", lowered):
        return _vision_text(content, kind or "image/jpeg", settings), "image"
    if kind.startswith("text/") or lowered.endswith((".txt", ".csv")):
        return content.decode("utf-8", errors="replace"), "text"
    raise UnsupportedFile("Upload a PDF, a JPG/PNG/WebP photo, or a text file.")


def _range_text(value: ParsedValue) -> str:
    if value.range_low is not None and value.range_high is not None:
        return f"{value.range_low:g} - {value.range_high:g}"
    if value.range_high is not None:
        return f"< {value.range_high:g}"
    if value.range_low is not None:
        return f"> {value.range_low:g}"
    return "—"


def _value_payload(value: ParsedValue) -> dict:
    analyte = value.analyte
    return {
        "id": analyte.id,
        "name_en": analyte.name_en,
        "name_ar": analyte.name_ar,
        "value": value.value,
        "unit": value.unit,
        "range_low": value.range_low,
        "range_high": value.range_high,
        "range_text": _range_text(value),
        "status": value.status,
        "label_en": value.label_en,
        "label_ar": value.label_ar,
        "explanation_en": analyte.explanation_en,
        "explanation_ar": analyte.explanation_ar,
        "range_from_report": value.from_report_range,
        "converted_from": value.converted_from,
        "line": value.line,
    }


def _ar_count(count: int) -> str:
    """Egyptian Arabic counts: one value, two values, then the number and the plural."""
    if count == 1:
        return "قيمة واحدة"
    if count == 2:
        return "قيمتين"
    return f"{count} قيم"


def _join_ar(names: list[str]) -> str:
    return "، ".join(names)


def _join_en(names: list[str]) -> str:
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def build_report(
    text: str,
    *,
    lang: str = "ar",
    sex: str | None = None,
    source: str = "text",
) -> dict:
    """The response body for POST /v1/labs/read."""
    values, unread = parse(text, sex=sex)
    if not values:
        return {
            "status": "needs_text" if source == "image" else "empty",
            "source": source,
            "values": [],
            "out_of_range": [],
            "summary_ar": NO_VALUES_AR,
            "summary_en": NO_VALUES_EN,
            "not_medical_advice": True,
            "disclaimer_ar": DISCLAIMER_AR,
            "disclaimer_en": DISCLAIMER_EN,
            "next_steps_ar": NEXT_STEPS_AR,
            "next_steps_en": NEXT_STEPS_EN,
        }

    outside = [value for value in values if value.out_of_range]
    normal = [value for value in values if value.status == "normal"]

    parts_ar = [f"قرينا {_ar_count(len(values))} من التحليل."]
    parts_en = [f"We read {len(values)} {'value' if len(values) == 1 else 'values'} from the report."]
    if outside:
        names_ar = [f"{value.analyte.name_ar} ({value.label_ar})" for value in outside]
        names_en = [f"{value.analyte.name_en} ({value.label_en})" for value in outside]
        parts_ar.append(f"{_ar_count(len(outside))} برّه المدى الطبيعي: {_join_ar(names_ar)}.")
        parts_en.append(
            f"{len(outside)} {'is' if len(outside) == 1 else 'are'} outside the usual range: "
            f"{_join_en(names_en)}."
        )
        if normal:
            parts_ar.append(f"و{_ar_count(len(normal))} جوه المدى.")
            parts_en.append(f"The other {len(normal)} are inside the range.")
    else:
        if len(values) == 1:
            parts_ar.append("القيمة اللي قريناها جوه المدى الطبيعي.")
        elif len(values) == 2:
            parts_ar.append("القيمتين اللي قريناهم جوه المدى الطبيعي.")
        else:
            parts_ar.append("كل القيم اللي قريناها جوه المدى الطبيعي.")
        parts_en.append(
            "The value we read is inside the usual range."
            if len(values) == 1
            else "Every value we read is inside the usual range."
        )
    parts_ar.append("الطبيب هو اللي يقرا النتيجة في سياق حالتك، والأرقام لوحدها مش تشخيص.")
    parts_en.append("A doctor reads the result in context; numbers alone are not a diagnosis.")
    if unread:
        parts_ar.append(f"(في {unread} سطر مقريناهوش.)")
        parts_en.append(f"({unread} lines could not be read.)")

    return {
        "status": "ok",
        "source": source,
        "values": [_value_payload(value) for value in values],
        "out_of_range": [value.analyte.id for value in outside],
        "out_of_range_count": len(outside),
        "read_count": len(values),
        "unread_lines": unread,
        "summary_ar": " ".join(parts_ar),
        "summary_en": " ".join(parts_en),
        "not_medical_advice": True,
        "disclaimer_ar": DISCLAIMER_AR,
        "disclaimer_en": DISCLAIMER_EN,
        "next_steps_ar": NEXT_STEPS_AR,
        "next_steps_en": NEXT_STEPS_EN,
    }
