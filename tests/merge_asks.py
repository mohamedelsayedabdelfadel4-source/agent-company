#!/usr/bin/env python3
"""ضم أسئلة اتكتبت على main في نفس اللحظة لأسئلتنا، من غير ما نضيّع أي سؤال.

    python3 tests/merge_asks.py /tmp/remote-asks.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

KEEP = 50


def merge(local: list[dict], remote: list[dict]) -> list[dict]:
    by_id = {item.get("id"): item for item in remote if isinstance(item, dict)}
    for item in local:
        if isinstance(item, dict):
            by_id[item.get("id")] = item      # نسختنا هي اللي تكسب لو نفس المعرّف
    return sorted(by_id.values(), key=lambda item: str(item.get("asked_at") or ""))[-KEEP:]


def main() -> int:
    if len(sys.argv) < 2:
        print("محتاج مسار ملف الأسئلة البعيد.")
        return 2
    path = Path("asks.json")
    try:
        local = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        local = []
    try:
        remote = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        remote = []
    path.write_text(json.dumps(merge(local, remote), ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    print(f"أسئلة بعد الضم: {len(json.loads(path.read_text(encoding='utf-8')))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
