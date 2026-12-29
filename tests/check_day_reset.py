#!/usr/bin/env python3
"""عدادات اليوم: بتتصفّر لما اليوم يتغير، وما بتتصفّرش في نفس اليوم.

المرجع UTC — نفس مرجع كوتة اللفات (publish.RUNS_PER_DAY) — عشان اليوم ما
يتقفلش في مكان ويتفتحش في مكان تاني. الاختبار ده بيمسك الباج اللي وقّف
الشركة: عدّاد مليان من امبارح وشركة مش عارفة تشتغل تاني.

    python3 tests/check_day_reset.py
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
from company.db import DB  # noqa: E402
from company.state import StateStore  # noqa: E402

CAP = 30000


def make_store(tmp: Path, usage_date: str) -> StateStore:
    state = {
        "company": {"usage": {"date": usage_date, "runs": 12}},
        "totals": {"tokens_today": 323648, "tasks_done": 9, "tasks_blocked": 5,
                   "running": False},
        "seats": [
            {"id": "product", "kind": "agent", "tokens_today": 37189},
            {"id": "reviewer", "kind": "agent", "tokens_today": 31493},
            {"id": "mohamed", "kind": "human", "tokens_today": 1350},
        ],
    }
    path = tmp / "state.json"
    path.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    return StateStore(path)


def check_new_day_resets() -> None:
    tmp = Path(tempfile.mkdtemp())
    store = make_store(tmp, "2026-12-28")
    usage = publish.start_new_day(store, "2026-12-29")
    data = store.snapshot()
    assert usage == {"date": "2026-12-29", "runs": 0}, usage
    assert data["company"]["usage"]["date"] == "2026-12-29", data["company"]["usage"]
    assert data["totals"]["tokens_today"] == 0, data["totals"]
    agents = {s["id"]: s["tokens_today"] for s in data["seats"] if s["kind"] == "agent"}
    assert all(v == 0 for v in agents.values()), agents
    # عدادات مش يومية ما بتتمسحش
    assert data["totals"]["tasks_done"] == 9, data["totals"]
    assert data["totals"]["tasks_blocked"] == 5, data["totals"]
    # الكرسي البشري ما بيتلمسش
    human = next(s for s in data["seats"] if s["kind"] == "human")
    assert human["tokens_today"] == 1350, human
    print("يوم جديد: العدادات اتصفّرت، والطابور والإنسان ما اتلمسوش ✅")


def check_same_day_keeps() -> None:
    tmp = Path(tempfile.mkdtemp())
    store = make_store(tmp, "2026-12-29")
    store.update(lambda st: st["totals"].__setitem__("tokens_today", 4321))
    store.update(lambda st: st["seats"][0].__setitem__("tokens_today", 777))
    usage = publish.start_new_day(store, "2026-12-29")
    data = store.snapshot()
    assert usage["runs"] == 12, usage
    assert data["totals"]["tokens_today"] == 4321, data["totals"]
    assert data["seats"][0]["tokens_today"] == 777, data["seats"][0]
    print("نفس اليوم: مفيش تصفير ✅")


def check_db_counts_from_utc_midnight() -> None:
    tmp = Path(tempfile.mkdtemp())
    db = DB(tmp / "company.db")
    now = datetime.now(timezone.utc)
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    rows = [
        ("s1", (midnight - timedelta(minutes=5)).isoformat(), 5000),   # امبارح
        ("s1", (midnight + timedelta(minutes=30)).isoformat(), 1200),  # النهاردة
        ("s2", (midnight + timedelta(hours=1)).isoformat(), 800),      # النهاردة
    ]
    for i, (seat, at, tokens) in enumerate(rows):
        db.add_step(f"step-{i}", "run-test", seat, seat, "دور", "مهمة")
        db.finish_step(f"step-{i}", "نص", tokens, 0, "live")
        db._exec("UPDATE steps SET started_at=? WHERE id=?", (at, f"step-{i}"))
    total = db.tokens_today()
    assert total == 2000, f"tokens_today={total} (المفروض 2000: 1200+800 من نص ليل UTC)"
    assert db.tokens_today("s1") == 1200, db.tokens_today("s1")
    per_seat = db.tokens_by_seat_today()
    assert per_seat.get("s1") == 1200 and per_seat.get("s2") == 800, per_seat
    print("قاعدة البيانات: العدّاد من نص ليل UTC، وامبارح مش محسوب ✅")


def check_run_allowed_after_reset() -> None:
    """بعد التصفير، الكرسي اللي كان فوق السقف بقى تحته — يعني التشغيل مسموح."""
    tmp = Path(tempfile.mkdtemp())
    store = make_store(tmp, "2026-12-28")
    before = store.snapshot()["seats"][0]["tokens_today"]
    assert before >= CAP, before
    publish.start_new_day(store, "2026-12-29")
    after = store.snapshot()["seats"][0]["tokens_today"]
    assert after < CAP, after
    print(f"الكرسي اللي كان {before} بقى {after} — التشغيل مسموح ✅")


def check_step_tokens_move_today() -> None:
    """كل خطوة بتزيد «توكن النهاردة» فورًا، مش بعد لفة كاملة."""
    tmp = Path(tempfile.mkdtemp())
    store = make_store(tmp, "2026-12-29")
    store.update(lambda st: st["totals"].__setitem__("tokens_today", 1000))
    store.update(lambda st: st["seats"][0].__setitem__("tokens_today", 500))
    store.add_tokens("product", 200)
    data = store.snapshot()
    assert data["totals"]["tokens_today"] == 1200, data["totals"]
    assert data["seats"][0]["tokens_today"] == 700, data["seats"][0]
    assert data["seats"][0]["tokens"] == 200, data["seats"][0]
    print("توكن النهاردة بيتحرك مع كل خطوة ✅")


def main() -> int:
    check_new_day_resets()
    check_same_day_keeps()
    check_db_counts_from_utc_midnight()
    check_run_allowed_after_reset()
    check_step_tokens_move_today()
    print("عدادات اليوم تمام: بتتصفّر مع اليوم، وبتفضل في نفس اليوم.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
