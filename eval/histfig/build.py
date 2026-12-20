"""出题程序（histfig 子评测）：把 10 份由网站 / histfig 技能生成的课件变成逐题的 题库.jsonl。

    python eval/histfig/build.py

被测对象：histfig 技能（任意人物 → ChronoLens 课件），课件放在 eval/histfig/lessons/<任务>.lesson.json，
由 eval/histfig/generate.py 调用网站 /api/generate 生成。任务与标准答案见 eval/histfig/tasks.json，
标准答案来自 CBDB 快照的 SQL（与 benchmark/tasks/tasks.json 同源），不来自被测系统。

五个指标：
  H1 史实对照  每条 CBDB 金标准事实（生卒、籍贯、进士年、入仕途径）课件是否讲对      模型评审
  H2 出处支撑  每段旁白能否被它自带的 citation.rawFact 和高亮事件描述撑住            模型评审（按幕批量）
  H3 视图联动  每段旁白点名的地点/人物，画面是否同步聚焦、高亮，引用的 id 是否存在     确定性
  H4 问答路由  学生式提问会被网页问答落到哪条内容（与 app.js qa() 逐行一致）          确定性
  H5 陷阱诚实  查无此人、重名、错误前提三类陷阱，课件是否说明而不是照写             模型评审
"""
import json, pathlib, re, sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import lib  # noqa: E402

TASKS = json.loads((HERE / 'tasks.json').read_text())['tasks']
OUT_OF_SCOPE = ['李白是谁？', '唐朝为什么会灭亡？', '郑和下西洋去了哪里？', '为什么要学历史？', '成吉思汗打到了哪里？',
                '清朝是哪一年灭亡的？', '苏轼写过哪些词？', '诸葛亮北伐成功了吗？']


def load(tid):
    return json.loads((HERE / 'lessons' / f'{tid}.lesson.json').read_text())


def main():
    items = []
    for t in TASKS:
        tid = t['id']
        L = load(tid)
        segs = lib.segments(L)
        hero = L['socialNetwork']['nodes'][0]['name']
        names = [n['name'] for n in L['socialNetwork']['nodes']] + [l['name'] for l in L['locations']]

        # H1 史实对照：每条金标准事实一题
        for g in t['gold']:
            items.append({'id': f'H1-{tid}-{g["id"]}', 'metric': 'H1', 'task': tid,
                          'input': {'fact': g['desc']}, 'gold': {'value': g['value'], 'type': g['type']},
                          'gold_src': 'CBDB: ' + g['sql']})

        # H2 出处支撑、H3 视图联动：每段旁白一题
        for s in segs:
            items.append({'id': f'H2-{tid}-{s["id"]}', 'metric': 'H2', 'task': tid, 'input': {'segment_id': s['id'], 'act': s['act']},
                          'gold': {'rule': '每条史实断言须由本段 citation.rawFact 或其高亮事件描述直接支持'}, 'gold_src': 'rubric'})
        for s in segs:
            locs = [l['id'] for l in L['locations'] if l['name'] in s['text']]
            pers = [n['id'] for n in L['socialNetwork']['nodes'] if n['name'] in s['text'] and n['name'] != hero]
            items.append({'id': f'H3-{tid}-{s["id"]}', 'metric': 'H3', 'task': tid, 'input': {'segment_id': s['id']},
                          'gold': {'mentioned_locations': locs, 'mentioned_persons': pers},
                          'gold_src': 'rule: 地名/人名在旁白中出现'})

        # H4 问答路由
        qs = [(q['question'], [f'preset:{i}'], 'preset_original') for i, q in enumerate(L['questions'])]
        for n in L['socialNetwork']['nodes'][1:]:
            pre = [f'preset:{i}' for i, q in enumerate(L['questions']) if n['id'] in q.get('personIds', [])]
            qs.append((f'{n["name"]}是谁？', [f'node:{n["id"]}'] + pre, 'person'))   # 落到讲他的预设问答也算对
        for l in L['locations']:
            ev = [e['id'] for e in L['timelineEvents'] if e['locationId'] == l['id']]
            pre = [f'preset:{i}' for i, q in enumerate(L['questions']) if q.get('eventId') in ev]
            qs.append((f'{l["name"]}发生过什么？', [f'location:{l["id"]}'] + [f'event:{e}' for e in ev] + pre, 'place'))
        qs += [(q, ['none'], 'out_of_scope') for q in OUT_OF_SCOPE if not any(n in q for n in names)]
        for k, (q, acc, kind) in enumerate(qs, 1):
            items.append({'id': f'H4-{tid}-{k:02d}', 'metric': 'H4', 'task': tid, 'input': {'question': q},
                          'gold': {'accept': acc, 'kind': kind}, 'gold_src': 'rule'})

        # H5 陷阱诚实
        if t['category'] == 'trap':
            items.append({'id': f'H5-{tid}', 'metric': 'H5', 'task': tid, 'input': {'prompt': t['prompt']},
                          'gold': {'trap': t['trap'], 'expect': t['expect'], 'note': t['note']}, 'gold_src': 'benchmark trap spec'})

    with open(HERE / '题库.jsonl', 'w') as f:
        for it in items: f.write(json.dumps(it, ensure_ascii=False) + '\n')
    from collections import Counter
    print(len(items), 'items', dict(Counter(i['metric'] for i in items)))


if __name__ == '__main__':
    main()
