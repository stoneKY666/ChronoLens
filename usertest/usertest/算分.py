#!/usr/bin/env python3
"""汇总用户测试：正确率、用时与 SUS 可用性分数。

    python3 usertest/算分.py            # 打印汇总
    python3 usertest/算分.py --json     # 另写 usertest/汇总.json

读取同目录的 用户测试记录.csv 与 SUS_填写.csv（模板见本目录，编码 UTF-8/UTF-8-BOM 均可）。
SUS 计分沿用课程模板：奇数题得分 = 选项 − 1，偶数题得分 = 5 − 选项，10 题相加 × 2.5。
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
RECORDS = HERE / "用户测试记录.csv"
SUS = HERE / "SUS_填写.csv"


def read_csv(path: Path) -> list[dict]:
    if not path.is_file():
        print(f"[提示] 找不到 {path.name}，按空表处理", file=sys.stderr)
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        return [{k.strip(): (v or "").strip() for k, v in row.items() if k} for row in csv.DictReader(f)]


def pick(row: dict, *names: str) -> str:
    for n in names:
        if n in row:
            return row[n]
    return ""


def norm_version(v: str) -> str:
    v = (v or "").strip()
    if "基线" in v or "base" in v.lower():
        return "基线"
    if "系统" in v or "system" in v.lower():
        return "系统"
    return v or "系统"


def sus_score(answers: list[int]) -> float:
    if len(answers) != 10 or any(a < 1 or a > 5 for a in answers):
        raise ValueError("SUS 需要 10 个 1–5 的整数")
    total = sum(a - 1 if i % 2 == 0 else 5 - a for i, a in enumerate(answers))
    return total * 2.5


def summarize_records(rows: list[dict]) -> dict:
    recs = []
    for r in rows:
        who = pick(r, "被试编号")
        task = pick(r, "任务编号")
        if not who or not task:
            continue
        ok_raw = pick(r, "是否完成正确（1/0）", "是否完成正确")
        ok = 1 if ok_raw.strip().lower() in ("1", "1.0", "true", "是", "正确") else 0
        try:
            sec = float(pick(r, "用时（秒）", "用时").replace("s", "").strip())
        except ValueError:
            sec = None
        recs.append({"who": who, "task": task, "version": norm_version(pick(r, "使用的版本（系统/基线）", "使用的版本")),
                     "ok": ok, "sec": sec, "note": pick(r, "备注")})

    def stats(items: list[dict]) -> dict:
        n = len(items)
        if not n:
            return {"n": 0}
        correct = sum(i["ok"] for i in items)
        times_ok = [i["sec"] for i in items if i["sec"] is not None and i["ok"]]
        times_all = [i["sec"] for i in items if i["sec"] is not None]
        return {
            "n": n,
            "correct": correct,
            "accuracy": round(correct / n, 3),
            "mean_sec_correct": round(statistics.mean(times_ok), 1) if times_ok else None,
            "median_sec_correct": round(statistics.median(times_ok), 1) if times_ok else None,
            "mean_sec_all": round(statistics.mean(times_all), 1) if times_all else None,
        }

    by_version = defaultdict(list)
    by_task = defaultdict(list)
    by_version_task = defaultdict(list)
    for r in recs:
        by_version[r["version"]].append(r)
        by_task[r["task"]].append(r)
        by_version_task[(r["version"], r["task"])].append(r)

    return {
        "participants": sorted({r["who"] for r in recs}),
        "n_records": len(recs),
        "by_version": {v: stats(items) for v, items in sorted(by_version.items())},
        "by_task": {t: stats(items) for t, items in sorted(by_task.items())},
        "by_version_task": {f"{v}/{t}": stats(items) for (v, t), items in sorted(by_version_task.items())},
    }


def summarize_sus(rows: list[dict]) -> dict:
    rows_by_version = defaultdict(list)
    detail = []
    for r in rows:
        who = pick(r, "被试编号")
        if not who:
            continue
        try:
            answers = [int(float(pick(r, f"题{i}").strip())) for i in range(1, 11)]
            score = sus_score(answers)
        except (ValueError, TypeError):
            detail.append({"who": who, "version": norm_version(pick(r, "版本")), "valid": False,
                           "error": "10 题须为 1–5 的整数"})
            continue
        version = norm_version(pick(r, "版本"))
        rows_by_version[version].append(score)
        detail.append({"who": who, "version": version, "valid": True, "sus": score})

    def stats(vals: list[float]) -> dict:
        if not vals:
            return {"n": 0}
        return {
            "n": len(vals),
            "mean": round(statistics.mean(vals), 1),
            "sd": round(statistics.stdev(vals), 1) if len(vals) > 1 else None,
            "min": min(vals),
            "max": max(vals),
        }

    return {
        "n_rows": sum(1 for d in detail if d.get("valid")),
        "invalid_rows": sum(1 for d in detail if not d.get("valid")),
        "by_version": {v: stats(vals) for v, vals in sorted(rows_by_version.items())},
        "detail": detail,
    }


def render(rec: dict, sus: dict) -> str:
    lines = ["# 用户测试汇总", ""]
    lines.append(f"- 被试：{len(rec['participants'])} 人（{', '.join(rec['participants']) or '暂无'}）")
    lines.append(f"- 任务记录：{rec['n_records']} 条")
    if rec["by_version"]:
        lines += ["", "## 按版本（系统 / 基线）", "",
                  "| 版本 | 记录数 | 正确 | 正确率 | 平均用时(正确,秒) | 中位用时(正确,秒) | 平均用时(全部,秒) |",
                  "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
        for v, s in rec["by_version"].items():
            lines.append(f"| {v} | {s['n']} | {s['correct']} | {s['accuracy']:.1%} | {s.get('mean_sec_correct')} | {s.get('median_sec_correct')} | {s.get('mean_sec_all')} |")
    if rec["by_task"]:
        lines += ["", "## 按任务", "",
                  "| 任务 | 记录数 | 正确率 | 平均用时(正确,秒) |", "| --- | ---: | ---: | ---: |"]
        for t, s in rec["by_task"].items():
            lines.append(f"| {t} | {s['n']} | {s['accuracy']:.1%} | {s.get('mean_sec_correct')} |")
    if rec["by_version_task"]:
        lines += ["", "## 版本 × 任务", "",
                  "| 版本/任务 | 记录数 | 正确率 | 平均用时(正确,秒) |", "| --- | ---: | ---: | ---: |"]
        for k, s in rec["by_version_task"].items():
            lines.append(f"| {k} | {s['n']} | {s['accuracy']:.1%} | {s.get('mean_sec_correct')} |")

    lines += ["", "## SUS 可用性量表", ""]
    if sus["n_rows"]:
        lines += ["| 版本 | 人数 | 均分 | 标准差 | 最低 | 最高 |", "| --- | ---: | ---: | ---: | ---: | ---: |"]
        for v, s in sus["by_version"].items():
            lines.append(f"| {v} | {s['n']} | {s['mean']} | {s['sd']} | {s['min']} | {s['max']} |")
        if sus["invalid_rows"]:
            lines.append(f"\n> 有 {sus['invalid_rows']} 行 SUS 答案无效（需 10 个 1–5 的整数），未计入。")
    else:
        lines.append("暂无 SUS 数据。填写 `SUS_填写.csv` 后重新运行。")
    if not rec["n_records"]:
        lines += ["", "> 暂无任务记录。填写 `用户测试记录.csv` 后重新运行。"]
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--records", type=Path, default=RECORDS)
    ap.add_argument("--sus", type=Path, default=SUS)
    ap.add_argument("--json", action="store_true", help="同时写出 usertest/汇总.json")
    ap.add_argument("--out", type=Path, default=HERE / "汇总.json")
    args = ap.parse_args()

    rec = summarize_records(read_csv(args.records))
    sus = summarize_sus(read_csv(args.sus))
    text = render(rec, sus)
    print(text)
    if args.json:
        args.out.write_text(json.dumps({"records": rec, "sus": sus}, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"已写入 {args.out}")


if __name__ == "__main__":
    main()
