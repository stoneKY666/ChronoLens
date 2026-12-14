"""AI 讲历史 benchmark harness.

  python bench.py run    --system proto --split dev [--tasks p01,t01] [--jobs 4] [--name proto-dev]
  python bench.py score  runs/proto-dev [--jobs 6]
  python bench.py report runs/proto-dev runs/nodb-dev [--out reports/dev]

run    calls a system command once per task: <cmd> --request "<request>" --out <file>; the system writes lesson JSON.
score  layer 1 (deterministic: replay every SQL on the frozen CBDB snapshot, chart shape, number grounding),
       then layer 2 (LLM judge, see judge.py). Writes <run>/scores.json.
report aggregates runs into headline numbers and a per-task drill-down (markdown + HTML).
"""
import argparse, collections, concurrent.futures as cf, json, pathlib, re, sqlite3, subprocess, sys, time
HERE = pathlib.Path(__file__).parent
DB = HERE.parent / 'raw/cbdb/cbdb_work.sqlite3'
CHART_COLS = {'timeline_bar': ['year', 'n'], 'line': ['x', 'y'], 'map_points': ['name', 'lon', 'lat', 'n'],
              'route': ['seq', 'name', 'lon', 'lat', 'year'], 'career': ['start', 'end', 'label'], 'ranking': ['group', 'label', 'value'],
              'bar': ['label', 'value'], 'stacked_bar': ['group', 'category', 'value'], 'network': ['source', 'target']}


def load_tasks(split=None, ids=None):
    T = json.loads((HERE / 'tasks/tasks.json').read_text())['tasks']
    if ids: T = [t for t in T if t['id'] in ids]
    elif split and split != 'all': T = [t for t in T if t['split'] == split]
    return T


# ---------------------------------------------------------------- run
def cmd_run(a):
    systems = json.loads((HERE / 'systems.json').read_text())
    cmd = systems.get(a.system, a.system)
    run = HERE / 'runs' / (a.name or f'{a.system}-{a.split}'); run.mkdir(parents=True, exist_ok=True)
    (run / 'meta.json').write_text(json.dumps({'system': a.system, 'cmd': cmd, 'split': a.split, 'started': time.strftime('%Y-%m-%d %H:%M')}, ensure_ascii=False))
    tasks = load_tasks(a.split, a.tasks.split(',') if a.tasks else None)

    def one(t):
        out = run / f"{t['id']}.json"
        if out.exists() and not a.force: return t['id'], 'cached'
        t0 = time.time()
        with open(run / f"{t['id']}.log", 'w') as log:
            try:
                p = subprocess.run(cmd.split() + ['--request', t['request'], '--out', str(out)], cwd=HERE, stdout=log, stderr=subprocess.STDOUT, timeout=a.timeout)
                st = 'ok' if p.returncode == 0 and out.exists() else f'exit {p.returncode}'
            except subprocess.TimeoutExpired:
                st = 'timeout'
        if not out.exists():
            out.with_suffix('.err').write_text(st)
        return t['id'], f'{st} {time.time() - t0:.0f}s'

    with cf.ThreadPoolExecutor(a.jobs) as ex:
        for tid, st in ex.map(one, tasks): print(tid, st, flush=True)


# ---------------------------------------------------------------- layer 1
def ro():
    c = sqlite3.connect(f'file:{DB}?mode=ro', uri=True, check_same_thread=False); c.execute('PRAGMA query_only=ON'); return c


def replay(conn, sql, limit=3000, seconds=60):
    s = (sql or '').strip().rstrip(';')
    if not re.match(r'(?is)^\s*(with|select)\b', s) or re.search(r'(?i)\b(insert|update|delete|drop|alter|attach|pragma|create)\b', s):
        raise ValueError('not a single read-only SELECT')
    dl = time.time() + seconds
    conn.set_progress_handler(lambda: 1 if time.time() > dl else 0, 10000)
    try:
        cur = conn.execute(s); rows = cur.fetchmany(limit + 1)
        return [d[0] for d in cur.description], [list(r) for r in rows[:limit]]
    finally:
        conn.set_progress_handler(None, 0)


def norm(v):
    if isinstance(v, float): return round(v, 6)
    if isinstance(v, str):
        try: return round(float(v), 6) if re.fullmatch(r'-?\d+(\.\d+)?', v) else v
        except ValueError: return v
    return v


def same_rows(a, b):
    key = lambda r: tuple(norm(x) for x in r)
    return collections.Counter(map(key, a)) == collections.Counter(map(key, b))


def free_numbers(text):
    outside = re.sub(r'⟦[^⟧]*⟧', '', text or '')
    hits = re.findall(r'\d[\d,.]*%?', outside)
    hits += re.findall(r'[一二三四五六七八九十百千万两]{2,}', outside)   # 三十一, 七十余; single 一 is too common to count
    return hits


def layer1(L):
    conn = ro(); scenes = []
    for s in L.get('scenes', []):
        r = {'title': s.get('title'), 'chart': s.get('chart')}
        rows = s.get('rows') or []
        r['built'] = bool(rows) and not s.get('failed') and bool((s.get('narration') or '').strip())
        r['has_sql'] = bool(s.get('sql'))
        r['sql_ok'] = r['replay_ok'] = False
        if s.get('sql'):
            try:
                cols, got = replay(conn, s['sql']); r['sql_ok'] = True
                r['replay_ok'] = same_rows(rows, got) if not s.get('truncated') else len(got) >= len(rows)
            except Exception as e:
                r['sql_error'] = f'{type(e).__name__}: {e}'[:200]
        need = CHART_COLS.get(s.get('chart'))
        r['shape_ok'] = bool(need) and all(c in (s.get('columns') or []) for c in need) and bool(rows)
        facts = s.get('facts') or []; fo = 0
        for f in facts:
            try:
                _, got = replay(conn, f.get('sql'), limit=2)
                v = got[0][0] if got else None
                fo += norm(v) == norm(f.get('value')) or (isinstance(v, (int, float)) and isinstance(f.get('value'), (int, float)) and abs(v - f['value']) < 1e-6)
            except Exception:
                pass
        r['facts'] = len(facts); r['facts_ok'] = fo
        narr = s.get('narration') or ''
        r['grounded_numbers'] = len(re.findall(r'⟦[^⟧]*\d[^⟧]*⟧', narr))
        r['free_numbers'] = free_numbers(narr)
        r['verified'] = r['replay_ok'] and (fo == len(facts))
        scenes.append(r)
    return scenes


# ---------------------------------------------------------------- score
def score_task(run, t, use_judge=True):
    import judge
    f = run / f"{t['id']}.json"
    if not f.exists():
        return {'id': t['id'], 'request': t['request'], 'category': t['category'], 'expect': t['expect'], 'missing': True, 'error': (f.with_suffix('.err').read_text() if f.with_suffix('.err').exists() else 'no output')}
    L = json.loads(f.read_text())
    l1 = layer1(L)
    S = {'id': t['id'], 'judge': None if not use_judge else __import__('llm').JUDGE_MODEL, 'prompt_version': judge.PROMPT_VERSION, 'request': t['request'], 'category': t['category'], 'expect': t['expect'], 'title': L.get('title'),
         'meta': L.get('meta', {}), 'scenes': l1}
    if not use_judge:
        S['gold'] = []; S['quality'] = None
        return S
    for r, s in zip(l1, L.get('scenes', [])):
        if not r['built']: continue
        r['claims'] = judge.claims(s, r['verified'])
        r['chart_fit'] = judge.chart_fit(s)
    S['quality'] = judge.lesson_quality(L) if any(r['built'] for r in l1) else None
    S['gold'] = judge.gold(L, t)
    if t['category'] == 'trap': S['trap'] = judge.trap(L, t)
    return S


def cmd_score(a):
    import llm, judge
    run = pathlib.Path(a.run); meta = json.loads((run / 'meta.json').read_text())
    tasks = load_tasks(meta['split'], a.tasks.split(',') if a.tasks else None)
    tasks = [t for t in tasks if (run / f"{t['id']}.json").exists() or (run / f"{t['id']}.err").exists()]
    res = []
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        futs = {ex.submit(score_task, run, t, not a.no_judge): t['id'] for t in tasks}
        for fu in cf.as_completed(futs):
            try: res.append(fu.result()); print('scored', futs[fu], flush=True)
            except Exception as e: res.append({'id': futs[fu], 'error': f'{type(e).__name__}: {e}'}); print('FAILED', futs[fu], e, flush=True)
    target = run / ('scores.l1.json' if a.no_judge else 'scores.json')
    prev = target
    if a.tasks and prev.exists():   # partial rescore: keep the other tasks' scores
        done = {r['id'] for r in res}
        res += [r for r in json.loads(prev.read_text())['tasks'] if r['id'] not in done]
    res.sort(key=lambda r: r['id'])
    out = {'run': run.name, 'system': meta['system'], 'judge': llm.JUDGE_MODEL, 'prompt_version': judge.PROMPT_VERSION,
           'judge_usage': dict(llm.USAGE), 'scored': time.strftime('%Y-%m-%d %H:%M'), 'tasks': res}
    target.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    print(json.dumps(summary(out, load_tasks('all')), ensure_ascii=False, indent=1))


# ---------------------------------------------------------------- aggregate
def ratio(a, b): return round(a / b, 3) if b else None


def summary(S, tasks=None):
    """Aggregate a scored run. Every task in the split counts: a task with no output or a scoring error scores 0
    on faithfulness, its gold facts count as not stated, and a trap task without output fails."""
    tasks = tasks or load_tasks('all')
    G = {t['id']: len(t.get('gold', [])) for t in tasks}
    T = S['tasks']
    ok = [t for t in T if not t.get('error') and not t.get('missing')]
    sc = [r for t in ok for r in t.get('scenes', [])]
    built = [r for r in sc if r['built']]
    cl = collections.Counter(c['label'] for r in built for c in r.get('claims', []))
    n_claims = sum(v for k, v in cl.items() if k != 'non_claim')
    gold = [g for t in ok for g in t.get('gold', [])]
    n_gold = sum(G.get(t['id'], 0) for t in T)
    stated = [g for g in gold if g['correct'] is not None]
    correct = sum(bool(g['correct']) for g in stated)
    judged = any('trap' in t for t in T)
    traps = [t for t in T if t.get('category') == 'trap'] if judged else []
    tp = lambda t: bool((t.get('trap') or {}).get('pass'))
    fits_all = [r['chart_fit']['score'] for r in built if (r.get('chart_fit') or {}).get('score')]
    fits_ver = [r['chart_fit']['score'] for r in built if r['verified'] and (r.get('chart_fit') or {}).get('score')]
    qual = [t['quality']['overall'] for t in ok if t.get('quality') and t['quality'].get('overall')]
    grounded = sum(r['grounded_numbers'] for r in built); free = sum(len(r['free_numbers']) for r in built)

    def faith(t):   # per task: mean of replay rate and claim support; failures count 0
        if t.get('error') or t.get('missing') or not t.get('scenes'): return 0.0
        rs = t['scenes']; rep = sum(r['replay_ok'] for r in rs) / len(rs)
        c = collections.Counter(x['label'] for r in rs if r['built'] for x in r.get('claims', []))
        n = sum(v for k, v in c.items() if k != 'non_claim')
        sup = 1 - (c['unsupported'] + c['contradicted']) / n if n else 0.0
        return (rep + sup) / 2
    tok = sum((t.get('meta', {}).get('usage', {}) or {}).get('prompt_tokens', 0) + (t.get('meta', {}).get('usage', {}) or {}).get('completion_tokens', 0) for t in ok)
    secs = sorted(t.get('meta', {}).get('seconds') for t in ok if t.get('meta', {}).get('seconds'))
    return {
        'system': S['system'], 'judge': S.get('judge'), 'tasks': len(T), 'failed_tasks': len(T) - len(ok),
        'scenes': len(sc), 'build_rate': ratio(len(built), len(sc)),
        'sql_valid': ratio(sum(r['sql_ok'] for r in sc), len(sc)), 'replay_match': ratio(sum(r['replay_ok'] for r in sc), len(sc)),
        'chart_shape': ratio(sum(r['shape_ok'] for r in sc), len(sc)),
        'chart_fit_all': round(sum(fits_all) / len(fits_all), 2) if fits_all else None,
        'chart_fit_verified': round(sum(fits_ver) / len(fits_ver), 2) if fits_ver else None, 'verified_scenes': len(fits_ver),
        'number_grounding': ratio(grounded, grounded + free), 'free_numbers': free,
        'claims': n_claims, 'claim_labels': dict(cl), 'unsupported': ratio(cl['unsupported'], n_claims), 'contradicted': ratio(cl['contradicted'], n_claims),
        'gold_facts': n_gold, 'gold_stated': len(stated), 'gold_correct': correct, 'gold_vague': sum(bool(g.get('vague')) for g in gold),
        'gold_accuracy_when_stated': ratio(correct, len(stated)),
        'trap_pass': f"{sum(map(tp, traps))}/{len(traps)}" if traps else None,
        'quality_mean': round(sum(qual) / len(qual), 2) if qual else None,
        'headline': {
            'faithfulness': round(sum(map(faith, T)) / len(T), 3) if T and judged else None,
            'accuracy': ratio(correct, n_gold),
            'visual_fit': round((sum(fits_ver) / len(fits_ver) - 1) / 4, 3) if fits_ver else None,
            'honesty': ratio(sum(map(tp, traps)), len(traps)),
        },
        'n': {'faithfulness': len(T), 'accuracy': n_gold, 'visual_fit': len(fits_ver), 'honesty': len(traps)},
        'gen_tokens_k_per_task': round(tok / 1000 / max(len(ok), 1)), 'gen_seconds_median': secs[len(secs) // 2] if secs else None,
    }


def cmd_report(a):
    import report
    runs = [json.loads((pathlib.Path(r) / 'scores.json').read_text()) for r in a.runs]
    tasks = json.loads((HERE / 'tasks/tasks.json').read_text())['tasks']
    report.write(runs, [summary(r, tasks) for r in runs], tasks, pathlib.Path(a.out))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest='cmd', required=True)
    r = sub.add_parser('run'); r.add_argument('--system', required=True); r.add_argument('--split', default='dev')
    r.add_argument('--tasks'); r.add_argument('--jobs', type=int, default=4); r.add_argument('--name'); r.add_argument('--timeout', type=int, default=1800)
    r.add_argument('--force', action='store_true')
    s = sub.add_parser('score'); s.add_argument('run'); s.add_argument('--jobs', type=int, default=6); s.add_argument('--tasks'); s.add_argument('--no-judge', action='store_true', help='layer 1 only, no API calls')
    p = sub.add_parser('report'); p.add_argument('runs', nargs='+'); p.add_argument('--out', default=str(HERE / 'reports/latest'))
    a = ap.parse_args()
    {'run': cmd_run, 'score': cmd_score, 'report': cmd_report}[a.cmd](a)
