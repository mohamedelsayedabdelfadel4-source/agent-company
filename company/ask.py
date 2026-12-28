"""مسار السؤال: محمد بيسأل، والمدير يوزّع على الكراسي، والردود ترجع في رد واحد.

تلات مسارات:
  manager — السؤال بيروح لمدير المشاريع، يفككه لمهام فرعية، كل مهمة تروح قسمها،
            مدير القسم يوزّعها على موظف من قسمه، والردود تتجمع في رد واحد مترتب.
  dept    — السؤال رايح لقسم معيّن، مدير القسم يوزّعه على موظفينه ويرجع رد واحد.
  seat    — سؤال مباشر لكرسي واحد، يرد لوحده من غير أي توزيع.

كل خطوة بتسجّل في نفس مكان الشغل العادي (db + state.json + log.json)، فالصفحة
بتعرضها زي أي مهمة. ولو مفيش كرسي مناسب، بنقول كده صريح بدل ما نوزّع على حد غلط.
"""
from __future__ import annotations

import re
import uuid
from datetime import datetime

from . import agents, realdata
from .claims import audit_claims
from . import numbers
from .numbers import UNKNOWN
from .pipeline import BudgetHold
from .seats import DEPT_BY_ID, DEPARTMENTS, MANAGER_BY_DEPT, SEAT_BY_ID, SEATS

ASK_ROUTES = ("manager", "dept", "seat")
MAX_ASK_TASKS = 3
ASK_KEEP = 20
DEPT_ROUTE_COUNT = 2
SEAT_ROUTE_COUNT = 1


def now_iso() -> str:
    return datetime.now().astimezone().replace(microsecond=0).isoformat()


def _reason(exc: Exception) -> str:
    """سبب مفهوم للصفحة: سقف، مفتاح ناقص، أو عطل — من غير أي تفاصيل تقنية زيادة."""
    text = str(exc).strip()
    name = type(exc).__name__
    if name == "NeedsKey":
        return text or "الكرسي محتاج مفتاح المزود بتاعه."
    if name == "RateLimited":
        return text or "سقف الموديل خلص — السؤال يستنى."
    return text[:300] or name


def clean_question(text, limit: int = 1200) -> str:
    value = " ".join(str(text or "").split())
    return value[:limit]


def _dept_name(dept: str) -> str:
    return DEPT_BY_ID.get(dept, {}).get("name") or dept


def _specialists(dept: str) -> list[dict]:
    """موظفين القسم اللي بيعملوا شغل فعلًا (مش المدير، ومتوظفين)."""
    return [s for s in SEATS if s.get("hired", True) and s["dept"] == dept
            and s.get("kind") == "agent" and not s.get("manager")
            and (s.get("fn") or "specialist") == "specialist"]


def _any_specialist() -> list[dict]:
    return [s for s in SEATS if s.get("hired", True) and s.get("kind") == "agent"
            and not s.get("manager") and (s.get("fn") or "specialist") == "specialist"]


HTTP = re.compile(r"https?://[^\s،؛»)\]]+")
DATE = re.compile(r"[0-9٠-٩]{4}[-/][0-9٠-٩]{1,2}[-/][0-9٠-٩]{1,2}"
                  r"|[0-9٠-٩]{1,2}[-/][0-9٠-٩]{1,2}[-/][0-9٠-٩]{2,4}"
                  r"|\b(?:19|20)[0-9٠-٩]{2}\b")


LABEL = re.compile(r"(?:^|[\s(])(?:مرشح|المرشح|خطوة|نسخة|بند|جولة|صفحة|سطر|نقطة|رقم|"
                    r"مهمة|المهمة|طور|الطور|إصدار)\s+$")


def _label_before(line: str, start: int) -> bool:
    """«مرشح 1» و«خطوة 2» ترقيم، لكن «التصميم الرقمي بـ ٥٠٠» مش ترقيم (رقمي ≠ رقم)."""
    return bool(LABEL.search(line[max(0, start - 16):start]))


def _number_kept(line: str, start: int, end: int, raw: str, marker_end: int,
                 allowed: set[str], url_same_line: list[tuple[int, int]],
                 url_next_line: bool) -> bool:
    """القاعدة المشددة: الرقم يفضل بس لو مصدره مقروء أو مش رقم تسويقي أصلًا."""
    if end <= marker_end:                       # ترقيم قائمة (1. 2.)
        return True
    if numbers.norm(raw) in allowed:            # رقم محمد قاله أو من بلوك بيانات الموقع
        return True
    if url_next_line:                           # لينك في السطر اللي بعده مباشرة
        return True
    for u_start, u_end in url_same_line:        # لينك جنبه في نفس السطر
        if abs(u_start - end) <= 120 or abs(start - u_end) <= 120:
            return True
    if numbers._is_date_context(line, start, end):
        return True
    if DATE.search(line) and any(m.start() <= start and end <= m.end()
                                 for m in DATE.finditer(line)):
        return True
    if numbers._is_dimension(line, start, end):   # ٣٦٠×٧٤٠
        return True
    if numbers._is_score(line, start, end):       # 10/10
        return True
    if _label_before(line, start):                # مرشح 1
        return True
    if numbers._safe_neighbor(line, end):         # 1200 توكن
        return True
    if line[end:end + 1] in ("%", "٪"):           # نسبة محسوبة في الرد (84.2%)
        return True
    return False


def _strict_numbers(text: str, allowed_texts) -> dict:
    """كل رقم لازم جنبه لينك http في نفس السطر أو اللي بعده. «المصدر:» نصي مش مصدر."""
    allowed: set[str] = set()
    for item in allowed_texts or ():
        allowed |= numbers.tokens(item)
    lines = (text or "").splitlines()
    removed: list[str] = []
    out: list[str] = []
    for index, line in enumerate(lines):
        if not numbers.NUM.search(line):
            out.append(line)
            continue
        marker = numbers.LIST_MARKER.match(line)
        marker_end = marker.end() if marker else 0
        same = [(m.start(), m.end()) for m in HTTP.finditer(line)]
        nxt = lines[index + 1] if index + 1 < len(lines) else ""
        next_has_url = bool(HTTP.search(nxt))
        pieces: list[str] = []
        last = 0
        for match in numbers.NUM.finditer(line):
            start, end, raw = match.start(), match.end(), match.group(0)
            if _number_kept(line, start, end, raw, marker_end, allowed, same, next_has_url):
                continue
            prefix = ""
            head = line[max(0, start - 2):start]
            if head.endswith(("لـ", "بـ", "الـ")):
                prefix = head[-2:]
                start -= 2
            pieces.append(line[last:start])
            pieces.append(UNKNOWN)
            last = end
            removed.append(raw)
        out.append("".join(pieces) + line[last:] if pieces else line)
    return {"text": "\n".join(out), "count": len(removed), "removed": removed}


def _gate(text: str, allowed: list[str]) -> dict:
    """بوابة الأرقام والادعاءات: أي رقم بلا لينك مصدر بيتشال مع جملته.

    اللي بيتشال بيتشال بجملته: رد مليان «غير معروف جنيه» مش رد.
    """
    strict = _strict_numbers(text or "", allowed)
    claims = audit_claims(strict["text"], allowed)
    gated = claims["text"]
    removed = int(strict["count"]) + int(claims["count"])
    if removed:
        gated = _drop_unknown(gated)
    return {"text": gated, "unsourced": int(strict["count"]),
            "claims": int(claims["count"]), "removed": removed}


SENTENCE = re.compile(r"(?<=[.!؟])\s+")


def _drop_unknown(text: str) -> str:
    """بيشيل الجملة اللي فيها رقم اتشال، وبيسيب باقي الرد زي ما هو."""
    out: list[str] = []
    for line in (text or "").splitlines():
        if UNKNOWN not in line:
            out.append(line)
            continue
        kept = [part for part in SENTENCE.split(line) if UNKNOWN not in part]
        joined = " ".join(part.strip() for part in kept if part.strip())
        if joined.strip():
            out.append(joined)
    return "\n".join(out).strip()


def _retry_brief(brief: str) -> str:
    return (brief + "\n\nقاعدة صارمة في الرد ده: ممنوع أي رقم مخترع. استخدم بس الأرقام اللي "
            "مكتوبة حرفيًا في البلوك اللي فوق، وأي رقم تاني اكتب مكانه «مش متأكد» — "
            "الأرقام اللي بلا مصدر بتتشال من الرد قبل ما يوصل للمالك.")


def _count(value, default: int) -> int:
    try:
        asked = int(value)
    except (TypeError, ValueError):
        return default
    return max(1, min(2, asked))


class AskDesk:
    """بياخد الشركة زي ما هي (نفس السقوف والكراسي والسجل) وبيرد على سؤال."""

    def __init__(self, company) -> None:
        self.company = company
        self.cfg = company.cfg
        self.store = company.store
        self.db = company.db
        self.llm = company.llm
        self.outputs_dir = company.outputs_dir

    # ------------------------------------------------------------------ المدخل
    def answer(self, run_id: str, ask: dict) -> dict:
        route = str(ask.get("route") or "manager").strip().lower()
        if route not in ASK_ROUTES:
            raise ValueError("مسار مش معروف: " + route)
        question = clean_question(ask.get("question"))
        if not question:
            raise ValueError("السؤال فاضي.")
        self.store.set_totals(running=True)
        try:
            self.facts_text = str((realdata.snapshot() or {}).get("text") or "")
        except Exception:  # noqa: BLE001 - البيانات الحقيقية مش شرط لرد على سؤال
            self.facts_text = ""
        self.store.set_last_ask({"id": run_id, "route": route, "question": question,
                                 "status": "running", "at": now_iso(), "answer": ""})
        if route == "seat":
            result = self._seat_route(run_id, question, ask)
        elif route == "dept":
            result = self._dept_route(run_id, question, ask)
        else:
            result = self._manager_route(run_id, question, ask)

        result.update({"id": run_id, "request_id": str(ask.get("id") or ""),
                       "route": route, "question": question,
                       "asked_by": str(ask.get("asked_by") or "محمد"),
                       "at": now_iso()})
        result["tokens"] = sum(int(s.get("tokens") or 0) for s in self.db.run_steps(run_id))
        answered = any(t.get("answer") for t in result.get("tasks") or [])
        result["status"] = "done" if (answered and not result.get("failed")) else "failed"
        text = self._compose(result)
        path = self.outputs_dir / f"{run_id}.md"
        path.write_text(text, encoding="utf-8")
        result["deliverable"] = path.name
        result["answer"] = text
        self._record(result)
        self.store.set_totals(running=False)
        self.company._finish_seats()
        return result

    # ------------------------------------------------------------------ المسارات
    def _manager_route(self, run_id: str, question: str, ask: dict) -> dict:
        """مدير المشاريع يفكك السؤال، وكل جزء يروح قسمه."""
        count = _count(ask.get("count"), SEAT_ROUTE_COUNT)
        try:
            plan_seat, plan = self.company._step_pool(
                run_id, ("orchestrator", "product"), "يفهم السؤال ويقسّمه على الأقسام",
                lambda seat_id: (lambda: agents.orchestrator(self.llm, question)))
        except Exception as exc:  # noqa: BLE001 - عطل الموديل يبان كسبب، مش انفجار
            return {"tasks": [], "gaps": [{"title": "السؤال كله", "reason": _reason(exc)}],
                    "failed": True, "error": _reason(exc), "goal": "", "plan_seat": ""}
        data = plan["data"]
        goal = str(data.get("goal") or "").strip()
        tasks = [t for t in data.get("tasks") or []][:MAX_ASK_TASKS]
        self.store.set_seat(plan_seat, last_summary=f"قسّم السؤال لـ {len(tasks)} أجزاء")
        if not tasks:
            return {"tasks": [], "gaps": [{"title": "السؤال كله",
                                           "reason": "مدير المشاريع مقسّمش السؤال لأي جزء."}],
                    "failed": True, "goal": goal, "plan_seat": plan_seat}
        rows = self._run_tasks(run_id, question, tasks, count)
        return {"tasks": rows, "gaps": [{"title": r["title"], "reason": r["gap"]}
                                        for r in rows if r.get("gap")],
                "goal": goal, "plan_seat": plan_seat, "failed": False}

    def _dept_route(self, run_id: str, question: str, ask: dict) -> dict:
        """السؤال رايح لقسم واحد: مدير القسم يوزّعه على موظفينه."""
        dept = str(ask.get("dept") or "").strip()
        if dept not in DEPT_BY_ID:
            return {"tasks": [], "failed": True, "goal": "", "plan_seat": "",
                    "gaps": [{"title": "قسم غلط",
                              "reason": f"مفيش قسم بالاسم «{dept}». الأقسام: "
                                        + "، ".join(d["name"] for d in DEPARTMENTS)}]}
        count = _count(ask.get("count"), DEPT_ROUTE_COUNT)
        task = {"title": f"سؤال لقسم {_dept_name(dept)}", "brief": question, "dept": dept}
        rows = self._run_tasks(run_id, question, [task], count, plan_seat="")
        return {"tasks": rows, "gaps": [{"title": r["title"], "reason": r["gap"]}
                                        for r in rows if r.get("gap")],
                "goal": f"سؤال مباشر لقسم {_dept_name(dept)}", "plan_seat": "",
                "failed": False}

    def _seat_route(self, run_id: str, question: str, ask: dict) -> dict:
        """سؤال مباشر لكرسي واحد — مفيش توزيع خالص."""
        seat_id = str(ask.get("seat") or ask.get("seat_id") or "").strip()
        seat = SEAT_BY_ID.get(seat_id)
        if not seat:
            return {"tasks": [], "failed": True, "goal": "", "plan_seat": "",
                    "gaps": [{"title": "كرسي غلط", "reason": f"مفيش كرسي بالمعرّف «{seat_id}»."}]}
        if seat.get("kind") != "agent":
            return {"tasks": [], "failed": True, "goal": "", "plan_seat": "",
                    "gaps": [{"title": "مش كرسي وكيل",
                              "reason": f"«{seat['name']}» مش موظف وكيل، فمينفعش يرد على سؤال شغل."}]}
        if not seat.get("hired", True):
            return {"tasks": [], "failed": True, "goal": "", "plan_seat": "",
                    "gaps": [{"title": "الكرسي مش متوظف",
                              "reason": f"«{seat['name']}» مش متوظف في الشركة دلوقتي."}]}
        label = f"سؤال مباشر لـ {seat['name']}"
        try:
            out = self.company._step(
                run_id, seat_id, label,
                lambda: agents.specialist(self.llm, seat, question, question, 1,
                                          lessons=self.company.lessons),
                task_key=label)
        except Exception as exc:  # noqa: BLE001
            return {"tasks": [], "failed": True, "goal": "", "plan_seat": "",
                    "gaps": [{"title": label, "reason": _reason(exc)}]}
        usage = out.get("usage") or {}
        gated = _gate(out["data"]["text"], [question, label])
        if not gated["text"].strip():
            return {"tasks": [], "failed": True, "goal": "", "plan_seat": "",
                    "gaps": [{"title": label, "reason": "الكرسي كتب أرقام بلا مصدر، "
                                                        "فاتشال رده كله."}]}
        row = {"title": label, "brief": question, "dept": seat["dept"],
               "unsourced": gated["unsourced"], "claims": gated["claims"],
               "dept_name": _dept_name(seat["dept"]), "manager": "", "manager_name": "",
               "seat_id": seat_id, "seat_name": seat["name"], "role": seat.get("role", ""),
               "answer": gated["text"],
               "tokens": int(usage.get("in", 0)) + int(usage.get("out", 0)),
               "direct": True, "gap": ""}
        return {"tasks": [row], "gaps": [], "goal": "", "plan_seat": "", "failed": False}

    # ------------------------------------------------------------------ التنفيذ
    def _run_tasks(self, run_id: str, question: str, tasks: list[dict], count: int,
                   plan_seat: str = "") -> list[dict]:
        """الأجزاء ورا بعض: عشان كل جزء ياخد كرسي مختلف، ومحدش يرد مرتين."""
        rows: list[dict] = []
        used: set[str] = set()
        for task in tasks:
            row = self._one_task(run_id, question, task, count, plan_seat, used)
            used.update(a["seat_id"] for a in row.get("answers") or [])
            if row.get("seat_id"):
                used.add(row["seat_id"])
            rows.append(row)
        return rows

    def _one_task(self, run_id: str, question: str, task: dict, count: int,
                  plan_seat: str = "", used: set[str] | None = None) -> dict:
        title = str(task.get("title") or "جزء من السؤال")[:80]
        brief = str(task.get("brief") or question)[:800]
        facts = getattr(self, "facts_text", "")
        if facts:
            brief = (brief + "\n\n" + facts)[:1600]
        dept = str(task.get("dept") or "")
        if dept not in DEPT_BY_ID:
            dept = agents.guess_dept(title + " " + brief)
        row = {"title": title, "brief": brief, "dept": dept, "dept_name": _dept_name(dept),
               "manager": "", "manager_name": "", "seat_id": "", "seat_name": "",
               "role": "", "answer": "", "tokens": 0, "answers": [], "gap": ""}
        crew = _specialists(dept)
        # كرسي رد على جزء تاني من نفس السؤال مش بيرد تاني، إلا لو القسم كله خلص
        used = used or set()
        fresh = [s for s in crew if s["id"] not in used]
        crew = fresh or crew
        mgr_id = MANAGER_BY_DEPT.get(dept) or "orchestrator"
        if SEAT_BY_ID.get(mgr_id, {}).get("kind") != "agent":
            mgr_id = "orchestrator"

        # قسم ملهوش موظفين متخصصين (زي الإدارة): مدير القسم يرد بنفسه، ومش بنوزّع
        # على قسم تاني لمجرد إننا محتاجين حد — ده هيكون توزيع غلط.
        if not crew:
            seat = SEAT_BY_ID.get(mgr_id) or SEAT_BY_ID["orchestrator"]
            try:
                out = self.company._step(
                    run_id, seat["id"], f"يرد على: {title}",
                    lambda: agents.specialist(self.llm, seat, brief, question, 1,
                                              lessons=self.company.lessons),
                    task_key=title)
            except BudgetHold as exc:
                row["gap"] = str(exc)
                return row
            usage = out.get("usage") or {}
            gated = _gate(out["data"]["text"], [question, facts])   # البريف كلام موديل
            if not gated["text"].strip():
                row["gap"] = (f"{seat['name']} كتب أرقام بلا مصدر، فاتشال رده كله — "
                              "مفيش رد موثّق في الجزء ده.")
                return row
            row.update({"manager": seat["id"], "manager_name": seat["name"],
                        "seat_id": seat["id"], "seat_name": seat["name"],
                        "role": seat.get("role", ""), "answer": gated["text"],
                        "unsourced": gated["unsourced"], "claims": gated["claims"],
                        "tokens": int(usage.get("in", 0)) + int(usage.get("out", 0)),
                        "answers": [{"seat_id": seat["id"], "seat_name": seat["name"],
                                     "role": seat.get("role", ""), "text": gated["text"]}],
                        "note": f"قسم {_dept_name(dept)} ملهوش موظفين متخصصين — "
                                f"{seat['name']} رد بنفسه."})
            if plan_seat:
                self.store.add_handoff(plan_seat, seat["id"], title)
            return row

        try:
            mgr_seat, dist = self.company._step_pool(
                run_id, (mgr_id,), f"يوزّع سؤال القسم: {title}",
                lambda seat_id: (lambda: agents.dept_manager(
                    self.llm, SEAT_BY_ID[mgr_id], {"title": title, "brief": brief},
                    question, crew, min(count, len(crew)))),
                task_key=title)
        except Exception as exc:  # noqa: BLE001
            row["gap"] = _reason(exc)
            return row
        row["manager"] = mgr_seat
        row["manager_name"] = SEAT_BY_ID[mgr_seat]["name"]
        if plan_seat:
            self.store.add_handoff(plan_seat, mgr_seat, title)
        assignments = [a for a in dist["data"]["assignments"] if a.get("seat_id") in
                       {s["id"] for s in crew}][:count]
        if not assignments:
            row["gap"] = (f"مدير {_dept_name(dept)} موزّعش الشغل على حد من قسمه، "
                          "فمفيش رد من القسم ده.")
            return row

        answers: list[dict] = []
        for item in assignments:
            seat = SEAT_BY_ID[item["seat_id"]]
            try:
                out = self.company._step(
                    run_id, seat["id"], f"يرد على: {title}",
                    lambda seat=seat, item=item: agents.specialist(
                        self.llm, seat, item["brief"], question, 1,
                        lessons=self.company.lessons),
                    task_key=title)
            except BudgetHold as exc:
                row["gap"] = _reason(exc)
                break
            except Exception as exc:  # noqa: BLE001 - كرسي وقع مش يوقف باقي السؤال
                row["gap"] = f"{seat['name']} وقف: {exc}"[:200]
                continue
            usage = out.get("usage") or {}
            gated = _gate(out["data"]["text"], [question, facts])   # البريف كلام موديل
            if not gated["text"].strip() and gated["removed"]:
                # محاولة تانية بطلب صريح: من غير أي رقم مخترع
                try:
                    again = self.company._step(
                        run_id, seat["id"], f"يرد تاني من غير أرقام: {title}",
                        lambda seat=seat, item=item: agents.specialist(
                            self.llm, seat, _retry_brief(item["brief"]), question, 1,
                            lessons=self.company.lessons),
                        task_key=title)
                    usage = again.get("usage") or usage
                    gated = _gate(again["data"]["text"], [question, facts])
                except Exception:  # noqa: BLE001 - المحاولة التانية كمال، مش شرط
                    pass
            if not gated["text"].strip():
                row["gap"] = (f"{seat['name']} كتب أرقام بلا مصدر، فاتشال رده كله — "
                              "مفيش رد موثّق في الجزء ده.")
                continue
            answers.append({"seat_id": seat["id"], "seat_name": seat["name"],
                            "role": seat.get("role", ""), "text": gated["text"],
                            "unsourced": gated["unsourced"], "claims": gated["claims"],
                            "tokens": int(usage.get("in", 0)) + int(usage.get("out", 0))})
            self.store.add_handoff(seat["id"], mgr_seat, f"رد على: {title}")
        if not answers:
            row["gap"] = row["gap"] or f"مفيش رد جاهز من {_dept_name(dept)}."
            return row
        row["answers"] = answers
        row["answer"] = "\n\n".join(a["text"] for a in answers)
        row["seat_id"] = answers[0]["seat_id"]
        row["seat_name"] = "، ".join(a["seat_name"] for a in answers)
        row["role"] = "، ".join(a["role"] for a in answers if a["role"])
        row["tokens"] = sum(int(a.get("tokens") or 0) for a in answers)
        row["unsourced"] = sum(int(a.get("unsourced") or 0) for a in answers)
        row["claims"] = sum(int(a.get("claims") or 0) for a in answers)
        return row

    # ------------------------------------------------------------------ التسجيل
    def _compose(self, result: dict) -> str:
        """رد واحد مترتب: خلاصة، وبعدها إجابة كل جزء، وبعدها اللي ملقاش كرسي."""
        lines = ["# رد الشركة", "", f"**السؤال:** {result['question']}", ""]
        route_name = {"manager": "المدير وزّع السؤال على الأقسام",
                      "dept": "سؤال لقسم واحد", "seat": "سؤال مباشر لكرسي"}[result["route"]]
        lines.append(f"**المسار:** {route_name}")
        if result.get("goal"):
            lines.append(f"**الهدف:** {result['goal']}")
        lines.append(f"**الوقت:** {result['at']}")
        lines.append("")
        answered = [t for t in result.get("tasks") or [] if t.get("answer")]
        if len(answered) > 1:
            lines.append("## الخلاصة")
            for i, task in enumerate(answered, 1):
                first = next((ln.strip() for ln in task["answer"].splitlines()
                              if ln.strip() and not ln.strip().startswith("#")), "")
                lines.append(f"{i}. **{task['dept_name']} — {task['seat_name']}:** {first[:160]}")
            lines.append("")
        for i, task in enumerate(result.get("tasks") or [], 1):
            if not task.get("answer"):
                continue
            who = f"{task['seat_name']}" + (f" — {task['role']}" if task.get("role") else "")
            lines.append(f"## {i}. {task['title']}")
            lines.append(f"*القسم: {task['dept_name']}"
                         + (f" · مدير القسم: {task['manager_name']}" if task.get("manager_name") else "")
                         + f" · {who}*")
            if task.get("note"):
                lines.append(f"> {task['note']}")
            removed = int(task.get("unsourced") or 0) + int(task.get("claims") or 0)
            if removed:
                lines.append(f"> ⚠️ بوابة الأرقام: {removed} رقم/ادعاء اتشال من الرد "
                             "لعدم وجود مصدر مقروء معاه.")
            lines.append("")
            lines.append(task["answer"].strip())
            lines.append("")
            if len(task.get("answers") or []) > 1:
                lines.append("### الردود بالتفصيل")
                for answer in task["answers"]:
                    lines.append(f"**{answer['seat_name']}** — {answer['role']}")
                    lines.append("")
                    lines.append(answer["text"].strip())
                    lines.append("")
        gaps = result.get("gaps") or []
        if gaps:
            lines.append("## اللي ملقاش كرسي مناسب")
            for gap in gaps:
                lines.append(f"- **{gap.get('title')}:** {gap.get('reason')}")
            lines.append("")
        if self.cfg.dry_run:
            lines.append("---")
            lines.append("_وضع التجربة: مفيش مفتاح موديل، فالردود دي قوالب محلية._")
            lines.append("")
        return "\n".join(lines)

    def _record(self, result: dict) -> None:
        """بيتسجّل في state.json بنفس شكل المهام، وبيتحفظ لكل كرسي شات لوحده."""
        request_id = str(result.get("request_id") or result["id"])
        summary = {"id": request_id, "run_id": result["id"],
                   "route": result["route"], "question": result["question"],
                   "status": result["status"], "at": result["at"],
                   "answer": result["answer"], "deliverable": result.get("deliverable", ""),
                   "tokens": int(result.get("tokens") or 0), "goal": result.get("goal", ""),
                   "asked_by": result.get("asked_by", ""),
                   "tasks": [{"title": t["title"], "dept": t["dept"],
                              "dept_name": t["dept_name"], "manager": t.get("manager", ""),
                              "manager_name": t.get("manager_name", ""),
                              "seat_id": t.get("seat_id", ""), "seat_name": t.get("seat_name", ""),
                              "role": t.get("role", ""), "gap": t.get("gap", ""),
                              "unsourced": int(t.get("unsourced") or 0),
                              "claims": int(t.get("claims") or 0),
                              "answers": [{"seat_id": a["seat_id"], "seat_name": a["seat_name"],
                                           "role": a.get("role", "")}
                                          for a in t.get("answers") or []],
                              "answer": t.get("answer", "")}
                             for t in result.get("tasks") or []],
                   "gaps": result.get("gaps") or []}

        def mutate(state: dict) -> None:
            items = state.setdefault("asks", [])
            items.insert(0, summary)
            del items[ASK_KEEP:]
            state["last_ask"] = summary
            chats = state.setdefault("seat_chats", {})
            for task in summary["tasks"]:
                for answer in task["answers"] or []:
                    thread = chats.setdefault(answer["seat_id"], [])
                    thread.insert(0, {"id": request_id, "run_id": result["id"],
                                      "question": result["question"],
                                      "answer": task.get("answer", ""),
                                      "at": result["at"], "route": result["route"]})
                    del thread[ASK_KEEP:]
                if not task["answers"] and task.get("seat_id"):
                    thread = chats.setdefault(task["seat_id"], [])
                    thread.insert(0, {"id": request_id, "run_id": result["id"],
                                      "question": result["question"],
                                      "answer": task.get("answer", ""),
                                      "at": result["at"], "route": result["route"]})
                    del thread[ASK_KEEP:]
        self.store.update(mutate)
