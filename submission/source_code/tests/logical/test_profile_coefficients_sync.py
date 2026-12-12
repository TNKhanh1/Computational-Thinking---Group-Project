"""Regression tests verifying personal profile coefficients persist and propagate end-to-end."""

from __future__ import annotations

from fastapi.testclient import TestClient

from smartschedule.api.app import app
from smartschedule.api.chat.brain_executor import execute_brain_plan
from smartschedule.api.chat.handlers import process_chat_turn
from smartschedule.core.cross_week_adapter import adapt_preferences_for_next_week
from smartschedule.core.models import CommitmentsProfile, Task
from smartschedule.core.storage import append_completion_log
from smartschedule.nlp.chat_brain import BrainProfileSpec, ChatBrainPlan

client = TestClient(app)


def _base_commitments() -> dict:
    return {
        "planning_week_start": "2026-11-30T00:00:00+07:00",
        "now": "2026-11-30T08:00:00+07:00",
        "horizon_days": 7,
        "sleep_schedule": {"daily_start_time": "23:30", "daily_end_time": "06:30"},
        "focus_preference": "MORNING",
        "energy_profile": {
            "focus_preference": "MORNING",
            "morning_level": 3,
            "afternoon_level": 2,
            "evening_level": 1,
            "night_level": 1,
        },
        "estimate_habit": "RARELY",
        "buffer_mode": "COGNITIVE_LOAD",
        "alpha_light": 1.0,
        "alpha_heavy": 1.0,
    }


def test_profile_coefficients_persist_and_drive_solver():
    quiz_res = client.post(
        "/api/biorhythm/quiz-evaluate",
        json={
            "commitments": _base_commitments(),
            "answers": {
                "q1_peak_window": "EVENING",
                "q2_focus_stamina": "LIGHT",
                "q3_estimate_habit": "OFTEN",
                "q4_post_class_recovery": "SEPARATE_SESSION",
                "q5_pacing_style": "EARLY_FINISH",
                "q6_late_evening_energy": "HIGH",
            },
        },
    )
    assert quiz_res.status_code == 200, quiz_res.text
    upd = quiz_res.json()["updated_commitments"]

    assert upd["buffer_mode"] == "COGNITIVE_LOAD"
    assert upd["alpha_heavy"] == 1.5
    assert upd["alpha_light"] == 1.25
    assert upd["default_work_rhythm"] == "LIGHT"
    assert upd["pacing_style"] == "EARLY_FINISH"
    assert upd["recovery_style"] == "SEPARATE_SESSION"
    assert upd["late_evening_energy"] == "HIGH"

    # CommitmentsProfile round-trip must preserve all fields without stripping them
    dumped = CommitmentsProfile.model_validate(upd).model_dump(mode="json")
    assert dumped["default_work_rhythm"] == "LIGHT"
    assert dumped["pacing_style"] == "EARLY_FINISH"
    assert dumped["recovery_style"] == "SEPARATE_SESSION"
    assert dumped["late_evening_energy"] == "HIGH"
    assert dumped["bio_quiz_meta"]["work_rhythm"] == "LIGHT"

    # Solver must apply alpha_heavy=1.50 (60m L3 -> 90m) and LIGHT chunk bounds (<= 45m)
    plan_res = client.post(
        "/api/plan",
        json={
            "commitments": dumped,
            "tasks": [
                {
                    "task_id": "T_HEAVY",
                    "title": "Làm đồ án thuật toán",
                    "duration_min": 60,
                    "deadline_day": "Thursday",
                    "deadline_time": "23:00",
                    "priority": 4,
                    "cognitive_load": 3,
                    "category": "PROJECT",
                }
            ],
            "algorithm": "SCORED_GREEDY",
        },
    )
    assert plan_res.status_code == 200, plan_res.text
    blocks = [b for b in plan_res.json()["blocks"] if b["task_id"] == "T_HEAVY"]
    assert len(blocks) >= 2
    assert sum(b["duration_min"] for b in blocks) == 90
    assert all(b["duration_min"] <= 45 for b in blocks)


def test_weekly_review_reads_sqlite_m7_logs_and_never_steps_rhythm_up():
    ws_id = "test_wk_review_m7_cols_ws"
    for idx in range(3):
        append_completion_log(
            workspace_id=ws_id,
            task_id=f"T_LOG_{idx}",
            category="ASSIGNMENT",
            estimated_duration_min=60,
            actual_duration_min=90,
        )

    comm = _base_commitments()
    comm["default_work_rhythm"] = "LIGHT"
    comm["bio_quiz_meta"] = {"completed": True, "work_rhythm": "LIGHT"}

    res = client.post(
        "/api/biorhythm/weekly-review",
        json={
            "workspace_id": ws_id,
            "commitments": comm,
            "feelings": {
                "f1_best_window": "EVENING",
                "f2_density_feel": "TOO_DENSE",
                "f3_session_feel": "TOO_LONG",
                "f4_buffer_feel": "TOO_TIGHT",
            },
            "incomplete_past_logs": [],
            "completed_history": [],
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["telemetry"]["avg_overrun_ratio"] >= 1.4
    upd = body["updated_commitments"]
    assert upd["buffer_mode"] == "COGNITIVE_LOAD"
    assert upd["alpha_heavy"] >= 1.4
    assert upd["estimate_habit"] == "OFTEN"
    assert upd["default_work_rhythm"] == "LIGHT"


def test_chat_offline_and_llm_update_profile_sync_real_coefficients():
    base_comm = _base_commitments()

    # Offline chat updates sleep, chronotype (syncing energy_profile!), and estimate_habit (syncing alpha!)
    res_sleep = process_chat_turn(
        {"prompt": "Đổi giờ ngủ từ 23:00 đến 06:30", "commitments": base_comm, "auto_save": False}
    )
    assert res_sleep["status"] == "APPLIED"
    assert res_sleep["updated_commitments"]["sleep_schedule"]["daily_start_time"] == "23:00"
    assert res_sleep["updated_commitments"]["sleep_schedule"]["daily_end_time"] == "06:30"

    res_chrono = process_chat_turn(
        {
            "prompt": "Mình là cú đêm, tỉnh táo nhất vào buổi tối và hay ước lượng thiếu",
            "commitments": res_sleep["updated_commitments"],
            "auto_save": False,
        }
    )
    assert res_chrono["status"] == "APPLIED"
    upd_c = res_chrono["updated_commitments"]
    assert upd_c["focus_preference"] == "EVENING"
    assert upd_c["energy_profile"]["evening_level"] == 3
    assert upd_c["estimate_habit"] == "OFTEN"
    assert upd_c["buffer_mode"] == "COGNITIVE_LOAD"
    assert upd_c["alpha_heavy"] == 1.5

    # LLM execute_brain_plan UPDATE_PROFILE must also sync energy_profile, alpha, rhythm, pacing, recovery
    plan = ChatBrainPlan(
        thinking_summary_vi="Cập nhật toàn bộ gu học tập.",
        action="UPDATE_PROFILE",
        reply_vi="Đã cập nhật hồ sơ.",
        profile_update=BrainProfileSpec(
            focus_preference="AFTERNOON",
            estimate_habit="SOMETIMES",
            default_work_rhythm="FLOW",
            pacing_style="EVEN_SPREAD",
            recovery_style="SHORT_BREAK",
        ),
    )
    prof_model = CommitmentsProfile.model_validate(base_comm)
    exec_res = execute_brain_plan(
        plan=plan,
        meta={"mode": "gemini", "model": "gemini-flash"},
        profile=prof_model,
        tasks_raw=[],
        pinned_raw=[],
        completed_blocks={},
        algorithm="SCORED_GREEDY",
        workspace_id="test_llm_prof_sync",
        auto_save=False,
        now_day="Monday",
        t0=0.0,
        last_task_id=None,
        finalize_fn=lambda **kw: {
            "status": "APPLIED",
            "updated_commitments": kw["profile"].model_dump(mode="json"),
        },
        past_time_checker=lambda *a, **k: None,
        disruption_handler=None,
        payload={"prompt": "Mình tỉnh táo chiều"},
    )
    assert exec_res is not None
    u_llm = exec_res["updated_commitments"]
    assert u_llm["focus_preference"] == "AFTERNOON"
    assert u_llm["energy_profile"]["afternoon_level"] == 3
    assert u_llm["estimate_habit"] == "SOMETIMES"
    assert u_llm["alpha_light"] == 1.15
    assert u_llm["alpha_heavy"] == 1.25
    assert u_llm["default_work_rhythm"] == "FLOW"
    assert u_llm["pacing_style"] == "EVEN_SPREAD"
    assert u_llm["recovery_style"] == "SHORT_BREAK"


def test_cross_week_adapter_syncs_estimate_habit_and_work_rhythm():
    prof = CommitmentsProfile.model_validate({**_base_commitments(), "default_work_rhythm": "FLOW"})
    tasks = [
        Task(
            task_id="T_CW_1",
            title="Đồ án lớn",
            duration_min=120,
            deadline_day="Friday",
            cognitive_load=3,
            category="PROJECT",
        )
    ]
    logs = [
        {
            "category": "PROJECT",
            "estimated_duration_min": 60,
            "actual_duration_min": 90,
            "planned_duration_min": 75,
            "fatigue_after": 0.9,
            "adhered": True,
            "window": "MORNING",
        },
        {
            "category": "PROJECT",
            "estimated_duration_min": 60,
            "actual_duration_min": 96,
            "planned_duration_min": 75,
            "fatigue_after": 0.85,
            "adhered": False,
            "window": "MORNING",
        },
    ]
    res = adapt_preferences_for_next_week(prof, tasks, logs)
    adapted_prof = res["adapted_profile"]
    assert adapted_prof.alpha_heavy > 1.35
    assert adapted_prof.estimate_habit == "OFTEN"
    assert adapted_prof.default_work_rhythm == "BALANCED"
