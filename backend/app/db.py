from contextlib import contextmanager
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

REVISION = "0008_at_risk_students"
# Earlier heads stay readable so existing workflows keep running before the optional upgrade.
COMPATIBLE = {REVISION, "0007_policy_impact", "0006_chat"}


def make_engine(settings):
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    engine = create_engine("sqlite:///" + settings.db_path.as_posix(), connect_args={"check_same_thread": False, "timeout": 5})

    @event.listens_for(engine, "connect")
    def pragmas(connection, _):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()
    return engine


def schema_ready(engine):
    try:
        with engine.connect() as connection:
            # The new tables are optional for every pre-existing workflow.
            return connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar() in COMPATIBLE
    except Exception:
        return False


def at_risk_ready(engine):
    try:
        with engine.connect() as connection:
            return connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar() == "0008_at_risk_students"
    except Exception:
        return False


@contextmanager
def write_transaction(engine):
    # SQLite serializes writers before the claim SELECT. No network/sleep inside.
    with engine.connect() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        with Session(bind=connection, expire_on_commit=False) as session:
            try:
                yield session
                session.flush()
                connection.commit()
            except BaseException:
                connection.rollback()
                raise
