"""
Image loading, the upload gate's measurements, and model preprocessing.

Every function here is copied from the Kaggle notebook (v7). The server must
treat a photo EXACTLY like the notebook did, otherwise the CNN features shift
and the SVM / skin gate see values they were never trained or calibrated on.

    to_rgb_image, load_rgb   BLOCK 2 / 11  any format -> upright RGB; non-JPEG -> JPEG q95
    resize_model_input       BLOCK 11      PIL bilinear to 224x224 (same as Keras training)
    same_jpeg, apply_clahe   BLOCK 4
    custom_preprocess        BLOCK 4       JPEG q90 -> CLAHE -> EfficientNet preprocessing
    quality_metrics          BLOCK 11      size, blur, brightness, contrast
    skin_ratio               BLOCK 11      share of skin-coloured pixels
    quality_issues           BLOCK 12      the quality gate
"""

from __future__ import annotations

import io

import cv2
import numpy as np
from PIL import Image, ImageOps

from .gate_runtime import blur_crete

Image.MAX_IMAGE_PIXELS = 60_000_000  # refuse decompression bombs

try:  # iPhone HEIC photos (optional). The app sends JPEG, so this is only a fallback.
    from pillow_heif import register_heif_opener

    register_heif_opener()
except ImportError:  # pragma: no cover
    pass

IMG_SIZE = (224, 224)
JPEG_SAVE_QUALITY = 95   # BLOCK 2: non-JPEG uploads are re-saved as JPEG with this quality
JPEG_QUALITY = 90        # BLOCK 4: same_jpeg() quality inside custom_preprocess
RECOMPRESS_JPEG = False  # BLOCK 2 default


class ImageDecodeError(ValueError):
    pass


# ---------------------------------------------------------------------------
# Loading (BLOCK 2 + BLOCK 11)
# ---------------------------------------------------------------------------

def to_rgb_image(im: Image.Image) -> Image.Image:
    """Any PIL image (PNG with transparency, palette, CMYK, 16-bit, grayscale, HEIC,
    EXIF-rotated phone photo, ...) -> upright 8-bit RGB."""
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info):
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, (255, 255, 255))  # transparent -> white
        bg.paste(im, mask=im.split()[-1])
        return bg
    if im.mode.startswith("I") or im.mode == "F":  # 16-bit / float images
        a = np.asarray(im, dtype=np.float32)
        a = a / 257.0 if a.max() > 255 else a
        return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).convert("RGB")
    return im.convert("RGB")


def load_rgb(data: bytes) -> np.ndarray:
    """Raw bytes -> RGB uint8 array, converted like the training data (BLOCK 11 load_rgb)."""
    try:
        with Image.open(io.BytesIO(data)) as im:
            fmt = (im.format or "").upper()
            img = to_rgb_image(im)
        if fmt != "JPEG" or RECOMPRESS_JPEG:
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=JPEG_SAVE_QUALITY)
            buf.seek(0)
            img = Image.open(buf).convert("RGB")
        return np.array(img)
    except Exception as exc:  # noqa: BLE001
        raise ImageDecodeError(f"Could not read image: {exc}") from exc


def resize_model_input(rgb: np.ndarray) -> np.ndarray:
    """Exactly the resize Keras used for training (PIL bilinear)."""
    return np.array(Image.fromarray(rgb).resize(IMG_SIZE, Image.BILINEAR))


# ---------------------------------------------------------------------------
# Model preprocessing (BLOCK 4)
# ---------------------------------------------------------------------------

def apply_clahe(image: np.ndarray) -> np.ndarray:
    lab = cv2.cvtColor(image, cv2.COLOR_RGB2LAB)
    l, a, b = cv2.split(lab)
    l = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(l)
    return cv2.cvtColor(cv2.merge((l, a, b)), cv2.COLOR_LAB2RGB)


def same_jpeg(image: np.ndarray, quality: int = JPEG_QUALITY) -> np.ndarray:
    ok, buf = cv2.imencode(".jpg", cv2.cvtColor(image, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, int(quality)])
    return cv2.cvtColor(cv2.imdecode(buf, cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)


def custom_preprocess(image: np.ndarray, backbone_preprocess) -> np.ndarray:
    """Same JPEG -> CLAHE -> EfficientNet preprocessing. Used for validation, test AND inference."""
    image = same_jpeg(np.clip(image, 0, 255).astype(np.uint8))
    image = apply_clahe(image)
    return backbone_preprocess(image.astype(np.float32))


# ---------------------------------------------------------------------------
# Upload gate measurements (BLOCK 11) and quality gate (BLOCK 12)
# ---------------------------------------------------------------------------

def quality_metrics(rgb: np.ndarray) -> dict:
    h, w = rgb.shape[:2]
    gray = cv2.cvtColor(cv2.resize(rgb, (256, 256), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY)
    return {
        "min_side": int(min(h, w)),
        "blur": float(cv2.Laplacian(gray, cv2.CV_64F).var()),  # low = blurry
        "blur_crete": blur_crete(rgb),                         # v7: high = blurry
        "brightness": float(gray.mean()),
        "contrast": float(gray.std()),
    }


def skin_ratio(rgb224: np.ndarray) -> float:
    """Fraction of skin-coloured pixels (lenient: covers dark/light tones and red lesions)."""
    ycrcb = cv2.cvtColor(rgb224, cv2.COLOR_RGB2YCrCb)
    hsv = cv2.cvtColor(rgb224, cv2.COLOR_RGB2HSV)
    m_y = cv2.inRange(ycrcb, (0, 133, 77), (255, 185, 135)) > 0
    m_h1 = cv2.inRange(hsv, (0, 15, 40), (25, 255, 255)) > 0
    m_h2 = cv2.inRange(hsv, (170, 15, 40), (180, 255, 255)) > 0
    return float(np.mean(m_y & (m_h1 | m_h2)))


QUALITY_MESSAGES = {
    "LOW_RESOLUTION": "Image is too small ({min_side}px). Please upload a larger photo.",
    "TOO_DARK": "Image is too dark. Please retake it in better lighting.",
    "TOO_BRIGHT": "Image is overexposed / too bright. Please retake it without glare.",
    "FLAT_IMAGE": "Image looks blank or has almost no detail.",
    "BLURRY": "Image is blurry. Please upload a sharper, in-focus photo.",
}


def quality_issues(q: dict, gate: dict) -> list[tuple[str, str]]:
    """BLOCK 12 quality_issues(). gate = thresholds saved in gate.pkl."""
    issues = []
    if q["min_side"] < gate["min_side"]:
        issues.append(("LOW_RESOLUTION", QUALITY_MESSAGES["LOW_RESOLUTION"].format(min_side=q["min_side"])))
    if q["brightness"] < gate["bright_min"]:
        issues.append(("TOO_DARK", QUALITY_MESSAGES["TOO_DARK"]))
    if q["brightness"] > gate["bright_max"]:
        issues.append(("TOO_BRIGHT", QUALITY_MESSAGES["TOO_BRIGHT"]))
    if q["contrast"] < gate["min_contrast"]:
        issues.append(("FLAT_IMAGE", QUALITY_MESSAGES["FLAT_IMAGE"]))
    if q["blur"] < gate["blur_threshold"] or q["blur_crete"] > gate.get("blur_crete_max", 1.0):
        issues.append(("BLURRY", QUALITY_MESSAGES["BLURRY"]))
    return issues
