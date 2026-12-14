"""Phase 3.2 LLM rubric 模块。"""

from .client import LLMClient, LLMResponse
from .classify import (
    ALLOWED_IMPACT_TYPES,
    RUBRIC,
    build_prompt,
    classify_quote,
    compare_judgments,
    parse_judgment,
    rule_fallback,
)

__all__ = [
    "LLMClient",
    "LLMResponse",
    "ALLOWED_IMPACT_TYPES",
    "RUBRIC",
    "build_prompt",
    "classify_quote",
    "compare_judgments",
    "parse_judgment",
    "rule_fallback",
]
