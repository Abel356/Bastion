from collections.abc import Generator
from sqlite3 import Connection

from sqlalchemy import create_engine, event, inspect
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings


class Base(DeclarativeBase):
    pass


def enable_sqlite_recursive_triggers(connection: Connection, _: object) -> None:
    # SQLite fires the audit delete guard during REPLACE only with this enabled.
    connection.execute("PRAGMA recursive_triggers = ON").close()


def build_engine(url: str) -> Engine:
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    if url.endswith("/:memory:"):
        database_engine = create_engine(url, connect_args=connect_args, poolclass=StaticPool)
    else:
        database_engine = create_engine(url, connect_args=connect_args, pool_pre_ping=True)
    if database_engine.dialect.name == "sqlite":
        event.listen(database_engine, "connect", enable_sqlite_recursive_triggers)
    return database_engine


engine = build_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def get_session() -> Generator[Session, None, None]:
    with SessionLocal() as session:
        yield session


def create_schema() -> None:
    from app import models  # noqa: F401

    with engine.begin() as connection:
        if connection.dialect.name == "sqlite":
            connection.exec_driver_sql("BEGIN IMMEDIATE")
        elif connection.dialect.name == "postgresql":
            connection.exec_driver_sql("""
                SELECT pg_advisory_xact_lock(hashtext('bastion.schema'), hashtext(current_schema()))
            """)
        Base.metadata.create_all(connection)
        columns = inspect(connection).get_columns("chunks")
        if not any(column["name"] == "embedding_model" for column in columns):
            if_not_exists = "IF NOT EXISTS " if connection.dialect.name == "postgresql" else ""
            connection.exec_driver_sql(f"ALTER TABLE chunks ADD COLUMN {if_not_exists}embedding_model TEXT")
        if connection.dialect.name == "sqlite":
            for operation in ("UPDATE", "DELETE"):
                connection.exec_driver_sql(f"""
                    CREATE TRIGGER IF NOT EXISTS run_events_no_{operation.lower()}
                    BEFORE {operation} ON run_events
                    BEGIN
                        SELECT RAISE(ABORT, 'Run events are append-only');
                    END
                """)
        elif connection.dialect.name == "postgresql":
            connection.exec_driver_sql("""
                CREATE OR REPLACE FUNCTION bastion_reject_run_event_change() RETURNS trigger
                LANGUAGE plpgsql AS $$
                BEGIN
                    RAISE EXCEPTION 'Run events are append-only' USING ERRCODE = '23514';
                END;
                $$
            """)
            connection.exec_driver_sql("""
                CREATE OR REPLACE TRIGGER run_events_append_only
                BEFORE UPDATE OR DELETE OR TRUNCATE ON run_events
                FOR EACH STATEMENT EXECUTE FUNCTION bastion_reject_run_event_change()
            """)
