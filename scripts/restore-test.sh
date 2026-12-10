#!/usr/bin/env bash
# Restore the newest good dump into a scratch database, compare row counts with the
# dump's counts file, boot the app against it, and delete the scratch database.
#
# Usage:
#   scripts/restore-test.sh                  # local scratch database (RESTORE__LOCAL_ADMIN_URL)
#   scripts/restore-test.sh --target neon    # scratch Neon branch (RESTORE__NEON_PROJECT_ID, NEON_API_KEY)
#   scripts/restore-test.sh --keep           # leave it for a rehearsal import
#   scripts/restore-test.sh --dump PATH      # a given dump instead of the newest
#
# The logic is in src/ops/restore_check.py.
set -euo pipefail
PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_DIR"
exec uv run --project "$PROJECT_DIR" --quiet python -m src.ops.restore_check "$@"
