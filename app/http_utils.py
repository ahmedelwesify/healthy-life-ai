"""Shared request helpers."""

from __future__ import annotations

from io import BytesIO

from fastapi import HTTPException, UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_IMAGE_BYTES = 12 * 1024 * 1024

# A 12 MP phone photo is 12 million pixels; 40 million leaves room for a big
# camera photo and still refuses a decompression bomb, which is a small file that
# decodes into gigabytes of memory.
MAX_IMAGE_PIXELS = 40_000_000
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS

# The formats a photo upload can legitimately be. Anything else is refused before
# it is decoded.
ALLOWED_FORMATS = frozenset({"JPEG", "PNG", "WEBP"})


async def load_image(upload: UploadFile) -> Image.Image:
    raw = await upload.read()
    if len(raw) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image is too large; maximum size is 12 MB.")
    if not raw:
        raise HTTPException(status_code=400, detail="Empty image upload.")
    try:
        with Image.open(BytesIO(raw)) as opened:
            # Only the three formats a phone or a browser produces. Everything else
            # (TIFF, GIF, FPX, PDF, JPEG 2000) is a decoder the app never needs, and
            # the rarer decoders are where the image-library bugs live.
            if opened.format not in ALLOWED_FORMATS:
                raise HTTPException(
                    status_code=400,
                    detail="Upload a JPG, PNG or WebP image.",
                )
            width, height = opened.size
            if width * height > MAX_IMAGE_PIXELS:
                raise HTTPException(
                    status_code=413,
                    detail="That photo has too many pixels to process; the limit is 40 megapixels.",
                )
            image = opened.convert("RGB")
    except HTTPException:
        raise
    except Image.DecompressionBombError as error:
        raise HTTPException(
            status_code=413,
            detail="That photo has too many pixels to process; the limit is 40 megapixels.",
        ) from error
    except (UnidentifiedImageError, OSError) as error:
        raise HTTPException(status_code=400, detail="Upload a valid JPG, PNG or WebP image.") from error
    # Phone photos carry EXIF rotation; without this a portrait plate arrives sideways.
    try:
        image = ImageOps.exif_transpose(image)
    except Exception:  # pragma: no cover - malformed EXIF should not fail the request
        pass
    return image
