# ScoutX web integration guide

> **Superseded (2026-12-11):** this guide describes the older Lasso notebook
> (`training/scoutx1.ipynb`). The shipped model is ExtraTrees — see
> `docs/model-card.md` and `docs/model-integration-shared-brief.md`.

Use **vanilla TypeScript, HTML, and CSS with Vite** for the browser, **FastAPI** for the Python backend, and **SQLite with SQLModel** for the first version. FastAPI can run your existing scikit-learn model in the same process that handles accounts and collections. Start by reproducing one notebook prediction in a fresh Python process. Then build the web flow around it.

**Read and practice for 10 minutes.** You can stop when you can explain how a player name becomes a dated forecast, where the model lives, and why one user’s collection can only contain their own predictions.

## What happens when someone searches for a player?

Imagine a signed-in user types “Daley Blind,” selects the matching player, and saves the forecast to “Shortlist.” A **snapshot** is a dated row of player information. A **feature** is one input value from that row, such as age, a recorded market value, or goals over a recent window. The player name finds the row. The model uses its features to estimate the player’s market value in euros roughly six months **after the snapshot date**.

```mermaid
sequenceDiagram
    participant UI as Browser (TypeScript)
    participant API as FastAPI
    participant DB as SQLite
    participant ML as Loaded Python model
    UI->>API: POST /api/auth/login with email and password
    API->>DB: Look up account and store a session after verification
    API-->>UI: Set session cookie
    UI->>API: GET /api/players?q=Daley%20Blind
    API->>DB: Find matching players with snapshot data
    API-->>UI: Return player IDs and display details
    UI->>API: POST /api/predictions with selected player_id
    API->>DB: Verify session and read latest usable snapshot
    API->>ML: Prepare one feature row and call predict()
    ML-->>API: Return estimated market value in EUR
    API->>DB: Store prediction with the signed-in user's ID
    API-->>UI: Return prediction ID, estimate and dates
    UI->>API: POST /api/collections/7/items with prediction_id
    API->>DB: Check ownership of both records and save the link
    API-->>UI: Confirm the prediction was saved
```

## What do I take from the notebook?

| Take this | What FastAPI uses it for |
| --- | --- |
| **The fitted `final_model`** | It contains the selected model, the fitted preprocessing pipeline, and the conversion from the model’s log-scale output back to euros. The notebook’s saved run selected **Lasso**. |
| **The ordered input columns and the monetary conversion** | The notebook applies `log1p` after numeric coercion and clipping at zero to `snapshot_value_eur`, `previous_market_value`, and `last_transfer_fee` **before** calling the model. Your server must do it once, too. The fitted pipeline already handles imputation, scaling, categorical encoding, and the target conversion. |
| **A player catalog and dated feature rows** | Import `player_id` and `name` from the original `players.csv` for name-to-ID lookup. The filtered `players_top5.csv` omits names. For a first demo, import feature rows from `phase4_features_clean.csv`, selecting a usable snapshot per player. Keep `player_id` and `snapshot_date` for lookup and display. Pass only the model’s input columns to `predict()`. [Player CSV filtering](scoutx1.ipynb#L6067) |

The attached notebook reads `phase4_features_clean.csv` from Colab. Its save block writes comparison CSVs. To recreate the fitted model, open the notebook in Colab with access to that feature CSV and rerun the Phase 5 training cell. If the original Colab session still has `final_model` in memory, export it directly. The input CSVs and fitted artifact are absent from the workspace, so this guide uses the notebook’s code and recorded output as evidence. [Phase 5 training code](scoutx1.ipynb#L9444) · [Final fit](scoutx1.ipynb#L9696) · [Current export block](scoutx1.ipynb#L9739)

Add the following cell after Phase 5. Then download `scoutx-model.joblib` from Colab.

```python
import joblib

joblib.dump(
    {
        "model": final_model,
        "feature_columns": X_train_val.columns.tolist(),
        "money_features": money_features,
        "model_version": "scoutx-v1",
    },
    "scoutx-model.joblib",
)
```

Put the artifact in a backend-only directory and call `joblib.load()` once per FastAPI process using the app’s `lifespan` startup hook. Load the artifact your team exported and match the training environment’s Python and library versions. The prediction route reads a raw snapshot from the database and calls a Python function like this one. [Model persistence](https://scikit-learn.org/stable/model_persistence.html) · [FastAPI lifespan](https://fastapi.tiangolo.com/advanced/events/) · [Notebook’s input conversion](scoutx1.ipynb#L9508) · [Notebook’s prediction call](scoutx1.ipynb#L9704)

```python
import numpy as np
import pandas as pd

def predict_eur(bundle, raw_features):
    # Each requested column must exist. Its value may be missing where expected.
    row = {
        column: np.nan if raw_features[column] is None else raw_features[column]
        for column in bundle["feature_columns"]
    }
    frame = pd.DataFrame([row])
    for column in bundle["money_features"]:
        values = pd.to_numeric(frame[column], errors="coerce")
        frame[column] = np.log1p(values.clip(lower=0))

    estimate = bundle["model"].predict(frame)[0]
    return float(np.maximum(estimate, 0))
```

Preserve numeric and categorical types when importing snapshots. To check the integration, feed this function the original feature values for a row from the notebook’s test set. Compare the result with the notebook’s `predictions` value for that row before rounding.

**What date should the app show?** For the demo, display “Forecast about six months after [snapshot date]” even if the snapshot is historical. The cleaned feature CSV came from pairs with a known later valuation. A fresh snapshot can have no later valuation yet. To make fresh forecasts, reuse the notebook’s feature calculations with updated player, valuation, appearance, lineup, and transfer data available as of the snapshot. Generate feature rows independently of target pairing. Show a clear unavailable message for players without a usable row. The notebook’s recorded test mean absolute error was about **€1.81M**, versus **€1.86M** for carrying forward the snapshot value. Label the result as an estimate. [Feature construction](scoutx1.ipynb#L7445) · [Recorded test results](scoutx1.ipynb#L10012)

## Why do I need a database?

The model can calculate an estimate in memory. The app needs a database so accounts and saved collections survive a server restart and show up when the user signs in on another device. SQLite gives you one database file for a local or small single-server version. Use a persistent disk when hosting it. Move to PostgreSQL if you need multiple application instances sharing the same database or expect sustained concurrent writes. [FastAPI relational database tutorial](https://fastapi.tiangolo.com/tutorial/sql-databases/) · [When to use SQLite](https://www.sqlite.org/whentouse.html)

| Table | What it stores |
| --- | --- |
| `users`, `sessions` | Unique login email, password hash, and expiring sessions linked to a user. |
| `players`, `player_snapshots` | Player ID and display details, plus dated feature rows linked by `player_id`. |
| `predictions` | Prediction ID, owner, player, snapshot date, approximate forecast date, estimated EUR value, model version, and creation time. Storing the result preserves what the user saw when data or models change. |
| `collections`, `collection_items` | User-owned collection names and links to saved predictions. Give `(collection_id, prediction_id)` a unique constraint so repeated saves produce one item. Deleting a collection removes its links while a prediction saved elsewhere stays available there. |

On registration, store an Argon2id password hash. On login, verify it and issue an expiring server-side session carried by an `HttpOnly`, `Secure` cookie with `SameSite=Lax` in production over HTTPS. Use CSRF protection for cookie-authenticated writes and invalidate the session at logout. Every protected FastAPI route gets the user ID from the session. When saving to a collection, verify that **both** the collection and the prediction belong to that user. [OWASP password storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html) · [OWASP session management](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html)

## How do the browser and FastAPI talk?

A **route** is an HTTP method and path handled by a Python function. Your TypeScript code sends requests with `fetch()` and receives JSON. In development, use Vite’s `vanilla-ts` template and proxy `/api` to FastAPI on `http://127.0.0.1:8000`. In production, serve Vite’s `dist` output and `/api` from the same origin, meaning the same protocol, hostname, and port. The frontend can use relative `/api/...` URLs in both environments. [Vite setup](https://vite.dev/guide/) · [Vite dev proxy](https://vite.dev/config/server-options.html#server-proxy) · [FastAPI routes and interactive docs](https://fastapi.tiangolo.com/tutorial/first-steps/)

| Screen or action | API request |
| --- | --- |
| Sign up, sign in, sign out | `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout` |
| Search by name and pick a player | `GET /api/players?q=...` returns IDs and display details. Show all matches when a name is shared. |
| Generate a catalog forecast | `POST /api/predictions` takes the selected ID and returns the persisted forecast with both EUR amounts and dates. |
| Generate a manual forecast | `POST /api/predictions` takes `source: "manual"`, the snapshot date and starting EUR value, and any entered player details. |
| Create, read, rename, and delete collections | `POST /api/collections`, `GET /api/collections`, `GET /api/collections/{id}`, `PATCH /api/collections/{id}`, `DELETE /api/collections/{id}` |
| Add or remove a saved forecast | `POST /api/collections/{id}/items` takes `{ "prediction_id": "<forecast UUID>" }`. `DELETE /api/collections/{id}/items/{prediction_id}` removes the link. |

Use Pydantic models to validate the JSON the browser sends. FastAPI can show and test the API in `/docs` while you build the frontend. Use `401` when a protected route has no valid session and `404` for a collection or prediction outside the signed-in user’s records. [Pydantic validation](https://pydantic.dev/docs/validation/latest/get-started/) · [FastAPI interactive docs](https://fastapi.tiangolo.com/tutorial/first-steps/#interactive-api-docs)

### Catalog API examples

Send `Authorization: Bearer <access_token>` on both requests. Use the Supabase session’s access token.

`GET /api/players?q=Erling%20Haaland` returns `200` with an array.

```json
[
  {
    "player_id": "418560",
    "player_name": "Erling Haaland",
    "snapshot_date": "2026-06-03",
    "snapshot_details": {
      "club_name": "Manchester City",
      "position": "Attack",
      "sub_position": "Centre-Forward",
      "country_of_citizenship": "Norway",
      "foot": "left",
      "image_url": "https://img.a.transfermarkt.technology/portrait/header/418560-1709108116.png?lm=1",
      "height_in_cm": 195,
      "international_caps": 54,
      "international_goals": 62
    }
  }
]
```

Send `{"player_id":"418560"}` as JSON to `POST /api/predictions`. A successful request returns `201` with the persisted forecast. This example uses a placeholder forecast ID.

```json
{
  "id": "e23f885c-4897-47ff-84ca-a7d41a15838f",
  "source": "catalog",
  "model_version": "baseline-v1",
  "player_id": "418560",
  "player_name": "Erling Haaland",
  "snapshot_date": "2026-06-03",
  "snapshot_value_eur": 200000000,
  "forecast_date": "2026-12-03",
  "predicted_value_eur": 200000000,
  "snapshot_details": {
    "club_name": "Manchester City",
    "position": "Attack",
    "sub_position": "Centre-Forward",
    "country_of_citizenship": "Norway",
    "foot": "left",
    "image_url": "https://img.a.transfermarkt.technology/portrait/header/418560-1709108116.png?lm=1",
    "height_in_cm": 195,
    "international_caps": 54,
    "international_goals": 62
  }
}
```

Search is case-insensitive and returns `[]` when there is no match. The keys inside `snapshot_details` depend on the data available for each player. The club comes from the dated valuation, and player attributes and international totals come from the player export. Use the returned forecast `id` when adding it to a collection. A missing or invalid session returns `401`. A player ID without a usable snapshot returns `404` from the forecast endpoint.

### Manual forecast API example

Send this JSON to `POST /api/predictions` with `Content-Type: application/json` and `Authorization: Bearer <access_token>`.

```json
{
  "source": "manual",
  "player_name": "Alex Example",
  "snapshot_date": "2025-08-31",
  "snapshot_value_eur": 1250000.50,
  "snapshot_details": {
    "club_name": "Example FC",
    "competition": "Example League",
    "position": "Forward",
    "age": 22,
    "nationality": "Tunisian",
    "appearances": 18,
    "minutes_played": 1260,
    "goals": 7,
    "assists": 3,
    "yellow_cards": 2,
    "red_cards": 0
  }
}
```

A successful request returns `201` with the saved forecast. The response below uses an example UUID.

```json
{
  "id": "e23f885c-4897-47ff-84ca-a7d41a15838f",
  "source": "manual",
  "player_id": null,
  "player_name": "Alex Example",
  "snapshot_date": "2025-08-31",
  "snapshot_value_eur": 1250000.5,
  "forecast_date": "2026-02-28",
  "predicted_value_eur": 1250000.5,
  "model_version": "baseline-v1",
  "snapshot_details": {
    "club_name": "Example FC",
    "competition": "Example League",
    "position": "Forward",
    "age": 22,
    "nationality": "Tunisian",
    "appearances": 18,
    "minutes_played": 1260,
    "goals": 7,
    "assists": 3,
    "yellow_cards": 2,
    "red_cards": 0
  }
}
```

Omit blank optional fields. Send age as a whole number from 1 through 100 and season statistics as nonnegative whole numbers. Send the starting EUR value as a nonnegative JSON number. Use `YYYY-MM-DD` for the snapshot date. For example, changing `snapshot_value_eur` to `-1` returns `422` with a `detail` entry for `snapshot_value_eur`. Missing or invalid authentication returns `401`. Pass the successful response to the shared forecast view and use its `id` to save it to a collection.

### Collection API examples

Send the Supabase session token as `Authorization: Bearer <access_token>` on every request. Send `Content-Type: application/json` when including a JSON body.

| Action | Request | Success |
| --- | --- | --- |
| Create | `POST /api/collections` with `{"name":"Shortlist"}` | `201` with `{id, name, created_at}` |
| List | `GET /api/collections` | `200` with an array of collection summaries. An empty list is `[]`. |
| Open | `GET /api/collections/{collection_id}` | `200` with `{id, name, created_at, forecasts}`. An empty collection has `forecasts: []`. |
| Rename | `PATCH /api/collections/{collection_id}` with `{"name":"Summer targets"}` | `200` with the updated summary |
| Save | `POST /api/collections/{collection_id}/items` with `{"prediction_id":"e23f885c-4897-47ff-84ca-a7d41a15838f"}` | `204` with an empty body, including repeat saves |
| Remove | `DELETE /api/collections/{collection_id}/items/{prediction_id}` | `204` with an empty body |
| Delete | `DELETE /api/collections/{collection_id}` | `204` with an empty body |

Use the UUID from the create response as `collection_id` and the persisted forecast's `id` as `prediction_id`. The `forecasts` array contains the saved forecast snapshots in the shape shown above. Manual forecasts can have null player IDs and names. Removing a link or deleting a collection preserves the original forecast and its links in other collections.

Missing or inaccessible collections, forecasts, and links return `404` where applicable. Missing or invalid authentication returns `401`. Blank names and malformed UUIDs return `422`.

## What should I build first?

1. **Export and compare one prediction.** Get `phase4_features_clean.csv` and the original `players.csv` from Colab or your project data. Export `final_model` and verify one known row in fresh Python against the notebook.
2. **Build one complete prediction flow.** Add the SQLite tables, register/login, player search, and protected prediction route. Try the API in `/docs`, then connect a plain HTML search form using TypeScript. Check that a recognized player shows an estimate and its snapshot date, and a signed-out user receives `401`.
3. **Add collections.** Create, list, open, rename, and delete a collection. Save the same prediction twice and check that it appears once. Sign in as a second user and verify that the first user’s collections and predictions are unavailable. Restart the API and confirm the saved forecast still appears for its owner.

**Practice.** The latest feature row for a player is dated June 1. A user clicks Predict in November and saves the result. What period does the estimate describe, and what should happen when the model is updated next week?

<details>
<summary>Suggested answer</summary>

The forecast is for around December 1, roughly six months after the June snapshot. The saved item continues to show the original amount, dates, and model version. A new prediction can use a newer snapshot and model.

</details>
