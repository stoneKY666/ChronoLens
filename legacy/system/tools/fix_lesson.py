#!/usr/bin/env python3
"""Apply source-verified corrections to the lesson text.

Found while checking anchors against 宋史:
  * 谥武穆 is 淳熙六年, not 淳熙五年
  * 追封鄂王 is 嘉定四年, not 嘉泰四年
  * 岳飞传 never says 绍兴十年; it says 「十年，金人攻拱、亳」
"""
import json

p = "legacy/system/data/lessons/yuefei.json"
d = json.load(open(p, encoding="utf-8"))

fix = {
    "C5":  {"text": "靖康元年春正月，金人南侵之势已成。", "anchor": "靖康元年春正月", "juan": "卷023·钦宗本纪"},
    "C6":  {"text": "二帝北迁，高宗即位后遥谢二帝。", "anchor": "遥谢二帝", "juan": "卷024·高宗本纪"},
    "C7":  {"text": "建炎元年五月，帝即位于南京应天府，改元建炎。", "anchor": "改元建炎", "juan": "卷024·高宗本纪"},
    "C15": {"text": "绍兴十年，金人攻拱、亳，岳飞奉命驰援。", "anchor": "金人攻拱、亳", "juan": "卷365·岳飞传"},
    "C16": {"text": "岳飞以轻骑驻郾城。", "anchor": "驻郾城", "juan": "卷365·岳飞传"},
    "C19": {"text": "进军朱仙镇，距汴京四十五里。", "anchor": "距汴京四十五里", "juan": "卷365·岳飞传"},
    "C28": {"text": "淳熙六年，谥武穆。", "anchor": "谥武穆", "juan": "卷365·岳飞传"},
    "C29": {"text": "嘉定四年，追封鄂王。", "anchor": "追封鄂王", "juan": "卷365·岳飞传"},
    "C1":  {"anchor": "字鹏举", "juan": "卷365·岳飞传"},
}

for cid, f in fix.items():
    c = d["claims"][cid]
    if "text" in f:
        c["text"] = f["text"]
    for cite in c["cites"]:
        if cite.get("kind") == "textual":
            cite["quote_anchor"] = f["anchor"]
            cite["juan"] = f["juan"]
            cite["quote"] = ""

beats = {b["cite"][0]: b for a in d["acts"] for b in a["beats"] if b.get("cite")}
if "C28" in beats:
    beats["C28"]["say"] = "淳熙六年，谥武穆。"
if "C29" in beats:
    beats["C29"]["say"] = "嘉定四年，追封鄂王。"
if "C15" in beats:
    beats["C15"]["say"] = "绍兴十年，金人攻拱、亳。机会来了。"
d["acts"][5]["years"] = [1162, 1211]

json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("lesson corrected")
