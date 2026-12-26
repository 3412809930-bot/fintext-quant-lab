"""Strategy presets built on oriented factors (higher = more attractive)."""
from __future__ import annotations

from .factors import FACTOR_COLUMNS

STRATEGY_PRESETS: dict[str, dict] = {
    "multifactor": {
        "label": "多因子增强",
        "tagline": "动量 + 价值 + 质量 + 低杠杆 + 小市值 + 低波动",
        "weights": {
            "momentum_12_1": 1.0,
            "value_inv_tobinq": 1.0,
            "quality_roa": 1.0,
            "low_leverage": 1.0,
            "small_size": 1.0,
            "low_vol_60d": 1.0,
        },
        "default_top_n": 30,
        "period_hint": "2019–2024（含文本/基本面因子）",
    },
    "text_alpha": {
        "label": "文本增强",
        "tagline": "AI 披露 + 数字化披露 + 动量 + 质量 + 小市值",
        "weights": {
            "text_ai": 1.0,
            "text_dt": 1.0,
            "momentum_12_1": 1.0,
            "quality_roa": 1.0,
            "small_size": 1.0,
        },
        "default_top_n": 30,
        "period_hint": "2019–2024（含文本因子）",
    },
    "quality_value": {
        "label": "价值质量",
        "tagline": "低估值 + 高 ROA + 低杠杆 + 低波动",
        "weights": {
            "value_inv_tobinq": 1.0,
            "quality_roa": 1.0,
            "low_leverage": 1.0,
            "low_vol_60d": 1.0,
        },
        "default_top_n": 30,
        "period_hint": "2019–2024（含基本面因子）",
    },
    "illiquidity": {
        "label": "非流动性溢价",
        "tagline": "低成交额 + 高 Amihud + 动量 + 小市值",
        "weights": {
            "illiquidity_amount_20d": 1.0,
            "illiquidity_amihud_20d": 1.0,
            "momentum_12_1": 1.0,
            "small_size": 1.0,
        },
        "default_top_n": 30,
        "period_hint": "2019–2024（含基本面因子）",
    },
    "price_trend": {
        # Key kept for backward compatibility; label reflects actual exposure:
        # 2 of 4 equal weights sit on the highly correlated illiquidity pair.
        "label": "量价多因子",
        "tagline": "12-1 动量 + 低波 + 非流动性（非流动性对占 2/4 权重，互相关 0.876）",
        "weights": {
            "momentum_12_1": 1.0,
            "low_vol_60d": 1.0,
            "illiquidity_amount_20d": 1.0,
            "illiquidity_amihud_20d": 1.0,
        },
        "default_top_n": 30,
        "period_hint": "2019–2026-11（纯量价因子）",
    },
    "price_trend_dedup": {
        "label": "量价多因子（去重）",
        "tagline": "动量 + 低波 + 非流动性（非流动性两代理合并为 1 份权重，各 0.5）",
        "weights": {
            "momentum_12_1": 1.0,
            "low_vol_60d": 1.0,
            "illiquidity_amount_20d": 0.5,
            "illiquidity_amihud_20d": 0.5,
        },
        "default_top_n": 30,
        "period_hint": "2019–2026-11（纯量价因子，去相关冗余）",
    },
    "all_factors": {
        "label": "全因子等权",
        "tagline": "全部 31 个因子等权合成（覆盖全部维度的基准实验）",
        "weights": {f: 1.0 for f in FACTOR_COLUMNS},
        "default_top_n": 30,
        "period_hint": "2019–2024（含文本/基本面因子）",
    },
}
