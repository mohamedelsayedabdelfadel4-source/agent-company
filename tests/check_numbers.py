#!/usr/bin/env python3
"""فحص بوابة الأرقام: python3 tests/check_numbers.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from company.numbers import audit  # noqa: E402

INVENTED = """## مقارنة السوق
- فرحة تك: ٣٠٠ جنيه — المصدر: موقعهم الرسمي، ١٥ يناير ٢٠٢٥.
- زفافي دوت كوم: ٥٠٠ جنيه.
التوصية: ننزل السعر لـ٣٢٠ جنيه.
"""

SOURCED = """## مقارنة السوق
- منافس أ: ٣٩٩ جنيه — المصدر: https://example.com/pricing (اتفتح ٢٨ ديسمبر ٢٠٢٦).
- سعرنا: ٣٩٩ جنيه حسب طلب المالك.
"""


def main() -> int:
    bad = audit(INVENTED, ["سعرنا ٣٩٩ جنيه"])
    assert bad["count"] == 3, bad
    assert "٣٠٠" not in bad["text"] and "غير معروف" in bad["text"], bad["text"]
    assert "لـغير معروف" not in bad["text"], bad["text"]

    good = audit(SOURCED, ["سعرنا ٣٩٩ جنيه"])
    assert good["count"] == 0, good
    assert "٣٩٩" in good["text"] and "https://example.com/pricing" in good["text"]

    owner = audit("الميزانية ٥٠٠ جنيه.", ["الميزانية ٥٠٠ جنيه"])
    assert owner["count"] == 0, owner

    print("بوابة الأرقام: تمام — ٣ أرقام مخترعة اتشالت، واللي معاه لينك فضل.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
