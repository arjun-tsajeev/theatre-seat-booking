# Backend: FastAPI booking API

REST API for theatres, shows, seat holds and bookings. Python 3.12, FastAPI, SQLAlchemy 2, PostgreSQL.

The normal way to run it is from the repository root with `docker compose up --build` (see the [root README](../README.md)). This page covers the backend on its own.

## Structure

```
app/
  main.py                 app setup, startup, error handlers
  api/
    routes.py             HTTP routes
  core/
    config.py             settings from environment / .env
  db/
    session.py            engine, sessions, database readiness retry
  data/
    seed.py               demo data, inserted only when the database is empty
  models/
    booking.py            database tables, constraints and indexes
  schemas/
    booking.py            request validation and response shapes
  services/
    booking.py            booking rules: holds, confirm, cancel, expiry, show overlap
tests/
  conftest.py   creates a separate <db>_test database and empties it before each test
  test_booking.py
```

## Settings

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | `postgresql+psycopg://booking:booking@localhost:5433/booking` | Database connection |
| `HOLD_MINUTES` | `5` | How long seats are held at checkout |

In Docker these are set by `docker-compose.yml`. For local runs, copy `.env.example` to `.env` and edit it. Real environment variables take priority over `.env`.

## Run locally without Docker

You need Python 3.12 (3.10+ works) and a PostgreSQL database. The easiest database is the Docker one:

### macOS / Linux

```bash
# from the repository root: start only the database (port 5433)
docker compose up -d db

# then in backend/
cd backend
python3 -m venv .venv && source .venv/bin/activate   # Ubuntu: needs `sudo apt install python3-venv`
pip install -r requirements.txt
cp .env.example .env            # defaults already point at the Docker database
uvicorn app.main:app --reload --port 8000
```

### Windows PowerShell

Run from the repository root, then switch to `backend`:

```powershell
docker compose up -d db

Set-Location .\backend
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
Copy-Item .env.example .env
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```

If PowerShell blocks venv activation, either allow local scripts for your user
with `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser`, or
run the venv's Python directly as `.\.venv\Scripts\python.exe`.

To use your own local PostgreSQL instead, create a database (`createdb booking`) and set `DATABASE_URL` in `.env`, e.g. `postgresql+psycopg://<user>:<password>@localhost:5432/booking`.

On startup the app waits for the database, creates the tables and inserts demo data if it is empty.

## Demo data (seed)

`app/data/seed.py` runs automatically on every startup but only inserts data when the database is empty. To run it by hand (inside `backend/`, venv active):

```bash
python -m app.data.seed      # creates missing tables, seeds only if empty
```

To start over with fresh demo data, empty the database first:

### macOS / Linux

```bash
# Docker database
docker compose down -v && docker compose up --build

# your own local Postgres (deletes everything in the "booking" database)
dropdb -h localhost -U postgres booking && createdb -h localhost -U postgres booking
python -m app.data.seed      # or just start the backend
```

### Windows PowerShell

For the Docker database, run from the repository root:

```powershell
docker compose down -v
docker compose up --build
```

For your own local PostgreSQL, run from `backend` (this deletes everything in
the `booking` database):

```powershell
dropdb -h localhost -U postgres booking
createdb -h localhost -U postgres booking
python -m app.data.seed
```

- API: http://localhost:8000/api
- Interactive docs (Swagger): http://localhost:8000/docs
- Health check: http://localhost:8000/api/health

## Tests

Tests run against a real PostgreSQL database named `<your database>_test`, created automatically. Your main data is not touched.

```bash
# in Docker (from the repository root)
docker compose exec backend pytest -v

# or locally, inside backend/ with the venv active
pytest -v
```

They cover holds, confirm, cancel, hold expiry, validation, show overlap, and two concurrency tests (20+ threads booking the same seats at once).

## Endpoints

| Method | Path | Purpose | Success |
| --- | --- | --- | --- |
| GET | `/api/theatres` | List theatres | 200 |
| GET | `/api/theatres/{id}/shows` | Upcoming shows of a theatre with seats left | 200 |
| GET | `/api/shows/{id}/seats` | Seat map: `available` / `held` / `booked` per seat | 200 |
| POST | `/api/holds` | Hold seats for `HOLD_MINUTES` `{show_id, seat_ids}` | 201 |
| DELETE | `/api/holds/{booking_id}` | Release a hold early | 204 |
| GET | `/api/bookings/{booking_id}` | One booking | 200 |
| POST | `/api/bookings/{booking_id}/confirm` | Confirm a hold `{customer_name, phone}` | 200 |
| GET | `/api/bookings?phone=...` | Bookings for a phone number | 200 |
| POST | `/api/bookings/{booking_id}/cancel` | Cancel `{phone}` | 200 |
| GET | `/api/shows` | All upcoming shows (admin) | 200 |
| POST | `/api/shows` | Create a show `{theatre_id, movie_name, start_time, duration_minutes}` | 201 |

Errors are always `{"detail": "readable message"}`:

| Status | Meaning | Example |
| --- | --- | --- |
| 400 | Request doesn't fit this show | Seat belongs to another theatre |
| 404 | Not found | Unknown show, or booking with a wrong phone |
| 409 | Conflicts with the current state | Seat just taken, already cancelled, show started, overlapping show |
| 410 | Hold expired | Confirming after the hold ran out |
| 422 | Invalid input | No seats, duplicate seats, more than 10, bad phone |

## How double booking is prevented

1. `hold_seats()` locks the show row (`SELECT ... FOR UPDATE`), so holds for the same show are processed one at a time and the "is it free?" check is exact.
2. A partial unique index `UNIQUE (show_id, seat_id) WHERE is_active` on `booking_seats` makes it impossible for the database to store two active bookings of one seat. A collision returns 409.

More detail is in [DECISIONS.md](../DECISIONS.md).
