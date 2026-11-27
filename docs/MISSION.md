# Ship a football player market-value web app

## Why

Turn the football regression notebook into a web app where a signed-in user can search for a player, see an estimated market value, and organize saved estimates in private collections.

## Success looks like

- Export the fitted model and reproduce one notebook prediction in a fresh Python process.
- Call FastAPI from a vanilla TypeScript page and display the estimate with its data date and forecast horizon.
- Create an account and create, read, rename, and delete private collections that hold saved forecasts.

## Constraints

- Use HTML, CSS, and vanilla TypeScript for the browser and Python with FastAPI for the server.
- Start with the dated dataset and model from `scoutx1.ipynb`. The input CSVs and fitted artifact are absent from the workspace.
- Start with one known player and one reproducible prediction before building the full flow.
