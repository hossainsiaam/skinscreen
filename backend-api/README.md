# Backend API

Application layer from Figure 2.3.1 of the report. Interactive docs at http://localhost:8000/docs.

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/health` | no | Server and inference status |
| GET | `/v1/info` | no | Classes, model card, red flag questions, disclaimer |
| GET | `/v1/me` | yes | Profile and consent |
| PUT | `/v1/me/consent` | yes | Save consent choices |
| DELETE | `/v1/me/data` | yes | Delete all scans and photos of this user |
| POST | `/v1/quality-check` | yes | Blur, brightness, glare and framing check |
| POST | `/v1/scans` | yes | Quality gate, AI analysis, guidance, save, return result |
| GET | `/v1/scans` | yes | History |
| GET | `/v1/scans/{id}` | yes | One scan (+ photos if saved) |
| DELETE | `/v1/scans/{id}` | yes | Delete one scan |

Security features (report section 2.1.4): Firebase token verification, per user rate limits,
upload size and type checks, EXIF removal, photos stored only with consent, per user data isolation,
shared secret to the inference service, Firestore rules that deny direct client access.

Settings are environment variables; see `.env.example`. Calibrate the photo quality thresholds on
your own dataset with:

```
python tools/calibrate_quality.py --data PATH\TO\Skin_Dataset_amader
```

Run the tests with `pytest -q`.
