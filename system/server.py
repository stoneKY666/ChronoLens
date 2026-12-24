#!/usr/bin/env python3
"""ChronoLens web system: a text request becomes a playable interactive history lesson.

Run:  python3 system/server.py
Env:  HISTFIG_WEB_PORT (default 8000), HISTFIG_WEB_DATA (job storage), HISTFIG_DB (CBDB path),
      HISTFIG_WEB_TLS_CERT / HISTFIG_WEB_TLS_KEY / HISTFIG_WEB_TLS_PORT (optional HTTPS listener, default port 443)
"""
from __future__ import annotations

import concurrent.futures as cf
import functools
import gzip
import json
import os
import re
import secrets
import ssl
import sys
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parents[1]
HISTFIG_SCRIPTS = ROOT / "histfig" / "scripts"
sys.path.insert(0, str(HISTFIG_SCRIPTS))
sys.dont_write_bytecode = True

import cbdb  # noqa: E402
import histfig  # noqa: E402
import precheck  # noqa: E402

WEB_DIR = Path(__file__).resolve().parent / "web"
DATA_DIR = Path(os.environ.get("HISTFIG_WEB_DATA", str(Path(__file__).resolve().parent / "webapp_data"))).expanduser()
JOBS_DIR = DATA_DIR / "jobs"
ACME_DIR = DATA_DIR / "acme"
DEMO_HTML = ROOT / "demo" / "ChronoLens_new.html"
HOST = os.environ.get("HISTFIG_WEB_HOST", "0.0.0.0")
PORT = int(os.environ.get("HISTFIG_WEB_PORT", "8000"))
MAX_WORKERS = int(os.environ.get("HISTFIG_WEB_WORKERS", "2"))
MAX_ACTIVE = int(os.environ.get("HISTFIG_WEB_MAX_ACTIVE", "6"))
TLS_CERT = os.environ.get("HISTFIG_WEB_TLS_CERT", "")
TLS_KEY = os.environ.get("HISTFIG_WEB_TLS_KEY", "")
TLS_PORT = int(os.environ.get("HISTFIG_WEB_TLS_PORT", "443"))

STEPS = [
    ("cbdb", "CBDB 人物查证"),
    ("outline", "课程大纲编排"),
    ("acts", "分幕讲稿撰写"),
    ("compile", "编译与校验"),
    ("bundle", "打包交互课件"),
]
STAGE_INDEX = {k: i for i, (k, _) in enumerate(STEPS)}
CN_NUM = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}

JOBS: dict[str, dict] = {}
LOCK = threading.RLock()
EXECUTOR = cf.ThreadPoolExecutor(max_workers=MAX_WORKERS)
GZIP_SUFFIXES = {".html", ".css", ".js", ".json", ".svg"}


@functools.lru_cache(maxsize=32)
def gzipped(path: str, mtime_ns: int, size: int) -> bytes:
    """Compressed copy of a static file; keyed by mtime/size so edits invalidate it."""
    return gzip.compress(Path(path).read_bytes(), compresslevel=6)


def now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _cn_int(s: str):
    if s.isdigit():
        return int(s)
    if s in CN_NUM:
        return CN_NUM[s]
    if "十" in s:
        a, _, b = s.partition("十")
        tens = CN_NUM.get(a, 1) if a else 1
        ones = CN_NUM.get(b, 0) if b else 0
        return tens * 10 + ones
    return None


def clean_topic(text: str) -> str:
    t = text.strip().strip("。.!！?？")
    t = re.sub(r"^给?.{0,8}?(同学|学生|高中生|初中生|小学生|大学生|研究生|教师|大众|公众|孩子|成人)?\s*(讲|介绍|说说|讲讲)\s*", "", t)
    t = re.sub(r"^(请|帮我|给我|我想|想)?\s*(用|生成|做|制作)?\s*(一堂|一节)?\s*(关于)?\s*", "", t)
    t = re.sub(r"^[\d一二两三四五六七八九十]+\s*分钟的?\s*", "", t)
    t = re.sub(r"^[，,：:\s]+", "", t).strip()
    return t or text.strip()


def parse_request(text: str) -> dict:
    text = " ".join(text.split())
    minutes = 10
    m = re.search(r"(\d+(?:\.\d+)?|[一二两三四五六七八九十]+)\s*分钟", text)
    if m:
        raw = m.group(1)
        v = int(float(raw)) if re.fullmatch(r"\d+(?:\.\d+)?", raw) else _cn_int(raw)
        if v:
            minutes = max(3, min(20, int(v)))
    audience = "高中生"
    m = re.search(r"(小学生|初中生|高中生|中学生|大学生|研究生|教师|大众|公众|孩子|成人)", text)
    if m:
        audience = m.group(1)
        if audience in ("大众", "公众"):
            audience = "普通大众"
    person = None
    found = cbdb.extract_person(text)
    if found:
        person = found["name"]
        for v in cbdb.name_variants(found["name"]):
            if v in text:
                person = v
                break
    return {"prompt": text, "minutes": minutes, "audience": audience, "person": person, "topic": clean_topic(text)}


def new_job(parsed: dict) -> dict:
    jid = time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)
    return {
        "id": jid,
        "prompt_version": histfig.PROMPT_VERSION,
        "generation_config": parsed["generation_config"],
        "prompt": parsed["prompt"],
        "topic": parsed["topic"],
        "person": parsed["person"],
        "person_id": parsed.get("person_id"),
        "audience": parsed["audience"],
        "minutes": parsed["minutes"],
        "status": "queued",
        "stage": "queued",
        "message": "排队中…",
        "progress": 0.0,
        "steps": [{"key": k, "label": label, "status": "pending", "message": ""} for k, label in STEPS],
        "created_at": now_iso(),
        "started_at": None,
        "finished_at": None,
        "title": None,
        "html": None,
        "stats": None,
        "error": None,
    }


def save_job(job: dict) -> None:
    with LOCK:
        data = json.dumps(job, ensure_ascii=False, indent=2)
    d = JOBS_DIR / job["id"]
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / "job.json.tmp"
    tmp.write_text(data, encoding="utf-8")
    tmp.replace(d / "job.json")


def load_jobs() -> None:
    if not JOBS_DIR.is_dir():
        return
    for p in sorted(JOBS_DIR.glob("*/job.json")):
        try:
            job = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if job.get("status") in ("queued", "running"):
            job["status"] = "error"
            job["error"] = "服务重启，任务中断，请重新生成"
            job["message"] = job["error"]
        with LOCK:
            JOBS[job["id"]] = job


def apply_progress(job: dict, stage: str, message: str, **extra) -> None:
    with LOCK:
        job["stage"] = stage
        job["message"] = message
        idx = STAGE_INDEX.get(stage)
        if idx is not None:
            for i, st in enumerate(job["steps"]):
                if i < idx and st["status"] != "done":
                    st["status"] = "done"
                elif i == idx and st["status"] in ("pending", "error"):
                    st["status"] = "active"
                if i == idx:
                    st["message"] = message
            if stage == "acts":
                total = max(1, int(extra.get("total") or 5))
                done = min(total, int(extra.get("done") or 0))
                job["progress"] = round(0.28 + 0.50 * done / total, 3)
            elif stage == "outline" and extra.get("done"):
                job["progress"] = max(job.get("progress", 0.0), 0.28)
            elif stage == "compile":
                job["progress"] = max(job.get("progress", 0.0), 0.82)
            elif stage == "bundle":
                job["progress"] = max(job.get("progress", 0.0), 0.90)
            else:
                base = [0.04, 0.12, 0.28, 0.82, 0.90][idx]
                job["progress"] = max(job.get("progress", 0.0), base)
        if stage == "done":
            for st in job["steps"]:
                st["status"] = "done"
            job["progress"] = 1.0


def run_job(job_id: str) -> None:
    with LOCK:
        job = JOBS.get(job_id)
        if not job:
            return
        job["status"] = "running"
        job["started_at"] = now_iso()
        out_dir = JOBS_DIR / job_id / "out"
    save_job(job)

    def progress(stage: str, message: str, **extra) -> None:
        apply_progress(job, stage, message, **extra)
        save_job(job)

    try:
        result = histfig.generate(
            job["person"] or job["topic"],
            str(out_dir),
            topic=job["topic"],
            request=job["prompt"],
            audience=job["audience"],
            minutes=job["minutes"],
            progress=progress,
            person_id=job.get("person_id"),
            cache=os.getenv("HISTFIG_KOKORO_CACHE") or None,
        )
        summary, act_titles = "", []
        try:
            sb = json.loads((out_dir / "storyboard.json").read_text(encoding="utf-8"))
            outline = sb.get("outline") if isinstance(sb.get("outline"), dict) else {}
            summary = str(outline.get("summary") or "")
            act_titles = [str(a.get("title")) for a in (outline.get("acts") or [])
                          if isinstance(a, dict) and a.get("title")]
        except Exception:
            pass
        with LOCK:
            job["status"] = result.get("status", "done")
            job["finished_at"] = now_iso()
            job["title"] = result.get("title")
            job["summary"] = summary
            job["act_titles"] = act_titles
            job["html"] = f"/lessons/{job_id}/ChronoLens.html"
            job["stats"] = {k: result.get(k) for k in ("acts", "segments", "duration_ms", "grounding", "coverage", "quality", "model", "usage", "seconds", "bytes", "audio")}
            job["message"] = {"needs_review":"证据待复核，仅供预览"}.get(job["status"], "课件已生成")
            job["progress"] = 1.0
            for st in job["steps"]:
                st["status"] = "done"
    except Exception as exc:  # noqa: BLE001
        with LOCK:
            job["status"] = getattr(exc, "status", "error")
            job["finished_at"] = now_iso()
            job["error"] = str(exc)
            job["message"] = "生成失败：" + str(exc)
            idx = STAGE_INDEX.get(job.get("stage"))
            if idx is not None:
                job["steps"][idx]["status"] = "error"
                job["steps"][idx]["message"] = str(exc)
    save_job(job)


def public_job(job: dict) -> dict:
    return {k: job.get(k) for k in ("id", "prompt", "topic", "person", "audience", "minutes", "status", "stage",
                                    "message", "progress", "created_at", "title", "summary", "act_titles",
                                    "html", "stats", "error")}


class Handler(BaseHTTPRequestHandler):
    server_version = "ChronoLens/1.0"
    timeout = 120  # per socket operation; drops idle or stalled clients instead of pinning a thread

    def log_message(self, fmt, *args):
        sys.stderr.write("[web] " + (fmt % args) + "\n")

    def _json(self, code: int, obj) -> None:
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _file(self, path: Path, cache: str = "no-cache") -> None:
        if not path.is_file():
            return self._json(404, {"error": "not found"})
        st = path.stat()
        gz = (path.suffix.lower() in GZIP_SUFFIXES and st.st_size > 1024
              and "gzip" in (self.headers.get("Accept-Encoding") or ""))
        data = gzipped(str(path), st.st_mtime_ns, st.st_size) if gz else path.read_bytes()
        ctype = {
            ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
            ".js": "application/javascript; charset=utf-8", ".json": "application/json; charset=utf-8",
            ".png": "image/png", ".svg": "image/svg+xml", ".mp3": "audio/mpeg",
        }.get(path.suffix.lower(), "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        self.send_header("Vary", "Accept-Encoding")
        if gz:
            self.send_header("Content-Encoding", "gzip")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        p = unquote(urlparse(self.path).path)
        if p in ("/", "/index.html"):
            return self._file(WEB_DIR / "index.html")
        if p in ("/app.css", "/app.js", "/favicon.svg"):
            return self._file(WEB_DIR / p.lstrip("/"))
        m = re.fullmatch(r"/\.well-known/acme-challenge/([A-Za-z0-9_-]+)", p)
        if m:  # HTTP-01 tokens written by `lego --http.webroot <data>/acme`
            return self._file(ACME_DIR / ".well-known" / "acme-challenge" / m.group(1), cache="no-store")
        if p == "/healthz":
            with LOCK:
                active = sum(1 for j in JOBS.values() if j.get("status") in ("queued", "running"))
            return self._json(200, {"ok": True, "jobs": len(JOBS), "active": active})
        if p in ("/demo", "/demo/ChronoLens.html", "/demo/ChronoLens_new.html"):
            return self._file(DEMO_HTML, cache="public, max-age=3600")
        if p == "/api/jobs":
            with LOCK:
                items = [public_job(j) for j in sorted(JOBS.values(), key=lambda j: j.get("created_at") or "", reverse=True)[:60]]
            return self._json(200, {"jobs": items})
        m = re.fullmatch(r"/api/jobs/([A-Za-z0-9_-]+)", p)
        if m:
            with LOCK:
                job = JOBS.get(m.group(1))
                if not job:
                    return self._json(404, {"error": "任务不存在"})
                return self._json(200, job)
        m = re.fullmatch(r"/lessons/([A-Za-z0-9_-]+)/([A-Za-z0-9_.-]+)", p)
        if m:
            jid, fn = m.group(1), m.group(2)
            if fn not in ("ChronoLens.html", "preview.png", "lesson.json"):
                return self._json(404, {"error": "not found"})
            with LOCK:
                job = JOBS.get(jid)
            if not job or job.get("status") not in ("done","incomplete","needs_review"):
                return self._json(404, {"error": "课件尚未生成"})
            return self._file(JOBS_DIR / jid / "out" / fn, cache="no-cache")
        return self._json(404, {"error": "not found"})

    def do_POST(self):
        p = unquote(urlparse(self.path).path)
        if p != "/api/generate":
            return self._json(404, {"error": "not found"})
        n = int(self.headers.get("Content-Length") or 0)
        if n > 8192:
            return self._json(413, {"error": "请求过大"})
        try:
            body = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        except Exception:
            return self._json(400, {"error": "请求格式错误"})
        text = str(body.get("prompt") or "").strip()
        if len(text) < 2 or len(text) > 300:
            return self._json(400, {"error": "请输入 2 到 300 字的历史主题"})
        parsed = parse_request(text)
        try:
            if body.get("minutes"):
                parsed["minutes"] = max(3, min(20, int(body["minutes"])))
            if body.get("audience"):
                parsed["audience"] = str(body["audience"]).strip()[:20] or parsed["audience"]
        except Exception:
            pass
        person_id = body.get("person_id")
        if person_id not in (None, ""):
            try:
                person_id = int(person_id)
            except (TypeError, ValueError):
                return self._json(400, {"status": "rejected", "code": "INVALID_PERSON_ID",
                                        "error": "人物编号无效，请重新选择候选人物"})
        else:
            person_id = None
        gate = precheck.check(text, person_id=person_id)
        if not gate.get("ok"):
            payload = {"status": gate.get("status", "rejected"), "code": gate.get("code", "CBDB_NOT_FOUND"),
                       "error": gate.get("message", ""), "message": gate.get("message", ""),
                       "name": gate.get("name", ""), "candidates": gate.get("candidates", [])}
            return self._json(409 if payload["status"] == "ambiguous" else 422, payload)
        if gate.get("status") == "matched":
            parsed["person"] = gate.get("name") or parsed["person"]
            parsed["person_id"] = gate.get("person_id")
        else:
            parsed["person_id"] = person_id
        cfg = histfig.deepseek.config()
        parsed["generation_config"] = [cfg["model"], cfg["thinking"], histfig.retrieval.Library().fingerprint(),
                                       cbdb.snapshot_version(), os.getenv("HISTFIG_REPAIR_MODEL",""),
                                       parsed.get("person_id")]
        with LOCK:
            # Same request already finished: reuse it instead of spending another model call.
            for job in JOBS.values():
                if (job.get("prompt_version") == histfig.PROMPT_VERSION
                        and job.get("generation_config") == parsed["generation_config"]
                        and job.get("status") == "done" and job.get("prompt") == parsed["prompt"]
                        and job.get("minutes") == parsed["minutes"] and job.get("audience") == parsed["audience"]):
                    return self._json(200, job)
            active = sum(1 for j in JOBS.values() if j.get("status") in ("queued", "running"))
            if active >= MAX_ACTIVE:
                return self._json(429, {"error": "当前生成任务较多，请稍候再试"})
            job = new_job(parsed)
            JOBS[job["id"]] = job
        save_job(job)
        EXECUTOR.submit(run_job, job["id"])
        return self._json(202, job)


def start_tls() -> ThreadingHTTPServer | None:
    """Optional HTTPS listener; the certificate is re-read when renewed, so no restart is needed."""
    if not (TLS_CERT and TLS_KEY and Path(TLS_CERT).is_file() and Path(TLS_KEY).is_file()):
        return None
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(TLS_CERT, TLS_KEY)
    httpsd = ThreadingHTTPServer((HOST, TLS_PORT), Handler)
    httpsd.daemon_threads = True
    # Handshake in the handler thread, not in accept(), so one slow client cannot stall the listener.
    httpsd.socket = ctx.wrap_socket(httpsd.socket, server_side=True, do_handshake_on_connect=False)

    def reload_cert() -> None:
        seen = Path(TLS_CERT).stat().st_mtime_ns
        while True:
            time.sleep(600)
            try:
                mtime = Path(TLS_CERT).stat().st_mtime_ns
                if mtime != seen:
                    ctx.load_cert_chain(TLS_CERT, TLS_KEY)
                    seen = mtime
                    print("TLS certificate reloaded", flush=True)
            except Exception as exc:  # noqa: BLE001
                print(f"TLS certificate reload failed: {exc}", flush=True)

    threading.Thread(target=httpsd.serve_forever, daemon=True).start()
    threading.Thread(target=reload_cert, daemon=True).start()
    print(f"ChronoLens web listening on https://{HOST}:{TLS_PORT}", flush=True)
    return httpsd


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    JOBS_DIR.mkdir(parents=True, exist_ok=True)
    load_jobs()
    httpd = ThreadingHTTPServer((HOST, PORT), Handler)
    httpd.daemon_threads = True
    httpsd = start_tls()
    print(f"ChronoLens web listening on http://{HOST}:{PORT} (data: {DATA_DIR})", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
        if httpsd:
            httpsd.server_close()


if __name__ == "__main__":
    main()
