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

