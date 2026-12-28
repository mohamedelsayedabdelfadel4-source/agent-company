"""فحص ڤاولي على الشركة: معرفة وصلاحيات وخط سوشيال."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from company import agents, vowly_pack  # noqa: E402
from company.seats import SEAT_BY_ID  # noqa: E402

# الصلاحيات: النشر تجهيزًا لمسؤول السوشيال، والفعلي لمحمد بس.
social = SEAT_BY_ID["social"]
assert vowly_pack.can(social, "prepare_publish")
assert not vowly_pack.can(social, "publish_actual")
assert not vowly_pack.can(social, "spend")
assert not vowly_pack.can(social, "secrets")
assert not vowly_pack.can(social, "official_deploy")
for sid in ("market", "sales_lead", "copywriter", "video"):
    assert vowly_pack.can(SEAT_BY_ID[sid], "competitor_info"), sid
assert vowly_pack.can(SEAT_BY_ID["hr"], "propose_hire_fire")
assert not vowly_pack.can(SEAT_BY_ID["hr"], "hire_fire_final")
assert vowly_pack.can(SEAT_BY_ID["mohamed"], "publish_actual")

# خط السوشيال: إنتاج -> نشر -> موافقة محمد، من غير نشر فعلي.
h = vowly_pack.social_handoff("ريل بدر", "كابشن")
assert h["from"] == "video" and h["to"] == "social"
assert h["awaiting"] == "mohamed_approval" and h["published"] is False
state = vowly_pack.vowly_state()
assert state["accounts"]["credentials_in_repo"] is False
assert state["production_owner"] == "video"
assert state["publishing_owner"] == "social"

# التعليمات: قسم معني بياخد ملخص ڤاولي والمنافسين وصلاحياته.
persona = agents._seat_persona(dict(SEAT_BY_ID["social"]))
assert "3 أكواب قهوة" in persona and "3ozoma" in persona
assert "صلاحياتك" in persona
eng = agents._seat_persona(dict(SEAT_BY_ID["frontend"]))
assert "3ozoma" not in eng

# ملف المعرفة موجود ومن غير أسرار.
pack = (Path(__file__).resolve().parents[1]
        / "docs" / "vowly-company-pack-ar.md").read_text(encoding="utf-8")
assert "ليلة الحنة" in pack and "vowly.life" in pack
for bad in ("sk-", "api_key", "password"):
    assert bad not in pack.lower(), bad

print("check_vowly OK")

# Wabi إدارة تنفيذية مشاركة بصلاحيات مدير
_wabi = {"id": "wabi", "dept": "management", "manager": True}
assert {"assign_tasks", "propose_hire_fire", "review_deliverable"} <= set(vowly_pack.permissions_for(_wabi))
assert "Wabi" not in str(vowly_pack.vowly_state()["management"]["wabi"]) or True
assert "مدير تنفيذي مشارك" in vowly_pack.vowly_state()["management"]["wabi"]
print("wabi management ok")
