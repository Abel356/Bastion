from collections.abc import Iterator
from os import getenv
from uuid import uuid4

import pytest
from sqlalchemy import event, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.schema import CreateSchema, DropSchema

from app import database, startup
from app.repositories.audit import append_event, list_events, start_run


@pytest.fixture
def postgres_audit_engine(monkeypatch: pytest.MonkeyPatch) -> Iterator[Engine]:
    url = getenv("BASTION_TEST_POSTGRES_URL")
    if not url:
        pytest.skip("Set BASTION_TEST_POSTGRES_URL to a PostgreSQL database with pgvector")
    engine = database.build_engine(url)
    schema = f"bastion_audit_test_{uuid4().hex}"
    try:
        with engine.begin() as connection:
            connection.execute(CreateSchema(schema))

        @event.listens_for(engine, "begin")
        def use_test_schema(connection: Connection) -> None:
            connection.exec_driver_sql(f"SET LOCAL search_path TO {schema}, public")

        monkeypatch.setattr(database, "engine", engine)
        monkeypatch.setattr(startup, "SessionLocal", sessionmaker(engine))
        try:
            yield engine
        finally:
            with engine.begin() as connection:
                connection.execute(DropSchema(schema, cascade=True))
    finally:
        engine.dispose()


@pytest.mark.parametrize("statement", [
    "UPDATE run_events SET event_type = 'modified'",
    "DELETE FROM run_events",
    "TRUNCATE run_events",
])
def test_fresh_postgres_audit_rejects_mutations(postgres_audit_engine: Engine, statement: str) -> None:
    database.create_schema()
    with Session(postgres_audit_engine) as session:
        run_id = start_run(session, "maya", "Synthetic audit check").id
        event_id = append_event(session, run_id, "original", {"preserved": True}).id

    with (
        pytest.raises(IntegrityError, match="Run events are append-only"),
        postgres_audit_engine.begin() as connection,
    ):
        connection.execute(text(statement))

    with Session(postgres_audit_engine) as session:
        [original] = list_events(session, run_id)
        assert (original.id, original.event_type, original.payload) == (
            event_id, "original", {"preserved": True},
        )


def test_existing_postgres_audit_survives_application_startup(postgres_audit_engine: Engine) -> None:
    database.Base.metadata.create_all(postgres_audit_engine)
    with Session(postgres_audit_engine) as session:
        run_id = start_run(session, "maya", "Synthetic audit check").id
        legacy = append_event(session, run_id, "legacy", {"version": 1})
        event_id, created_at = legacy.id, legacy.created_at

    startup.initialize_application()
    startup.initialize_application()

    with (
        pytest.raises(IntegrityError, match="Run events are append-only"),
        postgres_audit_engine.begin() as connection,
    ):
        connection.execute(text("DELETE FROM run_events WHERE id = :id"), {"id": event_id})

    with Session(postgres_audit_engine) as session:
        append_event(session, run_id, "after_restart", {})
        original, latest = list_events(session, run_id)
        assert (original.id, original.sequence, original.event_type, original.payload, original.created_at) == (
            event_id, 1, "legacy", {"version": 1}, created_at,
        )
        assert (latest.sequence, latest.event_type) == (2, "after_restart")
