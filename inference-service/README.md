---
title: Skin Inference
emoji: 🩺
colorFrom: green
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
---

# AI Inference Service

Runs exactly what `analyze_image()` (BLOCK 12) does in the Kaggle notebook (v7):

```
photo -> quality gate (size, exposure, flat image, blur: Crete score)
      -> CLIP photo check (is this one photo of human skin?)
      -> resize 224 (bilinear) -> JPEG q90 -> CLAHE -> EfficientNetB0 (+ mirror image, averaged)
      -> skin gate (Mahalanobis distance + skin-colour ratio)
      -> Neutrosophic T, I, F -> StandardScaler + RBF SVM
      -> final probabilities = w * SVM + (1 - w) * CNN   (w = fusion_w from classes.pkl)
      -> "Other Disease" when the photo is skin but unlike every known class (score from 5 measures)
      + Grad-CAM heat map (logit based) for the class shown
```

The block at the top of this file is for Hugging Face Spaces. Keep it if you upload this folder to a Space.

## Model files

Unzip `skin_disease_model_bundle.zip` from Kaggle into `models/`. Make it with the export
cell (BLOCK 20, `colab/export_for_app.py`), which you add at the end of the notebook.

| File | From |
|---|---|
| `cnn_model.keras` | BLOCK 14 |
| `classifier_svm.pkl` | BLOCK 14 (StandardScaler + SVC) |
| `neutrosophic_transformer.pkl` | BLOCK 14 |
| `class_indices.pkl`, `classes.pkl` | BLOCK 14 (classes, fusion weight, TTA) |
| `gate.pkl` | BLOCK 14 (skin-distance model and all calibrated thresholds) |
| `ood_bank.npz`, `ood_config.json` | BLOCK 11b / 14 (v7 unknown-condition score) |
| `versions.json`, `model_meta.json`, `parity_samples/` | BLOCK 20 (export cell) |

No real model yet? Create a stand-in with the same structure (untrained, for testing only):

```
python tools/make_standin_model.py --out models
```

## Run locally

```
python -m venv .venv
.venv\Scripts\activate            (Windows)   |   source .venv/bin/activate   (Mac/Linux)
pip install -r requirements.txt
$env:INFERENCE_API_KEY="local-dev-key"   (PowerShell) |   export INFERENCE_API_KEY=local-dev-key
uvicorn app.main:app --port 7860
```

Open http://localhost:7860/docs to try `/predict` in the browser.

## Check, test and evaluate

```
python tools/check_bundle.py --models models          # server vs notebook on the parity samples
pytest -q                                             # 20 tests
python tools/evaluate.py --data "D:\capstone\dataset" # metrics + gate results + latency on the test split
```

`evaluate.py` writes `eval_results/summary.json`, `predictions.csv` and `confusion_matrix.png`.
The "model_only" numbers should match the notebook's BLOCK 10 test report, and the
"app_with_gate" numbers its BLOCK 13 output.

## Environment variables

| Name | Default | Meaning |
|---|---|---|
| `INFERENCE_API_KEY` | empty | Shared secret. The backend sends it in `X-API-Key`. Set it in production. |
| `MODEL_DIR` | `./models` | Where the model files are |
| `GRADCAM_LAYER` | `top_conv` | Conv layer used for Grad-CAM |
| `CLIP_MODEL_PATH` | set in the Dockerfile | Folder with the CLIP model. Empty = download from Hugging Face |
| `SEMANTIC_GATE` | `on` | `off` skips the CLIP photo check (testing only) |
| `MAX_UPLOAD_MB` | `10` | Upload size limit |

Older v4 bundles still load. The server turns on the v7 checks only when the bundle has their files,
so you can go back to an old model by putting its files back in `models/`.
