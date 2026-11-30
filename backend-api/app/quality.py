"""
Automatic image quality check (report section 2.1.2 "Image quality" and the
"Image Quality Check" step of Figure 2.3.2).

Since the v4 notebook, the REAL gate runs in the AI service: its thresholds
were calibrated on the training photos (BLOCK 11) and it also checks that the
photo shows skin. from_gate() turns that result into the app's format.
The local check below (measure / evaluate) is only a fallback for when the AI
service cannot be reached, and is used by tools/calibrate_quality.py.

Checks:
  size        the short side must be at least q_min_side_px
  blur        variance of the Laplacian (low = blurry)
  brightness  mean brightness, and the share of burnt-out (glare) pixels
  framing     share of skin-coloured pixels (YCrCb rule), so the affected
              skin fills the photo

"error" issues block the scan. "warning" issues let the user continue anyway.
The thresholds live in config.py. Calibrate them on your own dataset with
tools/calibrate_quality.py so that good photos are not rejected.
"""

from __future__ import annotations

import cv2
import numpy as np
from PIL import Image

from .config import Settings

MESSAGES = {
    "too_small": "The photo is too small. Move closer or use a higher resolution.",
    "very_blurry": "The photo is very blurry. Hold the phone still and tap the skin on screen to focus.",
    "blurry": "The photo looks a little blurry. A sharper photo gives a more reliable result.",
    "too_dark": "The photo is too dark. Move to daylight or a bright room.",
    "dark": "The photo is a bit dark. More light will help.",
    "too_bright": "The photo is too bright. Avoid direct flash or strong sunlight.",
    "glare": "Part of the photo is washed out by glare. Turn off the flash or change the angle.",
    "little_skin": "Skin fills only a small part of the photo. Move closer so the affected area fills most of the frame.",
}


# Plain-language text for the AI service's gate codes (BLOCK 12 of the notebook)
GATE_MESSAGES = {
    "LOW_RESOLUTION": "The photo is too small. Move closer or use a higher resolution.",
    "TOO_DARK": "The photo is too dark. Move to daylight or a bright room.",
    "TOO_BRIGHT": "The photo is too bright or washed out. Avoid direct flash or strong sunlight.",
    "FLAT_IMAGE": "The photo looks blank or has almost no detail.",
    "BLURRY": "The photo is blurry. Hold the phone still and tap the skin on screen to focus.",
    "NOT_SKIN": ("This does not look like a photo of skin. Take a clear, close-up photo "
                 "where the affected skin fills most of the frame."),
}


def from_gate(codes: list[str], metrics: dict | None = None, fallback_message: str = "") -> dict:
    """AI-service gate result -> {ok, can_continue, issues[{code, severity, message}], metrics}."""
    issues = [{"code": c.lower(), "severity": "error",
               "message": GATE_MESSAGES.get(c, fallback_message or "The photo cannot be analysed.")}
              for c in codes]
    return {"ok": not issues, "can_continue": not issues, "issues": issues, "metrics": metrics or {},
            "source": "model_gate"}


def measure(img: Image.Image) -> dict:
    rgb = np.asarray(img, dtype=np.uint8)
    h, w = rgb.shape[:2]

    # Work on a copy whose short side is 512 px so the numbers do not depend on camera resolution
    scale = 512 / min(h, w)
    small = cv2.resize(rgb, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_AREA)

    gray = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY)
    # Scale to a mean brightness of 128 first. Otherwise the Laplacian variance
    # drops with the square of brightness and a dim but sharp photo looks "blurry".
    norm = gray.astype(np.float32) * (128.0 / max(float(gray.mean()), 1.0))
    blur_score = float(cv2.Laplacian(norm, cv2.CV_32F).var())

    hsv = cv2.cvtColor(small, cv2.COLOR_RGB2HSV)
    v = hsv[:, :, 2]
    brightness = float(v.mean())
    overexposed_ratio = float((v >= 250).mean())

    ycrcb = cv2.cvtColor(small, cv2.COLOR_RGB2YCrCb)
    cr, cb = ycrcb[:, :, 1], ycrcb[:, :, 2]
    skin = (cr >= 133) & (cr <= 180) & (cb >= 77) & (cb <= 135)
    skin_ratio = float(skin.mean())

    return {
        "width": int(w),
        "height": int(h),
        "blur_score": round(blur_score, 2),
        "brightness": round(brightness, 2),
        "overexposed_ratio": round(overexposed_ratio, 4),
        "skin_ratio": round(skin_ratio, 4),
    }


def evaluate(img: Image.Image, s: Settings) -> dict:
    m = measure(img)
    issues = []

    def add(code, severity):
        issues.append({"code": code, "severity": severity, "message": MESSAGES[code]})

    if min(m["width"], m["height"]) < s.q_min_side_px:
        add("too_small", "error")

    brightness_error = False
    if m["brightness"] < s.q_dark_error:
        add("too_dark", "error")
        brightness_error = True
    elif m["brightness"] < s.q_dark_warning:
        add("dark", "warning")
    elif m["brightness"] > s.q_bright_error:
        add("too_bright", "error")
        brightness_error = True

    # The sharpness score falls when a photo is very dark or washed out, so in
    # that case we only report the lighting problem (the real cause).
    if not brightness_error:
        if m["blur_score"] < s.q_blur_error:
            add("very_blurry", "error")
        elif m["blur_score"] < s.q_blur_warning:
            add("blurry", "warning")

    if m["overexposed_ratio"] > s.q_glare_warning:
        add("glare", "warning")

    if m["skin_ratio"] < s.q_skin_warning:
        add("little_skin", "warning")

    has_error = any(i["severity"] == "error" for i in issues)
    return {
        "ok": not issues,
        "can_continue": not has_error,
        "issues": issues,
        "metrics": m,
    }
