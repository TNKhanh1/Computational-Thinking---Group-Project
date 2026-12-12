import json
import re
import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from smartschedule.api.app import app

ROOT = Path(__file__).resolve().parents[2]
UI_DIR = ROOT / "smartschedule" / "ui"
CSS_DIR = UI_DIR / "css"
JS_DIR = UI_DIR / "js"

client = TestClient(app)


def test_css_tokens_zindex_and_gpu_layer_cleanup():
    tokens_css = (CSS_DIR / "tokens.css").read_text(encoding="utf-8")
    shell_css = (CSS_DIR / "shell.css").read_text(encoding="utf-8")
    cal_css = (CSS_DIR / "calendar.css").read_text(encoding="utf-8")
    wb_css = (CSS_DIR / "workbench.css").read_text(encoding="utf-8")

    for var_name in ("--p-border", "--p-surface-2", "--p-text", "--p-ok-bg", "--p-danger", "--progress-strip-h"):
        assert var_name in tokens_css

    modal_z = re.search(r"\.modal-backdrop\s*\{[^}]*z-index:\s*(\d+)", shell_css)
    drawer_z = re.search(r"\.unconfirmed-past-drawer\s*\{[^}]*z-index:\s*(\d+)", wb_css)
    assert modal_z and drawer_z
    assert int(modal_z.group(1)) > int(drawer_z.group(1))

    # Avoid heavy GPU blurs on scrolling sheet / card surfaces
    cal_sheet_match = re.search(r"\.calendar-sheet\s*\{([^}]*)\}", cal_css)
    assert cal_sheet_match and "backdrop-filter" not in cal_sheet_match.group(1)
    card_match = re.search(r"\.card\s*\{([^}]*)\}", tokens_css)
    assert card_match and "backdrop-filter" not in card_match.group(1)
    assert "min-width: 0;" in wb_css


def test_ui_modules_and_preserved_frozen_contracts():
    index_html = (UI_DIR / "index.html").read_text(encoding="utf-8")
    modals_js = (JS_DIR / "modals.js").read_text(encoding="utf-8")
    list_js = (JS_DIR / "render-list.js").read_text(encoding="utf-8")
    cal_js = (JS_DIR / "render-calendar.js").read_text(encoding="utf-8")
    wb_js = (JS_DIR / "chat-options-workbench.js").read_text(encoding="utf-8")
    chat_js = (JS_DIR / "chat-assistant.js").read_text(encoding="utf-8")
    snap_js = (JS_DIR / "calendar-layout-and-snap.js").read_text(encoding="utf-8")
    focus_js = (JS_DIR / "live-focus-bar.js").read_text(encoding="utf-8")

    # Frozen legacy contracts must stay intact
    assert "secFocusTimer" not in modals_js
    assert "btnStartLiveFocusSession" not in modals_js
    assert "onEditFixedEvent" not in cal_js
    assert "Nhấn để chỉnh sửa" not in cal_js
    assert "data-list-timer" not in list_js
    assert "Nền năng lượng sinh học" not in index_html
    assert "Chuyển nhanh tuần" not in index_html

    # Exposed UI controls & modular upgrade entry points
    assert 'id="liveFocusFloatingBar"' in index_html
    assert 'id="chkSettingSmartTriage"' in index_html
    disruption_btn = re.search(r'<button[^>]*id="btnOpenDisruption"[^>]*>', index_html)
    assert disruption_btn and "sr-only" not in disruption_btn.group(0)

    assert "btnModalEditTask" in modals_js
    assert "data-accept-opt-id" in chat_js
    assert "data-list-edit-task" in list_js
    assert "computeDayOverlapLanes" in cal_js and "cal-snap-ghost" in cal_js
    assert "computeDayOverlapLanes" in wb_js and "wb-snap-ghost" in wb_js and "unplacedTasks" in wb_js
    assert "computeDayOverlapLanes" in snap_js and "evaluateSnapPlacement" in snap_js and "findClientDependencyCycle" in snap_js
    assert "computeUnbufferedChunkEstimate" in focus_js and "createLiveFocusController" in focus_js


def test_node_layout_snap_and_cycle_guard_algorithms():
    script = f"""
import assert from 'node:assert/strict';
import {{
  computeDayOverlapLanes,
  buildSlotOccupancyMasks,
  evaluateSnapPlacement,
  findClientDependencyCycle,
}} from {(JS_DIR / 'calendar-layout-and-snap.js').as_uri()!r};
import {{ computeUnbufferedChunkEstimate }} from {(JS_DIR / 'live-focus-bar.js').as_uri()!r};

const lanes = computeDayOverlapLanes([
  {{ id: 'a', startMin: 540, endMin: 600 }},
  {{ id: 'b', startMin: 570, endMin: 630 }},
  {{ id: 'c', startMin: 700, endMin: 760 }},
]);
assert.equal(lanes.get('a').totalLanes, 2);
assert.equal(lanes.get('b').totalLanes, 2);
assert.notEqual(lanes.get('a').lane, lanes.get('b').lane);
assert.equal(lanes.get('c').totalLanes, 1);

const masks = buildSlotOccupancyMasks({{
  horizonDays: 7,
  sleepStartMin: 0,
  sleepEndMin: 360,
  fixedEvents: [{{ day: 0, startMin: 480, endMin: 540, title: 'Class' }}],
  blocks: [{{ blockId: 'S1', startSlot: 40, endSlot: 44, pinned: false, title: 'Soft Study' }}],
}}, {{ numDays: 7 }});
assert.equal(evaluateSnapPlacement(masks, 0, 32, 4).status, 'BLOCKED_HARD');
assert.equal(evaluateSnapPlacement(masks, 0, 40, 4).status, 'DISPLACES_STUDY');
assert.equal(evaluateSnapPlacement(masks, 0, 56, 4).status, 'VALID');

const tasks = [
  {{ task_id: 'T1', depends_on: ['T2'] }},
  {{ task_id: 'T2', depends_on: [] }},
];
assert.equal(findClientDependencyCycle(tasks, 'T3', ['T1']), null);
const cyc = findClientDependencyCycle(tasks, 'T2', ['T1']);
assert.ok(Array.isArray(cyc) && cyc.length >= 2);
assert.equal(computeUnbufferedChunkEstimate({{ startSlot: 0, endSlot: 4 }}), 55);
console.log(JSON.stringify({{ ok: true }}));
"""
    proc = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=True)
    assert json.loads(proc.stdout.strip())["ok"] is True


def test_backend_smart_triage_proposes_3_options_and_only_auto_applies_forced_clock_time():
    commitments = {
        "student_id": "UI_UX_TRIAGE_TEST",
        "planning_week_start": "2026-11-02T00:00:00+07:00",
        "now": "2026-11-02T07:30:00+07:00",
        "sleep_schedule": {"daily_start_time": "23:30", "daily_end_time": "06:30", "is_hard_lock": True},
        "fixed_events": [],
        "focus_preference": "BALANCED",
        "estimate_habit": "RARELY",
    }

    # 1. Flexible prompt under SMART mode MUST return 3 options instead of auto-applying
    ws_flex = "test_ui_ux_smart_flex_options"
    client.delete(f"/api/state?workspace_id={ws_flex}")
    flex_res = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Đọc tài liệu CTDL 1 tiếng trước 22h thứ 6",
            "mode_hint": "ADD_TASK",
            "commitments": commitments,
            "tasks": [],
            "pinned_blocks": [],
            "workspace_id": ws_flex,
            "auto_save": True,
            "propose_options": "SMART",
        },
    )
    assert flex_res.status_code == 200
    flex_body = flex_res.json()
    assert flex_body["status"] == "PROPOSED_OPTIONS"
    assert len(flex_body["proposal_bundle"]["options"]) == 3

    # 2. Forced specific clock window under SMART mode auto-applies immediately ("xếp liền")
    ws_smart = "test_ui_ux_smart_triage"
    client.delete(f"/api/state?workspace_id={ws_smart}")
    smart_res = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Đọc tài liệu CTDL từ 14:00 đến 15:00 thứ 6",
            "mode_hint": "ADD_TASK",
            "commitments": commitments,
            "tasks": [],
            "pinned_blocks": [],
            "workspace_id": ws_smart,
            "auto_save": True,
            "propose_options": "SMART",
        },
    )
    assert smart_res.status_code == 200
    smart_body = smart_res.json()
    assert smart_body["status"] == "AUTO_APPLIED"
    assert smart_body.get("baseline_snapshot") is not None
    assert len(smart_body.get("updated_tasks") or []) == 1

    # 3. Strict propose_options=True ALWAYS shows PROPOSED_OPTIONS first
    ws_strict = "test_ui_ux_strict_propose"
    client.delete(f"/api/state?workspace_id={ws_strict}")
    strict_res = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Đọc tài liệu CTDL 1 tiếng trước 22h thứ 6",
            "mode_hint": "ADD_TASK",
            "commitments": commitments,
            "tasks": [],
            "pinned_blocks": [],
            "workspace_id": ws_strict,
            "auto_save": True,
            "propose_options": True,
        },
    )
    assert strict_res.status_code == 200
    strict_body = strict_res.json()
    assert strict_body["status"] == "PROPOSED_OPTIONS"
    assert len(strict_body["proposal_bundle"]["options"]) == 3



def test_round2_scroll_removal_undo_and_task_tracker_contracts():
    chat_css = (CSS_DIR / "chat.css").read_text(encoding="utf-8")
    chat_js = (JS_DIR / "chat-assistant.js").read_text(encoding="utf-8")
    wb_js = (JS_DIR / "chat-options-workbench.js").read_text(encoding="utf-8")
    app_js = (UI_DIR / "app.js").read_text(encoding="utf-8")
    index_html = (UI_DIR / "index.html").read_text(encoding="utf-8")
    tracker_js = (JS_DIR / "task-tracker.js").read_text(encoding="utf-8")

    # Feedback 2 & 4: zero smooth scroll bounce in chat
    scroll_match = re.search(r"\.chat-scroll-area\s*\{([^}]*)\}", chat_css)
    assert scroll_match and "scroll-behavior: auto" in scroll_match.group(1)
    assert "_chatScrollSig" in chat_js
    assert 'data-undo-accepted-option' in chat_js

    # Feedback 1 & 3 & 5: Undo proposalStates, accurate daily strip, and minimal tracker modal
    assert "Chưa có phiên việc nào" not in wb_js
    assert "btnStripOpenTaskTracker" in wb_js
    assert 'id="taskTrackerModal"' in index_html
    assert "openTaskTrackerModal" in tracker_js
    assert "_isChatUndoPrompt" in app_js
    assert "handleCompleteTaskFromTracker" in app_js

    # Node behavioral check on undo-history.js proposalStates rollback
    undo_script = f"""
import assert from 'node:assert/strict';
import {{ captureUndoSnapshot, commitUndoSnapshot, popUndoSnapshot, clearUndoHistory }} from {(JS_DIR / 'undo-history.js').as_uri()!r};

clearUndoHistory();
const fakeState = {{
  commitments: {{ horizon_days: 14 }},
  tasks: [{{ task_id: 'T0', title: 'Old task' }}],
  pinnedBlocks: [],
  completedBlocks: {{}},
  completedHistory: [],
  unconfirmedPastBlocks: [],
  currentSchedule: {{ blocks: [{{ block_id: 'B0', task_id: 'T0' }}] }},
  chatMessages: [{{ id: 'm1', proposalBundle: {{ status: 'PENDING', acceptedLabel: '' }} }}],
}};
const snap = captureUndoSnapshot(fakeState);
commitUndoSnapshot(snap, 'áp dụng phương án');

// Simulate accepting option
fakeState.tasks.push({{ task_id: 'T1', title: 'New option task' }});
fakeState.currentSchedule = {{ blocks: [{{ block_id: 'B0', task_id: 'T0' }}, {{ block_id: 'B1', task_id: 'T1' }}] }};
fakeState.chatMessages[0].proposalBundle.status = 'ACCEPTED';
fakeState.chatMessages[0].proposalBundle.acceptedLabel = 'PA1';

const popped = popUndoSnapshot(fakeState);
assert.ok(popped);
assert.equal(fakeState.tasks.length, 1);
assert.equal(fakeState.currentSchedule.blocks.length, 1);
assert.equal(fakeState.chatMessages[0].proposalBundle.status, 'PENDING');
console.log(JSON.stringify({{ ok: true }}));
"""
    proc = subprocess.run(["node", "--input-type=module", "-e", undo_script], capture_output=True, text=True, check=True)
    assert json.loads(proc.stdout.strip())["ok"] is True


def test_round2_chat_finished_unfinished_tasks_and_undo_fastpaths():
    ws_id = "test_round2_task_tracker_queries"
    client.delete(f"/api/state?workspace_id={ws_id}")
    payload_base = {
        "commitments": {
            "student_id": "TRACKER_TEST",
            "planning_week_start": "2026-11-02T00:00:00+07:00",
            "now": "2026-11-02T08:00:00+07:00",
            "sleep_schedule": {"daily_start_time": "23:30", "daily_end_time": "06:30", "is_hard_lock": True},
            "fixed_events": [
                {
                    "event_id": "DINNER",
                    "title": "Ăn tối",
                    "day_of_week": "ALL",
                    "start_time": "19:00",
                    "end_time": "20:00",
                    "category": "MEAL",
                }
            ],
            "focus_preference": "BALANCED",
            "estimate_habit": "RARELY",
        },
        "tasks": [
            {
                "task_id": "T_USER_1",
                "title": "Làm lab Hệ điều hành",
                "duration_min": 60,
                "deadline_day": "Friday",
                "deadline_time": "22:00",
                "category": "ASSIGNMENT",
                "priority": 4,
                "cognitive_load": 2,
            }
        ],
        "pinned_blocks": [],
        "completed_history": [
            {
                "id": "done_1",
                "task_id": "T_DONE_1",
                "title": "Đọc slide Tuần 3",
                "actual_min": 45,
                "completed_at": "2026-11-02T07:45:00Z",
            }
        ],
        "workspace_id": ws_id,
        "auto_save": False,
        "propose_options": "SMART",
    }

    r_fin = client.post("/api/chat/turn", json={**payload_base, "prompt": "Cho mình xem danh sách việc đã hoàn thành"})
    assert r_fin.status_code == 200
    b_fin = r_fin.json()
    assert b_fin["status"] == "INFO_ONLY"
    assert b_fin["intent"] == "QUERY_SCHEDULE"
    assert "Đọc slide Tuần 3" in b_fin["reply_vi"]
    assert "Ăn tối" not in b_fin["reply_vi"]
    assert any(a["action"] == "OPEN_TASK_TRACKER_FINISHED" for a in b_fin.get("post_actions") or [])

    r_unfin = client.post("/api/chat/turn", json={**payload_base, "prompt": "Còn những việc nào chưa xong?"})
    assert r_unfin.status_code == 200
    b_unfin = r_unfin.json()
    assert b_unfin["status"] == "INFO_ONLY"
    assert b_unfin["intent"] == "QUERY_SCHEDULE"
    assert "Làm lab Hệ điều hành" in b_unfin["reply_vi"]
    assert "Ăn tối" not in b_unfin["reply_vi"]
    assert any(a["action"] == "OPEN_TASK_TRACKER_UNFINISHED" for a in b_unfin.get("post_actions") or [])

    r_undo = client.post("/api/chat/turn", json={**payload_base, "prompt": "hoàn tác"})
    assert r_undo.status_code == 200
    assert r_undo.json()["status"] == "INFO_ONLY"
    assert r_undo.json()["intent"] == "UNDO_NOTICE"


def test_calendar_sticky_time_column_and_bottom_task_badges():
    cal_css = (CSS_DIR / "calendar.css").read_text(encoding="utf-8")
    cal_js = (JS_DIR / "render-calendar.js").read_text(encoding="utf-8")
    wb_js = (JS_DIR / "chat-options-workbench.js").read_text(encoding="utf-8")

    # 1. Sticky time column & corner must paint above scrolled day-column events
    grid_match = re.search(r"\.calendar-grid\s*\{([^}]*)\}", cal_css)
    day_col_match = re.search(r"\.cal-day-col\s*\{([^}]*)\}", cal_css)
    time_col_z = re.search(r"\.cal-time-col\s*\{[^}]*z-index:\s*(\d+)", cal_css)
    corner_z = re.search(r"\.cal-corner\s*\{[^}]*z-index:\s*(\d+)", cal_css)
    ghost_z = re.search(r"\.cal-snap-ghost\s*\{[^}]*z-index:\s*(\d+)", cal_css)
    hover_z = re.search(r"\.cal-event\.task-block:hover\s*\{[^}]*z-index:\s*(\d+)", cal_css)

    assert grid_match and "isolation: isolate;" in grid_match.group(1)
    assert day_col_match and "z-index: 1;" in day_col_match.group(1)
    assert time_col_z and corner_z and ghost_z and hover_z
    assert int(time_col_z.group(1)) > int(ghost_z.group(1))
    assert int(time_col_z.group(1)) > int(hover_z.group(1))
    assert int(corner_z.group(1)) > int(time_col_z.group(1))

    # 2. Task title gets full .cal-ev-top row; status chips render at bottom only when duration/height allow
    ev_top_blocks = re.findall(r'<div class="cal-ev-top">([\s\S]*?)</div>', cal_js)
    assert len(ev_top_blocks) == 2
    for block_html in ev_top_blocks:
        assert "tagChips" not in block_html
        assert "cal-ev-title" in block_html
    assert "showBottomTags" in cal_js and "cal-ev-tags" in cal_js
    assert re.search(r"\.cal-ev-tags\s*\{[^}]*margin-top:\s*auto;", cal_css)
    assert "showPreviewNewTag" in wb_js


def test_toast_dismiss_button_and_click_to_close():
    modals_js = (JS_DIR / "modals.js").read_text(encoding="utf-8")
    shell_css = (CSS_DIR / "shell.css").read_text(encoding="utf-8")
    wb_js = (JS_DIR / "chat-options-workbench.js").read_text(encoding="utf-8")
    index_html = (UI_DIR / "index.html").read_text(encoding="utf-8")
    app_js = (UI_DIR / "app.js").read_text(encoding="utf-8")

    assert "MAX_VISIBLE_TOASTS = 5" in modals_js
    assert "stack.children.length > MAX_VISIBLE_TOASTS" in modals_js
    assert "toast-close-btn" in modals_js
    assert "toast-close-icon" in modals_js
    assert "clearTimeout(timerId)" in modals_js
    assert 'ev.target.closest(".toast-undo-btn")' in modals_js
    assert re.search(r"\.toast-close-btn\s*\{", shell_css)
    assert re.search(r"\.toast-close-icon\s*\{", shell_css)
    assert re.search(r"\.toast\s*\{[^}]*cursor:\s*pointer;", shell_css)

    # Workbench assistant pane kept & header manual-edit button placed to the right of weekly review
    assert "wb-minichat-section" in wb_js
    assert "Trợ lý thao tác" in wb_js
    assert "btnWbAutoPlaceRemaining" in wb_js
    assert re.search(r'id="btnWeeklyBioReview"[\s\S]*?id="btnOpenManualWorkbench"', index_html)
    assert "btnOpenManualWorkbench" in app_js

    # Duration button stacked full-width inside its card so text never overflows
    assert 'id="btnSetTaskDuration" style="width:100%;' in modals_js


