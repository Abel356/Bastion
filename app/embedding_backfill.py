from itertools import batched

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.ingestion import CORPUS_ROOT, chunk_text, load_manifest, seed_chunk_id
from app.models import ChunkRow, DocumentRow
from app.providers.cohere import CohereProvider

BATCH_SIZE = 16


def _seeded_chunk_data() -> dict[str, tuple[str, int, str]]:
    expected = {}
    for item in load_manifest():
        document_id = item["id"]
        content = (CORPUS_ROOT / item["filename"]).read_text(encoding="utf-8")
        for ordinal, text in enumerate(chunk_text(content)):
            expected[seed_chunk_id(document_id, ordinal)] = (document_id, ordinal, text)
    return expected


def backfill_embeddings(session: Session, provider: CohereProvider) -> int:
    """Commit valid batches of missing embeddings for the bundled synthetic corpus."""
    expected = _seeded_chunk_data()
    missing = ChunkRow.embedding.is_(None)
    if session.get_bind().dialect.name == "sqlite":
        missing = or_(missing, func.json_type(ChunkRow.embedding) == "null")
    active = ChunkRow.document_id.in_(select(DocumentRow.id).where(DocumentRow.active))

    with session.begin():
        candidates = session.execute(
            select(ChunkRow.id, ChunkRow.document_id, ChunkRow.ordinal, ChunkRow.text)
            .where(ChunkRow.id.in_(expected), missing, active)
            .order_by(ChunkRow.id)
        ).all()
    chunks = [
        chunk for chunk in candidates
        if expected[chunk.id] == (chunk.document_id, chunk.ordinal, chunk.text)
    ]

    written = 0
    for batch in batched(chunks, BATCH_SIZE):
        vectors = provider.embed_documents([chunk.text for chunk in batch])
        with session.begin():
            connection = session.connection()
            for chunk, vector in zip(batch, vectors, strict=True):
                result = connection.execute(
                    update(ChunkRow)
                    .where(
                        ChunkRow.id == chunk.id,
                        ChunkRow.document_id == chunk.document_id,
                        ChunkRow.ordinal == chunk.ordinal,
                        ChunkRow.text == chunk.text,
                        missing,
                        active,
                    )
                    .values(embedding=vector)
                )
                written += result.rowcount
    return written
