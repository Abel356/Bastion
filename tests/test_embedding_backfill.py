import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager

import cohere
import httpx
from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from app.embedding_backfill import BATCH_SIZE, backfill_embeddings
from app.ingestion import seed_corpus
from app.models import ChunkRow
from app.providers.cohere import CohereProvider


@contextmanager
def _provider(handler: Callable[[httpx.Request], httpx.Response]) -> Iterator[CohereProvider]:
    with httpx.Client(transport=httpx.MockTransport(handler)) as transport:
        yield CohereProvider(client=cohere.ClientV2("fixture-key", httpx_client=transport))


def _embedding_response(vectors: list[list[float]]) -> httpx.Response:
    return httpx.Response(200, json={"id": "fixture", "embeddings": {"float": vectors}})


def test_backfill_preserves_source_ids_and_skips_completed_chunks(
    file_sessions: sessionmaker[Session],
) -> None:
    existing = [0.5] * 1024
    with file_sessions() as session:
        seed_corpus(session)
        sources = session.execute(select(ChunkRow.id, ChunkRow.text).order_by(ChunkRow.id)).all()
        session.execute(update(ChunkRow).where(ChunkRow.id == sources[0].id).values(embedding=existing))
        session.execute(update(ChunkRow).where(ChunkRow.id == sources[1].id).values(embedding=None))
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
