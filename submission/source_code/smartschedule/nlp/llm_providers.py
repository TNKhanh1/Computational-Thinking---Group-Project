"""
Optional OpenAI-compatible LLM providers for the Chat Brain (`smartschedule.nlp.llm_providers`).

Purpose: keep the chatbot "online" when the Gemini Free Tier is exhausted/overloaded, or let the team
A/B another model, WITHOUT changing who owns scheduling. A provider only returns a `ChatBrainPlan`
(intent + extracted fields); the plan then passes the same deterministic gatekeeper
(`brain_executor`: DEF-1..DEF-4) and the solver (`ScheduleController`) as a Gemini plan.

Configuration (all via `environments/.env`, no UI change):
  LLM_PROVIDER_ORDER=gemini,deepseek          # try order; default "gemini,deepseek,openai_compat"
  DEEPSEEK_API_KEY=sk-...                      # https://platform.deepseek.com (paid, no free tier)
  DEEPSEEK_MODEL=deepseek-chat                 # optional
  DEEPSEEK_BASE_URL=https://api.deepseek.com   # optional
  LLM_FALLBACK_API_KEY / LLM_FALLBACK_BASE_URL / LLM_FALLBACK_MODEL
                                               # any OpenAI-compatible endpoint (OpenRouter, Groq, Ollama...)
  LLM_FALLBACK_TIMEOUT_SEC=25                  # optional

Each provider: at most 1 HTTP call per chat turn, its own rate-guard bucket (`provider:sha256[:12]`),
keys never logged or returned.
"""

from __future__ import annotations

import json
import os
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from smartschedule.nlp.llm_rate_guard import get_rate_guard, key_fingerprint

_KNOWN_PROVIDERS = ("gemini", "deepseek", "openai_compat")
_DEFAULT_ORDER = ("gemini", "deepseek", "openai_compat")

_PRESETS: Dict[str, Dict[str, str]] = {
    "deepseek": {
        "label": "DeepSeek",
        "key_env": "DEEPSEEK_API_KEY",
        "base_env": "DEEPSEEK_BASE_URL",
        "default_base": "https://api.deepseek.com",
        "model_env": "DEEPSEEK_MODEL",
        "default_model": "deepseek-chat",
    },
    "openai_compat": {
        "label": "LLM dự phòng",
        "key_env": "LLM_FALLBACK_API_KEY",
        "base_env": "LLM_FALLBACK_BASE_URL",
        "default_base": "",
        "model_env": "LLM_FALLBACK_MODEL",
        "default_model": "",
    },
}


def resolve_provider_order() -> List[str]:
    """Provider try-order from `LLM_PROVIDER_ORDER` (unknown names ignored, duplicates removed)."""
    raw = str(os.getenv("LLM_PROVIDER_ORDER") or "").strip()
    names = [n.strip().lower() for n in raw.split(",") if n.strip()] if raw else list(_DEFAULT_ORDER)
    out: List[str] = []
    for n in names:
        if n in _KNOWN_PROVIDERS and n not in out:
            out.append(n)
    return out or list(_DEFAULT_ORDER)


def _provider_settings(provider: str, api_key_override: Optional[str] = None) -> Tuple[str, str, str]:
    preset = _PRESETS.get(provider) or {}
    env_key = str(os.getenv(preset.get("key_env", "")) or "").strip()
    key = env_key or str(api_key_override or "").strip()
    base = str(os.getenv(preset.get("base_env", "")) or preset.get("default_base", "")).strip().rstrip("/")
    model = str(os.getenv(preset.get("model_env", "")) or preset.get("default_model", "")).strip()
    return key, base, model


def is_provider_configured(provider: str, api_key_override: Optional[str] = None) -> bool:
    if provider not in _PRESETS:
        return False
    key, base, model = _provider_settings(provider, api_key_override=api_key_override)
    return bool(key and base and model)


def configured_fallback_providers() -> List[str]:
    return [p for p in resolve_provider_order() if p != "gemini" and is_provider_configured(p)]


def _timeout_sec() -> float:
    raw = str(os.getenv("LLM_FALLBACK_TIMEOUT_SEC") or "").strip()
    try:
        return max(5.0, min(90.0, float(raw))) if raw else 25.0
    except ValueError:
        return 25.0


def _json_contract_instruction() -> str:
    return (
        "\n\nOUTPUT FORMAT: Respond with strictly ONE valid JSON object (no markdown fences, no extra prose). "
        "Emit `thinking_summary_vi` FIRST (1-3 concise Vietnamese sentences reasoning about intent, target task/date, "
        "and constraints) BEFORE `action`. Omit unused optional/null fields or set null.\n"
        "Top-level keys of `ChatBrainPlan`:\n"
        "- thinking_summary_vi: string (FIRST)\n"
        "- action: one of ADD_TASKS | ADD_FIXED_EVENT | UPDATE_FIXED_EVENT | UPDATE_TASK | REARRANGE_TASKS | "
        "DELETE_ITEM | COMPLETE_TASK | REPORT_DISRUPTION | UPDATE_PROFILE | LINK_DEPENDENCY | "
        "ADAPT_NEXT_WEEK | QUERY_OR_CHAT | ASK_CLARIFICATION\n"
        "- reply_vi: string\n"
        "- tasks_to_add: [BrainTaskSpec]\n"
        "- fixed_event_to_add: BrainFixedEventSpec | null\n"
        "- fixed_events_to_add: [BrainFixedEventSpec]\n"
        "- fixed_event_update: BrainFixedEventUpdateSpec | null\n"
        "- task_update: BrainTaskUpdateSpec | null\n"
        "- rearrange_spec: BrainRearrangeSpec | null\n"
        "- delete_target: BrainDeleteSpec | null\n"
        "- complete_target: BrainCompleteSpec | null\n"
        "- disruption: BrainDisruptionSpec | null\n"
        "- profile_update: BrainProfileSpec | null\n"
        "- dependency_link: BrainDependencySpec | null\n"
        "- clarification_draft: BrainTaskSpec | null\n"
        "- clarification_fixed_event: BrainFixedEventSpec | null\n"
        "- additional_actions: up to 2 from [DELETE_ITEM, COMPLETE_TASK, UPDATE_TASK, UPDATE_FIXED_EVENT, "
        "ADD_FIXED_EVENT, ADD_TASKS, LINK_DEPENDENCY, UPDATE_PROFILE]\n"
        "- quick_chips: [{\"label\": str, \"prompt\": str}]\n"
        "- missing_fields: [str]\n"
        "Nested specs (exact field names):\n"
        "- BrainTaskSpec: {title!, duration_min:int(15..720,def 60), deadline_day:Monday..Sunday|'Next ...'|null, "
        "deadline_time:'HH:MM'(def '23:59'), start_time:'HH:MM'|null, end_time:'HH:MM'|null, "
        "start_after_day:str|null, start_after_time:'HH:MM'|null, priority:1..5(def 3), category:str(def 'ASSIGNMENT'), "
        "cognitive_load:1..3(def 2), is_splittable:bool|null, preferred_window:'MORNING'|'AFTERNOON'|'EVENING'|'ANYTIME'|null, "
        "avoid_windows:['MORNING'|'AFTERNOON'|'EVENING'], avoid_days:[day_str], depends_on_task_id:str|null, "
        "max_days_span:1..14|null, target_chunk_count:1..14|null}\n"
        "- BrainFixedEventSpec: {title!, day_of_week:['ALL']|[day_str], start_time:'HH:MM'|null, "
        "end_time:'HH:MM'|null, category:'ACADEMIC_CLASS'|'MEAL'|'WORK'|'MEETING'|'PERSONAL'}\n"
        "- BrainFixedEventUpdateSpec: {target_event_id, target_title_hint, new_title, new_day_of_week:[day_str]|null, "
        "new_start_time, new_end_time, new_duration_min:int(15..720), new_category}\n"
        "- BrainTaskUpdateSpec: {target_task_id, target_title_hint, new_title, new_duration_min, new_deadline_day, "
        "new_deadline_time, new_start_time, new_end_time, new_start_after_day, new_start_after_time, clear_time_lock:bool, "
        "new_priority, new_cognitive_load, new_is_splittable:bool, new_preferred_window, new_avoid_windows:[str], "
        "new_avoid_days:[str], new_max_days_span:1..14, new_target_chunk_count:1..14, clear_avoid_days:bool}\n"
        "- BrainRearrangeSpec: {mode:'DIFFICULTY_ASC'|'DIFFICULTY_DESC'|'DIFFICULTY_PARETO'|'PRIORITY_DESC'|"
        "'DURATION_ASC'|'DURATION_DESC'|'ALTERNATIVE_SLOTS', target_title_hint}\n"
        "- BrainDeleteSpec: {target_type:'TASK'|'FIXED_EVENT'|'HABIT'|'ALL_TASKS', target_id, target_ids:[str], target_title_hint}\n"
        "- BrainCompleteSpec: {target_task_id, target_title_hint, actual_min:int|null}\n"
        "- BrainDisruptionSpec: {title!, day_of_week:str|null, start_time:'HH:MM'|null, end_time:'HH:MM'|null}\n"
        "- BrainProfileSpec: {sleep_start, sleep_end, focus_preference, estimate_habit, "
        "default_work_rhythm:'LIGHT'|'BALANCED'|'FLOW', pacing_style:'EARLY_FINISH'|'EVEN_SPREAD'|'DEADLINE_DRIVEN', "
        "recovery_style:'SHORT_BREAK'|'MODERATE_BREAK'|'SEPARATE_SESSION', morning_level:1..3, afternoon_level:1..3, "
        "evening_level:1..3, night_level:1..3, add_habit_name, add_habit_window, add_habit_freq:1..7, add_habit_dur:int, "
        "add_habit_avoid_days:[str], remove_habit_name}\n"
        "- BrainDependencySpec: {prerequisite_task_id, prerequisite_title_hint, dependent_task_id, dependent_title_hint}"
    )


def _classify_http_failure(provider: str, status: Optional[int], body_txt: str, exc: Optional[Exception]) -> Tuple[str, str]:
    low = str(body_txt or exc or "").lower()
    if status in (401, 403):
        return "INVALID_API_KEY", "API key không hợp lệ."
    if status == 402 or "insufficient balance" in low:
        return "QUOTA_EXCEEDED", "Hệ thống quá tải."
    if status == 429 or "rate limit" in low:
        return "QUOTA_EXCEEDED", "Hệ thống quá tải."
    if (status is not None and status >= 500) or "timeout" in low or "timed out" in low:
        return "MODEL_BUSY", "Hệ thống quá tải."
    return "API_ERROR", "Hệ thống quá tải."


def plan_with_openai_compatible(
    provider: str,
    *,
    system_instruction: str,
    user_context: str,
    prompt: str,
    workspace_id: str,
    parse_fn: Callable[[str], Any],
    chat_history: Optional[List[Dict[str, Any]]] = None,
    error_out: Optional[Dict[str, Any]] = None,
    http_post: Optional[Callable[..., Any]] = None,
    api_key_override: Optional[str] = None,
) -> Optional[Tuple[Any, Dict[str, Any]]]:
    """
    One `POST {base}/chat/completions` (JSON mode) -> validated `ChatBrainPlan` or `None`.
    `http_post` is injectable for tests (defaults to `httpx.post`).
    """
    if not is_provider_configured(provider, api_key_override=api_key_override):
        return None
    key, base, model = _provider_settings(provider, api_key_override=api_key_override)
    rate_guard = get_rate_guard()
    fp = key_fingerprint(provider, key)

    deduped = rate_guard.get_deduped_plan(fp, workspace_id, prompt)
    if isinstance(deduped, tuple) and len(deduped) == 2:
        return deduped[0], {**deduped[1], "deduped": True}

    can_call, guard_code, guard_msg = rate_guard.check_can_call(
        fp, active_model=model, workspace_id=workspace_id, prompt_text=prompt, check_dedupe=True
    )
    if not can_call:
        if error_out is not None:
            error_out["code"] = guard_code
            error_out["message_vi"] = guard_msg
        return None

    if http_post is None:
        try:
            import httpx
        except ImportError:
            return None
        http_post = httpx.post

    messages: List[Dict[str, str]] = [
        {"role": "system", "content": system_instruction + _json_contract_instruction()},
    ]
    if chat_history:
        for msg in list(chat_history)[-6:]:
            if not isinstance(msg, dict):
                continue
            txt = str(msg.get("text") or msg.get("content") or "").strip()
            if not txt:
                continue
            role = "assistant" if str(msg.get("role") or "").lower() == "assistant" else "user"
            if messages[-1]["role"] == role and role != "system":
                messages[-1]["content"] = f"{messages[-1]['content']}\n{txt[:600]}"
            else:
                messages.append({"role": role, "content": txt[:600]})
    if messages[-1]["role"] == "user":
        # Keep the live snapshot + current prompt as its own clean user turn if last history msg was user
        messages.append({"role": "assistant", "content": "Đã ghi nhận ngữ cảnh trước đó."})
    messages.append({"role": "user", "content": user_context})

    body = {
        "model": model,
        "messages": messages,
        "temperature": 0.1,
        "max_tokens": 2048,
        "response_format": {"type": "json_object"},
        "stream": False,
    }
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}

    t0 = time.perf_counter()
    rate_guard.record_attempt(fp, workspace_id=workspace_id, prompt_text=prompt)
    try:
        status: Optional[int] = None
        body_txt = ""
        try:
            resp = http_post(f"{base}/chat/completions", json=body, headers=headers, timeout=_timeout_sec())
            status = int(getattr(resp, "status_code", 0) or 0)
            body_txt = str(getattr(resp, "text", "") or "")
        except Exception as exc:
            code, msg = _classify_http_failure(provider, None, "", exc)
            if code in ("QUOTA_EXCEEDED", "MODEL_BUSY"):
                rate_guard.record_rate_or_server_failure(fp, model, code, msg, exc, workspace_id=workspace_id, prompt_text=prompt)
            if error_out is not None:
                error_out["code"], error_out["message_vi"] = code, msg
            return None

        if status != 200:
            code, msg = _classify_http_failure(provider, status, body_txt, None)
            if code in ("QUOTA_EXCEEDED", "MODEL_BUSY"):
                rate_guard.record_rate_or_server_failure(fp, model, code, msg, body_txt, workspace_id=workspace_id, prompt_text=prompt)
            if error_out is not None:
                error_out["code"], error_out["message_vi"] = code, msg
            return None

        try:
            data = resp.json()
            content = str(((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "")
        except Exception:
            content = ""
        plan = parse_fn(content) if content else None
        if plan is None:
            if error_out is not None:
                error_out["code"] = "API_ERROR"
                error_out["message_vi"] = "Hệ thống quá tải."
            return None

        meta = {
            "model_used": model,
            "provider": provider,
            "parse_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        }
        rate_guard.record_success(fp, model, workspace_id=workspace_id, prompt_text=prompt, result=(plan, meta))
        return plan, meta
    finally:
        rate_guard.clear_in_flight(fp, workspace_id=workspace_id, prompt_text=prompt)
