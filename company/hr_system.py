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
GET_TO_KNOW_DAY = "الخميس"      # يوم التعارف الأسبوعي (لائحة الشركة)

BYLAWS_ANNOUNCEMENT = (
    "لائحة الشركة الجديدة: الأكل والشرب مسموح، الحيوانات الأليفة مسموحة، "
    f"يوم {GET_TO_KNOW_DAY} يوم تعارف، والعلاقات والجواز مسموحين — "
    "بس الشغل يخلص الأول وبعدين الحب. "
    "الشاطر بياخد أولوية ونجمة، والمتكاسل بيتحط تحت المراقبة، "
    f"وكل {LEAVE_AFTER_CHOSEN} تسليمات مختارة بيوم إجازة."
)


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
    }
