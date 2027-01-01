"""Unit tests for validation toolkit: HAC t, BH-FDR, bootstrap, clusters, FM."""
import numpy as np
import pandas as pd

from fintext_quant import validation as V


def test_newaney_west_t_returns_finite_on_iid():
    rng = np.random.default_rng(0)
    x = rng.normal(0.5, 1.0, size=120)
    t, p, n = V.newey_west_t(x)
    assert n == 120
    assert np.isfinite(t) and np.isfinite(p)
    assert 0 <= p <= 1


def test_newey_west_accounts_for_positive_autocorrelation():
    # Strong positive AR(1) with a small positive mean: HAC t should be smaller
    # in magnitude than the naive iid t (which pretends observations are independent).
    rng = np.random.default_rng(1)
    n = 240
    eps = rng.normal(0, 1, n)
    x = np.zeros(n)
    for i in range(1, n):
        x[i] = 0.8 * x[i - 1] + eps[i]
    x = x + 0.15
    t_hac, _, _ = V.newey_west_t(x, lags=8)
    naive = x.mean() / (x.std(ddof=1) / np.sqrt(n))
    assert abs(t_hac) < abs(naive)


def test_bh_fdr_known_values():
    p = [0.01, 0.04, 0.03, 0.005]
    q = V.bh_fdr(p)
    assert np.allclose(q, [0.02, 0.04, 0.04, 0.02], atol=1e-12)
    assert np.all(np.isnan(V.bh_fdr([np.nan, np.nan])))


def test_block_bootstrap_ci_and_sharpe():
    rng = np.random.default_rng(2)
    x = pd.Series(rng.normal(0.5, 1.0, 120))
    lo, hi = V.bootstrap_mean_ci(x, block=6, n_boot=300, seed=7)
    assert lo < x.mean() < hi
    monthly = pd.Series(rng.normal(0.005, 0.03, 80))
    ci = V.bootstrap_performance_ci(monthly, rf_annual=0.015, n_boot=300, seed=7)
    assert ci["ann_lo"] <= ci["ann_hi"]
    assert ci["sharpe_lo"] <= ci["sharpe_hi"]
    assert 0 <= ci["p_sharpe_le_0"] <= 1


def test_factor_clusters_and_effective_n():
    corr = pd.DataFrame(
        np.eye(4),
        index=["a", "b", "c", "d"], columns=["a", "b", "c", "d"],
    )
    corr.loc["a", "b"] = corr.loc["b", "a"] = 0.9
    cl = V.factor_clusters(corr, threshold=0.75)
    assert cl["a"] == cl["b"]
    assert cl["c"] != cl["a"]
    assert cl.nunique() == 3
    neff = V.effective_n_factors(pd.DataFrame(np.eye(5)))
    assert abs(neff - 5.0) < 1e-9


def test_fama_macbeth_recovers_positive_slope():
    rng = np.random.default_rng(3)
    rows = []
    for m in range(24):
        date = pd.Timestamp("2020-01-31") + pd.offsets.MonthEnd(m)
        for i in range(80):
            f = rng.normal()
            c = rng.normal()
            y = 0.02 * np.clip(f, -2, 2) + 0.001 * c + rng.normal(0, 0.05)
            rows.append({"date": date, "f": f, "c1": c, "fwd_ret": y})
    df = pd.DataFrame(rows)
    beta = V.fama_macbeth_coef(df, "f", ["c1"], min_n=30)
    assert len(beta) == 24
    assert beta.mean() > 0


def test_deflated_sharpe_ratio_penalizes_more_trials():
    rng = np.random.default_rng(11)
    r = pd.Series(rng.normal(0.012, 0.04, 90))
    trial_sr = list(rng.normal(0.15, 0.12, 10))
    d_small = V.deflated_sharpe_ratio(r, n_trials=2, trial_sharpes=trial_sr[:2])
    d_big = V.deflated_sharpe_ratio(r, n_trials=50, trial_sharpes=trial_sr)
    assert d_small["status"] == "computed" and d_big["status"] == "computed"
    assert 0.0 <= d_big["dsr_prob"] <= 1.0
    assert d_big["sr0"] >= 0.0
    assert d_big["dsr_prob"] < d_small["dsr_prob"]
    assert V.deflated_sharpe_ratio(r, n_trials=1, trial_sharpes=[0.1])["status"].startswith("not_computed")


def test_pbo_cscv_dominant_vs_bounded():
    rng = np.random.default_rng(12)
    mat = pd.DataFrame(rng.normal(0.0, 0.04, (72, 5)))
    mat[0] = 0.02 + rng.normal(0.0, 0.004, 72)
    res = V.probability_of_backtest_overfitting(mat, n_splits=8)
    assert res["status"] == "computed"
    assert res["n_combinations"] == 70
    assert res["pbo"] == 0.0
    rand = V.probability_of_backtest_overfitting(pd.DataFrame(rng.normal(0.0, 0.04, (72, 5))), n_splits=8)
    assert rand["status"] == "computed" and 0.0 <= rand["pbo"] <= 1.0
    bad = V.probability_of_backtest_overfitting(mat, n_splits=7)
    assert bad["status"].startswith("not_computed")
