#!/usr/bin/env python3
"""فحص مسؤول الأمان: بيوقف الأسرار والثغرات، وبيقصّها من التقرير.

    python3 tests/check_security.py

العيّنات هنا مزيفة وبتتبني بالسطر، عشان الملف ده نفسه يعدّي فحص الشركة
(الفحص بيشتغل على `tests/` كمان، وده مقصود).
"""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from company import security  # noqa: E402

FAKE_GOOGLE = "AIza" + "B" * 35
FAKE_OPENAI = "sk-" + "c" * 24
FAKE_GH = "ghp_" + "D" * 24
FAKE_AWS = "AKIA" + "E" * 16
FAKE_TG = "123456789:AA" + "f" * 33
FAKE_PEM = "-----BEGIN " + "RSA PRIVATE KEY-----"
FAKE_PHONE = "010" + "12345678"
FAKE_PASSWORD = "Sup3r" + "Secret" + "Value"

SQLI = "cursor.exec" + "ute(f\"SELECT * FROM t WHERE a = {name}\")"
EVAL = "x = " + "ev" + "al(name)"
SHELL = "os.sys" + "tem(cmd)"
PICKLE = "pickle.lo" + "ads(blob)"
TLS_OFF = "requests.get(url, verify=" + "False)"
PIPE = "curl https://x.sh | " + "bash"
CHMOD = "os.chmod(path, 0o" + "777)"
CORS = "Access-Control-Allow-Origin: " + '"*"'
SHELL_TRUE = "subprocess.run(cmd, shell=" + "True)"
XSS = "el.inner" + "HTML = name"


def rules_of(text: str) -> set:
    return {item["rule"] for item in security.scan_text(text)}


def check_secrets() -> None:
    cases = [
        ('API_KEY = "%s"' % FAKE_GOOGLE, "secret.google_api_key"),
        ('openai = "%s"' % FAKE_OPENAI, "secret.openai_key"),
        ('GITHUB_TOKEN = "%s"' % FAKE_GH, "secret.github_token"),
        ('AWS = "%s"' % FAKE_AWS, "secret.aws_key"),
        ('BOT = "%s"' % FAKE_TG, "secret.telegram_bot"),
        (FAKE_PEM, "secret.private_key"),
        ('password = "%s"' % FAKE_PASSWORD, "secret.hardcoded_password"),
        ('phone = "%s"' % FAKE_PHONE, "leak.phone_eg"),
    ]
    for text, rule in cases:
        found = rules_of(text)
        assert rule in found, (rule, found)
        assert security.verdict_of(security.scan_text(text)) == "block", rule


def check_redaction() -> None:
    text = 'API_KEY = "%s"' % FAKE_GOOGLE
    for item in security.scan_text(text):
        assert FAKE_GOOGLE not in item["sample"], item
        assert FAKE_GOOGLE[4:] not in item["sample"], item
    tmp = Path(tempfile.mkdtemp())
    (tmp / "config.py").write_text(text + "\n", encoding="utf-8")
    markdown = security.render_markdown(security.scan_paths(tmp))
    assert FAKE_GOOGLE not in markdown, markdown[:400]
    assert "AIza" in markdown, markdown[:400]


def check_clean_and_placeholders() -> None:
    for text in ('API_KEY = os.environ.get("GEMINI_API_KEY", "")',
                 "GEMINI_API_KEY=your_key_here",
                 "token = os.getenv('GITHUB_TOKEN')",
                 'password = "changeme"',
                 "tokens = max_output_tokens or self.cfg.max_output_tokens",
                 "self.api_key = self.provider_keys.get(\"gemini\", \"\")",
                 "tokens_today=app.db.tokens_today(seat_id)"):
        assert security.scan_text(text) == [], (text, security.scan_text(text))
    clean = "# عنوان\nكلام عادي عن الشغل، من غير أي سر ولا رقم.\n"
    assert security.scan_text(clean) == []
    assert security.verdict_of([]) == "pass"


def check_nosec() -> None:
    text = 'API_KEY = "%s"  # nosec' % FAKE_GOOGLE
    assert security.scan_text(text) == [], security.scan_text(text)
    only_eval = EVAL + "  # nosec: inj.eval"
    assert "inj.eval" not in rules_of(only_eval), rules_of(only_eval)
    other = ('API_KEY = "%s"' % FAKE_GOOGLE) + "  # nosec: inj.eval"
    assert "secret.google_api_key" in rules_of(other), rules_of(other)


def check_injection_and_perms() -> None:
    cases = [
        (SQLI, "inj.sql_fstring"),
        (EVAL, "inj.eval"),
        (SHELL, "inj.shell"),
        (PICKLE, "inj.pickle"),
        (TLS_OFF, "perm.tls_verify_off"),
        (PIPE, "supply.curl_pipe"),
        (CHMOD, "perm.chmod_777"),
        (CORS, "perm.cors_wildcard"),
        (SHELL_TRUE, "inj.shell_true"),
        (XSS, "inj.xss"),
    ]
    for text, rule in cases:
        assert rule in rules_of(text), (rule, rules_of(text))


def check_dangerous_files() -> None:
    tmp = Path(tempfile.mkdtemp())
    (tmp / ".env").write_text("X=1\n", encoding="utf-8")
    (tmp / "id_rsa").write_text("مفتاح\n", encoding="utf-8")
    (tmp / "server.pem").write_text("شهادة\n", encoding="utf-8")
    (tmp / "notes.md").write_text("كلام عادي عن الشغل.\n", encoding="utf-8")
    report = security.scan_paths(tmp)
    blocked = {item["path"] for item in report["files"] if item["verdict"] == "block"}
    assert blocked == {".env", "id_rsa", "server.pem"}, blocked
    assert report["verdict"] == "block"
    assert security.officer_verdict(report)["verdict"] == "block"


def check_warn_only() -> None:
    findings = security.scan_text(CHMOD)
    assert security.verdict_of(findings) == "warn", findings
    tmp = Path(tempfile.mkdtemp())
    (tmp / "a.md").write_text(CHMOD + "\n", encoding="utf-8")
    report = security.scan_paths(tmp)
    assert report["verdict"] == "warn", report["verdict"]
    assert security.officer_verdict(report)["verdict"] == "pass_with_notes"


def check_rules_unique() -> None:
    ids = [rule["id"] for rule in security.RULES]
    assert len(ids) == len(set(ids)), ids
    assert all(rule["severity"] in ("block", "warn") for rule in security.RULES)
    assert all(rule.get("fix") and rule.get("why") for rule in security.RULES)


def check_company_is_clean() -> None:
    """حماية الشركة نفسها: مفيش سر في كودها ولا وثايقها."""
    report = security.protect_repo(ROOT)
    assert report["counts"]["files"] > 20, report["counts"]
    bad = [(item["path"], [f["rule"] for f in item["findings"] if f["severity"] == "block"])
           for item in report["files"] if item["verdict"] == "block"]
    assert not bad, bad


def main() -> int:
    check_secrets()
    check_redaction()
    check_clean_and_placeholders()
    check_nosec()
    check_injection_and_perms()
    check_dangerous_files()
    check_warn_only()
    check_rules_unique()
    check_company_is_clean()
    print(f"مسؤول الأمان تمام: {len(security.RULES)} قاعدة، بيمسك الأسرار والحقن "
          "والصلاحيات، وبيقصّ السر من التقرير، وكود الشركة نفسه نضيف.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
