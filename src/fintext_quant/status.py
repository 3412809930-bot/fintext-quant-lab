"""Data freshness, system status and lightweight experiment registry.

Supports the project's "现在的状况" definition (4D):
1. market state  -> computed by prediction.market_direction_model (as-of date)
2. system state  -> this module: data cutoffs, coverage, staleness, version
3. paper portfolio state -> app calls the cached backtest for the paper strategy
In addition, the experiment log records monthly review snapshots so changes can
be compared over time; it is a disciplined research loop, not auto-tuning.
"""
from __future__ import annotations

import json
import subprocess
from datetime import datetime
from pathlib import Path

import pandas as pd

from . import config

PROJECT_ROOT = config.PROJECT_ROOT


def _file_meta(path: Path) -> dict:
    if not path.exists():
        return {"exists": False, "mtime": None, "size_mb": None}
    stat = path.stat()
    return {
        "exists": True,
        "mtime": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
        "size_mb": round(stat.st_size / 1e6, 2),
    }


def _read_parquet_meta(path: Path) -> dict:
    meta = _file_meta(path)
    if not meta["exists"]:
        return meta
    try:
        df = pd.read_parquet(path)
        meta["rows"] = int(len(df))
        if "date" in df.columns:
            d = pd.to_datetime(df["date"])
            meta["start"] = str(d.min().date())
            meta["end"] = str(d.max().date())
        if "code" in df.columns:
            meta["stocks"] = int(df["code"].astype(str).nunique())
        if "year" in df.columns:
            meta["years"] = [int(df["year"].min()), int(df["year"].max())]
        if "fwd_ret" in df.columns:
            valid = df.dropna(subset=["fwd_ret"])
            meta["last_fwd_date"] = str(pd.to_datetime(valid["date"]).max().date()) if len(valid) else None
        if "quality_roa" in df.columns:
            f = df.dropna(subset=["quality_roa"])
            meta["last_fundamental_date"] = str(pd.to_datetime(f["date"]).max().date()) if len(f) else None
        if "signal_date" in df.columns:
            meta["last_signal_date"] = str(pd.to_datetime(df["signal_date"]).max().date())
    except Exception as exc:  # noqa: BLE001
        meta["error"] = f"{type(exc).__name__}: {exc}"
    return meta


def data_status() -> dict:
    """Snapshot of all local data caches and known caveats."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    universe = {"exists": config.UNIVERSE_PATH.exists()}
    if universe["exists"]:
        try:
            u = pd.read_csv(config.UNIVERSE_PATH, dtype={"code": str})
            universe.update({
                "rows": int(len(u)),
                "snapshot_date": str(u["snapshot_date"].dropna().iloc[0]) if "snapshot_date" in u.columns and u["snapshot_date"].notna().any() else "",
            })
        except Exception as exc:  # noqa: BLE001
            universe["error"] = str(exc)
    prices = _read_parquet_meta(config.PRICES_PATH)
    index = _read_parquet_meta(config.INDEX_PATH)
    index_full = _read_parquet_meta(config.INDEX_PRICE_FULL_PATH)
    index_tr = _read_parquet_meta(config.INDEX_TR_PATH)
    panel = _read_parquet_meta(config.PANEL_PATH)
    factors = _read_parquet_meta(config.FACTOR_PANEL_PATH)

    warnings: list[str] = []
    if panel.get("years") and panel["years"][1] < datetime.now().year - 1:
        warnings.append(
            f"基本面/文本面板仅到 {panel['years'][1]} 年报（{panel.get('stocks', '?')} 家），2024–2025 年报尚未重建；"
            "相关因子最新有效信号受影响。"
        )
    if factors.get("last_fundamental_date"):
        warnings.append(
            f"含基本面/文本因子的最新有效截面为 {factors['last_fundamental_date']}；之后只有量价因子可用。"
        )
    if prices.get("end") and prices["end"] < datetime.now().strftime("%Y-%m-%d"):
        warnings.append(
            f"本地日线缓存截至 {prices['end']}（RQAlpha bundle 截止日）；实时行情与市场状态另由腾讯行情补足，"
            "因子/回测仍基于截止日数据。"
        )
    warnings.append("股票池为当前沪深300成分（2026-12快照），回溯存在幸存者偏差。")
    warnings.append("回测为自研向量化引擎（未接 RQAlpha 撮合）；未模拟跌停卖不出、冲击成本与容量约束。")
    return {
        "generated_at": now,
        "app_version": config.APP_VERSION,
        "universe": universe,
        "prices": prices,
        "index": index,
        "index_full": index_full,
        "index_tr": index_tr,
        "panel": panel,
        "factor_panel": factors,
        "warnings": warnings,
    }


def _git_commit() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=str(PROJECT_ROOT),
            capture_output=True, text=True, timeout=5,
        )
        return out.stdout.strip() if out.returncode == 0 else ""
    except Exception:
        return ""


def append_experiment(record: dict) -> dict:
    """Append one snapshot to results/experiment_log.jsonl."""
    config.REGISTRY_PATH.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "app_version": config.APP_VERSION,
        "git_commit": _git_commit(),
        **record,
    }
    with open(config.REGISTRY_PATH, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
    return entry


def load_experiments(limit: int | None = None) -> list[dict]:
    path = config.REGISTRY_PATH
    if not path.exists():
        return []
    rows = []
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    except Exception:
        return []
    if limit:
        return rows[-limit:]
    return rows
