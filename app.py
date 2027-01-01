"""FinText Quant Lab — local Streamlit research terminal.

Run:
    .venv/Scripts/python.exe -m streamlit run app.py --server.port 8501
"""
from __future__ import annotations

import html
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from fintext_quant import (  # noqa: E402
    adversarial,
    analysis,
    config,
    data_store,
    prediction,
    realtime,
    registry,
    rules,
    search,
    status,
)
from fintext_quant.audit import audit_to_frame  # noqa: E402
from fintext_quant.backtest import (  # noqa: E402
    BacktestResult,
    composite_scores,
    cost_sensitivity,
    load_factor_panel,
    run_backtest,
)
from fintext_quant.factors import FACTOR_COLUMNS, FACTOR_META, category_counts  # noqa: E402
from fintext_quant.price_panel import load_price_matrices  # noqa: E402
from fintext_quant.strategies import STRATEGY_PRESETS  # noqa: E402

DEFAULT_CAPITAL = float(rules.load_market_rules()["demo"]["default_capital_cny"])
LIMIT_UP_TOL = float(rules.load_market_rules()["market"]["price_limit_rules"]["limit_up_tolerance_abs"])

# ---------------------------------------------------------------------------
# Palette & CSS
# ---------------------------------------------------------------------------
BG = "#0b1220"
CARD = "#111a2e"
BLUE = "#4f8cff"
CYAN = "#22d3ee"
GREEN = "#22c55e"
RED = "#ef4444"
AMBER = "#f59e0b"
PURPLE = "#a78bfa"
PINK = "#f472b6"
MUTED = "#94a3b8"
TEXT = "#e6edf7"
GRID = "rgba(148,163,184,0.08)"

PLOTLY_CONFIG = {"displayModeBar": False, "scrollZoom": False}
QUANTILE_COLORS = ["#3b82f6", "#22d3ee", "#22c55e", "#f59e0b", "#f43f5e"]

PERIODS = {
    "全样本 · 2019–2024（含已观察 2024）": ("2019-01-31", "2024-12-31"),
    "样本内草案 · 2019–2023": ("2019-01-31", "2023-12-31"),
    "2024 · 已观察（污染，非干净 OOS）": ("2024-01-31", "2024-12-31"),
    "准样本外 · 2019–2026: 量价（需授权）": ("2019-01-31", "2026-09-30"),
    "准样本外 · 2024–2026: 量价（需授权）": ("2024-01-31", "2026-09-30"),
    # Backtest-safe windows: realized holding period ends on/before 2024-12-31 (no OOS authorization)
    "预注册草案 · 2019–2023（持有至 2024-02）": ("2019-01-31", "2023-12-31"),
    "2024 · 信号至 2024-10（持有至 2024-12）": ("2024-01-31", "2024-10-31"),
    # Requires authorization: realized holding period reads 2025+ prices
    "全样本 · 2019–2024（持有至 2025-02，需授权）": ("2019-01-31", "2024-12-31"),
}
LEGACY_PERIOD_OPTIONS = [
    "全样本 · 2019–2024（含已观察 2024）",
    "样本内草案 · 2019–2023",
    "2024 · 已观察（污染，非干净 OOS）",
]
BT_SAFE_OPTIONS = [
    "预注册草案 · 2019–2023（持有至 2024-02）",
    "2024 · 信号至 2024-10（持有至 2024-12）",
]
BT_AUTH_OPTIONS = [
    "全样本 · 2019–2024（持有至 2025-02，需授权）",
    "准样本外 · 2019–2026: 量价（需授权）",
    "准样本外 · 2024–2026: 量价（需授权）",
]
MISSING_POLICIES = {
    "zero": "中性 0（默认）",
    "strict": "严格完整",
    "renormalise": "权重重归一（旧）",
}

PAGES = ["总览", "智能搜索", "行情中心", "实时行情", "因子实验室", "策略回测", "预测信号", "对抗审查", "文本因子", "模拟交易", "系统状态", "方法与数据"]

CSS = """
<style>
html, body, [class*="css"] { font-family: "Segoe UI", "Microsoft YaHei", "PingFang SC", sans-serif; }
.stApp, [data-testid="stAppViewContainer"] {
    background:
        radial-gradient(circle at 15% -10%, rgba(37, 99, 235, 0.20), transparent 38%),
        radial-gradient(circle at 90% 0%, rgba(34, 211, 238, 0.08), transparent 40%),
        #0b1220;
}
header[data-testid="stHeader"] { display: none; }
[data-testid="stToolbar"] { display: none; }
.block-container { padding-top: 1.1rem; padding-bottom: 2rem; max-width: 1500px; }
section[data-testid="stSidebar"] { background: #0a101d; border-right: 1px solid rgba(148,163,184,0.12); }
section[data-testid="stSidebar"] > div:first-child { padding-top: 1.2rem; }
h1, h2, h3, h4 { color: #e6edf7 !important; letter-spacing: -0.02em; }
p, li, label, span { color: #cbd5e1; }
a { color: #7dd3fc; }
.stRadio > div { gap: 0.2rem; }
section[data-testid="stSidebar"] div[role="radiogroup"] > label {
    padding: 9px 12px; border-radius: 10px; margin-bottom: 2px; transition: background .15s;
}
section[data-testid="stSidebar"] div[role="radiogroup"] > label:hover { background: rgba(79,140,255,0.10); }
section[data-testid="stSidebar"] div[role="radiogroup"] input:checked + div p { color: #7dd3fc; font-weight: 600; }
.side-brand { padding: 4px 4px 18px 4px; }
.side-logo { font-size: 22px; font-weight: 800; color: #e6edf7; letter-spacing: -0.03em; }
.side-logo span { color: #4f8cff; }
.side-tag { font-size: 11px; color: #64748b; letter-spacing: 0.12em; text-transform: uppercase; margin-top: 4px; }
.side-card { margin-top: 16px; padding: 12px 14px; border-radius: 12px; background: rgba(17,26,46,0.9); border: 1px solid rgba(148,163,184,0.12); }
.side-status { font-size: 12px; color: #cbd5e1; font-weight: 600; }
.dot { display: inline-block; width: 7px; height: 7px; border-radius: 50%; background: #22c55e; margin-right: 7px; box-shadow: 0 0 10px rgba(34,197,94,.8); }
.side-meta { font-size: 11px; color: #64748b; line-height: 1.7; margin-top: 8px; }
.page-header { margin-bottom: 18px; padding-top: 4px; }
.eyebrow { font-size: 10px; letter-spacing: 0.18em; color: #4f8cff; font-weight: 700; margin-bottom: 5px; }
.page-title { font-size: 30px; font-weight: 800; color: #e6edf7; letter-spacing: -0.03em; line-height: 1.15; }
.page-sub { font-size: 13px; color: #94a3b8; margin-top: 6px; }
.pill-row { margin-top: 10px; display: flex; flex-wrap: wrap; gap: 6px; }
.pill { display: inline-block; font-size: 11px; color: #93c5fd; background: rgba(79,140,255,0.10); border: 1px solid rgba(79,140,255,0.22); border-radius: 999px; padding: 3px 10px; }
.section-title { font-size: 14px; font-weight: 700; color: #e2e8f0; margin: 4px 0 2px 0; }
.section-sub { font-size: 11px; color: #64748b; margin-bottom: 6px; }
.kpi-card { padding: 15px 17px; border-radius: 14px; background: linear-gradient(145deg, rgba(17,26,46,0.97), rgba(12,19,35,0.97)); border: 1px solid rgba(148,163,184,0.14); box-shadow: 0 6px 24px rgba(0,0,0,0.18); min-height: 100px; }
.kpi-label { font-size: 11px; color: #6b7a90; letter-spacing: 0.04em; margin-bottom: 6px; }
.kpi-value { font-size: 25px; font-weight: 800; color: #e6edf7; letter-spacing: -0.03em; line-height: 1.1; }
.kpi-delta { font-size: 12px; margin-top: 5px; font-weight: 600; }
.kpi-delta.pos { color: #4ade80; } .kpi-delta.neg { color: #f87171; } .kpi-delta.neutral { color: #94a3b8; }
.kpi-hint { font-size: 10px; color: #64748b; margin-top: 4px; line-height: 1.4; }
.note-box { padding: 12px 15px; border-radius: 12px; background: rgba(245,158,11,0.07); border: 1px solid rgba(245,158,11,0.22); color: #fcd34d; font-size: 12px; line-height: 1.65; }
.info-card { padding: 14px 16px; border-radius: 14px; background: rgba(17,26,46,0.9); border: 1px solid rgba(148,163,184,0.14); margin-bottom: 10px; }
.info-label { font-size: 10px; letter-spacing: 0.08em; color: #64748b; text-transform: uppercase; }
.info-value { font-size: 13px; color: #e2e8f0; font-weight: 600; margin-top: 2px; }
.info-desc { font-size: 12px; color: #94a3b8; margin-top: 8px; line-height: 1.6; }
.chip { display: inline-block; margin: 3px; padding: 3px 9px; border-radius: 999px; font-size: 11px; color: #a5b4fc; background: rgba(99,102,241,0.10); border: 1px solid rgba(99,102,241,0.22); }
.chip.alt { color: #67e8f9; background: rgba(34,211,238,0.08); border-color: rgba(34,211,238,0.22); }
.footer-note { margin-top: 28px; padding-top: 12px; border-top: 1px solid rgba(148,163,184,0.12); font-size: 11px; color: #475569; line-height: 1.7; }
.stDataFrame { border-radius: 10px; }
[data-testid="stExpander"] { border-color: rgba(148,163,184,0.12); }
div[data-testid="stCaptionContainer"] { color: #64748b; }
</style>
"""


# ---------------------------------------------------------------------------
# Cached data access
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def get_universe() -> pd.DataFrame:
    return data_store.load_universe()


@st.cache_data(show_spinner=False)
def get_prices() -> pd.DataFrame:
    return data_store.load_prices()


@st.cache_data(show_spinner=False)
def get_index() -> pd.DataFrame:
    return data_store.load_index()


@st.cache_data(show_spinner=False)
def get_panel() -> pd.DataFrame:
    return data_store.load_panel()


@st.cache_data(show_spinner=False)
def get_factor_panel() -> pd.DataFrame:
    return load_factor_panel()


@st.cache_data(show_spinner=False)
def get_summary(start: str, end: str) -> pd.DataFrame:
    return analysis.factor_summary_table(get_factor_panel(), start, end)


@st.cache_data(show_spinner=False)
def get_ic(factor: str, start: str, end: str) -> pd.Series:
    return analysis.ic_series(get_factor_panel(), factor, start, end)


@st.cache_data(show_spinner=False)
def get_quantile(factor: str, start: str, end: str) -> pd.DataFrame:
    return analysis.quantile_returns(get_factor_panel(), factor, start, end)


@st.cache_data(show_spinner=False)
def get_corr(start: str, end: str) -> pd.DataFrame:
    return analysis.factor_correlation(get_factor_panel(), start, end)


@st.cache_data(show_spinner=False)
def get_audit(start: str, end: str) -> pd.DataFrame:
    panel = get_factor_panel()
    corr = analysis.factor_correlation(panel, start, end)
    return analysis.factor_audit(panel, start, end, corr)


@st.cache_data(show_spinner=False)
def get_backtest(preset: str, top_n: int, start: str, end: str, cost_bps: float,
                 min_amount: float = 0.0, missing: str = "zero",
                 authorize_oos: bool = False, purpose: str = "ui_exploration") -> BacktestResult:
    return run_backtest(preset, top_n=top_n, start=start, end=end, cost_bps=cost_bps,
                        min_amount=min_amount, missing=missing, authorize_oos=authorize_oos,
                        hypothesis_id="EXPLORATORY", purpose=purpose, source="ui_backtest")


@st.cache_data(show_spinner=False)
def get_cost_sensitivity(preset: str, top_n: int, start: str, end: str,
                         min_amount: float = 0.0, missing: str = "zero",
                         authorize_oos: bool = False) -> pd.DataFrame:
    return cost_sensitivity(preset, top_n=top_n, start=start, end=end,
                            min_amount=min_amount, missing=missing,
                            authorize_oos=authorize_oos, hypothesis_id="EXPLORATORY",
                            source="ui_cost_sensitivity")


@st.cache_data(ttl=600, show_spinner=False)
def get_market_model() -> dict:
    return prediction.market_direction_model(use_live=True)


@st.cache_data(ttl=300, show_spinner=False)
def get_search_results(query: str, limit: int = 30) -> pd.DataFrame:
    return search.search_securities(query, limit=limit)


@st.cache_data(ttl=30, show_spinner=False)
def get_asset_quote(symbol: str) -> pd.DataFrame:
    return realtime.fetch_quotes([symbol])


@st.cache_data(ttl=30, show_spinner=False)
def get_fund_quotes(codes: tuple[str, ...]) -> pd.DataFrame:
    return search.fetch_fund_quotes(list(codes))


@st.cache_data(ttl=600, show_spinner=False)
def get_fund_history(code: str, days: int = 180) -> pd.DataFrame:
    return search.fetch_fund_nav_history(code, days=days)


@st.cache_data(show_spinner=False)
def get_stock_history(code: str) -> pd.DataFrame:
    return search.load_stock_history(code)


@st.cache_data(ttl=3600, show_spinner=False)
def get_manager_consult(name: str) -> str:
    return adversarial.consult_stock(name)


@st.cache_data(ttl=120, show_spinner=False)
def get_status() -> dict:
    return status.data_status()


@st.cache_data(show_spinner=False)
def get_experiments() -> list[dict]:
    return status.load_experiments()


@st.cache_data(show_spinner=False)
def get_trials() -> list[dict]:
    return registry.load_trials()


def oos_display_authorized() -> bool:
    """Human consent checkbox in the sidebar; gates optional quasi-OOS displays."""
    return bool(st.session_state.get("oos_display_consent", False))


@st.cache_data(show_spinner=False)
def get_governance_meta() -> dict:
    pol = rules.load_research_policy()
    return {
        "rules_version": rules.market_rules_version(),
        "policy_version": rules.policy_version(),
        "locked_after": pol["oos_gate"]["locked_after"],
        "launch_status": registry.launch_status(None)["launch_status"],
        "market_rules_review_status": registry.launch_status(None)["market_rules_review_status"],
        "research_policy_review_status": registry.launch_status(None)["research_policy_review_status"],
    }


@st.cache_data(show_spinner=False)
def get_evidence_markdown(preset: str, end: str, authorize_oos: bool = False) -> str:
    return adversarial.build_evidence_markdown(preset=preset, end=end, authorize_oos=authorize_oos)


@st.cache_data(show_spinner=False)
def get_review_metrics(preset: str, start: str, end: str, authorize_oos: bool = False) -> dict:
    return adversarial.review_metrics(preset=preset, start=start, end=end, authorize_oos=authorize_oos)


@st.cache_data(show_spinner=False)
def get_latest_signal() -> tuple[pd.Timestamp, pd.DataFrame]:
    fp = get_factor_panel()
    latest = pd.Timestamp(fp["date"].max())
    d = fp[fp["date"] == latest].copy()
    score = composite_scores(d, STRATEGY_PRESETS["price_trend"]["weights"])
    d = d.set_index("code")
    d["score"] = score
    d = d.reset_index().dropna(subset=["score"]).sort_values("score", ascending=False).reset_index(drop=True)
    return latest, d


@st.cache_data(show_spinner=False)
def get_snapshot() -> pd.DataFrame:
    """Latest cross-sectional snapshot from total-return matrices."""
    pm = load_price_matrices()
    if len(pm.calendar) < 21:
        return pd.DataFrame()
    last = pm.tr.iloc[-1]
    prev1 = pm.tr.iloc[-2]
    prev20 = pm.tr.iloc[-21]
    out = pd.DataFrame({
        "code": pm.tr.columns.astype(str),
        "close": pm.close.iloc[-1].values,
        "ret_1d": (last / prev1 - 1.0).values,
        "ret_20d": (last / prev20 - 1.0).values,
    })
    uni = get_universe().set_index("code")
    out["name"] = out["code"].map(uni["name"])
    out["industry"] = out["code"].map(uni["industry_name"])
    out["date"] = pm.calendar[-1]
    return out


@st.cache_data(ttl=4, show_spinner=False)
def get_realtime_quotes() -> pd.DataFrame:
    uni = get_universe()
    symbols = [realtime.to_tencent_symbol(o) for o in uni["order_book_id"]]
    q = realtime.fetch_quotes(symbols)
    if q.empty:
        return q
    info = uni.set_index("code")[["name", "industry_name"]]
    q["code"] = q["code"].astype(str).str.zfill(6)
    q["name"] = q["name"].fillna(q["code"].map(info["name"]))
    q["industry"] = q["code"].map(info["industry_name"])
    return q


@st.cache_data(ttl=4, show_spinner=False)
def get_realtime_indices() -> pd.DataFrame:
    return realtime.fetch_indices()


# ---------------------------------------------------------------------------
# UI helpers
# ---------------------------------------------------------------------------
def page_header(title: str, subtitle: str, pills: list[str] | None = None) -> None:
    pills_html = "".join(f'<span class="pill">{html.escape(p)}</span>' for p in (pills or []))
    st.markdown(
        f'<div class="page-header"><div class="eyebrow">FINTEXT QUANT LAB · QUANT RESEARCH TERMINAL</div>'
        f'<div class="page-title">{html.escape(title)}</div>'
        f'<div class="page-sub">{html.escape(subtitle)}</div>'
        f'<div class="pill-row">{pills_html}</div></div>',
        unsafe_allow_html=True,
    )


def section_title(title: str, sub: str = "") -> None:
    st.markdown(
        f'<div class="section-title">{html.escape(title)}</div>'
        + (f'<div class="section-sub">{html.escape(sub)}</div>' if sub else ""),
        unsafe_allow_html=True,
    )


def kpi_html(label: str, value: str, delta: str | None = None,
             tone: str = "neutral", hint: str | None = None) -> str:
    delta_html = f'<div class="kpi-delta {tone}">{html.escape(delta)}</div>' if delta else ""
    hint_html = f'<div class="kpi-hint">{html.escape(hint)}</div>' if hint else ""
    return (
        f'<div class="kpi-card"><div class="kpi-label">{html.escape(label)}</div>'
        f'<div class="kpi-value">{html.escape(value)}</div>'
        f'{delta_html}{hint_html}</div>'
    )


def render_kpis(items: list[dict]) -> None:
    cols = st.columns(len(items), gap="small")
    for col, item in zip(cols, items):
        with col:
            st.markdown(kpi_html(**item), unsafe_allow_html=True)


def fmt_pct(x: float, digits: int = 1) -> str:
    if x is None or not np.isfinite(x):
        return "—"
    return f"{x * 100:.{digits}f}%"


def fmt_num(x: float, digits: int = 2) -> str:
    if x is None or not np.isfinite(x):
        return "—"
    return f"{x:,.{digits}f}"


def style_fig(fig: go.Figure, height: int = 360, legend: bool = True) -> go.Figure:
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Segoe UI, Microsoft YaHei, sans-serif", color="#cbd5e1", size=12),
        margin=dict(l=10, r=10, t=24 if legend else 14, b=10),
        height=height,
        showlegend=legend,
        hoverlabel=dict(bgcolor="#0f172a", bordercolor="rgba(148,163,184,0.35)",
                        font=dict(color="#e2e8f0", size=12)),
    )
    if legend:
        fig.update_layout(legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left",
                                      x=0, bgcolor="rgba(0,0,0,0)",
                                      font=dict(color="#cbd5e1", size=11)))
    fig.update_xaxes(showgrid=False, zeroline=False, linecolor="rgba(148,163,184,0.18)",
                     tickfont=dict(color="#94a3b8"))
    fig.update_yaxes(gridcolor=GRID, zeroline=False, linecolor="rgba(148,163,184,0.18)",
                     tickfont=dict(color="#94a3b8"))
    return fig


def disclaimer() -> None:
    st.markdown(
        f'<div class="footer-note">FinText Quant Lab v{config.APP_VERSION} · 仅供学习研究，不构成任何投资建议。'
        ' 数据来源：巨潮资讯年报文本（既有研究面板）、RQAlpha 数据包（行情/指数/全收益基准 H00300）、'
        '腾讯公开行情（实时快照/基金净值）、天天基金/东方财富公开净值历史；who-is-the-best-manager 仅作研究学习辅助（非商用）。'
        ' 回测使用当前沪深 300 成分股回溯，存在幸存者偏差；不代表真实可交易收益。</div>',
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Real-time components (Tencent public quote endpoint)
# ---------------------------------------------------------------------------
def _f2(x) -> str:
    return f"{x:,.2f}" if x is not None and pd.notna(x) else "—"


@st.fragment(run_every="5s")
def live_quote_strip(order_book_id: str) -> None:
    try:
        q = realtime.fetch_quotes([realtime.to_tencent_symbol(order_book_id)])
    except Exception:
        q = pd.DataFrame()
    if q.empty or pd.isna(q.iloc[0].get("price")):
        st.caption("实时行情暂不可用（腾讯行情接口无响应）")
        return
    r = q.iloc[0]
    up = float(r["pct"]) >= 0 if pd.notna(r["pct"]) else True
    color = "#4ade80" if up else "#f87171"
    ts = r["timestamp"].strftime("%H:%M:%S") if pd.notna(r["timestamp"]) else "—"
    amt = float(r["amount_wan"]) / 10000.0 if pd.notna(r["amount_wan"]) else np.nan
    st.markdown(
        f'<div class="info-card" style="padding:10px 14px; display:flex; flex-wrap:wrap; gap:16px; align-items:baseline;">'
        f'<span style="font-size:11px;color:#22d3ee;letter-spacing:.08em;">● LIVE · 实时行情（腾讯）</span>'
        f'<span style="font-size:20px;font-weight:800;color:#e6edf7;">{_f2(r["price"])}</span>'
        f'<span style="font-size:13px;font-weight:700;color:{color};">{float(r["pct"]):+.2f}%</span>'
        f'<span style="font-size:11px;color:#94a3b8;">今开 {_f2(r["open"])} · 最高 {_f2(r["high"])} · 最低 {_f2(r["low"])} · 成交额 {_f2(amt)} 亿 · 换手 {_f2(r["turnover"])}%</span>'
        f'<span style="font-size:10px;color:#64748b;margin-left:auto;">{ts} 更新 · 每 5 秒刷新 · 非交易时段为最近收盘</span>'
        f'</div>',
        unsafe_allow_html=True,
    )


@st.fragment(run_every="5s")
def realtime_board() -> None:
    quotes = get_realtime_quotes()
    idxq = get_realtime_indices()
    if quotes.empty:
        st.warning("实时行情接口暂时无响应。可以稍后刷新，或查看「行情中心」的最近收盘数据。")
        return
    q = quotes[quotes["price"].notna() & (quotes["price"] > 0)].copy()
    if q.empty:
        st.warning("实时行情无有效数据。")
        return
    idx_map = idxq.set_index("symbol") if not idxq.empty else pd.DataFrame()

    def _idx(sym: str):
        if not idx_map.empty and sym in idx_map.index:
            return idx_map.loc[sym]
        return None

    hs = _idx("sh000300")
    sh = _idx("sh000001")
    items = []
    for label, row in [("沪深300", hs), ("上证指数", sh)]:
        if row is not None:
            pct = float(row["pct"])
            items.append({
                "label": label, "value": _f2(row["price"]),
                "delta": f"{pct:+.2f}%", "tone": "pos" if pct >= 0 else "neg",
                "hint": "实时指数 · 腾讯行情",
            })
        else:
            items.append({"label": label, "value": "—"})
    up = int((q["pct"] > 0).sum())
    down = int((q["pct"] < 0).sum())
    flat = int(len(q) - up - down)
    lu = int((q["price"] >= q["limit_up"] - LIMIT_UP_TOL).sum())
    ld = int((q["price"] <= q["limit_down"] + LIMIT_UP_TOL).sum())
    avg_pct = float(q["pct"].mean())
    items += [
        {"label": "涨跌家数", "value": f"{up} / {down}", "hint": f"上涨 / 下跌 · 平盘 {flat}",
         "delta": "涨多跌少" if up >= down else "跌多涨少", "tone": "pos" if up >= down else "neg"},
        {"label": "涨停 / 跌停", "value": f"{lu} / {ld}", "hint": "按现价触及涨跌停价统计"},
        {"label": "平均涨跌幅", "value": f"{avg_pct:+.2f}%",
         "tone": "pos" if avg_pct >= 0 else "neg", "hint": "沪深300 截面均值"},
    ]
    render_kpis(items)

    latest_ts = q["timestamp"].max()
    ts_txt = latest_ts.strftime("%Y-%m-%d %H:%M:%S") if pd.notna(latest_ts) else "—"
    st.caption(
        f"最近刷新 {datetime.now():%H:%M:%S} · 行情时间 {ts_txt} · 数据源：腾讯行情（qt.gtimg.cn）· "
        "每 5 秒自动刷新 · 休市时显示最近成交价"
    )

    disp = q.sort_values("pct", ascending=False).copy()
    disp["amount_yi"] = disp["amount_wan"] / 10000.0
    disp = disp[["code", "name", "industry", "price", "pct", "change", "amount_yi", "turnover", "pe"]]
    disp.columns = ["代码", "名称", "行业", "最新价", "涨跌幅", "涨跌额", "成交额(亿)", "换手率", "PE(TTM)"]

    section_title("沪深300 实时快照", "按涨跌幅排序 · 300 只成分股 · 可表头排序 / 搜索")
    st.dataframe(
        disp, width="stretch", hide_index=True, height=500,
        column_config={
            "最新价": st.column_config.NumberColumn(format="%.2f"),
            "涨跌幅": st.column_config.NumberColumn(format="%+.2f"),
            "涨跌额": st.column_config.NumberColumn(format="%+.2f"),
            "成交额(亿)": st.column_config.NumberColumn(format="%.2f"),
            "换手率": st.column_config.NumberColumn(format="%.2f"),
            "PE(TTM)": st.column_config.NumberColumn(format="%.1f"),
        },
    )
    c1, c2 = st.columns([1.65, 1.0], gap="medium")
    with c1:
        section_title("涨跌幅分布", "当前截面 · 每 5 秒更新")
        fig = go.Figure(go.Histogram(
            x=q["pct"], nbinsx=30, marker_color=BLUE, opacity=0.82,
            hovertemplate="涨跌幅 %{x:.2f}%<br>数量 %{y}<extra></extra>",
        ))
        style_fig(fig, height=240, legend=False)
        fig.add_vline(x=0, line_color="rgba(148,163,184,0.5)")
        fig.update_xaxes(title_text="涨跌幅（%）")
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)
    with c2:
        top = q.nlargest(5, "pct")
        bot = q.nsmallest(5, "pct")

        def _movers(df: pd.DataFrame, color: str) -> str:
            rows = "".join(
                f'<div style="display:flex;justify-content:space-between;font-size:12px;padding:3px 0;">'
                f'<span style="color:#cbd5e1">{html.escape(str(r["name"]))}</span>'
                f'<span style="color:{color};font-weight:600">{float(r["pct"]):+.2f}%</span></div>'
                for _, r in df.iterrows()
            )
            return f'<div class="info-card" style="padding:10px 12px">{rows}</div>'

        cc1, cc2 = st.columns(2, gap="small")
        with cc1:
            st.markdown('<div class="section-sub">涨幅前 5</div>', unsafe_allow_html=True)
            st.markdown(_movers(top, "#4ade80"), unsafe_allow_html=True)
        with cc2:
            st.markdown('<div class="section-sub">跌幅前 5</div>', unsafe_allow_html=True)
            st.markdown(_movers(bot, "#f87171"), unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Page: Overview
# ---------------------------------------------------------------------------
def render_overview() -> None:
    page_header(
        "研究驾驶舱",
        "A 股量化研究与模拟交易平台 · 年报文本因子 × 多因子 × 严格回测",
        ["沪深300 股票池", f"{len(FACTOR_COLUMNS)} 个因子", "2019–2023 安全窗（持有至 2024-02）", "行情截至 2026-11-30", f"v{config.APP_VERSION}"],
    )
    uni = get_universe()
    idx = get_index()
    panel = get_panel()
    summary = get_summary("2019-01-31", "2024-12-31")
    bt = get_backtest("multifactor", 30, "2019-01-31", "2023-12-31", 10.0,
                      purpose="overview_safe_display")

    last = idx.iloc[-1]
    prev = idx.iloc[-2]
    chg = float(last["close"] / prev["close"] - 1.0)
    p2023 = panel[panel["year"] == 2023]
    m = bt.metrics

    render_kpis([
        {"label": "沪深 300 指数", "value": f"{last['close']:,.0f}",
         "delta": f"{chg:+.2%} 日涨跌", "tone": "pos" if chg >= 0 else "neg",
         "hint": f"截至 {last['date'].date()}"},
        {"label": "研究股票池", "value": f"{len(uni)} 只",
         "hint": "当前沪深300成分 · 存在幸存者偏差"},
        {"label": "因子库", "value": f"{len(FACTOR_COLUMNS)} 个",
         "hint": " · ".join(f"{k} {v}" for k, v in category_counts().items())},
        {"label": "默认策略年化", "value": fmt_pct(m["ann_return"]),
         "delta": f"超额 {fmt_pct(m['excess_ann'])} / 年",
         "tone": "pos" if m["excess_ann"] > 0 else "neg",
         "hint": f"多因子增强 · 安全窗 {bt.metrics['start']}→{bt.metrics['end']} · 上限（审计核心0）"},
        {"label": "文本因子覆盖", "value": f"{int(p2023['ln_ai'].notna().sum())} 家",
         "hint": "2023 年报 · 沪深300 样本"},
    ])

    c1, c2 = st.columns([1.65, 1.0], gap="medium")
    with c1:
        section_title("沪深 300 指数", "2019 年以来 · 可切换时间区间")
        sub = idx[idx["date"] >= "2019-01-01"].copy()
        fig = go.Figure(go.Scatter(
            x=sub["date"], y=sub["close"], mode="lines", name="沪深300",
            line=dict(color=BLUE, width=2.2), fill="tozeroy",
            fillcolor="rgba(79,140,255,0.10)",
            hovertemplate="%{x|%Y-%m-%d}<br>%{y:,.1f}<extra></extra>",
        ))
        style_fig(fig, height=400, legend=False)
        fig.update_xaxes(rangeselector=dict(
            buttons=[
                dict(count=1, label="1年", step="year", stepmode="backward"),
                dict(count=3, label="3年", step="year", stepmode="backward"),
                dict(count=5, label="5年", step="year", stepmode="backward"),
                dict(step="all", label="全部"),
            ],
            bgcolor="rgba(15,23,42,0.65)", activecolor="rgba(79,140,255,0.35)",
            font=dict(color="#cbd5e1", size=11),
        ), rangeslider=dict(visible=False))
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)
    with c2:
        section_title("因子 IC 排行", "平均 Rank IC · 2019–2024")
        s = summary.sort_values("mean_ic")
        labels = [FACTOR_META[f]["label"] for f in s.index]
        vals = s["mean_ic"].values
        colors = [GREEN if v > 0 else RED for v in vals]
        fig = go.Figure(go.Bar(
            x=vals, y=labels, orientation="h",
            marker=dict(color=colors),
            hovertemplate="%{y}: %{x:.3f}<extra></extra>",
        ))
        style_fig(fig, height=400, legend=False)
        fig.update_layout(xaxis=dict(title="平均 Rank IC", zeroline=True, zerolinecolor="rgba(148,163,184,0.25)"),
                          yaxis=dict(tickfont=dict(size=10)))
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)

    c1, c2 = st.columns([1.65, 1.0], gap="medium")
    with c1:
        section_title("默认策略净值", "多因子增强 · Top 30 · 月度调仓 · 含 10bp 成本 · 基准沪深300全收益 · 初始 = 1")
        eq = bt.equity / DEFAULT_CAPITAL
        bn = bt.benchmark / DEFAULT_CAPITAL
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=eq.index, y=eq, mode="lines", name="多因子增强",
                                 line=dict(color=BLUE, width=2.3), fill="tozeroy",
                                 fillcolor="rgba(79,140,255,0.08)",
                                 hovertemplate="%{x|%Y-%m-%d}<br>策略净值 %{y:.3f}<extra></extra>"))
        fig.add_trace(go.Scatter(x=bn.index, y=bn, mode="lines", name="沪深300全收益",
                                 line=dict(color="#94a3b8", width=1.4, dash="dot"),
                                 hovertemplate="%{x|%Y-%m-%d}<br>基准净值 %{y:.3f}<extra></extra>"))
        style_fig(fig, height=360, legend=True)
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)
    with c2:
        section_title("当前组合 · 行业分布", "最新一期持仓 Top 30")
        latest = bt.latest_holdings.copy()
        ind = latest.groupby("industry")["weight"].sum().sort_values(ascending=False)
        if len(ind) > 8:
            ind = pd.concat([ind.head(8), pd.Series({"其他": ind.iloc[8:].sum()})])
        fig = go.Figure(go.Pie(
            labels=ind.index, values=ind.values, hole=0.62,
            textinfo="percent", textfont=dict(size=10, color="#e2e8f0"),
            marker=dict(colors=[BLUE, CYAN, GREEN, AMBER, PURPLE, PINK, "#38bdf8", "#34d399", "#fbbf24"],
                        line=dict(color="#0b1220", width=1.5)),
            hovertemplate="%{label}<br>权重 %{value:.1%}<extra></extra>",
        ))
        style_fig(fig, height=360, legend=True)
        fig.update_layout(legend=dict(orientation="v", x=1.02, y=0.5, font=dict(size=10, color="#94a3b8")))
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)

    c1, c2 = st.columns([1.65, 1.0], gap="medium")
    with c1:
        latest_signal = bt.periods.iloc[-1]["signal_date"]
        section_title("最新组合 · Top 10 持仓", f"信号日 {latest_signal.date()} · 等权 Top 30")
        disp = latest.head(10)[["code", "name", "industry", "score", "weight"]].copy()
        disp.columns = ["代码", "名称", "行业", "综合得分", "权重"]
        disp["综合得分"] = disp["综合得分"].map(lambda x: f"{x:.2f}")
        disp["权重"] = disp["权重"].map(lambda x: f"{x:.2%}")
        st.dataframe(disp, width="stretch", hide_index=True, height=360)
    with c2:
        section_title("研究摘要")
        st.markdown(
            '<div class="info-card"><div class="info-desc">'
            '本平台围绕「年报文本披露 × A 股定价」构建：先用文本词典把年报变成可量化因子，'
            '再与量价、基本面因子一起做横截面检验和月度调仓回测。'
            '<br><br>默认策略在 2019–2024 样本期的年化收益为 <b style="color:#e2e8f0">'
            f'{fmt_pct(m["ann_return"])}</b>，最大回撤 <b style="color:#e2e8f0">{fmt_pct(m["max_drawdown"])}</b>，'
            f'相对沪深 300 全收益年化超额 <b style="color:#4ade80">{fmt_pct(m["excess_ann"])}</b>。'
            '<br><br>⚠️ 审计与归因：31 个因子在 FDR+增量 FM 后核心候选为 0；风格回归年化 α 约 +2.5%（t=0.87），'
            '风格匹配随机 30 只的毛年化中位 24.1%、实际 23.2%——不优于同风格随机选股（详见 docs/attribution_audit.md）。'
            '回测使用当前成分股回溯，存在幸存者偏差、未建模跌停/冲击成本；结果只是样本内上限估计，不构成投资建议。'
            '</div></div>',
            unsafe_allow_html=True,
        )
    disclaimer()


# ---------------------------------------------------------------------------
# Page: Market
# ---------------------------------------------------------------------------
def render_market() -> None:
    page_header("行情中心", "沪深 300 成分股行情、技术走势与股票池快照", ["日线", "RQAlpha 数据包", "复权收益"])
    uni = get_universe().sort_values("code").reset_index(drop=True)
    name_map = uni.set_index("code")["name"].to_dict()
    options = uni["code"].tolist()
    default_idx = options.index("600519") if "600519" in options else 0
    code = st.selectbox("选择股票", options=options, index=default_idx,
                        format_func=lambda c: f"{c} · {name_map.get(c, '')}")
    p = get_prices()
    df = p[p["code"] == code].sort_values("date").reset_index(drop=True)
    if df.empty:
        st.warning("没有该股票的数据")
        return
    info = uni.loc[uni["code"] == code].iloc[0]
    live_quote_strip(info["order_book_id"])
    last = df.iloc[-1]
    prev = df.iloc[-2] if len(df) > 1 else last
    day_chg = last["close"] / prev["close"] - 1.0
    ytd_base = df[df["date"] < pd.Timestamp(year=last["date"].year, month=1, day=1)]
    ytd = last["close"] / ytd_base["close"].iloc[-1] - 1.0 if len(ytd_base) else np.nan
    ret20 = last["close"] / df["close"].iloc[-21] - 1.0 if len(df) > 20 else np.nan
    vol60 = df["close"].pct_change().tail(60).std() * np.sqrt(252) if len(df) > 60 else np.nan
    yr = df[df["date"] >= last["date"] - pd.Timedelta(days=365)]
    hi52, lo52 = yr["close"].max(), yr["close"].min()

    render_kpis([
        {"label": "最新收盘", "value": f"{last['close']:,.2f}", "delta": f"{day_chg:+.2%} 日涨跌",
         "tone": "pos" if day_chg >= 0 else "neg", "hint": f"{info['name']} · {info['industry_name']} · {last['date'].date()}"},
        {"label": "年初至今", "value": fmt_pct(ytd), "tone": "neutral", "hint": f"52周区间 {lo52:,.2f} – {hi52:,.2f}"},
        {"label": "近 20 日收益", "value": fmt_pct(ret20), "tone": "pos" if ret20 >= 0 else "neg",
         "hint": "使用收盘价计算（示意）"},
        {"label": "60 日年化波动", "value": fmt_pct(vol60), "hint": "日收益标准差 × √252"},
    ])

    section_title(f"{info['name']}（{code}）· 价格走势", "蜡烛图 + MA20 / MA60 + 成交量")
    range_opt = st.radio("显示区间", ["1年", "3年", "全部"], index=1, horizontal=True, label_visibility="collapsed")
    last_date = df["date"].max()
    if range_opt == "1年":
        view = df[df["date"] >= last_date - pd.Timedelta(days=365)]
    elif range_opt == "3年":
        view = df[df["date"] >= last_date - pd.Timedelta(days=365 * 3)]
    else:
        view = df.copy()
    view = view.copy()
    view["ma20"] = df["close"].rolling(20).mean().reindex(view.index)
    view["ma60"] = df["close"].rolling(60).mean().reindex(view.index)
    # rolling needs pre-window; compute on full df then slice
    df["ma20"] = df["close"].rolling(20).mean()
    df["ma60"] = df["close"].rolling(60).mean()
    view = df[df["date"].isin(view["date"])].copy()
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.03, row_heights=[0.75, 0.25])
    fig.add_trace(go.Candlestick(
        x=view["date"], open=view["open"], high=view["high"], low=view["low"], close=view["close"],
        name="K线", increasing_line_color=GREEN, decreasing_line_color=RED,
        increasing_fillcolor="rgba(34,197,94,0.35)", decreasing_fillcolor="rgba(239,68,68,0.35)",
    ), row=1, col=1)
    fig.add_trace(go.Scatter(x=view["date"], y=view["ma20"], mode="lines", name="MA20",
                             line=dict(color=AMBER, width=1.3)), row=1, col=1)
    fig.add_trace(go.Scatter(x=view["date"], y=view["ma60"], mode="lines", name="MA60",
                             line=dict(color=PURPLE, width=1.3)), row=1, col=1)
    vol_colors = np.where(view["close"] >= view["open"], "rgba(34,197,94,0.45)", "rgba(239,68,68,0.45)")
    fig.add_trace(go.Bar(x=view["date"], y=view["volume"], marker_color=vol_colors, name="成交量",
                         hovertemplate="%{x|%Y-%m-%d}<br>成交量 %{y:,.0f}<extra></extra>"), row=2, col=1)
    fig.update_layout(xaxis_rangeslider_visible=False, dragmode="zoom", hovermode="x unified")
    style_fig(fig, height=560, legend=True)
    fig.update_xaxes(rangeslider=dict(visible=False))
    st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)

    section_title("股票池 · 20 日涨跌榜", "使用复权总收益近 20 个交易日")
    snap = get_snapshot().sort_values("ret_20d", ascending=False)
    top = snap.head(8)
    bot = snap.tail(8).iloc[::-1]

    def _disp(d: pd.DataFrame) -> pd.DataFrame:
        out = d[["code", "name", "industry", "ret_20d"]].copy()
        out.columns = ["代码", "名称", "行业", "20日涨跌"]
        out["20日涨跌"] = out["20日涨跌"].map(lambda x: f"{x:+.2%}")
        return out

    c1, c2 = st.columns(2, gap="medium")
    with c1:
        st.markdown('<div class="section-sub">涨幅前 8</div>', unsafe_allow_html=True)
        st.dataframe(_disp(top), width="stretch", hide_index=True, height=290)
    with c2:
        st.markdown('<div class="section-sub">跌幅前 8</div>', unsafe_allow_html=True)
        st.dataframe(_disp(bot), width="stretch", hide_index=True, height=290)
    disclaimer()


# ---------------------------------------------------------------------------
# Page: Realtime quotes
# ---------------------------------------------------------------------------
def render_realtime() -> None:
    page_header(
        "实时行情",
        "沪深 300 成分股实时快照 · 每 5 秒自动刷新 · 腾讯行情公开接口",
        ["实时快照", "5 秒刷新", "300 只", "非交易时段显示收盘"],
    )
    realtime_board()
    st.markdown(
        '<div class="note-box">实时行情来自腾讯财经公开接口（qt.gtimg.cn），免费数据源可能存在延迟、限频或口径差异；'
        '仅供学习研究，不构成投资建议。实时价与「行情中心」的日线缓存（截至 2026-11-30）不是同一数据源，'
        '教学与回测仍以 RQAlpha 数据包为准。</div>',
        unsafe_allow_html=True,
    )
    disclaimer()


# ---------------------------------------------------------------------------
# Page: Factor Lab
# ---------------------------------------------------------------------------
def render_factor_lab() -> None:
    page_header(
        "因子实验室",
        "单因子 IC、五分组收益、因子相关性、噪声审计与增量检验",
        ["Rank IC", "Newey-West", "BH-FDR", "五分组", f"{len(FACTOR_COLUMNS)} 个因子", "2019–2024"],
    )
    c1, c2 = st.columns([1.6, 1.0], gap="medium")
    factor = c1.selectbox(
        "因子", FACTOR_COLUMNS,
        format_func=lambda f: f"{FACTOR_META[f]['label']} · {FACTOR_META[f]['category']}",
    )
    period_label = c2.selectbox("样本区间", LEGACY_PERIOD_OPTIONS, index=0)
    start, end = PERIODS[period_label]

    summary = get_summary(start, end)
    row = summary.loc[factor]
    ic = get_ic(factor, start, end)
    q = get_quantile(factor, start, end)
    corr = get_corr(start, end)
    audit = get_audit(start, end)
    meta = FACTOR_META[factor]

    st.markdown(
        f'<div class="info-card"><div style="display:flex;gap:28px;flex-wrap:wrap;">'
        f'<div><div class="info-label">类别 / 方向</div><div class="info-value">{meta["category"]} · {meta["direction"]}</div></div>'
        f'<div><div class="info-label">公式</div><div class="info-value">{html.escape(meta["formula"])}</div></div>'
        f'<div style="flex:1;min-width:260px"><div class="info-label">说明</div><div class="info-value">{html.escape(meta["desc"])}</div></div>'
        f'</div></div>',
        unsafe_allow_html=True,
    )

    render_kpis([
        {"label": "平均 Rank IC", "value": f"{row['mean_ic']:.3f}",
         "tone": "pos" if row["mean_ic"] > 0 else "neg", "hint": f"月度截面 Spearman 相关 · {int(row['n_months'])} 个月"},
        {"label": "ICIR", "value": f"{row['ic_ir']:.2f}", "hint": "IC 均值 / IC 标准差"},
        {"label": "NW t 统计量", "value": f"{row['nw_t']:.2f}", "hint": "Newey-West HAC（自相关稳健）"},
        {"label": "FDR q 值", "value": f"{row['q_bh']:.2f}" if pd.notna(row.get("q_bh")) else "—",
         "hint": "31 因子 BH-FDR 校正后"},
        {"label": "IC 胜率", "value": f"{row['win_rate']:.1%}", "hint": "IC > 0 的月份占比"},
        {"label": "多空年化（研究）", "value": fmt_pct(row["ls_ann"]),
         "tone": "pos" if row["ls_ann"] > 0 else "neg", "hint": f"Q5 − Q1 · 多空夏普 {row['ls_sharpe']:.2f}"},
    ])

    c1, c2 = st.columns([1.55, 1.0], gap="medium")
    with c1:
        section_title("IC 时间序列", "月度 Rank IC · 6 个月滚动均值")
        fig = go.Figure()
        fig.add_trace(go.Bar(
            x=ic.index, y=ic.values, name="月度 IC",
            marker_color=[GREEN if v >= 0 else RED for v in ic.values],
            hovertemplate="%{x|%Y-%m}<br>IC %{y:.3f}<extra></extra>",
        ))
        roll = ic.rolling(6, min_periods=3).mean()
        fig.add_trace(go.Scatter(x=ic.index, y=roll, mode="lines", name="6M 均值",
                                 line=dict(color=AMBER, width=2)))
        style_fig(fig, height=330, legend=True)
        fig.add_hline(y=0, line_color="rgba(148,163,184,0.25)")
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)
    with c2:
        section_title("IC 分布", "直方图 · 竖线为均值")
        fig = go.Figure(go.Histogram(x=ic.values, nbinsx=18, marker_color=BLUE, opacity=0.78,
                                     hovertemplate="IC %{x:.3f}<br>数量 %{y}<extra></extra>"))
        style_fig(fig, height=330, legend=False)
        fig.add_vline(x=row["mean_ic"], line_color=AMBER, line_width=2)
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)

    c1, c2 = st.columns([1.15, 1.0], gap="medium")
    with c1:
        section_title("五分组累计收益", "下月收益复利 · Q1 最低 → Q5 最高")
        cum = (1.0 + q).cumprod() - 1.0
        fig = go.Figure()
        for k in cum.columns:
            fig.add_trace(go.Scatter(
                x=cum.index, y=cum[k], mode="lines", name=f"Q{k}",
                line=dict(color=QUANTILE_COLORS[int(k) - 1], width=1.9),
                hovertemplate="%{x|%Y-%m}<br>%{fullData.name}: %{y:.1%}<extra></extra>",
            ))
        ls = q[5] - q[1]
        cum_ls = (1.0 + ls).cumprod() - 1.0
        fig.add_trace(go.Scatter(x=cum_ls.index, y=cum_ls, mode="lines", name="Q5−Q1",
                                 line=dict(color="#e2e8f0", width=1.2, dash="dash")))
        style_fig(fig, height=370, legend=True)
        fig.update_yaxes(tickformat=".0%")
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)
    heat_factors = summary["mean_ic"].abs().sort_values(ascending=False).head(12).index.tolist()
    if factor not in heat_factors:
        heat_factors = [factor] + heat_factors[:11]
    sub_corr = corr.loc[heat_factors, heat_factors]
    with c2:
        section_title("因子相关性", "月度截面 Spearman 相关 · 均值 · |IC| 前 12 + 当前因子")
        labels = [FACTOR_META[f]["label"] for f in sub_corr.index]
        fig = go.Figure(go.Heatmap(
            z=sub_corr.values, x=labels, y=labels, zmin=-1, zmax=1, zmid=0,
            colorscale="RdBu", text=np.round(sub_corr.values, 2), texttemplate="%{text}",
            hovertemplate="%{y} × %{x}<br>%{z:.2f}<extra></extra>",
            colorbar=dict(title="相关", thickness=10, tickfont=dict(size=10)),
        ))
        style_fig(fig, height=420, legend=False)
        fig.update_xaxes(tickangle=-45, tickfont=dict(size=9))
        fig.update_yaxes(tickfont=dict(size=9))
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)

    section_title("因子评估矩阵（IPA 思路）", "重要性（平均 Rank IC）× 表现（ICIR）· 气泡大小 = |NW t| · 颜色 = 类别")
    cat_colors = {"量价": BLUE, "基本面": CYAN, "治理": AMBER, "ESG": PURPLE, "文本": PINK}
    labels_top = set(summary["nw_t"].abs().sort_values(ascending=False).head(10).index) | {factor}
    fig = go.Figure()
    for cat, colr in cat_colors.items():
        s = summary[[FACTOR_META[f]["category"] == cat for f in summary.index]]
        if s.empty:
            continue
        texts = [FACTOR_META[f]["label"] if f in labels_top else "" for f in s.index]
        hover_names = [FACTOR_META[f]["label"] for f in s.index]
        sizes = (s["nw_t"].abs().fillna(0) * 5.0 + 7.0).clip(upper=28)
        custom = np.stack([
            hover_names,
            s["nw_t"].fillna(0).values,
            s["q_bh"].fillna(1).values,
            s["win_rate"].fillna(0).values,
            s["ls_ann"].fillna(0).values,
        ], axis=-1)
        fig.add_trace(go.Scatter(
            x=s["mean_ic"], y=s["ic_ir"], mode="markers+text", name=cat,
            text=texts, textposition="top center", textfont=dict(size=9, color="#cbd5e1"),
            marker=dict(size=sizes, color=colr, opacity=0.80, line=dict(width=1, color="#0b1220")),
            customdata=custom,
            hovertemplate="%{customdata[0]}<br>平均IC %{x:.3f} · ICIR %{y:.2f}<br>NW t %{customdata[1]:.2f} · FDR q %{customdata[2]:.2f}<br>胜率 %{customdata[3]:.1%} · 多空年化 %{customdata[4]:.1%}<extra></extra>",
        ))
    style_fig(fig, height=460, legend=True)
    fig.add_vline(x=0, line_color="rgba(148,163,184,0.25)")
    fig.add_hline(y=0, line_color="rgba(148,163,184,0.25)")
    fig.update_xaxes(title_text="平均 Rank IC（重要性）")
    fig.update_yaxes(title_text="ICIR（稳定性 / 表现）")
    st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)

    section_title("因子排行榜", f"{period_label} · 按平均 Rank IC 排序")
    disp = summary.sort_values("mean_ic", ascending=False).copy()
    out = pd.DataFrame({
        "因子": [FACTOR_META[f]["label"] for f in disp.index],
        "类别": [FACTOR_META[f]["category"] for f in disp.index],
        "平均IC": disp["mean_ic"].map(lambda x: f"{x:.3f}"),
        "ICIR": disp["ic_ir"].map(lambda x: f"{x:.2f}"),
        "NW t": disp["nw_t"].map(lambda x: f"{x:.2f}"),
        "FDR q": disp["q_bh"].map(lambda x: f"{x:.3f}" if pd.notna(x) else "—"),
        "胜率": disp["win_rate"].map(lambda x: f"{x:.1%}"),
        "多空年化": disp["ls_ann"].map(lambda x: fmt_pct(x)),
        "多空夏普": disp["ls_sharpe"].map(lambda x: f"{x:.2f}"),
        "月数": disp["n_months"].astype(int),
    })
    st.dataframe(out, width="stretch", hide_index=True, height=430)

    section_title("因子噪声审计", "Newey-West · BH-FDR · 增量回归 · IC 分年一致性 · 覆盖度 · 高相关冗余（筛选辅助，非最终裁决）")
    n_core = int(audit["verdict"].str.startswith("核心").sum())
    n_watch = int(audit["verdict"].str.startswith("观察").sum())
    n_noise = int(audit["verdict"].str.startswith("噪声").sum())
    space = analysis.factor_space_summary(corr)
    st.caption(
        f"核心候选 {n_core} 个 · 观察 {n_watch} 个 · 噪声/弱 {n_noise} 个 · "
        f"有效独立因子数 ≈ {space['effective_n']:.1f}（31 个名义因子，相关簇 {space['n_clusters']} 个）"
    )
    order = audit["q_bh"].fillna(1).sort_values().index
    a = audit.loc[order]
    audit_disp = pd.DataFrame({
        "因子": [FACTOR_META[f]["label"] for f in a.index],
        "类别": [FACTOR_META[f]["category"] for f in a.index],
        "平均IC": a["mean_ic"].map(lambda x: f"{x:.3f}"),
        "NW t": a["nw_t"].map(lambda x: f"{x:.2f}"),
        "FDR q": a["q_bh"].map(lambda x: f"{x:.3f}" if pd.notna(x) else "—"),
        "增量FM t": a["fm_t"].map(lambda x: f"{x:.2f}" if pd.notna(x) else "—"),
        "FM q": a["fm_q_bh"].map(lambda x: f"{x:.3f}" if pd.notna(x) else "—"),
        "IC同号年份": a["sign_consistency"].map(lambda x: f"{x:.0%}" if pd.notna(x) else "—"),
        "平均覆盖": a["avg_coverage"].map(lambda x: f"{x:.0f}" if pd.notna(x) else "—"),
        "最大|相关|": a["max_abs_corr"].map(lambda x: f"{x:.2f}" if pd.notna(x) else "—"),
        "相关最高因子": a["max_corr_with"],
        "相关簇": a["cluster"],
        "判定": a["verdict"],
    })
    st.dataframe(audit_disp, width="stretch", hide_index=True, height=520)
    st.caption(
        "判定规则：IC 的显著性用 Newey-West HAC t（自动滞后 floor(4·(n/100)^(2/9))，60–100 个月≈3 期）并在 31 个因子间做 BH-FDR；"
        "增量 FM 检验 = Fama-MacBeth 月度截面回归，控制 size/value/momentum/low-vol 后排他性检验。"
        "核心候选 = FDR q≤0.10、|平均IC|≥0.02、IC 分年同号率≥60%，且增量 FM 同号且 |FM t|≥1.645；"
        "观察 = q≤0.25 或 |IC|≥0.03 或 |FM t|≥1.645；其余为噪声/弱。最大|相关|≥0.8 标「高相关」。"
        "注意：幸存者偏差与当前成分股会制造伪相关；审计只做筛选，不能替代经济逻辑与真实可交易性检验。"
    )

    with st.expander("全部因子定义与方向"):
        rows = []
        for f in FACTOR_COLUMNS:
            m = FACTOR_META[f]
            rows.append({"因子": m["label"], "代码": f, "类别": m["category"], "方向": m["direction"],
                         "公式": m["formula"], "说明": m["desc"]})
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
    disclaimer()


# ---------------------------------------------------------------------------
# Page: Backtest
# ---------------------------------------------------------------------------
def render_backtest() -> None:
    mr = rules.load_market_rules()
    pol = rules.load_research_policy()
    page_header(
        "策略回测",
        "月度调仓 · 多因子组合 · 次日收盘成交 · 含交易成本 · 全收益基准 · 强制审计表 + 试验登记",
        ["向量化回测", "Top N 等权", "全收益基准 H00300", "含成本", "审计表硬门禁", f"规则 {mr['rules_version']}"],
    )
    authorize_oos = st.checkbox(
        "启用 2025–2026 准样本外区间（需人工确认；读取会写入 results/oos_access_log.jsonl）",
        value=False, key="bt_authorize_oos",
        help="2024 已在 v0.3 被观察，不再是干净样本外；2025-01 起为准样本外，默认锁定。",
    )
    c1, c2, c3, c4, c5, c6 = st.columns([1.7, 0.62, 1.25, 0.9, 0.95, 1.1], gap="small")
    preset = c1.selectbox(
        "策略预设", list(STRATEGY_PRESETS.keys()),
        format_func=lambda k: f"{STRATEGY_PRESETS[k]['label']} · {STRATEGY_PRESETS[k]['tagline']}",
    )
    allowed_top_n = [int(x) for x in mr["execution"]["allowed_top_n"]]
    default_top_n = int(mr["execution"]["default_top_n"])
    top_n = c2.selectbox(
        "持仓数量", allowed_top_n,
        index=allowed_top_n.index(default_top_n) if default_top_n in allowed_top_n else 0,
    )
    if authorize_oos:
        if preset.startswith("price_trend"):
            period_options = BT_AUTH_OPTIONS + BT_SAFE_OPTIONS
        else:
            period_options = ["全样本 · 2019–2024（持有至 2025-02，需授权）"] + BT_SAFE_OPTIONS
    else:
        period_options = BT_SAFE_OPTIONS
    period_label = c3.selectbox("回测区间", period_options, index=0)
    start, end = PERIODS[period_label]
    default_cost = int(round(float(mr["costs"]["one_way_cost_bps"])))
    cost_bps = c4.slider("单边成本 (bps)", 0, 40, min(default_cost, 40), step=5)
    liq_options = [float(x) / 1e8 for x in pol["search_budget"]["search_space"]["min_amount_cny"]]
    min_liq_yi = c5.selectbox(
        "20日成交额下限", liq_options, index=0,
        format_func=lambda x: "不限制" if x == 0 else f"≥{x:.1f} 亿",
    )
    min_amount = float(min_liq_yi) * 1e8
    missing_keys = [k for k in mr["execution"]["missing_factor_policies"] if k in MISSING_POLICIES]
    default_missing = mr["execution"]["missing_factor_policy"]
    missing = c6.selectbox(
        "缺失因子处理", missing_keys,
        index=missing_keys.index(default_missing) if default_missing in missing_keys else 0,
        format_func=lambda k: MISSING_POLICIES[k],
    )
    # Any checkbox-authorized window passes authorize_oos=True; the gate itself decides
    # whether realized holding dates cross locked_after (2019–2024 holds into 2025-02) and logs access.
    oos_flag = bool(authorize_oos)
    if authorize_oos and not preset.startswith("price_trend"):
        st.caption("准样本外扩展仅对量价预设开放（基本面/文本面板截至 2023 年报，不能外推到 2025–2026）。")

    try:
        res = get_backtest(preset, int(top_n), start, end, float(cost_bps), min_amount, missing,
                           authorize_oos=oos_flag, purpose="ui_backtest")
    except Exception as exc:  # noqa: BLE001
        st.error(f"回测运行失败：{exc!r}")
        return
    m = res.metrics
    spec = STRATEGY_PRESETS[preset]

    factor_chips = "".join(f'<span class="chip">{html.escape(FACTOR_META[f]["label"])}</span>' for f in res.weights)
    liq_txt = "不限制" if min_amount <= 0 else f"≥ {min_amount / 1e8:.1f} 亿"
    st.markdown(
        f'<div class="info-card"><div class="info-label">策略 · {res.preset_label}</div>'
        f'<div class="info-value">{html.escape(spec["tagline"])}</div>'
        f'<div style="margin-top:8px">{factor_chips}</div>'
        f'<div class="info-desc">样本 {m["start"]} → {m["end"]} · 月度调仓 · Top {res.top_n} 等权 · '
        f'单边成本 {cost_bps:.0f}bp + 卖出印花税 {m["stamp_bps"]:.0f}bp（规则 {m["rules_version"]}）· 流动性下限 {liq_txt} · '
        f'缺失因子 {MISSING_POLICIES.get(missing, missing)} · 样本阶段 {m.get("sample_stage", "unknown")} · '
        f'基准 沪深300全收益（H00300，含分红）· 无风险利率 {m["risk_free_rate"]:.1%}（假设）</div></div>',
        unsafe_allow_html=True,
    )

    render_kpis([
        {"label": "累计收益", "value": fmt_pct(m["total_return"]), "hint": f"基准 {fmt_pct(m['bench_total_return'])}"},
        {"label": "年化收益", "value": fmt_pct(m["ann_return"]),
         "hint": f"基准 {fmt_pct(m['bench_ann_return'])} · 95%CI [{fmt_pct(m['ann_ci_low'])}, {fmt_pct(m['ann_ci_high'])}]"},
        {"label": "年化波动", "value": fmt_pct(m["ann_vol"]), "hint": "日收益标准差 × √252"},
        {"label": "夏普比率", "value": f"{m['sharpe']:.2f}",
         "hint": f"rf={m['risk_free_rate']:.1%} · 95%CI [{m['sharpe_ci_low']:.2f}, {m['sharpe_ci_high']:.2f}]"},
        {"label": "最大回撤", "value": fmt_pct(m["max_drawdown"]), "tone": "neg", "hint": f"卡玛 {m['calmar']:.2f}"},
        {"label": "年化超额", "value": fmt_pct(m["excess_ann"]), "tone": "pos" if m["excess_ann"] > 0 else "neg",
         "hint": f"信息比率 {m['information_ratio']:.2f}"},
        {"label": "月度胜率", "value": f"{m['monthly_win_rate']:.1%}", "hint": f"跑赢基准 {m['monthly_beat_rate']:.1%}"},
        {"label": "平均换手", "value": f"{m['avg_turnover']:.1%}", "hint": f"成本拖累 {fmt_pct(m['total_cost_drag'])}"},
    ])

    a = res.audit
    mt = a["sample_design"]["multiple_testing"]
    dsr_txt = f"{mt['deflated_sharpe_prob']:.3f}" if mt.get("deflated_sharpe_prob") is not None else "—"
    with st.expander("强制审计表（v0.4 硬门禁：数据/对齐/成本/样本/多重检验/尾部风险/治理）", expanded=False):
        st.caption(
            f"试验 ID `{a['identity']['trial_id']}` · 规则 `{a['identity']['rules_version']}` · 政策 `{a['identity']['policy_version']}` · "
            f"数据版本 `{a['identity']['data_version']}` · 代码 `{a['identity']['git_commit']}`（dirty={a['identity']['git_dirty']}）· "
            f"试验池 n={a['sample_design']['n_trials_total']} · DSR={dsr_txt}（{mt.get('dsr_status')}）· "
            f"上线状态 `{a['governance']['launch_status']}`。已自动写入 results/trial_registry.jsonl（本地）。"
        )
        st.dataframe(audit_to_frame(a), width="stretch", hide_index=True, height=420)

    c1, c2 = st.columns([1.65, 1.0], gap="medium")
    with c1:
        section_title("策略净值 vs 沪深300全收益", "初始 = 1 · 日度净值 · 基准含分红再投资")
        eq = res.equity / DEFAULT_CAPITAL
        bn = res.benchmark / DEFAULT_CAPITAL
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=eq.index, y=eq, mode="lines", name=res.preset_label,
                                 line=dict(color=BLUE, width=2.3), fill="tozeroy",
                                 fillcolor="rgba(79,140,255,0.08)",
                                 hovertemplate="%{x|%Y-%m-%d}<br>策略 %{y:.3f}<extra></extra>"))
        fig.add_trace(go.Scatter(x=bn.index, y=bn, mode="lines", name="沪深300全收益",
                                 line=dict(color="#94a3b8", width=1.4, dash="dot"),
                                 hovertemplate="%{x|%Y-%m-%d}<br>基准 %{y:.3f}<extra></extra>"))
        style_fig(fig, height=380, legend=True)
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)
    with c2:
        section_title("回撤曲线", "策略 / 历史高点 − 1")
        dd = res.equity / res.equity.cummax() - 1.0
        fig = go.Figure(go.Scatter(x=dd.index, y=dd, mode="lines", line=dict(color=RED, width=1.5),
                                   fill="tozeroy", fillcolor="rgba(239,68,68,0.18)",
                                   hovertemplate="%{x|%Y-%m-%d}<br>回撤 %{y:.2%}<extra></extra>"))
        style_fig(fig, height=380, legend=False)
        fig.update_yaxes(tickformat=".0%")
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)

    monthly = res.monthly.copy()
    monthly["year"] = monthly.index.year
    monthly["month"] = monthly.index.month
    years = sorted(monthly["year"].unique())
    mat = np.full((len(years), 12), np.nan)
    txt = [["" for _ in range(12)] for _ in years]
    for (y, mo), row in monthly.groupby(["year", "month"]).last().iterrows():
        i = years.index(y)
        mat[i, mo - 1] = row["net_return"]
        txt[i][mo - 1] = f"{row['net_return'] * 100:.1f}"
    c1, c2 = st.columns([1.65, 1.0], gap="medium")
    with c1:
        section_title("月度收益热力图", "策略月度净收益（%）")
        fig = go.Figure(go.Heatmap(
            z=mat, x=[f"{m}月" for m in range(1, 13)], y=[str(y) for y in years],
            colorscale="RdYlGn", zmid=0, text=txt, texttemplate="%{text}",
            hovertemplate="%{y} %{x}<br>%{z:.2%}<extra></extra>",
            colorbar=dict(title="月收益", tickformat=".0%", thickness=10),
        ))
        style_fig(fig, height=310, legend=False)
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)
    with c2:
        section_title("分年度收益", "策略 vs 基准")
        yr = monthly.groupby("year").agg(
            strategy=("net_return", lambda s: (1 + s).prod() - 1),
            benchmark=("benchmark_return", lambda s: (1 + s).prod() - 1),
        )
        yr["excess"] = yr["strategy"] - yr["benchmark"]
        yd = pd.DataFrame({
            "年份": yr.index.astype(str),
            "策略": yr["strategy"].map(lambda x: f"{x:.1%}"),
            "基准": yr["benchmark"].map(lambda x: f"{x:.1%}"),
            "超额": yr["excess"].map(lambda x: f"{x:+.1%}"),
        })
        st.dataframe(yd, width="stretch", hide_index=True, height=310)

    c1, c2 = st.columns([1.65, 1.0], gap="medium")
    with c1:
        section_title("最新持仓", f"信号日 {res.periods.iloc[-1]['signal_date'].date()} · 共 {len(res.latest_holdings)} 只")
        latest = res.latest_holdings.copy()
        disp = latest[["code", "name", "industry", "score", "weight"]].copy()
        disp.columns = ["代码", "名称", "行业", "得分", "权重"]
        disp["得分"] = disp["得分"].map(lambda x: f"{x:.2f}")
        disp["权重"] = disp["权重"].map(lambda x: f"{x:.2%}")
        st.dataframe(disp, width="stretch", hide_index=True, height=390)
    with c2:
        section_title("行业分布", "最新一期组合 · 权重")
        ind = latest.groupby("industry")["weight"].sum().sort_values(ascending=False)
        if len(ind) > 8:
            ind = pd.concat([ind.head(8), pd.Series({"其他": ind.iloc[8:].sum()})])
        fig = go.Figure(go.Pie(
            labels=ind.index, values=ind.values, hole=0.62, textinfo="percent",
            textfont=dict(size=10, color="#e2e8f0"),
            marker=dict(colors=[BLUE, CYAN, GREEN, AMBER, PURPLE, PINK, "#38bdf8", "#34d399", "#fbbf24"],
                        line=dict(color="#0b1220", width=1.5)),
            hovertemplate="%{label}<br>%{value:.1%}<extra></extra>",
        ))
        style_fig(fig, height=390, legend=True)
        fig.update_layout(legend=dict(orientation="v", x=1.02, y=0.5, font=dict(size=10, color="#94a3b8")))
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)

    c1, c2 = st.columns([1.25, 1.0], gap="medium")
    with c1:
        cost_list_txt = " / ".join(f"{float(c):.0f}" for c in mr["costs"]["cost_sensitivity_bps"])
        section_title("成本敏感性", f"同一策略 · 单边成本 {cost_list_txt}bp · 卖出印花税 {m['stamp_bps']:.0f}bp")
        cs = get_cost_sensitivity(preset, int(top_n), start, end, min_amount, missing, authorize_oos=oos_flag)
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=cs["cost_bps"], y=cs["ann_return"] * 100.0, mode="lines+markers",
            line=dict(color=BLUE, width=2.2), marker=dict(size=8),
            hovertemplate="单边成本 %{x:.0f}bp<br>年化 %{y:.2f}%<extra></extra>",
        ))
        style_fig(fig, height=240, legend=False)
        fig.update_xaxes(title_text="单边成本 (bps)")
        fig.update_yaxes(title_text="年化收益 (%)")
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)
        cs_disp = pd.DataFrame({
            "单边成本": cs["cost_bps"].map(lambda x: f"{x:.0f}bp"),
            "年化收益": cs["ann_return"].map(lambda x: f"{x:.1%}"),
            "夏普": cs["sharpe"].map(lambda x: f"{x:.2f}"),
            "年化超额": cs["excess_ann"].map(lambda x: f"{x:.1%}"),
            "累计成本拖累": cs["total_cost_drag"].map(lambda x: f"{x:.1%}"),
        })
        st.dataframe(cs_disp, width="stretch", hide_index=True)
    with c2:
        section_title("统计显著性提醒", "块状 bootstrap（月收益，block=6，1500 次）")
        sig_rows = [
            {"项目": "年化收益 95% 置信区间", "值": f"[{fmt_pct(m['ann_ci_low'])}, {fmt_pct(m['ann_ci_high'])}]"},
            {"项目": "夏普 95% 置信区间", "值": f"[{m['sharpe_ci_low']:.2f}, {m['sharpe_ci_high']:.2f}]"},
            {"项目": "P(夏普 ≤ 0)", "值": f"{m['p_sharpe_le_0']:.1%}"},
            {"项目": "预设数 / 已记录试验池", "值": f"{len(STRATEGY_PRESETS)} 个预设 · 试验池 n={a['sample_design']['n_trials_total']}"},
            {"项目": "Deflated Sharpe（多重检验后）", "值": f"{dsr_txt}（{mt.get('dsr_status')}；N={mt.get('n_trials_total')}）"},
            {"项目": "样本阶段", "值": f"{a['sample_design']['sample_stage']} · 2024 已观察，非干净 OOS"},
            {"项目": "基准 / 规则", "值": f"沪深300全收益（H00300）· {m['rules_version']}"},
            {"项目": "未建模约束", "值": "跌停/停牌卖不出、冲击成本、容量、整手、T+1 卖出"},
            {"项目": "上线状态", "值": a["governance"]["launch_status"]},
        ]
        st.dataframe(pd.DataFrame(sig_rows), width="stretch", hide_index=True, height=280)
        st.markdown(
            f'<div class="note-box">置信区间宽、样本只有 60–93 个月，且 {len(STRATEGY_PRESETS)} 个预设是同一数据上试出来的：'
            '不要把单次回测夏普当作“策略有效”的证据。v0.4 预注册治理审计（2019–2023 样本内，7 预设）显示：'
            'PBO=0.314，非流动性预设 DSR=0.973 触发“挑战者复核”标记，其余预设未过 0.95；详细结果见 docs/governance_audit.md。'
            '归因审计显示：量价多因子对 MKT+SMB+HML+MOM+LOWVOL+ILLIQ 的年化 α 仅 +2.5%（t=0.87，R²=0.88），'
            '匹配随机 30 只的毛年化中位 24.1% vs 实际 23.2%（P=0.68）——更像风格 β 而非选股能力。</div>',
            unsafe_allow_html=True,
        )

    with st.expander("最近 12 期调仓明细"):
        p = res.periods.tail(12).copy()
        pd_disp = pd.DataFrame({
            "信号日": p["signal_date"].dt.strftime("%Y-%m-%d"),
            "成交日": p["exec_date"].dt.strftime("%Y-%m-%d"),
            "持仓数": p["n_holdings"].astype(int),
            "换手": p["turnover"].map(lambda x: f"{x:.1%}"),
            "净收益": p["net_return"].map(lambda x: f"{x:+.2%}"),
            "基准": p["benchmark_return"].map(lambda x: f"{x:+.2%}"),
            "超额": p["excess_return"].map(lambda x: f"{x:+.2%}"),
        })
        st.dataframe(pd_disp, width="stretch", hide_index=True)

    st.markdown(
        f'<div class="note-box"><b>⚠️ 预设与审计口径：</b>策略预设沿用 v0.2 的因子组合，尚未按 v0.3 审计重构；'
        '当前 2019–2024 审计下核心候选为 0（观察 7、噪声/弱 24），预设中可能包含审计为噪声/弱或高相关的因子。'
        '回测收益只能作为研究演示与上限估计，不代表可复现 alpha；归因/消融/安慰剂见 docs/attribution_audit.md，'
        '预注册多重检验见 docs/governance_audit.md。<br><br>'
        '缺失因子：默认中性 0（旧版权重重归一会让缺动量的新上市股票偏向剩余因子）；可选严格完整/旧口径对照。<br><br>'
        '研究级回测说明：信号在月末收盘生成，次一交易日收盘成交；'
        '持有期间为下一调仓日的执行日；剔除停牌与涨停标的（可选 20 日成交额下限）；成本包含单边佣金/滑点与卖出印花税；'
        f'基准为沪深300全收益（H00300，含分红）；夏普使用假设无风险利率 {m["risk_free_rate"]:.1%}。'
        '<b>未模拟跌停卖不出、冲击成本与容量限制；回测使用当前沪深300成分股回溯，存在幸存者偏差，结果不代表真实可交易收益。</b><br><br>'
        'v0.4 治理硬门禁：每次回测强制生成并校验审计表（缺字段直接失败）并写入本地 trial registry；'
        '按“实现持有窗口”判定：最后持有日（next_exec_date）晚于 2024-12-31 的窗口默认锁定，需勾选授权并记录访问日志；策略上线需人工审批（默认 RESEARCH_ONLY_NOT_APPROVED_FOR_LIVE）。'
        f'市场规则/成本/涨跌停容差见 config/market_rules.json（当前 {m["rules_version"]}），研究政策见 config/research_policy.json。</div>',
        unsafe_allow_html=True,
    )
    disclaimer()


# ---------------------------------------------------------------------------
# Page: Prediction centre
# ---------------------------------------------------------------------------
def render_prediction() -> None:
    try:
        mm = get_market_model()
    except Exception as exc:  # noqa: BLE001
        st.error(f"预测模型暂不可用（是否缺少 RQAlpha 全收益指数缓存？）：{exc!r}")
        disclaimer()
        return
    lf = mm["latest_features"]
    acc = mm["accuracy"]
    latest_d = pd.Timestamp(mm["latest_date"]).date()
    train_end_d = pd.Timestamp(mm["train_end"]).date()
    wb = mm.get("with_breadth", {})
    page_header(
        "预测信号",
        "概率化预测：长历史指数方向模型 + 透明决策拆解 + 最新个股量价排序（不是确定预测）",
        ["2005–2026 指数历史", f"as-of {latest_d}", "6 因子主模型", "Brier/校准", "概率非确定"],
    )
    render_kpis([
        {"label": "下月上涨概率（模型）", "value": f"{mm['latest_prob']:.1%}",
         "tone": "pos" if mm["latest_prob"] >= 0.5 else "neg",
         "hint": f"as-of {latest_d} · 逻辑回归 · 6 个市场特征"},
        {"label": "20 日动量", "value": fmt_pct(lf["ret20"]),
         "tone": "pos" if lf["ret20"] >= 0 else "neg", "hint": f"沪深300全收益 · 截至 {latest_d}"},
        {"label": "60 日波动", "value": fmt_pct(lf["vol60"]), "hint": "年化 · 沪深300全收益"},
        {"label": "市场宽度", "value": f"{lf['breadth']:.1%}" if pd.notna(lf.get("breadth")) else "—",
         "hint": f"截至 {pd.Timestamp(mm['latest_breadth_date']).date()} · 仅 2017 后有数据，未进主模型"},
        {"label": "滚动外推准确率", "value": fmt_pct(acc),
         "tone": "pos" if acc > mm["majority_acc"] else "neg",
         "hint": f"{mm['n_pred']} 个月 · AUC {mm['auc']:.2f} · 多数类基准 {mm['majority_acc']:.1%}"},
    ])

    c1, c2 = st.columns([1.55, 1.0], gap="medium")
    with c1:
        section_title("指数方向模型 · 滚动样本外", "Logistic 回归 · 预测下一自然月沪深300全收益涨跌 · 仅用当时可得信息 · 24 个月预热")
        wf = mm["walk_forward"].copy()
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=wf["date"], y=wf["prob"], mode="lines", name="P(下月上涨)",
            line=dict(color=CYAN, width=1.6),
            hovertemplate="%{x|%Y-%m}<br>P(上涨) %{y:.1%}<extra></extra>",
        ))
        fig.add_hline(y=0.5, line_dash="dash", line_color="rgba(148,163,184,0.45)")
        style_fig(fig, height=320, legend=True)
        fig.update_yaxes(tickformat=".0%", range=[0, 1])
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)
        st.caption(
            f"样本外 {mm['n_pred']} 个月：准确率 {fmt_pct(acc)}（95%CI {fmt_pct(mm['accuracy_ci_low'])}–{fmt_pct(mm['accuracy_ci_high'])}）"
            f" vs 多数类基准 {fmt_pct(mm['majority_acc'])}；AUC {mm['auc']:.2f}（95%CI {mm['auc_ci_low']:.2f}–{mm['auc_ci_high']:.2f}）；"
            f"Brier {mm['brier']:.3f}、Brier Skill {mm['brier_skill']:+.3f}（>0 才算优于基准概率）；对数损失 {mm['log_loss']:.3f}。"
            "结论：置信区间覆盖 0.5、Brier Skill ≤ 0，**没有稳定的方向预测优势**。"
        )
    with c2:
        section_title("当前市场状态（as-of）", f"特征截至 {latest_d} · 训练标签截至 {train_end_d}（目标为下一月）")
        ft = mm["feature_table"].copy()
        rows = []
        for _, r in ft.iterrows():
            rows.append({
                "指标": r["label"],
                "当前值": fmt_pct(r["latest_value"]),
                "历史分位": f"{r['hist_pct']:.0%}" if pd.notna(r["hist_pct"]) else "—",
                "历史均值": fmt_pct(r["history_mean"]),
            })
        if pd.notna(lf.get("breadth")):
            rows.append({
                "指标": f"{prediction.FEATURE_LABELS['breadth']}（{pd.Timestamp(mm['latest_breadth_date']).date()}）",
                "当前值": fmt_pct(lf["breadth"]), "历史分位": "—", "历史均值": "—",
            })
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True, height=265)
        st.caption(f"数据：{mm['source']}。特征：20/60 日动量、20/60 日波动、偏离 200 日均线、距 252 日高点回撤。")
        st.markdown(
            f'<div class="note-box">模型给出上涨概率 <b>{mm["latest_prob"]:.1%}</b>（logit {mm["latest_logit"]:+.3f}）。'
            '这是历史规律外推的概率，不是“明天会涨”的预测；当前特征与训练样本可能不同，模型会失效。'
            '决定逻辑见下方“模型如何做决定”。</div>',
            unsafe_allow_html=True,
        )

    section_title("模型如何做决定（透明拆解）", "标准化 Logistic 系数 + 赔率比 + 本次观测的 log-odds 贡献")
    coef = mm["coef_table"].copy()
    c1, c2 = st.columns([1.25, 1.0], gap="medium")
    with c1:
        disp = pd.DataFrame({
            "特征": coef["label"],
            "标准化系数": coef["coef"].map(lambda x: f"{x:+.3f}"),
            "赔率比": coef["odds_ratio"].map(lambda x: f"{x:.3f}"),
            "当前值": coef["latest_value"].map(lambda x: f"{x:+.2%}"),
            "当前 z": coef["latest_z"].map(lambda x: f"{x:+.2f}"),
            "本次贡献": coef["contribution"].map(lambda x: f"{x:+.3f}"),
        })
        st.dataframe(disp, width="stretch", hide_index=True)
        st.caption(
            f"截距 {mm['intercept']:+.3f} + Σ贡献 {coef['contribution'].sum():+.3f} = logit {mm['latest_logit']:+.3f}；"
            f"sigmoid(logit) = {mm['latest_prob']:.1%}。系数来自全样本 L2 正则 Logistic（C=1.0），每 +1 标准差特征的 log-odds 变化。"
        )
    with c2:
        fig = go.Figure(go.Bar(
            x=coef["contribution"], y=coef["label"], orientation="h",
            marker_color=[GREEN if v > 0 else RED for v in coef["contribution"]],
            hovertemplate="%{y}<br>log-odds 贡献 %{x:+.3f}<extra></extra>",
        ))
        style_fig(fig, height=290, legend=False)
        fig.update_layout(xaxis_title="对 log-odds 的贡献")
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)
        st.caption("正贡献提高上涨概率，负贡献降低。方法页解释为何这只是统计外推，不是因果规律。")

    section_title("评估、校准与稳健性", "概率必须用校准与适当评分规则检验，而不是只看准确率")
    c1, c2, c3 = st.columns([1.1, 1.0, 1.05], gap="medium")
    with c1:
        st.markdown('<div class="section-sub">概率校准</div>', unsafe_allow_html=True)
        cal = mm["calibration"].copy()
        cal_disp = pd.DataFrame({
            "预测概率区间": cal["bin"].astype(str),
            "月份数": cal["months"].astype(int),
            "平均预测": cal["pred_mean"].map(lambda x: f"{x:.1%}"),
            "实际上涨率": cal["actual_rate"].map(lambda x: f"{x:.1%}"),
        })
        st.dataframe(cal_disp, width="stretch", hide_index=True, height=220)
        hi = cal[cal["pred_mean"] >= 0.65]
        if len(hi):
            hr = hi.iloc[0]
            st.caption(
                f"高概率区间（平均预测 {hr['pred_mean']:.1%}）实际仅 {hr['actual_rate']:.1%}：模型在高端偏过度自信。"
            )
        else:
            st.caption("各概率区间平均预测与实际上涨率应接近；偏离越大校准越差。")
    with c2:
        st.markdown('<div class="section-sub">相对基准的表现</div>', unsafe_allow_html=True)
        base_disp = pd.DataFrame([
            {"基准": "模型（6 因子）", "准确率": fmt_pct(acc), "AUC": f"{mm['auc']:.2f}", "Brier": f"{mm['brier']:.3f}"},
            {"基准": "训练集多数类", "准确率": fmt_pct(mm["majority_acc"]), "AUC": "0.50", "Brier": "—"},
            {"基准": "全猜涨", "准确率": fmt_pct(mm["always_up"]), "AUC": "—", "Brier": "—"},
            {"基准": "全猜跌", "准确率": fmt_pct(mm["always_down"]), "AUC": "—", "Brier": "—"},
            {"基准": "站上/跌破 200 日线", "准确率": fmt_pct(mm["rule_acc"]), "AUC": "—", "Brier": "—"},
        ])
        st.dataframe(base_disp, width="stretch", hide_index=True, height=220)
        st.caption("多数类基准来自每个滚动窗口的训练集；全猜涨/跌为整个样本外区间。")
    with c3:
        st.markdown('<div class="section-sub">加入市场宽度（7 因子）</div>', unsafe_allow_html=True)
        wb_disp = pd.DataFrame([
            {"指标": "样本外月数", "6 因子主模型": f"{mm['n_pred']}", "7 因子对照": f"{wb.get('n_pred', '—')}"},
            {"指标": "准确率", "6 因子主模型": fmt_pct(acc), "7 因子对照": fmt_pct(wb.get("accuracy", np.nan))},
            {"指标": "AUC", "6 因子主模型": f"{mm['auc']:.2f}", "7 因子对照": f"{wb.get('auc', np.nan):.2f}"},
            {"指标": "Brier Skill", "6 因子主模型": f"{mm['brier_skill']:+.3f}", "7 因子对照": f"{wb.get('brier_skill', np.nan):+.3f}"},
            {"指标": "多数类基准", "6 因子主模型": fmt_pct(mm["majority_acc"]), "7 因子对照": fmt_pct(wb.get("majority_acc", np.nan))},
        ])
        st.dataframe(wb_disp, width="stretch", hide_index=True, height=220)
        st.caption("宽度仅 2017 年后可得且受当前成分股影响；加入后样本更短、表现未改善，因此主模型保持 6 因子。")
    st.markdown(
        '<div class="note-box">统计结论（如实）：长历史模型准确率略低于“总是预测训练集多数类”，AUC 置信区间包含 0.5，'
        'Brier Skill 为负——公开价格特征里没有稳定、可规模化的方向 alpha。系统提供的是透明概率与风险提示，不是确定性预测。</div>',
        unsafe_allow_html=True,
    )

    latest, sig = get_latest_signal()
    section_title(
        "最新个股排序 · 量价模型（非概率）",
        f"信号日 {pd.Timestamp(latest).date()} · 全部 31 个因子中，只有量价因子覆盖到 2026；"
        f"文本/基本面因子最新有效截面截至 {get_status()['factor_panel'].get('last_fundamental_date', '2025-04')}",
    )
    top = sig.head(20).copy()
    bottom = sig.tail(10).copy().sort_values("score")

    def _sig_disp(d: pd.DataFrame) -> pd.DataFrame:
        out = d[["code", "name", "industry", "score", "momentum_12_1", "low_vol_60d", "illiquidity_amount_20d"]].copy()
        out.columns = ["代码", "名称", "行业", "综合得分", "12-1月动量", "低波动60D", "非流动性20D"]
        out["综合得分"] = out["综合得分"].map(lambda x: f"{x:+.2f}")
        for col in ["12-1月动量", "低波动60D"]:
            out[col] = out[col].map(lambda x: f"{x:+.1%}" if pd.notna(x) else "—")
        out["非流动性20D"] = out["非流动性20D"].map(lambda x: f"{x:+.3f}" if pd.notna(x) else "—")
        return out

    c1, c2 = st.columns([1.5, 1.0], gap="medium")
    with c1:
        st.markdown('<div class="section-sub">横截面得分前 20（高分候选，非买入建议）</div>', unsafe_allow_html=True)
        st.dataframe(_sig_disp(top), width="stretch", hide_index=True, height=520)
    with c2:
        st.markdown('<div class="section-sub">横截面得分最低 10</div>', unsafe_allow_html=True)
        st.dataframe(_sig_disp(bottom), width="stretch", hide_index=True, height=360)
        st.caption("得分 = 动量、低波动、非流动性四个量价因子的 rank 标准化等权合成；它是排序分数，不是概率，也不含风险控制。")

    _oos_ok = oos_display_authorized()
    _bt_end = "2026-09-30" if _oos_ok else "2023-12-31"
    bt = get_backtest("price_trend", 30, "2019-01-31", _bt_end, 10.0,
                      authorize_oos=_oos_ok, purpose="prediction_page_history_display")
    _scope_note = "" if _oos_ok else "（未勾选侧栏准样本外授权：默认安全窗 2019–2023，持有至 2024-02）"
    st.markdown(
        f'<div class="note-box">历史检验（量价多因子策略，{bt.metrics["start"]} → {bt.metrics["end"]}{_scope_note}，含当前成分股幸存者偏差，基准为沪深300全收益）：'
        f'年化 {fmt_pct(bt.metrics["ann_return"])} · 夏普 {bt.metrics["sharpe"]:.2f} · 月度胜率 {bt.metrics["monthly_win_rate"]:.1%} · '
        f'最大回撤 {fmt_pct(bt.metrics["max_drawdown"])} · 相对基准超额 {fmt_pct(bt.metrics["excess_ann"])}。'
        '注意：这是回测结果，不是未来收益承诺；单因子 IC 通常只有 0.02–0.05。模型信号仅供研究，不构成买卖建议。</div>',
        unsafe_allow_html=True,
    )
    disclaimer()


# ---------------------------------------------------------------------------
# Page: Text alpha
# ---------------------------------------------------------------------------
def _chips(words: list[str], cls: str = "chip", limit: int | None = None) -> str:
    use = words[:limit] if limit else words
    return "".join(f'<span class="{cls}">{html.escape(w)}</span>' for w in use)


def render_text_alpha() -> None:
    page_header("文本因子", "年报 AI 与数字化转型披露指数 · 姚加权 73 词 × 吴非 76 词", ["年报文本", "AI 披露", "数字化披露", "2015–2023"])
    panel = get_panel()
    summary = get_summary("2019-01-31", "2024-12-31")
    q = get_quantile("text_ai", "2019-01-31", "2024-12-31")
    yearly = panel.groupby("year").agg(
        n=("code", "nunique"),
        ai_mean=("ln_ai", "mean"),
        dt_mean=("ln_dt", "mean"),
        ai_cov=("ln_ai", lambda s: float((s > 0).mean())),
    ).reset_index()
    p2023 = panel[panel["year"] == 2023].copy()
    ai_ic = summary.loc["text_ai"]
    dt_ic = summary.loc["text_dt"]
    q_ann = analysis.annualize(q[5] - q[1]) if not q.empty else np.nan

    render_kpis([
        {"label": "2023 平均 AI 强度", "value": f"{p2023['ln_ai'].mean():.2f}",
         "hint": f"ln(1+词频) · {len(p2023)} 家公司"},
        {"label": "AI 披露公司占比", "value": f"{(p2023['ln_ai'] > 0).mean():.1%}",
         "hint": "2023 年 ln_ai > 0"},
        {"label": "词典规模", "value": "73 + 76 词",
         "hint": "姚加权 2024 · 吴非 2021"},
        {"label": "AI 因子平均 IC", "value": f"{ai_ic['mean_ic']:.3f}",
         "tone": "pos" if ai_ic["mean_ic"] > 0 else "neg",
         "hint": f"ICIR {ai_ic['ic_ir']:.2f} · 数字化 IC {dt_ic['mean_ic']:.3f}"},
    ])

    c1, c2 = st.columns([1.4, 1.0], gap="medium")
    with c1:
        section_title("年度平均披露强度", "沪深300 公司 · 2015–2023 年报")
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=yearly["year"], y=yearly["ai_mean"], mode="lines+markers",
                                 name="AI 披露 ln(1+词频)", line=dict(color=CYAN, width=2.4),
                                 marker=dict(size=6), hovertemplate="%{x}<br>AI 均值 %{y:.3f}<extra></extra>"))
        fig.add_trace(go.Scatter(x=yearly["year"], y=yearly["dt_mean"], mode="lines+markers",
                                 name="数字化披露 ln(1+词频)", line=dict(color=PURPLE, width=2.0),
                                 marker=dict(size=5), hovertemplate="%{x}<br>DT 均值 %{y:.3f}<extra></extra>"))
        style_fig(fig, height=330, legend=True)
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)
    with c2:
        section_title("2023 年行业 AI 披露 Top 12", "行业平均 ln_ai · 至少 3 家公司")
        ind = p2023.groupby("industry").agg(ai=("ln_ai", "mean"), n=("code", "size")).query("n >= 3")
        ind = ind.sort_values("ai").tail(12)
        fig = go.Figure(go.Bar(
            x=ind["ai"].values, y=ind.index, orientation="h",
            marker_color=CYAN, opacity=0.8,
            hovertemplate="%{y}: %{x:.2f}<extra></extra>",
        ))
        style_fig(fig, height=330, legend=False)
        fig.update_yaxes(tickfont=dict(size=10))
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)

    c1, c2 = st.columns([1.4, 1.0], gap="medium")
    with c1:
        section_title("2023 年 AI 披露强度 Top 15", "按 ln(1+AI词频) 排序")
        top = p2023.sort_values("ln_ai", ascending=False).head(15).copy()
        disp = top[["code", "name", "industry", "ln_ai", "ln_dt", "roa"]].copy()
        disp.columns = ["代码", "名称", "行业", "AI 强度", "数字化", "ROA"]
        for c in ["AI 强度", "数字化"]:
            disp[c] = disp[c].map(lambda x: f"{x:.2f}")
        disp["ROA"] = disp["ROA"].map(lambda x: f"{x * 100:.2f}%" if pd.notna(x) else "—")
        st.dataframe(disp, width="stretch", hide_index=True, height=380)
    with c2:
        section_title("文本 AI 因子 · 五分组月均收益", "2019–2024 · 下月收益")
        means = q.mean() * 100.0
        fig = go.Figure(go.Bar(
            x=[f"Q{i}" for i in means.index], y=means.values,
            marker_color=QUANTILE_COLORS[: len(means)],
            text=[f"{v:+.2f}%" for v in means.values], textposition="outside",
            hovertemplate="%{x}: %{y:.2f}% / 月<extra></extra>",
        ))
        style_fig(fig, height=380, legend=False)
        fig.update_yaxes(title_text="月均收益（%）")
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)
        st.caption(f"Q5−Q1 多空年化（未扣成本）：{fmt_pct(q_ann)}")

    with st.expander("AI / 数字化词典词表"):
        ai_words = data_store.load_ai_words()
        dt_words = data_store.load_dt_words()
        c1, c2 = st.columns(2, gap="medium")
        with c1:
            st.markdown(f"**AI 词典 · {len(ai_words)} 词** （姚加权等，2024）", unsafe_allow_html=True)
            st.markdown(_chips(ai_words, "chip", 40), unsafe_allow_html=True)
        with c2:
            st.markdown(f"**数字化转型词典 · {len(dt_words)} 词** （吴非等，2021）", unsafe_allow_html=True)
            st.markdown(_chips(dt_words, "chip alt", 40), unsafe_allow_html=True)
        st.caption("完整词表与来源见 config/dictionaries/。")

    st.markdown(
        '<div class="note-box">文本指数来自既有研究面板（2015–2023 年报词频，ln(1+词频)），'
        '按年报披露可用性滞后：5–12 月使用上一年年报，1–4 月使用前两年年报。'
        'v0.1 未从 PDF 重新抽取；后续版本将用 cninfo MCP 下载年报并对 2024–2025 更新。</div>',
        unsafe_allow_html=True,
    )
    disclaimer()


# ---------------------------------------------------------------------------
# Page: Paper trading
# ---------------------------------------------------------------------------
def render_paper() -> None:
    _oos_ok = oos_display_authorized()
    _p_end = "2026-09-30" if _oos_ok else "2024-10-31"
    page_header("模拟交易", "量价多因子策略 · 纸面组合（历史仿真）", ["模拟盘", "非实盘", "初始 ¥1,000,000", "2024–2026" if _oos_ok else "2024 安全窗"])
    if not _oos_ok:
        st.info("模拟盘 2025–2026 属准样本外、默认锁定：当前只显示 2024 安全窗口（信号至 2024-10，持有至 2024-12）。在左侧勾选「授权查看准样本外展示」可查看完整 2024–2026（访问会记日志）。")
    try:
        res = get_backtest("price_trend", 30, "2024-01-31", _p_end, 10.0,
                           authorize_oos=_oos_ok, purpose="paper_page_display")
    except Exception as exc:  # noqa: BLE001
        st.error(f"模拟盘回测失败：{exc!r}")
        return
    m = res.metrics
    latest_signal = res.periods.iloc[-1]["signal_date"]
    latest_exec = res.periods.iloc[-1]["exec_date"]
    latest = res.latest_holdings.copy()

    render_kpis([
        {"label": "账户净值", "value": f"¥{res.equity.iloc[-1]:,.0f}",
         "delta": f"累计 {fmt_pct(m['total_return'])}", "tone": "pos" if m["total_return"] > 0 else "neg",
         "hint": f"初始 ¥{DEFAULT_CAPITAL:,.0f}"},
        {"label": "年化收益", "value": fmt_pct(m["ann_return"]), "hint": f"同期基准 {fmt_pct(m['bench_ann_return'])}"},
        {"label": "最大回撤", "value": fmt_pct(m["max_drawdown"]), "tone": "neg", "hint": f"夏普 {m['sharpe']:.2f}"},
        {"label": "相对沪深300", "value": fmt_pct(m["excess_ann"]),
         "tone": "pos" if m["excess_ann"] > 0 else "neg", "hint": f"信息比率 {m['information_ratio']:.2f}"},
        {"label": "最新信号日", "value": str(latest_signal.date()),
         "hint": f"成交日 {latest_exec.date()} · 共 {len(latest)} 只"},
    ])

    c1, c2 = st.columns([1.65, 1.0], gap="medium")
    with c1:
        section_title("模拟盘净值", f"{m['start']} → {m['end']} · 初始 = 1")
        eq = res.equity / DEFAULT_CAPITAL
        bn = res.benchmark / DEFAULT_CAPITAL
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=eq.index, y=eq, mode="lines", name="模拟盘",
                                 line=dict(color=GREEN, width=2.3), fill="tozeroy",
                                 fillcolor="rgba(34,197,94,0.08)",
                                 hovertemplate="%{x|%Y-%m-%d}<br>模拟盘 %{y:.3f}<extra></extra>"))
        fig.add_trace(go.Scatter(x=bn.index, y=bn, mode="lines", name="沪深300全收益",
                                 line=dict(color="#94a3b8", width=1.4, dash="dot")))
        style_fig(fig, height=390, legend=True)
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)
    with c2:
        section_title("最新持仓行业分布", "Top 30 等权")
        ind = latest.groupby("industry")["weight"].sum().sort_values(ascending=False)
        if len(ind) > 8:
            ind = pd.concat([ind.head(8), pd.Series({"其他": ind.iloc[8:].sum()})])
        fig = go.Figure(go.Pie(
            labels=ind.index, values=ind.values, hole=0.62, textinfo="percent",
            textfont=dict(size=10, color="#e2e8f0"),
            marker=dict(colors=[GREEN, CYAN, BLUE, AMBER, PURPLE, PINK, "#38bdf8", "#34d399", "#fbbf24"],
                        line=dict(color="#0b1220", width=1.5)),
            hovertemplate="%{label}<br>%{value:.1%}<extra></extra>",
        ))
        style_fig(fig, height=390, legend=True)
        fig.update_layout(legend=dict(orientation="v", x=1.02, y=0.5, font=dict(size=10, color="#94a3b8")))
        st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)

    c1, c2 = st.columns([1.65, 1.0], gap="medium")
    with c1:
        section_title("最新持仓明细", f"信号日 {latest_signal.date()} · 等权 Top 30")
        disp = latest[["code", "name", "industry", "score", "weight"]].copy()
        disp.columns = ["代码", "名称", "行业", "得分", "权重"]
        disp["得分"] = disp["得分"].map(lambda x: f"{x:.2f}")
        disp["权重"] = disp["权重"].map(lambda x: f"{x:.2%}")
        st.dataframe(disp, width="stretch", hide_index=True, height=390)
    with c2:
        section_title("最近调仓", "净收益与基准对比")
        p = res.periods.tail(9).copy()
        pd_disp = pd.DataFrame({
            "信号日": p["signal_date"].dt.strftime("%m-%d"),
            "换手": p["turnover"].map(lambda x: f"{x:.0%}"),
            "净收益": p["net_return"].map(lambda x: f"{x:+.2%}"),
            "基准": p["benchmark_return"].map(lambda x: f"{x:+.2%}"),
        })
        st.dataframe(pd_disp, width="stretch", hide_index=True, height=390)

    st.markdown(
        '<div class="note-box">模拟盘为历史仿真（paper trading），不接任何券商、不产生真实委托。'
        '策略仅使用量价因子（动量、低波动、非流动性），覆盖至 2026 年；基准为沪深300全收益（H00300）；'
        '与策略回测页一样存在当前成分股幸存者偏差。风格归因显示该组合 α 不显著（年化约 +2.5%，t=0.87），'
        '匹配随机 30 只安慰剂也不优于同风格随机（详见 docs/attribution_audit.md）；不要把历史仿真当可复制 alpha。</div>',
        unsafe_allow_html=True,
    )
    disclaimer()


# ---------------------------------------------------------------------------
# Page: Intelligent search (stocks + funds + ETFs + indices; watchlist)
# ---------------------------------------------------------------------------
def _watchlist_snapshot(items: list[dict]) -> pd.DataFrame:
    fund_codes = tuple(w["code"] for w in items if str(w.get("symbol", "")).startswith("jj"))
    fq = get_fund_quotes(fund_codes) if fund_codes else pd.DataFrame()
    fq_idx = fq.set_index("code") if not fq.empty else pd.DataFrame()
    rows = []
    for w in items:
        sym, code, name, typ = str(w.get("symbol", "")), str(w.get("code", "")), w.get("name", ""), w.get("type", "")
        if sym.startswith("jj"):
            if not fq_idx.empty and code in fq_idx.index:
                r = fq_idx.loc[code]
                dt = r["date"]
                rows.append({
                    "名称": name or r["name"], "代码": code, "类型": typ,
                    "最新净值": f"{float(r['unit_nav']):,.4f}" if pd.notna(r["unit_nav"]) else "—",
                    "累计净值": f"{float(r['accum_nav']):,.4f}" if pd.notna(r["accum_nav"]) else "—",
                    "日涨跌": f"{float(r['pct']):+.2f}%" if pd.notna(r["pct"]) else "—",
                    "日期/时间": dt.strftime("%Y-%m-%d") if pd.notna(dt) else "—",
                })
            else:
                rows.append({"名称": name, "代码": code, "类型": typ, "最新净值": "—", "累计净值": "—",
                             "日涨跌": "—", "日期/时间": "—"})
        else:
            q = get_asset_quote(sym)
            if not q.empty and pd.notna(q.iloc[0].get("price")):
                r = q.iloc[0]
                ts = r["timestamp"]
                rows.append({
                    "名称": name or r["name"], "代码": code, "类型": typ,
                    "最新净值": f"{float(r['price']):,.2f}",
                    "累计净值": "—",
                    "日涨跌": f"{float(r['pct']):+.2f}%" if pd.notna(r["pct"]) else "—",
                    "日期/时间": ts.strftime("%Y-%m-%d %H:%M") if pd.notna(ts) else "—",
                })
            else:
                rows.append({"名称": name, "代码": code, "类型": typ, "最新净值": "—", "累计净值": "—",
                             "日涨跌": "—", "日期/时间": "—"})
    return pd.DataFrame(rows)


def _render_security_detail(row: pd.Series, watchlist_items: list[dict]) -> None:
    symbol, code, name, typ, market = str(row["symbol"]), str(row["code"]), str(row["name"]), str(row["type"]), str(row["market"])
    c1, c2 = st.columns([3.2, 1.0])
    with c1:
        section_title(f"{name} · {code}", f"{typ} · 市场 {market.upper()} · 腾讯行情符号 {symbol}")
    with c2:
        in_watch = any(w.get("symbol") == symbol for w in watchlist_items)
        if in_watch:
            if st.button("从自选移除", key=f"wl_rm_{symbol}", width="stretch"):
                search.save_watchlist([w for w in watchlist_items if w.get("symbol") != symbol])
                st.rerun()
        else:
            if st.button("加入自选", key=f"wl_add_{symbol}", width="stretch"):
                new_item = {"symbol": symbol, "code": code, "name": name, "type": typ,
                            "category": str(row.get("category", ""))}
                search.save_watchlist(watchlist_items + [new_item])
                st.rerun()

    if symbol.startswith("jj"):
        fq = get_fund_quotes((code,))
        if fq.empty or pd.isna(fq.iloc[0].get("unit_nav")):
            st.warning("基金净值暂不可用（腾讯接口无返回）。")
        else:
            r = fq.iloc[0]
            dt = r["date"].strftime("%Y-%m-%d") if pd.notna(r["date"]) else "—"
            render_kpis([
                {"label": "单位净值", "value": f"{float(r['unit_nav']):,.4f}", "hint": f"净值日期 {dt}"},
                {"label": "累计净值", "value": f"{float(r['accum_nav']):,.4f}", "hint": name},
                {"label": "日涨跌", "value": f"{float(r['pct']):+.2f}%" if pd.notna(r["pct"]) else "—",
                 "tone": "pos" if pd.notna(r["pct"]) and r["pct"] >= 0 else "neg", "hint": "场外基金净值（非实时成交价）"},
                {"label": "类型 / 代码", "value": typ, "hint": f"{code} · 腾讯基金行情"},
            ])
        hist = get_fund_history(code, 180)
        if not hist.empty:
            section_title("历史净值走势", f"近 {len(hist)} 个净值日 · 东方财富公开净值数据 · 截至 {hist['date'].max().date()}")
            fig = go.Figure()
            fig.add_trace(go.Scatter(
                x=hist["date"], y=hist["unit_nav"], mode="lines", name="单位净值",
                line=dict(color=CYAN, width=2.0),
                hovertemplate="%{x|%Y-%m-%d}<br>单位净值 %{y:.4f}<extra></extra>",
            ))
            fig.add_trace(go.Scatter(
                x=hist["date"], y=hist["accum_nav"], mode="lines", name="累计净值",
                line=dict(color=BLUE, width=1.4, dash="dot"),
                hovertemplate="%{x|%Y-%m-%d}<br>累计净值 %{y:.4f}<extra></extra>",
            ))
            style_fig(fig, height=300, legend=True)
            st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)
        st.markdown(
            '<div class="note-box">场外基金按每日净值申赎，净值一般 T+1 公布（QDII 可能再延后）；'
            '页面显示的是最近公布净值，不是盘中实时成交价。基金有风险，历史净值不代表未来收益；仅供学习研究，不构成投资建议。</div>',
            unsafe_allow_html=True,
        )
        return

    q = get_asset_quote(symbol)
    if q.empty or pd.isna(q.iloc[0].get("price")):
        st.warning("实时行情暂不可用（腾讯接口无返回或该代码无报价）。")
        return
    r = q.iloc[0]
    pct = float(r["pct"]) if pd.notna(r["pct"]) else np.nan
    amt_yi = float(r["amount_wan"]) / 10000.0 if pd.notna(r.get("amount_wan")) else np.nan
    ts = r["timestamp"].strftime("%Y-%m-%d %H:%M:%S") if pd.notna(r["timestamp"]) else "—"
    render_kpis([
        {"label": "最新价 / 点位", "value": f"{float(r['price']):,.2f}",
         "delta": f"{pct:+.2f}%" if pd.notna(pct) else None,
         "tone": "pos" if pd.notna(pct) and pct >= 0 else "neg", "hint": f"{ts} · 腾讯行情"},
        {"label": "今开 / 昨收", "value": f"{_f2(r['open'])} / {_f2(r['prev_close'])}", "hint": "实时快照"},
        {"label": "成交额 / 换手", "value": f"{_f2(amt_yi)} 亿 / {_f2(r['turnover'])}%", "hint": "成交额单位：亿元"},
        {"label": "PE / 总市值", "value": f"{_f2(r['pe'])} / {_f2(r['market_cap_yi'])} 亿", "hint": "腾讯行情口径，指数/ETF 可能为空"},
    ])

    if typ == "A股":
        uni_codes = set(get_universe()["code"].astype(str))
        if code in uni_codes:
            st.caption("该股在当前沪深300研究样本中：可在「行情中心」查看完整日线、实时 LIVE 条与 20 日涨跌榜；因子/回测覆盖以研究样本为准。")
        else:
            st.caption("该股不在当前沪深300研究样本：这里只展示实时行情与本地日线（用于搜索/观察），不参与本平台的因子排名与回测。")
        hist = get_stock_history(code)
        if len(hist) > 20:
            h = hist.tail(250).copy()
            h["ma20"] = hist["close"].rolling(20).mean().tail(250).values
            h["ma60"] = hist["close"].rolling(60).mean().tail(250).values
            section_title("日线走势（最近 250 个交易日）", f"本地 RQAlpha 数据包 · 截至 {hist['date'].max().date()} · 不复权收盘价（实时价见上方）")
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=h["date"], y=h["close"], mode="lines", name="收盘价",
                                     line=dict(color=BLUE, width=2.0)))
            fig.add_trace(go.Scatter(x=h["date"], y=h["ma20"], mode="lines", name="MA20",
                                     line=dict(color=AMBER, width=1.2)))
            fig.add_trace(go.Scatter(x=h["date"], y=h["ma60"], mode="lines", name="MA60",
                                     line=dict(color=PURPLE, width=1.2)))
            style_fig(fig, height=300, legend=True)
            st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG)
        else:
            st.caption("本地暂无该股足够日线数据。")
        section_title("四位基金经理视角", "who-is-the-best-manager · 季度前十大持仓 + 方法定位（研究学习辅助，非投资建议）")
        md = get_manager_consult(name)
        if md:
            st.markdown(md)
        else:
            st.caption("暂未取到四经理视角。")
        st.caption(
            "口径说明：只反映公开季报前十大持仓的季度快照，不是完整持仓或逐笔买卖；"
            "语料没有直接谈过的主题只做方法推演、不代表本人观点。skill 许可为非商用，仅用于个人学习研究。"
        )
    else:
        st.caption("ETF / LOF / 指数当前展示实时快照；指数历史请参考「总览」的沪深300全周期走势或 RQAlpha 数据。")
    disclaimer()


def render_search() -> None:
    page_header(
        "智能搜索",
        "A股 / 公募基金 / ETF / LOF / 指数 统一搜索 · 名称、代码、拼音 · 实时价格与净值 · 自选",
        ["全A股", "基金/ETF/指数", "拼音/错别字容错", "实时净值", "四经理视角"],
    )
    if "pending_search" in st.session_state:
        st.session_state["search_page_input"] = str(st.session_state.pop("pending_search"))
    q = st.text_input(
        "搜索股票、基金、ETF 或指数",
        key="search_page_input",
        placeholder="例如：长飞光纤 / 贵州茅台 / 南方纳斯达克100 / 华泰柏瑞中证红利低波 / 016452 / cfgx",
    )
    examples = ["长飞光纤", "贵州茅台", "南方纳斯达克100", "华泰柏瑞中证红利低波", "沪深300"]
    ex_cols = st.columns(len(examples), gap="small")
    for col, ex in zip(ex_cols, examples):
        if col.button(ex, key=f"search_ex_{ex}", width="stretch"):
            st.session_state["pending_search"] = ex
            st.rerun()

    items = search.load_watchlist()
    qs = q.strip()
    if qs:
        res = get_search_results(qs, limit=30)
        if res.empty:
            st.warning("没有找到匹配的股票 / 基金 / 指数。可以换个简称、6 位代码或拼音缩写（如 601869 / cfgx）再试。")
        else:
            st.caption(f"共 {len(res)} 条结果 · 数据源：腾讯 smartbox（A股/基金/ETF/指数；按需求不含港美股）· 支持常见错别字归一化")
            show = res[["code", "name", "type"]].copy()
            show.columns = ["代码", "名称", "类型"]
            st.dataframe(show, width="stretch", hide_index=True, height=min(260, 40 + 35 * len(show)))
            idx = st.selectbox(
                "选择要查看的标的", list(range(len(res))),
                format_func=lambda i: f"{res.iloc[i]['name']} · {res.iloc[i]['code']} · {res.iloc[i]['type']}",
                key=f"search_sel_{qs}",
            )
            selected = res.iloc[int(idx)]
            _render_security_detail(selected, items)
            st.divider()

    section_title("我的自选", "本地自选（保存在 data/watchlist.json，可在结果详情中添加/移除）。示例：南方纳斯达克100指数(QDII)A 016452、华泰柏瑞中证红利低波动ETF联接A 007466")
    snap = _watchlist_snapshot(items)
    if snap.empty:
        st.caption("自选为空。搜索一只股票或基金后点击「加入自选」。")
    else:
        st.dataframe(snap, width="stretch", hide_index=True, height=min(260, 40 + 35 * len(snap)))
        st.caption("净值/价格来自腾讯公开行情；场外基金净值为最近公布净值（通常 T+1）；训练/回测用途请以 RQAlpha 数据包为准。")
    if not qs:
        st.markdown(
            '<div class="note-box">使用提示：直接输入名称、6 位代码或拼音首字母（例如 长飞光纤 / 601869 / cfgx）；'
            '基金支持全称、简称与常见错别字（如“华泰博瑞/地波动/连接”会自动纠正）。'
            '股票详情附带四位基金经理的季度持仓/方法视角，仅作研究学习辅助，不构成投资建议。</div>',
            unsafe_allow_html=True,
        )
    disclaimer()


# ---------------------------------------------------------------------------
# Page: Adversarial review (four manager red team)
# ---------------------------------------------------------------------------
def render_adversarial() -> None:
    page_header(
        "对抗审查",
        "四位基金经理独立红队 + 裁判：审最新组合、换手/持有期、产业周期、成长确定性与统计口径",
        ["郑希 · 张坤 · 武阳 · 金梓才", "独立红队", "季度前十大口径", "非投资建议"],
    )
    if not adversarial.skill_available():
        st.warning("未检测到 who-is-the-best-manager skill（或路径不可用），四经理视角/报告将不可用；自动证据包仍可查看。")
    st.markdown(
        '<div class="note-box">审查素材来自公开季报前十大持仓与公开语料（季度快照、非逐笔）与系统自动计算的组合指标；'
        'who-is-the-best-manager 为 PolyForm Noncommercial 许可，仅用于个人学习研究。'
        '下面所有质疑都是“红队视角”，不是对股票的推荐或交易指令。</div>',
        unsafe_allow_html=True,
    )
    _oos_ok = oos_display_authorized()
    _end_pt = "2026-09-30" if _oos_ok else "2023-12-31"
    _end_mf = "2024-12-31" if _oos_ok else "2023-12-31"
    try:
        ev_pt = get_review_metrics("price_trend", "2019-01-31", _end_pt, authorize_oos=_oos_ok)
        ev_mf = get_review_metrics("multifactor", "2019-01-31", _end_mf, authorize_oos=_oos_ok)
        render_kpis([
            {"label": "当前模拟组合 · 年化换手", "value": f"{ev_pt['annualized_turnover']:.1f} 倍",
             "hint": f"月度换手 {ev_pt['avg_turnover_monthly']:.1%} · 隐含持有约 {ev_pt['implied_holding_months']:.1f} 个月"},
            {"label": "当前模拟组合 · 集中度", "value": f"Top10 {ev_pt['top10_weight']:.1%}",
             "hint": f"{ev_pt['n_holdings_latest']} 只等权 · 行业 HHI {ev_pt['industry_hhi']:.3f}"},
            {"label": "当前模拟组合 · 超额", "value": fmt_pct(ev_pt["excess_ann"]),
             "tone": "pos" if ev_pt["excess_ann"] > 0 else "neg",
             "hint": f"夏普 {ev_pt['sharpe']:.2f} · 最大回撤 {fmt_pct(ev_pt['max_drawdown'])}"},
            {"label": "多因子研究组合 · 超额", "value": fmt_pct(ev_mf["excess_ann"]),
             "tone": "pos" if ev_mf["excess_ann"] > 0 else "neg",
             "hint": f"{ev_mf['start']}→{ev_mf['end']} · 年化换手 {ev_mf['annualized_turnover']:.1f} 倍 · 夏普 {ev_mf['sharpe']:.2f}"},
        ])
    except Exception as exc:  # noqa: BLE001
        st.warning(f"自动指标暂不可用：{exc!r}")

    cols = st.columns(4, gap="small")
    for col, (mname, info) in zip(cols, adversarial.MANAGERS.items()):
        with col:
            st.markdown(
                f'<div class="info-card" style="min-height:190px">'
                f'<div class="info-label">{html.escape(mname)} · {html.escape(info["firm"])}</div>'
                f'<div class="info-value">{html.escape(info["label"])}</div>'
                f'<div class="info-desc"><b>关心</b>：{html.escape(info["lens"])}<br><br>'
                f'<b>红队会问</b>：{html.escape(info["red_team_question"])}</div></div>',
                unsafe_allow_html=True,
            )

    c1, c2 = st.columns([1.3, 1.0], gap="medium")
    with c1:
        section_title("四经理红队审查报告", "四位独立视角 + 中性裁判的汇总（由对抗审查工作流生成）")
        report = adversarial.load_saved_report()
        if report:
            st.markdown(report)
        else:
            st.info("尚未生成 red-team 报告。请运行对抗审查生成流程，或先查看右侧自动证据包。")
    with c2:
        section_title("自动证据包", "系统自动计算，页面实时生成（可复算）")
        if not _oos_ok:
            st.caption("未勾选侧栏准样本外授权：证据包使用安全窗口（量价 2019–2023，持有至 2024-02）。完整 2026-09-30 证据需勾选授权（记日志）。")
        st.markdown(get_evidence_markdown("price_trend", _end_pt, authorize_oos=_oos_ok))
        with st.expander(f"多因子增强（{ev_mf['start']}→{ev_mf['end']}）自动证据摘要"):
            if "ev_mf" in locals():
                fp = ev_mf.get("fundamental_profile") or {}
                if fp:
                    roa_f = (fp.get("fields") or {}).get("quality_roa", {})
                    roa_txt = (
                        f"ROA 可得 {roa_f.get('n')}/{roa_f.get('n_total')} 均值 {roa_f.get('mean', float('nan')):.3f}"
                        if roa_f else "ROA 无覆盖"
                    )
                    fp_txt = (
                        f"{fp.get('cross_section_date')} 截面（按滞后规则 = {fp.get('annual_report_year')} 年报）；{roa_txt}；"
                        f"四字段齐全 {fp.get('n_covered')}/{fp.get('n_total')}（该子集均值不代表全组合）；缺失行业："
                        f"{'、'.join(fp.get('missing_industries') or ['无'])}"
                    )
                else:
                    fp_txt = "无可用基本面覆盖"
                st.markdown(
                    f"- 年化 {ev_mf['ann_return']:.1%}；夏普 {ev_mf['sharpe']:.2f}；最大回撤 {ev_mf['max_drawdown']:.1%}；"
                    f"相对沪深300全收益超额 {ev_mf['excess_ann']:.1%}\n"
                    f"- 年化换手 ≈ {ev_mf['annualized_turnover']:.1f} 倍；隐含持有 ≈ {ev_mf['implied_holding_months']:.1f} 个月\n"
                    f"- 行业 HHI {ev_mf['industry_hhi']:.3f}；最大行业 {ev_mf['top_industry']}（{ev_mf['top_industry_weight']:.1%}）\n"
                    f"- 基本面画像：{fp_txt}"
                )
            else:
                st.caption("暂不可用")
    st.markdown(
        '<div class="note-box">红队结论用于发现盲点：例如月频调仓/高换手与张坤的长期持有框架天然冲突；系统没有产业景气与盈利修正数据，'
        '郑希/武阳/金梓才的产业视角会指出“统计显著 ≠ 理解产业”。这些不是要求系统变成主动基金，而是逼我们回答：'
        '超额到底来自哪里、是否只是风险溢价/幸存者偏差、在什么条件下会失效。</div>',
        unsafe_allow_html=True,
    )
    disclaimer()


# ---------------------------------------------------------------------------
# Page: System status (market as-of, data freshness, paper portfolio, log)
# ---------------------------------------------------------------------------
def render_status() -> None:
    page_header(
        "系统状态",
        "“现在的状况”三件事：市场 as-of 状态 · 数据/版本状态 · 模拟组合状态（以及持续学习实验日志）",
        ["4D", "as-of", "数据新鲜度", "模型版本", "实验日志"],
    )
    try:
        mm = get_market_model()
    except Exception as exc:  # noqa: BLE001
        st.error(f"市场状态暂不可用（是否缺少 RQAlpha 全收益指数缓存？）：{exc!r}")
        disclaimer()
        return
    stt = get_status()
    latest_d = pd.Timestamp(mm["latest_date"]).date()
    train_end_d = pd.Timestamp(mm["train_end"]).date()

    section_title("① 市场状态（as-of）", f"模型输入 as-of {latest_d} · 训练标签截至 {train_end_d} · {mm['source']}")
    render_kpis([
        {"label": "模型上涨概率", "value": f"{mm['latest_prob']:.1%}",
         "tone": "pos" if mm["latest_prob"] >= 0.5 else "neg", "hint": f"logit {mm['latest_logit']:+.3f}"},
        {"label": "行情 as-of", "value": str(latest_d),
         "hint": "腾讯行情补至最新交易日" if mm.get("extended") else "RQAlpha 截止日"},
        {"label": "模型训练标签截至", "value": str(train_end_d), "hint": "下一月为标签月；滚动样本外"},
        {"label": "样本外准确率 / AUC", "value": f"{mm['accuracy']:.1%} / {mm['auc']:.2f}",
         "hint": f"多数类 {mm['majority_acc']:.1%} · Brier Skill {mm['brier_skill']:+.3f}"},
    ])
    ft = mm["feature_table"].copy()
    fdisp = pd.DataFrame({
        "特征": ft["label"],
        "最新值": ft["latest_value"].map(lambda x: fmt_pct(x)),
        "历史分位": ft["hist_pct"].map(lambda x: f"{x:.0%}" if pd.notna(x) else "—"),
        "历史均值": ft["history_mean"].map(lambda x: fmt_pct(x)),
    })
    st.dataframe(fdisp, width="stretch", hide_index=True, height=230)

    section_title("② 系统与数据状态", f"版本 v{stt['app_version']} · 检查时间 {stt['generated_at']}")
    p, fp, pn = stt["prices"], stt["factor_panel"], stt["panel"]
    p_rows = f"{p['rows']:,}" if p.get("rows") else "—"
    itr = stt["index_tr"]
    render_kpis([
        {"label": "本地日线缓存", "value": f"{p.get('end', '—')}", "hint": f"{p.get('stocks', '—')} 只 · {p_rows} 行"},
        {"label": "因子面板", "value": f"{fp.get('end', '—')}", "hint": f"有效前瞻收益截至 {fp.get('last_fwd_date', '—')}"},
        {"label": "基本面最后截面", "value": f"{fp.get('last_fundamental_date', '—')}",
         "hint": f"按滞后规则对应 2023 年报 · 面板 {pn.get('years', '—')} · {pn.get('stocks', '—')} 家"},
        {"label": "全收益指数缓存", "value": f"{itr.get('end', '—')}", "hint": f"{itr.get('rows', '—')} 行 · 基准 H00300"},
    ])
    comp = pd.DataFrame([
        {"组件": "股票池", "状态": f"{stt['universe'].get('rows', '—')} 只", "快照/截止": stt["universe"].get("snapshot_date", "—"), "备注": "当前沪深300成分（幸存者偏差）"},
        {"组件": "本地日线", "状态": f"{p.get('rows', '—'):,} 行" if p.get("rows") else "缺失", "快照/截止": p.get("end", "—"), "备注": f"文件更新 {p.get('mtime', '—')}"},
        {"组件": "全收益指数", "状态": f"{stt['index_tr'].get('rows', '—')} 行", "快照/截止": stt["index_tr"].get("end", "—"), "备注": "H00300 · 2005 起"},
        {"组件": "因子面板", "状态": f"{fp.get('rows', '—'):,} 行" if fp.get("rows") else "缺失", "快照/截止": fp.get("end", "—"), "备注": f"文件更新 {fp.get('mtime', '—')}"},
        {"组件": "文本/基本面面板", "状态": f"{pn.get('rows', '—'):,} 行" if pn.get("rows") else "缺失", "快照/截止": str(pn.get("years", "—")), "备注": "2015–2023 年报；待 cninfo 更新"},
    ])
    st.dataframe(comp, width="stretch", hide_index=True)
    warn_html = "".join(f"<li>{html.escape(w)}</li>" for w in stt["warnings"])
    st.markdown(f'<div class="note-box"><b>已知数据与口径警告：</b><ul style="margin:6px 0 0 18px">{warn_html}</ul></div>', unsafe_allow_html=True)

    _oos_ok = oos_display_authorized()
    _st_end = "2026-09-30" if _oos_ok else "2024-10-31"
    section_title("③ 模拟组合状态", f"量价多因子 · 2024-01-31 → {_st_end} 历史仿真（非实盘、不接券商）" + ("" if _oos_ok else " · 未授权仅安全窗"))
    try:
        bt = get_backtest("price_trend", 30, "2024-01-31", _st_end, 10.0,
                          authorize_oos=_oos_ok, purpose="status_page_paper_display")
        m = bt.metrics
        render_kpis([
            {"label": "账户净值", "value": f"¥{bt.equity.iloc[-1]:,.0f}",
             "delta": f"累计 {fmt_pct(m['total_return'])}", "tone": "pos" if m["total_return"] > 0 else "neg",
             "hint": f"初始 ¥{DEFAULT_CAPITAL:,.0f}"},
            {"label": "最新信号 / 成交", "value": str(bt.periods.iloc[-1]["signal_date"].date()),
             "hint": f"成交日 {bt.periods.iloc[-1]['exec_date'].date()} · 持有 {len(bt.latest_holdings)} 只"},
            {"label": "年化 / 回撤", "value": f"{fmt_pct(m['ann_return'])} / {fmt_pct(m['max_drawdown'])}",
             "hint": f"夏普 {m['sharpe']:.2f} · 相对沪深300全收益 {fmt_pct(m['excess_ann'])}"},
            {"label": "持仓集中度", "value": f"Top10 {bt.latest_holdings.head(10)['weight'].sum():.1%}",
             "hint": "等权 Top 30 · 最新一期"},
        ])
        latest = bt.latest_holdings.head(10)[["code", "name", "industry", "score", "weight"]].copy()
        latest.columns = ["代码", "名称", "行业", "得分", "权重"]
        latest["权重"] = latest["权重"].map(lambda x: f"{x:.1%}")
        st.dataframe(latest, width="stretch", hide_index=True, height=260)
    except Exception as exc:  # noqa: BLE001
        st.warning(f"模拟组合状态不可用：{exc!r}")

    section_title("④ 持续学习 · 实验日志", "月度检查点快照（不是自动调参）；新模型/因子需作为挑战者通过样本外审查才可晋升")
    exps = get_experiments()
    if not exps:
        st.info("尚无实验日志。运行 `.venv/Scripts/python.exe scripts/monthly_review.py` 记录本月快照。")
    else:
        rows = []
        for e in exps[-8:][::-1]:
            mmr = e.get("market_model", {})
            rows.append({
                "时间": e.get("timestamp", ""),
                "commit": e.get("git_commit", ""),
                "因子核心/观察": f"{len(e.get('factor_audit', {}).get('core', []))} / {len(e.get('factor_audit', {}).get('watch', []))}",
                "模型准确率": f"{mmr.get('accuracy', float('nan')):.1%}" if pd.notna(mmr.get("accuracy")) else "—",
                "AUC": f"{mmr.get('auc', float('nan')):.2f}" if pd.notna(mmr.get("auc")) else "—",
                "量价多因子年化": f"{e.get('strategies', {}).get('price_trend', {}).get('ann_return', float('nan')):.1%}" if pd.notna(e.get("strategies", {}).get("price_trend", {}).get("ann_return")) else "—",
                "多因子年化": f"{e.get('strategies', {}).get('multifactor', {}).get('ann_return', float('nan')):.1%}" if pd.notna(e.get("strategies", {}).get("multifactor", {}).get("ann_return")) else "—",
            })
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
    st.markdown(
        '<div class="note-box"><b>持续优化的纪律：</b>每月/每次数据更新后运行 `scripts/monthly_review.py` 记录快照；'
        '因子/模型改动必须作为“挑战者”在冻结样本外检验，记录试验次数与成本敏感性，通过后才替换现任。'
        '禁止看着回测结果反复调参直到好看——那会重新制造伪相关。所有日志在 results/experiment_log.jsonl（本地）。</div>',
        unsafe_allow_html=True,
    )

    section_title("⑤ 治理门禁 · 试验登记（v0.4）", "强制审计表 · 全部试验入库（含失败）· OOS 隔离 · 版本化规则 · 人工上线门禁")
    gmeta = get_governance_meta()
    trials = get_trials()
    counts: dict[str, int] = {}
    for tr in trials:
        counts[str(tr.get("status", "unknown"))] = counts.get(str(tr.get("status", "unknown")), 0) + 1
    render_kpis([
        {"label": "规则版本（市场/成本）", "value": str(gmeta["rules_version"]),
         "hint": "config/market_rules.json · 含 schema/默认值/版本"},
        {"label": "研究政策 / OOS 锁定", "value": str(gmeta["policy_version"]),
         "hint": f"结束日期 > {gmeta['locked_after']} 需授权并记入 oos_access_log"},
        {"label": "试验登记（本地）", "value": f"{len(trials)} 条",
         "hint": f"completed {counts.get('completed', 0)} · failed {counts.get('failed', 0)} · blocked {counts.get('blocked', 0)}"},
        {"label": "上线门禁", "value": "仅研究" if not str(gmeta["launch_status"]).startswith("APPROVED") else "已人工批准",
         "hint": f"{gmeta['launch_status']} · rules={gmeta['market_rules_review_status']} · policy={gmeta['research_policy_review_status']}"},
    ])
    if trials:
        trows = []
        for tr in trials[-10:][::-1]:
            res = tr.get("result") or {}
            params = tr.get("params") or {}
            trows.append({
                "时间": tr.get("timestamp", ""),
                "试验ID": tr.get("trial_id", ""),
                "预设": params.get("preset", "—"),
                "假设": tr.get("hypothesis_id", ""),
                "样本阶段": tr.get("stage", ""),
                "状态": tr.get("status", ""),
                "年化": f"{res.get('ann_return'):.1%}" if isinstance(res.get("ann_return"), (int, float)) else "—",
                "夏普": f"{res.get('sharpe'):.2f}" if isinstance(res.get("sharpe"), (int, float)) else "—",
                "commit": tr.get("git_commit") or "—",
                "数据版本": str(tr.get("data_version", ""))[:20],
                "失败原因": (str(tr.get("failure_reason") or ""))[:60],
            })
        st.dataframe(pd.DataFrame(trows), width="stretch", hide_index=True)
    else:
        st.info("尚无试验登记。运行 `scripts/governance_audit.py` 或任意回测后自动写入 results/trial_registry.jsonl。")
    st.markdown(
        '<div class="note-box"><b>v0.4 硬门禁：</b>① 回测强制输出审计表，缺字段直接失败；② 所有试验（含失败/被拦截）写入 '
        'results/trial_registry.jsonl（参数、数据版本哈希、git commit、结果、失败原因、假设/预算）；'
        '③ OOS 隔离：2025-01-01 起为准样本外，未授权读取直接拒绝并记录；④ 交易时间/涨跌停/费用/最小变动价位/结算规则'
        '全部在 config/market_rules.json 版本化（未建模项显式标注）；⑤ 安全静态检查 `scripts/security_check.py`；'
        '⑥ 策略上线、风控参数、核心计算逻辑必须人工复核，默认状态 RESEARCH_ONLY_NOT_APPROVED_FOR_LIVE。'
        '预注册多重检验结果见 docs/governance_audit.md（2019–2023：PBO=0.314；非流动性预设触发挑战者复核，不代表可上线）。</div>',
        unsafe_allow_html=True,
    )
    disclaimer()


# ---------------------------------------------------------------------------
# Page: Methodology
# ---------------------------------------------------------------------------
def render_methodology() -> None:
    mr = rules.load_market_rules()
    pol = rules.load_research_policy()
    page_header(
        "方法与数据",
        "数据来源、统计口径、回测假设、治理硬门禁、对抗审查与局限性",
        ["透明 · 可复现", "HAC / FDR / Bootstrap", "RQAlpha + 全收益基准", "审计表 + 试验登记", f"规则 {mr['rules_version']}"],
    )
    st.markdown(
        f"""
<div class="info-card">
<div class="info-label">平台架构（v{config.APP_VERSION}）</div>
<div class="info-desc">
<b>数据层</b>：RQAlpha 数据包（2017–2026 个股日线/涨跌停/停牌；2005–2026 指数与全收益指数 H00300）+ 2015–2023 年报文本与基本面面板 + 腾讯公开实时行情/基金净值 + 东方财富基金净值历史。
<b>因子层</b>：量价、基本面、治理、ESG、文本五类共 {len(FACTOR_COLUMNS)} 个因子，全部按「越高越有吸引力」方向整理，打分前做横截面 rank 标准化；因子评价新增 Newey-West HAC、BH-FDR、block bootstrap、Fama-MacBeth 增量检验与因子聚类。
<b>回测层</b>：月度调仓、Top N 等权、次日收盘成交、全收益基准、单边成本与卖出印花税、流动性下限与成本敏感性、block bootstrap 置信区间；每次运行强制生成/校验审计表并写入 trial registry。
<b>治理层</b>：版本化市场规则（config/market_rules.json）、研究政策（config/research_policy.json）、预注册假设（config/hypotheses.json）、DSR/PBO、OOS 门禁与访问日志、人工上线门禁（默认研究-only）。
<b>预测层</b>：2005–2026 指数方向的滚动样本外 Logistic 模型（6 因子主模型 + 7 因子宽度对照），输出概率、校准、适当评分规则、系数与 log-odds 贡献拆解。
<b>交互层</b>：本地桌面应用（pywebview 窗口壳，复用 Streamlit 页面）与浏览器兼容模式；统一智能搜索（股票/基金/ETF/指数）。
<b>审查层</b>：who-is-the-best-manager 四位基金经理独立红队 + 自动证据包 + 全面验收清单。
</div></div>
""",
        unsafe_allow_html=True,
    )
    st.markdown("#### 数据来源与 as-of 口径")
    st.markdown(
        "- **行情 / 指数 / 涨跌停 / 停牌**：RQAlpha `rqbundle_202612`（数据截至 2026-11-30，5,542 只股票日线；本平台研究样本取沪深300 当前成分 300 只）。\n"
        "- **基准指数**：沪深300全收益指数 H00300（含分红再投资，2005–2026），与策略总收益 TR 口径一致；总览仍展示沪深300价格指数。\n"
        "- **市场状态 / 预测**：指数全收益历史 2005–2026；最新交易日可用腾讯 `sh000300` 日线补足，按 2026-11-30 锚点换算到全收益指数水平，并在页面明确标注 as-of 日期与数据来源。\n"
        "- **实时行情**：腾讯公开接口 `qt.gtimg.cn`（A股/ETF/指数/场外基金净值）；**基金净值历史**：东方财富公开接口（每页 20 条，分页）。\n"
        "- **文本因子**：既有 AI/ESG 研究面板（2015–2023）中的 `ln_ai`（姚加权等 2024，73 词）与 `ln_dt`（吴非等 2021，76 词）。\n"
        "- **基本面 / 估值**：同一面板的 `roa`、`lev`、`size`、`tobinq`、`esg_main` 等年度字段；按年报可得性滞后使用（5–12 月用上一年年报，1–4 月用前两年年报）。\n"
        "- **复权收益与前瞻收益**：用 RQAlpha 的 `prev_close`（除权除息日调整）计算含分红日收益；因子前瞻收益按「月末信号 → 下一交易日收盘买入 → 下一月末后首个交易日收盘」计算，与回测成交日对齐。\n"
        "- **数据够用性**：详见 `docs/data_sufficiency.md`；关键缺口 = 历史成分股/退市收益、2024–2025 年报文本、真实披露日、宏观/估值状态变量。"
    )
    st.markdown("#### 因子定义")
    rows = []
    for f in FACTOR_COLUMNS:
        m = FACTOR_META[f]
        rows.append({"因子": m["label"], "代码": f, "类别": m["category"], "方向": m["direction"],
                     "公式": m["formula"], "说明": m["desc"]})
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
    st.markdown("#### 回测假设（版本化：config/market_rules.json）")
    st.markdown(
        f"- **规则版本**：`{mr['rules_version']}`（schema {mr['schema_version']}）；研究政策 `{pol['policy_version']}`。\n"
        f"- 信号在每月最后一个交易日收盘生成；在 **下一交易日收盘** 成交；\n"
        f"- 等权持有 Top N（搜索空间 {mr['execution']['allowed_top_n']}），月度调仓；\n"
        f"- 剔除执行日停牌（成交量 0）和涨停（收盘价 ≥ 涨停价，容差 {mr['market']['price_limit_rules']['limit_up_tolerance_abs']}）的买入标的；"
        f"可选 {mr['execution']['liquidity_floor']['adv_window_days']} 日成交额下限；\n"
        f"- 成本：单边佣金/滑点合并假设 **{mr['costs']['one_way_cost_bps']:.1f}bp** + 卖出印花税 **{mr['costs']['stamp_duty_bps_sell']:.1f}bp**（平铺口径），"
        f"并提供 {'/'.join(f'{float(c):.0f}' for c in mr['costs']['cost_sensitivity_bps'])}bp 成本敏感性；\n"
        f"- 基准：沪深300**全收益**指数 H00300（含分红再投资）；无风险利率假设 {mr['statistics']['risk_free_rate_annual']:.1%}（仅用于夏普）；\n"
        f"- 显著性：月收益 circular block bootstrap（block={mr['statistics']['bootstrap_block_months']}，{mr['statistics']['bootstrap_draws']} 次）"
        f"给出年化/夏普 95% 置信区间与 P(Sharpe≤0)；另报 Deflated Sharpe（DSR）与 PBO；\n"
        f"- 未模拟：跌停/停牌卖不出、冲击成本（容量仅指示性 ADV 代理）、整手 {mr['market']['lot_size_shares']} 股、T+1 卖出约束、ST 过滤、融券卖空；"
        f"未做行业中性化或组合优化。**印花税历史 10bp（2023-08-28 前）未默认启用**，平铺 5bp 会低估 2023-08 前成本（见 market_rules.json 的 schedule）。"
    )
    st.markdown("#### 治理硬门禁（v0.4）")
    st.markdown(
        "- **强制审计表（G1）**：`run_backtest` 返回前必须生成并校验审计表（`src/fintext_quant/audit.py`），"
        "覆盖数据区间/频率/标的池/幸存者偏差、时间对齐与未来函数检查、成本/滑点/成交假设/换手/容量、"
        "样本阶段/walk-forward/试验总数/多重检验、回撤/夏普/收益分布/尾部风险；缺字段直接抛 `AuditTableError`。\n"
        "- **全部试验落库（G2）**：每次回测（含失败/被拦截）追加到本地 `results/trial_registry.jsonl`："
        "参数、数据版本 SHA-256、git commit + dirty 标记、规则/政策版本、结果、失败原因、假设 ID、来源。\n"
        "- **OOS 隔离（G3）**：按实现持有窗口（首个 exec_date 至最后 next_exec_date）判定；2025-01-01 起为准样本外，请求结束日或实现持有结束日 > 2024-12-31 的回测必须显式 `authorize_oos=True` 或环境变量 "
        "`FINTEXT_OOS_UNLOCK=1`，且每次授权访问写入 `results/oos_access_log.jsonl`。"
        "**诚实声明**：v0.3 已观察过 2019–2024（量价到 2026-09），因此 2024 不再是干净样本外，2025–2026 也只是准样本外；"
        "唯一干净 holdout 是 2026-12-01 之后的未来数据；本门禁是本地程序化+日志门禁，不是操作系统级权限隔离。\n"
        "- **领域规则版本化（G4）**：交易时段、涨跌停、费用、最小变动价位、结算规则、执行/成本/统计默认值全部在 "
        "`config/market_rules.json`（含 JSON Schema、默认值、rules_version）；未建模项显式标注 modeled=false。\n"
        "- **安全隔离（G5）**：`scripts/security_check.py` 静态扫描隐私/密钥/绝对个人路径、核心离线模块不得 import 网络库、"
        "`.gitignore` 必须覆盖 data/ results/ .env；运行时外部请求只发送证券代码到公开行情接口，不发送策略/因子/信号。\n"
        "- **人工上线门禁（G6）**：`registry.launch_status()` 默认 `RESEARCH_ONLY_NOT_APPROVED_FOR_LIVE`；"
        "只有人工写入 `results/human_approvals.jsonl`（reviewer/reviewed_at/scope/decision/evidence_refs/notes）才会变为 approved；代码永不自动批准。\n"
        "- **预注册多重检验（v0.4 首次结果）**：假设 `H-2027-01-OVERFIT` 在 2019-01-31..2023-12-31 样本内运行 7 个预设；"
        "PBO=0.314；DSR(N=7)：非流动性 0.973（≥0.95）→ 触发“挑战者复核”标记，量价去重 0.950、量价 0.936、多因子 0.874；"
        "详见 `docs/governance_audit.md`。**被标记 ≠ 可上线**；它仍需 P0 历史成分/退市收益、真实冲击成本与人工复核。\n"
        "- **已知口径局限**：grep 式流程不替代真实 OS 权限；flat 5bp 印花税、无 RQAlpha 撮合、无 PIT 成分/退市收益等仍未解决，"
        "全部写入每份审计表 `governance.limitations` 与 `unverified_items`。"
    )
    st.markdown("#### 统计口径整改（v0.3）")
    st.markdown(
        "- **伪相关 / 多重检验**：因子显著性不再用 `|t|≥2` 直接下结论；月度 IC 用 Newey-West HAC t（自动滞后规则，60–100 个月≈3 期），31 个因子做 Benjamini-Hochberg FDR；"
        "高相关因子做聚类与有效独立因子数（参与率）度量。\n"
        "- **增量检验**：对每个因子做 Fama-MacBeth 月度截面回归，控制小市值、价值、12-1 动量、低波动后，看增量斜率是否仍显著；"
        "原先的“核心候选 2 个（非流动性对）”在控制后增量 FM t 仅约 1.02/0.40，降至「观察 · 高相关」；当前样本下没有因子达到「核心候选」门槛。\n"
        "- **前瞻收益对齐**：因子 `fwd_ret` 改为与回测完全一致的成交窗口（月末信号 → 下一交易日收盘 → 下一月末后首个交易日收盘），避免 IC 与可交易收益错位。\n"
        "- **预测评估**：报告 accuracy 95%CI、AUC 95%CI、Brier、Brier Skill、log loss、概率校准、多数类基准与简单规则基准；不再只报一个准确率。\n"
        "- **回测显著性**：报告 bootstrap 置信区间、成本敏感性、样本外区间与试验预设数量，明确多重尝试的折扣。\n"
        "- **归因与消融（红队 P0 修补）**：`scripts/attribution_audit.py` 对 MKT+SMB+HML+MOM+LOWVOL+ILLIQ 做 HAC 风格回归，"
        "并做单因子/去重消融与风格匹配随机 30 只安慰剂：量价多因子年化 α 约 +2.5%（t=0.87，R²=0.88），实际毛年化 23.2% vs 随机中位 24.1%（分位 31.8%）——"
        "**不优于同风格随机选股**；多因子增强 α +3.5%（t=1.10）。因此回测数字只能称“样本内上限估计”，不是选股能力。\n"
        "- **缺失因子处理**：默认中性 0（缺因子按 0 贡献但保留权重）；另提供严格完整与旧版权重重归一对照。旧版下 001280 中国铀业缺 12-1 动量仍排第 10；新版中性 0 下 2026-09-30 审查样本已跌出 Top30（第 36），但 2026-11-30 最新截面第 29/300 仍在 Top30 边界（不在 Top15）。\n"
        "- **基本面画像口径**：非金融面板缺金融股字段；量价多因子最新 30 只中 ROA 可得 30/30（均值 3.53%、中位 2.90%），四字段齐全 22/30（该子集 ROA 4.42% 不代表全组合）；"
        "证据包已按字段报告覆盖与缺失行业，不再把子集当全组合。\n"
        "- **结果诚实降级**：原始 31 因子的“核心候选”结论经 FDR + 增量检验后不成立；保留全部因子用于研究与基准展示，但不应把它们当稳定 alpha。"
    )
    st.markdown("#### 局限与风险")
    st.markdown(
        "- **幸存者偏差（最重要）**：股票池是 2026-12 的沪深300 当前成分，回溯 2019–2024 忽略了已退市/被调出的股票，会系统性高估收益；非流动性策略尤其受影响。\n"
        "- **样本外污染**：v0.3 已观察 2019–2024（量价至 2026-09）；`docs/preregistration.md` 草案里的“2024 样本外”已被污染，v0.4 重新归类为 legacy；"
        "2025–2026 为准样本外（需授权+日志），唯一干净 holdout 为 2026-12-01 之后。\n"
        "- **成本口径**：单边佣金+滑点 10bp 为合并假设；印花税默认平铺 5bp，未按 2023-08-28 前 10bp 历史分段（配置中已提供 schedule，待重算基线后启用）。\n"
        "- **数据范围**：文本/基本面面板截至 2023 年报；2024–2025 年报尚未重建；含基本面/文本因子的最后有效截面约 2025-04（使用 2023 年报），之后仅量价因子可用。\n"
        "- **简化交易**：未模拟跌停卖不出、停牌卖不出、冲击成本、容量约束、整手 100 股、T+1 卖出、ST 过滤、融券卖空与费用细节；不能视为可实盘策略。\n"
        "- **预测模型**：2005–2026 长历史 6 因子滚动样本外 accuracy ≈ 54.2%、AUC ≈ 0.52（95%CI 覆盖 0.5）、Brier Skill ≈ -0.01，略差于“训练集多数类”基准；加入宽度后指标未改善。结论：没有稳定方向优势。\n"
        "- **因子符号与方向**：所有因子按“越高越有吸引力”整理；IC 为负说明该假设在样本内不成立，不应事后翻符号制造显著性。\n"
        "- **合规**：仅供学习研究，不构成投资建议；不荐股、不承诺收益、不接实盘。"
    )
    st.markdown("#### 为什么 AI 很难预测股票：逆向思考")
    st.markdown(
        "- **有效市场与套利**：如果公开数据里存在稳定、简单、可规模化的价格预测规律，资金会迅速套利并让它消失。\n"
        "- **信噪比极低**：月度收益中可预测部分通常只有百分之几；单因子 IC 0.02–0.05 已是常态，不是代码写错了。\n"
        "- **非平稳与结构变化**：制度、参与者结构、交易规则变化会让历史规律失效；因子有生命周期，会衰减。\n"
        "- **过拟合与多重检验**：AI 能从海量组合里挑出大量“看起来显著”的伪信号；数据窥探、幸存者偏差、未来函数会制造虚高回测。\n"
        "- **信息已被定价**：新闻/文本/财报在公开时已部分反映在价格里；大模型学到的多是公开知识，不产生稳定的私有信息。\n"
        "- **现在的状况是什么**：本项目把“现在”定义为带时间戳的 as-of 状态——最新可得行情日期、可复现的特征向量（收益/波动/趋势/回撤/宽度）、训练标签截止日与数据来源；"
        "把“市场状态”“系统数据状态”“模拟组合状态”分开显示，避免拿 2026-11 的旧截面冒充今天。\n"
        "- **模型怎么决定**：Logistic 把标准化特征线性加权求和为 log-odds，再经 sigmoid 变概率；我们公开系数、赔率比与本次每个特征的贡献，"
        "并用多数类、规则基准、校准曲线和 Brier Skill 检验它是否真有信息——做不到就说做不到。\n"
        "- **现实做法**：不预测点价格，而是预测概率与排序；用多因子分散、regime 条件、严格样本外和成本约束，接受低 IC / 低胜率，靠风险控制与纪律取胜。"
    )
    st.markdown("#### 因子噪声审计与 KANO / IPA 的适用性")
    st.markdown(
        "- 因子实验室对全部 31 个因子做噪声审计：IC 的 NW t 与 BH-FDR q、增量 FM t、IC 分年一致性、平均覆盖、最大相关性与相关簇，并标注 核心候选 / 观察 / 噪声/弱。\n"
        "- 当前样本结果（2019–2024）：核心候选 0 个；观察 7 个（非流动性两兄弟高相关、5/20 日反转、小市值、年轻企业、估值等）；其余 24 个为噪声/弱（含 4 个高相关）。有效独立因子数约 13.0（名义 31 个）。\n"
        "- **KANO 模型**与 **IPA 模型**属于产品/用户满意度研究，不是资产定价模型，不能作为股票收益因子使用。\n"
        "- 本平台借用 IPA 的「重要性 × 表现」思路构造因子评估矩阵（平均 IC × ICIR）；KANO 留作后续“投资者需求调研 / 产品设计”模块，不硬塞进收益预测。"
    )
    st.markdown("#### 对抗性检测评价师（who-is-the-best-manager）")
    st.markdown(
        "- 使用已安装的 `who-is-the-best-manager` skill：郑希（景气拼接/周期）、张坤（价值长持/低换手）、武阳（产业周期成长）、金梓才（景气轮动）。\n"
        "- 四位经理作为四个独立红队镜头 + 1 个中性裁判，审查最新组合的换手/持有期、集中度、行业暴露、基本面画像与统计口径；"
        "同时在智能搜索的个股详情中展示“四经理视角”（季度前十大持仓证据 + 方法定位 + 原始观点/推演标注）。\n"
        "- 口径红线：只使用公开季报前十大持仓的季度快照（非逐笔、非完整持仓）；语料没谈过的主题只做方法推演并明确标注；"
        "该 skill 许可为 PolyForm Noncommercial，仅用于个人学习研究，若未来商业化须移除/替换为自建研究。"
    )
    st.markdown("#### 工具与 Skills / MCP")
    st.markdown(
        "- **本平台已接入**：RQAlpha（数据包 + 回测环境）、Python/pandas/Plotly/Streamlit、pywebview（本地桌面窗口）；"
        "实时行情腾讯 `qt.gtimg.cn`（5 秒刷新）、智能搜索腾讯 smartbox、基金净值历史东方财富公开接口。\n"
        "- **界面设计**：暗色量化终端风格（深海军蓝底、蓝色主色、统一卡片与图表规范；遵循 KPI 层级、颜色语义与可读性优先的可视化设计原则）。\n"
        "- **数据获取 MCP（已配置）**：`cninfo`（巨潮资讯年报/公告，用于后续版本重新抽取 2024–2025 文本）、`python-analysis`（统计检验交叉核对）、`excel`（导出核对）、`exa-research`（研究检索）。\n"
        "- **Skills**：`quant-design` / `quant-data-prep` / `quant-exploration`（研究设计）、`nature-figure` / `dataviz`（图表规范）、`anti-defensive-writing` / `academic-humanizer`（报告表达）、`planning-with-files` / `stagegate`（项目管理）、`who-is-the-best-manager`（对抗审查，非商用）。\n"
        "- **REA** 是逆向工程工具，与量化研究平台核心功能不匹配，本版本未接入。\n"
        "- **持续学习闭环**：`scripts/monthly_review.py` 记录数据截止、版本、因子审计、策略与预测指标到 `results/experiment_log.jsonl`；"
        "系统状态页展示最近快照；新因子/模型作为挑战者通过冻结样本外与成本敏感性检验后才可晋升，禁止看着回测反复调参。\n"
        "- **桌面应用（1A）**：`desktop.py` + `打开量化桌面版.bat` 以 pywebview 独立窗口启动本地服务（无浏览器地址栏、自有图标/标题）；后续可再用 PyInstaller 打包 exe。\n"
        "- 上述工具均为研究与开发辅助，不改变数据来源；面试时只讲问题、数据、方法与发现。"
    )
    disclaimer()


# ---------------------------------------------------------------------------
# Navigation
# ---------------------------------------------------------------------------
RENDERERS = {
    "总览": render_overview,
    "智能搜索": render_search,
    "行情中心": render_market,
    "实时行情": render_realtime,
    "因子实验室": render_factor_lab,
    "策略回测": render_backtest,
    "预测信号": render_prediction,
    "对抗审查": render_adversarial,
    "文本因子": render_text_alpha,
    "模拟交易": render_paper,
    "系统状态": render_status,
    "方法与数据": render_methodology,
}


def main() -> None:
    icon_path = ROOT / "assets" / "icon.png"
    st.set_page_config(
        page_title="FinText Quant Lab",
        page_icon=str(icon_path) if icon_path.exists() else "◈",
        layout="wide", initial_sidebar_state="expanded",
    )
    st.markdown(CSS, unsafe_allow_html=True)
    # Sidebar
    st.sidebar.markdown(
        '<div class="side-brand"><div class="side-logo">◈ FinText<span> Quant Lab</span></div>'
        '<div class="side-tag">A-SHARE QUANT TERMINAL</div></div>',
        unsafe_allow_html=True,
    )
    with st.sidebar.form("quick_search_form", clear_on_submit=False):
        quick_q = st.text_input(
            "快速搜索", placeholder="股票 / 基金 名称或代码", label_visibility="collapsed"
        )
        go_search = st.form_submit_button("搜索股票 / 基金", width="stretch")
    if go_search and quick_q.strip():
        st.session_state["nav_page"] = "智能搜索"
        st.session_state["pending_search"] = quick_q.strip()
        st.rerun()
    page = st.sidebar.radio("导航", PAGES, key="nav_page", label_visibility="collapsed")
    try:
        stt = get_status()
        data_end = stt["prices"].get("end", "—")
        fac_end = stt["factor_panel"].get("end", "—")
        exps = get_experiments()
    except Exception:
        data_end = fac_end = "—"
        exps = []
    st.sidebar.markdown(
        '<div class="side-card"><div class="side-status"><span class="dot"></span>本地桌面 · 研究模式</div>'
        f'<div class="side-meta">日线缓存至 {html.escape(str(data_end))} · 实时行情腾讯<br>'
        f'因子面板至 {html.escape(str(fac_end))} · 全收益基准 H00300<br>'
        f'因子 {len(FACTOR_COLUMNS)} 个 · 股票池 300 只 · 实验 {len(exps)} 条</div></div>',
        unsafe_allow_html=True,
    )
    st.sidebar.checkbox(
        "授权查看准样本外展示（记日志）", key="oos_display_consent", value=False,
        help="仅影响预测/模拟盘/对抗审查/系统状态等展示页的 2025+ 窗口；每次授权读取写入 results/oos_access_log.jsonl。策略回测页另有自己的勾选框。",
    )
    st.sidebar.markdown(
        f'<div class="side-meta" style="margin-top:14px">v{config.APP_VERSION} · 数据：巨潮资讯 / RQAlpha / 腾讯行情<br>'
        '仅供学习研究，不构成投资建议</div>',
        unsafe_allow_html=True,
    )
    _gov_key = (rules.market_rules_version(), rules.policy_version(), registry.data_version()["combined"])
    if st.session_state.get("_gov_cache_key") != _gov_key:
        st.session_state["_gov_cache_key"] = _gov_key
        st.cache_data.clear()
    RENDERERS[page]()


if __name__ == "__main__":
    main()
