import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager

import cohere
import httpx
import pytest
from sqlalchemy import null, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app import database, embedding_backfill
from app.embedding_backfill import (
    BATCH_SIZE,
    EmbeddingProvenanceError,
    backfill_embeddings,
)
from app.ingestion import seed_corpus
from app.models import ChunkRow, DocumentRow
from app.providers.cohere import CohereProvider


@contextmanager
def _provider(handler: Callable[[httpx.Request], httpx.Response]) -> Iterator[CohereProvider]:
    with httpx.Client(transport=httpx.MockTransport(handler)) as transport:
        yield CohereProvider(client=cohere.ClientV2("fixture-key", httpx_client=transport))


def _embedding_response(vectors: list[list[float]]) -> httpx.Response:
    return httpx.Response(200, json={"id": "fixture", "embeddings": {"float": vectors}})


@pytest.mark.parametrize("model", ["", " ", " embed-v4.0", "embed-v4.0\n"])
def test_backfill_requires_an_explicit_model_id(
    session: Session, monkeypatch: pytest.MonkeyPatch, model: str,
) -> None:
    monkeypatch.setattr(embedding_backfill.settings, "cohere_embed_model", model)

    def embed(_: httpx.Request) -> httpx.Response:
        pytest.fail("The command requested embeddings with an invalid model ID")

    with _provider(embed) as provider, pytest.raises(EmbeddingProvenanceError, match="nonempty model ID"):
        backfill_embeddings(session, provider)


def test_schema_upgrade_preserves_the_vector_without_inventing_a_model(
    file_sessions: sessionmaker[Session],
) -> None:
    legacy_vector = [0.5] * 1024
    with file_sessions() as session:
        seed_corpus(session)
        chunk = session.scalar(select(ChunkRow).order_by(ChunkRow.id).limit(1))
        chunk_id = chunk.id
        chunk.embedding = legacy_vector
        session.commit()
        session.execute(text("ALTER TABLE chunks DROP COLUMN embedding_model"))
        session.commit()

    database.create_schema()
    database.create_schema()
    with file_sessions() as session:
        chunk = session.get(ChunkRow, chunk_id)
        assert chunk.embedding == legacy_vector
        assert chunk.embedding_model is None


def test_backfill_preserves_source_ids_and_skips_completed_chunks(
    file_sessions: sessionmaker[Session],
) -> None:
    existing = [0.5] * 1024
    with file_sessions() as session:
        seed_corpus(session)
        sources = session.execute(select(ChunkRow.id, ChunkRow.text).order_by(ChunkRow.id)).all()
        session.execute(update(ChunkRow).where(ChunkRow.id == sources[0].id).values(
            embedding=existing, embedding_model=embedding_backfill.settings.cohere_embed_model,
        ))
        session.execute(update(ChunkRow).where(ChunkRow.id == sources[1].id).values(embedding=None))
        session.execute(update(ChunkRow).where(ChunkRow.id == sources[2].id).values(embedding=null()))
        session.commit()

    sent = []

    def embed(request: httpx.Request) -> httpx.Response:
        texts = json.loads(request.content)["texts"]
        sent.extend(texts)
        assert 0 < len(texts) <= BATCH_SIZE
        start = len(sent) - len(texts) + 1
        return _embedding_response([[index / 100] * 1024 for index in range(start, len(sent) + 1)])

    with _provider(embed) as provider:
        with file_sessions() as session:
            assert backfill_embeddings(session, provider) == len(sources) - 1
        with file_sessions() as session:
            assert backfill_embeddings(session, provider) == 0
            chunks = session.scalars(select(ChunkRow).order_by(ChunkRow.id)).all()
            assert [(chunk.id, chunk.text) for chunk in chunks] == sources
            assert chunks[0].embedding == existing
            assert [chunk.embedding for chunk in chunks[1:]] == [
                [index / 100] * 1024 for index in range(1, len(sources))
            ]
    assert sent == [source.text for source in sources[1:]]


@pytest.mark.parametrize(("tag", "active", "message"), [
    (None, True, "lack model provenance"),
    ("", True, "lack model provenance"),
    ("embed-different-fixture", True, "conflict with COHERE_EMBED_MODEL"),
    ("embed-different-fixture", False, "conflict with COHERE_EMBED_MODEL"),
])
def test_command_refuses_incompatible_vectors_before_http_or_writes(
    file_sessions: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tag: str | None,
    active: bool,
    message: str,
) -> None:
    snapshot = select(ChunkRow.id, ChunkRow.embedding, ChunkRow.embedding_model).order_by(ChunkRow.id)
    with file_sessions() as session:
        seed_corpus(session)
        chunk = session.scalar(select(ChunkRow).order_by(ChunkRow.id).limit(1))
        chunk.embedding = [0.5] * 1024
        chunk.embedding_model = tag
        session.get(DocumentRow, chunk.document_id).active = active
        session.commit()
        original = session.execute(snapshot).all()

    def embed(_: httpx.Request) -> httpx.Response:
        pytest.fail("The command requested embeddings despite incompatible provenance")

    monkeypatch.setattr(embedding_backfill, "SessionLocal", file_sessions)
    monkeypatch.setattr(embedding_backfill.settings, "cohere_api_key", "fixture-key")
    monkeypatch.setattr(embedding_backfill.settings, "cohere_embed_model", "embed-configured-fixture")
    with _provider(embed) as provider:
        monkeypatch.setattr(embedding_backfill, "CohereProvider", lambda: provider)
        assert embedding_backfill.main([]) == 1
    assert message in capsys.readouterr().err
    with file_sessions() as session:
        assert session.execute(snapshot).all() == original


@pytest.mark.parametrize(("status", "message"), [
    (200, "must have 1,024 dimensions"),
    (429, "Cohere Embed failed (HTTP 429)"),
])
def test_failed_backfill_batch_can_be_retried_through_command(
    file_sessions: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    status: int,
    message: str,
) -> None:
    with file_sessions() as session:
        seed_corpus(session)

    requests = []
    model = "embed-compatibility-fixture"

    def embed(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["model"] == model
        texts = body["texts"]
        requests.append(texts)
        vectors = [[0.25] * 1024 for _ in texts]
        if len(requests) == 2:
            if status == 429:
                return httpx.Response(429, json={"message": "private fixture detail"})
            vectors[-1].pop()
        return _embedding_response(vectors)

    monkeypatch.setattr(embedding_backfill, "SessionLocal", file_sessions)
    monkeypatch.setattr(embedding_backfill.settings, "cohere_api_key", "fixture-key")
    monkeypatch.setattr(embedding_backfill.settings, "cohere_embed_model", model)
    with _provider(embed) as provider:
        monkeypatch.setattr(embedding_backfill, "CohereProvider", lambda: provider)
        assert embedding_backfill.main([]) == 1
        error = capsys.readouterr().err
        assert message in error
        assert "private fixture detail" not in error
        assert len(requests) == 2
        with file_sessions() as session:
            chunks = session.scalars(select(ChunkRow).order_by(ChunkRow.id)).all()
            assert [chunk.text for chunk in chunks if chunk.embedding is not None] == requests[0]
            remaining = [chunk.text for chunk in chunks if chunk.embedding is None]

        assert embedding_backfill.main([]) == 0
        assert f"for {len(remaining)} seeded chunks" in capsys.readouterr().out
        assert requests[2] == requests[1]
        assert [text for batch in requests[2:] for text in batch] == remaining
        with file_sessions() as session:
            assert all(session.scalars(select(ChunkRow.embedding)))
            assert set(session.scalars(select(ChunkRow.embedding_model))) == {model}


def test_backfill_sends_only_active_unmodified_seed_chunks(
    file_sessions: sessionmaker[Session],
) -> None:
    with file_sessions() as session:
        seed_corpus(session)
        chunks = session.scalars(select(ChunkRow).order_by(ChunkRow.id)).all()
        revoked, modified, *eligible = chunks
        session.get(DocumentRow, revoked.document_id).active = False
        modified.text = "private database content replacing a seed chunk"
        added = ChunkRow(
            id="extra-chunk", document_id=modified.document_id,
            ordinal=10, text="private database content added to a seed document",
            embedding=[0.75] * 1024, embedding_model="embed-unrelated-fixture",
        )
        session.add(added)
        expected_texts = [chunk.text for chunk in eligible if chunk.document_id != revoked.document_id]
        session.commit()

    sent = []

    def embed(request: httpx.Request) -> httpx.Response:
        texts = json.loads(request.content)["texts"]
        sent.extend(texts)
        return _embedding_response([[0.25] * 1024 for _ in texts])

    with _provider(embed) as provider, file_sessions() as session:
        assert backfill_embeddings(session, provider) == len(expected_texts)
        extra = session.get(ChunkRow, "extra-chunk")
        assert extra.embedding == [0.75] * 1024
        assert extra.embedding_model == "embed-unrelated-fixture"
    assert sent == expected_texts


def test_backfill_discards_vectors_for_rows_changed_during_request(
    file_sessions: sessionmaker[Session],
) -> None:
    with file_sessions() as session:
        seed_corpus(session)
        ids = session.scalars(select(ChunkRow.id).order_by(ChunkRow.id)).all()
    concurrent_embedding = [0.75] * 1024
    first_request = True

    def embed(request: httpx.Request) -> httpx.Response:
        nonlocal first_request
        if first_request:
            first_request = False
            with file_sessions.begin() as session:
                completed = session.get(ChunkRow, ids[0])
                completed.embedding = concurrent_embedding
                completed.embedding_model = embedding_backfill.settings.cohere_embed_model
                session.get(ChunkRow, ids[1]).text = "text changed during the request"
                revoked = session.get(ChunkRow, ids[2])
                session.get(DocumentRow, revoked.document_id).active = False
        texts = json.loads(request.content)["texts"]
        return _embedding_response([[0.25] * 1024 for _ in texts])

    with _provider(embed) as provider, file_sessions() as session:
        assert backfill_embeddings(session, provider) == len(ids) - 3
        assert session.get(ChunkRow, ids[0]).embedding == concurrent_embedding
        assert session.get(ChunkRow, ids[1]).embedding is None
        assert session.get(ChunkRow, ids[2]).embedding is None


def test_overlapping_backfills_with_different_models_cannot_mix_vectors(
    file_sessions: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch,
) -> None:
    with file_sessions() as session:
        seed_corpus(session)
        expected_count = len(session.scalars(select(ChunkRow.id)).all())

    def winning_embed(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["model"] == "embed-winner-fixture"
        return _embedding_response([[0.75] * 1024 for _ in body["texts"]])

    losing_batches = []

    def losing_embed(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        losing_batches.append(body["model"])
        with monkeypatch.context() as winner_settings:
            winner_settings.setattr(embedding_backfill.settings, "cohere_embed_model", "embed-winner-fixture")
            with _provider(winning_embed) as winner, file_sessions() as session:
                assert backfill_embeddings(session, winner) == expected_count
        return _embedding_response([[0.25] * 1024 for _ in body["texts"]])

    monkeypatch.setattr(embedding_backfill.settings, "cohere_embed_model", "embed-loser-fixture")
    with (
        _provider(losing_embed) as loser,
        file_sessions() as session,
        pytest.raises(EmbeddingProvenanceError, match="conflict with COHERE_EMBED_MODEL"),
    ):
        backfill_embeddings(session, loser)

    assert losing_batches == ["embed-loser-fixture"]
    with file_sessions() as session:
        rows = session.execute(select(ChunkRow.embedding, ChunkRow.embedding_model)).all()
        assert rows == [([0.75] * 1024, "embed-winner-fixture")] * expected_count


def test_database_failure_rolls_back_only_the_current_batch(
    file_sessions: sessionmaker[Session],
) -> None:
    with file_sessions() as session:
        seed_corpus(session)
        ids = session.scalars(select(ChunkRow.id).order_by(ChunkRow.id)).all()
        session.execute(text(f"""
            CREATE TRIGGER reject_embedding BEFORE UPDATE ON chunks
            WHEN OLD.id = (SELECT id FROM chunks ORDER BY id LIMIT 1 OFFSET {BATCH_SIZE + 1})
            BEGIN SELECT RAISE(ABORT, 'fixture database error'); END
        """))
        session.commit()

    def embed(request: httpx.Request) -> httpx.Response:
        texts = json.loads(request.content)["texts"]
        return _embedding_response([[0.25] * 1024 for _ in texts])

    with _provider(embed) as provider, file_sessions() as session:
        with pytest.raises(IntegrityError, match="fixture database error"):
            backfill_embeddings(session, provider)
        rows = session.execute(
            select(ChunkRow.id, ChunkRow.embedding, ChunkRow.embedding_model).order_by(ChunkRow.id)
        ).all()
        for index, (chunk_id, vector, model) in enumerate(rows):
            assert chunk_id == ids[index]
            if index < BATCH_SIZE:
                assert vector == [0.25] * 1024
                assert model == embedding_backfill.settings.cohere_embed_model
            else:
                assert vector is None
                assert model is None
