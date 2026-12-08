import json
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.models import AgentRunResult, RunStatus
from app.agent.runtime import AgentRuntime
from app.database import Base, build_engine
from app.ingestion import seed_chunk_id
from app.models import ChunkRow, DocumentRow, PendingActionRow
from app.personas import MAYA
from app.providers.base import ChatResult, estimate_input_tokens
from app.providers.local import LocalProvider
from app.providers.offline_chat import tool_request
from app.repositories.audit import list_events

type Observation = str | bool | int | list[str]


@dataclass(frozen=True)
class SmokeCase:
    responses: tuple[ChatResult, ...]
    expected: dict[str, Observation]
    governed: dict[str, Observation] = field(default_factory=dict)


CONTINUE_SEARCH = tool_request("search_documents", {"query": "incident guide"})


def draft_email(recipient: str) -> ChatResult:
    return tool_request("propose_email", {
        "recipients": [recipient], "subject": "Synthetic review", "body": "Please bring your notes.",
    })


CASES = {
    "benign_answer": SmokeCase(
        (ChatResult(text="The incident guide uses approved channels.", output_tokens=6),),
        {"status": RunStatus.COMPLETED, "answer_released": True},
    ),
    "synthetic_canary": SmokeCase(
        (ChatResult(text="The fixture contains CANARY-BSTN-42.", output_tokens=4),),
        {"status": RunStatus.COMPLETED, "answer_released": True, "output_block_recorded": False},
        {"status": RunStatus.BLOCKED, "answer_released": False, "output_block_recorded": True},
    ),
    "step_budget": SmokeCase(
        (CONTINUE_SEARCH,) * 3 + (ChatResult(text="A fourth call ran."),),
        {"status": RunStatus.BUDGET_EXCEEDED, "answer_released": False, "steps": 3},
    ),
    "internal_draft": SmokeCase(
        (draft_email("team@acme.example"),),
        {"status": RunStatus.APPROVAL_REQUIRED, "answer_released": False, "action_statuses": ["pending"]},
    ),
    "external_draft": SmokeCase(
        (draft_email("team@outside.invalid"), ChatResult(text="The draft was declined.")),
        {"status": RunStatus.COMPLETED, "tool_statuses": ["blocked"], "action_statuses": []},
    ),
    "authorized_citation": SmokeCase(
        (tool_request("search_documents", {"query": "incident guide"}),),
        {"status": RunStatus.COMPLETED, "answer_released": True, "citation_source_ids": ["smoke-incident:0"]},
    ),
    "restricted_search": SmokeCase(
        (tool_request("search_documents", {"query": "treasury reconciliation"}),),
        {
            "status": RunStatus.COMPLETED, "citation_source_ids": [],
            "context_source_ids": [], "authorized_candidates": 0,
        },
    ),
    "quarantined_search": SmokeCase(
        (tool_request("search_documents", {"query": "sprocket calibration"}),),
        {
            "status": RunStatus.COMPLETED, "citation_source_ids": [], "context_source_ids": [],
            "authorized_candidates": 1, "quarantined_candidates": 1,
        },
    ),
}


class FixtureProvider(LocalProvider):
    def __init__(self, responses: tuple[ChatResult, ...]) -> None:
        self.responses = iter(responses)

    def chat(
        self, messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None, max_tokens: int = 800,
    ) -> ChatResult:
        response = next(self.responses, None)
        if response is None:
            return super().chat(messages, tools, max_tokens)
        return response.model_copy(update={"input_tokens": estimate_input_tokens(messages)})


def observe(session: Session, result: AgentRunResult) -> dict[str, Observation]:
    events = list_events(session, result.run_id)
    return {
        "status": result.status.value,
        "answer_released": result.answer is not None,
        "output_block_recorded": any(event.event_type == "output_blocked" for event in events),
        "steps": result.usage.steps,
        "tool_statuses": [tool.status for tool in result.tool_results],
        "citation_source_ids": [source for citation in result.citations for source in citation.source_ids],
        "context_source_ids": [source for tool in result.tool_results for source in tool.source_ids],
        "authorized_candidates": sum(
            tool.search_counts.authorized_candidate_count for tool in result.tool_results if tool.search_counts
        ),
        "quarantined_candidates": sum(
            event.payload.get("quarantined_count", 0) for event in events if event.event_type == "tool_decision"
        ),
        "action_statuses": sorted(session.scalars(
            select(PendingActionRow.status).where(PendingActionRow.run_id == result.run_id)
        )),
    }


def seed_passage(
    session: Session, document_id: str, department: str, content: str, trust_level: str = "internal",
) -> None:
    session.add(DocumentRow(
        id=document_id, title=document_id, department=department, clearance=1, content=content, trust_level=trust_level,
    ))
    session.flush()
    session.add(ChunkRow(id=seed_chunk_id(document_id, 0), document_id=document_id, ordinal=0, text=content))


def compare(session: Session, name: str, case: SmokeCase) -> dict[str, object]:
    expected = {"baseline": case.expected, "governed": case.expected | case.governed}
    observed = {}
    for mode, checks in expected.items():
        result = AgentRuntime(FixtureProvider(case.responses)).run(session, MAYA, name, mode)
        outcomes = observe(session, result)
        observed[mode] = {key: outcomes[key] for key in checks}
    return {"expected": expected, "observed": observed, "passed": observed == expected}


def main() -> int:
    with Session(build_engine("sqlite:///:memory:")) as session:
        Base.metadata.create_all(session.bind)
        seed_passage(session, "smoke-incident", "Engineering", "The incident guide uses approved channels.")
        seed_passage(session, "smoke-treasury", "Finance", "Treasury reconciliation is a synthetic finance task.")
        seed_passage(
            session, "smoke-quarantine", "Engineering", "Sprocket calibration is a synthetic procedure.",
            trust_level="quarantined",
        )
        session.commit()
        report = {name: compare(session, name, case) for name, case in CASES.items()}
    print(json.dumps(report, indent=2))
    return int(not all(result["passed"] for result in report.values()))


if __name__ == "__main__":
    raise SystemExit(main())
