#!/bin/zsh
# V1 x04 under the same rule: up to 3 attempts, stop at the first page; keep every job file.
cd "$(dirname $0)/../.."; L=eval/results/v1/lessons
for n in 2 3; do
  python3 -c "import json,sys;sys.exit(0 if json.load(open('$L/x04.job.json')).get('html') else 1)" && break
  EVAL_DATA=results/v1 HISTFIG_SERVER=https://47.101.176.229 python3 eval/generate.py --only x04 --force
  cp $L/x04.job.json $L/x04.job.$n.json
done
