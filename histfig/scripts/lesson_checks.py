"""Validation for new generations. Legacy storyboard rebuilds retain their old format."""
import re
from urllib.parse import urlsplit

import cbdb
import grounding
import pacing
from retrieval import normalize


class NeedsEvidence(ValueError):
    status = "needs_evidence"


def safe_url(value):
    if not isinstance(value, str) or re.search(r"""[\s<>"'\\\x00-\x1f]""", value):
        return False
    try:
        url = urlsplit(value)
        return (url.scheme == "https" and bool(url.hostname) and "." in url.hostname
                and url.username is None and url.port in (None, 443))
    except ValueError:
        return False


def fields(row, keys, label):
    for key in keys.split():
        if not isinstance(row.get(key), str) or not row[key].strip():
            raise ValueError(f"{label}.{key} 缺少非空文本")


class RefError(ValueError):
    pass


TAIL = re.compile(r"\s*[（(][^（）()]*[)）]\s*$")


def ref_key(value):
    """余杭 = 餘杭, 致仕（733，洛阳） = 致仕: simplified script, without a trailing bracketed note."""
    return cbdb.simplified(TAIL.sub("", value).strip())


MISSING = {
    "location": "{label}：地点「{v}」不在 locations 中。把它加入 locations（含今地近似经纬度），或改用 locations 里已有的地点",
    "person": "{label}：人物「{v}」不在 people 中。把他加入 people（含 role、relation），或从这里删去",
}


def refs(values, allowed, label, lo=0, hi=None, kind=None):
    """Return `values` spelled exactly as in `allowed`. A value counts only if it is in `allowed`
    up to script and a trailing note; anything else raises RefError (never accepted silently).
    `kind` (location/person) makes the message say what to do: add the missing entry to its list or drop it,
    since "copy the name from the list" cannot help when the name was never listed."""
    if (not isinstance(values, list) or len(values) < lo or (hi is not None and len(values)>hi)
            or any(not isinstance(v, str) for v in values)):
        raise RefError(f"{label} 引用或数量无效 {values}，请逐字复制清单中的完整名称")
    canon = {}
    for a in allowed:
        k = ref_key(a)
        canon[k] = None if k in canon and canon[k] != a else a      # two allowed names on one key: no mapping
    out, bad = [], []
    for v in values:
        c = v if v in allowed else canon.get(ref_key(v))
        (out if c else bad).append(c or v)
    if bad and kind in MISSING:
        raise RefError("；".join(MISSING[kind].format(label=label, v=v) for v in bad))
    if bad:
        raise RefError(f"{label} 引用或数量无效 {bad}，请逐字复制清单中的完整名称")
    return out


class _Refs:
    """Collect every reference error of one object, so the single bounded repair sees all of them at once."""
    def __init__(self):
        self.errors = []

    def __call__(self, values, allowed, label, lo=0, hi=None, kind=None):
        try:
            return refs(values, allowed, label, lo, hi, kind)
        except RefError as exc:
            self.errors.append(str(exc))
            return values

    def raise_if_any(self, others=()):
        if self.errors:
            raise ValueError("；".join([*self.errors, *others]))


def outline_errors(o):
    """Report small count deviations together for one bounded repair."""
    errors = []
    fields(o, "title subject audience summary", "outline")
    if not isinstance(o.get("hero"),dict):
        raise ValueError("缺少 hero")
    fields(o["hero"], "name role description", "hero")
    years = o.get("years")
    if not isinstance(years,list) or len(years)!=2 or not all(type(v) is int for v in years) or years[0]>years[1]:
        raise ValueError("years 需要两个有序整数")
    for key,lo,hi,required in [
        ("acts",5,5,"title category fullTitle summary"),("locations",8,12,"name"),
        ("events",14,18,"name location description"),("people",4,8,"name role relation"),
        ("routes",8,12,"from to event type"),("macros",5,8,"name description"),
        ("questions",4,4,"question pattern answer event")]:
        rows = o.get(key)
        if not isinstance(rows,list) or not all(isinstance(x,dict) for x in rows):
            raise ValueError(f"{key} 必须是对象数组")
        if not lo <= len(rows) <= hi:
            errors.append(f"{key} 有 {len(rows)} 项，要求 {lo}～{hi}")
        for i,row in enumerate(rows,1):
            fields(row,required,f"{key}[{i}]")
        if "name" in required.split() and len({r["name"] for r in rows})!=len(rows):
            errors.append(f"{key} 名称重复")
    locations,people,events,macros = ({v["name"] for v in o[k]} for k in ("locations","people","events","macros"))
    if o["hero"]["name"] in people:
        errors.append("people 不含主角")
    people.add(o["hero"]["name"])
    for loc in o["locations"]:
        for key,bound in [("lon",180),("lat",90)]:
            if type(loc.get(key)) not in (float,int) or not -bound <= loc[key] <= bound:
                raise ValueError(f"{loc['name']} {key} 坐标无效")
    if any(type(e.get("year")) is not int for e in o["events"]):
        raise ValueError("events.year 必须为整数")
    o["events"].sort(key=lambda e: e["year"])        # order is presentation: stable sort, same-year order kept
    ref = _Refs()
    for e in o["events"]:
        if type(e.get("index")) is not int or abs(e["index"])>5 or e.get("color") not in ("blue","orange","gray","green"):
            raise ValueError(f"{e['name']} 事件指数或颜色无效")
        e["location"] = ref([e["location"]],locations,e["name"],kind="location")[0]
        e["people"] = ref(e.get("people"),people,e["name"],kind="person")
    for r in o["routes"]:
        r["from"], r["to"] = ref([r["from"],r["to"]],locations,"routes",kind="location")
        r["event"] = ref([r["event"]],events,"routes.event")[0]
        if r["type"] not in ("advance","return","early","transfer"):
            errors.append("路线类型无效")
    for q in o["questions"]:
        q["event"] = ref([q["event"]],events,"questions.event")[0]
        q["people"] = ref(q.get("people"),people,"questions.people",kind="person")
        q["macros"] = ref(q.get("macros"),macros,"questions.macros")
    for m in o["macros"]:
        if type(m.get("start")) is not int or type(m.get("end")) is not int or m["start"]>m["end"]:
            raise ValueError("阶段起止年无效")
    ref.raise_if_any(errors)
    for key,missing in (("地点",locations-{e["location"] for e in o["events"]}),
                        ("人物",people-{o["hero"]["name"]}-{n for e in o["events"] for n in e["people"]})):
        if missing:
            errors.append("事件未覆盖"+key+"、".join(sorted(missing)))
    return errors


def publications(o, info, warnings):
    """Only verbatim excerpts from provided original texts can be published as quotes."""
    materials = info.get("passages",{})
    urls = {v["url"] for v in materials.values() if safe_url(v["url"])}
    link = o.get("sourceUrl")
    if link and (not safe_url(link) or link not in urls):
        warnings.append("未核实的来源网址已移除")
    o["sourceUrl"] = link if safe_url(link) and link in urls else ""
    o["source"] = "、".join(dict.fromkeys(v["source"] for v in materials.values())) or (
        "CBDB 数据库节选" if info.get("matched") else "模型整理，未经核实")
    original = o.get("quotes")
    quotes = []
    for q in original if isinstance(original,list) else []:
        if not isinstance(q,dict) or not isinstance(q.get("line"),str):
            continue
        line = q["line"].strip()
        if not (4<=len(line)<=180) or re.search(r"[<>{}]|https?://|待补|不详|\.{3}",line):
            continue
        for row in materials.values():
            if row["source"].endswith(" · 原文") and line in row["text"] and all(x["line"]!=line for x in quotes):
                quotes.append({"line":line,"title":row["source"]})
                break
        if len(quotes)==2:
            break
    if len(quotes)!=2 or len(original)!=2:
        warnings.append(f"原文可核验 {len(quotes)}/2 条，未核实引文不展示")
    o["quotes"]=quotes


def act_errors(rows, outline, index, *, check_text=True):
    events,places,people = ({x["name"] for x in outline[k]} for k in ("events","locations","people"))
    people.add(outline["hero"]["name"])
    errors=[]
    ref = _Refs()
    if not 10 <= len(rows) <= 11:
        errors.append(f"第{index+1}幕有{len(rows)}段，要求10～11段")
    for i,s in enumerate(rows,1):
        label=f"第{index+1}幕第{i}段"
        fields(s,"text focus rawFact",label)
        size=len(s["text"].strip())
        if check_text and not pacing.fits(s["text"]):
            errors.append(f'{label}净{pacing.count(s["text"])}字，含标点{size}，要求30～42字，审核用词{pacing.jargon(s["text"])}')
        s["focus"] = ref([s["focus"]],places,label+".focus")[0]
        s["events"] = ref(s.get("events"),events,label+".events",1)
        s["people"] = ref(s.get("people"),people,label+".people",0,4)
    ref.raise_if_any(errors)
    return errors


def weak_overlap(text, fact):
    """A warning for human review, not a semantic verdict on classical Chinese."""
    def pairs(value):
        words = re.findall(r"[㐀-鿿]+", normalize(value))
        return {w[i:i+2] for w in words for i in range(len(w)-1)}
    a, b = pairs(text), pairs(fact)
    return len(a) >= 10 and len(a & b) < min(4, len(a) * .10)


def risks(text, fact):
    """Flag unsupported additions for review. Matching words never prove entailment."""
    flags=[]
    if weak_overlap(text, fact):
        flags.append("旁白与所引材料重合过低")
    for phrase in re.split(r"[。！？；]",text):
        for year in re.findall(r"(?<!\d)(\d{3,4})(?=年)",phrase):
            if year not in re.findall(r"(?<!\d)\d{3,4}(?!\d)",fact):
                flags.append("年份无依据 "+year)
        for match in re.findall(r"说明|反映|意味着|正是|为了|意在|旨在|决心|心想|深知|渴望|担忧|悲愤|痛恨|心中|内心|战略(?:价值|要地|重镇|意义)|咽喉|防务|靠近前线|因此|导致|从而|由此可见|第[二三四五六七八九十]次",phrase):
            if normalize(match) not in normalize(fact):
                flags.append("待核实 "+match)
    return list(dict.fromkeys(flags))


def bind(s, facts, local, events):
    # Extract references only from the actual per-act evidence table.
    raw=s["rawFact"]
    ids=list(dict.fromkeys(re.findall(r"(?<![A-Za-z0-9_])(?:R[\w-]+\.\d+|C\d+)(?![A-Za-z0-9_.])",raw,flags=re.ASCII)))
    if not ids and s.get("basis"):
        ids=[s["basis"]]
    if any(not isinstance(k,str) or k not in facts for k in ids):
        raise ValueError(f"basis 材料编号不存在 {ids}，只能使用本幕提供的编号")
    if not ids and local.get("strict"):
        raise ValueError("严格模式下 rawFact 缺少有效材料编号")
    if not ids:
        ids=["E"+str(next(i for i,e in enumerate(events,1) if e["name"] in s["events"]))]
    bound=[grounding.bind({**s,"basis":k},facts,local,events) for k in ids]
    row=bound[0].copy()
    row["evidence_ids"]=ids
    row["recordId"]="、".join(b["recordId"] for b in bound)
    row["source"]="、".join(dict.fromkeys(b["source"] for b in bound))
    row["rawFact"]="\n".join(b["rawFact"] for b in bound)
    links=list(dict.fromkeys(b["url"] for b in bound if safe_url(b.get("url"))))
    if links:
        row["url"]=links[0]
    else:
        row.pop("url",None)
    if ids[0].startswith("E"):
        row["rawFact"]="未提供可追溯的外部材料，仅有模型事件摘要。"
    disclosure_only = (row["text"] == local.get("intro")
                       and row["text"] == grounding.RANGE_NOTE)
    row["flags"] = [] if disclosure_only else risks(row["text"],row["rawFact"])
    if ids[0].startswith("E"):
        row["flags"].append("缺少外部材料")
    if not ids[0].startswith("E") and weak_overlap(raw,row["rawFact"]):
        row["flags"].append("模型所述依据与原材料重合过低")
    if normalize(row["text"])==normalize(raw):
        row["flags"].append("模型把旁白复述为依据")
    return row
