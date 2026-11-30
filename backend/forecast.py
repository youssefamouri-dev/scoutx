from calendar import monthrange
from datetime import date
from typing import Literal
from uuid import UUID

from .catalog import PlayerSnapshot


class CatalogForecast(PlayerSnapshot):
    id: UUID
    source: Literal["catalog"]
    forecast_date: date
    predicted_value_eur: int
    model_version: str


def baseline_catalog_forecast(snapshot: PlayerSnapshot) -> dict[str, object]:
    snapshot_date = snapshot.snapshot_date
    year_offset, month_index = divmod(snapshot_date.month - 1 + 6, 12)
    year = snapshot_date.year + year_offset
    month = month_index + 1
    day = min(snapshot_date.day, monthrange(year, month)[1])
    return {
        **snapshot.model_dump(mode="json"),
        "source": "catalog",
        "forecast_date": date(year, month, day).isoformat(),
        "predicted_value_eur": snapshot.snapshot_value_eur,
        "model_version": "baseline-v1",
    }
