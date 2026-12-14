"""Judge calibration against people.

  python calibrate.py sample runs/proto-dev runs/nodb-dev --n 100   -> calibration/claims.csv (blank 'label' column)
      Each teammate copies the CSV, fills 'label' with data / background / unsupported / contradicted / non_claim,
      using only the evidence column and their own knowledge, without looking at the judge's labels.
  python calibrate.py kappa calibration/alice.csv calibration/bob.csv ...
      Cohen's kappa for judge vs each person and for each pair of people, plus a judge-vs-majority confusion table.
  python calibrate.py second [--model deepseek-v4-pro] -> re-labels the sampled claims with a second model; kappa vs the judge.
"""
import argparse, collections, csv, json, pathlib, random, sys
HERE = pathlib.Path(__file__).parent
LABELS = ['data', 'background', 'unsupported', 'contradicted', 'non_claim']


def kappa(a, b):
    pairs = [(x, y) for x, y in zip(a, b) if x and y]
    n = len(pairs)
    if not n: return None, 0
    po = sum(x == y for x, y in pairs) / n
    ca, cb = collections.Counter(x for x, _ in pairs), collections.Counter(y for _, y in pairs)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / n / n
    return (round((po - pe) / (1 - pe), 3) if pe < 1 else 1.0), n


def sample(a):
    rows = []
    for run in a.runs:
        S = json.loads((pathlib.Path(run) / 'scores.json').read_text())
        L = {t['id']: t for t in S['tasks']}
        for t in S['tasks']:
            lesson = json.loads((pathlib.Path(run) / f"{t['id']}.json").read_text()) if (pathlib.Path(run) / f"{t['id']}.json").exists() else None
            for i, r in enumerate(t.get('scenes', [])):
                for j, c in enumerate(r.get('claims', [])):
                    sc = lesson['scenes'][i] if lesson else {}
                    ev = '（无可复现的数据库查询）' if not r['verified'] else json.dumps({'rows_head': (sc.get('rows') or [])[:40], 'facts': [{k: f.get(k) for k in ('id', 'description', 'value')} for f in sc.get('facts') or []]}, ensure_ascii=False, default=str)[:4000]
                    rows.append({'key': f"{S['system']}|{t['id']}|{i}|{j}", 'request': t['request'], 'narration': (sc.get('narration') or '').replace('⟦', '').replace('⟧', ''),
                                 'evidence': ev, 'claim': c['text'], 'judge': c['label'], 'label': ''})
    random.Random(7).shuffle(rows); rows = rows[:a.n]
    out = HERE / 'calibration'; out.mkdir(exist_ok=True)
    with open(out / 'claims_key.csv', 'w', newline='') as f:     # keeps judge labels; do not hand this one out
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    with open(out / 'claims.csv', 'w', newline='', encoding='utf-8-sig') as f:   # utf-8-sig so Excel shows Chinese
        w = csv.DictWriter(f, fieldnames=[k for k in rows[0] if k != 'judge']); w.writeheader(); w.writerows({k: v for k, v in r.items() if k != 'judge'} for r in rows)
    print('wrote', out / 'claims.csv', len(rows), 'claims;', collections.Counter(r['judge'] for r in rows))


def read_labels(p):
    with open(p, encoding='utf-8-sig') as f:
        return {r['key']: (r.get('label') or '').strip().lower() or None for r in csv.DictReader(f)}


def kappa_cmd(a):
    with open(HERE / 'calibration/claims_key.csv', encoding='utf-8-sig') as f:
        judge = {r['key']: r['judge'] for r in csv.DictReader(f)}
    people = {pathlib.Path(p).stem: read_labels(p) for p in a.files}
    keys = list(judge)
    for name, lab in people.items():
        k, n = kappa([judge[x] for x in keys], [lab.get(x) for x in keys]); print(f'judge vs {name}: kappa {k} on {n} claims')
    names = list(people)
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            k, n = kappa([people[names[i]].get(x) for x in keys], [people[names[j]].get(x) for x in keys]); print(f'{names[i]} vs {names[j]}: kappa {k} on {n}')
    maj = {}
    for x in keys:
        v = collections.Counter(p.get(x) for p in people.values() if p.get(x)).most_common(1)
        if v: maj[x] = v[0][0]
    k, n = kappa([judge[x] for x in maj], [maj[x] for x in maj]); print(f'judge vs majority: kappa {k} on {n}')
    print('\nconfusion (rows = majority of people, columns = judge)')
    cm = collections.Counter((maj[x], judge[x]) for x in maj)
    print('            ' + ' '.join(f'{l[:11]:>11}' for l in LABELS))
    for r in LABELS: print(f'{r[:11]:>11} ' + ' '.join(f'{cm[(r, c)]:>11}' for c in LABELS))


def second_cmd(a):
    import llm, judge as J
    with open(HERE / 'calibration/claims_key.csv', encoding='utf-8-sig') as f: rows = list(csv.DictReader(f))
    got = []
    for r in rows:
        out = llm.chat([{'role': 'system', 'content': J.SYS}, {'role': 'user', 'content':
            f"旁白：{r['narration']}\n证据：{r['evidence']}\n\n{J.LABEL_RULES}\n断言：{r['claim']}\n返回 JSON：{{\"label\": 标签}}"}], model=a.model)
        got.append(out.get('label'))
    k, n = kappa([r['judge'] for r in rows], got); print(f'{a.model} vs judge: kappa {k} on {n}')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('sample'); s.add_argument('runs', nargs='+'); s.add_argument('--n', type=int, default=100)
    k = sub.add_parser('kappa'); k.add_argument('files', nargs='+')
    f = sub.add_parser('second'); f.add_argument('--model', default='deepseek-v4-pro')
    a = ap.parse_args(); {'sample': sample, 'kappa': kappa_cmd, 'second': second_cmd}[a.cmd](a)
