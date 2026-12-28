"""سيرفر محلي صغير: بيقدّم المكتب وي كلّم الشركة."""
from __future__ import annotations

import json
import mimetypes
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")


def now_iso() -> str:
    return datetime.now().astimezone().replace(microsecond=0).isoformat()


class App:
    def __init__(self, cfg, store, db, company, office_dir: Path, outputs_dir: Path,
                 reviewer=None) -> None:
        self.cfg = cfg
        self.store = store
        self.db = db
        self.company = company
        self.office_dir = Path(office_dir).resolve()
        self.outputs_dir = Path(outputs_dir).resolve()
        self.reviewer = reviewer

    def state_payload(self) -> dict:
        state = self.store.snapshot()
        by_seat = self.db.tokens_by_seat_today()
        for seat in state.get("seats", []):
            seat["tokens_today"] = by_seat.get(seat["id"], 0)
            seat["model"] = self.cfg.model_for(seat["id"]) if seat.get("kind") == "agent" else ""
        totals = state.setdefault("totals", {})
        totals["tokens_today"] = self.db.tokens_today()
        totals["running"] = self.company.busy()
        state["server_time"] = now_iso()
        state["candidates"] = int(getattr(self.cfg, "candidates", 3) or 3)
        return state

    def deliverable_text(self, run_id: str | None) -> tuple[str, str]:
        """بيرجع (اسم الملف، النص)."""
        last = self.store.data.get("last_run") or {}
        name = last.get("deliverable") if not run_id or run_id == "last" else f"{run_id}.md"
        if not name:
            return "", "لسه مفيش تسليم."
        path = (self.outputs_dir / name).resolve()
        if self.outputs_dir not in path.parents or not path.exists():
            return name, "مش لاقي ملف التسليم."
        return name, path.read_text(encoding="utf-8")


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        server_version = "AgentCompany/1.0"
        protocol_version = "HTTP/1.1"

        # ---------------------------------------------------------- أدوات
        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def _json(self, payload: dict, code: int = 200) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self._send(code, body, "application/json; charset=utf-8")

        def _text(self, text: str, code: int = 200, ctype: str = "text/plain; charset=utf-8") -> None:
            self._send(code, text.encode("utf-8"), ctype)

        def log_message(self, fmt, *args):  # هادي في الكونسول
            return

        def _body(self) -> dict:
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            if not length:
                return {}
            raw = self.rfile.read(length)
            try:
                data = json.loads(raw.decode("utf-8"))
                return data if isinstance(data, dict) else {}
            except (json.JSONDecodeError, UnicodeDecodeError):
                return {}

        # ---------------------------------------------------------- GET
        def do_GET(self):  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path
            if path == "/api/state":
                return self._json(app.state_payload())
            if path == "/api/log":
                qs = parse_qs(parsed.query)
                try:
                    limit = max(1, min(200, int(qs.get("limit", ["40"])[0])))
                except ValueError:
                    limit = 40
                return self._json({
                    "steps": app.db.recent_steps(limit),
                    "candidates": app.db.recent_candidates(60),
                    "proposals": app.db.proposals(20),
                    "reviews": app.db.reviews(10),
                })
            if path == "/api/seat":
                qs = parse_qs(parsed.query)
                seat_id = (qs.get("id") or [""])[0]
                seat = next((s for s in app.store.data.get("seats", []) if s["id"] == seat_id), None)
                if not seat:
                    return self._json({"error": "مفيش كرسي بالاسم ده."}, 404)
                steps = app.db.steps_for_seat(seat_id, 30)
                last = app.store.data.get("last_run") or {}
                plan = last.get("plan") or []
                done_keys = set()
                if last.get("id"):
                    for item in app.db.run_steps(last["id"]):
                        if (item.get("seat_id") == seat_id and item.get("status") == "done"
                                and item.get("task_key")):
                            done_keys.add(item["task_key"])
                remaining = []
                if seat_id == "reviewer" and plan:
                    remaining = [t.get("title", "") for t in plan
                                 if t.get("title") and t.get("title") not in done_keys]
                return self._json({
                    "seat": dict(seat, tokens_today=app.db.tokens_today(seat_id),
                                 model=app.cfg.model_for(seat_id) if seat.get("kind") == "agent" else ""),
                    "steps": steps,
                    "chats": (app.store.data.get("seat_chats") or {}).get(seat_id, []),
                    "remaining": remaining,
                    "run": {"id": last.get("id"), "request": last.get("request"),
                            "status": last.get("status"), "at": last.get("at")},
                    "busy": app.company.busy(),
                })
            if path == "/api/deliverable":
                qs = parse_qs(parsed.query)
                name, text = app.deliverable_text(qs.get("run_id", ["last"])[0])
                return self._json({"name": name, "text": text})
            if path == "/api/asks":
                qs = parse_qs(parsed.query)
                try:
                    limit = max(1, min(50, int(qs.get("limit", ["20"])[0])))
                except ValueError:
                    limit = 20
                return self._json({"asks": (app.store.data.get("asks") or [])[:limit],
                                   "last_ask": app.store.data.get("last_ask")})
            if path == "/api/reviews":
                return self._json({"reviews": app.db.reviews(10)})
            if path == "/api/health":
                return self._json({"ok": True, "mode": app.cfg.mode, "model": app.cfg.model,
                                   "busy": app.company.busy()})
            return self._static(path)

        def _static(self, path: str) -> None:
            rel = "index.html" if path in ("/", "") else path.lstrip("/")
            target = (app.office_dir / rel).resolve()
            if app.office_dir not in target.parents and target != app.office_dir / "index.html":
                return self._text("مش مسموح", 403)
            if not target.is_file():
                return self._text("مش موجود", 404)
            ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
                ctype += "; charset=utf-8"
            return self._send(200, target.read_bytes(), ctype)

        # ---------------------------------------------------------- POST
        def do_POST(self):  # noqa: N802
            path = urlparse(self.path).path
            if path == "/api/review":
                if not app.reviewer:
                    return self._json({"error": "المراجعة اليومية مش متاحة."}, 400)
                threading.Thread(target=app.reviewer.run, kwargs={"manual": True}, daemon=True).start()
                return self._json({"status": "started"}, 202)
            if path == "/api/review/decide":
                data = self._body()
                if not app.reviewer:
                    return self._json({"error": "المراجعة اليومية مش متاحة."}, 400)
                result = app.reviewer.decide(str(data.get("id") or ""), bool(data.get("approved")),
                                             str(data.get("note") or ""))
                code = 200 if result.get("status") in ("approved", "rejected") else 400
                return self._json(result, code)
            if path == "/api/ask":
                data = self._body()
                try:
                    run_id = app.company.start_ask({
                        "route": str(data.get("route") or "manager"),
                        "question": str(data.get("question") or ""),
                        "seat": str(data.get("seat") or ""),
                        "dept": str(data.get("dept") or ""),
                        "count": data.get("count"),
                    })
                    return self._json({"ask_id": run_id, "status": "running"}, 202)
                except ValueError as exc:
                    return self._json({"error": str(exc)}, 400)
                except RuntimeError as exc:
                    return self._json({"error": str(exc)}, 409)
                except Exception as exc:  # noqa: BLE001
                    return self._json({"error": f"حصل خطأ: {exc}"}, 500)
            if path not in ("/api/run", "/api/scan"):
                return self._json({"error": "مش موجود"}, 404)
            data = self._body()
            try:
                if path == "/api/run":
                    request = str(data.get("request") or "").strip()
                    run_id = app.company.start(request, data.get("candidates"))
                    return self._json({"run_id": run_id, "status": "running"}, 202)
                run_id = app.company.start_scan()
                return self._json({"run_id": run_id, "status": "running"}, 202)
            except ValueError as exc:
                return self._json({"error": str(exc)}, 400)
            except RuntimeError as exc:
                return self._json({"error": str(exc)}, 409)
            except Exception as exc:  # noqa: BLE001
                return self._json({"error": f"حصل خطأ: {exc}"}, 500)

    return Handler


def make_server(app: App, host: str, port: int) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, port), make_handler(app))
    server.daemon_threads = True
    return server
