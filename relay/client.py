"""One chat call to any OpenAI-compatible server. Standard library only.

The key and a private base URL come from environment variables. Neither is ever put in a record.
"""
import json
import os
import re
import time
import urllib.error
import urllib.request


def _env(name):
    if os.environ.get(name):
        return os.environ[name]
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        raise RuntimeError(f"environment variable {name} is not set") from None


def _base(m):
    url = (_env(m["base_url_env"]) if m.get("base_url_env") else m["base_url"]).rstrip("/")
    if re.match(r"https?://[^/]+:4000(?:/|$)", url):
        raise ValueError("port 4000 is off limits")
    return url


def _redact(text, secrets):
    for s in secrets:
        if s:
            text = text.replace(s, "[redacted]")
    return re.sub(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b", "[address]", text)[:1500]


def chat(m, prompt):
    base, key = _base(m), _env(m["key_env"]) if m.get("key_env") else None
    body = {"model": m["model"], "messages": [{"role": "user", "content": prompt}], **m["settings"]}
    headers = {"Content-Type": "application/json", "User-Agent": "python"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(base + "/chat/completions", json.dumps(body).encode(), headers)
    r = {"status": "failed", "http": None, "error": None, "reply": None, "raw_reply": None, "model_returned": None,
         "finish_reason": None, "usage": None, "no_answer": False}
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=m["timeout"]) as resp:
            r["http"] = resp.status
            out = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        r["http"] = e.code
        r["error"] = _redact(e.read().decode("utf-8", "replace"), (key, base))
        r["retry_after"] = e.headers.get("Retry-After")
    except (OSError, ValueError) as e:  # refused, timed out, cut connection, broken JSON
        r["error"] = _redact(f"{type(e).__name__}: {e}", (key, base))
        r["no_answer"] = True
    else:
        ch = (out.get("choices") or [{}])[0]
        msg = ch.get("message") or {}
        raw = msg.get("content") or ""
        text = re.sub(r"^\s*<(think|thought)>.*?</\1>", "", raw, flags=re.S).strip()
        r.update(raw_reply=raw, reply=text, model_returned=out.get("model"), finish_reason=ch.get("finish_reason"),
                 usage=out.get("usage"))
        if msg.get("reasoning_content"):
            r["reasoning"] = msg["reasoning_content"]
        if not text:
            r["error"] = "empty reply"
        elif re.match(r"<(think|thought)>", text):
            r["error"] = "thinking text was cut off"
        elif r["finish_reason"] != "stop":
            r["error"] = f"finish reason {r['finish_reason']}"
        else:
            r["status"] = "ok"
    r["seconds"] = round(time.time() - t0, 2)
    return r
