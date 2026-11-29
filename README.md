# ScoutX

ScoutX helps users explore football player market values and organize saved forecasts.

## Local development

Use Node.js 24, Python 3.12, and a hosted Supabase project. Get the Project URL
and publishable key from the project's Connect dialog and the secret key from
**Settings → API Keys**. Use the same project for both services.
[Supabase API keys](https://supabase.com/docs/guides/getting-started/api-keys)

From the repository root in PowerShell, copy the configuration templates.

~~~powershell
Copy-Item backend/.env.example backend/.env
Copy-Item frontend/.env.example frontend/.env.local
~~~

Replace the placeholders in both files. Put the secret key only in
`backend/.env` or the API process environment. Vite exposes the
two frontend settings to browsers. Git ignores both local files.

### Install dependencies

From the repository root, create the Python virtual environment once and
install the backend dependencies, including the FastAPI CLI.

~~~powershell
python -m venv backend/.venv
& .\backend\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
~~~

From the repository root, install the frontend dependencies. Run this again
when the frontend lockfile changes.

~~~powershell
Set-Location frontend
npm.cmd ci
~~~

### Start both servers

In one PowerShell terminal at the repository root, start FastAPI. The command
uses the project's virtual environment and reads the app entry point from
pyproject.toml.

~~~powershell
& .\backend\.venv\Scripts\fastapi.exe dev
~~~

In a second PowerShell terminal at the repository root, start Vite.

~~~powershell
Set-Location frontend
npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort
~~~

Open [the local app](http://127.0.0.1:5173). Fetch
[/api/health through Vite](http://127.0.0.1:5173/api/health) and expect
`{"status":"ok"}`. This checks that Vite can reach FastAPI. FastAPI's interactive
API docs are at [port 8000](http://127.0.0.1:8000/docs).

Keep both terminals open while you work. Press Ctrl+C in both when you finish.
Restart the relevant server after editing its environment file. Reinstall
backend dependencies when backend/requirements.txt changes.

## Apply the hosted database migration

Run the [Supabase CLI v3](https://supabase.com/docs/guides/local-development/cli/getting-started)
through `npx.cmd` from the repository root. If `supabase/config.jsonc` does
not exist, initialize it with `npx.cmd supabase@3.4.0 init`. Then sign in,
link the hosted project, and review the migration plan before applying it.
Replace YOUR_PROJECT_REF with the reference from the hosted project.

~~~powershell
npx.cmd supabase@3.4.0 login
npx.cmd supabase@3.4.0 link --project-ref YOUR_PROJECT_REF
npx.cmd supabase@3.4.0 db push --dry-run --remote
npx.cmd supabase@3.4.0 db push --remote
~~~

Review the pending files from `supabase/migrations` and confirm the hosted
target before applying them. The public schema includes `collections`,
`predictions`, `collection_items`, and `profiles`. Keep the Data API
enabled for that schema.
Users can delete their own forecasts. Deleting a forecast also removes its
links from any private collections that contain it.
[Deploy database migrations](https://supabase.com/docs/guides/deployment/database-migrations)

## Prepare two demo accounts

In the hosted project's **Authentication → Users**, choose **Add user →
Create new user** twice. Give accounts A and B distinct demo email addresses
and passwords. Select **Auto Confirm User** for each so they can sign in with
email and password. Use ordinary Supabase Auth users without assigning
elevated roles. Keep the credentials outside the repository and use separate
browser profiles when testing both sessions.
[Supabase Auth users](https://supabase.com/docs/guides/auth/users)
