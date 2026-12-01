"""
Regression & Integration Suite for Context Parsing, Conversational Schedule Edits, and Solver Alignment:
  1. Inclusive relative day span ("trong 3 ngày" on Tuesday -> Tue–Thu, 0 Fri/Sat blocks across all 3 options).
  2. Conversational edits over PENDING proposals AND live schedules (0 duplicate tasks, superseding old bundles).
  3. Mocked LLM DEF-6 Anti-Echo guard converting misrouted ADD_TASKS edits into MODIFY_SCHEDULE.
  4. Low-context duration-only clarification preserving horizon & constraints + 0-API per-day quota resume.
  5. Solver contract alignment: avoid_windows across all 6 algorithms & post-buffer >180m L2-streak prevention.
"""

from __future__ import annotations

import pytest

from smartschedule.api.chat import handlers as chat_handlers
from smartschedule.api.chat.brain_executor import execute_brain_plan
from smartschedule.api.chat.handlers import process_chat_turn
from smartschedule.api.chat.schedule_options import intercept_chat_turn_for_options
from smartschedule.core.controller import ScheduleController
from smartschedule.core.models import (
    CommitmentsProfile,
    SleepSchedule,
    Task,
)
from smartschedule.nlp.chat_brain import BrainTaskSpec, ChatBrainPlan
from smartschedule.nlp.temporal_normalizer import (
    extract_daily_quota_and_sessions,
    extract_relative_day_span,
    has_explicit_duration_signal,
)


def _tuesday_profile(*, now_iso: str = "2026-12-01T08:00:00+07:00", horizon_days: int = 7) -> dict:
    return {
        "planning_week_start": "2026-11-30T00:00:00+07:00",
        "now": now_iso,
        "horizon_days": horizon_days,
        "sleep_schedule": {"daily_start_time": "23:00", "daily_end_time": "06:30"},
        "fixed_events": [],
        "personal_habits": [],
    }


def _block_day(blk: dict) -> str:
    return str(blk.get("day") or blk.get("day_of_week") or "").strip()


def _block_start_min(blk: dict) -> int:
    s = str(blk.get("start_time") or "00:00")
    hh, mm = s.split("T")[-1][:5].split(":")
    return int(hh) * 60 + int(mm)


def _offline_llm(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(chat_handlers, "plan_chat_turn_with_llm", lambda *a, **kw: None)
    monkeypatch.setattr(chat_handlers, "parse_context_with_online_model", lambda *a, **kw: None)
    monkeypatch.setattr(
        chat_handlers,
        "get_chat_brain_status",
        lambda *a, **kw: {"llm_active": False, "provider": "offline"},
    )


def test_temporal_normalizer_inclusive_spans_and_late_night_shift():
    # Tuesday 08:00 + "trong 3 ngày" -> Tue, Wed, Thu (inclusive span_days == 3)
    prof_morning = CommitmentsProfile.model_validate(_tuesday_profile(now_iso="2026-12-01T08:00:00+07:00"))
    span = extract_relative_day_span("Ôn thi Giải tích 3 tiếng trong 3 ngày", "Tuesday", profile=prof_morning)
    assert span is not None
    assert span["start_after_day"] == "Tuesday"
    assert span["deadline_day"] == "Thursday"
    assert span["max_days_span"] == 3
    assert span["span_days"] == 3
    assert span["shifted_late_night"] is False

    # English & Vietnamese variants
    span_vi2 = extract_relative_day_span("Làm lab trong 3 ngày tới", "Tuesday", profile=prof_morning)
    assert span_vi2 is not None and span_vi2["deadline_day"] == "Thursday" and span_vi2["max_days_span"] == 3

    span_en = extract_relative_day_span("Prepare report for the next 3 days", "Tuesday", profile=prof_morning)
    assert span_en is not None and span_en["deadline_day"] == "Thursday" and span_en["max_days_span"] == 3

    # Late-night guard (<30m before sleep 23:00 or 24:00 -> shifts start_after_day to Wednesday .. Friday)
    prof_late = CommitmentsProfile.model_validate(_tuesday_profile(now_iso="2026-12-01T23:50:00+07:00"))
    span_late = extract_relative_day_span("Ôn thi Giải tích 3 tiếng trong 3 ngày", "Tuesday", profile=prof_late)
    assert span_late is not None
    assert span_late["shifted_late_night"] is True
    assert span_late["start_after_day"] == "Wednesday"
    assert span_late["deadline_day"] == "Friday"

    # Daily quota extraction
    q = extract_daily_quota_and_sessions("mỗi ngày 1 tiếng trong 3 ngày", span_days=3)
    assert q["per_day_duration_min"] == 60
    assert q["total_duration_min"] == 180
    assert q["target_chunk_count"] == 3


def test_trong_3_ngay_inclusive_across_all_proposal_options(monkeypatch: pytest.MonkeyPatch):
    _offline_llm(monkeypatch)
    res = intercept_chat_turn_for_options(
        {
            "prompt": "Ôn thi Giải tích 3 tiếng trong 3 ngày",
            "commitments": _tuesday_profile(),
            "tasks": [],
            "pinned_blocks": [],
            "completed_blocks": {},
            "propose_options": True,
            "smart_triage": False,
            "auto_save": False,
        },
        run_inner_turn=process_chat_turn,
    )
    assert res["status"] == "PROPOSED_OPTIONS"
    bundle = res["proposal_bundle"]
    cand_tasks = bundle["candidate_tasks"]
    assert len(cand_tasks) == 1
    task = cand_tasks[0]
    assert task["deadline_day"] == "Thursday"
    assert task["max_days_span"] == 3
    assert "Tuesday" in str(task.get("start_after") or "") or str(task.get("start_after") or "").startswith("2026-12-01")

    allowed_days = {"Tuesday", "Wednesday", "Thursday"}
    for opt in bundle["options"]:
        task_blocks = [b for b in opt["schedule"]["blocks"] if b.get("task_id") == task["task_id"]]
        assert len(task_blocks) >= 1
        assert all(_block_day(b) in allowed_days for b in task_blocks), f"Unexpected spill day in option {opt['option_id']}: {task_blocks}"


def test_daily_quota_3_days_splits_into_Tue_Wed_Thu(monkeypatch: pytest.MonkeyPatch):
    _offline_llm(monkeypatch)
    res = process_chat_turn(
        {
            "prompt": "Học tiếng Anh mỗi ngày 1 tiếng trong 3 ngày",
            "commitments": _tuesday_profile(),
            "tasks": [],
            "pinned_blocks": [],
            "completed_blocks": {},
            "auto_save": False,
        }
    )
    assert res["status"] == "APPLIED"
    t = res["updated_tasks"][0]
    assert t["duration_min"] == 180
    assert t["deadline_day"] == "Thursday"
    assert t["max_days_span"] == 3
    assert t["target_chunk_count"] == 3

    placed = [b for b in res["schedule"]["blocks"] if b.get("task_id") == t["task_id"]]
    assert sum(int(b.get("duration_min") or 0) for b in placed) >= 180
    assert {_block_day(b) for b in placed}.issubset({"Tuesday", "Wednesday", "Thursday"})


def test_conversational_edit_on_pending_proposal_no_duplicate(monkeypatch: pytest.MonkeyPatch):
    _offline_llm(monkeypatch)
    first = intercept_chat_turn_for_options(
        {
            "prompt": "Làm project đồ án 4 tiếng hạn Chủ nhật",
            "commitments": _tuesday_profile(),
            "tasks": [],
            "pinned_blocks": [],
            "completed_blocks": {},
            "propose_options": True,
            "smart_triage": False,
            "auto_save": False,
        },
        run_inner_turn=process_chat_turn,
    )
    assert first["status"] == "PROPOSED_OPTIONS"
    b1 = first["proposal_bundle"]
    orig_tid = b1["candidate_tasks"][0]["task_id"]

    # User replies over PENDING proposal in default ADD_TASK mode (exactly as UI sends it)
    second = intercept_chat_turn_for_options(
        {
            "prompt": "mình nói trong 3 ngày thôi, đừng xếp thứ 7",
            "mode_hint": "ADD_TASK",
            "commitments": _tuesday_profile(),
            "tasks": [],
            "pinned_blocks": [],
            "completed_blocks": {},
            "pending_proposal_bundle": {
                "msg_id": "M1",
                "baseline_commitments": b1["baseline_commitments"],
                "baseline_tasks": b1["baseline_tasks"],
                "baseline_pinned_blocks": b1["baseline_pinned_blocks"],
                "baseline_blocks": b1["baseline_blocks"],
                "candidate_commitments": b1["candidate_commitments"],
                "candidate_tasks": b1["candidate_tasks"],
                "candidate_pinned_blocks": b1["candidate_pinned_blocks"],
                "mutated_task_id": b1.get("mutated_task_id"),
                "options": b1["options"],
                "target_task_ids": b1["target_task_ids"],
                "shown_signatures": b1["shown_signatures"],
            },
            "propose_options": True,
            "smart_triage": False,
            "auto_save": False,
        },
        run_inner_turn=process_chat_turn,
    )
    assert second["status"] == "PROPOSED_OPTIONS"
    assert second["supersedes_pending_proposal"] is True
    b2 = second["proposal_bundle"]
    assert len(b2["candidate_tasks"]) == 1, "Must NOT duplicate prompt as a new task!"
    edited = b2["candidate_tasks"][0]
    assert edited["task_id"] == orig_tid
    assert edited["deadline_day"] == "Thursday"
    assert edited["max_days_span"] == 3
    assert "Saturday" in edited.get("avoid_days", [])

    for opt in b2["options"]:
        blks = [b for b in opt["schedule"]["blocks"] if b.get("task_id") == orig_tid]
        assert all(_block_day(b) in {"Tuesday", "Wednesday", "Thursday"} for b in blks)
        assert all(_block_day(b) != "Saturday" for b in blks)


def test_relocation_prompt_on_live_schedule_does_not_create_duplicate(monkeypatch: pytest.MonkeyPatch):
    _offline_llm(monkeypatch)
    existing_task = {
        "task_id": "T_PROJ_1",
        "title": "Làm slide thuyết trình",
        "duration_min": 90,
        "deadline_day": "Saturday",
        "deadline_time": "23:59",
        "priority": 4,
        "category": "PROJECT",
        "cognitive_load": 2,
        "is_splittable": False,
    }
    fake_schedule = {
        "blocks": [
            {
                "task_id": "T_PROJ_1",
                "title": "Làm slide thuyết trình",
                "day_of_week": "Saturday",
                "start_time": "14:00",
                "end_time": "15:30",
                "duration_min": 90,
            }
        ],
        "unplaced_tasks": [],
    }
    res = process_chat_turn(
        {
            "prompt": "dời buổi thứ 7 sang tối thứ 5",
            "mode_hint": "ADD_TASK",
            "commitments": _tuesday_profile(),
            "tasks": [existing_task],
            "pinned_blocks": [],
            "completed_blocks": {},
            "current_schedule": fake_schedule,
            "auto_save": False,
        }
    )
    assert res["status"] == "APPLIED"
    assert res["intent"] == "MODIFY_SCHEDULE"
    assert len(res["updated_tasks"]) == 1
    assert res["updated_tasks"][0]["task_id"] == "T_PROJ_1"
    placed = [b for b in res["schedule"]["blocks"] if b.get("task_id") == "T_PROJ_1"]
    assert len(placed) >= 1
    assert all(_block_day(b) == "Thursday" for b in placed)
    assert all(_block_start_min(b) >= 17 * 60 + 30 for b in placed)


def test_def6_anti_echo_blocks_mocked_llm_add_task_copy():
    existing_task = {
        "task_id": "T_LIVE_1",
        "title": "Ôn tập CSDL",
        "duration_min": 90,
        "deadline_day": "Friday",
        "deadline_time": "23:59",
        "priority": 4,
        "category": "EXAM",
        "cognitive_load": 3,
        "is_splittable": False,
    }
    # Simulate a misbehaving LLM emitting ADD_TASKS that echoes the user's edit prompt!
    bad_plan = ChatBrainPlan(
        action="ADD_TASKS",
        reply_vi="Đã thêm Đổi lịch sang buổi tối đừng xếp thứ 6.",
        tasks_to_add=[
            BrainTaskSpec(
                title="Đổi lịch sang buổi tối đừng xếp thứ 6",
                duration_min=60,
                deadline_day="Friday",
                category="ASSIGNMENT",
                priority=3,
                cognitive_load=2,
            )
        ],
        thinking_summary_vi="Mock misrouted ADD_TASKS.",
    )
    prof = CommitmentsProfile.model_validate(_tuesday_profile())

    def _finalize(**kw):
        sched, _ = ScheduleController.solve_schedule(
            kw["profile"],
            [Task.model_validate(t) for t in kw["tasks_raw"]],
            algorithm="SCORED_GREEDY",
        )
        return {
            "status": "APPLIED",
            "intent": kw["intent"],
            "reply_vi": kw.get("reply_vi") or "OK",
            "updated_tasks": kw["tasks_raw"],
            "updated_commitments": kw["profile"].model_dump(mode="json"),
            "updated_pinned_blocks": kw.get("pinned_raw") or [],
            "schedule": sched.model_dump(mode="json"),
            "mutated_task_id": kw.get("mutated_task_id"),
            **(kw.get("extra_fields") or {}),
        }

    res = execute_brain_plan(
        plan=bad_plan,
        meta={"model_used": "mock-gemini", "parse_ms": 1.0},
        profile=prof,
        tasks_raw=[existing_task],
        pinned_raw=[],
        completed_blocks={},
        algorithm="SCORED_GREEDY",
        workspace_id="default",
        auto_save=False,
        now_day="Tuesday",
        t0=0.0,
        last_task_id="T_LIVE_1",
        finalize_fn=_finalize,
        past_time_checker=lambda **kw: None,
        disruption_handler=None,
        payload={
            "prompt": "Đổi lịch sang buổi tối đừng xếp thứ 6",
            "tasks": [existing_task],
            "is_pending_proposal_edit": False,
        },
    )
    assert res is not None
    assert res["intent"] == "MODIFY_SCHEDULE"
    assert len(res["updated_tasks"]) == 1
    assert res["updated_tasks"][0]["task_id"] == "T_LIVE_1"
    assert res["updated_tasks"][0]["preferred_window"] == "EVENING"
    assert "Friday" in res["updated_tasks"][0].get("avoid_days", [])


def test_low_context_duration_clarification_and_per_day_resume(monkeypatch: pytest.MonkeyPatch):
    _offline_llm(monkeypatch)
    assert has_explicit_duration_signal("Làm bài tập lớn CNPM trong 3 ngày, tránh buổi sáng") is False

    turn1 = process_chat_turn(
        {
            "prompt": "Làm bài tập lớn CNPM trong 3 ngày, tránh buổi sáng",
            "commitments": _tuesday_profile(),
            "tasks": [],
            "pinned_blocks": [],
            "completed_blocks": {},
            "auto_save": False,
        }
    )
    assert turn1["status"] == "NEEDS_CLARIFICATION"
    assert "time_range" in (turn1.get("missing_fields") or []) or "duration_min" in (turn1.get("missing_fields") or [])
    draft = turn1["pending_draft"]
    assert draft["deadline_day"] == "Thursday"
    assert draft["max_days_span"] == 3
    assert "MORNING" in (draft.get("avoid_windows") or [])

    turn2 = process_chat_turn(
        {
            "prompt": "mỗi ngày 1 tiếng",
            "pending_draft": draft,
            "commitments": _tuesday_profile(),
            "tasks": [],
            "pinned_blocks": [],
            "completed_blocks": {},
            "auto_save": False,
        }
    )
    assert turn2["status"] == "APPLIED"
    t = turn2["updated_tasks"][0]
    assert t["duration_min"] == 180
    assert t["deadline_day"] == "Thursday"
    assert t["max_days_span"] == 3
    assert "MORNING" in t.get("avoid_windows", [])
    placed = [b for b in turn2["schedule"]["blocks"] if b.get("task_id") == t["task_id"]]
    assert sum(int(b.get("duration_min") or 0) for b in placed) >= 180
    assert all(_block_start_min(b) >= 12 * 60 for b in placed)
    assert all(_block_day(b) in {"Tuesday", "Wednesday", "Thursday"} for b in placed)


@pytest.mark.parametrize(
    "algo",
    ["GREEDY", "SCORED_GREEDY", "BACKTRACKING", "BEAM_SEARCH", "MIN_CONFLICTS", "SIMULATED_ANNEALING"],
)
def test_all_6_solvers_respect_avoid_windows_and_max_days_span(algo: str):
    prof = CommitmentsProfile.model_validate(_tuesday_profile())
    t = Task(
        task_id="T_SOLVER_1",
        title="Nghiên cứu thuật toán",
        duration_min=120,
        deadline_day="Thursday",
        deadline_time="23:59",
        priority=4,
        category="PROJECT",
        cognitive_load=2,
        is_splittable=True,
        avoid_windows=["MORNING"],
        start_after="2026-12-01T00:00:00+07:00",
        max_days_span=3,
    )
    sched, _ = ScheduleController.solve_schedule(prof, [t], algorithm=algo)
    placed = [b for b in sched.blocks if b.task_id == "T_SOLVER_1"]
    assert sum(b.duration_min for b in placed) >= 120
    for blk in placed:
        s_min = int(blk.start_time.split("T")[-1][:2]) * 60 + int(blk.start_time.split("T")[-1][3:5])
        assert s_min >= 12 * 60, f"{algo} placed block inside MORNING window: {blk}"
        assert blk.day in {"Tuesday", "Wednesday", "Thursday"}, f"{algo} spilled past Thursday: {blk}"


def test_post_buffer_over_180m_auto_splits_without_hardcoded_chunk_bounds():
    prof_dict = _tuesday_profile()
    prof_dict["buffer_mode"] = "COGNITIVE_LOAD"
    prof = CommitmentsProfile.model_validate(prof_dict)
    t = Task(
        task_id="T_BUF_SPLIT",
        title="Đề cương ôn tập",
        duration_min=180,
        deadline_day="Thursday",
        deadline_time="23:59",
        priority=4,
        category="EXAM",
        cognitive_load=3,
        buffer_mode="COGNITIVE_LOAD",
    )
    from smartschedule.core.utils import round_up_to_15

    buffered = ScheduleController.apply_estimate_buffer(prof, [t])[0]
    assert round_up_to_15(int(round(buffered.duration_min * buffered.buffer_multiplier))) > 180
    assert buffered.is_splittable is True
    assert (buffered.max_chunk_min or 0) <= 180

    sched, _ = ScheduleController.solve_schedule(prof, [t], algorithm="SCORED_GREEDY")
    placed = [b for b in sched.blocks if b.task_id == "T_BUF_SPLIT"]
    assert len(placed) >= 2
    assert all(b.duration_min <= 180 for b in placed)
