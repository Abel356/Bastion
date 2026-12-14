from typing import Any, Protocol

from pydantic import BaseModel, Field


def estimate_input_tokens(messages: list[dict[str, Any]]) -> int:
    return len(str(messages).split())


class QueryEmbeddingUnavailable(ValueError):
    """Query embedding failed in a way that permits lexical search."""


class ChatProviderUnavailable(RuntimeError):
    """The chat provider could not complete a request due to temporary unavailability."""


class InvalidRerankResponse(ValueError):
    """The provider returned a ranking that cannot be used."""


class RerankTimeout(TimeoutError):
    """The provider timed out while ranking candidates."""


class RerankRateLimited(RuntimeError):
    """The provider rate-limited the ranking request."""


class RerankItem(BaseModel):
    index: int = Field(strict=True)
    score: float


class Citation(BaseModel):
    start: int
    end: int
    text: str
    source_ids: list[str] = Field(default_factory=list)


class ChatResult(BaseModel):
    text: str = ""
    citations: list[Citation] = Field(default_factory=list)
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    finish_reason: str | None = None


class ModelProvider(Protocol):
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        ...

    def embed_query(self, text: str) -> list[float]:
        ...

    def rerank(
        self, query: str, documents: list[str], top_n: int
    ) -> list[RerankItem]:
        ...

    def chat(
        self, messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        max_tokens: int = 800,
    ) -> ChatResult:
        ...
