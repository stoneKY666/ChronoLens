"""Uncommitted wrapper: replay only the final audit call of a stored V2 lesson and log the raw reply."""
import json, sys, time, pathlib
sys.path.insert(0, __import__('os').environ.get('HISTFIG_SCRIPTS', 'histfig/scripts'))  # a checkout of fix/audit-stop's histfig/scripts
import deepseek, grounding
SYSTEM = "你是严谨的高中历史老师，也是史镜 ChronoLens 交互课的课程设计者。只输出一个 JSON 对象，不要输出解释或 Markdown 代码围栏。"
out_dir, tag, runs = pathlib.Path(sys.argv[1]), sys.argv[2], int(sys.argv[3])
txt = (out_dir / 'prompt.txt').read_text()
audit = txt.split('=== 依据核对 ===\n', 1)[1].split('\n\n=== ', 1)[0]
n = len(json.loads(audit[audit.index('{"request"'):])['rows'])
for k in range(runs):
    t = time.time()
    try:
        raw, meta = deepseek.chat([{"role": "system", "content": SYSTEM}, {"role": "user", "content": audit}], temperature=0.15)
        obj = deepseek.parse_json(raw)
        try: grounding.check_audit(obj, n); ok = 'valid'
        except Exception as e: ok = 'invalid: ' + str(e)
        rec = {'tag': tag, 'run': k + 1, 'model': meta.get('model'), 'outlineOK': obj.get('outlineOK'),
               'unsupported': [i for i, v in (obj.get('supported') or {}).items() if v is False], 'n_rows': n, 'check': ok,
               'usage': meta.get('usage'), 'sec': round(time.time() - t, 1), 'raw': raw}
    except Exception as e:
        rec = {'tag': tag, 'run': k + 1, 'error': str(e)[:300]}
    print(json.dumps(rec, ensure_ascii=False)); sys.stdout.flush()
