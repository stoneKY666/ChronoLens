#!/usr/bin/env python3
"""One command runs the whole evaluation set.

    python legacy/system/run.py              # 全量：240 题，离线规则模型
    python legacy/system/run.py --limit 20   # 冒烟
    python legacy/system/run.py --live       # 接 live 模型（需要 LLM_BASE_URL / LLM_API_KEY）

Predictions are written to legacy/eval/预测.jsonl, then legacy/eval/judge.py scores them into
legacy/eval/结果.csv. Exit code is non-zero if the judge fails, so CI/self-check can
gate on it.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from system.app import core  # noqa: E402


def predict(item: dict, live: bool = False) -> dict:
    t0 = time.perf_counter()
    out: dict = {}
    if item["metric"] == "M1":
        out = core.verify_claim(item["input"]["claim"])
    elif item["metric"] == "M2":
        out = {"cites": core.cite_for(item["input"]["claim"])}
    elif item["metric"] == "M3":
        out = core.compose(item["input"])
    elif item["metric"] == "M4":
        out = core.answer(item["input"]["question"])
    return {
        "id": item["id"],
        "output": out,
        "model": "live" if live else "offline-rule",
        "prompt_ver": "v1",
        "cache_hit": not live,
        "latency_s": round(time.perf_counter() - t0, 3),
        "tokens_in": 0,
        "tokens_out": 0,
        "cost_cny": 0,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--questions", default=str(ROOT / "eval/题库.jsonl"))
    ap.add_argument("--pred", default=str(ROOT / "legacy/eval/预测.jsonl"))
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--live", action="store_true")
    args = ap.parse_args()

    qpath = Path(args.questions)
    if not qpath.exists():
        print("题库不存在，先运行 python legacy/eval/build.py", file=sys.stderr)
        sys.exit(2)

    items = [json.loads(l) for l in qpath.read_text(encoding="utf-8").splitlines() if l.strip()]
    if args.limit:
        items = items[: args.limit]

    started = time.perf_counter()
    rows = [predict(it, args.live) for it in items]
    Path(args.pred).write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    elapsed = time.perf_counter() - started
    print(f"predictions {len(rows)} in {elapsed:.2f}s -> {args.pred}")

    import subprocess

    rc = subprocess.call([sys.executable, str(ROOT / "legacy/eval/judge.py"), "--questions", str(qpath), "--pred", args.pred])
    sys.exit(rc)


if __name__ == "__main__":
    main()
