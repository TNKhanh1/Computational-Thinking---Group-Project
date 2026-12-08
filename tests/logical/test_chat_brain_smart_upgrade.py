"""
Regression & quality tests for the Smart Chat Brain upgrade:
  1. Compact JSON contract (< 4,500 chars) preserving reasoning-first & all 13 action enums + spec keys.
  2. Optimized system instruction (< 16,000 chars) retaining DEF-1..4/DEF-6, Ex1..Ex14, Wake-up buffer, and QUERY_OR_CHAT advice style.
  3. Grounded user context: Post-wake-up rest, Daily workload summary, Completed tasks recent, Proposal options on screen.
  4. Native multi-turn messages in `plan_with_openai_compatible`.
  5. Analytical/advisory prompt complexity classification & pre-LLM bypass helper.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

from smartschedule.api.chat.handlers import _should_prefer_llm_over_regex
from smartschedule.core.models import CommitmentsProfile, FixedEvent, SleepSchedule
from smartschedule.nlp import chat_brain, llm_providers
from smartschedule.nlp.chat_brain import (
    ChatBrainPlan,
    assess_prompt_complexity,
    build_chat_brain_system_instruction,
    build_chat_brain_user_context,
)


def _sample_profile() -> CommitmentsProfile:
    return CommitmentsProfile(
        student_id="SMART_CHAT_TEST",
        planning_week_start="2026-11-02T00:00:00+07:00",
        now="2026-11-02T08:00:00+07:00",
        sleep_schedule=SleepSchedule(daily_start_time="23:30", daily_end_time="06:30", is_hard_lock=True),
        fixed_events=[
            FixedEvent(
                event_id="MEAL_BF",
                title="Ăn sáng",
                day_of_week="ALL",
                start_time="07:00",
                end_time="07:30",
                category="MEAL",
            ),
            FixedEvent(
                event_id="CLS_MON",
                title="CTDL & Giải thuật",
                day_of_week="Monday",
                start_time="13:00",
                end_time="17:00",
                category="ACADEMIC_CLASS",
            ),
        ],
    )


def test_compact_json_contract_and_optimized_system_instruction():
    contract = llm_providers._json_contract_instruction()
    assert len(contract) < 4500
    assert "thinking_summary_vi" in contract and "FIRST" in contract
    for field_name in ChatBrainPlan.model_fields.keys():
        assert field_name in contract, f"Missing ChatBrainPlan field in contract: {field_name}"
    for action_name in (
        "ADD_TASKS",
        "ADD_FIXED_EVENT",
        "UPDATE_FIXED_EVENT",
        "UPDATE_TASK",
        "REARRANGE_TASKS",
        "DELETE_ITEM",
        "COMPLETE_TASK",
        "REPORT_DISRUPTION",
        "UPDATE_PROFILE",
        "LINK_DEPENDENCY",
        "ADAPT_NEXT_WEEK",
        "QUERY_OR_CHAT",
        "ASK_CLARIFICATION",
    ):
        assert action_name in contract, f"Missing action enum in contract: {action_name}"

    sys_inst = build_chat_brain_system_instruction()
    assert len(sys_inst) < 16000
    for marker in (
        "SCOPE (STRICT)",
        "Never output LaTeX",
        "DEF-1",
        "DEF-2",
        "DEF-3",
        "DEF-4",
        "DEF-6",
        "REASONING FIRST",
        "VIETNAMESE UNDERSTANDING & IDIOM DECODER",
        "FEW-SHOT EXAMPLES",
        "Post-wake-up rest",
        "Daily workload summary",
    ):
        assert marker in sys_inst
    for i in range(1, 15):
        assert f"Ex{i}" in sys_inst


def test_user_context_includes_wake_buffer_workload_completed_history_and_proposal_options():
    prof = _sample_profile()
    ctx = build_chat_brain_user_context(
        prompt="So sánh giúp mình 2 phương án đang hiện với",
        profile=prof,
        tasks_raw=[
            {"task_id": "T1", "title": "Ôn Giải tích", "duration_min": 90, "deadline_day": "Wednesday", "cognitive_load": 3}
        ],
        current_schedule={
            "blocks": [
                {
                    "task_id": "T1",
                    "title": "Ôn Giải tích",
                    "day": "Monday",
                    "start_time": "08:30",
                    "end_time": "10:00",
                    "cognitive_load": 3,
                }
            ]
        },
        completed_history=[
            {"title": "Đọc slide Tuần 1", "actual_min": 45, "day": "Monday", "completed_at": "2026-11-02T08:00:00+07:00"}
        ],
        is_pending_proposal_edit=True,
        pending_target_task_ids=["T1"],
        pending_proposal_bundle={
            "options": [
                {
                    "option_id": "OPT_1",
                    "label": "Phương án 1 — Ưu tiên sáng",
                    "blocks": [
                        {"task_id": "T1", "title": "Ôn Giải tích", "day": "Tuesday", "start_time": "08:00", "end_time": "09:30"}
                    ],
                },
                {
                    "option_id": "OPT_2",
                    "label": "Phương án 2 — Ưu tiên tối",
                    "blocks": [
                        {"task_id": "T1", "title": "Ôn Giải tích", "day": "Tuesday", "start_time": "19:30", "end_time": "21:00"}
                    ],
                },
            ]
        },
    )

    assert "Post-wake-up rest (15m, no study tasks): 06:30-06:45" in ctx
    assert "Daily workload summary (hours & load=3 blocks):" in ctx
    workload_line = next(line for line in ctx.splitlines() if line.startswith("Daily workload summary"))
    workload = json.loads(workload_line.split(": ", 1)[1])
    assert workload["Monday"]["class_h"] == 4.0
    assert workload["Monday"]["study_h"] == 1.5
    assert workload["Monday"]["heavy_tasks"] == 1
    assert "Completed tasks recent:" in ctx and "Đọc slide Tuần 1" in ctx
    assert "Proposal options on screen:" in ctx and "Phương án 1" in ctx and "Phương án 2" in ctx


def test_openai_compatible_sends_multiturn_messages_when_chat_history_present(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test-multiturn")
    monkeypatch.setenv("DEEPSEEK_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setenv("DEEPSEEK_MODEL", "deepseek-chat")
    captured = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        captured["body"] = json
        payload = {
            "choices": [
                {
                    "message": {
                        "content": '{"thinking_summary_vi":"Hỏi đáp","action":"QUERY_OR_CHAT","reply_vi":"Chào bạn."}'
                    }
                }
            ]
        }
        return SimpleNamespace(status_code=200, text="ok", json=lambda: payload)

    out = llm_providers.plan_with_openai_compatible(
        "deepseek",
        system_instruction="sys",
        user_context="LATEST_CTX",
        prompt="Thế còn ngày mai?",
        workspace_id="ws_mt",
        parse_fn=chat_brain._parse_plan_from_text,
        chat_history=[
            {"role": "user", "text": "Hôm nay mình học gì?"},
            {"role": "assistant", "text": "Hôm nay bạn có môn Giải tích."},
        ],
        http_post=fake_post,
    )
    assert out is not None
    msgs = captured["body"]["messages"]
    assert msgs[0]["role"] == "system"
    assert [m["role"] for m in msgs[1:]] == ["user", "assistant", "user"]
    assert msgs[1]["content"] == "Hôm nay mình học gì?"
    assert msgs[2]["content"] == "Hôm nay bạn có môn Giải tích."
    assert msgs[3]["content"] == "LATEST_CTX"


def test_advisory_complexity_and_pre_llm_bypass():
    assert assess_prompt_complexity("Thêm việc đọc sách 30 phút trước thứ 5") == "SIMPLE"
    assert assess_prompt_complexity("Tuần này mình có bị quá tải không, nên ưu tiên môn nào trước?") == "COMPLEX"
    assert assess_prompt_complexity("So sánh phương án 1 và phương án 2 giúp mình") == "COMPLEX"

    assert _should_prefer_llm_over_regex("Sắp xếp lại giúp mình được không?", None, True) is True
    assert _should_prefer_llm_over_regex("Nên dời bài tập nào sang ngày khác khi bị quá tải", None, True) is True
    assert _should_prefer_llm_over_regex("Sắp xếp theo độ khó", None, True) is False
    assert _should_prefer_llm_over_regex("Sắp xếp theo độ khó?", None, False) is False
