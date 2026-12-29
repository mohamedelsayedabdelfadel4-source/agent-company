#!/usr/bin/env python3
"""مسار التشغيل في main() بيتنفّذ من غير ما يقع.

الباج اللي الاختبار ده بيمسكه: فحص فاصل اللفات (MIN_RUN_GAP) كان مكتوب
قبل ما الـstore يتعرّف، فكل لفة في جيت هب وقعت في 8 ثواني بـ
UnboundLocalError — والفحوص التانية ما لمستهاش لأنه ما كانش فيه اختبار
بيمشي على main() نفسها.

    python3 tests/check_main_paths.py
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


class FakeStore:
    def __init__(self, data):
        self.data = data

    def snapshot(self):
        return self.data

    def update(self, fn):
        fn(self.data)
        return self.data

    def reset_statuses(self):
        for seat in self.data.get("seats", []):
            if seat.get("status") in ("working", "waiting"):
                seat["status"] = "idle"


class FakeConfig(publish.Config):
    def __init__(self):
        super().__init__()
        self.api_key = "test-key"


def run_main(tmp: Path, gap_minutes: int, last_run_minutes: int) -> tuple[int, str]:
    state = {"company": {"usage": {"date": publish.today(), "runs": 3}},
             "totals": {"tokens_today": 0, "tasks_done": 0, "tasks_blocked": 0,
                        "tasks_failed": 0, "running": False},
             "seats": [],
             "last_run": {"id": "run-test", "status": "done",
                          "at": (datetime.now(timezone.utc)
                                 - timedelta(minutes=last_run_minutes)).isoformat()}}
    (tmp / "state.json").write_text(json.dumps(state), encoding="utf-8")
    (tmp / "tasks.json").write_text("[]", encoding="utf-8")
    (tmp / "log.json").write_text("{}", encoding="utf-8")
    (tmp / "settings.json").write_text("{}", encoding="utf-8")
    (tmp / "outputs").mkdir(exist_ok=True)

    saved = {}
    calls = {"drain": 0, "autohire": 0, "providers": 0}

    def fake_drain(store, tasks_path):
        calls["drain"] += 1
        return {"tasks": [], "rejected": []}

    def fake_autohire(cfg, settings):
        calls["autohire"] += 1
        return {}

    def fake_providers(cfg):
        calls["providers"] += 1

    for name in ("STATE", "TASKS", "LOG", "SETTINGS", "DB_PATH", "OUTPUTS",
                 "StateStore", "Config", "MIN_RUN_GAP", "FORCE_RUN",
                 "run_autohire", "refresh_providers"):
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
        publish.MIN_RUN_GAP = gap_minutes
        publish.FORCE_RUN = False
        publish.run_autohire = fake_autohire
        publish.refresh_providers = fake_providers
        publish.proposals_mod.drain = fake_drain
        code = publish.main()
    finally:
        for name, value in saved.items():
            if name == "drain":
                publish.proposals_mod.drain = value
            else:
                setattr(publish, name, value)
    return code, calls


def check_skip_path_runs() -> None:
    """لفة بدري: تتخطى من غير ما تقع، ومن غير ما تلمس الطابور."""
    tmp = Path(tempfile.mkdtemp())
    code, calls = run_main(tmp, gap_minutes=110, last_run_minutes=20)
    assert code == 0, code
    assert calls["drain"] == 0, calls
    print("لفة بدري: اتخطت من غير كسر، والطابور ما اتلمسش ✅")


def check_normal_path_runs() -> None:
    """لفة عادية: تعدي فحص الفاصل وتكمل لاختيار المهمة."""
    tmp = Path(tempfile.mkdtemp())
    code, calls = run_main(tmp, gap_minutes=110, last_run_minutes=150)
    assert code == 0, code
    assert calls["drain"] == 1, calls
    print("لفة عادية: عدّت فحص الفاصل ووصلت للطابور ✅")


def main() -> int:
    check_skip_path_runs()
    check_normal_path_runs()
    print("مسار main() بيتنفّذ من غير UnboundLocalError.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
