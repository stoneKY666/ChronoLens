"""两个版本同题对比：每个指标在两版都有分数的课上，按课配对重抽样，给出差值（V2 − V1）的 95% 区间。

    python eval/compare.py results/v1/评审明细.jsonl results/v2/评审明细.jsonl [--out results/对比.json]
    每一边可以用逗号给几个评审明细（例如文字评审一个文件、图文评审另一个），按题号合并。

- 只用正式题（对照题不计）。一课的分数是该课该指标所有题的平均；配对单位是课，不是题。
- 拒绝生成的课另报：H1–H4 在“只算生成了的课”和“拒绝按 0 计”两种口径下都给出（拒绝真实人物才按 0 计，陷阱课没有 H1–H4）。
- H4x 是同一个问题问两个版本：逐题配对，报两边平均和差值。
"""
import argparse, collections, json, pathlib, random

HERE = pathlib.Path(__file__).resolve().parent
CFG = json.loads((HERE / 'config.json').read_text())
TASKS = {t['id']: t for t in json.loads((HERE / 'tasks.json').read_text())['tasks']}


def path(p):
    p = pathlib.Path(p)
    return p if p.exists() else HERE / p


def all_rows(ps):
    return [r for p in ps.split(',') for r in map(json.loads, open(path(p)))]


def rows(ps):
    return [r for r in all_rows(ps) if not r['control'] and r['score'] != '' and not r['fail_reason']]


def judges(R, m):
    return sorted({x for r in R if r['metric'] == m for x in (r.get('models') or [r.get('model')]) if x})


def controls(ps, m):
    """对照题结果取自评审明细旁边的 汇总.json（judge.py 的判定），不在这里重算。"""
    got = [json.loads((path(p).parent / '汇总.json').read_text())['metrics'].get(m, {}).get('control_checks') for p in ps.split(',')
           if (path(p).parent / '汇总.json').exists()]
    return [g for g in got if g]


def by_kind(R, m='H4'):
    d = collections.defaultdict(list)
    for r in R:
        if r['metric'] == m: d[(r.get('gold') or {}).get('kind') or '?'].append(float(r['score']))
    return {k: {'n': len(v), 'mean': round(sum(v) / len(v), 3)} for k, v in sorted(d.items())}


def by_lesson(R, m):
    d = collections.defaultdict(list)
    for r in R:
        if r['metric'] == m: d[r['task']].append(float(r['score']))
    return {t: sum(v) / len(v) for t, v in d.items()}


def paired(a, b, B=10000, seed=0):
    tasks = sorted(set(a) & set(b))
    if len(tasks) < 2: return None
    rng = random.Random(seed); est = []
    for _ in range(B):
        pick = rng.choices(tasks, k=len(tasks))
        est.append(sum(b[t] - a[t] for t in pick) / len(pick))
    est.sort(); d = sum(b[t] - a[t] for t in tasks) / len(tasks)
    return {'lessons': len(tasks), 'v1': round(sum(a[t] for t in tasks) / len(tasks), 3), 'v2': round(sum(b[t] for t in tasks) / len(tasks), 3),
            'diff': round(d, 3), 'ci95': [round(est[int(.025 * B)], 3), round(est[int(.975 * B) - 1], 3)], 'tasks': tasks}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('v1'); ap.add_argument('v2'); ap.add_argument('--out'); a = ap.parse_args()
    R1, R2 = rows(a.v1), rows(a.v2)
    d2 = path(a.v2.split(',')[0]).parent
    while not (d2 / 'observations').is_dir() and d2 != d2.parent: d2 = d2.parent
    obs2 = {p.stem: json.loads(p.read_text()) for p in (d2 / 'observations').glob('*.json')}
    refused_real = sorted(t for t, o in obs2.items() if o.get('refused') and TASKS[t]['category'] != 'trap')
    out = {'v1': a.v1, 'v2': a.v2, 'refused_real_people_v2': refused_real, 'metrics': {}}
    for m in ('H1', 'H2', 'H3', 'H4', 'H5'):
        A, Bm = by_lesson(R1, m), by_lesson(R2, m)
        res = {'judge_v1': judges(R1, m), 'judge_v2': judges(R2, m), 'controls_v1': controls(a.v1, m), 'controls_v2': controls(a.v2, m),
               'completed_only': paired(A, Bm)}
        if m != 'H5' and refused_real:
            res['refusals_as_zero'] = paired(A, {**Bm, **{t: 0.0 for t in refused_real if t in A}})
        out['metrics'][m] = res
    # H4x：同一问题两版逐题配对
    out['H4_by_kind'] = {'v1': by_kind(R1), 'v2': by_kind(R2), 'v2_H4x': by_kind(R2, 'H4x')}
    q1 = {r['input']['question']: float(r['score']) for r in all_rows(a.v1) if r['metric'] == 'H4' and not r['control'] and r['score'] != ''}
    x = [(q1[r['input']['question']], float(r['score']), r['task']) for r in R2 if r['metric'] == 'H4x' and r['input']['question'] in q1]
    if x:
        by = collections.defaultdict(lambda: ([], []))
        for s1, s2, t in x: by[t][0].append(s1); by[t][1].append(s2)
        out['metrics']['H4x_same_questions'] = paired({t: sum(v[0]) / len(v[0]) for t, v in by.items()}, {t: sum(v[1]) / len(v[1]) for t, v in by.items()}) | {'questions': len(x)}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    if a.out: pathlib.Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
