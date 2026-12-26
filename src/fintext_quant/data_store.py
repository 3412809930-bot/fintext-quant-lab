"""Data layer: load/build the cached CSI 300 dataset from RQAlpha bundle + text panel.

Caches live in data/cache/*.parquet and are rebuilt by scripts/build_cache.py.
"""
from __future__ import annotations

import json
import pickle
from functools import lru_cache
from pathlib import Path
from typing import Dict, List

import h5py
import numpy as np
import pandas as pd

from . import config


# ----------------------------------------------------------------------------
# RQAlpha instruments
# ----------------------------------------------------------------------------
@lru_cache(maxsize=1)
def load_instruments() -> pd.DataFrame:
    path = config.BUNDLE_DIR / "instruments.pk"
    with open(path, "rb") as fh:
        rows = pickle.load(fh)
    df = pd.DataFrame(rows)
    return df


@lru_cache(maxsize=1)
def _instrument_by_code() -> Dict[str, dict]:
    df = load_instruments()
    stocks = df[df["type"] == "CS"].copy()
    stocks["code"] = stocks["order_book_id"].str.split(".").str[0]
    return stocks.drop_duplicates("code").set_index("code").to_dict("index")


# ----------------------------------------------------------------------------
# Universe
# ----------------------------------------------------------------------------
def build_universe(refresh: bool = True) -> pd.DataFrame:
    """Fetch CSI 300 constituents (akshare) and enrich with RQAlpha metadata."""
    if not refresh and config.UNIVERSE_PATH.exists():
        return load_universe()
    import akshare as ak

    raw = ak.index_stock_cons_csindex(symbol=config.UNIVERSE_SYMBOL)
    out = pd.DataFrame({
        "code": raw["成分券代码"].astype(str).str.zfill(6),
        "name": raw["成分券名称"].astype(str),
        "exchange": raw["交易所"].astype(str),
        "snapshot_date": str(raw["日期"].iloc[0]) if "日期" in raw.columns else "",
    })
    info = _instrument_by_code()
    out["order_book_id"] = out["code"].map(lambda c: info.get(c, {}).get("order_book_id"))
    out["industry_name"] = out["code"].map(lambda c: info.get(c, {}).get("industry_name"))
    out["sector_name"] = out["code"].map(lambda c: info.get(c, {}).get("sector_code_name"))
    out["listed_date"] = out["code"].map(lambda c: info.get(c, {}).get("listed_date"))
    out = out.dropna(subset=["order_book_id"]).reset_index(drop=True)
    config.CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    out.to_csv(config.UNIVERSE_PATH, index=False, encoding="utf-8-sig")
    return out


def load_universe() -> pd.DataFrame:
    return pd.read_csv(config.UNIVERSE_PATH, dtype={"code": str, "order_book_id": str})


# ----------------------------------------------------------------------------
# Prices / index
# ----------------------------------------------------------------------------
_INT_START = 20170101 * 1000000
_INT_START_FULL = 20050101 * 1000000
_INT_END = 20261130 * 1000000 + 235959


def _read_h5_rows(ds: np.ndarray) -> pd.DataFrame:
    dt = pd.to_datetime(ds["datetime"].astype("int64") // 1000000, format="%Y%m%d")
    return pd.DataFrame({
        "date": dt,
        "open": ds["open"].astype(float),
        "high": ds["high"].astype(float),
        "low": ds["low"].astype(float),
        "close": ds["close"].astype(float),
        "prev_close": ds["prev_close"].astype(float),
        "limit_up": ds["limit_up"].astype(float) if "limit_up" in ds.dtype.names else np.nan,
        "limit_down": ds["limit_down"].astype(float) if "limit_down" in ds.dtype.names else np.nan,
        "volume": ds["volume"].astype(float),
        "amount": ds["total_turnover"].astype(float),
    })


def build_prices() -> pd.DataFrame:
    uni = build_universe(refresh=False) if config.UNIVERSE_PATH.exists() else build_universe(refresh=True)
    frames: List[pd.DataFrame] = []
    with h5py.File(config.BUNDLE_DIR / "stocks.h5", "r") as fh:
        for code, obid in uni[["code", "order_book_id"]].itertuples(index=False):
            if obid not in fh:
                continue
            arr = fh[obid][:]
            mask = (arr["datetime"] >= _INT_START) & (arr["datetime"] <= _INT_END)
            if not mask.any():
                continue
            df = _read_h5_rows(arr[mask])
            df.insert(0, "code", code)
            frames.append(df)
    out = pd.concat(frames, ignore_index=True)
    out = out.sort_values(["code", "date"]).drop_duplicates(["code", "date"]).reset_index(drop=True)
    config.ensure_dirs()
    out.to_parquet(config.PRICES_PATH, index=False)
    return out


def build_index() -> pd.DataFrame:
    with h5py.File(config.BUNDLE_DIR / "indexes.h5", "r") as fh:
        arr = fh[config.INDEX_SYMBOL][:]
    mask = (arr["datetime"] >= _INT_START) & (arr["datetime"] <= _INT_END)
    df = _read_h5_rows(arr[mask])
    df = df.drop(columns=["limit_up", "limit_down"], errors="ignore")
    df = df.sort_values("date").drop_duplicates("date").reset_index(drop=True)
    config.ensure_dirs()
    df.to_parquet(config.INDEX_PATH, index=False)
    return df


def _build_index_series(symbol: str, path, start_int: int) -> pd.DataFrame:
    with h5py.File(config.BUNDLE_DIR / "indexes.h5", "r") as fh:
        if symbol not in fh:
            raise KeyError(f"index {symbol} not found in RQAlpha bundle")
        arr = fh[symbol][:]
    mask = (arr["datetime"] >= start_int) & (arr["datetime"] <= _INT_END)
    df = _read_h5_rows(arr[mask])
    df = df.drop(columns=["limit_up", "limit_down"], errors="ignore")
    df = df.sort_values("date").drop_duplicates("date").reset_index(drop=True)
    config.ensure_dirs()
    df.to_parquet(path, index=False)
    return df


def build_index_full() -> pd.DataFrame:
    """CSI 300 price index, full history since 2005 (for market-state models)."""
    return _build_index_series(config.INDEX_SYMBOL, config.INDEX_PRICE_FULL_PATH, _INT_START_FULL)


def build_index_tr() -> pd.DataFrame:
    """CSI 300 total-return index H00300 (dividends reinvested), full history."""
    return _build_index_series(config.INDEX_TR_SYMBOL, config.INDEX_TR_PATH, _INT_START_FULL)


def load_prices() -> pd.DataFrame:
    df = pd.read_parquet(config.PRICES_PATH)
    df["code"] = df["code"].astype(str)
    return df


def load_index() -> pd.DataFrame:
    return pd.read_parquet(config.INDEX_PATH)


def load_index_full() -> pd.DataFrame:
    if not config.INDEX_PRICE_FULL_PATH.exists():
        return build_index_full()
    return pd.read_parquet(config.INDEX_PRICE_FULL_PATH)


def load_index_tr() -> pd.DataFrame:
    if not config.INDEX_TR_PATH.exists():
        return build_index_tr()
    return pd.read_parquet(config.INDEX_TR_PATH)


# ----------------------------------------------------------------------------
# Text / fundamental panel (lagged annual data)
# ----------------------------------------------------------------------------
_PANEL_COLS = [
    "stkcd6", "year", "name", "ln_ai", "ln_dt", "roa", "lev", "size", "growth",
    "tobinq", "esg_main", "e_score", "s_score", "g_score", "soe", "analyst",
    "inst", "top1", "indep", "dual", "age", "industry",
]


def build_panel() -> pd.DataFrame:
    if not config.PANEL_SOURCE.exists():
        raise FileNotFoundError(
            f"找不到原始面板：{config.PANEL_SOURCE}。请确认既有 AI/ESG 数据仍在原位。"
        )
    uni_codes = set(load_universe()["code"])
    df = pd.read_csv(config.PANEL_SOURCE, usecols=_PANEL_COLS)
    df["code"] = df["stkcd6"].astype(int).astype(str).str.zfill(6)
    df = df[df["code"].isin(uni_codes)].copy()
    df = df.drop(columns=["stkcd6"])
    df = df.sort_values(["code", "year"]).reset_index(drop=True)
    # year-over-year changes (for text momentum-style factors)
    df["text_ai_yoy"] = df.groupby("code")["ln_ai"].diff()
    df["text_dt_yoy"] = df.groupby("code")["ln_dt"].diff()
    config.ensure_dirs()
    df.to_parquet(config.PANEL_PATH, index=False)
    return df


def load_panel() -> pd.DataFrame:
    df = pd.read_parquet(config.PANEL_PATH)
    df["code"] = df["code"].astype(str)
    return df


# ----------------------------------------------------------------------------
# Dictionaries
# ----------------------------------------------------------------------------
def load_ai_words() -> List[str]:
    return json.loads((config.DICT_DIR / "ai_dict_73.json").read_text(encoding="utf-8"))


def load_dt_words() -> List[str]:
    obj = json.loads((config.DICT_DIR / "dt_dict_76.json").read_text(encoding="utf-8"))
    if isinstance(obj, dict):
        out: List[str] = []
        for words in obj.values():
            out.extend(words)
        return out
    return list(obj)


def build_all() -> dict:
    """Build every cache. Returns a small summary dict."""
    config.ensure_dirs()
    uni = build_universe(refresh=True)
    prices = build_prices()
    index = build_index()
    index_full = build_index_full()
    index_tr = build_index_tr()
    panel = build_panel()
    summary = {
        "universe_rows": int(len(uni)),
        "price_rows": int(len(prices)),
        "price_stocks": int(prices["code"].nunique()),
        "price_start": str(prices["date"].min().date()),
        "price_end": str(prices["date"].max().date()),
        "index_rows": int(len(index)),
        "index_full_rows": int(len(index_full)),
        "index_tr_rows": int(len(index_tr)),
        "index_full_start": str(index_full["date"].min().date()),
        "index_full_end": str(index_full["date"].max().date()),
        "panel_rows": int(len(panel)),
        "panel_stocks": int(panel["code"].nunique()),
        "panel_years": [int(panel["year"].min()), int(panel["year"].max())],
    }
    return summary
