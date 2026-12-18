#!/usr/bin/env python3
"""histfig: generate a ChronoLens-style single-file HTML lesson for any historical figure.

    python histfig.py "王安石" --out outputs/wanganshi
    python histfig.py check

The script does everything: optional CBDB lookup, DeepSeek (OpenAI-compatible)
outline + per-act narration, deterministic compile, validation and HTML bundle.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import os
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
REPO = SKILL.parent
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True

import bundle  # noqa: E402
import cbdb  # noqa: E402
import compiler  # noqa: E402
import deepseek  # noqa: E402

SYSTEM = "你是严谨的高中历史老师，也是史镜 ChronoLens 交互课的课程设计者。只输出一个 JSON 对象，不要输出解释或 Markdown 代码围栏。"
PROMPT_VERSION = "histfig-1"

HELP = """用法：
  python histfig.py "历史人物姓名" --out 新目录 [选项]
  python histfig.py rebuild --storyboard storyboard.json --out 新目录
  python histfig.py check

常用选项：
  --person-id N    指定 CBDB 人物编号（重名时用）
  --db PATH        指定 CBDB 数据库路径（默认 legacy/system/data/cbdb.sqlite3）
  --no-cbdb        不查 CBDB，直接用模型知识
  --minutes 10     课程总时长（分钟），默认 10
  --model NAME     覆盖默认模型（默认 deepseek-v4-pro）
  --base-url URL   覆盖接口地址（默认 https://api.deepseek.com）
  --audio auto     音频：auto（Kokoro 优先，浏览器 TTS 降级）/ tts / browser
  --speed 0.95     Kokoro 语速
"""

OUTLINE_SCHEMA = """{
  "title": "课程标题",
  "subject": "朝代或主题",
  "audience": "高中生",
  "years": [起始年, 结束年],
  "summary": "一句话导语",
  "source": "主要史料名称",
  "sourceUrl": "史料链接（可留空）",
  "hero": {"name": "主角姓名", "altName": "字或号", "nativePlace": "籍贯", "role": "身份", "description": "两三句人物简介", "activeYears": [生年, 卒年]},
  "people": [{"name": "姓名", "role": "身份", "relation": "与主角关系", "description": "一两句简介", "activeYears": [起始年, 结束年], "color": "blue|orange|green|gray"}],
  "locations": [{"name": "古地名", "modern": "今地名", "lon": 经度数字, "lat": 纬度数字}],
  "events": [{"year": 年份, "name": "事件名", "location": "地点名", "index": -5到5的整数, "color": "blue|orange|green|gray", "office": "身份或官职", "description": "一两句说明", "people": ["相关人物姓名"]}],
  "routes": [{"from": "地点名", "to": "地点名", "event": "事件名", "type": "advance|return|early|transfer", "bend": 0.1}],
  "macros": [{"start": 起始年, "end": 结束年, "name": "阶段名", "abbr": "短名", "compact": "更短名", "description": "一句说明", "color": "blue|orange|green|gray"}],
  "acts": [{"title": "幕标题", "category": "两到六字的幕类", "fullTitle": "完整幕名", "summary": "本幕 1 到 2 句要点"}],
  "questions": [{"question": "学生可能问的问题", "pattern": "中文关键词，用|分隔", "answer": "两三句回答", "event": "关联事件名", "macros": ["关联阶段名"], "people": ["关联人物姓名"]}],
  "quotes": [{"line": "相关诗句或史料摘句", "title": "出处"}, {"line": "另一条摘句", "title": "出处"}],
  "ui": {"mapTitle": "地图标题", "mapLegend": ["推进", "回程", "早年", "关键地"], "timelineTitle": "时间轴标题", "timelineLegend": ["早年", "升迁", "治绩", "变故"], "networkLegend": ["师友", "亲属同袍", "政敌"], "indexLabel": "指数名称", "axisNote": "年轴说明", "sourceLabel": "出处按钮文字"}
}"""


def outline_prompt(name: str, cbdb_info: dict, minutes: float, audience: str = "高中生", topic: str | None = None) -> str:
    ref = cbdb_info.get("compact") if cbdb_info and cbdb_info.get("matched") else ""
    ref_block = f"\n\n参考资料（CBDB，优先采用）：\n{ref}" if ref else "\n\n（没有可用的 CBDB 参考资料，请依据可靠史实写作，不确定处注明。）"
    subject_text = (topic or name).strip()
    return f"""请为历史主题「{subject_text}」设计一堂约 {minutes} 分钟的交互课大纲，听课对象是{audience}。课程在网页里展示：左侧逐句讲稿、中间历史地图沙盘与生平时间轴、右侧人物关系网与史料检视。

输出一个 JSON 对象，字段如下：
{OUTLINE_SCHEMA}

要求：
1. 共 5 幕，按时间或逻辑顺序覆盖人物一生；acts 只写幕标题和 summary（旁白稍后单独生成）。
2. 地点 8 到 12 个，用今地近似经纬度（东经、北纬为正），覆盖人物主要活动区域；events 的 location、routes 的 from/to 必须与 locations 的 name 完全一致，每个地点至少出现在一个事件里。
3. 事件 14 到 18 个，按年份升序；index 为 -5 到 5 的整数（越高表示生平越顺遂/成就越大），color 取 blue（推进/升迁）、orange（转折/变故）、green（治绩/文化）、gray（早年/背景）。
4. 人物 4 到 8 个（不含 hero），每人至少出现在一个事件里；relation 写与主角的关系（如 君臣、政敌、师友、亲属）。
5. 路线 8 到 12 条；type：advance 为推进，return 为返回/离任（event 填出发地对应的事件），early 为早年足迹，transfer 为调任。
6. 背景阶段 macros 5 到 8 个，覆盖 years 范围。
7. 问题 questions 4 个；pattern 只用中文关键词和竖线，不要用正则特殊符号。
8. quotes 2 条，与该人物相关的诗文或史料原文。
9. 只写有把握的史实；年份不确定可写最合理年份并在 description 中说明；不要编造引文。
10. 如果提供了 CBDB 参考资料，优先采用其中的生卒年、籍贯、任官、地点和关系；冲突时以参考资料为准。
11. 任官、拜相、贬谪等事件的年份和官职名称必须采用 CBDB 参考资料中的记录；没有记录的再依据通行史实，不要凭记忆改动。{ref_block}"""


def act_prompt(name: str, outline: dict, idx: int, cbdb_info: dict, audience: str = "高中生") -> str:
    acts = outline.get("acts") or []
    act = acts[idx] if idx < len(acts) and isinstance(acts[idx], dict) else {}
    total = len(acts)
    locs = [str(x.get("name")) for x in (outline.get("locations") or []) if isinstance(x, dict) and x.get("name")]
    people = [str(outline.get("hero", {}).get("name"))] if isinstance(outline.get("hero"), dict) else []
    people += [str(x.get("name")) for x in (outline.get("people") or []) if isinstance(x, dict) and x.get("name")]
    ev_lines = []
    for e in outline.get("events") or []:
        if isinstance(e, dict) and e.get("name"):
            desc = str(e.get("description") or "")[:40]
            ev_lines.append(f"- {e.get('name')}（{e.get('year')}，{e.get('location')}）{desc}")
    prev_s = acts[idx - 1].get("summary", "") if idx > 0 and isinstance(acts[idx - 1], dict) else "无"
    next_s = acts[idx + 1].get("summary", "") if idx + 1 < total and isinstance(acts[idx + 1], dict) else "无"
    ref = cbdb_info.get("compact") if cbdb_info and cbdb_info.get("matched") else ""
    years = outline.get("years") if isinstance(outline.get("years"), list) else []
    year_txt = f"{years[0]}–{years[-1]}" if len(years) == 2 else ""
    ref_block = f"\n参考资料（CBDB）：\n{ref}\n" if ref else ""
    return f"""人物：{name}（{year_txt}）
听课对象：{audience}
课程标题：{outline.get('title', '')}
第 {idx + 1} 幕（共 {total} 幕）：{act.get('title', '')}（{act.get('category', '')}）
本幕要点：{act.get('summary', '')}
上一幕：{prev_s}
下一幕：{next_s}

可用地点（必须原样使用）：{'、'.join(locs)}
可用事件（name / year / location）：
{chr(10).join(ev_lines)}
可用人物（必须原样使用）：{'、'.join(people)}
{ref_block}
请写第 {idx + 1} 幕的 10 到 11 段旁白，按时间或逻辑顺序推进，讲清本幕要点。只输出 JSON：
{{"segments": [{{"text": "旁白", "focus": "地点名", "events": ["事件名"], "people": ["人物名"], "rawFact": "本段依据的史实一句话"}}]}}

要求：
1. 每段 25 到 60 字，简体中文口语短句，像老师在课堂上讲；可以设问，但不要虚构对话或引文。
2. 每段必须有 1 个 focus（从可用地点选）、至少 1 个 events（从可用事件选）、0 到 4 个 people（从可用人物选）；名称必须与上面完全一致。
3. 全幕不要重复上一幕或下一幕内容；年份、地名、人物与事件表一致。
4. rawFact 用一句话说明本段依据（可参考 CBDB 或常见史料）。
5. 只输出 JSON，不要解释。"""


def _segments_from(obj) -> list:
    if isinstance(obj, list):
        return obj
    if isinstance(obj, dict):
        if isinstance(obj.get("segments"), list):
            return obj["segments"]
        if "text" in obj:
            return [obj]
    return []


def _ask_json(messages: list[dict], *, model=None, base_url=None, repair_hint: str = "", validate=None):
    """One model call with one automatic repair retry. Returns (parsed, raw_text, meta, calls)."""
    calls = []
    last_raw = ""
    last_err = ""
    msgs = list(messages)
    for attempt in range(2):
        raw, meta = deepseek.chat(msgs, model=model, base_url=base_url)
        calls.append(meta)
        last_raw = raw
        try:
            obj = deepseek.parse_json(raw)
            if validate is not None:
                validate(obj)
            return obj, raw, meta, calls
        except Exception as exc:  # noqa: BLE001
            last_err = str(exc)
            if attempt == 0:
                msgs = messages + [
                    {"role": "assistant", "content": raw[:12000]},
                    {"role": "user", "content": f"上一次输出无法使用：{last_err}。{repair_hint} 请只返回修正后的完整 JSON 对象，不要解释。"},
                ]
    raise RuntimeError(f"模型输出无法解析（{last_err}）")


def _check_outline(obj) -> None:
    if not isinstance(obj, dict):
        raise ValueError("需要 JSON 对象")
    for key in ("title", "acts", "events", "locations", "hero"):
        if not obj.get(key):
            raise ValueError(f"缺少字段 {key}")
    if not isinstance(obj.get("acts"), list) or len(obj["acts"]) < 1:
        raise ValueError("acts 需要非空数组")
    if not isinstance(obj.get("locations"), list) or len(obj["locations"]) < 1:
        raise ValueError("locations 需要非空数组")
    if not isinstance(obj.get("events"), list) or len(obj["events"]) < 1:
        raise ValueError("events 需要非空数组")


def _check_segments(obj) -> None:
    segs = _segments_from(obj)
    if not segs:
        raise ValueError("需要非空的 segments 数组")
    good = [s for s in segs if isinstance(s, dict) and isinstance(s.get("text"), str) and s["text"].strip()]
    if len(good) < 5:
        raise ValueError("每幕需要 10 到 11 段旁白，当前有效段落太少")


def _compact_outline(outline: dict) -> dict:
    """Trim an outline for prompts/storyboard storage."""
    keep = {}
    for k in ("title", "subject", "audience", "years", "summary", "source", "sourceUrl", "hero", "people",
              "locations", "events", "routes", "macros", "acts", "questions", "quotes", "ui"):
        if k in outline:
            keep[k] = outline[k]
    return keep


def generate(name: str, out: str, *, person_id=None, db=None, no_cbdb=False, minutes: float = 10,
             model=None, base_url=None, audio: str = "auto", speed: float = 0.95, cache=None,
             audience: str | None = None, topic: str | None = None, request: str | None = None,
             progress=None) -> dict:
    t0 = time.time()
    name = (name or "").strip()
    if not name:
        raise ValueError("请提供历史人物姓名或课题")
    topic = (topic or name).strip()
    request = (request or topic).strip()
    audience = (audience or "").strip() or "高中生"
    out_path = Path(out).expanduser().resolve()
    if out_path.exists():
        raise FileExistsError(f"目标目录已存在，请选用新目录：{out_path}")

    def emit(stage: str, message: str, **extra):
        if progress is not None:
            try:
                progress(stage, message, **extra)
            except Exception:
                pass

    emit("parse", f"解析请求：{topic}")
    cfg = deepseek.config()
    if not cfg["api_key"]:
        raise RuntimeError("未配置 API 密钥：请设置 DEEPSEEK_API_KEY 环境变量，或写入 ~/.config/histfig/.env")

    info = {"available": False, "matched": False, "ambiguous": False, "candidates": []}
    if not no_cbdb:
        emit("cbdb", f"在 CBDB 中检索「{name}」…")
        info = cbdb.lookup(name, db=db, person_id=person_id)
        if not info.get("matched") and not info.get("available"):
            print(f"[histfig] {info.get('reason', 'CBDB 不可用')}，改用模型知识", file=sys.stderr)
            emit("cbdb", f"{info.get('reason', 'CBDB 不可用')}，改用模型知识")
        elif not info.get("matched"):
            print(f"[histfig] {info.get('reason', 'CBDB 未匹配')}，改用模型知识", file=sys.stderr)
            emit("cbdb", f"{info.get('reason', 'CBDB 未匹配')}，改用模型知识")
        else:
            p = info["person"]
            emit("cbdb", f"命中 {p['name']}（{p['birth'] or '?'}–{p['death'] or '?'}，{p['dynasty'] or '历史人物'}），任官 {len(info.get('postings', []))} 条、地点 {len(info.get('places', []))} 个")
            if info.get("ambiguous"):
                print(f"[histfig] CBDB 有多个同名人物，采用 {p['name']} (id={p['id']})", file=sys.stderr)

    model_label = model or cfg["model"]
    prompts = []
    raw_log = {"model": model_label, "base_url": base_url or cfg["base_url"], "prompt_version": PROMPT_VERSION}

    # ---- Stage A: outline
    emit("outline", "生成课程大纲与分幕结构…")
    p_outline = outline_prompt(name, info, minutes, audience=audience, topic=topic)
    prompts.append("=== 大纲提示 ===\n" + p_outline)
    outline, raw_a, meta_a, calls_a = _ask_json(
        [{"role": "system", "content": SYSTEM}, {"role": "user", "content": p_outline}],
        model=model, base_url=base_url,
        repair_hint="字段必须包括 title、hero、people、locations、events、routes、macros、acts、questions、quotes。",
        validate=_check_outline,
    )
    raw_log["outline"] = {"content": raw_a, "meta": meta_a}
    usage = {"prompt_tokens": 0, "completion_tokens": 0, "calls": 0}

    def add_usage(meta):
        u = meta.get("usage") or {}
        usage["prompt_tokens"] += int(u.get("prompt_tokens") or 0)
        usage["completion_tokens"] += int(u.get("completion_tokens") or 0)
        usage["calls"] += 1

    for m in calls_a:
        add_usage(m)

    acts = outline.get("acts") or []
    emit("outline", f"大纲完成：《{outline.get('title', '')}》，{len(acts)} 幕、{len(outline.get('events') or [])} 个事件、{len(outline.get('locations') or [])} 个地点",
         done=1, total=1)

    # ---- Stage B: narration per act (bounded concurrency)
    emit("acts", f"分幕生成 {len(acts)} 幕讲稿…", done=0, total=len(acts))

    def one_act(idx: int):
        p = act_prompt(name, outline, idx, info, audience=audience)
        obj, raw, meta, calls = _ask_json(
            [{"role": "system", "content": SYSTEM}, {"role": "user", "content": p}],
            model=model, base_url=base_url,
            repair_hint="返回格式必须是 {\"segments\": [{\"text\": ..., \"focus\": ..., \"events\": [...], \"people\": [...], \"rawFact\": ...}]}，共 10 到 11 段。",
            validate=_check_segments,
        )
        emit("acts", f"第 {idx + 1} 幕讲稿完成（{len(_segments_from(obj))} 段）", done=idx + 1, total=len(acts), act=idx + 1)
        return idx, _segments_from(obj), p, raw, meta, calls

    act_results = []
    with cf.ThreadPoolExecutor(max_workers=min(3, max(1, len(acts)))) as ex:
        futures = [ex.submit(one_act, i) for i in range(len(acts))]
        for fut in futures:
            idx, segs, p, raw, meta, calls = fut.result()
            for m in calls:
                add_usage(m)
            act_results.append((idx, segs, p, raw, meta))
    act_results.sort(key=lambda x: x[0])
    act_segments = [None] * len(acts)
    raw_acts = []
    for idx, segs, p, raw, meta in act_results:
        act_segments[idx] = segs
        prompts.append(f"=== 第 {idx + 1} 幕提示 ===\n" + p)
        raw_acts.append({"act": idx + 1, "content": raw, "meta": meta})
    raw_log["acts"] = raw_acts
    raw_log["usage"] = usage

    # ---- compile + validate + bundle
    emit("compile", "编译课程数据并校验…")
    lesson, ui = compiler.compile_lesson(outline, act_segments, info, request=request, minutes=minutes,
                                         model_label=model_label, audience=audience)
    n_seg = sum(len(a["narrationSegments"]) for a in lesson["acts"])
    emit("compile", f"课程数据校验通过：{len(lesson['acts'])} 幕、{n_seg} 段、{minutes:g} 分钟")
    storyboard = {
        "request": request,
        "topic": topic,
        "audience": audience,
        "generator": {"method": "DeepSeek OpenAI-compatible chat", "model": model_label, "prompt_version": PROMPT_VERSION},
        "grounding": "cbdb" if info.get("matched") else "model-only",
        "cbdb": {k: info.get(k) for k in ("matched", "ambiguous", "candidates", "person", "places")} if info.get("matched") else {"matched": False},
        "minutes": minutes,
        "outline": _compact_outline(outline),
        "acts": [{"title": a.get("title"), "category": a.get("category"), "segments": segs} for a, segs in zip(acts, act_segments)],
        "ui": ui,
    }
    emit("bundle", "打包单文件交互课件…")
    result = bundle.build_html(
        lesson, ui, out_path, storyboard=storyboard, prompt_text="\n\n".join(prompts), raw_response=raw_log,
        audio=audio, speed=speed, cache_dir=cache,
    )
    result.update({
        "title": lesson["meta"]["title"],
        "acts": len(lesson["acts"]),
        "segments": n_seg,
        "duration_ms": lesson["meta"]["durationMs"],
        "grounding": storyboard["grounding"],
        "model": model_label,
        "usage": usage,
        "seconds": round(time.time() - t0, 1),
    })
    emit("done", "课件已生成", title=result["title"])
    return result


def rebuild(storyboard_path: str, out: str, *, audio: str = "auto", speed: float = 0.95,
            cache=None, minutes: float | None = None) -> dict:
    """Recompile and re-bundle from an existing storyboard.json (no model calls)."""
    sb = json.loads(Path(storyboard_path).read_text(encoding="utf-8"))
    outline = sb.get("outline")
    if not isinstance(outline, dict):
        raise ValueError("storyboard.json 缺少 outline")
    acts = sb.get("acts") or []
    act_segments = [a.get("segments", []) if isinstance(a, dict) else a for a in acts]
    info = sb.get("cbdb") if isinstance(sb.get("cbdb"), dict) else {}
    if not info.get("matched"):
        info = {"matched": False}
    else:
        info = dict(info)
        info.setdefault("places", [])
    gen = sb.get("generator") or {}
    model_label = gen.get("model") or "DeepSeek"
    mins = float(minutes if minutes is not None else (sb.get("minutes") or 10))
    request = sb.get("request") or outline.get("title") or ""
    lesson, ui = compiler.compile_lesson(outline, act_segments, info, request=request, minutes=mins,
                                         model_label=model_label, audience=sb.get("audience"))
    return bundle.build_html(lesson, ui, out, storyboard=sb, audio=audio, speed=speed, cache_dir=cache)


def check() -> dict:
    cfg = deepseek.config()
    template_files = ["index.html", "app.js", "sandbox.js", "style.css", "bundle.cjs", "compile.cjs", "validate.cjs", "terrain.webp"]
    db = cbdb.find_db()
    try:
        import importlib.util
        kokoro_deps = all(importlib.util.find_spec(m) is not None for m in ("sherpa_onnx", "numpy", "scipy", "lameenc"))
    except Exception:
        kokoro_deps = False
    report = {
        "python": sys.version.split()[0],
        "node": shutil.which("node") or None,
        "template": str(bundle.TEMPLATE),
        "template_ok": bundle.TEMPLATE.is_dir() and all((bundle.TEMPLATE / f).is_file() for f in template_files),
        "cbdb": str(db) if db else None,
        "cbdb_ok": bool(db),
        "base_url": cfg["base_url"],
        "model": cfg["model"],
        "thinking": cfg["thinking"],
        "max_tokens": cfg["max_tokens"],
        "api_key_configured": bool(cfg["api_key"]),
        "kokoro_model": (bundle.KOKORO_ROOT / "assets" / "model" / "model.int8.onnx").is_file(),
        "kokoro_deps": kokoro_deps,
        "audio_fallback": "kokoro" if ((bundle.KOKORO_ROOT / "assets" / "model" / "model.int8.onnx").is_file() and kokoro_deps) else "browser-tts",
    }
    return report


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        print(HELP)
        return 0
    if argv[0] == "check":
        print(json.dumps(check(), ensure_ascii=False, indent=2))
        return 0
    if argv[0] == "rebuild":
        rp = argparse.ArgumentParser(prog="histfig.py rebuild")
        rp.add_argument("--storyboard", required=True)
        rp.add_argument("--out", required=True)
        rp.add_argument("--minutes", type=float)
        rp.add_argument("--audio", choices=["auto", "tts", "browser"], default="auto")
        rp.add_argument("--speed", type=float, default=0.95)
        rp.add_argument("--cache", type=Path)
        ra = rp.parse_args(argv[1:])
        try:
            result = rebuild(ra.storyboard, ra.out, audio=ra.audio, speed=ra.speed, cache=ra.cache, minutes=ra.minutes)
        except (ValueError, RuntimeError, FileExistsError, OSError) as exc:
            print(f"histfig: {exc}", file=sys.stderr)
            return 1
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    ap = argparse.ArgumentParser(prog="histfig.py", add_help=True)
    ap.add_argument("person")
    ap.add_argument("--out", required=True)
    ap.add_argument("--person-id", type=int)
    ap.add_argument("--db")
    ap.add_argument("--no-cbdb", action="store_true")
    ap.add_argument("--minutes", type=float, default=10)
    ap.add_argument("--model")
    ap.add_argument("--base-url")
    ap.add_argument("--audio", choices=["auto", "tts", "browser"], default="auto")
    ap.add_argument("--speed", type=float, default=0.95)
    ap.add_argument("--cache", type=Path)
    a = ap.parse_args(argv)
    try:
        result = generate(a.person, a.out, person_id=a.person_id, db=a.db, no_cbdb=a.no_cbdb,
                          minutes=a.minutes, model=a.model, base_url=a.base_url, audio=a.audio,
                          speed=a.speed, cache=a.cache)
    except (ValueError, RuntimeError, FileExistsError, OSError) as exc:
        print(f"histfig: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
