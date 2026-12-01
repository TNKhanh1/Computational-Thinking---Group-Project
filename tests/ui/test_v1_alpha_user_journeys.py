"""
End-to-End v1.0-alpha User Journey & UI Contract Tests (`tests/ui/test_v1_alpha_user_journeys.py`).
"""

from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient

from smartschedule.api.app import app

client = TestClient(app)


def test_v1_alpha_api_user_journeys_end_to_end(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("SMARTSCHEDULE_DB_PATH", str(tmp_path / "journey.db"))
    # 1. 30-second real-week onboarding API
    init_res = client.post(
        "/api/workspace/init-real-week",
        json={
            "workspace_id": "ws_journey_e2e",
            "sleep_start": "23:30",
            "sleep_end": "06:30",
            "focus_preference": "MORNING",
            "estimate_habit": "SOMETIMES",
        },
    )
    assert init_res.status_code == 200, init_res.text
    comm = init_res.json()["commitments"]
    assert comm["focus_preference"] == "MORNING"

    # 2. ICS timetable import
    ics_res = client.post(
        "/api/import/ics",
        json={
            "content": (
                "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n"
                "BEGIN:VEVENT\r\nSUMMARY:CT252 Lecture\r\n"
                "DTSTART:20261102T080000\r\nDTEND:20261102T100000\r\n"
                "RRULE:FREQ=WEEKLY;BYDAY=MO\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
            )
        },
    )
    assert ics_res.status_code == 200
    assert len(ics_res.json()["fixed_events"]) == 1

    # 3. Document attachment underestimate check + DAG expansion
    doc_res = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Làm bài tập lab này trong 30 phút trước Thứ 6",
            "commitments": comm,
            "tasks": [],
            "attachments": [
                {
                    "filename": "lab1.md",
                    "content": "# Part 1: Implement Solver (60%)\nCode algorithm 120 minutes.\n# Part 2: Unit Test (40%)\nAfter Part 1, run pytest 60 minutes.",
                }
            ],
            "auto_save": False,
        },
    )
    assert doc_res.status_code == 200
    doc_data = doc_res.json()
    assert doc_data["status"] == "NEEDS_CLARIFICATION"
    assert doc_data.get("conflict") == "USER_VS_DOC_UNDERESTIMATE"

    # 4. 4-week closed-loop in-silico behavioral simulation (< 2000 ms)
    sim_res = client.post(
        "/api/simulation/multi-week",
        json={"weeks": 4, "n_students": 1, "seed": 42},
    )
    assert sim_res.status_code == 200, sim_res.text
    sim_data = sim_res.json()
    assert len(sim_data["weeks_summary"]) == 4
    assert sim_data["execution_time_ms"] < 2000.0


def test_v1_alpha_ui_contracts_and_dom_ids_preserved():
    index_html = Path("smartschedule/ui/index.html").read_text(encoding="utf-8")
    app_js = Path("smartschedule/ui/app.js").read_text(encoding="utf-8")
    chat_js = Path("smartschedule/ui/js/chat-assistant.js").read_text(encoding="utf-8")
    modals_js = Path("smartschedule/ui/js/modals.js").read_text(encoding="utf-8")
    list_js = Path("smartschedule/ui/js/render-list.js").read_text(encoding="utf-8")
    state_js = Path("smartschedule/ui/js/state.js").read_text(encoding="utf-8")
    undo_js = Path("smartschedule/ui/js/undo-history.js").read_text(encoding="utf-8")
    onboard_js = Path("smartschedule/ui/js/onboarding.js").read_text(encoding="utf-8")
    bio_js = Path("smartschedule/ui/js/render-biorhythm.js").read_text(encoding="utf-8")

    for required_id in (
        "viewChat",
        "viewCalendar",
        "viewList",
        "viewWeights",
        "viewBenchmark",
        "viewShowcase",
        "inputModal",
        "devSidePanel",
        "stFocusTimerPanel",
        "stHealthV21Panel",
        "chkSettingEnergy",
        "btnOpenDisruption",
        "onboardingModal",
        "btnSettingsImportIcs",
    ):
        assert f'id="{required_id}"' in index_html

    assert 'id="userProfileSettingsSection"' not in index_html
    for bio_profile_id in (
        "inpUserSleepStart",
        "inpUserSleepEnd",
        "selUserFocusPref",
        "selUserEstimateHabit",
        "btnSaveUserProfile",
    ):
        assert f'id="{bio_profile_id}"' in bio_js

    utils_js = Path("smartschedule/ui/js/utils.js").read_text(encoding="utf-8")
    calendar_js = Path("smartschedule/ui/js/render-calendar.js").read_text(encoding="utf-8")

    assert 'dev-mode-only" id="btnResetState"' in index_html
    assert 'id="btnResetRealWeek"' in index_html
    assert "getCurrentRealWeekAnchors" in utils_js and "resolveNowExactMinute" in utils_js
    assert "startRealTimeClockTicker" in app_js and "initRealTimeEmptyWeek" in app_js
    assert "data-del-unplaced-task" in calendar_js and "data-edit-unplaced-task" in calendar_js
    assert "data-list-del-task" in list_js and "listUnplacedSection" in list_js
    assert "chat-alert-ok" in chat_js and "onApplyChatOverloadOption" in chat_js
    assert "handleApplyChatOverloadOption" in app_js

    assert "pushUndoSnapshot" in app_js and "popUndoSnapshot" in undo_js
    assert "serializeChatMessages" in state_js and "serializeChatMessages" in app_js
    assert "data-chat-file-input" in chat_js and "thinking-pattern-rules" in chat_js
    assert "btnModalDeleteTask" in modals_js
    assert "data-list-del-fixed" in list_js
    assert "onStartEmptyWeek" in onboard_js
