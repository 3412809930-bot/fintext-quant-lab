"""Vectorised monthly-rebalance factor backtester.

Research-grade assumptions (documented in the app's methodology page):
- signal at month-end close; execute at the **next trading day's close**
- equal-weight top-N long-only portfolio
- next-day close must be tradable: not suspended (volume > 0),
  not at limit-up; missing prices excluded
- costs: one-way commission/slippage (bps) + sell-side stamp duty (bps)
- survivorship: current CSI 300 constituents only (disclosed)

The engine uses the RQAlpha bundle's `prev_close`-adjusted daily returns, so
dividends are included in total return.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np
import pandas as pd

from . import config, data_store
from .factors import factor_label
from .price_panel import load_price_matrices
from .strategies import STRATEGY_PRESETS
from .validation import bootstrap_performance_ci


@dataclass
class BacktestResult:
    preset: str
    preset_label: str
    weights: dict
    top_n: int
    equity: pd.Series
    benchmark: pd.Series
    monthly: pd.DataFrame
    periods: pd.DataFrame
    holdings_history: pd.DataFrame
    latest_holdings: pd.DataFrame
    metrics: dict


def load_factor_panel() -> pd.DataFrame:
    return pd.read_parquet(config.FACTOR_PANEL_PATH)


def _exec_date(calendar: pd.DatetimeIndex, signal_date: pd.Timestamp) -> Optional[pd.Timestamp]:
    i = int(calendar.searchsorted(pd.Timestamp(signal_date), side="right"))
    if i >= len(calendar):
        return None
    return pd.Timestamp(calendar[i])


def composite_scores(date_df: pd.DataFrame, weights: dict[str, float], missing: str = "zero") -> pd.Series:
    """Cross-sectional rank-standardised composite score.

    Each factor is converted to a percentile rank in [-1, 1] before weighting.
    Missing-factor policies (``missing``):
    - ``zero`` (default): a missing factor contributes a neutral 0 but still
      counts in the denominator — avoids quietly reweighting a newly listed
      stock onto whichever factors happen to exist (e.g. no 12-1 momentum).
    - ``strict``: stocks missing any factor in the strategy are excluded.
    - ``renormalise``: legacy v0.2 behaviour (skip missing, renormalise weights).

    Only factors available in ``date_df`` with >=20 valid observations and >1
    unique value are included.  For strict/zero the denominator is fixed across
    stocks; for renormalise it is per-stock.
    """
    if missing not in ("zero", "strict", "renormalise"):
        raise ValueError(f"unknown missing-factor policy: {missing!r}")
    df = date_df.set_index("code")
    num = pd.Series(0.0, index=df.index)
    wsum = pd.Series(0.0, index=df.index)
    total_w = 0.0
    present_masks = []
    for factor, w in weights.items():
        if factor not in df.columns:
            continue
        x = pd.to_numeric(df[factor], errors="coerce").astype(float)
        valid = x.dropna()
        if len(valid) < 20 or valid.nunique() <= 1:
            continue
        r = (x.rank(pct=True) - 0.5) * 2.0
        aw = abs(w)
        total_w += aw
        if missing == "renormalise":
            num = num.add(r.fillna(0.0) * w, fill_value=0.0)
            wsum = wsum.add(r.notna().astype(float) * aw, fill_value=0.0)
        else:
            num = num.add(r.fillna(0.0) * w, fill_value=0.0)
            wsum = wsum.add(aw, fill_value=0.0)
            present_masks.append(r.notna())
    score = num / wsum.replace(0.0, np.nan)
    if missing == "strict":
        if present_masks:
            mask = present_masks[0].copy()
            for m in present_masks[1:]:
                mask &= m
            score = score.where(mask)
        else:
            score = pd.Series(np.nan, index=df.index)
    elif total_w <= 0:
        score = pd.Series(np.nan, index=df.index)
    return score


def _annualised_from_daily(equity: pd.Series, initial: float) -> tuple[float, float]:
    n = len(equity) - 1
    if n <= 0:
        return np.nan, np.nan
    total = float(equity.iloc[-1] / initial - 1.0)
    ann = (1.0 + total) ** (252.0 / n) - 1.0 if total > -1 else np.nan
    return total, ann


def run_backtest(
    preset: str = "multifactor",
    top_n: Optional[int] = None,
    start: str = "2019-01-31",
    end: str = "2024-12-31",
    cost_bps: float = 10.0,
    stamp_bps: float = 5.0,
    capital: float = config.DEFAULT_CAPITAL,
    panel: Optional[pd.DataFrame] = None,
    min_amount: float = 0.0,
    risk_free_rate: float = config.RISK_FREE_RATE,
    missing: str = "zero",
) -> BacktestResult:
    """Run a monthly top-N backtest.

    The benchmark is the CSI 300 **total-return** index (H00300), matching the
    dividend-inclusive total return used by the strategy.  ``min_amount`` is an
    optional 20-day average turnover (CNY) liquidity floor at the execution date.
    Limit-down/suspension sell constraints and market impact are not modelled and
    are disclosed as limitations.
    """
    if preset not in STRATEGY_PRESETS:
        raise KeyError(f"unknown strategy preset: {preset}")
    spec = STRATEGY_PRESETS[preset]
    weights = spec["weights"]
    top_n = int(top_n or spec["default_top_n"])

    if panel is None:
        panel = load_factor_panel()
    pm = load_price_matrices()
    calendar = pm.calendar
    tr, volume, close, limit_up = pm.tr, pm.volume, pm.close, pm.limit_up
    adv20 = pm.amount.rolling(20, min_periods=10).mean()

    all_dates = sorted(pd.to_datetime(panel["date"].unique()))
    sel_dates = [d for d in all_dates if pd.Timestamp(start) <= d <= pd.Timestamp(end)]

    # Build periods (need next month-end to determine the holding-end execution date)
    date_pos = {d: i for i, d in enumerate(all_dates)}
    periods_meta = []
    for t in sel_dates:
        i = date_pos[t]
        if i + 1 >= len(all_dates):
            continue
        nxt = all_dates[i + 1]
        e = _exec_date(calendar, t)
        e_next = _exec_date(calendar, nxt)
        if e is None or e_next is None:
            continue
        periods_meta.append({"signal_date": t, "exec_date": e, "next_exec_date": e_next})

    if not periods_meta:
        raise ValueError("no valid rebalance periods in range")

    period_rows = []
    holdings_rows = []
    prev_codes: set[str] = set()
    prev_n = 0
    cur_score = None
    prev_value = capital

    # equity pieces
    equity_parts: list[pd.Series] = []

    for idx, meta in enumerate(periods_meta):
        t, e, e_next = meta["signal_date"], meta["exec_date"], meta["next_exec_date"]
        date_df = panel[panel["date"] == t]
        score = composite_scores(date_df, weights, missing=missing)
        score.name = "score"
        meta_info = date_df.set_index("code")[["name", "industry"]]

        # tradability at execution date (next-day close)
        price_e = tr.loc[e]
        price_n = tr.loc[e_next]
        vol_e = volume.loc[e]
        lim = limit_up.loc[e]
        cl = close.loc[e]
        liquidity_ok = True if min_amount <= 0 else (adv20.loc[e] >= min_amount)
        tradable = (
            price_e.notna()
            & price_n.notna()
            & (vol_e.fillna(0) > 0)
            & ~(lim.gt(0) & (cl >= lim - 0.005))
            & liquidity_ok
        )
        scores_ok = score[tradable.reindex(score.index).fillna(False)].dropna()
        scores_ok = scores_ok.sort_values(ascending=False)
        chosen = scores_ok.head(top_n).index.tolist()
        n_hold = len(chosen)

        stocks = chosen
        if n_hold == 0:
            # skip if nothing tradable
            continue
        rets = tr.loc[e_next, stocks] / tr.loc[e, stocks] - 1.0
        gross = float(rets.mean())
        overlap = len(set(prev_codes) & set(chosen))
        base = max(len(prev_codes), n_hold, 1) if prev_codes else 1
        turnover = 1.0 - overlap / base if prev_codes else 1.0
        if prev_codes:
            cost = turnover * (2.0 * cost_bps + stamp_bps) / 1e4
        else:
            cost = turnover * cost_bps / 1e4
        net = (1.0 - cost) * (1.0 + gross) - 1.0
        period_rows.append({
            "signal_date": t,
            "exec_date": e,
            "next_exec_date": e_next,
            "n_holdings": n_hold,
            "turnover": turnover,
            "gross_return": gross,
            "cost": cost,
            "net_return": net,
        })
        # holdings history rows
        for code in chosen:
            holdings_rows.append({
                "signal_date": t,
                "exec_date": e,
                "code": code,
                "name": meta_info["name"].get(code, ""),
                "industry": meta_info["industry"].get(code, ""),
                "score": float(score.get(code, np.nan)),
                "weight": 1.0 / n_hold,
            })

        # equity path from e to e_next (excluding e_next except final handled later)
        i0 = int(calendar.get_loc(e))
        i1 = int(calendar.get_loc(e_next))
        equity_dates = calendar[i0:i1]
        # ratios for equal-weight buy-and-hold basket
        ratios = tr.loc[equity_dates, chosen].div(tr.loc[e, chosen], axis=1).mean(axis=1)
        v_after = prev_value * (1.0 - cost)
        equity_parts.append(v_after * ratios)
        prev_value = v_after * (1.0 + gross)

        prev_codes = set(chosen)
        prev_n = n_hold

    periods = pd.DataFrame(period_rows)
    if periods.empty:
        raise ValueError("backtest produced no periods")
    periods["signal_date"] = pd.to_datetime(periods["signal_date"])
    periods["exec_date"] = pd.to_datetime(periods["exec_date"])
    periods["next_exec_date"] = pd.to_datetime(periods["next_exec_date"])
    holdings_history = pd.DataFrame(holdings_rows)

    # add the final endpoint (next_exec_date of last period); prev_value is already at that date
    end_series = pd.Series([prev_value], index=[pd.Timestamp(periods.iloc[-1]["next_exec_date"])])
    equity = pd.concat(equity_parts + [end_series]).sort_index()
    equity = equity[~equity.index.duplicated(keep="last")]
    equity.name = "strategy"

    # Benchmark: CSI 300 total-return index (H00300), apples-to-apples with the
    # dividend-inclusive strategy total return (TR).
    idx_df = data_store.load_index_tr()
    idx_tr = idx_df.set_index("date")["close"]
    idx = idx_tr.reindex(equity.index).ffill().bfill()
    benchmark = capital * idx / idx.iloc[0]
    benchmark.name = "benchmark"

    # monthly table (based on period net returns)
    bench_ret = [
        float(idx_tr.loc[p["next_exec_date"]] / idx_tr.loc[p["exec_date"]] - 1.0)
        for _, p in periods.iterrows()
    ]
    periods["benchmark_return"] = bench_ret
    periods["excess_return"] = periods["net_return"] - periods["benchmark_return"]
    monthly = periods.set_index("exec_date")[["net_return", "benchmark_return", "excess_return", "turnover", "n_holdings"]].copy()
    monthly.index.name = "date"

    # metrics (from daily equity)
    daily_ret = equity.pct_change().dropna()
    bench_daily = benchmark.pct_change().dropna()
    total_ret, ann_ret = _annualised_from_daily(equity, capital)
    ann_vol = float(daily_ret.std(ddof=1) * np.sqrt(252)) if len(daily_ret) > 1 else np.nan
    sharpe = (ann_ret - risk_free_rate) / ann_vol if ann_vol and ann_vol > 0 else np.nan
    sharpe_rf0 = ann_ret / ann_vol if ann_vol and ann_vol > 0 else np.nan
    drawdown = equity / equity.cummax() - 1.0
    maxdd = float(drawdown.min()) if len(drawdown) else np.nan
    calmar = ann_ret / abs(maxdd) if maxdd and maxdd < 0 else np.nan
    bench_total = float(benchmark.iloc[-1] / capital - 1.0)
    _, bench_ann = _annualised_from_daily(benchmark, capital)
    excess_ann = ann_ret - bench_ann if np.isfinite(ann_ret) and np.isfinite(bench_ann) else np.nan
    alignment = pd.concat([daily_ret, bench_daily], axis=1).dropna()
    if len(alignment) > 2:
        diff = alignment.iloc[:, 0] - alignment.iloc[:, 1]
        tracking_error = float(diff.std(ddof=1) * np.sqrt(252))
        info_ratio = float(diff.mean() * 252 / tracking_error) if tracking_error > 0 else np.nan
    else:
        tracking_error = info_ratio = np.nan
    boot = bootstrap_performance_ci(monthly["net_return"], rf_annual=risk_free_rate)
    metrics = {
        "start": str(equity.index[0].date()),
        "end": str(equity.index[-1].date()),
        "total_return": total_ret,
        "ann_return": ann_ret,
        "ann_vol": ann_vol,
        "sharpe": sharpe,
        "sharpe_rf0": sharpe_rf0,
        "max_drawdown": maxdd,
        "calmar": calmar,
        "bench_total_return": bench_total,
        "bench_ann_return": bench_ann,
        "excess_ann": excess_ann,
        "tracking_error": tracking_error,
        "information_ratio": info_ratio,
        "monthly_win_rate": float((monthly["net_return"] > 0).mean()),
        "monthly_beat_rate": float((monthly["excess_return"] > 0).mean()),
        "avg_turnover": float(periods["turnover"].mean()),
        "avg_holdings": float(periods["n_holdings"].mean()),
        "total_cost_drag": float((1.0 - (1.0 - periods["cost"]).prod())),
        "n_periods": int(len(periods)),
        "ann_ci_low": boot["ann_lo"],
        "ann_ci_high": boot["ann_hi"],
        "sharpe_ci_low": boot["sharpe_lo"],
        "sharpe_ci_high": boot["sharpe_hi"],
        "p_sharpe_le_0": boot["p_sharpe_le_0"],
        "risk_free_rate": float(risk_free_rate),
        "cost_bps": float(cost_bps),
        "stamp_bps": float(stamp_bps),
        "min_amount": float(min_amount),
        "missing_policy": missing,
        "benchmark_index": "H00300.INDX (沪深300全收益)",
    }

    # latest holdings: last signal's stocks, possibly with scores
    latest_signal = periods.iloc[-1]["signal_date"]
    latest = holdings_history[holdings_history["signal_date"] == latest_signal].copy()
    latest = latest.sort_values("score", ascending=False).reset_index(drop=True)

    return BacktestResult(
        preset=preset,
        preset_label=spec["label"],
        weights=weights,
        top_n=top_n,
        equity=equity,
        benchmark=benchmark,
        monthly=monthly,
        periods=periods,
        holdings_history=holdings_history,
        latest_holdings=latest,
        metrics=metrics,
    )


def cost_sensitivity(
    preset: str = "multifactor",
    top_n: Optional[int] = None,
    start: str = "2019-01-31",
    end: str = "2024-12-31",
    costs: tuple[float, ...] = (0.0, 10.0, 20.0, 40.0),
    stamp_bps: float = 5.0,
    min_amount: float = 0.0,
    panel: Optional[pd.DataFrame] = None,
    missing: str = "zero",
) -> pd.DataFrame:
    """Run the same strategy across one-way cost assumptions."""
    if panel is None:
        panel = load_factor_panel()
    rows = []
    for c in costs:
        res = run_backtest(preset=preset, top_n=top_n, start=start, end=end,
                           cost_bps=c, stamp_bps=stamp_bps, panel=panel,
                           min_amount=min_amount, missing=missing)
        m = res.metrics
        rows.append({
            "cost_bps": c,
            "ann_return": m["ann_return"],
            "sharpe": m["sharpe"],
            "excess_ann": m["excess_ann"],
            "max_drawdown": m["max_drawdown"],
            "total_cost_drag": m["total_cost_drag"],
        })
    return pd.DataFrame(rows)
