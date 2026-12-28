"""مسؤول الأمن: فحص كل ملف قبل ما يعدّي، وتقرير أمني لكل ملف وجزء.

قاعدة محمد (٢٨ ديسمبر ٢٠٢٦): «عايز مسؤول أمن عشان السايبر سيكيورتي بتاع البروجكت
اللي هيتعمل، وعايز حماية ليه».

الفكرة: الأمن مش نصيحة في برومبت، الأمن بوابة في الكود. الملف ده هو الماسح اللي
مسؤول الأمان بيمضي على نتيجته، وبيدخل في بوابة المراجعة قبل أي تسليم.

بيرفض (block) لما يلاقي:
- سر مكتوب في ملف: مفتاح API، توكن، مفتاح خاص، كلمة سر ثابتة، ملف أسرار مرفوع.
- صلاحية واسعة: 777، TLS متقفّل، CORS مفتوح للكل، IAM بنجمة.
- حقن: SQL بالتركيب النصي، eval/exec، shell، innerHTML، pickle/yaml غير آمن.
- تسريب بيانات: رقم موبايل، رقم قومي، إيميل حقيقي.
- سلسلة إمداد: تنزيل سكريبت من نت وتشغيله على طول، وتثبيت من لينك.

وبيحذّر (warn) على اللي محتاج عين بشرية، ومش بيمنع التسليم لوحده.

قواعد ثابتة:
- الماسح ما بيطبعش السر نفسه في التقرير: بيقصّه (أول ٤ حروف + …). التقرير بيتحفظ
  في الريبو العام، فسر مكتوب في تقرير = سر مكشوف.
- أي سطر فيه `# nosec` بيتخطى (أو `# nosec: rule-id` لقاعدة واحدة).
- الفحص ده على الشجرة اللي الشركة كتبتها، وفيه فحص تاني على كود الشركة نفسها
  (`protect_repo`) بيتشغّل في الاختبارات وفي الوركفلو.

الكود: `company/security.py` · الاختبار: `tests/check_security.py` · الشرح: `docs/security.md`
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

# ---------------------------------------------------------------- القواعد

NOSEC = re.compile(r"nosec(?::\s*([a-z0-9_\-.\s,]+))?", re.I)
PLACEHOLDERS = ("os.environ", "getenv", "process.env", "environ", "${{", "${", "env(",
                "secrets.", "...", "xxx", "your_", "your-", "changeme",
                "example", "placeholder", "***", "{{", "}}", "%s", "f\"", "f'", "none",
                "null", "true", "false", "todo", "tbd")
ENV_KEY = re.compile(
    r"(?i)\b([A-Z0-9_]*(?:API_KEY|APIKEY|SECRET|TOKEN|PASSWORD|PASSWD|PRIVATE_KEY|"
    r"ACCESS_KEY|CLIENT_SECRET|AUTH_KEY)[A-Z0-9_]*)\s*[:=]\s*"
    r"(?:\"([^\"]{12,})\"|'([^']{12,})'|([A-Za-z0-9_\-\.\+/=$]{12,}))")

RULES: list[dict] = [
    # ---------- أسرار في الكود
    {"id": "secret.private_key", "severity": "block", "redact": True,
     "title": "مفتاح خاص مكتوب في ملف",
     "why": "مفتاح خاص في الريبو معناه إن أي حد يقدر ينتحل الهوية اللي المفتاح بيفتحها.",
     "fix": "امسح المفتاح من الملف، واعمله تدوير، وحطه في الأسرار/الڤولت.",
     "pattern": re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----")},
    {"id": "secret.google_api_key", "severity": "block", "redact": True,
     "title": "مفتاح Google API",
     "why": "المفتاح بيدي صلاحية على حساب المالك وبينفع يتحرق أو يتسرق.",
     "fix": "شيله من الملف، حوّله لمتغير بيئة/سرّ، واعمل تدوير للمفتاح.",
     "pattern": re.compile(r"AIza[0-9A-Za-z_\-]{35}")},
    {"id": "secret.openai_key", "severity": "block", "redact": True,
     "title": "مفتاح OpenAI/شبيهه",
     "why": "مفتاح شغّال في ملف = فلوس المالك مكشوفة لأي حد يشوف الريبو.",
     "fix": "شيله، حوّله لسرّ، واعمل تدوير.",
     "pattern": re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_\-]{20,}")},
    {"id": "secret.github_token", "severity": "block", "redact": True,
     "title": "توكن GitHub",
     "why": "التوكن بيدفع ويكتب في الريبو بدل المالك.",
     "fix": "شيله من الملف، واعمل revoke للتوكن من جيت هب، واستخدم سرّ في الوركفلو.",
     "pattern": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}")},
    {"id": "secret.aws_key", "severity": "block", "redact": True,
     "title": "مفتاح AWS",
     "why": "مفتاح وصول لحساب سحابة كامل.",
     "fix": "شيله، واعمل تعطيل للمفتاح من IAM، واستخدم دور/سرّ.",
     "pattern": re.compile(r"\bAKIA[0-9A-Z]{16}\b")},
    {"id": "secret.slack_token", "severity": "block", "redact": True,
     "title": "توكن Slack",
     "why": "توكن بوت بيقرا ويكتب في مساحات الشغل.",
     "fix": "شيله، واعمل revoke، وحطه في الڤولت.",
     "pattern": re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]{10,}")},
    {"id": "secret.telegram_bot", "severity": "block", "redact": True,
     "title": "توكن بوت تليجرام",
     "why": "التوكن بيدي تحكم كامل في البوت وقنواته.",
     "fix": "شيله، واعمل /revoke من BotFather، وحطه في الڤولت.",
     "pattern": re.compile(r"\b\d{8,10}:AA[A-Za-z0-9_\-]{30,}")},
    {"id": "secret.groq_key", "severity": "block", "redact": True,
     "title": "مفتاح Groq",
     "why": "مفتاح شغّال في ملف عام بيتحرق أو يتسرق.",
     "fix": "شيله، حوّله لسرّ، واعمل تدوير.",
     "pattern": re.compile(r"\bgsk_[A-Za-z0-9_\-]{20,}")},
    {"id": "secret.bearer", "severity": "block", "redact": True,
     "title": "توكن Bearer مكتوب في ملف",
     "why": "توكن الوصول في ملف عام = دخول مفتوح لأي حد يقراه.",
     "fix": "شيله واعمل تدوير، واقراه من متغير بيئة/سرّ.",
     "pattern": re.compile(r"(?i)\bBearer\s+[A-Za-z0-9_\-\.]{20,}")},
    {"id": "secret.jwt", "severity": "block", "redact": True,
     "title": "JWT شغّال",
     "why": "JWT من غير ما تنتهي صلاحيته = جلسة مفتوحة لأي حد يلاقيه.",
     "fix": "شيله، وقصّر مدة التوكن، واعمل تدوير للمفتاح اللي بيوقّعه.",
     "pattern": re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}")},
    {"id": "secret.assignment", "severity": "block", "redact": True,
     "title": "سر مكتوب كقيمة ثابتة",
     "why": "مفتاح أو توكن أو كلمة سر مكتوبة في الكود بتتنسخ مع الريبو ومع أي نسخة منه.",
     "fix": "اقرا القيمة من متغير بيئة/سرّ، وسيب الملف يقول اسم المتغير بس.",
     "pattern": ENV_KEY},
    {"id": "secret.hardcoded_password", "severity": "block", "redact": True,
     "title": "كلمة سر ثابتة",
     "why": "كلمة سر في الكود مش سرّ، وأي حد بيقرا الملف بيدخل بيها.",
     "fix": "شيل الكلمة، وخلّي الدخول بمتغير بيئة أو ڤولت.",
     "pattern": re.compile(r"(?i)(?:\b(?:password|passwd|pwd)|كلمة\s+السر|كلمه\s+السر)"
                           r"\s*[:=]\s*[\"']?([^\s\"']{6,})[\"']?")},

    # ---------- صلاحيات واسعة
    {"id": "perm.tls_verify_off", "severity": "block",
     "title": "التحقق من شهادة TLS متقفّل",
     "why": "إقفال التحقق بيفتح الباب لاعتراض الاتصال (MITM) وبيقرا أي رد مزوّر.",
     "fix": "رجّع التحقق، ولو الشهادة مشكلة صلّحها بدل ما تقفّل التحقق.",
     "pattern": re.compile(r"(?i)\bverify\s*=\s*False\b|rejectUnauthorized\s*:\s*false|"
                           r"InsecureSkipVerify\s*:\s*true|--no-verify\b|VERIFY_SSL\s*=\s*false")},  # nosec
    {"id": "perm.chmod_777", "severity": "warn",
     "title": "صلاحية 777 على ملفات",
     "why": "أي مستخدم على الجهاز يقدر يعدّل الملفات دي.",
     "fix": "استخدم 750 أو 640 على قد اللي محتاج.",
     "pattern": re.compile(r"chmod\s+(?:-R\s+)?0?777\b|\b0o777\b")},
    {"id": "perm.cors_wildcard", "severity": "warn",
     "title": "CORS مفتوح للكل",
     "why": "أي موقع يقدر ينادي الـAPI من متصفح الزائر.",
     "fix": "حدّد الأصول المسموحة بالاسم.",
     "pattern": re.compile(r"(?i)Access-Control-Allow-Origin['\"]?\s*[:=]\s*['\"]\*['\"]?")},
    {"id": "perm.iam_wildcard", "severity": "warn",
     "title": "صلاحية IAM بنجمة",
     "why": "نجمة في Action أو Resource معناها كل حاجة مسموحة.",
     "fix": "اكتب الأفعال والموارد اللي محتاجها بالظبط.",
     "pattern": re.compile(r"\"(?:Action|Resource)\"\s*:\s*\"\*\"")},

    # ---------- حقن
    {"id": "inj.sql_fstring", "severity": "block",
     "title": "SQL بالتركيب النصي",
     "why": "أي قيمة جاية من المستخدم بتتحول لأمر SQL (حقن).",
     "fix": "استخدم باراميترات (?, %s) بدل تركيب النص.",
     "pattern": re.compile(r"\.execute(?:many)?\s*\(\s*f[\"']|\.execute(?:many)?\s*\(\s*[\"'][^\"']*[\"']\s*%")},
    {"id": "inj.sql_concat", "severity": "warn",
     "title": "SQL متجمّع بـ +",
     "why": "نفس خطر الحقن لو أي جزء من النص جاي من برّه.",
     "fix": "باراميترات بدل الجمع.",
     "pattern": re.compile(r"\.execute(?:many)?\s*\([^)\n]*\+\s*[A-Za-z_][\w\.]*")},
    {"id": "inj.eval", "severity": "block",
     "title": "eval / exec على نص",
     "why": "أي نص جاي من برّه بيتنفذ ككود.",
     "fix": "شيل eval، واستخدم تحليل صريح (JSON/قاموس) بدله.",
     "pattern": re.compile(r"(?<![\w.])(?:eval|exec)\s*\(")},
    {"id": "inj.shell", "severity": "block",
     "title": "تنفيذ أمر شِل",
     "why": "os.system أو تشغيل الشِل بيدّي أي نص تحكم في الجهاز.",
     "fix": "استخدم subprocess بقايمة وسيطات من غير shell.",
     "pattern": re.compile(r"\bos\.system\s*\(|\bos\.popen\s*\(")},
    {"id": "inj.shell_true", "severity": "warn",
     "title": "subprocess بتشغيل الشِل",
     "why": "لو أي وسيط جاي من برّه، ده حقن أوامر.",
     "fix": "شيل تشغيل الشِل وابعت قايمة وسيطات.",
     "pattern": re.compile(r"shell\s*=\s*True")},
    {"id": "inj.xss", "severity": "warn",
     "title": "حقن HTML من نص",
     "why": "حقن النص في الـHTML مباشرة بيدي نص المستخدم سلطة كود (XSS).",
     "fix": "استخدم textContent أو escaping قبل الحقن.",
     "pattern": re.compile(r"\.innerHTML\s*=|dangerouslySetInnerHTML|document\.write\s*\(")},  # nosec
    {"id": "inj.pickle", "severity": "block",
     "title": "pickle على بيانات خارجية",
     "why": "pickle.loads بينفذ كود جوّه البيانات.",
     "fix": "استخدم JSON أو تنسيق آمن بدله.",
     "pattern": re.compile(r"\bpickle\.loads?\s*\(")},
    {"id": "inj.yaml_unsafe", "severity": "warn",
     "title": "yaml.load من غير SafeLoader",
     "why": "yaml.load القديم بينفذ كود من الملف.",
     "fix": "استخدم yaml.safe_load.",
     "pattern": re.compile(r"\byaml\.load\s*\(")},

    # ---------- تسريب بيانات
    {"id": "leak.phone_eg", "severity": "block", "redact": True,
     "title": "رقم موبايل في ملف",
     "why": "الريبو والتسليمات عامة، ورقم عميل حقيقي فيها تسريب بيانات.",
     "fix": "استبدله برقم وهمي واضح إنه مش حقيقي، أو احذفه.",
     "pattern": re.compile(r"(?<!\d)(?:\+20[\s\-]?|0020[\s\-]?|0)1[0125](?:[\s\-]?\d){8}(?!\d)"
                           r"|٠١[٠١٢٥][٠-٩]{8}")},
    {"id": "leak.national_id", "severity": "block", "redact": True,
     "title": "رقم قومي في ملف",
     "why": "بيانات هوية كاملة، وممنوعة في ملف عام.",
     "fix": "احذفه، ولو محتاج مثال استخدم رقم وهمي.",
     "pattern": re.compile(r"\b[23]\d{13}\b")},
    {"id": "leak.email", "severity": "block", "redact": True,
     "title": "إيميل في ملف",
     "why": "إيميل حقيقي في ملف عام تسريب، والإيميل الوهمي أحسن.",
     "fix": "اتأكد إنه إيميل مثال (example.com) أو احذفه.",
     "pattern": re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]{2,}\b")},
    {"id": "leak.print_secret", "severity": "warn",
     "title": "طباعة سر في اللوج",
     "why": "أي سر بيتطبع بيوصل لسجل عام ومحدش بيمسحه.",
     "fix": "اطبع اسم المتغير أو أول ٤ حروف بس.",
     "pattern": re.compile(r"(?i)\bprint\s*\([^)\n]*(?:token|secret|password|api_key|apikey)")},

    # ---------- سلسلة الإمداد والإعدادات
    {"id": "supply.curl_pipe", "severity": "block",
     "title": "تنزيل سكريبت من نت وتشغيله على طول",
     "why": "تنفيذ سكريبت من نت مباشرة = اللي بيحطه هو اللي بيشتغل على الجهاز.",
     "fix": "نزّل الملف، اقراه، وقفّل النسخة (hash) قبل التشغيل.",
     "pattern": re.compile(r"\bcurl\b[^\n|]*\|\s*(?:sudo\s+)?(?:ba|z|)sh\b")},
    {"id": "supply.pip_url", "severity": "warn",
     "title": "تثبيت من لينك أو git",
     "why": "الحزمة مش مربوطة بإصدار، واللي بيتثبت ممكن يتغير في أي وقت.",
     "fix": "ثبّت إصدار من المصدر الرسمي.",
     "pattern": re.compile(r"pip3?\s+install\s+(?:-U\s+)?(?:git\+|https?://)")},
    {"id": "cfg.debug_true", "severity": "warn",
     "title": "debug مفعّل",
     "why": "وضع التطوير بيكشف تفاصيل داخلية وستاك ترايس للزوار.",
     "fix": "اقفله في أي حاجة بتتنشر.",
     "pattern": re.compile(r"(?i)\bdebug\s*=\s*True\b")},
]

DANGEROUS_FILES = {
    ".env": ("block", "ملف أسرار مرفوع", "شيله من الريبو، وحط .env في .gitignore، "
                                        "وسيب .env.example بقيم فاضية."),
    "id_rsa": ("block", "مفتاح SSH خاص", "امسحه واعمل مفتاح جديد."),
    "id_ed25519": ("block", "مفتاح SSH خاص", "امسحه واعمل مفتاح جديد."),
    "id_dsa": ("block", "مفتاح SSH خاص", "امسحه واعمل مفتاح جديد."),
    "credentials.json": ("block", "ملف اعتماد", "شيله واستخدم سرّ/دور."),
}
DANGEROUS_SUFFIX = {
    ".pem": ("block", "شهادة أو مفتاح خاص", "شيله من الريبو وحطه في الڤولت."),
    ".key": ("block", "مفتاح خاص", "شيله من الريبو وحطه في الڤولت."),
    ".p12": ("block", "ملف مفتاح/شهادة", "شيله من الريبو."),
    ".sqlite": ("warn", "قاعدة بيانات مرفوعة", "شيلها، وارفع السكيمة بس."),
    ".db": ("warn", "قاعدة بيانات مرفوعة", "شيلها، وارفع السكيمة بس."),
}

SKIP_DIRS = {".git", "data", "__pycache__", "node_modules", ".venv", "venv", ".vault",
             "outputs", "fonts", "artifacts"}
SKIP_FILES = {"log.json", "state.json", "_review.json", "_security.json"}
SKIP_SUFFIX = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".ico", ".woff",
               ".woff2", ".ttf", ".mp4", ".mp3", ".zip", ".pdf", ".pyc")
MAX_SCAN_BYTES = 400_000


def now_iso() -> str:
    return datetime.now().astimezone().replace(microsecond=0).isoformat()


# ---------------------------------------------------------------- أدوات

def redact(value: str) -> str:
    """مش بنطبع السر: أول ٤ حروف وبس. التقرير بيتحفظ في ريبو عام."""
    value = (value or "").strip()
    if len(value) <= 6:
        return "…"
    return value[:4] + "…"


def _suppressed(line: str, rule_id: str = "") -> bool:
    match = NOSEC.search(line or "")
    if not match:
        return False
    ids = (match.group(1) or "").strip()
    if not ids:
        return True
    return rule_id in {x.strip() for x in ids.split(",") if x.strip()}


def _sample(match: re.Match, rule: dict) -> str:
    text = match.group(0).strip()
    if rule["id"] == "secret.assignment":
        return f"{match.group(1)}=•••"
    if rule.get("redact"):
        return redact(text)
    return text[:120]


def _placeholder(value: str, min_len: int = 12, unquoted: bool = False) -> bool:
    low = (value or "").strip().strip("\"'").lower()
    if len(low) < min_len:
        return True
    # قيمة غير مقتبسة شكلها مرجع لمتغير أو دالة (self.cfg.max_output_tokens) مش سر
    if unquoted and re.fullmatch(r"[a-z_][a-z0-9_\-]*(?:\.[a-z_][a-z0-9_\-]*)*", low):
        return True
    return any(mark in low for mark in PLACEHOLDERS)


def scan_text(text: str, honor_nosec: bool = True) -> list[dict]:
    """كل مخالفة في نص: القاعدة، الخطورة، السطر، والسبب والعلاج.

    honor_nosec=False لتسليمات الموديل: اللي كتب الملف ما يعفيش نفسه بـ`# nosec`.
    """
    findings: list[dict] = []
    for number, line in enumerate((text or "").splitlines(), 1):
        if honor_nosec and _suppressed(line):
            continue
        for rule in RULES:
            match = rule["pattern"].search(line)
            if not match:
                continue
            if honor_nosec and _suppressed(line, rule["id"]):
                continue
            if rule["id"] == "secret.assignment":
                value = next((g for g in match.groups()[1:] if g), "")
                bare = bool(value) and value == (match.group(4) or "")
                if _placeholder(value, unquoted=bare):
                    continue
                if (match.group(1) or "").strip().lower() in ("password", "passwd", "pwd"):
                    continue  # القاعدة المخصوصة بكلمة السر بتغطي الحالة دي
            elif rule["id"] == "secret.hardcoded_password":
                if _placeholder(match.group(1) or "", min_len=6):
                    continue
            elif rule["id"] == "leak.email":
                domain = match.group(0).rsplit("@", 1)[-1].lower()
                if domain.startswith(("example.", "test.", "localhost")) or \
                        domain in ("example.com", "example.org", "example.net"):
                    continue   # إيميل مثال واضح، مش بيانات عميل
            severity = rule["severity"]
            if rule["id"] == "leak.email" and honor_nosec:
                severity = "warn"   # كود الشركة: إيميل بوت/تواصل معروف، مش تسليم عميل
            findings.append({
                "rule": rule["id"], "severity": severity, "title": rule["title"],
                "why": rule["why"], "fix": rule["fix"], "line": number,
                "sample": _sample(match, rule),
            })
    return findings


def verdict_of(findings: list[dict]) -> str:
    if any(item["severity"] == "block" for item in findings):
        return "block"
    if findings:
        return "warn"
    return "pass"


def scan_file(path: str | Path, honor_nosec: bool = True) -> dict:
    path = Path(path)
    name = path.name
    findings: list[dict] = []
    severity, title, fix = DANGEROUS_FILES.get(name, ("", "", ""))
    if not severity and name.endswith(".env") and not name.endswith(".example"):
        severity, title, fix = ("block", "ملف أسرار مرفوع", "شيله من الريبو.")
    if not severity:
        suffix = path.suffix.lower()
        if suffix in DANGEROUS_SUFFIX:
            severity, title, fix = DANGEROUS_SUFFIX[suffix]
    if severity:
        findings.append({"rule": "file.dangerous", "severity": severity, "title": title,
                         "why": "نوع الملف ده بيمسك أسرار أو بيانات مش المفروض ترفع.",
                         "fix": fix, "line": 0, "sample": name})
    text = ""
    try:
        raw = path.read_bytes()
    except OSError as exc:
        return {"path": str(path), "name": name, "lines": 0, "verdict": "warn",
                "findings": [{"rule": "file.unreadable", "severity": "warn",
                              "title": "ملف مش مقروء", "why": str(exc), "fix": "",
                              "line": 0, "sample": name}]}
    if len(raw) > MAX_SCAN_BYTES:
        findings.append({"rule": "file.too_big", "severity": "warn",
                         "title": "ملف كبير مش بيتفحص بالكامل",
                         "why": f"{len(raw)} بايت، والفحص بيقف عند {MAX_SCAN_BYTES}.",
                         "fix": "قسّم الملف لملفات أصغر.", "line": 0, "sample": ""})
        raw = raw[:MAX_SCAN_BYTES]
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return {"path": str(path), "name": name, "lines": 0,
                "verdict": verdict_of(findings), "findings": findings}
    findings.extend(scan_text(text, honor_nosec=honor_nosec))
    return {"path": str(path), "name": name, "lines": len(text.splitlines()),
            "verdict": verdict_of(findings), "findings": findings}


def scan_paths(root: str | Path, skip_dirs=None, skip_files=None,
               honor_nosec: bool = True) -> dict:
    """فحص شجرة كاملة. بيرجع تقرير جاهز للعرض والحفظ."""
    root = Path(root)
    skip_dirs = set(SKIP_DIRS if skip_dirs is None else skip_dirs)
    skip_files = set(SKIP_FILES if skip_files is None else skip_files)
    files: list[dict] = []
    skipped: list[str] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        if any(part in skip_dirs for part in path.relative_to(root).parts[:-1]):
            continue
        if path.name in skip_files or path.suffix.lower() in SKIP_SUFFIX:
            skipped.append(rel)
            continue
        item = scan_file(path, honor_nosec=honor_nosec)
        item["path"] = rel
        files.append(item)
    blocks = sum(1 for f in files for x in f["findings"] if x["severity"] == "block")
    warns = sum(1 for f in files for x in f["findings"] if x["severity"] == "warn")
    return {
        "root": str(root),
        "scanned_at": now_iso(),
        "files": files,
        "skipped": skipped,
        "counts": {"files": len(files), "block": blocks, "warn": warns,
                   "files_block": sum(1 for f in files if f["verdict"] == "block"),
                   "files_warn": sum(1 for f in files if f["verdict"] == "warn")},
        "verdict": "block" if blocks else ("warn" if warns else "pass"),
        "rules": len(RULES),
    }


def protect_repo(root: str | Path) -> dict:
    """حماية الشركة نفسها: فحص كود الشركة والأدوات والوثايق (مش البيانات)."""
    root = Path(root)
    targets = ["company", "office", "tests", "docs", ".github"]
    files: list[dict] = []
    for target in targets:
        base = root / target
        if not base.exists():
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file():
                continue
            if any(part in SKIP_DIRS for part in path.relative_to(root).parts[:-1]):
                continue
            if path.name in SKIP_FILES or path.suffix.lower() in SKIP_SUFFIX:
                continue
            item = scan_file(path)
            item["path"] = path.relative_to(root).as_posix()
            files.append(item)
    for path in sorted(root.glob("*.py")):
        item = scan_file(path)
        item["path"] = path.name
        files.append(item)
    blocks = sum(1 for f in files for x in f["findings"] if x["severity"] == "block")
    warns = sum(1 for f in files for x in f["findings"] if x["severity"] == "warn")
    return {
        "root": str(root), "scanned_at": now_iso(), "files": files,
        "counts": {"files": len(files), "block": blocks, "warn": warns,
                   "files_block": sum(1 for f in files if f["verdict"] == "block"),
                   "files_warn": sum(1 for f in files if f["verdict"] == "warn")},
        "verdict": "block" if blocks else ("warn" if warns else "pass"),
        "rules": len(RULES),
    }


def officer_verdict(report: dict) -> dict:
    """قرار مسؤول الأمان: بوابة، مش رأي. الملف اللي فيه block ما يعدّيش."""
    counts = report.get("counts") or {}
    if report.get("verdict") == "block":
        return {"verdict": "block",
                "note": (f"مسؤول الأمان رفض: {counts.get('block', 0)} خطر مانع في "
                         f"{counts.get('files_block', 0)} ملف. لازم يتصلح قبل التسليم.")}
    if report.get("verdict") == "warn":
        return {"verdict": "pass_with_notes",
                "note": (f"مسؤول الأمان عدّى بملاحظات: {counts.get('warn', 0)} تحذير "
                         "محتاج عين بشرية، ومفيش خطر مانع.")}
    return {"verdict": "pass",
            "note": f"مسؤول الأمان: {counts.get('files', 0)} ملف اتفحصوا على "
                    f"{report.get('rules', len(RULES))} قاعدة، مفيش مخالفة."}


def render_markdown(report: dict, title: str = "تقرير مسؤول الأمان") -> str:
    """التقرير اللي بيتحفظ في فولدر المشروع (مفيش فيه سر: العيّنات مقصوصة)."""
    counts = report.get("counts") or {}
    root = str(report.get("root") or "")
    if "outputs/" in root:            # مسار نسبي، مش مسار جهاز
        root = "outputs/" + root.split("outputs/", 1)[1]
    lines = [f"# {title}", "",
             f"**الجذر:** `{root}`",
             f"**الوقت:** {report.get('scanned_at', now_iso())}",
             f"**القواعد:** {report.get('rules', len(RULES))} قاعدة",
             f"**الملفات المفحوصة:** {counts.get('files', 0)} · "
             f"**خطر مانع:** {counts.get('block', 0)} · **تحذير:** {counts.get('warn', 0)}",
             f"**القرار:** {officer_verdict(report)['note']}", ""]
    if not report.get("files"):
        lines.append("مفيش ملفات اتفحصت.")
        return "\n".join(lines) + "\n"
    lines += ["| الملف | سطر | القرار |", "| --- | --- | --- |"]
    for item in report["files"]:
        mark = {"pass": "سليم", "warn": "تحذير", "block": "مانع"}.get(item["verdict"], item["verdict"])
        lines.append(f"| `{item['path']}` | {item['lines']} | {mark} |")
    lines.append("")
    problems = [f for f in report["files"] if f["findings"]]
    if not problems:
        lines.append("مفيش أي مخالفة. الملفات دي عدّت الفحص الأمني.")
        return "\n".join(lines) + "\n"
    lines.append("## المخالفات")
    for item in problems:
        lines.append("")
        lines.append(f"### `{item['path']}`")
        for finding in item["findings"]:
            where = f"سطر {finding['line']}" if finding["line"] else "الملف نفسه"
            lines.append(f"- **{finding['title']}** ({where} · {finding['rule']}) — "
                         f"`{finding['sample']}`")
            lines.append(f"  - ليه: {finding['why']}")
            lines.append(f"  - العلاج: {finding['fix']}")
    return "\n".join(lines) + "\n"


def write_report(report: dict, path: str | Path, title: str = "تقرير مسؤول الأمان") -> str:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_markdown(report, title), encoding="utf-8")
    return str(path)


def dump_json(report: dict, path: str | Path) -> str:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return str(path)
