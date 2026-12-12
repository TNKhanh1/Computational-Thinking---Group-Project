"""
Automated Logical & UI Contract Tests for M5_more02 (`Q1`–`Q6`):
  - Q1 & Q2: Rescheduling unconfirmed past task (`POST /api/tasks/reschedule-unconfirmed`):
      * Auto-fits into remaining future slots before deadline (splitting chunks if needed)
      * Detects deadline shortage (`DEADLINE_CONFLICT`) and offers 3 rescue options:
        `EXTEND_TO_EARLIEST_SLOT`, `FIT_PARTIAL_BEFORE_DEADLINE`, `OPEN_MANUAL_WORKBENCH`
      * Executes `EXTEND_TO_EARLIEST_SLOT` & `FIT_PARTIAL_BEFORE_DEADLINE` cleanly
  - Q3: 6-Question Biorhythm Assessment Quiz (`POST /api/biorhythm/quiz-evaluate`) -> maps to
      solver weights & returns 100% human-language summary with `%` mood bars.
  - Q3: Weekly Sunday Feeling + Behavioral Telemetry Review (`POST /api/biorhythm/weekly-review`)
      -> detects missed morning sessions + evening productivity + overrun ratio and emits readable Vietnamese conclusions.
  - Q4, Q5, Q6: Sleek Option Cards (`diff_tag_vi`), proportional Right-Tab cells, rolling 14-day window &
      rolling ISO `due` deadline inheritance (including Saturday -> next-week placement).
  - UI DOM & Asset Contracts (`#unconfirmedPastDrawer`, `#pastConfirmModal`, `#btnWeeklyBioReview`,
      `#weeklyReviewBadge`, `#weeklyBioReviewModal`, `past-and-weekly-review.js`).
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from smartschedule.api.app import app

client = TestClient(app)


def _commitments_at(now_iso: str = "2026-12-01T15:00:00+07:00", horizon_days: int = 14) -> dict:
    return {
        "planning_week_start": "2026-11-30T00:00:00+07:00",
        "now": now_iso,
        "horizon_days": horizon_days,
        "sleep_schedule": {
            "daily_start_time": "23:00",
            "daily_end_time": "06:30",
        },
        "fixed_events": [
            {
                "event_id": "CLS_TUE_AFT",
                "title": "Lớp Hệ điều hành",
                "day_of_week": "Tuesday",
                "start_time": "15:00",
                "end_time": "17:30",
                "category": "ACADEMIC_CLASS",
            },
            {
                "event_id": "DINNER_ALL",
                "title": "Ăn tối",
                "day_of_week": "ALL",
                "start_time": "18:00",
                "end_time": "19:00",
                "category": "MEAL",
            },
        ],
        "focus_preference": "BALANCED",
        "estimate_habit": "RARELY",
    }


def test_q1_q2_reschedule_unconfirmed_past_task_auto_fits_when_time_available():
    # Now is Tuesday 15:00; past unconfirmed block was Tuesday 09:00-10:30 (90m), deadline Wednesday 22:00
    past_blk = {
        "block_id": "PAST_BLK_1",
        "task_id": "TSK_OS_LAB",
        "title": "Bài lab Hệ điều hành",
        "day": "Tuesday",
        "start_slot": 96 + 36,
        "end_slot": 96 + 42,
        "start_time": "09:00",
        "end_time": "10:30",
        "duration_min": 90,
        "category": "ASSIGNMENT",
        "priority": 2,
        "cognitive_load": 3,
        "due": "2026-12-02T22:00:00+07:00",
    }
    res = client.post(
        "/api/tasks/reschedule-unconfirmed",
        json={
            "mode": "AUTO_TRY",
            "past_block": past_blk,
            "commitments": _commitments_at("2026-12-01T15:00:00+07:00"),
            "tasks": [],
            "pinned_blocks": [],
            "current_blocks": [],
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    assert body["status"] == "RESCHEDULED"
    # All newly placed blocks must be strictly in present/future (>= Tuesday 15:00 = slot 156)
    placed_blocks = [b for b in body["schedule"]["blocks"] if b["task_id"] == "TSK_OS_LAB"]
    assert len(placed_blocks) >= 1
    assert all(b["start_slot"] >= 96 + 60 for b in placed_blocks)


def test_q2_reschedule_unconfirmed_detects_deadline_shortage_and_executes_rescue():
    # Now is Tuesday 15:00; class occupies 15:00-17:30, dinner 18:00-19:00; deadline is Tuesday 18:30!
    # Only 30 minutes (17:30-18:00) are free before 18:30, while past block needs 120 minutes!
    tight_past_blk = {
        "block_id": "PAST_BLK_TIGHT",
        "task_id": "TSK_TIGHT_1",
        "title": "Báo cáo Giải thuật",
        "day": "Tuesday",
        "start_slot": 96 + 32,
        "end_slot": 96 + 40,
        "start_time": "08:00",
        "end_time": "10:00",
        "duration_min": 120,
        "category": "ASSIGNMENT",
        "priority": 1,
        "cognitive_load": 3,
        "due": "2026-12-01T18:30:00+07:00",
    }

    conflict = client.post(
        "/api/tasks/reschedule-unconfirmed",
        json={
            "mode": "AUTO_TRY",
            "past_block": tight_past_blk,
            "commitments": _commitments_at("2026-12-01T15:00:00+07:00"),
            "tasks": [],
            "pinned_blocks": [],
            "current_blocks": [],
        },
    ).json()
    assert conflict["ok"] is False
    assert conflict["status"] == "DEADLINE_CONFLICT"
    assert conflict["available_before_deadline_min"] == 30
    codes = [o["code"] for o in conflict["rescue_options"]]
    assert "EXTEND_TO_EARLIEST_SLOT" in codes
    assert "FIT_PARTIAL_BEFORE_DEADLINE" in codes
    assert "OPEN_MANUAL_WORKBENCH" in codes

    # Rescue Option 1: Extend deadline to earliest fit slot -> succeeds with full 120m
    ext_res = client.post(
        "/api/tasks/reschedule-unconfirmed",
        json={
            "mode": "EXTEND_TO_EARLIEST_SLOT",
            "past_block": tight_past_blk,
            "commitments": _commitments_at("2026-12-01T15:00:00+07:00"),
            "tasks": [],
            "pinned_blocks": [],
            "current_blocks": [],
        },
    ).json()
    assert ext_res["ok"] is True
    assert ext_res["status"] == "RESCHEDULED"
    assert sum(b["duration_min"] for b in ext_res["schedule"]["blocks"] if b["task_id"] == "TSK_TIGHT_1") == 120

    # Rescue Option 2: Fit partial 30m before original 18:30 deadline
    part_res = client.post(
        "/api/tasks/reschedule-unconfirmed",
        json={
            "mode": "FIT_PARTIAL_BEFORE_DEADLINE",
            "past_block": tight_past_blk,
            "commitments": _commitments_at("2026-12-01T15:00:00+07:00"),
            "tasks": [],
            "pinned_blocks": [],
            "current_blocks": [],
        },
    ).json()
    assert part_res["ok"] is True
    assert part_res["scheduled_duration_min"] == 30


def test_q3_biorhythm_6_question_quiz_and_human_language_summary():
    res = client.post(
        "/api/biorhythm/quiz-evaluate",
        json={
            "commitments": _commitments_at(),
            "answers": {
                "q1_peak_window": "EVENING",
                "q2_focus_stamina": "FLOW",
                "q3_estimate_habit": "OFTEN",
                "q4_post_class_recovery": "MODERATE_BREAK",
                "q5_pacing_style": "EARLY_FINISH",
                "q6_late_evening_energy": "HIGH",
            },
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    upd = body["updated_commitments"]
    assert upd["focus_preference"] == "EVENING"
    assert upd["energy_profile"]["evening_level"] == 3
    assert upd["estimate_habit"] == "OFTEN"
    assert upd["default_work_rhythm"] == "FLOW"

    summary = body["human_summary"]
    assert "Buổi tối" in summary["headline_vi"]
    assert len(summary["period_mood_bars"]) == 4
    assert len(summary["cards"]) == 6
    assert any("1 tiếng 30 phút" in c["value_vi"] for c in summary["cards"])


def test_q3_weekly_sunday_biorhythm_review_combines_missed_logs_and_feelings():
    res = client.post(
        "/api/biorhythm/weekly-review",
        json={
            "workspace_id": "test_wk_bio_review",
            "commitments": _commitments_at(),
            "feelings": {
                "f1_best_window": "EVENING",
                "f2_density_feel": "TOO_DENSE",
                "f3_session_feel": "TOO_LONG",
                "f4_buffer_feel": "TOO_TIGHT",
            },
            "incomplete_past_logs": [
                {"block_id": "M1", "start_time": "07:30", "period": "MORNING", "duration_min": 60},
                {"block_id": "M2", "start_time": "09:00", "period": "MORNING", "duration_min": 60},
            ],
            "completed_history": [
                {"block_id": "D1", "start_time": "20:00", "planned_min": 60, "actual_min": 80},
            ],
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    joined_text = " ".join(body["conclusions_vi"])
    assert "buổi sáng" in joined_text.lower()
    assert "buổi tối" in joined_text.lower()
    assert body["updated_commitments"]["energy_profile"]["evening_level"] == 3
    assert body["updated_commitments"]["alpha_heavy"] > 1.15


def test_q4_q6_sleek_options_and_saturday_rolling_next_week_deadline_and_drop():
    from smartschedule.api.chat.schedule_options import build_workbench_seed_tray_cells
    from smartschedule.core.models import CommitmentsProfile

    # Simulate Saturday 2026-12-05 10:00 -> rolling seed tray cell deadline must extend into next week (not stuck on Sunday Dec 6!)
    sat_comm = _commitments_at("2026-12-05T10:00:00+07:00", horizon_days=14)
    sat_prof = CommitmentsProfile.model_validate(sat_comm)
    seed_tray = build_workbench_seed_tray_cells(
        baseline_tasks_raw=[],
        candidate_tasks_raw=[{"task_id": "T_ML_1", "title": "Tự học Machine Learning", "duration_min": 90}],
        mutated_task_id="T_ML_1",
        candidate_profile=sat_prof,
    )
    seed_cell = seed_tray[0]
    # Saturday Dec 5 + 7 days -> due date must extend well past Sunday 2026-12-06!
    assert seed_cell["due"] is not None
    assert seed_cell["due"][:10] > "2026-12-06"

    chat_res = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Thêm tự học Machine Learning trong 90 phút hạn 22h thứ 4 tuần sau",
            "mode_hint": "ADD_TASK",
            "commitments": sat_comm,
            "tasks": [],
            "pinned_blocks": [],
            "propose_options": True,
        },
    ).json()
    assert chat_res["status"] == "PROPOSED_OPTIONS"
    opt1 = chat_res["proposal_bundle"]["options"][0]
    assert "diff_tag_vi" in opt1 and len(opt1["diff_tag_vi"]) > 5

    # Drop that cell onto Next Wednesday (day index 9 -> 'Next Wednesday' 14:00) in Manual Workbench (`Q6`)
    drop_next_wk = client.post(
        "/api/workbench/drop-place",
        json={
            "commitments": sat_comm,
            "scheduled_blocks": [],
            "tray_cells": [seed_cell],
            "highlighted_ids": [],
            "source_type": "TRAY",
            "item_id": seed_cell["cell_id"],
            "day": "Next Wednesday",
            "start_time": "14:00",
        },
    ).json()
    assert drop_next_wk["ok"] is True
    placed = drop_next_wk["scheduled_blocks"][0]
    assert placed["start_slot"] >= 7 * 96  # Placed cleanly in Week 2!


def test_m5_more02_ui_dom_and_module_contracts():
    html = client.get("/").text
    assert 'id="btnWeeklyBioReview"' in html
    assert 'id="weeklyReviewBadge"' in html
    assert 'id="unconfirmedPastDrawer"' in html
    assert 'id="pastConfirmModal"' in html
    assert 'id="weeklyBioReviewModal"' in html
    assert 'id="bioQuizSpotlightModal"' in html

    js_list = client.get("/js/render-list.js")
    assert js_list.status_code == 200
    assert 'data-list-cat-tab="tasks"' in js_list.text
    assert 'data-list-cat-tab="habits"' in js_list.text
    assert 'data-list-cat-tab="fixed"' in js_list.text

    js_past = client.get("/js/past-and-weekly-review.js")
    assert js_past.status_code == 200
    assert "harvestUnconfirmedPastBlocks" in js_past.text
    assert "syncSundayWeeklyNotification" in js_past.text

    js_bio = client.get("/js/render-biorhythm.js")
    assert js_bio.status_code == 200
    assert "BIO_QUIZ_QUESTIONS" in js_bio.text
    assert "btnBioSkipQuizToEnd" in js_bio.text
