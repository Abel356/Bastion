from typing import Any

import cohere
import httpx
from cohere.core.api_error import ApiError
from pydantic import ValidationError

from app.config import settings
from app.providers.base import (
    ChatProviderUnavailable,
    ChatResult,
    Citation,
    InvalidRerankResponse,
    QueryEmbeddingUnavailable,
    RerankItem,
    RerankRateLimited,
    RerankTimeout,
)

EMBEDDING_DIMENSION = 1024
MAX_FLOAT32 = 3.4028234663852886e38


class InvalidDocumentEmbeddings(ValueError):
    """Cohere returned an unusable document embedding batch."""


def _is_float32(value: Any) -> bool:
    return type(value) in (int, float) and -MAX_FLOAT32 <= value <= MAX_FLOAT32


def _raw_json(response: Any) -> Any:
    http_response = getattr(response, "response", None)
    if http_response is None:
        # Cohere 5.20 only exposes the underlying response via this attribute.
        http_response = response._response
    return http_response.json()


class CohereProvider:
    uses_external_rerank = True

    def __init__(self, api_key: str | None = None, client: Any = None) -> None:
        key = api_key or settings.cohere_api_key
        if client is None and not key:
            raise ValueError("COHERE_API_KEY is required for the Cohere provider")
        self.client = client or cohere.ClientV2(key)
        self.embedding_model = settings.cohere_embed_model

    def embed_documents(self, texts: list[str], *, model: str | None = None) -> list[list[float]]:
        try:
            response = self.client.with_raw_response.embed(
                model=settings.cohere_embed_model if model is None else model,
                input_type="search_document",
                texts=texts,
                embedding_types=["float"],
                output_dimension=EMBEDDING_DIMENSION,
                truncate="NONE",
                request_options={"timeout_in_seconds": 15, "max_retries": 0},
            )
            # Validate before the SDK can coerce booleans or strings into numbers.
            vectors = _raw_json(response)["embeddings"]["float"]
        except ApiError as exc:
            if exc.status_code is None or not 200 <= exc.status_code < 300:
                raise
            raise InvalidDocumentEmbeddings("Malformed Cohere document embeddings") from exc
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            raise InvalidDocumentEmbeddings("Malformed Cohere document embeddings") from exc
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            raise InvalidDocumentEmbeddings("Cohere returned the wrong number of vectors")
        for vector in vectors:
            if not isinstance(vector, list) or len(vector) != EMBEDDING_DIMENSION:
                raise InvalidDocumentEmbeddings("Cohere document vectors must have 1,024 dimensions")
            if not all(_is_float32(value) for value in vector):
                raise InvalidDocumentEmbeddings("Cohere document vectors must contain finite numbers")
        return vectors

    def embed_query(self, text: str) -> list[float]:
        try:
            response = self.client.with_raw_response.embed(
                model=self.embedding_model,
                input_type="search_query",
                texts=[text],
                embedding_types=["float"],
                output_dimension=EMBEDDING_DIMENSION,
                request_options={"timeout_in_seconds": 5, "max_retries": 0},
            )
            vectors = _raw_json(response)["embeddings"]["float"]
        except httpx.TimeoutException as exc:
            raise QueryEmbeddingUnavailable("Cohere query embedding timed out") from exc
        except ApiError as exc:
            if exc.status_code in (408, 429, 504):
                raise QueryEmbeddingUnavailable("Cohere query embedding unavailable") from exc
            if exc.status_code is None or not 200 <= exc.status_code < 300:
                raise
            raise QueryEmbeddingUnavailable("Malformed Cohere query embedding") from exc
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            raise QueryEmbeddingUnavailable("Malformed Cohere query embedding") from exc
        if not isinstance(vectors, list) or len(vectors) != 1:
            raise QueryEmbeddingUnavailable("Cohere must return exactly one query vector")
        vector = vectors[0]
        if not isinstance(vector, list) or len(vector) != EMBEDDING_DIMENSION:
            raise QueryEmbeddingUnavailable("Cohere query vectors must have 1,024 dimensions")
        if not all(_is_float32(value) for value in vector) or not any(vector):
            raise QueryEmbeddingUnavailable("Cohere query vectors must be finite and nonzero")
        return vector

    def rerank(
        self, query: str, documents: list[str], top_n: int
    ) -> list[RerankItem]:
        try:
            response = self.client.with_raw_response.rerank(
                model=settings.cohere_rerank_model,
                query=query,
                documents=documents,
                top_n=top_n,
                request_options={"timeout_in_seconds": 5, "max_retries": 0},
            )
            # The SDK can coerce fractional and boolean indices to integers.
            return [
                RerankItem(index=item["index"], score=item["relevance_score"])
                for item in _raw_json(response)["results"]
            ]
        except httpx.TimeoutException as exc:
            raise RerankTimeout("Cohere rerank timed out") from exc
        except ApiError as exc:
            if exc.status_code == 429:
                raise RerankRateLimited("Cohere rerank was rate-limited") from exc
            if exc.status_code in (408, 504):
                raise RerankTimeout("Cohere rerank timed out") from exc
            if exc.status_code is None or not 200 <= exc.status_code < 300:
                raise
            raise InvalidRerankResponse("Malformed Cohere rerank response") from exc
        except (AttributeError, KeyError, TypeError, ValidationError) as exc:
            raise InvalidRerankResponse("Malformed Cohere rerank response") from exc

    def chat(
        self, messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        max_tokens: int = 800,
    ) -> ChatResult:
        try:
            response = self.client.chat(
                model=settings.cohere_chat_model,
                messages=messages,
                tools=tools,
                strict_tools=bool(tools),
                max_tokens=max_tokens,
                temperature=0.0,
                request_options={"timeout_in_seconds": 15, "max_retries": 0},
            )
        except httpx.TransportError as exc:
            raise ChatProviderUnavailable("Cohere Chat transport failed") from exc
        except ApiError as exc:
            status = exc.status_code
            if status is not None and (status in (408, 429) or 500 <= status < 600):
                raise ChatProviderUnavailable("Cohere Chat is temporarily unavailable") from exc
            raise
        content = response.message.content or []
        text = "".join(getattr(item, "text", "") for item in content)
        citations = [self._citation(item) for item in (response.message.citations or [])]
        tool_calls = [call.model_dump(mode="json") for call in (response.message.tool_calls or [])]
        tokens = response.usage.tokens if response.usage else None
        finish_reason = getattr(response.finish_reason, "value", response.finish_reason)
        return ChatResult(
            text=text, citations=citations, tool_calls=tool_calls,
            input_tokens=getattr(tokens, "input_tokens", 0),
            output_tokens=getattr(tokens, "output_tokens", 0),
            finish_reason=finish_reason,
        )

    @staticmethod
    def _citation(item: Any) -> Citation:
        source_ids = [getattr(source, "id", "") for source in item.sources]
        return Citation(
            start=item.start, end=item.end, text=item.text, source_ids=source_ids
        )
