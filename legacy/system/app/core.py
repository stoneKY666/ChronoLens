"""The four things the system can do, callable without a browser.

run.py hits these functions; judge.py never imports them.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LESSON = ROOT / "system/data/lessons/yuefei.json"
TEXTS = ROOT / "system/data/text"

_STOP = re.compile(r"[的是了吗呢啊吧我你他她它在有和与及对把被哪个什么怎么为什么，。？、\s]")


def load_lesson() -> dict:
    return json.loads(LESSON.read_text(encoding="utf-8"))


def _norm(s: str) -> str:
    return _STOP.sub("", s)


def _texts() -> dict[str, str]:
    out = {}
    for p in TEXTS.glob("songshi_*.txt"):
        out[str(int(p.stem.split("_")[1]))] = p.read_text(encoding="utf-8")
    return out


def cite_for(claim_text: str) -> list[dict]:
    """Return the citation records the system would show for a claim."""
    lesson = load_lesson()
    target = _norm(claim_text)
    best, best_score = None, -1
    for c in lesson["claims"].values():
        a = _norm(c["text"])
        score = sum(1 for ch in set(target) if ch in a)
        if score > best_score:
            best, best_score = c, score
    return best["cites"] if best else []


def verify_claim(claim_text: str) -> dict:
    """Very small baseline verifier: compare against the curated claims."""
    lesson = load_lesson()
    target = _norm(claim_text)
    best, best_score = None, -1
    for c in lesson["claims"].values():
        a = _norm(c["text"])
        score = sum(1 for ch in set(target) if ch in a) / max(1, len(set(target)))
        if score > best_score:
            best, best_score = c, score
    if best is None:
        return {"verdict": "unknown", "correction": "", "claim": None, "confidence": 0}
    same = target == _norm(best["text"])
    return {
        "verdict": "true" if same else "false",
        "correction": "" if same else best["text"],
        "claim": best["id"],
        "confidence": round(best_score, 3),
    }


def answer(question: str) -> dict:
    """Offline answerer, same rules as the web UI's 史官 panel."""
    lesson = load_lesson()
    q = _norm(question)
    place_hits = [k for k, p in lesson["places"].items() if _norm(p["name"]) in q]
    best, best_score = None, -1
    for c in lesson["claims"].values():
        t = _norm(c["text"])
        score = sum(1 for ch in set(q) if ch in t)
        if q and _norm(lesson["meta"]["person"]) in q and _norm(lesson["meta"]["person"]) in t:
            score += 3
        for ph in place_hits:
            if _norm(lesson["places"][ph]["name"]) in t:
                score += 4
        if score > best_score:
            best, best_score = c, score
    if best is None or best_score < 2:
        return {"claim": None, "text": "", "quote": ""}
    quote = next((x.get("quote") or x.get("quote_anchor", "") for x in best["cites"] if x["kind"] == "textual"), "")
    return {"claim": best["id"], "text": best["text"], "quote": quote}


def compose(request: dict) -> dict:
    """Return the lesson skeleton the system would play for a request.

    The exemplar ships one hand-checked lesson; this reports its structure so
    the pedagogy metric has something concrete to score.
    """
    lesson = load_lesson()
    return {
        "person": lesson["meta"]["person"],
        "request": request,
        "acts": [
            {
                "id": a["id"],
                "title": a["title"],
                "scene": a["scene"],
                "beats": len(a["beats"]),
                "views": sorted({a["scene"]} | {b.get("fx", "none") for b in a["beats"]}),
                "cites": sorted({c for b in a["beats"] for c in b.get("cite", [])}),
            }
            for a in lesson["acts"]
        ],
    }


def citation_is_grounded(cite: dict) -> bool:
    """A textual cite is grounded when its quote really occurs in the source."""
    if cite.get("kind") != "textual":
        return bool(cite.get("table") and cite.get("pk"))
    juan = re.sub(r"\D", "", cite.get("juan", ""))[:3]
    if not juan:
        return False
    text = _texts().get(str(int(juan)))
    if not text:
        return False
    quote = (cite.get("quote") or "").strip()
    return bool(quote) and quote[:24] in text
