"""
Comprehensive Offline Tests for Understanding & Reasoning Improvements
(`tests/logical/test_understanding_improvements.py`).

Tests:
  - Reasoning-first `ChatBrainPlan` field & JSON schema ordering
  - Rich 14-day lookup tags (`[HOM NAY]`, `[NGAY MAI]`, `[NGAY KIA / MOT]`, `[CUOI TUAN NAY]`, Sunday wrap)
  - `last_task_id` prioritization & highlight in `build_chat_brain_user_context` + wiring from `process_chat_turn`
  - Static system instruction preservation (`SCOPE (STRICT)`, `DEF-1..DEF-4`, Vietnamese idiom decoder, 10 few-shots)
  - `assess_prompt_complexity` + adaptive `_resolve_thinking_level` + timeout scaling
  - Soft JSON coercion (`_sanitize_plan_payload_dict` / `_parse_plan_from_text`) for non-schema LLM quirks
  - Vietnamese anaphora resolution (`task_tracer.py`) without `"ăn no"` / `"trả nợ"` false matches
  - `brain_executor` prompt fallback resolution & title-based `depends_on_task_id` resolution
  - `scope_guard` expanded scheduling cues vs off-topic refusals
  - `tools/scripts/llm_diagnose.py` 40+ case benchmark definitions & multi-action `_score`
"""

from __future__ import annotations

import functools
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List

import pytest

from smartschedule.api.chat.brain_executor import (
    _prompt_has_duration_or_time_range,
    _prompt_has_explicit_clock_token,
    execute_brain_plan,
)
from smartschedule.api.chat.handlers import (
    _build_past_time_clarification,
    _finalize_solve_and_package,
    process_chat_turn,
)
from smartschedule.api.chat.scope_guard import is_out_of_scope_request
from smartschedule.core.models import CommitmentsProfile, FixedEvent, SleepSchedule
from smartschedule.core.task_tracer import resolve_target_task_from_prompt
from smartschedule.nlp import chat_brain
from smartschedule.nlp.chat_brain import (
    BrainCompleteSpec,
    BrainDeleteSpec,
    BrainFixedEventSpec,
    BrainFixedEventUpdateSpec,
    BrainProfileSpec,
    BrainTaskSpec,
    BrainTaskUpdateSpec,
    ChatBrainPlan,
    assess_prompt_complexity,
    build_chat_brain_system_instruction,
    build_chat_brain_user_context,
    build_model_request_overrides,
)
from smartschedule.nlp.llm_providers import _json_contract_instruction
from smartschedule.nlp.llm_rate_guard import get_rate_guard

_ISOLATED_ENV = (
    "GEMINI_API_KEY",
    "GEMINI_MODEL",
    "LLM_PROVIDER",
    "DEEPSEEK_API_KEY",
    "DEEPSEEK_MODEL",
    "DEEPSEEK_BASE_URL",
    "LLM_FALLBACK_API_KEY",
    "LLM_FALLBACK_BASE_URL",
    "LLM_FALLBACK_MODEL",
    "LLM_PROVIDER_ORDER",
    "GEMINI_THINKING_LEVEL",
    "GEMINI_TIMEOUT_SEC",
)


@pytest.fixture(autouse=True)
def _isolate_offline(monkeypatch: pytest.MonkeyPatch):
    for name in _ISOLATED_ENV:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(chat_brain, "_load_local_env", lambda: None)
    get_rate_guard().reset_all()
    chat_brain._BRAIN_CLIENT_CACHE.clear()
    chat_brain._UNAVAILABLE_BRAIN_MODELS.clear()
    chat_brain._NO_THINKING_CONFIG_MODELS.clear()
    yield
    get_rate_guard().reset_all()
    chat_brain._BRAIN_CLIENT_CACHE.clear()
    chat_brain._UNAVAILABLE_BRAIN_MODELS.clear()
    chat_brain._NO_THINKING_CONFIG_MODELS.clear()


def _profile(now: str = "2026-11-02T08:00:00+07:00") -> CommitmentsProfile:
    return CommitmentsProfile(
        student_id="UNDERSTANDING_TEST",
        planning_week_start="2026-11-02T00:00:00+07:00",
        now=now,
        sleep_schedule=SleepSchedule(daily_start_time="23:30", daily_end_time="06:30", is_hard_lock=True),
        fixed_events=[
            FixedEvent(event_id="MEAL_LUNCH", title="Ăn trưa", day_of_week="ALL", start_time="12:00", end_time="12:45", category="MEAL"),
        ],
        horizon_days=7,
    )


def _exec(plan: ChatBrainPlan, *, prompt: str, tasks_raw: List[Dict[str, Any]], last_task_id: str | None = None):
    prof = _profile()
    t0 = time.perf_counter()
    finalize = functools.partial(
        _finalize_solve_and_package,
        algorithm="SCORED_GREEDY",
        workspace_id="understanding_ws",
        auto_save=False,
        t0=t0,
    )
    return execute_brain_plan(
        plan=plan,
        meta={"model_used": "gemini-3.5-flash", "parse_ms": 25.0},
        profile=prof,
        tasks_raw=list(tasks_raw),
        pinned_raw=[],
        completed_blocks={},
        algorithm="SCORED_GREEDY",
        workspace_id="understanding_ws",
        auto_save=False,
        now_day="Monday",
        t0=t0,
        last_task_id=last_task_id,
        finalize_fn=finalize,
        past_time_checker=_build_past_time_clarification,
        disruption_handler=None,
        payload={"prompt": prompt, "record_completion": False},
    )


def test_reasoning_first_schema_ordering_and_provider_contract():
    field_names = list(ChatBrainPlan.model_fields.keys())
    assert field_names[0] == "thinking_summary_vi"
    assert field_names[1] == "action"

    schema_props = list(ChatBrainPlan.model_json_schema()["properties"].keys())
    assert schema_props[0] == "thinking_summary_vi"
    assert schema_props[1] == "action"

    contract = _json_contract_instruction()
    assert "thinking_summary_vi" in contract and "FIRST" in contract


def test_14day_lookup_markers_and_sunday_wrap():
    mon_rows = "\n".join(chat_brain._build_14day_lookup(_profile("2026-11-02T08:00:00+07:00"), "Monday"))
    assert "Monday (Thứ Hai)" in mon_rows and "[HOM NAY]" in mon_rows
    assert "Tuesday (Thứ Ba)" in mon_rows and "[NGAY MAI]" in mon_rows
    assert "Wednesday (Thứ Tư)" in mon_rows and "[NGAY KIA / MOT]" in mon_rows
    assert "Saturday (Thứ Bảy)" in mon_rows and "[CUOI TUAN NAY]" in mon_rows
    assert "Sunday (Chủ Nhật)" in mon_rows and "[CUOI TUAN NAY]" in mon_rows

    sun_rows = chat_brain._build_14day_lookup(_profile("2026-11-08T10:00:00+07:00"), "Sunday")
    sun_map = "\n".join(sun_rows)
    assert "Sunday (Chủ Nhật) = 2026-11-08 [HOM NAY] [CUOI TUAN NAY]" in sun_map
    assert "Next Monday (Thứ Hai tuần sau) = 2026-11-09 [NGAY MAI]" in sun_map
    assert "Next Tuesday (Thứ Ba tuần sau) = 2026-11-10 [NGAY KIA / MOT]" in sun_map


def test_context_builder_prioritizes_and_highlights_last_task_id():
    many_tasks = [
        {"task_id": f"T_{i}", "title": f"Công việc số {i}", "duration_min": 30, "deadline_day": "Monday"}
        for i in range(40)
    ]
    many_tasks.append(
        {"task_id": "T_TAIL", "title": "Ôn tập Triết học", "duration_min": 90, "deadline_day": "Next Sunday"}
    )
    ctx = build_chat_brain_user_context(
        prompt="Dời nó sang tối mai",
        profile=_profile(),
        tasks_raw=many_tasks,
        last_task_id="T_TAIL",
    )
    assert "T_TAIL" in ctx
    assert "Ôn tập Triết học" in ctx
    assert 'Last interacted task (pronouns "nó"/"cái đó"/"việc vừa tạo")' in ctx


def test_system_instruction_contains_scope_rules_idioms_and_fewshots():
    sys_inst = build_chat_brain_system_instruction()
    assert "SCOPE (STRICT)" in sys_inst
    assert "Never output LaTeX" in sys_inst
    assert "DEF-1" in sys_inst and "DEF-4" in sys_inst
    assert "REASONING FIRST" in sys_inst
    assert "VIETNAMESE UNDERSTANDING & IDIOM DECODER" in sys_inst
    assert "FEW-SHOT EXAMPLES" in sys_inst
    for i in range(1, 11):
        assert f"Ex{i}" in sys_inst


def test_adaptive_thinking_level_and_timeout_scaling(monkeypatch):
    # Backward-compatible 1-arg call stays LOW / 20s
    base_full = build_model_request_overrides("gemini-3.5-flash")
    assert str(base_full["thinking_config"].thinking_level).upper().endswith("LOW")
    assert base_full["http_options"].timeout == 20000

    # Simple prompt -> LOW / 20s
    assert assess_prompt_complexity("Thêm việc đọc sách 30 phút trước thứ 5") == "SIMPLE"
    simple_ov = build_model_request_overrides("gemini-3.5-flash", prompt="Thêm việc đọc sách 30 phút trước thứ 5")
    assert str(simple_ov["thinking_config"].thinking_level).upper().endswith("LOW")
    assert simple_ov["http_options"].timeout == 20000

    # Complex compound / dependency / negation+anaphora -> MEDIUM / 25s
    compound = "Xóa việc đọc sách đi rồi thêm việc ôn thi 2 tiếng trước thứ 6"
    dep = "Làm bài tập Toán sau khi xong đọc tài liệu"
    neg_ana = "Dời nó sang tối mai nhưng tránh buổi sáng và không xếp buổi tối nhé"
    assert assess_prompt_complexity(compound) == "COMPLEX"
    assert assess_prompt_complexity(dep) == "COMPLEX"
    assert assess_prompt_complexity(neg_ana) == "COMPLEX"

    complex_ov = build_model_request_overrides("gemini-3.5-flash", prompt=compound)
    assert str(complex_ov["thinking_config"].thinking_level).upper().endswith("MEDIUM")
    assert complex_ov["http_options"].timeout == 25000

    # Lite never receives thinking_config
    lite_ov = build_model_request_overrides("gemini-3.5-flash-lite", prompt=compound)
    assert "thinking_config" not in lite_ov
    assert lite_ov["http_options"].timeout == 12000

    # Explicit env override wins
    monkeypatch.setenv("GEMINI_THINKING_LEVEL", "HIGH")
    hi_ov = build_model_request_overrides("gemini-3.5-flash", prompt="Chào bạn")
    assert str(hi_ov["thinking_config"].thinking_level).upper().endswith("HIGH")
    assert hi_ov["http_options"].timeout == 25000


@pytest.mark.parametrize(
    "raw_payload,check_fn",
    [
        (
            {
                "action": "add_task",
                "reply_vi": "Đã thêm.",
                "tasks_to_add": {
                    "title": "Viết báo cáo",
                    "duration_min": "1 tiếng rưỡi",
                    "deadline_day": "T6",
                    "deadline_time": "24:00",
                    "priority": "high",
                    "cognitive_load": "nặng",
                    "is_splittable": "false",
                    "preferred_window": "sáng",
                    "avoid_windows": "tối, chiều",
                    "category": "homework",
                },
            },
            lambda p: (
                p.action == "ADD_TASKS"
                and len(p.tasks_to_add) == 1
                and p.tasks_to_add[0].duration_min == 90
                and p.tasks_to_add[0].deadline_day == "Friday"
                and p.tasks_to_add[0].deadline_time == "23:59"
                and p.tasks_to_add[0].priority == 4
                and p.tasks_to_add[0].cognitive_load == 3
                and p.tasks_to_add[0].is_splittable is False
                and p.tasks_to_add[0].preferred_window == "MORNING"
                and p.tasks_to_add[0].avoid_windows == ["EVENING", "AFTERNOON"]
                and p.tasks_to_add[0].category == "ASSIGNMENT"
            ),
        ),
        (
            {
                "action": "ADD_RECURRING",
                "reply_vi": "Đã thêm lịch.",
                "fixed_event_to_add": {
                    "title": "Tiếng Anh",
                    "day_of_week": "T2, Thứ 4, CN",
                    "start_time": "19h",
                    "end_time": "20h30",
                    "category": "class",
                },
            },
            lambda p: (
                p.action == "ADD_FIXED_EVENT"
                and p.fixed_event_to_add.day_of_week == ["Monday", "Wednesday", "Sunday"]
                and p.fixed_event_to_add.start_time == "19:00"
                and p.fixed_event_to_add.end_time == "20:30"
                and p.fixed_event_to_add.category == "ACADEMIC_CLASS"
            ),
        ),
        (
            {
                "action": "modify_task",
                "reply_vi": "Đã cập nhật.",
                "task_update": {
                    "target_title_hint": "Toán",
                    "new_duration_min": "nửa tiếng",
                    "new_deadline_day": "T5 tuần sau",
                    "new_start_time": "9h5",
                    "new_end_time": "10g",
                    "clear_time_lock": "true",
                    "new_avoid_windows": ["buổi tối"],
                },
            },
            lambda p: (
                p.action == "UPDATE_TASK"
                and p.task_update.new_duration_min == 30
                and p.task_update.new_deadline_day == "Next Thursday"
                and p.task_update.new_start_time == "09:05"
                and p.task_update.new_end_time == "10:00"
                and p.task_update.clear_time_lock is True
                and p.task_update.new_avoid_windows == ["EVENING"]
            ),
        ),
        (
            {
                "action": "DELETE_TASK",
                "reply_vi": "Đã xóa và thêm mới.",
                "additional_actions": ["add_task", "DELETE_ITEM", "BOGUS_ACT"],
                "delete_target": {"target_type": "event", "target_title_hint": "Gym"},
                "tasks_to_add": [{"title": "Ôn Lý", "duration_min": "2 tiếng", "deadline_day": "thứ 7"}],
                "quick_chips": [{"label": "OK", "prompt": "OK"}, {"label": "", "prompt": "bad"}, "not_a_dict"],
            },
            lambda p: (
                p.action == "DELETE_ITEM"
                and p.additional_actions == ["ADD_TASKS"]
                and p.delete_target.target_type == "FIXED_EVENT"
                and p.tasks_to_add[0].duration_min == 120
                and p.tasks_to_add[0].deadline_day == "Saturday"
                and len(p.quick_chips) == 1
            ),
        ),
        (
            {
                "action": "done",
                "reply_vi": "Tuyệt vời!",
                "complete_target": {"target_title_hint": "Bài lab", "actual_min": "1h30"},
            },
            lambda p: p.action == "COMPLETE_TASK" and p.complete_target.actual_min == 90,
        ),
        (
            {
                "action": "profile_update",
                "reply_vi": "Đã cập nhật hồ sơ.",
                "profile_update": {
                    "sleep_start": "23h",
                    "sleep_end": "6h30",
                    "focus_preference": "buổi sáng",
                    "add_habit_name": "Chạy bộ",
                    "add_habit_window": "chiều",
                    "add_habit_freq": "3 lần",
                    "add_habit_dur": "45 phút",
                },
            },
            lambda p: (
                p.action == "UPDATE_PROFILE"
                and p.profile_update.sleep_start == "23:00"
                and p.profile_update.sleep_end == "06:30"
                and p.profile_update.focus_preference == "MORNING"
                and p.profile_update.add_habit_window == "AFTERNOON"
                and p.profile_update.add_habit_freq == 3
                and p.profile_update.add_habit_dur == 45
            ),
        ),
    ],
)
def test_soft_json_coercion_parses_non_schema_quirks(raw_payload, check_fn):
    plan = chat_brain._parse_plan_from_text(json.dumps(raw_payload, ensure_ascii=False))
    assert plan is not None
    assert check_fn(plan)


def test_task_tracer_vietnamese_anaphora_and_no_false_positive():
    tasks = [{"task_id": "T_MATH", "title": "Bài tập Toán", "category": "ASSIGNMENT"}]
    for phrase in (
        "Dời nó sang tối mai",
        "Xóa cái vừa tạo đi",
        "Làm xong việc vừa thêm rồi",
        "Cập nhật cái đó giúp mình",
        "Sửa bài vừa rồi sang thứ 6",
    ):
        res = resolve_target_task_from_prompt(phrase, tasks, last_task_id="T_MATH")
        assert res["matched"] is True and res["task_id"] == "T_MATH", phrase

    for false_phrase in ("Hôm nay ăn no rồi", "Nhắc trả nợ cuối tuần", "Chơi cờ vây"):
        res = resolve_target_task_from_prompt(false_phrase, tasks, last_task_id="T_MATH")
        assert res["matched"] is False, false_phrase


def test_handlers_forwards_last_task_id_and_executor_fallbacks(monkeypatch):
    captured: Dict[str, Any] = {}

    def fake_planner(**kwargs):
        captured.update(kwargs)
        return (
            ChatBrainPlan(
                thinking_summary_vi="Cập nhật bài tập Toán qua ngữ cảnh gần nhất.",
                action="UPDATE_TASK",
                reply_vi="Đã cập nhật **Bài tập Toán**.",
                task_update=BrainTaskUpdateSpec(new_deadline_day="Friday"),
            ),
            {"model_used": "gemini-3.5-flash", "parse_ms": 15.0, "provider": "gemini"},
        )

    monkeypatch.setattr("smartschedule.api.chat.handlers.plan_chat_turn_with_llm", fake_planner)
    monkeypatch.setattr("smartschedule.api.chat.handlers.get_chat_brain_status", lambda **kw: {"llm_active": True})

    tasks = [{"task_id": "T_MATH", "title": "Bài tập Toán", "duration_min": 60, "deadline_day": "Thursday", "deadline_time": "23:59"}]
    res = process_chat_turn(
        {
            "prompt": "Dời nó sang thứ 6",
            "commitments": _profile().model_dump(mode="json"),
            "tasks": tasks,
            "last_task_id": "T_MATH",
            "auto_save": False,
        }
    )
    assert captured["last_task_id"] == "T_MATH"
    assert res["status"] == "APPLIED"
    assert res["updated_tasks"][0]["deadline_day"] == "Friday"

    # Executor fallbacks for DELETE_ITEM, COMPLETE_TASK, and title-based depends_on_task_id
    res_del = _exec(
        ChatBrainPlan(
            action="DELETE_ITEM",
            reply_vi="Đã xóa.",
            delete_target=BrainDeleteSpec(target_type="TASK"),
        ),
        prompt="Xóa nó đi",
        tasks_raw=tasks,
        last_task_id="T_MATH",
    )
    assert res_del["status"] == "APPLIED" and res_del["updated_tasks"] == []

    res_comp = _exec(
        ChatBrainPlan(
            action="COMPLETE_TASK",
            reply_vi="Xong!",
            complete_target=BrainCompleteSpec(actual_min=50),
        ),
        prompt="Làm xong việc vừa tạo rồi",
        tasks_raw=tasks,
        last_task_id="T_MATH",
    )
    assert res_comp["status"] == "APPLIED" and res_comp["updated_tasks"] == []

    res_dep = _exec(
        ChatBrainPlan(
            action="ADD_TASKS",
            reply_vi="Đã thêm **Ôn Lý**.",
            tasks_to_add=[
                BrainTaskSpec(
                    title="Ôn Lý",
                    duration_min=60,
                    deadline_day="Friday",
                    depends_on_task_id="Bài tập Toán",
                )
            ],
        ),
        prompt="Thêm Ôn Lý 1 tiếng trước thứ 6 sau khi xong Bài tập Toán",
        tasks_raw=tasks,
    )
    assert res_dep["status"] == "APPLIED"
    added = next(t for t in res_dep["updated_tasks"] if t["title"] == "Ôn Lý")
    assert added["depends_on"] == ["T_MATH"]


def test_scope_guard_accepts_new_scheduling_cues_and_blocks_offtopic():
    for in_scope in (
        "Tối mai đi bơi",
        "Chia nhỏ báo cáo giúp mình",
        "Bỏ khóa giờ bài thuyết trình",
        "Chiều mai chạy bộ 30 phút",
        "Phát sinh việc đột xuất tối nay",
    ):
        assert not is_out_of_scope_request(in_scope), in_scope

    for off_topic in (
        "giải x^2-4=0",
        "viết code python sắp xếp mảng",
        "thời tiết Sài Gòn thế nào",
        "dịch câu này sang tiếng Anh",
    ):
        assert is_out_of_scope_request(off_topic), off_topic


def test_benchmark_suite_has_40_plus_cases_and_scorer_covers_all_actions():
    root = Path(__file__).resolve().parents[2]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from tools.scripts import llm_diagnose

    assert len(llm_diagnose.CASES) >= 40
    cats = {c.category for c in llm_diagnose.CASES}
    assert len(cats) >= 10

    # Verify _score handles ADD_TASKS, UPDATE_TASK, COMPLETE_TASK, DELETE_ITEM, COMPOUND
    add_case = next(c for c in llm_diagnose.CASES if c.expected_action == "ADD_TASKS" and "task.avoid_windows_contains" in c.checks)
    ok_add_plan = ChatBrainPlan(
        thinking_summary_vi="ok",
        action="ADD_TASKS",
        reply_vi="Đã thêm.",
        tasks_to_add=[BrainTaskSpec(title="Viết báo cáo", duration_min=90, deadline_day="Friday", avoid_windows=["MORNING"])],
    )
    assert llm_diagnose._score(ok_add_plan, add_case) == (True, True)

    upd_case = next(c for c in llm_diagnose.CASES if c.expected_action == "UPDATE_TASK" and "update.clear_time_lock" in c.checks)
    ok_upd_plan = ChatBrainPlan(
        thinking_summary_vi="ok",
        action="UPDATE_TASK",
        reply_vi="Đã mở khóa.",
        task_update=BrainTaskUpdateSpec(target_task_id="T_MATH", clear_time_lock=True),
    )
    assert llm_diagnose._score(ok_upd_plan, upd_case) == (True, True)

    comp_case = next(c for c in llm_diagnose.CASES if c.expected_action == "DELETE_ITEM" and "additional_actions_contains" in c.checks)
    ok_comp_plan = ChatBrainPlan(
        thinking_summary_vi="ok",
        action="DELETE_ITEM",
        additional_actions=["ADD_TASKS"],
        reply_vi="Xong.",
        delete_target=BrainDeleteSpec(target_type="TASK", target_id="T_READ"),
        tasks_to_add=[BrainTaskSpec(title="Ôn Lý", duration_min=60, deadline_day="Friday")],
    )
    assert llm_diagnose._score(ok_comp_plan, comp_case) == (True, True)

    fe_upd_case = next(c for c in llm_diagnose.CASES if c.expected_action == "UPDATE_FIXED_EVENT" and "fixed_update.new_duration_min" in c.checks)
    ok_fe_upd = ChatBrainPlan(
        thinking_summary_vi="ok",
        action="UPDATE_FIXED_EVENT",
        reply_vi="Đã cập nhật.",
        fixed_event_update=BrainFixedEventUpdateSpec(target_event_id="FE_ENG", new_duration_min=90),
    )
    assert llm_diagnose._score(ok_fe_upd, fe_upd_case) == (True, True)


def test_two_turn_fixed_event_start_only_intercept_and_fast_path_completion(monkeypatch):
    """Turn 1: LLM guesses 60m for '19h40 mỗi tối' -> DEF-1 intercepts; Turn 2: 'Thời gian là 90 phút' -> 19:40-21:10 (0 API calls)."""
    monkeypatch.setattr(
        "smartschedule.api.chat.handlers.plan_chat_turn_with_llm",
        lambda **kw: (
            ChatBrainPlan(
                thinking_summary_vi="Thêm lịch lặp Học tiếng Anh 19:40-20:40.",
                action="ADD_FIXED_EVENT",
                reply_vi="Đã thêm Học tiếng Anh.",
                fixed_event_to_add=BrainFixedEventSpec(
                    title="Học tiếng Anh",
                    day_of_week=["ALL"],
                    start_time="19:40",
                    end_time="20:40",
                    category="ACADEMIC_CLASS",
                ),
            ),
            {"model_used": "deepseek-chat", "parse_ms": 20.0, "provider": "deepseek"},
        ),
    )
    monkeypatch.setattr("smartschedule.api.chat.handlers.get_chat_brain_status", lambda **kw: {"llm_active": True})

    t1 = process_chat_turn(
        {
            "prompt": "Tôi cần đi học tiếng anh vào 19h40 mỗi tối",
            "commitments": _profile().model_dump(mode="json"),
            "tasks": [],
            "auto_save": False,
        }
    )
    assert t1["status"] == "NEEDS_CLARIFICATION"
    assert t1["pending_draft"]["target_kind"] == "FIXED_EVENT"
    assert t1["pending_draft"]["partial_fixed_event"]["start_time"] == "19:40"
    assert t1["updated_commitments"]["fixed_events"][-1]["title"] != "Học tiếng Anh"

    # Turn 2 must succeed deterministically with 0 LLM calls even if LLM would fail
    monkeypatch.setattr(
        "smartschedule.api.chat.handlers.plan_chat_turn_with_llm",
        lambda **kw: (_ for _ in ()).throw(AssertionError("LLM must not be called on fast-path follow-up")),
    )
    t2 = process_chat_turn(
        {
            "prompt": "Thời gian là 90 phút",
            "commitments": t1["updated_commitments"],
            "tasks": [],
            "pending_draft": t1["pending_draft"],
            "auto_save": False,
        }
    )
    assert t2["status"] == "APPLIED"
    added_ev = next(e for e in t2["updated_commitments"]["fixed_events"] if e["title"] == "Học tiếng Anh")
    assert added_ev["start_time"] == "19:40"
    assert added_ev["end_time"] == "21:10"


def test_update_fixed_event_recency_and_def2_sleep_guard():
    prof = _profile().model_copy(
        update={
            "fixed_events": [
                FixedEvent(event_id="MEAL_LUNCH", title="Ăn trưa", day_of_week="ALL", start_time="12:00", end_time="12:45", category="MEAL"),
                FixedEvent(event_id="FE_CHAT_99", title="Học tiếng Anh", day_of_week="ALL", start_time="19:40", end_time="20:40", category="ACADEMIC_CLASS"),
            ]
        }
    )
    t0 = time.perf_counter()
    finalize = functools.partial(
        _finalize_solve_and_package,
        algorithm="SCORED_GREEDY",
        workspace_id="fe_upd_ws",
        auto_save=False,
        t0=t0,
    )
    # Even without target_event_id and with an earlier PDF turn in chat_history, recency resolves FE_CHAT_99
    res = execute_brain_plan(
        plan=ChatBrainPlan(
            thinking_summary_vi="Cập nhật thời lượng lịch vừa thêm thành 90 phút.",
            action="UPDATE_FIXED_EVENT",
            reply_vi="Đã cập nhật **Học tiếng Anh** (19:40–21:10).",
            fixed_event_update=BrainFixedEventUpdateSpec(new_duration_min=90),
        ),
        meta={"model_used": "deepseek-chat", "parse_ms": 15.0, "provider": "deepseek"},
        profile=prof,
        tasks_raw=[],
        pinned_raw=[],
        completed_blocks={},
        algorithm="SCORED_GREEDY",
        workspace_id="fe_upd_ws",
        auto_save=False,
        now_day="Monday",
        t0=t0,
        last_task_id=None,
        finalize_fn=finalize,
        past_time_checker=_build_past_time_clarification,
        disruption_handler=None,
        payload={
            "prompt": "Thời gian là 90 phút",
            "chat_history": [
                {"role": "user", "text": "Đọc file PDF đề thi giúp mình"},
                {"role": "assistant", "text": "Bạn cho mình biết tên môn để xếp lịch làm đề PDF nhé."},
                {"role": "user", "text": "Tôi cần đi học tiếng anh vào 19h40 mỗi tối"},
                {"role": "assistant", "text": "Đã ghi nhận lớp Học tiếng Anh cố định hằng ngày lúc 19:40–20:40."},
            ],
        },
    )
    assert res is not None and res["status"] == "APPLIED"
    eng = next(e for e in res["updated_commitments"]["fixed_events"] if e["event_id"] == "FE_CHAT_99")
    assert eng["start_time"] == "19:40" and eng["end_time"] == "21:10"

    # DEF-2 safety: extending a late event (22:30-23:00) by 90m -> 24:00 / overlaps 23:30 sleep -> blocked
    late_prof = _profile().model_copy(
        update={
            "fixed_events": [
                FixedEvent(event_id="FE_LATE", title="Đọc sách tối", day_of_week="ALL", start_time="22:30", end_time="23:00", category="ACADEMIC_CLASS"),
            ]
        }
    )
    res_late = execute_brain_plan(
        plan=ChatBrainPlan(
            thinking_summary_vi="Kéo dài lên 90 phút.",
            action="UPDATE_FIXED_EVENT",
            reply_vi="Ok",
            fixed_event_update=BrainFixedEventUpdateSpec(target_event_id="FE_LATE", new_duration_min=90),
        ),
        meta={"model_used": "deepseek-chat", "parse_ms": 10.0},
        profile=late_prof,
        tasks_raw=[],
        pinned_raw=[],
        completed_blocks={},
        algorithm="SCORED_GREEDY",
        workspace_id="fe_upd_ws",
        auto_save=False,
        now_day="Monday",
        t0=t0,
        last_task_id=None,
        finalize_fn=finalize,
        past_time_checker=_build_past_time_clarification,
        disruption_handler=None,
        payload={"prompt": "Kéo dài Đọc sách tối thành 90 phút"},
    )
    assert res_late is not None and res_late["status"] == "NEEDS_CLARIFICATION"


def test_user_context_recency_split_and_fixed_event_sanitization():
    prof = _profile().model_copy(
        update={
            "fixed_events": [
                FixedEvent(event_id="MEAL_LUNCH", title="Ăn trưa", day_of_week="ALL", start_time="12:00", end_time="12:45", category="MEAL"),
                FixedEvent(event_id="FE_CHAT_12", title="Học tiếng Anh", day_of_week="ALL", start_time="19:40", end_time="20:40", category="ACADEMIC_CLASS"),
            ]
        }
    )
    ctx = build_chat_brain_user_context(
        prompt="Thời gian là 90 phút",
        profile=prof,
        tasks_raw=[],
        chat_history=[
            {"role": "user", "text": "Tách file PDF đề thi Toán"},
            {"role": "assistant", "text": "Bạn muốn đặt tên gì cho đề PDF?"},
            {"role": "user", "text": "Tôi cần đi học tiếng anh vào 19h40 mỗi tối"},
            {"role": "assistant", "text": "Đã ghi nhận lớp Học tiếng Anh lúc 19:40–20:40."},
        ],
    )
    assert "EARLIER CONVERSATION (BACKGROUND ONLY" in ctx
    assert "IMMEDIATELY PREVIOUS TURN (PRIMARY ANCHOR" in ctx
    assert "Last interacted fixed event" in ctx and "FE_CHAT_12" in ctx

    # Coercion for UPDATE_FIXED_EVENT aliases and messy fields
    parsed = chat_brain._parse_plan_from_text(
        json.dumps(
            {
                "action": "edit_fixed_event",
                "reply_vi": "Đã cập nhật.",
                "fixed_event_update": {
                    "target_title_hint": "Học tiếng Anh",
                    "new_duration_min": "90 phút",
                    "new_day_of_week": "T2, T4, T6",
                    "new_start_time": "19h40",
                    "new_category": "class",
                },
            },
            ensure_ascii=False,
        )
    )
    assert parsed is not None
    assert parsed.action == "UPDATE_FIXED_EVENT"
    assert parsed.fixed_event_update.new_duration_min == 90
    assert parsed.fixed_event_update.new_day_of_week == ["Monday", "Wednesday", "Friday"]
    assert parsed.fixed_event_update.new_start_time == "19:40"
    assert parsed.fixed_event_update.new_category == "ACADEMIC_CLASS"


def test_short_polite_followups_complete_task_and_end_clock_drafts(monkeypatch):
    monkeypatch.setattr(
        "smartschedule.api.chat.handlers.plan_chat_turn_with_llm",
        lambda **kw: (_ for _ in ()).throw(AssertionError("Fast-path should handle polite follow-up without LLM")),
    )
    # 1. Fixed event completed via end-clock follow-up ("đến 21h10 nhé")
    fe_draft = {
        "intent": "LLM_FOLLOWUP",
        "target_kind": "FIXED_EVENT",
        "partial_fixed_event": {
            "title": "Học tiếng Anh",
            "day_of_week": "ALL",
            "start_time": "19:40",
            "category": "ACADEMIC_CLASS",
        },
    }
    res_end = process_chat_turn(
        {
            "prompt": "đến 21h10 nhé",
            "commitments": _profile().model_dump(mode="json"),
            "tasks": [],
            "pending_draft": fe_draft,
            "auto_save": False,
        }
    )
    assert res_end["status"] == "APPLIED"
    eng = next(e for e in res_end["updated_commitments"]["fixed_events"] if e["title"] == "Học tiếng Anh")
    assert eng["start_time"] == "19:40" and eng["end_time"] == "21:10"

    # 2. Task draft completed via polite duration ("tầm 1 tiếng rưỡi nhé")
    task_draft = {
        "intent": "LLM_FOLLOWUP",
        "partial_task": {
            "title": "Đi bơi",
            "deadline_day": "Monday",
            "start_after_day": "Monday",
            "start_after_time": "19:00",
            "category": "HABIT",
        },
    }
    res_task = process_chat_turn(
        {
            "prompt": "tầm 1 tiếng rưỡi nhé",
            "commitments": _profile().model_dump(mode="json"),
            "tasks": [],
            "pending_draft": task_draft,
            "auto_save": False,
        }
    )
    assert res_task["status"] == "APPLIED"
    assert res_task["updated_tasks"][0]["duration_min"] == 90


def test_update_profile_explicit_clock_habit_converts_cleanly_without_type_error():
    t0 = time.perf_counter()
    finalize = functools.partial(
        _finalize_solve_and_package,
        algorithm="SCORED_GREEDY",
        workspace_id="habit_clock_ws",
        auto_save=False,
        t0=t0,
    )
    res = execute_brain_plan(
        plan=ChatBrainPlan(
            thinking_summary_vi="Chuyển thói quen có giờ cụ thể 21h thành lịch cố định 2 tiếng.",
            action="UPDATE_PROFILE",
            reply_vi="Đã thêm lịch cố định **Học bài**.",
            profile_update=BrainProfileSpec(add_habit_name="Học bài", add_habit_dur=120),
        ),
        meta={"model_used": "deepseek-chat", "parse_ms": 12.0},
        profile=_profile(),
        tasks_raw=[],
        pinned_raw=[],
        completed_blocks={},
        algorithm="SCORED_GREEDY",
        workspace_id="habit_clock_ws",
        auto_save=False,
        now_day="Monday",
        t0=t0,
        last_task_id=None,
        finalize_fn=finalize,
        past_time_checker=_build_past_time_clarification,
        disruption_handler=None,
        payload={"prompt": "Học bài mỗi ngày vào 21h, kéo dài 2 tiếng"},
    )
    assert res is not None and res["status"] == "APPLIED"
    ev = next(e for e in res["updated_commitments"]["fixed_events"] if e["title"] == "Học bài")
    assert ev["start_time"] == "21:00" and ev["end_time"] == "23:00"


def test_xh_y_duration_vs_clock_disambiguation_and_weekly_habit():
    # Duration phrases with <X>h<Y> must NOT trigger _prompt_has_explicit_clock_token (01:30 false positive)
    assert _prompt_has_explicit_clock_token("Mình cần tập gym 3 buổi trong tuần, mỗi buổi khoảng 1h30 phút") is False
    assert _prompt_has_explicit_clock_token("mỗi buổi khoảng 1h30") is False
    assert _prompt_has_explicit_clock_token("Học lúc 19h40") is True
    assert _prompt_has_explicit_clock_token("1h30 chiều") is True
    assert _prompt_has_explicit_clock_token("từ 14h đến 15h30") is True

    # Recurring event with both start clock and <X>h<Y> duration passes DEF-1 recurring gate
    assert _prompt_has_duration_or_time_range("Mỗi tối 19h40 học tiếng Anh khoảng 1h30 phút") is True

    # Even if LLM hallucinates 01:30-03:00 for "khoảng 1h30 phút", DEF-1 strips it so it schedules cleanly
    sleep_prof = _profile().model_copy(
        update={"sleep_schedule": SleepSchedule(daily_start_time="00:00", daily_end_time="07:00", is_hard_lock=True)}
    )
    t0 = time.perf_counter()
    finalize = functools.partial(
        _finalize_solve_and_package,
        algorithm="SCORED_GREEDY",
        workspace_id="xh_y_ws",
        auto_save=False,
        t0=t0,
    )
    res_add = execute_brain_plan(
        plan=ChatBrainPlan(
            thinking_summary_vi="Thêm Tập gym 90 phút.",
            action="ADD_TASKS",
            reply_vi="Đã thêm **Tập gym**.",
            tasks_to_add=[
                BrainTaskSpec(
                    title="Tập gym",
                    duration_min=90,
                    deadline_day="Friday",
                    start_time="01:30",
                    end_time="03:00",
                    category="HABIT",
                )
            ],
        ),
        meta={"model_used": "deepseek-chat", "parse_ms": 15.0},
        profile=sleep_prof,
        tasks_raw=[],
        pinned_raw=[],
        completed_blocks={},
        algorithm="SCORED_GREEDY",
        workspace_id="xh_y_ws",
        auto_save=False,
        now_day="Monday",
        t0=t0,
        last_task_id=None,
        finalize_fn=finalize,
        past_time_checker=_build_past_time_clarification,
        disruption_handler=None,
        payload={"prompt": "Mình cần tập gym 3 buổi trong tuần, mỗi buổi khoảng 1h30 phút"},
    )
    assert res_add is not None and res_add["status"] == "APPLIED"
    assert res_add["updated_tasks"][0]["buffer_mode"] != "NONE"

    # Weekly frequency habit (3x/week, 90 min, no fixed clock) succeeds via UPDATE_PROFILE
    res_habit = execute_brain_plan(
        plan=ChatBrainPlan(
            thinking_summary_vi="Thêm thói quen Tập gym 3 buổi/tuần, 90 phút.",
            action="UPDATE_PROFILE",
            reply_vi="Đã thêm thói quen **Tập gym**.",
            profile_update=BrainProfileSpec(add_habit_name="Tập gym", add_habit_freq=3, add_habit_dur=90, add_habit_window="ANYTIME"),
        ),
        meta={"model_used": "deepseek-chat", "parse_ms": 12.0},
        profile=sleep_prof,
        tasks_raw=[],
        pinned_raw=[],
        completed_blocks={},
        algorithm="SCORED_GREEDY",
        workspace_id="xh_y_ws",
        auto_save=False,
        now_day="Monday",
        t0=t0,
        last_task_id=None,
        finalize_fn=finalize,
        past_time_checker=_build_past_time_clarification,
        disruption_handler=None,
        payload={"prompt": "Mình cần tập gym 3 buổi trong tuần, mỗi buổi khoảng 1h30 phút"},
    )
    assert res_habit is not None and res_habit["status"] == "APPLIED"
    added_h = next(h for h in res_habit["updated_commitments"]["personal_habits"] if h["name"] == "Tập gym")
    assert added_h["frequency_per_week"] == 3 and added_h["duration_min"] == 90


def test_enriched_user_context_includes_full_task_metadata_completed_blocks_and_higher_caps():
    many_tasks = [
        {
            "task_id": f"T_{i}",
            "title": f"Nhiệm vụ {i}",
            "category": "LAB" if i == 0 else "ASSIGNMENT",
            "duration_min": 60,
            "deadline_day": "Friday",
            "cognitive_load": 3 if i == 0 else 2,
            "is_splittable": False if i == 0 else True,
            "buffer_mode": "NONE" if i == 0 else "COGNITIVE_LOAD",
        }
        for i in range(45)
    ]
    long_prev = "A" * 600
    ctx = build_chat_brain_user_context(
        prompt="Kiểm tra tiến độ",
        profile=_profile(),
        tasks_raw=many_tasks,
        current_schedule={"blocks": [], "unplaced_tasks": [{"task_id": "T_0", "title": "Nhiệm vụ 0", "duration_min": 60, "reason": "Full"}]},
        chat_history=[{"role": "user", "text": long_prev}, {"role": "assistant", "text": "Ok"}],
        completed_blocks={"BLK_1": True, "BLK_2": True},
    )
    # 45 tasks are all preserved (cap raised to 50)
    assert "T_44" in ctx
    assert '"cognitive_load": 3' in ctx
    assert '"is_splittable": false' in ctx
    assert '"time_locked": true' in ctx
    assert '"status": "UNPLACED"' in ctx
    assert "Completed block IDs (2)" in ctx and "BLK_1" in ctx
    # Immediately previous turn preserves >= 600 chars (not truncated at 400)
    assert long_prev in ctx


def test_avoid_days_habit_user_scenario_and_both_solvers():
    """Exact user bug: 'Không tập gym vào thứ 5' updates existing habit (no duplicate), 0 Thursday blocks."""
    from smartschedule.core.controller import ScheduleController
    from smartschedule.core.models import PersonalHabit, Task

    prof = CommitmentsProfile(
        student_id="GYM_USER",
        planning_week_start="2026-11-02T00:00:00+07:00",
        now="2026-11-02T08:00:00+07:00",
        sleep_schedule=SleepSchedule(daily_start_time="23:30", daily_end_time="06:30", is_hard_lock=True),
        fixed_events=[
            FixedEvent(event_id="CLS_MWF", title="Học trên trường", day_of_week=["Monday", "Wednesday", "Friday"], start_time="07:30", end_time="11:00", category="ACADEMIC_CLASS"),
            FixedEvent(event_id="LAB_TUE", title="Học thực hành", day_of_week=["Tuesday"], start_time="13:30", end_time="16:30", category="ACADEMIC_CLASS"),
        ],
        personal_habits=[
            PersonalHabit(habit_id="HABIT_GYM", name="Tập gym", preferred_window="AFTERNOON", frequency_per_week=3, duration_min=45),
        ],
        horizon_days=7,
    )
    t0 = time.perf_counter()
    finalize = functools.partial(
        _finalize_solve_and_package,
        algorithm="SCORED_GREEDY",
        workspace_id="gym_avoid_ws",
        auto_save=False,
        t0=t0,
    )
    res = execute_brain_plan(
        plan=ChatBrainPlan(
            thinking_summary_vi="Cập nhật thói quen Tập gym tránh Thứ Năm.",
            action="UPDATE_PROFILE",
            reply_vi="Đã cập nhật thói quen **Tập gym** để tránh Thứ Năm.",
            profile_update=BrainProfileSpec(add_habit_name="Tập gym", add_habit_avoid_days=["Thursday"]),
        ),
        meta={"model_used": "deepseek-chat", "parse_ms": 10.0},
        profile=prof,
        tasks_raw=[
            {"task_id": "T_READ", "title": "Đọc slide bài giảng", "duration_min": 60, "deadline_day": "Wednesday", "deadline_time": "17:00"},
        ],
        pinned_raw=[],
        completed_blocks={},
        algorithm="SCORED_GREEDY",
        workspace_id="gym_avoid_ws",
        auto_save=False,
        now_day="Monday",
        t0=t0,
        last_task_id=None,
        finalize_fn=finalize,
        past_time_checker=_build_past_time_clarification,
        disruption_handler=None,
        payload={"prompt": "Không tập gym vào thứ 5"},
    )
    assert res is not None and res["status"] == "APPLIED"
    # Upsert must keep exactly 1 habit & preserve freq=3, dur=45, AFTERNOON
    habits_after = res["updated_commitments"]["personal_habits"]
    assert len(habits_after) == 1
    assert habits_after[0]["name"] == "Tập gym"
    assert habits_after[0]["frequency_per_week"] == 3
    assert habits_after[0]["duration_min"] == 45
    assert habits_after[0]["preferred_window"] == "AFTERNOON"
    assert habits_after[0]["avoid_days"] == ["Thursday"]
    # Zero duplicate gym tasks created
    assert len(res["updated_tasks"]) == 1 and res["updated_tasks"][0]["task_id"] == "T_READ"

    # Both SCORED_GREEDY and EDF must produce exactly 3 gym blocks and ZERO on Thursday
    upd_prof = CommitmentsProfile.model_validate(res["updated_commitments"])
    base_tasks = [Task.model_validate(res["updated_tasks"][0])]
    for algo in ("SCORED_GREEDY", "EDF"):
        out, _ = ScheduleController.solve_schedule(upd_prof, base_tasks, algorithm=algo)
        gym_blocks = [b for b in out.blocks if "gym" in b.title.lower()]
        assert len(gym_blocks) == 3, f"{algo} placed {len(gym_blocks)} gym blocks"
        assert all(b.day != "Thursday" for b in gym_blocks), f"{algo} violated Thursday avoidance: {gym_blocks}"


def test_adversarial_add_tasks_negative_prompt_blocks_duplication():
    """Even if LLM mistakenly emits ADD_TASKS([Tập gym, Tập gym]) for 'Không tập gym vào thứ 5', executor blocks duplicates."""
    from smartschedule.core.models import PersonalHabit

    prof = _profile().model_copy(
        update={
            "personal_habits": [
                PersonalHabit(habit_id="HABIT_GYM", name="Tập gym", preferred_window="AFTERNOON", frequency_per_week=3, duration_min=45),
            ]
        }
    )
    t0 = time.perf_counter()
    finalize = functools.partial(
        _finalize_solve_and_package,
        algorithm="SCORED_GREEDY",
        workspace_id="adv_avoid_ws",
        auto_save=False,
        t0=t0,
    )
    res = execute_brain_plan(
        plan=ChatBrainPlan(
            thinking_summary_vi="Xếp lại Tập gym.",
            action="ADD_TASKS",
            reply_vi="Đã thêm Tập gym.",
            tasks_to_add=[
                BrainTaskSpec(title="Tập gym", duration_min=45, deadline_day="Thursday"),
                BrainTaskSpec(title="Tập gym", duration_min=45, deadline_day="Friday"),
            ],
        ),
        meta={"model_used": "deepseek-chat", "parse_ms": 10.0},
        profile=prof,
        tasks_raw=[],
        pinned_raw=[],
        completed_blocks={},
        algorithm="SCORED_GREEDY",
        workspace_id="adv_avoid_ws",
        auto_save=False,
        now_day="Monday",
        t0=t0,
        last_task_id=None,
        finalize_fn=finalize,
        past_time_checker=_build_past_time_clarification,
        disruption_handler=None,
        payload={"prompt": "Không tập gym vào thứ 5"},
    )
    assert res is not None and res["status"] == "APPLIED"
    assert res["updated_tasks"] == []
    assert len(res["updated_commitments"]["personal_habits"]) == 1
    assert res["updated_commitments"]["personal_habits"][0]["avoid_days"] == ["Thursday"]
    gym_blocks = [b for b in res["schedule"]["blocks"] if "gym" in b["title"].lower()]
    assert len(gym_blocks) == 3
    assert all(b["day"] != "Thursday" for b in gym_blocks)


def test_habit_upsert_idempotent_and_task_avoid_days_enforced_across_solvers():
    """Calling UPDATE_PROFILE twice upserts without duplicating, and Task.avoid_days blocks Thursday in SCORED_GREEDY & EDF."""
    from smartschedule.core.controller import ScheduleController
    from smartschedule.core.models import Task

    prof = _profile()
    t0 = time.perf_counter()
    finalize = functools.partial(
        _finalize_solve_and_package,
        algorithm="SCORED_GREEDY",
        workspace_id="upsert_ws",
        auto_save=False,
        t0=t0,
    )
    r1 = execute_brain_plan(
        plan=ChatBrainPlan(
            thinking_summary_vi="Thêm Tập gym.",
            action="UPDATE_PROFILE",
            reply_vi="OK",
            profile_update=BrainProfileSpec(add_habit_name="Tập gym", add_habit_freq=2, add_habit_dur=60, add_habit_window="EVENING"),
        ),
        meta={"model_used": "deepseek-chat", "parse_ms": 5.0},
        profile=prof,
        tasks_raw=[],
        pinned_raw=[],
        completed_blocks={},
        algorithm="SCORED_GREEDY",
        workspace_id="upsert_ws",
        auto_save=False,
        now_day="Monday",
        t0=t0,
        last_task_id=None,
        finalize_fn=finalize,
        past_time_checker=_build_past_time_clarification,
        disruption_handler=None,
        payload={"prompt": "Tập gym 2 buổi/tuần mỗi buổi 1 tiếng buổi tối"},
    )
    prof2 = CommitmentsProfile.model_validate(r1["updated_commitments"])
    r2 = execute_brain_plan(
        plan=ChatBrainPlan(
            thinking_summary_vi="Tránh thứ 5.",
            action="UPDATE_PROFILE",
            reply_vi="OK",
            profile_update=BrainProfileSpec(add_habit_name="Tập gym", add_habit_avoid_days=["Thursday"]),
        ),
        meta={"model_used": "deepseek-chat", "parse_ms": 5.0},
        profile=prof2,
        tasks_raw=[],
        pinned_raw=[],
        completed_blocks={},
        algorithm="SCORED_GREEDY",
        workspace_id="upsert_ws",
        auto_save=False,
        now_day="Monday",
        t0=t0,
        last_task_id=None,
        finalize_fn=finalize,
        past_time_checker=_build_past_time_clarification,
        disruption_handler=None,
        payload={"prompt": "Không tập gym vào thứ 5"},
    )
    assert len(r2["updated_commitments"]["personal_habits"]) == 1
    h = r2["updated_commitments"]["personal_habits"][0]
    assert h["frequency_per_week"] == 2 and h["duration_min"] == 60 and h["preferred_window"] == "EVENING"
    assert h["avoid_days"] == ["Thursday"]

    # Task.avoid_days persisted via UPDATE_TASK and honored by both solvers even if only Thursday looks attractive
    upd_res = execute_brain_plan(
        plan=ChatBrainPlan(
            thinking_summary_vi="Cập nhật tránh thứ 5 cho T_STUDY.",
            action="UPDATE_TASK",
            reply_vi="OK",
            task_update=BrainTaskUpdateSpec(target_task_id="T_STUDY", new_avoid_days=["Thursday"]),
        ),
        meta={"model_used": "deepseek-chat", "parse_ms": 5.0},
        profile=_profile(),
        tasks_raw=[
            {
                "task_id": "T_STUDY",
                "title": "Làm bài tập Toán",
                "duration_min": 60,
                "start_after": "2026-11-05T00:00:00+07:00",  # Thursday!
                "deadline_day": "Friday",
                "deadline_time": "23:59",
            }
        ],
        pinned_raw=[],
        completed_blocks={},
        algorithm="SCORED_GREEDY",
        workspace_id="upsert_ws",
        auto_save=False,
        now_day="Monday",
        t0=t0,
        last_task_id=None,
        finalize_fn=finalize,
        past_time_checker=_build_past_time_clarification,
        disruption_handler=None,
        payload={"prompt": "Đừng xếp bài tập Toán vào thứ 5"},
    )
    assert upd_res is not None and upd_res["updated_tasks"][0]["avoid_days"] == ["Thursday"]
    t_obj = Task.model_validate(upd_res["updated_tasks"][0])
    for algo in ("SCORED_GREEDY", "EDF"):
        out, _ = ScheduleController.solve_schedule(_profile(), [t_obj], algorithm=algo)
        assert len(out.blocks) == 1
        assert out.blocks[0].day == "Friday"


def test_sanitize_plan_payload_coerces_avoid_days_fields():
    sanitized = chat_brain._sanitize_plan_payload_dict(
        {
            "thinking_summary_vi": "ok",
            "action": "UPDATE_PROFILE",
            "reply_vi": "ok",
            "tasks_to_add": [{"title": "A", "duration_min": 60, "avoid_days": "T5, T6"}],
            "task_update": {"target_task_id": "T1", "new_avoid_days": ["thứ 4"]},
            "profile_update": {"add_habit_name": "Tập gym", "add_habit_avoid_days": ["T5"]},
        }
    )
    assert sanitized["tasks_to_add"][0]["avoid_days"] == ["Thursday", "Friday"]
    assert sanitized["task_update"]["new_avoid_days"] == ["Wednesday"]
    assert sanitized["profile_update"]["add_habit_avoid_days"] == ["Thursday"]
