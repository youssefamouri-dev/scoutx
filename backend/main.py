from asyncio import to_thread
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal
from uuid import UUID

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from pydantic import BaseModel, StrictInt

from . import catalog, serving_catalog
from .auth import VerifiedSession
from .catalog import CatalogPlayer, PlayerSnapshot
from .collections import router as collections_router
from .config import Settings
from .forecast import Forecast, ManualForecastRequest, build_forecast
from .model_predict import load_model_bundle, manual_features, predict_value
from .supabase import insert_forecast


class CatalogForecastRequest(BaseModel):
    source: Literal["catalog"] = "catalog"
    player_id: str | StrictInt


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = Settings()
    app.state.settings = settings
    app.state.player_catalog = await to_thread(
        serving_catalog.load_serving_catalog, catalog.DATA_DIR, serving_catalog.PHASE4_CSV
    )
    app.state.model_bundle = await to_thread(load_model_bundle)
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
    players: dict[str, serving_catalog.ServingPlayer] = request.app.state.player_catalog
    return [
        entry.snapshot
        for entry in players.values()
        if query in entry.snapshot.player_name.casefold()
    ]


@app.post("/api/predictions", status_code=201)
async def create_forecast(
    body: ManualForecastRequest | CatalogForecastRequest,
    request: Request,
    verified_session: VerifiedSession,
) -> Forecast:
    snapshot: PlayerSnapshot | ManualForecastRequest
    if isinstance(body, CatalogForecastRequest):
        players: dict[str, serving_catalog.ServingPlayer] = request.app.state.player_catalog
        selected = players.get(str(body.player_id))
        if selected is None:
            raise HTTPException(status_code=404, detail="Player snapshot not found")
        snapshot = selected.snapshot
        features = selected.features
    else:
        snapshot = body
        features = manual_features(body)

    try:
        predicted = await to_thread(
            predict_value, request.app.state.model_bundle, features
        )
    except Exception:
        raise HTTPException(status_code=503, detail="Forecast model is unavailable") from None

    try:
        row = await insert_forecast(
            request.app.state.supabase_http,
            request.app.state.settings.supabase_secret_key,
            verified_session,
            build_forecast(snapshot, predicted, request.app.state.model_bundle["model_version"]),
        )
        return Forecast.model_validate(row)
    except httpx.HTTPError:
        raise HTTPException(status_code=503, detail="Forecast storage is unavailable") from None
    except ValueError:
        raise HTTPException(status_code=502, detail="Invalid forecast storage response") from None
