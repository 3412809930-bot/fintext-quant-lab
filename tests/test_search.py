"""Offline tests for smartbox parsing, typo normalization and quote parsing."""
import numpy as np

from fintext_quant import search


SMARTBOX_SAMPLE = (
    'v_hint="sh~601869~\\u957f\\u98de\\u5149\\u7ea4~cfgx~GP-A'
    '^hk~06869~\\u957f\\u98de\\u5149\\u7ea4\\u5149\\u7f06~cfgxgl~GP'
    '^jj~016452~\\u5357\\u65b9\\u7eb3\\u65af\\u8fbe\\u514b100\\u6307\\u6570(QDII)A~nfnsdk100zsqdiia~QDII'
    '^sh~000300~\\u6caa\\u6df1300~hs300~ZS";'
)


def test_parse_smartbox_filters_hk_and_classifies():
    rows = search.parse_smartbox(SMARTBOX_SAMPLE)
    assert [r["symbol"] for r in rows] == ["sh601869", "jj016452", "sh000300"]
    assert rows[0]["name"] == "长飞光纤" and rows[0]["type"] == "A股"
    assert rows[1]["type"] == "QDII基金"
    assert rows[2]["type"] == "指数"


def test_parse_smartbox_empty_marker():
    assert search.parse_smartbox('v_hint="N";') == []


def test_typo_normalization_and_watchlist_fallback(monkeypatch):
    assert search._normalize_query("华泰博瑞中证红利地波动etf连接A") == "华泰柏瑞中证红利低波动etf联接A"
    # Must NOT rewrite legitimate stocks such as 博瑞医药/博瑞传播.
    assert search._normalize_query("博瑞医药") == "博瑞医药"
    assert search._normalize_query("博瑞传播") == "博瑞传播"
    # Fuzzy fallback works against the local watchlist (default empty in public repo).
    monkeypatch.setattr(search, "load_watchlist", lambda: [{
        "symbol": "jj007466", "code": "007466", "name": "华泰柏瑞中证红利低波动ETF联接A",
        "type": "场外基金", "category": "KJ",
    }])
    fw = search._fuzzy_watchlist("华泰博瑞中证红利地波动ETF连接A")
    assert fw and fw[0]["code"] == "007466"


def test_order_book_id_for_bse_920_codes():
    assert search._order_book_id_for_code("920999") == "920999.BJSE"
    assert search._order_book_id_for_code("601869") == "601869.XSHG"
    assert search._order_book_id_for_code("000001") == "000001.XSHE"


def test_smartbox_does_not_cache_failures(monkeypatch):
    import requests

    search._SMARTBOX_CACHE.clear()

    class _Resp:
        text = SMARTBOX_SAMPLE

        def raise_for_status(self):
            return None

    calls = {"n": 0}

    def flaky(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise requests.ConnectionError("temporary")
        return _Resp()

    monkeypatch.setattr(search.requests, "get", flaky)
    assert search._smartbox_call("长飞光纤") == ()
    second = search._smartbox_call("长飞光纤")
    assert len(second) == 3
    # Now served from TTL cache; no third HTTP call.
    assert len(search._smartbox_call("长飞光纤")) == 3
    assert calls["n"] == 2
    search._SMARTBOX_CACHE.clear()


def test_fund_quote_line_parse():
    body = "007466~华泰柏瑞中证红利低波动ETF联接A~0.0000~0.0000~~1.6840~2.0390~-0.3845~2026-12-24~"
    row = search._parse_fund_line("jj007466", body)
    assert row["code"] == "007466"
    assert row["unit_nav"] == 1.684
    assert row["accum_nav"] == 2.039
    assert row["pct"] == -0.3845
    assert row["date"] == "2026-12-24"


def test_rank_exact_code_first():
    items = [
        {"symbol": "sh600519", "code": "600519", "name": "贵州茅台", "pinyin": "gzmt", "category": "GP-A", "type": "A股"},
        {"symbol": "sh600903", "code": "600903", "name": "贵州燃气", "pinyin": "gzrq", "category": "GP-A", "type": "A股"},
    ]
    ranked = search._rank_suggestions("600519", items)
    assert ranked[0]["symbol"] == "sh600519"
