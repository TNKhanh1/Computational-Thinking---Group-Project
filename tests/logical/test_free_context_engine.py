"""
Tests for Free Context Engine (`smartschedule.nlp.free_context_engine`, Pattern P12b & P10)
and Thinking Stage `14 Patterns -> Deterministic Logic Rule` trace.
"""

from __future__ import annotations

import sys

from smartschedule.api.chat.handlers import process_chat_turn
from smartschedule.api.chat.thinking_stage import build_thinking_summary
from smartschedule.nlp.context_router import parse_context_with_online_model
from smartschedule.nlp.free_context_engine import (
    extract_avoid_windows,
    extract_context_free_model,
    extract_prerequisite_hint,
)


def test_negation_avoid_windows_vietnamese_and_english():
    assert "EVENING" in extract_avoid_windows("Làm bài tập Giải tích 2 tiếng trước thứ 6, tránh buổi tối nhé")
    assert "MORNING" in extract_avoid_windows("Không làm buổi sáng, ôn tập cuối tuần")
    assert "AFTERNOON" in extract_avoid_windows("Avoid afternoon study sessions")


def test_prerequisite_and_next_week_hints():
    hint = extract_prerequisite_hint("Làm báo cáo sau khi xong bài tập lab trước thứ 6")
    assert hint is not None and "bai tap lab" in hint

    ctx = extract_context_free_model("Tuần sau làm đồ án sau khi hoàn thành đề cương trước rồi mới nộp")
    assert ctx["week_offset_hint"] == 1
    assert ctx["prerequisite_hint"] is not None


def test_context_router_offline_negation_and_thinking_stage_rules():
    routed = parse_context_with_online_model("Ôn DSA 90 phút trước thứ 5, không làm buổi tối", "Monday")
    assert routed is not None
    assert "EVENING" in routed["avoid_windows"]
    assert "spacy" not in sys.modules

    summary = build_thinking_summary(
        intent="ADD_TASK",
        context_note_vi="Test ngữ cảnh",
        chosen_solver="SCORED_GREEDY",
        escalated_from_greedy=False,
        exec_ms=12.5,
        peak_match_pct=95.0,
        tasks_placed=2,
        tasks_total=2,
        has_dag=True,
        avoided_windows=["EVENING"],
        parser_engine_used="free_deterministic_rules",
        parse_ms=0.8,
    )
    pids = {r["pattern_id"] for r in summary["pattern_rules"]}
    assert {"P1", "P2", "P3", "P10", "P12b"}.issubset(pids)
    assert "free_deterministic_rules" in summary["context_summary_vi"]


def test_chat_turn_honors_negation_avoid_windows():
    res = process_chat_turn(
        {
            "prompt": "Làm bài tập Giải tích 60 phút trước Thứ 6, tránh buổi tối",
            "auto_save": False,
        }
    )
    assert res["status"] == "APPLIED"
    added = res["updated_tasks"][-1]
    assert "EVENING" in (added.get("avoid_windows") or [])
    assert added.get("preferred_window") != "EVENING"
