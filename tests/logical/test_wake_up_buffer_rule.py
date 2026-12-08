"""
Regression tests for the 15-minute Post-Wake-Up Recovery Buffer (`WAKE_BUFFER`) rule:
  - Precedence: SLEEP > OCCUPIED (FixedEvent / official classes) > WAKE_BUFFER > BLOCK (study tasks/habits)
  - All 6 solvers respect WAKE_BUFFER (0 overlaps, C_hard == 0)
  - Crunch mode (`clear_rest_slots`) preserves WAKE_BUFFER
  - Manual move validation (`explain_violation`, `validate_manual_move`) blocks WAKE_BUFFER
  - Chat conflict check blocks forced study tasks at wake-up, allows recurring fixed classes
  - Workbench collision check (`_check_hard_slot_collision`) returns target_type == "WAKE_BUFFER"
  - Edge cases: midnight-wrapping wake-up (23:45), Pattern 6 < 6h sleep extension, dynamic wake-up shift
"""

from __future__ import annotations

import pytest

from smartschedule.api.chat.brain_executor import validate_fixed_interval_against_definition
from smartschedule.api.chat.schedule_options import _check_hard_slot_collision
from smartschedule.core.controller import ScheduleController
from smartschedule.core.grid_manager import TimeGridManager
from smartschedule.core.metrics import audit_hard_constraint_violations
from smartschedule.core.models import (
    CommitmentsProfile,
    FixedEvent,
    ScheduleBlock,
    SleepSchedule,
    Task,
)


def _base_profile(
    *,
    sleep_start: str = "23:30",
    sleep_end: str = "06:30",
    fixed_events: list[FixedEvent] | None = None,
    now: str = "2026-11-02T06:30:00+07:00",
) -> CommitmentsProfile:
    return CommitmentsProfile(
        student_id="WAKE_BUF_TEST",
        planning_week_start="2026-11-02T00:00:00+07:00",
        now=now,
        sleep_schedule=SleepSchedule(
            daily_start_time=sleep_start,
            daily_end_time=sleep_end,
            is_hard_lock=True,
        ),
        fixed_events=fixed_events or [],
        focus_preference="MORNING",
    )


def test_grid_locks_wake_buffer_and_keeps_sleep_counts_accurate():
    prof = _base_profile(sleep_start="23:30", sleep_end="06:30")
    gm = TimeGridManager()
    gm.initialize_from_profile(prof)

    # 06:30 is slot offset 26
    for d in range(7):
        wake_slot = d * 96 + 26
        assert gm.grid[wake_slot - 1] == TimeGridManager.STATE_SLEEP
        assert gm.grid[wake_slot] == TimeGridManager.STATE_WAKE_BUFFER
        assert gm._locked_mask[wake_slot] == TimeGridManager.STATE_WAKE_BUFFER
        assert "06:30–06:45" in gm.labels[wake_slot]
        assert gm.grid[wake_slot + 1] == TimeGridManager.STATE_FREE

    counts = gm.get_slot_counts()
    assert counts["SLEEP"] == 7 * 28  # 7h/night * 4 slots/h
    assert counts["REST"] == 7 * 1    # 15m wake buffer per day counted in REST, not SLEEP
    assert sum(counts.values()) == gm.total_slots

    # Crunch relaxation must NEVER clear WAKE_BUFFER
    cleared = gm.clear_rest_slots()
    assert cleared == 0
    assert gm.grid[26] == TimeGridManager.STATE_WAKE_BUFFER


def test_fixed_event_overrides_wake_buffer_while_sleep_overrides_fixed_event():
    official_class = FixedEvent(
        event_id="EARLY_LAB",
        title="Thực hành Hóa",
        day_of_week="Monday",
        start_time="06:30",
        end_time="08:00",
        category="ACADEMIC_CLASS",
    )
    overnight_overlap = FixedEvent(
        event_id="TEST_OVERLAP_SLEEP",
        title="Sự kiện test ngủ",
        day_of_week="Tuesday",
        start_time="06:00",
        end_time="07:00",
        category="MEETING",
    )
    prof = _base_profile(fixed_events=[official_class, overnight_overlap])
    gm = TimeGridManager()
    gm.initialize_from_profile(prof)

    # Monday 06:30 (slot 26) -> FixedEvent takes precedence over WAKE_BUFFER
    assert gm.grid[26] == f"{TimeGridManager.STATE_OCCUPIED}:EARLY_LAB"
    assert gm._locked_mask[26] == f"{TimeGridManager.STATE_OCCUPIED}:EARLY_LAB"

    # Tuesday: 06:00..06:30 stays SLEEP (slots 96+24..25), 06:30..07:00 becomes OCCUPIED
    assert gm.grid[96 + 24] == TimeGridManager.STATE_SLEEP
    assert gm.grid[96 + 26] == f"{TimeGridManager.STATE_OCCUPIED}:TEST_OVERLAP_SLEEP"

    # Wednesday (no fixed event at 06:30) keeps WAKE_BUFFER
    assert gm.grid[2 * 96 + 26] == TimeGridManager.STATE_WAKE_BUFFER


@pytest.mark.parametrize(
    "solver_name",
    ["EDF", "LST", "WSPT", "BACKTRACK", "SCORED_GREEDY", "HYBRID_ALNS"],
)
def test_all_six_solvers_never_place_tasks_in_wake_buffer(solver_name: str):
    prof = _base_profile(sleep_start="23:30", sleep_end="06:30")
    tasks = [
        Task(
            task_id=f"T_{i}",
            title=f"Ôn tập môn {i}",
            duration_min=60,
            priority=5 - (i % 3),
            cognitive_load=3 if i == 1 else 2,
            deadline_day="Wednesday",
            deadline_time="23:59",
            category="STUDY",
        )
        for i in range(1, 5)
    ]

    out, grid = ScheduleController.solve_schedule(
        profile=prof,
        tasks=tasks,
        algorithm=solver_name,
    )
    assert out.summary.hard_constraint_violations == 0

    wake_slots = {d * 96 + 26 for d in range(7)}
    for blk in out.blocks:
        placed_slots = set(range(blk.start_slot, blk.end_slot))
        assert not (placed_slots & wake_slots), (
            f"{solver_name} placed {blk.block_id} ({blk.day} {blk.start_time}-{blk.end_time}) over wake buffer!"
        )

    c_hard, details = audit_hard_constraint_violations(grid, out.blocks, tasks)
    assert c_hard == 0, details


def test_explain_violation_and_manual_move_reject_wake_buffer():
    prof = _base_profile(sleep_start="23:30", sleep_end="06:30")
    gm = TimeGridManager()
    gm.initialize_from_profile(prof)

    # Attempt placement right at 06:30 (slot 26)
    violations = gm.explain_violation(start_slot=26, length_slots=2, earliest_start_slot=26)
    codes = {v["code"] for v in violations}
    assert "H2B_WAKE_BUFFER_VIOLATION" in codes

    # Attempt placement at 06:45 (slot 27) -> valid
    assert gm.explain_violation(start_slot=27, length_slots=2, earliest_start_slot=26) == []

    # Controller validate_manual_move
    blk = ScheduleBlock(
        block_id="T1_C1",
        task_id="T1",
        title="Làm Lab",
        day="Monday",
        start_time="08:00",
        end_time="09:00",
        start_slot=32,
        end_slot=36,
        duration_min=60,
        chunk_index=1,
        total_chunks=1,
        category="STUDY",
    )
    task = Task(task_id="T1", title="Làm Lab", duration_min=60, deadline_day="Friday", deadline_time="23:59")
    res_bad = ScheduleController.validate_manual_move(
        profile=prof,
        tasks=[task],
        current_blocks=[blk],
        block_id="T1_C1",
        new_start_slot=26,
    )
    assert res_bad["ok"] is False
    assert any(v["code"] == "H2B_WAKE_BUFFER_VIOLATION" for v in res_bad["violations"])

    res_ok = ScheduleController.validate_manual_move(
        profile=prof,
        tasks=[task],
        current_blocks=[blk],
        block_id="T1_C1",
        new_start_slot=27,
    )
    assert res_ok["ok"] is True


def test_chat_conflict_and_workbench_collision_handle_wake_buffer():
    prof = _base_profile(sleep_start="23:30", sleep_end="06:30")

    # Study task forced at 06:30–07:30 -> blocked by WAKE_BUFFER
    study_conflict = validate_fixed_interval_against_definition(
        title="Học Toán",
        days_to_check=["Monday"],
        start_time="06:30",
        end_time="07:30",
        duration_min=60,
        profile=prof,
        pinned_raw=[],
        now_day="Monday",
        intent="ADD_TASK",
        t0=0.0,
        meta=None,
    )
    assert study_conflict is not None
    assert "Nghỉ sau thức dậy" in study_conflict["reply_vi"] or "thức dậy" in study_conflict["reply_vi"]

    # Official recurring class at 06:30–08:00 -> allowed (respects fixed commitments!)
    class_conflict = validate_fixed_interval_against_definition(
        title="Thể dục buổi sáng",
        days_to_check=["Monday"],
        start_time="06:30",
        end_time="08:00",
        duration_min=90,
        profile=prof,
        pinned_raw=[],
        now_day="Monday",
        intent="ADD_RECURRING",
        t0=0.0,
        meta=None,
    )
    assert class_conflict is None

    # Workbench slot collision check at 06:30 -> target_type == WAKE_BUFFER
    wb_hit = _check_hard_slot_collision(
        profile=prof,
        scheduled_blocks=[],
        highlighted_ids=set(),
        day_label="Monday",
        start_hhmm="06:30",
        duration_min=60,
    )
    assert wb_hit is not None
    assert wb_hit["blocked"] is True
    assert wb_hit["target_type"] == "WAKE_BUFFER"

    # Workbench drop at 06:45 -> allowed
    wb_ok = _check_hard_slot_collision(
        profile=prof,
        scheduled_blocks=[],
        highlighted_ids=set(),
        day_label="Monday",
        start_hhmm="06:45",
        duration_min=60,
    )
    assert wb_ok is None


def test_wake_buffer_edge_cases_and_dynamic_shift():
    # 1) Wake-up at 23:45 (sleep 16:00–23:45) -> buffer sits at slot 95 each day without out-of-bounds error
    prof_late = _base_profile(sleep_start="16:00", sleep_end="23:45", now="2026-11-02T00:00:00+07:00")
    gm_late = TimeGridManager()
    gm_late.initialize_from_profile(prof_late)
    assert gm_late.grid[95] == TimeGridManager.STATE_WAKE_BUFFER
    assert gm_late.grid[96 + 95] == TimeGridManager.STATE_WAKE_BUFFER

    # 2) Pattern 6 (< 6h sleep extended backward): sleep 02:00–07:00 -> extended to 01:00–07:00, wake buffer stays 07:00–07:15 (slot 28)
    prof_short = _base_profile(sleep_start="02:00", sleep_end="07:00", now="2026-11-02T07:00:00+07:00")
    gm_short = TimeGridManager()
    gm_short.initialize_from_profile(prof_short)
    assert gm_short.grid[4] == TimeGridManager.STATE_SLEEP
    assert gm_short.grid[27] == TimeGridManager.STATE_SLEEP
    assert gm_short.grid[28] == TimeGridManager.STATE_WAKE_BUFFER
    assert gm_short.grid[29] == TimeGridManager.STATE_FREE

    # 3) Dynamic wake-up shift: 07:30 wake-up moves WAKE_BUFFER to slot 30 (07:30–07:45) and frees 06:30–06:45
    prof_shifted = _base_profile(sleep_start="00:00", sleep_end="07:30", now="2026-11-02T07:30:00+07:00")
    gm_shifted = TimeGridManager()
    gm_shifted.initialize_from_profile(prof_shifted)
    assert gm_shifted.grid[29] == TimeGridManager.STATE_SLEEP
    assert gm_shifted.grid[30] == TimeGridManager.STATE_WAKE_BUFFER
    assert gm_shifted.grid[31] == TimeGridManager.STATE_FREE
