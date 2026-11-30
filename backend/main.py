from asyncio import to_thread
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal
from uuid import UUID

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from pydantic import BaseModel, StrictInt

from . import catalog
from .auth import VerifiedSession
from .catalog import CatalogPlayer, PlayerSnapshot
from .collections import router as collections_router
from .config import Settings
from .forecast import Forecast, ManualForecastRequest, baseline_forecast
from .supabase import insert_forecast


class CatalogForecastRequest(BaseModel):
    source: Literal["catalog"] = "catalog"
    player_id: str | StrictInt


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = Settings()
    app.state.settings = settings
    app.state.player_catalog = await to_thread(catalog.load_catalog, catalog.DATA_DIR)
    async with httpx.AsyncClient(
        base_url=str(settings.supabase_url), timeout=5.0
    ) as client:
        app.state.supabase_http = client
        yield


app = FastAPI(title="ScoutX API", lifespan=lifespan)
app.include_router(collections_router)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/session")
async def session(
    verified_session: VerifiedSession, response: Response
) -> dict[str, UUID]:
    response.headers["Cache-Control"] = "no-store"
    return {"account_id": verified_session.account_id}


@app.get("/api/players", response_model=list[CatalogPlayer])
def search_players(
    q: str, request: Request, verified_session: VerifiedSession
) -> list[PlayerSnapshot]:
    query = q.strip().casefold()
    if not query:
        return []
    players: dict[str, PlayerSnapshot] = request.app.state.player_catalog
    return [player for player in players.values() if query in player.player_name.casefold()]


@app.post("/api/predictions", status_code=201)
async def create_forecast(
    body: ManualForecastRequest | CatalogForecastRequest,
    request: Request,
    verified_session: VerifiedSession,
) -> Forecast:
    snapshot: PlayerSnapshot | ManualForecastRequest
    if isinstance(body, CatalogForecastRequest):
        players: dict[str, PlayerSnapshot] = request.app.state.player_catalog
        selected = players.get(str(body.player_id))
        if selected is None:
            raise HTTPException(status_code=404, detail="Player snapshot not found")
        snapshot = selected
    else:
        snapshot = body

    try:
        row = await insert_forecast(
            request.app.state.supabase_http,
            request.app.state.settings.supabase_secret_key,
            verified_session,
            baseline_forecast(snapshot),
        )
        return Forecast.model_validate(row)
    except httpx.HTTPError:
        raise HTTPException(status_code=503, detail="Forecast storage is unavailable") from None
    except ValueError:
        raise HTTPException(status_code=502, detail="Invalid forecast storage response") from None
