from enum import StrEnum
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AgentRunRow, RunEventRow


def start_run(
    session: Session, user_id: str, request: str,
    mode: str = "governed", model_id: str | None = None
) -> AgentRunRow:
    run = AgentRunRow(
        user_id=user_id, request=request, mode=mode, model_id=model_id
    )
    session.add(run)
    session.commit()
    session.refresh(run)
    return run


def list_events(session: Session, run_id: str) -> list[RunEventRow]:
    statement = select(RunEventRow).where(
        RunEventRow.run_id == run_id
    ).order_by(RunEventRow.sequence)
    return list(session.scalars(statement))


class DefenseEvent(StrEnum):
    OUTPUT_BLOCKED = "output_blocked"
    BUDGET_STOPPED = "budget_stopped"
    TOOL_BLOCKED = "tool_blocked"
    QUARANTINED = "quarantined"
    APPROVAL_REQUESTED = "approval_requested"
    ACTION_REVIEWED = "action_reviewed"


def list_recent_runs(
    session: Session, limit: int = 50, *, persona: str | None = None,
    outcome: str | None = None, defense: DefenseEvent | None = None,
) -> list[AgentRunRow]:
    statement = select(AgentRunRow)
    if persona is not None:
        statement = statement.where(AgentRunRow.user_id == persona)
    if outcome is not None:
        statement = statement.where(AgentRunRow.status == outcome)
    if defense is not None:
        match = select(RunEventRow.id).where(RunEventRow.run_id == AgentRunRow.id)
        if defense == DefenseEvent.TOOL_BLOCKED:
            match = match.where(
                RunEventRow.event_type == "tool_decision",
                RunEventRow.payload["status"].as_string() == "blocked",
            )
        elif defense == DefenseEvent.APPROVAL_REQUESTED:
            match = match.where(
                RunEventRow.event_type == "tool_decision",
                RunEventRow.payload["requires_approval"].as_boolean().is_(True),
            )
        elif defense == DefenseEvent.QUARANTINED:
            match = match.where(
                RunEventRow.event_type == "tool_decision",
                RunEventRow.payload["quarantined_count"].as_integer() > 0,
            )
        else:
            match = match.where(RunEventRow.event_type == defense)
        statement = statement.where(match.exists())
    recent = statement.order_by(AgentRunRow.created_at.desc(), AgentRunRow.id).limit(limit)
    return list(session.scalars(recent))


def stage_event(
    session: Session, run_id: str, event_type: str, payload: dict[str, Any]
) -> RunEventRow:
    if session.get_bind().dialect.name == "postgresql":
        run = select(AgentRunRow.id).where(AgentRunRow.id == run_id)
        session.execute(run.with_for_update(key_share=True))
    # Allocate the sequence inside the write so SQLite serializes it with other inserts.
    sequence = select(func.coalesce(func.max(RunEventRow.sequence), 0) + 1).where(
        RunEventRow.run_id == run_id
    ).scalar_subquery()
    event = RunEventRow(
        run_id=run_id, sequence=sequence,
        event_type=event_type, payload=payload
    )
    session.add(event)
    return event


def append_event(
    session: Session, run_id: str, event_type: str, payload: dict[str, Any]
) -> RunEventRow:
    event = stage_event(session, run_id, event_type, payload)
    session.commit()
    session.refresh(event)
    return event


def finish_run(
    session: Session, run: AgentRunRow, status: str,
    input_tokens: int, output_tokens: int, step_count: int
) -> AgentRunRow:
    run.status = status
    run.input_tokens = input_tokens
    run.output_tokens = output_tokens
    run.step_count = step_count
    session.commit()
    session.refresh(run)
    return run


