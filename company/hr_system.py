"""نظام الموارد البشرية: تقييم ومكافأة وعقاب وإجازات — حتمي، من السجل بس.

مفيش أي نداء موديل هنا. الدرجة بتتحسب من الشغل الحقيقي المسجل:
تسليمات اتختارت، خطوات خلصت، خطوات فشلت، ومرشحين اترفضوا.
اللي ما اشتغلش لسه مش بيتعاقب على صفر شغل — ده ممكن يكون عيب توزيع
مش عيبه. العقاب على دليل: فشل ورفض متكرر.
"""
from __future__ import annotations

from datetime import date, timedelta

PROTECTED = {"mohamed", "instinct", "wabi"}
LEAVE_AFTER_CHOSEN = 5          # كل ٥ تسليمات مختارة = يوم إجازة
MARRIAGE_LEAVE_DAYS = 7         # إجازة زواج: أسبوع، مرة لكل زواج مسجل
GET_TO_KNOW_DAY = "الخميس"      # يوم التعارف الأسبوعي (لائحة الشركة)
GENDERS = ("male", "female")    # نص الموظفين ذكور ونصهم إناث (طلب محمد)
# مرتبات اسمية بالجنيه جوه الشركة — أرقام محاسبة داخلية، مفيش فلوس حقيقية بتتحرك
SALARY_MANAGER = 18000
SALARY_AGENT = 10000
STAR_BONUS_PCT = 20
GOOD_BONUS_PCT = 10
DEDUCTION_CAP_PCT = 50

BYLAWS_ANNOUNCEMENT = (
    "لائحة الشركة الجديدة: الأكل والشرب مسموح، الحيوانات الأليفة مسموحة، "
    f"يوم {GET_TO_KNOW_DAY} يوم تعارف، والعلاقات والجواز مسموحين — "
    "بس الشغل يخلص الأول وبعدين الحب. "
    "الشاطر بياخد أولوية ونجمة، والمتكاسل بيتحط تحت المراقبة، "
    f"وكل {LEAVE_AFTER_CHOSEN} تسليمات مختارة بيوم إجازة، "
    f"وإجازة الزواج {MARRIAGE_LEAVE_DAYS} أيام. "
    "ونص الموظفين ذكور ونصهم إناث."
)

MARRIAGE_GENDER_ANNOUNCEMENT = (
    "تحديث لائحة الشركة: اللي يتجوز ليه إجازة زواج "
    f"{MARRIAGE_LEAVE_DAYS} أيام من تسجيل الشريك، "
    "والموظفين نصهم ذكور ونصهم إناث، والتوظيف الجديد بيملا الناحية الأصغر."
)

ESCALATION_ANNOUNCEMENT = (
    "قاعدة جديدة في لائحة الشركة: أي موظف عنده عطل أو مشكلة يرجع "
    "للمسؤول أو المختص — العطل التقني للهندسة والجودة، عطل المفتاح "
    "أو المزوّد للمدير المسؤول، مشكلة المرتب أو الإجازة للموارد "
    "البشرية، المهمة الموقوفة لمدير القسم ثم مدير المشاريع، وأي قرار "
    "محمد بس اللي ياخده بيتصعّد لمحمد وممنوع التخمين. التصعيد بيتسجل "
    "وبيبان في المكتب لحد ما يتحل."
)

# كلمات تصنيف المشكلة — حتمي، من غير نداء موديل.
_PROVIDER_WORDS = ("مفتاح", "مزود", "مزوّد", "api_key", "api key", "401",
                   "402", "429", "رصيد", "سقف", "كوتة", "needs_key",
                   "provider", "rate limit", "insufficient_balance")
_HR_WORDS = ("مرتب", "خصم", "خصومات", "إجازة", "اجازة", "حضور", "بصمة",
             "غياب", "زواج", "موارد بشرية", "مزاج", "salary", "payroll",
             "leave")
_OWNER_WORDS = ("قرار محمد", "موافقة محمد", "ميزانية", "نشر", "سعر",
                "تسعير", "إعلان مدفوع", "owner decision")
_BLOCKED_WORDS = ("موقوف", "بوابة", "blocked", "gate", "revise",
                  "محتاج شغل", "deferred")


def classify_problem(message: str) -> str:
    """نوع المشكلة: provider / hr / owner / blocked / technical."""
    text = str(message or "").lower()
    if any(w in text for w in _OWNER_WORDS):
        return "owner"
    if any(w in text for w in _PROVIDER_WORDS):
        return "provider"
    if any(w in text for w in _HR_WORDS):
        return "hr"
    if any(w in text for w in _BLOCKED_WORDS):
        return "blocked"
    return "technical"


def escalation_target(seat: dict, problem_type: str, seats: list[dict],
                      manager_by_dept: dict | None = None) -> str:
    """مين المسؤول أو المختص اللي المشكلة ترجع له؟

    تقني → مختص هندسة/جودة، مفتاح/مزود → المدير المسؤول، مرتب/إجازة →
    الموارد البشرية، مهمة موقوفة → مدير القسم (ولو هو نفسه → مدير
    المشاريع)، قرار محمد → محمد. محدش بيصعّد لنفسه.
    """
    by_id = {s["id"]: s for s in seats}
    manager_by_dept = manager_by_dept or {}
    seat_id = seat.get("id", "")

    def usable(sid: str) -> bool:
        row = by_id.get(sid) or {}
        return bool(row) and sid != seat_id and row.get("hired", True)

    if problem_type == "owner":
        return "mohamed"
    if problem_type == "hr" and usable("hr"):
        return "hr"
    if problem_type == "technical":
        for sid in ("backend", "devops", "automation", "frontend",
                    "reviewer", "security"):
            if usable(sid) and by_id[sid].get("kind") == "agent":
                return sid
    # provider / blocked / hr من غير كرسي موارد: المدير المسؤول
    mgr = manager_by_dept.get(seat.get("dept", ""), "")
    if usable(mgr) and (by_id.get(mgr) or {}).get("kind") == "agent":
        return mgr
    if usable("orchestrator"):
        return "orchestrator"
    return "mohamed"


def make_escalation(esc_id: str, seat: dict, problem: str, seats: list[dict],
                    manager_by_dept: dict | None = None, at: str = "",
                    run_id: str = "", task: str = "") -> dict:
    """سجل تصعيد واحد: مين، المشكلة، راحت لمين، وحالتها."""
    ptype = classify_problem(problem)
    target = escalation_target(seat, ptype, seats, manager_by_dept)
    by_id = {s["id"]: s for s in seats}
    return {
        "id": esc_id, "at": at, "run_id": run_id, "task": task,
        "seat_id": seat.get("id", ""), "seat_name": seat.get("name", ""),
        "dept": seat.get("dept", ""), "problem": str(problem)[:300],
        "problem_type": ptype, "escalated_to": target,
        "escalated_to_name": (by_id.get(target) or {}).get("name", target),
        "status": "open",
    }


def open_escalations(escalations: list[dict]) -> list[dict]:
    return [e for e in escalations or [] if e.get("status") == "open"]


EMOTIONS_ANNOUNCEMENT = (
    "نظام المشاعر اتفعّل في الشركة: مزاج كل موظف بيتحسب من أحداثه "
    "الحقيقية — التسليم المختار والنجمة والجواز والإجازة بيرفعوه، "
    "والرفض والفشل والخصومات والغياب بينزّلوه، وبيهدى ناحية العادي "
    "مع الأيام. المزاج الحلو أولوية بسيطة ونبرة أخف، والمحبط بيتصعّد "
    "للمدير والموارد البشرية للدعم وتخفيف الحمل، مش للعقاب."
)

MOOD_LABELS = ((80, "متحمس"), (65, "سعيد"), (40, "عادي"),
               (25, "متضايق"), (0, "محبط"))


def mood_label(value: float) -> str:
    for floor, label in MOOD_LABELS:
        if value >= floor:
            return label
    return "محبط"


def decay_mood(value: float, days: int) -> float:
    """المزاج بيهدى ناحية العادي (٥٠) خمس نقط في اليوم."""
    value = float(value)
    step = 5 * max(0, int(days))
    if value > 50:
        return max(50.0, value - step)
    return min(50.0, value + step)


def mood_score(metrics: dict, seat_row: dict | None = None,
               payroll_row: dict | None = None,
               previous: float | None = None,
               days_since: int = 0) -> dict:
    """مزاج الموظف من أحداثه الحقيقية، ٠-١٠٠ والعادي ٥٠. حتمي.

    إيجابي: تسليم مختار، نجمة/كويس، شريك/زواج، إجازة.
    سلبي: رفض، فشل، مراقبة، خصومات، غياب.
    المزاج القديم بيهدى ناحية العادي مع الأيام وبيتخلط بالحالي.
    """
    m = metrics or {}
    row = seat_row or {}
    pay = payroll_row or {}
    value = 50.0
    value += min(24, int(m.get("chosen", 0)) * 8)
    if m.get("tier") == "star":
        value += 15
    elif m.get("tier") == "good":
        value += 8
    if str(row.get("partner") or "").strip():
        value += 15
    if on_leave(row):
        value += 10
    value -= min(24, int(m.get("rejected", 0)) * 6)
    value -= min(30, int(m.get("steps_failed", 0)) * 10)
    if m.get("probation"):
        value -= 20
    value -= min(15, float(pay.get("deductions_pct", 0)) * 0.5)
    value -= min(15, int(pay.get("absence_days", 0)) * 3)
    value = max(0.0, min(100.0, value))
    if previous is not None and days_since > 0:
        value = (value + decay_mood(previous, days_since)) / 2
    value = round(max(0.0, min(100.0, value)))
    # أثر محدود على التوزيع: الحلو أولوية بسيطة، والمحبط حمل أخف.
    priority = 1 if value >= 65 else -2 if value < 25 else -1 if value < 40 else 0
    return {"mood": value, "mood_label": mood_label(value),
            "mood_priority": priority, "needs_support": value < 25}


def mood_distribution(rows: list[dict]) -> dict:
    out = {label: 0 for _, label in MOOD_LABELS}
    for row in rows or []:
        label = row.get("mood_label")
        if label in out:
            out[label] += 1
    return out


def assign_genders(seats: list[dict]) -> dict[str, str]:
    """نص الموظفين ذكور ونصهم إناث، بأقرب توازن ممكن.

    الكراسي البشرية/الخارجية (محمد/إنستنكت/Wabi) بره الحساب وبتفضل
    من غير تصنيف. اللي ليه gender مسجل بيحتفظ بيه، واللي مالوش بيملا
    الناحية الأصغر بترتيب الكراسي الثابت — فالتعيين مستقر ومبيتقلبش.
    """
    employees = [s for s in seats if s.get("kind") == "agent" and s.get("hired", True)]
    counts = {g: 0 for g in GENDERS}
    out: dict[str, str] = {}
    for seat in employees:
        gender = str(seat.get("gender") or "")
        if gender in GENDERS:
            out[seat["id"]] = gender
            counts[gender] += 1
    for seat in employees:
        if seat["id"] in out:
            continue
        gender = "male" if counts["male"] <= counts["female"] else "female"
        out[seat["id"]] = gender
        counts[gender] += 1
    return out


def gender_counts(seats: list[dict]) -> dict[str, int]:
    counts = {g: 0 for g in GENDERS}
    for gender in assign_genders(seats).values():
        counts[gender] += 1
    return counts


def next_gender(seats: list[dict]) -> str:
    """الموظف الجديد يملا الناحية الأصغر."""
    counts = gender_counts(seats)
    return "male" if counts["male"] <= counts["female"] else "female"


def score_seats(seats: list[dict], steps: list[dict],
                candidates: list[dict]) -> dict[str, dict]:
    """درجة كل كرسي من تاريخه الحقيقي. بيرجع {seat_id: metrics}."""
    out: dict[str, dict] = {}
    for seat in seats:
        out[seat["id"]] = {
            "seat_id": seat["id"], "name": seat.get("name", seat["id"]),
            "dept": seat.get("dept", ""), "kind": seat.get("kind", "agent"),
            "manager": bool(seat.get("manager")),
            "steps_done": 0, "steps_failed": 0,
            "chosen": 0, "rejected": 0, "candidate_score_sum": 0,
            "score": None, "tier": "no_work", "priority": 0,
            "probation": False, "firing_flag": False,
        }
    for step in steps:
        row = out.get(step.get("seat_id") or "")
        if not row:
            continue
        if (step.get("status") or "") == "failed":
            row["steps_failed"] += 1
        elif (step.get("status") or "") == "done":
            row["steps_done"] += 1
    for cand in candidates:
        row = out.get(cand.get("seat_id") or "")
        if not row or (cand.get("status") or "done") == "skipped":
            continue
        if cand.get("chosen"):
            row["chosen"] += 1
        else:
            row["rejected"] += 1
        try:
            row["candidate_score_sum"] += int(cand.get("score") or 0)
        except (TypeError, ValueError):
            pass
    for row in out.values():
        attempts = row["chosen"] + row["rejected"]
        work = attempts + row["steps_done"] + row["steps_failed"]
        if not work:
            continue  # صفر شغل = لسه ما اتقيّمش، مش عقاب
        score = 50
        score += min(30, row["chosen"] * 10)                 # تسليم اتختار
        score += min(10, row["steps_done"])                  # خطوات خلصت
        if attempts:
            score += round(10 * row["chosen"] / attempts)    # نسبة الاختيار
        score -= row["steps_failed"] * 15                    # خطوة فشلت
        score -= min(20, row["rejected"] * 4)                # مرشح اترفض
        row["score"] = max(0, min(100, score))
        if row["score"] >= 75 and row["chosen"] >= 1:
            row["tier"] = "star"          # مكافأة: أولوية توزيع + نجمة
            row["priority"] = 3
        elif row["score"] >= 55:
            row["tier"] = "good"
            row["priority"] = 1
        elif row["score"] < 40 and attempts + row["steps_failed"] >= 3:
            row["tier"] = "probation"     # عقاب: تحت المراقبة، شغل أقل
            row["priority"] = -5
            row["probation"] = True
        else:
            row["tier"] = "watch"
        # ترشيح للفصل: دليل تقيل بس، والقرار لمحمد — مفيش فصل تلقائي.
        if (row["seat_id"] not in PROTECTED and not row["manager"]
                and row["chosen"] == 0
                and (attempts >= 5 or row["steps_failed"] >= 3)
                and row["score"] < 30):
            row["firing_flag"] = True
            row["priority"] = -10
    return out


def leave_due(metrics: dict, leaves_taken: int) -> bool:
    """استحق إجازة جديدة؟ كل LEAVE_AFTER_CHOSEN تسليمات مختارة بيوم."""
    earned = metrics.get("chosen", 0) // LEAVE_AFTER_CHOSEN
    return earned > max(0, int(leaves_taken or 0))


def on_leave(seat_row: dict, today: date | None = None) -> bool:
    until = str(seat_row.get("on_leave_until") or "")
    if not until:
        return False
    return until >= (today or date.today()).isoformat()


def leave_until(today: date | None = None) -> str:
    """يوم إجازة واحد يبدأ بكرة."""
    return ((today or date.today()) + timedelta(days=1)).isoformat()


def marriage_leave_due(seat_row: dict) -> bool:
    """زواج مسجل ولسه ما خدش إجازته؟ مرة واحدة لكل شريك مسجل."""
    partner = str(seat_row.get("partner") or "").strip()
    return bool(partner) and seat_row.get("marriage_leave_for") != partner


def marriage_leave_until(today: date | None = None) -> str:
    """إجازة الزواج تبدأ بكرة وتخلص بعد MARRIAGE_LEAVE_DAYS أيام."""
    return ((today or date.today()) + timedelta(days=MARRIAGE_LEAVE_DAYS)).isoformat()


def summary(metrics: dict[str, dict]) -> dict:
    """ملخص للوحة/التقرير اليومي: نجوم، مراقبة، مرشحين للفصل."""
    rows = [r for r in metrics.values() if r["score"] is not None
            and r["kind"] == "agent"]
    ranked = sorted(rows, key=lambda r: (-r["score"], r["name"]))

    def brief(r):
        return {"seat_id": r["seat_id"], "name": r["name"], "dept": r["dept"],
                "score": r["score"], "chosen": r["chosen"],
                "rejected": r["rejected"], "steps_failed": r["steps_failed"]}

    return {
        "stars": [brief(r) for r in ranked if r["tier"] == "star"],
        "top": [brief(r) for r in ranked[:5]],
        "bottom": [brief(r) for r in ranked[-5:]][::-1],
        "probation": [brief(r) for r in ranked if r["probation"]],
        "firing_candidates": [brief(r) for r in ranked if r["firing_flag"]],
        "no_work": sorted(r["name"] for r in metrics.values()
                          if r["tier"] == "no_work" and r["kind"] == "agent"),
        "get_to_know_day": GET_TO_KNOW_DAY,
        "leave_after_chosen": LEAVE_AFTER_CHOSEN,
        "marriage_leave_days": MARRIAGE_LEAVE_DAYS,
    }


def base_salary(seat: dict) -> int:
    return SALARY_MANAGER if seat.get("manager") else SALARY_AGENT


def deductions_pct(metrics: dict, absence_days: int = 0) -> dict:
    """خصومات الشهر: مراقبة/رفض/فشل/غياب من غير إجازة، بسقف إجمالي.

    الإجازة العادية وإجازة الزواج مدفوعة — الغياب اللي بيتحسب هنا هو
    اللي اتسجل absent في بصمة الحضور، واللي في إجازة ما بيتسجلش غايب.
    """
    parts = {
        "probation": 10 if metrics.get("probation") else 0,
        "rejected": min(10, int(metrics.get("rejected", 0))),
        "failed_steps": min(10, int(metrics.get("steps_failed", 0)) * 2),
        "absence": min(20, max(0, int(absence_days)) * 1),
    }
    parts["total"] = min(DEDUCTION_CAP_PCT, sum(parts.values()))
    return parts


def payroll(seats: list[dict], metrics: dict[str, dict],
            attendance: dict | None = None, month: str = "") -> dict:
    """كشف مرتبات الشهر: أساسي + مكافأة نجم/كويس − خصومات = صافي."""
    attendance = attendance or {}
    month = month or date.today().isoformat()[:7]
    absence: dict[str, int] = {}
    for day, record in attendance.items():
        if not str(day).startswith(month) or not isinstance(record, dict):
            continue
        for seat_id in record.get("absent") or []:
            absence[seat_id] = absence.get(seat_id, 0) + 1
    rows = []
    for seat in seats:
        if seat.get("kind") != "agent" or not seat.get("hired", True):
            continue
        m = metrics.get(seat["id"], {})
        base = base_salary(seat)
        bonus_pct = (STAR_BONUS_PCT if m.get("tier") == "star"
                     else GOOD_BONUS_PCT if m.get("tier") == "good" else 0)
        bonus = base * bonus_pct // 100
        ded = deductions_pct(m, absence.get(seat["id"], 0))
        gross = base + bonus
        deducted = gross * ded["total"] // 100
        rows.append({
            "seat_id": seat["id"], "name": seat.get("name", seat["id"]),
            "dept": seat.get("dept", ""), "gender": seat.get("gender", ""),
            "base": base, "bonus": bonus, "gross": gross,
            "deductions_pct": ded["total"], "deductions": ded,
            "deducted": deducted, "net": gross - deducted,
            "absence_days": absence.get(seat["id"], 0),
            "tier": m.get("tier", "no_work"),
        })
    return {
        "month": month, "currency": "EGP nominal — internal accounting only",
        "rows": rows,
        "total_net": sum(r["net"] for r in rows),
        "total_gross": sum(r["gross"] for r in rows),
        "total_deducted": sum(r["deducted"] for r in rows),
    }


def attendance_record(seats: list[dict], present_ids, on_leave_ids,
                      at: str = "") -> dict:
    """بصمة يوم: حاضر اللي اشتغل/اتكلف، إجازة اللي في إجازة، وغايب الباقي."""
    present, leave, absent = [], [], []
    for seat in seats:
        if seat.get("kind") != "agent" or not seat.get("hired", True):
            continue
        if seat["id"] in present_ids:
            present.append(seat["id"])
        elif seat["id"] in on_leave_ids:
            leave.append(seat["id"])
        else:
            absent.append(seat["id"])
    return {"at": at, "present": present, "on_leave": leave, "absent": absent}


# ملخص النظام اللي كل موظف لازم يبقى فاهمه — سطور قليلة بس، عشان التوكن.
SYSTEM_SUMMARY = (
    "نظام الشركة: درجتك من شغلك الحقيقي، النجم بياخد "
    "أولوية ومكافأة، والمتكاسل تحت المراقبة وخصومات. مرتبك "
    "وخصوماته وبصمة حضورك متسجلين، والغياب من غير إجازة بيخصم. "
    f"كل {LEAVE_AFTER_CHOSEN} تسليمات مختارة بيوم إجازة مدفوعة، وإجازة "
    f"الزواج {MARRIAGE_LEAVE_DAYS} أيام مدفوعة. الأكل والشرب والحيوانات "
    f"الأليفة مسموحة، ويوم {GET_TO_KNOW_DAY} تعارف، والعلاقات والجواز "
    "مسموحين، ومزاجك بيتحسب من أحداثك وبيبان في حالتك. أي عطل ارجع للمسؤول أو "
    "المختص: تقني للهندسة/الجودة، مفتاح/مزود لمديرك، مرتب/إجازة "
    "للموارد البشرية، مهمة موقوفة لمدير القسم ثم مدير المشاريع، وقرار "
    "محمد يتصعّد لمحمد وممنوع التخمين. اللي رصيده خلصان يدخل موظف "
    "مكانه والمهمة ما تستناش."
)


def seat_status_line(seat: dict, metrics: dict | None = None,
                     payroll_row: dict | None = None,
                     attendance_today: str = "") -> str:
    """حالة الموظف نفسه في سطر: درجة/مرتب/إجازة/حضور."""
    m = metrics or {}
    pay = payroll_row or {}
    bits = []
    if m.get("score") is not None:
        bits.append(f"درجتك {m['score']} ({m.get('tier', '')})")
    if pay.get("net") is not None:
        bits.append(f"صافي مرتبك الشهري الاسمي {pay['net']} جنيه "
                    f"بعد خصم {pay.get('deductions_pct', 0)}٪")
    if seat.get("on_leave_until"):
        bits.append(f"إجازتك لحد {seat['on_leave_until']}")
    if attendance_today:
        bits.append(f"حضورك النهارده: {attendance_today}")
    if seat.get("mood_label"):
        bits.append(f"مزاجك {seat['mood_label']} ({seat.get('mood', '')})"
                    " — خلي نبرة شغلك على قد مزاجك من غير ما الجودة تقل")
    return ("حالتك انت: " + "، ".join(bits) + ".") if bits else ""
