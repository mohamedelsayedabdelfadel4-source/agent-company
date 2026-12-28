"""بيانات حقيقية من داتابيز الموقع (Cloudflare D1): قراءة فقط، إجماليات بس.

الشركة كانت بتشتغل بأرقام «غير معروف» لأنها مش شايفة داتابيز الموقع ولا حساب
الإعلانات. الملف ده بيوصّلها بالقراءة الحقيقية، وبقواعد صارمة:

- الاستعلامات نصوص ثابتة هنا (قائمة بيضاء). مفيش SQL جاي من الموديل خالص.
- كل استعلام لازم يبدأ بـSELECT، وأي كلمة كتابة بتترفض قبل ما النداء يطلع.
  ده فحص في الكود، مش وعد في برومبت.
- مفيش عمود فيه اسم عميل أو تليفون أو إيميل أو آي بي أو توكن بيتقرا. اللي
  بيطلع إجماليات وحالة طلبات بأرقامها وبس، وده اللي بيمشي في اللوج والتسليم
  (الريبو عام و Actions لوج مفتوح للكل).
- المفاتيح بتتقرا من البيئة (أسرار جيت هب) ومبتتكتبش في أي ملف في الريبو.
- لو المفاتيح مش موجودة أو القراءة فشلت: نص «غير متاح» واضح، ومفيش اختراع أرقام.

مصروف الإعلانات مالهوش قراءة آلية (مفيش حساب إعلانات متوصل)، فبيتقرا من
manual-metrics.json اللي محمد بيكتب فيه، أو من متغير ADS_SPEND_EGP. لو مش
مكتوب: «غير معروف».
"""
from __future__ import annotations

import json
import os
import re
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
MANUAL_PATH = ROOT / "manual-metrics.json"
CAIRO = ZoneInfo("Africa/Cairo")
API = "https://api.cloudflare.com/client/v4/accounts/{account}/d1/database/{db}/query"

# كلمات ممنوعة في أي استعلام: أي كتابة أو تغيير في الداتابيز
WRITE_WORDS = re.compile(
    r"\b(insert|update|delete|drop|alter|create|replace|attach|detach|pragma|"
    r"vacuum|reindex|trigger|begin|commit|rollback)\b", re.I)
# أعمدة فيها بيانات عملاء أو أسرار: ممنوع تتقرا أصلًا
SENSITIVE = re.compile(
    r"\b(customer_name|customer_phone|customer_email|guest_name|host_token|"
    r"order_token|ip|message|note|data)\b", re.I)
# العمود cfg فيه اسم العروسين وأسماء الضيوف، فمسموح منه حاجتين بس: بولين
# «كارت مطبوع» و«بريميم» عن طريق json_extract. أي استخدام تاني لـcfg بيترفض.
CFG_USE = re.compile(
    r"json_extract\s*\(\s*cfg\s*,\s*'\$\.(?:printCard|premium)'\s*\)", re.I)

# ------------------------------------------------------------------ الاستعلامات
# كلهم إجماليات أو حقول حالة. ولا واحد فيهم بيرجّع اسم أو تليفون أو إيميل.
QUERIES: dict[str, str] = {
    "orders": """
        SELECT COUNT(*) AS total,
               SUM(CASE WHEN paid=1 THEN 1 ELSE 0 END) AS paid,
               SUM(CASE WHEN paid=1 AND free=1 THEN 1 ELSE 0 END) AS paid_free,
               SUM(CASE WHEN paid=0 THEN 1 ELSE 0 END) AS unpaid,
               SUM(CASE WHEN archived=1 THEN 1 ELSE 0 END) AS archived,
               SUM(CASE WHEN paid=1 AND free=0
                        AND json_extract(cfg,'$.printCard')=1 THEN 1 ELSE 0 END) AS paid_print,
               SUM(CASE WHEN paid=1 AND free=0
                        AND json_extract(cfg,'$.premium')=1 THEN 1 ELSE 0 END) AS paid_premium
        FROM orders
    """,
    "recent_orders": """
        SELECT id, date(created_at) AS day, status, paid, free, archived
        FROM orders ORDER BY id DESC LIMIT 20
    """,
    "last30": "SELECT COUNT(*) AS n FROM orders WHERE created_at >= datetime('now','-30 day')",
    "prices": "SELECT v FROM settings WHERE k='site'",
    "offer": "SELECT v FROM settings WHERE k='offer'",
    "visits": "SELECT day, kind, COUNT(*) AS n FROM visits GROUP BY day, kind",
    "congrats": """
        SELECT COUNT(*) AS total,
               SUM(CASE WHEN approved=1 THEN 1 ELSE 0 END) AS approved
        FROM congratulations
    """,
    "funnel": "SELECT e, COUNT(*) AS n FROM funnel_events GROUP BY e ORDER BY n DESC LIMIT 20",
}

NOT_CONNECTED = """## بيانات حقيقية من داتابيز الموقع: مش متاحة
الشركة مش موصولة بداتابيز الموقع في التشغيل ده (المفاتيح مش موجودة).
يعني أي رقم مالي (طلبات، إيراد، زوار) **غير معروف** في التسليم ده.
ممنوع تخترع رقم أو تقدّر من عندك. لو المهمة مالية، اكتب «غير معروف» وسببها.
"""


def _ar(value) -> str:
    """أرقام عربية-هندية زي باقي نصوص الشركة."""
    return str(value).translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))


def _now() -> datetime:
    return datetime.now(CAIRO)


def _guard(sql: str) -> str:
    """بيمنع أي استعلام مش قراءة قبل ما يطلع. بيرفع ValueError."""
    text = " ".join((sql or "").split())
    if not re.match(r"^select\b", text, re.I):
        raise ValueError("الاستعلام لازم يبدأ بـSELECT")
    bad = WRITE_WORDS.search(text)
    if bad:
        raise ValueError(f"كلمة كتابة في الاستعلام: {bad.group(1)}")
    leak = SENSITIVE.search(text)
    if leak:
        raise ValueError(f"عمود فيه بيانات عملاء في الاستعلام: {leak.group(1)}")
    if re.search(r"\bselect\s+\*", text, re.I):
        raise ValueError("SELECT * ممنوع: الاستعلامات مكتوبة بأعمدتها")
    if re.search(r"\bcfg\b", CFG_USE.sub("", text), re.I):
        raise ValueError("استخدام لعمود cfg بره json_extract المسموح")
    return text


def _check_all() -> None:
    """فحص القائمة البيضاء نفسها وقت الاستيراد: أي استعلام مكتوب غلط يفشل بدري."""
    for name, sql in QUERIES.items():
        _guard(sql)


_check_all()


def _env() -> tuple[str, str, str]:
    return (os.environ.get("CLOUDFLARE_API_TOKEN", "").strip(),
            os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip(),
            os.environ.get("VOWLY_D1_DATABASE_ID", "").strip())


def _post(sql: str, token: str, account: str, db: str, timeout: float = 20) -> list[dict]:
    body = json.dumps({"sql": _guard(sql)}).encode("utf-8")
    req = urllib.request.Request(
        API.format(account=account, db=db), data=body, method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    if not payload.get("success"):
        raise RuntimeError("cloudflare: " + json.dumps(payload.get("errors") or [])[:200])
    block = (payload.get("result") or [{}])[0]
    if block.get("success") is False:
        raise RuntimeError("d1: " + json.dumps(block.get("errors") or [])[:200])
    return block.get("results") or []


# ------------------------------------------------------------------ الإدخال اليدوي
def manual_metrics() -> dict:
    if not MANUAL_PATH.exists():
        return {}
    try:
        data = json.loads(MANUAL_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def ads_spend(month: str | None = None, manual: dict | None = None) -> float | None:
    """مصروف الإعلانات: متغير البيئة الأول، وبعده ملف الإعدادات. مفيش تخمين."""
    env = os.environ.get("ADS_SPEND_EGP", "").strip()
    if env:
        try:
            return float(env)
        except ValueError:
            pass
    data = manual if manual is not None else manual_metrics()
    spend = (data.get("ads_spend_egp") or {})
    if not isinstance(spend, dict):
        return None
    key = month or _now().strftime("%Y-%m")
    value = spend.get(key, spend.get("default"))
    try:
        return float(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------------ الحسابات
def _int(value) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _prices(rows: list[dict]) -> dict:
    out = {"base": None, "print": None, "premium": None}
    if not rows:
        return out
    try:
        site = json.loads(rows[0].get("v") or "{}")
    except (TypeError, ValueError):
        return out
    for key in out:
        value = site.get(key)
        if isinstance(value, (int, float)):
            out[key] = int(value)
    return out


def _offer(rows: list[dict]) -> dict:
    # مفيش صف عرض = مش معروف. ما نخترعش «شغال لحد 2027» من عندنا.
    until = ""
    on = None
    if rows:
        try:
            cfg = json.loads(rows[0].get("v") or "{}")
        except (TypeError, ValueError):
            cfg = {}
        if isinstance(cfg.get("until"), str) and cfg["until"]:
            until = cfg["until"]
        if cfg.get("on") is False:
            on = False
        elif cfg.get("on") is True:
            on = True
    return {"on": on, "until": until[:10]}


def _visits(rows: list[dict], at: datetime) -> dict:
    today = at.strftime("%Y-%m-%d")
    week = (at.date() - timedelta(days=6)).isoformat()
    out = {"today": {"s": 0, "i": 0}, "week": {"s": 0, "i": 0}, "total": {"s": 0, "i": 0}}
    for row in rows:
        kind = "i" if row.get("kind") == "i" else "s"
        n = _int(row.get("n"))
        day = str(row.get("day") or "")
        out["total"][kind] += n
        if day >= week:
            out["week"][kind] += n
        if day == today:
            out["today"][kind] += n
    return out


def _facts(rows: dict, at: datetime, manual: dict) -> dict:
    o = (rows.get("orders") or [{}])[0]
    prices = _prices(rows.get("prices") or [])
    paid = _int(o.get("paid"))
    paid_free = _int(o.get("paid_free"))
    paid_real = max(0, paid - paid_free)
    base = prices["base"] or 0
    revenue = (paid_real * base
               + _int(o.get("paid_print")) * (prices["print"] or 0)
               + _int(o.get("paid_premium")) * (prices["premium"] or 0))
    return {
        "orders": {
            "total": _int(o.get("total")), "paid": paid, "paid_free": paid_free,
            "paid_real": paid_real, "unpaid": _int(o.get("unpaid")),
            "archived": _int(o.get("archived")),
            "paid_print": _int(o.get("paid_print")),
            "paid_premium": _int(o.get("paid_premium")),
            "last30": _int((rows.get("last30") or [{}])[0].get("n")),
        },
        "revenue_egp": revenue,
        "avg_order_egp": round(revenue / paid_real, 1) if paid_real else 0,
        "prices": prices,
        "offer": _offer(rows.get("offer") or []),
        "visits": _visits(rows.get("visits") or [], at),
        "congrats": {"total": _int((rows.get("congrats") or [{}])[0].get("total")),
                     "approved": _int((rows.get("congrats") or [{}])[0].get("approved"))},
        "ads_spend_egp": ads_spend(at.strftime("%Y-%m"), manual),
        "recent_orders": [{"id": _int(r.get("id")), "day": str(r.get("day") or ""),
                           "status": str(r.get("status") or ""),
                           "paid": _int(r.get("paid")), "free": _int(r.get("free"))}
                          for r in (rows.get("recent_orders") or [])][:10],
        "funnel": {str(r.get("e") or ""): _int(r.get("n")) for r in (rows.get("funnel") or [])},
    }


def _text(facts: dict, at: datetime) -> str:
    o = facts["orders"]
    v = facts["visits"]
    p = facts["prices"]
    money = lambda x: _ar(int(x)) if x is not None else "غير معروف"  # noqa: E731
    price_parts = [f"{label} {money(p[key])} جنيه"
                   for key, label in (("base", "الأساسي"), ("print", "الكارت المطبوع"),
                                      ("premium", "البريميم")) if p[key] is not None]
    price_line = " · ".join(price_parts) or "غير معروف"
    status = " · ".join(
        f"#{_ar(r['id'])} {r['day']} {'مدفوع' if r['paid'] else 'مستني الدفع'}"
        + (" مجاني" if r["free"] else "")
        for r in facts["recent_orders"]) or "مفيش طلبات"
    spend = facts["ads_spend_egp"]
    return "\n".join([
        "## بيانات حقيقية من داتابيز الموقع (إجماليات، مفيش أي بيانات عملاء)",
        f"- المصدر: داتابيز موقع ڤاولي على كلاودفلير (D1)، قراءة مباشرة "
        f"{at.strftime('%Y-%m-%d %H:%M')} بتوقيت القاهرة.",
        f"- الطلبات: الإجمالي {_ar(o['total'])} · مدفوعة {_ar(o['paid'])} · "
        f"مدفوعة ومجانية {_ar(o['paid_free'])} · مستنية الدفع {_ar(o['unpaid'])} · "
        f"مؤرشفة {_ar(o['archived'])} · آخر ٣٠ يوم {_ar(o['last30'])}",
        f"- إيراد محسوب بأسعار الموقع الحالية (تقدير، مش مؤكد) {money(facts['revenue_egp'])} جنيه (محسوب بأسعار الموقع الحالية "
        f"على الطلبات المدفوعة اللي مش مجانية) · متوسط الطلب المدفوع "
        f"{money(facts['avg_order_egp'])} جنيه",
        f"- أسعار الموقع دلوقتي: {price_line}",
        "- عرض المجاني: " + (
            ("شغال لحد " + facts["offer"]["until"]) if facts["offer"]["on"] is True
            else "مقفول" if facts["offer"]["on"] is False else "غير معروف"),
        f"- الزوار: النهاردة {_ar(v['today']['s'])} موقع + {_ar(v['today']['i'])} دعوات · "
        f"آخر ٧ أيام {_ar(v['week']['s'])} + {_ar(v['week']['i'])} · "
        f"الإجمالي {_ar(v['total']['s'])} + {_ar(v['total']['i'])}",
        f"- التهاني: {_ar(facts['congrats']['total'])} (معتمدة {_ar(facts['congrats']['approved'])})",
        f"- مصروف الإعلانات: {('جنيه ' + money(spend)) if spend is not None else 'غير معروف'} "
        f"(مفيش قراءة آلية لحساب الإعلانات؛ بيتكتب بإيد في manual-metrics.json)",
        f"- حالة آخر الطلبات: {status}",
        "",
        "**قاعدة ملزمة:** أي رقم مالي في التسليم لازم يكون موجود في البلوك ده حرفيًا. "
        "أي رقم مش موجود تكتبه «غير معروف». ممنوع تجيب رقم من برّه البلوك.",
    ])


def snapshot(timeout: float = 20) -> dict:
    """بيرجع {ok, at, text, facts, error}. عمره ما بيرفع استثناء."""
    at = _now()
    token, account, db = _env()
    manual = manual_metrics()
    if not (token and account and db):
        return {"ok": False, "at": at.strftime("%Y-%m-%d %H:%M"), "text": NOT_CONNECTED,
                "facts": {}, "error": "missing env", "status": "مش موصولة"}
    try:
        rows = {name: _post(sql, token, account, db, timeout) for name, sql in QUERIES.items()}
    except Exception as exc:  # noqa: BLE001 - القراءة مش توقف الشركة
        reason = " ".join(str(exc).split())[:120]
        return {"ok": False, "at": at.strftime("%Y-%m-%d %H:%M"),
                "text": NOT_CONNECTED + f"\nسبب التعذر: {reason}\n",
                "facts": {}, "error": reason, "status": "القراءة فشلت"}
    facts = _facts(rows, at, manual)
    return {"ok": True, "at": at.strftime("%Y-%m-%d %H:%M"), "text": _text(facts, at),
            "facts": facts, "error": "", "status": "مقروءة"}


def provenance(result: dict) -> str:
    """بلوك المصدر اللي بيتحط آخر التسليم: من فين الأرقام، وإيه اللي مش موجود."""
    if result.get("ok"):
        return ("## الأرقام الحقيقية اللي اتشغلت عليها الشركة\n"
                f"- المصدر: داتابيز الموقع (Cloudflare D1)، قراءة مباشرة "
                f"{result['at']} بتوقيت القاهرة. إجماليات بس، مفيش بيانات عملاء.\n"
                "- أي رقم مالي مش موجود في البلوك ده اتكتب «غير معروف» ومخترعناهوش.\n\n"
                + result["text"])
    return ("## الأرقام الحقيقية اللي اتشغلت عليها الشركة\n"
            f"- الداتابيز مش متاحة في التشغيل ده ({result.get('status', 'غير معروف')}). "
            "يعني الأرقام المالية في التسليم «غير معروف».\n\n" + result["text"])
