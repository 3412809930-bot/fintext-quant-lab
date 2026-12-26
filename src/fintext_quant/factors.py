"""Factor library + monthly factor panel construction.

All factors are oriented so that *higher = more attractive* (based on the
standard economic hypothesis); the empirical IC tells whether the hypothesis
holds in the data.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config, data_store
from .price_panel import load_price_matrices

FACTOR_META: dict[str, dict] = {
    # ------------------------- 量价（12） -------------------------
    "momentum_12_1": {
        "label": "12-1 月动量", "category": "量价", "direction": "正向",
        "formula": "TR[t-21] / TR[t-252] − 1",
        "desc": "过去 12 个月剔除最近 1 个月的累计收益，捕捉趋势延续。",
    },
    "momentum_6_1": {
        "label": "6-1 月动量", "category": "量价", "direction": "正向",
        "formula": "TR[t-21] / TR[t-126] − 1",
        "desc": "过去 6 个月剔除最近 1 个月的累计收益。",
    },
    "reversal_5d": {
        "label": "5 日反转", "category": "量价", "direction": "正向",
        "formula": "−(TR[t] / TR[t-5] − 1)",
        "desc": "过去 5 日涨跌幅取负，捕捉短期反转。",
    },
    "reversal_20d": {
        "label": "20 日反转", "category": "量价", "direction": "正向",
        "formula": "−(TR[t] / TR[t-20] − 1)",
        "desc": "过去 20 日涨跌幅取负，捕捉中期反转。",
    },
    "low_vol_60d": {
        "label": "60 日低波动", "category": "量价", "direction": "正向",
        "formula": "−std(日收益, 60) × √252",
        "desc": "60 日年化波动率取负，分数越高代表股价越平稳。",
    },
    "low_vol_20d": {
        "label": "20 日低波动", "category": "量价", "direction": "正向",
        "formula": "−std(日收益, 20) × √252",
        "desc": "20 日年化波动率取负，衡量短期风险。",
    },
    "low_beta_60d": {
        "label": "60 日低 Beta", "category": "量价", "direction": "正向",
        "formula": "−β(60, 沪深300)",
        "desc": "相对沪深300 的 60 日 Beta 取负，越低 Beta 得分越高。",
    },
    "low_amplitude_20d": {
        "label": "20 日低振幅", "category": "量价", "direction": "正向",
        "formula": "−mean((high − low) / prev_close, 20)",
        "desc": "20 日平均振幅取负，振幅越小、走势越平稳得分越高。",
    },
    "near_high_60d": {
        "label": "接近 60 日新高", "category": "量价", "direction": "正向",
        "formula": "TR[t] / max(TR, 60)",
        "desc": "当前总收益指数相对 60 日最高点的位置，越接近新高得分越高。",
    },
    "low_max_return_20d": {
        "label": "低极值收益（MAX）", "category": "量价", "direction": "正向",
        "formula": "−max(日收益, 20)",
        "desc": "近期单日最大涨幅取负，规避彩票型高波动股票（MAX 效应）。",
    },
    "illiquidity_amount_20d": {
        "label": "20 日非流动性", "category": "量价", "direction": "正向",
        "formula": "−ln(1 + 20 日均成交额)",
        "desc": "20 日平均成交额取对数后取负：成交越清淡得分越高（非流动性溢价方向）。",
    },
    "illiquidity_amihud_20d": {
        "label": "Amihud 非流动性", "category": "量价", "direction": "正向",
        "formula": "ln(1 + mean(|ret| / amount) × 1e8)",
        "desc": "Amihud 非流动性指标：单位成交额引起的价格波动越大，得分越高。",
    },
    # ------------------------- 基本面（9） -------------------------
    "value_inv_tobinq": {
        "label": "估值（1/托宾 Q）", "category": "基本面", "direction": "正向",
        "formula": "1 / tobinq",
        "desc": "托宾 Q 的倒数，越高代表相对账面价值越便宜（价值代理）。",
    },
    "quality_roa": {
        "label": "质量（ROA）", "category": "基本面", "direction": "正向",
        "formula": "ROA",
        "desc": "总资产收益率，越高代表盈利能力越强。",
    },
    "low_leverage": {
        "label": "低杠杆", "category": "基本面", "direction": "正向",
        "formula": "−lev",
        "desc": "资产负债率取负，越高代表财务杠杆越低。",
    },
    "small_size": {
        "label": "小市值", "category": "基本面", "direction": "正向",
        "formula": "−ln(总资产)",
        "desc": "总资产规模取负，越高代表市值/规模越小。",
    },
    "growth_revenue": {
        "label": "营收增速", "category": "基本面", "direction": "正向",
        "formula": "growth（1%/99% 截尾后标准化）",
        "desc": "营业收入同比增速（面板原始字段）。",
    },
    "analyst_coverage": {
        "label": "分析师覆盖", "category": "基本面", "direction": "正向",
        "formula": "analyst",
        "desc": "分析师关注度（既有面板字段，越高代表被覆盖越多）。",
    },
    "institutional_ownership": {
        "label": "机构持股", "category": "基本面", "direction": "正向",
        "formula": "inst",
        "desc": "机构投资者持股比例（面板字段）。",
    },
    "top1_concentration": {
        "label": "第一大股东持股", "category": "基本面", "direction": "正向",
        "formula": "top1",
        "desc": "第一大股东持股比例（面板字段）。",
    },
    "young_firm": {
        "label": "年轻企业", "category": "基本面", "direction": "正向",
        "formula": "−ln(企业年龄)",
        "desc": "企业年龄取负，越年轻得分越高（成长风格代理）。",
    },
    # ------------------------- 治理（2） -------------------------
    "independent_director": {
        "label": "独立董事比例", "category": "治理", "direction": "正向",
        "formula": "indep",
        "desc": "独立董事占董事会比例，越高代表治理监督越强。",
    },
    "no_dual": {
        "label": "两职分离", "category": "治理", "direction": "正向",
        "formula": "1 − dual",
        "desc": "董事长与总经理两职合一时为 0，两职分离为 1，越高越独立。",
    },
    # ------------------------- ESG（4） -------------------------
    "esg_rating": {
        "label": "ESG 评级", "category": "ESG", "direction": "正向",
        "formula": "esg_main",
        "desc": "既有面板中的 ESG 评级（1–9 档），越高代表 ESG 表现越好。",
    },
    "esg_e": {
        "label": "ESG · E", "category": "ESG", "direction": "正向",
        "formula": "e_score", "desc": "环境（Environmental）分项得分。",
    },
    "esg_s": {
        "label": "ESG · S", "category": "ESG", "direction": "正向",
        "formula": "s_score", "desc": "社会（Social）分项得分。",
    },
    "esg_g": {
        "label": "ESG · G", "category": "ESG", "direction": "正向",
        "formula": "g_score", "desc": "治理（Governance）分项得分。",
    },
    # ------------------------- 文本（4） -------------------------
    "text_ai": {
        "label": "文本 AI 披露", "category": "文本", "direction": "正向",
        "formula": "ln(1 + AI 词频)",
        "desc": "年报 AI 关键词强度，基于姚加权等（2024）73 词词典。",
    },
    "text_dt": {
        "label": "文本数字化披露", "category": "文本", "direction": "正向",
        "formula": "ln(1 + DT 词频)",
        "desc": "年报数字化转型词频，基于吴非等（2021）76 词词典。",
    },
    "text_ai_yoy": {
        "label": "AI 披露变化", "category": "文本", "direction": "正向",
        "formula": "ln_ai[t] − ln_ai[t−1]",
        "desc": "AI 披露强度的同比变化（文本动量）。",
    },
    "text_dt_yoy": {
        "label": "数字化披露变化", "category": "文本", "direction": "正向",
        "formula": "ln_dt[t] − ln_dt[t−1]",
        "desc": "数字化转型披露强度的同比变化（文本动量）。",
    },
}

FACTOR_COLUMNS: list[str] = list(FACTOR_META.keys())


def factor_label(name: str) -> str:
    return FACTOR_META.get(name, {}).get("label", name)


def category_counts() -> dict[str, int]:
    out: dict[str, int] = {}
    for m in FACTOR_META.values():
        out[m["category"]] = out.get(m["category"], 0) + 1
    return out


def _month_end_dates(calendar: pd.DatetimeIndex, start: str, end: str) -> pd.Series:
    s = pd.Series(pd.to_datetime(calendar))
    me = s.groupby(s.dt.to_period("M")).max()
    me = pd.to_datetime(me)
    return me[(me >= pd.Timestamp(start)) & (me <= pd.Timestamp(end))].reset_index(drop=True)


def _next_trading_day(calendar: pd.DatetimeIndex, d: pd.Timestamp):
    """First trading day strictly after date d (used for T+1-close execution)."""
    i = int(calendar.searchsorted(pd.Timestamp(d), side="right"))
    if i >= len(calendar):
        return None
    return pd.Timestamp(calendar[i])


def build_factor_panel(
    start: str = "2019-01-31",
    end: str = "2026-11-30",
    save: bool = True,
) -> pd.DataFrame:
    """Build month-end cross-sections of all factors + next-month return.

    Fundamental/text fields use annual data with a conservative lag:
    May–Dec of year y uses year y−1 annual report; Jan–Apr uses year y−2.
    """
    pm = load_price_matrices()
    calendar = pm.calendar
    tr, ret, amount, volume = pm.tr, pm.ret, pm.amount, pm.volume
    close, high, low = pm.close, pm.high, pm.low

    with np.errstate(all="ignore"):
        # ---- price / volume factors ----
        momentum_12_1 = tr.shift(21) / tr.shift(252) - 1.0
        momentum_6_1 = tr.shift(21) / tr.shift(126) - 1.0
        reversal_5d = -(tr / tr.shift(5) - 1.0)
        reversal_20d = -(tr / tr.shift(20) - 1.0)
        vol60 = ret.rolling(60, min_periods=40).std() * np.sqrt(252)
        vol20 = ret.rolling(20, min_periods=15).std() * np.sqrt(252)
        low_vol_60d = -vol60
        low_vol_20d = -vol20

        idx = data_store.load_index().set_index("date")["close"].reindex(calendar).ffill()
        idx_ret = idx.pct_change().fillna(0.0)
        ret_mean = ret.rolling(60, min_periods=40).mean()
        idx_mean = idx_ret.rolling(60, min_periods=40).mean()
        cov = ret.mul(idx_ret, axis=0).rolling(60, min_periods=40).mean() - ret_mean.mul(idx_mean, axis=0)
        var = idx_ret.rolling(60, min_periods=40).var()
        low_beta_60d = -(cov.div(var, axis=0))

        amplitude = (high - low) / close.shift(1)
        low_amplitude_20d = -amplitude.rolling(20, min_periods=10).mean()
        near_high_60d = tr / tr.rolling(60, min_periods=40).max()
        low_max_return_20d = -ret.rolling(20, min_periods=15).max()

        illq_amount = -np.log1p(amount.rolling(20, min_periods=10).mean())
        amihud = (ret.abs() / amount.replace(0, np.nan)).rolling(20, min_periods=10).mean() * 1e8
        illq_amihud = np.log1p(amihud)

    price_mats = {
        "momentum_12_1": momentum_12_1, "momentum_6_1": momentum_6_1,
        "reversal_5d": reversal_5d, "reversal_20d": reversal_20d,
        "low_vol_60d": low_vol_60d, "low_vol_20d": low_vol_20d,
        "low_beta_60d": low_beta_60d, "low_amplitude_20d": low_amplitude_20d,
        "near_high_60d": near_high_60d, "low_max_return_20d": low_max_return_20d,
        "illiquidity_amount_20d": illq_amount, "illiquidity_amihud_20d": illq_amihud,
    }
    for m in price_mats.values():
        m.replace([np.inf, -np.inf], np.nan, inplace=True)

    panel = data_store.load_panel()
    uni = data_store.load_universe()
    uni_idx = uni.set_index("code")
    name_map = uni_idx["name"]
    industry_map = uni_idx["industry_name"]

    month_ends = _month_end_dates(calendar, start, end)
    all_me = _month_end_dates(calendar, start, "2026-12-31").tolist()
    nxt_map = {all_me[i]: all_me[i + 1] for i in range(len(all_me) - 1)}

    rows: list[pd.DataFrame] = []
    for date in month_ends:
        d = pd.DataFrame(index=tr.columns)
        for key, mat in price_mats.items():
            d[key] = mat.loc[date]

        use_year = date.year - 1 if date.month >= 5 else date.year - 2
        sub = panel[panel["year"] == use_year].drop_duplicates("code").set_index("code")
        s = sub.reindex(d.index)
        d["value_inv_tobinq"] = np.where(s["tobinq"] > 0, 1.0 / s["tobinq"], np.nan)
        d["quality_roa"] = s["roa"]
        d["low_leverage"] = -s["lev"]
        d["small_size"] = -s["size"]
        d["growth_revenue"] = s["growth"]
        d["analyst_coverage"] = s["analyst"]
        d["institutional_ownership"] = s["inst"]
        d["top1_concentration"] = s["top1"]
        d["young_firm"] = -s["age"]
        d["independent_director"] = s["indep"]
        d["no_dual"] = 1.0 - s["dual"]
        d["esg_rating"] = s["esg_main"]
        d["esg_e"] = s["e_score"]
        d["esg_s"] = s["s_score"]
        d["esg_g"] = s["g_score"]
        d["text_ai"] = s["ln_ai"]
        d["text_dt"] = s["ln_dt"]
        d["text_ai_yoy"] = s["text_ai_yoy"]
        d["text_dt_yoy"] = s["text_dt_yoy"]

        nxt = nxt_map.get(date)
        # Align the forward-return *time window* with the executable backtest:
        # signal at t close -> buy at next trading day close (e) -> hold to
        # the next trading day after the next month-end (e_next).
        # NOTE: IC/FM use all stocks with data; we do not exclude limit-up or
        # suspended entries here (tradability filtering is done in the backtest).
        e = _next_trading_day(calendar, date)
        e_next = _next_trading_day(calendar, nxt) if nxt is not None else None
        if e is not None and e_next is not None:
            d["fwd_ret"] = tr.loc[e_next] / tr.loc[e] - 1.0
        else:
            d["fwd_ret"] = np.nan
        d["date"] = date
        d["code"] = d.index.astype(str)
        d["name"] = name_map.reindex(d.index).values
        d["industry"] = industry_map.reindex(d.index).values
        rows.append(d.reset_index(drop=True))

    out = pd.concat(rows, ignore_index=True)
    out["date"] = pd.to_datetime(out["date"])
    keep = ["date", "code", "name", "industry"] + FACTOR_COLUMNS + ["fwd_ret"]
    out = out[keep].sort_values(["date", "code"]).reset_index(drop=True)
    for c in FACTOR_COLUMNS:
        out[c] = pd.to_numeric(out[c], errors="coerce")

    if save:
        config.ensure_dirs()
        out.to_parquet(config.FACTOR_PANEL_PATH, index=False)
    return out
