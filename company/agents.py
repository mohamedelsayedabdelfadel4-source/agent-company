"""كل وكيل = دالة واحدة: بتاخد مهمة وبترجع نتيجة.

عشان تعيّن موظف جديد: اكتب دالة هنا، وضيفها في REGISTRY، وخلّي hired=True في seats.py.
"""
from __future__ import annotations

import json
import re

from .config import ROOT
from .llm import InvalidJSON, LLMError
from . import hr_system, vowly_pack
from .playbooks import playbook, rules_block
from .seats import DEPARTMENTS, SEAT_BY_ID
from .talent import CATALOG_BY_ID, hr_brief, recruit as talent_recruit, place as talent_place

# ---------------------------------------------------------------- أدوات مساعدة

def _extra(key: str) -> str:
    """تعليمات معتمدة من محمد بتحقن في الوظيفة (من المراجعة اليومية)."""
    path = ROOT / "data" / "prompts.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    items = data.get(key) or []
    if not isinstance(items, list) or not items:
        return ""
    lines = [str(x).strip() for x in items if str(x).strip()][-5:]
    if not lines:
        return ""
    return "\n\nتعليمات معتمدة من المالك:\n" + "\n".join("- " + line for line in lines)

def _json_block(text: str) -> dict:
    """بيستخرج أول JSON object من رد الموديل، حتى لو حاطه في ```."""
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?", "", text).strip()
    text = re.sub(r"```$", "", text).strip()
    start = text.find("{")
    if start == -1:
        raise ValueError("مفيش JSON في الرد")
    depth = 0
    in_str = False
    escape = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_str:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return json.loads(text[start:i + 1])
    raise ValueError("JSON ناقص")


# ---------------------------------------------------------------- مخططات المخرجات
# الـAPI بيرجّع JSON بالشكل ده بالظبط، فمفيش تحليل نصي باليد.

DEPT_IDS = [d["id"] for d in DEPARTMENTS]

ORCH_SCHEMA = {
    "type": "object",
    "properties": {
        "goal": {"type": "string"},
        "tasks": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "brief": {"type": "string"},
                    "dept": {"type": "string", "enum": DEPT_IDS},
                },
                "required": ["title", "brief", "dept"],
            },
        },
    },
    "required": ["goal", "tasks"],
}

WRITER_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "body": {"type": "string"},
        "notes": {"type": "string"},
    },
    "required": ["title", "body"],
}

REVIEW_SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["pass", "revise"]},
        "score": {"type": "integer"},
        "notes": {"type": "string"},
    },
    "required": ["verdict", "score", "notes"],
}

UPDATER_SCHEMA = {
    "type": "object",
    "properties": {
        "proposals": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "why": {"type": "string"},
                    "body": {"type": "string"},
                },
                "required": ["title", "why", "body"],
            },
        },
    },
    "required": ["proposals"],
}

DAILY_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "kind": {"type": "string", "enum": ["prompt_fix", "extra_step", "tool", "model", "new_seat"]},
        "target": {"type": "string"},
        "body": {"type": "string"},
        "why": {"type": "string"},
    },
    "required": ["title", "kind", "target", "body", "why"],
}


def _live(llm) -> bool:
    return getattr(llm, "mode", "dry") != "dry"


def _safe_json(text: str, fallback):
    try:
        return _json_block(text)
    except (ValueError, json.JSONDecodeError):
        return fallback() if callable(fallback) else fallback


def _clean_list(value, limit=4) -> list[str]:
    if not isinstance(value, list):
        return []
    out = []
    for item in value:
        if isinstance(item, str) and item.strip():
            out.append(item.strip())
        if len(out) >= limit:
            break
    return out


# ---------------------------------------------------------------- مدير المشاريع

PRODUCT_CONTEXT = (
    "الشركة دي شركة شغل رقمي صغيرة. "
    "أول عميل عندها ڤاولي (موقع دعوات فرح إلكترونية)، وفي شغل تاني بيتيجي من برّه. "
    "الطلب هو اللي بيحدد القسم. "
)

# الموظف بيعرف قسمه بس — الأقسام التانية مش من شغله.
ISOLATION = (
    "شغلك بيوصلك من مدير قسمك، والتسليم بيرجع له. "
    "متعرفش حاجة عن أقسام تانية وملكش تعامل مباشر معاها، "
    "ولو محتاج حاجة من برّه قسمك اكتبها في التسليم كطلب لمديرك. "
)

ORCH_SYSTEM = (
    "انت مدير مشاريع في شركة وكلاء ذكاء اصطناعي صغيرة. "
    + PRODUCT_CONTEXT +
    "انت القناة الوحيدة بين المالك والأقسام: الأقسام ملهاش تعامل مباشر مع بعض، "
    "وأي حاجة بين قسمين بتمرّ منك أو من بوابة الجودة أو من المالك. "
    "بتاخد طلب المالك (محمد) وتقسّمه لمهام صغيرة (من ٣ لـ ٨) على أقسام مختلفة "
    "كل ما الشغل يسمح، عشان موظفين أكتر يشتغلوا بالتوازي بدل ما الشركة تقعد فاضية. "
    "المهام لازم تكون محددة وقابلة للتنفيذ، ومتكررش نفس الشغل. "
    "وكل مهمة بتتحدد لها قسم واحد من الأقسام دي بالظبط: "
    + ", ".join(f"{d['id']} ({d['name']})" for d in DEPARTMENTS) + ". "
    + rules_block("orchestrator") + " "
    "ممنوع تحط بيانات عميل حقيقية في المهام أو البريفات: أسماء أولى وتاريخ وقاعة وهمية بس. "
    "القسم بيحدد الموظفين اللي هيشتغلوا على المهمة، فاختاره على قد نوع الشغل. "
    "ردّك JSON فقط، من غير أي كلام قبله أو بعده، بالشكل ده: "
    '{"goal": "الهدف في سطر", "tasks": [{"title": "عنوان قصير", "brief": "تفصيل المهمة", '
    '"dept": "templates"}]}'
)

ORCH_DRY_GOAL = "تنفيذ طلب المالك وتسليمه جاهز للمراجعة"


DEPT_KEYWORDS = [
    ("sales", ("مبيعات", "اشتري", "اشترى", "عرض سعر", "تفاوض", "اعتراض", "عميل محتمل",
               "متابعة عميل", "متابعة العملاء", "يقفل الطلب", "تحويل لطلب")),
    ("finance", ("فلوس", "مصروف", "مصاريف", "إيراد", "ايراد", "فاتورة", "فواتير", "هامش",
                 "تكلفة", "محاسبة", "كشف حساب", "صافي الربح")),
    ("support", ("دعم", "شكوى", "شكاوي", "شكاوى", "استرجاع", "استبدال", "خدمة العملاء",
                 "رد على عميل", "العميل", "مشكلة العميل", "بعد البيع", "أسئلة وأجوبة", "أسئلة متكررة", "إجابات جاهزة")),
    ("product", ("فيدباك", "ملاحظات العملاء", "أولويات", "اولويات", "خريطة الطريق",
                 "ميزة جديدة", "ميزات", "أول تجربة", "اول تجربة", "تجربة المستخدم",
                 "مسار الطلب")),
    ("qa", ("اختبار", "راجع", "مراجعة", "جودة", "خطأ", "أخطاء", "اتجاه", "rtl", "تدقيق",
            "قيس", "قياس", "٣٦٠", "360", "٣٩٠", "390", "بكسل", "موبايل", "تليفون", "أمان", "امان",
            "ثغرة", "مفتاح")),
    ("engineering", ("كود", "برنامج", "سيرفر", "تطبيق", "api", "worker", "نشر", "ديبلوي",
                     "باج", "لاج", "بطء", "سرعة", "أتمتة", "اتمته", "قاعدة بيانات",
                     "صفحة", "أوردر", "وركر")),
    ("marketing", ("ريل", "ريلز", "بوست", "ستوري", "كاروسيل", "كابشن", "إعلان", "اعلان",
                   "تسويق", "حملة", "واتساب", "ليدر", "عميل", "ترويج", "سوشيال")),
    ("research", ("بحث", "ابحث", "منافس", "منافسين", "سعر", "أسعار", "اسعار", "مصدر", "مصادر",
                  "حقوق", "ترخيص", "ترند", "سوق")),
    ("media", ("فيديو", "مونتاج", "صوت", "موسيقى", "لقطة", "لقطات", "تصوير", "بودكاست")),
    ("design", ("تصميم", "شعار", "لوجو", "هوية", "ألوان", "الوان", "خط", "بوستر", "خلفية",
                "خلفيات", "واجهة", "حركة", "صورة", "صور", "قالب", "قوالب")),
]

# القسم الافتراضي لو الكلام مافيهوش كلمة تدل على قسم.
DEFAULT_DEPT = "design"


def guess_dept(text: str) -> str:
    """تخمين القسم من كلام الطلب — بيستخدم في وضع التجربة ولو الموديل سكت."""
    low = (text or "").lower()
    for dept, words in DEPT_KEYWORDS:
        for word in words:
            if word in low:
                return dept
    return DEFAULT_DEPT


DRY_SPLIT = {
    "sales": ("الرد والعرض", "المتابعة والقياس"),
    "support": ("حل المشكلة", "الرد الجاهز والمتابعة"),
    "finance": ("الأرقام والمصادر", "الخلاصة والهامش"),
    "product": ("الملاحظات والتكرار", "التغيير المقترح ومقياسه"),
    "design": ("الاتجاه البصري", "التفاصيل والمقاسات"),
    "engineering": ("التعديل في الكود", "خطوة النشر والرجوع"),
    "qa": ("القياس بالأرقام", "اللغة والاتجاه"),
    "marketing": ("الزاوية والكابشن", "الخطة والقياس"),
    "media": ("السكريبت واللقطات", "الصوت والمقاسات"),
    "research": ("جمع المصادر", "المقارنة والخلاصة"),
    "management": ("تقسيم الشغل", "متابعة التسليم"),
}


def _dry_orchestrator(request: str) -> dict:
    short = request.strip().rstrip(".")
    if len(short) > 90:
        short = short[:90] + "…"
    dept = guess_dept(request)
    first, second = DRY_SPLIT.get(dept, DRY_SPLIT[DEFAULT_DEPT])
    return {
        "goal": f"تنفيذ الطلب: {short}",
        "tasks": [
            {"title": first, "dept": dept,
             "brief": f"نفّذ الجزء الأساسي من الطلب: {request}"},
            {"title": second, "dept": dept,
             "brief": f"كمّل الجزء التاني من نفس الطلب، وسلّمه في نقاط قصيرة: {request}"},
        ],
    }


def orchestrator(llm, request: str) -> dict:
    prompt = f"طلب المالك:\n{request}\n\nقسّم الطلب لمهام. مفيش أي كلام خارج JSON."
    out = llm.complete(
        "orchestrator", ORCH_SYSTEM + _extra("orchestrator"), prompt,
        dry_fn=lambda: json.dumps(_dry_orchestrator(request), ensure_ascii=False),
        temperature=0.3, max_output_tokens=1200, schema=ORCH_SCHEMA,
    )
    data = out.get("json") or _safe_json(out["text"], lambda: _dry_orchestrator(request))
    tasks = []
    for item in (data.get("tasks") or [])[:12]:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip() or "مهمة"
        brief = str(item.get("brief") or "").strip() or title
        dept = str(item.get("dept") or "").strip()
        if dept not in DEPT_IDS:
            dept = guess_dept(title + " " + brief)
        tasks.append({"title": title[:80], "brief": brief[:800], "dept": dept})
    if not tasks:
        tasks = _dry_orchestrator(request)["tasks"]
    goal = str(data.get("goal") or ORCH_DRY_GOAL).strip()
    return {"data": {"goal": goal, "tasks": tasks}, "raw": out["text"],
            "summary": f"قسّم الطلب لـ {len(tasks)} مهام", "usage": out}


# ---------------------------------------------------------------- الكاتب

# قاعدة التقسيم (محمد، ٢٨ ديسمبر): كل جزء في فولدر، وكل مسؤولية في ملف صغير.
# التسليم بيتقسم ملفات على العناوين، فالعنوان مش زينة — هو اللي بيحدد الملف.
# لو اتمسحت من هنا، الأجزاء هترجع ملف واحد ضخم في التشغيل الحقيقي.
PARTS_RULE = (
    "قسّم تسليمك بعناوين «## » واضحة: كل عنوان مسؤولية واحدة في ٣ لـ ٨ سطور، "
    "وممنوع تسليم من غير عناوين فرعية. لو التسليم كود أو ملفات مشروع، حط كل ملف "
    "في بلوك لوحده بالشكل ده: [[file: المسار]] … [[/file]]. "
)

WRITER_SYSTEM = (
    "انت كاتب محتوى في شركة وكلاء صغيرة، وڤاولي أول عميل عندها. بتكتب بالعربي المصري الواضح والبسيط. "
    "التزم بالمهمة بالظبط، بلا حشو وبلا مقدمات. استخدم عناوين قصيرة ونقاط عملية. "
    "لو المهمة محتاجة أرقام أو أمثلة، حطها من اللي محمد حدده، ومتخترعش سعر ولا موعد. "
    "مفيش أي كلام عن نفسك أو عن كونك موديل. "
    "ممنوع أي بيانات عميل حقيقية (اسم كامل، موبايل، إيميل، عنوان) — "
    "الأمثلة بأسماء أولى وتاريخ وقاعة وهمية. "
    + PARTS_RULE
    + rules_block("copywriter")
)


def _short_topic(request: str) -> str:
    """عنوان قصير من طلب محمد، من غير أفعال الأمر."""
    text = request.strip().splitlines()[0] if request.strip() else "تسليم"
    for verb in ("اكتب لي ", "اكتبلى ", "اكتب ", "اعمل لي ", "اعملي ", "اعمل ", "جهّز ", "لخّص ", "اقترح "):
        if text.startswith(verb):
            text = text[len(verb):]
            break
    text = text.strip().rstrip(".؟!").strip()
    return (text[:70] + "…") if len(text) > 70 else (text or "تسليم")


DRY_PLAYBOOK = {
    "sales": [
        "رد بسعر وعرض واضحين، من غير لف ومن غير وعود.",
        "اعتراض متوقع ورد جاهز عليه.",
        "خطوة واحدة واضحة يعملها العميل.",
        "متابعة بتاريخ ونتيجة، مش وعد بالمتابعة.",
    ],
    "support": [
        "المشكلة في سطر، والسبب المحتمل معاها.",
        "خطوات مرقّمة بلطف ومن غير مصطلحات.",
        "الجزء اللي محتاج فريق تاني متحدد.",
        "سؤال إقفال: اتحلت ولا محتاجة حاجة تانية؟",
    ],
    "finance": [
        "كل مبلغ معاه مصدره وتاريخه.",
        "إيراد ومصروف وصافي في جدول واحد.",
        "الهامش لكل طلب، مش إجمالي بس.",
        "المبالغ غير المطابقة معلّمة، مش مدموجة في الإجمالي.",
    ],
    "product": [
        "الملاحظات من كل قناة، وكل واحدة بمصدرها.",
        "التكرار هو اللي يحدد الأولوية، مش رأي واحد.",
        "تغيير واحد بدليل، مش قائمة شكاوى.",
        "مقياس يقول التغيير نجح ولا لأ.",
    ],
    "design": [
        "ابدأ بالمقاس الصغير: ٣٦٠ بكسل الأول باللمس، وبعدين الديسكتوب.",
        "تباين واضح ومقروء، ومفيش لونين قريبين من بعض في نفس النص.",
        "صور حقيقية لو موجودة، مش أشكال مرسومة بالكود.",
        "كل شاشة ليها هدف واحد، ومفيش زرارين بيعملوا نفس الحاجة.",
    ],
    "engineering": [
        "نسخة من اللي شغال قبل أي تغيير، ورقم النسخة مكتوب.",
        "النشر من الشجرة الصح، ومفيش تعديل بإيد على اللي منشور.",
        "قياس بعد النشر على الرابط الحقيقي، مش على اللاب بس.",
        "خطوة الرجوع معروفة قبل ما نبدأ.",
    ],
    "qa": [
        "قيس بالأرقام: مكان العنصر، والمسافة، وترتيب الأرقام في السطر.",
        "كل نتيجة معاها سكرين شوت أو رقم قياس — مفيش «شغال» من غير دليل.",
        "افتح على ٣٦٠×٧٤٠ بلمس على تليفون حقيقي قبل ما تقول تم.",
        "اتجاه RTL بيتشاف في الأرقام والشرطة والأقواس، مش في الكلام بس.",
        "أي مفتاح أو سر بيتأكد إنه مش في ملف بيتنشر.",
    ],
    "marketing": [
        "الهوك في أول ٣ ثواني، وبعده الفايدة، وبعدين الطلب.",
        "لقطات حقيقية من الشغل نفسه، مش وصف ليه.",
        "الكابشن بالعربي المصري، وفيه سؤال واحد بيرد عليه القارئ.",
        "أي سعر أو عرض بيتكتب زي ما محمد حدده بالظبط.",
    ],
    "media": [
        "تسجيل شاشة حقيقي، وإيقاع سريع من غير لقطات زيادة.",
        "الصوت نظيف والمستويات مضبوطة، والكلام مفهوم من أول مرة.",
        "مقاسات النشر جاهزة، ومعاها نسخة رأسية للموبايل.",
        "أي موسيقى أو صورة معاها مصدرها وترخيصها.",
    ],
    "research": [
        "كل رقم معاه مصدره وتاريخه، ومفيش تخمين.",
        "المقارنة بالسعر واللي بيدخل في العرض، مش بالشكل.",
        "الحقوق والترخيص بيتكتبوا صريحين قبل أي استخدام.",
        "أي اقتراح بيتكتب كفكرة محتاجة تحقق.",
    ],
    "management": [
        "المهمة تتقسم لحد ما كل جزء ينفع حد ينفذه لوحده.",
        "كل مهمة ليها قسم واحد مسؤول عنها.",
        "القرارات اللي محتاجة محمد تتجمع في آخر التسليم، مش وسط الكلام.",
        "التسليم بيتكتب عشان يتقرا في دقيقة.",
    ],
}
DRY_DEFAULT_POINTS = DRY_PLAYBOOK[DEFAULT_DEPT]


def _dry_writer(brief: str, request: str, feedback: str | None) -> str:
    topic = _short_topic(request)
    points = DRY_PLAYBOOK.get(guess_dept(request), DRY_DEFAULT_POINTS)[:3]
    lines = [f"# {topic}", ""]
    if feedback:
        lines += [f"> عدّلت النسخة دي حسب ملاحظات بوابة الجودة: {feedback.strip()[:200]}", ""]
    lines += ["## الخلاصة في سطر",
              "تسليم مباشر بيغطي الطلب من غير لف، وجاهز محمد يستخدمه على طول.", "",
              "## اللي بيتنفذ"]
    lines += [f"{i}. {point}" for i, point in enumerate(points, 1)]
    lines += ["", "## اللي محتاج قرار محمد",
              "أي سعر أو نشر أو فلوس — مفيش حد بيقررها غيره.", "",
              "---",
              "_نسخة تجريبية: الشركة شغالة من غير مفتاح موديل، فالنص ده قالب محلي ثابت "
              "مش ناتج ذكاء اصطناعي. حط GEMINI_API_KEY في ملف .env عشان الكاتب يكتب فعلاً._"]
    return "\n".join(lines) + "\n"


def writer(llm, brief: str, request: str, feedback: str | None = None) -> dict:
    prompt = f"طلب المالك الأصلي:\n{str(request)[:1200]}\n\nالمهمة المطلوبة منك:\n{str(brief)[:800]}"  # سياق على قد المهمة
    if feedback:
        prompt += f"\n\nملاحظات بوابة الجودة على النسخة السابقة (لازم تتصلح):\n{feedback}"
    out = llm.complete(
        "writer", WRITER_SYSTEM + _extra("writer"), prompt,
        dry_fn=lambda: json.dumps({
            "title": _short_topic(request),
            "body": _dry_writer(brief, request, feedback),
            "notes": "نسخة تجريبية محلية" if llm.mode == "dry" else "",
        }, ensure_ascii=False),
        temperature=0.7, schema=WRITER_SCHEMA,
    )
    data = out.get("json") or {}
    text = (data.get("body") or out["text"]).strip()
    if data.get("title") and not text.lstrip().startswith("#"):
        text = "# " + str(data["title"]).strip() + "\n\n" + text
    return {"data": {"text": text}, "raw": text, "summary": brief[:80], "usage": out}


# ---------------------------------------------------------------- بوابة الجودة

REVIEW_SYSTEM = (
    "انت بوابة الجودة في شركة وكلاء. بتقارن التسليم بالطلب الأصلي وبالمهمة. "
    "ابدأ من «محتاج شغل»، ووافق (pass) بس لما يبقى فيه دليل مذكور في التسليم نفسه "
    "(رقم قياس، صورة، أو سطر سجل) إنه بيرد على الطلب وقابل للتنفيذ من غير خطوة ناقصة. ارفض أي سعر أو رقم أو موعد متخترع، وأي كلام فاضي أو وعود وهمية. "
    "غير كده ارفض (revise) واكتب ملاحظات محددة وقابلة للتنفيذ بموضعها. "
    "ارفض أي رقم أو سعر من غير لينك مصدر مقروء في نفس النص، واكتب: «رقم بلا مصدر». "
    "ارفض أي بيانات عميل حقيقية: اسم كامل، رقم موبايل، إيميل، أو عنوان — الأمثلة لازم "
    "تكون بأسماء أولى وتاريخ وقاعة وهمية. "
    + rules_block("reviewer") + " "
    "ردّك JSON فقط: "
    '{"verdict": "pass" أو "revise", "score": رقم من ٠ لـ ١٠, "notes": "ملاحظات قصيرة"}'
)


def _dry_review(request: str, text: str, round_no: int, task_title: str = "") -> dict:
    if "اقتراح" in task_title:
        ok = len(text) > 120
        return {"verdict": "pass" if ok else "revise", "score": 7 if ok else 4,
                "notes": "الاقتراحات واضحة ومكتوب معاها خطوات تحقق. متعتمدة كأفكار بس، "
                         "ومحتاجة قرار محمد وتجربة قبل أي استخدام." if ok
                else "الاقتراحات مختصرة زيادة ومحتاجة تفاصيل تحقق."}
    long_enough = len(text) > 200
    has_structure = text.count("#") >= 2
    if long_enough and has_structure and round_no >= 1:
        return {"verdict": "pass", "score": 8,
                "notes": "التسليم منظم وبيرد على الطلب. جاهز يتبعت، بس الأرقام محتاجة تأكيد من محمد."}
    return {"verdict": "revise", "score": 6,
            "notes": "النص قصير أو مش منظم كفاية. محتاج عنوان واضح وثلاث نقاط عملية وقفلة."}


def reviewer(llm, request: str, task_title: str, text: str, round_no: int = 0) -> dict:
    prompt = (
        f"طلب المالك:\n{request}\n\nالمهمة: {task_title}\n\nالتسليم المطلوب مراجعته:\n{text}\n\n"
        "قيّم التسليم. مفيش أي كلام خارج JSON."
    )
    out = llm.complete(
        "reviewer", REVIEW_SYSTEM + _extra("reviewer"), prompt,
        dry_fn=lambda: json.dumps(_dry_review(request, text, round_no, task_title), ensure_ascii=False),
        temperature=0.2, max_output_tokens=400, schema=REVIEW_SCHEMA,
    )
    data = out.get("json") or _safe_json(
        out["text"], lambda: ({"verdict": "revise", "score": 0,
                               "notes": "رد بوابة الجودة مش JSON صالح — التسليم محتاج مراجعة تانية."}
                              if _live(llm) else _dry_review(request, text, round_no, task_title)))
    verdict = str(data.get("verdict", "")).strip().lower()
    if verdict not in ("pass", "revise"):
        verdict = "pass" if data.get("score", 0) >= 7 else "revise"
    try:
        score = max(0, min(10, int(float(data.get("score", 0)))))
    except (TypeError, ValueError):
        score = 0
    notes = str(data.get("notes") or "").strip()[:600]
    return {"data": {"verdict": verdict, "score": score, "notes": notes},
            "raw": out["text"], "summary": f"{verdict} — {score}/10", "usage": out}


# ---------------------------------------------------------------- مراجعة الملفات (ملف ملف)
# قاعدة محمد (٢٨ ديسمبر ٢٠٢٦): «الملف بيتعمل له مراجعة كملف، مش للبرنامج كله على
# بعضه، وبعد ما بيتربطوا ببعض بيتعمل لهم مراجعة تاني».
# فالنداء هنا بياخد ملفات الجزء، وبيرجّع قرار لكل ملف لوحده بعينين مع بعض:
# Reality Checker (دليل مش انطباع) وEvidence Collector (دليل مذكور لكل قبول).
# نداء واحد لكل مجموعة ملفات عشان سقف التوكن — لكن القرار والدرجة والدليل لكل
# ملف لوحده، ومفيش قرار واحد للبرنامج كله.

FILE_REVIEW_SCHEMA = {
    "type": "object",
    "properties": {
        "files": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "reality": {
                        "type": "object",
                        "properties": {
                            "verdict": {"type": "string", "enum": ["pass", "revise"]},
                            "score": {"type": "integer"},
                            "notes": {"type": "string"},
                        },
                        "required": ["verdict", "notes"],
                    },
                    "evidence": {
                        "type": "object",
                        "properties": {
                            "verdict": {"type": "string", "enum": ["pass", "revise"]},
                            "items": {"type": "array", "items": {"type": "string"}},
                            "missing": {"type": "string"},
                        },
                        "required": ["verdict"],
                    },
                },
                "required": ["name", "reality", "evidence"],
            },
        },
        "part_notes": {"type": "string"},
    },
    "required": ["files"],
}

FILE_REVIEW_SYSTEM = (
    "انت مراجعة ملفات في شركة وكلاء، وبتشتغل بعينين مع بعض في نفس الوقت: "
    "Reality Checker: بتفترض إن الملف ناقص لحد ما تلاقي دليل مذكور، وبترفض بموضع محدد. "
    "Evidence Collector: لكل قبول لازم دليل مكتوب (رقم، سطر، عنوان، خطوة تكرار). "
    "بتراجع كل ملف لوحده، مش البرنامج كله: "
    "الملف اللي فيه أكتر من مسؤولية واحدة = revise (لازم يتقسم). "
    "الملف اللي مش بيرد على الجزء اللي هو فيه = revise. "
    "أي رقم أو سعر أو موعد من غير مصدر مقروء = revise واكتب «رقم بلا مصدر». "
    "أي بيانات عميل حقيقية = revise. "
    "متجاملش، ومفيش ملاحظة عامة زي «حسّن الشكل»: كل ملاحظة بموضعها في الملف. "
    + rules_block("reviewer") + " "
    "ردّك JSON فقط، ولكل ملف في المدخل قرار لوحده: "
    '{"files": [{"name": "اسم الملف", "reality": {"verdict": "pass" أو "revise", '
    '"score": من ٠ لـ ١٠, "notes": "ملاحظة بموضعها"}, '
    '"evidence": {"verdict": "pass" أو "revise", "items": ["الدليل المذكور"], '
    '"missing": "الدليل الناقص"}}], "part_notes": "سطر عن الجزء كله"}'
)


def _dry_file_review(files: list[dict]) -> dict:
    out = []
    for item in files:
        body = item.get("content") or ""
        lines = int(item.get("lines") or len(body.splitlines()))
        heads = body.count("\n## ")
        ok = lines >= 3 and bool(body.lstrip().startswith("#"))
        out.append({
            "name": item.get("name"),
            "reality": {
                "verdict": "pass" if ok else "revise",
                "score": 7 if ok else 4,
                "notes": (f"الملف مسؤولية واحدة ({lines} سطر) وفيه عنوان واضح." if ok
                          else "الملف قصير أو من غير عنوان — محتاج يتكتب من جديد."),
            },
            "evidence": {
                "verdict": "pass" if ok else "revise",
                "items": [f"حجم الملف: {lines} سطر", f"عناوين جوّاه: {heads}"],
                "missing": "" if ok else "محتوى كفاية للحكم",
            },
        })
    return {"files": out, "part_notes": "مراجعة في وضع التجربة (قالب محلي)."}


def file_review(llm, request: str, files: list[dict], part_title: str = "",
                max_chars: int = 600) -> dict:
    """مراجعة ملف ملف: Reality Checker + Evidence Collector في نداء واحد."""
    parts = [f"طلب المالك:\n{request}", f"الجزء: {part_title}", ""]
    for item in files[:8]:
        body = (item.get("content") or "").strip()
        if len(body) > max_chars:
            body = body[:max_chars] + "\n… (اتقصّر عشان سقف التوكن)"
        parts.append(f"--- ملف: {item.get('name')} ({item.get('lines')} سطر) ---")
        parts.append(body)
        parts.append("")
    parts.append("راجع كل ملف لوحده بالعينين، ومفيش أي كلام خارج JSON.")
    out = llm.complete(
        "reviewer", FILE_REVIEW_SYSTEM + _extra("reviewer"), "\n".join(parts),
        dry_fn=lambda: json.dumps(_dry_file_review(files), ensure_ascii=False),
        temperature=0.2, max_output_tokens=700, schema=FILE_REVIEW_SCHEMA,
    )
    data = out.get("json") or _safe_json(
        out["text"], lambda: ({"files": [], "part_notes": "رد مراجعة الملفات مش JSON صالح."}
                              if _live(llm) else _dry_file_review(files)))
    rows = data.get("files") if isinstance(data.get("files"), list) else []
    by_name = {str(r.get("name") or ""): r for r in rows if isinstance(r, dict)}
    result = []
    for index, item in enumerate(files[:8]):
        row = by_name.get(str(item.get("name"))) or (rows[index] if index < len(rows)
                                                      and isinstance(rows[index], dict) else {})
        reality = row.get("reality") if isinstance(row.get("reality"), dict) else {}
        evidence = row.get("evidence") if isinstance(row.get("evidence"), dict) else {}
        verdict = str(reality.get("verdict") or "").lower()
        if verdict not in ("pass", "revise"):
            verdict = "revise"
        ev_verdict = str(evidence.get("verdict") or "").lower()
        if ev_verdict not in ("pass", "revise"):
            ev_verdict = verdict
        try:
            score = max(0, min(10, int(float(reality.get("score", 0)))))
        except (TypeError, ValueError):
            score = 0
        result.append({
            "name": item.get("name"),
            "reality": {"verdict": verdict, "score": score,
                        "notes": str(reality.get("notes") or "").strip()[:400]},
            "evidence": {"verdict": ev_verdict,
                         "items": _clean_list(evidence.get("items"), 4),
                         "missing": str(evidence.get("missing") or "").strip()[:200]},
        })
    return {"data": {"files": result, "part_notes": str(data.get("part_notes") or "")[:300]},
            "raw": out["text"],
            "summary": f"مراجعة {len(result)} ملف — "
                       + ", ".join(f"{r['name']}: {r['reality']['verdict']}" for r in result)[:120],
            "usage": out}


INTEGRATION_SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["pass", "revise"]},
        "score": {"type": "integer"},
        "gaps": {"type": "array", "items": {"type": "string"}},
        "notes": {"type": "string"},
    },
    "required": ["verdict", "notes"],
}

INTEGRATION_SYSTEM = (
    "انت بوابة المراجعة التكاملية في شركة وكلاء: بتراجع المشروع بعد ما أجزاءه "
    "اتربطت ببعض. الأجزاء اتقسمت لملفات صغيرة، وكل ملف اتراجع لوحده — "
    "شغلك انت حاجة واحدة: هل المجموع بعد الربط بيرد على الطلب كامل؟ "
    "دور على: فجوة (حاجة في الطلب مفيش ليها جزء)، تعارض (جزء بيقول حاجة وجزء "
    "بيقول عكسها)، تكرار (نفس المسؤولية في جزئين)، وكسر في عقد الربط (جزء "
    "بياخد مخرجات مش موجودة). "
    "لو فيه أي واحدة من دول: revise واكتبها في gaps بموضعها (اسم الجزء والملف). "
    "لو الربط سليم والتغطية كاملة: pass. متجاملش ومتخترعش عيوب مش موجودة. "
    + rules_block("reviewer") + " "
    "ردّك JSON فقط: "
    '{"verdict": "pass" أو "revise", "score": من ٠ لـ ١٠, "gaps": ["الفجوة بموضعها"], '
    '"notes": "سطرين"}'
)


def _dry_integration(rows: list[dict], links: dict) -> dict:
    bad = [r for r in rows if r.get("verdict") == "block"]
    if bad:
        return {"verdict": "revise", "score": 4,
                "gaps": [f"{r.get('path')}: ملف موقوف" for r in bad],
                "notes": "فيه ملفات موقوفة، فالربط مش كامل."}
    return {"verdict": "pass", "score": 8, "gaps": [],
            "notes": (f"{len(rows)} ملف في {len((links or {}).get('order') or [])} جزء، "
                      "والعقد بينهم مكتوب ومتصل.")}


def integration_review(llm, request: str, goal: str, index_text: str, links: dict,
                       rows: list[dict], max_chars: int = 2600) -> dict:
    """المراجعة التانية: بعد ما الأجزاء تترابط، على المجموع."""
    table = "\n".join(f"- {r.get('path')}: {r.get('verdict')}" for r in rows[:40])
    index_text = (index_text or "")[:max_chars]
    prompt = (f"طلب المالك:\n{request}\n\nالهدف: {goal}\n\n"
              f"عقد الربط (LINKS.json):\n{json.dumps(links, ensure_ascii=False)[:1200]}\n\n"
              f"فهرس المشروع:\n{index_text}\n\n"
              f"قرار المراجعة لكل ملف:\n{table}\n\n"
              "راجع المجموع بعد الربط. مفيش أي كلام خارج JSON.")
    out = llm.complete(
        "reviewer", INTEGRATION_SYSTEM + _extra("reviewer"), prompt,
        dry_fn=lambda: json.dumps(_dry_integration(rows, links), ensure_ascii=False),
        temperature=0.2, max_output_tokens=500, schema=INTEGRATION_SCHEMA,
    )
    data = out.get("json") or _safe_json(
        out["text"], lambda: ({"verdict": "revise", "score": 0, "gaps": [],
                               "notes": "رد المراجعة التكاملية مش JSON صالح."}
                              if _live(llm) else _dry_integration(rows, links)))
    verdict = str(data.get("verdict") or "").lower()
    if verdict not in ("pass", "revise"):
        verdict = "revise"
    try:
        score = max(0, min(10, int(float(data.get("score", 0)))))
    except (TypeError, ValueError):
        score = 0
    return {"data": {"verdict": verdict, "score": score,
                     "gaps": _clean_list(data.get("gaps"), 6),
                     "notes": str(data.get("notes") or "").strip()[:400]},
            "raw": out["text"], "summary": f"تكامل: {verdict} — {score}/10",
            "usage": out}


def security_officer(report: dict) -> dict:
    """مسؤول الأمان بيمضي على تقرير الماسح: قرار بوابة، مش رأي ولا انطباع."""
    from .security import officer_verdict

    decision = officer_verdict(report or {})
    return {"data": {"verdict": decision["verdict"], "note": decision["note"]},
            "raw": decision["note"], "summary": f"أمن: {decision['verdict']}", "usage": {}}


# ---------------------------------------------------------------- المحدّث

UPDATER_SYSTEM = (
    "انت المحدّث في شركة وكلاء. بتقترح موديلات أو أدوات مجانية جديدة تنفع الشركة. "
    "قواعد صارمة: متقولش إنك جربت حاجة، ومتدّعيش معلومة مؤكدة عن سعر أو حد استخدام. "
    "كل اقتراح بيتكتب كفكرة محتاجة تحقّق، وبيتراجع قبل أي استخدام. "
    + rules_block("updater") + " "
    "ردّك JSON فقط: "
    '{"proposals": [{"title": "اسم الموديل أو الأداة", "why": "ليه تنفع الشركة", '
    '"body": "خطوات التحقق والتجربة قبل الاستخدام"}]}'
)


def _dry_updater() -> dict:
    return {"proposals": [
        {"title": "موديلات Flash-Lite المجانية من Google",
         "why": "أرخص وأسرع فئة في عيلة Gemini، مناسبة لمهام الوكلاء القصيرة.",
         "body": "التحقق: افتح صفحة الموديلات في Google AI Studio، شوف الموديلات المتاحة في الطبقة "
                 "المجانية، وجرّب واحد منهم على مهمة تجريبية قبل ما يتحط في .env."},
        {"title": "موديلات مفتوحة تشتغل على الجهاز (Ollama)",
         "why": "من غير تكلفة ولا إنترنت، وممكن تبقى خطة بديلة لو المفتاح خلص.",
         "body": "التحقق: نزّل Ollama على اللاب، جرّب موديل صغير على مهمة كتابة واحدة، وقارن الجودة "
                 "بالوقت والتوكن."},
        {"title": "أدوات تقييم جودة النصوص",
         "why": "بوابة الجودة محتاجة مقياس ثابت بدل الإحساس.",
         "body": "التحقق: اختار أداة مجانية، جرّبها على ٥ تسليمات معروفة، وشوف هل نتايجها متسقة."},
    ]}


def updater(llm) -> dict:
    out = llm.complete(
        "updater", UPDATER_SYSTEM + _extra("updater"),
        "اقترح ٣ حاجات جديدة تنفع الشركة دلوقتي، وكل واحدة معاها خطوات التحقق. JSON فقط.",
        dry_fn=lambda: json.dumps(_dry_updater(), ensure_ascii=False),
        temperature=0.8, max_output_tokens=800, schema=UPDATER_SCHEMA,
    )
    data = out.get("json") or _safe_json(out["text"], _dry_updater)
    proposals = []
    for item in (data.get("proposals") or [])[:3]:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        proposals.append({
            "title": title[:120],
            "why": str(item.get("why") or "").strip()[:500],
            "body": str(item.get("body") or "").strip()[:900],
        })
    if not proposals:
        proposals = _dry_updater()["proposals"]
    return {"data": {"proposals": proposals}, "raw": out["text"],
            "summary": f"اقترح {len(proposals)} حاجات", "usage": out}


# ---------------------------------------------------------------- مدير القسم

MANAGER_SCHEMA = {
    "type": "object",
    "properties": {
        "note": {"type": "string"},
        "assignments": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "seat_id": {"type": "string"},
                    "brief": {"type": "string"},
                },
                "required": ["seat_id", "brief"],
            },
        },
    },
    "required": ["assignments"],
}

MANAGER_SYSTEM = (
    "انت مدير القسم، وبتوزّع شغل قسمك على موظفينك. "
    "قواعد: كل موظف بياخد جزء محدد ومختلف عن التاني، ومفيش بريف مبهم. "
    "اختار الموظفين اللي تخصصهم يناسب المهمة فعلًا، والبريف يحدد المطلوب والزاوية. "
    "متزوّدش موظف من غير سبب، ومتكلّمش أي قسم تاني. "
    "ردّك JSON فقط: "
    '{"note": "سطر عن خطة التوزيع", "assignments": [{"seat_id": "معرّف الموظف", "brief": "بريفه"}]}'
)


def _dry_manager(seat: dict, task: dict, employees: list[dict], count: int) -> dict:
    picked = employees[:max(1, count)]
    out = []
    for index, emp in enumerate(picked):
        angle = ANGLES[index % len(ANGLES)][1]
        out.append({"seat_id": emp["id"],
                    "brief": f"{task.get('brief') or task.get('title')} — {angle}"})
    return {"note": f"{seat.get('name', 'مدير القسم')} وزّع المهمة على {len(out)} من القسم.",
            "assignments": out}


def dept_manager(llm, seat: dict, task: dict, request: str, employees: list[dict],
                 count: int = 3) -> dict:
    """المدير بيستلم المهمة من مدير المشاريع ويوزّعها على موظفين قسمه."""
    roster = "\n".join(f"- {e['id']}: {e['name']} — {e['role']}" for e in employees)
    prompt = (
        f"طلب المالك:\n{request}\n\nالمهمة اللي جاية لقسمك:\n"
        f"{task.get('title')}\n{task.get('brief')}\n\n"
        f"موظفين قسمك:\n{roster}\n\n"
        f"وزّع المهمة على {count} موظف بالكتير. JSON فقط."
    )
    out = llm.complete(
        "manager", MANAGER_SYSTEM + rules_block(str(seat.get("id") or "")) + _extra("manager"), prompt,
        dry_fn=lambda: json.dumps(_dry_manager(seat, task, employees, count), ensure_ascii=False),
        temperature=0.4, max_output_tokens=600, schema=MANAGER_SCHEMA, seat=seat,
    )
    data = out.get("json") or _safe_json(
        out["text"], lambda: _dry_manager(seat, task, employees, count))
    allowed = {e["id"]: e for e in employees}
    assignments: list[dict] = []
    seen: set[str] = set()
    for item in (data.get("assignments") or []):
        if not isinstance(item, dict):
            continue
        sid = str(item.get("seat_id") or "").strip()
        if sid not in allowed or sid in seen:
            continue
        seen.add(sid)
        brief = str(item.get("brief") or "").strip() or str(task.get("brief") or task.get("title") or "")
        assignments.append({"seat_id": sid, "brief": brief[:800]})
        if len(assignments) >= count:
            break
    if not assignments:
        assignments = _dry_manager(seat, task, employees, count)["assignments"]
    note = str(data.get("note") or "").strip()[:300]
    return {"data": {"assignments": assignments, "note": note}, "raw": out["text"],
            "summary": note or f"وزّع على {len(assignments)}", "usage": out}


# ---------------------------------------------------------------- مسؤول التوظيف

HR_SCHEMA = {
    "type": "object",
    "properties": {
        "proposals": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "candidate": {"type": "string"},
                    "title": {"type": "string"},
                    "dept": {"type": "string"},
                    "duty": {"type": "string"},
                    "why": {"type": "string"},
                    "verify": {"type": "string"},
                },
                "required": ["title", "dept", "duty", "why"],
            },
        },
    },
    "required": ["proposals"],
}

HR_SYSTEM = (
    "انت مسؤول التوظيف في شركة وكلاء صغيرة. شغلك الأساسي: البحث عن وكيل جديد "
    "وتوظيفه في المكان اللي يبدع فيه — القسم اللي محتاج قدرته فعلًا ومش عنده "
    "حد مسؤول عنها. "
    "مهمتك إنك تلاقي الفجوة الحقيقية في الشركة وتقترح كرسي جديد يسدها. "
    "قواعد صارمة: مفيش تعيين من غير دليل من مقاييس كرسي أو قسم في الملخص "
    "(خطوات، مهام فاشلة، درجات مرشحين) — اذكر الرقم اللي بيثبت الفجوة. "
    "مفيش كرسي مكرر لشغل موجود بالفعل. اقتراح واحد بس في المرة، وبيتراجع، "
    "ومحمد هو اللي بيوافق — انت عمرك ما بتضيف كرسي لوحدك. "
    "ردّك JSON فقط: "
    '{"proposals": [{"title": "اسم الكرسي", "dept": "قسم من الأقسام", '
    '"duty": "شغله في سطر", "why": "الفجوة والدليل عليها", "verify": "إزاي نتأكد إنه نجح"}]}'
)


def _dry_hr(digest: dict) -> dict:
    top = talent_recruit(limit=1)["candidates"]
    if top:
        cand = top[0]
        return {"proposals": [{
            "candidate": cand["id"],
            "title": cand["name"],
            "dept": cand["dept"],
            "duty": cand["duty"],
            "why": cand["reason"],
            "verify": f"بعد أسبوعين: هل شغل «{'، '.join(cand['fills'])}» بقى بيتعمل؟ "
                      f"لو لأ، الكرسي يتشال.",
        }]}
    depts = digest.get("departments") or []
    small = min(depts, key=lambda d: d.get("agents", 0)) if depts else {"id": "research", "name": "البحث"}
    return {"proposals": [{
        "title": "منسّق متابعة بعد التسليم",
        "dept": small.get("id") or "research",
        "duty": "يتابع التسليمات اللي طلعت من الشركة ويشوف بتتستخدم ولا لأ، ويرجع بالأرقام.",
        "why": f"قسم {small.get('name', 'البحث')} هو أقل قسم بعدد الموظفين "
               f"({small.get('agents', 0)} وكيل)، ومفيش كرسي متخصص في متابعة التسليم بعد خروجه. "
               f"الأرقام من ملخص السجل: {digest.get('runs_total', 0)} تشغيل، "
               f"{digest.get('steps_total', 0)} خطوة.",
        "verify": "بعد أسبوعين: هل فيه تسليمات اتاخد قرارها بناءً على متابعته؟ لو لأ، الكرسي يتشال.",
    }]}


def hr_proposals(llm, digest: dict) -> dict:
    brief = hr_brief()
    prompt = (
        "ملخص الشركة (أرقام من السجل):\n"
        + json.dumps(digest, ensure_ascii=False, indent=2)
        + (brief + "\n" if brief else "")
        + "\nاقترح كرسي واحد بس لو فيه فجوة حقيقية. JSON فقط."
    )
    out = llm.complete(
        "hr", HR_SYSTEM + rules_block("hr") + _extra("hr"), prompt,
        dry_fn=lambda: json.dumps(_dry_hr(digest), ensure_ascii=False),
        temperature=0.5, max_output_tokens=600, schema=HR_SCHEMA,
    )
    data = out.get("json") or _safe_json(out["text"], lambda: _dry_hr(digest))
    proposals = []
    for item in (data.get("proposals") or [])[:1]:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        dept = str(item.get("dept") or "").strip()
        if not title:
            continue
        # المرشح اللي الـHR اختاره من قاعدة المواهب: بناخد مكانه من التقييم نفسه
        picked = CATALOG_BY_ID.get(str(item.get("candidate") or "").strip())
        if picked:
            ranked = talent_recruit(limit=len(CATALOG_BY_ID))["all_candidates"]
            hit = next((c for c in ranked if c["id"] == picked["id"]), None)
            if hit:
                extra_why = str(item.get("why") or "").strip()
                why = hit["reason"] + (" " + extra_why if extra_why and extra_why != hit["reason"] else "")
                proposals.append({
                    "candidate": picked["id"],
                    "title": picked["name"],
                    "dept": hit["dept"],
                    "duty": picked["duty"],
                    "why": why[:600],
                    "verify": str(item.get("verify") or "").strip()[:400],
                })
                continue
        if dept not in DEPT_IDS:
            dept = talent_place(name=title, duty=str(item.get("duty") or ""))["dept"]
        proposals.append({
            "title": title[:120],
            "dept": dept,
            "duty": str(item.get("duty") or "").strip()[:400],
            "why": str(item.get("why") or "").strip()[:600],
            "verify": str(item.get("verify") or "").strip()[:400],
        })
    if not proposals:
        proposals = _dry_hr(digest)["proposals"]
    return {"data": {"proposals": proposals}, "raw": out["text"],
            "summary": proposals[0]["title"][:80], "usage": out}


# ---------------------------------------------------------------- الموظف المتخصص

# كل مرشح بياخد زاوية مختلفة، عشان التلاتة ما يطلعوش نفس الكلام
ANGLES = [
    ("الأساسيات", "ابدأ بالأساسي: أقصر طريق يوصل للطلب من غير لف. ركّز على اللي محمد هيستخدمه فورًا."),
    ("زاوية مختلفة", "هات زاوية مختلفة عن المتوقع: فكرة أو ترتيب محدش فكر فيه، بس يفضل قابل للتنفيذ."),
    ("دقة وتفاصيل", "ركّز على الدقة والتفاصيل: أرقام، خطوات، وشروط واضحة، وأي حاجة محتاجة تحقق."),
    ("إيجاز", "اختصر للضروري: أقل كلام وأكتر فايدة، من غير أي مقدمات."),
]

SPECIALIST_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "body": {"type": "string"},
        "notes": {"type": "string"},
    },
    "required": ["title", "body"],
}


def _seat_persona(seat: dict) -> str:
    dept = next((d["name"] for d in DEPARTMENTS if d["id"] == seat.get("dept")), "")
    if seat.get("manager"):
        lead = (f"انت {seat.get('name', 'مدير')} في شركة وكلاء صغيرة، ومسؤول عن قسم {dept} كله. "
                + PRODUCT_CONTEXT +
                f"شغلك بالظبط: {str(seat.get('duty', '')).rstrip('.')}. "
                "بتستلم شغل قسمك من مدير المشاريع، وتوزّعه على موظفين قسمك، وبتراجع "
                "تسليماتهم قبل ما تطلع من القسم. "
                "الأقسام التانية ملكش تعامل مباشر معاها: أي حاجة بينك وبينهم بتمرّ من "
                "مدير المشاريع أو بوابة الجودة أو المالك. ")
    else:
        lead = (f"انت {seat.get('name', 'موظف')}، {seat.get('role', '')} في قسم {dept} "
                "في شركة وكلاء صغيرة. "
                + PRODUCT_CONTEXT +
                f"شغلك بالظبط: {str(seat.get('duty', '')).rstrip('.')}. "
                + ISOLATION)
    # كل موظف فاهم نظام الشركة وحالته هو: ملخص قصير + سطر حالته.
    status = str(seat.get("hr_status") or "").strip()
    # ڤاولي على الشركة: الأقسام المعنية بتاخد ملخص ڤاولي والمنافسين،
    # وكل كرسي بيعرف صلاحياته.
    vowly = ""
    if seat.get("dept") in vowly_pack.VOWLY_DEPTS:
        vowly = vowly_pack.VOWLY_BRIEF + vowly_pack.COMPETITOR_BRIEF
    return (lead + vowly + vowly_pack.permissions_line(seat)
            + hr_system.SYSTEM_SUMMARY + " "
            + (status + " " if status else "")
            + rules_block(str(seat.get("id") or "")) + " ")


def _seat_style(seat: dict) -> str:
    """أسلوب الكرسي من دفتره — كل وكيل ليه أسلوبه، مش جملة واحدة للكل."""
    style = str(playbook(seat.get("id") or "").get("style") or "").strip()
    return f"أسلوبك في التسليم: {style} " if style else ""


def _dry_specialist(seat: dict, brief: str, request: str, variant: int) -> str:
    topic = _short_topic(request)
    angle_name, _ = ANGLES[(variant - 1) % len(ANGLES)]
    dept_id = seat.get("dept") or DEFAULT_DEPT
    dept = next((d["name"] for d in DEPARTMENTS if d["id"] == dept_id), "")
    points = DRY_PLAYBOOK.get(dept_id, DRY_DEFAULT_POINTS)
    start = (variant - 1) % len(points)
    picked = [points[(start + i) % len(points)] for i in range(3)]
    lines = [
        f"# {topic}", "",
        f"*مرشح {variant} — {seat.get('name', 'موظف')} ({dept}) · زاوية: {angle_name}*", "",
        "## الخلاصة في سطر",
        f"{seat.get('name', 'الموظف')} بياخد المهمة من زاوية «{angle_name}» ويسلّمها قابلة للتنفيذ.", "",
        "## المهمة زي ما هي",
        brief.strip()[:220], "",
        "## اللي بيتنفذ",
    ]
    lines += [f"{i}. {point}" for i, point in enumerate(picked, 1)]
    lines += ["", "## اللي محتاج قرار محمد",
              "أي سعر أو نشر على الحي أو فلوس — مفيش حد بيقررها غيره.", "",
              "_مرشح في وضع التجربة: قالب محلي من غير موديل._"]
    return "\n".join(lines) + "\n"


def specialist(llm, seat: dict, brief: str, request: str, variant: int = 1,
               lessons=None) -> dict:
    angle_name, angle_hint = ANGLES[(variant - 1) % len(ANGLES)]
    learned = ""
    if lessons is not None:
        learned = lessons.block(str(seat.get("id") or ""))
    system = (
        _seat_persona(seat).rstrip() + " "
        + _seat_style(seat) + " "
        + (learned + " " if learned else "")
        + "اكتب بالعربي المصري الواضح والبسيط، على قد المهمة بالظبط، بلا حشو وبلا مقدمات. "
        "مفيش أي كلام عن نفسك أو عن كونك موديل. متخترعش سعر ولا رقم ولا موعد — "
        "أي حاجة زي دي تتحط في «اللي محتاج قرار محمد». "
        + PARTS_RULE
        + f"الزاوية المطلوبة منك في النسخة دي: {angle_name} — {angle_hint}"
    )
    prompt = f"طلب المالك الأصلي:\n{request}\n\nالمهمة المطلوبة منك:\n{brief}"
    out = llm.complete(
        "writer", system + _extra("writer") + _extra("specialist") + _extra(str(seat.get("id") or "")), prompt,
        dry_fn=lambda: json.dumps({
            "title": _short_topic(request),
            "body": _dry_specialist(seat, brief, request, variant),
            "notes": f"مرشح {variant} — {seat.get('name', '')}",
        }, ensure_ascii=False),
        temperature=min(0.95, 0.45 + 0.2 * (variant - 1)), schema=SPECIALIST_SCHEMA,
        seat=seat,
    )
    data = out.get("json") or {}
    text = (data.get("body") or out["text"]).strip()
    if data.get("title") and not text.lstrip().startswith("#"):
        text = "# " + str(data["title"]).strip() + "\n\n" + text
    return {"data": {"text": text, "seat_id": seat.get("id", ""),
                     "seat_name": seat.get("name", ""), "role": seat.get("role", "")},
            "raw": text, "summary": f"{seat.get('name', '')}: {brief[:60]}", "usage": out}


# ---------------------------------------------------------------- الحكم بين المرشحين

JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "decision": {"type": "string", "enum": ["pick", "merge"]},
        "winner": {"type": "integer"},
        "scores": {"type": "array", "items": {"type": "integer"}},
        "reason": {"type": "string"},
        "merged_title": {"type": "string"},
        "merged_body": {"type": "string"},
    },
    "required": ["decision", "winner", "scores", "reason"],
}

# مخطّط أضيق لمحاولة الإعادة: مفيش كتابة، قرار ودرجات وسبب بس.
NARROW_JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "decision": {"type": "string", "enum": ["pick"]},
        "winner": {"type": "integer"},
        "scores": {"type": "array", "items": {"type": "integer"}},
        "reason": {"type": "string"},
    },
    "required": ["decision", "winner", "scores", "reason"],
}

NARROW_JUDGE_SYSTEM = (
    "انت بوابة الجودة والحكم في شركة وكلاء. مهمتك الوحيدة: تقيّم كل مرشح من ١٠ مقابل الطلب، "
    "وتختار الأحسن. متكتبش أي نص من التسليم، ومفيش أي كلام خارج الـJSON. "
    "لو مفيش دليل على رقم، متخترعش رقم. "
    + rules_block("reviewer") + " "
    "الشكل المطلوب بالحرف، من غير أي شرح خارجه: "
    '{"decision": "pick", "winner": رقم المرشح, "scores": [درجة كل مرشح], "reason": "سطرين"}'
)

JUDGE_SYSTEM = (
    "انت بوابة الجودة والحكم في شركة وكلاء. بيوصلك طلب المالك، والمهمة، وكل مرشح لوحده "
    "باسم الموظف اللي كتبه. مهمتك: تقيّم كل مرشح من ١٠ مقابل الطلب، وتختار الأحسن، "
    "أو تدمج أحسن أجزاء المرشحين في نسخة واحدة أحسن منهم كلهم. "
    "قواعد: مفيش مجاملة، والدرجة لازم تفرّق بينهم. المرشح اللي بيتنفذ بكرة بيفضل على اللي شكله حلو "
    "ومش قابل للتنفيذ. أي رقم أو سعر من غير لينك مصدر مقروء في نفس النص = صفر للمرشح ده، "
    "وقول في السبب: «رقم بلا مصدر». مفيش استثناء ومفيش تقدير. "
    "لو الدمج هيطلع أحسن، اكتب النسخة المدموجة كاملة. "
    "السبب لازم يقول بالظبط ليه اختارت ده وليه رفضت التانيين، ومعاه الدليل: رقم قياس، "
    "صورة، أو سطر من التسليم نفسه. مفيش درجة من غير دليل مذكور. "
    + rules_block("reviewer") + " "
    "ردّك JSON فقط: "
    '{"decision": "pick" أو "merge", "winner": رقم المرشح, "scores": [درجة كل مرشح], '
    '"reason": "سبب الاختيار والرفض", "merged_title": "لو دمج", "merged_body": "لو دمج"}'
)


def _dry_judge(request: str, task_title: str, candidates: list[dict], dept: str = "") -> dict:
    scores = []
    for index, cand in enumerate(candidates, 1):
        text = cand.get("text") or ""
        score = 5
        if len(text) > 160:
            score += 1
        if text.count("#") >= 2:
            score += 1
        if len(text) > 320:
            score += 1
        # في وضع التجربة بنفضّل اللي من قسم المهمة نفسه — ده أقرب حكم للمعنى
        seat = SEAT_BY_ID.get(cand.get("seat_id") or "")
        if dept and seat and seat.get("dept") == dept:
            score += 2
        if index == 1:
            score += 1
        scores.append(max(1, min(10, score)))
    best = max(range(len(scores)), key=lambda i: (scores[i], -i))
    rejected = [f"{c.get('seat_name') or 'مرشح'} ({scores[i]}/10)" for i, c in enumerate(candidates) if i != best]
    best_seat = SEAT_BY_ID.get(candidates[best].get("seat_id") or "")
    from_dept = bool(dept and best_seat and best_seat.get("dept") == dept)
    reason = (f"اخترت {candidates[best].get('seat_name') or 'المرشح الأول'} "
              + ("لأنه من قسم المهمة و" if from_dept else "لأنه ")
              + f"أوضح واحد في الرد على «{task_title}». ")
    if rejected:
        reason += "اترفض: " + "، ".join(rejected) + "."
    return {"decision": "pick", "winner": best + 1, "scores": scores, "reason": reason,
            "merged_title": "", "merged_body": ""}


def judge(llm, request: str, task_title: str, candidates: list[dict], dept: str = "",
          max_tokens: int | None = None) -> dict:
    parts = [f"طلب المالك:\n{request}", f"المهمة: {task_title}", ""]
    # سقف التوكن بيتفرض على اللي بيتبعت فعلًا: بنقصّر نصوص المرشحين لو لازم.
    # first_cap هو اللي بنطلبه فعلاً من الموديل، فحساب المساحة بيتعمل عليه
    # (مش على 900 القديمة) عشان النداء ميتعدّاش سقف الكرسي.
    first_cap = 1400
    if max_tokens:
        first_cap = max(600, min(1400, int(max_tokens) - 200))
        system_len = len(JUDGE_SYSTEM + rules_block("reviewer"))
        room = max(400, int((max_tokens - first_cap - system_len / 4 - 200) * 4))
    else:
        room = None
    share = int(room / max(1, len(candidates))) if room else None
    for index, cand in enumerate(candidates, 1):
        body = cand.get("text") or ""
        if share and len(body) > share:
            body = body[: max(200, share)] + "\n… (اتقصّر عشان سقف التوكن)"
        parts.append(f"--- المرشح {index} — {cand.get('seat_name', '')} ({cand.get('role', '')}) ---")
        parts.append(body)
        parts.append("")
    parts.append("قيّم كل مرشح، واختار أو ادمج. مفيش أي كلام خارج JSON.")
    dry = lambda: json.dumps(_dry_judge(request, task_title, candidates, dept),  # noqa: E731
                             ensure_ascii=False)
    try:
        out = llm.complete(
            "reviewer", JUDGE_SYSTEM + _extra("reviewer"), "\n".join(parts),
            dry_fn=dry, temperature=0.2, max_output_tokens=first_cap, schema=JUDGE_SCHEMA,
        )
    except InvalidJSON as exc:
        # الرد طلع مش JSON أو اتقطع: محاولة واحدة بمطلب أضيق (درجات وقرار بس،
        # من غير أي كتابة)، وبعدها نفشل برسالة مفهومة بدل ما الشركة تتوقف صامتة.
        narrow = list(parts)
        narrow.append(
            "المطلوب دلوقتي JSON بس، بالشكل ده بالحرف، ومفيش أي حرف خارجه:\n"
            '{"decision": "pick", "winner": 1, "scores": [0, 0, 0], "reason": "سطرين"}')
        try:
            out = llm.complete(
                "reviewer", NARROW_JUDGE_SYSTEM + _extra("reviewer"), "\n".join(narrow),
                dry_fn=dry, temperature=0.1, max_output_tokens=700, schema=NARROW_JUDGE_SCHEMA,
            )
        except InvalidJSON as again:
            raise LLMError(
                "خطوة الحكم مرحّجتش JSON صالح مرتين (الرد مش JSON أو اتقطع في النص). "
                f"آخر سبب: {again}") from again
    data = out.get("json") or _safe_json(
        out["text"], lambda: ({"decision": "pick", "winner": 1,
                               "scores": [0] * max(1, len(candidates)),
                               "reason": "رد الحكم مش JSON صالح — مفيش مرشح اتقيّم بجد.",
                               "merged_title": "", "merged_body": ""}
                              if _live(llm) else _dry_judge(request, task_title, candidates, dept)))
    count = max(1, len(candidates))
    scores: list[int] = []
    for index in range(count):
        try:
            raw = (data.get("scores") or [])[index]
            scores.append(max(0, min(10, int(float(raw)))))
        except (IndexError, TypeError, ValueError):
            scores.append(0)
    try:
        winner = int(data.get("winner") or 1)
    except (TypeError, ValueError):
        winner = 1
    winner = max(1, min(count, winner))
    decision = str(data.get("decision") or "pick").strip().lower()
    if decision not in ("pick", "merge"):
        decision = "pick"
    merged = str(data.get("merged_body") or "").strip()
    if decision == "merge" and not merged:
        decision = "pick"
    reason = str(data.get("reason") or "").strip()[:900]
    return {"data": {"decision": decision, "winner": winner, "scores": scores, "reason": reason,
                     "merged_title": str(data.get("merged_title") or "").strip()[:120],
                     "merged_body": merged},
            "raw": out["text"], "summary": f"{decision} — مرشح {winner}",
            "usage": out}


REGISTRY = {
    "orchestrator": orchestrator,
    "manager": dept_manager,
    "hr": hr_proposals,
    "writer": writer,
    "specialist": specialist,
    "judge": judge,
    "reviewer": reviewer,
    "file_review": file_review,
    "integration_review": integration_review,
    "security_officer": security_officer,
    "updater": updater,
}


# ---------------------------------------------------------------- مدير المنتج (المراجعة اليومية)

DAILY_SYSTEM = (
    "انت مدير المنتج في شركة وكلاء صغيرة، ومهمتك كل يوم إنك تبص على سجل الشركة "
    "وتقترح تغيير واحد بس للنهاردة.\n"
    "قواعد صارمة:\n"
    "1) استخدم الأرقام اللي في الملخص بس. ممنوع تخترع رقم أو تخمن.\n"
    "2) اقتراح واحد، أهم حاجة، وقابل للتنفيذ بكرة. مش لستة أفكار.\n"
    "3) لو فيه اقتراحات مرفوضة قبل كده، متقترحهاش تاني إلا لو الأرقام اتغيرت جدًا.\n"
    "4) التغيير يكون من الأنواع دي: prompt_fix (تعديل تعليمات وكيل)، extra_step (خطوة ناقصة)، "
    "tool (أداة)، model (موديل)، new_seat (كرسي جديد).\n"
    "5) متقولش إن حاجة اتجربت. انت بتقترح، ومحمد اللي بيوافق.\n"
    + rules_block("product") + "\n"
    'ردّك JSON فقط: {"title": "عنوان قصير", "kind": "prompt_fix|extra_step|tool|model|new_seat", '
    '"target": "اسم الكرسي أو الأداة", "body": "التغيير بالتفصيل", "why": "ليه ده أهم حاجة، بالأرقام"}'
)


def _dry_daily(digest: dict, rejections: list[str]) -> dict:
    """اقتراح محلي مبني على الأرقام نفسها — من غير أي موديل."""
    failures = digest.get("failures") or []
    if failures:
        seat = failures[0].get("seat") or "الوكيل"
        title = f"نصلّح فشل {seat} قبل أي حاجة تانية"
        kind, target = "prompt_fix", "reviewer" if "جودة" in seat else "writer"
        body = ("الخطوة اللي فشلت: " + str(failures[0].get("task")) +
                ". لازم نضيف تعليمات واضحة للوكيل ده إنه يتحقق من المخرجات قبل ما يسلّم، "
                "ولو حصل خطأ يسجّله ويرجع يعيد المحاولة مرة واحدة.")
        why = f"في {len(failures)} خطوة فشلت النهاردة من أصل {digest.get('steps_total')} خطوة."
    elif digest.get("runs_failed"):
        title = "نتعامل مع الطلبات اللي بتفشل من أول مرة"
        kind, target = "extra_step", "orchestrator"
        body = "نضيف خطوة تحقق سريعة بعد التقسيم: لو المهمة ناقصة تفاصيل، مدير المشاريع يسأل سؤال واحد قبل التشغيل."
        why = f"{digest.get('runs_failed')} تشغيل فشل النهاردة من {digest.get('runs_total')}."
    elif digest.get("proposals_rejected"):
        title = "نقلل اقتراحات المحدّث اللي بتترفض"
        kind, target = "prompt_fix", "updater"
        body = "نضيف للمحدّث شرط إنه يذكر مصدر كل اقتراح وخطوات تحققه، قبل ما يقترحه."
        why = f"{digest.get('proposals_rejected')} اقتراح اترفض النهاردة."
    else:
        title = "نقلل توكن المراجعة نفسها"
        kind, target = "prompt_fix", "product"
        body = "نقصّر ملخص المراجعة اليومية لأرقام أساسية بس، ونخلي التفاصيل تظهر عند الطلب."
        why = f"المراجعة النهاردة كلّفت جزء من {digest.get('tokens_total')} توكن اتصرقت في اليوم."
    if any(title == r for r in rejections):
        title = title + " (نسخة معدّلة)"
        body += " اتعدّل عن الاقتراح المرفوض قبل كده عشان مايتكررش."
    return {"title": title, "kind": kind, "target": target, "body": body, "why": why}


def daily_review(llm, digest: dict, past_rejections: list[str]) -> dict:
    prompt = (
        "ملخص سجل اليوم (أرقام حقيقية من قاعدة البيانات):\n"
        + json.dumps(digest, ensure_ascii=False, indent=2)
        + "\n\nاقتراحات اترفضت قبل كده (متكررهاش):\n"
        + (("\n".join("- " + t for t in past_rejections)) if past_rejections else "مفيش.")
        + "\n\nاقترح تغيير واحد بس. JSON فقط."
    )
    out = llm.complete(
        "product", DAILY_SYSTEM + _extra("product"), prompt,
        dry_fn=lambda: json.dumps(_dry_daily(digest, past_rejections), ensure_ascii=False),
        temperature=0.4, max_output_tokens=320, schema=DAILY_SCHEMA,
    )
    data = out.get("json") or _safe_json(
        out["text"], lambda: _dry_daily(digest, past_rejections))
    clean = {
        "title": str(data.get("title") or "").strip()[:140],
        "kind": str(data.get("kind") or "prompt_fix").strip()[:40],
        "target": str(data.get("target") or "").strip()[:40],
        "body": str(data.get("body") or "").strip()[:1200],
        "why": str(data.get("why") or "").strip()[:600],
    }
    if not clean["title"]:
        clean = _dry_daily(digest, past_rejections)
    return {"data": clean, "raw": out["text"],
            "summary": clean["title"][:80], "usage": out}
