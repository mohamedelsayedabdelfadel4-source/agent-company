#!/usr/bin/env python3
"""تشغيل خلص وقته: الحالة بتتقفل بحقيقتها، مش «running» للأبد.

الباج اللي الاختبار ده بيمسكه: تشغيل بيخلص الـRUN_TIMEOUT والشركة لسه شغالة،
الحالة كانت بتفضل last_run.status="running" والمهمة pending للأبد — يعني
اللوحة بتقول «شغال» ومفيش تشغيل شغال، والتسليم المرفوض ما بيتقفلش.

    python3 tests/check_timeout.py
"""
from __future__ import annotations

import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import publish  # noqa: E402


class FakeStore:
    """بديل بسيط لـStateStore: نفس data وupdate بس من غير ملف."""

    def __init__(self, data: dict) -> None:
        self.data = data

    def update(self, fn) -> dict:
        fn(self.data)
        return self.data

    def reset_statuses(self) -> None:
        for seat in self.data.get("seats", []):
            if seat.get("status") in ("working", "waiting"):
                seat["status"] = "idle"
                seat["task"] = ""


class FakeDB:
    def __init__(self, tokens: int = 98880) -> None:
        self.tokens = tokens
        self.finished: list[tuple] = []

    def tokens_today(self) -> int:
        return self.tokens

    def finish_run(self, run_id: str, status: str, tokens: int = 0, error: str = "") -> None:
        self.finished.append((run_id, status, tokens))


def state() -> dict:
    return {"company": {"usage": {"date": "2026-12-29", "runs": 25}},
            "totals": {"tokens_today": 98880, "tasks_done": 9, "tasks_blocked": 17,
                       "running": True},
            "seats": [{"id": "product", "kind": "agent", "tokens_today": 0,
                       "status": "working", "task": "تعديل ملف"}],
            "last_run": {"id": "run-old", "request": "طلب", "status": "running",
                         "at": "2026-12-29T03:07:31+00:00", "deliverable": ""}}


REVIEW = {"status": "revise", "files_total": 3, "files_pass": 0, "files_revise": 3,
          "files_block": 0, "deferred": 0,
          "integration": {"verdict": "revise", "score": 2,
                          "gaps": ["مانع — مفيش تسجيل شاشة للقالب الحقيقي"],
                          "notes": "٣ ملفات ماركداون بدون دليل"},
          "security": {"verdict": "pass"}}


def check_timeout_closes_state() -> None:
    store = FakeStore(state())
    db = FakeDB()
    record = publish.timeout_last_run(store, db, "run-20261229-030731-e4ad",
                                      "سكريبت ريلز", 900, review={})
    data = store.data
    assert record["status"] == "timeout", record
    assert data["last_run"]["status"] == "timeout", data["last_run"]
    assert data["totals"]["running"] is False, data["totals"]
    assert data["last_run"]["at"] == "2026-12-29T03:07:31+00:00", data["last_run"]
    assert db.finished and db.finished[-1][1] == "timeout", db.finished
    # الكراسي اللي كانت شغالة بترجع فاضية — مفيش «شغّال» على تشغيل ميت
    assert all(s.get("status") != "working" for s in data.get("seats", [])), data.get("seats")
    print("تشغيل خلص وقته: الحالة بقت timeout مش running ✅")


def check_rejected_gate_reaches_task() -> None:
    store = FakeStore(state())
    publish.timeout_last_run(store, FakeDB(), "run-x", "سكريبت ريلز", 900, review=REVIEW)
    record = store.data["last_run"]
    assert record["project"]["gate"] == "revise", record
    assert record["blocked_kind"] == "needs_human", record
    task = {"id": "t-010", "status": "pending", "request": "سكريبت ريلز"}
    status = publish.apply_outcome(task, record)
    assert status == "timeout", status
    assert task["status"] == "needs_human", task
    assert task["run_id"] == "run-x", task
    assert "خلص وقته" in task["blocked_reason"], task
    assert task["gate"]["status"] == "revise", task
    print("البوابة لسه رافضة: المهمة اتقفلت needs_human بسبب مكتوب ✅")


def check_no_verdict_returns_to_queue() -> None:
    store = FakeStore(state())
    publish.timeout_last_run(store, FakeDB(), "run-y", "سكريبت ريلز", 900, review={})
    record = store.data["last_run"]
    task = {"id": "t-010", "status": "pending", "request": "سكريبت ريلز"}
    publish.apply_outcome(task, record)
    assert task["status"] == "pending", task
    assert "خلص وقته" in (task.get("note") or ""), task
    print("من غير قرار بوابة: المهمة رجعت مستنية بنوتة، مش failed ✅")


def check_batch_budget_guard() -> None:
    """الدفعة ما تبدأش مهمة مش فاضل لها وقت: الجوب بيتقتل والشغل يضيع."""
    # لسه في الأول: ١٢٠٠ ثانية متاحة و٩٠٠ للمهمة + ١٢٠ كتابة → مسموح
    assert publish.can_start_task(1200, run_timeout=900), "بداية اللفة"
    # بعد مهمة كاملة: ٣٠٠ ثانية بس → ممنوع تبدأ مهمة تانية
    assert not publish.can_start_task(300, run_timeout=900), "بعد مهمة"
    # والحساب بيمشي على الساعة: ٦٠٠ ثانية عدّت من ١٨٦٠ → ١٢٦٠ فاضلة
    assert abs(publish.batch_time_left(0, now=600, budget=1860) - 1260) < 0.001, "الحساب"
    # الافتراضي أوسع من سقف الجوب (٢٢ دقيقة) بمساحة كتابة
    assert publish.JOB_BUDGET >= publish.RUN_TIMEOUT + publish.WRITE_MARGIN, publish.JOB_BUDGET
    print("وقت اللفة محسوب: مفيش مهمة بتبدأ من غير وقت يكفيها ✅")


def check_min_run_gap() -> None:
    """مهمة كل ساعتين: اللفة اللي بدري بتتخطى، واللي بعد الفاصل بتعدي."""
    from datetime import datetime, timedelta, timezone
    now = datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc)
    fresh = {"last_run": {"at": (now - timedelta(minutes=20)).isoformat()}}
    older = {"last_run": {"at": (now - timedelta(minutes=150)).isoformat()}}
    assert publish.too_soon(fresh, 110, now=now) == 20, publish.too_soon(fresh, 110, now=now)
    assert publish.too_soon(older, 110, now=now) == -1, publish.too_soon(older, 110, now=now)
    assert publish.too_soon(fresh, 0, now=now) == -1
    yday = {"last_run": {"at": (now - timedelta(days=1)).isoformat()}}
    assert publish.too_soon(yday, 110, now=now) == -1
    print("فاصل اللفات محسوب: بدري تتخطى، وبعد الفاصل تعدي ✅")


def check_force_bypasses_gap() -> None:
    """دوسة المكتب (force) بتتخطى فاصل اللفات."""
    assert publish.force_run("1") is True
    assert publish.force_run("yes") is True
    assert publish.force_run("") is False
    assert publish.force_run("0") is False
    print("force من المكتب بيتخطى الفاصل")


def check_capped_run_not_counted() -> None:
    """اللفة اللي وقفها السقف (capped) مش بتتحسب في كوتة اليوم.

    اللفة اللي البوابة منعتها (blocked) لفة حقيقية: موديلات اشتغلت وتوكن
    اتصرف، فبتتحسب — وإلا الدفعة كانت هتلف على المهام مجانًا.
    """
    assert publish.counts_as_run("done") is True
    assert publish.counts_as_run("needs_human") is True
    assert publish.counts_as_run("timeout") is True
    assert publish.counts_as_run("blocked") is True
    assert publish.counts_as_run("capped") is False
    print("اللفة الواقفة على السقف مش بتاكل من كوتة اليوم، والموقوفة على البوابة بتاكل")


def check_log_keeps_a_full_day() -> None:
    assert publish.LOG_KEEP >= 2000, publish.LOG_KEEP
    print(f"السجل بيحتفظ بـ{ publish.LOG_KEEP} خطوة — يوم شغل كامل ✅")


def main() -> int:
    check_timeout_closes_state()
    check_rejected_gate_reaches_task()
    check_no_verdict_returns_to_queue()
    check_batch_budget_guard()
    check_min_run_gap()
    check_force_bypasses_gap()
    check_capped_run_not_counted()
    check_log_keeps_a_full_day()
    print("التشغيل اللي بيخلص وقته بيتقفل بحقيقته، والمهمة بتاخد قرارها.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
