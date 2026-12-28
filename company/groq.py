"""Groq كدلو مجاني تاني (100 طلب/يوم، من غير كارت).

مش بيتفعّل غير لما يبقى فيه GROQ_API_KEY. من غيره الكلاس ده بيفضل نايم
ومحدش بينده عليه.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"


class GroqError(Exception):
    """خطأ Groq ومعاه كود HTTP لو موجود، عشان llm.py يصنفه زي باقي المزوّدين."""

    def __init__(self, message: str, status: int = 0) -> None:
        super().__init__(message)
        self.status = status


class GroqAdapter:
    def __init__(self, api_key: str = "", model: str = "llama-3.3-70b-versatile") -> None:
        self.api_key = (api_key or "").strip()
        self.model = model

    def available(self) -> bool:
        return bool(self.api_key)

    def complete(self, system: str, prompt: str, schema: dict | None = None,
                 temperature: float = 0.6, max_tokens: int = 1200) -> dict:
        if not self.available():
            raise GroqError("مفيش مفتاح Groq.")
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if schema:
            payload["response_format"] = {"type": "json_object"}
        request = urllib.request.Request(
            ENDPOINT, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + self.api_key},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                data = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", "replace")[:300]
            except Exception:  # noqa: BLE001
                pass
            raise GroqError(f"Groq رجّع خطأ ({exc.code}). {detail}", status=exc.code) from exc
        except urllib.error.URLError as exc:
            raise GroqError(f"مفيش اتصال بـ Groq. {exc.reason}") from exc

        message = ((data.get("choices") or [{}])[0].get("message") or {})
        content = message.get("content")
        text = content.strip() if isinstance(content, str) else ""
        if not text:
            # رد فاضي مش نجاح: لو رجعناه كده الخطوة اللي بعدها هتشتغل على هوا.
            finish = (data.get("choices") or [{}])[0].get("finish_reason") or "مش معروف"
            raise GroqError(f"Groq رجّع نص فاضي (السبب: {finish}).")
        usage = data.get("usage") or {}
        parsed = None
        if schema:
            # نفس تسامح المسار الرئيسي: JSON جوّه ``` أو كلام حواليه.
            candidates = [text]
            start, end = text.find("{"), text.rfind("}")
            if 0 <= start < end:
                candidates.append(text[start:end + 1])
            for candidate in candidates:
                try:
                    value = json.loads(candidate)
                except ValueError:
                    continue
                if isinstance(value, dict):
                    parsed = value
                    break
        return {
            "text": text,
            "json": parsed,
            "in": int(usage.get("prompt_tokens") or max(1, len(system + prompt) // 4)),
            "out": int(usage.get("completion_tokens") or max(1, len(text) // 4)),
            "model": self.model,
        }
