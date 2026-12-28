# دمج agency-agents في كراسي الشركة

المصدر: <https://github.com/msitarzewski/agency-agents> — رخصة MIT، حقوق ٢٠٢٥ Michael Sitarzewski.
النص الكامل للرخصة في `THIRD-PARTY-NOTICES.md`.

## اللي اتعمل بالظبط

الريبو فيه ٣٣٣ ملف وكيل على ١٨ قسم. الشركة عندها ٤٧ وكيل على ١١ قسم، منهم ١١ مدير قسم.
الدمج مش نسخ: لكل كرسي اتاخد **أقرب وكيل واحد أو اتنين** من عندهم، واتحوّل هيكله للعربي:

- الدور والمسؤولية (موجود أصلًا في `seats.py`).
- خطوات الشغل بالترتيب.
- التسليمات اللي لازم تطلع مع الشغل.
- الممنوعات (اللي الوكيل بتاعهم بيسميها Critical Rules).

كله محفوظ في `company/playbooks.py`، وبيتحقن في برومبت الكرسي من `company/agents.py`
عن طريق `rules_block(seat_id)`. البرومبت بيتبني كده:

```
شخصية الكرسي + سياق الشركة + الوظيفة
+ طريقة الشغل (٤ خطوات)
+ لازم تسلّم (٣–٤ حاجات)
+ ممنوع تمامًا (٣–٤ حاجات)
+ الزاوية المطلوبة في النسخة دي
```

مفيش وكيل من الـ٣٣٣ اتضاف ككرسي، ومفيش قسم جديد اتفتح، ومفيش نص إنجليزي دخل في برومبت
بيتبعت لموديل عربي. الحالة والسجل وصيغة `state.json` / `log.json` زي ما هي.

## خريطة الكراسي

| الكرسي | القسم | الوكيل/الوكلاء في agency-agents | اللي اتاخد منه |
| --- | --- | --- | --- |
| مدير المشاريع `orchestrator` | الإدارة | Agents Orchestrator، Project Shepherd | شرط القبول لكل مهمة، سقف المحاولات، تسليم سياق كامل |
| مدير المنتج `product` | الإدارة | Product Manager، Sprint Prioritizer | المشكلة قبل الحل، مقياس نجاح لكل اقتراح، «لا» واضحة |
| مصمم واجهات `ui` | التصميم | UI Designer، UX Architect | نظام تصميم وتوكنز، كل الحالات، تباين ٤.٥:١، هدف لمس ٤٤px |
| مصمم هوية `brand` | التصميم | Brand Guardian | الاستراتيجية قبل الشكل، قواعد استخدام، حماية الهوية |
| مصمم حركة `motion` | التصميم | Visual Storyteller، Performance Benchmarker | الحركة ليها معنى، خصائص رخيصة، reduced-motion |
| مسؤول صور `art` | التصميم | Image Prompt Engineer، Inclusive Visuals Specialist | بريف بصري وبرومبت كامل، مراجعة الناتج، الترخيص |
| مهندس فرونت `frontend` | الهندسة | Frontend Developer، Internationalization Engineer | كومبوننتس، موبايل-أول، خصائص منطقية للاتجاه، قياس CWV |
| مهندس باك `backend` | الهندسة | Backend Architect | المخطط قبل الكود، عقد الـAPI، خطة الفشل والترحيل |
| مهندس تشغيل `devops` | الهندسة | DevOps Automator، Incident Response Commander | نسخة مرقّمة، نشر من الشجرة الصح، قياس بعد النشر، رجوع معروف |
| مهندس أتمتة `automation` | الهندسة | Workflow Architect، Automation Governance Architect | خريطة المسار، قرار واحد (موافقة/تجربة/رفض)، مالك وخطوة رجوع |
| بوابة الجودة `reviewer` | الجودة | Reality Checker، UI Finish-Gate Reviewer، Code Reviewer | «محتاج شغل» افتراضيًا، دليل مش انطباع، ملاحظات بموضعها ومرتبة |
| مختبر موبايل `qa_mobile` | الجودة | Evidence Collector، Performance Benchmarker | صورة ورقم لكل ملاحظة، خطوات تكرار، قياس زمن التحميل |
| مدقق عربي `qa_arabic` | الجودة | Internationalization Engineer | عزل bidi، تنسيق أرقام باللغة، خصائص منطقية، التمدد على ٣٩٠ |
| مسؤول أمان `security` | الجودة | Secrets & Credential Hygiene، AI-Generated Code Auditor، AppSec | مفيش سر في اللوج، تدوير الأول وبعدين تنظيف، فحص مكتوب |
| كاتب محتوى `copywriter` | التسويق | Content Creator | هوك أولا، نسخة بديلة للاختبار، مفيش سعر مش من محمد |
| مسؤول سوشيال `social` | التسويق | Instagram Curator، Social Media Strategist | فورمات ومقاسات، كابشن وسؤال، وقت نشر وقياس |
| مسؤول إعلانات `ads` | التسويق | Paid Social Strategist، Tracking & Measurement | هيكل الحملة، كرييتيف أصلي للمنصة، حدث تحويل قبل أي صرف |
| محلل نمو `growth` | التسويق | Growth Hacker، Analytics Reporter | مقياس أساسي، نقطة التسريب، تجربة واحدة، ارتباط ≠ سبب |
| منتج فيديو `video` | الميديا | Short-Video Editing Coach، Video Optimization | هدف ومقاس، ترتيب على الحكاية، فحص النسخة كاملة |
| مهندس صوت `audio` | الميديا | Focus Music Architect، Short-Video Editing Coach | بلا كلام في الخلفية، مزيج مرتب، فحص على الموبايل |
| محرر صور `photo` | الميديا | Visual Storyteller، Accessibility Auditor | قص وتعريض ومقاسات، نص بديل، مصدر وترخيص |
| باحث سوق `market` | البحث | Trend Researcher، Business Strategist، Pricing Analyst | سؤال قبل بحث، ٣ مصادر بتاريخها، قرار واحد |
| باحث مصادر `sources` | البحث | Legal Compliance Checker، Research Synthesist، Tool Evaluator | ترخيص من المصدر نفسه، تجربة الأداة، نص الترخيص مكتوب |
| المحدّث `updater` | البحث | Tool Evaluator، Trend Researcher | مصادر رسمية، تقييم الحد المجاني والترخيص، خطوة تحقق لكل اقتراح |
| مسؤول مبيعات `sales_lead` | المبيعات | Sales Outreach، Discovery Coach | سؤال قبل الرد، خطوة واحدة للعميل، متابعة بنتيجة |
| مهندس العرض والسعر `offer` | المبيعات | Offer & Lead Gen Strategist، Deal Strategist | عرض صفحة واحدة، اعتراضات وردودها، خصم بشرط وتاريخ |
| محلل خط المبيعات `pipeline` | المبيعات | Pipeline Analyst، Discovery Coach | مراحل الليد، أكبر وقفة، نسبة التحويل |
| مسؤول دعم عملاء `support_agent` | الدعم | Support Responder | المشكلة في سطر، خطوات مرقّمة، سؤال إقفال |
| كاتب إجابات جاهزة `faq` | الدعم | Support Responder، Technical Writer | أسئلة متكررة فعلًا، إجابة في ٣ جمل |
| مسؤول شكاوى واسترجاع `returns` | الدعم | Retail Customer Returns، Customer Service | شرط الاسترجاع قبل القرار، تسجيل السبب المتكرر |
| محاسب ومتابع فلوس `accountant` | المالية | Finance Tracker، Bookkeeper & Controller | كل حركة بمصدرها، مبالغ غير مطابقة معلّمة |
| محلل تكلفة وهامش `unit_econ` | المالية | Financial Analyst، FP&A Analyst | تكلفة الطلب ببنودها، هامش لكل حملة |
| مسؤول فواتير ومدفوعات `billing` | المالية | Accounts Payable Agent، Finance Tracker | فاتورة من عرض معتمد، مطابقة دفع |
| مركّب ملاحظات العملاء `feedback` | المنتج | Feedback Synthesizer | تصنيف وتكرار، تغيير واحد بدليل |
| محدد أولويات `priorities` | المنتج | Sprint Prioritizer، Product Manager | أثر مقابل جهد، و«مش هيتعمل» صريحة |
| مهندس أول تجربة `first_run` | المنتج | DX Engineer، Behavioral Nudge Engine | مسار المستخدم، شيل الخطوات الزايدة، وقت الوصول |
| مدير قسم التصميم `mgr_design` | التصميم | Studio Producer، Project Shepherd | توزيع الشغل، مراجعة قبل الخروج، حدود القسم |
| مدير قسم الهندسة `mgr_engineering` | الهندسة | Studio Producer، Project Shepherd | نفس الهيكل + مراجعة خطة النشر |
| مدير قسم الجودة `mgr_qa` | الجودة | Studio Producer، Project Shepherd | نفس الهيكل + جمع النتايج بالأرقام |
| مدير قسم التسويق `mgr_marketing` | التسويق | Studio Producer، Project Shepherd | نفس الهيكل + رسالة واحدة في كل قناة |
| مدير قسم الميديا `mgr_media` | الميديا | Studio Producer، Project Shepherd | نفس الهيكل + مقاسات وتراخيص |
| مدير قسم البحث `mgr_research` | البحث | Studio Producer، Project Shepherd | نفس الهيكل + مصدر وتاريخ لكل رقم |
| مدير قسم المبيعات `mgr_sales` | المبيعات | Studio Producer، Project Shepherd | نفس الهيكل + مراجعة السعر والوعد |
| مدير قسم الدعم `mgr_support` | الدعم | Studio Producer، Project Shepherd | نفس الهيكل + مراجعة الردود |
| مدير قسم المالية `mgr_finance` | المالية | Studio Producer، Project Shepherd | نفس الهيكل + مطابقة الأرقام |
| مدير قسم المنتج `mgr_product` | المنتج | Studio Producer، Project Shepherd | نفس الهيكل + قرار بدليل |
| مسؤول التوظيف `hr` | الإدارة | Recruitment Specialist، Workflow Architect | فجوة من السجل، كرسي واحد بمبرر، موافقة المالك |

كراسي مالقاش لها وكيل قريب عندهم: **مصمم حركة**، **مهندس صوت**، **محرر صور**.
دي مفيش لها وكيل مطابق في الـ٣٣٣، فاتاخد أقرب وكيل (سرد بصري، موسيقى تركيز، أصول بصرية)
واتضاف عليه شغل الكرسي نفسه.

## التنظيم الإداري

الشركة مش قائمة كراسي مسطحة. كل قسم ليه **مدير** (١١ مدير: ١٠ وكلاء + إنستنكت
للإدارة)، وتحته موظفينه:

- المدير بيستلم شغل قسمه من **مدير المشاريع**، ويوزّعه على موظفينه ببريف لكل واحد،
  وبيراجع تسليماتهم قبل ما تطلع من القسم. الدور ده مبني على **Studio Producer**
  و**Project Shepherd** (توزيع، مراجعة، تسليم سياق كامل).
- **الأقسام معزولة**: برومبت الموظف فيه قسمه بس، ومكتوب فيه إنه ملكش تعامل مباشر
  مع أقسام تانية، وأي طلب من برّه القسم يروح لمدير المشاريع أو بوابة الجودة أو
  المالك. الشركة كلها مش مكتوبة في برومبته.
- **مسؤول التوظيف (HR)** في الإدارة، مبني على **Recruitment Specialist** و
  **Workflow Architect**: بيبص على أرقام السجل، يحدد الفجوة، ويقترح كرسي واحد
  بمبرر وخطة تحقق. زي المحدّث بالظبط: **بيقترح بس**، ومحمد اللي بيوافق، وعمره ما
  بيضيف كرسي لوحده.

الـpipeline بقى: مدير المشاريع → مدير القسم (توزيع) → الموظفين بالتوازي →
بوابة الجودة (اختيار أو دمج) → مدير المشاريع. والتوظيف والمحدّث بيشتغلوا في نفس
الدورة كاقتراحات مستنية موافقة.

## الـ١٨ قسم: إيه اللي ناقص ومستاهل يتضاف

الأقسام عندهم: academic, design, engineering, finance, game-development, gis, healthcare,
marketing, paid-media, product, project-management, research, sales, security,
spatial-computing, specialized, support, testing.

| القسم | عند الشركة؟ | يستاهل؟ |
| --- | --- | --- |
| design | أيوه (التصميم) | مغطى |
| engineering | أيوه (الهندسة) | مغطى |
| marketing | أيوه (التسويق) | مغطى |
| research | أيوه (البحث) | مغطى |
| security | أيوه (جوّه الجودة والأمان) | مغطى |
| testing | أيوه جزئيًا (الجودة والأمان) | ناقصه كرسي قياس أداء ووصول مستقل |
| paid-media | أيوه جزئيًا (مسؤول إعلانات) | اتغطى في البرومبت، مش محتاج كرسي |
| product | أيوه جزئيًا (مدير المنتج) | ناقصه مركّب ملاحظات العملاء |
| project-management | أيوه جزئيًا (مدير المشاريع) | مغطى |
| sales | أيوه (اتضاف) | ٣ كراسي: مبيعات، عرض وسعر، خط مبيعات |
| support | أيوه (اتضاف) | ٣ كراسي: دعم، إجابات جاهزة، شكاوى واسترجاع |
| finance | أيوه (اتضاف) | ٣ كراسي: محاسب، تكلفة وهامش، فواتير ومدفوعات |
| product | أيوه (اتضاف) | ٣ كراسي: ملاحظات، أولويات، أول تجربة |
| specialized | لأ | منه: محلل تسعير، ومولّد مستندات (كرت PDF) — مصادر للكراسي مش كراسي |
| academic | لأ | مش محتاج دلوقتي (الإحصائي يفيد لو التجارب كترت) |
| game-development / gis / healthcare / spatial-computing | لأ | مالهمش علاقة بشغل الشركة |

### اللي اتضاف فعلًا: ٤ أقسام و١٢ كرسي

محمد قال «كلهم»، فالأربعة اتضافوا كأقسام كاملة، كل قسم ٣ كراسي عشان يقدر يطلّع
٣ مرشحين من نفسه في أي مهمة:

1. **المبيعات** — مسؤول مبيعات، مهندس العرض والسعر، محلل خط المبيعات.
2. **الدعم** — مسؤول دعم عملاء، كاتب إجابات جاهزة، مسؤول شكاوى واسترجاع.
3. **المالية** — محاسب ومتابع فلوس، محلل تكلفة وهامش، مسؤول فواتير ومدفوعات.
4. **المنتج** — مركّب ملاحظات العملاء، محدد أولويات، مهندس أول تجربة.

الترتيب ده هو نفسه أولوية الشغل: المبيعات أولًا لأنها الفرق بين زيارات وطلبات،
وبعدها الدعم والمالية والمنتج. كلمات القسم في `DEPT_KEYWORDS` اتظبطت عشان
«فاتورة» تروح للمالية و«شكوى» للدعم و«عرض سعر» للمبيعات، مش كله للتسويق.

مش محتاج كراسي من: game-development، gis، healthcare، spatial-computing، academic.

## أقوى الوكلاء لڤاولي كأول عميل

- **Internationalization Engineer** — نفس عيب العدّاد «٠١ / ١٥» والاتجاه في RTL،
  والأرقام والشرطة. ده أدق حاجة في الريبو لمشكلة متكررة عند محمد.
- **UI Finish-Gate Reviewer + Evidence Collector** — عشان الشغل بيتقفل بالقياس
  على ٣٩٠ وبصورة، مش بالإحساس.
- **Instagram Curator + Short-Video Editing Coach + Paid Social Strategist** —
  القنوات اللي بيبيع بيها فعلًا: ريلز وانستجرام وإعلان مدفوع.
- **Pricing Analyst** — سعر الڤاولي لسه مفتوح، والسوق ٢٠٠–٨٠٠ جنيه؛
  القسم ده بيجبر على حساب قبل رقم.
- **Image Prompt Engineer** — خلفيات وقوالب بصور حقيقية مش مرسومة بالكود.
- **Document Generator** — كرت A6 PDF بالعربي اللي طلبه قبل كده.
- **Sales Outreach** — الليد اللي بيسأل في الواتساب ومش بيكمّل.

## إزاي تعدّل

كل حاجة في `company/playbooks.py`. تعديل خطوة أو ممنوعة = تعديل نص عربي هناك،
ومن غير أي تغيير في الـpipeline. لو عايز كرسي جديد: أضفه في `seats.py` وضيف له
مدخل في `playbooks.py`، وبعدها ظهر في صفحة المكتب لوحده.
