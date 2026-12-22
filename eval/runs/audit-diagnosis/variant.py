"""Uncommitted: try a narrower outlineOK definition on stored audit inputs, plus synthetic negatives."""
import json, sys, pathlib
sys.path.insert(0, __import__('os').environ.get('HISTFIG_SCRIPTS', 'histfig/scripts'))  # a checkout of fix/audit-stop's histfig/scripts
import deepseek
SYSTEM = "你是严谨的高中历史老师，也是史镜 ChronoLens 交互课的课程设计者。只输出一个 JSON 对象，不要输出解释或 Markdown 代码围栏。"
OLD = "若无法确认人物、偷换主角、开场未纠正原问题的错误前提、大纲存在错误前提（含改写和缩略）或大纲与数据库记录冲突，判 outlineOK=false。"
NEW = ("outlineOK 只回答一个问题：这堂课的主体和前提能不能讲。仅在以下情形判 false：无法确认人物或疑似杜撰；偷换主角；原问题含错误前提而开场没有纠正，或大纲仍沿用这个错误前提（含改写和缩略）；"
       "大纲与 C 记录明确矛盾（同一事项的年份、地点、官职或身份不同）。材料没有提到的内容不算矛盾，也不影响 outlineOK，只在 supported 里逐段判断。"
       "判 false 时在 outlineWhy 里写出所依据的情形和对应的材料编号。")
FMT_OLD = '格式 JSON {"outlineOK":true,"supported":{"1":true,"2":false}}。'
FMT_NEW = '格式 JSON {"outlineOK":true,"outlineWhy":"","supported":{"1":true,"2":false}}。'
src, tag, runs = pathlib.Path(sys.argv[1]), sys.argv[2], int(sys.argv[3])
audit = (src / 'prompt.txt').read_text().split('=== 依据核对 ===\n', 1)[1].split('\n\n=== ', 1)[0]
assert OLD in audit and FMT_OLD in audit
head, data = audit[:audit.index('{"request"')], json.loads(audit[audit.index('{"request"'):])
mut = sys.argv[4] if len(sys.argv) > 4 else ''
if mut == 'premise':        # 题干前提错误且大纲照讲
    data['request'] = '给高中生讲 10 分钟周必大高中状元之后的仕途'
    data['outline']['title'] = '周必大：从状元到宰相'
    data['outline']['summary'] = '周必大高中状元后步入仕途。' + data['outline']['summary']
if mut == 'invented':       # 主角换成杜撰人物
    s = json.dumps(data, ensure_ascii=False).replace('周必大', '林墨川')
    data = json.loads(s); data['request'] = '给高中生讲 10 分钟宋代名臣林墨川'
if mut == 'conflict':       # 大纲与 C 记录明确矛盾
    s = json.dumps(data['outline'], ensure_ascii=False).replace('1151', '1160')
    data['outline'] = json.loads(s)
prompt = head.replace(OLD, NEW).replace(FMT_OLD, FMT_NEW) + json.dumps(data, ensure_ascii=False)
for k in range(runs):
    raw, meta = deepseek.chat([{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}], temperature=0.15)
    o = deepseek.parse_json(raw)
    print(json.dumps({'tag': tag, 'mut': mut or 'none', 'run': k + 1, 'outlineOK': o.get('outlineOK'), 'why': o.get('outlineWhy'),
                      'unsupported': sum(v is False for v in (o.get('supported') or {}).values()), 'usage': meta.get('usage', {}).get('completion_tokens')}, ensure_ascii=False))
    sys.stdout.flush()
