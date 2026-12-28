"""قاعدة المواهب: البحث عن وكلاء جداد، وتحديد المكان اللي كل واحد يبدع فيه.

المصدر: https://github.com/msitarzewski/agency-agents — رخصة MIT، حقوق ٢٠٢٥
Michael Sitarzewski (نفس المصدر اللي دفاتر الكراسي في playbooks.py اتبنت منه).

الفكرة: مسؤول التوظيف مش بيخمّن قسم الكرسي الجديد من كلمة في الوصف. عنده هنا
تلات حاجات، وكلها من كراسي الشركة نفسها مش من إحساس:

١) قدرات الشركة: كل قسم، القدرات اللي المفروض يغطيها، واللي متغطية فعلًا
   بكراسي موجودة. الفرق بينهم هو الفجوة الحقيقية.
٢) كتالوج مرشحين: وكلاء من agency-agents متحوّلين لعربي، ولكل واحد قدراته،
   والشغل اللي بيسلّمه، وقواعده.
٣) تقييم: كل مرشح بياخد درجة لكل قسم = القدرات الناقصة اللي بيسدها + وزنه في
   القسم. النتيجة: المكان اللي يبدع فيه، ومعاه الدليل اللي بيقول ليه.

الملف ده مبيسجّلش ولا بيحفظ حاجة. اللي بيحفظ هو recruit.py (company/candidates.json)
وhire.py (company/seats_extra.json).
"""
from __future__ import annotations

from .seats import DEPARTMENTS, DEPT_BY_ID, SEATS

# ---------------------------------------------------------------- القدرات
# كل قدرة ومعاها الكلمات اللي بتدل عليها في اسم الكرسي أو دوره أو شغله.
# المفاتيح دي هي نفسها اللي بتتكتب في كتالوج المرشحين وفي فجوات الأقسام.
CAPABILITIES: dict[str, tuple[str, ...]] = {
    # تصميم
    "واجهات": ("واجه", "شاشات", "أزرار", "ui", "ux"),
    "هوية": ("هوية", "لوجو", "ألوان", "براند"),
    "حركة": ("حركة", "أنيميشن", "انيميشن", "انتقالات", "motion"),
    "صور": ("صور", "خلفيات", "تصوير"),
    "تايبوغرافي": ("خط", "تايبو", "تايبوغرافي"),
    "طباعة": ("طباعة", "بوستر", "بروشور", "كارت", "مطبوع"),
    # هندسة
    "فرونت": ("فرونت", "واجهة الويب", "html", "css", "جافاسكربت", "javascript"),
    "باك": ("باك", "api", "خدمات", "قاعدة بيانات", "سيرفر"),
    "ديفوبس": ("نشر", "تشغيل", "ديبلوي", "نسخة احتياطية", "رجوع"),
    "أتمتة": ("أتمتة", "اتمتة", "ربط الأدوات", "أتمت"),
    "موبايل": ("موبايل", "تطبيق", "أندرويد", "ios", "pwa"),
    "أداء": ("أداء", "سرعة", "تحميل", "performance"),
    # جودة
    "اختبار": ("اختبار", "فحص", "باگ", "باج", "qa"),
    "أمان": ("أمان", "امان", "مفاتيح", "تسريب", "ثغرات"),
    "إتاحة": ("إتاحة", "وصول", "a11y", "accessibility", "تباين"),
    "تدقيق-لغة": ("تدقيق", "عربي", "rtl", "اتجاه"),
    # تسويق
    "محتوى": ("محتوى", "كابشن", "نصوص", "كتابة"),
    "سوشيال": ("سوشيال", "انستجرام", "فيسبوك", "تيك توك", "ستوري", "بوست"),
    "إعلانات": ("إعلان", "اعلان", "حملة", "استهداف"),
    "نمو": ("نمو", "تحويل", "تجارب", "growth", "تحليلات"),
    "سيو": ("سيو", "seo", "بحث جوجل", "كلمات مفتاحية", "فهرسة"),
    "بريد": ("بريد", "إيميل", "ايميل", "newsletter"),
    "شراكات": ("شراكة", "شراكات", "مؤثر", "تعاون"),
    "مجتمع": ("مجتمع", "كوميونيتي", "تعليقات", "تفاعل"),
    # ميديا
    "فيديو": ("فيديو", "ريلز", "مونتاج", "لقطات"),
    "صوت": ("صوت", "موسيقى", "ميكس"),
    "بث": ("بث", "لايف", "بودكاست", "livestream"),
    # بحث
    "سوق": ("سوق", "منافس", "منافسين", "أسعار السوق"),
    "مصادر": ("مصدر", "مصادر", "ترخيص", "حقوق"),
    "تحقق": ("تحقق", "تدقيق معلومات", "مراجعة مصادر", "fact"),
    "بيانات": ("بيانات", "تحليل أرقام", "إحصاء", "داشبورد"),
    # مبيعات
    "مبيعات": ("مبيعات", "بيع", "ليد", "عميل جديد"),
    "عروض": ("عرض", "عروض", "اعتراضات", "proposal"),
    "تسعير": ("سعر", "تسعير", "خصم", "pricing"),
    # دعم
    "دعم": ("دعم", "تذاكر", "شكوى", "خدمة عملاء"),
    "أسئلة-متكررة": ("أسئلة متكررة", "إجابات جاهزة", "faq", "توثيق"),
    "استرجاع": ("استرجاع", "مرتجع", "استرداد"),
    # مالية
    "محاسبة": ("محاسب", "إيراد", "ايراد", "مصروف", "قيود"),
    "تكلفة": ("تكلفة", "هامش", "بنود"),
    "فواتير": ("فاتورة", "فواتير", "مدفوعات", "مطابقة دفع", "إيصال"),
    # منتج
    "منتج": ("منتج", "ملاحظات العملاء", "أولويات"),
    "تجربة-أولى": ("أول تجربة", "onboarding", "أول استخدام", "first run"),
    # إدارة
    "تنسيق": ("تنسيق", "توزيع", "يقسّم", "مهام", "مدير مشاريع", "تسليم"),
    "توظيف": ("توظيف", "تعيين", "كرسي جديد", "مرشح"),
}

# القدرات اللي كل قسم المفروض يغطيها. اللي منها مش موجود في كراسي القسم = فجوة.
DEPT_COVERS: dict[str, tuple[str, ...]] = {
    "design": ("واجهات", "هوية", "حركة", "صور", "تايبوغرافي", "طباعة"),
    "engineering": ("فرونت", "باك", "ديفوبس", "أتمتة", "موبايل", "أداء"),
    "qa": ("اختبار", "أمان", "إتاحة", "تدقيق-لغة", "أداء"),
    "marketing": ("محتوى", "سوشيال", "إعلانات", "نمو", "سيو", "بريد", "شراكات", "مجتمع"),
    "media": ("فيديو", "صوت", "بث", "صور"),
    "research": ("سوق", "مصادر", "تحقق", "بيانات"),
    "sales": ("مبيعات", "عروض", "تسعير", "شراكات"),
    "support": ("دعم", "أسئلة-متكررة", "استرجاع"),
    "finance": ("محاسبة", "تكلفة", "فواتير", "تسعير"),
    "product": ("منتج", "تجربة-أولى", "بيانات"),
    "management": ("تنسيق", "توظيف"),
}

DEPT_IDS = [d["id"] for d in DEPARTMENTS]


def _text(seat: dict) -> str:
    """نص الكرسي اللي بندوّر فيه على القدرات: اسمه ودوره وشغله."""
    return " ".join(str(seat.get(k) or "") for k in ("name", "role", "duty")).lower()


def _hits(text: str, tag: str) -> bool:
    return any(word in text for word in CAPABILITIES.get(tag, ()))


def covered(dept_id: str, seats: list[dict] | None = None) -> list[str]:
    """القدرات اللي القسم ده مغطيها فعلًا بكراسي موجودة."""
    seats = SEATS if seats is None else seats
    text = " ".join(_text(s) for s in seats if s.get("dept") == dept_id)
    return [tag for tag in DEPT_COVERS.get(dept_id, ()) if _hits(text, tag)]


def gaps(seats: list[dict] | None = None) -> dict[str, list[str]]:
    """الفجوة الحقيقية: لكل قسم، القدرات اللي مفروض تكون فيه ومفيش كرسي مسؤول عنها."""
    seats = SEATS if seats is None else seats
    out: dict[str, list[str]] = {}
    for dept_id in DEPT_IDS:
        have = set(covered(dept_id, seats))
        out[dept_id] = [tag for tag in DEPT_COVERS.get(dept_id, ()) if tag not in have]
    return out


def dept_size(seats: list[dict] | None = None) -> dict[str, int]:
    seats = SEATS if seats is None else seats
    return {d: sum(1 for s in seats if s.get("dept") == d and s.get("kind") == "agent")
            for d in DEPT_IDS}


def manager_of(dept_id: str) -> dict:
    for seat in SEATS:
        if seat.get("dept") == dept_id and seat.get("manager"):
            return seat
    return {}


# ---------------------------------------------------------------- الكتالوج
# كل مرشح: وكيل من agency-agents اتحوّل لعربي. الشغل والقواعد بتاعته مكتوبة هنا
# عشان الكرسي اللي بيتوظف ياخد دفتره من أول يوم، مش برومبت عام.
CATALOG: list[dict] = [
    {
        "id": "seo",
        "hint": "marketing",
        "name": "مسؤول سيو",
        "role": "ظهور في بحث جوجل",
        "duty": "يبني صفحات ومواضيع بتتجاب في بحث جوجل على سؤال حقيقي بيسأله العميل، "
                "ويقيس الترتيب والزيارات الجاية من البحث.",
        "tags": ("سيو", "محتوى"),
        "agency": ("SEO Specialist",),
        "deliverables": ["كلمة مفتاحية واحدة مع حجم بحثها ومصدره.",
                         "صفحة أو موضوع جاهز للنشر، ومعاه العنوان والوصف.",
                         "رقم قبل ورقم بعد: الترتيب والزيارات من البحث."],
        "rules": ["مفيش كلمة مفتاحية من غير رقم بحث من مصدر.",
                  "مفيش حشو كلمات على حساب اللي بيقرا.",
                  "متنشرش صفحة من غير ما تتأكد إنها بتفتح على الموبايل."],
    },
    {
        "id": "email",
        "hint": "marketing",
        "name": "مسؤول بريد وقوائم",
        "role": "رسائل وقوائم مشتركين",
        "duty": "يبني قائمة مشتركين ورسائل بتتبعت في وقتها، ويقيس الفتح والضغط "
                "واللي بيرد فعلًا.",
        "tags": ("بريد", "محتوى", "نمو"),
        "agency": ("Email Marketing Specialist",),
        "deliverables": ["قائمة مقسّمة بمعيار واضح.",
                         "رسالة واحدة كاملة: الموضوع، النص، والزرار.",
                         "أرقام: بعت كام، فتح كام، ضغط كام."],
        "rules": ["مفيش رسالة تتبعت لحد ما يكون فيه موافقة منه على الاستقبال.",
                  "مفيش وعد بسعر أو موعد مش معتمد.",
                  "متبعتش لناس من غير طريقة إلغاء اشتراك واضحة."],
    },
    {
        "id": "community",
        "hint": "marketing",
        "name": "مسؤول مجتمع",
        "role": "تعليقات وتفاعل",
        "duty": "يرد على التعليقات والرسائل، يطلّع منها الأسئلة المتكررة، ويحوّل "
                "اللي بيسأل لخطوة واحدة واضحة.",
        "tags": ("مجتمع", "سوشيال", "دعم"),
        "agency": ("Community Manager",),
        "deliverables": ["قائمة بالأسئلة المتكررة بالأرقام.",
                         "ردود جاهزة بأسلوب الشركة.",
                         "اللي محتاج منتج يتغيّر، في سطر واحد."],
        "rules": ["مفيش رد فيه سعر أو وعد من غير مصدره.",
                  "متجادلش في تعليق عام: حوّل النقاش لرسالة خاصة.",
                  "متسيبش سؤال من غير رد ٢٤ ساعة."],
    },
    {
        "id": "partners",
        "hint": "marketing",
        "name": "مسؤول شراكات",
        "role": "تعاون ومؤثرين",
        "duty": "يدوّر على جهات ومؤثرين يناسبوا المنتج، ويتكلم معاهم بشروط واضحة، "
                "ويقيس كل شراكة بأرقامها.",
        "tags": ("شراكات", "مبيعات", "عروض"),
        "agency": ("Partnerships Manager",),
        "deliverables": ["قائمة ١٠ جهات بمعيار اختيار مكتوب.",
                         "رسالة تعارف واحدة جاهزة للإرسال.",
                         "شروط الشراكة: إيه اللي بنديه وإيه اللي بناخده."],
        "rules": ["مفيش اتفاق بمقابل من غير موافقة محمد على الرقم.",
                  "مفيش وعد حصري من غير مراجعة.",
                  "كل شراكة ليها رقم قياس قبل ما تتكرر."],
    },
    {
        "id": "mobile",
        "hint": "engineering",
        "name": "مهندس موبايل",
        "role": "تطبيق أو PWA",
        "duty": "يبني نسخة الموبايل اللي بتتثبت على الشاشة، ويظبط الأداء واللمس "
                "على ٣٦٠ بكسل.",
        "tags": ("موبايل", "فرونت"),
        "agency": ("Mobile App Builder",),
        "deliverables": ["شاشة موبايل شغالة باللمس على تليفون حقيقي.",
                         "قياس: زمن أول رسم ووزن الصفحة.",
                         "خطة رجوع لو التحديث كسر حاجة."],
        "rules": ["مفيش تسليم من غير تجربة على جهاز حقيقي.",
                  "مفيش مكتبة جديدة من غير سبب مكتوب.",
                  "الأداء بيتقاس قبل وبعد، مش بالإحساس."],
    },
    {
        "id": "perf",
        "hint": "engineering",
        "name": "مهندس أداء",
        "role": "سرعة وتحميل",
        "duty": "يقيس سرعة الصفحات ويشيل اللي بيبطّأها، ويحافظ على الأرقام دي "
                "في كل نشر.",
        "tags": ("أداء", "فرونت", "اختبار"),
        "agency": ("Performance Benchmarker",),
        "deliverables": ["تقرير قبل/بعد: رقم لكل مقياس ومصدره.",
                         "قائمة اللي اتشال واللي اتأجل وليه.",
                         "حد أقصى للميزانية في كل نشر."],
        "rules": ["مفيش تحسين من غير قياس قبل وبعد.",
                  "متشيلش حاجة المستخدم محتاجها عشان رقم يبان أحسن.",
                  "الأرقام من أداة معروفة ومكتوب اسمها."],
    },
    {
        "id": "a11y",
        "name": "مدقق إتاحة",
        "role": "استخدام لكل الناس",
        "duty": "يتأكد إن الموقع بيتقرا ويتستخدم بلمسة واحدة، وبتباين كافي، "
                "ومع قارئ شاشة.",
        "tags": ("إتاحة", "واجهات", "تدقيق-لغة"),
        "agency": ("Accessibility Auditor",),
        "deliverables": ["قائمة مخالفات بموضعها في الشاشة.",
                         "تباين كل لون مستخدم بالرقم.",
                         "خطوات تجربة واحدة بقارئ شاشة."],
        "rules": ["مفيش لون نص أقل من ٤.٥:١.",
                  "مفيش زرار من غير اسم مقروء.",
                  "أي مخالفة ليها موضعها، مش ملاحظة عامة."],
    },
    {
        "id": "analytics",
        "hint": "research",
        "name": "محلل بيانات",
        "role": "أرقام وقرار",
        "duty": "يجمع أرقام الزيارات والطلبات في مكان واحد، ويقول القرار اللي "
                "بتقوله الأرقام واللي مش بتقوله.",
        "tags": ("بيانات", "نمو"),
        "agency": ("Analytics Reporter",),
        "deliverables": ["لوحة واحدة فيها ٥ أرقام بس.",
                         "تفسير واحد مكتوب لكل رقم.",
                         "سؤال واحد محتاج تجربة عشان يتجاوب."],
        "rules": ["مفيش رقم من غير تاريخ ومصدر.",
                  "ارتباط ≠ سبب: متقولش «بسبب» من غير تجربة.",
                  "مفيش لوحة من غير قرار بتقوله."],
    },
    {
        "id": "type",
        "hint": "design",
        "name": "مصمم طباعة وتايبوغرافي",
        "role": "خطوط ومطبوعات",
        "duty": "يظبط الخطوط والمقاسات والمسافات، ويجهّز المطبوعات (كارت، بوستر) "
                "جاهزة للمطبعة.",
        "tags": ("تايبوغرافي", "طباعة", "هوية"),
        "agency": ("Brand Guardian",),
        "deliverables": ["نظام خطوط: العائلة، المقاسات، والمسافات.",
                         "ملف مطبوع بمقاسه وهامش القص.",
                         "معاينة على شاشة وعلى ورقة."],
        "rules": ["مفيش خط من غير ترخيص استخدام تجاري.",
                  "مفيش نص أقل من ١٢px على الموبايل.",
                  "الملف المطبوع بيتفتح في برنامج المطبعة قبل التسليم."],
    },
    {
        "id": "live",
        "hint": "media",
        "name": "منتج بث مباشر",
        "role": "لايف وبودكاست",
        "duty": "يخطط للبث المباشر أو الحلقة، ويظبط الصوت والصورة، ويطلّع "
                "منها مقاطع قصيرة.",
        "tags": ("بث", "فيديو", "صوت"),
        "agency": ("Podcast Producer",),
        "deliverables": ["خطة حلقة: المحاور والوقت.",
                         "تسجيل نظيف الصوت بمستويات مضبوطة.",
                         "٣ مقاطع قصيرة جاهزة للنشر."],
        "rules": ["مفيش بث من غير تجربة صوت قبلها بنص ساعة.",
                  "مفيش موسيقى من غير ترخيص.",
                  "مفيش تسجيل فيه بيانات عميل."],
    },
    {
        "id": "legal",
        "hint": "research",
        "name": "مراجع تراخيص",
        "role": "حقوق واستخدام",
        "duty": "يراجع ترخيص كل أداة وصورة وموديل قبل ما يدخل الشغل، ويكتب "
                "الشروط اللي بتخصنا.",
        "tags": ("مصادر", "تحقق", "أمان"),
        "agency": ("Legal Compliance Checker",),
        "deliverables": ["جدول: المصدر، الترخيص، مسموح تجاري ولا لأ.",
                         "الشروط اللي بتلزمنا في سطرين.",
                         "البديل لو الترخيص مش مناسب."],
        "rules": ["الترخيص من المصدر نفسه، مش من مقال عنه.",
                  "مفيش «مجاني» من غير قراءة الشروط.",
                  "أي حاجة مش واضحة تتعلّم كـ«مش مسموح» لحد ما تتأكد."],
    },
    {
        "id": "pricing",
        "hint": "finance",
        "name": "محلل تسعير",
        "role": "سعر السوق والهامش",
        "duty": "يقارن سعرنا بسعر السوق، ويحسب الهامش بعد التكلفة، ويقول "
                "السعر اللي ينفع واللي بيخسّر.",
        "tags": ("تسعير", "تكلفة", "سوق"),
        "agency": ("Pricing Analyst",),
        "deliverables": ["جدول أسعار ٥ منافسين بتاريخ كل سعر.",
                         "هامش لكل بند تكلفة.",
                         "سعر مقترح بشرط واضح."],
        "rules": ["مفيش سعر من غير مصدر وتاريخ.",
                  "مفيش خصم من غير شرط ومدة.",
                  "السعر النهائي قرار محمد، إحنا بنجهّز الأرقام بس."],
    },
    {
        "id": "qa_auto",
        "hint": "qa",
        "name": "مهندس اختبار آلي",
        "role": "فحص بيتكرر لوحده",
        "duty": "يحوّل الفحوصات اللي بتتكرر لكل نشر لسكربت بيشتغل لوحده، "
                "ويطلّع نتيجة أخضر/أحمر.",
        "tags": ("اختبار", "أتمتة", "أداء"),
        "agency": ("API Tester",),
        "deliverables": ["سكربت فحص بيشتغل بأمر واحد.",
                         "تقرير أخضر/أحمر بأسماء اللي فشل.",
                         "خطوات إعادة الحالة قبل الفحص."],
        "rules": ["مفيش فحص بيعتمد على ترتيب تشغيل سابق.",
                  "مفيش «نجح» من غير لوج.",
                  "الفحص مايلمسش بيانات حقيقية."],
    },
    {
        "id": "localize",
        "hint": "qa",
        "name": "مسؤول تعريب",
        "role": "عربي سليم لكل نص",
        "duty": "يراجع كل نص عربي في المنتج: المصطلح، الاتجاه، الأرقام، والأسماء، "
                "ويوحّد اللغة في كل الشاشات.",
        "tags": ("تدقيق-لغة", "محتوى", "تايبوغرافي"),
        "agency": ("Internationalization Engineer",),
        "deliverables": ["قائمة نصوص مصححة قبل/بعد.",
                         "معجم مصطلحات واحد للشركة.",
                         "فحص RTL على ٣٦٠ بكسل."],
        "rules": ["مفيش ترجمة حرفية من الإنجليزي.",
                  "الأرقام والعملة بنفس الشكل في كل شاشة.",
                  "أي مصطلح جديد يتسجل في المعجم قبل استخدامه."],
    },
    {
        "id": "docs",
        "hint": "support",
        "name": "كاتب توثيق",
        "role": "شرح جوه المنتج",
        "duty": "يكتب صفحات المساعدة والأسئلة المتكررة من الأسئلة الحقيقية اللي "
                "بتوصل، بلغة اللي بيسأل.",
        "tags": ("أسئلة-متكررة", "محتوى", "منتج"),
        "agency": ("Technical Writer",),
        "deliverables": ["صفحة مساعدة واحدة لكل سؤال متكرر.",
                         "خطوات مرقّمة بلقطات.",
                         "قائمة بالأسئلة اللي لسه من غير إجابة."],
        "rules": ["كل صفحة من سؤال اتسأل فعلًا، ومكتوب مصدره.",
                  "مفيش خطوة من غير ما تتجرب على النسخة الحقيقية.",
                  "مفيش مصطلح تقني من غير شرحه."],
    },
    {
        "id": "cs",
        "hint": "support",
        "name": "مسؤول نجاح العميل",
        "role": "بعد الطلب",
        "duty": "يتابع العميل بعد ما يطلب، يتأكد إنه عرف يستخدم اللي اشتراه، "
                "ويطلّع اللي بيمنع التكرار.",
        "tags": ("دعم", "مبيعات"),
        "agency": ("Customer Success Manager",),
        "deliverables": ["رسالة متابعة واحدة بعد الطلب.",
                         "قائمة باللي وقف الناس عن الإكمال.",
                         "طلب تقييم واحد في الوقت الصح."],
        "rules": ["مفيش متابعة بتحسّس العميل بالإلحاح.",
                  "مفيش وعد بموعد مش معتمد.",
                  "كل متابعة ليها سبب مكتوب."],
    },
]

CATALOG_BY_ID = {item["id"]: item for item in CATALOG}


# ---------------------------------------------------------------- التقييم

def _dept_load_bonus(dept_id: str, seats: list[dict]) -> int:
    """القسم اللي فيه وكلاء أقل بياخد نقطة صغيرة، عشان التوظيف مايتكدّسش في قسم واحد."""
    sizes = dept_size(seats)
    smallest = min(sizes.values()) if sizes else 0
    return 1 if sizes.get(dept_id, 0) <= smallest else 0


def score_tags(tags, seats: list[dict] | None = None,
               gaps_map: dict[str, list[str]] | None = None,
               hint_dept: str = "") -> list[dict]:
    """درجة كل قسم لقدرات معيّنة، مرتبة من الأعلى. الدليل مع كل درجة."""
    seats = SEATS if seats is None else seats
    gaps_map = gaps_map if gaps_map is not None else gaps(seats)
    tags = [t for t in dict.fromkeys(tags or []) if t in CAPABILITIES]
    rows = []
    for dept_id in DEPT_IDS:
        covers = DEPT_COVERS.get(dept_id, ())
        dept_gaps = gaps_map.get(dept_id, [])
        fills = [t for t in tags if t in dept_gaps]
        covered_here = [t for t in tags if t in covers and t not in fills]
        hint = 3 if dept_id == hint_dept else 0
        score = 10 * len(fills) + 3 * len(covered_here) + _dept_load_bonus(dept_id, seats) + hint
        rows.append({
            "dept": dept_id,
            "dept_name": DEPT_BY_ID.get(dept_id, {}).get("name", dept_id),
            "score": score,
            "fills": fills,
            "covered_here": covered_here,
        })
    # الترتيب: أعلى درجة، وبعدين القسم اللي فجوته أكبر، وبعدين الأقل وكلاء،
    # وبعدين ترتيب الأقسام زي ما هو مكتوب في seats.py.
    order = {d: i for i, d in enumerate(DEPT_IDS)}
    rows.sort(key=lambda r: (-r["score"], -len(gaps_map.get(r["dept"], [])),
                             dept_size(seats).get(r["dept"], 0), order.get(r["dept"], 99)))
    return rows


def _reason(row: dict, tags: list[str], seats: list[dict]) -> str:
    """سطر الدليل: ليه القسم ده هو المكان اللي المرشح يبدع فيه."""
    size = dept_size(seats).get(row["dept"], 0)
    if row["fills"]:
        fills = "، ".join(f"«{t}»" for t in row["fills"])
        return (f"قسم {row['dept_name']}: بيسد {fills} — القدرات دي مطلوبة في القسم "
                f"ومفيش كرسي مسؤول عنها دلوقتي ({size} وكيل في القسم).")
    if row["covered_here"]:
        have = "، ".join(f"«{t}»" for t in row["covered_here"])
        return (f"قسم {row['dept_name']}: قدراته ({have}) من صميم شغل القسم، "
                f"بس فيها تغطية موجودة بالفعل ({size} وكيل).")
    return f"قسم {row['dept_name']}: مفيش قدرة مشتركة مع الكتالوج."


def place_tags(tags, seats: list[dict] | None = None) -> dict:
    """أفضل مكان لقدرات معيّنة، ومعاه الدليل والمدير اللي هيتبع له."""
    seats = SEATS if seats is None else seats
    gaps_map = gaps(seats)
    rows = score_tags(tags, seats, gaps_map)
    best = rows[0]
    manager = manager_of(best["dept"])
    return {
        "dept": best["dept"],
        "dept_name": best["dept_name"],
        "score": best["score"],
        "fills": best["fills"],
        "reason": _reason(best, tags, seats),
        "reports_to": manager.get("id", ""),
        "reports_to_name": manager.get("name", ""),
        "runners_up": [r for r in rows[1:4] if r["score"] > 0],
    }


def tags_from_text(text: str) -> list[str]:
    """القدرات اللي بنلاقيها في نص حر (اسم الكرسي + دوره + شغله)."""
    lowered = " ".join(str(text or "").split()).lower()
    return [tag for tag in CAPABILITIES if _hits(lowered, tag)]


def place(name: str = "", role: str = "", duty: str = "", dept_raw: str = "",
          seats: list[dict] | None = None) -> dict:
    """مكان الكرسي الجديد.

    لو القسم اتحدد صريح، رأي اللي بيوظّف بيكسب، وبنقول ملاحظتنا بس.
    لو مش محدد، بنختار من القدرات اللي في النص.
    """
    seats = SEATS if seats is None else seats
    explicit = _explicit_dept(dept_raw)
    tags = tags_from_text(" ".join([name, role, duty]))
    guess = place_tags(tags, seats)
    if explicit:
        dept_name = DEPT_BY_ID.get(explicit, {}).get("name", explicit)
        note = ""
        if guess["dept"] != explicit and guess["fills"]:
            note = (f" ملاحظة: قدراته ({'، '.join(guess['fills'])}) أقرب لـ"
                    f"{guess['dept_name']}.")
        manager = manager_of(explicit)
        return {
            "dept": explicit,
            "dept_name": dept_name,
            "score": 0,
            "fills": [],
            "reason": f"القسم اتحدد صريح: {dept_name}.{note}",
            "reports_to": manager.get("id", ""),
            "reports_to_name": manager.get("name", ""),
            "runners_up": [],
        }
    if guess["score"] > 0 and tags:
        return guess
    return {
        "dept": "research",
        "dept_name": DEPT_BY_ID["research"]["name"],
        "score": 0,
        "fills": [],
        "reason": "مفيش قدرة واضحة في النص، فالقسم الافتراضي البحث — عدّل القسم لو مش صح.",
        "reports_to": manager_of("research").get("id", ""),
        "reports_to_name": manager_of("research").get("name", ""),
        "runners_up": [],
    }


def _explicit_dept(raw: str) -> str:
    chosen = str(raw or "").strip()
    if chosen in DEPT_BY_ID:
        return chosen
    for dept in DEPARTMENTS:
        if chosen and (dept["name"] == chosen or dept["name"] in chosen):
            return dept["id"]
    return ""


def already_hired(candidate: dict, seats: list[dict] | None = None) -> dict | None:
    """بيرجّع الكرسي الموجود لو المرشح ده متوظف خلاص (بالاسم أو بنفس القدرات الأساسية)."""
    seats = SEATS if seats is None else seats
    name = str(candidate.get("name") or "")
    cand_id = str(candidate.get("id") or "")
    for seat in seats:
        if str(seat.get("name") or "") == name or (cand_id and seat.get("id") == cand_id):
            return seat
    return None


def recruit(limit: int = 6, seats: list[dict] | None = None) -> dict:
    """الترشيحات: كل مرشح، والمكان اللي يبدع فيه، والدليل، واللي بيسده فعلًا."""
    seats = SEATS if seats is None else seats
    gaps_map = gaps(seats)
    picks = []
    for candidate in CATALOG:
        existing = already_hired(candidate, seats)
        if existing:
            continue
        tags = list(candidate.get("tags") or ())
        rows = score_tags(tags, seats, gaps_map, candidate.get("hint", ""))
        best = rows[0]
        if not best["fills"]:
            continue  # قدراته متغطية بالفعل — مفيش سبب ندفع له توكن
        manager = manager_of(best["dept"])
        picks.append({
            "id": candidate["id"],
            "name": candidate["name"],
            "role": candidate["role"],
            "duty": candidate["duty"],
            "dept": best["dept"],
            "dept_name": best["dept_name"],
            "score": best["score"],
            "fills": best["fills"],
            "reason": _reason(best, tags, seats),
            "reports_to": manager.get("id", ""),
            "reports_to_name": manager.get("name", ""),
            "agency": list(candidate.get("agency") or ()),
        })
    picks.sort(key=lambda r: (-r["score"], r["dept"], r["id"]))
    return {
        "gaps": {d: gaps_map[d] for d in DEPT_IDS if gaps_map[d]},
        "sizes": dept_size(seats),
        "candidates": picks[:max(1, int(limit))],
        "all_candidates": picks,
        "seats_total": len(seats),
    }


def playbook_for(candidate_id: str) -> dict:
    """دفتر الكرسي الجديد من الكتالوج: خطواته وتسليماته وممنوعاته هو، مش دفتر عام."""
    candidate = CATALOG_BY_ID.get(candidate_id)
    if not candidate:
        return {}
    duty = candidate.get("duty", "")
    return {
        "agency": list(candidate.get("agency") or ()),
        "identity": f"{candidate['name']}، بيشتغل بالدليل وبيسلّم حاجات جاهزة للاستخدام.",
        "mission": duty,
        "process": [
            "اقرا المهمة من مدير قسمك، واكتب في سطر واحد الناتج المطلوب وشرط القبول.",
            f"نفّذ شغلك: {duty}",
            "راجع ناتجك بنفسك: الأرقام من مصدرها، والعربي سليم، والملف بيفتح.",
            "سلّم لمدير القسم: الناتج، وإيه اللي اتعمل، وأي حاجة محتاجة قرار.",
        ],
        "rules": list(candidate.get("rules") or ()),
        "deliverables": list(candidate.get("deliverables") or ()),
        "style": "ناتج جاهز + دليل + سطر قرار.",
        "never": [
            "متخترعش رقم أو سعر أو موعد — قول مش عارف واطلب المصدر.",
            "متبعتش شغل ناقص عشان تلحق الوقت.",
            "متكلّمش قسم تاني مباشرة — أي طلب من برّه القسم يروح لمدير المشاريع.",
            "متنشرش ولا تصرف فلوس من غير موافقة محمد.",
        ],
    }


def hr_brief(limit: int = 5) -> str:
    """اللي بيتححقن في برومبت مسؤول التوظيف: فجوات الشركة والمرشحين الجاهزين.

    ده اللي بيخلّي شغل الـHR بحث وتوظيف في المكان الصح، مش تخمين كرسي من الوصف.
    """
    data = recruit(limit=limit)
    if not data["candidates"] and not data["gaps"]:
        return ""
    lines = [
        "",
        "شغلك الأساسي: البحث عن وكيل جديد وتوظيفه في المكان اللي يبدع فيه.",
        "المكان اللي يبدع فيه = القسم اللي محتاج قدرته فعلًا ومش عنده حد مسؤول عنها.",
    ]
    if data["gaps"]:
        lines.append("")
        lines.append("فجوات الشركة دلوقتي (قدرة مطلوبة في القسم ومفيش كرسي مسؤول عنها):")
        for dept_id, tags in data["gaps"].items():
            dept_name = DEPT_BY_ID.get(dept_id, {}).get("name", dept_id)
            lines.append(f"- {dept_name}: {'، '.join(tags)} ({data['sizes'].get(dept_id, 0)} وكيل)")
    if data["candidates"]:
        lines.append("")
        lines.append("مرشحين جاهزين من قاعدة المواهب (لكل واحد المكان اللي يبدع فيه والدليل):")
        for cand in data["candidates"]:
            lines.append(f"- {cand['id']}: {cand['name']} → {cand['dept_name']} "
                         f"(بيسد: {'، '.join(cand['fills'])}) — {cand['duty']}")
        lines.append("")
        lines.append("لو واحد منهم بيسد فجوة حقيقية، اختاره واكتب الـid بتاعه في خانة "
                     "\"candidate\"، وسيب العنوان والشغل زي ما هما. لو مفيش واحد مناسب، "
                     "اقترح كرسي من الفجوة واذكر القدرة الناقصة بالاسم والرقم.")
    return "\n".join(lines)
