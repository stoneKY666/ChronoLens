"""Shared pieces for eval/: paths, the lesson under test, a cached DeepSeek client, and the claim judge.

Provider (EVAL_PROVIDER): 'openrouter' (free models, the course requirement) or 'deepseek'. Credentials come from the
environment or a .env at the repo root: OPENROUTER_API_KEY + OPENROUTER_BASE_URL, or DEEPSEEK_API_KEY + DEEPSEEK_BASE_URL.
If EVAL_PROVIDER is unset, OpenRouter is used when OPENROUTER_API_KEY is set. Nothing here hardcodes a key.
"""
import hashlib, json, os, pathlib, random, re, threading, time, collections, urllib.request, urllib.error

ROOT = pathlib.Path(__file__).resolve().parents[1]
EVAL = ROOT / 'eval'
LESSON_PATH = ROOT / 'chronolens-kokoro/assets/course/lesson.json'
CHRONOLENS = ROOT / 'chronolens-kokoro/scripts/chronolens.py'
CACHE = EVAL / 'cache'
PROMPT_VER = 'v2'

for p in (ROOT / '.env', ROOT / 'benchmark/.env'):
    if p.exists():
        for line in p.read_text().splitlines():
            if '=' in line and not line.lstrip().startswith('#'):
                k, v = line.split('=', 1); os.environ.setdefault(k.strip(), v.strip())
PROVIDER = os.environ.get('EVAL_PROVIDER') or ('openrouter' if os.environ.get('OPENROUTER_API_KEY') else 'deepseek')
_P = {'openrouter': ('OPENROUTER_API_KEY', 'OPENROUTER_BASE_URL', 'z-ai/glm-5.3:free'),
      'deepseek': ('DEEPSEEK_API_KEY', 'DEEPSEEK_BASE_URL', 'deepseek-flash')}[PROVIDER]
KEY_VAR, URL_VAR = _P[0], _P[1]
MODEL = os.environ.get('EVAL_MODEL') or _P[2]
FREE = MODEL.endswith(':free')
USAGE = collections.Counter()
_lock = threading.Lock()


def lesson():
    return json.loads(LESSON_PATH.read_text())


def segments(L=None):
    L = L or lesson()
    return [dict(s, act=a['id'], act_title=a['title']) for a in L['acts'] for s in a['narrationSegments']]


def base_url():
    b = os.environ.get(URL_VAR, '').rstrip('/')
    if not b or not os.environ.get(KEY_VAR):
        raise RuntimeError(f'Set {KEY_VAR} and {URL_VAR} in .env at the repo root (provider {PROVIDER}).')
    return b


def api_key():
    return os.environ[KEY_VAR]


def _parse_json(txt):
    txt = re.sub(r'(?s)^<think>.*?</think>', '', txt).strip()
    if txt.startswith('```'): txt = txt.strip('`').split('\n', 1)[1].rsplit('```', 1)[0]
    try:
        return json.loads(txt)
    except json.JSONDecodeError:
        m = re.search(r'(?s)\{.*\}', txt)       # some free models wrap the JSON in prose
        if not m: raise
        return json.loads(m.group())


def chat(messages, model=None, json_mode=True, max_tokens=12000, temperature=0.0, retries=8, retries_429=30):
    """Returns (output, meta). meta = {cache_hit, tokens_in, tokens_out, latency_s}. Cached on disk by request."""
    model = model or MODEL
    key = hashlib.sha256(json.dumps([model, messages, json_mode, temperature], ensure_ascii=False).encode()).hexdigest()[:24]
    cf = CACHE / f'{key}.json'
    if cf.exists():
        d = json.loads(cf.read_text())
        return d['out'], {'cache_hit': True, 'tokens_in': d.get('tin', 0), 'tokens_out': d.get('tout', 0), 'latency_s': 0.0}
    body = {'model': model, 'messages': messages, 'max_tokens': max_tokens, 'temperature': temperature}
    if json_mode: body['response_format'] = {'type': 'json_object'}
    attempt = n429 = 0
    while True:
        t0 = time.time()
        try:
            req = urllib.request.Request(base_url() + '/chat/completions', data=json.dumps(body).encode(),
                                         headers={'Authorization': 'Bearer ' + api_key(), 'Content-Type': 'application/json'})
            with urllib.request.urlopen(req, timeout=300) as r: d = json.load(r)
            if 'error' in d and not d.get('choices'): raise RuntimeError(f"API error: {str(d['error'])[:300]}")
            u = d.get('usage', {}) or {}; txt = (d['choices'][0]['message'].get('content') or '').strip()
            out = _parse_json(txt) if json_mode else txt
            tin, tout = u.get('prompt_tokens', 0), u.get('completion_tokens', 0)
            with _lock: USAGE['calls'] += 1; USAGE['tokens_in'] += tin; USAGE['tokens_out'] += tout
            CACHE.mkdir(exist_ok=True); cf.write_text(json.dumps({'model': model, 'out': out, 'tin': tin, 'tout': tout}, ensure_ascii=False))
            return out, {'cache_hit': False, 'tokens_in': tin, 'tokens_out': tout, 'latency_s': round(time.time() - t0, 2)}
        except Exception as e:
            limited = isinstance(e, urllib.error.HTTPError) and e.code == 429
            if isinstance(e, urllib.error.HTTPError):
                e = RuntimeError(f'HTTP {e.code}: {e.read()[:300].decode(errors="replace")}')
            if limited:                       # free models share an upstream pool: wait and retry, does not use up `retries`
                n429 += 1
                if n429 >= retries_429: raise e
                time.sleep(min(8 * n429, 60) + random.random() * 5); continue
            attempt += 1
            if attempt >= retries: raise e
            if isinstance(e, json.JSONDecodeError): body['max_tokens'] = int(body['max_tokens'] * 1.6)
            time.sleep(3 * attempt)


def add_meta(acc, m):
    for k in ('tokens_in', 'tokens_out', 'latency_s'): acc[k] = round(acc.get(k, 0) + m[k], 2)
    acc['cache_hit'] = acc.get('cache_hit', True) and m['cache_hit']
    return acc


# ------------------------------------------------------------------ claim judge
SYS = '你是独立、严格的中国历史审稿人。你只依据给定材料和可靠的史学常识判断，不迎合作者。输出 JSON。'
LABELS = ('supported', 'background', 'unsupported', 'contradicted', 'non_claim')
RULES = """标签定义：
- supported：给定材料直接支持。必须在 evidence 中摘引材料原文。
- background：材料之外、你确信正确的公认史实。
- unsupported：材料推不出、夸大其词、暗含推不出的因果，或你无法确认的具体史实。
- contradicted：与给定材料或公认史实矛盾。
- non_claim：提问、过渡语、对学生的引导或对画面的指引，不构成史实断言。"""


def split_claims(text):
    out, m = chat([{'role': 'system', 'content': SYS}, {'role': 'user', 'content':
        f"把下面这段历史课旁白拆成原子断言（每条只含一个可核查的事实或判断；提问、过渡语、看图指引也单独列出）。保持原文措辞，不要改写或补充。\n旁白：{text}\n返回 JSON：{{\"claims\": [断言文本]}}"}])
    return [c for c in out.get('claims', []) if isinstance(c, str) and c.strip()], m


def _label(text, evidence, claims, seed, allow_background):
    idx = list(range(len(claims))); random.Random(seed).shuffle(idx)
    rules = RULES if allow_background else RULES.replace('- background：材料之外、你确信正确的公认史实。\n', '')
    out, m = chat([{'role': 'system', 'content': SYS}, {'role': 'user', 'content':
        f"旁白：{text}\n给定材料：\n{evidence}\n\n{rules}\n请逐条判定（k 为编号）：{json.dumps([{'k': i, 'text': claims[i]} for i in idx], ensure_ascii=False)}\n"
        f"返回 JSON：{{\"labels\": [{{\"k\": 编号, \"label\": 标签, \"evidence\": 摘引的材料原文(仅 supported 需要), \"why\": 一句理由}}]}}"}])
    got = {}
    for x in out.get('labels', []):
        try: got[int(x['k'])] = x
        except (KeyError, ValueError, TypeError): pass
    return got, m


def judge_claims(text, evidence, allow_background=True):
    """Split, label twice in shuffled order, third vote on disagreement. 'supported' must quote the material."""
    meta = {}
    claims, m = split_claims(text); add_meta(meta, m)
    if not claims: return [], meta
    a, m1 = _label(text, evidence, claims, 1, allow_background); b, m2 = _label(text, evidence, claims, 2, allow_background)
    add_meta(meta, m1); add_meta(meta, m2)
    res = []
    for i, c in enumerate(claims):
        la, lb = a.get(i, {}).get('label'), b.get(i, {}).get('label')
        if (la in LABELS) != (lb in LABELS): la = lb = la if la in LABELS else lb
        votes = [la, lb]
        if la != lb:
            cc, m3 = _label(text, evidence, claims, 3 + i, allow_background); add_meta(meta, m3)
            votes.append(cc.get(i, {}).get('label'))
            v = collections.Counter(x for x in votes if x in LABELS).most_common(1)
            lab = v[0][0] if v and v[0][1] >= 2 else 'unsupported'
        else:
            lab = la if la in LABELS else 'unsupported'
        src = a.get(i, {}) if a.get(i, {}).get('label') == lab else b.get(i, {})
        ev = src.get('evidence') if isinstance(src.get('evidence'), str) else ''
        if lab == 'supported' and not (ev or '').strip(): lab = 'unsupported'
        res.append({'text': c, 'label': lab, 'votes': votes, 'evidence': ev, 'why': src.get('why', '')})
    return res, meta


# ------------------------------------------------------------------ ChronoLens Q&A, ported line by line from app.js qa()
def qa_route(L, text):
    """Returns ('preset', index) | ('node'|'location'|'event', id) | ('none', None), exactly as the web page decides."""
    def clean(s):
        return re.sub(r'[\s？?。！!]+', '', s)
    query = clean(text)
    nodes = L['socialNetwork']['nodes']
    ignored = {'为什么','为何','怎么','什么','如何','哪里','谁','哪年','何时','什么时候','哪里人','人物','原因','影响','结果','经历','生平','故事','关系','评价','介绍','讲讲','请问','结局','情况','哪个','怎么样','什么意思','有什么'}
    ignored.update(clean(n['name']) for n in nodes + L['locations'])
    from collections import Counter
    named = any(clean(n["name"]) in query for n in nodes + L["locations"])
    counts = Counter(k for q in L["questions"] for k in {clean(w) for w in q["pattern"].split("|")})
    best, score = None, 0
    for i, q in enumerate(L['questions']):
        if query and clean(q['question']) == query:
            return 'preset', i
        keys = {clean(k) for k in q['pattern'].split('|')}
        points = sum(len(k) for k in keys if k and (len(k)>=2 or named) and counts[k]==1 and k not in ignored and k in query)
        if points > score:
            best, score = i, points
        elif points == score:
            best = None
    if best is not None:
        return 'preset', best
    if text:
        pools = [('node', nodes[1:]), ('location', L['locations']), ('event', L['timelineEvents']), ('node', nodes[:1])]
        for kind, items in pools:
            for n in items:
                if n['name'] in text or (n.get('year') and str(n['year']) in text):
                    return kind, n['id']
    return 'none', None
