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
from company.llm import (LLM, PROVIDERS, LLMError, NeedsKey, provider_model,  # noqa: E402
                         seat_binding)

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

    # نداء مباشر للمزوّد، بيتخطى بوابة «المزوّد واقع» في السجل. من غير كده أي
    # مزوّد متعلّم عليه إنه واقع من نداء قديم بيرجع السبب القديم من غير ما
    # يتبعتله طلب أصلًا، والتشخيص يبقى دائري. الاختبار لازم يطبع رد المزوّد نفسه.
    direct_binding = {"provider": pid, "model": provider_model(cfg, pid), "status": "ready"}
    try:
        direct = llm._via_provider(direct_binding, "انت كاتب قصير.", PROMPT, None, 0.2, 1024)
        print(f"نداء مباشر: ok — {direct.get('model')} "
              f"توكنز {direct.get('in')}/{direct.get('out')}")
        print(f"رد المزوّد: {(direct.get('text') or '')[:200]}")
        direct_ok = True
    except Exception as exc:  # noqa: BLE001 - بنطبع الخطأ الحرفي عمدًا
        direct_ok = False
        print(f"نداء مباشر: فشل — {type(exc).__name__}: {str(exc)[:700]}")
    if direct_ok:
        # المزوّد رد بنفسه: ده الحكم. مسار السلّم تحت مالوش لازمة هنا، وهو اللي
        # كان بيرجع «المزوّد واقع» من السجل ويلخبط النتيجة.
        print("نتيجة: ok — المزوّد رد على نداء حقيقي.")
        return 0

    try:
        # ١٠٢٤ على الأقل: موديلات التفكير بتصرف التوكنز في التفكير الأول،
        # وسقف صغير زي ١٢٠ كان بيرجع رد فاضي ويبان كأن المزود واقع.
        out = llm.complete("writer", "انت كاتب قصير.", PROMPT, temperature=0.2,
                           max_output_tokens=1024, seat=seat)
    except NeedsKey as exc:
        print(f"نتيجة: needs_key — {exc}")
        return 0
    except LLMError as exc:
        print(f"نتيجة: فشل — {exc}")
        return 1
    if out.get("fallback_from"):
        # السلّم كمّل بمزود تاني: ده نجاح للشركة، بس فشل لاختبار المزود ده.
        print(f"نتيجة: فشل — {pid} وقع ({out.get('fallback_reason', '')}) "
              f"والرد جه من {out.get('provider') or out.get('model')}.")
        return 1
    text = (out.get("text") or "").strip().replace("\n", " ")
    print(f"الموديل اللي رد: {out.get('model')}")
    print(f"توكنز: {out.get('in')} داخل / {out.get('out')} خارج")
    print(f"الرد: {text[:200]}")
    if not text:
        print("نتيجة: فشل — المزود رد فاضي.")
        return 1

    # المسار الكامل: نفس اللي بيحصل لما كرسي موظف ياخد شغل (شخصية + JSON + نص).
    from company import agents  # noqa: E402

    full_seat = {"id": "smoke", "name": "كرسي اختبار", "role": "كاتب", "dept": "marketing",
                 "kind": "agent", "provider": pid, "model": binding["model"]}
    try:
        made = agents.specialist(llm, full_seat, "اكتب سطر واحد عن الشركة.",
                                 "اختبار مسار الكرسي المربوط بمزود", 1)
    except Exception as exc:  # noqa: BLE001
        print(f"مسار الكرسي: فشل — {exc}")
        return 1
    usage = made.get("usage") or {}
    if usage.get("fallback_from"):
        print(f"مسار الكرسي: {pid} وقع والرد جه من {usage.get('provider') or usage.get('model')}.")
        print("نتيجة: فشل — الكرسي مانفّذش على مزوّده.")
        return 1
    body = ((made.get("data") or {}).get("text") or "").strip().replace("\n", " ")
    print(f"مسار الكرسي: {made.get('summary', '')}")
    print(f"نص الكرسي: {body[:150]}")
    if not body:
        print("نتيجة: فشل — مسار الكرسي رجع فاضي.")
        return 1
    print("نتيجة: ok — الكرسي المربوط بالمزود نفّذ طلب حقيقي.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
