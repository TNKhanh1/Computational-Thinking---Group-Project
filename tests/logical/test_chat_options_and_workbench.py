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


def test_multitask_batch_warns_past_due_recovers_no_deadline_item_and_never_drops_tight_tasks():
    from smartschedule.api.chat.brain_executor import execute_brain_plan
    from smartschedule.api.chat.handlers import _build_past_time_clarification, _finalize_solve_and_package
    from smartschedule.api.chat.schedule_options import generate_schedule_proposal_options, intercept_chat_turn_for_options
    from smartschedule.core.models import CommitmentsProfile, FixedEvent, SleepSchedule, Task
    from smartschedule.nlp.chat_brain import BrainTaskSpec, ChatBrainPlan

    prompt = (
        "Tuần này cần có thời gian cho những việc sau: "
        "Soạn bài Hóa 1 tiếng, hạn tối thứ 3 (22h). "
        "Học bài kiểm tra 15 phút Lịch Sử 45 phút. "
        "Làm đề cương ôn thi Toán 3 tiếng, hạn tối thứ 4 (23h). "
        "Làm bài tập Vật Lý 2 tiếng, hạn chiều thứ 5 (17h). "
        "Viết bài nghị luận Văn 2 tiếng, hạn sáng thứ 6 (6h30). "
        "Làm đề Tiếng Anh 1 tiếng rưỡi, hạn tối thứ 6 (22h)."
    )
    prof = CommitmentsProfile(
        student_id="DEMO_BATCH",
        planning_week_start="2026-11-30T00:00:00+07:00",
        now="2026-12-02T10:59:00+07:00",
        horizon_days=14,
        sleep_schedule=SleepSchedule(daily_start_time="23:00", daily_end_time="06:00", is_hard_lock=True),
        fixed_events=[
            FixedEvent(event_id="F1", title="Hoc sang", day_of_week=["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"], start_time="07:00", end_time="11:30", category="ACADEMIC_CLASS"),
            FixedEvent(event_id="F2", title="Hoc chieu", day_of_week=["Wednesday", "Thursday", "Friday"], start_time="13:15", end_time="16:30", category="ACADEMIC_CLASS"),
            FixedEvent(event_id="F3", title="An toi", day_of_week="ALL", start_time="18:15", end_time="20:30", category="MEAL"),
        ],
        focus_preference="BALANCED",
        estimate_habit="SOMETIMES",
    )
    # Simulate an imperfect LLM plan that (a) wrapped Tue -> Next Tuesday and (b) omitted Lịch Sử 45p
    imperfect_plan = ChatBrainPlan(
        action="ADD_TASKS",
        reply_vi="Đã thêm các công việc.",
        tasks_to_add=[
            BrainTaskSpec(title="Soạn bài Hóa", duration_min=60, deadline_day="Next Tuesday", deadline_time="22:00"),
            BrainTaskSpec(title="Làm đề cương ôn thi Toán", duration_min=180, deadline_day="Wednesday", deadline_time="23:00"),
            BrainTaskSpec(title="Làm bài tập Vật Lý", duration_min=120, deadline_day="Thursday", deadline_time="17:00"),
            BrainTaskSpec(title="Viết bài nghị luận Văn", duration_min=120, deadline_day="Friday", deadline_time="06:30"),
            BrainTaskSpec(title="Làm đề Tiếng Anh", duration_min=90, deadline_day="Friday", deadline_time="22:00"),
        ],
    )

    payload = {
        "prompt": prompt,
        "commitments": prof.model_dump(mode="json"),
        "tasks": [],
        "pinned_blocks": [],
        "propose_options": True,
        "auto_save": False,
    }
    def _run_inner(inner_p):
        return execute_brain_plan(
            plan=imperfect_plan,
            meta={"model": "test-mock", "latency_ms": 1.0},
            profile=prof,
            tasks_raw=[],
            pinned_raw=[],
            completed_blocks={},
            algorithm="SCORED_GREEDY",
            workspace_id="test_batch",
            auto_save=False,
            now_day="Wednesday",
            t0=0.0,
            last_task_id=None,
            finalize_fn=lambda **kw: _finalize_solve_and_package(
                algorithm="SCORED_GREEDY", workspace_id="test_batch", auto_save=False, t0=0.0, **kw
            ),
            past_time_checker=_build_past_time_clarification,
            disruption_handler=None,
            payload=inner_p,
        )

    wrapped = intercept_chat_turn_for_options(payload, _run_inner)
    assert wrapped["status"] == "PROPOSED_OPTIONS"
    assert "Soạn bài Hóa" in wrapped["reply_vi"] and "quá hạn" in wrapped["reply_vi"]

    opts = wrapped["proposal_bundle"]["options"]
    assert len(opts) >= 2
    for opt in opts:
        assert opt["unplaced_target_ids"] == [], f"Unexpected unplaced targets in {opt['title_vi']}: {opt['unplaced_target_ids']}"
        titles = {t["title"] for t in opt["tasks"]}
        assert "Làm đề cương ôn thi Toán" in titles
        assert "Viết bài nghị luận Văn" in titles
        hist = next((t for t in opt["tasks"] if "Lịch Sử" in t["title"]), None)
        assert hist is not None and hist["duration_min"] == 45
        assert "Soạn bài Hóa" not in titles  # skipped cleanly as past-due with explicit warning
        lines_txt = "\n".join(opt["changes_vi"])
        assert "Toán" in lines_txt and "Văn" in lines_txt and "Lịch Sử" in lines_txt

    # Also ensure unplaced warning appears explicitly in changes_vi when a task genuinely cannot fit
    tight_prof = CommitmentsProfile(
        student_id="TIGHT_WARN",
        planning_week_start="2026-11-30T00:00:00+07:00",
        now="2026-12-02T22:00:00+07:00",
        horizon_days=7,
        sleep_schedule=SleepSchedule(daily_start_time="23:00", daily_end_time="06:00", is_hard_lock=True),
    )
    t_fit = Task(task_id="T_FIT", title="Đọc tài liệu", duration_min=30, deadline_day="Thursday", deadline_time="23:59")
    t_imp = Task(task_id="T_IMP", title="Đề cương 3 tiếng", duration_min=180, deadline_day="Wednesday", deadline_time="23:00")
    partial_opts = generate_schedule_proposal_options(
        candidate_profile=tight_prof,
        baseline_tasks_raw=[],
        candidate_tasks_raw=[t_fit.model_dump(mode="json"), t_imp.model_dump(mode="json")],
        baseline_pinned_raw=[],
        candidate_pinned_raw=[],
        baseline_blocks_raw=[],
        explicit_target_ids=["T_FIT", "T_IMP"],
    )
    assert partial_opts
    assert "T_IMP" in partial_opts[0]["unplaced_target_ids"]
    assert any("Chưa xếp được" in line and "Đề cương 3 tiếng" in line for line in partial_opts[0]["changes_vi"])


def test_conflict_chip_fast_path_switches_day_for_add_update_and_fixed_event(monkeypatch):
    """Clicking a DEFINITION_OVERLAP chip on a DIFFERENT weekday must apply on that new weekday."""
    from smartschedule.api.chat.handlers import process_chat_turn
    from smartschedule.nlp import chat_brain

    def _no_llm(*args, **kwargs):
        raise AssertionError("Conflict chip fast-path must complete with 0 LLM calls")

    monkeypatch.setattr(chat_brain, "plan_chat_turn_with_llm", _no_llm)

    prof = {
        "planning_week_start": "2026-11-30T00:00:00+07:00",
        "now": "2026-11-30T07:00:00+07:00",
        "horizon_days": 7,
        "sleep_schedule": {"daily_start_time": "23:00", "daily_end_time": "06:00", "is_hard_lock": True},
        "fixed_events": [
            {
                "event_id": "CLS_MON",
                "title": "Lớp sáng thứ 2",
                "day_of_week": "Monday",
                "start_time": "09:00",
                "end_time": "11:00",
                "category": "ACADEMIC_CLASS",
            }
        ],
    }

    # 1. ADD_TASK pending_draft (Monday) -> chip clicked for Thứ 4 (Wednesday)
    r_add = process_chat_turn(
        {
            "prompt": "Ôn Giải Tích Thứ 4 14:00 - 15:30",
            "commitments": prof,
            "tasks": [],
            "pinned_blocks": [],
            "pending_draft": {
                "intent": "LLM_FOLLOWUP",
                "partial_task": {
                    "title": "Ôn Giải Tích",
                    "duration_min": 90,
                    "deadline_day": "Monday",
                    "category": "ASSIGNMENT",
                    "priority": 3,
                    "cognitive_load": 2,
                },
            },
        }
    )
    assert r_add["intent"] == "ADD_TASK", r_add
    assert len(r_add["updated_tasks"]) == 1
    added_t = r_add["updated_tasks"][0]
    assert added_t["deadline_day"] == "Wednesday"
    assert added_t["duration_min"] == 90
    assert any(b["task_id"] == added_t["task_id"] and b["day"] == "Wednesday" for b in r_add["schedule"]["blocks"])

    # 2. UPDATE_TASK pending_draft -> chip clicked for Thứ 5 (Thursday)
    r_upd = process_chat_turn(
        {
            "prompt": "Học Toán Thứ 5 14:00 - 15:30",
            "commitments": prof,
            "tasks": [
                {
                    "task_id": "T_MATH",
                    "title": "Học Toán",
                    "duration_min": 90,
                    "deadline_day": "Monday",
                    "deadline_time": "23:00",
                    "category": "ASSIGNMENT",
                    "priority": 3,
                    "cognitive_load": 2,
                }
            ],
            "pinned_blocks": [],
            "pending_draft": {
                "intent": "LLM_FOLLOWUP",
                "action": "UPDATE_TASK",
                "pending_task_update": {
                    "target_task_id": "T_MATH",
                    "target_title_hint": "Học Toán",
                    "new_deadline_day": "Monday",
                    "new_start_after_day": "Monday",
                    "new_start_after_time": "09:00",
                },
            },
        }
    )
    assert r_upd["intent"] in ("ADJUST_DEADLINE", "UPDATE_TASK"), r_upd
    upd_t = next(t for t in r_upd["updated_tasks"] if t["task_id"] == "T_MATH")
    assert upd_t["deadline_day"] == "Thursday"
    assert "2026-12-03T14:00" in str(upd_t.get("start_after") or "")
    assert any(b["task_id"] == "T_MATH" and b["day"] == "Thursday" for b in r_upd["schedule"]["blocks"])

    # 3. ADD_FIXED_EVENT pending_draft -> chip clicked for Thứ 6 (Friday)
    r_fe = process_chat_turn(
        {
            "prompt": "Lịch lặp Tiếng Anh hằng tuần Thứ 6 19:00 - 20:30",
            "commitments": prof,
            "tasks": [],
            "pinned_blocks": [],
            "pending_draft": {
                "intent": "LLM_FOLLOWUP",
                "target_kind": "FIXED_EVENT",
                "partial_fixed_event": {
                    "title": "Tiếng Anh",
                    "day_of_week": "Monday",
                    "category": "ACADEMIC_CLASS",
                },
            },
        }
    )
    assert r_fe["intent"] in ("ADD_FIXED_EVENT", "ADD_RECURRING"), r_fe
    added_fe = next(
        (ev for ev in (r_fe["updated_commitments"].get("fixed_events") or []) if ev.get("title") == "Tiếng Anh"),
        None,
    )
    assert added_fe is not None
    assert added_fe["day_of_week"] in ("Friday", ["Friday"])
    assert added_fe["start_time"] == "19:00" and added_fe["end_time"] == "20:30"


def test_conflict_check_rearranges_multiple_unhighlighted_blocks_before_failing():
    """
    When an interval overlaps UNHIGHLIGHTED blocks, both validator and workbench drop
    must first try rearranging multiple unhighlighted blocks before reporting conflict;
    if the overlapped block is HIGHLIGHTED (PINNED), it must reject with DEFINITION_OVERLAP.
    """
    import time
    from smartschedule.core.models import CommitmentsProfile, SleepSchedule, FixedEvent, Task, ScheduleBlock
    from smartschedule.api.chat.brain_executor import validate_fixed_interval_against_definition
    from smartschedule.api.chat.schedule_options import execute_workbench_drop_place

    prof = CommitmentsProfile(
        student_id="UNHI_MULTI",
        planning_week_start="2026-11-30T00:00:00+07:00",
        now="2026-12-02T08:00:00+07:00",
        horizon_days=7,
        sleep_schedule=SleepSchedule(daily_start_time="23:00", daily_end_time="06:00", is_hard_lock=True),
        fixed_events=[
            # Leave Thursday open 08:00-14:00 (6h) and busy 14:00-23:00, so Thu 08:00-14:00 fits 2h+2h+2h,
            # forcing B1(08-10) -> moving shifts B2(10-12) or vice versa, and Friday open.
            FixedEvent(event_id="THU_BUSY", title="Thực hành", day_of_week="Thursday", start_time="14:00", end_time="23:00", category="ACADEMIC_CLASS"),
        ],
    )
    t1 = Task(task_id="T_U1", title="Đọc chương 1", duration_min=120, deadline_day="Friday", deadline_time="23:00")
    t2 = Task(task_id="T_U2", title="Làm lab 2", duration_min=120, deadline_day="Friday", deadline_time="23:00")
    t_tray = Task(task_id="T_NEW", title="Họp nhóm", duration_min=120, deadline_day="Thursday", deadline_time="14:00")
    # Thursday = day 3 -> slots 3*96 = 288. 08:00 = +32 = 320..328 (2h), 10:00 = 328..336 (2h)
    b1 = ScheduleBlock(
        block_id="T_U1_P1", task_id="T_U1", title="Đọc chương 1", day="Thursday",
        start_time="08:00", end_time="10:00", start_slot=320, end_slot=328, duration_min=120, state="ACCEPTED"
    )
    b2 = ScheduleBlock(
        block_id="T_U2_P1", task_id="T_U2", title="Làm lab 2", day="Thursday",
        start_time="10:00", end_time="12:00", start_slot=328, end_slot=336, duration_min=120, state="ACCEPTED"
    )

    tasks_raw = [t1.model_dump(mode="json"), t2.model_dump(mode="json")]
    blocks_raw = [b1.model_dump(mode="json"), b2.model_dump(mode="json")]

    # Case 1: Overlap with UNHIGHLIGHTED B1 when B1+B2 can rearrange cleanly -> allowed (returns None)
    resp_unhi = validate_fixed_interval_against_definition(
        title="Họp nhóm",
        days_to_check=["Thursday"],
        start_time="08:00",
        end_time="10:00",
        duration_min=120,
        profile=prof,
        pinned_raw=[],
        now_day="Wednesday",
        intent="ADD_TASK",
        t0=time.perf_counter(),
        meta=None,
        blocks_raw=blocks_raw,
        tasks_raw=tasks_raw,
    )
    assert resp_unhi is None, f"Expected movable unhighlighted rearrangement to pass, got {resp_unhi}"

    # Case 2: Overlap with HIGHLIGHTED (PINNED) B1 -> rejected with DEFINITION_OVERLAP
    resp_pin = validate_fixed_interval_against_definition(
        title="Họp nhóm",
        days_to_check=["Thursday"],
        start_time="08:00",
        end_time="10:00",
        duration_min=120,
        profile=prof,
        pinned_raw=[b1.model_copy(update={"state": "PINNED"}).model_dump(mode="json")],
        now_day="Wednesday",
        intent="ADD_TASK",
        t0=time.perf_counter(),
        meta=None,
        blocks_raw=blocks_raw,
        tasks_raw=tasks_raw,
    )
    assert resp_pin is not None and resp_pin.get("conflict") == "DEFINITION_OVERLAP"

    # Case 3: Workbench drop onto B1 (08:00) while Thursday has 06:00-08:00 + 10:00-14:00 (forcing multi-unhighlighted repack)
    b_early = ScheduleBlock(
        block_id="T_U2_P1", task_id="T_U2", title="Làm lab 2", day="Thursday",
        start_time="10:00", end_time="14:00", start_slot=328, end_slot=344, duration_min=240, state="ACCEPTED"
    )
    t2_4h = Task(task_id="T_U2", title="Làm lab 2", duration_min=240, deadline_day="Friday", deadline_time="23:00")
    drop_res = execute_workbench_drop_place(
        {
            "commitments": prof.model_dump(mode="json"),
            "tasks": [t1.model_dump(mode="json"), t2_4h.model_dump(mode="json"), t_tray.model_dump(mode="json")],
            "scheduled_blocks": [b1.model_dump(mode="json"), b_early.model_dump(mode="json")],
            "tray_cells": [
                {"cell_id": "T_NEW_P1", "task_id": "T_NEW", "title": "Họp nhóm", "duration_min": 120, "category": "DEADLINE"}
            ],
            "highlighted_block_ids": [],
            "source": "TRAY",
            "item_id": "T_NEW_P1",
            "target_day": 3,
            "target_start_slot": 320,
        }
    )
    assert drop_res["ok"] is True, drop_res
    assert drop_res["tray_cells"] == [], f"Expected multi-unhighlighted repack to keep tray empty: {drop_res['tray_cells']}"
    placed_ids = {b["task_id"] for b in drop_res["scheduled_blocks"]}
    assert placed_ids == {"T_NEW", "T_U1", "T_U2"}


def test_suggest_block_moves_tier2_unpinned_and_overload_preserves_pins():
    """
    When all within-deadline slots are occupied by unhighlighted blocks, suggest_block_moves
    should suggest Tier-2 moves (rearranging unhighlighted blocks) while respecting PINNED blocks;
    and preview_overload_resolution must preserve PINNED block slots.
    """
    from smartschedule.core.models import CommitmentsProfile, SleepSchedule, FixedEvent, Task, ScheduleBlock
    from smartschedule.core.controller import ScheduleController

    # Thursday open only 08:00-14:00 (08-10 = T_MOVE, 10-12 = T_U1 unpinned, 12-14 = T_PINNED pinned), Friday open.
    # T_MOVE deadline is Thursday 14:00, so zero Tier-1 within-deadline slots exist,
    # whereas moving T_MOVE to 10:00-12:00 (displacing T_U1 to Friday) stays within Thursday 14:00!
    prof = CommitmentsProfile(
        student_id="MOVE_T2",
        planning_week_start="2026-11-30T00:00:00+07:00",
        now="2026-12-03T06:30:00+07:00",  # Thursday morning
        horizon_days=7,
        sleep_schedule=SleepSchedule(daily_start_time="23:00", daily_end_time="06:00", is_hard_lock=True),
        fixed_events=[
            FixedEvent(event_id="THU_PM", title="Chiều bận", day_of_week="Thursday", start_time="14:00", end_time="23:00", category="ACADEMIC_CLASS"),
            FixedEvent(event_id="THU_AM_EARLY", title="Sáng sớm bận", day_of_week="Thursday", start_time="06:00", end_time="08:00", category="ACADEMIC_CLASS"),
        ],
    )
    t_move = Task(task_id="T_MOVE", title="Báo cáo", duration_min=120, deadline_day="Thursday", deadline_time="14:00")
    t_u1 = Task(task_id="T_U1", title="Đọc sách", duration_min=120, deadline_day="Friday", deadline_time="23:00")
    t_pin = Task(task_id="T_PIN", title="Họp chốt", duration_min=120, deadline_day="Thursday", deadline_time="14:00")

    b_move = ScheduleBlock(
        block_id="T_MOVE_P1", task_id="T_MOVE", title="Báo cáo", day="Thursday",
        start_time="08:00", end_time="10:00", start_slot=320, end_slot=328, duration_min=120,
        deadline_slot=344, state="ACCEPTED",
    )
    b_u1 = ScheduleBlock(
        block_id="T_U1_P1", task_id="T_U1", title="Đọc sách", day="Thursday",
        start_time="10:00", end_time="12:00", start_slot=328, end_slot=336, duration_min=120,
        deadline_slot=476, state="ACCEPTED",
    )
    b_pin = ScheduleBlock(
        block_id="T_PIN_P1", task_id="T_PIN", title="Họp chốt", day="Thursday",
        start_time="12:00", end_time="14:00", start_slot=336, end_slot=344, duration_min=120,
        deadline_slot=344, state="PINNED",
    )

    res = ScheduleController.suggest_block_moves(
        profile=prof,
        tasks=[t_move, t_u1, t_pin],
        current_blocks=[b_move, b_u1, b_pin],
        block_id="T_MOVE_P1",
        max_suggestions=3,
        pinned_blocks=[b_pin],
    )
    assert res["ok"] is True
    sugs = res["suggestions"]
    assert len(sugs) >= 1
    assert any(
        s["day"] == "Thursday"
        and 320 < s["start_slot"] < 336
        and s["end_slot"] <= 336
        and not s["extends_deadline"]
        and s.get("displaces_unpinned") is True
        for s in sugs
    ), f"Expected Tier-2 Thursday within-deadline move displacing unpinned T_U1, got: {sugs}"
    assert all(s["start_slot"] != 336 for s in sugs), f"Must never overwrite PINNED slot 336: {sugs}"

    # Verify preview_overload_resolution preserves pinned_blocks
    t_huge = Task(task_id="T_HUGE", title="Đề án lớn", duration_min=600, deadline_day="Thursday", deadline_time="14:00")
    sched_pre, _ = ScheduleController.solve_schedule(prof, [t_move, t_pin, t_huge], algorithm="SCORED_GREEDY", pinned_blocks=[b_pin])
    if sched_pre.overload and sched_pre.overload.options:
        opt = sched_pre.overload.options[0]
        prev = ScheduleController.preview_overload_resolution(
            profile=prof,
            tasks=[t_move, t_pin, t_huge],
            algorithm="SCORED_GREEDY",
            option_id=opt["id"],
            option_code=opt["code"],
            target_task_id=opt["task"],
            pinned_blocks=[b_pin],
        )
        pin_after = next((b for b in prev["blocks"] if b["task_id"] == "T_PIN"), None)
        if pin_after is not None:
            assert pin_after["start_slot"] == 336 and pin_after["end_slot"] == 344


def test_weekend_multitask_with_order_and_habit_does_not_hijack_or_wipe_schedule(monkeypatch):
    """
    Regression test for multi-task + habit creation containing phrases like
    '(phải làm đúng thứ tự)', 'cái này phải làm liền một mạch', and 'Với mình muốn duy trì thói quen...':
      - Must NOT be misclassified by is_schedule_modification_prompt / _NEG_DAY_EXCLUSION_RE ('đúng thứ tự' != 'đừng Thứ Tư')
      - Must NOT overwrite existing tasks or lose existing fixed_events
      - Must wire sequential dependency (Làm slide -> Tập thuyết trình), avoid duplicate tasks, and add PersonalHabit cleanly
    """
    from smartschedule.api.chat import handlers
    from smartschedule.api.chat.schedule_edit_handler import _extract_excluded_days, is_schedule_modification_prompt
    from smartschedule.api.chat.schedule_options import intercept_chat_turn_for_options
    from smartschedule.nlp.chat_brain import BrainProfileSpec, BrainTaskSpec, ChatBrainPlan

    prompt = (
        "Cuối tuần mình có thêm 2 việc: Nhóm Tin học phải làm slide 1 tiếng rưỡi rồi xong mới tập thuyết trình 1 tiếng "
        "(phải làm đúng thứ tự), hạn 21h tối Chủ Nhật. Làm 1 đề thi thử Lý 2 tiếng, cái này phải làm liền một mạch "
        "không cắt nhỏ nhé, hạn 22h Chủ Nhật. Với mình muốn duy trì thói quen học flashcard từ vựng 30 phút, 5 buổi một tuần."
    )
    existing_tasks = [
        {"task_id": "T_MATH", "title": "Làm đề cương ôn thi Toán", "duration_min": 180, "deadline_day": "Wednesday", "deadline_time": "23:00", "priority": 4, "cognitive_load": 3, "is_splittable": True, "min_chunk_min": 45, "max_chunk_min": 60},
        {"task_id": "T_PHYS", "title": "Làm bài tập Vật Lý", "duration_min": 120, "deadline_day": "Thursday", "deadline_time": "17:00", "priority": 3, "cognitive_load": 2, "is_splittable": True, "min_chunk_min": 45, "max_chunk_min": 60},
        {"task_id": "T_LIT", "title": "Viết bài nghị luận Văn", "duration_min": 120, "deadline_day": "Friday", "deadline_time": "06:30", "priority": 3, "cognitive_load": 2, "is_splittable": True, "min_chunk_min": 45, "max_chunk_min": 60},
        {"task_id": "T_ENG", "title": "Làm đề Tiếng Anh", "duration_min": 90, "deadline_day": "Friday", "deadline_time": "22:00", "priority": 3, "cognitive_load": 2, "is_splittable": True, "min_chunk_min": 30, "max_chunk_min": 45},
        {"task_id": "T_HIST", "title": "Học bài kiểm tra 15 phút Lịch Sử", "duration_min": 45, "deadline_day": "Friday", "deadline_time": "23:59", "priority": 3, "cognitive_load": 2},
    ]

    assert _extract_excluded_days(prompt, "Wednesday") == []
    assert is_schedule_modification_prompt(prompt, has_tasks_or_proposal=True, tasks_raw=existing_tasks, last_task_id="T_MATH") is False

    fake_plan = ChatBrainPlan(
        action="ADD_TASKS",
        additional_actions=["UPDATE_PROFILE"],
        reply_vi="Đã thêm 2 việc cuối tuần và thói quen học flashcard.",
        tasks_to_add=[
            BrainTaskSpec(title="Làm slide Tin học", duration_min=90, deadline_day="Sunday", deadline_time="21:00", category="PROJECT", cognitive_load=2, is_splittable=True),
            BrainTaskSpec(title="Tập thuyết trình", duration_min=60, deadline_day="Sunday", deadline_time="21:00", category="PROJECT", cognitive_load=2, is_splittable=True),
            BrainTaskSpec(title="Làm đề thi thử Lý", duration_min=120, deadline_day="Sunday", deadline_time="22:00", category="EXAM", cognitive_load=3, is_splittable=False),
        ],
        profile_update=BrainProfileSpec(add_habit_name="Học flashcard từ vựng", add_habit_window="ANYTIME", add_habit_freq=5, add_habit_dur=30),
    )
    monkeypatch.setattr(handlers, "plan_chat_turn_with_llm", lambda **kwargs: (fake_plan, {"model_used": "fake-deepseek", "provider": "deepseek", "parse_ms": 1.0}))

    prof = {
        "planning_week_start": "2026-11-30T00:00:00+07:00",
        "now": "2026-12-02T11:41:00+07:00",
        "horizon_days": 7,
        "sleep_schedule": {"daily_start_time": "23:00", "daily_end_time": "06:00", "is_hard_lock": True},
        "fixed_events": [
            {"event_id": "CK1", "title": "Học chính khóa", "day_of_week": ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday"], "start_time": "07:00", "end_time": "11:30", "category": "ACADEMIC_CLASS"},
            {"event_id": "CK2", "title": "Học chính khóa", "day_of_week": ["Monday","Wednesday"], "start_time": "13:30", "end_time": "16:30", "category": "ACADEMIC_CLASS"},
            {"event_id": "FE_TOAN", "title": "Học thêm Toán", "day_of_week": ["Monday","Thursday"], "start_time": "18:00", "end_time": "20:00", "category": "ACADEMIC_CLASS"},
            {"event_id": "FE_LY", "title": "Học thêm Lý", "day_of_week": ["Tuesday","Friday"], "start_time": "14:00", "end_time": "16:00", "category": "ACADEMIC_CLASS"},
            {"event_id": "FE_ENG1", "title": "Học thêm Tiếng Anh", "day_of_week": ["Tuesday","Friday"], "start_time": "18:30", "end_time": "20:30", "category": "ACADEMIC_CLASS"},
            {"event_id": "FE_ENG2", "title": "Học thêm Tiếng Anh", "day_of_week": ["Sunday"], "start_time": "08:00", "end_time": "10:30", "category": "ACADEMIC_CLASS"},
            {"event_id": "FE_BALL", "title": "Đá bóng với lớp", "day_of_week": ["Saturday"], "start_time": "16:00", "end_time": "17:30", "category": "CLUB_ACTIVITY"},
        ],
    }
    cur_sched = {
        "blocks": [
            {"block_id": "B1", "task_id": "T_MATH", "title": "Làm đề cương ôn thi Toán", "day": "Wednesday", "start_time": "12:00", "end_time": "12:45", "start_slot": 240, "end_slot": 243},
            {"block_id": "B2", "task_id": "T_PHYS", "title": "Làm bài tập Vật Lý", "day": "Wednesday", "start_time": "16:45", "end_time": "17:30", "start_slot": 259, "end_slot": 262},
        ]
    }
    res = intercept_chat_turn_for_options(
        {
            "prompt": prompt,
            "commitments": prof,
            "tasks": existing_tasks,
            "pinned_blocks": [],
            "current_schedule": cur_sched,
            "last_task_id": "T_MATH",
            "auto_save": False,
            "propose_options": True,
        },
        run_inner_turn=handlers.process_chat_turn,
    )
    assert res["status"] == "PROPOSED_OPTIONS"
    pb = res["proposal_bundle"]
    assert len(pb["candidate_commitments"]["fixed_events"]) == 7  # exact 7 fixed events preserved, no bogus 21h habit FixedEvent
    habits = pb["candidate_commitments"]["personal_habits"]
    assert any(h["name"] == "Học flashcard từ vựng" and h["frequency_per_week"] == 5 and h["duration_min"] == 30 for h in habits)
    cand_tasks = pb["candidate_tasks"]
    assert len(cand_tasks) == 8  # 5 existing + 3 new, zero duplicate recovery specs
    slide_t = next(t for t in cand_tasks if t["title"] == "Làm slide Tin học")
    pres_t = next(t for t in cand_tasks if t["title"] == "Tập thuyết trình")
    exam_t = next(t for t in cand_tasks if t["title"] == "Làm đề thi thử Lý")
    assert pres_t["depends_on"] == [slide_t["task_id"]]
    assert exam_t["is_splittable"] is False
    # Existing tasks untouched
    math_t = next(t for t in cand_tasks if t["task_id"] == "T_MATH")
    assert math_t["duration_min"] == 180 and math_t["deadline_day"] == "Wednesday" and not math_t.get("avoid_days")
    assert pb["options"] and pb["options"][0]["unplaced_target_ids"] == []


def test_conflict_resolution_chip_previews_before_saving_even_for_add_recurring():
    """Clicking a DEFINITION_OVERLAP chip must open preview options instead of saving immediately."""
    ws_id = "test_conflict_preview_before_commit"
    client.delete(f"/api/state?workspace_id={ws_id}")
    comm = {
        "planning_week_start": "2026-11-30T00:00:00+07:00",
        "now": "2026-11-30T08:00:00+07:00",
        "horizon_days": 7,
        "sleep_schedule": {
            "daily_start_time": "23:30",
            "daily_end_time": "06:30",
            "is_hard_lock": True,
        },
        "fixed_events": [
            {
                "event_id": "FE_CLASS",
                "title": "Học chính khóa",
                "days": ["Monday", "Wednesday"],
                "start_time": "07:00",
                "end_time": "11:30",
                "category": "CLASS",
            }
        ],
        "personal_habits": [],
    }

    # Case A: Fixed-clock task overlaps FE_CLASS -> conflict chips carry is_conflict_fix=True
    r_task_conflict = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Học giải tích từ 08:00 đến 10:00 Thứ Hai",
            "mode_hint": "ADD_TASK",
            "commitments": comm,
            "tasks": [],
            "pinned_blocks": [],
            "workspace_id": ws_id,
            "propose_options": "SMART",
            "auto_save": True,
        },
    ).json()
    assert r_task_conflict["status"] == "NEEDS_CLARIFICATION"
    assert r_task_conflict.get("conflict") == "DEFINITION_OVERLAP"
    chips_a = r_task_conflict.get("quick_chips") or []
    assert len(chips_a) >= 1
    assert all(ch.get("is_conflict_fix") is True for ch in chips_a)

    # Replaying chip with preview_conflict_resolution=True must NOT auto-apply even under SMART mode
    r_task_preview = client.post(
        "/api/chat/turn",
        json={
            "prompt": chips_a[0]["prompt"],
            "commitments": comm,
            "tasks": [],
            "pinned_blocks": [],
            "workspace_id": ws_id,
            "propose_options": "SMART",
            "preview_conflict_resolution": True,
            "auto_save": True,
        },
    ).json()
    assert r_task_preview["status"] == "PROPOSED_OPTIONS"
    assert r_task_preview.get("open_preview_modal") is True
    assert len(r_task_preview["proposal_bundle"]["options"]) >= 1
    assert client.get(f"/api/state?workspace_id={ws_id}").json()["exists"] is False

    # Case B: Fixed recurring event overlaps FE_CLASS -> chip replay stays PROPOSED_OPTIONS with highlight_fixed_ids
    r_fe_conflict = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Thêm lịch cố định Học thêm Anh từ 08:00 đến 10:00 Thứ Hai",
            "mode_hint": "ADD_RECURRING",
            "commitments": comm,
            "tasks": [],
            "pinned_blocks": [],
            "workspace_id": ws_id,
            "propose_options": "SMART",
            "auto_save": True,
        },
    ).json()
    assert r_fe_conflict["status"] == "NEEDS_CLARIFICATION"
    assert r_fe_conflict.get("conflict") == "DEFINITION_OVERLAP"
    chips_b = r_fe_conflict.get("quick_chips") or []
    assert len(chips_b) >= 1
    assert all(ch.get("is_conflict_fix") is True for ch in chips_b)

    r_fe_preview = client.post(
        "/api/chat/turn",
        json={
            "prompt": chips_b[0]["prompt"],
            "mode_hint": "ADD_RECURRING",
            "commitments": comm,
            "tasks": [],
            "pinned_blocks": [],
            "workspace_id": ws_id,
            "propose_options": "SMART",
            "preview_conflict_resolution": True,
            "auto_save": True,
        },
    ).json()
    assert r_fe_preview["status"] == "PROPOSED_OPTIONS"
    assert r_fe_preview.get("open_preview_modal") is True
    assert len(r_fe_preview["updated_commitments"]["fixed_events"]) == 1  # baseline preserved
    fe_opts = r_fe_preview["proposal_bundle"]["options"]
    assert len(fe_opts) >= 1
    assert len(fe_opts[0].get("highlight_fixed_ids") or []) >= 1
    assert len(r_fe_preview["proposal_bundle"]["candidate_commitments"]["fixed_events"]) == 2
    assert client.get(f"/api/state?workspace_id={ws_id}").json()["exists"] is False









