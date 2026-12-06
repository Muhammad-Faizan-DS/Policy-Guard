"""Read-only Phase 00 inventory. No model inference, pulls or secret output."""
import argparse
import importlib.metadata
import json
import platform
import shutil
import subprocess
import sys
from phase00_support import ROOT, settings, local_url, cloud_blockers, client, stamp, save_json

PACKAGES = ["httpx", "PyYAML", "python-dotenv", "jsonschema", "fastapi", "uvicorn", "pydantic",
    "SQLAlchemy", "alembic", "langgraph", "langgraph-checkpoint-sqlite", "chromadb", "sentence-transformers",
    "torch", "pypdf", "PyPDF2", "python-docx", "pytest"]


def command(args):
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=25, encoding="utf-8", errors="replace")
        return result.stdout.strip() if result.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def hardware():
    if platform.system() != "Windows":
        return {"classification": "target_laptop_unverified", "os": platform.platform(),
                "cpu": platform.processor() or None, "ram": None, "reason": "Run this diagnostic on the target Windows laptop"}
    script = '''$ErrorActionPreference='Stop'; $OutputEncoding=[Console]::OutputEncoding=[Text.UTF8Encoding]::new();
    $p=Get-CimInstance Win32_ComputerSystemProduct; $s=Get-CimInstance Win32_ComputerSystem;
    $o=Get-CimInstance Win32_OperatingSystem;
    @{vendor=$p.Vendor; product=$p.Version; model=$p.Name; installed_ram_bytes=$s.TotalPhysicalMemory;
      available_ram_bytes=([int64]$o.FreePhysicalMemory*1024); os=$o.Caption; os_version=$o.Version;
      cpu=@(Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors);
      graphics=@(Get-CimInstance Win32_VideoController | Select-Object Name,AdapterRAM,DriverVersion)} | ConvertTo-Json -Depth 5'''
    value = command(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script])
    if not value:
        return {"classification": "target_laptop_unverified", "reason": "Windows hardware query unavailable or access denied"}
    info = json.loads(value)
    info["classification"] = "local_target_t480s" if info.get("vendor") == "LENOVO" and info.get("product") == "ThinkPad T480s" else "target_laptop_unverified"
    return info


def report():
    values = settings()
    packages = {}
    for name in PACKAGES:
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = None
    disk = {}
    for path in dict.fromkeys([ROOT.anchor, "E:\\"] if platform.system() == "Windows" else [str(ROOT)]):
        try:
            usage = shutil.disk_usage(path)
            disk[path] = {"total_bytes": usage.total, "free_bytes": usage.free}
        except OSError:
            disk[path] = {"status": "unavailable"}
    ollama = {}
    try:
        with client() as connection:
            for name in ("version", "tags", "ps"):
                response = connection.get(local_url(values) + "/api/" + name)
                response.raise_for_status()
                ollama[name] = response.json()
        ollama["status"] = "reachable"
    except Exception as exc:
        ollama.update(status="unavailable", error_type=type(exc).__name__)
    return {"collected_at": stamp(), "hardware": hardware(), "disk": disk,
        "runtimes": {"python": platform.python_version(), "node": command(["node", "--version"]),
                     "npm": command(["npm.cmd" if platform.system() == "Windows" else "npm", "--version"])},
        "packages": packages, "ollama": ollama,
        "groq": {"key_present": bool(values.get("GROQ_API_KEY")), "blockers": cloud_blockers(values),
                 "account_tier": "not_independently_verified", "live_call": "not_attempted"},
        "acceleration_note": "Graphics inventory is not proof of inference acceleration. Use loaded Ollama size_vram/runtime measurements; an empty ps list gives no inference-device evidence."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(ROOT / "logs/v3-phase00/doctor.json"))
    args = parser.parse_args()
    result = report()
    save_json(args.output, result)
    print(json.dumps(result, indent=2, ensure_ascii=False))
