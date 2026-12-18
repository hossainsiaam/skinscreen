"""
Evaluate the DEPLOYED pipeline on your test set (for 400C section 3.2).

It answers the questions the faculty will ask:
  1. Does the server give the same results as the notebook?
     "model" numbers = argmax of the final probabilities, no gate
     (= BLOCK 10 "Test classification report" in the notebook).
  2. What does the APP do with real test photos?
     "app" numbers = with the quality gate, skin gate and Other-Disease rule
     (= BLOCK 13 "% rejected" and "% called Other" in the notebook).
  3. Does it meet the requirements? (sensitivity > 90 %, specificity 60 to 90 %)
  4. How fast is it?

Folder layout (same as the Kaggle dataset):
    <data_root>/<Class>/Test/*.jpg      (use --split Test, the default)
or a flat layout:
    <data_root>/<Class>/*.jpg           (use --split "")
Class folders are matched like the notebook does: "dermat"/"eczema" -> Dermatitis,
"psoria" -> Psoriasis, "normal"/"healthy" -> Normal Skin. Upper/lower case does not matter.

Run against the local model files (fast, no server needed):
    python tools/evaluate.py --data "D:\\capstone\\dataset" --models models

Run against a running server (measures real network latency too):
    python tools/evaluate.py --data ... --api https://your-server --key YOUR_KEY

Outputs (in --out, default eval_results/):
    predictions.csv          one row per image
    summary.json             metrics, confusion matrix, gate results, latency
    confusion_matrix.png
"""

import argparse
import csv
import json
import os
import statistics
import sys
import time

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

VALID = (".jpg", ".jpeg", ".jfif", ".png", ".bmp", ".webp", ".tif", ".tiff")
CLASS_KEYWORDS = [("Dermatitis", ("dermat", "eczema")), ("Psoriasis", ("psoria",)),
                  ("Normal Skin", ("normal", "healthy")), ("Other Disease", ("other",))]
DISEASES = ("Dermatitis", "Psoriasis")  # the requirement applies to these


def folder_to_class(folder: str, classes: list[str]) -> str | None:
    by_lower = {c.lower(): c for c in classes}
    if folder.lower() in by_lower:
        return by_lower[folder.lower()]
    for name, keys in CLASS_KEYWORDS:
        if name in classes and any(k in folder.lower() for k in keys):
            return name
    return None


def list_images(root, split):
    items = []
    for folder in sorted(d for d in os.listdir(root) if os.path.isdir(os.path.join(root, d))):
        sub = os.path.join(root, folder, split) if split else os.path.join(root, folder)
        if split and not os.path.isdir(sub):  # also accept a "test" folder in any case
            cands = [d for d in os.listdir(os.path.join(root, folder)) if d.lower() == split.lower()]
            sub = os.path.join(root, folder, cands[0]) if cands else sub
        if not os.path.isdir(sub):
            continue
        for name in sorted(os.listdir(sub)):
            if name.lower().endswith(VALID) and not name.startswith("._"):
                items.append((os.path.join(sub, name), folder))
    return items


def per_class_metrics(cm, classes):
    rows, total = [], cm.sum()
    for i, c in enumerate(classes):
        tp = cm[i, i]
        fn = cm[i, :].sum() - tp
        fp = cm[:, i].sum() - tp
        tn = total - tp - fn - fp
        sens = tp / (tp + fn) if tp + fn else 0.0
        spec = tn / (tn + fp) if tn + fp else 0.0
        prec = tp / (tp + fp) if tp + fp else 0.0
        f1 = 2 * prec * sens / (prec + sens) if prec + sens else 0.0
        row = {"class": c, "TP": int(tp), "TN": int(tn), "FP": int(fp), "FN": int(fn),
               "sensitivity": round(sens, 4), "specificity": round(spec, 4),
               "precision": round(prec, 4), "f1": round(f1, 4)}
        if c in DISEASES:
            row["meets_requirement"] = bool(sens > 0.90 and 0.60 <= spec <= 0.90)
        rows.append(row)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--split", default="Test")
    ap.add_argument("--models", default="models")
    ap.add_argument("--api", default=None, help="Base URL of a running inference service")
    ap.add_argument("--key", default=os.getenv("INFERENCE_API_KEY", ""))
    ap.add_argument("--out", default="eval_results")
    ap.add_argument("--gradcam", action="store_true", help="Also time Grad-CAM")
    args = ap.parse_args()

    if args.api:
        import httpx

        client = httpx.Client(timeout=120)
        headers = {"X-API-Key": args.key} if args.key else {}

        def run(data):
            r = client.post(f"{args.api.rstrip('/')}/predict", headers=headers,
                            params={"gradcam": str(args.gradcam).lower(), "gate": "false"},
                            files={"image": ("img.jpg", data, "image/jpeg")})
            r.raise_for_status()
            return r.json()

        card = client.get(f"{args.api.rstrip('/')}/model-info", headers=headers).json()
        classes, final_model = card["classes"], card.get("final_model")
    else:
        from app.pipeline import SkinPipeline

        pipe = SkinPipeline(args.models)
        pipe.load()
        classes, final_model = pipe.classes, pipe.final_model

        def run(data):
            return pipe.analyze(data, include_gradcam=args.gradcam, bypass_gate=True)

    raw = list_images(args.data, args.split)
    if not raw:
        sys.exit(f"No images found under {args.data} (split={args.split!r})")
    items, unknown = [], set()
    for path, folder in raw:
        c = folder_to_class(folder, classes)
        if c is None:
            unknown.add(folder)
        else:
            items.append((path, c))
    if unknown:
        sys.exit(f"Folders {sorted(unknown)} do not match the model classes {classes}")
    print(f"{len(items)} images | classes {classes} | final model: {final_model}")

    os.makedirs(args.out, exist_ok=True)
    y_true, y_pred, rows, wall = [], [], [], []
    for i, (path, cls) in enumerate(items, 1):
        with open(path, "rb") as fh:
            data = fh.read()
        t0 = time.perf_counter()
        res = run(data)
        wall.append((time.perf_counter() - t0) * 1000)
        gate = res.get("gate_would_say") or {"status": "OK", "issues": []}
        app_says = gate["status"] if gate["status"] != "OK" else res["predicted_class"]
        y_true.append(classes.index(cls))
        y_pred.append(int(res["predicted_index"]))
        rows.append({
            "file": path, "true": cls,
            "model_pred": classes[int(res["predicted_index"])],
            "app_says": app_says,
            "gate_issues": ",".join(gate.get("issues", [])),
            "confidence": round(res["confidence"], 4),
            **{f"p_{c}": round(v, 4) for c, v in res["probabilities"].items()},
            **{f"svm_{c}": round(v, 4) for c, v in (res.get("svm_probabilities") or {}).items()},
            **{f"cnn_{c}": round(v, 4) for c, v in (res.get("cnn_probabilities") or {}).items()},
            **{k: round(v, 4) for k, v in (res.get("neutrosophic") or {}).items()},
            "maha": (res.get("gate") or {}).get("maha"),
            "skin_ratio": (res.get("gate") or {}).get("skin_ratio"),
            "ood_score": (res.get("gate") or {}).get("ood_score"),
            "clip_skin": (res.get("semantic") or {}).get("SKIN"),
            "server_ms": res.get("timing", {}).get("total_ms"),
            "wall_ms": round(wall[-1], 1),
        })
        if i % 25 == 0 or i == len(items):
            print(f"{i}/{len(items)} done")

    n = len(classes)
    cm = np.zeros((n, n), dtype=int)
    for t, p in zip(y_true, y_pred):
        cm[t, p] += 1
    per_class = per_class_metrics(cm, classes)
    acc = float(np.trace(cm) / cm.sum())
    macro_f1 = float(np.mean([r["f1"] for r in per_class]))

    def pct(sel):
        return {c: round(100 * float(np.mean([sel(r) for r in rows if r["true"] == c])), 2)
                for c in classes if any(r["true"] == c for r in rows)}

    app = {
        "rejected_by_gate_pct": round(100 * float(np.mean([r["app_says"].startswith("REJECTED") for r in rows])), 2),
        "rejected_by_gate_pct_per_class": pct(lambda r: r["app_says"].startswith("REJECTED")),
        "called_other_disease_pct_per_class": pct(lambda r: r["app_says"] == "Other Disease"),
        "reject_reasons": {k: sum(1 for r in rows if k in r["gate_issues"].split(","))
                           for k in sorted({x for r in rows for x in r["gate_issues"].split(",") if x})},
        "app_accuracy_on_accepted": round(float(np.mean([r["app_says"] == r["true"] for r in rows
                                                         if not r["app_says"].startswith("REJECTED")])), 4),
    }
    summary = {
        "images": len(items),
        "classes": classes,
        "final_model": final_model,
        "model_only (= notebook BLOCK 10)": {
            "accuracy": round(acc, 4),
            "macro_f1": round(macro_f1, 4),
            "per_class": per_class,
            "confusion_matrix (rows = true, columns = predicted)": cm.tolist(),
        },
        "app_with_gate (= notebook BLOCK 13)": app,
        "wrong_predictions": [{"file": os.path.basename(r["file"]), "true": r["true"], "pred": r["model_pred"],
                               "confidence": r["confidence"]} for r in rows if r["true"] != r["model_pred"]],
        "latency_ms": {
            "mean": round(statistics.mean(wall), 1),
            "median": round(statistics.median(wall), 1),
            "p95": round(float(np.percentile(wall, 95)), 1),
            "max": round(max(wall), 1),
            "mode": "http" if args.api else "local",
            "gradcam_included": args.gradcam,
        },
    }

    with open(os.path.join(args.out, "predictions.csv"), "w", newline="") as fh:
        keys = list(dict.fromkeys(k for r in rows for k in r))
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    with open(os.path.join(args.out, "summary.json"), "w") as fh:
        json.dump(summary, fh, indent=2)

    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        fig, ax = plt.subplots(figsize=(5.5, 4.5))
        ax.imshow(cm, cmap="Blues")
        ax.set_xticks(range(n), classes)
        ax.set_yticks(range(n), classes)
        for a in range(n):
            for b in range(n):
                ax.text(b, a, cm[a, b], ha="center", va="center")
        ax.set_xlabel("Predicted label")
        ax.set_ylabel("True label")
        ax.set_title(f"Deployed pipeline ({final_model}): test set")
        fig.tight_layout()
        fig.savefig(os.path.join(args.out, "confusion_matrix.png"), dpi=200)
    except ImportError:
        pass

    print(json.dumps({"accuracy": summary["model_only (= notebook BLOCK 10)"]["accuracy"],
                      "macro_f1": summary["model_only (= notebook BLOCK 10)"]["macro_f1"],
                      "per_class": per_class, "app_with_gate": app, "latency_ms": summary["latency_ms"]}, indent=2))
    print(f"\nSaved to {os.path.abspath(args.out)}")


if __name__ == "__main__":
    main()
