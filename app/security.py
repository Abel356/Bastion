from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
from fastapi import HTTPException, status

from app.config import settings
from app.personas import PERSONAS


def create_token(persona_id: str) -> str:
    expires = datetime.now(UTC) + timedelta(hours=1)
    payload = {"sub": persona_id, "exp": expires, "jti": uuid4().hex}
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")
def decode_token(token: str) -> str:
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid session") from exc
    subject = payload.get("sub")
    if subject not in PERSONAS:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Unknown persona")
    return subject
