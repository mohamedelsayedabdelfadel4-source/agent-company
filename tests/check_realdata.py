#!/usr/bin/env python3
"""فحص قراءة البيانات الحقيقية: python3 tests/check_realdata.py

مفيش شبكة هنا: النداء بيتستبدل ببيانات ثابتة، والفحص بيتأكد من ٤ حاجات:
١) أي استعلام كتابة أو فيه عمود عملاء بيترفض قبل ما يطلع.
٢) الاستعلامات المكتوبة نفسها كلها قراءة وأعمدة آمنة.
٣) الحساب صح، والأرقام اللي بتطلع مفيها ولا بيان عميل (تليفون المالك مثلًا).
٤) اللي مش موجود بيتكتب «غير معروف»، وبوابة الأرقام بتحمي البلوك الحقيقي.
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from company import realdata  # noqa: E402
from company.numbers import audit  # noqa: E402

TODAY = realdata._now().strftime("%Y-%m-%d")

ROWS = {
    "orders": [{"total": 5, "paid": 4, "paid_free": 2, "unpaid": 1, "archived": 0,
                "paid_print": 1, "paid_premium": 0}],
    "recent_orders": [{"id": 12, "day": "2026-12-27", "status": "paid", "paid": 1, "free": 0},
                      {"id": 11, "day": "2026-12-20", "status": "paid", "paid": 1, "free": 1}],
    "last30": [{"n": 3}],
    # settings.site فيها رقم تليفون الدعم: لازم مايطلعش في النص
    "prices": [{"v": json.dumps({"base": 100, "print": 130, "support": "201023257600",
                                 "disabled": []})}],
    "offer": [{"v": json.dumps({"on": True, "until": "2027-01-01T00:00:00+02:00"})}],
    "visits": [{"day": TODAY, "kind": "s", "n": 7}, {"day": TODAY, "kind": "i", "n": 2},
               {"day": "2026-12-01", "kind": "s", "n": 40}],
    "congrats": [{"total": 3, "approved": 2}],
    "funnel": [{"e": "order_start", "n": 4}],
}


def stub(rows):
    by_sql = {realdata._guard(realdata.QUERIES[name]): rows[name] for name in realdata.QUERIES}
    return lambda sql, token, account, db, timeout=20: by_sql[realdata._guard(sql)]


def check_guard() -> None:
    bad = ["DELETE FROM orders", "UPDATE orders SET paid=1", "DROP TABLE orders",
           "PRAGMA table_info(orders)", "SELECT * FROM orders",
           "SELECT customer_phone FROM orders", "SELECT cfg FROM orders",
           "SELECT v FROM settings WHERE k='site' -- insert"]
    for sql in bad:
        try:
            realdata._guard(sql)
        except ValueError:
            continue
        raise AssertionError("استعلام خطر عدّى من غير رفض: " + sql)

    for name, sql in realdata.QUERIES.items():
        realdata._guard(sql)  # كلهم لازم يعدّوا
        for word in ("customer_name", "customer_phone", "guest_name", "insert", "update"):
            assert word not in sql.lower(), f"{name} فيه {word}"


def check_offline() -> None:
    saved = {k: os.environ.pop(k, None)
             for k in ("CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID", "VOWLY_D1_DATABASE_ID")}
    try:
        res = realdata.snapshot()
        assert res["ok"] is False, res
        assert "غير معروف" in res["text"], res["text"]
        assert "مش موصولة" in res["status"], res["status"]
        assert res["facts"] == {}, res["facts"]
    finally:
        for key, value in saved.items():
            if value is not None:
                os.environ[key] = value


def check_live_stub() -> None:
    os.environ["CLOUDFLARE_API_TOKEN"] = "test-token"
    os.environ["CLOUDFLARE_ACCOUNT_ID"] = "test-account"
    os.environ["VOWLY_D1_DATABASE_ID"] = "test-db"
    original = realdata._post
    realdata._post = stub(ROWS)
    try:
        res = realdata.snapshot()
        assert res["ok"] is True, res
        facts = res["facts"]
        # ٤ مدفوعة، منهم ٢ مجانية => ٢ مدفوعة فعلية × ١٠٠ + كارت مطبوع ١ × ١٣٠
        assert facts["orders"]["paid_real"] == 2, facts["orders"]
        assert facts["revenue_egp"] == 330, facts
        assert facts["visits"]["today"] == {"s": 7, "i": 2}, facts["visits"]
        assert facts["visits"]["total"]["s"] == 47, facts["visits"]
        assert facts["ads_spend_egp"] is None, facts
        text = res["text"]
        assert "201023257600" not in text, "تليفون المالك طلع في النص"
        assert "غير معروف" in text, text
        assert "٣٣٠" in text, text
        assert "١٠٠" in text and "١٣٠" in text, text

        # بوابة الأرقام: أرقام البلوك الحقيقي بتعدّي، والرقم المخترع بيتشال
        invented = text + "\n- سعر المنافس ٥٠٠ جنيه والتكلفة ٢٥٠.\n"
        cleaned = audit(invented, [text])
        assert cleaned["count"] == 2, cleaned
        assert "٥٠٠" not in cleaned["text"] and "٢٥٠" not in cleaned["text"], cleaned["text"]
        assert "٣٣٠" in cleaned["text"], cleaned["text"]
    finally:
        realdata._post = original


def check_manual() -> None:
    os.environ.pop("ADS_SPEND_EGP", None)
    assert realdata.ads_spend("2026-12", {"ads_spend_egp": {"2026-12": 500}}) == 500.0
    assert realdata.ads_spend("2026-01", {"ads_spend_egp": {"2026-12": 500}}) is None
    assert realdata.ads_spend("2026-12", {"ads_spend_egp": {"2026-12": None}}) is None
    assert realdata.ads_spend("2026-12", {}) is None
    os.environ["ADS_SPEND_EGP"] = "750"
    try:
        assert realdata.ads_spend("2026-12", {}) == 750.0
    finally:
        os.environ.pop("ADS_SPEND_EGP", None)


def main() -> int:
    check_guard()
    check_offline()
    check_live_stub()
    check_manual()
    print("فحص البيانات الحقيقية: كل الفحوصات عدّت ✅")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
