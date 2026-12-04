"""
Backend API (Application Layer in Figure 2.3.1 of the report).

Responsibilities from Table 2.3.1: authenticate requests, receive the uploaded
image, forward it to the AI Inference Service, store results and return the
response to the app.

Public
    GET    /health
    GET    /v1/info                  classes, model card, red-flag list, disclaimer
Signed in (Authorization: Bearer <Firebase ID token>)
    GET    /v1/me                    profile + consent
    PUT    /v1/me/consent            save consent choice
    DELETE /v1/me/data               delete every scan and image of this user
    POST   /v1/auth/code | signup | reset | verify   email codes (see email_codes.py)
    POST   /v1/quality-check         image quality check only (the model's calibrated gate)
    POST   /v1/scans                 AI analysis (quality gate -> skin gate -> model) -> save -> result
    GET    /v1/scans                 history (newest first)
    GET    /v1/scans/{id}            one scan (+ images if they were saved)
    DELETE /v1/scans/{id}
    GET    /v1/plans, POST /v1/plans/purchase | cancel, POST /v1/ads/start | reward   (see plans.py)
"""

from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from . import email_codes, guidance, images, plans, quality
from .auth import User, current_user
from .config import Settings, get_settings
from .inference_client import InferenceClient
from .ratelimit import limiter
from .storage import Store, make_store

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("backend")


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    app.state.store = make_store(s)
    app.state.inference = InferenceClient(s)
    app.state.email_codes = email_codes.EmailCodes(s)
    if s.auth_mode == "dev":
        log.warning("AUTH_MODE=dev: anyone can sign in with a dev token. Never use this on a public server.")
    if s.storage_mode == "local":
        log.warning("STORAGE_MODE=local: data is kept in %s (not encrypted).", s.local_data_dir)
    yield
    await app.state.inference.close()


app = FastAPI(title="Skin Disease Detection Backend API", version="1.0.0", lifespan=lifespan)
app.include_router(email_codes.router)
app.include_router(plans.router)
_settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in _settings.cors_origins.split(",")],
    allow_methods=["*"],
    allow_headers=["*"],
)


def store(request: Request) -> Store:
    return request.app.state.store


def inference(request: Request) -> InferenceClient:
    return request.app.state.inference


async def read_upload(upload: UploadFile, s: Settings) -> bytes:
    limit = int(s.max_upload_mb * 1024 * 1024)
    data = await upload.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status_code=413, detail=f"The image is larger than {s.max_upload_mb:g} MB.")
    return data


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# Public
# ---------------------------------------------------------------------------

@app.get("/health")
async def health(inf: InferenceClient = Depends(inference)):
    return {"status": "ok", "inference": await inf.health()}


@app.get("/v1/info")
async def info(s: Settings = Depends(get_settings), inf: InferenceClient = Depends(inference)):
    card = await inf.model_info()
    model = None
    if card:
        model = {k: card.get(k) for k in ("version", "is_standin", "backbone", "feature_processing",
                                            "classifier", "final_model", "classes", "test_metrics")}
    card = card or {}
    return {
        "app_name": s.app_name,
        "inference_online": bool(card),
        # what the app can answer: the trained classes + "Other Disease" (open-set rule)
        "classes": card.get("output_classes") or card.get("classes", []),
        "model": model,
        "red_flags": guidance.RED_FLAGS,
        "body_sites": guidance.BODY_SITES,
        "consent_version": s.consent_version,
        "disclaimer": guidance.DISCLAIMER,
        "uncertain_threshold": _threshold(s, (card.get("gate") or {}).get("min_confidence")),
    }


def _threshold(s: Settings, model_value) -> float:
    if s.uncertain_threshold is not None:
        return s.uncertain_threshold
    return float(model_value) if model_value is not None else 0.5


# ---------------------------------------------------------------------------
# Profile and consent
# ---------------------------------------------------------------------------

class ConsentIn(BaseModel):
    accepted: bool
    allow_image_storage: bool = False   # keep my photos in my history
    allow_research_use: bool = False    # my saved photos may be used (without my name) to improve the model
    version: str | None = None


@app.get("/v1/me")
async def me(request: Request, user: User = Depends(current_user), st: Store = Depends(store),
             s: Settings = Depends(get_settings)):
    profile = await st.a("get_profile", user.uid) or {}
    plan = await plans.current_state(request, user.uid, s)
    return {"uid": user.uid, "email": user.email, "consent": profile.get("consent"), "plan": plan}


@app.put("/v1/me/consent")
async def set_consent(body: ConsentIn, user: User = Depends(current_user), st: Store = Depends(store),
                      s: Settings = Depends(get_settings)):
    consent = {
        "accepted": body.accepted,
        "allow_image_storage": body.allow_image_storage and body.accepted,
        "allow_research_use": body.allow_research_use and body.allow_image_storage and body.accepted,
        "version": body.version or s.consent_version,
        "updated_at": now_iso(),
    }
    profile = await st.a("upsert_profile", user.uid, {"email": user.email, "consent": consent})
    return {"uid": user.uid, "email": user.email, "consent": profile.get("consent")}


@app.delete("/v1/me/data", status_code=200)
async def delete_my_data(user: User = Depends(current_user), st: Store = Depends(store)):
    profile = await st.a("get_profile", user.uid) or {}
    n = await st.a("delete_user", user.uid)
    # The user's scans and consent are gone, but a plan they paid for stays
    keep = {k: profile[k] for k in ("subscription", "ads", "purchases") if profile.get(k)}
    if keep:
        await st.a("upsert_profile", user.uid, keep)
    return {"deleted_scans": n}


async def prune_free_history(uid: str, st: Store, s: Settings, plan: dict) -> None:
    """Free plan: scans older than FREE_HISTORY_DAYS are deleted."""
    days = plan["features"]["history_days"]
    if days:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        await st.a("delete_scans_before", uid, cutoff.isoformat(timespec="seconds"))


# ---------------------------------------------------------------------------
# Scanning
# ---------------------------------------------------------------------------

@app.post("/v1/quality-check")
async def quality_check(image: UploadFile = File(...), user: User = Depends(current_user),
                        s: Settings = Depends(get_settings), inf: InferenceClient = Depends(inference)):
    limiter.check(f"q:{user.uid}", s.rate_quality_per_minute, 60)
    data = await read_upload(image, s)
    img, clean_jpeg = images.read_and_sanitize(data, s.max_image_side_px)
    try:
        g = await inf.quality(clean_jpeg)
    except HTTPException as exc:
        if exc.status_code != 503:
            raise
        log.warning("AI service unreachable: using the local quality check")
        return quality.evaluate(img, s)
    return quality.from_gate([i["code"] for i in g.get("issues", [])], g.get("quality"))


@app.post("/v1/scans", status_code=201)
async def create_scan(
    image: UploadFile = File(...),
    save_image: bool = Form(False),
    body_site: str | None = Form(None),
    red_flags: str = Form(""),            # comma separated ids from /v1/info
    accept_warnings: bool = Form(False),  # kept for older app versions (the gate has no warnings now)
    user: User = Depends(current_user),
    st: Store = Depends(store),
    inf: InferenceClient = Depends(inference),
    s: Settings = Depends(get_settings),
):
    t0 = time.perf_counter()
    limiter.check(f"s:{user.uid}", s.rate_scans_per_minute, 60)
    limiter.check(f"sd:{user.uid}", s.rate_scans_per_day, 86400)

    profile = await st.a("get_profile", user.uid) or {}
    consent = profile.get("consent") or {}
    if not consent.get("accepted"):
        raise HTTPException(status_code=403, detail="Please accept the consent terms before scanning.")

    # Plan check BEFORE the model runs: a Pro token or an ad credit is needed.
    # It is only used up after a successful result (a rejected photo costs nothing).
    plan_view, _ = plans.state(profile, s)
    if not plan_view["can_scan"]:
        raise plans.locked(plan_view)

    data = await read_upload(image, s)
    img, clean_jpeg = images.read_and_sanitize(data, s.max_image_side_px)

    flags = [f for f in (x.strip() for x in red_flags.split(",")) if f in guidance.RED_FLAG_IDS]
    site = body_site if body_site in guidance.BODY_SITES else None

    # The AI service runs the notebook's gate first (quality, then "is this skin?").
    # It runs on the server, so a modified app cannot skip it. Nothing is saved for a rejected photo.
    pred = await inf.predict(clean_jpeg)
    status = pred.get("status", "OK")
    if status == "REJECTED_QUALITY":
        raise HTTPException(status_code=422, detail={
            "code": "poor_quality", **quality.from_gate(pred.get("issues", []), pred.get("quality"),
                                                        pred.get("message", ""))})
    if status == "REJECTED_NOT_SKIN":
        raise HTTPException(status_code=422, detail={
            "code": "not_skin", "message": quality.GATE_MESSAGES["NOT_SKIN"],
            **quality.from_gate(["NOT_SKIN"], pred.get("quality"))})
    if status != "OK":
        raise HTTPException(status_code=400, detail=pred.get("message") or "The photo could not be analysed.")

    threshold = _threshold(s, pred.get("min_confidence"))
    text = guidance.build_result_text(pred["predicted_class"], pred["confidence"], flags, threshold)
    gradcam_b64 = (pred.get("gradcam") or {}).get("image_jpeg_base64")

    # Store images only when the user allowed it in the consent AND for this scan
    store_images = bool(save_image and consent.get("allow_image_storage"))
    stored_image = images.to_jpeg(img, quality=80, max_side=800) if store_images else None
    stored_gradcam = None
    if store_images and gradcam_b64:
        import base64

        stored_gradcam = base64.b64decode(gradcam_b64)
    thumb = images.b64(images.to_jpeg(img, quality=70, max_side=160)) if store_images else None

    scan = {
        "id": uuid.uuid4().hex[:20],
        "created_at": now_iso(),
        "status": text["status"],
        "predicted_class": pred["predicted_class"],
        "confidence": round(pred["confidence"], 4),
        "probabilities": {k: round(v, 4) for k, v in pred["probabilities"].items()},
        "neutrosophic": pred.get("neutrosophic"),
        "risk": text["risk"],
        "guidance": text["guidance"],
        "disclaimer": text["disclaimer"],
        "closest_class": pred.get("closest_class", pred["predicted_class"]),
        "final_model": pred.get("final_model"),
        "body_site": site,
        "image_saved": store_images,
        # lets you later export only the photos people allowed for retraining
        "research_use_allowed": bool(store_images and consent.get("allow_research_use")),
        "thumbnail_base64": thumb,
        "quality": pred.get("quality") or {},
        "quality_warnings": [],
        "gate": {k: (pred.get("gate") or {}).get(k) for k in ("maha", "skin_ratio")},
        "model": {k: (pred.get("model") or {}).get(k) for k in ("version", "is_standin", "backbone",
                                                                 "feature_processing", "classifier",
                                                                 "final_model")},
        "timing": {**pred.get("timing", {}), "backend_total_ms": None},
    }
    await st.a("save_scan", user.uid, scan, stored_image, stored_gradcam)

    paid_with = "free"
    fresh = await st.a("get_profile", user.uid) or {}
    try:
        changes, paid_with = plans.consume(fresh, s)
        if changes:
            fresh = await st.a("upsert_profile", user.uid, changes)
    except HTTPException:
        # two scans at the same moment used the last credit; keep this result anyway
        log.warning("Scan %s finished without a credit left", scan["id"])

    scan["timing"]["backend_total_ms"] = round((time.perf_counter() - t0) * 1000, 1)
    return {**scan, "gradcam_base64": gradcam_b64, "paid_with": paid_with, "plan": plans.state(fresh, s)[0]}


@app.get("/v1/scans")
async def list_scans(request: Request, limit: int = 30, user: User = Depends(current_user),
                     st: Store = Depends(store), s: Settings = Depends(get_settings)):
    limit = max(1, min(limit, 100))
    await prune_free_history(user.uid, st, s, await plans.current_state(request, user.uid, s))
    items = await st.a("list_scans", user.uid, limit)
    keys = ("id", "created_at", "status", "predicted_class", "confidence", "body_site",
            "image_saved", "thumbnail_base64")
    return {"items": [{**{k: it.get(k) for k in keys}, "risk_level": (it.get("risk") or {}).get("level")}
                      for it in items]}


@app.get("/v1/scans/{scan_id}")
async def get_scan(request: Request, scan_id: str, user: User = Depends(current_user),
                   st: Store = Depends(store), s: Settings = Depends(get_settings)):
    await prune_free_history(user.uid, st, s, await plans.current_state(request, user.uid, s))
    scan = await st.a("get_scan", user.uid, scan_id)
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found")
    image, gradcam = (None, None)
    if scan.get("image_saved"):
        image, gradcam = await st.a("get_scan_images", user.uid, scan_id)
    return {**scan, "image_base64": images.b64(image), "gradcam_base64": images.b64(gradcam)}


@app.delete("/v1/scans/{scan_id}", status_code=200)
async def delete_scan(scan_id: str, user: User = Depends(current_user), st: Store = Depends(store)):
    if not await st.a("delete_scan", user.uid, scan_id):
        raise HTTPException(status_code=404, detail="Scan not found")
    return {"deleted": scan_id}
