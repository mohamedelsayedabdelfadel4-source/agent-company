"""بوابة الأرقام: كل رقم في التسليم لازم يكون ليه مصدر مقروء في نفس النص.

القاعدة: رقم من غير لينك مصدر (أو من غير ما يكون المالك قاله في طلبه) بيتشال
ويتحول لـ«غير معروف». الفحص ده بيتنفذ على كلام المرشحين قبل الحكم، وعلى
التسليم النهائي قبل ما يتكتب — مش نصيحة في برومبت.
"""
from __future__ import annotations

import re

UNKNOWN = "غير معروف"

_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
NUM = re.compile(r"[0-9٠-٩]+(?:[.,٫][0-9٠-٩]+)?")
URL = re.compile(r"https?://[^\s،؛»)\]]+")
LIST_MARKER = re.compile(r"^[\s*_>#•\-]*[0-9٠-٩]{1,2}\s*[.)\-]\s")
MONTHS = ("يناير", "فبراير", "مارس", "أبريل", "ابريل", "مايو", "يونيو", "يوليو",
          "أغسطس", "اغسطس", "سبتمبر", "أكتوبر", "اكتوبر", "نوفمبر", "ديسمبر")

# كلمات لو جنب الرقم بتخليه «مصدر»: مش رقم تسويقي مخترع
SAFE_NEIGHBORS = ("px", "بكسل", "ms", "مللي", "ثانية", "دقيقة", "ساعة", "٪", "%",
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
    around = line[max(0, start - 14): end + 14]
    return any(month in around for month in MONTHS)


def _label_before(line: str, start: int) -> bool:
    head = line[max(0, start - 14):start]
    return any(word in head for word in LABEL_BEFORE)


def _is_dimension(line: str, start: int, end: int) -> bool:
    """٣٦٠×٧٤٠ أو 16:9 — مقاس، مش رقم تسويقي."""
    before = line[max(0, start - 1):start]
    after = line[end:end + 1]
    return before in ("×", "x", "X", ":") or after in ("×", "x", "X", ":")


def _is_score(line: str, start: int, end: int) -> bool:
    for m in SCORE.finditer(line):
        if m.start() <= start and end <= m.end():
            return True
    return False


def _safe_neighbor(line: str, end: int) -> bool:
    tail = line[end: end + 12].lstrip(" ")
    return any(tail.startswith(x) for x in SAFE_NEIGHBORS)


def audit(text: str, allowed_texts=()) -> dict:
    """بيرجع النص بعد استبدال الأرقام بلا مصدر، وقائمة اللي اتشال."""
    text = text or ""
    allowed = set()
    for item in allowed_texts or ():
        allowed |= tokens(item)
    removed: list[str] = []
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
