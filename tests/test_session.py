import jwt
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app

client = TestClient(app)
def test_lists_personas() -> None: assert len(client.get("/api/personas").json()) == 3
def test_selects_persona(monkeypatch) -> None:
    monkeypatch.setattr(settings, "environment", "development")
    response = client.post("/api/session/maya")
    assert response.status_code == 200
    assert response.cookies.get("bastion_session")
    assert "secure" not in response.headers["set-cookie"].lower()
def test_rejects_unknown_persona() -> None:
    assert client.post("/api/session/unknown").status_code == 404


def test_production_persona_cookie_requires_https(monkeypatch) -> None:
    monkeypatch.setattr(settings, "environment", "production")
    response = client.post("/api/session/maya")
    assert "secure" in response.headers["set-cookie"].lower().split("; ")


def test_selecting_the_same_persona_issues_distinct_signed_sessions() -> None:
    responses = [client.post("/api/session/maya") for _ in range(2)]
    claims = [
        jwt.decode(response.cookies["bastion_session"], settings.jwt_secret, algorithms=["HS256"])
        for response in responses
    ]
    assert all(payload["sub"] == "maya" for payload in claims)
    assert claims[0]["jti"] != claims[1]["jti"]
