"""Minimal OpenAI-compatible client (DeepSeek by default) with JSON parsing and retries."""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_BASE = "https://api.deepseek.com"
DEFAULT_MODEL = "deepseek-v4-pro"
CONFIG_FILE = Path.home() / ".config" / "histfig" / ".env"


def _read_env_file(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    try:
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip().strip('"').strip("'")
            if k.startswith(("DEEPSEEK_", "HISTFIG_")):
                out[k] = v
    except OSError:
        pass
    return out


def config() -> dict:
    """Resolve base URL, model and key. The key is never printed or written."""
    file_vals = _read_env_file(CONFIG_FILE)
    for k, v in file_vals.items():
        os.environ.setdefault(k, v)
    base = (os.environ.get("HISTFIG_BASE_URL") or os.environ.get("DEEPSEEK_BASE_URL") or DEFAULT_BASE).rstrip("/")
    model = os.environ.get("HISTFIG_MODEL") or os.environ.get("DEEPSEEK_MODEL") or DEFAULT_MODEL
    key = os.environ.get("HISTFIG_API_KEY") or os.environ.get("DEEPSEEK_API_KEY") or ""
    thinking = (os.environ.get("HISTFIG_THINKING") or "disabled").strip().lower()
    try:
        max_tokens = int(os.environ.get("HISTFIG_MAX_TOKENS") or (32768 if thinking not in ("disabled", "none", "off", "") else 8192))
    except ValueError:
        max_tokens = 8192
    return {"base_url": base, "model": model, "api_key": key, "thinking": thinking, "max_tokens": max_tokens}


def _thinking_fields(level: str) -> dict:
    level = (level or "").strip().lower()
    if level in ("disabled", "none", "off"):
        return {"thinking": {"type": "disabled"}}
    if level in ("enabled", "on", "low", "high", "max"):
        effort = level if level in ("low", "high", "max") else "high"
        return {"thinking": {"type": "enabled"}, "reasoning_effort": effort}
    return {}


def parse_json(text: str):
    """Parse a model reply that should contain one JSON object (tolerates fences and <think>)."""
    if not isinstance(text, str):
        raise ValueError("模型没有返回文本")
    t = re.sub(r"<think>.*?</think>", "", text, flags=re.S | re.I).strip()
    m = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", t, flags=re.S | re.I)
    if m:
        t = m.group(1).strip()
    else:
        m = re.search(r"```(?:json)?\s*(.*?)\s*```", t, flags=re.S | re.I)
        if m:
            t = m.group(1).strip()
    try:
        data = json.loads(t)
    except json.JSONDecodeError:
        start = -1
        for i, ch in enumerate(t):
            if ch in "{[":
                start = i
                break
        if start < 0:
            raise ValueError("模型返回中没有 JSON")
        data, _ = json.JSONDecoder().raw_decode(t[start:])
    if isinstance(data, dict) and len(data) == 1:
        k, v = next(iter(data.items()))
        if k.lower() in ("outline", "lesson", "storyboard", "data", "result", "segments", "response") and isinstance(v, (dict, list)):
            data = v
    return data


def chat(messages: list[dict], *, model: str | None = None, base_url: str | None = None, api_key: str | None = None,
         json_mode: bool = True, max_tokens: int | None = None, temperature: float = 0.3,
         timeout: int = 240, retries: int = 3, thinking: str | None = None) -> tuple[str, dict]:
    """Call /chat/completions. Returns (content, meta) with usage/seconds/attempts."""
    cfg = config()
    model = model or cfg["model"]
    base_url = (base_url or cfg["base_url"]).rstrip("/")
    api_key = api_key or cfg["api_key"]
    if not api_key:
        raise RuntimeError("未配置 DEEPSEEK_API_KEY（环境变量或 ~/.config/histfig/.env）")
    if max_tokens is None:
        max_tokens = cfg["max_tokens"]
    if thinking is None:
        thinking = cfg["thinking"]
    url = base_url + "/chat/completions"
    body = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    if os.getenv("HISTFIG_THINKING_STYLE") == "boolean":
        body["enable_thinking"] = thinking not in ("disabled", "none", "off", "")
    else:
        body.update(_thinking_fields(thinking))
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    last_err: Exception | None = None
    started = time.time()
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(
                url, data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                headers={"Content-Type": "application/json", "Authorization": "Bearer " + api_key},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            content = data["choices"][0]["message"].get("content") or ""
            reasoning = data["choices"][0]["message"].get("reasoning_content") or ""
            if not isinstance(content, str) or not content.strip():
                if reasoning:
                    raise RuntimeError("模型只返回了思考内容、没有正文：请设置 HISTFIG_THINKING=disabled 或增大 HISTFIG_MAX_TOKENS")
                raise ValueError("模型返回了空内容")
            meta = {
                "model": data.get("model", model),
                "usage": data.get("usage", {}),
                "seconds": round(time.time() - started, 2),
                "attempts": attempt,
            }
            return content, meta
        except urllib.error.HTTPError as exc:
            detail = exc.read(400).decode("utf-8", "replace")
            if exc.code == 401 or exc.code == 403:
                raise RuntimeError(f"模型接口拒绝认证（HTTP {exc.code}），请检查 API 密钥") from None
            if exc.code == 400 and "response_format" in body and "response_format" in detail:
                body.pop("response_format", None)
                continue
            last_err = RuntimeError(f"模型接口 HTTP {exc.code}：{detail[:200]}")
            if exc.code not in (408, 409, 429, 500, 502, 503, 504):
                raise last_err from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_err = RuntimeError(f"无法连接模型接口 {base_url}：{exc}")
        except (KeyError, IndexError, ValueError, json.JSONDecodeError) as exc:
            last_err = RuntimeError(f"模型返回格式异常：{exc}")
        if attempt < retries:
            time.sleep(min(12, 2 ** attempt))
    raise last_err or RuntimeError("模型调用失败")
