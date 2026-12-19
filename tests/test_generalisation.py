"""Leakage and correctness tests for the cross-project evaluation code (synthetic data only)."""
import numpy as np
import pandas as pd
import pytest

import generalisation as g


def make_data(n_projects=6, per_project=120, flaky_rate=0.15, seed=0):
    rng = np.random.default_rng(seed)
    groups = np.repeat([f"p{i}" for i in range(n_projects)], per_project)
    y = (rng.random(len(groups)) < flaky_rate).astype(int)
    X = pd.DataFrame({
        "a": rng.normal(size=len(groups)) + y,
        "b": rng.normal(size=len(groups)) * (1 + np.repeat(np.arange(n_projects), per_project)),
        "const": np.repeat(np.arange(n_projects), per_project).astype(float),
    })
    return X, y, groups


class SpyModel:
    """Records the row index labels it is trained on; predicts a constant-ish score."""
    fits: list = []

    def __init__(self, seed=0):
        self.seed = seed

    def fit(self, X, y):
        SpyModel.fits.append(set(X.index))
        return self

    def predict_proba(self, X):
        p = 1 / (1 + np.exp(-X["a"].to_numpy()))
        return np.column_stack([1 - p, p])


@pytest.fixture(autouse=True)
def reset_spy():
    SpyModel.fits = []


def test_lopo_held_out_project_never_in_training():
    X, y, groups = make_data()
    for project, train, test in g.lopo_splits(groups):
        assert not set(groups[train]) & {project}
        assert set(groups[test]) == {project}
        assert len(train) + len(test) == len(y)


def test_run_lopo_with_threshold_tuning_never_trains_on_held_out_rows():
    X, y, groups = make_data()
    out = g.run_lopo(SpyModel, X, y, groups, tune_threshold=True, inner_splits=3)
    projects = sorted(set(groups))
    # per outer project: 3 inner fits + 1 outer fit
    assert len(SpyModel.fits) == len(projects) * 4
    for i, project in enumerate(projects):
        held_out = set(np.flatnonzero(groups == project))
        for fitted_rows in SpyModel.fits[i * 4:(i + 1) * 4]:
            assert not fitted_rows & held_out, f"rows of {project} leaked into training"
    assert not np.isnan(out["prob"]).any()
    assert set(out["per_project"]) == set(projects)


@pytest.mark.parametrize("k", [0.0, 0.05, 0.1, 0.2, 0.4])
def test_warm_start_train_and_eval_disjoint_and_only_k_share_seen(k):
    X, y, groups = make_data()
    train, evaluate = g.warm_start_split(y, groups, "p2", k, seed=1)
    assert not set(train) & set(evaluate)
    assert set(groups[evaluate]) == {"p2"}
    seen = train[groups[train] == "p2"]
    n_proj = (groups == "p2").sum()
    assert abs(len(seen) - k * n_proj) <= 2           # rounding per class
    if k == 0:
        assert len(seen) == 0
    # all other projects are fully in training
    assert set(np.flatnonzero(groups != "p2")) <= set(train)


def test_warm_start_eval_set_fixed_across_k_and_samples_nested():
    X, y, groups = make_data()
    evals, seens = [], []
    for k in [0.0, 0.05, 0.1, 0.2, 0.4]:
        train, evaluate = g.warm_start_split(y, groups, "p3", k, seed=7)
        evals.append(tuple(evaluate))
        seens.append(set(train[groups[train] == "p3"]))
    assert len(set(evals)) == 1
    for small, big in zip(seens, seens[1:]):
        assert small <= big


def test_warm_start_is_stratified():
    rng = np.random.default_rng(3)
    groups = np.repeat(["a", "b"], 1000)
    y = (rng.random(2000) < 0.1).astype(int)
    train, evaluate = g.warm_start_split(y, groups, "a", 0.2, seed=0)
    seen = train[groups[train] == "a"]
    assert y[seen].mean() == pytest.approx(y[groups == "a"].mean(), abs=0.01)
    assert y[evaluate].mean() == pytest.approx(y[groups == "a"].mean(), abs=0.01)


def test_warm_start_rejects_k_beyond_pool():
    X, y, groups = make_data()
    with pytest.raises(ValueError):
        g.warm_start_split(y, groups, "p0", 0.5, seed=0)


def test_run_warm_start_held_out_eval_rows_never_trained_on():
    X, y, groups = make_data(n_projects=3)
    pred = g.run_warm_start(SpyModel, X, y, groups, ks=[0.0, 0.2], seeds=[0, 1])
    projects = sorted(set(groups))
    i = 0
    for seed in [0, 1]:
        for k in [0.0, 0.2]:
            for project in projects:
                eval_rows = set(pred.loc[(pred.seed == seed) & (pred.k == k) & (pred.project == project), "row"])
                assert eval_rows and not SpyModel.fits[i] & eval_rows
                i += 1
    summary = g.summarise_warm_start(pred)
    assert set(summary) == {"0.00", "0.20"}
    assert summary["0.00"]["n_seeds"] == 2


def test_per_project_normalise_uses_only_own_project():
    X, y, groups = make_data()
    base = g.per_project_normalise(X, groups, "rank")
    X2 = X.copy()
    X2.loc[groups == "p0", "b"] *= 1000            # change one project only
    changed = g.per_project_normalise(X2, groups, "rank")
    pd.testing.assert_frame_equal(base[groups != "p0"], changed[groups != "p0"])
    assert base.min().min() > 0 and base.max().max() <= 1


def test_zscore_project_constant_feature_becomes_zero():
    X, y, groups = make_data()
    z = g.per_project_normalise(X, groups, "zscore")
    assert (z["const"] == 0).all()
    assert g.project_constant_features(X, groups) == ["const"]


def test_best_f1_threshold_picks_separating_point():
    y = np.array([0, 0, 0, 1, 1])
    prob = np.array([0.1, 0.2, 0.3, 0.35, 0.9])
    thr = g.best_f1_threshold(y, prob)
    assert 0.3 < thr <= 0.35
    assert g.scores(y, prob, thr)["f1"] == 1.0
