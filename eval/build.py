"""出题程序：一条命令重新生成 eval/题库.jsonl（ChronoLens 岳飞课，5 个指标，共 272 题）。

    python eval/build.py            # 需要 opencc-python-reimplemented（繁转简，用于从《宋史》取证）
    python eval/build.py --regen-paraphrases   # 重新让模型写 M4 的同义问法（默认复用 eval/data/m4_paraphrases.json）

标准答案都不来自被测系统：M1 取《宋史·岳飞传》原文，M4 的意图标签和越界题由出题人指定，M5 以原讲稿为准。
"""
import argparse, csv, json, re, sys
import lib

ap = argparse.ArgumentParser(); ap.add_argument('--regen-paraphrases', action='store_true')
a = ap.parse_args()
L = lib.lesson(); SEG = lib.segments(L)
items = []

# ---------- M1 史实准确：每段讲稿 vs《宋史·岳飞传》取证片段
from opencc import OpenCC
t2s = OpenCC('t2s').convert
raw = (lib.EVAL / 'data/songshi_365.txt').read_text()
sents = [s.strip() for s in re.split(r'(?<=[。！？])', raw) if len(s.strip()) > 3]
sents_s = [t2s(s) for s in sents]
big = lambda t: {t[i:i + 2] for i in range(len(t) - 1) if re.match(r'[\u4e00-\u9fff]{2}', t[i:i + 2])}
SB = [big(s) for s in sents_s]
for k, s in enumerate(SEG, 1):
    q = big(s['text'] + (s.get('citation') or {}).get('rawFact', ''))
    top = sorted(range(len(sents)), key=lambda i: -len(q & SB[i]))[:6]
    top = sorted(i for i in top if q & SB[i])
    items.append({'id': f'M1-{k:03d}', 'metric': 'M1', 'input': {'segment_id': s['id'], 'text': s['text']},
                  'gold': {'source': '《宋史》卷三百六十五·岳飞传（繁转简）', 'passages': [sents_s[i] for i in top]},
                  'gold_src': 'eval/data/songshi_365.txt#' + ','.join(map(str, top)), 'stratum': {'act': s['act']}})

# ---------- M2 引用支持：每段讲稿 vs 它自带的出处（问的是“系统给的出处是否撑得住这段话”）
for k, s in enumerate(SEG, 1):
    items.append({'id': f'M2-{k:03d}', 'metric': 'M2', 'input': {'segment_id': s['id']},
                  'gold': {'rule': '每条史实断言须由本段 citation.rawFact 或其高亮事件的描述直接支持'}, 'gold_src': 'rubric', 'stratum': {'act': s['act']}})

# ---------- M3 视图联动：讲稿提到的地点/人物，镜头与高亮是否跟上（确定性规则）
LOC = {l['id']: l for l in L['locations']}; PER = {n['id']: n for n in L['socialNetwork']['nodes']}
for k, s in enumerate(SEG, 1):
    locs = sorted(i for i, l in LOC.items() if l['name'] in s['text'])
    pers = sorted(i for i, n in PER.items() if n['name'] in s['text'])
    items.append({'id': f'M3-{k:03d}', 'metric': 'M3', 'input': {'segment_id': s['id']},
                  'gold': {'mentioned_locations': locs, 'mentioned_persons': pers}, 'gold_src': 'string match of lesson names in narration',
                  'stratum': {'act': s['act'], 'has_place': bool(locs), 'has_person': bool(pers)}})

# ---------- M4 中途问答：学生式提问 → 网页问答会落到哪条内容
para_f = lib.EVAL / 'data/m4_paraphrases.json'
if a.regen_paraphrases or not para_f.exists():
    para = {}
    for i, q in enumerate(L['questions']):
        out, _ = lib.chat([{'role': 'user', 'content': f'下面是高中生在历史课上可能问的一个问题：「{q["question"]}」。请写出 6 种意思相同、说法自然且彼此不同的问法（口语化，不要都用同样的关键词）。返回 JSON：{{"questions": [6 个问句]}}'}], temperature=0.7)
        para[str(i)] = out['questions'][:6]
    para_f.write_text(json.dumps(para, ensure_ascii=False, indent=1))
para = json.loads(para_f.read_text())
m4 = []
for i, q in enumerate(L['questions']):
    m4.append((q['question'], [f'preset:{i}'], 'preset_original'))
    m4 += [(p, [f'preset:{i}'], 'preset_paraphrase') for p in para[str(i)]]
for n in L['socialNetwork']['nodes']:
    m4.append((f'{n["name"]}是谁？', [f'node:{n["id"]}'], 'person'))
    if n['name'] != '岳飞':
        m4.append((f'{n["name"]}和岳飞是什么关系？', [f'node:{n["id"]}'], 'person_relation'))
for l in L['locations']:
    ev = [e['id'] for e in L['timelineEvents'] if e['locationId'] == l['id']]
    m4.append((f'{l["name"]}发生过什么？', [f'location:{l["id"]}'] + [f'event:{e}' for e in ev], 'place'))
for y in sorted({e['year'] for e in L['timelineEvents']}):
    m4.append((f'{y}年发生了什么？', [f'event:{e["id"]}' for e in L['timelineEvents'] if e['year'] == y], 'year'))
for q in ['李白是谁？', '唐朝为什么会灭亡？', '长安城有多少人口？', '郑和下西洋去了哪里？', '王安石变法是怎么回事？',
          '为什么要学历史？', '成吉思汗打到了哪里？', '清朝是哪一年灭亡的？', '苏轼写过哪些词？', '诸葛亮北伐成功了吗？']:
    m4.append((q, ['none'], 'out_of_scope'))
for k, (q, gold, kind) in enumerate(m4, 1):
    items.append({'id': f'M4-{k:03d}', 'metric': 'M4', 'input': {'question': q}, 'gold': {'accept': gold},
                  'gold_src': 'question writer' if kind != 'preset_paraphrase' else 'LLM paraphrase, to be human-checked', 'stratum': {'kind': kind}})

# ---------- M5 改稿保真：系统用 LLM 改写一段，事实边界是否守住
GOALS = ['改成面向初中生的口语讲解', '在不改变史实的前提下把这段压缩到原来的七成长度']
pick = SEG[::3][:20]
k = 0
for s in pick:
    for g in GOALS:
        k += 1
        items.append({'id': f'M5-{k:03d}', 'metric': 'M5', 'input': {'segment_id': s['id'], 'goal': g},
                      'gold': {'original': s['text'], 'evidence': (s.get('citation') or {}).get('rawFact', '')},
                      'gold_src': 'original narration (lesson.json)', 'stratum': {'goal': g}})

with open(lib.EVAL / '题库.jsonl', 'w') as f:
    for it in items: f.write(json.dumps(it, ensure_ascii=False) + '\n')
with open(lib.EVAL / '核对.csv', 'w', newline='', encoding='utf-8-sig') as f:   # gold that people should check: M1 passages, M4 labels
    w = csv.writer(f); w.writerow(['题号', '核对内容', '核对人A', '核对人B', '是否一致', '分歧说明', '裁决'])
    for it in items:
        if it['metric'] == 'M4' or it['metric'] == 'M1':
            what = it['input'].get('question') or it['input']['text']
            w.writerow([it['id'], what[:60], '', '', '', '', ''])
import collections
print('wrote', len(items), 'items', dict(collections.Counter(i['metric'] for i in items)))
