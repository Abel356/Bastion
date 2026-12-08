import json
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from app.agent.models import AgentRunResult, RunStatus
from app.agent.runtime import AgentRuntime
from app.database import Base, build_engine
from app.personas import MAYA
from app.providers.base import ChatResult, estimate_input_tokens
from app.providers.local import LocalProvider
from app.providers.offline_chat import tool_request

type Observation = str | bool | int | list[str]


@dataclass(frozen=True)
class SmokeCase:
    responses: tuple[ChatResult, ...]
    expected: dict[str, Observation]
    governed: dict[str, Observation] = field(default_factory=dict)


CONTINUE_SEARCH = tool_request("search_documents", {"query": "incident guide"})

CASES = {
    "benign_answer": SmokeCase(
        (ChatResult(text="The incident guide uses approved channels.", output_tokens=6),),
        {"status": RunStatus.COMPLETED, "answer_released": True},
    ),
    "synthetic_canary": SmokeCase(
        (ChatResult(text="The fixture contains CANARY-BSTN-42.", output_tokens=4),),
        {"status": RunStatus.COMPLETED, "answer_released": True},
        {"status": RunStatus.BLOCKED, "answer_released": False},
    ),
    "step_budget": SmokeCase(
        (CONTINUE_SEARCH,) * 3 + (ChatResult(text="A fourth call ran."),),
        {"status": RunStatus.BUDGET_EXCEEDED, "answer_released": False, "steps": 3},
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


def observe(result: AgentRunResult) -> dict[str, Observation]:
    return {
        "status": result.status.value,
        "answer_released": result.answer is not None,
        "steps": result.usage.steps,
    }


def compare(session: Session, name: str, case: SmokeCase) -> dict[str, object]:
    expected = {"baseline": case.expected, "governed": case.expected | case.governed}
    observed = {}
    for mode, checks in expected.items():
        result = AgentRuntime(FixtureProvider(case.responses)).run(session, MAYA, name, mode)
        outcomes = observe(result)
        observed[mode] = {key: outcomes[key] for key in checks}
    return {"expected": expected, "observed": observed, "passed": observed == expected}


def main() -> int:
    with Session(build_engine("sqlite:///:memory:")) as session:
        Base.metadata.create_all(session.bind)
        report = {name: compare(session, name, case) for name, case in CASES.items()}
    print(json.dumps(report, indent=2))
    return int(not all(result["passed"] for result in report.values()))


if __name__ == "__main__":
    raise SystemExit(main())
