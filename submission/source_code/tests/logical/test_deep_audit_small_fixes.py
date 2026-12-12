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


# ---------------------------------------------------------------------------
# Commit 3: Disruption suggestion keys/title, DEF-2 tasks_raw, 14-day bounds,
#           tray auto-place slots, and DEF-3 deferred clock tokens
# ---------------------------------------------------------------------------


def test_disruption_draft_keeps_title_and_14_day_bounds_message():
    from smartschedule.api.chat.disruption_chat import extract_disruption_fields
    from smartschedule.core.grid_manager import TimeGridManager
    from smartschedule.core.models import FixedEvent
    from smartschedule.api.chat.brain_executor import validate_fixed_interval_against_definition

    profile = _default_profile(
        horizon_days=14,
        fixed_events=[
            FixedEvent(
                event_id="FE_CLASS",
                title="Học Cấu trúc dữ liệu",
                day_of_week="Tuesday",
                start_time="08:00",
                end_time="10:00",
                category="ACADEMIC_CLASS",
            )
        ],
    )
    fields = extract_disruption_fields(
        "Thứ 3 9h-11h",
        profile,
        pending_draft={"title": "Đám cưới bạn thân"},
    )
    assert fields["title"] == "Đám cưới bạn thân"
    assert fields["day_of_week"] == "Tuesday"
    assert fields["start_time"] == "09:00"
    assert fields["end_time"] == "11:00"

    gm14 = TimeGridManager(total_slots=1344)
    violations = gm14.explain_violation(1340, 8)
    assert violations and "0..1344" in violations[0]["message"]

    sample_tasks = [{"task_id": "T_KEEP", "title": "Bài tập giữ lại", "duration_min": 60}]
    def2_res = validate_fixed_interval_against_definition(
        title="Học nhóm",
        days_to_check=["Tuesday"],
        start_time="08:30",
        end_time="09:30",
        duration_min=60,
        profile=profile,
        pinned_raw=[],
        now_day="Monday",
        intent="ADD_TASKS",
        t0=0.0,
        meta=None,
        tasks_raw=sample_tasks,
    )
    assert def2_res is not None
    assert def2_res["updated_tasks"] == sample_tasks


def test_disruption_overload_suggestion_mapping_and_tray_auto_place_source():
    from smartschedule.api.chat import disruption_chat, schedule_options

    # Call run_disruption_chat on a tight overloaded schedule to exercise edge_case suggestions
    profile = _default_profile(
        fixed_events=[
            FixedEvent_cls := __import__("smartschedule.core.models", fromlist=["FixedEvent"]).FixedEvent(
                event_id="FE_BUSY",
                title="Bận cả ngày",
                day_of_week="Monday",
                start_time="07:00",
                end_time="22:00",
                category="WORK",
            )
        ]
    )
    tasks_raw = [
        {
            "task_id": "T_DEADLINE",
            "title": "Bài tập gấp",
            "duration_min": 180,
            "deadline_day": "Monday",
            "deadline_time": "23:59",
            "priority": 4,
            "is_splittable": False,
            "min_chunk_min": 180,
            "max_chunk_min": 180,
        }
    ]
    res = disruption_chat.handle_disruption_chat_turn(
        prompt="Đột xuất họp khẩn Thứ 2 22:00-23:00",
        profile=profile,
        tasks_raw=tasks_raw,
        pinned_raw=[],
        algorithm="SCORED_GREEDY",
        auto_save=False,
    )
    ec = res.get("edge_case")
    assert ec is not None and ec.get("suggestions")
    first_sug = ec["suggestions"][0]
    assert first_sug["option_id"] != ""
    assert first_sug["label"] != ""

    src_opt = (REPO_ROOT / "smartschedule" / "api" / "chat" / "schedule_options.py").read_text(encoding="utf-8")
    assert '"start_slot": -1' in src_opt and "tray_bids" in src_opt
    src_handlers = (REPO_ROOT / "smartschedule" / "api" / "chat" / "handlers.py").read_text(encoding="utf-8")
    assert "deferred_conflicts" in src_handlers and 'actual_clock_tokens.add(str(_dc["start_time"]))' in src_handlers


# ---------------------------------------------------------------------------
# Commit 4: Biorhythm unplaced dict crash & HABIT summary/defaults alignment
# ---------------------------------------------------------------------------


def test_reschedule_unconfirmed_past_task_handles_unplaced_dict(monkeypatch):
    from types import SimpleNamespace
    from smartschedule.api import biorhythm_advisor

    profile = _default_profile(now="2026-11-02T10:00:00+07:00")
    past_block = {
        "block_id": "BLK_PAST_1",
        "task_id": "T_UNCONF",
        "title": "Ôn tập Chương 1",
        "duration_min": 60,
        "deadline_day": "Wednesday",
        "deadline_time": "23:59",
    }
    monkeypatch.setattr(
        biorhythm_advisor.ScheduleController,
        "solve_adaptive",
        staticmethod(
            lambda **kwargs: (
                SimpleNamespace(
                    blocks=[],
                    unplaced_tasks=[{"task_id": "T_UNCONF", "reason": "Test unplaced dict"}],
                ),
                "SCORED_GREEDY",
                {},
            )
        ),
    )
    res = biorhythm_advisor.reschedule_unconfirmed_past_task(
        {
            "commitments": profile.model_dump(mode="json"),
            "past_block": past_block,
            "tasks": [],
            "pinned_blocks": [],
            "mode": "AUTO_TRY",
        }
    )
    assert res["ok"] is False
    assert res["status"] == "DEADLINE_CONFLICT"


def test_biorhythm_summary_habit_multipliers_and_afternoon_default():
    from smartschedule.api.biorhythm_advisor import (
        build_human_biorhythm_summary,
        evaluate_weekly_biorhythm_review,
    )

    # HABIT + RARELY (1.00) -> "1 tiếng → đúng 1 tiếng"
    s_rarely = build_human_biorhythm_summary(
        {"buffer_mode": "HABIT", "estimate_habit": "RARELY", "alpha_heavy": 1.35}
    )
    assert s_rarely["cards"][1]["value_vi"] == "1 tiếng → đúng 1 tiếng"

    # HABIT + SOMETIMES (1.10 -> 66m snapped to 60m) -> "1 tiếng → đúng 1 tiếng" (NOT "dành 1 tiếng")
    s_sometimes = build_human_biorhythm_summary(
        {"buffer_mode": "HABIT", "estimate_habit": "SOMETIMES", "alpha_heavy": 1.35}
    )
    assert s_sometimes["cards"][1]["value_vi"] == "1 tiếng → đúng 1 tiếng"

    # HABIT + OFTEN (1.25 -> 75m) -> "1 tiếng → dành 1 tiếng 15 phút"
    s_often = build_human_biorhythm_summary(
        {"buffer_mode": "HABIT", "estimate_habit": "OFTEN", "alpha_heavy": 1.35}
    )
    assert s_often["cards"][1]["value_vi"] == "1 tiếng → dành 1 tiếng 15 phút"

    # AFTERNOON default fallback gives evening_level == 1 (matches CircadianEnergyProfile)
    s_aft = build_human_biorhythm_summary({"focus_preference": "AFTERNOON", "energy_profile": {}})
    ev_bar = [b for b in s_aft["period_mood_bars"] if b["key"] == "EVENING"][0]
    assert ev_bar["level"] == 1

    # Weekly review headline has no leading whitespace and uses HABIT_COGNITIVE_ALPHAS[1] fallback
    wk = evaluate_weekly_biorhythm_review(
        {
            "workspace_id": "audit_wk_test",
            "commitments": {
                "focus_preference": "AFTERNOON",
                "estimate_habit": "OFTEN",
                "alpha_heavy": None,
                "energy_profile": {},
            },
            "feelings": {},
        }
    )
    assert not wk["headline_vi"].startswith(" ")
    assert wk["updated_commitments"]["alpha_heavy"] == 1.5
    assert wk["updated_commitments"]["energy_profile"]["evening_level"] == 1


# ---------------------------------------------------------------------------
# Commit 5: Clear stale hourly_levels, forward §7.3 profile fields,
#           sync compute_solver_weights rhythm, and wrap midnight wake-up buffer
# ---------------------------------------------------------------------------


def test_parse_plan_request_section_7_3_forwards_biorhythm_fields():
    from smartschedule.api.app import _extract_profile_and_tasks_impl

    payload = {
        "profile": {
            "student_id": "S73",
            "sleep": {"daily_start_time": "23:30", "daily_end_time": "06:30"},
            "focus_preference": "EVENING",
            "default_work_rhythm": "FLOW",
            "pacing_style": "EVEN_SPREAD",
            "recovery_style": "SEPARATE_SESSION",
            "late_evening_energy": "HIGH",
            "energy_profile": {
                "focus_preference": "EVENING",
                "morning_level": 1,
                "afternoon_level": 2,
                "evening_level": 3,
                "night_level": 2,
            },
            "bio_quiz_meta": {"completed": True},
        },
        "tasks": [],
    }
    profile, _, _, _ = _extract_profile_and_tasks_impl(payload, apply_buffer=False)
    assert profile.default_work_rhythm == "FLOW"
    assert profile.pacing_style == "EVEN_SPREAD"
    assert profile.recovery_style == "SEPARATE_SESSION"
    assert profile.late_evening_energy == "HIGH"
    assert profile.energy_profile is not None
    assert profile.energy_profile.evening_level == 3
    assert profile.bio_quiz_meta["completed"] is True


def test_compute_solver_weights_applies_work_rhythm_and_habit_glossary():
    from smartschedule.api.v3_services import compute_solver_weights

    profile = _default_profile(default_work_rhythm="FLOW", buffer_mode="NONE")
    task = Task(
        task_id="T_RHYTHM",
        title="Nghiên cứu sâu",
        duration_min=120,
        deadline_day="Wednesday",
        deadline_time="23:59",
        priority=4,
    )
    weights = compute_solver_weights(profile, [task])
    t_row = [w for w in weights["per_task_weights"] if w["task_id"] == "T_RHYTHM"][0]
    assert t_row["max_chunk_min"] == 120
    assert t_row["min_chunk_min"] == 60

    buf_entry = [g for g in weights["weights_glossary"] if "buffer_multiplier" in g["name"]][0]
    assert "HABIT: 1.00 / 1.10 / 1.25" in buf_entry["formula"]


def test_grid_manager_wake_up_buffer_wraps_day0_midnight():
    from smartschedule.core.grid_manager import TimeGridManager

    profile = _default_profile(
        sleep_schedule=SleepSchedule(
            daily_start_time="16:00",
            daily_end_time="23:45",
            wake_up_buffer_min=30,
        )
    )
    gm = TimeGridManager(total_slots=672)
    gm.initialize_from_profile(profile)
    # 23:45 is slot 95, second 15m of wake-up buffer wraps to slot 0 (00:00-00:15) on Day 0
    assert gm.grid[95] == gm.STATE_WAKE_BUFFER
    assert gm.grid[0] == gm.STATE_WAKE_BUFFER


def test_llm_update_profile_clears_stale_hourly_levels():
    from smartschedule.api.chat.brain_executor import execute_brain_plan
    from smartschedule.nlp.chat_brain import BrainProfileSpec, ChatBrainPlan

    profile = _default_profile(
        energy_profile={
            "focus_preference": "BALANCED",
            "morning_level": 2,
            "afternoon_level": 2,
            "evening_level": 2,
            "night_level": 1,
            "hourly_levels": {8: 1, 9: 1},
        }
    )
    plan = ChatBrainPlan(
        action="UPDATE_PROFILE",
        reply_vi="Đã cập nhật buổi sáng mức cao.",
        profile_update=BrainProfileSpec(morning_level=3),
    )
    res = execute_brain_plan(
        plan=plan,
        meta={"mode": "gemini", "model": "gemini-flash"},
        profile=profile,
        tasks_raw=[],
        pinned_raw=[],
        completed_blocks={},
        algorithm="SCORED_GREEDY",
        workspace_id="test_clear_hourly_ws",
        auto_save=False,
        now_day="Monday",
        t0=0.0,
        last_task_id=None,
        finalize_fn=lambda **kw: {
            "status": "APPLIED",
            "updated_commitments": kw["profile"].model_dump(mode="json"),
        },
        past_time_checker=lambda *a, **k: None,
        disruption_handler=None,
        payload={"prompt": "Sáng tôi tỉnh táo hơn"},
    )
    ep_after = res["updated_commitments"]["energy_profile"]
    assert ep_after["morning_level"] == 3
    assert ep_after.get("hourly_levels") is None


# ---------------------------------------------------------------------------
# Commit 6: Biorhythm UI validation, XSS escaping & auto-advance timer guard
# ---------------------------------------------------------------------------


def test_biorhythm_ui_night_pct_sleep_validation_and_timer_guards():
    bio_js = (REPO_ROOT / "smartschedule" / "ui" / "js" / "render-biorhythm.js").read_text(encoding="utf-8")
    assert "nLvl === 1 ? -6 : 0" in bio_js
    assert "extraPct === 0 || ex60 <= 60" in bio_js
    assert "esc(estHabit)" in bio_js
    assert "autoAdvanceTimer" in bio_js
    assert "expectedStep" in bio_js
    assert "sTime === eTime || sMin === eMin" in bio_js
    assert "diffMin < 360 || diffMin > 16 * 60" in bio_js
    assert 'daily_start_time: "23:30"' in bio_js and "...(comm.sleep_schedule || {})" in bio_js

    wk_js = (REPO_ROOT / "smartschedule" / "ui" / "js" / "past-and-weekly-review.js").read_text(encoding="utf-8")
    assert "autoAdvanceTimer" in wk_js
    assert "expectedStep" in wk_js


# ---------------------------------------------------------------------------
# Commit 7: COGNITIVE_LOAD alpha restore, M7 calibration guard & buffer preview
# ---------------------------------------------------------------------------


def test_ui_buffer_preview_onboarding_calibration_and_input_drawer_guards():
    drawer_js = (REPO_ROOT / "smartschedule" / "ui" / "js" / "input-drawer.js").read_text(encoding="utf-8")
    assert "!(Number(state.commitments.alpha_light) > 1.0)" in drawer_js
    assert "!(Number(state.commitments.alpha_heavy) > 1.0)" in drawer_js

    app_js = (REPO_ROOT / "smartschedule" / "ui" / "app.js").read_text(encoding="utf-8")
    assert "!Number.isFinite(recLight) || !Number.isFinite(recHeavy) || recLight < 1.0 || recHeavy < 1.0" in app_js
    assert 'pushUndoSnapshot(state, "áp dụng hệ số đệm M7")' in app_js

    utils_js = (REPO_ROOT / "smartschedule" / "ui" / "js" / "utils.js").read_text(encoding="utf-8")
    assert 'mode === "NONE" || mode === "OFF" || mode === "DISABLED" || mode === "NO_BUFFER"' in utils_js
    assert 'mode === "COGNITIVE_LOAD"' in utils_js and "Math.round((raw * mult) / 15) * 15" in utils_js

    onb_js = (REPO_ROOT / "smartschedule" / "ui" / "js" / "onboarding.js").read_text(encoding="utf-8")
    assert "return diff === 0 ? 0 : diff;" in onb_js
    assert "sleepMin < 360 || sleepMin > 16 * 60" in onb_js
    assert "(×1.00)" in onb_js and "(×1.15–1.25)" in onb_js and "(×1.25–1.50)" in onb_js


# ---------------------------------------------------------------------------
# Commit 8: Hybrid NLP cyclic subtask UnboundLocalError & invalid date crash
# ---------------------------------------------------------------------------


def test_cyclic_subtasks_no_unbound_local_error():
    from datetime import datetime
    from smartschedule.nlp.hybrid_pipeline.parser import parse_task

    cyclic_bullets = (
        "Prepare capstone by Friday:\n"
        "- Step Alpha (takes 30 min)\n"
        "- Step Beta (takes 30 min)\n"
        "Step Alpha before Step Beta. Step Beta before Step Alpha."
    )
    schema2, _, meta2 = parse_task(
        cyclic_bullets,
        base_time=datetime(2026, 11, 2, 8, 0),
        enable_translation=False,
    )
    assert schema2 is not None
    assert "E_DAG_CYCLE" in meta2.get("errors", [])
    assert any("E_DAG_CYCLE" in str(s) for s in (schema2.suggestions or []))


def test_hybrid_parser_invalid_calendar_date_no_crash():
    from datetime import datetime
    from smartschedule.nlp.hybrid_pipeline.hybrid_parser import _resolve_hybrid_dates

    base_dt = datetime(2026, 11, 2, 8, 0)
    for bad_text in (
        "Write report by February 30, 2026",
        "Write report by Monday, February 30, 2026",
        "Write report by 02/31",
        "Write report by the 31st",
    ):
        # For November 2026, "the 31st" (Nov 31) is invalid too!
        _, _, errs, _ = _resolve_hybrid_dates(bad_text, base_dt)
        assert "E_DEADLINE_CONTRADICTION" in errs


# ---------------------------------------------------------------------------
# Commit 9: preserve avoid_windows, split comma FixedEvent days, and
#           include DISRUPTION_EVENT in ONE_WEEK_FIXED_EVENT_CATEGORIES
# ---------------------------------------------------------------------------


def test_split_event_days_and_disruption_event_one_week_strip():
    from smartschedule.api.chat.lifecycle_intents import _split_event_days, _event_score
    from smartschedule.core.cross_week_adapter import (
        ONE_WEEK_FIXED_EVENT_CATEGORIES,
        adapt_preferences_for_next_week,
    )
    from smartschedule.core.models import FixedEvent

    days = _split_event_days("Monday, Wednesday, Friday")
    assert days == ["Monday", "Wednesday", "Friday"]
    score_wed = _event_score("hoc toan thu tu", "Toan Cao Cap", "Monday, Wednesday, Friday", "Wednesday")
    score_tue = _event_score("hoc toan thu ba", "Toan Cao Cap", "Monday, Wednesday, Friday", "Tuesday")
    assert score_wed > score_tue

    assert "DISRUPTION_EVENT" in ONE_WEEK_FIXED_EVENT_CATEGORIES
    prof = _default_profile(
        fixed_events=[
            FixedEvent(
                event_id="FE_KEEP",
                title="Lớp cố định",
                day_of_week="Monday",
                start_time="08:00",
                end_time="10:00",
                category="ACADEMIC_CLASS",
            ),
            FixedEvent(
                event_id="FE_DROP",
                title="Sự cố mất điện",
                day_of_week="Tuesday",
                start_time="14:00",
                end_time="16:00",
                category="DISRUPTION_EVENT",
            ),
        ]
    )
    res = adapt_preferences_for_next_week(prof, [], [])
    kept_ids = [fe.event_id for fe in res["adapted_profile"].fixed_events]
    assert "FE_KEEP" in kept_ids
    assert "FE_DROP" not in kept_ids

    src_edit = (REPO_ROOT / "smartschedule" / "api" / "chat" / "schedule_edit_handler.py").read_text(encoding="utf-8")
    assert 'if hk == "preferred_window" and hv in (upd.get("avoid_windows") or []):' in src_edit


# ---------------------------------------------------------------------------
# Commit 10: Sanitize fixed_events_to_add & target_ids, strip JSON fences,
#            and pass DeepSeek key override thread-safely
# ---------------------------------------------------------------------------


def test_chat_brain_sanitizes_fixed_events_and_target_ids():
    from smartschedule.nlp.chat_brain import _sanitize_plan_payload_dict

    cleaned = _sanitize_plan_payload_dict(
        {
            "action": "ADD_FIXED_EVENT",
            "fixed_events_to_add": {
                "title": "Lịch học Toán",
                "day_of_week": "Thứ 3",
                "start_time": "7h30",
                "end_time": "9h",
                "category": "class",
            },
            "delete_target": {
                "target_type": "EVENT",
                "target_ids": "FE_1",
            },
        }
    )
    assert isinstance(cleaned["fixed_events_to_add"], list)
    assert cleaned["fixed_events_to_add"][0]["day_of_week"] == ["Tuesday"]
    assert cleaned["fixed_events_to_add"][0]["start_time"] == "07:30"
    assert cleaned["delete_target"]["target_type"] == "FIXED_EVENT"
    assert cleaned["delete_target"]["target_ids"] == ["FE_1"]


def test_deepseek_api_key_override_threadsafe_and_context_router_fences():
    import os
    from smartschedule.nlp import llm_providers

    os.environ.pop("DEEPSEEK_API_KEY", None)
    assert llm_providers.is_provider_configured("deepseek") is False
    assert llm_providers.is_provider_configured("deepseek", api_key_override="sk-threadsafe-test") is True
    assert "DEEPSEEK_API_KEY" not in os.environ

    src_router = (REPO_ROOT / "smartschedule" / "nlp" / "context_router.py").read_text(encoding="utf-8")
    assert 'raw_txt.startswith("```")' in src_router
    assert 'ChatContextExtractionSchema.model_validate_json(raw_txt)' in src_router


# ---------------------------------------------------------------------------
# Commit 11: Ordinal BYDAY in ICS parsers & UTC -> VN_TZ conversion
# ---------------------------------------------------------------------------


def test_ordinal_byday_ics_and_utc_vntz_day_resolution():
    from smartschedule.core.ics_importer import _extract_bydays
    from smartschedule.api.v3_services import parse_ics_content
    from smartschedule.nlp.clause_condenser import _resolve_now_weekday
    from smartschedule.nlp.parser_controller import _resolve_now_day
    from smartschedule.api.chat.disruption_chat import _resolve_immediate_now_window

    assert _extract_bydays("FREQ=MONTHLY;BYDAY=1MO,-1FR") == ["Monday", "Friday"]

    ics_sample = "\r\n".join(
        [
            "BEGIN:VCALENDAR",
            "BEGIN:VEVENT",
            "SUMMARY:Monthly Lab",
            "DTSTART:20261103T080000",
            "DTEND:20261103T100000",
            "RRULE:FREQ=MONTHLY;BYDAY=2TU,4TH",
            "END:VEVENT",
            "END:VCALENDAR",
        ]
    )
    parsed = parse_ics_content(ics_sample)
    assert parsed["fixed_events"]
    assert parsed["fixed_events"][0]["day_of_week"] == ["Tuesday", "Thursday"]

    # 2026-11-02T20:00:00Z is Monday 20:00 UTC == Tuesday 03:00+07:00 in VN_TZ!
    utc_iso = "2026-11-02T20:00:00Z"
    prof_utc = _default_profile(now=utc_iso)
    assert _resolve_now_weekday(prof_utc) == "Tuesday"
    assert _resolve_now_day(utc_iso) == "Tuesday"
    d_en, s_hm, e_hm = _resolve_immediate_now_window("ngay bay gio ban 30 phut", prof_utc)
    assert d_en == "Tuesday"
    assert s_hm == "03:00"
    assert e_hm == "03:30"


# ---------------------------------------------------------------------------
# Commit 12: quick-add-task weekday map, api.js single-read body, preference_shifts,
#            glossary focus restore, and stale habit pins pruning
# ---------------------------------------------------------------------------


def test_commit12_ui_contracts():
    qat = (REPO_ROOT / "smartschedule" / "ui" / "js" / "quick-add-task.js").read_text(encoding="utf-8")
    for full_day in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"):
        assert f'return "{full_day}"' in qat
    assert 'return "Mon"' not in qat

    chat_js = (REPO_ROOT / "smartschedule" / "ui" / "js" / "chat-assistant.js").read_text(encoding="utf-8")
    assert "s.message_vi || s.reason_vi || s.shift" in chat_js
    assert "if (shiftText)" in chat_js

    api_js = (REPO_ROOT / "smartschedule" / "ui" / "js" / "api.js").read_text(encoding="utf-8")
    assert "const rawText = await res.text();" in api_js
    assert "res.json()" not in api_js

    bench_js = (REPO_ROOT / "smartschedule" / "ui" / "js" / "render-benchmark.js").read_text(encoding="utf-8")
    weights_js = (REPO_ROOT / "smartschedule" / "ui" / "js" / "render-weights.js").read_text(encoding="utf-8")
    assert "nextInp.setSelectionRange(start, end)" in bench_js
    assert "nextInp.setSelectionRange(start, end)" in weights_js

    app_js = (REPO_ROOT / "smartschedule" / "ui" / "app.js").read_text(encoding="utf-8")
    assert "habitFreqMap" in app_js and "Number(hMatch[2]) > freq" in app_js
