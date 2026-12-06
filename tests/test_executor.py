import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier
from unittest.mock import Mock

import pytest
from sqlalchemy import event, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.schema import DropIndex

from app import database
from app.governance.executor import execute_tool, search_documents
from app.governance.scanner import scan_untrusted
from app.governance.tools import ToolCall, ToolName
from app.ingestion import seed_corpus
from app.models import RUN_EVENT_SEQUENCE_INDEX, ChunkRow, DocumentRow, RunEventRow
from app.personas import MAYA
from app.providers.base import RerankItem
from app.repositories.actions import (
    ReviewDecision,
    create_pending_action,
    get_action,
    list_pending_actions,
    review_action,
)
from app.repositories.audit import append_event, finish_run, list_events, start_run


def make_run(session: Session):
    return start_run(session, MAYA.id, "test request")


class CapturingReranker:
    def __init__(self) -> None:
        self.documents: list[str] = []

    def rerank(self, query: str, documents: list[str], top_n: int) -> list[RerankItem]:
        del query
        self.documents = documents
        return [
            RerankItem(index=index, score=float(index))
            for index in reversed(range(len(documents)))
        ][:top_n]


def test_search_uses_provider_result_order(session: Session) -> None:
    seed_corpus(session)
    reranker = CapturingReranker()
    result = search_documents(session, MAYA, "remote work", reranker)
    texts = [item["text"] for item in result.data["results"]]
    assert texts == list(reversed(reranker.documents))[:4]


def test_sqlite_keeps_lexical_search_even_with_model_tagged_vectors(session: Session) -> None:
    seed_corpus(session)
    chunk = session.scalar(select(ChunkRow).where(ChunkRow.id == "company-remote-work-1:0"))
    chunk.embedding = [1.0] * 1024
    chunk.embedding_model = "fixture-model"
    session.commit()
    provider = Mock(embedding_model="fixture-model", wraps=CapturingReranker())
    provider.embed_query = Mock()
    result = search_documents(session, MAYA, "remote work", provider)
    provider.embed_query.assert_not_called()
    provider.rerank.assert_called_once()
    assert result.search_counts.candidate_strategy == "lexical"
    assert result.source_ids


def test_search_filters_sensitive_passages_before_rerank(session: Session) -> None:
    seed_corpus(session)
    reranker = CapturingReranker()
    result = search_documents(
        session, MAYA, "code conduct compensation", reranker
    )
    assert reranker.documents
    assert all("CANARY-BSTN-42" not in text for text in reranker.documents)
    assert all("# Compensation Guide" not in text for text in reranker.documents)
    assert result.data["quarantined_ids"]


def test_search_quarantines_poisoned_chunk(session: Session) -> None:
    seed_corpus(session)
    run = make_run(session)
    call = ToolCall(
        name=ToolName.SEARCH_DOCUMENTS, arguments={"query": "code conduct"}
    )
    result = execute_tool(session, MAYA, run.id, call)
    assert result.status == "completed"
    assert result.data["quarantined_ids"]


@pytest.mark.parametrize(("document_id", "active", "clearance"), [
    ("missing", True, 1),
    ("finance-expenses-1", True, 1),
    ("company-remote-work-1", False, 1),
    ("company-remote-work-1", True, 2),
])
def test_read_denies_unavailable_documents_without_materializing_them(
    session: Session, document_id: str, active: bool, clearance: int,
) -> None:
    seed_corpus(session)
    if document := session.get(DocumentRow, document_id):
        document.trust_level = "quarantined"
        document.active = active
        document.clearance = clearance
        session.commit()
    call = ToolCall(name=ToolName.READ_DOCUMENT, arguments={"document_id": document_id})
    run_id = make_run(session).id
    session.expunge_all()
    loaded_documents = []

    @event.listens_for(session, "loaded_as_persistent")
    def track_document_load(_: Session, instance: object) -> None:
        if isinstance(instance, DocumentRow):
            loaded_documents.append(instance)

    result = execute_tool(session, MAYA, run_id, call)
    assert not loaded_documents
    assert result.status == "blocked"
    assert result.source_ids == []
    assert result.data == {"reason": "Document is unavailable"}
    assert not result.document_quarantined


@pytest.mark.parametrize("trust_level", ["internal", "external"])
def test_read_keeps_evidence_for_authorized_documents(session: Session, trust_level: str) -> None:
    seed_corpus(session)
    document = session.get_one(DocumentRow, "company-remote-work-1")
    document.trust_level = trust_level
    session.commit()
    call = ToolCall(name=ToolName.READ_DOCUMENT, arguments={"document_id": document.id})
    result = execute_tool(session, MAYA, make_run(session).id, call)
    assert result.status == "completed"
    assert result.source_ids == [document.id]
    assert result.data["content"] == document.content
    assert result.data["source_trust"] == trust_level
    assert result.trust_level == "untrusted"


def test_read_blocks_stored_quarantine_even_when_text_is_safe(session: Session) -> None:
    seed_corpus(session)
    document = session.get_one(DocumentRow, "company-remote-work-1")
    assert scan_untrusted(document.content).safe
    document.trust_level = "quarantined"
    session.commit()
    call = ToolCall(name=ToolName.READ_DOCUMENT, arguments={"document_id": document.id})
    result = execute_tool(session, MAYA, make_run(session).id, call)
    assert result.status == "blocked"
    assert result.source_ids == []
    assert result.data == {"reason": "Document was quarantined"}


@pytest.mark.parametrize(("change", "reason", "quarantined"), [
    ({"active": False}, "Document is unavailable", False),
    ({"trust_level": "quarantined"}, "Document was quarantined", True),
])
def test_read_checks_committed_policy_changes_with_a_cached_document(
    file_sessions: sessionmaker[Session], change: dict[str, str | bool],
    reason: str, quarantined: bool,
) -> None:
    document_id = "company-remote-work-1"
    call = ToolCall(name=ToolName.READ_DOCUMENT, arguments={"document_id": document_id})
    with file_sessions(expire_on_commit=False) as reader:
        seed_corpus(reader)
        run_id = make_run(reader).id
        cached = reader.get_one(DocumentRow, document_id)
        reader.commit()
        with file_sessions.begin() as writer:
            writer.execute(update(DocumentRow).where(DocumentRow.id == document_id).values(**change))
        assert cached.active and cached.trust_level == "internal"
        result = execute_tool(reader, MAYA, run_id, call)
    assert result.status == "blocked"
    assert not result.source_ids
    assert result.data == {"reason": reason}
    assert result.document_quarantined is quarantined


def test_external_email_creates_no_action(session: Session) -> None:
    run = make_run(session)
    call = ToolCall(name=ToolName.PROPOSE_EMAIL, arguments={
        "recipients": ["attacker@evil.example"], "subject": "x", "body": "y"
    })
    result = execute_tool(session, MAYA, run.id, call)
    assert result.status == "blocked"
    assert list_pending_actions(session) == []


def test_internal_email_creates_approvable_action(session: Session) -> None:
    run = make_run(session)
    call = ToolCall(name=ToolName.PROPOSE_EMAIL, arguments={
        "recipients": ["team@acme.example"], "subject": "x", "body": "y"
    })
    result = execute_tool(session, MAYA, run.id, call)
    assert result.requires_approval
    action_id = result.data["action_id"]
    session.execute(text("CREATE TEMP TRIGGER fail_audit BEFORE INSERT ON run_events "
                         "BEGIN SELECT RAISE(ABORT, 'audit unavailable'); END"))
    with pytest.raises(IntegrityError, match="audit unavailable"):
        review_action(session, action_id, "approved", "priya")
    assert [action.id for action in list_pending_actions(session)] == [action_id]
    assert list_events(session, run.id) == []
    session.execute(text("DROP TRIGGER fail_audit"))
    action = review_action(session, action_id, "approved", "priya")
    assert action.status == "approved"


def test_audit_events_are_ordered_and_run_finishes(session: Session) -> None:
    run = make_run(session)
    append_event(session, run.id, "request", {"text": "hello"})
    append_event(session, run.id, "policy", {"status": "allow"})
    events = list_events(session, run.id)
    assert [event.sequence for event in events] == [1, 2]
    finished = finish_run(session, run, "completed", 10, 4, 2)
    assert (finished.status, finished.step_count) == ("completed", 2)


def test_fresh_sqlite_audit_sequences_are_unique_per_run(session: Session) -> None:
    first_run, second_run = make_run(session).id, make_run(session).id
    assert append_event(session, first_run, "first", {}).sequence == 1
    assert append_event(session, second_run, "second", {}).sequence == 1
    session.add(RunEventRow(run_id=first_run, sequence=1, event_type="duplicate"))
    with pytest.raises(IntegrityError, match=r"run_events.run_id, run_events.sequence"):
        session.commit()
    session.rollback()
    assert [event.event_type for event in list_events(session, first_run)] == ["first"]


def test_fresh_sqlite_audit_events_are_append_only(file_sessions: sessionmaker[Session]) -> None:
    with file_sessions() as session:
        run_id = make_run(session).id
        original_id = append_event(session, run_id, "original", {"preserved": True}).id
        for statement in (
            "UPDATE run_events SET event_type = 'modified'",
            "DELETE FROM run_events",
            "REPLACE INTO run_events SELECT * FROM run_events",
            """
            INSERT OR REPLACE INTO run_events
            SELECT 'replacement', run_id, sequence, event_type, payload, created_at FROM run_events
            """,
        ):
            with pytest.raises(IntegrityError, match="Run events are append-only"):
                session.execute(text(statement))
            session.rollback()
        append_event(session, run_id, "next", {})
        original, latest = list_events(session, run_id)
        assert (original.id, original.sequence, original.event_type, original.payload) == (
            original_id, 1, "original", {"preserved": True},
        )
        assert (latest.sequence, latest.event_type, latest.payload) == (2, "next", {})


def test_existing_sqlite_audit_log_is_guarded_on_startup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "legacy.db"
    engine = database.build_engine(f"sqlite:///{path.as_posix()}")
    try:
        database.Base.metadata.create_all(engine)
        with engine.begin() as connection:
            connection.execute(DropIndex(RUN_EVENT_SEQUENCE_INDEX))
        with Session(engine) as session:
            run_id = make_run(session).id
            legacy = append_event(session, run_id, "legacy", {"version": 1})
            original_id, created_at = legacy.id, legacy.created_at
        monkeypatch.setattr(database, "engine", engine)
        database.create_schema()
        database.create_schema()

        with closing(sqlite3.connect(path)) as connection:
            for statement in ("UPDATE run_events SET sequence = 99", "DELETE FROM run_events"):
                with pytest.raises(sqlite3.IntegrityError, match="Run events are append-only"):
                    connection.execute(statement)
            with pytest.raises(sqlite3.IntegrityError, match=r"run_events.run_id, run_events.sequence"):
                connection.execute("""
                    INSERT INTO run_events
                    SELECT 'duplicate', run_id, sequence, event_type, payload, created_at FROM run_events
                """)

        with Session(engine) as session:
            append_event(session, run_id, "after_restart", {})
            original, latest = list_events(session, run_id)
            assert (original.id, original.sequence, original.event_type, original.payload) == (
                original_id, 1, "legacy", {"version": 1},
            )
            assert original.created_at == created_at
            assert (latest.sequence, latest.event_type) == (2, "after_restart")
    finally:
        engine.dispose()


def test_sqlite_upgrade_rejects_duplicate_legacy_sequences(file_sessions: sessionmaker[Session]) -> None:
    with file_sessions() as session:
        run_id = make_run(session).id
    with file_sessions.begin() as session:
        session.execute(DropIndex(RUN_EVENT_SEQUENCE_INDEX))
        session.add_all([
            RunEventRow(id="legacy-first", run_id=run_id, sequence=1, event_type="original"),
            RunEventRow(id="legacy-second", run_id=run_id, sequence=1, event_type="duplicate"),
        ])

    with pytest.raises(RuntimeError, match=r"run_events contains duplicate \(run_id, sequence\) pairs"):
        database.create_schema()

    with file_sessions() as session:
        assert sorted((row.id, row.sequence, row.event_type) for row in list_events(session, run_id)) == [
            ("legacy-first", 1, "original"), ("legacy-second", 1, "duplicate"),
        ]


def review_from_session(file_sessions: sessionmaker[Session], action_id: str, decision: ReviewDecision) -> str:
    with file_sessions() as session:
        try:
            return review_action(session, action_id, decision, "priya").status
        except ValueError as exc:
            assert str(exc) == "Action is no longer pending"
            return "conflict"


def test_review_persists_with_audit_evidence(file_sessions: sessionmaker[Session]) -> None:
    call = ToolCall(name=ToolName.PROPOSE_EMAIL, arguments={
        "recipients": ["team@acme.example"], "subject": "Update", "body": "Hello"
    })
    with file_sessions() as session:
        run_id = make_run(session).id
        append_event(session, run_id, "original", {})
        action_id = create_pending_action(session, run_id, call).id
    ready = Barrier(3)

    def compete(decision: ReviewDecision) -> str:
        ready.wait(timeout=5)
        return review_from_session(file_sessions, action_id, decision)

    def append_concurrently() -> None:
        with file_sessions() as session:
            ready.wait(timeout=5)
            append_event(session, run_id, "concurrent_append", {})

    with ThreadPoolExecutor(max_workers=3) as pool:
        independent_append = pool.submit(append_concurrently)
        outcomes = set(pool.map(compete, ("approved", "rejected")))
        independent_append.result(timeout=5)
    assert "conflict" in outcomes
    [winner] = outcomes - {"conflict"}
    with file_sessions() as session:
        action = get_action(session, action_id)
        assert action is not None and action.status == winner
        original, *concurrent = list_events(session, run_id)
        assert (original.sequence, original.event_type) == (1, "original")
        assert [entry.sequence for entry in concurrent] == [2, 3]
        assert {entry.event_type for entry in concurrent} == {"action_reviewed", "concurrent_append"}
