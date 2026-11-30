# =========================================================
# BLOCK 20 : Export for the App   (Kaggle, v4 notebook)
#   Paste as a NEW cell at the END of the notebook and run it after BLOCK 14.
#   It replaces the small zip cell after BLOCK 18.
#
#   Adds what the app's server needs to reproduce this notebook exactly:
#     versions.json       library versions (the server must use the SAME ones)
#     model_meta.json     version name, final model, test metrics (shown in the app)
#     parity_samples/     6 test photos + what THIS notebook says about them.
#                         On your PC, tools/check_bundle.py runs the server on the
#                         same photos and checks it gives the same answer.
#   Then zips everything to /kaggle/working/skin_disease_model_bundle.zip
#   (download it from the Output panel on the right).
# =========================================================
import json, os, shutil, datetime, platform
import sklearn, keras, PIL

MODEL_DIR = Path(OUTPUT_DIR)
for name in ("cnn_model.keras", "classifier_svm.pkl", "neutrosophic_transformer.pkl",
             "class_indices.pkl", "classes.pkl", "gate.pkl"):
    assert (MODEL_DIR / name).exists(), f"Missing {name}: run BLOCK 14 first"

# ---- 1. library versions -------------------------------------------------
versions = {
    "python": platform.python_version(),
    "tensorflow": tf.__version__,
    "keras": keras.__version__,
    "scikit-learn": sklearn.__version__,
    "numpy": np.__version__,
    "joblib": joblib.__version__,
    "opencv": cv2.__version__,
    "pillow": PIL.__version__,
}
with open(MODEL_DIR / "versions.json", "w") as fh:
    json.dump(versions, fh, indent=2)

# ---- 2. model card with the TEST metrics of the final model (BLOCK 10) ----
_c = lambda v: round(float(v), 4)
_test_overall = overall_df[overall_df.Split == "Test"].iloc[0]
_test_disease = disease_wise(y_test, y_test_pred, "Test")
meta = {
    "version": datetime.datetime.now().strftime("v4-%Y%m%d-%H%M"),
    "is_standin": False,
    "experiment_name": "EfficientNetB0_Neutrosophic_SVM (Kaggle v4)",
    "backbone": "EfficientNetB0",
    "final_model": FINAL_NAME,
    "fusion_w": float(FUSION_W),
    "use_tta": bool(USE_TTA),
    "classes": list(classes),
    "gradcam_layer": LAST_CONV_LAYER,
    "test_metrics": {
        "accuracy": _c(_test_overall["Accuracy"]),
        "macro_f1": _c(_test_overall["Macro F1"]),
        "roc_auc": _c(_test_overall["ROC-AUC"]),
        "per_class": [{"class": r.Disease, "sensitivity": _c(r.Sensitivity), "specificity": _c(r.Specificity),
                       "precision": _c(r.Precision), "f1": _c(r.F1)} for r in _test_disease.itertuples()],
        "test_images": int(len(y_test)),
    },
}
with open(MODEL_DIR / "model_meta.json", "w") as fh:
    json.dump(meta, fh, indent=2)

# ---- 3. parity samples: 2 test photos per class + this notebook's answer ----
PARITY_DIR = MODEL_DIR / "parity_samples"
shutil.rmtree(PARITY_DIR, ignore_errors=True); PARITY_DIR.mkdir()
expected = []
for label, g in test_df.groupby("label"):
    for _, row in g.sample(min(2, len(g)), random_state=SEED).iterrows():
        src = Path(row.filepath)
        dst = PARITY_DIR / f"{label.replace(' ', '_')}__{src.name}"
        shutil.copy(src, dst)
        r = analyze_image(str(src))
        item = {"file": dst.name, "true": label, "status": r["status"]}
        if r["status"] == "OK":
            item.update(predicted_class=r["predicted_class"], confidence=float(r["confidence"]),
                        probabilities={c: float(p) for c, p in zip(classes, r["probabilities"])},
                        maha=float(r["maha"]), skin_ratio=float(r["skin_ratio"]))
        else:
            item["issues"] = r["issues"]
        expected.append(item)
with open(PARITY_DIR / "expected.json", "w") as fh:
    json.dump(expected, fh, indent=2)

# ---- 4. zip (best_cnn.keras is left out: the server does not need it) -------
BUNDLE_DIR = Path("/kaggle/working/skin_disease_model_bundle")
shutil.rmtree(BUNDLE_DIR, ignore_errors=True); BUNDLE_DIR.mkdir(parents=True)
for f in MODEL_DIR.iterdir():
    if f.name == "best_cnn.keras":
        continue
    (shutil.copytree if f.is_dir() else shutil.copy)(f, BUNDLE_DIR / f.name)
zip_path = shutil.make_archive(str(BUNDLE_DIR), "zip", root_dir=BUNDLE_DIR)

print("=" * 60)
print("Put these lines in inference-service/requirements.txt (replace the old ones):")
print("=" * 60)
print(f"tensorflow-cpu=={versions['tensorflow']}")
print(f"keras=={versions['keras']}")
print(f"scikit-learn=={versions['scikit-learn']}")
print(f"numpy=={versions['numpy']}")
print(f"joblib=={versions['joblib']}")
print(f"\n(Python on Kaggle: {versions['python']})")
print("\nZip :", zip_path, f"({os.path.getsize(zip_path) / 1e6:.0f} MB)")
print("Files:", sorted(os.listdir(BUNDLE_DIR)))
print("Final model:", FINAL_NAME, "| test accuracy", meta["test_metrics"]["accuracy"])
