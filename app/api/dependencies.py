from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_session
from app.domain.identity import Persona, Role
from app.security import DemoSession, decode_token

SessionDependency = Annotated[Session, Depends(get_session)]


def current_demo_session(
    bastion_session: Annotated[str | None, Cookie()] = None,
) -> DemoSession:
    if not bastion_session:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Demo session required")
    return decode_token(bastion_session)


DemoSessionDependency = Annotated[DemoSession, Depends(current_demo_session)]


def current_persona(demo_session: DemoSessionDependency) -> Persona:
    return demo_session.persona


PersonaDependency = Annotated[Persona, Depends(current_persona)]


def require_security(persona: PersonaDependency) -> Persona:
    if persona.role is not Role.SECURITY:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Security role required")
    return persona


SecurityDependency = Annotated[Persona, Depends(require_security)]


def require_governed(mode: str) -> None:
    if mode != "governed":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Baseline is available only in the local evaluation harness")
