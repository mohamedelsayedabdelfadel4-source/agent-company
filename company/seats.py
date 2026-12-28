"""كراسي الشركة: ٤٩ كرسي — محمد وإنستنكت + ٤٧ موظف وكيل.

تنظيم إداري حقيقي: كل قسم ليه مدير، وتحته موظفينه. المدير هو اللي بيستلم شغل
قسمه ويوزّعه، والموظف بيعرف قسمه بس. التعامل بين الأقسام بيمرّ من مدير المشاريع
أو بوابة الجودة أو المالك، مش من موظف لموظف.

شركة عامة: أي شغل رقمي — تصميم، هندسة، جودة وأمان، تسويق، ميديا، بحث،
ومعاهم المبيعات والدعم والمالية والمنتج.
مفيش كرسي مخصوص على مشروع واحد. ڤاولي أول عميل، مش حدود الشركة.
"""

DEPARTMENTS = [
    {"id": "management", "name": "الإدارة", "color": "#8b7cff"},
    {"id": "design", "name": "التصميم", "color": "#ff6bb5"},
    {"id": "engineering", "name": "الهندسة", "color": "#3fb6ff"},
    {"id": "qa", "name": "الجودة والأمان", "color": "#ffb020"},
    {"id": "marketing", "name": "التسويق", "color": "#22d3a5"},
    {"id": "media", "name": "الميديا", "color": "#ff7a45"},
    {"id": "research", "name": "البحث", "color": "#c084fc"},
    {"id": "sales", "name": "المبيعات", "color": "#4ade80"},
    {"id": "support", "name": "الدعم", "color": "#e879f9"},
    {"id": "finance", "name": "المالية", "color": "#a3e635"},
    {"id": "product", "name": "المنتج", "color": "#93c5fd"},
]

DEPT_BY_ID = {d["id"]: d for d in DEPARTMENTS}

# kind: human (محمد/إنستنكت) أو agent
# كل الكراسي متوظفة: الموظف الواقف مش بيصرف أي توكن لحد ما يجيله شغل في قسمه.
SEATS = [
    # الإدارة
    {"id": "mohamed", "name": "محمد", "role": "المالك", "dept": "management", "kind": "human",
     "hired": True, "duty": "صاحب الشركة. بياخد القرار النهائي، وبيوافق على النشر والأسعار والفلوس."},
    {"id": "instinct", "name": "إنستنكت", "role": "المدير التنفيذي", "dept": "management", "kind": "human",
     "hired": True, "manager": True,
     "duty": "مدير قسم الإدارة والمدير التنفيذي. بيشغّل الشركة ويتابع كل حاجة بدل محمد، "
             "وبيوصل لمحمد اللي محتاج قراره بس."},
    {"id": "wabi", "name": "Wabi", "role": "مشرف خارجي موصول", "dept": "management", "kind": "human",
     "hired": True,
     "duty": "مساعد محمد الخارجي الموصول بالشركة عبر جسر MCP محمي: بيبعت للشركة أسئلة ومهام "
             "من برّه وبيستلم تقاريرها هنا. كرسي ظاهر في المكتب بس مش موظف محلي: ما بيشتغلش "
             "بمزود من مزودين الشركة وما بيصرفش من توكنز الشركة، وشغل التخصص بينفّذه من مساحاته هو."},
    {"id": "orchestrator", "name": "مدير المشاريع", "role": "يستلم الطلب ويقسّمه", "dept": "management",
     "kind": "agent", "hired": True, "fn": "orchestrator",
     "duty": "بياخد طلب محمد، يفهمه، ويقسّمه لمهام صغيرة على القسم الصح ويشغّلهم مع بعض."},
    {"id": "product", "name": "مدير المنتج", "role": "المراجعة اليومية", "dept": "management",
     "kind": "agent", "hired": True, "fn": "daily_review",
     "duty": "بيبص على سجل الشركة كل يوم ويطلع منه اقتراح واحد بس للتغيير، بالأرقام. "
             "شغال بسقف توكن يومي صريح، وعمره ما بيطبّق حاجة لوحده — محمد اللي بيوافق أو يرفض."},
    {"id": "hr", "name": "مسؤول التوظيف", "role": "يوظّف كفاءات جديدة", "dept": "management",
     "kind": "agent", "hired": True, "fn": "hr",
     "duty": "يدوّر على الفجوة الحقيقية في الشركة ويقترح كرسي جديد بمبرر وخطة عمله، "
             "ومحمد اللي بيوافق أو يرفض. عمره ما بيضيف كرسي لوحده."},

    # التصميم
    {"id": "ui", "name": "مصمم واجهات", "role": "شكل الشاشات", "dept": "design", "kind": "agent",
     "hired": True,
     "duty": "يصمم شكل الشاشات والأزرار والتسلسل البصري، ويضمن إن كل حاجة مقروءة على الموبايل."},
    {"id": "brand", "name": "مصمم هوية", "role": "لوجو وهوية وبوسترات", "dept": "design", "kind": "agent",
     "hired": True,
     "duty": "يبني الهوية البصرية: اللوجو، الألوان، الخطوط، وقوالب البوسترات."},
    {"id": "motion", "name": "مصمم حركة", "role": "أنيميشن وانتقالات", "dept": "design", "kind": "agent",
     "hired": True,
     "duty": "يظبط الحركة والانتقالات: خفيفة، مش بتهنّج الموبايل، وليها معنى."},
    {"id": "art", "name": "مسؤول صور وخلفيات", "role": "صور حقيقية جاهزة للنشر", "dept": "design",
     "kind": "agent", "hired": True,
     "duty": "يجهّز صور وخلفيات حقيقية للمشاريع (مش أشكال مرسومة بالكود)، وبيراجع جودتها وحقوقها."},

    # الهندسة
    {"id": "frontend", "name": "مهندس فرونت إند", "role": "واجهات الويب", "dept": "engineering",
     "kind": "agent", "hired": True,
     "duty": "يبني الواجهات اللي المستخدم بيشوفها، ويكتب كود بيتقاس على الموبايل الأول."},
    {"id": "backend", "name": "مهندس باك إند", "role": "خدمات وقواعد بيانات", "dept": "engineering",
     "kind": "agent", "hired": True,
     "duty": "يكتب الخدمات والـAPIs وقواعد البيانات اللي الموقع محتاجها."},
    {"id": "devops", "name": "مهندس تشغيل", "role": "نشر ونسخ احتياطي ورجوع", "dept": "engineering",
     "kind": "agent", "hired": True,
     "duty": "ينشر من الشجرة الصح، ياخد نسخة قبل أي تغيير، ويعرف يرجع لديبلوي معروف."},
    {"id": "automation", "name": "مهندس أتمتة", "role": "ربط الأدوات والوكلاء", "dept": "engineering",
     "kind": "agent", "hired": True,
     "duty": "يربط الأدوات والخدمات ببعض، ويبني أي أتمتة تشيل شغل يدوي متكرر."},

    # الجودة والأمان
    {"id": "reviewer", "name": "بوابة الجودة", "role": "تراجع كل تسليم", "dept": "qa",
     "kind": "agent", "hired": True, "fn": "reviewer",
     "duty": "بتراجع كل نتيجة قبل ما توصل لمحمد، وترفض اللي مش جاهز مع ملاحظات محددة."},
    {"id": "qa_mobile", "name": "مختبر موبايل", "role": "اختبار على الأجهزة", "dept": "qa",
     "kind": "agent", "hired": True,
     "duty": "يفتح الشغل على ٣٦٠×٧٤٠ باللمس وعلى تليفون حقيقي، ويقيس العناصر بالأرقام مش بالإحساس."},
    {"id": "qa_arabic", "name": "مدقق عربي واتجاه", "role": "لغة وRTL", "dept": "qa",
     "kind": "agent", "hired": True,
     "duty": "يدقق النص العربي واتجاه السطر: الأرقام والشرطة والأسماء والمسافات في RTL."},
    {"id": "security", "name": "مسؤول أمان", "role": "أمن وسايبر سيكيورتي", "dept": "qa",
     "kind": "agent", "hired": True, "fn": "security_officer",
     "duty": "يفحص كل ملف وكل جزء بتعمله الشركة من ناحية الثغرات: أسرار ومفاتيح في الكود، "
             "صلاحيات واسعة، حقن، تسريب بيانات. بيكتب تقرير أمني لكل جزء، وقراره بوابة: "
             "أي ملف فيه خطر مانع ما يعدّيش قبل ما يتصلح. وبيحمي الشركة نفسها: فحص كودها "
             "في الاختبارات والوركفلو، ومنع أي سر من إنه يتكتب في ملف بيتنشر."},

    # التسويق
    {"id": "copywriter", "name": "كاتب محتوى", "role": "نصوص وكابشن", "dept": "marketing",
     "kind": "agent", "hired": True,
     "duty": "يكتب النصوص والكابشن بالعربي المصري، على قد المهمة بالظبط ومن غير حشو."},
    {"id": "social", "name": "مسؤول سوشيال", "role": "بوستات وستوري", "dept": "marketing", "kind": "agent",
     "hired": True,
     "duty": "يجهّز البوستات والستوري والكاروسيل، ويكتب لكل واحد كابشن وسؤال بيرد عليه الناس."},
    {"id": "ads", "name": "مسؤول إعلانات", "role": "حملات واستهداف", "dept": "marketing", "kind": "agent",
     "hired": True,
     "duty": "يجهّز الحملات والاستهداف والميزانية، ويقول إيه اللي اتقاس وإيه اللي لسه."},
    {"id": "growth", "name": "محلل نمو", "role": "أرقام وتحويل", "dept": "marketing", "kind": "agent",
     "hired": True,
     "duty": "يقرا أرقام الزيارات والطلبات ويقول منين بييجي الشغل الحقيقي."},

    # الميديا
    {"id": "video", "name": "منتج فيديو", "role": "ريلز وفيديو", "dept": "media", "kind": "agent",
     "hired": True,
     "duty": "يخطط الريلز واللقطات والتوقيت، من تسجيل حقيقي للشغل مش فيديو مولّد."},
    {"id": "audio", "name": "مهندس صوت", "role": "صوت وموسيقى", "dept": "media", "kind": "agent",
     "hired": True,
     "duty": "يظبط الصوت والموسيقى والمستويات، ويتأكد إن الصوت بيشتغل من أول لمسة."},
    {"id": "photo", "name": "محرر صور", "role": "تعديل وتجهيز", "dept": "media", "kind": "agent",
     "hired": True,
     "duty": "يعدّل الصور ويجهّزها بمقاسات النشر من غير ما يحرق جودتها."},

    # البحث
    {"id": "market", "name": "باحث سوق", "role": "منافسين وأسعار", "dept": "research", "kind": "agent",
     "hired": True,
     "duty": "يبحث في المنافسين والسوق ويقارن العرض والسعر، وكل رقم معاه مصدره وتاريخه."},
    {"id": "sources", "name": "باحث مصادر", "role": "مصادر وحقوق", "dept": "research", "kind": "agent",
     "hired": True,
     "duty": "يدوّر على صور وموسيقى وأدوات مسموح استخدامها تجاريًا، ويكتب الترخيص مع كل مصدر."},
    {"id": "updater", "name": "المحدّث", "role": "يدوّر على الجديد", "dept": "research", "kind": "agent",
     "hired": True, "fn": "updater",
     "duty": "بيدوّر على موديلات وأدوات مجانية جديدة تنفع الشركة ويقترحها. عمره ما بيستخدم حاجة لوحده — كل اقتراح بيتراجع الأول."},

    # المبيعات
    {"id": "sales_lead", "name": "مسؤول مبيعات", "role": "رد ومتابعة العملاء", "dept": "sales",
     "kind": "agent", "hired": True,
     "duty": "يرد على اللي بيسأل عن السعر أو العرض، يوضّح بصراحة، ويتابع لحد ما يتحول لطلب — "
             "من غير إلحاح ومن غير وعود."},
    {"id": "offer", "name": "مهندس العرض والسعر", "role": "العرض والاعتراضات", "dept": "sales",
     "kind": "agent", "hired": True,
     "duty": "يبني العرض اللي بيتباع: إيه اللي داخل، السعر، ورد جاهز على كل اعتراض متوقع."},
    {"id": "pipeline", "name": "محلل خط المبيعات", "role": "من السؤال للطلب", "dept": "sales",
     "kind": "agent", "hired": True,
     "duty": "يتابع كل ليد من أول سؤال لحد الطلب، ويقول فين بيتوقف الناس وليه، بالأرقام."},

    # الدعم
    {"id": "support_agent", "name": "مسؤول دعم عملاء", "role": "حل مشاكل بعد البيع", "dept": "support",
     "kind": "agent", "hired": True,
     "duty": "يرد على العميل بعد البيع، يفهم المشكلة، ويحلها أو يطلّع خطوات واضحة — بلطف ومن غير لف."},
    {"id": "faq", "name": "كاتب إجابات جاهزة", "role": "أسئلة متكررة وردود", "dept": "support",
     "kind": "agent", "hired": True,
     "duty": "يبني مكتبة إجابات جاهزة من الأسئلة اللي بتتكرر فعلًا، بعربي بسيط ينفع يتبعت زي ما هو."},
    {"id": "returns", "name": "مسؤول شكاوى واسترجاع", "role": "شكاوى وتعديلات", "dept": "support",
     "kind": "agent", "hired": True,
     "duty": "يتعامل مع الشكوى والتعديل والاسترجاع، ويسجّل التكرار عشان يتحول لمشكلة منتج مش رد فردي."},

    # المالية
    {"id": "accountant", "name": "محاسب ومتابع فلوس", "role": "إيراد ومصروف", "dept": "finance",
     "kind": "agent", "hired": True,
     "duty": "يسجّل كل إيراد ومصروف، ويقول الفلوس راحت فين، من غير أي رقم مش من مصدره."},
    {"id": "unit_econ", "name": "محلل تكلفة وهامش", "role": "تكلفة الطلب والإعلان", "dept": "finance",
     "kind": "agent", "hired": True,
     "duty": "يحسب تكلفة الطلب الواحد وفلوس الإعلان مقابل اللي دخل، ويقول الهامش الحقيقي."},
    {"id": "billing", "name": "مسؤول فواتير ومدفوعات", "role": "فاتورة ومطابقة دفع", "dept": "finance",
     "kind": "agent", "hired": True,
     "duty": "يجهّز الفاتورة أو الإيصال، ويطابق الدفع مع الطلب، ويطلّع أي فرق أو دفع ناقص."},

    # المنتج
    {"id": "feedback", "name": "مركّب ملاحظات العملاء", "role": "من الشكاوى لتغيير", "dept": "product",
     "kind": "agent", "hired": True,
     "duty": "يجمع ملاحظات العملاء من كل قناة، ويطلّع منها تغيير واحد في المنتج بدليل، مش قائمة شكاوى."},
    {"id": "priorities", "name": "محدد أولويات", "role": "اللي جاي واللي لأ", "dept": "product",
     "kind": "agent", "hired": True,
     "duty": "يرتب اللي جاي حسب الأثر مقابل الجهد، ويقول صريح إيه اللي مش هيتعمل الفترة دي."},
    {"id": "first_run", "name": "مهندس أول تجربة", "role": "أول ١٠ ثواني", "dept": "product",
     "kind": "agent", "hired": True,
     "duty": "يتأكد إن أول ١٠ ثواني (زائر على الموقع أو ضيف بيفتح الدعوة) واضحة، ويشيل أي خطوة "
             "زايدة قبل الطلب."},
    # مديرو الأقسام — كل قسم ليه مدير بيستلم شغله ويوزّعه
    {"id": "mgr_design", "name": "مدير قسم التصميم", "role": "يوزّع شغل التصميم",
     "dept": "design", "kind": "agent", "hired": True, "manager": True,
     "duty": "يستلم مهام التصميم من مدير المشاريع، يوزّعها على مصممين القسم، ويتأكد إن "
             "التسليم متسق مع الهوية ومقاسات الموبايل قبل ما يطلع برّه القسم."},
    {"id": "mgr_engineering", "name": "مدير قسم الهندسة", "role": "يوزّع شغل الهندسة",
     "dept": "engineering", "kind": "agent", "hired": True, "manager": True,
     "duty": "يستلم مهام الهندسة، يوزّعها على مهندسين القسم، ويتأكد إن فيه نسخة رجوع "
             "وخطة نشر وقياس قبل أي تسليم."},
    {"id": "mgr_qa", "name": "مدير قسم الجودة", "role": "يوزّع الفحص والمراجعة",
     "dept": "qa", "kind": "agent", "hired": True, "manager": True,
     "duty": "يوزّع مهام الفحص على مختبر الموبايل والمدقق العربي والأمان، ويجمع النتايج "
             "في تسليم واحد بالأرقام."},
    {"id": "mgr_marketing", "name": "مدير قسم التسويق", "role": "يوزّع شغل التسويق",
     "dept": "marketing", "kind": "agent", "hired": True, "manager": True,
     "duty": "يستلم مهام التسويق، يوزّعها على المحتوى والسوشيال والإعلانات والأرقام، "
             "ويتأكد إن الرسالة واحدة في كل قناة."},
    {"id": "mgr_media", "name": "مدير قسم الميديا", "role": "يوزّع شغل الميديا",
     "dept": "media", "kind": "agent", "hired": True, "manager": True,
     "duty": "يوزّع مهام الفيديو والصوت والصور، ويراجع المقاسات والتراخيص قبل التسليم."},
    {"id": "mgr_research", "name": "مدير قسم البحث", "role": "يوزّع البحث",
     "dept": "research", "kind": "agent", "hired": True, "manager": True,
     "duty": "يوزّع مهام البحث على السوق والمصادر، ويتأكد إن كل رقم معاه مصدره وتاريخه."},
    {"id": "mgr_sales", "name": "مدير قسم المبيعات", "role": "يوزّع شغل المبيعات",
     "dept": "sales", "kind": "agent", "hired": True, "manager": True,
     "duty": "يوزّع الردود والمتابعة والعرض على موظفين القسم، ويراجع أي سعر أو وعد "
             "قبل ما يطلع للعميل."},
    {"id": "mgr_support", "name": "مدير قسم الدعم", "role": "يوزّع شغل الدعم",
     "dept": "support", "kind": "agent", "hired": True, "manager": True,
     "duty": "يوزّع تذاكر العملاء على فريقه، ويراجع الردود قبل الإرسال، ويجمع اللي "
             "بيتكرر عشان يطلع لمشكلة منتج."},
    {"id": "mgr_finance", "name": "مدير قسم المالية", "role": "يوزّع شغل المالية",
     "dept": "finance", "kind": "agent", "hired": True, "manager": True,
     "duty": "يوزّع المهام على المحاسب وتحليل التكلفة والفواتير، ويتأكد إن كل رقم "
             "متطابق مع مصدره قبل التسليم."},
    {"id": "mgr_product", "name": "مدير قسم المنتج", "role": "يوزّع شغل المنتج",
     "dept": "product", "kind": "agent", "hired": True, "manager": True,
     "duty": "يوزّع التحليل والأولويات وتجربة أول استخدام، ويجمعها في قرار واحد "
             "مبني على دليل."},
]

# ---------------------------------------------------------------- كراسي اتضافت من غير كود
# محمد بيضيف موظف من صفحة المكتب، والووركفلو بيكتبه في company/seats_extra.json.
# بنقراه هنا عشان الكرسي يبقى كرسي حقيقي: ليه قسم ومدير، وبياخد شغل زي أي حد،
# وبيدخل في العدّ اللي المكتب بيعرضه. لو الملف مش موجود، مفيش أي حاجة بتتغير.
try:  # جوّه الباكدج
    from .extra import load_extra as _load_extra
except ImportError:  # تشغيل الملف لوحده
    from company.extra import load_extra as _load_extra

_EXTRA_SEATS = _load_extra()["seats"]
for _extra_seat in _EXTRA_SEATS:
    if _extra_seat["id"] in {s["id"] for s in SEATS}:
        continue
    _dept = _extra_seat.get("dept") if _extra_seat.get("dept") in DEPT_BY_ID else "management"
    _seat = {
        "id": _extra_seat["id"],
        "name": _extra_seat.get("name") or _extra_seat["id"],
        "role": _extra_seat.get("role") or "موظف",
        "dept": _dept,
        "kind": "agent",   # كرسي إضافي دايمًا وكيل، مش بشري
        "hired": _extra_seat.get("hired", True),
        "duty": _extra_seat.get("duty") or "",
    }
    # المزوّد والموديل اللي اتوظف عليهم (autohire بيختار مزود مجاني):
    # من غيرهم الكرسي بيشتغل على الافتراضي واختيار المزود بيضيع.
    for _key in ("provider", "model", "source", "gender"):
        if _extra_seat.get(_key):
            _seat[_key] = _extra_seat[_key]
    if _extra_seat.get("reports_to"):
        _seat["reports_to"] = _extra_seat["reports_to"]
    SEATS.append(_seat)
del _EXTRA_SEATS

# توزيع المزودين (٢٨/١٢/٢٠٢٦ بطلب محمد): جيميناي كان شايل كل حاجة لأن الكراسي
# ماكانش ليها مزود صريح. دلوقتي كل قسم على أنسب مزود مجاني، وجيميناي للإدارة
# وبوابة الجودة والأمان بس. السلّم الاحتياطي في llm.py بيكمل لو مزود وقع.
DEPT_PROVIDER = {
    "management": "gemini", "design": "freemodel", "engineering": "inferway",
    "qa": "inferway", "marketing": "freemodel", "media": "freemodel",
    "research": "inferway", "sales": "freemodel", "support": "freemodel",
    "finance": "inferway", "product": "freemodel",
}
SEAT_PROVIDER = {"reviewer": "gemini", "security": "gemini", "qa_arabic": "freemodel"}
# إنهاء العقود (٢٨/١٢/٢٠٢٦): اتشال في كوميت a17425a من غير أرقام ولا موافقة،
# ورجعنا العشرة كلهم hired=true بناءً على كلام محمد (شوف company/fired_log.json).
# من هنا ورايح مفيش فصل تلقائي في الكود: الفصل بيتم بالأرقام وبموافقة صريحة.
FIRED: set = set()
# نص الموظفين ذكور ونصهم إناث (طلب محمد ٢٨/١٢/٢٠٢٦): تعيين حتمي مستقر
# بترتيب الكراسي، واللي ليه gender مسجل في seats_extra بيحتفظ بيه.
# محمد/إنستنكت/Wabi بره الحساب (مش موظفين) وبيفضلوا من غير تصنيف.
from .hr_system import assign_genders as _assign_genders
_GENDERS = _assign_genders(SEATS)
for _seat in SEATS:
    _seat["gender"] = _GENDERS.get(_seat["id"], "")
del _GENDERS, _assign_genders
for _seat in SEATS:
    if _seat["kind"] == "agent":
        _seat["provider"] = SEAT_PROVIDER.get(_seat["id"], DEPT_PROVIDER.get(_seat["dept"], "gemini"))
        _seat.pop("model", None)

SEAT_BY_ID = {s["id"]: s for s in SEATS}
MANAGER_BY_DEPT = {s["dept"]: s["id"] for s in SEATS if s.get("manager")}
DEPARTMENT_MANAGERS = {s["dept"]: s for s in SEATS if s.get("manager")}

ACTIVE_SEATS = [s["id"] for s in SEATS if s.get("hired") and s["kind"] == "agent"]
assert len(SEATS) >= 49, len(SEATS)
assert set(MANAGER_BY_DEPT) == {d["id"] for d in DEPARTMENTS}, MANAGER_BY_DEPT
