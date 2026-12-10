#!/usr/bin/env bash
# Dump the database to backups/ and refuse any dump that is not a real backup.
#
# Usage:
#   scripts/backup-neon.sh                 # dump, check, prune
#   scripts/backup-neon.sh --off-machine   # also copy to BACKUP__COPY_DIR
#
# Settings come from the environment or .env (see .env.example, BACKUP__*).
# Exits non-zero, leaves no new file, and prints the reason on any failure.
# The logic is in src/ops/backup.py.
set -euo pipefail
PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_DIR"
exec uv run --project "$PROJECT_DIR" --quiet python -m src.ops.backup "$@"
