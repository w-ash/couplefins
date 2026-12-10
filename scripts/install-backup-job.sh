#!/usr/bin/env bash
# Install the nightly backup as a launchd job for this user.
#
# Usage: scripts/install-backup-job.sh [hour]   # default 3, local time
#
# Before installing, set in .env: BACKUP__DATABASE_URL (direct endpoint) and
# BACKUP__COPY_DIR (a folder off this machine). See docs/deployment.md, Backups.
set -euo pipefail
PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
HOUR="${1:-3}"
LABEL=com.couplefins.backup
TARGET="$HOME/Library/LaunchAgents/$LABEL.plist"
LOG="$HOME/Library/Logs/couplefins-backup.log"
# The job's PATH: uv, and the PostgreSQL client tools from Homebrew's libpq.
JOB_PATH="$(dirname "$(command -v uv)"):/opt/homebrew/opt/libpq/bin:/usr/local/bin:/usr/bin:/bin"

sed -e "s|@PROJECT_DIR@|$PROJECT_DIR|g" -e "s|@PATH@|$JOB_PATH|g" \
    -e "s|@HOUR@|$HOUR|g" -e "s|@LOG@|$LOG|g" \
    "$PROJECT_DIR/scripts/launchd/$LABEL.plist.template" > "$TARGET"
plutil -lint "$TARGET"
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$TARGET"
echo "Installed $TARGET; runs daily at $HOUR:15; log $LOG"
echo "Run it now with: launchctl kickstart gui/$(id -u)/$LABEL"
