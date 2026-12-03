"""집계·리포트 테스트."""
from ai_mention_meter.aggregate import aggregate, pct
from ai_mention_meter.report import to_markdown
from ai_mention_meter.scoring import Brand

# 금지 문자는 코드포인트로 조립한다. 리터럴로 적으면 일괄 치환이 기대값까지
# 바꿔 검사가 조용히 뒤집힌다.
MIDDOT = chr(0x00B7)
EMDASH = chr(0x2014)


def _brand():
    return Brand(key="popupq", domains=["popupq.io"], names=["popupq"],
                 questions=["질문 하나", "질문 둘"])


def _records():
    return [
        {"qi": 0, "engine": "perplexity", "mention": True, "cited": True,
         "urls": ["https://popupq.io/"], "cost": 0.006},
        {"qi": 0, "engine": "gemini", "mention": True, "cited": None,
         "urls": ["https://vertexaisearch.cloud.google.com/x"],
         "urls_unresolved": 1, "cost": 0.07},
        {"qi": 1, "engine": "perplexity", "mention": False, "cited": False,
         "urls": ["https://other.example/"], "cost": 0.006},
        {"qi": 1, "engine": "gemini", "error": "Timeout"},
    ]


def test_pct_handles_zero_denominator():
    assert pct(0, 0) is None
    assert pct(1, 3) == 33.3


def test_unjudged_citations_leave_the_denominator():
    r = aggregate(_records(), _brand(), ["perplexity", "gemini"], _brand().questions)
    t = r["totals"]
    assert t["ok"] == 3 and t["failed"] == 1
    # 언급 분모는 성공 응답 3건, 인용 분모는 판정 가능한 2건이다
    assert (t["mention_n"], t["mention_pct"]) == (2, 66.7)
    assert (t["cited_n"], t["cite_denom"], t["cited_pct"]) == (1, 2, 50.0)


def test_engine_with_only_unresolved_citations_reports_not_zero():
    r = aggregate(_records(), _brand(), ["perplexity", "gemini"], _brand().questions)
    gem = [e for e in r["by_engine"] if e["engine"] == "gemini"][0]
    assert gem["cite_denom"] == 0
    assert gem["cited_pct"] is None   # 0% 가 아니라 '측정 불가'
    assert "복원하지 못한" in gem["note"]


def test_cost_per_answer_is_reported():
    r = aggregate(_records(), _brand(), ["perplexity", "gemini"], _brand().questions)
    assert r["totals"]["cost_usd"] == 0.082
    assert r["totals"]["cost_per_answer_usd"] == 0.0273


def test_markdown_has_no_banned_punctuation():
    md = to_markdown(aggregate(_records(), _brand(), ["perplexity", "gemini"],
                               _brand().questions))
    assert MIDDOT not in md
    assert EMDASH not in md


def test_markdown_reports_unmeasurable_citation_rate_in_words():
    md = to_markdown(aggregate(_records(), _brand(), ["perplexity", "gemini"],
                               _brand().questions))
    assert "측정 불가" in md
    assert "언급 0건 질문" in md
