#!/bin/bash
# Incremental collection pass for everything except X (see run_x.sh). Schedule with
# cron, e.g. every 6 hours:
#   0 */6 * * * /Users/patrickhulme/congress-corpus/run_daily.sh
cd "$(dirname "$0")" || exit 1
# single-instance lock (macOS has no flock): stale if the PID is dead
LOCKDIR="/tmp/congress-corpus-$(basename "$0").lock"
if ! mkdir "$LOCKDIR" 2>/dev/null; then
  oldpid=$(cat "$LOCKDIR/pid" 2>/dev/null)
  if [ -n "$oldpid" ] && kill -0 "$oldpid" 2>/dev/null; then exit 0; fi
  rm -rf "$LOCKDIR"; mkdir "$LOCKDIR" || exit 0
fi
echo $$ > "$LOCKDIR/pid"
trap 'rm -rf "$LOCKDIR"' EXIT

mkdir -p logs
exec >> "logs/run_$(date +%Y%m%d).log" 2>&1
echo "=== $(date) ==="
.venv/bin/python collect.py roster --refresh      # keep the member roster current (new Congress, resignations)
.venv/bin/python collect.py social --bluesky --youtube
.venv/bin/python collect.py crec                      # new Record days since last run
.venv/bin/python collect.py press --pages 1           # newest page of every member site
.venv/bin/python collect.py bills                     # congress.gov bills/resolutions updated since last run (+ cosponsors)
.venv/bin/python collect.py hearings                  # GovInfo CHRG hearings printed/changed since last run
.venv/bin/python collect.py status
.venv/bin/python collect.py newsletters
.venv/bin/python collect.py ytx --since 2026-11-01 --limit 60
.venv/bin/python collect.py watch | tee /tmp/cc_watch_out.txt
.venv/bin/python collect.py votes | tee -a /tmp/cc_watch_out.txt
.venv/bin/python collect.py health
if grep -qE '^(SPIKE|DECAY|VOTE)' /tmp/cc_watch_out.txt; then
  msg=$(grep -E '^(SPIKE|DECAY|VOTE)' /tmp/cc_watch_out.txt | head -3 | cut -c1-200 | tr '\n' ' ')
  osascript -e "display notification \"$msg\" with title \"CSUMF crisis watch\"" || true
fi
