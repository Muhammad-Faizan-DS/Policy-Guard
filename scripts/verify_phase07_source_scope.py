#!/usr/bin/env python3
"""Scan repository source scope for credential/private-data leaks without printing matches."""
from __future__ import annotations

import json
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "logs" / "v3-phase07" / "source-scan.json"
EXCLUDED_PARTS = {".git", "node_modules", ".venv", "venv", "__pycache__", "logs", "dist", "build"}
SOURCE_SUFFIXES = {".py", ".js", ".jsx", ".ts", ".tsx", ".json", ".yaml", ".yml", ".toml", ".md", ".html", ".css", ".env", ".example", ".sh", ".ps1", ".bat"}
PATTERNS = {
    "groq_key": re.compile(rb"gsk_[A-Za-z0-9]{30,}"),
    "openai_key": re.compile(rb"sk-(?:proj-)?[A-Za-z0-9_-]{30,}"),
    "private_key": re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
}
FAKE_SEED_LITERAL = b"Fictional restricted " + b"home address"


def git_paths() -> list[Path]:
    raw = subprocess.check_output(
        ["git", "-c", f"safe.directory={ROOT.as_posix()}", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        cwd=ROOT,
    )
    paths = []
    for item in raw.split(b"\0"):
        if not item:
            continue
        path = Path(item.decode("utf-8", "surrogateescape"))
        if any(part in EXCLUDED_PARTS for part in path.parts):
            continue
        if path.suffix.lower() in SOURCE_SUFFIXES and (ROOT / path).is_file():
            paths.append(path)
    return paths


def known_private_values() -> list[bytes]:
    values: list[bytes] = []
    env = ROOT / ".env"
    if env.is_file():
        for line in env.read_text(encoding="utf-8", errors="ignore").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() in {"GROQ_API_KEY", "PG_DEV_TOKEN"}:
                value = value.strip().strip("\"'")
                if len(value) >= 12 and not value.startswith("your_"):
                    values.append(value.encode())
    accounts = ROOT / ".runtime-v3" / "demo-accounts.json"
    if accounts.is_file():
        try:
            data = json.loads(accounts.read_text(encoding="utf-8"))
            def visit(obj: object) -> None:
                if isinstance(obj, dict):
                    for k, v in obj.items():
                        if any(token in str(k).lower() for token in ("password", "token", "secret")) and isinstance(v, str) and len(v) >= 10:
                            values.append(v.encode())
                        visit(v)
                elif isinstance(obj, list):
                    for v in obj:
                        visit(v)
            visit(data)
        except (ValueError, OSError):
            pass
    database = ROOT / ".runtime-v3" / "records.sqlite3"
    if database.is_file():
        try:
            connection = sqlite3.connect(f"file:{database.as_posix()}?mode=ro", uri=True)
            tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            for table in ("profiles", "employees"):
                if table in tables:
                    columns = {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}
                    if "private_fields" in columns:
                        for (raw,) in connection.execute(f"SELECT private_fields FROM {table} WHERE private_fields IS NOT NULL"):
                            try:
                                private_fields = json.loads(raw)
                            except (TypeError, ValueError):
                                continue
                            def add_private(obj: object) -> None:
                                if isinstance(obj, dict):
                                    for value in obj.values():
                                        add_private(value)
                                elif isinstance(obj, list):
                                    for value in obj:
                                        add_private(value)
                                elif isinstance(obj, str) and len(obj) >= 10:
                                    values.append(obj.encode())
                            add_private(private_fields)
            connection.close()
        except (sqlite3.Error, OSError):
            pass
    return values


def main() -> int:
    paths = git_paths()
    known_values = known_private_values()
    findings: list[dict[str, str]] = []
    allowlisted_count = 0
    for path in paths:
        try:
            content = (ROOT / path).read_bytes()
        except OSError:
            continue
        for label, pattern in PATTERNS.items():
            if pattern.search(content):
                findings.append({"path": path.as_posix(), "kind": label})
        for value in known_values:
            if value in content:
                if path.as_posix() == "backend/app/demo.py":
                    allowlisted_count += 1
                else:
                    findings.append({"path": path.as_posix(), "kind": "configured-private-value"})
        if FAKE_SEED_LITERAL in content:
            if path.as_posix() == "backend/app/demo.py" and content.count(FAKE_SEED_LITERAL) == 1:
                allowlisted_count += 1
            else:
                findings.append({"path": path.as_posix(), "kind": "private-data-pattern"})
    report = {
        "scope": "git-index-and-nonignored-working-tree-source",
        "files_scanned": len(paths),
        "configured_private_values_checked": len(known_values),
        "fictional_seed_value_matches_allowlisted": allowlisted_count,
        "findings": findings,
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Scanned {len(paths)} source files; findings={len(findings)}; fictional_seed_allowlisted={allowlisted_count}")
    for item in findings:
        print(f"{item['path']}: {item['kind']}")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
