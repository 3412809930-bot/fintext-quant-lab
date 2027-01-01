"""Pre-registered overfitting audit pack (v0.4 governance).

Runs the 7 existing strategy presets over the in-sample window 2019-01-31..2023-12-31
under the pre-registered hypothesis H-2027-01-OVERFIT (config/hypotheses.json),
with default costs/rules from config/market_rules.json.

Outputs:
    results/governance_audit.json
    docs/governance_audit.md

Every preset run is appended to the trial registry by run_backtest(); failures
are raised and logged, never hidden.  This script never marks a strategy
launch-ready: launch status stays research-only unless a human approval record
exists (results/human_approvals.jsonl).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from fintext_quant import audit as audit_mod  # noqa: E402
from fintext_quant import backtest, config, registry, rules  # noqa: E402
from fintext_quant.strategies import STRATEGY_PRESETS  # noqa: E402
from fintext_quant.validation import (  # noqa: E402
    annualized_return_from_monthly,
    deflated_sharpe_ratio,
    probability_of_backtest_overfitting,
    sharpe_from_monthly,
)


def _max_drawdown_from_monthly(monthly: pd.Series) -> float:
    eq = (1.0 + pd.Series(monthly, dtype=float)).cumprod()
    return float((eq / eq.cummax() - 1.0).min()) if len(eq) else float("nan")


def _subperiod_stats(monthly: pd.Series, rf_annual: float) -> dict:
    n = len(monthly)
    half = n // 2
    parts = {"first_half": monthly.iloc[:half], "second_half": monthly.iloc[half:]}
    out = {}
    for name, s in parts.items():
        out[name] = {
            "start": str(pd.Timestamp(s.index[0]).date()) if len(s) else None,
            "end": str(pd.Timestamp(s.index[-1]).date()) if len(s) else None,
            "n_months": int(len(s)),
            "ann_return": annualized_return_from_monthly(s) if len(s) else float("nan"),
            "sharpe": sharpe_from_monthly(s, rf_annual) if len(s) >= 2 else float("nan"),
            "max_drawdown": _max_drawdown_from_monthly(s) if len(s) else float("nan"),
        }
    return out


def _fmt(x, kind="pct", digits=2):
    if x is None:
        return "—"
    try:
        xf = float(x)
    except (TypeError, ValueError):
        return str(x)
    if not np.isfinite(xf):
        return "—"
    if kind == "pct":
        return f"{xf:.{digits}%}"
    if kind == "num":
        return f"{xf:.{digits}f}"
    return f"{xf:.{digits}g}"


def _md_table(rows: list[dict], cols: list[str]) -> str:
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join(["---"] * len(cols)) + "|"]
    for r in rows:
        lines.append("| " + " | ".join(str(r.get(c, "")) for c in cols) + " |")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hypothesis-id", default="H-2027-01-OVERFIT")
    ap.add_argument("--top-n", type=int, default=30)
    ap.add_argument("--json-out", default=str(ROOT / "results" / "governance_audit.json"))
    ap.add_argument("--md-out", default=str(ROOT / "docs" / "governance_audit.md"))
    args = ap.parse_args()

    mr = rules.load_market_rules()
    policy = rules.load_research_policy()
    hyp = rules.get_hypothesis(args.hypothesis_id)
    if hyp is None:
        raise SystemExit(f"hypothesis {args.hypothesis_id} is not registered in config/hypotheses.json")
    registry.check_search_budget(args.hypothesis_id)
    start, end = hyp.get("sample_start"), hyp.get("sample_end")
    if not start or not end:
        raise SystemExit(f"hypothesis {args.hypothesis_id} has no sample window")
    registry.check_hypothesis_window(args.hypothesis_id, start, end)

    presets = [p for p in policy["search_budget"]["search_space"]["presets"] if p in STRATEGY_PRESETS]
    results: dict[str, dict] = {}
    monthly_map: dict[str, pd.Series] = {}
    print(f"Running {len(presets)} presets for hypothesis {args.hypothesis_id} on {start}..{end} ...")
    for preset in presets:
        res = backtest.run_backtest(
            preset=preset, top_n=args.top_n, start=start, end=end,
            authorize_oos=False, hypothesis_id=args.hypothesis_id,
            purpose="overfit_audit", source="governance_audit",
        )
        results[preset] = {
            "label": res.preset_label,
            "metrics": {k: v for k, v in res.metrics.items() if isinstance(v, (int, float, str, np.floating, np.integer))},
            "tail_risk": res.audit["tail_risk"],
            "audit": res.audit,
        }
        monthly_map[preset] = res.monthly["net_return"].copy()
        print(f"  {preset:16s} ann {res.metrics['ann_return']:.2%}  sharpe {res.metrics['sharpe']:.2f}  "
              f"mdd {res.metrics['max_drawdown']:.2%}  excess {res.metrics['excess_ann']:.2%}  n={res.metrics['n_periods']}")

    matrix = pd.concat(monthly_map, axis=1).dropna(how="any").sort_index()
    matrix.columns = list(monthly_map.keys())
    pbo = probability_of_backtest_overfitting(matrix, n_splits=8)

    # Pre-registered DSR: N=7 preset trials, variance of per-period Sharpe across presets.
    srs = {p: float(results[p]["tail_risk"]["monthly_sharpe_period"]) for p in presets}
    sr_values = [srs[p] for p in presets]
    sr_var = float(np.var(sr_values, ddof=1)) if len(sr_values) >= 2 else float("nan")
    dsr_rows: dict[str, dict] = {}
    for preset in presets:
        d = deflated_sharpe_ratio(monthly_map[preset], n_trials=len(presets), sr_variance=sr_var)
        # Also report the conservative registry-driven DSR recorded in the audit.
        audit_dsr = results[preset]["audit"]["sample_design"]["multiple_testing"]
        dsr_rows[preset] = {
            "pre_registered_dsr": d,
            "audit_registry_dsr_prob": audit_dsr.get("deflated_sharpe_prob"),
            "audit_registry_dsr_status": audit_dsr.get("dsr_status"),
            "audit_n_trials": audit_dsr.get("n_trials_total"),
        }

    flagged = [
        p for p in presets
        if dsr_rows[p]["pre_registered_dsr"].get("dsr_prob") is not None
        and np.isfinite(dsr_rows[p]["pre_registered_dsr"]["dsr_prob"])
        and dsr_rows[p]["pre_registered_dsr"]["dsr_prob"] >= 0.95
        and pbo.get("pbo") is not None and np.isfinite(pbo.get("pbo", np.nan)) and pbo["pbo"] < 0.50
    ]
    hypothesis_result = (
        "REJECTED_NULL_FLAGGED_FOR_CHALLENGER_REVIEW" if flagged else "NOT_REJECTED_RESEARCH_ONLY"
    )
    if flagged:
        for p in flagged:
            results[p]["flagged_for_challenger_review"] = True

    subperiods = {p: _subperiod_stats(monthly_map[p], mr["statistics"]["risk_free_rate_annual"]) for p in presets}

    registry_stats = registry.trial_stats()
    launch = registry.launch_status(None)
    payload = {
        "generated_at": pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S"),
        "app_version": config.APP_VERSION,
        "rules_version": mr["rules_version"],
        "policy_version": policy["policy_version"],
        "hypothesis_id": args.hypothesis_id,
        "hypothesis": hyp,
        "sample_window": {"start": start, "end": end, "top_n": args.top_n},
        "data_version": registry.data_version()["combined"],
        "code_version": registry.code_version(),
        "n_presets": len(presets),
        "pbo": pbo,
        "dsr_pre_registered": dsr_rows,
        "subperiods": subperiods,
        "hypothesis_result": hypothesis_result,
        "flagged_presets": flagged,
        "registry_stats": registry_stats,
        "launch_status": launch,
        "presets": results,
        "limitations": results[presets[0]]["audit"]["governance"]["limitations"],
        "unverified_items": results[presets[0]]["audit"]["governance"]["unverified_items"],
    }
    json_path = Path(args.json_out)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    # ---------------- Markdown report ----------------
    lines: list[str] = []
    lines.append("# 治理审计包（v0.4）：多重检验 / 过拟合审计（预注册）")
    lines.append("")
    lines.append("> 本文件由 `scripts/governance_audit.py` 自动生成；每次预设回测均已写入本地 `results/trial_registry.jsonl`。")
    lines.append("> **不是上线批准**：默认状态 `RESEARCH_ONLY_NOT_APPROVED_FOR_LIVE`；所有数字仍受幸存者偏差与未建模交易约束影响。")
    lines.append("")
    lines.append("## 1. 预注册与口径")
    lines.append("")
    lines.append(f"- 假设 ID：`{args.hypothesis_id}`（`{hyp['title']}`）")
    lines.append(f"- 假设：{hyp['statement']}")
    lines.append(f"- 决策规则：{hyp['decision_rule']}")
    first_audit = results[presets[0]]["audit"]["sample_design"]
    lines.append(
        f"- 样本窗口（预注册信号窗）：{start} → {end}；实现持有窗口 {first_audit['realized_start']} → {first_audit['realized_end']}"
        f"（末段持有落在 2024 legacy 已观察区，未越过 locked_after 2024-12-31）；Top N = {args.top_n} 等权；月频调仓"
    )
    lines.append(f"- 规则版本：`{mr['rules_version']}`；政策版本：`{policy['policy_version']}`；应用版本：v{config.APP_VERSION}")
    lines.append(f"- 数据版本：`{payload['data_version']}`；代码：`{registry.code_version()['git_commit'] or 'no-git'}`（dirty={registry.code_version()['git_dirty']}）")
    lines.append(f"- 成本与执行：单边成本 {mr['costs']['one_way_cost_bps']:.1f}bp（佣金+滑点合并假设）+ 卖出印花税 {mr['costs']['stamp_duty_bps_sell']:.1f}bp；次日收盘成交；剔除停牌/涨停买入；未建模跌停/停牌卖不出、冲击成本、容量、整手、T+1 卖出约束")
    lines.append(f"- 股票池：{results[presets[0]]['audit']['data']['universe']}，快照 {results[presets[0]]['audit']['data']['universe_snapshot_date']}；**未处理幸存者偏差**")
    lines.append(
        f"- 样本阶段：`{results[presets[0]]['audit']['sample_design']['sample_stage']}`"
        "（信号窗 2019–2023，但实现持有至 2024-02-01 → 按实现持有窗口落入 2024 legacy 已观察区；未越过 locked_after 2024-12-31；v0.3 亦已看过 2019–2024，无干净历史 holdout）"
    )
    lines.append(f"- 试验记录：本次 {len(presets)} 个预设全部完成并入库；registry 累计 total={registry_stats['total']}，by_status={registry_stats['by_status']}；预算上限 {hyp.get('max_trials')}")
    lines.append("")
    lines.append("## 2. 预注册结论（多重检验）")
    lines.append("")
    lines.append(f"- **假设判定：`{hypothesis_result}`**" + (f"（触发预设：{', '.join(flagged)}）" if flagged else "（没有预设同时达到 DSR≥0.95 且 PBO<0.50）"))
    lines.append(f"- PBO（CSCV，S=8，组合数 {pbo.get('n_combinations')}，策略数 {pbo.get('n_trials')}，月份 {pbo.get('n_months')}）：**{_fmt(pbo.get('pbo'), 'num', 3)}**（状态：{pbo.get('status')}）")
    lines.append(f"- DSR 口径：月收益、N={len(presets)} 个预设、跨预设月 Sharpe 方差 {sr_var:.5f}；`sr0` = 零假设下期望最大 Sharpe（Bailey & López de Prado 2014）。")
    lines.append("- 仍须注意：DSR/PBO 只校正“本次 7 个预设”的搜索；历史轮次中未入库的临时尝试无法计入，因此结果仍偏乐观；registry 自本次起完整记录。每行审计表的 `n_trials_total` 来自 trial registry 去重配置池（不含旧月度日志，避免重复计数），会随运行顺序增长；预注册 DSR 固定 N=7 见上表。")
    lines.append("")
    lines.append("## 3. 策略汇总表（2019-01-31 → 2023-12-31，成本后）")
    lines.append("")
    rows = []
    for p in presets:
        m = results[p]["metrics"]
        tail = results[p]["tail_risk"]
        d = dsr_rows[p]["pre_registered_dsr"]
        rows.append({
            "预设": f"`{p}` {results[p]['label']}",
            "年化": _fmt(m["ann_return"], "pct"),
            "年化超额": _fmt(m["excess_ann"], "pct"),
            "夏普": _fmt(m["sharpe"], "num"),
            "最大回撤": _fmt(m["max_drawdown"], "pct"),
            "月换手": _fmt(m["avg_turnover"], "pct", 1),
            "成本拖累": _fmt(m["total_cost_drag"], "pct", 1),
            "月VaR95": _fmt(tail["monthly_var_95"], "pct"),
            "月CVaR95": _fmt(tail["monthly_cvar_95"], "pct"),
            "偏度": _fmt(tail["monthly_skew"], "num"),
            "超额峰度": _fmt(tail["monthly_excess_kurtosis"], "num"),
            "DSR(N=7)": _fmt(d.get("dsr_prob") if d.get("status") == "computed" else None, "num", 4),
            "DSR状态": d.get("status", ""),
            "月数": m["n_periods"],
        })
    lines.append(_md_table(rows, list(rows[0].keys())))
    lines.append("")
    lines.append("## 4. Out-of-time 稳定性（前半段 vs 后半段）")
    lines.append("")
    rows = []
    for p in presets:
        s1, s2 = subperiods[p]["first_half"], subperiods[p]["second_half"]
        rows.append({
            "预设": f"`{p}`",
            "前半段区间": f"{s1['start']} → {s1['end']}",
            "前半段年化": _fmt(s1["ann_return"], "pct"),
            "前半段夏普": _fmt(s1["sharpe"], "num"),
            "前半段最大回撤": _fmt(s1["max_drawdown"], "pct"),
            "后半段区间": f"{s2['start']} → {s2['end']}",
            "后半段年化": _fmt(s2["ann_return"], "pct"),
            "后半段夏普": _fmt(s2["sharpe"], "num"),
            "后半段最大回撤": _fmt(s2["max_drawdown"], "pct"),
        })
    lines.append(_md_table(rows, list(rows[0].keys())))
    lines.append("")
    lines.append("> Walk-forward：预设权重固定、无样本内参数拟合循环，故未做参数再拟合式 walk-forward；以滚动 12 个月稳定性 + 前后半段 + PBO/DSR 代替，并在每份审计表中显式标注 `walk_forward.performed=false` 及原因。")
    lines.append("")
    lines.append("## 5. 强制审计表（代表性：`multifactor`，完整字段）")
    lines.append("")
    af = audit_mod.audit_to_frame(results["multifactor"]["audit"])
    lines.append("| 类别 | 字段 | 值 |")
    lines.append("|---|---|---|")
    for _, r in af.iterrows():
        val = str(r["值"]).replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {r['类别']} | {r['字段']} | {val} |")
    lines.append("")
    lines.append("## 6. 其余预设审计表（摘录核心字段）")
    lines.append("")
    rows = []
    for p in presets:
        a = results[p]["audit"]
        rows.append({
            "预设": f"`{p}`",
            "试验ID": a["identity"]["trial_id"],
            "数据版本": a["identity"]["data_version"],
            "对齐检查": "PASS" if a["alignment"]["lookahead_checks_passed"] else "FAIL",
            "样本阶段": a["sample_design"]["sample_stage"],
            "n_trials_total": a["sample_design"]["n_trials_total"],
            "DSR(审计内)": a["sample_design"]["multiple_testing"]["deflated_sharpe_prob"],
            "容量代理(10% ADV, 元)": a["costs_execution"]["capacity_estimate"]["indicative_one_day_capacity_10pct_adv_cny"],
            "上市状态": a["governance"]["launch_status"],
        })
    lines.append(_md_table(rows, list(rows[0].keys())))
    lines.append("")
    lines.append("## 7. 局限与未验证项")
    lines.append("")
    for item in payload["limitations"]:
        lines.append(f"- **局限**：{item}")
    lines.append("")
    for item in payload["unverified_items"]:
        lines.append(f"- **未验证**：{item}")
    lines.append("")
    lines.append("## 8. 复现")
    lines.append("")
    lines.append("```bash")
    lines.append(".venv/Scripts/python.exe scripts/governance_audit.py")
    lines.append("```")
    lines.append("")
    lines.append(f"> 生成时间（本机）：{payload['generated_at']}；registry：`results/trial_registry.jsonl`（本地、不进 git）；JSON：`results/governance_audit.json`。")
    lines.append("")

    md_path = Path(args.md_out)
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {json_path} and {md_path}")
    print(f"PBO={pbo.get('pbo')} | hypothesis_result={hypothesis_result} | flagged={flagged}")
    print(f"registry: total={registry_stats['total']} by_status={registry_stats['by_status']}")


if __name__ == "__main__":
    main()
