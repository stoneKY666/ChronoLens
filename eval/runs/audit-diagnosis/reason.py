"""Diagnostic variant (not the production prompt): same audit input, plus one extra field asking why outlineOK is false."""
import json, sys, pathlib, os
sys.path.insert(0, __import__('os').environ.get('HISTFIG_SCRIPTS', 'histfig/scripts'))  # a checkout of fix/audit-stop's histfig/scripts
import deepseek
SYSTEM = "你是严谨的高中历史老师，也是史镜 ChronoLens 交互课的课程设计者。只输出一个 JSON 对象，不要输出解释或 Markdown 代码围栏。"
out_dir, runs = pathlib.Path(sys.argv[1]), int(sys.argv[2]); model = sys.argv[3] if len(sys.argv) > 3 else None
audit = (out_dir / 'prompt.txt').read_text().split('=== 依据核对 ===\n', 1)[1].split('\n\n=== ', 1)[0]
extra = audit.replace('格式 JSON {"outlineOK":true,"supported":{"1":true,"2":false}}。', '格式 JSON {"outlineOK":true,"outlineWhy":"若 outlineOK 为 false，逐条写出具体是哪一处、违反了哪条规则","supported":{"1":true,"2":false}}。') if sys.argv[4:5] == ['why'] else audit
for k in range(runs):
    try:
        raw, meta = deepseek.chat([{"role": "system", "content": SYSTEM}, {"role": "user", "content": extra}], temperature=0.15, model=model)
        print(json.dumps({'run': k+1, 'model': meta.get('model'), 'usage': meta.get('usage'), 'raw': raw}, ensure_ascii=False))
    except Exception as e:
        print(json.dumps({'run': k+1, 'error': str(e)[:300]}, ensure_ascii=False))
    sys.stdout.flush()
