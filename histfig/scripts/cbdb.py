"""Read-only CBDB lookup for histfig.

The snapshot is optional: when legacy/system/data/cbdb.sqlite3 is missing the
generator falls back to model knowledge and records that in the lesson.
"""
from __future__ import annotations

from collections import defaultdict
from functools import lru_cache
import os
import sqlite3
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = REPO_ROOT / "legacy" / "system" / "data" / "cbdb.sqlite3"
DEPLOY_DB = REPO_ROOT / "system" / "data" / "cbdb.sqlite3"
DY = {6: "唐", 15: "宋", 19: "明", 20: "清", 18: "元"}


def find_db(path: str | Path | None = None) -> Path | None:
    if path:
        p = Path(path).expanduser()
        return p if p.is_file() else None
    env = os.environ.get("HISTFIG_DB")
    if env:
        p = Path(env).expanduser()
        return p if p.is_file() else None
    for p in (DEFAULT_DB, DEPLOY_DB):
        if p.is_file():
            return p
    return None


def snapshot_version() -> list[int] | None:
    """Invalidate the lesson cache when the optional local snapshot changes."""
    path = find_db()
    if path is None:
        return None
    stat = path.stat()
    return [stat.st_size, stat.st_mtime_ns]


@lru_cache(maxsize=2)
def _converter(conv):
    from opencc import OpenCC
    return OpenCC(conv)


def opencc_available() -> bool:
    try:
        _converter("t2s")
        return True
    except Exception:
        return False


def simplified(name: str) -> str:
    """Comparison key for names: simplified script. Identity when opencc is missing."""
    try:
        return _converter("t2s").convert(name)
    except Exception:
        return name


def same_name(a: str, b: str) -> bool:
    """苏轼 == 蘇軾, and 韩侂胄 == CBDB's mixed-script 韓侂胄 (opencc s2t gives 韓侂冑, so variants alone miss it)."""
    return bool(a) and bool(b) and simplified(a) == simplified(b)


@lru_cache(maxsize=2)
def _name_index(path: str, mtime_ns: int) -> dict:
    """simplified(c_name_chn) -> stored spellings. Built once per snapshot (about 2 s), so each lookup stays one dict read."""
    con = _connect(Path(path))
    try:
        idx = defaultdict(set)
        for (n,) in con.execute("SELECT DISTINCT c_name_chn FROM BIOG_MAIN WHERE c_name_chn IS NOT NULL AND c_name_chn<>''"):
            idx[simplified(n)].add(n)
        return {k: tuple(sorted(v)) for k, v in idx.items()}
    finally:
        con.close()


def stored_names(con: sqlite3.Connection, name: str) -> list[str]:
    """Every spelling of `name` stored in BIOG_MAIN, matched on the simplified key on both sides."""
    try:
        path = next(r[2] for r in con.execute("PRAGMA database_list") if r[1] == "main")
        if not path:
            return []
        return list(_name_index(path, Path(path).stat().st_mtime_ns).get(simplified(name), ()))
    except (sqlite3.Error, OSError, StopIteration):
        return []


def name_variants(name: str) -> list[str]:
    """Simplified/traditional variants so 苏轼 also finds CBDB's 蘇軾."""
    vals = [name]
    try:
        for conv in ("s2t", "t2s"):
            v = _converter(conv).convert(name)
            if v and v not in vals:
                vals.append(v)
    except Exception:
        pass
    return vals


def _connect(db: Path) -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA query_only=ON")
    return con


def _counts(con, table, ids):
    if not ids:
        return {}
    try:
        ph = ",".join("?" * len(ids))
        return dict(con.execute(f"SELECT c_personid, COUNT(*) FROM {table} "
                                f"WHERE c_personid IN ({ph}) GROUP BY c_personid", ids))
    except sqlite3.Error:
        return {}


def _candidates(con: sqlite3.Connection, name: str) -> list[dict]:
    vs = list(dict.fromkeys([*name_variants(name), *stored_names(con, name)]))
    ph = ",".join("?" * len(vs))
    likes = " OR ".join("c_name_chn LIKE ?" for _ in vs)
    rows = con.execute(
        f"""SELECT c_personid, c_name_chn, c_birthyear, c_deathyear, c_dy, c_index_addr_id
           FROM BIOG_MAIN
           WHERE c_name_chn IN ({ph}) OR c_name IN ({ph}) OR {likes}
           ORDER BY (c_name_chn IN ({ph})) DESC, c_birthyear
           LIMIT 40""",
        (*vs, *vs, *[f"%{v}%" for v in vs], *vs),
    ).fetchall()
    ids = [r["c_personid"] for r in rows]
    postings = _counts(con, "POSTED_TO_OFFICE_DATA", ids)
    assoc = _counts(con, "ASSOC_DATA", ids)
    kin = _counts(con, "KIN_DATA", ids)
    out = []
    for r in rows:
        pid = int(r["c_personid"])
        out.append({
            "id": pid,
            "name": r["c_name_chn"],
            "birth": int(r["c_birthyear"] or 0),
            "death": int(r["c_deathyear"] or 0),
            "dynasty": DY.get(int(r["c_dy"] or 0), ""),
            "exact": same_name(r["c_name_chn"], name),
            "postings": postings.get(pid, 0),
            "assoc": assoc.get(pid, 0),
            "kin": kin.get(pid, 0),
        })
    out.sort(key=lambda c: (not c["exact"], -(c["postings"] + min(c["assoc"], 200) + c["kin"]), c["birth"]))
    return out


def _in_lifetime(year: int, person: dict) -> bool:
    return (year > 0 and (not person["birth"] or year >= person["birth"])
            and (not person["death"] or year <= person["death"]))


def _facts(con: sqlite3.Connection, pid: int) -> dict:
    main = con.execute(
        """SELECT c_personid, c_name_chn, c_birthyear, c_deathyear, c_dy, c_index_addr_id
           FROM BIOG_MAIN WHERE c_personid=?""",
        (pid,),
    ).fetchone()
    person = {
        "id": int(main["c_personid"]),
        "name": main["c_name_chn"],
        "birth": int(main["c_birthyear"] or 0),
        "death": int(main["c_deathyear"] or 0),
        "dynasty": DY.get(int(main["c_dy"] or 0), ""),
        "native": [],
        "index_addr": None,
    }

    idx = con.execute(
        "SELECT c_addr_id, c_name_chn, x_coord, y_coord FROM ADDR_CODES WHERE c_addr_id=?",
        (main["c_index_addr_id"],),
    ).fetchone()
    if idx:
        person["index_addr"] = {"name": idx["c_name_chn"], "lon": idx["x_coord"], "lat": idx["y_coord"]}

    native = con.execute(
        """SELECT a.c_name_chn, a.x_coord, a.y_coord
           FROM BIOG_ADDR_DATA d JOIN ADDR_CODES a ON a.c_addr_id = d.c_addr_id
           WHERE d.c_personid=? AND d.c_addr_type=1""",
        (pid,),
    ).fetchall()
    for r in native:
        if r["c_name_chn"] and r["c_name_chn"] not in [n["name"] for n in person["native"]]:
            person["native"].append({"name": r["c_name_chn"], "lon": r["x_coord"], "lat": r["y_coord"]})

    entry = []
    try:
        for r in con.execute(
            """SELECT e.c_year, c.c_entry_desc_chn
               FROM ENTRY_DATA e LEFT JOIN ENTRY_CODES c ON c.c_entry_code = e.c_entry_code
               WHERE e.c_personid=? ORDER BY (e.c_year > 0) DESC, e.c_year""",
            (pid,),
        ):
            year = int(r["c_year"] or 0)
            desc = r["c_entry_desc_chn"]
            if desc and desc not in ("未詳", "[未詳]") and (year <= 0 or _in_lifetime(year, person)):
                entry.append({"year": max(0, year), "desc": desc})
    except sqlite3.Error:
        pass

    # Postings with a usable year; places come from POSTED_TO_ADDR_DATA.
    places_by_posting: dict[int, list[dict]] = {}
    try:
        for r in con.execute(
            """SELECT a.c_posting_id, ac.c_name_chn, ac.x_coord, ac.y_coord
               FROM POSTED_TO_ADDR_DATA a LEFT JOIN ADDR_CODES ac ON ac.c_addr_id = a.c_addr_id
               WHERE a.c_personid=?""",
            (pid,),
        ):
            if r["c_name_chn"] and r["c_name_chn"] != "[未詳]" and r["x_coord"] is not None:
                places_by_posting.setdefault(int(r["c_posting_id"]), []).append(
                    {"name": r["c_name_chn"], "lon": r["x_coord"], "lat": r["y_coord"]}
                )
    except sqlite3.Error:
        pass

    postings = []
    try:
        for r in con.execute(
            """SELECT p.c_posting_id, o.c_office_chn, p.c_firstyear, p.c_lastyear
               FROM POSTED_TO_OFFICE_DATA p LEFT JOIN OFFICE_CODES o ON o.c_office_id = p.c_office_id
               WHERE p.c_personid=? AND (p.c_firstyear > 0 OR p.c_lastyear > 0)
               ORDER BY COALESCE(NULLIF(p.c_firstyear,0), 9999)""",
            (pid,),
        ):
            first, last = int(r["c_firstyear"] or 0), int(r["c_lastyear"] or 0)
            if not _in_lifetime(first, person):
                continue
            if last > 0 and (last < first or not _in_lifetime(last, person)):
                continue
            postings.append({
                "office": r["c_office_chn"] or "",
                "first": first,
                "last": max(0, last),
                "places": places_by_posting.get(int(r["c_posting_id"]), []),
            })
    except sqlite3.Error:
        pass

    # Keep a readable slice: dated postings first, those with places preferred.
    dated = [p for p in postings if p["first"] > 0]
    with_places = [p for p in dated if p["places"]]
    picked: list[dict] = []
    seen_keys = set()
    for p in with_places + dated:
        key = (p["office"], p["first"], p["last"], tuple(x["name"] for x in p["places"]))
        if key in seen_keys:
            continue
        seen_keys.add(key)
        picked.append(p)
        if len(picked) >= 30:
            break

    places: dict[str, dict] = {}

    def add_place(name: str, lon, lat):
        if name and name != "[未詳]" and lon is not None and lat is not None and name not in places:
            places[name] = {"name": name, "lon": round(float(lon), 4), "lat": round(float(lat), 4)}

    if person["index_addr"]:
        a = person["index_addr"]
        add_place(a["name"], a["lon"], a["lat"])
    for n in person["native"]:
        add_place(n["name"], n["lon"], n["lat"])
    for p in picked:
        for pl in p["places"]:
            add_place(pl["name"], pl["lon"], pl["lat"])
    try:
        for r in con.execute(
            """SELECT DISTINCT a.c_name_chn, a.x_coord, a.y_coord
               FROM BIOG_ADDR_DATA d JOIN ADDR_CODES a ON a.c_addr_id = d.c_addr_id
               WHERE d.c_personid=? AND a.x_coord IS NOT NULL""",
            (pid,),
        ):
            add_place(r["c_name_chn"], r["x_coord"], r["y_coord"])
    except sqlite3.Error:
        pass

    kin = []
    try:
        for r in con.execute(
            """SELECT b.c_name_chn, kc.c_kinrel_chn
               FROM KIN_DATA k LEFT JOIN BIOG_MAIN b ON b.c_personid = k.c_kin_id
               LEFT JOIN KINSHIP_CODES kc ON kc.c_kincode = k.c_kin_code
               WHERE k.c_personid=? LIMIT 40""",
            (pid,),
        ):
            if r["c_name_chn"] and len(kin) < 15:
                kin.append({"name": r["c_name_chn"], "relation": r["c_kinrel_chn"] or ""})
    except sqlite3.Error:
        pass

    assoc = []
    seen_assoc = set()
    try:
        for r in con.execute(
            """SELECT b.c_name_chn, ac.c_assoc_desc_chn, a.c_assoc_first_year, a.c_assoc_last_year
               FROM ASSOC_DATA a LEFT JOIN BIOG_MAIN b ON b.c_personid = a.c_assoc_id
               LEFT JOIN ASSOC_CODES ac ON ac.c_assoc_code = a.c_assoc_code
               WHERE a.c_personid=? AND b.c_name_chn IS NOT NULL
               ORDER BY CASE WHEN a.c_assoc_first_year>0 THEN a.c_assoc_first_year ELSE 9999 END LIMIT 120""",
            (pid,),
        ):
            name = r["c_name_chn"]
            if name in seen_assoc:
                continue
            year = int(r["c_assoc_first_year"] or 0)
            if year > 0 and not _in_lifetime(year, person):
                continue
            seen_assoc.add(name)
            assoc.append({
                "name": name,
                "relation": r["c_assoc_desc_chn"] or "",
                "first": max(0, year),
                "last": max(0, int(r["c_assoc_last_year"] or 0)),
            })
            if len(assoc) >= 20:
                break
    except sqlite3.Error:
        pass

    sources = []
    try:
        for r in con.execute(
            """SELECT t.c_title_chn FROM BIOG_SOURCE_DATA s
               LEFT JOIN TEXT_CODES t ON t.c_textid = s.c_textid
               WHERE s.c_personid=? LIMIT 12""",
            (pid,),
        ):
            if r["c_title_chn"] and r["c_title_chn"] not in sources:
                sources.append(r["c_title_chn"])
    except sqlite3.Error:
        pass

    return {
        "person": person,
        "entry": entry,
        "postings": picked,
        "places": list(places.values())[:24],
        "kin": kin,
        "assoc": assoc,
        "sources": sources[:8],
    }


def lookup(name: str, db: str | Path | None = None, person_id: int | None = None) -> dict:
    """Return CBDB grounding for a person. Never raises on a missing/odd database."""
    path = find_db(db)
    if not path:
        return {"available": False, "reason": "CBDB 数据库不存在", "matched": False, "ambiguous": False, "candidates": []}
    try:
        con = _connect(path)
    except sqlite3.Error as exc:
        return {"available": False, "reason": f"无法打开 CBDB：{exc}", "matched": False, "ambiguous": False, "candidates": []}
    try:
        if person_id:
            row = con.execute("SELECT c_name_chn FROM BIOG_MAIN WHERE c_personid=?", (person_id,)).fetchone()
            if not row:
                return {"available": True, "matched": False, "ambiguous": False, "candidates": [], "reason": f"CBDB 中没有 c_personid={person_id}"}
            name = row["c_name_chn"]
            cands = [{"id": int(person_id), "name": name, "birth": 0, "death": 0, "dynasty": "", "exact": True,
                      "postings": 0, "assoc": 0, "kin": 0}]
        else:
            cands = _candidates(con, name)
            if not cands:
                return {"available": True, "matched": False, "ambiguous": False, "candidates": [], "reason": f"CBDB 中未找到「{name}」"}
        chosen = cands[0]
        facts = _facts(con, chosen["id"])
        exact = [c for c in cands if c["exact"]]
        ambiguous = len(exact) > 1 or (not exact and len(cands) > 1)
        info = {
            "available": True,
            "db": str(path),
            "matched": True,
            "ambiguous": ambiguous,
            "candidates": [{"id": c["id"], "name": c["name"], "birth": c["birth"], "death": c["death"], "dynasty": c["dynasty"]}
                           for c in cands[:5]],
            **facts,
        }
        info["compact"] = compact(info)
        return info
    except sqlite3.Error as exc:
        return {"available": False, "reason": f"CBDB 查询失败：{exc}", "matched": False, "ambiguous": False, "candidates": []}
    finally:
        con.close()


def extract_person(text: str, db: str | Path | None = None) -> dict | None:
    """Find the most likely CBDB person named inside a free-form request."""
    import re
    path = find_db(db)
    if not path or not text:
        return None
    con = _connect(path)
    try:
        runs = re.findall(r"[㐀-鿿]{2,}", text)
        grams: list[str] = []
        for run in runs:
            for n in range(min(4, len(run)), 1, -1):
                for i in range(len(run) - n + 1):
                    g = run[i:i + n]
                    if g not in grams:
                        grams.append(g)
        # The official SQLite export has no name index. Avoid scanning the
        # entire biography table once for every substring of the request.
        variants = {g: list(dict.fromkeys([*name_variants(g), *stored_names(con, g)])) for g in grams}
        names = list(dict.fromkeys(v for vs in variants.values() for v in vs))
        present = set()
        for offset in range(0, len(names), 900):
            batch = names[offset:offset + 900]
            ph = ",".join("?" * len(batch))
            present.update(r[0] for r in con.execute(
                f"SELECT DISTINCT c_name_chn FROM BIOG_MAIN WHERE c_name_chn IN ({ph})", batch))
        best = None
        for g in grams:
            if present.isdisjoint(variants[g]):
                continue
            rows = _candidates(con, g)
            exact = [r for r in rows if r["exact"]]
            if not exact:
                continue
            # 2-char matches are riskier (common words); require some CBDB footprint.
            if len(g) <= 2:
                exact = [r for r in exact if r["postings"] + r["assoc"] + r["kin"] >= 8]
            if exact:
                best = exact[0]
                break
        return best
    except sqlite3.Error:
        return None
    finally:
        con.close()


def compact(info: dict) -> str:
    """A short Chinese reference block for prompts."""
    if not info.get("matched"):
        return ""
    p = info["person"]
    lines = [f"人物：{p['name']}（{p['birth'] or '?'}–{p['death'] or '?'}，{p['dynasty'] or '未知朝代'}）"]
    if p["native"]:
        lines.append("籍贯：" + "、".join(n["name"] for n in p["native"]))
    if info["entry"]:
        lines.append("入仕/科举：" + "；".join((f"{e['year']} 年 " if e["year"] else "年份不详 ") + e["desc"] for e in info["entry"][:4]))
    if info["postings"]:
        items = []
        for x in info["postings"][:18]:
            yrs = f"{x['first'] or '?'}–{x['last'] or '?'}"
            pl = ("@" + "、".join(q["name"] for q in x["places"])) if x["places"] else ""
            items.append(f"{yrs} {x['office']}{pl}")
        lines.append("任官（CBDB 节选）：" + "；".join(items))
    if info["places"]:
        lines.append("地点坐标（CBDB，lon/lat）：" + "；".join(f"{q['name']}({q['lon']},{q['lat']})" for q in info["places"][:16]))
    if info["kin"]:
        lines.append("亲属：" + "；".join(f"{k['name']}（{k['relation']}）" for k in info["kin"][:12]))
    if info["assoc"]:
        lines.append("交游（CBDB 节选）：" + "；".join(
            f"{a['name']}（{a['relation'] or '相关'}{'，' + str(a['first']) if a['first'] else ''}）" for a in info["assoc"][:16]))
    if info["sources"]:
        lines.append("史料/出处：" + "、".join(info["sources"]))
    if info.get("ambiguous") and len(info.get("candidates", [])) > 1:
        alt = "、".join(f"{c['name']}(id={c['id']}, {c['birth']}–{c['death']}, {c['dynasty']})" for c in info["candidates"][:4])
        lines.append("注意：CBDB 有多个同名人物，已优先采用任官/交游记录最多的一位；其他候选：" + alt)
    return "\n".join(lines)
