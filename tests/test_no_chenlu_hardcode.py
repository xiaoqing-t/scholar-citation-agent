"""Phase 4 不把陈露/代表作写进可执行代码。

允许：config 文件名、注释、报告文案。测试用 tokenize 去掉 STRING/COMMENT
后再扫描，因此 `chenlu_phase2a1.json` 这类配置文件名不会误报。
"""

from __future__ import annotations

import io
import json
import tokenize
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PHASE4_CODE = [
    ROOT / "run_phase4.py",
    ROOT / "pipeline_config.py",
]
# 另一个学者/代表作专属、不应出现在 Phase 4 可执行代码里的词。
CHENLU_ONLY_TOKENS = ["陈露", "Lu Chen", "SciEval", "WebSRC"]
# 俞凯也使用 LGESQL，但它只能来自 config，不能写进代码。
WORK_TOKENS = ["LGESQL", "F5-TTS", "VGG"]


_IGNORED_TOKEN_TYPES = {
    tokenize.COMMENT,
    tokenize.STRING,
}
for _name in ("FSTRING_START", "FSTRING_MIDDLE", "FSTRING_END"):
    _value = getattr(tokenize, _name, None)
    if _value is not None:
        _IGNORED_TOKEN_TYPES.add(_value)


def _code_only(path: Path) -> str:
    """去掉注释与字符串字面量（含 f-string 文本），只留可执行 token。"""
    tokens = []
    with open(path, encoding="utf-8") as handle:
        for token in tokenize.generate_tokens(handle.readline):
            if token.type in _IGNORED_TOKEN_TYPES:
                continue
            tokens.append(token.string)
    return " ".join(tokens)


class TestNoChenluHardcode(unittest.TestCase):
    def test_phase4_code_has_no_chenlu_tokens(self) -> None:
        for path in PHASE4_CODE:
            code = _code_only(path)
            for token in CHENLU_ONLY_TOKENS:
                self.assertNotIn(
                    token, code, f"{path.name} 可执行代码出现陈露专属词 {token!r}"
                )

    def test_phase4_code_does_not_branch_on_works(self) -> None:
        for path in PHASE4_CODE:
            code = _code_only(path)
            for token in WORK_TOKENS:
                self.assertNotIn(
                    token, code, f"{path.name} 可执行代码硬编码代表作 {token!r}"
                )

    def test_phase4_code_does_not_read_priority_or_overrides(self) -> None:
        code = _code_only(ROOT / "run_phase4.py")
        self.assertNotIn("priority_citers", code)
        self.assertNotIn("identity_overrides", code)

    def test_config_is_prior_free(self) -> None:
        raw = json.loads(
            (ROOT / "configs" / "kaiyu_v3.json").read_text(encoding="utf-8")
        )
        text = json.dumps(raw, ensure_ascii=False)
        for token in ("陈露", "Lu Chen", "chenlu", "SciEval", "WebSRC"):
            self.assertNotIn(token, text)
        self.assertNotIn("priority_citers", raw)
        self.assertNotIn("identity_overrides", raw)

    def test_pipeline_config_does_not_branch_on_scholar_name(self) -> None:
        code = _code_only(ROOT / "pipeline_config.py")
        for token in ("陈露", "Lu Chen", "俞凯", "Kai Yu"):
            self.assertNotIn(token, code)


if __name__ == "__main__":
    unittest.main()
