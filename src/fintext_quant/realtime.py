"""Real-time A-share quote snapshot via Tencent's public quote endpoint.

Tencent fields (0-based after split by '~'):
1 name, 2 code, 3 last price, 4 prev close, 5 open, 6 volume(手),
30 timestamp, 31 change, 32 pct(%), 33 high, 34 low, 36 volume(手),
37 amount(万元), 38 turnover(%), 39 PE(TTM), 42 low, 43 amplitude,
45 total market cap(亿元), 47 limit_up, 48 limit_down.

Free public endpoint — may be delayed or rate-limited; research use only.
"""
from __future__ import annotations

import re
from typing import Iterable

import numpy as np
import pandas as pd
import requests

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Referer": "https://finance.qq.com",
}
ENDPOINT = "https://qt.gtimg.cn/q="
_COLS = [
    "symbol", "code", "name", "price", "prev_close", "open", "high", "low",
    "change", "pct", "volume", "amount_wan", "turnover", "pe",
    "limit_up", "limit_down", "market_cap_yi", "amplitude", "timestamp",
]
_REGEX = re.compile(r'v_([A-Za-z0-9]+)="([^"]*)"')


def to_tencent_symbol(order_book_id: str) -> str:
    code, suffix = order_book_id.split(".")
    if suffix == "XSHG":
        return "sh" + code
    if suffix == "XSHE":
        return "sz" + code
    if suffix == "BJSE":
        return "bj" + code
    return "sh" + code


def _num(parts: list[str], i: int) -> float:
    try:
        v = parts[i]
        return float(v) if v not in ("", "-") else np.nan
    except Exception:
        return np.nan


def _parse_line(symbol: str, body: str) -> dict | None:
    p = body.split("~")
    if len(p) < 49:
        return None
    ts = p[30] if len(p) > 30 else ""
    ts = pd.to_datetime(ts, format="%Y%m%d%H%M%S", errors="coerce")
    return {
        "symbol": symbol,
        "code": p[2] or symbol[2:],
        "name": p[1],
        "price": _num(p, 3),
        "prev_close": _num(p, 4),
        "open": _num(p, 5),
        "high": _num(p, 33),
        "low": _num(p, 34),
        "change": _num(p, 31),
        "pct": _num(p, 32),
        "volume": _num(p, 36),
        "amount_wan": _num(p, 37),
        "turnover": _num(p, 38),
        "pe": _num(p, 39),
        "limit_up": _num(p, 47),
        "limit_down": _num(p, 48),
        "market_cap_yi": _num(p, 45),
        "amplitude": _num(p, 43),
        "timestamp": ts,
    }


def fetch_quotes(symbols: Iterable[str], batch_size: int = 80, timeout: float = 8.0) -> pd.DataFrame:
    """Fetch a batch of Tencent symbols like 'sh600519'."""
    syms = list(dict.fromkeys(symbols))
    rows: list[dict] = []
    for i in range(0, len(syms), batch_size):
        chunk = syms[i:i + batch_size]
        url = ENDPOINT + ",".join(chunk)
        try:
            resp = requests.get(url, headers=HEADERS, timeout=timeout)
            resp.raise_for_status()
            resp.encoding = "gbk"
            for m in _REGEX.finditer(resp.text):
                row = _parse_line(m.group(1), m.group(2))
                if row is not None:
                    rows.append(row)
        except Exception:
            continue
    if not rows:
        return pd.DataFrame(columns=_COLS)
    out = pd.DataFrame(rows)
    for c in ["price", "prev_close", "open", "high", "low", "change", "pct", "volume",
              "amount_wan", "turnover", "pe", "limit_up", "limit_down", "market_cap_yi", "amplitude"]:
        out[c] = pd.to_numeric(out[c], errors="coerce")
    out["timestamp"] = pd.to_datetime(out["timestamp"], errors="coerce")
    return out[_COLS]


def fetch_indices() -> pd.DataFrame:
    return fetch_quotes(["sh000300", "sh000001"])


def fetch_index_kline(symbol: str = "sh000300", days: int = 400, timeout: float = 10.0) -> pd.DataFrame:
    """Daily index bars from Tencent (used to extend the as-of market state).

    Returns columns date/open/close/high/low/volume, sorted ascending.  Raises on
    network/parse errors so callers can fall back to the stored RQAlpha data.
    """
    url = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
    params = {"param": f"{symbol},day,,,{int(days)},qfq"}
    resp = requests.get(url, params=params, headers=HEADERS, timeout=timeout)
    resp.raise_for_status()
    js = resp.json()
    node = js.get("data", {}).get(symbol, {})
    rows = node.get("day") or node.get("qfqday") or node.get("hfqday")
    if not rows:
        raise ValueError(f"no kline rows for {symbol}")
    df = pd.DataFrame([r[:6] for r in rows], columns=["date", "open", "close", "high", "low", "volume"])
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    for c in ["open", "close", "high", "low", "volume"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=["date", "close"]).sort_values("date").drop_duplicates("date").reset_index(drop=True)
    return df
