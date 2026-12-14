# Portfolio Assessment

A take-home assessment that turns questionnaire answers into a risk profile and an illustrative ETF portfolio.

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
export DJANGO_DEBUG=1
.venv/bin/python manage.py migrate
.venv/bin/python manage.py runserver 127.0.0.1:8000
```

On Windows PowerShell:

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:DJANGO_DEBUG = '1'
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
npm run dev -- --host 127.0.0.1 --port 3000
```

On Windows PowerShell:

```powershell
npm.cmd ci
npm.cmd run dev -- --host 127.0.0.1 --port 3000
```

Open [localhost:3000](http://localhost:3000). Nuxt connects to Django at `127.0.0.1:8000`, and the app uses the bundled market snapshot out of the box. To enable Gemini for this setup, set `GEMINI_API_KEY` in the Django terminal before starting the server. The root `.env` is used by Docker Compose.

## How it works

Django validates the questionnaire, scores risk capacity and tolerance, and uses the lower profile after applying caps to choose an illustrative ETF portfolio. SQLite stores the answers and result together, so reopening a result shows the original decision. Local history lists saved results, and anyone with access to the running app and a result link can open that summary. [Scoring decision notes](docs/decision-notes.md)

The Docker stack refreshes Yahoo Finance data in a separate worker. Assessments read the local cache and fall back to the bundled snapshot when needed. Each result saves the market data it used. [Market data and sources](docs/decision-notes.md#market-data-and-sources)

## Optional Gemini note review

The assessment works without a key. To enable note review in Docker, copy `.env.example` to `.env`, set `GEMINI_API_KEY` with access to `gemini-3.5-flash-lite`, and rerun `docker compose up --build`. [Google AI Studio API keys](https://aistudio.google.com/apikey)

On the last step, Gemini checks nonblank notes against the risk answers and suggests changes for the customer to confirm before scoring. Google receives the note and risk answers, so use fictional details for the demo. If the check fails, the customer can still submit and the note is saved.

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

For a demo, enter “I only want to invest in US-based ETFs.” in Additional notes. Review the suggested meaning and tick Apply this change. Here US-only means the catalogue's US exposure tag, regardless of listing or domicile. You can also request US stocks only, stocks outside the US, developed-market stocks only, or US Treasuries only for bonds. Gemini may miss a preference. A standalone US-only ETF phrase also has a narrow fallback when Gemini returns an empty list. Suggestions require confirmation. A failed or disabled review leaves portfolio selection unchanged.
