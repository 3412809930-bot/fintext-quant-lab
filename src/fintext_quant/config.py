"""Project-wide paths and constants."""
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
CACHE_DIR = DATA_DIR / "cache"
CONFIG_DIR = PROJECT_ROOT / "config"
DICT_DIR = CONFIG_DIR / "dictionaries"
PAPER_DIR = DATA_DIR / "paper"

BUNDLE_DIR = Path.home() / ".rqalpha" / "bundle"

UNIVERSE_PATH = CONFIG_DIR / "universe_csi300.csv"
PRICES_PATH = CACHE_DIR / "prices_csi300.parquet"
INDEX_PATH = CACHE_DIR / "index_000300.parquet"
# Full-history price index (2005–) and CSI 300 total-return index (H00300)
INDEX_PRICE_FULL_PATH = CACHE_DIR / "index_000300_full.parquet"
INDEX_TR_PATH = CACHE_DIR / "index_000300_tr.parquet"
PANEL_PATH = CACHE_DIR / "panel_csi300.parquet"
FACTOR_PANEL_PATH = CACHE_DIR / "factor_monthly.parquet"
ANALYSIS_CACHE = CACHE_DIR / "factor_analysis.pkl"
WATCHLIST_PATH = DATA_DIR / "watchlist.json"
REGISTRY_PATH = PROJECT_ROOT / "results" / "experiment_log.jsonl"

PAPER_DB = PAPER_DIR / "paper_trading.sqlite"

INDEX_SYMBOL = "000300.XSHG"
INDEX_TR_SYMBOL = "H00300.INDX"
UNIVERSE_NAME = "沪深300"
UNIVERSE_SYMBOL = "000300"
APP_VERSION = "0.3.0"

PRICE_START = "2017-01-01"
PRICE_END = "2026-11-30"
PRICE_START_FULL = "2005-01-01"
FACTOR_START = "2019-01-31"
FACTOR_END = "2024-12-31"

# Assumption (not observed): approximate China risk-free rate used only for Sharpe.
RISK_FREE_RATE = 0.015

import os

# Research panel (AI/ESG/fundamentals) is NOT redistributed with this repo.
# Put your own copy at data/raw/ or point FINTEXT_PANEL_SOURCE to it.
PANEL_SOURCE = Path(
    os.environ.get(
        "FINTEXT_PANEL_SOURCE",
        str(DATA_DIR / "raw" / "analysis_panel_main9_verified_with_green_2015_2023.csv"),
    )
)

# Demo-only assumptions
DEFAULT_CAPITAL = 1_000_000.0
TRADING_DAYS = 252


def ensure_dirs() -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    PAPER_DIR.mkdir(parents=True, exist_ok=True)
