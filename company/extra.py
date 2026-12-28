"""الكراسي اللي بتتضاف من غير كود.

محمد بيضيف موظف من صفحة المكتب: الووركفلو `hire` بينده `hire.py`، و`hire.py`
بيكتب الكرسي ودفتره في `company/seats_extra.json` (الملف ده) وبعدها بيعمل كوميت.
`seats.py` و`playbooks.py` بيقراوا الملف ده وقت التحميل، فالكرسي بيبقى كرسي
حقيقي زي أي كرسي مكتوب في الكود: بياخد شغل في قسمه، وليه مدير، وبيدخل في العدّ.

الشكل:

    {
      "seats": [
        {"id": "coordinator", "name": "منسّق متابعة", "role": "يتابع التسليمات",
         "dept": "research", "kind": "agent", "hired": true, "duty": "...",
         "reports_to": "mgr_research", "added_at": "...", "source": "office"}
      ],
      "playbooks": {
        "coordinator": {"process": [...], "deliverables": [...], "never": [...]}
      }
    }

ملف مش موجود أو بايظ = صفر كراسي إضافية، والشركة بتشتغل عادي.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

EXTRA_PATH = Path(__file__).with_name("seats_extra.json")


def empty() -> dict:
    return {"seats": [], "playbooks": {}}


def load_extra(path: Path | None = None) -> dict:
    """بيقرا الملف ويرجّع شكل نضيف: كراسي فيها id، ودفاتر من نوع dict."""
    target = Path(path) if path else EXTRA_PATH
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return empty()
    if not isinstance(data, dict):
        return empty()
    seats = [
        seat for seat in (data.get("seats") or [])
        if isinstance(seat, dict) and str(seat.get("id") or "").strip()
    ]
    playbooks = {
        str(key): value for key, value in (data.get("playbooks") or {}).items()
        if isinstance(value, dict)
    }
    return {"seats": seats, "playbooks": playbooks}


def save_extra(data: dict, path: Path | None = None) -> None:
    target = Path(path) if path else EXTRA_PATH
    clean = {"seats": list(data.get("seats") or []),
             "playbooks": dict(data.get("playbooks") or {})}
    tmp = target.with_suffix(f".json.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(clean, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(target)
