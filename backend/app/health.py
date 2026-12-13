import asyncio
import time
import httpx
import yaml
from sqlalchemy.orm import Session
from .db import schema_ready
from .models import WorkerLease
from .schemas import Readiness, ProviderState
from .settings import models_yaml_path


def database_status(engine, inline_worker=False):
    if not schema_ready(engine):
        return "migration_required", "unknown"
    if inline_worker:
        return "ready", "online"
    with Session(engine) as session:
        lease = session.get(WorkerLease, "primary")
        return "ready", "online" if lease and lease.expires_at > time.time() else "offline"


async def readiness(settings, engine):
    database, worker = await asyncio.to_thread(database_status, engine, settings.inline_worker)
    mappings = yaml.safe_load(models_yaml_path().read_text(encoding="utf-8"))
    mode = "offline" if settings.offline else "hybrid"
    expected = {role[mode]["model"] for role in mappings["roles"].values() if role[mode]["provider"] == "ollama"}
    try:
        async with httpx.AsyncClient(timeout=1.5, trust_env=False) as client:
            response = await client.get(settings.ollama_url + "/api/tags")
            response.raise_for_status()
            installed = {row["name"] for row in response.json()["models"]}
        missing = sorted(expected - installed)
        local = ProviderState(status="degraded" if missing else "installed_unverified",
                              reason="Missing weights: " + ", ".join(missing) if missing else "Weights found. This health check does not run inference; consult recorded model pilots for quality and timing.",
                              installed_models=sorted(expected & installed))
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        local = ProviderState(status="blocked", reason="Local Ollama catalog is unavailable. Record and queue access remain available.")
    reasons = []
    if settings.offline:
        reasons.append("Offline mode forbids cloud calls")
    if not settings.cloud_enabled:
        reasons.append("Cloud disabled")
    if not settings.groq_key.get_secret_value():
        reasons.append("Groq key missing")
    if not settings.free_confirmed:
        reasons.append("Free account not confirmed")
    cloud = ProviderState(status="blocked" if reasons else "degraded",
                          reason="; ".join(reasons) if reasons else "Audit adapter configured. Each call requires current contract and source consent; this health check does not run inference or verify billing.")
    return Readiness(status="blocked" if database != "ready" else "degraded", database=database,
                     worker=worker, providers={"ollama": local, "groq": cloud},
                     dev_jobs_enabled=settings.dev_mode and len(settings.operator_token()) >= 32)
