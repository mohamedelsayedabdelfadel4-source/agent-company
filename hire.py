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
    SOURCE      مين اللي وظّف: office (المكتب) أو recruit (قاعدة المواهب)
    SEAT_ID     رقم الكرسي لو معروف (زي seo) بدل ما يتولّد من الاسم العربي
    PLACED_BY   سطر الدليل اللي بيقول ليه الكرسي في القسم ده
    PLAYBOOK_JSON  دفتر الكرسي الجاهز من الكتالوج (اختياري، JSON)
    PROVIDER    مزود الموديل اللي الكرسي بيشتغل عليه (اختياري: gemini، openai، anthropic،
                deepseek، xai، qwen، meta، manus، openrouter، groq). فاضي = جيميناي.
    MODEL       موديل المزود (اختياري؛ فاضي = الموديل الافتراضي بتاع المزود)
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
from company.llm import PROVIDERS  # noqa: E402
from company.seats import DEPT_BY_ID, SEAT_BY_ID, SEATS  # noqa: E402
from company.talent import place as talent_place  # noqa: E402

STATE = BASE / "state.json"

MAX_NAME = 60
MAX_ROLE = 90
MAX_DUTY = 800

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


def custom_playbook(env: dict) -> dict:
    """دفتر الكرسي الجاي من الكتالوج (recruit.py) — دفتره هو، مش دفتر عام."""
    raw = env.get("PLAYBOOK_JSON") or ""
    if not raw.strip():
        return {}
    try:
        data = json.loads(raw)
    except ValueError:
        print("تنبيه: PLAYBOOK_JSON مش JSON صالح — الكرسي هياخد الدفتر الافتراضي.")
        return {}
    if not isinstance(data, dict):
        return {}
    keep = ("identity", "mission", "process", "rules", "deliverables",
            "examples", "style", "metrics", "never", "agency")
    clean_data = {k: data[k] for k in keep if data.get(k)}
    return clean_data if any(k in clean_data for k in ("process", "deliverables", "rules")) else {}


# ------------------------------------------------------------------ الحالة

def read_state() -> dict:
    try:
        data = json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def write_state(data: dict) -> None:
    tmp = STATE.with_suffix(f".json.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(STATE)


def add_seat_to_state(seat: dict) -> None:
    """المكتب بيقرا state.json، فبنحط الكرسي فيه على طول بدل ما نستنى تشغيل جديد."""
    data = read_state()
    if not data:
        return
    seats = data.setdefault("seats", [])
    if not any(item.get("id") == seat["id"] for item in seats):
        row = {
            "id": seat["id"], "name": seat["name"], "role": seat["role"],
            "dept": seat["dept"], "kind": "agent", "duty": seat["duty"],
            "manager": False, "hired": True, "status": "idle", "task": "",
            "tokens": 0, "last_summary": "", "updated_at": now_iso(),
        }
        # الكرسي المربوط بمزود لازم يفضل مربوط بيه في الحالة اللي الصفحة بتقراها
        if seat.get("provider"):
            row["provider"] = seat["provider"]
            row["model"] = seat.get("model", "")
        seats.append(row)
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

def _extra_corrupt() -> bool:
    path = BASE / "company" / "seats_extra.json"
    if not path.exists():
        return False
    try:
        return not isinstance(json.loads(path.read_text(encoding="utf-8")), dict)
    except (OSError, ValueError):
        return True


def hire(env: dict) -> int:
    if _extra_corrupt():
        return fail("company/seats_extra.json بايظ — مش هوظّف فوقه وأمسح الكراسي الإضافية.")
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

    # مزود الموديل: لو اتحدد لازم يكون في السجل، وله API عام، وموديله من لستته.
    provider = clean(env.get("PROVIDER") or from_issue.get("provider")).lower()
    model = clean(env.get("MODEL") or from_issue.get("model"))
    if provider:
        spec = PROVIDERS.get(provider)
        if not spec:
            return fail("مزود مش معروف: «" + provider + "». المتاح: "
                        + "، ".join(sorted(PROVIDERS)) + ".")
        if not spec.get("works"):
            return fail("«" + str(spec.get("name_ar") or provider)
                        + "» مالوش API عام، فمينفعش يبقى موظف حقيقي. اختار مزود تاني.")
        allowed = list(spec.get("models") or [])
        if model and allowed and model not in allowed:
            return fail("الموديل «" + model + "» مش في لستة " + str(spec.get("name_ar") or provider)
                        + ": " + "، ".join(allowed) + ".")
        model = model or str(spec.get("default_model") or "")

    for seat in SEATS:
        if clean(seat.get("name")) == name:
            print(f"الكرسي «{name}» موجود في الشركة بالفعل ({seat['id']}) — مفيش حاجة اتعملت.")
            return 0

    # المكان: القسم اللي محمد كتبه لو كتبه، وإلا قاعدة المواهب بتقول هو يبدع فين
    placement = talent_place(name=name, role=role, duty=duty, dept_raw=dept_raw)
    dept = placement["dept"]
    source = clean(env.get("SOURCE")) or "office"
    placed_by = clean(env.get("PLACED_BY")) or placement["reason"]
    wanted_id = clean(env.get("SEAT_ID")).lower()
    extra = load_extra()
    from company.hr_system import next_gender
    seat_gender = next_gender(SEATS)
    seat = {
        "id": (wanted_id if re.fullmatch(r"[a-z0-9][a-z0-9-]{1,23}", wanted_id or "")
               and wanted_id not in SEAT_BY_ID else make_id(name, set(SEAT_BY_ID))),
        "name": name,
        "role": role,
        "dept": dept,
        "kind": "agent",
        "hired": True,
        "gender": seat_gender,
        "duty": duty,
        "added_at": now_iso(),
        "source": source,
        "placed_by": placed_by,
    }
    if provider:
        seat["provider"] = provider
        if model:
            seat["model"] = model
    if reports_to in SEAT_BY_ID:
        seat["reports_to"] = reports_to
    elif reports_to:
        print(f"تنبيه: «{reports_to}» مش رقم كرسي معروف، فالكرسي هيبقى تحت مدير قسمه.")

    extra["seats"].append(seat)
    extra["playbooks"][seat["id"]] = custom_playbook(env) or build_playbook(seat)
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
    if seat.get("provider"):
        print(f"  الموديل: {seat['provider']} / {seat.get('model') or 'الافتراضي'}"
              + (" (محتاج مفتاح في الأسرار قبل ما يشتغل)" if not os.environ.get(
                  (PROVIDERS.get(seat['provider']) or {}).get('key_env', ''), '') else ""))
    print(f"  ليه القسم ده: {placed_by}")
    if seat.get("reports_to"):
        print(f"  تحت: {seat['reports_to']}")
    print(f"عدد الكراسي بقى {len(SEATS) + 1}.")
    print("صفحة المكتب هتعرض المكتب الجديد بعد ما الكوميت يوصل Pages (دقيقة تقريبًا).")
    return 0


# ------------------------------------------------------------------ الشيل

def fire(env: dict) -> int:
    if _extra_corrupt():
        return fail("company/seats_extra.json بايظ — مش هشيل كرسي فوقه وأمسح الباقي.")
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
