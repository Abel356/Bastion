from collections.abc import Generator
from sqlite3 import Connection

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateIndex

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


def grant_postgres_runtime(role: str) -> None:
    with engine.begin() as connection:
        unsafe = connection.scalar(text("""
            SELECT target.rolsuper OR target.rolcreaterole
                OR pg_has_role(target.oid, audit.relowner, 'MEMBER')
                OR has_schema_privilege(target.oid, current_schema(), 'CREATE')
                OR has_table_privilege(target.oid, audit.oid,
                    'DELETE, TRUNCATE, TRIGGER, SELECT WITH GRANT OPTION, INSERT WITH GRANT OPTION')
                OR has_any_column_privilege(target.oid, audit.oid, 'UPDATE, REFERENCES')
            FROM pg_roles AS target
            JOIN pg_class AS audit ON audit.oid = 'run_events'::regclass
            WHERE target.rolname = :role
        """), {"role": role})
        if unsafe is None:
            raise ValueError("Create the PostgreSQL runtime role before granting access")
        if unsafe:
            raise ValueError("Use a dedicated PostgreSQL runtime role without schema or audit administration privileges")
        quote = connection.dialect.identifier_preparer.quote_identifier
        schema = quote(connection.exec_driver_sql("SELECT current_schema()").scalar_one())
        recipient = quote(role)
        connection.exec_driver_sql(f"GRANT USAGE ON SCHEMA {schema} TO {recipient}")
        connection.exec_driver_sql(f"""
            GRANT SELECT ON {schema}.demo_users, {schema}.documents, {schema}.chunks TO {recipient}
        """)
        connection.exec_driver_sql(f"""
            GRANT SELECT, INSERT ON {schema}.agent_runs, {schema}.pending_actions,
                {schema}.run_events TO {recipient}
        """)
        connection.exec_driver_sql(f"""
            GRANT UPDATE (status, input_tokens, output_tokens, step_count)
            ON {schema}.agent_runs TO {recipient}
        """)
        connection.exec_driver_sql(f"GRANT UPDATE (status) ON {schema}.pending_actions TO {recipient}")
        connection.exec_driver_sql(f"GRANT SELECT, INSERT ON {schema}.usage_windows TO {recipient}")
        connection.exec_driver_sql(f"""
            GRANT UPDATE (window_start, request_count) ON {schema}.usage_windows TO {recipient}
        """)


def create_schema() -> None:
    from app.models import RUN_EVENT_SEQUENCE_INDEX

    with engine.begin() as connection:
        if connection.dialect.name == "sqlite":
            connection.exec_driver_sql("BEGIN IMMEDIATE")
        elif connection.dialect.name == "postgresql":
            connection.exec_driver_sql("""
                SELECT pg_advisory_xact_lock(hashtext('bastion.schema'), hashtext(current_schema()))
            """)
        Base.metadata.create_all(connection)
        try:
            connection.execute(CreateIndex(RUN_EVENT_SEQUENCE_INDEX, if_not_exists=True))
        except IntegrityError as error:
            raise RuntimeError(
                "Cannot initialize audit storage: run_events contains duplicate (run_id, sequence) pairs"
            ) from error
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
