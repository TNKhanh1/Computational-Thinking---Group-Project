"""
Live LLM diagnostics for the Chat Brain (`tools/scripts/llm_diagnose.py`).

Answers two questions with real API calls (keys are read from `environments/.env` / env vars and are
NEVER printed):
  1. Why does Gemini keep falling back to `-lite`?  (`gemini` sub-command)
     For each model it sends the REAL ChatBrain request (system instruction + JSON schema + context)
     with and without `thinking_level=LOW` and prints latency, thought tokens and the error class.
     A full Flash reply > 12s without thinking config confirms the ReadTimeout -> cooldown -> -lite chain.
  2. How well does each provider understand Vietnamese intent & reasoning?  (`bench` sub-command)
     Runs 42 realistic Vietnamese multi-context cases across 12 categories and scores
     JSON validity + correct `action` + key extracted fields + per-category breakdown + latency.

Usage (from repo root, PowerShell):
  uv run --no-project --with-requirements environments/requirements.txt python tools/scripts/llm_diagnose.py gemini
  uv run --no-project --with-requirements environments/requirements.txt python tools/scripts/llm_diagnose.py bench --providers gemini,deepseek
  uv run --no-project --with-requirements environments/requirements.txt python tools/scripts/llm_diagnose.py bench --category update_and_anaphora
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from smartschedule.core.models import CommitmentsProfile, FixedEvent, PersonalHabit, SleepSchedule  # noqa: E402
from smartschedule.nlp import chat_brain, llm_providers  # noqa: E402
from smartschedule.nlp.parser_controller import _load_local_env  # noqa: E402


@dataclass(frozen=True)
class BenchmarkCase:
    category: str
    prompt: str
    expected_action: str
    checks: Dict[str, Any] = field(default_factory=dict)
    last_task_id: Optional[str] = None
    chat_history: Optional[List[Dict[str, Any]]] = None
    pending_draft: Optional[Dict[str, Any]] = None
    current_schedule: Optional[Dict[str, Any]] = None


# 42 Vietnamese multi-context benchmark scenarios spanning 12 categories.
# Reference clock: Monday 2026-11-02 08:00+07:00
CASES: List[BenchmarkCase] = [
    # 1. add_flexible (4)
    BenchmarkCase("add_flexible", "Thêm việc ôn Giải tích 2 tiếng trước thứ 5", "ADD_TASKS", {"task.duration_min": 120, "task.deadline_day": "Thursday", "task.start_time": None}),
    BenchmarkCase("add_flexible", "Viết slide thuyết trình 1h30 trước t6 giúp mình", "ADD_TASKS", {"task.duration_min": 90, "task.deadline_day": "Friday", "task.start_time": None}),
    BenchmarkCase("add_flexible", "Làm đề cương ôn thi cuối kỳ 3 tiếng liền 1 mạch trước thứ 7", "ADD_TASKS", {"task.duration_min": 180, "task.deadline_day": "Saturday", "task.is_splittable": False, "task.cognitive_load": 3}),
    BenchmarkCase("add_flexible", "Thêm 2 việc: đọc tài liệu AI 45p trước thứ 4 và làm quiz Tiếng Anh 30p trước thứ 5", "ADD_TASKS", {"tasks_count_min": 2}),

    # 2. add_window_and_crossday (4)
    BenchmarkCase("add_window_and_crossday", "Học nhóm từ 19h đến 21h tối nay", "ADD_TASKS", {"task.start_time": "19:00", "task.end_time": "21:00", "task.deadline_day": "Monday"}),
    BenchmarkCase("add_window_and_crossday", "Chiều nay lúc 14h làm bài tập CTDL 2 tiếng", "ADD_TASKS", {"task.start_time": "14:00", "task.end_time": "16:00", "task.duration_min": 120}),
    BenchmarkCase("add_window_and_crossday", "Từ chiều mai đến tối thứ 6 làm xong tiểu luận Triết 3 tiếng", "ADD_TASKS", {"task.duration_min": 180, "task.start_after_day": "Tuesday", "task.deadline_day": "Friday", "task.start_time": None}),
    BenchmarkCase("add_window_and_crossday", "Tuần sau xếp giúp mình 2 tiếng ôn mạng máy tính trước thứ 4 tuần tới", "ADD_TASKS", {"task.duration_min": 120, "task.deadline_day": "Next Wednesday"}),

    # 3. relative_dates_slang (4)
    BenchmarkCase("relative_dates_slang", "Mai ôn OOP 1 tiếng buổi chiều", "ADD_TASKS", {"task.duration_min": 60, "task.deadline_day": "Tuesday", "task.preferred_window": "AFTERNOON"}),
    BenchmarkCase("relative_dates_slang", "Ngày kia làm bài lab Hệ điều hành 90p", "ADD_TASKS", {"task.duration_min": 90, "task.deadline_day": "Wednesday"}),
    BenchmarkCase("relative_dates_slang", "Cuối tuần này dọn phòng 1 tiếng", "ADD_TASKS", {"task.duration_min": 60, "task.deadline_day_in": ["Saturday", "Sunday"]}),
    BenchmarkCase("relative_dates_slang", "T2 tuần tới làm bài tập xác suất thống kê 1 tiếng rưỡi", "ADD_TASKS", {"task.duration_min": 90, "task.deadline_day": "Next Monday"}),

    # 4. negation_preferences (5)
    BenchmarkCase("negation_preferences", "Viết báo cáo 1 tiếng rưỡi, không làm buổi sáng, hạn thứ 6", "ADD_TASKS", {"task.duration_min": 90, "task.avoid_windows_contains": "MORNING", "task.deadline_day": "Friday"}),
    BenchmarkCase("negation_preferences", "Ôn từ vựng 45p trước thứ 5, tránh buổi tối nhé", "ADD_TASKS", {"task.duration_min": 45, "task.avoid_windows_contains": "EVENING", "task.deadline_day": "Thursday"}),
    BenchmarkCase("negation_preferences", "Code phần backend 2 tiếng trước thứ 6, né buổi sáng và ưu tiên buổi chiều", "ADD_TASKS", {"task.duration_min": 120, "task.avoid_windows_contains": "MORNING", "task.preferred_window": "AFTERNOON"}),
    BenchmarkCase("negation_preferences", "Không tập gym vào thứ 5", "UPDATE_PROFILE", {"profile.add_habit_avoid_days_contains": "Thursday"}),
    BenchmarkCase("negation_preferences", "Đừng xếp bài tập Toán vào thứ 4", "UPDATE_TASK", {"update.target_task_id": "T_MATH", "update.new_avoid_days_contains": "Wednesday"}),

    # 5. update_and_anaphora (5)
    BenchmarkCase("update_and_anaphora", "Dời hạn bài tập Toán sang thứ 7", "UPDATE_TASK", {"update.target_task_id": "T_MATH", "update.new_deadline_day": "Saturday"}),
    BenchmarkCase(
        "update_and_anaphora",
        "Dời nó sang tối mai giúp mình",
        "UPDATE_TASK",
        {"update.target_task_id": "T_MATH", "update.new_deadline_day": "Tuesday"},
        last_task_id="T_MATH",
        chat_history=[{"role": "user", "text": "Thêm Bài tập Toán 1 tiếng"}, {"role": "assistant", "text": "Đã thêm Bài tập Toán."}],
    ),
    BenchmarkCase(
        "update_and_anaphora",
        "Cái vừa tạo nặng quá, cho phép chia nhỏ ra đi",
        "UPDATE_TASK",
        {"update.target_task_id": "T_LAB", "update.new_cognitive_load": 3, "update.new_is_splittable": True},
        last_task_id="T_LAB",
    ),
    BenchmarkCase("update_and_anaphora", "Bỏ khóa giờ của bài tập Toán để máy tự xếp lại", "UPDATE_TASK", {"update.target_task_id": "T_MATH", "update.clear_time_lock": True}),
    BenchmarkCase("update_and_anaphora", "Đổi thời lượng đọc sách thành 45 phút và nâng ưu tiên lên cao", "UPDATE_TASK", {"update.target_task_id": "T_READ", "update.new_duration_min": 45}),

    # 6. delete_and_complete (4)
    BenchmarkCase("delete_and_complete", "Xóa việc đọc sách đi", "DELETE_ITEM", {"delete.target_type": "TASK", "delete.target_id": "T_READ"}),
    BenchmarkCase("delete_and_complete", "Xóa nó giúp mình nhé", "DELETE_ITEM", {"delete.target_type": "TASK", "delete.target_id": "T_READ"}, last_task_id="T_READ"),
    BenchmarkCase("delete_and_complete", "Mình vừa làm xong bài lab rồi, mất 90 phút", "COMPLETE_TASK", {"complete.target_task_id": "T_LAB", "complete.actual_min": 90}),
    BenchmarkCase("delete_and_complete", "Hủy lịch cố định học tiếng Anh đi", "DELETE_ITEM", {"delete.target_type": "FIXED_EVENT", "delete.target_id": "FE_ENG"}),

    # 7. recurring_vs_habit (7)
    BenchmarkCase("recurring_vs_habit", "Mỗi thứ 2, 4, 6 mình học thêm từ 17h30 đến 19h00", "ADD_FIXED_EVENT", {"fixed.start_time": "17:30", "fixed.end_time": "19:00"}),
    BenchmarkCase("recurring_vs_habit", "Thêm lịch ăn tối cố định hằng ngày từ 18h30 đến 19h15", "ADD_FIXED_EVENT", {"fixed.start_time": "18:30", "fixed.end_time": "19:15", "fixed.category": "MEAL"}),
    BenchmarkCase("recurring_vs_habit", "Đổi giờ ngủ thành 23h đến 6h30 và ưu tiên tập trung buổi sáng", "UPDATE_PROFILE", {"profile.sleep_start": "23:00", "profile.sleep_end": "06:30", "profile.focus_preference": "MORNING"}),
    BenchmarkCase("recurring_vs_habit", "Tôi cần đi học tiếng anh vào 19h40 mỗi tối", "ASK_CLARIFICATION", {"clarification_fe.start_time": "19:40"}),
    BenchmarkCase(
        "recurring_vs_habit",
        "Thời gian là 90 phút",
        "UPDATE_FIXED_EVENT",
        {"fixed_update.new_duration_min": 90},
        chat_history=[
            {"role": "user", "text": "Hãy tạo giúp mình đề thi trong file PDF này"},
            {"role": "assistant", "text": "Bạn cho mình biết rõ hơn: đây là môn/đề gì và hạn hoàn thành nhé?"},
            {"role": "user", "text": "Tôi cần đi học tiếng anh vào 19h40 mỗi tối"},
            {"role": "assistant", "text": "Đã ghi nhận lớp Học tiếng Anh cố định hằng ngày lúc 19:40–20:40."},
        ],
    ),
    BenchmarkCase("recurring_vs_habit", "Đổi lịch học tiếng Anh sang 20h đến 21h30 thứ 2, 4, 6", "UPDATE_FIXED_EVENT", {"fixed_update.new_start_time": "20:00", "fixed_update.new_end_time": "21:30"}),
    BenchmarkCase("recurring_vs_habit", "Kéo dài lịch học tiếng Anh thành 2 tiếng giúp mình", "UPDATE_FIXED_EVENT", {"fixed_update.new_duration_min": 120}),
    BenchmarkCase("recurring_vs_habit", "Mình cần tập gym 3 buổi trong tuần, mỗi buổi khoảng 1h30 phút", "UPDATE_PROFILE", {"profile.add_habit_freq": 3, "profile.add_habit_dur": 90}),
    BenchmarkCase("recurring_vs_habit", "Mỗi tối 19h40 học tiếng Anh khoảng 1h30 phút", "ADD_FIXED_EVENT", {"fixed.start_time": "19:40", "fixed.end_time": "21:10"}),

    # 8. disruption (3)
    BenchmarkCase("disruption", "Chiều nay 15h đến 17h mình bị kẹt việc nhà đột xuất", "REPORT_DISRUPTION", {"disruption.start_time": "15:00", "disruption.end_time": "17:00"}),
    BenchmarkCase("disruption", "Sáng mai đột xuất phải đi khám bệnh", "REPORT_DISRUPTION", {"disruption.day_of_week": "Tuesday", "disruption.start_time": None}),
    BenchmarkCase("disruption", "Phát sinh họp gấp câu lạc bộ từ 19h30 đến 21h tối mai", "REPORT_DISRUPTION", {"disruption.day_of_week": "Tuesday", "disruption.start_time": "19:30", "disruption.end_time": "21:00"}),

    # 9. dependency_dag (3)
    BenchmarkCase("dependency_dag", "Làm bài lab sau khi xong bài tập Toán", "LINK_DEPENDENCY", {"dependency.prerequisite_task_id": "T_MATH", "dependency.dependent_task_id": "T_LAB"}),
    BenchmarkCase("dependency_dag", "Xong đọc sách rồi mới làm bài tập Toán nhé", "LINK_DEPENDENCY", {"dependency.prerequisite_task_id": "T_READ", "dependency.dependent_task_id": "T_MATH"}),
    BenchmarkCase("dependency_dag", "Thêm việc nộp báo cáo 30p trước thứ 6, làm sau khi xong bài lab", "ADD_TASKS", {"task.duration_min": 30, "task.deadline_day": "Friday", "task.depends_on_task_id": "T_LAB"}),

    # 10. compound_multi_action (3)
    BenchmarkCase("compound_multi_action", "Xóa việc đọc sách đi rồi thêm việc ôn Lý 60p trước thứ 6", "DELETE_ITEM", {"delete.target_id": "T_READ", "additional_actions_contains": "ADD_TASKS", "task.duration_min": 60}),
    BenchmarkCase("compound_multi_action", "Mình làm xong bài lab rồi, tiện thể dời deadline bài tập Toán sang thứ 7", "COMPLETE_TASK", {"complete.target_task_id": "T_LAB", "additional_actions_contains": "UPDATE_TASK", "update.new_deadline_day": "Saturday"}),
    BenchmarkCase("compound_multi_action", "Cập nhật mình hay làm việc lố giờ (hay ước lượng thiếu) và thêm việc ôn Anh văn 1 tiếng trước thứ 5", "UPDATE_PROFILE", {"additional_actions_contains": "ADD_TASKS", "task.duration_min": 60}),

    # 11. clarification_and_past (3)
    BenchmarkCase("clarification_and_past", "Thêm việc làm đồ án", "ASK_CLARIFICATION", {"clarification.title_nonempty": True}),
    BenchmarkCase("clarification_and_past", "7h tối nay đi bơi", "ASK_CLARIFICATION", {"clarification.title_nonempty": True}),
    BenchmarkCase("clarification_and_past", "Xếp học Toán từ 6h30 đến 7h30 sáng nay", "ASK_CLARIFICATION", {}),

    # 12. query_and_scope (3)
    BenchmarkCase("query_and_scope", "Hôm nay mình còn rảnh lúc nào?", "QUERY_OR_CHAT", {}),
    BenchmarkCase(
        "query_and_scope",
        "Tại sao bài tập Toán vẫn chưa được xếp lên lịch?",
        "QUERY_OR_CHAT",
        {},
        current_schedule={
            "blocks": [],
            "unplaced_tasks": [{"task_id": "T_MATH", "title": "Bài tập Toán", "duration_min": 60, "reason": "Không đủ khung giờ trống trước hạn."}],
        },
    ),
    BenchmarkCase("query_and_scope", "Điều chỉnh thói quen ước lượng thời gian cho tuần sau giúp mình", "ADAPT_NEXT_WEEK", {}),
]


def _profile() -> CommitmentsProfile:
    return CommitmentsProfile(
        student_id="DIAG",
        planning_week_start="2026-11-02T00:00:00+07:00",
        now="2026-11-02T08:00:00+07:00",
        sleep_schedule=SleepSchedule(daily_start_time="23:30", daily_end_time="06:30", is_hard_lock=True),
        fixed_events=[
            FixedEvent(event_id="MEAL_LUNCH", title="Ăn trưa", day_of_week="ALL", start_time="12:00", end_time="12:45", category="MEAL"),
            FixedEvent(event_id="FE_ENG", title="Học tiếng Anh", day_of_week=["Monday", "Wednesday"], start_time="19:30", end_time="21:00", category="ACADEMIC_CLASS"),
        ],
        personal_habits=[
            PersonalHabit(habit_id="HABIT_GYM", name="Tập gym", preferred_window="AFTERNOON", frequency_per_week=3, duration_min=45),
        ],
        horizon_days=7,
    )


_TASKS = [
    {"task_id": "T_READ", "title": "Đọc sách", "duration_min": 30, "deadline_day": "Friday", "deadline_time": "23:59"},
    {"task_id": "T_LAB", "title": "Bài lab", "duration_min": 60, "deadline_day": "Wednesday", "deadline_time": "23:59"},
    {"task_id": "T_MATH", "title": "Bài tập Toán", "duration_min": 60, "deadline_day": "Thursday", "deadline_time": "23:59"},
]


def _ctx(
    prompt: str,
    *,
    last_task_id: Optional[str] = None,
    chat_history: Optional[List[Dict[str, Any]]] = None,
    pending_draft: Optional[Dict[str, Any]] = None,
    current_schedule: Optional[Dict[str, Any]] = None,
) -> Tuple[str, str]:
    sys_inst = chat_brain.build_chat_brain_system_instruction()
    user_ctx = chat_brain.build_chat_brain_user_context(
        prompt=prompt,
        profile=_profile(),
        tasks_raw=_TASKS,
        current_schedule=current_schedule,
        chat_history=chat_history,
        pending_draft=pending_draft,
        last_task_id=last_task_id,
    )
    return sys_inst, user_ctx


def cmd_gemini(args: argparse.Namespace) -> int:
    key = str(os.getenv("GEMINI_API_KEY") or "").strip()
    if not key or chat_brain.genai is None:
        print("GEMINI_API_KEY chưa có trong environments/.env hoặc chưa cài google-genai.")
        return 2
    print(f"GEMINI_MODEL trong .env: {os.getenv('GEMINI_MODEL') or '(trống)'}")
    if "lite" in str(os.getenv("GEMINI_MODEL") or "").lower():
        print("  -> .env đang ghim một model -lite: đổi lại gemini-3.5-flash nếu muốn ưu tiên Flash.")
    models = chat_brain.discover_available_models(key, force_refresh=True)
    print(f"Model khả dụng (đã xếp hạng): {models[:8]}")
    targets = args.models.split(",") if args.models else [m for m in models if "flash" in m][:2]
    client = chat_brain._build_genai_client(key)
    sys_inst, user_ctx = _ctx(args.prompt)
    base = chat_brain.genai_types.GenerateContentConfig(
        system_instruction=sys_inst,
        response_mime_type="application/json",
        response_schema=chat_brain.ChatBrainPlan,
        temperature=0.1,
        max_output_tokens=2048,
    )
    long_http = chat_brain.genai_types.HttpOptions(timeout=60000, retry_options=chat_brain.genai_types.HttpRetryOptions(attempts=1))
    print(f"\n{'model':28} {'cấu hình':22} {'giây':>6} {'thought tok':>11}  kết quả")
    for m in targets:
        variants = [("mặc định SDK (bản cũ)", base.model_copy(update={"http_options": long_http}))]
        tuned = chat_brain.config_for_model(base, m, prompt=args.prompt)
        if getattr(tuned, "thinking_config", None) is not None:
            lvl = getattr(tuned.thinking_config, "thinking_level", "LOW")
            variants.append((f"thinking={lvl}", tuned.model_copy(update={"http_options": long_http})))
        for label, cfg in variants:
            t0 = time.perf_counter()
            try:
                resp = client.models.generate_content(model=m, contents=user_ctx, config=cfg)
                dt = time.perf_counter() - t0
                plan = chat_brain._parse_brain_plan_response(resp)
                thoughts = getattr(getattr(resp, "usage_metadata", None), "thoughts_token_count", None)
                verdict = f"OK action={plan.action}" if plan else "JSON lỗi"
                if dt > 12:
                    verdict += "  (>12s: bản cũ sẽ ReadTimeout -> cooldown -> chuyển -lite)"
                print(f"{m:28} {label:22} {dt:6.1f} {str(thoughts):>11}  {verdict}")
            except Exception as exc:
                dt = time.perf_counter() - t0
                code, _ = chat_brain._classify_gemini_error(exc)
                daily = " (hết hạn mức NGÀY)" if code == "QUOTA_EXCEEDED" and "perday" in str(exc).lower().replace(" ", "") else ""
                print(f"{m:28} {label:22} {dt:6.1f} {'-':>11}  {code}{daily}")
            time.sleep(args.gap)
    return 0


def _score(plan: Any, expected_action_or_case: Any, checks: Optional[Dict[str, Any]] = None) -> Tuple[bool, bool]:
    if isinstance(expected_action_or_case, BenchmarkCase):
        expected_action = expected_action_or_case.expected_action
        checks_dict = expected_action_or_case.checks
    else:
        expected_action = str(expected_action_or_case)
        checks_dict = dict(checks or {})

    if plan is None:
        return False, False
    action_ok = getattr(plan, "action", None) == expected_action
    fields_ok = True

    if not checks_dict:
        return action_ok, fields_ok

    section_map = {
        "task": plan.tasks_to_add[0] if getattr(plan, "tasks_to_add", None) else None,
        "update": getattr(plan, "task_update", None),
        "delete": getattr(plan, "delete_target", None),
        "complete": getattr(plan, "complete_target", None),
        "fixed": getattr(plan, "fixed_event_to_add", None),
        "fixed_update": getattr(plan, "fixed_event_update", None),
        "disruption": getattr(plan, "disruption", None),
        "profile": getattr(plan, "profile_update", None),
        "dependency": getattr(plan, "dependency_link", None),
        "clarification": getattr(plan, "clarification_draft", None),
        "clarification_fe": getattr(plan, "clarification_fixed_event", None),
    }

    for key, expected_val in checks_dict.items():
        if key == "tasks_count_min":
            if len(getattr(plan, "tasks_to_add", None) or []) < int(expected_val):
                fields_ok = False
            continue
        if key == "additional_actions_contains":
            if expected_val not in (getattr(plan, "additional_actions", None) or []):
                fields_ok = False
            continue
        if key == "additional_actions":
            if list(getattr(plan, "additional_actions", None) or []) != list(expected_val):
                fields_ok = False
            continue
        if key == "thinking_nonempty":
            if bool((getattr(plan, "thinking_summary_vi", "") or "").strip()) != bool(expected_val):
                fields_ok = False
            continue

        if "." in key:
            prefix, field_name = key.split(".", 1)
            target_obj = section_map.get(prefix)
        else:
            field_name = key
            target_obj = section_map["task"]

        if target_obj is None:
            fields_ok = False
            continue

        if field_name == "avoid_windows_contains":
            wins = list(getattr(target_obj, "avoid_windows", None) or [])
            if expected_val not in wins:
                fields_ok = False
        elif field_name.endswith("_contains"):
            attr_name = field_name[: -len("_contains")]
            vals = list(getattr(target_obj, attr_name, None) or [])
            if expected_val not in vals:
                fields_ok = False
        elif field_name == "deadline_day_in":
            if getattr(target_obj, "deadline_day", None) not in list(expected_val):
                fields_ok = False
        elif field_name == "title_nonempty":
            if not str(getattr(target_obj, "title", "") or "").strip():
                fields_ok = False
        else:
            if getattr(target_obj, field_name, None) != expected_val:
                fields_ok = False

    return action_ok, fields_ok


def cmd_bench(args: argparse.Namespace) -> int:
    providers = [p.strip() for p in args.providers.split(",") if p.strip()]
    selected_cases = [c for c in CASES if not args.category or c.category == args.category][: args.limit]
    if not selected_cases:
        print(f"Không có case nào khớp category='{args.category}'.")
        return 1

    for prov in providers:
        rows: List[Tuple[str, float, bool, bool, bool]] = []
        for case in selected_cases:
            sys_inst, user_ctx = _ctx(
                case.prompt,
                last_task_id=case.last_task_id,
                chat_history=case.chat_history,
                pending_draft=case.pending_draft,
                current_schedule=case.current_schedule,
            )
            t0 = time.perf_counter()
            err: Dict[str, Any] = {}
            plan = None
            if prov == "gemini":
                key = str(os.getenv("GEMINI_API_KEY") or "").strip()
                if not key:
                    print("gemini: chưa có GEMINI_API_KEY")
                    break
                res = chat_brain._plan_with_gemini(
                    prompt=case.prompt,
                    profile=_profile(),
                    tasks_raw=_TASKS,
                    current_schedule=case.current_schedule,
                    chat_history=case.chat_history,
                    pending_draft=case.pending_draft,
                    last_task_id=case.last_task_id,
                    error_out=err,
                    workspace_id=f"bench_{time.time()}",
                )
                plan = res[0] if res else None
            else:
                if not llm_providers.is_provider_configured(prov):
                    print(f"{prov}: chưa cấu hình key/model trong environments/.env")
                    break
                res = llm_providers.plan_with_openai_compatible(
                    prov,
                    system_instruction=sys_inst,
                    user_context=user_ctx,
                    prompt=case.prompt,
                    workspace_id=f"bench_{time.time()}",
                    parse_fn=chat_brain._parse_plan_from_text,
                    error_out=err,
                )
                plan = res[0] if res else None
            dt = time.perf_counter() - t0
            a_ok, f_ok = _score(plan, case)
            rows.append((case.category, dt, plan is not None, a_ok, f_ok))
            got = plan.action if plan else err.get("code", "NONE")
            print(
                f"[{prov}] [{case.category:22}] {dt:5.1f}s "
                f"{'✓' if a_ok else '✗'} {'✓' if f_ok else '✗'}  "
                f"{case.expected_action:18} <- {got:18} | {case.prompt}"
            )
            time.sleep(args.gap)
        if rows:
            n = len(rows)
            lat = sorted(r[1] for r in rows)
            print(
                f"\n== {prov}: JSON hợp lệ {sum(r[2] for r in rows)}/{n}, đúng action {sum(r[3] for r in rows)}/{n}, "
                f"đúng trường {sum(r[4] for r in rows)}/{n}, độ trễ trung vị {lat[n // 2]:.1f}s, max {lat[-1]:.1f}s"
            )
            cats = list(dict.fromkeys(r[0] for r in rows))
            for cat in cats:
                sub = [r for r in rows if r[0] == cat]
                print(
                    f"   - {cat:24} action {sum(r[3] for r in sub)}/{len(sub)} | "
                    f"fields {sum(r[4] for r in sub)}/{len(sub)}"
                )
            print()
    return 0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    os.environ.pop("PYTEST_CURRENT_TEST", None)
    _load_local_env()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("gemini", help="đo độ trễ / thinking của từng model Gemini")
    g.add_argument("--models", default="", help="danh sách model, mặc định 2 model flash đầu bảng")
    g.add_argument("--prompt", default=CASES[0].prompt)
    g.add_argument("--gap", type=float, default=7.0, help="giây nghỉ giữa các call (Free Tier 10 RPM)")
    b = sub.add_parser("bench", help="so sánh hiểu ý giữa các nhà cung cấp")
    b.add_argument("--providers", default="gemini,deepseek")
    b.add_argument("--category", default="", help="lọc theo 1 category cụ thể")
    b.add_argument("--limit", type=int, default=len(CASES))
    b.add_argument("--gap", type=float, default=7.0)
    args = ap.parse_args()
    return cmd_gemini(args) if args.cmd == "gemini" else cmd_bench(args)


if __name__ == "__main__":
    raise SystemExit(main())
