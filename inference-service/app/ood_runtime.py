"""
ood_runtime.py - "unknown / unsupported condition" detector.  numpy only.

Written by the notebook (BLOCK 11b) and shipped inside the model bundle, so the
notebook and the app server run EXACTLY the same scoring code.

Per image the caller supplies (TTA-averaged exactly like the notebook):
  gap     : output of layer 'gap_layer'            (fine-tuned, 1280-d)
  feat    : output of layer 'cnn_features'         (fine-tuned, 1280-d)
  generic : GlobalAveragePooling of cfg['generic_layer'] - a FROZEN ImageNet
            backbone layer, so it still "sees" things the 3-class training
            taught the model to ignore (other diseases look different there)
  prob    : the final class probabilities shown to the user

Five detectors, each "higher = more unusual":
  maha        Mahalanobis distance to the nearest known-class centre (fine-tuned)
  knn_ft      cosine distance to the k nearest TRAINING images (fine-tuned features)
  knn_generic cosine distance to the k nearest TRAINING images (frozen generic features)
  energy      -logsumexp(logits)    (Liu et al., 2020)
  msp         1 - max probability   (Hendrycks & Gimpel, 2017)
Each raw score is turned into a percentile of the same score on REAL validation
images (0.97 = more unusual than 97% of real images); the chosen detectors are
combined (mean or max) and compared with cfg['threshold'].
With cfg['per_class'] the percentile is taken among validation images PREDICTED
AS THE SAME CLASS, so a rarer / more varied class (e.g. psoriasis) is not
flagged "unknown" more often than the others.
"""
import json
from pathlib import Path
import numpy as np

DETECTORS = ("maha", "knn_ft", "knn_generic", "energy", "msp")


def _l2(x):
    x = np.asarray(x, dtype=np.float32)
    return x / (np.linalg.norm(x, axis=1, keepdims=True) + 1e-8)


class OODScorer:
    def __init__(self, bank, cfg):
        self.cfg = dict(cfg)
        self.means = np.asarray(bank["maha_means"], dtype=np.float64)
        self.prec = np.asarray(bank["maha_precision"], dtype=np.float64)
        self.bank_ft = _l2(bank["bank_ft"])
        self.bank_gen = _l2(bank["bank_generic"])
        self.W = np.asarray(bank["pred_W"], dtype=np.float32)
        self.b = np.asarray(bank["pred_b"], dtype=np.float32)
        self.ref = {d: np.sort(np.asarray(bank["ref_" + d], dtype=np.float64))
                    for d in DETECTORS if "ref_" + d in bank}
        self.ref_cls = {}                                   # (detector, class) -> sorted scores
        for key in bank:
            if key.startswith("refc__"):
                _, d, c = key.split("__")
                self.ref_cls[(d, int(c))] = np.sort(np.asarray(bank[key], dtype=np.float64))

    @classmethod
    def load(cls, folder):
        folder = Path(folder)
        with np.load(folder / "ood_bank.npz") as z:
            bank = {k: z[k] for k in z.files}
        cfg = json.loads((folder / "ood_config.json").read_text())
        return cls(bank, cfg)

    @staticmethod
    def _knn(q, bank, k, chunk=256):
        q = _l2(q)
        out = np.empty(len(q), dtype=np.float64)
        k = max(1, min(int(k), bank.shape[0]))
        for i in range(0, len(q), chunk):
            sims = q[i:i + chunk] @ bank.T
            top = -np.partition(-sims, k - 1, axis=1)[:, :k]
            out[i:i + chunk] = 1.0 - top.mean(axis=1)
        return out

    def raw_scores(self, gap, feat, generic, prob):
        gap = np.atleast_2d(np.asarray(gap, dtype=np.float64))
        feat = np.atleast_2d(np.asarray(feat, dtype=np.float32))
        generic = np.atleast_2d(np.asarray(generic, dtype=np.float32))
        prob = np.atleast_2d(np.asarray(prob, dtype=np.float64))
        maha = np.stack([(((gap - m) @ self.prec) * (gap - m)).sum(axis=1) for m in self.means], axis=1)
        logits = (feat @ self.W + self.b).astype(np.float64)
        mx = logits.max(axis=1, keepdims=True)
        lse = mx[:, 0] + np.log(np.exp(logits - mx).sum(axis=1))
        k = self.cfg.get("knn_k", 10)
        return {"maha": maha.min(axis=1),
                "knn_ft": self._knn(feat, self.bank_ft, k),
                "knn_generic": self._knn(generic, self.bank_gen, k),
                "energy": -lse,
                "msp": 1.0 - prob.max(axis=1),
                "pred": prob.argmax(axis=1)}

    def percentiles(self, raw):
        per_class = self.cfg.get("per_class", False) and "pred" in raw
        pred = np.asarray(raw.get("pred", []), dtype=int)
        out = {}
        for d, ref in self.ref.items():
            x = np.atleast_1d(np.asarray(raw[d], dtype=np.float64))
            p = np.searchsorted(ref, x, side="right") / len(ref)
            if per_class:
                for c in np.unique(pred):
                    r = self.ref_cls.get((d, int(c)))
                    if r is not None:
                        m = pred == c
                        p[m] = np.searchsorted(r, x[m], side="right") / len(r)
            out[d] = p
        return out

    def fused(self, raw, detectors=None, fusion=None):
        detectors = detectors or self.cfg["detectors"]
        fusion = fusion or self.cfg.get("fusion", "mean")
        p = np.stack([self.percentiles(raw)[d] for d in detectors], axis=0)
        return p.max(axis=0) if fusion == "max" else p.mean(axis=0)

    def is_unknown(self, raw):
        s = self.fused(raw)
        return s > self.cfg["threshold"], s
