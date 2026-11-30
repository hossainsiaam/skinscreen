"""
Classes copied from the Kaggle notebook (v4) so the saved .pkl files can be opened.

Why they are copied here:
joblib (pickle) stores only an object's data plus the class NAME, for example
"__main__.NeutrosophicTransformer". To load the file, Python must find a class
with that name. register_for_unpickling() makes these classes visible as
__main__.NeutrosophicTransformer and __main__.MahalanobisOOD, which is where
the notebook defined them.

    NeutrosophicTransformer  BLOCK 8   (transform ALWAYS uses the nearest centroid)
    MahalanobisOOD           BLOCK 11  (skin gate: distance to the known classes)

IMPORTANT: if you change either class in the notebook, make the same change here.
"""

import __main__

import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin


class NeutrosophicTransformer(BaseEstimator, TransformerMixin):
    """BLOCK 8. Ju & Cheng (2013): class-centroid distances -> T, I, F appended (D -> D + 3)."""

    def __init__(self, eps=1e-8):
        self.eps = eps

    def fit(self, X, y):
        X = np.asarray(X, dtype=np.float64); y = np.asarray(y)
        self.classes_ = np.unique(y)
        self.centroids_ = {c: X[y == c].mean(axis=0) for c in self.classes_}
        self.C_all_ = np.mean(np.stack(list(self.centroids_.values())), axis=0)

        self.max_same_, self.max_other_ = {}, {}
        for c in self.classes_:
            X_same = X[y == c]
            d_same = np.linalg.norm(X_same - self.centroids_[c], axis=1)
            self.max_same_[c] = d_same.max() + self.eps
            others = np.stack([self.centroids_[oc] for oc in self.classes_ if oc != c])
            d_nearest_other = np.linalg.norm(X_same[:, None, :] - others[None, :, :], axis=2).min(axis=1)
            self.max_other_[c] = d_nearest_other.max() + self.eps

        self.max_all_ = np.linalg.norm(X - self.C_all_, axis=1).max() + self.eps
        return self

    def _compute_tif(self, X, own_class):
        n = X.shape[0]
        T = np.zeros(n); F = np.zeros(n)
        for c in self.classes_:
            idx = np.where(own_class == c)[0]
            if len(idx) == 0:
                continue
            X_c = X[idx]
            d_same = np.linalg.norm(X_c - self.centroids_[c], axis=1)
            T[idx] = 1 - d_same / self.max_same_[c]
            others = np.stack([self.centroids_[oc] for oc in self.classes_ if oc != c])
            d_nearest_other = np.linalg.norm(X_c[:, None, :] - others[None, :, :], axis=2).min(axis=1)
            F[idx] = 1 - d_nearest_other / self.max_other_[c]
        I = 1 - np.linalg.norm(X - self.C_all_, axis=1) / self.max_all_
        return np.clip(T, 0, 1), np.clip(I, 0, 1), np.clip(F, 0, 1)

    def transform(self, X, y=None):  # y is ignored on purpose (same as the notebook)
        X = np.asarray(X, dtype=np.float64)
        dists = np.column_stack([np.linalg.norm(X - self.centroids_[c], axis=1) for c in self.classes_])
        own_class = self.classes_[np.argmin(dists, axis=1)]
        T, I, F = self._compute_tif(X, own_class)
        return np.concatenate([X, np.column_stack([T, I, F])], axis=1)

    def fit_transform(self, X, y=None, **kwargs):
        return self.fit(X, y).transform(X)


class MahalanobisOOD:
    """BLOCK 11. Min Mahalanobis distance to the class means, shared Ledoit-Wolf covariance."""

    def fit(self, X, y):
        from sklearn.covariance import LedoitWolf

        X = np.asarray(X, dtype=np.float64)
        self.classes_ = np.unique(y)
        self.means_ = np.stack([X[y == c].mean(axis=0) for c in self.classes_])
        centered = np.concatenate([X[y == c] - self.means_[i] for i, c in enumerate(self.classes_)])
        self.precision_ = LedoitWolf().fit(centered).precision_
        return self

    def score(self, X):
        X = np.asarray(X, dtype=np.float64)
        d = []
        for m in self.means_:
            diff = X - m
            d.append(((diff @ self.precision_) * diff).sum(axis=1))
        return np.min(np.stack(d, axis=1), axis=1)


def register_for_unpickling():
    """Expose the classes under __main__, where the notebook defined them."""
    setattr(__main__, "NeutrosophicTransformer", NeutrosophicTransformer)
    setattr(__main__, "MahalanobisOOD", MahalanobisOOD)
