"""إعدادات لوحة التحكم: settings.json اللي بيتكتب من اللوحة (جوجل) أو من الإيد.

أي قيمة ناقصة بترجع للافتراضي، عشان الملف لو اتكتب ناقص الشركة متقفش.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SETTINGS_PATH = ROOT / "settings.json"

DEFAULT_CANDIDATES = 3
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
    out: dict[str, int] = {}
    for key in ("per_request", "per_day", "per_agent"):
        try:
            value = int((raw or {}).get(key) or 0)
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


def apply(cfg, data: dict | None) -> None:
    """الموديل والحدود وعدد المرشحين بيتطبقوا على الإعدادات قبل أي شغل."""
    data = data or {}
    model = str(data.get("model") or "").strip()
    if model and model != "local":
        cfg.model = model
        for key in list(cfg.models):
            cfg.models[key] = model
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
