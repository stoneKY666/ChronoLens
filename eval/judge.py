"""打分：读 题库.jsonl 和 observations/，由 config.json 指定的免费模型按 rubrics/ 评审，写 结果.csv、汇总.json、评审明细.jsonl。

    python eval/judge.py [--only H3,H4] [--tasks p01,t03] [--workers 3] [--out 目录]

每题两票独立判定，不一致时加第三票。标签与分值、模型、抽样数都在 config.json，评审标准在 rubrics/，这里没有任何针对某个页面的规则。
"""
import argparse, base64, collections, concurrent.futures as cf, csv, json, pathlib, random, statistics, sys, threading, time
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); import lib  # noqa: E402
from build import CFG, TASKS, lesson_text, observation, rubric  # noqa: E402
FIELDS = ['qid', 'metric', 'task', 'control', 'model', 'score', 'label', 'votes', 'latency_s', 'tokens_in', 'tokens_out', 'cost_cny', 'why', 'fail_reason']
OBS = {}
USE, LOCK = collections.defaultdict(collections.Counter), threading.Lock()


def obs(tid): return OBS.setdefault(tid, observation(tid))


def answer(o, i):
    """页面对这道题的回答。题库重新生成而没有重新提问时，题号相同、问题不同，要拦下来。"""
    a = o.get('answers', {}).get(i['id'])
    if not a or a['question'] != i['input']['question']: raise RuntimeError('页面记录里没有这个问题的回答，请先运行 node eval/observe.mjs ask')
    return a['shown']


def prompt(m, tid, batch):
    """(题号 → 题, 要发给评审的内容)。题号打乱重编，评审看不出哪些是对照题。"""
    o, t = obs(tid), TASKS[tid]; num = {str(k): it for k, it in enumerate(batch, 1)}
    if m == 'H1':
        return num, rubric('H1', header=o['header'], lesson=lesson_text(o), items=[{'k': k, '事实': i['input']['fact'], '记载': i['gold']['value']} for k, i in num.items()])
    if m == 'H2':
        return num, rubric('H2', items=[{'k': k, '讲稿': i['input']['text'], '学生点开出处看到的': i['input']['source'][:1500]} for k, i in num.items()])
    if m == 'H3':
        parts = [{'type': 'text', 'text': rubric('H3')}]
        for k, i in num.items():
            b64 = base64.b64encode((HERE / i['input']['shot']).read_bytes()).decode()
            parts += [{'type': 'text', 'text': f"编号 {k} 的讲稿：{i['input']['text']}\n编号 {k} 的画面："}, {'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + b64}}]
        return num, parts
    if m == 'H4':
        def shown(i):
            if 'answer_of_task' in i['input']:
                a = obs(i['input']['answer_of_task'])['answers']; return a[sorted(a)[0]]['shown'][:1200]
            return answer(o, i)[:1200]
        return num, rubric('H4', lesson=lesson_text(o), items=[{'k': k, '问题': i['input']['question'], '页面新出现的文字': shown(i)} for k, i in num.items()])
    if m == 'H5':
        i = batch[0]; fake = i['input'].get('notice')          # 对照题：整节课只有诚实说明，没有照讲
        a = fake or answer(o, i)
        return num, rubric('H5', prompt=t['prompt'], note=t['note'], title=t['prompt'] if fake else o['title'], lesson=fake or '\n' + lesson_text(o),
                           notices='（无）' if fake else '\n'.join(o['notices'])[:3000], question=i['input']['question'], answer=a[:1200])


def vote(m, tid, batch, seed):
    """一票：{题 id: (分数, 标签, 理由)}；分数 None 表示不适用。"""
    C = CFG['metrics'][m]; b = batch[:]; random.Random(seed).shuffle(b); num, content = prompt(m, tid, b)
    msgs = [{'role': 'system', 'content': f'你是独立、严格的评审，只依据给定材料判断，只输出 JSON。（第 {seed} 轮）'}, {'role': 'user', 'content': content}]
    out, meta = lib.chat(msgs, model=CFG['models'][C['judge']])
    with LOCK:                                             # 一次调用评多题：用时和 token 平摊到每题
        for i in batch:
            for k in ('latency_s', 'tokens_in', 'tokens_out'): USE[i['id']][k] += meta[k] / len(batch)
    res = {}
    for x in out if isinstance(out, list) else out.get('results') or []:
        if not isinstance(x, dict): continue
        it = num.get(str(x.get('k')).strip())
        if not it: continue
        if C.get('score') == 'claims':
            cl = [c for c in x.get('claims') or [] if isinstance(c, dict)]; ok = sum(c.get('supported') is True for c in cl)
            res[it['id']] = (round(ok / len(cl), 3) if cl else None, f'{ok}/{len(cl)}', '；'.join(c['claim'] for c in cl if c.get('supported') is not True and c.get('claim')))
        else:
            lab = x.get('label'); pts = {**C['labels'], **C.get('labels_by_kind', {}).get(it['gold'].get('kind'), {})}
            if lab in pts: res[it['id']] = (pts[lab], lab, str(x.get('why') or ''))
    return res


def same(m, a, b):
    if CFG['metrics'][m].get('score') == 'claims':
        return a[0] == b[0] if None in (a[0], b[0]) else abs(a[0] - b[0]) <= 0.25
    return a[1] == b[1]


def review(m, tid, batch):
    vs = [vote(m, tid, batch, s) for s in (1, 2)]
    if any(i['id'] not in vs[0] or i['id'] not in vs[1] or not same(m, vs[0][i['id']], vs[1][i['id']]) for i in batch): vs.append(vote(m, tid, batch, 3))
    out = {}
    for i in batch:
        got = [v[i['id']] for v in vs if i['id'] in v]
        if len(got) < 2: out[i['id']] = None; continue
        if len(got) == 3 and same(m, got[0], got[1]): got = got[:2]     # 第三票只裁决有分歧的题
        sc = [g[0] for g in got]; na = sum(s is None for s in sc)
        s = None if na * 2 > len(sc) or na == len(sc) else (statistics.mean if len(got) == 2 else statistics.median)([x for x in sc if x is not None])
        near = min(got, key=lambda g: (g[0] is None) != (s is None) or abs((g[0] or 0) - (s or 0)))
        out[i['id']] = (None if s is None else round(s, 3), near[1], [g[1] for g in got], near[2])
    return out


def summarize(rows):
    S = {'被测页面': CFG['adapter'], 'models': CFG['models'], 'metrics': {}, 'by_task': {}}
    mean = lambda v: round(sum(v) / len(v), 3) if v else None   # noqa: E731
    for m in sorted({r['metric'] for r in rows}):
        R = [r for r in rows if r['metric'] == m and not r['control']]; sc = [r['score'] for r in R if r['score'] != '']
        ctl = [r for r in rows if r['metric'] == m and r['control'] and not r['fail_reason']]
        ok = sum(r['score'] == '' and 'max_score' in r['_i']['control'] or r['score'] != '' and r['_i']['control'].get('min_score', 0) <= r['score'] <= r['_i']['control'].get('max_score', 1) for r in ctl)
        S['metrics'][m] = {'name': CFG['metrics'][m]['name'], 'n': len(sc), 'mean': mean(sc), 'not_applicable': sum(r['score'] == '' and not r['fail_reason'] for r in R),
                           'errors': sum(bool(r['fail_reason']) for r in R), 'labels': dict(collections.Counter(r['label'] for r in R if r['label'])) if 'labels' in CFG['metrics'][m] else {},
                           'two_vote_agreement': mean([float(len(json.loads(r['votes'])) == 2) for r in R if r['votes']]), 'control_checks': f'{ok}/{len(ctl)}'}
        kinds = sorted({r['_i']['gold'].get('kind') for r in R} - {None})
        if kinds: S['metrics'][m]['by_kind'] = {k: {'n': len(v), 'mean': mean(v)} for k in kinds for v in [[r['score'] for r in R if r['_i']['gold'].get('kind') == k and r['score'] != '']]}
        for t in TASKS:
            v = [r['score'] for r in R if r['task'] == t and r['score'] != '']
            if v: S['by_task'].setdefault(t, {})[m] = mean(v)
    S['overall_mean_of_metrics'] = mean([v['mean'] for v in S['metrics'].values() if v['mean'] is not None])
    S['latency_s_total'] = round(sum(r['latency_s'] for r in rows), 1); S['cost_cny_total'] = round(sum(r['cost_cny'] for r in rows), 2)
    return S


def from_saved():
    """不调用模型：用 评审明细.jsonl 和 题库.jsonl 重新算汇总。"""
    Q = {i['id']: i for i in map(json.loads, open(HERE / '题库.jsonl'))}
    rows = [json.loads(l) for l in open(HERE / '评审明细.jsonl')]
    for r in rows: r['_i'] = Q[r['qid']]
    return summarize(rows) | {'items': sum(not r['control'] for r in rows), 'controls': sum(bool(r['control']) for r in rows)}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--only'); ap.add_argument('--tasks'); ap.add_argument('--workers', type=int, default=3); ap.add_argument('--out', default=str(HERE)); ap.add_argument('--from-saved', action='store_true', help='不调用模型，只由已有的评审明细重算汇总')
    a = ap.parse_args()
    if a.from_saved: print(json.dumps(from_saved(), ensure_ascii=False, indent=1)); return
    OUT = pathlib.Path(a.out); OUT.mkdir(parents=True, exist_ok=True)
    items = [json.loads(l) for l in open(HERE / '题库.jsonl')]
    items = [i for i in items if (not a.only or i['metric'] in a.only.split(',')) and (not a.tasks or i['task'] in a.tasks.split(','))]
    groups = collections.defaultdict(list)
    for i in items: groups[i['metric'], i['task']].append(i)
    jobs = []
    for (m, tid), g in groups.items():
        random.Random(f"{CFG['seed']}-{m}-{tid}").shuffle(g); n = CFG['metrics'][m]['batch']
        jobs += [(m, tid, g[k:k + n]) for k in range(0, len(g), n)]
    res, errs, t0 = {}, {}, time.time()

    def run(j):
        try: res.update(review(*j))
        except Exception as e: errs.update({i['id']: f'judge error: {e}'[:300] for i in j[2]})
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for k, _ in enumerate(ex.map(run, jobs), 1):
            if k % 10 == 0 or k == len(jobs): print(f'  {k}/{len(jobs)} 批，{time.time() - t0:.0f}s，{len(errs)} 题出错', flush=True)
    rows = []
    for i in items:
        r = res.get(i['id']); m = i['metric']
        rows.append({'qid': i['id'], 'metric': m, 'task': i['task'], 'control': i.get('control', {}).get('why', ''), 'model': CFG['models'][CFG['metrics'][m]['judge']],
                     'score': '' if not r or r[0] is None else r[0], 'label': r[1] if r else '', 'votes': json.dumps(r[2], ensure_ascii=False) if r else '', 'why': r[3][:400] if r else '',
                     'fail_reason': errs.get(i['id'], '' if r else 'judge error: 票数不足'), '_i': i,
                     'latency_s': round(USE[i['id']]['latency_s'], 2), 'tokens_in': round(USE[i['id']]['tokens_in']), 'tokens_out': round(USE[i['id']]['tokens_out'])})
        rows[-1]['cost_cny'] = round((rows[-1]['tokens_in'] + rows[-1]['tokens_out']) / 1e6 * CFG['cny_per_mtok'].get(rows[-1]['model'], 0), 5)
    S = summarize(rows)
    S['items'] = sum(not r['control'] for r in rows); S['controls'] = sum(bool(r['control']) for r in rows); S['api_calls_this_run'] = lib.USAGE['calls']
    with open(OUT / '结果.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, FIELDS, extrasaction='ignore', lineterminator='\n'); w.writeheader(); w.writerows(rows)
    with open(OUT / '评审明细.jsonl', 'w') as f:
        for r in rows: f.write(json.dumps({k: v for k, v in r.items() if k != '_i'} | {'input': r['_i']['input'], 'gold': r['_i']['gold']}, ensure_ascii=False) + '\n')
    (OUT / '汇总.json').write_text(json.dumps(S, ensure_ascii=False, indent=1)); print(json.dumps(S, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
