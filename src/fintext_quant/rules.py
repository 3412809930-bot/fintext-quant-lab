"""Versioned governance configuration loaders (market rules, research policy, hypotheses).

Every config is validated against a JSON Schema before use.  Missing or invalid
config raises ``ConfigValidationError`` (fail-closed: the backtester must not
silently fall back to hardcoded guesses).  Loaded dicts carry a canonical
``config_hash`` (sha256 of canonical JSON) so audit/trial records can identify
the exact rules/policy content; cache keys include file mtime and size so a
changed file is reloaded automatically.

Evidence:
- config/market_rules.json + market_rules.schema.json
- config/research_policy.json + research_policy.schema.json
- config/hypotheses.json + hypotheses.schema.json
"""
from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from . import config


class ConfigValidationError(RuntimeError):
    """Raised when a versioned governance config is missing or fails its schema."""


def _resolve(path: str | Path | None, default: Path) -> Path:
    p = Path(path) if path is not None else default
    return p.resolve()


def _load_json(path: Path) -> Any:
    if not path.exists():
        raise ConfigValidationError(f"config file not found: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigValidationError(f"config file is not valid JSON: {path}: {exc}") from exc


def _validate(instance: Any, schema_path: Path, label: str) -> None:
    schema = _load_json(schema_path)
    validator = Draft202012Validator(schema)
    errors = sorted(validator.iter_errors(instance), key=lambda e: list(e.absolute_path))
    if errors:
        detail = "; ".join(
            f"{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}" for e in errors[:8]
        )
        raise ConfigValidationError(f"{label} failed schema validation: {detail}")


def _config_hash(raw: dict) -> str:
    canonical = json.dumps(raw, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return "sha256:" + hashlib.sha256(canonical).hexdigest()[:16]


def _with_hash(raw: dict) -> dict:
    out = dict(raw)
    out["config_hash"] = _config_hash(raw)
    return out


def _stat_key(path: Path) -> tuple[str, int, int]:
    if not path.exists():
        raise ConfigValidationError(f"config file not found: {path}")
    st = path.stat()
    return str(path), int(st.st_mtime_ns), int(st.st_size)


def _market_rules_extra(raw: dict) -> None:
    exe = raw["execution"]
    if exe["default_top_n"] not in exe["allowed_top_n"]:
        raise ConfigValidationError("market_rules: default_top_n must be in allowed_top_n")
    if exe["missing_factor_policy"] not in exe["missing_factor_policies"]:
        raise ConfigValidationError("market_rules: default missing_factor_policy not in allowed list")
    if raw["costs"]["stamp_duty_schedule_applied"]:
        raise ConfigValidationError(
            "market_rules: stamp_duty_schedule_applied=true is not yet supported by the cost engine; "
            "apply the schedule only together with a cost-engine version bump and re-baselining"
        )


def _policy_extra(raw: dict) -> None:
    w = raw["sample_windows"]
    dates = [w["data_start"], w["legacy_research_end"], w["quasi_oos_start"], w["quasi_oos_end"], w["clean_holdout_start"]]
    if dates != sorted(dates) or len(set(dates)) != len(dates):
        raise ConfigValidationError(f"research_policy: sample window dates must be strictly increasing: {dates}")
    if w["legacy_research_end"] != raw["oos_gate"]["locked_after"]:
        raise ConfigValidationError("research_policy: oos_gate.locked_after must equal legacy_research_end")
    if not (w["data_start"] <= w["default_backtest_start"] <= w["default_backtest_end"] <= w["legacy_research_end"]):
        raise ConfigValidationError("research_policy: default backtest window must lie inside the legacy research window")


def _hypotheses_extra(raw: dict) -> None:
    ids = [h["id"] for h in raw["hypotheses"]]
    if len(ids) != len(set(ids)):
        raise ConfigValidationError("hypotheses: duplicate ids")
    if "EXPLORATORY" not in ids:
        raise ConfigValidationError("hypotheses: EXPLORATORY placeholder entry is required")
    for h in raw["hypotheses"]:
        if h["id"] != "EXPLORATORY" and h["status"] != "exploratory":
            if not h.get("sample_start") or not h.get("sample_end"):
                raise ConfigValidationError(f"hypotheses: {h['id']} must declare sample_start and sample_end")
            if h["sample_start"] > h["sample_end"]:
                raise ConfigValidationError(f"hypotheses: {h['id']} has sample_start > sample_end")


@lru_cache(maxsize=8)
def _load_cached(path_str: str, mtime_ns: int, size: int, kind: str) -> dict:  # noqa: ARG001
    path = Path(path_str)
    raw = _load_json(path)
    if kind == "market_rules":
        _validate(raw, config.MARKET_RULES_SCHEMA_PATH, "market_rules")
        _market_rules_extra(raw)
    elif kind == "research_policy":
        _validate(raw, config.RESEARCH_POLICY_SCHEMA_PATH, "research_policy")
        _policy_extra(raw)
    elif kind == "hypotheses":
        _validate(raw, config.HYPOTHESES_SCHEMA_PATH, "hypotheses")
        _hypotheses_extra(raw)
    else:  # pragma: no cover - internal misuse
        raise ConfigValidationError(f"unknown config kind: {kind}")
    return _with_hash(raw)


def _load(kind: str, path: str | Path | None, default: Path) -> dict:
    resolved = _resolve(path, default)
    path_str, mtime_ns, size = _stat_key(resolved)
    return _load_cached(path_str, mtime_ns, size, kind)


def load_market_rules(path: str | Path | None = None) -> dict:
    """Load and schema-validate config/market_rules.json (adds config_hash)."""
    return _load("market_rules", path, config.MARKET_RULES_PATH)


def load_research_policy(path: str | Path | None = None) -> dict:
    """Load and schema-validate config/research_policy.json (adds config_hash)."""
    return _load("research_policy", path, config.RESEARCH_POLICY_PATH)


def load_hypotheses(path: str | Path | None = None) -> dict:
    """Load and schema-validate config/hypotheses.json (adds config_hash)."""
    return _load("hypotheses", path, config.HYPOTHESES_PATH)


def get_hypothesis(hypothesis_id: str) -> dict | None:
    for h in load_hypotheses()["hypotheses"]:
        if h["id"] == hypothesis_id:
            return h
    return None


def market_rules_version() -> str:
    return str(load_market_rules()["rules_version"])


def policy_version() -> str:
    return str(load_research_policy()["policy_version"])


def clear_cache() -> None:
    """Clear cached configs (used by tests after writing temporary config files)."""
    _load_cached.cache_clear()
