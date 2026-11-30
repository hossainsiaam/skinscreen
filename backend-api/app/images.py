"""
Upload validation and sanitising (report section 2.1.4, "Input validation" and
"Data minimization").

* The file must really be a JPEG / PNG / WEBP / HEIC-converted image, not just
  have the right name. We decode it to check.
* EXIF metadata is removed. Phone photos can carry GPS location, phone model
  and time; none of that is needed, so it is never stored.
* Very large photos are scaled down.
"""

from __future__ import annotations

import base64
import io

from fastapi import HTTPException
from PIL import Image, ImageOps, UnidentifiedImageError

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP", "MPO"}  # MPO = multi-picture JPEG from some phones

Image.MAX_IMAGE_PIXELS = 40_000_000  # refuse decompression bombs


def read_and_sanitize(data: bytes, max_side: int) -> tuple[Image.Image, bytes]:
    """Return (RGB PIL image, clean JPEG bytes without EXIF)."""
    if not data:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    try:
        img = Image.open(io.BytesIO(data))
        fmt = img.format
        img.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise HTTPException(status_code=400, detail="This file is not a readable image.") from exc
    if fmt not in ALLOWED_FORMATS:
        raise HTTPException(status_code=415, detail=f"Unsupported image type {fmt}. Use JPEG or PNG.")

    img = ImageOps.exif_transpose(img)  # keep the rotation, then drop all metadata
    if img.mode != "RGB":
        img = img.convert("RGB")
    if max(img.size) > max_side:
        img.thumbnail((max_side, max_side), Image.LANCZOS)
    return img, to_jpeg(img, quality=92)


def to_jpeg(img: Image.Image, quality: int = 85, max_side: int | None = None) -> bytes:
    if max_side and max(img.size) > max_side:
        img = img.copy()
        img.thumbnail((max_side, max_side), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality, optimize=True)  # no exif= argument -> no metadata
    return buf.getvalue()


def b64(data: bytes | None) -> str | None:
    return base64.b64encode(data).decode("ascii") if data else None
