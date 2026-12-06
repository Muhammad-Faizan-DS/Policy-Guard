"""Back up an existing local v3 database before applying additive migrations."""
from pathlib import Path
import sqlite3
import sys
import uuid
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.app.settings import load_settings
from backend.app.db import make_engine
from backend.app.manage import migrate

settings = load_settings()
if settings.db_path.exists():
    backup_dir = settings.data_dir / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    backup = backup_dir / ("records-" + uuid.uuid4().hex + ".sqlite3")
    # SQLite's backup API includes committed WAL data; copying only the main file does not.
    with sqlite3.connect(settings.db_path) as source, sqlite3.connect(backup) as target:
        source.backup(target)
    print("Existing database backed up: " + str(backup))
engine = make_engine(settings)
try:
    migrate(engine)
    print("Database migrated successfully.")
finally:
    engine.dispose()
