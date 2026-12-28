"""بوابة الأرقام: كل رقم في التسليم لازم يكون ليه مصدر مقروء في نفس النص.

القاعدة: رقم من غير لينك مصدر (أو من غير ما يكون المالك قاله في طلبه) بيتشال
ويتحول لـ«غير معروف». الفحص ده بيتنفذ على كلام المرشحين قبل الحكم، وعلى
التسليم النهائي قبل ما يتكتب — مش نصيحة في برومبت.
"""
from __future__ import annotations

import re

UNKNOWN = "غير معروف"

_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
NUM = re.compile(r"[0-9٠-٩]+(?:[.,٫][0-9٠-٩]+)*")   # 1,000,000 رقم واحد مش تلاتة
URL = re.compile(r"https?://[^\s،؛»)\]]+")
LIST_MARKER = re.compile(r"^[\s*_>#•\-]*[0-9٠-٩]{1,2}\s*[.)\-]\s")
MONTHS = ("يناير", "فبراير", "مارس", "أبريل", "ابريل", "مايو", "يونيو", "يوليو",
          "أغسطس", "اغسطس", "سبتمبر", "أكتوبر", "اكتوبر", "نوفمبر", "ديسمبر")

# كلمات لو جنب الرقم بتخليه «مصدر»: مش رقم تسويقي مخترع
SAFE_NEIGHBORS = ("px", "بكسل", "ms", "مللي ثانية",
                  "توكن", "نسخة", "مرشح", "خطوة", "طلب/دقيقة")

# كلمات لو الرقم جاي بعدها يبقى ترقيم/لافتة مش رقم تسويقي
LABEL_BEFORE = ("مرشح", "المرشح", "خطوة", "نسخة", "بند", "جولة", "صفحة", "سطر",
                "نقطة", "رقم", "مهمة", "المهمة", "طور", "الطور", "إصدار")

SCORE = re.compile(r"[0-9٠-٩]{1,2}\s*/\s*[0-9٠-٩]{1,2}")


def norm(text: str) -> str:
    return (text or "").translate(_AR_DIGITS)


def tokens(text: str) -> set[str]:
    return {norm(t) for t in NUM.findall(norm(text))}


def _has_url_near(line: str, start: int, end: int, window: int = 90) -> bool:
    for m in URL.finditer(line):
        if abs(m.start() - end) <= window or abs(start - m.end()) <= window:
            return True
    return False


def _is_date_context(line: str, start: int, end: int) -> bool:
    try:
        value = float(norm(line[start:end]).replace(",", "."))
    except ValueError:
        return False
    if not (1 <= value <= 31 or 1900 <= value <= 2100):
        return False
    before = line[max(0, start - 12):start].rstrip()
    after = line[end:end + 12].lstrip()
    return (any(before.endswith(month) for month in MONTHS)
            or any(after.startswith(month) for month in MONTHS))


def _label_before(line: str, start: int) -> bool:
    head = line[max(0, start - 16):start].rstrip()
    return any(head.endswith(word) for word in LABEL_BEFORE)


def _is_dimension(line: str, start: int, end: int) -> bool:
    """٣٦٠×٧٤٠ أو 16:9 — مقاس، مش رقم تسويقي."""
    before = line[max(0, start - 2):start]
    after = line[end:end + 2]
    if len(before) == 2 and before[1] in ("×", "x", "X", ":") and before[0].isdigit():
        return True
    return (len(after) == 2 and after[0] in ("×", "x", "X", ":")
            and (after[1].isdigit() or after[1] in "٠١٢٣٤٥٦٧٨٩"))


def _is_score(line: str, start: int, end: int) -> bool:
    for m in SCORE.finditer(line):
        if m.start() <= start and end <= m.end():
            return True
    return False


def _safe_neighbor(line: str, end: int) -> bool:
    tail = line[end: end + 12].lstrip(" ")
    return any(tail.startswith(x) for x in SAFE_NEIGHBORS)


WORD_MONEY = re.compile(
    r"(?:خمسمائة|خمسمية|أربعمائة|اربعمية|ثلاثمائة|تلتمية|مائتين|ميتين|مائة|مية|"
    r"ألفين|الفين|ألف|الف|مليون|عشرين|تلاتين|أربعين|خمسين|ستين|سبعين|تمانين|تسعين|"
    r"عشرة|عشره)(?=\s*(?:جنيه|جنية|ريال|دولار|يورو))")


def audit(text: str, allowed_texts=()) -> dict:
    """بيرجع النص بعد استبدال الأرقام بلا مصدر، وقائمة اللي اتشال."""
    text = text or ""
    allowed = set()
    for item in allowed_texts or ():
        allowed |= tokens(item)
    removed: list[str] = []
    # الرقم بالحروف قبل عملة بيتحول «غير معروف» زي الرقم العادي
    def _word_money(match):
        removed.append(match.group(0))
        return UNKNOWN
    text = WORD_MONEY.sub(_word_money, text)
    out_lines: list[str] = []

    for line in text.splitlines():
        if not NUM.search(line):
            out_lines.append(line)
            continue
        marker_end = 0
        marker = LIST_MARKER.match(line)
        if marker:
            marker_end = marker.end()
        pieces: list[str] = []
        last = 0
        for m in NUM.finditer(line):
            start, end = m.start(), m.end()
            raw = m.group(0)
            keep = True
            if end <= marker_end:
                keep = True
            elif URL.search(line) and any(u.start() <= start < u.end() for u in URL.finditer(line)):
                keep = True
            elif norm(raw) in allowed:
                keep = True
            elif _is_date_context(line, start, end):
                keep = True
            elif _safe_neighbor(line, end):
                keep = True
            elif _label_before(line, start):
                keep = True
            elif _is_score(line, start, end):
                keep = True
            elif _is_dimension(line, start, end):
                keep = True
            elif _has_url_near(line, start, end):
                keep = True
            else:
                keep = False
            if keep:
                continue
            # «لـ٣٢٠» أو «بـ٣٢٠»: السابقة بتتشال مع الرقم عشان الجملة تفضل سليمة
            prefix = ""
            head = line[max(0, start - 2):start]
            if head.endswith(("لـ", "بـ", "الـ")):
                prefix = head[-2:]
                start -= 2
            pieces.append(line[last:start])
            pieces.append(UNKNOWN)
            last = end
            removed.append(raw)
        if pieces:
            pieces.append(line[last:])
            out_lines.append("".join(pieces))
        else:
            out_lines.append(line)

    return {"text": "\n".join(out_lines), "removed": removed, "count": len(removed)}
