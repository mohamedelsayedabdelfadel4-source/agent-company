"""المقترحات اللي محمد وافق عليها من المكتب: بتتحول مهام فعلية في الطابور.

المكتب بيكتب قرار محمد في state.json (owner_decision = approved/rejected،
decided_at، decided_by). الملف ده هو اللي بيقرا القرار وينفّذه:

  approved  → مهمة جديدة في tasks.json بالقسم والكرسي المناسب، والمقترح بيتعلّم
              إنه اتنفذ (executed + task_id) عشان ما يتكررش في كل تشغيل.
  rejected  → بيتعلّم إنه مقفول ومش بيتنفذ، ومفيش أي مهمة بتتعمل منه.

كل مقترح بيتعالج مرة واحدة بس: علامة `outcome` هي اللي بتمنع التكرار.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from . import agents
from .seats import DEPT_BY_ID, MANAGER_BY_DEPT

MAX_PER_RUN = 3


def now_iso() -> str:
    return datetime.now().astimezone().replace(microsecond=0).isoformat()


def _load_tasks(path: Path) -> list[dict] | None:
    """None = الملف موجود بس بايظ: ما نكتبش فوقه ونمسح الطابور كله."""
    path = Path(path)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, list) else None


def _write_tasks(path: Path, tasks: list[dict]) -> None:
    path = Path(path)
    import os
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(tasks, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def _next_id(tasks: list[dict]) -> int:
    top = 0
    for task in tasks:
        raw = str(task.get("id") or "")
        if raw.startswith("t-"):
            try:
                top = max(top, int(raw[2:]))
            except ValueError:
                continue
    return top + 1


def _dept_for(proposal: dict) -> str:
    dept = str(proposal.get("dept") or "").strip()
    if dept in DEPT_BY_ID:
        return dept
    text = " ".join(str(proposal.get(key) or "") for key in ("title", "why", "body"))
    return agents.guess_dept(text)


def _request_for(proposal: dict, dept: str) -> str:
    title = str(proposal.get("title") or "").strip()
    why = str(proposal.get("why") or "").strip()
    body = str(proposal.get("body") or "").strip()
    dept_name = DEPT_BY_ID.get(dept, {}).get("name", dept)
    parts = [f"نفّذ المقترح المعتمد: {title}."]
    if why:
        parts.append(f"ليه: {why}")
    if body:
        parts.append(f"التفاصيل والتحقق: {body}")
    parts.append(f"القسم: {dept_name}. سلّم خطوات قابلة للتنفيذ، وأي رقم معاه مصدره.")
    return " ".join(parts)[:900]


def drain(store, tasks_path: Path, limit: int = MAX_PER_RUN) -> dict:
    """بيحوّل المقترحات المعتمدة لمهام، ويقفل اللي اترفض. بيرجع ملخص للتشغيل."""
    state = store.snapshot()
    proposals = state.get("proposals") or []
    tasks = _load_tasks(tasks_path)
    if tasks is None:
        print("[مقترحات] tasks.json بايظ — المقترحات ما اتنفذتش عشان الطابور ما يتمسحش.")
        return {"queued": [], "tasks": [], "rejected": [], "marks": 0}
    queued: list[dict] = []
    rejected: list[str] = []
    marks: dict[str, dict] = {}

    for proposal in proposals:
        decision = str(proposal.get("owner_decision") or "").strip().lower()
        if decision not in ("approved", "rejected"):
            continue
        if proposal.get("outcome"):
            continue
        pid = str(proposal.get("id") or "")
        if not pid:
            continue
        if decision == "rejected":
            marks[pid] = {"outcome": "rejected", "closed_at": now_iso(),
                          "note": (proposal.get("note") or "محمد رفض المقترح — مش هيتنفذ.")[:300]}
            rejected.append(pid)
            continue
        if len(queued) >= max(1, int(limit)):
            continue          # الباقي في التشغيل اللي بعده، عشان الطابور ما يتزحمش
        dept = _dept_for(proposal)
        task_id = f"t-{_next_id(tasks):03d}"
        task = {
            "id": task_id,
            "request": _request_for(proposal, dept),
            "status": "pending",
            "added_at": now_iso(),
            "note": f"مقترح معتمد من {proposal.get('decided_by') or 'محمد'} · {pid}",
            "proposal_id": pid,
            "dept": dept,
            "seat": MANAGER_BY_DEPT.get(dept) or "orchestrator",
        }
        tasks.append(task)
        marks[pid] = {"outcome": "task", "executed": True, "task_id": task_id,
                      "executed_at": now_iso()}
        queued.append({"proposal": pid, "task": task_id, "dept": dept,
                       "title": str(proposal.get("title") or "")[:80]})

    if queued:
        _write_tasks(tasks_path, tasks)
    if marks:
        def mutate(state_data: dict) -> None:
            for item in state_data.get("proposals") or []:
                patch = marks.get(str(item.get("id") or ""))
                if patch:
                    item.update(patch)
        store.update(mutate)
    return {"queued": [item["task"] for item in queued], "tasks": queued,
            "rejected": rejected, "marks": len(marks)}
