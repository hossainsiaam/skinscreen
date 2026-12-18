"""
Run with:  pytest -q
Needs model files in ./models (real ones, or the stand-in from tools/make_standin_model.py).
Some checks only make sense on the stand-in (synthetic images); they are skipped for a real model.
"""

import base64
import io
import os
import sys

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

os.environ.setdefault("INFERENCE_API_KEY", "test-key")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

from app.main import app, pipeline  # noqa: E402
from make_standin_model import synthetic_jpeg  # noqa: E402

HEADERS = {"X-API-Key": os.environ["INFERENCE_API_KEY"]}


def jpeg_bytes(arr, quality=92, exif_rotation=None) -> bytes:
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    buf = io.BytesIO()
    if exif_rotation:
        exif = img.getexif()
        exif[0x0112] = exif_rotation
        img.save(buf, format="JPEG", quality=quality, exif=exif)
    else:
        img.save(buf, format="JPEG", quality=quality)
    return buf.getvalue()


def skin_like(seed=0) -> bytes:
    return synthetic_jpeg(0, np.random.default_rng(seed))


def post(client, data, name="a.jpg", path="/predict", **params):
    return client.post(path, headers=HEADERS, params=params, files={"image": (name, data, "image/jpeg")})


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def standin(client):
    if not pipeline.meta.get("is_standin"):
        pytest.skip("checks written for the synthetic stand-in model")


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["model_loaded"] is True, r.json()


def test_requires_api_key(client):
    r = client.post("/predict", files={"image": ("a.jpg", skin_like(), "image/jpeg")})
    assert r.status_code == 401


def test_model_info(client):
    r = client.get("/model-info", headers=HEADERS)
    assert r.status_code == 200
    info = r.json()
    assert info["feature_processing"] == "Neutrosophic"
    assert "SVC" in info["classifier"]
    assert info["classes"] == pipeline.classes
    assert "Other Disease" in info["output_classes"]
    for key in ("blur_threshold", "maha_threshold", "other_maha_threshold", "skin_threshold"):
        assert key in info["gate"]


def test_predict_ok_shape(client, standin):
    r = post(client, skin_like())
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "OK"
    assert body["predicted_class"] in pipeline.output_classes()
    assert body["closest_class"] in pipeline.classes
    assert abs(sum(body["probabilities"].values()) - 1.0) < 1e-6
    assert 0.0 <= body["confidence"] <= 1.0
    assert set(body["neutrosophic"]) == {"T", "I", "F"} and all(0 <= v <= 1 for v in body["neutrosophic"].values())
    gc = body["gradcam"]
    assert gc and gc["explains_class"] == body["closest_class"]
    overlay = Image.open(io.BytesIO(base64.b64decode(gc["image_jpeg_base64"])))
    assert max(overlay.size) <= 512
    assert body["timing"]["total_ms"] > 0


def test_fusion_rule(client, standin):
    """final = w * SVM + (1 - w) * CNN (BLOCK 10 final_proba)."""
    body = post(client, skin_like(3), gradcam="false").json()
    w = pipeline.fusion_w
    for c in pipeline.classes:
        expected = w * body["svm_probabilities"][c] + (1 - w) * body["cnn_probabilities"][c]
        assert abs(body["probabilities"][c] - expected) < 1e-9


def test_not_skin_is_rejected(client, standin):
    blue = np.array([40, 80, 200]) + np.random.default_rng(1).normal(0, 25, (320, 320, 3))
    body = post(client, jpeg_bytes(blue)).json()
    assert body["status"] == "REJECTED_NOT_SKIN"
    assert body["issues"] == ["NOT_SKIN"]
    assert "predicted_class" not in body


def test_dark_photo_rejected_by_quality_gate(client):
    dark = np.full((400, 400, 3), 10.0) + np.random.default_rng(2).normal(0, 2, (400, 400, 3))
    body = post(client, jpeg_bytes(dark)).json()
    assert body["status"] == "REJECTED_QUALITY"
    assert "TOO_DARK" in body["issues"]
    q = post(client, jpeg_bytes(dark), path="/quality").json()
    assert q["ok"] is False and any(i["code"] == "TOO_DARK" for i in q["issues"])


def test_gate_can_be_skipped_for_evaluation(client):
    dark = np.full((400, 400, 3), 10.0) + np.random.default_rng(2).normal(0, 2, (400, 400, 3))
    body = post(client, jpeg_bytes(dark), gate="false", gradcam="false").json()
    assert body["status"] == "OK"


def test_quality_endpoint_ok(client, standin):
    q = post(client, skin_like(), path="/quality").json()
    assert q["ok"] is True and q["issues"] == []
    assert q["quality"]["min_side"] >= 96


def test_other_disease_rule(client, standin, monkeypatch):
    """A skin photo farther than other_maha_threshold is reported as Other Disease."""
    monkeypatch.setitem(pipeline.gate, "other_maha_threshold", -1.0)
    body = post(client, skin_like(4), gradcam="false").json()
    assert body["status"] == "OK"
    assert body["predicted_class"] == "Other Disease"
    assert body["closest_class"] in pipeline.classes and body["other_reason"]


def test_rejects_garbage(client):
    r = post(client, b"not an image")
    assert r.status_code == 400


def test_png_with_transparency(client, standin):
    img = Image.open(io.BytesIO(skin_like(5))).convert("RGBA")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    r = post(client, buf.getvalue(), name="a.png")
    assert r.status_code == 200 and r.json()["status"] == "OK"


def test_exif_rotation_kept_for_gradcam(client, standin):
    arr = np.asarray(Image.open(io.BytesIO(synthetic_jpeg(0, np.random.default_rng(6), size=320))))
    wide = np.concatenate([arr, arr[:, :160]], axis=1)  # 320 x 480 (landscape)
    body = post(client, jpeg_bytes(wide, exif_rotation=6)).json()
    assert body["status"] == "OK", body
    overlay = Image.open(io.BytesIO(base64.b64decode(body["gradcam"]["image_jpeg_base64"])))
    assert overlay.size[1] > overlay.size[0]  # portrait after EXIF rotation


def test_dict_saved_transformer_gives_same_result(tmp_path, standin):
    """Older notebooks saved the transformer as a plain dict of fitted values."""
    import shutil

    import joblib

    from app.pipeline import SkinPipeline

    for f in os.listdir(pipeline.model_dir):
        if os.path.isfile(pipeline.model_dir / f):
            shutil.copy(pipeline.model_dir / f, tmp_path / f)
    nt = pipeline.neutro
    state = {k: getattr(nt, k) for k in ("centroids_", "C_all_", "max_same_", "max_other_", "max_all_", "classes_", "eps")}
    joblib.dump(state, tmp_path / "neutrosophic_transformer.pkl")
    p = SkinPipeline(tmp_path)
    p.load()
    data = skin_like(7)
    a = pipeline.analyze(data, include_gradcam=False)["probabilities"]
    b = p.analyze(data, include_gradcam=False)["probabilities"]
    assert all(abs(a[c] - b[c]) < 1e-9 for c in a)


# ---------------------------------------------------------------- v7 checks

@pytest.fixture(scope="module")
def v7(standin, tmp_path_factory):
    """The stand-in model plus the two v7 unknown-condition files."""
    import json
    import shutil

    from app.ood_runtime import DETECTORS
    from app.pipeline import SkinPipeline

    d = tmp_path_factory.mktemp("v7")
    for f in os.listdir(pipeline.model_dir):
        if os.path.isfile(pipeline.model_dir / f):
            shutil.copy(pipeline.model_dir / f, d / f)
    rng = np.random.default_rng(0)
    w, b = pipeline.cnn_model.get_layer("prediction").get_weights()
    bank = {"maha_means": pipeline.ood.means_, "maha_precision": pipeline.ood.precision_,
            "bank_ft": rng.normal(size=(20, 1280)), "bank_generic": rng.normal(size=(20, 112)),
            "pred_W": w, "pred_b": b, **{f"ref_{k}": np.array([-1e12, 1e12]) for k in DETECTORS}}
    np.savez(d / "ood_bank.npz", **bank)
    (d / "ood_config.json").write_text(json.dumps({
        "detectors": list(DETECTORS), "fusion": "mean", "threshold": 0.9, "knn_k": 5,
        "generic_layer": "block5c_add"}))
    p = SkinPipeline(d)
    p.load()
    return p


def test_v7_unknown_score_decides_other_disease(v7, monkeypatch):
    res = v7.analyze(skin_like(4), include_gradcam=False)
    assert res["gate"]["ood_score"] == 0.5 and res["predicted_class"] in v7.classes
    monkeypatch.setitem(v7.gate, "other_maha_threshold", -1.0)  # the old v4 rule must not be used
    assert v7.analyze(skin_like(4), include_gradcam=False)["predicted_class"] in v7.classes
    monkeypatch.setitem(v7.ood_scorer.cfg, "threshold", 0.4)
    assert v7.analyze(skin_like(4), include_gradcam=False)["predicted_class"] == "Other Disease"


def test_v7_blur_score_rejects(v7, monkeypatch):
    monkeypatch.setitem(v7.gate, "blur_crete_max", 0.0)
    res = v7.analyze(skin_like(4))
    assert res["status"] == "REJECTED_QUALITY" and res["issues"] == ["BLURRY"]


@pytest.mark.parametrize("category,status", [("COLLAGE", "REJECTED_NOT_SKIN"), ("BLURRY", "REJECTED_QUALITY"),
                                             ("SKIN", "OK")])
def test_v7_photo_check(v7, monkeypatch, category, status):
    from app.gate_runtime import SEMANTIC_PROMPTS, SemanticGate

    class FakeClip:
        decide = staticmethod(SemanticGate.decide)

        def probs(self, rgbs):
            return {c: np.array([1.0 if c == category else 0.0]) for c in SEMANTIC_PROMPTS}

    monkeypatch.setattr(v7, "semantic", FakeClip())
    monkeypatch.setitem(v7.gate, "sem_threshold", 0.11)
    res = v7.analyze(skin_like(4), include_gradcam=False)
    assert res["status"] == status
    if status != "OK":
        assert res["issues"] == [category] and "predicted_class" not in res


def test_v7_bundle_with_missing_files_is_refused(v7):
    from app.pipeline import SkinPipeline

    with pytest.raises(FileNotFoundError, match="ood_bank.npz"):
        SkinPipeline._load_ood_scorer(v7.model_dir / "nowhere", {"blur_crete_max": 0.5})
