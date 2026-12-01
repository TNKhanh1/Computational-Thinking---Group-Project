"""
Scheduling-rule ownership & multi-provider LLM suite (`tests/logical/test_llm_rules_and_providers.py`).

Part A (RULE-*): whatever an LLM returns, the final schedule obeys the algorithm's hard rules
    (no overlap with sleep / meals / classes / other blocks, never after the deadline, never before
    `now` or `start_after`). Includes hand-written adversarial plans + a seeded fuzz of random plans.
Part B (FL-*): Gemini model-selection fixes that stop the app from drifting onto `-lite`.
Part C (PROV-*): OpenAI-compatible fallback providers (DeepSeek, generic) behind the same gatekeeper.
"""

from __future__ import annotations

import functools
import json
import random
import time
from types import SimpleNamespace
from typing import Any, Dict, List, Optional

import pytest
from fastapi.testclient import TestClient

from smartschedule.api.app import app
from smartschedule.api.chat.brain_executor import execute_brain_plan, guard_advisory_reply_times
from smartschedule.api.chat.handlers import (
    _build_past_time_clarification,
    _finalize_solve_and_package,
    process_chat_turn,
)
from smartschedule.core.grid_manager import TimeGridManager
from smartschedule.core.models import CommitmentsProfile, FixedEvent, SleepSchedule, Task
from smartschedule.core.solvers.base_solver import BaseScheduler
from smartschedule.nlp import chat_brain, llm_providers, llm_rate_guard
from smartschedule.nlp.chat_brain import (
    BrainFixedEventSpec,
    BrainQuickChip,
    BrainTaskSpec,
    BrainTaskUpdateSpec,
    ChatBrainPlan,
)
from smartschedule.nlp.llm_rate_guard import (
    GeminiRateGuard,
    get_rate_guard,
    is_daily_quota_error,
    seconds_until_daily_quota_reset,
)

_WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
_PROVIDER_ENV = (
    "GEMINI_API_KEY",
    "GEMINI_MODEL",
    "LLM_PROVIDER",
    "DEEPSEEK_API_KEY",
    "DEEPSEEK_MODEL",
    "DEEPSEEK_BASE_URL",
    "LLM_FALLBACK_API_KEY",
    "LLM_FALLBACK_BASE_URL",
    "LLM_FALLBACK_MODEL",
    "LLM_PROVIDER_ORDER",
    "GEMINI_THINKING_LEVEL",
    "GEMINI_TIMEOUT_SEC",
)


@pytest.fixture(autouse=True)
def _isolate(monkeypatch: pytest.MonkeyPatch):
    for name in _PROVIDER_ENV:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(chat_brain, "_load_local_env", lambda: None)
    get_rate_guard().reset_all()
    chat_brain._BRAIN_CLIENT_CACHE.clear()
    chat_brain._UNAVAILABLE_BRAIN_MODELS.clear()
    chat_brain._NO_THINKING_CONFIG_MODELS.clear()
    yield
    get_rate_guard().reset_all()
    chat_brain._BRAIN_CLIENT_CACHE.clear()
    chat_brain._UNAVAILABLE_BRAIN_MODELS.clear()
    chat_brain._NO_THINKING_CONFIG_MODELS.clear()


def _profile(now: str = "2026-11-02T08:00:00+07:00") -> CommitmentsProfile:
    return CommitmentsProfile(
        student_id="RULE_OWNERSHIP_TEST",
        planning_week_start="2026-11-02T00:00:00+07:00",
        now=now,
        sleep_schedule=SleepSchedule(daily_start_time="23:30", daily_end_time="06:30", is_hard_lock=True),
        fixed_events=[
            FixedEvent(event_id="MEAL_LUNCH", title="Ăn trưa", day_of_week="ALL", start_time="12:00", end_time="12:45", category="MEAL"),
            FixedEvent(event_id="MEAL_DINNER", title="Ăn tối", day_of_week="ALL", start_time="18:30", end_time="19:15", category="MEAL"),
            FixedEvent(event_id="CLASS_DSA", title="Lý thuyết DSA", day_of_week="Monday", start_time="09:00", end_time="11:00", category="ACADEMIC_CLASS"),
            FixedEvent(event_id="CLASS_OOP", title="OOP", day_of_week="Wednesday", start_time="13:30", end_time="16:30", category="ACADEMIC_CLASS"),
        ],
        horizon_days=7,
    )


def _exec(plan: ChatBrainPlan, *, prompt: str, tasks_raw: Optional[list] = None, profile: Optional[CommitmentsProfile] = None):
    prof = profile or _profile()
    t0 = time.perf_counter()
    finalize = functools.partial(
        _finalize_solve_and_package, algorithm="SCORED_GREEDY", workspace_id="rule_ws", auto_save=False, t0=t0
    )
    return execute_brain_plan(
        plan=plan,
        meta={"model_used": "gemini-3.5-flash", "parse_ms": 50.0},
        profile=prof,
        tasks_raw=list(tasks_raw or []),
        pinned_raw=[],
        completed_blocks={},
        algorithm="SCORED_GREEDY",
        workspace_id="rule_ws",
        auto_save=False,
        now_day="Monday",
        t0=t0,
        last_task_id=None,
        finalize_fn=finalize,
        past_time_checker=_build_past_time_clarification,
        disruption_handler=None,
        payload={"prompt": prompt},
    )


def _assert_schedule_obeys_rules(res: Optional[Dict[str, Any]]) -> int:
    """Verify hard rules on the solver output against an independently rebuilt grid. Returns #blocks."""
    assert res is not None
    sched = res.get("schedule")
    if not sched:
        return 0
    prof = CommitmentsProfile.model_validate(res["updated_commitments"])
    horizon = max(7, int(prof.horizon_days or 7))
    gm = TimeGridManager(total_slots=horizon * 96)
    gm.initialize_from_profile(prof)  # SLEEP (H2) + fixed events: meals / classes (H1)
    now_slot = BaseScheduler.resolve_now_slot(prof)
    week = prof.planning_week_start
    tasks = {t["task_id"]: Task.model_validate(t) for t in res.get("updated_tasks") or []}
    owner: Dict[int, str] = {}
    blocks = sched.get("blocks") or []
    for b in blocks:
        if b.get("state") == "DONE":
            continue
        s, e = int(b["start_slot"]), int(b["end_slot"])
        assert e > s, b
        assert s >= now_slot, f"block before now: {b['title']} {b['day']} {b['start_time']}"
        for slot in range(s, e):
            assert gm.grid[slot] == gm.STATE_FREE, (
                f"{b['title']} {b['day']} {b['start_time']}–{b['end_time']} overlaps {gm.grid[slot]}"
            )
            assert slot not in owner, f"{b['title']} overlaps block of {owner.get(slot)}"
            owner[slot] = b["task_id"]
        task = tasks.get(b["task_id"])
        if task is not None:
            d_slot = task.resolve_deadline_slot(week_start_iso=week)
            if d_slot is not None:
                assert e <= d_slot, f"{b['title']} ends after deadline"
            sa_slot = task.resolve_start_after_slot(week_start_iso=week)
            if sa_slot is not None:
                assert s >= sa_slot, f"{b['title']} starts before start_after"
    return len(blocks)


# --------------------------------------------------------------------------------------------
# Part A — hard rules belong to the algorithm, not to the LLM
# --------------------------------------------------------------------------------------------

_ADVERSARIAL_CASES = [
    # (prompt, plan) — each plan is something a hallucinating / careless LLM could return
    (
        "Thêm việc ôn Giải tích 2 tiếng trước thứ 4",  # no clock -> AI-invented 02:00 must be ignored (DEF-1)
        ChatBrainPlan(action="ADD_TASKS", reply_vi="Đã xếp lúc 02:00–04:00 nhé!", tasks_to_add=[
            BrainTaskSpec(title="Ôn Giải tích", duration_min=120, deadline_day="Wednesday", start_time="02:00", end_time="04:00")]),
    ),
    (
        "Học nhóm từ 12h đến 13h hôm nay",  # explicit window over lunch -> blocked (DEF-2)
        ChatBrainPlan(action="ADD_TASKS", reply_vi="Ok!", tasks_to_add=[
            BrainTaskSpec(title="Học nhóm", duration_min=60, deadline_day="Monday", start_time="12:00", end_time="13:00")]),
    ),
    (
        "Code đồ án từ 23h đến 1h sáng",  # overnight window into sleep -> blocked (DEF-2 overnight)
        ChatBrainPlan(action="ADD_TASKS", reply_vi="Đã xếp!", tasks_to_add=[
            BrainTaskSpec(title="Code đồ án", duration_min=120, deadline_day="Monday", start_time="23:00", end_time="01:00")]),
    ),
    (
        "Ôn thi 5 tiếng trước 10h sáng nay",  # impossible: 2h until deadline, class 9-11 -> unplaced, never forced
        ChatBrainPlan(action="ADD_TASKS", reply_vi="Đã xếp đủ 5 tiếng!", tasks_to_add=[
            BrainTaskSpec(title="Ôn thi", duration_min=300, deadline_day="Monday", deadline_time="10:00")]),
    ),
    (
        "Thêm lịch gym 12h15 đến 13h mỗi ngày",  # fixed event over lunch -> blocked
        ChatBrainPlan(action="ADD_FIXED_EVENT", reply_vi="Đã thêm gym!", fixed_event_to_add=BrainFixedEventSpec(
            title="Gym", day_of_week=["ALL"], start_time="12:15", end_time="13:00", category="WORK")),
    ),
    (
        "Làm 3 bài lab, mỗi bài 4 tiếng, hạn tối thứ 3",  # overload -> some unplaced, none squeezed into sleep
        ChatBrainPlan(action="ADD_TASKS", reply_vi="Xong!", tasks_to_add=[
            BrainTaskSpec(title=f"Lab {i}", duration_min=240, deadline_day="Tuesday", deadline_time="21:00", cognitive_load=3)
            for i in range(1, 4)]),
    ),
    (
        "Đọc tài liệu 90 phút, hạn hôm qua",  # deadline already passed (07:00 < now 08:00)
        ChatBrainPlan(action="ADD_TASKS", reply_vi="Đã xếp!", tasks_to_add=[
            BrainTaskSpec(title="Đọc tài liệu", duration_min=90, deadline_day="Monday", deadline_time="07:00")]),
    ),
]


@pytest.mark.parametrize("prompt,plan", _ADVERSARIAL_CASES, ids=[c[0][:28] for c in _ADVERSARIAL_CASES])
def test_rule_adversarial_llm_plans_never_break_hard_constraints(prompt: str, plan: ChatBrainPlan):
    res = _exec(plan, prompt=prompt)
    _assert_schedule_obeys_rules(res)
    # A time the LLM claimed in reply_vi but the solver did not produce is never shown as fact (DEF-3)
    if res.get("status") == "APPLIED":
        assert "02:00–04:00" not in res["reply_vi"]


def test_rule_overnight_window_into_sleep_is_explained_not_silently_moved():
    plan = ChatBrainPlan(action="ADD_TASKS", reply_vi="Đã xếp!", tasks_to_add=[
        BrainTaskSpec(title="Code đồ án", duration_min=120, deadline_day="Monday", start_time="23:00", end_time="01:00")])
    res = _exec(plan, prompt="Code đồ án từ 23h đến 1h sáng")
    assert res["status"] == "NEEDS_CLARIFICATION"
    assert res["conflict"] == "DEFINITION_OVERLAP"
    assert "giờ ngủ" in res["reply_vi"]
    assert res["quick_chips"]


def test_rule_update_task_into_sleep_is_rejected():
    existing = [{
        "task_id": "T_ESSAY", "title": "Viết essay", "duration_min": 60,
        "deadline_day": "Thursday", "deadline_time": "23:59", "category": "ASSIGNMENT",
    }]
    plan = ChatBrainPlan(action="UPDATE_TASK", reply_vi="Đã dời!", task_update=BrainTaskUpdateSpec(
        target_task_id="T_ESSAY", new_deadline_day="Tuesday", new_start_time="23:45", new_end_time="00:45"))
    res = _exec(plan, prompt="Dời viết essay sang 23h45 đến 0h45 thứ 3", tasks_raw=existing)
    _assert_schedule_obeys_rules(res)
    assert res["status"] != "APPLIED" or all(
        b["start_time"] != "23:45" for b in (res.get("schedule") or {}).get("blocks", [])
    )


def test_rule_fuzz_random_llm_plans_seeded():
    rng = random.Random(20261130)
    clock = [f"{h:02d}:{m:02d}" for h in range(0, 24) for m in (0, 30)]
    applied = 0
    for i in range(60):
        n_tasks = rng.randint(1, 3)
        specs = []
        for j in range(n_tasks):
            st = rng.choice(clock) if rng.random() < 0.5 else None
            en = rng.choice(clock) if st else None
            specs.append(BrainTaskSpec(
                title=f"Fuzz {i}-{j}",
                duration_min=rng.choice([15, 30, 45, 60, 90, 120, 180, 240, 360]),
                deadline_day=rng.choice(_WEEKDAYS),
                deadline_time=rng.choice(clock + ["23:59"]),
                start_time=st,
                end_time=en,
                start_after_day=rng.choice([None, *_WEEKDAYS]),
                start_after_time=rng.choice([None, "07:00", "13:00", "19:00"]),
                cognitive_load=rng.randint(1, 3),
                is_splittable=rng.choice([None, True, False]),
                preferred_window=rng.choice([None, "MORNING", "AFTERNOON", "EVENING", "ANYTIME"]),
            ))
        # half the prompts carry explicit clocks (DEF-1 keeps AI times), half do not (DEF-1 strips them)
        prompt = f"Thêm {n_tasks} việc từ 10h đến 11h" if i % 2 else f"Thêm {n_tasks} việc tuần này"
        res = _exec(ChatBrainPlan(action="ADD_TASKS", reply_vi="ok", tasks_to_add=specs), prompt=prompt)
        if res is not None and res.get("status") == "APPLIED":
            applied += 1
        _assert_schedule_obeys_rules(res)
    assert applied >= 10  # the fuzz really exercises the solver path, not only rejections


def test_rule_advisory_reply_cannot_recommend_meal_sleep_or_past_slots():
    prof = _profile(now="2026-11-02T14:00:00+07:00")
    # suggestion over lunch tomorrow -> removed + replaced by verified FREE windows
    out, chips = guard_advisory_reply_times(
        "Bạn có thể học Toán từ 12:00 đến 13:00 ngày mai nhé.", prof, [], now_day="Monday"
    )
    assert "12:00–13:00" in out and "Ăn trưa" in out and "⚠️" in out
    assert chips and all("12:" not in c["label"] for c in chips)
    # suggestion inside sleep
    out2, _ = guard_advisory_reply_times("Bạn nên làm bài lúc 00:00–01:00 thứ 3.", prof, [], now_day="Monday")
    assert "giờ ngủ" in out2
    # suggestion already in the past today (now = 14:00)
    out3, _ = guard_advisory_reply_times("Bạn rảnh 10:00–11:00 hôm nay.", prof, [], now_day="Monday")
    assert "đã qua" in out3
    # plain description of the real schedule (no suggestion cue) is untouched
    desc = "Thứ 4 bạn có lớp OOP 13:30–16:30."
    assert guard_advisory_reply_times(desc, prof, [], now_day="Monday") == (desc, [])
    # restating an existing block exactly is fine even with a cue
    blocks = [{"task_id": "T1", "title": "Ôn DSA", "day": "Tuesday", "start_time": "14:00", "end_time": "15:30"}]
    ok_txt = "Bạn nên tập trung Ôn DSA 14:00–15:30 thứ 3 như đã xếp."
    assert guard_advisory_reply_times(ok_txt, prof, [], now_day="Monday", blocks_raw=blocks)[0] == ok_txt
    # a valid free suggestion is untouched
    good = "Bạn có thể học 15:00–16:00 hôm nay."
    assert guard_advisory_reply_times(good, prof, [], now_day="Monday")[0] == good


def test_rule_query_reply_is_guarded_end_to_end():
    plan = ChatBrainPlan(
        action="QUERY_OR_CHAT",
        reply_vi="Hôm nay bạn rảnh 12:00–13:00, có thể học thêm Tiếng Anh.",
        quick_chips=[BrainQuickChip(label="🌙 00:00–01:00", prompt="Học 0h đến 1h thứ 3")],
    )
    res = _exec(plan, prompt="Hôm nay mình rảnh lúc nào?")
    assert res["status"] == "ANSWERED"
    assert "Ăn trưa" in res["reply_vi"]
    assert all("00:00" not in c["label"] for c in res["quick_chips"])


def test_rule_quick_add_ai_deadline_without_capacity_falls_back():
    from smartschedule.nlp.task_suggester import (
        TaskOptionSuggestion,
        _build_heuristic_options,
        _compute_upcoming_free_days,
        _sanitize_gemini_options,
    )

    prof = _profile(now="2026-11-02T20:00:00+07:00")  # 20:00 -> only ~3.5h left before sleep today
    days, _, now_dt, _ = _compute_upcoming_free_days(prof, None, None)
    fallback = _build_heuristic_options(title="Đồ án", duration_min=None, deadline_date=None, deadline_time=None, days=days)
    today_iso = days[0]["date_iso"]
    assert days[0]["free_min"] < 360
    greedy = TaskOptionSuggestion(
        label="Gấp", title="Đồ án", duration_min=360, deadline_date=today_iso, deadline_time="23:00",
        priority=5, category="PROJECT", cognitive_load=3, preferred_window="ANYTIME", reason_vi="x",
    )
    ok_opt = greedy.model_copy(update={"duration_min": 60})
    out = _sanitize_gemini_options(
        [greedy, ok_opt], user_title="", user_duration=None, user_deadline_date=None, user_deadline_time=None,
        days=days, now_dt=now_dt, fallback_options=fallback,
    )
    # 6h before 23:00 tonight is impossible -> deterministic fallback deadline
    assert (out[0].deadline_date, out[0].deadline_time) == (fallback[0].deadline_date, fallback[0].deadline_time)
    # 1h tonight fits -> AI deadline kept
    assert (out[1].deadline_date, out[1].deadline_time) == (today_iso, "23:00")


# --------------------------------------------------------------------------------------------
# Part B — why Gemini kept switching to flash-lite (FL-1..FL-4)
# --------------------------------------------------------------------------------------------

class _FakeGeminiModels:
    def __init__(self, behaviour):
        self.behaviour = behaviour
        self.calls: List[Dict[str, Any]] = []

    def list(self):
        return [
            SimpleNamespace(name="models/gemini-3.5-flash", supported_actions=["generateContent"]),
            SimpleNamespace(name="models/gemini-3.5-flash-lite", supported_actions=["generateContent"]),
        ]

    def generate_content(self, *, model, contents, config):
        self.calls.append({"model": model, "config": config})
        return self.behaviour(model, config, len(self.calls))


def _install_fake_gemini(monkeypatch, behaviour, key="AIzaSyFlashLiteDriftKey01"):
    fake = _FakeGeminiModels(behaviour)
    monkeypatch.setenv("ENABLE_CHAT_BRAIN_IN_TESTS", "1")
    monkeypatch.setenv("TEST_LIVE_MODEL_DISCOVERY", "1")
    monkeypatch.setenv("GEMINI_API_KEY", key)
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.5-flash")
    monkeypatch.setattr(chat_brain, "genai", SimpleNamespace(Client=lambda **kw: SimpleNamespace(models=fake)))
    return fake


def _turn(prompt: str = "Hôm nay có lịch gì?"):
    return process_chat_turn({"prompt": prompt, "commitments": _profile().model_dump(mode="json"), "tasks": [], "auto_save": False})


def test_fl1_full_flash_gets_low_thinking_and_longer_timeout_lite_gets_neither():
    full = chat_brain.build_model_request_overrides("gemini-3.5-flash")
    lite = chat_brain.build_model_request_overrides("gemini-3.5-flash-lite")
    assert str(getattr(full["thinking_config"], "thinking_level", "")).upper().endswith("LOW")
    assert full["http_options"].timeout == 20000
    assert full["http_options"].retry_options.attempts == 1
    assert "thinking_config" not in lite
    assert lite["http_options"].timeout == 12000


def test_fl1_thinking_rejection_retries_same_model_once_without_it(monkeypatch):
    def behaviour(model, config, n):
        if getattr(config, "thinking_config", None) is not None:
            raise RuntimeError("400 INVALID_ARGUMENT: thinking_level is not supported for this model")
        return SimpleNamespace(parsed=ChatBrainPlan(action="QUERY_OR_CHAT", reply_vi="Chào bạn"))

    fake = _install_fake_gemini(monkeypatch, behaviour)
    res = _turn()
    assert res["chat_engine"]["model"] == "gemini-3.5-flash"  # stayed on full Flash
    assert [c["model"] for c in fake.calls] == ["gemini-3.5-flash", "gemini-3.5-flash"]
    assert "gemini-3.5-flash" in chat_brain._NO_THINKING_CONFIG_MODELS


def test_fl2_one_timeout_cools_flash_30s_not_5min_and_flash_returns(monkeypatch):
    clock = {"t": 1000.0}
    monkeypatch.setattr(llm_rate_guard.time, "monotonic", lambda: clock["t"])

    class ReadTimeout(Exception):
        pass

    def behaviour(model, config, n):
        if model == "gemini-3.5-flash" and n == 1:
            raise ReadTimeout("The read operation timed out")
        return SimpleNamespace(parsed=ChatBrainPlan(action="QUERY_OR_CHAT", reply_vi="ok"))

    fake = _install_fake_gemini(monkeypatch, behaviour)
    r1 = _turn("câu 1")
    assert r1["chat_engine"]["error_code"] == "MODEL_BUSY"
    clock["t"] += 2.0
    r2 = _turn("câu 2")
    assert r2["chat_engine"]["model"] == "gemini-3.5-flash-lite"  # brief failover
    clock["t"] += 35.0  # old rule: flash parked >= 300s; new rule: 30s on first failure
    r3 = _turn("câu 3")
    assert r3["chat_engine"]["model"] == "gemini-3.5-flash"
    assert [c["model"] for c in fake.calls] == ["gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-3.5-flash"]


def test_fl2_daily_quota_cools_until_reset_and_repeated_busy_backs_off():
    msg = "429 RESOURCE_EXHAUSTED quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier"
    assert is_daily_quota_error(msg)
    assert not is_daily_quota_error("429 RESOURCE_EXHAUSTED retryDelay: 25s")
    g = GeminiRateGuard()
    fp = "gemini:fl2"
    g.set_cached_models(fp, ["gemini-3.5-flash", "gemini-3.5-flash-lite"])
    now = time.monotonic()
    g.record_rate_or_server_failure(fp, "gemini-3.5-flash", "QUOTA_EXCEEDED", "q", msg)
    cd = g._buckets[fp].model_cooldowns["gemini-3.5-flash"] - now
    assert abs(cd - seconds_until_daily_quota_reset()) < 5.0
    # per-minute 429 honours retryDelay (25s), not the old 300s floor
    g.record_rate_or_server_failure(fp, "gemini-3.5-flash-lite", "QUOTA_EXCEEDED", "q", "429 retryDelay: 25s")
    cd_lite = g._buckets[fp].model_cooldowns["gemini-3.5-flash-lite"] - time.monotonic()
    assert 20.0 <= cd_lite <= 26.0


def test_fl3_config_endpoint_never_persists_temporary_lite_fallback(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("GEMINI_MODEL=gemini-3.5-flash\nGEMINI_API_KEY=\n", encoding="utf-8")
    monkeypatch.setattr(chat_brain, "_ENV_TARGET_PATH", env_file)
    monkeypatch.setattr(
        "smartschedule.api.app.verify_gemini_api_key",
        lambda key: {"key_valid": True, "model": "gemini-3.5-flash-lite", "fallback": True, "error_code": None, "error_vi": None},
    )
    client = TestClient(app)
    res = client.post("/api/chat/config", json={"gemini_api_key": "AIzaSyFl3PersistKey000"})
    assert res.status_code == 200 and res.json()["saved"] is True
    content = env_file.read_text(encoding="utf-8")
    assert "GEMINI_MODEL=gemini-3.5-flash\n" in content
    assert "flash-lite" not in content


# --------------------------------------------------------------------------------------------
# Part C — OpenAI-compatible fallback providers (DeepSeek, generic)
# --------------------------------------------------------------------------------------------

class _FakeHttpResp:
    def __init__(self, status: int, payload: Optional[dict] = None, text: str = ""):
        self.status_code = status
        self._payload = payload
        self.text = text or json.dumps(payload or {})

    def json(self):
        return self._payload


def _chat_completion(plan_dict: dict) -> dict:
    return {"choices": [{"message": {"role": "assistant", "content": json.dumps(plan_dict, ensure_ascii=False)}}]}


def test_prov1_deepseek_takes_over_after_gemini_429_and_still_obeys_rules(monkeypatch):
    sent: List[Dict[str, Any]] = []

    def gemini_behaviour(model, config, n):
        raise RuntimeError("429 RESOURCE_EXHAUSTED retryDelay: 30s")

    _install_fake_gemini(monkeypatch, gemini_behaviour)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test-deepseek-000000")

    def fake_post(url, json=None, headers=None, timeout=None):
        sent.append({"url": url, "json": json, "headers": headers})
        # DeepSeek "suggests" a slot over lunch; executor/solver must still decide placement
        return _FakeHttpResp(200, _chat_completion({
            "action": "ADD_TASKS",
            "reply_vi": "Mình xếp Ôn Hóa lúc 12:00–13:00.",
            "tasks_to_add": [{"title": "Ôn Hóa", "duration_min": 60, "deadline_day": "Tuesday", "start_time": "12:00", "end_time": "13:00"}],
        }))

    import httpx

    monkeypatch.setattr(httpx, "post", fake_post)
    res = _turn("Thêm việc ôn Hóa 1 tiếng trước thứ 3")
    assert len(sent) == 1
    assert sent[0]["url"] == "https://api.deepseek.com/chat/completions"
    assert sent[0]["json"]["response_format"] == {"type": "json_object"}
    assert sent[0]["json"]["model"] == "deepseek-chat"
    assert res["chat_engine"]["provider"] == "deepseek"
    assert res["chat_engine"]["mode"] == "gemini"  # existing UI tag shows "✨ <model>", no UI change
    assert res["chat_engine"]["model"] == "deepseek-chat"
    assert "sk-test-deepseek" not in json.dumps(res, ensure_ascii=False)
    _assert_schedule_obeys_rules(res)
    for b in (res.get("schedule") or {}).get("blocks", []):
        assert not (b["day"] == "Tuesday" and b["start_time"] == "12:00")


def test_prov2_order_invalid_json_and_bad_key_degrade_safely(monkeypatch):
    monkeypatch.setenv("ENABLE_CHAT_BRAIN_IN_TESTS", "1")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(chat_brain, "_load_local_env", lambda: None)
    monkeypatch.setenv("LLM_PROVIDER_ORDER", "deepseek,gemini")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test-deepseek-111111")
    assert llm_providers.resolve_provider_order() == ["deepseek", "gemini"]
    assert llm_providers.configured_fallback_providers() == ["deepseek"]

    import httpx

    responses = [_FakeHttpResp(200, {"choices": [{"message": {"content": "not json at all"}}]}),
                 _FakeHttpResp(401, text='{"error":"invalid api key"}')]
    monkeypatch.setattr(httpx, "post", lambda *a, **k: responses.pop(0))

    r1 = _turn("Thêm việc đọc sách 30 phút trước thứ 6")
    assert r1["chat_engine"]["mode"] == "offline"
    assert r1["chat_engine"]["error_code"] == "API_ERROR"
    _assert_schedule_obeys_rules(r1)
    r2 = _turn("Thêm việc viết báo cáo 45 phút trước thứ 5")
    assert r2["chat_engine"]["error_code"] == "INVALID_API_KEY"
    _assert_schedule_obeys_rules(r2)


def test_prov3_generic_openai_compatible_endpoint(monkeypatch):
    monkeypatch.setenv("LLM_FALLBACK_API_KEY", "gsk-test")
    monkeypatch.setenv("LLM_FALLBACK_BASE_URL", "https://example.invalid/openai/v1/")
    monkeypatch.setenv("LLM_FALLBACK_MODEL", "some-open-model")
    assert llm_providers.is_provider_configured("openai_compat")
    seen = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        seen["url"] = url
        return _FakeHttpResp(200, _chat_completion({"action": "QUERY_OR_CHAT", "reply_vi": "Chào bạn"}))

    out = llm_providers.plan_with_openai_compatible(
        "openai_compat",
        system_instruction="sys",
        user_context="ctx",
        prompt="hi",
        workspace_id="w",
        parse_fn=chat_brain._parse_plan_from_text,
        http_post=fake_post,
    )
    assert out is not None and out[0].action == "QUERY_OR_CHAT"
    assert out[1]["provider"] == "openai_compat" and out[1]["model_used"] == "some-open-model"
    assert seen["url"] == "https://example.invalid/openai/v1/chat/completions"


# --------------------------------------------------------------------------------------------
# Part D — scheduling-only scope (SCOPE-*)
# --------------------------------------------------------------------------------------------

from smartschedule.api.chat.scope_guard import (  # noqa: E402
    OUT_OF_SCOPE_REPLY_VI,
    is_out_of_scope_request,
    reply_is_out_of_scope,
)

_OFF_TOPIC = [
    "giải x^2-4=0",
    "Giải phương trình 2x + 3 = 7",
    "đạo hàm của sin x là gì",
    "tính 15*23 bằng bao nhiêu",
    "viết code python sắp xếp mảng",
    "dịch câu này sang tiếng Anh: tôi yêu bạn",
    "thủ đô của Pháp là gì",
    "làm một bài thơ về mùa thu",
    "thời tiết Sài Gòn thế nào",
    "lịch sử Việt Nam thời Lý là ai lập ra",
]
_IN_SCOPE = [
    "Làm bài tập giải phương trình bậc 2 trong 1 tiếng trước thứ 5",
    "Ôn đạo hàm 2 tiếng tối mai",
    "Viết code đồ án 3 tiếng trước chủ nhật",
    "Thêm việc học tiếng Anh 60 phút trước thứ 6",
    "dời lịch thi cuối kỳ sang thứ 7",
    "Hôm nay có lịch gì?",
    "Bạn là ai",
    "chào bạn",
    "cảm ơn",
    "Mai muốn tập gym",
]


@pytest.mark.parametrize("prompt", _OFF_TOPIC)
def test_scope_off_topic_prompts_refused_without_any_api_call(monkeypatch, prompt):
    def behaviour(model, config, n):
        return SimpleNamespace(parsed=ChatBrainPlan(action="QUERY_OR_CHAT", reply_vi=r"Phương trình có nghiệm $x=\pm 2$"))

    fake = _install_fake_gemini(monkeypatch, behaviour)
    assert is_out_of_scope_request(prompt)
    res = _turn(prompt)
    assert fake.calls == []
    assert res["reply_vi"] == OUT_OF_SCOPE_REPLY_VI
    assert res["status"] == "ANSWERED" and res["updated_tasks"] == []


@pytest.mark.parametrize("prompt", _IN_SCOPE)
def test_scope_scheduling_prompts_are_not_blocked(prompt):
    assert not is_out_of_scope_request(prompt)


def test_scope_post_llm_off_topic_answer_is_replaced(monkeypatch):
    screenshot_reply = (
        r"Phương trình $x^2 - 4 = 0$ có thể được giải như sau: $x^2 = 4$ $\Rightarrow x = \pm 2$ "
        "Vậy phương trình có hai nghiệm là $x = 2$ và $x = -2$."
    )

    def behaviour(model, config, n):
        return SimpleNamespace(parsed=ChatBrainPlan(action="QUERY_OR_CHAT", reply_vi=screenshot_reply))

    fake = _install_fake_gemini(monkeypatch, behaviour)
    res = _turn("giúp mình bài này với")  # pre-filter cannot tell -> LLM is called, its answer is not relayed
    assert len(fake.calls) == 1
    assert res["reply_vi"] == OUT_OF_SCOPE_REPLY_VI
    assert "$" not in res["reply_vi"]
    # normal schedule answers are untouched
    assert not reply_is_out_of_scope("Hôm nay bạn có lớp DSA 09:00–11:00 và rảnh từ 14:00.", "Hôm nay có lịch gì?")
    assert not reply_is_out_of_scope("Chào bạn! Mình giúp bạn xếp lịch nhé.", "chào bạn")


def test_scope_system_instruction_states_scope():
    sys_inst = chat_brain.build_chat_brain_system_instruction()
    assert "SCOPE (STRICT)" in sys_inst and "Never output LaTeX" in sys_inst


def test_gemini4_hydrogen_config_thinking_retry_and_context_router(monkeypatch):
    from smartschedule.nlp import context_router, parser_controller

    monkeypatch.delenv("GEMINI_TIMEOUT_SEC", raising=False)
    monkeypatch.delenv("GEMINI_THINKING_LEVEL", raising=False)

    # 1. gemini-4-hydrogen defaults to LOW thinking with 25s timeout (never 10s/12s bottleneck)
    g4_ov = chat_brain.build_model_request_overrides("gemini-4-hydrogen", prompt="Chạy bộ 7h-8h mai")
    assert str(getattr(g4_ov["thinking_config"], "thinking_level", "")).upper().endswith("LOW")
    assert g4_ov["http_options"].timeout == 25000

    # 2. MINIMAL is coerced to LOW on gemini-4-* and inline '# comments' are stripped cleanly
    monkeypatch.setenv("GEMINI_THINKING_LEVEL", "minimal  # invalid on gemini-4")
    monkeypatch.setenv("GEMINI_TIMEOUT_SEC", "25       # seconds")
    g4_min = chat_brain.build_model_request_overrides("gemini-4-hydrogen")
    assert str(getattr(g4_min["thinking_config"], "thinking_level", "")).upper().endswith("LOW")
    assert g4_min["http_options"].timeout == 25000

    # 3. _generate_with_thinking_retry steps unsupported specific level -> LOW first (does NOT disable thinking_config)
    seen_levels = []

    class FakeStepClient:
        class models:
            @staticmethod
            def generate_content(*, model, contents, config):
                lv = str(getattr(getattr(config, "thinking_config", None), "thinking_level", None) or "")
                seen_levels.append(lv)
                if lv.upper().endswith("HIGH"):
                    raise RuntimeError("400 INVALID_ARGUMENT: Thinking level HIGH is not supported. Please retry with other thinking level.")
                return SimpleNamespace(parsed=ChatBrainPlan(action="QUERY_OR_CHAT", reply_vi="ok"))

    monkeypatch.setenv("GEMINI_THINKING_LEVEL", "HIGH")
    base_cfg = parser_controller.genai_types.GenerateContentConfig(temperature=0.0)
    out = chat_brain._generate_with_thinking_retry(FakeStepClient(), "gemini-4-hydrogen", "hi", base_cfg)
    assert out.parsed.reply_vi == "ok"
    assert len(seen_levels) == 2 and seen_levels[1].upper().endswith("LOW")
    assert "gemini-4-hydrogen" not in chat_brain._NO_THINKING_CONFIG_MODELS

    # 4. _get_model_candidates and context_router honor live GEMINI_MODEL=gemini-4-hydrogen even if cache had 3.5-flash
    monkeypatch.setenv("GEMINI_MODEL", "gemini-4-hydrogen")
    monkeypatch.setenv("GEMINI_THINKING_LEVEL", "low")
    key = "AIzaSyGemini4HydrogenTest01"
    fp = chat_brain._brain_fingerprint(key)
    guard = llm_rate_guard.get_rate_guard()
    guard.set_cached_models(fp, ["gemini-3.5-flash", "gemini-3.5-flash-lite"])
    cands = chat_brain._get_model_candidates(key)
    assert cands[0] == "gemini-4-hydrogen"

    ctx_calls = []

    class FakeCtxG4:
        def generate_content(self, *, model, contents, config):
            ctx_calls.append((model, config))
            return SimpleNamespace(
                parsed=context_router.ChatContextExtractionSchema(
                    intent="ADD_TASK",
                    is_single_task=True,
                    concise_title="Ôn hệ điều hành",
                )
            )

    monkeypatch.setenv("ENABLE_ONLINE_CONTEXT_MODEL_IN_TESTS", "1")
    monkeypatch.setenv("GEMINI_API_KEY", key)
    monkeypatch.setattr(context_router, "_get_context_client", lambda _k: SimpleNamespace(models=FakeCtxG4()))
    ctx_res = context_router.parse_context_with_online_model("Ôn hệ điều hành 1 tiếng trước T6", "Monday")
    assert ctx_res and ctx_res["model_used"] == "gemini-4-hydrogen"
    assert str(getattr(ctx_calls[0][1].thinking_config, "thinking_level", "")).upper().endswith("LOW")
    assert ctx_calls[0][1].http_options.timeout == 25000
