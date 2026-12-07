from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from os import getenv
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import event, func, select
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.schema import CreateSchema, DropSchema

from app import database
from app.database import build_engine
from app.models import UsageWindowRow
from app.repositories.usage import increment_window, reserve_chat_request


@pytest.fixture(params=["sqlite", "postgresql"])
def usage_sessions(request: pytest.FixtureRequest) -> Iterator[sessionmaker[Session]]:
    if request.param == "sqlite":
        yield request.getfixturevalue("file_sessions")
        return

    url = getenv("BASTION_TEST_POSTGRES_URL")
    if not url:
        pytest.skip("Set BASTION_TEST_POSTGRES_URL to a PostgreSQL database with schema creation access")
    engine = build_engine(url)
    schema = f"bastion_usage_test_{uuid4().hex}"
    try:
        with engine.begin() as connection:
            connection.execute(CreateSchema(schema))

        @event.listens_for(engine, "begin")
        def use_test_schema(connection: Connection) -> None:
            connection.exec_driver_sql(f"SET LOCAL search_path TO {schema}")

        try:
            UsageWindowRow.__table__.create(engine)
            yield sessionmaker(engine)
        finally:
            with engine.begin() as connection:
                connection.execute(DropSchema(schema, cascade=True))
    finally:
        engine.dispose()


@pytest.mark.parametrize("shared_scope", ["ip", "session"])
def test_concurrent_chat_reservations(
    usage_sessions: sessionmaker[Session], shared_scope: str,
) -> None:
    workers = 8
    barrier = Barrier(workers)

    def reserve(index: int) -> bool:
        with usage_sessions() as session:
            barrier.wait(timeout=10)
            return reserve_chat_request(
                session,
                window_start=60,
                ip_key="ip" if shared_scope == "ip" else f"ip-{index}",
                ip_limit=2,
                session_key="session" if shared_scope == "session" else f"session-{index}",
                session_limit=2,
            )

    with ThreadPoolExecutor(max_workers=workers) as executor:
        admitted = list(executor.map(reserve, range(workers)))

    assert sum(admitted) == 2
    with usage_sessions() as session:
        assert session.get_one(UsageWindowRow, shared_scope).request_count == 2
        assert session.scalar(select(func.sum(UsageWindowRow.request_count))) == 4


def test_sqlite_upgrade_adds_usage_storage_and_restart_keeps_reserved_requests(
    file_sessions: sessionmaker[Session],
) -> None:
    UsageWindowRow.__table__.drop(database.engine)
    database.create_schema()
    limits = {"window_start": 60, "ip_key": "ip", "ip_limit": 1, "session_key": "session", "session_limit": 1}
    with file_sessions() as session:
        assert reserve_chat_request(session, **limits)

    database.engine.dispose()
    database.create_schema()
    with file_sessions() as session:
        assert not reserve_chat_request(session, **limits)


def test_delayed_request_cannot_reopen_an_older_window(usage_sessions: sessionmaker[Session]) -> None:
    with usage_sessions.begin() as session:
        assert increment_window(session, "shared", 60, 1)
    with usage_sessions.begin() as session:
        assert increment_window(session, "shared", 120, 1)
    with usage_sessions.begin() as session:
        assert not increment_window(session, "shared", 60, 1)
        assert not increment_window(session, "shared", 120, 1)
        current = session.get_one(UsageWindowRow, "shared")
        assert (current.window_start, current.request_count) == (120, 1)
