"""Cached chat client shared by eval/build.py and eval/judge.py.

Provider (EVAL_PROVIDER): 'openrouter' (free models, the course requirement) or 'deepseek'. Credentials come from the
environment or a .env at the repo root: OPENROUTER_API_KEY + OPENROUTER_BASE_URL, or DEEPSEEK_API_KEY + DEEPSEEK_BASE_URL.
If EVAL_PROVIDER is unset, OpenRouter is used when OPENROUTER_API_KEY is set. Nothing here hardcodes a key.
"""
import hashlib, json, os, pathlib, random, re, threading, time, collections, urllib.request, urllib.error

ROOT = pathlib.Path(__file__).resolve().parents[1]
EVAL = ROOT / 'eval'
CACHE = EVAL / 'cache'

for p in (ROOT / '.env', ROOT / 'benchmark/.env'):
    if p.exists():
        for line in p.read_text().splitlines():
            if '=' in line and not line.lstrip().startswith('#'):
                k, v = line.split('=', 1); os.environ.setdefault(k.strip(), v.strip())
PROVIDER = os.environ.get('EVAL_PROVIDER') or ('openrouter' if os.environ.get('OPENROUTER_API_KEY') else 'deepseek')
PROVIDERS = {'openrouter': ('OPENROUTER_API_KEY', 'OPENROUTER_BASE_URL', 'z-ai/glm-5.3:free'),
      'deepseek': ('DEEPSEEK_API_KEY', 'DEEPSEEK_BASE_URL', 'deepseek-flash')}
_P = PROVIDERS[PROVIDER]
KEY_VAR, URL_VAR = _P[0], _P[1]
MODEL = os.environ.get('EVAL_MODEL') or _P[2]
FREE = MODEL.endswith(':free')
USAGE = collections.Counter()
_lock = threading.Lock()


def base_url(provider=None):
    key, url, _ = PROVIDERS[provider or PROVIDER]
    b = os.environ.get(url, '').rstrip('/')
    if not b or not os.environ.get(key):
        raise RuntimeError(f'Set {key} and {url} in .env at the repo root (provider {provider or PROVIDER}).')
    return b


def api_key(provider=None):
    return os.environ[PROVIDERS[provider or PROVIDER][0]]


def split_model(model):
    """'deepseek:deepseek-flash' -> ('deepseek', 'deepseek-flash'); a name without a provider prefix uses PROVIDER."""
    head, _, rest = model.partition(':')
    return (head, rest) if rest and head in PROVIDERS else (PROVIDER, model)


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
        return d['out'], {'cache_hit': True, 'tokens_in': d.get('tin', 0), 'tokens_out': d.get('tout', 0), 'latency_s': d.get('sec', 0.0)}   # 缓存里存的是当时的实际用时
    provider, name = split_model(model)
    body = {'model': name, 'messages': messages, 'max_tokens': max_tokens, 'temperature': temperature}
    if json_mode: body['response_format'] = {'type': 'json_object'}
    attempt = n429 = 0; start = time.time()      # 用时包含限流等待
    while True:
        try:
            req = urllib.request.Request(base_url(provider) + '/chat/completions', data=json.dumps(body).encode(),
                                         headers={'Authorization': 'Bearer ' + api_key(provider), 'Content-Type': 'application/json'})
            with urllib.request.urlopen(req, timeout=300) as r: d = json.load(r)
            if 'error' in d and not d.get('choices'): raise RuntimeError(f"API error: {str(d['error'])[:300]}")
            u = d.get('usage', {}) or {}; txt = (d['choices'][0]['message'].get('content') or '').strip()
            out = _parse_json(txt) if json_mode else txt
            tin, tout = u.get('prompt_tokens', 0), u.get('completion_tokens', 0)
            with _lock: USAGE['calls'] += 1; USAGE['tokens_in'] += tin; USAGE['tokens_out'] += tout
            CACHE.mkdir(exist_ok=True); cf.write_text(json.dumps({'model': model, 'out': out, 'tin': tin, 'tout': tout, 'sec': round(time.time() - start, 2)}, ensure_ascii=False))
            return out, {'cache_hit': False, 'tokens_in': tin, 'tokens_out': tout, 'latency_s': round(time.time() - start, 2)}
        except Exception as e:
            limited = isinstance(e, urllib.error.HTTPError) and (e.code == 429 or e.code >= 500)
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
