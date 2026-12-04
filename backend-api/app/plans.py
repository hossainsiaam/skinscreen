"""
Plans: Free (rewarded ads) and Pro (paid).

Free
    * each screening is unlocked by watching ADS_PER_SCAN (2) short rewarded ads
    * banner ads in the app
    * scan history is kept for FREE_HISTORY_DAYS (30) days, then deleted
Pro (1, 3 or 6 months)
    * PRO_TOKENS_PER_PERIOD (30) screenings every PRO_PERIOD_DAYS (30) days,
      unused tokens are not carried over
    * no banner ads, full history, downloadable report
    * when the tokens run out, the user can still unlock a screening with ads
Every plan gets the Grad-CAM heat map.

Everything is checked HERE on the server, so a modified app cannot get free
screenings. The data lives in the user's profile document:

    subscription: {plan, option, price_bdt, started_at, expires_at, period_index, tokens_used}
    ads:          {pending_id, pending_started_at, watched, credits}
    purchases:    [{option, price_bdt, at, payment}]   (last 20)

Payments: PAYMENTS_MODE=demo switches the plan without taking money, so the
whole flow can be shown in the prototype. A real gateway (Google Play Billing,
bKash or SSLCommerz) would call activate() after it confirms the payment.
Real rewarded ads (AdMob) would confirm each ad with a server side callback;
here the server only checks that enough time passed between start and reward.

    GET  /v1/plans                 price list (public)
    POST /v1/plans/purchase        {option}  demo payment
    POST /v1/plans/cancel          back to Free (demo only)
    POST /v1/ads/start             a rewarded ad starts
    POST /v1/ads/reward            {ad_id}  the ad finished
"""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from .auth import User, current_user
from .config import Settings, get_settings
from .ratelimit import limiter

router = APIRouter(tags=["plans"])

# Year 1 prices (Table 5.4 of the report), in BDT
PRO_OPTIONS = [
    {"id": "pro_1m", "months": 1, "days": 30, "price_bdt": 250},
    {"id": "pro_3m", "months": 3, "days": 90, "price_bdt": 650},
    {"id": "pro_6m", "months": 6, "days": 180, "price_bdt": 1150},
]
OPTIONS = {o["id"]: o for o in PRO_OPTIONS}


def _utc(now: datetime | None = None) -> datetime:
    return now or datetime.now(timezone.utc)


def _iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).isoformat(timespec="seconds")


def _parse(t: str | None) -> datetime | None:
    if not t:
        return None
    d = datetime.fromisoformat(t)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def catalog(s: Settings) -> dict:
    return {
        "currency": "BDT",
        "payments_mode": s.payments_mode,
        "free": {
            "id": "free",
            "name": "Free",
            "price_bdt": 0,
            "features": [
                f"Watch {s.ads_per_scan} short ads to unlock each screening",
                "Heat map showing where the app looked",
                "Advice on when to see a doctor",
                f"History kept for {s.free_history_days} days",
            ],
            "limits": ["Ads shown in the app", "No report download"],
        },
        "pro": {
            "id": "pro",
            "name": "Pro",
            "features": [
                f"{s.pro_tokens_per_period} screenings every month, no ads to watch",
                "Heat map showing where the app looked",
                "Download a report of each result",
                "History kept for as long as you are on Pro",
                "No ads in the app",
            ],
            "limits": ["Unused screenings do not carry over to the next month"],
            "options": [
                {**o, "per_month_bdt": round(o["price_bdt"] / o["months"]),
                 "label": f"{o['months']} month" + ("s" if o["months"] > 1 else "")}
                for o in PRO_OPTIONS
            ],
        },
    }


def _roll_period(sub: dict, now: datetime, s: Settings) -> tuple[dict, datetime]:
    """Tokens reset every PRO_PERIOD_DAYS counted from the start of the plan."""
    started = _parse(sub["started_at"])
    period = timedelta(days=s.pro_period_days)
    index = max(0, int((now - started) / period))
    if sub.get("period_index") != index:
        sub = {**sub, "period_index": index, "tokens_used": 0}
    return sub, started + (index + 1) * period


def state(profile: dict, s: Settings, now: datetime | None = None) -> tuple[dict, dict]:
    """
    Returns (view for the app, profile fields that changed and should be saved).
    """
    now = _utc(now)
    changes: dict = {}
    sub = profile.get("subscription") or {}
    expires = _parse(sub.get("expires_at"))
    pro = sub.get("plan") == "pro" and expires is not None and expires > now

    tokens = None
    if pro:
        rolled, resets_at = _roll_period(sub, now, s)
        if rolled != sub:
            changes["subscription"] = sub = rolled
        used = int(sub.get("tokens_used", 0))
        tokens = {
            "per_period": s.pro_tokens_per_period,
            "used": used,
            "left": max(0, s.pro_tokens_per_period - used),
            "resets_at": _iso(min(resets_at, expires)),
        }

    ads = profile.get("ads") or {}
    credits = int(ads.get("credits", 0))
    can_scan = (not s.plans_enforced) or bool(tokens and tokens["left"] > 0) or credits > 0
    view = {
        "plan": "pro" if pro else "free",
        "plan_name": "Pro" if pro else "Free",
        "option": sub.get("option") if pro else None,
        "expires_at": sub.get("expires_at") if pro else None,
        "tokens": tokens,
        "ads": {
            "per_scan": s.ads_per_scan,
            "watched": int(ads.get("watched", 0)),
            "credits": credits,
            "seconds": s.ad_seconds,
        },
        "features": {
            "gradcam": True,
            "banner_ads": not pro,
            "report_download": pro,
            "history_days": None if pro else s.free_history_days,
        },
        "can_scan": can_scan,
        "enforced": s.plans_enforced,
        "payments_mode": s.payments_mode,
    }
    return view, changes


def activate(profile: dict, option_id: str, s: Settings, payment: str, now: datetime | None = None) -> dict:
    """Profile fields after a paid (or demo) purchase. Buying again while on Pro adds the time."""
    now = _utc(now)
    opt = OPTIONS.get(option_id)
    if not opt:
        raise HTTPException(status_code=400, detail={"code": "unknown_plan", "message": "Unknown plan."})
    sub = profile.get("subscription") or {}
    expires = _parse(sub.get("expires_at"))
    if sub.get("plan") == "pro" and expires and expires > now:
        sub = {**sub, "option": option_id, "price_bdt": opt["price_bdt"],
               "expires_at": _iso(expires + timedelta(days=opt["days"]))}
    else:
        sub = {"plan": "pro", "option": option_id, "price_bdt": opt["price_bdt"], "started_at": _iso(now),
               "expires_at": _iso(now + timedelta(days=opt["days"])), "period_index": 0, "tokens_used": 0}
    purchases = [*(profile.get("purchases") or []),
                 {"option": option_id, "price_bdt": opt["price_bdt"], "at": _iso(now), "payment": payment}][-20:]
    return {"subscription": sub, "purchases": purchases}


def consume(profile: dict, s: Settings, now: datetime | None = None) -> tuple[dict, str]:
    """Profile fields after one successful screening, and what paid for it ("token", "ad" or "free")."""
    if not s.plans_enforced:
        return {}, "free"
    view, changes = state(profile, s, now)
    if view["tokens"] and view["tokens"]["left"] > 0:
        sub = changes.get("subscription") or profile["subscription"]
        return {"subscription": {**sub, "tokens_used": int(sub.get("tokens_used", 0)) + 1}}, "token"
    ads = profile.get("ads") or {}
    if int(ads.get("credits", 0)) > 0:
        return {**changes, "ads": {**ads, "credits": int(ads["credits"]) - 1}}, "ad"
    raise locked(view)


def locked(view: dict) -> HTTPException:
    if view["plan"] == "pro":
        msg = "You have used this month's Pro screenings. Watch 2 short ads to unlock one more."
    else:
        msg = "Watch 2 short ads to unlock a screening, or upgrade to Pro."
    return HTTPException(status_code=402, detail={"code": "scan_locked", "message": msg, "plan": view})


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

def _store(request: Request):
    return request.app.state.store


async def _profile(request: Request, uid: str) -> dict:
    return await _store(request).a("get_profile", uid) or {}


async def _save(request: Request, uid: str, fields: dict) -> dict:
    return await _store(request).a("upsert_profile", uid, fields)


async def current_state(request: Request, uid: str, s: Settings) -> dict:
    """Plan view for /v1/me. Saves a token reset when a new month started."""
    profile = await _profile(request, uid)
    view, changes = state(profile, s)
    if changes:
        await _save(request, uid, changes)
    return view


class PurchaseIn(BaseModel):
    option: str


class RewardIn(BaseModel):
    ad_id: str


@router.get("/v1/plans")
async def plans(s: Settings = Depends(get_settings)):
    return catalog(s)


@router.post("/v1/plans/purchase")
async def purchase(body: PurchaseIn, request: Request, user: User = Depends(current_user),
                   s: Settings = Depends(get_settings)):
    if s.payments_mode != "demo":
        raise HTTPException(status_code=501, detail={"code": "payments_off",
                                                     "message": "Online payment is not available yet."})
    limiter.check(f"buy:{user.uid}", 10, 3600)
    profile = await _profile(request, user.uid)
    profile = await _save(request, user.uid, activate(profile, body.option, s, payment="demo"))
    return state(profile, s)[0]


@router.post("/v1/plans/cancel")
async def cancel(request: Request, user: User = Depends(current_user), s: Settings = Depends(get_settings)):
    if s.payments_mode != "demo":
        raise HTTPException(status_code=501, detail={"code": "payments_off",
                                                     "message": "Please contact support to cancel."})
    # Firestore merges maps, so mark the plan as free instead of writing an empty map
    profile = await _save(request, user.uid, {"subscription": {"plan": "free", "expires_at": _iso(_utc())}})
    return state(profile, s)[0]


@router.post("/v1/ads/start")
async def ad_start(request: Request, user: User = Depends(current_user), s: Settings = Depends(get_settings)):
    limiter.check(f"ads:{user.uid}", s.rate_ads_per_day, 86400)
    profile = await _profile(request, user.uid)
    ads = profile.get("ads") or {}
    if int(ads.get("credits", 0)) >= s.max_ad_credits:
        raise HTTPException(status_code=409, detail={
            "code": "credits_full", "message": "You already have a screening unlocked. Use it first."})
    ad_id = secrets.token_urlsafe(12)
    await _save(request, user.uid, {"ads": {**ads, "pending_id": ad_id, "pending_started_at": _iso(_utc())}})
    return {"ad_id": ad_id, "seconds": s.ad_seconds}


@router.post("/v1/ads/reward")
async def ad_reward(body: RewardIn, request: Request, user: User = Depends(current_user),
                    s: Settings = Depends(get_settings)):
    profile = await _profile(request, user.uid)
    ads = profile.get("ads") or {}
    started = _parse(ads.get("pending_started_at"))
    if not ads.get("pending_id") or not secrets.compare_digest(str(ads["pending_id"]), body.ad_id) or not started:
        raise HTTPException(status_code=400, detail={"code": "ad_unknown", "message": "Please watch the ad again."})
    if (_utc() - started).total_seconds() < s.ad_seconds - 1:
        raise HTTPException(status_code=400, detail={"code": "ad_too_short",
                                                     "message": "Please watch the whole ad."})
    watched = int(ads.get("watched", 0)) + 1
    credits = int(ads.get("credits", 0))
    if watched >= s.ads_per_scan:
        watched, credits = 0, min(s.max_ad_credits, credits + 1)
    new = {**ads, "watched": watched, "credits": credits, "pending_id": None, "pending_started_at": None}
    profile = await _save(request, user.uid, {"ads": new})
    return state(profile, s)[0]
