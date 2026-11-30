"""
Regression tests for UI - fix:
  1. Collapsible 'Chưa xếp được' strip (matching 'Những việc quá hạn').
  2. Uniform compact height for unplaced tray cards in Manual Workbench.
  3. Hidden context menu `.wb-context-menu[hidden]` rule preventing lingering right-half horizontal bar.
  4. Pin/Highlight lock preservation:
     - Highlighted blocks never silently dropped or moved when dropped/repacked past old deadlines.
     - Non-overlapping unhighlighted blocks stay calmly in place when dropping a block into a free slot.
     - Solver (`ergonomic_engine`) does not duplicate or shift pinned tasks when chunk_index or adaptive splits differ.
"""

from pathlib import Path
from fastapi.testclient import TestClient

from smartschedule.api.app import app
from smartschedule.core.controller import ScheduleController
from smartschedule.core.models import CommitmentsProfile, FixedEvent, ScheduleBlock, SleepSchedule, Task


REPO_ROOT = Path(__file__).resolve().parents[2]
UI_DIR = REPO_ROOT / "smartschedule" / "ui"
client = TestClient(app)


def test_unplaced_strip_is_collapsible_like_past_due():
    state_js = (UI_DIR / "js" / "state.js").read_text(encoding="utf-8")
    render_cal = (UI_DIR / "js" / "render-calendar.js").read_text(encoding="utf-8")
    cal_css = (UI_DIR / "css" / "calendar.css").read_text(encoding="utf-8")

    assert "unplacedExpanded: false" in state_js
    assert 'id="btnToggleUnplaced"' in render_cal
    assert "unplaced-collapsible-strip" in render_cal
    assert "state.unplacedExpanded = !state.unplacedExpanded" in render_cal
    assert ".unplaced-collapsible-strip.is-collapsed" in cal_css
    assert ".unplaced-collapsible-strip:not(.is-collapsed) .past-due-chevron" in cal_css


def test_manual_workbench_tray_cards_uniform_compact_and_context_menu_hidden():
    wb_js = (UI_DIR / "js" / "chat-options-workbench.js").read_text(encoding="utf-8")
    wb_css = (UI_DIR / "css" / "workbench.css").read_text(encoding="utf-8")

    # Tray cards must NOT use proportional variable min-height inline style
    assert "style=\"min-height:${propHeight}px;\"" not in wb_js
    assert "height: 54px;" in wb_css
    assert "min-height: 54px;" in wb_css

    # Floating context menu must have explicit [hidden] display:none !important so no empty bar lingers
    assert ".wb-context-menu[hidden]" in wb_css
    assert "display: none !important;" in wb_css
    assert 'menu.style.left = ""' in wb_js
    assert 'menu.style.top = ""' in wb_js


def test_workbench_drop_preserves_highlighted_past_deadline_and_non_colliding_blocks():
    commitments = {
        "student_id": "STU_PIN_TEST",
        "planning_week_start": "2026-11-02T00:00:00+07:00",
        "now": "2026-11-02T08:00:00+07:00",
        "horizon_days": 7,
        "sleep_schedule": {"daily_start_time": "23:00", "daily_end_time": "06:30", "is_hard_lock": True},
        "fixed_events": [
            {
                "event_id": "CLS_1",
                "title": "Toán cao cấp",
                "day_of_week": "Monday",
                "start_time": "09:00",
                "end_time": "11:00",
                "category": "ACADEMIC_CLASS",
            }
        ],
        "focus_preference": "BALANCED",
        "buffer_mode": "COGNITIVE_LOAD",
    }

    # Block 1 is highlighted on Thursday 14:00-15:00 even though its old deadline_day was Tuesday!
    pinned_past_dl = {
        "block_id": "BLK_PINNED_THU",
        "task_id": "T_PINNED",
        "title": "Bài tập đã ghim Thứ 5",
        "day": "Thursday",
        "start_time": "14:00",
        "end_time": "15:00",
        "start_slot": 3 * 96 + 56,
        "end_slot": 3 * 96 + 60,
        "duration_min": 60,
        "category": "ASSIGNMENT",
        "priority": 2,
        "cognitive_load": 2,
        "deadline_day": "Tuesday",
        "deadline_time": "23:59",
        "state": "PINNED",
    }
    # Block 2 is UNHIGHLIGHTED on Wednesday 10:00-11:00 (does NOT overlap our Monday 14:00 drop)
    unrelated_unpinned = {
        "block_id": "BLK_UNREL_WED",
        "task_id": "T_UNREL",
        "title": "Đọc sách Thứ 4",
        "day": "Wednesday",
        "start_time": "10:00",
        "end_time": "11:00",
        "start_slot": 2 * 96 + 40,
        "end_slot": 2 * 96 + 44,
        "duration_min": 60,
        "category": "SELF_STUDY",
        "priority": 3,
        "cognitive_load": 1,
        "state": "ACCEPTED",
    }
    tray_cell = {
        "cell_id": "CELL_NEW_MON",
        "task_id": "T_NEW_MON",
        "title": "Ôn Lý thuyết",
        "duration_min": 60,
        "category": "ASSIGNMENT",
        "priority": 2,
        "cognitive_load": 2,
    }

    res = client.post(
        "/api/workbench/drop-place",
        json={
            "commitments": commitments,
            "scheduled_blocks": [pinned_past_dl, unrelated_unpinned],
            "tray_cells": [tray_cell],
            "highlighted_ids": ["BLK_PINNED_THU"],
            "source_type": "TRAY",
            "item_id": "CELL_NEW_MON",
            "day": "Monday",
            "start_time": "14:00",
        },
    ).json()

    assert res["ok"] is True
    assert res["tray_cells"] == []
    by_id = {b["block_id"]: b for b in res["scheduled_blocks"]}

    # Pinned block must NOT be moved or dropped even though its old deadline_day was Tuesday
    assert "BLK_PINNED_THU" in by_id
    assert by_id["BLK_PINNED_THU"]["start_slot"] == 3 * 96 + 56
    assert by_id["BLK_PINNED_THU"]["end_slot"] == 3 * 96 + 60
    assert by_id["BLK_PINNED_THU"]["state"] == "PINNED"

    # Unrelated non-colliding unhighlighted block must stay calmly in its original slot
    assert "BLK_UNREL_WED" in by_id
    assert by_id["BLK_UNREL_WED"]["start_slot"] == 2 * 96 + 40
    assert by_id["BLK_UNREL_WED"]["end_slot"] == 2 * 96 + 44
    assert by_id["BLK_UNREL_WED"]["state"] == "ACCEPTED"

    # Newly dropped block is at Monday 14:00 and highlighted
    new_bid = res["placed_block_id"]
    assert by_id[new_bid]["start_slot"] == 56
    assert by_id[new_bid]["end_slot"] == 60
    assert new_bid in res["highlighted_ids"]


def test_solver_does_not_duplicate_fully_pinned_splittable_task():
    profile = CommitmentsProfile(
        student_id="STU_SOLVER_PIN",
        planning_week_start="2026-11-02T00:00:00+07:00",
        now="2026-11-02T08:00:00+07:00",
        horizon_days=7,
        sleep_schedule=SleepSchedule(daily_start_time="23:00", daily_end_time="06:30", is_hard_lock=True),
        fixed_events=[
            FixedEvent(
                event_id="F1",
                title="Lớp sáng",
                day_of_week="Monday",
                start_time="08:30",
                end_time="10:30",
                category="ACADEMIC_CLASS",
            )
        ],
        buffer_mode="HABIT",
        estimate_habit=None,
    )
    # 120m splittable task (default splits into 2 chunks: 60m + 60m),
    # but user pinned a single 120m block on Tuesday 14:00-16:00 (chunk_index=1).
    t1 = Task(
        task_id="T_SPLIT_PIN",
        title="Đồ án lớn",
        duration_min=120,
        category="ASSIGNMENT",
        priority=1,
        cognitive_load=3,
        is_splittable=True,
        max_chunk_min=90,
        deadline_day="Friday",
        deadline_time="23:59",
        buffer_mode="NONE",
        buffer_multiplier=1.0,
    )
    t2 = Task(
        task_id="T_OTHER",
        title="Đọc slide",
        duration_min=60,
        category="SELF_STUDY",
        priority=3,
        cognitive_load=1,
        deadline_day="Friday",
        deadline_time="23:59",
        buffer_mode="NONE",
        buffer_multiplier=1.0,
    )
    pinned_full = ScheduleBlock(
        block_id="T_SPLIT_PIN_P1",
        task_id="T_SPLIT_PIN",
        title="Đồ án lớn",
        day="Tuesday",
        start_time="14:00",
        end_time="16:00",
        start_slot=96 + 56,
        end_slot=96 + 64,
        duration_min=120,
        chunk_index=1,
        total_chunks=1,
        priority=1,
        category="ASSIGNMENT",
        cognitive_load=3,
        state="PINNED",
    )

    out, _, _ = ScheduleController.solve_adaptive(
        profile=profile,
        tasks=[t1, t2],
        algorithm="SCORED_GREEDY",
        pinned_blocks=[pinned_full],
    )
    t1_blocks = [b for b in out.blocks if b.task_id == "T_SPLIT_PIN"]
    assert len(t1_blocks) == 1
    assert t1_blocks[0].start_slot == 96 + 56
    assert t1_blocks[0].end_slot == 96 + 64
    assert t1_blocks[0].state == "PINNED"
