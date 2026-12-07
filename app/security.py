from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
from fastapi import HTTPException, status

from app.config import settings
from app.domain.identity import Persona
from app.personas import PERSONAS


@dataclass(frozen=True)
class DemoSession:
    persona: Persona
    id: str


def create_token(persona_id: str) -> str:
    expires = datetime.now(UTC) + timedelta(hours=1)
    payload = {"sub": persona_id, "exp": expires, "jti": uuid4().hex}
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def decode_token(token: str) -> DemoSession:
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"], options={"require": ["exp"]})
    except jwt.PyJWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid session") from exc
    subject = payload.get("sub")
    if subject not in PERSONAS:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Unknown persona")
    # Sessions issued before IDs were introduced remain valid until their signed expiration.
    session_id = payload.get("jti", f"legacy:{subject}:{payload['exp']}")
    return DemoSession(PERSONAS[subject], session_id)
