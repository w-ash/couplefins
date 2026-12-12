---
name: new-module
description: Step-by-step guide for adding a new vertical-slice module. Use when creating a new domain entity, repository, use case, or API endpoint from scratch.
argument-hint: module name (e.g., "settlement", "budget")
---

# New Module: $ARGUMENTS

Create a complete vertical slice for the `$ARGUMENTS` module. Follow each step in order.

## Step 1: Domain
- Entity in `src/domain/entities/$ARGUMENTS.py`: frozen attrs class `@define(frozen=True, slots=True)`
- Pure rules in `src/domain/$ARGUMENTS.py`: no I/O, no side effects
- Repository Protocol in `src/domain/repositories/unit_of_work.py`, batch-first, with a property for it on `UnitOfWorkProtocol` (`make_mock_uow()` specs its mock from that property)

## Step 2: Infrastructure
- Migration in `alembic/versions/`; set `SCHEMA_VERSION` in `src/config/constants.py` to the new head
- ORM model in `src/infrastructure/persistence/models/$ARGUMENTS_model.py`, registered in `models/__init__.py` (canonical import point)
- Repository in `src/infrastructure/persistence/repositories/$ARGUMENTS_repository.py`: subclass `BaseRepository[Entity, Model]` from `base.py`, set `_model_class`, write static `_to_domain()` / `_to_model()`
- Add it to `UnitOfWork` in `repositories/unit_of_work.py`

## Step 3: Application (Use Case)
- One module for the noun: `src/application/use_cases/$ARGUMENTS.py`
- Each use case is `async def verb_noun(uow: UnitOfWorkProtocol, ...) -> T` with a one-line docstring; no class, no `async with uow`
- Plain parameters; an attrs Command only when it validates or converts input, or when parameters would pass ruff's `max-args = 6`
- Return the value itself; a Result class only for two or more fields
- A write commits as its last write; a read never commits
- A use case whose result depends on the day takes `today: date | None = None` and falls back to `household_date()`
- A helper two modules share lives in `use_cases/_shared/`; any other helper is `_private`
- Name each public use case in `src/application/chat/registry.py`: in a tool's `use_cases`, or in `NOT_IN_CHAT` with the reason

## Step 4: Interface (API Route)
- Routes in `src/interface/api/routes/$ARGUMENTS.py`, registered in `src/interface/api/app.py`
- Thin handlers: `await execute_use_case($ARGUMENTS.verb_noun, ...)`, importing the module
- Request models in `src/interface/api/schemas/$ARGUMENTS.py`; response models subclass `Response` from `schemas/types.py`

## Step 5: Tests
- **Domain unit tests** (`tests/unit/domain/`): pure logic, no mocks
- **Use case unit tests** (`tests/unit/application/`): call the function with `make_mock_uow()`
- **Repository integration tests** (`tests/integration/repositories/`): real DB session
- **Route integration tests** (`tests/integration/api/`): httpx AsyncClient
- Use factories from `tests/fixtures/factories.py` — add new ones as needed
- Cover happy path + error cases + edge cases

## Step 6: Wire Up
- Run the CLAUDE.md quality gate, with `TEST_DATABASE__URL` set
- After a schema change, `pnpm generate`, then `pnpm check` and `pnpm test`
