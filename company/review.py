"""المراجعة اليومية: الشركة بتبص على سجلّها كل يوم وتقترح تغيير واحد بس.

قواعد صارمة:
- اقتراح واحد في اليوم، مش لستة.
- كل الأرقام جاية من SQLite، مش من دماغ الموديل.
- سقف توكن يومي صريح للمراجعة نفسها.
- مفيش أي تغيير بيتطبّق غير لما محمد يوافق، والقرار (موافقة أو رفض) بيتسجل
  عشان الفكرة المرفوضة ما تتكررش.
"""
from __future__ import annotations

import json
import threading
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

from . import agents
from .seats import SEAT_BY_ID

REVIEW_SEAT = "product"
REVIEW_HOUR = 20  # بعد الساعة ٨ بالليل المراجعة تبقى مستحقة


def now_iso() -> str:
    return datetime.now().astimezone().replace(microsecond=0).isoformat()


def _day_bounds(day: str) -> tuple[str, str]:
    start = datetime.fromisoformat(day + "T00:00:00").astimezone()
    end = start + timedelta(days=1)
    return start.isoformat(), end.isoformat()


class DailyReview:
    def __init__(self, cfg, store, db, llm, data_dir: Path) -> None:
        self.cfg = cfg
        self.store = store
        self.db = db
        self.llm = llm
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.cap = int(getattr(cfg, "review_token_cap", 1500) or 1500)

    # ------------------------------------------------------------------ متى تجيب نتيجة
    def target_date(self) -> str | None:
        """آخر يوم فيه شغل ولسه ماتراجعش (النهاردة أو أي يوم فات في آخر أسبوع)."""
        today = date.today()
        reviewed = self.db.review_dates()
        for back in range(0, 7):
            day = (today - timedelta(days=back)).isoformat()
            if day in reviewed:
                continue
            start, end = _day_bounds(day)
            if self.db.steps_between(start, end):
                if back == 0 and datetime.now().hour < REVIEW_HOUR:
                    continue  # النهاردة لسه بدري، نستنى لبعد الساعة ٨
                return day
        return None

    # ------------------------------------------------------------------ التشغيل
    def run(self, day: str | None = None, manual: bool = False) -> dict:
        if not self._lock.acquire(blocking=False):
            return {"status": "busy", "message": "المراجعة شغالة دلوقتي."}
        try:
            day = day or self.target_date()
            if not day:
                return {"status": "skip", "message": "مفيش يوم محتاج مراجعة دلوقتي."}
            if self.db.review_for_date(day):
                return {"status": "skip", "message": f"يوم {day} اتراجع خلاص."}
            spent = self.db.tokens_today(REVIEW_SEAT)
            if spent >= self.cap and not manual:
                return {"status": "skip", "message": f"سقف المراجعة اليومي ({self.cap} توكن) خلص."}
            digest = self.build_digest(day)
            if not digest["steps_total"]:
                return {"status": "skip", "message": "مفيش شغل في اليوم ده يتراجع."}

            self.store.set_seat(REVIEW_SEAT, status="working", task=f"بيراجع يوم {day}")
            step_id = "step-" + uuid.uuid4().hex[:10]
            seat_row = self.store.seat(REVIEW_SEAT)
            self.db.add_step(step_id, "review-" + day, REVIEW_SEAT, seat_row["name"],
                             seat_row["role"], f"مراجعة يوم {day}", "daily_review")
            try:
                result = agents.daily_review(self.llm, digest, self._past_rejections())
            except Exception as exc:
                self.db.finish_step(step_id, f"خطأ: {exc}", 0, 0, self.cfg.mode,
                                    status="failed")
                raise
            usage = result.get("usage") or {}
            tokens = int(usage.get("in", 0)) + int(usage.get("out", 0))
            self.db.finish_step(step_id, result.get("raw", ""), usage.get("in", 0),
                                usage.get("out", 0), usage.get("mode", self.cfg.mode),
                                model=usage.get("model", ""))
            self.store.add_tokens(REVIEW_SEAT, tokens)

            data = result["data"]
            review_id = "rev-" + uuid.uuid4().hex[:8]
            repeat_of = self._repeat_of(data.get("title", ""))
            self.db.add_review(
                review_id=review_id, review_date=day, digest=json.dumps(digest, ensure_ascii=False),
                title=data.get("title", ""), body=data.get("body", ""), kind=data.get("kind", ""),
                target=data.get("target", ""), status="pending", tokens=tokens,
                mode=usage.get("mode", self.cfg.mode), repeat_of=repeat_of,
                why=data.get("why", ""),
            )
            entry = {
                "id": review_id, "date": day, "title": data.get("title", ""),
                "body": data.get("body", ""), "why": data.get("why", ""),
                "kind": data.get("kind", ""),
                "target": data.get("target", ""), "status": "pending",
                "created_at": now_iso(), "tokens": tokens, "repeat_of": repeat_of,
            }

            def add_to_state(st: dict) -> None:
                items = st.setdefault("reviews", [])
                items.insert(0, dict(entry))
                del items[12:]

            self.store.update(add_to_state)
            self.store.set_seat(REVIEW_SEAT, status="done", task="",
                                last_summary=f"مراجعة {day}: {data.get('title', '')[:60]}")
            def _idle() -> None:
                if self.store.seat(REVIEW_SEAT).get("status") == "done":
                    self.store.set_seat(REVIEW_SEAT, status="idle", task="")
            threading.Timer(12, _idle).start()
            return {"status": "done", "review": self.db.review_for_date(day)}
        except Exception as exc:  # noqa: BLE001
            self.store.set_seat(REVIEW_SEAT, status="idle", task="", last_summary=f"وقف: {exc}"[:120])
            return {"status": "error", "message": str(exc)}
        finally:
            self._lock.release()

    # ------------------------------------------------------------------ الأرقام
    def build_digest(self, day: str) -> dict:
        start, end = _day_bounds(day)
        runs = self.db.runs_between(start, end)
        steps = self.db.steps_between(start, end)
        by_seat: dict[str, dict] = {}
        for step in steps:
            key = step.get("seat_name") or step.get("seat_id") or "؟"
            row = by_seat.setdefault(key, {"steps": 0, "tokens": 0, "failed": 0})
            row["steps"] += 1
            row["tokens"] += int(step.get("tokens") or 0)
            if step.get("status") == "failed":
                row["failed"] += 1
        failures = [
            {"seat": s.get("seat_name"), "task": s.get("task"), "error": (s.get("output") or "")[:180]}
            for s in steps if s.get("status") == "failed"
        ][:5]
        proposals = self.db.proposals_between(start, end)
        return {
            "date": day,
            "runs_total": len(runs),
            "runs_done": sum(1 for r in runs if r.get("status") == "done"),
            "runs_failed": sum(1 for r in runs if r.get("status") == "failed"),
            "tokens_total": sum(int(s.get("tokens") or 0) for s in steps),
            "steps_total": len(steps),
            "seats": [{"name": k, **v} for k, v in by_seat.items()],
            "failures": failures,
            "proposals_created": len(proposals),
            "proposals_rejected": sum(1 for p in proposals if "مرفوض" in (p.get("status") or "")),
        }

    def _past_rejections(self) -> list[str]:
        return [r["title"] for r in self.db.reviews(20) if r.get("status") == "rejected"]

    def _repeat_of(self, title: str) -> str:
        """لو الاقتراح الجديد شبه اقتراح مرفوض قبل كده، بنعلّم عليه."""
        words = set(w for w in (title or "").split() if len(w) > 2)
        if not words:
            return ""
        for old in self.db.reviews(30):
            if old.get("status") != "rejected":
                continue
            old_words = set(w for w in (old.get("title") or "").split() if len(w) > 2)
            if not old_words:
                continue
            overlap = len(words & old_words) / max(1, len(words | old_words))
            if overlap >= 0.6:
                return old.get("title", "")
        return ""

    # ------------------------------------------------------------------ القرار
    def decide(self, review_id: str, approved: bool, note: str = "") -> dict:
        review = self.db.get_review(review_id)
        if not review:
            return {"status": "error", "message": "مفيش مراجعة بالرقم ده."}
        if review.get("status") != "pending":
            return {"status": "error", "message": "المراجعة دي اتقرر فيها خلاص."}
        applied = False
        apply_note = ""
        if approved:
            applied, apply_note = self.apply(review)
        status = "approved" if approved else "rejected"
        self.db.decide_review(review_id, status, note or ("اتعتمد" if approved else "مرفوض"),
                              applied, apply_note)
        def mark(st: dict) -> None:
            for item in st.get("reviews", []):
                if item.get("id") == review_id:
                    item.update({"status": status, "decision_note": note or "",
                                 "applied": applied, "apply_note": apply_note})

        self.store.update(mark)
        return {"status": status, "applied": applied, "note": apply_note}

    def apply(self, review: dict) -> tuple[bool, str]:
        """التطبيق الميكانيكي الآمن: تعديل تعليمات وكيل. غير كده يتسجل للمتابعة."""
        kind = (review.get("kind") or "").strip()
        target = (review.get("target") or "").strip()
        body = (review.get("body") or "").strip()
        applicable = set(agents.REGISTRY) | set(SEAT_BY_ID) | {"product"}
        if kind in ("prompt_fix", "تعليمات") and target in applicable and body:
            path = self.data_dir / "prompts.json"
            try:
                data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
            except (OSError, ValueError):
                data = {}
            data.setdefault(target, []).append(body)
            data[target] = data[target][-5:]
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            return True, f"اتضافت تعليمات جديدة لـ {target} في data/prompts.json"
        return False, ("اتعتمد، بس محتاج تنفيذ من إنستنكت (التغيير مش تعديل تعليمات لواحد من: "
                       + ", ".join(sorted(applicable)) + ").")
