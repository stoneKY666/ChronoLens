#!/usr/bin/env python3
"""一条命令跑评测：打开课件页面 → 记录学生看到的内容 → 出题 → 提问 → 打分，写 eval/结果.csv 和 eval/汇总.json。

    HISTFIG_SERVER=https://<服务地址> python system/run.py      # 完整流程（自签名证书再加 HISTFIG_INSECURE=1）
    python system/run.py --recorded                            # 不打开页面，用已有的题库和页面记录重新打分
    python system/run.py --offline                             # 不联网：检查题库和结果是否齐全，并由评审明细重算各项得分

各步骤也可以单独运行，见 eval/标准.md。评哪个页面、用哪个模型由 eval/config.json 决定；密钥放在仓库根目录的 .env。
H3 看截图，截图不入库，所以 --recorded 需要本机先跑过一次完整流程。
"""
import argparse, csv, json, os, pathlib, subprocess, sys
ROOT = pathlib.Path(__file__).resolve().parents[1]
EVAL = ROOT / 'eval'


def step(*cmd):
    print('▶', ' '.join(str(c).replace(str(ROOT) + '/', '') for c in cmd), flush=True)
    r = subprocess.run(list(map(str, cmd)), cwd=ROOT)
    if r.returncode: sys.exit(f'这一步失败（返回码 {r.returncode}），已停止。')


def offline():
    sys.path.insert(0, str(EVAL)); import judge
    items = [json.loads(l) for l in open(EVAL / '题库.jsonl')]; rows = list(csv.DictReader(open(EVAL / '结果.csv')))
    if {i['id'] for i in items} != {r['qid'] for r in rows}: sys.exit('题库.jsonl 与 结果.csv 的题号对不上，请重新打分。')
    S, saved = judge.from_saved(), json.loads((EVAL / '汇总.json').read_text())
    for m, v in S['metrics'].items():
        print(f"{m} {v['name']}  {v['mean']:.3f}  计分 {v['n']} 题  对照题 {v['control_checks']}")
    print('五项平均', S['overall_mean_of_metrics'], '｜正式题', S['items'], '｜用时合计', S['latency_s_total'], 's｜花费 ¥', S['cost_cny_total'])
    if S['metrics'] != saved['metrics']: sys.exit('重算结果与 汇总.json 不一致。')
    print('与 汇总.json 一致。')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(); g.add_argument('--recorded', action='store_true'); g.add_argument('--offline', action='store_true')
    ap.add_argument('--workers', default='4'); a = ap.parse_args()
    if a.offline: return offline()
    if not a.recorded:
        if '{HISTFIG_SERVER}' in json.loads((EVAL / 'config.json').read_text())['page_url'] and not os.environ.get('HISTFIG_SERVER'):
            sys.exit('请先设置 HISTFIG_SERVER（课件网站地址），或用 --recorded / --offline。')
        step('node', EVAL / 'observe.mjs', 'lessons')
        step(sys.executable, EVAL / 'build.py')          # 模型每次写的问题不同，所以出题后必须重新提问
        step('node', EVAL / 'observe.mjs', 'ask')
    step(sys.executable, EVAL / 'judge.py', '--workers', a.workers)


if __name__ == '__main__':
    main()
