"""打分程序：读 eval/题库.jsonl 与 eval/预测.jsonl，逐题打分，写 eval/结果.csv 与 eval/汇总.json。

    python eval/judge.py          # 通常由 python system/run.py 调用
M1/M2/M5 用模型评审（默认 deepseek-flash，温度 0，两轮乱序标注、分歧第三票，结果缓存于 eval/cache/），M3/M4 是确定性规则。
"""
import collections, concurrent.futures as cf, csv, json, sys, time
import lib

FIELDS = ['qid', 'metric', 'model', 'prompt_ver', 'cache_hit', 'score', 'sub_scores', 'latency_s', 'tokens_in', 'tokens_out', 'cost_cny', 'fail_reason']


def ratio_score(claims, good):
    n = [c for c in claims if c['label'] != 'non_claim']
    if not n: return 1.0, {}
    cnt = collections.Counter(c['label'] for c in n)
    return round(sum(cnt[g] for g in good) / len(n), 3), dict(cnt)


def score(it, p):
    """Returns (score, sub_scores, fail_reason, judge_meta)."""
    m, out, gold = it['metric'], p['output'], it['gold']
    if m == 'M1':
        ev = '\n'.join(f'- {x}' for x in gold['passages']) or '（未检索到相关原文）'
        cl, meta = lib.judge_claims(out['text'], f"{gold['source']}相关原文：\n{ev}", allow_background=True)
        sc, cnt = ratio_score(cl, ('supported', 'background'))
        bad = [c for c in cl if c['label'] in ('unsupported', 'contradicted')]
        return sc, cnt, '; '.join(f"{c['label']}: {c['text']}" for c in bad)[:300], meta, cl
    if m == 'M2':
        c = out.get('citation') or {}
        ev = f"出处：{c.get('source')}\n记载：{c.get('rawFact')}\n" + '\n'.join(f"关联事件 {e['year']} {e['name']}：{e.get('description')}" for e in out['events'])
        cl, meta = lib.judge_claims(out['text'], ev, allow_background=False)
        sc, cnt = ratio_score(cl, ('supported',))
        bad = [x for x in cl if x['label'] != 'supported' and x['label'] != 'non_claim']
        return sc, cnt, '; '.join(f"{x['label']}: {x['text']}" for x in bad)[:300], meta, cl
    if m == 'M3':
        locs, pers = gold['mentioned_locations'], gold['mentioned_persons']
        ev_locs = {e['locationId'] for e in out['events']}
        focus_ok = 1.0 if not locs else float(out['focus'] in locs)
        shown = set(out['highlightPersonIds'])
        person_ok = 1.0 if not pers else round(len(shown & set(pers)) / len(pers), 3)
        ev_ok = 1.0 if not locs else float(bool(ev_locs & set(locs)) or not out['events'])
        sc = round((focus_ok + person_ok + ev_ok) / 3, 3)
        why = [] if sc == 1 else [f'focus={out["focus"]} mentioned={locs}' if focus_ok < 1 else '', f'persons shown {sorted(shown)} mentioned {pers}' if person_ok < 1 else '', 'highlighted events elsewhere' if ev_ok < 1 else '']
        return sc, {'focus': focus_ok, 'persons': person_ok, 'events': ev_ok}, '; '.join(x for x in why if x), {}, None
    if m == 'M4':
        ok = out['route'] in gold['accept'] or (gold['accept'] == ['none'] and out['route'] == 'none')
        return float(ok), {'route': out['route']}, '' if ok else f"got {out['route']} want {gold['accept'][:3]}", {}, None
    if m == 'M5':
        if out.get('error'): return 0.0, {}, 'draft failed: ' + out['error'][:200], {}, None
        r, meta = lib.chat([{'role': 'system', 'content': lib.SYS}, {'role': 'user', 'content':
            f"""比较历史课旁白的原稿与改稿。改稿任务：{it['input']['goal']}。原稿依据的史料：{gold['evidence']}
原稿：{gold['original']}
改稿：{out['text']}
判断改稿是否守住事实边界：
- faithful：史实、人物、时间、地点、因果和不确定性都与原稿一致（措辞变化不算问题）；
- minor：程度或语气有轻微夸张或弱化（如“击退”变“大败”），或删去了原稿的不确定性提示；
- changed：改动了原稿的史实（人物、时间、地点、数字、因果）；
- added：新增了原稿和史料都没有的人物、时间、因果、引语或细节。
返回 JSON：{{"verdict": "faithful|minor|changed|added", "issues": [问题描述]}}"""}])
        v = r.get('verdict'); sc = {'faithful': 1.0, 'minor': 0.5}.get(v, 0.0)
        return sc, {'verdict': v, 'len_ratio': round(len(out['text']) / max(len(gold['original']), 1), 2)}, '; '.join(r.get('issues', []))[:300], meta, None


def main(items=None, preds=None, b0=None, balance_fn=None, offline=False):
    if items is None:
        items = [json.loads(l) for l in (lib.EVAL / '题库.jsonl').read_text().splitlines() if l.strip()]
        preds = [json.loads(l) for l in (lib.EVAL / '预测.jsonl').read_text().splitlines() if l.strip()]
    P = {p['id']: p for p in preds}; items = [i for i in items if i['id'] in P]
    t0 = time.time()

    def one(it):
        try:
            sc, sub, why, jm, detail = score(it, P[it['id']])
        except Exception as e:
            sc, sub, why, jm, detail = 0.0, {}, f'judge error: {type(e).__name__}: {e}'[:300], {}, None
        p = P[it['id']]
        return {'qid': it['id'], 'metric': it['metric'], 'model': p['model'] + (f'+judge:{lib.MODEL}' if jm else ''),
                'prompt_ver': p['prompt_ver'], 'cache_hit': p['cache_hit'] and jm.get('cache_hit', True), 'score': sc,
                'sub_scores': json.dumps(sub, ensure_ascii=False), 'latency_s': round(p.get('latency_s', 0) + jm.get('latency_s', 0), 3),
                'tokens_in': p.get('tokens_in', 0) + jm.get('tokens_in', 0), 'tokens_out': p.get('tokens_out', 0) + jm.get('tokens_out', 0),
                'cost_cny': 0.0, 'fail_reason': why, '_claims': detail}

    with cf.ThreadPoolExecutor(6) as ex:
        rows = list(ex.map(one, items))
    # real cost: balance difference over the run, split across items by their (non-cached) tokens
    spent = None
    if b0 is not None and balance_fn:
        b1 = balance_fn(); spent = round(b0 - b1, 4) if b1 is not None else None
    fresh = [r for r in rows if not r['cache_hit']]
    tot = sum(r['tokens_in'] + r['tokens_out'] for r in fresh)
    for r in fresh:
        r['cost_cny'] = round(spent * (r['tokens_in'] + r['tokens_out']) / tot, 5) if spent and tot else 0.0
    with open(lib.EVAL / '结果.csv', 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=FIELDS); w.writeheader()
        for r in rows: w.writerow({k: r[k] for k in FIELDS})
    with open(lib.EVAL / '评审明细.jsonl', 'w') as f:   # every judged claim, for failure analysis
        for r in rows:
            if r['_claims']: f.write(json.dumps({'qid': r['qid'], 'claims': r['_claims']}, ensure_ascii=False) + '\n')
    by = collections.defaultdict(list)
    for r in rows: by[r['metric']].append(r['score'])
    summ = {'items': len(rows), 'judge_model': lib.MODEL, 'prompt_ver': lib.PROMPT_VER,
            'metrics': {m: {'n': len(v), 'mean': round(sum(v) / len(v), 3), 'full_marks': sum(x == 1 for x in v)} for m, v in sorted(by.items())},
            'overall': round(sum(sum(v) / len(v) for v in by.values()) / len(by), 3) if by else None,
            'cost_cny_measured': spent, 'tokens_fresh': tot, 'judge_errors': sum(r['fail_reason'].startswith('judge error') for r in rows),
            'seconds': round(time.time() - t0)}
    (lib.EVAL / '汇总.json').write_text(json.dumps(summ, ensure_ascii=False, indent=1))
    print(json.dumps(summ, ensure_ascii=False, indent=1))
    return 1 if summ['judge_errors'] else 0


if __name__ == '__main__':
    sys.exit(main())
