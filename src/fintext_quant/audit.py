"""Forced backtest audit table: builder helpers, validation and flattening.

Hard gate G1 (v0.4): every backtest result carries an audit table; missing or
invalid required fields raise ``AuditTableError`` before the result is returned.
Required fields mirror the project's quantitative rulebook:
data window/frequency/universe/survivorship, timestamp alignment & lookahead
checks, costs/slippage/execution/turnover/capacity, IS/OOS & walk-forward,
trial count & multiple-testing correction, drawdown/Sharpe/return distribution
and tail risk, plus governance/version/limitations metadata.
"""
from __future__ import annotations

import json
from typing import Any

import numpy as np
import pandas as pd


class AuditTableError(RuntimeError):
    """Raised when a backtest audit table is missing required fields or invalid."""


AUDIT_SCHEMA_VERSION = "1.0.0"

# (group, key) paths that MUST exist in every audit dict.
REQUIRED_AUDIT_PATHS: list[tuple[str, str]] = [
    # identity / reproducibility
    ("identity", "preset"),
    ("identity", "params"),
    ("identity", "app_version"),
    ("identity", "rules_version"),
    ("identity", "policy_version"),
    ("identity", "rules_config_hash"),
    ("identity", "policy_config_hash"),
    ("identity", "git_commit"),
    ("identity", "git_dirty"),
    ("identity", "data_version"),
    # data
    ("data", "start"),
    ("data", "end"),
    ("data", "frequency"),
    ("data", "universe"),
    ("data", "universe_snapshot_date"),
    ("data", "survivorship_handling"),
    ("data", "data_cutoffs"),
    # alignment / lookahead
    ("alignment", "signal_rule"),
    ("alignment", "execution_rule"),
    ("alignment", "execution_price"),
    ("alignment", "lookahead_checks"),
    ("alignment", "lookahead_checks_passed"),
    # costs / execution
    ("costs_execution", "one_way_cost_bps"),
    ("costs_execution", "stamp_duty_bps_sell"),
    ("costs_execution", "slippage"),
    ("costs_execution", "execution_assumptions"),
    ("costs_execution", "avg_turnover"),
    ("costs_execution", "turnover_sum"),
    ("costs_execution", "capacity_estimate"),
    ("costs_execution", "limit_down_or_suspension_sell_modeled"),
    # sample design / multiple testing
    ("sample_design", "sample_stage"),
    ("sample_design", "in_sample_end_preregistered"),
    ("sample_design", "oos_start"),
    ("sample_design", "requested_start"),
    ("sample_design", "requested_end"),
    ("sample_design", "realized_start"),
    ("sample_design", "realized_end"),
    ("sample_design", "oos_authorized"),
    ("sample_design", "contamination_warning"),
    ("sample_design", "walk_forward"),
    ("sample_design", "n_trials_total"),
    ("sample_design", "search_budget_max_trials"),
    ("sample_design", "multiple_testing"),
    # performance
    ("performance", "total_return"),
    ("performance", "ann_return"),
    ("performance", "ann_vol"),
    ("performance", "sharpe"),
    ("performance", "sharpe_rf0"),
    ("performance", "max_drawdown"),
    ("performance", "calmar"),
    ("performance", "benchmark_total_return"),
    ("performance", "benchmark_ann_return"),
    ("performance", "excess_ann"),
    ("performance", "tracking_error"),
    ("performance", "information_ratio"),
    ("performance", "monthly_win_rate"),
    ("performance", "monthly_beat_rate"),
    ("performance", "n_periods"),
    # tail risk / distribution
    ("tail_risk", "monthly_skew"),
    ("tail_risk", "monthly_excess_kurtosis"),
    ("tail_risk", "monthly_worst"),
    ("tail_risk", "monthly_best"),
    ("tail_risk", "monthly_var_95"),
    ("tail_risk", "monthly_cvar_95"),
    ("tail_risk", "downside_deviation_ann"),
    ("tail_risk", "sortino"),
    ("tail_risk", "monthly_sharpe_period"),
    # governance
    ("governance", "launch_status"),
    ("governance", "human_approval_required"),
    ("governance", "core_logic_review_status"),
    ("governance", "limitations"),
    ("governance", "unverified_items"),
]

# Values that must be finite numbers (short-window CI/tracking-error fields are
# required keys but allowed to be NaN when the sample is too short).
FINITE_NUMERIC_PATHS: list[tuple[str, str]] = [
    ("performance", "total_return"),
    ("performance", "ann_return"),
    ("performance", "ann_vol"),
    ("performance", "sharpe"),
    ("performance", "sharpe_rf0"),
    ("performance", "max_drawdown"),
    ("performance", "benchmark_total_return"),
    ("performance", "benchmark_ann_return"),
    ("performance", "excess_ann"),
    ("performance", "monthly_win_rate"),
    ("performance", "monthly_beat_rate"),
    ("tail_risk", "monthly_skew"),
    ("tail_risk", "monthly_excess_kurtosis"),
    ("tail_risk", "monthly_worst"),
    ("tail_risk", "monthly_best"),
    ("tail_risk", "monthly_var_95"),
    ("tail_risk", "monthly_cvar_95"),
    ("tail_risk", "downside_deviation_ann"),
    ("tail_risk", "sortino"),
    ("tail_risk", "monthly_sharpe_period"),
]

NON_EMPTY_PATHS: list[tuple[str, str]] = [
    ("identity", "preset"),
    ("identity", "rules_version"),
    ("identity", "policy_version"),
    ("identity", "data_version"),
    ("identity", "app_version"),
    ("identity", "rules_config_hash"),
    ("identity", "policy_config_hash"),
    ("data", "start"),
    ("data", "end"),
    ("data", "frequency"),
    ("data", "universe"),
    ("data", "survivorship_handling"),
    ("alignment", "signal_rule"),
    ("alignment", "execution_rule"),
    ("alignment", "execution_price"),
    ("costs_execution", "execution_assumptions"),
    ("costs_execution", "capacity_estimate"),
    ("sample_design", "sample_stage"),
    ("sample_design", "in_sample_end_preregistered"),
    ("sample_design", "oos_start"),
    ("sample_design", "contamination_warning"),
    ("sample_design", "realized_start"),
    ("sample_design", "realized_end"),
    ("governance", "launch_status"),
    ("governance", "core_logic_review_status"),
]


def _get_path(audit: dict, path: tuple[str, str]) -> Any:
    group, key = path
    if group not in audit or not isinstance(audit[group], dict) or key not in audit[group]:
        raise KeyError(f"{group}.{key}")
    return audit[group][key]


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (list, dict, tuple)):
        return len(value) == 0
    return False


def validate_audit_table(audit: dict) -> None:
    """Assert the audit table is complete; raise AuditTableError listing problems."""
    if not isinstance(audit, dict):
        raise AuditTableError("audit table must be a dict")
    problems: list[str] = []

    for path in REQUIRED_AUDIT_PATHS:
        try:
            value = _get_path(audit, path)
        except KeyError as exc:
            problems.append(f"missing {exc.args[0]}")
            continue
        if _is_blank(value) and path not in {("costs_execution", "limit_down_or_suspension_sell_modeled")}:
            problems.append(f"blank {path[0]}.{path[1]}")

    for path in NON_EMPTY_PATHS:
        try:
            value = _get_path(audit, path)
        except KeyError:
            continue  # already reported above
        if _is_blank(value):
            problems.append(f"empty {path[0]}.{path[1]}")

    for path in FINITE_NUMERIC_PATHS:
        try:
            value = _get_path(audit, path)
        except KeyError:
            continue
        try:
            ok = bool(np.isfinite(float(value)))
        except (TypeError, ValueError):
            ok = False
        if not ok:
            problems.append(f"non-finite {path[0]}.{path[1]}={value!r}")

    try:
        if _get_path(audit, ("alignment", "lookahead_checks_passed")) is not True:
            problems.append("alignment.lookahead_checks_passed must be True")
    except KeyError:
        pass

    for group in ("limitations", "unverified_items"):
        try:
            val = _get_path(audit, ("governance", group))
        except KeyError:
            continue  # already reported above
        if not isinstance(val, list) or not val:
            problems.append(f"governance.{group} must be a non-empty list (got {val!r})")

    try:
        n_trials = int(_get_path(audit, ("sample_design", "n_trials_total")))
        if n_trials < 1:
            problems.append("sample_design.n_trials_total must be >= 1")
    except (KeyError, TypeError, ValueError):
        pass

    if problems:
        raise AuditTableError("backtest audit table failed validation: " + "; ".join(problems))


def tail_risk_stats(monthly_returns: pd.Series, rf_annual: float = 0.015) -> dict:
    """Return distribution & tail-risk stats from monthly net returns."""
    s = pd.Series(monthly_returns, dtype=float).replace([np.inf, -np.inf], np.nan).dropna()
    if len(s) < 2:
        raise AuditTableError(f"need at least 2 monthly returns for tail-risk stats, got {len(s)}")
    rf_m = (1.0 + rf_annual) ** (1.0 / 12.0) - 1.0
    excess = s - rf_m
    sd = float(excess.std(ddof=1))
    sr_period = float(excess.mean() / sd) if sd > 0 else float("nan")
    downside = np.minimum(excess.to_numpy(), 0.0)
    downside_dev_ann = float(np.sqrt(np.mean(downside ** 2)) * np.sqrt(12.0))
    mean_excess_ann = float(excess.mean() * 12.0)
    sortino = mean_excess_ann / downside_dev_ann if downside_dev_ann > 0 else float("nan")
    var_95 = float(np.quantile(s.to_numpy(), 0.05))
    tail = s[s <= var_95]
    cvar_95 = float(tail.mean()) if len(tail) else var_95
    return {
        "monthly_skew": float(s.skew()),
        "monthly_excess_kurtosis": float(s.kurt()),
        "monthly_worst": float(s.min()),
        "monthly_best": float(s.max()),
        "monthly_var_95": var_95,
        "monthly_cvar_95": cvar_95,
        "downside_deviation_ann": downside_dev_ann,
        "sortino": float(sortino) if np.isfinite(sortino) else float("nan"),
        "monthly_sharpe_period": sr_period,
    }


def rolling_stability(monthly_returns: pd.Series, window: int = 12, rf_annual: float = 0.015) -> dict:
    """Out-of-time stability: rolling-window annualised return and Sharpe summaries."""
    s = pd.Series(monthly_returns, dtype=float).replace([np.inf, -np.inf], np.nan).dropna()
    if len(s) < window or window < 2:
        return {
            "window_months": int(window), "n_windows": 0,
            "ann_return_min": None, "ann_return_median": None, "ann_return_max": None,
            "sharpe_min": None, "sharpe_median": None, "sharpe_max": None,
        }
    rf_m = (1.0 + rf_annual) ** (1.0 / 12.0) - 1.0
    anns: list[float] = []
    sharpes: list[float] = []
    arr = s.to_numpy()
    for i in range(0, len(arr) - window + 1):
        w = arr[i:i + window]
        total = float(np.prod(1.0 + w))
        anns.append(total ** (12.0 / window) - 1.0 if total > 0 else float("nan"))
        ex = w - rf_m
        sd = float(np.std(ex, ddof=1))
        sharpes.append(float(np.mean(ex) / sd * np.sqrt(12.0)) if sd > 0 else float("nan"))
    anns_s = pd.Series(anns).dropna()
    sh_s = pd.Series(sharpes).dropna()
    return {
        "window_months": int(window),
        "n_windows": int(len(anns_s)),
        "ann_return_min": float(anns_s.min()) if len(anns_s) else None,
        "ann_return_median": float(anns_s.median()) if len(anns_s) else None,
        "ann_return_max": float(anns_s.max()) if len(anns_s) else None,
        "sharpe_min": float(sh_s.min()) if len(sh_s) else None,
        "sharpe_median": float(sh_s.median()) if len(sh_s) else None,
        "sharpe_max": float(sh_s.max()) if len(sh_s) else None,
    }


def _fmt_value(value: Any) -> str:
    if isinstance(value, float):
        if np.isnan(value):
            return "—"
        return f"{value:.6g}"
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(value, ensure_ascii=False, default=str)
    if value is None:
        return "—"
    return str(value)


def audit_to_frame(audit: dict) -> pd.DataFrame:
    """Flatten a nested audit dict into a 3-column display table."""
    rows: list[dict] = []
    for group, payload in audit.items():
        if isinstance(payload, dict):
            for key, value in payload.items():
                if key in {"limitations", "unverified_items"} and isinstance(value, list):
                    for i, item in enumerate(value, start=1):
                        rows.append({"类别": group, "字段": f"{key}[{i}]", "值": str(item)})
                else:
                    rows.append({"类别": group, "字段": key, "值": _fmt_value(value)})
        else:
            rows.append({"类别": group, "字段": "", "值": _fmt_value(payload)})
    return pd.DataFrame(rows, columns=["类别", "字段", "值"])
