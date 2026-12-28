#!/usr/bin/env python3
"""نداء حقيقي لمزود واحد، للتأكد إن الكرسي المربوط بيه بينفّذ فعلًا.

بيشتغل من ووركفلو providers.yml (يدوي) أو محليًا:

    PROVIDER=gemini python3 tests/smoke_provider.py

- مفتاح ناقص = بيطبع needs_key وبيرجع 0 (مش عطل: الكرسي واقف والتشغيل بيكمل).
- مفتاح موجود = بيبعت طلب صغير حقيقي وبيطبع الموديل وأول سطر من الرد.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from company.config import Config  # noqa: E402
from company.llm import LLM, PROVIDERS, NeedsKey, seat_binding  # noqa: E402

PROMPT = "اكتب سطر واحد بالعربي المصري يقول إن شركة الوكلاء شغالة."


def main() -> int:
    pid = (os.environ.get("PROVIDER") or "gemini").strip().lower()
    if pid not in PROVIDERS:
        print(f"مزود مش معروف: {pid}. المتاح: {', '.join(PROVIDERS)}")
        return 2

    cfg = Config()
    cfg.dry_run = False
    seat = {"id": "smoke", "name": "كرسي اختبار", "provider": pid}
    binding = seat_binding(cfg, seat)
    print(f"المزود: {pid} ({PROVIDERS[pid]['name']})")
    print(f"الموديل: {binding['model'] or '—'}")
    print(f"الحالة: {binding['status']} {binding['reason']}")

    if binding["status"] != "ready":
        print("نتيجة: needs_key — الكرسي واقف، والتشغيل مش هيسقط.")
        return 0

    llm = LLM(cfg)
    try:
        out = llm.complete("writer", "انت كاتب قصير.", PROMPT, temperature=0.2,
                           max_output_tokens=120, seat=seat)
    except NeedsKey as exc:
        print(f"نتيجة: needs_key — {exc}")
        return 0
    text = (out.get("text") or "").strip().replace("\n", " ")
    print(f"الموديل اللي رد: {out.get('model')}")
    print(f"توكنز: {out.get('in')} داخل / {out.get('out')} خارج")
    print(f"الرد: {text[:200]}")
    if not text:
        print("نتيجة: فشل — المزود رد فاضي.")
        return 1
    print("نتيجة: ok — الكرسي المربوط بالمزود نفّذ طلب حقيقي.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
