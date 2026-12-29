"""تقسيم الشغل: فولدر لكل جزء، وملف صغير لكل مسؤولية.

قاعدة محمد (٢٨ ديسمبر ٢٠٢٦): «عايز كل جزء بيتعمل في فولدر، وجوه الفولدر ده ملفات
لكل جزئية، عشان لو حبينا نغير أي حاجة في البروجكت منغيرش البرنامج كله».

يعني بالكود:
- المشروع = شجرة فولدرات. كل مهمة من مهام التشغيل = فولدر جزء.
- جوّه الفولدر ملفات صغيرة، كل ملف مسؤولية واحدة، ومفيش ملف ضخم فيه كل حاجة.
- كل جزء ليه `_part.json`: عنوانه، قسمه، مالكه، ملفاته، ومدخلاته.
- `LINKS.json` بيقول الأجزاء بترتبط إزاي، و`PROJECT.md` هو النسخة بعد الربط.
- `INDEX.md` فهرس كل ملف، و`MANIFEST.json` بصمة الشجرة (سطر وبايت وبصمة لكل ملف).

التسليم بيتقسم بطريقتين، بالترتيب:
1. لو الكاتب حاطط بلوكات `[[file: المسار]] … [[/file]]`، بنستخدم المسارات دي —
   كده مشروع كود بيطلع شجرة ملفات حقيقية (`src/app.py`، `styles/main.css`…).
2. غير كده بنقسم على العناوين: كل `##` = ملف، ولو الملف عدّى السقف بيتقسم عند
   الفقرات لملفات أصغر. مفيش ملف بيتخطى السقف، ومفيش ملف من غير عنوان.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
from datetime import datetime
from pathlib import Path

# السقوف: رقم صريح، مش إحساس. تعديلها في مكان واحد بس.
MAX_FILE_LINES = 80         # أقصى سطور في الملف الواحد (نصوص)
MAX_FILE_LINES_CODE = 200   # أقصى سطور لملف كود — الكود بيتقسم على المسؤولية مش بالسطور
MAX_FILE_BYTES = 6000       # أقصى بايت في الملف الواحد
MAX_FILES_PER_PART = 24     # أقصى ملفات في الجزء الواحد
MAX_PARTS = 8               # أقصى أجزاء في المشروع الواحد
MIN_FILE_CHARS = 20         # أقل من كده = ملف فاضي، والبواية بترفضه

FILE_BLOCK = re.compile(r"\[\[file:\s*([^\]\n]+?)\s*\]\](.*?)\[\[/file\]\]", re.S)
# ترتيب المسؤوليات جوّه نص واحد (مفيش عناوين): «أولاً: … ثانياً: …»
INLINE_MARK = re.compile(
    r"(أول[اً]*|ثاني[اً]*|ثالث[اً]*|رابع[اً]*|خامس[اً]*|سادس[اً]*|سابع[اً]*|ثامن[اً]*|"
    r"تاسع[اً]*|عاشر[اً]*)\s*[:：]")
HEADING1 = re.compile(r"^#\s+(.+?)\s*$")
HEADING2 = re.compile(r"^##\s+(.+?)\s*$")
HEADING3 = re.compile(r"^###\s+(.+?)\s*$")
FENCE = "```"
BAD_PATH = re.compile(r"^[/\\]|\.\.|^[A-Za-z]:")
SAFE_NAME = re.compile(r"[^\w\u0600-\u06FF\-.]+")


def now_iso() -> str:
    return datetime.now().astimezone().replace(microsecond=0).isoformat()


# ---------------------------------------------------------------- أسماء ومسارات

def slug(text: str, limit: int = 40) -> str:
    """اسم فولدر/ملف من عنوان عربي أو إنجليزي: بدون مسافات ولا رموز غريبة."""
    text = (text or "").strip()
    text = re.sub(r"\s+", "-", text)
    text = SAFE_NAME.sub("", text)
    text = re.sub(r"-{2,}", "-", text).strip("-.")
    return (text[:limit].strip("-.") or "جزء")


def clean_rel(name: str) -> str:
    """مسار نسبي آمن جوّه فولدر الجزء: مفيش مطلق، مفيش `..`، مفيش عمق زيادة."""
    raw = (name or "").strip().replace("\\", "/").lstrip("./")
    if not raw or BAD_PATH.search(raw):
        return ""
    parts_ = [p for p in raw.split("/") if p and p not in (".", "..")]
    if not parts_ or len(parts_) > 4:
        return ""
    safe = [slug(p, 40) if i < len(parts_) - 1 else _safe_file(p) for i, p in enumerate(parts_)]
    return "/".join(safe)


def _safe_file(name: str) -> str:
    stem, dot, ext = name.rpartition(".")
    if not dot:
        return slug(name, 48)
    ext = re.sub(r"[^A-Za-z0-9]+", "", ext)[:8] or "txt"
    return f"{slug(stem, 40)}.{ext}"


def _line_cap(name: str) -> int:
    """سقف السطور حسب نوع الملف: نصوص ٨٠، كود ٢٠٠."""
    suffix = Path(name).suffix.lower()
    return MAX_FILE_LINES if suffix in (".md", ".txt", ".json", "") else MAX_FILE_LINES_CODE


def count_lines(text: str) -> int:
    return len((text or "").splitlines())


# ---------------------------------------------------------------- التقسيم

def extract_file_blocks(text: str) -> list[tuple[str, str]]:
    """بلوكات `[[file: المسار]] … [[/file]]`: ملفات صريحة زي ما الكاتب كتبها."""
    return [(m.group(1).strip(), m.group(2)) for m in FILE_BLOCK.finditer(text or "")]


def _title_of(text: str) -> str:
    for line in (text or "").splitlines():
        if line.startswith("#"):
            return line.lstrip("#").strip()
    return ""


def sections(text: str, level: int = 2) -> list[tuple[str, list[str]]]:
    """يقسم النص على العناوين، وبيتجاهل أي عنوان جوّه بلوك كود."""
    lines = (text or "").splitlines()
    heads: list[tuple[int, str]] = []
    in_fence = False
    pattern = {1: HEADING1, 2: HEADING2, 3: HEADING3}.get(level, HEADING2)
    for i, line in enumerate(lines):
        if line.strip().startswith(FENCE):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = pattern.match(line)
        if match:
            heads.append((i, match.group(1)))
    if not heads:
        if level == 2:
            return sections(text, level=3)
        if level == 3:
            return sections(text, level=1)
        return [("المحتوى", lines)]
    if level == 1:
        # عنوان المستند في أول سطر مش قسم: بيتشال من التقسيم قبل حساب المقدمة
        heads = [(i, t) for i, t in heads if i > 0]
        if not heads:
            return [("المحتوى", lines)]
    out: list[tuple[str, list[str]]] = []
    pre = lines[: heads[0][0]]
    if sum(1 for line in pre if line.strip()) > 1:
        out.append(("مقدمة", pre))
    for n, (index, title) in enumerate(heads):
        end = heads[n + 1][0] if n + 1 < len(heads) else len(lines)
        out.append((title, lines[index + 1:end]))
    return out


def _paragraphs(lines: list[str]) -> list[list[str]]:
    out: list[list[str]] = []
    cur: list[str] = []
    for line in lines:
        if not line.strip():
            if cur:
                out.append(cur)
                cur = []
            continue
        cur.append(line)
    if cur:
        out.append(cur)
    return out


def chunk(lines: list[str], max_lines: int = MAX_FILE_LINES) -> list[str]:
    """يقصّ جسم قسم لملفات تحت السقف، والتقسيم عند الفقرات مش في نص جملة."""
    chunks: list[list[str]] = []
    cur: list[str] = []
    for para in _paragraphs(lines):
        while len(para) > max_lines:
            head, para = para[:max_lines], para[max_lines:]
            if cur:
                chunks.append(cur)
                cur = []
            chunks.append(head)
        if cur and len(cur) + 1 + len(para) > max_lines:
            chunks.append(cur)
            cur = []
        if cur:
            cur.append("")
        cur.extend(para)
    if cur:
        chunks.append(cur)
    return ["\n".join(c).strip("\n") for c in chunks if any(line.strip() for line in c)]


def _inline_sections(text: str) -> list[tuple[str, list[str]]]:
    """نص طويل من غير عناوين: بيتقسم على ترتيب المسؤوليات (أولاً/ثانياً/…).

    الكاتب الحقيقي بيكتب أحيانًا فقرة واحدة فيها كل حاجة؛ من غير ده الجزء بيطلع
    ملف واحد ضخم، وده اللي محمد قال عليه «ممنوع». التقسيم هنا على علامات
    المسؤولية اللي هو كتبها، مش على طول السطور.
    """
    marks = [(m.start(), m.group(1)) for m in INLINE_MARK.finditer(text or "")]
    if len(marks) < 2:
        return []
    out: list[tuple[str, list[str]]] = []
    head = (text[:marks[0][0]]).strip()
    if len(head) > 40:
        out.append(("مقدمة", head.splitlines()))
    for i, (pos, label) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(text)
        body = text[pos:end].strip()
        title = f"{label} " + " ".join(body[len(label):].lstrip(" :：").split()[:6])
        out.append((title.strip(" :："), body.splitlines()))
    return out


def part_files(text: str) -> list[dict]:
    """ملفات الجزء: بلوكات صريحة لو موجودة، وإلا عناوين مقصوصة عند السقف."""
    text = (text or "").strip("\n")
    if not text.strip():
        return []
    blocks = extract_file_blocks(text)
    if blocks:
        files: list[dict] = []
        used: set[str] = set()
        for name, content in blocks:
            rel = clean_rel(name)
            if not rel:
                continue
            base = rel
            bump = 2
            while rel in used:
                path = Path(base)
                rel = str(path.with_name(f"{path.stem}-{bump}{path.suffix}"))
                bump += 1
            used.add(rel)
            body = content.strip("\n")
            if len(body) < MIN_FILE_CHARS:
                continue
            files.append({"name": rel, "title": _title_of(body) or Path(rel).stem,
                          "content": body + "\n"})
        if len(files) > MAX_FILES_PER_PART:
            files = files[:MAX_FILES_PER_PART]
            files[0]["overflow"] = True   # الباقي اتشال — البوابة لازم تشوفه وتوقف
        return files

    sections_list = sections(text)
    if (len(sections_list) == 1 and sections_list[0][0] == "المحتوى"
            and len(text) > 200):
        inline = _inline_sections(text)
        if len(inline) >= 2:
            sections_list = inline

    files: list[dict] = []
    counter = 0
    for index, (title, lines) in enumerate(sections_list, 1):
        if not any(line.strip() for line in lines):
            continue
        # المقدمة بتاخد 00، وبعدها الترقيم بيكمل 01، 02…
        counter = 0 if (title == "مقدمة" and index == 1) else counter + 1
        pieces = chunk(lines, MAX_FILE_LINES - 2)
        for k, piece in enumerate(pieces, 1):
            head = f"# {title}" + (f" ({k})" if len(pieces) > 1 else "")
            name = f"{counter:02d}-{slug(title)}" + (f"-{k}" if len(pieces) > 1 else "") + ".md"
            files.append({"name": name, "title": title,
                          "content": head + "\n\n" + piece.strip("\n") + "\n"})
    if len(files) <= MAX_FILES_PER_PART:
        return files
    # جزء فيه عناوين أكتر من السقف: مفيش حاجة بتتشال — الباقي بيتحول ملفات
    # مقصوصة بالسقف، والجزء بيتعلّم عليه إنه محتاج يتقسم (check_tree).
    keep = files[: MAX_FILES_PER_PART - 1]
    overflow: list[str] = []
    for item in files[MAX_FILES_PER_PART - 1:]:
        overflow.extend(item["content"].splitlines())
        overflow.append("")
    extra = []
    for k, piece in enumerate(chunk(overflow, MAX_FILE_LINES - 2), 1):
        extra.append({"name": f"{MAX_FILES_PER_PART:02d}-باقي-{k}.md",
                      "title": "باقي الأجزاء", "overflow": True,
                      "content": f"# باقي الأجزاء ({k})\n\n{piece.strip(chr(10))}\n"})
    return keep + extra


# ---------------------------------------------------------------- بناء الشجرة

def build_project(root: Path, run_id: str, request: str, goal: str,
                  parts: list[dict]) -> dict:
    """بيكتب شجرة المشروع على الديسك وبيرجع وصفها.

    كل عنصر في `parts` فيه: title, text, واختياري dept/owner.
    """
    root = Path(root)
    if not run_id or "/" in run_id or "\\" in run_id or run_id in (".", ".."):
        raise ValueError(f"معرّف تشغيل مش صالح كاسم فولدر: {run_id!r}")
    proj_dir = root / run_id
    if proj_dir.exists():
        shutil.rmtree(proj_dir)
    proj_dir.mkdir(parents=True, exist_ok=True)

    out_parts: list[dict] = []
    for index, part in enumerate(parts[:MAX_PARTS], 1):
        title = str(part.get("title") or f"جزء {index}").strip()
        folder = f"{index:02d}-{slug(title)}"
        pdir = proj_dir / folder
        pdir.mkdir(parents=True, exist_ok=True)
        files = part_files(str(part.get("text") or ""))
        written: list[dict] = []
        for item in files:
            target = pdir / item["name"]
            target.parent.mkdir(parents=True, exist_ok=True)
            body = item["content"]
            target.write_text(body, encoding="utf-8")
            raw = body.encode("utf-8")
            written.append({
                "name": item["name"],
                "title": item["title"],
                "path": f"{folder}/{item['name']}",
                "abs": str(target),
                "lines": count_lines(body),
                "cap_lines": _line_cap(item["name"]),
                "bytes": len(raw),
                "sha256": hashlib.sha256(raw).hexdigest()[:16],
            })
        meta = {
            "id": folder,
            "title": title,
            "dept": str(part.get("dept") or ""),
            "owner": str(part.get("owner") or ""),
            "purpose": str(part.get("purpose") or title),
            "files": [{"name": f["name"], "lines": f["lines"], "bytes": f["bytes"]} for f in written],
            "depends_on": [out_parts[-1]["id"]] if out_parts else [],
            "provides": [f["title"] for f in written],
            "overflow": any(item.get("overflow") for item in files),
        }
        (pdir / "_part.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        out_parts.append({
            "id": folder,
            "dir": str(pdir),
            "title": title,
            "dept": meta["dept"],
            "owner": meta["owner"],
            "purpose": meta["purpose"],
            "files": written,
            "depends_on": meta["depends_on"],
            "overflow": meta["overflow"],
        })

    project = {
        "dropped_parts": max(0, len(parts) - MAX_PARTS),
        "id": run_id,
        "dir": str(proj_dir),
        "parts": out_parts,
        "request": request,
        "goal": goal,
        "created_at": now_iso(),
    }
    project["links"] = _links(project)
    (proj_dir / "LINKS.json").write_text(
        json.dumps(project["links"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (proj_dir / "PROJECT.md").write_text(assemble(project), encoding="utf-8")
    _write_index(project)
    _write_manifest(project)
    return project


def _links(project: dict) -> dict:
    """عقد الربط: كل جزء بياخد مخرجات اللي قبله، وبيسلّم عناوين ملفاته للي بعده."""
    order = [p["id"] for p in project["parts"]]
    links = []
    for index, part in enumerate(project["parts"]):
        if index == 0:
            continue
        prev = project["parts"][index - 1]
        links.append({
            "from": prev["id"],
            "to": part["id"],
            "contract": (f"«{part['title']}» بياخد مخرجات «{prev['title']}» "
                         f"({len(prev['files'])} ملف: {', '.join(f['name'] for f in prev['files'][:4])}"
                         + ("…" if len(prev["files"]) > 4 else "") + ") وبيبني عليها."),
        })
    return {
        "project": project["id"],
        "order": order,
        "links": links,
        "assemble": "PROJECT.md",
        "rule": "الأجزاء بتترابط بعقد مكتوب هنا، والمراجعة التكاملية بتقرا العقد ده "
                "مع الفهرس وبتقول فيه فجوة أو تعارض.",
        "created_at": project["created_at"],
    }


def _write_index(project: dict) -> None:
    lines = ["# فهرس المشروع", "",
             f"**الطلب:** {project['request']}",
             f"**الهدف:** {project['goal']}",
             f"**الأجزاء:** {len(project['parts'])} · "
             f"**الملفات:** {sum(len(p['files']) for p in project['parts'])}",
             "", "| الجزء | الملف | المسؤولية | سطر | بايت |",
             "| --- | --- | --- | --- | --- |"]
    for part in project["parts"]:
        for item in part["files"]:
            lines.append(f"| {part['id']} | `{item['name']}` | {item['title']} | "
                         f"{item['lines']} | {item['bytes']} |")
    lines += ["", "## عقد الربط", ""]
    for link in project["links"]["links"]:
        lines.append(f"- `{link['from']}` → `{link['to']}`: {link['contract']}")
    if not project["links"]["links"]:
        lines.append("- جزء واحد، مفيش ربط مطلوب.")
    lines.append("")
    Path(project["dir"], "INDEX.md").write_text("\n".join(lines), encoding="utf-8")


def _write_manifest(project: dict) -> None:
    manifest = {
        "project": project["id"],
        "created_at": project["created_at"],
        "caps": {"file_lines": MAX_FILE_LINES, "file_bytes": MAX_FILE_BYTES,
                 "files_per_part": MAX_FILES_PER_PART, "parts": MAX_PARTS},
        "parts": [{"id": p["id"], "title": p["title"], "dept": p["dept"], "owner": p["owner"],
                   "files": [{"name": f["name"], "lines": f["lines"], "bytes": f["bytes"],
                              "sha256": f["sha256"]} for f in p["files"]]}
                  for p in project["parts"]],
        "totals": {
            "parts": len(project["parts"]),
            "files": sum(len(p["files"]) for p in project["parts"]),
            "lines": sum(f["lines"] for p in project["parts"] for f in p["files"]),
            "bytes": sum(f["bytes"] for p in project["parts"] for f in p["files"]),
        },
    }
    Path(project["dir"], "MANIFEST.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def assemble(project: dict) -> str:
    """النسخة المترابطة: الأجزاء بترتيبها، وكل ملف باسمه — ده اللي بيتقرا في المراجعة التكاملية."""
    lines = [f"# {project['id']}", "",
             f"**الطلب:** {project['request']}",
             f"**الهدف:** {project['goal']}", ""]
    for part in project["parts"]:
        lines += [f"## {part['title']}", "",
                  f"*الجزء `{part['id']}` · {part['dept'] or 'قسم غير محدد'}"
                  + (f" · مالكه: {part['owner']}" if part["owner"] else "") + "*", ""]
        for item in part["files"]:
            body = Path(item["abs"]).read_text(encoding="utf-8").strip("\n")
            lines += [f"### ملف `{item['name']}`", "", body, ""]
    return "\n".join(lines)


# ---------------------------------------------------------------- الفحص والعرض

def refresh(project: dict) -> dict:
    """يعيد قراية الشجرة من الديسك بعد أي تعديل (بوابة الأرقام بتعدّل الملفات).

    من غيره البصمة والفهرس بيفضلوا على الحجم القديم، والتسليم يقول رقم غلط.
    """
    for part in project["parts"]:
        for item in part["files"]:
            path = Path(item["abs"])
            if not path.exists():
                item["lines"], item["bytes"] = 0, 0
                continue
            raw = path.read_bytes()
            item["bytes"] = len(raw)
            item["lines"] = count_lines(raw.decode("utf-8", errors="replace"))
            item["sha256"] = hashlib.sha256(raw).hexdigest()[:16]
    proj_dir = Path(project["dir"])
    (proj_dir / "PROJECT.md").write_text(assemble(project), encoding="utf-8")
    _write_index(project)
    _write_manifest(project)
    return project


def check_tree(project: dict) -> list[str]:
    """مخالفات الشجرة: ملف ضخم، ملف فاضي، جزء من غير ملفات، مسار مكرر."""
    problems: list[str] = []
    if not project["parts"]:
        problems.append("المشروع من غير أي جزء.")
    if project.get("dropped_parts"):
        problems.append(f"فيه {project['dropped_parts']} جزء اتشال عشان سقف الأجزاء "
                        f"({MAX_PARTS}) — المشروع محتاج يتقسم.")
    seen: dict[str, str] = {}
    for part in project["parts"]:
        if not part["files"]:
            problems.append(f"الجزء `{part['id']}` من غير أي ملف.")
        if len(part["files"]) > MAX_FILES_PER_PART:
            problems.append(f"الجزء `{part['id']}` فيه {len(part['files'])} ملف "
                            f"(السقف {MAX_FILES_PER_PART}).")
        if part.get("overflow"):
            problems.append(f"الجزء `{part['id']}` فيه عناوين أكتر من {MAX_FILES_PER_PART}، "
                            "والباقي اتجمع في ملف — الجزء محتاج يتقسم أجزاء.")
        for item in part["files"]:
            key = f"{part['id']}/{item['name']}"
            if key in seen:
                problems.append(f"ملف مكرر: `{key}`.")
            seen[key] = part["id"]
            cap = item.get("cap_lines") or _line_cap(item["name"])
            if item["lines"] > cap:
                problems.append(f"`{key}` فيه {item['lines']} سطر (السقف {cap}).")
            if item["bytes"] > MAX_FILE_BYTES:
                problems.append(f"`{key}` حجمه {item['bytes']} بايت (السقف {MAX_FILE_BYTES}).")
            if item["bytes"] < MIN_FILE_CHARS:
                problems.append(f"`{key}` فاضي أو شبه فاضي ({item['bytes']} بايت).")
    return problems


def render_tree(path: str | Path, label: str = "") -> str:
    """رسم الشجرة من الديسك نفسه، بسطر و حجم لكل ملف — دليل مش وصف."""
    root = Path(path)
    if not root.exists():
        return "(الشجرة مش موجودة)"
    out = [f"{label or root.name}/"]

    def walk(folder: Path, prefix: str) -> None:
        entries = sorted(folder.iterdir(), key=lambda p: (p.is_file(), p.name))
        for index, entry in enumerate(entries):
            last = index == len(entries) - 1
            branch = "└── " if last else "├── "
            if entry.is_dir():
                out.append(f"{prefix}{branch}{entry.name}/")
                walk(entry, prefix + ("    " if last else "│   "))
            else:
                try:
                    size = count_lines(entry.read_text(encoding="utf-8", errors="replace"))
                    note = f"  ({size} سطر)"
                except OSError:
                    note = ""
                out.append(f"{prefix}{branch}{entry.name}{note}")

    walk(root, "")
    return "\n".join(out)
