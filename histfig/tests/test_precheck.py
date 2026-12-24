"""Pre-generation subject gate: CBDB exact/variant/alias lookup, ambiguity, rejection, CLI and server API."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
SCRIPTS = SKILL / "scripts"
REPO = SKILL.parent
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True

import cbdb  # noqa: E402
import precheck  # noqa: E402
from test_histfig import MockDeepSeek, histfig  # noqa: E402

HAS_DB = cbdb.find_db() is not None
HAS_OPENCC = cbdb.opencc_available()


@unittest.skipUnless(HAS_DB, "local CBDB snapshot not present")
class ResolveTest(unittest.TestCase):
    def test_unique_real_person_matches(self):
        for text, pid in (("给高中生讲 10 分钟宋璟：开元名相的刚正与治绩", 31275),
                          ("给高中生讲 10 分钟王安石与熙宁变法", 1762),
                          ("给高中生讲 10 分钟苏轼的贬谪之路", 3767)):
            res = precheck.check(text)
            self.assertTrue(res["ok"], text)
            self.assertEqual(res["status"], "matched")
            self.assertTrue(res["anchored"])
            self.assertEqual(res["person_id"], pid)

    @unittest.skipUnless(HAS_OPENCC, "opencc-python-reimplemented not installed")
    def test_variants_and_aliases_resolve(self):
        for text, pid in (("给高中生讲 10 分钟韩侂胄", 3326), ("给高中生讲 10 分钟武则天", 93663),
                          ("给高中生讲 10 分钟唐太宗", 13060)):
            res = precheck.check(text)
            self.assertEqual(res["status"], "matched", text)
            self.assertEqual(res["person_id"], pid, text)

    def test_same_name_returns_distinguishing_candidates(self):
        res = precheck.check("给高中生讲 10 分钟刘瑾")
        self.assertFalse(res["ok"])
        self.assertEqual(res["status"], "ambiguous")
        self.assertEqual(res["code"], "CBDB_AMBIGUOUS")
        self.assertIn("同名", res["message"])
        self.assertGreaterEqual(len(res["candidates"]), 2)
        first = res["candidates"][0]
        for key in ("id", "name", "dynasty", "birth", "death", "native", "identity"):
            self.assertIn(key, first)
        self.assertIn(132918, [c["id"] for c in res["candidates"]])
        chosen = next(c for c in res["candidates"] if c["id"] == 132918)
        self.assertEqual(chosen["dynasty"], "明")
        self.assertTrue(chosen["native"])
        self.assertTrue(chosen["identity"])

    def test_choosing_candidate_resolves(self):
        res = precheck.check("给高中生讲 10 分钟刘瑾", person_id=132918)
        self.assertTrue(res["ok"])
        self.assertEqual(res["status"], "matched")
        self.assertEqual(res["person_id"], 132918)

    def test_fictional_names_are_rejected_without_claiming_they_never_existed(self):
        for name in ("林墨川", "沈砚秋", "裴云谏", "陆承钧"):
            res = precheck.check(f"给高中生讲 10 分钟{name}")
            self.assertFalse(res["ok"], name)
            self.assertEqual(res["status"], "rejected", name)
            self.assertIn(res["code"], ("CBDB_NOT_FOUND", "NO_PERSON"))
            self.assertIn("CBDB", res["message"])
            self.assertNotIn("绝对不存在", res["message"])
            self.assertNotIn("历史上不存在", res["message"])

    def test_fuzzy_substring_is_not_a_match(self):
        # 孔子仲 is in CBDB, but 孔子 is not the same person; the gate must not silently accept the fuzzy hit.
        self.assertEqual(cbdb.resolve("孔子")["status"], "not_found")
        res = precheck.check("给高中生讲 10 分钟孔子")
        self.assertFalse(res["ok"])
        self.assertEqual(res["status"], "rejected")

    def test_curated_non_cbdb_source_is_allowed(self):
        res = precheck.check("给高中生讲 10 分钟斯提里科")
        self.assertTrue(res["ok"])
        self.assertEqual(res["status"], "rag")
        self.assertFalse(res["anchored"])


@unittest.skipUnless(HAS_DB, "local CBDB snapshot not present")
class GenerateGateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="precheck-test-"))
        self.old_env = {k: os.environ.get(k) for k in ("HISTFIG_BASE_URL", "HISTFIG_MODEL", "HISTFIG_API_KEY", "DEEPSEEK_API_KEY")}
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.addCleanup(self._restore_env)

    def _restore_env(self):
        for k, v in self.old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def _env(self, url):
        os.environ["HISTFIG_BASE_URL"] = url
        os.environ["HISTFIG_MODEL"] = "mock-model"
        os.environ["HISTFIG_API_KEY"] = "test-key"

    def test_rejected_subject_never_calls_the_model_or_creates_output(self):
        with MockDeepSeek() as mock:
            self._env(mock.url)
            out = self.tmp / "fictional"
            with self.assertRaises(precheck.SubjectRejected) as cm:
                histfig.generate("林墨川", out)
            self.assertEqual(mock.calls, [])
            self.assertFalse(out.exists())
            self.assertEqual(cm.exception.status, "rejected")

    def test_ambiguous_subject_stops_with_candidates_and_no_model_call(self):
        with MockDeepSeek() as mock:
            self._env(mock.url)
            out = self.tmp / "ambiguous"
            with self.assertRaises(precheck.SubjectAmbiguous) as cm:
                histfig.generate("刘瑾", out)
            self.assertEqual(mock.calls, [])
            self.assertFalse(out.exists())
            self.assertEqual(cm.exception.status, "ambiguous")
            self.assertIn(132918, [c["id"] for c in cm.exception.result["candidates"]])

    def test_cli_returns_nonzero_and_chinese_structured_message(self):
        env = dict(os.environ)
        env.update({"HOME": str(self.tmp), "HISTFIG_API_KEY": "", "DEEPSEEK_API_KEY": "",
                    "HISTFIG_BASE_URL": "http://127.0.0.1:9/v1"})
        out = self.tmp / "cli-rejected"
        proc = subprocess.run([sys.executable, str(SCRIPTS / "histfig.py"), "林墨川", "--out", str(out)],
                              env=env, capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 3, proc.stderr)
        self.assertIn("CBDB", proc.stderr)
        self.assertIn('"status": "rejected"', proc.stderr)
        self.assertFalse(out.exists())

        out2 = self.tmp / "cli-ambiguous"
        proc2 = subprocess.run([sys.executable, str(SCRIPTS / "histfig.py"), "刘瑾", "--out", str(out2)],
                               env=env, capture_output=True, text=True, timeout=120)
        self.assertEqual(proc2.returncode, 4, proc2.stderr)
        self.assertIn('"status": "ambiguous"', proc2.stderr)
        self.assertIn("132918", proc2.stderr)
        self.assertFalse(out2.exists())


@unittest.skipUnless(HAS_DB, "local CBDB snapshot not present")
class ServerGateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(REPO / "system"))
        import server as web  # noqa: E402
        cls.web = web
        cls.tmp = Path(tempfile.mkdtemp(prefix="web-gate-"))
        cls.old = (web.DATA_DIR, web.JOBS_DIR, web.EXECUTOR, dict(web.JOBS))
        web.DATA_DIR = cls.tmp
        web.JOBS_DIR = cls.tmp / "jobs"
        web.JOBS_DIR.mkdir(parents=True)
        cls.submitted = []

        class FakeExecutor:
            def submit(self, fn, *args, **kwargs):
                cls.submitted.append(args[0] if args else None)

        web.EXECUTOR = FakeExecutor()
        web.JOBS.clear()
        cls.httpd = web.ThreadingHTTPServer(("127.0.0.1", 0), web.Handler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.web.DATA_DIR, cls.web.JOBS_DIR, cls.web.EXECUTOR, jobs = cls.old
        cls.web.JOBS.clear()
        cls.web.JOBS.update(jobs)
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.web.JOBS.clear()
        self.submitted.clear()
        for p in self.web.JOBS_DIR.glob("*"):
            shutil.rmtree(p, ignore_errors=True)

    def post(self, payload):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/generate",
                                     data=json.dumps(payload).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_rejected_request_returns_422_and_writes_nothing(self):
        code, data = self.post({"prompt": "给高中生讲 10 分钟宋代名臣林墨川", "minutes": 10, "audience": "高中生"})
        self.assertEqual(code, 422)
        self.assertEqual(data["status"], "rejected")
        self.assertIn("CBDB", data["message"])
        self.assertEqual(self.web.JOBS, {})
        self.assertEqual(list(self.web.JOBS_DIR.glob("*")), [])
        self.assertEqual(self.submitted, [])

    def test_ambiguous_request_returns_409_with_candidates(self):
        code, data = self.post({"prompt": "给高中生讲 10 分钟刘瑾", "minutes": 10, "audience": "高中生"})
        self.assertEqual(code, 409)
        self.assertEqual(data["status"], "ambiguous")
        self.assertGreaterEqual(len(data["candidates"]), 2)
        self.assertIn(132918, [c["id"] for c in data["candidates"]])
        self.assertEqual(self.web.JOBS, {})
        self.assertEqual(self.submitted, [])

    def test_selected_candidate_and_unique_match_are_accepted(self):
        code, data = self.post({"prompt": "给高中生讲 10 分钟刘瑾", "minutes": 10, "audience": "高中生", "person_id": 132918})
        self.assertEqual(code, 202)
        self.assertEqual(data["status"], "queued")
        self.assertEqual(self.web.JOBS[data["id"]]["person_id"], 132918)
        self.assertEqual(self.web.JOBS[data["id"]]["person"], "劉瑾")

        code2, data2 = self.post({"prompt": "给高中生讲 10 分钟宋璟", "minutes": 10, "audience": "高中生"})
        self.assertEqual(code2, 202)
        self.assertEqual(self.web.JOBS[data2["id"]]["person"], "宋璟")
        self.assertEqual(len(self.submitted), 2)

    def test_invalid_person_id_is_400(self):
        code, data = self.post({"prompt": "给高中生讲 10 分钟刘瑾", "minutes": 10, "audience": "高中生", "person_id": "abc"})
        self.assertEqual(code, 400)
        self.assertEqual(data["status"], "rejected")
        self.assertEqual(self.web.JOBS, {})


if __name__ == "__main__":
    unittest.main(verbosity=2)
