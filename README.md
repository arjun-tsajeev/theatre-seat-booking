# Theatre Seat Booking

A small web app for booking theatre seats: browse theatres, pick a show, choose seats on a live seat map, check out within a 5-minute hold, and look up or cancel bookings by phone number. Admins create shows on an open admin page.

**Stack:** FastAPI (Python 3.12) · SQLAlchemy 2 · PostgreSQL 16 · React 18 + Vite · nginx · Docker Compose

## Run it

Requires Docker with Compose.

```bash
docker compose up --build
```

That's the only command. Tables and demo data are created automatically on first start.
(With the older standalone Compose v1 the command is `docker-compose up --build`.)

| What | URL |
| --- | --- |
| **App** | http://localhost:5173 |
| **Admin screen** | http://localhost:5173/admin (also linked as "Admin" in the top bar) |
| **API** | http://localhost:8000/api |
| **API docs (Swagger)** | http://localhost:8000/docs |
| PostgreSQL (optional, for inspection) | `localhost:5433`, user/password/db: `booking` |

To start over with fresh demo data:

```powershell
docker compose down -v
docker compose up --build
```

### Demo data

- 3 theatres with different layouts: Galaxy Cinema (10 rows × 12), Riverside Theatre (8 × 10), Starlight Studio (6 × 8).
- 3 shows a day per theatre for the next 4 days (times are generated relative to the first start).
- The first show of each theatre already has seats C3 to C5 booked. Look them up on **My bookings** with phone **9876543210**.

### Settings

Every setting has a working default in `docker-compose.yml`, so no `.env` file is needed.

| File | Used by |
| --- | --- |
| [`.env.example`](.env.example) | `docker compose`: ports, database credentials, hold time. Copy to `.env` to override. |
| [`backend/.env.example`](backend/.env.example) | The backend when run without Docker |
| [`frontend/.env.example`](frontend/.env.example) | `npm run dev` when run without Docker |

More detail: [backend/README.md](backend/README.md) · [frontend/README.md](frontend/README.md)

## Run the tests

The tests use a separate `booking_test` database inside the same Postgres container.

```bash
docker compose exec backend pytest -v
```

They cover the booking rules, including two concurrency tests that fire 20+ simultaneous hold requests at the same seats and check that no seat is ever double booked.

## API overview

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/theatres` | List theatres |
| GET | `/api/theatres/{id}/shows` | Upcoming shows of a theatre, with seats left |
| GET | `/api/shows/{id}/seats` | Seat map: each seat is `available`, `held` or `booked` |
| POST | `/api/holds` | Hold seats for 5 minutes `{show_id, seat_ids}` → 201 |
| DELETE | `/api/holds/{booking_id}` | Release a hold early → 204 |
| GET | `/api/bookings/{booking_id}` | One booking (used by the checkout page) |
| POST | `/api/bookings/{booking_id}/confirm` | Confirm a hold `{customer_name, phone}` |
| GET | `/api/bookings?phone=...` | Find bookings by phone number |
| POST | `/api/bookings/{booking_id}/cancel` | Cancel `{phone}`; the seats become available again |
| GET | `/api/shows` | All upcoming shows (admin) |
| POST | `/api/shows` | Create a show (admin) `{theatre_id, movie_name, start_time, duration_minutes}` |

Errors always come back as `{"detail": "a readable message"}` with a matching status code: 400, 404, 409 (conflict, e.g. seat taken), 410 (hold expired) or 422 (invalid input). See [backend/README.md](backend/README.md) for details.

## Project layout

```
backend/
  app/
    api/          HTTP routes
    core/         application configuration
    data/         demo-data seeding
    db/           database connection and sessions
    models/       database tables
    schemas/      request/response shapes and validation
    services/     booking rules (holds, confirm, cancel, concurrency)
    main.py       app setup, startup, error handlers
  tests/          pytest tests, including concurrency tests
  README.md       backend details
frontend/
  src/
    pages/        one file per screen
    components/   SeatMap, Alert
    api.js        fetch wrapper
  nginx.conf      serves the built app and proxies /api to the backend
  README.md       frontend details
docker-compose.yml
DECISIONS.md      design decisions, edge cases, known gaps
```

## Local development without Docker (optional)

### macOS / Linux

```bash
docker compose up -d db                                   # just the database (port 5433)
cd backend && cp .env.example .env && pip install -r requirements.txt && uvicorn app.main:app --reload
cd frontend && cp .env.example .env && npm install && npm run dev   # http://localhost:5173
```

### Windows PowerShell

Run these commands from the repository root. Start the backend first; in a
second PowerShell window, start the frontend:

```powershell
docker compose up -d db

Set-Location .\backend
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
Copy-Item .env.example .env
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

In the second window:

```powershell
Set-Location .\frontend
Copy-Item .env.example .env
npm install
npm run dev
```

If PowerShell blocks venv activation, either allow local scripts for your user
with `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser`, or
run the venv's Python directly as `.\.venv\Scripts\python.exe`.

Full steps: [backend/README.md](backend/README.md) and [frontend/README.md](frontend/README.md).
