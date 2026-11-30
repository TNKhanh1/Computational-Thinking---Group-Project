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
    new_start_after_day: Optional[str] = None
    new_start_after_time: Optional[str] = None
    clear_time_lock: bool = False
    new_priority: Optional[int] = None
    new_cognitive_load: Optional[int] = None
    new_is_splittable: Optional[bool] = None
    new_preferred_window: Optional[str] = None
    new_avoid_windows: Optional[List[str]] = None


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
    """Structured action plan returned by the Gemini Chat Brain (strictly flat schema)."""

    action: Literal[
        "ADD_TASKS",
        "ADD_FIXED_EVENT",
        "UPDATE_TASK",
        "DELETE_ITEM",
        "COMPLETE_TASK",
        "REPORT_DISRUPTION",
        "UPDATE_PROFILE",
        "LINK_DEPENDENCY",
        "ADAPT_NEXT_WEEK",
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
    dependency_link: Optional[BrainDependencySpec] = None
    clarification_draft: Optional[BrainTaskSpec] = None
    additional_actions: List[
        Literal[
            "DELETE_ITEM",
            "COMPLETE_TASK",
            "UPDATE_TASK",
            "ADD_FIXED_EVENT",
            "ADD_TASKS",
            "LINK_DEPENDENCY",
            "UPDATE_PROFILE",
        ]
    ] = Field(default_factory=list)
    quick_chips: List[BrainQuickChip] = Field(default_factory=list)
    missing_fields: List[str] = Field(default_factory=list)
    thinking_summary_vi: str = ""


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


def _resolve_thinking_level(model_name: str) -> Optional[str]:
    """
    Thinking level sent to full (non-lite) Flash models.

    Gemini 3.x Flash thinks at a high level by default when no `thinking_config` is sent; with the long
    ChatBrain system instruction + JSON schema this regularly exceeded the 12s HTTP timeout ->
    `ReadTimeout` -> MODEL_BUSY -> cooldown -> every later turn ran on `-lite`.
    Intent extraction does not need deep reasoning (scheduling is done by the solver), so default `LOW`.
    `GEMINI_THINKING_LEVEL=off` disables it; `-lite` models never receive it (A20: 400 INVALID_ARGUMENT).
    """
    if _is_lite_model(model_name) or model_name in _NO_THINKING_CONFIG_MODELS:
        return None
    if "2.5" in str(model_name or ""):
        return None  # 2.5 tiers use `thinking_budget`, keep SDK default
    raw = str(os.getenv("GEMINI_THINKING_LEVEL") or "low").strip().upper()
    if raw in ("", "OFF", "NONE", "DEFAULT"):
        return None
    return raw if raw in ("MINIMAL", "LOW", "MEDIUM", "HIGH") else "LOW"


def _resolve_request_timeout_ms(model_name: str) -> int:
    """Per-request HTTP timeout: 12s for -lite, 20s for full Flash (override `GEMINI_TIMEOUT_SEC`)."""
    raw = str(os.getenv("GEMINI_TIMEOUT_SEC") or "").strip()
    if raw:
        try:
            return int(max(5.0, min(60.0, float(raw))) * 1000)
        except ValueError:
            pass
    return _DEFAULT_LITE_TIMEOUT_MS if _is_lite_model(model_name) else _DEFAULT_FULL_TIMEOUT_MS


def build_model_request_overrides(model_name: str) -> Dict[str, Any]:
    """Return `GenerateContentConfig` kwargs (thinking level + per-request timeout) for `model_name`."""
    if genai_types is None:
        return {}
    out: Dict[str, Any] = {}
    level = _resolve_thinking_level(model_name)
    if level and hasattr(genai_types, "ThinkingConfig"):
        try:
            out["thinking_config"] = genai_types.ThinkingConfig(thinking_level=level)
        except Exception:
            pass
    if hasattr(genai_types, "HttpOptions"):
        try:
            http_kwargs: Dict[str, Any] = {"timeout": _resolve_request_timeout_ms(model_name)}
            if hasattr(genai_types, "HttpRetryOptions"):
                http_kwargs["retry_options"] = genai_types.HttpRetryOptions(attempts=1)
            out["http_options"] = genai_types.HttpOptions(**http_kwargs)
        except Exception:
            pass
    return out


def config_for_model(base_config: Any, model_name: str) -> Any:
    """Copy `base_config` with per-model overrides; returns `base_config` unchanged if copying fails."""
    overrides = build_model_request_overrides(model_name)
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
    env_model = str(os.getenv("GEMINI_MODEL") or "").strip()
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
    cached = rate_guard.get_cached_models(fp)
    if cached:
        available = [m for m in cached if m not in _UNAVAILABLE_BRAIN_MODELS]
        if available:
            uncooled = [m for m in available if not rate_guard.is_model_cooled_down(fp, m)]
            cooled = [m for m in available if rate_guard.is_model_cooled_down(fp, m)]
            return uncooled + cooled

    env_model = str(os.getenv("GEMINI_MODEL") or "").strip()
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
    for offset in range(14):
        wd = WEEKDAYS[offset % 7]
        label = wd if offset < 7 else f"Next {wd}"
        vi = _WEEKDAY_VI_MAP.get(label, label)
        dt_str = (ws_dt + timedelta(days=offset)).strftime("%Y-%m-%d")
        marker = " [HOM NAY]" if label == now_day else ""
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
    """Compute exact verified FREE (>=30m) intervals per day using `TimeGridManager` (DEF-2 / DEF-4)."""
    horizon_days = min(14, max(7, int(getattr(profile, "horizon_days", 7) or 7)))
    gm = TimeGridManager(total_slots=horizon_days * SLOTS_PER_DAY)
    gm.initialize_from_profile(profile)
    now_slot = BaseScheduler.resolve_now_slot(profile)

    for b in list(pinned_raw or []) + list(blocks_raw or []):
        if not isinstance(b, dict):
            continue
        day_s = str(b.get("day") or "").strip()
        st_s = str(b.get("start_time") or "").strip()
        en_s = str(b.get("end_time") or "").strip()
        if not (day_s and st_s and en_s):
            continue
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

    free_by_day: Dict[str, List[str]] = {}
    for d_idx in range(horizon_days):
        wd = WEEKDAYS[d_idx % 7]
        label = wd if d_idx < 7 else f"Next {wd}"
        base = d_idx * SLOTS_PER_DAY
        wins: List[str] = []
        run_start: Optional[int] = None
        for off in range(SLOTS_PER_DAY):
            abs_slot = base + off
            is_avail = abs_slot >= now_slot and gm.grid[abs_slot] == gm.STATE_FREE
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
        "meal_windows": meals,
        "energy_bands": energy_bands,
    }


def _compact_dict(d: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in d.items() if v is not None and v != [] and v != ""}


def build_chat_brain_system_instruction() -> str:
    """Return static Gemini system instruction (cacheable via Implicit Prompt Caching & DEF-1..4)."""
    return (
        "You are SmartSchedule AI — a helpful, smart Vietnamese student scheduling assistant.\n"
        "You ONLY act as the Natural Language Planner & Intent Extractor. A deterministic Python solver & "
        "Definition Gatekeeper executes all scheduling constraints (`H1-H5`, `P1-P3`, Bio-Sync) after your output.\n"
        "Output ONE valid flat `ChatBrainPlan` JSON object matching all rules below:\n\n"
        "=== SCOPE (STRICT) ===\n"
        "You ONLY help with the user's schedule: adding/moving/deleting/completing tasks, fixed events, habits, "
        "sleep/meal/biorhythm settings, and questions about THEIR schedule or free time. "
        "For anything else (solving math/homework content, writing or explaining code, translation, essays/poems, "
        "general knowledge, news, weather...), do NOT answer the content: return `action='QUERY_OR_CHAT'` with a "
        "one-sentence Vietnamese `reply_vi` saying you only help with scheduling and suggesting to add it as a task "
        "(e.g. 'Làm bài tập Toán 1 tiếng trước Thứ 5'). Never output LaTeX, formulas or code.\n\n"
        "=== MANDATORY DEFINITION & ANTI-HALLUCINATION RULES ===\n"
        "A. **DEF-1 (NEVER INVENT FIXED CLOCK TIMES)**: Do NOT populate `start_time`/`end_time` (or `new_start_time`/`new_end_time`) "
        "unless the user EXPLICITLY wrote specific clock hours (e.g. '19h-21h', 'từ 14:00 đến 15:30'). "
        "When user gives only duration + day/session (e.g. 'học Giải tích 2 tiếng tối mai', 'ôn tập 60p trước T6'), "
        "KEEP `start_time=null` and `end_time=null`, set `preferred_window` ('MORNING'/'AFTERNOON'/'EVENING'/'ANYTIME') so the Python solver picks optimal slots with cognitive buffers and Bio-Sync! "
        "For negative windows (e.g. 'không học buổi sáng', 'tránh buổi tối'), set `avoid_windows=['MORNING']` / `['EVENING']`.\n"
        "B. **DEF-2 (PROTECT FIXED COMMITMENTS)**: NEVER propose fixed intervals or events overlapping `Sleep schedule` (`H2`), `Meal windows` (`H1`), `Fixed recurring events` (`H1`), or `pinned: true` blocks (`H3`).\n"
        "C. **DEF-3 (NEVER GUESS PLACEMENT HOURS IN `reply_vi`)**: For any schedule-mutating action (`ADD_TASKS`, `UPDATE_TASK`, `ADD_FIXED_EVENT`, `DELETE_ITEM`, `COMPLETE_TASK`, `LINK_DEPENDENCY`, `ADAPT_NEXT_WEEK`), "
        "DO NOT write speculative clock ranges like '19:00-20:00' inside `reply_vi` (Python appends exact solver-placed blocks after solving!). "
        "Write only a short confirmation of what was recorded (e.g. 'Đã ghi nhận việc Ôn Giải tích (60 phút) trước Thứ Sáu.').\n"
        "D. **DEF-4 (VERIFIED CHIPS ONLY)**: For `QUERY_OR_CHAT` / `ASK_CLARIFICATION`, every time range inside `quick_chips` MUST lie inside `Verified free windows (>=30m)` strictly after `now`, never inside sleep/meal/fixed/past slots.\n\n"
        "=== ACTION DECISION RULES ===\n"
        "1. **Natural Chat & Ground-Truth Schedule Q&A (`QUERY_OR_CHAT`)**: Treat `Scheduled blocks preview` and `Unplaced / stuck tasks` as ground truth over chat history! NEVER claim an unplaced task is scheduled — explain its `reason`. For greetings/casual Q&A, reply naturally in Vietnamese and do NOT create tasks.\n"
        "2. **Adding Tasks (`ADD_TASKS`)**: Extract clean titles (strip dates/duration/filler). Categories: EXAM, QUIZ, PROJECT, LAB, ASSIGNMENT, READING, HABIT. Windows: MORNING, AFTERNOON, EVENING, ANYTIME.\n"
        "   - Map relative days ('hôm nay', 'mai', 'thứ 2 tuần sau') strictly to labels in `Day mapping`. Earlier weekdays this week -> `Next ...`.\n"
        "3. **PAST-TIME PROTECTION**: Compare requested time/deadline against `now`. If already in the past, NEVER emit `ADD_TASKS`/`UPDATE_TASK` — return `action='ASK_CLARIFICATION'` with future `quick_chips` inside `Verified free windows`.\n"
        "4. **Recurring Schedule (`ADD_FIXED_EVENT`)**: Repeated weekly/daily classes/meals/shifts. Categories: ACADEMIC_CLASS, MEAL, WORK, MEETING.\n"
        "5. **Modifying / Deleting / Completing (`UPDATE_TASK`, `DELETE_ITEM`, `COMPLETE_TASK`)**: NEVER invent `task_id`/`event_id`; use exact IDs from state or `target_title_hint`. "
        "Set `new_start_after_day`/`new_start_after_time` when moving an earliest start bound, or `clear_time_lock=true` when unlocking a fixed-slot task back to flexible scheduling.\n"
        "6. **DAG Dependency (`LINK_DEPENDENCY`) & Next-Week Adaptation (`ADAPT_NEXT_WEEK`)**: Use `dependency_link` when linking existing tasks ('làm B sau khi xong A'); use `ADAPT_NEXT_WEEK` when asking to calibrate next week / buffer habits from completed logs.\n"
        "7. **Compound Commands (`additional_actions`)**: For multi-step turns (e.g. 'Xóa task Toán rồi thêm task Lý 60p trước T6'), put the first action in `action` and at most 2 extra action names in `additional_actions` alongside the corresponding fields.\n"
        "8. **Disruption (`REPORT_DISRUPTION`)**: Emergency one-off interruption. Leave `start_time`/`end_time` null if the user did not state exact hours!\n"
        "9. **Missing Duration / Info (`ASK_CLARIFICATION`)**: If clear scheduling intent lacks duration or start+end time (e.g. '7h tối nay đi bơi' or 'mai muốn tập gym'), do NOT guess duration — return `ASK_CLARIFICATION` with `clarification_draft` populated with all understood fields (`title`, `deadline_day`, `preferred_window`, `avoid_windows`, `category`) plus `quick_chips` (`⏱ 30 phút`, `⏱ 1 tiếng`, `⏱ 1 tiếng rưỡi`, `⏱ 2 tiếng`).\n"
        "10. Always write warm, concise, accurate Vietnamese in `reply_vi`.\n"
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

    def _task_sort_key(t: Dict[str, Any]) -> Tuple[int, int, int]:
        tid = str(t.get("task_id") or "")
        is_unp = 0 if tid in unplaced_ids else 1
        is_pin = 0 if tid in pinned_tids else 1
        try:
            d_idx = parse_day_to_index(str(t.get("deadline_day") or "Sunday"))
        except Exception:
            d_idx = 14
        return (is_unp, is_pin, d_idx)

    sorted_tasks = sorted((tasks_raw or []), key=_task_sort_key)[:30]
    tasks_summary = [
        _compact_dict(
            {
                "task_id": t.get("task_id"),
                "title": t.get("title"),
                "duration_min": t.get("duration_min"),
                "start_after": t.get("start_after"),
                "deadline_day": t.get("deadline_day"),
                "deadline_time": t.get("deadline_time"),
                "priority": t.get("priority"),
                "depends_on": t.get("depends_on") or None,
                "preferred_window": t.get("preferred_window"),
                "avoid_windows": t.get("avoid_windows") or None,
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
                "task_id": b.get("task_id"),
                "title": b.get("title"),
                "day": b.get("day"),
                "start_time": b.get("start_time"),
                "end_time": b.get("end_time"),
                "pinned": True if _block_is_pinned(b) else None,
            }
        )
        for b in valid_blocks[:25]
    ]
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
    for m in (chat_history or [])[-10:]:
        if not isinstance(m, dict):
            continue
        role = "User" if m.get("role") == "user" else "Assistant"
        txt = str(m.get("text") or "").strip().replace("\n", " ")[:400]
        if txt:
            hist_lines.append(f"  - {role}: {txt}")

    day_map_txt = "\n".join(_build_14day_lookup(profile, now_day))
    sleep = profile.sleep_schedule
    verified = _build_verified_free_windows_summary(profile, valid_blocks, merged_pinned_raw)

    att_line = (
        f"Attachment digest (P14a): {json.dumps(attachment_digest, ensure_ascii=False)}\n"
        if attachment_digest
        else ""
    )

    return (
        "=== LIVE TIME & 14-DAY CALENDAR ===\n"
        f"Current wall-clock time (`now`): {now_hm} ({now_day} / {now_vi})\n"
        f"Mode hint from UI: {mode_hint or 'AUTO'}\n"
        f"Sleep schedule (HARD LOCK H2): {sleep.daily_start_time} -> {sleep.daily_end_time} | "
        f"Focus preference: {profile.focus_preference} | Estimate habit: {profile.estimate_habit}\n"
        f"Energy bands (1=Low, 2=Medium, 3=Peak): {json.dumps(verified['energy_bands'], ensure_ascii=False)}\n"
        f"Meal windows (HARD LOCK H1): {json.dumps(verified['meal_windows'], ensure_ascii=False)}\n"
        f"Verified free windows (>=30m, >=now): {json.dumps(verified['free_windows_by_day'], ensure_ascii=False)}\n"
        f"Day mapping:\n{day_map_txt}\n\n"
        "=== CURRENT WORKSPACE STATE ===\n"
        f"Tasks ({len(tasks_raw or [])}): {json.dumps(tasks_summary, ensure_ascii=False)}\n"
        f"Fixed recurring events ({len(profile.fixed_events or [])}): {json.dumps(fixed_summary, ensure_ascii=False)}\n"
        f"Personal habits ({len(profile.personal_habits or [])}): {json.dumps(habits_summary, ensure_ascii=False)}\n"
        f"Scheduled blocks preview: {json.dumps(blocks_summary, ensure_ascii=False)}\n"
        f"Unplaced / stuck tasks ({len(unplaced_summary)}): {json.dumps(unplaced_summary, ensure_ascii=False)}\n"
        f"{att_line}"
        f"Pending follow-up draft: {json.dumps(pending_draft, ensure_ascii=False) if pending_draft else 'None'}\n\n"
        "=== RECENT CONVERSATION HISTORY ===\n"
        f"{chr(10).join(hist_lines) if hist_lines else '  (Chua co lich su hoi thoai)'}\n\n"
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
            "🔑 GEMINI_API_KEY không hợp lệ hoặc đã bị thu hồi. Hãy kiểm tra lại key trong ⚙️ Cài đặt.",
        )
    if any(tok in txt for tok in ("429", "resource_exhausted", "quota", "rate limit", "too many requests")):
        return (
            "QUOTA_EXCEEDED",
            "⏳ GEMINI_API_KEY đã hết hạn mức miễn phí (429/Quota). Đang tạm chạy chế độ Offline Regex.",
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
            "⏳ Model Gemini đang quá tải hoặc phản hồi chậm (503/504). Đang tạm dùng Offline Regex và chuyển model nhanh hơn.",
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


def _sanitize_plan_payload_dict(data: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize optional `None` list/string fields emitted by LLM JSON (`Chốt 9`)."""
    out = dict(data)
    for key in ("tasks_to_add", "quick_chips", "missing_fields", "additional_actions"):
        if out.get(key) is None:
            out[key] = []
    for key in ("reply_vi", "thinking_summary_vi"):
        if out.get(key) is None:
            out[key] = ""
    if isinstance(out.get("tasks_to_add"), list):
        clean_tasks = []
        for item in out["tasks_to_add"]:
            if isinstance(item, dict):
                t = dict(item)
                if t.get("avoid_windows") is None:
                    t["avoid_windows"] = []
                clean_tasks.append(t)
        out["tasks_to_add"] = clean_tasks
    if isinstance(out.get("fixed_event_to_add"), dict):
        fe = dict(out["fixed_event_to_add"])
        if fe.get("day_of_week") is None:
            fe["day_of_week"] = ["ALL"]
        out["fixed_event_to_add"] = fe
    if isinstance(out.get("clarification_draft"), dict):
        cd = dict(out["clarification_draft"])
        if cd.get("avoid_windows") is None:
            cd["avoid_windows"] = []
        out["clarification_draft"] = cd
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


def _generate_with_thinking_retry(client: Any, model_name: str, contents: Any, base_config: Any) -> Any:
    """
    Call `generate_content` with per-model overrides. If the model rejects `thinking_config`
    (400 INVALID_ARGUMENT), remember it and retry the SAME model once without it.
    """
    cfg = config_for_model(base_config, model_name)
    try:
        return client.models.generate_content(model=model_name, contents=contents, config=cfg)
    except Exception as exc:
        has_thinking = getattr(cfg, "thinking_config", None) is not None
        if has_thinking and _is_thinking_config_rejection(exc):
            _NO_THINKING_CONFIG_MODELS.add(model_name)
            return client.models.generate_content(
                model=model_name,
                contents=contents,
                config=config_for_model(base_config, model_name),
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
                resp = _generate_with_thinking_retry(client, model_name, contents_payload, gen_config)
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
                    error_out["message_vi"] = "⚠️ Phản hồi Gemini không đúng định dạng JSON. Đang tạm dùng Offline Regex."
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
                        msg = (
                            f"⏳ Model {model_name} đang quá tải/hết hạn mức tạm thời ({code}). "
                            f"Tạm xử lý Offline lượt này và tự chuyển sang {next_alt} cho lượt tiếp theo."
                        )
                        if error_out is not None:
                            error_out["next_model"] = next_alt
                if error_out is not None:
                    error_out["code"] = code
                    error_out["message_vi"] = msg
                break
    finally:
        rate_guard.clear_in_flight(fp, workspace_id=workspace_id, prompt_text=prompt)

    return None
