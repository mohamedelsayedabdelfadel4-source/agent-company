#!/usr/bin/env python3
"""بوابة سجل المزوّدين: بتتأكد إن سجل company/llm.py سليم ومتوصّل فعلًا.

الفحوصات:
  ١) كل مزود في السجل كامل: اسم، طريقة نداء، عنوان، اسم متغير المفتاح، موديلاته.
  ٢) company/providers.json مطابق للسجل (ملف الصفحة ما ينفعش يبقى قديم).
  ٣) الكرسي اللي مفتاحه مش موجود حالته needs_key، مش استثناء بيسقط التشغيل.
  ٤) كرسي مربوط بمزود مالوش API عام (Wabi/Cue) مرفوض من أول لحظة.
  ٥) كل كرسي في company/seats_extra.json مزوّده موجود في السجل.
  ٦) وضع التجربة (من غير مفاتيح) بيمشي عادي للكرسي المربوط بمزود.

بيشتغل من غير شبكة ومن غير مفاتيح: python3 tests/check_providers.py
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from company.llm import (  # noqa: E402
    PROVIDERS, NeedsKey, LLM, catalog, providers_state, seat_binding,
)

KINDS = {"gemini", "openai", "anthropic", "manus", "browser"}
ROUTES = {"api", "api_task", "aggregator", "browser"}
PROVIDERS_JSON = BASE / "company" / "providers.json"
EXTRA = BASE / "company" / "seats_extra.json"

problems: list[str] = []


def check(ok: bool, message: str) -> None:
    if not ok:
        problems.append(message)


class FakeCfg:
    """إعدادات وهمية للاختبار: مفاتيح ناقصة أو موجودة، ومن غير شبكة."""

    def __init__(self, keys: dict[str, str] | None = None, dry_run: bool = False) -> None:
        self.provider_keys = dict(keys or {})
        self.provider_models = {}
        self.provider_bases = {}
        self.dry_run = dry_run
        self.api_key = self.provider_keys.get("gemini", "")
        self.model = "gemini-helium"
        self.models = {}
        self.model_ladder = ["gemini-helium"]
        self.max_output_tokens = 500
        self.per_day_cap = 0
        self.per_agent_cap = 0
        self.candidates = 3
        self.step_delay = 0
        self.groq_api_key = ""
        self.groq_model = ""

    def model_for(self, agent_key: str) -> str:
        return self.model


def check_registry() -> None:
    for pid, spec in PROVIDERS.items():
        check(spec.get("id") == pid, f"{pid}: الـid جوّه السجل مش مطابق للمفتاح")
        check(bool(spec.get("name")), f"{pid}: مفيش اسم")
        check(bool(spec.get("name_ar")), f"{pid}: مفيش اسم عربي")
        check(spec.get("kind") in KINDS, f"{pid}: طريقة نداء مش معروفة ({spec.get('kind')})")
        check(spec.get("route") in ROUTES, f"{pid}: مسار مش معروف ({spec.get('route')})")
        if spec.get("works"):
            check(bool(spec.get("key_env")), f"{pid}: شغال بس مفيش اسم متغير مفتاح")
            check(bool(spec.get("key_url")), f"{pid}: شغال بس مفيش لينك جلب المفتاح")
            check(bool(spec.get("base_url")), f"{pid}: شغال بس مفيش عنوان")
            if spec.get("kind") != "manus":   # Manus مهام، مش موديل محادثة
                models = list(spec.get("models") or [])
                check(bool(models), f"{pid}: شغال بس مفيش موديلات")
                if models:
                    check(spec.get("default_model") in models,
                          f"{pid}: الموديل الافتراضي مش في لستة الموديلات")
        else:
            check(spec.get("kind") == "browser",
                  f"{pid}: متسجل إنه مش شغال بس مش من نوع browser")


def check_catalog_file() -> None:
    try:
        on_disk = json.loads(PROVIDERS_JSON.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        problems.append("company/providers.json مش موجود أو بايظ")
        return
    expected = catalog()
    check(on_disk.get("providers") == expected.get("providers"),
          "company/providers.json مش مطابق للسجل: شغّل python3 -c "
          "\"from company.llm import catalog;import json;"
          "json.dump(catalog(),open('company/providers.json','w'),ensure_ascii=False,indent=2)\"")


def check_bindings() -> None:
    empty = FakeCfg()
    # ١) كرسي من غير مزود = جيميناي، ومن غير مفتاح = محتاج مفتاح
    plain = seat_binding(empty, {"id": "writer"})
    check(plain["provider"] == "gemini", "الكرسي الافتراضي مش بيرجع لجيميناي")
    check(plain["status"] == "needs_key", "من غير مفتاح جيميناي لازم تبقى needs_key")

    # ٢) كرسي مربوط بـ OpenAI ومن غير مفتاح
    openai_seat = {"id": "cto", "provider": "openai", "model": "gpt-6-luna"}
    bound = seat_binding(empty, openai_seat)
    check(bound["status"] == "needs_key", "كرسي OpenAI من غير مفتاح لازم يبقى needs_key")
    check(bound["model"] == "gpt-6-luna", "موديل الكرسي مش بيتقرا صح")

    # ٣) نفس الكرسي بمفتاح = جاهز
    ready_cfg = FakeCfg({"openai": "sk-test"})
    ready = seat_binding(ready_cfg, openai_seat)
    check(ready["status"] == "ready", "كرسي OpenAI بمفتاح لازم يبقى ready")

    # ٤) مزود مش معروف
    unknown = seat_binding(empty, {"id": "x", "provider": "skynet"})
    check(unknown["status"] == "unknown", "مزود مش معروف لازم يترفض")

    # ٥) مزود مالوش API عام
    for pid in ("wabi", "cue"):
        blocked = seat_binding(empty, {"id": "x", "provider": pid})
        check(blocked["status"] == "no_api", f"{pid} لازم يبقى no_api")

    # ٦) Qwen من غير عنوان = محتاج إعداد (مش محاولة نداء بعنوان ناقص)
    qwen = seat_binding(FakeCfg({"qwen": "sk-test"}), {"id": "x", "provider": "qwen"})
    check(qwen["status"] == "needs_key", "Qwen من غير QWEN_BASE_URL لازم يبقى needs_key")

    # ٧) النداء فعلًا بيرفع NeedsKey بدل ما يسقط التشغيل
    llm = LLM(FakeCfg())
    try:
        llm.complete("writer", "sys", "prompt", seat=openai_seat)
    except NeedsKey as exc:
        check(exc.provider == "openai", "NeedsKey رجع مزود غلط")
    else:
        problems.append("كرسي محتاج مفتاح نادى الموديل بدل ما يرفع NeedsKey")

    # ٨) وضع التجربة بيمشي عادي للكرسي المربوط بمزود (من غير شبكة)
    dry = LLM(FakeCfg(dry_run=True))
    out = dry.complete("writer", "sys", "prompt", dry_fn=lambda: "نص", seat=openai_seat)
    check(out["mode"] == "dry", "وضع التجربة مش بيرجع dry للكرسي المربوط بمزود")

    # ٩) الحالة اللي بتوصل للصفحة مفيهاش أي مفتاح
    state = providers_state(ready_cfg)
    check(all("sk-test" not in json.dumps(item) for item in state),
          "حالة المزوّدين فيها مفتاح! لازم بوليانات بس")


def check_autohire() -> None:
    """التوظيف التلقائي: بسقف، على مزود جاهز، ولفجوة حقيقية بس."""
    from company import autohire

    # ١) من غير أي مفتاح: مفيش توظيف
    plan = autohire.plan(FakeCfg(), {})
    check(plan["hired"] == [], "من غير أي مفتاح مفيش توظيف تلقائي")

    # ٢) جيميناي جاهز: كرسي واحد بالكتير، على جيميناي، ولفجوة حقيقية
    plan = autohire.plan(FakeCfg({"gemini": "k"}),
                         {"autohire": {"per_run": 1, "max_total": 3}})
    check(len(plan["hired"]) <= 1, "per_run=1 لازم يحدد كرسي واحد بالكتير")
    for row in plan["hired"]:
        check(row["provider"] == "gemini", "الكرسي التلقائي لازم يكون على جيميناي")
        check(bool(row["candidate"].get("fills")), "الكرسي التلقائي لازم يسد فجوة حقيقية")

    # ٣) مقفول من الإعدادات
    plan = autohire.plan(FakeCfg({"gemini": "k"}), {"autohire": {"enabled": False}})
    check(plan["hired"] == [], "التوظيف التلقائي المقفول مابيوظفش")

    # ٤) السقف الكلي صفر
    plan = autohire.plan(FakeCfg({"gemini": "k"}), {"autohire": {"max_total": 0}})
    check(plan["hired"] == [], "max_total=0 مابيوظفش")

    # ٥) مزود مدفوع بس، والشركة مطلوب منها المجاني
    plan = autohire.plan(FakeCfg({"openai": "k"}), {})
    check(plan["hired"] == [], "مزود مدفوع بس مع free_only مابيوظفش")

    # ٦) أوبن راوتر: لازم يختار موديل مجاني عشان الفاتورة تفضل صفر
    plan = autohire.plan(FakeCfg({"openrouter": "k"}), {})
    for row in plan["hired"]:
        check(row["model"] == "openrouter/free", "أوبن راوتر لازم يختار موديل مجاني")


def check_extra_seats() -> None:
    try:
        data = json.loads(EXTRA.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    for seat in data.get("seats") or []:
        if not isinstance(seat, dict):
            continue
        pid = str(seat.get("provider") or "").strip().lower()
        if not pid:
            continue
        spec = PROVIDERS.get(pid)
        check(spec is not None, f"كرسي {seat.get('id')}: مزود مش معروف ({pid})")
        if spec:
            check(bool(spec.get("works")),
                  f"كرسي {seat.get('id')}: مربوط بمزود مالوش API عام ({pid})")


def main() -> int:
    check_registry()
    check_catalog_file()
    check_bindings()
    check_autohire()
    check_extra_seats()
    if problems:
        print("بوابة المزوّدين: " + str(len(problems)) + " مشكلة")
        for item in problems:
            print(" - " + item)
        return 1
    print(f"بوابة المزوّدين: {len(PROVIDERS)} مزود، السجل والملف والحالات سليمين")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
