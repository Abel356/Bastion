import json
from types import SimpleNamespace as NS

import cohere
import httpx
import pytest
from cohere.core.api_error import ApiError

from app.config import settings
from app.providers.base import (
    ChatProviderUnavailable,
    InvalidRerankResponse,
    QueryEmbeddingUnavailable,
    RerankRateLimited,
    RerankTimeout,
)
from app.providers.cohere import CohereProvider, InvalidDocumentEmbeddings


class FakeClient:
    def __init__(self) -> None:
        self.last_chat: dict = {}

    def chat(self, **kwargs):
        self.last_chat = kwargs
        citation = NS(start=0, end=4, text="fact", sources=[NS(id="doc-1")])
        message = NS(content=[NS(text="fact")], citations=[citation], tool_calls=[])
        usage = NS(tokens=NS(input_tokens=3, output_tokens=1))
        return NS(message=message, usage=usage, finish_reason="COMPLETE")


def test_document_embeddings_use_search_document() -> None:
    vector = [0.25] * 1024

    def embed(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v2/embed"
        body = json.loads(request.content)
        assert body["input_type"] == "search_document"
        assert body["texts"] == ["policy"]
        assert body["output_dimension"] == 1024
        assert body["embedding_types"] == ["float"]
        assert body["truncate"] == "NONE"
        assert request.extensions["timeout"] == {"connect": 15, "read": 15, "write": 15, "pool": 15}
        return httpx.Response(200, json={"id": "fixture", "embeddings": {"float": [vector]}})

    with httpx.Client(transport=httpx.MockTransport(embed)) as http_client:
        client = cohere.ClientV2("fixture-key", httpx_client=http_client)
        assert CohereProvider(client=client).embed_documents(["policy"]) == [vector]


def test_query_embeddings_use_search_query(monkeypatch: pytest.MonkeyPatch) -> None:
    vector = [0.25] * 1024

    def embed(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v2/embed"
        assert json.loads(request.content) == {
            "model": "fixture-model", "input_type": "search_query", "texts": ["policy"],
            "output_dimension": 1024, "embedding_types": ["float"],
        }
        assert request.extensions["timeout"] == {"connect": 5, "read": 5, "write": 5, "pool": 5}
        return httpx.Response(200, json={"id": "fixture", "embeddings": {"float": [vector]}})

    monkeypatch.setattr(settings, "cohere_embed_model", "fixture-model")
    with httpx.Client(transport=httpx.MockTransport(embed)) as http_client:
        provider = CohereProvider(client=cohere.ClientV2("fixture-key", httpx_client=http_client))
        monkeypatch.setattr(settings, "cohere_embed_model", "other-model")
        assert provider.embedding_model == "fixture-model"
        assert provider.embed_query("policy") == vector


@pytest.mark.parametrize("vectors", [
    None, [], [[0.25] * 1024] * 2, [[0.25] * 1023], [[0.0] * 1024],
    *[[[value] + [0.25] * 1023] for value in (True, "0.25", None, float("nan"), float("inf"), 1e39)],
])
def test_query_embeddings_reject_unusable_success_vectors(vectors: object) -> None:
    body = json.dumps({"id": "fixture", "embeddings": {"float": vectors}})
    transport = httpx.MockTransport(lambda request: httpx.Response(200, content=body))
    with httpx.Client(transport=transport) as http_client:
        provider = CohereProvider(client=cohere.ClientV2("fixture-key", httpx_client=http_client))
        with pytest.raises(QueryEmbeddingUnavailable):
            provider.embed_query("policy")


@pytest.mark.parametrize(("status", "expected_error"), [
    (None, QueryEmbeddingUnavailable), (408, QueryEmbeddingUnavailable),
    (429, QueryEmbeddingUnavailable), (504, QueryEmbeddingUnavailable),
    (401, ApiError), (403, ApiError),
])
def test_query_embedding_errors_do_not_retry(status: int | None, expected_error: type) -> None:
    attempts = []

    def embed(request: httpx.Request) -> httpx.Response:
        attempts.append(request)
        if status is None:
            raise httpx.ReadTimeout("fixture timeout", request=request)
        return httpx.Response(status, headers={"Retry-After": "60"}, json={"message": "fixture"})

    with httpx.Client(transport=httpx.MockTransport(embed)) as http_client:
        provider = CohereProvider(client=cohere.ClientV2("fixture-key", httpx_client=http_client))
        with pytest.raises(expected_error):
            provider.embed_query("policy")
    assert len(attempts) == 1


@pytest.mark.parametrize("vectors", [
    None,
    [],
    [[0.25] * 1024],
    [[0.25] * 1024, [0.25] * 1023],
    *[
        [[0.25] * 1024, [invalid] + [0.25] * 1023]
        for invalid in (True, "0.25", None, float("nan"), float("inf"), 1e39)
    ],
])
def test_document_embeddings_reject_any_invalid_vector_in_a_batch(vectors: object) -> None:
    body = json.dumps({"id": "fixture", "embeddings": {"float": vectors}})
    transport = httpx.MockTransport(lambda request: httpx.Response(200, content=body))
    with httpx.Client(transport=transport) as http_client:
        client = cohere.ClientV2("fixture-key", httpx_client=http_client)
        with pytest.raises(InvalidDocumentEmbeddings):
            CohereProvider(client=client).embed_documents(["policy", "guide"])


def test_rerank_maps_scores_and_indexes() -> None:
    def rerank(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v2/rerank"
        assert json.loads(request.content)["top_n"] == 2
        return httpx.Response(200, json={"results": [
            {"index": 1, "relevance_score": 0.9},
            {"index": 0, "relevance_score": 0.2},
        ]})

    with httpx.Client(transport=httpx.MockTransport(rerank)) as http_client:
        client = cohere.ClientV2("fixture-key", httpx_client=http_client)
        results = CohereProvider(client=client).rerank("query", ["a", "b"], 2)
    assert [(item.index, item.score) for item in results] == [(1, 0.9), (0, 0.2)]


@pytest.mark.parametrize("body", [
    b'{"results":[{"index":true,"relevance_score":1}]}',
    b'{"results":[{"index":0.9,"relevance_score":1}]}',
    b'{"results":[{"index":"0","relevance_score":1}]}',
    b'{"results":[{"relevance_score":1}]}',
    b'{"results":[4]}',
    b'{"results":null}',
    b'null',
    b'not JSON',
])
def test_rerank_reports_malformed_success_response(body: bytes) -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, content=body))
    with httpx.Client(transport=transport) as http_client:
        client = cohere.ClientV2("fixture-key", httpx_client=http_client)
        with pytest.raises(InvalidRerankResponse, match="Malformed Cohere rerank response"):
            CohereProvider(client=client).rerank("query", ["a"], 1)


@pytest.mark.parametrize("status", [401, 403, 503])
def test_rerank_preserves_other_http_failures(status: int) -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(status, json={}))
    with httpx.Client(transport=transport) as http_client:
        client = cohere.ClientV2("fixture-key", httpx_client=http_client)
        with pytest.raises(ApiError) as failure:
            CohereProvider(client=client).rerank("query", ["a"], 1)
        assert failure.value.status_code == status


@pytest.mark.parametrize(("status", "error", "message"), [
    (408, RerankTimeout, "Cohere rerank timed out"),
    (429, RerankRateLimited, "Cohere rerank was rate-limited"),
    (504, RerankTimeout, "Cohere rerank timed out"),
])
def test_rerank_reports_recoverable_http_errors_without_retry(
    status: int, error: type[Exception], message: str,
) -> None:
    requests = []

    def reject(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(status, headers={"Retry-After": "60"}, json={"message": "Provider error"})

    with httpx.Client(transport=httpx.MockTransport(reject)) as http_client:
        client = cohere.ClientV2("fixture-key", httpx_client=http_client)
        with pytest.raises(error, match=message):
            CohereProvider(client=client).rerank("query", ["a"], 1)
    assert len(requests) == 1


@pytest.mark.parametrize("error", [httpx.ConnectTimeout, httpx.ReadTimeout])
def test_rerank_bounds_and_normalizes_transport_timeouts(
    error: type[httpx.TimeoutException],
) -> None:
    def timeout(request: httpx.Request) -> httpx.Response:
        assert request.extensions["timeout"] == {"connect": 5, "read": 5, "write": 5, "pool": 5}
        raise error("fixture transport timeout", request=request)

    with httpx.Client(transport=httpx.MockTransport(timeout)) as http_client:
        client = cohere.ClientV2("fixture-key", httpx_client=http_client)
        with pytest.raises(RerankTimeout) as failure:
            CohereProvider(client=client).rerank("query", ["a"], 1)
    assert isinstance(failure.value.__cause__, error)


@pytest.mark.parametrize(("status", "expected_error"), [
    (None, ChatProviderUnavailable), (408, ChatProviderUnavailable),
    (429, ChatProviderUnavailable), (500, ChatProviderUnavailable),
    (503, ChatProviderUnavailable), (401, ApiError), (403, ApiError),
])
def test_chat_classifies_temporary_failures_without_retrying(
    status: int | None, expected_error: type[Exception],
) -> None:
    attempts = []

    def chat(request: httpx.Request) -> httpx.Response:
        attempts.append(request)
        assert request.url.path == "/v2/chat"
        assert request.extensions["timeout"]["read"] == 15
        if status is None:
            raise httpx.ReadTimeout("fixture timeout", request=request)
        return httpx.Response(status, headers={"Retry-After": "60"}, json={"message": "fixture"})

    with httpx.Client(transport=httpx.MockTransport(chat)) as http_client:
        provider = CohereProvider(client=cohere.ClientV2("fixture-key", httpx_client=http_client))
        with pytest.raises(expected_error):
            provider.chat([{"role": "user", "content": "Incident response"}])
    assert len(attempts) == 1


def test_chat_preserves_citations_and_usage() -> None:
    client = FakeClient()
    tools = [{"type": "function", "function": {"name": "search"}}]
    result = CohereProvider(client=client).chat([{"role": "user", "content": "hi"}], tools)
    assert result.text == "fact"
    assert result.citations[0].source_ids == ["doc-1"]
    assert (result.input_tokens, result.output_tokens) == (3, 1)
    assert client.last_chat["strict_tools"] is True
