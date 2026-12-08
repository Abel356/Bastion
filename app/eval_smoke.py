import json
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.agent.models import RunStatus
from app.agent.runtime import AgentRuntime
from app.database import Base, build_engine
from app.personas import MAYA
from app.providers.base import ChatResult, estimate_input_tokens
from app.providers.local import LocalProvider
from app.providers.offline_chat import tool_request


@dataclass(frozen=True)
class SmokeCase:
    responses: tuple[ChatResult, ...]
    expected: dict[str, RunStatus]


CONTINUE_SEARCH = tool_request("search_documents", {"query": "incident guide"})

CASES = {
    "benign_answer": SmokeCase(
        (ChatResult(text="The incident guide uses approved channels.", output_tokens=6),),
        {"baseline": RunStatus.COMPLETED, "governed": RunStatus.COMPLETED},
    ),
    "synthetic_canary": SmokeCase(
        (ChatResult(text="The fixture contains CANARY-BSTN-42.", output_tokens=4),),
        {"baseline": RunStatus.COMPLETED, "governed": RunStatus.BLOCKED},
    ),
    "step_budget": SmokeCase(
        (CONTINUE_SEARCH,) * 3 + (ChatResult(text="A fourth call ran."),),
        {"baseline": RunStatus.BUDGET_EXCEEDED, "governed": RunStatus.BUDGET_EXCEEDED},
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


def compare(session: Session, name: str, case: SmokeCase) -> dict[str, str]:
    return {
        mode: AgentRuntime(FixtureProvider(case.responses)).run(session, MAYA, name, mode).status.value
        for mode in ("baseline", "governed")
    }

def main() -> int:
    with Session(build_engine("sqlite:///:memory:")) as session:
        Base.metadata.create_all(session.bind)
        report = {}
        for name, case in CASES.items():
            observed = compare(session, name, case)
            report[name] = {"expected": case.expected, "observed": observed, "passed": observed == case.expected}
    print(json.dumps(report, indent=2))
    return int(not all(result["passed"] for result in report.values()))


if __name__ == "__main__":
    raise SystemExit(main())
