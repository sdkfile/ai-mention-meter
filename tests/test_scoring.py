"""채점 회귀 테스트. 전부 실제로 당한 사고를 막는다."""
import re

import pytest

from ai_mention_meter.scoring import (
    Brand,
    brand_hit,
    cited_in,
    lint_patterns,
    name_to_pattern,
    score_records,
)


# ---------------------------------------------------------------- 단어 경계

def test_latin_brand_with_korean_particle_is_matched():
    """한국어 답변은 라틴 브랜드명에 조사를 바로 붙인다.

    파이썬 re 는 한글 음절을 단어 문자로 보므로 \\bremm\\b 가 "remm은" 을 놓친다.
    이걸 놓치면 언급률이 0% 로 나온다(실측에서 당한 사고).
    """
    pat = name_to_pattern("remm")
    assert re.search(pat, "remm은 회의록 앱입니다", re.I)
    assert re.search(pat, "추천: Remm, 다른 앱", re.I)
    # 옛 방식이 왜 틀렸는지 같은 테스트에 고정한다
    assert not re.search(r"\bremm\b", "remm은 회의록 앱입니다", re.I)


def test_latin_brand_does_not_match_inside_longer_word():
    pat = name_to_pattern("remm")
    assert not re.search(pat, "programme 안에는 없다", re.I)
    assert not re.search(pat, "remmington 은 다른 것", re.I)


def test_space_in_name_is_optional():
    pat = name_to_pattern("Popup Q")
    assert re.search(pat, "PopupQ 를 써 보세요", re.I)
    assert re.search(pat, "popup q 추천", re.I)


def test_korean_name_needs_no_ascii_boundary():
    pat = name_to_pattern("팝업큐")
    assert re.search(pat, "팝업큐가 좋습니다")


def test_empty_name_rejected():
    with pytest.raises(ValueError):
        name_to_pattern("  ")


# ---------------------------------------------------------------- 거짓 양성

def test_generic_acronym_pattern_is_a_false_positive():
    """일반 약어를 브랜드 패턴으로 쓰면 관련 없는 문장이 언급으로 잡힌다.

    브랜드명이 "SEO" 라고 하자. 아래 문장에 그 브랜드는 없는데 언급으로 센다.
    """
    seo = name_to_pattern("SEO")
    generic = "SEO 전략은 콘텐츠 품질이 핵심입니다. SEO 도구를 쓰세요."
    assert brand_hit(generic, [seo]) is True          # 거짓 양성이 실제로 난다
    assert lint_patterns([seo])                        # lint 가 미리 경고한다


def test_exclude_patterns_suppress_the_false_positive():
    seo = name_to_pattern("SEO")
    generic = "SEO 전략은 콘텐츠 품질이 핵심입니다. SEO 도구를 쓰세요."
    real = "문의는 SEO Lab 으로 주세요."
    exclude = [r"SEO\s*(전략|도구|최적화)"]
    assert brand_hit(generic, [seo], exclude) is False
    assert brand_hit(real, [seo], exclude) is True


def test_lint_passes_distinctive_names():
    assert lint_patterns([name_to_pattern("popupq")]) == []
    assert lint_patterns([name_to_pattern("팝업큐")]) == []


def test_lint_warns_on_short_latin_names():
    assert lint_patterns([name_to_pattern("zq")])


# ---------------------------------------------------------------- 인용 3값

def test_cited_true_when_domain_in_urls():
    assert cited_in(["https://popupq.io/pricing"], ["popupq.io"]) is True


def test_cited_false_when_absent():
    assert cited_in(["https://example.com/a"], ["popupq.io"]) is False


def test_cited_none_when_relay_unresolved():
    """중계 링크를 못 풀면 False 가 아니라 판정 불가다.

    False 로 세면 인용률 분모에 들어가 인용률이 거짓으로 내려간다.
    """
    assert cited_in(["https://example.com/a"], ["popupq.io"], unresolved=True) is None
    # 우리 도메인이 이미 보이면 복원 실패와 무관하게 True 다
    assert cited_in(["https://popupq.io/x"], ["popupq.io"], unresolved=True) is True


def test_cited_is_case_insensitive():
    assert cited_in(["HTTPS://PopupQ.IO/A"], ["popupq.io"]) is True


# ---------------------------------------------------------------- 레코드 채점

def _brand():
    return Brand(key="popupq", domains=["popupq.io"], names=["popupq", "팝업큐"])


def test_score_records_marks_failures_as_none():
    recs = [{"error": "HTTPError: 429"}]
    score_records(recs, _brand())
    assert recs[0]["mention"] is None
    assert recs[0]["cited"] is None


def test_score_records_fills_mention_and_cited():
    recs = [{"text": "팝업큐가 좋습니다", "urls": ["https://popupq.io/"]}]
    score_records(recs, _brand())
    assert recs[0]["mention"] is True
    assert recs[0]["cited"] is True


def test_brand_requires_domain_and_pattern():
    with pytest.raises(ValueError):
        Brand(key="x", domains=[], names=["x"])
    with pytest.raises(ValueError):
        Brand(key="x", domains=["x.com"])
