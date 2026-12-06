# Frontend: React seat booking UI

React 18 + Vite, React Router, plain CSS (no UI library).

The normal way to run it is from the repository root with `docker compose up --build` (see the [root README](../README.md)). This page covers the frontend on its own.

## Screens

| Path | Screen |
| --- | --- |
| `/` | Theatres |
| `/theatres/:id` | Upcoming shows of a theatre, grouped by day |
| `/shows/:id` | Seat map: select up to 10 seats (refreshes every 5 s) |
| `/checkout/:bookingId` | 5-minute hold countdown, name + phone, confirm |
| `/my-bookings` | Find bookings by phone, cancel |
| `/admin` | Create shows, list upcoming shows |

## Structure

```
src/
  main.jsx          entry point, router
  App.jsx           top bar and routes
  api.js            fetch wrapper; errors become ApiError with the server's message
  format.js         date/time helpers (API sends UTC, UI shows local time)
  styles.css        all styles
  components/
    SeatMap.jsx     seat grid and legend
    Alert.jsx       error / warning / success messages
  pages/            one file per screen
nginx.conf          Docker only: serves the build and proxies /api to the backend
Dockerfile          builds with Node, serves with nginx
```

The app always calls the API on the same origin under `/api`. In development Vite forwards those calls to the backend; in Docker nginx does. So there is no CORS setup and no API URL inside the built code.

## Settings

| Variable | Default | Purpose |
| --- | --- | --- |
| `API_PROXY_TARGET` | `http://localhost:8000` | Where `npm run dev` forwards `/api` |
| `DEV_PORT` | `5173` | Dev server port |

Copy `.env.example` to `.env` to change them. They are only used by `npm run dev`. In Docker, the backend address is set in `nginx.conf` (`http://backend:8000`) and the port mapping in `docker-compose.yml`.

## Run locally without Docker

You need Node 20+ and the backend running on port 8000 (with Docker: `docker compose up -d db backend` from the repository root; or see the [backend README](../backend/README.md)).

### macOS / Linux

```bash
cd frontend
cp .env.example .env     # optional; defaults work
npm install
npm run dev              # http://localhost:5173
```

### Windows PowerShell

Run from the repository root:

```powershell
Set-Location .\frontend
Copy-Item .env.example .env   # optional; defaults work
npm install
npm run dev                   # http://localhost:5173
```

Other commands:

```bash
npm run build      # production build into dist/
npm run preview    # serve the production build locally
```

## Docker

`Dockerfile` has two stages: `node:20-alpine` runs `npm ci` and `npm run build`, then the files in `dist/` are copied into `nginx:1.27-alpine` with `nginx.conf`. The container listens on port 80, mapped to http://localhost:5173 by `docker-compose.yml`. `package-lock.json` must be committed, because `npm ci` needs it.
