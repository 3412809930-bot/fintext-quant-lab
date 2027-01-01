"""Monthly research review: snapshot metrics and append to the experiment log.

Usage:
    .venv/Scripts/python.exe scripts/monthly_review.py
    .venv/Scripts/python.exe scripts/monthly_review.py --rebuild

Design: this is a disciplined challenger/incumbent log, NOT auto-tuning.
New models/factors should enter as challengers and only be promoted after
out-of-sample review; the log stores data cutoffs, git commit and key metrics.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd  # noqa: E402

from fintext_quant import analysis, backtest, prediction, registry, rules, status  # noqa: E402
from fintext_quant.strategies import STRATEGY_PRESETS  # noqa: E402


def _fmt(x, pct=False, digits=3):
    if x is None or pd.isna(x):
        return "—"
    return f"{x:.{digits}%}" if pct else f"{x:.{digits}f}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rebuild", action="store_true", help="rebuild universe/prices/panel/factor caches first")
    ap.add_argument("--top-n", type=int, default=30)
    ap.add_argument("--authorize-oos", action="store_true",
                    help="authorize 2025-2026 quasi-OOS window for the price-trend presets (logged)")
    args = ap.parse_args()

    if args.rebuild:
        from fintext_quant.data_store import build_all

        print("Rebuilding data caches...")
        summary = build_all()
        for k, v in summary.items():
            print(f"  {k}: {v}")

    st = status.data_status()
    panel = backtest.load_factor_panel()
    audit_start, audit_end = "2019-01-31", "2024-12-31"
    corr = analysis.factor_correlation(panel, audit_start, audit_end)
    audit = analysis.factor_audit(panel, audit_start, audit_end, corr=corr)
    space = analysis.factor_space_summary(corr)
    counts = audit["verdict"].value_counts().to_dict()

    strategies = {}
    for preset, spec in STRATEGY_PRESETS.items():
        # Default (no authorization): signal window ends 2023-12-31 and realized holding
        # ends 2024-02-01, inside the legacy observed window (no OOS read).  With
        # --authorize-oos the human explicitly allows legacy 2019–2024 (holds into 2025-02)
        # and price_trend through 2026-09; access is logged by the OOS gate.
        if args.authorize_oos:
            end = "2026-09-30" if preset.startswith("price_trend") else "2024-12-31"
        else:
            end = "2023-12-31"
        try:
            r = backtest.run_backtest(
                preset=preset, top_n=args.top_n, start="2019-01-31", end=end,
                authorize_oos=bool(args.authorize_oos),
                hypothesis_id="EXPLORATORY", purpose="monthly_review", source="monthly_review",
            )
            m = r.metrics
            strategies[preset] = {
                "label": spec["label"], "start": m["start"], "end": m["end"],
                "ann_return": m["ann_return"], "sharpe": m["sharpe"],
                "max_drawdown": m["max_drawdown"], "excess_ann": m["excess_ann"],
                "n_periods": m["n_periods"],
                "sample_stage": r.audit["sample_design"]["sample_stage"],
            }
        except Exception as exc:  # noqa: BLE001
            strategies[preset] = {"error": f"{type(exc).__name__}: {exc}"}

    mm = prediction.market_direction_model(use_live=True)
    trial_stats = registry.trial_stats()
    record = {
        "governance": {
            "rules_version": rules.market_rules_version(),
            "policy_version": rules.policy_version(),
            "oos_authorized": bool(args.authorize_oos),
            "trial_registry_total": trial_stats["total"],
            "trial_registry_by_status": trial_stats["by_status"],
            "launch_status": registry.launch_status(None)["launch_status"],
            "note": "Monthly snapshot only; trials are appended to results/trial_registry.jsonl by run_backtest().",
        },
        "data_cutoffs": {
            "prices_end": st["prices"].get("end"),
            "factor_panel_end": st["factor_panel"].get("end"),
            "last_fwd_date": st["factor_panel"].get("last_fwd_date"),
            "last_fundamental_date": st["factor_panel"].get("last_fundamental_date"),
            "panel_years": st["panel"].get("years"),
            "index_tr_end": st["index_tr"].get("end"),
        },
        "factor_audit": {
            "verdict_counts": counts,
            "effective_n_factors": space["effective_n"],
            "n_clusters": space["n_clusters"],
            "core": audit.index[audit["verdict"].str.startswith("核心候选")].tolist(),
            "watch": audit.index[audit["verdict"].str.startswith("观察")].tolist(),
        },
        "strategies": strategies,
        "market_model": {
            "n_pred": mm["n_pred"], "accuracy": mm["accuracy"], "auc": mm["auc"],
            "brier_skill": mm["brier_skill"], "majority_acc": mm["majority_acc"],
            "latest_date": str(pd.Timestamp(mm["latest_date"]).date()),
            "latest_prob": mm["latest_prob"], "source": mm["source"],
        },
    }
    history = status.load_experiments()
    prev = history[-1] if history else None
    entry = status.append_experiment(record)

    print("=== Monthly review snapshot ===")
    print("timestamp:", entry["timestamp"], "| commit:", entry["git_commit"] or "(none)")
    print("cutoffs:", record["data_cutoffs"])
    print("factor audit:", counts, "| effective N:", round(space["effective_n"], 1), "| clusters:", space["n_clusters"])
    print("core:", record["factor_audit"]["core"] or "无", "| watch:", record["factor_audit"]["watch"])
    print("market model:", {k: record["market_model"][k] for k in ["n_pred", "accuracy", "auc", "majority_acc", "latest_date", "latest_prob"]})
    print("strategies:")
    for preset, row in strategies.items():
        if "error" in row:
            print(f"  {preset}: ERROR {row['error']}")
            continue
        delta = ""
        if prev and preset in prev.get("strategies", {}) and "ann_return" in prev["strategies"][preset]:
            d = row["ann_return"] - prev["strategies"][preset].get("ann_return", float("nan"))
            delta = f" (Δann {d:+.2%})"
        print(f"  {preset:14s} {row['label']}: ann {row['ann_return']:.2%} sharpe {row['sharpe']:.2f} "
              f"mdd {row['max_drawdown']:.2%} excess {row['excess_ann']:.2%}{delta}")
    if prev:
        print("previous snapshot:", prev.get("timestamp"))
    else:
        print("first snapshot recorded.")
    print("appended ->", ROOT / "results" / "experiment_log.jsonl")


if __name__ == "__main__":
    main()
