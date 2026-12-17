#!/usr/bin/env python3
"""Expand every textual citation anchor into the real sentence from the source.

The lesson only stores a short anchor ("斫馬足").  This script finds it in the
downloaded 宋史 text, grows it to the surrounding sentence, and writes the
result back.  Anything the anchor cannot be found for is reported — that is the
first fact-check gate in the pipeline.

Usage: python3 legacy/system/tools/fill_quotes.py [--lesson legacy/system/data/lessons/yuefei.json]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import zhconv

TERMINATORS = "。！？；"


def load_texts(dirpath: Path) -> dict[str, str]:
    texts = {}
    for p in dirpath.glob("songshi_*.txt"):
        juan = str(int(p.stem.split("_")[1]))
        texts[juan] = p.read_text(encoding="utf-8")
    return texts


def sentence_around(text: str, idx: int, span: int, limit: int = 110) -> str:
    start = idx
    while start > 0 and text[start - 1] not in TERMINATORS:
        start -= 1
    end = idx + span
    while end < len(text) and text[end] not in TERMINATORS:
        end += 1
    if end < len(text):
        end += 1
    snippet = text[start:end].strip()
    if len(snippet) > limit:
        snippet = text[idx:end].strip()[:limit]
    return snippet


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lesson", default="legacy/system/data/lessons/yuefei.json")
    ap.add_argument("--texts", default="legacy/system/data/text")
    ap.add_argument("--report", default="legacy/system/data/text/quote_check.json")
    args = ap.parse_args()

    texts = load_texts(Path(args.texts))
    if not texts:
        raise SystemExit("no source texts; run fetch_text.py first")

    path = Path(args.lesson)
    lesson = json.loads(path.read_text(encoding="utf-8"))
    report = {"ok": [], "missing": [], "no_text": []}

    for cid, claim in lesson["claims"].items():
        for cite in claim["cites"]:
            if cite.get("kind") != "textual":
                continue
            anchor = cite.get("quote_anchor") or cite.get("quote")
            if not anchor:
                continue
            juan = re.sub(r"\D", "", cite.get("juan", ""))[:3]
            juan = str(int(juan)) if juan else ""
            text = texts.get(juan)
            if not text:
                report["no_text"].append({"claim": cid, "juan": cite.get("juan")})
                continue
            hay = zhconv.convert(text, "zh-cn")
            needle = zhconv.convert(anchor, "zh-cn")
            pos = hay.find(needle)
            if pos < 0:
                report["missing"].append({"claim": cid, "anchor": anchor, "juan": juan})
                continue
            # map the simplified offset back to the original string: both have
            # the same length because zhconv is a 1:1 character mapping here
            quote = sentence_around(text, pos, len(needle))
            cite["quote"] = quote
            cite["verified"] = True
            report["ok"].append({"claim": cid, "anchor": anchor, "quote": quote})

    path.write_text(json.dumps(lesson, ensure_ascii=False, indent=2), encoding="utf-8")
    Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"ok {len(report['ok'])}  missing {len(report['missing'])}  no_text {len(report['no_text'])}")
    for m in report["missing"]:
        print(f"  MISS {m['claim']}: {m['anchor']} (卷{m['juan']})", file=sys.stderr)
    for m in report["no_text"]:
        print(f"  NO TEXT {m['claim']}: {m['juan']}", file=sys.stderr)


if __name__ == "__main__":
    main()
