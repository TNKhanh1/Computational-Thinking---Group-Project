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
    assert fn_body.index("await api.importIcs(content") < fn_body.index("pushUndoSnapshot(state,")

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


def test_export_csv_timetable_format_includes_bom_fixed_events_and_week2():
    from smartschedule.core.exporter import export_to_csv
    from smartschedule.core.models import (
        CommitmentsProfile,
        FixedEvent,
        ScheduleBlock,
        ScheduleOutput,
        ScheduleSummary,
        SleepSchedule,
    )

    prof = CommitmentsProfile(
        student_id="CSV_TEST",
        planning_week_start="2026-12-07T00:00:00+07:00",
        now="2026-12-07T08:00:00+07:00",
        horizon_days=14,
        sleep_schedule=SleepSchedule(daily_start_time="23:30", daily_end_time="06:30"),
        fixed_events=[
            FixedEvent(
                event_id="FE_CLASS",
                title="CS252 Tư duy tính toán",
                day_of_week=["Monday", "Wednesday"],
                start_time="07:30",
                end_time="10:00",
                category="ACADEMIC_CLASS",
            ),
            FixedEvent(
                event_id="FE_LUNCH",
                title="Ăn trưa",
                day_of_week="ALL",
                start_time="12:00",
                end_time="12:45",
                category="MEAL",
            ),
        ],
    )
    sched = ScheduleOutput(
        status="PARTIAL_SUCCESS",
        solver_used="SCORED_GREEDY",
        execution_time_ms=1.2,
        summary=ScheduleSummary(total_tasks_requested=2, tasks_placed=1, tasks_unplaced=1),
        blocks=[
            ScheduleBlock(
                block_id="B1",
                task_id="T1",
                title="Ôn tập Giải tích",
                day="Next Tuesday",
                start_slot=7 * 96 + 96 + 56,
                end_slot=7 * 96 + 96 + 62,
                start_time="14:00",
                end_time="15:30",
                duration_min=90,
                priority=4,
                deadline_str="Next Wednesday 22:00",
                deadline_slot=7 * 96 + 2 * 96 + 88,
                category="STUDY",
                cognitive_load=3,
                reason="[SCORED_GREEDY] Khối #1",
            )
        ],
        unplaced_tasks=[
            {
                "task_id": "T2",
                "title": "Bài quá hạn",
                "duration_min": 60,
                "deadline": "Monday 07:00",
                "reason": "Quá hạn chót.",
            }
        ],
    )

    raw_csv = export_to_csv(sched, profile=prof, layout="raw")
    assert raw_csv.startswith("block_id,task_id,title,day")

    tt_csv = export_to_csv(sched, profile=prof, layout="timetable")
    assert tt_csv.startswith("\ufeff")
    assert "THỜI KHÓA BIỂU TUẦN — SMARTSCHEDULE" in tt_csv
    assert "BẢNG THỜI KHÓA BIỂU — TUẦN 1" in tt_csv
    assert "BẢNG THỜI KHÓA BIỂU — TUẦN 2" in tt_csv
    assert "Thứ 2 (07/12)" in tt_csv
    assert "Chủ Nhật (13/12)" in tt_csv
    assert "CS252 Tư duy tính toán" in tt_csv
    assert "Ăn trưa" in tt_csv
    assert "Ôn tập Giải tích" in tt_csv
    assert "CÔNG VIỆC CHƯA XẾP ĐƯỢC / QUÁ HẠN" in tt_csv
    assert "Bài quá hạn" in tt_csv
    assert "block_id,task_id" not in tt_csv
    assert "start_slot" not in tt_csv

    tt_csv_sleep = export_to_csv(sched, profile=prof, layout="timetable", hide_sleep=False)
    assert "00:00 - 01:00" in tt_csv_sleep
    assert "[Giờ ngủ] 00:00-06:30 Giờ ngủ" in tt_csv_sleep


def test_export_ics_friendly_mode_and_vtimezone_round_trip():
    from smartschedule.api.v3_services import parse_ics_content
    from smartschedule.core.exporter import export_to_ics
    from smartschedule.core.ics_importer import parse_ics_calendar
    from smartschedule.core.models import (
        CommitmentsProfile,
        FixedEvent,
        ScheduleBlock,
        ScheduleOutput,
        ScheduleSummary,
        SleepSchedule,
    )

    prof = CommitmentsProfile(
        student_id="ICS_FRIENDLY",
        planning_week_start="2026-12-07T00:00:00+07:00",
        now="2026-12-07T08:00:00+07:00",
        horizon_days=14,
        sleep_schedule=SleepSchedule(daily_start_time="23:30", daily_end_time="06:30"),
        fixed_events=[
            FixedEvent(
                event_id="FE_1",
                title="CS252 Tư duy tính toán",
                day_of_week="Monday",
                start_time="07:30",
                end_time="10:00",
                category="ACADEMIC_CLASS",
            ),
            FixedEvent(
                event_id="FE_DISRUPT",
                title="Khám bệnh",
                day_of_week="Tuesday",
                start_time="15:00",
                end_time="16:00",
                category="DISRUPTION",
            ),
        ],
    )
    sched = ScheduleOutput(
        status="SUCCESS",
        solver_used="SCORED_GREEDY",
        execution_time_ms=1.0,
        summary=ScheduleSummary(total_tasks_requested=1, tasks_placed=1, tasks_unplaced=0),
        blocks=[
            ScheduleBlock(
                block_id="ICS_T11_P1",
                task_id="ICS_T11",
                title="Làm bài tập Vật Lý",
                day="Friday",
                start_slot=4 * 96 + 40,
                end_slot=4 * 96 + 46,
                start_time="10:00",
                end_time="11:30",
                duration_min=90,
                priority=4,
                deadline_str="Friday 17:00",
                deadline_slot=4 * 96 + 68,
                chunk_index=1,
                total_chunks=2,
                category="ASSIGNMENT",
                cognitive_load=2,
                reason="[SCORED_GREEDY] Khối #1",
            )
        ],
    )

    ics_friendly = export_to_ics(sched, profile=prof, friendly=True)
    assert "BEGIN:VTIMEZONE" in ics_friendly
    assert "TZID:Asia/Ho_Chi_Minh" in ics_friendly
    assert "SUMMARY:Làm bài tập Vật Lý (Phần 1/2)" in ics_friendly
    assert "SUMMARY:CS252 Tư duy tính toán" in ics_friendly
    assert "[ICS_T11]" not in ics_friendly
    assert "[FIXED]" not in ics_friendly
    assert "RRULE:FREQ=WEEKLY;COUNT=2" in ics_friendly

    parsed_core = parse_ics_calendar(ics_friendly)
    assert parsed_core["stats"]["total_vevents"] == 3
    parsed_v3 = parse_ics_content(ics_friendly)
    assert len(parsed_v3["fixed_events"]) + len(parsed_v3["tasks"]) == 3


def test_export_printable_html_timetable_xss_safe_overnight_and_empty():
    from smartschedule.core.exporter import export_to_printable_html
    from smartschedule.core.models import (
        CommitmentsProfile,
        FixedEvent,
        ScheduleBlock,
        ScheduleOutput,
        ScheduleSummary,
        SleepSchedule,
    )

    prof = CommitmentsProfile(
        student_id="HTML_TEST",
        planning_week_start="2026-12-07T00:00:00+07:00",
        now="2026-12-07T08:00:00+07:00",
        horizon_days=7,
        sleep_schedule=SleepSchedule(daily_start_time="23:30", daily_end_time="06:30"),
        fixed_events=[
            FixedEvent(
                event_id="FE_NIGHT",
                title="Trực lab đêm",
                day_of_week="Friday",
                start_time="22:00",
                end_time="01:00",
                category="WORK",
            )
        ],
    )
    sched = ScheduleOutput(
        status="SUCCESS",
        solver_used="SCORED_GREEDY",
        execution_time_ms=0.8,
        summary=ScheduleSummary(total_tasks_requested=1, tasks_placed=1, tasks_unplaced=0),
        blocks=[
            ScheduleBlock(
                block_id="B_XSS",
                task_id="T_XSS",
                title="<script>alert('xss')</script> Ôn bài",
                day="Monday",
                start_slot=36,
                end_slot=40,
                start_time="09:00",
                end_time="10:00",
                duration_min=60,
                priority=3,
                deadline_str="Monday 18:00",
                deadline_slot=72,
                category="STUDY",
                cognitive_load=2,
            )
        ],
    )
    html_out = export_to_printable_html(sched, profile=prof, hide_sleep=True)
    assert "size: A4 landscape;" in html_out
    assert "Tuần: 07/12/2026 – 13/12/2026" in html_out
    assert "THỜI KHÓA BIỂU TUẦN 1 — SMARTSCHEDULE" not in html_out
    assert "DANH SÁCH CHI TIẾT" not in html_out
    assert "Giờ ngủ bảo vệ" not in html_out
    assert "text-overflow: ellipsis" not in html_out
    assert "Trực lab đêm" in html_out
    assert "&lt;script&gt;alert(&#x27;xss&#x27;)&lt;/script&gt;" in html_out
    assert "<script>alert('xss')</script>" not in html_out

    # Test hide_sleep=True vs hide_sleep=False on daytime-only schedule
    prof_day = CommitmentsProfile(
        student_id="HTML_SLEEP_TEST",
        planning_week_start="2026-12-07T00:00:00+07:00",
        now="2026-12-07T08:00:00+07:00",
        horizon_days=7,
        sleep_schedule=SleepSchedule(daily_start_time="23:30", daily_end_time="06:30"),
        fixed_events=[],
    )
    html_hide_sleep = export_to_printable_html(sched, profile=prof_day, hide_sleep=True)
    assert '<div class="tt-sleep"' not in html_hide_sleep
    assert ">00:00<" not in html_hide_sleep
    assert ">06:00<" in html_hide_sleep

    html_show_sleep = export_to_printable_html(sched, profile=prof_day, hide_sleep=False)
    assert '<div class="tt-sleep"' in html_show_sleep
    assert "🌙 Ngủ 00:00–06:30" in html_show_sleep
    assert "🌙 Ngủ 23:30–24:00" in html_show_sleep
    assert "Giờ ngủ" in html_show_sleep
    assert ">00:00<" in html_show_sleep
    assert ">24:00<" in html_show_sleep

    empty_sched = ScheduleOutput(
        status="SUCCESS",
        solver_used="SCORED_GREEDY",
        execution_time_ms=0.2,
        summary=ScheduleSummary(total_tasks_requested=0, tasks_placed=0, tasks_unplaced=0),
        blocks=[],
    )
    empty_html = export_to_printable_html(empty_sched, profile=None)
    assert "Tuần này hiện chưa có lịch học hoặc công việc nào được xếp." in empty_html


def test_api_export_endpoints_and_ui_pdf_print_contracts():
    from fastapi.testclient import TestClient
    from smartschedule.api.app import app

    client = TestClient(app)
    payload = {
        "commitments": {
            "student_id": "API_EXP",
            "planning_week_start": "2026-12-07T00:00:00+07:00",
            "now": "2026-12-07T08:00:00+07:00",
            "horizon_days": 14,
            "sleep_schedule": {"daily_start_time": "23:30", "daily_end_time": "06:30"},
            "fixed_events": [
                {
                    "event_id": "FE1",
                    "title": "Ăn trưa",
                    "day_of_week": "ALL",
                    "start_time": "12:00",
                    "end_time": "12:45",
                    "category": "MEAL",
                }
            ],
        },
        "tasks": [
            {
                "task_id": "T1",
                "title": "Làm Lab 03",
                "duration_min": 60,
                "deadline_day": "Tuesday",
                "deadline_time": "20:00",
                "priority": 4,
            }
        ],
    }

    r_csv_tt = client.post("/api/export/csv", json={**payload, "layout": "timetable"})
    assert r_csv_tt.status_code == 200
    assert r_csv_tt.text.startswith("\ufeff")
    assert "Ăn trưa" in r_csv_tt.text
    assert "Làm Lab 03" in r_csv_tt.text

    r_ics_friendly = client.post("/api/export/ics", json={**payload, "friendly": True})
    assert r_ics_friendly.status_code == 200
    assert "BEGIN:VTIMEZONE" in r_ics_friendly.text
    assert "[FIXED]" not in r_ics_friendly.text
    assert "RRULE:FREQ=WEEKLY;COUNT=2" in r_ics_friendly.text

    r_html = client.post("/api/export/html", json=payload)
    assert r_html.status_code == 200
    assert "text/html" in r_html.headers["content-type"]
    assert "Tuần: 07/12/2026 – 13/12/2026" in r_html.text
    assert "THỜI KHÓA BIỂU TUẦN" not in r_html.text
    assert '<div class="tt-sleep"' not in r_html.text

    r_html_sleep = client.post("/api/export/html", json={**payload, "hide_sleep": False})
    assert r_html_sleep.status_code == 200
    assert '<div class="tt-sleep"' in r_html_sleep.text
    assert "🌙 Ngủ 00:00–06:30" in r_html_sleep.text

    r_xlsx = client.post("/api/export/xlsx", json=payload)
    assert r_xlsx.status_code == 200
    assert "spreadsheetml.sheet" in r_xlsx.headers.get("content-type", "")

    r_bio_fallback = client.post("/api/export/pdf_biorhythm", json={**payload, "allow_html_fallback": True})
    assert r_bio_fallback.status_code == 200
    ct_bio = r_bio_fallback.headers.get("content-type", "")
    assert ct_bio.startswith("text/html") or ct_bio.startswith("application/pdf")

    r_sched_fallback = client.post("/api/export/pdf_schedule", json={**payload, "allow_html_fallback": True, "hide_sleep": False})
    assert r_sched_fallback.status_code == 200

    r_bio_html = client.post("/api/export/html_biorhythm", json=payload)
    assert r_bio_html.status_code == 200
    assert "<svg " in r_bio_html.text

    index_html = client.get("/").text
    assert 'id="btnExportPdf"' not in index_html
    for btn_id in ("btnExportXlsx", "btnExportPdfSchedule", "btnExportPdfBiorhythm"):
        assert f'id="{btn_id}"' in index_html
    shell_css = client.get("/css/shell.css").text
    assert "@media print" in shell_css
    app_js = (REPO_ROOT / "smartschedule" / "ui" / "app.js").read_text(encoding="utf-8")
    assert "allow_html_fallback = true" in app_js
    assert 'getElementById("btnExportPdfSchedule")?.addEventListener("click", () => handleExportPrintablePdf())' in app_js


def _parse_cell_ref(ref: str) -> tuple[int, int]:
    col_str = "".join(ch for ch in ref if ch.isalpha())
    row_num = int("".join(ch for ch in ref if ch.isdigit()))
    col_num = 0
    for ch in col_str:
        col_num = col_num * 26 + (ord(ch.upper()) - ord("A") + 1)
    return row_num, col_num


def test_export_xlsx_has_visual_timetable_first_sheet_no_merge_overlaps():
    import io
    import xml.etree.ElementTree as ET
    import zipfile
    from smartschedule.core.models import (
        CommitmentsProfile,
        FixedEvent,
        ScheduleBlock,
        ScheduleOutput,
        ScheduleSummary,
        SleepSchedule,
    )
    from smartschedule.core.pretty_exporter import export_biorhythm_to_printable_html, export_to_xlsx

    prof = CommitmentsProfile(
        student_id="XLSX_GRID",
        planning_week_start="2026-12-07T00:00:00+07:00",
        now="2026-12-07T08:00:00+07:00",
        horizon_days=7,
        sleep_schedule=SleepSchedule(daily_start_time="23:30", daily_end_time="06:30"),
        fixed_events=[
            FixedEvent(
                event_id="FE_CLS",
                title="CS252 Tư duy tính toán",
                day_of_week=["Monday", "Wednesday"],
                start_time="07:30",
                end_time="10:00",
                category="ACADEMIC_CLASS",
            ),
            FixedEvent(
                event_id="FE_LUNCH",
                title="Ăn trưa <script>safe</script>",
                day_of_week="ALL",
                start_time="12:00",
                end_time="12:45",
                category="MEAL",
            ),
        ],
    )
    sched = ScheduleOutput(
        status="SUCCESS",
        solver_used="SCORED_GREEDY",
        execution_time_ms=1.1,
        summary=ScheduleSummary(total_tasks_requested=1, tasks_placed=1, tasks_unplaced=0),
        blocks=[
            ScheduleBlock(
                block_id="B1",
                task_id="T1",
                title="Làm Lab 03",
                day="Tuesday",
                start_slot=96 + 56,
                end_slot=96 + 62,
                start_time="14:00",
                end_time="15:30",
                duration_min=90,
                priority=4,
                deadline_str="Friday 20:00",
                deadline_slot=4 * 96 + 80,
                category="CODING",
                cognitive_load=3,
                reason="[SCORED_GREEDY] Khối #1",
            )
        ],
    )

    for hide_flag in (True, False):
        raw_xlsx = export_to_xlsx(sched, profile=prof, hide_sleep=hide_flag)
        with zipfile.ZipFile(io.BytesIO(raw_xlsx)) as zf:
            names = set(zf.namelist())
            assert {"xl/workbook.xml", "xl/worksheets/sheet1.xml", "xl/worksheets/sheet2.xml", "xl/worksheets/sheet3.xml"}.issubset(names)
            for name in names:
                if name.endswith((".xml", ".rels")):
                    ET.fromstring(zf.read(name))

            wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
            ns = {"main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
            sheets = wb_root.findall(".//main:sheets/main:sheet", ns)
            assert [s.attrib["name"] for s in sheets] == ["Thoi Khoa Bieu", "Lich Trinh Tuan", "Nhip Sinh Hoc"]
            wb_view = wb_root.find(".//main:workbookView", ns)
            assert wb_view is not None and wb_view.attrib.get("activeTab") == "0"

            sheet1 = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
            sheet2 = zf.read("xl/worksheets/sheet2.xml").decode("utf-8")
            sheet3 = zf.read("xl/worksheets/sheet3.xml").decode("utf-8")
            assert "LỊCH TRÌNH HỌC TẬP" in sheet1
            assert "HỒ SƠ NHỊP SINH HỌC" in sheet2
            assert 'tabSelected="1"' in sheet3
            assert "Thứ 2 (07/12)" in sheet3
            assert "CS252 Tư duy tính toán" in sheet3
            assert "Làm Lab 03" in sheet3
            for jargon in ("SCORED_GREEDY", "start_slot", "end_slot", "chunk_index"):
                assert jargon not in sheet3

            if hide_flag:
                assert "00:00 - 01:00" not in sheet3
                assert "🌙 Ngủ 00:00–06:30" not in sheet3
            else:
                assert "00:00 - 01:00" in sheet3
                assert "🌙 Ngủ 00:00–06:30" in sheet3

            # Verify zero overlapping mergeCell ranges in sheet3.xml
            s3_root = ET.fromstring(zf.read("xl/worksheets/sheet3.xml"))
            seen_coords = set()
            for mc in s3_root.findall(".//main:mergeCell", ns):
                start_ref, end_ref = mc.attrib["ref"].split(":")
                r1, c1 = _parse_cell_ref(start_ref)
                r2, c2 = _parse_cell_ref(end_ref)
                assert r2 >= r1 and c2 >= c1
                for r in range(r1, r2 + 1):
                    for c in range(c1, c2 + 1):
                        assert (r, c) not in seen_coords, f"Overlapping merge at {(r, c)} in {mc.attrib['ref']}"
                        seen_coords.add((r, c))

    bio_html = export_biorhythm_to_printable_html(profile=prof, schedule=sched)
    assert "Hồ Sơ Mô Phỏng Nhịp Sinh Học" in bio_html
    assert '<svg xmlns="http://www.w3.org/2000/svg"' in bio_html
    assert "size: A4 portrait;" in bio_html
    assert "&lt;script&gt;safe&lt;/script&gt;" in bio_html
    assert "<script>safe</script>" not in bio_html


def test_ics_export_reimport_preserves_pinned_blocks_tasks_and_fixed_events():
    from fastapi.testclient import TestClient
    from smartschedule.api.app import app

    client = TestClient(app)
    comm = {
        "student_id": "ICS_ROUNDTRIP",
        "planning_week_start": "2026-12-07T00:00:00+07:00",
        "now": "2026-12-07T07:30:00+07:00",
        "horizon_days": 7,
        "estimate_habit": "SOMETIMES",
        "focus_preference": "BALANCED",
        "sleep_schedule": {"daily_start_time": "23:30", "daily_end_time": "06:30"},
        "fixed_events": [
            {
                "event_id": "FE_MEAL_B",
                "title": "Ăn sáng",
                "day_of_week": "ALL",
                "start_time": "07:00",
                "end_time": "07:30",
                "category": "MEAL",
            },
            {
                "event_id": "FE_MEAL_L",
                "title": "Ăn trưa",
                "day_of_week": "ALL",
                "start_time": "12:00",
                "end_time": "12:45",
                "category": "MEAL",
            },
            {
                "event_id": "FE_CLS",
                "title": "CS252 Tư duy tính toán",
                "day_of_week": ["Monday", "Wednesday"],
                "start_time": "08:00",
                "end_time": "10:00",
                "category": "ACADEMIC_CLASS",
            },
        ],
    }
    tasks = [
        {
            "task_id": "T_VAN",
            "title": "Viết bài nghị luận Văn",
            "duration_min": 120,
            "deadline_day": "Thursday",
            "deadline_time": "22:00",
            "priority": 4,
            "category": "ASSIGNMENT",
            "cognitive_load": 2,
            "is_splittable": True,
            "min_chunk_min": 45,
            "max_chunk_min": 90,
        },
        {
            "task_id": "T_LAB",
            "title": "Lập trình Lab Cấu trúc dữ liệu",
            "duration_min": 120,
            "deadline_day": "Friday",
            "deadline_time": "20:00",
            "priority": 5,
            "category": "CODING",
            "cognitive_load": 3,
            "is_splittable": True,
            "min_chunk_min": 45,
            "max_chunk_min": 90,
        },
        {
            "task_id": "T_ENG",
            "title": "Làm đề Tiếng Anh",
            "duration_min": 60,
            "deadline_day": "Wednesday",
            "deadline_time": "21:00",
            "priority": 3,
            "category": "READING",
            "cognitive_load": 1,
            "is_splittable": False,
        },
    ]

    # Pin 1 chunk of T_VAN on Tuesday 14:00-15:15 and T_ENG on Wednesday 19:00-20:00
    initial_pins = [
        {
            "block_id": "T_VAN_P1",
            "task_id": "T_VAN",
            "title": "Viết bài nghị luận Văn",
            "day": "Tuesday",
            "start_time": "14:00",
            "end_time": "15:15",
            "start_slot": 96 + 56,
            "end_slot": 96 + 61,
            "duration_min": 75,
            "priority": 4,
            "category": "ASSIGNMENT",
            "cognitive_load": 2,
            "deadline_str": "Thursday 22:00",
            "chunk_index": 1,
            "total_chunks": 2,
            "state": "PINNED",
        },
        {
            "block_id": "T_ENG_P1",
            "task_id": "T_ENG",
            "title": "Làm đề Tiếng Anh",
            "day": "Wednesday",
            "start_time": "19:00",
            "end_time": "20:00",
            "start_slot": 2 * 96 + 76,
            "end_slot": 2 * 96 + 80,
            "duration_min": 60,
            "priority": 3,
            "category": "READING",
            "cognitive_load": 1,
            "deadline_str": "Wednesday 21:00",
            "chunk_index": 1,
            "total_chunks": 1,
            "state": "PINNED",
        },
    ]

    plan_res = client.post(
        "/api/plan",
        json={"commitments": comm, "tasks": tasks, "pinned_blocks": initial_pins, "algorithm": "SCORED_GREEDY"},
    )
    assert plan_res.status_code == 200, plan_res.text
    orig_sched = plan_res.json()

    exp_res = client.post(
        "/api/export/ics",
        json={
            "commitments": comm,
            "tasks": tasks,
            "pinned_blocks": initial_pins,
            "schedule": orig_sched,
            "algorithm": "SCORED_GREEDY",
            "friendly": True,
        },
    )
    assert exp_res.status_code == 200, exp_res.text
    ics_text = exp_res.text

    imp_res = client.post(
        "/api/import/ics",
        json={"content": ics_text, "planning_week_start": comm["planning_week_start"]},
    )
    assert imp_res.status_code == 200, imp_res.text
    parsed = imp_res.json()

    # Fixed events must not explode 7x and study tasks must not leak into fixed_events (nor "Văn" -> MEAL!)
    assert len(parsed["fixed_events"]) == 3
    fe_by_id = {fe["event_id"]: fe for fe in parsed["fixed_events"]}
    assert fe_by_id["FE_MEAL_B"]["day_of_week"] == "ALL"
    assert fe_by_id["FE_CLS"]["day_of_week"] == ["Monday", "Wednesday"]
    assert all(t["title"] != "Viết bài nghị luận Văn" for t in parsed["fixed_events"])

    # Tasks must restore original unbuffered durations, categories, and deadlines
    assert len(parsed["tasks"]) == 3
    t_by_id = {t["task_id"]: t for t in parsed["tasks"]}
    assert t_by_id["T_VAN"]["duration_min"] == 120
    assert t_by_id["T_VAN"]["category"] == "ASSIGNMENT"
    assert t_by_id["T_VAN"]["deadline_day"] == "Thursday"
    assert t_by_id["T_LAB"]["duration_min"] == 120
    assert t_by_id["T_ENG"]["duration_min"] == 60

    # Pinned blocks must restore identically
    assert len(parsed["pinned_blocks"]) == 2
    p_by_bid = {pb["block_id"]: pb for pb in parsed["pinned_blocks"]}
    assert p_by_bid["T_VAN_P1"]["start_slot"] == 96 + 56
    assert p_by_bid["T_VAN_P1"]["end_slot"] == 96 + 61
    assert p_by_bid["T_ENG_P1"]["start_slot"] == 2 * 96 + 76
    assert p_by_bid["T_ENG_P1"]["end_slot"] == 2 * 96 + 80

    # Re-solve using imported data must preserve pinned positions and identical block layout
    comm_reimported = {**comm, "fixed_events": parsed["fixed_events"]}
    replan_res = client.post(
        "/api/plan",
        json={
            "commitments": comm_reimported,
            "tasks": parsed["tasks"],
            "pinned_blocks": parsed["pinned_blocks"],
            "algorithm": "SCORED_GREEDY",
        },
    )
    assert replan_res.status_code == 200, replan_res.text
    replan_sched = replan_res.json()
    orig_sig = sorted((b["task_id"], b["chunk_index"], b["start_slot"], b["end_slot"]) for b in orig_sched["blocks"])
    replan_sig = sorted((b["task_id"], b["chunk_index"], b["start_slot"], b["end_slot"]) for b in replan_sched["blocks"])
    assert replan_sig == orig_sig

    # Also verify importing into a future week keeps deadlines relative & preserves pins
    imp_future = client.post(
        "/api/import/ics",
        json={"content": ics_text, "planning_week_start": "2027-01-11T00:00:00+07:00"},
    )
    assert imp_future.status_code == 200
    future_parsed = imp_future.json()
    assert all(not t.get("due") for t in future_parsed["tasks"])
    assert len(future_parsed["pinned_blocks"]) == 2



