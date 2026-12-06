"""Focused regression tests for small localized bugfixes on main."""

from __future__ import annotations

import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from smartschedule.api.app import app
from smartschedule.api.auth import issue_access_token
from smartschedule.api.chat.handlers import process_chat_turn
from smartschedule.core.exporter import export_to_ics
from smartschedule.core.ics_importer import _unescape_ics_text, parse_ics_calendar
from smartschedule.core.models import (
    CommitmentsProfile,
    FixedEvent,
    ScheduleBlock,
    ScheduleOutput,
    ScheduleSummary,
    SleepSchedule,
)
from smartschedule.nlp import doc_attachment_parser
from smartschedule.nlp.llm_rate_guard import get_rate_guard


def _sample_profile() -> CommitmentsProfile:
    return CommitmentsProfile(
        student_id="SMALL_FIX_TEST",
        planning_week_start="2026-11-02T00:00:00+07:00",
        now="2026-11-02T08:00:00+07:00",
        sleep_schedule=SleepSchedule(daily_start_time="23:30", daily_end_time="06:30"),
        horizon_days=7,
    )


def test_offline_plural_delete_uses_fold_without_nameerror() -> None:
    prof = _sample_profile()
    tasks = [
        {
            "task_id": "T_LT_1",
            "title": "Học lý thuyết Toán rời rạc",
            "duration_min": 60,
            "deadline_day": "Friday",
            "deadline_time": "23:59",
            "priority": 3,
            "category": "READING",
        },
        {
            "task_id": "T_LT_2",
            "title": "Học lý thuyết Mạng máy tính",
            "duration_min": 60,
            "deadline_day": "Friday",
            "deadline_time": "23:59",
            "priority": 3,
            "category": "READING",
        },
        {
            "task_id": "T_KEEP",
            "title": "Làm bài tập Web",
            "duration_min": 60,
            "deadline_day": "Friday",
            "deadline_time": "23:59",
            "priority": 3,
            "category": "ASSIGNMENT",
        },
    ]
    res = process_chat_turn(
        {
            "prompt": "Xóa các task học lý thuyết",
            "commitments": prof.model_dump(mode="json"),
            "tasks": tasks,
            "auto_save": False,
        }
    )
    assert res["status"] == "APPLIED"
    assert res["intent"] == "DELETE_ITEM"
    remaining_ids = [t["task_id"] for t in res["updated_tasks"]]
    assert remaining_ids == ["T_KEEP"]


def test_doc_attachment_parser_gemini_retry_signature_and_rate_guard(monkeypatch: pytest.MonkeyPatch) -> None:
    guard = get_rate_guard()
    guard.reset_all()
    monkeypatch.setenv("ENABLE_CHAT_BRAIN_IN_TESTS", "1")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.5-flash")

    calls: list[str] = []

    class _FakeModels:
        def generate_content(self, *, model, contents, config):
            calls.append(model)
            if len(calls) == 1:
                raise RuntimeError("429 RESOURCE_EXHAUSTED: quota exceeded")
            fenced_payload = json.dumps(
                {
                    "doc_title": "Lab 01",
                    "subtasks": [
                        {
                            "title": "Cài đặt môi trường",
                            "estimated_min": 30,
                            "cognitive_load": 1,
                            "depends_on_prev": False,
                            "category": "LAB",
                        }
                    ],
                }
            )
            return SimpleNamespace(
                parsed=None,
                text=f"```json\n{fenced_payload}\n```",
            )

    from smartschedule.nlp import chat_brain

    monkeypatch.setattr(
        chat_brain,
        "genai",
        SimpleNamespace(Client=lambda **_kw: SimpleNamespace(models=_FakeModels())),
    )

    # First call hits 429 -> strictly 1 call + cooldown recorded (no AttributeError)
    res1 = doc_attachment_parser._try_gemini_doc_decomposition(
        filename="lab01.txt",
        compressed_text="Step 1: Setup",
        prompt_hint="Chia giúp bài lab",
        api_key_override="AIzaSyDocAuditTestKey123",
    )
    assert res1 is None
    assert calls == ["gemini-3.5-flash"]

    # Second key succeeds cleanly with positional signature (no TypeError)
    res2 = doc_attachment_parser._try_gemini_doc_decomposition(
        filename="lab01.txt",
        compressed_text="Step 1: Setup",
        prompt_hint="Chia giúp bài lab",
        api_key_override="AIzaSyDocAuditTestKey456",
    )
    assert res2 is not None
    assert res2["doc_title"] == "Lab 01"
    assert res2["subtasks"][0]["title"] == "Cài đặt môi trường"
    guard.reset_all()


def test_ics_unescape_single_pass_and_exporter_escaping_comma_overnight() -> None:
    # Single-pass unescaping must keep literal backslash before 'n' intact
    assert _unescape_ics_text(r"C:\\notes\; part\, 1\nnext") == "C:\\notes; part, 1 next"

    prof = CommitmentsProfile(
        student_id="ICS_EXP_TEST",
        planning_week_start="2026-11-02T00:00:00+07:00",
        now="2026-11-02T08:00:00+07:00",
        sleep_schedule=SleepSchedule(daily_start_time="23:30", daily_end_time="06:30"),
        fixed_events=[
            FixedEvent(
                event_id="FE_COMMA",
                title="Lab A, Group; 1",
                day_of_week="Monday, Wednesday",
                start_time="08:00",
                end_time="09:00",
                category="ACADEMIC_CLASS",
            ),
            FixedEvent(
                event_id="FE_NIGHT",
                title="Ca trực đêm",
                day_of_week="Friday",
                start_time="22:00",
                end_time="02:00",
                category="WORK",
            ),
        ],
    )
    sched = ScheduleOutput(
        status="SUCCESS",
        solver_used="SCORED_GREEDY",
        execution_time_ms=1.0,
        summary=ScheduleSummary(
            total_tasks_requested=1,
            tasks_placed=1,
            tasks_unplaced=0,
        ),
        blocks=[
            ScheduleBlock(
                block_id="B1",
                task_id="T1",
                title="Code C:\\repo, test; fix",
                day="Monday",
                start_slot=40,
                end_slot=44,
                start_time="10:00",
                end_time="11:00",
                duration_min=60,
                priority=4,
                deadline_str="Friday 23:59",
                deadline_slot=479,
                category="CODING",
                cognitive_load=3,
                reason="Line 1\nLine 2; ok",
            )
        ],
    )
    ics_out = export_to_ics(sched, profile=prof)
    assert "SUMMARY:[T1] Code C:\\\\repo\\, test\\; fix" in ics_out
    assert "Reason: Line 1\\nLine 2\\; ok" in ics_out
    assert "UID:smartschedule-fixed-FE_COMMA-d0@" in ics_out
    assert "UID:smartschedule-fixed-FE_COMMA-d2@" in ics_out
    # Overnight Friday 22:00 -> Saturday 02:00 (2026-11-06 -> 2026-11-07)
    assert "DTSTART;TZID=Asia/Ho_Chi_Minh:20261106T220000" in ics_out
    assert "DTEND;TZID=Asia/Ho_Chi_Minh:20261107T020000" in ics_out

    parsed = parse_ics_calendar(ics_out)
    assert parsed["stats"]["total_vevents"] == 4


def test_calendar_hide_sleep_uses_slot_day_index_and_repair_reads_stability_score() -> None:
    cal_js = Path("smartschedule/ui/js/render-calendar.js").read_text(encoding="utf-8")
    assert "const dayStartSlot = d * 96;" in cal_js
    assert "const ovEnd = Math.min(dayEndSlot, Number(blk.end_slot));" in cal_js
    assert "blk.day === d" not in cal_js
    assert "pb.day === d" not in cal_js

    app_js = Path("smartschedule/ui/app.js").read_text(encoding="utf-8")
    assert "res.stability_score ?? res.stability_pct" in app_js


def test_overload_modal_schema_and_deepseek_status_badge_contracts() -> None:
    modals_js = Path("smartschedule/ui/js/modals.js").read_text(encoding="utf-8")
    assert "sched?.overload?.options" in modals_js
    assert "POSTPONE_LOWEST" in modals_js
    assert "SHORTEN_TASK" in modals_js
    assert "ALLOW_SPLIT" in modals_js
    assert "SKIP_HABIT" in modals_js
    assert "overload_options" not in modals_js
    assert "DEFER_LOW_PRIORITY" not in modals_js

    app_js = Path("smartschedule/ui/app.js").read_text(encoding="utf-8")
    assert "✨ Đang bật AI ${provName} (${mdl})" in app_js
    assert 'prefProv === "deepseek" ? "DeepSeek"' not in app_js
    assert 'const isDeepseekProv = prefProv === "deepseek";' in app_js
    assert "state.chatBrainStatus?.has_deepseek_key" in app_js
    assert "if (isInvalidKey && !hasEnvForProv)" in app_js


def test_repair_endpoint_enforces_resolve_workspace_id(monkeypatch: pytest.MonkeyPatch) -> None:
    client = TestClient(app)
    monkeypatch.setenv("SMARTSCHEDULE_AUTH_REQUIRED", "true")

    r_unauth = client.post(
        "/api/repair",
        json={
            "workspace_id": "victim_ws",
            "commitments": _sample_profile().model_dump(mode="json"),
            "tasks": [],
        },
    )
    assert r_unauth.status_code == 401

    token = issue_access_token("u_audit_42", "audit42@example.com", "Audit User")
    captured_ws: list[str] = []
    monkeypatch.setattr(
        "smartschedule.api.app.load_workspace_state",
        lambda workspace_id="default": captured_ws.append(workspace_id) or None,
    )
    r_auth = client.post(
        "/api/repair",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "workspace_id": "victim_ws",
            "commitments": _sample_profile().model_dump(mode="json"),
            "tasks": [],
        },
    )
    assert r_auth.status_code == 200
    assert captured_ws == ["user:u_audit_42"]





