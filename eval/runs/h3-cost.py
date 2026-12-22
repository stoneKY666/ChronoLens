import json, sys
# Estimated DeepSeek cost of the V2 H3 run so far, from the saved answers (config cny_per_mtok for deepseek-flash).
rate = json.load(open('eval/config.json'))['cny_per_mtok']['deepseek:deepseek-flash']
t = [r for r in map(json.loads, open('eval/judge_answers.jsonl'))
     if r.get('run') == 'results/v2' and r['metric'] == 'H3' and 'deepseek' in r['model'] and not r.get('cache_hit')]
tok = sum((r.get('tokens_in') or 0) + (r.get('tokens_out') or 0) for r in t)
print(len(t), tok, round(tok * rate / 1e6, 3))
