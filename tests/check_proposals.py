#!/usr/bin/env python3
"""فحص المقترحات المعتمدة: المعتمد يتحول مهمة، والمرفوض يتقفل، ومفيش تكرار.

    python3 tests/check_proposals.py
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from company import proposals  # noqa: E402
from company.state import StateStore  # noqa: E402


def proposal(pid, decision=None, dept=None, **extra):
    item = {"id": pid, "title": f"اقتراح {pid}", "why": "مكتبة مجانية للبحث",
            "body": "التحقق: جرّبها في بيئة معزولة", "status": "معتمد للمراجعة",
            "by": "المحدّث", "created_at": "2026-12-28T10:00:00+00:00"}
    if decision:
        item.update({"owner_decision": decision, "decided_at": "2026-12-28T17:00:00+00:00",
                     "decided_by": "محمد"})
    if dept:
        item["dept"] = dept
    item.update(extra)
    return item


def build(tmp: Path, items: list[dict], tasks: list[dict]):
    tmp.mkdir(parents=True, exist_ok=True)
    state = {"company": {"name": "شركة", "updated_at": ""}, "seats": [], "departments": [],
             "totals": {}, "proposals": items, "handoffs": [], "reviews": []}
    (tmp / "state.json").write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    (tmp / "tasks.json").write_text(json.dumps(tasks, ensure_ascii=False), encoding="utf-8")
    store = StateStore(tmp / "state.json", "dry", "m")
    return store


def main() -> int:
    problems: list[str] = []
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        tasks_path = tmp / "tasks.json"
        store = build(tmp, [
            proposal("prop-ok", "approved"),
            proposal("prop-no", "rejected"),
            proposal("prop-old", "approved", outcome="task", executed=True, task_id="t-001"),
            proposal("prop-wait"),
        ], [{"id": "t-001", "request": "قديمة", "status": "done"}])

        out = proposals.drain(store, tasks_path)
        tasks = json.loads(tasks_path.read_text(encoding="utf-8"))
        made = [t for t in tasks if t.get("proposal_id") == "prop-ok"]
        if len(tasks) != 2 or not made:
            problems.append(f"المعتمد ما اتحولش لمهمة (المهام: {[t.get('id') for t in tasks]})")
        else:
            task = made[0]
            if task.get("id") != "t-002":
                problems.append(f"معرّف المهمة غلط: {task.get('id')}")
            if task.get("status") != "pending" or not task.get("dept") or not task.get("seat"):
                problems.append(f"المهمة ناقصة بيانات: {task}")
            if "اقتراح prop-ok" not in task.get("request", ""):
                problems.append("طلب المهمة مش مبني على المقترح")
        if any(t.get("proposal_id") == "prop-no" for t in tasks):
            problems.append("المرفوض اتحول لمهمة")
        if any(t.get("proposal_id") == "prop-wait" for t in tasks):
            problems.append("اللي لسه ما اتقررش اتحول لمهمة")
        if len([t for t in tasks if t.get("proposal_id") == "prop-old"]) != 0:
            problems.append("مقترح اتنفذ قبل كده اتعمل تاني")

        state = json.loads((tmp / "state.json").read_text(encoding="utf-8"))
        by_id = {p["id"]: p for p in state["proposals"]}
        if by_id["prop-ok"].get("outcome") != "task" or not by_id["prop-ok"].get("executed"):
            problems.append("المعتمد مش متعلّم إنه اتنفذ")
        if by_id["prop-ok"].get("task_id") != "t-002":
            problems.append("المهمة مش مربوطة بالمقترح")
        if by_id["prop-no"].get("outcome") != "rejected":
            problems.append("المرفوض مش متسجل إنه مقفول")
        if by_id["prop-wait"].get("outcome"):
            problems.append("اللي لسه ما اتقررش اتعلّم بحاجة")

        # التشغيل التاني: مفيش أي مهمة جديدة، ومفيش تكرار
        again = proposals.drain(store, tasks_path)
        tasks2 = json.loads(tasks_path.read_text(encoding="utf-8"))
        if again["queued"] or len(tasks2) != len(tasks):
            problems.append("التشغيل التاني كرر الشغل")

        # الحد: ٤ معتمدين، الحد ٣ → ٣ مهام بس والباقي يستنى التشغيل اللي بعده
        store2 = build(tmp / "b", [proposal(f"prop-{i}", "approved") for i in range(4)], [])
        first = proposals.drain(store2, tmp / "b" / "tasks.json", limit=3)
        if len(first["queued"]) != 3:
            problems.append(f"الحد مش شغال: {len(first['queued'])} مهام")
        second = proposals.drain(store2, tmp / "b" / "tasks.json", limit=3)
        if len(second["queued"]) != 1:
            problems.append("الباقي ما اتنفذش في التشغيل اللي بعده")

    if problems:
        print("فشل:")
        for item in problems:
            print(" -", item)
        return 1
    print("المقترحات تمام: المعتمد بيتحول مهمة بالقسم والكرسي، والمرفوض بيتقفل، ومفيش تكرار.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
