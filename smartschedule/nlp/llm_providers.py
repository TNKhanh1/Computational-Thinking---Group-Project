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


def _provider_settings(provider: str) -> Tuple[str, str, str]:
    preset = _PRESETS.get(provider) or {}
    key = str(os.getenv(preset.get("key_env", "")) or "").strip()
    base = str(os.getenv(preset.get("base_env", "")) or preset.get("default_base", "")).strip().rstrip("/")
    model = str(os.getenv(preset.get("model_env", "")) or preset.get("default_model", "")).strip()
    return key, base, model


def is_provider_configured(provider: str) -> bool:
    if provider not in _PRESETS:
        return False
    key, base, model = _provider_settings(provider)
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
    from smartschedule.nlp.chat_brain import ChatBrainPlan

    schema = json.dumps(ChatBrainPlan.model_json_schema(), ensure_ascii=False, separators=(",", ":"))
    return (
        "\n\nOUTPUT FORMAT: respond with exactly ONE json object (no markdown, no prose) that validates "
        f"against this JSON Schema:\n{schema}"
    )


def _classify_http_failure(provider: str, status: Optional[int], body_txt: str, exc: Optional[Exception]) -> Tuple[str, str]:
    label = (_PRESETS.get(provider) or {}).get("label", provider)
    key_env = (_PRESETS.get(provider) or {}).get("key_env", "API_KEY")
    low = str(body_txt or exc or "").lower()
    if status in (401, 403):
        return "INVALID_API_KEY", f"🔑 {key_env} ({label}) không hợp lệ hoặc đã bị thu hồi."
    if status == 402 or "insufficient balance" in low:
        return "QUOTA_EXCEEDED", f"⏳ Tài khoản {label} đã hết số dư (402). Đang tạm chạy chế độ Offline Regex."
    if status == 429 or "rate limit" in low:
        return "QUOTA_EXCEEDED", f"⏳ {label} đang giới hạn tần suất (429). Đang tạm chạy chế độ Offline Regex."
    if (status is not None and status >= 500) or "timeout" in low or "timed out" in low:
        return "MODEL_BUSY", f"⏳ {label} đang quá tải hoặc phản hồi chậm. Đang tạm chạy chế độ Offline Regex."
    return "API_ERROR", f"⚠️ Không gọi được {label} (lỗi mạng hoặc dịch vụ). Đang tạm chạy chế độ Offline Regex."


def plan_with_openai_compatible(
    provider: str,
    *,
    system_instruction: str,
    user_context: str,
    prompt: str,
    workspace_id: str,
    parse_fn: Callable[[str], Any],
    error_out: Optional[Dict[str, Any]] = None,
    http_post: Optional[Callable[..., Any]] = None,
) -> Optional[Tuple[Any, Dict[str, Any]]]:
    """
    One `POST {base}/chat/completions` (JSON mode) -> validated `ChatBrainPlan` or `None`.
    `http_post` is injectable for tests (defaults to `httpx.post`).
    """
    if not is_provider_configured(provider):
        return None
    key, base, model = _provider_settings(provider)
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

    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_instruction + _json_contract_instruction()},
            {"role": "user", "content": user_context},
        ],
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
                error_out["message_vi"] = "⚠️ Phản hồi LLM dự phòng không đúng định dạng JSON. Đang tạm dùng Offline Regex."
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
