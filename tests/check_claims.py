#!/usr/bin/env python3
"""فحص بوابة الادعاءات: python3 tests/check_claims.py

الادعاءات غير الرقمية (ترخيص، تسجيل، اعتماد، شهادة) من غير مصدر لازم تتشال
بالظبط زي الأرقام المخترعة، والمرشح اللي فيها لازم ياخد صفر.
"""
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from company.claims import MARK, audit_claims  # noqa: E402

# الجملة اللي طلعت فعلًا في تسليم حقيقي
REAL = "الترخيص والتحقق: قراءة مباشرة من الداتابيز بصلاحية تجارية موثقة."


def check_strips() -> None:
    res = audit_claims(REAL)
    assert res["count"] >= 2, res
    assert MARK in res["text"], res["text"]
    assert "موثقة" not in res["text"], res["text"]
    assert "الترخيص" not in res["text"], res["text"]

    for text in ("شركة مسجلة في مصر", "عندنا سجل تجاري", "شهادة ISO 9001",
                 "وكيل رسمي لڤاولي", "ضمان استرداد كامل", "حاصل على ترخيص",
                 "بطاقة ضريبية سارية", "رقم ضريبي ١٢٣"):
        out = audit_claims(text)
        assert out["count"] >= 1, (text, out)
        assert MARK in out["text"], (text, out["text"])


def check_keeps_sourced() -> None:
    sourced = "معتمد من وزارة التموين — المصدر: https://example.com/cert"
    assert audit_claims(sourced)["count"] == 0, audit_claims(sourced)
    # كلمة موجودة في كلام المالك/البيانات الحقيقية: مسموحة
    facts = "- التهاني: ١ (معتمدة ٠)"
    assert audit_claims("التهاني: ١ (معتمدة ٠)", [facts])["count"] == 0
    # كلام عادي مش ادعاء
    for text in ("محتاج اعتمادك على السعر", "التحقق من رقم الطلب #٧٢",
                 "الشهادة الجامعية مش مطلوبة", "*الحالة: معتمد للمراجعة*",
                 "راجع سياسة الاستخدام والترخيص"):
        out = audit_claims(text)
        assert out["count"] == 0, (text, out)


def check_wiring() -> None:
    """المهم إن البوابة متوصلة بالحكم فعلاً، مش مكتوبة ومتسابة."""
    source = (ROOT / "company" / "pipeline.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    names = {node.func.id for node in ast.walk(tree)
             if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
    assert "audit_claims" in names, "البوابة مش متوصلة في pipeline.py"
    assert "claims_note" in names, "سطر تنبيه الادعاءات مش متحطوط"
    assert 'cand.get("claims")' in source, "الحكم مش بيرجّع صفر لمرشح فيه ادعاء"


def main() -> int:
    check_strips()
    check_keeps_sourced()
    check_wiring()
    print("بوابة الادعاءات: تمام — الادعاءات بلا مصدر بتتشال، واللي معاه لينك فضل.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
