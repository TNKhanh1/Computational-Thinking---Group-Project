"""
Comprehensive regression suite verifying all fixes on `fix/chat-context-and-edge-cases`:
  1. Executor edge cases:
     - `clear_avoid_days=True` no longer crashes with TypeError.
     - `new_is_splittable=True` resets stale `work_rhythm='FLOW'` & `min_chunk_min`.
     - Overnight recurring fixed events (22:00-02:00) work on ADD & UPDATE while protecting SLEEP.
     - `ASK_CLARIFICATION` omits missing `deadline_day` so flexible follow-ups place across the week (`Sunday`).
     - Partial-batch conflict deferral (`1` valid + `1` conflicting) preserves warning in `reply_vi`,
       attaches `deferred_conflicts`/`deferred_unplaced_items` into `PROPOSED_OPTIONS` bundle & options.
     - Explicit `?` questions escape stale non-LLM offline `pending_draft`.
     - Attachment decomposition forwards `deepseek_api_key_override` / `provider_override`.
  2. API Context & Long Chat History (30-45+ turns):
     - Two-tier Highlight vs Unhighlight (`movable_study_h` + DEF-2 explanation).
     - Full profile settings (`horizon_days`, `buffer_mode`, `alpha_*`, `work_rhythm`, `pacing_style`, `recovery_style`).
     - Detailed task/block metadata (`work_rhythm`, `chunk_min`, `attachments`, `block_id`, `chunk`, `duration_min`).
     - Bounded history compaction across 40 turns (`omitted_turns`, stripped stale `[Đang đề xuất ...]`,
       both `text` and `content` keys, OpenAI/DeepSeek multi-turn sliding window & `max_tokens >= 3072`).
  3. UI Buttons & Long-Chat History Annotations (`chat-assistant.js` & `app.js`):
     - Real Node ESM DOM click/render verification of chat quick chips, option cards, preview/accept/regen/
       workbench/undo/doc-checklist/postActions, `chatBusy` double-click guards, and `SUPERSEDED` visibility.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List

import pytest

from smartschedule.api.chat import brain_executor, handlers
from smartschedule.api.chat.brain_executor import execute_brain_plan
from smartschedule.core.models import (
    CommitmentsProfile,
    FixedEvent,
    PersonalHabit,
    SleepSchedule,
)
from smartschedule.nlp import chat_brain, doc_attachment_parser, llm_providers
from smartschedule.nlp.chat_brain import (
    BrainFixedEventSpec,
    BrainFixedEventUpdateSpec,
    BrainTaskSpec,
    BrainTaskUpdateSpec,
    ChatBrainPlan,
    build_chat_brain_prompt,
    build_chat_brain_system_instruction,
    build_chat_brain_user_context,
)


REPO_ROOT = Path(__file__).resolve().parents[2]
UI_DIR = REPO_ROOT / "smartschedule" / "ui"


def _profile(**overrides: Any) -> CommitmentsProfile:
    base = dict(
        student_id="FIX_AUDIT_TEST",
        planning_week_start="2026-11-30T00:00:00+07:00",
        now="2026-12-02T11:41:00+07:00",
        sleep_schedule=SleepSchedule(daily_start_time="23:30", daily_end_time="06:30"),
        fixed_events=[
            FixedEvent(
                event_id="EV_LUNCH",
                title="Ăn trưa",
                day_of_week="ALL",
                start_time="12:00",
                end_time="12:45",
                category="MEAL",
            )
        ],
        personal_habits=[
            PersonalHabit(
                habit_id="H1",
                name="Đọc sách",
                preferred_window="EVENING",
                frequency_per_week=3,
                duration_min=30,
            )
        ],
        horizon_days=14,
        buffer_mode="HABIT",
        alpha_light=1.1,
        alpha_heavy=1.5,
        default_work_rhythm="BALANCED",
        pacing_style="EVEN_SPREAD",
        recovery_style="MODERATE_BREAK",
    )
    base.update(overrides)
    return CommitmentsProfile(**base)


def _run_plan(
    plan: ChatBrainPlan,
    *,
    profile: CommitmentsProfile | None = None,
    tasks_raw: List[Dict[str, Any]] | None = None,
    pending_draft: Dict[str, Any] | None = None,
    prompt: str = "Cập nhật lịch",
    extra_payload: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    prof = profile or _profile()
    payload: Dict[str, Any] = {
        "prompt": prompt,
        "commitments": prof.model_dump(mode="json"),
        "tasks": list(tasks_raw or []),
        "auto_save": False,
        "propose_options": True,
    }
    if pending_draft is not None:
        payload["pending_draft"] = pending_draft
    if extra_payload:
        payload.update(extra_payload)
    orig = handlers.plan_chat_turn_with_llm
    handlers.plan_chat_turn_with_llm = lambda **kw: (
        plan,
        {"model_used": "mock-brain", "provider": "mock", "parse_ms": 1.0},
    )
    old_env = os.environ.get("ENABLE_CHAT_BRAIN_IN_TESTS")
    os.environ["ENABLE_CHAT_BRAIN_IN_TESTS"] = "1"
    try:
        return handlers.process_chat_turn(payload)
    finally:
        handlers.plan_chat_turn_with_llm = orig
        if old_env is None:
            os.environ.pop("ENABLE_CHAT_BRAIN_IN_TESTS", None)
        else:
            os.environ["ENABLE_CHAT_BRAIN_IN_TESTS"] = old_env


# ---------------------------------------------------------------------------
# 1. Backend Edge-Case Fixes
# ---------------------------------------------------------------------------


def test_update_task_clear_avoid_days_bool_and_flip_splittable_work_CLEANLY():
    t_atomic = {
        "task_id": "T1",
        "title": "Viết luận",
        "duration_min": 120,
        "deadline_day": "Sunday",
        "deadline_time": "22:00",
        "priority": 4,
        "cognitive_load": 2,
        "is_splittable": False,
        "work_rhythm": "FLOW",
        "min_chunk_min": 120,
        "max_chunk_min": 180,
        "avoid_days": ["Friday", "Saturday"],
        "status": "PENDING",
    }

    res = _run_plan(
        ChatBrainPlan(
            action="UPDATE_TASK",
            reply_vi="Đã bỏ né ngày và cho phép chia nhỏ.",
            task_update=BrainTaskUpdateSpec(
                target_task_id="T1",
                new_is_splittable=True,
                clear_avoid_days=True,
            ),
        ),
        tasks_raw=[t_atomic],
        prompt="Bỏ né thứ 6, thứ 7 cho Viết luận và chia nhỏ ra giúp mình",
    )
    assert res["status"] == "APPLIED"
    updated = res["updated_tasks"][0]
    assert updated["avoid_days"] == []
    assert updated["is_splittable"] is True
    assert updated["work_rhythm"] != "FLOW"
    assert int(updated["min_chunk_min"]) < 120


def test_overnight_fixed_event_allowed_on_add_and_update_while_protecting_sleep():
    prof_night_owl = _profile(sleep_schedule=SleepSchedule(daily_start_time="03:00", daily_end_time="10:00"))
    res_add = _run_plan(
        ChatBrainPlan(
            action="ADD_FIXED_EVENT",
            reply_vi="Đã thêm ca trực đêm.",
            fixed_event_to_add=BrainFixedEventSpec(
                title="Trực server đêm",
                day_of_week=["Friday"],
                start_time="22:00",
                end_time="02:00",
                category="PERSONAL",
            ),
        ),
        profile=prof_night_owl,
        prompt="Mỗi thứ 6 trực server đêm từ 22:00 đến 02:00",
    )
    assert res_add["status"] == "APPLIED"
    added_ev = next(e for e in res_add["updated_commitments"]["fixed_events"] if e["title"] == "Trực server đêm")
    assert added_ev["start_time"] == "22:00" and added_ev["end_time"] == "02:00"
    assert added_ev["category"] == "PERSONAL"

    res_upd = _run_plan(
        ChatBrainPlan(
            action="UPDATE_FIXED_EVENT",
            reply_vi="Đã dời ca trực qua đêm.",
            fixed_event_update=BrainFixedEventUpdateSpec(
                target_event_id=added_ev["event_id"],
                new_start_time="22:30",
                new_end_time="02:30",
            ),
        ),
        profile=CommitmentsProfile.model_validate(res_add["updated_commitments"]),
        prompt="Dời trực server đêm sang 22:30 đến 02:30",
    )
    assert res_upd["status"] == "APPLIED"
    upd_ev = next(e for e in res_upd["updated_commitments"]["fixed_events"] if e["event_id"] == added_ev["event_id"])
    assert upd_ev["start_time"] == "22:30" and upd_ev["end_time"] == "02:30"

    # Overlapping sleep (e.g. 22:00-02:00 when sleep is 23:30-06:30) is still blocked by DEF-2
    res_sleep_hit = _run_plan(
        ChatBrainPlan(
            action="ADD_FIXED_EVENT",
            reply_vi="Đã thêm ca trực.",
            fixed_event_to_add=BrainFixedEventSpec(
                title="Ca đè ngủ",
                day_of_week=["Friday"],
                start_time="22:00",
                end_time="02:00",
                category="WORK",
            ),
        ),
        profile=_profile(),
        prompt="Mỗi thứ 6 làm ca đè ngủ 22:00 đến 02:00",
    )
    assert res_sleep_hit["status"] == "NEEDS_CLARIFICATION"
    assert res_sleep_hit.get("conflict") == "DEFINITION_OVERLAP"


def test_ask_clarification_without_deadline_places_flexibly_across_week():
    # Today Wednesday morning, afternoon-night is busy so task cannot fit Wednesday, but Thu..Sun are wide open!
    prof = _profile(
        now="2026-12-02T09:00:00+07:00",
        fixed_events=[
            FixedEvent(
                event_id="WED_BUSY",
                title="Học cả ngày T4",
                day_of_week="Wednesday",
                start_time="08:00",
                end_time="23:00",
                category="ACADEMIC_CLASS",
            )
        ],
    )
    res_ask = _run_plan(
        ChatBrainPlan(
            action="ASK_CLARIFICATION",
            reply_vi="Bạn định làm đồ án trong bao lâu?",
            clarification_draft=BrainTaskSpec(title="Làm đồ án", deadline_day=None),
            missing_fields=["duration_min"],
        ),
        profile=prof,
        prompt="Mình cần làm đồ án",
    )
    pend = res_ask["pending_draft"]
    assert "deadline_day" not in pend["partial_task"]

    # Turn 2: Fast-path completes with "60 phút" -> defaults to Sunday (fits Thursday!), not trapped on busy Wednesday
    res_t2 = handlers.process_chat_turn(
        {
            "prompt": "60 phút",
            "pending_draft": pend,
            "commitments": prof.model_dump(mode="json"),
            "tasks": [],
            "auto_save": False,
        }
    )
    assert res_t2["status"] == "APPLIED"
    assert res_t2["updated_tasks"][0]["deadline_day"] == "Sunday"
    assert any(b["task_id"] == res_t2["updated_tasks"][0]["task_id"] for b in res_t2["schedule"]["blocks"])


def test_partial_batch_1_valid_plus_1_conflict_keeps_warning_and_syncs_proposed_options(monkeypatch):
    # Case A: 1 valid + 1 conflict -> reply_vi MUST still mention Chưa xếp được
    res_2 = _run_plan(
        ChatBrainPlan(
            action="ADD_TASKS",
            reply_vi="Đã thêm.",
            tasks_to_add=[
                BrainTaskSpec(title="Đọc tài liệu", duration_min=60, deadline_day="Friday", deadline_time="22:00"),
                BrainTaskSpec(
                    title="Họp trùng trưa",
                    duration_min=45,
                    deadline_day="Thursday",
                    deadline_time="12:45",
                    start_after_day="Thursday",
                    start_after_time="12:00",
                    start_time="12:00",
                    end_time="12:45",
                ),
            ],
        ),
        prompt="Thêm đọc tài liệu 1h trước T6 và họp 12h-12h45 mai",
    )
    assert res_2["status"] in ("APPLIED", "PROPOSED_OPTIONS")
    assert len(res_2.get("deferred_conflicts") or []) == 1
    assert "Chưa xếp được" in res_2["reply_vi"]
    assert "Họp trùng trưa" in res_2["reply_vi"]

    # Case B: Force PROPOSED_OPTIONS (2 valid flexible tasks >= 180m + 1 conflict) -> bundle & opt schedules carry deferred item
    monkeypatch.setenv("ENABLE_CHAT_BRAIN_IN_TESTS", "1")
    prof = _profile()
    res_opts = _run_plan(
        ChatBrainPlan(
            action="ADD_TASKS",
            reply_vi="Đã thêm.",
            tasks_to_add=[
                BrainTaskSpec(title="Ôn Giải tích", duration_min=150, deadline_day="Friday", is_splittable=True),
                BrainTaskSpec(title="Ôn Vật lý", duration_min=120, deadline_day="Saturday", is_splittable=True),
                BrainTaskSpec(
                    title="Họp trùng trưa",
                    duration_min=45,
                    deadline_day="Thursday",
                    deadline_time="12:45",
                    start_after_day="Thursday",
                    start_after_time="12:00",
                    start_time="12:00",
                    end_time="12:45",
                ),
            ],
        ),
        profile=prof,
        prompt="Thêm Ôn Giải tích 2 tiếng rưỡi trước T6, Ôn Vật lý 2 tiếng trước T7 và họp 12h-12h45 mai",
        extra_payload={"propose_options": True},
    )
    assert len(res_opts.get("deferred_conflicts") or []) == 1
    assert "Họp trùng trưa" in res_opts["reply_vi"]
    if res_opts["status"] == "PROPOSED_OPTIONS":
        pb = res_opts["proposal_bundle"]
        assert len(pb["deferred_conflicts"]) == 1
        assert len(pb["deferred_unplaced_items"]) == 1
        assert any(
            u.get("title") == "Họp trùng trưa" and u.get("reason_code") == "CONFLICT_DEFERRED"
            for u in pb["options"][0]["schedule"]["unplaced_tasks"]
        )


def test_question_escapes_stale_non_llm_pending_draft_and_attachment_forwards_deepseek(monkeypatch):
    monkeypatch.setattr(chat_brain, "_load_local_env", lambda: None)
    # 1. Explicit "?" escapes an unrelated offline pending_draft so AI answers normally
    stale_draft = {"intent": "DISRUPTION_REPAIR", "day_of_week": "Wednesday", "title": "Việc cũ"}
    res_q = _run_plan(
        ChatBrainPlan(
            action="QUERY_OR_CHAT",
            reply_vi="Hôm nay bạn còn trống buổi chiều sau 12:45 nhé.",
        ),
        pending_draft=stale_draft,
        prompt="Thôi bỏ qua, hôm nay mình còn rảnh giờ nào?",
    )
    assert res_q["status"] == "ANSWERED"
    assert res_q["chat_engine"]["provider"] == "mock"

    # 2. Handlers forward deepseek_api_key_override and provider_override to attachment decomposer
    captured: Dict[str, Any] = {}

    def fake_batch(atts, **kw):
        captured.update(kw)
        return {
            "ok": True,
            "filename": "lab.txt",
            "filenames": ["lab.txt"],
            "engine": "deepseek",
            "suggested_total_min": 60,
            "suggested_priority": 4,
            "subtasks": [{"id": "s1", "title": "Đọc đề", "estimated_min": 60, "cognitive_load": 2}],
        }

    monkeypatch.setattr(handlers, "_m7_decompose_batch", fake_batch)
    res_att = handlers.process_chat_turn(
        {
            "prompt": "Đọc file đính kèm và tách thành các bước",
            "commitments": _profile().model_dump(mode="json"),
            "tasks": [],
            "attachments": [{"filename": "lab.txt", "content": "Bai tap 1"}],
            "deepseek_api_key": "sk-user-ds",
            "llm_provider": "deepseek",
            "auto_save": False,
        }
    )
    assert res_att["intent"] == "DECOMPOSE_ATTACHMENT"
    assert captured["deepseek_api_key_override"] == "sk-user-ds"
    assert captured["provider_override"] == "deepseek"


def test_doc_attachment_parser_deepseek_fallback(monkeypatch):
    monkeypatch.setenv("ENABLE_CHAT_BRAIN_IN_TESTS", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-ds-doc-test")
    monkeypatch.setenv("DEEPSEEK_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setenv("DEEPSEEK_MODEL", "deepseek-chat")
    monkeypatch.setattr("smartschedule.nlp.parser_controller._load_local_env", lambda: None)

    import httpx

    def fake_post(url, headers=None, json=None, timeout=None):
        payload = {
            "choices": [
                {
                    "message": {
                        "content": '```json\n{"doc_title":"Lab Linux","detected_deadline_date":null,"detected_deadline_time":null,'
                        '"subtasks":[{"title":"Cài môi trường","estimated_min":30,"cognitive_load":1,"depends_on_prev":false,"category":"LAB"},'
                        '{"title":"Code shell","estimated_min":90,"cognitive_load":3,"depends_on_prev":true,"category":"LAB"}]}\n```'
                    }
                }
            ]
        }
        return SimpleNamespace(status_code=200, json=lambda: payload)

    monkeypatch.setattr(httpx, "post", fake_post)
    out = doc_attachment_parser.decompose_attachment_to_tasks(
        "lab_linux_unique.txt",
        "Assignment: Build a small Linux shell in C with pipes and redirects.",
        deepseek_api_key_override="sk-ds-doc-test",
        provider_override="deepseek",
    )
    assert out["ok"] is True
    assert out["engine"] == "deepseek"
    assert len(out["subtasks"]) == 2
    assert out["subtasks"][1]["depends_on_prev"] is True


# ---------------------------------------------------------------------------
# 2. Context Completeness & Long Chat History (40+ turns)
# ---------------------------------------------------------------------------


def test_context_includes_two_tier_highlight_profile_and_block_metadata():
    prof = _profile()
    ctx = build_chat_brain_user_context(
        prompt="Chiều thứ 6 còn trống không, và dời phần 2 của Viết Văn nhé",
        profile=prof,
        tasks_raw=[
            {
                "task_id": "T1",
                "title": "Viết Văn",
                "duration_min": 180,
                "deadline_day": "Saturday",
                "is_splittable": True,
                "work_rhythm": "POMODORO",
                "min_chunk_min": 45,
                "max_chunk_min": 90,
                "attachments": [{"filename": "de_cuong_van.pdf"}],
            }
        ],
        current_schedule={
            "blocks": [
                {
                    "block_id": "B_UNPIN_1",
                    "task_id": "T1",
                    "title": "Viết Văn",
                    "day": "Friday",
                    "start_time": "14:00",
                    "end_time": "16:00",
                    "duration_min": 120,
                    "chunk_index": 2,
                    "total_chunks": 3,
                    "pinned": False,
                },
                {
                    "block_id": "B_PIN_1",
                    "task_id": "T2",
                    "title": "Ôn Toán",
                    "day": "Thursday",
                    "start_time": "08:00",
                    "end_time": "10:00",
                    "duration_min": 120,
                    "pinned": True,
                },
            ]
        },
        pinned_raw=[
            {
                "block_id": "B_PIN_1",
                "task_id": "T2",
                "title": "Ôn Toán",
                "day": "Thursday",
                "start_time": "08:00",
                "end_time": "10:00",
                "pinned": True,
            }
        ],
    )

    sys_inst = build_chat_brain_system_instruction()
    assert len(sys_inst) < 16000
    assert "movable_study_h" in sys_inst
    assert "unhighlighted study blocks" in sys_inst
    assert "Planning preferences:" in ctx
    for token in ("horizon_days", "HABIT", "1.5", "BALANCED", "EVEN_SPREAD", "MODERATE_BREAK"):
        assert token in ctx
    assert "de_cuong_van.pdf" in ctx
    assert "B_UNPIN_1" in ctx and "2/3" in ctx
    wl_line = next(l for l in ctx.splitlines() if l.startswith("Daily workload summary"))
    wl = json.loads(wl_line.split(": ", 1)[1])
    assert wl["Friday"]["movable_study_h"] == 2.0


def test_long_chat_history_40_turns_stays_compact_and_ignores_stale_proposals():
    long_history: List[Dict[str, Any]] = []
    for i in range(1, 21):
        long_history.append(
            {
                "role": "user",
                "text": f"Lượt {i}: Thêm việc cũ số {i} rất dài {'chi tiết ' * 25}",
            }
        )
        long_history.append(
            {
                "role": "assistant",
                "text": (
                    f"Đã xử lý lượt {i}. "
                    f"[Đang đề xuất (Việc cũ {i}): PA1: Sáng T2 08:00-10:00 | PA2: Chiều T2 14:00-16:00]"
                ),
            }
        )
    # Mix a message using `content` key (external caller) at the most recent exchange
    long_history[-2] = {"role": "user", "content": "Mình muốn thêm lịch học Tiếng Anh 19h40 mỗi tối"}
    long_history[-1] = {"role": "assistant", "content": "Bạn học Tiếng Anh lúc 19:40 trong bao lâu?"}

    ctx = build_chat_brain_user_context(
        prompt="Thời gian là 90 phút",
        profile=_profile(),
        tasks_raw=[],
        chat_history=long_history,
    )
    assert "(30 tin nhắn cũ hơn đã được nén)" in ctx
    assert "Lượt 1:" not in ctx
    assert "[Đang đề xuất (Việc cũ" not in ctx
    assert "Thời gian là 90 phút" in ctx
    assert "Bạn học Tiếng Anh lúc 19:40 trong bao lâu?" in ctx
    assert len(ctx) < 7000

    # DeepSeek / OpenAI-compatible path also compresses historical window & bumps max_tokens
    captured: Dict[str, Any] = {}
    llm_providers._provider_settings  # ensure loaded
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("DEEPSEEK_API_KEY", "sk-long-chat-test")
        mp.setenv("DEEPSEEK_BASE_URL", "https://example.invalid/v1")
        mp.setenv("DEEPSEEK_MODEL", "deepseek-chat")

        def fake_post(url, json=None, headers=None, timeout=None):
            captured["body"] = json
            return SimpleNamespace(
                status_code=200,
                text="ok",
                json=lambda: {
                    "choices": [
                        {
                            "message": {
                                "content": '{"thinking_summary_vi":"Bổ sung 90p","action":"ADD_FIXED_EVENT","reply_vi":"OK"}'
                            }
                        }
                    ]
                },
            )

        out = llm_providers.plan_with_openai_compatible(
            "deepseek",
            system_instruction="sys",
            user_context=ctx,
            prompt="Thời gian là 90 phút",
            workspace_id="ws_long",
            parse_fn=chat_brain._parse_plan_from_text,
            chat_history=long_history,
            http_post=fake_post,
        )
    assert out is not None
    msgs = captured["body"]["messages"]
    assert captured["body"]["max_tokens"] >= 3072
    # At most system + 4 history msgs (+ optional bridge) + 1 final user_ctx <= 7 entries
    assert len(msgs) <= 7
    assert "[Đang đề xuất (Việc cũ" not in json.dumps(msgs[:-1], ensure_ascii=False)


def test_def5_advisory_guard_handles_multiday_comparison_sentence():
    prof = _profile(now="2026-12-04T09:00:00+07:00")  # Friday 09:00
    msg = (
        "Bạn có thể cân nhắc Phương án 1 vào Thứ Sáu 17:00-20:00 "
        "hoặc Phương án 2 vào Thứ Bảy 08:00-11:00 để học hiệu quả hơn."
    )
    guarded, chips = brain_executor.guard_advisory_reply_times(
        msg, prof, [], now_day="Friday", blocks_raw=[]
    )
    assert guarded == msg
    assert chips == []


# ---------------------------------------------------------------------------
# 3. UI Button Rendering, Busy Guards, and Long-Chat JS Wiring (via Node.js)
# ---------------------------------------------------------------------------


def test_ui_chat_buttons_guards_and_deferred_sync_via_node():
    js_test = r"""
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const uiDir = process.env.UI_DIR;
globalThis.localStorage = { getItem: () => null, setItem() {}, removeItem() {} };
const stateMod = await import("file:///" + path.join(uiDir, "js/state.js").replace(/\\/g, "/"));
const chatMod = await import("file:///" + path.join(uiDir, "js/chat-assistant.js").replace(/\\/g, "/"));
const { state } = stateMod;

// Build a lightweight interactive DOM stub to test real rendered HTML & event listeners
class MiniEl {
  constructor(attrs = {}, text = "") {
    this.attrs = attrs;
    this.textContent = text;
    this.value = attrs.value || "";
    this.checked = "checked" in attrs;
    this.disabled = "disabled" in attrs;
    this.style = {};
    this.scrollTop = 0;
    this.scrollHeight = 100;
    this.clientHeight = 100;
    this.listeners = {};
    this.classList = { add() {}, remove() {} };
  }
  getAttribute(k) { return this.attrs[k] ?? null; }
  addEventListener(ev, fn) { (this.listeners[ev] ||= []).push(fn); }
  click() { (this.listeners.click || []).forEach((fn) => fn({ preventDefault() {} })); }
  focus() {}
  setSelectionRange() {}
}

function parseTagAttrs(attrStr) {
  const attrs = {};
  const re = /([a-zA-Z0-9_-]+)(?:="([^"]*)")?/g;
  let m;
  while ((m = re.exec(attrStr)) !== null) {
    if (m[1]) attrs[m[1]] = m[2] ?? "";
  }
  return attrs;
}

class MiniContainer {
  constructor(id) { this.id = id; this._html = ""; this.elements = []; }
  set innerHTML(html) {
    this._html = html;
    this.elements = [];
    const btnRe = /<(button|input|textarea|form)\b([^>]*)>([\s\S]*?)<\/\1>|<(input)\b([^>]*?)\/?>/gi;
    let m;
    while ((m = btnRe.exec(html)) !== null) {
      const tag = (m[1] || m[4] || "").toLowerCase();
      const attrStr = m[2] || m[5] || "";
      const inner = (m[3] || "").replace(/<[^>]+>/g, "").trim();
      this.elements.push(new MiniEl({ ...parseTagAttrs(attrStr), _tag: tag }, inner));
    }
  }
  get innerHTML() { return this._html; }
  _match(el, sel) {
    if (sel.startsWith("#")) return el.attrs.id === sel.slice(1);
    const am = sel.match(/^\[([^=\]]+)(?:="([^"]*)")?\]$/);
    if (am) {
      if (!(am[1] in el.attrs)) return false;
      return am[2] === undefined ? true : el.attrs[am[1]] === am[2];
    }
    return false;
  }
  querySelector(sel) { return this.elements.find((e) => this._match(e, sel)) || null; }
  querySelectorAll(sel) { return this.elements.filter((e) => this._match(e, sel)); }
}

const mainEl = new MiniContainer("viewChat");
const copilotEl = new MiniContainer("calendarCopilotDrawer");
globalThis.document = {
  activeElement: null,
  getElementById(id) {
    if (id === "viewChat") return mainEl;
    if (id === "calendarCopilotDrawer") return copilotEl;
    return null;
  },
};

state.activeView = "chat";
state.chatBusy = false;
state.chatMessages = [
  {
    id: "m_super",
    role: "assistant",
    text: "Đề xuất cũ",
    proposalBundle: { status: "SUPERSEDED", options: [{ option_id: "O_OLD", option_number: 1 }] },
    postActions: [{ action: "OPEN_CALENDAR", label: "🗓️ Kiểm tra lịch trình" }],
  },
  {
    id: "m_acc",
    role: "assistant",
    text: "Đã chọn",
    proposalBundle: { status: "ACCEPTED", acceptedLabel: "PA1", options: [{ option_id: "O_ACC", option_number: 1 }] },
  },
  {
    id: "m_pend",
    role: "assistant",
    text: "Chọn phương án mới",
    quickChips: [{ label: "⏱ Đổi sang T5", prompt: "Đổi sang Thứ 5", is_conflict_fix: true }],
    proposalBundle: {
      status: "PENDING",
      options: [
        { option_id: "OPT_1", option_number: 1, diff_tag_vi: "Thứ 5 08:00-10:00" },
        { option_id: "OPT_2", option_number: 2, diff_tag_vi: "Thứ 6 14:00-16:00" },
      ],
    },
    attachmentPlan: {
      ok: true,
      filename: "lab.pdf",
      subtasks: [{ title: "Bước 1", estimated_min: 60, cognitive_load: 2 }],
    },
  },
];

const calls = [];
const cbs = {
  onSendChatPrompt: (p, m, a, ch, meta) => calls.push(["send", p, meta?.isConflictFix]),
  onPreviewChatOption: (m, o) => calls.push(["preview", m, o]),
  onAcceptChatOption: (m, o) => calls.push(["accept", m, o.option_id]),
  onRegenerateChatOptions: (m) => calls.push(["regen", m]),
  onOpenManualWorkbench: (m) => calls.push(["wb", m]),
  onOpenCalendarView: () => calls.push(["cal"]),
  onUndo: () => calls.push(["undo"]),
  onCommitAttachmentSubtasks: (pl) => calls.push(["doc", pl.subtasks.length]),
};

chatMod.renderChatWorkspaces(cbs);
// Superseded card MUST still expose its postActions button!
assert.ok(mainEl.querySelector('[data-chat-post-action="OPEN_CALENDAR"]'));

// Click every active button cleanly when chatBusy === false
mainEl.querySelector('[data-chat-post-action="OPEN_CALENDAR"]').click();
mainEl.querySelector('[data-undo-accepted-option]').click();
mainEl.querySelector('[data-preview-opt-id="OPT_1"]').click();
mainEl.querySelector('[data-accept-opt-id="OPT_2"]').click();
mainEl.querySelector('[data-regen-options-msg="m_pend"]').click();
mainEl.querySelector('[data-open-workbench-msg="m_pend"]').click();
mainEl.querySelector('[data-chat-chip-prompt="Đổi sang Thứ 5"]').click();
await mainEl.querySelector('[data-commit-doc-plan="m_pend"]').click();

assert.deepEqual(calls, [
  ["cal"],
  ["undo"],
  ["preview", "m_pend", "OPT_1"],
  ["accept", "m_pend", "OPT_2"],
  ["regen", "m_pend"],
  ["wb", "m_pend"],
  ["send", "Đổi sang Thứ 5", true],
  ["doc", 1],
]);

// When chatBusy === true, interactive buttons are disabled AND clicks are ignored
calls.length = 0;
state.chatBusy = true;
chatMod.renderChatWorkspaces(cbs);
const acceptBtnBusy = mainEl.querySelector('[data-accept-opt-id="OPT_1"]');
assert.equal(acceptBtnBusy.disabled, true);
acceptBtnBusy.click();
mainEl.querySelector('[data-undo-accepted-option]').click();
mainEl.querySelector('[data-chat-chip-prompt="Đổi sang Thứ 5"]').click();
mainEl.querySelector('[data-regen-options-msg="m_pend"]').click();
assert.equal(calls.length, 0);

// Static checks on app.js & chat-options-workbench.js wiring
const appSrc = fs.readFileSync(path.join(uiDir, "app.js"), "utf8");
assert.ok(appSrc.includes('bStatus === "PENDING"'), "Long chat history must not label superseded options as PENDING");
assert.ok(appSrc.includes("syncDeferredUnplacedFromResponse(bundle, prevFixedIds, prevTaskIds)"));
assert.ok(appSrc.includes("syncDeferredUnplacedFromResponse(msg.proposalBundle, prevFixedIds, prevTaskIds)"));
assert.ok(appSrc.includes("originMsg.conflictResolved = true"));
console.log("UI_NODE_CHECKS_OK");
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", js_test],
        env={**os.environ, "UI_DIR": str(UI_DIR)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"Node UI verification failed:\nSTDOUT:{proc.stdout}\nSTDERR:{proc.stderr}"
    assert "UI_NODE_CHECKS_OK" in proc.stdout


def test_weekly_biorhythm_review_demotes_old_peak_and_shifts_heavy_tasks():
    from datetime import datetime, timedelta
    from smartschedule.api.biorhythm_advisor import evaluate_weekly_biorhythm_review
    from smartschedule.core.controller import ScheduleController
    from smartschedule.core.models import CommitmentsProfile, Task

    now = datetime.now()
    monday = (now - timedelta(days=now.weekday())).strftime("%Y-%m-%d")
    dl = (now + timedelta(days=4)).replace(hour=23, minute=0, second=0, microsecond=0).isoformat(timespec="seconds")

    comm_morning = {
        "week_start_date": monday,
        "sleep_schedule": {"daily_start_time": "23:30", "daily_end_time": "06:30", "is_hard_lock": True},
        "focus_preference": "MORNING",
        "energy_profile": {
            "focus_preference": "MORNING",
            "morning_level": 3,
            "afternoon_level": 2,
            "evening_level": 1,
            "night_level": 1,
        },
    }
    wr = evaluate_weekly_biorhythm_review(
        {
            "workspace_id": "test_ws",
            "commitments": comm_morning,
            "feelings": {
                "f1_best_window": "EVENING",
                "f2_density_feel": "OK",
                "f3_session_feel": "OK",
                "f4_buffer_feel": "OK",
            },
            "incomplete_past_logs": [],
            "completed_history": [],
        }
    )
    upd = wr["updated_commitments"]
    assert upd["focus_preference"] == "EVENING"
    assert upd["energy_profile"]["evening_level"] == 3
    assert upd["energy_profile"]["morning_level"] < 3

    prof = CommitmentsProfile.model_validate(upd)
    tasks = [
        Task(task_id="T_HEAVY", title="Giải tích nặng", duration_min=90, deadline_iso=dl, priority=5, cognitive_load=3, can_split=True),
        Task(task_id="T_LIGHT", title="Đọc nhẹ", duration_min=45, deadline_iso=dl, priority=2, cognitive_load=1, can_split=True),
    ]
    out = ScheduleController.solve_schedule(prof, tasks, algorithm="SCORED_GREEDY")[0]
    heavy_blocks = [b for b in out.blocks if b.task_id == "T_HEAVY"]
    assert heavy_blocks, "Heavy task must be placed after weekly biorhythm shift"
    assert any(int(b.start_time.split(":")[0]) >= 18 for b in heavy_blocks), f"Expected Evening slot, got {heavy_blocks}"


def test_ask_clarification_with_profile_update_promotes_to_update_profile():
    from smartschedule.nlp.chat_brain import BrainProfileSpec

    res = _run_plan(
        ChatBrainPlan(
            action="ASK_CLARIFICATION",
            reply_vi="Đã cập nhật nhịp sinh học cú đêm và sắp xếp lại các việc linh hoạt.",
            profile_update=BrainProfileSpec(focus_preference="EVENING", evening_level=3, morning_level=1),
        ),
        prompt="Đổi nhịp sinh học của mình sang cú đêm và xếp lại lịch",
    )
    assert res["status"] == "APPLIED"
    assert res["updated_commitments"]["focus_preference"] == "EVENING"
    assert res["updated_commitments"]["energy_profile"]["evening_level"] == 3


