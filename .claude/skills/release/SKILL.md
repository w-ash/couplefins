---
name: release
description: Cuts a couplefins release. Reconciles the backlog version, bumps the version, writes the changelog entry, runs the gate with zero tolerance, commits and pushes, then tags to deploy once the user agrees.
argument-hint: version (e.g., "v1.2.2"); omit to take the first Planned row
disable-model-invocation: true
allowed-tools: Bash Read Edit Grep Glob
---

# Release $ARGUMENTS

Follow the release procedure of the `ops:changelog-standard` skill and the series rules of the
`ops:backlog-standard` skill. Load both first. In couplefins, where they differ, this skill wins:

Recent commits:
!`git log --oneline -5`

- Version: `$ARGUMENTS`, or the first `Planned` row of the matrix in `docs/backlog/README.md`.
  A version whose stories are all `[x]` and whose row is `Completed` is already released: stop.
  When stories stay open, mark the row `Partial`. Archive a series file to
  `docs/backlog/completed/` only when every version in it is done.
- Acceptance criteria: compare `docs/user-flows.md` with what shipped and propose updates to the
  user; don't edit it silently.
- Mode: release-per-ship. Bump `version` in `pyproject.toml` only when this version is higher.
  Keep `APP_VERSION` in `src/config/constants.py` equal to it and `SCHEMA_VERSION` equal to the
  Alembic head (`ls alembic/versions/`). Run `uv sync` when `pyproject.toml` changed.
  `release.yml` refuses a tag with no `CHANGELOG.md` section.
- Gate, every line clean, with zero errors and zero warnings:
  ```bash
  uv run ruff check . --fix && uv run ruff format .
  uv run basedpyright src/
  uv run vulture
  uv run pytest
  pnpm --prefix web generate   # Orval codegen, when backend schemas changed
  pnpm --prefix web check      # Biome + tsc + build
  pnpm --prefix web test
  ```
  A vulture hit is dead code to delete, or a false positive (framework-consumed field, Pydantic
  serialization) to add to `vulture_whitelist.py` with a reason. A fix that touches 5+ files or a
  public API goes to the user as options.
- Commit: `type(scope): summary (vX.Y.Z)`. Fix a failing pre-commit hook; never `--no-verify`.
- Push: `git push origin main`, then confirm the hash with `git ls-remote --heads origin main`.
  Both laptops pull from `origin/main`, and an applied Neon migration strands the other machine
  until the code is pushed.
- Tag: ask the user first, because the tag deploys. `git tag vX.Y.Z && git push origin vX.Y.Z`,
  then `gh run watch` and check that <https://couplefins.fly.dev/api/v1/health> reports the new
  `version` and `schema_current`. `docs/deployment.md` has the rest.
