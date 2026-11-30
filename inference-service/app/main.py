"""
AI Inference Service (AI Inference Layer in Figure 2.3.1 of the report).

Only the Backend API should call this service. It is protected with a shared
secret sent in the X-API-Key header.

Endpoints
    GET  /health       liveness + whether the model is loaded
    GET  /model-info   classes, final model, gate thresholds, version, test metrics
    POST /quality      multipart "image" -> quality gate only (fast, no CNN)
    POST /predict      multipart "image" -> full analysis (BLOCK 12 of the notebook):
                       status OK / REJECTED_QUALITY / REJECTED_NOT_SKIN, class, confidence,
                       probabilities, T/I/F, Grad-CAM
"""

from __future__ import annotations

import logging
import os
import secrets
import threading
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, UploadFile

from .pipeline import ModelNotLoadedError, SkinPipeline
from .preprocessing import ImageDecodeError

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("inference")

MODEL_DIR = os.getenv("MODEL_DIR", os.path.join(os.path.dirname(__file__), "..", "models"))
API_KEY = os.getenv("INFERENCE_API_KEY", "")
MAX_UPLOAD_MB = float(os.getenv("MAX_UPLOAD_MB", "10"))
GRADCAM_LAYER = os.getenv("GRADCAM_LAYER", "top_conv")

pipeline = SkinPipeline(MODEL_DIR, gradcam_layer=GRADCAM_LAYER)
# One prediction at a time keeps memory flat on small free-tier machines.
_predict_lock = threading.Lock()


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        pipeline.load()
    except Exception as exc:  # noqa: BLE001
        # Keep the server up so /health can report the problem.
        pipeline.load_error = f"{type(exc).__name__}: {exc}"
        log.exception("Model failed to load")
    if not API_KEY:
        log.warning("INFERENCE_API_KEY is empty: anyone who knows the URL can call /predict. Set it in production.")
    yield


app = FastAPI(title="Skin Disease Inference Service", version="1.0.0", lifespan=lifespan)


def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    if not API_KEY:
        return
    if not x_api_key or not secrets.compare_digest(x_api_key, API_KEY):
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key")


@app.get("/health")
def health():
    return {
        "status": "ok" if pipeline.loaded else "model_not_loaded",
        "model_loaded": pipeline.loaded,
        "error": pipeline.load_error,
    }


@app.get("/model-info", dependencies=[Depends(require_api_key)])
def model_info():
    if not pipeline.loaded:
        raise HTTPException(status_code=503, detail=pipeline.load_error or "Model not loaded")
    return pipeline.model_card()


def _read(image: UploadFile) -> bytes:
    data = image.file.read(int(MAX_UPLOAD_MB * 1024 * 1024) + 1)
    if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"Image larger than {MAX_UPLOAD_MB} MB")
    if not data:
        raise HTTPException(status_code=400, detail="Empty file")
    return data


@app.post("/quality", dependencies=[Depends(require_api_key)])
def quality(image: UploadFile = File(..., description="JPEG or PNG skin photo")):
    data = _read(image)
    try:
        return pipeline.quality_check(data)
    except ImageDecodeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ModelNotLoadedError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/predict", dependencies=[Depends(require_api_key)])
def predict(
    image: UploadFile = File(..., description="JPEG or PNG skin photo"),
    gradcam: bool = Query(True, description="Return a Grad-CAM overlay"),
    gate: bool = Query(True, description="False = skip the quality/skin gate (evaluation only)"),
):
    data = _read(image)
    try:
        with _predict_lock:
            return pipeline.analyze(data, include_gradcam=gradcam, bypass_gate=not gate)
    except ImageDecodeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ModelNotLoadedError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
