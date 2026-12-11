"""
Dedicated tests for Feature F4:
  - Manual Workbench (2/3-1/3 drag-drop collision, 2-tier Highlight lock, Mini-Chat SPLIT/MERGE/RESIZE/AUTO_PLACE)
  - Past-deadline validation in Tray cell editor
  - 10-Step Undo ring buffer, clean chained Toast/Topbar Undo button (without step counter), and Ctrl+Z shortcut
"""

from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from smartschedule.api.app import app
from smartschedule.api.chat.schedule_options import execute_workbench_chat_tool, execute_workbench_drop_place

ROOT_DIR = Path(__file__).resolve().parents[2]
UI_DIR = ROOT_DIR / "smartschedule" / "ui"
JS_DIR = UI_DIR / "js"


def _real_week_comm():
    now = datetime.now()
    monday = (now - timedelta(days=now.weekday())).strftime("%Y-%m-%d")
    dl = (now + timedelta(days=3)).replace(hour=22, minute=0, second=0, microsecond=0).isoformat(timespec="seconds")
    comm = {
        "week_start_date": monday,
        "horizon_days": 14,
        "sleep_schedule": {"daily_start_time": "23:30", "daily_end_time": "06:30", "is_hard_lock": True},
        "fixed_events": [
            {
                "event_id": "FE_CLS",
                "title": "Lớp Toán cố định",
                "day_of_week": "Saturday",
                "start_time": "08:00",
                "end_time": "10:00",
                "category": "ACADEMIC_CLASS",
            }
        ],
        "focus_preference": "BALANCED",
    }
    return comm, dl


def test_undo_ring_buffer_max_10_steps_lifo():
    js = f"""
import assert from 'node:assert/strict';
import {{ clearUndoHistory, pushUndoSnapshot, popUndoSnapshot, canUndo }} from {(JS_DIR / 'undo-history.js').as_uri()!r};

clearUndoHistory();
assert.equal(canUndo(), false);

const fakeState = {{
  commitments: {{ horizon_days: 7 }},
  tasks: [],
  pinnedBlocks: [],
  completedBlocks: {{}},
  completedHistory: [],
  unconfirmedPastBlocks: [],
  incompletePastLogs: [],
  deferredUnplacedItems: [],
  currentSchedule: null,
  edgeCaseBanner: null,
  chatMessages: [],
  copilotMessages: [],
}};

for (let i = 1; i <= 12; i++) {{
  fakeState.tasks = [{{ task_id: 'T_' + i }}];
  pushUndoSnapshot(fakeState, 'step ' + i);
}}
fakeState.tasks = [{{ task_id: 'T_FINAL' }}];
assert.equal(canUndo(), true);

const poppedLabels = [];
while (canUndo()) {{
  const entry = popUndoSnapshot(fakeState);
  poppedLabels.push(entry.actionLabel);
}}
assert.equal(poppedLabels.length, 10);
assert.equal(poppedLabels[0], 'step 12');
assert.equal(poppedLabels[9], 'step 3');
assert.equal(fakeState.tasks[0].task_id, 'T_3');
assert.equal(canUndo(), false);
assert.equal(popUndoSnapshot(fakeState), null);
console.log(JSON.stringify({{ ok: true, count: poppedLabels.length }}));
"""
    proc = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, check=True)
    assert json.loads(proc.stdout.strip())["ok"] is True


def test_undo_ui_contracts_clean_no_counter_and_chained():
    index_html = (UI_DIR / "index.html").read_text(encoding="utf-8")
    app_js = (UI_DIR / "app.js").read_text(encoding="utf-8")
    wb_js = (JS_DIR / "chat-options-workbench.js").read_text(encoding="utf-8")

    # Topbar Undo button exists, starts hidden, and has clean label without '(N)' step counter
    assert 'id="btnTopbarUndo"' in index_html
    assert "còn N bước" not in app_js
    assert "canUndo() ? { onUndo: handleUndo } : undefined" in app_js
    assert "undoBtn.hidden = !hasUndo" in app_js
    assert 'String(ev.key || "").toLowerCase() !== "z"' in app_js

    # Past-due guard present in Workbench deadline editor
    assert "new Date(candidateIso).getTime() <= Date.now()" in wb_js

    # Node syntax checks on edited JS modules
    for p in (UI_DIR / "app.js", JS_DIR / "chat-options-workbench.js", JS_DIR / "undo-history.js"):
        proc = subprocess.run(["node", "--check", str(p)], capture_output=True, text=True, check=False)
        assert proc.returncode == 0, f"Syntax error in {p}: {proc.stderr}"


def test_workbench_minichat_split_from_tray_and_directly_from_calendar():
    comm, dl = _real_week_comm()

    # Case A: SPLIT directly from Left 2/3 Calendar block (also removes Highlight lock)
    res_cal_split = execute_workbench_chat_tool(
        {
            "prompt": "Tách Giải tích thành 2 phần",
            "commitments": comm,
            "scheduled_blocks": [
                {
                    "block_id": "BLK_MATH",
                    "task_id": "T_MATH",
                    "title": "Ôn tập Giải tích",
                    "duration_min": 90,
                    "day": "Saturday",
                    "start_time": "14:00",
                    "end_time": "15:30",
                    "start_slot": 5 * 96 + 56,
                    "end_slot": 5 * 96 + 62,
                    "due": dl,
                }
            ],
            "tray_cells": [],
            "highlighted_ids": ["BLK_MATH"],
            "selected_tray_ids": [],
        }
    )
    assert res_cal_split["ok"] is True
    assert res_cal_split["tool_used"] == "SPLIT"
    assert len(res_cal_split["scheduled_blocks"]) == 0
    assert "BLK_MATH" not in res_cal_split["highlighted_ids"]
    assert len(res_cal_split["tray_cells"]) == 2
    assert sum(c["duration_min"] for c in res_cal_split["tray_cells"]) == 90

    # Case B: MERGE split cells in tray -> HIGHLIGHT toggle -> AUTO_PLACE_TRAY
    c_ids = [c["cell_id"] for c in res_cal_split["tray_cells"]]
    res_merge = execute_workbench_chat_tool(
        {
            "prompt": "Gộp lại thành Ôn Giải tích tổng hợp",
            "commitments": comm,
            "scheduled_blocks": [],
            "tray_cells": res_cal_split["tray_cells"],
            "highlighted_ids": [],
            "selected_tray_ids": c_ids,
        }
    )
    assert res_merge["ok"] is True
    assert res_merge["tool_used"] == "MERGE"
    assert len(res_merge["tray_cells"]) == 1
    assert res_merge["tray_cells"][0]["title"] == "Ôn Giải tích tổng hợp"
    assert res_merge["tray_cells"][0]["duration_min"] == 90


def test_workbench_drop_place_collision_highlight_sleep_fixed_and_soft_rescue():
    comm, dl = _real_week_comm()
    client = TestClient(app)
    plan_res = client.post(
        "/api/plan",
        json={
            "commitments": comm,
            "tasks": [
                {"task_id": "T_LOCK", "title": "Toán khóa Highlight", "duration_min": 60, "due": dl, "priority": 5, "cognitive_load": 3},
                {"task_id": "T_FLEX", "title": "Văn linh hoạt", "duration_min": 60, "due": dl, "priority": 3, "cognitive_load": 1},
            ],
            "algorithm": "SCORED_GREEDY",
        },
    ).json()
    blocks = [b for b in plan_res["blocks"] if b.get("task_id") in ("T_LOCK", "T_FLEX")]
    assert len(blocks) == 2
    b_lock, b_flex = blocks[0], blocks[1]

    # 1. Dropping onto a Highlighted block is strictly blocked
    r_hi = execute_workbench_drop_place(
        {
            "commitments": comm,
            "scheduled_blocks": blocks,
            "tray_cells": [],
            "highlighted_ids": [b_lock["block_id"]],
            "source_type": "CALENDAR",
            "item_id": b_flex["block_id"],
            "day": b_lock["day"],
            "start_time": b_lock["start_time"],
        }
    )
    assert r_hi["ok"] is False
    assert r_hi["collision"]["target_type"] == "HIGHLIGHTED_BLOCK"

    # 2. Dropping onto Sleep schedule (02:00) is strictly blocked
    r_sleep = execute_workbench_drop_place(
        {
            "commitments": comm,
            "scheduled_blocks": blocks,
            "tray_cells": [],
            "highlighted_ids": [],
            "source_type": "CALENDAR",
            "item_id": b_flex["block_id"],
            "day": "Saturday",
            "start_time": "02:00",
        }
    )
    assert r_sleep["ok"] is False
    assert r_sleep["collision"]["blocked"] is True

    # 3. Dropping onto FixedEvent (Saturday 08:30) is strictly blocked
    r_fixed = execute_workbench_drop_place(
        {
            "commitments": comm,
            "scheduled_blocks": blocks,
            "tray_cells": [],
            "highlighted_ids": [],
            "source_type": "CALENDAR",
            "item_id": b_flex["block_id"],
            "day": "Saturday",
            "start_time": "08:30",
        }
    )
    assert r_fixed["ok"] is False
    assert r_fixed["collision"]["blocked"] is True

    # 4. Dropping onto an UNHIGHLIGHTED block succeeds and relocates/rescues displaced task cleanly
    r_soft = execute_workbench_drop_place(
        {
            "commitments": comm,
            "scheduled_blocks": blocks,
            "tray_cells": [],
            "highlighted_ids": [],
            "source_type": "CALENDAR",
            "item_id": b_flex["block_id"],
            "day": b_lock["day"],
            "start_time": b_lock["start_time"],
        }
    )
    assert r_soft["ok"] is True
    assert r_soft["collision"] is None
    total_preserved = len(r_soft["scheduled_blocks"]) + len(r_soft["tray_cells"])
    assert total_preserved == 2


def test_workbench_minichat_explicit_name_beats_ticked_tray_and_splits_phien():
    comm, dl = _real_week_comm()
    res = execute_workbench_chat_tool(
        {
            "prompt": "làm slide thuyết trình CN tách thành 3 phiên trong ngày",
            "commitments": comm,
            "scheduled_blocks": [
                {
                    "block_id": "BLK_SLIDE",
                    "task_id": "ICS-T07",
                    "title": "Làm slide thuyết trình CS252",
                    "duration_min": 105,
                    "day": "Sunday",
                    "start_time": "12:45",
                    "end_time": "14:30",
                    "start_slot": 6 * 96 + 51,
                    "end_slot": 6 * 96 + 58,
                    "due": dl,
                }
            ],
            "tray_cells": [
                {
                    "cell_id": "CELL_READ",
                    "task_id": "T_READ",
                    "title": "Đọc sách (Phần 3/3) + Đọc sách",
                    "duration_min": 105,
                    "due": dl,
                }
            ],
            "highlighted_ids": ["BLK_SLIDE"],
            "selected_tray_ids": ["CELL_READ"],
        }
    )
    assert res["ok"] is True
    assert res["tool_used"] == "SPLIT"
    # Must split the explicitly named CS252 block (NOT the stale ticked reading cell)
    assert len(res["scheduled_blocks"]) == 0
    assert any(c["cell_id"] == "CELL_READ" for c in res["tray_cells"])
    slide_parts = [c for c in res["tray_cells"] if "Làm slide thuyết trình CS252" in c["title"]]
    assert len(slide_parts) == 3
    assert sum(c["duration_min"] for c in slide_parts) == 105

    # When prompt omits task title, fallback cleanly uses the ticked tray cell
    res_ticked = execute_workbench_chat_tool(
        {
            "prompt": "tách thành 3 phiên",
            "commitments": comm,
            "scheduled_blocks": [],
            "tray_cells": [
                {
                    "cell_id": "CELL_READ",
                    "task_id": "T_READ",
                    "title": "Đọc sách",
                    "duration_min": 105,
                    "due": dl,
                }
            ],
            "highlighted_ids": [],
            "selected_tray_ids": ["CELL_READ"],
        }
    )
    assert res_ticked["ok"] is True
    assert len(res_ticked["tray_cells"]) == 3
    assert sum(c["duration_min"] for c in res_ticked["tray_cells"]) == 105


def test_repeated_unhighlighted_drops_keep_week1_tasks_in_week1():
    client = TestClient(app)
    init_res = client.post("/api/workspace/init-real-week", json={"save": False}).json()
    comm = dict(init_res["commitments"])
    comm["now"] = "2026-12-11T14:18:00+07:00"
    comm["horizon_days"] = 14
    ics_text = (ROOT_DIR / "docs" / "demo_kit" / "demo_tkb_full.ics").read_text(encoding="utf-8")
    ics = client.post("/api/import/ics", json={"ics_content": ics_text, "tz_offset_hours": 7}).json()
    comm["fixed_events"] = ics.get("fixed_events", [])
    tasks = ics.get("tasks", [])
    plan = client.post("/api/plan", json={"commitments": comm, "tasks": tasks, "algorithm": "SCORED_GREEDY"}).json()

    blocks = list(plan["blocks"])
    tray = []
    hi = set()
    initial_count = len(blocks)
    assert initial_count >= 4

    for day_lbl, start_hhmm in (("Friday", "19:15"), ("Saturday", "12:45"), ("Saturday", "15:30"), ("Saturday", "19:15")):
        src = next((b for b in blocks if not (b["day"] == day_lbl and b["start_time"] == start_hhmm)), blocks[0])
        res = execute_workbench_drop_place(
            {
                "commitments": comm,
                "scheduled_blocks": blocks,
                "tray_cells": tray,
                "highlighted_ids": list(hi),
                "source_type": "CALENDAR",
                "item_id": src["block_id"],
                "day": day_lbl,
                "start_time": start_hhmm,
                "algorithm": "SCORED_GREEDY",
            }
        )
        assert res["ok"] is True
        blocks = res["scheduled_blocks"]
        tray = res["tray_cells"]
        hi = set(res["highlighted_ids"])
        # Displaced Week-1 blocks must stay in Week 1 instead of silently jumping off-screen to Week 2
        assert all(b["start_slot"] < 672 for b in blocks)
        assert len(blocks) + len(tray) == initial_count


def test_workbench_minichat_same_title_disambiguates_side_and_due_day():
    comm, dl = _real_week_comm()
    left_blocks = [
        {
            "block_id": "BLK_READ_FRI",
            "task_id": "T_READ_L",
            "title": "Đọc sách",
            "duration_min": 60,
            "day": "Friday",
            "start_time": "19:00",
            "end_time": "20:00",
            "start_slot": 4 * 96 + 76,
            "end_slot": 4 * 96 + 80,
            "due": dl,
        }
    ]
    right_cells = [
        {
            "cell_id": "CELL_READ_TUE",
            "task_id": "T_READ_R",
            "title": "Đọc sách",
            "duration_min": 60,
            "deadline_day": None,
            "due": "2026-12-08T23:59:00+07:00",  # Tuesday ISO only
        }
    ]

    # Case 1: User asks to split Tuesday (right tray) -> left Friday block remains untouched
    r_right = execute_workbench_chat_tool(
        {
            "prompt": "tách đọc sách ở hôm thứ 3 (ô phải) thành 2 phiên",
            "commitments": comm,
            "scheduled_blocks": left_blocks,
            "tray_cells": right_cells,
            "highlighted_ids": ["BLK_READ_FRI"],
            "selected_tray_ids": [],
        }
    )
    assert r_right["ok"] is True
    assert len(r_right["scheduled_blocks"]) == 1
    assert r_right["scheduled_blocks"][0]["block_id"] == "BLK_READ_FRI"
    assert len(r_right["tray_cells"]) == 2

    # Case 2: User explicitly asks for left calendar ("lịch trái") -> splits left block, keeps right cell intact
    r_left = execute_workbench_chat_tool(
        {
            "prompt": "tách đọc sách ở lịch trái thành 2 phiên",
            "commitments": comm,
            "scheduled_blocks": left_blocks,
            "tray_cells": right_cells,
            "highlighted_ids": ["BLK_READ_FRI"],
            "selected_tray_ids": ["CELL_READ_TUE"],
        }
    )
    assert r_left["ok"] is True
    assert len(r_left["scheduled_blocks"]) == 0
    assert any(c["cell_id"] == "CELL_READ_TUE" for c in r_left["tray_cells"])
    assert len(r_left["tray_cells"]) == 3

    # Case 3: Day alone ("hôm thứ 6") picks Friday left block over Tuesday right cell
    r_fri = execute_workbench_chat_tool(
        {
            "prompt": "tách đọc sách hôm thứ 6 thành 2 phiên",
            "commitments": comm,
            "scheduled_blocks": left_blocks,
            "tray_cells": right_cells,
            "highlighted_ids": ["BLK_READ_FRI"],
            "selected_tray_ids": [],
        }
    )
    assert r_fri["ok"] is True
    assert len(r_fri["scheduled_blocks"]) == 0
    assert len(r_fri["tray_cells"]) == 3



