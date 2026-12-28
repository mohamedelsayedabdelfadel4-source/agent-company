"""ڤاولي على الشركة: معرفة، صلاحيات، وخط إنتاج/نشر السوشيال.

بطلب محمد ٢٨/١٢/٢٠٢٦: ڤاولي كاملة على الشركة، أي حد محتاج صلاحيات
ياخدها، معلومات المنافسين كاملة للي محتاجها، ومسؤول الإنتاج يسلّم
الريل لمسؤول النشر ومحمد هيديله الصفحات والحسابات.

الملف الكامل: docs/vowly-company-pack-ar.md — مفيش أسرار هنا ولا هناك.
"""

# أقسام بتاخد ملخص ڤاولي في تعليماتها (تسويق وميديا ومبيعات ودعم ومنتج وبحث).
VOWLY_DEPTS = {"marketing", "media", "sales", "support", "product", "research"}

VOWLY_BRIEF = (
    "ڤاولي: دعوات فرح إلكترونية تفاعلية بالعربي للموبايل في مصر "
    "(vowly-9gb.pages.dev). السعر الثابت: مجانًا لحد 1/1/2027 وبعدها الحجز "
    "بتمن 3 أكواب قهوة — ممنوع أي رقم بالجنيه، وممنوع ادعاء تأكيد حضور "
    "RSVP (الموجود أمنيات بس). الأسماء جوه الدعوة بس مش على الوش، وممنوع "
    "نسخ أي منافس. التفاصيل الكاملة في docs/vowly-company-pack-ar.md. "
)

COMPETITOR_BRIEF = (
    "المنافسين (ملاحظات ديسمبر ٢٠٢٦، ادعاءات تسويقية مش متحققة): 3ozoma "
    "أقوى في الأفكار والترتيب وأضعف في التصميم، عنده RSVP حقيقي وباقات "
    "200-700 جنيه؛ vowly.life منافس بنفس الاسم متصدر جوجل بأسعار معلنة "
    "399/699؛ السوق عمومًا 100-700 جنيه. نتفوق بالفكرة والترتيب، ما ننسخش حد. "
)

# ------------------------------------------------------------------ الصلاحيات
# أي حد محتاج صلاحية لشغله بياخدها، ما عدا اللي قرار محمد وحده:
# الصرف، الأسرار والمفاتيح، الرفع للموقع الرسمي، والنشر الفعلي
# (النشر الفعلي محتاج موافقة محمد على البوست نفسه بالظبط — قاعدة ثابتة).
MOHAMED_ONLY = {"spend", "secrets", "official_deploy", "publish_actual",
                "price_decision", "hire_fire_final"}

PERMISSION_LABELS = {
    "execute_task": "تنفيذ مهام قسمه",
    "propose_hire_fire": "اقتراح توظيف/فصل بالأرقام",
    "prepare_publish": "تجهيز وجدولة النشر",
    "competitor_info": "معلومات المنافسين الكاملة",
    "customer_reply_draft": "صياغة ردود العملاء",
    "review_deliverable": "مراجعة التسليمات",
    "assign_tasks": "توزيع مهام القسم",
    "spend": "صرف فلوس (محمد بس)",
    "secrets": "أسرار ومفاتيح (محمد بس)",
    "official_deploy": "رفع للموقع الرسمي (كلمة محمد بس)",
    "publish_actual": "نشر فعلي (موافقة محمد على البوست بالظبط)",
    "price_decision": "قرار السعر (محمد بس)",
    "hire_fire_final": "قرار التوظيف/الفصل النهائي (محمد بس)",
}

_DEPT_PERMISSIONS = {
    "marketing": {"prepare_publish", "competitor_info"},
    "media": {"prepare_publish", "competitor_info"},
    "sales": {"competitor_info", "customer_reply_draft"},
    "support": {"customer_reply_draft"},
    "research": {"competitor_info"},
    "product": {"competitor_info"},
    "qa": {"review_deliverable"},
}


def permissions_for(seat: dict) -> list:
    """صلاحيات الكرسي حسب دوره — حتمية، من غير أي نداء موديل."""
    if seat.get("id") == "mohamed":
        return sorted(PERMISSION_LABELS)
    perms = {"execute_task"}
    perms |= _DEPT_PERMISSIONS.get(seat.get("dept") or "", set())
    if seat.get("manager") or seat.get("id") in ("orchestrator", "hr",
                                                 "instinct", "wabi"):
        perms |= {"assign_tasks", "propose_hire_fire", "competitor_info",
                  "review_deliverable"}
    if seat.get("id") == "reviewer":
        perms.add("review_deliverable")
    return sorted(perms - MOHAMED_ONLY)


def can(seat: dict, action: str) -> bool:
    return action in permissions_for(seat)


def permissions_line(seat: dict) -> str:
    labels = [PERMISSION_LABELS[p] for p in permissions_for(seat)
              if p != "execute_task"]
    if not labels:
        return ""
    return "صلاحياتك: " + "، ".join(labels) + ". "

# ------------------------------------------------------- خط إنتاج ونشر الريلز
PRODUCTION_OWNER = "video"      # منتج فيديو — مسؤول الإنتاج
PUBLISHING_OWNER = "social"     # مسؤول سوشيال — مسؤول النشر

PEAK_TIMES = {
    "instagram": "1-3 الضهر و8-11 بالليل",
    "facebook": "12-3 الضهر و8-10 بالليل",
    "tiktok": "7-11 بالليل (الخميس والجمعة لحد 1 بعد نص الليل)",
}

# الصفحات والحسابات محمد هيسلّمها لمسؤول النشر بنفسه — مكان محجوز بس،
# مفيش بيانات دخول بتتكتب في الريبو أبدًا.
ACCOUNTS_PLACEHOLDER = {
    "facebook": "Vowly Eg — التسليم من محمد لمسؤول النشر",
    "tiktok": "@vowly98 — التسليم من محمد لمسؤول النشر",
    "instagram": "@vowly153 — التسليم من محمد لمسؤول النشر",
    "credentials_in_repo": False,
}

SOCIAL_PIPELINE = [
    {"stage": "production", "owner": PRODUCTION_OWNER,
     "delivers": "ريل جاهز + كابشن (هوك، نقط، دعوة + لينك) بعد فحص الفريمات"},
    {"stage": "publishing", "owner": PUBLISHING_OWNER,
     "delivers": "جدولة في وقت ذروة المنصة وتجهيز البوست للنشر"},
    {"stage": "mohamed_approval", "owner": "mohamed",
     "delivers": "موافقة على البوست نفسه بالظبط قبل أي نشر فعلي"},
]


def social_handoff(reel_title: str, caption: str = "") -> dict:
    """تسليم الإنتاج للنشر — سجل حالة، مش نشر فعلي."""
    return {
        "reel": reel_title,
        "caption": caption,
        "from": PRODUCTION_OWNER,
        "to": PUBLISHING_OWNER,
        "stage": "publishing",
        "peak_times": PEAK_TIMES,
        "awaiting": "mohamed_approval",
        "published": False,
    }


def vowly_state() -> dict:
    """حالة ڤاولي على الشركة اللي بتظهر في state والمكتب."""
    return {
        "product": "ڤاولي — دعوات فرح إلكترونية تفاعلية",
        "official": "vowly-9gb.pages.dev",
        "lab": "vowly-lab.pages.dev",
        "price_rule": "مجانًا لحد 1/1/2027 وبعدها بتمن 3 أكواب قهوة",
        "knowledge_file": "docs/vowly-company-pack-ar.md",
        "production_owner": PRODUCTION_OWNER,
        "publishing_owner": PUBLISHING_OWNER,
        "social_pipeline": SOCIAL_PIPELINE,
        "peak_times": PEAK_TIMES,
        "accounts": ACCOUNTS_PLACEHOLDER,
        "management": {
            "mohamed": "المالك — سعر ونشر وفلوس ورفع رسمي",
            "muse": "قائد المعمل — قوالب وكود وتجريبي وأنظمة الشركة",
            "instinct": "مدير تنفيذي — وركفلو ووركر ومفاتيح مكتب وتشغيل يومي",
            "wabi": "مدير تنفيذي مشارك عبر MCP — توزيع واقتراح ومراجعة وبديل/تصعيد",
        },
    }


ANNOUNCEMENT = (
    "ڤاولي بقت على الشركة كاملة: ملف المعرفة والمنافسين في "
    "docs/vowly-company-pack-ar.md، الصلاحيات اتوزعت حسب الدور، وخط "
    "السوشيال: منتج الفيديو يسلّم الريل والكابشن لمسؤول السوشيال يجدوله "
    "في وقت الذروة، والنشر الفعلي بعد موافقة محمد على البوست بالظبط. "
    "الصفحات والحسابات محمد هيسلّمها لمسؤول النشر بنفسه."
)
