"""중계 인용 링크를 원주소로 되돌린다.

Gemini 는 인용을 vertexaisearch.cloud.google.com 중계 주소로 돌려준다. 그대로
두면 우리 도메인이 인용됐는지 판정할 수 없다. 실측(2026-12)에서 Gemini 인용
0/30 으로 보였던 것이 전부 이 중계 링크였다.
"""
import concurrent.futures as cf
import urllib.request

RELAY_HOSTS = ("vertexaisearch.cloud.google.com",)
_UA = "Mozilla/5.0 (compatible; ai-mention-meter)"


def is_relay(url):
    return any(h in url for h in RELAY_HOSTS)


def resolve_one(url, timeout=20):
    """최종 주소를 돌려준다. 못 풀면 None."""
    req = urllib.request.Request(url, headers={"User-Agent": _UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.geturl()
    except Exception:
        return None


def resolve_records(records, concurrency=10, timeout=20):
    """레코드의 중계 URL 을 풀어 urls_resolved / urls_unresolved 를 채운다."""
    need = sorted({u for r in records for u in (r.get("urls") or []) if is_relay(u)})
    table = {}
    if need:
        with cf.ThreadPoolExecutor(concurrency) as ex:
            futs = {ex.submit(resolve_one, u, timeout): u for u in need}
            for fu in cf.as_completed(futs):
                table[futs[fu]] = fu.result()
    for r in records:
        urls = r.get("urls") or []
        resolved, unresolved = [], 0
        for u in urls:
            if is_relay(u):
                got = table.get(u)
                if got and not is_relay(got):
                    resolved.append(got)
                else:
                    unresolved += 1
            else:
                resolved.append(u)
        r["urls_resolved"] = resolved
        r["urls_unresolved"] = unresolved
    return len(need), sum(1 for u in need if table.get(u))
