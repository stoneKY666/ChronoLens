"""两次评审的一致性：同一批题，比较两份 评审明细.jsonl（换了评审模型，或同一模型重跑）。

    python eval/agreement.py 评审明细.jsonl runs/second-judge/评审明细.jsonl [--out runs/second-judge/一致性.json]

只比较两边都有判定的正式题（对照题另报通过数）。按标签算原始一致率和 Cohen's kappa；
H2 按断言比例计分，先分成三档（0、部分、1）再算，另报两边分数差的绝对值均值。不改任何评审标准。
"""
import argparse, collections, json, pathlib, statistics

HERE = pathlib.Path(__file__).resolve().parent


def load(p):
    p = pathlib.Path(p); p = p if p.is_absolute() or p.exists() else HERE / p
    return {r['qid']: r for r in map(json.loads, open(p))}


def band(r):
    """H2 的分数分档；其他指标直接用标签。"""
    if r['metric'] != 'H2': return r['label'] or 'none'
    if r['score'] == '': return 'not_applicable'
    s = float(r['score']); return '0' if s == 0 else '1' if s == 1 else 'partial'


def kappa(pairs):
    n = len(pairs)
    if not n: return None
    po = sum(a == b for a, b in pairs) / n
    ca, cb = collections.Counter(a for a, _ in pairs), collections.Counter(b for _, b in pairs)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / n / n
    return None if pe == 1 else round((po - pe) / (1 - pe), 3)


def control_ok(r):
    c = r.get('_control') or {}
    if r['score'] == '': return 'max_score' in c
    return c.get('min_score', 0) <= float(r['score']) <= c.get('max_score', 1)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('a'); ap.add_argument('b'); ap.add_argument('--out'); ap.add_argument('--bank', default='题库.jsonl', help='题库文件（对照题的判定范围从这里读）'); a = ap.parse_args()
    A, B = load(a.a), load(a.b)
    Q = {i['id']: i for i in map(json.loads, open(HERE / a.bank))}
    out = {'a': a.a, 'b': a.b, 'metrics': {}}
    for m in sorted({r['metric'] for r in B.values()}):
        common = [q for q, r in B.items() if r['metric'] == m and q in A and not r['control'] and not r['fail_reason'] and not A[q]['fail_reason']]
        pairs = [(band(A[q]), band(B[q])) for q in common]
        sa = [float(A[q]['score']) for q in common if A[q]['score'] != '' and B[q]['score'] != '']
        sb = [float(B[q]['score']) for q in common if A[q]['score'] != '' and B[q]['score'] != '']
        ctl = [dict(r, _control=Q[q].get('control')) for q, r in B.items() if r['metric'] == m and r['control'] and not r['fail_reason']]
        M = {'n': len(common), 'raw_agreement': round(sum(x == y for x, y in pairs) / len(pairs), 3) if pairs else None, 'kappa': kappa(pairs),
             'mean_a': round(sum(sa) / len(sa), 3) if sa else None, 'mean_b': round(sum(sb) / len(sb), 3) if sb else None,
             'models': [sorted({A[q]['model'] for q in common}), sorted({B[q]['model'] for q in common})],
             'confusion': {f'{x}→{y}': n for (x, y), n in sorted(collections.Counter(pairs).items())},
             'b_controls': f'{sum(control_ok(r) for r in ctl)}/{len(ctl)}', 'b_errors': sum(bool(r['fail_reason']) for q, r in B.items() if r['metric'] == m)}
        if m == 'H2' and sa:          # judge.py 自己判两票一致的规则：分数相差不超过 0.25
            M['mean_abs_diff'] = round(sum(abs(x - y) for x, y in zip(sa, sb)) / len(sa), 3)
            M['within_0.25'] = round(sum(abs(x - y) <= 0.25 for x, y in zip(sa, sb)) / len(sa), 3)
            M['pearson_r'] = round(statistics.correlation(sa, sb), 3)
        out['metrics'][m] = M
    print(json.dumps(out, ensure_ascii=False, indent=1))
    if a.out: (HERE / a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
