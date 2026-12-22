#!/bin/zsh
# Part B (Aster approved spending until the balance runs out): one V2 attempt each, 2 jobs at a time (the server runs 2 workers).
# A lesson starts only while the balance shows >= 1.00 per lesson in flight. A 402 stops everything (attempt not counted).
L=eval/results/v2/lessons
bal() { curl -s "${DEEPSEEK_BASE_URL%/}/user/balance" -H "Authorization: Bearer $DEEPSEEK_API_KEY" | python3 -c "import json,sys;print(json.load(sys.stdin)['balance_infos'][0]['total_balance'])"; }
one() {
  EVAL_DATA=results/v2 HISTFIG_SERVER=http://127.0.0.1:8765 python3 eval/generate.py --only $1 --force > eval/runs/gen-b-$1.log 2>&1
  cp $L/$1.job.json $L/$1.job.1.json
  python3 - $1 <<'PY'
import json,sys
t=sys.argv[1]; j=json.load(open(f'eval/results/v2/lessons/{t}.job.json'))
msg=str(j.get('error') or j.get('message') or '')
print(t, j.get('status'), 'page' if j.get('html') else 'no page', msg[:120], flush=True)
if '402' in msg or 'Insufficient Balance' in msg: open('eval/runs/gen-v2-b.402','w').write(t)
PY
  [ -f $L/$1.job.json ] && python3 -c "import json,sys;sys.exit(0 if json.load(open('$L/$1.job.json')).get('html') else 1)" && \
    EVAL_DATA=results/v2 HISTFIG_SERVER=http://127.0.0.1:8765 node eval/observe.mjs lessons --only $1 >> eval/runs/observe-v2-b.log 2>&1
}
for t in "$@"; do
  while [ $(jobs -r | wc -l) -ge 2 ]; do sleep 10; done
  [ -f eval/runs/gen-v2-b.402 ] && { echo "STOP: 402 on $(cat eval/runs/gen-v2-b.402)"; break; }
  sleep 15; b=$(bal); n=$(( $(jobs -r | wc -l) + 1 ))
  python3 -c "import sys;sys.exit(0 if $b >= 1.00*$n else 1)" || { echo "STOP: balance $b < ¥1.00 x $n in flight, before $t"; break; }
  echo "$t start (balance $b, in flight $n) $(date +%H:%M:%S)"
  rm -f $L/$t.lesson.json; one $t &
done
wait; echo "final balance $(bal)"
