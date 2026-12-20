#!/usr/bin/env python3
"""一条命令跑评测题：让 ChronoLens 回答 eval/题库.jsonl 的每道题，再调用 eval/judge.py 打分。

    python system/run.py                 # 全部 272 题（M5 会调用 ChronoLens 的 draft 改稿，M1/M2/M5 用模型评审）
    python system/run.py --offline       # 只跑不需要模型的 M3、M4
    python system/run.py --limit 5       # 每个指标只跑前 5 题（冒烟）

评审模型由 eval/lib.py 决定：根目录 .env 有 OPENROUTER_API_KEY 时用 OpenRouter 免费模型，否则用 DeepSeek（仓库里现有的 eval/结果.csv 是 deepseek-flash 跑的）。被测系统 = chronolens-kokoro：课件内容 lesson.json（M1–M3）、网页问答逻辑 qa()（M4，见 eval/lib.qa_route 的逐行移植）、
draft 改稿命令（M5，真实调用 chronolens.py）。密钥按 eval/lib.py 选定的服务商读取（OpenRouter 或 DeepSeek），传给 ChronoLens 的
CHRONOLENS_API_KEY；不写入任何文件。输出 eval/预测.jsonl，然后 eval/judge.py 生成 eval/结果.csv 与 eval/汇总.json。
"""
import argparse, collections, concurrent.futures as cf, hashlib, json, os, subprocess, sys, tempfile, time, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'eval'))
import lib  # noqa: E402


def balance():
    """DeepSeek balance in CNY, used to measure the real cost of a run (None if the endpoint is not DeepSeek)."""
    if lib.PROVIDER != 'deepseek': return None   # free OpenRouter models cost 0
    try:
        import urllib.request
        r = urllib.request.Request(lib.base_url() + '/user/balance', headers={'Authorization': 'Bearer ' + lib.api_key()})
        return float(json.load(urllib.request.urlopen(r, timeout=30))['balance_infos'][0]['total_balance'])
    except Exception:
        return None


def draft(seg_id, goal):
    """Call the real ChronoLens CLI. Cached by (segment, goal, model) so a rerun does not pay again."""
    key = hashlib.sha256(json.dumps([seg_id, goal, lib.MODEL]).encode()).hexdigest()[:20]
    cf_ = lib.CACHE / f'draft-{key}.json'
    if cf_.exists():
        d = json.loads(cf_.read_text()); d['cache_hit'] = True; d['latency_s'] = 0.0; return d
    env = dict(os.environ, CHRONOLENS_API_KEY=lib.api_key())
    with tempfile.TemporaryDirectory() as td:
        out = pathlib.Path(td) / 'patch.json'; t0 = time.time()
        p = subprocess.run([sys.executable, str(lib.CHRONOLENS), 'draft', '--base-url', lib.base_url(), '--remote', '--use-key',
                            '--model', lib.MODEL, '--segment', seg_id, '--goal', goal, '--out', str(out)],
                           env=env, capture_output=True, text=True, timeout=300)
        lat = round(time.time() - t0, 2)
        if p.returncode != 0 or not out.exists():
            return {'error': (p.stderr or p.stdout).strip()[-300:], 'latency_s': lat, 'cache_hit': False}
        text = json.loads(out.read_text())[0]['text']
    d = {'text': text, 'latency_s': lat, 'cache_hit': False,
         # the CLI does not report usage: estimate tokens from characters (prompt ≈ 330 chars + segment + evidence)
         'tokens_in_est': 330 + 2 * len(text), 'tokens_out_est': len(text)}
    lib.CACHE.mkdir(exist_ok=True); cf_.write_text(json.dumps(d, ensure_ascii=False))
    return d


def predict(it, L, S):
    m, inp = it['metric'], it['input']; t0 = time.time()
    s = S.get(inp.get('segment_id'))
    if m in ('M1', 'M2', 'M3'):
        ev = {e['id']: e for e in L['timelineEvents']}
        out = {'text': s['text'], 'citation': s.get('citation'), 'focus': (s.get('cameraAction') or {}).get('focusLocationId'),
               'highlightEventIds': s.get('highlightEventIds', []), 'highlightPersonIds': s.get('highlightPersonIds', []),
               'events': [{'id': i, 'year': ev[i]['year'], 'name': ev[i]['name'], 'locationId': ev[i]['locationId'], 'description': ev[i].get('description')}
                          for i in s.get('highlightEventIds', []) if i in ev]}
        meta = {'cache_hit': True, 'latency_s': round(time.time() - t0, 4)}
    elif m == 'M4':
        kind, ref = lib.qa_route(L, inp['question'])
        out = {'route': f'{kind}:{ref}' if kind != 'none' else 'none'}; meta = {'cache_hit': True, 'latency_s': round(time.time() - t0, 4)}
    else:
        d = draft(inp['segment_id'], inp['goal'])
        out = {k: d[k] for k in ('text', 'error') if k in d}
        meta = {'cache_hit': d['cache_hit'], 'latency_s': d['latency_s'], 'tokens_in': d.get('tokens_in_est', 0), 'tokens_out': d.get('tokens_out_est', 0)}
    return {'id': it['id'], 'metric': m, 'output': out, 'model': lib.MODEL if m == 'M5' else 'chronolens-static',
            'prompt_ver': lib.PROMPT_VER, **{'tokens_in': 0, 'tokens_out': 0}, **meta}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--offline', action='store_true'); ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--jobs', type=int, default=6); ap.add_argument('--metrics')
    a = ap.parse_args()
    qf = lib.EVAL / '题库.jsonl'
    if not qf.exists(): sys.exit('题库不存在，先运行 python eval/build.py')
    items = [json.loads(l) for l in qf.read_text().splitlines() if l.strip()]
    want = set(a.metrics.split(',')) if a.metrics else ({'M3', 'M4'} if a.offline else {'M1', 'M2', 'M3', 'M4', 'M5'})
    items = [i for i in items if i['metric'] in want]
    if a.limit:
        c = collections.Counter(); items = [i for i in items if (c.update([i['metric']]) or c[i['metric']] <= a.limit)]
    L = lib.lesson(); S = {s['id']: s for s in lib.segments(L)}
    b0 = None if a.offline else balance(); t0 = time.time()
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        preds = list(ex.map(lambda it: predict(it, L, S), items))
    with open(lib.EVAL / '预测.jsonl', 'w') as f:
        for p in preds: f.write(json.dumps(p, ensure_ascii=False) + '\n')
    print(f'predicted {len(preds)} items in {time.time() - t0:.0f}s', flush=True)
    sys.path.insert(0, str(lib.EVAL))
    import judge
    rc = judge.main(items, preds, b0, balance if not a.offline else None, offline=a.offline)
    sys.exit(rc)


if __name__ == '__main__':
    main()
