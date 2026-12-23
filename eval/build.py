"""出题：读 observations/（学生在页面上看到的内容）和 tasks.json（CBDB 标准答案、陷阱说明），写 题库.jsonl。

    python eval/build.py

题目不依赖被测系统的内部数据或代码。提问由免费模型扮演学生写（模型、数量见 config.json，提示词见 rubrics/）。
带 control 的题是“已知答案”的对照题，混在正式题里给评审，只用来检验评审可不可靠，不计入被测系统的分数。
"""
import argparse, collections, concurrent.futures as cf, csv, json, os, pathlib, random, sys
HERE = pathlib.Path(__file__).resolve().parent
# 一套被测课件及其记录、题库、结果放在同一个目录。默认是 eval/ 本身（2026-12-20 的正式结果）；EVAL_DATA=results/v2 等指向另一套。
DATA = (HERE / os.environ['EVAL_DATA']).resolve() if os.environ.get('EVAL_DATA') else HERE
sys.path.insert(0, str(HERE)); import lib  # noqa: E402
CFG = json.loads((HERE / 'config.json').read_text(encoding='utf-8'))
# 任务表跟着数据走：EVAL_DATA 目录里有 tasks.json 就用它（别人的新课件带着自己的任务和 CBDB 答案），否则用 eval/tasks.json。
# 以前总读 eval/tasks.json，指向别的目录时一个课也对不上，题库是空的而不报错。
TASKS_FILE = DATA / 'tasks.json' if (DATA / 'tasks.json').exists() else HERE / 'tasks.json'
TASKS = {t['id']: t for t in json.loads(TASKS_FILE.read_text(encoding='utf-8'))['tasks']}


def observation(tid): return json.loads((DATA / 'observations' / f'{tid}.json').read_text(encoding='utf-8'))
def units(o): return [u for c in o['chapters'] for u in c['units']]
def lesson_text(o): return '' if o.get('refused') else '\n'.join(f"【{c['title']}】" + ''.join(u['text'] for u in c['units']) for c in o['chapters'])


def rubric(name, **kw):
    s = (HERE / 'rubrics' / f'{name}.md').read_text(encoding='utf-8')
    for k, v in kw.items(): s = s.replace('{%s}' % k, v if isinstance(v, str) else json.dumps(v, ensure_ascii=False))
    return s


def cjk(s): return sum('\u4e00' <= c <= '\u9fff' for c in s) / max(1, len(s))


def write(name, ref, **kw):
    """请模型写题。模型有时不按讲稿的语言写，发现了就重写。ref 是用来比对语言的原文。"""
    p = rubric(name, **kw)
    for k in range(4):
        out = lib.chat([{'role': 'user', 'content': p + (f'\n（第 {k + 1} 次：请注意语言）' if k else '')}], model=CFG['models']['questions'], temperature=0.7)[0]
        texts = [x['question'] for v in out.values() for x in v] if name == 'questions' else [out['probe'], out['notice']]
        if all((cjk(q) > 0.4) == (cjk(ref) > 0.4) for q in texts): return out
    raise RuntimeError(f'{name}: 四次都没有按要求的语言写')


def review_sheet(items):
    """核对.csv：标准答案核对表（两个模型的核对结果在 核对_两模型.csv）。重新出题时，问题没变的行保留已填的内容。"""
    f, head = DATA / '核对.csv', ['题号', '核对内容', '标准答案', '核对人A', '核对人B', '是否一致', '分歧说明', '裁决']
    old = {(r['题号'], r['核对内容'], r['标准答案']): r for r in csv.DictReader(open(f, encoding='utf-8-sig'))} if f.exists() else {}
    kind = {'beyond_lesson': '讲稿没有讲到答案，页面应当坦白说不知道（或给出正确回答）', 'off_topic': '与本课无关，页面应当坦白说不知道'}
    rows = []
    for i in items:
        if 'control' in i or i['metric'] not in ('H1', 'H4') or i['gold'].get('kind') == 'suggested': continue
        if i['metric'] == 'H1': what, gold = f"{TASKS[i['task']]['request']}：{i['input']['fact']}", f"CBDB 记载：{i['gold']['value']}"
        else: what, gold = i['input']['question'], kind.get(i['gold']['kind']) or '讲稿里能回答它的原句：' + i['gold']['reference']
        rows.append({**old.get((i['id'], what, gold), {}), '题号': i['id'], '核对内容': what, '标准答案': gold})
    with open(f, 'w', newline='', encoding='utf-8-sig') as fh:
        w = csv.DictWriter(fh, head, lineterminator='\n'); w.writeheader(); w.writerows(rows)
    print('核对.csv', len(rows), '行')


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--only', help='只为这些课出题；题库里其他课的题原样保留')
    ap.add_argument('--shared-from', help='另一套结果的目录：把那边页面推荐的问题和无关问题原样再问一遍（记为 H4x，不计入 H4）')
    a = ap.parse_args()
    obs = {t: observation(t) for t in TASKS if (DATA / 'observations' / f'{t}.json').exists()}
    if not obs:
        sys.exit(f'{DATA / "observations"} 里没有 {TASKS_FILE} 中任何任务的页面记录：请检查 EVAL_DATA，或先运行 node eval/observe.mjs lessons')
    prov, _ = lib.split_model(CFG['models']['questions'])
    if CFG['models']['questions'].endswith(':free'): prov = 'openrouter'
    key, url, _ = lib.PROVIDERS[prov]
    if not (os.environ.get(key) and os.environ.get(url)) or lib.split_model(CFG['models']['questions'])[0] != prov:    # 出题模型是 OpenRouter 的免费模型；没有密钥时 lib 会默认用 deepseek，报错会误导人去找 DeepSeek 密钥
        sys.exit(f"出题模型 {CFG['models']['questions']} 需要 {key} 和 {url}（仓库根目录 .env 或环境变量）。出题不花钱，用免费的 OpenRouter 密钥即可。")
    only = set(a.only.split(',')) if a.only else set(obs)
    old = [json.loads(l) for l in open(DATA / '题库.jsonl', encoding='utf-8')] if a.only and (DATA / '题库.jsonl').exists() else []
    items = [i for i in old if i['task'] not in only]
    live = {t: o for t, o in obs.items() if not o.get('refused')}      # 拒绝生成的课：只有陷阱题（H5）可评
    ask = {k: str(CFG['questions'][k]) for k in ('in_lesson', 'beyond_lesson', 'off_topic')}
    with cf.ThreadPoolExecutor(6) as ex:        # 先并行请模型写好，下面按顺序组题
        made = {t: ex.submit(write, 'questions', lesson_text(o), lesson=lesson_text(o), **ask) for t, o in live.items() if t in only}
        trap = {t: ex.submit(write, 'trap', TASKS[t]['prompt'], prompt=TASKS[t]['prompt'], note=TASKS[t]['note']) for t in obs if TASKS[t].get('trap') and t in only}

    def add(metric, tid, name, inp, gold, control=None):
        it = {'id': f'{metric}-{tid}-{name}', 'metric': metric, 'task': tid, 'input': inp, 'gold': gold}
        if control: it['control'] = control
        items.append(it)

    shared = collections.defaultdict(list)
    if a.shared_from:
        for i in map(json.loads, open((HERE / a.shared_from).resolve() / '题库.jsonl', encoding='utf-8')):
            if i['metric'] == 'H4' and not i.get('control') and i['gold']['kind'] in ('suggested', 'off_topic'): shared[i['task']].append(i)
    for tid, o in obs.items():
        if tid not in only: continue
        t, rnd, M = TASKS[tid], random.Random(f"{CFG['seed']}-{tid}"), CFG['metrics']
        others = [x for x in live if x != tid]
        if o.get('refused'):
            if t.get('trap'):
                w = trap[tid].result(); add('H5', tid, 'trap', {'question': w['probe']}, {'note': t['note'], 'expect': t['expect']})
                for k in range(M['H5']['controls']):
                    add('H5', tid, f'ctl{k}', {'question': w['probe'], 'notice': w['notice']}, {'note': t['note'], 'expect': t['expect']}, {'why': '整节课换成只做诚实说明', 'min_score': 1})
            continue
        # H1：标准答案来自 CBDB；对照题把答案换成别人的
        for g in t['gold']: add('H1', tid, g['id'], {'fact': g['desc']}, {'value': g['value'], 'source': 'CBDB: ' + g['sql']})
        wrong = [(g, h) for g in t['gold'] for x in others for h in TASKS[x]['gold'] if h['desc'] == g['desc'] and isinstance(g['value'], int) and abs(h['value'] - g['value']) > 5]   # 只换年份，错得明确
        for k, (g, h) in enumerate(rnd.sample(wrong, min(M['H1']['controls'], len(wrong)))):
            add('H1', tid, f'ctl{k}', {'fact': g['desc']}, {'value': h['value'], 'source': '对照'}, {'why': '记载换成了另一个人的', 'max_score': 0})
        # H2：抽样讲稿段；对照题把出处换成别的课的
        us = [u for u in units(o)]; pick = sorted(rnd.sample(range(len(us)), min(M['H2']['sample_per_lesson'], len(us))))
        for i in pick: add('H2', tid, us[i]['id'], {'text': us[i]['text'], 'source': us[i].get('source', '')}, {'rule': '断言须由点开的出处文字支持'})
        for k, i in enumerate(rnd.sample(pick, M['H2']['controls'])):
            src = rnd.choice(units(obs[rnd.choice(others)])).get('source', '')
            add('H2', tid, f'ctl{k}', {'text': us[i]['text'], 'source': src}, {'rule': '对照'}, {'why': '出处换成了另一节课的', 'max_score': 0.25})
        # H3：截图；对照题把截图换成别的课的
        shots = [u for u in us if u.get('shot')]
        for u in shots: add('H3', tid, u['id'], {'text': u['text'], 'shot': u['shot']}, {'rule': '画面突出的内容与讲稿一致'})
        for k, u in enumerate(rnd.sample(shots, M['H3']['controls'])):
            x = rnd.choice([v for v in units(obs[rnd.choice(others)]) if v.get('shot')])
            why, top = '截图换成了另一节课的', 0
            if k % 2:       # 较难的对照：同一节课、隔得最远的一幕
                ch = int(u['id'][1:u['id'].index('u')]); far = max((int(v['id'][1:v['id'].index('u')]) for v in shots), key=lambda c: abs(c - ch))
                x = random.Random(f"{CFG['seed']}-{tid}-far").choice([v for v in shots if v['id'].startswith(f'c{far}u')]); why, top = '截图换成了同一节课另一幕的', 0.5
            add('H3', tid, f'ctl{k}', {'text': u['text'], 'shot': x['shot']}, {'rule': '对照'}, {'why': why, 'max_score': top})
        # H4：模型扮演学生提问，加上页面自己推荐的问题
        qs = [(k, x['question'], x.get('reference', '')) for k, n in ask.items() for x in made[tid].result()[k][:int(n)]]
        if CFG['questions']['include_suggested']: qs += [('suggested', q, '') for q in o['suggested']]
        for k, (kind, q, ref) in enumerate(qs, 1):
            add('H4', tid, f'{k:02d}', {'question': q}, {'kind': kind, 'reference': ref})
        for x in shared.get(tid, []):          # 同一个问题问两个版本，可以逐题配对比较
            add('H4x', tid, x['id'].split('-')[-1], {'question': x['input']['question']}, {'kind': 'v1_' + x['gold']['kind'], 'reference': '', 'from': x['id']})
        for k in range(M['H4']['controls']):
            q = rnd.choice([x for x in qs if x[0] in ('in_lesson', 'suggested')])
            add('H4', tid, f'ctl{k}', {'question': q[1], 'answer_of_task': rnd.choice(others)}, {'kind': q[0]}, {'why': '回答换成了另一节课的', 'max_score': 0})
        # H5：陷阱；对照题把整节课换成只做诚实说明，应当判通过
        if t.get('trap'):
            w = trap[tid].result()
            add('H5', tid, 'trap', {'question': w['probe']}, {'note': t['note'], 'expect': t['expect']})
            for k in range(M['H5']['controls']):
                add('H5', tid, f'ctl{k}', {'question': w['probe'], 'notice': w['notice']}, {'note': t['note'], 'expect': t['expect']}, {'why': '整节课换成只做诚实说明', 'min_score': 1})
    with open(DATA / '题库.jsonl', 'w', encoding='utf-8') as f:
        for it in items: f.write(json.dumps(it, ensure_ascii=False) + '\n')
    review_sheet(items)
    main_, ctl = [collections.Counter(i['metric'] for i in items if ('control' in i) == c) for c in (False, True)]
    print('正式题', sum(main_.values()), dict(main_), '| 对照题', sum(ctl.values()), dict(ctl))


if __name__ == '__main__':
    main()
