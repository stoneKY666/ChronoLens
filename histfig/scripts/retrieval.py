"""Subject-scoped BM25 retrieval. Only curated local text is indexed, never generated lessons."""
from collections import Counter
try:
    from opencc import OpenCC
    _simplify = OpenCC("t2s").convert
except ImportError:
    _simplify = None

import hashlib
import json
import math
import os
from pathlib import Path
import re
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "assets" / "sources.json"
TEXTS = ROOT.parent / "legacy" / "system" / "data" / "text"
VOLUMES = {23: ["宋钦宗", "宋欽宗", "赵桓", "趙桓"],
           24: ["宋高宗", "赵构", "趙構"], 365: ["岳飞", "岳飛"]}
FOLD = str.maketrans("飛軍戰歸國將義營張湯陰陽與劉棄楓構紹興書師廟傳親學報進龍",
                     "飞军战归国将义营张汤阴阳与刘弃枫构绍兴书师庙传亲学报进龙")


def normalize(text):
    text = _simplify(text) if _simplify else text.translate(FOLD)
    return re.sub(r"[^\w]", "", text.casefold())


def terms(text):
    text = normalize(text)
    return Counter([*text, *(text[i:i+2] for i in range(len(text)-1))])


def chunks(text):
    for line in text.splitlines():
        if not line or line.startswith(("==", "----", "校勘記")):
            continue
        buf = ""
        for sentence in re.split(r"(?<=[。！？])", line):
            if buf and len(buf) + len(sentence) > 220:
                yield buf
                buf = ""
            buf += sentence
        if buf:
            yield buf


def documents():
    paths = [DEFAULT]
    if os.getenv("HISTFIG_SOURCES"):
        paths.append(Path(os.environ["HISTFIG_SOURCES"]).expanduser())
    for path in paths:
        yield from json.loads(path.read_text(encoding="utf-8-sig"))
    for volume, aliases in VOLUMES.items():
        path = TEXTS / f"songshi_{volume:03d}.txt"
        if path.is_file():
            yield {"id": f"song{volume}", "aliases": aliases, "kind": "原文",
                   "title": f"《宋史》卷{volume}", "url": f"https://zh.wikisource.org/wiki/宋史/卷{volume:03d}",
                   "passages": list(chunks(path.read_text(encoding="utf-8")))}


class Library:
    def __init__(self):
        self.mode = os.getenv("HISTFIG_RAG", "auto").lower()
        if self.mode not in {"auto", "off", "strict"}:
            raise ValueError("HISTFIG_RAG 必须是 auto、off 或 strict")
        self.docs = list(documents()) if self.mode != "off" else []
        seen = set()
        for doc in self.docs:
            key = doc["id"]
            url = urlsplit(doc["url"])
            if not re.fullmatch(r"[A-Za-z0-9_-]+", key) or key in seen:
                raise ValueError(f"资料 ID 重复或不合法：{key}")
            if url.scheme != "https" or not url.hostname or not doc["title"]:
                raise ValueError(f"资料缺少标题或 HTTPS 来源：{key}")
            for field in ("aliases", "passages"):
                items = doc[field]
                if not isinstance(items, list) or not items or not all(isinstance(x, str) and x.strip() for x in items):
                    raise ValueError(f"资料 {key} 的 {field} 必须是非空字符串数组")
            seen.add(key)

    def fingerprint(self):
        corpus = json.dumps([self.mode, bool(_simplify), self.docs], sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(corpus.encode()).hexdigest()

    def select(self, request, hero=None):
        """Before review use only an unambiguous name in the request. Recheck after review."""
        query = normalize(request)
        subject = normalize(re.split(r"[（(]", hero)[0]) if hero else None
        found = []
        for doc in self.docs:
            aliases = {normalize(a) for a in doc["aliases"]}
            if not any(a in query for a in aliases) or (subject and subject not in aliases):
                continue
            if doc.get("requires") and not any(normalize(t) in query for t in doc["requires"]):
                continue
            found.append(doc)
        if not hero and len(found) > 1:
            return []
        return found


def search(docs, query, limit=8):
    """Rank text within the subject. Reserve slots across the biography for broad queries."""
    if not docs:
        return {}
    rows = []
    for doc in docs:
        for i, passage in enumerate(doc["passages"], 1):
            rows.append((f"R{doc['id']}.{i}", {
                "evidence_id": f"R{doc['id']}.{i}",
                "source": doc["title"] + " · " + doc.get("kind", "资料摘要"),
                "url": doc["url"], "text": passage,
            }, terms(passage)))
    size = len(rows)
    df = Counter(word for _, _, counts in rows for word in counts.keys())
    avg = max(1, sum(sum(c.values()) for _, _, c in rows) / size)
    words = terms(query)

    def score(row):
        counts = row[2]
        k = 1.2 * (0.25 + 0.75 * sum(counts.values()) / avg)
        return sum(math.log(1 + (size - df[w] + 0.5) / (df[w] + 0.5))
                   * counts[w] * 2.2 / (counts[w] + k) * len(w)
                   for w in words if counts[w])

    ranked = sorted(rows, key=score, reverse=True)
    selected = ranked[:max(1, limit * 2 // 3)]
    if size > len(selected):
        remaining = [r for r in rows if r not in selected]
        n = min(limit - len(selected), len(remaining))
        selected.extend(remaining[round(i * (len(remaining)-1) / max(1, n-1))] for i in range(n))
    return {key: data for key, data, _ in selected}
