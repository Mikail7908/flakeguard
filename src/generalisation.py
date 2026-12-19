"""Evaluation helpers for cross-project generalisation (002).

Everything that decides which rows a model may see lives here, so the leakage rules can be
unit-tested on synthetic data (tests/test_generalisation.py) without the real dataset.

Rules enforced:
  * Leave-one-project-out (LOPO): no row of the held-out project is in the training set.
  * Warm start: the model may see k% of the held-out project's labelled tests; it is scored on a
    fixed evaluation set of that project which never overlaps the k% sample, for every k.
  * Threshold tuning: the decision threshold for a held-out project is chosen from out-of-fold
    predictions on the OTHER projects only (inner GroupKFold), never from the project's own labels.
  * Per-project normalisation uses only each project's own feature values, never labels.
"""
from __future__ import annotations

from typing import Callable, Iterator

import numpy as np
import pandas as pd
from sklearn.metrics import (average_precision_score, f1_score, precision_recall_curve,
                             precision_score, recall_score, roc_auc_score)
from sklearn.model_selection import GroupKFold

EVAL_SHARE = 0.6          # share of each held-out project kept aside for evaluation in warm start
MAX_WARM_SHARE = 1 - EVAL_SHARE


# --------------------------------------------------------------------------- splits
def lopo_splits(groups: np.ndarray) -> Iterator[tuple[str, np.ndarray, np.ndarray]]:
    """Yield (project, train_idx, test_idx): train = every other project, test = that project."""
    groups = np.asarray(groups)
    for g in sorted(pd.unique(groups)):
        test = np.flatnonzero(groups == g)
        train = np.flatnonzero(groups != g)
        yield g, train, test


def warm_start_split(y: np.ndarray, groups: np.ndarray, project: str, k: float,
                     seed: int) -> tuple[np.ndarray, np.ndarray]:
    """Return (train_idx, eval_idx) for one held-out project at warm-start share k.

    train = all rows of other projects + a stratified k-share of the project's labelled tests.
    eval  = a fixed stratified EVAL_SHARE of the project, identical for every k at a given seed,
            so curves over k compare like with like. Samples are nested (5% is a subset of 10%...).
    """
    if not 0 <= k <= MAX_WARM_SHARE + 1e-9:
        raise ValueError(f"k must be in [0, {MAX_WARM_SHARE}], got {k}")
    y, groups = np.asarray(y), np.asarray(groups)
    rng = np.random.default_rng(seed)
    in_project = np.flatnonzero(groups == project)
    if len(in_project) == 0:
        raise ValueError(f"unknown project {project!r}")
    warm, evaluate = [], []
    for cls in np.unique(y[in_project]):
        idx = rng.permutation(in_project[y[in_project] == cls])
        n = len(idx)
        n_pool = int(round(MAX_WARM_SHARE * n))
        n_take = min(int(round(k * n)), n_pool)
        warm.append(idx[:n_take])
        evaluate.append(idx[n_pool:])
    others = np.flatnonzero(groups != project)
    train = np.concatenate([others, *warm]).astype(int)
    return np.sort(train), np.sort(np.concatenate(evaluate).astype(int))


# --------------------------------------------------------------------------- features
def per_project_normalise(X: pd.DataFrame, groups: np.ndarray, method: str = "rank") -> pd.DataFrame:
    """Rescale each feature within its own project (label-free, so usable on a new repo).

    rank   : percentile rank of the value inside its project (0..1)
    zscore : (value - project mean) / project std (0 where the feature is constant in the project)
    raw+rank: the raw features plus the rank features
    """
    g = pd.Series(np.asarray(groups), index=X.index)
    if method in ("rank", "raw+rank"):
        ranked = X.groupby(g).rank(pct=True)
        if method == "rank":
            return ranked
        return pd.concat([X, ranked.add_suffix("__rank")], axis=1)
    if method == "zscore":
        grouped = X.groupby(g)
        mean, std = grouped.transform("mean"), grouped.transform("std", ddof=0)
        return ((X - mean) / std.replace(0, np.nan)).fillna(0.0)
    if method == "raw":
        return X
    raise ValueError(f"unknown method {method!r}")


# --------------------------------------------------------------------------- thresholds
def best_f1_threshold(y: np.ndarray, prob: np.ndarray) -> float:
    """Threshold on the precision-recall curve that maximises F1 (ties -> highest threshold)."""
    if np.sum(y) == 0:
        return 0.5
    precision, recall, thresholds = precision_recall_curve(y, prob)
    p, r = precision[:-1], recall[:-1]
    f1 = np.where(p + r > 0, 2 * p * r / np.maximum(p + r, 1e-12), 0.0)
    best = np.flatnonzero(f1 == f1.max())
    return float(thresholds[best[-1]])


def inner_oof_threshold(make_model: Callable, X: pd.DataFrame, y: np.ndarray, groups: np.ndarray,
                        n_splits: int = 3) -> tuple[float, np.ndarray]:
    """Choose a threshold from out-of-fold predictions over the TRAINING projects only.

    The caller passes only training rows; GroupKFold keeps each project's tests in a single fold,
    so the threshold reflects performance on projects the inner model has not seen.
    """
    oof = np.zeros(len(y), dtype=float)
    for tr, va in GroupKFold(n_splits=n_splits).split(X, y, groups):
        model = make_model().fit(X.iloc[tr], y[tr])
        oof[va] = model.predict_proba(X.iloc[va])[:, 1]
    return best_f1_threshold(y, oof), oof


# --------------------------------------------------------------------------- experiment runners
def run_lopo(make_model: Callable, X: pd.DataFrame, y: np.ndarray, groups: np.ndarray,
             tune_threshold: bool = False, inner_splits: int = 3, log: Callable = lambda *_: None) -> dict:
    """Leave-one-project-out predictions, optionally with a nested (inner) threshold per project.

    Returns {"prob": out-of-project probabilities aligned with y, "threshold": per-row threshold,
             "per_project": {project: threshold},
             "inner_f1": {project: F1 of the inner out-of-fold predictions at that threshold}}.
    inner_f1 uses training projects only, so it can select between configurations without
    looking at any held-out project's labels.
    """
    y, groups = np.asarray(y), np.asarray(groups)
    prob = np.full(len(y), np.nan)
    row_threshold = np.full(len(y), 0.5)
    per_project, inner_f1 = {}, {}
    for project, train, test in lopo_splits(groups):
        thr = 0.5
        if tune_threshold:
            thr, oof = inner_oof_threshold(make_model, X.iloc[train], y[train], groups[train], inner_splits)
            inner_f1[project] = f1_score(y[train], (oof >= thr).astype(int), zero_division=0)
        model = make_model().fit(X.iloc[train], y[train])
        prob[test] = model.predict_proba(X.iloc[test])[:, 1]
        row_threshold[test] = thr
        per_project[project] = thr
        log(f"    {project:28s} threshold={thr:.3f}")
    return {"prob": prob, "threshold": row_threshold, "per_project": per_project, "inner_f1": inner_f1}


def run_warm_start(make_model: Callable, X: pd.DataFrame, y: np.ndarray, groups: np.ndarray,
                   ks: list[float], seeds: list[int], thresholds: dict | None = None,
                   log: Callable = lambda *_: None) -> pd.DataFrame:
    """One row per (seed, k, project, evaluation test): probability and threshold used.

    `thresholds` maps project -> threshold chosen WITHOUT that project's labels (from run_lopo
    with tune_threshold=True); default 0.5 everywhere.
    """
    y, groups = np.asarray(y), np.asarray(groups)
    rows = []
    for seed in seeds:
        for k in ks:
            for project in sorted(pd.unique(groups)):
                train, evaluate = warm_start_split(y, groups, project, k, seed)
                model = make_model(seed).fit(X.iloc[train], y[train])
                p = model.predict_proba(X.iloc[evaluate])[:, 1]
                thr = (thresholds or {}).get(project, 0.5)
                rows.append(pd.DataFrame({"seed": seed, "k": k, "project": project, "row": evaluate,
                                          "y": y[evaluate], "prob": p, "threshold": thr}))
            log(f"  seed={seed} k={k:.0%} done")
    return pd.concat(rows, ignore_index=True)


def summarise_warm_start(pred: pd.DataFrame) -> dict:
    """Pooled metrics per (k, seed) -> mean/sd over seeds; plus per-project F1 spread per k."""
    out = {}
    for k, by_k in pred.groupby("k"):
        pooled = []
        for _, d in by_k.groupby("seed"):
            pred_lbl = (d.prob >= d.threshold).astype(int)
            s = scores(d.y.values, d.prob.values, 0.5)
            s.update(precision=float(precision_score(d.y, pred_lbl, zero_division=0)),
                     recall=float(recall_score(d.y, pred_lbl, zero_division=0)),
                     f1=float(f1_score(d.y, pred_lbl, zero_division=0)), flagged=int(pred_lbl.sum()))
            pooled.append(s)
        pooled = pd.DataFrame(pooled)
        per_proj = []
        for (proj, _), d in by_k.groupby(["project", "seed"]):
            if d.y.sum() == 0:
                continue
            per_proj.append({"project": proj, "f1": f1_score(d.y, (d.prob >= d.threshold).astype(int),
                                                             zero_division=0)})
        per_proj = pd.DataFrame(per_proj).groupby("project").f1.mean()
        out[f"{k:.2f}"] = {
            "k": float(k),
            **{f"{m}_mean": float(pooled[m].mean()) for m in ["precision", "recall", "f1", "pr_auc", "roc_auc"]},
            **{f"{m}_sd": float(pooled[m].std(ddof=1)) if len(pooled) > 1 else 0.0
               for m in ["precision", "recall", "f1", "pr_auc", "roc_auc"]},
            "n_seeds": int(len(pooled)),
            "eval_tests_per_seed": int(len(by_k) / len(pooled)),
            "eval_flaky_per_seed": int(by_k.y.sum() / len(pooled)),
            "per_project_f1": {p: round(float(v), 4) for p, v in per_proj.items()},
            "per_project_f1_median": float(per_proj.median()),
            "per_project_f1_iqr": [float(per_proj.quantile(0.25)), float(per_proj.quantile(0.75))],
        }
    return out


# --------------------------------------------------------------------------- metrics
def scores(y: np.ndarray, prob: np.ndarray, threshold=0.5) -> dict:
    """Threshold may be a scalar or a per-row array (per-project thresholds)."""
    y, prob = np.asarray(y), np.asarray(prob)
    pred = (prob >= threshold).astype(int)
    both = len(np.unique(y)) == 2
    return {
        "precision": float(precision_score(y, pred, zero_division=0)),
        "recall": float(recall_score(y, pred, zero_division=0)),
        "f1": float(f1_score(y, pred, zero_division=0)),
        "pr_auc": float(average_precision_score(y, prob)) if both else None,
        "roc_auc": float(roc_auc_score(y, prob)) if both else None,
        "flagged": int(pred.sum()),
        "positives": int(y.sum()),
        "n": int(len(y)),
    }


def project_constant_features(X: pd.DataFrame, groups: np.ndarray) -> list[str]:
    """Features that take a single value inside every project (they identify the project)."""
    nun = X.groupby(np.asarray(groups)).nunique()
    return [c for c in X.columns if (nun[c] <= 1).all()]
