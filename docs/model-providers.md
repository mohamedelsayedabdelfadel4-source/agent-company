# الموديلات كموظفين: سجل المزوّدين، الحدود، وعقد الصفحة

محمد طلب إن ChatGPT وجيميناي وكلود وكوين وميوز وWabi ومانوس وCue وديب سيك وجروك
يبقوا موظفين حقيقيين في الشركة (٢٨ ديسمبر ٢٠٢٦). الملف ده فيه الحقيقة من التوثيق
الرسمي لكل واحد، وبعده الكود وعقد الصفحة.

الكود: `company/llm.py` (السجل والنداء) و`company/providers.json` (اللي الصفحة بتقراه)
و`tests/check_providers.py` (البوابة) و`tests/smoke_provider.py` (نداء حقيقي لمزود واحد).

## الجدول

| الموظف | API عام | الموديل الحالي | فري تير | المفتاح منين | ينفع موظف حقيقي؟ |
| --- | --- | --- | --- | --- | --- |
| جيميناي | أيوه | `gemini-helium`، `gemini-4-hydrogen`، `gemini-3.5-flash-lite` | أيوه، مجاني بالكامل على الموديلين الأولانيين | aistudio.google.com/apikey | أيوه، وشغال دلوقتي |
| شات جي بي تي | أيوه | `gpt-6-luna`، `gpt-6.1-terra`، `gpt-6.2-sol`، `gpt-6.3-astra` | لا. دفع مقدّم أقل شحنة ٥ دولار | platform.openai.com/api-keys | أيوه بمسار API |
| كلود | أيوه | `claude-haiku-5-5`، `claude-sonnet-5-6`، `claude-opus-5-6`، `claude-fable-5-2` | لا. كريدت مقدّم، والاشتراكات فيها كريدت API شهري | platform.claude.com/settings/keys | أيوه بمسار API |
| ديب سيك | أيوه | `deepseek-flash`، `deepseek-v4-pro` | لا. رصيد مقدّم وأرخص السوق، والأوف-بيك نص السعر | platform.deepseek.com/api_keys | أيوه |
| جروك | أيوه | `grok-4.3` (الأرخص)، `grok-4.5`، `grok-4.6`، `grok-4.7` | لا. كريدت مقدّم، والتوثيق مبيذكرش رصيد مجاني | console.x.ai | أيوه |
| كوين | أيوه | `qwen3.8-flash`، `qwen3.7-plus`، `qwen4-max` | فري كوتا للمستخدم الجديد: مليون توكن لكل موديل، ٩٠ يوم، منطقة سنغافورة بس | modelstudio console | أيوه، بس محتاج `QWEN_BASE_URL` كامل |
| ميوز | أيوه (Meta Model API) | `muse-ember-1.1`، `muse-spark-1.3`، `muse-wonder-1.0` | لا. دفع بالاستخدام من غير حد أدنى | dev.meta.ai | أيوه |
| مانوس | أيوه (API مهام v2) | مش موديل، مهمة | كريدت، والخطة المجانية كريدتها محدود | إعدادات Manus Developers | أيوه بس بطيء وبياكل كريدت |
| أوبن راوتر (وسيط) | أيوه | ٤٩١ موديل، منهم ١٨ مجاني | أيوه على الموديلات `:free` بسقف طلبات يومي | openrouter.ai/keys | أيوه، أرخص طريق لكذا موظف |
| Groq | أيوه | `llama-3.3-70b-versatile` | فري تير محدود يوميًا | console.groq.com/keys | أيوه (كان موجود كاحتياطي) |
| إنفرواي (Inferway) | أيوه | `qwen/qwen4-35b-a3b-uncensored` | مجاني، متحقق إنه شغال بمفتاح محمد | inferway.ai | أيوه، أول السلّم المجاني |
| فري موديل (FreeModel) | أيوه | `claude-haiku-5.5` (متحقق)، `gpt-6-luna`، `gpt-6.2-astra`، `grok-4.7`، `glm-5.3-flash`، `deepseek-v4.1-flash-1017` | مليون توكن مجاني كل ٣٠ يوم | freemodel.in | أيوه، تاني السلّم |
| ماليبو (Malibu) | أيوه | `glm-5.3-flash-free` بس | الموديل ده مجاني ومتحقق؛ الـuncensored بيرجع 402 على المجاني | malibu.tech | أيوه، تالت السلّم |
| إنفرافت (Inferaft) | أيوه | `deepseek-v4.1-flash` | مجاني بس بسقف يومي لكل شبكة | inferaft.com | أيوه، آخر السلّم |
| وابي | **لا** | — | — | — | **لا**. تطبيق مساعد شخصي مالوش API عام |
| كيوه | **لا** | — | — | — | **لا**. تطبيق وكلاء من Manus مالوش API عام |

### تفاصيل بتفرق في الحساب

- **شات جي بي تي:** صفحة الحدود الرسمية فيها طبقة اسمها Free (جغرافيا مسموحة، سقف
  استخدام ١٠٠ دولار في الشهر)، بس الـAPI نفسه دفع مقدّم ومفيش رصيد مجاني مضمون.
  عمليًا: مدفوع.
- **كلود:** مفيش فري تير للـAPI. اللي عنده اشتراك Max أو Ultra أو Team بياخد كريدت
  API شهري يتحوّل للحساب.
- **كوين:** الفري كوتا مربوطة بمنطقة سنغافورة، والعنوان فيه رقم الـworkspace، فالمفتاح
  لوحده مش كفاية.
- **ميوز:** موديلات Contributor (اللي بتوافق على استخدام شغلك للتدريب) اتشالت من
  الـAPI في ١٦ ديسمبر ٢٠٢٦. اللي فاضل Standard بس.
- **مانوس:** API مهام غير متزامن: `task.create` ثم polling على `task.detail` ثم
  `task.listMessages`. بياخد دقايق وبيستهلك كريدت، فمش زي موديل محادثة.
- **أوبن راوتر:** مفتاح واحد يفتح ٤٩١ موديل، بس المجاني كله أوزان مفتوحة (Gemma 4،
  Nemotron، وغيرهم). مفيش نسخة مجانية من OpenAI ولا Anthropic ولا DeepSeek ولا Grok.
  اللي عايز موديل منهم بيدفعه.
- **المجانيين الأربعة (٢٨ ديسمبر ٢٠٢٦):** محمد جاب مفاتيح Inferway وFreeModel
  وMalibu وInferaft، وكلهم متوافقين مع OpenAI (`POST {base}/chat/completions`
  ومفتاح Bearer). اللي اتحقق فعلًا: Inferway شغال، وFreeModel بـ`claude-haiku-5.5`
  شغال، وMalibu بـ`glm-5.3-flash-free` شغال. موديل Malibu الـuncensored بيرجع
  402 على الخطة المجانية فمش في القايمة أصلًا. Inferaft مفتاحه سليم بس المجاني
  مربوط بسقف يومي لكل شبكة، فعناوين GitHub Actions المشتركة ممكن تلاقيه خلصان
  من ناس تانية — عشان كده هو آخر السلّم مش أوله.
- **موديلات التفكير والتوكنز:** الأربعة بيفكّروا قبل ما يردّوا، والتفكير بياكل
  من `max_tokens`. سقف صغير بيرجع `content` فاضي والتفكير في `reasoning_content`.
  الكود بيفرض حد أدنى ١٠٢٤ توكن للمزوّدين دول مهما كان المطلوب (حتى لو سقف
  الطلب في اللوحة ٨٠٠)، ولو الرد رجع فاضي والتفكير موجود بيعيد مرة واحدة بسقف
  أكبر (لحد ٤٠٩٦) قبل ما يعدّي للي بعده في السلّم. التفكير نفسه عمره ما بيتعرض
  كإجابة.
- **وابي وكيوه:** الاتنين تطبيقات مستهلك. وابي عنده Custom MCPs يعني هو اللي بيتصل
  بأدواتك، مش العكس. كيوه وكلاء بتليفون ومحفظة وإيميل، من غير توثيق مطورين. أي حد
  يقول إنهم ينفعوا موظفين لازم يورّي توثيق API عام، ومفيش.

### المسارات التلاتة لكل مزود

| المزود | ١) API مباشر | ٢) وسيط | ٣) متصفح |
| --- | --- | --- | --- |
| جيميناي | أيوه | مفيش داعي | — |
| شات جي بي تي | أيوه | أوبن راوتر (مدفوع) | — |
| كلود | أيوه | أوبن راوتر (مدفوع) | — |
| ديب سيك | أيوه | أوبن راوتر (مدفوع) | — |
| جروك | أيوه | أوبن راوتر (مدفوع) | — |
| كوين | أيوه | — | — |
| ميوز | أيوه | — | — |
| مانوس | أيوه (مهام) | — | — |
| وابي | لا | لا | متصفح بس: بطيء وبيتكسر، ومش موظف حقيقي |
| كيوه | لا | لا | متصفح بس: بطيء وبيتكسر، ومش موظف حقيقي |

المسار التالت مش حل نضيف، وبنقوله صريح: أي شغل على المتصفح بيقف أول ما الموقع
يتغيّر، وبياكل وقت، ومش ممكن يتقاس.

## المصادر

- OpenAI، الأسعار: https://developers.openai.com/api/docs/pricing
- OpenAI، الحدود والطبقات: https://developers.openai.com/api/docs/guides/rate-limits
- Gemini، الأسعار (Helium وHydrogen مجانيين): https://ai.google.dev/gemini-api/docs/pricing
- Gemini، الموديلات: https://ai.google.dev/gemini-api/docs/models
- Gemini، الحدود: https://ai.google.dev/gemini-api/docs/rate-limits
- Claude، الأسعار: https://platform.claude.com/docs/en/about-claude/pricing
- Claude، الموديلات: https://platform.claude.com/docs/en/models/overview
- Claude، كريدت الاشتراكات: https://platform.claude.com/docs/en/about-claude/api-credits-for-subscribers
- DeepSeek، الأسعار والموديلات: https://api-docs.deepseek.com/quick_start/pricing/
- Grok، الأسعار: https://docs.grok.com/developers/pricing
- Grok، الموديلات: https://docs.grok.com/developers/models
- Grok، الفواتير والكريدت المقدّم: https://docs.grok.com/console/billing
- Qwen، الفري كوتا: https://www.alibabacloud.com/help/en/model-studio/new-free-quota
- Qwen، العنوان المتوافق مع OpenAI: https://www.alibabacloud.com/help/en/model-studio/compatibility-of-openai-with-dashscope
- Qwen، الموديلات: https://www.alibabacloud.com/help/en/model-studio/models
- Muse، نظرة عامة: https://dev.meta.ai/docs/overview
- Muse، الأسعار والحدود: https://dev.meta.ai/pricing
- Muse، مرجع الـAPI: https://dev.meta.ai/docs/api-reference
- Manus، مقدمة الـAPI: https://open.manus.ai/docs/v2/introduction
- Manus، المصادقة: https://open.manus.ai/docs/v2/authentication
- Manus، إنشاء مهمة: https://open.manus.ai/docs/v2/task.create
- Manus، تفاصيل مهمة: https://open.manus.ai/docs/v2/task.detail
- Manus، الحدود: https://open.manus.ai/docs/v2/rate-limits
- Manus، الخطط والكريدت: https://manus.im/docs/introduction/plans
- OpenRouter، البدء: https://openrouter.ai/docs/quickstart
- OpenRouter، الحدود: https://openrouter.ai/docs/api-reference/limits
- OpenRouter، الموديلات المجانية: https://openrouter.ai/docs/guides/routing/model-variants/free
- كتالوج OpenRouter الحي (٤٩١ موديل، ١٨ مجاني وقت التحقق): https://openrouter.ai/api/v1/models
- Wabi: https://wabi.ai/ و https://techcrunch.com/2026/09/29/ai-powered-app-maker-wabi-pivots-to-a-messaging-experience/
- Cue: https://cue.im/ و https://help.cue.im/en/

## الكود: إزاي الكرسي بيتحدد له مزود

- السجل `PROVIDERS` في `company/llm.py`: لكل مزود طريقة نداء (`kind`)، عنوان، اسم
  متغير المفتاح، لينك جلب المفتاح، الموديلات، والفري تير.
- الكرسي في `company/seats_extra.json` يقدر يشيل `provider` و`model`. من غيرهم =
  جيميناي زي الأول، فمفيش أي كرسي قديم بيتأثر.
- `seat_binding(cfg, seat)` بيرجّع حالة واحدة: `ready` أو `needs_key` أو `no_api`
  أو `unknown`.
- الكرسي اللي حالته `needs_key`: `company/pipeline.py` بيستبعده من مجموعة المرشحين،
  ولو وصل له بيسجّله «محتاج مفتاح» ويكمّل بكرسي تاني. مابيسقطش التشغيل.
- النداء بيروح للمزود من `LLM.complete(..., seat=seat)`. لو مزود الكرسي وقع
  (402 رصيد خلص، 401/403 مفتاح مرفوض أو شبكة محظورة، 404 موديل مش موجود،
  429 زحمة/سقف، 5xx، أو رد فاضي)، الشغل بيكمل على باقي السلّم المجاني ثم
  جيميناي/Groq، والنتيجة فيها `fallback_from` و`fallback_reason` بيقولوا وقع
  مين وليه. اللي يقع بـ402/401/سقف يومي بيتقفل لباقي التشغيل، و429 الزحمة
  بيقفل دقيقة (أو قد `Retry-After`) بس، عشان مانخبطش في نفس الحيطة كل نداء.
- **السلّم الافتراضي:** أي نداء مش مربوط بكرسي له مزود صريح بيروح بالترتيب:
  Inferway ثم FreeModel ثم Malibu ثم Inferaft ثم جيميناي (بسلّم موديلاته) ثم
  Groq. اللي مفتاحه مش موجود بيعدّي. كرسي مربوط بجيميناي صراحة بيبدأ بجيميناي
  والمجانيين احتياطه. كرسي من غير مزود ومفيش مفتاح جيميناي بس فيه مفتاح مجاني:
  حالته `ready` على أول مزود مجاني جاهز، والشركة بتشتغل حية بمفتاح مجاني لوحده
  (وضع التجربة بقى مربوط بغياب أي مفتاح خالص، مش بغياب مفتاح جيميناي).
- `publish.py` بيحط في `state.json`: `providers[]` (حالة كل مزود) وكل كرسي بياخد
  `provider` و`provider_status` و`provider_reason` و`model`.
- `hire.py` بقى بياخد `PROVIDER` و`MODEL`: بيرفض مزود مش في السجل، ويرفض مزود مالوش
  API عام، ويرفض موديل مش في لستة مزوّده.
- المفاتيح في أسرار جيت هب بس: `INFERWAY_API_KEY`، `FREEMODEL_API_KEY`،
  `MALIBU_API_KEY`، `INFERAFT_API_KEY` (المجانيين الأربعة، والموديل اختياريًا
  بـ`INFERWAY_MODEL` وأخواته)، و`OPENAI_API_KEY`، `ANTHROPIC_API_KEY`،
  `DEEPSEEK_API_KEY`، `XAI_API_KEY`، `DASHSCOPE_API_KEY` (+`QWEN_BASE_URL`)،
  `META_API_KEY`، `MANUS_API_KEY`، `OPENROUTER_API_KEY`، و`GEMINI_API_KEY` و
  `GROQ_API_KEY` الموجودين.

## عقد الصفحة (اللي المكتب محتاجه مني)

### ١) يقرا كتالوج المزوّدين

`GET ../company/providers.json`

```json
{
  "generated_by": "company/llm.py",
  "providers": [
    {"id": "openai", "name": "ChatGPT (OpenAI)", "name_ar": "شات جي بي تي",
     "kind": "openai", "route": "api", "free": "لا", "works": true,
     "key_env": "OPENAI_API_KEY", "key_url": "https://platform.openai.com/api-keys",
     "default_model": "gpt-6-luna", "models": ["gpt-6-luna", "..."],
     "notes_ar": "..."}
  ]
}
```

`works: false` معناها مفيش API عام (وابي، كيوه): الصفحة تعرضهم في قايمة الموديلات
بعلامة «مينفعش موظف» ومن غير زرار إضافة.

### ٢) يقرا حالة كل مزود من `state.json`

```json
{
  "providers": [
    {"id": "gemini", "name_ar": "جيميناي", "status": "ready", "model": "gemini-helium",
     "models": ["..."], "free": "فري تير", "key_env": "GEMINI_API_KEY",
     "key_url": "https://aistudio.google.com/app/apikey", "notes_ar": "..."}
  ],
  "seats": [
    {"id": "cto", "name": "...", "provider": "openai", "provider_status": "needs_key",
     "provider_reason": "محتاج مفتاح OPENAI_API_KEY في أسرار الريبو.", "model": "gpt-6-luna"}
  ]
}
```

`status` واحدة من: `ready` (شغال) أو `needs_key` (المفتاح مش في الأسرار) أو `no_api`.
الصفحة تعرض جنب كل مزود: الحالة، الموديل الحالي، ولينك `key_url` لو محتاج مفتاح.

### ٣) يضيف كرسي بمزود

نفس نقطة «ضيف موظف» الموجودة، وبس تضيف حقلين للـPOST:

```json
{"name": "مدير تقني", "role": "...", "department": "engineering", "duty": "...",
 "provider": "openai", "model": "gpt-6-luna"}
```

اللي بيحصل في الباك إند: الكرسي بيتكتب في `company/seats_extra.json` ومعاه `provider`
و`model`، والووركفلو بيقراهم كـ`PROVIDER` و`MODEL`.

الرفض المطلوب من الوركر قبل الكوميت:

- مزود مش في الكتالوج: ٤٠٠ «مزود مش معروف».
- مزود `works: false`: ٤٠٠ «مالوش API عام، مينفعش موظف».
- موديل مش في لستة المزود: ٤٠٠ مع لستة الموديلات الصح.

`provider` و`model` اختياريين: من غيرهم الكرسي بيشتغل على جيميناي زي كل الكراسي الحالية.

### ٤) يغيّر موديل مزود من غير كود

`settings.json` بيقبل:

```json
{"providers": {"openai": {"model": "gpt-6.1-terra"}}}
```

وده بيتطبق في `company/settings.py` قبل أي شغل.

### ٥) قاعدة ثابتة

المفاتيح **عمرها** ما تعدي على الصفحة ولا على الوركر. الصفحة بتقول «محتاج مفتاح» وبتدي
لينك جلب المفتاح، وصاحب الشركة بيحطه في أسرار جيت هب. مفيش مفتاح بيتحفظ في ملف
متكوميت، ولا في `localStorage`، ولا بيتبعت في أي طلب.

## التوظيف التلقائي

محمد طلب إن الشركة توظّف لوحدها على الموديلين المجانيين من غير ما يسأل كل مرة
(٢٨ ديسمبر ٢٠٢٦، فويس نوت). الكود: `company/autohire.py`، والنداء من `publish.py`.

القواعد اللي بتمنع التضخم:

- كرسي واحد في التشغيل (`per_run`)، وبسقف كلي (`max_total`). لما السقف يخلص، مفيش
  توظيف تلقائي تاني لحد ما محمد يزوّده أو يشيل كرسي.
- مفيش توظيف لمزود حالته `needs_key`: الكرسي الجديد بيتوظف على مزود جاهز بس.
- `free_only` شغال افتراضيًا: المزودين المدفوعين (OpenAI، Anthropic، DeepSeek،
  xAI، Meta، Manus) مش بيدخلوا التوظيف التلقائي. اللي بيدخل: جيميناي، Groq، Qwen،
  وأوبن راوتر (والموديل بيتقفل على `openrouter/free` عشان الفاتورة تفضل صفر)،
  والمجانيين الأربعة الجداد (Inferway، FreeModel، Malibu، Inferaft) لأنهم
  `free_tier` في السجل. ترتيب اختيارهم في `company/autohire.py` لسه مش محدّث
  بيهم، فبييجوا بعد اللي متسجلين في `PROVIDER_ORDER` هناك.
- لازم فجوة قدرات حقيقية: المرشح لازم يسد قدرة ناقصة فعلًا في قسمه، وبدرجة
  (`min_score`) فوق الحد. مفيش كراسي على الفاضي.
- الكرسي بيتحفظ بنفس مسار التوظيف اللي في المكتب، فبياخد دفتر شغل ومدير قسمه،
  ومصدره `autohire` (عشان يتحسب في السقف وما يتوهش).

الإعدادات في `settings.json` (بتتغير من تبويب التحكم):

```json
"autohire": {"enabled": true, "per_run": 1, "max_total": 3,
             "free_only": true, "min_score": 6}
```

الوصف اللي المفروض يظهر جنب كل إعداد في الصفحة:

| الإعداد | الافتراضي | معناه بسطر |
| --- | --- | --- |
| `enabled` | true | التوظيف التلقائي شغال ولا واقف |
| `per_run` | 1 | أقصى عدد كراسي تتوظف في التشغيل الواحد (١ إلى ٣) |
| `max_total` | 3 | أقصى عدد كراسي اتوظفت تلقائيًا في الشركة كلها |
| `free_only` | true | يوظّف على المزودين المجانيين بس |
| `min_score` | 6 | أقل درجة فجوة تستاهل كرسي جديد |

### لما مفتاح مزود يوصل

مفيش خطوة يدوية. حالة الكرسي بتتحسب من البيئة في كل تشغيل، فأول ما المفتاح يوصل
لأسرار جيت هب (أو لبيئة التشغيل)، الكراسي اللي كانت `needs_key` بتتحول `ready` في
التشغيل اللي بعده، والتوظيف التلقائي بيشوف المزود الجديد ويوظف عليه. الحالة بتتحدّث
في `state.json` كمان لو مفيش مهام، عشان الصفحة تبان صح من غير ما تشتغل مهمة.

## مين محتاج مفتاح، منين، وأرخص طريقة

الترتيب من الأرخص للأغلى. اللي عايز يبدأ ببلاش: المجانيين الأربعة اللي مفاتيحهم
مع محمد أصلًا (Inferway، FreeModel، Malibu، Inferaft — بالترتيب ده في السلّم)
ثم جيميناي ثم أوبن راوتر (المجاني مش محتاج رصيد خالص) ثم Qwen (فري كوتا ٩٠ يوم)
ثم Groq (فري تير).

| المزود | لينك المفتاح | أرخص طريقة |
| --- | --- | --- |
| Inferway | https://inferway.ai | مجاني ومتحقق، أول السلّم |
| FreeModel | https://freemodel.in | مليون توكن مجاني كل ٣٠ يوم |
| Malibu | https://malibu.tech | `glm-5.3-flash-free` مجاني؛ غيره 402 |
| Inferaft | https://inferaft.com | مجاني بسقف شبكة يومي، آخر السلّم |
| جيميناي | https://aistudio.google.com/apikey | مجاني بالكامل، والمفتاح موجود في الأسرار أصلًا |
| أوبن راوتر | https://openrouter.ai/keys | مفتاح مجاني، ومش محتاج تشتري كريدت للموديلات `:free` |
| Qwen | https://modelstudio.console.alibabacloud.com/ | فري كوتا مليون توكن لكل موديل لمدة ٩٠ يوم، من غير دفع مبدئي |
| Groq | https://console.groq.com/keys | فري تير بدون كارت |
| Manus | https://manus.im/app (إعدادات Manus Developers) | الخطة المجانية بكريدت محدود، والـAPI بيستهلك من رصيد الحساب |
| Meta (Muse) | https://dev.meta.ai/ | دفع بالاستخدام، مفيش حد أدنى ولا التزام مسبق |
| OpenAI | https://platform.openai.com/api-keys | دفع مقدّم، أقل شحنة ٥ دولار |
| DeepSeek | https://platform.deepseek.com/api_keys | رصيد مقدّم، والحد الأدنى مش مذكور في التوثيق |
| xAI (Grok) | https://console.x.ai | كريدت مقدّم أو auto top-up، والحد الأدنى مش مذكور في التوثيق |
| Anthropic (Claude) | https://platform.claude.com/settings/keys | كريدت مقدّم، والحد الأدنى مش مذكور في التوثيق؛ واشتراك Max/Ultra/Team فيه كريدت API شهري |

ملاحظة: القيم اللي مش مذكورة في التوثيق مكتوبة كده عن قصد. مش بنخترع رقم شحنة.
