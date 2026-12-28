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
print("check_hr: ok")
