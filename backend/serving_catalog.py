import csv
from dataclasses import dataclass
from datetime import date
from functools import cache
from pathlib import Path

from .catalog import PlayerSnapshot
from .model_predict import catalog_features

PHASE4_CSV = Path(__file__).resolve().parent.parent / "training" / "phase4_features.csv"


@dataclass(frozen=True)
class ServingPlayer:
    snapshot: PlayerSnapshot
    features: dict


def _int_or_none(value: str | None) -> int | None:
    try:
        return int(float(str(value).replace(",", "").strip()))
    except (TypeError, ValueError):
        return None


@cache
def load_serving_catalog(data_dir: Path, phase4_csv: Path) -> dict[str, ServingPlayer]:
    """Latest phase4_features row per player (route a in the shared brief),
    named via players.csv. Players without a name or a usable snapshot are skipped."""
    names: dict[str, str] = {}
    with (data_dir / "players.csv").open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            name = (row.get("name") or "").strip()
            if row.get("player_id") and name:
                names[row["player_id"]] = name

    latest: dict[str, tuple[tuple[str, str, str], dict]] = {}
    with phase4_csv.open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            player_id = row.get("player_id")
            if player_id not in names:
                continue
            try:
                snapshot_date = date.fromisoformat(row.get("snapshot_date") or "")
                value = int(float((row.get("snapshot_value_eur") or "").replace(",", "")))
            except ValueError:
                continue
            if value < 0:
                continue
            key = (snapshot_date.isoformat(), row.get("target_date") or "", str(value))
            if player_id not in latest or key > latest[player_id][0]:
                latest[player_id] = (key, row)

    players: dict[str, ServingPlayer] = {}
    for player_id, (_, row) in latest.items():
        snapshot_date = date.fromisoformat(row["snapshot_date"])
        details: dict[str, str | int] = {}
        for field in ("position", "sub_position", "foot"):
            text = (row.get(field) or "").strip()
            if text:
                details[field] = text
        for field in ("height_in_cm", "age"):
            number = _int_or_none(row.get(field))
            if number is not None:
                details[field] = number
        snapshot = PlayerSnapshot(
            player_id=player_id,
            player_name=names[player_id],
            snapshot_date=snapshot_date,
            snapshot_value_eur=int(float((row.get("snapshot_value_eur") or "0").replace(",", ""))),
            snapshot_details=details,
        )
        players[player_id] = ServingPlayer(snapshot=snapshot, features=catalog_features(row))
    return players
