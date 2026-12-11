from math import log1p
from pathlib import Path
from typing import TYPE_CHECKING

import joblib
import numpy as np
import pandas as pd

if TYPE_CHECKING:
    from .forecast import ManualForecastRequest

MODEL_PATH = Path(__file__).with_name("model") / "scoutx-model.joblib"

# Raw phase4_features.csv columns the model consumes (everything except ids,
# dates, target, and the unknowable-at-serving `days_between`).
RAW_FEATURES = [
    "snapshot_value_eur", "position", "sub_position", "foot", "height_in_cm",
    "age", "previous_market_value", "days_since_previous_valuation",
    "valuation_count_365d", "value_change_from_previous", "goals_180d",
    "assists_180d", "minutes_played_180d", "yellow_cards_180d", "red_cards_180d",
    "appearances_180d", "goals_365d", "assists_365d", "minutes_played_365d",
    "yellow_cards_365d", "red_cards_365d", "appearances_365d",
    "appearance_data_available", "is_starting_180d", "is_substitute_180d",
    "is_captain_180d", "is_starting_365d", "is_substitute_365d",
    "is_captain_365d", "lineup_data_available", "previous_transfer_count",
    "days_since_last_transfer", "last_transfer_fee",
]
DERIVED_FEATURES = [
    "previous_to_snapshot_value_ratio", "snapshot_value_log",
    "has_transfer_history_derived", "minutes_per_appearance_180d",
    "minutes_per_appearance_365d", "snapshot_year_period",
]
ALL_FEATURES = RAW_FEATURES + DERIVED_FEATURES

_POSITION_MAP = {
    "forward": "Attack", "attack": "Attack",
    "midfielder": "Midfield", "midfield": "Midfield",
    "defender": "Defence", "defence": "Defence", "defense": "Defence",
    "goalkeeper": "Goalkeeper",
}


def load_model_bundle(path: Path = MODEL_PATH) -> dict:
    bundle = joblib.load(path)
    for key in ("model", "feature_columns", "numeric_features", "categorical_features", "model_version"):
        if key not in bundle:
            raise ValueError(f"Model bundle is missing {key!r}")
    return bundle


def _number(value: object) -> float | None:
    if value is None:
        return None
    try:
        number = float(str(value).replace(",", "").strip())
    except ValueError:
        return None
    return number if np.isfinite(number) else None


def _ratio(numerator: float | None, denominator: float | None) -> float | None:
    if numerator is None or not denominator:
        return None
    return numerator / denominator


def _derive(features: dict, snapshot_value: float | None, snapshot_date_iso: str | None) -> dict:
    features["snapshot_year_period"] = snapshot_date_iso[:4] if snapshot_date_iso else None
    features["snapshot_value_log"] = log1p(max(snapshot_value, 0.0)) if snapshot_value is not None else None
    previous = _number(features.get("previous_market_value"))
    features["previous_to_snapshot_value_ratio"] = _ratio(previous, snapshot_value)
    transfer_count = _number(features.get("previous_transfer_count"))
    features["has_transfer_history_derived"] = 1.0 if (transfer_count or 0) > 0 else 0.0
    for period in ("180d", "365d"):
        features[f"minutes_per_appearance_{period}"] = _ratio(
            _number(features.get(f"minutes_played_{period}")),
            _number(features.get(f"appearances_{period}")),
        )
    return features


def catalog_features(row: dict) -> dict:
    features: dict[str, object] = {name: (row.get(name) or None) for name in RAW_FEATURES}
    return _derive(features, _number(row.get("snapshot_value_eur")), (row.get("snapshot_date") or None))


def manual_features(request: "ManualForecastRequest") -> dict:
    details = request.snapshot_details
    features: dict[str, object] = {name: None for name in ALL_FEATURES}
    snapshot_value = float(request.snapshot_value_eur)
    features["snapshot_value_eur"] = snapshot_value
    if details.position:
        features["position"] = _POSITION_MAP.get(details.position.strip().casefold(), details.position.strip())
    if details.age is not None:
        features["age"] = float(details.age)
    if details.previous_market_value is not None:
        previous = float(details.previous_market_value)
        features["previous_market_value"] = previous
        features["value_change_from_previous"] = _ratio(snapshot_value - previous, previous)
    stats_365 = {
        "goals_365d": details.goals, "assists_365d": details.assists,
        "minutes_played_365d": details.minutes_played, "yellow_cards_365d": details.yellow_cards,
        "red_cards_365d": details.red_cards, "appearances_365d": details.appearances,
    }
    for name, value in stats_365.items():
        if value is not None:
            features[name] = float(value)
    features["appearance_data_available"] = 1.0 if any(v is not None for v in stats_365.values()) else 0.0
    features["lineup_data_available"] = 0.0
    return _derive(features, snapshot_value, request.snapshot_date.isoformat())


def predict_value(bundle: dict, features: dict) -> float:
    columns = bundle["feature_columns"]
    frame = pd.DataFrame([{column: features.get(column) for column in columns}])
    for column in bundle["numeric_features"]:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    for column in bundle["categorical_features"]:
        frame[column] = frame[column].astype(object).mask(frame[column].isna() | (frame[column] == ""), np.nan)
    estimate = bundle["model"].predict(frame[columns])[0]
    return max(0.0, float(estimate))
