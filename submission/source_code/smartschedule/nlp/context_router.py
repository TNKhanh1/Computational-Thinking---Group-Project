"""
Online Lightweight Context-Parsing Model Router (Layer 4 NLP — Layer B).

Uses Google Gemini Flash-Lite / Flash with strict structured JSON schema output
(`thinking_budget=0`, `0 MB` local RAM, `~220-550 ms` cloud latency) to distill natural
prompts into crisp titles, bounds, and human thinking summaries, falling back transparently
to the deterministic Clause-Level Condenser when offline or during unit tests.
"""

from __future__ import annotations

import os
import re
from typing import Any, Dict, List, Literal, Optional, Tuple

from pydantic import BaseModel, Field

from smartschedule.nlp.clause_condenser import _clean_conversational_title
from smartschedule.nlp.free_context_engine import extract_context_free_model
from smartschedule.nlp.llm_rate_guard import get_rate_guard, key_fingerprint
from smartschedule.nlp.parser_controller import _load_local_env, genai, genai_types

_ONLINE_CONTEXT_MODELS = (
    "gemini-3.5-flash",
    "gemini-3.6-flash",
    "gemini-3.7-flash",
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
)
_UNAVAILABLE_CONTEXT_MODELS: set[str] = set()
_CONTEXT_CLIENT_CACHE: Dict[Tuple[str, bool], Any] = {}


def _get_context_client(api_key: str) -> Any:
    use_vertex = os.getenv("GEMINI_USE_VERTEX", "").strip() == "1"
    fp = key_fingerprint("vertex" if use_vertex else "gemini", api_key)
    cache_key = (fp, use_vertex)
    cached = _CONTEXT_CLIENT_CACHE.get(cache_key)
    if cached is not None:
        return cached
    if len(_CONTEXT_CLIENT_CACHE) >= 8:
        _CONTEXT_CLIENT_CACHE.pop(next(iter(_CONTEXT_CLIENT_CACHE)))
    kwargs: Dict[str, Any] = {"api_key": api_key}
    if use_vertex:
        kwargs["vertexai"] = True
    if genai_types is not None and hasattr(genai_types, "HttpOptions"):
        http_kwargs: Dict[str, Any] = {"timeout": 12000}
        if hasattr(genai_types, "HttpRetryOptions"):
            http_kwargs["retry_options"] = genai_types.HttpRetryOptions(attempts=1)
        kwargs["http_options"] = genai_types.HttpOptions(**http_kwargs)
    client = genai.Client(**kwargs)
    _CONTEXT_CLIENT_CACHE[cache_key] = client
    return client


class ChatContextExtractionSchema(BaseModel):
    """Structured JSON schema returned by the online lightweight context-parsing model."""

    intent: Literal["ADD_TASK", "ADD_RECURRING", "MODIFY_HIDDEN", "ADJUST_DEADLINE"] = "ADD_TASK"
    is_single_task: bool = Field(
        default=True,
        description="True when the prompt describes 1 single task with a start bound, deadline bound, and duration.",
    )
    concise_title: str = Field(
        default="",
        description=(
            "Clean, concise 3-7 word Vietnamese/English task title stripped of all time bounds, durations, "
            "and filler words like 'môn', 'học phần', 'cần hoàn thành trong tổng thời gian'. "
            "Example: 'Làm bài tập Computational Thinking'."
        ),
    )
    start_after_day: Optional[str] = Field(default=None, description="Monday..Sunday if start bound is stated.")
    start_after_time: Optional[str] = Field(default=None, description="HH:MM (24h) earliest start time.")
    deadline_day: Optional[str] = Field(default=None, description="Monday..Sunday (or Next Monday) deadline day.")
    deadline_time: Optional[str] = Field(default=None, description="HH:MM (24h) deadline time.")
    duration_min: Optional[int] = Field(default=None, description="Total work duration in minutes (e.g. 2 tiếng -> 120).")
    is_splittable: Optional[bool] = Field(
        default=None,
        description="False when user states 'liên tục', 'liền mạch', or 'không chia nhỏ'; True if 'chia nhỏ'.",
    )
    cognitive_load: Optional[int] = Field(default=None, ge=1, le=3)
    preferred_window: Optional[Literal["MORNING", "AFTERNOON", "EVENING", "ANYTIME"]] = None
    avoid_windows: List[str] = Field(default_factory=list)
    prerequisite_hint: Optional[str] = None
    week_offset_hint: int = 0
    human_thinking_summary_vi: str = Field(
        default="",
        description="1 short natural Vietnamese sentence explaining how context and hidden criteria were parsed.",
    )


def parse_context_with_online_model(
    prompt: str,
    now_day: str,
    api_key_override: Optional[str] = None,
    allow_online_llm: bool = True,
) -> Optional[Dict[str, Any]]:
    """
    Invoke the online lightweight Gemini context model if available, merged with
    deterministic/lazy-NLP negation (`avoid_windows`), prerequisite (`prerequisite_hint`),
    and next-week hints (`week_offset_hint`).
    """
    free_ctx = extract_context_free_model(prompt, now_day=now_day)

    def _offline_free_result() -> Optional[Dict[str, Any]]:
        if (
            free_ctx.get("avoid_windows")
            or free_ctx.get("prerequisite_hint")
            or int(free_ctx.get("week_offset_hint") or 0) > 0
        ):
            return {
                "intent": "ADD_TASK",
                "is_single_task": True,
                "concise_title": "",
                "avoid_windows": list(free_ctx.get("avoid_windows") or []),
                "prerequisite_hint": free_ctx.get("prerequisite_hint"),
                "week_offset_hint": int(free_ctx.get("week_offset_hint") or 0),
                "parser_engine_used": free_ctx.get("parser_engine_used", "free_deterministic_rules"),
                "parse_ms": free_ctx.get("parse_ms", 0.0),
            }
        return None

    if not allow_online_llm:
        return _offline_free_result()

    _load_local_env()
    if os.getenv("PYTEST_CURRENT_TEST") and os.getenv("ENABLE_ONLINE_CONTEXT_MODEL_IN_TESTS") != "1":
        return _offline_free_result()

    api_key = (api_key_override or os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key or genai is None or genai_types is None:
        return _offline_free_result()

    from smartschedule.nlp.chat_brain import _DEPRECATED_BRAIN_MODELS, _generate_with_thinking_retry

    use_vertex = os.getenv("GEMINI_USE_VERTEX", "").strip() == "1"
    fp = key_fingerprint("vertex" if use_vertex else "gemini", api_key)
    rate_guard = get_rate_guard()
    env_model = str(os.getenv("GEMINI_MODEL") or "").split("#", 1)[0].strip()
    cached_models = rate_guard.get_cached_models(fp)
    base_candidates = list(cached_models or _ONLINE_CONTEXT_MODELS)
    if env_model and env_model not in _DEPRECATED_BRAIN_MODELS:
        base_candidates = [env_model] + [m for m in base_candidates if m.lower() != env_model.lower()]
    raw_candidates = [
        m
        for m in base_candidates
        if m not in _UNAVAILABLE_CONTEXT_MODELS and m not in _DEPRECATED_BRAIN_MODELS
    ]
    uncooled = [m for m in raw_candidates if not rate_guard.is_model_cooled_down(fp, m)]
    cooled = [m for m in raw_candidates if rate_guard.is_model_cooled_down(fp, m)]
    candidates = uncooled + cooled
    first_model = candidates[0] if candidates else _ONLINE_CONTEXT_MODELS[0]
    can_call, _, _ = rate_guard.check_can_call(fp, active_model=first_model, check_dedupe=False)
    if not can_call:
        return _offline_free_result()

    sys_prompt = (
        "You are SmartSchedule's fast context extraction engine for Vietnamese & English student scheduling.\n"
        f"Reference current weekday: {now_day}.\n"
        f'User prompt: "{prompt}"\n\n'
        "Rules:\n"
        "1. Treat the prompt as 1 single task (`is_single_task=true`) when a start bound, deadline bound, and work duration describe one assignment.\n"
        "2. Summarize `concise_title` into a natural 3-7 word action phrase in the prompt's language, stripping ALL dates, times, durations, and filler words like 'môn', 'học phần', 'cần hoàn thành trong tổng thời gian', 'liên tục'. "
        "For example, 'Làm bài tập môn Computational Thinking, từ 19h tối thứ 3, đến 21h tối thứ 5, cần hoàn thành trong tổng thời gian 2 tiếng liên tục' -> concise_title='Làm bài tập Computational Thinking'.\n"
        "3. Map weekdays to Monday..Sunday (thứ 2=Monday, thứ 3=Tuesday, thứ 4=Wednesday, thứ 5=Thursday, thứ 6=Friday, thứ 7=Saturday, chủ nhật=Sunday) and 24h times ('19h tối'->'19:00', '21h tối'->'21:00').\n"
        "4. Set `is_splittable=false` if user specifies 'liên tục', 'liền mạch', 'không chia nhỏ'.\n"
        "5. Provide a 1-sentence Vietnamese `human_thinking_summary_vi` explaining what you understood."
    )

    try:
        client = _get_context_client(api_key)
    except Exception:
        return _offline_free_result()

    cfg_kwargs: Dict[str, Any] = {
        "response_mime_type": "application/json",
        "response_schema": ChatContextExtractionSchema,
        "temperature": 0.0,
    }

    try:
        gen_config = genai_types.GenerateContentConfig(**cfg_kwargs)
    except Exception:
        return _offline_free_result()

    attempts_made = 0
    for model_name in candidates:
        if model_name in _UNAVAILABLE_CONTEXT_MODELS:
            continue
        attempts_made += 1
        rate_guard.record_attempt(fp)
        try:
            resp = _generate_with_thinking_retry(
                client,
                model_name,
                sys_prompt,
                gen_config,
                prompt=prompt,
            )
            parsed = getattr(resp, "parsed", None)
            if parsed is None and getattr(resp, "text", None):
                raw_txt = str(resp.text).strip()
                if raw_txt.startswith("```"):
                    raw_txt = re.sub(r"^```(?:json)?\s*", "", raw_txt, flags=re.IGNORECASE)
                    raw_txt = re.sub(r"\s*```$", "", raw_txt).strip()
                parsed = ChatContextExtractionSchema.model_validate_json(raw_txt)
            if parsed is None:
                break

            rate_guard.record_success(fp, model_name)
            data = parsed.model_dump()
            raw_title = str(data.get("concise_title") or "").strip()
            if raw_title:
                data["concise_title"] = _clean_conversational_title(raw_title) or raw_title
            merged_avoid = list(dict.fromkeys([*(data.get("avoid_windows") or []), *(free_ctx.get("avoid_windows") or [])]))
            data["avoid_windows"] = merged_avoid
            if data.get("preferred_window") in merged_avoid:
                data["preferred_window"] = "ANYTIME"
            if not data.get("prerequisite_hint") and free_ctx.get("prerequisite_hint"):
                data["prerequisite_hint"] = free_ctx["prerequisite_hint"]
            if not data.get("week_offset_hint") and free_ctx.get("week_offset_hint"):
                data["week_offset_hint"] = int(free_ctx["week_offset_hint"])
            data["parser_engine_used"] = model_name
            data["parse_ms"] = free_ctx.get("parse_ms", 0.0)
            data["model_used"] = model_name
            return data
        except Exception as exc:
            err_msg = str(exc).lower()
            is_not_found = "404" in err_msg or "not_found" in err_msg or "no longer available" in err_msg
            if is_not_found and "api_key_invalid" not in err_msg:
                _UNAVAILABLE_CONTEXT_MODELS.add(model_name)
                if attempts_made < 2:
                    continue
                break
            if any(tok in err_msg for tok in ("429", "resource_exhausted", "quota", "rate limit", "too many requests")):
                rate_guard.record_rate_or_server_failure(
                    fp,
                    model_name,
                    "QUOTA_EXCEEDED",
                    "Gemini API đang tạm giới hạn tốc độ (429).",
                    exc,
                    unavailable=_UNAVAILABLE_CONTEXT_MODELS,
                )
            elif type(exc).__name__.lower() == "readtimeout" or any(
                tok in err_msg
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
                rate_guard.record_rate_or_server_failure(
                    fp,
                    model_name,
                    "MODEL_BUSY",
                    "Gemini API đang quá tải hoặc phản hồi chậm (503/504).",
                    exc,
                    unavailable=_UNAVAILABLE_CONTEXT_MODELS,
                )
            break

    return _offline_free_result()
