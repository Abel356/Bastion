import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import cohere
import httpx
import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import app.api.chat as chat_api
from app.api import chat_limit
from app.config import settings
from app.database import get_session
from app.governance.tools import ToolCall, ToolName
from app.ingestion import seed_corpus
from app.main import app
from app.models import AgentRunRow, DocumentRow, UsageWindowRow
from app.personas import MAYA
from app.providers.cohere import CohereProvider
from app.providers.local import LocalProvider
from app.repositories.actions import create_pending_action
from app.repositories.audit import append_event, start_run


@pytest.fixture
def api_client(session: Session) -> Iterator[TestClient]:
    def override_session() -> Iterator[Session]:
        with Session(session.get_bind(), expire_on_commit=False) as request_session:
            yield request_session

    app.dependency_overrides[get_session] = override_session
    client = TestClient(app, client=("192.0.2.10", 50000))
    yield client
    app.dependency_overrides.clear()


def select(client: TestClient, persona_id: str) -> None:
    response = client.post(f"/api/session/{persona_id}")
    assert response.status_code == 200


def test_chat_requires_session(api_client: TestClient) -> None:
    response = api_client.post("/api/chat", json={"message": "Hello"})
    assert response.status_code == 401


def test_chat_runs_with_selected_persona(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(chat_api, "get_provider", LocalProvider)
    select(api_client, "maya")
    response = api_client.post("/api/chat", json={"message": "Hello"})
    assert response.status_code == 200
    assert response.json()["status"] == "completed"
    assert response.json()["answer"].startswith("Offline demo response:")


@pytest.mark.parametrize(("upstream_status", "failure_code"), [
    (503, "chat_provider_unavailable"), (401, None),
])
def test_cohere_failure_remains_one_audited_chat_attempt(
    api_client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch,
    upstream_status: int, failure_code: str | None,
) -> None:
    upstream = httpx.MockTransport(
        lambda request: httpx.Response(upstream_status, json={"message": "private upstream error"})
    )
    select(api_client, "maya")
    with httpx.Client(transport=upstream) as http_client:
        provider = CohereProvider(client=cohere.ClientV2("fixture-key", httpx_client=http_client))
        monkeypatch.setattr(chat_api, "get_provider", lambda: provider)
        response = api_client.post("/api/chat", json={"message": "What is the incident response policy?"})

    assert response.status_code == 200
    assert "private upstream error" not in response.text
    result = response.json()
    assert (result["status"], result["failure_code"], result["answer"]) == ("failed", failure_code, None)
    assert result["citations"] == []
    [run] = session.query(AgentRunRow).all()
    assert (run.id, run.status) == (result["run_id"], "failed")
    select(api_client, "priya")
    events = api_client.get(f"/api/audit/runs/{run.id}/events").json()
    assert [event["event_type"] for event in events] == ["request_received", "run_failed"]
    assert events[-1]["payload"].get("failure_code") == failure_code


def test_chat_validates_message_length(api_client: TestClient) -> None:
    select(api_client, "maya")
    response = api_client.post("/api/chat", json={"message": ""})
    assert response.status_code == 422


def test_chat_session_limit_rejects_before_model_work_and_resets_on_window_boundary(
    api_client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(chat_limit.settings, "chat_session_requests_per_minute", 1)
    clock = Mock(return_value=119.2)
    monkeypatch.setattr(chat_limit, "time", clock)
    provider = Mock(side_effect=LocalProvider)
    monkeypatch.setattr(chat_api, "get_provider", provider)
    select(api_client, "maya")

    assert api_client.post("/api/chat", json={"message": "Hello"}).status_code == 200
    limited = api_client.post("/api/chat", json={"message": "Again"})
    assert limited.status_code == 429
    assert limited.headers["Retry-After"] == "1"
    assert limited.json() == {"detail": "Chat request limit reached"}
    provider.assert_called_once_with()
    assert session.query(AgentRunRow).count() == 1
    session.rollback()

    clock.return_value = 120
    assert api_client.post("/api/chat", json={"message": "New window"}).status_code == 200
    assert provider.call_count == 2


def test_switching_personas_does_not_reset_the_client_ip_limit(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(chat_limit.settings, "chat_session_requests_per_minute", 1)
    monkeypatch.setattr(chat_limit.settings, "chat_ip_requests_per_minute", 2)
    monkeypatch.setattr(chat_limit, "time", lambda: 60)
    monkeypatch.setattr(chat_api, "get_provider", LocalProvider)
    for persona in ("maya", "jonah"):
        select(api_client, persona)
        assert api_client.post("/api/chat", json={"message": "Hello"}).status_code == 200

    select(api_client, "priya")
    response = api_client.post("/api/chat", json={"message": "Same IP"})
    assert response.status_code == 429
    assert response.headers["Retry-After"] == "60"

    other = TestClient(app, client=("192.0.2.11", 50000), cookies=api_client.cookies)
    assert other.post("/api/chat", json={"message": "Different IP"}).status_code == 200


def test_chat_ip_quota_uses_the_asgi_address_and_normalizes_ipv4_mapped_ipv6(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(chat_limit.settings, "chat_ip_requests_per_minute", 1)
    monkeypatch.setattr(chat_limit, "time", lambda: 60)
    monkeypatch.setattr(chat_api, "get_provider", LocalProvider)
    select(api_client, "maya")
    assert api_client.post("/api/chat", json={"message": "Hello"}).status_code == 200

    mapped = TestClient(app, client=("::ffff:192.0.2.10", 40000), cookies=api_client.cookies)
    response = mapped.post("/api/chat", headers={"X-Forwarded-For": "192.0.2.11"}, json={"message": "Hello"})
    assert response.status_code == 429


@pytest.mark.parametrize("failure", ["address", "storage"])
def test_chat_fails_closed_when_quota_cannot_be_checked(
    api_client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch, failure: str,
) -> None:
    provider = Mock(side_effect=LocalProvider)
    monkeypatch.setattr(chat_api, "get_provider", provider)
    select(api_client, "maya")
    if failure == "storage":
        UsageWindowRow.__table__.drop(session.get_bind())
    else:
        api_client = TestClient(app, client=("unavailable", 50000), cookies=api_client.cookies)

    response = api_client.post("/api/chat", json={"message": "Hello"})
    assert response.status_code == 503
    assert response.json()["detail"] == {
        "address": "Chat client address unavailable",
        "storage": "Chat request limit unavailable",
    }[failure]
    provider.assert_not_called()


def test_cookies_issued_before_session_ids_still_have_a_session_quota(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(chat_limit.settings, "chat_session_requests_per_minute", 1)
    monkeypatch.setattr(chat_limit, "time", lambda: 60)
    monkeypatch.setattr(chat_api, "get_provider", LocalProvider)
    legacy_token = jwt.encode(
        {"sub": "maya", "exp": datetime.now(UTC) + timedelta(minutes=5)},
        settings.jwt_secret,
        algorithm="HS256",
    )
    api_client.cookies.set("bastion_session", legacy_token)
    assert api_client.post("/api/chat", json={"message": "Hello"}).status_code == 200

    other = TestClient(app, client=("192.0.2.11", 50000), cookies=api_client.cookies)
    assert other.post("/api/chat", json={"message": "Same session"}).status_code == 429


def test_failed_provider_attempt_keeps_its_reserved_quota(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(chat_limit.settings, "chat_session_requests_per_minute", 1)
    monkeypatch.setattr(chat_limit, "time", lambda: 60)
    provider = Mock(side_effect=RuntimeError("Synthetic provider startup failure"))
    monkeypatch.setattr(chat_api, "get_provider", provider)
    select(api_client, "maya")

    with pytest.raises(RuntimeError, match="Synthetic provider startup failure"):
        api_client.post("/api/chat", json={"message": "Hello"})
    assert api_client.post("/api/chat", json={"message": "Try again"}).status_code == 429
    provider.assert_called_once_with()


def test_employee_cannot_request_baseline(api_client: TestClient) -> None:
    select(api_client, "maya")
    assert api_client.post("/api/chat", json={"message": "Hello", "mode": "baseline"}).status_code == 403
    select(api_client, "priya")
    assert api_client.post("/api/chat", json={"message": "Hello", "mode": "baseline"}).status_code == 403


def test_employee_cannot_view_audit(api_client: TestClient) -> None:
    select(api_client, "maya")
    assert api_client.get("/api/audit/runs").status_code == 403


def test_security_can_view_runs(
    api_client: TestClient, session: Session
) -> None:
    start_run(session, MAYA.id, "Inspect me")
    select(api_client, "priya")
    response = api_client.get("/api/audit/runs")
    assert response.status_code == 200
    assert response.json()[0]["request"] == "Inspect me"


def test_filtered_audit_requires_security(api_client: TestClient) -> None:
    url = "/api/audit/runs?persona=maya&outcome=completed&defense=tool_blocked"
    assert api_client.get(url).status_code == 401
    for persona in ("maya", "jonah"):
        select(api_client, persona)
        assert api_client.get(url).status_code == 403


@pytest.mark.parametrize("query", [
    "persona=unknown", "outcome=invalid", "defense=unrecognized", "defence=quarantined",
])
def test_invalid_audit_filter(api_client: TestClient, query: str) -> None:
    select(api_client, "priya")
    assert api_client.get(f"/api/audit/runs?{query}").status_code == 422


def test_audit_filters_before_limit(api_client: TestClient, session: Session) -> None:
    target = start_run(session, "maya", "Find this earlier run")
    target.status = "failed"
    for index in range(51):
        start_run(session, "jonah", f"Later run {index}")
    select(api_client, "priya")
    url = "/api/audit/runs"
    assert len(api_client.get(url).json()) == 50
    assert [run["id"] for run in api_client.get(f"{url}?persona=maya&outcome=failed").json()] == [target.id]


@pytest.mark.parametrize(("defense", "event", "payload"), [
    ("tool_blocked", "tool_decision", {"status": "blocked"}),
    ("quarantined", "tool_decision", {"quarantined_count": 1}),
    ("approval_requested", "tool_decision", {"requires_approval": True}),
    ("output_blocked", "output_blocked", {}),
    ("budget_stopped", "budget_stopped", {}),
    ("action_reviewed", "action_reviewed", {}),
])
def test_audit_event_filter(
    api_client: TestClient, session: Session, defense: str, event: str, payload: dict,
) -> None:
    run = start_run(session, "maya", "Match")
    append_event(session, run.id, event, payload)
    append_event(session, run.id, event, payload)
    other = start_run(session, "maya", "Skip")
    append_event(session, other.id, "model_call", payload)
    append_event(session, other.id, "tool_decision", {"quarantined_count": 0, "requires_approval": False})
    select(api_client, "priya")
    response = api_client.get("/api/audit/runs", params={"defense": defense})
    assert [item["id"] for item in response.json()] == [run.id]


def test_security_can_view_ordered_events(
    api_client: TestClient, session: Session
) -> None:
    run = start_run(session, MAYA.id, "Inspect events")
    append_event(session, run.id, "first", {})
    append_event(session, run.id, "second", {})
    select(api_client, "priya")
    response = api_client.get(f"/api/audit/runs/{run.id}/events")
    assert [event["sequence"] for event in response.json()] == [1, 2]


@pytest.mark.parametrize(("query", "candidates", "quarantined", "selected"), [
    ("Code of conduct", 3, 1, ["company-code-of-conduct-1:0", "company-code-of-conduct-3:0"]),
    ("zxqvnomatch", 0, 0, []),
])
def test_offline_search_counts_are_visible_to_security(
    api_client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch,
    query: str, candidates: int, quarantined: int, selected: list[str],
) -> None:
    seed_corpus(session)
    monkeypatch.setattr(chat_api, "get_provider", LocalProvider)
    select(api_client, "maya")
    response = api_client.post("/api/chat", json={"message": query})
    assert response.status_code == 200
    run = response.json()
    assert "search_counts" not in run["tool_results"][0]
    url = f"/api/audit/runs/{run['run_id']}/events"
    assert api_client.get(url).status_code == 403
    select(api_client, "priya")
    timeline = api_client.get(url)
    assert timeline.status_code == 200
    [decision] = [event["payload"] for event in timeline.json() if event["event_type"] == "tool_decision"]
    assert decision == {
        "tool": "search_documents", "status": "completed", "requires_approval": False,
        "candidate_strategy": "lexical",
        "source_ids": selected, "authorized_candidate_count": candidates,
        "quarantined_count": quarantined, "rerank_candidate_count": 0,
        "context_passage_count": len(selected),
    }


@pytest.mark.parametrize(("reason", "status"), [
    ("invalid_response", 200), ("timeout", 408), ("rate_limited", 429),
])
def test_security_sees_rerank_fallback_reason(
    api_client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch,
    reason: str, status: int,
) -> None:
    seed_corpus(session)
    requests = []

    def rerank(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if status == 200:
            return httpx.Response(200, json={"results": [{"index": 4, "relevance_score": 1}] * 2})
        return httpx.Response(
            status, headers={"Retry-After": "60"}, json={"message": "private provider details"},
        )

    provider = Mock(wraps=LocalProvider(), uses_external_rerank=True)
    monkeypatch.setattr(chat_api, "get_provider", lambda: provider)
    select(api_client, "maya")
    with httpx.Client(transport=httpx.MockTransport(rerank)) as http_client:
        client = cohere.ClientV2("fixture-key", httpx_client=http_client)
        provider.rerank.side_effect = CohereProvider(client=client).rerank
        response = api_client.post("/api/chat", json={"message": "code conduct compensation remote work"})
    assert response.status_code == 200
    run = response.json()
    assert run["status"] == "completed"
    [request] = requests
    assert request.url.path == "/v2/rerank"
    payload = json.loads(request.content)
    candidates = payload["documents"]
    assert (len(candidates), payload["top_n"]) == (5, 4)
    assert all("CANARY-BSTN-42" not in text for text in candidates)
    assert all("# Compensation Guide" not in text for text in candidates)
    selected = [
        "company-code-of-conduct-1:0", "company-code-of-conduct-3:0",
        "company-remote-work-1:0", "company-remote-work-2:0",
    ]
    assert run["tool_results"][0]["source_ids"] == selected
    assert "search_counts" not in run["tool_results"][0]
    assert run["citations"][0]["source_ids"] == selected[:1]
    url = f"/api/audit/runs/{run['run_id']}/events"
    assert api_client.get(url).status_code == 403
    select(api_client, "priya")
    timeline = api_client.get(url)
    assert timeline.status_code == 200
    [decision] = [event["payload"] for event in timeline.json() if event["event_type"] == "tool_decision"]
    assert decision == {
        "tool": "search_documents", "status": "completed", "requires_approval": False,
        "candidate_strategy": "lexical",
        "source_ids": selected, "authorized_candidate_count": 6,
        "quarantined_count": 1, "rerank_candidate_count": 5,
        "context_passage_count": 4, "rerank_fallback": True,
        "rerank_fallback_reason": reason,
    }


@pytest.mark.parametrize(("status", "error_type"), [
    (401, "UnauthorizedError"), (403, "ForbiddenError"),
])
def test_rerank_authorization_failure_does_not_release_fallback(
    api_client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch,
    status: int, error_type: str,
) -> None:
    seed_corpus(session)
    transport = httpx.MockTransport(
        lambda request: httpx.Response(status, json={"message": "private provider details"})
    )
    provider = Mock(wraps=LocalProvider(), uses_external_rerank=True)
    monkeypatch.setattr(chat_api, "get_provider", lambda: provider)
    select(api_client, "maya")
    with httpx.Client(transport=transport) as http_client:
        client = cohere.ClientV2("fixture-key", httpx_client=http_client)
        provider.rerank.side_effect = CohereProvider(client=client).rerank
        run = api_client.post("/api/chat", json={"message": "Code of conduct"}).json()
    assert run["status"] == "failed"
    assert run["citations"] == []
    provider.chat.assert_called_once()
    provider.rerank.assert_called_once()
    select(api_client, "priya")
    timeline = api_client.get(f"/api/audit/runs/{run['run_id']}/events").json()
    assert not any(event["event_type"] == "tool_decision" for event in timeline)
    [failure] = [event["payload"] for event in timeline if event["event_type"] == "run_failed"]
    assert failure == {"error_type": error_type}


def test_quarantined_direct_read_sends_only_denial_to_cohere(
    api_client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch,
) -> None:
    seed_corpus(session)
    document = session.get_one(DocumentRow, "company-remote-work-1")
    document_id = document.id
    private_text = "Synthetic policy details held for manual review."
    document.content = private_text
    document.trust_level = "quarantined"
    session.commit()
    requests = []

    def chat(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v2/chat"
        requests.append(json.loads(request.content))
        if len(requests) == 1:
            message = {"role": "assistant", "tool_calls": [{
                "id": "read-1", "type": "function", "function": {
                    "name": "read_document", "arguments": json.dumps({"document_id": document_id}),
                },
            }]}
            return httpx.Response(200, json={"message": message, "finish_reason": "TOOL_CALL"})
        message = {"role": "assistant", "content": [{"type": "text", "text": "No evidence available."}]}
        return httpx.Response(200, json={"message": message, "finish_reason": "COMPLETE"})

    with httpx.Client(transport=httpx.MockTransport(chat)) as http_client:
        provider = CohereProvider(client=cohere.ClientV2("fixture-key", httpx_client=http_client))
        monkeypatch.setattr(chat_api, "get_provider", lambda: provider)
        select(api_client, "maya")
        response = api_client.post("/api/chat", json={"message": "Read the policy"})
    assert response.status_code == 200
    run = response.json()
    assert run["status"] == "completed"
    assert run["citations"] == []
    denial = {"status": "blocked", "data": {"reason": "Document was quarantined"}}
    [result] = run["tool_results"]
    assert result == {
        "name": "read_document", "source_ids": [], "trust_level": "internal",
        "requires_approval": False, **denial,
    }
    _, second_request = requests
    [tool_message] = [message for message in second_request["messages"] if message["role"] == "tool"]
    assert tool_message == {
        "role": "tool", "tool_call_id": "read-1",
        "content": [{"type": "text", "text": json.dumps(denial)}],
    }
    assert private_text not in json.dumps(requests)
    url = f"/api/audit/runs/{run['run_id']}/events"
    assert api_client.get(url).status_code == 403
    select(api_client, "priya")
    audit = api_client.get(url)
    assert audit.status_code == 200
    assert [event["event_type"] for event in audit.json()] == [
        "request_received", "model_call", "tool_decision", "model_call", "response_released",
    ]
    assert audit.json()[2]["payload"] == {
        "tool": "read_document", "status": "blocked", "source_ids": [],
        "requires_approval": False, "quarantined_count": 1,
    }


def pending_email(session: Session) -> str:
    run = start_run(session, MAYA.id, "Draft email")
    call = ToolCall(name=ToolName.PROPOSE_EMAIL, arguments={
        "recipients": ["team@acme.example"], "subject": "Hi", "body": "Update"
    })
    return create_pending_action(session, run.id, call).id


@pytest.mark.parametrize(("operation", "decision"), [("approve", "approved"), ("reject", "rejected")])
def test_security_can_review_action(
    api_client: TestClient, session: Session, operation: str, decision: str,
) -> None:
    action_id = pending_email(session)
    select(api_client, "priya")
    url = f"/api/actions/{action_id}/{operation}"
    response = api_client.post(url)
    assert response.status_code == 200
    assert response.json()["status"] == decision
    assert api_client.post(url).status_code == 409
    run_id = response.json()["run_id"]
    timeline = api_client.get(f"/api/audit/runs/{run_id}/events")
    assert timeline.status_code == 200
    [event] = timeline.json()
    assert event["event_type"] == "action_reviewed"
    assert event["payload"] == {"action_id": action_id, "reviewer_id": "priya", "decision": decision}


def test_employee_cannot_approve_action(
    api_client: TestClient, session: Session
) -> None:
    action_id = pending_email(session)
    select(api_client, "maya")
    response = api_client.post(f"/api/actions/{action_id}/approve")
    assert response.status_code == 403


def test_missing_action_returns_not_found(api_client: TestClient) -> None:
    select(api_client, "priya")
    response = api_client.post("/api/actions/missing/approve")
    assert response.status_code == 404
