import csv
from datetime import date, datetime
from functools import cache
from pathlib import Path
from typing import NamedTuple

from pydantic import BaseModel


DATA_DIR = Path(__file__).with_name("data")
DOMESTIC_COMPETITION_NAMES = {
    "ES1": "La Liga",
    "FR1": "Ligue 1",
    "GB1": "Premier League",
    "IT1": "Serie A",
    "L1": "Bundesliga",
}


class CatalogPlayer(BaseModel):
    player_id: str
    player_name: str
    snapshot_date: date
    snapshot_details: dict[str, str | int]


class PlayerSnapshot(CatalogPlayer):
    snapshot_value_eur: int


class _Valuation(NamedTuple):
    date: date
    value_eur: int
    club_name: str
    competition_id: str


def _age_at_snapshot(birth_date: str, snapshot_date: date) -> int | None:
    try:
        birthday = datetime.fromisoformat(birth_date).date()
    except ValueError:
        return None
    if birthday > snapshot_date:
        return None
    before_birthday = (snapshot_date.month, snapshot_date.day) < (birthday.month, birthday.day)
    return snapshot_date.year - birthday.year - int(before_birthday)


@cache
def load_catalog(data_dir: Path) -> dict[str, PlayerSnapshot]:
    with (data_dir / "players.csv").open(encoding="utf-8-sig", newline="") as file:
        players = {
            row["player_id"]: row
            for row in csv.DictReader(file)
            if row["player_id"] and (row["name"] or "").strip()
        }

    latest: dict[str, _Valuation] = {}
    with (data_dir / "player_valuations.csv").open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            player_id = row["player_id"]
            if player_id not in players:
                continue
            try:
                snapshot_date = date.fromisoformat(row["date"] or "")
                value = int(row["market_value_in_eur"] or "")
            except ValueError:
                continue
            previous = latest.get(player_id)
            if value < 0 or (previous and snapshot_date <= previous.date):
                continue
            latest[player_id] = _Valuation(
                snapshot_date,
                value,
                (row.get("current_club_name") or "").strip(),
                (row.get("player_club_domestic_competition_id") or "").strip(),
            )

    ordered_ids = sorted(
        latest, key=lambda player_id: (players[player_id]["name"].strip().casefold(), player_id)
    )
    snapshots: dict[str, PlayerSnapshot] = {}
    for player_id in ordered_ids:
        player = players[player_id]
        valuation = latest[player_id]
        details: dict[str, str | int] = {}
        if valuation.club_name and valuation.club_name.casefold() != "unknown":
            details["club_name"] = valuation.club_name
        if valuation.competition_id and valuation.competition_id.casefold() != "unknown":
            details["competition"] = DOMESTIC_COMPETITION_NAMES.get(
                valuation.competition_id, valuation.competition_id
            )
        age = _age_at_snapshot((player.get("date_of_birth") or "").strip(), valuation.date)
        if age is not None:
            details["age"] = age
        for field in ("position", "sub_position", "country_of_citizenship", "foot", "image_url"):
            text = (player.get(field) or "").strip()
            if text:
                details[field] = text
        for field in ("height_in_cm", "international_caps", "international_goals"):
            number = (player.get(field) or "").strip()
            if number.isascii() and number.isdigit():
                details[field] = int(number)

        snapshots[player_id] = PlayerSnapshot(
            player_id=player_id,
            player_name=player["name"].strip(),
            snapshot_date=valuation.date,
            snapshot_value_eur=valuation.value_eur,
            snapshot_details=details,
        )
    return snapshots
