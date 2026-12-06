from alembic import context
from backend.app.models import Base
from backend.app.settings import load_settings
from backend.app.db import make_engine

config = context.config
engine = config.attributes.get("engine")
owned = engine is None
if owned:
    engine = make_engine(load_settings())
try:
    with engine.connect() as connection:
        connection.exec_driver_sql("PRAGMA journal_mode=WAL")
        connection.commit()
        # Explicit BEGIN also includes SQLite DDL in the migration transaction.
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        try:
            context.configure(connection=connection, target_metadata=Base.metadata,
                              render_as_batch=True, transactional_ddl=True)
            with context.begin_transaction():
                context.run_migrations()
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
finally:
    if owned:
        engine.dispose()
