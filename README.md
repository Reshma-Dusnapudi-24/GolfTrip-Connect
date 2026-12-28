# GolfTrip Connect

A proof of concept for planning and running a group golf trip: **decide** where to go, **commit and pay**,
**play**, then **close and remember**.

> **Status:** proof of concept, not production software. It runs locally with synthetic data.
> Email and travel packages are clearly labelled mocks.

![Trip home](docs/screenshots/trip-home.jpg)

## The problem

A group golf trip is usually organised across chat threads, spreadsheets and payment apps. The choice of destination
is hard to reach and harder to explain, the organiser fronts money and chases it, scores are kept on paper, and by the
next year the group starts again from nothing.

## The solution

One workspace for a persistent group, covering the whole trip:

| Stage | What the app does |
|---|---|
| Decide | Compare options with their price basis and freshness, collect preferences, vote, record why |
| Commit and pay | Itinerary, rooms and rides; itemised shares, deposits, confirmations and reconciliation |
| Play | Courses, handicaps, rounds, offline scoring on a phone, leaderboards |
| Close and remember | Results, photos, an approved recap and a head start on the next trip |

## Features

- **Groups and roles:** organiser, co-organiser, financial coordinator, captain, player, guest and spectator.
- **Decisions:** five voting methods, private notes, reasons hidden for small groups, a permanent decision record.
- **Money tracking:** eight split methods that conserve every cent; previews before changes; append-only history.
  The app never holds or moves money. It records payments made elsewhere.
- **Golf:** six games (stroke, Stableford, match, skins, Nassau, team best ball), with conflict handling for offline scores.
- **Privacy:** every endpoint checks a permission; guests and spectators never see travel, notes or finance data.
- **Installable web app:** responsive, works offline for scoring.

## Screenshots

| | |
|---|---|
| ![Dashboard](docs/screenshots/dashboard.jpg) | ![Decision](docs/screenshots/decision.jpg) |
| ![Money](docs/screenshots/money.jpg) | ![Scoring on a round](docs/screenshots/round.jpg) |

<img src="docs/screenshots/phone-home.jpg" alt="Trip home on a phone" width="260">

## Architecture

```
Browser (React, service worker, IndexedDB score queue)
   | /api
FastAPI  ->  permission check, then data + audit row + outbox row in one transaction
   |                                      |
PostgreSQL  <---------------------  Worker: notices, reminders, overdue items
   |
Optional local Ollama model (recap wording only)
```

Design rules: balances are derived from append-only entries and never stored; history tables are protected by database
triggers; no AI output decides a score, a balance or a decision. More in [docs/architecture](docs/architecture/overview.md).

## Technology

| Layer | Tools |
|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS 4, TanStack Query, React Router |
| Backend | Python, FastAPI, SQLAlchemy 2, Alembic, Pydantic |
| Data | PostgreSQL 16 |
| Tests | pytest, Playwright (Chromium, Firefox, WebKit), axe |

## Prerequisites

- Python 3.14
- Node.js 22.12 or later
- PostgreSQL 16, either through Docker (any operating system) or as portable binaries (Windows)
- Optional: [Ollama](https://ollama.com) with `llama3.2` for AI recap wording

## Run it

```
git clone <repository-url>
cd <repository-folder>
```

### Option A: Windows, one command

Download the PostgreSQL 16 Windows binaries (zip) from [EDB](https://www.enterprisedb.com/download-postgresql-binaries)
and extract it so that `%LOCALAPPDATA%\GolfTripDevPostgres\x\pgsql\bin` exists. Then, in PowerShell:

```powershell
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
cd frontend; npm ci; cd ..
backend\.venv\Scripts\python.exe scripts\dev.py setup
backend\.venv\Scripts\python.exe scripts\dev.py demo
```

Open http://localhost:4180. Stop with Ctrl+C, then `scripts\dev.py stop` to stop PostgreSQL.
Passwords and keys are generated on your machine, outside the repository. The demo password is printed as a file
location when the site is ready. If port 5433 is taken, set `GOLFTRIP_PG_PORT` before the first run.
The site uses ports 4180 and 8010. If either is in use, for example by a copy that is already running, the start
stops and says so, before building or changing anything.

### Option B: Docker PostgreSQL (Windows, macOS, Linux)

1. Copy `.env.example` to `.env` and fill in the values marked inside it.
2. Start the database and install dependencies. On Windows use `.venv\Scripts` instead of `.venv/bin`.

```bash
docker compose up -d postgres
cd backend
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m alembic upgrade head
DEMO_PASSWORD='choose-15-or-more-characters' .venv/bin/python -m app.demo.seed
```

In PowerShell, set the password first: `$env:DEMO_PASSWORD='...'; .venv\Scripts\python.exe -m app.demo.seed`.

3. Run these in three terminals:

```bash
cd backend && .venv/bin/python -m uvicorn app.main:app --port 8000
cd backend && .venv/bin/python -m app.workers
cd frontend && npm ci && npm run dev
```

Open http://localhost:5173. The interactive API description is at http://localhost:8000/docs.

## Demo accounts

The seed creates three fictional trips with made-up people, courses and prices. All accounts use your demo password.

| Email (@example.com) | Role |
|---|---|
| demo.olivia | Organizer |
| demo.marcus | Co-organizer |
| demo.priya | Financial coordinator |
| demo.diego | Captain |
| demo.hannah, demo.sam, demo.jo | Players |
| demo.gale | Guest |
| demo.spencer | Spectator |
| demo.sofia | Operations |

## Scottsdale demonstration: one complete trip

`scripts/seed_scottsdale.py` builds a full worked example through the application's own API, so every total, vote,
balance and score is calculated by the app. All people, places, prices and courses are made up.

- **Elite Golf Club**, with twelve golfers, house rules and preferences.
- **Scottsdale Golf Getaway 2027**, taken from invitation to a closed archive: five voting methods, a four-day plan,
  rooms and vehicles, $12,000 of costs and payments, three 18-hole rounds covering all six games, photographs and a recap.
- **Scottsdale Golf Getaway 2027 (Planning Copy)**, left in planning, with open votes, an overdue deposit and a payment
  waiting to be confirmed, so the workflows can be shown live.

**Windows (Option A).** Start the application on a database of its own and leave it running:

```powershell
backend\.venv\Scripts\python.exe scripts\dev.py demo golftrip_demo
```

In a second terminal, add the Scottsdale trips, then read the generated demo password:

```powershell
backend\.venv\Scripts\python.exe scripts\dev.py run python scripts\seed_scottsdale.py golftrip_demo
Select-String DEMO_PASSWORD "$env:LOCALAPPDATA\GolfTripDevPostgres\dev.env"
```

**Docker (Option B).** After the database is migrated, run this from the repository root. The last argument is the
database name from `.env`, and the password must have at least 15 characters. Then start the three processes as above.

```bash
DEMO_PASSWORD='choose-15-or-more-characters' backend/.venv/bin/python scripts/seed_scottsdale.py golftrip
```

In PowerShell: `$env:DEMO_PASSWORD='...'; backend\.venv\Scripts\python.exe scripts\seed_scottsdale.py golftrip`.

Sign in at the address shown above as:

| Email (@example.com) | Role |
|---|---|
| demo.olivia.morgan | Organizer |
| demo.alex.carter | Co-organizer |
| demo.emma.wilson | Financial coordinator |
| demo.james.anderson | Captain |
| demo.michael.brooks, demo.sarah.mitchell and six others | Players |
| demo.sophie.turner | Spectator |
| demo.gary.palmer | Guest |

Running the script again adds nothing. For a fresh planning copy, use a new database name. The recap is worded by
Ollama if it is running, and by a plain template otherwise. Trip times are Arizona times, shown in your computer's
time zone.

## Tests

The test runners are Windows scripts for Git Bash and use the Option A setup.

```bash
bash scripts/test_parallel.sh 4                               # backend tests
backend/.venv/Scripts/python.exe -m playwright install chromium
bash scripts/test_e2e.sh                                      # browser tests
cd frontend && npx tsc -b && npm run lint && npm run build    # frontend checks
```

## Project layout

```
backend/    FastAPI app (app/modules/<name>/{models,schemas,service,routes}.py) and migrations
frontend/   React app
tests/      unit, integration and browser tests
scripts/    local runner, test runners, backup drill
docs/       architecture, API, database, security, finance and golf notes
```

## Known limitations

- No independent security or golf-rules review. See [the threat model](docs/security/threat-model.md).
- No password reset or account deletion.
- Email, packages, course data and handicaps are mocks or typed in by hand.
- The backend decides "overdue" by the UTC date, so around local midnight one money test can fail; run it with `TZ=UTC`.

## Licence

No licence has been chosen, so all rights are reserved. Photographs are CC0; see
[CREDITS](frontend/src/assets/photos/CREDITS.md).
