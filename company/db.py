"""سجل SQLite: كل مهمة، كل نتيجة، وكل توكن — عشان تعرف مين بيشتغل ومين بيحرق."""
from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

CAIRO = ZoneInfo("Africa/Cairo")

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY,
  request TEXT NOT NULL,
  status TEXT NOT NULL,
  mode TEXT,
  model TEXT,
  tokens INTEGER DEFAULT 0,
  started_at TEXT,
  finished_at TEXT,
  error TEXT
);
CREATE TABLE IF NOT EXISTS steps (
  id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL,
  seat_id TEXT,
  seat_name TEXT,
  role TEXT,
  task TEXT,
  task_key TEXT DEFAULT '',
  output TEXT,
  tokens_in INTEGER DEFAULT 0,
  tokens_out INTEGER DEFAULT 0,
  tokens INTEGER DEFAULT 0,
  mode TEXT,
  model TEXT DEFAULT '',
  status TEXT,
  started_at TEXT,
  ended_at TEXT
);
CREATE TABLE IF NOT EXISTS proposals (
  id TEXT PRIMARY KEY,
  seat_id TEXT,
  title TEXT,
  body TEXT,
  why TEXT,
  status TEXT,
  created_at TEXT
);
CREATE TABLE IF NOT EXISTS reviews (
  id TEXT PRIMARY KEY,
  review_date TEXT UNIQUE,
  created_at TEXT,
  digest TEXT,
  title TEXT,
  body TEXT,
  why TEXT,
  kind TEXT,
  target TEXT,
  status TEXT,
  decided_at TEXT,
  decision_note TEXT,
  applied INTEGER DEFAULT 0,
  apply_note TEXT,
  repeat_of TEXT,
  tokens INTEGER DEFAULT 0,
  mode TEXT
);
CREATE TABLE IF NOT EXISTS candidates (
  id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL,
  task_key TEXT DEFAULT '',
  seat_id TEXT,
  seat_name TEXT,
  role TEXT,
  output TEXT,
  score INTEGER DEFAULT 0,
  chosen INTEGER DEFAULT 0,
  note TEXT,
  status TEXT,
  tokens INTEGER DEFAULT 0,
  mode TEXT,
  created_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_steps_run ON steps(run_id);
CREATE INDEX IF NOT EXISTS idx_candidates_run ON candidates(run_id);
CREATE INDEX IF NOT EXISTS idx_steps_started ON steps(started_at);
"""


def now_iso() -> str:
    return datetime.now().astimezone().replace(microsecond=0).isoformat()


def today_start_iso() -> str:
    start = datetime.now(CAIRO).replace(hour=0, minute=0, second=0, microsecond=0)
    return start.isoformat()


def _parse_iso(value) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(str(value or ""))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


class DB:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        with self.lock:
            self.conn.executescript(SCHEMA)
            try:
                self.conn.execute("ALTER TABLE steps ADD COLUMN task_key TEXT DEFAULT ''")
            except sqlite3.OperationalError:
                pass
            try:
                self.conn.execute("ALTER TABLE reviews ADD COLUMN why TEXT")
            except sqlite3.OperationalError:
                pass
            try:
                self.conn.execute("ALTER TABLE steps ADD COLUMN model TEXT DEFAULT ''")
            except sqlite3.OperationalError:
                pass
            self.conn.commit()

    def _exec(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        with self.lock:
            cur = self.conn.execute(sql, params)
            self.conn.commit()
            return cur

    # --- runs
    def start_run(self, run_id: str, request: str, mode: str, model: str) -> None:
        self._exec(
            "INSERT INTO runs (id, request, status, mode, model, started_at) VALUES (?,?,?,?,?,?)",
            (run_id, request, "running", mode, model, now_iso()),
        )

    def finish_run(self, run_id: str, status: str, tokens: int = 0, error: str | None = None) -> None:
        self._exec(
            "UPDATE runs SET status=?, tokens=?, finished_at=?, error=? WHERE id=?",
            (status, int(tokens), now_iso(), error, run_id),
        )

    def get_run(self, run_id: str) -> dict | None:
        rows = self._exec("SELECT * FROM runs WHERE id=?", (run_id,)).fetchall()
        return dict(rows[0]) if rows else None

    # --- steps
    def add_step(self, step_id: str, run_id: str, seat_id: str, seat_name: str, role: str, task: str,
                 task_key: str = "") -> None:
        self._exec(
            "INSERT INTO steps (id, run_id, seat_id, seat_name, role, task, task_key, status, started_at)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (step_id, run_id, seat_id, seat_name, role, task, task_key, "working", now_iso()),
        )

    def finish_step(self, step_id: str, output: str, tokens_in: int, tokens_out: int, mode: str,
                    status: str = "done", model: str = "") -> None:
        self._exec(
            "UPDATE steps SET output=?, tokens_in=?, tokens_out=?, tokens=?, mode=?, model=?, status=?,"
            " ended_at=? WHERE id=?",
            (output, int(tokens_in), int(tokens_out), int(tokens_in) + int(tokens_out), mode, model,
             status, now_iso(), step_id),
        )

    def recent_steps(self, limit: int = 40) -> list[dict]:
        rows = self._exec(
            "SELECT id, run_id, seat_id, seat_name, role, task, tokens, mode, model, status, started_at,"
            " ended_at FROM steps ORDER BY started_at DESC LIMIT ?", (int(limit),)
        ).fetchall()
        return [dict(r) for r in rows]

    def steps_for_seat(self, seat_id: str, limit: int = 30) -> list[dict]:
        """كل اللي الكرسي ده عمله، ومعاه الناتج نفسه (كود أو نص)."""
        rows = self._exec(
            "SELECT id, run_id, seat_id, seat_name, role, task, task_key, output, tokens, mode, model,"
            " status, started_at, ended_at FROM steps WHERE seat_id=? ORDER BY started_at DESC LIMIT ?",
            (seat_id, int(limit)),
        ).fetchall()
        return [dict(r) for r in rows]

    def run_steps(self, run_id: str) -> list[dict]:
        rows = self._exec(
            "SELECT * FROM steps WHERE run_id=? ORDER BY started_at ASC", (run_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    def _tokens_since(self, start: datetime, seat_id: str | None = None) -> int:
        # بنقرا صفوف آخر يومين تقريبًا وبنقارن كتواريخ حقيقية، لأن مقارنة
        # النصوص بين +00:00 و+02:00 بتغلط حوالين نص الليل.
        floor = (start - timedelta(days=2)).astimezone(timezone.utc).isoformat()
        if seat_id:
            rows = self._exec(
                "SELECT started_at, tokens FROM steps WHERE started_at>=? AND seat_id=? "
                "AND COALESCE(mode,'')<>'dry'", (floor, seat_id)).fetchall()
        else:
            rows = self._exec(
                "SELECT started_at, tokens FROM steps WHERE started_at>=? "
                "AND COALESCE(mode,'')<>'dry'", (floor,)).fetchall()
        total = 0
        for row in rows:
            at = _parse_iso(row["started_at"])
            if at is not None and at >= start:
                total += int(row["tokens"] or 0)
        return total

    def tokens_today(self, seat_id: str | None = None) -> int:
        """التوكن اللي بيتحسب على السقوف، من نص ليل UTC.

        مرجع اليوم بقى UTC — نفس مرجع كوتة اللفات في publish.RUNS_PER_DAY — عشان
        اليوم ما يتقفلش في مكان ويتفتحش في مكان تاني، والعدادات تتصفّر مرة واحدة.

        خطوات وضع التجربة مش بتتحسب: مفيش موديل اشتغل ولا توكن حقيقي اتصرف.
        """
        start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        return self._tokens_since(start, seat_id)

    def tokens_by_seat_today(self) -> dict[str, int]:
        start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        floor = (start - timedelta(days=2)).astimezone(timezone.utc).isoformat()
        rows = self._exec(
            "SELECT seat_id, started_at, tokens FROM steps WHERE started_at>=? "
            "AND COALESCE(mode,'')<>'dry'", (floor,)).fetchall()
        out: dict[str, int] = {}
        for row in rows:
            at = _parse_iso(row["started_at"])
            if at is not None and at >= start and row["seat_id"]:
                out[row["seat_id"]] = out.get(row["seat_id"], 0) + int(row["tokens"] or 0)
        return out

    def seed_from_log(self, log: dict, reviews: list[dict] | None = None) -> int:
        """بيزرع خطوات log.json في قاعدة فاضية.

        على GitHub Actions قاعدة البيانات بتتولد من الصفر كل تشغيل (data/
        مش في الريبو)، فمن غير البذرة دي سقوف اليوم والكرسي بتتصفر كل
        ٥ دقايق ومش بتتنفذ أصلًا. log.json هو السجل المرفوع، فبنرجّع منه.
        """
        inserted = 0
        with self.lock:
            for step in (log or {}).get("steps") or []:
                if not isinstance(step, dict) or not step.get("id"):
                    continue
                cur = self.conn.execute(
                    "INSERT OR IGNORE INTO steps (id, run_id, seat_id, seat_name, role,"
                    " task, output, tokens_in, tokens_out, tokens, mode, model, status,"
                    " started_at, ended_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (step["id"], step.get("run_id") or "", step.get("seat_id") or "",
                     step.get("seat_name") or "", step.get("role") or "",
                     step.get("task") or "", "", int(step.get("tokens") or 0), 0,
                     int(step.get("tokens") or 0), step.get("mode") or "",
                     step.get("model") or "", step.get("status") or "done",
                     step.get("started_at") or "", step.get("ended_at") or ""))
                inserted += cur.rowcount
            for review in reviews or []:
                if not isinstance(review, dict) or not review.get("id"):
                    continue
                self.conn.execute(
                    "INSERT OR IGNORE INTO reviews (id, review_date, created_at, digest,"
                    " title, body, why, kind, target, status, tokens, mode, repeat_of)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (review["id"], review.get("date") or "", review.get("created_at") or "",
                     "", review.get("title") or "", review.get("body") or "",
                     review.get("why") or "", review.get("kind") or "",
                     review.get("target") or "", review.get("status") or "pending",
                     int(review.get("tokens") or 0), "", review.get("repeat_of") or ""))
            self.conn.commit()
        return inserted

    # --- المرشحين (٣ لكل مهمة)
    def add_candidate(self, candidate_id: str, run_id: str, task_key: str, seat_id: str,
                      seat_name: str, role: str, output: str, tokens: int, mode: str,
                      status: str = "done") -> None:
        self._exec(
            "INSERT INTO candidates (id, run_id, task_key, seat_id, seat_name, role, output, tokens,"
            " mode, status, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (candidate_id, run_id, task_key, seat_id, seat_name, role, output, int(tokens), mode,
             status, now_iso()),
        )

    def score_candidate(self, candidate_id: str, score: int, chosen: bool, note: str = "") -> None:
        self._exec("UPDATE candidates SET score=?, chosen=?, note=? WHERE id=?",
                   (int(score), 1 if chosen else 0, note, candidate_id))

    def recent_candidates(self, limit: int = 60) -> list[dict]:
        rows = self._exec(
            "SELECT id, run_id, task_key, seat_id, seat_name, role, output, score, chosen, note,"
            " status, tokens, mode, created_at FROM candidates ORDER BY created_at DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
        return [dict(r) for r in rows]

    def candidates_for_run(self, run_id: str) -> list[dict]:
        rows = self._exec(
            "SELECT * FROM candidates WHERE run_id=? ORDER BY created_at ASC", (run_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    # --- proposals
    def add_proposal(self, proposal_id: str, seat_id: str, title: str, body: str, why: str,
                     status: str) -> None:
        self._exec(
            "INSERT INTO proposals (id, seat_id, title, body, why, status, created_at) VALUES (?,?,?,?,?,?,?)",
            (proposal_id, seat_id, title, body, why, status, now_iso()),
        )

    def set_proposal_status(self, proposal_id: str, status: str) -> None:
        self._exec("UPDATE proposals SET status=? WHERE id=?", (status, proposal_id))

    # --- مراجعة يومية
    def add_review(self, review_id: str, review_date: str, digest: str, title: str, body: str,
                   kind: str, target: str, status: str, tokens: int, mode: str,
                   repeat_of: str = "", why: str = "") -> None:
        self._exec(
            "INSERT INTO reviews (id, review_date, created_at, digest, title, body, why, kind, target,"
            " status, tokens, mode, repeat_of) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (review_id, review_date, now_iso(), digest, title, body, why, kind, target, status,
             int(tokens), mode, repeat_of),
        )

    def get_review(self, review_id: str) -> dict | None:
        rows = self._exec("SELECT * FROM reviews WHERE id=?", (review_id,)).fetchall()
        return dict(rows[0]) if rows else None

    def review_for_date(self, day: str) -> dict | None:
        rows = self._exec("SELECT * FROM reviews WHERE review_date=?", (day,)).fetchall()
        return dict(rows[0]) if rows else None

    def review_dates(self) -> set[str]:
        rows = self._exec("SELECT review_date FROM reviews").fetchall()
        return {r["review_date"] for r in rows}

    def reviews(self, limit: int = 20) -> list[dict]:
        rows = self._exec(
            "SELECT * FROM reviews ORDER BY review_date DESC LIMIT ?", (int(limit),)
        ).fetchall()
        return [dict(r) for r in rows]

    def decide_review(self, review_id: str, status: str, note: str, applied: bool,
                      apply_note: str) -> None:
        self._exec(
            "UPDATE reviews SET status=?, decision_note=?, decided_at=?, applied=?, apply_note=?"
            " WHERE id=?",
            (status, note, now_iso(), 1 if applied else 0, apply_note, review_id),
        )

    # --- استعلامات بمدى زمني (للمراجعة اليومية)
    def steps_between(self, start: str, end: str) -> list[dict]:
        rows = self._exec(
            "SELECT id, run_id, seat_id, seat_name, task, task_key, output, tokens, mode, status,"
            " started_at, ended_at FROM steps WHERE started_at>=? AND started_at<?"
            " ORDER BY started_at ASC", (start, end),
        ).fetchall()
        return [dict(r) for r in rows]

    def runs_between(self, start: str, end: str) -> list[dict]:
        rows = self._exec(
            "SELECT id, request, status, tokens, started_at, finished_at, error FROM runs"
            " WHERE started_at>=? AND started_at<? ORDER BY started_at ASC", (start, end),
        ).fetchall()
        return [dict(r) for r in rows]

    def proposals_between(self, start: str, end: str) -> list[dict]:
        rows = self._exec(
            "SELECT id, title, status, created_at FROM proposals WHERE created_at>=? AND created_at<?",
            (start, end),
        ).fetchall()
        return [dict(r) for r in rows]

    def tokens_for_seat_between(self, seat_id: str, start: str, end: str) -> int:
        rows = self._exec(
            "SELECT COALESCE(SUM(tokens),0) AS t FROM steps WHERE seat_id=? AND started_at>=?"
            " AND started_at<?", (seat_id, start, end),
        ).fetchall()
        return int(rows[0]["t"] or 0)

    def proposals(self, limit: int = 20) -> list[dict]:
        rows = self._exec(
            "SELECT * FROM proposals ORDER BY created_at DESC LIMIT ?", (int(limit),)
        ).fetchall()
        return [dict(r) for r in rows]
