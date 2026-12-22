#!/bin/zsh
# V2 lessons, one prompt at a time, fixed retry rule for every prompt:
#   up to 3 attempts; stop at the first attempt that produces a page (done / needs_review / incomplete);
#   a trap stopped by the evidence review (needs_evidence) is a final answer and is not retried.
# Every attempt's job file is kept as lessons/<task>.job.<n>.json. Stops when DeepSeek spend reaches the cap.
# Keys come from the environment only.
cd "$(dirname $0)/../.."
START=${START:?}; CAP=${CAP:?}; L=eval/results/v2/lessons
bal() { curl -s "${DEEPSEEK_BASE_URL%/}/user/balance" -H "Authorization: Bearer $DEEPSEEK_API_KEY" | python3 -c "import json,sys;print(json.load(sys.stdin)['balance_infos'][0]['total_balance'])"; }
st() { python3 -c "import json;j=json.load(open('$L/$1.job.json'));print(j['status'], 'page' if j.get('html') else 'nopage')"; }
for t in "$@"; do
  n=$(ls $L/$t.job.[0-9].json 2>/dev/null | wc -l | tr -d ' ')
  if [ -f $L/$t.job.json ] && [ $n = 0 ]; then cp $L/$t.job.json $L/$t.job.1.json; n=1; fi   # attempt made before the rule
  while :; do
    if [ $n -gt 0 ]; then
      read s p <<< "$(st $t)"
      [ $p = page ] && { echo "$t final: $s after $n attempt(s)"; break; }
      [ $s = needs_evidence ] && [[ $t = t* || $t = x* ]] && { echo "$t final: trap refused by evidence review after $n attempt(s)"; break; }
      [ $n -ge 3 ] && { echo "$t final: $s, no page after 3 attempts"; break; }
    fi
    sleep 20; b=$(bal)                       # billing lags a little behind the last attempt
    if [[ $t = t* || $t = x* ]]; then MIN=${MIN_TRAP:-0.30}; else MIN=${MIN_REAL:-1.30}; fi
    python3 -c "import sys;sys.exit(0 if $CAP-($START-$b) >= $MIN else 1)" || { echo "$t: less than $MIN left under the cap at balance $b, skip"; continue 2; }
    n=$((n+1)); echo "$t attempt $n (balance $b)"
    rm -f $L/$t.lesson.json
    EVAL_DATA=results/v2 HISTFIG_SERVER=http://127.0.0.1:8765 python3 eval/generate.py --only $t --force
    cp $L/$t.job.json $L/$t.job.$n.json
  done
done
echo "final balance $(bal)"
