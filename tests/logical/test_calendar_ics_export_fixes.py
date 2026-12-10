"""Focused regression & contract tests for ICS import deduplication, calendar horizon/navigation, and exporter fixes."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from smartschedule.api.app import app

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_ics_import_deduplication_and_bad_empty_guards():
    utils_js = (REPO_ROOT / "smartschedule" / "ui" / "js" / "utils.js").read_text(encoding="utf-8")
    assert "export function mergeImportedIcsItems(" in utils_js
    assert "seenFixedSigs" in utils_js and "seenTaskSigs" in utils_js

    app_js = (REPO_ROOT / "smartschedule" / "ui" / "app.js").read_text(encoding="utf-8")
    drawer_js = (REPO_ROOT / "smartschedule" / "ui" / "js" / "input-drawer.js").read_text(encoding="utf-8")
    assert "mergeImportedIcsItems(" in app_js
    assert "mergeImportedIcsItems(" in drawer_js

    fn_start = app_js.index("async function handleImportIcsFile(")
    fn_end = app_js.index("function handleClearChat(", fn_start)
    fn_body = app_js[fn_start:fn_end]
    # Guard empty ICS with visible danger toast and push Undo strictly AFTER await api.importIcs succeeds
    assert '!String(content || "").trim()' in fn_body
    assert fn_body.index("await api.importIcs(content)") < fn_body.index("pushUndoSnapshot(state,")

    client = TestClient(app)
    ics_good = (REPO_ROOT / "docs" / "demo_kit" / "demo_tkb_full.ics").read_text(encoding="utf-8")
    r_good = client.post("/api/import/ics", json={"content": ics_good})
    assert r_good.status_code == 200
    assert len(r_good.json()["fixed_events"]) == 9
    assert len(r_good.json()["tasks"]) == 7

    ics_bad = (REPO_ROOT / "docs" / "demo_kit" / "demo_bad.ics").read_text(encoding="utf-8")
    r_bad = client.post("/api/import/ics", json={"content": ics_bad})
    assert r_bad.status_code == 400


def test_export_ics_supports_14_day_next_week_fixed_events_and_keeps_7_day_all_intact():
    from smartschedule.core.exporter import export_to_ics
    from smartschedule.core.models import (
        CommitmentsProfile,
        FixedEvent,
        ScheduleOutput,
        ScheduleSummary,
        SleepSchedule,
    )

    prof_14 = CommitmentsProfile(
        student_id="F10_14D",
        planning_week_start="2026-12-07T00:00:00+07:00",
        now="2026-12-10T08:00:00+07:00",
        horizon_days=14,
        sleep_schedule=SleepSchedule(daily_start_time="23:30", daily_end_time="06:30"),
        fixed_events=[
            FixedEvent(
                event_id="FE_W2_EXPLICIT",
                title="Thi giữa kỳ Tuần 2",
                day_of_week="Next Tuesday",
                start_time="09:00",
                end_time="11:00",
                category="EXAM",
            ),
            FixedEvent(
                event_id="FE_ALL",
                title="Ăn trưa",
                day_of_week="ALL",
                start_time="12:00",
                end_time="12:45",
                category="MEAL",
            ),
        ],
    )
    empty_sched = ScheduleOutput(
        status="SUCCESS",
        solver_used="SCORED_GREEDY",
        execution_time_ms=0.5,
        summary=ScheduleSummary(total_tasks_requested=0, tasks_placed=0, tasks_unplaced=0),
        blocks=[],
    )
    ics_out = export_to_ics(empty_sched, profile=prof_14)
    # Next Tuesday (d=8) exported on 14-day horizon while ALL stays 7 days (d0..d6)
    assert "UID:smartschedule-fixed-FE_W2_EXPLICIT-d8@" in ics_out
    assert "DTSTART;TZID=Asia/Ho_Chi_Minh:20261215T090000" in ics_out
    assert "UID:smartschedule-fixed-FE_ALL-d6@" in ics_out
    assert "UID:smartschedule-fixed-FE_ALL-d7@" not in ics_out


def test_calendar_7d_f5_clear_all_start_day_and_list_horizon_contracts():
    app_js = (REPO_ROOT / "smartschedule" / "ui" / "app.js").read_text(encoding="utf-8")
    assert "savedH === 7 || savedH === 14 ? savedH : 14" in app_js
    assert "state.unconfirmedPastBlocks = [];" in app_js
    assert "state.copilotPendingDraft = null;" in app_js
    assert "if (state.scrubberStartDay > days - 1)" in app_js
    assert 'count === 1\n        ? `Theo ngày · T2 ${fmtDDMM(offStart)}`' in app_js

    popover_block_start = app_js.index('pop.querySelectorAll("[data-range-start-day]")')
    popover_block_end = app_js.index("pop.querySelector(\"#inpRangeWeekStart\")", popover_block_start)
    assert "state.viewWeekOffset = 0;" in app_js[popover_block_start:popover_block_end]

    list_js = (REPO_ROOT / "smartschedule" / "ui" / "js" / "render-list.js").read_text(encoding="utf-8")
    assert "const maxBlockDay = blocks.reduce(" in list_js
    assert "maxBlockDay >= 7 ? 14 : 7" in list_js
