"""브랜드 언급 / 도메인 인용 채점.

핵심은 정규식 경계 처리다. 한국어 답변에서 라틴 문자 브랜드명은 조사가 바로
붙는다("remm은", "Popup Q를"). 파이썬 ``re`` 는 한글 음절을 단어 문자로 보기
때문에 ``\bremm\b`` 는 "remm은" 을 못 잡는다(실측 2026-12). 그래서 단어 경계를
``\b`` 대신 ASCII 전용 전방/후방 탐색으로 만든다.
"""
import re

# ASCII 영숫자만 경계로 본다. 한글·조사는 경계로 인정하므로 "remm은" 이 잡힌다.
_L = r"(?<![A-Za-z0-9])"
_R = r"(?![A-Za-z0-9])"

# 짧은 영문 약어는 일반 명사와 충돌해 거짓 양성을 만든다.
# 예: 브랜드명이 "SEO" 이면 "SEO 전략이 중요합니다" 같은 일반 문장이 언급으로 잡힌다.
GENERIC_TOKENS = frozenset("""
ai aeo api app b2b b2c crm cs erp geo kpi llm mcp qr rag roi saas sdk seo
seo2 sem smm ui ux cms cdn api2 ads app2 web io co
""".split())

MIN_SAFE_LEN = 4


def name_to_pattern(name):
    """브랜드명을 정규식으로 바꾼다. 공백은 있으나 없으나 맞춘다.

    >>> name_to_pattern("Popup Q")
    '(?<![A-Za-z0-9])Popup\\\\s?Q(?![A-Za-z0-9])'
    """
    name = (name or "").strip()
    if not name:
        raise ValueError("브랜드명이 비어 있습니다")
    esc = re.escape(name).replace(r"\ ", r"\s?")
    if re.match(r"^[A-Za-z0-9 .\-]+$", name):
        return _L + esc + _R
    return esc


def lint_patterns(patterns):
    """거짓 양성을 낼 만한 패턴을 경고로 돌려준다. 차단은 하지 않는다."""
    warnings = []
    for p in patterns:
        bare = re.sub(r"\(\?<?[!=][^)]*\)|\\b|\\s\?|\\|[()]", "", p).strip().lower()
        if not bare:
            continue
        if bare in GENERIC_TOKENS:
            warnings.append(
                "%s: 일반 약어라 관련 없는 문장도 언급으로 잡힙니다. "
                "정식 표기를 쓰거나 exclude_patterns 를 넣으세요." % p
            )
        elif bare.isascii() and bare.isalpha() and len(bare) < MIN_SAFE_LEN:
            warnings.append(
                "%s: %d글자 영문이라 거짓 양성 위험이 있습니다. 확인해 보세요."
                % (p, len(bare))
            )
    return warnings


class Brand(object):
    """측정 대상 하나. 패턴·제외 패턴·도메인을 담는다."""

    def __init__(self, key, domains, patterns=None, names=None,
                 exclude_patterns=None, questions=None):
        self.key = key
        self.domains = [d.strip().lower().lstrip(".") for d in (domains or []) if d.strip()]
        pats = list(patterns or [])
        pats += [name_to_pattern(n) for n in (names or [])]
        if not pats:
            raise ValueError("%s: brand_patterns 또는 brand_names 가 필요합니다" % key)
        self.patterns = pats
        self.exclude_patterns = list(exclude_patterns or [])
        self.questions = list(questions or [])
        if not self.domains:
            raise ValueError("%s: domains 가 필요합니다" % key)

    @classmethod
    def from_dict(cls, key, d):
        return cls(
            key=key,
            domains=d.get("domains"),
            patterns=d.get("brand_patterns"),
            names=d.get("brand_names"),
            exclude_patterns=d.get("exclude_patterns"),
            questions=d.get("questions"),
        )

    def lint(self):
        return lint_patterns(self.patterns)


def brand_hit(text, patterns, exclude_patterns=None):
    """본문에 브랜드가 언급됐는지. 제외 패턴에 걸리는 구간은 먼저 지운다."""
    if not text:
        return False
    for ex in (exclude_patterns or []):
        text = re.sub(ex, " ", text, flags=re.I)
    return any(re.search(p, text, re.I) for p in patterns)


def cited_in(urls, domains, unresolved=False):
    """우리 도메인이 인용됐는지. 3값이다.

    True 인용됨 / False 인용 안 됨 / None 판정 불가.

    None 이 필요한 이유: Gemini 는 인용 주소를 중계 링크로 돌려준다. 원주소를
    복원하지 못한 답변을 False 로 세면 인용률이 거짓으로 내려간다. 분모에서 뺀다.
    """
    joined = " ".join(u for u in (urls or []) if u).lower()
    if any(d in joined for d in domains):
        return True
    if unresolved:
        return None
    return False


def score_records(records, brand):
    """측정 레코드에 mention / cited 를 채워 넣는다. 레코드를 제자리에서 고친다."""
    for r in records:
        if r.get("error"):
            r["mention"] = None
            r["cited"] = None
            r["na_reason"] = "호출 실패"
            continue
        r["mention"] = brand_hit(r.get("text"), brand.patterns, brand.exclude_patterns)
        r["cited"] = cited_in(
            r.get("urls_resolved") or r.get("urls"),
            brand.domains,
            unresolved=bool(r.get("urls_unresolved")),
        )
        if r["cited"] is None:
            r["na_reason"] = "인용 주소 복원 실패"
    return records
