"""OpenRouter 호출 래퍼. 비용 누적, 재시도, 인용 URL 추출.

의존성은 표준 라이브러리뿐이다.
"""
import json
import os
import threading
import time
import urllib.request

API = "https://openrouter.ai/api/v1/chat/completions"

# 우리가 실측에 쓴 기본 엔진. --engine 이름=모델 로 덮어쓸 수 있다.
DEFAULT_ENGINES = {
    "chatgpt": "openai/gpt-6.2-sol",
    "perplexity": "perplexity/sonar",
    "gemini": "google/gemini-4-carbon",
    "claude": "anthropic/claude-sonnet-5.5",
}

# 자체 검색을 내장한 모델은 web 플러그인을 붙이면 중복이거나 거절된다.
NATIVE_SEARCH_PREFIXES = ("perplexity/",)


class Ledger(object):
    """실제 과금액(usage.cost) 합계를 스레드 안전하게 모은다."""

    def __init__(self):
        self._lock = threading.Lock()
        self.total = 0.0
        self.calls = 0
        self.by_tag = {}

    def add(self, cost, tag="other"):
        with self._lock:
            self.calls += 1
            if cost:
                self.total += float(cost)
                self.by_tag[tag] = self.by_tag.get(tag, 0.0) + float(cost)

    def snapshot(self):
        with self._lock:
            return {
                "total_cost_usd": round(self.total, 4),
                "calls": self.calls,
                "by_tag": dict((k, round(v, 4)) for k, v in self.by_tag.items()),
            }


LEDGER = Ledger()


def api_key():
    k = os.environ.get("OPENROUTER_API_KEY")
    if not k:
        raise SystemExit(
            "OPENROUTER_API_KEY 환경변수가 없습니다. "
            "https://openrouter.ai 에서 키를 받아 export 하세요."
        )
    return k


def _citations(payload, message):
    urls = []
    for a in (message.get("annotations") or []):
        if a.get("type") == "url_citation":
            u = (a.get("url_citation") or {}).get("url")
            if u:
                urls.append(u)
    urls += [u for u in (payload.get("citations") or []) if isinstance(u, str)]
    return sorted(set(urls))


def ask(model, prompt, web=True, max_tokens=1500, retries=3, timeout=240,
        tag="measure", ledger=None):
    """한 번 호출한다. 반환은 dict(text, urls, cost, model) 또는 dict(error, model)."""
    ledger = ledger if ledger is not None else LEDGER
    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "usage": {"include": True},
    }
    if web and not model.startswith(NATIVE_SEARCH_PREFIXES):
        body["plugins"] = [{"id": "web", "engine": "native"}]
    data = json.dumps(body).encode("utf-8")
    headers = {
        "Authorization": "Bearer " + api_key(),
        "Content-Type": "application/json",
    }
    err = "unknown"
    for attempt in range(retries):
        req = urllib.request.Request(API, data=data, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                payload = json.load(resp)
            if payload.get("error"):
                raise RuntimeError(str(payload["error"])[:300])
            message = payload["choices"][0]["message"]
            cost = (payload.get("usage") or {}).get("cost")
            ledger.add(cost, tag)
            return {
                "text": message.get("content") or "",
                "urls": _citations(payload, message),
                "cost": cost,
                "model": model,
            }
        except Exception as exc:  # 네트워크·쿼터 오류는 재시도 대상이다
            err = "%s: %s" % (type(exc).__name__, str(exc)[:300])
            if attempt < retries - 1:
                time.sleep(3 * (attempt + 1))
    return {"error": err, "model": model}
