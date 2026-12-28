"""بوابة الادعاءات: أي ادعاء ترخيص أو تسجيل أو اعتماد أو شهادة من غير مصدر بيتشال.

زي بوابة الأرقام بالظبط، بس للأوصاف مش للأرقام: «مرخّص»، «موثّق»، «معتمد»،
«شركة مسجلة»، «شهادة ISO»، «شريك رسمي»، «ضمان استرداد». الادعاء بيتقبل بس لو:

- جنبه لينك مصدر في نفس السطر (زي الأرقام)، أو
- الكلمة موجودة في كلام المالك أو في البيانات الحقيقية اللي الشركة شغالة عليها.

غير كده الكلمة بتتحول لـ«ادعاء بلا مصدر»، والمرشح اللي فيه ادعاء كده بيرجع
صفر في بوابة الجودة، مهما كان شكل التسليم حلو.
"""
from __future__ import annotations

import re

MARK = "ادعاء بلا مصدر"

DIACRITICS = re.compile(r"[\u064B-\u0652\u0670\u0640\u0651]")
WORD = re.compile(r"[\u0621-\u064A]+|[A-Za-z]+")
URL = re.compile(r"https?://[^\s،؛»)\]]+")
PREFIXES = ("وال", "بال", "كال", "فال", "ال", "و", "ب", "ل", "ف")

# كلمة واحدة كفاية إنها تدل على ادعاء
WORD_PATTERNS = (
    (re.compile(r"^(?:مرخّ?ص|ترخيص|رخص[ةه])"), "ترخيص"),
    (re.compile(r"^مسجّ?ل[ةه]"), "تسجيل"),
    (re.compile(r"^(?:موثّ?ق|مصدّ?ق)"), "توثيق"),
    (re.compile(r"^معتمد"), "اعتماد"),
    (re.compile(r"^(?:أيزو|ايزو)$"), "ISO"),
    (re.compile(r"^(?:موثوق|مضمون)"), "موثوق/مضمون"),
    (re.compile(r"^(?:licensed|certified|guaranteed)$", re.I), "licensed/certified"),
    (re.compile(r"^(?:ISO)$", re.I), "ISO"),
)

# جملة كاملة (أو جملتين) لازمة عشان تبقى ادعاء
PHRASES = (
    (re.compile(r"سجلّ?\s+تجاري"), "سجل تجاري"),
    (re.compile(r"اعتماد\s+(?:رسمي|دولي|معتمد)"), "اعتماد رسمي"),
    (re.compile(r"تسجيل\s+(?:رسمي|كامل)"), "تسجيل رسمي"),
    (re.compile(r"شركة\s+رسمي[ةه]"), "شركة رسمية"),
    (re.compile(r"ضمان\s+(?:كامل|شامل)"), "ضمان كامل"),
    (re.compile(r"بطاقة\s+ضريبية"), "بطاقة ضريبية"),
    (re.compile(r"رقم\s+ضريبي"), "رقم ضريبي"),
    (re.compile(r"شريك\s+(?:رسمي|معتمد)"), "شريك رسمي"),
    (re.compile(r"وكيل\s+(?:رسمي|معتمد)"), "وكيل رسمي"),
    (re.compile(r"ضمان\s+استرداد"), "ضمان استرداد"),
    (re.compile(r"استرداد\s+(?:كامل|الفلوس|المبلغ)"), "استرداد كامل"),
    (re.compile(r"بصلاحي[ةه]"), "بصلاحية"),
    (re.compile(r"شهاد[ةه]\s+(?:جودة|أيزو|ايزو|ISO|اعتماد|تسجيل|رسمي[ةه]|معتمد[ةه]|مهني[ةه]|دولي[ةه])"), "شهادة"),
    (re.compile(r"حاصل[\u0621-\u064A]*\s+على"), "حاصل على"),
)


# استثناءات: كلام عادي فيه نفس الكلمة بس مش ادعاء عن الشركة
EXEMPT = (
    re.compile(r"معتمد\s+لل(?:مراجعة|نشر|موافقة|تنفيذ|استخدام|تعديل)"),
    re.compile(r"(?:سياسة|شروط|اتفاقية)\s+(?:الاستخدام\s+و)?\s*الترخيص"),
    re.compile(r"ترخيص\s+(?:المكتبات|الأدوات|الموديل|الكود|البرمجيات|المصدر)"),
    re.compile(r"شهاد[ةه]\s+(?:الجامعية|المدرسية|الثانوية)"),
)


def _bare(word: str) -> str:
    """يشيل التشكيل والبادئات (ال، و، ب، ل، ف) عشان المقارنة تبقى عادلة."""
    w = DIACRITICS.sub("", word or "")
    for pre in PREFIXES:
        if w.startswith(pre) and len(w) - len(pre) >= 3:
            return w[len(pre):]
    return w


def _exempt(text: str, start: int, end: int) -> bool:
    for pattern in EXEMPT:
        for m in pattern.finditer(text):
            if m.start() <= start and end <= m.end():
                return True
    return False


def _url_near(text: str, start: int, end: int, window: int = 120) -> bool:
    for m in URL.finditer(text):
        if abs(m.start() - end) > window and abs(start - m.end()) > window:
            continue
        between = text[min(end, m.end()):max(start, m.start())]
        if "\n" not in between:   # نفس السطر بس
            return True
    return False


def _allowed(allowed_texts) -> tuple[set[str], str]:
    words: set[str] = set()
    joined = []
    for item in allowed_texts or ():
        item = item or ""
        joined.append(item)
        for raw in WORD.findall(item):
            words.add(_bare(raw))
    return words, " ".join(joined)


def audit_claims(text: str, allowed_texts=()) -> dict:
    """بيرجع النص بعد ما الادعاءات بلا مصدر بتتشال، وقايمة اللي اتشال."""
    text = text or ""
    words, allowed_text = _allowed(allowed_texts)
    removed: list[str] = []

    # ١) العبارات المركّبة الأول (قبل ما الكلمات المفردة تتشال)
    for pattern, label in PHRASES:
        def phrase_repl(match, label=label):
            phrase = match.group(0)
            if _exempt(text, match.start(), match.end()):
                return phrase
            if _url_near(text, match.start(), match.end()):
                return phrase
            if phrase in allowed_text:
                return phrase
            removed.append(label)
            return MARK
        text = pattern.sub(phrase_repl, text)

    # ٢) الكلمات المفردة
    def word_repl(match):
        raw = match.group(0)
        bare = _bare(raw)
        for pattern, label in WORD_PATTERNS:
            if pattern.match(bare):
                if (_exempt(text, match.start(), match.end())
                        or _url_near(text, match.start(), match.end()) or bare in words):
                    return raw
                removed.append(label)
                return MARK
        return raw

    text = WORD.sub(word_repl, text)
    return {"text": text, "removed": removed[:8], "count": len(removed)}


def note(count: int) -> str:
    """سطر التنبيه اللي بيتحط آخر التسليم."""
    if not count:
        return ""
    return ("> ⚠️ بوابة الادعاءات: " + str(count) +
            " ادعاء (ترخيص/تسجيل/اعتماد/شهادة) اتشال من التسليم لعدم وجود مصدر. "
            "مفيش تسليم بيتقبل بادعاء من غير دليل.\n")
