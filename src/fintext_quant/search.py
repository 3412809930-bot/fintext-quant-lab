"""Unified intelligent search for A-share stocks, funds/ETFs and indices.

Data sources (free public endpoints; research/learning use only):
- Tencent smartbox: symbol/name/pinyin suggestions across exchanges and funds.
- Tencent quote endpoint qt.gtimg.cn: real-time stock/ETF/index quotes and
  fund NAV quotes (``jj`` prefix).
- Eastmoney fund NAV history API: historical unit net asset values.

The search deliberately filters to A-share stocks + onshore public funds/ETFs/
LOFs + indices (per the project scope).  HK/US suggestions are dropped.
"""
from __future__ import annotations

import difflib
import json
import re
import time
from functools import lru_cache

import numpy as np
import pandas as pd
import requests

from . import config, data_store, realtime

UA_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Referer": "https://finance.qq.com",
}
SMARTBOX_URL = "https://smartbox.gtimg.cn/s3/"
_QUOTE_REGEX = re.compile(r'v_([A-Za-z0-9]+)="([^"]*)"')

# Public repo ships an empty default; personal watchlists live in data/watchlist.json
# (git-ignored).  Use the search detail "加入自选" button to add funds/stocks.
DEFAULT_WATCHLIST: list[dict] = []


# ---------------------------------------------------------------------------
# Smartbox suggestion parsing/search
# ---------------------------------------------------------------------------
def _decode_v_hint(text: str) -> str:
    m = re.search(r'v_hint="(.*?)"', text, flags=re.S)
    if not m:
        return ""
    raw = m.group(1)
    if raw == "N" or not raw:
        return ""
    try:
        return json.loads('"' + raw + '"')
    except Exception:
        # Decode any residual unicode escapes conservatively.
        try:
            return raw.encode("utf-8").decode("unicode_escape")
        except Exception:
            return raw


def _classify(market: str, category: str) -> str | None:
    """Map Tencent suggestion category to a display type; None means drop it."""
    if market in ("hk", "us"):
        return None
    cat = (category or "").upper()
    if market == "jj":
        if "ETF" in cat:
            return "场外ETF联接"
        if "QDII" in cat:
            return "QDII基金"
        if "LOF" in cat:
            return "LOF基金"
        return "场外基金"
    if market in ("sh", "sz", "bj"):
        if cat.startswith("GP"):
            return "A股"
        if cat == "ETF" or cat.startswith("ETF"):
            return "ETF"
        if cat == "LOF" or cat.startswith("LOF"):
            return "LOF"
        if cat == "ZS" or "指数" in cat:
            return "指数"
        if "QDII-ETF" in cat:
            return "ETF"
        if "QDII-LOF" in cat:
            return "LOF"
        if cat in ("KJ", "QDII"):
            return "场外基金"
        # Tencent equity categories such as GP-A, GP-A-KCB, etc.
        if cat.startswith("GP"):
            return "A股"
    return None


def parse_smartbox(text: str) -> list[dict]:
    """Parse Tencent smartbox response into a list of suggestion dicts."""
    body = _decode_v_hint(text)
    if not body:
        return []
    out: list[dict] = []
    for token in body.split("^"):
        parts = token.split("~")
        if len(parts) < 4:
            continue
        market, code, name, pinyin = parts[0], parts[1], parts[2], parts[3]
        category = parts[4] if len(parts) > 4 else ""
        display = _classify(market, category)
        if display is None:
            continue
        symbol = f"jj{code}" if market == "jj" else f"{market}{code}"
        out.append({
            "symbol": symbol, "market": market, "code": code, "name": name,
            "pinyin": pinyin, "category": category, "type": display,
        })
    return out


_SMARTBOX_TTL = 300.0
_SMARTBOX_CACHE: dict[str, tuple[float, tuple[dict, ...]]] = {}


def _smartbox_call(query: str, timeout: float = 8.0) -> tuple[dict, ...]:
    """Call smartbox with a short TTL cache; never cache failures/empty results."""
    key = query.strip()
    now = time.monotonic()
    hit = _SMARTBOX_CACHE.get(key)
    if hit is not None and hit[0] > now:
        return hit[1]
    try:
        r = requests.get(
            SMARTBOX_URL, params={"v": "2", "q": query, "t": "all"},
            headers=UA_HEADERS, timeout=timeout,
        )
        r.raise_for_status()
        res = tuple(parse_smartbox(r.text))
        if res:
            _SMARTBOX_CACHE[key] = (now + _SMARTBOX_TTL, res)
        return res
    except Exception:
        return tuple()


_QUERY_ALIASES = {
    "华泰博瑞": "华泰柏瑞",
    "地波动": "低波动",
    "连接": "联接",
}


def _normalize_query(q: str) -> str:
    s = re.sub(r"\s+", "", str(q or "")).strip()
    for wrong, right in _QUERY_ALIASES.items():
        s = s.replace(wrong, right)
    return s


def _fuzzy_watchlist(query: str, threshold: float = 0.55) -> list[dict]:
    q = _normalize_query(query).lower()
    if not q:
        return []
    scored = []
    for w in load_watchlist():
        name = _normalize_query(w.get("name", "")).lower()
        if not name:
            continue
        if w.get("code") == q or q in name:
            scored.append((1.0, w))
            continue
        sim = difflib.SequenceMatcher(None, q, name).ratio()
        if sim >= threshold:
            scored.append((sim, w))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [{
        "symbol": w["symbol"], "market": "jj", "code": w["code"], "name": w["name"],
        "pinyin": "", "category": w.get("category", ""), "type": w.get("type", "场外基金"),
    } for _, w in scored]


def _fuzzy_instruments(query: str, limit: int = 10, threshold: float = 0.55) -> list[dict]:
    """Typo-tolerant fallback over the local A-share instrument master."""
    q = _normalize_query(query)
    if len(q) < 2:
        return []
    try:
        inst = data_store.load_instruments()
    except Exception:
        return []
    sub = inst[inst["type"] == "CS"].copy()
    if "status" in sub.columns:
        active = sub[sub["status"].astype(str).str.lower() == "active"]
        if len(active):
            sub = active
    ql = q.lower()
    scored = []
    for row in sub[["order_book_id", "exchange", "symbol", "abbrev_symbol"]].itertuples(index=False):
        name = str(row.symbol or "")
        if not name:
            continue
        code = str(row.order_book_id).split(".")[0]
        py = str(row.abbrev_symbol or "").lower()
        if ql == code:
            score = 1.0
        elif ql == py or (py and py.startswith(ql)):
            score = 0.92
        elif ql in name.lower():
            score = 0.85
        else:
            score = difflib.SequenceMatcher(None, ql, name.lower()).ratio()
        if score >= threshold:
            scored.append((score, row, code, name, py))
    scored.sort(key=lambda x: x[0], reverse=True)
    out = []
    for score, row, code, name, py in scored[:limit]:
        exch = str(row.exchange).upper()
        prefix = {"XSHG": "sh", "XSHE": "sz", "BJSE": "bj"}.get(exch, "sh")
        out.append({
            "symbol": f"{prefix}{code}", "market": prefix, "code": code,
            "name": name, "pinyin": py, "category": "GP-A", "type": "A股",
        })
    return out


def _rank_suggestions(q: str, items: list[dict]) -> list[dict]:
    norm_q = re.sub(r"\s+", "", q).lower()
    q_digits = re.sub(r"\D", "", norm_q)
    scored = []
    for pos, it in enumerate(items):
        name_l = it["name"].lower()
        name_n = re.sub(r"[\s()（）\-]", "", name_l)
        pinyin_l = (it.get("pinyin") or "").lower()
        score = 0.0
        if it["code"] == q_digits and q_digits:
            score += 100
        if name_l == norm_q or name_n == norm_q:
            score += 80
        elif name_l.startswith(norm_q) or name_n.startswith(norm_q):
            score += 50
        elif norm_q and norm_q in name_l:
            score += 30
        if pinyin_l == norm_q or pinyin_l.startswith(norm_q):
            score += 35
        # Similarity helps long fund names with suffixes (A/C/Y).
        sim = difflib.SequenceMatcher(None, norm_q, name_n).ratio()
        score += sim * 25
        # Prefer A share class over C when names are otherwise identical.
        if re.search(r"A$", it["name"]):
            score += 1.5
        type_bonus = {"A股": 2.0, "场外基金": 1.5, "场外ETF联接": 1.5, "ETF": 1.2,
                      "LOF": 1.0, "指数": 1.0}.get(it["type"], 0.0)
        score += type_bonus
        scored.append((score, -pos, it))
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [x[2] for x in scored]


def search_securities(query: str, limit: int = 30, max_trims: int = 14) -> pd.DataFrame:
    """Search A-share stocks, funds/ETFs/LOFs and indices by name/code/pinyin."""
    q = re.sub(r"\s+", " ", str(query or "")).strip()
    cols = ["symbol", "market", "code", "name", "pinyin", "category", "type", "score_query"]
    if not q:
        return pd.DataFrame(columns=cols)
    q_compact = re.sub(r"\s+", "", q)
    q_norm = _normalize_query(q)
    attempts = [q_norm]
    # Progressive prefix trimming handles long fund names whose full string
    # returns no suggestion from the endpoint.
    for cut in range(len(q_norm) - 1, max(1, len(q_norm) - max_trims), -1):
        attempts.append(q_norm[:cut])
    if q_compact != q_norm:
        attempts.append(q_compact)
    raw_items: list[dict] = []
    for attempt in attempts:
        res = list(_smartbox_call(attempt))
        if res:
            raw_items = res
            break
    if not raw_items:
        # Fallback: try individual tokens (e.g. "南方 纳斯达克100").
        for tok in q.split():
            tok_n = _normalize_query(tok)
            if len(tok_n) >= 2:
                res = list(_smartbox_call(tok_n))
                if res:
                    raw_items = res
                    break
    if not raw_items:
        # Local typo-tolerant fallbacks: watchlist funds first, then A-share master.
        raw_items = _fuzzy_watchlist(q_norm) + _fuzzy_instruments(q_norm)
    ranked = _rank_suggestions(q_norm, raw_items)
    # De-duplicate by symbol preserving rank order.
    seen = set()
    uniq = []
    for it in ranked:
        if it["symbol"] in seen:
            continue
        seen.add(it["symbol"])
        uniq.append({**it, "score_query": q_compact})
        if len(uniq) >= limit:
            break
    return pd.DataFrame(uniq, columns=cols)


# ---------------------------------------------------------------------------
# Real-time quotes: stocks/ETFs/indices use realtime.fetch_quotes; funds use jj
# ---------------------------------------------------------------------------
def _parse_fund_line(symbol: str, body: str) -> dict | None:
    p = body.split("~")
    if len(p) < 9:
        return None

    def _f(i):
        try:
            v = p[i]
            return float(v) if v not in ("", "-", "--") else np.nan
        except Exception:
            return np.nan

    return {
        "symbol": symbol,
        "code": p[0] or symbol[2:],
        "name": p[1],
        "unit_nav": _f(5),
        "accum_nav": _f(6),
        "pct": _f(7),
        "date": p[8],
        "raw_type": p[9] if len(p) > 9 else "",
    }


def fetch_fund_quotes(codes) -> pd.DataFrame:
    """Fetch fund NAV quotes from Tencent (``jj`` codes)."""
    syms = [("jj" + str(c).zfill(6)) if not str(c).startswith("jj") else str(c) for c in codes]
    syms = list(dict.fromkeys(syms))
    rows = []
    if syms:
        try:
            r = requests.get(realtime.ENDPOINT + ",".join(syms), headers=realtime.HEADERS, timeout=8)
            r.raise_for_status()
            text = r.content.decode("gbk", errors="ignore")
            for m in _QUOTE_REGEX.finditer(text):
                row = _parse_fund_line(m.group(1), m.group(2))
                if row:
                    rows.append(row)
        except Exception:
            pass
    cols = ["symbol", "code", "name", "unit_nav", "accum_nav", "pct", "date", "raw_type"]
    if not rows:
        return pd.DataFrame(columns=cols)
    out = pd.DataFrame(rows)
    for c in ["unit_nav", "accum_nav", "pct"]:
        out[c] = pd.to_numeric(out[c], errors="coerce")
    out["date"] = pd.to_datetime(out["date"], errors="coerce")
    return out[cols]


def _fund_history_call(code: str, pages: int = 12) -> tuple[tuple, ...]:
    """Eastmoney history returns at most 20 rows per page; paginate."""
    url = "https://api.fund.eastmoney.com/f10/lsjz"
    headers = {**UA_HEADERS, "Referer": "https://fund.eastmoney.com/"}
    out: list[tuple] = []
    for page in range(1, max(1, pages) + 1):
        try:
            r = requests.get(url, params={"fundCode": code, "pageIndex": page, "pageSize": 20},
                             headers=headers, timeout=10)
            r.raise_for_status()
            js = r.json()
            rows = (js.get("Data") or {}).get("LSJZList") or []
        except Exception:
            break
        if not rows:
            break
        for row in rows:
            out.append((row.get("FSRQ"), row.get("DWJZ"), row.get("LJJZ"), row.get("JZZZL")))
        if len(rows) < 20:
            break
    return tuple(out)


def fetch_fund_nav_history(code: str, days: int = 240) -> pd.DataFrame:
    """Historical NAV series via Eastmoney (ascending dates)."""
    code = str(code).zfill(6)
    rows = _fund_history_call(code, pages=int(np.ceil(max(20, min(1000, days)) / 20)))
    cols = ["date", "unit_nav", "accum_nav", "pct"]
    if not rows:
        return pd.DataFrame(columns=cols)
    df = pd.DataFrame(rows, columns=cols).drop_duplicates(subset=["date"])
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    for c in ["unit_nav", "accum_nav", "pct"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df.dropna(subset=["date"]).sort_values("date").reset_index(drop=True)


# ---------------------------------------------------------------------------
# On-demand stock history for non-CSI300 search results (local RQAlpha bundle)
# ---------------------------------------------------------------------------
def _order_book_id_for_code(code: str) -> str | None:
    code = str(code).zfill(6)
    try:
        info = data_store._instrument_by_code().get(code)  # noqa: SLF001
        if info and info.get("order_book_id"):
            return info["order_book_id"]
    except Exception:
        pass
    if code.startswith(("920", "4", "8")):
        return f"{code}.BJSE"
    if code.startswith(("6", "9")):
        return f"{code}.XSHG"
    if code.startswith(("0", "3")):
        return f"{code}.XSHE"
    return None


@lru_cache(maxsize=64)
def load_stock_history(code: str, start: str = "2017-01-01") -> pd.DataFrame:
    """Daily OHLCV for any A-share in the RQAlpha bundle (falls back to Tencent)."""
    code = str(code).zfill(6)
    obid = _order_book_id_for_code(code)
    cols = ["date", "open", "high", "low", "close", "volume", "amount"]
    try:
        import h5py
        with h5py.File(config.BUNDLE_DIR / "stocks.h5", "r") as fh:
            if obid in fh:
                arr = fh[obid][:]
                s_int = int(pd.Timestamp(start).strftime("%Y%m%d")) * 1000000
                mask = arr["datetime"] >= s_int
                if mask.any():
                    ds = arr[mask]
                    return pd.DataFrame({
                        "date": pd.to_datetime(ds["datetime"].astype("int64") // 1000000, format="%Y%m%d"),
                        "open": ds["open"].astype(float),
                        "high": ds["high"].astype(float),
                        "low": ds["low"].astype(float),
                        "close": ds["close"].astype(float),
                        "volume": ds["volume"].astype(float),
                        "amount": ds["total_turnover"].astype(float),
                    })[cols]
    except Exception:
        pass
    # Fallback: Tencent daily kline (recent ~320 trading days).
    try:
        if obid:
            code_, suffix = obid.split(".")
            sym = {"XSHG": "sh", "XSHE": "sz", "BJSE": "bj"}.get(suffix, "sh") + code_
            df = realtime.fetch_index_kline(sym, days=320)
            df["volume"] = df["volume"] * 100.0
            df["amount"] = np.nan
            return df[cols]
    except Exception:
        pass
    return pd.DataFrame(columns=cols)


# ---------------------------------------------------------------------------
# Local watchlist (persisted under data/, seeded with the user's two funds)
# ---------------------------------------------------------------------------
def load_watchlist() -> list[dict]:
    path = config.WATCHLIST_PATH
    if not path.exists():
        return [dict(x) for x in DEFAULT_WATCHLIST]
    try:
        items = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(items, list):
            return items
    except Exception:
        pass
    return [dict(x) for x in DEFAULT_WATCHLIST]


def save_watchlist(items: list[dict]) -> None:
    path = config.WATCHLIST_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def watchlist_symbols(items: list[dict]) -> list[str]:
    return [str(x.get("symbol") or "") for x in items if x.get("symbol")]
