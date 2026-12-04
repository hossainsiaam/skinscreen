"""
Password rules for new passwords (sign up and password reset).

A password must:
    1. have 8 to 128 characters
    2. contain at least one letter and at least one number
    3. not be easy to guess: not a common password, not mostly one character
       repeated, not mostly a run like 12345678 or abcdefg, and not the
       name part of the user's own email

The app runs the same rules (mobile-app/src/lib/password.ts) to show the
problem as the user types, but this file is the one that counts: a modified
app cannot get around it.
"""

from __future__ import annotations

from fastapi import HTTPException

# Common passwords that would pass the letter + number rule. Compared in lower case.
COMMON = {
    "password1", "password12", "password123", "passw0rd", "p@ssw0rd", "p@ssword1",
    "abc12345", "abcd1234", "abc123456", "a1234567", "a12345678", "1234abcd", "12345abc",
    "qwerty12", "qwerty123", "qwerty1234", "1q2w3e4r", "1q2w3e4r5t", "q1w2e3r4", "a1b2c3d4",
    "zaq12wsx", "1qaz2wsx", "iloveyou1", "welcome1", "welcome123", "admin123", "admin1234",
    "letmein1", "monkey123", "dragon123", "sunshine1", "princess1", "football1", "baseball1",
    "test1234", "test12345", "user1234", "login123", "changeme1", "bangladesh1", "dhaka1234",
    "skinscreen1", "skinscreen123",
}


def _longest_run(pw: str) -> int:
    """Length of the longest run of the same character or of a +1/-1 sequence (1234, dcba)."""
    if not pw:
        return 0
    best = same = up = down = 1
    for a, b in zip(pw, pw[1:]):
        same = same + 1 if b == a else 1
        up = up + 1 if ord(b) - ord(a) == 1 else 1
        down = down + 1 if ord(a) - ord(b) == 1 else 1
        best = max(best, same, up, down)
    return best


def problem(pw: str, email: str | None = None) -> str | None:
    """Returns a message that explains what is wrong, or None when the password is fine."""
    if len(pw) < 8:
        return "Use at least 8 characters."
    if len(pw) > 128:
        return "Use at most 128 characters."
    if not any(c.isalpha() for c in pw) or not any(c.isdigit() for c in pw):
        return "Use both letters and numbers."
    low = pw.lower()
    if low in COMMON:
        return "This password is too common. Please choose another one."
    if len(set(low)) < 5:
        return "Use more different characters. Repeating a few characters is easy to guess."
    if _longest_run(low) >= len(low) - 2:
        return "Avoid simple runs like 12345678 or abcdefg."
    if email:
        name = email.split("@", 1)[0].lower()
        if len(name) >= 4 and name in low:
            return "Do not use your email name in the password."
    return None


def check(pw: str, email: str | None = None) -> None:
    msg = problem(pw, email)
    if msg:
        raise HTTPException(status_code=400, detail={"code": "weak_password", "message": msg})
