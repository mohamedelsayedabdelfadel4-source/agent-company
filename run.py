#!/usr/bin/env python3
"""شركة محمد — التشغيل:  py run.py"""
from __future__ import annotations

import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

from company.config import Config  # noqa: E402
from company.db import DB  # noqa: E402
from company.llm import LLM  # noqa: E402
from company.pipeline import Company  # noqa: E402
from company.review import DailyReview  # noqa: E402
from company.server import App, make_server  # noqa: E402
from company.state import StateStore  # noqa: E402
from company import settings as settings_mod  # noqa: E402

STATE_PATH = BASE / "state.json"
DB_PATH = BASE / "data" / "company.db"
OUTPUTS = BASE / "outputs"
OFFICE = BASE / "office"


def lan_ip() -> str:
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        sock.close()
        return ip
    except OSError:
        return "127.0.0.1"


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    cfg = Config()
    # نفس إعدادات لوحة التحكم (الموديل، الحدود، عدد المرشحين) على اللاب كمان
    settings_mod.apply(cfg, settings_mod.load())
    store = StateStore(STATE_PATH, cfg.mode, cfg.model)
    db = DB(DB_PATH)
    llm = LLM(cfg)
    company = Company(cfg, store, db, llm, OUTPUTS)
    reviewer = DailyReview(cfg, store, db, llm, BASE / "data")
    app = App(cfg, store, db, company, OFFICE, OUTPUTS, reviewer)

    port = cfg.port
    server = None
    for candidate in range(port, port + 20):
        try:
            server = make_server(app, cfg.host, candidate)
            port = candidate
            break
        except OSError:
            continue
    if server is None:
        print("مش لاقي بورت فاضي. اقفل البرنامج التاني أو غيّر PORT في .env")
        return 1

    local = f"http://127.0.0.1:{port}"
    lan = f"http://{lan_ip()}:{port}"
    print("=" * 58)
    print("  شركة محمد — شغالة")
    print("=" * 58)
    print(f"  على اللاب:  {local}")
    print(f"  على الموبايل (نفس الواي فاي):  {lan}")
    print(f"  الوضع: {'تجربة بدون مفتاح (dry run)' if cfg.dry_run else 'متصل بـ ' + cfg.model}")
    if cfg.dry_run:
        print("  عشان تشغّل الموديل الحقيقي: حط GEMINI_API_KEY في ملف .env وجرّب تاني.")
    print("  اقفل الشباك دي عشان توقف الشركة (أو Ctrl+C).")
    print("=" * 58)

    # المراجعة اليومية: بتشتغل لوحدها مرة كل نص ساعة لو فيه يوم محتاج مراجعة
    def review_loop() -> None:
        time.sleep(8)
        while True:
            try:
                reviewer.run()
            except Exception as exc:  # noqa: BLE001
                print(f"[مراجعة] وقفت: {exc}")
            time.sleep(1800)

    threading.Thread(target=review_loop, daemon=True).start()

    if "--no-browser" not in sys.argv:
        threading.Timer(1.0, lambda: webbrowser.open(local)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nالشركة وقفت.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
