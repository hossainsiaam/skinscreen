"""Email code (OTP) sign up, reset and verify."""

import os
import re
import tempfile
import time

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("AUTH_MODE", "dev")
os.environ.setdefault("STORAGE_MODE", "local")
os.environ.setdefault("LOCAL_DATA_DIR", tempfile.mkdtemp())

from app import email_codes as ec  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def env():
    with TestClient(app) as c:
        mailer, accounts = ec.LogMailer(), ec.MemoryAccounts()
        app.state.email_codes = ec.EmailCodes(get_settings(), store=ec.MemoryCodeStore(), mailer=mailer, accounts=accounts)
        ec.limiter._hits.clear()
        yield c, mailer, accounts


def last_code(mailer):
    return re.search(r"\b(\d{6})\b", mailer.sent[-1]["text"]).group(1)


def test_signup_needs_the_emailed_code(env):
    c, mailer, accounts = env
    r = c.post("/v1/auth/code", json={"email": "New@Example.com ", "purpose": "signup"})
    assert r.status_code == 200 and r.json()["resend_in"] == 60
    assert mailer.sent[-1]["to"] == "new@example.com"
    code = last_code(mailer)
    assert "new@example.com" not in accounts.users  # no account before the code

    wrong = "000000" if code != "000000" else "111111"
    r = c.post("/v1/auth/signup", json={"email": "new@example.com", "code": wrong, "password": "secret123"})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "wrong_code"
    assert r.json()["detail"]["attempts_left"] == 4

    r = c.post("/v1/auth/signup", json={"email": "new@example.com", "code": code, "password": "secret123"})
    assert r.status_code == 201
    assert accounts.users["new@example.com"]["email_verified"] is True
    # a code works only once
    r = c.post("/v1/auth/signup", json={"email": "new@example.com", "code": code, "password": "secret123"})
    assert r.status_code == 409


def test_existing_account_cannot_sign_up_again(env):
    c, mailer, accounts = env
    accounts.create("taken@example.com", "secret123")
    r = c.post("/v1/auth/code", json={"email": "taken@example.com", "purpose": "signup"})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "email_in_use"
    assert mailer.sent == []


def test_resend_wait_and_bad_email(env):
    c, mailer, _ = env
    assert c.post("/v1/auth/code", json={"email": "a@b.co", "purpose": "signup"}).status_code == 200
    r = c.post("/v1/auth/code", json={"email": "a@b.co", "purpose": "signup"})
    assert r.status_code == 429 and r.json()["detail"]["code"] == "wait"
    r = c.post("/v1/auth/code", json={"email": "not-an-email", "purpose": "signup"})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "invalid_email"


def test_too_many_wrong_codes_cancels_the_code(env):
    c, mailer, _ = env
    c.post("/v1/auth/code", json={"email": "x@y.com", "purpose": "signup"})
    code = last_code(mailer)
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        r = c.post("/v1/auth/signup", json={"email": "x@y.com", "code": wrong, "password": "secret123"})
    assert r.json()["detail"]["code"] == "code_expired"
    r = c.post("/v1/auth/signup", json={"email": "x@y.com", "code": code, "password": "secret123"})
    assert r.status_code == 400  # even the right code is gone now


def test_expired_code(env):
    c, mailer, _ = env
    c.post("/v1/auth/code", json={"email": "late@x.com", "purpose": "signup"})
    codes = app.state.email_codes
    key = codes.key("late@x.com", "signup")
    doc = codes.store.get(key)
    doc["expires_at"] = time.time() - 1
    codes.store.put(key, doc)
    r = c.post("/v1/auth/signup", json={"email": "late@x.com", "code": last_code(mailer), "password": "secret123"})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "code_expired"


def test_weak_password(env):
    c, mailer, _ = env
    c.post("/v1/auth/code", json={"email": "w@x.com", "purpose": "signup"})
    r = c.post("/v1/auth/signup", json={"email": "w@x.com", "code": last_code(mailer), "password": "short"})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "weak_password"
    # easy passwords are refused before the code is used up
    for pw in ["12345678", "00000000", "password", "password1", "abcdefg1", "a1234567", "aaaa1111",
               "qwerty123", "1111aaaa"]:
        r = c.post("/v1/auth/signup", json={"email": "w@x.com", "code": last_code(mailer), "password": pw})
        assert r.status_code == 400 and r.json()["detail"]["code"] == "weak_password", pw
    r = c.post("/v1/auth/signup", json={"email": "w@x.com", "code": last_code(mailer), "password": "Rain7forest"})
    assert r.status_code == 201, r.text


def test_password_rules():
    from app.passwords import problem

    weak = ["12345678", "00000000", "1111111a", "abcdefgh", "abcdefg1", "87654321z", "password1",
            "Passw0rd", "aaaa1111", "tamzid123", "short1"]
    for pw in weak:
        assert problem(pw, "tamzid@ewubd.edu"), pw
    for pw in ["Rain7forest", "secret123", "blue-Lamp42", "Dhaka2026river", "k9x2m7q4"]:
        assert problem(pw, "tamzid@ewubd.edu") is None, pw


def test_password_reset_with_code(env):
    c, mailer, accounts = env
    accounts.create("me@x.com", "oldpassword")
    # unknown email: same answer, but no email is sent
    assert c.post("/v1/auth/code", json={"email": "nobody@x.com", "purpose": "reset"}).status_code == 200
    assert mailer.sent == []
    c.post("/v1/auth/code", json={"email": "me@x.com", "purpose": "reset"})
    r = c.post("/v1/auth/reset", json={"email": "me@x.com", "code": last_code(mailer), "password": "newpass2024"})
    assert r.status_code == 200 and accounts.users["me@x.com"]["password"] == "newpass2024"


def test_verify_older_account(env):
    c, mailer, accounts = env
    accounts.create("old@x.com", "secret123")
    accounts.users["old@x.com"]["email_verified"] = False
    c.post("/v1/auth/code", json={"email": "old@x.com", "purpose": "verify"})
    r = c.post("/v1/auth/verify", json={"email": "old@x.com", "code": last_code(mailer)})
    assert r.status_code == 200 and accounts.users["old@x.com"]["email_verified"] is True


def test_code_is_not_stored_in_plain_text(env):
    c, mailer, _ = env
    c.post("/v1/auth/code", json={"email": "p@x.com", "purpose": "signup"})
    doc = app.state.email_codes.store.get(app.state.email_codes.key("p@x.com", "signup"))
    assert last_code(mailer) not in str(doc)


def test_smtp_mailer_builds_a_proper_email(monkeypatch):
    sent = {}

    class FakeSMTP:
        def __init__(self, host, port, context=None, timeout=None):
            sent["host"] = (host, port)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def login(self, user, pw):
            sent["login"] = (user, pw)

        def send_message(self, msg):
            sent["msg"] = msg

    monkeypatch.setattr(ec.smtplib, "SMTP_SSL", FakeSMTP)
    s = get_settings().model_copy(update={"smtp_user": "me@gmail.com", "smtp_password": "app-pass",
                                          "mail_from": "SkinScreen <me@gmail.com>"})
    subject, text, html = ec._email_text("123456", "signup", 10)
    ec.SmtpMailer(s).send("user@x.com", subject, text, html)
    assert sent["host"] == ("smtp.gmail.com", 465) and sent["login"] == ("me@gmail.com", "app-pass")
    assert sent["msg"]["To"] == "user@x.com" and "123456" in sent["msg"]["Subject"]
