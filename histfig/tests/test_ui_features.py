"""Browser tests for the course-library search UI, the subject-check card and the 3D map focus/zoom."""
from __future__ import annotations

import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
SCRIPTS = SKILL / "scripts"
REPO = SKILL.parent
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True

try:
    from playwright.sync_api import sync_playwright
except Exception:  # pragma: no cover
    sync_playwright = None

import bundle  # noqa: E402
import compiler  # noqa: E402
import cbdb  # noqa: E402
from test_histfig import OUTLINE, make_segments  # noqa: E402


def launch(p):
    try:
        return p.chromium.launch(channel="chrome", headless=True, args=["--use-gl=swiftshader", "--enable-webgl"])
    except Exception:
        return p.chromium.launch(headless=True, args=["--use-gl=swiftshader", "--enable-webgl"])


def make_job(jid, title, grounding, minutes, summary="", acts=()):
    return {
        "id": jid, "prompt_version": "x", "prompt": f"给高中生讲 {minutes} 分钟{title}",
        "topic": title, "person": title[:2], "audience": "高中生", "minutes": minutes,
        "status": "done", "stage": "done", "message": "课件已生成", "progress": 1.0, "steps": [],
        "created_at": "2026-12-24 10:00:00", "title": title, "summary": summary,
        "act_titles": list(acts), "html": f"/lessons/{jid}/ChronoLens.html",
        "stats": {"grounding": grounding, "acts": 5, "segments": 50, "duration_ms": minutes * 60000},
        "error": None,
    }


@unittest.skipUnless(sync_playwright, "playwright not installed")
@unittest.skipUnless(cbdb.find_db() is not None, "local CBDB snapshot not present")
class WebUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(REPO / "system"))
        import server as web  # noqa: E402
        cls.web = web
        cls.tmp = Path(tempfile.mkdtemp(prefix="web-ui-"))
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
        self.web.JOBS.update({j["id"]: j for j in [
            make_job("j1", "宋璟：开元名相的刚正与治绩", "cbdb", 10, "宋璟在开元年间辅佐唐玄宗，以刚正著称。", ["初入仕途", "拜相开元"]),
            make_job("j2", "科举制度概览", "model-only", 5, "简要介绍科举制度的演变。", ["起源", "发展"]),
            make_job("j3", "张居正与万历新政", "cbdb", 15, "张居正主持万历新政，推行一条鞭法。", ["入阁", "新政"]),
            make_job("j4", "斯提里科与西罗马", "rag", 10, "罗马将领斯提里科的生平。", ["崛起", "危机"]),
        ]})
        self.pw = sync_playwright().start()
        self.browser = launch(self.pw)
        self.page = self.browser.new_page(viewport={"width": 1280, "height": 900})
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))

    def tearDown(self):
        self.browser.close()
        self.pw.stop()
        self.assertEqual(self.errors, [])

    def open_app(self):
        self.page.goto(f"http://127.0.0.1:{self.port}/")
        self.page.wait_for_selector("#cards .card")
        return self.page

    def test_gallery_keyword_filters_empty_state_and_refresh(self):
        page = self.open_app()
        self.assertIn("共 5 门课，当前显示 5 门", page.inner_text("#galleryCount"))
        self.assertEqual(page.locator("#cards .card").count(), 5)

        # keyword over title / summary / act title / tag, with debounce
        page.fill("#gallerySearch", "宋璟")
        page.wait_for_timeout(350)
        self.assertIn("当前显示 1 门", page.inner_text("#galleryCount"))
        self.assertEqual(page.locator("#cards .card-title").all_inner_texts(), ["宋璟：开元名相的刚正与治绩"])
        page.fill("#gallerySearch", "一条鞭法")
        page.wait_for_timeout(350)
        self.assertEqual(page.locator("#cards .card-title").all_inner_texts(), ["张居正与万历新政"])
        page.fill("#gallerySearch", "拜相开元")
        page.wait_for_timeout(350)
        self.assertEqual(page.locator("#cards .card-title").all_inner_texts(), ["宋璟：开元名相的刚正与治绩"])
        page.fill("#gallerySearch", "模型知识")
        page.wait_for_timeout(350)
        self.assertEqual(page.locator("#cards .card-title").all_inner_texts(), ["科举制度概览"])
        page.click("#galleryClearSearch")
        page.wait_for_timeout(150)
        self.assertIn("当前显示 5 门", page.inner_text("#galleryCount"))

        # combined source + duration filters
        page.click('[data-source="cbdb"]')
        self.assertIn("当前显示 3 门", page.inner_text("#galleryCount"))
        page.click('[data-duration="10"]')
        titles = page.locator("#cards .card-title").all_inner_texts()
        self.assertEqual(len(titles), 2)
        self.assertIn("宋璟：开元名相的刚正与治绩", titles)
        page.click('[data-source="model"]')
        self.assertIn("当前显示 0 门", page.inner_text("#galleryCount"))
        self.assertEqual(page.locator("#cards .empty").count(), 1)
        self.assertIn("没有找到匹配的课程", page.inner_text("#cards .empty"))

        # clear filters button in the empty state
        page.click("[data-clear-filters]")
        self.assertIn("当前显示 5 门", page.inner_text("#galleryCount"))
        self.assertEqual(page.input_value("#gallerySearch"), "")

        # refresh keeps the active query and filter
        page.fill("#gallerySearch", "张居正")
        page.wait_for_timeout(300)
        page.click('[data-source="cbdb"]')
        page.click("#refreshGallery")
        page.wait_for_timeout(450)
        self.assertEqual(page.input_value("#gallerySearch"), "张居正")
        self.assertEqual(page.locator('[data-source="cbdb"]').get_attribute("aria-pressed"), "true")
        self.assertIn("当前显示 1 门", page.inner_text("#galleryCount"))
        self.assertEqual(page.locator("#cards .card-title").all_inner_texts(), ["张居正与万历新政"])

    def test_precheck_card_rejects_and_candidate_resubmits(self):
        self.web.JOBS.clear()
        page = self.open_app()
        before = page.locator("#cards .card").count()
        page.fill("#prompt", "给高中生讲 10 分钟宋代名臣林墨川")
        page.click("#generate")
        page.wait_for_selector("#precheck:not([hidden])")
        text = page.inner_text("#precheck")
        self.assertIn("人物核验未通过", text)
        self.assertIn("CBDB", text)
        self.assertIn("修改输入", text)
        self.assertEqual(self.web.JOBS, {})
        self.assertEqual(self.submitted, [])
        self.assertEqual(page.locator("#cards .card").count(), before)

        page.fill("#prompt", "给高中生讲 10 分钟刘瑾")
        page.click("#generate")
        page.wait_for_selector("#precheck .candidate")
        self.assertIn("同名", page.inner_text("#precheck"))
        first = page.locator("#precheck .candidate").first
        meta = first.inner_text()
        self.assertIn("明", meta)
        self.assertIn("籍贯", meta)
        self.assertIn("身份", meta)
        self.assertIn("132918", meta)
        first.click()
        page.wait_for_timeout(700)
        self.assertEqual(len(self.web.JOBS), 1)
        job = next(iter(self.web.JOBS.values()))
        self.assertEqual(job["person_id"], 132918)
        self.assertTrue(page.locator("#precheck").is_hidden())


@unittest.skipUnless(sync_playwright, "playwright not installed")
class MapFocusUITest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="map-ui-"))
        lesson, ui = compiler.compile_lesson(OUTLINE, make_segments(), None, request="王安石", minutes=10, model_label="mock")
        result = bundle.build_html(lesson, ui, cls.tmp / "out", audio="browser")
        cls.html = Path(result["html"]).resolve()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.pw = sync_playwright().start()
        self.browser = launch(self.pw)
        self.page = self.browser.new_page(viewport={"width": 1440, "height": 900})
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.add_init_script("window.speechSynthesis && (window.speechSynthesis.speak=()=>{});")
        self.page.goto(self.html.as_uri())
        self.page.wait_for_selector("#world canvas", timeout=15000)
        self.page.wait_for_timeout(1200)
        self.initial = self.debug()

    def tearDown(self):
        self.browser.close()
        self.pw.stop()
        self.assertEqual(self.errors, [])

    def debug(self):
        return self.page.evaluate("window.__chronolensDebug.sandbox()")

    def project(self, pid):
        return self.page.evaluate("id => window.__chronolensDebug.project(id)", pid)

    def test_hub_edge_isolated_focus_and_viewport_coverage(self):
        page = self.page
        # Hub node 汴京 (loc_1) has routes to four places.
        page.locator('.cityTag[data-place="loc_1"]').click()
        page.wait_for_timeout(1300)
        self.assertEqual(page.evaluate("window.__chronolensDebug.focus()"), "loc_1")
        self.assertEqual(sorted(page.evaluate("window.__chronolensDebug.related()")), ["loc_0", "loc_2", "loc_4", "loc_5"])
        self.assertTrue(page.locator("#mapFocus").is_visible())
        bar = page.inner_text("#mapFocus")
        self.assertIn("汴京", bar)
        self.assertIn("关联 4 地", bar)
        self.assertEqual(page.locator(".cityTag.focus").count(), 1)
        self.assertEqual(page.locator(".cityTag.related").count(), 4)
        d = self.debug()
        self.assertGreaterEqual(d["distance"], d["minDistance"])
        self.assertLessEqual(d["distance"], d["maxDistance"])
        proj = self.project("loc_1")
        self.assertLess(abs(proj["x"] - proj["width"] / 2), 6)
        self.assertLess(abs(proj["y"] - proj["height"] / 2), 6)
        area = page.locator("#mapArea").bounding_box()
        for pid in ("loc_0", "loc_2", "loc_4", "loc_5"):
            tag = page.locator(f'.cityTag[data-place="{pid}"]')
            self.assertTrue(tag.is_visible(), pid)
            box = tag.bounding_box()
            self.assertGreaterEqual(box["x"], area["x"] - 1, pid)
            self.assertLessEqual(box["x"] + box["width"], area["x"] + area["width"] + 1, pid)
            self.assertGreaterEqual(box["y"], area["y"] - 1, pid)
            self.assertLessEqual(box["y"] + box["height"], area["y"] + area["height"] + 1, pid)

        # Edge node 临川 (loc_0) with one route to 汴京.
        page.locator('.cityTag[data-place="loc_0"]').click()
        page.wait_for_timeout(1300)
        self.assertEqual(page.evaluate("window.__chronolensDebug.focus()"), "loc_0")
        self.assertEqual(page.evaluate("window.__chronolensDebug.related()"), ["loc_1"])
        d = self.debug()
        proj = self.project("loc_0")
        self.assertLess(abs(proj["x"] - proj["width"] / 2), 6)
        self.assertLess(abs(proj["y"] - proj["height"] / 2), 6)

        # Isolated node: no related places -> local view, clamped above minDistance.
        page.keyboard.press("Escape")
        page.wait_for_timeout(1100)
        page.evaluate("window.__chronolensDebug.focusAt('loc_6', [])")
        page.wait_for_timeout(1200)
        d = self.debug()
        self.assertEqual(d["focus"]["id"], "loc_6")
        self.assertEqual(d["focus"]["related"], [])
        self.assertLess(d["distance"], self.initial["distance"] * 0.75)
        self.assertGreaterEqual(d["distance"], d["minDistance"])
        self.assertLessEqual(d["distance"], d["maxDistance"])
        proj = self.project("loc_6")
        self.assertLess(abs(proj["x"] - proj["width"] / 2), 6)
        self.assertLess(abs(proj["y"] - proj["height"] / 2), 6)

    def test_fallback_neighbors_and_reset_controls(self):
        page = self.page
        self.assertEqual(page.evaluate("""window.__chronolensDebug.relatedPlaces('loc_6', {
            timelineEvents:[{id:'e1', locationId:'loc_6'}], routes:[], acts:[{narrationSegments:[{highlightEventIds:['e1']}]}]})"""), [])
        self.assertEqual(page.evaluate("""window.__chronolensDebug.relatedPlaces('loc_6', {
            timelineEvents:[{id:'e1', locationId:'loc_6'}], routes:[],
            acts:[{narrationSegments:[{highlightEventIds:['e1']}, {highlightEventIds:[], cameraAction:{focusLocationId:'loc_5'}}]}]})"""), ["loc_5"])

        page.locator('.cityTag[data-place="loc_1"]').click()
        page.wait_for_timeout(1200)
        page.click("#mapFocusReset")
        page.wait_for_timeout(1200)
        self.assertIsNone(page.evaluate("window.__chronolensDebug.focus()"))
        self.assertTrue(page.locator("#mapFocus").is_hidden())
        self.assertLess(abs(self.debug()["distance"] - self.initial["distance"]), 1.5)

        page.locator('.cityTag[data-place="loc_1"]').click()
        page.wait_for_timeout(1100)
        page.keyboard.press("Escape")
        page.wait_for_timeout(1100)
        self.assertIsNone(page.evaluate("window.__chronolensDebug.focus()"))
        self.assertLess(abs(self.debug()["distance"] - self.initial["distance"]), 1.5)

        page.locator('.cityTag[data-place="loc_1"]').click()
        page.wait_for_timeout(1100)
        box = page.locator("#world canvas").bounding_box()
        page.mouse.click(box["x"] + 15, box["y"] + box["height"] - 15)
        page.wait_for_timeout(1100)
        self.assertIsNone(page.evaluate("window.__chronolensDebug.focus()"))
        self.assertLess(abs(self.debug()["distance"] - self.initial["distance"]), 1.5)

    def test_manual_interaction_and_playback_take_control(self):
        page = self.page
        box = page.locator("#world canvas").bounding_box()
        page.locator('.cityTag[data-place="loc_1"]').click()
        page.wait_for_timeout(1100)
        page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        page.mouse.wheel(0, -260)
        page.wait_for_timeout(350)
        self.assertIsNone(page.evaluate("window.__chronolensDebug.focus()"))
        self.assertFalse(self.debug()["flying"])
        self.assertTrue(page.locator("#mapFocus").is_hidden())

        page.locator('.cityTag[data-place="loc_1"]').click()
        page.wait_for_timeout(1100)
        page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        page.mouse.down()
        page.mouse.move(box["x"] + box["width"] / 2 + 90, box["y"] + box["height"] / 2 + 25, steps=8)
        page.mouse.up()
        page.wait_for_timeout(350)
        self.assertIsNone(page.evaluate("window.__chronolensDebug.focus()"))
        self.assertFalse(self.debug()["flying"])

        page.locator('.cityTag[data-place="loc_1"]').click()
        page.wait_for_timeout(1100)
        page.click("#play")
        page.wait_for_timeout(350)
        self.assertIsNone(page.evaluate("window.__chronolensDebug.focus()"))
        self.assertTrue(page.locator("#mapFocus").is_hidden())


if __name__ == "__main__":
    unittest.main(verbosity=2)
