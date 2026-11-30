"""
Thread-safe Rate Guard, Circuit Breaker & Model Discovery Cache (`smartschedule.nlp.llm_rate_guard`).

Protects Google AI Studio Free Tier quotas (e.g. 10 RPM for Gemini Flash, 15 RPM for Flash-Lite)
using pure Python stdlib synchronization:
  - Per-key sliding-window RPM cap (`GEMINI_SAFE_RPM`: defaults to 8 RPM Flash / 12 RPM Flash-Lite)
  - Minimum inter-call pacing (`min_gap_sec = 1.0s` in production) + 5s duplicate-prompt cache/guard
  - Circuit breaker cooldown on HTTP 429/503 parsing server `retryDelay` with exponential backoff
  - Per-model cooldown tracking & 30-minute `models.list()` discovery cache
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
import hashlib
import os
import re
import threading
import time
from typing import Any, Deque, Dict, List, Optional, Tuple

_MAX_KEY_BUCKETS = 8
_MAX_RECENT_PROMPTS = 16
_DEFAULT_DISCOVERY_TTL_SEC = 1800.0
_DEDUPE_WINDOW_SEC = 5.0

_RETRY_DELAY_RE = re.compile(
    r"retrydelay['\"\s:=]+(\d+(?:\.\d+)?)s?|retry\s+(?:after|in)\s+(\d+(?:\.\d+)?)\s*s",
    re.IGNORECASE,
)


def key_fingerprint(provider: str, api_key: str) -> str:
    """Return a non-reversible key fingerprint (`provider:sha256[:12]`)."""
    clean = str(api_key or "").strip()
    if not clean:
        return f"{provider}:empty"
    digest = hashlib.sha256(clean.encode("utf-8")).hexdigest()[:12]
    return f"{provider}:{digest}"


def extract_retry_delay_sec(exc_or_msg: Any) -> Optional[float]:
    """Extract and clamp server-suggested `retryDelay` in seconds (`[5.0, 180.0]`)."""
    txt = str(exc_or_msg or "")
    if not txt:
        return None
    m = _RETRY_DELAY_RE.search(txt)
    if not m:
        return None
    raw_val = m.group(1) or m.group(2)
    try:
        secs = float(raw_val)
    except (TypeError, ValueError):
        return None
    return max(5.0, min(180.0, secs))


_DAILY_QUOTA_TOKENS = ("perday", "per_day", "per day", "requests per day", "daily limit", "rpd")
_MODEL_BUSY_COOLDOWN_SEC = (30.0, 60.0, 120.0, 300.0)
_MIN_MODEL_COOLDOWN_SEC = 15.0
_MAX_DAILY_COOLDOWN_SEC = 24 * 3600.0


def is_daily_quota_error(exc_or_msg: Any) -> bool:
    """Detect a per-day quota 429 (e.g. `quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier`)."""
    txt = str(exc_or_msg or "").lower().replace(" ", "")
    return any(tok.replace(" ", "") in txt for tok in _DAILY_QUOTA_TOKENS)


def seconds_until_daily_quota_reset(now_utc: Optional[datetime] = None) -> float:
    """Seconds until the next Google AI Studio daily quota reset (midnight Pacific time)."""
    from datetime import timedelta, timezone

    now = now_utc or datetime.now(timezone.utc)
    try:
        from zoneinfo import ZoneInfo

        pacific = now.astimezone(ZoneInfo("America/Los_Angeles"))
        next_mid = (pacific + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        secs = (next_mid - pacific).total_seconds()
    except Exception:
        # No tz database (Windows without `tzdata`): midnight PST = 08:00 UTC
        reset = now.replace(hour=8, minute=0, second=0, microsecond=0)
        if reset <= now:
            reset += timedelta(days=1)
        secs = (reset - now).total_seconds()
    return max(60.0, min(_MAX_DAILY_COOLDOWN_SEC, secs))


def resolve_safe_rpm(model_name: str = "") -> int:
    """Resolve safe per-minute ceiling (8 RPM Flash / 12 RPM Flash-Lite unless overridden)."""
    env_raw = str(os.getenv("GEMINI_SAFE_RPM") or "").strip()
    if env_raw:
        try:
            return max(3, min(60, int(env_raw)))
        except ValueError:
            pass
    return 12 if "lite" in str(model_name or "").lower() else 8


@dataclass
class _KeyBucket:
    call_timestamps: Deque[float] = field(default_factory=deque)
    last_call_ts: float = 0.0
    in_flight_prompts: Dict[Tuple[str, str], float] = field(default_factory=dict)
    recent_results: Dict[Tuple[str, str], Tuple[float, Any]] = field(default_factory=dict)
    calls_today: int = 0
    day_str: str = ""
    cooldown_until: float = 0.0
    consecutive_failures: int = 0
    last_error_code: Optional[str] = None
    last_error_vi: Optional[str] = None
    model_cooldowns: Dict[str, float] = field(default_factory=dict)
    model_failures: Dict[str, int] = field(default_factory=dict)
    cached_models: List[str] = field(default_factory=list)
    models_cached_at: float = 0.0
    last_access: float = 0.0


class GeminiRateGuard:
    """Bounded, thread-safe coordinator enforcing rate limits and cooldowns per API key."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._buckets: Dict[str, _KeyBucket] = {}

    def reset_all(self) -> None:
        """Clear all tracked buckets, caches, and cooldowns (mainly for tests)."""
        with self._lock:
            self._buckets.clear()

    def _get_bucket(self, fp: str, now_mono: Optional[float] = None) -> _KeyBucket:
        now = time.monotonic() if now_mono is None else now_mono
        bucket = self._buckets.get(fp)
        if bucket is None:
            if len(self._buckets) >= _MAX_KEY_BUCKETS:
                oldest_fp = min(self._buckets, key=lambda k: self._buckets[k].last_access)
                self._buckets.pop(oldest_fp, None)
            bucket = _KeyBucket(day_str=datetime.now().strftime("%Y-%m-%d"), last_access=now)
            self._buckets[fp] = bucket
        else:
            bucket.last_access = now
            today = datetime.now().strftime("%Y-%m-%d")
            if bucket.day_str != today:
                bucket.day_str = today
                bucket.calls_today = 0
        return bucket

    @staticmethod
    def _effective_min_gap() -> float:
        if os.getenv("PYTEST_CURRENT_TEST") and os.getenv("TEST_RATE_GUARD_MIN_GAP") != "1":
            return 0.0
        raw = str(os.getenv("GEMINI_MIN_GAP_SEC") or "").strip()
        if raw:
            try:
                return max(0.0, min(10.0, float(raw)))
            except ValueError:
                pass
        return 1.0

    @staticmethod
    def _prune_old(bucket: _KeyBucket, now: float) -> None:
        cutoff = now - 60.0
        while bucket.call_timestamps and bucket.call_timestamps[0] < cutoff:
            bucket.call_timestamps.popleft()
        stale_in_flight = [k for k, ts in bucket.in_flight_prompts.items() if (now - ts) > _DEDUPE_WINDOW_SEC]
        for k in stale_in_flight:
            bucket.in_flight_prompts.pop(k, None)
        stale_results = [k for k, (ts, _) in bucket.recent_results.items() if (now - ts) > _DEDUPE_WINDOW_SEC]
        for k in stale_results:
            bucket.recent_results.pop(k, None)
        expired_models = [m for m, until in bucket.model_cooldowns.items() if now >= until]
        for m in expired_models:
            bucket.model_cooldowns.pop(m, None)

    @staticmethod
    def _prompt_key(workspace_id: str, prompt_text: str) -> Tuple[str, str]:
        ws = str(workspace_id or "default").strip() or "default"
        norm = re.sub(r"\s+", " ", str(prompt_text or "").strip().lower())
        return (ws, norm[:240])

    def get_deduped_plan(self, fp: str, workspace_id: str, prompt_text: str) -> Optional[Any]:
        """Return cached identical turn result within 5 seconds so double-clicks cost 0 calls."""
        if not prompt_text:
            return None
        with self._lock:
            bucket = self._buckets.get(fp)
            if bucket is None:
                return None
            now = time.monotonic()
            self._prune_old(bucket, now)
            pkey = self._prompt_key(workspace_id, prompt_text)
            entry = bucket.recent_results.get(pkey)
            if entry is not None and (now - entry[0]) <= _DEDUPE_WINDOW_SEC:
                return entry[1]
            return None

    def check_can_call(
        self,
        fp: str,
        *,
        active_model: str = "",
        workspace_id: str = "default",
        prompt_text: str = "",
        check_dedupe: bool = True,
    ) -> Tuple[bool, Optional[str], Optional[str]]:
        """Verify cooldown, sliding-window RPM ceiling, inter-call pacing, and duplicate submission."""
        with self._lock:
            now = time.monotonic()
            bucket = self._get_bucket(fp, now)
            self._prune_old(bucket, now)

            if now < bucket.cooldown_until:
                rem = max(1, int(round(bucket.cooldown_until - now)))
                return (
                    False,
                    "COOLDOWN_ACTIVE",
                    f"⏳ Gemini API đang tạm nghỉ {rem}s để tránh vượt hạn mức miễn phí (429). Đang tạm xử lý Offline an toàn.",
                )

            safe_rpm = resolve_safe_rpm(active_model)
            if len(bucket.call_timestamps) >= safe_rpm:
                return (
                    False,
                    "LOCAL_RPM_GUARD",
                    f"⏳ Đã chạm ngưỡng bảo vệ {safe_rpm} lượt/phút của Gemini Free Tier. Đang tạm xử lý Offline để bảo vệ API key.",
                )

            min_gap = self._effective_min_gap()
            if min_gap > 0.0 and bucket.last_call_ts > 0.0 and (now - bucket.last_call_ts) < min_gap:
                return (
                    False,
                    "LOCAL_RPM_GUARD",
                    "⏳ Bạn thao tác quá nhanh (< 1 giây). Tạm xử lý Offline lượt này để tránh 429.",
                )

            if check_dedupe and prompt_text:
                pkey = self._prompt_key(workspace_id, prompt_text)
                in_flight_ts = bucket.in_flight_prompts.get(pkey)
                if in_flight_ts is not None and (now - in_flight_ts) <= _DEDUPE_WINDOW_SEC:
                    return (
                        False,
                        "LOCAL_RPM_GUARD",
                        "⏳ Yêu cầu giống hệt vừa được gửi trong 5 giây qua. Đang xử lý an toàn.",
                    )

            return (True, None, None)

    def record_attempt(self, fp: str, workspace_id: str = "default", prompt_text: str = "") -> None:
        """Record an outgoing Gemini API call right before network execution."""
        with self._lock:
            now = time.monotonic()
            bucket = self._get_bucket(fp, now)
            self._prune_old(bucket, now)
            bucket.call_timestamps.append(now)
            bucket.last_call_ts = now
            bucket.calls_today += 1
            if prompt_text:
                pkey = self._prompt_key(workspace_id, prompt_text)
                bucket.in_flight_prompts[pkey] = now

    def clear_in_flight(self, fp: str, workspace_id: str = "default", prompt_text: str = "") -> None:
        """Remove an in-flight dedupe lock after any failed/non-429 attempt (Fix A12)."""
        if not prompt_text:
            return
        with self._lock:
            bucket = self._buckets.get(fp)
            if bucket is not None:
                bucket.in_flight_prompts.pop(self._prompt_key(workspace_id, prompt_text), None)

    def record_success(
        self,
        fp: str,
        model_name: str,
        workspace_id: str = "default",
        prompt_text: str = "",
        result: Any = None,
    ) -> None:
        """Clear cooldown state after a valid response and cache prompt result briefly."""
        with self._lock:
            now = time.monotonic()
            bucket = self._get_bucket(fp, now)
            bucket.consecutive_failures = 0
            bucket.cooldown_until = 0.0
            bucket.last_error_code = None
            bucket.last_error_vi = None
            if model_name:
                bucket.model_cooldowns.pop(model_name, None)
                bucket.model_failures.pop(model_name, None)
            if prompt_text:
                pkey = self._prompt_key(workspace_id, prompt_text)
                bucket.in_flight_prompts.pop(pkey, None)
                if result is not None:
                    if len(bucket.recent_results) >= _MAX_RECENT_PROMPTS:
                        oldest_p = min(bucket.recent_results, key=lambda k: bucket.recent_results[k][0])
                        bucket.recent_results.pop(oldest_p, None)
                    bucket.recent_results[pkey] = (now, result)

    def record_rate_or_server_failure(
        self,
        fp: str,
        model_name: str,
        error_code: str,
        error_vi: str,
        raw_exc: Any = None,
        *,
        workspace_id: str = "default",
        prompt_text: str = "",
        unavailable: Optional[set[str]] = None,
    ) -> float:
        """Trip key cooldown circuit-breaker and record per-model cooldown on 429/503/504."""
        with self._lock:
            now = time.monotonic()
            bucket = self._get_bucket(fp, now)
            if prompt_text:
                bucket.in_flight_prompts.pop(self._prompt_key(workspace_id, prompt_text), None)

            bucket.consecutive_failures += 1
            suggested = extract_retry_delay_sec(raw_exc)
            if suggested is not None:
                delay = suggested
            elif error_code == "MODEL_BUSY":
                schedule = (10.0, 20.0, 45.0, 90.0)
                delay = schedule[min(bucket.consecutive_failures - 1, len(schedule) - 1)]
            else:
                schedule = (15.0, 30.0, 60.0, 120.0)
                delay = schedule[min(bucket.consecutive_failures - 1, len(schedule) - 1)]

            unavail = unavailable or set()
            bucket.last_error_code = error_code
            bucket.last_error_vi = error_vi
            daily = error_code == "QUOTA_EXCEEDED" and is_daily_quota_error(raw_exc)
            if daily:
                delay = seconds_until_daily_quota_reset()
            if model_name:
                # Per-model cooldown proportional to the failure (fix "always stuck on flash-lite"):
                #  - daily quota (RPD) -> until the quota resets (no point retrying earlier),
                #  - per-minute 429 -> server `retryDelay` (>= 15s),
                #  - 503/504/ReadTimeout -> 30s, 60s, 120s, 300s on consecutive failures of THIS model.
                # The old rule (>= 300s for any single hiccup + >= 180s on every non-lite sibling)
                # parked the app on -lite for 5 minutes after one slow reply.
                n_fail = bucket.model_failures.get(model_name, 0) + 1
                bucket.model_failures[model_name] = n_fail
                if daily:
                    model_cd = delay
                elif error_code == "MODEL_BUSY":
                    model_cd = max(delay, _MODEL_BUSY_COOLDOWN_SEC[min(n_fail - 1, len(_MODEL_BUSY_COOLDOWN_SEC) - 1)])
                else:
                    model_cd = max(_MIN_MODEL_COOLDOWN_SEC, delay)
                bucket.model_cooldowns[model_name] = max(
                    bucket.model_cooldowns.get(model_name, 0.0),
                    now + model_cd,
                )
                # Transient overload: briefly cool non-lite siblings so the very next turn uses a healthy
                # -lite model, but only for the short key-level delay (quota is tracked per model).
                if not daily and "lite" not in model_name.lower() and any(
                    "lite" in m.lower() and m not in unavail for m in bucket.cached_models
                ):
                    for sib in bucket.cached_models:
                        if "lite" not in sib.lower() and sib != model_name:
                            bucket.model_cooldowns[sib] = max(
                                bucket.model_cooldowns.get(sib, 0.0),
                                now + delay,
                            )

            uncooled_alts = [
                m
                for m in bucket.cached_models
                if m != model_name and m not in unavail and now >= bucket.model_cooldowns.get(m, 0.0)
            ]
            if not uncooled_alts:
                bucket.cooldown_until = max(bucket.cooldown_until, now + delay)
            else:
                bucket.cooldown_until = 0.0
            return delay

    def get_next_uncooled_model(
        self,
        fp: str,
        exclude_model: str = "",
        *,
        unavailable: Optional[set[str]] = None,
        ttl_sec: float = _DEFAULT_DISCOVERY_TTL_SEC,
    ) -> Optional[str]:
        """Return the highest-ranked fresh cached model currently available and not in cooldown."""
        with self._lock:
            bucket = self._buckets.get(fp)
            if bucket is None or not bucket.cached_models:
                return None
            now = time.monotonic()
            if (now - bucket.models_cached_at) > ttl_sec:
                return None
            unavail = unavailable or set()
            for m in bucket.cached_models:
                if m != exclude_model and m not in unavail and now >= bucket.model_cooldowns.get(m, 0.0):
                    return m
            return None

    def promote_model(self, fp: str, model_name: str) -> None:
        """Promote a live-verified model to index 0 of `cached_models` so it stays preferred."""
        clean = str(model_name or "").strip()
        if not clean:
            return
        with self._lock:
            now = time.monotonic()
            bucket = self._get_bucket(fp, now)
            rest = [m for m in bucket.cached_models if m != clean]
            bucket.cached_models = [clean] + rest
            if bucket.models_cached_at <= 0.0:
                bucket.models_cached_at = now

    def get_cached_models(self, fp: str, *, ttl_sec: float = _DEFAULT_DISCOVERY_TTL_SEC) -> List[str]:
        """Return cached `models.list()` ranking if fresh (< TTL), else empty list."""
        with self._lock:
            bucket = self._buckets.get(fp)
            if bucket is None or not bucket.cached_models:
                return []
            if (time.monotonic() - bucket.models_cached_at) > ttl_sec:
                return []
            return list(bucket.cached_models)

    def set_cached_models(self, fp: str, models: List[str]) -> None:
        """Persist discovered and ranked model names for `fp`."""
        with self._lock:
            now = time.monotonic()
            bucket = self._get_bucket(fp, now)
            bucket.cached_models = [str(m).strip() for m in models if str(m).strip()]
            bucket.models_cached_at = now

    def is_model_cooled_down(self, fp: str, model_name: str) -> bool:
        with self._lock:
            bucket = self._buckets.get(fp)
            if bucket is None:
                return False
            until = bucket.model_cooldowns.get(model_name, 0.0)
            return time.monotonic() < until

    def invalidate_key_cache(self, fp: Optional[str] = None) -> None:
        """Clear cached models and cooldowns when switching or clearing API keys."""
        with self._lock:
            if fp is None:
                self._buckets.clear()
            else:
                self._buckets.pop(fp, None)

    def get_status_snapshot(self, fp: str, active_model: str = "") -> Dict[str, Any]:
        """Return non-sensitive rate & cooldown telemetry for UI status diagnostics."""
        with self._lock:
            now = time.monotonic()
            bucket = self._buckets.get(fp)
            safe_rpm = resolve_safe_rpm(active_model)
            if bucket is None:
                return {
                    "safe_rpm": safe_rpm,
                    "rpm_used": 0,
                    "calls_today": 0,
                    "cooldown_remaining_sec": 0,
                }
            self._prune_old(bucket, now)
            cooldown_rem = max(0, int(round(bucket.cooldown_until - now))) if now < bucket.cooldown_until else 0
            return {
                "safe_rpm": safe_rpm,
                "rpm_used": len(bucket.call_timestamps),
                "calls_today": bucket.calls_today,
                "cooldown_remaining_sec": cooldown_rem,
            }


_GLOBAL_RATE_GUARD = GeminiRateGuard()


def get_rate_guard() -> GeminiRateGuard:
    """Return the process-wide `GeminiRateGuard` singleton."""
    return _GLOBAL_RATE_GUARD

