#!/usr/bin/env python3
"""Export a PersonPack for one CBDB person: postings, places, kin, associates.

Every row keeps the CBDB primary key so the UI can show "this fact comes from
table X, row Y" instead of a vague citation.

Usage: python3 legacy/system/tools/build_person.py --name 岳飛 --out legacy/system/data/person
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

DB = "legacy/system/data/cbdb.sqlite3"


def connect(path: str) -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def resolve(con, name: str) -> list[sqlite3.Row]:
    rows = con.execute(
        """SELECT c_personid, c_name_chn, c_name, c_birthyear, c_deathyear, c_dy, c_index_addr_id
           FROM BIOG_MAIN
           WHERE c_name_chn = ? OR c_name_chn LIKE ? OR c_name = ?
           ORDER BY (c_name_chn = ?) DESC, c_birthyear""",
        (name, f"%{name}%", name, name),
    ).fetchall()
    return rows


def person_pack(con, pid: int) -> dict:
    p = con.execute(
        "SELECT * FROM BIOG_MAIN WHERE c_personid = ?", (pid,)
    ).fetchone()

    postings = con.execute(
        """SELECT p.c_posting_id, p.c_office_id, o.c_office_chn, o.c_dy,
                  p.c_firstyear, p.c_lastyear, p.c_appt_code
           FROM POSTED_TO_OFFICE_DATA p
           LEFT JOIN OFFICE_CODES o ON o.c_office_id = p.c_office_id
           WHERE p.c_personid = ?
           ORDER BY COALESCE(p.c_firstyear, 9999)""",
        (pid,),
    ).fetchall()

    # which places each posting sat in (only some rows carry an address)
    paste = con.execute(
        """SELECT a.c_posting_id, a.c_addr_id, ac.c_name_chn, ac.x_coord, ac.y_coord
           FROM POSTED_TO_ADDR_DATA a
           LEFT JOIN ADDR_CODES ac ON ac.c_addr_id = a.c_addr_id
           WHERE a.c_personid = ?""",
        (pid,),
    ).fetchall()
    place_by_posting: dict[int, list[dict]] = {}
    for r in paste:
        if not r["c_name_chn"] or r["c_name_chn"] == "[未詳]":
            continue
        place_by_posting.setdefault(r["c_posting_id"], []).append(
            {
                "addr_id": r["c_addr_id"],
                "name": r["c_name_chn"],
                "lon": r["x_coord"],
                "lat": r["y_coord"],
            }
        )

    addrs = con.execute(
        """SELECT b.c_addr_id, ac.c_name_chn, b.c_addr_type, b.c_firstyear, b.c_lastyear,
                  ac.x_coord, ac.y_coord
           FROM BIOG_ADDR_DATA b
           LEFT JOIN ADDR_CODES ac ON ac.c_addr_id = b.c_addr_id
           WHERE b.c_personid = ?""",
        (pid,),
    ).fetchall()

    kin = con.execute(
        """SELECT k.c_kin_id, b.c_name_chn, kc.c_kinrel_chn, k.c_kin_code
           FROM KIN_DATA k
           LEFT JOIN BIOG_MAIN b ON b.c_personid = k.c_kin_id
           LEFT JOIN KINSHIP_CODES kc ON kc.c_kincode = k.c_kin_code
           WHERE k.c_personid = ?""",
        (pid,),
    ).fetchall()

    assoc = con.execute(
        """SELECT a.c_assoc_id, b.c_name_chn, ac.c_assoc_desc_chn, a.c_assoc_code,
                  a.c_assoc_first_year, a.c_assoc_last_year, a.c_notes, a.c_text_title, a.c_pages
           FROM ASSOC_DATA a
           LEFT JOIN BIOG_MAIN b ON b.c_personid = a.c_assoc_id
           LEFT JOIN ASSOC_CODES ac ON ac.c_assoc_code = a.c_assoc_code
           WHERE a.c_personid = ?
           ORDER BY COALESCE(a.c_assoc_first_year, 9999)""",
        (pid,),
    ).fetchall()

    sources = con.execute(
        """SELECT s.c_textid, t.c_title_chn, s.c_pages, s.c_notes
           FROM BIOG_SOURCE_DATA s
           LEFT JOIN TEXT_CODES t ON t.c_textid = s.c_textid
           WHERE s.c_personid = ?""",
        (pid,),
    ).fetchall()

    return {
        "person": {
            "person_id": p["c_personid"],
            "name_chn": p["c_name_chn"],
            "name": p["c_name"],
            "birth": p["c_birthyear"],
            "death": p["c_deathyear"],
            "dynasty": p["c_dy"],
        },
        "postings": [
            {
                "posting_id": r["c_posting_id"],
                "office_id": r["c_office_id"],
                "office": r["c_office_chn"],
                "dynasty": r["c_dy"],
                "first": r["c_firstyear"],
                "last": r["c_lastyear"],
                "places": place_by_posting.get(r["c_posting_id"], []),
            }
            for r in postings
        ],
        "addresses": [
            {
                "addr_id": r["c_addr_id"],
                "name": r["c_name_chn"],
                "type": r["c_addr_type"],
                "first": r["c_firstyear"],
                "last": r["c_lastyear"],
                "lon": r["x_coord"],
                "lat": r["y_coord"],
            }
            for r in addrs
        ],
        "kin": [
            {
                "person_id": r["c_kin_id"],
                "name": r["c_name_chn"],
                "relation": r["c_kinrel_chn"],
                "kin_code": r["c_kin_code"],
            }
            for r in kin
        ],
        "assoc": [
            {
                "person_id": r["c_assoc_id"],
                "name": r["c_name_chn"],
                "relation": r["c_assoc_desc_chn"],
                "assoc_code": r["c_assoc_code"],
                "first": r["c_assoc_first_year"],
                "last": r["c_assoc_last_year"],
                "note": r["c_notes"],
                "text_title": r["c_text_title"],
                "pages": r["c_pages"],
            }
            for r in assoc
        ],
        "sources": [
            {"text_id": r["c_textid"], "title": r["c_title_chn"], "pages": r["c_pages"]}
            for r in sources
        ],
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="岳飛")
    ap.add_argument("--person-id", type=int)
    ap.add_argument("--db", default=DB)
    ap.add_argument("--out", default="legacy/system/data/person")
    args = ap.parse_args()

    con = connect(args.db)
    if args.person_id:
        pid = args.person_id
        name = args.name
    else:
        rows = resolve(con, args.name)
        if not rows:
            raise SystemExit(f"no person named {args.name}")
        for r in rows[:10]:
            print(f"  {r['c_personid']:>8}  {r['c_name_chn']}  {r['c_birthyear']}–{r['c_deathyear']}  {r['c_dy']}")
        pid = rows[0]["c_personid"]
        name = rows[0]["c_name_chn"]

    pack = person_pack(con, pid)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{name}.json"
    path.write_text(json.dumps(pack, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n{name} (id={pid})")
    print(f"  postings {len(pack['postings'])}, with place {sum(1 for p in pack['postings'] if p['places'])}")
    print(f"  addresses {len(pack['addresses'])}, with coords {sum(1 for a in pack['addresses'] if a['lon'])}")
    print(f"  kin {len(pack['kin'])}, assoc {len(pack['assoc'])}, sources {len(pack['sources'])}")
    print(f"  -> {path}")


if __name__ == "__main__":
    main()
