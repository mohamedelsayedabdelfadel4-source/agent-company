#!/usr/bin/env python3
"""مزوّد بيرفض max_tokens: الخطوة لازم تكمّل بـmax_completion_tokens.

الباج اللي الاختبار ده بيمسكه: كرسي مربوط بموديل OpenAI جديد كان بيرجع 400
في أول تعديل في كل جولة، بـ0 توكن — فالتعديل يضيع والبوابة ما تعديش،
والمهمة ترجع تستنى للأبد.

    python3 tests/check_llm_retry.py
"""
from __future__ import annotations

import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from company import llm  # noqa: E402


CALLS = []


def fake_http(url, payload, headers, provider=""):
    CALLS.append(dict(payload))
    if "max_tokens" in payload:
        raise llm.LLMError(
            "شات جي بي تي رجّع خطأ (400). Unsupported parameter: 'max_tokens' is not "
            "supported with this model. Use 'max_completion_tokens' instead.")
    return {"choices": [{"message": {"content": "تم"}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 2}}


def check_max_tokens_fallback() -> None:
    CALLS.clear()
    original = llm._http_json
    llm._http_json = fake_http
    try:
        out = llm._openai_call("https://api.openai.com/v1", "k", "gpt-test",
                               "sys", "prompt", None, 0.2, 300, provider="openai")
    finally:
        llm._http_json = original
    assert out.get("text") == "تم", out
    assert len(CALLS) == 2, CALLS
    assert "max_tokens" in CALLS[0], CALLS[0]
    assert "max_tokens" not in CALLS[1], CALLS[1]
    assert CALLS[1].get("max_completion_tokens") == 300, CALLS[1]
    print("مزوّد بيرفض max_tokens: الخطوة كملت بـmax_completion_tokens ✅")


def main() -> int:
    check_max_tokens_fallback()
    print("الخطوات ما بتفشلش على اختلاف اسم باراميتر المزوّد.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
