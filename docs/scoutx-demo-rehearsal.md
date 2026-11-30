# ScoutX demo rehearsal

## Verification result

The November 30, 2026 rehearsal passed on local Vite and FastAPI with hosted
Supabase, using two isolated headless Chromium sessions. Both baseline forecasts
reopened after refresh, collection changes persisted, and both sessions stayed
signed out after refresh. FastAPI blocked B's collection and link operations on
A's records. The Data API blocked B's reads and writes on A's records. A's
records stayed intact and B could manage its own. Both disposable accounts
were removed after the run.

## Setup

Start FastAPI and Vite against the same hosted Supabase project using the
[local setup](../README.md#local-development). Follow the steps to [apply the
hosted migrations](../README.md#apply-the-hosted-database-migration) and
[prepare two ordinary accounts](../README.md#prepare-two-demo-accounts). Use
separate browser contexts for A and B and create disposable forecasts and
collections. Keep account credentials, access tokens, and the backend secret
key out of rehearsal notes.

## Browser walkthrough

1. Sign in as A, search the player catalog for Erling Haaland, and generate a
   baseline forecast. The seeded snapshot carries €200 million from June 3 to
   December 3, 2026. Use **Add to collection** to create a private collection
   and save the forecast in it.
2. Choose **Enter own data** and generate a named forecast for August 31, 2025
   with a starting value of €1,250,000.50. Expect the same amount on February
   28, 2026. Save it to the same collection.
3. Refresh, reopen the manual forecast from **Recent predictions**, then open
   the collection and check that both forecasts are present. Sign in as B in
   the second browser context and check that A's history and collection are
   absent. Leave A's records in place for the API checks.
4. After the privacy checks, remove one forecast from A's collection and save
   changes. Reopen to confirm only the other forecast remains. Rename and
   delete the collection. Confirm the forecasts remain in prediction history.
   Sign out of both browser contexts and refresh to check the signed-out view.

## Two-account privacy checks

Use the access token of the account making each request. For FastAPI, send
`Authorization: Bearer <access_token>` to the local `/api` routes. For the
hosted `/rest/v1` routes, also send `apikey: <publishable_key>`. Use
`Prefer: return=representation` on Data API writes so the response shows which
rows changed. Limit the checks to the disposable records from this rehearsal.

Use A to record the collection, forecast, and link before testing with B. Use
B to create its own forecast and collection through FastAPI so it has valid
records for the owner controls.

| Surface | Check as B | Expected result |
| --- | --- | --- |
| FastAPI | List collections. Open, rename, or delete A's collection by ID. | B's collection appears and A's is absent. Requests targeting A's collection return `404`. |
| FastAPI | Add B's forecast to A's collection, remove A's saved link, or add A's forecast to B's collection. | Each request returns `404`. |
| FastAPI | Open B's collection immediately after the rejected link attempt. | The collection has no forecasts. |
| FastAPI | Rename B's collection, add B's forecast, reopen to check the link, then remove the link and delete the collection. | Reads and rename return `200`. Link writes and collection deletion return `204`. |
| Data API | Read or delete A's rows in `collections` and `predictions` by `id`, and A's row in `collection_items` by `collection_id` and `prediction_id`. Rename A's collection. | Each request returns `200` with an empty array. |
| Data API | Update A's forecast or link. | Both updates return `403` with PostgreSQL code `42501`. The authenticated role has no update grant on these tables. |
| Data API | Create a fresh collection for B. Add B's forecast to A's collection, or add A's forecast to B's new collection. | Both inserts return `409` with PostgreSQL code `23503`. Each link must reference a collection and forecast with its owner ID. |
| Data API | Insert a link with A's `owner_id` using B's token. | The insert returns `403` with PostgreSQL code `42501`. The link insert policy requires the caller's account ID. |
| Data API | Read the links for B's new collection immediately after the rejected inserts. | `GET /rest/v1/collection_items` filtered by `collection_id` returns `200` with an empty array. |
| Data API | Read, rename, and delete B's new collection. Read and delete B's forecast. Add, read, and remove B's link. | Each allowed operation affects B's own rows. |

Read A's original records again using A's token and compare them with the
captured rows. FastAPI exposes collection and link operations. The browser uses
the Data API for reading and deleting individual forecasts.

## Trace a browser forecast

1. In the browser Network panel, find `POST /api/predictions` after generating
   the Haaland forecast. The browser sends the catalog `player_id` and the
   Supabase access token. Vite forwards `/api` requests to FastAPI. See
   [the browser handler](../frontend/src/main.ts) and [Vite configuration](../frontend/vite.config.ts).
2. FastAPI resolves `VerifiedSession` by sending the bearer token to Supabase
   Auth at `/auth/v1/user`. The returned user ID is the account ID used by the
   API. See [session verification](../backend/auth.py).
3. The forecast route selects the latest usable catalog snapshot. The baseline
   carries the EUR amount forward by six calendar months. The backend inserts
   the forecast as `service_role` using its server-only key, assigns `owner_id`
   from the verified session, and returns the forecast ID with `201`.
   [Forecast route](../backend/main.py) · [Baseline calculation](../backend/forecast.py) · [Supabase storage](../backend/supabase.py)
4. Follow that same forecast ID into the subsequent authenticated reads. A
   sees it when reopening the collection. A direct read of `predictions` by
   that ID returns A's row with A's token and an empty array with B's token.
   FastAPI forwards the signed-in user's token when opening collections.
   Row-level security applies `owner_id = auth.uid()` to collection, link,
   and forecast reads. The link's composite foreign keys also require both
   referenced rows to belong to its owner. See
   [the collection route](../backend/collections.py) and [the ownership migration](../supabase/migrations/20261129130000_create_private_collections.sql).

Any pre-presentation deployment is optional and owned by the project lead.
