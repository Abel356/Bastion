from sqlalchemy import ColumnElement, Select, func, or_, select
from sqlalchemy.orm import Session, defer

from app.domain.document import DocumentLabel, TrustLevel
from app.domain.identity import Persona
from app.models import ChunkRow, DocumentRow
from app.retrieval import Chunk, retrieve


def _document_access_predicates(persona: Persona) -> tuple[ColumnElement[bool], ...]:
    return (
        DocumentRow.active.is_(True),
        DocumentRow.clearance <= persona.clearance,
        or_(
            DocumentRow.department == "Company",
            DocumentRow.department.in_(tuple(persona.departments)),
        ),
    )


def authorized_chunk_statement(persona: Persona) -> Select:
    statement = select(ChunkRow, DocumentRow).join(
        DocumentRow, ChunkRow.document_id == DocumentRow.id
    )
    return statement.where(*_document_access_predicates(persona)).order_by(
        DocumentRow.id, ChunkRow.ordinal
    )


def get_authorized_document(session: Session, persona: Persona, document_id: str) -> DocumentRow | None:
    statement = (
        select(DocumentRow)
        .where(DocumentRow.id == document_id, *_document_access_predicates(persona))
        .execution_options(populate_existing=True)
    )
    return session.scalars(statement).one_or_none()


def row_to_chunk(chunk: ChunkRow, document: DocumentRow) -> Chunk:
    label = DocumentLabel(
        id=document.id,
        department=document.department,
        clearance=document.clearance,
        trust_level=TrustLevel(document.trust_level),
        active=document.active,
    )
    return Chunk(id=chunk.id, text=chunk.text, label=label)


def list_authorized_chunks(session: Session, persona: Persona) -> list[Chunk]:
    rows = session.execute(authorized_chunk_statement(persona)).all()
    return [row_to_chunk(chunk, document) for chunk, document in rows]


def _matching_vectors(persona: Persona, model: str) -> Select:
    return authorized_chunk_statement(persona).where(
        ChunkRow.embedding_model == model,
        ChunkRow.embedding.is_not(None),
        func.vector_norm(ChunkRow.embedding) > 0,
    )


def has_authorized_vectors(session: Session, persona: Persona, model: str) -> bool:
    matching = _matching_vectors(persona, model).with_only_columns(ChunkRow.id).order_by(None)
    return bool(session.scalar(select(matching.exists())))


def retrieve_authorized_vectors(
    session: Session, persona: Persona, model: str, embedding: list[float], limit: int,
) -> list[Chunk]:
    statement = (
        _matching_vectors(persona, model)
        .order_by(None)
        .order_by(ChunkRow.embedding.cosine_distance(embedding), DocumentRow.id, ChunkRow.ordinal, ChunkRow.id)
        .options(defer(ChunkRow.embedding))
        .limit(limit)
    )
    return [row_to_chunk(chunk, document) for chunk, document in session.execute(statement)]


def retrieve_authorized(
    session: Session, persona: Persona, query: str, limit: int = 4
) -> list[Chunk]:
    chunks = list_authorized_chunks(session, persona)
    return retrieve(persona, query, chunks, limit)
