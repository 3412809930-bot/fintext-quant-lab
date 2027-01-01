"""Statistical validation helpers: HAC t-stats, FDR, block bootstrap, clusters.

These functions exist to keep the research terminal honest:
- monthly ICs are autocorrelated and tested in batches -> use Newey-West (HAC)
  standard errors and Benjamini-Hochberg FDR q-values instead of naive t >= 2;
- factor returns are noisy -> report circular block-bootstrap intervals;
- correlated factors are not independent votes -> report clusters and an
  effective number of factors.

All functions are deterministic (fixed seed) and pure pandas/numpy/scipy.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats


def clean_series(x) -> pd.Series:
    s = pd.Series(x, dtype=float).replace([np.inf, -np.inf], np.nan).dropna()
    return s


def nw_lags(n: int) -> int:
    """Rule-of-thumb Newey-West lag for a mean series (monthly data)."""
    if n <= 1:
        return 0
    return max(0, int(np.floor(4.0 * (n / 100.0) ** (2.0 / 9.0))))


def newey_west_t(x, lags: int | None = None) -> tuple[float, float, int]:
    """HAC (Newey-West) t-stat for the mean of a time series.

    Returns (t, two-sided p from normal approx, n). Bartlett kernel weights.
    """
    s = clean_series(x)
    n = len(s)
    if n < 3:
        return np.nan, np.nan, n
    if lags is None:
        lags = nw_lags(n)
    lags = int(max(0, min(lags, n - 1)))
    arr = s.to_numpy()
    mean = float(arr.mean())
    dev = arr - mean
    gamma0 = float(np.dot(dev, dev) / n)
    long_run = gamma0
    for lag in range(1, lags + 1):
        w = 1.0 - lag / (lags + 1.0)
        gamma = float(np.dot(dev[lag:], dev[:-lag]) / n)
        long_run += 2.0 * w * gamma
    if long_run <= 0 or not np.isfinite(long_run):
        return np.nan, np.nan, n
    se = float(np.sqrt(long_run / n))
    t = mean / se if se > 0 else np.nan
    p = float(2.0 * stats.norm.sf(abs(t))) if np.isfinite(t) else np.nan
    return float(t), p, n


def bh_fdr(p_values) -> np.ndarray:
    """Benjamini-Hochberg adjusted q-values; NaN inputs stay NaN."""
    p = pd.Series(p_values, dtype=float)
    out = pd.Series(np.nan, index=p.index, dtype=float)
    valid = p.dropna()
    m = len(valid)
    if m == 0:
        return out.to_numpy()
    order = np.argsort(valid.to_numpy())
    ranked = valid.to_numpy()[order]
    q = ranked * m / np.arange(1, m + 1)
    q = np.minimum.accumulate(q[::-1])[::-1]
    q = np.clip(q, 0.0, 1.0)
    res = pd.Series(np.nan, index=valid.index, dtype=float)
    res.iloc[order] = q
    out.loc[valid.index] = res
    return out.to_numpy()


def circular_block_bootstrap(x, stat_fn, block: int = 6, n_boot: int = 1000, seed: int = 42):
    """Circular block bootstrap for a time-series statistic.

    stat_fn receives a numpy array and returns a float (or tuple of floats).
    Returns an array with n_boot draws of the statistic.
    """
    arr = clean_series(x).to_numpy()
    n = len(arr)
    if n == 0:
        return np.array([])
    block = int(max(1, min(block, n)))
    rng = np.random.default_rng(seed)
    n_blocks = int(np.ceil(n / block))
    starts = rng.integers(0, n, size=(n_boot, n_blocks))
    idx = (starts[:, :, None] + np.arange(block)[None, None, :]) % n
    idx = idx.reshape(n_boot, -1)[:, :n]
    samples = arr[idx]
    vals = []
    for row in samples:
        try:
            vals.append(stat_fn(row))
        except Exception:
            vals.append(np.nan)
    return np.asarray(vals, dtype=float)


def bootstrap_mean_ci(x, block: int = 6, n_boot: int = 1000, alpha: float = 0.05, seed: int = 42):
    """Block-bootstrap CI for the mean of a series."""
    draws = circular_block_bootstrap(x, np.mean, block=block, n_boot=n_boot, seed=seed)
    draws = draws[np.isfinite(draws)]
    if len(draws) == 0:
        return np.nan, np.nan
    return float(np.quantile(draws, alpha / 2)), float(np.quantile(draws, 1 - alpha / 2))


def annualized_return_from_monthly(monthly) -> float:
    s = clean_series(monthly)
    if len(s) == 0:
        return np.nan
    total = float(np.prod(1.0 + s.to_numpy()))
    if total <= 0:
        return np.nan
    return total ** (12.0 / len(s)) - 1.0


def sharpe_from_monthly(monthly, rf_annual: float = 0.0) -> float:
    s = clean_series(monthly)
    if len(s) < 2:
        return np.nan
    rf_m = (1.0 + rf_annual) ** (1.0 / 12.0) - 1.0
    ex = s.to_numpy() - rf_m
    sd = float(np.std(ex, ddof=1))
    if sd <= 0:
        return np.nan
    return float(np.mean(ex) / sd * np.sqrt(12.0))


def bootstrap_performance_ci(monthly, rf_annual: float = 0.0, block: int = 6,
                             n_boot: int = 1500, alpha: float = 0.05, seed: int = 42) -> dict:
    """Block-bootstrap CI for annualised return, Sharpe and P(Sharpe <= 0)."""
    s = clean_series(monthly)
    if len(s) < 6:
        return {"ann_lo": np.nan, "ann_hi": np.nan, "sharpe_lo": np.nan,
                "sharpe_hi": np.nan, "p_sharpe_le_0": np.nan}
    arr = s.to_numpy()

    def _stats(row):
        return (annualized_return_from_monthly(row), sharpe_from_monthly(row, rf_annual))

    rng = np.random.default_rng(seed)
    n = len(arr)
    b = int(max(1, min(block, n)))
    nb = int(np.ceil(n / b))
    anns, sharps = [], []
    for _ in range(n_boot):
        starts = rng.integers(0, n, size=nb)
        idx = (starts[:, None] + np.arange(b)[None, :]) % n
        row = arr[idx.reshape(-1)[:n]]
        a, sh = _stats(row)
        anns.append(a)
        sharps.append(sh)
    anns = np.asarray(anns, float)
    sharps = np.asarray(sharps, float)
    anns = anns[np.isfinite(anns)]
    sharps = sharps[np.isfinite(sharps)]
    if len(anns) == 0 or len(sharps) == 0:
        return {"ann_lo": np.nan, "ann_hi": np.nan, "sharpe_lo": np.nan,
                "sharpe_hi": np.nan, "p_sharpe_le_0": np.nan}
    return {
        "ann_lo": float(np.quantile(anns, alpha / 2)),
        "ann_hi": float(np.quantile(anns, 1 - alpha / 2)),
        "sharpe_lo": float(np.quantile(sharps, alpha / 2)),
        "sharpe_hi": float(np.quantile(sharps, 1 - alpha / 2)),
        "p_sharpe_le_0": float((sharps <= 0).mean()),
    }


def factor_clusters(corr: pd.DataFrame, threshold: float = 0.75) -> pd.Series:
    """Connected components of factors with |mean cross-sectional corr| >= threshold.

    Returns a Series mapping factor -> cluster label (C1, C2, ...).
    """
    if corr is None or corr.empty:
        return pd.Series(dtype=object)
    labels = list(corr.index)
    adj = {f: set() for f in labels}
    for i, a in enumerate(labels):
        for b in labels[i + 1:]:
            v = corr.loc[a, b]
            if np.isfinite(v) and abs(v) >= threshold:
                adj[a].add(b)
                adj[b].add(a)
    seen: set[str] = set()
    out: dict[str, str] = {}
    cid = 0
    for f in labels:
        if f in seen:
            continue
        cid += 1
        stack = [f]
        seen.add(f)
        while stack:
            u = stack.pop()
            out[u] = f"C{cid}"
            for v in adj[u]:
                if v not in seen:
                    seen.add(v)
                    stack.append(v)
    return pd.Series(out, name="cluster")


def effective_n_factors(corr: pd.DataFrame) -> float:
    """Participation ratio n_eff = (sum lambda)^2 / sum(lambda^2) of a correlation matrix."""
    if corr is None or corr.empty:
        return np.nan
    m = corr.to_numpy(dtype=float).copy()
    m = np.where(np.isfinite(m), m, 0.0)
    diag = np.nanmean(np.diag(corr.to_numpy(dtype=float))) if len(m) else 1.0
    if not np.isfinite(diag) or diag <= 0:
        diag = 1.0
    np.fill_diagonal(m, diag)
    ev = np.linalg.eigvalsh(m)
    ev = np.clip(ev, 0.0, None)
    denom = float(np.sum(ev ** 2))
    if denom <= 0:
        return np.nan
    return float((np.sum(ev) ** 2) / denom)


def fama_macbeth_coef(panel: pd.DataFrame, factor: str, controls: list[str],
                      ret_col: str = "fwd_ret", min_n: int = 30) -> pd.Series:
    """Monthly cross-sectional slope of fwd_ret on rank-standardised factor + controls.

    Returns a monthly Series of factor slopes. Ranks are scaled to [-1, 1].
    Rows missing the factor, target or any control are dropped month by month.
    """
    cols = [factor] + [c for c in controls if c != factor]
    sub = panel[["date", ret_col] + cols].dropna()
    out: dict[pd.Timestamp, float] = {}
    for date, g in sub.groupby("date"):
        if len(g) < max(min_n, len(cols) + 5):
            continue
        x = np.column_stack([
            (g[c].rank(pct=True).to_numpy() - 0.5) * 2.0 for c in cols
        ])
        y = g[ret_col].to_numpy(dtype=float)
        # add intercept
        X = np.column_stack([np.ones(len(g)), x])
        try:
            beta, *_ = np.linalg.lstsq(X, y, rcond=None)
        except np.linalg.LinAlgError:
            continue
        if np.isfinite(beta[1]):
            out[pd.Timestamp(date)] = float(beta[1])
    return pd.Series(out, dtype=float).sort_index()


# ---------------------------------------------------------------------------
# Multiple-testing / overfitting adjustments (v0.4 governance)
# ---------------------------------------------------------------------------
EULER_MASCHERONI = 0.5772156649015329


def deflated_sharpe_ratio(returns, n_trials: int, sr_variance: float | None = None,
                          trial_sharpes: list[float] | None = None,
                          sr_benchmark: float = 0.0) -> dict:
    """Deflated Sharpe Ratio (Bailey & Lopez de Prado 2014).

    Parameters
    ----------
    returns : array-like
        Per-period (monthly) strategy returns.
    n_trials : int
        Number of strategy configurations tried on the same data (search count).
    sr_variance : float, optional
        Variance of per-period Sharpe ratios across trials. If omitted and
        ``trial_sharpes`` (length >= 2) is provided, it is computed with ddof=1.
    trial_sharpes : list[float], optional
        Per-period Sharpe ratios of the searched trials (including or excluding
        the current trial consistently).
    sr_benchmark : float
        Baseline Sharpe before deflation (default 0).

    Returns
    -------
    dict with dsr_prob, sr_period, sr0 (expected max Sharpe under the null),
    sr_variance, n_trials, T, skew, kurtosis_raw, status.
    """
    s = clean_series(returns)
    T = len(s)
    out = {
        "dsr_prob": np.nan, "sr_period": np.nan, "sr0": np.nan,
        "sr_variance": np.nan, "n_trials": int(n_trials), "T": int(T),
        "skew": np.nan, "kurtosis_raw": np.nan, "status": "not_computed",
    }
    if T < 4:
        out["status"] = "not_computed: need >=4 observations"
        return out
    arr = s.to_numpy(dtype=float)
    mu = float(arr.mean())
    sd = float(arr.std(ddof=1))
    if not np.isfinite(sd) or sd <= 0:
        out["status"] = "not_computed: zero variance"
        return out
    sr = mu / sd
    out["sr_period"] = sr
    if n_trials < 2:
        out["status"] = "not_computed: need >=2 trials for multiple-testing deflation"
        return out
    if sr_variance is None:
        if trial_sharpes is None or len(trial_sharpes) < 2:
            out["status"] = "not_computed: sr_variance / trial_sharpes unavailable"
            return out
        tv = np.asarray([float(x) for x in trial_sharpes if np.isfinite(x)], dtype=float)
        if len(tv) < 2:
            out["status"] = "not_computed: fewer than 2 finite trial Sharpes"
            return out
        sr_variance = float(np.var(tv, ddof=1))
    sr_variance = float(sr_variance)
    out["sr_variance"] = sr_variance
    if not np.isfinite(sr_variance) or sr_variance <= 0:
        out["status"] = "not_computed: non-positive cross-trial Sharpe variance"
        return out
    skew = float(s.skew()) if T >= 3 else 0.0
    excess_kurt = float(s.kurt()) if T >= 4 else 0.0
    if not np.isfinite(skew):
        skew = 0.0
    if not np.isfinite(excess_kurt):
        excess_kurt = 0.0
    kurt_raw = excess_kurt + 3.0
    out["skew"], out["kurtosis_raw"] = skew, kurt_raw

    n = float(max(int(n_trials), 2))
    z1 = float(stats.norm.ppf(1.0 - 1.0 / n))
    z2 = float(stats.norm.ppf(1.0 - 1.0 / (n * np.e)))
    sr0 = float(np.sqrt(sr_variance) * ((1.0 - EULER_MASCHERONI) * z1 + EULER_MASCHERONI * z2))
    out["sr0"] = sr0

    var_term = 1.0 - skew * sr + (kurt_raw - 1.0) / 4.0 * sr ** 2
    if not np.isfinite(var_term) or var_term <= 0:
        out["status"] = "not_computed: invalid variance term (skew/kurtosis/SR)"
        return out
    z = (sr - max(sr0, sr_benchmark)) * np.sqrt(T - 1.0) / np.sqrt(var_term)
    out["dsr_prob"] = float(stats.norm.cdf(z))
    out["status"] = "computed"
    return out


def probability_of_backtest_overfitting(returns_matrix: pd.DataFrame, n_splits: int = 8,
                                        metric: str = "sharpe") -> dict:
    """Probability of Backtest Overfitting via CSCV (Bailey et al. 2015).

    Parameters
    ----------
    returns_matrix : DataFrame (T months x N strategy variants), per-period returns.
    n_splits : int, even number of contiguous sub-periods (S). Combination count
        is C(S, S/2); default S=8 -> 70 splits.
    metric : {"sharpe"} performance metric on each half.

    Returns
    -------
    dict with pbo (fraction of splits where the IS-best strategy has below-median
    OOS rank), n_trials, n_months, n_splits, n_combinations, status.
    """
    from itertools import combinations

    out = {
        "pbo": np.nan, "n_trials": 0, "n_months": 0, "n_splits": int(n_splits),
        "n_combinations": 0, "metric": metric, "status": "not_computed",
    }
    if not isinstance(returns_matrix, pd.DataFrame):
        returns_matrix = pd.DataFrame(returns_matrix)
    mat = returns_matrix.replace([np.inf, -np.inf], np.nan).dropna(how="any")
    T, N = mat.shape
    out["n_trials"], out["n_months"] = int(N), int(T)
    if metric != "sharpe":
        out["status"] = f"not_computed: unsupported metric {metric!r}"
        return out
    if N < 2:
        out["status"] = "not_computed: need >=2 strategy variants"
        return out
    if n_splits < 2 or n_splits % 2 != 0:
        out["status"] = "not_computed: n_splits must be an even integer >=2"
        return out
    if T < n_splits * 2:
        out["status"] = "not_computed: need >= 2*n_splits months"
        return out

    arr = mat.to_numpy(dtype=float)
    blocks = np.array_split(np.arange(T), n_splits)
    half = n_splits // 2

    def _sharpe(x: np.ndarray) -> np.ndarray:
        mu = x.mean(axis=0)
        sd = x.std(axis=0, ddof=1)
        with np.errstate(divide="ignore", invalid="ignore"):
            sr = np.where(sd > 0, mu / sd, -np.inf)
        return sr

    combos = list(combinations(range(n_splits), half))
    overfit = 0
    valid = 0
    for is_ids in combos:
        is_set = set(is_ids)
        oos_ids = [i for i in range(n_splits) if i not in is_set]
        is_rows = np.concatenate([blocks[i] for i in is_ids])
        oos_rows = np.concatenate([blocks[i] for i in oos_ids])
        sr_is = _sharpe(arr[is_rows])
        sr_oos = _sharpe(arr[oos_rows])
        if not np.any(np.isfinite(sr_is)) or not np.any(np.isfinite(sr_oos)):
            continue
        best = int(np.nanargmax(np.where(np.isfinite(sr_is), sr_is, -np.inf)))
        best_oos = sr_oos[best]
        if not np.isfinite(best_oos):
            overfit += 1
            valid += 1
            continue
        # relative rank in (0,1): rank / (N+1), ties averaged
        less = int(np.sum(sr_oos < best_oos))
        eq = int(np.sum(sr_oos == best_oos))
        avg_rank = less + (eq + 1.0) / 2.0
        omega = avg_rank / (N + 1.0)
        if omega <= 0.5:
            overfit += 1
        valid += 1
    out["n_combinations"] = int(valid)
    if valid == 0:
        out["status"] = "not_computed: no valid CSCV combinations"
        return out
    out["pbo"] = float(overfit / valid)
    out["status"] = "computed"
    return out
