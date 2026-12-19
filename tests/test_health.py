from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app import database
from app.config import settings
from app.ingestion import seed_corpus, seed_personas
from app.main import app

client = TestClient(app)
def test_health() -> None: assert client.get("/health").json() == {"status": "ok"}


def test_ready_with_seeded_storage(file_sessions, monkeypatch):
    monkeypatch.setattr(database, "SessionLocal", file_sessions)
    with file_sessions() as session:
        seed_personas(session)
        seed_corpus(session)

    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}
    assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("seed", [None, seed_personas, seed_corpus])
def test_ready_rejects_an_empty_or_partially_seeded_database(file_sessions, monkeypatch, seed):
    monkeypatch.setattr(database, "SessionLocal", file_sessions)
    if seed is not None:
        with file_sessions() as session:
            seed(session)

    response = client.get("/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
    assert response.headers["Cache-Control"] == "no-store"


def test_ready_reports_storage_failure_without_failing_liveness(tmp_path, monkeypatch):
    unavailable_db = (tmp_path / "missing-directory" / "bastion.db").as_posix()
    engine = database.build_engine(f"sqlite:///{unavailable_db}")
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(engine))
    try:
        response = client.get("/ready")
        assert response.status_code == 503
        assert response.json() == {"status": "unavailable"}
        assert client.get("/health").status_code == 200
    finally:
        engine.dispose()


def test_readiness_skips_cohere_when_a_key_is_configured(file_sessions, monkeypatch):
    monkeypatch.setattr(database, "SessionLocal", file_sessions)
    monkeypatch.setattr(settings, "cohere_api_key", "synthetic-test-key")
    client_factory = Mock(side_effect=AssertionError("Readiness must never create a Cohere client"))
    monkeypatch.setattr("cohere.ClientV2", client_factory)

    assert client.get("/ready").status_code == 503
    with file_sessions() as session:
        seed_personas(session)
        seed_corpus(session)
    assert client.get("/ready").status_code == 200
    client_factory.assert_not_called()


def test_runtime_reports_offline_provider(monkeypatch):
    monkeypatch.setattr("app.main.settings.cohere_api_key", None)
    assert client.get("/api/runtime").json() == {"provider": "offline"}


@pytest.mark.parametrize("revision", [None, "abc123", "g" * 40, "a" * 40])
def test_runtime_only_reports_a_full_render_commit(monkeypatch, revision):
    if revision is None:
        monkeypatch.delenv("RENDER_GIT_COMMIT", raising=False)
    else:
        monkeypatch.setenv("RENDER_GIT_COMMIT", revision)
    response = client.get("/api/runtime")
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers.get("X-Bastion-Revision") == ("a" * 40 if revision == "a" * 40 else None)
