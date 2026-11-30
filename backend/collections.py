from collections.abc import AsyncIterator
from datetime import date, datetime
from typing import Annotated, Literal, NamedTuple
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, JsonValue, StringConstraints

from .auth import SupabaseSession, VerifiedSession
from .supabase import read_rows, request_user_rows


router = APIRouter(prefix="/api/collections", tags=["collections"])
COLLECTION_FIELDS = "id,name,created_at"


class CollectionName(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class SaveForecast(BaseModel):
    prediction_id: UUID


class Collection(BaseModel):
    id: UUID
    name: str
    created_at: datetime


class SavedForecast(BaseModel):
    id: UUID
    source: Literal["catalog", "manual"]
    player_id: str | None
    player_name: str | None
    snapshot_details: dict[str, JsonValue]
    snapshot_date: date
    forecast_date: date
    snapshot_value_eur: int | float
    predicted_value_eur: int | float
    model_version: str


class CollectionDetails(Collection):
    forecasts: list[SavedForecast]


class CollectionItemRow(BaseModel):
    predictions: SavedForecast


class CollectionWithItems(Collection):
    collection_items: list[CollectionItemRow]


class StorageSession(NamedTuple):
    client: httpx.AsyncClient
    publishable_key: str
    session: SupabaseSession


async def collection_storage(
    request: Request, session: VerifiedSession
) -> AsyncIterator[StorageSession]:
    try:
        yield StorageSession(
            request.app.state.supabase_http,
            request.app.state.settings.supabase_publishable_key,
            session,
        )
    except httpx.HTTPError:
        raise HTTPException(status_code=503, detail="Collection storage is unavailable") from None
    except ValueError:
        raise HTTPException(status_code=502, detail="Invalid collection storage response") from None


Storage = Annotated[StorageSession, Depends(collection_storage)]


def require_collection(rows: list[dict[str, object]]) -> dict[str, object]:
    if not rows:
        raise HTTPException(status_code=404, detail="Collection not found")
    [row] = rows
    return row


@router.post("", status_code=201)
async def create_collection(body: CollectionName, storage: Storage) -> Collection:
    [row] = await request_user_rows(
        *storage,
        "POST",
        "collections",
        params={"select": COLLECTION_FIELDS},
        body={"name": body.name},
        prefer="return=representation",
    )
    return Collection.model_validate(row)


@router.get("")
async def list_collections(storage: Storage) -> list[Collection]:
    collections: list[Collection] = []
    params = {"select": COLLECTION_FIELDS, "order": "created_at.desc,id.asc"}
    while True:
        rows = await read_rows(
            *storage,
            "collections",
            params={**params, "offset": str(len(collections))},
        )
        if not rows:
            return collections
        collections.extend(Collection.model_validate(row) for row in rows)


@router.get("/{collection_id}")
async def open_collection(collection_id: UUID, storage: Storage) -> CollectionDetails:
    forecast_fields = ",".join(SavedForecast.model_fields)
    params = {
        "id": f"eq.{collection_id}",
        "select": f"{COLLECTION_FIELDS},collection_items(predictions({forecast_fields}))",
        "collection_items.order": "created_at.desc,prediction_id.asc",
    }
    forecasts: list[SavedForecast] = []
    while True:
        rows = await read_rows(
            *storage,
            "collections",
            params={**params, "collection_items.offset": str(len(forecasts))},
        )
        row = CollectionWithItems.model_validate(require_collection(rows))
        if not row.collection_items:
            return CollectionDetails(
                id=row.id,
                name=row.name,
                created_at=row.created_at,
                forecasts=forecasts,
            )
        forecasts.extend(item.predictions for item in row.collection_items)


@router.patch("/{collection_id}")
async def rename_collection(
    collection_id: UUID, body: CollectionName, storage: Storage
) -> Collection:
    rows = await request_user_rows(
        *storage,
        "PATCH",
        "collections",
        params={"id": f"eq.{collection_id}", "select": COLLECTION_FIELDS},
        body={"name": body.name},
        prefer="return=representation",
    )
    return Collection.model_validate(require_collection(rows))


@router.delete("/{collection_id}", status_code=204)
async def delete_collection(collection_id: UUID, storage: Storage) -> Response:
    rows = await request_user_rows(
        *storage,
        "DELETE",
        "collections",
        params={"id": f"eq.{collection_id}", "select": "id"},
        prefer="return=representation",
    )
    require_collection(rows)
    return Response(status_code=204)


@router.post("/{collection_id}/items", status_code=204)
async def save_forecast(collection_id: UUID, body: SaveForecast, storage: Storage) -> Response:
    collection_filter = {"id": f"eq.{collection_id}", "select": "id"}
    prediction_filter = {"id": f"eq.{body.prediction_id}", "select": "id"}

    # A duplicate insert can skip foreign key checks. Check visibility first so
    # retries cannot reveal or report success for another account's link.
    require_collection(await read_rows(*storage, "collections", params=collection_filter))
    if not await read_rows(*storage, "predictions", params=prediction_filter):
        raise HTTPException(status_code=404, detail="Forecast not found")
    try:
        await request_user_rows(
            *storage,
            "POST",
            "collection_items",
            body={"collection_id": str(collection_id), "prediction_id": str(body.prediction_id)},
            params={"select": "collection_id,prediction_id"},
            prefer="resolution=ignore-duplicates,return=representation",
        )
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 409:
            error = exc.response.json()
            if isinstance(error, dict) and error.get("code") == "23503":
                raise HTTPException(
                    status_code=404, detail="Collection or forecast not found"
                ) from None
        raise
    return Response(status_code=204)


@router.delete("/{collection_id}/items/{prediction_id}", status_code=204)
async def remove_forecast(collection_id: UUID, prediction_id: UUID, storage: Storage) -> Response:
    rows = await request_user_rows(
        *storage,
        "DELETE",
        "collection_items",
        params={
            "collection_id": f"eq.{collection_id}",
            "prediction_id": f"eq.{prediction_id}",
            "select": "prediction_id",
        },
        prefer="return=representation",
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Saved forecast not found")
    return Response(status_code=204)
