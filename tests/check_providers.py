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

import io
import json
import os
os.environ.setdefault("COMPANY_IGNORE_PROVIDER_HEALTH", "1")  # الفحص المحاكى ما يتأثرش بصحة الإنتاج
import sys
import urllib.error
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from company import llm as llm_mod  # noqa: E402
from company.llm import (  # noqa: E402
    FREE_LADDER, PROVIDERS, NeedsKey, LLM, catalog, providers_state, seat_binding,
)

# الاختبار أوفلاين تمامًا: مفاتيح البيئة الحقيقية (أسرار CI مثلًا) لازم تتشال
# قبل أي فحص، وإلا «من غير مفتاح» هتبقى كدبة والنتائج هتتغير حسب المكان.
for _spec in PROVIDERS.values():
    for _env in (_spec.get("key_env"), _spec.get("model_env"), _spec.get("base_env")):
        if _env:
            os.environ.pop(_env, None)
os.environ.pop("QWEN_WORKSPACE_ID", None)
os.environ["GEMINI_MIN_INTERVAL"] = "0"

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


# ---------------------------------------------------------------- ردود وهمية
class _FakeResponse:
    def __init__(self, body: bytes) -> None:
        self._body = body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self) -> bytes:
        return self._body


def _chat_body(text: str, reasoning: str = "", finish: str = "stop") -> dict:
    message = {"content": text}
    if reasoning:
        message["reasoning_content"] = reasoning
    return {"choices": [{"message": message, "finish_reason": finish}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 20}}


def _run_mocked(script: dict, fn):
    """بيشغّل fn وurlopen متبدل بردود وهمية حسب اسم المضيف في العنوان.

    script: {جزء من العنوان: [("ok", dict) أو ("http", كود, نص), ...]}
    بيرجع (نتيجة fn، قايمة النداءات [(العنوان، الـpayload، الهيدرز)]).
    """
    calls: list = []
    queues = {host: list(outcomes) for host, outcomes in script.items()}

    def fake_urlopen(request, timeout=None):
        url = request.full_url
        payload = json.loads(request.data.decode("utf-8")) if request.data else {}
        calls.append((url, payload, dict(request.headers)))
        for host, queue in queues.items():
            if host in url:
                if not queue:
                    raise AssertionError(f"نداء زيادة غير متوقع: {url}")
                outcome = queue.pop(0)
                if outcome[0] == "http":
                    raise urllib.error.HTTPError(
                        url, outcome[1], "error", {},
                        io.BytesIO(outcome[2].encode("utf-8")))
                return _FakeResponse(json.dumps(outcome[1]).encode("utf-8"))
        raise AssertionError(f"نداء لعنوان مش في السيناريو: {url}")

    original = urllib.request.urlopen
    urllib.request.urlopen = fake_urlopen
    try:
        return fn(), calls
    finally:
        urllib.request.urlopen = original


def check_free_ladder() -> None:
    """المجانيين الأربعة: عناوين ومفاتيح وموديلات زي ما اتحقق منها فعلًا."""
    expected = {
        "inferway": ("https://api.inferway.ai/v1", "INFERWAY_API_KEY",
                     "qwen/qwen4-35b-a3b-uncensored"),
        "freemodel": ("https://freemodel.in/v1", "FREEMODEL_API_KEY", "claude-haiku-5.5"),
        "malibu": ("https://api.malibu.tech/v1", "MALIBU_API_KEY", "glm-5.3-flash-free"),
        "inferaft": ("https://inferaft.com/v1", "INFERAFT_API_KEY", "deepseek-v4.1-flash"),
    }
    check(FREE_LADDER == ("inferway", "freemodel", "malibu", "inferaft"),
          "ترتيب سلّم المجانيين اتغير")
    for pid, (base, key_env, model) in expected.items():
        spec = PROVIDERS.get(pid) or {}
        check(spec.get("base_url") == base, f"{pid}: العنوان غلط ({spec.get('base_url')})")
        check(spec.get("key_env") == key_env, f"{pid}: اسم متغير المفتاح غلط")
        check(spec.get("default_model") == model, f"{pid}: الموديل الافتراضي غلط")
        check(spec.get("kind") == "openai", f"{pid}: لازم يبقى متوافق مع OpenAI")
        check(bool(spec.get("free_tier")), f"{pid}: لازم يبقى free_tier")
        check(bool(spec.get("reasoning")), f"{pid}: لازم يتعلم reasoning عشان حد التوكنز")
    check(PROVIDERS["malibu"]["models"] == ["glm-5.3-flash-free"],
          "Malibu: الموديل الـuncensored بيرجع 402 على المجاني، ماينفعش يبقى في القايمة")
    check(PROVIDERS["freemodel"]["models"] == [
        "claude-haiku-5.5", "gpt-6-luna", "gpt-6.2-astra", "grok-4.7",
        "glm-5.3-flash", "deepseek-v4.1-flash-1017"], "FreeModel: قايمة الموديلات اتغيرت")

    # كرسي افتراضي بمفتاح مجاني بس = جاهز على أول مزود في السلّم
    bound = seat_binding(FakeCfg({"inferway": "k"}), {"id": "writer"})
    check(bound["status"] == "ready" and bound["provider"] == "inferway",
          "كرسي افتراضي بمفتاح Inferway بس لازم يبقى ready على Inferway")
    # كرسي مربوط بجيميناي صراحة ومفيش مفتاحه = needs_key حتى لو فيه مجاني
    bound = seat_binding(FakeCfg({"inferway": "k"}), {"id": "x", "provider": "gemini"})
    check(bound["status"] == "needs_key",
          "كرسي جيميناي الصريح من غير مفتاحه لازم يبقى needs_key")


def check_mocked_fallback() -> None:
    """سلّم المجانيين بردود وهمية: نجاح، رد فاضي مع تفكير، 429، 402، 401."""
    all_keys = {pid: "k" for pid in FREE_LADDER}

    # ١) Inferway بيرد على طول، وحد التوكنز بيترفع لـ١٠٢٤ رغم طلب ١٢٠
    llm = LLM(FakeCfg(all_keys))
    out, calls = _run_mocked(
        {"api.inferway.ai": [("ok", _chat_body("الشركة شغالة."))]},
        lambda: llm.complete("writer", "sys", "prompt", max_output_tokens=120))
    check(out["provider"] == "inferway" and out["text"] == "الشركة شغالة.",
          "النداء الافتراضي لازم يروح Inferway الأول")
    check(calls[0][1].get("max_tokens", 0) >= 1024,
          "موديل التفكير لازم ياخد max_tokens على الأقل ١٠٢٤")
    check(calls[0][2].get("Authorization") == "Bearer k",
          "المفتاح لازم يتبعت Authorization: Bearer")
    check(calls[0][0] == "https://api.inferway.ai/v1/chat/completions",
          "عنوان Inferway غلط")

    # ٢) رد فاضي والتفكير أكل السقف: إعادة مرة بسقف أكبر، وبعدها السلّم بيكمّل
    llm = LLM(FakeCfg(all_keys))
    out, calls = _run_mocked(
        {"api.inferway.ai": [("ok", _chat_body("", reasoning="بيفكر", finish="length")),
                             ("ok", _chat_body("", reasoning="لسه بيفكر", finish="length"))],
         "freemodel.in": [("ok", _chat_body("رد فري موديل."))]},
        lambda: llm.complete("writer", "sys", "prompt", max_output_tokens=120))
    check(out["provider"] == "freemodel", "الرد الفاضي لازم يعدّي للي بعده في السلّم")
    check(out.get("fallback_from") == "inferway", "النتيجة لازم تقول جاية من احتياط مين")
    inferway_calls = [c for c in calls if "inferway" in c[0]]
    check(len(inferway_calls) == 2
          and inferway_calls[1][1]["max_tokens"] > inferway_calls[0][1]["max_tokens"],
          "الرد الفاضي مع تفكير لازم يتعاد مرة بسقف توكنز أكبر")

    # ٣) 429 ثم 402 ثم 401: السلّم بيعدّيهم كلهم ويوصل Inferaft بالترتيب
    llm = LLM(FakeCfg(all_keys))
    out, calls = _run_mocked(
        {"api.inferway.ai": [("http", 429, "rate limit")],
         "freemodel.in": [("http", 402, "balance exhausted")],
         "api.malibu.tech": [("http", 401, "bad key")],
         "inferaft.com": [("ok", _chat_body("رد إنفرافت."))]},
        lambda: llm.complete("writer", "sys", "prompt"))
    check(out["provider"] == "inferaft", "429 و402 و401 لازم يعدّوا في السلّم بالترتيب")
    hosts = [c[0].split("/")[2] for c in calls]
    check(hosts == ["api.inferway.ai", "freemodel.in", "api.malibu.tech", "inferaft.com"],
          f"ترتيب نداءات السلّم غلط: {hosts}")

    # ٤) الأربعة واقعين: جيميناي بيكمّل، والنتيجة بتقول إنها احتياط
    llm = LLM(FakeCfg({**all_keys, "gemini": "k"}))
    gemini_body = {"candidates": [{"content": {"parts": [{"text": "رد جيميناي."}]},
                                   "finishReason": "STOP"}],
                   "usageMetadata": {"promptTokenCount": 5, "candidatesTokenCount": 5}}
    out, _calls = _run_mocked(
        {"api.inferway.ai": [("http", 429, "daily limit reached")],
         "freemodel.in": [("http", 402, "balance exhausted")],
         "api.malibu.tech": [("http", 429, "busy")],
         "inferaft.com": [("http", 403, "network cap")],
         "generativelanguage.googleapis.com": [("ok", gemini_body)]},
        lambda: llm.complete("writer", "sys", "prompt"))
    check(out["provider"] == "gemini" and out["text"] == "رد جيميناي.",
          "لو المجانيين كلهم وقعوا جيميناي لازم يكمّل")
    check(bool(out.get("fallback_from")), "رد جيميناي الاحتياطي لازم يتعلم fallback_from")

    # ٥) JSON جوّه ``` من مزود مجاني بيتقرا صح
    llm = LLM(FakeCfg({"freemodel": "k"}))
    out, calls = _run_mocked(
        {"freemodel.in": [("ok", _chat_body('```json\n{"title": "تمام"}\n```'))]},
        lambda: llm.complete("writer", "sys", "prompt", schema={"type": "object"}))
    check(out["json"] == {"title": "تمام"}, "JSON المزوّد المجاني لازم يتقرا")
    check(calls[0][1].get("response_format") == {"type": "json_object"},
          "طلب الـJSON لازم يتبعت response_format")


def check_config_dry() -> None:
    """مفتاح مجاني لوحده بيخلي الشركة حية، ومن غير أي مفتاح وضع تجربة."""
    from company.config import Config

    key_envs = [spec["key_env"] for spec in PROVIDERS.values() if spec.get("key_env")]
    saved = {name: os.environ.get(name) for name in key_envs + ["DRY_RUN"]}
    try:
        for name in key_envs:
            os.environ[name] = ""
        os.environ["DRY_RUN"] = "0"
        os.environ["INFERWAY_API_KEY"] = "k"
        check(Config().dry_run is False,
              "مفتاح Inferway لوحده لازم يخلي الشركة حية مش وضع تجربة")
        os.environ["INFERWAY_API_KEY"] = ""
        check(Config().dry_run is True, "من غير أي مفتاح لازم وضع تجربة")
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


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
    check_free_ladder()
    check_mocked_fallback()
    check_config_dry()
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

# Anthropic 400 credit balance = مزود واقف بالرصيد، السلّم يعدّيه
try:
    llm._raise_for_status(400, '{"error":{"message":"Your credit balance is too low"}}', "anthropic")
    raise AssertionError("credit 400 must raise ProviderUnavailable")
except llm.ProviderUnavailable as exc:
    assert exc.provider == "anthropic" and exc.status == 400
print("credit-400 fallback ok")
