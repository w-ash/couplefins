#!/usr/bin/env bash
# The nightly job: back up, copy off the machine, and say so loudly on failure.
# launchd runs it (scripts/launchd/); see docs/deployment.md, Backups.
set -uo pipefail
PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
echo "== $(date -u +%Y-%m-%dT%H:%M:%SZ) nightly backup"
if "$PROJECT_DIR/scripts/backup-neon.sh" --off-machine; then
    echo "== ok"
    exit 0
fi
status=$?
echo "== FAILED (exit $status); the reason is above"
if command -v osascript >/dev/null 2>&1; then
    osascript -e 'display notification "The nightly backup failed. See ~/Library/Logs/couplefins-backup.log" with title "Couplefins backup" sound name "Basso"' || true
fi
exit "$status"
