"""Governance tests: configs, audit table hard gate, registry, OOS gate, launch gate."""
from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from fintext_quant import audit, backtest, registry, rules
from fintext_quant.audit import AuditTableError

ROOT = Path(__file__).resolve().parents[1]


def test_configs_are_versioned_and_schema_validated(tmp_path):
    mr = rules.load_market_rules()
    pol = rules.load_research_policy()
    hyps = rules.load_hypotheses()
    assert mr["rules_version"] == "cn-a-share-research-1.0.1"
    assert pol["policy_version"] == "research-policy-1.0.1"
    assert mr["config_hash"].startswith("sha256:") and pol["config_hash"].startswith("sha256:")
    assert mr["review"]["status"] == "PENDING_HUMAN_REVIEW"
    assert mr["market"]["tick_size_rules"]["stock_cny"] == 0.01
    assert pol["sample_windows"]["default_backtest_end"] == "2023-12-31"
    assert mr["costs"]["one_way_cost_bps"] == 10.0
    assert mr["costs"]["stamp_duty_bps_sell"] == 5.0
    assert pol["oos_gate"]["locked_after"] == "2024-12-31"
    ids = [h["id"] for h in hyps["hypotheses"]]
    assert "EXPLORATORY" in ids and "H-2027-01-OVERFIT" in ids

    bad = tmp_path / "bad_market_rules.json"
    bad.write_text(json.dumps({"schema_version": "1.0.0"}), encoding="utf-8")
    with pytest.raises(rules.ConfigValidationError):
        rules.load_market_rules(bad)


def test_backtest_audit_table_complete_and_required_fields_fail_closed():
    res = backtest.run_backtest("multifactor", top_n=30, start="2023-01-31", end="2023-10-31")
    a = res.audit
    assert a["alignment"]["lookahead_checks_passed"] is True
    assert a["governance"]["launch_status"] == "RESEARCH_ONLY_NOT_APPROVED_FOR_LIVE"
    assert a["governance"]["human_approval_required"] is True
    assert a["sample_design"]["sample_stage"] == "in_sample_preregistered_draft"
    assert a["sample_design"]["realized_end"] <= "2023-12-31"
    assert a["identity"]["data_version"].startswith("sha256:")
    assert a["identity"]["rules_config_hash"].startswith("sha256:")
    assert "PENDING_HUMAN_REVIEW" in a["governance"]["core_logic_review_status"]
    assert a["costs_execution"]["capacity_estimate"]["method"].startswith("indicative only")
    assert "multiple_testing" in a["sample_design"]
    assert len(a["governance"]["limitations"]) >= 5
    audit.validate_audit_table(a)

    bad = copy.deepcopy(a)
    del bad["data"]["survivorship_handling"]
    with pytest.raises(AuditTableError):
        audit.validate_audit_table(bad)

    bad2 = copy.deepcopy(a)
    bad2["alignment"]["lookahead_checks_passed"] = False
    with pytest.raises(AuditTableError):
        audit.validate_audit_table(bad2)


def test_success_and_failure_trials_are_logged(tmp_path):
    res = backtest.run_backtest("multifactor", top_n=30, start="2023-01-31", end="2023-10-31")
    rows = registry.load_trials()
    assert len(rows) == 1
    rec = rows[0]
    assert rec["status"] == "completed"
    assert rec["trial_id"] == res.audit["identity"]["trial_id"]
    for key in ("params", "data_version", "git_commit", "result", "rules_version", "policy_version", "hypothesis_id", "rules_config_hash", "policy_config_hash"):
        assert key in rec
    assert rec["data_version"].startswith("sha256:")
    assert rec["result"]["monthly_sr_period"] is not None
    assert rec["failure_reason"] is None

    with pytest.raises(KeyError):
        backtest.run_backtest("no_such_preset", start="2023-01-31", end="2023-10-31")
    rows = registry.load_trials()
    assert len(rows) == 2
    failed = rows[-1]
    assert failed["status"] == "failed"
    assert "KeyError" in failed["failure_reason"]
    assert failed["result"] == {}
    # failure record still carries params / data version for audit
    assert failed["params"]["preset"] == "no_such_preset"
    assert failed["data_version"].startswith("sha256:")


def test_oos_gate_blocks_unauthorized_and_logs_authorized():
    with pytest.raises(registry.OOSAccessError):
        registry.resolve_sample_stage("2019-01-31", "2026-09-30")
    with pytest.raises(registry.OOSAccessError):
        # realized holding window crosses locked_after even though requested end == locked_after
        registry.resolve_sample_stage("2019-01-31", "2024-12-31", realized_start="2019-02-01", realized_end="2025-02-05")
    log_path = Path(os.environ["FINTEXT_OOS_ACCESS_LOG"])
    assert not log_path.exists()

    info = registry.resolve_sample_stage(
        "2019-01-31", "2026-09-30", authorize_oos=True, access_context={"test": "unit"},
        realized_start="2019-02-01", realized_end="2026-10-09",
    )
    assert info["requires_authorization"] is True
    assert info["authorized"] is True
    assert info["authorization_method"] == "explicit_argument"
    assert info["stage"] == "mixed_legacy_plus_quasi_oos"
    lines = log_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    entry = json.loads(lines[0])
    assert entry["start"] == "2019-01-31" and entry["end"] == "2026-09-30"
    assert entry["realized_end"] == "2026-10-09"
    assert entry["context"] == {"test": "unit"}

    legacy = registry.resolve_sample_stage("2019-01-31", "2023-12-31", realized_start="2019-02-01", realized_end="2024-02-01")
    assert legacy["requires_authorization"] is False
    assert legacy["authorized"] is False
    assert legacy["stage"] == "legacy_observed_2024_contaminated"
    assert len(log_path.read_text(encoding="utf-8").splitlines()) == 1


def test_oos_env_token_unlock(monkeypatch):
    monkeypatch.setenv("FINTEXT_OOS_UNLOCK", "1")
    info = registry.resolve_sample_stage("2025-01-31", "2025-12-31")
    assert info["authorized"] is True
    assert info["authorization_method"] == "env_token"
    assert info["stage"] == "quasi_oos_observed_2025_2026"


def test_search_budget_and_hypothesis_window():
    with pytest.raises(registry.GovernanceError):
        registry.check_hypothesis_window("H-2027-01-OVERFIT", "2019-01-31", "2024-12-31")
    registry.check_hypothesis_window("H-2027-01-OVERFIT", "2019-01-31", "2023-12-31")
    with pytest.raises(registry.GovernanceError):
        registry.check_search_budget("UNKNOWN-HYPOTHESIS")
    registry.check_search_budget("EXPLORATORY")  # exempt, no error

    for i in range(20):
        registry.record_trial({
            "hypothesis_id": "H-2027-01-OVERFIT",
            "purpose": "unit-test-budget",
            "source": "test",
            "stage": "in_sample_preregistered_draft",
            "params": {"i": i},
            "result": {"sharpe": 0.1},
            "status": "completed",
            "failure_reason": None,
        })
    with pytest.raises(registry.SearchBudgetExceeded):
        registry.check_search_budget("H-2027-01-OVERFIT")


def test_human_launch_gate_defaults_to_research_only(monkeypatch):
    st = registry.launch_status("multifactor")
    assert st["approved"] is False
    assert st["launch_status"] == "RESEARCH_ONLY_NOT_APPROVED_FOR_LIVE"
    assert st["human_approval_required"] is True
    assert st["all_required_gates_passed"] is False
    assert st["market_rules_review_status"] == "PENDING_HUMAN_REVIEW"
    registry.record_human_approval({
        "reviewer": "test-reviewer",
        "reviewed_at": "2027-01-01",
        "scope": "multifactor",
        "decision": "approved_live",
        "evidence_refs": ["unit-test"],
        "notes": "unit test only",
    })
    st2 = registry.launch_status("multifactor")
    assert st2["approved"] is True  # strategy-scope approval present
    assert st2["all_required_gates_passed"] is False  # required scopes + config reviews still missing
    assert st2["launch_status"] == "RESEARCH_ONLY_NOT_APPROVED_FOR_LIVE"
    assert "risk_parameters" in st2["missing_required_scopes"]
    assert registry.launch_status("illiquidity")["approved"] is False
    registry.record_human_approval({
        "reviewer": "test-reviewer",
        "reviewed_at": "2027-01-01",
        "scope": ["strategy_launch", "risk_parameters", "core_computation_logic", "config_changes"],
        "decision": "approved_live",
        "evidence_refs": ["unit-test-scopes"],
        "notes": "unit test only",
    })
    st2b = registry.launch_status("multifactor")
    assert st2b["missing_required_scopes"] == []
    assert st2b["all_required_gates_passed"] is False  # still pending config reviews
    orig_mr, orig_pol = rules.load_market_rules, rules.load_research_policy
    monkeypatch.setattr(rules, "load_market_rules", lambda *a, **k: {**orig_mr(), "review": {"status": "HUMAN_REVIEWED"}})
    monkeypatch.setattr(rules, "load_research_policy", lambda *a, **k: {**orig_pol(), "review": {"status": "HUMAN_REVIEWED"}})
    st3 = registry.launch_status("multifactor")
    assert st3["all_required_gates_passed"] is True
    assert st3["launch_status"] == "APPROVED_FOR_LIVE_BY_HUMAN"


def test_trial_record_validation_rejects_missing_fields():
    with pytest.raises(registry.TrialRecordError):
        registry.validate_trial_record({"status": "completed", "result": {"a": 1}})
    with pytest.raises(registry.TrialRecordError):
        registry.record_trial({
            "hypothesis_id": "EXPLORATORY", "purpose": "t", "source": "test",
            "stage": "in_sample_preregistered_draft", "params": {}, "result": {},
            "status": "completed", "failure_reason": None,
        })


def test_security_check_script_passes():
    out = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "security_check.py")],
        cwd=str(ROOT), capture_output=True, text=True, check=False,
    )
    assert out.returncode == 0, out.stdout + out.stderr
    assert "SECURITY CHECK PASSED" in out.stdout


def test_config_hash_changes_when_file_changes(tmp_path):
    src = json.loads((ROOT / "config" / "market_rules.json").read_text(encoding="utf-8"))
    tmp_cfg = tmp_path / "market_rules_copy.json"
    tmp_cfg.write_text(json.dumps(src, ensure_ascii=False), encoding="utf-8")
    h1 = rules.load_market_rules(tmp_cfg)["config_hash"]
    src["description"] = src["description"] + " (changed for hash test)"
    tmp_cfg.write_text(json.dumps(src, ensure_ascii=False), encoding="utf-8")
    h2 = rules.load_market_rules(tmp_cfg)["config_hash"]
    assert h1 != h2
    assert rules.load_market_rules()["config_hash"].startswith("sha256:")


def test_backtest_2019_2024_is_blocked_because_holding_crosses_lock():
    # Requested end == locked_after, but the final holding period ends 2025-02-05 (quasi-OOS).
    with pytest.raises(registry.OOSAccessError):
        backtest.run_backtest("multifactor", start="2019-01-31", end="2024-12-31")
    rows = registry.load_trials()
    assert rows[-1]["status"] == "blocked"
    assert "OOSAccessError" in rows[-1]["failure_reason"]
    assert rows[-1]["stage"] == "unresolved"


def test_daily_round_budget_caps_exploratory_runs():
    path = Path(os.environ["FINTEXT_TRIAL_REGISTRY"])
    path.parent.mkdir(parents=True, exist_ok=True)
    ts = registry._now()
    with open(path, "w", encoding="utf-8") as fh:
        for i in range(60):
            fh.write(json.dumps({
                "trial_id": f"x{i}", "timestamp": ts, "status": "completed",
                "hypothesis_id": "EXPLORATORY", "params": {"i": i},
            }) + "\n")
    with pytest.raises(registry.SearchBudgetExceeded):
        registry.check_search_budget("EXPLORATORY")


def test_backtest_2019_2024_authorized_logs_realized_window():
    res = backtest.run_backtest("multifactor", start="2019-01-31", end="2024-12-31", authorize_oos=True)
    sd = res.audit["sample_design"]
    assert sd["oos_authorized"] is True
    assert sd["realized_end"] > "2024-12-31"
    assert sd["sample_stage"] == "mixed_legacy_plus_quasi_oos"
    log_path = Path(os.environ["FINTEXT_OOS_ACCESS_LOG"])
    entry = json.loads(log_path.read_text(encoding="utf-8").splitlines()[-1])
    assert entry["realized_end"] == sd["realized_end"]
    assert entry["authorization_method"] == "explicit_argument"


def test_skill_subprocess_env_strips_credentials(monkeypatch):
    from fintext_quant import adversarial
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "should-not-leak")
    monkeypatch.setenv("OPENAI_API_KEY", "should-not-leak")
    monkeypatch.setenv("SAFE_VAR", "ok")
    env = adversarial.sanitized_skill_env()
    assert "ANTHROPIC_AUTH_TOKEN" not in env
    assert "OPENAI_API_KEY" not in env
    assert env.get("SAFE_VAR") == "ok"
    assert env.get("PYTHONIOENCODING") == "utf-8"
