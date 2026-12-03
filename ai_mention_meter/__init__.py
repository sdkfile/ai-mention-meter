"""ai-mention-meter: AI 답변에서 브랜드 언급과 도메인 인용을 측정한다."""

__version__ = "0.1.0"

from .scoring import (
    Brand,
    brand_hit,
    cited_in,
    lint_patterns,
    name_to_pattern,
    score_records,
)

__all__ = [
    "__version__",
    "Brand",
    "brand_hit",
    "cited_in",
    "lint_patterns",
    "name_to_pattern",
    "score_records",
]
