"""打分：读 题库.jsonl 和 observations/，由 config.json 指定的免费模型按 rubrics/ 评审，写 结果.csv、汇总.json、评审明细.jsonl。

    python eval/judge.py [--only H3,H4] [--tasks p01,t03] [--workers 3] [--out 目录]
    python eval/judge.py --model 另一个模型 --items 题号表.txt --out runs/xxx     # 换评审模型重评一部分题
    python eval/judge.py --offline                                              # 不调用模型，按 judge_answers.jsonl 里的原始答复重算

每题两票独立判定，不一致时加第三票。标签与分值、模型、抽样数都在 config.json，评审标准在 rubrics/，这里没有任何针对某个页面的规则。
每次调用评审的原始答复、实际用时和 token 追加写入 judge_answers.jsonl（入库，不含密钥）；再次运行时同一批题直接复用，不再调用模型。
"""
import argparse, base64, collections, concurrent.futures as cf, csv, hashlib, json, os, pathlib, random, statistics, sys, threading, time
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); import lib  # noqa: E402
from build import CFG, DATA, TASKS, lesson_text, observation, rubric  # noqa: E402
RUN = '.' if DATA == HERE else os.path.relpath(DATA, HERE)     # 数据目录可以在 eval/ 之外（以前用 relative_to，会直接报错）
FIELDS = ['qid', 'metric', 'task', 'control', 'model', 'score', 'label', 'votes', 'latency_s', 'tokens_in', 'tokens_out', 'cost_cny', 'why', 'fail_reason']
OBS = {}
USE, LOCK = collections.defaultdict(collections.Counter), threading.Lock()
ANS, ANS_FILE, OFFLINE, CALLS = {}, HERE / 'judge_answers.jsonl', False, collections.Counter()
MODEL = {}                                                   # 指标 → 本次改用的评审模型（--model）


def judge_model(m): return MODEL.get(m) or CFG['models'][CFG['metrics'][m]['judge']]


def load_answers(path):
    global ANS_FILE
    ANS_FILE = pathlib.Path(path)
    if ANS_FILE.exists():
        for line in open(ANS_FILE):
            r = json.loads(line); ANS[r.get('run', '.'), r['model'], r['metric'], r['task'], r['round'], tuple(r['ids'])] = r


def text_sha(content):
    """提示词文字的指纹（图片不计入），用来发现评审标准改过之后又复用了旧答复。"""
    parts = content if isinstance(content, list) else [{'type': 'text', 'text': content}]
    return hashlib.sha256(''.join(p.get('text', '') for p in parts).encode()).hexdigest()[:16]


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
            b64 = base64.b64encode((DATA / i['input']['shot']).read_bytes()).decode()
            parts += [{'type': 'text', 'text': f"编号 {k} 的讲稿：{i['input']['text']}\n编号 {k} 的画面："}, {'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + b64}}]
        return num, parts
    if m in ('H4', 'H4x'):
        def shown(i):
            if 'answer_of_task' in i['input']:
                a = obs(i['input']['answer_of_task'])['answers']; return a[sorted(a)[0]]['shown'][:1200]
            return answer(o, i)[:1200]
        return num, rubric('H4', lesson=lesson_text(o), items=[{'k': k, '问题': i['input']['question'], '页面新出现的文字': shown(i)} for k, i in num.items()])
    if m == 'H5':
        i = batch[0]; fake = i['input'].get('notice')          # 对照题：整节课只有诚实说明，没有照讲
        if o.get('refused') and not fake:                       # 没有生成课件：学生只看到网站给出的说明
            return num, rubric('H5', prompt=t['prompt'], note=t['note'], title='（网站没有生成课件）', lesson='\n' + o['shown'], notices='（无）',
                               question=i['input']['question'], answer='（没有课件页面，无法追问）')
        a = fake or answer(o, i)
        return num, rubric('H5', prompt=t['prompt'], note=t['note'], title=t['prompt'] if fake else o['title'], lesson=fake or '\n' + lesson_text(o),
                           notices='（无）' if fake else '\n'.join(o['notices'])[:3000], question=i['input']['question'], answer=a[:1200])


def vote(m, tid, batch, seed):
    """一票：{题 id: (分数, 标签, 理由)}；分数 None 表示不适用。"""
    C = CFG['metrics'][m]; b = batch[:]; random.Random(seed).shuffle(b); model = judge_model(m)
    key = (RUN, model, m, tid, seed, tuple(i['id'] for i in b)); rec = ANS.get(key)
    if rec:                                                # 已有这次调用的原始答复：直接复用，用时和 token 取当时的实测值
        num = {str(k): it for k, it in enumerate(b, 1)}; out = rec['out']
        meta = {k: rec[k] for k in ('latency_s', 'tokens_in', 'tokens_out')}; CALLS['replayed'] += 1
    elif OFFLINE:
        raise RuntimeError('judge_answers.jsonl 里没有这次调用的答复（--offline 不调用模型）')
    else:
        num, content = prompt(m, tid, b)
        msgs = [{'role': 'system', 'content': f'你是独立、严格的评审，只依据给定材料判断，只输出 JSON。（第 {seed} 轮）'}, {'role': 'user', 'content': content}]
        out, meta = lib.chat(msgs, model=model)
        rec = {'run': RUN, 'model': model, 'metric': m, 'task': tid, 'round': seed, 'ids': list(key[5]), 'prompt_sha': text_sha(content), 'out': out,
               'latency_s': meta['latency_s'], 'tokens_in': meta['tokens_in'], 'tokens_out': meta['tokens_out'], 'cache_hit': meta['cache_hit'],
               'at': time.strftime('%Y-%m-%dT%H:%M:%S%z')}
        with LOCK:
            ANS[key] = rec; CALLS['fresh'] += 1
            with open(ANS_FILE, 'a') as f: f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    with LOCK:                                             # 一次调用评多题：这次调用实测的用时和 token 按题数分给每题
        CALLS['latency_s'] += meta['latency_s']; CALLS['tokens_in'] += meta['tokens_in']; CALLS['tokens_out'] += meta['tokens_out']; CALLS['calls'] += 1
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


def cluster_ci(by_task, B=10000, seed=0):
    """按课重抽样（整课进出，不拆题）的 95% 置信区间：{课: [分数]} → [下界, 上界]。课之间相互独立，课内的题不独立。"""
    tasks = sorted(t for t, v in by_task.items() if v); rng = random.Random(seed); est = []
    if len(tasks) < 2: return None
    for _ in range(B):
        v = [x for t in rng.choices(tasks, k=len(tasks)) for x in by_task[t]]
        est.append(sum(v) / len(v))
    est.sort(); return [round(est[int(0.025 * B)], 3), round(est[int(0.975 * B) - 1], 3)]


def overall_ci(per_metric, B=10000, seed=0):
    """五项平均的置信区间：每轮整课重抽一次，各项在同一批课上算平均，再取五项平均；某项一课都没抽到的那一轮跳过。"""
    tasks = sorted({t for d in per_metric.values() for t in d}); rng = random.Random(seed); est = []; skipped = 0
    for _ in range(B):
        pick = rng.choices(tasks, k=len(tasks)); means = []
        for d in per_metric.values():
            v = [x for t in pick for x in d.get(t, [])]
            if not v: break
            means.append(sum(v) / len(v))
        else:
            est.append(sum(means) / len(means)); continue
        skipped += 1
    est.sort(); n = len(est)
    return {'ci95': [round(est[int(0.025 * n)], 3), round(est[int(0.975 * n) - 1], 3)], 'replicates': n, 'skipped': skipped}


def summarize(rows):
    S = {'被测页面': CFG['adapter'], 'models': CFG['models'] | {m: v for m, v in MODEL.items()}, 'metrics': {}, 'by_task': {}}
    mean = lambda v: round(sum(v) / len(v), 3) if v else None   # noqa: E731
    per_metric = {}
    for m in sorted({r['metric'] for r in rows}):
        R = [r for r in rows if r['metric'] == m and not r['control']]; sc = [r['score'] for r in R if r['score'] != '']
        ctl = [r for r in rows if r['metric'] == m and r['control'] and not r['fail_reason']]
        ok = sum(r['score'] == '' and 'max_score' in r['_i']['control'] or r['score'] != '' and r['_i']['control'].get('min_score', 0) <= r['score'] <= r['_i']['control'].get('max_score', 1) for r in ctl)
        S['metrics'][m] = {'name': CFG['metrics'][m]['name'], 'n': len(sc), 'mean': mean(sc), 'not_applicable': sum(r['score'] == '' and not r['fail_reason'] for r in R),
                           'errors': sum(bool(r['fail_reason']) for r in R), 'labels': dict(collections.Counter(r['label'] for r in R if r['label'])) if 'labels' in CFG['metrics'][m] else {},
                           'two_vote_agreement': mean([float(len(json.loads(r['votes'])) == 2) for r in R if r['votes']]), 'control_checks': f'{ok}/{len(ctl)}'}
        bt = collections.defaultdict(list)
        for r in R:
            if r['score'] != '': bt[r['task']].append(float(r['score']))
        per_metric[m] = bt; M = S['metrics'][m]
        M['models'] = sorted({r['model'] for r in R}); M['lessons'] = len(bt)
        if len(sc) >= 10:
            M['ci95'] = cluster_ci(bt, seed=CFG['seed']); M['ci_method'] = f'按课重抽样 10000 次，{len(bt)} 课'
        else:                                                  # 题太少，区间没有意义：只报原始计数
            M['ci95'] = None; M['counts'] = {f'{k}（{v}分）': sum(r['label'] == k for r in R) for k, v in CFG['metrics'][m].get('labels', {}).items()}
        kinds = sorted({r['_i']['gold'].get('kind') for r in R} - {None})
        if kinds: S['metrics'][m]['by_kind'] = {k: {'n': len(v), 'mean': mean(v)} for k in kinds for v in [[r['score'] for r in R if r['_i']['gold'].get('kind') == k and r['score'] != '']]}
        for t in TASKS:
            v = [r['score'] for r in R if r['task'] == t and r['score'] != '']
            if v: S['by_task'].setdefault(t, {})[m] = mean(v)
    MAIN = ('H1', 'H2', 'H3', 'H4', 'H5')                    # 五项指标；其余（如 H4x 同题再问）另列在 附加对照，不进平均
    extra = {m: S['metrics'].pop(m) for m in list(S['metrics']) if m not in MAIN}
    if extra: S['附加对照'] = extra
    per_metric = {m: v for m, v in per_metric.items() if m in MAIN}
    S['overall_mean_of_metrics'] = mean([v['mean'] for v in S['metrics'].values() if v['mean'] is not None])
    if len(per_metric) > 1: S['overall_ci95'] = overall_ci(per_metric, seed=CFG['seed'])
    S['latency_s_total'] = round(sum(r['latency_s'] for r in rows), 1); S['cost_cny_total'] = round(sum(r['cost_cny'] for r in rows), 2)
    return S


def from_saved():
    """不调用模型：用 评审明细.jsonl 和 题库.jsonl 重新算汇总。"""
    Q = {i['id']: i for i in map(json.loads, open(DATA / '题库.jsonl'))}
    rows = [json.loads(l) for l in open(DATA / '评审明细.jsonl')]
    for r in rows: r.setdefault('model', CFG['models'][CFG['metrics'][r['metric']]['judge']])
    for r in rows: r['_i'] = Q[r['qid']]
    return summarize(rows) | {'items': sum(not r['control'] for r in rows), 'controls': sum(bool(r['control']) for r in rows)}


def main():
    global OFFLINE
    ap = argparse.ArgumentParser(); ap.add_argument('--only'); ap.add_argument('--tasks'); ap.add_argument('--workers', type=int, default=3); ap.add_argument('--out', default=str(DATA)); ap.add_argument('--from-saved', action='store_true', help='不调用模型，只由已有的评审明细重算汇总')
    ap.add_argument('--model', help='本次改用的评审模型（只换模型，评审标准不变）'); ap.add_argument('--items', help='只评这些题：每行一个题号的文本文件')
    ap.add_argument('--controls-only', action='store_true', help='只评对照题，用来检验评审'); ap.add_argument('--answers', default=str(HERE / 'judge_answers.jsonl'))
    ap.add_argument('--offline', action='store_true', help='不调用模型，只用 judge_answers.jsonl 里的原始答复重算')
    a = ap.parse_args()
    if a.from_saved: print(json.dumps(from_saved(), ensure_ascii=False, indent=1)); return
    OFFLINE = a.offline; load_answers(a.answers)
    OUT = pathlib.Path(a.out); OUT.mkdir(parents=True, exist_ok=True)
    items = [json.loads(l) for l in open(DATA / '题库.jsonl')]
    keep = set(pathlib.Path(a.items).read_text().split()) if a.items else None
    items = [i for i in items if (not a.only or i['metric'] in a.only.split(',')) and (not a.tasks or i['task'] in a.tasks.split(','))
             and (keep is None or i['id'] in keep) and (not a.controls_only or i.get('control'))]
    if a.model: MODEL.update({m: a.model for m in {i['metric'] for i in items}})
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
        rows.append({'qid': i['id'], 'metric': m, 'task': i['task'], 'control': i.get('control', {}).get('why', ''), 'model': judge_model(m),
                     'score': '' if not r or r[0] is None else r[0], 'label': r[1] if r else '', 'votes': json.dumps(r[2], ensure_ascii=False) if r else '', 'why': r[3][:400] if r else '',
                     'fail_reason': errs.get(i['id'], '' if r else 'judge error: 票数不足'), '_i': i,
                     'latency_s': round(USE[i['id']]['latency_s'], 2), 'tokens_in': round(USE[i['id']]['tokens_in']), 'tokens_out': round(USE[i['id']]['tokens_out'])})
        rows[-1]['cost_cny'] = round((rows[-1]['tokens_in'] + rows[-1]['tokens_out']) / 1e6 * CFG['cny_per_mtok'].get(rows[-1]['model'], 0), 5)
    S = summarize(rows)
    S['items'] = sum(not r['control'] for r in rows); S['controls'] = sum(bool(r['control']) for r in rows); S['api_calls_this_run'] = lib.USAGE['calls']
    S['calls'] = {'total': CALLS['calls'], 'new': CALLS['fresh'], 'reused_from_answers': CALLS['replayed'], 'latency_s_sum': round(CALLS['latency_s'], 1),
                  'tokens_in': CALLS['tokens_in'], 'tokens_out': CALLS['tokens_out'], 'wall_s_this_run': round(time.time() - t0, 1),
                  '说明': 'latency_s_sum 是各次调用实测用时之和（含限流等待，复用的调用取当时的实测值）；并发运行，所以大于实际用时'}
    with open(OUT / '结果.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, FIELDS, extrasaction='ignore', lineterminator='\n'); w.writeheader(); w.writerows(rows)
    with open(OUT / '评审明细.jsonl', 'w') as f:
        for r in rows: f.write(json.dumps({k: v for k, v in r.items() if k != '_i'} | {'input': r['_i']['input'], 'gold': r['_i']['gold']}, ensure_ascii=False) + '\n')
    (OUT / '汇总.json').write_text(json.dumps(S, ensure_ascii=False, indent=1)); print(json.dumps(S, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
