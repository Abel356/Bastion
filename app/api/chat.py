from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from app.agent.models import AgentRunResult
from app.agent.runtime import AgentRuntime
from app.api.chat_limit import enforce_chat_limit
from app.api.dependencies import (
    DemoSessionDependency,
    SessionDependency,
    require_governed,
)
from app.providers import get_provider

router = APIRouter(prefix="/api", tags=["agent"])


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    mode: str = Field(default="governed", pattern="^(governed|baseline)$")


@router.post("/chat", response_model=AgentRunResult, responses={429: {"description": "Chat request limit reached"}})
def chat(
    request: ChatRequest, http_request: Request, session: SessionDependency, demo_session: DemoSessionDependency,
) -> AgentRunResult:
    require_governed(request.mode)
    enforce_chat_limit(session, demo_session.id, http_request.client.host if http_request.client else None)
    runtime = AgentRuntime(get_provider())
    return runtime.run(session, demo_session.persona, request.message, request.mode)
