"""Factor analytics: IC, quantile returns, factor correlations, leaderboard."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .factors import FACTOR_COLUMNS, factor_label
from .validation import (
    bh_fdr,
    bootstrap_mean_ci,
    effective_n_factors,
    factor_clusters,
    fama_macbeth_coef,
    newey_west_t,
)

# Controls used in the Fama-MacBeth incremental test (classic price/fundamental blocks).
INCREMENTAL_CONTROLS = ["small_size", "value_inv_tobinq", "momentum_12_1", "low_vol_60d"]


def filter_dates(panel: pd.DataFrame, start=None, end=None) -> pd.DataFrame:
    d = panel["date"]
    m = pd.Series(True, index=panel.index)
    if start is not None:
        m &= d >= pd.Timestamp(start)
    if end is not None:
        m &= d <= pd.Timestamp(end)
    return panel.loc[m]


def ic_series(panel: pd.DataFrame, factor: str, start=None, end=None, min_n: int = 20) -> pd.Series:
    df = filter_dates(panel, start, end)[["date", factor, "fwd_ret"]].dropna()
    out: dict[pd.Timestamp, float] = {}
    for date, g in df.groupby("date"):
        if len(g) < min_n:
            continue
        x = g[factor].rank(method="average")
        y = g["fwd_ret"].rank(method="average")
        r = x.corr(y)
        if np.isfinite(r):
            out[pd.Timestamp(date)] = float(r)
    return pd.Series(out, dtype=float).sort_index()


def ic_summary(panel: pd.DataFrame, factor: str, start=None, end=None, min_n: int = 20) -> dict:
    s = ic_series(panel, factor, start, end, min_n)
    n = len(s)
    if n == 0:
        return {"mean_ic": np.nan, "std_ic": np.nan, "ir": np.nan, "t_stat": np.nan,
                "nw_t": np.nan, "p_nw": np.nan, "ci_low": np.nan, "ci_high": np.nan,
                "n_months": 0, "win_rate": np.nan}
    mean = float(s.mean())
    std = float(s.std(ddof=1)) if n > 1 else np.nan
    ir = mean / std if std and std > 0 else np.nan
    t = ir * np.sqrt(n) if np.isfinite(ir) else np.nan
    nw_t, p_nw, _ = newey_west_t(s)
    ci_low, ci_high = bootstrap_mean_ci(s, block=6, n_boot=800)
    return {
        "mean_ic": mean,
        "std_ic": std,
        "ir": ir,
        "t_stat": t,
        "nw_t": nw_t,
        "p_nw": p_nw,
        "ci_low": ci_low,
        "ci_high": ci_high,
        "n_months": int(n),
        "win_rate": float((s > 0).mean()),
    }


def quantile_returns(
    panel: pd.DataFrame, factor: str, start=None, end=None,
    n_quantiles: int = 5, min_n: int = 30,
) -> pd.DataFrame:
    df = filter_dates(panel, start, end)[["date", factor, "fwd_ret"]].dropna()
    rows = []
    for date, g in df.groupby("date"):
        if len(g) < n_quantiles * 5:
            continue
        q = pd.qcut(g[factor].rank(method="first"), n_quantiles, labels=False) + 1
        mean_ret = g.groupby(q)["fwd_ret"].mean()
        mean_ret.name = pd.Timestamp(date)
        rows.append(mean_ret)
    if not rows:
        return pd.DataFrame(columns=range(1, n_quantiles + 1))
    out = pd.DataFrame(rows).sort_index()
    return out


def annualize(monthly_ret: pd.Series) -> float:
    s = monthly_ret.dropna()
    if len(s) == 0:
        return np.nan
    total = float((1.0 + s).prod())
    if total <= 0:
        return np.nan
    return total ** (12.0 / len(s)) - 1.0


def long_short_stats(panel: pd.DataFrame, factor: str, start=None, end=None, n_quantiles: int = 5) -> dict:
    q = quantile_returns(panel, factor, start, end, n_quantiles)
    if q.empty:
        return {"ls_ann": np.nan, "ls_sharpe": np.nan, "top_minus_bottom": np.nan}
    ls = q[n_quantiles] - q[1]
    ann = annualize(ls)
    vol = float(ls.std(ddof=1)) * np.sqrt(12) if len(ls) > 1 else np.nan
    sharpe = ann / vol if vol and vol > 0 else np.nan
    return {
        "ls_ann": ann,
        "ls_sharpe": sharpe,
        "top_minus_bottom": float(q[n_quantiles].mean() - q[1].mean()),
    }


def factor_correlation(panel: pd.DataFrame, start=None, end=None, factors=None) -> pd.DataFrame:
    factors = list(factors or FACTOR_COLUMNS)
    df = filter_dates(panel, start, end)
    mats = []
    for _, g in df.groupby("date"):
        sub = g[factors]
        if sub.notna().sum().sum() == 0:
            continue
        corr = sub.corr(method="spearman")
        mats.append(corr.values.astype(float))
    if not mats:
        return pd.DataFrame(index=factors, columns=factors, dtype=float)
    arr = np.stack(mats, axis=0)
    with np.errstate(all="ignore"):
        mean = np.nanmean(arr, axis=0)
    return pd.DataFrame(mean, index=factors, columns=factors)


def coverage(panel: pd.DataFrame, factor: str, start=None, end=None) -> pd.Series:
    df = filter_dates(panel, start, end)
    return df.groupby("date")[factor].apply(lambda x: int(x.notna().sum())).sort_index()


def factor_summary_table(panel: pd.DataFrame, start=None, end=None) -> pd.DataFrame:
    rows = []
    for f in FACTOR_COLUMNS:
        s = ic_summary(panel, f, start, end)
        ls = long_short_stats(panel, f, start, end)
        rows.append({
            "factor": f,
            "mean_ic": s["mean_ic"],
            "ic_ir": s["ir"],
            "t_stat": s["t_stat"],
            "nw_t": s["nw_t"],
            "p_nw": s["p_nw"],
            "win_rate": s["win_rate"],
            "ls_ann": ls["ls_ann"],
            "ls_sharpe": ls["ls_sharpe"],
            "n_months": s["n_months"],
        })
    out = pd.DataFrame(rows).set_index("factor")
    out["q_bh"] = bh_fdr(out["p_nw"].to_numpy())
    return out


def factor_audit(panel: pd.DataFrame, start=None, end=None, corr=None) -> pd.DataFrame:
    """Noise audit: FDR, HAC t, stability, coverage, redundancy and incremental FM test.

    Statistical rules (screening aids, not verdicts on economic validity):
    - p_nw from Newey-West t of the monthly IC series; q_bh = BH-FDR across 31 factors.
    - incremental test: Fama-MacBeth monthly cross-sectional regression of next-period
      return on the factor plus size/value/momentum/low-vol controls (rank-standardised).
    - 核心候选: q_bh <= 0.10, |mean_ic| >= 0.02, yearly sign consistency >= 60%, and the
      incremental FM slope has the same sign and |fm_nw_t| >= 1.645.
    - 观察: q_bh <= 0.25 or |mean_ic| >= 0.03 or |fm_nw_t| >= 1.645.
    - 噪声/弱: otherwise.
    A "· 高相关" suffix flags max |corr| >= 0.8 with another factor.
    """
    if corr is None:
        corr = factor_correlation(panel, start, end)
    clusters = factor_clusters(corr, threshold=0.75)
    panel_scope = filter_dates(panel, start, end)
    rows = []
    for f in FACTOR_COLUMNS:
        s = ic_summary(panel, f, start, end)
        ls = long_short_stats(panel, f, start, end)
        ic = ic_series(panel, f, start, end)
        if len(ic) > 0:
            m = float(ic.mean())
            yearly = ic.groupby(ic.index.year).mean()
            sign_cons = float((np.sign(yearly) == np.sign(m)).mean()) if m != 0 else np.nan
            cov = coverage(panel, f, start, end)
            avg_cov = float(cov.mean()) if len(cov) else np.nan
            early = float(ic[ic.index <= pd.Timestamp("2021-12-31")].mean())
            late = float(ic[ic.index >= pd.Timestamp("2022-01-31")].mean())
        else:
            sign_cons = avg_cov = early = late = np.nan
        others = corr.loc[f].drop(labels=[f], errors="ignore") if not corr.empty else pd.Series(dtype=float)
        abs_other = others.abs().dropna()
        max_corr = float(abs_other.max()) if len(abs_other) else np.nan
        max_corr_with = factor_label(abs_other.idxmax()) if len(abs_other) else ""

        # Fama-MacBeth incremental slope (control for the classic four blocks).
        fm = fama_macbeth_coef(panel_scope, f, INCREMENTAL_CONTROLS, min_n=30)
        fm_mean = float(fm.mean()) if len(fm) else np.nan
        fm_t, fm_p, fm_n = newey_west_t(fm)
        rows.append({
            "factor": f,
            "mean_ic": s["mean_ic"],
            "ic_ir": s["ir"],
            "t_stat": s["t_stat"],
            "nw_t": s["nw_t"],
            "p_nw": s["p_nw"],
            "ci_low": s["ci_low"],
            "ci_high": s["ci_high"],
            "win_rate": s["win_rate"],
            "ls_ann": ls["ls_ann"],
            "sign_consistency": sign_cons,
            "avg_coverage": avg_cov,
            "ic_early": early,
            "ic_late": late,
            "max_abs_corr": max_corr,
            "max_corr_with": max_corr_with,
            "cluster": clusters.get(f, ""),
            "fm_premium": fm_mean,
            "fm_t": fm_t,
            "fm_p": fm_p,
            "fm_n": fm_n,
        })
    out = pd.DataFrame(rows).set_index("factor")
    out["q_bh"] = bh_fdr(out["p_nw"].to_numpy())
    out["fm_q_bh"] = bh_fdr(out["fm_p"].to_numpy())
    verdicts = []
    for f, r in out.iterrows():
        mic, q, sc = r["mean_ic"], r["q_bh"], r["sign_consistency"]
        fm_t, fm_p = r["fm_t"], r["fm_premium"]
        raw_supported = np.isfinite(q) and q <= 0.10 and np.isfinite(mic) and abs(mic) >= 0.02 and (
            not np.isfinite(sc) or sc >= 0.6
        )
        incremental_supported = np.isfinite(fm_t) and abs(fm_t) >= 1.645 and np.isfinite(mic) and np.isfinite(fm_p) and (
            np.sign(fm_p) == np.sign(mic)
        )
        if raw_supported and incremental_supported:
            verdict = "核心候选"
        elif (np.isfinite(q) and q <= 0.25) or (np.isfinite(mic) and abs(mic) >= 0.03) or (
            np.isfinite(fm_t) and abs(fm_t) >= 1.645
        ):
            verdict = "观察"
        else:
            verdict = "噪声/弱"
        if np.isfinite(r["max_abs_corr"]) and r["max_abs_corr"] >= 0.8:
            verdict += " · 高相关"
        verdicts.append(verdict)
    out["verdict"] = verdicts
    return out


def factor_space_summary(corr: pd.DataFrame) -> dict:
    """Effective number of independent factors and cluster count."""
    if corr is None or corr.empty:
        return {"effective_n": np.nan, "n_clusters": 0}
    clusters = factor_clusters(corr, threshold=0.75)
    return {
        "effective_n": effective_n_factors(corr),
        "n_clusters": int(clusters.nunique()) if len(clusters) else 0,
    }
