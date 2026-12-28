"""إعدادات الشركة: تقرا ملف .env وتحوّله لإعدادات جاهزة."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MODEL = "gemini-3.5-flash-lite"


def load_env(path: Path | None = None) -> None:
    """يقرا .env لو موجود. القيم اللي في البيئة الاصلا بتفضل هي اللي تتحسب."""
    path = path or (ROOT / ".env")
    if not path.exists():
        return
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key.startswith("export "):   # سطر منسوخ من الشل بيشتغل برضه
            key = key[len("export "):].strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value


def _flag(name: str, default: str = "0") -> bool:
    return os.environ.get(name, default).strip().lower() in ("1", "true", "yes", "on")


class Config:
    def __init__(self) -> None:
        load_env()
        self.api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        self.model = (os.environ.get("GEMINI_MODEL", "").strip() or DEFAULT_MODEL)
        # سلّم الموديلات: كل وظيفة ليها موديلها، وكلهم من الإعدادات مش من الكود
        cheap = os.environ.get("MODEL_CHEAP", "").strip() or self.model
        self.models = {
            "writer": os.environ.get("MODEL_WRITER", "").strip() or self.model,
            "reviewer": os.environ.get("MODEL_REVIEWER", "").strip() or self.model,
            "orchestrator": os.environ.get("MODEL_ORCHESTRATOR", "").strip() or cheap,
            "updater": os.environ.get("MODEL_UPDATER", "").strip() or cheap,
            "product": os.environ.get("MODEL_REVIEW", "").strip() or cheap,
            "manager": os.environ.get("MODEL_MANAGER", "").strip() or cheap,
            "hr": os.environ.get("MODEL_HR", "").strip() or cheap,
        }
        ladder = [m.strip() for m in os.environ.get("MODEL_LADDER", "").split(",") if m.strip()]
        self.model_ladder = list(dict.fromkeys(ladder)) or list(dict.fromkeys([self.model, cheap]))
        self.groq_api_key = os.environ.get("GROQ_API_KEY", "").strip()
        self.groq_model = os.environ.get("GROQ_MODEL", "").strip() or "llama-3.3-70b-versatile"
        # مزوّدو الموديلات (سجل المزوّدين في llm.py): المفاتيح من الأسرار بس.
        # القيمة الفاضية معناها «محتاج مفتاح»، مش عطل.
        self.provider_keys: dict[str, str] = {}
        # موديل كل مزود: من البيئة، ولوحة التحكم تقدر تغيّره من settings.json
        self.provider_models: dict[str, str] = {
            "gemini": self.model,
            "groq": self.groq_model,
            "openai": os.environ.get("OPENAI_MODEL", "").strip(),
            "anthropic": os.environ.get("ANTHROPIC_MODEL", "").strip(),
            "deepseek": os.environ.get("DEEPSEEK_MODEL", "").strip(),
            "xai": os.environ.get("XAI_MODEL", "").strip(),
            "qwen": os.environ.get("QWEN_MODEL", "").strip(),
            "meta": os.environ.get("META_MODEL", "").strip(),
            "manus": os.environ.get("MANUS_MODEL", "").strip(),
            "openrouter": os.environ.get("OPENROUTER_MODEL", "").strip(),
            "inferway": os.environ.get("INFERWAY_MODEL", "").strip(),
            "freemodel": os.environ.get("FREEMODEL_MODEL", "").strip(),
            "malibu": os.environ.get("MALIBU_MODEL", "").strip(),
            "inferaft": os.environ.get("INFERAFT_MODEL", "").strip(),
        }
        # عنوان المزوّد لو مش ثابت (Qwen بيروح على workspace بتاعك)
        self.provider_bases: dict[str, str] = {
            "qwen": os.environ.get("QWEN_BASE_URL", "").strip(),
        }
        # من غير أي مفتاح خالص = وضع تجربة دايمًا، حتى لو DRY_RUN=0. أي مفتاح
        # مزود (مجاني أو مدفوع) بيخلي الشركة حية: قبل كده مفتاح Inferway لوحده
        # كان بيخليها في وضع التجربة عشان الشرط كان مربوط بجيميناي بس.
        key_envs = ("GEMINI_API_KEY", "GROQ_API_KEY", "INFERWAY_API_KEY",
                    "FREEMODEL_API_KEY", "MALIBU_API_KEY", "INFERAFT_API_KEY",
                    "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "DEEPSEEK_API_KEY",
                    "XAI_API_KEY", "DASHSCOPE_API_KEY", "META_API_KEY",
                    "MANUS_API_KEY", "OPENROUTER_API_KEY")
        self.has_any_key = any(os.environ.get(name, "").strip() for name in key_envs)
        self.dry_run = (not self.has_any_key) or _flag("DRY_RUN")
        self.host = os.environ.get("HOST", "0.0.0.0").strip() or "0.0.0.0"
        try:
            self.port = int(os.environ.get("PORT", "8000"))
        except ValueError:
            self.port = 8000
        try:
            self.step_delay = max(0.0, float(os.environ.get("DRY_STEP_DELAY", "1.1")))
        except ValueError:
            self.step_delay = 1.1
        self.updater_every_run = _flag("UPDATER_EVERY_RUN", "0")  # مش كل تشغيل: بحث الأدوات عند الطلب/المسح بس
        # التوظيف: بيقترح مرة واحدة في اليوم كفاية، وعمره ما بيضيف كرسي لوحده
        self.hr_every_run = _flag("HR_EVERY_RUN", "1")
        # سقف مزوّد الموديل: ١٥ طلب في الدقيقة
        try:
            self.rate_per_min = max(1, int(os.environ.get("RATE_PER_MIN", "15")))
        except ValueError:
            self.rate_per_min = 15
        try:
            self.max_tasks = max(1, min(12, int(os.environ.get("MAX_TASKS", "8"))))
        except ValueError:
            self.max_tasks = 8
        try:
            self.max_output_tokens = max(1, int(os.environ.get("MAX_OUTPUT_TOKENS", "1200")))
        except ValueError:
            self.max_output_tokens = 1200
        try:
            self.review_token_cap = max(1, int(os.environ.get("REVIEW_TOKEN_CAP", "1500")))
        except ValueError:
            self.review_token_cap = 1500
        # سقوف الكوتة: صفر معناها مفتوح. لوحة التحكم هي اللي بتحطها في settings.json
        self.per_day_cap = 0
        self.per_agent_cap = 0
        # عدد المرشحين لكل مهمة: ٣ افتراضيًا، وبيتقرا من settings.json
        try:
            self.candidates = max(1, min(4, int(os.environ.get("CANDIDATES", "1"))))
        except ValueError:
            self.candidates = 1

    def model_for(self, agent_key: str) -> str:
        return self.models.get(agent_key) or self.model

    @property
    def mode(self) -> str:
        return "dry" if self.dry_run else "live"
