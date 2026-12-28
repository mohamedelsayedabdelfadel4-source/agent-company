#!/usr/bin/env python3
"""الطريقة الجديدة من الأول للآخر: جزء في فولدر، وملف صغير لكل مسؤولية،
ومراجعة على كل ملف لوحده، وبعد الربط مراجعة تانية، وتقرير أمني.

    python3 demo.py              # الطلب الافتراضي
    python3 demo.py "طلب تاني"   # طلب من عندك

- بيشتغل حقيقي لو فيه مفتاح، ووضع تجربة (قوالب محلية) لو مفيش مفتاح.
- المخرجات في `outputs/demo/` عشان ما تختلطش بتسليمات الشركة الحقيقية.
- ما بيلمسش `tasks.json` ولا `state.json` ولا `log.json`: قاعدة بيانات وحالة مؤقتة.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

DEFAULT_REQUEST = ("جهّز عرض سعر لباقة دعوات الفرح: بنود التكلفة، السعر النهائي، "
                   "وطريقة الطلب، وأسئلة شائعة. كل جزئية في ملف صغير لوحدها.")


def main() -> int:
    os.environ.setdefault("DRY_STEP_DELAY", "0")

    from company import parts, settings as settings_mod
    from company.config import Config
    from company.db import DB
    from company.llm import LLM
    from company.pipeline import Company
    from company.state import StateStore

    cfg = Config()
    settings_mod.apply(cfg, settings_mod.load())
    scratch = Path(tempfile.mkdtemp(prefix="company-demo-"))
    store = StateStore(scratch / "state.json", cfg.mode, cfg.model)
    db = DB(scratch / "company.db")
    outputs = BASE / "outputs" / "demo"
    # تشغيلة عرض واحدة بس في الريبو: القديمة بتتشال قبل الجديدة
    for old_run in (outputs / "projects").glob("run-*"):
        shutil.rmtree(old_run, ignore_errors=True)
    for old_file in outputs.glob("run-*.md"):
        old_file.unlink(missing_ok=True)
    cfg.lessons_path = str(scratch / "lessons.json")   # دروس العرض ما تختلطش بدروس الشركة
    company = Company(cfg, store, db, LLM(cfg), outputs)

    request = " ".join(sys.argv[1:]).strip() or DEFAULT_REQUEST
    print("=" * 70)
    print("شركة محمد — تشغيل بالطريقة الجديدة")
    print(f"الطلب: {request}")
    print(f"الوضع: {'تجربة بدون مفتاح (قوالب محلية)' if cfg.dry_run else 'متصل بـ ' + cfg.model}")
    print("=" * 70)

    run_id = company.start(request, candidates=2)
    deadline = time.time() + 300
    while company.busy() and time.time() < deadline:
        time.sleep(1)

    last = store.data.get("last_run") or {}
    summary = last.get("project") or {}
    print(f"\nالحالة: {last.get('status')}")
    print(f"المشروع: {summary.get('parts', 0)} جزء · {summary.get('files', 0)} ملف · "
          f"البوابة: {summary.get('gate')} · الأمن: {summary.get('security')} · "
          f"التكامل: {summary.get('integration')}")

    project_dir = outputs / "projects" / run_id
    if project_dir.exists():
        print("\n" + parts.render_tree(str(project_dir), f"outputs/demo/projects/{run_id}"))
    for name in ("REVIEW.md", "SECURITY.md"):
        path = project_dir / name
        if path.exists():
            print("\n" + "─" * 70)
            print(path.read_text(encoding="utf-8").strip())
    deliverable = outputs / str(last.get("deliverable") or "")
    if deliverable.exists():
        print("\n" + "─" * 70)
        print(f"التسليم: {deliverable}")
        print(f"الفهرس: {project_dir / 'INDEX.md'}")
    return 0 if last.get("status") == "done" else 1


if __name__ == "__main__":
    raise SystemExit(main())
