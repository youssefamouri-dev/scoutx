# ScoutX university project brief

**Status:** Draft for the first delivery

## Goal

ScoutX lets a signed-in user search for a football player, generate a dated estimate of their market value, and save it in a private collection. The first delivery demonstrates the complete browser, API, authentication, and database flow. The trained model can replace the initial forecast calculation in a later iteration.

## First delivery

- Sign up, sign in, and sign out with Supabase Auth. Require sign-in for player search, forecasts, and collections.
- Search a small player catalog by name and select the matching player. Show a clear empty state when the catalog has no match.
- Show the player’s last known market value in euros, its snapshot date, and the forecast date roughly six months later. Label the result **Baseline forecast · assumes the market value stays unchanged**.
- Create, list, open, rename, and delete private collections. Save a forecast to a collection, reopen it after refresh, and remove it from that collection.

If the main flow is complete, the search screen can show **Use my own data — Coming soon**. Add input fields or a CSV upload once the trained model can use the submitted data.

## What we need

| Part | Starting choice |
| --- | --- |
| Browser | Vanilla TypeScript, HTML, and CSS with Vite. Use the Supabase JavaScript SDK for sign-in and browser `fetch` for FastAPI requests. |
| Backend | FastAPI on Uvicorn. Verify the Supabase access token and use that account for private actions. |
| Player data | A read-only CSV with a stable player ID, name, snapshot date, and last known market value in euros. Use a few known rows from the source data if available. Use visibly labeled sample data if those files are unavailable. |
| Storage | Supabase Postgres. Create `collections`, `predictions`, and `collection_items`. Use Supabase-managed `auth.users` for account IDs and enforce ownership in the database. |
| Forecast | A small Python function that returns the snapshot value and identifies the forecast as `baseline-v1`. Save the value, dates, and version with the result. |

The model notebook is already in the workspace. The baseline needs only the four CSV fields above. Integrating the trained model later requires the fitted artifact and the full feature row, which can be joined by stable player ID and snapshot date. Keep the forecasting endpoint and result format steady when the calculation changes. [Architecture diagrams and proposed API](reference/show-me-scoutx-architecture.html)

## Start with one complete trip through the app

1. Prepare a small CSV and a Supabase project. Use one fixture player to get moving if the source data is still in Colab.
2. Build a plain screen that can sign in, search for that player, and show a baseline result returned by FastAPI.
3. Add **Save to collection** and reopen the saved result after refreshing. Then add collection renaming, deletion, and removing a forecast.
4. Polish the demo after the flow works. Run it once as the owner and once as a second account. Confirm the second account cannot view or change the first account’s collection.

For each step, follow one request in the browser’s Network tab and trace its TypeScript caller, FastAPI handler, and data source. You should be able to point to the file that verifies the user, the function that calculates the forecast, and the database rule that keeps the collection private. That walkthrough and the two-account check are the minimum review before presenting.
