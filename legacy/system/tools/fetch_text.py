#!/usr/bin/env python3
"""Download the source texts we cite, strip wiki markup, keep the plain text.

Source: Chinese Wikisource (public-domain classical texts).
Output: legacy/system/data/text/songshi_<juan>.txt

Usage: python3 legacy/system/tools/fetch_text.py
"""
from __future__ import annotations

import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

UA = "Mozilla/5.0 (compatible; lesson-source-fetch/1.0)"
PAGES = {
    "365": "宋史 (維基文庫點校本)/卷365",
    "23": "宋史 (維基文庫點校本)/卷023",
    "24": "宋史 (維基文庫點校本)/卷024",
}


def fetch(title: str) -> str:
    url = "https://zh.wikisource.org/w/index.php?" + urllib.parse.urlencode(
        {"title": title, "action": "raw"}
    )
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8")


def clean(raw: str) -> str:
    # drop the header template block at the top
    raw = re.sub(r"^\{\{header2.*?\}\}\s*", "", raw, flags=re.S | re.I)
    # [[a|b]] -> b ; [[a]] -> a
    raw = re.sub(r"\[\[[^\]|]*\|([^\]]*)\]\]", r"\1", raw)
    raw = re.sub(r"\[\[([^\]]*)\]\]", r"\1", raw)
    # {{...}} templates (nested one level is enough here)
    raw = re.sub(r"\{\{[^{}]*\}\}", "", raw)
    raw = re.sub(r"'''?", "", raw)
    raw = re.sub(r"<[^>]+>", "", raw)
    raw = re.sub(r"\n{3,}", "\n\n", raw)
    return raw.strip()


def main() -> None:
    out = Path("legacy/system/data/text")
    out.mkdir(parents=True, exist_ok=True)
    for juan, title in PAGES.items():
        try:
            text = clean(fetch(title))
        except Exception as exc:  # noqa: BLE001
            print(f"  {title}: FAILED {exc}", file=sys.stderr)
            continue
        path = out / f"songshi_{int(juan):03d}.txt"
        path.write_text(text, encoding="utf-8")
        print(f"  {title}: {len(text)} chars -> {path}")


if __name__ == "__main__":
    main()
