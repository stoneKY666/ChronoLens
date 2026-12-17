#!/usr/bin/env python3
"""Score a run. Never imports the system under test.

Input : eval/题库.jsonl + the prediction file written by legacy/system/run.py
Output: eval/结果.csv, eval/汇总.json

Usage: python3 legacy/eval/judge.py --pred eval/预测.jsonl
"""
from __future__ import annotations

import argparse
import json
import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXTS = ROOT / "system/data/text"


def norm(s: str) -> str:
    return re.sub(r"[的是了吗呢啊吧，。？、\s]", "", s or "")


def load_texts() -> dict[str, str]:
    return {str(int(p.stem.split("_")[1])): p.read_text(encoding="utf-8") for p in TEXTS.glob("songshi_*.txt")}


def grounded(cite: dict, texts: dict[str, str]) -> float:
    """1 = the citation exists and supports the claim, 0.5 = exists but weak, 0 = not traceable."""
    if cite.get("kind") == "structured":
        return 1.0 if cite.get("table") and cite.get("pk") else 0.0
    juan = re.sub(r"\D", "", cite.get("juan", ""))[:3]
    text = texts.get(str(int(juan))) if juan else None
    if not text:
        return 0.0
    quote = (cite.get("quote") or "").strip()
    if not quote:
        return 0.0
    return 1.0 if quote[:24] in text else 0.5


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--questions", default=str(ROOT / "eval/题库.jsonl"))
    ap.add_argument("--pred", default=str(ROOT / "eval/预测.jsonl"))
    ap.add_argument("--out", default=str(ROOT / "eval/结果.csv"))
    args = ap.parse_args()

    questions = [json.loads(l) for l in Path(args.questions).read_text(encoding="utf-8").splitlines() if l.strip()]
    if len({q["id"] for q in questions}) != len(questions):
        raise ValueError("题号重复，请检查题库")
    preds = {}
    p = Path(args.pred)
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                preds[row["id"]] = row

    texts = load_texts()
    rows = []
    agg: dict[str, list[float]] = {}

    for q in questions:
        pr = preds.get(q["id"], {})
        out = pr.get("output")
        score = 0.0
        detail = ""
        fail = ""

        if q["metric"] == "M1":
            gold = q["gold"]
            got = (out or {}).get("verdict")
            corr = norm((out or {}).get("correction", ""))
            if got == gold["verdict"]:
                score += 0.5
                if gold["verdict"] == "true" or corr == norm(gold["correction"]):
                    score += 0.5
                else:
                    fail = "判定对、纠正错"
            else:
                fail = f"判定错：{got}"
            detail = f"gold={gold['verdict']} got={got}"

        elif q["metric"] == "M2":
            cites = (out or {}).get("cites") or []
            should = q["gold"]["should_ground"]
            best = max((grounded(c, texts) for c in cites), default=0.0)
            if should:
                score = best
                if score < 0.5:
                    fail = "该引而未引"
            else:
                # 负例：给出可核验引用反而是错的
                score = 0.0 if best >= 0.5 else 1.0
                if best >= 0.5:
                    fail = "无源却引"
            detail = f"should_ground={should} best={best:.2f}"

        elif q["metric"] == "M3":
            o = out or {}
            acts = o.get("acts") or []
            dims = {
                "幕结构": 2 if 4 <= len(acts) <= 8 and all(a.get("beats", 0) >= 3 for a in acts) else 1 if acts else 0,
                "证据": 2 if acts and all(a.get("cites") for a in acts) else 1 if acts else 0,
                "图型适配": 2 if len({a.get("scene") for a in acts}) >= 3 else 1 if acts else 0,
                "教学闭环": 2 if acts and acts[0].get("beats", 0) >= 3 and acts[-1].get("beats", 0) >= 2 else 1 if acts else 0,
            }
            score = sum(dims.values()) / 8.0
            detail = json.dumps(dims, ensure_ascii=False)
            if score < 0.6:
                fail = "编排维度不足"

        elif q["metric"] == "M4":
            gold = q["gold"]["claim"]
            got = (out or {}).get("claim")
            score = 1.0 if got == gold else 0.0
            detail = f"gold={gold} got={got}"
            if score == 0:
                fail = "答非所问"

        agg.setdefault(q["metric"], []).append(score)
        rows.append({
            "qid": q["id"],
            "metric": q["metric"],
            "model": pr.get("model", "offline-rule"),
            "prompt_ver": pr.get("prompt_ver", "v1"),
            "cache_hit": pr.get("cache_hit", True),
            "score": round(score, 3),
            "sub_scores": detail,
            "latency_s": pr.get("latency_s", 0),
            "tokens_in": pr.get("tokens_in", 0),
            "tokens_out": pr.get("tokens_out", 0),
            "cost_cny": pr.get("cost_cny", 0),
            "fail_reason": fail,
        })

    out = Path(args.out)
    with out.open("w",encoding="utf-8",newline="") as file:
        writer=csv.DictWriter(file,fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    summary = {m: round(sum(v) / len(v), 4) for m, v in agg.items()}
    total = sum(sum(v) for v in agg.values()) / max(1, sum(len(v) for v in agg.values()))
    (ROOT / "eval/汇总.json").write_text(json.dumps({"by_metric": summary, "overall": round(total, 4), "n": len(rows)}, ensure_ascii=False, indent=2), encoding="utf-8")
    if len(rows)==240 and len(preds)==240:
        dashboard={"overall":round(total,4),"metrics":{},"model":rows[0]["model"],
                   "cost_cny":sum(r["cost_cny"] for r in rows)}
        for key,score in summary.items():
            failures=[{"qid":r["qid"],"reason":r["fail_reason"]} for r in rows
                      if r["metric"]==key and r["fail_reason"]]
            dashboard["metrics"][key]={"score":score,"n":len(agg[key]),"fails":failures[:3]}
        (ROOT/"system/web/public/data/eval.json").write_text(json.dumps(dashboard,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({"by_metric": summary, "overall": round(total, 4), "n": len(rows)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
