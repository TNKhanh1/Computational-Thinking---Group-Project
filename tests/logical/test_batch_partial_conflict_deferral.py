"""
Tests for Partial-Success Batch Scheduling & Deferred Conflict Handling:
  - Batch ADD_FIXED_EVENT: valid events commit immediately while overlapping ones defer cleanly
  - Batch ADD_TASKS: valid forced-time tasks commit while conflicting ones defer to unplaced_tasks
  - Single-item conflict (len == 1) preserves immediate NEEDS_CLARIFICATION rollback
  - All-conflicting batch lists ALL conflicts in NEEDS_CLARIFICATION
  - Multi-turn DEF-1 fix: continuation prompt ("Tạm thời xếp các lịch khác") remembers range/duration from chat_history
"""

from __future__ import annotations

import functools
import time

from smartschedule.api.chat.brain_executor import (
    _prompt_has_duration_or_time_range,
    execute_brain_plan,
)
from smartschedule.api.chat.handlers import (
    _build_past_time_clarification,
    _finalize_solve_and_package,
)
from smartschedule.core.models import CommitmentsProfile, FixedEvent, SleepSchedule
from smartschedule.nlp.chat_brain import (
    BrainFixedEventSpec,
    BrainTaskSpec,
    ChatBrainPlan,
)


def _profile_with_dinner() -> CommitmentsProfile:
    return CommitmentsProfile(
        student_id="BATCH_DEFERRAL_TEST",
        planning_week_start="2026-11-02T00:00:00+07:00",
        now="2026-11-02T08:00:00+07:00",
        sleep_schedule=SleepSchedule(daily_start_time="23:30", daily_end_time="06:30", is_hard_lock=True),
        fixed_events=[
            FixedEvent(
                event_id="MEAL_DINNER",
                title="Ăn tối và nghỉ ngơi",
                day_of_week="ALL",
                start_time="18:00",
                end_time="19:00",
                category="MEAL",
            )
        ],
    )


def _run_plan(
    plan: ChatBrainPlan,
    *,
    profile: CommitmentsProfile | None = None,
    prompt: str = "",
    chat_history: list | None = None,
):
    prof = profile or _profile_with_dinner()
    t0 = time.perf_counter()
    finalize = functools.partial(
        _finalize_solve_and_package,
        algorithm="SCORED_GREEDY",
        workspace_id="ws_batch_defer",
        auto_save=False,
        t0=t0,
    )
    return execute_brain_plan(
        plan=plan,
        meta={"model_used": "deepseek-chat", "parse_ms": 50.0},
        profile=prof,
        tasks_raw=[],
        pinned_raw=[],
        completed_blocks={},
        algorithm="SCORED_GREEDY",
        workspace_id="ws_batch_defer",
        auto_save=False,
        now_day="Monday",
        t0=t0,
        last_task_id=None,
        finalize_fn=finalize,
        past_time_checker=_build_past_time_clarification,
        disruption_handler=None,
        payload={
            "prompt": prompt,
            "chat_history": chat_history or [],
            "record_completion": False,
        },
    )


def test_batch_fixed_events_commits_valid_and_defers_conflicts():
    # Exact user scenario: Toán & Tiếng Anh T4 overlap dinner (18:00-19:00); Lý, Tiếng Anh CN, Đá bóng T7 are valid
    prompt = (
        "Ngoài giờ trên lớp mình còn đi học thêm cố định: Toán vào tối thứ 2 và thứ 5 (18h00–20h00), "
        "Lý vào chiều thứ 3 và thứ 6 (14h00–16h00), Tiếng Anh vào tối thứ 4 (18h30–20h30) và "
        "sáng Chủ Nhật (8h00–10h30). Chiều thứ 7 mình đá bóng với lớp từ 16h00 đến 17h30."
    )
    plan = ChatBrainPlan(
        action="ADD_FIXED_EVENT",
        reply_vi="Đã thêm các lịch học thêm.",
        fixed_events_to_add=[
            BrainFixedEventSpec(title="Học thêm Toán", day_of_week=["Monday", "Thursday"], start_time="18:00", end_time="20:00", category="ACADEMIC_CLASS"),
            BrainFixedEventSpec(title="Học thêm Lý", day_of_week=["Tuesday", "Friday"], start_time="14:00", end_time="16:00", category="ACADEMIC_CLASS"),
            BrainFixedEventSpec(title="Học thêm Tiếng Anh (T4)", day_of_week=["Wednesday"], start_time="18:30", end_time="20:30", category="ACADEMIC_CLASS"),
            BrainFixedEventSpec(title="Học thêm Tiếng Anh (CN)", day_of_week=["Sunday"], start_time="08:00", end_time="10:30", category="ACADEMIC_CLASS"),
            BrainFixedEventSpec(title="Đá bóng với lớp", day_of_week=["Saturday"], start_time="16:00", end_time="17:30", category="PERSONAL"),
        ],
    )

    res = _run_plan(plan, prompt=prompt)
    assert res is not None
    assert res["status"] == "APPLIED"
    added_titles = {ev["title"] for ev in res["updated_commitments"]["fixed_events"]}
    assert "Học thêm Lý" in added_titles
    assert "Học thêm Tiếng Anh (CN)" in added_titles
    assert "Đá bóng với lớp" in added_titles
    assert "Học thêm Toán" not in added_titles
    assert "Học thêm Tiếng Anh (T4)" not in added_titles

    deferred = res.get("deferred_conflicts") or []
    assert [d["title"] for d in deferred] == ["Học thêm Toán", "Học thêm Tiếng Anh (T4)"]
    unplaced_titles = [u["title"] for u in res["schedule"]["unplaced_tasks"]]
    assert "Học thêm Toán" in unplaced_titles
    assert "Học thêm Tiếng Anh (T4)" in unplaced_titles
    assert all(u.get("reason_code") == "CONFLICT_DEFERRED" for u in res["schedule"]["unplaced_tasks"])
    for u in res["schedule"]["unplaced_tasks"]:
        assert u.get("day_of_week"), f"Missing day_of_week on deferred FE item: {u}"
        assert u.get("category") == "ACADEMIC_CLASS"
    assert "Chưa xếp được" in res["reply_vi"]
    assert "Học thêm Toán" in res["reply_vi"] and "Học thêm Tiếng Anh (T4)" in res["reply_vi"]
    assert res["schedule"]["summary"]["hard_constraint_violations"] == 0
    assert any("Dời bữa ăn" in str(c.get("label", "")) for c in res.get("quick_chips") or [])


def test_batch_add_tasks_partial_conflict_defers_only_conflicting_task():
    prompt = "Tối nay học Toán 18:00-19:30, mai học Lý 09:00-10:30 và chiều mai học Anh 14:00-15:00"
    plan = ChatBrainPlan(
        action="ADD_TASKS",
        reply_vi="Đã thêm 3 công việc.",
        tasks_to_add=[
            BrainTaskSpec(title="Học Toán", duration_min=90, deadline_day="Monday", start_time="18:00", end_time="19:30"),
            BrainTaskSpec(title="Học Lý", duration_min=90, deadline_day="Tuesday", start_time="09:00", end_time="10:30"),
            BrainTaskSpec(title="Học Anh", duration_min=60, deadline_day="Tuesday", start_time="14:00", end_time="15:00"),
        ],
    )
    res = _run_plan(plan, prompt=prompt)
    assert res is not None
    assert res["status"] == "APPLIED"
    added_titles = {t["title"] for t in res["updated_tasks"]}
    assert added_titles == {"Học Lý", "Học Anh"}
    assert len(res["deferred_conflicts"]) == 1
    assert res["deferred_conflicts"][0]["title"] == "Học Toán"
    deferred_task_items = [
        u for u in res["schedule"]["unplaced_tasks"]
        if u.get("title") == "Học Toán" and u.get("reason_code") == "CONFLICT_DEFERRED"
    ]
    assert len(deferred_task_items) == 1
    assert deferred_task_items[0].get("deadline_day") == "Monday"
    assert deferred_task_items[0].get("deadline_time") is not None
    assert "Chưa xếp được" in res["reply_vi"] and "Học Toán" in res["reply_vi"]


def test_single_item_and_all_conflict_batches_preserve_clarification():
    # Single fixed event conflict -> still NEEDS_CLARIFICATION
    single_plan = ChatBrainPlan(
        action="ADD_FIXED_EVENT",
        reply_vi="Thêm Toán.",
        fixed_event_to_add=BrainFixedEventSpec(title="Học thêm Toán", day_of_week=["Monday"], start_time="18:00", end_time="20:00"),
    )
    res_single = _run_plan(single_plan, prompt="Học thêm Toán tối T2 18h00-20h00")
    assert res_single is not None
    assert res_single["status"] == "NEEDS_CLARIFICATION"

    # All-conflicting batch -> NEEDS_CLARIFICATION listing BOTH items
    all_bad_plan = ChatBrainPlan(
        action="ADD_FIXED_EVENT",
        reply_vi="Thêm 2 lịch.",
        fixed_events_to_add=[
            BrainFixedEventSpec(title="Học Toán", day_of_week=["Monday"], start_time="18:00", end_time="19:30"),
            BrainFixedEventSpec(title="Học Anh", day_of_week=["Wednesday"], start_time="18:30", end_time="20:00"),
        ],
    )
    res_all_bad = _run_plan(all_bad_plan, prompt="Học Toán T2 18h-19h30 và Học Anh T4 18h30-20h")
    assert res_all_bad is not None
    assert res_all_bad["status"] == "NEEDS_CLARIFICATION"
    assert "Học Toán" in res_all_bad["reply_vi"] and "Học Anh" in res_all_bad["reply_vi"]


def test_multiturn_continuation_does_not_trigger_def1_false_positive():
    history = [
        {
            "role": "user",
            "text": "Toán 18h00-20h00, Lý chiều thứ 3 và thứ 6 (14h00–16h00), Tiếng Anh CN (8h00–10h30)",
        },
        {
            "role": "assistant",
            "text": "Không thể xếp Toán vào 18:00–20:00 vì trùng bữa ăn.",
        },
    ]
    assert (
        _prompt_has_duration_or_time_range(
            "Tạm thời xếp các lịch khác",
            chat_history=history,
            has_explicit_end_time=True,
        )
        is True
    )
    # Brand-new start-only prompt without end time must STILL trigger DEF-1 check
    assert (
        _prompt_has_duration_or_time_range(
            "Tôi cần đi học tiếng Anh vào 19h40 mỗi tối",
            chat_history=history,
            has_explicit_end_time=False,
        )
        is False
    )


def test_ui_deferred_unplaced_edit_and_delete_wiring():
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    app_js = (root / "smartschedule" / "ui" / "app.js").read_text(encoding="utf-8")
    quick_js = (root / "smartschedule" / "ui" / "js" / "quick-add-task.js").read_text(encoding="utf-8")
    state_js = (root / "smartschedule" / "ui" / "js" / "state.js").read_text(encoding="utf-8")
    undo_js = (root / "smartschedule" / "ui" / "js" / "undo-history.js").read_text(encoding="utf-8")

    for sym in (
        "handleSaveDeferredFixedEvent",
        "findHabitForTaskId",
        "findUnplacedEntryById",
        "_isDeferredDraft",
        "mergeDeferredIntoSchedule",
        "syncDeferredUnplacedFromResponse",
        "removeDeferredUnplacedItem",
        "prefillFixedEvent",
    ):
        assert sym in app_js, f"Missing {sym} in smartschedule/ui/app.js"

    for sym in ("prefillFixedEvent", "_parseDaysToSet", "_findFixedEventOverlap", "onSaveDeferredFixedEvent"):
        assert sym in quick_js, f"Missing {sym} in smartschedule/ui/js/quick-add-task.js"

    assert "deferredUnplacedItems" in state_js
    assert "deferredUnplacedItems" in undo_js
