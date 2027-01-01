"""Append-only trial registry, OOS access gate, versioning and human launch gate.

Hard gates implemented here (v0.4):
- G2: every backtest trial is appended to results/trial_registry.jsonl with
  params, data version, code commit, result and failure reason (fail-closed;
  malformed records raise ``TrialRecordError``).
- G3: backtests whose end date is after ``policy.oos_gate.locked_after`` require
  explicit authorization (``authorize_oos=True`` or env token) and every
  authorized access is appended to the OOS access log.
- G6: launch status is ``RESEARCH_ONLY_NOT_APPROVED_FOR_LIVE`` unless a human
  approval record exists in results/human_approvals.jsonl with the required
  fields; the code never writes approvals by itself.

Evidence: config/research_policy.json, config/hypotheses.json.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import uuid
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd

from . import config, rules

TRIAL_REQUIRED_FIELDS = (
    "trial_id", "timestamp", "app_version", "git_commit", "git_dirty",
    "data_version", "rules_version", "policy_version", "rules_config_hash",
    "policy_config_hash", "hypothesis_id", "purpose", "stage", "params",
    "result", "status", "failure_reason", "oos_authorized", "source",
)
VALID_TRIAL_STATUS = {"completed", "failed", "blocked"}

APPROVAL_REQUIRED_FIELDS = ("reviewer", "reviewed_at", "scope", "decision", "evidence_refs", "notes")


class GovernanceError(RuntimeError):
    """Base error for governance hard gates."""


class TrialRecordError(GovernanceError):
    """Raised when a trial record fails validation."""


class OOSAccessError(PermissionError):
    """Raised when a backtest tries to read the locked quasi-OOS window without authorization."""


class SearchBudgetExceeded(GovernanceError):
    """Raised when a registered hypothesis exceeds its pre-declared trial budget."""


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _env_path(env_var: str, default: Path) -> Path:
    return Path(os.environ.get(env_var, str(default)))


def trial_registry_path() -> Path:
    return _env_path("FINTEXT_TRIAL_REGISTRY", config.TRIAL_REGISTRY_PATH)


def _policy_relative_path(key_path: tuple[str, str], env_var: str) -> Path:
    env = os.environ.get(env_var)
    if env:
        return Path(env)
    policy = rules.load_research_policy()
    rel = Path(policy[key_path[0]][key_path[1]])
    return rel if rel.is_absolute() else config.PROJECT_ROOT / rel


def oos_access_log_path() -> Path:
    return _policy_relative_path(("oos_gate", "log_path"), "FINTEXT_OOS_ACCESS_LOG")


def human_approvals_path() -> Path:
    return _policy_relative_path(("launch_gate", "approval_record_path"), "FINTEXT_HUMAN_APPROVALS")


def new_trial_id() -> str:
    return uuid.uuid4().hex[:16]


# ---------------------------------------------------------------------------
# Code / data versioning
# ---------------------------------------------------------------------------
@lru_cache(maxsize=1)
def code_version() -> dict:
    """Git commit and dirty flag captured once per process."""
    commit = ""
    dirty: bool | None = None
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=str(config.PROJECT_ROOT),
            capture_output=True, text=True, timeout=5, check=False,
        )
        if out.returncode == 0:
            commit = out.stdout.strip()
        st = subprocess.run(
            ["git", "status", "--porcelain"], cwd=str(config.PROJECT_ROOT),
            capture_output=True, text=True, timeout=5, check=False,
        )
        if st.returncode == 0:
            dirty = bool(st.stdout.strip())
    except Exception:  # noqa: BLE001 - version metadata must not crash research code
        pass
    return {"git_commit": commit, "git_dirty": dirty, "app_version": config.APP_VERSION}


@lru_cache(maxsize=32)
def _file_digest(path_str: str, mtime_ns: int, size: int) -> str:  # noqa: ARG001
    h = hashlib.sha256()
    with open(path_str, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _data_version() -> dict:
    files = {
        "factor_panel": config.FACTOR_PANEL_PATH,
        "prices": config.PRICES_PATH,
        "index_tr": config.INDEX_TR_PATH,
        "universe": config.UNIVERSE_PATH,
        "panel": config.PANEL_PATH,
    }
    detail: dict[str, Any] = {}
    parts: list[str] = []
    for key, path in files.items():
        if not path.exists():
            detail[key] = {"exists": False}
            parts.append(f"{key}:missing")
            continue
        st = path.stat()
        digest = _file_digest(str(path), st.st_mtime_ns, st.st_size)
        detail[key] = {
            "exists": True,
            "sha256_16": digest[:16],
            "size_bytes": int(st.st_size),
            "mtime_ns": int(st.st_mtime_ns),
        }
        parts.append(f"{key}:{digest[:16]}")
    combined = hashlib.sha256("|".join(parts).encode("ascii")).hexdigest()[:16]
    return {"combined": f"sha256:{combined}", "files": detail}


@lru_cache(maxsize=1)
def data_version() -> dict:
    """Content hashes of all data caches that feed the backtest (cached per process)."""
    return _data_version()


# ---------------------------------------------------------------------------
# Sample-stage classification and OOS gate
# ---------------------------------------------------------------------------
def _classify_stage(start: pd.Timestamp, end: pd.Timestamp, windows: dict) -> str:
    if end <= pd.Timestamp(windows["preregistered_draft_in_sample"][1]):
        return "in_sample_preregistered_draft"
    if end <= pd.Timestamp(windows["legacy_research_end"]):
        return "legacy_observed_2024_contaminated"
    if start < pd.Timestamp(windows["quasi_oos_start"]):
        return "mixed_legacy_plus_quasi_oos"
    if end < pd.Timestamp(windows["clean_holdout_start"]):
        return "quasi_oos_observed_2025_2026"
    return "clean_holdout_or_beyond"


def resolve_sample_stage(start: str, end: str, authorize_oos: bool = False,
                         access_context: dict | None = None,
                         realized_start: str | None = None,
                         realized_end: str | None = None) -> dict:
    """Classify the sample window and enforce the OOS gate.

    Classification and the gate use the **realized** holding window when given
    (first execution date .. last holding-end date), not just the requested
    signal-date window: a signal on 2024-12-31 holds into 2025-02 and therefore
    reads quasi-OOS prices. Requires authorization if either the requested end
    or the realized end is after ``locked_after``; every authorized access is
    appended to the OOS access log.
    """
    policy = rules.load_research_policy()
    windows = policy["sample_windows"]
    gate = policy["oos_gate"]
    start_ts, end_ts = pd.Timestamp(start), pd.Timestamp(end)
    if end_ts < start_ts:
        raise GovernanceError(f"invalid sample window: start {start} > end {end}")
    eff_start = pd.Timestamp(realized_start) if realized_start is not None else start_ts
    eff_end = pd.Timestamp(realized_end) if realized_end is not None else end_ts
    if eff_end < eff_start:
        raise GovernanceError(f"invalid realized window: {eff_start} > {eff_end}")
    stage = _classify_stage(eff_start, eff_end, windows)
    locked = pd.Timestamp(gate["locked_after"])
    requires = bool(end_ts > locked or eff_end > locked)
    env_ok = os.environ.get(gate["unlock_env_var"], "") == gate["unlock_token"]
    authorized = bool(authorize_oos) or env_ok
    method = "explicit_argument" if authorize_oos else ("env_token" if env_ok else "none")

    contamination_warning = (
        "v0.3 research already viewed data through 2024-12-31 (and price_trend through 2026-09): "
        "no historical window is a pristine holdout; only data on/after "
        f"{windows['clean_holdout_start']} is a clean future holdout. "
        "Gate/classification use realized holding dates when available."
    )
    if requires and not authorized:
        raise OOSAccessError(
            f"OOS gate blocked requested {start}..{end} (realized {eff_start.date()}..{eff_end.date()}): "
            f"window reads data after locked_after={gate['locked_after']}. "
            f"Pass authorize_oos=True or set {gate['unlock_env_var']}={gate['unlock_token']} "
            "(authorized access is logged)."
        )
    if requires and authorized:
        record_oos_access({
            "stage": stage,
            "start": str(start_ts.date()),
            "end": str(end_ts.date()),
            "realized_start": str(eff_start.date()),
            "realized_end": str(eff_end.date()),
            "authorization_method": method,
            "context": access_context or {},
        })
    return {
        "stage": stage,
        "requires_authorization": requires,
        "authorized": authorized,
        "authorization_method": method,
        "policy_version": policy["policy_version"],
        "locked_after": gate["locked_after"],
        "requested_start": str(start_ts.date()),
        "requested_end": str(end_ts.date()),
        "realized_start": str(eff_start.date()),
        "realized_end": str(eff_end.date()),
        "contamination_warning": contamination_warning,
    }


def record_oos_access(record: dict) -> dict:
    path = oos_access_log_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    cv = code_version()
    entry = {
        "timestamp": _now(),
        "app_version": cv["app_version"],
        "git_commit": cv["git_commit"],
        "policy_version": rules.policy_version(),
        **record,
    }
    try:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
    except OSError as exc:
        raise GovernanceError(f"failed to append OOS access log {path}: {exc}") from exc
    return entry


# ---------------------------------------------------------------------------
# Trial registry
# ---------------------------------------------------------------------------
def validate_trial_record(record: dict) -> None:
    missing = [k for k in TRIAL_REQUIRED_FIELDS if k not in record]
    if missing:
        raise TrialRecordError(f"trial record missing required fields: {missing}")
    status = record.get("status")
    if status not in VALID_TRIAL_STATUS:
        raise TrialRecordError(f"invalid trial status: {status!r}")
    if not str(record.get("trial_id", "")).strip():
        raise TrialRecordError("trial_id must be non-empty")
    if status == "completed":
        if not isinstance(record.get("result"), dict) or not record["result"]:
            raise TrialRecordError("completed trial must carry a non-empty result dict")
        if record.get("failure_reason") not in (None, ""):
            raise TrialRecordError("completed trial must not carry a failure_reason")
    else:
        if not str(record.get("failure_reason") or "").strip():
            raise TrialRecordError(f"{status} trial must carry a non-empty failure_reason")
    if not isinstance(record.get("params"), dict):
        raise TrialRecordError("params must be a dict")
    for key in ("data_version", "rules_version", "policy_version", "hypothesis_id", "purpose", "stage", "source"):
        if not str(record.get(key) or "").strip():
            raise TrialRecordError(f"{key} must be a non-empty string")


def record_trial(record: dict, path: Path | None = None) -> dict:
    """Validate and append one trial record (append-only JSONL).

    ``hypothesis_id`` and ``status`` must be supplied explicitly by the caller
    (no silent defaulting to EXPLORATORY/completed).  Versions, hashes, code and
    data versions are attached from the runtime environment.
    """
    cv = code_version()
    dv = data_version()
    mr = rules.load_market_rules()
    pol = rules.load_research_policy()
    entry = {
        "trial_id": record.get("trial_id") or new_trial_id(),
        "timestamp": record.get("timestamp") or _now(),
        "app_version": cv["app_version"],
        "git_commit": cv["git_commit"],
        "git_dirty": cv["git_dirty"],
        "data_version": dv["combined"],
        "data_version_files": {k: v.get("sha256_16") for k, v in dv["files"].items()},
        "rules_version": mr["rules_version"],
        "policy_version": pol["policy_version"],
        "rules_config_hash": mr["config_hash"],
        "policy_config_hash": pol["config_hash"],
        "purpose": "exploration",
        "stage": "unspecified",
        "params": {},
        "result": {},
        "failure_reason": None,
        "oos_authorized": False,
        "source": "library",
    }
    entry.update(record)
    # Runtime provenance fields cannot be overridden by the caller.
    entry.update({
        "app_version": cv["app_version"], "git_commit": cv["git_commit"], "git_dirty": cv["git_dirty"],
        "data_version": dv["combined"],
        "data_version_files": {k: v.get("sha256_16") for k, v in dv["files"].items()},
        "rules_version": mr["rules_version"], "policy_version": pol["policy_version"],
        "rules_config_hash": mr["config_hash"], "policy_config_hash": pol["config_hash"],
    })
    validate_trial_record(entry)
    target = path or trial_registry_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(target, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
    except OSError as exc:
        raise GovernanceError(f"failed to append trial registry {target}: {exc}") from exc
    return entry


def load_trials(path: Path | None = None) -> list[dict]:
    target = path or trial_registry_path()
    if not target.exists():
        return []
    rows: list[dict] = []
    for i, line in enumerate(target.read_text(encoding="utf-8").splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            raise GovernanceError(f"corrupt trial registry line {i} in {target}: {exc}") from exc
        if not isinstance(obj, dict):
            raise GovernanceError(f"trial registry line {i} in {target} is not a JSON object")
        rows.append(obj)
    return rows


def trial_stats(path: Path | None = None) -> dict:
    rows = load_trials(path)
    by_status: dict[str, int] = {}
    by_hypothesis: dict[str, int] = {}
    for r in rows:
        st = str(r.get("status", "unknown"))
        by_status[st] = by_status.get(st, 0) + 1
        if st == "completed":
            hid = str(r.get("hypothesis_id", "EXPLORATORY"))
            by_hypothesis[hid] = by_hypothesis.get(hid, 0) + 1
    return {"total": len(rows), "by_status": by_status, "completed_by_hypothesis": by_hypothesis}


def check_search_budget(hypothesis_id: str) -> None:
    """Enforce the daily round cap and the per-hypothesis trial budget.

    EXPLORATORY runs are exempt from the per-hypothesis cap (they are not
    evidence) but still count toward the local-calendar-day round cap.
    """
    policy = rules.load_research_policy()
    today = datetime.now().strftime("%Y-%m-%d")
    rows = load_trials()
    today_count = sum(
        1 for r in rows
        if str(r.get("timestamp", "")).startswith(today) and r.get("status") in {"completed", "failed"}
    )
    round_cap = int(policy["search_budget"]["max_total_trials_per_round"])
    if today_count >= round_cap:
        raise SearchBudgetExceeded(
            f"daily round budget exceeded: {today_count}/{round_cap} completed/failed trials on {today}"
        )
    if hypothesis_id == "EXPLORATORY":
        return
    hyp = rules.get_hypothesis(hypothesis_id)
    if hyp is None:
        raise GovernanceError(f"unknown hypothesis_id {hypothesis_id!r}; register it in config/hypotheses.json first")
    if not hyp.get("active", True):
        raise GovernanceError(f"hypothesis {hypothesis_id} is not active")
    max_trials = hyp.get("max_trials") or policy["search_budget"]["max_trials_per_registered_hypothesis"]
    used = sum(
        1 for r in rows
        if r.get("hypothesis_id") == hypothesis_id and r.get("status") in {"completed", "failed"}
    )
    if used >= int(max_trials):
        raise SearchBudgetExceeded(
            f"hypothesis {hypothesis_id} already used {used}/{max_trials} trials; "
            "amend the hypothesis with a logged change_log entry before running more"
        )


def check_hypothesis_window(hypothesis_id: str, start: str, end: str) -> None:
    if hypothesis_id == "EXPLORATORY":
        return
    hyp = rules.get_hypothesis(hypothesis_id)
    if hyp is None:
        raise GovernanceError(f"unknown hypothesis_id {hypothesis_id!r}")
    hs, he = hyp.get("sample_start"), hyp.get("sample_end")
    if hs and pd.Timestamp(start) < pd.Timestamp(hs):
        raise GovernanceError(f"window start {start} is before hypothesis {hypothesis_id} sample_start {hs}")
    if he and pd.Timestamp(end) > pd.Timestamp(he):
        raise GovernanceError(f"window end {end} is after hypothesis {hypothesis_id} sample_end {he}")


# ---------------------------------------------------------------------------
# Prior-trial Sharpe estimates for Deflated Sharpe Ratio
# ---------------------------------------------------------------------------
def legacy_trial_estimates() -> list[dict]:
    """Distinct preset trials from the v0.3 monthly experiment log (latest snapshot).

    The log stores annualised Sharpe (from daily returns); monthly per-period
    Sharpe is approximated as sharpe / sqrt(12).  Only used for DSR trial-count
    and cross-trial variance with an explicit approximation note.
    """
    path = config.REGISTRY_PATH
    if not path.exists():
        return []
    last: dict | None = None
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and isinstance(obj.get("strategies"), dict):
            last = obj
    if not last:
        return []
    out: list[dict] = []
    for preset, row in last.get("strategies", {}).items():
        if not isinstance(row, dict) or "sharpe" not in row or row.get("sharpe") is None:
            continue
        try:
            sr = float(row["sharpe"]) / (12.0 ** 0.5)
        except (TypeError, ValueError):
            continue
        if pd.notna(sr):
            out.append({
                "preset": preset,
                "monthly_sr_period": sr,
                "source": "legacy_experiment_log",
                "timestamp": last.get("timestamp"),
                "git_commit": last.get("git_commit"),
            })
    return out


def trial_config_key(params: dict, data_version_str: str | None = None) -> tuple:
    """Canonical config key for deduplicating repeated identical backtest runs."""
    dv = data_version_str if data_version_str is not None else data_version()["combined"]
    weights_sig = json.dumps(params.get("weights"), sort_keys=True, ensure_ascii=False, default=str)
    return (
        params.get("preset"), params.get("top_n"), params.get("start"), params.get("end"),
        params.get("cost_bps"), params.get("stamp_bps"), params.get("min_amount"),
        params.get("missing"), weights_sig, dv,
    )


def prior_trial_sharpes(preset_label: str | None = None, exclude_params: dict | None = None) -> list[dict]:
    """Unique completed registry-trial monthly Sharpe estimates for DSR.

    Trial pool = trial registry completed runs, deduplicated by canonical config
    key (preset/top_n/window/cost/stamp/min_amount/missing/data version) so
    repeated identical runs do not inflate N.  ``exclude_params`` skips a prior
    run identical to the current configuration (the current trial is added once
    by the caller).  The pre-v0.4 monthly experiment log is NOT mixed into this
    pool (avoids double counting); it is exposed separately via
    ``legacy_trial_estimates`` for reporting only.  ``preset_label`` is accepted
    for API symmetry.
    """
    exclude_key = trial_config_key(exclude_params) if exclude_params is not None else None
    order: list[tuple] = []
    latest: dict[tuple, dict] = {}
    for r in load_trials():
        if r.get("status") != "completed":
            continue
        res = r.get("result") or {}
        sr = res.get("monthly_sr_period")
        if sr is None or not pd.notna(sr):
            continue
        r_params = r.get("params") or {}
        key = trial_config_key(r_params, r.get("data_version"))
        if key == exclude_key:
            continue
        if key not in latest:
            order.append(key)
        latest[key] = {
            "preset": r_params.get("preset"),
            "monthly_sr_period": float(sr),
            "source": "trial_registry",
            "trial_id": r.get("trial_id"),
            "timestamp": r.get("timestamp"),
        }
    return [latest[k] for k in order]


# ---------------------------------------------------------------------------
# Human launch gate
# ---------------------------------------------------------------------------
def load_human_approvals() -> list[dict]:
    path = human_approvals_path()
    if not path.exists():
        return []
    rows: list[dict] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            rows.append(obj)
    return rows


def _valid_approval(rec: dict) -> bool:
    if any(not rec.get(k) for k in APPROVAL_REQUIRED_FIELDS):
        return False
    return rec.get("decision") in {"approved_live", "approved_research_use"}


def launch_status(strategy_id: str | None = None) -> dict:
    """Return launch-gate status.

    Live status requires BOTH a valid human approval record for the strategy
    scope AND ``review.status == HUMAN_REVIEWED`` on both the market rules and
    research policy (G6: core computation logic / risk parameters / config).
    """
    policy = rules.load_research_policy()
    mr = rules.load_market_rules()
    approvals = [a for a in load_human_approvals() if _valid_approval(a)]

    def _scopes(records: list[dict]) -> set[str]:
        covered: set[str] = set()
        for rec in records:
            scope = rec.get("scope")
            if isinstance(scope, str):
                covered.add(scope)
            elif isinstance(scope, list):
                covered.update(str(s) for s in scope)
        return covered

    live_scopes = _scopes([a for a in approvals if a.get("decision") == "approved_live"])
    all_scopes = _scopes(approvals)
    strategy_approved = bool(
        strategy_id and policy["launch_gate"]["requires_human_approval"]
        and (strategy_id in live_scopes or "all" in live_scopes)
    )
    required_scopes = list(policy["launch_gate"].get("required_scopes", []))
    missing_required_scopes = [s for s in required_scopes if s not in all_scopes and "all" not in all_scopes]
    rules_reviewed = (mr.get("review") or {}).get("status") == "HUMAN_REVIEWED"
    policy_reviewed = (policy.get("review") or {}).get("status") == "HUMAN_REVIEWED"
    all_gates = bool(strategy_approved and not missing_required_scopes and rules_reviewed and policy_reviewed)
    status = "APPROVED_FOR_LIVE_BY_HUMAN" if all_gates else policy["launch_gate"]["default_status"]
    return {
        "launch_status": status,
        "human_approval_required": bool(policy["launch_gate"]["requires_human_approval"]),
        "approved": bool(strategy_approved),
        "all_required_gates_passed": all_gates,
        "strategy_approved": bool(strategy_approved),
        "market_rules_review_status": (mr.get("review") or {}).get("status", "UNKNOWN"),
        "research_policy_review_status": (policy.get("review") or {}).get("status", "UNKNOWN"),
        "required_scopes": required_scopes,
        "missing_required_scopes": missing_required_scopes,
        "valid_approval_records": len(approvals),
        "policy_version": policy["policy_version"],
        "note": (
            "Code never self-approves launch; live status requires a human approval record for the strategy, "
            "human approvals covering every required_scope, and HUMAN_REVIEWED status on market rules and research policy."
        ),
    }


def record_human_approval(record: dict, path: Path | None = None) -> dict:
    """Append a human approval record. Intended to be called by a human, not the assistant."""
    missing = [k for k in APPROVAL_REQUIRED_FIELDS if not record.get(k)]
    if missing:
        raise GovernanceError(f"human approval record missing required fields: {missing}")
    target = path or human_approvals_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    entry = {"recorded_at": _now(), **record}
    with open(target, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
        fh.flush()
        os.fsync(fh.fileno())
    return entry
