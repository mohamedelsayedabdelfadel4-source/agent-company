#!/usr/bin/env python3
"""مراجعة الملفات بتيجي بالتوازي، وكل مراجعة على كرسيين مختلفين.

الباج اللي الاختبار ده بيمسكه: مراجعة الـ٣ ملفات كانت بالتتابع (٣ × ~٣
دقايق = ٩ دقايق في الجولة)، فالمهمة ما كانتش بتوصل لآخرها في وقت اللفة.

    python3 tests/check_gate_parallel.py
"""
from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from company.filegate import FileGate  # noqa: E402

SLEEP = 1.0


class FakeLLM:
    def complete(self, *args, **kwargs):
        return {"text": "{}", "data": {}, "usage": {}}


def make_project(tmp: Path, count: int = 3) -> dict:
    parts = []
    for i in range(count):
        folder = tmp / ("0%d-part" % (i + 1))
        folder.mkdir()
        file_path = folder / "01-المحتوى.md"
        file_path.write_text("نص الملف\n" * 5, encoding="utf-8")
        parts.append({"id": "0%d-part" % (i + 1), "title": "جزء %d" % (i + 1),
                      "dept": "media",
                      "files": [{"path": "0%d-part/01-المحتوى.md" % (i + 1),
                                 "abs": str(file_path), "name": "01-المحتوى.md",
                                 "lines": 5}]})
    return {"parts": parts}


def main() -> int:
    tmp = Path(tempfile.mkdtemp())
    gate = FileGate(None, None, FakeLLM())
    pools: list[tuple] = []

    def step_fn(pool, label, make_fn, task_key=""):
        pools.append(tuple(pool))
        time.sleep(SLEEP)
        return {"data": {"files": [{"name": "01-المحتوى.md",
                                    "reality": {}, "evidence": {}}]}}

    started = time.monotonic()
    out = gate._file_reviews(make_project(tmp), "طلب", step_fn, "run-test", [])
    elapsed = time.monotonic() - started

    assert len(pools) == 3, pools
    assert elapsed < SLEEP * 2, "المراجعات مش متوازية: %.1fs لـ3 مراجعات" % elapsed
    assert len(set(pools)) == len(pools), "كرسي واحد اتحجز مرتين: %s" % (pools,)
    assert all(len(set(pool)) == 2 for pool in pools), pools
    assert len(out) == 3, out
    print("٣ مراجعات في %.1fs بدل %.0fs، وكل واحدة على كرسيين مختلفين ✅" % (elapsed, SLEEP * 3))
    print("مراجعة الملفات متوازية، ومفيش كرسي بيتحجز مرتين.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
