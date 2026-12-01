"""
Tests for Conversational Sleep, Chronotype & PersonalHabit Coach
(`smartschedule.api.chat.profile_habit_chat` — M3).
"""

from __future__ import annotations

from smartschedule.api.chat.handlers import process_chat_turn
from smartschedule.api.chat.profile_habit_chat import (
    handle_profile_or_habit_turn,
    is_profile_or_habit_intent,
)
from smartschedule.core.models import CommitmentsProfile, SleepSchedule


def _sample_profile() -> CommitmentsProfile:
    return CommitmentsProfile(
        student_id="M3_TEST",
        planning_week_start="2026-11-02T00:00:00+07:00",
        now="2026-11-02T08:00:00+07:00",
        sleep_schedule=SleepSchedule(daily_start_time="23:30", daily_end_time="06:30"),
        focus_preference="BALANCED",
    )


def test_profile_habit_intent_detection():
    assert is_profile_or_habit_intent("Đổi giờ ngủ của mình thành 23:00 đến 06:30 nhé") is True
    assert is_profile_or_habit_intent("Mình thuộc tuýp cú đêm, tỉnh táo nhất vào buổi tối") is True
    assert is_profile_or_habit_intent("Thêm thói quen chạy bộ 3 buổi một tuần mỗi lần 45 phút buổi chiều") is True
    assert is_profile_or_habit_intent("Làm bài tập Giải tích 2 tiếng trước thứ 5") is False


def test_sleep_floor_rejects_under_6h_gracefully():
    prof = _sample_profile()
    res = handle_profile_or_habit_turn(
        "Đổi giờ ngủ thành 02:00 đến 06:00",
        prof,
        [],
        [],
        {},
        "SCORED_GREEDY",
        "ws_m3_sleep_guard",
        False,
    )
    assert res["status"] == "NEEDS_CLARIFICATION"
    assert res["intent"] == "UPDATE_PROFILE_HABIT"
    assert len(res["quick_chips"]) >= 2


def test_sleep_chronotype_and_personal_habit_mutations_via_chat_router():
    res_sleep = process_chat_turn(
        {
            "prompt": "Đổi giờ ngủ từ 23:00 đến 06:30",
            "auto_save": False,
        }
    )
    assert res_sleep["status"] == "APPLIED"
    assert res_sleep["intent"] == "UPDATE_PROFILE_HABIT"
    assert res_sleep["updated_commitments"]["sleep_schedule"]["daily_start_time"] == "23:00"
    assert res_sleep["updated_commitments"]["sleep_schedule"]["daily_end_time"] == "06:30"

    res_chrono = process_chat_turn(
        {
            "prompt": "Mình là cú đêm, tỉnh táo nhất vào buổi tối",
            "commitments": res_sleep["updated_commitments"],
            "auto_save": False,
        }
    )
    assert res_chrono["status"] == "APPLIED"
    assert res_chrono["updated_commitments"]["focus_preference"] == "EVENING"

    res_habit = process_chat_turn(
        {
            "prompt": "Thêm thói quen chạy bộ 3 lần một tuần mỗi lần 45 phút buổi chiều",
            "commitments": res_chrono["updated_commitments"],
            "auto_save": False,
        }
    )
    assert res_habit["status"] == "APPLIED"
    habits = res_habit["updated_commitments"]["personal_habits"]
    assert len(habits) == 1
    assert habits[0]["frequency_per_week"] == 3
    assert habits[0]["duration_min"] == 45
    assert habits[0]["preferred_window"] == "AFTERNOON"


def test_daily_habit_spreads_across_all_distinct_days_without_double_stacking():
    from smartschedule.core.controller import ScheduleController
    from smartschedule.core.models import FixedEvent, PersonalHabit, Task

    prof = CommitmentsProfile(
        student_id="HABIT_SPREAD_TEST",
        planning_week_start="2026-11-30T00:00:00+07:00",
        now="2026-11-30T08:00:00+07:00",
        sleep_schedule=SleepSchedule(daily_start_time="23:30", daily_end_time="06:30"),
        fixed_events=[
            FixedEvent(
                event_id="EV0",
                title="Học Toán",
                day_of_week="Monday",
                start_time="08:00",
                end_time="10:00",
                category="ACADEMIC_CLASS",
            )
        ],
        personal_habits=[
            PersonalHabit(
                habit_id="HABIT_READ",
                name="Đọc sách",
                preferred_window="EVENING",
                frequency_per_week=7,
                duration_min=30,
            )
        ],
    )
    t1 = Task(task_id="T1", title="Làm bài tập Lý", duration_min=60, deadline_day="Friday", priority=3)
    out, _, _ = ScheduleController.solve_adaptive(prof, [t1], algorithm="SCORED_GREEDY")
    habit_days = [b.day for b in out.blocks if b.task_id.startswith("HABIT_READ")]
    assert len(habit_days) == 7
    assert len(set(habit_days)) == 7, f"Daily habit stacked onto duplicate days: {habit_days}"
