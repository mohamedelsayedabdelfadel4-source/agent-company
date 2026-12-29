#!/usr/bin/env python3
"""فحص التقسيم: فولدر لكل جزء، ملف صغير لكل مسؤولية، وفهرس وبصمة وعقد ربط.

    python3 tests/check_parts.py
"""
import inspect
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from company import parts  # noqa: E402

SAMPLE = """مقدمة قصيرة عن الشغل.

## الخلاصة
الفكرة في سطرين واضحين.

## اللي بيتنفذ
1. خطوة أولى.
2. خطوة تانية.

## اللي محتاج قرار محمد
السعر والنشر.
"""

CODE = """[[file: README.md]]
# عدّاد الفرح
أداة صغيرة بتحسب الأيام المتبقية لموعد الفرح.
[[/file]]
[[file: src/countdown.py]]
# حساب الأيام
def days_left(today, wedding):
    return (wedding - today).days
[[/file]]
[[file: ../secret/x.py]]
مش المفروض يتكتب.
[[/file]]
"""


def check_split_by_headings() -> None:
    files = parts.part_files(SAMPLE)
    names = [f["name"] for f in files]
    assert names == ["01-الخلاصة.md", "02-اللي-بيتنفذ.md",
                     "03-اللي-محتاج-قرار-محمد.md"], names
    # مقدمة من سطرين بتبقى ملف لوحدها، والمقدمة من سطر واحد بتتشال
    two_lines = "سطر مقدمة أول.\nسطر مقدمة تاني.\n\n## الخلاصة\nكلام.\n"
    assert [f["name"] for f in parts.part_files(two_lines)][0] == "00-مقدمة.md"
    for item in files:
        assert item["content"].lstrip().startswith("#"), item["name"]
        assert parts.count_lines(item["content"]) <= parts.MAX_FILE_LINES, item["name"]


def check_big_section_splits() -> None:
    body = "\n\n".join(f"فقرة رقم {i} فيها كلام كتير شوية عن الموضوع." for i in range(1, 61))
    text = "## قسم طويل\n" + body
    files = parts.part_files(text)
    assert len(files) > 1, [f["name"] for f in files]
    for item in files:
        assert parts.count_lines(item["content"]) <= parts.MAX_FILE_LINES, item["name"]


def check_fences_ignored() -> None:
    text = "## كود\n```bash\n# تعليق جوّه كود\n## مش عنوان\n```\nكلام.\n"
    files = parts.part_files(text)
    assert [f["name"] for f in files] == ["01-كود.md"], [f["name"] for f in files]


def check_inline_responsibilities() -> None:
    """نص واحد طويل من غير عناوين بيتقسم على ترتيب المسؤوليات."""
    text = ("مسار الطلب في الموقع: أولاً: اختيار القالب: العميل بيختار القالب من المعرض، "
            "ونقطة اللبس إن الأسماء بتبقى جوّه الدعوة مش على الوش. ثانياً: إدخال البيانات: "
            "اسم أول وتاريخ وقاعة، ومفيش أي ادعاء لـ RSVP. ثالثاً: إرسال الطلب: زر الإرسال، "
            "والسعر مجانًا لحد أول يناير وبعدها برسوم. رابعاً: استلام الدعوة: لينك على واتساب.")
    files = parts.part_files(text)
    assert len(files) >= 3, [f["name"] for f in files]
    for item in files:
        assert parts.count_lines(item["content"]) <= parts.MAX_FILE_LINES, item["name"]
    # النص القصير ما بيتقسمش: قسم واحد كفاية
    short = "أولاً: كلمتين. ثانياً: كلمتين."
    assert len(parts.part_files(short)) == 1, parts.part_files(short)


def check_explicit_files() -> None:
    files = parts.part_files(CODE)
    names = [f["name"] for f in files]
    assert "README.md" in names, names
    assert "src/countdown.py" in names, names
    # مسار فيه `..` مرفوض، ومفيش ملف برّه فولدر الجزء
    assert all(".." not in name for name in names), names
    assert not any(name.startswith("/") for name in names), names


def check_project_tree() -> None:
    tmp = Path(tempfile.mkdtemp())
    project = parts.build_project(tmp, "run-test", "طلب", "هدف", [
        {"title": "تسويق", "text": SAMPLE, "dept": "marketing", "owner": "مدير قسم التسويق"},
        {"title": "كود", "text": CODE, "dept": "engineering"},
    ])
    root = Path(project["dir"])
    assert (root / "INDEX.md").exists()
    assert (root / "MANIFEST.json").exists()
    assert (root / "LINKS.json").exists()
    assert (root / "PROJECT.md").exists()
    assert (root / "01-تسويق" / "_part.json").exists(), sorted(p.name for p in root.iterdir())

    manifest = json.loads((root / "MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["totals"]["parts"] == 2, manifest["totals"]
    files_on_disk = [p for p in root.rglob("*") if p.is_file()
                     and p.name not in ("INDEX.md", "MANIFEST.json", "LINKS.json",
                                        "PROJECT.md", "_part.json")]
    assert manifest["totals"]["files"] == len(files_on_disk), (
        manifest["totals"]["files"], len(files_on_disk))

    links = json.loads((root / "LINKS.json").read_text(encoding="utf-8"))
    assert links["order"] == ["01-تسويق", "02-كود"], links["order"]
    assert links["links"][0]["from"] == "01-تسويق", links
    assert links["links"][0]["to"] == "02-كود", links

    assert parts.check_tree(project) == [], parts.check_tree(project)

    tree = parts.render_tree(project["dir"], "projects/run-test")
    assert "01-تسويق/" in tree and "02-كود/" in tree, tree
    assert "src/" in tree, tree

    assembled = (root / "PROJECT.md").read_text(encoding="utf-8")
    assert "## تسويق" in assembled and "## كود" in assembled, assembled[:200]
    index = (root / "INDEX.md").read_text(encoding="utf-8")
    assert "| الجزء | الملف | المسؤولية | سطر | بايت |" in index, index[:200]


def check_tree_rejects_big_file() -> None:
    tmp = Path(tempfile.mkdtemp())
    project = parts.build_project(tmp, "run-big", "طلب", "هدف",
                                  [{"title": "جزء", "text": SAMPLE}])
    target = Path(project["parts"][0]["files"][0]["abs"])
    target.write_text("\n".join(f"سطر {i}" for i in range(parts.MAX_FILE_LINES + 20)),
                      encoding="utf-8")
    parts.refresh(project)
    problems = parts.check_tree(project)
    assert any("سطر" in item for item in problems), problems


def check_empty_part() -> None:
    tmp = Path(tempfile.mkdtemp())
    project = parts.build_project(tmp, "run-empty", "طلب", "هدف",
                                  [{"title": "فاضي", "text": "   "}])
    assert parts.part_files("   ") == []
    problems = parts.check_tree(project)
    assert any("من غير أي ملف" in item for item in problems), problems


def check_writer_is_told_to_split() -> None:
    """قاعدة التقسيم لازم تكون في برومبت الكاتب نفسه، مش في دماغنا بس.

    اتمسحت مرة في كوميت تاني ورجعت الأجزاء ملف واحد ضخم، فالاختبار بيحرسها.
    """
    from company import agents  # noqa: E402

    assert "##" in agents.PARTS_RULE, agents.PARTS_RULE
    assert "[[file:" in agents.PARTS_RULE, agents.PARTS_RULE
    assert agents.PARTS_RULE in agents.WRITER_SYSTEM, "قاعدة التقسيم مش في برومبت الكاتب"
    assert "PARTS_RULE" in inspect.getsource(agents.specialist), \
        "قاعدة التقسيم مش في برومبت الموظف المتخصص"


def main() -> int:
    check_split_by_headings()
    check_big_section_splits()
    check_fences_ignored()
    check_inline_responsibilities()
    check_writer_is_told_to_split()
    check_explicit_files()
    check_project_tree()
    check_tree_rejects_big_file()
    check_empty_part()
    print("التقسيم تمام: فولدر لكل جزء، ملف صغير لكل مسؤولية، وفهرس وعقد ربط وبصمة.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
