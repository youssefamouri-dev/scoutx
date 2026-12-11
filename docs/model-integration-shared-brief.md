# Model integration — shared brief (multi-session)

Status: audit done 2026-12-11. **Not yet grilled / specced.** Every session on this
work MUST read this file first, then `GLOSSARY.md`, then its ticket. Update the
"Decisions" and "Session log" sections below instead of re-deriving facts.

## Goal (user intent)

Replace the baseline forecast with the trained ML model in the real prediction
flow:

- Catalog: predict the player's market value ~6 months after the **last
  snapshot date available for that player in the database**.
- Manual ("Enter own data"): predict ~6 months after the **snapshot date the
  user enters**.

## Files (moved 2026-12-11)

- `training/SCOUTX_Data_Wrangling_final.ipynb` — final notebook (was
  `docs/SCOUTX_Data_Wrangling_final (1).ipynb`). 84 cells.
- `training/phase4_features.csv` — its training data (was `docs/phase4_features.csv`).
  97,920 rows, 38 cols, 11,406 players, snapshots 2004-10-04…2025-12-31.
- `training/scoutx1.ipynb` — OLDER notebook (Lasso, `final_model`). Different
  model from the final notebook. Do not mix them.
- `docs/scoutx-web-integration-guide.md` — written against the OLD notebook
  (Lasso + log1p money features + `phase4_features_clean.csv`). Partially
  obsolete; see audit below.

## Audit findings (verified from the notebook + CSV, 2026-12-11)

### Good

1. Target is genuinely ~6 months ahead: `days_between` ∈ [150, 210],
   median 181, for all 97,920 rows. `target_value_eur` = next valuation.
2. Chronological train/val/test split on `target_date` (notebook cell 69);
   model selected on validation only (cell 75). No target leakage into X
   (cell 68 drops `player_id`, dates, target); EDA-derived columns dropped.
3. Preprocessing is a proper fitted `Pipeline`/`ColumnTransformer`
   (median impute + scale numeric; most-frequent + one-hot categorical),
   fit on train only (cell 73). Serving only needs raw feature values.
4. Selected model: **ExtraTrees** (250 trees). Validation MAE €1,522,162;
   test MAE €2,024,171, R² 0.92 (cells 73/75). Beats RandomForest slightly;
   median baseline MAE €6,046,225. NOTE: this is NOT compared against the
   app's carry-forward baseline — that comparison still needs doing.
5. App-side horizon already exists: `backend/forecast.py:45` `add_calendar_months`,
   `BASELINE_MONTHS = 6`, used at `backend/forecast.py:115`;
   catalog snapshot = latest valuation (`backend/catalog.py:58-77`),
   manual snapshot date = user input (`backend/forecast.py:69-76`).

### Blockers / not good (must fix before "real" prediction)

B1. **No model artifact exists.** The notebook never calls `joblib.dump` /
    `pickle` (searched all 84 cells). Cell 82 only exports CSVs. The fitted
    `best_model` lived in a Colab session. → Must re-run training from
    `phase4_features.csv` and export the artifact (joblib), pin library
    versions. ExtraTrees(250) on 45k rows may produce a very large artifact —
    measure it; consider fewer trees / RandomForest / compression.

B2. **`days_between` is a model feature** (not dropped in cell 68; importance
    ~0.00 but present). At serving time the future horizon is unknown.
    Options: fix it to 182, or retrain without it. Retraining without it is
    cleaner and lets us also decide B3.

B3. **Refit scope undecided.** Notebook model was fit on train split only
    (pre-2019-06-02). For serving, refit on all data (incl. val+test) usually
    helps but then reported metrics no longer describe the shipped model.
    Decide in grilling; record in an ADR.

B4. **Catalog cannot build model features today.** `backend/catalog.py` only
    loads `players.csv` + latest `player_valuations.csv` row. The model needs
    40 features (below): 180d/365d appearance & lineup windows,
    previous valuation + change/ratio/log derivations, transfer history,
    `snapshot_year_period`, etc. The raw sources exist locally in
    `backend/data/` (`appearances.csv` 198MB, `game_lineups.csv` 416MB,
    `transfers.csv` 18MB — all gitignored) but the script that generated
    `phase4_features.csv` from them is NOT in the repo.
    Two routes (decide in grilling):
      a. Serving catalog = latest `phase4_features.csv` row per player.
         Simple, works today, but only 11,406 players and that snapshot is
         NEVER the player's latest valuation (verified: 0/11,406 match;
         e.g. Haaland phase4-latest 2025-12-09 vs catalog-latest 2026-06-03)
         because `phase4` rows require a known future target.
      b. Rebuild the feature builder from raw tables for the latest
         valuation, reverse-engineering/validating against `phase4` rows.
         Truly "6 months from last snapshot in DB", but a bigger ticket.

B5. **Manual form does not map to model features.** Frontend/manual API
    (`frontend/src/main.ts:77-90`, `backend/forecast.py:53-66`) collects
    club/competition/nationality + one set of season stats, with position
    vocabulary Goalkeeper/Defender/Midfielder/Forward. Model wants:
    180d AND 365d windows, starting/substitute/captain flags,
    previous valuation history, transfer fields, `sub_position`, `foot`,
    height; position vocabulary is Attack/Midfield/Defence/Goalkeeper/Missing.
    Pipeline imputes NaNs with train medians, and importance is dominated by
    `snapshot_value_eur` (0.38) + `snapshot_value_log` (0.34) +
    `previous_market_value` (0.19), so a sparse manual row can still predict —
    but the mapping (e.g. enter stats → populate both windows? leave
    previous-value fields empty?) is a product decision, not an accident.

B6. **No ML dependencies in the app.** `backend/requirements.txt` has no
    numpy/pandas/scikit-learn/joblib. Artifact loading must pin versions
    matching the training environment.

B7. **"6 months" is approximate in training** (150–210 days to next
    valuation, not calendar +6mo). Showing `add_calendar_months(snapshot, 6)`
    is acceptable if labelled an estimate (guide already says this), but the
    UI/docs must not claim exactness. Test MAE ~€2.0M — show "estimate".

B8. `snapshot_year_period` (e.g. "2017") is a categorical feature. Future
    years are unseen → one-hot all-zero (handle_unknown="ignore"). Acceptable
    degradation; note it, or drop the column on retrain.

### The 40 model features (derived in notebook cells 23/26/50, X built cell 68)

Raw from CSV (34): snapshot_value_eur, days_between, position, sub_position,
foot, height_in_cm, age, previous_market_value, days_since_previous_valuation,
valuation_count_365d, value_change_from_previous, goals_180d, assists_180d,
minutes_played_180d, yellow_cards_180d, red_cards_180d, appearances_180d,
goals_365d, assists_365d, minutes_played_365d, yellow_cards_365d,
red_cards_365d, appearances_365d, appearance_data_available, is_starting_180d,
is_substitute_180d, is_captain_180d, is_starting_365d, is_substitute_365d,
is_captain_365d, lineup_data_available, previous_transfer_count,
days_since_last_transfer, last_transfer_fee.
Derived (6): previous_to_snapshot_value_ratio, snapshot_value_log,
has_transfer_history_derived, minutes_per_appearance_180d,
minutes_per_appearance_365d, snapshot_year_period.
Categoricals: position, sub_position, foot, snapshot_year_period (cell 73).
Missingness to expect: appearance stats 27.8% missing, lineup 18.5%,
last_transfer_fee 63.7%, days_since_last_transfer 56.0%.

## Current prediction flow (baseline, to be replaced)

`POST /api/predictions` (`backend/main.py:65-92`) → `baseline_forecast()`
(`backend/forecast.py:99-119`, `model_version="baseline-v1"`, predicted =
snapshot value) → stored via Supabase. Frontend already calls this endpoint
for both catalog (`player_id`) and manual payloads (`frontend/src/main.ts:272-275`).
So integration = swap `baseline_forecast` internals for model prediction +
feature building; API shape and storage (`model_version` field!) stay.

## Recommended flow (ask-matt main flow) — NOT direct implement

This is multi-session (>120k context if done naively) with unresolved product
decisions (B2/B3/B4/B5). Do NOT just implement. Use:

1. `/grill-with-docs` (this session is step 0: audit + this brief) — settle
   B2, B3, B4 route, B5 manual mapping, artifact size limit.
2. `/to-spec` → `/to-tickets` (blockers-first), keep 1–3 in one context window.
3. `/implement` per ticket, `/clear` between tickets, each driven by `/tdd`,
   closed with `/code-review`. Or `/implement-spec` for the whole spec.
4. `/retro` at the end.

### Proposed ticket slices (confirm in grilling/to-tickets, don't publish yet)

80/20 tickets (revised 2026-12-11; route (b) and ablation CUT):

T1. Retrain + export artifact: reproduce notebook metrics, drop
    `days_between`, refit on all data, export joblib bundle (model +
    feature list + `model_version`); [VERIFY] one known row in a fresh
    process; record artifact size (contingency: 100 trees if huge);
    a minimal model card (data, horizon, split, metrics, limitations).
    Blocked by: none (decisions above).
T2. Backend predict: load artifact in lifespan; serving catalog from latest
    `phase4` row per player (route a); sparse manual mapping per Q4;
    real predict in `/api/predictions` replacing `baseline_forecast`
    internals (`model_version` bump); add sklearn etc. to requirements.
    Blocked by T1.
T3. Frontend + tests + demo: previous-value field, position vocabulary fix,
    remove "Trained model under development" note (`frontend/src/main.ts:78`),
    honest estimate/horizon wording; update tests (model_version, predicted
    ≠ snapshot, 401/404 unchanged); demo both flows end-to-end. Blocked by T2.

## Next-session prompts

Session A (grilling — start here):
"Read docs/model-integration-shared-brief.md and GLOSSARY.md. Run
/grill-with-docs for the model integration: settle B2 (days_between), B3
(refit on all data?), B4 (phase4-latest serving catalog vs rebuild from raw
tables?), B5 (manual-form mapping), and the artifact size/version policy.
Record decisions in the brief's Decisions section (and ADRs if hard to
reverse). Don't write code."

Session B (spec + tickets, same unbroken window as A if possible):
"Using docs/model-integration-shared-brief.md and the Decisions recorded
there, run /to-spec then /to-tickets for model integration. Present the
ticket breakdown with blocking edges for my approval before publishing to
GitHub Issues (see docs/agents/issue-tracker.md)."

Session C+ (one per ticket, fresh context each):
"Implement ticket <N> from the model-integration spec. Read
docs/model-integration-shared-brief.md first. Use /tdd red-green slices and
finish with /code-review (Standards + Spec). Acceptance: <paste ticket>."

## Guiding principle (2026-12-11, user): university project, 80/20

80% of the quality for 20% of the effort; respectable and honest rather than
perfect. A professor should see sound methodology, a *real* model in the app,
honest metrics, and stated limitations. Anything below marked CUT is out of
scope (future work), however nice.

## Decisions

- Q1 `days_between` (2026-12-11, user agreed): **exclude on retrain** — it is
  unknowable at prediction time. Quantify the cost (validation MAE with vs
  without) in T1 rather than assuming.
- Q2 refit scope (**recommended under 80/20: keep, it's cheap**): two steps —
  (i) reproduce the notebook model exactly and verify one known prediction,
  then (ii) ship a refit of the *final* recipe on all 97,920 rows. Selection
  was already honestly done on validation/test; refitting only adds the most
  recent market era (2022–2026) the train-only model never saw. The notebook's
  reported metrics then describe the *recipe*, not the exact shipped artifact:
  label via `model_version` and note it in the ADR. Same script, one extra fit —
  minutes of compute, no new design work.
- Q3 catalog route (**REVISED under 80/20: route (a) only**): serving catalog =
  latest `phase4_features.csv` row per player (11,406 players). Exact training
  rows → zero feature mismatch, verifiable, no builder to write.
  Route (b) (rebuild features from raw tables for the true latest valuation)
  is **CUT — future work**, named as a limitation. Honest wording everywhere:
  "forecast from the player's snapshot in the serving catalog", snapshot date
  displayed, never claimed to be the latest valuation in the raw DB.
- Q4 manual form (**REVISED under 80/20: no ablation study**): ship the full
  model minus `days_between`. Trimming features only paid off for route (b),
  which is cut; with route (a) the catalog already supplies all 40 features,
  and the pipeline already imputes missing values (28–64% missing in training
  by design). Manual mapping is sparse and mechanical:
  - Entered season stats (appearances, minutes, goals, assists, yellow/red)
    fill the **365d** features only; all 180d and lineup features stay missing
    → median-imputed. `appearance_data_available=1` iff any stat entered,
    `lineup_data_available=0`.
  - Add ONE new form field: previous market value (optional) — it is the #3
    feature (importance 0.19); backend derives
    `previous_to_snapshot_value_ratio`, `value_change_from_previous`,
    `snapshot_value_log`, `minutes_per_appearance_365d`,
    `snapshot_year_period` from the date. Absent previous value → those stay
    missing and are imputed.
  - Fix position vocabulary to the model's: Attack / Midfield / Defence /
    Goalkeeper. Club/competition/nationality stay stored display details,
    never model inputs (say so in the form/docs).
  - The user's ablation idea survives only as an optional one-line check in
    T1 *if* artifact size is a problem: measure size; if huge, reduce
    `n_estimators` 250→100 and re-check validation MAE. No feature search.

## Session log

- 2026-12-11: Audit only. Moved notebook+CSV docs/ → training/. No code changed.
  Current flow verified as baseline carry-forward (`backend/forecast.py:99-119`).
- 2026-12-11: Implemented (80/20 scope, user confirmed by starting Option 1).
  Q2/Q3/Q4 recommendations adopted as revised above. `training/train_model.py`
  reproduces the notebook exactly (val MAE €1,522,162 / test €2,024,171 with
  `days_between`, 250 trees); final recipe drops `days_between`
  (test MAE €2,017,628 @250 trees, €2,020,941 @100 trees — shipped 100,
  artifact 150 MB, refit on all 97,920 rows, `backend/model/scoutx-model.joblib`,
  gitignored). Backend: `backend/model_predict.py`, `backend/serving_catalog.py`,
  real predict in `backend/main.py`, manual sparse mapping + previous-value
  field. Frontend: previous-value field, model position vocabulary, honest
  copy. 25 backend tests pass (stub bundle), frontend builds, live check:
  Haaland €200M → €198.2M, manual €1.25M → €1.41M. Model card:
  `docs/model-card.md` (includes honest carry-forward comparison: test MAE
  €1,860,436 beats the model's €2,020,941). **Uncommitted** at time of writing.
