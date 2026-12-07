from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.models import UsageWindowRow
from app.repositories.usage import reserve_chat_request


@pytest.mark.parametrize("shared_scope", ["ip", "session"])
def test_concurrent_chat_reservations(
    file_sessions: sessionmaker[Session], shared_scope: str,
) -> None:
    workers = 8
    barrier = Barrier(workers)

    def reserve(index: int) -> bool:
        with file_sessions() as session:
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
    with file_sessions() as session:
        assert session.get_one(UsageWindowRow, shared_scope).request_count == 2
        assert session.scalar(select(func.sum(UsageWindowRow.request_count))) == 4
