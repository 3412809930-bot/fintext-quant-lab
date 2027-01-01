"""Static security / compliance gate (v0.4, rule 5 / gate G5).

Checks (read-only, no network):
1. No tracked/untracked non-ignored files under data/, results/, .venv/, or with
   secret-like filenames (.env, *.key, *.pem, *.sqlite, *.parquet, watchlist).
2. No secret-like tokens in project text files (values are never printed).
3. No absolute personal home-directory paths in project files.
4. Core offline strategy/factor/audit modules do not import network libraries.
5. .gitignore keeps data/, results/ and .env out of git.

Exit code 0 = passed; 1 = issues found.  Usage:
    .venv/Scripts/python.exe scripts/security_check.py
"""
from __future__ import annotations

import ast
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

FORBIDDEN_PATH_PATTERNS = [
    re.compile(r"^data/"),
    re.compile(r"^results/"),
    re.compile(r"^\.venv/"),
    re.compile(r"(^|/)\.env(\.|$)"),
    re.compile(r"\.(key|pem|p12|token)$", re.I),
    re.compile(r"\.(sqlite3?|parquet|h5|hdf5|db)$", re.I),
    re.compile(r"(^|/)\.streamlit/secrets\.toml$"),
    re.compile(r"(^|/)watchlist\.json$"),
]

SECRET_PATTERNS = [
    ("openai-like-sk", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("github-token", re.compile(r"\b(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    ("github-fine-grained", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("private-key-block", re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("slack-token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("google-api-key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
]

HOME_PATH_PATTERNS = [
    ("windows-user-path", re.compile(r"[A-Za-z]:\\Users\\[^\\\s\"']+")),
    ("unix-home-path", re.compile(r"/(?:home|Users)/[^/\s\"']+/")),
]

TEXT_SUFFIXES = {".py", ".md", ".txt", ".json", ".toml", ".yml", ".yaml", ".cfg", ".ini", ".csv", ".bat", ".js", ".html", ".css"}
TEXT_NAMES = {".gitignore", "LICENSE", "NOTICE", "README"}
SKIP_NAMES = {".gitignore"}  # patterns inside gitignore are not data leaks
CORE_OFFLINE_MODULES = [
    "src/fintext_quant/backtest.py",
    "src/fintext_quant/factors.py",
    "src/fintext_quant/strategies.py",
    "src/fintext_quant/analysis.py",
    "src/fintext_quant/validation.py",
    "src/fintext_quant/audit.py",
    "src/fintext_quant/registry.py",
    "src/fintext_quant/rules.py",
    "src/fintext_quant/price_panel.py",
]
NETWORK_MODULES = {"requests", "urllib", "urllib3", "httpx", "aiohttp", "socket", "http"}


def project_files() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        cwd=str(ROOT), capture_output=True, text=True, check=False,
    )
    if out.returncode != 0:
        raise RuntimeError(f"git ls-files failed: {out.stderr.strip()}")
    files = [p for p in out.stdout.split("\0") if p]
    return sorted(p for p in files if (ROOT / p).is_file())


def _is_text(path: Path) -> bool:
    if path.name in SKIP_NAMES:
        return False
    if path.suffix.lower() in TEXT_SUFFIXES or path.name.upper() in TEXT_NAMES:
        if path.stat().st_size > 3 * 1024 * 1024:
            return False
        return True
    return False


def scan_text_issues(rel: str, text: str) -> list[str]:
    issues: list[str] = []
    for i, line in enumerate(text.splitlines(), start=1):
        if rel == ".gitignore":
            continue
        for name, pat in SECRET_PATTERNS:
            if pat.search(line):
                issues.append(f"{rel}:{i}: secret-like pattern ({name}) — value not shown")
        for name, pat in HOME_PATH_PATTERNS:
            for match in pat.finditer(line):
                token = match.group(0)
                if "<" in token or ">" in token:
                    continue  # documentation placeholder such as C:/Users/<you>/
                issues.append(f"{rel}:{i}: absolute personal path ({name})")
                break
    return issues


def scan() -> tuple[list[str], dict]:
    issues: list[str] = []
    files = project_files()
    stats = {"files_scanned": 0, "text_files_scanned": 0}

    for rel in files:
        stats["files_scanned"] += 1
        if any(p.search(rel) for p in FORBIDDEN_PATH_PATTERNS):
            issues.append(f"forbidden private/data file is not ignored: {rel}")
            continue
        path = ROOT / rel
        if _is_text(path):
            stats["text_files_scanned"] += 1
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                text = path.read_text(encoding="utf-8", errors="ignore")
            issues.extend(scan_text_issues(rel, text))

    for rel in CORE_OFFLINE_MODULES:
        path = ROOT / rel
        if not path.exists():
            issues.append(f"expected core module missing: {rel}")
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError as exc:
            issues.append(f"{rel}: syntax error while checking imports: {exc}")
            continue
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [a.name.split(".")[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module.split(".")[0]]
            for n in names:
                if n in NETWORK_MODULES:
                    issues.append(f"{rel}:{getattr(node, 'lineno', '?')}: core module imports network library {n!r}")

    gi = ROOT / ".gitignore"
    gi_text = gi.read_text(encoding="utf-8") if gi.exists() else ""
    for required in ("data/", "results/", ".env"):
        if required not in gi_text:
            issues.append(f".gitignore is missing required pattern: {required}")

    return issues, stats


def main() -> int:
    try:
        issues, stats = scan()
    except Exception as exc:  # noqa: BLE001
        print(f"SECURITY CHECK ERROR: {exc}")
        return 1
    if issues:
        print(f"SECURITY CHECK FAILED ({len(issues)} issue(s)):")
        for item in issues:
            print(f"  - {item}")
        return 1
    print(f"SECURITY CHECK PASSED: {stats['files_scanned']} project files, {stats['text_files_scanned']} text files scanned; "
          "no privacy/data leak patterns, no network imports in core offline modules, .gitignore covers data/results/.env.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
