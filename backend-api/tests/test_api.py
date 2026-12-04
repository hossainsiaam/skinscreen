"""
Backend API tests. They use dev auth, local storage and a fake inference
service, so they run without Firebase or the model.

    pytest -q
"""

import io
import os
import tempfile

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

os.environ["AUTH_MODE"] = "dev"
os.environ["STORAGE_MODE"] = "local"
os.environ["LOCAL_DATA_DIR"] = tempfile.mkdtemp()
os.environ["RATE_SCANS_PER_MINUTE"] = "50"
os.environ["PLANS_ENFORCED"] = "false"  # plan rules are tested in test_plans.py

from app.main import app  # noqa: E402

AUTH = {"Authorization": "Bearer dev:student@ewubd.edu"}
OTHER = {"Authorization": "Bearer dev:someone@else.com"}


CLASSES = ["Dermatitis", "Normal Skin", "Psoriasis"]


class FakeInference:
    """Behaves like the v4 AI service: gate first, then 3 classes + Other Disease."""

    def __init__(self, cls="Psoriasis", conf=0.91, status="OK", issues=None, closest=None):
        self.cls, self.conf, self.status, self.issues = cls, conf, status, issues or []
        self.closest = closest or cls
        self.calls = 0

    async def health(self):
        return {"status": "ok", "model_loaded": True}

    async def model_info(self, max_age_s=300):
        return {"version": "test", "is_standin": False, "classes": CLASSES,
                "output_classes": [*CLASSES, "Other Disease"], "final_model": "CNN softmax",
                "backbone": "EfficientNetB0", "feature_processing": "Neutrosophic",
                "classifier": "StandardScaler + SVC", "gate": {"min_confidence": 0.5}}

    async def quality(self, jpeg):
        img = Image.open(io.BytesIO(jpeg)).convert("L")
        a = np.asarray(img, dtype=np.float32)
        codes = []
        if min(img.size) < 96:
            codes.append("LOW_RESOLUTION")
        if a.mean() < 35:
            codes.append("TOO_DARK")
        return {"ok": not codes, "issues": [{"code": c, "message": c} for c in codes],
                "quality": {"min_side": min(img.size), "brightness": float(a.mean())}}

    async def predict(self, jpeg):
        self.calls += 1
        Image.open(io.BytesIO(jpeg)).verify()
        if self.status != "OK":
            return {"status": self.status, "issues": self.issues, "message": "rejected",
                    "quality": {"min_side": 600}}
        rest = (1 - self.conf) / 2
        probs = {c: (self.conf if c == self.closest else rest) for c in CLASSES}
        tiny = io.BytesIO()
        Image.new("RGB", (32, 32), (255, 0, 0)).save(tiny, "JPEG")
        import base64

        return {
            "status": "OK", "predicted_class": self.cls, "closest_class": self.closest,
            "predicted_index": CLASSES.index(self.closest), "confidence": self.conf,
            "min_confidence": 0.5, "probabilities": probs, "final_model": "CNN softmax",
            "neutrosophic": {"T": 0.4, "I": 0.3, "F": 0.2},
            "gate": {"maha": 1200.0, "skin_ratio": 0.9},
            "quality": {"min_side": 600, "blur": 150.0, "brightness": 130.0, "contrast": 40.0},
            "gradcam": {"image_jpeg_base64": base64.b64encode(tiny.getvalue()).decode()},
            "timing": {"total_ms": 100.0},
            "model": {"version": "test", "is_standin": False, "final_model": "CNN softmax"},
        }

    async def close(self):
        pass


def skin_jpeg(w=800, h=600, exif_gps=False, blur=False, dark=False) -> bytes:
    rng = np.random.default_rng(1)
    arr = np.clip(np.array([190, 140, 110]) + rng.normal(0, 18, (h, w, 3)), 0, 255).astype(np.uint8)
    if blur:
        arr = cv2.GaussianBlur(arr, (0, 0), 12)
    if dark:
        arr = (arr * 0.1).astype(np.uint8)
    img = Image.fromarray(arr)
    buf = io.BytesIO()
    if exif_gps:
        exif = img.getexif()
        exif[0x010F] = "PhoneMaker"  # Make
        img.save(buf, "JPEG", exif=exif)
    else:
        img.save(buf, "JPEG", quality=92)
    return buf.getvalue()


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        c.app.state.inference = FakeInference()
        yield c


def consent(client, headers=AUTH, store_images=True):
    r = client.put("/v1/me/consent", headers=headers, json={"accepted": True, "allow_image_storage": store_images})
    assert r.status_code == 200, r.text


def test_info_is_public(client):
    r = client.get("/v1/info")
    assert r.status_code == 200
    body = r.json()
    assert body["classes"] == [*CLASSES, "Other Disease"]
    assert body["uncertain_threshold"] == 0.5 and body["model"]["final_model"] == "CNN softmax"
    assert len(body["red_flags"]) >= 5 and "not a medical diagnosis" in body["disclaimer"]


def test_auth_required(client):
    assert client.get("/v1/scans").status_code == 401
    assert client.get("/v1/scans", headers={"Authorization": "Bearer nonsense"}).status_code == 401


def test_scan_requires_consent(client):
    r = client.post("/v1/scans", headers={"Authorization": "Bearer dev:new@user.com"},
                    files={"image": ("a.jpg", skin_jpeg(), "image/jpeg")})
    assert r.status_code == 403


def test_quality_check_uses_model_gate(client):
    good = client.post("/v1/quality-check", headers=AUTH, files={"image": ("a.jpg", skin_jpeg(), "image/jpeg")}).json()
    assert good["can_continue"] is True and good["source"] == "model_gate", good
    dark = client.post("/v1/quality-check", headers=AUTH,
                       files={"image": ("a.jpg", skin_jpeg(dark=True), "image/jpeg")}).json()
    assert dark["can_continue"] is False and [i["code"] for i in dark["issues"]] == ["too_dark"]
    assert "too dark" in dark["issues"][0]["message"]
    small = client.post("/v1/quality-check", headers=AUTH,
                        files={"image": ("a.jpg", skin_jpeg(60, 60), "image/jpeg")}).json()
    assert any(i["code"] == "low_resolution" for i in small["issues"])


def test_quality_check_falls_back_when_ai_service_is_down(client):
    from fastapi import HTTPException

    class Down(FakeInference):
        async def quality(self, jpeg):
            raise HTTPException(status_code=503, detail="down")

    client.app.state.inference = Down()
    dark = client.post("/v1/quality-check", headers=AUTH,
                       files={"image": ("a.jpg", skin_jpeg(dark=True), "image/jpeg")}).json()
    assert dark["can_continue"] is False and any(i["code"] == "too_dark" for i in dark["issues"])
    client.app.state.inference = FakeInference()


def test_rejects_non_images(client):
    r = client.post("/v1/quality-check", headers=AUTH, files={"image": ("a.jpg", b"%PDF-1.4 hello", "image/jpeg")})
    assert r.status_code == 400


def test_full_scan_flow_with_history_and_delete(client):
    consent(client)
    r = client.post(
        "/v1/scans", headers=AUTH,
        files={"image": ("a.jpg", skin_jpeg(exif_gps=True), "image/jpeg")},
        data={"save_image": "true", "body_site": "Elbow", "red_flags": "joint_pain,made_up_flag"},
    )
    assert r.status_code == 201, r.text
    scan = r.json()
    assert scan["predicted_class"] == "Psoriasis" and scan["status"] == "ok"
    assert scan["risk"]["level"] == "high" and scan["risk"]["red_flags"] == ["joint_pain"]
    assert scan["image_saved"] is True and scan["thumbnail_base64"]
    assert scan["gradcam_base64"]
    assert "not a medical diagnosis" in scan["disclaimer"]

    hist = client.get("/v1/scans", headers=AUTH).json()["items"]
    assert hist[0]["id"] == scan["id"] and hist[0]["risk_level"] == "high"

    detail = client.get(f"/v1/scans/{scan['id']}", headers=AUTH).json()
    assert detail["image_base64"] and detail["gradcam_base64"]
    import base64

    stored = Image.open(io.BytesIO(base64.b64decode(detail["image_base64"])))
    assert max(stored.size) <= 800
    assert len(stored.getexif()) == 0, "EXIF metadata must be stripped before storing"

    # another user cannot read it
    assert client.get(f"/v1/scans/{scan['id']}", headers=OTHER).status_code == 404

    assert client.delete(f"/v1/scans/{scan['id']}", headers=AUTH).status_code == 200
    assert client.get(f"/v1/scans/{scan['id']}", headers=AUTH).status_code == 404


def test_image_not_stored_without_permission(client):
    consent(client, headers=OTHER, store_images=False)
    r = client.post("/v1/scans", headers=OTHER, files={"image": ("a.jpg", skin_jpeg(), "image/jpeg")},
                    data={"save_image": "true"})
    assert r.status_code == 201
    scan = r.json()
    assert scan["image_saved"] is False and scan["thumbnail_base64"] is None
    detail = client.get(f"/v1/scans/{scan['id']}", headers=OTHER).json()
    assert detail["image_base64"] is None


def test_quality_gate_on_scan(client):
    consent(client)
    client.app.state.inference = FakeInference(status="REJECTED_QUALITY", issues=["BLURRY"])
    r = client.post("/v1/scans", headers=AUTH, files={"image": ("a.jpg", skin_jpeg(), "image/jpeg")})
    detail = r.json()["detail"]
    assert r.status_code == 422 and detail["code"] == "poor_quality"
    assert detail["issues"][0]["code"] == "blurry" and detail["can_continue"] is False
    client.app.state.inference = FakeInference()


def test_not_skin_is_rejected_and_not_saved(client):
    consent(client, headers=OTHER)
    before = len(client.get("/v1/scans", headers=OTHER).json()["items"])
    client.app.state.inference = FakeInference(status="REJECTED_NOT_SKIN", issues=["NOT_SKIN"])
    r = client.post("/v1/scans", headers=OTHER, files={"image": ("a.jpg", skin_jpeg(), "image/jpeg")})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "not_skin"
    assert "skin" in r.json()["detail"]["message"]
    assert len(client.get("/v1/scans", headers=OTHER).json()["items"]) == before
    client.app.state.inference = FakeInference()


def test_other_disease_result(client):
    consent(client)
    client.app.state.inference = FakeInference("Other Disease", 0.45, closest="Dermatitis")
    body = client.post("/v1/scans", headers=AUTH, files={"image": ("a.jpg", skin_jpeg(), "image/jpeg")}).json()
    # low confidence does not turn "Other Disease" into "not clear": it already says "see a doctor"
    assert body["status"] == "ok" and body["predicted_class"] == "Other Disease"
    assert body["closest_class"] == "Dermatitis" and body["risk"]["level"] == "consult"
    assert "different skin condition" in body["guidance"]["title"]
    client.app.state.inference = FakeInference()


def test_normal_skin_result(client):
    consent(client)
    client.app.state.inference = FakeInference("Normal Skin", 0.88)
    body = client.post("/v1/scans", headers=AUTH, files={"image": ("a.jpg", skin_jpeg(), "image/jpeg")}).json()
    assert body["status"] == "ok" and body["guidance"]["title"] == "Looks like normal skin"
    assert body["risk"]["level"] == "routine" and body["final_model"] == "CNN softmax"
    client.app.state.inference = FakeInference()


def test_inconclusive_uses_model_min_confidence(client):
    consent(client)
    client.app.state.inference = FakeInference("Dermatitis", 0.45)
    body = client.post("/v1/scans", headers=AUTH, files={"image": ("a.jpg", skin_jpeg(), "image/jpeg")}).json()
    assert body["status"] == "inconclusive" and body["risk"]["level"] == "consult"
    # 0.55 is above the model's MIN_CONFIDENCE (0.50), so it is a normal result
    client.app.state.inference = FakeInference("Dermatitis", 0.55)
    body = client.post("/v1/scans", headers=AUTH, files={"image": ("a.jpg", skin_jpeg(), "image/jpeg")}).json()
    assert body["status"] == "ok"
    client.app.state.inference = FakeInference()


def test_delete_all_my_data(client):
    consent(client)
    client.post("/v1/scans", headers=AUTH, files={"image": ("a.jpg", skin_jpeg(), "image/jpeg")})
    r = client.delete("/v1/me/data", headers=AUTH)
    assert r.status_code == 200 and r.json()["deleted_scans"] >= 1
    assert client.get("/v1/scans", headers=AUTH).json()["items"] == []
    assert client.get("/v1/me", headers=AUTH).json()["consent"] is None


def test_rate_limit():
    from app.ratelimit import RateLimiter
    from fastapi import HTTPException

    rl = RateLimiter()
    for _ in range(3):
        rl.check("k", 3, 60)
    with pytest.raises(HTTPException) as e:
        rl.check("k", 3, 60)
    assert e.value.status_code == 429


def test_unverified_email_is_refused(monkeypatch):
    """Firebase mode: a token whose email is not verified gets 403 email_not_verified."""
    import firebase_admin.auth as fb_auth
    from fastapi import HTTPException

    from app import auth as auth_mod

    monkeypatch.setattr(auth_mod, "get_firebase_app", lambda: None, raising=False)
    import app.firebase_app as fa

    monkeypatch.setattr(fa, "get_firebase_app", lambda: None)
    monkeypatch.setattr(fb_auth, "verify_id_token",
                        lambda token, app=None: {"uid": "u1", "email": "fake@nowhere.test", "email_verified": False})
    with pytest.raises(HTTPException) as e:
        auth_mod._verify_firebase("tok", True)
    assert e.value.status_code == 403 and e.value.detail["code"] == "email_not_verified"

    monkeypatch.setattr(fb_auth, "verify_id_token",
                        lambda token, app=None: {"uid": "u1", "email": "real@x.com", "email_verified": True})
    assert auth_mod._verify_firebase("tok", True).uid == "u1"
    # can be switched off for testing
    monkeypatch.setattr(fb_auth, "verify_id_token",
                        lambda token, app=None: {"uid": "u2", "email": "a@b.c", "email_verified": False})
    assert auth_mod._verify_firebase("tok", False).uid == "u2"
