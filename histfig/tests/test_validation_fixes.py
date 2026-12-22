"""Regression tests for three generation failures seen on 2026-12-22 (default settings, cbdb_20261212):

- 韩侂胄 refused as "身份待核实": CBDB stores the mixed-script 韓侂胄, opencc s2t gives 韓侂冑, so name variants missed it.
- "events.year 必须为按升序排列的整数": the outline was rejected for event order alone.
- "引用或数量无效 ['余杭']" / ['致仕（733，洛阳）']: a reference spelled in the other script or with a trailing note.

Each fix has negatives: unrelated names stay rejected, invented people still have no CBDB match.
Run: python -m unittest tests.test_validation_fixes (CBDB tests need HISTFIG_DB or the default snapshot).
"""
from __future__ import annotations

import copy
import json
import random
import sqlite3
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
from test_histfig import OUTLINE, histfig, make_segments  # noqa: E402

HAS_OPENCC = cbdb.opencc_available()
HAS_DB = cbdb.find_db() is not None


@unittest.skipUnless(HAS_OPENCC, "opencc-python-reimplemented not installed")
class NameKeyTest(unittest.TestCase):
    def test_mixed_script_names_compare_equal(self):
        self.assertTrue(cbdb.same_name("韩侂胄", "韓侂胄"))      # CBDB's stored form (U+80C4)
        self.assertTrue(cbdb.same_name("韩侂胄", "韓侂冑"))      # opencc's s2t form (U+5191)
        self.assertTrue(cbdb.same_name("苏轼", "蘇軾"))

    def test_different_names_stay_different(self):
        self.assertFalse(cbdb.same_name("韩侂胄", "韩琦"))
        self.assertFalse(cbdb.same_name("林墨川", "林默川"))
        self.assertFalse(cbdb.same_name("", ""))


@unittest.skipUnless(HAS_DB and HAS_OPENCC, "local CBDB snapshot or opencc not present")
class CbdbMatchTest(unittest.TestCase):
    def test_simplified_request_finds_mixed_script_record(self):
        found = cbdb.extract_person("给高中生讲 10 分钟韩侂胄")
        self.assertIsNotNone(found)
        self.assertEqual(found["id"], 3326)
        info = cbdb.lookup("韩侂胄")
        self.assertTrue(info["matched"])
        self.assertEqual(info["person"]["id"], 3326)

    def test_invented_people_still_have_no_match(self):
        for text in ("给高中生讲 10 分钟宋代名臣林墨川", "给高中生讲 10 分钟北宋女词人沈砚秋", "给高中生讲 10 分钟唐代边将裴云谏"):
            self.assertIsNone(cbdb.extract_person(text), text)
        for name in ("林墨川", "沈砚秋", "陆承钧"):
            info = cbdb.lookup(name)
            self.assertFalse(any(c["name"] and cbdb.same_name(c["name"], name) for c in info["candidates"]), name)

    def test_same_name_people_are_all_still_candidates(self):
        db = cbdb.find_db()
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        try:
            for name, stored, births in (("王珪", "王珪", {571, 1019}), ("李贤", "李賢", {654, 1408})):
                total = con.execute("SELECT COUNT(*) FROM BIOG_MAIN WHERE c_name_chn=?", (stored,)).fetchone()[0]
                cands = [c for c in cbdb._candidates(con, name) if c["exact"]]
                self.assertEqual(len(cands), min(total, 40), name)               # the query keeps its LIMIT 40
                self.assertTrue(births <= {c["birth"] for c in cands}, name)
        finally:
            con.close()
        info = cbdb.lookup("张俊")
        self.assertTrue(info["ambiguous"])
        self.assertGreaterEqual(len(info["candidates"]), 2)

    def test_real_names_with_old_variant_logic_still_match(self):
        for name, pid in (("宋璟", 31275), ("周必大", None)):
            info = cbdb.lookup(name)
            self.assertTrue(info["matched"], name)
            if pid:
                self.assertEqual(info["person"]["id"], pid)


class OutlineOrderTest(unittest.TestCase):
    def test_events_out_of_order_are_sorted_not_rejected(self):
        o = copy.deepcopy(OUTLINE)
        random.Random(1).shuffle(o["events"])
        self.assertEqual(checks.outline_errors(o), [])
        self.assertEqual([e["year"] for e in o["events"]], sorted(e["year"] for e in OUTLINE["events"]))

    def test_same_year_events_keep_their_order(self):
        o = copy.deepcopy(OUTLINE)
        last = [e for e in o["events"] if e["year"] == o["events"][-1]["year"]]
        self.assertGreater(len(last), 1)        # the fixture appends two events in the final year
        checks.outline_errors(o)
        self.assertEqual([e["name"] for e in o["events"] if e["year"] == last[0]["year"]], [e["name"] for e in last])

    def test_non_integer_year_is_still_rejected(self):
        for bad in ("1070", 1070.0, None):
            o = copy.deepcopy(OUTLINE)
            o["events"][3]["year"] = bad
            with self.assertRaisesRegex(ValueError, "events.year"):
                checks.outline_errors(o)


class RefsTest(unittest.TestCase):
    @unittest.skipUnless(HAS_OPENCC, "opencc-python-reimplemented not installed")
    def test_other_script_maps_back_to_canonical(self):
        self.assertEqual(checks.refs(["余杭", "杭州"], {"餘杭", "杭州"}, "t"), ["餘杭", "杭州"])
        self.assertEqual(checks.refs(["韩侂胄"], {"韓侂胄"}, "t"), ["韓侂胄"])

    def test_trailing_note_maps_back_to_canonical(self):
        self.assertEqual(checks.refs(["致仕（733，洛阳）"], {"致仕", "拜相"}, "t"), ["致仕"])
        self.assertEqual(checks.refs(["拜相 (1070)"], {"致仕", "拜相"}, "t"), ["拜相"])

    def test_unrelated_names_are_still_rejected(self):
        for values in (["苏州"], ["宋光宗"], ["致仕之后"], ["（733）"]):
            with self.assertRaises(checks.RefError):
                checks.refs(values, {"餘杭", "杭州", "致仕"}, "t")
        with self.assertRaises(checks.RefError):
            checks.refs(None, {"杭州"}, "t")

    def test_two_canonical_names_on_one_key_do_not_map(self):
        with self.assertRaises(checks.RefError):
            checks.refs(["杭州（今）"], {"杭州（临安）", "杭州（钱塘）"}, "t")
        self.assertEqual(checks.refs(["杭州（临安）"], {"杭州（临安）", "杭州（钱塘）"}, "t"), ["杭州（临安）"])

    def test_outline_rewrites_references_to_canonical_spelling(self):
        o = copy.deepcopy(OUTLINE)
        o["events"][1]["location"] = "汴京（今开封）"
        o["routes"][0]["event"] = "进士及第（1042）"
        self.assertEqual(checks.outline_errors(o), [])
        self.assertEqual(o["events"][1]["location"], "汴京")
        self.assertEqual(o["routes"][0]["event"], "进士及第")

    def test_outline_reports_every_bad_reference_for_one_repair(self):
        o = copy.deepcopy(OUTLINE)
        o["events"][1]["location"] = "苏州"
        o["events"][2]["people"] = ["王安石", "宋光宗"]
        with self.assertRaises(ValueError) as cm:
            checks.outline_errors(o)
        self.assertIn("苏州", str(cm.exception))
        self.assertIn("宋光宗", str(cm.exception))

    def test_act_references_are_normalised_and_unknowns_rejected(self):
        group = copy.deepcopy(make_segments()[0])
        event = group[0]["events"][0]
        group[0]["events"] = [event + "（附注）"]
        checks.act_errors(group, OUTLINE, 0, check_text=False)
        self.assertEqual(group[0]["events"], [event])
        group[1]["people"] = ["宋光宗"]
        with self.assertRaisesRegex(ValueError, "宋光宗"):
            checks.act_errors(group, OUTLINE, 0, check_text=False)


class MissingEntryRepairTest(unittest.TestCase):
    """A place or person used in an event but never listed: the repair message must say to add it, and
    the name is still never accepted (宋璟, 2026-12-22: events used 余杭 while locations lacked it)."""

    def bad_outline(self):
        o = copy.deepcopy(OUTLINE)
        o["events"][1]["location"] = "余杭"                    # listed nowhere, in any script (汴京 stays covered)
        o["events"][3]["people"] = ["王安石", "宋光宗"]
        o["routes"][0]["to"] = "余杭"
        return o

    def test_messages_say_add_to_the_list(self):
        with self.assertRaises(ValueError) as cm:
            checks.outline_errors(self.bad_outline())
        msg = str(cm.exception)
        self.assertIn("地点「余杭」不在 locations 中", msg)
        self.assertIn("加入 locations", msg)
        self.assertIn("人物「宋光宗」不在 people 中", msg)
        self.assertEqual(msg.count("余杭"), 2)                 # the event and the route, both reported at once

    def test_listed_after_repair_is_accepted(self):
        o = self.bad_outline()
        o["locations"].append({"name": "餘杭", "modern": "今浙江杭州余杭区", "lon": 119.9, "lat": 30.4})
        o["people"].append({"name": "宋光宗", "role": "皇帝", "relation": "君臣", "description": "测试", "activeYears": [1147, 1200], "color": "orange"})
        self.assertEqual(checks.outline_errors(o), [])
        self.assertEqual(o["events"][1]["location"], "餘杭")    # mapped to the listed spelling

    def test_same_wrong_answer_twice_is_fatal(self):
        bad = self.bad_outline()
        with patch.object(histfig.deepseek, "chat", return_value=(json.dumps(bad, ensure_ascii=False), {})):
            with self.assertRaisesRegex(RuntimeError, "大纲第2次校验失败.*余杭"):
                histfig._ask_json([{"role": "user", "content": "x"}], validate=checks.outline_errors, issues=[], label="大纲")

    def test_act_level_misses_keep_the_copy_message(self):
        group = copy.deepcopy(make_segments()[0])
        group[0]["focus"] = "余杭"
        with self.assertRaisesRegex(ValueError, "请逐字复制清单中的完整名称"):
            checks.act_errors(group, OUTLINE, 0, check_text=False)


class CheckWarningTest(unittest.TestCase):
    def test_missing_opencc_is_a_visible_warning(self):
        with patch.object(cbdb, "opencc_available", return_value=False):
            report = histfig.check()
        self.assertFalse(report["opencc"])
        self.assertTrue(any("opencc" in w for w in report["warnings"]))

    @unittest.skipUnless(HAS_OPENCC, "opencc-python-reimplemented not installed")
    def test_no_warning_when_opencc_is_installed(self):
        report = histfig.check()
        self.assertTrue(report["opencc"])
        self.assertEqual(report["warnings"], [])


if __name__ == "__main__":
    unittest.main()
