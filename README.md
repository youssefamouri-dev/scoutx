# ScoutX

ScoutX lets you search football players, generate market-value forecasts from
catalog or manual data, and organize forecasts in private collections.

## Local development

Follow these steps for a first-time setup on Windows using PowerShell. The
frontend and API run on your laptop. A hosted Supabase project handles sign-in
and stores your forecasts and collections.

### 1. Install the prerequisites

- Install [Git](https://git-scm.com/install/) to clone the project from GitHub.
- Install [Python 3.12](https://www.python.org/downloads/windows/). If the
  installer offers **Add Python to PATH**, select it.
- Install [Node.js 24 LTS](https://nodejs.org/en/download), which includes npm
  and npx. Select version 24 on the download page.
- Sign in to [GitHub](https://github.com/) and [Supabase](https://supabase.com/dashboard).
  If the repository is private, ask the project owner for access and accept the
  invitation before cloning.

Open a new PowerShell window after installing the tools and check that they work.

~~~powershell
git --version
python --version
node --version
npm.cmd --version
~~~

Check that Python reports `3.12.x` and Node reports `v24.x.x`. If a command
is missing, reopen PowerShell and check that the tool was added to PATH.

### 2. Clone the repository

In PowerShell, go to the folder where you want to keep the project. Git creates
a `scoutx` folder inside it.

~~~powershell
git clone https://github.com/youssefamouri-dev/scoutx.git
Set-Location scoutx
Get-ChildItem
~~~

You should see `backend`, `frontend`, `supabase`, and this README. This
folder is the **repository root**. Run the setup commands from here unless a
step tells you to switch folders.

The clone includes `backend/data/players.csv` and
`backend/data/player_valuations.csv`. FastAPI reads those files when it starts.
The baseline forecast carries the snapshot value forward six calendar months,
so you can run it as soon as the app is configured.

#### Add the optional dataset files

Ask the project owner for these three CSVs and copy them into the cloned
project's `backend/data/` folder. Keep the filenames as shown.

- `backend/data/appearances.csv`
- `backend/data/game_lineups.csv`
- `backend/data/transfers.csv`

You can finish the setup while you wait for the files. The web app uses the
two catalog CSVs included in the clone, and Git ignores the three files you
copy in.

### 3. Create a Supabase project and configure ScoutX

1. In the [Supabase dashboard](https://supabase.com/dashboard), choose
   **New project** and create a project for this setup. Save the database
   password you choose and wait until the project is ready.
2. Open **Connect** and copy the **Project URL** and the **publishable key**.
   Then open **Settings → API Keys** and copy the **secret key**. The
   publishable key starts with `sb_publishable_` and the secret key starts
   with `sb_secret_`. [Supabase API key guide](https://supabase.com/docs/guides/getting-started/api-keys)
3. Copy the two configuration templates from the repository root.

   ~~~powershell
   Copy-Item backend/.env.example backend/.env
   Copy-Item frontend/.env.example frontend/.env.local
   ~~~

4. Open the new files in your editor and replace the example values. Both
   files use the **same** Project URL and publishable key. Use the base URL
   shown in Connect, for example `https://your-project.supabase.co`.

   **`backend/.env`**

   ~~~dotenv
   SUPABASE_URL=https://your-project.supabase.co
   SUPABASE_PUBLISHABLE_KEY=sb_publishable_replace_me
   SUPABASE_SECRET_KEY=sb_secret_replace_me
   ~~~

   **`frontend/.env.local`**

   ~~~dotenv
   VITE_SUPABASE_URL=https://your-project.supabase.co
   VITE_SUPABASE_PUBLISHABLE_KEY=sb_publishable_replace_me
   ~~~

   Keep the secret key in `backend/.env` only. The frontend settings are
   visible to the browser. Git ignores both local environment files.

<a id="apply-the-hosted-database-migration"></a>

### 4. Set up the database tables

From the repository root, sign in with the Supabase CLI and link the project
you just created. Replace `YOUR_PROJECT_REF` with the part after `/project/`
in your Supabase dashboard URL. The first `npx.cmd` command may ask to
install the pinned CLI version. If linking asks for the database password,
use the one you chose when you created the project.
[Supabase CLI workflow](https://supabase.com/docs/guides/local-development/cli-workflows)

~~~powershell
npx.cmd supabase@3.4.0 login
npx.cmd supabase@3.4.0 link --project-ref YOUR_PROJECT_REF
npx.cmd supabase@3.4.0 db push --dry-run --remote
~~~

For a fresh project, the dry run should list the two SQL files in
[`supabase/migrations`](supabase/migrations). Check the linked project and
the migration list, then apply the migrations.

~~~powershell
npx.cmd supabase@3.4.0 db push --remote
~~~

In the Supabase **Table Editor**, check that the `public` schema contains
`collections`, `predictions`, `collection_items`, and `profiles`.
Under **Integrations → Data API**, make sure the Data API is enabled and
the `public` schema is exposed.
[Supabase Data API](https://supabase.com/docs/guides/api)

<a id="prepare-two-demo-accounts"></a>

### 5. Create a login for the app

In the Supabase project, go to **Authentication → Users → Add user →
Create new user**. Enter an email address you control and a password, select
**Auto Confirm User**, and create the user. Use that email and password on
the ScoutX sign-in screen. This flow works without waiting for a
confirmation email.

One account is enough for setup. To verify that collections stay private,
repeat this step with a second email address and use a separate browser
profile or a private window for the second account.
[Supabase Auth users](https://supabase.com/docs/guides/auth/users)

### 6. Install the project dependencies

In PowerShell at the repository root, create a Python virtual environment
for the API and install its dependencies.

~~~powershell
python -m venv backend/.venv
& .\backend\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
~~~

Install the frontend dependencies from the lockfile and return to the root.

~~~powershell
Set-Location frontend
npm.cmd ci
Set-Location ..
~~~

The PowerShell commands call npm through `npm.cmd` and run Python directly
from the virtual environment. You can leave PowerShell's execution policy
as it is.

### 7. Start the API and frontend

**Terminal 1.** From the repository root, start FastAPI. Wait for
`Application startup complete`. The API listens on port `8000`.

~~~powershell
& .\backend\.venv\Scripts\fastapi.exe dev --host 127.0.0.1 --port 8000
~~~

**Terminal 2.** Open another PowerShell tab or window and go to your cloned
`scoutx` folder. Start Vite from `frontend`.

~~~powershell
Set-Location frontend
npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort
~~~

Keep both terminals open and visit [ScoutX](http://127.0.0.1:5173).
Open the [health check through Vite](http://127.0.0.1:5173/api/health) and
look for `{"status":"ok"}`. This confirms that Vite can reach FastAPI.
You can also open the [FastAPI docs](http://127.0.0.1:8000/docs).

### 8. Verify the whole app

1. Sign in at [ScoutX](http://127.0.0.1:5173) using the account from step 5.
2. Search for **Erling Haaland**, select the result, and click
   **Generate forecast**. Check that the forecast shows the starting value
   on a date six months after the snapshot.
3. Click **Add to collection** on the forecast. Create a collection named
   **My shortlist** and open it from the sidebar. Your forecast should appear.
4. Choose **Enter own data**, set **Snapshot date** to August 31, 2025 and
   **Last market value (€)** to `1250000`, then generate a forecast. Expect
   €1,250,000 on February 28, 2026.
5. Refresh the page. Reopen the manual forecast from **Recent predictions**
   and check that **My shortlist** still contains the catalog forecast.
6. If you created a second account, sign in with it in a separate browser
   session. Its history and collections should start empty.

### Starting again later

Press **Ctrl+C** in each terminal to stop the app. Next time, start both
servers as shown in step 7. The saved forecasts and collections stay in your
Supabase project. After pulling updates, rerun the dependency install
commands if the dependency files changed and rerun the migration step if
there are new migrations. Restart the corresponding server after changing
an environment file.

### Troubleshooting

| Symptom | What to check |
| --- | --- |
| Git says the repository was not found | Confirm the clone URL and check that the GitHub account used by Git can open the repository in your browser. |
| FastAPI exits with a settings error | Check that `backend/.env` exists, contains all three variables, and was saved without a `.txt` extension. |
| The Vite health check fails | Open the [FastAPI health check directly](http://127.0.0.1:8000/api/health). If it fails, check the API terminal. If it works, check that Vite started on port `5173`. |
| A port is already in use, or the API docs show a different app | Check which program is using port `8000` or `5173`, close it, and restart the affected server. Vite forwards `/api` to port `8000`. |
| Sign-in fails | Confirm that the user exists and is confirmed in the same Supabase project used in both environment files. Check the URL and publishable key, then restart Vite. |
| Sign-in works but forecasts or collections fail | Check that both migrations ran against the correct project, that the Data API exposes `public`, and that the backend has the secret key for that project. Restart FastAPI after correcting its settings. |
