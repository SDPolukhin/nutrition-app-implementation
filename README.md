# Nutrition Tracker — Implementation

This tree is a **development prototype**: it is what runs locally during
active work. A hardened deployment is out of scope here.

Routine tasks are wrapped in a [`Makefile`](Makefile) — run `make help`
to list targets.

## Layout

```
implementation/
├── Makefile               Make targets for dev + ops
├── backend/               FastAPI app, migrations, tests
├── frontend/              React + Vite SPA (see frontend/README.md)
├── docker-compose.yml     Dev stack: postgres, redis, ollama, app
└── scripts/init-db.sh     Bootstraps roles + extensions on first DB start
```

## Prerequisites

- **Docker + Docker Compose v2** (`docker compose`, not `docker-compose`).
  The backend stack runs in containers.
- **Node.js 20+** — for the Vite dev server. The `Makefile` runs
  `npm install` automatically on first use of any frontend-touching
  target.
- **Python 3.13 or 3.14** — only needed for running unit tests outside
  Docker, via `make backend-venv`.

The LLM (Ollama) runs as a compose service. First `make dev` blocks
while the default model (`qwen3:8b`, multilingual — covers Russian,
CJK, Arabic, Hebrew) downloads — several minutes, ~5 GB. The named
volume `ollama_models` persists the blobs, so subsequent boots are
fast. Override the model by exporting `OLLAMA_MODEL` in the shell
before `make dev` (both the ollama and app services read the same
value). Llama 3.x is *not* recommended — its formal language coverage
excludes Russian, CJK, Arabic, and Hebrew.

## Quickstart

Two terminals:

```bash
make dev            # postgres + redis + ollama + app (Docker)
make dev-frontend   # Vite dev server on http://localhost:5173
```

The first invocation of any frontend target runs `npm install`
automatically. Backend code changes hot-reload via uvicorn (the
`backend/app` directory is bind-mounted into the container). Visit
`http://localhost:5173`.

`REGISTRATION_MODE=open` is the default in the dev compose — anyone
hitting `POST /auth/register` gets an account. The other modes
(`closed`, `invite`) are implemented but disabled in dev for
convenience.

### What's running where

```
┌────────────────────┐      ┌─────────────────────────────────┐
│  Browser :5173     │ ──── │  Vite dev server (host)         │
└────────────────────┘      │  - serves /src/                 │
                            │  - proxies /api/* → :8000       │
                            └────────────────────┬────────────┘
                                                 │
                            ┌────────────────────▼────────────┐
                            │  app container :8000            │
                            │  uvicorn (auto-reload on edits) │
                            │  applies `alembic upgrade head` │
                            │  before launching uvicorn       │
                            └────────────────────┬────────────┘
                                                 │
                              ┌──────────────────┴────────────┐
                              │                               │
                  ┌───────────▼────────────┐    ┌─────────────▼──────────┐
                  │  postgres container    │    │  redis container       │
                  │  pgvector + pg_trgm    │    │                        │
                  └────────────────────────┘    └────────────────────────┘
```

### Backend on the host (optional)

Useful if you want to attach a debugger to the FastAPI process directly.

```bash
# 1. Postgres + Redis only
docker compose up -d postgres redis

# 2. Backend deps in a host venv (one-time, ~5 minutes; pulls torch-cpu)
make backend-venv

# 3. Apply schema migrations
backend/.venv/bin/alembic -c backend/alembic.ini upgrade head

# 4. Run with hot reload
backend/.venv/bin/uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 \
    --app-dir backend
```

## Operator CLI

`python -m app.admin` exposes the operator surface for actions that
have no HTTP equivalent — granting/revoking the `is_instance_admin`
flag and bootstrapping the first user on a fresh instance. Wrapped by
`make admin-*` targets:

| Command | Effect |
|---|---|
| `make admin-create EMAIL=you@example.com` | Creates a new user and grants `is_instance_admin = true` in one transaction. Prompts for a password. |
| `make admin-promote EMAIL=...` | Sets `is_instance_admin = true` on an existing user. |
| `make admin-demote EMAIL=...` | Sets `is_instance_admin = false`. Refuses to demote the last admin. |
| `make admin-list` | Prints every user with `is_instance_admin = true`. |

These never appear on the HTTP surface: granting admin from inside a
session is a privilege-escalation primitive.

## Database migrations

Each component owns a subdirectory under
[`backend/migrations/`](backend/migrations/). One shared `alembic.ini`
applies migrations across all schemas in the order declared in
`migrations/env.py::SCHEMAS_IN_ORDER`. Migrations run as
`nutrition_admin`, which bypasses RLS so DDL can touch every schema.

Generate a new revision targeted at one schema:

```bash
cd backend
.venv/bin/alembic revision -m "add foo" -x schema=users
```

The file lands in `migrations/users/`. The dev compose runs
`alembic upgrade head` on container start, so pending revisions apply
automatically on `make dev` / restart.

## Testing

```bash
make backend-venv     # one-time, creates backend/.venv (~5 minutes; pulls torch-cpu)
make test             # backend unit pytest, ~1 second
make test-integration # backend HTTP-level integration suite, ~60 seconds
make test-all         # both
make lint             # frontend ESLint + tsc
```

Two suites:

- **Unit (`make test`)** — pure logic, no DB. Schemas, token generation,
  recommendation math, constraint validation, OCR regex fallback. Fast
  (~1 s for ~270 tests) and runs with no dependencies beyond the venv.
- **Integration (`make test-integration`)** — drives the real FastAPI
  app over HTTP. Reuses the running dev compose's postgres + redis on
  their default ports (so `make dev` is a prerequisite); a separate
  database `nutrition_test_db` is created on first run and truncated
  between tests. The LLM (Ollama), OCR (Tesseract), embeddings
  (sentence-transformers), OpenFoodFacts, and Open Prices are faked at
  the class level, so the suite is hermetic apart from the dev compose.
  Each test registers users / mints invites / parses receipts / logs
  meals through real HTTP calls. ~60 s for ~40 tests.

The integration suite carries the `integration` pytest marker so it
never accidentally runs as part of the unit pass. Re-run a single
test with `pytest -m integration -k <name> -v` from `backend/`.
