#!/usr/bin/env python3
"""البحث عن موظفين: الترشيحات، والتوظيف في المكان اللي المرشح يبدع فيه.

بيتنادى من ووركفلو GitHub Actions:

    .github/workflows/recruit.yml   (بحث جديد)      →  python3 recruit.py
    .github/workflows/recruit.yml   (توظيف مرشح)    →  python3 recruit.py --hire seo

اللي بيعمله في البحث:
  ١) بيقرا كراسي الشركة من seats.py، ويحسب فجوات كل قسم من company/talent.py.
  ٢) بيقيّم كل مرشح في الكتالوج على كل قسم: القدرات الناقصة اللي بيسدها + وزنه.
  ٣) بيكتب النتيجة في company/candidates.json (ملف بيتقرا من جيت هب)، وبيطلّع
     نص Issue عربي فيه الترشيحات والمكان اللي كل واحد يبدع فيه.

اللي بيعمله في التوظيف:
  بينده نفس مسار التوظيف اللي في المكتب (hire.py) بنفس المدخلات، فالكرسي بيتحفظ
  في company/seats_extra.json بدفتره هو، وبيظهر في المكتب على طول.

مفيش شبكة ولا مفاتيح هنا — قراءة وكتابة ملفات وحساب بس.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

from company import talent  # noqa: E402
from company.seats import DEPT_BY_ID, SEATS  # noqa: E402

CANDIDATES_PATH = BASE / "company" / "candidates.json"
REPO = os.environ.get("GITHUB_REPOSITORY", "mohamedelsayedabdelfadel4-source/agent-company")
RECRUIT_URL = f"https://github.com/{REPO}/actions/workflows/recruit.yml"


def now_iso() -> str:
    """الوقت UTC عشان الـIssue واحد في أي توقيت بيتشغّل منه الووركفلو."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def build(limit: int = 6) -> dict:
    data = talent.recruit(limit=limit)
    return {
        "generated_at": now_iso(),
        "seats_total": data["seats_total"],
        "gaps": data["gaps"],
        "sizes": data["sizes"],
        "candidates": data["candidates"],
    }


def write_candidates(data: dict) -> Path:
    CANDIDATES_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                               encoding="utf-8")
    return CANDIDATES_PATH


REQUEST_MARK = "recruit-request"


def request_payload(issue_body: str) -> dict:
    """بيقرا علامة recruit-request اللي صفحة المكتب بتحطها في نص الـIssue."""
    match = re.search(r"<!--\s*recruit-request\s*(\{.*?\})\s*-->", issue_body or "", re.S)
    if not match:
        return {}
    try:
        data = json.loads(match.group(1))
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def write_note(path: str, text: str) -> None:
    if not path:
        return
    try:
        Path(path).write_text(text.rstrip() + "\n", encoding="utf-8")
    except OSError as exc:
        print(f"تنبيه: مش قادر أكتب رد الـIssue: {exc}")


def _gap_lines(data: dict) -> list[str]:
    lines = []
    for dept_id, tags in data["gaps"].items():
        name = DEPT_BY_ID.get(dept_id, {}).get("name", dept_id)
        size = data["sizes"].get(dept_id, 0)
        lines.append(f"- **{name}**: {'، '.join(tags)} ({size} وكيل في القسم)")
    return lines


def issue_body(data: dict) -> str:
    """نص الـIssue اللي بيتفتح على جيت هب: الترشيحات والمكان اللي كل واحد يبدع فيه."""
    lines = [
        "## الترشيحات",
        "",
        f"اتحسبت من كراسي الشركة نفسها ({data['seats_total']} كرسي) — "
        f"كل مرشح هنا بيسد قدرة مطلوبة في قسم ومفيش كرسي مسؤول عنها دلوقتي. "
        f"آخر تحديث: {data['generated_at'][:16].replace('T', ' ')} UTC.",
        "",
    ]
    if data["gaps"]:
        lines += ["### الفجوات الحالية", ""] + _gap_lines(data) + [""]
    if not data["candidates"]:
        lines += ["مفيش مرشح في الكتالوج بيسد فجوة حقيقية دلوقتي — مفيش حاجة تتوظف.",
                  "", "الكتالوج في `company/talent.py`، وبيزيد من `agency-agents` (MIT)."]
    else:
        lines += [
            "### المرشحين",
            "",
            "| # | المرشح | المكان اللي يبدع فيه | بيسد إيه | تحت مين |",
            "| --- | --- | --- | --- | --- |",
        ]
        for cand in data["candidates"]:
            lines.append(
                f"| `{cand['id']}` | {cand['name']} — {cand['role']} | "
                f"**{cand['dept_name']}** | {'، '.join(cand['fills'])} | "
                f"{cand['reports_to_name'] or 'مدير القسم'} |"
            )
        lines += ["", "### ليه المكان ده", ""]
        for cand in data["candidates"]:
            lines.append(f"- `{cand['id']}` — {cand['reason']}")
        lines += [
            "",
            "### التوظيف",
            "",
            "التوظيف مش بيحصل لوحده: محمد هو اللي بيختار ويدوس.",
            "",
            f"1. افتح [صفحة التوظيف]({RECRUIT_URL}) واضغط **Run workflow**.",
            "2. في خانة `candidate` اكتب رقم المرشح من الجدول فوق (زي `seo`).",
            "3. **Run workflow**. بعد دقيقة الكرسي بيبقى في قسمه في المكتب، والعدّ بيزيد واحد.",
            "",
            "لو عايز ترشيحات جديدة، شغّل نفس الصفحة من غير رقم — بتحسب من جديد على كراسي النهاردة.",
        ]
    return "\n".join(lines) + "\n"


def hire(candidate_id: str, note_path: str = "") -> int:
    """توظيف مرشح من الكتالوج في المكان اللي يبدع فيه."""
    candidate = talent.CATALOG_BY_ID.get(candidate_id)
    if not candidate:
        known = "، ".join(talent.CATALOG_BY_ID)
        print(f"خطأ: مفيش مرشح بالرقم «{candidate_id}». الأرقام المتاحة: {known}")
        return 1
    existing = talent.already_hired(candidate)
    if existing:
        print(f"المرشح «{candidate['name']}» متوظف بالفعل في كرسي "
              f"«{existing.get('name')}» ({existing.get('id')}) — مفيش حاجة اتعملت.")
        write_note(note_path,
                   f"المرشح «{candidate['name']}» متوظف بالفعل في كرسي "
                   f"«{existing.get('name')}» — مفيش حاجة اتعملت.")
        return 0

    # نفس تقييم الترشيحات بالظبط: بنلاقي المكان اللي المرشح ده يبدع فيه
    ranked = talent.recruit(limit=len(talent.CATALOG))["all_candidates"]
    hit = next((c for c in ranked if c["id"] == candidate_id), None)
    if hit:
        dept, reason = hit["dept"], hit["reason"]
    else:
        fallback = talent.place_tags(list(candidate.get("tags") or ()))
        dept, reason = fallback["dept"], fallback["reason"]

    from hire import hire as hire_seat  # نفس مسار التوظيف اللي في المكتب

    env = {
        "NAME": candidate["name"],
        "ROLE": candidate["role"],
        "DEPT": dept,
        "DUTY": candidate["duty"],
        "REPORTS_TO": "",
        "SOURCE": "recruit",
        "SEAT_ID": candidate_id,
        "PLACED_BY": reason,
        "PLAYBOOK_JSON": json.dumps(talent.playbook_for(candidate_id), ensure_ascii=False),
    }
    print(f"المكان اللي بيبدع فيه: {DEPT_BY_ID.get(dept, {}).get('name', dept)}")
    print(f"ليه: {reason}")
    code = hire_seat(env)
    if code == 0:
        dept_name = DEPT_BY_ID.get(dept, {}).get("name", dept)
        write_note(note_path,
                   "اتوظف ✓\n\n"
                   f"**{candidate['name']}** — {candidate['role']}\n\n"
                   f"- القسم: **{dept_name}**\n"
                   f"- بيسد: {'، '.join(candidate.get('fills') or []) or '—'}\n"
                   f"- ليه المكان ده: {reason}\n\n"
                   "الكرسي اتحفظ في الشركة، والمكتب هيعرضه بعد دقيقة.")
        # بنشيل المرشح من قائمة الترشيحات المفتوحة عشان مايتعرضش تاني
        try:
            data = json.loads(CANDIDATES_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = None
        if isinstance(data, dict) and data.get("candidates"):
            data["candidates"] = [c for c in data["candidates"] if c.get("id") != candidate_id]
            data["generated_at"] = now_iso()
            write_candidates(data)
    return code


def main() -> int:
    parser = argparse.ArgumentParser(description="البحث عن موظفين وتوظيفهم في المكان الصح")
    parser.add_argument("--hire", default="", help="رقم المرشح اللي هيتوظف (زي seo)")
    parser.add_argument("--issue-file", default="", help="مسار ملف نص الـIssue")
    parser.add_argument("--limit", type=int, default=6, help="عدد الترشيحات المعروضة")
    parser.add_argument("--json", action="store_true", help="اطبع النتيجة JSON")
    args = parser.parse_args()

    note_path = os.environ.get("HIRE_NOTE", "")
    if args.hire:
        return hire(args.hire.strip(), note_path)

    request = request_payload(os.environ.get("ISSUE_BODY", ""))
    if request.get("candidate"):
        print(f"طلب توظيف من Issue: {request.get('candidate')}")
        return hire(str(request["candidate"]).strip(), note_path)

    data = build(limit=args.limit)
    path = write_candidates(data)
    body = issue_body(data)
    if args.issue_file:
        Path(args.issue_file).write_text(body, encoding="utf-8")
        print(f"نص الـIssue اتكتب في {args.issue_file}")
    print(f"الترشيحات اتكتبت في {path.relative_to(BASE)}")
    print(f"فجوات: {sum(len(v) for v in data['gaps'].values())} قدرة في "
          f"{len(data['gaps'])} قسم، و{len(data['candidates'])} مرشح بيسدوا فجوة حقيقية.")
    for cand in data["candidates"]:
        print(f"  {cand['id']}: {cand['name']} → {cand['dept_name']} "
              f"(بيسد: {'، '.join(cand['fills'])})")
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
