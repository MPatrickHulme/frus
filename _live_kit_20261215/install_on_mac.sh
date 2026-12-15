#!/bin/bash
# Install the bills + hearings collectors into the LIVE ~/congress-corpus (Mac). Backs up every file it replaces
# (*.bak_20261215_live). Adds no cron line (run_daily.sh, already on cron every 6 h, gains two lines).
# Usage: bash install_on_mac.sh <kit dir>
set -euo pipefail
KIT="$1"; L=~/congress-corpus; TAG=bak_20261215_live
for f in collect.py export.py run_daily.sh cc/health.py; do cp -p "$L/$f" "$L/$f.$TAG"; done
cp "$KIT/congress-corpus/cc/"{apikeys,bills,hearings,health}.py "$L/cc/"
cp "$KIT/congress-corpus/"{collect.py,export.py,run_daily.sh,probe_committee_docs.py} "$L/"
chmod +x "$L/run_daily.sh"
cd "$L" && .venv/bin/python -c "import sys; sys.path.insert(0,'.'); from cc import bills, hearings; print('import ok')"
.venv/bin/python collect.py status | tail -3
echo "installed; backups *.$TAG"
