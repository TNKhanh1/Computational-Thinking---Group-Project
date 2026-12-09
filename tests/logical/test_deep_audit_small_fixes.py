"""
Focused regression and contract tests for the 12-commit deep project audit.
Pure-Python pytest tests (zero reliance on external `node` or `pypdf`).
"""

from pathlib import Path

import pytest

from smartschedule.core.controller import ScheduleController
from smartschedule.core.models import (
    CommitmentsProfile,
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
