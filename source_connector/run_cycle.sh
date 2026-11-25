#!/usr/bin/env bash
# One monitoring cycle: collect from LinkedIn -> structure + store.
# Safe to run repeatedly; duplicate posts are skipped automatically.
# Called by monitor.sh (loop) or by cron every 10 minutes.
set -euo pipefail

PROJECT_DIR="${PROJECT_DIR:-$(cd "$(dirname "$0")" && pwd)}"
# The engine (collectors, main.py, data/) lives under shared/
cd "$PROJECT_DIR/shared"

# Activate the conda env (cron has no conda on PATH, so source it explicitly).
source "$HOME/miniconda3/etc/profile.d/conda.sh"
conda activate social-surf

STAMP="$(date '+%Y-%m-%d %H:%M:%S')"
echo "===== cycle @ $STAMP ====="

# Headless so no browser window pops up on each run. Relies on the saved
# session in .auth/ — if that expires, run once with HEADLESS=0 to re-login.
HEADLESS=1 python collect/linkedin.py
python main.py ingest data/linkedin_collected.json
echo "----- new reviews so far -----"
python main.py reviews | head -1   # prints the running review count
echo
