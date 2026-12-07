import logging
from hmac import digest
from ipaddress import IPv6Address, ip_address
from time import time

from fastapi import HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.repositories.usage import reserve_chat_request

WINDOW_SECONDS = 60
logger = logging.getLogger(__name__)


def enforce_chat_limit(session: Session, session_id: str, client_host: str | None) -> None:
    try:
        client_ip = ip_address(client_host or "")
    except ValueError:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Chat client address unavailable") from None
    if isinstance(client_ip, IPv6Address) and client_ip.ipv4_mapped:
        client_ip = client_ip.ipv4_mapped

    secret = settings.jwt_secret.encode()
    window_start, elapsed = divmod(int(time()), WINDOW_SECONDS)
    try:
        allowed = reserve_chat_request(
            session,
            window_start=window_start * WINDOW_SECONDS,
            ip_key=digest(secret, b"chat-ip:" + client_ip.packed, "sha256").hex(),
            ip_limit=settings.chat_ip_requests_per_minute,
            session_key=digest(secret, b"chat-session:" + session_id.encode(), "sha256").hex(),
            session_limit=settings.chat_session_requests_per_minute,
        )
    except SQLAlchemyError as error:
        logger.exception("Chat usage storage is unavailable")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Chat request limit unavailable") from error
    if not allowed:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Chat request limit reached",
            headers={"Retry-After": str(WINDOW_SECONDS - elapsed)},
        )
