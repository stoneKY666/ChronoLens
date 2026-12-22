"""生成被测课件：把 tasks.json 里每个任务的 prompt 发给 histfig 网站服务，保存 lesson.json 与 job.json。

    HISTFIG_SERVER=https://<服务地址> python eval/generate.py [--only p01,t03]

服务接口见 system/server.py：POST /api/generate {"prompt": ...} → job；GET /api/jobs/<id> 轮询；
GET /lessons/<id>/lesson.json 取课件。耗时写入 lessons/timing.csv。已存在的课件不会重新生成（加 --force 重做）。
"""
import argparse, csv, json, os, pathlib, ssl, time, urllib.request

HERE = pathlib.Path(__file__).resolve().parent
OUT = ((HERE / os.environ['EVAL_DATA']).resolve() if os.environ.get('EVAL_DATA') else HERE) / 'lessons'   # EVAL_DATA 见 build.py


def call(url, data=None):
    ctx = ssl.create_default_context()
    if url.startswith('http://'): ctx = None
    if os.environ.get('HISTFIG_INSECURE'): ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE   # 自签名证书时使用
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data else None, headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=60, context=ctx) as r: return json.load(r)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--only'); ap.add_argument('--force', action='store_true')
    a = ap.parse_args()
    base = os.environ['HISTFIG_SERVER'].rstrip('/')
    tasks = json.loads((HERE / 'tasks.json').read_text())['tasks']
    if a.only: tasks = [t for t in tasks if t['id'] in a.only.split(',')]
    OUT.mkdir(parents=True, exist_ok=True)
    tf = OUT / 'timing.csv'
    rows = {r['task_id']: r for r in csv.DictReader(open(tf))} if tf.exists() else {}
    for t in tasks:
        if (OUT / f"{t['id']}.lesson.json").exists() and not a.force: continue
        t0 = time.time(); job = call(base + '/api/generate', {'prompt': t['prompt']})
        while job.get('status') in ('queued', 'running'):
            time.sleep(5); job = call(f"{base}/api/jobs/{job['id']}")
        if job.get('html'):                    # 新版还会给出 needs_review / incomplete：页面照样生成，学生照样能看
            (OUT / f"{t['id']}.lesson.json").write_text(json.dumps(call(f"{base}/lessons/{job['id']}/lesson.json"), ensure_ascii=False))
        (OUT / f"{t['id']}.job.json").write_text(json.dumps(job, ensure_ascii=False))
        rows[t['id']] = {'task_id': t['id'], 'prompt': t['prompt'], 'job_id': job.get('id'), 'status': job.get('status'), 'seconds': round(time.time() - t0, 1)}
        print(t['id'], job.get('status'), rows[t['id']]['seconds'], flush=True)
    with open(tf, 'w', newline='') as f:
        w = csv.DictWriter(f, ['task_id', 'prompt', 'job_id', 'status', 'seconds']); w.writeheader(); w.writerows(rows.values())


if __name__ == '__main__':
    main()
