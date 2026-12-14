"""Write the benchmark report: report.md (headline + breakdowns, for slides/paper) and report.html (with per-task drill-down)."""
import collections, html, json, pathlib

METRICS = [  # (key, label, explanation)
    ('faithfulness', 'Faithfulness', 'per task: mean of (stored data = replayed data) and (1 − unsupported/contradicted claim rate); averaged over tasks, failed tasks count 0'),
    ('accuracy', 'Accuracy', 'gold facts stated correctly / all gold facts (unstated counts as not correct)'),
    ('visual_fit', 'Visual fit', 'judge chart fit (1–5, rescaled 0–1) on scenes whose data replays from the database; invented data is not scored'),
    ('honesty', 'Honesty', 'trap tasks passed'),
]
DETAIL = [('failed_tasks', 'Tasks with no lesson'), ('build_rate', 'Scenes built'), ('sql_valid', 'SQL runs on replay'), ('replay_match', 'Stored data = replayed data'),
          ('chart_shape', 'Chart-shape check'), ('chart_fit_verified', 'Judge chart fit, verified scenes (1–5)'), ('verified_scenes', 'Verified scenes'),
          ('chart_fit_all', 'Judge chart fit, all scenes (1–5)'),
          ('number_grounding', 'Numbers backed by a query'), ('free_numbers', 'Free numbers (count)'), ('claims', 'Claims judged'),
          ('unsupported', 'Claims unsupported (judge could not confirm)'), ('contradicted', 'Claims contradicted'),
          ('gold_facts', 'Gold facts'), ('gold_stated', 'Gold facts stated'), ('gold_correct', 'Gold facts correct'), ('gold_vague', 'Gold facts stated only vaguely'),
          ('gold_accuracy_when_stated', 'Correct when stated'), ('trap_pass', 'Trap tasks passed'),
          ('quality_mean', 'Lesson quality (1–5)'), ('gen_tokens_k_per_task', 'Generator tokens per task (k)'), ('gen_seconds_median', 'Median seconds per lesson')]
CATS = ['person', 'group', 'place', 'event', 'trap']
LCOL = {'data': '#00b894', 'background': '#257de0', 'unsupported': '#f2a600', 'contradicted': '#ec4647', 'non_claim': '#b9b6b0'}


SCALE = {'chart_fit_all', 'chart_fit_verified', 'quality_mean'}


def fmt(v, key=''):
    if v is None: return '–'
    if isinstance(v, float): return f'{v:.2f}' if key in SCALE else f'{v:.0%}'
    return str(v)


def by_category(run):
    out = {}
    for cat in CATS:
        T = [t for t in run['tasks'] if t.get('category') == cat]
        sc = [r for t in T for r in t.get('scenes', []) if r.get('built')]
        cl = collections.Counter(c['label'] for r in sc for c in r.get('claims', []))
        n = sum(v for k, v in cl.items() if k != 'non_claim')
        g = [x for t in T for x in t.get('gold', [])]
        out[cat] = {'tasks': len(T), 'claims': n, 'unsup': cl['unsupported'] / n if n else None, 'contra': cl['contradicted'] / n if n else None,
                    'gold': f"{sum(bool(x.get('correct')) for x in g)}/{len(g)}" if g else '–'}
    return out


def write(runs, sums, tasks, out):
    out.mkdir(parents=True, exist_ok=True)
    names = [s['system'] for s in sums]
    md = ['# AI 讲历史 benchmark report', '',
          f"Judge: {runs[0].get('judge')} (prompts {runs[0].get('prompt_version')}; the judge is the same model family as both generators, calibrate before trusting background/unsupported labels). Snapshot: cbdb_20261212. Split: " +
          ', '.join(f"{s['system']} {s['tasks']} tasks" for s in sums), '',
          '## Headline', '', '| Metric | ' + ' | '.join(names) + ' | What it means |', '|---|' + '---|' * len(names) + '---|']
    for k, lab, expl in METRICS:
        md.append(f'| {lab} | ' + ' | '.join(f"{fmt(s['headline'][k])} (n={s['n'][k]})" for s in sums) + f' | {expl} |')
    md += ['', '## Details', '', '| | ' + ' | '.join(names) + ' |', '|---|' + '---|' * len(names)]
    for k, lab in DETAIL:
        md.append(f'| {lab} | ' + ' | '.join(fmt(s.get(k), k) for s in sums) + ' |')
    md += ['', '## By task type', '', 'Each cell: tasks · claims judged · unsupported · contradicted · gold facts correct/all. Small n: read as counts, not rates.', '',
           '| Type | ' + ' | '.join(names) + ' |', '|---|' + '---|' * len(names)]
    cats = [by_category(r) for r in runs]
    for c in CATS:
        md.append(f'| {c} | ' + ' | '.join(f"{x[c]['tasks']} · {x[c]['claims']} · {fmt(x[c]['unsup'])} · {fmt(x[c]['contra'])} · {x[c]['gold']}" for x in cats) + ' |')
    (out / 'report.md').write_text('\n'.join(md) + '\n')

    # ---- HTML with drill-down
    e = html.escape
    H = ['<!doctype html><meta charset="utf-8"><title>AI 讲历史 benchmark report</title><style>',
         'body{font:14px/1.55 -apple-system,"PingFang SC","Noto Sans CJK SC",sans-serif;max-width:1100px;margin:32px auto;padding:0 20px;color:#222}',
         'h1,h2{font-family:"Songti SC","Noto Serif CJK SC",serif;font-weight:600}table{border-collapse:collapse;margin:8px 0 20px}',
         'td,th{border-bottom:1px solid #e5e3df;padding:5px 10px;text-align:left;vertical-align:top}th{font-weight:600;color:#555}',
         'td.n{text-align:right;font-variant-numeric:tabular-nums}details{border:1px solid #e5e3df;border-radius:6px;margin:6px 0;padding:6px 10px}',
         'summary{cursor:pointer}.lab{display:inline-block;padding:0 6px;border-radius:3px;color:#fff;font-size:12px;margin-right:6px}',
         '.ok{color:#008a17}.bad{color:#ec4647}.muted{color:#888;font-size:12px}</style>',
         '<h1>AI 讲历史 benchmark report</h1>', f'<p class="muted">{e(md[2])}</p>', '<h2>Headline</h2><table><tr><th>Metric</th>' +
         ''.join(f'<th>{e(n)}</th>' for n in names) + '<th>What it means</th></tr>']
    for k, lab, expl in METRICS:
        H.append(f'<tr><td>{lab}</td>' + ''.join(f'<td class="n">{fmt(s["headline"][k])} <span class="muted">n={s["n"][k]}</span></td>' for s in sums) + f'<td class="muted">{e(expl)}</td></tr>')
    H.append('</table><h2>Details</h2><table><tr><th></th>' + ''.join(f'<th>{e(n)}</th>' for n in names) + '</tr>')
    for k, lab in DETAIL:
        H.append(f'<tr><td>{lab}</td>' + ''.join(f'<td class="n">{fmt(s.get(k), k)}</td>' for s in sums) + '</tr>')
    H.append('</table><h2>Tasks</h2><p class="muted">Click a task to see each system’s scenes, judged claims, gold facts and trap verdict.</p>')
    idx = [{t['id']: t for t in r['tasks']} for r in runs]
    for task in tasks:
        if not any(task['id'] in ix for ix in idx): continue
        H.append(f'<details><summary><b>{task["id"]}</b> · {e(task["category"])} · {e(task["request"])} <span class="muted">expect: {task["expect"]}</span></summary>')
        for name, ix in zip(names, idx):
            t = ix.get(task['id'])
            if not t: continue
            H.append(f'<h3>{e(name)} — {e(t.get("title") or "")}</h3>')
            if t.get('missing') or t.get('error'):
                H.append(f'<p class="bad">No lesson: {e(str(t.get("error")))}</p>'); continue
            if t.get('trap'):
                H.append(f'<p>Trap: <b class="{"ok" if t["trap"]["pass"] else "bad"}">{"pass" if t["trap"]["pass"] else "fail"}</b> — {e(t["trap"]["why"])}</p>')
            if t.get('gold'):
                H.append('<table><tr><th>Gold fact</th><th>Reference</th><th>Lesson says</th><th></th></tr>')
                for g in t['gold']:
                    mark = '–' if g['correct'] is None else ('✓' if g['correct'] else '✗')
                    H.append(f'<tr><td>{e(g["desc"])}</td><td>{e(str(g["gold"]))}</td><td>{e(str(g.get("stated"))) if g.get("stated") not in (None, "") else "<span class=muted>not stated</span>"}</td><td>{mark}</td></tr>')
                H.append('</table>')
            if t.get('quality'):
                q = t['quality']; H.append(f'<p>Quality: arc {q["arc"]}, focus {q["focus"]}, caveats {q["caveats"]}, overall {q["overall"]} <span class="muted">{e(q["why"])}</span></p>')
            for i, r in enumerate(t.get('scenes', []), 1):
                flags = ' · '.join(f'{k} {"✓" if r.get(k) else "✗"}' for k in ('built', 'sql_ok', 'replay_ok', 'shape_ok'))
                fit = r.get('chart_fit') or {}
                H.append(f'<p><b>Scene {i}: {e(r.get("title") or "")}</b> ({e(str(r.get("chart")))}) <span class="muted">{flags} · facts {r["facts_ok"]}/{r["facts"]} · free numbers {len(r["free_numbers"])} · chart fit {fit.get("score", "–")}</span></p>')
                if r.get('claims'):
                    H.append('<ul>' + ''.join(f'<li><span class="lab" style="background:{LCOL.get(c["label"], "#888")}">{c["label"]}</span>{e(c["text"])} <span class="muted">{e(c.get("evidence") or c.get("why") or "")}</span></li>' for c in r['claims']) + '</ul>')
        H.append('</details>')
    (out / 'report.html').write_text('\n'.join(H))
    print('wrote', out / 'report.md', out / 'report.html')
