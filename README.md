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

In one terminal at the repository root, install and start FastAPI.

~~~powershell
python -m venv backend/.venv
& .\backend\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
& .\backend\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
~~~

In a second terminal at the repository root, install and start Vite.

~~~powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort
~~~

Open [the local app](http://127.0.0.1:5173). Fetch
[/api/health through Vite](http://127.0.0.1:5173/api/health) and expect
`{"status":"ok"}`. This checks that Vite can reach FastAPI. FastAPI's interactive
API docs are at [port 8000](http://127.0.0.1:8000/docs).

## Apply the hosted database migration

Install the [Supabase CLI v3](https://supabase.com/docs/guides/local-development/cli/getting-started).
From the repository root, initialize the CLI configuration once per checkout.
Sign in, link the hosted project, and review the migration plan before applying
it. Replace YOUR_PROJECT_REF with the reference from the hosted project.

~~~powershell
supabase init
supabase login
supabase link --project-ref YOUR_PROJECT_REF
supabase db push --dry-run --remote
supabase db push --remote
~~~

The plan for a new project should list
`20261129130000_create_private_collections.sql`. Confirm the target and apply
it. Check for the three new tables in the public schema. Keep the Data API
enabled for that schema.
[Deploy database migrations](https://supabase.com/docs/guides/deployment/database-migrations)

## Prepare two demo accounts

In the hosted project's **Authentication → Users**, choose **Add user →
Create new user** twice. Give accounts A and B distinct demo email addresses
and passwords. Select **Auto Confirm User** for each so they can sign in with
email and password. Use ordinary Supabase Auth users without assigning
elevated roles. Keep the credentials outside the repository and use separate
browser profiles when testing both sessions.
[Supabase Auth users](https://supabase.com/docs/guides/auth/users)
