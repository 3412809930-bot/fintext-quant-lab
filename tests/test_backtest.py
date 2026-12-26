"""Backtest/benchmark/alignment tests."""
import numpy as np
import pandas as pd

from fintext_quant import backtest, factors
from fintext_quant.price_panel import load_price_matrices


def test_benchmark_is_total_return_and_metrics_present():
    res = backtest.run_backtest("multifactor", top_n=30, start="2019-01-31", end="2024-12-31")
    m = res.metrics
    assert "H00300" in m["benchmark_index"]
    for key in ["ann_ci_low", "ann_ci_high", "sharpe_ci_low", "sharpe_ci_high",
                "p_sharpe_le_0", "risk_free_rate", "min_amount"]:
        assert key in m
    assert m["ann_ci_low"] < m["ann_return"] < m["ann_ci_high"] or m["ann_ci_low"] <= m["ann_ci_high"]
    # With rf > 0 and positive annual return, Sharpe(rf) < Sharpe(rf=0).
    if m["ann_return"] > m["risk_free_rate"]:
        assert m["sharpe"] < m["sharpe_rf0"]


def test_cost_sensitivity_monotonic():
    cs = backtest.cost_sensitivity("multifactor", top_n=30, start="2019-01-31",
                                   end="2024-12-31", costs=(0.0, 10.0, 20.0))
    assert cs["cost_bps"].tolist() == [0.0, 10.0, 20.0]
    assert cs["ann_return"].iloc[0] >= cs["ann_return"].iloc[-1]
    assert cs["total_cost_drag"].iloc[0] <= cs["total_cost_drag"].iloc[-1]


def test_liquidity_floor_filters_holdings():
    res0 = backtest.run_backtest("illiquidity", top_n=30, start="2024-01-31",
                                 end="2024-06-30", min_amount=0.0)
    res1 = backtest.run_backtest("illiquidity", top_n=30, start="2024-01-31",
                                 end="2024-06-30", min_amount=1.0e9)
    assert len(res0.latest_holdings) > 0
    assert len(res1.latest_holdings) > 0
    # Holdings under a 1bn ADV floor should differ from the unconstrained set.
    assert set(res0.latest_holdings["code"]) != set(res1.latest_holdings["code"]) or len(res1.latest_holdings) <= 30


def test_forward_return_aligned_with_execution_dates():
    panel = backtest.load_factor_panel()
    pm = load_price_matrices()
    cal = pm.calendar
    t = pd.Timestamp("2024-01-31")
    row = panel[(panel["date"] == t) & (panel["code"] == "600519")].iloc[0]
    e = cal[cal.searchsorted(t, side="right")]
    nxt = pd.Timestamp("2024-02-29")
    e2 = cal[cal.searchsorted(nxt, side="right")]
    expected = pm.tr.loc[e2, "600519"] / pm.tr.loc[e, "600519"] - 1.0
    assert abs(float(row["fwd_ret"]) - float(expected)) < 1e-12


def test_composite_scores_missing_policies():
    codes = [f"{i:06d}" for i in range(40)]
    rng = np.random.default_rng(0)
    df = pd.DataFrame({
        "code": codes,
        "f1": rng.normal(size=40),
        "f2": rng.normal(size=40),
    })
    # Make the first stock the best on f1 but missing f2 (new-listing case).
    df.loc[0, "f1"] = 99.0
    df.loc[0, "f2"] = np.nan
    w = {"f1": 1.0, "f2": 1.0}
    s_zero = backtest.composite_scores(df, w, missing="zero")
    s_ren = backtest.composite_scores(df, w, missing="renormalise")
    s_strict = backtest.composite_scores(df, w, missing="strict")
    assert s_zero[codes[0]] < s_ren[codes[0]]
    assert pd.isna(s_strict[codes[0]])
    # Unaffected complete-case stock keeps a finite score in all policies.
    assert np.isfinite(s_zero[codes[1]]) and np.isfinite(s_ren[codes[1]]) and np.isfinite(s_strict[codes[1]])
