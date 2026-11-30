"""
Export the photos that users allowed for research (model retraining).

A photo is exported only when BOTH are true:
  1. the scan was saved with research_use_allowed = True, and
  2. the user's CURRENT consent still has allow_research_use = True
     (so people who changed their mind are skipped).

No names, emails or Firebase user IDs are written. Each person gets a short
anonymous code ("participant") so you can keep all photos of one person in the
same split (train OR test, never both).

IMPORTANT: "model_guess" is what the app predicted, NOT the true diagnosis.
Do not train on it directly. A doctor must fill in the "doctor_label" column
first. Training on the model's own guesses only repeats its mistakes.

Run from the backend-api folder (it reads .env and serviceAccountKey.json):
    python tools/export_research_images.py --out D:\\capstone\\research_export

Output:
    <out>/images/<scan_id>.jpg
    <out>/labels.csv     one row per photo, with an empty doctor_label column
Running it again only adds new photos; rows already in labels.csv are kept.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

FIELDS = [
    "file", "scan_id", "participant", "created_at", "model_guess", "confidence",
    "body_site", "model_version", "doctor_label",
]


def participant_code(uid: str, salt: str) -> str:
    return hashlib.sha256((salt + uid).encode()).hexdigest()[:10]


def read_existing(csv_path: str) -> dict[str, dict]:
    if not os.path.exists(csv_path):
        return {}
    with open(csv_path, newline="", encoding="utf-8") as fh:
        return {row["scan_id"]: row for row in csv.DictReader(fh)}


def iter_allowed_scans(db):
    """Yields (uid, scan_ref, scan_dict) for scans that may be used for research."""
    for user_snap in db.collection("users").stream():
        consent = (user_snap.to_dict() or {}).get("consent") or {}
        if not consent.get("allow_research_use"):
            continue
        for scan_snap in user_snap.reference.collection("scans").stream():
            scan = scan_snap.to_dict() or {}
            if scan.get("research_use_allowed") and scan.get("image_saved"):
                yield user_snap.id, scan_snap.reference, scan


def load_image(scan_ref, uid: str, scan_id: str, bucket) -> bytes | None:
    if bucket is not None:
        blob = bucket.blob(f"users/{uid}/scans/{scan_id}/image.jpg")
        return blob.download_as_bytes() if blob.exists() else None
    snap = scan_ref.collection("files").document("image").get()
    return (snap.to_dict() or {}).get("data") if snap.exists else None


def export(db, out: str, salt: str, bucket=None) -> tuple[int, int]:
    img_dir = os.path.join(out, "images")
    os.makedirs(img_dir, exist_ok=True)
    csv_path = os.path.join(out, "labels.csv")
    rows = read_existing(csv_path)
    added = 0

    for uid, scan_ref, scan in iter_allowed_scans(db):
        scan_id = scan.get("id") or scan_ref.id
        if scan_id in rows:
            continue
        data = load_image(scan_ref, uid, scan_id, bucket)
        if not data:
            continue
        name = f"{scan_id}.jpg"
        with open(os.path.join(img_dir, name), "wb") as fh:
            fh.write(data)
        rows[scan_id] = {
            "file": f"images/{name}",
            "scan_id": scan_id,
            "participant": participant_code(uid, salt),
            "created_at": scan.get("created_at", ""),
            "model_guess": scan.get("predicted_class", ""),
            "confidence": scan.get("confidence", ""),
            "body_site": scan.get("body_site") or "",
            "model_version": (scan.get("model") or {}).get("version") or "",
            "doctor_label": "",
        }
        added += 1

    with open(csv_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        for row in sorted(rows.values(), key=lambda r: r["created_at"]):
            w.writerow({k: row.get(k, "") for k in FIELDS})
    return added, len(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, help="Folder to write images/ and labels.csv into")
    ap.add_argument("--salt", default="skinscreen", help="Keep the same value every time so codes stay stable")
    args = ap.parse_args()

    from firebase_admin import firestore, storage

    from app.config import get_settings
    from app.firebase_app import get_firebase_app

    app = get_firebase_app()
    db = firestore.client(app=app)
    bucket = storage.bucket(app=app) if get_settings().firebase_storage_bucket else None

    added, total = export(db, args.out, args.salt, bucket)
    print(f"Added {added} new photo(s). {total} photo(s) in total.")
    print(f"Saved to {os.path.abspath(args.out)}")
    print("Next: a doctor fills in the doctor_label column in labels.csv before any training.")


if __name__ == "__main__":
    main()
