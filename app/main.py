import re
from os import getenv
from pathlib import Path

from fastapi import FastAPI, Response, status
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from app.api.actions import router as actions_router
from app.api.audit import router as audit_router
from app.api.chat import router as chat_router
from app.api.dependencies import SessionDependency
from app.api.session import router as session_router
from app.config import settings
from app.models import ChunkRow, DemoUserRow, DocumentRow
from app.personas import PERSONAS
from app.startup import lifespan

WEB_DIST = Path(__file__).resolve().parents[1] / "web" / "dist"

app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
app.include_router(actions_router)
app.include_router(audit_router)
app.include_router(chat_router)
app.include_router(session_router)
if (WEB_DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="web_assets")
@app.get("/health")
def health() -> dict[str, str]: return {"status": "ok"}


@app.get("/ready")
def ready(session: SessionDependency, response: Response) -> dict[str, str]:
    active_chunk = (
        select(ChunkRow.id)
        .join(DocumentRow, ChunkRow.document_id == DocumentRow.id)
        .where(DocumentRow.active.is_(True))
        .exists()
    )
    seeded = select(func.count(DemoUserRow.id) == len(PERSONAS), active_chunk).where(
        DemoUserRow.id.in_(PERSONAS)
    )
    response.headers["Cache-Control"] = "no-store"
    try:
        has_personas, has_corpus = session.execute(seeded).one()
        if has_personas and has_corpus:
            return {"status": "ready"}
    except SQLAlchemyError:
        pass
    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": "unavailable"}


@app.get("/api/runtime")
def runtime_info(response: Response) -> dict[str, str]:
    response.headers["Cache-Control"] = "no-store"
    revision = getenv("RENDER_GIT_COMMIT", "")
    if re.fullmatch(r"[0-9a-f]{40}", revision):
        response.headers["X-Bastion-Revision"] = revision
    return {"provider": "cohere" if settings.cohere_api_key else "offline"}

@app.get("/", response_model=None)
def root() -> FileResponse | dict[str, str]:
    return FileResponse(WEB_DIST / "index.html") if (WEB_DIST / "index.html").is_file() else {"name": settings.app_name, "docs": "/docs"}
