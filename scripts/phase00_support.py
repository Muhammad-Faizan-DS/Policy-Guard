"""Phase 00 helpers: no application imports, business documents or implicit cloud calls."""
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import urlsplit
from datetime import datetime, timezone
import httpx
import yaml
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
CONFIG_KEYS = ("GROQ_API_KEY", "GROQ_FREE_PLAN_CONFIRMED", "PG_CLOUD_ENABLED", "PG_OFFLINE",
    "PG_PILOT_CLOUD_ALLOWED", "PG_ORG_A_CLOUD_ALLOWED", "PG_ORG_B_CLOUD_ALLOWED",
    "PG_CONTRACT_CLOUD_ALLOWED", "PG_DOCUMENT_CLOUD_ALLOWED", "OLLAMA_BASE_URL")


def settings():
    local = dotenv_values(ROOT / ".env", interpolate=False) if (ROOT / ".env").exists() else {}
    return {key: os.environ.get(key, local.get(key) or "") for key in CONFIG_KEYS}


def enabled(value):
    return str(value).lower() == "true"


def cloud_blockers(values):
    reasons = []
    if enabled(values.get("PG_OFFLINE")):
        reasons.append("offline_mode")
    for key in ("PG_CLOUD_ENABLED", "GROQ_FREE_PLAN_CONFIRMED", "PG_PILOT_CLOUD_ALLOWED",
                "PG_ORG_A_CLOUD_ALLOWED", "PG_ORG_B_CLOUD_ALLOWED", "PG_CONTRACT_CLOUD_ALLOWED", "PG_DOCUMENT_CLOUD_ALLOWED"):
        if not enabled(values.get(key)):
            reasons.append(key.lower() + "_not_confirmed")
    if not values.get("GROQ_API_KEY"):
        reasons.append("missing_groq_key")
    return reasons


def local_url(values):
    value = values.get("OLLAMA_BASE_URL") or "http://127.0.0.1:11434"
    parsed = urlsplit(value)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"} or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path not in {"", "/"}:
        raise ValueError("Phase 00 Ollama endpoint must be plain HTTP on loopback without credentials or a path")
    return value.rstrip("/")


def model_config():
    return yaml.safe_load((ROOT / "config" / "models.yaml").read_text(encoding="utf-8"))


def client(timeout=10):
    # Ignore ambient proxy/auth settings; redirects must never carry credentials.
    return httpx.Client(timeout=timeout, trust_env=False, follow_redirects=False)


def stamp():
    return datetime.now(timezone.utc).isoformat()


def sha(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def save_json(path, value):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
