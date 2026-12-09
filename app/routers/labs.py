"""Lab result reading: a photo, a PDF or typed values in, an explained report out."""

from __future__ import annotations

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field

from app.labs.reader import FileTooLarge, UnsupportedFile, build_report, extract_text

router = APIRouter(tags=["labs"])

_TEXT_MAX = 20000


class LabTextRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=_TEXT_MAX, description="The lines of the report, as printed")
    lang: str = Field("ar", description="ar or en")
    sex: str | None = Field(None, description="male or female; picks the right reference range")


@router.post("/v1/labs/read")
async def read_lab_file(
    request: Request,
    file: UploadFile | None = File(None, description="PDF, JPG, PNG or WebP of the report"),
    text: str | None = Form(None, description="Typed values, used when there is no file"),
    lang: str = Form("ar"),
    sex: str | None = Form(None),
):
    if file is None and not (text or "").strip():
        raise HTTPException(status_code=400, detail="Send a file or the report text.")
    if text and len(text) > _TEXT_MAX:
        raise HTTPException(status_code=413, detail="Text is longer than 20000 characters.")

    if file is not None:
        content = await file.read()
        try:
            extracted, source = extract_text(file.filename or "", file.content_type or "", content, request.app.state.settings)
        except FileTooLarge as error:
            raise HTTPException(status_code=413, detail=str(error)) from error
        except UnsupportedFile as error:
            raise HTTPException(status_code=415, detail=str(error)) from error
        if not extracted.strip() and (text or "").strip():
            # The upload gave nothing (a photo with no OCR): the typed values win.
            return build_report(text or "", lang=lang, sex=sex, source="text")
        return build_report(extracted, lang=lang, sex=sex, source=source)

    return build_report(text or "", lang=lang, sex=sex, source="text")


@router.post("/v1/labs/read-text")
def read_lab_text(payload: LabTextRequest):
    return build_report(payload.text, lang=payload.lang, sex=payload.sex, source="text")
