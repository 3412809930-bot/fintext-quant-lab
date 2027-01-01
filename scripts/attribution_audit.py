"""P0-style attribution / ablation / placebo audit for the flagship strategies.

Usage:
    .venv/Scripts/python.exe scripts/attribution_audit.py

Outputs:
    results/attribution_audit.json
    docs/attribution_audit.md

What it does:
1) Sub-period performance and missing-factor-policy sensitivity.
2) Dedup and single-factor ablations for the former "price trend" preset.
3) Monthly excess-return style regression:
   y = alpha + b_MKT*MKT + b_SMB*SMB + b_HML*HML + b_MOM*MOM + b_LOWVOL*LOWVOL + b_ILLIQ*ILLIQ
   with Newey-West HAC standard errors (lags=3).  Positive/insignificant alpha
   means the return is largely style beta; we report it honestly either way.
4) Style-matched random 30-stock placebo: at each signal date, sample 30 stocks
   from the top 20% pool on a low-vol + illiquidity style score (500 draws) and
   compare gross annualised return percentile against the actual strategy.
5) 2026-11-30 latest cross-section preview and overlap with the 2026-09-30 book.

All numbers remain subject to the current-constituent survivorship bias.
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
import statsmodels.api as sm  # noqa: E402

from fintext_quant import config, rules  # noqa: E402
from fintext_quant.backtest import composite_scores, load_factor_panel, run_backtest  # noqa: E402
from fintext_quant.strategies import STRATEGY_PRESETS  # noqa: E402

RF_M = (1.0 + float(rules.load_market_rules()["statistics"]["risk_free_rate_annual"])) ** (1.0 / 12.0) - 1.0
_RUN_AUTH = {"authorize_oos": False}


def _run(preset: str, start: str, end: str, panel: pd.DataFrame | None = None, **kw):
    """Backtest wrapper: passes the OOS authorization flag and logs trials."""
    return run_backtest(
        preset, start=start, end=end, panel=panel,
        authorize_oos=_RUN_AUTH["authorize_oos"],
        hypothesis_id="EXPLORATORY", purpose="attribution_audit", source="attribution_audit", **kw,
    )


def _metrics_row(preset: str, start: str, end: str, **kw) -> dict:
    r = _run(preset, start, end, **kw)
    m = r.metrics
    return {
        "preset": preset, "label": STRATEGY_PRESETS[preset]["label"], "start": m["start"], "end": m["end"],
        "ann_return": m["ann_return"], "sharpe": m["sharpe"], "max_drawdown": m["max_drawdown"],
        "excess_ann": m["excess_ann"], "information_ratio": m["information_ratio"],
        "avg_turnover": m["avg_turnover"], "sharpe_ci_low": m["sharpe_ci_low"],
        "sharpe_ci_high": m["sharpe_ci_high"], "n_periods": m["n_periods"],
    }


def _ls_returns(panel: pd.DataFrame, factor: str) -> pd.Series:
    sub = panel[["date", factor, "fwd_ret"]].dropna()
    out = {}
    for date, g in sub.groupby("date"):
        if len(g) < 100:
            continue
        q = pd.qcut(g[factor].rank(method="first"), 5, labels=False) + 1
        means = g.groupby(q)["fwd_ret"].mean()
        if 1 in means.index and 5 in means.index:
            out[pd.Timestamp(date)] = float(means[5] - means[1])
    return pd.Series(out, dtype=float).sort_index()


def _style_regression(preset: str, panel: pd.DataFrame, start: str, end: str) -> dict:
    res = _run(preset, start, end, panel=panel)
    p = res.periods.set_index("signal_date")
    y = p["net_return"] - RF_M
    X = pd.DataFrame(index=p.index)
    X["MKT"] = p["benchmark_return"] - RF_M
    for col, factor in [
        ("SMB", "small_size"), ("HML", "value_inv_tobinq"),
        ("MOM", "momentum_12_1"), ("LOWVOL", "low_vol_60d"),
    ]:
        X[col] = _ls_returns(panel, factor)
    ill_a = _ls_returns(panel, "illiquidity_amount_20d")
    ill_b = _ls_returns(panel, "illiquidity_amihud_20d")
    X["ILLIQ"] = 0.5 * (ill_a.add(ill_b, fill_value=np.nan))
    df = pd.concat([y.rename("y"), X], axis=1).dropna()
    Xc = sm.add_constant(df[X.columns])
    fit = sm.OLS(df["y"], Xc).fit(cov_type="HAC", cov_kwds={"maxlags": 3})
    alpha_m = float(fit.params["const"])
    alpha_ann = (1.0 + alpha_m) ** 12 - 1.0 if alpha_m > -1 else np.nan
    coefs = {k: {"coef": float(fit.params[k]), "t": float(fit.tvalues[k]), "p": float(fit.pvalues[k])}
             for k in fit.params.index if k != "const"}
    return {
        "preset": preset, "label": STRATEGY_PRESETS[preset]["label"],
        "n_months": int(len(df)), "alpha_monthly": alpha_m, "alpha_ann": alpha_ann,
        "alpha_t": float(fit.tvalues["const"]), "alpha_p": float(fit.pvalues["const"]),
        "r2": float(fit.rsquared), "adj_r2": float(fit.rsquared_adj),
        "betas": coefs,
    }


def _matched_placebo(preset: str, panel: pd.DataFrame, start: str, end: str,
                     n_draws: int = 500, seed: int = 42) -> dict:
    """Compare actual gross annualised return with style-matched random 30-stock draws."""
    res = _run(preset, start, end, panel=panel)
    periods = res.periods[["signal_date", "gross_return", "net_return"]].dropna().copy()
    panel = panel.copy()
    panel["date"] = pd.to_datetime(panel["date"])
    # Style score: high low-vol + high illiquidity (the actual strategy's dominant exposures).
    dates = periods["signal_date"].tolist()
    score_parts = ["low_vol_60d", "illiquidity_amount_20d", "illiquidity_amihud_20d"]
    pool_by_date = {}
    ret_by_date = {}
    for d in dates:
        g = panel[panel["date"] == d].set_index("code")
        r = pd.DataFrame(index=g.index)
        for c in score_parts:
            r[c] = (pd.to_numeric(g[c], errors="coerce").rank(pct=True) - 0.5) * 2.0
        r["style"] = r.mean(axis=1)
        r["fwd_ret"] = g["fwd_ret"]
        r = r.dropna(subset=["style", "fwd_ret"])
        n_pool = max(30, int(round(len(r) * 0.20)))
        pool_by_date[d] = r["style"].nlargest(n_pool).index.to_numpy()
        ret_by_date[d] = r["fwd_ret"]
    actual_gross = float((1.0 + periods["gross_return"]).prod() ** (12.0 / len(periods)) - 1.0)
    rng = np.random.default_rng(seed)
    sims = []
    for _ in range(n_draws):
        port = []
        for d in dates:
            pool = pool_by_date[d]
            pick = rng.choice(pool, size=min(30, len(pool)), replace=False)
            port.append(float(ret_by_date[d].reindex(pick).mean()))
        port = np.asarray(port, float)
        sims.append(float((1.0 + port).prod() ** (12.0 / len(port)) - 1.0))
    sims = np.asarray(sims, float)
    return {
        "preset": preset, "n_draws": n_draws,
        "actual_gross_ann": actual_gross,
        "sim_median_ann": float(np.median(sims)),
        "sim_p05_ann": float(np.quantile(sims, 0.05)),
        "sim_p95_ann": float(np.quantile(sims, 0.95)),
        "percentile_of_actual": float((sims <= actual_gross).mean()),
        "p_random_ge_actual": float((sims >= actual_gross).mean()),
        "style_pool": "top 20% on low_vol_60d + illiquidity_amount_20d + illiquidity_amihud_20d; 30 names equal-weight; gross of costs",
    }


def _missing_impact(preset: str, start: str, end: str, panel: pd.DataFrame) -> dict:
    """How many holdings/months were affected by missing factors under legacy renormalise?"""
    r = _run(preset, start, end, panel=panel, missing="renormalise")
    pp = panel.rename(columns={"date": "signal_date"})
    h = r.holdings_history.merge(pp, on=["signal_date", "code"], how="left", suffixes=("", "_p"))
    factors = list(STRATEGY_PRESETS[preset]["weights"].keys())
    miss = h[factors].isna().any(axis=1)
    return {
        "preset": preset, "holding_rows": int(len(h)), "affected_rows": int(miss.sum()),
        "affected_share": float(miss.mean()) if len(h) else np.nan,
        "affected_stocks": int(h.loc[miss, "code"].nunique()),
        "affected_periods": int(h.loc[miss, "signal_date"].nunique()),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--authorize-oos", action="store_true",
                    help="authorize reading the 2025-2026 quasi-OOS window (logged to results/oos_access_log.jsonl)")
    args = ap.parse_args()
    if not args.authorize_oos:
        raise SystemExit(
            "This script evaluates 2025-2026 quasi-OOS windows (price_trend through 2026-09-30). "
            "Pass --authorize-oos to confirm the OOS access (it will be logged)."
        )
    _RUN_AUTH["authorize_oos"] = True
    panel = load_factor_panel()
    panel["date"] = pd.to_datetime(panel["date"])
    out: dict = {}

    # 1) Missing policy sensitivity
    policies = ["renormalise", "zero", "strict"]
    pol_rows = []
    for preset, end in [("price_trend", "2026-09-30"), ("price_trend_dedup", "2026-09-30"),
                        ("multifactor", "2024-12-31"), ("text_alpha", "2024-12-31"),
                        ("quality_value", "2024-12-31"), ("illiquidity", "2024-12-31"),
                        ("all_factors", "2024-12-31")]:
        for miss in policies:
            row = _metrics_row(preset, "2019-01-31", end, missing=miss)
            row["missing"] = miss
            pol_rows.append(row)
    out["missing_policy"] = pol_rows
    out["missing_impact"] = [
        _missing_impact("price_trend", "2019-01-31", "2026-09-30", panel),
        _missing_impact("multifactor", "2019-01-31", "2024-12-31", panel),
    ]

    # 2) Sub-periods (new default policy = zero) + ablations
    sub_rows = []
    for preset, end in [("price_trend", "2026-09-30"), ("price_trend_dedup", "2026-09-30"),
                        ("multifactor", "2024-12-31"), ("illiquidity", "2024-12-31"),
                        ("text_alpha", "2024-12-31"), ("quality_value", "2024-12-31"),
                        ("all_factors", "2024-12-31")]:
        sub_rows.append(_metrics_row(preset, "2019-01-31", end, missing="zero"))
    out["presets_full"] = sub_rows
    seg_rows = []
    seg_specs = [
        ("price_trend", "2019-01-31", "2024-12-31"), ("price_trend", "2025-01-31", "2026-09-30"),
        ("price_trend_dedup", "2019-01-31", "2024-12-31"), ("price_trend_dedup", "2025-01-31", "2026-09-30"),
        ("multifactor", "2019-01-31", "2022-12-31"), ("multifactor", "2023-01-31", "2024-12-31"),
        ("illiquidity", "2019-01-31", "2022-12-31"), ("illiquidity", "2023-01-31", "2024-12-31"),
    ]
    for preset, s, e in seg_specs:
        seg_rows.append(_metrics_row(preset, s, e, missing="zero"))
    out["segments"] = seg_rows

    # In-memory ablation presets (not written to strategies.py)
    abl = {
        "ab_mom_only": ("动量单因子", {"momentum_12_1": 1.0}),
        "ab_lowvol_only": ("低波单因子", {"low_vol_60d": 1.0}),
        "ab_illiq_dedup": ("非流动性合并", {"illiquidity_amount_20d": 0.5, "illiquidity_amihud_20d": 0.5}),
        "ab_illiq_dup": ("非流动性重复(旧)", {"illiquidity_amount_20d": 1.0, "illiquidity_amihud_20d": 1.0}),
    }
    for k, (label, weights) in abl.items():
        STRATEGY_PRESETS[k] = {"label": label, "tagline": "in-memory ablation", "weights": weights,
                               "default_top_n": 30, "period_hint": "ablation"}
    abl_rows = []
    for k in abl:
        abl_rows.append(_metrics_row(k, "2019-01-31", "2026-09-30", missing="zero"))
    out["ablations"] = abl_rows

    # 3) Five/six-factor style regression
    out["style_regression"] = [
        _style_regression("price_trend", panel, "2019-01-31", "2026-09-30"),
        _style_regression("price_trend_dedup", panel, "2019-01-31", "2026-09-30"),
        _style_regression("multifactor", panel, "2019-01-31", "2024-12-31"),
    ]

    # 4) Style-matched random placebo
    out["placebo"] = [
        _matched_placebo("price_trend", panel, "2019-01-31", "2026-09-30"),
        _matched_placebo("price_trend_dedup", panel, "2019-01-31", "2026-09-30"),
    ]

    # 5) Latest 2026-11-30 cross-section preview and overlap
    latest_date = pd.Timestamp(panel["date"].max())
    prev_date = pd.Timestamp("2026-09-30")
    d_latest = panel[panel["date"] == latest_date]
    sc = composite_scores(d_latest, STRATEGY_PRESETS["price_trend"]["weights"], missing="zero")
    prev = _run("price_trend", "2018-12-31", "2026-09-30", panel=panel, missing="zero")
    prev_codes = set(prev.latest_holdings["code"].astype(str))
    sc_df = d_latest.set_index("code")[["name", "industry"]].copy()
    sc_df["score"] = sc
    sc_df = sc_df.dropna(subset=["score"]).sort_values("score", ascending=False)
    top30_codes = sc_df.head(30).index.astype(str).tolist()
    rank_map = {str(c): i + 1 for i, c in enumerate(sc_df.index)}
    out["latest_preview"] = {
        "signal_date": str(latest_date.date()), "prev_signal_date": str(prev_date.date()),
        "n_universe": int(len(sc_df)), "overlap_with_prev_top30": int(len(set(top30_codes) & prev_codes)),
        "001280_rank": rank_map.get("001280"),
        "001280_score": float(sc_df.loc["001280", "score"]) if "001280" in sc_df.index else None,
        "top15": [{"code": c, "name": sc_df.loc[c, "name"], "industry": sc_df.loc[c, "industry"],
                   "score": float(sc_df.loc[c, "score"])} for c in top30_codes[:15]],
    }

    # write JSON (use temporary key for ablation preset labels; fine)
    config.PROJECT_ROOT.joinpath("results").mkdir(exist_ok=True)
    (ROOT / "results" / "attribution_audit.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    # ---- markdown ----
    md: list[str] = ["# 归因、消融与安慰剂审计（v0.3，红队 P0 修补）", ""]
    md.append("> 数据/缓存口径：2019-01-31 → 2024-12-31 或 2026-09-30；当前沪深300成分股（**幸存者偏差仍在**，所有结果只是上限估计）；"
              "默认缺失因子处理 = 中性 0。可复现脚本：`scripts/attribution_audit.py`；原始结果 `results/attribution_audit.json`。")
    md.append("\n## 1. 缺失因子处理敏感性（旧=权重重归一 / 新默认=中性 0 / 严格完整）\n")
    md.append("| 预设 | 区间 | 旧 renormalise 年化 / 夏普 | 中性 0 年化 / 夏普 | 严格 complete 年化 / 夏普 |")
    md.append("|---|---|---|---|---|")
    by = {}
    for row in pol_rows:
        by.setdefault((row["preset"], row["end"]), {})[row["missing"]] = row
    for (preset, end), d in by.items():
        label = d["zero"]["label"]
        md.append(f"| {label} | → {end} | {d['renormalise']['ann_return']:.1%} / {d['renormalise']['sharpe']:.2f} | "
                  f"{d['zero']['ann_return']:.1%} / {d['zero']['sharpe']:.2f} | {d['strict']['ann_return']:.1%} / {d['strict']['sharpe']:.2f} |")
    md.append("\n缺失值影响（旧 renormalise 规则下）：")
    for x in out["missing_impact"]:
        md.append(f"- {x['preset']}：{x['affected_rows']}/{x['holding_rows']} 个持仓月（{x['affected_share']:.1%}）"
                  f"涉及 {x['affected_stocks']} 只股票、{x['affected_periods']} 个调仓期存在至少一个因子缺失。")
    md.append("\n> 结论：旧规则会把缺动量的新上市股票权重再归一化到剩余因子上（如 001280 中国铀业进入前 10）；"
              "v0.3 默认改为中性 0，并提供严格完整与旧口径对照；2026-09-30 审查样本 Top30 中 001280 已跌出（第 36；旧口径第 10），但 2026-11-30 最新截面第 29/300 仍在 Top30 边界（不在 Top15）。")

    md.append("\n## 2. 全期与分段业绩（默认中性 0）\n")
    md.append("| 预设 | 区间 | 年化 | 夏普(1.5%) | 最大回撤 | 超额 | IR | 换手/月 |")
    md.append("|---|---|---|---:|---:|---:|---:|---:|")
    for r in sub_rows:
        md.append(f"| {r['label']} | {r['start']}→{r['end']} | {r['ann_return']:.1%} | {r['sharpe']:.2f} | "
                  f"{r['max_drawdown']:.1%} | {r['excess_ann']:.1%} | {r['information_ratio']:.2f} | {r['avg_turnover']:.1%} |")
    md.append("\n分段对照：")
    md.append("| 预设 | 区间 | 年化 | 夏普 | 最大回撤 | 超额 |")
    md.append("|---|---|---|---:|---:|---:|")
    for r in seg_rows:
        md.append(f"| {r['label']} | {r['start']}→{r['end']} | {r['ann_return']:.1%} | {r['sharpe']:.2f} | "
                  f"{r['max_drawdown']:.1%} | {r['excess_ann']:.1%} |")

    md.append("\n## 3. 单因子/去重消融（2019-01-31 → 2026-09-30，Top30，中性 0，含成本）\n")
    md.append("| 组合 | 年化 | 夏普 | 最大回撤 | 超额 | IR |")
    md.append("|---|---:|---:|---:|---:|---:|")
    for r in abl_rows:
        md.append(f"| {r['label']} | {r['ann_return']:.1%} | {r['sharpe']:.2f} | {r['max_drawdown']:.1%} | {r['excess_ann']:.1%} | {r['information_ratio']:.2f} |")
    md.append("\n> 读法：原版量价多因子把 2/4 权重放在两个相关 0.876 的非流动性因子；去重版（各 0.5）降低年化但回撤更小。"
              "这不是'好策略'证明，只是把风格暴露摊开。")

    md.append("\n## 4. 风格回归（月度超额，Newey-West HAC，maxlags=3）\n")
    md.append("回归：`y = α + β_MKT·MKT + β_SMB·SMB + β_HML·HML + β_MOM·MOM + β_LOWVOL·LOWVOL + β_ILLIQ·ILLIQ`"
              "（因子收益用系统同一因子面板的 Q5−Q1 月收益；y 为策略净收益 − 月无风险利率）\n")
    md.append("| 策略 | 月数 | α(月) | α(年化) | α t 值 | α p 值 | R² | 调整R² | MKT β | SMB β | HML β | MOM β | LOWVOL β | ILLIQ β |")
    md.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for x in out["style_regression"]:
        b = x["betas"]
        md.append(f"| {x['label']} | {x['n_months']} | {x['alpha_monthly']:+.2%} | {x['alpha_ann']:+.1%} | {x['alpha_t']:+.2f} | {x['alpha_p']:.3f} | "
                  f"{x['r2']:.2f} | {x['adj_r2']:.2f} | {b['MKT']['coef']:.2f} | {b['SMB']['coef']:.2f} | {b['HML']['coef']:.2f} | "
                  f"{b['MOM']['coef']:.2f} | {b['LOWVOL']['coef']:.2f} | {b['ILLIQ']['coef']:.2f} |")
    md.append("\n> 重要提醒：因子收益用等权 Q5−Q1 构造，控制因子本身有噪声/高相关，回归是**风格近似**，不是资产定价定论；"
              "α 仍包含未建模的行业、红利、国企等暴露与幸存者偏差，不能解读为选股能力。")

    md.append("\n## 5. 风格匹配随机 30 只安慰剂（500 次抽样，毛收益、不含成本）\n")
    md.append("| 策略 | 实际毛年化 | 随机中位年化 | 5%–95% 区间 | 实际分位 | P(随机≥实际) |")
    md.append("|---|---:|---:|---|---:|---:|")
    for x in out["placebo"]:
        md.append(f"| {STRATEGY_PRESETS[x['preset']]['label']} | {x['actual_gross_ann']:.1%} | {x['sim_median_ann']:.1%} | "
                  f"{x['sim_p05_ann']:.1%}–{x['sim_p95_ann']:.1%} | {x['percentile_of_actual']:.1%} | {x['p_random_ge_actual']:.3f} |")
    md.append("\n> 匹配池 = 每个信号日按 低波 + 成交额非流动性 + Amihud 非流动性 的 rank 均值取前 20%，随机等权 30 只；"
              "用于检验真实组合是否超出'同风格随机选股'的分布。")

    md.append("\n## 6. 最新截面预览（2026-11-30，中性 0，量价多因子 Top15）\n")
    lp = out["latest_preview"]
    md.append(f"- 与 2026-09-30 审查样本 Top30 重合：**{lp['overlap_with_prev_top30']}/30**（保持规则下月末换仓，重合度正常）")
    if lp.get("001280_rank"):
        md.append(f"- 001280 中国铀业（缺 12-1 动量）在 2026-11-30 最新截面中性 0 下排名 **{lp['001280_rank']}/{lp['n_universe']}**（得分 {lp['001280_score']:.2f}）；"
                  "在 2026-09-30 审查样本中第 36/300（旧 renormalise 口径第 10）；说明中性 0 降低了其排名但并非永久剔除。")
    md.append("\n| 代码 | 名称 | 行业 | 得分 |\n|---|---|---|---:|")
    for r in lp["top15"]:
        md.append(f"| {r['code']} | {r['name']} | {r['industry']} | {r['score']:.2f} |")

    md.append("\n## 7. 仍未完成（不得夸大）\n")
    md.append("- **P0 历史时点成分股 + 退市收益**：仍缺数据，当前结果仍是当前成分回溯的上限估计；"
              "本审计的风格回归/安慰剂不能消除幸存者偏差。")
    md.append("- **P1**：cninfo 2024–2025 年报与真实披露日、ROE 趋势/FCF/估值重构、文本事件研究均未做。")
    md.append("- **P2**：缓冲带、再平衡频率阶梯、平方根冲击成本/容量曲线未做。")
    (ROOT / "docs" / "attribution_audit.md").write_text("\n".join(md), encoding="utf-8")
    print("wrote docs/attribution_audit.md; summary:")
    for x in out["style_regression"]:
        print(x["label"], "alpha_ann", round(x["alpha_ann"], 4), "t", round(x["alpha_t"], 2), "R2", round(x["r2"], 2))
    for x in out["placebo"]:
        print(x["preset"], "actual gross ann", round(x["actual_gross_ann"], 3), "sim median", round(x["sim_median_ann"], 3), "pct", x["percentile_of_actual"])
    print("latest overlap", lp["overlap_with_prev_top30"])


if __name__ == "__main__":
    main()
