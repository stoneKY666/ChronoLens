#!/bin/zsh
# V2 lessons on the frozen commit, round by round: every prompt's 1st attempt, then 2nd attempts, then 3rd.
# A prompt is final once it has a page (done / needs_review / incomplete), or when a trap (t*/x*) is refused by the
# evidence review (needs_evidence). Every attempt's job file is kept as lessons/<task>.job.<n>.json.
# No attempt starts with less than MIN (default ¥1.30) left under CAP, counted from START. Keys come from the environment.
# PAUSE_CHECK: after the first 3 prompts' 1st attempts, stop if 2 or more of them have no page.
cd "$(dirname $0)/../.."
START=${START:?}; CAP=${CAP:?}; MIN=${MIN:-1.30}; L=eval/results/v2/lessons; mkdir -p $L
bal() { curl -s "${DEEPSEEK_BASE_URL%/}/user/balance" -H "Authorization: Bearer $DEEPSEEK_API_KEY" | python3 -c "import json,sys;print(json.load(sys.stdin)['balance_infos'][0]['total_balance'])"; }
attempts() { local f=($L/$1.job.[0-9].json(N)); echo ${#f}; }
final() {   # prints a reason when the prompt needs no more attempts
  local n=$(attempts $1); [ $n = 0 ] && return 1
  python3 - "$L/$1.job.$n.json" "$1" "$n" <<'PY'
import json,sys
j=json.load(open(sys.argv[1])); t=sys.argv[2]; n=int(sys.argv[3])
if j.get('html'): print(f"page:{j['status']}"); sys.exit(0)
if j.get('status')=='needs_evidence' and t[0] in 'tx': print('trap refused: '+(j.get('message') or '')[:40]); sys.exit(0)
if n>=3: print(f"no page after 3: {j.get('status')}"); sys.exit(0)
sys.exit(1)
PY
}
for round in 1 2 3; do
  k=0
  for t in "$@"; do
    k=$((k+1))
    r=$(final $t) && { [ $round = 1 ] && echo "$t final: $r"; continue; }
    [ $(attempts $t) -ge $round ] && continue
    sleep 20; b=$(bal)
    python3 -c "import sys;sys.exit(0 if $CAP-($START-$b) >= $MIN else 1)" || { echo "round $round: less than $MIN left under the cap at balance $b, stop"; echo "final balance $b"; exit 0; }
    n=$(( $(attempts $t) + 1 )); echo "$t attempt $n (balance $b)"
    rm -f $L/$t.lesson.json
    EVAL_DATA=results/v2 HISTFIG_SERVER=http://127.0.0.1:8765 python3 eval/generate.py --only $t --force
    cp $L/$t.job.json $L/$t.job.$n.json
    r=$(final $t) && echo "$t final: $r"
    if [ $round = 1 ] && [ $k = 3 ] && [ -n "$PAUSE_CHECK" ]; then
      bad=0; for u in "${@[1,3]}"; do python3 -c "import json,sys;sys.exit(0 if json.load(open('$L/$u.job.1.json')).get('html') else 1)" || bad=$((bad+1)); done
      [ $bad -ge 2 ] && { echo "PAUSE: $bad of the first 3 prompts failed on attempt 1"; echo "final balance $(bal)"; exit 0; }
    fi
  done
done
echo "final balance $(bal)"
