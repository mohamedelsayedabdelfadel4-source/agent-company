"""التوظيف التلقائي: الشركة بتكبر لوحدها على المزودين المجانيين.

محمد طلب (٢٨ ديسمبر ٢٠٢٦): «الشركة على طول توظف ايجنت جديد»، على نماذج مجانية،
ومن غير ما يسأل كل مرة. القواعد اللي بتمنع التضخم:

- كرسي واحد في التشغيل (`per_run`)، وبسقف كلي (`max_total`) من settings.json.
- مفيش توظيف لمزود مفتاحه مش موجود، ولا لمزود مش مجاني لو `free_only` شغال.
- لازم فجوة قدرات حقيقية: المرشح لازم يسد قدرة ناقصة فعلًا في قسمه (`fills`).
- الكرسي بيتحفظ في `company/seats_extra.json` بنفس مسار التوظيف اللي في المكتب،
  فبياخد دفتر شغل ومدير قسمه زي أي كرسي تاني، ومصدره `autohire`.

الإعدادات (من تبويب التحكم في المكتب):

    "autohire": {"enabled": true, "per_run": 1, "max_total": 3,
                 "free_only": true, "min_score": 6}
"""
from __future__ import annotations

import json

from . import talent
from .extra import load_extra
from .llm import PROVIDERS, provider_model, providers_state
from .settings import autohire as autohire_settings

SOURCE = "autohire"

# ترتيب الأرخص والأبسط: جيميناي شغال أصلًا، وبعده الفري تير، وأوبن راوتر آخر واحد
# لأنه بيدور على موديلات مفتوحة الوزن (أضعف من موديلات الشركات).
PROVIDER_ORDER = {"inferway": 0, "freemodel": 1, "malibu": 2, "inferaft": 3,
                  "gemini": 4, "groq": 5, "qwen": 6, "openrouter": 7}


def free_providers(cfg, free_only: bool = True) -> list[dict]:
    """المزودين الجاهزين فعلًا (مفتاح موجود)، والمجانيين بس لو مطلوب."""
    ready = []
    for row in providers_state(cfg):
        if row["status"] != "ready":
            continue
        if free_only and not row.get("free_tier"):
            continue
        ready.append(row)
    ready.sort(key=lambda row: (PROVIDER_ORDER.get(row["id"], 9), row["id"]))
    return ready


def model_for(cfg, pid: str) -> str:
    """موديل الكرسي الجديد. أوبن راوتر بيتقفل على المجاني عشان الفاتورة تفضل صفر."""
    if pid == "openrouter":
        return "openrouter/free"
    return provider_model(cfg, pid) or str((PROVIDERS.get(pid) or {}).get("default_model") or "")


def plan(cfg, settings: dict | None, seats: list[dict] | None = None) -> dict:
    """مين هيتوظف في التشغيل ده. قراءة وحساب بس، مفيش كتابة.

    بيرجّع {"enabled", "reason", "hired": [{"candidate", "provider", "model"}]}.
    """
    conf = autohire_settings(settings)
    out = {"enabled": conf["enabled"], "reason": "", "hired": [], "cap": conf["max_total"]}
    if not conf["enabled"]:
        out["reason"] = "التوظيف التلقائي مقفول من الإعدادات."
        return out

    extra = load_extra()
    auto_seats = [s for s in extra["seats"] if str(s.get("source") or "") == SOURCE]
    room = int(conf["max_total"]) - len(auto_seats)
    out["auto_seats"] = len(auto_seats)
    if room <= 0:
        out["reason"] = f"السقف خلص ({len(auto_seats)}/{conf['max_total']})."
        return out

    providers = free_providers(cfg, bool(conf["free_only"]))
    if not providers:
        out["reason"] = ("مفيش مزود مجاني جاهز: كلهم محتاجين مفتاح في الأسرار."
                         if conf["free_only"] else "مفيش مزود جاهز (كلهم محتاجين مفتاح).")
        return out

    ranked = talent.recruit(limit=len(talent.CATALOG), seats=seats)["all_candidates"]
    want = min(int(conf["per_run"]), room)
    taken: set[str] = set()
    for row in ranked:
        if len(out["hired"]) >= want:
            break
        if row["id"] in taken or not row.get("fills"):
            continue
        if int(row.get("score") or 0) < int(conf["min_score"]):
            continue
        pid = providers[len(out["hired"]) % len(providers)]["id"]
        out["hired"].append({"candidate": row, "provider": pid, "model": model_for(cfg, pid)})
        taken.add(row["id"])

    if not out["hired"]:
        out["reason"] = "مفيش فجوة قدرات حقيقية محتاجة كرسي جديد دلوقتي."
    return out


def apply(cfg, settings: dict | None) -> dict:
    """بينفّذ الخطة: بيدخل كل كرسي من نفس مسار التوظيف اللي في المكتب."""
    result = plan(cfg, settings)
    hired: list[dict] = []
    for item in result["hired"]:
        cand = item["candidate"]
        try:
            from hire import hire as hire_seat  # نفس مسار التوظيف اللي في المكتب
        except Exception as exc:  # noqa: BLE001
            result["reason"] = f"مسار التوظيف مش متاح: {exc}"
            break
        env = {
            "NAME": cand["name"],
            "ROLE": cand["role"],
            "DEPT": cand["dept"],
            "DUTY": cand["duty"],
            "SEAT_ID": cand["id"],
            "SOURCE": SOURCE,
            "PLACED_BY": cand.get("reason", ""),
            "PLAYBOOK_JSON": json.dumps(talent.playbook_for(cand["id"]), ensure_ascii=False),
            "PROVIDER": item["provider"],
            "MODEL": item["model"],
        }
        code = hire_seat(env)
        if code == 0:
            hired.append({
                "seat_id": cand["id"], "name": cand["name"], "dept": cand["dept"],
                "provider": item["provider"], "model": item["model"],
                "fills": list(cand.get("fills") or []),
            })
        else:
            result["reason"] = f"التوظيف التلقائي وقف عند «{cand['name']}»."
            break
    result["hired"] = hired
    return result


def summary(result: dict) -> str:
    """سطر واحد للتسليم والسجل: مين اتوظف، وعلى أنهي مزود، وليه."""
    hired = result.get("hired") or []
    if not hired:
        return "التوظيف التلقائي: " + (result.get("reason") or "مفيش توظيف في التشغيل ده.")
    parts = [f"{row['name']} ({row['provider']}/{row['model'] or 'الافتراضي'})" for row in hired]
    return "التوظيف التلقائي: " + "، ".join(parts) + " — بيسد: " + "، ".join(
        fill for row in hired for fill in row["fills"])[:160]
