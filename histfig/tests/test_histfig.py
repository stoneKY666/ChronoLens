"""Offline tests for the histfig skill (mock OpenAI-compatible server + local Chrome)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
SCRIPTS = SKILL / "scripts"
REPO = SKILL.parent
sys.path.insert(0, str(SCRIPTS))
sys.dont_write_bytecode = True

import bundle  # noqa: E402
import cbdb  # noqa: E402
import compiler  # noqa: E402
import deepseek  # noqa: E402
import importlib.util  # noqa: E402

# The repo directory is also named histfig; load the CLI script under an alias.
_spec = importlib.util.spec_from_file_location("histfig_cli", SCRIPTS / "histfig.py")
histfig = importlib.util.module_from_spec(_spec)
sys.modules["histfig_cli"] = histfig
_spec.loader.exec_module(histfig)

OUTLINE = {
    "title": "王安石：熙宁变法的推行者",
    "subject": "北宋",
    "audience": "高中生",
    "years": [1021, 1086],
    "summary": "从临川少年到熙宁宰相，王安石以新法回应北宋的财政与边防困局。",
    "source": "《宋史》卷三百二十七·王安石传",
    "sourceUrl": "https://zh.wikisource.org/zh-hans/宋史/卷327",
    "hero": {"name": "王安石", "altName": "介甫", "nativePlace": "抚州临川", "role": "北宋政治家、文学家",
             "description": "字介甫，号半山，抚州临川人。熙宁年间主持变法，两度拜相。", "activeYears": [1021, 1086]},
    "people": [
        {"name": "宋神宗", "role": "北宋皇帝", "relation": "君臣", "description": "支持王安石变法的皇帝。", "activeYears": [1048, 1085], "color": "orange"},
        {"name": "司马光", "role": "保守派大臣", "relation": "政敌", "description": "反对新法，元祐初年尽废新法。", "activeYears": [1019, 1086], "color": "orange"},
        {"name": "吕惠卿", "role": "新党官员", "relation": "同僚", "description": "新法重要助手，后与王安石生隙。", "activeYears": [1032, 1111], "color": "blue"},
        {"name": "欧阳修", "role": "文坛领袖", "relation": "师友", "description": "赏识并提携王安石的前辈。", "activeYears": [1007, 1072], "color": "green"},
    ],
    "locations": [
        {"name": "临川", "modern": "今江西抚州", "lon": 116.36, "lat": 27.95},
        {"name": "汴京", "modern": "今河南开封", "lon": 114.31, "lat": 34.80},
        {"name": "鄞县", "modern": "今浙江宁波", "lon": 121.55, "lat": 29.87},
        {"name": "舒州", "modern": "今安徽潜山", "lon": 116.57, "lat": 30.63},
        {"name": "江宁", "modern": "今江苏南京", "lon": 118.80, "lat": 32.06},
        {"name": "常州", "modern": "今江苏常州", "lon": 119.95, "lat": 31.78},
    ],
    "events": [
        {"year": 1021, "name": "生于临川", "location": "临川", "index": -2, "color": "gray", "office": "布衣", "description": "王安石生于抚州临川。", "people": ["王安石"]},
        {"year": 1042, "name": "进士及第", "location": "汴京", "index": 1, "color": "blue", "office": "进士", "description": "庆历二年，王安石进士及第。", "people": ["王安石"]},
        {"year": 1047, "name": "知鄞县", "location": "鄞县", "index": 1, "color": "green", "office": "知县", "description": "任鄞县知县，兴修水利。", "people": ["王安石"]},
        {"year": 1051, "name": "通判舒州", "location": "舒州", "index": 0, "color": "blue", "office": "通判", "description": "任舒州通判。", "people": ["王安石"]},
        {"year": 1057, "name": "知常州", "location": "常州", "index": 1, "color": "green", "office": "知州", "description": "任常州知州，兴修水利。", "people": ["王安石", "欧阳修"]},
        {"year": 1058, "name": "上仁宗言事书", "location": "汴京", "index": 2, "color": "green", "office": "三司度支判官", "description": "上万言书，主张变法。", "people": ["王安石"]},
        {"year": 1069, "name": "任参知政事", "location": "汴京", "index": 3, "color": "blue", "office": "参知政事", "description": "熙宁二年任参知政事，推行新法。", "people": ["王安石", "宋神宗", "吕惠卿"]},
        {"year": 1070, "name": "拜相", "location": "汴京", "index": 4, "color": "blue", "office": "同中书门下平章事", "description": "熙宁三年拜相。", "people": ["王安石", "宋神宗", "吕惠卿"]},
        {"year": 1074, "name": "第一次罢相", "location": "江宁", "index": -3, "color": "orange", "office": "知江宁府", "description": "熙宁七年罢相，出知江宁府。", "people": ["王安石", "宋神宗", "司马光"]},
        {"year": 1075, "name": "复相", "location": "汴京", "index": 3, "color": "blue", "office": "同中书门下平章事", "description": "熙宁八年复相。", "people": ["王安石", "宋神宗", "吕惠卿"]},
        {"year": 1076, "name": "再次罢相", "location": "江宁", "index": -3, "color": "orange", "office": "判江宁府", "description": "熙宁九年再次罢相，退居江宁。", "people": ["王安石", "宋神宗", "司马光"]},
        {"year": 1085, "name": "神宗去世", "location": "汴京", "index": -4, "color": "orange", "office": "皇帝", "description": "宋神宗去世，新法开始被废。", "people": ["宋神宗", "司马光"]},
        {"year": 1086, "name": "卒于江宁", "location": "江宁", "index": -5, "color": "orange", "office": "退居", "description": "元祐元年，王安石卒于江宁。", "people": ["王安石", "司马光"]},
    ],
    "routes": [
        {"from": "临川", "to": "汴京", "event": "进士及第", "type": "early", "bend": 0.1},
        {"from": "汴京", "to": "鄞县", "event": "知鄞县", "type": "transfer", "bend": 0.2},
        {"from": "鄞县", "to": "舒州", "event": "通判舒州", "type": "transfer", "bend": -0.1},
        {"from": "舒州", "to": "常州", "event": "知常州", "type": "transfer", "bend": 0.1},
        {"from": "常州", "to": "汴京", "event": "上仁宗言事书", "type": "transfer", "bend": 0.15},
        {"from": "汴京", "to": "江宁", "event": "第一次罢相", "type": "return", "bend": -0.2},
        {"from": "江宁", "to": "汴京", "event": "复相", "type": "advance", "bend": 0.2},
        {"from": "汴京", "to": "江宁", "event": "再次罢相", "type": "return", "bend": 0.1},
    ],
    "macros": [
        {"start": 1021, "end": 1041, "name": "少年求学", "abbr": "少年", "compact": "少年", "description": "早年随父宦游。", "color": "gray"},
        {"start": 1042, "end": 1068, "name": "地方任官", "abbr": "地方任官", "compact": "地方", "description": "历任鄞县、舒州、常州。", "color": "green"},
        {"start": 1069, "end": 1076, "name": "熙宁变法", "abbr": "熙宁变法", "compact": "变法", "description": "两度拜相，推行新法。", "color": "blue"},
        {"start": 1077, "end": 1086, "name": "退居江宁", "abbr": "退居江宁", "compact": "退居", "description": "退居金陵，新法渐废。", "color": "orange"},
    ],
    "acts": [
        {"title": "临川少年", "category": "早年", "fullTitle": "第一幕 · 临川少年", "summary": "王安石的家世与早年求学。"},
        {"title": "地方任官", "category": "历练", "fullTitle": "第二幕 · 地方任官", "summary": "在鄞县、舒州、常州任官，观察民生。"},
        {"title": "熙宁变法", "category": "变法", "fullTitle": "第三幕 · 熙宁变法", "summary": "宋神宗支持下推行新法。"},
        {"title": "两度罢相", "category": "转折", "fullTitle": "第四幕 · 两度罢相", "summary": "新法争议与王安石的去职。"},
        {"title": "退居江宁", "category": "身后", "fullTitle": "第五幕 · 退居江宁", "summary": "晚年与元祐更化。"},
    ],
    "questions": [
        {"question": "王安石为什么主张变法？", "pattern": "变法|为什么|原因|新法", "answer": "北宋中期面临财政与边防压力，王安石主张通过新法富国强兵。", "event": "上仁宗言事书", "macros": ["地方任官"], "people": ["王安石"]},
        {"question": "王安石与司马光有什么分歧？", "pattern": "司马光|保守|反对|分歧", "answer": "司马光反对新法，主张渐进的财政调整；两人在熙宁年间长期对立。", "event": "第一次罢相", "macros": ["熙宁变法"], "people": ["王安石", "司马光"]},
        {"question": "王安石哪一年拜相？", "pattern": "拜相|宰相|1070", "answer": "熙宁三年，王安石拜同中书门下平章事。", "event": "拜相", "macros": ["熙宁变法"], "people": ["王安石", "宋神宗"]},
        {"question": "王安石在哪里去世？", "pattern": "去世|卒|江宁|死", "answer": "元祐元年，王安石卒于江宁。", "event": "卒于江宁", "macros": ["退居江宁"], "people": ["王安石"]},
    ],
    "quotes": [
        {"line": "不畏浮云遮望眼，自缘身在最高层。", "title": "王安石《登飞来峰》"},
        {"line": "天变不足畏，祖宗不足法，人言不足恤。", "title": "《宋史·王安石传》"},
    ],
    "ui": {"mapTitle": "王安石足迹舆图", "mapLegend": ["调任", "回程", "早年", "终老地"],
           "timelineTitle": "生平与变法", "timelineLegend": ["早年", "升迁", "治绩", "变故"],
           "networkLegend": ["师友", "同僚亲属", "政敌"], "indexLabel": "生平起伏指数",
           "axisNote": "分段年轴", "sourceLabel": "史料出处 ↗"},
}


# Structural fixture only. Additional synthetic rows exercise the production count limits.
OUTLINE["locations"].extend([dict(OUTLINE["locations"][0],name=x) for x in ("测试甲","测试乙")])
OUTLINE["events"].extend([dict(OUTLINE["events"][-1],name=x,location=x) for x in ("测试甲","测试乙")])
OUTLINE["macros"].append(dict(OUTLINE["macros"][-1],name="补充阶段"))


def make_segments(outline=OUTLINE, per_act=10):
    events = outline["events"]
    people = [outline["hero"]["name"]] + [p["name"] for p in outline["people"]]
    acts = []
    for i in range(len(outline["acts"])):
        segs = []
        for k in range(per_act):
            e = events[(i * 3 + k) % len(events)]
            segs.append({
                "text": f"第{i + 1}幕第{k + 1}段：请大家对照时间轴与地图，看看这一段记录里出现了哪些地点和人物。",
                "focus": e["location"],
                "events": [e["name"]],
                "people": [p for p in e["people"] if p in people][:2] or [people[0]],
                "rawFact": e["description"],
                "basis": f"E{events.index(e)+1}",
            })
        acts.append(segs)
    return acts


def act_number(prompt: str) -> int:
    import re
    m = re.search(r"请写第\s*(\d+)\s*幕", prompt)
    if not m:
        m = re.search(r"第\s*(\d+)\s*幕（共", prompt)
    return int(m.group(1)) if m else 1


class MockDeepSeek:
    """Tiny OpenAI-compatible server returning the fixture outline and segments."""

    def __init__(self, outline=None, segments=None):
        self.outline = outline or OUTLINE
        self.segments = segments or make_segments(self.outline)
        self.review = {"status": "ok", "hero": "王安石", "topic": "王安石", "useRecord": False}
        self.audit = {"outlineOK": True, "supported": {str(i+1): True for i in range(sum(map(len, self.segments)))}}
        self.calls = []
        self.fail_outline_once = False
        self.fail_act_once = set()
        self._outline_failed = False
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _send(self, code, obj):
                data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                if self.path.endswith("/models"):
                    return self._send(200, {"object": "list", "data": [{"id": "mock-model"}]})
                return self._send(404, {"error": "not found"})

            def do_POST(self):
                n = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(n).decode("utf-8"))
                msgs = body.get("messages", [])
                all_user = "\n".join(m["content"] for m in msgs if m.get("role") == "user")
                is_repair = any(m.get("role") == "assistant" for m in msgs)
                outer.calls.append({"model": body.get("model"), "user": all_user, "repair": is_repair,
                                    "json_mode": "response_format" in body})
                if all_user.startswith(histfig.grounding.REVIEW):
                    content = json.dumps(outer.review, ensure_ascii=False)
                elif all_user.startswith("逐段核对"):
                    content = json.dumps(outer.audit)
                elif "设计一堂" in all_user:
                    if outer.fail_outline_once and not outer._outline_failed:
                        outer._outline_failed = True
                        content = "抱歉，我先说明一下思路，这不是 JSON。"
                    else:
                        content = "```json\n" + json.dumps(outer.outline, ensure_ascii=False) + "\n```"
                elif "请写第" in all_user:
                    n_act = act_number(all_user)
                    if n_act in outer.fail_act_once and not is_repair:
                        content = "格式错误的输出"
                    else:
                        segs = outer.segments[n_act - 1] if 0 < n_act <= len(outer.segments) else []
                        marker = "第一段 text 须逐字用这句话开头，并满足30～42字："
                        if marker in all_user and segs:
                            intro = all_user.split(marker,1)[1].splitlines()[0]
                            segs = [dict(segs[0], text=intro), *segs[1:]]
                        content = json.dumps({"segments": segs}, ensure_ascii=False)
                else:
                    content = json.dumps({"error": "unknown prompt"}, ensure_ascii=False)
                return self._send(200, {
                    "id": "chatcmpl-mock", "object": "chat.completion", "model": body.get("model", "mock"),
                    "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 200, "total_tokens": 300},
                })

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/v1"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()


class FullCourseChecks(unittest.TestCase):
    def test_untruncated_prompt_and_format(self):
        o = json.loads(json.dumps(OUTLINE))
        o["events"][0]["description"] = "甲" * 100 + "；末尾限制信息"
        p = histfig.act_prompt("王安石",o,0,{})
        self.assertIn("末尾限制信息",p)
        sample = json.loads(next(x for x in p.splitlines() if x.startswith('{"segments":')))
        self.assertIn("rawFact",sample["segments"][0])
        self.assertIn("quotes",histfig.outline_prompt("甲",{},10))

    def test_invalid_counts_and_refs(self):
        checks = histfig.checks
        self.assertEqual(checks.outline_errors(OUTLINE),[])
        for field in ["events","people","locations","routes","acts","macros","questions"]:
            o = {**OUTLINE,field:OUTLINE[field]*3}
            if field=="events":
                o[field]=sorted(o[field],key=lambda x:x["year"])
            self.assertTrue(any(msg.startswith(field+" 有") for msg in checks.outline_errors(o)))
        group=make_segments()[0]
        self.assertTrue(checks.act_errors(group[:5],OUTLINE,0))
        self.assertTrue(checks.act_errors([{**group[0],"text":"文"*61}]+group[1:],OUTLINE,0))
        for field,value in (("focus","甲地"),("people",["无名"]),("events",["假名"])):
            with self.assertRaisesRegex(ValueError,field):
                checks.act_errors([{**group[0],field:value}]+group[1:],OUTLINE,0)

    def test_no_fake_source_and_bad_url(self):
        checks=histfig.checks
        for url in ("https://","http://example.org","javascript:alert(1)","https://a.com@b.com",None,[]):
            self.assertFalse(checks.safe_url(url))
        o={"sourceUrl":["broken"],"quotes":[{"line":"并不存在的原文"},{"line":"春风又绿江南岸"}]}
        warnings=[]
        checks.publications(o,{"passages":{"R1.1":{"url":"https://example.org/page",
            "text":"春风又绿江南岸","source":"测试 · 原文"}}},warnings)
        self.assertEqual(o["sourceUrl"],"")
        self.assertEqual(o["quotes"],[{"line":"春风又绿江南岸","title":"测试 · 原文"}])
        self.assertTrue(warnings)

    def test_multi_source_and_overreach(self):
        checks = histfig.checks
        info={"matched":True,"person":{"id":123},"compact":"任官：1080 甲地",
              "passages":{"Rdemo.1":{"text":"记载乙地","url":"https://example.org",
                                     "source":"测试 · 资料摘要"}}}
        facts=histfig.grounding.evidence(info,OUTLINE["events"])
        s=make_segments()[0][0]
        s.update(rawFact="[C1][Rdemo.1]伪造自述",text="1081年，他为了占据战略要地，心中十分担忧。")
        bound=checks.bind(s,facts,info,OUTLINE["events"])
        self.assertEqual(bound["evidence_ids"],["C1","Rdemo.1"])
        self.assertNotIn("伪造",bound["rawFact"])
        self.assertIn("甲地",bound["rawFact"])
        self.assertIn("乙地",bound["rawFact"])
        for term in ("1081","战略要地","为了","担忧"):
            self.assertIn(term,str(bound["flags"]))

    def test_needs_evidence_never_gets_repaired_into_a_story(self):
        with patch.object(histfig.deepseek,"chat",return_value=('{"status":"needs_evidence","reason":"缺材料"}',{})) as chat:
            with self.assertRaises(histfig.checks.NeedsEvidence):
                histfig._ask_json([])
            self.assertEqual(chat.call_count,1)


class ParseAndCompileTests(unittest.TestCase):
    def test_parse_json_variants(self):
        self.assertEqual(deepseek.parse_json('<think>hmm</think>{"a":1}'), {"a": 1})
        self.assertEqual(deepseek.parse_json('```json\n{"a": 2}\n```'), {"a": 2})
        self.assertEqual(deepseek.parse_json('说明文字 {"a": 3} 结束'), {"a": 3})
        self.assertEqual(deepseek.parse_json('{"outline": {"a": 4}}'), {"a": 4})
        with self.assertRaises(ValueError):
            deepseek.parse_json("没有 JSON")

    def test_compile_fixture_passes_validate(self):
        lesson, ui = compiler.compile_lesson(OUTLINE, make_segments(), None, request="王安石", minutes=10, model_label="mock")
        self.assertEqual(len(lesson["acts"]), 5)
        self.assertEqual(sum(len(a["narrationSegments"]) for a in lesson["acts"]), 50)
        self.assertEqual(lesson["meta"]["durationMs"], 600_000)
        self.assertEqual(sum(s["durationMs"] for a in lesson["acts"] for s in a["narrationSegments"]), 600_000)
        self.assertEqual(lesson["meta"]["audio"], "")
        self.assertEqual(ui["mapTitle"], "王安石足迹舆图")
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "lesson.json"
            p.write_text(json.dumps(lesson, ensure_ascii=False), encoding="utf-8")
            bundle.validate_lesson_file(p)

    def test_compile_repairs_routes_and_empty_refs(self):
        outline = json.loads(json.dumps(OUTLINE))
        outline["routes"].append({"from": "汴京", "to": "临川", "event": "第一次罢相", "type": "return"})
        outline["events"][0]["people"] = ["不存在的人"]
        outline["locations"].append({"name": "孤地", "lon": 110.0, "lat": 30.0})
        outline["questions"][0]["pattern"] = "("  # invalid regex -> escaped
        outline["acts"][0]["segments"] = []
        segs = make_segments()
        segs[0][0]["events"] = ["不存在的事件"]
        segs[0][0]["focus"] = "不存在的地"
        lesson, _ = compiler.compile_lesson(outline, segs, None, request="王安石", minutes=8)
        names = [l["name"] for l in lesson["locations"]]
        self.assertNotIn("孤地", names)  # no event -> dropped
        # every return route must start at the event's location
        ev = {e["id"]: e for e in lesson["timelineEvents"]}
        for r in lesson["routes"]:
            self.assertEqual(r["from"] if r["type"] == "return" else r["to"], ev[r["eventId"]]["locationId"])
        # invalid regex was escaped and compiles
        import re
        for q in lesson["questions"]:
            re.compile(q["pattern"])
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "lesson.json"
            p.write_text(json.dumps(lesson, ensure_ascii=False), encoding="utf-8")
            bundle.validate_lesson_file(p)

    def test_compile_rejects_missing_parts(self):
        with self.assertRaises(compiler.CompileError):
            compiler.compile_lesson({"title": "x"}, [], None, request="x")
        with self.assertRaises(compiler.CompileError):
            compiler.compile_lesson({**OUTLINE, "locations": []}, make_segments(), None, request="x")
        with self.assertRaises(compiler.CompileError):
            compiler.compile_lesson({**OUTLINE, "events": []}, make_segments(), None, request="x")


class CbdbTests(unittest.TestCase):
    @unittest.skipUnless(cbdb.find_db() is not None, "local CBDB snapshot not present")
    def test_lookup_known_person(self):
        info = cbdb.lookup("王安石")
        self.assertTrue(info["matched"])
        self.assertEqual(info["person"]["id"], 1762)
        self.assertEqual((info["person"]["birth"], info["person"]["death"]), (1021, 1086))
        self.assertIn("臨川", [n["name"] for n in info["person"]["native"]])
        self.assertTrue(any(e["year"] == 1042 for e in info["entry"]))
        self.assertTrue(info["places"])
        self.assertIn("王安石", info["compact"])
        self.assertNotIn("sk-", info["compact"])

    @unittest.skipUnless(cbdb.find_db() is not None, "local CBDB snapshot not present")
    def test_lookup_ambiguous_and_missing(self):
        info = cbdb.lookup("劉瑾")
        self.assertTrue(info["matched"])
        self.assertTrue(info["ambiguous"])
        self.assertGreaterEqual(len(info["candidates"]), 2)
        missing = cbdb.lookup("林墨川不存在")
        self.assertFalse(missing["matched"])

    def test_cbdb_years_and_unknown_entry(self):
        subject = {"birth": 1140, "death": 1207}
        for year in (-9999, -1, 0, 1132, 1208):
            self.assertFalse(cbdb._in_lifetime(year, subject))
        self.assertTrue(cbdb._in_lifetime(1162, subject))
        info = dict(matched=True, person=dict(subject, name="辛棄疾", native=[], dynasty="宋"),
                    entry=[{"year": 0, "desc": "歸明歸正補官"}],
                    postings=[], places=[], kin=[], assoc=[], sources=[])
        self.assertIn("年份不详 歸明歸正補官", cbdb.compact(info))

    def test_duplicate_map_events_rejected(self):
        with self.assertRaisesRegex(ValueError, "重复"):
            histfig._check_outline({**OUTLINE, "events": [OUTLINE["events"][0]] * 2})

    def test_lookup_missing_db(self):
        info = cbdb.lookup("王安石", db="/nonexistent/cbdb.sqlite3")
        self.assertFalse(info["available"])
        self.assertFalse(info["matched"])


class EndToEndTests(unittest.TestCase):
    def setUp(self):
        rag_config = patch.dict(os.environ, {"HISTFIG_RAG": "auto", "HISTFIG_SOURCES": "", "HISTFIG_REPAIR_MODEL": ""})
        rag_config.start()
        self.addCleanup(rag_config.stop)
        self.tmp = Path(tempfile.mkdtemp(prefix="histfig-test-"))
        original = histfig.retrieval.documents
        def docs():
            yield from original()
            if os.getenv("HISTFIG_RAG") == "auto":
                yield {"id":"offline", "title":"测试资料", "url":"https://example.org/mock",
                       "aliases":["王安石"], "passages":["仅供测试主体范围。"]}
        sources = patch.object(histfig.retrieval, "documents", docs)
        sources.start()
        self.addCleanup(sources.stop)
        self.old_env = {k: os.environ.get(k) for k in ("HISTFIG_BASE_URL", "HISTFIG_MODEL", "HISTFIG_API_KEY", "DEEPSEEK_API_KEY")}

    def tearDown(self):
        for k, v in self.old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _env(self, url):
        os.environ["HISTFIG_BASE_URL"] = url
        os.environ["HISTFIG_MODEL"] = "mock-model"
        os.environ["HISTFIG_API_KEY"] = "test-key"

    def test_unresolved_subject_stops_before_outline(self):
        for name, status in [("林墨川", "unknown"), ("刘瑾", "ambiguous")]:
            with self.subTest(name=name), MockDeepSeek() as mock:
                self._env(mock.url)
                mock.review = {"status": status, "opening": "无法确认身份，请补充资料。"}
                with self.assertRaisesRegex(ValueError, "无法确认身份"):
                    histfig.generate(name, self.tmp / name, no_cbdb=True)
                self.assertEqual(len(mock.calls), 1)
                self.assertFalse((self.tmp / name).exists())

    def test_correction_is_spoken_and_unsupported_text_flagged(self):
        with MockDeepSeek() as mock:
            self._env(mock.url)
            mock.review.update(status="correct", opening="题目中的登基一说有误。王安石在北宋担任过宰相，我们来看看他主持的变法。", avoid=["登基"])
            mock.audit["supported"]["1"] = False
            mock.segments[0][1].update(source="伪造传记", rawFact="伪造引文", recordId="假编号")
            out = self.tmp / "corrected"
            result = histfig.generate("王安石登基后", out, no_cbdb=True)
            self.assertEqual(result["coverage"], {"rag":0,"cbdb":0,"model":50,"removed":0})
            self.assertEqual(result["status"],"needs_review")
        lesson = json.loads((out/"lesson.json").read_text(encoding="utf8"))
        rows = lesson["acts"][0]["narrationSegments"]
        self.assertEqual(lesson["meta"]["initialSegment"], rows[0]["id"])
        self.assertTrue(rows[0]["text"].startswith(mock.review["opening"]))
        self.assertIn("审核未完全支持",rows[0]["citation"]["flags"])
        self.assertIn("未经外部核实", rows[1]["citation"]["source"])
        for bad in ("伪造", "假编号", "宋史", "王安石登基后"):
            self.assertNotIn(bad, json.dumps(lesson,ensure_ascii=False))

    def test_audit_veto_is_review_and_invalid_basis_fails_closed(self):
        with MockDeepSeek() as mock:
            self._env(mock.url)
            mock.audit.update(outlineOK=False, outlineWhy="大纲称拜相年份与 C3 不符")
            result = histfig.generate("王安石", self.tmp / "veto", no_cbdb=True)
            self.assertEqual(result["status"], "needs_review")
            self.assertTrue(any("大纲称拜相年份与 C3 不符" in w for w in result["quality"]["warnings"]))
            mock.segments[0][0]["basis"] = "C999"
            with self.assertRaisesRegex(RuntimeError, "basis"):
                histfig.generate("王安石", self.tmp / "unknown", no_cbdb=True)
            failed = self.tmp / "unknown-failed" / "raw-response.json"
            self.assertTrue(failed.is_file())                  # the stop is diagnosable afterwards
            raw = json.loads(failed.read_text())
            self.assertIn("outline", raw)
            self.assertIn("basis", raw["error"])
            self.assertFalse((self.tmp / "unknown").exists())

    def test_cbdb_excerpts_and_model_summaries_remain_distinct(self):
        info = {"matched": True, "available": True, "ambiguous": True,
                "person": {"name": "王安石", "id": 123, "birth": 1021, "death": 1086, "dynasty": "宋"},
                "compact": "人物：王安石（1021–1086，宋）", "places": [], "candidates": []}
        with MockDeepSeek() as mock, patch.object(cbdb, "lookup", return_value=info):
            self._env(mock.url)
            mock.review.update(useRecord=True,opening="今天要讲的是北宋的王安石，记住他的朝代和身份，就能和同名人物区分开来。")
            mock.segments[0][0].update(basis="C1", text="王安石生于1021年。")
            out = self.tmp / "mixed"
            result = histfig.generate("王安石", out, request="北宋王安石与变法")
            self.assertEqual(result["coverage"], {"rag": 0, "cbdb": 1, "model": 49, "removed": 0})
            rows = json.loads((out / "lesson.json").read_text())["acts"][0]["narrationSegments"]
            self.assertIn("同名", rows[0]["text"])
            self.assertEqual(rows[0]["citation"]["rawFact"].splitlines()[0], info["compact"])
            self.assertIn("C1",rows[0]["citation"]["evidence_ids"])
            self.assertIn("模型", rows[2]["citation"]["source"])
            with self.assertRaisesRegex(ValueError, "同名"):
                histfig.generate("王安石", self.tmp / "ambiguous")

    def test_premise_leak_and_record_binding(self):
        g = histfig.grounding
        with self.assertRaisesRegex(ValueError, "错误|未经证实"):
            g.check_content({"title": "辛弃疾考中进士之后"}, {"status": "correct", "avoid": ["考中进士"]})
        info = {"matched": True, "person": {"id": 123}, "ambiguous": True,
                "compact": "任官（CBDB 节选）：1080–1082 知州@甲州；1083–1084 知州@乙州\n史料/出处：不要引作证据"}
        facts = g.evidence(info, OUTLINE["events"])
        self.assertNotIn("C3", facts)
        row = g.bind(dict(make_segments()[0][0], basis="C1"), facts, info, OUTLINE["events"])
        self.assertIn("123", row["recordId"])
        self.assertIn("甲州", row["rawFact"])
        self.assertNotIn("乙州", row["rawFact"])
        with self.assertRaisesRegex(ValueError,"同名"):
            g.opening({"status":"ok"},info)
        self.assertEqual("", g.opening({"status": "ok", "hero": "斯提里科"}, {}))
        for bad in ({"1": True}, {"1": True, "2": "false"}, {"1": True, "3": True}):
            with self.assertRaises(ValueError):
                g.check_audit({"outlineOK": True, "supported": bad}, 2)

    @patch.dict(os.environ, {"HISTFIG_THINKING_STYLE":"boolean"})
    def test_boolean_thinking_request(self):
        with patch("urllib.request.urlopen") as send:
            send.return_value.__enter__.return_value.read.return_value = b'{"choices":[{"message":{"content":"{}"}}]}'
            deepseek.chat([], api_key="offline", base_url="https://example.org/v1", thinking="disabled")
            body = json.loads(send.call_args.args[0].data)
            self.assertIs(body["enable_thinking"], False)
            self.assertNotIn("thinking", body)

    def test_review_consistency_and_missing_links(self):
        g = histfig.grounding
        with self.assertRaises(ValueError):
            g.check_review({"status":"unknown","opening":"不能确定","avoid":["错误动作"]})
        with self.assertRaises(ValueError):
            g.check_review({"status":"correct","hero":"甲","topic":"甲的生平","opening":"需纠正","avoid":["无关事件"]}, "甲的生平")
        bad, good = {"events": []}, {"events": ["明确的事件"]}
        self.assertEqual(g.check_links([bad, good]), [good])
        with self.assertRaises(ValueError):
            g.check_links([bad])

    def test_local_retrieval(self):
        r = histfig.retrieval
        lib = r.Library()
        for query, key in [("辛弃疾考中进士怎么入仕", "Rsong401.3"), ("Stilicho 408", "Reb1911.7")]:
            hits = r.search(lib.select(query), query, 3)
            self.assertEqual(next(iter(hits)), key)
        if (r.TEXTS / "songshi_365.txt").exists():
            hits = r.search(lib.select("岳飞"), "十二道金牌班师", 3)
            self.assertIn("班師", next(iter(hits.values()))["text"])
        self.assertFalse(lib.select("林墨川"))
        self.assertFalse(lib.select("刘瑾"))
        self.assertFalse(lib.select("明代刘瑾", "辛弃疾"))
        self.assertTrue(lib.select("明代宦官刘瑾", "劉瑾"))
        with patch.dict(os.environ, {"HISTFIG_RAG": "off"}):
            self.assertFalse(r.Library().select("辛弃疾"))
            self.assertNotEqual(lib.fingerprint(), r.Library().fingerprint())

    def test_retrieval_strict_mode_and_rebuild(self):
        source = self.tmp / "fixture.json"
        url = "https://example.org/fixture"
        passage = "王安石生于抚州临川，此处为本地离线测试专门撰写的一段检索材料正文，供验证使用。"
        source.write_text(json.dumps([{"id": "fixture", "title": "本地测试资料", "url": url,
                                      "aliases": ["王安石"], "passages": [passage]}]), encoding="utf-8")
        with MockDeepSeek() as mock, patch.dict(os.environ, {"HISTFIG_RAG": "strict"}):
            self._env(mock.url)
            with self.assertRaisesRegex(ValueError, "缺少可用的史料"):
                histfig.generate("王安石", self.tmp / "missing", no_cbdb=True)
            os.environ["HISTFIG_SOURCES"] = str(source)
            with self.assertRaisesRegex(RuntimeError, "basis"):
                histfig.generate("王安石", self.tmp / "no_fallback", no_cbdb=True)
            for i,group in enumerate(mock.segments):
                for j,seg in enumerate(group):
                    seg.update(basis="Rfixture.1", text=passage.replace("本地离线测试",f"第{i*10+j+1}次测试"), url="https://invalid.example",
                               rawFact="不可信引文", source="不存在的书")
            out = self.tmp / "rag"
            result = histfig.generate("王安石", out, no_cbdb=True)
            self.assertEqual(result["coverage"]["rag"], 50)
            self.assertEqual(result["coverage"]["model"], 0)
            for call in mock.calls[-8:]:
                self.assertIn(passage, call["user"])
        rebuilt = self.tmp / "rag-rebuilt"
        histfig.rebuild(str(out / "storyboard.json"), rebuilt)
        for folder in (out, rebuilt):
            lesson = json.loads((folder / "lesson.json").read_text(encoding="utf-8"))
            citation = lesson["acts"][0]["narrationSegments"][1]["citation"]
            self.assertEqual(citation["url"], url)
            self.assertEqual(citation["rawFact"], passage)
            self.assertEqual(citation["recordId"], "Rfixture.1")
            self.assertNotIn("不存在的书", citation["source"])
            self.assertIn("查看来源", (folder / "ChronoLens.html").read_text(encoding="utf-8"))

    def test_generate_with_mock(self):
        with MockDeepSeek() as mock:
            self._env(mock.url)
            out = self.tmp / "wanganshi"
            result = histfig.generate("王安石", out, no_cbdb=True, minutes=10)
            self.assertEqual(result["audio"], "browser-tts")
            html_path = Path(result["html"])
            self.assertTrue(html_path.is_file())
            html = html_path.read_text(encoding="utf-8")
            self.assertIn("王安石：熙宁变法的推行者", html)
            self.assertIn("王安石足迹舆图", html)
            self.assertNotIn("北伐足迹舆图", html)
            self.assertNotIn("<script src=", html)
            self.assertNotIn('rel="stylesheet"', html)
            self.assertNotIn("data:image/png;base64", html)
            self.assertIn("portraits.svg", html)  # inlined svg asset key
            self.assertEqual(result["segments"], 50)
            self.assertTrue((out / "storyboard.json").is_file())
            self.assertTrue((out / "lesson.json").is_file())
            self.assertTrue((out / "prompt.txt").is_file())
            raw = json.loads((out / "raw-response.json").read_text(encoding="utf-8"))
            self.assertEqual(raw["usage"]["calls"], 8)  # review + outline + 5 acts + audit
            # every model call requested JSON mode and carried the expected model name
            self.assertTrue(all(c["json_mode"] for c in mock.calls))
            self.assertTrue(all(c["model"] == "mock-model" for c in mock.calls))

    def test_generate_repairs_bad_output(self):
        with MockDeepSeek() as mock:
            mock.fail_outline_once = True
            mock.fail_act_once = {2}
            self._env(mock.url)
            out = self.tmp / "repair"
            result = histfig.generate("王安石", out, no_cbdb=True, minutes=6)
            self.assertTrue(Path(result["html"]).is_file())
            self.assertEqual(result["segments"], 50)
            self.assertTrue(any(c["repair"] for c in mock.calls))

    def test_rebuild_from_storyboard(self):
        with MockDeepSeek() as mock:
            self._env(mock.url)
            out1 = self.tmp / "first"
            histfig.generate("王安石", out1, no_cbdb=True, minutes=10)
        out2 = self.tmp / "rebuilt"
        r2 = histfig.rebuild(str(out1 / "storyboard.json"), out2, minutes=8)
        self.assertTrue(Path(r2["html"]).is_file())
        lesson = json.loads((out2 / "lesson.json").read_text(encoding="utf-8"))
        self.assertEqual(lesson["meta"]["durationMs"], 480_000)
        self.assertIn("王安石：熙宁变法的推行者", Path(r2["html"]).read_text(encoding="utf-8"))

    def test_refuses_existing_out_dir(self):
        out = self.tmp / "exists"
        out.mkdir()
        with self.assertRaises(FileExistsError):
            histfig.generate("王安石", out, no_cbdb=True)

    def test_missing_key_cli(self):
        env = dict(os.environ)
        env.update({"HOME": str(self.tmp), "HISTFIG_API_KEY": "", "DEEPSEEK_API_KEY": "", "HISTFIG_BASE_URL": "http://127.0.0.1:9/v1"})
        proc = subprocess.run([sys.executable, str(SCRIPTS / "histfig.py"), "王安石", "--out", str(self.tmp / "nokey"), "--no-cbdb"],
                              env=env, capture_output=True, text=True, timeout=60)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("API 密钥", proc.stderr)

    def test_check_cli(self):
        proc = subprocess.run([sys.executable, str(SCRIPTS / "histfig.py"), "check"], capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(data["template_ok"])
        self.assertIn("model", data)
        self.assertNotIn("api_key", data)

    def test_browser_render(self):
        try:
            from playwright.sync_api import sync_playwright
        except Exception:
            self.skipTest("playwright not installed")
        with MockDeepSeek() as mock:
            self._env(mock.url)
            out = self.tmp / "browser"
            result = histfig.generate("王安石", out, no_cbdb=True, minutes=10)
        errors = []
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(channel="chrome", headless=True)
            except Exception:
                browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(Path(result["html"]).as_uri())
            page.wait_for_function("document.getElementById('title').textContent.length > 0", timeout=15000)
            self.assertIn("王安石", page.inner_text("#title"))
            self.assertEqual(page.locator("#acts button").count(), 5)
            self.assertGreaterEqual(page.locator("#script .segment").count(), 10)
            self.assertGreaterEqual(page.locator("#chart svg").count(), 1)
            self.assertGreaterEqual(page.locator("#network svg").count(), 1)
            self.assertGreaterEqual(page.locator("#world canvas, #world svg").count(), 1)
            # switch act, click a segment, open QA
            page.locator("#acts button").nth(1).click()
            page.wait_for_timeout(200)
            page.locator("#script .segment").first.click()
            page.locator('[data-do="qa"]').click()
            self.assertTrue(page.locator("#qa").is_visible())
            page.fill("#question", "王安石为什么主张变法？")
            page.press("#question", "Enter")
            page.wait_for_timeout(200)
            self.assertIn("新法", page.inner_text("#qa"))
            page.screenshot(path=str(self.tmp / "shot.png"), full_page=False)
            browser.close()
        self.assertEqual(errors, [])
        self.assertTrue((self.tmp / "shot.png").is_file())


if __name__ == "__main__":
    unittest.main(verbosity=2)
