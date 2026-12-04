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
import re
import time
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List, Literal, Optional, Tuple

from pydantic import BaseModel, Field

from smartschedule.core.grid_manager import TimeGridManager
from smartschedule.core.models import CommitmentsProfile
from smartschedule.core.solvers.base_solver import BaseScheduler
from smartschedule.core.utils import (
    SLOTS_PER_DAY,
    SLOTS_PER_WEEK,
    parse_day_to_index,
    parse_iso_datetime,
    parse_time_to_slot_offset,
)
from smartschedule.nlp.clause_condenser import (
    _WEEKDAY_VI_MAP,
    _date_iso_for_weekday,
    _resolve_now_weekday,
)
from smartschedule.nlp.llm_rate_guard import get_rate_guard, key_fingerprint
from smartschedule.nlp.parser_controller import (
    WEEKDAYS,
    _REPO_ROOT,
    _load_local_env,
    _strip_accents,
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
# Models that answered `400 INVALID_ARGUMENT` to a `thinking_config` (e.g. some -lite tiers, see A20)
_NO_THINKING_CONFIG_MODELS: set[str] = set()
_DEFAULT_LITE_TIMEOUT_MS = 12000
_DEFAULT_FULL_TIMEOUT_MS = 20000
_ENV_TARGET_PATH = _REPO_ROOT / "environments" / ".env"
_BRAIN_CLIENT_CACHE: Dict[Tuple[str, bool], Any] = {}
_EXCLUDED_DISCOVERY_TOKENS = (
    "embedding",
    "imagen",
    "image",
    "veo",
    "tts",
    "aqa",
    "audio",
    "live",
    "vision",
    "omni",
    "gemma",
    "robotics",
    "computer-use",
    "learnlm",
    "1.0",
    "1.5",
    "2.0",
)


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
    is_splittable: Optional[bool] = Field(
        default=None,
        description="False when user insists on doing it in one continuous block ('làm liền 1 mạch', 'không chia nhỏ'); True when asking to split ('chia nhỏ', 'tách buổi').",
    )
    preferred_window: Optional[str] = Field(
        default=None,
        description="One of MORNING, AFTERNOON, EVENING, ANYTIME. Must never be in avoid_windows.",
    )
    avoid_windows: List[str] = Field(
        default_factory=list,
        description="Windows explicitly excluded by user ('không học sáng' -> ['MORNING'], 'tránh tối' -> ['EVENING']).",
    )
    avoid_days: List[str] = Field(
        default_factory=list,
        description="Days explicitly excluded by user ('không làm vào thứ 5' -> ['Thursday']).",
    )
    depends_on_task_id: Optional[str] = Field(
        default=None,
        description="Exact task_id of prerequisite task if user says to do this task after finishing an existing one.",
    )
    max_days_span: Optional[int] = Field(
        default=None,
        ge=1,
        le=14,
        description="Max distinct calendar day span for relative-horizon prompts like 'trong 3 ngày' -> 3.",
    )
    target_chunk_count: Optional[int] = Field(
        default=None,
        ge=1,
        le=14,
        description="Target session count when user says 'mỗi ngày X phút' across N days or 'chia thành K buổi'.",
    )


class BrainFixedEventSpec(BaseModel):
    """Recurring weekly/daily fixed commitment specification."""

    title: str
    day_of_week: List[str] = Field(
        default_factory=lambda: ["ALL"],
        description="['ALL'] or subset of Monday..Sunday",
    )
    start_time: Optional[str] = Field(default=None, description="HH:MM (24h); keep null if user did not specify")
    end_time: Optional[str] = Field(default=None, description="HH:MM (24h); keep null if user did not specify")
    category: str = Field(default="ACADEMIC_CLASS")


class BrainFixedEventUpdateSpec(BaseModel):
    """Update specification for an existing fixed recurring event."""

    target_event_id: Optional[str] = None
    target_title_hint: Optional[str] = None
    new_title: Optional[str] = None
    new_day_of_week: Optional[List[str]] = None
    new_start_time: Optional[str] = None
    new_end_time: Optional[str] = None
    new_duration_min: Optional[int] = Field(
        default=None,
        ge=15,
        le=720,
        description="Duration in minutes to recompute end_time from start_time.",
    )
    new_category: Optional[str] = None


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
    new_start_after_day: Optional[str] = None
    new_start_after_time: Optional[str] = None
    clear_time_lock: bool = Field(
        default=False,
        description="True when user asks to remove a fixed hour lock ('bỏ khóa giờ', 'để máy tự xếp').",
    )
    new_priority: Optional[int] = None
    new_cognitive_load: Optional[int] = None
    new_is_splittable: Optional[bool] = None
    new_preferred_window: Optional[str] = None
    new_avoid_windows: Optional[List[str]] = None
    new_avoid_days: Optional[List[str]] = Field(
        default=None,
        description="Days to avoid scheduling this task, e.g. ['Thursday'].",
    )
    new_max_days_span: Optional[int] = Field(default=None, ge=1, le=14)
    new_target_chunk_count: Optional[int] = Field(default=None, ge=1, le=14)
    clear_avoid_days: bool = Field(
        default=False,
        description="True when user resets day exclusions or compresses/expands horizon.",
    )


class BrainDependencySpec(BaseModel):
    """Dependency link specification: prerequisite must finish before dependent starts."""

    prerequisite_task_id: Optional[str] = None
    prerequisite_title_hint: Optional[str] = None
    dependent_task_id: Optional[str] = None
    dependent_title_hint: Optional[str] = None


class BrainDeleteSpec(BaseModel):
    """Deletion specification for tasks, fixed events, or habits."""

    target_type: Literal["TASK", "FIXED_EVENT", "HABIT", "ALL_TASKS"] = "TASK"
    target_id: Optional[str] = None
    target_ids: List[str] = Field(
        default_factory=list,
        description="List of exact task_ids when deleting MULTIPLE matching tasks at once (e.g. 'xóa các task học lý thuyết').",
    )
    target_title_hint: Optional[str] = None


class BrainCompleteSpec(BaseModel):
    """Completion specification for an existing task."""

    target_task_id: Optional[str] = None
    target_title_hint: Optional[str] = None
    actual_min: Optional[int] = None


class BrainDisruptionSpec(BaseModel):
    """Unexpected one-off interruption to repair with Pattern P8."""

    title: str
    day_of_week: Optional[str] = Field(default=None, description="Monday..Sunday or Next Monday..Next Sunday")
    start_time: Optional[str] = Field(default=None, description="HH:MM (24h)")
    end_time: Optional[str] = Field(default=None, description="HH:MM (24h)")


class BrainProfileSpec(BaseModel):
    """Profile/bio-rhythm/habit adjustment specification."""

    sleep_start: Optional[str] = None
    sleep_end: Optional[str] = None
    focus_preference: Optional[str] = None
    estimate_habit: Optional[str] = None
    default_work_rhythm: Optional[str] = None
    pacing_style: Optional[str] = None
    recovery_style: Optional[str] = None
    morning_level: Optional[int] = None
    afternoon_level: Optional[int] = None
    evening_level: Optional[int] = None
    night_level: Optional[int] = None
    add_habit_name: Optional[str] = None
    add_habit_window: Optional[str] = None
    add_habit_freq: Optional[int] = None
    add_habit_dur: Optional[int] = None
    add_habit_avoid_days: Optional[List[str]] = Field(
        default=None,
        description="Days to avoid for this habit, e.g. ['Thursday'].",
    )
    remove_habit_name: Optional[str] = None


class BrainQuickChip(BaseModel):
    """Quick follow-up suggestion chip shown in the UI."""

    label: str
    prompt: str


class BrainRearrangeSpec(BaseModel):
    """Rearrange / sort existing or pending proposal tasks without adding new tasks."""

    mode: Literal[
        "DIFFICULTY_ASC",
        "DIFFICULTY_DESC",
        "DIFFICULTY_PARETO",
        "PRIORITY_DESC",
        "DURATION_ASC",
        "DURATION_DESC",
        "ALTERNATIVE_SLOTS",
    ] = "ALTERNATIVE_SLOTS"
    target_title_hint: Optional[str] = None


class ChatBrainPlan(BaseModel):
    """Structured action plan returned by the Gemini Chat Brain (reasoning-first flat schema)."""

    thinking_summary_vi: str = Field(
        default="",
        description="1-2 short Vietnamese sentences reasoning FIRST before picking action: (1) user intent, (2) target task/day vs now, (3) constraints or missing info.",
    )
    action: Literal[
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
    ] = Field(description="Primary action inferred from thinking_summary_vi.")
    reply_vi: str
    tasks_to_add: List[BrainTaskSpec] = Field(default_factory=list)
    fixed_event_to_add: Optional[BrainFixedEventSpec] = None
    fixed_events_to_add: List[BrainFixedEventSpec] = Field(
        default_factory=list,
        description="Use when user adds MULTIPLE recurring fixed events in one message.",
    )
    fixed_event_update: Optional[BrainFixedEventUpdateSpec] = None
    task_update: Optional[BrainTaskUpdateSpec] = None
    rearrange_spec: Optional[BrainRearrangeSpec] = None
    delete_target: Optional[BrainDeleteSpec] = None
    complete_target: Optional[BrainCompleteSpec] = None
    disruption: Optional[BrainDisruptionSpec] = None
    profile_update: Optional[BrainProfileSpec] = None
    dependency_link: Optional[BrainDependencySpec] = None
    clarification_draft: Optional[BrainTaskSpec] = Field(
        default=None,
        description="When action is ASK_CLARIFICATION for an incomplete task, preserve all understood task fields here.",
    )
    clarification_fixed_event: Optional[BrainFixedEventSpec] = Field(
        default=None,
        description="When action is ASK_CLARIFICATION for an incomplete recurring event (e.g. start time given without duration/end time), preserve understood fields here.",
    )
    additional_actions: List[
        Literal[
            "DELETE_ITEM",
            "COMPLETE_TASK",
            "UPDATE_TASK",
            "UPDATE_FIXED_EVENT",
            "ADD_FIXED_EVENT",
            "ADD_TASKS",
            "LINK_DEPENDENCY",
            "UPDATE_PROFILE",
        ]
    ] = Field(
        default_factory=list,
        description="Up to 2 extra mutating actions for compound multi-intent turns.",
    )
    quick_chips: List[BrainQuickChip] = Field(default_factory=list)
    missing_fields: List[str] = Field(
        default_factory=list,
        description="List of missing fields when action is ASK_CLARIFICATION (e.g. ['duration_min']).",
    )


def _is_vertex_express_key(api_key: str) -> bool:
    """Use Vertex AI only when explicitly opted in via `GEMINI_USE_VERTEX=1` (AI Studio issues AQ./AIza keys)."""
    _ = api_key
    return os.getenv("GEMINI_USE_VERTEX", "").strip() == "1"


def _brain_fingerprint(api_key: str) -> str:
    clean = str(api_key or "").strip()
    provider = "vertex" if _is_vertex_express_key(clean) else "gemini"
    return key_fingerprint(provider, clean)


def _build_genai_client(api_key: str) -> Any:
    clean = str(api_key or "").strip()
    if genai is None:
        return None
    use_vertex = _is_vertex_express_key(clean)
    fp = key_fingerprint("vertex" if use_vertex else "gemini", clean)
    cache_key = (fp, use_vertex)
    cached = _BRAIN_CLIENT_CACHE.get(cache_key)
    if cached is not None:
        return cached
    if len(_BRAIN_CLIENT_CACHE) >= 8:
        _BRAIN_CLIENT_CACHE.pop(next(iter(_BRAIN_CLIENT_CACHE)))

    kwargs: Dict[str, Any] = {"api_key": clean}
    if use_vertex:
        kwargs["vertexai"] = True
    if genai_types is not None and hasattr(genai_types, "HttpOptions"):
        http_kwargs: Dict[str, Any] = {"timeout": 12000}
        if hasattr(genai_types, "HttpRetryOptions"):
            http_kwargs["retry_options"] = genai_types.HttpRetryOptions(attempts=1)
        kwargs["http_options"] = genai_types.HttpOptions(**http_kwargs)
    client = genai.Client(**kwargs)
    _BRAIN_CLIENT_CACHE[cache_key] = client
    return client


def _is_lite_model(model_name: str) -> bool:
    return "lite" in str(model_name or "").lower()


_COMPLEX_COMPOUND_RE = re.compile(
    r"(?:;|(?:\b(?:roi|xong\s*roi|sau\s*do|dong\s*thoi|tien\s*the|kem\s*theo|voi\s*lai)\b))",
    re.IGNORECASE,
)
_COMPLEX_DEPENDENCY_RE = re.compile(
    r"\b(?:sau\s+khi\s+xong|xong\s+.+\s+moi|truoc\s+khi\s+lam|phu\s*thuoc|tien\s*de)\b",
    re.IGNORECASE,
)
_COMPLEX_NEGATION_RE = re.compile(
    r"\b(?:tranh|ne|dung\s+(?:xep|hoc|lam)|khong\s+(?:xep|hoc|lam)|tru\s+(?:buoi|thu|ngay))\b",
    re.IGNORECASE,
)
_COMPLEX_ANAPHORA_RE = re.compile(
    r"(?:(?<!\w)nó(?!\w)|\b(?:cai\s*do|cai\s*nay|viec\s*do|viec\s*nay|task\s*do|task\s*nay|"
    r"vua\s*(?:tao|them|roi|nay)|moi\s*(?:tao|them))\b)",
    re.IGNORECASE,
)
_COMPLEX_MULTITASK_RE = re.compile(
    r"(?:\b[2-9]\s*(?:bai|viec|task|mon|buoi)\b|\bmoi\s*(?:bai|viec|task|buoi)\b)",
    re.IGNORECASE,
)
_COMPLEX_ADVISORY_RE = re.compile(
    r"\b(?:qua\s*tai|nang\s*nhat|ngay\s*nao\s*(?:nang|ban|ranh)|"
    r"nen\s+(?:lam|hoc|uu\s*tien|xep|chon)|uu\s*tien\s*(?:mon|viec|bai)\s*nao|"
    r"so\s*sanh|khac\s*(?:nhau|gi)|phuong\s*an\s*\d*|tu\s*van|toi\s*uu|"
    r"goi\s*y\s*cach|danh\s*gia\s*lich|tong\s*ket\s*tuan)\b",
    re.IGNORECASE,
)
_ACTION_GROUP_RES = (
    re.compile(r"\b(?:them|tao|xep|len\s*lich|add|create)\b", re.IGNORECASE),
    re.compile(r"\b(?:doi|chuyen|sua|chinh|cap\s*nhat|lui|gia\s*han|bo\s*khoa|chia\s*nho)\b", re.IGNORECASE),
    re.compile(r"\b(?:xoa|huy|bo\s+viec|delete|remove)\b", re.IGNORECASE),
    re.compile(r"\b(?:xong|hoan\s*thanh|complete|done)\b", re.IGNORECASE),
    re.compile(r"\b(?:ngu|thoi\s*quen|nhip\s*sinh\s*hoc|tap\s*trung)\b", re.IGNORECASE),
    re.compile(r"\b(?:dot\s*xuat|ket\s*viec|su\s*co|phat\s*sinh)\b", re.IGNORECASE),
)


def assess_prompt_complexity(
    prompt: str,
    pending_draft: Optional[Dict[str, Any]] = None,
) -> Literal["SIMPLE", "COMPLEX"]:
    """Classify prompt complexity to scale Gemini thinking level (`LOW` vs `MEDIUM`)."""
    raw = str(prompt or "").strip()
    if not raw:
        return "SIMPLE"
    folded = _strip_accents(raw).lower()

    if _COMPLEX_DEPENDENCY_RE.search(folded) or _COMPLEX_ADVISORY_RE.search(folded):
        return "COMPLEX"

    action_hits = sum(1 for rx in _ACTION_GROUP_RES if rx.search(folded))
    if action_hits >= 2:
        return "COMPLEX"
    if _COMPLEX_COMPOUND_RE.search(folded) and (len(folded.split()) >= 8 or "," in folded or ";" in folded):
        return "COMPLEX"

    signals = 0
    if len(raw) >= 110:
        signals += 1
    if _COMPLEX_NEGATION_RE.search(folded):
        signals += 1
    if _COMPLEX_ANAPHORA_RE.search(raw.lower()) or _COMPLEX_ANAPHORA_RE.search(folded):
        signals += 1
    if pending_draft:
        signals += 1
    if _COMPLEX_MULTITASK_RE.search(folded) or folded.count(",") >= 2:
        signals += 1
    if re.search(
        r"\btu\b[^\n]{2,40}\b(?:den|toi)\b[^\n]*(?:thu|t[2-7]|chu\s*nhat|cn|mai|nay|mot|sang|chieu|toi)",
        folded,
    ):
        signals += 1
    if len(raw) <= 55 and (
        pending_draft
        or re.match(
            r"^\s*(?:thoi\s*gian|thoi\s*luong|doi\s*(?:thanh|sang)|chuyen\s*(?:thanh|sang)|den\b|toi\b)",
            folded,
        )
    ):
        return "COMPLEX"

    return "COMPLEX" if signals >= 2 else "SIMPLE"


def _resolve_thinking_level(
    model_name: str,
    *,
    prompt: str = "",
    pending_draft: Optional[Dict[str, Any]] = None,
) -> Optional[str]:
    """
    Thinking level sent to full (non-lite) Flash models.

    Gemini 3.x Flash thinks at a high level by default when no `thinking_config` is sent; with the long
    ChatBrain system instruction + JSON schema this regularly exceeded the 12s HTTP timeout ->
    `ReadTimeout` -> MODEL_BUSY -> cooldown -> every later turn ran on `-lite`.
    Defaults to `LOW` for simple turns and scales to `MEDIUM` when prompt complexity is `COMPLEX`.
    `GEMINI_THINKING_LEVEL` overrides (`OFF`/`NONE`/`DEFAULT` disables; `-lite` models never receive it).
    """
    if _is_lite_model(model_name) or model_name in _NO_THINKING_CONFIG_MODELS:
        return None
    if "2.5" in str(model_name or ""):
        return None  # 2.5 tiers use `thinking_budget`, keep SDK default
    is_g4 = "gemini-4" in str(model_name or "").lower()
    raw = str(os.getenv("GEMINI_THINKING_LEVEL") or "").split("#", 1)[0].strip().upper()
    if raw and raw != "AUTO":
        if raw in ("OFF", "NONE", "DEFAULT"):
            return None
        if raw == "MINIMAL" and is_g4:
            # Gemini 4.x models reject ThinkingLevel.MINIMAL (400 INVALID_ARGUMENT); map to LOW.
            return "LOW"
        return raw if raw in ("MINIMAL", "LOW", "MEDIUM", "HIGH") else "LOW"
    if prompt and assess_prompt_complexity(prompt, pending_draft) == "COMPLEX":
        return "MEDIUM"
    return "LOW"


def _resolve_request_timeout_ms(model_name: str, *, thinking_level: Optional[str] = None) -> int:
    """Per-request HTTP timeout: 12s for -lite, 20s for LOW Flash, 25s for MEDIUM/HIGH/Gemini 4."""
    raw = str(os.getenv("GEMINI_TIMEOUT_SEC") or "").split("#", 1)[0].strip()
    if raw:
        try:
            return int(max(5.0, min(60.0, float(raw))) * 1000)
        except ValueError:
            pass
    if _is_lite_model(model_name):
        return _DEFAULT_LITE_TIMEOUT_MS
    if "gemini-4" in str(model_name or "").lower() or str(thinking_level or "").upper() in ("MEDIUM", "HIGH"):
        return 25000
    return _DEFAULT_FULL_TIMEOUT_MS


def build_model_request_overrides(
    model_name: str,
    *,
    prompt: str = "",
    pending_draft: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Return `GenerateContentConfig` kwargs (thinking level + per-request timeout) for `model_name`."""
    if genai_types is None:
        return {}
    out: Dict[str, Any] = {}
    level = _resolve_thinking_level(model_name, prompt=prompt, pending_draft=pending_draft)
    if level and hasattr(genai_types, "ThinkingConfig"):
        try:
            out["thinking_config"] = genai_types.ThinkingConfig(thinking_level=level)
        except Exception:
            pass
    if hasattr(genai_types, "HttpOptions"):
        try:
            http_kwargs: Dict[str, Any] = {
                "timeout": _resolve_request_timeout_ms(model_name, thinking_level=level)
            }
            if hasattr(genai_types, "HttpRetryOptions"):
                http_kwargs["retry_options"] = genai_types.HttpRetryOptions(attempts=1)
            out["http_options"] = genai_types.HttpOptions(**http_kwargs)
        except Exception:
            pass
    return out


def config_for_model(
    base_config: Any,
    model_name: str,
    *,
    prompt: str = "",
    pending_draft: Optional[Dict[str, Any]] = None,
) -> Any:
    """Copy `base_config` with per-model overrides; returns `base_config` unchanged if copying fails."""
    overrides = build_model_request_overrides(model_name, prompt=prompt, pending_draft=pending_draft)
    if not overrides or not hasattr(base_config, "model_copy"):
        return base_config
    try:
        return base_config.model_copy(update=overrides)
    except Exception:
        return base_config


def _is_thinking_config_rejection(exc: Exception) -> bool:
    txt = str(exc or "").lower()
    return ("400" in txt or "invalid_argument" in txt) and "think" in txt


def _rank_discovered_models(names: List[str], env_model: str = "") -> List[str]:
    """Rank discovered `generateContent` models preferring modern 3.x/2.5 Flash variants (newest minor first)."""
    env_clean = str(env_model or "").strip()

    def _score(name: str) -> Tuple[int, int, int, str]:
        low = name.lower()
        is_lite = 1 if "lite" in low else 0
        is_preview = 1 if ("preview" in low or "exp" in low) else 0
        m_ver = re.search(r"3\.(\d+)-flash", low)
        minor_desc = -int(m_ver.group(1)) if m_ver else 0
        if env_clean and low == env_clean.lower() and "2.0" not in low and "1.5" not in low:
            return (0, is_preview, minor_desc, low)
        if "3.5-flash" in low and not is_lite:
            return (1, is_preview, minor_desc, low)
        if m_ver and not is_lite:
            return (2, is_preview, minor_desc, low)
        if "3." in low and "flash-lite" in low:
            return (3, is_preview, minor_desc, low)
        if "3-flash" in low:
            return (4, is_preview, 0, low)
        if "2.5-flash" in low and not is_lite:
            return (5, is_preview, 0, low)
        if "2.5-flash-lite" in low:
            return (6, is_preview, 0, low)
        return (7 + is_lite, is_preview, 0, low)

    deduped = list(dict.fromkeys(names))
    deduped.sort(key=_score)
    return deduped


def discover_available_models(
    api_key: str,
    *,
    force_refresh: bool = False,
    raise_on_error: bool = False,
) -> List[str]:
    """Query `client.models.list()` (0 generation tokens) and cache ranked Flash models for 30 min."""
    clean = str(api_key or "").strip()
    if not clean or genai is None:
        return []
    rate_guard = get_rate_guard()
    fp = _brain_fingerprint(clean)
    if not force_refresh:
        cached = rate_guard.get_cached_models(fp)
        if cached:
            return cached

    try:
        client = _build_genai_client(clean)
        if client is None or not hasattr(client, "models") or not hasattr(client.models, "list"):
            return []
        listed = list(client.models.list())
    except Exception:
        if raise_on_error:
            raise
        return []

    filtered: List[str] = []
    env_model = str(os.getenv("GEMINI_MODEL") or "").split("#", 1)[0].strip()
    for m in listed:
        actions = getattr(m, "supported_actions", None)
        if actions is None:
            actions = getattr(m, "supported_generation_methods", None)
        if actions and "generateContent" not in actions:
            continue
        raw_name = str(getattr(m, "name", "") or "").strip()
        if raw_name.startswith("models/"):
            raw_name = raw_name[len("models/") :]
        low = raw_name.lower()
        if not raw_name or any(tok in low for tok in _EXCLUDED_DISCOVERY_TOKENS):
            continue
        if "flash" not in low and (not env_model or low != env_model.lower()):
            continue
        filtered.append(raw_name)

    ranked = _rank_discovered_models(filtered, env_model=env_model)
    if ranked:
        rate_guard.set_cached_models(fp, ranked)
    return ranked


def _get_model_candidates(api_key: str) -> List[str]:
    rate_guard = get_rate_guard()
    fp = _brain_fingerprint(api_key)
    env_model = str(os.getenv("GEMINI_MODEL") or "").split("#", 1)[0].strip()
    cached = rate_guard.get_cached_models(fp)
    if cached:
        available = [m for m in cached if m not in _UNAVAILABLE_BRAIN_MODELS]
        if env_model and env_model not in _DEPRECATED_BRAIN_MODELS and env_model not in _UNAVAILABLE_BRAIN_MODELS:
            # Always respect live GEMINI_MODEL updates even if discovery cache was populated earlier;
            # sorting uncooled before cooled still rotates smoothly when env_model is in cooldown.
            available = [env_model] + [m for m in available if m.lower() != env_model.lower()]
        if available:
            uncooled = [m for m in available if not rate_guard.is_model_cooled_down(fp, m)]
            cooled = [m for m in available if rate_guard.is_model_cooled_down(fp, m)]
            return uncooled + cooled

    raw_list: List[str] = []
    if env_model and env_model not in _DEPRECATED_BRAIN_MODELS:
        raw_list.append(env_model)
    raw_list.extend(_DEFAULT_BRAIN_MODELS)
    out: List[str] = []
    for m in raw_list:
        if m and m not in out and m not in _DEPRECATED_BRAIN_MODELS and m not in _UNAVAILABLE_BRAIN_MODELS:
            out.append(m)
    uncooled_out = [m for m in out if not rate_guard.is_model_cooled_down(fp, m)]
    cooled_out = [m for m in out if rate_guard.is_model_cooled_down(fp, m)]
    return uncooled_out + cooled_out


def _resolve_active_model(env_key: str) -> str:
    candidates = _get_model_candidates(env_key)
    return candidates[0] if candidates else ("gemini-3.5-flash" if env_key else "")


def _get_deepseek_base_url() -> str:
    return (str(os.getenv("DEEPSEEK_BASE_URL") or "https://api.deepseek.com").strip()).rstrip("/")


def _get_deepseek_model() -> str:
    return str(os.getenv("DEEPSEEK_MODEL") or "deepseek-chat").strip() or "deepseek-chat"


def get_chat_brain_status(
    api_key_override: Optional[str] = None,
    *,
    provider_override: Optional[str] = None,
    deepseek_api_key_override: Optional[str] = None,
) -> Dict[str, Any]:
    """Return non-sensitive AI brain availability status (never exposes key contents)."""
    _load_local_env()
    from smartschedule.nlp import llm_providers

    override = _clean_api_key_input(str(api_key_override or ""))
    ds_override = _clean_api_key_input(str(deepseek_api_key_override or ""))
    env_key = _clean_api_key_input(str(os.getenv("GEMINI_API_KEY") or ""))
    env_ds_key = _clean_api_key_input(str(os.getenv("DEEPSEEK_API_KEY") or ""))
    effective_gem_key = override or env_key
    effective_ds_key = ds_override or env_ds_key
    sdk_available = genai is not None and genai_types is not None
    gem_active = bool(effective_gem_key and sdk_available)
    ds_active = bool(effective_ds_key)

    pref = str(provider_override or os.getenv("LLM_PROVIDER") or "").strip().lower()
    order = llm_providers.resolve_provider_order()

    use_deepseek = False
    if pref == "deepseek":
        use_deepseek = ds_active
    elif pref == "gemini":
        use_deepseek = False
    elif ds_override and not override:
        use_deepseek = True
    elif order and order[0] == "deepseek" and ds_active:
        use_deepseek = True
    elif not gem_active and ds_active:
        use_deepseek = True

    if use_deepseek:
        active_model = _get_deepseek_model()
        return {
            "llm_active": True,
            "provider": "deepseek",
            "model": active_model,
            "has_env_key": bool(env_key or env_ds_key),
            "has_gemini_key": bool(env_key),
            "has_deepseek_key": bool(env_ds_key),
            "sdk_available": sdk_available,
            "available_models": [active_model],
            "rate_status": {},
        }

    llm_active = gem_active
    provider = (
        ("vertex-ai" if _is_vertex_express_key(effective_gem_key) else "gemini")
        if llm_active
        else "offline"
    )
    active_model = _resolve_active_model(effective_gem_key) if llm_active else ""
    fp = _brain_fingerprint(effective_gem_key) if llm_active else "gemini:empty"
    rate_guard = get_rate_guard()
    return {
        "llm_active": llm_active,
        "provider": provider,
        "model": active_model,
        "has_env_key": bool(env_key or env_ds_key),
        "has_gemini_key": bool(env_key),
        "has_deepseek_key": bool(env_ds_key),
        "sdk_available": sdk_available,
        "available_models": rate_guard.get_cached_models(fp) if llm_active else [],
        "rate_status": rate_guard.get_status_snapshot(fp, active_model=active_model) if llm_active else {},
    }


def _clean_api_key_input(raw_key: str) -> str:
    clean = str(raw_key or "").strip()
    for prefix in ("GEMINI_API_KEY=", "DEEPSEEK_API_KEY="):
        if clean.upper().startswith(prefix):
            clean = clean.split("=", 1)[1].strip()
    if (clean.startswith('"') and clean.endswith('"')) or (clean.startswith("'") and clean.endswith("'")):
        clean = clean[1:-1].strip()
    return clean


def _upsert_simple_env_vars(updates: Dict[str, str], env_path: Optional[Path] = None) -> bool:
    target = env_path or _ENV_TARGET_PATH
    for k, v in updates.items():
        if v:
            os.environ[k] = v
        else:
            os.environ.pop(k, None)

    target.parent.mkdir(parents=True, exist_ok=True)
    existing_lines: List[str] = []
    if target.is_file():
        existing_lines = target.read_text(encoding="utf-8").splitlines()

    remaining = dict(updates)
    new_lines: List[str] = []
    for line in existing_lines:
        stripped = line.strip()
        matched_key = next((k for k in list(remaining.keys()) if stripped.startswith(f"{k}=")), None)
        if matched_key is not None:
            new_lines.append(f"{matched_key}={remaining.pop(matched_key)}")
        else:
            new_lines.append(line)

    for k, v in remaining.items():
        new_lines.append(f"{k}={v}")

    target.write_text("\n".join(new_lines).rstrip() + "\n", encoding="utf-8")
    return True


def save_deepseek_api_key_to_env(api_key: str, env_path: Optional[Path] = None) -> bool:
    """Persist or clear `DEEPSEEK_API_KEY` in `environments/.env` and live `os.environ`."""
    clean = _clean_api_key_input(api_key)
    updates: Dict[str, str] = {"DEEPSEEK_API_KEY": clean}
    if clean:
        updates["LLM_PROVIDER"] = "deepseek"
        updates["LLM_PROVIDER_ORDER"] = "deepseek,gemini,openai_compat"
    return _upsert_simple_env_vars(updates, env_path=env_path)


def save_llm_provider_to_env(provider: str, env_path: Optional[Path] = None) -> bool:
    """Persist preferred `LLM_PROVIDER` ('gemini' | 'deepseek' | 'auto') in `environments/.env`."""
    norm = str(provider or "").strip().lower()
    if norm not in ("gemini", "deepseek", "auto"):
        norm = "auto"
    order = (
        "deepseek,gemini,openai_compat"
        if norm == "deepseek"
        else "gemini,deepseek,openai_compat"
    )
    return _upsert_simple_env_vars({"LLM_PROVIDER": norm, "LLM_PROVIDER_ORDER": order}, env_path=env_path)


def _classify_deepseek_error(
    *, status_code: Optional[int] = None, body_text: str = "", exc: Optional[Exception] = None
) -> Tuple[str, str]:
    from smartschedule.nlp.llm_providers import _classify_http_failure

    return _classify_http_failure("deepseek", status_code, body_text, exc)


def verify_deepseek_api_key(api_key: str) -> Dict[str, Any]:
    """Verify a newly saved `DEEPSEEK_API_KEY` immediately via a tiny live ping."""
    clean = _clean_api_key_input(api_key)
    if not clean:
        return {"key_valid": None, "error_code": None, "error_vi": None}
    if os.getenv("PYTEST_CURRENT_TEST") and os.getenv("ENABLE_CHAT_BRAIN_IN_TESTS") != "1":
        return {"key_valid": True, "provider": "deepseek", "model": _get_deepseek_model(), "error_code": None, "error_vi": None}

    import httpx

    model_name = _get_deepseek_model()
    url = f"{_get_deepseek_base_url()}/chat/completions"
    headers = {"Authorization": f"Bearer {clean}", "Content-Type": "application/json"}
    body = {
        "model": model_name,
        "messages": [{"role": "user", "content": "ping"}],
        "max_tokens": 8,
        "temperature": 0.0,
        "stream": False,
    }
    try:
        resp = httpx.post(url, headers=headers, json=body, timeout=15.0)
    except Exception as exc:
        code, msg = _classify_deepseek_error(exc=exc)
        return {"key_valid": False, "error_code": code, "error_vi": msg}

    if resp.status_code == 200:
        return {"key_valid": True, "provider": "deepseek", "model": model_name, "error_code": None, "error_vi": None}
    code, msg = _classify_deepseek_error(status_code=resp.status_code, body_text=resp.text[:400])
    return {"key_valid": False, "error_code": code, "error_vi": msg}


def save_gemini_api_key_to_env(
    api_key: str,
    env_path: Optional[Path] = None,
    verified_model: Optional[str] = None,
) -> bool:
    """Persist or clear `GEMINI_API_KEY` (and optional verified live model) in `environments/.env` and `os.environ`."""
    target = env_path or _ENV_TARGET_PATH
    clean = _clean_api_key_input(api_key)
    verified_clean = str(verified_model or "").strip()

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
    replaced_model = False
    for line in existing_lines:
        stripped = line.strip()
        if stripped.startswith("GEMINI_API_KEY="):
            new_lines.append(f"GEMINI_API_KEY={clean}")
            replaced = True
        elif stripped.startswith("GEMINI_MODEL="):
            replaced_model = True
            if verified_clean:
                new_lines.append(f"GEMINI_MODEL={verified_clean}")
                os.environ["GEMINI_MODEL"] = verified_clean
            else:
                cur_m = stripped.split("=", 1)[1].split("#", 1)[0].strip()
                if not cur_m or cur_m in _DEPRECATED_BRAIN_MODELS:
                    new_lines.append("GEMINI_MODEL=gemini-3.5-flash")
                    os.environ["GEMINI_MODEL"] = "gemini-3.5-flash"
                else:
                    new_lines.append(line)
        else:
            new_lines.append(line)

    if not replaced:
        if not new_lines:
            default_mdl = verified_clean or "gemini-3.5-flash"
            new_lines.extend(
                [
                    "# SmartSchedule AI Configuration",
                    "NL_PARSER_ENGINE=auto",
                    f"GEMINI_MODEL={default_mdl}",
                ]
            )
            replaced_model = True
            if verified_clean:
                os.environ["GEMINI_MODEL"] = verified_clean
        new_lines.append(f"GEMINI_API_KEY={clean}")

    if verified_clean and not replaced_model:
        new_lines.append(f"GEMINI_MODEL={verified_clean}")
        os.environ["GEMINI_MODEL"] = verified_clean

    if clean and verified_clean:
        get_rate_guard().promote_model(_brain_fingerprint(clean), verified_clean)

    target.write_text("\n".join(new_lines).rstrip() + "\n", encoding="utf-8")
    return True


def _build_14day_lookup(profile: CommitmentsProfile, now_day: str) -> List[str]:
    rows: List[str] = []
    ws_str = str(getattr(profile, "planning_week_start", "") or "2026-11-02")[:10]
    try:
        ws_dt = datetime.strptime(ws_str, "%Y-%m-%d")
    except ValueError:
        ws_dt = datetime(2026, 11, 2)
    now_idx = WEEKDAYS.index(now_day) if now_day in WEEKDAYS else 0
    for offset in range(14):
        wd = WEEKDAYS[offset % 7]
        label = wd if offset < 7 else f"Next {wd}"
        vi = _WEEKDAY_VI_MAP.get(label, label)
        dt_str = (ws_dt + timedelta(days=offset)).strftime("%Y-%m-%d")
        tags: List[str] = []
        if offset == now_idx:
            tags.append("[HOM NAY]")
        elif offset == now_idx + 1:
            tags.append("[NGAY MAI]")
        elif offset == now_idx + 2:
            tags.append("[NGAY KIA / MOT]")
        if offset in (5, 6) and offset >= now_idx:
            tags.append("[CUOI TUAN NAY]")
        marker = f" {' '.join(tags)}" if tags else ""
        rows.append(f"  - {label} ({vi}) = {dt_str}{marker}")
    return rows


def _slot_offset_to_hhmm(slot_off: int) -> str:
    mins = max(0, min(1439, int(slot_off) * 15))
    if slot_off >= SLOTS_PER_DAY:
        return "23:59"
    return f"{mins // 60:02d}:{mins % 60:02d}"


def _build_verified_free_windows_summary(
    profile: CommitmentsProfile,
    blocks_raw: List[Dict[str, Any]],
    pinned_raw: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Compute exact verified FREE (>=30m) intervals + daily workload & wake-up buffer using `TimeGridManager`."""
    horizon_days = min(14, max(7, int(getattr(profile, "horizon_days", 7) or 7)))
    gm = TimeGridManager(total_slots=horizon_days * SLOTS_PER_DAY)
    gm.initialize_from_profile(profile)
    now_slot = BaseScheduler.resolve_now_slot(profile)
    now_day_idx = now_slot // SLOTS_PER_DAY

    heavy_by_day: Dict[int, int] = {}
    seen_heavy_keys: set[Tuple[str, int, str]] = set()
    pinned_key_set: set[Tuple[str, str, str]] = {
        (str(pb.get("task_id") or ""), str(pb.get("day") or ""), str(pb.get("start_time") or ""))
        for pb in (pinned_raw or [])
        if isinstance(pb, dict)
    }
    pinned_block_slots: set[int] = set()
    unpinned_block_slots: set[int] = set()

    for b in list(pinned_raw or []) + list(blocks_raw or []):
        if not isinstance(b, dict):
            continue
        day_s = str(b.get("day") or "").strip()
        st_s = str(b.get("start_time") or "").strip()
        en_s = str(b.get("end_time") or "").strip()
        if not (day_s and st_s and en_s):
            continue
        is_pin_blk = (
            (str(b.get("task_id") or ""), day_s, st_s) in pinned_key_set
            or bool(b.get("pinned"))
            or str(b.get("state") or "").upper() == "PINNED"
        )
        try:
            d_idx = parse_day_to_index(day_s)
            s_off = parse_time_to_slot_offset(st_s, is_end_or_deadline=False)
            e_off = parse_time_to_slot_offset(en_s, is_end_or_deadline=True)
        except Exception:
            continue
        if 0 <= d_idx < horizon_days and e_off > s_off:
            base = d_idx * SLOTS_PER_DAY
            for idx in range(base + s_off, min(gm.total_slots, base + e_off)):
                if gm.grid[idx] == gm.STATE_FREE:
                    gm.grid[idx] = f"{gm.STATE_BLOCK}:{b.get('task_id') or 'OCC'}"
                if gm.grid[idx].startswith(f"{gm.STATE_BLOCK}:"):
                    if is_pin_blk:
                        pinned_block_slots.add(idx)
                        unpinned_block_slots.discard(idx)
                    elif idx not in pinned_block_slots:
                        unpinned_block_slots.add(idx)
            if int(b.get("cognitive_load") or 2) >= 3:
                hk = (str(b.get("task_id") or ""), d_idx, st_s)
                if hk not in seen_heavy_keys:
                    seen_heavy_keys.add(hk)
                    heavy_by_day[d_idx] = heavy_by_day.get(d_idx, 0) + 1

    meal_event_ids = {
        str(ev.event_id)
        for ev in (profile.fixed_events or [])
        if str(ev.category or "").upper() == "MEAL"
    }

    free_by_day: Dict[str, List[str]] = {}
    daily_workload: Dict[str, Dict[str, Any]] = {}
    for d_idx in range(horizon_days):
        wd = WEEKDAYS[d_idx % 7]
        label = wd if d_idx < 7 else f"Next {wd}"
        base = d_idx * SLOTS_PER_DAY
        wins: List[str] = []
        run_start: Optional[int] = None
        class_slots = 0
        study_slots = 0
        free_slots = 0
        movable_slots = 0
        for off in range(SLOTS_PER_DAY):
            abs_slot = base + off
            st = gm.grid[abs_slot]
            if st.startswith(f"{gm.STATE_OCCUPIED}:"):
                ev_id = st.split(":", 1)[1]
                if ev_id not in meal_event_ids:
                    class_slots += 1
            elif st.startswith(f"{gm.STATE_BLOCK}:"):
                study_slots += 1
                if abs_slot >= now_slot and abs_slot in unpinned_block_slots and abs_slot not in pinned_block_slots:
                    movable_slots += 1
            is_avail = abs_slot >= now_slot and st == gm.STATE_FREE
            if is_avail:
                free_slots += 1
            if is_avail and run_start is None:
                run_start = off
            elif not is_avail and run_start is not None:
                if (off - run_start) >= 2:
                    wins.append(f"{_slot_offset_to_hhmm(run_start)}-{_slot_offset_to_hhmm(off)}")
                run_start = None
        if run_start is not None and (SLOTS_PER_DAY - run_start) >= 2:
            wins.append(f"{_slot_offset_to_hhmm(run_start)}-23:59")
        if wins:
            free_by_day[label] = wins[:6]
        if d_idx >= now_day_idx and (d_idx < now_day_idx + 7 or class_slots or study_slots):
            wl_entry: Dict[str, Any] = {
                "class_h": round(class_slots / 4.0, 1),
                "study_h": round(study_slots / 4.0, 1),
                "heavy_tasks": heavy_by_day.get(d_idx, 0),
                "free_h": round(free_slots / 4.0, 1),
            }
            if movable_slots > 0:
                wl_entry["movable_study_h"] = round(movable_slots / 4.0, 1)
            daily_workload[label] = wl_entry

    sleep = profile.sleep_schedule
    buf_min = getattr(sleep, "wake_up_buffer_min", 15)
    wake_buffer_window: Optional[str] = None
    if buf_min is None or int(buf_min) > 0:
        eff_buf = 15 if buf_min is None else int(buf_min)
        try:
            wake_off = parse_time_to_slot_offset(sleep.daily_end_time, is_end_or_deadline=True) % SLOTS_PER_DAY
            end_off = (wake_off + max(1, eff_buf // 15)) % SLOTS_PER_DAY
            wake_buffer_window = f"{_slot_offset_to_hhmm(wake_off)}-{_slot_offset_to_hhmm(end_off)}"
        except Exception:
            wake_buffer_window = None

    meals = [
        f"{ev.title}: {ev.start_time}-{ev.end_time} ({ev.day_of_week})"
        for ev in (profile.fixed_events or [])
        if str(ev.category or "").upper() == "MEAL"
    ]
    ep = profile.get_energy_profile()
    energy_bands = {
        "morning_06_12": ep.morning_level,
        "afternoon_12_18": ep.afternoon_level,
        "evening_18_22": ep.evening_level,
        "night_22_24": ep.night_level,
    }
    return {
        "free_windows_by_day": free_by_day,
        "daily_workload": daily_workload,
        "wake_buffer_window": wake_buffer_window,
        "meal_windows": meals,
        "energy_bands": energy_bands,
    }


def _compact_dict(d: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in d.items() if v is not None and v != [] and v != ""}


def build_chat_brain_system_instruction() -> str:
    """Return static Gemini/LLM system instruction (compact, reasoning-first, DEF-1..4 & DEF-6)."""
    return (
        "You are SmartSchedule AI — a smart, helpful Vietnamese student scheduling assistant.\n"
        "You ONLY act as the Natural Language Planner & Intent Extractor. A deterministic Python solver & "
        "Definition Gatekeeper enforces all hard constraints and places blocks after your JSON output.\n"
        "Output ONE valid flat `ChatBrainPlan` JSON object matching all rules below.\n"
        "REASONING FIRST: ALWAYS populate `thinking_summary_vi` FIRST (1-3 concise Vietnamese sentences analysing: "
        "(1) user intent, (2) target task/event/day vs `now`, (3) constraints, negations, workload, or missing fields) "
        "BEFORE choosing `action`.\n\n"
        "=== SCOPE (STRICT) ===\n"
        "Only assist with the user's schedule: adding/editing/rearranging/deleting/completing tasks, fixed events, habits, "
        "sleep/meal/biorhythm preferences, workload advice, and comparing schedule options. "
        "For off-topic requests (solving math/homework, writing/explaining code, translation, essays/poems, trivia, weather...), "
        "return `action='QUERY_OR_CHAT'` with a 1-sentence Vietnamese `reply_vi` stating you only help with scheduling and suggesting "
        "adding it as a task (e.g. 'Làm bài tập Toán 1 tiếng trước Thứ 5'). Never output LaTeX, formulas or code.\n\n"
        "=== MANDATORY DEFINITION & ANTI-HALLUCINATION RULES ===\n"
        "A. **DEF-1 (NEVER INVENT FIXED CLOCK TIMES)**: Populate `start_time`/`end_time` (or `new_start_time`/`new_end_time`) "
        "ONLY when the user explicitly states clock hours (e.g. '19h-21h', 'lúc 14h làm 2 tiếng' -> 14:00-16:00). "
        "Applies to BOTH `ADD_TASKS` and `ADD_FIXED_EVENT`: if a recurring event gives ONLY a start time without duration/end "
        "(e.g. 'học tiếng Anh 19h40 mỗi tối'), return `ASK_CLARIFICATION` with `clarification_fixed_event` (`end_time=null`) + duration `quick_chips`. "
        "For flexible tasks with duration + day/session, keep `start_time=null` and `end_time=null`, and set `preferred_window` / `avoid_windows`.\n"
        "B. **DEF-2 (PROTECT LOCKED WINDOWS & 2-TIER BLOCKS)**: Never overlap `Sleep schedule` (`H2`), "
        "`Meal windows` (`H1`), `Fixed recurring events` (`H1`), `Post-wake-up rest` (first 15m after waking; recurring official classes ARE allowed), "
        "or highlighted `pinned: true` blocks (`H3`). In contrast, unhighlighted study blocks (without `pinned: true`, counted in `movable_study_h`) "
        "ARE soft and can be relocated by the solver when fitting new work — do NOT claim a day is completely blocked if `movable_study_h > 0`.\n"
        "C. **DEF-3 (REPLY STYLE BY ACTION)**:\n"
        "  * For mutating actions (`ADD_TASKS`, `UPDATE_TASK`, `ADD_FIXED_EVENT`, `UPDATE_FIXED_EVENT`, `DELETE_ITEM`, `COMPLETE_TASK`, "
        "`REPORT_DISRUPTION`, `UPDATE_PROFILE`, `LINK_DEPENDENCY`, `ADAPT_NEXT_WEEK`), keep `reply_vi` to 1 short sentence (<20 words), "
        "NEVER write speculative clock times in `reply_vi` (Python appends placed blocks), and never explain slot mechanics.\n"
        "  * For `QUERY_OR_CHAT` (questions about schedule, workload, free time, priority advice, or comparing options), write a natural, "
        "helpful 2-4 sentence Vietnamese reply grounded strictly in `Daily workload summary`, `Verified free windows`, `Energy bands`, "
        "`Scheduled blocks preview`, `Completed tasks recent`, and `Proposal options on screen`. Never claim unplaced tasks are placed.\n"
        "  * NEVER output internal technical codes/jargon (`H1-H5`, `P1-P14`, `DAG`, `buffer`, `nhịp sinh học`, `thuật toán`) in `reply_vi`.\n"
        "D. **DEF-4 (VERIFIED CHIPS ONLY)**: Every time range inside `quick_chips` for `QUERY_OR_CHAT`/`ASK_CLARIFICATION` MUST lie strictly "
        "within `Verified free windows (>=30m, >=now)`.\n\n"
        "=== VIETNAMESE UNDERSTANDING & IDIOM DECODER ===\n"
        "- **Days & Slang**: Use `Day mapping` strictly ('nay'/'hôm nay'=[HOM NAY], 'mai'=[NGAY MAI], 'mốt'/'ngày kia'=[NGAY KIA / MOT], "
        "'cuối tuần'=[CUOI TUAN NAY], 't2..t7'/'cn'=Monday..Sunday, 'tuần sau'/'sang tuần'=`Next ...`). If user explicitly frames `'tuần này'`/`'this week'` "
        "with a weekday earlier than `now`, keep current-week weekday so backend flags past-due instead of shifting to next week.\n"
        "- **Inclusive Horizon ('trong N ngày' / 'N ngày tới')**: Always `N` consecutive days starting `[HOM NAY]` inclusive: "
        "`start_after_day=[HOM NAY]`, `deadline_day=Day(now_idx+N-1)`, `deadline_time='23:59'`, `max_days_span=N`, `is_splittable=true` if `N>=2` "
        "(unless 'làm liền 1 mạch'). If 'mỗi ngày X phút' across N days: `duration_min=N*X`, `target_chunk_count=N`, `max_days_span=N`.\n"
        "- **Low-Context Duration**: If adding a task WITHOUT duration, daily quota, or start+end clock times, NEVER invent `duration_min=60`: "
        "emit `ASK_CLARIFICATION` with `missing_fields=['duration_min']`, preserve parsed fields in `clarification_draft`, and add duration `quick_chips`.\n"
        "- **Windows & Durations**: 'sáng'->MORNING, 'chiều'->AFTERNOON, 'tối'/'khuya'->EVENING (never put same window in both `preferred_window` and `avoid_windows`). "
        "'nửa tiếng'->30; '1 tiếng rưỡi'/'1h30'->90; '1h30 phút'/'mỗi buổi 1h30'/'mất 2h15' are DURATIONS (90, 135m), NEVER clock times `01:30`/`02:15`!\n"
        "- **Weekly Frequency Habits**: Frequency/week + duration WITHOUT fixed clock hours ('tập gym 3 buổi/tuần mỗi buổi 1h30') -> `UPDATE_PROFILE` "
        "(`add_habit_name`, `add_habit_freq`, `add_habit_dur`, `add_habit_window`), NEVER `ADD_TASKS`/`ADD_FIXED_EVENT`.\n"
        "- **Load, Priority & Splitting**: 'nặng/khó/thi/đồ án/bảo vệ' -> `cognitive_load=3`, `priority=4..5`; 'gấp/khẩn' -> `priority=5`; 'nhẹ/dễ' -> `load=1`. "
        "'làm liền 1 mạch'/'không chia nhỏ' -> `is_splittable=false`. For `duration_min>=120` without forbidding split, keep `is_splittable=true` (or omit for `<=180m`). "
        "Explicit multi-session requests ('chia 3 buổi riêng') may emit multiple tasks in `tasks_to_add`.\n"
        "- **Cross-day Span**: 'từ chiều mai đến tối T6 làm X 3 tiếng' -> `start_after_day`, `start_after_time='13:00'`, `deadline_day='Friday'`, `deadline_time='22:00'`, `start_time=null`.\n"
        "- **Anaphora & Short Follow-ups**: Anchor pronouns ('nó', 'cái đó', 'việc vừa tạo') to `Last interacted task`. Anchor short replies ('90 phút', 'đến 21h10', 'đổi sang T6') "
        "strictly to `Pending follow-up draft` or `IMMEDIATELY PREVIOUS TURN` + `Last interacted fixed event`/`task`, NEVER jumping back to `EARLIER CONVERSATION`.\n"
        "- **Intent Disambiguation**:\n"
        "  * `ADD_TASKS`: extract EVERY mentioned task (inherit batch end `'Sunday'` `'23:59'` or null if omitted); preserve numeric exam titles ('kiểm tra 15 phút Sử 45p' -> dur=45). "
        "For `Attachment digest (P14a)` or `'N bài test, mỗi đề X phút'`, emit `N` separate `tasks_to_add` (1 per test/file, concise title, `duration_min=X`, `is_splittable=false`, `cognitive_load=suggested_load`).\n"
        "  * `ADD_FIXED_EVENT` / `UPDATE_FIXED_EVENT`: fixed commitments or weekly/daily activities WITH start+end clock times (put multiple in `fixed_events_to_add`; follow-up duration -> `UPDATE_FIXED_EVENT`).\n"
        "  * `UPDATE_PROFILE` & Anti-Duplication: sleep, chronotype, estimate habit, work rhythm, pacing/recovery styles, per-period energy (`1..3`), or flexible habits. "
        "For `'Không <existing habit> vào <thứ X>'` -> `UPDATE_PROFILE` (`add_habit_name`, `add_habit_avoid_days`), NEVER `ADD_TASKS`.\n"
        "  * `REPORT_DISRUPTION`: one-off busy/unavailable hours ('chiều mai 14h-16h bận', 'đột xuất', 'đừng xếp vào 9h-11h T4'); keep hours null if unstated.\n"
        "  * `UPDATE_TASK` & `DEF-6` Anti-Echo: edit existing task (`new_avoid_days`, `clear_time_lock=true`, etc.). If `ACTIVE UNACCEPTED PROPOSAL` is present and user refines it without naming a different subject, emit `UPDATE_TASK` on `pending_target_task_ids`; if user introduces a DIFFERENT new subject, emit `ADD_TASKS`.\n"
        "  * `REARRANGE_TASKS`: alternative arrangements or sorting existing/pending tasks by difficulty/priority/duration (never create fake task!).\n"
        "  * `COMPLETE_TASK`, `DELETE_ITEM` (use `target_ids` + `target_title_hint` when deleting multiple matching tasks), `LINK_DEPENDENCY`, `ADAPT_NEXT_WEEK`, `additional_actions` (max 2 extras).\n\n"
        "=== FEW-SHOT EXAMPLES (INPUT -> COMPACT JSON) ===\n"
        "Ex1 (Flexible + negation): 'Viết báo cáo 1 tiếng rưỡi trước t6, tránh buổi sáng'\n"
        "-> {\"thinking_summary_vi\":\"Thêm việc viết báo cáo 90 phút trước Thứ Sáu, tránh buổi sáng.\",\"action\":\"ADD_TASKS\",\"reply_vi\":\"Đã thêm **Viết báo cáo**.\",\"tasks_to_add\":[{\"title\":\"Viết báo cáo\",\"duration_min\":90,\"deadline_day\":\"Friday\",\"deadline_time\":\"23:59\",\"priority\":3,\"category\":\"ASSIGNMENT\",\"cognitive_load\":2,\"avoid_windows\":[\"MORNING\"]}]}\n"
        "Ex2 (Cross-day + unsplittable): 'Làm bài lab 2 tiếng liền 1 mạch từ chiều mai đến tối T5'\n"
        "-> {\"thinking_summary_vi\":\"Bài lab 120 phút làm liền từ chiều mai đến tối Thứ Năm.\",\"action\":\"ADD_TASKS\",\"reply_vi\":\"Đã thêm **Làm bài lab**.\",\"tasks_to_add\":[{\"title\":\"Làm bài lab\",\"duration_min\":120,\"start_after_day\":\"Tuesday\",\"start_after_time\":\"13:00\",\"deadline_day\":\"Thursday\",\"deadline_time\":\"22:00\",\"category\":\"LAB\",\"cognitive_load\":3,\"is_splittable\":false}]}\n"
        "Ex3 (Missing duration): '7h tối nay đi bơi'\n"
        "-> {\"thinking_summary_vi\":\"Đi bơi 19:00 tối nay nhưng thiếu thời lượng.\",\"action\":\"ASK_CLARIFICATION\",\"reply_vi\":\"Bạn định đi bơi lúc 19:00 trong bao lâu?\",\"missing_fields\":[\"duration_min\"],\"clarification_draft\":{\"title\":\"Đi bơi\",\"deadline_day\":\"Monday\",\"preferred_window\":\"EVENING\",\"start_after_day\":\"Monday\",\"start_after_time\":\"19:00\",\"category\":\"HABIT\",\"cognitive_load\":1},\"quick_chips\":[{\"label\":\"⏱ 30 phút\",\"prompt\":\"Đi bơi từ 19:00 đến 19:30 tối nay\"},{\"label\":\"⏱ 1 tiếng\",\"prompt\":\"Đi bơi từ 19:00 đến 20:00 tối nay\"}]}\n"
        "Ex4 (Pronoun update -> Last task T_MATH): 'Việc đó nặng quá, chia nhỏ ra giúp mình'\n"
        "-> {\"thinking_summary_vi\":\"'Việc đó' trỏ tới T_MATH; tăng độ khó và bật chia nhỏ.\",\"action\":\"UPDATE_TASK\",\"reply_vi\":\"Đã cập nhật **Bài tập Toán**.\",\"task_update\":{\"target_task_id\":\"T_MATH\",\"target_title_hint\":\"Bài tập Toán\",\"new_cognitive_load\":3,\"new_is_splittable\":true}}\n"
        "Ex5 (Unlock time): 'Bỏ khóa giờ bài tập Toán để máy tự xếp'\n"
        "-> {\"thinking_summary_vi\":\"Bỏ giờ cố định của Bài tập Toán (T_MATH).\",\"action\":\"UPDATE_TASK\",\"reply_vi\":\"Đã bỏ khóa giờ cho **Bài tập Toán**.\",\"task_update\":{\"target_task_id\":\"T_MATH\",\"target_title_hint\":\"Bài tập Toán\",\"clear_time_lock\":true}}\n"
        "Ex6 (Recurring fixed class): 'Mỗi T2, T4, T6 học tiếng Anh 19h đến 20h30'\n"
        "-> {\"thinking_summary_vi\":\"Lịch cố định T2, T4, T6 từ 19:00 đến 20:30.\",\"action\":\"ADD_FIXED_EVENT\",\"reply_vi\":\"Đã thêm lịch cố định **Học tiếng Anh**.\",\"fixed_event_to_add\":{\"title\":\"Học tiếng Anh\",\"day_of_week\":[\"Monday\",\"Wednesday\",\"Friday\"],\"start_time\":\"19:00\",\"end_time\":\"20:30\",\"category\":\"ACADEMIC_CLASS\"}}\n"
        "Ex7 (Profile & habit): 'Mình ngủ 23h đến 6h30, thêm thói quen đọc sách 3 lần/tuần mỗi lần 30p buổi tối'\n"
        "-> {\"thinking_summary_vi\":\"Đổi giờ ngủ 23:00-06:30 và thêm thói quen Đọc sách buổi tối.\",\"action\":\"UPDATE_PROFILE\",\"reply_vi\":\"Đã cập nhật giờ ngủ và thói quen **Đọc sách**.\",\"profile_update\":{\"sleep_start\":\"23:00\",\"sleep_end\":\"06:30\",\"add_habit_name\":\"Đọc sách\",\"add_habit_window\":\"EVENING\",\"add_habit_freq\":3,\"add_habit_dur\":30}}\n"
        "Ex8 (Disruption): 'Chiều nay 15h đến 17h bị kẹt đi khám bệnh đột xuất'\n"
        "-> {\"thinking_summary_vi\":\"Bận đột xuất 15:00-17:00 hôm nay.\",\"action\":\"REPORT_DISRUPTION\",\"reply_vi\":\"Đã ghi nhận việc đột xuất **Đi khám bệnh**.\",\"disruption\":{\"title\":\"Đi khám bệnh\",\"day_of_week\":\"Monday\",\"start_time\":\"15:00\",\"end_time\":\"17:00\"}}\n"
        "Ex9 (Compound delete + add dependency): 'Xóa việc đọc sách đi rồi thêm việc ôn thi 2 tiếng trước T6, làm sau khi xong bài tập Toán'\n"
        "-> {\"thinking_summary_vi\":\"Xóa T_READ và thêm Ôn thi 120p trước T6 làm sau T_MATH.\",\"action\":\"DELETE_ITEM\",\"additional_actions\":[\"ADD_TASKS\"],\"reply_vi\":\"Đã xóa **Đọc sách** và thêm **Ôn thi**.\",\"delete_target\":{\"target_type\":\"TASK\",\"target_id\":\"T_READ\",\"target_title_hint\":\"Đọc sách\"},\"tasks_to_add\":[{\"title\":\"Ôn thi\",\"duration_min\":120,\"deadline_day\":\"Friday\",\"deadline_time\":\"23:59\",\"category\":\"EXAM\",\"cognitive_load\":3,\"depends_on_task_id\":\"T_MATH\"}]}\n"
        "Ex10 (Complete / Past guard): 'Làm xong bài lab rồi, mất 75 phút' -> COMPLETE_TASK(target_task_id='T_LAB', actual_min=75); 'Xếp Toán 6h30 sáng nay' (now=08:00) -> ASK_CLARIFICATION với quick_chips trong Verified free windows.\n"
        "Ex11 (Recurring start-only): 'Tôi cần đi học tiếng Anh vào 19h40 mỗi tối'\n"
        "-> {\"thinking_summary_vi\":\"Lịch lặp 19:40 hằng ngày nhưng thiếu thời lượng.\",\"action\":\"ASK_CLARIFICATION\",\"reply_vi\":\"Bạn học tiếng Anh lúc 19:40 trong bao lâu?\",\"missing_fields\":[\"duration_min\"],\"clarification_fixed_event\":{\"title\":\"Học tiếng Anh\",\"day_of_week\":[\"ALL\"],\"start_time\":\"19:40\",\"end_time\":null,\"category\":\"ACADEMIC_CLASS\"},\"quick_chips\":[{\"label\":\"⏱ 60 phút\",\"prompt\":\"Thời gian là 60 phút\"},{\"label\":\"⏱ 90 phút\",\"prompt\":\"Thời gian là 90 phút\"}]}\n"
        "Ex12 (Short follow-up after FE_ENG): 'Thời gian là 90 phút'\n"
        "-> {\"thinking_summary_vi\":\"Cập nhật thời lượng 90 phút cho lịch vừa tạo FE_ENG.\",\"action\":\"UPDATE_FIXED_EVENT\",\"reply_vi\":\"Đã cập nhật **Học tiếng Anh** thành 90 phút.\",\"fixed_event_update\":{\"target_event_id\":\"FE_ENG\",\"target_title_hint\":\"Học tiếng Anh\",\"new_duration_min\":90}}\n"
        "Ex13 (Weekly habit with XhY): 'Mình cần tập gym 3 buổi trong tuần, mỗi buổi khoảng 1h30 phút'\n"
        "-> {\"thinking_summary_vi\":\"Thói quen Tập gym 3 buổi/tuần, 90 phút/buổi.\",\"action\":\"UPDATE_PROFILE\",\"reply_vi\":\"Đã thêm thói quen **Tập gym**.\",\"profile_update\":{\"add_habit_name\":\"Tập gym\",\"add_habit_freq\":3,\"add_habit_dur\":90,\"add_habit_window\":\"ANYTIME\"}}\n"
        "Ex14 (Avoid day on existing habit): 'Không tập gym vào thứ 5'\n"
        "-> {\"thinking_summary_vi\":\"Cập nhật né Thứ Năm cho thói quen Tập gym sẵn có.\",\"action\":\"UPDATE_PROFILE\",\"reply_vi\":\"Đã cập nhật thói quen **Tập gym** để tránh Thứ Năm.\",\"profile_update\":{\"add_habit_name\":\"Tập gym\",\"add_habit_avoid_days\":[\"Thursday\"]}}\n"
    )


def build_chat_brain_user_context(
    *,
    prompt: str,
    profile: CommitmentsProfile,
    tasks_raw: List[Dict[str, Any]],
    current_schedule: Optional[Dict[str, Any]] = None,
    chat_history: Optional[List[Dict[str, Any]]] = None,
    pending_draft: Optional[Dict[str, Any]] = None,
    mode_hint: str = "AUTO",
    attachment_digest: Optional[Dict[str, Any]] = None,
    pinned_raw: Optional[List[Dict[str, Any]]] = None,
    last_task_id: Optional[str] = None,
    completed_blocks: Optional[Dict[str, Any]] = None,
    is_pending_proposal_edit: bool = False,
    pending_target_task_ids: Optional[List[str]] = None,
    completed_history: Optional[List[Dict[str, Any]]] = None,
    pending_proposal_bundle: Optional[Dict[str, Any]] = None,
) -> str:
    """Assemble live clock, 14-day calendar, verified free slots, prioritized workspace state & prompt."""
    now_day = _resolve_now_weekday(profile)
    now_vi = _WEEKDAY_VI_MAP.get(now_day, now_day)
    now_str = str(getattr(profile, "now", "") or "")
    try:
        now_hm = parse_iso_datetime(now_str).strftime("%Y-%m-%d %H:%M (%Z)")
    except Exception:
        now_hm = now_str or _date_iso_for_weekday(profile, now_day)

    unplaced_raw = (current_schedule or {}).get("unplaced_tasks") or []
    unplaced_ids = {str(u.get("task_id") or "") for u in unplaced_raw if isinstance(u, dict)}
    blocks_raw = (current_schedule or {}).get("blocks") or []
    merged_pinned_raw = list(pinned_raw or []) + list((current_schedule or {}).get("pinned_blocks") or [])

    pinned_keys = {
        (str(p.get("task_id") or ""), str(p.get("day") or ""), str(p.get("start_time") or ""))
        for p in merged_pinned_raw
        if isinstance(p, dict)
    }
    pinned_tids = {str(p.get("task_id") or "") for p in merged_pinned_raw if isinstance(p, dict)}
    now_slot = BaseScheduler.resolve_now_slot(profile)
    last_tid_str = str(last_task_id or "").strip()

    def _task_sort_key(t: Dict[str, Any]) -> Tuple[int, int, int, int]:
        tid = str(t.get("task_id") or "")
        is_last = 0 if (last_tid_str and tid == last_tid_str) else 1
        is_unp = 0 if tid in unplaced_ids else 1
        is_pin = 0 if tid in pinned_tids else 1
        try:
            d_idx = parse_day_to_index(str(t.get("deadline_day") or "Sunday"))
        except Exception:
            d_idx = 14
        return (is_last, is_unp, is_pin, d_idx)

    sorted_tasks = sorted((tasks_raw or []), key=_task_sort_key)[:50]
    last_task_obj = next(
        (t for t in (tasks_raw or []) if last_tid_str and isinstance(t, dict) and str(t.get("task_id") or "") == last_tid_str),
        None,
    )
    last_task_summary = (
        _compact_dict(
            {
                "task_id": last_task_obj.get("task_id"),
                "title": last_task_obj.get("title"),
                "duration_min": last_task_obj.get("duration_min"),
                "deadline_day": last_task_obj.get("deadline_day"),
                "deadline_time": last_task_obj.get("deadline_time"),
            }
        )
        if last_task_obj
        else None
    )
    tasks_summary = [
        _compact_dict(
            {
                "task_id": t.get("task_id"),
                "title": t.get("title"),
                "category": t.get("category"),
                "duration_min": t.get("duration_min"),
                "start_after": t.get("start_after"),
                "deadline_day": t.get("deadline_day"),
                "deadline_time": t.get("deadline_time"),
                "priority": t.get("priority"),
                "cognitive_load": t.get("cognitive_load"),
                "is_splittable": t.get("is_splittable"),
                "work_rhythm": t.get("work_rhythm"),
                "chunk_min": (
                    f"{t.get('min_chunk_min') or 30}-{t.get('max_chunk_min') or 90}"
                    if (t.get("is_splittable") and (t.get("min_chunk_min") or t.get("max_chunk_min")))
                    else None
                ),
                "time_locked": True if t.get("buffer_mode") == "NONE" else None,
                "status": "UNPLACED" if str(t.get("task_id") or "") in unplaced_ids else None,
                "depends_on": t.get("depends_on") or None,
                "preferred_window": t.get("preferred_window"),
                "avoid_windows": t.get("avoid_windows") or None,
                "avoid_days": t.get("avoid_days") or None,
                "attachments": [
                    str(a.get("filename") or a.get("name") or "")[:40]
                    for a in (t.get("attachments") or [])[:3]
                    if isinstance(a, dict) and (a.get("filename") or a.get("name"))
                ]
                or None,
            }
        )
        for t in sorted_tasks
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
        for ev in (profile.fixed_events or [])[:40]
    ]
    habits_summary = [
        _compact_dict(
            {
                "habit_id": h.habit_id,
                "name": h.name,
                "preferred_window": h.preferred_window,
                "frequency_per_week": h.frequency_per_week,
                "duration_min": h.duration_min,
                "avoid_days": getattr(h, "avoid_days", None) or None,
            }
        )
        for h in (profile.personal_habits or [])[:25]
    ]

    def _block_is_pinned(b: Dict[str, Any]) -> bool:
        if str(b.get("state") or "").upper() == "PINNED":
            return True
        return (str(b.get("task_id") or ""), str(b.get("day") or ""), str(b.get("start_time") or "")) in pinned_keys

    def _block_sort_key(b: Dict[str, Any]) -> Tuple[int, int, int]:
        is_pin = 0 if _block_is_pinned(b) else 1
        try:
            s_slot = int(b.get("start_slot")) if b.get("start_slot") is not None else (
                parse_day_to_index(str(b.get("day") or "Monday")) * SLOTS_PER_DAY
                + parse_time_to_slot_offset(str(b.get("start_time") or "00:00"))
            )
        except Exception:
            s_slot = 0
        is_past = 1 if s_slot < now_slot else 0
        return (is_pin, is_past, s_slot)

    valid_blocks = [b for b in blocks_raw if isinstance(b, dict)]
    valid_blocks.sort(key=_block_sort_key)
    blocks_summary = [
        _compact_dict(
            {
                "block_id": b.get("block_id"),
                "task_id": b.get("task_id"),
                "title": b.get("title"),
                "day": b.get("day"),
                "start_time": b.get("start_time"),
                "end_time": b.get("end_time"),
                "duration_min": b.get("duration_min"),
                "chunk": (
                    f"{b.get('chunk_index')}/{b.get('total_chunks')}"
                    if b.get("total_chunks") and int(b.get("total_chunks") or 0) > 1 and b.get("chunk_index")
                    else None
                ),
                "pinned": True if _block_is_pinned(b) else None,
            }
        )
        for b in valid_blocks[:50]
    ]
    unplaced_summary = [
        {
            "task_id": u.get("task_id"),
            "title": u.get("title"),
            "duration_min": u.get("duration_min"),
            "reason": u.get("reason"),
            "reason_code": u.get("reason_code"),
        }
        for u in unplaced_raw[:30]
        if isinstance(u, dict)
    ]

    def _hist_text(m: Dict[str, Any]) -> str:
        return str(m.get("text") or m.get("content") or "").strip()

    all_valid_history = [m for m in (chat_history or []) if isinstance(m, dict) and _hist_text(m)]
    omitted_turns = max(0, len(all_valid_history) - 10)
    valid_history = all_valid_history[-10:]
    earlier_msgs = valid_history[:-2] if len(valid_history) > 2 else []
    recent_msgs = valid_history[-2:]

    def _fmt_hist_line(m: Dict[str, Any], limit: int, *, strip_stale_proposal: bool = False) -> str:
        role = "User" if str(m.get("role") or "").lower() == "user" else "Assistant"
        txt = _hist_text(m).replace("\n", " ")
        if strip_stale_proposal:
            txt = re.sub(r"\s*\[Đang đề xuất \([^\]]*\):[^\]]*\]", "", txt).strip()
        return f"  - {role}: {txt[:limit]}"

    earlier_lines = [_fmt_hist_line(m, 180, strip_stale_proposal=True) for m in earlier_msgs]
    recent_lines = [_fmt_hist_line(m, 650, strip_stale_proposal=False) for m in recent_msgs]

    # Identify the most recently interacted FixedEvent from the immediately previous turn
    last_fixed_ev = None
    last_assist_txt = next(
        (_strip_accents(_hist_text(m)).lower() for m in reversed(recent_msgs) if str(m.get("role") or "").lower() != "user"),
        "",
    )
    if last_assist_txt and (profile.fixed_events or []):
        fe_matches = [
            ev
            for ev in (profile.fixed_events or [])
            if (ev.event_id and _strip_accents(ev.event_id).lower() in last_assist_txt)
            or (ev.title and len(_strip_accents(ev.title).strip()) >= 3 and _strip_accents(ev.title).lower() in last_assist_txt)
        ]
        if fe_matches:
            chat_fe = [ev for ev in fe_matches if str(ev.event_id or "").startswith("FE_CHAT_")]
            last_fixed_ev = chat_fe[-1] if chat_fe else fe_matches[-1]
    last_fixed_summary = (
        {
            "event_id": last_fixed_ev.event_id,
            "title": last_fixed_ev.title,
            "day_of_week": last_fixed_ev.day_of_week,
            "start_time": last_fixed_ev.start_time,
            "end_time": last_fixed_ev.end_time,
            "category": last_fixed_ev.category,
        }
        if last_fixed_ev is not None
        else None
    )

    day_map_txt = "\n".join(_build_14day_lookup(profile, now_day))
    sleep = profile.sleep_schedule
    verified = _build_verified_free_windows_summary(profile, valid_blocks, merged_pinned_raw)

    att_line = (
        f"Attachment digest (P14a): {json.dumps(attachment_digest, ensure_ascii=False)}\n"
        if attachment_digest
        else ""
    )

    completed_keys = [str(k) for k, v in (completed_blocks or {}).items() if v]
    completed_line = (
        f"Completed block IDs ({len(completed_keys)}): {json.dumps(completed_keys[:30], ensure_ascii=False)}\n"
        if completed_keys
        else ""
    )
    completed_recent_summary = [
        _compact_dict(
            {
                "title": h.get("title"),
                "duration_min": h.get("actual_min") or h.get("duration_min"),
                "day": h.get("day"),
                "completed_at": str(h.get("completed_at") or "")[:10] or None,
            }
        )
        for h in list(completed_history or [])[-12:]
        if isinstance(h, dict) and h.get("title")
    ]
    completed_recent_line = (
        f"Completed tasks recent: {json.dumps(completed_recent_summary, ensure_ascii=False)}\n"
        if completed_recent_summary
        else ""
    )
    proposal_options_summary: List[Dict[str, Any]] = []
    if isinstance(pending_proposal_bundle, dict):
        for opt in (pending_proposal_bundle.get("options") or [])[:3]:
            if not isinstance(opt, dict):
                continue
            cand_blocks = (opt.get("schedule") or {}).get("blocks") or opt.get("blocks") or []
            pending_set = set(str(x) for x in (pending_target_task_ids or []) if x)
            shown_blocks = [
                b
                for b in cand_blocks
                if isinstance(b, dict) and (not pending_set or str(b.get("task_id") or "") in pending_set)
            ]
            if not shown_blocks:
                shown_blocks = [b for b in cand_blocks if isinstance(b, dict)]
            proposal_options_summary.append(
                _compact_dict(
                    {
                        "option_id": opt.get("option_id") or opt.get("id"),
                        "label": opt.get("label") or opt.get("title"),
                        "summary": opt.get("summary_vi") or opt.get("subtitle_vi"),
                        "blocks": [
                            f"{b.get('day')} {b.get('start_time')}-{b.get('end_time')}: {b.get('title')}"
                            for b in shown_blocks[:6]
                        ],
                    }
                )
            )
    proposal_opts_line = (
        f"Proposal options on screen: {json.dumps(proposal_options_summary, ensure_ascii=False)}\n"
        if proposal_options_summary
        else ""
    )
    wake_buf_str = (
        f" | Post-wake-up rest (15m, no study tasks): {verified['wake_buffer_window']}"
        if verified.get("wake_buffer_window")
        else ""
    )
    omitted_note = f"  ({omitted_turns} tin nhắn cũ hơn đã được nén)\n" if omitted_turns > 0 else ""
    earlier_section = (
        "=== EARLIER CONVERSATION (BACKGROUND ONLY — DO NOT HIJACK SHORT FOLLOW-UPS) ===\n"
        f"{omitted_note}{chr(10).join(earlier_lines)}\n\n"
        if earlier_lines
        else ""
    )
    pending_proposal_section = (
        "=== ACTIVE UNACCEPTED PROPOSAL (UNCONFIRMED DRAFT) ===\n"
        f"Pending target task IDs: {json.dumps(list(pending_target_task_ids or []), ensure_ascii=False)}\n"
        f"{proposal_opts_line}"
        "The user has NOT accepted this proposal yet. If they are refining THIS proposal (adjust days, duration, time windows, or move its block without naming a new subject), "
        "emit `UPDATE_TASK` (or `REARRANGE_TASKS`) on these pending target tasks instead of duplicating it. "
        "If the user switches to asking for a DIFFERENT/NEW task title, emit `ADD_TASKS` for the new task!\n\n"
        if (is_pending_proposal_edit or proposal_options_summary)
        else ""
    )

    prefs_line = json.dumps(
        _compact_dict(
            {
                "horizon_days": int(getattr(profile, "horizon_days", 7) or 7),
                "buffer_mode": getattr(profile, "buffer_mode", None),
                "alpha_light": getattr(profile, "alpha_light", None),
                "alpha_heavy": getattr(profile, "alpha_heavy", None),
                "default_work_rhythm": getattr(profile, "default_work_rhythm", None),
                "pacing_style": getattr(profile, "pacing_style", None),
                "recovery_style": getattr(profile, "recovery_style", None),
            }
        ),
        ensure_ascii=False,
    )

    return (
        "=== LIVE TIME & 14-DAY CALENDAR ===\n"
        f"Current wall-clock time (`now`): {now_hm} ({now_day} / {now_vi})\n"
        f"Mode hint from UI: {mode_hint or 'AUTO'}\n"
        f"Sleep schedule (HARD LOCK H2): {sleep.daily_start_time} -> {sleep.daily_end_time}{wake_buf_str} | "
        f"Focus preference: {profile.focus_preference} | Estimate habit: {profile.estimate_habit}\n"
        f"Planning preferences: {prefs_line}\n"
        f"Energy bands (1=Low, 2=Medium, 3=Peak): {json.dumps(verified['energy_bands'], ensure_ascii=False)}\n"
        f"Meal windows (HARD LOCK H1): {json.dumps(verified['meal_windows'], ensure_ascii=False)}\n"
        f"Verified free windows (>=30m, >=now): {json.dumps(verified['free_windows_by_day'], ensure_ascii=False)}\n"
        f"Day mapping:\n{day_map_txt}\n\n"
        "=== CURRENT WORKSPACE STATE ===\n"
        f"Daily workload summary (hours & load=3 blocks): {json.dumps(verified['daily_workload'], ensure_ascii=False)}\n"
        f"Tasks ({len(tasks_raw or [])}): {json.dumps(tasks_summary, ensure_ascii=False)}\n"
        f"Last interacted task (pronouns \"nó\"/\"cái đó\"/\"việc vừa tạo\"): "
        f"{json.dumps(last_task_summary, ensure_ascii=False) if last_task_summary else 'None'}\n"
        f"Fixed recurring events ({len(profile.fixed_events or [])}): {json.dumps(fixed_summary, ensure_ascii=False)}\n"
        f"Last interacted fixed event (for follow-ups like \"Thời gian là 90 phút\", \"đổi sang T2,4,6\"): "
        f"{json.dumps(last_fixed_summary, ensure_ascii=False) if last_fixed_summary else 'None'}\n"
        f"Personal habits ({len(profile.personal_habits or [])}): {json.dumps(habits_summary, ensure_ascii=False)}\n"
        f"Scheduled blocks preview: {json.dumps(blocks_summary, ensure_ascii=False)}\n"
        f"Unplaced / stuck tasks ({len(unplaced_summary)}): {json.dumps(unplaced_summary, ensure_ascii=False)}\n"
        f"{completed_line}"
        f"{completed_recent_line}"
        f"{att_line}"
        f"Pending follow-up draft: {json.dumps(pending_draft, ensure_ascii=False) if pending_draft else 'None'}\n\n"
        f"{pending_proposal_section}"
        f"{earlier_section}"
        "=== IMMEDIATELY PREVIOUS TURN (PRIMARY ANCHOR FOR SHORT FOLLOW-UPS) ===\n"
        f"{chr(10).join(recent_lines) if recent_lines else '  (Chua co lich su hoi thoai)'}\n\n"
        "=== USER MESSAGE RIGHT NOW ===\n"
        f"{prompt}\n"
    )


def build_chat_brain_prompt(
    *,
    prompt: str,
    profile: CommitmentsProfile,
    tasks_raw: List[Dict[str, Any]],
    current_schedule: Optional[Dict[str, Any]] = None,
    chat_history: Optional[List[Dict[str, Any]]] = None,
    pending_draft: Optional[Dict[str, Any]] = None,
    mode_hint: str = "AUTO",
    attachment_digest: Optional[Dict[str, Any]] = None,
    pinned_raw: Optional[List[Dict[str, Any]]] = None,
    last_task_id: Optional[str] = None,
    completed_blocks: Optional[Dict[str, Any]] = None,
    is_pending_proposal_edit: bool = False,
    pending_target_task_ids: Optional[List[str]] = None,
    completed_history: Optional[List[Dict[str, Any]]] = None,
    pending_proposal_bundle: Optional[Dict[str, Any]] = None,
) -> str:
    """Backward-compatible single-string prompt containing live workspace state + system rules."""
    user_ctx = build_chat_brain_user_context(
        prompt=prompt,
        profile=profile,
        tasks_raw=tasks_raw,
        current_schedule=current_schedule,
        chat_history=chat_history,
        pending_draft=pending_draft,
        mode_hint=mode_hint,
        attachment_digest=attachment_digest,
        pinned_raw=pinned_raw,
        last_task_id=last_task_id,
        completed_blocks=completed_blocks,
        is_pending_proposal_edit=is_pending_proposal_edit,
        pending_target_task_ids=pending_target_task_ids,
        completed_history=completed_history,
        pending_proposal_bundle=pending_proposal_bundle,
    )
    return f"{user_ctx}\n{build_chat_brain_system_instruction()}"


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
            "API key không hợp lệ.",
        )
    if any(tok in txt for tok in ("429", "resource_exhausted", "quota", "rate limit", "too many requests")):
        return (
            "QUOTA_EXCEEDED",
            "Hệ thống quá tải.",
        )
    exc_cls = type(exc).__name__.lower()
    if exc_cls == "readtimeout" or any(
        tok in txt
        for tok in (
            "503",
            "504",
            "unavailable",
            "high demand",
            "overloaded",
            "deadline_exceeded",
            "deadline expired",
            "readtimeout",
            "read timed out",
            "read operation timed out",
        )
    ):
        return (
            "MODEL_BUSY",
            "Hệ thống quá tải.",
        )
    if any(tok in txt for tok in ("404", "not_found", "not found", "no longer available")):
        return (
            "MODEL_NOT_FOUND",
            "Hệ thống quá tải.",
        )
    return (
        "API_ERROR",
        "Hệ thống quá tải.",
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


_ACTION_ALIASES = {
    "ADD_TASK": "ADD_TASKS",
    "CREATE_TASK": "ADD_TASKS",
    "CREATE_TASKS": "ADD_TASKS",
    "BATCH_ADD_TASKS": "ADD_TASKS",
    "ADD_RECURRING": "ADD_FIXED_EVENT",
    "ADD_EVENT": "ADD_FIXED_EVENT",
    "ADD_FIXED": "ADD_FIXED_EVENT",
    "UPDATE_RECURRING": "UPDATE_FIXED_EVENT",
    "EDIT_FIXED_EVENT": "UPDATE_FIXED_EVENT",
    "MODIFY_FIXED_EVENT": "UPDATE_FIXED_EVENT",
    "MODIFY_RECURRING": "UPDATE_FIXED_EVENT",
    "CHANGE_FIXED_EVENT": "UPDATE_FIXED_EVENT",
    "MODIFY_TASK": "UPDATE_TASK",
    "EDIT_TASK": "UPDATE_TASK",
    "ADJUST_DEADLINE": "UPDATE_TASK",
    "MODIFY_HIDDEN": "UPDATE_TASK",
    "SORT_TASKS": "REARRANGE_TASKS",
    "REORDER_TASKS": "REARRANGE_TASKS",
    "REARRANGE": "REARRANGE_TASKS",
    "DELETE_TASK": "DELETE_ITEM",
    "REMOVE_TASK": "DELETE_ITEM",
    "DELETE": "DELETE_ITEM",
    "MARK_COMPLETE": "COMPLETE_TASK",
    "DONE": "COMPLETE_TASK",
    "COMPLETE": "COMPLETE_TASK",
    "DISRUPTION": "REPORT_DISRUPTION",
    "DISRUPTION_REPAIR": "REPORT_DISRUPTION",
    "PROFILE_UPDATE": "UPDATE_PROFILE",
    "UPDATE_HABIT": "UPDATE_PROFILE",
    "UPDATE_PROFILE_HABIT": "UPDATE_PROFILE",
    "DEPENDENCY": "LINK_DEPENDENCY",
    "LINK": "LINK_DEPENDENCY",
    "ADAPT": "ADAPT_NEXT_WEEK",
    "QUERY": "QUERY_OR_CHAT",
    "CHAT": "QUERY_OR_CHAT",
    "QUERY_SCHEDULE": "QUERY_OR_CHAT",
    "CLARIFY": "ASK_CLARIFICATION",
    "ASK": "ASK_CLARIFICATION",
    "NEEDS_CLARIFICATION": "ASK_CLARIFICATION",
}
_VALID_PRIMARY_ACTIONS = {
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
}
_VALID_ADDITIONAL_ACTIONS = {
    "DELETE_ITEM",
    "COMPLETE_TASK",
    "UPDATE_TASK",
    "UPDATE_FIXED_EVENT",
    "ADD_FIXED_EVENT",
    "ADD_TASKS",
    "LINK_DEPENDENCY",
    "UPDATE_PROFILE",
}
_DAY_TOKEN_MAP = {
    "mon": "Monday", "monday": "Monday", "t2": "Monday", "thu 2": "Monday", "thu hai": "Monday",
    "tue": "Tuesday", "tuesday": "Tuesday", "t3": "Tuesday", "thu 3": "Tuesday", "thu ba": "Tuesday",
    "wed": "Wednesday", "wednesday": "Wednesday", "t4": "Wednesday", "thu 4": "Wednesday", "thu tu": "Wednesday",
    "thu": "Thursday", "thursday": "Thursday", "t5": "Thursday", "thu 5": "Thursday", "thu nam": "Thursday",
    "fri": "Friday", "friday": "Friday", "t6": "Friday", "thu 6": "Friday", "thu sau": "Friday",
    "sat": "Saturday", "saturday": "Saturday", "t7": "Saturday", "thu 7": "Saturday", "thu bay": "Saturday",
    "sun": "Sunday", "sunday": "Sunday", "cn": "Sunday", "chu nhat": "Sunday",
}
_WINDOW_ALIASES = {
    "MORNING": "MORNING", "SANG": "MORNING", "BUOI SANG": "MORNING",
    "AFTERNOON": "AFTERNOON", "CHIEU": "AFTERNOON", "BUOI CHIEU": "AFTERNOON",
    "EVENING": "EVENING", "TOI": "EVENING", "BUOI TOI": "EVENING", "DEM": "EVENING", "KHUYA": "EVENING", "NIGHT": "EVENING",
    "ANYTIME": "ANYTIME", "ANY": "ANYTIME", "LINH HOAT": "ANYTIME", "BAT KY": "ANYTIME", "LUC NAO CUNG DUOC": "ANYTIME",
}
_CATEGORY_ALIASES = {
    "EXAM": "EXAM", "TEST": "EXAM", "MIDTERM": "EXAM", "FINAL": "EXAM", "THI": "EXAM",
    "QUIZ": "QUIZ", "KIEM TRA": "QUIZ",
    "PROJECT": "PROJECT", "DO AN": "PROJECT", "DU AN": "PROJECT",
    "LAB": "LAB", "THUC HANH": "LAB",
    "ASSIGNMENT": "ASSIGNMENT", "STUDY": "ASSIGNMENT", "HOMEWORK": "ASSIGNMENT", "TASK": "ASSIGNMENT", "BAI TAP": "ASSIGNMENT",
    "READING": "READING", "READ": "READING", "DOC SACH": "READING",
    "HABIT": "HABIT", "THOI QUEN": "HABIT",
}
_FIXED_CATEGORY_ALIASES = {
    "ACADEMIC_CLASS": "ACADEMIC_CLASS", "CLASS": "ACADEMIC_CLASS", "LECTURE": "ACADEMIC_CLASS", "HOC": "ACADEMIC_CLASS",
    "MEAL": "MEAL", "AN": "MEAL",
    "WORK": "WORK", "LAM THEM": "WORK", "JOB": "WORK",
    "MEETING": "MEETING", "HOP": "MEETING",
}


def _coerce_action_name(val: Any) -> Any:
    if not isinstance(val, str):
        return val
    norm = re.sub(r"[\s\-]+", "_", _strip_accents(val).strip().upper())
    mapped = _ACTION_ALIASES.get(norm, norm)
    return mapped if mapped in _VALID_PRIMARY_ACTIONS else val


def _coerce_minutes(val: Any, *, lo: int = 15, hi: int = 720, default: Optional[int] = None) -> Optional[int]:
    if val is None or isinstance(val, bool):
        return default
    if isinstance(val, (int, float)):
        return max(lo, min(hi, int(round(float(val)))))
    txt = _strip_accents(str(val)).lower().strip()
    if not txt:
        return default
    if "nua tieng" in txt or "nua gio" in txt:
        return max(lo, min(hi, 30))
    m_hr_half = re.search(r"(\d+)\s*(?:tieng|gio|h)\s*ruoi", txt)
    if m_hr_half:
        return max(lo, min(hi, int(m_hr_half.group(1)) * 60 + 30))
    m_hm = re.search(r"(\d+)\s*(?:h|gio|g)\s*(\d{1,2})\b", txt)
    if m_hm:
        return max(lo, min(hi, int(m_hm.group(1)) * 60 + int(m_hm.group(2))))
    m_h = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:tieng|gio|h|hr|hrs|hour|hours)\b", txt)
    if m_h:
        mins = int(round(float(m_h.group(1).replace(",", ".")) * 60))
        return max(lo, min(hi, mins))
    m_num = re.search(r"(\d+(?:[.,]\d+)?)", txt)
    if m_num:
        mins = int(round(float(m_num.group(1).replace(",", "."))))
        return max(lo, min(hi, mins))
    return default


def _coerce_clock_hhmm(val: Any) -> Optional[str]:
    if val is None:
        return None
    txt = _strip_accents(str(val)).lower().strip()
    if not txt:
        return None
    m = re.match(r"^(\d{1,2})\s*(?::|h|g)\s*(\d{1,2})?$", txt)
    if not m:
        return str(val).strip()
    hh = int(m.group(1))
    mm = int(m.group(2)) if m.group(2) is not None else 0
    if hh == 24 and mm == 0:
        return "23:59"
    if 0 <= hh <= 23 and 0 <= mm <= 59:
        return f"{hh:02d}:{mm:02d}"
    return str(val).strip()


def _coerce_day_token(val: Any) -> Any:
    if not isinstance(val, str):
        return val
    txt = re.sub(r"\s+", " ", _strip_accents(val).lower().strip())
    if not txt:
        return None
    if txt == "all":
        return "ALL"
    is_next = False
    for prefix in ("next ", "tuan sau ", "tuan toi ", "sang tuan "):
        if txt.startswith(prefix):
            is_next = True
            txt = txt[len(prefix) :].strip()
    for suffix in (" tuan sau", " tuan toi", " next week"):
        if txt.endswith(suffix):
            is_next = True
            txt = txt[: -len(suffix)].strip()
    base = _DAY_TOKEN_MAP.get(txt)
    if not base:
        return val
    return f"Next {base}" if is_next else base


def _coerce_window(val: Any) -> Optional[str]:
    if val is None:
        return None
    txt = re.sub(r"\s+", " ", _strip_accents(str(val)).upper().strip())
    if not txt:
        return None
    return _WINDOW_ALIASES.get(txt, txt)


def _coerce_window_list(val: Any) -> List[str]:
    if val is None:
        return []
    items = [val] if isinstance(val, str) else (list(val) if isinstance(val, list) else [])
    out: List[str] = []
    for item in items:
        for part in re.split(r"[,;/]+", str(item or "")):
            w = _coerce_window(part)
            if w in ("MORNING", "AFTERNOON", "EVENING", "ANYTIME") and w not in out:
                out.append(w)
    return out


def _coerce_category(val: Any, default: str = "ASSIGNMENT") -> str:
    if not isinstance(val, str) or not val.strip():
        return default
    norm = re.sub(r"[\s\-]+", " ", _strip_accents(val).upper().strip())
    return _CATEGORY_ALIASES.get(norm, norm)


def _coerce_fixed_category(val: Any, default: str = "ACADEMIC_CLASS") -> str:
    if not isinstance(val, str) or not val.strip():
        return default
    norm = re.sub(r"[\s\-]+", "_", _strip_accents(val).upper().strip())
    return _FIXED_CATEGORY_ALIASES.get(norm, norm)


def _coerce_int_clamped(
    val: Any,
    lo: int,
    hi: int,
    *,
    text_map: Optional[Dict[str, int]] = None,
    default: Optional[int] = None,
) -> Optional[int]:
    if val is None or isinstance(val, bool):
        return default
    if isinstance(val, (int, float)):
        return max(lo, min(hi, int(round(float(val)))))
    txt = _strip_accents(str(val)).lower().strip()
    if text_map:
        for k, mapped in text_map.items():
            if k in txt:
                return max(lo, min(hi, mapped))
    m = re.search(r"-?\d+", txt)
    if m:
        return max(lo, min(hi, int(m.group(0))))
    return default


def _coerce_bool(val: Any) -> Optional[bool]:
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return bool(val)
    if isinstance(val, str):
        low = _strip_accents(val).lower().strip()
        if low in ("true", "1", "yes", "co", "y"):
            return True
        if low in ("false", "0", "no", "khong", "n"):
            return False
    return None


def _sanitize_task_spec_dict(raw_item: Dict[str, Any], *, is_clarification: bool = False) -> Dict[str, Any]:
    t = dict(raw_item)
    if t.get("duration_min") is not None or not is_clarification:
        t["duration_min"] = _coerce_minutes(t.get("duration_min"), lo=15, hi=720, default=60)
    t["priority"] = _coerce_int_clamped(
        t.get("priority"), 1, 5, text_map={"gap": 5, "khan": 5, "high": 4, "cao": 4, "medium": 3, "low": 2, "thap": 2}, default=3
    )
    t["cognitive_load"] = _coerce_int_clamped(
        t.get("cognitive_load"), 1, 3, text_map={"nang": 3, "kho": 3, "high": 3, "heavy": 3, "vua": 2, "medium": 2, "nhe": 1, "de": 1, "low": 1, "light": 1}, default=2
    )
    if t.get("is_splittable") is not None:
        t["is_splittable"] = _coerce_bool(t.get("is_splittable"))
    for k in ("deadline_time", "start_time", "end_time", "start_after_time"):
        if t.get(k) is not None:
            t[k] = _coerce_clock_hhmm(t[k])
    for k in ("deadline_day", "start_after_day"):
        if t.get(k) is not None:
            t[k] = _coerce_day_token(t[k])
    if t.get("preferred_window") is not None:
        t["preferred_window"] = _coerce_window(t["preferred_window"])
    t["avoid_windows"] = _coerce_window_list(t.get("avoid_windows"))
    t["avoid_days"] = _coerce_day_list(t.get("avoid_days"), default_all=False) or []
    t["category"] = _coerce_category(t.get("category"), default="ASSIGNMENT")
    for k_span, hi_span in (("max_days_span", 14), ("target_chunk_count", 14)):
        if t.get(k_span) is not None:
            t[k_span] = _coerce_int_clamped(t.get(k_span), 1, hi_span, default=None)
    return t


def _coerce_day_list(dow: Any, *, default_all: bool = False) -> Optional[List[str]]:
    if dow is None:
        return ["ALL"] if default_all else None
    if isinstance(dow, str):
        parts = [p.strip() for p in re.split(r"[,;/]+", dow) if p.strip()]
        return [str(_coerce_day_token(p)) for p in parts] if parts else (["ALL"] if default_all else None)
    if isinstance(dow, list):
        cleaned = [str(_coerce_day_token(p)) for p in dow if str(p or "").strip()]
        return cleaned or (["ALL"] if default_all else None)
    return ["ALL"] if default_all else None


def _sanitize_fixed_event_spec_dict(raw_fe: Dict[str, Any]) -> Dict[str, Any]:
    fe = dict(raw_fe)
    fe["day_of_week"] = _coerce_day_list(fe.get("day_of_week"), default_all=True)
    if fe.get("start_time") is not None:
        fe["start_time"] = _coerce_clock_hhmm(fe["start_time"])
    if fe.get("end_time") is not None:
        fe["end_time"] = _coerce_clock_hhmm(fe["end_time"])
    fe["category"] = _coerce_fixed_category(fe.get("category"), default="ACADEMIC_CLASS")
    return fe


def _sanitize_plan_payload_dict(data: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize optional `None` fields and softly coerce common non-schema LLM JSON quirks."""
    out = dict(data)
    out["action"] = _coerce_action_name(out.get("action"))

    for key in ("tasks_to_add", "quick_chips", "missing_fields", "additional_actions"):
        if out.get(key) is None:
            out[key] = []
    for key in ("reply_vi", "thinking_summary_vi"):
        if out.get(key) is None:
            out[key] = ""
        elif not isinstance(out[key], str):
            out[key] = str(out[key])

    if isinstance(out.get("additional_actions"), list):
        clean_extra: List[str] = []
        for a in out["additional_actions"]:
            ca = _coerce_action_name(a)
            if isinstance(ca, str) and ca in _VALID_ADDITIONAL_ACTIONS and ca != out["action"] and ca not in clean_extra:
                clean_extra.append(ca)
        out["additional_actions"] = clean_extra[:2]

    if isinstance(out.get("tasks_to_add"), dict):
        out["tasks_to_add"] = [out["tasks_to_add"]]
    if isinstance(out.get("tasks_to_add"), list):
        out["tasks_to_add"] = [
            _sanitize_task_spec_dict(item)
            for item in out["tasks_to_add"]
            if isinstance(item, dict) and str(item.get("title") or "").strip()
        ]

    if isinstance(out.get("fixed_event_to_add"), dict):
        out["fixed_event_to_add"] = _sanitize_fixed_event_spec_dict(out["fixed_event_to_add"])

    if isinstance(out.get("fixed_event_update"), dict):
        fu = dict(out["fixed_event_update"])
        if fu.get("new_duration_min") is not None:
            fu["new_duration_min"] = _coerce_minutes(fu["new_duration_min"], lo=15, hi=720, default=None)
        if fu.get("new_day_of_week") is not None:
            fu["new_day_of_week"] = _coerce_day_list(fu["new_day_of_week"], default_all=False)
        for k in ("new_start_time", "new_end_time"):
            if fu.get(k) is not None:
                fu[k] = _coerce_clock_hhmm(fu[k])
        if fu.get("new_category") is not None:
            fu["new_category"] = _coerce_fixed_category(fu["new_category"], default="ACADEMIC_CLASS")
        out["fixed_event_update"] = fu

    if isinstance(out.get("clarification_fixed_event"), dict):
        out["clarification_fixed_event"] = _sanitize_fixed_event_spec_dict(out["clarification_fixed_event"])

    if isinstance(out.get("task_update"), dict):
        tu = dict(out["task_update"])
        if tu.get("new_duration_min") is not None:
            tu["new_duration_min"] = _coerce_minutes(tu["new_duration_min"], lo=15, hi=720, default=None)
        if tu.get("new_priority") is not None:
            tu["new_priority"] = _coerce_int_clamped(tu["new_priority"], 1, 5, default=None)
        if tu.get("new_cognitive_load") is not None:
            tu["new_cognitive_load"] = _coerce_int_clamped(
                tu["new_cognitive_load"], 1, 3, text_map={"nang": 3, "kho": 3, "nhe": 1, "de": 1}, default=None
            )
        if tu.get("new_is_splittable") is not None:
            tu["new_is_splittable"] = _coerce_bool(tu["new_is_splittable"])
        if tu.get("clear_time_lock") is not None:
            cb = _coerce_bool(tu["clear_time_lock"])
            tu["clear_time_lock"] = bool(cb) if cb is not None else False
        for k in ("new_deadline_time", "new_start_time", "new_end_time", "new_start_after_time"):
            if tu.get(k) is not None:
                tu[k] = _coerce_clock_hhmm(tu[k])
        for k in ("new_deadline_day", "new_start_after_day"):
            if tu.get(k) is not None:
                tu[k] = _coerce_day_token(tu[k])
        if tu.get("new_preferred_window") is not None:
            tu["new_preferred_window"] = _coerce_window(tu["new_preferred_window"])
        if tu.get("new_avoid_windows") is not None:
            tu["new_avoid_windows"] = _coerce_window_list(tu["new_avoid_windows"])
        if tu.get("new_avoid_days") is not None:
            tu["new_avoid_days"] = _coerce_day_list(tu["new_avoid_days"], default_all=False) or []
        for k_span in ("new_max_days_span", "new_target_chunk_count"):
            if tu.get(k_span) is not None:
                tu[k_span] = _coerce_int_clamped(tu[k_span], 1, 14, default=None)
        if tu.get("clear_avoid_days") is not None:
            cb_ad = _coerce_bool(tu["clear_avoid_days"])
            tu["clear_avoid_days"] = bool(cb_ad) if cb_ad is not None else False
        out["task_update"] = tu

    if isinstance(out.get("delete_target"), dict):
        dt = dict(out["delete_target"])
        tt = re.sub(r"[\s\-]+", "_", _strip_accents(str(dt.get("target_type") or "TASK")).upper().strip())
        dt["target_type"] = {"EVENT": "FIXED_EVENT", "CLASS": "FIXED_EVENT", "FIXED": "FIXED_EVENT", "ALL": "ALL_TASKS"}.get(tt, tt)
        out["delete_target"] = dt

    if isinstance(out.get("complete_target"), dict):
        ct = dict(out["complete_target"])
        if ct.get("actual_min") is not None:
            ct["actual_min"] = _coerce_minutes(ct["actual_min"], lo=1, hi=720, default=None)
        out["complete_target"] = ct

    if isinstance(out.get("disruption"), dict):
        dis = dict(out["disruption"])
        if dis.get("day_of_week") is not None:
            dis["day_of_week"] = _coerce_day_token(dis["day_of_week"])
        for k in ("start_time", "end_time"):
            if dis.get(k) is not None:
                dis[k] = _coerce_clock_hhmm(dis[k])
        out["disruption"] = dis

    if isinstance(out.get("profile_update"), dict):
        pu = dict(out["profile_update"])
        for k in ("sleep_start", "sleep_end"):
            if pu.get(k) is not None:
                pu[k] = _coerce_clock_hhmm(pu[k])
        if pu.get("focus_preference") is not None:
            pu["focus_preference"] = _coerce_window(pu["focus_preference"])
        if pu.get("add_habit_window") is not None:
            pu["add_habit_window"] = _coerce_window(pu["add_habit_window"])
        if pu.get("add_habit_freq") is not None:
            pu["add_habit_freq"] = _coerce_int_clamped(pu["add_habit_freq"], 1, 7, default=None)
        if pu.get("add_habit_dur") is not None:
            pu["add_habit_dur"] = _coerce_minutes(pu["add_habit_dur"], lo=15, hi=360, default=None)
        if pu.get("add_habit_avoid_days") is not None:
            pu["add_habit_avoid_days"] = _coerce_day_list(pu["add_habit_avoid_days"], default_all=False) or []
        out["profile_update"] = pu

    if isinstance(out.get("clarification_draft"), dict):
        out["clarification_draft"] = _sanitize_task_spec_dict(out["clarification_draft"], is_clarification=True)

    if isinstance(out.get("quick_chips"), list):
        out["quick_chips"] = [
            {"label": str(c["label"]).strip(), "prompt": str(c["prompt"]).strip()}
            for c in out["quick_chips"]
            if isinstance(c, dict) and str(c.get("label") or "").strip() and str(c.get("prompt") or "").strip()
        ]

    return out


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

    def _validate_fragment(frag: str) -> Optional[ChatBrainPlan]:
        try:
            obj = json.loads(frag)
            if isinstance(obj, dict):
                return ChatBrainPlan.model_validate(_sanitize_plan_payload_dict(obj))
        except Exception:
            pass
        try:
            return ChatBrainPlan.model_validate_json(frag)
        except Exception:
            return None

    res = _validate_fragment(cleaned)
    if res is not None:
        return res
    start_i = cleaned.find("{")
    end_i = cleaned.rfind("}")
    if start_i >= 0 and end_i > start_i:
        return _validate_fragment(cleaned[start_i : end_i + 1])
    return None


def verify_gemini_api_key(api_key: str) -> Dict[str, Any]:
    """Verify a GEMINI_API_KEY via 0-token `models.list()` + at most 1 tiny ping (API-3)."""
    clean = _clean_api_key_input(api_key)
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

    rate_guard = get_rate_guard()
    fp = _brain_fingerprint(clean)
    rate_guard.invalidate_key_cache(fp)
    _UNAVAILABLE_BRAIN_MODELS.clear()
    _BRAIN_CLIENT_CACHE.pop((fp, _is_vertex_express_key(clean)), None)

    try:
        client = _build_genai_client(clean)
        gen_config = genai_types.GenerateContentConfig(max_output_tokens=8, temperature=0.0)
    except Exception as exc:
        code, msg = _classify_gemini_error(exc)
        return {"key_valid": False, "error_code": code, "error_vi": msg}

    discovered: List[str] = []
    try:
        discovered = discover_available_models(clean, force_refresh=True, raise_on_error=True)
    except Exception as exc:
        code, msg = _classify_gemini_error(exc)
        if code == "INVALID_API_KEY":
            return {"key_valid": False, "error_code": code, "error_vi": msg, "available_models": []}
        if code in ("QUOTA_EXCEEDED", "MODEL_BUSY"):
            rate_guard.record_rate_or_server_failure(fp, "", code, msg, exc)
            return {
                "key_valid": True,
                "warning_only": True,
                "error_code": code,
                "error_vi": msg,
                "available_models": [],
            }

    candidates = discovered or _get_model_candidates(clean)
    # Build probe list: primary candidate, then at most 1 -lite fallback if primary is non-lite
    probe_list: List[str] = []
    if candidates:
        probe_list.append(candidates[0])
        if "lite" not in candidates[0].lower():
            first_lite = next((m for m in candidates[1:] if "lite" in m.lower()), None)
            if first_lite:
                probe_list.append(first_lite)
        elif len(candidates) > 1:
            probe_list.append(candidates[1])

    last_code, last_msg = "API_ERROR", "⚠️ Không xác thực được GEMINI_API_KEY."
    last_model = candidates[0] if candidates else ""
    for idx_p, model_name in enumerate(probe_list):
        last_model = model_name
        rate_guard.record_attempt(fp)
        try:
            client.models.generate_content(
                model=model_name,
                contents="ping",
                config=gen_config,
            )
            rate_guard.record_success(fp, model_name)
            is_fallback = idx_p > 0 and probe_list and _is_lite_model(model_name) and not _is_lite_model(probe_list[0])
            if not is_fallback:
                rate_guard.promote_model(fp, model_name)
                os.environ["GEMINI_MODEL"] = model_name
            # A -lite probe that only answered because the primary Flash was momentarily busy is NOT
            # promoted nor persisted: once the primary's cooldown expires it is preferred again.
            return {
                "key_valid": True,
                "model": model_name,
                "fallback": bool(is_fallback),
                "available_models": rate_guard.get_cached_models(fp) or discovered or candidates,
                "error_code": None,
                "error_vi": None,
            }
        except Exception as exc:
            err_txt = str(exc).lower()
            code, msg = _classify_gemini_error(exc)
            last_code, last_msg = code, msg
            if code == "INVALID_API_KEY":
                break
            is_not_found = "404" in err_txt or "not_found" in err_txt or "not found" in err_txt or "no longer available" in err_txt
            if is_not_found:
                _UNAVAILABLE_BRAIN_MODELS.add(model_name)
                if idx_p + 1 < len(probe_list):
                    continue
                # Try one additional non-probe candidate if primary 404'd
                extra_alt = next((m for m in candidates if m not in probe_list and m not in _UNAVAILABLE_BRAIN_MODELS), None)
                if extra_alt:
                    probe_list.append(extra_alt)
                    continue
                break
            if code in ("QUOTA_EXCEEDED", "MODEL_BUSY"):
                rate_guard.record_rate_or_server_failure(
                    fp,
                    model_name,
                    code,
                    msg,
                    exc,
                    unavailable=_UNAVAILABLE_BRAIN_MODELS,
                )
                if idx_p + 1 < len(probe_list) and "lite" in probe_list[idx_p + 1].lower():
                    continue
                return {
                    "key_valid": True,
                    "warning_only": True,
                    "fallback": True,
                    "model": rate_guard.get_next_uncooled_model(
                        fp,
                        model_name,
                        unavailable=_UNAVAILABLE_BRAIN_MODELS,
                    )
                    or model_name,
                    "available_models": discovered or candidates,
                    "error_code": code,
                    "error_vi": msg,
                }
            break

    return {
        "key_valid": False if last_code == "INVALID_API_KEY" else None,
        "model": last_model,
        "available_models": discovered,
        "error_code": last_code,
        "error_vi": last_msg,
    }


def _generate_with_thinking_retry(
    client: Any,
    model_name: str,
    contents: Any,
    base_config: Any,
    *,
    prompt: str = "",
    pending_draft: Optional[Dict[str, Any]] = None,
) -> Any:
    """
    Call `generate_content` with per-model overrides. If a specific `thinking_level` (such as
    `MINIMAL` on Gemini 4 models) is rejected (`400 INVALID_ARGUMENT`), step once to `LOW` first;
    only disable `thinking_config` on `model_name` when `thinking_config` itself is unsupported.
    """
    cfg = config_for_model(base_config, model_name, prompt=prompt, pending_draft=pending_draft)
    try:
        return client.models.generate_content(model=model_name, contents=contents, config=cfg)
    except Exception as exc:
        tc = getattr(cfg, "thinking_config", None)
        if tc is not None and _is_thinking_config_rejection(exc):
            sent_level = str(getattr(tc, "thinking_level", "") or "").upper()
            err_txt = str(exc or "").lower()
            specific_level_only = "other thinking level" in err_txt or ("minimal" in err_txt and "minimal" in sent_level.lower())
            if specific_level_only and not sent_level.endswith("LOW") and hasattr(genai_types, "ThinkingConfig") and hasattr(cfg, "model_copy"):
                try:
                    low_cfg = cfg.model_copy(update={"thinking_config": genai_types.ThinkingConfig(thinking_level="LOW")})
                    return client.models.generate_content(model=model_name, contents=contents, config=low_cfg)
                except Exception as exc2:
                    if not _is_thinking_config_rejection(exc2):
                        raise
            _NO_THINKING_CONFIG_MODELS.add(model_name)
            return client.models.generate_content(
                model=model_name,
                contents=contents,
                config=config_for_model(base_config, model_name, prompt=prompt, pending_draft=pending_draft),
            )
        raise


def plan_chat_turn_with_llm(
    *,
    prompt: str,
    profile: CommitmentsProfile,
    tasks_raw: List[Dict[str, Any]],
    current_schedule: Optional[Dict[str, Any]] = None,
    chat_history: Optional[List[Dict[str, Any]]] = None,
    pending_draft: Optional[Dict[str, Any]] = None,
    api_key_override: Optional[str] = None,
    deepseek_api_key_override: Optional[str] = None,
    provider_override: Optional[str] = None,
    error_out: Optional[Dict[str, Any]] = None,
    mode_hint: str = "AUTO",
    attachment_digest: Optional[Dict[str, Any]] = None,
    workspace_id: str = "default",
    pinned_raw: Optional[List[Dict[str, Any]]] = None,
    last_task_id: Optional[str] = None,
    completed_blocks: Optional[Dict[str, Any]] = None,
    is_pending_proposal_edit: bool = False,
    pending_target_task_ids: Optional[List[str]] = None,
    completed_history: Optional[List[Dict[str, Any]]] = None,
    pending_proposal_bundle: Optional[Dict[str, Any]] = None,
) -> Optional[Tuple[ChatBrainPlan, Dict[str, Any]]]:
    """
    Understand the user's turn into a structured `ChatBrainPlan` (language understanding ONLY).

    Providers are tried in `LLM_PROVIDER_ORDER` (default: Gemini, then any configured
    OpenAI-compatible fallback such as DeepSeek). Each provider is called at most once per turn and
    has its own rate guard bucket. Whatever provider answers, the plan goes through the same
    deterministic gatekeeper (`brain_executor`, DEF-1..DEF-4) and solver: no provider can place,
    move or overlap a block by itself.
    """
    _load_local_env()
    if os.getenv("PYTEST_CURRENT_TEST") and os.getenv("ENABLE_CHAT_BRAIN_IN_TESTS") != "1":
        return None

    from smartschedule.nlp import llm_providers

    turn_kwargs: Dict[str, Any] = dict(
        prompt=prompt,
        profile=profile,
        tasks_raw=tasks_raw,
        current_schedule=current_schedule,
        chat_history=chat_history,
        pending_draft=pending_draft,
        mode_hint=mode_hint,
        attachment_digest=attachment_digest,
        pinned_raw=pinned_raw,
        last_task_id=last_task_id,
        completed_blocks=completed_blocks,
        is_pending_proposal_edit=is_pending_proposal_edit,
        pending_target_task_ids=pending_target_task_ids,
        completed_history=completed_history,
        pending_proposal_bundle=pending_proposal_bundle,
    )
    order = llm_providers.resolve_provider_order()
    pref = str(provider_override or os.getenv("LLM_PROVIDER") or "").strip().lower()
    if pref in ("gemini", "deepseek") and pref in order:
        order = [pref] + [p for p in order if p != pref]

    prev_ds_env = os.environ.get("DEEPSEEK_API_KEY")
    ds_override_clean = _clean_api_key_input(str(deepseek_api_key_override or ""))
    if ds_override_clean and not prev_ds_env:
        os.environ["DEEPSEEK_API_KEY"] = ds_override_clean

    first_error: Dict[str, Any] = {}
    user_ctx_cache: Optional[str] = None
    try:
        for provider in order:
            prov_err: Dict[str, Any] = {}
            if provider == "gemini":
                res = _plan_with_gemini(
                    **turn_kwargs,
                    api_key_override=api_key_override,
                    error_out=prov_err,
                    workspace_id=workspace_id,
                )
            else:
                if not llm_providers.is_provider_configured(provider):
                    continue
                if user_ctx_cache is None:
                    user_ctx_cache = build_chat_brain_user_context(**turn_kwargs)
                res = llm_providers.plan_with_openai_compatible(
                    provider,
                    system_instruction=build_chat_brain_system_instruction(),
                    user_context=user_ctx_cache,
                    prompt=prompt,
                    workspace_id=workspace_id,
                    parse_fn=_parse_plan_from_text,
                    chat_history=chat_history,
                    error_out=prov_err,
                )
            if res is not None:
                if error_out is not None:
                    error_out.clear()
                return res
            if prov_err and not first_error:
                first_error = dict(prov_err)
    finally:
        if ds_override_clean and not prev_ds_env:
            os.environ.pop("DEEPSEEK_API_KEY", None)

    if error_out is not None and first_error:
        error_out.update(first_error)
    return None


def _parse_plan_from_text(raw_text: str) -> Optional[ChatBrainPlan]:
    """Validate a raw JSON/markdown string into `ChatBrainPlan` (shared by non-Gemini providers)."""
    return _parse_brain_plan_response(SimpleNamespace(parsed=None, text=raw_text))


def _plan_with_gemini(
    *,
    prompt: str,
    profile: CommitmentsProfile,
    tasks_raw: List[Dict[str, Any]],
    current_schedule: Optional[Dict[str, Any]] = None,
    chat_history: Optional[List[Dict[str, Any]]] = None,
    pending_draft: Optional[Dict[str, Any]] = None,
    api_key_override: Optional[str] = None,
    error_out: Optional[Dict[str, Any]] = None,
    mode_hint: str = "AUTO",
    attachment_digest: Optional[Dict[str, Any]] = None,
    workspace_id: str = "default",
    pinned_raw: Optional[List[Dict[str, Any]]] = None,
    last_task_id: Optional[str] = None,
    completed_blocks: Optional[Dict[str, Any]] = None,
    is_pending_proposal_edit: bool = False,
    pending_target_task_ids: Optional[List[str]] = None,
    completed_history: Optional[List[Dict[str, Any]]] = None,
    pending_proposal_bundle: Optional[Dict[str, Any]] = None,
) -> Optional[Tuple[ChatBrainPlan, Dict[str, Any]]]:
    """
    Ask Gemini Flash to understand the user's turn into a structured `ChatBrainPlan`.
    Enforces rate guard, single-call circuit-breaker on 429/503, and system_instruction caching.
    """
    api_key = _clean_api_key_input(str(api_key_override or "") or str(os.getenv("GEMINI_API_KEY") or ""))
    if not api_key or genai is None or genai_types is None:
        return None

    rate_guard = get_rate_guard()
    fp = _brain_fingerprint(api_key)

    deduped = rate_guard.get_deduped_plan(fp, workspace_id, prompt)
    if isinstance(deduped, tuple) and len(deduped) == 2 and isinstance(deduped[0], ChatBrainPlan):
        if error_out is not None:
            error_out.clear()
        return deduped[0], {**deduped[1], "deduped": True}

    if not rate_guard.get_cached_models(fp) and (
        not os.getenv("PYTEST_CURRENT_TEST") or os.getenv("TEST_LIVE_MODEL_DISCOVERY") == "1"
    ):
        discover_available_models(api_key, force_refresh=False, raise_on_error=False)

    model_candidates = _get_model_candidates(api_key)
    first_model = model_candidates[0] if model_candidates else "gemini-3.5-flash"

    can_call, guard_code, guard_msg = rate_guard.check_can_call(
        fp,
        active_model=first_model,
        workspace_id=workspace_id,
        prompt_text=prompt,
        check_dedupe=True,
    )
    if not can_call:
        if error_out is not None:
            error_out["code"] = guard_code
            error_out["message_vi"] = guard_msg
        return None

    sys_inst = build_chat_brain_system_instruction()
    user_ctx = build_chat_brain_user_context(
        prompt=prompt,
        profile=profile,
        tasks_raw=tasks_raw,
        current_schedule=current_schedule,
        chat_history=chat_history,
        pending_draft=pending_draft,
        mode_hint=mode_hint,
        attachment_digest=attachment_digest,
        pinned_raw=pinned_raw,
        last_task_id=last_task_id,
        completed_blocks=completed_blocks,
        is_pending_proposal_edit=is_pending_proposal_edit,
        pending_target_task_ids=pending_target_task_ids,
        completed_history=completed_history,
        pending_proposal_bundle=pending_proposal_bundle,
    )

    try:
        client = _build_genai_client(api_key)
    except Exception as exc:
        if error_out is not None:
            code, msg = _classify_gemini_error(exc)
            error_out["code"] = code
            error_out["message_vi"] = msg
        return None

    contents_payload: Any = user_ctx
    try:
        gen_config = genai_types.GenerateContentConfig(
            system_instruction=sys_inst,
            response_mime_type="application/json",
            response_schema=ChatBrainPlan,
            temperature=0.1,
            max_output_tokens=2048,
        )
    except Exception:
        try:
            contents_payload = f"{user_ctx}\n{sys_inst}"
            gen_config = genai_types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=ChatBrainPlan,
                temperature=0.1,
            )
        except Exception:
            return None

    t0 = time.perf_counter()
    attempts_made = 0
    try:
        for model_name in model_candidates:
            attempts_made += 1
            rate_guard.record_attempt(fp, workspace_id=workspace_id, prompt_text=prompt)
            try:
                resp = _generate_with_thinking_retry(
                    client,
                    model_name,
                    contents_payload,
                    gen_config,
                    prompt=prompt,
                    pending_draft=pending_draft,
                )
                parsed = _parse_brain_plan_response(resp)
                if isinstance(parsed, ChatBrainPlan):
                    if error_out is not None:
                        error_out.clear()
                    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                    meta_out = {"model_used": model_name, "parse_ms": elapsed_ms, "provider": "gemini"}
                    rate_guard.record_success(
                        fp,
                        model_name,
                        workspace_id=workspace_id,
                        prompt_text=prompt,
                        result=(parsed, meta_out),
                    )
                    return parsed, meta_out
                if error_out is not None:
                    error_out["code"] = "API_ERROR"
                    error_out["message_vi"] = "Hệ thống quá tải."
                break
            except Exception as exc:
                err_txt = str(exc).lower()
                code, msg = _classify_gemini_error(exc)
                is_not_found = "404" in err_txt or "not_found" in err_txt or "not found" in err_txt or "no longer available" in err_txt
                if is_not_found and code != "INVALID_API_KEY":
                    _UNAVAILABLE_BRAIN_MODELS.add(model_name)
                    if error_out is not None and "code" not in error_out:
                        error_out["code"] = code
                        error_out["message_vi"] = msg
                    if attempts_made < 2:
                        continue
                    break
                if code in ("QUOTA_EXCEEDED", "MODEL_BUSY"):
                    rate_guard.record_rate_or_server_failure(
                        fp,
                        model_name,
                        code,
                        msg,
                        exc,
                        workspace_id=workspace_id,
                        prompt_text=prompt,
                        unavailable=_UNAVAILABLE_BRAIN_MODELS,
                    )
                    next_alt = rate_guard.get_next_uncooled_model(
                        fp,
                        model_name,
                        unavailable=_UNAVAILABLE_BRAIN_MODELS,
                    )
                    if next_alt:
                        msg = "Hệ thống quá tải."
                        if error_out is not None:
                            error_out["next_model"] = next_alt
                if error_out is not None:
                    error_out["code"] = code
                    error_out["message_vi"] = msg
                break
    finally:
        rate_guard.clear_in_flight(fp, workspace_id=workspace_id, prompt_text=prompt)

    return None
