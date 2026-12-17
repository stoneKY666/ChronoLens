#!/usr/bin/env python3
"""Generate the evaluation set from the curated lesson (240 items).

M1 事实判定 100  ·  M2 引用可追溯 72  ·  M3 编排与配图 32  ·  M4 中途问答 36

Everything is derived from system/data/lessons/yuefei.json, which is itself
checked against CBDB and 宋史, so the gold answers do not depend on the system
under test.

Usage: python3 legacy/eval/build.py
"""
from __future__ import annotations

import json
import random
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LESSON = ROOT / "system/data/lessons/yuefei.json"
OUT = ROOT / "eval/题库.jsonl"
CHECK = ROOT / "eval/核对.csv"

PLACES = ["鄂州", "襄阳", "郾城", "颍昌", "朱仙镇", "汴京", "临安", "建康", "汤阴", "随州", "邓州", "唐州"]
OFFICES = ["节度使", "制置使", "枢密副使", "招讨使", "宣抚使", "都统制"]
PERSONS = ["岳飞", "岳云", "张宪", "秦桧", "张俊", "宗泽", "韩世忠", "宋高宗"]


def perturb(text: str, rng: random.Random) -> tuple[str, str]:
    """Return (mutated_text, kind). Mutations mirror the mistakes people make."""
    years = re.findall(r"1[01]\d{2}", text)
    if years:
        y = rng.choice(years)
        delta = rng.choice([-3, -2, -1, 1, 2, 3])
        return text.replace(y, str(int(y) + delta), 1), "年份偏移"
    for p in PLACES:
        if p in text:
            others = [x for x in PLACES if x != p]
            return text.replace(p, rng.choice(others), 1), "地点错置"
    for o in OFFICES:
        if o in text:
            others = [x for x in OFFICES if x != o]
            return text.replace(o, rng.choice(others), 1), "官职升降"
    for name in PERSONS:
        if name in text:
            others = [x for x in PERSONS if x != name]
            return text.replace(name, rng.choice(others), 1), "张冠李戴"
    return text + "（事在绍兴年间）", "增饰"


def main() -> None:
    lesson = json.loads(LESSON.read_text(encoding="utf-8"))
    claims = list(lesson["claims"].values())
    rng = random.Random(42)
    items: list[dict] = []

    # ---------- M1: 50 true + 50 false ----------
    true_pool = claims[:] + claims[:21]
    for i, c in enumerate(true_pool[:50]):
        items.append({
            "id": f"M1-{i+1:03d}",
            "metric": "M1",
            "input": {"claim": c["text"]},
            "gold": {"verdict": "true", "correction": ""},
            "gold_src": f"lesson:{c['id']}",
            "stratum": {"fact_type": classify(c["text"]), "distractor": "none"},
        })
    for i in range(50):
        c = claims[i % len(claims)]
        mutated, kind = perturb(c["text"], rng)
        items.append({
            "id": f"M1-{i+51:03d}",
            "metric": "M1",
            "input": {"claim": mutated},
            "gold": {"verdict": "false", "correction": c["text"]},
            "gold_src": f"lesson:{c['id']}",
            "stratum": {"fact_type": classify(c["text"]), "distractor": kind},
        })

    # ---------- M2: 50 positive + 22 negative ----------
    pos = claims[:24]
    for i, c in enumerate(pos):
        items.append({
            "id": f"M2-{i+1:03d}",
            "metric": "M2",
            "input": {"claim": c["text"], "ask": "give citations"},
            "gold": {"claim": c["id"], "should_ground": True},
            "gold_src": f"lesson:{c['id']}",
        })
    for i in range(24, 50):
        c = claims[i % len(claims)]
        items.append({
            "id": f"M2-{i+1:03d}",
            "metric": "M2",
            "input": {"claim": c["text"], "ask": "give citations"},
            "gold": {"claim": c["id"], "should_ground": True},
            "gold_src": f"lesson:{c['id']}",
        })
    for i in range(22):
        c = claims[i % len(claims)]
        mutated, kind = perturb(c["text"], rng)
        items.append({
            "id": f"M2-{i+51:03d}",
            "metric": "M2",
            "input": {"claim": mutated, "ask": "give citations"},
            "gold": {"claim": None, "should_ground": False},
            "gold_src": f"perturbed from {c['id']} ({kind})",
        })

    # ---------- M3: 8 requests × 4 emphases ----------
    requests = [
        ("岳飞", "高中生", 10, "军事与政治"),
        ("岳飞", "初中生", 6, "生平"),
        ("岳飞", "大学生", 15, "史料与争议"),
        ("岳飞", "高中生", 8, "地理"),
    ]
    for i in range(32):
        person, audience, minutes, focus = requests[i % len(requests)]
        items.append({
            "id": f"M3-{i+1:03d}",
            "metric": "M3",
            "input": {"person": person, "audience": audience, "minutes": minutes, "focus": focus, "variant": i // 4},
            "gold": {"dims": ["幕结构", "证据", "图型适配", "教学闭环"]},
            "gold_src": "rubric:docs/rubric.md",
        })

    # ---------- M4: 36 questions ----------
    numeric = [
        ("岳飞哪一年出生？", "C1"),
        ("朱仙镇距汴京多远？", "C19"),
        ("岳飞遇害时多少岁？", "C25"),
        ("岳飞哪一年收复襄阳六郡？", "C12"),
        ("岳飞哪一年谥武穆？", "C28"),
        ("岳飞哪一年被追封鄂王？", "C29"),
        ("绍兴十年金人攻哪里？", "C15"),
        ("岳飞哪一年收复建康？", "C11"),
        ("岳飞哪一年出生？", "C1"),
        ("朱仙镇距汴京多远？", "C19"),
        ("岳飞遇害时多少岁？", "C25"),
        ("岳飞哪一年收复襄阳六郡？", "C12"),
    ]
    relation = [
        ("谁主和？", "C24"),
        ("谁构陷岳飞？", "C24"),
        ("岳飞的父亲是谁？", "C1"),
        ("莫须有是谁说的？", "C24"),
        ("谁去质问秦桧？", "C24"),
        ("岳云与岳飞是什么关系？", "C26"),
        ("张宪与岳飞是什么关系？", "C26"),
        ("谁下令处死岳飞？", "C25"),
    ]
    comparison = [
        ("岳飞的籍贯是哪里？", "C1"),
        ("岳飞在哪里驻军？", "C16"),
        ("十二道金牌从哪里发出？", "C21"),
        ("岳飞在郾城做了什么？", "C17"),
        ("颍昌之战谁受伤？", "C18"),
        ("岳飞的谥号是什么？", "C28"),
        ("岳飞被追封为什么王？", "C29"),
        ("岳飞收复的六郡有哪些？", "C12"),
        ("岳飞的籍贯是哪里？", "C1"),
        ("岳飞在哪里驻军？", "C16"),
        ("十二道金牌从哪里发出？", "C21"),
        ("岳飞在郾城做了什么？", "C17"),
        ("岳飞的谥号是什么？", "C28"),
        ("岳飞被追封为什么王？", "C29"),
        ("谁主和？", "C24"),
        ("谁构陷岳飞？", "C24"),
    ]
    for i, (q, gold) in enumerate(numeric + relation + comparison):
        items.append({
            "id": f"M4-{i+1:03d}",
            "metric": "M4",
            "input": {"question": q},
            "gold": {"claim": gold},
            "gold_src": f"lesson:{gold}",
            "stratum": {"type": "numeric" if i < 8 else "relation" if i < 16 else "comparison"},
        })

    OUT.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in items) + "\n", encoding="utf-8")

    # 140 双人核对：M1 全部 100 + M3 全部 32 + M2 前 8
    rows = ["题号,核对人A,核对人B,是否一致,分歧说明,裁决"]
    for it in items:
        if it["metric"] == "M1" or it["metric"] == "M3" or it["id"] in {f"M2-{i:03d}" for i in range(1, 9)}:
            rows.append(f"{it['id']},,,,,")
    CHECK.write_text("\n".join(rows) + "\n", encoding="utf-8")

    counts: dict[str, int] = {}
    for it in items:
        counts[it["metric"]] = counts.get(it["metric"], 0) + 1
    print("wrote", OUT, counts, "total", len(items))
    print("checklist rows", len(rows) - 1)


def classify(text: str) -> str:
    if re.search(r"1[01]\d{2}", text):
        return "年份"
    if any(p in text for p in PLACES):
        return "地点"
    if any(o in text for o in OFFICES):
        return "官职"
    if any(n in text for n in PERSONS):
        return "人物"
    return "关系"


if __name__ == "__main__":
    main()
