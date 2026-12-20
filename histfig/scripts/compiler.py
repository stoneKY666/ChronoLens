"""Deterministic compiler: model outline + per-act narration -> ChronoLens lesson.json.

Every field the demo template expects is filled here so the language model only
has to write a small, name-based outline and narration segments.
"""
from __future__ import annotations

import math
import pacing
import re

TEMPLATE_BOUNDS = [106.8, 28.8, 123.2, 37.1]
COLORS = ("blue", "orange", "green", "gray")
ROUTE_TYPES = ("advance", "return", "early", "transfer")

DEFAULT_UI = {
    "mapTitle": "历史足迹舆图",
    "mapLegend": ["主线推进", "回程", "早年足迹", "关键地"],
    "timelineTitle": "生平与大事",
    "timelineLegend": ["早年", "升迁", "治绩", "变故"],
    "networkLegend": ["师友", "亲属同袍", "政敌"],
    "indexLabel": "生平指数",
    "axisNote": "分段年轴",
    "sourceLabel": "史料出处 ↗",
}


class CompileError(ValueError):
    pass


def text(v, default=""):
    return v.strip() if isinstance(v, str) and v.strip() else default


def num(v, default=None):
    if isinstance(v, bool):
        return default
    if isinstance(v, (int, float)):
        return float(v) if math.isfinite(v) else default
    if isinstance(v, str):
        m = re.search(r"-?\d+(?:\.\d+)?", v)
        if m:
            try:
                return float(m.group())
            except ValueError:
                return default
    return default


def year(v, default=None):
    x = num(v, None)
    return int(round(x)) if x is not None else default


def clamp(x, lo, hi):
    return min(hi, max(lo, x))


def resolve(ref, mapping, fallback=None):
    if isinstance(ref, str):
        r = ref.strip()
        if r in mapping:
            return mapping[r]
        r2 = re.sub(r"[（(].*?[）)]", "", r).strip()
        if r2 in mapping:
            return mapping[r2]
        try:
            from opencc import OpenCC
            for conv in ("s2t", "t2s"):
                v = OpenCC(conv).convert(r2)
                if v in mapping:
                    return mapping[v]
        except Exception:
            pass
    return fallback


def color_of(v, default="blue"):
    c = text(v).lower()
    return c if c in COLORS else default


def js_safe_pattern(p: str) -> str:
    p = text(p)
    if not p:
        return ""
    if "(?<" in p or "\\p{" in p or re.search(r"\\[AZ]", p):
        return re.escape(p)
    try:
        re.compile(p)
    except re.error:
        return re.escape(p)
    return p


def _name_variants(name: str) -> list[str]:
    vals = [name]
    try:
        from opencc import OpenCC
        for conv in ("s2t", "t2s"):
            v = OpenCC(conv).convert(name)
            if v and v not in vals:
                vals.append(v)
    except Exception:
        pass
    return vals


def _active_years(v, fallback):
    if isinstance(v, (list, tuple)) and len(v) == 2:
        a, b = year(v[0]), year(v[1])
        if a is not None and b is not None:
            return [min(a, b), max(a, b)]
    return list(fallback)


def _tick_years(y0, y1, n):
    if y1 - y0 <= n:
        return list(range(y0, y1 + 1))
    vals = {y0, y1}
    for i in range(1, n - 1):
        vals.add(int(round(y0 + (y1 - y0) * i / (n - 1))))
    return sorted(vals)


def _pos_of_year(y, stops):
    for (ya, pa), (yb, pb) in zip(stops, stops[1:]):
        if ya <= y <= yb:
            return pa + (pb - pa) * (y - ya) / (yb - ya) if yb > ya else pa
    return 0.0 if y <= stops[0][0] else 1.0


def _year_at_pos(pos, stops):
    for (ya, pa), (yb, pb) in zip(stops, stops[1:]):
        if pa <= pos <= pb:
            return int(round(ya + (yb - ya) * (pos - pa) / (pb - pa))) if pb > pa else ya
    return stops[-1][0]


def _tick_years_by_pos(y0, y1, stops, n, min_gap=0.04):
    """Pick tick years at evenly spaced screen positions on the non-linear axis."""
    if y1 - y0 <= n:
        return list(range(y0, y1 + 1))
    vals = {y0, y1}
    for i in range(1, n - 1):
        vals.add(_year_at_pos(i / (n - 1), stops))
    out = []
    for y in sorted(vals):
        if not out or _pos_of_year(y, stops) - _pos_of_year(out[-1], stops) >= min_gap:
            out.append(y)
    return out


def ui_config(outline: dict) -> dict:
    ui = {k: (list(v) if isinstance(v, list) else v) for k, v in DEFAULT_UI.items()}
    raw = outline.get("ui") if isinstance(outline.get("ui"), dict) else {}
    for k in ("mapTitle", "timelineTitle", "indexLabel", "axisNote", "sourceLabel"):
        if text(raw.get(k)):
            ui[k] = text(raw.get(k))
    for k, n in (("mapLegend", 4), ("timelineLegend", 4), ("networkLegend", 3)):
        v = raw.get(k)
        if isinstance(v, list) and len(v) == n and all(text(x) for x in v):
            ui[k] = [text(x) for x in v]
    return ui


def assign_durations(lesson: dict, minutes: float) -> None:
    rows = [s for a in lesson["acts"] for s in a["narrationSegments"]]
    total = max(60_000, int(round(float(minutes) * 60_000)))
    if not rows:
        raise CompileError("没有可计时的讲稿")
    counts = [max(1, pacing.count(r["text"])) for r in rows]
    # Preserve the timeline contract even for a legacy rebuild with a different length.
    # Report incompatible lengths separately; never request accelerated speech to hide one.
    target = total * .90
    cpm = min(200, max(180, sum(counts) * 60_000 / target))
    speech = [round(n * 60_000 / cpm) for n in counts]
    spare = max(0, total - sum(speech))
    ends = {id(a["narrationSegments"][-1]) for a in lesson["acts"][:-1] if a["narrationSegments"]}
    curtain = min(2000, spare // max(1, 2*len(ends)))
    pause = (spare - curtain*len(ends))/len(rows)
    weights = [ms + pause + (curtain if id(r) in ends else 0) for r,ms in zip(rows,speech)]
    scale = total / sum(weights)
    elapsed = 0
    last = 0
    for r,w,n,ms in zip(rows,weights,counts,speech):
        elapsed += w * scale
        duration = round(elapsed) - last
        last += duration
        r.update(durationMs=duration, speechMs=ms, pauseMs=max(0,duration-ms), spokenChars=n)
    lesson["meta"].update(durationMs=last, speechCpm=round(cpm,2),
                          estimatedSpeechMs=sum(speech), timingConflict=sum(speech)>total)


def compile_lesson(outline: dict, act_segments: list, cbdb_info: dict | None, *,
                   request: str, minutes: float = 10, model_label: str = "DeepSeek",
                   audience: str | None = None) -> tuple[dict, dict]:
    """Return (lesson, ui). Raises CompileError when the outline cannot form a lesson."""
    if not isinstance(outline, dict):
        raise CompileError("大纲不是 JSON 对象")
    ui = ui_config(outline)
    title = text(outline.get("title")) or text(request) or "历史人物课"
    subject = text(outline.get("subject")) or "历史"
    audience = text(outline.get("audience")) or text(audience) or "高中生"
    source = text(outline.get("source")) or "模型整理（未核实）"
    source_url = text(outline.get("sourceUrl"))
    cbdb_ok = bool(cbdb_info and cbdb_info.get("matched"))
    if cbdb_ok and not outline.get("source"):
        source = "CBDB 节选与模型整理（见逐段标注）"
    cbdb_person = cbdb_info["person"] if cbdb_ok else {}
    cbdb_places = {}
    if cbdb_ok:
        for pl in cbdb_info.get("places", []):
            if pl.get("name") and pl.get("lon") is not None and pl.get("lat") is not None:
                cbdb_places[pl["name"]] = pl

    # ---------------------------------------------------------------- locations
    locs = []
    loc_by_name = {}
    for item in outline.get("locations") or []:
        if not isinstance(item, dict):
            continue
        name = text(item.get("name"))
        if not name or name in loc_by_name:
            continue
        lon, lat = num(item.get("lon")), num(item.get("lat"))
        cp = cbdb_places.get(name)
        if cp is None:
            for v in _name_variants(name):
                if v in cbdb_places:
                    cp = cbdb_places[v]
                    break
        if cp is not None:
            lon, lat = cp["lon"], cp["lat"]
        if lon is None or lat is None or not (-180 <= lon <= 180 and -90 <= lat <= 90):
            continue
        lid = f"loc_{len(locs)}"
        loc = {
            "id": lid,
            "name": name,
            "modern": text(item.get("modern")) or name,
            "labelOffset": [10, -6],
            "ADDR_CODES": {
                "c_addr_id": -(len(locs) + 1),
                "c_name_chn": name,
                "x_coord": round(float(lon), 4),
                "y_coord": round(float(lat), 4),
            },
            "neutral": bool(item.get("neutral", False)),
            "pulse": bool(item.get("pulse", False)),
        }
        lo = item.get("labelOffset")
        if isinstance(lo, (list, tuple)) and len(lo) == 2 and num(lo[0]) is not None and num(lo[1]) is not None:
            loc["labelOffset"] = [int(num(lo[0])), int(num(lo[1]))]
        locs.append(loc)
        loc_by_name[name] = lid
        if text(item.get("id")):
            loc_by_name[text(item.get("id"))] = lid

    if len(locs) < 3 and cbdb_places:
        for name, pl in cbdb_places.items():
            if len(locs) >= 5 or name in loc_by_name:
                continue
            lid = f"loc_{len(locs)}"
            locs.append({
                "id": lid, "name": name, "modern": name, "labelOffset": [10, -6],
                "ADDR_CODES": {"c_addr_id": -(len(locs) + 1), "c_name_chn": name,
                               "x_coord": round(float(pl["lon"]), 4), "y_coord": round(float(pl["lat"]), 4)},
                "neutral": False, "pulse": False,
            })
            loc_by_name[name] = lid
    if not locs:
        raise CompileError("大纲缺少有效地点（locations 需要 name、lon、lat）")

    # ---------------------------------------------------------------- people
    hero_raw = outline.get("hero") if isinstance(outline.get("hero"), dict) else {}
    hero_name = text(hero_raw.get("name")) or text(request)
    if not hero_name:
        raise CompileError("大纲缺少主角姓名")
    raw_years = outline.get("years") if isinstance(outline.get("years"), list) else []
    ys = [y for y in (year(v) for v in raw_years) if y is not None]
    ev_years_raw = [y for y in (year(e.get("year")) for e in (outline.get("events") or []) if isinstance(e, dict)) if y is not None]
    all_y = ys + ev_years_raw
    if cbdb_ok:
        if cbdb_person.get("birth"):
            all_y.append(int(cbdb_person["birth"]))
        if cbdb_person.get("death"):
            all_y.append(int(cbdb_person["death"]))
    if not all_y:
        raise CompileError("大纲缺少有效年份（years 或 events.year）")
    y0, y1 = min(all_y), max(all_y)
    if y0 == y1:
        y1 = y0 + 1
    span = [y0, y1]

    hero_active = _active_years(hero_raw.get("activeYears"), span)
    if cbdb_ok:
        if cbdb_person.get("birth"):
            hero_active[0] = int(cbdb_person["birth"])
        if cbdb_person.get("death"):
            hero_active[1] = int(cbdb_person["death"])
    native = text(hero_raw.get("nativePlace"))
    if not native and cbdb_ok and cbdb_person.get("native"):
        native = cbdb_person["native"][0]["name"]
    alt = re.sub(r"^字", "", text(hero_raw.get("altName"))) or "—"
    hero_desc = text(hero_raw.get("description")) or text(outline.get("summary")) or title
    people = [{
        "id": "person_hero", "c_personid": -1, "name": hero_name,
        "role": text(hero_raw.get("role")) or "历史人物",
        "weight": 10, "color": "ink", "activeYears": hero_active,
        "sprite": 0, "description": hero_desc, "slot": 0,
    }]
    people_by_name = {hero_name: "person_hero"}
    relations = {}
    for item in outline.get("people") or []:
        if not isinstance(item, dict) or len(people) >= 9:
            continue
        name = text(item.get("name"))
        if not name or name in people_by_name:
            continue
        pid = f"person_{len(people)}"
        active = _active_years(item.get("activeYears"), span)
        color = color_of(item.get("color"), ("blue", "green", "orange", "gray")[(len(people) - 1) % 4])
        people.append({
            "id": pid, "c_personid": -1, "name": name,
            "role": text(item.get("role")) or "相关人物",
            "weight": 5, "color": color, "activeYears": active,
            "sprite": len(people), "description": text(item.get("description")) or text(item.get("role")),
            "slot": len(people),
        })
        people_by_name[name] = pid
        relations[pid] = text(item.get("relation")) or "相关人物"
        if text(item.get("id")):
            people_by_name[text(item.get("id"))] = pid

    # ---------------------------------------------------------------- events
    parsed_events = []
    for order, item in enumerate(outline.get("events") or []):
        if not isinstance(item, dict):
            continue
        yr = year(item.get("year"))
        name = text(item.get("name")) or text(item.get("title"))
        lid = resolve(item.get("location") or item.get("locationId") or item.get("place"), loc_by_name)
        if yr is None or lid is None or not name:
            continue
        refs = item.get("people") or item.get("personIds") or []
        if isinstance(refs, str):
            refs = [refs]
        pids = []
        for r in refs:
            pid = resolve(r, people_by_name)
            if pid and pid not in pids:
                pids.append(pid)
        parsed_events.append({
            "year": yr, "name": name, "locationId": lid,
            "index": int(clamp(round(num(item.get("index"), 0) or 0), -5, 5)),
            "color": color_of(item.get("color"), "blue"),
            "office": text(item.get("office")), "description": text(item.get("description")) or name,
            "personIds": pids, "xOffset": int(num(item.get("xOffset"), 0) or 0), "_order": order,
        })
    if not parsed_events:
        raise CompileError("大纲缺少有效事件（events 需要 year、name、location）")
    parsed_events.sort(key=lambda e: (e["year"], e["_order"]))
    events = []
    for i, e in enumerate(parsed_events):
        events.append({
            "id": f"evt_{e['year']}_{i}", "year": e["year"], "order": i, "name": e["name"],
            "locationId": e["locationId"], "index": e["index"], "color": e["color"],
            "office": e["office"], "description": e["description"], "personIds": e["personIds"],
            "record": {
                "POSTING_DATA": {"c_personid": -1, "c_posting_id": -(i + 101)},
                "POSTED_TO_ADDR_DATA": {"c_posting_id": -(i + 101), "c_personid": -1,
                                        "c_addr_id": next(l["ADDR_CODES"]["c_addr_id"] for l in locs if l["id"] == e["locationId"])},
                "POSTED_TO_OFFICE_DATA": {"c_posting_id": -(i + 101), "c_personid": -1,
                                          "c_firstyear": e["year"], "c_office_id": None},
                "officeLabel": e["office"],
            },
            "xOffset": e["xOffset"],
        })
    ev_by_name = {}
    for e in events:
        ev_by_name.setdefault(e["name"], e)

    # Every location must carry at least one event (validate.cjs).
    used_locs = {e["locationId"] for e in events}
    locs = [l for l in locs if l["id"] in used_locs]
    if not locs:
        raise CompileError("没有任何地点关联到事件")
    loc_by_name = {l["name"]: l["id"] for l in locs}

    # ---------------------------------------------------------------- macros
    macros = []
    for item in outline.get("macros") or outline.get("macroHistory") or []:
        if not isinstance(item, dict):
            continue
        start = year(item.get("start"))
        end = year(item.get("end"))
        name = text(item.get("name"))
        if start is None or not name:
            continue
        if end is None:
            end = start
        if end < start:
            start, end = end, start
        start, end = int(clamp(start, y0, y1)), int(clamp(end, y0, y1))
        macros.append({
            "start": start, "end": end, "name": name,
            "description": text(item.get("description")),
            "color": color_of(item.get("color"), "blue"),
            "abbr": text(item.get("abbr")) or name[:4],
            "compact": text(item.get("compact")) or name[:2],
        })
        if len(macros) >= 8:
            break
    macros.sort(key=lambda m: (m["start"], m["end"]))
    for i, m in enumerate(macros):
        m["id"] = f"macro_{i}"
    if not macros:
        short = subject if len(subject) <= 6 else title[:6]
        macros = [{"id": "macro_0", "start": y0, "end": y1, "name": short, "description": "",
                   "color": "blue", "abbr": short[:4], "compact": short[:2]}]
    macro_by_name = {m["name"]: m["id"] for m in macros}

    # ---------------------------------------------------------------- routes
    routes = []
    for item in outline.get("routes") or []:
        if not isinstance(item, dict):
            continue
        from_id = resolve(item.get("from"), loc_by_name)
        to_id = resolve(item.get("to"), loc_by_name)
        ev = resolve(item.get("event") or item.get("eventId"), ev_by_name)
        if not from_id or not to_id or not ev:
            continue
        typ = text(item.get("type")).lower()
        typ = typ if typ in ROUTE_TYPES else "advance"
        if typ == "return":
            if from_id != ev["locationId"]:
                if to_id == ev["locationId"]:
                    from_id, to_id = to_id, from_id
                else:
                    from_id = ev["locationId"]
        else:
            if to_id != ev["locationId"]:
                if from_id == ev["locationId"]:
                    from_id, to_id = to_id, from_id
                else:
                    to_id = ev["locationId"]
        if from_id == to_id:
            continue
        routes.append({
            "id": f"r{len(routes)}", "from": from_id, "to": to_id, "eventId": ev["id"],
            "type": typ, "bend": round(clamp(num(item.get("bend"), 0.15), -0.6, 0.6), 2),
        })

    # ---------------------------------------------------------------- network edges
    edges = []
    for i, n in enumerate(people[1:], start=2):
        pid = n["id"]
        cand = [e for e in events if pid in e["personIds"]]
        if not cand:
            mid = (n["activeYears"][0] + n["activeYears"][1]) / 2
            ev = min(events, key=lambda e: abs(e["year"] - mid))
            if pid not in ev["personIds"]:
                ev["personIds"].append(pid)
            cand = [ev]
        ys_c = [e["year"] for e in cand]
        n["activeYears"][0] = min(n["activeYears"][0], min(ys_c))
        n["activeYears"][1] = max(n["activeYears"][1], max(ys_c))
        edges.append({
            "source": people[0]["id"], "target": pid,
            "type": relations.get(pid, "相关人物"),
            "activeYears": n["activeYears"],
            "eventIds": [e["id"] for e in cand],
            "record": {"ASSOC_DATA": {"c_personid": -1, "c_assoc_id": -i,
                                      "c_assoc_year": cand[0]["year"], "c_assoc_code": None}},
        })

    # ---------------------------------------------------------------- acts & segments
    raw_acts = outline.get("acts") or []
    if not isinstance(raw_acts, list) or not raw_acts:
        raise CompileError("大纲缺少幕结构（acts）")
    acts = []
    for ai, a in enumerate(raw_acts):
        if not isinstance(a, dict):
            continue
        segs_in = None
        if ai < len(act_segments) and isinstance(act_segments[ai], list):
            segs_in = act_segments[ai]
        if segs_in is None:
            segs_in = a.get("segments") or []
        segs = []
        for sg in segs_in:
            if isinstance(sg, str):
                sg = {"text": sg}
            if not isinstance(sg, dict):
                continue
            txt = text(sg.get("text"))
            if not txt:
                continue
            focus = resolve(sg.get("focus") or sg.get("focusLocationId") or sg.get("location"), loc_by_name)
            refs = sg.get("events") or sg.get("highlightEventIds") or []
            if isinstance(refs, str):
                refs = [refs]
            hl_events = []
            for r in refs:
                ev = resolve(r, ev_by_name)
                if ev and ev["id"] not in hl_events:
                    hl_events.append(ev["id"])
            if not hl_events:
                hl_events = [events[0]["id"]]
            e0 = next((e for e in events if e["id"] == hl_events[0]), events[0])
            if not focus:
                focus = e0["locationId"]
            refs = sg.get("people") or sg.get("highlightPersonIds") or []
            if isinstance(refs, str):
                refs = [refs]
            hl_people = []
            for r in refs:
                pid = resolve(r, people_by_name)
                if pid and pid not in hl_people:
                    hl_people.append(pid)
            segs.append({
                "id": f"seg_{len(acts) + 1}_{len(segs) + 1}",
                "text": txt,
                "durationMs": 1,
                "cameraAction": {"focusLocationId": focus,
                                 "zoom": round(clamp(num(sg.get("zoom"), 1.1), 1, 2), 2)},
                "highlightEventIds": hl_events,
                "highlightPersonIds": hl_people,
                "citation": {
                    **({"url": sg["url"]} if text(sg.get("url")).startswith("https://") else {}),
                    **{k: sg[k] for k in ("flags", "evidence_ids") if k in sg},
                    "source": text(sg.get("source")) or "课程摘要（未经核实）",
                    "recordId": text(sg.get("recordId")) or e0["id"],
                    "rawFact": text(sg.get("rawFact")) or e0["description"] or e0["name"],
                },
            })
        if segs:
            t = text(a.get("title")) or f"第{len(acts) + 1}幕"
            acts.append({
                "id": f"act_{len(acts) + 1}", "title": t,
                "category": text(a.get("category")) or f"第{len(acts) + 1}幕",
                "fullTitle": text(a.get("fullTitle")) or t,
                "narrationSegments": segs,
            })
    if not acts or not any(a["narrationSegments"] for a in acts):
        raise CompileError("没有任何旁白段落（acts[].segments 为空）")

    # ---------------------------------------------------------------- questions
    questions = []
    for item in outline.get("questions") or []:
        if not isinstance(item, dict) or len(questions) >= 8:
            continue
        q = text(item.get("question"))
        ans = text(item.get("answer"))
        if not q or not ans:
            continue
        pat = js_safe_pattern(item.get("pattern"))
        if not pat:
            words = re.findall(r"[一-鿿]{2,4}", q)[:4]
            pat = "|".join(re.escape(w) for w in words) or re.escape(q)
        ev = resolve(item.get("event") or item.get("eventId"), ev_by_name) or events[0]
        mids = []
        refs = item.get("macros") or item.get("macroIds") or []
        if isinstance(refs, str):
            refs = [refs]
        for r in refs:
            mid = resolve(r, macro_by_name)
            if mid and mid not in mids:
                mids.append(mid)
        pids = []
        refs = item.get("people") or item.get("personIds") or []
        if isinstance(refs, str):
            refs = [refs]
        for r in refs:
            pid = resolve(r, people_by_name)
            if pid and pid not in pids:
                pids.append(pid)
        questions.append({"question": q, "pattern": pat, "answer": ans, "eventId": ev["id"],
                          "macroIds": mids, "personIds": pids})
    if not questions:
        questions.append({
            "question": f"{hero_name}是谁？", "pattern": re.escape(hero_name),
            "answer": hero_desc, "eventId": events[0]["id"], "macroIds": [], "personIds": [people[0]["id"]],
        })

    # ---------------------------------------------------------------- quotes
    poems = []
    for item in (outline.get("quotes") or outline.get("poems") or []):
        if isinstance(item, dict) and text(item.get("line")):
            poems.append({"line": text(item.get("line")), "title": text(item.get("title")) or "史料摘句"})
    poems = poems[:4]
    while len(poems) < 2:
        poems.append({"line": "（本课未附诗文）", "title": "课程资料"})

    # ---------------------------------------------------------------- timeline geometry
    ev_years = [e["year"] for e in events]
    y0 = min([y0] + ev_years)
    y1 = max([y1] + ev_years)
    if y0 == y1:
        y1 = y0 + 1
    years_sorted = sorted(set([y0, y1] + ev_years))
    weights = []
    for i in range(1, len(years_sorted)):
        a, b = years_sorted[i - 1], years_sorted[i]
        n = sum(1 for e in events if a < e["year"] <= b)
        weights.append(1 + 0.8 * n)
    total_w = sum(weights)
    stops = [[years_sorted[0], 0.0]]
    acc = 0.0
    for y, w in zip(years_sorted[1:], weights):
        acc += w / total_w
        stops.append([y, acc])
    stops[-1][1] = 1.0

    lons = [l["ADDR_CODES"]["x_coord"] for l in locs]
    lats = [l["ADDR_CODES"]["y_coord"] for l in locs]
    bounds = [
        round(clamp(min(TEMPLATE_BOUNDS[0], min(lons) - 1.2), -180, 180), 2),
        round(clamp(min(TEMPLATE_BOUNDS[1], min(lats) - 1.0), -90, 90), 2),
        round(clamp(max(TEMPLATE_BOUNDS[2], max(lons) + 1.2), -180, 180), 2),
        round(clamp(max(TEMPLATE_BOUNDS[3], max(lats) + 1.0), -90, 90), 2),
    ]
    ticks = _tick_years_by_pos(y0, y1, stops, 8, 0.04)
    compact_ticks = _tick_years_by_pos(y0, y1, stops, 6, 0.08)

    map_labels = []
    for row in outline.get("mapLabels") or []:
        if isinstance(row, (list, tuple)) and len(row) == 5 and text(row[0]) and all(num(x) is not None for x in row[1:4]):
            map_labels.append([text(row[0]), float(num(row[1])), float(num(row[2])), float(num(row[3])), text(row[4]) or "#805a2f"])
    regions = [text(x) for x in (outline.get("regions") or []) if text(x)]

    # ---------------------------------------------------------------- disclaimer
    notes = []
    if any(s["citation"].get("url") for a in acts for s in a["narrationSegments"]):
        source = "本地检索资料（原文、摘要及其他依据见逐段标注）"
        notes.append("点击本段依据查看检索材料与来源，资料摘要是转述")
    if cbdb_ok:
        notes.append(f"本课参考本机 CBDB 快照，具体依据见逐段标注（c_personid={cbdb_person.get('id')}）")
        if cbdb_info.get("ambiguous") and len(cbdb_info.get("candidates", [])) > 1:
            alt = "、".join(f"{c['name']}(id={c['id']})" for c in cbdb_info["candidates"][:4])
            notes.append(f"CBDB 中有多个同名人物，本课采用任官/交游记录较多的一位；候选：{alt}")
    else:
        notes.append("本课未采用 CBDB 记录，模型摘要未经外部核实")
    notes.append(f"本课由 {model_label} 生成，仅供教学演示，请对照史料核对")
    notes.append("地图底图沿用史镜模板，坐标为今地近似值，路线与指数为教学示意")
    disclaimer = text(outline.get("disclaimer")) or "；".join(notes) + "。"
    if text(outline.get("disclaimer")):
        disclaimer = text(outline.get("disclaimer"))
    else:
        disclaimer = disclaimer

    quality = outline.get("quality") or {}
    if quality.get("status") in ("incomplete", "needs_review"):
        disclaimer = "待复核草稿。" + "。".join(quality.get("warnings", []) + quality.get("issues", [])) + "。" + disclaimer

    initial = acts[0]["narrationSegments"][0]["id"]

    guide = {
        "colors": {"blue": "#0072B2", "orange": "#D55E00", "green": "#009E73", "gray": "#7F8C8D"},
        "map": [
            ["ADDR_CODES.x_coord / y_coord", "经纬度决定地点位置"],
            ["POSTING_DATA.c_posting_id", "连接事件、地点与课程记录"],
            ["routes.type / eventId", f"{ui['mapLegend'][0]}为蓝色实线，{ui['mapLegend'][1]}为橙色虚线，{ui['mapLegend'][2]}为灰色点线"],
            ["时间与地理", "地貌采用现代地形，路线与足迹为教学示意，非逐日行程。"],
        ],
        "timeline": [
            ["timelineEvents.year / order", "横轴按年份排列事件"],
            ["MACRO_HISTORY.start / end", "背景带按时间排列，表示阶段背景"],
            ["index ∈ [−5, +5]", f"纵轴为教学合成的{ui['indexLabel']}"],
            ["color / shape", "蓝圆为推进，橙菱为转折，绿方为治绩，灰圆为早年。拖选年份，双击清除。"],
        ],
        "network": [
            ["BIOG_MAIN.c_personid", "头像为姓名首字示意，不是历史画像"],
            ["ASSOC_DATA", "连线表示人物与主角的关联事件"],
            ["weight / activeYears", "头像大小表示叙事权重，按活跃年份筛选。"],
        ],
        "inspector": [
            ["recordId", "本地演示记录的关联键"],
            ["eventIds / personIds", "点击地点、人物或事件查看说明与关联年份"],
            ["资料层级", "模型生成的课程内容仅供教学演示，请对照史料核对。"],
        ],
        "acts": [
            ["narrationSegments.durationMs", "逐句定位课程进度"],
            ["cameraAction / highlightEventIds", "聚焦地图与生平事件"],
            ["highlightPersonIds / citation", "点亮人物并提供课程记录"],
        ],
    }

    lesson = {
        "meta": {
            "title": title, "prompt": text(request) or title, "audience": audience, "subject": subject,
            **({"quality": quality} if quality else {}),
            "version": "1.0", "durationMs": 600_000, "years": [y0, y1], "bounds": bounds,
            "terrain": "terrain.webp", "portraitSheet": "portraits.svg", "initialSegment": initial,
            "source": source, "sourceUrl": source_url, "disclaimer": disclaimer,
            "BIOG_MAIN": {"c_personid": -1, "c_name_chn": hero_name,
                          "c_birthyear": hero_active[0], "c_deathyear": hero_active[1],
                          "c_name": text(hero_raw.get("nameEn")) or hero_name},
            "ALTNAME_DATA": {"c_personid": -1, "c_alt_name_chn": alt},
            "BIOG_ADDR_DATA": {"c_personid": -1, "c_addr_id": -1},
            "nativePlace": native, "poems": poems, "audio": "",
            "scaleStops": stops, "mapLabels": map_labels, "regions": regions,
            "compactTicks": compact_ticks, "ticks": ticks,
        },
        "visualEncodingGuide": guide,
        "macroHistory": macros,
        "locations": locs,
        "timelineEvents": events,
        "routes": routes,
        "socialNetwork": {"nodes": people, "edges": edges},
        "acts": acts,
        "questions": questions,
    }
    assign_durations(lesson, minutes)
    return lesson, ui
