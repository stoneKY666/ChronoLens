"""The final audit's overall verdict no longer withholds a lesson; deterministic checks still do.

Hard stops kept: the review gate (invented or ambiguous subject), the premise checks (a false premise in the request
may not reappear in the outline), and cbdb_conflicts() against the matched CBDB record. A true lesson whose outline
says more than the CBDB excerpt is not a conflict (周必大 官至左丞相: CBDB has it, the excerpt given to the audit did not).
"""
from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True

import cbdb  # noqa: E402
import lesson_checks as checks  # noqa: E402
from test_histfig import OUTLINE, MockDeepSeek, histfig  # noqa: E402
import test_histfig  # noqa: E402

HAS_OPENCC = cbdb.opencc_available()


def person(name, birth, death, native, entry):
    return {"matched": True, "available": True, "ambiguous": False, "candidates": [],
            "person": {"name": name, "id": 1, "birth": birth, "death": death, "dynasty": "宋",
                       "native": [{"name": n, "lon": 0, "lat": 0} for n in native]},
            "entry": [{"year": y, "desc": d} for y, d in entry], "compact": f"人物：{name}"}


WANG = person("王安石", 1021, 1086, ["臨川"], [(1042, "科舉: 進士(籠統)")])


def outline(**hero):
    o = copy.deepcopy(OUTLINE)
    o["hero"].update(hero)
    return o


class CbdbConflictTest(unittest.TestCase):
    def test_consistent_outline_has_no_conflict(self):
        self.assertEqual(checks.cbdb_conflicts(outline(), WANG), [])

    def test_more_than_cbdb_records_is_not_a_conflict(self):
        o = outline(description="官至宰相，封荆国公，以文章名世，主持熙宁变法。")      # CBDB excerpt need not list these
        o["title"] = "王安石：北宋中兴的改革者"
        self.assertEqual(checks.cbdb_conflicts(o, WANG), [])

    def test_unmatched_record_checks_nothing(self):
        self.assertEqual(checks.cbdb_conflicts(outline(activeYears=[1000, 1100]), {"matched": False}), [])

    def test_life_years(self):
        msgs = checks.cbdb_conflicts(outline(activeYears=[1021, 1090]), WANG)
        self.assertTrue(any("卒年为 1090" in m and "1086" in m for m in msgs))

    def test_jinshi_year_moved(self):                       # the 1151 -> 1160 synthetic negative, on 王安石's 1042
        o = outline()
        e = next(e for e in o["events"] if e["name"] == "进士及第")
        e["year"] = 1050
        self.assertTrue(any("1050" in m and "1042" in m for m in checks.cbdb_conflicts(o, WANG)))

    @unittest.skipUnless(HAS_OPENCC, "opencc-python-reimplemented not installed")
    def test_native_place(self):
        self.assertEqual(checks.cbdb_conflicts(outline(nativePlace="抚州临川"), WANG), [])
        self.assertTrue(any("江宁" in m for m in checks.cbdb_conflicts(outline(nativePlace="江宁"), WANG)))

    def test_jinshi_claim_without_jinshi_record(self):        # t07, x09, x10, x12 style
        for who, native, entry in (("辛弃疾", ["歷城"], [(0, "歸明歸正補官")]), ("苏洵", ["眉山"], [(0, "薦舉 (保任,保舉)")]),
                                   ("海瑞", ["瓊山"], [(1549, "科舉: 鄉貢舉人")]), ("唐寅", ["吳縣"], [(1498, "科舉: 鄉貢舉人")])):
            info = person(who, 1000, 1100, native, entry)
            o = outline(name=who, activeYears=[1000, 1100], nativePlace="")
            o["title"] = f"{who}：从高中状元到封疆大吏"
            self.assertTrue(any("进士或状元" in m for m in checks.cbdb_conflicts(o, info)), who)
            o["title"] = f"{who}：并未考中进士的仕途"                # negated: not a claim
            self.assertEqual([m for m in checks.cbdb_conflicts(o, info) if "进士或状元" in m], [], who)

    def test_someone_elses_jinshi_is_not_the_heros(self):
        info = person("王安石", 1021, 1086, ["臨川"], [(0, "薦舉")])
        o = outline()
        for e in o["events"]:
            e["name"], e["description"] = e["name"].replace("进士及第", "入仕"), e["description"].replace("进士及第", "入仕")
            e["office"] = e.get("office", "").replace("进士", "荐举")
        o["acts"][0]["summary"] = "欧阳修早年进士及第，后来提携王安石。"
        self.assertEqual(checks.cbdb_conflicts(o, info), [])

    def test_event_after_death(self):                         # x11 style: 寇准 (961-1023) and the 1126 Jingkang incident
        o = outline()
        o["events"][-1].update(year=1127, name="靖康之变中的抉择", description="面对金兵南下作出抉择。")
        self.assertTrue(any("1127" in m and "1086" in m for m in checks.cbdb_conflicts(o, WANG)))
        o["events"][-1].update(name="追赠太傅", description="身后追赠。")
        self.assertEqual([m for m in checks.cbdb_conflicts(o, WANG) if "去世" in m], [])


class PipelineStopTest(unittest.TestCase):
    """End to end through the mock model server, reusing the fixtures of test_histfig.EndToEndTests."""
    setUp = test_histfig.EndToEndTests.setUp
    tearDown = test_histfig.EndToEndTests.tearDown
    _env = test_histfig.EndToEndTests._env


def _pipeline(self, info, mutate=None, review=None, request=None):
    with MockDeepSeek() as mock, patch.object(cbdb, "lookup", return_value=info):
        self._env(mock.url)
        mock.review.update(useRecord=info.get("matched", False), **(review or {}))
        if mutate:
            mutate(mock)
        return mock, histfig.generate("王安石", self.tmp / "out", request=request or "王安石")


def test_true_lesson_beyond_excerpt_is_not_stopped(self):
    def mutate(mock):
        mock.outline = outline(description="官至宰相，封荆国公，主持熙宁变法。")
        mock.audit.update(outlineOK=False, outlineWhy="hero.description 官至宰相、封荆国公在材料中无依据")
    _, result = _pipeline(self, WANG, mutate)
    self.assertEqual(result["status"], "needs_review")
    self.assertTrue(any("封荆国公" in w for w in result["quality"]["warnings"]))


def test_cbdb_contradiction_stops_after_one_repair(self):
    def mutate(mock):
        mock.outline = outline(activeYears=[1021, 1090])
    with self.assertRaisesRegex(RuntimeError, "大纲第2次校验失败.*与 CBDB 记录矛盾.*卒年"):
        _pipeline(self, WANG, mutate)
    self.assertTrue((self.tmp / "out-failed" / "raw-response.json").is_file())


def test_false_premise_still_stops(self):                     # the 状元 synthetic negative
    def mutate(mock):
        mock.outline = outline()
        mock.outline["title"] = "王安石：从高中状元到拜相"
    with self.assertRaises(Exception) as cm:
        _pipeline(self, WANG, mutate, review={"status": "correct", "avoid": ["高中状元"], "opening": "王安石是进士及第，并没有高中状元，我们从他的仕途讲起。",
                                               "topic": "王安石进士及第之后的仕途"}, request="王安石高中状元之后的仕途")
    self.assertIn("高中状元", str(cm.exception))


def test_invented_person_still_stops(self):
    with self.assertRaises(histfig.checks.NeedsEvidence):
        _pipeline(self, {"matched": False, "available": True, "ambiguous": False, "candidates": []},
                  review={"status": "unknown", "opening": "林墨川在宋代史料中未见记载，无法确认其身份。", "hero": "林墨川"},
                  request="宋代名臣林墨川")


def test_long_outline_why_is_cut_in_the_warning(self):
    def mutate(mock):
        mock.audit.update(outlineOK=False, outlineWhy="某处与材料不符。" * 80)
    _, result = _pipeline(self, WANG, mutate)
    note = [w for w in result["quality"]["warnings"] if w.startswith("依据核对认为大纲可能有误")]
    self.assertEqual(len(note), 1)
    self.assertTrue(note[0].endswith("…"))
    self.assertLessEqual(len(note[0]), len("依据核对认为大纲可能有误，请复核：") + 301)


class AuditLengthTest(unittest.TestCase):
    """s06 巴慰祖 and p06 韩侂胄 stopped with 'Unterminated string ... line 3 column 17': the reply was cut inside an
    uncapped outlineWhy. The prompt now caps it and asks for supported first; a failed reply is kept for diagnosis."""

    def test_prompt_caps_outline_why_and_puts_supported_first(self):
        p = histfig.grounding.audit_prompt([{"basis": "C1", "text": "x"}], {"C1": "y"}, {}, {}, "王安石")
        self.assertIn("不超过 150 字", p)
        fmt = p.split("格式 JSON", 1)[1]
        self.assertLess(fmt.index('"supported"'), fmt.index('"outlineWhy"'))

    def test_failed_replies_are_kept(self):
        cut = '{\n  "outlineOK": false,\n  "outlineWhy": "大纲中事件'
        with patch.object(histfig.deepseek, "chat", return_value=(cut, {"usage": {}})):
            with self.assertRaises(RuntimeError) as cm:
                histfig._ask_json([{"role": "user", "content": "逐段核对"}])
        failed = cm.exception.failed_calls
        self.assertEqual([f["attempt"] for f in failed], [1, 2])
        self.assertTrue(all(f["content"] == cut and "Unterminated" in f["error"] for f in failed))
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            histfig._save_failure(Path(tmp) / "out", {"raw": {}, "prompts": []}, cm.exception)
            saved = json.loads((Path(tmp) / "out-failed" / "raw-response.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["failed_calls"][1]["content"], cut)


for _f in (test_true_lesson_beyond_excerpt_is_not_stopped, test_cbdb_contradiction_stops_after_one_repair,
           test_false_premise_still_stops, test_invented_person_still_stops,
           test_long_outline_why_is_cut_in_the_warning):
    setattr(PipelineStopTest, _f.__name__, _f)


if __name__ == "__main__":
    unittest.main()
