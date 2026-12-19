# Couplefins

Shared finance reconciliation tool for couples. Each person uses their own Monarch Money account, tags shared expenses, and exports monthly CSVs. Couplefins replaces the spreadsheet for reconciling who owes whom and tracking shared budgets by category. Its Home pages hold the household's projects, tasks, and decisions, with the people, firms, and places they involve, and a record of every change with an undo.

## The Problem

Two people share expenses but track finances separately in Monarch Money. Each month they need to figure out who owes whom, check budget progress, and settle up. The spreadsheet they used was manual, error-prone, and nobody looked forward to updating it.

## The Solution

Each person exports their Monarch CSV, uploads it, and reviews their shared transactions. Then they sit down together for ~15 minutes to settle the balance, review the budget, and lock the month. The app handles the math, tracks history, and exports adjustment CSVs back to Monarch so each person's account reflects their true share.

## Prerequisites

- Python 3.14+
- [uv](https://docs.astral.sh/uv/) for dependency management
- Node.js 24 and [pnpm](https://pnpm.io/) for the web UI
- PostgreSQL 18 — either a [Neon](https://neon.tech) account (recommended) or a local install

## Database Setup

The app uses PostgreSQL via SQLAlchemy async (asyncpg). You need a running PostgreSQL instance — either remote on Neon or local on your machine.

### Option A: Neon (recommended)

1. Create a free project at [neon.tech](https://neon.tech)
2. Copy the connection string from the Neon dashboard
3. Set it in `.env`:
   ```
   DATABASE__URL=postgresql+asyncpg://user:pass@ep-xxxx.us-east-2.aws.neon.tech/couplefins?sslmode=require
   ```

Neon handles connection pooling, backups, and branching. The app connects over the network — no local database files.

### Option B: Local PostgreSQL

1. Install PostgreSQL 18 (`brew install postgresql@18` on macOS)
2. Create a database:
   ```bash
   createdb couplefins
   ```
3. Set it in `.env`:
   ```
   DATABASE__URL=postgresql+asyncpg://localhost:5432/couplefins
   ```

### Running migrations

After setting `DATABASE__URL`, create the schema:

```bash
uv run alembic upgrade head
```

### Test database

Integration tests use a separate `TEST_DATABASE__URL` (never `DATABASE__URL`) and empty all tables on teardown. With `-n`, each worker makes and drops a database of its own, so the user must be able to create databases. The `.env.example` defaults to a local Postgres 18 container defined in `docker-compose.yml`:

```bash
docker compose up -d                   # Start Postgres 18 on :5433
uv run pytest tests/integration/ -x    # Requires TEST_DATABASE__URL
uv run pytest tests/unit/ -x           # No database needed
```

If `TEST_DATABASE__URL` is unset, integration tests are skipped.

## Quick Start

```bash
# Clone and install
git clone https://github.com/w-ash/couplefins.git
cd couplefins
uv sync

# Set up environment
cp .env.example .env
# Edit .env with your DATABASE__URL (see Database Setup above)

# Run database migrations
uv run alembic upgrade head

# Install frontend dependencies
pnpm --prefix web install

# Start the local Postgres 18 test container (for `pytest tests/integration/`)
docker compose up -d

# Start both servers (API on 8001, UI on 5174)
pnpm dev
```

## Development

```bash
# Backend
uv run pytest                           # Fast tests (skips slow/diagnostic)
uv run pytest -m "" -n 8 --dist loadscope  # All tests, on 8 workers with a database each
uv run pytest tests/unit/ -x            # Unit tests, stop on first failure
uv run ruff check . --fix               # Lint + autofix
uv run ruff format .                    # Format
uv run basedpyright src/                # Type check

# Frontend
pnpm --prefix web dev                   # Vite dev server (port 5174)
pnpm --prefix web test                  # Vitest
pnpm --prefix web check                 # Biome lint + tsc (app and e2e) + vite build
pnpm --prefix web generate             # Orval codegen from OpenAPI spec

# Quality gate (run before committing)
uv run ruff check . --fix && uv run ruff format . && uv run basedpyright src/ && uv run vulture && uv run pytest
pnpm --prefix web check && pnpm --prefix web test
```

## Project Structure

```
src/
├── domain/          # Pure business logic, entities, repository protocols
├── application/     # Use cases (async functions run by execute_use_case), chat assistant
├── infrastructure/  # SQLAlchemy repos (PostgreSQL/asyncpg), CSV parsing
├── interface/       # FastAPI route handlers (api/), MCP endpoint for agents (mcp/)
├── ops/             # Backups and the test restore
├── config/          # Settings, constants, logging
└── cli.py           # Token and password commands

web/src/
├── api/             # Fetch client, query client, generated hooks
├── components/      # Shared UI components
├── layouts/         # App shell, sidebar
├── hooks/           # Shared hooks
├── lib/             # Utilities, formatting, constants, identity and theme stores
├── pages/           # Route-level page components
└── test/            # Test setup, utilities, providers

web/e2e/             # Playwright specs

tests/
├── unit/            # Domain + use case tests (mocked)
├── integration/     # Repository + API route tests (real DB)
└── fixtures/        # Factory functions, mock UoW
```

## Documentation

- [Domain concepts](docs/domain.md) — Monarch Money conventions, reconciliation math, accounting model
- [User flows](docs/user-flows.md) — Personas, monthly workflow, user stories with acceptance criteria
- [The ext API](docs/ext-api.md) — The contract for the sync job and agents: routes, scopes, MCP tools
- [Deployment](docs/deployment.md) — Fly.io, backups, and configuration
- [Project roadmap](docs/backlog/README.md) — Version matrix, infrastructure readiness, technical decisions
