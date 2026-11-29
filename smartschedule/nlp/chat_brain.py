"""
LLM-First Conversational Action Planner (`smartschedule.nlp.chat_brain`, Layer 4 NLP).

Replaces rigid regex-first routing when a Gemini API key is configured:
  - Sees live current datetime (`now`) + 14-day calendar lookup table
  - Sees current workspace tasks, fixed events, sleep/profile, and scheduled blocks
  - Sees recent multi-turn chat history + pending follow-up context
  - Outputs strict structured `ChatBrainPlan` actions executed deterministically by Python + solvers
  - Degrades transparently (`return None`) in pytest or when no Gemini API key is configured.
"""

from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple

from pydantic import BaseModel, Field

from smartschedule.core.models import CommitmentsProfile
from smartschedule.core.utils import parse_iso_datetime
from smartschedule.nlp.clause_condenser import (
    _WEEKDAY_VI_MAP,
    _date_iso_for_weekday,
    _resolve_now_weekday,
)
from smartschedule.nlp.parser_controller import (
    WEEKDAYS,
    _REPO_ROOT,
    _load_local_env,
    genai,
    genai_types,
)

_DEFAULT_BRAIN_MODELS = (
    "gemini-3.5-flash",
    "gemini-3.6-flash",
    "gemini-3.7-flash",
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
)
_DEPRECATED_BRAIN_MODELS = {
    "gemini-2.0-flash",
    "gemini-2.0-flash-lite",
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-3-flash-preview",
}
_UNAVAILABLE_BRAIN_MODELS: set[str] = set()
_ENV_TARGET_PATH = _REPO_ROOT / "environments" / ".env"


class BrainTaskSpec(BaseModel):
    """Single task/event specification emitted by the LLM planner."""

    title: str
    duration_min: int = Field(default=60, ge=15, le=720)
    deadline_day: Optional[str] = Field(
        default=None,
        description="Monday..Sunday or Next Monday..Next Sunday",
    )
    deadline_time: Optional[str] = Field(default="23:59", description="HH:MM (24h)")
    start_time: Optional[str] = Field(default=None, description="Explicit window start HH:MM if fixed slot")
    end_time: Optional[str] = Field(default=None, description="Explicit window end HH:MM if fixed slot")
    start_after_day: Optional[str] = Field(default=None, description="Monday..Sunday or Next Monday..Next Sunday")
    start_after_time: Optional[str] = Field(default=None, description="HH:MM (24h)")
    priority: int = Field(default=3, ge=1, le=5)
    category: str = Field(default="ASSIGNMENT")
    cognitive_load: int = Field(default=2, ge=1, le=3)
    is_splittable: Optional[bool] = Field(default=None)
    preferred_window: Optional[str] = Field(default=None)
    avoid_windows: List[str] = Field(default_factory=list)
    depends_on_task_id: Optional[str] = Field(default=None)


class BrainFixedEventSpec(BaseModel):
    """Recurring weekly/daily fixed commitment specification."""

    title: str
    day_of_week: List[str] = Field(
        default_factory=lambda: ["ALL"],
        description="['ALL'] or subset of Monday..Sunday",
    )
    start_time: str = Field(description="HH:MM (24h)")
    end_time: str = Field(description="HH:MM (24h)")
    category: str = Field(default="ACADEMIC_CLASS")


class BrainTaskUpdateSpec(BaseModel):
    """Update specification for an existing task."""

    target_task_id: Optional[str] = None
    target_title_hint: Optional[str] = None
    new_title: Optional[str] = None
    new_duration_min: Optional[int] = None
    new_deadline_day: Optional[str] = None
    new_deadline_time: Optional[str] = None
    new_start_time: Optional[str] = None
    new_end_time: Optional[str] = None
    new_priority: Optional[int] = None
    new_cognitive_load: Optional[int] = None
    new_is_splittable: Optional[bool] = None
    new_preferred_window: Optional[str] = None
    new_avoid_windows: Optional[List[str]] = None


class BrainDeleteSpec(BaseModel):
    """Deletion specification for tasks, fixed events, or habits."""

    target_type: Literal["TASK", "FIXED_EVENT", "HABIT", "ALL_TASKS"] = "TASK"
    target_id: Optional[str] = None
    target_title_hint: Optional[str] = None


class BrainCompleteSpec(BaseModel):
    """Completion specification for an existing task."""

    target_task_id: Optional[str] = None
    target_title_hint: Optional[str] = None
    actual_min: Optional[int] = None


class BrainDisruptionSpec(BaseModel):
    """Unexpected one-off interruption to repair with Pattern P8."""

    title: str
    day_of_week: str = Field(description="Monday..Sunday or Next Monday..Next Sunday")
    start_time: str = Field(description="HH:MM (24h)")
    end_time: str = Field(description="HH:MM (24h)")


class BrainProfileSpec(BaseModel):
    """Profile/bio-rhythm/habit adjustment specification."""

    sleep_start: Optional[str] = None
    sleep_end: Optional[str] = None
    focus_preference: Optional[str] = None
    estimate_habit: Optional[str] = None
    add_habit_name: Optional[str] = None
    add_habit_window: Optional[str] = None
    add_habit_freq: Optional[int] = None
    add_habit_dur: Optional[int] = None
    remove_habit_name: Optional[str] = None


class BrainQuickChip(BaseModel):
    """Quick follow-up suggestion chip shown in the UI."""

    label: str
    prompt: str


class ChatBrainPlan(BaseModel):
    """Structured action plan returned by the Gemini Chat Brain."""

    action: Literal[
        "ADD_TASKS",
        "ADD_FIXED_EVENT",
        "UPDATE_TASK",
        "DELETE_ITEM",
        "COMPLETE_TASK",
        "REPORT_DISRUPTION",
        "UPDATE_PROFILE",
        "QUERY_OR_CHAT",
        "ASK_CLARIFICATION",
    ]
    reply_vi: str
    tasks_to_add: List[BrainTaskSpec] = Field(default_factory=list)
    fixed_event_to_add: Optional[BrainFixedEventSpec] = None
    task_update: Optional[BrainTaskUpdateSpec] = None
    delete_target: Optional[BrainDeleteSpec] = None
    complete_target: Optional[BrainCompleteSpec] = None
    disruption: Optional[BrainDisruptionSpec] = None
    profile_update: Optional[BrainProfileSpec] = None
    quick_chips: List[BrainQuickChip] = Field(default_factory=list)
    missing_fields: List[str] = Field(default_factory=list)
    thinking_summary_vi: str = ""


def _is_vertex_express_key(api_key: str) -> bool:
    """Use Vertex AI only when explicitly opted in via `GEMINI_USE_VERTEX=1` (AI Studio issues AQ./AIza keys)."""
    _ = api_key
    return os.getenv("GEMINI_USE_VERTEX", "").strip() == "1"


def _build_genai_client(api_key: str) -> Any:
    clean = str(api_key or "").strip()
    if genai is None:
        return None
    if _is_vertex_express_key(clean):
        return genai.Client(vertexai=True, api_key=clean)
    return genai.Client(api_key=clean)


def _get_model_candidates(api_key: str) -> List[str]:
    _ = api_key
    env_model = str(os.getenv("GEMINI_MODEL") or "").strip()
    raw_list: List[str] = []
    if env_model and env_model not in _DEPRECATED_BRAIN_MODELS:
        raw_list.append(env_model)
    raw_list.extend(_DEFAULT_BRAIN_MODELS)
    out: List[str] = []
    for m in raw_list:
        if m and m not in out and m not in _DEPRECATED_BRAIN_MODELS and m not in _UNAVAILABLE_BRAIN_MODELS:
            out.append(m)
    return out


def _resolve_active_model(env_key: str) -> str:
    candidates = _get_model_candidates(env_key)
    return candidates[0] if candidates else ("gemini-3.5-flash" if env_key else "")


def get_chat_brain_status(api_key_override: Optional[str] = None) -> Dict[str, Any]:
    """Return non-sensitive AI brain availability status (never exposes key contents)."""
    _load_local_env()
    override = str(api_key_override or "").strip()
    env_key = str(os.getenv("GEMINI_API_KEY") or "").strip()
    effective_key = override or env_key
    sdk_available = genai is not None and genai_types is not None
    llm_active = bool(effective_key and sdk_available)
    provider = (
        ("vertex-ai" if _is_vertex_express_key(effective_key) else "gemini")
        if llm_active
        else "offline"
    )
    return {
        "llm_active": llm_active,
        "provider": provider,
        "model": _resolve_active_model(effective_key) if llm_active else "",
        "has_env_key": bool(env_key),
        "sdk_available": sdk_available,
    }


def _clean_api_key_input(raw_key: str) -> str:
    clean = str(raw_key or "").strip()
    if clean.upper().startswith("GEMINI_API_KEY="):
        clean = clean.split("=", 1)[1].strip()
    if (clean.startswith('"') and clean.endswith('"')) or (clean.startswith("'") and clean.endswith("'")):
        clean = clean[1:-1].strip()
    return clean


def save_gemini_api_key_to_env(api_key: str, env_path: Optional[Path] = None) -> bool:
    """Persist or clear `GEMINI_API_KEY` in `environments/.env` and live `os.environ`."""
    target = env_path or _ENV_TARGET_PATH
    clean = _clean_api_key_input(api_key)

    if clean:
        os.environ["GEMINI_API_KEY"] = clean
    else:
        os.environ.pop("GEMINI_API_KEY", None)

    target.parent.mkdir(parents=True, exist_ok=True)
    existing_lines: List[str] = []
    if target.is_file():
        existing_lines = target.read_text(encoding="utf-8").splitlines()

    new_lines: List[str] = []
    replaced = False
    for line in existing_lines:
        stripped = line.strip()
        if stripped.startswith("GEMINI_API_KEY="):
            new_lines.append(f"GEMINI_API_KEY={clean}")
            replaced = True
        elif stripped.startswith("GEMINI_MODEL="):
            cur_m = stripped.split("=", 1)[1].strip()
            if not cur_m or cur_m in _DEPRECATED_BRAIN_MODELS:
                new_lines.append("GEMINI_MODEL=gemini-3.5-flash")
                os.environ["GEMINI_MODEL"] = "gemini-3.5-flash"
            else:
                new_lines.append(line)
        else:
            new_lines.append(line)

    if not replaced:
        if not new_lines:
            new_lines.extend(
                [
                    "# SmartSchedule AI Configuration",
                    "NL_PARSER_ENGINE=auto",
                    "GEMINI_MODEL=gemini-3.5-flash",
                ]
            )
        new_lines.append(f"GEMINI_API_KEY={clean}")

    target.write_text("\n".join(new_lines).rstrip() + "\n", encoding="utf-8")
    return True


def _build_14day_lookup(profile: CommitmentsProfile, now_day: str) -> List[str]:
    rows: List[str] = []
    ws_str = str(getattr(profile, "planning_week_start", "") or "2026-11-02")[:10]
    try:
        ws_dt = datetime.strptime(ws_str, "%Y-%m-%d")
    except ValueError:
        ws_dt = datetime(2026, 11, 2)
    for offset in range(14):
        wd = WEEKDAYS[offset % 7]
        label = wd if offset < 7 else f"Next {wd}"
        vi = _WEEKDAY_VI_MAP.get(label, label)
        dt_str = (ws_dt + timedelta(days=offset)).strftime("%Y-%m-%d")
        marker = " [HOM NAY]" if label == now_day else ""
        rows.append(f"  - {label} ({vi}) = {dt_str}{marker}")
    return rows


def build_chat_brain_prompt(
    *,
    prompt: str,
    profile: CommitmentsProfile,
    tasks_raw: List[Dict[str, Any]],
    current_schedule: Optional[Dict[str, Any]] = None,
    chat_history: Optional[List[Dict[str, Any]]] = None,
    pending_draft: Optional[Dict[str, Any]] = None,
) -> str:
    """Assemble live clock, 14-day calendar map, current state, and recent chat history."""
    now_day = _resolve_now_weekday(profile)
    now_vi = _WEEKDAY_VI_MAP.get(now_day, now_day)
    now_str = str(getattr(profile, "now", "") or "")
    try:
        now_hm = parse_iso_datetime(now_str).strftime("%Y-%m-%d %H:%M (%Z)")
    except Exception:
        now_hm = now_str or _date_iso_for_weekday(profile, now_day)

    tasks_summary = [
        {
            "task_id": t.get("task_id"),
            "title": t.get("title"),
            "duration_min": t.get("duration_min"),
            "start_after": t.get("start_after"),
            "deadline_day": t.get("deadline_day"),
            "deadline_time": t.get("deadline_time"),
            "priority": t.get("priority"),
            "depends_on": t.get("depends_on") or [],
        }
        for t in (tasks_raw or [])[:30]
    ]
    fixed_summary = [
        {
            "event_id": ev.event_id,
            "title": ev.title,
            "day_of_week": ev.day_of_week,
            "start_time": ev.start_time,
            "end_time": ev.end_time,
            "category": ev.category,
        }
        for ev in (profile.fixed_events or [])[:25]
    ]
    habits_summary = [
        {
            "habit_id": h.habit_id,
            "name": h.name,
            "preferred_window": h.preferred_window,
            "frequency_per_week": h.frequency_per_week,
            "duration_min": h.duration_min,
        }
        for h in (profile.personal_habits or [])[:15]
    ]
    blocks_raw = (current_schedule or {}).get("blocks") or []
    blocks_summary = [
        {
            "task_id": b.get("task_id"),
            "title": b.get("title"),
            "day": b.get("day"),
            "start_time": b.get("start_time"),
            "end_time": b.get("end_time"),
        }
        for b in blocks_raw[:25]
        if isinstance(b, dict)
    ]
    unplaced_raw = (current_schedule or {}).get("unplaced_tasks") or []
    unplaced_summary = [
        {
            "task_id": u.get("task_id"),
            "title": u.get("title"),
            "duration_min": u.get("duration_min"),
            "reason": u.get("reason"),
            "reason_code": u.get("reason_code"),
        }
        for u in unplaced_raw[:20]
        if isinstance(u, dict)
    ]

    hist_lines: List[str] = []
    for m in (chat_history or [])[-8:]:
        if not isinstance(m, dict):
            continue
        role = "User" if m.get("role") == "user" else "Assistant"
        txt = str(m.get("text") or "").strip().replace("\n", " ")[:260]
        if txt:
            hist_lines.append(f"  - {role}: {txt}")

    day_map_txt = "\n".join(_build_14day_lookup(profile, now_day))
    sleep = profile.sleep_schedule

    return (
        "You are SmartSchedule AI — a helpful, smart Vietnamese student scheduling assistant.\n"
        "Understand the user's message naturally using full conversation context and live time, then output ONE structured `ChatBrainPlan` JSON.\n\n"
        "=== LIVE TIME & 14-DAY CALENDAR ===\n"
        f"Current wall-clock time (`now`): {now_hm} ({now_day} / {now_vi})\n"
        f"Sleep schedule: {sleep.daily_start_time} -> {sleep.daily_end_time} | "
        f"Focus preference: {profile.focus_preference} | Estimate habit: {profile.estimate_habit}\n"
        f"Day mapping:\n{day_map_txt}\n\n"
        "=== CURRENT WORKSPACE STATE ===\n"
        f"Tasks ({len(tasks_raw or [])}): {json.dumps(tasks_summary, ensure_ascii=False)}\n"
        f"Fixed recurring events ({len(profile.fixed_events or [])}): {json.dumps(fixed_summary, ensure_ascii=False)}\n"
        f"Personal habits ({len(profile.personal_habits or [])}): {json.dumps(habits_summary, ensure_ascii=False)}\n"
        f"Scheduled blocks preview: {json.dumps(blocks_summary, ensure_ascii=False)}\n"
        f"Unplaced / stuck tasks ({len(unplaced_summary)}): {json.dumps(unplaced_summary, ensure_ascii=False)}\n"
        f"Pending follow-up draft: {json.dumps(pending_draft, ensure_ascii=False) if pending_draft else 'None'}\n\n"
        "=== RECENT CONVERSATION HISTORY ===\n"
        f"{chr(10).join(hist_lines) if hist_lines else '  (Chua co lich su hoi thoai)'}\n\n"
        "=== USER MESSAGE RIGHT NOW ===\n"
        f"{prompt}\n\n"
        "=== STRICT DECISION RULES ===\n"
        "1. **Natural Chat & Ground-Truth Schedule Q&A (`QUERY_OR_CHAT`)**: ALWAYS treat `Scheduled blocks preview` and `Unplaced / stuck tasks` above as the single source of truth over older chat messages! NEVER claim a task is placed on the calendar if it appears in `Unplaced / stuck tasks` or is missing from `Scheduled blocks preview` — instead explain its exact `reason` (e.g. deadline/window too short or conflict) and suggest fixing or deleting it. For greetings/thanks/casual Q&A, reply naturally in Vietnamese and DO NOT create fake tasks.\n"
        "2. **Adding One-off Tasks/Plans (`ADD_TASKS`)**: Extract clean Vietnamese/English task titles (do not leave dates/filler words in title). Can extract multiple tasks at once in `tasks_to_add`. Valid categories: EXAM, QUIZ, PROJECT, LAB, ASSIGNMENT, READING, HABIT. Valid windows: MORNING, AFTERNOON, EVENING, ANYTIME.\n"
        "   - If user specifies BOTH start and end clock times (e.g. 'tu 19h den 21h toi nay'), set `start_time`, `end_time`, `deadline_day`, `deadline_time=end_time`, `duration_min`.\n"
        "   - If user gives duration + day (e.g. 'tap gym 1 tieng toi nay'), set `duration_min=60`, `deadline_day=today`, `deadline_time='23:59'`, `preferred_window='EVENING'` if stated.\n"
        "   - For relative days like 'hom nay', 'nay' (today), 'ngay mai'/'mai', 'thu 2 tuan sau', use the exact `Monday..Sunday` or `Next Monday..Next Sunday` label from the Day mapping above. Any weekday earlier in this week than today should map to `Next ...` if upcoming.\n"
        "3. **PAST-TIME PROTECTION (CRITICAL)**: Compare requested time against `now` (`"
        f"{now_hm}"
        "`). If the user asks to schedule or move a task to a time window or deadline that has ALREADY PASSED (including an explicit start time earlier than `now`, e.g. 08:00-09:00 or 11:00-12:00 when now is 11:22), DO NOT use `ADD_TASKS` or `UPDATE_TASK`. Instead return `action='ASK_CLARIFICATION'`, politely explain in `reply_vi` that the time has already passed, and provide 2-3 future `quick_chips` (e.g. later today / tomorrow morning).\n"
        "4. **Recurring Schedule (`ADD_FIXED_EVENT`)**: Use when user asks for repeated classes/meals/work every week/day (e.g. 'hoc tieng Anh toi t2 t4 19h-21h hang tuan'). Categories: ACADEMIC_CLASS, MEAL, WORK, MEETING.\n"
        "5. **Modifying / Deleting / Completing (`UPDATE_TASK`, `DELETE_ITEM`, `COMPLETE_TASK`)**: NEVER invent `task_id` or `event_id` — use exact IDs from state above, or provide `target_title_hint`. When changing duration of a fixed-slot task (`start_after` is set), ALSO update `new_end_time` / `new_deadline_time` so the time window fits the new duration. Use chat history to resolve pronouns like 'cai do', 'viec vua them', 'doi sang mai'.\n"
        "6. **Disruption (`REPORT_DISRUPTION`)**: Emergency one-off event interrupting today/this week ('chieu nay hop dot xuat 14h-16h').\n"
        "7. **Sleep/Profile (`UPDATE_PROFILE`)**: Changing sleep hours (must remain >= 6h), focus preference, estimate habit, or adding/removing a PersonalHabit.\n"
        "8. **Missing Duration / Info (`ASK_CLARIFICATION`)**: If user intent to schedule is clear but lacks EITHER duration OR both start and end time (e.g. '7h toi nay di boi' gives only start time without duration or end time, or 'mai minh muon tap gym'), DO NOT guess a default duration — return `action='ASK_CLARIFICATION'` to ask 1 short friendly Vietnamese question (e.g. 'Bạn dự định đi bơi trong bao lâu?') and include clickable `quick_chips` (`⏱ 30 phút`, `⏱ 1 tiếng`, `⏱ 1 tiếng rưỡi`, `⏱ 2 tiếng`).\n"
        "9. Always write warm, concise, accurate Vietnamese in `reply_vi`.\n"
    )


def _classify_gemini_error(exc: Exception) -> Tuple[str, str]:
    """Classify Gemini API failures into safe user-facing Vietnamese diagnostics (never leaks key)."""
    txt = str(exc or "").lower()
    if any(
        tok in txt
        for tok in (
            "api_key_invalid",
            "api key not valid",
            "invalid api key",
            "permission_denied",
            "unauthenticated",
            "401",
            "403",
        )
    ):
        return (
            "INVALID_API_KEY",
            "🔑 GEMINI_API_KEY không hợp lệ hoặc đã bị thu hồi. Hãy kiểm tra lại key trong ⚙️ Cài đặt.",
        )
    if any(tok in txt for tok in ("429", "resource_exhausted", "quota", "rate limit", "too many requests")):
        return (
            "QUOTA_EXCEEDED",
            "⏳ GEMINI_API_KEY đã hết hạn mức miễn phí (429/Quota). Đang tạm chạy chế độ Offline Regex.",
        )
    if any(tok in txt for tok in ("503", "unavailable", "high demand", "overloaded")):
        return (
            "MODEL_BUSY",
            "⏳ Model Gemini đang quá tải tạm thời (503). Đang thử model dự phòng hoặc tạm dùng Offline Regex.",
        )
    if any(tok in txt for tok in ("404", "not_found", "not found", "no longer available")):
        return (
            "MODEL_NOT_FOUND",
            "⚠️ Model Gemini cấu hình không khả dụng (404). Hệ thống sẽ tự chuyển model khả dụng.",
        )
    return (
        "API_ERROR",
        "⚠️ Không gọi được Gemini API (lỗi mạng hoặc dịch vụ). Đang tạm chạy chế độ Offline Regex.",
    )


def _extract_response_text(resp: Any) -> str:
    txt = str(getattr(resp, "text", None) or "").strip()
    if txt:
        return txt
    try:
        candidates = getattr(resp, "candidates", None) or []
        parts_txt: List[str] = []
        for cand in candidates:
            content = getattr(cand, "content", None)
            for part in (getattr(content, "parts", None) or []):
                pt = getattr(part, "text", None)
                if pt:
                    parts_txt.append(str(pt))
        return "\n".join(parts_txt).strip()
    except Exception:
        return ""


def _parse_brain_plan_response(resp: Any) -> Optional[ChatBrainPlan]:
    """Parse `ChatBrainPlan` resiliently from `resp.parsed` or markdown/JSON `resp.text`."""
    parsed = getattr(resp, "parsed", None)
    if isinstance(parsed, ChatBrainPlan):
        return parsed
    raw = _extract_response_text(resp)
    if not raw:
        return None
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    try:
        return ChatBrainPlan.model_validate_json(cleaned)
    except Exception:
        start_i = cleaned.find("{")
        end_i = cleaned.rfind("}")
        if start_i >= 0 and end_i > start_i:
            try:
                return ChatBrainPlan.model_validate_json(cleaned[start_i : end_i + 1])
            except Exception:
                return None
    return None


def verify_gemini_api_key(api_key: str) -> Dict[str, Any]:
    """Verify a newly saved GEMINI_API_KEY immediately via a tiny live Gemini ping."""
    clean = str(api_key or "").strip()
    if not clean:
        return {"key_valid": None, "error_code": None, "error_vi": None}
    if os.getenv("PYTEST_CURRENT_TEST") and os.getenv("ENABLE_CHAT_BRAIN_IN_TESTS") != "1":
        return {"key_valid": True, "error_code": None, "error_vi": None}
    if genai is None or genai_types is None:
        return {
            "key_valid": False,
            "error_code": "SDK_MISSING",
            "error_vi": "Chưa cài thư viện google-genai.",
        }

    try:
        client = _build_genai_client(clean)
        gen_config = genai_types.GenerateContentConfig(max_output_tokens=16, temperature=0.0)
    except Exception as exc:
        code, msg = _classify_gemini_error(exc)
        return {"key_valid": False, "error_code": code, "error_vi": msg}

    candidates = _get_model_candidates(clean)

    last_code, last_msg = "API_ERROR", "⚠️ Không xác thực được GEMINI_API_KEY."
    for model_name in candidates:
        try:
            client.models.generate_content(
                model=model_name,
                contents="ping",
                config=gen_config,
            )
            os.environ["GEMINI_MODEL"] = model_name
            return {"key_valid": True, "model": model_name, "error_code": None, "error_vi": None}
        except Exception as exc:
            err_txt = str(exc).lower()
            code, msg = _classify_gemini_error(exc)
            last_code, last_msg = code, msg
            if code == "INVALID_API_KEY":
                break
            if "404" in err_txt or "not_found" in err_txt or "not found" in err_txt or "no longer available" in err_txt:
                _UNAVAILABLE_BRAIN_MODELS.add(model_name)
                continue
    return {"key_valid": False, "error_code": last_code, "error_vi": last_msg}


def plan_chat_turn_with_llm(
    *,
    prompt: str,
    profile: CommitmentsProfile,
    tasks_raw: List[Dict[str, Any]],
    current_schedule: Optional[Dict[str, Any]] = None,
    chat_history: Optional[List[Dict[str, Any]]] = None,
    pending_draft: Optional[Dict[str, Any]] = None,
    api_key_override: Optional[str] = None,
    error_out: Optional[Dict[str, Any]] = None,
) -> Optional[Tuple[ChatBrainPlan, Dict[str, Any]]]:
    """
    Ask Gemini Flash to understand the user's turn into a structured `ChatBrainPlan`.
    Returns `None` when disabled (e.g. unit tests without opt-in), unconfigured, or on API error.
    """
    _load_local_env()
    if os.getenv("PYTEST_CURRENT_TEST") and os.getenv("ENABLE_CHAT_BRAIN_IN_TESTS") != "1":
        return None

    api_key = (str(api_key_override or "") or str(os.getenv("GEMINI_API_KEY") or "")).strip()
    if not api_key or genai is None or genai_types is None:
        return None

    full_prompt = build_chat_brain_prompt(
        prompt=prompt,
        profile=profile,
        tasks_raw=tasks_raw,
        current_schedule=current_schedule,
        chat_history=chat_history,
        pending_draft=pending_draft,
    )

    try:
        client = _build_genai_client(api_key)
    except Exception as exc:
        if error_out is not None:
            code, msg = _classify_gemini_error(exc)
            error_out["code"] = code
            error_out["message_vi"] = msg
        return None

    try:
        gen_config = genai_types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=ChatBrainPlan,
            temperature=0.2,
        )
    except Exception:
        return None

    model_candidates = _get_model_candidates(api_key)

    t0 = time.perf_counter()
    for model_name in model_candidates:
        try:
            resp = client.models.generate_content(
                model=model_name,
                contents=full_prompt,
                config=gen_config,
            )
            parsed = _parse_brain_plan_response(resp)
            if isinstance(parsed, ChatBrainPlan):
                if error_out is not None:
                    error_out.clear()
                elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                return parsed, {"model_used": model_name, "parse_ms": elapsed_ms}
        except Exception as exc:
            err_txt = str(exc).lower()
            code, msg = _classify_gemini_error(exc)
            is_not_found = "404" in err_txt or "not_found" in err_txt or "not found" in err_txt or "no longer available" in err_txt
            if is_not_found and code != "INVALID_API_KEY":
                _UNAVAILABLE_BRAIN_MODELS.add(model_name)
            if error_out is not None and (not is_not_found or "code" not in error_out):
                error_out["code"] = code
                error_out["message_vi"] = msg
            if code == "INVALID_API_KEY":
                break
            continue

    return None
