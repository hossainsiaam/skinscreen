# SkinScreen: App Based Skin Disease Detection System

EEE400 Capstone, Department of EEE, East West University. Supervisor: Dr. Anisul Haque.

This repository implements the refined design from the EEE400B report (section 2.3):
a four layer client and server system.

```
 Mobile App (Expo / React Native)          mobile-app/
        |  HTTPS + Firebase ID token
 Backend API (FastAPI)                      backend-api/
        |  login check, quality check, rate limit, history, consent
        |---- Firebase Auth + Firestore (data layer)
        |  X-API-Key
 AI Inference Service (FastAPI + TensorFlow) inference-service/
        quality + skin gate -> EfficientNetB0 -> Neutrosophic -> SVM (+ CNN fusion) -> Other Disease rule, Grad-CAM
```

| Folder | What it is |
|---|---|
| `mobile-app/` | Expo SDK 57 app. All screens from Figure 2.3.2. |
| `backend-api/` | Application layer. Auth, image validation, quality check, red flag alerts, history, consent, deletion. |
| `inference-service/` | AI layer. Loads the notebook's saved model files and reproduces its preprocessing exactly. |
| `colab/export_for_app.py` | Export cell (BLOCK 20) for the Kaggle notebook: versions, model card, parity samples, zip. |
| `firebase/` | Security rules that block direct client access to the database. |
| `docker-compose.yml` | Runs backend and inference together locally. |
| `render.yaml` | One click deploy of the backend on Render. |
| `docker-compose.prod.yml`, `deploy/`, `.env.example` | Production on a VPS: Caddy (HTTPS) or your existing Nginx + backend + AI service. Full steps in [DEPLOY.md](DEPLOY.md). |

## Quick start on your laptop (no Firebase needed)

You need Python 3.11 or 3.12, Node.js 20 or newer, and the **Expo Go** app on your Android phone.
Phone and laptop must be on the same Wi-Fi.

**Terminal 1: AI inference service**
```
cd inference-service
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python tools/make_standin_model.py --out models     (skip if you copied your real model files)
set INFERENCE_API_KEY=local-dev-key
uvicorn app.main:app --port 7860
```

**Terminal 2: backend API**
```
cd backend-api
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env          (then set INFERENCE_API_KEY=local-dev-key in .env)
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

**Terminal 3: mobile app**
```
cd mobile-app
npm install
copy .env.example .env          (set EXPO_PUBLIC_API_URL=http://YOUR-LAPTOP-IP:8000)
npx expo start
```
Scan the QR code with Expo Go. On Windows, find your laptop IP with `ipconfig` (IPv4 Address).
If the phone cannot connect, allow Python through Windows Firewall for private networks.

The full step by step guide for 400C (real model, Firebase, deployment, APK, testing and the report)
is in the "SkinScreen 400C App Guide" doc. Server deployment is documented in [DEPLOY.md](DEPLOY.md).

## Tests

```
cd inference-service && pytest -q      # 14 tests: loading, gate, Other Disease, fusion, Grad-CAM, EXIF
cd backend-api && pytest -q            # 15 tests: auth, consent, model gate, not-skin, classes, privacy
cd mobile-app && npx tsc --noEmit && npx expo lint
```
