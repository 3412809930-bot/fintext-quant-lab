"""Daily price matrices derived from RQAlpha bundle data.

TR (total-return index) uses RQAlpha's `prev_close`, which is adjusted on
ex-dividend dates; `close / prev_close - 1` therefore includes dividends.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import pandas as pd

from . import data_store


@dataclass(frozen=True)
class PriceMatrices:
    calendar: pd.DatetimeIndex
    close: pd.DataFrame
    high: pd.DataFrame
    low: pd.DataFrame
    tr: pd.DataFrame
    ret: pd.DataFrame
    amount: pd.DataFrame
    volume: pd.DataFrame
    limit_up: pd.DataFrame
    limit_down: pd.DataFrame


@lru_cache(maxsize=1)
def load_price_matrices() -> PriceMatrices:
    prices = data_store.load_prices().copy()
    prices = prices.sort_values(["code", "date"]).reset_index(drop=True)

    # Dividend-adjusted daily return: prev_close is adjusted on ex-dividend days.
    prev = prices["prev_close"].where(prices["prev_close"] > 0)
    ret = prices["close"] / prev - 1.0
    fallback = prices.groupby("code")["close"].pct_change()
    ret = ret.where(np.isfinite(ret), fallback)
    prices["ret"] = ret.clip(-0.5, 1.0)

    index = data_store.load_index()
    calendar = pd.DatetimeIndex(sorted(pd.to_datetime(index["date"]).unique()))

    def pivot(col: str) -> pd.DataFrame:
        return (
            prices.pivot(index="date", columns="code", values=col)
            .reindex(calendar)
        )

    close = pivot("close").ffill()
    high = pivot("high").ffill()
    low = pivot("low").ffill()
    amount = pivot("amount")
    volume = pivot("volume")
    limit_up = pivot("limit_up")
    limit_down = pivot("limit_down")
    ret_p = pivot("ret")

    # A stock only exists after its first valid close; missing day after listing = suspended (ret 0).
    listed = close.notna().cummax()
    ret_p = ret_p.where(listed).fillna(0.0).where(listed)
    tr = (1.0 + ret_p).cumprod()

    return PriceMatrices(
        calendar=calendar,
        close=close,
        high=high,
        low=low,
        tr=tr,
        ret=ret_p,
        amount=amount,
        volume=volume,
        limit_up=limit_up,
        limit_down=limit_down,
    )
