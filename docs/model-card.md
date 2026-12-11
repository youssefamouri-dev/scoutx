# ScoutX model card — extratrees-v1

## What it is

An ExtraTrees regressor (`extratrees-v1`) that estimates a player's market
value about six months after a snapshot. It replaces the earlier carry-forward
baseline (`baseline-v1`) in `POST /api/predictions`. The forecast date shown in
the app is the snapshot date plus six calendar months; training targets are
the next recorded valuation 150–210 days after the snapshot (median 181), so
the horizon is approximate and every result is an estimate.

## Training data and method

Source: `training/phase4_features.csv` — 97,920 player-snapshot rows, 11,406
players, snapshots 2004-10-04 to 2025-12-31. Notebook:
`training/SCOUTX_Data_Wrangling_final.ipynb`. Reproducible retraining script:
`training/train_model.py`.

- Chronological split on the target date (train 45,214 / validation 21,983 /
  test 30,723 rows). Model selection used validation only.
- Preprocessing fitted on train only: median imputation + standard scaling
  for numeric features; most-frequent imputation + one-hot encoding for
  `position`, `sub_position`, `foot`, `snapshot_year_period`.
- 39 features: the snapshot value, previous valuation and its derived
  ratio/change/log values, age/height, 180d and 365d appearance and lineup
  statistics, and transfer history. `days_between` is excluded because it is
  unknowable when a fresh prediction is requested (removing it changed test
  MAE by −0.3%, i.e. nothing).
- Shipped artifact: ExtraTrees with 100 trees, `min_samples_leaf=2`,
  `random_state=42`, refit on all 97,920 rows after selection. 250 trees were
  also evaluated; 100 trees cost +0.16% test MAE and cut the artifact from
  375 MB to 150 MB. Metrics below describe the recipe evaluated on held-out
  splits, not the exact refit artifact.

## Held-out performance (final recipe, without `days_between`)

| Model | Validation MAE | Test MAE | Test R² |
| --- | --- | --- | --- |
| Median baseline | €6,046,225 | — | — |
| ExtraTrees (250 trees) | €1,515,893 | €2,017,628 | 0.920 |
| **ExtraTrees (100 trees, shipped)** | **€1,518,410** | **€2,020,941** | **0.919** |
| Carry-forward snapshot value | — | €1,860,436 | 0.920 |

Honest note: on the test split the naive carry-forward has a *lower* MAE than
the model (RMSE is ~equal: €4.43M vs €4.45M). The model is shipped because it
uses form/history signals and its errors differ by player segment, but users
and examiners should read the forecast as a noisy estimate (typical error
≈ €2M), not as a precise valuation. Reproducing the notebook's original
recipe (250 trees, with `days_between`) gives exactly its published numbers:
validation MAE €1,522,162, test MAE €2,024,171.

## Serving in the app

- Catalog forecasts use each player's latest `phase4_features.csv` row (serving
  catalog of 11,406 players, named via `players.csv`). That snapshot is the
  latest row that has a following valuation in the training data; it is not
  necessarily the player's latest raw valuation.
- Manual forecasts map the entered season statistics to the 365-day features;
  180-day, lineup, and transfer features stay missing and are median-imputed
  by the pipeline, exactly as in training (28–64% missing by design).
  `previous_market_value` is the one extra manual field; the app derives the
  ratio/log/change features from it and from the snapshot date.
- Library versions are pinned in `backend/requirements.txt`
  (scikit-learn 1.10.0, pandas 2.3.3, numpy 2.5.5, joblib 1.6.0). The artifact
  (`backend/model/scoutx-model.joblib`, ~150 MB, gitignored) loads in ~26 s.

## Limitations / future work

- Players outside the 11,406-player serving catalog cannot get catalog
  forecasts.
- Rebuilding features for each player's true latest valuation from the raw
  `appearances`/`game_lineups`/`transfers` tables is future work.
- `snapshot_year_period` values after the training range are unseen categories
  (encoded as all-zero); dropping that feature is a candidate for a future
  retrain, as is a proper comparison against carry-forward on validation.
- No uncertainty interval is shown; a ±MAE band would be a cheap improvement.
