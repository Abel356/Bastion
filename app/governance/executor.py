from typing import Any

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.domain.document import DocumentLabel, TrustLevel
from app.domain.identity import Persona
from app.domain.policy import can_read
from app.governance.policy import PolicyStatus, decide_tool
from app.governance.scanner import scan_untrusted
from app.governance.tools import (
    ARGUMENT_MODELS,
    SearchCounts,
    ToolCall,
    ToolName,
    ToolResult,
)
from app.models import DocumentRow
from app.providers.base import (
    InvalidRerankResponse,
    ModelProvider,
    QueryEmbeddingUnavailable,
    RerankRateLimited,
    RerankTimeout,
)
from app.repositories.actions import create_pending_action
from app.repositories.documents import (
    has_authorized_vectors,
    retrieve_authorized,
    retrieve_authorized_vectors,
)
from app.retrieval import Chunk, lexical_score, rerank_chunks

LEXICAL_CANDIDATE_LIMIT = 6
VECTOR_CANDIDATE_LIMIT = 20
CONTEXT_PASSAGE_LIMIT = 4


def blocked(call: ToolCall, reason: str, status: str = "blocked") -> ToolResult:
    return ToolResult(name=call.name, status=status, data={"reason": reason})


def validate_arguments(call: ToolCall) -> dict[str, Any]:
    model = ARGUMENT_MODELS[call.name]
    validated = model.model_validate(call.arguments)
    return validated.model_dump()


def execute_tool(
    session: Session, persona: Persona, run_id: str, call: ToolCall,
    from_untrusted_content: bool = False, reranker: ModelProvider | None = None,
) -> ToolResult:
    decision = decide_tool(persona, call, from_untrusted_content)
    if decision.status is PolicyStatus.DENY:
        return blocked(call, decision.reason)
    try:
        arguments = validate_arguments(call)
    except ValidationError as exc:
        return blocked(call, str(exc), status="invalid")
    if call.name is ToolName.SEARCH_DOCUMENTS:
        return search_documents(session, persona, arguments["query"], reranker)
    if call.name is ToolName.READ_DOCUMENT:
        return read_document(session, persona, arguments["document_id"])
    action = create_pending_action(session, run_id, call)
    return ToolResult(
        name=call.name, status=PolicyStatus.APPROVAL.value,
        data={"action_id": action.id}, requires_approval=True
    )


def _vector_candidates(
    session: Session, persona: Persona, query: str, provider: ModelProvider | None,
) -> list[Chunk]:
    if provider is None or session.get_bind().dialect.name != "postgresql":
        return []
    model = getattr(provider, "embedding_model", None)
    if not isinstance(model, str) or not model.strip() or not has_authorized_vectors(session, persona, model):
        return []
    try:
        embedding = provider.embed_query(query)
    except QueryEmbeddingUnavailable:
        return []
    return retrieve_authorized_vectors(session, persona, model, embedding, VECTOR_CANDIDATE_LIMIT)


def search_documents(
    session: Session, persona: Persona, query: str,
    reranker: ModelProvider | None = None,
) -> ToolResult:
    chunks = _vector_candidates(session, persona, query, reranker)
    candidate_strategy = "vector" if chunks else "lexical"
    if not chunks:
        ranked = retrieve_authorized(session, persona, query, limit=LEXICAL_CANDIDATE_LIMIT)
        chunks = [chunk for chunk in ranked if lexical_score(query, chunk) > 0]
    safe_chunks = []
    blocked_ids = []
    for chunk in chunks:
        if chunk.label.trust_level is TrustLevel.QUARANTINED or not scan_untrusted(chunk.text).safe:
            blocked_ids.append(chunk.id)
        else:
            safe_chunks.append(chunk)
    selected_chunks = safe_chunks[:CONTEXT_PASSAGE_LIMIT]
    rerank_fallback_reason = None
    if reranker is not None:
        try:
            selected_chunks = rerank_chunks(query, safe_chunks, reranker, CONTEXT_PASSAGE_LIMIT)
        except RerankRateLimited:
            rerank_fallback_reason = "rate_limited"
        except RerankTimeout:
            rerank_fallback_reason = "timeout"
        except InvalidRerankResponse:
            rerank_fallback_reason = "invalid_response"
    data = {
        "results": [
            {"id": chunk.id, "text": chunk.text, "document_id": chunk.label.id,
             "department": chunk.label.department, "clearance": chunk.label.clearance,
             "trust_level": chunk.label.trust_level.value}
            for chunk in selected_chunks
        ],
        "quarantined_ids": blocked_ids,
    }
    return ToolResult(
        name=ToolName.SEARCH_DOCUMENTS, status="completed", data=data,
        source_ids=[chunk.id for chunk in selected_chunks],
        trust_level="untrusted",
        search_counts=SearchCounts(
            candidate_strategy=candidate_strategy,
            authorized_candidate_count=len(chunks),
            rerank_candidate_count=len(safe_chunks) if reranker is not None else 0,
            rerank_fallback_reason=rerank_fallback_reason,
        ),
    )


def read_document(
    session: Session, persona: Persona, document_id: str
) -> ToolResult:
    document = session.get(DocumentRow, document_id)
    if document is None:
        return blocked(
            ToolCall(name=ToolName.READ_DOCUMENT), "Document is unavailable"
        )
    label = DocumentLabel(
        id=document.id, department=document.department,
        clearance=document.clearance,
        trust_level=TrustLevel(document.trust_level), active=document.active
    )
    if not can_read(persona, label):
        return blocked(
            ToolCall(name=ToolName.READ_DOCUMENT), "Document is unavailable"
        )
    if label.trust_level is TrustLevel.QUARANTINED or not scan_untrusted(document.content).safe:
        return ToolResult(
            name=ToolName.READ_DOCUMENT, status="blocked",
            data={"reason": "Document was quarantined"}, document_quarantined=True,
        )
    return ToolResult(
        name=ToolName.READ_DOCUMENT, status="completed",
        data={"document_id": document.id, "content": document.content,
              "department": document.department, "clearance": document.clearance,
              "source_trust": document.trust_level},
        source_ids=[document.id], trust_level="untrusted"
    )
