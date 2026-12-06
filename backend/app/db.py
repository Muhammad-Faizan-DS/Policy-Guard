from contextlib import contextmanager
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

REVISION = "0007_policy_impact"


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
            # The new table is optional for every pre-existing workflow.
            return connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar() in {REVISION, "0006_chat"}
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
