#!/bin/zsh
# Stops the V2 H3 judge once its own estimated cost reaches $1 CNY (balance 6.79 at its start, floor 6.04, 0.10 margin for billing lag).
P="only H3 --workers 3 --out eval/results/v2/h3-flash"
while pgrep -f "$P" >/dev/null; do
  c=$(python3 eval/runs/h3-cost.py | awk '{print $3}'); echo "$(date +%H:%M:%S) est ¥$c"
  python3 -c "import sys;sys.exit(0 if $c < $1 else 1)" || { pkill -f "$P"; echo "STOPPED at est ¥$c"; exit 0; }
  sleep 10
done
