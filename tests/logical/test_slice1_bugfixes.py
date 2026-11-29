"""
Regression Tests for Slice 1 Bug Fixes (B6, B7, U1, U2, U5) from M4_Verification_Notes.md.
"""

from __future__ import annotations

from smartschedule.api.chat.disruption_chat import handle_disruption_chat_turn
from smartschedule.api.chat.edge_cases import analyze_schedule_edge_cases
from smartschedule.api.chat.handlers import process_chat_turn
from smartschedule.core.controller import ScheduleController
from smartschedule.core.models import CommitmentsProfile, FixedEvent, ScheduleOutput, ScheduleSummary, SleepSchedule, Task
from smartschedule.nlp.doc_attachment_parser import parse_document_constraint_digest


def test_b6_default_alpha_after_roundtrip_does_not_block_profile_calibration():
    profile = CommitmentsProfile(
        student_id="B6_TEST",
        planning_week_start="2026-11-02T00:00:00+07:00",
        sleep_schedule=SleepSchedule(daily_start_time="23:30", daily_end_time="06:30"),
        buffer_mode="COGNITIVE_LOAD",
        alpha_light=1.40,
        alpha_heavy=1.55,
    )
    # Simulate SQLite/JSON roundtrip (`model_dump` -> `model_validate`) which populates model_fields_set
    raw_task = Task(
        task_id="T_ROUNDTRIP",
        title="Default Alpha Task",
        duration_min=60,
        cognitive_load=3,
        buffer_mode="COGNITIVE_LOAD",
    ).model_dump()
    task_roundtrip = Task.model_validate(raw_task)

    buffered = ScheduleController.apply_estimate_buffer(profile, [task_roundtrip])
    assert buffered[0].alpha_heavy == 1.55

    # Explicit custom alpha from CrossWeekPreferenceAdapter must still be preserved
    custom_task = Task.model_validate(
        {
            **raw_task,
            "task_id": "T_CUSTOM",
            "alpha_light": 1.12,
            "alpha_heavy": 1.48,
        }
    )
    buffered_custom = ScheduleController.apply_estimate_buffer(profile, [custom_task])
    assert buffered_custom[0].alpha_heavy == 1.48


def test_b7_doc_parser_ignores_presentation_minutes_and_rejects_corrupt_pdf():
    md = (
        "# Part 1: Build Graph Solver\n"
        "Implement solver and prepare a 10-minute presentation + thuyết trình 10 phút + 5 phút hỏi đáp.\n"
    )
    digest = parse_document_constraint_digest("lab.md", md)
    assert digest["milestones"][0]["estimated_min"] >= 60

    corrupt_pdf = b"%PDF-1.4\n\x00\x01\x02\xff\xfe\xfd\x80\x99\xaa\xbb\xcc\xdd\xee\n%%EOF"
    corrupt_digest = parse_document_constraint_digest("corrupt.pdf", corrupt_pdf)
    assert corrupt_digest["extracted_text"] == ""
    assert corrupt_digest["milestones"] == []
    assert corrupt_digest["suggested_total_min"] == 0


def test_u1_u2_u5_disruption_chat_preserves_solver_reads_current_schedule_and_formats_overload():
    profile = CommitmentsProfile(
        student_id="U_FIX",
        planning_week_start="2026-11-02T00:00:00+07:00",
        now="2026-11-02T07:00:00+07:00",
        sleep_schedule=SleepSchedule(daily_start_time="23:30", daily_end_time="06:30"),
        fixed_events=[
            FixedEvent(
                event_id="BUSY_ALL",
                title="Full Day Studio",
                day_of_week=["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
                start_time="07:00",
                end_time="22:00",
                category="ACADEMIC_CLASS",
            )
        ],
    )
    tasks_raw = [
        {"task_id": "T_OVER", "title": "Heavy Exam Prep", "duration_min": 360, "deadline_day": "Tuesday", "priority": 5}
    ]
    res = handle_disruption_chat_turn(
        {
            "prompt": "Thứ Hai từ 22:00 đến 23:00 họp nhóm đột xuất",
            "commitments": profile.model_dump(mode="json"),
            "tasks": tasks_raw,
            "algorithm": "SCORED_GREEDY",
            "auto_save": False,
        }
    )
    assert res["thinking_summary"]["selected_algorithm"] in ScheduleController.SOLVER_REGISTRY
    assert res["thinking_summary"]["repair_engine"] == "LOCAL_INSERTION"
    if res["edge_case"] is not None:
        assert res["edge_case"]["type"] == "DEADLOCK"
        assert isinstance(res["edge_case"].get("suggestions"), list)


def test_sunday_next_week_and_tomorrow_chat_add_task_no_deadlock():
    sunday_profile = CommitmentsProfile(
        student_id="SUN_USER",
        planning_week_start="2026-11-23T00:00:00+07:00",
        now="2026-11-29T10:45:00+07:00",
        sleep_schedule=SleepSchedule(daily_start_time="23:30", daily_end_time="06:30"),
        horizon_days=7,
    )
    comm_dict = sunday_profile.model_dump(mode="json")

    for prompt, expected_day in (
        ("Làm bài tập Giải tích 60 phút trước t2 tuần sau", "Next Monday"),
        ("Ôn CTDL 60 phút trước t3 tuần tới", "Next Tuesday"),
        ("Viết báo cáo 60 phút trước ngày mai", "Next Monday"),
        ("Đọc tài liệu 45 phút trước thứ 4", "Next Wednesday"),
    ):
        res = process_chat_turn(
            {
                "prompt": prompt,
                "commitments": comm_dict,
                "tasks": [],
                "auto_save": False,
            }
        )
        assert res["status"] == "APPLIED", prompt
        assert res["edge_case"] is None, f"Unexpected edge_case for {prompt}: {res.get('edge_case')}"
        assert res["schedule"]["unplaced_tasks"] == [], prompt
        assert res["updated_tasks"][-1]["deadline_day"] == expected_day, prompt
        assert res["updated_commitments"]["horizon_days"] == 14, prompt


def test_past_time_add_task_and_adjust_deadline_rejected_instead_of_deadlock():
    sunday_profile = CommitmentsProfile(
        student_id="SUN_PAST",
        planning_week_start="2026-11-23T00:00:00+07:00",
        now="2026-11-29T11:22:00+07:00",
        sleep_schedule=SleepSchedule(daily_start_time="23:30", daily_end_time="06:30"),
        horizon_days=7,
    )
    comm_dict = sunday_profile.model_dump(mode="json")

    # 1. Past explicit window
    res_past_win = process_chat_turn(
        {
            "prompt": "Tập gym nay từ 8h đến 9h",
            "commitments": comm_dict,
            "tasks": [],
            "auto_save": False,
        }
    )
    assert res_past_win["status"] == "NEEDS_CLARIFICATION"
    assert res_past_win.get("conflict") == "TIME_IN_PAST"
    assert res_past_win["updated_tasks"] == []
    assert res_past_win.get("edge_case") is None
    assert "đã qua" in res_past_win["reply_vi"]
    assert len(res_past_win.get("quick_chips") or []) >= 2

    # 2. Follow-up from pending_draft moves cleanly to tomorrow
    res_followup = process_chat_turn(
        {
            "prompt": "ngày mai từ 08:00 đến 09:00",
            "pending_draft": res_past_win["pending_draft"],
            "commitments": comm_dict,
            "tasks": [],
            "auto_save": False,
        }
    )
    assert res_followup["status"] == "APPLIED"
    assert res_followup.get("edge_case") is None
    assert len(res_followup["updated_tasks"]) == 1
    assert res_followup["updated_tasks"][0]["deadline_day"] == "Next Monday"

    # 3. Partially-passed explicit window (11:00 - 12:00 when now is 11:22)
    res_partial = process_chat_turn(
        {
            "prompt": "Tập gym nay từ 11h đến 12h",
            "commitments": comm_dict,
            "tasks": [],
            "auto_save": False,
        }
    )
    assert res_partial["status"] == "NEEDS_CLARIFICATION"
    assert res_partial.get("conflict") == "TIME_IN_PAST"
    assert res_partial["updated_tasks"] == []

    # 4. Past deadline today
    res_past_dl = process_chat_turn(
        {
            "prompt": "Tập gym hôm nay 60 phút trước 10h",
            "commitments": comm_dict,
            "tasks": [],
            "auto_save": False,
        }
    )
    assert res_past_dl["status"] == "NEEDS_CLARIFICATION"
    assert res_past_dl.get("conflict") == "TIME_IN_PAST"
    assert res_past_dl["updated_tasks"] == []

    # 5. ADJUST_DEADLINE to a past hour today rejects and preserves original task
    existing_task = Task(
        task_id="T_GYM_1",
        title="Tập gym",
        duration_min=60,
        deadline_day="Sunday",
        deadline_time="20:00",
        priority=3,
    ).model_dump(mode="json")
    res_adj = process_chat_turn(
        {
            "prompt": "Đổi hạn Tập gym sang 09:00 hôm nay",
            "commitments": comm_dict,
            "tasks": [existing_task],
            "last_task_id": "T_GYM_1",
            "auto_save": False,
        }
    )
    assert res_adj["status"] == "NEEDS_CLARIFICATION"
    assert res_adj.get("conflict") == "TIME_IN_PAST"
    assert res_adj["updated_tasks"][0]["deadline_time"] == "20:00"

    # 6. Direct analyze_schedule_edge_cases emits PAST_TIME (not DEADLOCK) for passed tasks
    past_task = Task(
        task_id="T_OLD",
        title="Tập gym cũ",
        duration_min=60,
        deadline_day="Sunday",
        deadline_time="09:00",
        priority=3,
    )
    fake_out = ScheduleOutput(
        status="PARTIAL_OVERLOAD",
        solver_used="SCORED_GREEDY",
        execution_time_ms=1.0,
        summary=ScheduleSummary(
            total_tasks_requested=1,
            tasks_placed=0,
            tasks_unplaced=1,
        ),
        blocks=[],
        unplaced_tasks=[{"task_id": "T_OLD", "title": "Tập gym cũ", "duration_min": 60, "reason_code": "NO_SLOT"}],
    )
    edge = analyze_schedule_edge_cases(sunday_profile, fake_out, [past_task])
    assert edge is not None
    assert edge["type"] == "PAST_TIME"
