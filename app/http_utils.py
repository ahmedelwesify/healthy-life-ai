"""Shared request helpers."""

from __future__ import annotations

from io import BytesIO

from fastapi import HTTPException, UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_IMAGE_BYTES = 12 * 1024 * 1024


async def load_image(upload: UploadFile) -> Image.Image:
    raw = await upload.read()
    if len(raw) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image is too large; maximum size is 12 MB.")
    if not raw:
        raise HTTPException(status_code=400, detail="Empty image upload.")
    try:
        with Image.open(BytesIO(raw)) as opened:
            image = opened.convert("RGB")
    except (UnidentifiedImageError, OSError) as error:
        raise HTTPException(status_code=400, detail="Upload a valid JPG, PNG or WebP image.") from error
    # Phone photos carry EXIF rotation; without this a portrait plate arrives sideways.
    try:
        image = ImageOps.exif_transpose(image)
    except Exception:  # pragma: no cover - malformed EXIF should not fail the request
        pass
    return image
