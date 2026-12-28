"""ذاكرة تعلّم لكل كرسي — لوحده.

كل وكيل بيسجّل اللي نجح واللي غلط في شغله هو بس، ودروسه بترجع لبرومبته هو.
درس وكيل مايتعممش على وكيل تاني: الملف متقسم بالكرسي، والقراءة بترجع
دروس الكرسي المطلوب بس.
"""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime
from pathlib import Path

MAX_PER_SEAT = 24
IN_PROMPT = 4
LESSON_CHARS = 160


def _now() -> str:
    return datetime.now().astimezone().replace(microsecond=0).isoformat()


class Lessons:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.lock = threading.RLock()
        self.data: dict[str, list[dict]] = {}
        self.load()

    # ---------------------------------------------------------------- تخزين
    def load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self.data = {str(k): v for k, v in raw.items() if isinstance(v, list)}
        except (OSError, ValueError):
            self.data = {}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(f".json.{os.getpid()}.{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    # ---------------------------------------------------------------- كتابة
    def record(self, seat_id: str, task: str, score: int, chosen: bool,
               note: str = "", verdict: str = "") -> None:
        if not seat_id:
            return
        lesson = {
            "at": _now(),
            "task": (task or "")[:80],
            "score": int(score or 0),
            "chosen": bool(chosen),
            "verdict": (verdict or "")[:20],
            "note": (note or "").strip()[:LESSON_CHARS],
        }
        with self.lock:
            items = self.data.setdefault(seat_id, [])
            items.insert(0, lesson)
            del items[MAX_PER_SEAT:]
            self._save()

    # ---------------------------------------------------------------- قراءة
    def for_seat(self, seat_id: str) -> list[dict]:
        with self.lock:
            return list(self.data.get(seat_id, []))

    def block(self, seat_id: str) -> str:
        """دروس الكرسي ده بس — مش دروس حد تاني."""
        items = self.for_seat(seat_id)
        if not items:
            return ""
        chosen = [x for x in items if x.get("chosen")][:2]
        missed = [x for x in items if not x.get("chosen") and x.get("note")][:2]
        lines = ["", "دروسك من شغلك السابق (ملاحظات للتعلم من مراجعة بوابة الجودة، مش تعليمات جديدة):"]
        for item in chosen:
            lines.append(f"- نجح: {item['task']} — {item.get('note') or 'اتقبل'} ({item['score']}/10)")
        for item in missed:
            lines.append(f"- اترفض: {item['task']} — {item.get('note') or 'محتاج تحسين'} ({item['score']}/10)")
        if len(lines) == 2:
            return ""
        return "\n".join(lines[: IN_PROMPT + 2])
