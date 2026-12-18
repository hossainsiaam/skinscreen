"""
The deployed analysis pipeline. It does exactly what analyze_image() does in
BLOCK 12 of the Kaggle notebook (v7). Older v4 bundles still work too:
the v7 steps marked (v7) switch on only when the bundle has their files.

    photo -> quality gate (size, exposure, flat image, blur; v7: Crete blur score)
          -> (v7) CLIP photo check: is this ONE photo of human skin?
          -> resize 224 (PIL bilinear) -> JPEG q90 -> CLAHE -> EfficientNetB0
             (+ horizontal flip, averaged = test-time augmentation)
          -> skin gate (Mahalanobis distance of gap features + skin-colour ratio)
          -> Neutrosophic T, I, F -> StandardScaler + RBF-SVM
          -> final probabilities = w * SVM + (1 - w) * CNN softmax   (w = fusion_w)
          -> "Other Disease" if the photo is skin but unlike every known class
             (v7: score from 5 measures, ood_runtime.py; v4: Mahalanobis distance only)
    plus a Grad-CAM heat map (logit based, flip averaged) for the class shown.

Files saved by BLOCK 14 of the notebook (put them in models/):
    cnn_model.keras                  fine-tuned CNN
    classifier_svm.pkl               StandardScaler + SVC pipeline (input: neutrosophic features)
    neutrosophic_transformer.pkl     fitted NeutrosophicTransformer
    classes.pkl                      classes, fusion_w, final_model, use_tta, has_other_class
    gate.pkl                         MahalanobisOOD + all calibrated gate thresholds
    class_indices.pkl                Keras class order (used as a cross-check)
v7 bundles also have (both are needed together):
    ood_bank.npz, ood_config.json    unknown-condition score (BLOCK 11b)
Optional, written by the export cell (BLOCK 20, colab/export_for_app.py):
    versions.json                    library versions used on Kaggle
    model_meta.json                  version name, test metrics
"""

from __future__ import annotations

import base64
import json
import logging
import os
import time
from pathlib import Path

import cv2
import joblib
import numpy as np

from .gate_runtime import SemanticGate
from .neutrosophic import NeutrosophicTransformer, register_for_unpickling
from .ood_runtime import OODScorer
from .preprocessing import (
    IMG_SIZE,
    custom_preprocess,
    load_rgb,
    quality_issues,
    quality_metrics,
    resize_model_input,
    skin_ratio,
)

log = logging.getLogger("inference.pipeline")

OTHER = "Other Disease"

REQUIRED_FILES = ("cnn_model.keras", "neutrosophic_transformer.pkl", "classes.pkl", "gate.pkl")
GATE_KEYS = ("ood", "blur_threshold", "skin_threshold", "maha_threshold", "other_maha_threshold",
             "min_side", "bright_min", "bright_max", "min_contrast")


# v7 bundle files. The CLIP model itself is not in the bundle: it is downloaded when
# the Docker image is built and saved in CLIP_MODEL_PATH (see Dockerfile).
OOD_FILES = ("ood_bank.npz", "ood_config.json")


class ModelNotLoadedError(RuntimeError):
    pass


class SkinPipeline:
    def __init__(self, model_dir: str | os.PathLike, gradcam_layer: str = "top_conv"):
        self.model_dir = Path(model_dir)
        self.gradcam_layer = gradcam_layer
        self.loaded = False
        self.load_error: str | None = None
        self.meta: dict = {}
        self.versions: dict = {}

    # ------------------------------------------------------------------ load
    def load(self) -> None:
        # PyTorch (CLIP) must load BEFORE TensorFlow: the other way round can crash Python
        # when the GPU build of PyTorch is installed.
        _import_clip_libraries()
        import tensorflow as tf  # imported here so the module imports fast
        from tensorflow import keras
        from tensorflow.keras.applications.efficientnet import preprocess_input

        t0 = time.perf_counter()
        d = self.model_dir
        clf_path = d / "classifier_svm.pkl"
        if not clf_path.exists() and (d / "classifier.pkl").exists():
            clf_path = d / "classifier.pkl"
        missing = [n for n in REQUIRED_FILES if not (d / n).exists()]
        if not clf_path.exists():
            missing.append("classifier_svm.pkl")
        if missing:
            raise FileNotFoundError(
                f"Missing model files in {d}: {', '.join(missing)}. "
                "Unzip skin_disease_model_bundle.zip (BLOCK 14 / BLOCK 20 of the notebook) into this folder."
            )

        self.meta = _read_json(d / "model_meta.json")
        self.versions = _read_json(d / "versions.json")
        _warn_on_version_mismatch(self.versions)
        if self.meta.get("gradcam_layer") and not os.getenv("GRADCAM_LAYER"):
            self.gradcam_layer = self.meta["gradcam_layer"]

        # --- scikit-learn parts (pickled under __main__ on Kaggle) -----------
        register_for_unpickling()
        self.neutro = _load_neutrosophic(d / "neutrosophic_transformer.pkl")
        self.svm = joblib.load(clf_path)
        cinfo = joblib.load(d / "classes.pkl")
        gate = joblib.load(d / "gate.pkl")
        missing_gate = [k for k in GATE_KEYS if k not in gate]
        if missing_gate:
            raise ValueError(f"gate.pkl is missing {missing_gate}. Retrain with the v4 notebook.")

        self.classes: list[str] = [str(c) for c in cinfo["classes"]]
        self.has_other_class = bool(cinfo.get("has_other_class", OTHER in self.classes))
        self.fusion_w = float(cinfo.get("fusion_w", 1.0))
        self.use_tta = bool(cinfo.get("use_tta", False))
        self.final_model = str(cinfo.get("final_model") or _final_name(self.fusion_w))
        self.ood = gate["ood"]
        self.ood_scorer = self._load_ood_scorer(d, gate)
        self.gate = {k: (float(v) if isinstance(v, (int, float, np.floating, np.integer))
                         and not isinstance(v, bool) else v)
                     for k, v in gate.items() if k not in ("ood", "valid_maha")}
        self.gate.setdefault("skin_strong_threshold", 0.0)
        self.gate.setdefault("min_confidence", 0.5)

        idx_path = d / "class_indices.pkl"
        if idx_path.exists():
            ci = joblib.load(idx_path)
            keras_order = [k for k, _ in sorted(ci.items(), key=lambda kv: kv[1])]
            if keras_order != self.classes:
                raise ValueError(f"classes.pkl {self.classes} does not match class_indices.pkl {keras_order}")

        # --- CNN -------------------------------------------------------------
        self.cnn_model = keras.models.load_model(d / "cnn_model.keras", compile=False)
        n_out = int(self.cnn_model.output.shape[-1])
        if n_out != len(self.classes):
            raise ValueError(f"CNN has {n_out} outputs but classes.pkl lists {len(self.classes)} classes")
        n_svm = len(getattr(self.svm, "classes_", self.classes))
        if n_svm != len(self.classes):
            raise ValueError(f"SVM knows {n_svm} classes but classes.pkl lists {len(self.classes)}")

        self.backbone_preprocess = preprocess_input
        # BLOCK 7: one pass gives gap features (skin gate), cnn_features (SVM), softmax (fusion)
        # and, for v7, the frozen "generic" layer used by the unknown-condition score
        outputs = [self.cnn_model.get_layer("gap_layer").output,
                   self.cnn_model.get_layer("cnn_features").output,
                   self.cnn_model.output]
        if self.ood_scorer is not None:
            generic_layer = self.ood_scorer.cfg["generic_layer"]
            outputs.append(keras.layers.GlobalAveragePooling2D(name="generic_gap")(
                self.cnn_model.get_layer(generic_layer).output))
        multi = keras.Model(inputs=self.cnn_model.input, outputs=outputs)
        # BLOCK 15: Grad-CAM on the pre-softmax logit
        grad_model = keras.Model(
            inputs=self.cnn_model.inputs,
            outputs=[self.cnn_model.get_layer(self.gradcam_layer).output,
                     self.cnn_model.get_layer("cnn_features").output],
        )
        w_pred, b_pred = [tf.constant(w) for w in self.cnn_model.get_layer("prediction").get_weights()]

        spec = tf.TensorSpec([None, IMG_SIZE[0], IMG_SIZE[1], 3], tf.float32)

        @tf.function(input_signature=[spec])
        def forward(x):
            return multi(x, training=False)

        @tf.function(input_signature=[spec, tf.TensorSpec([], tf.int32)])
        def gradcam(x, class_index):
            with tf.GradientTape() as tape:
                conv_out, feat = grad_model(x, training=False)
                tape.watch(conv_out)
                logits = tf.matmul(feat, w_pred) + b_pred
                score = tf.gather(logits, class_index, axis=1)
            grads = tape.gradient(score, conv_out)
            weights = tf.reduce_mean(grads, axis=(0, 1, 2))
            return tf.nn.relu(tf.reduce_sum(conv_out[0] * weights, axis=-1))

        self._forward = forward
        self._gradcam = gradcam

        # Warm up (traces the graphs) so the first real request is not slow.
        dummy = tf.zeros([2 if self.use_tta else 1, IMG_SIZE[0], IMG_SIZE[1], 3], tf.float32)
        self._forward(dummy)
        self._gradcam(dummy[:1], tf.constant(0, tf.int32))
        self.semantic = self._load_semantic_gate()
        self.loaded = True
        log.info("Model loaded in %.1fs | classes=%s | final=%s | TTA=%s | other=%s",
                 time.perf_counter() - t0, self.classes, self.final_model, self.use_tta,
                 self._other_rule())

    @staticmethod
    def _load_ood_scorer(d: Path, gate: dict) -> OODScorer | None:
        """v7 unknown-condition detector. A v7 bundle without its files is refused: the old
        distance rule would give different answers without any warning."""
        have = [n for n in OOD_FILES if (d / n).exists()]
        if len(have) == len(OOD_FILES):
            return OODScorer.load(d)
        if have or "blur_crete_max" in gate:
            missing = [n for n in OOD_FILES if n not in have]
            raise FileNotFoundError(f"This is a v7 model but {', '.join(missing)} is missing in {d}. "
                                    "Copy ALL files of skin_disease_model_bundle.zip.")
        return None

    def _load_semantic_gate(self) -> SemanticGate | None:
        """v7 CLIP photo check. If the model asks for it but it cannot start, loading fails on
        purpose. SEMANTIC_GATE=off skips it (the app then accepts more non-skin photos)."""
        if not self.gate.get("use_semantic_gate"):
            return None
        if os.getenv("SEMANTIC_GATE", "on").strip().lower() in ("off", "false", "0"):
            log.warning("SEMANTIC_GATE=off: the CLIP photo check is skipped")
            return None
        source = os.getenv("CLIP_MODEL_PATH") or self.gate["sem_model"]
        sem = SemanticGate(source, device="cpu")
        sem.probs([np.full((224, 224, 3), 128, np.uint8)])  # warm up
        return sem

    def _other_rule(self) -> str:
        if self.has_other_class:
            return "trained class"
        return "open-set rule" if self.ood_scorer is None else "unknown-condition score"

    # ------------------------------------------------------------- helpers
    def output_classes(self) -> list[str]:
        return self.classes if self.has_other_class else [*self.classes, OTHER]

    def extract(self, x: np.ndarray) -> tuple[np.ndarray, ...]:
        """BLOCK 7 extract_all(): x is one preprocessed image batch (1, 224, 224, 3).
        Returns gap, feat, cnn_prob and, with a v7 bundle, generic."""
        import tensorflow as tf

        x = np.asarray(x, dtype=np.float32)
        if not self.use_tta:
            return tuple(t.numpy() for t in self._forward(tf.constant(x)))
        both = np.concatenate([x, np.ascontiguousarray(x[:, :, ::-1, :])], axis=0)
        n = x.shape[0]
        outs = [t.numpy() for t in self._forward(tf.constant(both))]
        return tuple((t[:n] + t[n:]) / 2 for t in outs)

    def quality_check(self, image_bytes: bytes) -> dict:
        """Quality gate only (no CNN). Same thresholds as the full analysis."""
        if not self.loaded:
            raise ModelNotLoadedError(self.load_error or "Model is not loaded")
        rgb = load_rgb(image_bytes)
        q = quality_metrics(rgb)
        issues = quality_issues(q, self.gate)
        return {
            "ok": not issues,
            "issues": [{"code": c, "message": m} for c, m in issues],
            "quality": _round(q),
            "thresholds": {k: self.gate[k] for k in ("min_side", "bright_min", "bright_max", "min_contrast",
                                                     "blur_threshold", "blur_crete_max") if k in self.gate},
        }

    # ------------------------------------------------------------- analyse
    def analyze(self, image_bytes: bytes, include_gradcam: bool = True, bypass_gate: bool = False) -> dict:
        """BLOCK 12 analyze_image(). bypass_gate=True is only for evaluation (BLOCK 10 numbers)."""
        if not self.loaded:
            raise ModelNotLoadedError(self.load_error or "Model is not loaded")
        import tensorflow as tf

        timings: dict[str, float] = {}
        t_start = t = time.perf_counter()
        g = self.gate

        # 0. readable? (raises ImageDecodeError -> HTTP 400)
        rgb = load_rgb(image_bytes)

        # 1. quality gate
        q = quality_metrics(rgb)
        issues = quality_issues(q, g)
        res: dict = {"status": None, "message": "", "issues": [], "quality": _round(q)}
        gate_says: dict | None = None  # with bypass_gate: what the gate WOULD have done
        if issues:
            gate_says = {"status": "REJECTED_QUALITY", "issues": [c for c, _ in issues],
                         "message": " ".join(m for _, m in issues)}
            if not bypass_gate:
                res.update(gate_says)
                timings["total_ms"] = _ms(t_start)
                res["timing"] = timings
                return res

        # 1b. (v7) CLIP photo check: one photo of human skin, or a collage / text / object ...?
        if self.semantic is not None:
            t = time.perf_counter()
            sp = self.semantic.probs([rgb])
            ok, cat, why = self.semantic.decide(sp, g["sem_threshold"])
            res["semantic"] = {c: round(float(v[0]), 4) for c, v in sp.items()}
            timings["photo_check_ms"] = _ms(t)
            if not ok and gate_says is None:
                gate_says = {"status": "REJECTED_QUALITY" if cat == "BLURRY" else "REJECTED_NOT_SKIN",
                             "issues": [cat], "message": f"This photo cannot be analysed: {why}."}
                if not bypass_gate:
                    res.update(gate_says)
                    timings["total_ms"] = _ms(t_start)
                    res["timing"] = timings
                    return res
            t = time.perf_counter()

        # 2. CNN features (same TTA as evaluation)
        img224 = resize_model_input(rgb)
        x = custom_preprocess(img224.astype(np.float32), self.backbone_preprocess)[None].astype(np.float32)
        timings["preprocess_ms"] = _ms(t)
        t = time.perf_counter()
        gap, feat, cnn_prob, *generic = self.extract(x)
        timings["cnn_ms"] = _ms(t)

        # 3. skin gate
        t = time.perf_counter()
        maha = float(self.ood.score(gap)[0])
        sk = skin_ratio(img224)
        res["gate"] = {"maha": round(maha, 2), "skin_ratio": round(sk, 4),
                       "maha_threshold": g["maha_threshold"], "other_maha_threshold": g["other_maha_threshold"],
                       "skin_threshold": g["skin_threshold"], "skin_strong_threshold": g["skin_strong_threshold"]}
        reasons = []
        if sk < g["skin_threshold"]:
            reasons.append("it contains too little skin-coloured area")
        elif maha > g["maha_threshold"] and sk < g["skin_strong_threshold"]:
            reasons.append("its features are far from every skin image the model was trained on")
        if reasons and gate_says is None:
            gate_says = {"status": "REJECTED_NOT_SKIN", "issues": ["NOT_SKIN"],
                         "message": "This does not look like a skin image: " + " and ".join(reasons) +
                                    ". Please upload a clear, close-up photo of the skin area."}
            if not bypass_gate:
                res.update(gate_says)
                timings["gate_ms"] = _ms(t)
                timings["total_ms"] = _ms(t_start)
                res["timing"] = timings
                return res

        # 4. Neutrosophic + SVM, fused with the CNN (BLOCK 10 final_proba)
        feat_proc = self.neutro.transform(feat)
        svm_p = np.asarray(self.svm.predict_proba(feat_proc)[0], dtype=np.float64)
        cnn_p = np.asarray(cnn_prob[0], dtype=np.float64)
        w = self.fusion_w
        proba = w * svm_p + (1 - w) * cnn_p
        idx = int(np.argmax(proba))
        final_class, other_reason = self.classes[idx], ""

        # 5. Other Disease: trained class, the v7 unknown-condition score, or the v4 distance rule
        if self.ood_scorer is not None:
            is_unknown, score = self.ood_scorer.is_unknown(
                self.ood_scorer.raw_scores(gap, feat, generic[0], proba[None]))
            unknown = bool(is_unknown[0])
            res["gate"].update(ood_score=round(float(score[0]), 4),
                               ood_threshold=round(float(self.ood_scorer.cfg["threshold"]), 4))
        else:
            unknown = maha > g["other_maha_threshold"]
        if self.has_other_class and self.classes[idx] == OTHER:
            other_reason = "the model recognised it as a different skin disease"
        elif unknown:
            final_class = OTHER
            other_reason = ("it is skin, but unlike the " + ", ".join(c.lower() for c in self.classes) +
                            " images the model was trained on")
        timings["classifier_ms"] = _ms(t)

        confidence = float(proba[idx])
        res.update(
            status="OK",
            message="",
            predicted_class=final_class,
            predicted_index=idx,                 # index of the closest TRAINED class
            closest_class=self.classes[idx],
            other_reason=other_reason,
            confidence=confidence,
            low_confidence=bool(confidence < g["min_confidence"]),
            min_confidence=g["min_confidence"],
            probabilities={c: float(p) for c, p in zip(self.classes, proba)},
            svm_probabilities={c: float(p) for c, p in zip(self.classes, svm_p)},
            cnn_probabilities={c: float(p) for c, p in zip(self.classes, cnn_p)},
            final_model=self.final_model,
            neutrosophic={"T": float(feat_proc[0, -3]), "I": float(feat_proc[0, -2]), "F": float(feat_proc[0, -1])},
            gradcam=None,
        )
        if bypass_gate:
            res["gate_would_say"] = gate_says or {"status": "OK", "issues": []}

        # 6. Grad-CAM for the class the app shows (BLOCK 15, target="final")
        if include_gradcam:
            t = time.perf_counter()
            try:
                heat = self._gradcam(tf.constant(x), tf.constant(idx, tf.int32)).numpy()
                if self.use_tta:
                    flipped = np.ascontiguousarray(x[:, :, ::-1, :])
                    heat = (heat + self._gradcam(tf.constant(flipped), tf.constant(idx, tf.int32)).numpy()[:, ::-1]) / 2
                heat = heat / (heat.max() + 1e-8)
                res["gradcam"] = {
                    "layer": self.gradcam_layer,
                    "explains_class": self.classes[idx],
                    "image_jpeg_base64": _to_jpeg_b64(_overlay(rgb, heat)),
                }
            except Exception as exc:  # noqa: BLE001  (never fail a prediction because of Grad-CAM)
                log.exception("Grad-CAM failed")
                res["gradcam_error"] = str(exc)
            timings["gradcam_ms"] = _ms(t)

        timings["total_ms"] = _ms(t_start)
        res["timing"] = timings
        res["model"] = self.model_card()
        return res

    # Old name, kept for callers of the first version
    def predict(self, image_bytes: bytes, include_gradcam: bool = True) -> dict:
        return self.analyze(image_bytes, include_gradcam=include_gradcam)

    def model_card(self) -> dict:
        if not self.loaded:
            return {}
        m = self.meta
        return {
            "version": m.get("version", "unversioned"),
            "is_standin": bool(m.get("is_standin", False)),
            "experiment": m.get("experiment_name"),
            "backbone": m.get("backbone", "EfficientNetB0"),
            "feature_processing": "Neutrosophic",
            "classifier": _classifier_name(self.svm),
            "final_model": self.final_model,
            "fusion_w": self.fusion_w,
            "use_tta": self.use_tta,
            "classes": self.classes,
            "output_classes": self.output_classes(),
            "other_disease": self._other_rule(),
            "photo_check": "CLIP" if self.semantic is not None else None,
            "img_size": list(IMG_SIZE),
            "preprocessing": {"resize": "PIL bilinear", "jpeg_quality": 90, "USE_CLAHE": True},
            "gate": {k: v for k, v in self.gate.items() if isinstance(v, (int, float, str, bool))},
            "test_metrics": m.get("test_metrics"),
            "versions": self.versions or None,
        }


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _import_clip_libraries() -> None:
    try:
        from transformers import CLIPModel, CLIPProcessor  # noqa: F401
    except ImportError:
        pass  # only v7 models need them; _load_semantic_gate() then reports the problem


def _load_neutrosophic(path: Path):
    """The fitted transformer object, or (older saves) a dict of its fitted values."""
    obj = joblib.load(path)
    if not isinstance(obj, dict):
        return obj
    required = ("centroids_", "C_all_", "max_same_", "max_other_", "max_all_", "classes_")
    missing = [k for k in required if k not in obj]
    if missing:
        raise ValueError(f"neutrosophic_transformer.pkl is missing: {', '.join(missing)}")
    nt = NeutrosophicTransformer(eps=float(obj.get("eps", 1e-8)))
    for key in required:
        setattr(nt, key, obj[key])
    return nt


def _final_name(w: float) -> str:
    return {1.0: "Neutrosophic-SVM", 0.0: "CNN softmax"}.get(w, f"Fusion (SVM {w:.2f} + CNN {1 - w:.2f})")


def _classifier_name(clf) -> str:
    steps = getattr(clf, "steps", None)
    if steps:
        return " + ".join(type(s).__name__ for _, s in steps)
    return type(clf).__name__


def _round(q: dict) -> dict:
    return {k: (round(v, 2) if isinstance(v, float) else v) for k, v in q.items()}


def _ms(t0: float) -> float:
    return round((time.perf_counter() - t0) * 1000, 2)


def _read_json(path: Path) -> dict:
    if path.exists():
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return {}


def _warn_on_version_mismatch(versions: dict) -> None:
    if not versions:
        log.warning("versions.json not found. Make sure tensorflow, keras, scikit-learn and numpy match Kaggle.")
        return
    import keras
    import sklearn
    import tensorflow as tf

    installed = {"tensorflow": tf.__version__, "keras": keras.__version__,
                 "scikit-learn": sklearn.__version__, "numpy": np.__version__}
    for lib, ver in installed.items():
        trained = versions.get(lib)
        if trained and trained.split(".")[:2] != ver.split(".")[:2]:
            log.warning("%s version differs: trained with %s, server has %s", lib, trained, ver)


def _overlay(rgb: np.ndarray, heat: np.ndarray, alpha: float = 0.45, max_side: int = 512) -> np.ndarray:
    """BLOCK 15: heat map drawn on the ORIGINAL photo (correct aspect ratio)."""
    h, w = rgb.shape[:2]
    s = min(1.0, max_side / max(h, w))
    disp = cv2.resize(rgb, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA) if s < 1 else rgb
    heat_big = np.clip(cv2.resize(heat.astype(np.float32), (disp.shape[1], disp.shape[0]),
                                  interpolation=cv2.INTER_CUBIC), 0, 1)
    colored = cv2.cvtColor(cv2.applyColorMap(np.uint8(255 * heat_big), cv2.COLORMAP_JET), cv2.COLOR_BGR2RGB)
    return np.clip((1 - alpha) * disp + alpha * colored, 0, 255).astype(np.uint8)


def _to_jpeg_b64(rgb: np.ndarray, quality: int = 85) -> str:
    ok, buf = cv2.imencode(".jpg", cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise ValueError("Could not encode Grad-CAM image")
    return base64.b64encode(buf.tobytes()).decode("ascii")
