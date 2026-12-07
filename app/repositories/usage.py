from sqlalchemy import and_, case, or_
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.models import UsageWindowRow


def increment_window(session: Session, subject_key: str, window_start: int, limit: int) -> bool:
    window = UsageWindowRow.__table__
    insert = postgres_insert if session.get_bind().dialect.name == "postgresql" else sqlite_insert
    statement = insert(window).values(subject_key=subject_key, window_start=window_start, request_count=1)
    advances_window = window.c.window_start < window_start
    has_capacity = and_(window.c.window_start == window_start, window.c.request_count < limit)
    statement = statement.on_conflict_do_update(
        index_elements=[window.c.subject_key],
        set_={
            "window_start": window_start,
            "request_count": case((advances_window, 1), else_=window.c.request_count + 1),
        },
        where=or_(advances_window, has_capacity),
    )
    return session.scalar(statement.returning(window.c.request_count)) is not None


def reserve_chat_request(
    session: Session,
    *,
    window_start: int,
    ip_key: str,
    ip_limit: int,
    session_key: str,
    session_limit: int,
) -> bool:
    # Take the shared IP counter first and release both locks before invoking the provider.
    with session.begin():
        if not increment_window(session, ip_key, window_start, ip_limit):
            return False
        if not increment_window(session, session_key, window_start, session_limit):
            session.rollback()
            return False
    return True
