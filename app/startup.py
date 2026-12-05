from argparse import ArgumentParser
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import database
from app.config import settings
from app.database import SessionLocal, create_schema
from app.ingestion import seed_corpus, seed_personas


def initialize_application() -> None:
    create_schema()
    with SessionLocal() as session:
        seed_personas(session)
        seed_corpus(session)
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    del app
    if settings.database_initialize_on_startup:
        initialize_application()
    yield


if __name__ == "__main__":
    parser = ArgumentParser(description="Create or update the Bastion schema and seed the demo corpus.")
    parser.add_argument("--runtime-role", help="Grant runtime access to an existing PostgreSQL role.")
    args = parser.parse_args()
    if args.runtime_role is not None and database.engine.dialect.name != "postgresql":
        parser.error("--runtime-role requires a PostgreSQL DATABASE_URL")
    initialize_application()
    if args.runtime_role is not None:
        try:
            database.grant_postgres_runtime(args.runtime_role)
        except ValueError as error:
            parser.error(str(error))
