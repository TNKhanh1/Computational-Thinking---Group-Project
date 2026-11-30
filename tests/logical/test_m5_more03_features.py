"""
Automated Logical & UI Contract Tests for M5_more03:
  1. Concise Biorhythm Tab (`render-biorhythm.js` + `biorhythm_advisor.py`):
     - Zero verbose `detail_vi` prose rows rendered in Biorhythm summary cards
     - Crisp headline & 6 human-language cards preserved
  2. Dual Independent Chat Streams (`chatMessages` vs `copilotMessages`):
     - Separate state slices, drafts, attachments, clear handlers, and SQLite state round-trip
     - `findChatMessageById` resolves messages across both streams
     - `undo-history.js` snapshots and restores `proposalStates` across BOTH chat streams
     - Stale Option Guard (`_baseRevision` vs `scheduleRevision`) wired in `app.js`
  3. Ultra-Short `?` Current Rules Hover Button Above Developer Mode:
     - `#btnScheduleRulesHelp` placed inside `#leftNavSidebar` `.left-nav-footer` right above `chkDeveloperMode`
     - `#scheduleRulesFloatingCard` mounted at body root (`position: fixed`, `z-index < .modal-backdrop`)
     - 5 ultra-short dynamic rules lines wired in `app.js`
  4. Cross-System Edge Cases (4, 5, 6):
     - `scheduled_date_iso` frozen on unconfirmed past blocks for cross-week Monday rollover safety
     - `snappedMinInDay + itemDurMin > 1440` end-of-day (`24:00`) drop guard in `chat-options-workbench.js`
     - Compact `Nghỉ 15p` recovery row in `render-list.js`
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from smartschedule.api.app import app

client = TestClient(app)
REPO_ROOT = Path(__file__).resolve().parents[2]


def test_biorhythm_concise_copy_and_trimmed_dom_contract():
    res = client.post(
        "/api/biorhythm/quiz-evaluate",
        json={
            "commitments": {
                "planning_week_start": "2026-11-30T00:00:00+07:00",
                "sleep_schedule": {"daily_start_time": "23:30", "daily_end_time": "06:30"},
            },
            "answers": {
                "q1_peak_window": "EVENING",
                "q2_focus_stamina": "BALANCED",
                "q3_estimate_habit": "OFTEN",
                "q4_post_class_recovery": "MODERATE_BREAK",
                "q5_pacing_style": "EARLY_FINISH",
                "q6_late_evening_energy": "HIGH",
            },
        },
    )
    assert res.status_code == 200
    summary = res.json()["human_summary"]
    assert "Buổi tối" in summary["headline_vi"]
    assert len(summary["headline_vi"]) <= 40
    assert len(summary["cards"]) == 6
    for card in summary["cards"]:
        assert len(card["title_vi"]) <= 28
        assert len(card["value_vi"]) <= 40

    bio_js = (REPO_ROOT / "smartschedule" / "ui" / "js" / "render-biorhythm.js").read_text(encoding="utf-8")
    # Verbose third-line detail_vi must NOT be rendered inside .bio-human-item cards
    assert "esc(c.detail_vi)" not in bio_js
    assert "1. Trắc nghiệm thói quen (6 câu)" in bio_js
    assert "✨ 2. Gu học tập của bạn" in bio_js
    assert "3. Biểu đồ năng lượng 24h" in bio_js


def test_sidebar_rules_help_button_above_developer_mode_and_floating_card():
    html = client.get("/").text
    assert 'id="btnScheduleRulesHelp"' in html
    assert 'id="scheduleRulesFloatingCard"' in html

    # `#btnScheduleRulesHelp` must sit inside `.left-nav-footer` strictly BEFORE `chkDeveloperMode`
    footer_idx = html.index('class="left-nav-footer"')
    qbtn_idx = html.index('id="btnScheduleRulesHelp"')
    dev_idx = html.index('id="chkDeveloperMode"')
    aside_end_idx = html.index("</aside>", footer_idx)
    assert footer_idx < qbtn_idx < dev_idx < aside_end_idx

    app_js = (REPO_ROOT / "smartschedule" / "ui" / "app.js").read_text(encoding="utf-8")
    assert "wireScheduleRulesHelpTooltip" in app_js
    assert "buildUltraShortRulesHtml" in app_js
    assert "📋 Quy tắc xếp lịch hiện tại" in app_js


def test_dual_independent_chat_streams_persistence_and_js_state_isolation():
    ws_id = "test_m5_more03_dual_chat_ws"
    put_res = client.put(
        "/api/state",
        json={
            "workspace_id": ws_id,
            "state": {
                "chatMessages": [{"id": "MAIN_1", "role": "user", "text": "Tin nhắn ở Trợ lý xếp lịch"}],
                "copilotMessages": [{"id": "COP_1", "role": "user", "text": "Tin nhắn ở Lịch trình tuần"}],
            },
        },
    )
    assert put_res.status_code == 200

    get_res = client.get(f"/api/state?workspace_id={ws_id}").json()
    assert get_res["exists"] is True
    saved = get_res["state"]
    assert saved["chatMessages"] == [{"id": "MAIN_1", "role": "user", "text": "Tin nhắn ở Trợ lý xếp lịch"}]
    assert saved["copilotMessages"] == [{"id": "COP_1", "role": "user", "text": "Tin nhắn ở Lịch trình tuần"}]
    client.delete(f"/api/state?workspace_id={ws_id}")

    # Run Node ES module check verifying state.js + undo-history.js dual-stream isolation & rollback
    node_script = """
globalThis.localStorage = { getItem: () => null, setItem: () => {}, removeItem: () => {} };
const { state, findChatMessageById, invalidateSolverCaches } = await import('./smartschedule/ui/js/state.js');
const { pushUndoSnapshot, popUndoSnapshot, clearUndoHistory } = await import('./smartschedule/ui/js/undo-history.js');

clearUndoHistory();
const rev0 = state.scheduleRevision;
invalidateSolverCaches();
const rev1 = state.scheduleRevision;

state.chatMessages = [
  { id: 'M_OPT', role: 'assistant', proposalBundle: { status: 'PENDING', acceptedLabel: '' } }
];
state.copilotMessages = [
  { id: 'C_OPT', role: 'assistant', proposalBundle: { status: 'PENDING', acceptedLabel: '' } }
];

pushUndoSnapshot(state, 'dual-stream test');
state.chatMessages[0].proposalBundle.status = 'ACCEPTED';
state.chatMessages[0].proposalBundle.acceptedLabel = 'Phương án 1';
state.copilotMessages[0].proposalBundle.status = 'ACCEPTED';
state.copilotMessages[0].proposalBundle.acceptedLabel = 'Phương án 2';

const foundMain = findChatMessageById('M_OPT');
const foundCop = findChatMessageById('C_OPT');

popUndoSnapshot(state);

console.log(JSON.stringify({
  revIncremented: rev1 === rev0 + 1,
  foundBoth: Boolean(foundMain && foundCop && foundMain !== foundCop),
  mainRestored: state.chatMessages[0].proposalBundle.status === 'PENDING' && state.chatMessages[0].proposalBundle.acceptedLabel === '',
  copilotRestored: state.copilotMessages[0].proposalBundle.status === 'PENDING' && state.copilotMessages[0].proposalBundle.acceptedLabel === '',
}));
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", node_script],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    out = json.loads(proc.stdout.strip())
    assert out["revIncremented"] is True
    assert out["foundBoth"] is True
    assert out["mainRestored"] is True
    assert out["copilotRestored"] is True


def test_cross_system_edge_cases_contracts():
    app_js = (REPO_ROOT / "smartschedule" / "ui" / "app.js").read_text(encoding="utf-8")
    # Edge Case 1 & 3: Stale Option Guard (_baseRevision) & Concurrent chatBusy lock
    assert "_baseRevision" in app_js
    assert "state.scheduleRevision" in app_js
    assert "state.chatBusy" in app_js

    # Edge Case 4: Cross-week rollover safety for frozen unconfirmed past blocks
    past_js = (REPO_ROOT / "smartschedule" / "ui" / "js" / "past-and-weekly-review.js").read_text(encoding="utf-8")
    assert "scheduled_date_iso" in past_js

    # Edge Case 5: End-of-day 24:00 drop overflow guard in Workbench + Backend
    wb_js = (REPO_ROOT / "smartschedule" / "ui" / "js" / "chat-options-workbench.js").read_text(encoding="utf-8")
    assert "snappedMinInDay + itemDurMin > 1440" in wb_js

    drop_24h = client.post(
        "/api/workbench/drop-place",
        json={
            "commitments": {
                "planning_week_start": "2026-11-30T00:00:00+07:00",
                "sleep_schedule": {"daily_start_time": "23:59", "daily_end_time": "06:00"},
            },
            "scheduled_blocks": [],
            "tray_cells": [{"cell_id": "C_LATE", "task_id": "T_LATE", "title": "Ô trễ", "duration_min": 60}],
            "highlighted_ids": [],
            "source_type": "TRAY",
            "item_id": "C_LATE",
            "day": "Monday",
            "start_time": "23:30",
        },
    ).json()
    assert drop_24h["ok"] is False
    assert drop_24h["collision"]["target_type"] == "OUT_OF_BOUNDS"

    # Edge Case 6: Compact Nghỉ 15p recovery row preserved in render-list.js
    list_js = (REPO_ROOT / "smartschedule" / "ui" / "js" / "render-list.js").read_text(encoding="utf-8")
    assert "Nghỉ 15p" in list_js
