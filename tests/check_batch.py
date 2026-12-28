#!/usr/bin/env python3
"""دفعة المهام: لفة واحدة تشغّل كذا مهمة وموظفين أكتر، ضمن السقف."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import publish
from company.config import Config

assert publish.TASKS_PER_RUN >= 4, publish.TASKS_PER_RUN
assert publish.BATCH_TOKEN_FLOOR > 0
assert Config().max_tasks >= 8, Config().max_tasks
# نتيجة مهمة واحدة بتتقفل لوحدها من غير ما توقف الدفعة
task = {"id": "t-x", "status": "queued", "request": "شغل"}
status = publish.apply_outcome(task, {"status": "done", "id": "run-1",
                                      "deliverable": "x.md"})
assert status == "done" and task["status"] == "done", task
task2 = {"id": "t-y", "status": "queued", "request": "شغل"}
publish.apply_outcome(task2, {"status": "blocked", "id": "run-2",
                              "error": "الكوتة خلصت"})
assert task2["status"] == "pending", task2  # الكوتة مش غلطة المهمة
print("check_batch: ok — دفعة مهام، تقسيم أوسع، وحارس توكن")
