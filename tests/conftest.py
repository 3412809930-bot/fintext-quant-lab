"""Redirect governance logs to per-test temp files and keep OOS locked by default."""
from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _isolate_governance_files(tmp_path, monkeypatch):
    monkeypatch.setenv("FINTEXT_TRIAL_REGISTRY", str(tmp_path / "trial_registry.jsonl"))
    monkeypatch.setenv("FINTEXT_OOS_ACCESS_LOG", str(tmp_path / "oos_access_log.jsonl"))
    monkeypatch.setenv("FINTEXT_HUMAN_APPROVALS", str(tmp_path / "human_approvals.jsonl"))
    monkeypatch.delenv("FINTEXT_OOS_UNLOCK", raising=False)
