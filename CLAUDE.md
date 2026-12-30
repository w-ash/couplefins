# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What This Project Does

Couplefins is a household finance tool for couples. Each person uses their own Monarch Money account, tags household expenses, and exports monthly CSVs. The app handles three core use cases:

1. **Settlement** — "Who owes whom?" Each transaction has a `payer_percentage` (0-100). When < 100, the difference is owed to the payer. Every settlement explicitly records the months it covers as (year, month, amount) portions summing to the settlement amount (v1.11.0) — one portion for the monthly rent transfer, several for a catch-up lump (allocated at record time, oldest covered month first, remainder on the last). A month's balance is its charges' shares net minus the portions allocated to it; a year is the sum of its months, and Settle Up shows one year at a time with no all-time figure. Coverage is never inferred and portions are never reallocated — display math is purely additive.
2. **Budgeting** — "Are we on track?" Each transaction has a `household` flag (bool). When true, it counts toward the household budget. Categories can also opt in personal spending via `include_personal`.
3. **Home** — "What needs us, and what is next?" Projects, tasks, decisions, parties, places, and captures, with a change record and undo. People change it on the Home pages; agents change it through the MCP endpoint under service tokens (three fixed roles), and an agent's change applies at once, logged with an undo, except that `delete_item` erases for good and an added party, place, or phase has no undo. It holds no money figures.

`payer_percentage` and `household` are orthogonal — a transaction can be household without being split (concert tickets each person bought), or split without being household (unusual, but the fields are independent). There is no `TransactionType` enum; "shared", "spotted", and "household-no-split" are human descriptions of field combinations, not stored types.

The Monarch CSV `shared` tag maps to `household=true` with a default 50/50 split on import. "Shared" is a tag name, not a domain concept — the domain concept is "household."

Read these on demand — they are not preloaded:

- `docs/domain.md` — tags, splits, settlement math, spending lenses, joint accounts, loans. Read before changing domain, import, settlement, or budget logic.
- `docs/advances.md` — purchases on personal cards that the joint account pays back: the one definition, with an example and the known gaps. Read before answering or changing anything about joint-account paybacks.
- `docs/user-flows.md` — user stories, acceptance criteria, the monthly ritual. Read before planning or implementing any feature.
- `docs/backlog/README.md` — version matrix, roadmap, setup instructions. Read when releasing a version or checking what landed when.
- `docs/deployment.md` — hosting on Fly.io, the deploy flow, configuration and secrets. Read when touching the Dockerfile, fly.toml, CI workflows, or anything about how the app runs in production.
- `docs/ext-api.md` — the contract for `/api/ext/v1` and the MCP endpoint: token roles and scopes, routes, agent tools, error bodies. Read before changing an ext route, an MCP tool, a scope, or a role.

## Core Principles (YOU MUST FOLLOW)

- **Python 3.15+** — PEP 695 generics, PEP 604 unions, PEP 649 deferred annotations, `datetime.now(UTC)` for stamps, `household_date()` from `src/application/use_cases/_shared/household_clock.py` for the household's "today" (`HOUSEHOLD__TIME_ZONE`; never the UTC date), structlog not stdlib logging, `from __future__ import annotations` is banned
- **Ruthlessly DRY** — no code duplication
- **Immutable Domain** — pure transformations, no side effects in domain layer
- **Batch-First** — design for collections, single items are degenerate cases
- **Validate at Boundaries** — typed models at entry points, trust internals
- **Rules in Python** — figures, states, and flags are computed in Python and served precomputed, Home pages included; the web shows them and does no arithmetic or rule logic of its own
- **Public repo** — everything committed here is public: no home address, account numbers, real financial figures, or details from the maintainer's private life, notes, or repos, in code, docs, backlog notes, or commit messages. Example people are Alice and Bob. The author's name appears only as the author credit: the README's author line, the LICENSE copyright line, and package metadata

## Architecture

`Interface → Application → Domain ← Infrastructure`

- **Domain** (`src/domain/`): Pure logic, entities, repository Protocols. Imports only the standard library and attrs.
- **Application** (`src/application/`): A use case is `async def verb_noun(uow, ...)`, one module per noun under `use_cases/` (Home's in `use_cases/home/`). Callers run `execute_use_case(fn, *args)`; the runner owns the session and the unit of work and rolls back on an error. A write commits as its last write; a read never commits.
- **Infrastructure** (`src/infrastructure/`): SQLAlchemy repos (PostgreSQL/asyncpg via Neon) on `repositories/base.py`, CSV parsing. Implements domain Protocols.
- **Interface** (`src/interface/`): Thin FastAPI handlers in `api/` (5-10 lines) and the MCP servers in `mcp/`, delegating to use cases.
- **Frontend** (`web/`): React 19 + Tailwind v4 + Tanstack Query. Orval codegen from OpenAPI spec.

## Essential Commands

```bash
# Backend
uv run pytest                           # Fast tests (skips slow); integration tests skip unless TEST_DATABASE__URL is set (they empty it)
uv run pytest -m "" -n 8 --dist loadscope  # All tests; each worker makes and drops its own database, <name>_gwN
uv run pytest -k "test_name"            # Single test by name

# Frontend / full stack
# API (:8001) + Vite (:5174) on the local database; Vite opens a browser unless BROWSER=none
DATABASE__URL=postgresql+asyncpg://couplefins:couplefins@localhost:5433/couplefins_dev BROWSER=none pnpm dev
BROWSER=none pnpm --prefix web dev      # Vite only, no API or database: enough for the fixture e2e specs
pnpm test                               # Vitest
pnpm check                              # Biome lint + tsc + vite build
pnpm generate                           # Orval codegen (refreshes OpenAPI first)

# Dependencies
pnpm deps                               # Newest Python and web packages within their ranges, and the newest Postgres 18 test container

# Quality gate (run before committing; CI also runs pnpm check and pnpm test)
uv run ruff check . --fix && uv run ruff format . && uv run basedpyright src/ && uv run vulture && uv run pytest
```

**Production:** `.env` can point `DATABASE__URL` at the production database, and the API migrates and seeds its database at startup. A bare `pnpm dev`, `uvicorn`, or `alembic` therefore runs against production. Put the local `DATABASE__URL` above on the same command line each time, `uv run alembic` included; it overrides `.env`, and an `export` doesn't last between an agent's Bash calls. If `couplefins_dev` doesn't exist, create it in the running test container: `docker compose exec -T test-db createdb -U couplefins couplefins_dev`.

The eleven e2e specs in `web/e2e/` each name in their header the database (fresh for eight, none for the three fixture specs), commands, and variables they need; `web/e2e/helpers.ts` gives the login limits to raise. Start Vite with `BROWSER=none` there too.

## Testing Self-Check (after every implementation)

1. Did I write tests? If not, write them now.
2. Right level? Domain=unit, UseCase=unit+mocks, Repository=integration, Routes=integration. A route test proves the wiring; the rule's cases live in unit tests. Delete a migration's data test in the release after it ships.
3. Beyond happy path? Error cases, edge cases, validation.
4. Using existing factories from `tests/fixtures/`?
5. Tests pass? `uv run pytest tests/path/to/test_file.py -x`

## Planning Self-Check (before implementing a feature)

1. Which user stories in `docs/user-flows.md` does this serve?
2. What does the backlog spec in `docs/backlog/` say about implementation?
3. After implementing, do the user story's Given/When/Then criteria pass?
4. Did development reveal missing stories or stale criteria? Propose updates to `docs/user-flows.md`.
