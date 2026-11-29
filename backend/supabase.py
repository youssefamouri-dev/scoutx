from typing import Literal

import httpx
from pydantic import SecretStr, TypeAdapter

from .auth import SupabaseSession, user_headers


UserTable = Literal["collections", "collection_items", "predictions"]
_rows_adapter = TypeAdapter(list[dict[str, object]])
_forecast_columns = (
    "source",
    "player_id",
    "player_name",
    "snapshot_details",
    "snapshot_date",
    "forecast_date",
    "snapshot_value_eur",
    "predicted_value_eur",
    "model_version",
)


async def read_rows(
    client: httpx.AsyncClient,
    publishable_key: str,
    session: SupabaseSession,
    table: UserTable,
    *,
    params: dict[str, str] | None = None,
) -> list[dict[str, object]]:
    response = await client.get(
        f"rest/v1/{table}",
        headers=user_headers(publishable_key, session.access_token),
        params=params,
    )
    response.raise_for_status()
    return _rows_adapter.validate_json(response.content)


async def insert_forecast(
    client: httpx.AsyncClient,
    secret_key: SecretStr,
    session: SupabaseSession,
    forecast: dict[str, object],
) -> dict[str, object]:
    row = {column: forecast[column] for column in _forecast_columns if column in forecast}
    response = await client.post(
        "rest/v1/predictions",
        headers={
            "apikey": secret_key.get_secret_value(),
            "Prefer": "return=representation",
        },
        json={**row, "owner_id": str(session.account_id)},
    )
    response.raise_for_status()
    [row] = _rows_adapter.validate_json(response.content)
    return row
