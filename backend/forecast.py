from calendar import monthrange
from datetime import date
from math import isfinite
from re import fullmatch
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    JsonValue,
    StrictInt,
    field_validator,
)

from .catalog import PlayerSnapshot


ForecastSource = Literal["catalog", "manual"]
NonNegativeInt = Annotated[StrictInt, Field(ge=0)]
BASELINE_MONTHS = 6


def require_nonblank(value: str) -> str:
    if not value.strip():
        raise ValueError("Enter a nonblank value or omit the field")
    return value


def validate_starting_value(value: object) -> int | float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Enter the starting EUR value as a number")
    if value < 0 or (isinstance(value, float) and not isfinite(value)):
        raise ValueError("Enter a finite, nonnegative starting EUR value")
    return value


NonBlankText = Annotated[str, AfterValidator(require_nonblank)]
StartingValueEUR = Annotated[int | float, BeforeValidator(validate_starting_value)]


def add_calendar_months(start: date, months: int) -> date:
    year_offset, month_index = divmod(start.month - 1 + months, 12)
    year = start.year + year_offset
    month = month_index + 1
    day = min(start.day, monthrange(year, month)[1])
    return date(year, month, day)


class ManualPlayerDetails(BaseModel):
    model_config = ConfigDict(extra="forbid")

    club_name: NonBlankText | None = None
    competition: NonBlankText | None = None
    position: NonBlankText | None = None
    age: Annotated[StrictInt, Field(ge=1, le=100)] | None = None
    nationality: NonBlankText | None = None
    appearances: NonNegativeInt | None = None
    minutes_played: NonNegativeInt | None = None
    goals: NonNegativeInt | None = None
    assists: NonNegativeInt | None = None
    yellow_cards: NonNegativeInt | None = None
    red_cards: NonNegativeInt | None = None
    previous_market_value: StartingValueEUR | None = None


class ManualForecastRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: Literal["manual"]
    player_name: NonBlankText | None = None
    snapshot_date: Annotated[date, Field(le=add_calendar_months(date.max, -BASELINE_MONTHS))]
    snapshot_value_eur: StartingValueEUR
    snapshot_details: ManualPlayerDetails = Field(default_factory=ManualPlayerDetails)

    @field_validator("snapshot_date", mode="before")
    @classmethod
    def require_calendar_date(cls, value: object) -> object:
        if not isinstance(value, str) or not fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            raise ValueError("Enter a snapshot date in YYYY-MM-DD format")
        return value


class Forecast(BaseModel):
    id: UUID
    source: ForecastSource
    player_id: str | None
    player_name: str | None
    snapshot_details: dict[str, JsonValue]
    snapshot_date: date
    forecast_date: date
    snapshot_value_eur: int | float
    predicted_value_eur: int | float
    model_version: str


def build_forecast(
    snapshot: PlayerSnapshot | ManualForecastRequest,
    predicted_value_eur: float,
    model_version: str,
) -> dict[str, object]:
    snapshot_date = snapshot.snapshot_date
    if isinstance(snapshot, PlayerSnapshot):
        source: ForecastSource = "catalog"
        player_id = snapshot.player_id
        details = snapshot.snapshot_details
    else:
        source = snapshot.source
        player_id = None
        details = snapshot.snapshot_details.model_dump(exclude_unset=True)
    return {
        "source": source,
        "player_id": player_id,
        "player_name": snapshot.player_name,
        "snapshot_details": details,
        "snapshot_date": snapshot_date.isoformat(),
        "forecast_date": add_calendar_months(snapshot_date, BASELINE_MONTHS).isoformat(),
        "snapshot_value_eur": snapshot.snapshot_value_eur,
        "predicted_value_eur": round(predicted_value_eur),
        "model_version": model_version,
    }
