"""Build the local research caches.

Usage:
    .venv/Scripts/python.exe scripts/build_cache.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fintext_quant.data_store import build_all  # noqa: E402


if __name__ == "__main__":
    summary = build_all()
    print("Cache built:")
    for k, v in summary.items():
        print(f"  {k}: {v}")
