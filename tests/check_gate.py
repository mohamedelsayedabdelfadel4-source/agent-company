#!/usr/bin/env python3
"""فحص بوابة الملفات: قرار لكل ملف، أمن على كل ملف، ومراجعة تكاملية بعد الربط.

    python3 tests/check_gate.py
"""
import contextlib
import io
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from company import agents, filegate, parts, security  # noqa: E402
from company.seats import SEAT_BY_ID  # noqa: E402

GOOD = """## الخلاصة
الفكرة واضحة ومكتوبة في سطرين.

## اللي بيتنفذ
1. خطوة أولى.
2. خطوة تانية.
3. خطوة تالتة.

## اللي محتاج قرار محمد
السعر والنشر، ومحتاج موافقة صريحة قبل أي حاجة.
"""

NUMBERED = """## السعر
السعر ٣٢٠ جنيه للباقة الأساسية.

## التسليم
بعد الطلب، التسليم في نفس اليوم.
"""

BAD = """## إعدادات
API_KEY = "%s"
"""


class FakeLLM:
    """بديل الموديل في الاختبار: بيستخدم نفس دوال وضع التجربة، ومفيش شبكة."""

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


def build(tmp: Path, name: str, parts_spec: list[dict]) -> dict:
    return parts.build_project(tmp, name, "طلب تجريبي", "هدف تجريبي", parts_spec)


def step_ok(pool, label, make_fn, task_key=""):
    return make_fn(pool[0])()


def check_every_file_has_a_verdict() -> None:
    tmp = Path(tempfile.mkdtemp())
    project = build(tmp, "run-good", [{"title": "تسويق", "text": GOOD, "dept": "marketing"},
                                      {"title": "محتوى", "text": GOOD, "dept": "marketing"}])
    llm = FakeLLM()
    gate = filegate.FileGate(None, None, llm)
    result = gate.run(project, "طلب تجريبي", "هدف تجريبي", step_ok, run_id="run-good")

    paths = {row["path"] for row in result["files"]}
    assert paths == {f["path"] for part in project["parts"] for f in part["files"]}, paths
    assert result["files_total"] == len(paths) == 6, result["files_total"]
    for row in result["files"]:
        assert row["verdict"] in ("pass", "revise", "block"), row
        assert row["lenses"], row
        assert row["lenses"]["reality"]["verdict"] in ("pass", "revise"), row
        assert row["lenses"]["evidence"]["verdict"] in ("pass", "revise"), row
    assert result["status"] == "pass", (result["status"], result["structure"])
    assert result["security"]["verdict"] == "pass"
    assert result["integration"]["verdict"] == "pass", result["integration"]
    # نداء واحد لكل جزء + نداء تكاملي، مش نداء للبرنامج كله ولا للملفات كلها
    assert len(llm.calls) == 3, llm.calls
    root = Path(project["dir"])
    assert (root / "REVIEW.md").exists() and (root / "SECURITY.md").exists()
    review = (root / "REVIEW.md").read_text(encoding="utf-8")
    assert "Reality Checker" in review and "Evidence Collector" in review, review[:300]
    assert "المراجعة التكاملية بعد الربط" in review, review[:600]
    assert "| الملف |" in review, review[:400]


def check_secret_blocks_the_file() -> None:
    tmp = Path(tempfile.mkdtemp())
    fake = "AIza" + "Z" * 35
    project = build(tmp, "run-bad", [{"title": "كود", "text": BAD % fake, "dept": "engineering"}])
    gate = filegate.FileGate(None, None, FakeLLM())
    result = gate.run(project, "طلب", "هدف", step_ok, run_id="run-bad")
    assert result["status"] == "block", result["status"]
    rows = [row for row in result["files"] if row["name"].endswith(".md")]
    assert rows and rows[0]["verdict"] == "block", rows
    assert result["security"]["counts"]["block"] >= 1, result["security"]["counts"]
    assert result["security"]["decision"]["verdict"] == "block"
    security_md = (Path(project["dir"]) / "SECURITY.md").read_text(encoding="utf-8")
    assert fake not in security_md, "السر اتطبع في التقرير!"
    assert "AIza" in security_md, security_md[:300]
    # الملف الموقوف ما بيتبعتش للمراجعة (توفير توكن)، وقراره موقوف مش مؤجل
    assert not rows[0]["lenses"], rows[0]


def check_numbers_gate_rewrites_the_file() -> None:
    tmp = Path(tempfile.mkdtemp())
    project = build(tmp, "run-num", [{"title": "عرض", "text": NUMBERED, "dept": "sales"}])
    gate = filegate.FileGate(None, None, FakeLLM())
    result = gate.run(project, "طلب", "هدف", step_ok, run_id="run-num")
    price_row = next(row for row in result["files"] if row["name"].endswith("السعر.md"))
    assert price_row["numbers"] >= 1, price_row
    assert price_row["rewritten"], price_row
    assert price_row["verdict"] == "revise", price_row
    body = Path(price_row["abs"]).read_text(encoding="utf-8")
    assert "٣٢٠" not in body and "320" not in body, body
    assert result["status"] == "revise", result["status"]


def check_deferred_is_not_silent_pass() -> None:
    tmp = Path(tempfile.mkdtemp())
    project = build(tmp, "run-def", [{"title": "تسويق", "text": GOOD, "dept": "marketing"}])

    def step_full(pool, label, make_fn, task_key=""):
        raise filegate.GateSkipped("سقف التوكن خلص")

    gate = filegate.FileGate(None, None, FakeLLM())
    result = gate.run(project, "طلب", "هدف", step_full, run_id="run-def")
    assert result["deferred"] == result["files_total"], result
    # قرار محمد (٢٩ ديسمبر): المؤجل ما بيقفلش التسليم — الحالة pass،
    # بس لازم يبان: مساراته مذكورة، وREVIEW.md بيقول «مؤجل».
    assert result["status"] == "pass", result["status"]
    assert result["deferred_paths"], result
    review = (Path(project["dir"]) / "REVIEW.md").read_text(encoding="utf-8")
    assert "مؤجل" in review, review[:400]


def check_blocked_task_status() -> None:
    """التسليم اللي البوابة منعته ما يتقفلش done، وسببه معاه."""
    import publish  # noqa: E402 - سكربت التشغيل، بيتقرا هنا عشان قرار حالة المهمة

    blocked = {"id": "run-1", "deliverable": "run-1.md", "status": "blocked",
               "blocked_reason": "ملفين موقوفين على البوابة: مفتاح مكشوف",
               "project": {"gate": "block", "security": "block", "integration": "pass",
                           "files_block": 2, "files_revise": 0, "deferred": 0}}
    outcome, fields = publish.task_outcome(blocked)
    assert outcome == "blocked", (outcome, fields)
    assert fields["blocked_reason"].startswith("ملفين موقوفين"), fields
    assert fields["gate"]["security"] == "block", fields
    assert fields["deliverable"] == "run-1.md", fields

    # تسليم عدّى البوابة: مفيش تغيير في سلوك التشغيل
    assert publish.task_outcome({"status": "done", "project": {"gate": "pass"}}) == ("", {})
    # بوابة وقعت (عطل برمجي): المهمة ترجع للطابور بمحاولات محدودة، مش blocked
    outcome, fields = publish.task_outcome({"status": "done", "project": {"gate": "error"}})
    assert outcome == "gate_error", (outcome, fields)
    assert fields["gate_error"], fields
    task = {"id": "t-x", "status": "pending"}
    publish.apply_outcome(task, {"id": "run-x", "status": "blocked",
                                 "blocked_reason": "بوابة الملفات: TypeError",
                                 "project": {"gate": "error"}})
    assert task["status"] == "pending" and task["retries"] == 1, task
    task["retries"] = 2
    publish.apply_outcome(task, {"id": "run-x", "status": "blocked",
                                 "blocked_reason": "بوابة الملفات: TypeError",
                                 "project": {"gate": "error"}})
    assert task["status"] == "needs_human", task


def check_blocked_run_is_not_done() -> None:
    """تشغيل كامل والبوابة بتمنعه: الحالة blocked، والسبب في التسليم والمكتب."""
    from company.config import Config
    from company.db import DB
    from company.pipeline import Company
    from company.state import StateStore

    class BlockingGate:
        def run(self, project, request, goal="", step_fn=None, run_id="", integrate=True):
            return {
                "status": "block", "files_total": 1, "files_pass": 0, "files_revise": 0,
                "files_block": 1, "deferred": 0, "structure": [],
                "files": [{"part": "01-جزء", "path": "01-جزء/01-ملف.md", "name": "01-ملف.md",
                           "abs": "", "title": "ملف", "lines": 3, "numbers": 0, "claims": 0,
                           "removed": [], "rewritten": False, "security": "block",
                           "findings": [{"title": "مفتاح مكشوف"}], "lenses": {},
                           "verdict": "block", "deferred": False}],
                "integration": {"verdict": "deferred", "score": 0, "gaps": [], "notes": ""},
                "security": {"verdict": "block", "counts": {"block": 1},
                             "decision": {"verdict": "block",
                                          "note": "مسؤول الأمان رفض: مفتاح مكشوف في ملف"}},
            }

        def apply_integration(self, gate, project, request, goal="", step_fn=None, run_id=""):
            return gate

    import os
    os.environ.setdefault("DRY_STEP_DELAY", "0")
    tmp = Path(tempfile.mkdtemp())
    cfg = Config()
    store = StateStore(tmp / "state.json", cfg.mode, cfg.model)
    db = DB(tmp / "company.db")
    company = Company(cfg, store, db, FakeLLM(), tmp / "outputs")
    company.gate = BlockingGate()
    quiet = io.StringIO()
    with contextlib.redirect_stdout(quiet):
        run_id = company.start("طلب صغير", candidates=1)
        deadline = time.time() + 60
        while company.busy() and time.time() < deadline:
            time.sleep(0.2)
    last = store.data.get("last_run") or {}
    assert last.get("id") == run_id, last
    assert last.get("status") == "blocked", last.get("status")
    assert "مفتاح مكشوف" in str(last.get("blocked_reason")), last
    assert (last.get("gate") or {}).get("gate") == "block", last.get("gate")
    totals = store.data.get("totals") or {}
    assert int(totals.get("tasks_done") or 0) == 0, totals
    assert int(totals.get("tasks_blocked") or 0) == 1, totals
    deliverable = tmp / "outputs" / str(last.get("deliverable") or "")
    text = deliverable.read_text(encoding="utf-8")
    assert "🛑" in text and "مفتاح مكشوف" in text, text[:400]
    # سطر الحركة اللي المكتب بيوريه فيه سبب المنع
    handoffs = store.data.get("handoffs") or []
    assert any("تسليم موقوف" in str(h.get("label")) for h in handoffs), handoffs[:2]


def check_wiring() -> None:
    """البوابة متوصلة بالتشغيل فعلًا، مش مكتوبة ومتسابة."""
    source = (ROOT / "company" / "pipeline.py").read_text(encoding="utf-8")
    assert "from .filegate import FileGate, GateSkipped" in source
    assert "parts.build_project" in source
    assert "self.gate.run" in source
    assert "مراجعة الملفات — ملف ملف" in source
    assert "التقرير الأمني — مسؤول الأمان" in source
    assert "self.gate = FileGate(cfg, db, llm)" in source
    assert "_gate_reason" in source and "blocked_kind" in source
    # الأمن والمراجعة لكل ملف موصولين بالـregistry وبالكرسي
    for key in ("file_review", "integration_review", "security_officer"):
        assert key in agents.REGISTRY, key
    assert SEAT_BY_ID["security"]["fn"] == "security_officer"
    assert "أمن" in SEAT_BY_ID["security"]["role"]


def main() -> int:
    check_every_file_has_a_verdict()
    check_secret_blocks_the_file()
    check_numbers_gate_rewrites_the_file()
    check_deferred_is_not_silent_pass()
    check_blocked_task_status()
    check_blocked_run_is_not_done()
    check_wiring()
    print("بوابة الملفات تمام: قرار لكل ملف، أمن على كل ملف، مراجعة تكاملية بعد الربط، "
          "والمؤجل بيبان مش بيعدّي صامت.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
