"""Build the semester handoff from the active v3 source and reviewed text documents."""
from pathlib import Path
import hashlib
import json
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from verify_phase07_source_scope import FAKE_SEED_LITERAL, PATTERNS, ROOT, known_private_values


SOURCE_GROUPS = (
    "README.md", ".env.example", ".gitignore", "pytest.ini", "requirements-phase00.txt", "config/models.yaml",
    "backend/__init__.py", "backend/alembic.ini", "backend/requirements.in", "backend/requirements.lock",
    "backend/app/*.py", "backend/migrations/*.py", "backend/migrations/script.py.mako",
    "backend/migrations/versions/*.py", "backend/tests/*.py",
    "frontend/package.json", "frontend/package-lock.json", "frontend/tsconfig.json",
    "frontend/vite.config.ts", "frontend/playwright.config.ts", "frontend/index.html",
    "frontend/src/*.ts", "frontend/src/*.tsx", "frontend/src/*.css", "frontend/e2e/*.spec.ts",
    "scripts/*.py", "scripts/*.ps1", "scripts/offline_guard/sitecustomize.py",
    "data/evaluation_v1/README.md", "data/evaluation_v1/bundles.json",
    "docs/*.md", "docs/model_licenses/*.txt", "docs/phase08_evidence/development.json",
    "docs/phase08_evidence/heldout.json", "docs/phase08_evidence/hybrid-lifecycle.json",
    "docs/phase08_evidence/offline-lifecycle.json",
    "policyguard_build_pack/*.md", "policyguard_build_pack/*.txt", "policyguard_build_pack/prompts/*.txt",
)


def build():
    destination = ROOT / "logs/v3-phase08/handoff"
    destination.mkdir(parents=True, exist_ok=True)
    members = set()
    for pattern in SOURCE_GROUPS:
        matches = list(ROOT.glob(pattern))
        if not matches:
            raise ValueError(f"Missing source group {pattern}")
        members.update(matches)
    private = known_private_values()
    # This file also contains the local operator token when PG_DEV_TOKEN is unset.
    credentials = ROOT / ".runtime-v3/development.json"
    if credentials.exists():
        operator = json.loads(credentials.read_text(encoding="utf-8")).get("operator_token")
        if operator:
            private.append(operator.encode())
    # seed_demo contains only this literal fixture value, shared by the seeded staff rows.
    seed_path = ROOT / "backend/app/demo.py"
    with tempfile.TemporaryDirectory(dir=destination) as stage:
        candidate = Path(stage) / "source.zip"
        with ZipFile(candidate, "x", compression=ZIP_DEFLATED) as archive:
            for path in sorted(members):
                name = path.relative_to(ROOT).as_posix()
                if path.resolve() != path or not path.is_file() or path.stat().st_size > 2_000_000:
                    raise ValueError(f"Unexpected source file {name}")
                data = path.read_bytes()
                data.decode("utf-8-sig")  # Only text sources and notices belong here.
                if any(pattern.search(data) for pattern in PATTERNS.values()):
                    raise ValueError(f"Credential pattern in {name}")
                check = data.replace(FAKE_SEED_LITERAL, b"") if path == seed_path else data
                if FAKE_SEED_LITERAL in check or any(value in check for value in private):
                    raise ValueError(f"Configured private value in {name}")
                archive.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
        with ZipFile(candidate) as archive:
            if archive.testzip() is not None or len(archive.namelist()) != len(members):
                raise ValueError("Archive integrity or member count mismatch")
        fingerprint = hashlib.sha256(candidate.read_bytes()).hexdigest()
        target = destination / "PolicyGuard-v3-source.zip"
        candidate.replace(target)
    print(f"{target.name}: {len(members)} checked text files, SHA-256 {fingerprint}")


if __name__ == "__main__":
    build()
