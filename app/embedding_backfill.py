import argparse
import sys
from itertools import batched

import httpx
from cohere.core.api_error import ApiError
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.config import settings
from app.database import SessionLocal
from app.ingestion import CORPUS_ROOT, chunk_text, load_manifest, seed_chunk_id
from app.models import ChunkRow, DocumentRow
from app.providers.cohere import CohereProvider, InvalidDocumentEmbeddings

BATCH_SIZE = 16


class EmbeddingProvenanceError(ValueError):
    """Stored corpus embeddings cannot be used with the configured model."""


def _seeded_chunk_data() -> dict[str, tuple[str, int, str]]:
    expected = {}
    for item in load_manifest():
        document_id = item["id"]
        content = (CORPUS_ROOT / item["filename"]).read_text(encoding="utf-8")
        for ordinal, text in enumerate(chunk_text(content)):
            expected[seed_chunk_id(document_id, ordinal)] = (document_id, ordinal, text)
    return expected


def _check_provenance(session: Session, stored: ColumnElement[bool], model: str) -> None:
    tag = ChunkRow.embedding_model
    conflict = session.execute(
        select(tag).where(stored, or_(tag.is_(None), tag == "", tag != model)).limit(1)
    ).first()
    if conflict is None:
        return
    if not conflict.embedding_model:
        raise EmbeddingProvenanceError(
            "Existing seeded embeddings lack model provenance. Initialize a clean database before backfilling."
        )
    raise EmbeddingProvenanceError(
        "Existing seeded embeddings conflict with COHERE_EMBED_MODEL. "
        "Use the original model or initialize a clean database."
    )


def backfill_embeddings(session: Session, provider: CohereProvider) -> int:
    """Commit valid batches of missing embeddings for the bundled synthetic corpus."""
    model = settings.cohere_embed_model
    if not model or model != model.strip():
        raise EmbeddingProvenanceError("COHERE_EMBED_MODEL must be a nonempty model ID without surrounding whitespace.")
    expected = _seeded_chunk_data()
    dialect = session.get_bind().dialect.name
    missing = ChunkRow.embedding.is_(None)
    if dialect == "sqlite":
        missing = or_(missing, func.json_type(ChunkRow.embedding) == "null")
    seeded = ChunkRow.id.in_(expected)
    stored = seeded & ~missing
    active = ChunkRow.document_id.in_(select(DocumentRow.id).where(DocumentRow.active))

    with session.begin():
        _check_provenance(session, stored, model)
        candidates = session.execute(
            select(ChunkRow.id, ChunkRow.document_id, ChunkRow.ordinal, ChunkRow.text)
            .where(seeded, missing, active)
            .order_by(ChunkRow.id)
        ).all()
    chunks = [
        chunk for chunk in candidates
        if expected[chunk.id] == (chunk.document_id, chunk.ordinal, chunk.text)
    ]

    written = 0
    for batch_number, batch in enumerate(batched(chunks, BATCH_SIZE)):
        if batch_number:
            with session.begin():
                _check_provenance(session, stored, model)
        vectors = provider.embed_documents([chunk.text for chunk in batch], model=model)
        with session.begin():
            connection = session.connection()
            # Serialize the provenance check and writes without holding a lock during HTTP.
            if dialect == "sqlite":
                connection.exec_driver_sql("BEGIN IMMEDIATE")
            elif dialect == "postgresql":
                connection.exec_driver_sql("LOCK TABLE chunks IN SHARE ROW EXCLUSIVE MODE")
            _check_provenance(session, stored, model)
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
                    .values(embedding=vector, embedding_model=model)
                )
                written += result.rowcount
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(
        "Fill missing embeddings for Bastion's seeded synthetic corpus using Cohere."
    ))
    parser.parse_args(argv)
    if not settings.cohere_api_key:
        parser.error("COHERE_API_KEY is required")

    try:
        with SessionLocal() as session:
            written = backfill_embeddings(session, CohereProvider())
    except EmbeddingProvenanceError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except InvalidDocumentEmbeddings as exc:
        message = str(exc)
    except ApiError as exc:
        message = f"Cohere Embed failed (HTTP {exc.status_code})" if exc.status_code else "Cohere Embed failed"
    except httpx.RequestError:
        message = "Could not complete the Cohere Embed request"
    except SQLAlchemyError:
        message = "Could not save embeddings. Check DATABASE_URL and initialize the Bastion database"
    except OSError:
        message = "Could not read the synthetic corpus. Run from a Bastion source checkout"
    else:
        print(f"Stored Cohere embeddings for {written} seeded chunks.")
        return 0

    print(f"{message}. Completed batches are saved. Retry with the same settings.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
