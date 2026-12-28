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
    pass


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
            with urllib.request.urlopen(request, timeout=60) as response:
                data = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", "replace")[:300]
            except Exception:  # noqa: BLE001
                pass
            raise GroqError(f"Groq رجّع خطأ ({exc.code}). {detail}") from exc
        except urllib.error.URLError as exc:
            raise GroqError(f"مفيش اتصال بـ Groq. {exc.reason}") from exc

        text = ((data.get("choices") or [{}])[0].get("message") or {}).get("content", "").strip()
        usage = data.get("usage") or {}
        parsed = None
        if schema:
            try:
                parsed = json.loads(text)
            except ValueError:
                parsed = None
        return {
            "text": text,
            "json": parsed,
            "in": int(usage.get("prompt_tokens") or max(1, len(system + prompt) // 4)),
            "out": int(usage.get("completion_tokens") or max(1, len(text) // 4)),
            "model": self.model,
        }
