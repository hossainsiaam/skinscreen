"""Single Firebase Admin app shared by auth and storage."""

from __future__ import annotations

import json
import threading

from .config import get_settings

_app = None
_lock = threading.Lock()


def get_firebase_app():
    global _app
    if _app is not None:
        return _app
    with _lock:
        if _app is not None:
            return _app
        import firebase_admin
        from firebase_admin import credentials

        s = get_settings()
        if s.firebase_credentials_json:
            cred = credentials.Certificate(json.loads(s.firebase_credentials_json))
        elif s.firebase_credentials_file:
            cred = credentials.Certificate(s.firebase_credentials_file)
        else:
            # Falls back to GOOGLE_APPLICATION_CREDENTIALS if it is set
            cred = credentials.ApplicationDefault()
        options = {"storageBucket": s.firebase_storage_bucket} if s.firebase_storage_bucket else None
        _app = firebase_admin.initialize_app(cred, options)
        return _app
