"""ملف الحالة — المصدر الوحيد للحقيقة. أي حد بيقرا أو يكتب منه بس."""
from __future__ import annotations

import json
import os
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from .seats import DEPARTMENTS, SEATS


def now_iso() -> str:
    return datetime.now().astimezone().replace(microsecond=0).isoformat()


def init_state(mode: str, model: str) -> dict:
    seats = []
    for seat in SEATS:
        seats.append({
            "id": seat["id"],
            "name": seat["name"],
            "role": seat["role"],
            "dept": seat["dept"],
            "kind": seat["kind"],
            "duty": seat.get("duty", ""),
            "manager": bool(seat.get("manager")),
            "hired": bool(seat.get("hired")),
            "gender": seat.get("gender", ""),
            "status": "idle",
            "task": "",
            "tokens": 0,
            "last_summary": "",
            "updated_at": now_iso(),
        })
    return {
        "company": {
            "name": "شركة محمد",
            "owner": "محمد",
            "version": "1.0.0",
            "mode": mode,
            "model": model,
            "created_at": now_iso(),
            "updated_at": now_iso(),
        },
        "departments": DEPARTMENTS,
        "totals": {"tasks_done": 0, "tasks_failed": 0, "running": False},
        "seats": seats,
        "proposals": [],
        "reviews": [],
        "handoffs": [],
        "last_run": None,
    }


class StateStore:
    def __init__(self, path: Path, mode: str = "dry", model: str = "") -> None:
        self.path = Path(path)
        self.lock = threading.RLock()
        self.mode = mode
        self.model = model
        self.data: dict = {}
        self.load()

    # --- قراءة وكتابة
    def load(self) -> dict:
        with self.lock:
            if self.path.exists():
                try:
                    self.data = json.loads(self.path.read_text(encoding="utf-8"))
                    if not isinstance(self.data, dict) or "seats" not in self.data:
                        raise ValueError("bad state")
                except (OSError, ValueError, json.JSONDecodeError):
                    try:
                        backup = self.path.with_suffix(
                            ".json.bak-" + datetime.now().strftime("%Y%m%d%H%M%S"))
                        backup.write_bytes(self.path.read_bytes())
                        print(f"[حالة] state.json بايظ — اتحفظت نسخة في {backup.name} "
                              "والحالة اتصفّرت.")
                    except OSError:
                        pass
                    self.data = init_state(self.mode, self.model)
            else:
                self.data = init_state(self.mode, self.model)
            self._sync_company()
            self._write()
            return self.data

    def _sync_company(self) -> None:
        company = self.data.setdefault("company", {})
        company["mode"] = self.mode
        company["model"] = self.model
        self.data["departments"] = DEPARTMENTS
        self.data.setdefault("handoffs", [])
        self.data.setdefault("reviews", [])
        # أي كرسي جديد في seats.py بيتضاف، والمتعيّن بيتحدّث من غير ما نمسح الحالة القديمة
        live_ids = {seat["id"] for seat in SEATS}
        self.data["seats"] = [s for s in self.data.get("seats", [])
                              if s.get("id") in live_ids]
        # تشغيل وقع أو عملية قفلت قبل ما المؤقّت يرجّع الكراسي idle:
        # الحالة المحفوظة ما تفضلش «شغال/خلّص» للأبد والمكتب بيوريها كده.
        # التحميل بيحصل عند بدء عملية جديدة (أو بعد ما تشغيل خلص)، فمفيش
        # شغل حي دلوقتي: أي «شغال» محفوظة هي بقايا تشغيل وقع.
        self.data.setdefault("totals", {})["running"] = False
        for row in self.data["seats"]:
            if row.get("status") in ("working", "waiting", "done"):
                row["status"] = "idle"
                row["task"] = ""
        known = {s.get("id") for s in self.data.get("seats", [])}
        by_id = {s.get("id"): s for s in self.data.get("seats", [])}
        for seat in SEATS:
            if seat["id"] in by_id:
                row = by_id[seat["id"]]
                row["name"] = seat["name"]
                row["role"] = seat["role"]
                row["dept"] = seat["dept"]
                row["kind"] = seat["kind"]
                row["duty"] = seat.get("duty", "")
                row["manager"] = bool(seat.get("manager"))
                row["hired"] = bool(seat.get("hired"))
                row["gender"] = seat.get("gender", "")
                if seat.get("provider"):
                    row["provider"] = seat["provider"]
                    row["model"] = seat.get("model", "")
                continue
            if seat["id"] not in known:
                self.data["seats"].append({
                    "id": seat["id"], "name": seat["name"], "role": seat["role"],
                    "dept": seat["dept"], "kind": seat["kind"], "duty": seat.get("duty", ""),
                    "manager": bool(seat.get("manager")),
                    "hired": bool(seat.get("hired")),
                    "gender": seat.get("gender", ""),
                    "status": "idle", "task": "", "tokens": 0, "last_summary": "",
                    "updated_at": now_iso(),
                })

    def _write(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(f".json.{os.getpid()}.{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def snapshot(self) -> dict:
        with self.lock:
            return json.loads(json.dumps(self.data, ensure_ascii=False))

    def update(self, fn: Callable[[dict], Any]) -> dict:
        """تعديل آمن: بنقفل، بنعدّل، بنكتب، وبعدين بنرجع نسخة."""
        with self.lock:
            fn(self.data)
            self.data["company"]["updated_at"] = now_iso()
            self._write()
            return json.loads(json.dumps(self.data, ensure_ascii=False))

    # --- مساعدات
    def seat(self, seat_id: str) -> dict:
        for seat in self.data.get("seats", []):
            if seat["id"] == seat_id:
                return seat
        raise KeyError(seat_id)

    def set_seat(self, seat_id: str, **fields) -> None:
        def mutate(state: dict) -> None:
            for seat in state.get("seats", []):
                if seat["id"] == seat_id:
                    seat.update(fields)
                    seat["updated_at"] = now_iso()
                    return
        self.update(mutate)

    def add_tokens(self, seat_id: str, tokens: int) -> None:
        """بيزوّد توكن الكرسي (الكل) وتوكن النهاردة كمان.

        قبل كده كان بيزوّد عدّاد الكرسي الكلي بس، فـ«توكن النهاردة» في
        الصفحة يفضل واقف على رقم بداية اللفة لحد اللفة اللي بعدها.
        """
        tokens = int(tokens)
        def mutate(state: dict) -> None:
            totals = state.setdefault("totals", {})
            totals["tokens_today"] = int(totals.get("tokens_today", 0)) + tokens
            for seat in state.get("seats", []):
                if seat["id"] == seat_id:
                    seat["tokens"] = int(seat.get("tokens", 0)) + tokens
                    if seat.get("kind") != "human":
                        seat["tokens_today"] = int(seat.get("tokens_today", 0)) + tokens
                    seat["updated_at"] = now_iso()
                    return
        self.update(mutate)

    def set_totals(self, **fields) -> None:
        self.update(lambda state: state.setdefault("totals", {}).update(fields))

    def set_last_run(self, payload: dict | None) -> None:
        self.update(lambda state: state.__setitem__("last_run", payload))

    def set_last_ask(self, payload: dict | None) -> None:
        """آخر سؤال: نفس مكان last_run بس للسؤال اللي رايح للمدير أو لكرسي."""
        self.update(lambda state: state.__setitem__("last_ask", payload))

    def add_handoff(self, from_id: str, to_id: str, label: str) -> None:
        """تسليم شغل من كرسي لكرسي — الكلاب بتمشي على السجل ده."""
        def mutate(state: dict) -> None:
            items = state.setdefault("handoffs", [])
            items.insert(0, {
                "id": "ho-" + uuid.uuid4().hex[:10],
                "from": from_id,
                "to": to_id,
                "label": (label or "")[:90],
                "at": now_iso(),
            })
            del items[40:]
        self.update(mutate)

    def add_proposal(self, proposal: dict) -> None:
        def mutate(state: dict) -> None:
            items = state.setdefault("proposals", [])
            items.insert(0, proposal)
            del items[40:]
        self.update(mutate)

    def update_proposal(self, proposal_id: str, **fields) -> None:
        def mutate(state: dict) -> None:
            for item in state.get("proposals", []):
                if item.get("id") == proposal_id:
                    item.update(fields)
        self.update(mutate)

    def reset_statuses(self) -> None:
        def mutate(state: dict) -> None:
            for seat in state.get("seats", []):
                if seat.get("status") in ("working", "waiting"):
                    seat["status"] = "idle"
                    seat["task"] = ""
        self.update(mutate)
