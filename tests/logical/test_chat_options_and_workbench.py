"""
Automated Logical & UI Contract Tests for M5_more01:
  - Q1: 1-3 Schedule Proposal Option Cards + Preview before commit (incl. explicit clock-locked tasks)
  - Regenerate 1-3 non-overlapping options with 0 extra LLM calls
  - Q2 & Q3: Manual 2/3 + 1/3 Split Workbench drop placement:
      * Tray -> Calendar auto-enables Highlight Lock
      * Collision with Sleep / FixedEvent / Highlighted block -> blocked + exact target metadata for 1.5s red flash
      * Dropping onto unhighlighted movable block -> pins dropped cell & relocates overlapped unhighlighted block via solver
  - Q2 & Q4: Workbench Direct Action Mini-Chat Tools (SPLIT 15m quantization, accented MERGE with custom title,
      RESIZE 15m snap, HIGHLIGHT/UNHIGHLIGHT, RETURN_TO_TRAY, PLACE_AT_SLOT, AUTO_PLACE_TRAY)
  - Q5 & Q6: Sticky Daily Progress Strip (#dailyProgressStrip), Preview Modal (#optionPreviewModal),
      Manual Workbench Modal (#manualWorkbenchModal), and Right-Click Highlight Lock contracts.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from smartschedule.api.app import app

client = TestClient(app)


def _sample_commitments() -> dict:
    return {
        "planning_week_start": "2026-11-30T00:00:00+07:00",
        "now": "2026-11-30T08:00:00+07:00",
        "horizon_days": 7,
        "sleep_schedule": {
            "daily_start_time": "23:00",
            "daily_end_time": "06:30",
        },
        "fixed_events": [
            {
                "event_id": "CLS_CT_MON",
                "title": "Lớp Tư duy Tính toán",
                "day_of_week": "Monday",
                "start_time": "09:00",
                "end_time": "11:00",
                "category": "ACADEMIC_CLASS",
            },
            {
                "event_id": "LUNCH_MON",
                "title": "Ăn trưa",
                "day_of_week": "Monday",
                "start_time": "12:00",
                "end_time": "13:00",
                "category": "MEAL",
            },
        ],
        "focus_preference": "BALANCED",
        "estimate_habit": "RARELY",
    }


def test_q1_flexible_task_returns_1_to_3_options_without_mutating_saved_state():
    ws_id = "test_m5_more01_q1_flex"
    client.delete(f"/api/state?workspace_id={ws_id}")

    res = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Làm bài tập Giải tích trong 2 tiếng trước 22h thứ 6",
            "mode_hint": "ADD_TASK",
            "commitments": _sample_commitments(),
            "tasks": [],
            "pinned_blocks": [],
            "workspace_id": ws_id,
            "auto_save": True,
            "propose_options": True,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "PROPOSED_OPTIONS"
    bundle = body["proposal_bundle"]
    assert 1 <= len(bundle["options"]) <= 3
    assert len(bundle["workbench_tray_cells"]) >= 1

    # Distinct placement signatures across initial options
    sigs = [opt["slot_signature"] for opt in bundle["options"]]
    assert len(sigs) == len(set(sigs))

    # Newly proposed AI blocks must NOT be auto-pinned/highlighted before user pins them (Q2/Q5)
    first_opt = bundle["options"][0]
    assert first_opt["pinned_blocks"] == []
    assert len(first_opt["highlight_block_ids"]) >= 1

    # Saved SQLite workspace must remain untouched until user clicks Accept
    st = client.get(f"/api/state?workspace_id={ws_id}").json()
    assert st["exists"] is False


def test_q1_explicit_clock_locked_task_still_previews_options_first():
    res = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Thêm ôn thi Vật lý từ 14:00 đến 16:00 thứ 4",
            "mode_hint": "ADD_TASK",
            "commitments": _sample_commitments(),
            "tasks": [],
            "pinned_blocks": [],
            "propose_options": True,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "PROPOSED_OPTIONS"
    opts = body["proposal_bundle"]["options"]
    assert len(opts) >= 1
    # Option 1 should honor Wednesday 14:00-16:00
    opt1_summary = opts[0]["placement_summary_vi"]
    assert "14:00" in opt1_summary and "16:00" in opt1_summary


def test_backward_compatibility_and_immediate_query_or_delete_intents():
    # 1) Legacy callers omitting propose_options still get immediate APPLIED
    legacy = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Làm bài tập Đại số 90 phút hạn thứ 5 21:00",
            "mode_hint": "ADD_TASK",
            "commitments": _sample_commitments(),
            "tasks": [],
            "pinned_blocks": [],
            "auto_save": False,
        },
    )
    assert legacy.status_code == 200
    assert legacy.json()["status"] == "APPLIED"

    # 2) Query intent with propose_options=True executes immediately without option cards
    q_res = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Hôm nay lịch của tôi có những gì?",
            "commitments": _sample_commitments(),
            "tasks": legacy.json()["updated_tasks"],
            "current_schedule": legacy.json()["schedule"],
            "propose_options": True,
            "auto_save": False,
        },
    )
    assert q_res.status_code == 200
    assert q_res.json()["status"] != "PROPOSED_OPTIONS"


def test_regenerate_options_produces_non_overlapping_alternatives():
    initial = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Làm đồ án Lập trình 90 phút trước 22h thứ 6",
            "mode_hint": "ADD_TASK",
            "commitments": _sample_commitments(),
            "tasks": [],
            "pinned_blocks": [],
            "propose_options": True,
        },
    ).json()
    bundle = initial["proposal_bundle"]
    shown = bundle["shown_signatures"]
    assert len(shown) >= 1

    regen = client.post(
        "/api/chat/regenerate-options",
        json={
            "candidate_commitments": bundle["candidate_commitments"],
            "baseline_tasks": bundle["baseline_tasks"],
            "candidate_tasks": bundle["candidate_tasks"],
            "baseline_pinned_blocks": bundle["baseline_pinned_blocks"],
            "candidate_pinned_blocks": bundle["candidate_pinned_blocks"],
            "baseline_blocks": bundle["baseline_blocks"],
            "mutated_task_id": bundle["mutated_task_id"],
            "excluded_signatures": shown,
            "max_options": 3,
        },
    )
    assert regen.status_code == 200
    regen_opts = regen.json()["options"]
    assert 1 <= len(regen_opts) <= 3
    for opt in regen_opts:
        assert opt["slot_signature"] not in shown


def test_q2_q3_workbench_drop_collisions_and_unhighlighted_relocation():
    commitments = _sample_commitments()
    # Existing unhighlighted block on Monday 14:00 - 15:30 (slots 56..62)
    existing_movable = {
        "block_id": "BLK_MOVABLE_1",
        "task_id": "TSK_MOVABLE_1",
        "title": "Đọc tài liệu AI",
        "day": "Monday",
        "start_slot": 56,
        "end_slot": 62,
        "start_time": "14:00",
        "end_time": "15:30",
        "duration_min": 90,
        "category": "SELF_STUDY",
        "priority": 3,
        "cognitive_load": 2,
        "state": "ACCEPTED",
    }
    # Existing highlighted (locked) block on Tuesday 14:00 - 15:00 (slots 152..156)
    existing_locked = {
        "block_id": "BLK_LOCKED_2",
        "task_id": "TSK_LOCKED_2",
        "title": "Ôn thi Giải tích (Đã ghim)",
        "day": "Tuesday",
        "start_slot": 152,
        "end_slot": 156,
        "start_time": "14:00",
        "end_time": "15:00",
        "duration_min": 60,
        "category": "EXAM_PREP",
        "priority": 1,
        "cognitive_load": 3,
        "state": "PINNED",
    }
    tray_cell = {
        "cell_id": "CELL_NEW_1",
        "task_id": "TSK_NEW_1",
        "title": "Bài tập Xác suất",
        "duration_min": 60,
        "category": "ASSIGNMENT",
        "priority": 2,
        "cognitive_load": 2,
    }
    tasks = [
        {"task_id": "TSK_MOVABLE_1", "title": "Đọc tài liệu AI", "duration_min": 90, "category": "SELF_STUDY"},
        {"task_id": "TSK_LOCKED_2", "title": "Ôn thi Giải tích (Đã ghim)", "duration_min": 60, "category": "EXAM_PREP"},
    ]

    # Case A: Drop onto Sleep (Monday 23:00 = slot 92) -> blocked + SLEEP collision target
    sleep_drop = client.post(
        "/api/workbench/drop-place",
        json={
            "commitments": commitments,
            "tasks": tasks,
            "scheduled_blocks": [existing_movable, existing_locked],
            "tray_cells": [tray_cell],
            "highlighted_block_ids": ["BLK_LOCKED_2"],
            "source": "TRAY",
            "item_id": "CELL_NEW_1",
            "target_day": 0,
            "target_start_slot": 92,
        },
    ).json()
    assert sleep_drop["ok"] is False
    assert sleep_drop["collision"]["target_type"] == "SLEEP"

    # Case B: Drop onto Fixed Class (Monday 09:30 = slot 38) -> blocked + FIXED_EVENT collision target
    fixed_drop = client.post(
        "/api/workbench/drop-place",
        json={
            "commitments": commitments,
            "tasks": tasks,
            "scheduled_blocks": [existing_movable, existing_locked],
            "tray_cells": [tray_cell],
            "highlighted_block_ids": ["BLK_LOCKED_2"],
            "source": "TRAY",
            "item_id": "CELL_NEW_1",
            "target_day": 0,
            "target_start_slot": 38,
        },
    ).json()
    assert fixed_drop["ok"] is False
    assert fixed_drop["collision"]["target_type"] == "FIXED_EVENT"
    assert fixed_drop["collision"]["target_id"] == "CLS_CT_MON"

    # Case C: Drop onto Highlighted (locked) task block (Tuesday 14:00 = slot 152) -> blocked + HIGHLIGHTED_BLOCK target
    hi_drop = client.post(
        "/api/workbench/drop-place",
        json={
            "commitments": commitments,
            "tasks": tasks,
            "scheduled_blocks": [existing_movable, existing_locked],
            "tray_cells": [tray_cell],
            "highlighted_block_ids": ["BLK_LOCKED_2"],
            "source": "TRAY",
            "item_id": "CELL_NEW_1",
            "target_day": 1,
            "target_start_slot": 152,
        },
    ).json()
    assert hi_drop["ok"] is False
    assert hi_drop["collision"]["target_type"] == "HIGHLIGHTED_BLOCK"
    assert hi_drop["collision"]["target_id"] == "BLK_LOCKED_2"

    # Case D: Drop onto UNHIGHLIGHTED movable task block (Monday 14:00 = slot 56)
    # -> Succeeds! Dropped cell is pinned & highlighted at 14:00-15:00, and BLK_MOVABLE_1 relocates without overlap!
    reloc_drop = client.post(
        "/api/workbench/drop-place",
        json={
            "commitments": commitments,
            "tasks": tasks,
            "scheduled_blocks": [existing_movable, existing_locked],
            "tray_cells": [tray_cell],
            "highlighted_block_ids": ["BLK_LOCKED_2"],
            "source": "TRAY",
            "item_id": "CELL_NEW_1",
            "target_day": 0,
            "target_start_slot": 56,
        },
    ).json()
    assert reloc_drop["ok"] is True
    assert reloc_drop["tray_cells"] == []
    placed = reloc_drop["scheduled_blocks"]
    new_blk = next(b for b in placed if b["block_id"] == reloc_drop["placed_block_id"])
    assert new_blk["start_slot"] == 56
    assert new_blk["end_slot"] == 60
    assert new_blk["block_id"] in reloc_drop["highlighted_block_ids"]

    moved_blk = next(b for b in placed if b["task_id"] == "TSK_MOVABLE_1")
    # Ensure zero overlap between placed new block and relocated movable block
    assert moved_blk["end_slot"] <= new_blk["start_slot"] or moved_blk["start_slot"] >= new_blk["end_slot"]


def test_q2_q4_workbench_mini_chat_tools_split_merge_resize_and_auto_place():
    commitments = _sample_commitments()
    initial_tray = [
        {
            "cell_id": "C1",
            "task_id": "T_CALC",
            "title": "Ôn Giải tích",
            "duration_min": 120,
            "category": "EXAM_PREP",
            "priority": 2,
            "cognitive_load": 3,
        }
    ]

    # 1) SPLIT into 3 parts -> 15m quantized (45p + 45p + 30p = 120p)
    split_res = client.post(
        "/api/workbench/chat-tool",
        json={
            "action": "SPLIT",
            "target_ids": ["C1"],
            "parts": 3,
            "commitments": commitments,
            "scheduled_blocks": [],
            "tray_cells": initial_tray,
            "highlighted_block_ids": [],
        },
    ).json()
    assert split_res["ok"] is True
    assert len(split_res["tray_cells"]) == 3
    assert all(c["duration_min"] >= 15 and c["duration_min"] % 15 == 0 for c in split_res["tray_cells"])
    assert sum(c["duration_min"] for c in split_res["tray_cells"]) == 120

    # 2) Natural-language accented MERGE with custom new title
    merge_res = client.post(
        "/api/workbench/chat-tool",
        json={
            "prompt": "Gộp tất cả thành Ôn thi Giải tích tổng hợp",
            "selected_tray_ids": [c["cell_id"] for c in split_res["tray_cells"]],
            "commitments": commitments,
            "scheduled_blocks": [],
            "tray_cells": split_res["tray_cells"],
            "highlighted_block_ids": [],
        },
    ).json()
    assert merge_res["ok"] is True
    assert len(merge_res["tray_cells"]) == 1
    assert merge_res["tray_cells"][0]["title"] == "Ôn thi Giải tích tổng hợp"
    assert merge_res["tray_cells"][0]["duration_min"] == 120

    # 3) RESIZE snaps to 15-minute grid (e.g. 50 -> 45m)
    merged_id = merge_res["tray_cells"][0]["cell_id"]
    resize_res = client.post(
        "/api/workbench/chat-tool",
        json={
            "action": "RESIZE",
            "target_ids": [merged_id],
            "duration_min": 50,
            "commitments": commitments,
            "scheduled_blocks": [],
            "tray_cells": merge_res["tray_cells"],
            "highlighted_block_ids": [],
        },
    ).json()
    assert resize_res["ok"] is True
    assert resize_res["tray_cells"][0]["duration_min"] == 45

    # 4) AUTO_PLACE_TRAY schedules remaining tray cells onto valid calendar slots
    auto_res = client.post(
        "/api/workbench/chat-tool",
        json={
            "prompt": "Xếp tự động hết các ô bên phải vào lịch",
            "commitments": commitments,
            "scheduled_blocks": [],
            "tray_cells": resize_res["tray_cells"],
            "highlighted_block_ids": [],
        },
    ).json()
    assert auto_res["ok"] is True
    assert auto_res["tray_cells"] == []
    assert len(auto_res["scheduled_blocks"]) == 1


def test_q5_q6_ui_dom_and_asset_contracts():
    html = client.get("/").text
    assert 'id="dailyProgressStrip"' in html
    assert 'id="optionPreviewModal"' in html
    assert 'id="manualWorkbenchModal"' in html
    assert 'id="wbContextMenu"' in html

    css_res = client.get("/css/workbench.css")
    assert css_res.status_code == 200
    assert ".flash-collision-red" in css_res.text
    assert ".is-lock-highlighted" in css_res.text
    assert ".daily-progress-strip" in css_res.text

    js_res = client.get("/js/chat-options-workbench.js")
    assert js_res.status_code == 200
    assert "renderDailyProgressBar" in js_res.text
    assert "openOptionPreviewModal" in js_res.text
    assert "openManualWorkbenchModal" in js_res.text


def test_smart_mode_always_proposes_3_options_and_splits_long_tasks_unless_forced_clock():
    comm = _sample_commitments()

    # 1) Flexible long task (4h) -> MUST return 3 options including multi-session split
    long_res = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Làm đồ án cuối kỳ 4 tiếng trước Chủ nhật",
            "commitments": comm,
            "tasks": [],
            "pinned_blocks": [],
            "propose_options": "SMART",
            "auto_save": False,
        },
    )
    assert long_res.status_code == 200
    long_body = long_res.json()
    assert long_body["status"] == "PROPOSED_OPTIONS"
    long_opts = long_body["proposal_bundle"]["options"]
    assert len(long_opts) == 3
    assert len({o["slot_signature"] for o in long_opts}) == 3
    assert any(len(o["tasks"]) >= 3 for o in long_opts), f"Expected at least 1 multi-task session split option: {long_opts}"

    # 2) Session preference ("sáng mai") without exact clock range -> still 3 options!
    sess_res = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Học Hóa 90 phút sáng mai",
            "commitments": comm,
            "tasks": [],
            "pinned_blocks": [],
            "propose_options": "SMART",
            "auto_save": False,
        },
    )
    assert sess_res.status_code == 200
    assert sess_res.json()["status"] == "PROPOSED_OPTIONS"
    assert len(sess_res.json()["proposal_bundle"]["options"]) == 3

    # 3) Explicit forced clock range ("14:00 đến 16:00 thứ 6") -> auto-applies immediately!
    forced_res = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Học Toán từ 14:00 đến 16:00 thứ 6",
            "commitments": comm,
            "tasks": [],
            "pinned_blocks": [],
            "propose_options": "SMART",
            "auto_save": False,
        },
    )
    assert forced_res.status_code == 200
    forced_body = forced_res.json()
    assert forced_body["status"] == "AUTO_APPLIED"
    blks = forced_body["schedule"]["blocks"]
    assert any(b.get("day") == "Friday" and "14:00" in str(b.get("start_time")) for b in blks)

    # 4) Explicit forced start clock + duration ("lúc 19h tối thứ 4 trong 90 phút") -> auto-applies immediately!
    anchor_res = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Làm bài tập Toán lúc 19h tối thứ 4 trong 90 phút",
            "commitments": comm,
            "tasks": [],
            "pinned_blocks": [],
            "propose_options": "SMART",
            "auto_save": False,
        },
    )
    assert anchor_res.status_code == 200
    anchor_body = anchor_res.json()
    assert anchor_body["status"] == "AUTO_APPLIED"
    blks_a = anchor_body["schedule"]["blocks"]
    assert any(b.get("day") == "Wednesday" and "19:00" in str(b.get("start_time")) for b in blks_a)


def test_option_preview_highlights_only_target_task_blocks_not_existing_or_habits():
    from fastapi.testclient import TestClient
    from smartschedule.api.app import app

    local_client = TestClient(app)
    habits = [
        {
            "habit_id": "HAB1",
            "name": "Chạy bộ",
            "preferred_window": "MORNING",
            "frequency_per_week": 3,
            "duration_min": 30,
        }
    ]
    comm = {
        "student_id": "STUDENT_TEST",
        "planning_week_start": "2026-11-02T00:00:00+07:00",
        "sleep_schedule": {"daily_start_time": "23:30", "daily_end_time": "06:30"},
        "fixed_events": [
            {
                "event_id": "C_CLS",
                "title": "Học trên lớp",
                "day_of_week": "Monday",
                "start_time": "08:00",
                "end_time": "10:00",
                "category": "ACADEMIC_CLASS",
            }
        ],
        "personal_habits": habits,
    }
    existing_task = {
        "task_id": "T_OLD",
        "title": "Đọc tài liệu cũ",
        "duration_min": 60,
        "deadline_day": "Friday",
        "priority": 2,
    }
    # Include a stale block_id for T_OLD and no habit blocks in current_schedule to mimic state drift
    current_schedule = {
        "blocks": [
            {
                "block_id": "T_OLD_STALE",
                "task_id": "T_OLD",
                "title": "Đọc tài liệu cũ",
                "day": "Tuesday",
                "start_time": "14:00",
                "end_time": "15:00",
                "start_slot": 152,
                "end_slot": 156,
                "category": "DEADLINE",
            }
        ]
    }

    res = local_client.post(
        "/api/chat/turn",
        json={
            "prompt": "Học Toán 90 phút trước Thứ 6",
            "commitments": comm,
            "tasks": [existing_task],
            "current_schedule": current_schedule,
            "pinned_blocks": [],
            "propose_options": "SMART",
            "auto_save": False,
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "PROPOSED_OPTIONS"
    bundle = body["proposal_bundle"]
    options = bundle.get("options") or []
    assert len(options) >= 2

    bundle_targets = set(bundle.get("target_task_ids") or [])
    assert bundle_targets
    assert "T_OLD" not in bundle_targets
    assert all(not tid.startswith("HAB1") for tid in bundle_targets)

    for opt in options:
        opt_targets = set(opt.get("target_task_ids") or [])
        assert opt_targets == bundle_targets
        hi_ids = set(opt.get("highlight_block_ids") or [])
        assert hi_ids, f"Option {opt.get('option_id')} should highlight the added task"
        blks = (opt.get("schedule") or {}).get("blocks") or []
        # Ensure existing task and expanded habit actually appear in the option schedule
        assert any(str(b.get("task_id") or "") == "T_OLD" for b in blks)
        assert any(str(b.get("task_id") or "").startswith("HAB1") for b in blks)
        blk_by_id = {b.get("block_id"): b for b in blks}
        for bid in hi_ids:
            blk = blk_by_id.get(bid)
            assert blk is not None
            tid = str(blk.get("task_id") or "")
            assert tid in opt_targets, f"Unexpected highlighted non-target block {bid} (task_id={tid})"
        for bid, blk in blk_by_id.items():
            if str(blk.get("task_id") or "") in opt_targets:
                assert bid in hi_ids

    regen_res = local_client.post(
        "/api/chat/regenerate-options",
        json={
            "candidate_commitments": bundle["candidate_commitments"],
            "baseline_tasks": bundle["baseline_tasks"],
            "candidate_tasks": bundle["candidate_tasks"],
            "baseline_pinned_blocks": bundle["baseline_pinned_blocks"],
            "candidate_pinned_blocks": bundle["candidate_pinned_blocks"],
            "baseline_blocks": bundle["baseline_blocks"],
            "mutated_task_id": bundle.get("mutated_task_id"),
            "excluded_signatures": bundle.get("shown_signatures") or [],
            "target_task_ids": list(bundle_targets),
        },
    )
    assert regen_res.status_code == 200, regen_res.text
    regen_body = regen_res.json()
    regen_opts = regen_body.get("options") or []
    assert regen_opts
    for opt in regen_opts:
        hi_ids = set(opt.get("highlight_block_ids") or [])
        assert hi_ids
        blks = (opt.get("schedule") or {}).get("blocks") or []
        assert any(str(b.get("task_id") or "") == "T_OLD" for b in blks)
        assert any(str(b.get("task_id") or "").startswith("HAB1") for b in blks)
        blk_by_id = {b.get("block_id"): b for b in blks}
        for bid in hi_ids:
            blk = blk_by_id.get(bid)
            assert blk is not None
            assert str(blk.get("task_id") or "") in bundle_targets


def test_forced_exact_hour_overlap_respects_highlight_error_and_displaces_unhighlighted():
    comm = _sample_commitments()

    # 1) Existing task T_HI is HIGHLIGHTED (pinned) at Tuesday 09:00-11:00 -> adding/moving into 09:00-11:00 errors
    t_hi = {
        "task_id": "T_HI",
        "title": "Ôn Giải tích",
        "duration_min": 120,
        "deadline_day": "Friday",
        "deadline_time": "23:59",
        "priority": 4,
    }
    pinned_hi = [
        {
            "block_id": "T_HI_P1",
            "task_id": "T_HI",
            "title": "Ôn Giải tích",
            "day": "Tuesday",
            "start_time": "09:00",
            "end_time": "11:00",
            "start_slot": 96 + 36,
            "end_slot": 96 + 44,
            "duration_min": 120,
            "state": "PINNED",
        }
    ]
    res_err_add = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Họp dự án từ 09:00 đến 11:00 Thứ Ba",
            "commitments": comm,
            "tasks": [t_hi],
            "pinned_blocks": pinned_hi,
            "propose_options": "SMART",
            "auto_save": False,
        },
    ).json()
    assert res_err_add["status"] == "NEEDS_CLARIFICATION"
    assert res_err_add.get("conflict") == "DEFINITION_OVERLAP"
    assert "highlight" in res_err_add["reply_vi"].lower() or "ghim" in res_err_add["reply_vi"].lower()
    assert len(res_err_add["updated_tasks"]) == 1

    # Also test conversational relocation (schedule_edit_handler) onto highlighted Tuesday 09:00-11:00 -> error
    t_other = {
        "task_id": "T_OTHER",
        "title": "Làm Lab",
        "duration_min": 120,
        "deadline_day": "Thursday",
        "deadline_time": "23:59",
        "priority": 3,
    }
    res_err_edit = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Chuyển Làm Lab sang 09:00-11:00 Thứ Ba",
            "commitments": comm,
            "tasks": [t_hi, t_other],
            "pinned_blocks": pinned_hi,
            "propose_options": "SMART",
            "auto_save": False,
        },
    ).json()
    assert res_err_edit["status"] == "NEEDS_CLARIFICATION"
    assert res_err_edit.get("conflict") == "DEFINITION_OVERLAP"

    # 2) Overlap with UNHIGHLIGHTED high-priority task OR unhighlighted old exact-clock task:
    #    new task wins Tuesday 09:00-11:00 and existing unhighlighted task moves cleanly elsewhere!
    t_unpinned_fixed = {
        "task_id": "T_OLD_FIXED",
        "title": "Đọc sách cũ",
        "duration_min": 120,
        "start_after": "2026-12-01T09:00:00+07:00",
        "deadline_day": "Tuesday",
        "deadline_time": "11:00",
        "priority": 5,
        "is_splittable": False,
        "buffer_mode": "NONE",
    }
    res_ok = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Code đồ án từ 09:00 đến 11:00 Thứ Ba",
            "commitments": comm,
            "tasks": [t_unpinned_fixed],
            "pinned_blocks": [],
            "propose_options": "SMART",
            "auto_save": False,
        },
    ).json()
    assert res_ok["status"] in ("APPLIED", "AUTO_APPLIED"), res_ok
    sched = res_ok["schedule"]
    assert sched["unplaced_tasks"] == [], sched["unplaced_tasks"]
    blks = sched["blocks"]
    new_blk = next(b for b in blks if b["title"] == "Code đồ án")
    assert (new_blk["day"], new_blk["start_time"], new_blk["end_time"]) == ("Tuesday", "09:00", "11:00")
    old_blk = next(b for b in blks if b["task_id"] == "T_OLD_FIXED")
    assert old_blk["end_slot"] <= new_blk["start_slot"] or old_blk["start_slot"] >= new_blk["end_slot"]

    # 3) Conversational relocation onto unhighlighted block also succeeds & relocates overlapped task
    res_ok_edit = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Chuyển Làm Lab sang 09:00-11:00 Thứ Ba",
            "commitments": comm,
            "tasks": [t_unpinned_fixed, t_other],
            "pinned_blocks": [],
            "propose_options": "SMART",
            "auto_save": False,
        },
    ).json()
    assert res_ok_edit["status"] in ("APPLIED", "AUTO_APPLIED"), res_ok_edit
    edit_sched = res_ok_edit["schedule"]
    assert edit_sched["unplaced_tasks"] == []
    moved_lab = next(b for b in edit_sched["blocks"] if b["task_id"] == "T_OTHER")
    assert (moved_lab["day"], moved_lab["start_time"], moved_lab["end_time"]) == ("Tuesday", "09:00", "11:00")
    reloc_old = next(b for b in edit_sched["blocks"] if b["task_id"] == "T_OLD_FIXED")
    assert reloc_old["end_slot"] <= moved_lab["start_slot"] or reloc_old["start_slot"] >= moved_lab["end_slot"]


def test_forced_exact_hour_additional_edge_cases(monkeypatch):
    """
    Edge cases for exact-hour placement & relocation:
      1) Single-start clock move ('Chuyển Làm Lab sang 14:00 Thứ Ba') expands with task duration -> 14:00-16:00.
      2) 'Xếp <existing task> vào 15:00-17:00 Thứ Tư' updates existing task without duplicate creation.
      3) Partial overlap (09:30-10:30) and multi-block overlap relocate unhighlighted blocks cleanly.
      4) Overlapping a previous block whose deadline_time was tight (no start_after) still relocates cleanly.
      5) Mocked LLM paths: UPDATE_TASK (single start_time) & ADD_FIXED_EVENT both enforce pins and relocate unhighlighted tasks.
      6) Workbench drop onto DISRUPTION busy slot is blocked while unhighlighted slot relocates cleanly.
    """
    client = TestClient(app)
    comm = _sample_commitments()

    t_old = {
        "task_id": "T_OLD",
        "title": "Đọc sách cũ",
        "duration_min": 120,
        "start_after": "2026-12-01T09:00:00+07:00",
        "deadline_day": "Tuesday",
        "deadline_time": "11:00",
        "priority": 4,
        "is_splittable": False,
        "buffer_mode": "NONE",
    }
    t_lab = {
        "task_id": "T_LAB",
        "title": "Làm Lab",
        "duration_min": 120,
        "deadline_day": "Wednesday",
        "deadline_time": "23:59",
        "priority": 3,
        "is_splittable": False,
        "buffer_mode": "NONE",
    }

    # 1) Single-start anchor move -> expands 14:00 + 120m = 14:00-16:00
    r_single = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Chuyển Làm Lab sang 14:00 Thứ Ba",
            "commitments": comm,
            "tasks": [t_old, t_lab],
            "pinned_blocks": [],
            "propose_options": "SMART",
            "auto_save": False,
        },
    ).json()
    assert r_single["status"] in ("APPLIED", "AUTO_APPLIED"), r_single
    assert r_single["intent"] == "MODIFY_SCHEDULE"
    blk_lab = next(b for b in r_single["schedule"]["blocks"] if b["task_id"] == "T_LAB")
    assert (blk_lab["day"], blk_lab["start_time"], blk_lab["end_time"]) == ("Tuesday", "14:00", "16:00")

    # 2) 'Xếp <existing task> vào ...' relocates existing task without duplicating
    r_xep = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Xếp Làm Lab vào 15:00-17:00 Thứ Tư",
            "commitments": comm,
            "tasks": [t_old, t_lab],
            "pinned_blocks": [],
            "propose_options": "SMART",
            "auto_save": False,
        },
    ).json()
    assert r_xep["status"] in ("APPLIED", "AUTO_APPLIED"), r_xep
    assert len(r_xep["updated_tasks"]) == 2
    blk_lab_wed = next(b for b in r_xep["schedule"]["blocks"] if b["task_id"] == "T_LAB")
    assert (blk_lab_wed["day"], blk_lab_wed["start_time"], blk_lab_wed["end_time"]) == ("Wednesday", "15:00", "17:00")

    # 3) Forced 09:30-10:30 partially overlaps two consecutive unhighlighted blocks (09:00-10:00 & 10:00-11:00)
    t_b1 = {
        "task_id": "T_B1", "title": "Việc 1", "duration_min": 60,
        "start_after": "2026-12-01T09:00:00+07:00", "deadline_day": "Tuesday", "deadline_time": "10:00",
        "priority": 4, "is_splittable": False, "buffer_mode": "NONE",
    }
    t_b2 = {
        "task_id": "T_B2", "title": "Việc 2", "duration_min": 60,
        "start_after": "2026-12-01T10:00:00+07:00", "deadline_day": "Tuesday", "deadline_time": "11:00",
        "priority": 4, "is_splittable": False, "buffer_mode": "NONE",
    }
    r_multi_reloc = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Học gấp từ 09:30 đến 10:30 Thứ Ba",
            "commitments": comm,
            "tasks": [t_b1, t_b2],
            "pinned_blocks": [],
            "propose_options": "SMART",
            "auto_save": False,
        },
    ).json()
    assert r_multi_reloc["status"] in ("APPLIED", "AUTO_APPLIED"), r_multi_reloc
    assert r_multi_reloc["schedule"]["unplaced_tasks"] == []
    b_new = next(b for b in r_multi_reloc["schedule"]["blocks"] if b["title"] == "Học gấp")
    assert (b_new["day"], b_new["start_time"], b_new["end_time"]) == ("Tuesday", "09:30", "10:30")
    for ob in r_multi_reloc["schedule"]["blocks"]:
        if ob["task_id"] in ("T_B1", "T_B2"):
            assert ob["end_slot"] <= b_new["start_slot"] or ob["start_slot"] >= b_new["end_slot"]

    # 4) Previous block on calendar with tight deadline_time (start_after=None) is displaced cleanly
    comm_morning_busy = {
        **comm,
        "fixed_events": [
            {"event_id": "CLS_TUE", "title": "Lớp sáng", "day_of_week": "Tuesday", "start_time": "06:30", "end_time": "09:00", "category": "ACADEMIC_CLASS"}
        ],
    }
    t_tight = {
        "task_id": "T_TIGHT", "title": "Bài tập sáng", "duration_min": 120,
        "deadline_day": "Tuesday", "deadline_time": "11:00",
        "priority": 4, "is_splittable": False, "buffer_mode": "NONE",
    }
    prev_sched = {
        "blocks": [
            {
                "block_id": "T_TIGHT_P1", "task_id": "T_TIGHT", "title": "Bài tập sáng",
                "day": "Tuesday", "start_time": "09:00", "end_time": "11:00",
                "start_slot": 132, "end_slot": 140, "duration_min": 120, "state": "ACCEPTED",
            }
        ],
        "unplaced_tasks": [],
    }
    r_tight = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Code gấp từ 09:00 đến 11:00 Thứ Ba",
            "commitments": comm_morning_busy,
            "tasks": [t_tight],
            "pinned_blocks": [],
            "current_schedule": prev_sched,
            "propose_options": "SMART",
            "auto_save": False,
        },
    ).json()
    assert r_tight["status"] in ("APPLIED", "AUTO_APPLIED"), r_tight
    assert r_tight["schedule"]["unplaced_tasks"] == []
    assert any(b["title"] == "Code gấp" and b["start_slot"] == 132 and b["end_slot"] == 140 for b in r_tight["schedule"]["blocks"])
    assert any(b["task_id"] == "T_TIGHT" and (b["end_slot"] <= 132 or b["start_slot"] >= 140) for b in r_tight["schedule"]["blocks"])

    # 5) Mocked Live LLM: UPDATE_TASK (single new_start_time) & ADD_FIXED_EVENT relocate unhighlighted tasks
    from smartschedule.nlp.chat_brain import BrainFixedEventSpec, BrainTaskUpdateSpec, ChatBrainPlan

    monkeypatch.setattr("smartschedule.api.chat.handlers.get_chat_brain_status", lambda **kw: {"llm_active": True})
    monkeypatch.setattr(
        "smartschedule.api.chat.handlers.plan_chat_turn_with_llm",
        lambda **kw: (
            ChatBrainPlan(
                thinking_summary_vi="Dời Làm Lab sang 09:00 Thứ Ba.",
                action="UPDATE_TASK",
                reply_vi="Đã dời Làm Lab sang 09:00 Thứ Ba.",
                task_update=BrainTaskUpdateSpec(
                    target_task_id="T_LAB",
                    new_deadline_day="Tuesday",
                    new_start_time="09:00",
                ),
            ),
            {"model_used": "deepseek-chat", "parse_ms": 12.0, "provider": "deepseek"},
        ),
    )
    # 5a) Colliding with pinned block in current_schedule (even with pinned_blocks=None) -> rejected!
    r_llm_pin_err = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Xếp Làm Lab vào 09:00 Thứ Ba",
            "commitments": comm,
            "tasks": [t_old, t_lab],
            "current_schedule": {
                "blocks": [
                    {
                        "block_id": "T_OLD_P1", "task_id": "T_OLD", "title": "Đọc sách cũ",
                        "day": "Tuesday", "start_time": "09:00", "end_time": "11:00",
                        "start_slot": 132, "end_slot": 140, "duration_min": 120, "state": "PINNED",
                    }
                ]
            },
            "propose_options": "SMART",
            "auto_save": False,
        },
    ).json()
    assert r_llm_pin_err["status"] == "NEEDS_CLARIFICATION"
    assert r_llm_pin_err["conflict"] == "DEFINITION_OVERLAP"

    # 5b) Colliding with unhighlighted T_OLD -> relocates T_OLD cleanly!
    r_llm_unpin_ok = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Xếp Làm Lab vào 09:00 Thứ Ba",
            "commitments": comm,
            "tasks": [t_old, t_lab],
            "pinned_blocks": [],
            "propose_options": "SMART",
            "auto_save": False,
        },
    ).json()
    assert r_llm_unpin_ok["status"] in ("APPLIED", "AUTO_APPLIED"), r_llm_unpin_ok
    assert r_llm_unpin_ok["schedule"]["unplaced_tasks"] == []
    assert any(b["task_id"] == "T_LAB" and (b["day"], b["start_time"], b["end_time"]) == ("Tuesday", "09:00", "11:00") for b in r_llm_unpin_ok["schedule"]["blocks"])

    # 5c) Mocked LLM ADD_FIXED_EVENT relocates unhighlighted clock-locked T_OLD
    monkeypatch.setattr(
        "smartschedule.api.chat.handlers.plan_chat_turn_with_llm",
        lambda **kw: (
            ChatBrainPlan(
                thinking_summary_vi="Thêm lịch họp cố định hằng tuần Thứ Ba 09:00-11:00.",
                action="ADD_FIXED_EVENT",
                reply_vi="Đã thêm lịch bận họp hằng tuần.",
                fixed_event_to_add=BrainFixedEventSpec(
                    title="Họp cố định hằng tuần",
                    day_of_week=["Tuesday"],
                    start_time="09:00",
                    end_time="11:00",
                    category="MEETING",
                ),
            ),
            {"model_used": "deepseek-chat", "parse_ms": 10.0, "provider": "deepseek"},
        ),
    )
    r_llm_fe = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Mỗi thứ 3 từ 09:00 đến 11:00 họp cố định hằng tuần",
            "commitments": comm,
            "tasks": [t_old],
            "pinned_blocks": [],
            "propose_options": "SMART",
            "auto_save": False,
        },
    ).json()
    assert r_llm_fe["status"] in ("APPLIED", "AUTO_APPLIED"), r_llm_fe
    assert r_llm_fe["schedule"]["unplaced_tasks"] == []
    assert any(b["task_id"] == "T_OLD" and (b["end_slot"] <= 132 or b["start_slot"] >= 140) for b in r_llm_fe["schedule"]["blocks"])

    # 6) Workbench drop onto DISRUPTION busy slot MUST fail with collision while unhighlighted slot relocates
    from smartschedule.api.chat.schedule_options import execute_workbench_drop_place

    comm_busy = {
        **comm,
        "fixed_events": [
            {"event_id": "DISR_W1", "title": "Lịch bận cố định", "day_of_week": "Tuesday", "start_time": "14:00", "end_time": "16:00", "category": "DISRUPTION"}
        ],
    }
    drop_busy_err = execute_workbench_drop_place(
        {
            "commitments": comm_busy,
            "scheduled_blocks": [
                {
                    "block_id": "B_LAB", "task_id": "T_LAB", "title": "Làm Lab",
                    "day": "Wednesday", "start_time": "09:00", "end_time": "11:00",
                    "start_slot": 2 * 96 + 36, "end_slot": 2 * 96 + 44, "duration_min": 120,
                }
            ],
            "highlighted_block_ids": [],
            "source_type": "CALENDAR",
            "item_id": "B_LAB",
            "target_start_slot": 96 + 56,  # Tuesday 14:00 -> overlaps DISR_W1
        }
    )
    assert drop_busy_err["ok"] is False
    assert drop_busy_err["collision"] is not None


def test_chat_options_target_current_task_not_stale_pending_or_other_task(monkeypatch):
    from smartschedule.api.chat import handlers as chat_handlers
    from smartschedule.api.chat.schedule_options import intercept_chat_turn_for_options
    from smartschedule.nlp.chat_brain import BrainProfileSpec, BrainTaskSpec, ChatBrainPlan

    comm = _sample_commitments()

    # 1) Turn 1 creates a PENDING proposal for Task A ("Làm slide thuyết trình")
    t1 = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Làm slide thuyết trình 90 phút trước Thứ 5",
            "commitments": comm,
            "tasks": [],
            "pinned_blocks": [],
            "propose_options": True,
            "auto_save": False,
        },
    ).json()
    assert t1["status"] == "PROPOSED_OPTIONS"
    b1 = t1["proposal_bundle"]
    pending_payload = {
        "msg_id": "M_PEND_1",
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
    }

    # 2) Switching to new tasks must propose options ONLY for the current task (never leak Task A!)
    for p_new, expect_substr in [
        ("Xếp thêm làm báo cáo không xếp sáng, 90 phút trước Thứ 7", "báo cáo"),
        ("Đổi sang học Tiếng Anh 60 phút trước Thứ 6", "tiếng anh"),
        ("Thêm task Đọc sách 45p tối Thứ 6", "đọc sách"),
    ]:
        t2 = client.post(
            "/api/chat/turn",
            json={
                "prompt": p_new,
                "commitments": comm,
                "tasks": [],
                "pinned_blocks": [],
                "pending_proposal_bundle": pending_payload,
                "last_task_id": b1.get("mutated_task_id"),
                "propose_options": True,
                "auto_save": False,
            },
        ).json()
        assert t2["status"] == "PROPOSED_OPTIONS", f"Unexpected status for {p_new!r}: {t2}"
        pb2 = t2["proposal_bundle"]
        cand_titles = [str(t.get("title") or "").lower() for t in pb2["candidate_tasks"]]
        assert len(cand_titles) == 1, f"Stale pending task leaked into {p_new!r}: {cand_titles}"
        assert expect_substr in cand_titles[0], f"Wrong target task in options for {p_new!r}: {cand_titles}"
        assert pb2["target_task_ids"] == [pb2["candidate_tasks"][0]["task_id"]]
        for opt in pb2["options"]:
            assert opt["changes_vi"], f"Missing changes_vi for {p_new!r}"
            assert expect_substr in opt["changes_vi"][0].lower()
            assert "slide" not in opt["changes_vi"][0].lower()

    # 3) Genuine refinement without a new task title STILL refines the active pending proposal
    t_ref = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Đổi sang buổi tối đừng xếp Thứ 4",
            "commitments": comm,
            "tasks": [],
            "pinned_blocks": [],
            "pending_proposal_bundle": pending_payload,
            "last_task_id": b1.get("mutated_task_id"),
            "propose_options": True,
            "auto_save": False,
        },
    ).json()
    assert t_ref["status"] == "PROPOSED_OPTIONS"
    assert "slide" in str(t_ref["proposal_bundle"]["candidate_tasks"][0].get("title") or "").lower()

    # 4) Existing live task + prompt switching to a brand-new task must NOT hijack last_task_id
    existing = [
        {
            "task_id": "T_OLD_SLIDE",
            "title": "Làm slide thuyết trình",
            "duration_min": 60,
            "deadline_day": "Thursday",
            "deadline_time": "23:59",
            "priority": 3,
            "category": "ASSIGNMENT",
            "cognitive_load": 2,
        }
    ]
    t_switch = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Chuyển sang làm bài tập Giải tích 60 phút trước Thứ 6",
            "commitments": comm,
            "tasks": existing,
            "pinned_blocks": [],
            "last_task_id": "T_OLD_SLIDE",
            "propose_options": True,
            "auto_save": False,
        },
    ).json()
    assert t_switch["status"] == "PROPOSED_OPTIONS"
    pb_sw = t_switch["proposal_bundle"]
    sw_tids = set(pb_sw["target_task_ids"])
    assert "T_OLD_SLIDE" not in sw_tids
    sw_map = {t["task_id"]: t for t in pb_sw["candidate_tasks"]}
    assert any("giải tích" in str(sw_map[tid]["title"]).lower() for tid in sw_tids)

    # 5) Multi-action LLM turn (UPDATE_PROFILE habit + ADD_TASKS 1 task) still populates target_task_ids for the new task
    fake_plan = ChatBrainPlan(
        action="ADD_TASKS",
        additional_actions=["UPDATE_PROFILE"],
        tasks_to_add=[
            BrainTaskSpec(
                title="Ôn Cơ sở dữ liệu",
                duration_min=90,
                deadline_day="Friday",
                deadline_time="23:59",
                category="EXAM",
                priority=4,
                cognitive_load=3,
            )
        ],
        profile_update=BrainProfileSpec(add_habit_name="Đọc sách", add_habit_dur=30, add_habit_freq=2),
        reply_vi="Đã thêm ôn Cơ sở dữ liệu và thói quen đọc sách.",
    )
    monkeypatch.setenv("ENABLE_CHAT_BRAIN_IN_TESTS", "1")
    monkeypatch.setattr(chat_handlers, "plan_chat_turn_with_llm", lambda **kw: (fake_plan, {"mode": "gemini", "model": "mock"}))
    t_multi = intercept_chat_turn_for_options(
        {
            "prompt": "Thêm thói quen đọc sách 30p 2 buổi và thêm ôn Cơ sở dữ liệu 90p trước Thứ 6",
            "commitments": comm,
            "tasks": existing,
            "pinned_blocks": [],
            "propose_options": True,
            "auto_save": False,
        },
        run_inner_turn=chat_handlers.process_chat_turn,
    )
    assert t_multi["status"] == "PROPOSED_OPTIONS"
    pb_m = t_multi["proposal_bundle"]
    m_map = {t["task_id"]: t for t in pb_m["candidate_tasks"]}
    assert pb_m["target_task_ids"]
    assert "T_OLD_SLIDE" not in pb_m["target_task_ids"]
    assert all("cơ sở dữ liệu" in str(m_map[tid]["title"]).lower() for tid in pb_m["target_task_ids"])


def test_workbench_drop_onto_unhighlighted_block_never_evicts_to_tray_when_slots_exist():
    from smartschedule.api.chat.schedule_options import execute_workbench_drop_place
    from smartschedule.core.utils import day_time_to_slot

    comm_busy = {
        **_sample_commitments(),
        "planning_week_start": "2026-03-02T00:00:00+07:00",
        "now": "2026-03-02T07:00:00+07:00",
        "horizon_days": 7,
        "sleep_schedule": {"daily_start_time": "23:30", "daily_end_time": "06:30", "is_hard_lock": True},
        "fixed_events": [
            {"event_id": "M1", "title": "Block sáng T2", "day_of_week": "Monday", "start_time": "06:30", "end_time": "09:00", "category": "WORK"},
            {"event_id": "T1", "title": "Block sáng T3", "day_of_week": "Tuesday", "start_time": "06:30", "end_time": "09:00", "category": "WORK"},
            {"event_id": "T2", "title": "Block chiều T3", "day_of_week": "Tuesday", "start_time": "12:00", "end_time": "23:30", "category": "WORK"},
        ],
    }

    # Case 1: Displaced unhighlighted block had a tight 11:00 Monday deadline (morning full before 09:00)
    unhi_tight = {
        "block_id": "BLK_TIGHT_U",
        "task_id": "T_TIGHT_U",
        "title": "Bài tập sáng T2",
        "day": "Monday",
        "start_time": "09:00",
        "end_time": "11:00",
        "start_slot": day_time_to_slot("Monday", "09:00"),
        "end_slot": day_time_to_slot("Monday", "11:00"),
        "duration_min": 120,
        "deadline_day": "Monday",
        "deadline_time": "11:00",
    }
    tray_new = {
        "cell_id": "C_DROP_M",
        "task_id": "T_DROP_M",
        "title": "Việc mới kéo",
        "duration_min": 120,
        "deadline_day": "Friday",
    }
    res1 = execute_workbench_drop_place(
        {
            "commitments": comm_busy,
            "scheduled_blocks": [unhi_tight],
            "tray_cells": [tray_new],
            "highlighted_ids": [],
            "source_type": "TRAY",
            "item_id": "C_DROP_M",
            "day": "Monday",
            "start_time": "09:00",
        }
    )
    assert res1["ok"] is True
    assert res1["tray_cells"] == [], f"Displaced unhighlighted cell unexpectedly kicked to tray: {res1['tray_cells']}"
    assert any(b["task_id"] == "T_TIGHT_U" for b in res1["scheduled_blocks"])

    # Case 2: Tuesday rest of day is packed; unhighlighted 120m block on Tue 09-11 must relocate to another free day (e.g. Wed)
    unhi_day_packed = {
        "block_id": "BLK_PACKED_TUE",
        "task_id": "T_PACKED_TUE",
        "title": "Ôn tập Thứ 3",
        "day": "Tuesday",
        "start_time": "09:00",
        "end_time": "11:00",
        "start_slot": day_time_to_slot("Tuesday", "09:00"),
        "end_slot": day_time_to_slot("Tuesday", "11:00"),
        "duration_min": 120,
        "deadline_day": "Tuesday",
        "deadline_time": "23:59",
    }
    res2 = execute_workbench_drop_place(
        {
            "commitments": {
                **comm_busy,
                "fixed_events": [
                    *comm_busy["fixed_events"],
                    {"event_id": "M2", "title": "Block chieu T2", "day_of_week": "Monday", "start_time": "09:00", "end_time": "23:30", "category": "WORK"},
                ],
            },
            "scheduled_blocks": [unhi_day_packed],
            "tray_cells": [tray_new],
            "highlighted_ids": [],
            "source_type": "TRAY",
            "item_id": "C_DROP_M",
            "day": "Tuesday",
            "start_time": "09:00",
        }
    )
    assert res2["ok"] is True
    assert res2["tray_cells"] == []
    assert any(b["task_id"] == "T_PACKED_TUE" for b in res2["scheduled_blocks"])

    # Case 3: Only fragmented 60m gaps remain anywhere in horizon -> 120m unhighlighted block splits instead of vanishing!
    comm_frag = {
        **comm_busy,
        "fixed_events": [
            {"event_id": "A1", "title": "S", "day_of_week": "ALL", "start_time": "06:30", "end_time": "09:00", "category": "WORK"},
            {"event_id": "A2M", "title": "M", "day_of_week": "Monday", "start_time": "11:00", "end_time": "15:00", "category": "WORK"},
            {
                "event_id": "A2O",
                "title": "O",
                "day_of_week": ["Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
                "start_time": "10:00",
                "end_time": "15:00",
                "category": "WORK",
            },
            {"event_id": "A3", "title": "E", "day_of_week": "ALL", "start_time": "16:00", "end_time": "23:30", "category": "WORK"},
        ],
    }
    res3 = execute_workbench_drop_place(
        {
            "commitments": comm_frag,
            "scheduled_blocks": [unhi_tight],
            "tray_cells": [tray_new],
            "highlighted_ids": [],
            "source_type": "TRAY",
            "item_id": "C_DROP_M",
            "day": "Monday",
            "start_time": "09:00",
        }
    )
    assert res3["ok"] is True
    assert res3["tray_cells"] == []
    split_parts = [b for b in res3["scheduled_blocks"] if b["task_id"] == "T_TIGHT_U"]
    assert sum(int(b.get("duration_min") or 0) for b in split_parts) == 120


def test_chatbot_preserves_highlighted_weekly_calendar_block_positions():
    from smartschedule.core.models import day_time_to_slot

    pin_slot = day_time_to_slot("Wednesday", "14:00")
    existing_task = {
        "task_id": "T_PIN_WED",
        "title": "Nghiên cứu cố định Thứ 4",
        "duration_min": 60,
        "deadline_day": "Friday",
        "deadline_time": "23:59",
        "priority": 3,
        "category": "PROJECT",
        "cognitive_load": 2,
    }
    pinned_block = {
        "block_id": "B_PIN_WED_1",
        "task_id": "T_PIN_WED",
        "title": "Nghiên cứu cố định Thứ 4",
        "day": "Wednesday",
        "start_time": "14:00",
        "end_time": "15:00",
        "start_slot": pin_slot,
        "end_slot": pin_slot + 4,
        "duration_min": 60,
        "state": "PINNED",
        "priority": 3,
        "cognitive_load": 2,
    }

    # Case A: Chatbot adds another task via PROPOSED_OPTIONS -> pinned cell NEVER moves, new task stays unpinned
    res_opts = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Làm bài tập Xác suất trong 1 tiếng trước 22h thứ 6",
            "mode_hint": "ADD_TASK",
            "commitments": _sample_commitments(),
            "tasks": [existing_task],
            "pinned_blocks": [pinned_block],
            "propose_options": True,
            "auto_save": False,
        },
    )
    assert res_opts.status_code == 200
    body_opts = res_opts.json()
    assert body_opts["status"] == "PROPOSED_OPTIONS"
    for opt in body_opts["proposal_bundle"]["options"]:
        pin_matches = [b for b in opt["schedule"]["blocks"] if b["task_id"] == "T_PIN_WED"]
        assert len(pin_matches) == 1
        assert pin_matches[0]["start_slot"] == pin_slot
        assert pin_matches[0]["end_slot"] == pin_slot + 4
        assert [p["block_id"] for p in opt["pinned_blocks"]] == ["B_PIN_WED_1"]

    # Case B: Direct Chatbot schedule addition (propose_options=False) preserves exact pinned block position & lock
    res_direct = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Làm bài tập Xác suất trong 1 tiếng trước 22h thứ 6",
            "mode_hint": "ADD_TASK",
            "commitments": _sample_commitments(),
            "tasks": [existing_task],
            "pinned_blocks": [pinned_block],
            "propose_options": False,
            "auto_save": False,
        },
    )
    assert res_direct.status_code == 200
    body_direct = res_direct.json()
    assert body_direct["status"] == "APPLIED"
    sched_blocks = body_direct["schedule"]["blocks"]
    direct_pins = [b for b in sched_blocks if b["task_id"] == "T_PIN_WED"]
    assert len(direct_pins) == 1
    assert direct_pins[0]["start_slot"] == pin_slot
    assert direct_pins[0]["end_slot"] == pin_slot + 4
    assert [p["block_id"] for p in body_direct.get("updated_pinned_blocks", [])] == ["B_PIN_WED_1"]

    # Case C: Chatbot tries to force-schedule a new task overlapping the highlighted Wednesday 14:00-15:00 cell
    res_conflict = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Thêm Ôn thi Tiếng Anh lúc 14:00 đến 15:00 thứ 4",
            "mode_hint": "ADD_TASK",
            "commitments": _sample_commitments(),
            "tasks": [existing_task],
            "pinned_blocks": [pinned_block],
            "current_schedule": {"blocks": [pinned_block], "unplaced_tasks": []},
            "propose_options": True,
            "auto_save": False,
        },
    )
    assert res_conflict.status_code == 200
    body_conflict = res_conflict.json()
    assert body_conflict["status"] != "PROPOSED_OPTIONS"
    if body_conflict.get("schedule"):
        wed_pins = [b for b in body_conflict["schedule"]["blocks"] if b["task_id"] == "T_PIN_WED"]
        assert len(wed_pins) == 1 and wed_pins[0]["start_slot"] == pin_slot





