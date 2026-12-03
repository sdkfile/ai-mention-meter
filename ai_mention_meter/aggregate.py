"""엔진별 / 질문별 집계.

인용률 분모에서 '판정 불가'(cited is None) 를 빼는 것이 이 모듈의 핵심이다.
그걸 빼지 않으면 중계 링크를 쓰는 엔진의 인용률이 0% 로 보인다.
"""
import collections
from urllib.parse import urlparse


def pct(hit, total):
    if not total:
        return None
    return round(100.0 * hit / total, 1)


def _domain(url):
    try:
        return urlparse(url).netloc.lower().replace("www.", "")
    except Exception:
        return ""


def aggregate(records, brand, engines, questions, top_domains=12):
    ok = [r for r in records if not r.get("error")]
    cite_pool = [r for r in ok if r.get("cited") is not None]
    mention_n = sum(1 for r in ok if r.get("mention"))
    cited_n = sum(1 for r in cite_pool if r.get("cited"))

    by_engine = []
    for en in engines:
        rs = [r for r in ok if r.get("engine") == en]
        pool = [r for r in rs if r.get("cited") is not None]
        note = ""
        unresolved = sum(1 for r in rs if r.get("urls_unresolved"))
        if unresolved:
            note = ("인용 주소를 복원하지 못한 답변 %d건은 인용 판정에서 뺐습니다."
                    % unresolved)
        if rs and not pool:
            note = note or "인용 주소를 확인할 수 없어 판정하지 못했습니다."
        by_engine.append({
            "engine": en,
            "n": len(rs),
            "mention_n": sum(1 for r in rs if r.get("mention")),
            "mention_pct": pct(sum(1 for r in rs if r.get("mention")), len(rs)),
            "cited_n": sum(1 for r in pool if r.get("cited")),
            "cite_denom": len(pool),
            "cited_pct": pct(sum(1 for r in pool if r.get("cited")), len(pool)),
            "note": note,
        })

    by_question = []
    for qi, q in enumerate(questions):
        rs = [r for r in ok if r.get("qi") == qi]
        pool = [r for r in rs if r.get("cited") is not None]
        by_question.append({
            "qi": qi,
            "q": q,
            "n": len(rs),
            "mention_n": sum(1 for r in rs if r.get("mention")),
            "mention_pct": pct(sum(1 for r in rs if r.get("mention")), len(rs)),
            "cited_n": sum(1 for r in pool if r.get("cited")),
            "cite_denom": len(pool),
        })

    domains = collections.Counter()
    for r in ok:
        for d in {_domain(u) for u in (r.get("urls_resolved") or r.get("urls") or [])}:
            if d:
                domains[d] += 1

    costs = [r.get("cost") for r in ok if r.get("cost") is not None]
    return {
        "brand": brand.key,
        "domains": brand.domains,
        "patterns": brand.patterns,
        "lint_warnings": brand.lint(),
        "totals": {
            "answers": len(records),
            "ok": len(ok),
            "failed": len(records) - len(ok),
            "mention_n": mention_n,
            "mention_pct": pct(mention_n, len(ok)),
            "cited_n": cited_n,
            "cite_denom": len(cite_pool),
            "cited_pct": pct(cited_n, len(cite_pool)),
            "cost_usd": round(sum(costs), 4) if costs else None,
            "cost_per_answer_usd": round(sum(costs) / len(costs), 4) if costs else None,
        },
        "by_engine": by_engine,
        "by_question": by_question,
        "top_cited_domains": [
            {"domain": d, "answers": n} for d, n in domains.most_common(top_domains)
        ],
    }
