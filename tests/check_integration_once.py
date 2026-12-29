#!/usr/bin/env python3
"""المراجعة التكاملية بتتعمل مرة واحدة في آخر اللفة، وعلى الملفات النهائية.

العيب اللي الاختبار ده بيمسكه: «المراجعة التكاملية بعد الربط» كانت بتتنادى مع
كل جولة تعديل جوه نفس اللفة — ٣ جولات = ٣ نداءات كاملة على نفس الملفات،
٦٢,٤٧١ توكن في يوم واحد (١٩٪ من توكن اليوم) وهي بتشوف نفس الحاجة.

    python3 tests/check_integration_once.py
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from company import filegate, parts  # noqa: E402
from company import pipeline as pipeline_mod  # noqa: E402

INTEGRATION = "المراجعة التكاملية بعد الربط"

GOOD = """## الخلاصة
الفكرة واضحة ومكتوبة في سطرين.

## اللي بيتنفذ
1. خطوة أولى.
2. خطوة تانية.

## اللي محتاج قرار محمد
السعر والنشر، ومحتاج موافقة صريحة.
"""


class FakeLLM:
    def __init__(self) -> None:
        self.calls = []

    def complete(self, agent_key, system, prompt, dry_fn=None, temperature=0.6,
                 max_output_tokens=None, schema=None, seat=None):
        self.calls.append(agent_key)
        text = dry_fn() if dry_fn else "{}"
        try:
            data = json.loads(text)
        except ValueError:
            data = None
        return {"text": text, "json": data, "in": 5, "out": 5, "mode": "test",
                "model": "fake"}


class Counter:
    """بيعدّ نداءات المراجعة التكاملية لوحدها."""

    def __init__(self) -> None:
        self.integration = 0
        self.other = 0

    def __call__(self, pool, label, make_fn, task_key=""):
        if INTEGRATION in str(label):
            self.integration += 1
        else:
            self.other += 1
        return make_fn(pool[0])()


def build(tmp: Path, name: str) -> dict:
    return parts.build_project(tmp, name, "طلب تجريبي", "هدف تجريبي",
                               [{"title": "تسويق", "text": GOOD, "dept": "marketing"},
                                {"title": "محتوى", "text": GOOD, "dept": "marketing"}])


def check_run_skips_integration() -> None:
    tmp = Path(tempfile.mkdtemp())
    project = build(tmp, "run-skip")
    calls = Counter()
    gate = filegate.FileGate(None, None, FakeLLM())
    result = gate.run(project, "طلب", "هدف", calls, run_id="run-skip", integrate=False)
    assert calls.integration == 0, calls.integration
    assert calls.other > 0, calls.other
    assert result["integration"]["verdict"] == "deferred", result["integration"]
    assert "آخر اللفة" in result["integration"]["notes"], result["integration"]
    print("الجولة العادية: مفيش مراجعة تكاملية جواها ✅")


def check_apply_integration_runs_once() -> None:
    tmp = Path(tempfile.mkdtemp())
    project = build(tmp, "run-final")
    calls = Counter()
    gate = filegate.FileGate(None, None, FakeLLM())
    result = gate.run(project, "طلب", "هدف", calls, run_id="run-final", integrate=False)
    before = calls.integration
    result = gate.apply_integration(result, project, "طلب", "هدف", calls, run_id="run-final")
    assert calls.integration == before + 1, (before, calls.integration)
    assert result["integration"]["verdict"] in ("pass", "revise", "block"), result["integration"]
    print("آخر اللفة: مراجعة تكاملية واحدة بس ✅")


def check_block_after_revise_changes_decision() -> None:
    """رفض التكامل بعد آخر جولة بيقلب القرار العام لـblock."""
    tmp = Path(tempfile.mkdtemp())
    project = build(tmp, "run-block")
    calls = Counter()
    gate = filegate.FileGate(None, None, FakeLLM())
    result = gate.run(project, "طلب", "هدف", calls, run_id="run-block", integrate=False)
    result["status"] = "revise"
    gate._integration = lambda *a, **k: {"verdict": "block", "score": 2,
                                         "gaps": ["الربط ناقص"], "notes": "الفهرس مش مربوط"}
    result = gate.apply_integration(result, project, "طلب", "هدف", calls, run_id="run-block")
    assert result["status"] == "block", result["status"]
    assert result["integration"]["gaps"] == ["الربط ناقص"], result["integration"]
    print("رفض التكامل بعد الجولات: القرار العام بقى block ✅")


def check_final_integration_called_after_loop() -> None:
    """pipeline بينده apply_integration مرة واحدة بعد الحلقة، وبيتخطاه لو البوابة وقعت."""
    calls = {"apply": 0}

    class StubGate:
        def apply_integration(self, gate, project, request, goal, step_fn, run_id=""):
            calls["apply"] += 1
            out = dict(gate)
            out["integration"] = {"verdict": "pass", "score": 9, "gaps": [], "notes": "تم"}
            return out

    run = object.__new__(pipeline_mod.Company)
    run.gate = StubGate()
    gate = {"status": "revise", "files": []}
    out = run._final_integration("run-x", "طلب", "هدف",
                                 {"dir": "/tmp", "parts": [], "links": [], "id": "run-x"}, gate)
    assert calls["apply"] == 1, calls
    assert out["integration"]["verdict"] == "pass", out
    assert run._final_integration("run-y", "طلب", "هدف", None, {"status": "error"})["status"] == "error"
    print("pipeline: مراجعة واحدة بعد الحلقة، وبتتخطى لو البوابة وقعت ✅")


def check_pipeline_loops_skip_integration() -> None:
    """جولات الحلقة نفسها بتتنادى بـintegrate=False — مش بالكلام، بالكود."""
    source = (BASE / "company" / "pipeline.py").read_text(encoding="utf-8")
    assert source.count("integrate=False") >= 3, source.count("integrate=False")
    assert "_final_integration(run_id, request, goal, project, gate)" in source
    print("كل نداءات الحلقة بـintegrate=False، والنهائي بعدها ✅")


def main() -> int:
    check_run_skips_integration()
    check_apply_integration_runs_once()
    check_block_after_revise_changes_decision()
    check_final_integration_called_after_loop()
    check_pipeline_loops_skip_integration()
    print("المراجعة التكاملية مرة واحدة في آخر اللفة، على الملفات النهائية.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
