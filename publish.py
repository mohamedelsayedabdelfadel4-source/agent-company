#!/usr/bin/env python3
"""تشغيل الشركة مرة واحدة — ده اللي جيت هب أكشنز بينده عليه كل ٥ دقايق.

بياخد أول مهمة حالتها pending من tasks.json، بيشغّل الشركة عليها، وبعدين بيكتب
state.json وlog.json اللي صفحة المكتب بتقراهم. لو مفيش مفتاح، أو مفيش مهمة،
أو الكوتة اليومية خلصت، بيقفل من غير ما يغيّر حاجة.

    python3 publish.py            # اللي الأكشنز بتعمله
    DEMO=1 python3 publish.py     # تجربة من غير مفتاح (بتعمل حالة عرض)
"""
from __future__ import annotations

import json
import os
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

from company.config import Config  # noqa: E402
from company.db import DB  # noqa: E402
from company.llm import LLM, providers_state, seat_binding  # noqa: E402
from company.pipeline import Company  # noqa: E402
from company.review import DailyReview  # noqa: E402
from company.state import StateStore  # noqa: E402
from company import settings as settings_mod  # noqa: E402
from company import proposals as proposals_mod  # noqa: E402

STATE = BASE / "state.json"
LOG = BASE / "log.json"
TASKS = BASE / "tasks.json"
DB_PATH = BASE / "data" / "company.db"
OUTPUTS = BASE / "outputs"

RUNS_PER_DAY = int(os.environ.get("RUNS_PER_DAY", "48") or "48")
# مهمة واحدة في الشركة دي بتاخد ١٥-٢٥ دقيقة (تخطيط + مرشحين + مراجعة كل
# ملف + ٣ جولات تعديل). بـ٢٤٠ أو ٩٠٠ ثانية المهمة عمرها ما بتخلص وترجع
# تستنى كل مرة. الافتراضي ١٥٠٠، والوركفلو بيحطه ٢٥ دقيقة.
RUN_TIMEOUT = int(os.environ.get("RUN_TIMEOUT", "1800") or "1800")
# محمد: «56 دول يشتغلو» — لفة واحدة تشغّل كذا مهمة من الطابور، مش مهمة
# واحدة كل ساعة و٥ كراسي بس اللي يشتغلوا. السقف اليومي والوقت بيوقفوا الدفعة.
TASKS_PER_RUN = max(1, int(os.environ.get("TASKS_PER_RUN", "6") or "6"))
BATCH_TOKEN_FLOOR = 12000  # أقل باقي يومي يستاهل نبدأ مهمة جديدة
# وقت اللفة الواحدة: الجوب على جيت هب مسقوف ٢٢ دقيقة، ولو عدّاه بيتقتل
# والشغل كله بيضيع (الحالة والسجل بيتكتبوا في الآخر). الدفعة ما تبدأش
# مهمة مش فاضل لها وقت، والافتراضي أقل من سقف الجوب بـ٢ دقايق.
JOB_BUDGET = int(os.environ.get("JOB_BUDGET", "0") or "0") or (RUN_TIMEOUT + 420)
# أقل فاصل بين لفتين بالدقايق. 0 = مفيش حد (السلوك الحالي). بيتحط لما
# يكون المطلوب مهمة كل ساعتين بدل كل ساعة، من غير ما نلمس وركر الكرون.
MIN_RUN_GAP = int(os.environ.get("MIN_RUN_GAP", "0") or "0")
# دوسة محمد من المكتب (زرار «شغّل الشركة») بتبعت force=1: معناها إنه عايز
# شغل دلوقتي، فما ينفعش فاصل اللفات يمنعها.
def force_run(value: str | None = None) -> bool:
    """دوسة المكتب بتبعت force=1: تتخطى فاصل اللفات."""
    value = os.environ.get("FORCE", "") if value is None else value
    return str(value).strip().lower() in ("1", "true", "yes")


FORCE_RUN = force_run()
WRITE_MARGIN = 120  # ثواني محجوزة لكتابة الحالة والسجل والكوميت
# السجل اللي بيتبني عليه عدّاد التوكن اليومي: قاعدة البيانات بتتولد من
# log.json كل تشغيل، فلو السجل قصّ على ٢٠٠ خطوة عدّاد اليوم بيقلّ
# والحساب بيسمح بتوكن زيادة على السقف. ٢٠٠٠ خطوة = يوم شغل كامل.
LOG_KEEP = 2000
SETTINGS = BASE / "settings.json"
# ملفات صغيرة للصفحة: العدادات والسجل القصير. الصفحة مش محتاجة تنزّل
# السجل الكامل (ميجا) عشان تعرض عدّاد أو آخر ٢٠ خطوة.
USAGE = BASE / "usage.json"
RECENT = BASE / "recent.json"
RECENT_STEPS = 20

# الشغل الافتراضي لما محمد يدوس «شغّل الشركة» والطابور فاضي ومفيش مراجعة مستحقة:
# خطوة تحسين واحدة بيسلّمها الشركة زي أي مهمة، بدل ما التشغيل يرجع من غير أي أثر.
OFFICE_TASK = ("راجع حالة الشركة النهاردة من state.json: أهم حاجة ناقصة، وأول خطوة عملية "
               "تعملها الأسبوع ده. سلّم خطوات قابلة للتنفيذ، وأي رقم معاه مصدره.")

def load_settings() -> dict:
    """الإعدادات اللي لوحة التحكم بتكتبها. أي قيمة ناقصة بترجع للافتراضي."""
    return settings_mod.load(SETTINGS)

def settings_caps(data: dict) -> dict:
    return settings_mod.caps(data)

def apply_settings(cfg: Config, data: dict) -> None:
    """الموديل والحدود وعدد المرشحين بيتطبقوا على الإعدادات قبل أي شغل."""
    settings_mod.apply(cfg, data)
    # سلّم الموديلات البديلة: بيتعدل من تبويب «التحكم» في المكتب (settings.json).
    ladder = data.get("model_ladder")
    if isinstance(ladder, str):
        ladder = [m.strip() for m in ladder.split(",")]
    if isinstance(ladder, list):
        clean = [str(m).strip() for m in ladder if str(m).strip()][:5]
        if clean:
            cfg.model_ladder = clean


def now_iso() -> str:
    return datetime.now().astimezone().replace(microsecond=0).isoformat()


def today() -> str:
    return datetime.now().astimezone().date().isoformat()


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path: Path, data) -> None:
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def start_new_day(store: StateStore, day: str | None = None) -> dict:
    """يرجّع usage بتاع النهاردة، ويصفّر عدادات اليوم لو اليوم اتغير.

    مرجع اليوم UTC — نفس مرجع كوتة اللفات (RUNS_PER_DAY) — عشان اليوم ما يتقفلش
    في مكان ويتفتحش في مكان تاني. نفس اليوم: مفيش تصفير، والعدادات زي ما هي.
    """
    day = day or today()
    company_state = store.data.setdefault("company", {})
    usage = company_state.get("usage") or {}
    if usage.get("date") == day:
        return usage
    usage = {"date": day, "runs": 0}
    reset_day_counters(store)
    store.update(lambda st: st["company"].__setitem__("usage", usage))
    return usage


def reset_day_counters(store: StateStore) -> None:
    """تصفير عدادات اليوم لما اليوم يتغير: توكن الشركة وتوكن كل كرسي.

    اللي مش بيتأثر: عدّاد اللفات (company.usage.runs) بيتصفّر في مكانه،
    وعدادات الطابور (totals.tasks_*) تراكمية مش يومية، فمش بتتمسح.
    """
    def mutate(state: dict) -> None:
        totals = state.setdefault("totals", {})
        totals["tokens_today"] = 0
        for seat in state.get("seats", []):
            if seat.get("kind") == "human":
                continue
            seat["tokens_today"] = 0

    store.update(mutate)
    print("يوم جديد: عدادات التوكن اليومية اتصفّرت.")


def sync_day_counters(store: StateStore, db: DB) -> None:
    """يخلي عدادات الحالة = عدادات قاعدة البيانات (يوم UTC) قبل أي تشغيل."""
    per_seat = db.tokens_by_seat_today()
    total = db.tokens_today()

    def mutate(state: dict) -> None:
        totals = state.setdefault("totals", {})
        if totals.get("tokens_today") != total:
            totals["tokens_today"] = total
        for seat in state.get("seats", []):
            if seat.get("kind") == "human":
                continue
            value = int(per_seat.get(seat.get("id"), 0))
            if seat.get("tokens_today") != value:
                seat["tokens_today"] = value

    store.update(mutate)


def usage_payload(state: dict, db: DB) -> dict:
    """عدّاد اليوم في ملف صغير: التاريخ + توكن كل كرسي + إجمالي اليوم.

    نفس أرقام state.json بالحرف — الصفحة بتقراه للعدادات بس، مش محتاجة
    تنزّل الحالة الكبيرة عشان تعرف توكن النهاردة.
    """
    totals = state.get("totals") or {}
    usage = (state.get("company") or {}).get("usage") or {}
    seats = {}
    for seat in state.get("seats") or []:
        if seat.get("kind") == "human":
            continue
        seats[str(seat.get("id"))] = int(seat.get("tokens_today") or 0)
    return {
        "date": usage.get("date") or today(),
        "at": state.get("server_time") or now_iso(),
        "tokens_today": int(totals.get("tokens_today") or 0),
        "runs": int(usage.get("runs") or 0),
        "runs_per_day": RUNS_PER_DAY,
        "tasks": {k: int(totals.get(k) or 0)
                  for k in ("tasks_done", "tasks_blocked", "tasks_failed")},
        # وقفات سقف التوكن لفات، مش مهام: بتتحسب لوحدها عشان العدّاد ما يقولش
        # «٢٦ مهمة متوقفة» والطابور مفيهوش غير ٥.
        "runs_capped": int(totals.get("runs_capped") or 0),
        "seats": seats,
    }


def recent_payload(db: DB, limit: int = RECENT_STEPS) -> dict:
    """آخر الخطوات اللي الصفحة بتعرضها في تبويب السجل — مش السجل كله."""
    return {"at": now_iso(), "steps": db.recent_steps(limit),
            "candidates": db.recent_candidates(20)}


def write_page_files(state: dict, db: DB) -> None:
    """بيكتب ملفات الصفحة الصغيرة بعد كل تشغيل: العدادات + السجل القصير."""
    write_json(USAGE, usage_payload(state, db))
    write_json(RECENT, recent_payload(db))


def payload(cfg: Config, store: StateStore, db: DB) -> dict:
    """نفس الشكل اللي السيرفر المحلي بيبعته، عشان الصفحة تبقى واحدة في الحالتين."""
    state = store.snapshot()
    by_seat = db.tokens_by_seat_today()
    for seat in state.get("seats", []):
        seat["tokens_today"] = by_seat.get(seat["id"], 0)
        # المزود اللي الكرسي مربوط بيه وحالته: ready أو needs_key (مش عطل).
        binding = (seat_binding(cfg, seat) if seat.get("kind") == "agent"
                   else {"provider": "", "model": "", "status": "", "reason": ""})
        seat["provider"] = binding["provider"]
        seat["provider_status"] = binding["status"]
        seat["provider_reason"] = binding["reason"]
        seat["model"] = ((binding["model"] or cfg.model_for(seat["id"]))
                         if seat.get("kind") == "agent" else "")
    # سجل المزوّدين وحالتهم: الصفحة بتقراه من state.json (مفيش أسرار، بوليانات بس)
    state["providers"] = providers_state(cfg)
    totals = state.setdefault("totals", {})
    totals["tokens_today"] = db.tokens_today()
    totals["running"] = False
    state["server_time"] = now_iso()
    state["settings"] = load_settings()
    state["candidates"] = int(getattr(cfg, "candidates", 3) or 3)
    return state


CANDIDATE_KEEP = 60
CANDIDATE_TEXT = 4000


def trim_candidates(items: list[dict]) -> list[dict]:
    out = []
    for item in items:
        row = dict(item)
        row["output"] = (row.get("output") or "")[:CANDIDATE_TEXT]
        out.append(row)
    return out


def merged_log(state: dict, db: DB) -> dict:
    """السجل بيكمل من تشغيل للتشغيل، لأن قاعدة البيانات نفسها مش بترفع مع الريبو."""
    fresh = db.recent_steps(LOG_KEEP)
    known = {step.get("id") for step in fresh}
    old = load_json(LOG, {}) or {}
    steps = fresh + [s for s in (old.get("steps") or []) if s.get("id") not in known]
    fresh_cands = db.recent_candidates(CANDIDATE_KEEP)
    known_cands = {c.get("id") for c in fresh_cands}
    old_cands = [c for c in (old.get("candidates") or []) if c.get("id") not in known_cands]
    return {
        "steps": steps[:LOG_KEEP],
        "candidates": trim_candidates(fresh_cands + old_cands)[:CANDIDATE_KEEP],
        "proposals": (state.get("proposals") or [])[:20],
        "reviews": (state.get("reviews") or [])[:10],
    }


def refresh_providers(cfg: Config) -> None:
    """يحدّث حالة المزوّدين والكراسي في state.json حتى لو مفيش مهمة اشتغلت.

    لما مفتاح مزود يوصل، الكراسي اللي كانت «محتاج مفتاح» بتتحول ready هنا لوحدها
    في التشغيل اللي بعده. بيتكتب بس لما الحالة تتغير، عشان مفيش كوميتات فاضية.
    """
    state = load_json(STATE, {}) or {}
    fresh = providers_state(cfg)
    seats = state.get("seats") or []
    before = [(s.get("id"), s.get("provider"), s.get("provider_status")) for s in seats]
    for seat in seats:
        if seat.get("kind") != "agent":
            continue
        binding = seat_binding(cfg, seat)
        seat["provider"] = binding["provider"]
        seat["provider_status"] = binding["status"]
        seat["provider_reason"] = binding["reason"]
        seat["model"] = binding["model"] or cfg.model_for(seat.get("id", ""))
    after = [(s.get("id"), s.get("provider"), s.get("provider_status")) for s in seats]
    if state.get("providers") == fresh and before == after:
        return
    state["providers"] = fresh
    state["server_time"] = now_iso()
    write_json(STATE, state)
    flipped = sum(1 for old, new in zip(before, after)
                  if old[2] != new[2] and new[2] == "ready")
    print(f"حالة المزوّدين اتحدّثت: {sum(1 for p in fresh if p['status'] == 'ready')} جاهز، "
          f"{sum(1 for p in fresh if p['status'] == 'needs_key')} محتاج مفتاح."
          + (f" و{flipped} كرسي بقى جاهز." if flipped else ""))


def run_autohire(cfg: Config, settings: dict) -> dict:
    """التوظيف التلقائي: كرسي جديد على مزود مجاني جاهز، بسقف من الإعدادات."""
    from company import autohire

    result = autohire.apply(cfg, settings)
    print(autohire.summary(result))
    return result


def task_outcome(last: dict) -> tuple[str, dict]:
    """حالة المهمة من نتيجة التشغيل.

    - بوابة الملفات منعت التسليم → `blocked` (مش done)، وسبب المنع معاه.
    - غير كده الشغل المعتاد بيتكمل في main زي ما هو.
    """
    project = (last or {}).get("project") or {}
    gate = str(project.get("gate") or "")
    if gate not in ("block", "error", "revise", "deferred"):
        return "", {}
    if gate == "error":
        # البوابة نفسها وقعت (عطل برمجي)، مش إن المحتوى وحش: المهمة ترجع للطابور
        # بمحاولات محدودة بدل ما تتقفل blocked بسبب عطل في الشركة.
        return "gate_error", {
            "run_id": (last or {}).get("id") or "",
            "deliverable": (last or {}).get("deliverable") or "",
            "gate_error": str((last or {}).get("blocked_reason")
                              or "بوابة الملفات ما اشتغلتش")[:300],
        }
    if gate == "deferred":
        # «مؤجل» مش رفض: الملف ما اتقيمش أصلًا لأن كراسي الجودة كانت على سقف
        # التوكن. دي وقفة شركة، مش فشل مهمة — المهمة ترجع الطابور زي ما هي
        # من غير ما تحرق محاولة، بدل ما تتقفل blocked وهي ما اتلمستش.
        return "capped", {
            "run_id": (last or {}).get("id") or "",
            "deliverable": (last or {}).get("deliverable") or "",
            "capped_reason": str((last or {}).get("blocked_reason")
                                 or "مراجعة الجودة مؤجلة — كراسي الجودة على سقف التوكن")[:300],
        }
    reason = str((last or {}).get("blocked_reason") or "").strip()
    if not reason:
        security_ = project.get("security")
        reason = ({"block": "التسليم موقوف على بوابة الملفات",
                   "error": "بوابة الملفات ما اشتغلتش",
                   "revise": "بوابة الملفات قالت التسليم محتاج شغل",
                   "deferred": "مراجعة الجودة مؤجلة (كراسي الجودة على السقف)"}[gate]
                  + (f" (الأمن: {security_})" if security_ else ""))
    # جولات التعديل خلصت والبوابة لسه رافضة: needs_human بسببه، مش blocked ساكت.
    kind = str((last or {}).get("blocked_kind") or "")
    rounds = int((last or {}).get("revise_rounds") or 0)
    outcome = "needs_human" if kind == "needs_human" else "blocked"
    if rounds:
        reason = (reason + f" — بعد {rounds} جولة تعديل")[:300]
    return outcome, {
        "run_id": (last or {}).get("id") or "",
        "deliverable": (last or {}).get("deliverable") or "",
        "blocked_reason": reason[:300],
        "revise_rounds": rounds,
        "gate": {"status": gate, "security": project.get("security"),
                 "integration": project.get("integration"),
                 "files_block": project.get("files_block"),
                 "files_revise": project.get("files_revise"),
                 "deferred": project.get("deferred")},
    }


def counts_as_run(status: str) -> bool:
    """هل اللفة دي تتحسب في كوتة اليوم؟

    اللفة اللي وقفها سقف التوكن (`capped`) مش لفة: مفيش موديل اشتغل. لو اتحسبت،
    الدفعة الواحدة بتحرق ٦ أرقام من الكوتة وهي واقفة مكانها. اللفة اللي البوابة
    منعتها (`blocked`) لفة حقيقية — موديلات اشتغلت وتوكن اتصرف — فبتتحسب.
    """
    return status != "capped"


def batch_time_left(started: float, now: float | None = None,
                    budget: int | None = None) -> float:
    """ثواني اللفة الباقية قبل سقف الجوب."""
    budget = JOB_BUDGET if budget is None else budget
    now = time.time() if now is None else now
    return float(budget) - (now - started)


def can_start_task(left: float, run_timeout: int | None = None) -> bool:
    """هل فاضل في اللفة وقت يكفي مهمة كاملة + كتابة الحالة والكوميت؟

    من غير الحاجز ده: مهمة تاخد الـRUN_TIMEOUT كله، وبعدها تبدأ مهمة تانية
    والجوب يتقتل عند سقفه — والشغل كله يضيع لأن الكتابة في الآخر.
    """
    return left >= (run_timeout or RUN_TIMEOUT) + WRITE_MARGIN


def run_gap_minutes(state: dict, now: datetime | None = None) -> float | None:
    """كام دقيقة عدت من بداية آخر تشغيل؟ None لو مفيش تاريخ مفهوم."""
    stamp = str((state.get("last_run") or {}).get("at") or "")
    if not stamp:
        return None
    try:
        at = datetime.fromisoformat(stamp)
    except ValueError:
        return None
    if at.tzinfo is None:
        at = at.replace(tzinfo=timezone.utc)
    now = now or datetime.now(timezone.utc)
    return (now - at).total_seconds() / 60.0


def too_soon(state: dict, minutes: int, now: datetime | None = None) -> int:
    """بيرجع عدد الدقايق لو اللفة بدري، و-1 لو مسموح.

    الهدف: مهمة كل ساعتين بدل كل ساعة — الحد بيتحسب من آخر تشغيل في
    state.json، فالوركر والجدولة الاتنين بيتوقفوا عند نفس الحد.
    """
    if minutes <= 0:
        return -1
    gap = run_gap_minutes(state, now)
    if gap is None or gap >= minutes:
        return -1
    return int(gap)


def read_review(run_id: str) -> dict:
    """بوابة الملفات بتكتب REVIEW.json جوه المشروع قبل التسليم."""
    return load_json(OUTPUTS / "projects" / run_id / "REVIEW.json", {}) or {}


def timeout_last_run(store: StateStore, db, run_id: str, request: str,
                     seconds: int, review: dict | None = None) -> dict:
    """يقفل تشغيل خلص وقته بحالة حقيقية بدل ما يفضل «running» للأبد.

    لو البوابة كانت رفضت التسليم قبل ما الوقت يخلص، الرفض بيتنقل للمهمة
    (needs_human) — التسليم المرفوض ما بيتقفلش done ولا يفضل معلّق.
    """
    review = read_review(run_id) if review is None else (review or {})
    gate = str(review.get("status") or "")
    integration = review.get("integration") or {}
    reason = f"التشغيل خلص وقته ({seconds} ثانية) قبل ما المهمة تقفل"
    if gate:
        first = str((integration.get("gaps") or [""])[0] or integration.get("notes") or "")
        reason += f"، والبوابة لسه رافضة ({gate})"
        if first:
            reason += f": {first}"
    prev = store.data.get("last_run") or {}
    record = {
        "id": run_id, "request": request, "status": "timeout",
        "at": prev.get("at") or now_iso(), "deliverable": "",
        "error": reason[:300],
        "tokens": int(db.tokens_today()) if db is not None else 0,
    }
    if gate in ("block", "revise", "error", "deferred"):
        record["project"] = {
            "gate": gate,
            "security": (review.get("security") or {}).get("verdict"),
            "integration": integration.get("verdict"),
            "files_block": review.get("files_block"),
            "files_revise": review.get("files_revise"),
            "deferred": review.get("deferred"),
        }
        record["blocked_kind"] = "needs_human"
        record["blocked_reason"] = reason[:300]
        record["revise_rounds"] = 0

    def mutate(state: dict) -> None:
        totals = state.setdefault("totals", {})
        totals["running"] = False
        state["last_run"] = record

    store.update(mutate)
    # الكراسي اللي كانت «شغالة» وقت القطع بترجع فاضية، وإلا الصفحة تفضل
    # تقول شغّال على تشغيل ميت.
    store.reset_statuses()
    if db is not None:
        try:
            db.finish_run(run_id, "timeout", int(db.tokens_today()))
        except Exception:  # noqa: BLE001
            pass
    print(f"[وقت] {reason[:160]}")
    return record


def run_one(cfg: Config, store: StateStore, db: DB, request: str,
            candidates: int | None = None) -> dict:
    company = Company(cfg, store, db, LLM(cfg), OUTPUTS)
    run_id = company.start(request, candidates)
    deadline = time.time() + RUN_TIMEOUT
    while company.busy() and time.time() < deadline:
        time.sleep(1)
    if company.busy():
        # الحالة بتتقفل timeout: ممنوع «running» يفضل معلّق من غير تشغيل شغال.
        return timeout_last_run(store, db, run_id, request, RUN_TIMEOUT)
    return store.data.get("last_run") or {}


def apply_outcome(task: dict, last: dict) -> str:
    """بيقفل مهمة واحدة على نتيجة تشغيلها ويرجع حالتها."""
    status = last.get("status") or "unknown"
    outcome, fields = task_outcome(last)
    if outcome == "capped":
        # وقفة سقف توكن عند البوابة: المهمة ترجع الطابور بنفس حالتها، ومفيش
        # محاولة بتتحرق — المحاولات محسوبة على غلط المهمة، والسقف مش غلطتها.
        print("مراجعة الجودة مؤجلة (سقف توكن) — المهمة رجعت الطابور.")
        task.update({"status": "pending", "run_id": fields.get("run_id") or "",
                     "note": str(fields.get("capped_reason") or "")[:200]})
    elif outcome == "gate_error":
        tries = int(task.get("retries") or 0) + 1
        if tries <= 2:
            task.update({"status": "pending", "retries": tries, **fields,
                         "error": fields.get("gate_error")})
            print(f"بوابة الملفات وقعت — المهمة رجعت للطابور (محاولة {tries}): "
                  f"{fields.get('gate_error')}")
        else:
            task.update({"status": "needs_human", "retries": tries, **fields,
                         "error": fields.get("gate_error")})
            print(f"بوابة الملفات وقعت ٣ مرات — المهمة اتقفلت needs_human: "
                  f"{fields.get('gate_error')}")
    elif outcome in ("blocked", "needs_human"):
        # التسليم اللي البوابة منعته ما بيتقفلش done، ولا بيرجع للطابور لوحده:
        # بيتقفل blocked — أو needs_human لو جولات التعديل خلصت — بسببه،
        # ومحمد بيشوفه في الطابور وفي سطر الحركة.
        task.update({"status": outcome, "finished_at": now_iso(), **fields})
        task.pop("retries", None)
        print(f"تسليم موقوف: {fields['blocked_reason']}")
    elif status == "timeout":
        # التشغيل خلص وقته قبل ما يوصل لقرار بوابة: المهمة ترجع مستنية بنوتة،
        # والحالة نفسها اتقفلت timeout — مفيش «running» بلا تشغيل شغال.
        print("التشغيل خلص وقته قبل قرار البوابة، المهمة رجعت مستنية.")
        task.update({"status": "pending", "run_id": last.get("id") or "",
                     "note": str(last.get("error") or "")[:200]})
    elif status == "running":
        # تشغيل لسه شغّال فعلًا (سيرفر محلي): المهمة ترجع مستنية زي ما كانت
        print("التشغيل لسه شغّال وخلص الوقت المسموح، المهمة رجعت مستنية.")
        task.update({"status": "pending", "run_id": last.get("id") or ""})
    elif status in ("blocked", "capped"):
        # وقفة سقف التوكن (على مستوى الشركة): مش غلطة المهمة، فبترجع مستنية
        # بكرة زي ما هي. الحالة اللي البوابة منعتها بتتاخد فوق، مش هنا.
        task.update({"status": "pending", "run_id": last.get("id") or "",
                     "note": (last.get("error") or "الكوتة خلصت")[:200]})
    else:
        err = str(last.get("error") or "")
        # سقف الدقيقة (429) أو موديل واقع (5xx) أو الشبكة قطعت: مش غلطة المهمة.
        # بترجع مستنية عشان التشغيل الجاي (كل ٥ دقايق) يعيد المحاولة،
        # بدل ما المهمة تتحرق وتتحسب فاشلة وهي محصلش لها حاجة.
        RETRY_MARKERS = ("429", "مشغول", "500", "502", "503", "504",
                         "واقع", "مفيش اتصال", "وقت أطول", "JSON غير صالح")
        if status != "done" and any(marker in err for marker in RETRY_MARKERS):
            tries = int(task.get("retries") or 0) + 1
            if tries <= 2:
                task.update({"status": "pending", "retries": tries,
                             "run_id": last.get("id") or "", "error": err[:200]})
            else:
                # جرّبنا مرتين ومفيش فايدة: المهمة تتقفل فاشلة بدل ما تلف للأبد
                task.update({"status": "failed", "retries": tries,
                             "run_id": last.get("id") or "", "error": err[:300]})
        else:
            task.update({
                "status": "done" if status == "done" else "failed",
                "run_id": last.get("id") or "",
                "deliverable": last.get("deliverable") or "",
                "finished_at": now_iso(),
            })
            if status == "done":
                # مهمة نجحت بعد محاولات فاشلة: الخطأ القديم يتمسح من المهمة
                task.pop("error", None)
                task.pop("retries", None)
            else:
                task["error"] = (last.get("error") or status)[:300]
    return status


def main() -> int:
    cfg = Config()
    settings = load_settings()
    apply_settings(cfg, settings)
    demo = os.environ.get("DEMO", "").strip() in ("1", "true", "yes")
    mode = os.environ.get("MODE", "").strip().lower() or "run"

    if not cfg.api_key and not demo:
        refresh_providers(cfg)
        print("مفيش GEMINI_API_KEY في سيكرتس الريبو، فمفيش شغل حقيقي.")
        print("الصفحة هتفضل على آخر حالة محفوظة، وده اللي باين فيها.")
        return 0

    if mode == "review":
        # زرار «راجع النهاردة» في اللوحة بيوصل هنا: مراجعة بدري بدل تشغيل مهمة.
        store = StateStore(STATE, cfg.mode, cfg.model)
        db = DB(DB_PATH)
        db.seed_from_log(load_json(LOG, {}) or {}, store.snapshot().get("reviews"))
        reviewer = DailyReview(cfg, store, db, LLM(cfg), BASE / "data")
        result = reviewer.run(manual=True)
        state = payload(cfg, store, db)
        write_json(STATE, state)
        write_json(LOG, merged_log(state, db))
        write_page_files(state, db)
        print(f"مراجعة: {result.get('status')} — {result.get('message', '')}")
        return 0

    # المقترحات اللي محمد وافق عليها من المكتب بتتحول مهام فعلية قبل اختيار المهمة،
    # واللي رفضه بيتقفل ومش بيتنفذ. كل مقترح بيتعالج مرة واحدة بس.
    store = StateStore(STATE, cfg.mode, cfg.model)
    # فاصل اللفات بيتقاس من الحالة، فلازم بعد ما الـstore يتعمل — قبل كده
    # كان بيقع بـUnboundLocalError وكل لفة تفشل في 8 ثواني.
    gap = too_soon(store.snapshot(), MIN_RUN_GAP)
    if gap >= 0 and not FORCE_RUN:
        print(f"آخر تشغيل بدأ قبل {gap} دقيقة (الحد {MIN_RUN_GAP}) — "
              "اللفة دي تتخطى، والشركة بترجع في معادها.")
        return 0
    if gap >= 0:
        print(f"تشغيل من المكتب (force) — الشركة بتشتغل رغم إن آخر لفة "
              f"بدأت قبل {gap} دقيقة.")
    drained = proposals_mod.drain(store, TASKS)
    for item in drained["tasks"]:
        print(f"مقترح معتمد {item['proposal']} → مهمة {item['task']} في قسم {item['dept']}: {item['title']}")
    for pid in drained["rejected"]:
        print(f"مقترح مرفوض {pid}: مقفول ومش هيتنفذ.")

    tasks = load_json(TASKS, [])
    if not isinstance(tasks, list):
        print("tasks.json مش قايمة. مش هعمل حاجة.")
        return 0
    # المهام اللي بتتحط من المكتب/ميوز بتتكتب «queued» ساعات، والطابور لازم يشتغل عليها
    pending = [t for t in tasks if isinstance(t, dict) and t.get("status") in ("pending", "queued")]
    if not pending:
        if not demo:
            run_autohire(cfg, settings)
        refresh_providers(cfg)
        print("مفيش مهام مستنية في tasks.json.")
        # زرار «شغّل الشركة» لازم يعمل شغل بجد: لو الطابور فاضي، دورة المراجعة
        # هي الشغل الحقيقي (بتراجع النهاردة وتطلع مقترحات). التشغيل المجدول
        # بيفضل خفيف زي ما هو عشان ما يستهلكش توكن كل ساعة على الفاضي.
        if os.environ.get("GITHUB_EVENT_NAME", "") == "workflow_dispatch":
            print("التشغيل ده من المكتب — الشركة بتعمل مراجعة النهاردة بدل ما تقعد.")
            rev_db = DB(DB_PATH)
            rev_db.seed_from_log(load_json(LOG, {}) or {}, store.snapshot().get("reviews"))
            reviewer = DailyReview(cfg, store, rev_db, LLM(cfg), BASE / "data")
            result = reviewer.run(manual=True)
            print(f"مراجعة: {result.get('status')} — {result.get('message', '')}")
            if result.get("status") != "done":
                # حتى المراجعة مالقيتش يوم يستاهل. الشركة بتشتغل على خطوة حقيقية
                # عشان الزرار ما يرجعش «نجاح» والصفحة زي ما هي.
                print("مفيش مراجعة مستحقة — الشركة بتشتغل على خطوة تحسين فعلية.")
                last = run_one(cfg, store, rev_db, OFFICE_TASK)
                print(f"شغل المكتب: {last.get('status')} — {(last.get('goal') or last.get('request') or '')[:90]}")
            state = payload(cfg, store, rev_db)
            write_json(STATE, state)
            write_json(LOG, merged_log(state, rev_db))
            write_page_files(state, rev_db)
        return 0
    usage = start_new_day(store)
    if int(usage.get("runs", 0)) >= RUNS_PER_DAY:
        print(f"الكوتة اليومية خلصت ({usage.get('runs')}/{RUNS_PER_DAY}). الشركة ترجع بكرة.")
        return 0

    db = DB(DB_PATH)
    db.seed_from_log(load_json(LOG, {}) or {}, store.snapshot().get("reviews"))
    # الحالة بتتزامن مع قاعدة البيانات في أول كل تشغيل: لو الأرقام اللي في
    # state.json من يوم فات (تشغيل وقف قبل ما يكتب)، بتتصحّح هنا بدل ما الصفحة
    # تفضل شايفة عدّاد مليان والشركة شغالة عادي.
    sync_day_counters(store, db)
    day_cap = settings_caps(settings)["per_day"]
    # دفعة مهام في لفة واحدة: كل مهمة بتتقسم على أقسام وموظفين بالتوازي،
    # والدفعة بتقف بصراحة عند سقف التوكن اليومي أو سقف اللفات أو الوقت.
    batch = pending[:TASKS_PER_RUN]
    print(f"دفعة النهارده: {len(batch)} مهام من الطابور "
          f"(المستني كله {len(pending)})، توكن النهاردة {db.tokens_today()}/{day_cap}.")
    task = batch[0]
    status = "unknown"
    started = time.time()
    for task in batch:
        if int(usage.get("runs", 0)) >= RUNS_PER_DAY:
            print(f"سقف لفات اليوم خلص ({usage.get('runs')}/{RUNS_PER_DAY}) — "
                  "باقي الدفعة يستنى.")
            break
        left = batch_time_left(started)
        if not can_start_task(left):
            print(f"باقي وقت اللفة {int(left)} ثانية — مش كافي لمهمة كاملة "
                  f"({RUN_TIMEOUT}+{WRITE_MARGIN}). الدفعة وقفت وباقي الطابور يستنى.")
            break
        spent = db.tokens_today()
        if day_cap and day_cap - spent < BATCH_TOKEN_FLOOR:
            print(f"باقي التوكن اليومي {day_cap - spent} أقل من حد بدء مهمة "
                  f"({BATCH_TOKEN_FLOOR}) — الدفعة وقفت وباقي الطابور يستنى بكرة.")
            break
        last = run_one(cfg, store, db, str(task.get("request") or ""),
                       task.get("candidates"))
        status = apply_outcome(task, last)
        if counts_as_run(status):
            usage["runs"] = int(usage.get("runs", 0)) + 1
            store.update(lambda st: st["company"].__setitem__("usage", usage))
        write_json(TASKS, tasks)
        if status == "capped":
            # اللفة وقفت على سقف التوكن: مش لفة حقيقية، ومفيش فايدة نجرّب باقي
            # الدفعة — كل محاولة كانت بتحرق رقم من كوتة اليوم على الفاضي،
            # والمهمة اللي بعدها هتوقف على نفس السقف. الدفعة تقف هنا.
            print("الشركة وقفت على سقف الكرسي — باقي الدفعة يستنى.")
            break
        # الحالة والسجل بيتكتبوا بعد كل مهمة، مش في آخر اللفة بس: لو الجوب
        # اتقتل (سقف الوقت) الشغل اللي خلص لازم يفضل مسجّل، والتوكن ما يضيعش.
        state_now = payload(cfg, store, db)
        write_json(STATE, state_now)
        write_json(LOG, merged_log(state_now, db))
        write_page_files(state_now, db)
        print(f"مهمة {task.get('id')}: {status} — توكن النهاردة "
              f"{db.tokens_today()}/{day_cap}.")
        if status == "running":
            print("التشغيل لسه شغّال وخلص وقته — الدفعة وقفت هنا.")
            break

    # بعد الشغل: الشركة بتكبر لوحدها لو فيه فجوة حقيقية ومزود مجاني جاهز
    # (مش في وضع التجربة: التجربة ما تلمسش فريق الشركة الحقيقي)
    hired = {} if demo else run_autohire(cfg, settings)
    if hired.get("hired"):
        # الكرسي الجديد اتكتب في state.json على القرص؛ نعيد تحميله عشان
        # الكتابة الجاية متشيلهوش (الـstore في الذاكرة اتعمل قبل التوظيف).
        store.load()

    state = payload(cfg, store, db)
    write_json(STATE, state)
    write_json(LOG, merged_log(state, db))
    write_page_files(state, db)
    print(f"خلصت: {status} — {task.get('request', '')[:60]}")
    if task.get("deliverable"):
        print("التسليم:", task["deliverable"])
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception:  # noqa: BLE001 - أي عطل برمجي لازم يبان أحمر في الأكشنز
        traceback.print_exc()
        raise SystemExit(1)
