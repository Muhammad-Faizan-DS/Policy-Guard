"""Create isolated fictional browser fixtures; never changes existing accounts."""
import json
import os
from pathlib import Path
import sys
import uuid
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import select
from backend.app.settings import Settings, ROOT
from backend.app.db import make_engine, write_transaction
from backend.app.manage import migrate
from backend.app.demo import seed_demo
from backend.app.models import User
from backend.app.security import hash_password

directory = ROOT / "logs/v3-phase02" / ("browser-runtime-" + uuid.uuid4().hex[:8])
settings = Settings(data_dir=directory, dev_mode=True)
engine = make_engine(settings)
migrate(engine)
seed_demo(settings, engine)
# This account/password exists ONLY in this disposable browser-check database.
with write_transaction(engine) as session:
    user = session.scalar(select(User).where(User.email == "demo-school@example.test"))
    user.password_hash = hash_password("Browser-fixture-only-2026")
engine.dispose()
(ROOT / "logs/v3-phase02/browser-current.json").write_text(json.dumps({"directory": str(directory)}), encoding="utf-8")
print("Isolated fictional browser database ready: " + str(directory))
