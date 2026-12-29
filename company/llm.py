"""الاتصال بالموديل: Gemini بمخرجات منظمة، سلّم موديلات، وإعادة محاولة بتقرا الخطأ.

قواعد مهمة:
- مفيش أي مكتبة زيادة. الـJSON schema بيتبعت للـAPI زي ما هو.
- 429 بيتفرّق بين "استنى ثواني" و"السقف اليومي خلص": التاني بيوقف الشغل لليوم،
  ومش بيعيد المحاولة في لوب (الطلب الفاشل بياخد من الكوتة برضه).
- Groq موجود كدلو تاني بس مش شغال غير لما يبقى فيه مفتاح.
- المزوّدين المجانيين الأربعة (Inferway، FreeModel، Malibu، Inferaft) هم
  السلّم الافتراضي قبل جيميناي: أي واحد يقع (402 رصيد خلص، 401/403 مفتاح
  مرفوض، 429 زحمة/سقف، رد فاضي) اللي بعده بيكمّل، وجيميناي وGroq آخر احتياط.
- موديلات التفكير (reasoning) بتصرف توكنز في التفكير قبل الرد، فليها حد أدنى
  لعدد التوكنز، ولو الرد رجع فاضي والتفكير موجود بنعيد مرة واحدة بسقف أكبر.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from .groq import GroqAdapter, GroqError

# ---------------------------------------------------------------- سجل المزوّدين
#
# كل مزود ليه طريقة نداء واحدة من أربعة:
#   gemini     — generateContent (المسار القديم، شغال)
#   openai     — POST {base}/chat/completions: OpenAI، DeepSeek، Grok، Qwen،
#                Meta (Muse)، OpenRouter، Groq. كلهم نفس الشكل.
#   anthropic  — POST {base}/messages
#   manus      — API مهام غير متزامن: task.create وبعدها polling على task.detail
#   browser    — مفيش API عام: متصفح بس. مسار أخير، بطيء وبيتكسر، ومش موظف حقيقي.
#
# المفتاح دايمًا من متغير بيئة (سرّ في جيت هب)، وعمره ما بيتحفظ في الريبو.
# مفتاح ناقص = الكرسي «محتاج مفتاح»: مابيشتغلش ومابيسقطش التشغيل.
#
# المصادر والأسعار والفري تير: docs/model-providers.md

PROVIDERS: dict[str, dict] = {
    "gemini": {
        "id": "gemini", "name": "Gemini", "name_ar": "جيميناي",
        "kind": "gemini", "route": "api",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "key_env": "GEMINI_API_KEY", "key_url": "https://aistudio.google.com/apikey",
        "model_env": "GEMINI_MODEL", "default_model": "gemini-helium",
        "models": ["gemini-helium", "gemini-4-hydrogen", "gemini-3.5-flash-lite"],
        "free": "فري تير",
        "free_tier": True, "works": True,
        "notes_ar": "الفري تير شغال فعلًا: موديلات زي gemini-helium وgemini-4-hydrogen مجانية بالكامل "
                    "(صفحة أسعار جوجل)، والحدود لكل مشروع وبتتشوف في AI Studio. ده المزود الوحيد "
                    "اللي الشركة بتشتغل عليه دلوقتي.",
    },
    "inferway": {
        "id": "inferway", "name": "Inferway", "name_ar": "إنفرواي",
        "kind": "openai", "route": "api",
        "base_url": "https://api.inferway.ai/v1",
        "key_env": "INFERWAY_API_KEY", "key_url": "https://inferway.ai/console",
        "model_env": "INFERWAY_MODEL", "default_model": "qwen/qwen4-35b-a3b-uncensored",
        "models": ["qwen/qwen4-35b-a3b-uncensored"],
        "free": "مجاني (متحقق منه)",
        "free_tier": True, "works": True, "reasoning": True,
        "notes_ar": "مجاني ومتحقق إنه شغال بمفتاح محمد (٢٨ ديسمبر ٢٠٢٦). أول واحد في سلّم "
                    "المجانيين. الموديل بيفكّر قبل ما يرد، فعدد التوكنز ليه حد أدنى ١٠٢٤ "
                    "وإلا الرد بيرجع فاضي.",
    },
    "freemodel": {
        "id": "freemodel", "name": "FreeModel", "name_ar": "فري موديل",
        "kind": "openai", "route": "api",
        "base_url": "https://freemodel.in/v1",
        "key_env": "FREEMODEL_API_KEY", "key_url": "https://freemodel.in/dashboard/api-keys",
        "model_env": "FREEMODEL_MODEL", "default_model": "claude-haiku-5.5",
        "models": ["claude-haiku-5.5", "gpt-6-luna", "gpt-6.2-astra", "grok-4.7",
                   "glm-5.3-flash", "deepseek-v4.1-flash-1017"],
        "free": "مليون توكن / ٣٠ يوم",
        "free_tier": True, "works": True, "reasoning": True,
        "notes_ar": "رصيد مجاني مليون توكن كل ٣٠ يوم، وclaude-haiku-5.5 متحقق إنه شغال. "
                    "لما الرصيد يخلص بيرجع 402، وساعتها السلّم بيكمّل على اللي بعده لوحده.",
        "key_check": {"method": "GET", "path": "/models",
                      "note_ar": "GET /v1/models بيرجع 401 للمفتاح الغلط و200 للسليم، فمش محتاجين نداء شات ندفع فيه توكنز."},
    },
    "malibu": {
        "id": "malibu", "name": "Malibu", "name_ar": "ماليبو",
        "kind": "openai", "route": "api",
        "base_url": "https://api.malibu.tech/v1",
        "key_env": "MALIBU_API_KEY", "key_url": "https://malibu.tech/console/?view=keys",
        "model_env": "MALIBU_MODEL", "default_model": "glm-5.3-flash-free",
        "models": ["glm-5.3-flash-free"],
        "free": "موديل مجاني واحد",
        "free_tier": True, "works": True, "reasoning": True,
        "notes_ar": "المجاني الوحيد هو glm-5.3-flash-free ومتحقق إنه شغال. الموديل الـ"
                    "uncensored عندهم بيرجع 402 على الخطة المجانية، فمش محطوط في القايمة "
                    "أصلًا عشان محدش يختاره بالغلط. السعة المجانية ممكن ترجع 429 وقت الزحمة.",
        "key_check": {"method": "GET", "path": "/models",
                      "note_ar": "GET /v1/models بيرجع 401 invalid_api_key للمفتاح الغلط."},
    },
    "inferaft": {
        "id": "inferaft", "name": "Inferaft", "name_ar": "إنفرافت",
        "kind": "openai", "route": "api",
        "base_url": "https://inferaft.com/v1",
        "key_env": "INFERAFT_API_KEY", "key_url": "https://inferaft.com/dashboard/keys",
        "model_env": "INFERAFT_MODEL", "default_model": "deepseek-v4.1-flash",
        "models": ["deepseek-v4.1-flash"],
        "free": "مجاني بسقف شبكة يومي",
        "free_tier": True, "works": True, "reasoning": True,
        "notes_ar": "المفتاح سليم، بس المجاني مربوط بسقف يومي لكل شبكة: العناوين المشتركة "
                    "(زي عناوين GitHub Actions) ممكن تلاقي السقف خلصان من ناس تانية وترجع "
                    "رفض. عشان كده هو آخر واحد في سلّم المجانيين، ولو وقع السلّم بيكمّل.",
        "key_check": {"method": "GET", "path": "/models",
                      "note_ar": "GET /v1/models بيرجع 401 invalid_api_key للمفتاح الغلط، و429 لو السقف اليومي خلص."},
    },
    "openai": {
        "id": "openai", "name": "ChatGPT (OpenAI)", "name_ar": "شات جي بي تي",
        "kind": "openai", "route": "api",
        "base_url": "https://api.openai.com/v1",
        "key_env": "OPENAI_API_KEY", "key_url": "https://platform.openai.com/api-keys",
        "model_env": "OPENAI_MODEL", "default_model": "gpt-6-luna",
        "models": ["gpt-6-luna", "gpt-6.1-terra", "gpt-6.2-sol", "gpt-6.3-astra"],
        "free": "لا",
        "free_tier": False, "works": True,
        "notes_ar": "API مدفوع بالدفع المقدّم (أقل شحنة ٥ دولار). صفحة حدود OpenAI الرسمية "
                    "بتعرض طبقة اسمها Free (جغرافيا مسموحة، سقف استخدام ١٠٠ دولار في الشهر)، "
                    "بس مفيش رصيد مجاني مضمون: اعتبره مدفوع.",
    },
    "anthropic": {
        "id": "anthropic", "name": "Claude (Anthropic)", "name_ar": "كلود",
        "kind": "anthropic", "route": "api",
        "base_url": "https://api.anthropic.com/v1",
        "key_env": "ANTHROPIC_API_KEY", "key_url": "https://platform.claude.com/settings/keys",
        "model_env": "ANTHROPIC_MODEL", "default_model": "claude-haiku-5-5",
        "models": ["claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6", "claude-fable-5-2"],
        "free": "لا",
        "free_tier": False, "works": True,
        "notes_ar": "مدفوع بكريدت مقدّمة في Claude Console. الاشتراكات (Max/Ultra/Team) فيها "
                    "كريدت API شهري بيتحوّل للحساب، بس من غير اشتراك مفيش فري تير.",
    },
    "deepseek": {
        "id": "deepseek", "name": "DeepSeek", "name_ar": "ديب سيك",
        "kind": "openai", "route": "api",
        "base_url": "https://api.deepseek.com",
        "key_env": "DEEPSEEK_API_KEY", "key_url": "https://platform.deepseek.com/api_keys",
        "model_env": "DEEPSEEK_MODEL", "default_model": "deepseek-flash",
        "models": ["deepseek-flash", "deepseek-v4-pro"],
        "free": "لا",
        "free_tier": False, "works": True,
        "notes_ar": "مدفوع برصيد مقدّم، وأرخصهم في السوق تقريبًا. سعر الأوف-بيك نص السعر "
                    "(البيك ٠١:٠٠-٠٤:٠٠ و٠٦:٠٠-١٠:٠٠ UTC أيام الأسبوع). مفيش فري تير في التوثيق.",
    },
    "xai": {
        "id": "xai", "name": "Grok (xAI)", "name_ar": "جروك",
        "kind": "openai", "route": "api",
        "base_url": "https://api.x.ai/v1",
        "key_env": "XAI_API_KEY", "key_url": "https://console.x.ai",
        "model_env": "XAI_MODEL", "default_model": "grok-4.3",
        "models": ["grok-4.3", "grok-4.5", "grok-4.6", "grok-4.7"],
        "free": "لا",
        "free_tier": False, "works": True,
        "notes_ar": "مدفوع بكريدت مقدّمة من console.x.ai. التوثيق الرسمي مبيذكرش رصيد مجاني؛ "
                    "أي كلام عن ٢٥ أو ١٥٠ دولار مجاني مش مؤكد من المصدر الرسمي. أرخص موديل: grok-4.3.",
    },
    "qwen": {
        "id": "qwen", "name": "Qwen (Alibaba Model Studio)", "name_ar": "كوين",
        "kind": "openai", "route": "api",
        "base_url": "https://{workspace}.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1",
        "key_env": "DASHSCOPE_API_KEY", "key_url": "https://modelstudio.console.alibabacloud.com/",
        "base_env": "QWEN_BASE_URL",
        "model_env": "QWEN_MODEL", "default_model": "qwen3.8-flash",
        "models": ["qwen3.8-flash", "qwen3.7-plus", "qwen4-max"],
        "free": "فري كوتا للمستخدم الجديد",
        "free_tier": True, "works": True,
        "notes_ar": "فيه فري كوتا للمستخدم الجديد في منطقة سنغافورة بس: عادةً مليون توكن لكل "
                    "موديل، صالحة ٩٠ يوم وبعدها بتتحوّل لمدفوع. العنوان فيه رقم الـworkspace "
                    "فلازم QWEN_BASE_URL كامل مع المفتاح.",
    },
    "meta": {
        "id": "meta", "name": "Muse (Meta Model API)", "name_ar": "ميوز",
        "kind": "openai", "route": "api",
        "base_url": "https://api.meta.ai/v1",
        "key_env": "META_API_KEY", "key_url": "https://dev.meta.ai/",
        "model_env": "META_MODEL", "default_model": "muse-ember-1.1",
        "models": ["muse-ember-1.1", "muse-spark-1.3", "muse-wonder-1.0"],
        "free": "لا",
        "free_tier": False, "works": True,
        "notes_ar": "ميوز بقى عيلة موديلات ميتا وفيه Model API عام متوافق مع OpenAI. "
                    "مدفوع بالاستخدام من غير حد أدنى. موديلات Contributor (اللي بتوافق على "
                    "استخدام شغلك للتدريب) اتشالت من الـAPI في ١٦ ديسمبر ٢٠٢٦.",
    },
    "manus": {
        "id": "manus", "name": "Manus", "name_ar": "مانوس",
        "kind": "manus", "route": "api_task",
        "base_url": "https://api.manus.ai",
        "key_env": "MANUS_API_KEY", "key_url": "https://manus.im/app",
        "model_env": "MANUS_MODEL", "default_model": "",
        "models": [],
        "free": "كريدت",
        "free_tier": False, "works": True,
        "notes_ar": "مش موديل محادثة: API مهام غير متزامن (task.create ثم polling). بيستهلك "
                    "كريدت من الحساب، والخطة المجانية كريدتها محدود جدًا. الكرسي بيدفع مهمة "
                    "ويستنى النتيجة، فبطيء وبياخد دقايق.",
    },
    "openrouter": {
        "id": "openrouter", "name": "OpenRouter", "name_ar": "أوبن راوتر",
        "kind": "openai", "route": "aggregator",
        "base_url": "https://openrouter.ai/api/v1",
        "key_env": "OPENROUTER_API_KEY", "key_url": "https://openrouter.ai/keys",
        "model_env": "OPENROUTER_MODEL", "default_model": "openrouter/free",
        "key_check": {"method": "GET", "path": "/auth/key",
                      "note_ar": "التحقق من المفتاح بطلب auth بس، مش نداء شات على موديل مجاني ممكن يرجع 429 سقف ويبان كأن المفتاح بايظ."},
        "models": ["openrouter/free", "google/gemma-4-31b-it:free",
                   "deepseek/deepseek-v4.1-flash-1214", "openai/gpt-6-luna"],
        "free": "موديلات مجانية",
        "free_tier": True, "works": True,
        "notes_ar": "مفتاح واحد يفتح ٤٩١ موديل. الموديلات المجانية (~١٨) كلها أوزان مفتوحة "
                    "ومنها Gemma 4 وNemotron؛ مفيش نسخة مجانية من OpenAI أو Anthropic أو "
                    "DeepSeek أو Grok. المجاني ليه سقف طلبات يومي (بتشوفه من GET /api/v1/key).",
    },
    "groq": {
        "id": "groq", "name": "Groq", "name_ar": "جروك السريع",
        "kind": "openai", "route": "api",
        "base_url": "https://api.groq.com/openai/v1",
        "key_env": "GROQ_API_KEY", "key_url": "https://console.groq.com/keys",
        "model_env": "GROQ_MODEL", "default_model": "llama-3.3-70b-versatile",
        "models": ["llama-3.3-70b-versatile"],
        "free": "فري تير",
        "free_tier": True, "works": True,
        "notes_ar": "كان موجود في الكود كدلو احتياطي. الفري تير محدود يوميًا، والحد الرسمي "
                    "بيتشوف في console.groq.com.",
    },
    "wabi": {
        "id": "wabi", "name": "Wabi", "name_ar": "وابي",
        "kind": "browser", "route": "browser",
        "base_url": "https://wabi.ai/",
        "key_env": "", "key_url": "",
        "model_env": "", "default_model": "",
        "models": [],
        "free": "—",
        "free_tier": False, "works": False,
        "notes_ar": "تطبيق مساعد شخصي (وبلتحويل لمسنجر)، مالوش API عام ولا توثيق مطورين. "
                    "عنده Custom MCPs يعني هو اللي بيتصل بأدواتك، مش العكس. مينفعش موظف حقيقي.",
    },
    "cue": {
        "id": "cue", "name": "Cue (by Manus)", "name_ar": "كيوه",
        "kind": "browser", "route": "browser",
        "base_url": "https://cue.im/",
        "key_env": "", "key_url": "",
        "model_env": "", "default_model": "",
        "models": [],
        "free": "—",
        "free_tier": False, "works": False,
        "notes_ar": "تطبيق وكلاء شخصيين (تليفون ومحفظة وإيميل خاص)، مالوش API عام ولا توثيق "
                    "مطورين؛ مركز المساعدة مافيهوش قسم للمطورين. مينفعش موظف حقيقي.",
    },
    # مزوّد تجريبي: مكان آمن لاختبار حفظ المفاتيح من صفحة المكتب.
    # مش بيتشغل، ومينفعش كرسي، ومفتاحه بيروح على TEST_API_KEY بس.
    "test": {
        "id": "test", "name": "Test sandbox", "name_ar": "تجريبي — مش بيتشغل",
        # kind=browser وroute=browser: نفس قاعدة أي مزوّد «مش شغال» في البوابة
        "kind": "browser", "route": "browser",
        "base_url": "",
        "key_env": "TEST_API_KEY", "key_url": "",
        "model_env": "", "default_model": "",
        "models": [],
        "free": "—",
        "free_tier": True, "works": False,
        "notes_ar": "مزوّد تجريبي لاختبار حفظ المفاتيح بس. مش بيتشغل في الشركة، ومينفعش كرسي. "
                    "المفتاح بيتحفظ على TEST_API_KEY ومش بيروح لأي حد.",
    },
}


# سلّم المزوّدين المجانيين بالترتيب: ده المسار الافتراضي لأي نداء مش مربوط
# بكرسي له مزود صريح. اللي مفتاحه مش موجود بيعدّي، واللي يقع اللي بعده بيكمّل،
# وبعدهم جيميناي بسلّم موديلاته ثم Groq.
FREE_LADDER: tuple[str, ...] = ("inferway", "freemodel", "malibu", "inferaft")

# موديلات التفكير بتصرف التوكنز في التفكير الأول: أقل من كده الرد بيرجع فاضي.
REASONING_MIN_TOKENS = 1024


def provider_keys(cfg) -> dict[str, str]:
    """مفاتيح المزوّدين من البيئة (أسرار جيت هب). مفيش مفتاح بيتكتب في ملف."""
    keys = dict(getattr(cfg, "provider_keys", {}) or {})
    for pid, spec in PROVIDERS.items():
        if spec.get("key_env") and not keys.get(pid):
            keys[pid] = (os.environ.get(spec["key_env"], "") or "").strip()
    # جيميناي وGroq مفاتيحهم عايشة في الإعدادات من قبل السجل: لو اتحطت هناك
    # برمجيًا (مش من البيئة) لازم السجل يشوفها، وإلا الكرسي يبان «محتاج مفتاح»
    # وهو شغال فعلًا في المسار القديم.
    if not keys.get("gemini"):
        keys["gemini"] = str(getattr(cfg, "api_key", "") or "").strip()
    if not keys.get("groq"):
        keys["groq"] = str(getattr(cfg, "groq_api_key", "") or "").strip()
    return keys


def provider_model(cfg, pid: str) -> str:
    spec = PROVIDERS.get(pid) or {}
    models = dict(getattr(cfg, "provider_models", {}) or {})
    return (models.get(pid) or os.environ.get(spec.get("model_env") or "", "").strip()
            or spec.get("default_model") or "").strip()


def provider_base(cfg, pid: str) -> str:
    spec = PROVIDERS.get(pid) or {}
    bases = dict(getattr(cfg, "provider_bases", {}) or {})
    base = (bases.get(pid) or os.environ.get(spec.get("base_env") or "", "").strip()
            or spec.get("base_url") or "").strip()
    if "{workspace}" in base:
        workspace = (os.environ.get("QWEN_WORKSPACE_ID", "") or "").strip()
        if workspace:
            base = base.replace("{workspace}", workspace)
    return base


def seat_binding(cfg, seat: dict | None) -> dict:
    """الكرسي بيتنفّذ على أنهي مزود وأنهي موديل، وحالته إيه.

    كرسي من غير مزود = جيميناي، زي ما كان. الحالة واحدة من:
      ready      — المفتاح موجود والشغل بيمشي
      needs_key  — مزود سليم بس المفتاح مش في الأسرار: الكرسي واقف ومش بيسقط التشغيل
      no_api     — مفيش API عام أصلًا (Wabi، Cue)
      unknown    — اسم مزود مش في السجل
    """
    seat = seat or {}
    explicit = str(seat.get("provider") or "").strip().lower()
    pid = explicit or "gemini"
    if not explicit and not seat.get("model"):
        # كرسي من غير مزود صريح: جيميناي لو مفتاحه موجود، وإلا أول مزود مجاني
        # جاهز في السلّم. كده الشركة تشتغل بالمفاتيح المجانية لوحدها من غير
        # ما الكراسي الافتراضية تتعلم «محتاجة مفتاح» وهي تقدر تشتغل.
        keys = provider_keys(cfg)
        if not keys.get("gemini"):
            for candidate in FREE_LADDER:
                if keys.get(candidate):
                    pid = candidate
                    break
    spec = PROVIDERS.get(pid)
    if not spec:
        return {"provider": pid, "model": "", "status": "unknown",
                "reason": f"مزود مش معروف في السجل: {pid}"}
    if not spec.get("works"):
        return {"provider": pid, "model": "", "status": "no_api",
                "reason": spec.get("notes_ar", "مفيش API عام.")}
    model = str(seat.get("model") or provider_model(cfg, pid)).strip()
    base = provider_base(cfg, pid)
    if not base or "{" in base:
        return {"provider": pid, "model": model, "status": "needs_key",
                "reason": f"عنوان {spec['name_ar']} ناقص: محتاج {spec.get('base_env') or 'base URL'}."}
    if not provider_keys(cfg).get(pid):
        return {"provider": pid, "model": model, "status": "needs_key",
                "reason": f"محتاج مفتاح {spec['key_env']} في أسرار الريبو."}
    return {"provider": pid, "model": model, "status": "ready", "reason": ""}


def provider_health() -> dict:
    """نتيجة آخر نداء حقيقي لكل مزوّد (company/provider_health.json).

    المفاتيح بتتحسب من غير ما نشوفها: اللي فشل في نداء حقيقي بيخرج من التوزيع
    لحد ما ينجح تاني. الملف بيحدثه ووركفلو providers (provider=all).
    """
    path = os.path.join(os.path.dirname(__file__), "provider_health.json")
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {}
    out = {}
    for pid, row in (data.get("providers") or {}).items():
        if isinstance(row, dict):
            out[pid] = row
    return out


def provider_failing(pid: str) -> str:
    """سبب فشل المزود في آخر نداء حقيقي، أو "" لو سليم/مفيش فحص."""
    if os.environ.get("COMPANY_IGNORE_PROVIDER_HEALTH"):
        return ""
    row = provider_health().get(pid) or {}
    if row and not row.get("ok", True):
        return str(row.get("reason") or "فشل في آخر نداء حقيقي")
    return ""


def ready_providers(cfg) -> list[str]:
    """المزوّدين الجاهزين فعلًا: مفتاح موجود + عنوان سليم + نجح في نداء حقيقي.

    «test» مستثنى دايمًا. مزوّد فشل في آخر فحص حقيقي بيخرج من التوزيع،
    عشان الخطة ما توزّعش شغل على مزوّد واقف ويرجع الشغل كله جيميناي من غير ما نعرف.
    """
    keys = provider_keys(cfg)
    health = provider_health()
    out: list[str] = []
    for pid, spec in PROVIDERS.items():
        if pid == "test" or not spec.get("works"):
            continue
        base = provider_base(cfg, pid)
        if not base or "{" in base or not keys.get(pid):
            continue
        row = health.get(pid)
        if row is not None and not row.get("ok", True):
            continue
        out.append(pid)
    return out


def provider_of_model(cfg, model: str) -> str:
    """المزوّد اللي بيشغّل الموديل ده — لتحليل السجل."""
    model = str(model or "").strip()
    if not model:
        return "gemini"
    for pid, spec in PROVIDERS.items():
        if model in (spec.get("models") or []):
            return pid
        try:
            if provider_model(cfg, pid) == model:
                return pid
        except Exception:  # noqa: BLE001 - موديل غريب ما يوقفش التحليل
            continue
    if model.startswith("gemini"):
        return "gemini"
    return "unknown"


def provider_scores(cfg, steps) -> dict:
    """نسبة نجاح كل مزوّد من خطوات السجل: {pid: ٠–١}. اللي ملوش سجل مش هنا."""
    tally: dict = {}
    for step in steps or []:
        pid = provider_of_model(cfg, step.get("model") or "")
        if pid == "unknown":
            continue
        row = tally.setdefault(pid, [0, 0])
        row[0] += 1
        if step.get("status") == "done":
            row[1] += 1
    return {pid: (ok / n if n else 0.0) for pid, (n, ok) in tally.items()}


def plan_providers(cfg, seats, steps=None, seed: str = "") -> dict:
    """توزيع الكراسي على المزوّدين الجاهزين بالحمل والكفاءة.

    - المزوّد لازم يكون جاهز (مفتاح + عنوان)، و«test» مستثنى.
    - الكفاءة من السجل: الوزن = ٠٫٥ + نسبة النجاح، واللي ملوش سجل وزنه ٠٫٧٥
      (بنشجّع تجربته من غير ما نبني عليه).
    - الحمل = عدد الكراسي اللي خدت المزوّد. كل كرسي بيروح للمزوّد اللي
      (حمله ÷ وزنه) أقل، فاللي كفاءته أعلى بياخد شغل أكتر.
    - حتمي: الترتيب بـ hash(seed + seat_id) فالتوزيع ثابت وما بيتنقلش كل تشغيل.
    - كرسي متثبّت من الصفحة (provider_pin) بيتحترم زي ما هو.
    """
    import hashlib as _h
    pids = ready_providers(cfg)
    if not pids:
        return {}
    scores = provider_scores(cfg, steps)
    weight = {pid: (0.5 + scores[pid]) if pid in scores else 0.75 for pid in pids}
    load = {pid: 0 for pid in pids}
    order = sorted([s for s in (seats or []) if s.get("kind") != "human"],
                   key=lambda s: _h.md5((seed + str(s.get("id") or "")).encode("utf-8")).hexdigest())
    plan: dict = {}
    for seat in order:
        pin = str(seat.get("provider_pin") or "").strip().lower()
        if pin in pids:
            plan[seat["id"]] = pin
            load[pin] += 1
            continue
        pid = min(pids, key=lambda p: (load[p] / weight[p], p))
        plan[seat["id"]] = pid
        load[pid] += 1
    return plan


def providers_state(cfg) -> list[dict]:
    """حالة كل مزود للتسليم وللصفحة: مفيش أي سرّ، بوليانات بس."""
    keys = provider_keys(cfg)
    out: list[dict] = []
    health = provider_health()
    for pid, spec in PROVIDERS.items():
        works = bool(spec.get("works"))
        base = provider_base(cfg, pid)
        ready = works and bool(keys.get(pid)) and bool(base) and "{" not in base
        hrow = health.get(pid) or {}
        failing = bool(hrow) and not hrow.get("ok", True)
        if ready and failing and (hrow.get("kind") == "busy"):
            status = "busy"         # المفتاح سليم والمزوّد مزحوم (429) — مش واقف
        elif ready and failing:
            status = "failing"      # المفتاح موجود بس النداء الحقيقي فشل
        else:
            status = "ready" if ready else ("needs_key" if works else "no_api")
        out.append({
            "id": pid,
            "name": spec.get("name", pid),
            "name_ar": spec.get("name_ar", pid),
            "kind": spec.get("kind", ""),
            "route": spec.get("route", ""),
            "free": spec.get("free", ""),
            "free_tier": bool(spec.get("free_tier")),
            "reasoning": bool(spec.get("reasoning")),
            "works": works,
            "status": status,
            "health_reason": (hrow.get("reason") or "") if failing else "",
            "health_checked_at": (health.get("checked_at") or "") if hrow else "",
            "model": provider_model(cfg, pid) if works else "",
            "models": list(spec.get("models") or []),
            "key_env": spec.get("key_env", ""),
            "key_url": spec.get("key_url", ""),
            "notes_ar": spec.get("notes_ar", ""),
        })
    return out


def catalog() -> dict:
    """ملف company/providers.json اللي صفحة المكتب بتقراه. ثابت، ومفيهوش أسرار."""
    return {
        "generated_by": "company/llm.py",
        "providers": [
            {
                "id": pid,
                "name": spec.get("name", pid),
                "name_ar": spec.get("name_ar", pid),
                "kind": spec.get("kind", ""),
                "route": spec.get("route", ""),
                "free": spec.get("free", ""),
                "free_tier": bool(spec.get("free_tier")),
                "reasoning": bool(spec.get("reasoning")),
                "works": bool(spec.get("works")),
                "key_env": spec.get("key_env", ""),
                "key_url": spec.get("key_url", ""),
                "default_model": spec.get("default_model", ""),
                "models": list(spec.get("models") or []),
                "notes_ar": spec.get("notes_ar", ""),
                "base_url": spec.get("base_url", ""),
                "key_check": spec.get("key_check"),
            }
            for pid, spec in PROVIDERS.items()
        ],
    }


ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

# سقف الطبقة المجانية ١٥ طلب في الدقيقة للموديل الواحد. لو الشركة بعتت
# كذا نداء في نفس اللحظة (٣ مهام × ٣ مرشحين) بتخبط 429 على طول، فالنداءات
# بتتباعد هنا: مسافة ثابتة بين بداية كل طلب وبداية اللي بعده، لكل الـthreads.
_pace_lock = threading.Lock()
_next_slot = [0.0]


def _min_interval() -> float:
    # بيتقرا كل مرة مش وقت الاستيراد: ملف .env بيتحمّل بعد ما الموديول ده
    # بيستورد، فالقيمة اللي في .env كانت بتضيع لو اتقرت مرة واحدة فوق.
    try:
        return float(os.environ.get("GEMINI_MIN_INTERVAL", "5") or "5")
    except ValueError:
        return 5.0


def _pace() -> None:
    """يخلي بدايات النداءات متباعدة بمسافة ثابتة، مهما كان عدد الـthreads."""
    interval = _min_interval()
    if interval <= 0:
        return
    with _pace_lock:
        slot = max(time.monotonic(), _next_slot[0])
        _next_slot[0] = slot + interval
    delay = slot - time.monotonic()
    if delay > 0:
        time.sleep(delay)


class LLMError(Exception):
    """خطأ في الاتصال بالموديل — الرسالة بالعربي عشان تتعرض في الواجهة."""


class RateLimited(LLMError):
    def __init__(self, message: str, scope: str = "minute", retry_after: float | None = None,
                 model: str = "") -> None:
        super().__init__(message)
        self.scope = scope          # "day" أو "minute"
        self.retry_after = retry_after
        self.model = model


def estimate_tokens(text: str) -> int:
    return max(1, int(len(text or "") / 4))


class NeedsKey(LLMError):
    """الكرسي مربوط بمزود مفتاحه مش موجود. مش عطل: الكرسي بيقف والتشغيل بيكمل."""

    def __init__(self, provider: str, message: str = "") -> None:
        name = (PROVIDERS.get(provider) or {}).get("name_ar", provider)
        super().__init__(message or f"الكرسي ده محتاج مفتاح {name}.")
        self.provider = provider


def _retry_after_seconds(body: str) -> float | None:
    match = re.search(r'"retryDelay"\s*:\s*"(\d+(?:\.\d+)?)s"', body or "")
    if match:
        try:
            return float(match.group(1))
        except ValueError:
            return None
    return None


def _is_daily_cap(body: str) -> bool:
    low = (body or "").lower()
    return any(mark in low for mark in
               ("perday", "per day", "daily", "per-day", "day limit", "سقف يومي"))


def _parse_json_reply(text: str, finish: str = "") -> dict:
    """يقرا رد المفروض يكون JSON، وبيتحمل الشكلين اللي الموديلات بتغلط فيهم:
    الرد جوّه ```json ... ```، أو كلام قبله/بعده. لو مش JSON خالص بيرفع
    InvalidJSON بسبب واضح (اتقطع؟ مش JSON؟) عشان اللي بينده يتصرف."""
    raw = (text or "").strip()
    attempts = [raw]
    fence = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", raw)
    fence = re.sub(r"\s*```$", "", fence).strip()
    if fence != raw:
        attempts.append(fence)
    start, end = raw.find("{"), raw.rfind("}")
    if 0 <= start < end:
        attempts.append(raw[start:end + 1])
    for candidate in attempts:
        try:
            value = json.loads(candidate)
        except ValueError:
            continue
        if isinstance(value, dict):
            return value
    snippet = raw[:120].replace("\n", " ")
    if finish == "MAX_TOKENS":
        raise InvalidJSON(
            "رد الموديل اتقطع قبل ما الـJSON يكتمل (MAX_TOKENS). زوّد max_output_tokens "
            f"أو قصّر المطلوب. بداية الرد: {snippet}", raw=raw, finish=finish)
    raise InvalidJSON(
        f"رد الموديل مش JSON صالح. بداية الرد: {snippet}", raw=raw, finish=finish)


class TransientError(LLMError):
    """الموديل واقع دلوقتي (5xx) — مش غلطة الطلب، بيتجرب موديل تاني أو بعد شوية."""


class ProviderUnavailable(LLMError):
    """المزود ده مش هيشتغل بالمفتاح/الرصيد الحالي: 402 رصيد خلص، 401/403 مفتاح
    مرفوض، 404 موديل مش موجود. مش غلطة الطلب، فالسلّم بيعدّيه للي بعده وبيقفله
    لباقي التشغيل بدل ما يخبط فيه في كل نداء."""

    def __init__(self, message: str, provider: str = "", status: int = 0) -> None:
        super().__init__(message)
        self.provider = provider
        self.status = status


class InvalidJSON(LLMError):
    """الرد المفروض يكون JSON وطلع مش JSON (أو اتقطع في النص). فيه الرد الخام للتحقيق."""

    def __init__(self, message: str, raw: str = "", finish: str = "") -> None:
        super().__init__(message)
        self.raw = raw
        self.finish = finish


class LLM:
    def __init__(self, cfg) -> None:
        self.cfg = cfg
        self.blocked: dict[str, str] = {}   # موديل جيميناي -> اليوم اللي اتقفل فيه
        # مزود -> لحظة فك القفل (monotonic). 402/401/سقف يومي بيقفلوا لباقي
        # التشغيل، و429 الزحمة بيقفل دقيقة (أو قد Retry-After) بس.
        self.provider_blocked: dict[str, float] = {}
        self.groq = GroqAdapter(provider_keys(cfg).get("groq", ""),
                                getattr(cfg, "groq_model", "") or "llama-3.3-70b-versatile")

    @property
    def mode(self) -> str:
        return "dry" if self.cfg.dry_run else "live"

    # ------------------------------------------------------------------ اختيار الموديل
    def model_for(self, agent_key: str) -> str:
        preferred = self.cfg.model_for(agent_key)
        for model in [preferred] + [m for m in self.cfg.model_ladder if m != preferred]:
            if self.blocked.get(model) != date.today().isoformat():
                return model
        return ""   # كل الموديلات مقفولة النهاردة

    def _provider_open(self, pid: str) -> bool:
        return self.provider_blocked.get(pid, 0.0) <= time.monotonic()

    def _block_provider(self, pid: str, exc: LLMError) -> None:
        if isinstance(exc, ProviderUnavailable):
            self.provider_blocked[pid] = float("inf")
        elif isinstance(exc, RateLimited):
            if exc.scope == "day":
                self.provider_blocked[pid] = float("inf")
            else:
                wait = min(max(exc.retry_after or 60.0, 5.0), 300.0)
                self.provider_blocked[pid] = time.monotonic() + wait

    def blocked_today(self) -> bool:
        if self.model_for("writer") and provider_keys(self.cfg).get("gemini"):
            return False
        if self.groq.available():
            return False
        keys = provider_keys(self.cfg)
        return not any(keys.get(pid) and self._provider_open(pid) for pid in FREE_LADDER)

    # ------------------------------------------------------------------ النداء
    def complete(self, agent_key: str, system: str, prompt: str, dry_fn=None,
                 temperature: float = 0.6, max_output_tokens: int | None = None,
                 schema: dict | None = None, seat: dict | None = None) -> dict:
        """بيرجع {"text", "json", "in", "out", "mode", "model"}.

        `seat` اختياري: لو الكرسي مربوط بمزود في السجل، النداء بيروح له.
        مفتاح ناقص = NeedsKey (الكرسي واقف) مش استثناء بيسقط التشغيل.
        """
        if self.cfg.dry_run:
            text = dry_fn() if dry_fn else "نص تجريبي."
            if self.cfg.step_delay:
                time.sleep(self.cfg.step_delay)
            parsed = None
            if schema:
                try:
                    parsed = json.loads(text)
                except (ValueError, TypeError):
                    parsed = None
            return {"text": text, "json": parsed, "in": estimate_tokens(system + prompt),
                    "out": estimate_tokens(text), "mode": "dry", "model": "قالب محلي"}

        binding = seat_binding(self.cfg, seat) if seat is not None else None
        if binding and binding["status"] in ("needs_key", "no_api", "unknown"):
            raise NeedsKey(binding["provider"], binding["reason"])
        explicit = bool(seat and str(seat.get("provider") or "").strip())
        recoverable = (RateLimited, TransientError, ProviderUnavailable, InvalidJSON)

        health_reason = provider_failing(binding["provider"]) if binding and explicit else ""
        if health_reason and binding["provider"] != "gemini":
            # المزود فشل في آخر نداء حقيقي (مفتاح ملغي/سقف شبكة): ما نضيّعش
            # نداء عليه كل مرة، نروح للسلّم على طول ونقول السبب بصراحة.
            result = self._fallback_chain(agent_key, system, prompt, dry_fn, temperature,
                                          max_output_tokens, schema,
                                          exclude={binding["provider"]})
            result["fallback_from"] = binding["provider"]
            result["fallback_reason"] = health_reason[:160]
            return result

        if binding and binding["status"] == "ready" and binding["provider"] != "gemini" \
                and explicit:
            # كرسي مربوط بمزود صريح: بيبدأ بيه، ولو وقع (402/401/429/رد فاضي)
            # بيكمل على باقي السلّم المجاني ثم جيميناي/Groq، والنتيجة بتقول
            # إنها جاية من مزود تاني وليه.
            try:
                return self._via_provider(binding, system, prompt, schema, temperature,
                                          max_output_tokens)
            except NeedsKey:
                raise
            except recoverable as exc:
                self._block_provider(binding["provider"], exc)
                result = self._fallback_chain(agent_key, system, prompt, dry_fn, temperature,
                                              max_output_tokens, schema,
                                              exclude={binding["provider"]})
                result["fallback_from"] = binding["provider"]
                result["fallback_reason"] = str(exc)[:160]
                return result

        if explicit:
            # كرسي مربوط بجيميناي صراحة: جيميناي الأول زي ما صاحبه اختار،
            # والمجانيين احتياط لو سلّم جيميناي كله وقع.
            model_hint = binding["model"] if binding else None
            try:
                return self._gemini_or_groq(agent_key, system, prompt, dry_fn, temperature,
                                            max_output_tokens, schema, model_hint)
            except recoverable as exc:
                result = self._via_free_ladder(system, prompt, schema, temperature,
                                               max_output_tokens)
                if result is None:
                    raise exc
                result["fallback_from"] = "gemini"
                result["fallback_reason"] = str(exc)[:160]
                return result

        # المسار الافتراضي: سلّم المجانيين الأول (Inferway ثم FreeModel ثم
        # Malibu ثم Inferaft)، وبعده جيميناي ثم Groq. من غير مفاتيح مجانية
        # السلوك زي ما كان بالظبط.
        tried: list[str] = []
        try:
            result = self._via_free_ladder(system, prompt, schema, temperature,
                                           max_output_tokens, tried=tried)
        except recoverable as exc:
            result = self._gemini_or_groq(agent_key, system, prompt, dry_fn, temperature,
                                          max_output_tokens, schema, None)
            result["fallback_from"] = tried[0] if tried else FREE_LADDER[0]
            result["fallback_reason"] = str(exc)[:160]
            return result
        if result is not None:
            if tried and result.get("provider") != tried[0]:
                result["fallback_from"] = tried[0]
            return result
        return self._gemini_or_groq(agent_key, system, prompt, dry_fn, temperature,
                                    max_output_tokens, schema, None)

    def _via_free_ladder(self, system: str, prompt: str, schema: dict | None,
                         temperature: float, max_output_tokens: int | None,
                         exclude: set[str] | None = None,
                         tried: list[str] | None = None) -> dict | None:
        """بيجرب المجانيين بالترتيب. بيرجع None لو مفيش ولا واحد جاهز أصلًا،
        وبيرفع آخر خطأ لو جرب وكلهم وقعوا (عشان اللي بينده يقرر الاحتياط)."""
        keys = provider_keys(self.cfg)
        last: LLMError | None = None
        for pid in FREE_LADDER:
            if exclude and pid in exclude:
                continue
            if not keys.get(pid) or not self._provider_open(pid):
                continue
            if provider_failing(pid):
                continue  # فشل في آخر فحص حقيقي: ما نضيّعش نداء عليه
            if tried is not None:
                tried.append(pid)
            binding = {"provider": pid, "model": provider_model(self.cfg, pid),
                       "status": "ready", "reason": ""}
            try:
                return self._via_provider(binding, system, prompt, schema, temperature,
                                          max_output_tokens)
            except NeedsKey:
                continue
            except (RateLimited, TransientError, ProviderUnavailable, InvalidJSON) as exc:
                self._block_provider(pid, exc)
                last = exc
                continue
        if last is not None:
            raise last
        return None

    def _fallback_chain(self, agent_key: str, system: str, prompt: str, dry_fn,
                        temperature: float, max_output_tokens: int | None,
                        schema: dict | None, exclude: set[str]) -> dict:
        """بعد ما مزود الكرسي يقع: باقي المجانيين، وبعدهم جيميناي/Groq."""
        try:
            result = self._via_free_ladder(system, prompt, schema, temperature,
                                           max_output_tokens, exclude=exclude)
        except (RateLimited, TransientError, ProviderUnavailable, InvalidJSON):
            result = None
        if result is not None:
            return result
        return self._gemini_or_groq(agent_key, system, prompt, dry_fn, temperature,
                                    max_output_tokens, schema, None)

    def _gemini_or_groq(self, agent_key: str, system: str, prompt: str, dry_fn,
                        temperature: float, max_output_tokens: int | None,
                        schema: dict | None, model_hint: str | None) -> dict:
        """المسار الأصلي: جيميناي بسلّم موديلات، وبعده Groq لو موجود."""
        model = self.model_for(agent_key)
        if model_hint and self.blocked.get(model_hint) != date.today().isoformat():
            model = model_hint
        if not provider_keys(self.cfg).get("gemini"):
            # مفيش مفتاح جيميناي: مابنبعتش طلب بمفتاح فاضي يرجع 401 ويضيع وقت.
            if self.groq.available():
                return self._via_groq(system, prompt, schema, temperature, max_output_tokens)
            raise NeedsKey("gemini", "محتاج مفتاح GEMINI_API_KEY أو أي مفتاح مزود مجاني "
                                     "في أسرار الريبو.")
        if not model:
            if self.groq.available():
                return self._via_groq(system, prompt, schema, temperature, max_output_tokens)
            raise RateLimited("سقف الموديلات المجانية خلص النهاردة. الشركة هتشتغل تاني بكرة.",
                              scope="day")

        payload = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": max_output_tokens or self.cfg.max_output_tokens,
            },
        }
        if schema:
            payload["generationConfig"]["responseMimeType"] = "application/json"
            payload["generationConfig"]["responseSchema"] = schema

        try:
            return self._post(model, payload, system, prompt, schema)
        except (RateLimited, TransientError) as first:
            # سلّم الموديلات: لو موديل وقع (سقف يومي، سقف دقيقة، أو 5xx)
            # بنجرب اللي بعده في MODEL_LADDER قبل ما نستسلم.
            last: LLMError = first
            if isinstance(first, RateLimited) and first.scope == "day":
                self.blocked[model] = date.today().isoformat()
            for candidate in self.cfg.model_ladder:
                if candidate == model:
                    continue
                if self.blocked.get(candidate) == date.today().isoformat():
                    continue
                try:
                    return self._post(candidate, payload, system, prompt, schema)
                except RateLimited as exc:
                    last = exc
                    if exc.scope == "day":
                        self.blocked[candidate] = date.today().isoformat()
                    continue
                except TransientError as exc:
                    last = exc
                    continue
            if self.groq.available():
                return self._via_groq(system, prompt, schema, temperature, max_output_tokens)
            raise last

    def _post(self, model: str, payload: dict, system: str, prompt: str,
              schema: dict | None) -> dict:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        url = ENDPOINT.format(model=model)
        attempt = 0
        while True:
            _pace()
            request = urllib.request.Request(
                url, data=body,
                headers={"Content-Type": "application/json",
                         "x-goog-api-key": provider_keys(self.cfg).get("gemini", "")},
                method="POST",
            )
            try:
                with urllib.request.urlopen(request, timeout=90) as response:
                    data = json.loads(response.read().decode("utf-8"))
                return self._parse(data, system, prompt, schema, model)
            except urllib.error.HTTPError as exc:
                detail = ""
                try:
                    detail = exc.read().decode("utf-8", "replace")[:600]
                except Exception:  # noqa: BLE001
                    pass
                if exc.code == 429:
                    scope = "day" if _is_daily_cap(detail) else "minute"
                    wait = _retry_after_seconds(detail)
                    # الطلب الفاشل بياخد من الكوتة، فبنعيد مرة واحدة بس وبعدها بنرفع العلم
                    if scope == "minute" and attempt == 0 and (wait or 0) <= 65:
                        time.sleep(min(wait or 20, 65))
                        attempt += 1
                        continue
                    if scope == "day":
                        raise RateLimited(
                            f"سقف {model} اليومي خلص. الشركة هتشتغل تاني بكرة.",
                            scope="day", retry_after=wait, model=model) from exc
                    raise RateLimited(
                        f"{model} مشغول دلوقتي (429). استنى {int(wait or 20)} ثانية وجرّب تاني.",
                        scope="minute", retry_after=wait, model=model) from exc
                if exc.code == 404:
                    # موديل مش موجود لحسابك: السلّم بيجرب اللي بعده بدل ما يقف.
                    raise TransientError(
                        f"الموديل {model} مش متاح (404). {detail[:160]}") from exc
                if exc.code in (400, 401, 403):
                    if "API key" in detail or "API_KEY" in detail:
                        raise LLMError(
                            "المفتاح مش مقبول. راجع GEMINI_API_KEY في ملف .env.") from exc
                    raise LLMError(
                        f"الموديل {model} مش متاح لحسابك أو الطلب غلط ({exc.code}). "
                        f"جرّب تغيّر الموديل في .env. تفاصيل: {detail[:200]}") from exc
                if exc.code in (500, 502, 503, 504):
                    if attempt == 0:
                        time.sleep(5)
                        attempt += 1
                        continue
                    raise TransientError(
                        f"{model} واقع دلوقتي ({exc.code}). {detail[:160]}") from exc
                raise LLMError(f"Gemini رجّع خطأ ({exc.code}). {detail[:200]}") from exc
            except urllib.error.URLError as exc:
                if attempt == 0:
                    time.sleep(2)
                    attempt += 1
                    continue
                raise LLMError(f"مفيش اتصال بـ Gemini. اتأكد من الإنترنت. {exc.reason}") from exc
            except TimeoutError as exc:
                raise LLMError("Gemini خد وقت أطول من المسموح. جرّب تاني.") from exc

    def _parse(self, data: dict, system: str, prompt: str, schema: dict | None,
               model: str) -> dict:
        candidates = data.get("candidates") or []
        if not candidates:
            feedback = (data.get("promptFeedback") or {}).get("blockReason")
            raise LLMError(f"الموديل مرحّجش أي نتيجة. السبب: {feedback or 'مش معروف'}")
        parts = ((candidates[0].get("content") or {}).get("parts") or [])
        text = "".join(part.get("text", "") for part in parts).strip()
        if not text:
            finish = candidates[0].get("finishReason", "")
            if finish == "MAX_TOKENS":
                raise TransientError("الرد اتقطع لأنه طويل. قلل المهمة أو زوّد MAX_OUTPUT_TOKENS.")
            raise TransientError(f"الموديل رجّع نص فاضي (السبب: {finish or 'مش معروف'}).")
        parsed = None
        if schema:
            parsed = _parse_json_reply(text, candidates[0].get("finishReason", ""))
        usage = data.get("usageMetadata") or {}
        return {
            "text": text,
            "json": parsed,
            "in": int(usage.get("promptTokenCount") or estimate_tokens(system + prompt)),
            "out": int(usage.get("candidatesTokenCount") or estimate_tokens(text)),
            "mode": "live",
            "model": model,
            "provider": "gemini",
        }

    def _via_provider(self, binding: dict, system: str, prompt: str, schema: dict | None,
                      temperature: float, max_output_tokens: int | None) -> dict:
        """نداء المزود اللي الكرسي مربوط بيه، بنفس شكل رد المسار القديم."""
        pid = binding["provider"]
        spec = PROVIDERS[pid]
        key = provider_keys(self.cfg).get(pid, "")
        if not key:
            raise NeedsKey(pid)
        base = provider_base(self.cfg, pid)
        if not base or "{" in base:
            raise NeedsKey(pid, f"عنوان {spec['name_ar']} مش مضبوط: محتاج "
                                f"{spec.get('base_env') or 'base URL'} كامل مع المفتاح.")
        model = binding["model"] or provider_model(self.cfg, pid)
        tokens = max_output_tokens or self.cfg.max_output_tokens
        kind = spec["kind"]
        if kind == "anthropic":
            return _anthropic_call(base, key, model, system, prompt, schema, temperature,
                                   tokens, provider=pid)
        if kind == "manus":
            return _manus_call(base, key, system, prompt, tokens, schema=schema)
        return _openai_call(base, key, model, system, prompt, schema, temperature, tokens,
                            spec.get("headers"), provider=pid,
                            reasoning=bool(spec.get("reasoning")))

    # ------------------------------------------------------------------ Groq (احتياطي)
    def _via_groq(self, system: str, prompt: str, schema: dict | None, temperature: float,
                  max_output_tokens: int | None) -> dict:
        try:
            result = self.groq.complete(
                system, prompt, schema=schema, temperature=temperature,
                max_tokens=max_output_tokens or self.cfg.max_output_tokens)
        except GroqError as exc:
            # خطأ Groq لازم يبقى من عيلة LLMError عشان البايبلاين يتعامل معاه
            # زي أي مزود تاني، مش استثناء غريب يسقط التشغيل.
            if exc.status == 429:
                raise RateLimited(str(exc), scope="minute") from exc
            if exc.status in (401, 402, 403, 404):
                raise ProviderUnavailable(str(exc), provider="groq",
                                          status=exc.status) from exc
            raise TransientError(str(exc)) from exc
        result["mode"] = "live"
        result["provider"] = "groq"
        return result


# ---------------------------------------------------------------- نداء المزوّدين
#
# تلات أشكال نداء بس، والباقي تفاصيل:
#   _openai_call    — OpenAI وكل اللي بيتكلم نفس لغته (DeepSeek، Grok، Qwen،
#                     Meta/Muse، OpenRouter، Groq)
#   _anthropic_call — Claude
#   _manus_call     — مهام غير متزامنة (task.create ثم task.detail ثم task.listMessages)
#
# كلهم بيرجّعوا نفس شكل رد LLM.complete، فالصفحة والتسليم مش بيفرقوا.


def _raise_for_status(code: int, detail: str, provider: str = "",
                      retry_after: float | None = None) -> None:
    """بيحوّل كود HTTP لاستثناء السلّم بيفهمه. دايمًا بيرفع."""
    name = (PROVIDERS.get(provider) or {}).get("name_ar", provider or "المزوّد")
    if code == 429:
        scope = "day" if (_is_daily_cap(detail) or (retry_after or 0) > 3600) else "minute"
        raise RateLimited(f"{name} مشغول أو سقفه خلص دلوقتي (429). {detail[:160]}",
                          scope=scope, retry_after=retry_after)
    if code == 400 and any(w in detail.lower() for w in
                           ("credit balance", "insufficient", "balance is too low",
                            "billing", "purchase credits")):
        # Anthropic بيرجع 400 لما الرصيد يخلص، مش 402. ده مزود واقف
        # بالرصيد مش غلطة طلب: السلّم يعدّيه والبديل يدخل مكان الموظف.
        raise ProviderUnavailable(
            f"رصيد {name} خلص (400 credit balance). السلّم هيكمّل على اللي بعده "
            f"ويدخل بديل مكان الموظف. {detail[:160]}",
            provider=provider, status=code)
    if code == 402:
        raise ProviderUnavailable(
            f"رصيد {name} المجاني خلص (402). السلّم هيكمّل على اللي بعده. {detail[:160]}",
            provider=provider, status=code)
    if code in (401, 403):
        low = detail.lower()
        if "revoked" in low:
            why = "المفتاح ملغي (revoked) — اتعمل مفتاح جديد والمحفوظ قديم"
        elif "invalid_api_key" in low or "invalid api key" in low:
            why = "المفتاح مش مقبول (invalid_api_key) — غالبًا منسوخ غلط أو من حساب تاني"
        else:
            why = "المفتاح مش مقبول أو الشبكة محظورة على المجاني"
        raise ProviderUnavailable(
            f"{why} عند {name} ({code}). {detail[:200]}",
            provider=provider, status=code)
    if code == 404:
        raise ProviderUnavailable(
            f"الموديل مش موجود عند {name} (404). {detail[:160]}",
            provider=provider, status=code)
    if code in (500, 502, 503, 504):
        raise TransientError(f"{name} واقع دلوقتي ({code}). {detail[:160]}")
    raise LLMError(f"{name} رجّع خطأ ({code}). {detail[:240]}")


def _http_json(url: str, payload: dict | None, headers: dict, method: str = "POST",
               timeout: int = 90, provider: str = "") -> dict:
    """نداء HTTP واحد: بيرفع أخطاء عربية مفهومة بدل traceback."""
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", "replace")[:400]
        except Exception:  # noqa: BLE001
            pass
        retry_after = None
        header = (exc.headers or {}).get("Retry-After") if exc.headers else None
        if header:
            try:
                retry_after = float(header)
            except (TypeError, ValueError):
                retry_after = None
        _raise_for_status(exc.code, detail, provider, retry_after)
    except urllib.error.URLError as exc:
        raise TransientError(f"مفيش اتصال بالمزوّد. {exc.reason}") from exc
    except TimeoutError as exc:
        raise TransientError("المزوّد خد وقت أطول من المسموح. جرّب تاني.") from exc
    if not raw.strip():
        return {}
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise TransientError(f"المزوّد رجّع رد مش JSON. بداية الرد: {raw[:120]}") from exc
    return data if isinstance(data, dict) else {}


def _error_in_body(data: dict, provider: str) -> None:
    """فيه مزوّدين بيرجعوا 200 وجوّه الرد error (زي OpenRouter وقت الزحمة).
    ده خطأ حقيقي مش رد فاضي، فلازم يتصنف زيه زي كود HTTP."""
    error = data.get("error")
    if not error:
        return
    if isinstance(error, dict):
        code = error.get("code") or error.get("status") or 0
        message = str(error.get("message") or error)[:240]
        try:
            code = int(code)
        except (TypeError, ValueError):
            code = 0
    else:
        code, message = 0, str(error)[:240]
    if code:
        _raise_for_status(code, message, provider)
    raise TransientError(f"المزوّد رجّع خطأ في الرد: {message}")


def _openai_call(base: str, key: str, model: str, system: str, prompt: str,
                 schema: dict | None, temperature: float, max_tokens: int,
                 extra_headers: dict | None = None, provider: str = "",
                 reasoning: bool = False) -> dict:
    url = base.rstrip("/") + "/chat/completions"
    # موديلات التفكير بتصرف التوكنز في التفكير قبل أول حرف من الرد: سقف صغير
    # (زي ١٢٠ في اختبار الدخان أو ٣٢٠ في خطوات داخلية) بيرجع content فاضي.
    tokens = max(int(max_tokens or 0), REASONING_MIN_TOKENS) if reasoning else int(max_tokens or 0)
    headers = {"Content-Type": "application/json", "Authorization": "Bearer " + key}
    headers.update(extra_headers or {})
    for attempt in range(2):
        payload = {
            "model": model,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": prompt}],
            "temperature": temperature,
            "max_tokens": tokens,
        }
        if schema:
            payload["response_format"] = {"type": "json_object"}
        try:
            data = _http_json(url, payload, headers, provider=provider)
        except LLMError as exc:
            msg = str(exc)
            # بوابات متوافقة مع OpenAI بترفض response_format أحيانًا (400):
            # نعيد من غيره مرة واحدة، والـJSON بيستخرج من النص نفسه.
            if schema and "response_format" in payload and (
                    "400" in msg or "response_format" in msg):
                payload.pop("response_format", None)
                data = _http_json(url, payload, headers, provider=provider)
            elif "max_tokens" in msg and "max_completion_tokens" in msg:
                # موديلات OpenAI الجديدة بترفض max_tokens وبتحتاج
                # max_completion_tokens. من غير كده الخطوة بتفشل بـ0 توكن في
                # كل جولة، والتعديل بيضيع والبوابة ما بتعديش.
                payload.pop("max_tokens", None)
                payload["max_completion_tokens"] = tokens
                data = _http_json(url, payload, headers, provider=provider)
            elif "400" in msg and "temperature" in msg:
                payload.pop("temperature", None)
                data = _http_json(url, payload, headers, provider=provider)
            else:
                raise
        _error_in_body(data, provider)
        choices = data.get("choices") or []
        if not choices:
            raise TransientError(f"{model} مارجّعش أي نتيجة.")
        message = choices[0].get("message") or {}
        content = message.get("content")
        if isinstance(content, list):
            text = "".join(str(part.get("text", "")) for part in content
                           if isinstance(part, dict))
        else:
            text = str(content or "")
        text = text.strip()
        # التفكير بييجي في reasoning_content (أو reasoning عند بعضهم). هو مش
        # الرد نفسه، فمابنعرضوش كإجابة: وجوده مع content فاضي معناه السقف
        # خلص في التفكير، فنعيد مرة واحدة بسقف أكبر قبل ما نستسلم للسلّم.
        thinking = str(message.get("reasoning_content") or message.get("reasoning") or "")
        finish = str(choices[0].get("finish_reason") or "")
        if text:
            parsed = _parse_json_reply(text, finish) if schema else None
            usage = data.get("usage") or {}
            return {
                "text": text,
                "json": parsed,
                "in": int(usage.get("prompt_tokens") or estimate_tokens(system + prompt)),
                "out": int(usage.get("completion_tokens")
                           or estimate_tokens(text + thinking)),
                "mode": "live",
                "model": model,
                "provider": provider,
            }
        if attempt == 0 and (thinking or finish in ("length", "MAX_TOKENS")):
            tokens = min(max(tokens * 2, 2048), 4096)
            continue
        raise TransientError(
            f"{model} رجّع نص فاضي (السبب: {finish or 'مش معروف'}"
            f"{'، والتفكير أكل السقف' if thinking else ''}).")
    raise TransientError(f"{model} رجّع نص فاضي.")  # مش المفروض نوصل هنا


def _anthropic_call(base: str, key: str, model: str, system: str, prompt: str,
                    schema: dict | None, temperature: float, max_tokens: int,
                    provider: str = "anthropic") -> dict:
    url = base.rstrip("/") + "/messages"
    if schema:
        system = system + "\n\nردّك JSON صالح لوحده، من غير أي كلام خارجه."
    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "system": system,
        "messages": [{"role": "user", "content": prompt}],
    }
    headers = {"Content-Type": "application/json", "x-api-key": key,
               "anthropic-version": "2023-06-01"}
    data = _http_json(url, payload, headers, provider=provider)
    _error_in_body(data, provider)
    blocks = data.get("content") or []
    text = "".join(str(block.get("text") or "") for block in blocks if isinstance(block, dict)).strip()
    if not text:
        raise TransientError(
            f"{model} رجّع نص فاضي (السبب: {data.get('stop_reason') or 'مش معروف'}).")
    parsed = _parse_json_reply(text, str(data.get("stop_reason") or "")) if schema else None
    usage = data.get("usage") or {}
    return {
        "text": text,
        "json": parsed,
        "in": int(usage.get("input_tokens") or estimate_tokens(system + prompt)),
        "out": int(usage.get("output_tokens") or estimate_tokens(text)),
        "mode": "live",
        "model": model,
        "provider": provider,
    }


def _manus_text(data) -> str:
    """أطول نص في رد Manus. الشكل بيختلف بين النسخ، فبندوّر بدل ما نفترض."""
    best = ""

    def walk(node):
        nonlocal best
        if isinstance(node, dict):
            for key, value in node.items():
                if key in ("text", "output", "result") and isinstance(value, str) and len(value) > len(best):
                    best = value
                else:
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(data)
    return best.strip()


def _manus_call(base: str, key: str, system: str, prompt: str, max_tokens: int,
                timeout_s: int = 180, schema: dict | None = None) -> dict:
    """مهمة Manus كاملة: إنشاء ثم انتظار ثم قراءة الرسائل.

    ملاحظة صريحة: ده مسار مهام مش موديل محادثة، فبطيء (دقايق) وبيستهلك كريدت.
    """
    root = base.rstrip("/")
    headers = {"Content-Type": "application/json", "x-manus-api-key": key}
    if schema:
        system = system + "\n\nردّك JSON صالح لوحده، من غير أي كلام خارجه."
    created = _http_json(root + "/v2/task.create", {
        "message": {"content": [{"type": "text",
                                 "text": system + "\n\n" + prompt,
                                 "visibility": "visible"}]},
    }, headers, provider="manus")
    task = created.get("task") or {}
    task_id = str(task.get("id") or created.get("task_id") or "").strip()
    if not task_id:
        raise LLMError("Manus مارجّعش رقم مهمة، فمش ممكن نستنى النتيجة.")
    status = str(task.get("status") or "running")
    deadline = time.monotonic() + timeout_s
    while status in ("running", "pending", "waiting", "created", "queued"):
        if time.monotonic() >= deadline:
            break
        time.sleep(5)
        detail = _http_json(root + "/v2/task.detail?task_id=" + urllib.parse.quote(task_id),
                            None, headers, method="GET", provider="manus")
        status = str((detail.get("task") or {}).get("status") or status)
    if status not in ("completed", "stopped", "failed", "error"):
        raise TransientError(f"مهمة Manus لسه شغالة بعد {timeout_s} ثانية (الحالة: {status}).")
    if status in ("failed", "error"):
        raise LLMError("مهمة Manus فشلت.")
    messages = _http_json(root + "/v2/task.listMessages?task_id=" + urllib.parse.quote(task_id),
                          None, headers, method="GET", provider="manus")
    text = _manus_text(messages)
    if not text:
        raise LLMError("مهمة Manus خلصت بس مفيش نص في ردها.")
    return {
        "text": text,
        "json": _parse_json_reply(text) if schema else None,
        "in": estimate_tokens(system + prompt),
        "out": min(estimate_tokens(text), max_tokens),
        "mode": "live",
        "model": "manus-task:" + task_id,
        "provider": "manus",
    }
