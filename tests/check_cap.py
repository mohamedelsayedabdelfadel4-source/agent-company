#!/usr/bin/env python3
"""سقف التوكن ما يقفلش مهمة، والدفعة بتقف عنده من أول مرة.

العيب اللي الاختبار ده بيمسكه: المهمة اللي البوابة أجّلت مراجعتها لأن كراسي
الجودة على سقف التوكن كانت بتتقفل `blocked` وهي ما اتلمستش — والوقفة على
سقف الشركة كانت كمان بتزيد عدّاد «مهام متوقفة»، فالمكتب يقول ٢٦ مهمة
متوقفة والطابور مفيهوش غير ٥.

    python3 tests/check_cap.py
"""
from __future__ import annotations

import json
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import publish  # noqa: E402
from company import pipeline as pipeline_mod  # noqa: E402

CAP_MSG = "سقف الموظف اليومي (30000 توكن) خلص للكرسي reviewer."
DEFER_MSG = "مراجعة الجودة مؤجلة (كراسي الجودة على السقف)"


class FakeStore:
    def __init__(self, data):
        self.data = data

    def snapshot(self):
        return self.data

    def update(self, fn):
        fn(self.data)
        return self.data

    def load(self):
        return self.data

    def reset_statuses(self):
        for seat in self.data.get("seats", []):
            if seat.get("status") in ("working", "waiting"):
                seat["status"] = "idle"


class FakeDB:
    def __init__(self):
        self.finished = []

    def finish_run(self, *args):
        self.finished.append(args)


def check_deferred_is_capped() -> None:
    """«مؤجل» من البوابة = وقفة سقف، مش رفض محتوى."""
    outcome, fields = publish.task_outcome(
        {"id": "run-1", "project": {"gate": "deferred"}, "blocked_reason": DEFER_MSG})
    assert outcome == "capped", outcome
    assert "مؤجلة" in fields["capped_reason"], fields
    print("بوابة «مؤجل»: بقت capped مش blocked ✅")


def check_deferred_returns_task() -> None:
    """المهمة المؤجلة على السقف ترجع الطابور من غير ما تحرق محاولة."""
    task = {"id": "t-1", "status": "blocked", "retries": 1}
    publish.apply_outcome(task, {"id": "run-1", "status": "done",
                                 "project": {"gate": "deferred"},
                                 "blocked_reason": DEFER_MSG})
    assert task["status"] == "pending", task
    assert int(task.get("retries") or 0) == 1, task
    assert "مؤجلة" in task["note"], task
    print("مهمة مؤجلة على السقف: رجعت الطابور بمحاولاتها زي ما هي ✅")


def check_run_capped_returns_task() -> None:
    """وقفة السقف على مستوى الشركة كمان ترجّع المهمة الطابور."""
    task = {"id": "t-2", "status": "blocked"}
    publish.apply_outcome(task, {"id": "run-2", "status": "capped", "error": CAP_MSG})
    assert task["status"] == "pending", task
    assert "سقف" in task["note"], task
    print("وقفة سقف الشركة: المهمة رجعت الطابور ✅")


def check_gate_block_still_blocks() -> None:
    """الرفض الحقيقي للمحتوى لسه بيقفل المهمة blocked — ما اتغيرش."""
    task = {"id": "t-3", "status": "pending"}
    publish.apply_outcome(task, {"id": "run-3", "status": "blocked",
                                 "project": {"gate": "block"},
                                 "blocked_reason": "مفتاح مكشوف"})
    assert task["status"] == "blocked", task
    print("رفض المحتوى: لسه بيتقفل blocked ✅")


def check_counts_as_run() -> None:
    """الوقفة على السقف مش لفة؛ اللفة اللي البوابة منعتها لفة حقيقية."""
    assert publish.counts_as_run("capped") is False
    assert publish.counts_as_run("blocked") is True
    assert publish.counts_as_run("done") is True
    print("عدّاد الكوتة: capped مش لفة، blocked لفة ✅")


def check_pipeline_counter() -> None:
    """وقفة السقف بتتحسب «لفة واقفة»، ومش بتزوّد «مهام متوقفة»."""
    state = {"company": {}, "totals": {"tasks_blocked": 5}}
    run = object.__new__(pipeline_mod.Company)
    run.store = FakeStore(state)
    run.db = FakeDB()
    run._escalate = lambda *a, **k: {}
    run._blocked("run-x", "طلب", CAP_MSG)
    assert state["totals"]["tasks_blocked"] == 5, state["totals"]
    assert state["totals"]["runs_capped"] == 1, state["totals"]
    assert state["last_run"]["status"] == "capped", state["last_run"]
    assert run.db.finished and run.db.finished[0][1] == "capped", run.db.finished
    print("وقفة السقف: runs_capped +1 و tasks_blocked ما اتغيرش ✅")


class FakeConfig(publish.Config):
    def __init__(self):
        super().__init__()
        self.api_key = "test-key"


def check_batch_stops_on_cap() -> None:
    """الدفعة تقف عند أول مهمة متوقفة على السقف، وكل المهام تفضل في الطابور."""
    tmp = Path(tempfile.mkdtemp())
    state = {"company": {"usage": {"date": publish.today(), "runs": 3}},
             "totals": {"tokens_today": 0, "tasks_done": 0, "tasks_blocked": 0,
                        "tasks_failed": 0, "running": False},
             "seats": [],
             "last_run": {"id": "run-test", "status": "done",
                          "at": (datetime.now(timezone.utc)
                                 - timedelta(hours=3)).isoformat()}}
    tasks = [{"id": f"t-{i}", "status": "pending", "request": f"طلب {i}"} for i in range(1, 4)]
    (tmp / "state.json").write_text(json.dumps(state), encoding="utf-8")
    (tmp / "tasks.json").write_text(json.dumps(tasks, ensure_ascii=False), encoding="utf-8")
    (tmp / "log.json").write_text("{}", encoding="utf-8")
    (tmp / "settings.json").write_text("{}", encoding="utf-8")
    (tmp / "outputs").mkdir(exist_ok=True)

    calls = {"run_one": 0, "pages": 0}

    def fake_run_one(cfg, store, db, request, candidates=None):
        calls["run_one"] += 1
        return {"id": "run-capped", "request": request, "status": "capped",
                "error": CAP_MSG, "deliverable": ""}

    saved = {}
    for name in ("STATE", "TASKS", "LOG", "SETTINGS", "DB_PATH", "OUTPUTS",
                 "StateStore", "Config", "MIN_RUN_GAP", "FORCE_RUN", "run_one",
                 "run_autohire", "refresh_providers", "write_page_files"):
        saved[name] = getattr(publish, name)
    saved["drain"] = publish.proposals_mod.drain
    try:
        publish.STATE = tmp / "state.json"
        publish.TASKS = tmp / "tasks.json"
        publish.LOG = tmp / "log.json"
        publish.SETTINGS = tmp / "settings.json"
        publish.DB_PATH = tmp / "company.db"
        publish.OUTPUTS = tmp / "outputs"
        publish.StateStore = lambda *a, **k: FakeStore(state)
        publish.Config = FakeConfig
        publish.MIN_RUN_GAP = 0
        publish.FORCE_RUN = True
        publish.run_one = fake_run_one
        publish.run_autohire = lambda cfg, settings: {}
        publish.refresh_providers = lambda cfg: None
        publish.write_page_files = lambda *a, **k: calls.__setitem__("pages", calls["pages"] + 1)
        publish.proposals_mod.drain = lambda store, path: {"tasks": [], "rejected": []}
        code = publish.main()
    finally:
        for name, value in saved.items():
            if name == "drain":
                publish.proposals_mod.drain = value
            else:
                setattr(publish, name, value)

    assert code == 0, code
    assert calls["run_one"] == 1, calls
    after = json.loads((tmp / "tasks.json").read_text(encoding="utf-8"))
    assert [t["status"] for t in after] == ["pending"] * 3, after
    assert int(state["company"]["usage"]["runs"]) == 3, state["company"]["usage"]
    print("الدفعة: وقفت عند أول مهمة سقف، و٣ مهام فضلت في الطابور، والكوتة ما اتحرقتش ✅")


def main() -> int:
    check_deferred_is_capped()
    check_deferred_returns_task()
    check_run_capped_returns_task()
    check_gate_block_still_blocks()
    check_counts_as_run()
    check_pipeline_counter()
    check_batch_stops_on_cap()
    print("سقف التوكن ما يقفلش مهمة، والدفعة بتقف عنده.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
