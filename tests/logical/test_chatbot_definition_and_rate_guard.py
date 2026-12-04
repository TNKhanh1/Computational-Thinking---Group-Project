"""
Comprehensive Verification Suite for Definition Laws (`DEF-1..DEF-4`),
API & Rate Guard Protection (`API-1..API-5`), Regression Guards (`Chốt 1..11`),
and Deterministic Executor Hardening (`tests/logical/test_chatbot_definition_and_rate_guard.py`).
"""

from __future__ import annotations

import functools
import json
from types import SimpleNamespace
import time
from typing import Any, Dict, List

import pytest
from fastapi.testclient import TestClient

from smartschedule.api.app import app
from smartschedule.api.chat.brain_executor import (
    apply_avoid_windows_safely,
    execute_brain_plan,
    sanitize_ai_quick_chips,
)
from smartschedule.api.chat.disruption_chat import handle_disruption_chat_turn
from smartschedule.api.chat.handlers import (
    _build_past_time_clarification,
    _finalize_solve_and_package,
    process_chat_turn,
)
from smartschedule.core.grid_manager import TimeGridManager
from smartschedule.core.models import CommitmentsProfile, FixedEvent, SleepSchedule, Task
from smartschedule.core.utils import SLOTS_PER_DAY, parse_day_to_index, parse_time_to_slot_offset
from smartschedule.nlp import chat_brain, context_router
from smartschedule.nlp.chat_brain import (
    BrainCompleteSpec,
    BrainDeleteSpec,
    BrainDependencySpec,
    BrainDisruptionSpec,
    BrainFixedEventSpec,
    BrainQuickChip,
    BrainTaskSpec,
    BrainTaskUpdateSpec,
    ChatBrainPlan,
    _build_genai_client,
    _get_model_candidates,
    discover_available_models,
    save_gemini_api_key_to_env,
)
from smartschedule.nlp.llm_rate_guard import GeminiRateGuard, get_rate_guard, key_fingerprint, resolve_safe_rpm


@pytest.fixture(autouse=True)
def _reset_rate_guard_and_caches():
    get_rate_guard().reset_all()
    chat_brain._BRAIN_CLIENT_CACHE.clear()
    chat_brain._UNAVAILABLE_BRAIN_MODELS.clear()
    yield
    get_rate_guard().reset_all()
    chat_brain._BRAIN_CLIENT_CACHE.clear()
    chat_brain._UNAVAILABLE_BRAIN_MODELS.clear()


def _base_profile(*, now: str = "2026-11-02T08:00:00+07:00", horizon_days: int = 7) -> CommitmentsProfile:
    return CommitmentsProfile(
        student_id="DEF_GUARD_TEST",
        planning_week_start="2026-11-02T00:00:00+07:00",
        now=now,
        sleep_schedule=SleepSchedule(daily_start_time="23:30", daily_end_time="06:30", is_hard_lock=True),
        fixed_events=[
            FixedEvent(
                event_id="MEAL_LUNCH",
                title="Ăn trưa",
                day_of_week="ALL",
                start_time="12:00",
                end_time="12:45",
                category="MEAL",
            ),
            FixedEvent(
                event_id="CLASS_DSA",
                title="Lý thuyết DSA",
                day_of_week="Monday",
                start_time="09:00",
                end_time="11:00",
                category="ACADEMIC_CLASS",
            ),
        ],
        horizon_days=horizon_days,
    )


def _exec(
    plan: ChatBrainPlan,
    *,
    profile: CommitmentsProfile | None = None,
    tasks_raw: list | None = None,
    pinned_raw: list | None = None,
    payload: Dict[str, Any] | None = None,
    now_day: str = "Monday",
    meta: Dict[str, Any] | None = None,
):
    prof = profile or _base_profile()
    t0 = time.perf_counter()
    finalize = functools.partial(
        _finalize_solve_and_package,
        algorithm="SCORED_GREEDY",
        workspace_id="test_def_guard_ws",
        auto_save=False,
        t0=t0,
    )
    return execute_brain_plan(
        plan=plan,
        meta=meta or {"model_used": "gemini-3.5-flash", "parse_ms": 80.0},
        profile=prof,
        tasks_raw=list(tasks_raw or []),
        pinned_raw=list(pinned_raw or []),
        completed_blocks={},
        algorithm="SCORED_GREEDY",
        workspace_id="test_def_guard_ws",
        auto_save=False,
        now_day=now_day,
        t0=t0,
        last_task_id=None,
        finalize_fn=finalize,
        past_time_checker=_build_past_time_clarification,
        disruption_handler=lambda d: handle_disruption_chat_turn(d),
        payload=payload if payload is not None else {"record_completion": False},
    )


# ---------------------------------------------------------------------------
# DEF-1..DEF-4: Strict Definition Enforcement
# ---------------------------------------------------------------------------


def test_def1_strips_hallucinated_clock_times_when_prompt_has_no_hours():
    prof = _base_profile()
    res = _exec(
        ChatBrainPlan(
            action="ADD_TASKS",
            reply_vi="Đã xếp Ôn Giải tích.",
            tasks_to_add=[
                BrainTaskSpec(
                    title="Ôn Giải tích",
                    duration_min=60,
                    deadline_day="Friday",
                    start_time="10:00",  # hallucinated over CLASS_DSA (09:00-11:00)
                    end_time="11:00",
                    preferred_window="MORNING",
                )
            ],
        ),
        profile=prof,
        payload={"prompt": "Học Ôn Giải tích 1 tiếng trước Thứ 6", "record_completion": False},
    )
    assert res["status"] == "APPLIED"
    added = res["updated_tasks"][0]
    assert added["buffer_mode"] == "COGNITIVE_LOAD"
    assert added["start_after"] is None
    assert res["schedule"]["metrics"]["hard_violations"] == 0
    assert len(res["schedule"]["blocks"]) >= 1


def test_def2_blocks_fixed_task_and_fixed_event_overlaps_never_overwrite():
    prof = _base_profile()
    pinned = [
        {
            "block_id": "PIN_1",
            "task_id": "T_PIN",
            "title": "Họp nhóm ghim cứng",
            "day": "Monday",
            "start_time": "15:00",
            "end_time": "16:30",
            "start_slot": 15 * 4,
            "end_slot": 16 * 4 + 2,
            "state": "PINNED",
        }
    ]

    # 1. Overlap MEAL (H1)
    meal_res = _exec(
        ChatBrainPlan(
            action="ADD_TASKS",
            reply_vi="Đã thêm.",
            tasks_to_add=[
                BrainTaskSpec(
                    title="Đọc tài liệu",
                    duration_min=60,
                    deadline_day="Monday",
                    start_time="12:00",
                    end_time="13:00",
                )
            ],
        ),
        profile=prof,
        payload={"prompt": "Đọc tài liệu từ 12:00 đến 13:00 hôm nay", "record_completion": False},
    )
    assert meal_res["status"] == "NEEDS_CLARIFICATION"
    assert meal_res.get("conflict") == "DEFINITION_OVERLAP"
    assert "Ăn trưa" in meal_res["reply_vi"]
    assert len(meal_res["quick_chips"]) >= 1

    # 2. Overlap SLEEP (H2)
    sleep_res = _exec(
        ChatBrainPlan(
            action="ADD_TASKS",
            reply_vi="Đã thêm.",
            tasks_to_add=[
                BrainTaskSpec(
                    title="Code khuya",
                    duration_min=60,
                    deadline_day="Tuesday",
                    start_time="01:00",
                    end_time="02:00",
                )
            ],
        ),
        profile=prof,
        payload={"prompt": "Code khuya từ 01:00 đến 02:00 thứ 3", "record_completion": False},
    )
    assert sleep_res["status"] == "NEEDS_CLARIFICATION"
    assert sleep_res.get("conflict") == "DEFINITION_OVERLAP"
    assert "giờ ngủ" in sleep_res["reply_vi"].lower()

    # 3. Overlap ACADEMIC_CLASS (H1)
    class_res = _exec(
        ChatBrainPlan(
            action="ADD_TASKS",
            reply_vi="Đã thêm.",
            tasks_to_add=[
                BrainTaskSpec(
                    title="Chơi game",
                    duration_min=60,
                    deadline_day="Monday",
                    start_time="09:30",
                    end_time="10:30",
                )
            ],
        ),
        profile=prof,
        payload={"prompt": "Chơi game từ 09:30 đến 10:30 hôm nay", "record_completion": False},
    )
    assert class_res["status"] == "NEEDS_CLARIFICATION"
    assert class_res.get("conflict") == "DEFINITION_OVERLAP"
    assert "Lý thuyết DSA" in class_res["reply_vi"]

    # 4. Overlap PINNED (H3)
    pin_res = _exec(
        ChatBrainPlan(
            action="ADD_TASKS",
            reply_vi="Đã thêm.",
            tasks_to_add=[
                BrainTaskSpec(
                    title="Học Toán",
                    duration_min=60,
                    deadline_day="Monday",
                    start_time="15:30",
                    end_time="16:30",
                )
            ],
        ),
        profile=prof,
        pinned_raw=pinned,
        payload={"prompt": "Học Toán từ 15:30 đến 16:30 hôm nay", "record_completion": False},
    )
    assert pin_res["status"] == "NEEDS_CLARIFICATION"
    assert pin_res.get("conflict") == "DEFINITION_OVERLAP"
    assert "ghim" in pin_res["reply_vi"].lower()

    # 5. ADD_FIXED_EVENT overlapping MEAL
    fe_res = _exec(
        ChatBrainPlan(
            action="ADD_FIXED_EVENT",
            reply_vi="Đã thêm lịch lặp.",
            fixed_event_to_add=BrainFixedEventSpec(
                title="Học thêm",
                day_of_week=["Tuesday"],
                start_time="12:15",
                end_time="13:15",
                category="ACADEMIC_CLASS",
            ),
        ),
        profile=prof,
    )
    assert fe_res["status"] == "NEEDS_CLARIFICATION"
    assert fe_res.get("conflict") == "DEFINITION_OVERLAP"
    assert len(fe_res["updated_commitments"]["fixed_events"]) == 2


def test_def3_reply_vi_replaces_hallucinated_clock_with_real_solver_blocks():
    prof = _base_profile()
    res = _exec(
        ChatBrainPlan(
            action="ADD_TASKS",
            reply_vi="Đã xếp Ôn Toán vào lúc 12:00-13:00 hôm nay.",  # overlaps MEAL!
            tasks_to_add=[
                BrainTaskSpec(
                    title="Ôn Toán",
                    duration_min=60,
                    deadline_day="Monday",
                    preferred_window="AFTERNOON",
                )
            ],
        ),
        profile=prof,
        payload={"prompt": "Ôn Toán 60 phút trong hôm nay", "record_completion": False},
    )
    assert res["status"] == "APPLIED"
    placed = [b for b in res["schedule"]["blocks"] if b["title"] == "Ôn Toán"]
    assert placed
    assert "12:00-13:00" not in res["reply_vi"]
    assert placed[0]["start_time"] in res["reply_vi"]


def test_def4_sanitize_ai_quick_chips_filters_sleep_meal_past_and_replaces():
    prof = _base_profile(now="2026-11-02T10:30:00+07:00")
    chips = [
        {"label": "Đêm 01:00-02:00", "prompt": "Hôm nay từ 01:00 đến 02:00"},
        {"label": "Trưa 12:00-12:45", "prompt": "Hôm nay từ 12:00 đến 12:45"},
        {"label": "Sáng đã qua 07:00-08:00", "prompt": "Hôm nay từ 07:00 đến 08:00"},
        {"label": "Chiều hợp lệ 14:00-15:00", "prompt": "Hôm nay từ 14:00 đến 15:00"},
    ]
    cleaned = sanitize_ai_quick_chips(chips, prof, [], now_day="Monday")
    prompts = " | ".join(c["prompt"] for c in cleaned)
    assert "01:00 đến 02:00" not in prompts
    assert "12:00 đến 12:45" not in prompts
    assert "07:00 đến 08:00" not in prompts
    assert "14:00" in prompts
    assert len(cleaned) >= 2
    gm = TimeGridManager()
    gm.initialize_from_profile(prof)
    assert gm.is_range_free(parse_time_to_slot_offset("11:00"), 4)
    assert gm.is_range_free(parse_time_to_slot_offset("14:00"), 4)


# ---------------------------------------------------------------------------
# API-1..API-5 & Rate Guard & Discovery & Config Verification
# ---------------------------------------------------------------------------


def test_api1_api2_api4_client_hardening_429_single_call_and_cooldown(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(chat_brain, "_load_local_env", lambda: None)
    monkeypatch.setenv("ENABLE_CHAT_BRAIN_IN_TESTS", "1")
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("LLM_PROVIDER_ORDER", "gemini")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "")
    monkeypatch.setenv("LLM_FALLBACK_API_KEY", "")
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyFakeKeyForUnitTest123456")

    created_clients: list[dict[str, Any]] = []
    generate_calls: list[str] = []

    class FakeModels:
        def list(self):
            return [
                SimpleNamespace(name="models/gemini-2.5-flash", supported_actions=["generateContent"]),
            ]

        def generate_content(self, *, model, contents, config):
            generate_calls.append(model)
            raise RuntimeError("429 RESOURCE_EXHAUSTED retryDelay: 25s")

    def fake_client_ctor(**kwargs):
        created_clients.append(kwargs)
        return SimpleNamespace(models=FakeModels())

    monkeypatch.setattr(chat_brain, "genai", SimpleNamespace(Client=fake_client_ctor))
    monkeypatch.setattr(context_router, "genai", SimpleNamespace(Client=fake_client_ctor))

    # Build client verifies HttpOptions(timeout=12000, attempts=1)
    _build_genai_client("AIzaSyFakeKeyForUnitTest123456")
    assert len(created_clients) == 1
    http_opt = created_clients[0]["http_options"]
    assert getattr(http_opt, "timeout", None) == 12000
    assert getattr(getattr(http_opt, "retry_options", None), "attempts", None) == 1

    # Turn 1: hits 429 -> strictly 1 API call (no 6-model loop, no context_router online cascade)
    res1 = process_chat_turn(
        {
            "prompt": "Thêm việc Học tiếng Anh 60 phút trước Thứ 6",
            "commitments": _base_profile().model_dump(mode="json"),
            "tasks": [],
            "auto_save": False,
        }
    )
    assert len(generate_calls) == 1
    assert res1["chat_engine"]["error_code"] == "QUOTA_EXCEEDED"
    assert res1["status"] == "APPLIED"

    # Turn 2 during cooldown: 0 outgoing API calls!
    res2 = process_chat_turn(
        {
            "prompt": "Thêm việc Ôn Văn 45 phút trước Thứ 7",
            "commitments": _base_profile().model_dump(mode="json"),
            "tasks": [],
            "auto_save": False,
        }
    )
    assert len(generate_calls) == 1
    assert res2["chat_engine"]["error_code"] == "COOLDOWN_ACTIVE"
    assert resolve_safe_rpm("gemini-2.5-flash") == 8
    assert resolve_safe_rpm("gemini-2.5-flash-lite") == 12


def test_api3_discover_models_and_invalid_key_does_not_overwrite_env(monkeypatch: pytest.MonkeyPatch, tmp_path):
    monkeypatch.setenv("ENABLE_CHAT_BRAIN_IN_TESTS", "1")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    fake_key = "AIzaSyDiscoverKeyTest987654"

    class FakeModels:
        def list(self):
            return [
                SimpleNamespace(name="models/text-embedding-004", supported_actions=["embedContent"]),
                SimpleNamespace(name="models/imagen-3.0", supported_actions=["predict"]),
                SimpleNamespace(name="models/gemini-2.5-flash-lite", supported_actions=["generateContent"]),
                SimpleNamespace(name="models/gemini-2.5-flash", supported_actions=["generateContent"]),
            ]

    monkeypatch.setattr(
        chat_brain,
        "genai",
        SimpleNamespace(Client=lambda **kwargs: SimpleNamespace(models=FakeModels())),
    )
    models = discover_available_models(fake_key, force_refresh=True)
    assert "gemini-2.5-flash" in models
    assert "gemini-2.5-flash-lite" in models
    assert all("embedding" not in m and "imagen" not in m for m in models)
    assert not any(m.startswith("models/") for m in models)
    assert _get_model_candidates(fake_key)[0] == "gemini-2.5-flash"

    # When discovery cache is cleared (offline unit test behavior preserved - Chốt 1)
    get_rate_guard().invalidate_key_cache()
    assert _get_model_candidates("OfflineTestKey")[0] == "gemini-3.5-flash"
    assert "gemini-2.5-flash" not in _get_model_candidates("OfflineTestKey")

    # Invalid key via /api/chat/config MUST NOT overwrite valid .env key
    env_file = tmp_path / ".env"
    save_gemini_api_key_to_env("AIzaSyValidOldKey111", env_path=env_file)
    monkeypatch.setattr(chat_brain, "_ENV_TARGET_PATH", env_file)
    monkeypatch.setattr(
        "smartschedule.api.app.verify_gemini_api_key",
        lambda k: {"key_valid": False, "error_code": "INVALID_API_KEY", "error_vi": "Key sai"},
    )
    client = TestClient(app)
    resp = client.post("/api/chat/config", json={"gemini_api_key": "AIzaSyBadKey999"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["saved"] is False
    assert body["key_valid"] is False
    assert "AIzaSyValidOldKey111" in env_file.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# Bugs 2, 5, 6, 8, 10, 12, 13: Executor, Routing, Avoid Windows & Fast-Path
# ---------------------------------------------------------------------------


def test_mode_hint_keeps_llm_active_while_attachments_preserve_p14a(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("ENABLE_CHAT_BRAIN_IN_TESTS", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyModeHintTestKey1234")
    llm_calls: list[str] = []

    def fake_plan(**kwargs):
        llm_calls.append(kwargs.get("mode_hint", ""))
        return (
            ChatBrainPlan(
                action="ADD_TASKS",
                reply_vi="Đã thêm việc.",
                tasks_to_add=[BrainTaskSpec(title="Làm quiz", duration_min=45, deadline_day="Friday")],
            ),
            {"model_used": "gemini-3.5-flash", "parse_ms": 50.0},
        )

    monkeypatch.setattr("smartschedule.api.chat.handlers.plan_chat_turn_with_llm", fake_plan)
    prof = _base_profile()
    res = process_chat_turn(
        {
            "prompt": "Làm quiz 45 phút trước Thứ 6",
            "mode_hint": "ADD_TASK",
            "commitments": prof.model_dump(mode="json"),
            "tasks": [],
            "auto_save": False,
        }
    )
    assert res["status"] == "APPLIED"
    assert llm_calls == ["ADD_TASK"]

    # Attachments with explicit underestimate MUST still trigger P14a BEFORE ChatBrain (Chốt 5)
    res_att = process_chat_turn(
        {
            "prompt": "Làm đồ án 30 phút trước Thứ 6",
            "commitments": prof.model_dump(mode="json"),
            "tasks": [],
            "attachments": [
                {
                    "filename": "Lab01.txt",
                    "content": "Part 1: Setup (60 min)\nPart 2: Implement (90 min)",
                }
            ],
            "auto_save": False,
        }
    )
    assert res_att["status"] == "NEEDS_CLARIFICATION"
    assert res_att.get("conflict") == "USER_VS_DOC_UNDERESTIMATE"
    assert len(llm_calls) == 1  # did NOT burn an LLM call on underestimated doc conflict


def test_avoid_windows_single_day_afternoon_and_multiday_safety():
    prof = _base_profile(now="2026-11-02T07:30:00+07:00")
    # 1. Single-day avoid MORNING -> start_after >= 12:00
    pw1, sa_d1, dl_t1, sa_t1 = apply_avoid_windows_safely(
        avoid_wins=["MORNING"],
        pref_win=None,
        target_day="Tuesday",
        sa_day_norm="Tuesday",
        sa_time=None,
        dl_time="23:59",
        duration_min=60,
        cognitive_load=2,
        profile=prof,
        pinned_raw=[],
        now_day="Monday",
    )
    assert sa_d1 == "Tuesday" and sa_t1 == "12:00"
    assert pw1 in ("AFTERNOON", "EVENING")

    # 2. Single-day avoid AFTERNOON -> chooses clean MORNING/EVENING without crashing
    pw2, sa_d2, dl_t2, sa_t2 = apply_avoid_windows_safely(
        avoid_wins=["AFTERNOON"],
        pref_win=None,
        target_day="Tuesday",
        sa_day_norm="Tuesday",
        sa_time=None,
        dl_time="23:59",
        duration_min=60,
        cognitive_load=2,
        profile=prof,
        pinned_raw=[],
        now_day="Monday",
    )
    assert pw2 in ("MORNING", "EVENING")

    # 3. Multi-day task avoid MORNING -> MUST NOT clip start_after to deadline_day 12:00 (Chốt 4)
    pw3, sa_d3, dl_t3, sa_t3 = apply_avoid_windows_safely(
        avoid_wins=["MORNING"],
        pref_win=None,
        target_day="Friday",
        sa_day_norm=None,
        sa_time=None,
        dl_time="23:59",
        duration_min=90,
        cognitive_load=2,
        profile=prof,
        pinned_raw=[],
        now_day="Monday",
    )
    assert sa_d3 is None
    assert pw3 in ("AFTERNOON", "EVENING")


def test_fast_path_zero_api_completion_and_modification_escape(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("ENABLE_CHAT_BRAIN_IN_TESTS", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyFastPathTest123456")
    llm_calls: list[str] = []

    def fake_plan(**kwargs):
        llm_calls.append(kwargs["prompt"])
        return (
            ChatBrainPlan(
                action="ADD_TASKS",
                reply_vi="Đã đổi sang Thứ 5.",
                tasks_to_add=[BrainTaskSpec(title="Đi bơi", duration_min=60, deadline_day="Thursday")],
            ),
            {"model_used": "gemini-3.5-flash", "parse_ms": 40.0},
        )

    monkeypatch.setattr("smartschedule.api.chat.handlers.plan_chat_turn_with_llm", fake_plan)
    prof = _base_profile()

    # Turn 1 clarification draft returned by LLM
    clar_res = _exec(
        ChatBrainPlan(
            action="ASK_CLARIFICATION",
            reply_vi="Bạn định đi bơi trong bao lâu?",
            clarification_draft=BrainTaskSpec(title="Đi bơi", deadline_day="Tuesday", preferred_window="EVENING"),
            missing_fields=["duration_min"],
            quick_chips=[BrainQuickChip(label="⏱ 1 tiếng", prompt="1 tiếng")],
        ),
        profile=prof,
    )
    pend = clar_res["pending_draft"]
    assert pend["partial_task"]["title"] == "Đi bơi"

    # Turn 2a: Pure duration -> fast-path completes with 0 LLM calls!
    fast_res = process_chat_turn(
        {
            "prompt": "1 tiếng",
            "pending_draft": pend,
            "commitments": prof.model_dump(mode="json"),
            "tasks": [],
            "auto_save": False,
        }
    )
    assert fast_res["status"] == "APPLIED"
    assert fast_res["chat_engine"]["mode"] == "fast_path"
    assert len(llm_calls) == 0

    # Turn 2b: User changes mind ("thôi đổi sang thứ 5 học 1 tiếng") -> escapes fast-path to LLM!
    mod_res = process_chat_turn(
        {
            "prompt": "thôi đổi sang thứ 5 học 1 tiếng",
            "pending_draft": pend,
            "commitments": prof.model_dump(mode="json"),
            "tasks": [],
            "auto_save": False,
        }
    )
    assert mod_res["status"] == "APPLIED"
    assert len(llm_calls) == 1


def test_report_disruption_next_monday_horizon_14_and_missing_time_clarifies():
    prof = _base_profile(horizon_days=7)
    # 1. Missing time -> asks clarification with pending_draft
    miss_res = _exec(
        ChatBrainPlan(
            action="REPORT_DISRUPTION",
            reply_vi="",
            disruption=BrainDisruptionSpec(title="Khám răng đột xuất", day_of_week="Tuesday"),
        ),
        profile=prof,
    )
    assert miss_res["status"] == "NEEDS_CLARIFICATION"
    assert miss_res["pending_draft"]["intent"] == "DISRUPTION_REPAIR"

    # 2. Next Monday -> preserves Next Monday & bumps horizon_days=14
    ok_res = _exec(
        ChatBrainPlan(
            action="REPORT_DISRUPTION",
            reply_vi="",
            disruption=BrainDisruptionSpec(
                title="Họp CLB đột xuất",
                day_of_week="Next Monday",
                start_time="14:00",
                end_time="15:30",
            ),
        ),
        profile=prof,
    )
    assert ok_res["status"] == "APPLIED"
    assert ok_res["updated_commitments"]["horizon_days"] == 14
    assert any(fe["day_of_week"] == "Next Monday" for fe in ok_res["updated_commitments"]["fixed_events"])


def test_link_dependency_adapt_and_atomic_compound_rollback_and_flat_schema():
    # Schema must remain flat (zero recursive self-reference to ChatBrainPlan)
    schema_txt = json.dumps(ChatBrainPlan.model_json_schema())
    assert '"additional_actions"' in schema_txt
    assert '"$ref": "#/$defs/ChatBrainPlan"' not in schema_txt

    prof = _base_profile()
    tasks = [
        Task(task_id="T1", title="Đọc tài liệu", duration_min=60, deadline_day="Wednesday").model_dump(mode="json"),
        Task(task_id="T2", title="Viết báo cáo", duration_min=60, deadline_day="Thursday").model_dump(mode="json"),
    ]

    # 1. LINK_DEPENDENCY (P10)
    link_res = _exec(
        ChatBrainPlan(
            action="LINK_DEPENDENCY",
            reply_vi="Đã nối thứ tự.",
            dependency_link=BrainDependencySpec(prerequisite_task_id="T1", dependent_task_id="T2"),
        ),
        profile=prof,
        tasks_raw=tasks,
    )
    assert link_res["status"] == "APPLIED"
    t2 = next(t for t in link_res["updated_tasks"] if t["task_id"] == "T2")
    assert "T1" in t2["depends_on"]

    # 2. Atomic compound rollback: DELETE T1 succeeded in working copy, then ADD_TASKS overlaps MEAL -> FULL ROLLBACK!
    rb_res = _exec(
        ChatBrainPlan(
            action="DELETE_ITEM",
            additional_actions=["ADD_TASKS"],
            reply_vi="Xóa Đọc tài liệu và thêm Làm lab 12:00-13:00.",
            delete_target=BrainDeleteSpec(target_type="TASK", target_id="T1"),
            tasks_to_add=[
                BrainTaskSpec(
                    title="Làm lab",
                    duration_min=60,
                    deadline_day="Monday",
                    start_time="12:00",
                    end_time="13:00",
                )
            ],
        ),
        profile=prof,
        tasks_raw=tasks,
        payload={"prompt": "Xóa Đọc tài liệu và thêm Làm lab từ 12:00 đến 13:00 hôm nay", "record_completion": False},
    )
    assert rb_res["status"] == "NEEDS_CLARIFICATION"
    assert rb_res.get("conflict") == "DEFINITION_OVERLAP"
    # T1 MUST STILL EXIST because compound transaction rolled back atomically!
    assert len(rb_res["updated_tasks"]) == 2
    assert any(t["task_id"] == "T1" for t in rb_res["updated_tasks"])

    # 3. Compound DELETE T1 + ADD T3 valid -> both applied cleanly in 1 solve!
    comp_res = _exec(
        ChatBrainPlan(
            action="DELETE_ITEM",
            additional_actions=["ADD_TASKS"],
            reply_vi="Đã xóa Đọc tài liệu và thêm Làm lab.",
            delete_target=BrainDeleteSpec(target_type="TASK", target_id="T1"),
            tasks_to_add=[BrainTaskSpec(title="Làm lab", duration_min=60, deadline_day="Friday")],
        ),
        profile=prof,
        tasks_raw=tasks,
        payload={"prompt": "Xóa Đọc tài liệu và thêm Làm lab 1 tiếng trước Thứ 6", "record_completion": False},
    )
    assert comp_res["status"] == "APPLIED"
    titles = {t["title"] for t in comp_res["updated_tasks"]}
    assert "Đọc tài liệu" not in titles
    assert "Làm lab" in titles
    assert "Viết báo cáo" in titles

    # 4. ADAPT_NEXT_WEEK
    adapt_res = _exec(
        ChatBrainPlan(action="ADAPT_NEXT_WEEK", reply_vi="Đã cập nhật nhịp tuần sau."),
        profile=prof,
        tasks_raw=tasks,
    )
    assert adapt_res["status"] in ("APPLIED", "INFO_ONLY")
    assert adapt_res["intent"] == "ADAPT_NEXT_WEEK"


# ---------------------------------------------------------------------------
# Deep Audit Regression Guards (Fixes A1-A13)
# ---------------------------------------------------------------------------


def test_audit_fixes_prompt_energy_scale_pinned_blocks_and_image_model_exclusion(monkeypatch: pytest.MonkeyPatch):
    # A1: Tuple annotation resolvable on context_router
    assert hasattr(context_router, "Tuple")

    # A2 & A3: Energy scale is 1-3 (not 0-100) and top-level pinned_raw blocks out Verified free windows
    prof = _base_profile()
    pinned = [
        {
            "block_id": "PIN_A3",
            "task_id": "T_PIN_A3",
            "title": "Họp cố định",
            "day": "Monday",
            "start_time": "14:00",
            "end_time": "16:00",
            "state": "PINNED",
        }
    ]
    ctx_txt = chat_brain.build_chat_brain_user_context(
        prompt="Chiều nay rảnh lúc nào?",
        profile=prof,
        tasks_raw=[],
        current_schedule={"blocks": [pinned[0]]},
        pinned_raw=pinned,
    )
    assert "Energy bands (1=Low, 2=Medium, 3=Peak):" in ctx_txt
    assert "(0-100)" not in ctx_txt
    assert '"pinned": true' in ctx_txt
    assert "14:00-16:00" not in ctx_txt.split("Verified free windows")[1].split("Day mapping")[0]

    # A13: Exclude image / live / vision / gemma variants from models.list()
    class FakeModelsA13:
        def list(self):
            return [
                SimpleNamespace(name="models/gemini-2.5-flash-image", supported_actions=["generateContent"]),
                SimpleNamespace(name="models/gemini-2.5-flash-live", supported_actions=["generateContent"]),
                SimpleNamespace(name="models/gemini-2.5-flash", supported_actions=["generateContent"]),
            ]

    monkeypatch.setattr(
        chat_brain,
        "genai",
        SimpleNamespace(Client=lambda **kwargs: SimpleNamespace(models=FakeModelsA13())),
    )
    found = discover_available_models("AIzaSyAuditA13Key", force_refresh=True)
    assert found == ["gemini-2.5-flash"]


def test_audit_fixes_verified_model_saved_unverified_not_saved_and_in_flight_cleared(
    monkeypatch: pytest.MonkeyPatch, tmp_path
):
    # A4: Verified model persisted in .env; unverified key_valid=None does not overwrite .env
    env_file = tmp_path / ".env"
    save_gemini_api_key_to_env("AIzaSyOriginalKey1", env_path=env_file)
    monkeypatch.setattr(chat_brain, "_ENV_TARGET_PATH", env_file)
    client = TestClient(app)

    monkeypatch.setattr(
        "smartschedule.api.app.verify_gemini_api_key",
        lambda k: {"key_valid": None, "error_code": "API_ERROR", "error_vi": "Mất mạng"},
    )
    r_net = client.post("/api/chat/config", json={"gemini_api_key": "AIzaSyUnverifiedKey2"})
    assert r_net.json()["saved"] is False
    assert "AIzaSyOriginalKey1" in env_file.read_text(encoding="utf-8")

    monkeypatch.setattr(
        "smartschedule.api.app.verify_gemini_api_key",
        lambda k: {"key_valid": True, "model": "gemini-2.5-flash", "error_code": None, "error_vi": None},
    )
    r_ok = client.post("/api/chat/config", json={"gemini_api_key": "AIzaSyGoodKey3"})
    assert r_ok.json()["saved"] is True
    env_text = env_file.read_text(encoding="utf-8")
    assert "GEMINI_API_KEY=AIzaSyGoodKey3" in env_text
    assert "GEMINI_MODEL=gemini-2.5-flash" in env_text

    # A12: Transient non-429 failure clears in_flight lock so retry is not blocked
    monkeypatch.setattr(chat_brain, "_load_local_env", lambda: None)
    monkeypatch.setenv("ENABLE_CHAT_BRAIN_IN_TESTS", "1")
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("LLM_PROVIDER_ORDER", "gemini")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "")
    monkeypatch.setenv("LLM_FALLBACK_API_KEY", "")
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyRetryClearKey")
    call_n = {"n": 0}

    class FakeModelsA12:
        def generate_content(self, *, model, contents, config):
            call_n["n"] += 1
            if call_n["n"] == 1:
                raise RuntimeError("Transient network timeout")
            return SimpleNamespace(
                parsed=ChatBrainPlan(action="QUERY_OR_CHAT", reply_vi="Xin chào!")
            )

    monkeypatch.setattr(
        chat_brain,
        "genai",
        SimpleNamespace(Client=lambda **kwargs: SimpleNamespace(models=FakeModelsA12())),
    )
    err1: Dict[str, Any] = {}
    assert chat_brain.plan_chat_turn_with_llm(
        prompt="Hôm nay có lịch gì?",
        profile=_base_profile(),
        tasks_raw=[],
        error_out=err1,
    ) is None
    err2: Dict[str, Any] = {}
    res2 = chat_brain.plan_chat_turn_with_llm(
        prompt="Hôm nay có lịch gì?",
        profile=_base_profile(),
        tasks_raw=[],
        error_out=err2,
    )
    assert res2 is not None
    assert call_n["n"] == 2


def test_audit_fixes_atomic_complete_rollback_resize_def2_and_compound_fixed_event(monkeypatch: pytest.MonkeyPatch):
    prof = _base_profile()
    tasks = [
        Task(task_id="T_COMP", title="Ôn chương 1", duration_min=60, deadline_day="Wednesday").model_dump(mode="json"),
        Task(
            task_id="T_FIXED",
            title="Đi bơi",
            duration_min=60,
            deadline_day="Monday",
            deadline_time="12:00",
            start_after="2026-11-02T11:00:00+07:00",
            buffer_mode="NONE",
            is_splittable=False,
        ).model_dump(mode="json"),
    ]

    # A5: Compound COMPLETE_TASK + overlapping ADD_TASKS rolls back WITHOUT writing SQLite completion log!
    log_calls: List[Dict[str, Any]] = []
    monkeypatch.setattr(
        "smartschedule.api.chat.brain_executor.append_completion_log",
        lambda **kwargs: log_calls.append(kwargs) or kwargs,
    )
    rb_comp = _exec(
        ChatBrainPlan(
            action="COMPLETE_TASK",
            additional_actions=["ADD_TASKS"],
            reply_vi="Xong chương 1 và thêm việc mới.",
            complete_target=BrainCompleteSpec(target_task_id="T_COMP"),
            tasks_to_add=[
                BrainTaskSpec(title="Đọc sách", duration_min=60, deadline_day="Monday", start_time="12:00", end_time="13:00")
            ],
        ),
        profile=prof,
        tasks_raw=tasks,
        payload={"prompt": "Xong ôn chương 1 rồi thêm đọc sách 12:00-13:00", "record_completion": True},
    )
    assert rb_comp["status"] == "NEEDS_CLARIFICATION"
    assert rb_comp.get("conflict") == "DEFINITION_OVERLAP"
    assert len(log_calls) == 0  # Zero leaked completion logs!
    assert any(t["task_id"] == "T_COMP" for t in rb_comp["updated_tasks"])

    # A6: Auto-extending fixed-slot task 11:00-12:00 -> 90p (11:00-12:30) collides with MEAL 12:00-12:45 -> DEF-2 blocks!
    ext_res = _exec(
        ChatBrainPlan(
            action="UPDATE_TASK",
            reply_vi="Đã đổi thành 90 phút.",
            task_update=BrainTaskUpdateSpec(target_task_id="T_FIXED", new_duration_min=90),
        ),
        profile=prof,
        tasks_raw=tasks,
        payload={"prompt": "Đổi Đi bơi thành 90 phút", "record_completion": False},
    )
    assert ext_res["status"] == "NEEDS_CLARIFICATION"
    assert ext_res.get("conflict") == "DEFINITION_OVERLAP"
    assert "Ăn trưa" in ext_res["reply_vi"]

    # A7: Compound DELETE_ITEM (CLASS_DSA 09:00-11:00) + ADD_FIXED_EVENT (09:00-11:00) works atomically!
    swap_res = _exec(
        ChatBrainPlan(
            action="DELETE_ITEM",
            additional_actions=["ADD_FIXED_EVENT"],
            reply_vi="Đã đổi lớp DSA sang lớp AI.",
            delete_target=BrainDeleteSpec(target_type="FIXED_EVENT", target_id="CLASS_DSA"),
            fixed_event_to_add=BrainFixedEventSpec(
                title="Lý thuyết AI",
                day_of_week=["Monday"],
                start_time="09:00",
                end_time="11:00",
                category="ACADEMIC_CLASS",
            ),
        ),
        profile=prof,
        tasks_raw=tasks,
    )
    assert swap_res["status"] == "APPLIED"
    ev_titles = {ev["title"] for ev in swap_res["updated_commitments"]["fixed_events"]}
    assert "Lý thuyết DSA" not in ev_titles
    assert "Lý thuyết AI" in ev_titles

    # A9: Overnight fixed event (23:00-02:00) blocked by DEF-2 against SLEEP
    night_res = _exec(
        ChatBrainPlan(
            action="ADD_FIXED_EVENT",
            reply_vi="Thêm ca đêm.",
            fixed_event_to_add=BrainFixedEventSpec(
                title="Ca đêm",
                day_of_week=["Tuesday"],
                start_time="23:00",
                end_time="02:00",
                category="WORK",
            ),
        ),
        profile=prof,
    )
    assert night_res["status"] == "NEEDS_CLARIFICATION"
    assert night_res.get("conflict") == "DEFINITION_OVERLAP"
    assert "giờ ngủ" in night_res["reply_vi"].lower()


def test_audit_fixes_offline_def2_fast_path_start_time_and_tieng_ruoi_and_def3_vhour():
    prof = _base_profile()

    # A8a: Offline fixed-window ADD_TASK overlapping MEAL blocked by DEF-2
    off_task = process_chat_turn(
        {
            "prompt": "Đọc sách hôm nay từ 12:00 đến 13:00",
            "commitments": prof.model_dump(mode="json"),
            "tasks": [],
            "auto_save": False,
        }
    )
    assert off_task["status"] == "NEEDS_CLARIFICATION"
    assert off_task.get("conflict") == "DEFINITION_OVERLAP"
    assert "Ăn trưa" in off_task["reply_vi"]

    # A8b: Offline ADD_RECURRING overlapping MEAL blocked by DEF-2
    off_rec = process_chat_turn(
        {
            "prompt": "Học thêm hằng tuần thứ 3 từ 12:00 đến 13:00",
            "mode_hint": "ADD_RECURRING",
            "commitments": prof.model_dump(mode="json"),
            "tasks": [],
            "auto_save": False,
        }
    )
    assert off_rec["status"] == "NEEDS_CLARIFICATION"
    assert off_rec.get("conflict") == "DEFINITION_OVERLAP"

    # A10: Fast-path "1 tiếng rưỡi" parses 90m AND preserves partial_task start_time ("19:00" -> "19:00-20:30")
    fp_res = process_chat_turn(
        {
            "prompt": "⏱ 1 tiếng rưỡi",
            "pending_draft": {
                "intent": "LLM_FOLLOWUP",
                "partial_task": {
                    "title": "Đi bơi",
                    "deadline_day": "Monday",
                    "start_time": "19:00",
                    "category": "HABIT",
                },
            },
            "commitments": prof.model_dump(mode="json"),
            "tasks": [],
            "auto_save": False,
        }
    )
    assert fp_res["status"] == "APPLIED"
    assert fp_res["chat_engine"]["mode"] == "fast_path"
    swim = fp_res["updated_tasks"][0]
    assert swim["duration_min"] == 90
    assert swim["start_after"] == "2026-11-02T19:00:00+07:00"
    assert swim["deadline_time"] == "20:30"

    # A11: DEF-3 catches hallucinated Vietnamese "lúc 12h đến 13h" without ":00"
    def3_res = _exec(
        ChatBrainPlan(
            action="ADD_TASKS",
            reply_vi="Đã xếp Ôn Lý lúc 12h đến 13h hôm nay.",
            tasks_to_add=[BrainTaskSpec(title="Ôn Lý", duration_min=60, deadline_day="Monday")],
        ),
        profile=prof,
        payload={"prompt": "Ôn Lý 1 tiếng trong hôm nay", "record_completion": False},
    )
    assert def3_res["status"] == "APPLIED"
    assert "12h đến 13h" not in def3_res["reply_vi"]


def test_audit_504_deadline_exceeded_auto_rotates_to_flash_lite(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(chat_brain, "_load_local_env", lambda: None)
    monkeypatch.setenv("ENABLE_CHAT_BRAIN_IN_TESTS", "1")
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("LLM_PROVIDER_ORDER", "gemini")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "")
    monkeypatch.setenv("LLM_FALLBACK_API_KEY", "")
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSy504FailoverKey123")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.5-flash")
    monkeypatch.setenv("TEST_LIVE_MODEL_DISCOVERY", "1")

    called_models: List[str] = []

    class FakeModels504:
        def list(self):
            return [
                SimpleNamespace(name="models/gemini-3.5-flash", supported_actions=["generateContent"]),
                SimpleNamespace(name="models/gemini-3.8-flash", supported_actions=["generateContent"]),
                SimpleNamespace(name="models/gemini-3.5-flash-lite", supported_actions=["generateContent"]),
            ]

        def generate_content(self, *, model, contents, config):
            called_models.append(model)
            if "lite" not in model:
                raise RuntimeError("504 DEADLINE_EXCEEDED: Deadline expired before operation could complete.")
            return SimpleNamespace(
                parsed=ChatBrainPlan(
                    action="QUERY_OR_CHAT",
                    reply_vi="Chào bạn, mình đang chạy mượt bằng flash-lite!",
                )
            )

    monkeypatch.setattr(
        chat_brain,
        "genai",
        SimpleNamespace(Client=lambda **kwargs: SimpleNamespace(models=FakeModels504())),
    )

    # 1. Turn 1 hits 504 on 3.5-flash -> strictly 1 call (API-1), classified MODEL_BUSY (not API_ERROR),
    # cools non-lite tier, and announces next_model="gemini-3.5-flash-lite"
    t1 = process_chat_turn(
        {
            "prompt": "Hôm nay có lịch gì?",
            "commitments": _base_profile().model_dump(mode="json"),
            "tasks": [],
            "auto_save": False,
        }
    )
    assert called_models == ["gemini-3.5-flash"]
    assert t1["chat_engine"]["error_code"] == "MODEL_BUSY"
    assert t1["chat_engine"]["next_model"] == "gemini-3.5-flash-lite"

    # 2. Turn 2 jumps straight to gemini-3.5-flash-lite (skips 3.8-flash) and succeeds!
    t2 = process_chat_turn(
        {
            "prompt": "Cảm ơn bạn",
            "commitments": _base_profile().model_dump(mode="json"),
            "tasks": [],
            "auto_save": False,
        }
    )
    assert called_models == ["gemini-3.5-flash", "gemini-3.5-flash-lite"]
    assert t2["chat_engine"]["mode"] == "gemini"
    assert t2["chat_engine"]["model"] == "gemini-3.5-flash-lite"

    # 3. verify_gemini_api_key auto-probes -lite when 3.5-flash hits 504/429, reports it as a temporary
    # fallback, and does NOT promote/persist it (otherwise the app stays on -lite forever, see FL-3)
    v_res = chat_brain.verify_gemini_api_key("AIzaSy504FailoverKey123")
    assert v_res["key_valid"] is True
    assert v_res["model"] == "gemini-3.5-flash-lite"
    assert v_res["fallback"] is True
    assert v_res["error_code"] is None
    assert v_res["available_models"][0] == "gemini-3.5-flash"


def test_audit_a17_a18_a19_read_timeout_ranking_and_unavailable_skip(monkeypatch: pytest.MonkeyPatch):
    # A17: Client ReadTimeout -> MODEL_BUSY, while Connection timed out stays API_ERROR
    class ReadTimeout(Exception):
        pass

    c_rt, _ = chat_brain._classify_gemini_error(ReadTimeout("The read operation timed out"))
    c_conn, _ = chat_brain._classify_gemini_error(TimeoutError("Connection timed out"))
    assert c_rt == "MODEL_BUSY"
    assert c_conn == "API_ERROR"

    # A18: 3.5-flash-lite ranks strictly ahead of 3.1-flash-lite, and omni models are excluded
    ranked = chat_brain._rank_discovered_models(
        [
            "gemini-3.1-flash-lite",
            "gemini-3.5-flash-lite",
            "gemini-3.6-flash",
            "gemini-3.8-flash",
            "gemini-3.5-flash",
        ],
        env_model="gemini-3.5-flash",
    )
    assert ranked[0] == "gemini-3.5-flash"
    assert ranked.index("gemini-3.5-flash-lite") < ranked.index("gemini-3.1-flash-lite")
    assert "omni" in chat_brain._EXCLUDED_DISCOVERY_TOKENS

    # A19: get_next_uncooled_model skips unavailable (404) models & promote_model keeps verified model #1
    guard = GeminiRateGuard()
    fp = "gemini:a19test"
    guard.set_cached_models(fp, ["gemini-3.5-flash", "gemini-2.5-flash", "gemini-3.5-flash-lite"])
    guard.record_rate_or_server_failure(
        fp,
        "gemini-3.5-flash",
        "MODEL_BUSY",
        "busy",
        unavailable={"gemini-2.5-flash"},
    )
    nxt = guard.get_next_uncooled_model(fp, "gemini-3.5-flash", unavailable={"gemini-2.5-flash"})
    assert nxt == "gemini-3.5-flash-lite"
    guard.promote_model(fp, "gemini-3.5-flash-lite")
    assert guard.get_cached_models(fp)[0] == "gemini-3.5-flash-lite"


def test_audit_a20_a21_a22_parser_no_thinking_config_cooled_skip_and_update_due_reset(
    monkeypatch: pytest.MonkeyPatch,
):
    # A20 & A21: GeminiNLParser skips cooled-down model and NEVER passes ThinkingConfig(thinking_budget=0)
    from smartschedule.nlp import parser_controller

    guard = get_rate_guard()
    key = "AIzaSyParserA20TestKey999"
    fp = f"gemini:{key_fingerprint('gemini', key).split(':', 1)[1]}"
    guard.set_cached_models(fp, ["gemini-3.5-flash", "gemini-3.5-flash-lite"])
    guard.record_rate_or_server_failure(fp, "gemini-3.5-flash", "MODEL_BUSY", "busy")

    seen_models: List[str] = []
    seen_configs: List[Any] = []

    class FakeParserModels:
        def generate_content(self, *, model, contents, config):
            seen_models.append(model)
            seen_configs.append(config)
            return SimpleNamespace(
                parsed=parser_controller.GeminiNLSchema(
                    is_schedulable_task=True,
                    title="Ôn mạng máy tính",
                    duration_min=60,
                    deadline_day="Friday",
                )
            )

    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.5-flash")
    monkeypatch.setattr(
        parser_controller,
        "_get_gemini_client",
        lambda _k: SimpleNamespace(models=FakeParserModels()),
    )
    parser = parser_controller.GeminiNLParser(api_key=key)
    assert parser.models[0] == "gemini-3.5-flash-lite"
    parsed_out = parser.parse("Ôn mạng máy tính 1 tiếng trước thứ 6", now_day="Monday", existing_count=0)
    assert parsed_out["draft"]["title"] == "Ôn mạng máy tính"
    assert seen_models == ["gemini-3.5-flash-lite"]
    assert getattr(seen_configs[0], "thinking_config", None) is None

    # A21: context_router also skips cooled-down 3.5-flash and routes straight to 3.5-flash-lite
    ctx_models: List[str] = []

    class FakeCtxModels:
        def generate_content(self, *, model, contents, config):
            ctx_models.append(model)
            return SimpleNamespace(
                parsed=context_router.ChatContextExtractionSchema(
                    intent="ADD_TASK",
                    is_single_task=True,
                    concise_title="Ôn mạng máy tính",
                )
            )

    monkeypatch.setenv("ENABLE_ONLINE_CONTEXT_MODEL_IN_TESTS", "1")
    monkeypatch.setattr(
        context_router,
        "_get_context_client",
        lambda _k: SimpleNamespace(models=FakeCtxModels()),
    )
    # Clear 1s pacing timestamp so second call in same second proceeds cleanly
    guard._buckets[fp].call_timestamps.clear()
    ctx_out = context_router.parse_context_with_online_model(
        "Ôn mạng máy tính 1 tiếng trước thứ 6",
        now_day="Monday",
        api_key_override=key,
        allow_online_llm=True,
    )
    assert ctx_out is not None
    assert ctx_models == ["gemini-3.5-flash-lite"]

    # A22: UPDATE_TASK with clear_time_lock=True OR avoid_windows clears stale ISO `due`
    prof = _base_profile()
    tasks = [
        {
            "task_id": "T_LOCKED",
            "title": "Học tiếng Anh",
            "duration_min": 60,
            "deadline_day": "Tuesday",
            "deadline_time": "17:00",
            "due": "2026-11-03T17:00:00+07:00",
            "start_after": "2026-11-03T16:00:00+07:00",
            "buffer_mode": "NONE",
            "priority": 3,
            "category": "ASSIGNMENT",
            "cognitive_load": 2,
            "is_splittable": False,
        }
    ]
    unlock_res = _exec(
        ChatBrainPlan(
            action="UPDATE_TASK",
            reply_vi="Đã bỏ khóa giờ cố định.",
            task_update=BrainTaskUpdateSpec(
                target_task_id="T_LOCKED",
                clear_time_lock=True,
            ),
        ),
        profile=prof,
        tasks_raw=tasks,
    )
    assert unlock_res["status"] == "APPLIED"
    t_after = unlock_res["updated_tasks"][0]
    assert t_after["start_after"] is None
    assert t_after["deadline_time"] == "23:59"
    assert t_after["due"] is None

    # Avoid EVENING on a single-day task with stale 23:59 `due` clears `due` so tightened 18:00 deadline takes effect
    tasks_due = [
        {
            "task_id": "T_DUE",
            "title": "Làm lab Mạng",
            "duration_min": 60,
            "deadline_day": "Tuesday",
            "deadline_time": "23:59",
            "due": "2026-11-03T23:59:00+07:00",
            "start_after": "2026-11-03T07:00:00+07:00",
            "priority": 3,
            "category": "LAB",
            "cognitive_load": 2,
            "is_splittable": True,
        }
    ]
    avoid_res = _exec(
        ChatBrainPlan(
            action="UPDATE_TASK",
            reply_vi="Đã tránh buổi tối.",
            task_update=BrainTaskUpdateSpec(
                target_task_id="T_DUE",
                new_avoid_windows=["EVENING"],
            ),
        ),
        profile=prof,
        tasks_raw=tasks_due,
    )
    assert avoid_res["status"] == "APPLIED"
    t_avoid = avoid_res["updated_tasks"][0]
    assert t_avoid["deadline_time"] == "18:00"
    assert t_avoid["due"] is None


def test_merged_task_suggester_respects_rate_guard_and_pinned_blocks(monkeypatch: pytest.MonkeyPatch):
    from smartschedule.nlp import task_suggester

    monkeypatch.setenv("ENABLE_CHAT_BRAIN_IN_TESTS", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSySuggesterGuardTest999")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.5-flash")
    monkeypatch.setenv("TEST_LIVE_MODEL_DISCOVERY", "1")

    seen_models: List[str] = []

    class FakeSuggesterModels:
        def list(self):
            return [
                SimpleNamespace(name="models/gemini-3.5-flash", supported_actions=["generateContent"]),
                SimpleNamespace(name="models/gemini-3.6-flash", supported_actions=["generateContent"]),
                SimpleNamespace(name="models/gemini-3.5-flash-lite", supported_actions=["generateContent"]),
            ]

        def generate_content(self, *, model, contents, config):
            seen_models.append(model)
            if "lite" not in model:
                raise RuntimeError("504 DEADLINE_EXCEEDED: Deadline expired")
            return SimpleNamespace(
                text=json.dumps(
                    {
                        "options": [
                            {
                                "id": "opt_1",
                                "label": "Gọn",
                                "title": "Ôn xác suất",
                                "duration_min": 60,
                                "deadline_date": "2026-11-03",
                                "deadline_time": "21:00",
                                "priority": 4,
                                "category": "EXAM",
                                "cognitive_load": 3,
                                "is_splittable": False,
                                "preferred_window": "MORNING",
                                "reason_vi": "Phù hợp giờ trống buổi sáng.",
                            }
                        ]
                    }
                )
            )

    monkeypatch.setattr(
        chat_brain,
        "genai",
        SimpleNamespace(Client=lambda **kwargs: SimpleNamespace(models=FakeSuggesterModels())),
    )

    prof = _base_profile()
    # Turn 1: 3.5-flash hits 504 -> strictly 1 API call (no 3-model cascade), falls back immediately to heuristic
    r1 = task_suggester.suggest_task_options(
        {
            "title": "Ôn xác suất",
            "commitments": prof.model_dump(mode="json"),
            "pinned_blocks": [{"start_slot": 36, "end_slot": 44}],  # Tuesday 09:00-11:00 pinned
            "gemini_api_key": "AIzaSySuggesterGuardTest999",
        }
    )
    assert r1["source"] == "heuristic"
    assert seen_models == ["gemini-3.5-flash"]

    # Turn 2: wait pacing -> rotates straight to gemini-3.5-flash-lite (skips 3.6-flash) & succeeds
    guard = get_rate_guard()
    fp = f"gemini:{key_fingerprint('gemini', 'AIzaSySuggesterGuardTest999').split(':', 1)[1]}"
    guard._buckets[fp].call_timestamps.clear()
    r2 = task_suggester.suggest_task_options(
        {
            "title": "Ôn xác suất",
            "commitments": prof.model_dump(mode="json"),
            "gemini_api_key": "AIzaSySuggesterGuardTest999",
        }
    )
    assert r2["source"] == "gemini"
    assert r2["model"] == "gemini-3.5-flash-lite"
    assert seen_models == ["gemini-3.5-flash", "gemini-3.5-flash-lite"]




