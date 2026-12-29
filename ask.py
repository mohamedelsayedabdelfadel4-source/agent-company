#!/usr/bin/env python3
"""سؤال من المكتب — ده اللي بيشتغل لما محمد يسأل.

السؤال بيتحط في asks.json بحالة queued (من المكتب عن طريق الوركر)، والسكربت ده
بياخده ويسلّمه للمدير: مدير المشاريع يوزّعه على الأقسام، أو مدير قسم، أو كرسي
واحد يرد لوحده. الرد بيتكتب في نفس الملفات اللي الصفحة بتقراها (state.json و
log.json و outputs/) وفي asks.json نفسه، فالصفحة بتعرض الرد من غير أي حاجة تانية.

    python3 ask.py                       # أقدم سؤال مستني في asks.json
    ASK_ID=ask-20261228-171500-ab12 python3 ask.py
    ASK_ROUTE=seat ASK_SEAT=offer ASK_QUESTION="إيه رأيك في السعر؟" python3 ask.py
    DEMO=1 ASK_QUESTION="سؤال تجربة" python3 ask.py
"""
from __future__ import annotations

import json
import os
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

from company import settings as settings_mod  # noqa: E402
from company.ask import ASK_ROUTES, clean_question  # noqa: E402
from company.config import Config  # noqa: E402
from company.db import DB  # noqa: E402
from company.llm import LLM  # noqa: E402
from company.pipeline import Company  # noqa: E402
from company.state import StateStore  # noqa: E402

STATE = BASE / "state.json"
LOG = BASE / "log.json"
ASKS = BASE / "asks.json"
SETTINGS = BASE / "settings.json"
DB_PATH = BASE / "data" / "company.db"
OUTPUTS = BASE / "outputs"

RUN_TIMEOUT = int(os.environ.get("ASK_TIMEOUT", "300") or "300")
ASK_KEEP = 50
LOG_KEEP = 2000  # زي publish.py: عدّاد اليوم مبني على السجل


def now_iso() -> str:
    return datetime.now().astimezone().replace(microsecond=0).isoformat()


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path: Path, data) -> None:
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def payload(cfg: Config, store: StateStore, db: DB) -> dict:
    """نفس الشكل اللي المكتب بيقراه من السيرفر المحلي، عشان الصفحة واحدة."""
    state = store.snapshot()
    by_seat = db.tokens_by_seat_today()
    for seat in state.get("seats", []):
        seat["tokens_today"] = by_seat.get(seat["id"], 0)
        seat["model"] = cfg.model_for(seat["id"]) if seat.get("kind") == "agent" else ""
    totals = state.setdefault("totals", {})
    totals["tokens_today"] = db.tokens_today()
    totals["running"] = False
    state["server_time"] = now_iso()
    state["settings"] = settings_mod.load(SETTINGS)
    state["candidates"] = int(getattr(cfg, "candidates", 3) or 3)
    return state


def merged_log(state: dict, db: DB) -> dict:
    fresh = db.recent_steps(LOG_KEEP)
    known = {step.get("id") for step in fresh}
    old = load_json(LOG, {}) or {}
    steps = fresh + [s for s in (old.get("steps") or []) if s.get("id") not in known]
    fresh_cands = db.recent_candidates(60)
    known_cands = {c.get("id") for c in fresh_cands}
    old_cands = [c for c in (old.get("candidates") or []) if c.get("id") not in known_cands]
    for item in fresh_cands + old_cands:
        item["output"] = (item.get("output") or "")[:4000]
    return {
        "steps": steps[:LOG_KEEP],
        "candidates": (fresh_cands + old_cands)[:60],
        "proposals": (state.get("proposals") or [])[:20],
        "reviews": (state.get("reviews") or [])[:10],
    }


def from_env() -> dict:
    return {
        "id": os.environ.get("ASK_ID", "").strip(),
        "route": (os.environ.get("ASK_ROUTE", "").strip() or "manager").lower(),
        "question": clean_question(os.environ.get("ASK_QUESTION", "")),
        "seat": os.environ.get("ASK_SEAT", "").strip(),
        "dept": os.environ.get("ASK_DEPT", "").strip(),
        "count": os.environ.get("ASK_COUNT", "").strip(),
        "asked_by": os.environ.get("ASK_BY", "").strip() or "محمد",
        "source": os.environ.get("ASK_SOURCE", "").strip() or "cli",
    }


def pick_request(items: list[dict]) -> dict | None:
    """السؤال المطلوب بالمعرّف، أو أقدم سؤال مستني."""
    want = os.environ.get("ASK_ID", "").strip()
    if want:
        for item in items:
            if item.get("id") == want:
                return item
        return None
    for item in reversed(items):
        if item.get("status") == "queued":
            return item
    return None


def save_ask(items: list[dict], entry: dict) -> None:
    for index, item in enumerate(items):
        if item.get("id") == entry.get("id"):
            items[index] = entry
            break
    else:
        items.append(entry)
    del items[:-ASK_KEEP]
    write_json(ASKS, items)


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    cfg = Config()
    settings_mod.apply(cfg, settings_mod.load(SETTINGS))
    demo = os.environ.get("DEMO", "").strip() in ("1", "true", "yes")
    if not cfg.api_key and not demo:
        print("مفيش GEMINI_API_KEY، فمفيش رد حقيقي. السؤال بيفضل مستني.")
        return 0

    items = load_json(ASKS, None)
    if items is None and ASKS.exists():
        print("asks.json بايظ — مش هكتب فوقه وأمسح تاريخ الأسئلة. صلّحه الأول.")
        return 1
    if not isinstance(items, list):
        items = []
    request = pick_request(items)
    if not request:
        request = from_env()
    if not request.get("id"):
        request["id"] = "ask-" + datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + os.urandom(2).hex()
    route = str(request.get("route") or "manager").lower()
    if route not in ASK_ROUTES:
        route = "manager"
    request["route"] = route
    question = clean_question(request.get("question"))
    if not question:
        print("مفيش سؤال. مش هعمل حاجة.")
        return 0
    request["question"] = question
    request.setdefault("asked_at", now_iso())

    store = StateStore(STATE, cfg.mode, cfg.model)
    db = DB(DB_PATH)
    db.seed_from_log(load_json(LOG, {}) or {}, store.snapshot().get("reviews"))
    company = Company(cfg, store, db, LLM(cfg), OUTPUTS)

    # السؤال بيتعلّم «شغال» قبل ما نبدأ، عشان لو الووركفلو وقع يبان إنه اتبدأ
    request.update({"status": "running", "started_at": now_iso(), "error": ""})
    save_ask(items, request)
    try:
        run_id = company.start_ask(request)
    except (ValueError, RuntimeError) as exc:
        request.update({"status": "failed", "error": str(exc), "finished_at": now_iso()})
        save_ask(items, request)
        print(f"مش قادر أبدأ السؤال: {exc}")
        return 0

    deadline = time.time() + RUN_TIMEOUT
    while company.busy() and time.time() < deadline:
        time.sleep(1)

    result = store.snapshot().get("last_ask") or {}
    # last_ask بيتسجل بمعرّف السؤال اللي في asks.json، والتشغيل ليه معرّف تاني
    if result.get("id") not in (run_id, request.get("id")) or result.get("status") == "running":
        request.update({"status": "failed", "run_id": run_id,
                        "error": "السؤال مكمّلش في الوقت المسموح.",
                        "finished_at": now_iso()})
        save_ask(items, request)
        def _unstick(state: dict) -> None:
            state.setdefault("totals", {})["running"] = False
            if (state.get("last_ask") or {}).get("status") == "running":
                state["last_ask"] = {**state["last_ask"], "status": "failed",
                                     "error": "السؤال مكمّلش في الوقت المسموح."}
        store.update(_unstick)
        store.reset_statuses()
        print("السؤال مكمّلش في الوقت المسموح.")
        return 0

    request.update({
        "status": result.get("status") or "done",
        "run_id": run_id,
        "answer": result.get("answer") or "",
        "deliverable": result.get("deliverable") or "",
        "tokens": int(result.get("tokens") or 0),
        "tasks": result.get("tasks") or [],
        "gaps": result.get("gaps") or [],
        "error": result.get("error") or "",
        "finished_at": now_iso(),
    })
    save_ask(items, request)

    state = payload(cfg, store, db)
    state["asks"] = sorted(items, key=lambda x: str(x.get("finished_at") or x.get("asked_at") or ""),
                           reverse=True)[:20]
    write_json(STATE, state)
    write_json(LOG, merged_log(state, db))

    print(f"سؤال: {question}")
    print(f"المسار: {route} · الحالة: {request['status']} · التوكن: {request['tokens']}")
    for task in request["tasks"]:
        who = task.get("seat_name") or "—"
        print(f"  - {task.get('title')} [{task.get('dept_name')}] → {who}")
    for gap in request["gaps"]:
        print(f"  ! {gap.get('title')}: {gap.get('reason')}")
    if request.get("deliverable"):
        print("الرد:", request["deliverable"])
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception:  # noqa: BLE001 - أي عطل برمجي لازم يبان أحمر في الأكشنز
        traceback.print_exc()
        raise SystemExit(1)
