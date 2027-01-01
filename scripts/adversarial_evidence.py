"""Rebuild docs/adversarial_evidence.md (the auto-computed evidence pack).

Usage:
    .venv/Scripts/python.exe scripts/adversarial_evidence.py

The report itself (docs/adversarial_review.md) is produced by a separate
four-manager red-team + judge workflow; this script only refreshes the
quantitative evidence that the reviewers inspect.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


from fintext_quant import adversarial, analysis, backtest, prediction  # noqa: E402


def build(authorize_oos: bool = False) -> str:
    panel = backtest.load_factor_panel()
    start, end = "2019-01-31", "2024-12-31"
    corr = analysis.factor_correlation(panel, start, end)
    audit = analysis.factor_audit(panel, start, end, corr)
    space = analysis.factor_space_summary(corr)
    md: list[str] = ["# 对抗审查证据包（合并版）", ""]
    body = adversarial.build_evidence_markdown("price_trend", "2026-09-30", authorize_oos=authorize_oos)
    md.append("\n".join(body.splitlines()[1:]).lstrip())
    md.append("\n---\n\n## 多因子增强（2019-01-31 → 2024-12-31）自动指标\n")
    ev = adversarial.review_metrics("multifactor", start=start, end=end, authorize_oos=authorize_oos)
    md.append(
        f"- 年化 {ev['ann_return']:.1%}；波动 {ev['ann_vol']:.1%}；夏普(rf=1.5%) {ev['sharpe']:.2f}；"
        f"最大回撤 {ev['max_drawdown']:.1%}；超额 {ev['excess_ann']:.1%}；IR {ev['information_ratio']:.2f}"
    )
    md.append(
        f"- 月换手 {ev['avg_turnover_monthly']:.1%}（年化 ≈{ev['annualized_turnover']:.1f} 倍）；"
        f"隐含持有 {ev['implied_holding_months']:.1f} 个月；Top10 {ev['top10_weight']:.1%}；"
        f"行业 HHI {ev['industry_hhi']:.3f}；最大行业 {ev['top_industry']} {ev['top_industry_weight']:.1%}"
    )
    fp = ev.get("fundamental_profile") or {}
    roa_f = (fp.get("fields") or {}).get("quality_roa", {})
    fp_txt = (
        f"截面 {fp.get('cross_section_date')}（按滞后规则 = {fp.get('annual_report_year')} 年报）；"
        f"ROA 可得 {roa_f.get('n')}/{roa_f.get('n_total')} 均值 {roa_f.get('mean', float('nan')):.3f}"
        f"（中位 {roa_f.get('median', float('nan')):.3f}）；四字段齐全 {fp.get('n_covered')}/{fp.get('n_total')}"
        f"（该子集 ROA 均值 {fp.get('roa_mean', float('nan')):.3f}）；"
        f"缺失行业：{'、'.join(fp.get('missing_industries') or ['无'])}；仅覆盖子集，不代表全组合"
    ) if fp else "无可用基本面覆盖"
    md.append(f"- 基本面画像（按字段覆盖）：{fp_txt}")
    md.append("\n### 最新持仓（前 15）\n")
    md.append("| 代码 | 名称 | 行业 | 得分 | 权重 |")
    md.append("|---|---|---|---:|---:|")
    for _, r in ev["latest_holdings"].head(15).iterrows():
        md.append(f"| {r['code']} | {r['name']} | {r['industry']} | {r['score']:.2f} | {r['weight']:.1%} |")
    md.append("\n---\n\n## 因子审计（2019–2024, 72 个月）\n")
    md.append(
        f"- 核心候选 0；观察 7；噪声/弱 24（含高相关）；有效独立因子数 {space['effective_n']:.1f}；"
        f"相关簇 {space['n_clusters']}。"
    )
    cols = ["mean_ic", "nw_t", "q_bh", "fm_t", "fm_q_bh", "sign_consistency", "max_abs_corr", "verdict"]
    a = audit[audit["verdict"].str.startswith(("核心", "观察"))][cols].sort_values("q_bh")
    md.append("| 因子 | mean IC | NW t | FDR q | 增量 FM t | FM q | IC同号率 | 最大相关 | 判定 |")
    md.append("|---|---:|---:|---:|---:|---:|---:|---:|---|")
    for f, r in a.iterrows():
        md.append(
            f"| {f} | {r['mean_ic']:.3f} | {r['nw_t']:.2f} | {r['q_bh']:.3f} | {r['fm_t']:.2f} | "
            f"{r['fm_q_bh']:.3f} | {r['sign_consistency']:.0%} | {r['max_abs_corr']:.2f} | {r['verdict']} |"
        )
    mm = prediction.market_direction_model(use_live=False)
    wb = mm["with_breadth"]
    md.append("\n---\n\n## 市场方向模型（离线，2005–2026 指数）\n")
    md.append(
        f"- 6 因子：样本外 {mm['n_pred']} 个月；准确率 {mm['accuracy']:.1%}"
        f"（95%CI {mm['accuracy_ci_low']:.1%}–{mm['accuracy_ci_high']:.1%}）；多数类 {mm['majority_acc']:.1%}；"
        f"AUC {mm['auc']:.2f}（95%CI {mm['auc_ci_low']:.2f}–{mm['auc_ci_high']:.2f}）；"
        f"Brier {mm['brier']:.3f}；Brier Skill {mm['brier_skill']:+.3f}；log loss {mm['log_loss']:.3f}；"
        f"规则基准 {mm['rule_acc']:.1%}；全猜涨 {mm['always_up']:.1%}；全猜跌 {mm['always_down']:.1%}"
    )
    md.append(
        f"- 7 因子（+广度，2017+）：{wb['n_pred']} 个月；准确率 {wb['accuracy']:.1%}；"
        f"AUC {wb['auc']:.2f}；Brier Skill {wb['brier_skill']:+.3f}；多数类 {wb['majority_acc']:.1%}"
    )
    md.append(
        "\n---\n\n> 口径与局限：样本为 2026-12 当前沪深300成分（幸存者偏差）；回测为自研月频向量化引擎，"
        "未模拟跌停/停牌卖不出、冲击成本与容量；文本/基本面截至 2023 年报；经理持仓仅季度前十大快照，非逐笔；非投资建议。"
    )
    return "\n".join(md)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--authorize-oos", action="store_true",
                    help="authorize reading the 2025-2026 quasi-OOS window (logged to results/oos_access_log.jsonl)")
    args = ap.parse_args()
    if not args.authorize_oos:
        raise SystemExit(
            "This script evaluates the 2025-2026 quasi-OOS window (price_trend through 2026-09-30). "
            "Pass --authorize-oos to confirm the OOS access (it will be logged)."
        )
    out = ROOT / "docs" / "adversarial_evidence.md"
    out.write_text(build(authorize_oos=True), encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size} bytes)")
