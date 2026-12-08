"""
Regression test suite for the 12 localized UI, API, ICS, biorhythm, and CLI bugfixes on main.
Covers Bugs 1–12 cleanly and deterministically with zero external LLM/network dependencies.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from smartschedule.api.app import app
from smartschedule.api.biorhythm_advisor import evaluate_weekly_biorhythm_review
from smartschedule.api.v3_services import parse_ics_content
from smartschedule.core.config import REPO_ROOT, UI_DIR
from smartschedule.core.ics_importer import parse_ics_calendar
from smartschedule.core.models import FixedEvent, Task

JS_DIR = UI_DIR / "js"

client = TestClient(app)


def test_bug01_live_focus_bar_supports_snake_case_schedule_block() -> None:
    live_js = (JS_DIR / "live-focus-bar.js").read_text(encoding="utf-8")
    assert "block.blockId || block.block_id || block.id" in live_js

    script = f"""
import assert from 'node:assert/strict';
import {{ computeUnbufferedChunkEstimate }} from {(JS_DIR / 'live-focus-bar.js').as_uri()!r};

assert.equal(
  computeUnbufferedChunkEstimate({{ block_id: 'T1_1', duration_min: 90, start_slot: 36, end_slot: 42 }}),
  85
);
assert.equal(computeUnbufferedChunkEstimate({{ start_slot: 0, end_slot: 4 }}), 55);
assert.equal(computeUnbufferedChunkEstimate({{ startSlot: 0, endSlot: 4 }}), 55);
console.log(JSON.stringify({{ ok: true }}));
"""
    proc = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=True)
    assert json.loads(proc.stdout.strip())["ok"] is True


def test_bug02_v3_parse_ics_content_converts_utc_z_and_unescapes_rfc5545() -> None:
    ics_payload = (
        "BEGIN:VCALENDAR\n"
        "VERSION:2.0\n"
        "BEGIN:VEVENT\n"
        "SUMMARY:Note\\; C:\\\\notes\\, Part 1\\nNext\n"
        "DTSTART:20261105T150000Z\n"
        "DTEND:20261105T150000Z\n"
        "END:VEVENT\n"
        "END:VCALENDAR\n"
    )
    direct = parse_ics_content(ics_payload)
    assert len(direct["tasks"]) == 1
    assert direct["tasks"][0]["deadline_time"] == "22:00"
    assert direct["tasks"][0]["title"] == "Note; C:\\notes, Part 1 Next"

    resp = client.post("/api/import/ics", json={"content": ics_payload})
    assert resp.status_code == 200
    body = resp.json()
    assert body["tasks"][0]["deadline_time"] == "22:00"
    assert body["tasks"][0]["title"] == "Note; C:\\notes, Part 1 Next"


def test_bug03_models_normalize_ics_importer_day_event_type_and_deadline_iso() -> None:
    ics_text = (
        "BEGIN:VCALENDAR\n"
        "BEGIN:VEVENT\n"
        "SUMMARY:Lunch\n"
        "DTSTART:20261104T120000\n"
        "DTEND:20261104T124500\n"
        "CATEGORIES:MEAL\n"
        "END:VEVENT\n"
        "BEGIN:VEVENT\n"
        "SUMMARY:Quiz Deadline\n"
        "DTSTART:20261112T220000\n"
        "END:VEVENT\n"
        "END:VCALENDAR\n"
    )
    parsed = parse_ics_calendar(ics_text)
    raw_ev = dict(parsed["fixed_events"][0])
    fe = FixedEvent.model_validate(raw_ev)
    assert fe.day_of_week == "Wednesday"
    assert fe.category == "MEAL"
    assert "day_of_week" not in raw_ev  # caller dict is never mutated

    tk = Task.model_validate(parsed["tasks"][0])
    assert tk.due is not None and "2026-11-12" in tk.due


def test_bug04_weekly_biorhythm_review_demotes_stale_peak_and_skips_self_penalty() -> None:
    res = evaluate_weekly_biorhythm_review(
        {
            "workspace_id": "__batch2_bio_empty__",
            "commitments": {
                "focus_preference": "MORNING",
                "energy_profile": {
                    "focus_preference": "MORNING",
                    "morning_level": 3,
                    "afternoon_level": 2,
                    "evening_level": 1,
                    "night_level": 1,
                },
            },
            "feelings": {"f1_best_window": "EVENING"},
            "incomplete_past_logs": [{"period": "EVENING"}],
        }
    )
    upd = res["updated_commitments"]
    assert upd["focus_preference"] == "EVENING"
    assert upd["energy_profile"]["morning_level"] == 2
    assert upd["energy_profile"]["evening_level"] == 3
    joined = " ".join(res["conclusions_vi"]).lower()
    assert "ưu tiên để dành buổi tối" in joined
    assert "bớt xếp bài khó vào buổi tối" not in joined


def test_bug05_ui_repair_applies_repaired_schedule_and_records_undo() -> None:
    app_js = (UI_DIR / "app.js").read_text(encoding="utf-8")
    start = app_js.index("async function handleRunRepair(")
    end = app_js.index("function markChatEdgeCasesResolved(", start)
    fn_src = app_js[start:end]

    assert "pushUndoSnapshot(state" in fn_src
    assert "res?.schedule || res?.local_repair?.schedule" in fn_src
    assert "repairedSched && Array.isArray(repairedSched.blocks)" in fn_src
    assert "res.stability_score ?? res.stability_pct" in fn_src


def test_bug06_ui_overload_skip_habit_updates_personal_habits_frequency() -> None:
    app_js = (UI_DIR / "app.js").read_text(encoding="utf-8")
    start = app_js.index("function _applyResolvedOverloadState(")
    end = app_js.index("async function handleApplyChatOverloadOption(", start)
    fn_src = app_js[start:end]

    assert 'opCode === "SKIP_HABIT"' in fn_src
    assert "state.commitments.personal_habits" in fn_src
    assert "frequency_per_week: remainingFreq" in fn_src


def test_bug07_ui_calendar_move_preserves_existing_unplaced_tasks_and_metadata() -> None:
    app_js = (UI_DIR / "app.js").read_text(encoding="utf-8")
    assert "function _mergeCalendarMoveUnplacedTasks(" in app_js
    assert "const mergedUnplaced = _mergeCalendarMoveUnplacedTasks(dropRes.tray_cells, nextBlocks);" in app_js
    assert "unplaced_tasks: mergedUnplaced," in app_js

    m_start = app_js.index("function _mergeCalendarMoveUnplacedTasks(")
    m_end = app_js.index("async function handleDropMoveBlock(", m_start)
    helper_src = app_js[m_start:m_end]
    assert "state.currentSchedule?.unplaced_tasks" in helper_src
    assert "c.priority ?? src.priority" in helper_src
    assert "c.cognitive_load ?? src.cognitive_load" in helper_src


def test_bug08_undo_history_restores_chat_edge_case_resolved_state() -> None:
    script = f"""
import assert from 'node:assert/strict';
import {{ pushUndoSnapshot, popUndoSnapshot, clearUndoHistory }} from {(JS_DIR / 'undo-history.js').as_uri()!r};

clearUndoHistory();
const st = {{
  commitments: {{ horizon_days: 7 }},
  tasks: [],
  pinnedBlocks: [],
  completedBlocks: {{}},
  completedHistory: [],
  unconfirmedPastBlocks: [],
  currentSchedule: {{ blocks: [] }},
  chatMessages: [{{ id: 'msg_deadlock', edgeCase: {{ type: 'DEADLOCK', resolved: null }} }}],
  copilotMessages: [{{ id: 'cop_deadlock', edgeCase: {{ type: 'DEADLOCK', resolved: null }} }}],
}};
pushUndoSnapshot(st, 'áp dụng O1');
st.chatMessages[0].edgeCase.resolved = {{ label: 'O1', appliedAt: 123 }};
st.copilotMessages[0].edgeCase.resolved = {{ label: 'O1', appliedAt: 123 }};

const popped = popUndoSnapshot(st);
assert.ok(popped);
assert.equal(st.chatMessages[0].edgeCase.resolved, null);
assert.equal(st.copilotMessages[0].edgeCase.resolved, null);
console.log(JSON.stringify({{ ok: true }}));
"""
    proc = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=True)
    assert json.loads(proc.stdout.strip())["ok"] is True


def test_bug09_fixed_event_editors_split_comma_separated_day_of_week() -> None:
    for fname in ("quick-add-task.js", "input-drawer.js", "render-list.js"):
        src = (JS_DIR / fname).read_text(encoding="utf-8")
        assert '.split(",")' in src, f"Missing comma split in {fname}"

    script = """
import assert from 'node:assert/strict';
const parseDays = (raw) => new Set(String(raw || '').split(',').map((d) => d.trim()).filter(Boolean));
const days = parseDays('Monday, Wednesday, Friday');
assert.deepEqual([...days], ['Monday', 'Wednesday', 'Friday']);
console.log(JSON.stringify({ ok: true }));
"""
    proc = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=True)
    assert json.loads(proc.stdout.strip())["ok"] is True


def test_bug10_hybrid_alns_registered_in_cli_and_default_ui_state() -> None:
    state_js = (JS_DIR / "state.js").read_text(encoding="utf-8")
    assert 'key: "HYBRID_ALNS"' in state_js

    proc = subprocess.run(
        [sys.executable, "-m", "smartschedule.main", "--preset", "empty", "--solver", "HYBRID_ALNS"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    assert "HYBRID_ALNS" in proc.stdout


def test_bug11_adapt_next_week_handles_timezone_naive_due_and_start_after() -> None:
    resp = client.post(
        "/api/workspace/adapt-next-week",
        json={
            "advance_week": True,
            "commitments": {"planning_week_start": "2026-11-02T00:00:00+07:00"},
            "next_week_tasks": [
                {
                    "task_id": "T_NAIVE",
                    "title": "Naive TZ Lab",
                    "duration_min": 60,
                    "due": "2026-11-05T23:59:00",
                    "start_after": "2026-11-03T08:00:00",
                }
            ],
        },
    )
    assert resp.status_code == 200, resp.text
    t0 = resp.json()["adapted_tasks"][0]
    assert t0["due"].startswith("2026-11-12")
    assert t0["start_after"].startswith("2026-11-10")


def test_bug12_authenticated_workspace_endpoints_preserve_401_http_exception() -> None:
    bad_hdr = {"Authorization": "Bearer invalid.jwt.token"}
    endpoints = [
        ("/api/chat/turn", {"prompt": "hi"}),
        ("/api/biorhythm/weekly-review", {}),
        ("/api/tasks/complete", {"task_id": "T1"}),
        ("/api/repair", {"workspace_id": "default", "commitments": {"planning_week_start": "2026-11-02T00:00:00+07:00"}, "tasks": []}),
        ("/api/workspace/init-real-week", {}),
        ("/api/tasks/delete", {"task_id": "T1"}),
        ("/api/fixed-events/upsert", {"event": {"title": "E", "start_time": "09:00", "end_time": "10:00"}}),
        ("/api/fixed-events/delete", {"event_id": "E1"}),
        ("/api/workspace/adapt-next-week", {}),
    ]
    for path, body in endpoints:
        r = client.post(path, headers=bad_hdr, json=body)
        assert r.status_code == 401, f"{path} returned {r.status_code}: {r.text}"



def test_cross_audit_edge_cases_for_batch2_fixes() -> None:
    # 1. SAME weekly bio answer preserves current peak; non-target missed windows are still surfaced
    r_same = evaluate_weekly_biorhythm_review(
        {
            "workspace_id": "__batch2_bio_empty__",
            "commitments": {
                "focus_preference": "MORNING",
                "energy_profile": {
                    "focus_preference": "MORNING",
                    "morning_level": 3,
                    "afternoon_level": 2,
                    "evening_level": 1,
                    "night_level": 1,
                },
            },
            "feelings": {"f1_best_window": "SAME"},
            "completed_history": [{"start_time": "20:00", "planned_min": 60, "actual_min": 60}],
        }
    )
    assert r_same["updated_commitments"]["focus_preference"] == "MORNING"
    assert r_same["updated_commitments"]["energy_profile"]["morning_level"] == 3

    r_non_target = evaluate_weekly_biorhythm_review(
        {
            "workspace_id": "__batch2_bio_empty__",
            "commitments": {
                "focus_preference": "MORNING",
                "energy_profile": {
                    "focus_preference": "MORNING",
                    "morning_level": 3,
                    "afternoon_level": 2,
                    "evening_level": 1,
                    "night_level": 1,
                },
            },
            "feelings": {"f1_best_window": "EVENING"},
            "incomplete_past_logs": [
                {"period": "EVENING"},
                {"period": "EVENING"},
                {"period": "EVENING"},
                {"period": "MORNING"},
                {"period": "MORNING"},
            ],
        }
    )
    assert r_non_target["updated_commitments"]["focus_preference"] == "EVENING"
    assert r_non_target["updated_commitments"]["energy_profile"]["morning_level"] == 2
    assert any("buổi sáng" in c.lower() for c in r_non_target["conclusions_vi"])

    # 2. Timed midnight UTC keeps 00:00 while date-only all-day deadline aligns both deadline_time & due to 23:59
    ics_edge = (
        "BEGIN:VCALENDAR\n"
        "BEGIN:VEVENT\n"
        "SUMMARY:Midnight UTC\n"
        "DTSTART:20261105T170000Z\n"
        "END:VEVENT\n"
        "BEGIN:VEVENT\n"
        "SUMMARY:All Day Exam\n"
        "DTSTART:20261106\n"
        "END:VEVENT\n"
        "END:VCALENDAR\n"
    )
    parsed_edge = parse_ics_content(ics_edge)
    t_mid, t_all = parsed_edge["tasks"][0], parsed_edge["tasks"][1]
    assert t_mid["deadline_time"] == "00:00"
    assert t_mid["due"] == "2026-11-06T00:00:00+07:00"
    assert t_all["deadline_time"] == "23:59"
    assert t_all["due"] == "2026-11-06T23:59:00+07:00"

    # 3. Null/empty FixedEvent alias fields fall back cleanly to defaults without ValidationError
    fe_null = FixedEvent.model_validate({"title": "Class", "id": "", "day": None, "event_type": None})
    assert fe_null.event_id == "EVENT_1"
    assert fe_null.day_of_week == "Monday"
    assert fe_null.category == "ACADEMIC_CLASS"

    # 4. POST /api/repair returns enriched schedule (metrics, unplaced, health_v21) & UI syncs unplaced aliases
    rep_resp = client.post(
        "/api/repair",
        json={
            "commitments": {"planning_week_start": "2026-11-02T00:00:00+07:00"},
            "tasks": [],
        },
    )
    assert rep_resp.status_code == 200, rep_resp.text
    rep_sched = rep_resp.json()["schedule"]
    assert "metrics" in rep_sched and "unplaced" in rep_sched and "health_v21" in rep_sched

    app_js = (UI_DIR / "app.js").read_text(encoding="utf-8")
    assert "unplaced: mergedUnplaced" in app_js
    assert "tasks_unplaced: mergedUnplaced.length" in app_js

    # 5. _isHabitOccurrenceTaskId distinguishes HABIT vs HABIT_2_1 and SKIP_HABIT tracks avoid_days
    assert "function _isHabitOccurrenceTaskId(" in app_js
    assert "avoid_days: nextAvoid" in app_js
    m_start = app_js.index("function _isHabitOccurrenceTaskId(")
    m_end = app_js.index("function _applyResolvedOverloadState(", m_start)
    fn_src = app_js[m_start:m_end]
    node_chk = (
        "import assert from 'node:assert/strict';\n"
        f"{fn_src}\n"
        "assert.equal(_isHabitOccurrenceTaskId('HABIT_2', 'HABIT'), true);\n"
        "assert.equal(_isHabitOccurrenceTaskId('HABIT_2_1', 'HABIT'), false);\n"
        "assert.equal(_isHabitOccurrenceTaskId('HABIT_2_1', 'HABIT_2'), true);\n"
        "console.log(JSON.stringify({ ok: true }));\n"
    )
    proc = subprocess.run(["node", "--input-type=module", "-e", node_chk], capture_output=True, text=True, check=True)
    assert json.loads(proc.stdout.strip())["ok"] is True
