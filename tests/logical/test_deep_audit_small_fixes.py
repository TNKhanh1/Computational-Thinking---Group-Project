"""
Focused regression and contract tests for the 12-commit deep project audit.
Pure-Python pytest tests (zero reliance on external `node` or `pypdf`).
"""

from pathlib import Path

import pytest

from smartschedule.core.controller import ScheduleController
from smartschedule.core.models import (
    CommitmentsProfile,
    OverloadReport,
    SleepSchedule,
    Task,
)
from smartschedule.core.overload_triage import OverloadTriageEngine


REPO_ROOT = Path(__file__).resolve().parents[2]


def _default_profile(**kwargs) -> CommitmentsProfile:
    base = {
        "student_id": "AUDIT_TEST",
        "planning_week_start": "2026-11-02T00:00:00+07:00",
        "now": "2026-11-02T07:00:00+07:00",
        "sleep_schedule": SleepSchedule(daily_start_time="23:30", daily_end_time="06:30"),
        "fixed_events": [],
    }
    base.update(kwargs)
    return CommitmentsProfile(**base)


# ---------------------------------------------------------------------------
# Commit 1: SHORTEN_TASK double-buffering & stale target_task_id guard
# ---------------------------------------------------------------------------


def test_shorten_task_no_double_buffer():
    profile = _default_profile(buffer_mode="COGNITIVE_LOAD", alpha_heavy=1.35)
    t_heavy = Task(
        task_id="T_HEAVY",
        title="Ôn thi Giải tích",
        duration_min=90,
        cognitive_load=3,
        deadline_day="Wednesday",
        deadline_time="23:59",
        priority=5,
        buffer_mode="COGNITIVE_LOAD",
        buffer_multiplier=1.35,
    )
    assert t_heavy.get_planned_duration_min() == 135

    updated_tasks, summary = OverloadTriageEngine.apply_triage_option(
        profile=profile,
        tasks=[t_heavy],
        option_code="SHORTEN_TASK",
        target_task_id="T_HEAVY",
        shortage_min=15,
    )
    assert summary["action"] == "SHORTENED_DURATION"
    assert summary["old_duration_min"] == 135
    assert summary["new_duration_min"] == 120
    t_after = updated_tasks[0]
    assert t_after.duration_min == 120
    assert t_after.buffer_mode == "NONE"
    assert t_after.buffer_multiplier == 1.0

    rebuffered = ScheduleController.apply_estimate_buffer(profile, updated_tasks)
    assert rebuffered[0].get_planned_duration_min() == 120


def test_apply_triage_stale_target_task_id_returns_noop():
    profile = _default_profile()
    t1 = Task(
        task_id="T_FIRST",
        title="Task 1",
        duration_min=60,
        deadline_day="Monday",
        deadline_time="23:59",
        priority=3,
    )
    updated_tasks, summary = OverloadTriageEngine.apply_triage_option(
        profile=profile,
        tasks=[t1],
        option_code="SKIP_HABIT",
        target_task_id="NON_EXISTENT",
    )
    assert summary["action"] == "NO_OP"
    assert len(updated_tasks) == 1
    assert updated_tasks[0].task_id == "T_FIRST"


# ---------------------------------------------------------------------------
# Commit 2: ALLOW_SPLIT max_chunk_min cap & POSTPONE_LOWEST Week-2 progression
# ---------------------------------------------------------------------------


def test_allow_split_caps_max_chunk_for_atomic_and_short_tasks():
    profile = _default_profile(buffer_mode="NONE")
    t_long = Task(
        task_id="T_ATOMIC_180",
        title="Lab 3 tiếng",
        duration_min=180,
        deadline_day="Wednesday",
        deadline_time="23:59",
        is_splittable=False,
        min_chunk_min=180,
        max_chunk_min=180,
        work_rhythm="FLOW",
    )
    updated_long, sum_long = OverloadTriageEngine.apply_triage_option(
        profile=profile,
        tasks=[t_long],
        option_code="ALLOW_SPLIT",
        target_task_id="T_ATOMIC_180",
    )
    assert updated_long[0].is_splittable is True
    assert updated_long[0].work_rhythm is None
    assert updated_long[0].min_chunk_min == 45
    assert updated_long[0].max_chunk_min == 90
    assert sum_long["new_min_chunk_min"] == 45
    assert sum_long["new_max_chunk_min"] == 90

    t_short = Task(
        task_id="T_ATOMIC_60",
        title="Đọc tài liệu 60p",
        duration_min=60,
        deadline_day="Wednesday",
        deadline_time="23:59",
        is_splittable=False,
        min_chunk_min=60,
        max_chunk_min=60,
    )
    updated_short, sum_short = OverloadTriageEngine.apply_triage_option(
        profile=profile,
        tasks=[t_short],
        option_code="ALLOW_SPLIT",
        target_task_id="T_ATOMIC_60",
    )
    assert updated_short[0].min_chunk_min == 30
    assert updated_short[0].max_chunk_min == 30
    assert sum_short["new_min_chunk_min"] == 30


def test_postpone_lowest_week2_progression_and_horizon_guard():
    profile = _default_profile(horizon_days=14)
    cases = [
        ("T_FRI", "Friday", "Sunday"),
        ("T_SUN", "Sunday", "Next Monday"),
        ("T_NWED", "Next Wednesday", "Next Sunday"),
    ]
    for tid, cur_day, expected_next in cases:
        task = Task(
            task_id=tid,
            title=tid,
            duration_min=60,
            deadline_day=cur_day,
            deadline_time="23:59",
            priority=2,
        )
        updated, summary = OverloadTriageEngine.apply_triage_option(
            profile=profile,
            tasks=[task],
            option_code="POSTPONE_LOWEST",
            target_task_id=tid,
        )
        assert updated[0].deadline_day == expected_next
        assert summary["new_deadline"] == f"{expected_next} 23:59"

    # When already at horizon end ("Next Sunday"), build_triage_options excludes POSTPONE_LOWEST
    t_horizon_end = Task(
        task_id="T_NSUN",
        title="Horizon End",
        duration_min=60,
        deadline_day="Next Sunday",
        deadline_time="23:59",
        priority=5,
    )
    opts, _ = OverloadTriageEngine.build_triage_options(
        profile=profile,
        tasks=[t_horizon_end],
        report=OverloadReport(
            is_overloaded=True,
            error_type="CAPACITY_SHORTAGE",
            deadline="Next Sunday 23:59",
            deadline_slot=1344,
            total_free_minutes_available=30,
            total_planned_work_minutes=60,
            message="Quá tải",
            shortage_minutes=30,
            unplaced_tasks=["T_NSUN"],
        ),
    )
    assert all(o.get("code") != "POSTPONE_LOWEST" for o in opts)

    # Also clears conflicting start_after when postponed deadline makes start_after infeasible
    t_sa = Task(
        task_id="T_SA",
        title="Has late start_after",
        duration_min=60,
        deadline_day="Friday",
        deadline_time="23:59",
        start_after="Next Monday 23:30",
        priority=2,
    )
    updated_sa, _ = OverloadTriageEngine.apply_triage_option(
        profile=profile,
        tasks=[t_sa],
        option_code="POSTPONE_LOWEST",
        target_task_id="T_SA",
    )
    assert updated_sa[0].deadline_day == "Sunday"
    assert updated_sa[0].start_after is None
