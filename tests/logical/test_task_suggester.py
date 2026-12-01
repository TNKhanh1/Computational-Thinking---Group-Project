"""Tests for Quick Add Task AI option suggester and /api/tasks/suggest-options endpoint."""

import sys

from fastapi.testclient import TestClient

from smartschedule.api.app import app
from smartschedule.nlp.task_suggester import suggest_task_options


def _sample_commitments():
    return {
        "student_id": "TEST_USER",
        "planning_week_start": "2026-11-30T00:00:00+07:00",
        "now": "2026-11-30T09:00:00+07:00",
        "horizon_days": 7,
        "focus_preference": "MORNING",
        "sleep_schedule": {
            "daily_start_time": "23:30",
            "daily_end_time": "06:30",
            "is_hard_lock": True,
        },
        "fixed_events": [
            {
                "event_id": "EV_CLASS",
                "title": "Lớp học sáng",
                "day_of_week": ["Monday", "Wednesday"],
                "start_time": "08:00",
                "end_time": "11:00",
                "category": "ACADEMIC_CLASS",
            }
        ],
    }


def test_task_suggester_lazy_import_no_genai():
    """Importing task_suggester must not eagerly load google.genai at module top level."""
    import ast
    from pathlib import Path
    import smartschedule.nlp.task_suggester as mod

    tree = ast.parse(Path(mod.__file__).read_text(encoding="utf-8"))
    top_imports = []
    for node in tree.body:
        if isinstance(node, ast.Import):
            top_imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            top_imports.append(node.module)
    for mod_name in top_imports:
        assert "google" not in mod_name
        assert "genai" not in mod_name
        assert "chat_brain" not in mod_name
        assert "parser_controller" not in mod_name


def test_suggest_options_missing_duration_and_deadline_keywords():
    commitments = _sample_commitments()

    exam_res = suggest_task_options({"title": "Ôn thi Giải tích", "commitments": commitments})
    assert exam_res["source"] == "heuristic"
    assert len(exam_res["options"]) == 3
    assert set(exam_res["missing_fields"]) == {"duration_min", "deadline"}
    assert all(opt["title"] == "Ôn thi Giải tích" for opt in exam_res["options"])
    assert all(opt["category"] == "EXAM" for opt in exam_res["options"])
    assert all(opt["duration_min"] % 15 == 0 and opt["duration_min"] >= 15 for opt in exam_res["options"])

    lab_res = suggest_task_options({"title": "Làm Lab Python", "commitments": commitments})
    assert len(lab_res["options"]) == 3
    assert all(opt["category"] == "LAB" for opt in lab_res["options"])

    read_res = suggest_task_options({"title": "Đọc tài liệu chương 3", "commitments": commitments})
    assert len(read_res["options"]) == 3
    assert all(opt["category"] == "READING" for opt in read_res["options"])


def test_suggest_options_preserves_user_duration_when_deadline_blank():
    res = suggest_task_options(
        {
            "title": "Viết báo cáo nhóm",
            "duration_min": 75,
            "commitments": _sample_commitments(),
        }
    )
    assert res["missing_fields"] == ["deadline"]
    assert len(res["options"]) == 3
    assert all(opt["duration_min"] == 75 for opt in res["options"])
    assert any(opt["deadline_date"] is not None for opt in res["options"])
    assert any(opt["deadline_date"] is None for opt in res["options"])


def test_suggest_options_preserves_user_deadline_when_duration_blank():
    res = suggest_task_options(
        {
            "title": "Bài tập CTDL",
            "deadline_date": "2026-12-03",
            "deadline_time": "21:00",
            "commitments": _sample_commitments(),
        }
    )
    assert res["missing_fields"] == ["duration_min"]
    assert len(res["options"]) == 3
    assert all(opt["deadline_date"] == "2026-12-03" for opt in res["options"])
    assert all(opt["deadline_time"] == "21:00" for opt in res["options"])
    durations = [opt["duration_min"] for opt in res["options"]]
    assert len(set(durations)) == 3


def test_suggest_options_all_blank():
    res = suggest_task_options({"commitments": _sample_commitments()})
    assert set(res["missing_fields"]) == {"title", "duration_min", "deadline"}
    assert len(res["options"]) == 3
    assert all(bool(opt["title"].strip()) for opt in res["options"])
    assert "Lịch trống" in res["schedule_context_vi"]


def test_api_suggest_options_and_index_ui():
    client = TestClient(app)

    home = client.get("/")
    assert home.status_code == 200
    assert "btnOpenQuickAddTask" in home.text
    assert "quickAddTaskModal" in home.text
    assert "btnOpenInputModal" not in home.text

    resp = client.post(
        "/api/tasks/suggest-options",
        json={
            "title": "Ôn tập giữa kỳ",
            "commitments": _sample_commitments(),
            "tasks": [],
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["options"]) == 3
    assert data["schedule_context_vi"]
    for opt in data["options"]:
        assert opt["title"] == "Ôn tập giữa kỳ"
        assert opt["duration_min"] % 15 == 0
        assert opt["reason_vi"]


def test_suggest_options_long_task_includes_multi_session_parts():
    commitments = _sample_commitments()
    res = suggest_task_options(
        {
            "title": "Làm đồ án môn học",
            "duration_min": 240,
            "deadline_date": "2026-12-06",
            "deadline_time": "23:59",
            "commitments": commitments,
        }
    )
    assert len(res["options"]) == 3
    multi_opts = [o for o in res["options"] if len(o.get("session_parts") or []) >= 3]
    assert len(multi_opts) >= 1, f"Expected multi-session decomposition for 240m task, got {res['options']}"
    for opt in multi_opts:
        parts = opt["session_parts"]
        assert sum(int(p["duration_min"]) for p in parts) == opt["duration_min"]
        assert all(int(p["duration_min"]) % 15 == 0 and int(p["duration_min"]) >= 30 for p in parts)
