"""DeepSeek client for the benchmark (judge + no-database baseline). Reads DEEPSEEK_API_KEY from ../.env or ../agent/.env.
Every call is cached on disk by (model, messages, settings), so rescoring a run is free and repeatable."""
import json, os, time, hashlib, pathlib, threading, urllib.request, urllib.error

HERE = pathlib.Path(__file__).parent
for p in [HERE / '.env', HERE.parent / '.env', HERE.parent / 'agent/.env']:
    if p.exists():
        for line in p.read_text().splitlines():
            if '=' in line and not line.lstrip().startswith('#'):
                k, v = line.split('=', 1); os.environ.setdefault(k.strip(), v.strip())
BASE = os.environ.get('DEEPSEEK_BASE_URL', '').rstrip('/')   # set in .env (see .env.example); never commit the key
JUDGE_MODEL = os.environ.get('JUDGE_MODEL') or 'deepseek-flash'
CACHE = HERE / 'cache'
USAGE = {'calls': 0, 'cached': 0, 'prompt_tokens': 0, 'completion_tokens': 0}
_lock = threading.Lock()


def chat(messages, model=None, json_mode=True, max_tokens=12000, temperature=0.0, retries=4, cache=True):
    if not BASE or not os.environ.get('DEEPSEEK_API_KEY'):
        raise RuntimeError('Set DEEPSEEK_API_KEY and DEEPSEEK_BASE_URL in .env (copy .env.example).')
    model = model or JUDGE_MODEL
    body = {'model': model, 'messages': messages, 'max_tokens': max_tokens, 'temperature': temperature}
    if json_mode: body['response_format'] = {'type': 'json_object'}
    key = hashlib.sha256(json.dumps([model, messages, json_mode, temperature], ensure_ascii=False).encode()).hexdigest()[:24]
    cf = CACHE / f'{key}.json'
    if cache and cf.exists():
        with _lock: USAGE['cached'] += 1
        return json.loads(cf.read_text())['out']
    for attempt in range(retries):
        try:
            req = urllib.request.Request(BASE + '/chat/completions', data=json.dumps(body).encode(),
                                         headers={'Authorization': 'Bearer ' + os.environ['DEEPSEEK_API_KEY'], 'Content-Type': 'application/json'})
            with urllib.request.urlopen(req, timeout=300) as r: d = json.load(r)
            u = d.get('usage', {})
            with _lock:
                USAGE['calls'] += 1; USAGE['prompt_tokens'] += u.get('prompt_tokens', 0); USAGE['completion_tokens'] += u.get('completion_tokens', 0)
            txt = d['choices'][0]['message']['content'].strip()
            if json_mode:
                if txt.startswith('```'): txt = txt.strip('`').split('\n', 1)[1].rsplit('```', 1)[0]
                out = json.loads(txt)
            else:
                out = txt
            if cache:
                CACHE.mkdir(exist_ok=True); cf.write_text(json.dumps({'model': model, 'out': out}, ensure_ascii=False))
            return out
        except Exception as e:
            if isinstance(e, urllib.error.HTTPError):
                e = RuntimeError(f'HTTP {e.code}: {e.read()[:300].decode(errors="replace")}')
            if attempt == retries - 1: raise e
            if isinstance(e, json.JSONDecodeError): body['max_tokens'] = int(body['max_tokens'] * 1.6)
            time.sleep(3 * (attempt + 1))
