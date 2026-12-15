"""One shared transaction interface for the local and hosted demos."""

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path


def hosted():
    return os.getenv("SSA_HOSTED") == "1" or os.getenv("VERCEL") == "1"


def postgres_url():
    return os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL")


class Postgres:
    """Use the same parameterized SQL as SQLite. Queries here use ? only for values."""

    def __init__(self, connection):
        self.connection = connection

    def execute(self, sql, params=()):
        return self.connection.execute(sql.replace("?", "%s"), params)


@contextmanager
def database(write=False):
    if hosted():
        import psycopg
        from psycopg.rows import dict_row

        url = postgres_url()
        if not url:
            raise RuntimeError("Configure a dedicated PostgreSQL database for SSA.")
        with psycopg.connect(
            url, connect_timeout=10, row_factory=dict_row, prepare_threshold=None
        ) as conn:
            if write:
                # Equivalent of BEGIN IMMEDIATE across function instances. Use a
                # transaction lock so pooled sessions never retain the lock.
                conn.execute("SELECT pg_advisory_xact_lock(718020113)")
            else:
                conn.execute(
                    "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"
                )
            conn.execute("SET LOCAL search_path = ssa_outreach")
            yield Postgres(conn)
        return

    path = Path(os.environ.get("SSA_DB", ".runtime/ssa.sqlite"))
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=60)
    db.row_factory = sqlite3.Row
    try:
        with db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
    finally:
        db.close()
