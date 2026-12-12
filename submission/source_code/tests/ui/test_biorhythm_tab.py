"""Verification tests for the Biorhythm & Daily Routine workspace tab."""

from fastapi.testclient import TestClient

from smartschedule.api.app import app

client = TestClient(app)


def test_biorhythm_tab_markup_and_invariants():
    """Verify Biorhythm tab, panel, JS/CSS assets, and preserved DOM invariants."""
    home = client.get("/")
    assert home.status_code == 200
    html = home.text

    assert 'id="navBtnBiorhythm"' in html
    assert 'data-view-tab="biorhythm"' in html
    assert 'id="viewBiorhythm"' in html
    # Chat stays the default active view and guarded string remains absent
    assert '<div class="view-panel active" id="viewChat"' in html
    assert "Nền năng lượng sinh học" not in html
    assert 'id="btnOpenQuickAddTask"' in html
    assert 'id="btnOpenInputModal"' not in html

    js_res = client.get("/js/render-biorhythm.js")
    assert js_res.status_code == 200
    assert "renderBiorhythmView" in js_res.text
    assert "onMutateCommitments" in js_res.text
    assert "bio-wave-card" in js_res.text
    assert "btnBioJumpCalendar" in js_res.text

    css_res = client.get("/css/biorhythm.css")
    assert css_res.status_code == 200
    assert ".bio-wave-svg" in css_res.text
    assert ".bio-subtabs" in css_res.text


def test_biorhythm_profile_meals_habits_plan_integration():
    """Verify sleep + 3 meals + custom energy_profile + PersonalHabit solve cleanly with 0 hard violations."""
    commitments = {
        "student_id": "BIO_USER",
        "planning_week_start": "2026-11-30T00:00:00+07:00",
        "now": "2026-11-30T08:00:00+07:00",
        "horizon_days": 7,
        "focus_preference": "MORNING",
        "energy_profile": {
            "focus_preference": "MORNING",
            "morning_level": 2,
            "afternoon_level": 3,
            "evening_level": 3,
            "night_level": 1,
        },
        "buffer_mode": "COGNITIVE_LOAD",
        "sleep_schedule": {
            "daily_start_time": "23:00",
            "daily_end_time": "06:30",
            "is_hard_lock": True,
        },
        "fixed_events": [
            {
                "event_id": "MEAL_BREAKFAST",
                "title": "Bữa sáng",
                "day_of_week": "ALL",
                "start_time": "07:15",
                "end_time": "07:45",
                "category": "MEAL",
            },
            {
                "event_id": "MEAL_LUNCH",
                "title": "Bữa trưa",
                "day_of_week": "ALL",
                "start_time": "12:00",
                "end_time": "12:45",
                "category": "MEAL",
            },
            {
                "event_id": "MEAL_DINNER",
                "title": "Bữa tối",
                "day_of_week": "ALL",
                "start_time": "18:30",
                "end_time": "19:15",
                "category": "MEAL",
            },
        ],
        "personal_habits": [
            {
                "habit_id": "HABIT_RUN",
                "name": "Chạy bộ",
                "preferred_window": "AFTERNOON",
                "frequency_per_week": 3,
                "duration_min": 45,
                "category": "HABIT",
                "cognitive_load": 1,
            }
        ],
    }

    res = client.post(
        "/api/plan",
        json={
            "commitments": commitments,
            "tasks": [
                {
                    "task_id": "T_STUDY",
                    "title": "Ôn tập Giải tích",
                    "duration_min": 60,
                    "deadline_day": "Thursday",
                    "deadline_time": "21:00",
                    "priority": 4,
                    "category": "EXAM",
                    "cognitive_load": 3,
                }
            ],
            "algorithm": "SCORED_GREEDY",
        },
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["metrics"]["hard_violations"] == 0
    titles = [b["title"] for b in data["blocks"]]
    assert any("Chạy bộ" in t for t in titles)
    assert any("Ôn tập Giải tích" in t for t in titles)
