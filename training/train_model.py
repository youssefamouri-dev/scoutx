
import json
import sys
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "training" / "phase4_features.csv"
ARTIFACT = ROOT / "backend" / "model" / "scoutx-model.joblib"
MODEL_VERSION = "extratrees-v1"
TARGET = "target_value_eur"
DROP_FROM_X = [
    "player_id", "snapshot_date", "target_date", TARGET,
    "snapshot_year", "snapshot_month", "snapshot_quarter",
    "snapshot_year_month", "snapshot_month_period", "snapshot_weekday",
    "target_year", "target_month", "target_quarter",
    "age_group", "snapshot_value_group",
]


def build_frame() -> pd.DataFrame:
    df = pd.read_csv(DATA, parse_dates=["snapshot_date", "target_date"])
    df["snapshot_year"] = df["snapshot_date"].dt.year
    df["snapshot_month"] = df["snapshot_date"].dt.month
    df["snapshot_quarter"] = df["snapshot_date"].dt.quarter
    df["snapshot_year_month"] = df["snapshot_date"].dt.to_period("M").astype("string")
    df["target_year"] = df["target_date"].dt.year
    df["target_month"] = df["target_date"].dt.month
    df["previous_to_snapshot_value_ratio"] = (
        df["previous_market_value"] / df["snapshot_value_eur"].replace(0, np.nan)
    )
    df["snapshot_value_log"] = np.log1p(df["snapshot_value_eur"].clip(lower=0))
    if "previous_transfer_count" in df.columns:
        df["has_transfer_history_derived"] = (
            df["previous_transfer_count"].fillna(0) > 0
        ).astype(int)
    for period in ["180d", "365d"]:
        df[f"minutes_per_appearance_{period}"] = (
            df[f"minutes_played_{period}"] / df[f"appearances_{period}"].replace(0, np.nan)
        )
    df["snapshot_year_period"] = df["snapshot_date"].dt.to_period("Y").astype("string")
    return df


def design(df: pd.DataFrame, *, exclude_days_between: bool):
    cols = [c for c in DROP_FROM_X if c in df.columns]
    if exclude_days_between:
        cols.append("days_between")
    X = df.drop(columns=cols, errors="ignore").copy()
    y = pd.to_numeric(df[TARGET], errors="coerce")
    valid = y.notna() & (y >= 0) & df["target_date"].notna()
    return X.loc[valid].copy(), y.loc[valid].copy(), df.loc[valid, "target_date"].copy()


def clean_features(X: pd.DataFrame) -> pd.DataFrame:
    X = X.copy()
    for col in X.columns:
        if pd.api.types.is_bool_dtype(X[col].dtype):
            X[col] = X[col].map({True: 1.0, False: 0.0}).astype(float)
        elif pd.api.types.is_numeric_dtype(X[col].dtype):
            X[col] = pd.to_numeric(X[col], errors="coerce").astype(float)
        else:
            X[col] = X[col].astype(object)
            X[col] = X[col].mask(X[col].isna(), np.nan)
    return X


def make_pipe(X_train: pd.DataFrame, model) -> Pipeline:
    numeric = X_train.select_dtypes(include=["number"]).columns.tolist()
    categorical = X_train.select_dtypes(include=["object", "category", "string"]).columns.tolist()
    preprocessor = ColumnTransformer(
        transformers=[
            ("num", Pipeline([("imputer", SimpleImputer(strategy="median")), ("scaler", StandardScaler())]), numeric),
            ("cat", Pipeline([("imputer", SimpleImputer(strategy="most_frequent")), ("encoder", OneHotEncoder(handle_unknown="ignore"))]), categorical),
        ],
        remainder="drop",
    )
    return Pipeline([("preprocessor", preprocessor), ("model", model)])


def metrics(y_true, y_pred) -> dict:
    return {
        "MAE_EUR": float(mean_absolute_error(y_true, y_pred)),
        "RMSE_EUR": float(np.sqrt(mean_squared_error(y_true, y_pred))),
        "R2": float(r2_score(y_true, y_pred)),
    }


import os

TREE_COUNT = int(os.environ.get("TREE_COUNT", "100"))  # shipped artifact; see model card


def extra_trees() -> ExtraTreesRegressor:
    return ExtraTreesRegressor(n_estimators=TREE_COUNT, min_samples_leaf=2, random_state=42, n_jobs=-1)


def split(X, y, dates):
    unique_dates = np.sort(dates.dropna().unique())
    cut70 = unique_dates[int(len(unique_dates) * 0.70)]
    cut85 = unique_dates[int(len(unique_dates) * 0.85)]
    train = dates < cut70
    val = (dates >= cut70) & (dates < cut85)
    test = dates >= cut85
    return (X.loc[train], y.loc[train], X.loc[val], y.loc[val], X.loc[test], y.loc[test])


def evaluate() -> dict:
    df = build_frame()
    results = {}
    recipes = [("notebook_recipe_with_days_between", False), ("final_recipe_without_days_between", True)]
    if os.environ.get("ONLY_FINAL"):
        recipes = recipes[1:]
    for label, exclude in recipes:
        X_all, y_all, dates_all = design(df, exclude_days_between=exclude)
        X_train, y_train, X_val, y_val, X_test, y_test = split(X_all, y_all, dates_all)
        X_train, X_val, X_test = clean_features(X_train), clean_features(X_val), clean_features(X_test)
        y_train, y_val, y_test = (pd.to_numeric(s, errors="coerce") for s in (y_train, y_val, y_test))
        print(f"{label}: X={X_all.shape} train={X_train.shape} val={X_val.shape} test={X_test.shape}", flush=True)
        entry = {}
        for name, model in [("Baseline_median", DummyRegressor(strategy="median")), ("Extra_Trees", extra_trees())]:
            start = time.time()
            pipe = make_pipe(X_train, model)
            pipe.fit(X_train, y_train)
            entry[name] = {"validation": metrics(y_val, pipe.predict(X_val))}
            if name == "Extra_Trees":
                entry[name]["test"] = metrics(y_test, pipe.predict(X_test))
            print(f"  {name}: {entry[name]} ({time.time() - start:.0f}s)", flush=True)
        # carry-forward baseline on test (what the app does today)
        carry = X_test["snapshot_value_eur"].to_numpy(dtype=float)
        entry["carry_forward_test"] = metrics(y_test.to_numpy(dtype=float), np.maximum(carry, 0))
        results[label] = entry
    return results


def fit_final() -> dict:
    df = build_frame()
    X_all, y_all, _ = design(df, exclude_days_between=True)
    X_all = clean_features(X_all)
    y_all = pd.to_numeric(y_all, errors="coerce")
    start = time.time()
    pipe = make_pipe(X_all, extra_trees())
    pipe.fit(X_all, y_all)
    print(f"final fit on {X_all.shape} in {time.time() - start:.0f}s", flush=True)
    ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {
            "model": pipe,
            "feature_columns": X_all.columns.tolist(),
            "numeric_features": X_all.select_dtypes(include=["number"]).columns.tolist(),
            "categorical_features": X_all.select_dtypes(include=["object", "category", "string"]).columns.tolist(),
            "model_version": MODEL_VERSION,
            "sklearn_version": sklearn.__version__,
        },
        ARTIFACT,
        compress=3,
    )
    info = {"artifact": str(ARTIFACT), "size_mb": round(ARTIFACT.stat().st_size / 1e6, 1),
            "feature_columns": X_all.columns.tolist(), "n_rows": int(len(X_all))}
    print(json.dumps(info, indent=2))
    return info


if __name__ == "__main__":
    stage = sys.argv[1] if len(sys.argv) > 1 else "evaluate"
    if stage == "evaluate":
        out = evaluate()
        ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
        (ARTIFACT.parent / "evaluation.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
        print(json.dumps(out, indent=2))
    elif stage == "fit-final":
        fit_final()
    else:
        raise SystemExit(f"unknown stage {stage!r}")
