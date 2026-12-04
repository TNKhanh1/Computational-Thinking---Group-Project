"""
Verification Tests for LLM-First Chat Brain (`smartschedule.nlp.chat_brain`),
Deterministic Action Executor (`smartschedule.api.chat.brain_executor`),
and Offline Smalltalk Fallback (`smartschedule.api.chat.handlers`).
"""

from __future__ import annotations

import functools
import time
from pathlib import Path

from fastapi.testclient import TestClient

from smartschedule.api.app import app
from smartschedule.api.chat.brain_executor import execute_brain_plan
from smartschedule.api.chat.handlers import (
    _build_past_time_clarification,
    _finalize_solve_and_package,
    process_chat_turn,
)
from smartschedule.core.models import CommitmentsProfile, FixedEvent, SleepSchedule
from smartschedule.nlp.chat_brain import (
    BrainCompleteSpec,
    BrainDeleteSpec,
    BrainFixedEventSpec,
    BrainProfileSpec,
    BrainQuickChip,
    BrainTaskSpec,
    BrainTaskUpdateSpec,
    ChatBrainPlan,
    _build_genai_client,
    _classify_gemini_error,
    _get_model_candidates,
    _parse_brain_plan_response,
    build_chat_brain_prompt,
    get_chat_brain_status,
    save_gemini_api_key_to_env,
)


def _sunday_profile() -> CommitmentsProfile:
    return CommitmentsProfile(
        student_id="CHAT_BRAIN_TEST",
        planning_week_start="2026-11-23T00:00:00+07:00",
        now="2026-11-29T11:30:00+07:00",
        sleep_schedule=SleepSchedule(daily_start_time="23:30", daily_end_time="06:30"),
        horizon_days=7,
    )


def _exec(
    plan: ChatBrainPlan,
    *,
    profile: CommitmentsProfile | None = None,
    tasks_raw: list | None = None,
    last_task_id: str | None = None,
):
    prof = profile or _sunday_profile()
    tasks = list(tasks_raw or [])
    t0 = time.perf_counter()
    finalize = functools.partial(
        _finalize_solve_and_package,
        algorithm="SCORED_GREEDY",
        workspace_id="test_chat_brain_ws",
        auto_save=False,
        t0=t0,
    )
    return execute_brain_plan(
        plan=plan,
        meta={"model_used": "gemini-2.5-flash", "parse_ms": 120.0},
        profile=prof,
        tasks_raw=tasks,
        pinned_raw=[],
        completed_blocks={},
        algorithm="SCORED_GREEDY",
        workspace_id="test_chat_brain_ws",
        auto_save=False,
        now_day="Sunday",
        t0=t0,
        last_task_id=last_task_id,
        finalize_fn=finalize,
        past_time_checker=_build_past_time_clarification,
        disruption_handler=None,
        payload={"record_completion": False},
    )


def test_build_chat_brain_prompt_includes_clock_lookup_history_and_state():
    prof = _sunday_profile()
    prompt_txt = build_chat_brain_prompt(
        prompt="Chuyển nó sang tối mai nhé",
        profile=prof,
        tasks_raw=[
            {
                "task_id": "T1",
                "title": "Ôn Giải tích",
                "duration_min": 60,
                "deadline_day": "Sunday",
                "deadline_time": "23:59",
                "priority": 4,
            }
        ],
        current_schedule={"blocks": [{"task_id": "T1", "title": "Ôn Giải tích", "day": "Sunday", "start_time": "14:00", "end_time": "15:00"}]},
        chat_history=[{"role": "user", "text": "Thêm Ôn Giải tích hôm nay 1 tiếng"}],
    )
    assert "2026-11-29 11:30" in prompt_txt
    assert "Next Monday" in prompt_txt
    assert "T1" in prompt_txt and "Ôn Giải tích" in prompt_txt
    assert "Thêm Ôn Giải tích hôm nay 1 tiếng" in prompt_txt


def test_brain_executor_add_tasks_past_guard_and_next_week_horizon():
    # Past slot (08:00-09:00 on Sunday 11:30) must be blocked even if LLM accidentally emits ADD_TASKS
    past_plan = ChatBrainPlan(
        action="ADD_TASKS",
        reply_vi="Đặt tập gym sáng nay nhé.",
        tasks_to_add=[
            BrainTaskSpec(
                title="Tập gym",
                duration_min=60,
                deadline_day="Sunday",
                start_time="08:00",
                end_time="09:00",
            )
        ],
    )
    res_past = _exec(past_plan)
    assert res_past is not None
    assert res_past["status"] == "NEEDS_CLARIFICATION"
    assert res_past.get("conflict") == "TIME_IN_PAST"
    assert res_past["updated_tasks"] == []

    # Future multi-task next week automatically expands horizon_days to 14
    future_plan = ChatBrainPlan(
        action="ADD_TASKS",
        reply_vi="Mình đã thêm 2 việc vào tuần sau cho bạn.",
        tasks_to_add=[
            BrainTaskSpec(title="Tập gym", duration_min=60, deadline_day="Next Monday", start_time="18:00", end_time="19:00"),
            BrainTaskSpec(title="Làm Lab CT", duration_min=90, deadline_day="Next Tuesday", deadline_time="23:59"),
        ],
    )
    res_ok = _exec(future_plan)
    assert res_ok is not None
    assert res_ok["status"] == "APPLIED"
    assert res_ok["updated_commitments"]["horizon_days"] == 14
    assert len(res_ok["updated_tasks"]) == 2
    assert res_ok.get("edge_case") is None


def test_brain_executor_fixed_event_update_delete_complete_profile_and_chat():
    # 1. Fixed recurring event
    ev_plan = ChatBrainPlan(
        action="ADD_FIXED_EVENT",
        reply_vi="Đã thêm lịch học tiếng Anh tối T2 & T4.",
        fixed_event_to_add=BrainFixedEventSpec(
            title="Học tiếng Anh",
            day_of_week=["Monday", "Wednesday"],
            start_time="19:00",
            end_time="20:30",
            category="ACADEMIC_CLASS",
        ),
    )
    res_ev = _exec(ev_plan)
    assert res_ev["status"] == "APPLIED"
    assert len(res_ev["updated_commitments"]["fixed_events"]) == 1

    # 2. Update existing task + past-time guard on UPDATE_TASK
    existing = [
        {
            "task_id": "T_EX1",
            "title": "Đọc tài liệu AI",
            "duration_min": 60,
            "deadline_day": "Sunday",
            "deadline_time": "22:00",
            "priority": 3,
        }
    ]
    res_upd_past = _exec(
        ChatBrainPlan(
            action="UPDATE_TASK",
            reply_vi="Dời về sáng nay",
            task_update=BrainTaskUpdateSpec(target_task_id="T_EX1", new_deadline_day="Sunday", new_deadline_time="09:00"),
        ),
        tasks_raw=existing,
    )
    assert res_upd_past["status"] == "NEEDS_CLARIFICATION"
    assert res_upd_past.get("conflict") == "TIME_IN_PAST"

    res_upd_ok = _exec(
        ChatBrainPlan(
            action="UPDATE_TASK",
            reply_vi="Đã dời Đọc tài liệu AI sang tối Thứ 2 tuần sau.",
            task_update=BrainTaskUpdateSpec(target_task_id="T_EX1", new_deadline_day="Next Monday", new_deadline_time="21:00"),
        ),
        tasks_raw=existing,
    )
    assert res_upd_ok["status"] == "APPLIED"
    assert res_upd_ok["updated_tasks"][0]["deadline_day"] == "Next Monday"

    # 3. Complete + Delete task
    res_comp = _exec(
        ChatBrainPlan(
            action="COMPLETE_TASK",
            reply_vi="Tuyệt vời! Đã đánh dấu hoàn thành Đọc tài liệu AI.",
            complete_target=BrainCompleteSpec(target_task_id="T_EX1", actual_min=50),
        ),
        tasks_raw=existing,
    )
    assert res_comp["status"] == "APPLIED"
    assert res_comp["updated_tasks"] == []

    res_del = _exec(
        ChatBrainPlan(
            action="DELETE_ITEM",
            reply_vi="Đã xóa Đọc tài liệu AI.",
            delete_target=BrainDeleteSpec(target_type="TASK", target_id="T_EX1"),
        ),
        tasks_raw=existing,
    )
    assert res_del["status"] == "APPLIED"
    assert res_del["updated_tasks"] == []

    # 4. Sleep safety guard (< 6h rejected) vs valid profile update
    res_bad_sleep = _exec(
        ChatBrainPlan(
            action="UPDATE_PROFILE",
            reply_vi="Cập nhật giờ ngủ",
            profile_update=BrainProfileSpec(sleep_start="01:00", sleep_end="05:00"),
        )
    )
    assert res_bad_sleep["status"] == "NEEDS_CLARIFICATION"

    res_good_prof = _exec(
        ChatBrainPlan(
            action="UPDATE_PROFILE",
            reply_vi="Đã cập nhật giờ ngủ và nhịp sinh học buổi sáng.",
            profile_update=BrainProfileSpec(sleep_start="23:00", sleep_end="06:00", focus_preference="MORNING"),
        )
    )
    assert res_good_prof["status"] == "APPLIED"
    assert res_good_prof["updated_commitments"]["focus_preference"] == "MORNING"

    # 5. Query / casual chat
    res_chat = _exec(
        ChatBrainPlan(
            action="QUERY_OR_CHAT",
            reply_vi="Chào bạn! Hôm nay lịch của bạn đang trống.",
            quick_chips=[BrainQuickChip(label="🏋️ Tập gym tối nay", prompt="Tập gym tối nay 19h-20h")],
        )
    )
    assert res_chat["status"] == "ANSWERED"
    assert res_chat["updated_tasks"] == []


def test_offline_smalltalk_does_not_create_fake_tasks():
    comm = _sunday_profile().model_dump(mode="json")
    for greeting in ("Chào bạn", "Hi", "Cảm ơn bạn nhiều", "Bạn làm được gì?"):
        res = process_chat_turn(
            {
                "prompt": greeting,
                "commitments": comm,
                "tasks": [],
                "auto_save": False,
            }
        )
        assert res["status"] == "ANSWERED", greeting
        assert res["updated_tasks"] == [], greeting
        assert len(res.get("quick_chips") or []) >= 2


def test_chat_status_endpoint_and_isolated_env_save(tmp_path: Path, monkeypatch):
    monkeypatch.setattr("smartschedule.nlp.chat_brain._load_local_env", lambda: None)
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "")
    monkeypatch.setenv("LLM_FALLBACK_API_KEY", "")
    client = TestClient(app)
    r = client.get("/api/chat/status")
    assert r.status_code == 200
    body = r.json()
    assert "llm_active" in body and "provider" in body and "sdk_available" in body

    fake_env = tmp_path / ".env"
    save_gemini_api_key_to_env("test-key-value-only-in-tmp", env_path=fake_env)
    assert "GEMINI_API_KEY=test-key-value-only-in-tmp" in fake_env.read_text(encoding="utf-8")
    status_now = get_chat_brain_status()
    assert status_now["has_env_key"] is True
    # Clean env var back up
    save_gemini_api_key_to_env("", env_path=fake_env)
    assert get_chat_brain_status()["has_env_key"] is False


def test_gemini_error_classification_and_chat_engine_propagation(monkeypatch):
    code_bad, msg_bad = _classify_gemini_error(RuntimeError("400 INVALID_ARGUMENT: API_KEY_INVALID"))
    assert code_bad == "INVALID_API_KEY"
    assert "không hợp lệ" in msg_bad

    code_quota, msg_quota = _classify_gemini_error(RuntimeError("429 RESOURCE_EXHAUSTED: quota exceeded"))
    assert code_quota == "QUOTA_EXCEEDED"
    assert "quá tải" in msg_quota.lower()

    code_net, msg_net = _classify_gemini_error(TimeoutError("Connection timed out"))
    assert code_net == "API_ERROR"
    assert "quá tải" in msg_net.lower()

    def _fake_failing_llm(**kwargs):
        err_out = kwargs.get("error_out")
        if err_out is not None:
            err_out["code"] = "INVALID_API_KEY"
            err_out["message_vi"] = msg_bad
        return None

    monkeypatch.setattr("smartschedule.api.chat.handlers.plan_chat_turn_with_llm", _fake_failing_llm)
    res = process_chat_turn(
        {
            "prompt": "Chào bạn",
            "commitments": _sunday_profile().model_dump(mode="json"),
            "tasks": [],
            "auto_save": False,
        }
    )
    assert res["chat_engine"]["mode"] == "offline"
    assert res["chat_engine"]["error_code"] == "INVALID_API_KEY"
    assert "không hợp lệ" in res["chat_engine"]["error_vi"]


def test_vertex_express_key_detection_and_env_prefix_stripping(tmp_path: Path, monkeypatch):
    # Standard AI Studio mode (vertexai=False) applies to both AQ. and AIza... keys by default
    monkeypatch.delenv("GEMINI_USE_VERTEX", raising=False)
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3-flash-preview")
    c_aq = _build_genai_client("AQ.Ab8RN6DummyKey")
    c_aiza = _build_genai_client("AIzaDummyKey")
    assert c_aq is not None and c_aq.vertexai is False
    assert c_aiza is not None and c_aiza.vertexai is False

    monkeypatch.setenv("GEMINI_USE_VERTEX", "1")
    c_vertex = _build_genai_client("AQ.Ab8RN6DummyKey")
    assert c_vertex is not None and c_vertex.vertexai is True
    monkeypatch.delenv("GEMINI_USE_VERTEX", raising=False)

    # Deprecated models are skipped in favor of live Gemini 3.x models
    cands = _get_model_candidates("AQ.Dummy")
    assert cands[0] == "gemini-3.5-flash"
    assert "gemini-3-flash-preview" not in cands and "gemini-2.5-flash" not in cands

    # Fenced JSON fallback parser when resp.parsed is None
    class _FakeResp:
        parsed = None
        text = '```json\n{"action": "QUERY_OR_CHAT", "reply_vi": "Chào bạn!"}\n```'

    parsed_plan = _parse_brain_plan_response(_FakeResp())
    assert parsed_plan is not None and parsed_plan.action == "QUERY_OR_CHAT"

    # Deprecated GEMINI_MODEL in .env is automatically upgraded when saving key
    fake_env = tmp_path / ".env"
    fake_env.write_text("GEMINI_MODEL=gemini-3-flash-preview\nGEMINI_API_KEY=\n", encoding="utf-8")
    save_gemini_api_key_to_env('GEMINI_API_KEY="AQ.CleanedDummyValue"', env_path=fake_env)
    saved_txt = fake_env.read_text(encoding="utf-8")
    assert "GEMINI_API_KEY=AQ.CleanedDummyValue" in saved_txt
    assert "GEMINI_MODEL=gemini-3.5-flash" in saved_txt
    save_gemini_api_key_to_env("", env_path=fake_env)


def test_fixed_slot_resize_auto_extends_deadline_and_prompt_includes_unplaced():
    prof = CommitmentsProfile(
        student_id="SWIM_TEST",
        planning_week_start="2026-11-23T00:00:00+07:00",
        now="2026-11-29T15:50:00+07:00",
        sleep_schedule=SleepSchedule(daily_start_time="23:30", daily_end_time="06:30"),
        horizon_days=7,
    )
    # Step 1: 19:00-20:00 fixed-slot swim (60p)
    res_add = _exec(
        ChatBrainPlan(
            action="ADD_TASKS",
            reply_vi="Đã thêm lịch Đi bơi 19:00 - 20:00 tối nay.",
            tasks_to_add=[
                BrainTaskSpec(
                    title="Đi bơi",
                    duration_min=60,
                    deadline_day="Sunday",
                    start_time="19:00",
                    end_time="20:00",
                    category="HABIT",
                )
            ],
        ),
        profile=prof,
    )
    assert res_add["status"] == "APPLIED"
    swim_task = res_add["updated_tasks"][0]
    assert swim_task["deadline_time"] == "20:00"
    assert swim_task["start_after"] == "2026-11-29T19:00:00+07:00"

    # Step 2: Update only duration -> 90p WITHOUT passing new_deadline_time
    res_upd = _exec(
        ChatBrainPlan(
            action="UPDATE_TASK",
            reply_vi="Đã đổi lịch Đi bơi thành 90 phút.",
            task_update=BrainTaskUpdateSpec(
                target_task_id=swim_task["task_id"],
                new_duration_min=90,
            ),
        ),
        profile=prof,
        tasks_raw=res_add["updated_tasks"],
        last_task_id=swim_task["task_id"],
    )
    assert res_upd["status"] == "APPLIED"
    assert res_upd.get("edge_case") is None
    assert res_upd["schedule"]["unplaced_tasks"] == []
    assert res_upd["updated_tasks"][0]["deadline_time"] == "20:30"
    placed = res_upd["schedule"]["blocks"][0]
    assert placed["start_time"] == "19:00" and placed["end_time"] == "20:30"

    # Prompt includes start_after & Unplaced / stuck tasks truth context
    prompt_txt = build_chat_brain_prompt(
        prompt="tại sao bị kẹt?",
        profile=prof,
        tasks_raw=res_add["updated_tasks"],
        current_schedule={
            "blocks": [],
            "unplaced_tasks": [
                {
                    "task_id": swim_task["task_id"],
                    "title": "Đi bơi",
                    "duration_min": 90,
                    "reason": "Không đủ thời gian trống trước hạn (60p < 90p).",
                    "reason_code": "INSUFFICIENT_FREE_TIME_BEFORE_DEADLINE",
                }
            ],
        },
    )
    assert "Unplaced / stuck tasks (1):" in prompt_txt
    assert "Không đủ thời gian trống trước hạn (60p < 90p)." in prompt_txt
    assert "2026-11-29T19:00:00+07:00" in prompt_txt


def test_deadlock_reply_leads_with_warning_before_claiming_success():
    prof = CommitmentsProfile(
        student_id="DEADLOCK_REPLY_TEST",
        planning_week_start="2026-11-23T00:00:00+07:00",
        now="2026-11-29T16:00:00+07:00",
        sleep_schedule=SleepSchedule(daily_start_time="23:30", daily_end_time="06:30"),
        horizon_days=7,
    )

    # Case 1: New task itself cannot fit cleanly -> warning must replace optimistic reply_vi
    res_unfit = _exec(
        ChatBrainPlan(
            action="ADD_TASKS",
            reply_vi="Mình đã thêm Toán 1 từ 22:00 đến 23:00 tối nay nhé!",
            tasks_to_add=[
                BrainTaskSpec(
                    title="Toán 1",
                    duration_min=120,
                    deadline_day="Sunday",
                    start_after_day="Sunday",
                    start_after_time="22:00",
                    deadline_time="23:00",
                    is_splittable=False,
                )
            ],
        ),
        profile=prof,
    )
    assert res_unfit["edge_case"] is not None
    assert res_unfit["edge_case"]["type"] == "DEADLOCK"
    assert res_unfit["reply_vi"].startswith("Chưa thể xếp")
    assert "Mình đã thêm Toán 1" not in res_unfit["reply_vi"]

    # Case 2: Existing task gets bumped when no earlier alternate slot exists -> lead with deadlock warning
    prof_bump = CommitmentsProfile(
        student_id="DEADLOCK_REPLY_TEST_BUMP",
        planning_week_start="2026-11-23T00:00:00+07:00",
        now="2026-11-29T16:00:00+07:00",
        sleep_schedule=SleepSchedule(daily_start_time="23:30", daily_end_time="06:30"),
        fixed_events=[
            FixedEvent(
                event_id="SUN_BUSY_EARLY",
                title="Bận chiều Chủ Nhật",
                day_of_week="Sunday",
                start_time="16:00",
                end_time="19:00",
                category="ACADEMIC_CLASS",
            ),
            FixedEvent(
                event_id="SUN_BUSY_LATE",
                title="Bận tối Chủ Nhật",
                day_of_week="Sunday",
                start_time="20:00",
                end_time="23:30",
                category="ACADEMIC_CLASS",
            ),
        ],
        horizon_days=7,
    )
    existing = [
        {
            "task_id": "T_OLD_1",
            "title": "Bài tập cũ",
            "duration_min": 60,
            "deadline_day": "Sunday",
            "deadline_time": "20:00",
            "start_after": "2026-11-29T19:00:00+07:00",
            "buffer_mode": "NONE",
            "is_splittable": False,
            "priority": 1,
        }
    ]
    res_bump = _exec(
        ChatBrainPlan(
            action="ADD_TASKS",
            reply_vi="Đã thêm Học nhóm 19:00–20:00.",
            tasks_to_add=[
                BrainTaskSpec(
                    title="Học nhóm",
                    duration_min=60,
                    deadline_day="Sunday",
                    start_time="19:00",
                    end_time="20:00",
                    priority=5,
                )
            ],
        ),
        profile=prof_bump,
        tasks_raw=existing,
    )
    assert res_bump["edge_case"] is not None
    assert res_bump["edge_case"]["type"] == "DEADLOCK"
    assert "Bài tập cũ" in (res_bump["edge_case"].get("message_vi") or "")
    assert "Học nhóm" in res_bump["reply_vi"]


def test_deepseek_provider_status_env_and_error_classification(tmp_path, monkeypatch):
    from smartschedule.nlp.chat_brain import (
        _classify_deepseek_error,
        save_deepseek_api_key_to_env,
        verify_deepseek_api_key,
    )

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)

    env_file = tmp_path / ".env"
    save_deepseek_api_key_to_env("DEEPSEEK_API_KEY=sk-test-deepseek-1234", env_path=env_file)
    assert "DEEPSEEK_API_KEY=sk-test-deepseek-1234" in env_file.read_text(encoding="utf-8")
    assert "LLM_PROVIDER=deepseek" in env_file.read_text(encoding="utf-8")

    st = get_chat_brain_status()
    assert st["llm_active"] is True
    assert st["provider"] == "deepseek"
    assert st["model"] == "deepseek-chat"
    assert st["has_deepseek_key"] is True

    # Test verification bypass in pytest
    chk = verify_deepseek_api_key("sk-test-deepseek-1234")
    assert chk["key_valid"] is True
    assert chk["provider"] == "deepseek"

    # Error classification checks
    assert _classify_deepseek_error(status_code=401, body_text="Unauthorized")[0] == "INVALID_API_KEY"
    assert _classify_deepseek_error(status_code=402, body_text="Insufficient Balance")[0] == "QUOTA_EXCEEDED"
    assert _classify_deepseek_error(status_code=429, body_text="Rate limit")[0] == "QUOTA_EXCEEDED"
    assert _classify_deepseek_error(status_code=503, body_text="Server overloaded")[0] == "MODEL_BUSY"


def test_deepseek_chat_brain_plan_mocked_http(monkeypatch):
    import json
    import httpx
    from smartschedule.nlp.chat_brain import plan_chat_turn_with_llm

    monkeypatch.setenv("ENABLE_CHAT_BRAIN_IN_TESTS", "1")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-mock-deepseek")
    monkeypatch.setenv("LLM_PROVIDER", "deepseek")

    plan_json = json.dumps(
        {
            "action": "QUERY_OR_CHAT",
            "reply_vi": "Chào bạn! Mình là DeepSeek AI đang hỗ trợ xếp lịch giúp bạn.",
            "thinking_summary_vi": "Chào hỏi tự nhiên qua DeepSeek.",
        },
        ensure_ascii=False,
    )

    class _FakeResp:
        status_code = 200
        text = ""

        def json(self):
            return {"choices": [{"message": {"content": plan_json}}]}

    captured = {}

    def _fake_post(url, headers=None, json=None, timeout=None):
        captured["url"] = url
        captured["headers"] = headers
        captured["body"] = json
        return _FakeResp()

    monkeypatch.setattr(httpx, "post", _fake_post)

    prof = _sunday_profile()
    res = plan_chat_turn_with_llm(prompt="Xin chào DeepSeek", profile=prof, tasks_raw=[])
    assert res is not None
    plan, meta = res
    assert plan.action == "QUERY_OR_CHAT"
    assert meta["provider"] == "deepseek"
    assert meta["model_used"] == "deepseek-chat"
    assert captured["url"].endswith("/chat/completions")
    assert captured["headers"]["Authorization"] == "Bearer sk-mock-deepseek"
    assert captured["body"]["response_format"] == {"type": "json_object"}

    # Verify executor propagates mode='deepseek'
    t0 = time.perf_counter()
    finalize = functools.partial(
        _finalize_solve_and_package,
        algorithm="SCORED_GREEDY",
        workspace_id="test_ds_ws",
        auto_save=False,
        t0=t0,
    )
    out = execute_brain_plan(
        plan=plan,
        meta=meta,
        profile=prof,
        tasks_raw=[],
        pinned_raw=[],
        completed_blocks={},
        algorithm="SCORED_GREEDY",
        workspace_id="test_ds_ws",
        auto_save=False,
        now_day="Sunday",
        t0=t0,
        last_task_id=None,
        finalize_fn=finalize,
        past_time_checker=_build_past_time_clarification,
        disruption_handler=None,
        payload={},
    )
    assert out["chat_engine"]["provider"] == "deepseek"
    assert out["chat_engine"]["model"] == "deepseek-chat"
