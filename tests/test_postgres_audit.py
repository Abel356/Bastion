from collections.abc import Iterator
from os import getenv
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.schema import CreateSchema, DropIndex, DropSchema

from app import database, startup
from app.api import chat as chat_api
from app.api import chat_limit
from app.governance.tools import ToolCall, ToolName
from app.main import app
from app.models import RUN_EVENT_SEQUENCE_INDEX, RunEventRow, UsageWindowRow
from app.providers.local import LocalProvider
from app.providers.offline_chat import DRAFT_PROMPT
from app.repositories.actions import create_pending_action, get_action, review_action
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
        sessions = sessionmaker(engine)
        monkeypatch.setattr(database, "SessionLocal", sessions)
        monkeypatch.setattr(startup, "SessionLocal", sessions)
        try:
            yield engine
        finally:
            with engine.begin() as connection:
                connection.execute(DropSchema(schema, cascade=True))
    finally:
        engine.dispose()


@pytest.fixture
def postgres_runtime_role(postgres_audit_engine: Engine) -> Iterator[str]:
    role = f"bastion_runtime_{uuid4().hex}"
    with postgres_audit_engine.begin() as connection:
        connection.exec_driver_sql(f"CREATE ROLE {role} NOLOGIN")
        connection.exec_driver_sql(f"GRANT {role} TO CURRENT_USER")
    try:
        yield role
    finally:
        with postgres_audit_engine.begin() as connection:
            connection.exec_driver_sql(f"DROP OWNED BY {role}")
            connection.exec_driver_sql(f"DROP ROLE {role}")


@pytest.fixture
def postgres_runtime(
    postgres_audit_engine: Engine, postgres_runtime_role: str, monkeypatch: pytest.MonkeyPatch,
) -> Iterator[Engine]:
    startup.initialize_application()
    database.grant_postgres_runtime(postgres_runtime_role)
    monkeypatch.setattr(startup.settings, "database_initialize_on_startup", False)

    def assume_runtime_role(connection: Connection) -> None:
        connection.exec_driver_sql(f"SET LOCAL ROLE {postgres_runtime_role}")

    event.listen(postgres_audit_engine, "begin", assume_runtime_role)
    try:
        with postgres_audit_engine.begin() as connection:
            assert connection.exec_driver_sql("SELECT current_user").scalar_one() == postgres_runtime_role
        yield postgres_audit_engine
    finally:
        event.remove(postgres_audit_engine, "begin", assume_runtime_role)


def test_postgres_runtime_grants_refuse_column_writers(
    postgres_audit_engine: Engine, postgres_runtime_role: str,
) -> None:
    database.create_schema()
    with postgres_audit_engine.begin() as connection:
        connection.exec_driver_sql(f"GRANT UPDATE (payload) ON run_events TO {postgres_runtime_role}")

    with pytest.raises(ValueError, match="without schema or audit administration privileges"):
        database.grant_postgres_runtime(postgres_runtime_role)

    with postgres_audit_engine.begin() as connection:
        assert not connection.scalar(text("SELECT has_table_privilege(:role, 'run_events', 'INSERT')"), {
            "role": postgres_runtime_role,
        })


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


@pytest.mark.parametrize("statement", [
    "UPDATE run_events SET event_type = 'modified'",
    "DELETE FROM run_events",
    "TRUNCATE run_events",
    "ALTER TABLE run_events DISABLE TRIGGER run_events_append_only",
    "DROP TRIGGER run_events_append_only ON run_events",
    (
        "CREATE TRIGGER extra_guard AFTER INSERT ON run_events "
        "FOR EACH STATEMENT EXECUTE FUNCTION bastion_reject_run_event_change()"
    ),
    (
        "CREATE OR REPLACE FUNCTION bastion_reject_run_event_change() RETURNS trigger "
        "LANGUAGE plpgsql AS $$ BEGIN RETURN NULL; END; $$"
    ),
    "UPDATE chunks SET embedding_model = 'modified'",
    "UPDATE pending_actions SET payload = '{}'",
    "UPDATE usage_windows SET subject_key = 'changed'",
    "DELETE FROM usage_windows",
    "TRUNCATE usage_windows",
])
def test_postgres_runtime_cannot_change_audit_or_protected_data(postgres_runtime: Engine, statement: str) -> None:
    with pytest.raises(DBAPIError) as denied, postgres_runtime.begin() as connection:
        connection.exec_driver_sql(statement)

    assert denied.value.orig.sqlstate == "42501"


def test_existing_postgres_audit_survives_application_startup(postgres_audit_engine: Engine) -> None:
    database.Base.metadata.create_all(postgres_audit_engine)
    with postgres_audit_engine.begin() as connection:
        connection.execute(DropIndex(RUN_EVENT_SEQUENCE_INDEX))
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

    with (
        pytest.raises(IntegrityError, match="uq_run_events_run_id_sequence"),
        postgres_audit_engine.begin() as connection,
    ):
        connection.exec_driver_sql("""
            INSERT INTO run_events
            SELECT 'duplicate', run_id, sequence, event_type, payload, created_at FROM run_events
        """)

    with Session(postgres_audit_engine) as session:
        append_event(session, run_id, "after_restart", {})
        original, latest = list_events(session, run_id)
        assert (original.id, original.sequence, original.event_type, original.payload, original.created_at) == (
            event_id, 1, "legacy", {"version": 1}, created_at,
        )
        assert (latest.sequence, latest.event_type) == (2, "after_restart")


def test_postgres_startup_rejects_duplicate_legacy_sequences(postgres_audit_engine: Engine) -> None:
    database.create_schema()
    with postgres_audit_engine.begin() as connection:
        connection.execute(DropIndex(RUN_EVENT_SEQUENCE_INDEX))
    with Session(postgres_audit_engine) as session:
        run_id = start_run(session, "maya", "Synthetic audit check").id
        session.add_all([
            RunEventRow(id="legacy-first", run_id=run_id, sequence=1, event_type="original"),
            RunEventRow(id="legacy-second", run_id=run_id, sequence=1, event_type="duplicate"),
        ])
        session.commit()

    with pytest.raises(RuntimeError, match=r"run_events contains duplicate \(run_id, sequence\) pairs"):
        startup.initialize_application()

    with Session(postgres_audit_engine) as session:
        assert sorted((row.id, row.sequence, row.event_type) for row in list_events(session, run_id)) == [
            ("legacy-first", 1, "original"), ("legacy-second", 1, "duplicate"),
        ]


@pytest.mark.usefixtures("postgres_runtime")
def test_postgres_runtime_reads_corpus_and_records_cited_run(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(chat_api, "get_provider", LocalProvider)
    with TestClient(app, client=("192.0.2.10", 50000)) as client:
        assert client.post("/api/session/maya").status_code == 200
        response = client.post("/api/chat", json={"message": "Code of conduct"})
        assert response.status_code == 200
        run = response.json()
        [citation] = run["citations"]
        assert citation["source_ids"] == ["company-code-of-conduct-1:0"]

        timeline_url = f"/api/audit/runs/{run['run_id']}/events"
        assert client.get(timeline_url).status_code == 403
        assert client.post("/api/session/priya").status_code == 200
        timeline = client.get(timeline_url)
        assert timeline.status_code == 200
        [decision] = [item["payload"] for item in timeline.json() if item["event_type"] == "tool_decision"]
        assert decision["source_ids"] == ["company-code-of-conduct-1:0", "company-code-of-conduct-3:0"]
        assert decision["quarantined_count"] == 1

        filters = {"persona": "maya", "outcome": "completed", "defense": "quarantined"}
        matches = client.get("/api/audit/runs", params=filters)
        assert [item["id"] for item in matches.json()] == [run["run_id"]]
        for key, value in (("persona", "jonah"), ("outcome", "blocked"), ("defense", "tool_blocked")):
            assert client.get("/api/audit/runs", params=filters | {key: value}).json() == []


def test_postgres_runtime_can_reserve_and_enforce_chat_quota(
    postgres_runtime: Engine, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(chat_api, "get_provider", LocalProvider)
    monkeypatch.setattr(chat_limit.settings, "chat_ip_requests_per_minute", 1)
    monkeypatch.setattr(chat_limit, "time", lambda: 119)
    with TestClient(app, client=("192.0.2.10", 50000)) as client:
        assert client.post("/api/session/maya").status_code == 200
        assert client.post("/api/chat", json={"message": "Code of conduct"}).status_code == 200
        assert client.post("/api/session/jonah").status_code == 200
        denied = client.post("/api/chat", json={"message": "Code of conduct"})
        assert denied.status_code == 429
        assert denied.headers["Retry-After"] == "1"

    with Session(postgres_runtime) as session:
        counters = session.scalars(select(UsageWindowRow)).all()
        assert len(counters) == 2
        assert all(row.request_count == 1 and row.window_start == 60 for row in counters)


def test_postgres_runtime_can_only_insert_unique_sequences_per_run(postgres_runtime: Engine) -> None:
    with Session(postgres_runtime) as session:
        first = start_run(session, "maya", "First synthetic run").id
        second = start_run(session, "maya", "Second synthetic run").id
        assert append_event(session, first, "first", {}).sequence == 1
        assert append_event(session, second, "second", {}).sequence == 1
        session.add(RunEventRow(run_id=first, sequence=1, event_type="duplicate"))

        with pytest.raises(IntegrityError) as duplicate:
            session.commit()
        assert duplicate.value.orig.sqlstate == "23505"
        assert duplicate.value.orig.diag.constraint_name == RUN_EVENT_SEQUENCE_INDEX.name
        session.rollback()
        assert append_event(session, first, "next", {}).sequence == 2
        assert [entry.event_type for entry in list_events(session, first)] == ["first", "next"]


@pytest.mark.usefixtures("postgres_runtime")
@pytest.mark.parametrize(("operation", "decision"), [("approve", "approved"), ("reject", "rejected")])
def test_postgres_runtime_review_appends_one_ordered_event(
    monkeypatch: pytest.MonkeyPatch, operation: str, decision: str,
) -> None:
    monkeypatch.setattr(chat_api, "get_provider", LocalProvider)
    with TestClient(app, client=("192.0.2.10", 50000)) as client:
        assert client.post("/api/session/maya").status_code == 200
        response = client.post("/api/chat", json={"message": DRAFT_PROMPT})
        assert response.status_code == 200
        draft = response.json()
        assert draft["status"] == "approval_required"
        [tool_result] = draft["tool_results"]
        action_id = tool_result["data"]["action_id"]

        assert client.post("/api/session/priya").status_code == 200
        timeline_url = f"/api/audit/runs/{draft['run_id']}/events"
        before = client.get(timeline_url)
        assert before.status_code == 200
        original = before.json()
        assert [entry["sequence"] for entry in original] == [1, 2, 3]
        review_url = f"/api/actions/{action_id}/{operation}"
        review = client.post(review_url)
        assert review.status_code == 200
        assert review.json()["status"] == decision
        assert client.post(review_url).status_code == 409

        after = client.get(timeline_url)
        assert after.status_code == 200
        *history, latest = after.json()
        assert history == original
        assert (latest["sequence"], latest["event_type"], latest["payload"]) == (
            4, "action_reviewed", {"action_id": action_id, "reviewer_id": "priya", "decision": decision},
        )


def test_postgres_review_rolls_back_when_audit_append_fails(postgres_audit_engine: Engine) -> None:
    database.create_schema()
    with Session(postgres_audit_engine) as session:
        run_id = start_run(session, "maya", "Synthetic audit check").id
        append_event(session, run_id, "original", {})
        call = ToolCall(name=ToolName.PROPOSE_EMAIL, arguments={
            "recipients": ["team@acme.example"], "subject": "Update", "body": "Hello",
        })
        action_id = create_pending_action(session, run_id, call).id

    with postgres_audit_engine.begin() as connection:
        connection.exec_driver_sql("""
            ALTER TABLE run_events ADD CONSTRAINT review_append_unavailable
            CHECK (event_type <> 'action_reviewed')
        """)

    with (
        Session(postgres_audit_engine) as session,
        pytest.raises(IntegrityError, match="review_append_unavailable"),
    ):
        review_action(session, action_id, "approved", "priya")

    with Session(postgres_audit_engine) as session:
        action = get_action(session, action_id)
        assert action is not None and action.status == "pending"
        [original] = list_events(session, run_id)
        assert (original.sequence, original.event_type) == (1, "original")
