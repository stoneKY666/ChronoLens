import json
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import pacing
import compiler
import lesson_checks
import histfig


class TimingTests(unittest.TestCase):
    def test_speech_and_pauses(self):
        groups = [[{"text":"甲"*17+"，"+"乙"*17+"。"} for _ in range(10)] for _ in range(5)]
        lesson = {"acts":[{"narrationSegments":g} for g in groups],"meta":{}}
        self.assertFalse(pacing.errors(groups,10))
        compiler.assign_durations(lesson,10)
        self.assertEqual(sum(s["durationMs"] for g in groups for s in g),600000)
        self.assertGreater(groups[0][-1]["pauseMs"],groups[0][0]["pauseMs"])
        self.assertTrue(all(s["durationMs"]==s["speechMs"]+s["pauseMs"] for g in groups for s in g))
        self.assertEqual(pacing.measure(groups)["spoken"],1700)
        self.assertTrue(pacing.errors(groups,6))
        compiler.assign_durations(lesson,6)
        self.assertTrue(lesson["meta"]["timingConflict"])
        self.assertLessEqual(lesson["meta"]["speechCpm"],200)

    def test_length_and_audit_terms(self):
        for n in (30,42):
            self.assertTrue(pacing.fits("字"*n))
        for t in ("字"*29+"。","字"*42+"。","字"*32+"现有证据","字"*30+"cbdb"):
            self.assertFalse(pacing.fits(t))
        self.assertEqual(pacing.count("  1130年，他说。"),7)
        self.assertTrue(pacing.errors([[{"text":"天"*31}]*10]*5,10))

    def test_prompt_context(self):
        marker = "长"*60+"特别限制"
        o={"acts":[{"summary":marker}],"events":[{"name":"开篇","description":marker}]}
        prompt=histfig.act_prompt("人物",o,0,{})
        self.assertEqual(prompt.count(marker),2)
        row=json.loads(next(t for t in prompt.splitlines() if t.startswith('{"segments":')))["segments"][0]
        self.assertEqual(set(row),{"text","focus","events","people","rawFact"})
        self.assertNotIn("25～60",prompt)

    def test_unchecked_quotes_removed(self):
        o={"quotes":[{"line":"待补内容","title":"卷一"}],"sourceUrl":"javascript:bad"}
        warnings=[]
        lesson_checks.publications(o,{},warnings)
        self.assertEqual(o["quotes"],[])
        self.assertFalse(o["sourceUrl"])
        self.assertTrue(warnings)

    def test_malformed_repair_cannot_replace_opening_or_anchors(self):
        sample={"text":"纠偏。","rawFact":"可信依据","basis":"C1","focus":"甲"}
        pacing.repair([[sample]],"纠偏。",lambda p:{"1":["假"*17]*4},lambda t:None)
        self.assertEqual(sample["text"],"纠偏。")
        self.assertEqual(sample["focus"],"甲")
        self.assertTrue(pacing.errors([[sample]],10))

    def test_prefer_variety_and_handle_an_opening_question(self):
        opening = "甲"*34+"？"
        alt = "乙"*34+"。"
        rows = [{},{}]
        pacing.select(rows,[[opening],[opening,alt]],68,[opening,opening],diverse=True)
        self.assertEqual([r["text"] for r in rows],[opening,alt])
        self.assertTrue(pacing.repetitive("他掌管了钟鼓司。他掌管了钟鼓司。"))

    def test_final_pass_validates_anchors(self):
        row = {"text":"不可靠的原文","rawFact":"仅限测试用的原始证据","basis":"Rtest.1","focus":"甲"}
        def ask(prompt):
            return {"1":["1211年"+"史"*28,"字"*32,"数据库"+"字"*32]}
        changed = pacing.final_pass([[row]],"",[],{"1":False},ask,lambda t:None,lesson_checks.risks)
        self.assertTrue(changed)
        self.assertEqual(row["text"],"字"*32)
        self.assertEqual(row["focus"],"甲")

    def test_intro_cannot_reappear_during_revision(self):
        intro = "我们要讲的是哪一位同名人物呢？"
        rows = [{"text":"字"*34,"basis":"R1.1","rawFact":"测试材料"} for _ in range(2)]
        pacing.final_pass([rows],intro,[],{"1":True,"2":False},
                          lambda p:{"2":[intro+"句"*19]},lambda t:None,lesson_checks.risks)
        self.assertNotIn(intro,rows[1]["text"])

    def test_remove_unsupported_year(self):
        row = {"text":"1234年，"+"字"*34,"rawFact":"无年份","flags":[]}
        self.assertTrue(pacing.reconcile([[row]],{},lesson_checks.risks))
        self.assertEqual(row["text"],"字"*34)
