"""LLM 호출: Gemini -> OpenRouter 순서. 응답은 JSON으로 받고 디스크에 캐시한다.

키를 찾는 위치는 paths.py 참고.
"""
import hashlib
import json
import logging
import os
import re
import threading
import time
from collections import deque
from pathlib import Path

import httpx

from .paths import DATA

CACHE = DATA / "cache"

PROVIDERS = [
    ("gemini", "https://generativelanguage.googleapis.com/v1beta/openai",
     "GEMINI_API_KEY", "GEMINI_MODEL", "gemini-3.8-flash", True),
    ("openrouter", "https://openrouter.ai/api/v1",
     "OPENROUTER_API_KEY", "OPENROUTER_MODEL", "openrouter/free", False),
]

used_models: set[str] = set()
# FRESH가 켜지면 저장본이 있어도 새로 호출하고, 호출이 실패할 때만 저장본으로 대신한다.
FRESH = False
stats = {"live": 0, "cached": 0, "fallback": 0}


log = logging.getLogger("uvicorn.error")
RPM = int(os.environ.get("GEMINI_RPM") or 12)  # 무료 한도에 걸리지 않게 분당 호출 수를 스스로 제한
_sent: deque[float] = deque()
_turn = threading.Lock()


def _wait_turn() -> None:
    while True:
        with _turn:
            now = time.time()
            while _sent and now - _sent[0] > 60:
                _sent.popleft()
            if len(_sent) < RPM:
                _sent.append(now)
                return
            wait = 60 - (now - _sent[0]) + 0.1
        time.sleep(wait)


def _parse(text: str) -> dict:
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        return json.loads(text)
    except ValueError:
        start, end = text.find("{"), text.rfind("}")
        return json.loads(text[start:end + 1])


class _Reply:
    def __init__(self, status_code: int, text: str):
        self.status_code, self.text = status_code, text

    def json(self):
        return json.loads(self.text)


def _post(url: str, payload: dict, key: str, limit: float = 150) -> _Reply:
    """응답 전체에 시간 제한을 둔다. 일부 제공자는 답을 만드는 동안 빈 글자를 계속 보내서
    읽기 제한 시간만으로는 끝없이 기다리게 된다."""
    deadline = time.time() + limit
    with httpx.stream("POST", url, json=payload, timeout=httpx.Timeout(30, read=90),
                      headers={"Authorization": f"Bearer {key}"}) as r:
        parts = []
        for chunk in r.iter_bytes():
            parts.append(chunk)
            if time.time() > deadline:
                raise httpx.ReadTimeout(f"{limit:.0f}초 안에 답이 끝나지 않음")
        return _Reply(r.status_code, b"".join(parts).decode("utf-8", "replace"))


def ask_json(system: str, user: str, tag: str) -> dict:
    """같은 입력은 캐시에서 돌려준다. tag는 캐시 파일 이름 앞부분."""
    digest = hashlib.sha256((system + "\n---\n" + user).encode("utf-8")).hexdigest()[:12]
    path = CACHE / f"{tag}-{digest}.json"
    def saved_copy(kind: str) -> dict:
        saved = json.loads(path.read_text("utf-8"))
        used_models.add(saved["model"])
        stats[kind] += 1
        return saved["data"]

    if path.exists() and not FRESH:
        return saved_copy("cached")
    # 저장본이 있으면 오래 재시도하지 않고, 다른 제공자로 넘기지도 않고 저장본으로 대신한다
    tries = 2 if path.exists() else 6
    errors = []
    for name, base, key_env, model_env, default, json_mode in PROVIDERS[:1] if path.exists() else PROVIDERS:
        key = os.environ.get(key_env, "").strip()
        if not key:
            errors.append(f"{name}: 키 없음")
            continue
        model = os.environ.get(model_env) or default
        payload = {"model": model, "messages": [{"role": "system", "content": system},
                                                {"role": "user", "content": user}]}
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        for attempt in range(tries if name == "gemini" else 1):  # 예비 제공자는 느려서 한 번만
            try:
                if name == "gemini":
                    _wait_turn()
                r = _post(base + "/chat/completions", payload, key)
                if r.status_code == 429:
                    quota = re.search(r'"quotaId":\s*"([^"]+)"', r.text)
                    delay = re.search(r'"retryDelay":\s*"([\d.]+)s"', r.text)
                    wait = min(float(delay[1]) + 1 if delay else 20, 60)
                    log.warning("%s 429 [%s] 한도=%s, %.0f초 대기", name, tag, quota and quota[1], wait)
                    errors.append(f"{name}: 429")
                    if re.search(r"per.?day", r.text, re.I):
                        break
                    time.sleep(wait)
                    continue
                if r.status_code != 200:
                    log.warning("%s HTTP %s [%s] %s", name, r.status_code, tag, r.text[:200])
                    errors.append(f"{name}: HTTP {r.status_code} {r.text[:150]}")
                    if r.status_code < 500:
                        break
                    time.sleep((5, 15, 30, 45, 60)[min(attempt, 4)])  # 서버 혼잡은 조금 기다리면 풀리는 경우가 많다
                    continue
                body = r.json()
                data = _parse(body["choices"][0]["message"]["content"])
                label = f"{name}:{body.get('model') or model}"
                CACHE.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps({"model": label, "data": data}, ensure_ascii=False, indent=1), "utf-8")
                used_models.add(label)
                stats["live"] += 1
                return data
            except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError) as e:
                log.warning("%s 실패 [%s] %s", name, tag, type(e).__name__)
                errors.append(f"{name}: {type(e).__name__}")
                time.sleep(2)
    if path.exists():
        return saved_copy("fallback")
    raise RuntimeError(f"LLM 호출 실패 [{tag}]: " + " / ".join(errors[-6:]))
