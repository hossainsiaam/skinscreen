"""
Create STAND-IN model files with the same structure the Kaggle notebook (v4) saves.

Use this only to test the app before you have the real trained files.
The CNN here is NOT trained (random weights, no ImageNet download), so its
predictions mean nothing. model_meta.json marks it with "is_standin": true and
the mobile app shows a red "demo model" banner while it is in use.

    python tools/make_standin_model.py --out models

What it reproduces from the notebook:
  * BLOCK 5 model: EfficientNetB0 (flat, so "top_conv" is a layer of the model)
    -> GlobalAveragePooling2D("gap_layer") -> BN -> Dropout(0.3)
    -> Dense(1280, linear, "cnn_features") -> Dense(n, softmax, "prediction")
  * BLOCK 8/9 NeutrosophicTransformer + (StandardScaler -> RBF SVC) pipeline
  * BLOCK 11 MahalanobisOOD and the calibrated gate thresholds
  * BLOCK 14 file names: cnn_model.keras, classifier_svm.pkl, neutrosophic_transformer.pkl,
    class_indices.pkl, classes.pkl, gate.pkl
  * The custom classes are pickled as __main__.<Class>, exactly like on Kaggle.
"""

import argparse
import io
import json
import os
import sys

import __main__

import joblib
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app.neutrosophic import MahalanobisOOD, NeutrosophicTransformer  # noqa: E402
from app.preprocessing import (  # noqa: E402
    custom_preprocess,
    load_rgb,
    quality_metrics,
    resize_model_input,
    skin_ratio,
)

# Make the pickles say "__main__.<Class>", like Kaggle does.
for _cls in (NeutrosophicTransformer, MahalanobisOOD):
    _cls.__module__ = "__main__"
    setattr(__main__, _cls.__name__, _cls)

PATCH_COLORS = [(200, 70, 70), (190, 140, 110), (230, 180, 180), (120, 90, 160)]


def build_cnn(n_classes: int, img_size=(224, 224)):
    from tensorflow.keras.applications import EfficientNetB0
    from tensorflow.keras.layers import BatchNormalization, Dense, Dropout, GlobalAveragePooling2D
    from tensorflow.keras.models import Model

    base_model = EfficientNetB0(weights=None, include_top=False, input_shape=(img_size[0], img_size[1], 3))
    x = GlobalAveragePooling2D(name="gap_layer")(base_model.output)
    x = BatchNormalization(name="bn_layer")(x)
    x = Dropout(0.30, name="dropout_layer")(x)
    x = Dense(1280, activation="linear", name="cnn_features")(x)
    outputs = Dense(n_classes, activation="softmax", name="prediction")(x)
    return Model(base_model.input, outputs, name="EfficientNetB0_Classifier")


def synthetic_jpeg(cls: int, rng: np.random.Generator, size=320) -> bytes:
    """Skin-coloured noise with a coloured patch per class, saved as JPEG bytes."""
    from PIL import Image

    base = np.array([190, 140, 110], dtype=np.float32)
    img = base + rng.normal(0, 14, (size, size, 3))
    cx, cy = rng.integers(80, size - 80, 2).tolist()
    r = int(rng.integers(40, 80))
    yy, xx = np.ogrid[:size, :size]
    mask = (xx - cx) ** 2 + (yy - cy) ** 2 < r ** 2
    img[mask] = np.array(PATCH_COLORS[cls % len(PATCH_COLORS)]) + rng.normal(0, 18, (int(mask.sum()), 3))
    buf = io.BytesIO()
    Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).save(buf, "JPEG", quality=92)
    return buf.getvalue()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="models")
    ap.add_argument("--classes", default="Dermatitis,Normal Skin,Psoriasis")
    ap.add_argument("--fusion-w", type=float, default=0.5, help="SVM weight (1 = SVM only, 0 = CNN only)")
    ap.add_argument("--per-class", type=int, default=16)
    args = ap.parse_args()

    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.svm import SVC
    from tensorflow.keras.applications.efficientnet import preprocess_input
    from tensorflow.keras.models import Model

    classes = sorted(c.strip() for c in args.classes.split(","))  # alphabetical = Keras order
    os.makedirs(args.out, exist_ok=True)
    rng = np.random.default_rng(42)

    cnn = build_cnn(len(classes))
    multi = Model(cnn.input, [cnn.get_layer("gap_layer").output, cnn.get_layer("cnn_features").output, cnn.output])

    G, X, y, cal = [], [], [], []
    for ci in range(len(classes)):
        for _ in range(args.per_class):
            rgb = load_rgb(synthetic_jpeg(ci, rng))
            img224 = resize_model_input(rgb)
            x = custom_preprocess(img224.astype(np.float32), preprocess_input)[None]
            both = np.concatenate([x, x[:, :, ::-1, :]])
            gap, feat, _ = [np.asarray(t) for t in multi(both, training=False)]
            G.append(gap.mean(0)); X.append(feat.mean(0)); y.append(ci)
            cal.append({**quality_metrics(rgb), "skin": skin_ratio(img224)})
    G, X, y = np.stack(G), np.stack(X), np.array(y)

    # Held-out "validation" images for the distance thresholds (the notebook uses G_valid)
    G_val = []
    for ci in range(len(classes)):
        for _ in range(max(4, args.per_class // 2)):
            img224 = resize_model_input(load_rgb(synthetic_jpeg(ci, rng)))
            x = custom_preprocess(img224.astype(np.float32), preprocess_input)[None]
            gap, _, _ = [np.asarray(t) for t in multi(np.concatenate([x, x[:, :, ::-1, :]]), training=False)]
            G_val.append(gap.mean(0))

    neutro = NeutrosophicTransformer().fit(X, y)
    svm = Pipeline([("scale", StandardScaler()),
                    ("clf", SVC(kernel="rbf", C=1, gamma="scale", probability=True,
                                class_weight="balanced", random_state=42))])
    svm.fit(neutro.transform(X), y)
    ood = MahalanobisOOD().fit(G, y)
    maha = ood.score(np.stack(G_val))
    blur = np.array([c["blur"] for c in cal])
    skin = np.array([c["skin"] for c in cal])

    out = args.out
    cnn.save(os.path.join(out, "cnn_model.keras"))
    joblib.dump(svm, os.path.join(out, "classifier_svm.pkl"))
    joblib.dump(neutro, os.path.join(out, "neutrosophic_transformer.pkl"))
    joblib.dump({c: i for i, c in enumerate(classes)}, os.path.join(out, "class_indices.pkl"))
    w = float(args.fusion_w)
    joblib.dump({"classes": classes, "has_other_class": "Other Disease" in classes, "fusion_w": w,
                 "final_model": {1.0: "Neutrosophic-SVM", 0.0: "CNN softmax"}.get(w, f"Fusion (SVM {w:.2f} + CNN {1 - w:.2f})"),
                 "use_tta": True},
                os.path.join(out, "classes.pkl"))
    joblib.dump({"ood": ood,
                 "blur_threshold": float(blur.min() * 0.25),   # lenient: synthetic images
                 "skin_threshold": float(max(0.05, 0.5 * np.percentile(skin, 1))),
                 "maha_threshold": float(maha.max() * 3),        # lenient: untrained CNN
                 "other_maha_threshold": float(maha.max() * 2),
                 "skin_strong_threshold": float(np.percentile(skin, 25)),
                 "valid_maha": maha,
                 "min_side": 96, "bright_min": 35, "bright_max": 235, "min_contrast": 5, "min_confidence": 0.5},
                os.path.join(out, "gate.pkl"))

    import keras
    import sklearn
    import tensorflow as tf

    with open(os.path.join(out, "model_meta.json"), "w") as fh:
        json.dump({"version": "standin-untrained", "is_standin": True,
                   "experiment_name": "STAND-IN (untrained) EfficientNetB0_Neutrosophic_SVM v4",
                   "backbone": "EfficientNetB0", "test_metrics": None}, fh, indent=2)
    with open(os.path.join(out, "versions.json"), "w") as fh:
        json.dump({"tensorflow": tf.__version__, "keras": keras.__version__,
                   "scikit-learn": sklearn.__version__, "numpy": np.__version__,
                   "joblib": joblib.__version__}, fh, indent=2)

    print(f"Stand-in model written to {os.path.abspath(out)} (classes={classes}, fusion_w={w})")


if __name__ == "__main__":
    main()
