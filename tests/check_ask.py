#!/usr/bin/env python3
"""فحص مسار السؤال: التوزيع والرد الواحد والكرسي المباشر واللي ملقاش كرسي.

بيشتغل من غير شبكة ومن غير مفتاح: الـLLM بتاعه ثابت (stub) بيرجع ردود محددة،
فالفحص بيتأكد من منطق التوزيع نفسه مش من كلام الموديل.

    python3 tests/check_ask.py
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from company import agents  # noqa: E402
from company.ask import AskDesk, _strict_numbers  # noqa: E402
from company.config import Config  # noqa: E402
from company.db import DB  # noqa: E402
from company.pipeline import Company  # noqa: E402
from company.seats import DEPT_BY_ID, SEAT_BY_ID, SEATS  # noqa: E402
from company.state import StateStore  # noqa: E402

PLAN = {"goal": "رأي في سعر الدعوة", "tasks": [
    {"title": "السعر مقابل السوق", "brief": "قارن سعر الدعوة بالسوق", "dept": "finance"},
    {"title": "شكل العرض في الصفحة", "brief": "السعر بيظهر إزاي للعميل", "dept": "sales"},
]}


class StubLLM:
    """بيرد ردود محددة حسب نوع النداء، ويسجّل كل نداء عشان نعرف مين اتكلّم."""

    def __init__(self, plan=None) -> None:
        self.calls: list[dict] = []
        self.plan = plan or PLAN

    def complete(self, agent_key, system, prompt, dry_fn=None, temperature=0.6,
                 max_output_tokens=None, schema=None, seat=None):
        kind = "writer"
        if schema is agents.ORCH_SCHEMA:
            kind = "orchestrator"
        elif schema is agents.MANAGER_SCHEMA:
            kind = "manager"
        elif schema is agents.SPECIALIST_SCHEMA:
            kind = "specialist"
        self.calls.append({"kind": kind, "system": system, "prompt": prompt})
        if kind == "orchestrator":
            data = self.plan
        elif kind == "manager":
            dept = ""
            for seat in SEATS:
                if seat["name"] in prompt or seat["id"] in prompt:
                    pass
            for dept_id in DEPT_BY_ID:
                if f"- {dept_id}:" in prompt or DEPT_BY_ID[dept_id]["name"] in prompt:
                    dept = dept_id
                    break
            crew = [s for s in SEATS if s["dept"] == dept and s.get("hired", True)
                    and not s.get("manager") and (s.get("fn") or "specialist") == "specialist"]
            data = {"note": f"توزيع {dept}",
                    "assignments": [{"seat_id": s["id"], "brief": f"بريف {s['name']}"}
                                    for s in crew[:2]]}
        else:
            who = prompt.splitlines()[-1][:40]
            # رقم بلا مصدر: لازم بوابة الأرقام تشيله من الرد النهائي
            data = {"title": "رد", "body": f"رد من {agent_key} على: {who}\n\nالسعر ٣٥٠ جنيه.",
                    "notes": ""}
        text = json.dumps(data, ensure_ascii=False)
        return {"text": text, "json": data, "in": 10, "out": 10, "mode": "stub", "model": "stub"}


def build(tmp: Path, caps=(0, 0), plan=None):
    cfg = Config()
    cfg.dry_run = False          # عشان نستخدم الـstub مش القوالب
    cfg.step_delay = 0
    cfg.rate_per_min = 10000
    cfg.candidates = 1
    cfg.per_day_cap, cfg.per_agent_cap = caps
    store = StateStore(tmp / "state.json", "live", cfg.model)
    db = DB(tmp / "company.db")
    company = Company(cfg, store, db, StubLLM(plan), tmp / "outputs")
    return company, store, db


def run(company, route, **extra):
    ask = {"route": route, "question": "إيه رأيك في سعر الدعوة؟"}
    ask.update(extra)
    run_id = company.start_ask(ask)
    import time
    deadline = time.time() + 30
    while company.busy() and time.time() < deadline:
        time.sleep(0.05)
    return run_id, (company.store.snapshot().get("last_ask") or {})


def check_strict_gate(problems: list[str]) -> None:
    """القاعدة المشددة: رقم بلا لينك http في نفس السطر أو اللي بعده بيتشال."""
    allowed = ["السعر اللي محمد قاله ٣٠٠ جنيه"]
    dirty = "منافس ج: التصميم الرقمي بـ ٥٠٠ جنيه (المصدر: إعلان انستجرام، ١ فبراير ٢٠٢٧)."
    out = _strict_numbers(dirty, allowed)
    if "٥٠٠" in out["text"]:
        problems.append("البوابة المشددة: رقم بمصدر نصي من غير لينك عدّى")
    keep = [
        ("لينك نفس السطر", "السعر ٥٠٠ جنيه https://example.com/a", "٥٠٠"),
        ("لينك السطر اللي بعده", "السعر ٥٠٠ جنيه\nhttps://example.com/b", "٥٠٠"),
        ("رقم محمد", "السعر ٣٠٠ جنيه للدعوة", "٣٠٠"),
        ("مقاس", "اختبر على ٣٦٠×٧٤٠ بكسل", "٣٦٠"),
        ("درجة", "التقييم 10/10", "10"),
        ("ترقيم", "1. أول خطوة", "1"),
        ("تاريخ", "آخر تحديث 2026-12-28", "2026"),
    ]
    for name, text, number in keep:
        res = _strict_numbers(text, allowed)
        if number not in res["text"]:
            problems.append(f"البوابة المشددة شالت حاجة المفروض تفضل ({name}): {text!r}")
    res = _strict_numbers("الهامش 84.2% من السعر", allowed)
    if "84.2" not in res["text"]:
        problems.append("البوابة المشددة شالت نسبة مئوية")


def main() -> int:
    problems: list[str] = []
    check_strict_gate(problems)
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)

        # ١) المدير: السؤال بيتفكك ويتوزّع على قسمين مختلفين، والرد واحد مترتب
        company, store, db = build(tmp / "a")
        run_id, result = run(company, "manager")
        tasks = result.get("tasks") or []
        depts = {t["dept"] for t in tasks}
        seats = {a["seat_id"] for t in tasks for a in t.get("answers") or []}
        if len(tasks) != 2:
            problems.append(f"المدير: متوقع مهمتين، طلع {len(tasks)}")
        if len(depts) != 2:
            problems.append(f"المدير: متوقع قسمين مختلفين، طلع {depts}")
        if len(seats) < 2:
            problems.append(f"المدير: متوقع كرسيين مختلفين على الأقل، طلع {seats}")
        for task in tasks:
            crew = {s["id"] for s in SEATS if s["dept"] == task["dept"]}
            for answer in task.get("answers") or []:
                if answer["seat_id"] not in crew:
                    problems.append(f"المدير: كرسي {answer['seat_id']} مش من قسم {task['dept']}")
        if "# رد الشركة" not in (result.get("answer") or ""):
            problems.append("المدير: الرد النهائي مش موجود")
        if result.get("answer", "").count("## ") < 2:
            problems.append("المدير: الرد مش متجمّع في أقسام")
        humans = {"mohamed", "instinct"}
        answered = {a["seat_id"] for t in tasks for a in t.get("answers") or []}
        if answered & humans:
            problems.append(f"المدير: كرسي بشري رد على شغل: {answered & humans}")
        if not any(int(t.get("unsourced") or 0) for t in tasks):
            problems.append("المدير: بوابة الأرقام مشتغلتش")
        if "٣٥٠" in (result.get("answer") or ""):
            problems.append("المدير: رقم بلا مصدر فضل في الرد النهائي")
        state = store.snapshot()
        if not state.get("asks"):
            problems.append("المدير: السؤال مش متسجل في state.json")
        if not state.get("seat_chats"):
            problems.append("المدير: مفيش شات لكل كرسي")
        if result.get("deliverable") and not (tmp / "a" / "outputs" / result["deliverable"]).exists():
            problems.append("المدير: ملف الرد مش متكتب")
        if db.get_run(run_id) is None:
            problems.append("المدير: التشغيل مش متسجل في قاعدة البيانات")

        # ٢) كرسي واحد: بيرد لوحده من غير أي توزيع
        company, store, db = build(tmp / "b")
        run_id, result = run(company, "seat", seat="offer")
        calls = [c for c in company.llm.calls]
        tasks = result.get("tasks") or []
        if len(tasks) != 1:
            problems.append(f"الكرسي: متوقع رد واحد، طلع {len(tasks)}")
        elif tasks[0]["seat_id"] != "offer" or tasks[0].get("manager"):
            problems.append("الكرسي: الرد جاي من كرسي تاني أو عدّى على مدير")
        if any(c["kind"] == "manager" for c in calls):
            problems.append("الكرسي: حصل توزيع مع إنه سؤال مباشر")
        chats = (store.snapshot().get("seat_chats") or {}).get("offer") or []
        if not chats:
            problems.append("الكرسي: السؤال مش متسجل في شات الكرسي")

        # ٣) قسم واحد: كل الردود من نفس القسم، ومدير القسم وزّع
        company, store, db = build(tmp / "c")
        run_id, result = run(company, "dept", dept="sales")
        tasks = result.get("tasks") or []
        if not tasks:
            problems.append("القسم: مفيش رد")
        for task in tasks:
            if task["dept"] != "sales":
                problems.append(f"القسم: الرد طلع من قسم {task['dept']}")
            for answer in task.get("answers") or []:
                if SEAT_BY_ID[answer["seat_id"]]["dept"] != "sales":
                    problems.append("القسم: كرسي من برّه القسم رد")
        if not any(c["kind"] == "manager" for c in company.llm.calls):
            problems.append("القسم: مدير القسم موزّعش")

        # ٤) كرسي مش موجود: بيقول كده صريح، ومفيش توزيع عشوائي
        company, store, db = build(tmp / "d")
        run_id, result = run(company, "seat", seat="مش-موجود")
        if result.get("status") != "failed" or not result.get("gaps"):
            problems.append("كرسي غلط: المفروض يفشل ويقول السبب")
        if company.llm.calls:
            problems.append("كرسي غلط: ندّى موديل من غير سبب")

        # ٦) قسم الإدارة ملهوش موظفين متخصصين: مدير المشاريع يرد بنفسه، مش محمد
        company, store, db = build(tmp / "f", plan={"goal": "قرار", "tasks": [
            {"title": "قرار السعر النهائي", "brief": "حدد السعر", "dept": "management"}]})
        run_id, result = run(company, "manager")
        tasks = result.get("tasks") or []
        if not tasks or tasks[0].get("seat_id") != "orchestrator":
            problems.append(f"الإدارة: المفروض مدير المشاريع يرد، طلع {tasks and tasks[0].get('seat_id')}")

        # ٥) السقف مقفول: مفيش رد، بس فيه سبب واضح ومفيش انفجار
        company, store, db = build(tmp / "e", caps=(1, 1))
        run_id, result = run(company, "manager")
        if result.get("status") != "failed":
            problems.append("السقف: المفروض السؤال يفشل بهدوء")
        if not result.get("gaps"):
            problems.append("السقف: مفيش سبب مكتوب")

    if problems:
        print("فشل:")
        for item in problems:
            print(" -", item)
        return 1
    print("مسار السؤال تمام: التوزيع، الرد الواحد، الكرسي المباشر، والقسم، وحدود السقف.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
