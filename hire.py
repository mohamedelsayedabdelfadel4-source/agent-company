#!/usr/bin/env python3
"""توظيف كرسي جديد أو شيل كرسي — من غير ما حد يلمس كود.

بيتنادى من ووركفلو GitHub Actions، ومحمد بينده الووركفلو من صفحة المكتب على الموبايل:

    .github/workflows/hire.yml   →  ACTION=hire
    .github/workflows/fire.yml   →  ACTION=fire

المدخلات بتيجي كمتغيرات بيئة:
    NAME        اسم الكرسي / الموظف
    ROLE        دوره في سطر
    DEPT        القسم (اسم عربي أو id)
    DUTY        شغله بالتفصيل — بيعمل إيه وبيسلّم إيه
    REPORTS_TO  تحت مين (اختياري، id كرسي موجود)
    ISSUE_BODY  نص طلب التوظيف الجاي من Issue (اختياري — فيه علامة hire-request)
    SEAT        (في الشيل) اسم الكرسي أو رقمه

اللي بيعمله: بيتحقق من المدخلات، بيضيف الكرسي ودفتره في company/seats_extra.json،
وبيحدّث state.json عشان صفحة المكتب تشوف المكتب الجديد على طول. الكوميت بيتعمل
في الووركفلو نفسه. مفيش شبكة ولا مفاتيح هنا — قراءة وكتابة ملفات بس.
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

from company.extra import load_extra, save_extra  # noqa: E402
from company.seats import DEPARTMENTS, DEPT_BY_ID, SEAT_BY_ID, SEATS  # noqa: E402

STATE = BASE / "state.json"

MAX_NAME = 60
MAX_ROLE = 90
MAX_DUTY = 800

# كلمات بندل بيها على القسم لو المدخل مش مكتوب صح
DEPT_HINTS = {
    "design": ("تصميم", "لوجو", "هوية", "واجه", "ألوان", "الوان", "شكل", "موشن", "أنيميشن", "انيميشن"),
    "engineering": ("كود", "برمج", "موقع", "سيرفر", "قاعدة بيانات", "api", "تقني", "نشر", "أتمتة", "اتمتة"),
    "qa": ("جودة", "فحص", "اختبار", "مراجعة", "أمان", "امان", "تدقيق", "باگ", "باج"),
    "marketing": ("تسويق", "محتوى", "سوشيال", "إعلان", "اعلان", "كابشن", "حملة", "بوست", "نمو"),
    "media": ("فيديو", "ريلز", "صوت", "مونتاج", "تصوير", "موسيقى"),
    "research": ("بحث", "سوق", "منافس", "مصدر", "تحليل", "دراسة"),
    "sales": ("مبيعات", "بيع", "عرض سعر", "عميل جديد", "عروض"),
    "support": ("دعم", "شكوى", "استرجاع", "خدمة عملاء", "تذاكر", "العملاء", "عميل", "رد على"),
    "finance": ("مالية", "فاتورة", "فواتير", "مدفوعات", "محاسب", "تكلفة", "مصروف",
                "إيراد", "ايراد", "هامش"),
    "product": ("منتج", "أولويات", "اولويات", "تجربة المستخدم", "ملاحظات"),
    "management": ("إدارة", "ادارة", "مدير", "تنسيق", "متابعة", "توظيف"),
}


def now_iso() -> str:
    return datetime.now().astimezone().replace(microsecond=0).isoformat()


def clean(value) -> str:
    """سطر واحد نضيف: من غير أسطر جديدة ولا مسافات زيادة."""
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    return text


def fail(message: str) -> int:
    print("خطأ: " + message)
    return 1


# ------------------------------------------------------------------ قراءة الطلب

def proposal_payload(issue_body: str) -> dict:
    """بيقرا علامة hire-request اللي صفحة المكتب بتحطها في نص الـIssue."""
    match = re.search(r"<!--\s*hire-request\s*(\{.*?\})\s*-->", issue_body or "", re.S)
    if not match:
        return {}
    try:
        data = json.loads(match.group(1))
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def guess_dept(text: str) -> str:
    """القسم من نص حر: بالكلمات المفتاحية. الافتراضي البحث."""
    lowered = clean(text).lower()
    best, best_hits = "research", 0
    for dept_id, words in DEPT_HINTS.items():
        hits = sum(1 for word in words if word in lowered)
        if hits > best_hits:
            best, best_hits = dept_id, hits
    return best


def resolve_dept(raw: str, *texts: str) -> str:
    """القسم اللي محمد اختاره الأول؛ لو مش معروف، بندوّر في الكلام."""
    chosen = clean(raw)
    if chosen in DEPT_BY_ID:
        return chosen
    for dept in DEPARTMENTS:
        if dept["name"] == chosen or (chosen and dept["name"] in chosen):
            return dept["id"]
    return guess_dept(" ".join([chosen, *[clean(t) for t in texts]]))


def make_id(name: str, taken: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    base = base[:24].strip("-") or "custom"
    candidate, n = base, 2
    while candidate in taken:
        candidate = f"{base}-{n}"
        n += 1
    return candidate


def build_playbook(seat: dict) -> dict:
    duty = seat.get("duty") or seat.get("role") or ""
    return {
        "agency": [],
        "process": [
            "اقرا المهمة اللي جاية من مدير قسمك، واكتب في سطر واحد الناتج المطلوب قبل ما تبدأ.",
            f"نفّذ شغلك على قد المهمة بالظبط: {duty}",
            "راجع ناتجك بنفسك قبل التسليم: الأرقام من مصدرها، النص العربي سليم، والملف بيفتح.",
            "سلّم لمدير القسم: الناتج، وإيه اللي اتعمل، وأي حاجة محتاجة قرار.",
        ],
        "deliverables": [
            "الناتج النهائي جاهز للاستخدام زي ما هو.",
            "سطرين: عملت إيه، وإيه اللي محتاج مراجعة.",
        ],
        "never": [
            "متخترعش رقم أو سعر أو موعد — قول مش عارف واطلب المصدر.",
            "متبعتش شغل ناقص عشان تلحق الوقت.",
            "متكلّمش قسم تاني مباشرة — أي طلب من برّه القسم يروح لمدير المشاريع.",
            "متنشرش ولا تصرف فلوس من غير موافقة محمد.",
        ],
    }


# ------------------------------------------------------------------ الحالة

def read_state() -> dict:
    try:
        data = json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def write_state(data: dict) -> None:
    tmp = STATE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(STATE)


def add_seat_to_state(seat: dict) -> None:
    """المكتب بيقرا state.json، فبنحط الكرسي فيه على طول بدل ما نستنى تشغيل جديد."""
    data = read_state()
    if not data:
        return
    seats = data.setdefault("seats", [])
    if not any(item.get("id") == seat["id"] for item in seats):
        seats.append({
            "id": seat["id"], "name": seat["name"], "role": seat["role"],
            "dept": seat["dept"], "kind": "agent", "duty": seat["duty"],
            "manager": False, "hired": True, "status": "idle", "task": "",
            "tokens": 0, "last_summary": "", "updated_at": now_iso(),
        })
    write_state(data)


def drop_seat_from_state(seat_id: str) -> None:
    data = read_state()
    if not data:
        return
    data["seats"] = [item for item in data.get("seats", []) if item.get("id") != seat_id]
    write_state(data)


def mark_proposal_hired(proposal_id: str, seat_id: str) -> None:
    """لو الكرسي جه من اقتراح مسؤول التوظيف، بنعلّم الاقتراح إنه اتنفذ."""
    if not proposal_id:
        return
    data = read_state()
    if not data:
        return
    hit = False
    for key in ("proposals", "reviews"):
        for item in data.get(key, []):
            if isinstance(item, dict) and item.get("id") == proposal_id:
                item["hired_seat"] = seat_id
                item["hired_at"] = now_iso()
                hit = True
    if hit:
        write_state(data)


# ------------------------------------------------------------------ التوظيف

def hire(env: dict) -> int:
    from_issue = proposal_payload(env.get("ISSUE_BODY", ""))

    name = clean(env.get("NAME"))[:MAX_NAME] or clean(from_issue.get("name"))[:MAX_NAME]
    role = clean(env.get("ROLE"))[:MAX_ROLE] or clean(from_issue.get("role"))[:MAX_ROLE]
    duty = clean(env.get("DUTY"))[:MAX_DUTY] or clean(from_issue.get("duty"))[:MAX_DUTY]
    dept_raw = clean(env.get("DEPT")) or clean(from_issue.get("dept"))
    reports_to = clean(env.get("REPORTS_TO")) or clean(from_issue.get("reports_to"))
    proposal_id = clean(from_issue.get("proposal"))

    if not name:
        return fail("مفيش اسم للكرسي. اكتب اسم الموظف أو الوظيفة (زي: منسّق متابعة).")
    if not duty:
        return fail("مفيش وصف للشغل. اكتب الموظف بيعمل إيه وبيسلّم إيه.")
    if not role:
        role = duty[:MAX_ROLE]

    for seat in SEATS:
        if clean(seat.get("name")) == name:
            print(f"الكرسي «{name}» موجود في الشركة بالفعل ({seat['id']}) — مفيش حاجة اتعملت.")
            return 0

    dept = resolve_dept(dept_raw, name, role, duty)
    extra = load_extra()
    seat = {
        "id": make_id(name, set(SEAT_BY_ID)),
        "name": name,
        "role": role,
        "dept": dept,
        "kind": "agent",
        "hired": True,
        "duty": duty,
        "added_at": now_iso(),
        "source": "office",
    }
    if reports_to in SEAT_BY_ID:
        seat["reports_to"] = reports_to
    elif reports_to:
        print(f"تنبيه: «{reports_to}» مش رقم كرسي معروف، فالكرسي هيبقى تحت مدير قسمه.")

    extra["seats"].append(seat)
    extra["playbooks"][seat["id"]] = build_playbook(seat)
    save_extra(extra)
    add_seat_to_state(seat)
    mark_proposal_hired(proposal_id, seat["id"])

    dept_name = DEPT_BY_ID.get(dept, {}).get("name", dept)
    print("اتوظف كرسي جديد:")
    print(f"  الاسم: {seat['name']}")
    print(f"  الرقم: {seat['id']}")
    print(f"  القسم: {dept_name} ({dept})")
    print(f"  الدور: {seat['role']}")
    print(f"  الشغل: {seat['duty']}")
    if seat.get("reports_to"):
        print(f"  تحت: {seat['reports_to']}")
    print(f"عدد الكراسي بقى {len(SEATS) + 1}.")
    print("صفحة المكتب هتعرض المكتب الجديد بعد ما الكوميت يوصل Pages (دقيقة تقريبًا).")
    return 0


# ------------------------------------------------------------------ الشيل

def fire(env: dict) -> int:
    target = clean(env.get("SEAT"))
    if not target:
        return fail("اكتب اسم الكرسي أو رقمه اللي عايز تشيله.")
    extra = load_extra()
    hit = next((s for s in extra["seats"] if target in (s.get("id"), s.get("name"))), None)
    if not hit:
        if any(target in (s.get("id"), s.get("name")) for s in SEATS):
            return fail("الكرسي ده من كراسي الشركة الأساسية في company/seats.py، "
                        "فمش بيتشال من الووركفلو. الكراسي اللي بتتشال من هنا هي اللي اتضافت من المكتب.")
        return fail(f"مفيش كرسي مضافة اسمها أو رقمها «{target}». "
                    "شوف الأسماء في صفحة المكتب، تبويب الفريق.")
    extra["seats"] = [s for s in extra["seats"] if s.get("id") != hit["id"]]
    extra["playbooks"].pop(hit["id"], None)
    save_extra(extra)
    drop_seat_from_state(hit["id"])
    print(f"اتشال الكرسي «{hit.get('name')}» ({hit['id']}).")
    print(f"عدد الكراسي بقى {len(SEATS) - 1}.")
    return 0


def main() -> int:
    env = dict(os.environ)
    action = clean(env.get("ACTION")).lower() or "hire"
    if action == "fire":
        return fire(env)
    return hire(env)


if __name__ == "__main__":
    raise SystemExit(main())
