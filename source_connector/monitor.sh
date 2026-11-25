#!/usr/bin/env bash
# Run the collector every 10 minutes in a loop (foreground).
# Start it, leave it running:   ./monitor.sh
# Run in background + log:       nohup ./monitor.sh > monitor.log 2>&1 &
# Stop it:                       Ctrl-C  (or: pkill -f monitor.sh)
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INTERVAL=600   # 10 minutes

echo "Monitor started — collecting every $((INTERVAL/60)) min. Ctrl-C to stop."
while true; do
    # Don't let one failed cycle kill the loop.
    bash "$HERE/run_cycle.sh" || echo "(cycle failed; will retry next interval)"
    sleep "$INTERVAL"
done
