from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

import httpx
from fastapi import FastAPI, Response

from .auth import VerifiedSession
from .config import Settings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = Settings()
    app.state.settings = settings
    async with httpx.AsyncClient(
        base_url=str(settings.supabase_url), timeout=5.0
    ) as client:
        app.state.supabase_http = client
        yield


app = FastAPI(title="ScoutX API", lifespan=lifespan)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/session")
async def session(
    verified_session: VerifiedSession, response: Response
) -> dict[str, UUID]:
    response.headers["Cache-Control"] = "no-store"
    return {"account_id": verified_session.account_id}
