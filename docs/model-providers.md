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
- النداء بيروح للمزود من `LLM.complete(..., seat=seat)`. لو مزود الكرسي وقع أو زحم
  (429 أو 5xx)، الشغل بيكمل على سلّم جيميناي والنتيجة بتقول إنها جاية من مزود تاني.
- `publish.py` بيحط في `state.json`: `providers[]` (حالة كل مزود) وكل كرسي بياخد
  `provider` و`provider_status` و`provider_reason` و`model`.
- `hire.py` بقى بياخد `PROVIDER` و`MODEL`: بيرفض مزود مش في السجل، ويرفض مزود مالوش
  API عام، ويرفض موديل مش في لستة مزوّده.
- المفاتيح في أسرار جيت هب بس: `OPENAI_API_KEY`، `ANTHROPIC_API_KEY`،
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
