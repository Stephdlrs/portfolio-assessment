# Portfolio Assessment

## Run with Docker

Start Docker Desktop or Docker Engine with Docker Compose v2. On Windows, use Docker Desktop in Linux container mode. From the repository folder containing `compose.yaml`, run this in PowerShell or your terminal.

```sh
docker compose up --build
```

This starts Django, Nuxt, and the market-data worker. Open [localhost:3000](http://localhost:3000). The Django health endpoint is at [localhost:8000/api/health/](http://localhost:8000/api/health/). Press Ctrl+C to stop.

For hot reload, run `make dev` if you have Make installed, or use `docker compose up --build --watch` directly with Compose 2.22 or later.

## Run without Docker

Install Python 3.12 and Node.js 24. Keep Django and Nuxt running in two separate terminals, each starting from the repository root.

### Terminal 1 · Django

On macOS or Linux:

```sh
cd backend
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
export DJANGO_DEBUG=1 DJANGO_LOCAL_ASSESSMENT_HISTORY=1
.venv/bin/python manage.py migrate
.venv/bin/python manage.py runserver 127.0.0.1:8000
```

On Windows PowerShell:

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:DJANGO_DEBUG = '1'
$env:DJANGO_LOCAL_ASSESSMENT_HISTORY = '1'
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

### Terminal 2 · Nuxt

```sh
cd frontend
```

On macOS or Linux:

```sh
npm ci
NUXT_PUBLIC_LOCAL_ASSESSMENT_HISTORY=true npm run dev -- --host 127.0.0.1 --port 3000
```

On Windows PowerShell:

```powershell
npm.cmd ci
$env:NUXT_PUBLIC_LOCAL_ASSESSMENT_HISTORY = 'true'
npm.cmd run dev -- --host 127.0.0.1 --port 3000
```

Open [localhost:3000](http://localhost:3000). Nuxt connects to Django at `127.0.0.1:8000`, and the app uses the bundled market snapshot out of the box. To enable Gemini for this setup, set `GEMINI_API_KEY` in the Django terminal before starting the server. The root `.env` is used by Docker Compose.

## Local data and history

Completing the questionnaire sends the answers to Django through Nuxt. Django validates them, calculates the two risk scores, selects an illustrative portfolio, and saves everything in one completed SQLite assessment. The results URL opens that saved summary. Anyone with the link can see the summary. The submitted financial amounts and free-text notes stay in the database.

The local Docker setup lists completed assessments directly from SQLite, including earlier records. History returns the result ID, completion date, and risk profile. In-progress answers live in memory while navigating the app.

Database history is for a single-user local instance. It is disabled by default in both services and enabled in the loopback-only Docker Compose setup through `DJANGO_LOCAL_ASSESSMENT_HISTORY` and `NUXT_PUBLIC_LOCAL_ASSESSMENT_HISTORY`. Shared deployments would need authenticated ownership before exposing database history. With database history disabled, the app keeps its browser-local history of saved result links.

Django applies migrations on startup and stores the database in a Docker volume. The Compose file runs development servers with separate frontend and backend build contexts.

## Intake note review

The full assessment runs without an API key. To enable Gemini note review, copy `.env.example` to `.env` beside `compose.yaml`, set `GEMINI_API_KEY` to a [Google AI Studio API key](https://aistudio.google.com/apikey) with access to `gemini-3.5-flash-lite`, and run `docker compose up -d --build`.

On the last step, **View my results** checks a nonblank note when Gemini is configured. Google receives the note and structured risk answers. Use fictional details for the demo. Gemini returns proposed edits with quotes from the note. Django validates the edits, then the customer chooses which changes to apply before scoring. If Gemini is unavailable, the customer can continue with the answers on the form. The assessment saves the note whether or not it was reviewed.

To try it, answer **No** to withdrawing more than 25% within three years and enter the note “I’ll need half this investment next year for a house deposit.” Review the proposed change to **Yes** and compare which capacity cap applies after accepting it.

## How decisions are made

The decision notes explain the weights, score bands, caps, and how the final profile determines the portfolio. [Scoring decision notes](docs/decision-notes.md)

## Market data

A submission uses the local Yahoo Finance cache when it has usable recent data for a fund. Otherwise it uses the bundled snapshot for that fund. Keeping the download outside the submission keeps provider delays and outages away from the questionnaire and lets every result preserve the figures it showed at submission.

`docker compose up` starts `market-refresh` alongside the web app. On startup it checks for the latest eligible NYSE session and catches up if that session has no recorded automatic attempt. Before today's refresh time, that can mean fetching the previous trading session. If the stack was off for several days, it catches up on the latest eligible session. The web app can serve the cache or bundled snapshot while the download runs.

While Compose is running, the worker checks the exchange calendar every minute and makes one automatic attempt per trading session, starting **one hour after the regular session closes**. On a normal day that means around **5 p.m. New York time**. Early closes move the refresh earlier, and weekends and exchange holidays have no session of their own. [NYSE trading calendar](https://www.nyse.com/trade/hours-calendars)

The worker records the attempt in `/data/market-data.scheduled-attempts`, beside `/data/market-data.json` in the `django-data` volume. Container restarts reuse the record, including after an unsuccessful attempt. If Yahoo returns no prices for the expected close, the previous cache stays available within its existing freshness limit. Missing or expired data uses the bundled fallback.

View the worker logs or run the refresh manually while the stack is up.

```sh
docker compose logs --follow market-refresh
docker compose exec backend python manage.py refresh_market_data
```

The refresh uses `yfinance==1.7.0` to fetch daily prices for all 232 catalog ETFs. The app saves the price date and source with each fund. [Market data and fallback details](docs/decision-notes.md#market-data-and-sources)

## Submission trade-offs

- **What I cut.** Open-ended AI Q&A on the results page.
- **Why I cut it.** The saved result could answer factual questions, but broader “why” questions often just repeated the holdings. I moved Gemini to intake, where it can flag a specific mismatch for the customer to confirm before scoring.
- **What I’d do next.** Add sign-in, associate assessments with an account, and enforce access permissions in Django for both history and individual results.

## Assessment tests

From this folder:

```sh
docker compose run --build --rm --no-deps backend python manage.py test assessments -v 2
```

Both scores are out of 30. The five bands start at 0, 6, 12, 18, and 24. Each dimension is capped by its applicable rules, and the lower resulting profile becomes the final profile. The test suite covers these interview examples:

- A long horizon and strong finances give a capacity score of 30. Saying you would sell everything after a 20% drop caps tolerance at Conservative, so the final profile is Conservative.
- A customer who expects to withdraw more than a quarter within three years is capped at Moderately conservative on capacity, even with a capacity score of 30.
- Retrying a submission returns the same saved result. Reopening the result reads the original scores and explanation, and SQLite rejects updates and deletes to completed records.
