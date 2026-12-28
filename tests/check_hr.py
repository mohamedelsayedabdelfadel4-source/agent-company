"""فحص نظام الموارد البشرية: تقييم ومكافأة وعقاب وإجازة."""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from company import hr_system  # noqa: E402

seats = [
    {"id": "star", "name": "نجم", "dept": "marketing", "kind": "agent"},
    {"id": "lazy", "name": "متكاسل", "dept": "marketing", "kind": "agent"},
    {"id": "new", "name": "جديد", "dept": "marketing", "kind": "agent"},
    {"id": "mohamed", "name": "محمد", "dept": "management", "kind": "human"},
]
steps = ([{"seat_id": "star", "status": "done"}] * 6
         + [{"seat_id": "lazy", "status": "failed"}] * 3)
cands = ([{"seat_id": "star", "chosen": 1, "score": 9, "status": "done"}] * 5
         + [{"seat_id": "lazy", "chosen": 0, "score": 2, "status": "done"}] * 5)
m = hr_system.score_seats(seats, steps, cands)
assert m["star"]["tier"] == "star" and m["star"]["priority"] == 3, m["star"]
assert m["lazy"]["probation"] and m["lazy"]["firing_flag"], m["lazy"]
assert m["new"]["score"] is None and m["new"]["tier"] == "no_work", m["new"]
assert not m["mohamed"]["firing_flag"]
assert hr_system.leave_due(m["star"], 0)
assert not hr_system.leave_due(m["star"], 1)
assert hr_system.on_leave({"on_leave_until": "2026-12-29"}, date(2026, 12, 29))
assert not hr_system.on_leave({"on_leave_until": "2026-12-29"}, date(2026, 12, 30))
s = hr_system.summary(m)
assert s["stars"] and s["firing_candidates"] and s["get_to_know_day"]
assert s["marriage_leave_days"] == 7

# نص ذكور ونص إناث: ٥٨ موظف = ٢٩/٢٩، والبشري بره الحساب
crew = ([{"id": f"e{i}", "kind": "agent", "hired": True} for i in range(58)]
        + [{"id": "mohamed", "kind": "human", "hired": True},
           {"id": "wabi", "kind": "human", "hired": True}])
g = hr_system.assign_genders(crew)
assert len(g) == 58 and "mohamed" not in g and "wabi" not in g
assert hr_system.gender_counts(crew) == {"male": 29, "female": 29}
assert hr_system.assign_genders(crew) == g  # مستقر، مبيتقلبش
# اللي ليه gender مسجل بيحتفظ بيه، والجديد بيملا الناحية الأصغر
crew[0]["gender"] = "female"
assert hr_system.assign_genders(crew)["e0"] == "female"
assert hr_system.gender_counts(crew) == {"male": 29, "female": 29}
assert hr_system.next_gender(crew[:57]) in ("male", "female")
odd = crew[:57]
assert abs(hr_system.gender_counts(odd)["male"]
           - hr_system.gender_counts(odd)["female"]) == 1

# إجازة الزواج: مرة لكل شريك مسجل، أسبوع من بكرة
assert hr_system.marriage_leave_due({"partner": "سارة"})
assert not hr_system.marriage_leave_due({"partner": ""})
assert not hr_system.marriage_leave_due(
    {"partner": "سارة", "marriage_leave_for": "سارة"})
assert hr_system.marriage_leave_due(
    {"partner": "منى", "marriage_leave_for": "سارة"})
assert hr_system.marriage_leave_until(date(2026, 12, 28)) == "2027-01-04"
assert hr_system.on_leave(
    {"on_leave_until": hr_system.marriage_leave_until(date(2026, 12, 28))},
    date(2027, 1, 4))
# مرتبات وخصومات وبصمة حضور
pay_seats = [
    {"id": "mgr", "name": "مدير", "dept": "x", "kind": "agent", "hired": True, "manager": True},
    {"id": "star", "name": "نجم", "dept": "x", "kind": "agent", "hired": True},
    {"id": "lazy", "name": "متكاسل", "dept": "x", "kind": "agent", "hired": True},
    {"id": "mohamed", "name": "محمد", "dept": "x", "kind": "human", "hired": True},
]
pay_metrics = {
    "mgr": {"tier": "good", "rejected": 0, "steps_failed": 0, "probation": False},
    "star": {"tier": "star", "rejected": 0, "steps_failed": 0, "probation": False},
    "lazy": {"tier": "probation", "rejected": 5, "steps_failed": 3, "probation": True},
}
att = {"2026-12-28": {"present": ["mgr", "star"], "on_leave": [], "absent": ["lazy"]}}
pay = hr_system.payroll(pay_seats, pay_metrics, att, month="2026-12")
rows = {r["seat_id"]: r for r in pay["rows"]}
assert "mohamed" not in rows
assert rows["mgr"]["base"] == 18000 and rows["mgr"]["bonus"] == 1800
assert rows["star"]["net"] == 12000
# lazy: مراقبة ١٠ + رفض ٥ + فشل ٦ + غياب ١ = ٢٢٪ من ١٠٠٠٠
assert rows["lazy"]["deductions_pct"] == 22 and rows["lazy"]["net"] == 7800, rows["lazy"]
assert pay["total_net"] == sum(r["net"] for r in pay["rows"])
rec = hr_system.attendance_record(pay_seats, {"star"}, {"lazy"}, at="t")
assert rec["present"] == ["star"] and rec["on_leave"] == ["lazy"]
assert rec["absent"] == ["mgr"]
# كل موظف فاهم النظام: الملخص وحالته في برومبت الشغل نفسه
from company import agents
captured = {}
class FakeLLM:
    def complete(self, kind, system, prompt, **kw):
        captured["system"] = system
        return {"text": "{}", "json": {"title": "t", "body": "b"}}
seat = {"id": "star", "name": "نجم", "role": "كاتب", "dept": "marketing",
        "kind": "agent", "duty": "يكتب",
        "hr_status": hr_system.seat_status_line(
            {"on_leave_until": ""}, {"score": 94, "tier": "star"},
            {"net": 12000, "deductions_pct": 0}, "حاضر")}
agents.specialist(FakeLLM(), seat, "مهمة", "طلب")
assert "نظام الشركة" in captured["system"]
assert "إجازة الزواج" in captured["system"]
assert "درجتك 94" in captured["system"] and "12000" in captured["system"]
assert len(hr_system.SYSTEM_SUMMARY) < 600  # قصير عشان التوكن
assert "للمسؤول أو المختص" in hr_system.SYSTEM_SUMMARY
assert "مزاجك" in hr_system.SYSTEM_SUMMARY

# التصعيد: كل مشكلة ترجع للمسؤول أو المختص
esc_seats = [
    {"id": "copywriter", "name": "كاتب", "dept": "marketing", "kind": "agent", "hired": True},
    {"id": "backend", "name": "باك إند", "dept": "engineering", "kind": "agent", "hired": True},
    {"id": "mgr_marketing", "name": "مدير تسويق", "dept": "marketing", "kind": "agent", "hired": True, "manager": True},
    {"id": "hr", "name": "موارد بشرية", "dept": "management", "kind": "agent", "hired": True},
    {"id": "orchestrator", "name": "مدير مشاريع", "dept": "management", "kind": "agent", "hired": True, "manager": True},
    {"id": "mohamed", "name": "محمد", "dept": "management", "kind": "human", "hired": True},
]
mgrs = {"marketing": "mgr_marketing"}
writer = esc_seats[0]
assert hr_system.classify_problem("401 api_key revoked") == "provider"
assert hr_system.classify_problem("مشكلة في المرتب والخصومات") == "hr"
assert hr_system.classify_problem("قرار محمد في الميزانية") == "owner"
assert hr_system.classify_problem("تسليم موقوف على البوابة") == "blocked"
assert hr_system.classify_problem("الكود بيقع") == "technical"
assert hr_system.escalation_target(writer, "technical", esc_seats, mgrs) == "backend"
assert hr_system.escalation_target(writer, "provider", esc_seats, mgrs) == "mgr_marketing"
assert hr_system.escalation_target(writer, "hr", esc_seats, mgrs) == "hr"
assert hr_system.escalation_target(writer, "blocked", esc_seats, mgrs) == "mgr_marketing"
assert hr_system.escalation_target(writer, "owner", esc_seats, mgrs) == "mohamed"
# محدش بيصعّد لنفسه: المدير الموقوف يروح لمدير المشاريع
assert hr_system.escalation_target(esc_seats[2], "blocked", esc_seats, mgrs) == "orchestrator"
esc = hr_system.make_escalation("esc-1", writer, "المفتاح مرفوض 401",
                                esc_seats, mgrs, at="t", task="مهمة")
assert esc["status"] == "open" and esc["escalated_to"] == "mgr_marketing"
assert hr_system.open_escalations([esc, {**esc, "status": "resolved"}]) == [esc]

# نظام المشاعر: من الأحداث الحقيقية، وبيهدى مع الأيام
happy = hr_system.mood_score(
    {"chosen": 4, "rejected": 0, "steps_failed": 0, "tier": "star"},
    {"partner": "سارة"}, {"deductions_pct": 0, "absence_days": 0})
assert happy["mood_label"] in ("سعيد", "متحمس") and happy["mood_priority"] == 1, happy
sad = hr_system.mood_score(
    {"chosen": 0, "rejected": 5, "steps_failed": 3, "tier": "probation",
     "probation": True}, {}, {"deductions_pct": 22, "absence_days": 2})
assert sad["mood_label"] == "محبط" and sad["needs_support"], sad
assert sad["mood_priority"] == -2
assert hr_system.mood_score({}, {})["mood_label"] == "عادي"
assert hr_system.decay_mood(90, 4) == 70
assert hr_system.decay_mood(10, 10) == 50
dist = hr_system.mood_distribution(
    [{"mood_label": "سعيد"}, {"mood_label": "محبط"}, {"mood_label": "سعيد"}])
assert dist["سعيد"] == 2 and dist["محبط"] == 1
line = hr_system.seat_status_line(
    {"mood": happy["mood"], "mood_label": happy["mood_label"]}, {}, {}, "")
assert "مزاجك" in line
print("check_hr: ok")
