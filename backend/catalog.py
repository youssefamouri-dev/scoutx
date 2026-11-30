import csv
from datetime import date
from functools import cache
from pathlib import Path
from typing import NamedTuple

from pydantic import BaseModel


DATA_DIR = Path(__file__).with_name("data")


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
                snapshot_date, value, (row.get("current_club_name") or "").strip()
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
