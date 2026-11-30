"""
Authentication.

The mobile app signs the user in with Firebase Authentication and sends the
Firebase ID token in every request:  Authorization: Bearer <token>
The backend verifies the token with the Firebase Admin SDK, so it never sees
passwords.

Accounts must have a VERIFIED email (the user clicked the link Firebase emailed
them). Otherwise anyone could sign up with a made up address. Turn this off only
for testing with REQUIRE_VERIFIED_EMAIL=false.

AUTH_MODE=dev accepts "Bearer dev:<email>" so you can test without Firebase.
Never use dev mode on a public server.
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException
from starlette.concurrency import run_in_threadpool

from .config import Settings, get_settings

log = logging.getLogger("backend.auth")


@dataclass
class User:
    uid: str
    email: str | None


def _dev_user(token: str) -> User:
    email = token.split(":", 1)[1].strip().lower()
    if not email or "@" not in email:
        raise HTTPException(status_code=401, detail="Dev token must look like dev:you@example.com")
    uid = "dev-" + hashlib.sha1(email.encode()).hexdigest()[:16]
    return User(uid=uid, email=email)


def _verify_firebase(token: str, require_verified: bool = True) -> User:
    from firebase_admin import auth as fb_auth

    from .firebase_app import get_firebase_app

    try:
        decoded = fb_auth.verify_id_token(token, app=get_firebase_app())
    except Exception as exc:  # noqa: BLE001
        log.info("Token rejected: %s", exc)
        raise HTTPException(status_code=401, detail="Invalid or expired login. Please sign in again.") from exc
    if require_verified and not decoded.get("email_verified", False):
        raise HTTPException(status_code=403, detail={
            "code": "email_not_verified",
            "message": "Please verify your email first. Open the link we sent to your inbox.",
        })
    return User(uid=decoded["uid"], email=decoded.get("email"))


async def current_user(
    authorization: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing Authorization: Bearer <token>")
    token = authorization.split(" ", 1)[1].strip()

    if settings.auth_mode == "dev":
        if token.startswith("dev:"):
            return _dev_user(token)
        raise HTTPException(status_code=401, detail="AUTH_MODE=dev expects a token like dev:you@example.com")

    return await run_in_threadpool(_verify_firebase, token, settings.require_verified_email)
