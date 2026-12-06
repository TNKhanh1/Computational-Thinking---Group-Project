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
            return SimpleNamespace(
                parsed=None,
                text=json.dumps(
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
                ),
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

