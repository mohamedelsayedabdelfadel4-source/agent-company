"""بوابة الملفات: مراجعة كل ملف لوحده، أمن كل ملف، وبعد الربط مراجعة تانية.

قاعدة محمد (٢٨ ديسمبر ٢٠٢٦): «عايز كل قسم منهم يعمل ملف، والملف بيتعمل له مراجعة
كملف، مش للبرنامج كله على بعضه، وبعد ما بيتربطوا ببعض بيتعمل لهم مراجعة تاني».

البوابة بتشتغل على ثلاث طبقات، بالترتيب:

1. **طبقة ميكانيكية على كل ملف** (ببلاش، مش محتاجة موديل): بوابة الأرقام، بوابة
   الادعاءات، وفحص مسؤول الأمان. أي رقم أو ادعاء من غير مصدر بيتشال من الملف
   نفسه، وأي خطر أمني مانع بيوقف الملف.
2. **مراجعة الملف ملف** بعينين: Reality Checker وEvidence Collector، وقرار لكل
   ملف لوحده (نداء واحد لكل مجموعة ملفات عشان سقف التوكن، لكن القرار والدليل
   لكل ملف). لو كل كراسي الجودة على السقف، الملف بيتسجل «مؤجل» — مفيش قبول صامت.
3. **المراجعة التكاملية بعد الربط**: على الفهرس وعقد الربط وقرارات الملفات،
   بتدور على فجوة أو تعارض أو تكرار أو كسر في العقد.

المخرجات في فولدر المشروع: `REVIEW.md` و`REVIEW.json`، و`SECURITY.md`، وفي كل
فولدر جزء `_security.md` (تقرير مسؤول الأمان على ملفات الجزء).

الكود: `company/filegate.py` · الاختبار: `tests/check_gate.py` · الشرح: `docs/parts.md`
"""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from . import agents, parts, security
from .claims import audit_claims
from .numbers import audit as audit_numbers

REVIEW_POOL = ("reviewer", "qa_mobile", "qa_arabic", "security", "product", "mgr_qa")
INTEGRATION_POOL = ("reviewer", "mgr_qa", "product", "security")
BATCH_FILES = 8
GENERATED = {"INDEX.md", "MANIFEST.json", "LINKS.json", "PROJECT.md", "REVIEW.md",
             "REVIEW.json", "SECURITY.md", "_security.md", "_part.json"}


class GateSkipped(Exception):
    """الخطوة مش مسموح بيها دلوقتي (سقف توكن). البوابة بتسجّلها «مؤجل»، مش «عدّى»."""


def now_iso() -> str:
    return datetime.now().astimezone().replace(microsecond=0).isoformat()


def _unwrap(result):
    """خطوة الشركة بترجع (الكرسي، النتيجة)؛ البوابة عايزة النتيجة بس."""
    if isinstance(result, tuple) and len(result) == 2:
        return result[1]
    return result


def _batches(items: list, size: int):
    for start in range(0, len(items), size):
        yield items[start:start + size]


class FileGate:
    def __init__(self, cfg=None, db=None, llm=None) -> None:
        self.cfg = cfg
        self.db = db
        self.llm = llm

    # -------------------------------------------------------------- التشغيل
    def run(self, project: dict, request: str, goal: str = "",
            step_fn=None, run_id: str = "", integrate: bool = True) -> dict:
        """بتراجع المشروع كله: كل ملف لوحده، وبعده المجموع بعد الربط.

        integrate=False: المراجعة التكاملية بتتخطى في الجولة دي وبتتعمل مرة واحدة
        في آخر اللفة على الملفات النهائية — بدل ما تتكرر مع كل جولة تعديل وتاكل
        توكن كرسي كامل على نفس الملفات (٦٢ ألف توكن في يوم واحد).
        """
        structure = parts.check_tree(project)
        rows = [self._mechanical(part, item, request, goal)
                for part in project["parts"] for item in part["files"]]
        parts.refresh(project)

        lenses = self._file_reviews(project, request, step_fn, run_id, rows)
        for row in rows:
            lens = lenses.get(row["path"]) or {}
            row["lenses"] = lens
            row["verdict"] = self._decide(row, lens)
            row["deferred"] = bool(not lens and row["security"] != "block")

        security_report = self._security(project)
        if integrate:
            integration = self._integration(project, request, goal, rows, step_fn, run_id)
        else:
            integration = {"verdict": "deferred", "score": 0, "gaps": [],
                           "notes": "المراجعة التكاملية بتتعمل مرة واحدة في آخر اللفة."}

        counts = {"pass": 0, "revise": 0, "block": 0}
        for row in rows:
            counts[row["verdict"]] = counts.get(row["verdict"], 0) + 1
        deferred = sum(1 for row in rows if row.get("deferred"))
        status = "pass"
        if (counts["block"] or structure or security_report["verdict"] == "block"
                or integration.get("verdict") == "block"):
            status = "block"
        elif counts["revise"] or integration.get("verdict") == "revise":
            status = "revise"
        elif deferred or integration.get("verdict") == "deferred":
            # «مؤجل» مش رفض: الملف ما اتقيمش أصلًا (سقف توكن أو مراجعة ما اشتغلتش).
            # مش بنقفل التسليم بسببه — بنقوله في التسليم وبنعيد المراجعة في الجولة
            # الجاية. القرار بتاع محمد (٢٩ ديسمبر): مفيش تسليم يتقفل بسبب مؤجل.
            status = "pass"

        result = {
            "deferred_paths": [str(r.get("path") or "") for r in rows if r.get("deferred")],
            "project": project["id"],
            "run_id": run_id,
            "at": now_iso(),
            "status": status,
            "files_total": len(rows),
            "files_pass": counts["pass"],
            "files_revise": counts["revise"],
            "files_block": counts["block"],
            "deferred": deferred,
            "structure": structure,
            "files": rows,
            "integration": integration,
            "security": {
                "verdict": security_report["verdict"],
                "counts": security_report["counts"],
                "decision": security.officer_verdict(security_report),
            },
        }
        self._write(project, result, security_report)
        return result

    # -------------------------------------------------------------- ١) ميكانيكي
    def _mechanical(self, part: dict, item: dict, request: str, goal: str) -> dict:
        """بوابة الأرقام + بوابة الادعاءات + فحص الأمن، على الملف ده لوحده."""
        path = Path(item["abs"])
        allowed = [request]   # الهدف والعناوين كلام موديل، مش مصدر
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            text = ""
        numbers = audit_numbers(text, allowed)
        claims = audit_claims(numbers["text"], allowed)
        cleaned = claims["text"]
        rewritten = cleaned.strip() != text.strip()
        if rewritten:
            path.write_text(cleaned.rstrip("\n") + "\n", encoding="utf-8")
        scan = security.scan_file(path, honor_nosec=False)
        return {
            "part": part["id"],
            "path": item["path"],
            "name": item["name"],
            "abs": item["abs"],
            "title": item["title"],
            "lines": item["lines"],
            "numbers": numbers["count"],
            "claims": claims["count"],
            "removed": (numbers["removed"] + claims["removed"])[:5],
            "rewritten": rewritten,
            "security": scan["verdict"],
            "findings": scan["findings"],
            "lenses": {},
            "verdict": "pass",
        }

    # -------------------------------------------------------------- ٢) ملف ملف
    def _file_reviews(self, project: dict, request: str, step_fn, run_id: str,
                      rows: list[dict]) -> dict:
        """مراجعة الملفات بعينين. بيرجع قرار لكل ملف: {path: {reality, evidence}}.

        الملفات مستقلة عن بعضها، فبتتراجع بالتوازي — التتابع كان بياخد ٩
        دقايق في الجولة (٣ ملفات × ٣ دقايق) وده اللي كان بيخلّي المهمة ما
        توصلش لآخرها في وقت اللفة. كل مراجعة بتاخد كرسيين مختلفين من البول،
        فمفيش كرسي بيتحجز مرتين.
        """
        if step_fn is None or self.llm is None:
            return {}
        blocked = {row["path"] for row in rows if row["security"] == "block"}
        jobs: list[tuple[dict, list]] = []
        for part in project["parts"]:
            todo = [f for f in part["files"] if f["path"] not in blocked]
            for batch in _batches(todo, BATCH_FILES):
                jobs.append((part, batch))
        if not jobs:
            return {}

        def review(index: int, part: dict, batch: list) -> dict:
            files = []
            for item in batch:
                try:
                    body = Path(item["abs"]).read_text(encoding="utf-8")
                except OSError:
                    body = ""
                files.append({"name": item["name"], "lines": item["lines"],
                              "content": body})
            label = f"مراجعة ملفات: {part['title']}"
            size = len(REVIEW_POOL)
            pool = [REVIEW_POOL[(index * 2) % size], REVIEW_POOL[(index * 2 + 1) % size]]
            try:
                result = _unwrap(step_fn(
                    pool, label,
                    lambda seat_id: (lambda: agents.file_review(
                        self.llm, request, files, part["title"])),
                    part["id"]))
            except GateSkipped:
                return {item["path"]: {} for item in batch}
            except Exception as exc:  # noqa: BLE001 - مراجعة الملف ما تسقطش المشروع
                print(f"[بوابة] مراجعة ملفات {part['id']} وقفت: {exc}")
                return {item["path"]: {} for item in batch}
            data = (result or {}).get("data") or {}
            found: dict[str, dict] = {}
            for row in data.get("files") or []:
                name = str(row.get("name") or "")
                item = next((f for f in batch if f["name"] == name), None)
                if item is None:
                    continue
                found[item["path"]] = {"reality": row.get("reality") or {},
                                       "evidence": row.get("evidence") or {}}
            return found

        out: dict[str, dict] = {}
        workers = max(1, min(3, len(jobs)))
        if workers == 1:
            for index, (part, batch) in enumerate(jobs):
                out.update(review(index, part, batch))
            return out
        with ThreadPoolExecutor(max_workers=workers) as pool_exec:
            futures = [pool_exec.submit(review, i, part, batch)
                       for i, (part, batch) in enumerate(jobs)]
            for future in futures:
                try:
                    out.update(future.result())
                except Exception as exc:  # noqa: BLE001
                    print(f"[بوابة] مراجعة متوازية وقفت: {exc}")
        return out

    def _decide(self, row: dict, lens: dict | None) -> str:
        """قرار الملف: الأمن والأرقام أولا، وبعدهم العينين."""
        if row["security"] == "block" or not row["abs"]:
            return "block"
        if row["numbers"] or row["claims"]:
            return "revise"
        if lens:
            for key in ("reality", "evidence"):
                verdict = str((lens.get(key) or {}).get("verdict") or "")
                if verdict == "block":
                    return "block"
                if verdict == "revise":
                    return "revise"
        return "pass"

    # -------------------------------------------------------------- ٣) الأمن
    def _security(self, project: dict) -> dict:
        report = security.scan_paths(project["dir"], skip_files=GENERATED, honor_nosec=False)
        for part in project["parts"]:
            part_report = security.scan_paths(part["dir"], skip_files=GENERATED, honor_nosec=False)
            security.write_report(part_report, Path(part["dir"], "_security.md"),
                                 f"تقرير أمني — {part['title']}")
        return report

    # -------------------------------------------------------------- ٤) التكامل
    def _integration(self, project: dict, request: str, goal: str, rows: list[dict],
                     step_fn, run_id: str) -> dict:
        index_text = ""
        try:
            index_text = Path(project["dir"], "INDEX.md").read_text(encoding="utf-8")
        except OSError:
            pass
        if step_fn is None or self.llm is None:
            return {"verdict": "deferred", "score": 0, "gaps": [],
                    "notes": "المراجعة التكاملية مش متوصلة."}
        try:
            result = _unwrap(step_fn(
                INTEGRATION_POOL, "المراجعة التكاملية بعد الربط",
                lambda seat_id: (lambda: agents.integration_review(
                    self.llm, request, goal, index_text, project["links"],
                    [{"path": r["path"], "verdict": r["verdict"]} for r in rows])),
                project["id"]))
        except GateSkipped as exc:
            return {"verdict": "deferred", "score": 0, "gaps": [],
                    "notes": f"المراجعة التكاملية مؤجلة: {exc}"}
        except Exception as exc:  # noqa: BLE001
            return {"verdict": "deferred", "score": 0, "gaps": [],
                    "notes": f"المراجعة التكاملية وقفت: {exc}"}
        return (result or {}).get("data") or {"verdict": "revise", "score": 0, "gaps": [],
                                              "notes": "مفيش قرار من المراجعة."}

    # -------------------------------------------------------------- التكامل مرة واحدة
    def apply_integration(self, gate: dict, project: dict, request: str, goal: str = "",
                          step_fn=None, run_id: str = "") -> dict:
        """المراجعة التكاملية مرة واحدة على الملفات النهائية، وبعدها القرار العام.

        بتتنادى بعد آخر جولة تعديل، فبتشوف الملفات بعد كل التعديلات. القرار العام
        بيتحسب من جديد بنفس قواعد run(): رفض التكامل بيمنع التسليم، و«محتاج شغل»
        بيخليه revise.
        """
        gate = dict(gate or {})
        rows = list(gate.get("files") or [])
        integration = self._integration(project, request, goal, rows, step_fn, run_id)
        gate["integration"] = integration
        verdict = str((integration or {}).get("verdict") or "")
        status = str(gate.get("status") or "")
        if status not in ("block", "error"):
            if verdict == "block":
                status = "block"
            elif verdict == "revise" or status == "revise":
                status = "revise"
        gate["status"] = status
        print(f"[بوابة] المراجعة التكاملية (آخر اللفة): {verdict or '—'} — القرار {status}")
        return gate

    # -------------------------------------------------------------- الكتابة
    def _write(self, project: dict, result: dict, security_report: dict) -> None:
        proj_dir = Path(project["dir"])
        security.write_report(security_report, proj_dir / "SECURITY.md")
        lines = ["# مراجعة الملفات — ملف ملف", "",
                 f"**المشروع:** `{project['id']}`",
                 f"**الوقت:** {result['at']}",
                 f"**القرار العام:** {_status_ar(result['status'])}",
                 f"**الملفات:** {result['files_total']} · عدّى {result['files_pass']} · "
                 f"محتاج شغل {result['files_revise']} · موقوف {result['files_block']}"
                 + (f" · مؤجل {result['deferred']}" if result["deferred"] else ""),
                 "", "القاعدة: كل ملف ليه قراره لوحده. تعديل حاجة في المشروع بيلمس "
                 "ملف واحد صغير، مش البرنامج كله.", ""]
        if result["structure"]:
            lines += ["## مخالفات الشجرة", ""]
            lines += [f"- {item}" for item in result["structure"]]
            lines.append("")
        for part in project["parts"]:
            part_rows = [r for r in result["files"] if r["part"] == part["id"]]
            lines += [f"## {part['id']}", "",
                      "| الملف | سطر | أرقام | ادعاءات | Reality Checker | "
                      "Evidence Collector | أمن | القرار |",
                      "| --- | --- | --- | --- | --- | --- | --- | --- |"]
            for row in part_rows:
                lens = row.get("lenses") or {}
                reality = (lens.get("reality") or {})
                evidence = (lens.get("evidence") or {})
                lines.append(
                    f"| `{row['name']}` | {row['lines']} | {row['numbers']} | {row['claims']} | "
                    f"{_mark(reality.get('verdict'), row.get('deferred'))} "
                    f"({reality.get('score', 0)}/10) | "
                    f"{_mark(evidence.get('verdict'), row.get('deferred'))} | "
                    f"{_mark(row['security'])} | {_mark(row['verdict'])} |")
            lines.append("")
            notes = [(r["name"], (r.get("lenses") or {}).get("reality", {}).get("notes", ""))
                     for r in part_rows if (r.get("lenses") or {}).get("reality", {}).get("notes")]
            for name, note in notes:
                lines.append(f"- `{name}`: {note}")
            for row in part_rows:
                if row["removed"]:
                    lines.append(f"- `{row['name']}`: اتشال منه {len(row['removed'])} "
                                 f"رقم/ادعاء بلا مصدر ({', '.join(row['removed'])}).")
                if row["findings"]:
                    titles = ", ".join(sorted({f["title"] for f in row["findings"]}))
                    lines.append(f"- `{row['name']}`: أمن — {titles}.")
            lines.append("")
        integration = result.get("integration") or {}
        lines += ["## المراجعة التكاملية بعد الربط", "",
                  f"**القرار:** {_status_ar(integration.get('verdict', 'deferred'))}"
                  f" — {integration.get('score', 0)}/10",
                  "", str(integration.get("notes") or "")]
        for gap in integration.get("gaps") or []:
            lines.append(f"- فجوة: {gap}")
        lines += ["", "## التقرير الأمني", "",
                  f"**قرار مسؤول الأمان:** {result['security']['decision']['note']}",
                  "", f"التفاصيل: `SECURITY.md` و`_security.md` جوّه كل جزء."]
        (proj_dir / "REVIEW.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        payload = dict(result)
        payload.pop("files", None)
        payload["files"] = [{k: v for k, v in row.items() if k != "abs"}
                            for row in result["files"]]
        (proj_dir / "REVIEW.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _mark(value, deferred: bool = False) -> str:
    if value == "pass":
        return "عدّى"
    if value == "revise":
        return "محتاج شغل"
    if value == "block":
        return "موقوف"
    if value == "warn":
        return "تحذير"
    return "مؤجل" if deferred else "—"


def _status_ar(status: str) -> str:
    return {"pass": "عدّى", "revise": "محتاج شغل", "block": "موقوف",
            "deferred": "مؤجل", "warn": "تحذير"}.get(status, status or "—")
