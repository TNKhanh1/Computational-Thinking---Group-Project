"""
Regression tests for Weekly Calendar block visibility parity with Task List.

Guards against:
  1. Comparing string `ScheduleBlock.day` against integer day index `d` (`blk.day === d` /
     `pb.day === d`) inside `render-calendar.js` when computing `visibleOccupiedRanges`,
     which omitted scheduled blocks during sleep-trimmed hours and clipped them from the grid.
  2. Silently hiding scheduled blocks placed on days outside the active calendar window
     without auto-focusing or rendering `#calendarOffscreenBlocksBanner`.
  3. Confirming `/api/plan` produces string `day` and integer `start_slot`/`end_slot` for both
     00:00-01:00 blocks under 01:00-08:00 sleep and Week 2 (`Next Monday`) blocks.
"""

from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient

from smartschedule.api.app import app


REPO_ROOT = Path(__file__).resolve().parents[2]
UI_DIR = REPO_ROOT / "smartschedule" / "ui"
client = TestClient(app)


def test_render_calendar_uses_slot_day_index_not_string_day_equality():
    cal_js = (UI_DIR / "js" / "render-calendar.js").read_text(encoding="utf-8")

    # Never compare string blk.day / pb.day to integer day index d
    assert "blk.day === d" not in cal_js
    assert "pb.day === d" not in cal_js

    # Must match both currentSchedule/overloadPreview blocks and pastBlocks via slot-range clamping
    assert "dayStartSlot = d * 96" in cal_js
    assert "dayEndSlot = (d + 1) * 96" in cal_js
    assert "for (const blk of [...blocks, ...pastBlocks])" in cal_js
    assert "const maxBlockDay = blocks.reduce(" in cal_js


def test_render_calendar_exposes_offscreen_blocks_banner_and_jump():
    cal_js = (UI_DIR / "js" / "render-calendar.js").read_text(encoding="utf-8")

    assert 'id="calendarOffscreenBlocksBanner"' in cal_js
    assert 'id="btnJumpToOffscreenBlocks"' in cal_js
    assert 'container.querySelector("#btnJumpToOffscreenBlocks")?.addEventListener("click"' in cal_js


def test_app_auto_focuses_calendar_viewport_across_task_mutation_flows():
    app_js = (UI_DIR / "app.js").read_text(encoding="utf-8")

    assert "function ensureCalendarShowsBlocks(" in app_js

    # Must be wired across chat, option accept, workbench save, quick add/edit, and attachments
    assert app_js.count("ensureCalendarShowsBlocks(") >= 8

    # Must stay clean of forbidden dense-warning or removed chip-list markers
    for forbidden in ("Cảnh báo lịch trình dày đặc", "Khá dày", "user-dense-dot", "is-dense-day", "dayChipsHtml"):
        assert forbidden not in app_js


def test_api_plan_blocks_for_early_post_midnight_and_next_week_slots():
    # 1. Task placed between 00:00 and 01:00 when sleep is 01:00-08:00
    res_midnight = client.post(
        "/api/plan",
        json={
            "commitments": {
                "student_id": "STU_VIS_1",
                "planning_week_start": "2026-11-02T00:00:00+07:00",
                "now": "2026-11-02T00:00:00+07:00",
                "horizon_days": 7,
                "sleep_schedule": {"daily_start_time": "01:00", "daily_end_time": "08:00", "is_hard_lock": True},
                "fixed_events": [],
                "buffer_mode": "HABIT",
                "estimate_habit": None,
            },
            "tasks": [
                {
                    "task_id": "T_MIDNIGHT",
                    "title": "Đọc tài liệu đêm",
                    "duration_min": 45,
                    "deadline_day": "Monday",
                    "deadline_time": "01:00",
                    "priority": 5,
                    "category": "READING",
                    "buffer_mode": "NONE",
                    "buffer_multiplier": 1.0,
                }
            ],
            "algorithm": "SCORED_GREEDY",
            "pinned_blocks": [],
        },
    )
    assert res_midnight.status_code == 200
    body_mid = res_midnight.json()
    blocks_mid = body_mid.get("blocks") or []
    assert len(blocks_mid) == 1
    blk_mid = blocks_mid[0]
    assert isinstance(blk_mid["day"], str) and blk_mid["day"] == "Monday"
    assert isinstance(blk_mid["start_slot"], int)
    assert 0 <= blk_mid["start_slot"] % 96 < 4

    # 2. Task placed in Week 2 (Next Monday) with horizon_days=14
    res_w2 = client.post(
        "/api/plan",
        json={
            "commitments": {
                "student_id": "STU_VIS_2",
                "planning_week_start": "2026-11-02T00:00:00+07:00",
                "now": "2026-11-02T08:00:00+07:00",
                "horizon_days": 14,
                "sleep_schedule": {"daily_start_time": "23:30", "daily_end_time": "06:30", "is_hard_lock": True},
                "fixed_events": [],
                "buffer_mode": "HABIT",
                "estimate_habit": None,
            },
            "tasks": [
                {
                    "task_id": "T_WEEK2",
                    "title": "Nộp đồ án tuần sau",
                    "duration_min": 60,
                    "start_after": "Next Monday 09:00",
                    "deadline_day": "Next Monday",
                    "deadline_time": "23:59",
                    "priority": 4,
                    "category": "PROJECT",
                    "buffer_mode": "NONE",
                    "buffer_multiplier": 1.0,
                }
            ],
            "algorithm": "SCORED_GREEDY",
            "pinned_blocks": [],
        },
    )
    assert res_w2.status_code == 200
    body_w2 = res_w2.json()
    blocks_w2 = body_w2.get("blocks") or []
    assert len(blocks_w2) == 1
    blk_w2 = blocks_w2[0]
    assert isinstance(blk_w2["day"], str) and blk_w2["day"].startswith("Next ")
    assert blk_w2["start_slot"] // 96 >= 7
