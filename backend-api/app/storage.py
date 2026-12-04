"""
Data layer (Figure 2.3.1).

FirebaseStore (production)
    users/{uid}                       profile + consent
    users/{uid}/scans/{scanId}        scan result (no image bytes)
    images: Cloud Storage  users/{uid}/scans/{scanId}/image.jpg | gradcam.jpg
            or, when no bucket is set (free Spark plan),
            Firestore users/{uid}/scans/{scanId}/files/image | gradcam
    Google encrypts Firestore and Cloud Storage data at rest by default.

LocalStore (testing on your laptop)
    SQLite file + JPEG files in LOCAL_DATA_DIR. Not encrypted. Do not use in production.

Images are stored ONLY when the user allowed it (consent + per-scan switch).
"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import threading
from abc import ABC, abstractmethod

from starlette.concurrency import run_in_threadpool

from .config import Settings


class Store(ABC):
    @abstractmethod
    def get_profile(self, uid: str) -> dict | None: ...

    @abstractmethod
    def upsert_profile(self, uid: str, data: dict) -> dict: ...

    @abstractmethod
    def save_scan(self, uid: str, scan: dict, image: bytes | None, gradcam: bytes | None) -> None: ...

    @abstractmethod
    def list_scans(self, uid: str, limit: int) -> list[dict]: ...

    @abstractmethod
    def get_scan(self, uid: str, scan_id: str) -> dict | None: ...

    @abstractmethod
    def get_scan_images(self, uid: str, scan_id: str) -> tuple[bytes | None, bytes | None]: ...

    @abstractmethod
    def delete_scan(self, uid: str, scan_id: str) -> bool: ...

    @abstractmethod
    def delete_user(self, uid: str) -> int: ...

    @abstractmethod
    def delete_scans_before(self, uid: str, cutoff_iso: str) -> int:
        """Deletes scans created before cutoff_iso (free plan history limit)."""

    # async helpers so FastAPI routes never block the event loop
    async def a(self, fn_name: str, *args):
        return await run_in_threadpool(getattr(self, fn_name), *args)


# ---------------------------------------------------------------------------
# Local (SQLite + files)
# ---------------------------------------------------------------------------

class LocalStore(Store):
    def __init__(self, data_dir: str):
        self.dir = os.path.abspath(data_dir)
        os.makedirs(os.path.join(self.dir, "images"), exist_ok=True)
        self.db_path = os.path.join(self.dir, "app.db")
        self._lock = threading.Lock()
        with self._conn() as c:
            c.execute("CREATE TABLE IF NOT EXISTS profiles (uid TEXT PRIMARY KEY, data TEXT NOT NULL)")
            c.execute(
                "CREATE TABLE IF NOT EXISTS scans (id TEXT PRIMARY KEY, uid TEXT NOT NULL, "
                "created_at TEXT NOT NULL, data TEXT NOT NULL)"
            )
            c.execute("CREATE INDEX IF NOT EXISTS scans_uid ON scans(uid, created_at)")

    def _conn(self):
        return sqlite3.connect(self.db_path, timeout=10)

    def _img_dir(self, uid: str) -> str:
        safe = "".join(ch for ch in uid if ch.isalnum() or ch in "-_")
        return os.path.join(self.dir, "images", safe)

    def get_profile(self, uid):
        with self._conn() as c:
            row = c.execute("SELECT data FROM profiles WHERE uid=?", (uid,)).fetchone()
        return json.loads(row[0]) if row else None

    def upsert_profile(self, uid, data):
        with self._lock, self._conn() as c:
            row = c.execute("SELECT data FROM profiles WHERE uid=?", (uid,)).fetchone()
            merged = {**(json.loads(row[0]) if row else {}), **data}
            c.execute("INSERT OR REPLACE INTO profiles (uid, data) VALUES (?, ?)", (uid, json.dumps(merged)))
        return merged

    def save_scan(self, uid, scan, image, gradcam):
        with self._lock, self._conn() as c:
            c.execute(
                "INSERT INTO scans (id, uid, created_at, data) VALUES (?, ?, ?, ?)",
                (scan["id"], uid, scan["created_at"], json.dumps(scan)),
            )
        if image or gradcam:
            d = self._img_dir(uid)
            os.makedirs(d, exist_ok=True)
            for suffix, blob in (("image", image), ("gradcam", gradcam)):
                if blob:
                    with open(os.path.join(d, f"{scan['id']}_{suffix}.jpg"), "wb") as fh:
                        fh.write(blob)

    def list_scans(self, uid, limit):
        with self._conn() as c:
            rows = c.execute(
                "SELECT data FROM scans WHERE uid=? ORDER BY created_at DESC LIMIT ?", (uid, limit)
            ).fetchall()
        return [json.loads(r[0]) for r in rows]

    def get_scan(self, uid, scan_id):
        with self._conn() as c:
            row = c.execute("SELECT data FROM scans WHERE uid=? AND id=?", (uid, scan_id)).fetchone()
        return json.loads(row[0]) if row else None

    def get_scan_images(self, uid, scan_id):
        out = []
        for suffix in ("image", "gradcam"):
            p = os.path.join(self._img_dir(uid), f"{scan_id}_{suffix}.jpg")
            out.append(open(p, "rb").read() if os.path.exists(p) else None)
        return out[0], out[1]

    def delete_scan(self, uid, scan_id):
        with self._lock, self._conn() as c:
            n = c.execute("DELETE FROM scans WHERE uid=? AND id=?", (uid, scan_id)).rowcount
        for suffix in ("image", "gradcam"):
            p = os.path.join(self._img_dir(uid), f"{scan_id}_{suffix}.jpg")
            if os.path.exists(p):
                os.remove(p)
        return n > 0

    def delete_scans_before(self, uid, cutoff_iso):
        with self._conn() as c:
            ids = [r[0] for r in c.execute("SELECT id FROM scans WHERE uid=? AND created_at < ?", (uid, cutoff_iso))]
        for scan_id in ids:
            self.delete_scan(uid, scan_id)
        return len(ids)

    def delete_user(self, uid):
        with self._lock, self._conn() as c:
            n = c.execute("DELETE FROM scans WHERE uid=?", (uid,)).rowcount
            c.execute("DELETE FROM profiles WHERE uid=?", (uid,))
        shutil.rmtree(self._img_dir(uid), ignore_errors=True)
        return n


# ---------------------------------------------------------------------------
# Firebase (Firestore + optional Cloud Storage)
# ---------------------------------------------------------------------------

class FirebaseStore(Store):
    def __init__(self, s: Settings):
        from firebase_admin import firestore

        from .firebase_app import get_firebase_app

        app = get_firebase_app()
        self.db = firestore.client(app=app)
        self.bucket = None
        if s.firebase_storage_bucket:
            from firebase_admin import storage

            self.bucket = storage.bucket(app=app)

    def _user(self, uid):
        return self.db.collection("users").document(uid)

    def _scan(self, uid, scan_id):
        return self._user(uid).collection("scans").document(scan_id)

    def get_profile(self, uid):
        snap = self._user(uid).get()
        return snap.to_dict() if snap.exists else None

    def upsert_profile(self, uid, data):
        self._user(uid).set(data, merge=True)
        return self.get_profile(uid) or data

    def save_scan(self, uid, scan, image, gradcam):
        self._scan(uid, scan["id"]).set(scan)
        for name, blob in (("image", image), ("gradcam", gradcam)):
            if not blob:
                continue
            if self.bucket is not None:
                b = self.bucket.blob(f"users/{uid}/scans/{scan['id']}/{name}.jpg")
                b.upload_from_string(blob, content_type="image/jpeg")
            else:
                # Firestore documents can hold up to 1 MiB; stored images are capped well below that.
                self._scan(uid, scan["id"]).collection("files").document(name).set({"data": blob})

    def list_scans(self, uid, limit):
        from google.cloud.firestore import Query

        q = self._user(uid).collection("scans").order_by("created_at", direction=Query.DESCENDING).limit(limit)
        return [d.to_dict() for d in q.stream()]

    def get_scan(self, uid, scan_id):
        snap = self._scan(uid, scan_id).get()
        return snap.to_dict() if snap.exists else None

    def get_scan_images(self, uid, scan_id):
        out = []
        for name in ("image", "gradcam"):
            data = None
            if self.bucket is not None:
                b = self.bucket.blob(f"users/{uid}/scans/{scan_id}/{name}.jpg")
                if b.exists():
                    data = b.download_as_bytes()
            else:
                snap = self._scan(uid, scan_id).collection("files").document(name).get()
                if snap.exists:
                    data = snap.to_dict().get("data")
            out.append(data)
        return out[0], out[1]

    def delete_scan(self, uid, scan_id):
        ref = self._scan(uid, scan_id)
        if not ref.get().exists:
            return False
        for name in ("image", "gradcam"):
            if self.bucket is not None:
                b = self.bucket.blob(f"users/{uid}/scans/{scan_id}/{name}.jpg")
                if b.exists():
                    b.delete()
            ref.collection("files").document(name).delete()
        ref.delete()
        return True

    def delete_scans_before(self, uid, cutoff_iso):
        from google.cloud.firestore_v1.base_query import FieldFilter

        q = self._user(uid).collection("scans").where(filter=FieldFilter("created_at", "<", cutoff_iso))
        ids = [snap.id for snap in q.stream()]
        for scan_id in ids:
            self.delete_scan(uid, scan_id)
        return len(ids)

    def delete_user(self, uid):
        n = 0
        for snap in self._user(uid).collection("scans").stream():
            self.delete_scan(uid, snap.id)
            n += 1
        self._user(uid).delete()
        return n


def make_store(s: Settings) -> Store:
    if s.storage_mode == "firebase":
        return FirebaseStore(s)
    return LocalStore(s.local_data_dir)
