"""إعدادات لوحة التحكم: settings.json اللي بيتكتب من اللوحة (جوجل) أو من الإيد.

أي قيمة ناقصة بترجع للافتراضي، عشان الملف لو اتكتب ناقص الشركة متقفش.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SETTINGS_PATH = ROOT / "settings.json"

DEFAULT_CANDIDATES = 1  # خطة تقليل التوكن ٢٨/١٢: مرشح واحد، والجودة على التسليم الأخير

# التوظيف التلقائي: الشركة بتكبر لوحدها على المزودين المجانيين، بس بسقف.
# كل الأرقام دي بتتغير من تبويب التحكم في المكتب (settings.json).
DEFAULT_AUTOHIRE = {"enabled": True, "per_run": 1, "max_total": 3,
                    "free_only": True, "min_score": 6}
MAX_AUTOHIRE_PER_RUN = 3
MAX_AUTOHIRE_TOTAL = 25
MAX_CANDIDATES = 4
DEFAULT_CAPS = {"per_request": 800, "per_day": 20000, "per_agent": 2000}


def load(path: Path | None = None) -> dict:
    path = path or SETTINGS_PATH
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def caps(data: dict | None) -> dict:
    raw = (data or {}).get("caps")
    if not isinstance(raw, dict):
        # مفيش قسم حدود أصلًا: الافتراضي المحافظ، مش «مفتوح». قبل كده
        # DEFAULT_CAPS كان معرّف ومش بيستخدم، وغياب القسم كان معناه بلا سقف.
        return dict(DEFAULT_CAPS)
    out: dict[str, int] = {}
    for key in ("per_request", "per_day", "per_agent"):
        try:
            value = int(raw.get(key) or 0)
        except (TypeError, ValueError):
            value = 0
        out[key] = value if value > 0 else 0
    return out


def candidates(data: dict | None) -> int:
    """عدد المرشحين لكل مهمة: ٣ افتراضيًا، وينفع محمد ينزّلها لـ ٢ أو ١ من اللوحة."""
    try:
        value = int((data or {}).get("candidates") or DEFAULT_CANDIDATES)
    except (TypeError, ValueError):
        value = DEFAULT_CANDIDATES
    return max(1, min(MAX_CANDIDATES, value))


def autohire(data: dict | None) -> dict:
    """إعدادات التوظيف التلقائي: الافتراضي محافظ، والملف بيعدّله."""
    raw = (data or {}).get("autohire")
    raw = raw if isinstance(raw, dict) else {}

    def as_int(key: str, low: int, high: int) -> int:
        try:
            value = int(raw.get(key, DEFAULT_AUTOHIRE[key]))
        except (TypeError, ValueError):
            value = DEFAULT_AUTOHIRE[key]
        return max(low, min(high, value))

    enabled = raw.get("enabled", DEFAULT_AUTOHIRE["enabled"])
    free_only = raw.get("free_only", DEFAULT_AUTOHIRE["free_only"])
    return {
        "enabled": enabled if isinstance(enabled, bool) else DEFAULT_AUTOHIRE["enabled"],
        "per_run": as_int("per_run", 1, MAX_AUTOHIRE_PER_RUN),
        "max_total": as_int("max_total", 0, MAX_AUTOHIRE_TOTAL),
        "free_only": free_only if isinstance(free_only, bool) else DEFAULT_AUTOHIRE["free_only"],
        "min_score": as_int("min_score", 0, 100),
    }


def apply(cfg, data: dict | None) -> None:
    """الموديل والحدود وعدد المرشحين بيتطبقوا على الإعدادات قبل أي شغل."""
    data = data or {}
    model = str(data.get("model") or "").strip()
    if model and model != "local":
        cfg.model = model
        for key in list(cfg.models):
            cfg.models[key] = model
        models_map = getattr(cfg, "provider_models", None)
        if isinstance(models_map, dict):
            models_map["gemini"] = model
    # سلّم موديلات جيميناي من اللوحة: قبل كده settings.json كان فيه
    # model_ladder ومحدش بيطبقه غير publish.py، فالتشغيل المحلي كان بيجاهله.
    ladder = data.get("model_ladder")
    if isinstance(ladder, list):
        clean = list(dict.fromkeys(str(m).strip() for m in ladder if str(m).strip()))
        if clean:
            cfg.model_ladder = clean
    limits = caps(data)
    if limits["per_request"]:
        cfg.max_output_tokens = min(cfg.max_output_tokens, limits["per_request"])
    cfg.per_day_cap = limits["per_day"]
    cfg.per_agent_cap = limits["per_agent"]
    cfg.candidates = candidates(data)
    # موديل كل مزود: اللوحة تقدر تغيّره من غير كود (providers.<id>.model)
    providers = data.get("providers")
    if isinstance(providers, dict):
        models = getattr(cfg, "provider_models", None)
        if not isinstance(models, dict):
            models = {}
            cfg.provider_models = models
        for pid, spec in providers.items():
            if isinstance(spec, dict):
                model = str(spec.get("model") or "").strip()
                if model:
                    models[str(pid).strip().lower()] = model
    if data.get("dry_run") is True:
        cfg.dry_run = True
