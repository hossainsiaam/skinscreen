"""Free and Pro plans: ad credits, Pro tokens, monthly reset, 30 day history, demo purchase."""

import os
import tempfile
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("AUTH_MODE", "dev")
os.environ.setdefault("STORAGE_MODE", "local")
os.environ.setdefault("LOCAL_DATA_DIR", tempfile.mkdtemp())

from app import plans  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402
from app.ratelimit import limiter  # noqa: E402

from .test_api import FakeInference, skin_jpeg  # noqa: E402

T0 = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)


@pytest.fixture()
def c(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "plans_enforced", True)
    monkeypatch.setattr(s, "ad_seconds", 1)
    monkeypatch.setattr(s, "payments_mode", "demo")
    limiter._hits.clear()
    with TestClient(app) as client:
        client.app.state.inference = FakeInference(cls="Dermatitis", conf=0.9)
        yield client


def user(name):
    return {"Authorization": f"Bearer dev:{name}@plans.test"}


def agree(c, h):
    assert c.put("/v1/me/consent", headers=h, json={"accepted": True, "allow_image_storage": True}).status_code == 200


def scan(c, h):
    return c.post("/v1/scans", headers=h, files={"image": ("a.jpg", skin_jpeg(), "image/jpeg")})


def watch_ad(c, h):
    r = c.post("/v1/ads/start", headers=h)
    assert r.status_code == 200, r.text
    return c.post("/v1/ads/reward", headers=h, json={"ad_id": r.json()["ad_id"]})


def test_price_list_matches_the_report(c):
    body = c.get("/v1/plans").json()
    opts = {o["id"]: (o["price_bdt"], o["per_month_bdt"]) for o in body["pro"]["options"]}
    assert opts == {"pro_1m": (250, 250), "pro_3m": (650, 217), "pro_6m": (1150, 192)}
    assert body["currency"] == "BDT"


def test_free_user_needs_two_ads_per_screening(c):
    h = user("free")
    agree(c, h)
    me = c.get("/v1/me", headers=h).json()["plan"]
    assert me["plan"] == "free" and me["can_scan"] is False
    assert me["features"] == {"gradcam": True, "banner_ads": True, "report_download": False, "history_days": 30}

    r = scan(c, h)
    assert r.status_code == 402 and r.json()["detail"]["code"] == "scan_locked"

    assert watch_ad(c, h).json()["ads"] == {"per_scan": 2, "watched": 1, "credits": 0, "seconds": 1}
    after = watch_ad(c, h).json()
    assert after["ads"]["credits"] == 1 and after["can_scan"] is True

    r = scan(c, h)
    assert r.status_code == 201 and r.json()["paid_with"] == "ad" and r.json()["gradcam_base64"]
    assert r.json()["plan"]["can_scan"] is False
    assert scan(c, h).status_code == 402


def test_rejected_photo_does_not_use_the_credit(c):
    h = user("reject")
    agree(c, h)
    watch_ad(c, h)
    watch_ad(c, h)
    c.app.state.inference = FakeInference(status="REJECTED_QUALITY", issues=["BLURRY"])
    assert scan(c, h).status_code == 422
    assert c.get("/v1/me", headers=h).json()["plan"]["ads"]["credits"] == 1


def test_ad_must_be_watched_to_the_end(c, monkeypatch):
    monkeypatch.setattr(get_settings(), "ad_seconds", 30)
    h = user("skipper")
    agree(c, h)
    ad = c.post("/v1/ads/start", headers=h).json()
    r = c.post("/v1/ads/reward", headers=h, json={"ad_id": ad["ad_id"]})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "ad_too_short"
    r = c.post("/v1/ads/reward", headers=h, json={"ad_id": "made-up"})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "ad_unknown"


def test_unused_credits_are_capped(c):
    h = user("hoarder")
    agree(c, h)
    for _ in range(4):
        watch_ad(c, h)
    assert c.post("/v1/ads/start", headers=h).status_code == 409
    assert c.get("/v1/me", headers=h).json()["plan"]["ads"]["credits"] == 2


def test_pro_purchase_tokens_and_features(c):
    h = user("pro")
    agree(c, h)
    r = c.post("/v1/plans/purchase", headers=h, json={"option": "pro_3m"})
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["plan"] == "pro" and p["tokens"]["left"] == 30 and p["option"] == "pro_3m"
    assert p["features"] == {"gradcam": True, "banner_ads": False, "report_download": True, "history_days": None}

    r = scan(c, h)
    assert r.status_code == 201 and r.json()["paid_with"] == "token"
    assert r.json()["plan"]["tokens"]["left"] == 29

    assert c.post("/v1/plans/purchase", headers=h, json={"option": "gold"}).status_code == 400
    assert c.post("/v1/plans/cancel", headers=h).json()["plan"] == "free"


def test_payments_off_refuses_purchase(c, monkeypatch):
    monkeypatch.setattr(get_settings(), "payments_mode", "off")
    h = user("nopay")
    r = c.post("/v1/plans/purchase", headers=h, json={"option": "pro_1m"})
    assert r.status_code == 501


def test_tokens_reset_each_month_and_do_not_carry_over():
    s = get_settings().model_copy(update={"plans_enforced": True})
    prof = plans.activate({}, "pro_3m", s, payment="demo", now=T0)
    for _ in range(30):
        changes, paid = plans.consume(prof, s, now=T0 + timedelta(days=3))
        assert paid == "token"
        prof = {**prof, **changes}
    view, _ = plans.state(prof, s, now=T0 + timedelta(days=3))
    assert view["tokens"]["left"] == 0 and view["can_scan"] is False

    # day 31: a new month starts with 30 tokens, not 30 + leftovers
    view, changes = plans.state(prof, s, now=T0 + timedelta(days=31))
    assert view["tokens"]["left"] == 30 and changes["subscription"]["period_index"] == 1

    # after 90 days the plan ends
    view, _ = plans.state(prof, s, now=T0 + timedelta(days=91))
    assert view["plan"] == "free" and view["tokens"] is None


def test_pro_out_of_tokens_can_still_use_ads():
    s = get_settings().model_copy(update={"plans_enforced": True})
    prof = plans.activate({}, "pro_1m", s, payment="demo", now=T0)
    prof["subscription"]["tokens_used"] = 30
    prof["ads"] = {"credits": 1}
    changes, paid = plans.consume(prof, s, now=T0 + timedelta(days=1))
    assert paid == "ad" and changes["ads"]["credits"] == 0


def test_buying_again_adds_time():
    s = get_settings()
    prof = plans.activate({}, "pro_1m", s, payment="demo", now=T0)
    prof = {**prof, **plans.activate(prof, "pro_3m", s, payment="demo", now=T0 + timedelta(days=10))}
    end = datetime.fromisoformat(prof["subscription"]["expires_at"])
    assert end == T0 + timedelta(days=120)
    assert len(prof["purchases"]) == 2


def test_free_history_older_than_30_days_is_deleted(c):
    h = user("history")
    agree(c, h)
    store = c.app.state.store
    uid = c.get("/v1/me", headers=h).json()["uid"]
    now = datetime.now(timezone.utc)
    for days, sid in ((40, "old0000000000000000a"), (5, "new0000000000000000a")):
        store.save_scan(uid, {"id": sid, "created_at": (now - timedelta(days=days)).isoformat(timespec="seconds"),
                              "status": "ok", "predicted_class": "Dermatitis", "confidence": 0.9}, None, None)
    ids = [i["id"] for i in c.get("/v1/scans", headers=h).json()["items"]]
    assert ids == ["new0000000000000000a"]
    assert c.get("/v1/scans/old0000000000000000a", headers=h).status_code == 404


def test_pro_keeps_old_history(c):
    h = user("prohistory")
    agree(c, h)
    c.post("/v1/plans/purchase", headers=h, json={"option": "pro_1m"})
    store = c.app.state.store
    uid = c.get("/v1/me", headers=h).json()["uid"]
    old = (datetime.now(timezone.utc) - timedelta(days=60)).isoformat(timespec="seconds")
    store.save_scan(uid, {"id": "oldpro00000000000000", "created_at": old, "status": "ok",
                          "predicted_class": "Psoriasis", "confidence": 0.8}, None, None)
    assert [i["id"] for i in c.get("/v1/scans", headers=h).json()["items"]] == ["oldpro00000000000000"]


def test_deleting_scans_keeps_the_paid_plan(c):
    h = user("keepplan")
    agree(c, h)
    c.post("/v1/plans/purchase", headers=h, json={"option": "pro_6m"})
    assert c.delete("/v1/me/data", headers=h).status_code == 200
    assert c.get("/v1/me", headers=h).json()["plan"]["plan"] == "pro"
