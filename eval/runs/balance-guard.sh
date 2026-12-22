#!/bin/zsh
# Kills the V2 H3 judge (pattern $1) if the DeepSeek balance falls to $2 or below. Checks every 30 s.
while pgrep -f "$1" >/dev/null; do
  b=$(curl -s "${DEEPSEEK_BASE_URL%/}/user/balance" -H "Authorization: Bearer $DEEPSEEK_API_KEY" | python3 -c "import json,sys;print(json.load(sys.stdin)['balance_infos'][0]['total_balance'])")
  echo "$(date +%H:%M:%S) $b"
  python3 -c "import sys;sys.exit(0 if float('$b')>$2 else 1)" || { pkill -f "$1"; echo "STOPPED at $b"; exit 0; }
  sleep 30
done
