"""المشرف العام: بيشغّل الشركة على طلب، بيوازي الشغل، وبيسجّل كل حاجة.

لكل مهمة: الشركة بتختار كام موظف من نفس التخصص (٣ افتراضيًا) بيشتغلوا مع بعض،
وبوابة الجودة بتقيّم التلاتة وتختار الأحسن أو تدمج أحسن الأجزاء في نسخة واحدة.
كل المرشحين ودرجاتهم وسبب الاختيار بيتسجّلوا في السجل.

السقوف محترمة: أي خطوة مش مسموح بيها بتستنى (المهمة تفضل مستنية لبكرة) بدل ما تتعدى الحد.
"""
from __future__ import annotations

import hashlib
import threading
import traceback
import time
import uuid
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from . import agents, hr_system, parts, realdata, vowly_pack
from .filegate import FileGate, GateSkipped
from .lessons import Lessons
from .claims import audit_claims, note as claims_note
from .numbers import audit
from .llm import (RateLimited, NeedsKey, seat_binding, plan_providers,
                  provider_failing)
from .seats import MANAGER_BY_DEPT, SEAT_BY_ID, SEATS

DONE_HOLD_SECONDS = 14
MAX_CANDIDATES = 4
PASS_SCORE = 6
# الحكم بياخد أكبر نداء (٣ مرشحين في برومبت واحد)، فبينوب عنه حد من الجودة
# لو سقفه اليومي خلص — عشان الشركة متقفش عشان كرسي واحد.
JUDGE_POOL = ("reviewer", "qa_mobile", "qa_arabic", "security", "product")
# جولات التعديل المسموحة بعد رفض بوابة الملفات. بعدها التسليم يتقفل needs_human
# بسبب مكتوب، مش blocked ساكت.
REVISE_ROUNDS = 3
PLAN_POOL = ("orchestrator", "product")


class RateGate:
    """سقف ١٥ طلب في الدقيقة لمزوّد الموديل.

    كل نداء بياخد دور؛ لو الدقيقة اتملت، النداء بيستنى لحد ما يفضى مكان.
    النداءات لسه بتشتغل بالتوازي، بس بتتباعد عند الإرسال، فمفيش 429.
    """

    def __init__(self, per_min: int = 15) -> None:
        self.per_min = max(1, int(per_min or 15))
        self.lock = threading.Lock()
        self.calls: deque[float] = deque()

    def wait(self) -> None:
        while True:
            with self.lock:
                now = time.monotonic()
                while self.calls and now - self.calls[0] > 60:
                    self.calls.popleft()
                if len(self.calls) < self.per_min:
                    self.calls.append(now)
                    return
                delay = 60 - (now - self.calls[0]) + 0.05
            time.sleep(min(max(delay, 0.05), 5))


class BudgetHold(Exception):
    """السقف اليومي أو سقف الموظف مش هيسمح بالخطوة الجاية: الشغل يستنى مش يتعدى."""


def _looks_private(text: str) -> bool:
    """فحص سريع: رقم موبايل مصري أو إيميل. الريبو والصفحة عامة."""
    import re as _re
    if not text:
        return False
    if _re.search(r"(?:\+?20|0)1[0-9]{9}", text):
        return True
    return bool(_re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text))


def now_iso() -> str:
    return datetime.now().astimezone().replace(microsecond=0).isoformat()


def _verdict_ar(decision: str) -> str:
    return "دمج" if decision == "merge" else "اختيار"


def _mark_ar(value, deferred: bool = False) -> str:
    if value == "pass":
        return "عدّى"
    if value == "revise":
        return "محتاج شغل"
    if value == "block":
        return "موقوف"
    if value == "warn":
        return "تحذير"
    if value == "pass_with_notes":
        return "عدّى بملاحظات"
    if value == "error":
        return "وقفت"
    return "مؤجل" if deferred else "—"


class Budget:
    """بوابة الصرف: بتتحسب قبل كل خطوة، والخطوة اللي مش مسموح بيها بترجع مستنية."""

    def __init__(self, cfg, db) -> None:
        self.cfg = cfg
        self.db = db
        self.lock = threading.RLock()
        # حجز تقديري للخطوات اللي شغالة دلوقتي: من غيره ٣ مهام متوازية كلها
        # تعدّي فحص السقف في نفس اللحظة وبعدين تصرف فوقه (حصل: reviewer
        # صرف ٦١٨٢ وسقفه ٢٠٠٠). الحجز بيتحرر بعد ما الخطوة تتسجل في db.
        self._reserved_day = 0
        self._reserved_seat: dict[str, int] = {}

    def estimate(self, out_tokens: int | None = None) -> int:
        return int(out_tokens or self.cfg.max_output_tokens) + 400

    def check(self, seat_id: str, out_tokens: int | None = None,
              strict: bool = True) -> tuple[bool, str]:
        """strict=True: منع الخطوة لو التقدير هيعدي السقف. False: منعها بس لو الكرسي عدّاه فعلًا."""
        est = self.estimate(out_tokens)
        day_cap = int(getattr(self.cfg, "per_day_cap", 0) or 0)
        agent_cap = int(getattr(self.cfg, "per_agent_cap", 0) or 0)
        with self.lock:
            spent = self.db.tokens_today() + self._reserved_day
            mine = (self.db.tokens_today(seat_id)
                    + self._reserved_seat.get(seat_id, 0)) if agent_cap else 0
        if day_cap and spent + est > day_cap:
            return False, (f"الحد اليومي للتوكن ({day_cap}) قرب يخلص — اتصرّف {spent}. "
                           "المهمة استنت لبكرة بدل ما نتعدى الحد.")
        if agent_cap:
            if strict and mine + est > agent_cap:
                return False, f"سقف الموظف اليومي ({agent_cap} توكن) قرب يخلص للكرسي {seat_id}."
            if not strict and mine >= agent_cap:
                return False, f"سقف الموظف اليومي ({agent_cap} توكن) خلص للكرسي {seat_id}."
        return True, ""

    def reserve(self, seat_id: str, strict: bool = True) -> tuple[bool, str]:
        """يفحص ويحجز في نفس القفل، فمفيش خطوتين يعدّوا على نفس المساحة."""
        est = self.estimate()
        with self.lock:   # الفحص والحجز في قفل واحد
            ok, why = self.check(seat_id, strict=strict)
            if not ok:
                return False, why
            self._reserved_day += est
            self._reserved_seat[seat_id] = self._reserved_seat.get(seat_id, 0) + est
        return True, ""

    def release(self, seat_id: str) -> None:
        est = self.estimate()
        with self.lock:
            self._reserved_day = max(0, self._reserved_day - est)
            left = self._reserved_seat.get(seat_id, 0) - est
            if left > 0:
                self._reserved_seat[seat_id] = left
            else:
                self._reserved_seat.pop(seat_id, None)


class Company:
    def __init__(self, cfg, store, db, llm, outputs_dir: Path) -> None:
        self.cfg = cfg
        self.store = store
        self.db = db
        self.llm = llm
        self.outputs_dir = Path(outputs_dir)
        self.outputs_dir.mkdir(parents=True, exist_ok=True)
        self._run_lock = threading.Lock()
        self.budget = Budget(cfg, db)
        lessons_path = Path(getattr(cfg, "lessons_path", "")
                            or (Path(self.outputs_dir).parent / "lessons.json"))
        self.lessons = Lessons(lessons_path)
        self.rate = RateGate(int(getattr(cfg, "rate_per_min", 15) or 15))
        self._touched: set[str] = set()
        self._provider_plan: dict[str, str] = {}
        self._prov_load: dict[str, int] = {}
        self._prov_lock = threading.Lock()
        # بوابة الملفات: كل ملف لوحده + الأمن + المراجعة التكاملية بعد الربط
        self.projects_dir = self.outputs_dir / "projects"
        self.gate = FileGate(cfg, db, llm)
        # عدد المرشحين المطلوب للطلب الحالي (بيتحدد لكل طلب، والافتراضي من الإعدادات)
        self._run_candidates = int(getattr(cfg, "candidates", 3) or 3)

    # ------------------------------------------------------------------ عام
    # ------------------------------------------------------------------ توزيع المزوّدين
    def _provider_plan_for(self, run_id: str) -> dict:
        """خطة توزيع الكراسي على المزوّدين الجاهزين: حمل + كفاءة، وحتمية per run."""
        try:
            steps = self.db.recent_steps(300)
        except Exception:  # noqa: BLE001 - السجل مش ضروري للتوزيع
            steps = []
        plan = plan_providers(self.cfg, SEATS, steps, seed=run_id)
        if plan:
            self._provider_plan = plan
            self._prov_load = {pid: 0 for pid in set(plan.values())}
            # التوزيع بيبان في الصفحة: مزوّد كل كرسي في state.json
            def mutate(state: dict) -> None:
                for seat in state.get("seats", []):
                    pid = plan.get(seat.get("id"))
                    if pid:
                        seat["provider"] = pid
                        seat["provider_status"] = "ready"
                        seat["provider_reason"] = ""
                state["provider_plan"] = plan
                state["provider_plan_at"] = now_iso()
            self.store.update(mutate)
        return plan

    def _task_provider(self, dept: str) -> str:
        """مزوّد واحد للمهمة كلها: الأقل حملًا بين الجاهزين، ويثبت معاها لآخرها."""
        pids = sorted(set((self._provider_plan or {}).values()))
        if not pids:
            return ""
        with self._prov_lock:
            pid = min(pids, key=lambda p: (self._prov_load.get(p, 0), p))
            self._prov_load[pid] = self._prov_load.get(pid, 0) + 1
        return pid

    @staticmethod
    def _on(seat: dict, pid: str) -> dict:
        """نسخة من الكرسي على مزوّد المهمة، من غير ما نلمس الكرسي الأصلي."""
        if not pid or not seat:
            return seat
        return dict(seat, provider=pid, model="")

    def busy(self) -> bool:
        return self._run_lock.locked()

    def start(self, request: str, candidates: int | None = None) -> str:
        request = (request or "").strip()
        if not request:
            raise ValueError("اكتب طلب الأول.")
        if not self._run_lock.acquire(blocking=False):
            raise RuntimeError("الشركة شغالة على مهمة دلوقتي. استنى تخلص.")
        try:
            wanted = int(candidates) if candidates not in (None, "") else int(self.cfg.candidates or 3)
        except (TypeError, ValueError):
            wanted = int(self.cfg.candidates or 3)
        self._run_candidates = max(1, min(MAX_CANDIDATES, wanted))
        run_id = "run-" + datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4]
        try:
            self.db.start_run(run_id, request, self.cfg.mode, self.cfg.model)
            threading.Thread(target=self._guarded, args=(run_id, request), daemon=True).start()
        except Exception:
            self._run_lock.release()   # القفل ما يفضلش مقفول للأبد
            raise
        return run_id

    def start_scan(self) -> str:
        if not self._run_lock.acquire(blocking=False):
            raise RuntimeError("الشركة شغالة على مهمة دلوقتي. استنى تخلص.")
        run_id = "scan-" + datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4]
        try:
            self.db.start_run(run_id, "مسح المحدّث", self.cfg.mode, self.cfg.model)
            threading.Thread(target=self._guarded_scan, args=(run_id,), daemon=True).start()
        except Exception:
            self._run_lock.release()
            raise
        return run_id

    def start_ask(self, ask: dict) -> str:
        """سؤال: مدير المشاريع يوزّعه على الأقسام، أو مدير قسم، أو كرسي واحد يرد لوحده.

        نفس قفل التشغيل ونفس السقوف: السؤال مش بيتخطى الشركة، والشركة مش بتشتغل
        على حاجتين في نفس الوقت.
        """
        question = str((ask or {}).get("question") or "").strip()
        if not question:
            raise ValueError("اكتب السؤال الأول.")
        if not self._run_lock.acquire(blocking=False):
            raise RuntimeError("الشركة شغالة على حاجة دلوقتي. استنى تخلص.")
        run_id = "ask-" + datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4]
        payload = dict(ask or {})
        payload["question"] = question
        try:
            self.db.start_run(run_id, question, self.cfg.mode, self.cfg.model)
            threading.Thread(target=self._guarded_ask, args=(run_id, payload), daemon=True).start()
        except Exception:
            self._run_lock.release()
            raise
        return run_id

    def _guarded_ask(self, run_id: str, ask: dict) -> None:
        from .ask import AskDesk   # الاستيراد جوّه عشان مفيش دورة بين الملفين
        self._touched = set()
        question = str(ask.get("question") or "")
        try:
            result = AskDesk(self).answer(run_id, ask)
            self.db.finish_run(run_id, result.get("status") or "done",
                               int(result.get("tokens") or 0))
        except BudgetHold as exc:
            self._ask_failed(run_id, ask, str(exc))
        except RateLimited as exc:
            self._ask_failed(run_id, ask, str(exc))
        except Exception as exc:  # noqa: BLE001 - أي عطل لازم يظهر لمحمد
            self._ask_failed(run_id, ask, str(exc))
        finally:
            self._run_lock.release()

    def _ask_failed(self, run_id: str, ask: dict, message: str) -> None:
        failed = {"id": run_id, "route": str(ask.get("route") or "manager"),
                  "question": str(ask.get("question") or ""), "status": "failed",
                  "at": now_iso(), "answer": "", "deliverable": "", "error": message,
                  "tokens": 0, "tasks": [], "gaps": [{"title": "السؤال", "reason": message}]}

        def mutate(state: dict) -> None:
            state.setdefault("totals", {})["running"] = False
            state["totals"]["tasks_failed"] = int(state["totals"].get("tasks_failed", 0)) + 1
            state["last_ask"] = failed
            items = state.setdefault("asks", [])
            items.insert(0, failed)
            del items[20:]
        self.store.update(mutate)
        self.store.reset_statuses()
        self._escalate("orchestrator", message, run_id=run_id,
                       task=str(ask.get("question") or "")[:80])
        self.db.finish_run(run_id, "failed", 0, message)
        print(f"[سؤال] فشل: {message}")

    # ------------------------------------------------------------------ تشغيل
    def _guarded(self, run_id: str, request: str) -> None:
        self._touched = set()
        try:
            self._run(run_id, request)
        except BudgetHold as exc:
            self._blocked(run_id, request, str(exc))
        except RateLimited as exc:
            if exc.scope == "day":
                self._blocked(run_id, request, str(exc))
            else:
                self._fail(run_id, request, str(exc))
        except Exception as exc:  # noqa: BLE001 - أي خطأ لازم يظهر لمحمد
            self._fail(run_id, request, str(exc))
        finally:
            self._run_lock.release()

    def _blocked(self, run_id: str, request: str, message: str) -> None:
        """السقف خلص: بنوقف لليوم بدل ما نلف في محاولات بتاكل من الكوتة."""
        def mutate(state: dict) -> None:
            totals = state.setdefault("totals", {})
            totals["running"] = False
            # اللفة اللي وقفها سقف التوكن مش مهمة: مفيش مهمة اتلمست أصلًا.
            # فبتتحسب «وقفة» في عدّاد اللفات (runs_capped)، ومش بتزوّد عدّاد
            # المهام المتوقفة — قبل كده كل وقفة سقف كانت بتزيد «مهام blocked»
            # والمكتب يقول ٢٦ مهمة متوقفة والطابور مفيهوش غير ٥.
            totals["runs_capped"] = int(totals.get("runs_capped", 0)) + 1
            state["company"]["blocked_until"] = "غدًا"
            state["company"]["blocked_reason"] = message
            state["last_run"] = {"id": run_id, "request": request, "status": "capped",
                                 "error": message, "at": now_iso(), "deliverable": ""}
        self.store.update(mutate)
        self.store.reset_statuses()
        self._escalate("orchestrator", message, run_id=run_id,
                       task=request[:80])
        self.db.finish_run(run_id, "capped", 0, message)
        print(f"[سقف] {message}")

    def _guarded_scan(self, run_id: str) -> None:
        self._touched = set()
        try:
            self.store.set_totals(running=True)
            self._updater_round(run_id)
            self.store.set_totals(running=False)
            self._finish_seats()
            self.db.finish_run(run_id, "done", self.db.tokens_today())
        except Exception as exc:  # noqa: BLE001
            self.store.set_totals(running=False)
            self.store.reset_statuses()
            self.db.finish_run(run_id, "failed", 0, str(exc))
            self.store.set_last_run({"id": run_id, "request": "مسح المحدّث", "status": "failed",
                                     "error": str(exc), "at": now_iso()})
        finally:
            self._run_lock.release()


    def _refresh_hr(self) -> dict:
        """نظام الموارد البشرية: تقييم/مكافأة/عقاب/إجازات من السجل، من غير نداءات."""
        metrics = hr_system.score_seats(
            SEATS, self.db.recent_steps(2000), self.db.recent_candidates(1000))
        self._hr_metrics = metrics
        summ = hr_system.summary(metrics)

        def mutate(state: dict) -> None:
            for row in state.get("seats", []):
                m = metrics.get(row.get("id") or "")
                if not m:
                    continue
                row["hr_score"] = m["score"]
                row["hr_tier"] = m["tier"]
                row["hr_chosen"] = m["chosen"]
                row["hr_rejected"] = m["rejected"]
                row["probation"] = m["probation"]
                row["firing_candidate"] = m["firing_flag"]
                row.setdefault("pet", "")
                row.setdefault("partner", "")
                row.setdefault("on_leave_until", "")
                row["gender"] = SEAT_BY_ID.get(row.get("id") or "", {}).get("gender", "")
                if row.get("status") == "on_leave" and not hr_system.on_leave(row):
                    row["status"] = "idle"
                if hr_system.marriage_leave_due(row):
                    # إجازة زواج: أسبوع من تسجيل الشريك، مرة لكل زواج.
                    row["marriage_leave_for"] = str(row.get("partner") or "").strip()
                    row["on_leave_until"] = hr_system.marriage_leave_until()
                    row["status"] = "on_leave"
                elif hr_system.leave_due(m, row.get("leaves_taken", 0)):
                    row["leaves_taken"] = int(row.get("leaves_taken", 0)) + 1
                    row["on_leave_until"] = hr_system.leave_until()
                    row["status"] = "on_leave"
            open_esc = hr_system.open_escalations(state.get("escalations", []))
            state["hr"] = {**summ, "gender_counts": hr_system.gender_counts(SEATS),
                           "escalations_open": open_esc[:20],
                           "escalations_open_count": len(open_esc),
                           "updated_at": now_iso()}
            pay = hr_system.payroll(SEATS, metrics, state.get("attendance") or {})
            state["payroll"] = pay
            pay_by_id = {r["seat_id"]: r for r in pay["rows"]}
            today_rec = (state.get("attendance") or {}).get(now_iso()[:10]) or {}
            self._hr_status = {}
            self._mood_priority = {}
            low_mood = []
            for row in state.get("seats", []):
                sid = row.get("id") or ""
                # نظام المشاعر: مزاج من الأحداث الحقيقية، بيهدى مع الأيام.
                if (SEAT_BY_ID.get(sid) or {}).get("kind") == "agent":
                    prev_at = str(row.get("mood_at") or "")[:10]
                    days = 0
                    if prev_at:
                        try:
                            from datetime import date as _date
                            days = max(0, (_date.today()
                                           - _date.fromisoformat(prev_at)).days)
                        except ValueError:
                            days = 0
                    mood = hr_system.mood_score(
                        metrics.get(sid) or {}, row, pay_by_id.get(sid),
                        previous=row.get("mood"), days_since=days)
                    row.update(mood)
                    row["mood_at"] = now_iso()
                    self._mood_priority[sid] = mood["mood_priority"]
                    if mood["needs_support"]:
                        low_mood.append(sid)
            state["hr"]["mood_distribution"] = hr_system.mood_distribution(
                state.get("seats", []))
            state["hr"]["low_mood"] = low_mood
            self._low_mood = low_mood
            for row in state.get("seats", []):
                sid = row.get("id") or ""
                att = ("حاضر" if sid in (today_rec.get("present") or [])
                       else "إجازة" if sid in (today_rec.get("on_leave") or [])
                       else "غايب" if sid in (today_rec.get("absent") or []) else "")
                line = hr_system.seat_status_line(
                    row, metrics.get(sid), pay_by_id.get(sid), att)
                row["hr_status"] = line
                self._hr_status[sid] = line
            notices = state.setdefault("notices", [])
            if not any(n.get("id") == "hr-bylaws" for n in notices):
                notices.append({"id": "hr-bylaws", "at": now_iso(),
                                "text": hr_system.BYLAWS_ANNOUNCEMENT})
            if not any(n.get("id") == "hr-system-known" for n in notices):
                notices.append({"id": "hr-system-known", "at": now_iso(),
                                "text": "كل موظف بقى فاهم نظام الشركة: "
                                        + hr_system.SYSTEM_SUMMARY})
            if not any(n.get("id") == "hr-marriage-gender" for n in notices):
                notices.append({"id": "hr-marriage-gender", "at": now_iso(),
                                "text": hr_system.MARRIAGE_GENDER_ANNOUNCEMENT})
            if not any(n.get("id") == "hr-escalation" for n in notices):
                notices.append({"id": "hr-escalation", "at": now_iso(),
                                "text": hr_system.ESCALATION_ANNOUNCEMENT})
            if not any(n.get("id") == "hr-emotions" for n in notices):
                notices.append({"id": "hr-emotions", "at": now_iso(),
                                "text": hr_system.EMOTIONS_ANNOUNCEMENT})
            # ڤاولي على الشركة: معرفة وصلاحيات وخط إنتاج/نشر سوشيال.
            state["vowly"] = vowly_pack.vowly_state()
            state["permissions"] = {
                "labels": vowly_pack.PERMISSION_LABELS,
                "mohamed_only": sorted(vowly_pack.MOHAMED_ONLY),
            }
            for row in state.get("seats", []):
                seat = SEAT_BY_ID.get(row.get("id") or "")
                if seat:
                    row["permissions"] = vowly_pack.permissions_for(seat)
            if not any(n.get("id") == "vowly-on-company" for n in notices):
                notices.append({"id": "vowly-on-company", "at": now_iso(),
                                "text": vowly_pack.ANNOUNCEMENT})
        self.store.update(mutate)
        # المحبط بيتصعّد للدعم وتخفيف الحمل، مش للعقاب.
        for sid in getattr(self, "_low_mood", []):
            self._escalate(sid, "مزاج محبط — محتاج دعم وتخفيف حمل "
                                "(مشكلة موارد بشرية)")
        return summ

    def _hr_priority(self, seat_id: str) -> int:
        base = int(getattr(self, "_hr_metrics", {}).get(seat_id, {}).get("priority", 0))
        return base + int(getattr(self, "_mood_priority", {}).get(seat_id, 0))

    def _seat_on_leave(self, seat_id: str) -> bool:
        row = self.store.seat(seat_id) or {}
        return hr_system.on_leave(row)

    def _escalate(self, seat_id: str, problem: str, run_id: str = "",
                  task: str = "") -> dict:
        """أي عطل أو مشكلة ترجع للمسؤول أو المختص وبتتسجل، مش إعادة صامتة.

        التصعيد بيبان في state["escalations"] وفي الإعلانات لحد ما يتحل،
        وبيتعمل تسليم (handoff) من الموظف للمسؤول عنه.
        """
        seat = SEAT_BY_ID.get(seat_id) or {"id": seat_id, "name": seat_id}
        esc = hr_system.make_escalation(
            "esc-" + uuid.uuid4().hex[:8], seat, problem, SEATS,
            MANAGER_BY_DEPT, at=now_iso(), run_id=run_id, task=task)

        def mutate(state: dict) -> None:
            items = state.setdefault("escalations", [])
            # نفس الموظف ونفس المشكلة وهي لسه مفتوحة = تصعيد واحد بس.
            if any(e.get("status") == "open" and e.get("seat_id") == seat_id
                   and e.get("problem") == esc["problem"] for e in items):
                return
            items.insert(0, esc)
            del items[100:]
            notices = state.setdefault("notices", [])
            notices.append({
                "id": esc["id"], "at": esc["at"],
                "text": (f"تصعيد: {esc['seat_name']} عنده مشكلة "
                         f"({esc['problem_type']}) راحت لـ"
                         f"{esc['escalated_to_name']}: {esc['problem'][:120]}")})
            del notices[:-50]
        try:
            self.store.update(mutate)
            self.store.add_handoff(seat_id, esc["escalated_to"],
                                   f"تصعيد: {esc['problem'][:60]}")
        except Exception:  # noqa: BLE001 - تسجيل التصعيد مش يسقط الشغل
            pass
        print(f"[تصعيد] {seat_id} → {esc['escalated_to']}: {esc['problem'][:80]}")
        return esc

    def _resolve_escalations(self, seat_id: str) -> None:
        """الموظف نجح بعد عطل = تصعيداته المفتوحة اتحلت."""
        def mutate(state: dict) -> None:
            for esc in state.get("escalations", []):
                if esc.get("status") == "open" and esc.get("seat_id") == seat_id:
                    esc["status"] = "resolved"
                    esc["resolved_at"] = now_iso()
        try:
            self.store.update(mutate)
        except Exception:  # noqa: BLE001
            pass

    def _run(self, run_id: str, request: str) -> None:
        self.store.set_totals(running=True)
        self._refresh_hr()
        self.store.set_last_run({"id": run_id, "request": request, "status": "running",
                                 "at": now_iso(), "deliverable": ""})
        # ٠) بيانات حقيقية من داتابيز الموقع (قراءة فقط، إجماليات بس).
        #    لو مش متاحة، النص بيقول كده والأرقام المالية تفضل «غير معروف».
        facts = realdata.snapshot()
        print(f"[بيانات] داتابيز الموقع: {facts['status']}")
        brief_request = request + "\n\n" + facts["text"]
        # ٠٫٥) توزيع الكراسي على المزوّدين الجاهزين (حمل + كفاءة) قبل أي شغل
        plan_map = self._provider_plan_for(run_id)
        if plan_map:
            counts = {}
            for pid in plan_map.values():
                counts[pid] = counts.get(pid, 0) + 1
            print(f"[توزيع] {counts}")
        # ١) مدير المشاريع يقسّم الطلب ويحدد قسم كل مهمة
        plan_seat, plan = self._step_pool(
            run_id, PLAN_POOL, "بيخطّط للطلب",
            lambda seat_id: (lambda: agents.orchestrator(self.llm, brief_request)))
        goal = plan["data"]["goal"]
        tasks = plan["data"]["tasks"][: self.cfg.max_tasks]
        self.store.set_seat(plan_seat, last_summary=f"قسّم الطلب لـ {len(tasks)} مهام")

        # ٢) كل مهمة: كام مرشح من نفس القسم بالتوازي، وبعدهم الحكم
        results: list[dict] = []
        updater_block = None
        hr_block = None
        with ThreadPoolExecutor(max_workers=max(1, len(tasks)) + 2) as pool:
            task_futures = [pool.submit(self._task_round, run_id, idx, task, brief_request, plan_seat)
                            for idx, task in enumerate(tasks)]
            updater_future = None
            if self.cfg.updater_every_run:
                self.store.set_seat("updater", status="waiting", task="مستني دوره")
                updater_future = pool.submit(self._updater_round, run_id)
            hr_future = None
            if self.cfg.hr_every_run:
                hr_future = pool.submit(self._hr_round, run_id)
            for future in task_futures:
                results.append(future.result())
            if updater_future is not None:
                try:
                    updater_block = updater_future.result()
                except BudgetHold as exc:
                    updater_block = {"proposals": [], "error": str(exc)}
                except Exception as exc:  # noqa: BLE001 - المحدّث مش يوقف التسليم
                    updater_block = {"proposals": [], "error": str(exc)}
            if hr_future is not None:
                try:
                    hr_block = hr_future.result()
                except BudgetHold as exc:
                    hr_block = {"proposals": [], "error": str(exc)}
                except Exception as exc:  # noqa: BLE001 - التوظيف مش يوقف التسليم
                    hr_block = {"proposals": [], "error": str(exc)}

        # ٣) تجميع التسليم: شجرة فولدرات (جزء لكل مهمة، وملف صغير لكل مسؤولية)،
        #    وبعدها بوابة الملفات: كل ملف لوحده، الأمن، والمراجعة التكاملية بعد الربط.
        project, gate = self._build_and_gate(run_id, request, goal, results)
        deliverable_path, text = self._compose(run_id, request, goal, results, updater_block,
                                               hr_block, facts, project, gate)
        total_tokens = sum(int(s["tokens"] or 0) for s in self.db.run_steps(run_id))

        # التسليم اللي البوابة منعته ما بيتقفلش «خلّص»: حالته blocked، وسبب المنع
        # بيتكتب في التسليم وفي tasks.json وفي سطر الحركة اللي المكتب بيوريه.
        gate_status = str((gate or {}).get("status") or "")
        # revise = المراجعة قالت محتاج شغل، فالتسليم مش خلّص. «مؤجل» بقى مش مانع:
        # الملف اللي ما اتقيمش بيتكتب في التسليم كتحذير، والتسليم بيمشي.
        blocked = gate_status in ("block", "error", "revise") or \
            any(r.get("verdict") == "revise" for r in results)
        revise_rounds = int((gate or {}).get("revise_rounds") or 0)
        still_revise = str(gate_status) == "revise"
        # جولات التعديل خلصت والبوابة لسه رافضة: مش blocked ساكت — needs_human
        # بسبب مكتوب، والتسليم فيه التفاصيل.
        run_status = ("needs_human" if (blocked and still_revise and revise_rounds >= REVISE_ROUNDS)
                      else "blocked" if blocked else "done")
        block_reason = self._gate_reason(gate)

        def done(state: dict) -> None:
            state.setdefault("totals", {})
            state["company"].pop("blocked_until", None)
            state["company"].pop("blocked_reason", None)
            state["totals"]["running"] = False
            if blocked:
                state["totals"]["tasks_blocked"] = int(state["totals"].get("tasks_blocked", 0)) + 1
            else:
                state["totals"]["tasks_done"] = int(state["totals"].get("tasks_done", 0)) + 1
            state["last_run"] = {
                "id": run_id, "request": request, "goal": goal, "status": run_status,
                "at": now_iso(), "deliverable": deliverable_path.name, "tokens": total_tokens,
                "candidates": int(self._run_candidates),
                "plan": tasks,
                "project": self._project_summary(project, gate),
                "tasks": [{"title": r["title"], "dept": r["dept"], "verdict": r["verdict"],
                           "score": r["score"], "decision": r["decision"],
                           "winner": r["winner"], "reason": r["reason"],
                           "manager": r.get("manager", ""),
                           "unsourced": int(r.get("unsourced") or 0),
                           "count": len(r["candidates"]),
                           "candidates": [{"seat_id": c["seat_id"], "seat_name": c["seat_name"],
                                           "role": c["role"], "score": c["score"],
                                           "chosen": c["chosen"]} for c in r["candidates"]]}
                          for r in results],
            }
            if blocked:
                state["last_run"]["blocked_kind"] = ("needs_human"
                                                     if run_status == "needs_human" else "gate")
                state["last_run"]["revise_rounds"] = revise_rounds
                state["last_run"]["blocked_reason"] = block_reason
                state["last_run"]["gate"] = state["last_run"]["project"]
        if blocked:
            who = "security" if ((gate or {}).get("security") or {}).get("verdict") == "block" \
                else "reviewer"
            self.store.add_handoff(who, "mohamed", f"تسليم موقوف: {block_reason}"[:90])
            self._escalate(who, f"تسليم موقوف على البوابة: {block_reason}",
                           run_id=run_id, task=request[:80])
        else:
            self.store.add_handoff("reviewer", "mohamed", "التسليم جاهز")
        self.store.update(done)
        self.db.finish_run(run_id, run_status, total_tokens)
        self._finish_seats()

    def _fail(self, run_id: str, request: str, message: str) -> None:
        def mutate(state: dict) -> None:
            totals = state.setdefault("totals", {})
            totals["running"] = False
            totals["tasks_failed"] = int(totals.get("tasks_failed", 0)) + 1
            state["last_run"] = {"id": run_id, "request": request, "status": "failed",
                                 "error": message, "at": now_iso(), "deliverable": ""}
        self.store.update(mutate)
        self.store.reset_statuses()
        self._escalate("orchestrator", message, run_id=run_id,
                       task=request[:80])
        self.db.finish_run(run_id, "failed", 0, message)
        print(f"[فشل] {message}")

    # ------------------------------------------------------------------ بوابة الملفات
    def _gate_step(self, run_id: str):
        """بتحوّل سقف التوكن إلى «مؤجل» في البوابة بدل ما تسقط المشروع كله."""
        def step(pool, label, make_fn, task_key=""):
            try:
                return self._step_pool(run_id, pool, label, make_fn, task_key)
            except BudgetHold as exc:
                raise GateSkipped(str(exc)) from exc
        return step

    def _build_and_gate(self, run_id: str, request: str, goal: str,
                        results: list[dict]) -> tuple[dict | None, dict]:
        """شجرة الفولدرات + بوابة الملفات. عطل في البوابة يظهر في التسليم، ميسقطش الشركة."""
        project: dict | None = None
        # كل مرحلة لوحدها: عطل في الشجرة أو في البوابة بيتكتب بمرحلته وبـtraceback،
        # وعطل في حلقة التعديل ما بيرميش نتيجة البوابة اللي اشتغلت فعلًا.
        try:
            project = parts.build_project(
                self.projects_dir, run_id, request, goal,
                [{"title": r["title"], "dept": r["dept"],
                  "owner": SEAT_BY_ID.get(r.get("manager") or "", {}).get("name", ""),
                  "text": r["text"]} for r in results])
        except Exception as exc:  # noqa: BLE001
            return project, self._gate_error("الشجرة", exc)

        try:
            # المراجعة التكاملية بتتخطى هنا وبتتعمل مرة واحدة بعد آخر جولة تعديل:
            # كانت بتتنادى مع كل جولة، فبتاكل توكن كرسي كامل على نفس الملفات.
            gate = self.gate.run(project, request, goal, self._gate_step(run_id),
                                 run_id=run_id, integrate=False)
        except Exception as exc:  # noqa: BLE001
            return project, self._gate_error("بوابة الملفات", exc)

        print(f"[بوابة] {gate['status']}: {gate['files_total']} ملف، أمن "
              f"{gate['security']['verdict']}، تكامل {(gate.get('integration') or {}).get('verdict')}")
        # لو البوابة رفضت: الفريق يعدّل الملفات المرفوضة بس ويعيد المراجعة،
        # لحد REVISE_ROUNDS جولات. مفيش تعديل للتسليم كله من الأول.
        try:
            project, gate = self._revise_loop(run_id, request, goal, project, gate)
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            print(f"[بوابة] حلقة التعديل وقفت: {exc}")
            gate = dict(gate)
            gate["revise_error"] = f"{type(exc).__name__}: {exc}"[:300]
        # آخر خطوة دايمًا: مراجعة تكاملية واحدة على الملفات النهائية بعد كل الجولات.
        gate = self._final_integration(run_id, request, goal, project, gate)
        return project, gate

    def _gate_error(self, stage: str, exc: Exception) -> dict:
        """بوابة ما اشتغلتش: السبب بيتكتب بمرحلته، والتسليم بيتعلّم إنه غير مفحوص."""
        traceback.print_exc()
        message = f"{stage}: {type(exc).__name__}: {exc}"[:400]
        print(f"[بوابة] ما اشتغلتش — {message}")
        return {
            "status": "error", "message": message, "files_total": 0, "files_pass": 0,
            "files_revise": 0, "files_block": 0, "deferred": 0, "structure": [],
            "files": [],
            "integration": {"verdict": "deferred", "score": 0, "gaps": [],
                            "notes": f"بوابة الملفات ما اشتغلتش — {message}"},
            "security": {"verdict": "unknown", "counts": {},
                         "decision": {"verdict": "unknown",
                                      "note": f"مسؤول الأمان ما فحصش — {message}"}},
        }

    # ------------------------------------------------------------------ حلقة التعديل
    def _revise_loop(self, run_id: str, request: str, goal: str,
                     project: dict | None, gate: dict) -> tuple[dict | None, dict]:
        """تعديل المرفوض وإعادة المراجعة، لحد REVISE_ROUNDS جولات.

        كل جولة بتعدّل الملفات اللي البوابة رفضتها بس (مش التسليم كله)، وبتسجل
        مين اتعدل وليه. بعد آخر جولة لو لسه revise، السبب بيتكتب بالتفصيل في
        البوابة والتسليم، والحالة تبقى needs_human.
        """
        rounds = 0
        log: list[dict] = []
        if not project:
            return project, gate
        while (str((gate or {}).get("status") or "") == "revise"
               or int((gate or {}).get("deferred") or 0)) and rounds < REVISE_ROUNDS:
            rejected = [f for f in (gate.get("files") or [])
                        if str(f.get("verdict") or "") == "revise"]
            if not rejected and not int((gate or {}).get("deferred") or 0):
                break
            if not rejected:
                # مفيش ملف مرفوض: اللي فاضل مؤجل (المراجعة ما حكمتش عليه)، فبنعيد
                # المراجعة من غير ما نعدّل حاجة — مش هنكتب ملف من غير ملاحظات.
                rounds += 1
                log.append({"round": rounds, "rejected": [],
                            "deferred": list(gate.get("deferred_paths") or []),
                            "rewritten": 0,
                            "notes": ["إعادة مراجعة للمؤجل بس"]})
                print(f"[بوابة] جولة {rounds}: مفيش مرفوض — إعادة مراجعة "
                      f"{int(gate.get('deferred') or 0)} ملف مؤجل")
                gate = self.gate.run(project, request, goal, self._gate_step(run_id),
                                     run_id=run_id, integrate=False)
                print(f"[بوابة] بعد الجولة {rounds}: {gate['status']} — pass "
                      f"{gate['files_pass']} · revise {gate['files_revise']} · "
                      f"مؤجل {int(gate.get('deferred') or 0)}")
                continue
            rounds += 1
            fixed, notes = self._rewrite_files(run_id, project, rejected, request, rounds)
            log.append({"round": rounds,
                        "rejected": [str(f.get("path") or "") for f in rejected],
                        "rewritten": fixed, "notes": notes})
            print(f"[بوابة] جولة تعديل {rounds}: {len(rejected)} ملف مرفوض — اتعدل {fixed}")
            if not fixed:
                break
            parts.refresh(project)
            gate = self.gate.run(project, request, goal, self._gate_step(run_id),
                                 run_id=run_id, integrate=False)
            print(f"[بوابة] بعد الجولة {rounds}: {gate['status']} — pass {gate['files_pass']}"
                  f" · revise {gate['files_revise']} · block {gate['files_block']}")
        gate["revise_rounds"] = rounds
        gate["revise_log"] = log
        return project, gate

    def _final_integration(self, run_id: str, request: str, goal: str,
                           project: dict | None, gate: dict) -> dict:
        """المراجعة التكاملية مرة واحدة على الملفات بعد آخر جولة تعديل."""
        if not project or str((gate or {}).get("status") or "") == "error":
            return gate
        try:
            return self.gate.apply_integration(gate, project, request, goal,
                                               self._gate_step(run_id), run_id=run_id)
        except Exception as exc:  # noqa: BLE001 - المراجعة ما تسقّطش الشركة
            traceback.print_exc()
            gate = dict(gate or {})
            gate["integration"] = {"verdict": "deferred", "score": 0, "gaps": [],
                                   "notes": f"المراجعة التكاملية وقفت: {exc}"[:300]}
            gate["integration_error"] = f"{type(exc).__name__}: {exc}"[:300]
            print(f"[بوابة] المراجعة التكاملية وقفت: {exc}")
            return gate

    def _rewrite_files(self, run_id: str, project: dict, rejected: list[dict],
                       request: str, round_no: int) -> tuple[int, list[str]]:
        """بيكتب من جديد الملفات المرفوضة بس، بنفس قسم الجزء لو فيه كرسي فاضي."""
        fixed = 0
        notes: list[str] = []
        by_path = {}
        for part in project.get("parts") or []:
            for item in part.get("files") or []:
                by_path[str(item.get("path") or "")] = (part, item)
        for row in rejected:
            path = str(row.get("path") or "")
            hit = by_path.get(path)
            if not hit:
                notes.append(f"{path}: الملف مش في الشجرة")
                continue
            part, item = hit
            try:
                body = Path(item["abs"]).read_text(encoding="utf-8")
            except OSError as exc:
                notes.append(f"{path}: مش قادر أقرا الملف ({exc})")
                continue
            dept = str(part.get("dept") or "")
            pool = [s["id"] for s in SEATS if s["kind"] == "agent"
                    and s.get("hired", True) and (not dept or s.get("dept") == dept)]
            if not pool:
                pool = [s["id"] for s in SEATS if s["kind"] == "agent" and s.get("hired", True)]
            seat_id, _why = self._pick_seat(pool) if pool else (None, "")
            if not seat_id:
                notes.append(f"{path}: مفيش كرسي فاضي يعدّل")
                break
            seat = self.store.seat(seat_id)
            why = self._file_notes(row)
            brief = (
                "عدّل الملف ده بس، مش التسليم كله. مسموح تغيّر اللي البوابة رفضته بس، "
                "وسيب أي حاجة عدّت زي ما هي.\n"
                f"مسار الملف: {path}\n"
                f"سبب الرفض من البوابة: {why}\n"
                f"الطلب الأصلي: {request[:600]}\n"
                f"نص الملف الحالي:\n{body[:4000]}\n\n"
                "رجّع نص الملف كامل بعد التعديل بس، من غير أي كلام قبله أو بعده، "
                "ومن غير علامات كود.")
            try:
                res = self._step(run_id, seat_id,
                                 f"تعديل ملف (جولة {round_no}): {item.get('name') or path}",
                                 lambda: agents.specialist(self.llm, seat, brief, request, 1),
                                 str(part.get("id") or ""))
            except BudgetHold:
                notes.append(f"{path}: سقف التوكن وقف التعديل")
                break
            except Exception as exc:  # noqa: BLE001 - تعديل ملف ما يسقطش المشروع
                notes.append(f"{path}: {exc}")
                continue
            text = str((res.get("data") or {}).get("text") or res.get("raw") or "").strip()
            if text.startswith("```"):
                text = text.split("\n", 1)[-1]
            if text.endswith("```"):
                text = text.rsplit("```", 1)[0]
            text = text.strip()
            if len(text) < 20:
                notes.append(f"{path}: التعديل رجع فاضي")
                continue
            Path(item["abs"]).write_text(text + "\n", encoding="utf-8")
            item["lines"] = len(text.splitlines())
            fixed += 1
        return fixed, notes

    @staticmethod
    def _file_notes(row: dict) -> str:
        """سبب رفض الملف في سطر واحد مقروء: أرقام، ادعاءات، وعيون المراجعة."""
        bits: list[str] = []

        def as_text(val) -> str:
            # القيمة ممكن تكون عدد أو قايمة أو نص — كلها بتتحول لنص من غير ما تقع
            if isinstance(val, str):
                return val
            if isinstance(val, (list, tuple, set)):
                return ", ".join(str(v) for v in val)
            return str(val)

        for key, label in (("numbers", "أرقام بلا مصدر"), ("claims", "ادعاءات بلا مصدر")):
            val = row.get(key)
            if val:
                bits.append(f"{label}: {as_text(val)[:200]}")
        lens = row.get("lenses") or {}
        for key in ("reality", "evidence"):
            part = lens.get(key) or {}
            if str(part.get("verdict") or "") == "revise":
                notes = part.get("notes") or part.get("items") or part.get("gaps") or ""
                bits.append(f"{key}: {str(notes)[:200]}")
        return " | ".join(bits) or "المراجعة طلبت تعديل"

    @staticmethod
    def _gate_reason(gate: dict | None) -> str:
        """سبب منع التسليم في سطر: للمهمة وللتسليم وللمكتب."""
        gate = gate or {}
        if gate.get("message"):
            return f"بوابة الملفات ما اشتغلتش: {gate['message']}"[:300]
        if gate.get("status") not in ("block", "error", "revise"):
            return "بوابة الجودة قالت التسليم محتاج شغل (درجة أو أرقام/ادعاءات بلا مصدر)."
        if gate.get("status") == "deferred":
            return ("مراجعة الجودة مؤجلة: كراسي الجودة على سقف التوكن، "
                    "فالتسليم ما اتراجعش ومش هيتقفل خلّص.")
        if gate.get("status") == "revise":
            return (f"بوابة الملفات قالت محتاج شغل: {int(gate.get('files_revise') or 0)} ملف "
                    "محتاج تعديل أو التكامل محتاج شغل.")
        decision = str(((gate.get("security") or {}).get("decision") or {}).get("note") or "")
        files_block = int(gate.get("files_block") or 0)
        if files_block:
            return f"{files_block} ملف موقوف على البوابة. {decision}".strip()[:300]
        structure = (gate.get("structure") or [])
        if structure:
            return f"مخالفة في الشجرة: {structure[0]}"[:300]
        return (decision or "التسليم موقوف على البوابة")[:300]

    @staticmethod
    def _project_summary(project: dict | None, gate: dict) -> dict:
        """ملخص الشجرة والبوابة للمكتب: أرقام بس، من غير نص."""
        if not project:
            return {}
        integration = gate.get("integration") or {}
        security_ = gate.get("security") or {}
        return {
            "dir": f"projects/{project['id']}",
            "parts": len(project["parts"]),
            "files": sum(len(p["files"]) for p in project["parts"]),
            "gate": gate.get("status", ""),
            "files_pass": gate.get("files_pass", 0),
            "files_revise": gate.get("files_revise", 0),
            "files_block": gate.get("files_block", 0),
            "deferred": gate.get("deferred", 0),
            "security": security_.get("verdict", ""),
            "integration": integration.get("verdict", ""),
        }

    # ------------------------------------------------------------------ خطوات
    def _pick_seat(self, pool) -> tuple[str | None, str]:
        """أول كرسي في المجموعة سقفه اليومي لسه سامح. لو كلهم خلصوا، الشغل يستنى."""
        why = ""
        for seat_id in pool:
            ok, reason = self.budget.check(seat_id, strict=False)
            if ok:
                return seat_id, ""
            why = reason
        return None, why or "مفيش كرسي فاضي في ميزانية اليوم."

    def _seat_room(self, seat_id: str) -> int | None:
        """باقي سقف التوكن للكرسي النهاردة — بيتحسب قبل النداء مش بعده."""
        cap = int(getattr(self.cfg, "per_agent_cap", 0) or 0)
        if not cap:
            return None
        return max(0, cap - self.db.tokens_today(seat_id))

    def _step_pool(self, run_id: str, pool, label: str, make_fn, task_key: str = ""):
        """خطوة إشراف (تخطيط أو حكم): بتاخد أول كرسي فاضي، ولو اتزحم بين اتنين بتجرّب اللي بعده."""
        why = ""
        for seat_id in pool:
            ok, reason = self.budget.check(seat_id, strict=False)
            if not ok:
                why = reason
                continue
            try:
                result = self._step(run_id, seat_id, label, make_fn(seat_id), task_key=task_key,
                                    strict_budget=False)
                return seat_id, result
            except BudgetHold as exc:
                why = str(exc)
                continue
            except Exception as exc:  # noqa: BLE001
                # عطل كرسي إشراف: اتصعّد للمسؤول في _step، والمحاولة الجاية
                # تروح للكرسي المسؤول اللي بعده في القائمة بدل ما تقف.
                why = str(exc)
                continue
        raise BudgetHold(why or "مفيش كرسي فاضي في ميزانية اليوم.")

    def _step(self, run_id: str, seat_id: str, label: str, fn, task_key: str = "",
              allow_hold: bool = False, strict_budget: bool = True):
        seat = self.store.seat(seat_id)
        ok, why = self.budget.reserve(seat_id, strict=strict_budget)
        if not ok and not allow_hold:
            raise BudgetHold(why)
        reserved = ok
        try:
            return self._step_inner(run_id, seat_id, seat, label, fn, task_key)
        finally:
            if reserved:
                self.budget.release(seat_id)

    def _step_inner(self, run_id: str, seat_id: str, seat: dict, label: str, fn,
                    task_key: str = ""):
        self._touched.add(seat_id)
        if not self.cfg.dry_run:
            self.rate.wait()   # ١٥ طلب/دقيقة بحد أقصى
        self.store.set_seat(seat_id, status="working", task=label)
        step_id = "step-" + uuid.uuid4().hex[:10]
        self.db.add_step(step_id, run_id, seat_id, seat["name"], seat["role"], label, task_key)
        try:
            result = fn()
        except Exception as exc:  # noqa: BLE001
            self.db.finish_step(step_id, f"خطأ: {exc}", 0, 0, self.cfg.mode, status="failed")
            self.store.set_seat(seat_id, status="idle", task="", last_summary=f"وقف: {exc}"[:120])
            # العطل يرجع للمسؤول أو المختص وبيتسجل — مش إعادة صامتة.
            self._escalate(seat_id, str(exc), run_id=run_id, task=label)
            raise
        self._resolve_escalations(seat_id)
        usage = result.get("usage") or {}
        self.db.finish_step(step_id, result.get("raw", ""), usage.get("in", 0), usage.get("out", 0),
                            usage.get("mode", self.cfg.mode), model=usage.get("model", ""))
        self.store.add_tokens(seat_id, int(usage.get("in", 0)) + int(usage.get("out", 0)))
        if result.get("summary"):
            self.store.set_seat(seat_id, last_summary=str(result["summary"])[:160])
        return result

    # ------------------------------------------------------------------ مهمة واحدة
    def _candidate_seats(self, dept: str, count: int, seed: str = "") -> list[dict]:
        """موظفين التخصص: نفس القسم الأول، وبعدين أقرب الأقسام، من غير تكرار.

        البداية بتلف مع كل تشغيل، فكل موظفين القسم بياخدوا شغل مع الوقت،
        ومحدش بيحرق سقفه لوحده.
        """
        pool = [s for s in SEATS if s["kind"] == "agent" and s.get("hired", True)
                and not s.get("manager")
                and (s.get("fn") or "specialist") == "specialist"
                and self._seat_ready(s)]
        order = [dept, "design", "engineering", "marketing", "media", "qa", "research",
                 "management", "sales", "support", "finance", "product"]
        same = [s for s in pool if s["dept"] == dept]
        if same and seed:
            offset = int(hashlib.md5((seed + dept).encode("utf-8")).hexdigest(), 16) % len(same)
            same = same[offset:] + same[:offset]
        ordered = same + [s for key in order if key != dept for s in pool if s["dept"] == key]
        ordered += [s for s in pool if s not in ordered]
        # مكافأة/عقاب: النجم الأول والمراقب آخر واحد، والإجازة بتتخطى
        # إلا لو الكل في إجازة فالشغل ما يقفش.
        awake = [s for s in ordered if not self._seat_on_leave(s["id"])]
        if awake:
            ordered = awake
        rank = {key: i for i, key in enumerate(order)}
        ordered.sort(key=lambda s: (rank.get(s["dept"], 99) if s["dept"] != dept else -1,
                                    -self._hr_priority(s["id"])))
        picked: list[dict] = []
        for seat in ordered:
            if seat["id"] in {p["id"] for p in picked}:
                continue
            picked.append(seat)
            if len(picked) >= count:
                break
        return picked

    def _seat_ready(self, seat: dict) -> bool:
        """الكرسي جاهز يشتغل؟ الكرسي المربوط بمزود من غير مفتاح بيقف، مش بيسقط الشغل."""
        if self.cfg.dry_run:
            return True
        return seat_binding(self.cfg, seat)["status"] == "ready"

    def _candidate(self, run_id: str, seat: dict, task: dict, request: str, variant: int,
                   brief: str | None = None) -> dict | None:
        """مرشح واحد. لو سقفه اليومي خلص بيتخطى وبيتسجل، مش بيوقف المهمة."""
        binding = seat_binding(self.cfg, seat)
        if not self.cfg.dry_run and binding["status"] != "ready":
            cid = "cand-" + uuid.uuid4().hex[:8]
            self.db.add_candidate(cid, run_id, task["title"], seat["id"], seat["name"],
                                  seat["role"], "", 0, self.cfg.mode, status="skipped")
            self.db.score_candidate(cid, 0, False,
                                    (f"محتاج مفتاح ({binding['provider']}): {binding['reason']}")[:200])
            self._escalate(seat["id"],
                           f"محتاج مفتاح ({binding['provider']}): {binding['reason']}",
                           run_id=run_id, task=task["title"])
            return None
        ok, why = self.budget.check(seat["id"])
        if not ok:
            cid = "cand-" + uuid.uuid4().hex[:8]
            self.db.add_candidate(cid, run_id, task["title"], seat["id"], seat["name"],
                                  seat["role"], "", 0, self.cfg.mode, status="skipped")
            self.db.score_candidate(cid, 0, False, why[:200])
            self._escalate(seat["id"], why, run_id=run_id, task=task["title"])
            return None
        result = self._step(
            run_id, seat["id"], f"مرشح {variant}: {task['title']}",
            lambda: agents.specialist(
                self.llm,
                dict(seat, hr_status=getattr(self, "_hr_status", {}).get(seat["id"], "")),
                brief or task["brief"], request, variant,
                                      lessons=self.lessons),
            task_key=task["title"])
        text = result["data"]["text"]
        usage = result.get("usage") or {}
        tokens = int(usage.get("in", 0)) + int(usage.get("out", 0))
        cid = "cand-" + uuid.uuid4().hex[:8]
        self.db.add_candidate(cid, run_id, task["title"], seat["id"], seat["name"], seat["role"],
                              text, tokens, usage.get("mode", self.cfg.mode))
        return {"id": cid, "seat_id": seat["id"], "seat_name": seat["name"], "role": seat["role"],
                "text": text, "score": 0, "chosen": False}

    def _judge_step(self, seat_id: str, request: str, title: str,
                    candidates: list[dict], dept: str) -> dict:
        """الحكم بسقف توكن الكرسي: النداء بيتقصّر ليدخل في السقف، ولو مش كفاية ننتقل لكرسي تاني."""
        room = self._seat_room(seat_id)
        if room is not None and room < 700:
            raise BudgetHold(f"سقف توكن الحكم ({room}) مش كفاية لمراجعة {len(candidates)} مرشحين.")
        return agents.judge(self.llm, request, title, candidates, dept, max_tokens=room)

    def _task_round(self, run_id: str, idx: int, task: dict, request: str,
                    plan_seat: str = "orchestrator") -> dict:
        title = task["title"]
        dept = task.get("dept") or "marketing"
        try:
            asked = int(task.get("candidates") or self._run_candidates or self.cfg.candidates or 3)
        except (TypeError, ValueError):
            asked = int(self.cfg.candidates or 3)
        count = max(1, min(MAX_CANDIDATES, asked))

        # ١) مدير القسم يستلم المهمة ويوزّعها على موظفينه.
        #    الموظف ميعرفش غير قسمه، فالتوزيع بيحصل جوّه القسم وبس.
        tpid = self._task_provider(dept)   # مزوّد المهمة: واحد لكل المهمة
        dept_mgr = MANAGER_BY_DEPT.get(dept) or "orchestrator"
        if dept_mgr == "instinct" or SEAT_BY_ID.get(dept_mgr, {}).get("kind") != "agent":
            dept_mgr = "orchestrator"   # الإدارة مديرها بشري: الشغل بيمرّ من مدير المشاريع
        employees = [s for s in SEATS if s["dept"] == dept and s.get("kind") == "agent"
                     and s.get("hired", True) and not s.get("manager")
                     and (s.get("fn") or "specialist") == "specialist"]
        if not employees:
            # قسم من غير متخصصين (الإدارة): مدير القسم الوكيل بيشتغل بنفسه،
            # مش بنوزّع على قسم تاني في صمت ولا على كرسي بشري.
            mgr_row = SEAT_BY_ID.get(dept_mgr) or {}
            employees = [mgr_row] if mgr_row.get("kind") == "agent" else [
                s for s in SEATS if s.get("kind") == "agent"
                and s.get("hired", True) and not s.get("manager")
                and (s.get("fn") or "specialist") == "specialist"]
        if count == 1 and employees:
            # خطة تقليل التوكن: مرشح واحد = توزيع حتمي من غير نداء مدير.
            # بنختار أقرب موظف لكلمات المهمة في دوره وشغله.
            words = set((title + " " + str(task.get("brief") or "")).split())
            awake = [e for e in employees if not self._seat_on_leave(e["id"])]
            pool_emp = awake or employees
            # تدوير حقيقي: اللي اشتغل في اللفة دي أو صرف كتير النهاردة
            # بيتراجع، عشان الشغل يتوزع على الـ٥٦ مش نفس الكام كرسي.
            best = max(pool_emp, key=lambda e: (
                len(words & set((str(e.get("role") or "") + " " +
                                 str(e.get("duty") or "")).split())) * 10
                + self._hr_priority(e["id"])
                - (1000 if e["id"] in self._touched else 0)
                - min(50, self.db.tokens_today(e["id"]) // 1000)))
            mgr_seat = dept_mgr
            assignments = [{"seat_id": best["id"],
                            "brief": str(task.get("brief") or title)[:800]}]
        else:
            mgr_seat, dist = self._step_pool(
                run_id, (dept_mgr,), f"يوزّع شغل القسم: {title}",
                lambda seat_id: (lambda: agents.dept_manager(
                    self.llm, self._on(SEAT_BY_ID[dept_mgr], tpid), task, request, employees, count)),
                task_key=title)
            assignments = dist["data"]["assignments"]
        self.store.add_handoff(plan_seat, mgr_seat, title)

        # ٢) الموظفين بيشتغلوا على البريف اللي جالهم من مديرهم
        by_id = {s["id"]: s for s in SEATS}
        pool_seats: list[tuple[dict, str]] = []
        for item in assignments:
            seat = by_id.get(item["seat_id"])
            if not seat or len(pool_seats) >= count:
                continue
            ok, _ = self.budget.check(seat["id"])
            if ok:
                pool_seats.append((self._on(seat, tpid), item["brief"]))
        # لو القسم كله على السقف، بنكمّل من أقرب الأقسام بدل ما المهمة تقف
        if len(pool_seats) < count:
            have = {s["id"] for s, _ in pool_seats}
            for seat in self._candidate_seats(dept, len(SEATS), seed=run_id):
                if len(pool_seats) >= count:
                    break
                if seat["id"] in have:
                    continue
                ok, _ = self.budget.check(seat["id"])
                if ok:
                    pool_seats.append((self._on(seat, tpid), task["brief"]))
        for seat, _brief in pool_seats:
            self.store.add_handoff(mgr_seat, seat["id"], title)

        candidates: list[dict] = []
        if pool_seats:
            # المرشحين ورا بعض مش مع بعض: سقف الطبقة المجانية ١٥ طلب في الدقيقة،
            # والتزامن هو اللي كان بيخلي الشركة تخبط 429 من أول ثانية.
            # الفاصل بين النداءات نفسه في company/llm.py (_pace).
            with ThreadPoolExecutor(max_workers=1) as pool:
                futures = [(seat, brief, pool.submit(
                    self._candidate, run_id, seat, task, request, i + 1, brief))
                    for i, (seat, brief) in enumerate(pool_seats)]
                for seat, brief, future in futures:
                    try:
                        item = future.result()
                    except Exception as exc:  # noqa: BLE001
                        # عطل الموظف اتصعّد للمسؤول/المختص في _step؛
                        # المحاولة الجاية تروح للمختص نفسه بدل إعادة صامتة.
                        item = None
                        esc = hr_system.make_escalation(
                            "route", seat, str(exc), SEATS, MANAGER_BY_DEPT)
                        # قاعدة محمد: اللي رصيده خلصان يدخل موظف مكانه.
                        # البديل: المختص المتصعّد له الأول، وبعده أي موظف
                        # مؤهل من نفس القسم/أقرب قسم، على مزود شغال مش
                        # مزود المهمة الواقع — والمهمة ما تستناش لبكرة.
                        tried = {s["id"] for s, _ in pool_seats}
                        substitutes = []
                        specialist = SEAT_BY_ID.get(esc["escalated_to"]) or {}
                        if specialist:
                            substitutes.append(specialist)
                        substitutes += self._candidate_seats(dept, len(SEATS),
                                                             seed=run_id)
                        for sub in substitutes:
                            if item is not None:
                                break
                            if (sub.get("kind") != "agent" or sub.get("manager")
                                    or sub["id"] in tried
                                    or not self.budget.check(sub["id"])[0]):
                                continue
                            tried.add(sub["id"])
                            pid = (self._provider_plan or {}).get(sub["id"]) or ""
                            if not pid or pid == tpid or provider_failing(pid):
                                pid = next((c for c in ("inferway", "gemini",
                                                        "freemodel", "groq")
                                            if c != tpid
                                            and not provider_failing(c)), "")
                            try:
                                item = self._candidate(
                                    run_id, self._on(sub, pid), task, request,
                                    len(candidates) + 1, brief)
                            except Exception:  # noqa: BLE001 - جرّب البديل اللي بعده
                                item = None
                                continue
                            if item is not None:
                                self.store.add_handoff(
                                    seat["id"], sub["id"],
                                    f"بديل مكان {seat.get('name', seat['id'])} "
                                    f"في «{title}» — قاعدة: اللي رصيده خلصان "
                                    "يدخل موظف مكانه")
                                self._escalate(
                                    sub["id"],
                                    f"دخل بديل مكان {seat.get('name', seat['id'])} "
                                    f"في «{title}» بعد ما مزوده وقف، والمهمة "
                                    "كمّلت من غير ما تستنى.",
                                    run_id=run_id, task=title)
                    if item:
                        candidates.append(item)
        if not candidates:
            self._escalate(dept_mgr,
                           f"مهمة موقوفة: مفيش موظف فاضي يشتغل على «{title}»",
                           run_id=run_id, task=title)
            raise BudgetHold(f"كل المرشحين وبدلائهم وقعوا في «{title}» "
                             "(مزود/رصيد أو ميزانية) — اتصعّدت بدل ما تستنى في صمت.")

        if len(candidates) == 1:
            # مرشح واحد: مفيش حكم بين مرشحين. بوابات الأرقام/الادعاءات تحت
            # وبوابة الملفات على التسليم الأخير هي مراجعة الجودة الوحيدة.
            judge_seat = "reviewer"
            data = {"scores": [8], "decision": "pick", "winner": 1,
                    "reason": "مرشح واحد — المراجعة على التسليم الأخير بس.",
                    "merged_title": "", "merged_body": ""}
        else:
            judge_seat, judged = self._step_pool(
                run_id, JUDGE_POOL, f"يحكم على مرشحي: {title}",
                lambda seat_id: (lambda: self._judge_step(seat_id, request, title, candidates, dept)),
                task_key=title)
            data = judged["data"]
        self.store.add_handoff(pool_seats[0][0]["id"], judge_seat, f"حكم على: {title}")
        scores = data["scores"]
        decision = data["decision"]
        winner = data["winner"]
        reason = data["reason"]

        # بوابة الأرقام: رقم من غير لينك مصدر (أو مش من كلام المالك) بيتشال،
        # والمرشح اللي فيه أرقام كده بيرجع صفر مهما كان شكل التسليم حلو.
        allowed = [request]   # البريف والعنوان كلام موديل، مش مصدر أرقام
        dirty: list[str] = []
        for cand in candidates:
            res = audit(cand.get("text") or "", allowed)
            claims = audit_claims(res["text"], allowed)
            cand["clean_text"] = claims["text"]
            cand["unsourced"] = res["count"]
            cand["claims"] = claims["count"]
            cand["removed"] = (res["removed"] + claims["removed"])[:6]
            if res["count"]:
                dirty.append(f"{cand['seat_name']}: {res['count']} رقم بلا مصدر")
            if claims["count"]:
                dirty.append(f"{cand['seat_name']}: {claims['count']} ادعاء بلا مصدر")

        for position, cand in enumerate(candidates):
            score = scores[position] if position < len(scores) else 0
            if cand.get("unsourced") or cand.get("claims"):
                score = 0
            cand["score"] = score
        if dirty:
            reason = (reason + " | بوابات التحقق: " + "، ".join(dirty)).strip()
            # لو فيه مرشح نضيف، بنقدّم النضيف على اللي فيه أرقام أو ادعاءات مخترعة
            clean = [i for i, c in enumerate(candidates)
                     if not c.get("unsourced") and not c.get("claims")]
            if clean and (winner - 1) not in clean:
                winner = clean[0] + 1
                decision = "pick"
                reason += " | الحكم اتنقل لمرشح نضيف من غير أرقام ولا ادعاءات."
        chosen_index = winner - 1 if decision == "pick" else -1
        if decision == "merge":
            merged = audit(data["merged_body"].strip(), allowed)
            merged_claims = audit_claims(merged["text"], allowed)
            final_text = merged_claims["text"]
            merged_missing = merged["count"]
            merged_claims_count = merged_claims["count"]
            if data["merged_title"] and not final_text.lstrip().startswith("#"):
                final_text = "# " + data["merged_title"] + "\n\n" + final_text
            best = max(range(len(candidates)), key=lambda i: candidates[i]["score"])
            winner = best + 1
        else:
            merged_missing = 0
            merged_claims_count = 0
            final_text = candidates[chosen_index].get("clean_text") or candidates[chosen_index]["text"]

        for position, cand in enumerate(candidates):
            if decision == "merge":
                cand["chosen"] = position == winner - 1
            else:
                cand["chosen"] = position == chosen_index
            self.db.score_candidate(cand["id"], cand["score"], cand["chosen"],
                                    reason if cand["chosen"] else "اترفض: " + reason)

        # ذاكرة تعلّم: كل وكيل بيسجّل درسه هو بس، ودروسه بترجع لبرومبته هو
        for cand in candidates:
            self.lessons.record(
                cand["seat_id"], title, int(cand["score"]), bool(cand["chosen"]),
                note=(reason if cand["chosen"] else "اترفض: " + reason),
                verdict="chosen" if cand["chosen"] else "rejected")

        best_score = max([c["score"] for c in candidates] or [0])
        verdict = "pass" if best_score >= PASS_SCORE else "revise"
        # اللي اتشال من مرشح مرفوض مش بيبوّظ تسليم نضيف، والعكس: اللي في التسليم
        # نفسه هو اللي بيتحسب. النص المرفوض بيظهر منظّف تحت، مش خام.
        if decision == "merge":
            missing, claims_total = merged_missing, merged_claims_count
        else:
            chosen = candidates[chosen_index]
            missing = int(chosen.get("unsourced") or 0)
            claims_total = int(chosen.get("claims") or 0)
        if missing:
            verdict = "revise"
            final_text += ("\n\n> ⚠️ بوابة الأرقام: " + str(missing) +
                           " رقم اتشال من التسليم لعدم وجود لينك مصدر، واتحول لـ«غير معروف». "
                           "مفيش تسليم بيتقبل بأرقام من غير مصدر مقروء.\n")
        if claims_total:
            verdict = "revise"
            final_text += "\n\n" + claims_note(claims_total)
        self.store.add_handoff(judge_seat, plan_seat, f"تم: {title}")
        return {"title": title, "dept": dept, "text": final_text, "verdict": verdict,
                "score": best_score, "decision": decision, "winner": winner,
                "reason": reason, "candidates": candidates, "manager": mgr_seat,
                "unsourced": missing, "claims": claims_total, "notes": reason}

    def _updater_round(self, run_id: str) -> dict:
        out = self._step(run_id, "updater", "بيدوّر على موديلات وأدوات مجانية",
                         lambda: agents.updater(self.llm))
        proposals = out["data"]["proposals"]
        batch = []
        for item in proposals:
            pid = "prop-" + uuid.uuid4().hex[:8]
            self.db.add_proposal(pid, "updater", item["title"], item["body"], item["why"], "قيد المراجعة")
            self.store.add_proposal({"id": pid, "title": item["title"], "why": item["why"],
                                     "body": item["body"], "status": "قيد المراجعة",
                                     "by": "المحدّث", "created_at": now_iso()})
            batch.append(pid)

        self.store.add_handoff("updater", "reviewer", "مراجعة اقتراحات المحدّث")

        # كل اقتراح بيتراجع قبل ما يتحسب جاهز — والمحدّث عمره ما بيستخدمه لوحده
        text_for_review = "\n\n".join(f"- {p['title']}: {p['why']} | {p['body']}" for p in proposals)
        review_seat, review = self._step_pool(
            run_id, JUDGE_POOL, "يراجع اقتراحات المحدّث",
            lambda seat_id: (lambda: agents.reviewer(
                self.llm,
                "اقتراحات موديلات وأدوات مجانية جديدة للشركة",
                "مراجعة اقتراحات المحدّث",
                text_for_review, 1)))
        status = "معتمد للمراجعة" if review["data"]["verdict"] == "pass" else "مرفوض"
        for pid in batch:
            self.db.set_proposal_status(pid, status)
            self.store.update_proposal(pid, status=status,
                                       notes=review["data"]["notes"][:300])
        self.store.set_seat("updater", last_summary=f"اقترح {len(proposals)} حاجات ({status})")
        return {"proposals": proposals, "status": status, "notes": review["data"]["notes"]}

    # ------------------------------------------------------------------ التوظيف
    def _hr_digest(self) -> dict:
        from datetime import date
        start = datetime.fromisoformat(date.today().isoformat() + "T00:00:00").astimezone().isoformat()
        end = now_iso()
        depts = []
        for dept in agents.DEPARTMENTS:
            crew = [s for s in SEATS if s["dept"] == dept["id"] and s["kind"] == "agent"]
            mgr_id = MANAGER_BY_DEPT.get(dept["id"])
            depts.append({
                "id": dept["id"], "name": dept["name"], "agents": len(crew),
                "manager": SEAT_BY_ID.get(mgr_id or "", {}).get("name", ""),
            })
        steps = self.db.steps_between(start, end)
        by_seat: dict[str, dict] = {}
        for step in steps:
            row = by_seat.setdefault(step.get("seat_id") or "", {
                "seat": step.get("seat_name") or step.get("seat_id") or "",
                "steps": 0, "failed": 0})
            row["steps"] += 1
            if (step.get("status") or "") == "failed":
                row["failed"] += 1
        totals = self.store.snapshot().get("totals", {})
        return {
            "departments": depts,
            "seats_total": len(SEATS),
            "agents_total": sum(1 for s in SEATS if s["kind"] == "agent"),
            "runs_total": len(self.db.runs_between(start, end)),
            "steps_total": len(self.db.steps_between(start, end)),
            "tasks_done": int(totals.get("tasks_done", 0)),
            "tasks_failed": int(totals.get("tasks_failed", 0)),
            "proposals_open": len([p for p in self.store.snapshot().get("proposals", [])
                                   if p.get("status") == "قيد المراجعة"]),
            "seat_metrics": sorted(by_seat.values(), key=lambda r: -r["failed"])[:8],
            "hr": hr_system.summary(getattr(self, "_hr_metrics", {})),
        }

    def _hr_done_today(self) -> bool:
        today = now_iso()[:10]
        for item in self.store.snapshot().get("proposals", []):
            if item.get("by") == "مسؤول التوظيف" and str(item.get("created_at", ""))[:10] == today:
                return True
        return False

    def _hr_round(self, run_id: str) -> dict | None:
        """مسؤول التوظيف: بيقترح كرسي واحد بس، وبيستنى موافقة محمد. مش بيضيف حاجة لوحده."""
        if not self.cfg.hr_every_run or self._hr_done_today():
            return None
        digest = self._hr_digest()
        self.store.set_seat("hr", status="working", task="بيدوّر على فجوة توظيف")
        out = self._step(run_id, "hr", "بيدوّر على فجوة توظيف",
                         lambda: agents.hr_proposals(self.llm, digest))
        proposals = out["data"]["proposals"]
        dept_names = {d["id"]: d["name"] for d in agents.DEPARTMENTS}
        for item in proposals:
            pid = "prop-" + uuid.uuid4().hex[:8]
            body = (f"القسم: {dept_names.get(item['dept'], item['dept'])} · "
                    f"الوظيفة: {item.get('duty', '')}")
            if item.get("verify"):
                body += f" · إزاي نتأكد: {item['verify']}"
            self.db.add_proposal(pid, "hr", item["title"], body, item["why"], "قيد المراجعة")
            self.store.add_proposal({
                "id": pid, "title": item["title"], "why": item["why"], "body": body,
                "dept": item.get("dept", ""), "duty": item.get("duty", ""),
                "verify": item.get("verify", ""),
                "status": "قيد المراجعة", "by": "مسؤول التوظيف", "kind": "new_seat",
                "note": "محتاج موافقة محمد — مفيش كرسي بيتضاف لوحده",
                "created_at": now_iso(),
            })
        self.store.add_handoff("hr", "mohamed", "اقتراح توظيف محتاج موافقة")
        self.store.set_seat("hr", last_summary=(f"اقترح: {proposals[0]['title'][:60]}" if proposals else ""))
        return {"proposals": proposals}

    # ------------------------------------------------------------------ التسليم
    def _compose(self, run_id: str, request: str, goal: str, results: list[dict],
                 updater_block: dict | None, hr_block: dict | None = None,
                 facts: dict | None = None, project: dict | None = None,
                 gate: dict | None = None):
        dept_names = {d["id"]: d["name"] for d in agents.DEPARTMENTS}
        lines = ["# تسليم شركة محمد", "",
                 f"**الطلب:** {request}",
                 f"**الهدف:** {goal}",
                 f"**الوقت:** {now_iso()}",
                 f"**المرشحين لكل مهمة:** {int(self._run_candidates)}",
                 f"**الوضع:** {'تجربة بدون مفتاح' if self.cfg.dry_run else 'متصل بـ ' + self.cfg.model}",
                 ""]
        status = (gate or {}).get("status")
        if status == "block":
            reason = self._gate_reason(gate)
            lines += ["> 🛑 بوابة الملفات: التسليم موقوف"
                      + (f" — {reason}" if reason else "") +
                      ". متبعتش لصاحب الطلب قبل ما يتصلح — التفاصيل تحت.", ""]
        elif status == "error":
            lines += ["> ⚠️ بوابة الملفات ما اشتغلتش على التسليم ده. مفيش مراجعة ملفات "
                      "ولا فحص أمني — راجعه باليد قبل أي استخدام.", ""]
        elif status == "pass" and int((gate or {}).get("deferred") or 0):
            lines += [f"> ⚠️ {int(gate.get('deferred') or 0)} ملف بدون مراجعة بسبب سقف "
                      "التوكن — المراجعة ما حكمتش عليهم. التسليم ماشي، بس راجعهم باليد.", ""]
        elif status in ("revise", "deferred"):
            rounds = int((gate or {}).get("revise_rounds") or 0)
            reason = self._gate_reason(gate)
            lines += [f"> ⚠️ بوابة الملفات: {_mark_ar(status)}"
                      + (f" — عدّينا {rounds} جولة تعديل" if rounds else "")
                      + (f" والسبب: {reason}" if reason else "")
                      + ". شوف قسم «مراجعة الملفات» تحت قبل ما تعتمد التسليم.", ""]
        body_text = "\n".join([str(r.get("text") or "") for r in results] + [request, goal])
        if _looks_private(body_text):
            lines.append("> ⚠️ تنبيه خصوصية: التسليم فيه حاجة شكلها بيانات عميل "
                         "(رقم موبايل أو إيميل). الريبو والصفحة عامة — بدّلها بأمثلة وهمية قبل النشر.")
            lines.append("")
        for i, item in enumerate(results, 1):
            lines.append(f"## {i}. {item['title']}")
            mgr = SEAT_BY_ID.get(item.get("manager") or "", {}).get("name", "")
            part = project["parts"][i - 1] if project and i - 1 < len(project["parts"]) else None
            lines.append(f"*القسم: {dept_names.get(item['dept'], item['dept'])}"
                         + (f" · مدير القسم: {mgr}" if mgr else "") + " · "
                         f"{len(item['candidates'])} مرشحين · بوابة الجودة: "
                         f"{_verdict_ar(item['decision'])} — {item['score']}/10"
                         + (f" · الفولدر: `{part['id']}`" if part else "") + "*")
            if item["reason"]:
                lines.append(f"> {item['reason']}")
            lines.append("")
            lines.append(item["text"])
            lines.append("")
            lines.append("### المرشحين واللي اترفض")
            for position, cand in enumerate(item["candidates"], 1):
                mark = "اتختار" if cand["chosen"] else "اترفض"
                lines.append(f"**{position}. {cand['seat_name']}** — {cand['role']} — "
                             f"{cand['score']}/10 — {mark}")
                lines.append("")
                if not cand["chosen"]:
                    lines.append(cand.get("clean_text") or cand["text"])
                    lines.append("")
        lines += self._gate_lines(run_id, project, gate)
        if updater_block and updater_block.get("proposals"):
            lines.append("## اقتراحات المحدّث (محتاجة قرار محمد)")
            lines.append(f"*الحالة: {updater_block.get('status', 'قيد المراجعة')}*")
            lines.append("")
            for p in updater_block["proposals"]:
                lines.append(f"- **{p['title']}** — {p['why']}")
                lines.append(f"  - {p['body']}")
            lines.append("")
        if self.cfg.dry_run:
            lines.append("---")
            lines.append("_وضع التجربة: مفيش مفتاح موديل، فالنصوص دي قوالب محلية مش ناتج ذكاء اصطناعي._")
            lines.append("")
        if facts is not None:
            lines.append("---")
            lines.append(realdata.provenance(facts))
            lines.append("")
        text = "\n".join(lines)
        path = self.outputs_dir / f"{run_id}.md"
        path.write_text(text, encoding="utf-8")
        return path, text

    def _gate_lines(self, run_id: str, project: dict | None, gate: dict | None) -> list[str]:
        """قسم التسليم اللي بيوري الطريقة الجديدة: الشجرة، مراجعة كل ملف، التكامل، والأمن."""
        if not gate:
            return []
        lines = ["## شجرة الفولدرات", "",
                 f"*`projects/{run_id}` — جزء لكل مهمة، وملف صغير لكل مسؤولية.*", ""]
        if project:
            lines += ["```", parts.render_tree(project["dir"], f"projects/{run_id}"), "```", ""]
        lines += [f"**قرار بوابة الملفات:** {_mark_ar(gate.get('status'))} · "
                  f"{gate.get('files_total', 0)} ملف · عدّى {gate.get('files_pass', 0)} · "
                  f"محتاج شغل {gate.get('files_revise', 0)} · موقوف {gate.get('files_block', 0)}"
                  + (f" · مؤجل {gate['deferred']}" if gate.get("deferred") else ""), ""]
        if gate.get("message"):
            lines += [f"> ⚠️ بوابة الملفات ما اشتغلتش: {gate['message']}", ""]
        for problem in gate.get("structure") or []:
            lines.append(f"- مخالفة شجرة: {problem}")
        if gate.get("structure"):
            lines.append("")
        lines += ["## مراجعة الملفات — ملف ملف", "",
                  "| الملف | سطر | Reality Checker | Evidence Collector | أمن | القرار |",
                  "| --- | --- | --- | --- | --- | --- |"]
        for row in gate.get("files") or []:
            lens = row.get("lenses") or {}
            reality = lens.get("reality") or {}
            evidence = lens.get("evidence") or {}
            lines.append(
                f"| `{row['path']}` | {row['lines']} | "
                f"{_mark_ar(reality.get('verdict'), row.get('deferred'))}"
                f" ({reality.get('score', 0)}/10) | "
                f"{_mark_ar(evidence.get('verdict'), row.get('deferred'))} | "
                f"{_mark_ar(row.get('security'))} | {_mark_ar(row.get('verdict'))} |")
        lines.append("")
        for row in (gate.get("files") or [])[:40]:
            note = ((row.get("lenses") or {}).get("reality") or {}).get("notes")
            if note:
                lines.append(f"- `{row['path']}`: {note}")
            if row.get("removed"):
                lines.append(f"- `{row['path']}`: اتشال {len(row['removed'])} رقم/ادعاء بلا مصدر.")
            if row.get("findings"):
                titles = "، ".join(sorted({f["title"] for f in row["findings"]}))
                lines.append(f"- `{row['path']}`: أمن — {titles}.")
        lines.append("")
        integration = gate.get("integration") or {}
        lines += ["## المراجعة التكاملية بعد الربط", "",
                  f"**{_mark_ar(integration.get('verdict'))}** — "
                  f"{integration.get('score', 0)}/10 · {integration.get('notes', '')}"]
        for gap in integration.get("gaps") or []:
            lines.append(f"- فجوة: {gap}")
        lines.append("")
        decision = (gate.get("security") or {}).get("decision") or {}
        counts = (gate.get("security") or {}).get("counts") or {}
        lines += ["## التقرير الأمني — مسؤول الأمان", "", decision.get("note", ""), "",
                  f"خطر مانع: {counts.get('block', 0)} · تحذير: {counts.get('warn', 0)} · "
                  f"ملفات مفحوصة: {counts.get('files', 0)}", "",
                  f"التفاصيل: `projects/{run_id}/SECURITY.md`، و`_security.md` جوّه كل فولدر جزء.",
                  ""]
        return lines

    # ------------------------------------------------------------------ نهاية الشغل
    def _record_attendance(self) -> None:
        """بصمة الحضور: اللي اشتغل في التشغيل حاضر، واللي في إجازة إجازة،
        والباقي غايب — والغياب من غير إجازة بيخصم من المرتب."""
        touched = set(getattr(self, "_touched", set()) or set())
        if not touched:
            return
        today = now_iso()[:10]

        def mutate(state: dict) -> None:
            leave = {r["id"] for r in state.get("seats", [])
                     if hr_system.on_leave(r)}
            log = state.setdefault("attendance", {})
            prev = log.get(today) or {}
            present = set(prev.get("present") or []) | touched
            log[today] = hr_system.attendance_record(
                SEATS, present, leave, at=now_iso())
            for day in sorted(log)[:-62]:   # آخر شهرين بس
                del log[day]
            metrics = getattr(self, "_hr_metrics", {}) or {}
            state["payroll"] = hr_system.payroll(SEATS, metrics, log)
        self.store.update(mutate)

    def _finish_seats(self) -> None:
        self._record_attendance()
        active = [s for s in self.store.data.get("seats", [])
                  if s.get("hired") and s.get("kind") == "agent"
                  and (not self._touched or s["id"] in self._touched)]
        for seat in active:
            self.store.set_seat(seat["id"], status="done", task="خلّص")

        def idle_later(seat_id: str) -> None:
            def reset() -> None:
                current = self.store.seat(seat_id)
                if current.get("status") == "done":
                    self.store.set_seat(seat_id, status="idle", task="")
            timer = threading.Timer(DONE_HOLD_SECONDS, reset)
            timer.daemon = True
            timer.start()
        for seat in active:
            idle_later(seat["id"])
