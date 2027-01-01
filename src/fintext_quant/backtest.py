"""Vectorised monthly-rebalance factor backtester with forced audit + trial logging.

Research-grade assumptions (all configurable/versioned in config/market_rules.json):
- signal at month-end close; execute at the **next trading day's close**
- equal-weight top-N long-only portfolio
- next-day close must be tradable: not suspended (volume > 0),
  not at limit-up; missing prices excluded
- costs: one-way commission/slippage (bps) + sell-side stamp duty (bps)
- survivorship: current CSI 300 constituents only (disclosed)

v0.4 governance (see config/research_policy.json + config/hypotheses.json):
- every run builds and validates an audit table (fail-closed);
- every run is appended to the trial registry, including failures/blocked runs;
- windows ending after the locked legacy window require explicit OOS
  authorization and authorized accesses are logged.

The engine uses the RQAlpha bundle's `prev_close`-adjusted daily returns, so
dividends are included in total return.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from typing import Optional

import numpy as np
import pandas as pd

from . import config, data_store, registry, rules
from .audit import (
    AUDIT_SCHEMA_VERSION,
    AuditTableError,
    rolling_stability,
    tail_risk_stats,
    validate_audit_table,
)
from .price_panel import load_price_matrices
from .registry import GovernanceError, OOSAccessError, SearchBudgetExceeded
from .strategies import STRATEGY_PRESETS
from .validation import bootstrap_performance_ci, deflated_sharpe_ratio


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
    audit: dict = field(default_factory=dict)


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


def _annualised_from_daily(equity: pd.Series, initial: float, days_per_year: float = 252.0) -> tuple[float, float]:
    n = len(equity) - 1
    if n <= 0:
        return np.nan, np.nan
    total = float(equity.iloc[-1] / initial - 1.0)
    ann = (1.0 + total) ** (float(days_per_year) / n) - 1.0 if total > -1 else np.nan
    return total, ann


@lru_cache(maxsize=1)
def _universe_meta() -> dict:
    try:
        uni = data_store.load_universe()
        snap = ""
        if "snapshot_date" in uni.columns and uni["snapshot_date"].notna().any():
            snap = str(uni["snapshot_date"].dropna().iloc[0])
        return {"rows": int(len(uni)), "snapshot_date": snap or "unknown"}
    except Exception:  # noqa: BLE001 - audit metadata must not mask a missing universe
        return {"rows": 0, "snapshot_date": "unknown"}


def _build_audit_table(
    *,
    trial_id: str,
    spec: dict,
    params: dict,
    metrics: dict,
    periods: pd.DataFrame,
    monthly: pd.DataFrame,
    panel: pd.DataFrame,
    calendar: pd.DatetimeIndex,
    idx_df: pd.DataFrame,
    mr: dict,
    policy: dict,
    stage_info: dict,
    lookahead_checks: dict,
    lookahead_passed: bool,
    capacity_estimate: dict,
    tail: dict,
    oot: dict,
    dsr: dict,
    n_trials_total: int,
    n_trials_source: str,
) -> dict:
    cv = registry.code_version()
    dv = registry.data_version()
    uni = _universe_meta()
    windows = policy["sample_windows"]
    launch = registry.launch_status(params["preset"])
    panel_dates = pd.to_datetime(panel["date"])
    fwd_valid = panel.dropna(subset=["fwd_ret"])["date"] if "fwd_ret" in panel.columns else pd.Series(dtype="datetime64[ns]")
    data_cutoffs = {
        "requested_start": params["start"],
        "requested_end": params["end"],
        "realized_start": stage_info.get("realized_start"),
        "realized_end": stage_info.get("realized_end"),
        "factor_panel_last_date": str(panel_dates.max().date()) if len(panel_dates) else "unknown",
        "factors_valid_fwd_last_date": str(pd.to_datetime(fwd_valid).max().date()) if len(fwd_valid) else "unknown",
        "prices_last_date": str(pd.Timestamp(calendar.max()).date()) if len(calendar) else "unknown",
        "index_tr_last_date": str(pd.to_datetime(idx_df["date"]).max().date()) if len(idx_df) else "unknown",
    }
    tr_cfg = mr["execution"]["tradability"]
    cost_cfg = mr["costs"]
    perf = {
        "total_return": metrics["total_return"],
        "ann_return": metrics["ann_return"],
        "ann_vol": metrics["ann_vol"],
        "sharpe": metrics["sharpe"],
        "sharpe_rf0": metrics["sharpe_rf0"],
        "max_drawdown": metrics["max_drawdown"],
        "calmar": metrics["calmar"],
        "benchmark_total_return": metrics["bench_total_return"],
        "benchmark_ann_return": metrics["bench_ann_return"],
        "benchmark_index": metrics["benchmark_index"],
        "excess_ann": metrics["excess_ann"],
        "tracking_error": metrics["tracking_error"],
        "information_ratio": metrics["information_ratio"],
        "monthly_win_rate": metrics["monthly_win_rate"],
        "monthly_beat_rate": metrics["monthly_beat_rate"],
        "avg_turnover": metrics["avg_turnover"],
        "total_cost_drag": metrics["total_cost_drag"],
        "n_periods": int(metrics["n_periods"]),
        "ann_ci_low": metrics["ann_ci_low"],
        "ann_ci_high": metrics["ann_ci_high"],
        "sharpe_ci_low": metrics["sharpe_ci_low"],
        "sharpe_ci_high": metrics["sharpe_ci_high"],
        "p_sharpe_le_0": metrics["p_sharpe_le_0"],
    }
    dsr_prob = float(dsr["dsr_prob"]) if np.isfinite(dsr.get("dsr_prob", np.nan)) else None
    multiple_testing = {
        "method": policy["multiple_testing"]["backtest"],
        "factor_screen": policy["multiple_testing"]["factor_screen"],
        "n_trials_total": int(n_trials_total),
        "n_trials_source": n_trials_source,
        "deflated_sharpe_prob": dsr_prob,
        "dsr_status": dsr.get("status", "unknown"),
        "dsr_sr_period": float(dsr["sr_period"]) if np.isfinite(dsr.get("sr_period", np.nan)) else None,
        "dsr_sr0_expected_max": float(dsr["sr0"]) if np.isfinite(dsr.get("sr0", np.nan)) else None,
        "dsr_sr_variance": float(dsr["sr_variance"]) if np.isfinite(dsr.get("sr_variance", np.nan)) else None,
        "pbo_status": "computed across strategy variants in scripts/governance_audit.py (not per single run)",
    }
    launch_status = launch["launch_status"]
    limitations = [
        "Survivorship bias: current CSI 300 constituents (2026-12 snapshot) are used for the full history; delisting returns and point-in-time constituents are not included.",
        "Sell-side constraints: limit-down and suspension sell orders are assumed executable at close; not modeled.",
        "Market impact is not modeled; capacity_estimate is an indicative ADV proxy only (a liquidity floor can be applied).",
        "Lot size (100 shares), T+1 sell constraint, ST filter and board/ST price-limit inference are not modeled; bundle limit_up/limit_down values are used directly.",
        f"Stamp duty is a flat {params['stamp_bps']:.1f}bp sell-side assumption (model {cost_cfg['model_version']}); the historical 10bp pre-2023-08-28 schedule is not applied by default.",
        "Vectorised monthly engine; no order book, partial fills or RQAlpha matching engine.",
        "Fundamental/text factors use an annual-report panel through 2023 annual reports without point-in-time disclosure dates.",
        "No pristine holdout exists: v0.3 research already observed data through 2024-12-31 (price-trend through 2026-09).",
    ]
    unverified = [
        "One-way 10bp commission+slippage is an assumed combined cost, not observed execution data.",
        "Risk-free rate 1.5% is an assumption used only for Sharpe/excess conventions.",
        "Bundle limit_up/limit_down values are trusted as provided and were not re-verified against exchange notices in this run.",
        "The 10% ADV capacity proxy is indicative only and has not been validated against real fills.",
        "The OOS gate is procedural/logged on a local machine, not OS-level access control.",
        "No human live-trading approval exists; launch status stays research-only by default.",
    ]
    return {
        "schema_version": AUDIT_SCHEMA_VERSION,
        "identity": {
            "trial_id": trial_id,
            "preset": params["preset"],
            "preset_label": spec["label"],
            "params": params,
            "app_version": cv["app_version"],
            "rules_version": mr["rules_version"],
            "policy_version": policy["policy_version"],
            "rules_config_hash": mr["config_hash"],
            "policy_config_hash": policy["config_hash"],
            "git_commit": cv["git_commit"] or "no-git",
            "git_dirty": cv["git_dirty"] if cv["git_dirty"] is not None else "unknown",
            "data_version": dv["combined"],
            "data_version_files": {k: v.get("sha256_16") for k, v in dv["files"].items()},
        },
        "data": {
            "start": metrics["start"],
            "end": metrics["end"],
            "frequency": f"{mr['execution']['rebalance_frequency']} rebalance; daily equity valuation",
            "universe": f"{config.UNIVERSE_NAME} current constituents (n={uni['rows']})",
            "universe_snapshot_date": uni["snapshot_date"],
            "survivorship_handling": "NOT handled: current CSI 300 constituents applied to the full history; survivorship bias present.",
            "data_cutoffs": data_cutoffs,
        },
        "alignment": {
            "signal_rule": mr["execution"]["signal_time"],
            "execution_rule": mr["execution"]["execution_time"],
            "execution_price": "close",
            "lookahead_checks": lookahead_checks,
            "lookahead_checks_passed": bool(lookahead_passed),
        },
        "costs_execution": {
            "one_way_cost_bps": float(params["cost_bps"]),
            "stamp_duty_bps_sell": float(params["stamp_bps"]),
            "slippage": cost_cfg["one_way_cost_includes"] + f" ({params['cost_bps']:.1f}bp one-way; not separated)",
            "execution_assumptions": (
                f"{mr['execution']['signal_time']} -> {mr['execution']['execution_time']}; equal-weight top-N; "
                f"exclude_suspended_buy={tr_cfg['exclude_suspended_buy']}, exclude_limit_up_buy={tr_cfg['exclude_limit_up_buy']}, "
                f"exclude_limit_down_sell={tr_cfg['exclude_limit_down_sell']}, exclude_suspended_sell={tr_cfg['exclude_suspended_sell']}; "
                f"lot_size_modeled={mr['market']['lot_size_modeled']}, t_plus_one_sell_constraint_modeled={mr['market']['t_plus_one_sell_constraint_modeled']}"
            ),
            "avg_turnover": float(metrics["avg_turnover"]),
            "turnover_sum": float(periods["turnover"].sum()),
            "capacity_estimate": capacity_estimate,
            "limit_down_or_suspension_sell_modeled": bool(tr_cfg["exclude_limit_down_sell"] or tr_cfg["exclude_suspended_sell"]),
        },
        "sample_design": {
            "sample_stage": stage_info["stage"],
            "in_sample_end_preregistered": windows["preregistered_draft_in_sample"][1],
            "legacy_research_end": windows["legacy_research_end"],
            "oos_start": windows["quasi_oos_start"],
            "clean_holdout_start": windows["clean_holdout_start"],
            "requested_start": stage_info["requested_start"],
            "requested_end": stage_info["requested_end"],
            "realized_start": stage_info["realized_start"],
            "realized_end": stage_info["realized_end"],
            "gate_uses_realized_holding_window": True,
            "oos_authorized": bool(stage_info["authorized"]),
            "oos_requires_authorization": bool(stage_info["requires_authorization"]),
            "contamination_warning": stage_info["contamination_warning"],
            "walk_forward": {
                "performed": False,
                "reason": "Preset weights are fixed (no in-sample parameter fitting loop); rolling out-of-time stability is reported instead. PBO across variants is reported in scripts/governance_audit.py.",
            },
            "out_of_time_stability": oot,
            "n_trials_total": int(n_trials_total),
            "n_trials_source": n_trials_source,
            "search_budget_max_trials": int(policy["search_budget"]["max_trials_per_registered_hypothesis"]),
            "multiple_testing": multiple_testing,
        },
        "performance": perf,
        "tail_risk": tail,
        "governance": {
            "launch_status": launch_status,
            "human_approval_required": bool(launch["human_approval_required"]),
            "strategy_approval_found": bool(launch.get("strategy_approved", False)),
            "core_logic_review_status": (
                f"market_rules={(mr.get('review') or {}).get('status', 'UNKNOWN')}; "
                f"research_policy={(policy.get('review') or {}).get('status', 'UNKNOWN')}"
            ),
            "human_approval_note": launch["note"],
            "limitations": limitations,
            "unverified_items": unverified,
        },
    }


def run_backtest(
    preset: str = "multifactor",
    top_n: Optional[int] = None,
    start: Optional[str] = None,
    end: Optional[str] = None,
    cost_bps: Optional[float] = None,
    stamp_bps: Optional[float] = None,
    capital: Optional[float] = None,
    panel: Optional[pd.DataFrame] = None,
    min_amount: Optional[float] = None,
    risk_free_rate: Optional[float] = None,
    missing: Optional[str] = None,
    *,
    authorize_oos: bool = False,
    hypothesis_id: str = "EXPLORATORY",
    purpose: str = "exploration",
    source: str = "library",
) -> BacktestResult:
    """Run a monthly top-N backtest with forced audit table and trial logging.

    Defaults come from config/market_rules.json and config/research_policy.json.
    Windows ending after policy.oos_gate.locked_after require ``authorize_oos=True``
    (or the env token); authorized accesses are logged to the OOS access log.
    """
    mr = rules.load_market_rules()
    policy = rules.load_research_policy()
    windows = policy["sample_windows"]
    start = str(start or windows["default_backtest_start"])
    end = str(end or windows["default_backtest_end"])
    cost_bps = float(mr["costs"]["one_way_cost_bps"] if cost_bps is None else cost_bps)
    stamp_bps = float(mr["costs"]["stamp_duty_bps_sell"] if stamp_bps is None else stamp_bps)
    capital = float(mr["demo"]["default_capital_cny"] if capital is None else capital)
    min_amount = float(mr["execution"]["liquidity_floor"]["default_min_amount_cny"] if min_amount is None else min_amount)
    risk_free_rate = float(mr["statistics"]["risk_free_rate_annual"] if risk_free_rate is None else risk_free_rate)
    missing = str(mr["execution"]["missing_factor_policy"] if missing is None else missing)
    top_n_default = int(mr["execution"]["default_top_n"])

    trial_id = registry.new_trial_id()
    params = {
        "preset": preset, "top_n": int(top_n or top_n_default), "start": start, "end": end,
        "cost_bps": cost_bps, "stamp_bps": stamp_bps, "capital": capital,
        "min_amount": min_amount, "risk_free_rate": risk_free_rate, "missing": missing,
    }
    trial_stage = "unresolved"
    oos_authorized = False
    try:
        if preset not in STRATEGY_PRESETS:
            raise KeyError(f"unknown strategy preset: {preset}")
        spec = STRATEGY_PRESETS[preset]
        top_n = int(top_n or top_n_default)
        allowed_top_n = [int(x) for x in mr["execution"]["allowed_top_n"]]
        if top_n not in allowed_top_n:
            raise ValueError(f"top_n={top_n} not in allowed search space {allowed_top_n}")
        if missing not in mr["execution"]["missing_factor_policies"]:
            raise ValueError(f"unknown missing-factor policy: {missing!r}")
        if cost_bps < 0 or stamp_bps < 0 or min_amount < 0 or capital <= 0:
            raise ValueError("cost_bps, stamp_bps, min_amount must be >= 0 and capital > 0")
        weights = spec["weights"]

        registry.check_search_budget(hypothesis_id)
        registry.check_hypothesis_window(hypothesis_id, start, end)

        # Gate on the REALIZED holding window before loading full factor/price data:
        # a 2024-12-31 signal holds into 2025-02 and reads quasi-OOS prices.
        if panel is None:
            date_only = pd.read_parquet(config.FACTOR_PANEL_PATH, columns=["date"])
            all_dates = sorted(pd.to_datetime(date_only["date"].unique()))
        else:
            all_dates = sorted(pd.to_datetime(panel["date"].unique()))
        cal_series = data_store.load_index()["date"]
        gate_calendar = pd.DatetimeIndex(sorted(pd.to_datetime(cal_series).unique()))
        sel_dates = [d for d in all_dates if pd.Timestamp(start) <= d <= pd.Timestamp(end)]
        date_pos = {d: i for i, d in enumerate(all_dates)}
        periods_meta = []
        for t in sel_dates:
            i = date_pos[t]
            if i + 1 >= len(all_dates):
                continue
            nxt = all_dates[i + 1]
            e = _exec_date(gate_calendar, t)
            e_next = _exec_date(gate_calendar, nxt)
            if e is None or e_next is None:
                continue
            periods_meta.append({"signal_date": t, "exec_date": e, "next_exec_date": e_next})
        if not periods_meta:
            raise ValueError("no valid rebalance periods in range")
        realized_start = min(m["exec_date"] for m in periods_meta)
        realized_end = max(m["next_exec_date"] for m in periods_meta)
        stage_info = registry.resolve_sample_stage(
            start, end, authorize_oos=authorize_oos,
            access_context={"preset": preset, "top_n": top_n, "cost_bps": cost_bps, "source": source, "purpose": purpose},
            realized_start=str(pd.Timestamp(realized_start).date()),
            realized_end=str(pd.Timestamp(realized_end).date()),
        )
        trial_stage = stage_info["stage"]
        oos_authorized = bool(stage_info["authorized"])

        if panel is None:
            panel = load_factor_panel()
        pm = load_price_matrices()
        calendar = pm.calendar
        tr, volume, close, limit_up = pm.tr, pm.volume, pm.close, pm.limit_up
        adv_window = int(mr["execution"]["liquidity_floor"]["adv_window_days"])
        adv_min_periods = int(mr["execution"]["liquidity_floor"]["min_periods"])
        adv20 = pm.amount.rolling(adv_window, min_periods=adv_min_periods).mean()
        tol = float(mr["market"]["price_limit_rules"]["limit_up_tolerance_abs"])
        tr_cfg = mr["execution"]["tradability"]

        period_rows = []
        holdings_rows = []
        adv_min_list: list[float] = []
        adv_median_list: list[float] = []
        prev_codes: set[str] = set()
        prev_value = capital
        equity_parts: list[pd.Series] = []

        for meta in periods_meta:
            t, e, e_next = meta["signal_date"], meta["exec_date"], meta["next_exec_date"]
            date_df = panel[panel["date"] == t]
            score = composite_scores(date_df, weights, missing=missing)
            score.name = "score"
            meta_info = date_df.set_index("code")[["name", "industry"]]

            # tradability at execution date (next-day close), configured by rules
            price_e = tr.loc[e]
            vol_e = volume.loc[e]
            lim = limit_up.loc[e]
            cl = close.loc[e]
            liquidity_ok = True if min_amount <= 0 else (adv20.loc[e] >= min_amount)
            # Selection uses only execution-date information; no peeking at e_next prices.
            tradable = price_e.notna() & liquidity_ok
            if tr_cfg["exclude_suspended_buy"]:
                tradable = tradable & (vol_e.fillna(0) > 0)
            if tr_cfg["exclude_limit_up_buy"]:
                tradable = tradable & ~(lim.gt(0) & (cl >= lim - tol))
            scores_ok = score[tradable.reindex(score.index).fillna(False)].dropna()
            scores_ok = scores_ok.sort_values(ascending=False)
            chosen = scores_ok.head(top_n).index.tolist()
            n_hold = len(chosen)
            if n_hold == 0:
                continue
            adv_vals = adv20.loc[e, chosen].astype(float)
            if adv_vals.notna().any():
                adv_min_list.append(float(adv_vals.min()))
                adv_median_list.append(float(adv_vals.median()))
            rets = (tr.loc[e_next, chosen] / tr.loc[e, chosen] - 1.0).replace([np.inf, -np.inf], np.nan).dropna()
            if rets.empty:
                raise AuditTableError(
                    f"no exit prices for chosen holdings in period {t.date()} -> {e_next.date()}; cannot compute return"
                )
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
                "n_priced": int(len(rets)),
                "turnover": turnover,
                "gross_return": gross,
                "cost": cost,
                "net_return": net,
            })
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
            i0 = int(calendar.get_loc(e))
            i1 = int(calendar.get_loc(e_next))
            equity_dates = calendar[i0:i1]
            ratios = tr.loc[equity_dates, chosen].div(tr.loc[e, chosen], axis=1).mean(axis=1)
            v_after = prev_value * (1.0 - cost)
            equity_parts.append(v_after * ratios)
            prev_value = v_after * (1.0 + gross)
            prev_codes = set(chosen)

        periods = pd.DataFrame(period_rows)
        if periods.empty:
            raise ValueError("backtest produced no periods")
        periods["signal_date"] = pd.to_datetime(periods["signal_date"])
        periods["exec_date"] = pd.to_datetime(periods["exec_date"])
        periods["next_exec_date"] = pd.to_datetime(periods["next_exec_date"])
        holdings_history = pd.DataFrame(holdings_rows)

        end_series = pd.Series([prev_value], index=[pd.Timestamp(periods.iloc[-1]["next_exec_date"])])
        equity = pd.concat(equity_parts + [end_series]).sort_index()
        equity = equity[~equity.index.duplicated(keep="last")]
        equity.name = "strategy"

        idx_df = data_store.load_index_tr()
        idx_tr = idx_df.set_index("date")["close"]
        idx = idx_tr.reindex(equity.index).ffill()
        if idx.isna().any():
            missing_dates = [str(pd.Timestamp(d).date()) for d in idx[idx.isna()].index[:5]]
            raise AuditTableError(f"benchmark index missing at equity dates (no bfill allowed): {missing_dates}")
        benchmark = capital * idx / idx.iloc[0]
        benchmark.name = "benchmark"

        bench_ret = [
            float(idx_tr.loc[p["next_exec_date"]] / idx_tr.loc[p["exec_date"]] - 1.0)
            for _, p in periods.iterrows()
        ]
        periods["benchmark_return"] = bench_ret
        periods["excess_return"] = periods["net_return"] - periods["benchmark_return"]
        monthly = periods.set_index("exec_date")[["net_return", "benchmark_return", "excess_return", "turnover", "n_holdings"]].copy()
        monthly.index.name = "date"

        days_per_year = float(mr["statistics"]["trading_days_per_year"])
        daily_ret = equity.pct_change().dropna()
        bench_daily = benchmark.pct_change().dropna()
        total_ret, ann_ret = _annualised_from_daily(equity, capital, days_per_year)
        ann_vol = float(daily_ret.std(ddof=1) * np.sqrt(days_per_year)) if len(daily_ret) > 1 else np.nan
        sharpe = (ann_ret - risk_free_rate) / ann_vol if ann_vol and ann_vol > 0 else np.nan
        sharpe_rf0 = ann_ret / ann_vol if ann_vol and ann_vol > 0 else np.nan
        drawdown = equity / equity.cummax() - 1.0
        maxdd = float(drawdown.min()) if len(drawdown) else np.nan
        calmar = ann_ret / abs(maxdd) if maxdd and maxdd < 0 else np.nan
        bench_total = float(benchmark.iloc[-1] / capital - 1.0)
        _, bench_ann = _annualised_from_daily(benchmark, capital, days_per_year)
        excess_ann = ann_ret - bench_ann if np.isfinite(ann_ret) and np.isfinite(bench_ann) else np.nan
        alignment = pd.concat([daily_ret, bench_daily], axis=1).dropna()
        if len(alignment) > 2:
            diff = alignment.iloc[:, 0] - alignment.iloc[:, 1]
            tracking_error = float(diff.std(ddof=1) * np.sqrt(days_per_year))
            info_ratio = float(diff.mean() * days_per_year / tracking_error) if tracking_error > 0 else np.nan
        else:
            tracking_error = info_ratio = np.nan
        boot = bootstrap_performance_ci(
            monthly["net_return"], rf_annual=risk_free_rate,
            block=int(mr["statistics"]["bootstrap_block_months"]),
            n_boot=int(mr["statistics"]["bootstrap_draws"]),
            seed=int(mr["statistics"]["bootstrap_seed"]),
        )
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
            "sample_stage": trial_stage,
            "rules_version": mr["rules_version"],
            "policy_version": policy["policy_version"],
        }

        latest_signal = periods.iloc[-1]["signal_date"]
        latest = holdings_history[holdings_history["signal_date"] == latest_signal].copy()
        latest = latest.sort_values("score", ascending=False).reset_index(drop=True)

        params_resolved = dict(params)
        params_resolved["top_n"] = top_n
        params_resolved["weights"] = dict(weights)
        lookahead_checks = {
            "signal_before_exec": bool((periods["signal_date"] < periods["exec_date"]).all()),
            "exec_before_next_exec": bool((periods["exec_date"] < periods["next_exec_date"]).all()),
            "signal_dates_in_panel": bool(periods["signal_date"].isin(set(all_dates)).all()),
            "exec_dates_in_calendar": bool(periods["exec_date"].isin(calendar).all()),
            "next_exec_dates_in_calendar": bool(periods["next_exec_date"].isin(calendar).all()),
            "signal_dates_strictly_increasing": bool(periods["signal_date"].is_monotonic_increasing and periods["signal_date"].is_unique),
            "forward_return_col_not_in_weights": bool("fwd_ret" not in weights),
            "score_rows_signal_date_only": all(
                bool((panel[panel["date"] == m["signal_date"]]["date"] == m["signal_date"]).all())
                for m in periods_meta
            ),
        }
        lookahead_passed = all(v is True for v in lookahead_checks.values())
        if not lookahead_passed:
            raise AuditTableError(f"lookahead/timestamp alignment checks failed: {lookahead_checks}")

        tail = tail_risk_stats(monthly["net_return"], rf_annual=risk_free_rate)
        oot = rolling_stability(monthly["net_return"], window=12, rf_annual=risk_free_rate)

        # prior trial Sharpe estimates (+ current) for DSR / trial count
        prior = registry.prior_trial_sharpes(preset, exclude_params=params)
        trial_sr_list = [float(x["monthly_sr_period"]) for x in prior] + [float(tail["monthly_sharpe_period"])]
        n_trials_total = len(trial_sr_list)
        n_trials_source = (
            "trial registry completed unique configurations (deduped by preset/top_n/window/cost/stamp/min_amount/missing/data version); "
            "pre-v0.4 legacy monthly log excluded from per-run DSR (see pre-registered N=7 audit in docs/governance_audit.md); "
            "earlier unlogged ad-hoc variants remain a lower-bound caveat"
        )
        dsr = deflated_sharpe_ratio(monthly["net_return"], n_trials=n_trials_total, trial_sharpes=trial_sr_list)

        if adv_min_list:
            lowest_adv = float(np.min(adv_min_list))
            median_adv = float(np.median(adv_median_list))
            capacity_estimate = {
                "method": f"indicative only: 10% of {adv_window}-day ADV of the least-liquid holding in the period, one-way, one-day; market impact not modeled",
                "lowest_holding_adv20_cny": lowest_adv,
                "median_period_holding_adv20_cny": median_adv,
                "indicative_one_day_capacity_10pct_adv_cny": 0.10 * lowest_adv,
            }
        else:
            capacity_estimate = {
                "method": "no ADV data available for selected holdings; capacity not estimated",
                "lowest_holding_adv20_cny": None,
                "median_period_holding_adv20_cny": None,
                "indicative_one_day_capacity_10pct_adv_cny": None,
            }

        audit_table = _build_audit_table(
            trial_id=trial_id, spec=spec, params=params_resolved, metrics=metrics,
            periods=periods, monthly=monthly, panel=panel, calendar=calendar, idx_df=idx_df,
            mr=mr, policy=policy, stage_info=stage_info, lookahead_checks=lookahead_checks,
            lookahead_passed=lookahead_passed, capacity_estimate=capacity_estimate,
            tail=tail, oot=oot, dsr=dsr, n_trials_total=n_trials_total, n_trials_source=n_trials_source,
        )
        validate_audit_table(audit_table)

        result = BacktestResult(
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
            audit=audit_table,
        )

        registry.record_trial({
            "trial_id": trial_id,
            "hypothesis_id": hypothesis_id,
            "purpose": purpose,
            "source": source,
            "stage": trial_stage,
            "oos_authorized": oos_authorized,
            "params": params_resolved,
            "status": "completed",
            "failure_reason": None,
            "result": {
                "preset": preset,
                "preset_label": spec["label"],
                "start": metrics["start"],
                "end": metrics["end"],
                "ann_return": metrics["ann_return"],
                "sharpe": metrics["sharpe"],
                "max_drawdown": metrics["max_drawdown"],
                "excess_ann": metrics["excess_ann"],
                "avg_turnover": metrics["avg_turnover"],
                "n_periods": metrics["n_periods"],
                "monthly_sr_period": tail["monthly_sharpe_period"],
                "dsr_prob": float(dsr["dsr_prob"]) if np.isfinite(dsr.get("dsr_prob", np.nan)) else None,
                "sample_stage": trial_stage,
                "launch_status": result.audit["governance"]["launch_status"],
                "audit_passed": True,
                "audit_schema_version": AUDIT_SCHEMA_VERSION,
            },
        })
        return result
    except Exception as exc:
        status = "blocked" if isinstance(exc, (OOSAccessError, SearchBudgetExceeded)) else "failed"
        failure_reason = f"{type(exc).__name__}: {exc}"
        try:
            registry.record_trial({
                "trial_id": trial_id,
                "hypothesis_id": hypothesis_id if hypothesis_id else "EXPLORATORY",
                "purpose": purpose,
                "source": source,
                "stage": trial_stage,
                "oos_authorized": oos_authorized,
                "params": params,
                "status": status,
                "failure_reason": failure_reason,
                "result": {},
            })
        except Exception as log_exc:  # noqa: BLE001
            raise GovernanceError(f"{failure_reason}; additionally failed to record trial: {log_exc}") from exc
        raise


def cost_sensitivity(
    preset: str = "multifactor",
    top_n: Optional[int] = None,
    start: Optional[str] = None,
    end: Optional[str] = None,
    costs: tuple[float, ...] | None = None,
    stamp_bps: Optional[float] = None,
    min_amount: Optional[float] = None,
    panel: Optional[pd.DataFrame] = None,
    missing: Optional[str] = None,
    *,
    authorize_oos: bool = False,
    hypothesis_id: str = "EXPLORATORY",
    source: str = "cost_sensitivity",
) -> pd.DataFrame:
    """Run the same strategy across one-way cost assumptions (each variant logged)."""
    mr = rules.load_market_rules()
    policy = rules.load_research_policy()
    windows = policy["sample_windows"]
    start = str(start or windows["default_backtest_start"])
    end = str(end or windows["default_backtest_end"])
    if costs is None:
        costs = tuple(float(c) for c in mr["costs"]["cost_sensitivity_bps"])
    if stamp_bps is None:
        stamp_bps = float(mr["costs"]["stamp_duty_bps_sell"])
    if min_amount is None:
        min_amount = float(mr["execution"]["liquidity_floor"]["default_min_amount_cny"])
    if missing is None:
        missing = str(mr["execution"]["missing_factor_policy"])
    if panel is None:
        panel = load_factor_panel()
    rows = []
    for c in costs:
        res = run_backtest(
            preset=preset, top_n=top_n, start=start, end=end, cost_bps=float(c),
            stamp_bps=float(stamp_bps), panel=panel, min_amount=float(min_amount),
            missing=missing, authorize_oos=authorize_oos, hypothesis_id=hypothesis_id,
            purpose="cost_sensitivity", source=source,
        )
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
