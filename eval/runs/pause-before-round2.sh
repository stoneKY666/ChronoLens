#!/bin/zsh
# Stops gen-v2-rounds.sh (pid $1) in its 20 s sleep after round 1, before any second attempt starts.
LOG=eval/runs/gen-v2-rounds.log
while kill -0 $1 2>/dev/null; do
  if grep -qE '^t07 (final|error|incomplete|done|needs)|attempt 2 |^t04 attempt' $LOG; then
    sleep 2; pkill -P $1 sleep; kill $1; pkill -f 'caffeinate -i eval/runs/gen-v2-rounds'
    echo "PAUSED before round 2 by pause-before-round2.sh at $(date +%H:%M:%S)" >> $LOG; exit 0
  fi
  sleep 3
done
