"""Adversarial review helpers using the installed manager-distillation skill.

The skill ``who-is-the-best-manager`` (PolyForm Noncommercial) distils four
public-equity managers' methods, article quotes and quarterly top-10 holdings:
郑希 / 张坤 / 武阳 / 金梓才.  Here it is used as an independent red-team lens
for the quant system and as a "four-manager view" on a searched stock.

We deliberately do NOT copy the skill's corpus or fund data into this repo.
At runtime we call its scripts if the skill is installed; otherwise every
function degrades gracefully with an explicit "skill unavailable" message.
Research/learning use only; not investment advice; quarterly top-10 holdings
are snapshots, not complete holdings or trade timestamps.
"""
from __future__ import annotations

import os
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from . import config
from .backtest import load_factor_panel, run_backtest

SKILL_DIR = Path(
    os.environ.get("MANAGER_SKILL_DIR", str(Path.home() / ".claude" / "skills" / "who-is-the-best-manager"))
)
LICENSE_NOTE = (
    "数据来自公开季报前十大持仓与公开语料，季度快照、非逐笔；"
    "who-is-the-best-manager 为 PolyForm Noncommercial 许可，仅用于个人学习研究，非投资建议。"
)

MANAGERS = {
    "郑希": {
        "firm": "易方达",
        "label": "景气拼接 / 周期定位 / ROE 低位弹性",
        "lens": "产业景气周期在什么位置？涨价/通胀从哪来？盈利是否在低位修复？",
        "red_team_question": "你的组合是否真的理解产业周期，还是只在做统计上的价格追随？",
    },
    "张坤": {
        "firm": "易方达",
        "label": "价值投资 / 优质企业长持 / 极低换手",
        "lens": "生意模式、护城河、长期 ROE 能否维持？算不算得过私有化这笔账？",
        "red_team_question": "月月调仓、买一篮子统计高分股，是否在赚短期博弈的钱而不是长期复利？",
    },
    "武阳": {
        "firm": "易方达",
        "label": "产业周期中锚定成长 / AI 算力等成长方向 / 集中",
        "lens": "产业趋势与需求是否真实、竞争格局是否清晰？是否在成长主航道？",
        "red_team_question": "组合是否错过真正有确定性的产业成长，只是在传统因子中打转？",
    },
    "金梓才": {
        "firm": "财通",
        "label": "景气度投资 / 行业中观配置轮动 / 高换手",
        "lens": "当前景气度最高、增速最快的赛道是什么？量价齐升的弹性环节在哪？",
        "red_team_question": "因子打分是否捕捉到了行业景气和轮动？换手是纪律还是噪声交易？",
    },
}


def skill_available() -> bool:
    return (SKILL_DIR / "scripts" / "consult.py").exists() and (SKILL_DIR / "scripts" / "sector_lens.py").exists()


SENSITIVE_ENV_TOKENS = ("TOKEN", "KEY", "SECRET", "PASSWORD", "PASSWD", "AUTH", "CREDENTIAL", "SESSION")
SENSITIVE_ENV_PREFIXES = ("ANTHROPIC_", "OPENAI_", "AWS_", "AZURE_", "GOOGLE_", "GCP_", "GITHUB_", "GH_", "HF_")


def sanitized_skill_env(base: dict | None = None) -> dict:
    """Environment for third-party skill subprocesses: drop credentials/tokens (least privilege)."""
    src = dict(os.environ if base is None else base)
    env: dict = {}
    for k, v in src.items():
        ku = k.upper()
        if ku.startswith(SENSITIVE_ENV_PREFIXES) or any(tok in ku for tok in SENSITIVE_ENV_TOKENS):
            continue
        env[k] = v
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return env


def run_skill_script(script: str, args: list[str], timeout: int = 40) -> str:
    """Run a manager-skill script with UTF-8 output; return text or an error note."""
    path = SKILL_DIR / "scripts" / script
    if not path.exists():
        return ""
    env = sanitized_skill_env()
    try:
        proc = subprocess.run(
            [sys.executable, str(path), *[str(a) for a in args]],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, env=env,
        )
        out = (proc.stdout or "").strip()
        if proc.returncode != 0 and not out:
            return f"（skill 脚本返回码 {proc.returncode}）"
        return out
    except subprocess.TimeoutExpired:
        return "（skill 脚本超时）"
    except Exception as exc:  # noqa: BLE001
        return f"（skill 调用失败：{type(exc).__name__}）"


@lru_cache(maxsize=64)
def consult_stock(name: str) -> str:
    """Four-manager evidence sheet for one stock/theme (returns Markdown)."""
    if not skill_available():
        return "未检测到 who-is-the-best-manager skill，无法生成四经理视角。"
    return run_skill_script("consult.py", [name])


@lru_cache(maxsize=64)
def sector_lens(name: str) -> str:
    if not skill_available():
        return "未检测到 who-is-the-best-manager skill。"
    return run_skill_script("sector_lens.py", [name])


def _latest_factor_snapshot(panel: pd.DataFrame) -> tuple[pd.DataFrame, pd.Timestamp | None, int | None]:
    """Last date with fundamental coverage + which annual report year it uses."""
    cols = [c for c in ["quality_roa", "value_inv_tobinq", "low_leverage", "small_size"] if c in panel.columns]
    if not cols:
        return pd.DataFrame(), None, None
    d = panel.dropna(subset=cols, how="all")
    if d.empty:
        return pd.DataFrame(), None, None
    # Prefer the latest date where all four are available.
    full = panel.dropna(subset=cols)
    use = full if not full.empty else d
    last = use["date"].max()
    last_ts = pd.Timestamp(last)
    report_year = last_ts.year - 1 if last_ts.month >= 5 else last_ts.year - 2
    return use[use["date"] == last].set_index("code"), last, int(report_year)


def review_metrics(preset: str = "price_trend", top_n: int = 30,
                   start: str = "2019-01-31", end: str = "2026-09-30",
                   panel: pd.DataFrame | None = None, *,
                   authorize_oos: bool = False) -> dict:
    """Quantitative evidence pack aligned with the four manager lenses.

    Windows ending after 2024-12-31 require ``authorize_oos=True`` (logged by
    the governance OOS gate in backtest.run_backtest).
    """
    if panel is None:
        panel = load_factor_panel()
    res = run_backtest(
        preset=preset, top_n=top_n, start=start, end=end, panel=panel,
        authorize_oos=authorize_oos, purpose="adversarial_review", source="adversarial",
    )
    m = res.metrics
    latest = res.latest_holdings.copy()
    top5 = float(latest.head(5)["weight"].sum()) if len(latest) else np.nan
    top10 = float(latest.head(10)["weight"].sum()) if len(latest) else np.nan
    # Industry concentration (HHI) and largest industry weight.
    if len(latest) and latest["industry"].notna().any():
        ind_w = latest.groupby("industry")["weight"].sum()
        hhi = float((ind_w ** 2).sum())
        top_ind = str(ind_w.idxmax())
        top_ind_w = float(ind_w.max())
    else:
        hhi, top_ind, top_ind_w = np.nan, "", np.nan
    # Fundamental profile of latest holdings: use the last cross-section with
    # fundamental fields, report coverage and missing industries explicitly
    # (the source panel does not cover financial firms, so this can be biased).
    snap, snap_date, report_year = _latest_factor_snapshot(panel)
    profile = {}
    if not snap.empty:
        all_codes = latest["code"].astype(str).tolist()
        codes = [c for c in all_codes if c in snap.index]
        missing_codes = [c for c in all_codes if c not in snap.index]
        missing_industries = sorted(set(latest.loc[latest["code"].astype(str).isin(missing_codes), "industry"].dropna().astype(str)))
        # Field-wise coverage: banks/brokers have ROA/leverage but miss small_size,
        # so the four-field complete-case mean (22/30 in the latest review sample) is NOT the portfolio mean.
        date_df = panel[pd.to_datetime(panel["date"]) == pd.Timestamp(snap_date)].drop_duplicates("code").set_index("code")
        field_meta = {
            "quality_roa": "ROA", "value_inv_tobinq": "1/托宾Q",
            "low_leverage": "低杠杆", "small_size": "小市值",
        }
        fields = {}
        for col, label in field_meta.items():
            if col not in date_df.columns:
                continue
            vals = pd.to_numeric(date_df.reindex(all_codes)[col], errors="coerce").dropna()
            fields[col] = {
                "label": label, "n": int(len(vals)), "n_total": int(len(all_codes)),
                "mean": float(vals.mean()) if len(vals) else np.nan,
                "median": float(vals.median()) if len(vals) else np.nan,
            }
        if codes:
            sub = snap.loc[codes]
            profile = {
                "cross_section_date": str(pd.Timestamp(snap_date).date()),
                "annual_report_year": report_year,
                "n_covered": len(codes),
                "n_total": len(all_codes),
                "coverage": len(codes) / max(len(all_codes), 1),
                "missing_codes": missing_codes,
                "missing_industries": missing_industries,
                "fields": fields,
                "roa_mean": float(sub["quality_roa"].mean()) if "quality_roa" in sub else np.nan,
                "inv_tobinq_mean": float(sub["value_inv_tobinq"].mean()) if "value_inv_tobinq" in sub else np.nan,
                "low_leverage_mean": float(sub["low_leverage"].mean()) if "low_leverage" in sub else np.nan,
            }
    annual_turnover = float(m["avg_turnover"] * 12.0)
    holding_months = float(1.0 / m["avg_turnover"]) if m["avg_turnover"] and m["avg_turnover"] > 0 else np.nan
    return {
        "preset": preset,
        "preset_label": res.preset_label,
        "start": m["start"],
        "end": m["end"],
        "ann_return": m["ann_return"],
        "ann_vol": m["ann_vol"],
        "sharpe": m["sharpe"],
        "max_drawdown": m["max_drawdown"],
        "excess_ann": m["excess_ann"],
        "information_ratio": m["information_ratio"],
        "monthly_win_rate": m["monthly_win_rate"],
        "monthly_beat_rate": m["monthly_beat_rate"],
        "avg_turnover_monthly": m["avg_turnover"],
        "annualized_turnover": annual_turnover,
        "implied_holding_months": holding_months,
        "avg_holdings": m["avg_holdings"],
        "top5_weight": top5,
        "top10_weight": top10,
        "industry_hhi": hhi,
        "top_industry": top_ind,
        "top_industry_weight": top_ind_w,
        "n_holdings_latest": int(len(latest)),
        "latest_signal": str(res.periods.iloc[-1]["signal_date"].date()),
        "latest_exec": str(res.periods.iloc[-1]["exec_date"].date()),
        "fundamental_profile": profile,
        "latest_holdings": latest[["code", "name", "industry", "score", "weight"]].copy(),
        "metrics": m,
    }


def build_evidence_markdown(preset: str = "price_trend", end: str = "2026-09-30", *,
                            authorize_oos: bool = False) -> str:
    """Markdown evidence pack shown on the 对抗审查 page (auto-computed)."""
    try:
        ev = review_metrics(preset=preset, end=end, authorize_oos=authorize_oos)
    except Exception as exc:  # noqa: BLE001
        return f"证据包生成失败：{exc!r}"
    m = ev["metrics"]
    fp = ev.get("fundamental_profile") or {}
    if fp:
        fields = fp.get("fields") or {}
        roa_f = fields.get("quality_roa", {})
        roa_txt = (
            f"ROA 可得 {roa_f.get('n')}/{roa_f.get('n_total')} 均值 {roa_f.get('mean', float('nan')):.3f}"
            f"（中位 {roa_f.get('median', float('nan')):.3f}）"
            if roa_f else "ROA 无覆盖"
        )
        fp_text = (
            f"截面 {fp['cross_section_date']}（按滞后规则 = {fp['annual_report_year']} 年报）；{roa_txt}；"
            f"四字段齐全 {fp['n_covered']}/{fp['n_total']}（该子集 ROA 均值 {fp['roa_mean']:.3f}、1/托宾Q {fp['inv_tobinq_mean']:.2f}）；"
            f"缺失行业：{'、'.join(fp['missing_industries']) if fp['missing_industries'] else '无'}；仅覆盖子集，不代表全组合"
        )
    else:
        fp_text = "无可用基本面覆盖"
    lines = [
        "# 对抗审查证据包（系统自动计算）",
        "",
        f"- 组合：**{ev['preset_label']}**（`{preset}`），区间 {ev['start']} → {ev['end']}",
        f"- 审查样本：信号日 {ev['latest_signal']}，成交日 {ev['latest_exec']}，持仓 {ev['n_holdings_latest']} 只"
        "（回测区间末端持仓，不是今天实时持仓；最新可执行截面见预测页 2026-11-30 排序）",
        f"- 年化收益 {ev['ann_return']:.1%}；年化波动 {ev['ann_vol']:.1%}；夏普(rf={m.get('risk_free_rate', config.RISK_FREE_RATE):.1%}) {ev['sharpe']:.2f}；"
        f"最大回撤 {ev['max_drawdown']:.1%}；相对沪深300全收益超额 {ev['excess_ann']:.1%}；IR {ev['information_ratio']:.2f}",
        f"- 基准：{m.get('benchmark_index', '')}；成本 {m.get('cost_bps', 0):.0f}bp 单边 + 卖出印花税 {m.get('stamp_bps', 0):.0f}bp",
        f"- 月度换手 {ev['avg_turnover_monthly']:.1%}（≈年化 {ev['annualized_turnover']:.1f} 倍）；隐含平均持有 {ev['implied_holding_months']:.1f} 个月",
        f"- 审查样本集中度：前 5 大 {ev['top5_weight']:.1%}，前 10 大 {ev['top10_weight']:.1%}；行业 HHI {ev['industry_hhi']:.3f}；"
        f"最大行业 {ev['top_industry']}（{ev['top_industry_weight']:.1%}）",
        "",
        "## 四个红队镜头会用到的数字",
        "",
        "| 经理 | 关心什么 | 与系统相关的证据 |",
        "|---|---|---|",
        f"| 张坤（长持/低换手） | 换手、持有期、质量/估值、集中 | 年化换手 ≈ {ev['annualized_turnover']:.1f} 倍；隐含持有 ≈ {ev['implied_holding_months']:.1f} 个月；"
        f"平均持仓 {ev['avg_holdings']:.0f} 只；基本面画像（覆盖子集）：{fp_text} |",
        f"| 郑希（景气/周期） | 产业景气、ROE 低位修复、组合是否理解周期 | 行业 HHI {ev['industry_hhi']:.3f}，最大行业 {ev['top_industry']} 占比 {ev['top_industry_weight']:.1%}；"
        f"系统仅用横截面因子，无产业景气/盈利修正数据 |",
        "| 武阳（成长确定性） | 是否在科技/高端制造等成长主航道、是否理解技术路径 | 组合暴露由因子决定；最新持仓行业见上；系统缺少产业研究/竞争格局数据 |",
        f"| 金梓才（景气轮动） | 行业景气比较、轮动、量价齐升弹性 | 每月调仓、换手 {ev['avg_turnover_monthly']:.1%}/月；系统无行业中观景气评分，只有价格/成交/财务因子 |",
        "",
        "## 审查样本持仓（期末，前 15）",
        "",
        "| 代码 | 名称 | 行业 | 得分 | 权重 |",
        "|---|---|---|---:|---:|",
    ]
    for _, r in ev["latest_holdings"].head(15).iterrows():
        lines.append(f"| {r['code']} | {r['name']} | {r['industry']} | {r['score']:.2f} | {r['weight']:.1%} |")
    lines += ["", "> " + LICENSE_NOTE, "> 仅为研究学习辅助，不构成投资建议。"]
    return "\n".join(lines)


def load_saved_report() -> str:
    for name in ("adversarial_review_page.md", "adversarial_review.md", "adversarial_review_2026-12-24.md"):
        p = config.PROJECT_ROOT / "docs" / name
        if p.exists():
            return p.read_text(encoding="utf-8")
    return ""
