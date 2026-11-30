"""
Email codes (one time passwords) for sign up, password reset and email verification.

Why: a user must prove they own the email address BEFORE the account exists.
The app never creates accounts itself. It asks the backend for a 6 digit code,
the backend emails it, and only a correct code creates the account in Firebase
(already marked as verified).

    POST /v1/auth/code     {email, purpose}            -> emails a code
    POST /v1/auth/signup   {email, code, password}     -> creates the account
    POST /v1/auth/reset    {email, code, password}     -> sets a new password
    POST /v1/auth/verify   {email, code}               -> marks an older account as verified

Safety:
  * codes are random (secrets module), 6 digits, valid for 10 minutes
  * only a keyed hash of the code is stored, never the code itself
  * 5 wrong tries and the code is cancelled, a new one can be sent after 60 s
  * rate limits per email and per IP address
  * reset and verify never say whether an account exists

Email is sent with SMTP. With Gmail: turn on 2 Step Verification on the Google
account, create an App Password, and put it in SMTP_PASSWORD (see .env.example).
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import re
import secrets
import smtplib
import ssl
import threading
import time
from email.message import EmailMessage
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from .config import Settings, get_settings
from .ratelimit import limiter

log = logging.getLogger("backend.email_codes")
router = APIRouter(prefix="/v1/auth", tags=["auth"])

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
Purpose = Literal["signup", "reset", "verify"]


# ---------------------------------------------------------------------------
# Where the code hashes are kept
# ---------------------------------------------------------------------------

class MemoryCodeStore:
    """For AUTH_MODE=dev and tests. Codes are lost when the server restarts."""

    def __init__(self):
        self._d: dict[str, dict] = {}
        self._lock = threading.Lock()

    def get(self, key):
        with self._lock:
            return dict(self._d[key]) if key in self._d else None

    def put(self, key, doc):
        with self._lock:
            self._d[key] = dict(doc)

    def delete(self, key):
        with self._lock:
            self._d.pop(key, None)


class FirestoreCodeStore:
    """Collection email_codes/{hash of email and purpose}. Clients cannot read it (firestore.rules)."""

    def __init__(self):
        from firebase_admin import firestore

        from .firebase_app import get_firebase_app

        self.col = firestore.client(app=get_firebase_app()).collection("email_codes")

    def get(self, key):
        snap = self.col.document(key).get()
        return snap.to_dict() if snap.exists else None

    def put(self, key, doc):
        self.col.document(key).set(doc)

    def delete(self, key):
        self.col.document(key).delete()


# ---------------------------------------------------------------------------
# Sending email
# ---------------------------------------------------------------------------

class SmtpMailer:
    def __init__(self, s: Settings):
        self.s = s

    def send(self, to: str, subject: str, text: str, html: str) -> None:
        s = self.s
        msg = EmailMessage()
        msg["From"] = s.mail_from or s.smtp_user
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(text)
        msg.add_alternative(html, subtype="html")
        ctx = ssl.create_default_context()
        if s.smtp_port == 465:
            with smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, context=ctx, timeout=20) as smtp:
                smtp.login(s.smtp_user, s.smtp_password)
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20) as smtp:
                smtp.starttls(context=ctx)
                smtp.login(s.smtp_user, s.smtp_password)
                smtp.send_message(msg)


class LogMailer:
    """Prints the email in the server window instead of sending it (testing only)."""

    def __init__(self):
        self.sent: list[dict] = []

    def send(self, to, subject, text, html):
        self.sent.append({"to": to, "subject": subject, "text": text})
        log.warning("EMAIL NOT SENT (MAIL_MODE=log). To %s: %s", to, text.splitlines()[0])


# ---------------------------------------------------------------------------
# Accounts (Firebase Authentication through the Admin SDK)
# ---------------------------------------------------------------------------

class FirebaseAccounts:
    def __init__(self):
        from firebase_admin import auth

        from .firebase_app import get_firebase_app

        self.auth, self.app = auth, get_firebase_app()

    def get(self, email):
        try:
            u = self.auth.get_user_by_email(email, app=self.app)
        except self.auth.UserNotFoundError:
            return None
        return {"uid": u.uid, "email_verified": bool(u.email_verified)}

    def create(self, email, password):
        self.auth.create_user(email=email, password=password, email_verified=True, app=self.app)

    def update(self, uid, password=None):
        kwargs = {"email_verified": True}
        if password:
            kwargs["password"] = password
        self.auth.update_user(uid, app=self.app, **kwargs)


class MemoryAccounts:
    """AUTH_MODE=dev: there are no real accounts, so remember them in memory."""

    def __init__(self):
        self.users: dict[str, dict] = {}

    def get(self, email):
        u = self.users.get(email)
        return {"uid": u["uid"], "email_verified": u["email_verified"]} if u else None

    def create(self, email, password):
        self.users[email] = {"uid": "dev-" + hashlib.sha1(email.encode()).hexdigest()[:16],
                             "password": password, "email_verified": True}

    def update(self, uid, password=None):
        for u in self.users.values():
            if u["uid"] == uid:
                u["email_verified"] = True
                if password:
                    u["password"] = password


class EmailCodes:
    """Everything the routes need, kept on app.state so tests can swap parts."""

    def __init__(self, s: Settings, store=None, mailer=None, accounts=None):
        self.s = s
        dev = s.auth_mode == "dev"
        self.store = store or (MemoryCodeStore() if dev or s.storage_mode == "local" else FirestoreCodeStore())
        mode = s.mail_mode or ("smtp" if s.smtp_user else "log")
        if mode == "log" and not dev:
            log.error("MAIL_MODE=log while AUTH_MODE=firebase: codes are only printed in this window. "
                      "Set SMTP_USER and SMTP_PASSWORD so users get their codes.")
        self.mailer = mailer or (SmtpMailer(s) if mode == "smtp" else LogMailer())
        self.accounts = accounts or (MemoryAccounts() if dev else FirebaseAccounts())
        self.secret = (s.otp_secret or secrets.token_hex(32)).encode()

    def key(self, email: str, purpose: str) -> str:
        return hashlib.sha256(f"{purpose}:{email}".encode()).hexdigest()[:40]

    def hash(self, email: str, purpose: str, code: str) -> str:
        return hmac.new(self.secret, f"{purpose}:{email}:{code}".encode(), hashlib.sha256).hexdigest()


def get_codes(request: Request) -> EmailCodes:
    codes = getattr(request.app.state, "email_codes", None)
    if codes is None:
        codes = request.app.state.email_codes = EmailCodes(get_settings())
    return codes


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

class CodeRequest(BaseModel):
    email: str
    purpose: Purpose = "signup"


class SignupRequest(BaseModel):
    email: str
    code: str
    password: str


class VerifyRequest(BaseModel):
    email: str
    code: str


def _clean_email(email: str) -> str:
    e = email.strip().lower()
    if not EMAIL_RE.match(e) or len(e) > 254:
        raise HTTPException(status_code=400, detail={"code": "invalid_email", "message": "That email address is not valid."})
    return e


def _check_password(pw: str) -> None:
    if len(pw) < 8 or len(pw) > 128:
        raise HTTPException(status_code=400, detail={"code": "weak_password",
                                                     "message": "Use a password with at least 8 characters."})


def _email_text(code: str, purpose: str, minutes: int) -> tuple[str, str, str]:
    what = {"signup": "create your SkinScreen account",
            "reset": "set a new SkinScreen password",
            "verify": "verify your email for SkinScreen"}[purpose]
    subject = f"{code} is your SkinScreen code"
    text = (f"Your SkinScreen code is {code}\n\n"
            f"Enter it in the app to {what}. It expires in {minutes} minutes.\n\n"
            "If you did not ask for this, you can ignore this email.")
    html = (f"<div style='font-family:Arial,sans-serif;max-width:420px'>"
            f"<p>Enter this code in the app to {what}:</p>"
            f"<p style='font-size:32px;font-weight:bold;letter-spacing:6px;color:#0F7B67'>{code}</p>"
            f"<p style='color:#555'>It expires in {minutes} minutes. If you did not ask for this, ignore this email.</p>"
            "</div>")
    return subject, text, html


@router.post("/code")
async def send_code(body: CodeRequest, request: Request):
    codes = get_codes(request)
    s = codes.s
    email = _clean_email(body.email)
    ip = request.client.host if request.client else "unknown"
    limiter.check(f"code-ip:{ip}", s.rate_codes_per_hour_ip, 3600)
    limiter.check(f"code-email:{email}", s.rate_codes_per_hour_email, 3600)

    acct = await run_in_threadpool(codes.accounts.get, email)
    if body.purpose == "signup" and acct and acct["email_verified"]:
        raise HTTPException(status_code=409, detail={"code": "email_in_use",
                                                     "message": "An account with this email already exists. Please sign in."})
    generic = {"ok": True, "expires_in": s.code_ttl_s, "resend_in": s.code_resend_s}
    if body.purpose in ("reset", "verify") and not acct:
        return generic  # do not reveal whether an account exists
    if body.purpose == "verify" and acct and acct["email_verified"]:
        return generic

    key = codes.key(email, body.purpose)
    old = await run_in_threadpool(codes.store.get, key)
    now = time.time()
    if old and now - old.get("sent_at", 0) < s.code_resend_s:
        wait = int(s.code_resend_s - (now - old["sent_at"])) + 1
        raise HTTPException(status_code=429, detail={"code": "wait", "retry_in": wait,
                                                     "message": f"Please wait {wait} seconds before asking for a new code."})

    code = f"{secrets.randbelow(10**6):06d}"
    await run_in_threadpool(codes.store.put, key, {
        "hash": codes.hash(email, body.purpose, code), "purpose": body.purpose,
        "sent_at": now, "expires_at": now + s.code_ttl_s, "attempts": 0,
    })
    subject, text, html = _email_text(code, body.purpose, s.code_ttl_s // 60)
    try:
        await run_in_threadpool(codes.mailer.send, email, subject, text, html)
    except Exception as exc:  # noqa: BLE001
        log.exception("Sending the code email failed")
        await run_in_threadpool(codes.store.delete, key)
        raise HTTPException(status_code=503, detail={"code": "email_failed",
                                                     "message": "We could not send the email. Please try again later."}) from exc
    return generic


async def _use_code(codes: EmailCodes, email: str, purpose: str, code: str) -> None:
    key = codes.key(email, purpose)
    doc = await run_in_threadpool(codes.store.get, key)
    bad = HTTPException(status_code=400, detail={"code": "code_expired",
                                                 "message": "This code has expired. Please ask for a new one."})
    if not doc or time.time() > doc["expires_at"]:
        raise bad
    if doc["attempts"] >= codes.s.code_max_attempts:
        await run_in_threadpool(codes.store.delete, key)
        raise bad
    if not hmac.compare_digest(doc["hash"], codes.hash(email, purpose, code.strip())):
        doc["attempts"] += 1
        left = codes.s.code_max_attempts - doc["attempts"]
        if left <= 0:
            await run_in_threadpool(codes.store.delete, key)
            raise HTTPException(status_code=400, detail={"code": "code_expired",
                                                         "message": "Too many wrong tries. Please ask for a new code."})
        await run_in_threadpool(codes.store.put, key, doc)
        raise HTTPException(status_code=400, detail={"code": "wrong_code", "attempts_left": left,
                                                     "message": f"That code is not right. {left} tries left."})
    await run_in_threadpool(codes.store.delete, key)  # a code works only once


@router.post("/signup", status_code=201)
async def signup(body: SignupRequest, request: Request):
    codes = get_codes(request)
    email = _clean_email(body.email)
    _check_password(body.password)
    limiter.check(f"try:{email}", 20, 3600)
    acct = await run_in_threadpool(codes.accounts.get, email)
    if acct and acct["email_verified"]:
        raise HTTPException(status_code=409, detail={"code": "email_in_use",
                                                     "message": "An account with this email already exists. Please sign in."})
    await _use_code(codes, email, "signup", body.code)
    if acct:  # an older unverified account: the code proves the inbox, so take it over
        await run_in_threadpool(codes.accounts.update, acct["uid"], body.password)
    else:
        await run_in_threadpool(codes.accounts.create, email, body.password)
    return {"ok": True}


@router.post("/reset")
async def reset(body: SignupRequest, request: Request):
    codes = get_codes(request)
    email = _clean_email(body.email)
    _check_password(body.password)
    limiter.check(f"try:{email}", 20, 3600)
    await _use_code(codes, email, "reset", body.code)
    acct = await run_in_threadpool(codes.accounts.get, email)
    if not acct:
        raise HTTPException(status_code=400, detail={"code": "code_expired",
                                                     "message": "This code has expired. Please ask for a new one."})
    await run_in_threadpool(codes.accounts.update, acct["uid"], body.password)
    return {"ok": True}


@router.post("/verify")
async def verify(body: VerifyRequest, request: Request):
    codes = get_codes(request)
    email = _clean_email(body.email)
    limiter.check(f"try:{email}", 20, 3600)
    await _use_code(codes, email, "verify", body.code)
    acct = await run_in_threadpool(codes.accounts.get, email)
    if acct:
        await run_in_threadpool(codes.accounts.update, acct["uid"])
    return {"ok": True}
