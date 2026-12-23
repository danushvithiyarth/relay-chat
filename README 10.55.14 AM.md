# Team chat

One chat room for a small team: register, log in, talk live, see who is online.

| Part | Technology | Folder |
|---|---|---|
| Frontend | Next.js (Node 20+) | `frontend/` |
| Backend | FastAPI (Python 3.12+) | `backend/` |
| Database | PostgreSQL, schema managed by Flyway | `db/migrations/` |

`docker-compose.yml` only starts PostgreSQL and runs the migrations for local development.

## Run it locally (three terminals)

Use `localhost` in the browser (not 127.0.0.1).

1. Database and migrations (letters and numbers only in the password):

       export DB_PASSWORD=choosepassword123
       docker compose up -d

2. Backend:

       cd backend
       python3 -m venv .venv && source .venv/bin/activate
       pip install -r requirements.txt
       export DATABASE_URL=postgresql://chat:$DB_PASSWORD@localhost:5432/chat
       export COOKIE_SECURE=false          # local HTTP only
       uvicorn app.main:app --reload

3. Frontend:

       cd frontend
       npm install
       npm run dev

4. Open http://localhost:3000, register two users in two browsers (or one normal and one private window) and chat.

Backend tests (database must be running): `cd backend && python -m pytest`

## How it works

- Messages and users live in PostgreSQL. Sessions live there too, so any backend pod can check a login.
- The browser keeps a WebSocket open to one backend pod. A saved message triggers a PostgreSQL `NOTIFY`. Every pod is listening (`LISTEN`) and forwards it to its own connected users. This is how two pods stay in sync.
- All of that is inside `backend/app/pubsub.py` (`publish` and `run_subscriber`). To move to ElastiCache later, change only that file.
- "Online" users are rows in the `presence` table, refreshed every 20 seconds.
- If the connection drops, the browser reconnects and asks for the messages it missed.

## Settings the backend reads

| Variable | Meaning | Default |
|---|---|---|
| `DATABASE_URL` | PostgreSQL address (required) | none |
| `COOKIE_SECURE` | `true` when served over HTTPS | `true` |
| `ALLOWED_ORIGINS` | Sites allowed to open the WebSocket, comma separated. Set to your real URL | `http://localhost:3000` |

The frontend has one setting, `BACKEND_URL` (default `http://localhost:8000`). It is read at **build** time and only matters for local development.

## Notes for deployment

- Routes: `/api/*` goes to the backend (including the WebSocket at `/api/ws`), everything else to the frontend.
- Backend: port 8000, liveness `/health`, readiness `/ready`, Prometheus metrics at `/metrics/`.
  Chat metrics: `chat_connected_users`, `chat_messages_total`, `chat_failed_logins_total`, `chat_listener_connected`, `chat_ws_rejected_total`.
- Frontend: port 3000, probe `/healthz`. `next.config.mjs` uses `output: "standalone"`, so a container runs `node server.js` from `.next/standalone` (copy `.next/static` and `public` next to it).
- The load balancer must allow WebSockets and keep idle connections open longer than 20 seconds (the heartbeat interval).
- Run migrations before the backend starts, and never edit a migration that has run. Add a new `V3__...sql`.
- Use a managed PostgreSQL user with a strong password from a secret store.

## Known gaps (good things to add later)

- No rate limit on login and register.
- Expired rows in `sessions` are never deleted.
- The frontend has no automated tests and exposes no metrics.
- One room only, no private chats.
