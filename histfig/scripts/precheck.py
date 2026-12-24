"""Pre-generation subject check: verify the historical person against the local CBDB snapshot.

This gate runs before any DeepSeek call. It never rewrites the generation prompts.
Only verifiable matches proceed (CBDB exact/variant/courtesy-name match, or a curated
local source whose alias matches the request); unknown names stop generation instead
of silently falling back to model knowledge.
"""
from __future__ import annotations

import cbdb
import lesson_checks as checks
import retrieval


class SubjectRejected(checks.NeedsEvidence):
    status = "rejected"
    code = "CBDB_NOT_FOUND"


class SubjectAmbiguous(checks.NeedsEvidence):
    status = "ambiguous"
    code = "CBDB_AMBIGUOUS"


def _rag_subject(text: str) -> dict | None:
    """A unique curated local source whose alias appears in the request, if any."""
    try:
        lib = retrieval.Library()
    except Exception:
        return None
    if lib.mode == "off":
        return None
    query = retrieval.normalize(text)
    if not query:
        return None
    found = []
    for doc in lib.docs:
        aliases = [retrieval.normalize(a) for a in doc.get("aliases", [])]
        if any(a and a in query for a in aliases):
            found.append(doc)
    if len(found) == 1:
        return {"id": found[0].get("id"), "title": found[0].get("title"), "url": found[0].get("url")}
    return None


def check(text: str, db=None, person_id: int | None = None, allow_rag: bool = True) -> dict:
    """Resolve the subject of `text`. Returns a structured status dictionary."""
    text = (text or "").strip()
    if person_id:
        res = cbdb.resolve(text, db=db, person_id=person_id)
    else:
        found = cbdb.extract_person(text, db)
        if found:
            res = cbdb.resolve(found["name"], db=db, request=text)
        else:
            res = {"available": True, "status": "not_found", "matched": False, "ambiguous": False,
                   "candidates": [], "name": "", "reason": "未识别到可核验的人物"}
    status = res.get("status")
    if not res.get("available", False):
        return {"ok": True, "status": "unavailable", "code": "CBDB_UNAVAILABLE",
                "message": res.get("reason", "CBDB 暂不可用，保留原有核验流程"), "anchored": False,
                "person_id": None, "person": None, "candidates": []}
    if status == "matched":
        person = res.get("person") or {}
        return {"ok": True, "status": "matched", "code": "CBDB_MATCH", "message": "",
                "anchored": True, "name": person.get("name") or res.get("name") or "",
                "person_id": res.get("person_id"), "via": res.get("via", "unique"),
                "person": person, "candidates": []}
    if status == "ambiguous":
        name = res.get("name") or ""
        total = res.get("total") or len(res.get("candidates") or [])
        return {"ok": False, "status": "ambiguous", "code": "CBDB_AMBIGUOUS",
                "message": f"「{name}」在当前 CBDB 资料库中有 {total} 位同名人物，请从候选中确认具体是哪一位。",
                "anchored": False, "name": name, "person_id": None, "person": None,
                "candidates": res.get("candidates") or [], "total": total}
    # not_found: an exact curated local source is a real, verifiable alternative (e.g. non-CBDB figures).
    if allow_rag:
        doc = _rag_subject(text)
        if doc:
            return {"ok": True, "status": "rag", "code": "RAG_MATCH",
                    "message": f"CBDB 未收录，已匹配本地检索资料《{doc.get('title') or doc.get('id')}》",
                    "anchored": False, "source": "rag", "document": doc,
                    "person_id": None, "person": None, "candidates": []}
    name = res.get("name") or ""
    if name:
        message = (f"未在当前 CBDB 资料库中匹配到人物「{name}」，请核对姓名/别称（字号、常用异名），"
                   "或换用可核验的历史人物。")
        code = "CBDB_NOT_FOUND"
    else:
        message = ("未能在请求中识别出可在当前 CBDB 资料库中核验的历史人物，请核对姓名/别称，"
                   "或换用可核验的历史人物。")
        code = "NO_PERSON"
    return {"ok": False, "status": "rejected", "code": code, "message": message,
            "anchored": False, "name": name, "person_id": None, "person": None,
            "candidates": [], "fuzzy": res.get("fuzzy") or []}


def ensure(text: str, db=None, person_id: int | None = None, allow_rag: bool = True) -> dict:
    """Like check(), but raises a structured NeedsEvidence subclass when the subject is not accepted."""
    result = check(text, db=db, person_id=person_id, allow_rag=allow_rag)
    if result["ok"]:
        return result
    cls = SubjectAmbiguous if result["status"] == "ambiguous" else SubjectRejected
    exc = cls(result["message"])
    exc.code = result["code"]
    exc.result = result
    raise exc
