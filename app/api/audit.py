from datetime import datetime
from enum import StrEnum
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel

from app.agent.models import RunStatus
from app.api.dependencies import SecurityDependency, SessionDependency
from app.models import AgentRunRow, RunEventRow
from app.personas import PERSONAS
from app.repositories.audit import DefenseEvent, list_events, list_recent_runs

AuditPersona = StrEnum("AuditPersona", list(PERSONAS))

router = APIRouter(prefix="/api/audit", tags=["audit"])


class RunView(BaseModel):
    id: str
    user_id: str
    request: str
    status: str
    mode: str
    model_id: str | None
    input_tokens: int
    output_tokens: int
    step_count: int
    created_at: datetime

    @classmethod
    def from_row(cls, row: AgentRunRow) -> "RunView":
        return cls.model_validate(row, from_attributes=True)


class EventView(BaseModel):
    sequence: int
    event_type: str
    payload: dict
    created_at: datetime

    @classmethod
    def from_row(cls, row: RunEventRow) -> "EventView":
        return cls.model_validate(row, from_attributes=True)


class RunFilters(BaseModel):
    model_config = {"extra": "forbid"}
    persona: AuditPersona | None = None
    outcome: RunStatus | None = None
    defense: DefenseEvent | None = None


@router.get("/runs", response_model=list[RunView])
def runs(
    session: SessionDependency, security: SecurityDependency, filters: Annotated[RunFilters, Query()]
) -> list[RunView]:
    del security
    records = list_recent_runs(
        session, persona=filters.persona, outcome=filters.outcome, defense=filters.defense
    )
    return [RunView.from_row(row) for row in records]


@router.get("/runs/{run_id}/events", response_model=list[EventView])
def events(
    run_id: str, session: SessionDependency, security: SecurityDependency
) -> list[EventView]:
    del security
    rows = list_events(session, run_id)
    if not rows:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Run not found")
    return [EventView.from_row(row) for row in rows]
