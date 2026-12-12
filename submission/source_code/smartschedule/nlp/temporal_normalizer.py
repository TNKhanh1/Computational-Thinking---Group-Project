"""
Canonical Relative-Horizon, Daily-Quota & Duration-Signal Normalizer (`smartschedule.nlp.temporal_normalizer`).

Single source of truth shared across offline regex (`parser_controller.py`), clause condenser
(`clause_condenser.py`), deterministic executor (`brain_executor.py`), and schedule edit handler
(`schedule_edit_handler.py`) so `"trong 3 ngày"` ALWAYS means `[today .. today + 2]` inclusive
(unless today has <30m free before sleep) and never silently drifts into 5 days / Saturday.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Optional, Tuple

from smartschedule.core.grid_manager import TimeGridManager
from smartschedule.core.models import CommitmentsProfile
from smartschedule.core.solvers.base_solver import BaseScheduler
from smartschedule.core.task_tracer import strip_accents
from smartschedule.core.utils import DAYS_OF_WEEK, SLOTS_PER_DAY

_VN_EN_NUMBER_WORDS: Dict[str, int] = {
    "mot": 1,
    "one": 1,
    "hai": 2,
    "two": 2,
    "couple": 2,
    "ba": 3,
    "three": 3,
    "vai": 3,
    "bon": 4,
    "tu": 4,
    "four": 4,
    "nam": 5,
    "five": 5,
    "sau": 6,
    "six": 6,
    "bay": 7,
    "seven": 7,
    "tam": 8,
    "eight": 8,
    "chin": 9,
    "nine": 9,
    "muoi": 10,
    "ten": 10,
}

_NUM_WORD_EXPR = (
    r"(?:\d{1,2}|mot|hai|ba|bon|tu|nam|sau|bay|tam|chin|muoi|"
    r"one|two|three|four|five|six|seven|eight|nine|ten|couple|vai)"
)

_INCLUSIVE_HORIZON_RES: Tuple[re.Pattern[str], ...] = (
    re.compile(
        rf"\b(?:chia(?:\s+(?:deu|nho|ra))?(?:\s+(?:trong|lam|thanh))?|"
        rf"goi\s*gon(?:\s+trong(?:\s+vong)?)?|"
        rf"(?:chi\s+)?(?:lam|hoc|xep|hoan\s*thanh)?\s*trong(?:\s+(?:vong|khoang))?)\s+"
        rf"(?P<n>{_NUM_WORD_EXPR})\s+ngay(?:\s+(?:toi|dau|ke\s*tiep|lien\s*tiep|lien|thoi|nay))?\b"
        rf"(?!\s*(?:/|moi|1|mot)\s*tuan)",
        re.IGNORECASE,
    ),
    re.compile(
        rf"(?<!\bsau\s)\b(?P<n>{_NUM_WORD_EXPR})\s+ngay\s+(?:toi|dau|ke\s*tiep|lien\s*tiep|gan\s*nhat)\b"
        rf"(?!\s*(?:/|moi|1|mot)\s*tuan)",
        re.IGNORECASE,
    ),
    re.compile(
        rf"\b(?:for|over|within|across|during|in)\s+(?:the\s+)?(?:next\s+)?(?P<n>{_NUM_WORD_EXPR})\s+days?\b"
        rf"(?!\s*(?:/|per|a|each)\s*week)",
        re.IGNORECASE,
    ),
)

_FUTURE_POINT_RE = re.compile(
    rf"\b(?:sau\s+(?P<n1>{_NUM_WORD_EXPR})\s+ngay(?:\s+nua)?|"
    rf"(?P<n2>{_NUM_WORD_EXPR})\s+ngay\s+(?:nua|sau)|"
    rf"(?:han(?:\s+(?:chot|nop|cuoi|la))?|deadline(?:\s+la)?|nop(?:\s+bai)?(?:\s+sau)?|due\s+in)\s+(?P<n3>{_NUM_WORD_EXPR})\s+(?:ngay|days?)|"
    rf"(?P<n4>{_NUM_WORD_EXPR})\s+days?\s+(?:from\s+now|later))\b",
    re.IGNORECASE,
)

_DUR_UNIT_EXPR = r"(?:tieng|gio|h|hours?|hrs?|phut|p|m|mins?|minutes?)"
_DUR_GROUP_EXPR = (
    rf"(?:(?P<half_h>\d+)\s*(?:tieng|gio|h)\s*ruoi|"
    rf"(?P<comp_h>\d+)\s*(?:tieng|gio|h)\s*(?P<comp_m>\d{{1,2}})\s*(?:phut|p|m|mins?)?|"
    rf"(?P<num>\d+(?:[.,]\d+)?)\s*(?P<unit>{_DUR_UNIT_EXPR})|"
    rf"(?P<half_word>nua\s*(?:tieng|gio)|half\s+an?\s+hour))"
)

_PER_DAY_PREFIX_RE = re.compile(
    rf"\b(?:moi|tung|each|every)\s+(?:ngay|day)\b[^.;,\n]{{0,24}}?\b{_DUR_GROUP_EXPR}\b",
    re.IGNORECASE,
)
_PER_DAY_SUFFIX_RE = re.compile(
    rf"\b{_DUR_GROUP_EXPR}\s*(?:/|moi|tung|1|mot|per|a|each)\s*(?:ngay|day)\b",
    re.IGNORECASE,
)

_SESSION_COUNT_RES: Tuple[re.Pattern[str], ...] = (
    re.compile(
        rf"\b(?:chia|tach)(?:\s+(?:deu|nho|ra))?(?:\s+(?:lam|thanh))?\s*(?P<k>{_NUM_WORD_EXPR})\s*(?:buoi|phan|phien|ca|lan|ngay)\b",
        re.IGNORECASE,
    ),
    re.compile(
        rf"\bsplit(?:\s+into)?\s+(?P<k>{_NUM_WORD_EXPR})\s+(?:sessions?|parts?|chunks?|days?)\b",
        re.IGNORECASE,
    ),
)

_EXPLICIT_RANGE_RE = re.compile(
    r"(?:\b(?:tu|from|luc|vao)\s+)?"
    r"(\d{1,2})\s*(?::|h|gio)\s*(\d{1,2}|ruoi)?\s*(?:am|pm)?\s*(?:sang|trua|chieu|toi|dem)?\s*"
    r"(?:-|–|—|\bden\b|\btoi\b|\bto\b)\s*"
    r"(\d{1,2})\s*(?::|h|gio)\s*(\d{1,2}|ruoi)?\s*(?:am|pm)?\s*(?:sang|trua|chieu|toi|dem)?\b",
    re.IGNORECASE,
)

_STRIP_SPAN_QUOTA_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(
        r"(?:,\s*)?\b(?:chia(?:\s+(?:đều|deu|nhỏ|nho|ra))?(?:\s+(?:trong|làm|lam|thành|thanh))?|"
        r"gói\s*gọn(?:\s+trong(?:\s+vòng|\s+vong)?)?|"
        r"(?:chỉ\s+|chi\s+)?(?:làm|lam|học|hoc|xếp|xep|hoàn\s*thành|hoan\s*thanh)?\s*trong(?:\s+(?:vòng|vong|khoảng|khoang))?)\s+"
        r"(?:\d{1,2}|một|mot|hai|ba|bốn|bon|tư|tu|năm|nam|sáu|sau|bảy|bay|tám|tam|chín|chin|mười|muoi|"
        r"one|two|three|four|five|six|seven|eight|nine|ten|couple|vài|vai)\s+"
        r"ngày(?:\s+(?:tới|toi|đầu|dau|kế\s*tiếp|ke\s*tiep|liên\s*tiếp|lien\s*tiep|liền|lien|thôi|thoi|này|nay|nữa|nua))?\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:,\s*)?\b(?:\d{1,2}|một|mot|hai|ba|bốn|bon|tư|tu|năm|nam|sáu|sau|bảy|bay|tám|tam|chín|chin|mười|muoi|"
        r"one|two|three|four|five|six|seven|eight|nine|ten|couple|vài|vai)\s+"
        r"(?:ngày|ngay)\s+(?:tới|toi|đầu|dau|nữa|nua|sau|kế\s*tiếp|ke\s*tiep|liên\s*tiếp|lien\s*tiep)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:,\s*)?\b(?:sau\s+)?(?:\d{1,2}|một|mot|hai|ba|bốn|bon|tư|tu|năm|nam|sáu|sau|bảy|bay|tám|tam|chín|chin|mười|muoi)\s+ngày\s+nữa\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:,\s*)?\b(?:for|over|within|across|during|in)\s+(?:the\s+)?(?:next\s+)?"
        r"(?:\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|couple)\s+days?\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:,\s*)?\b(?:mỗi|moi|từng|tung|each|every)\s+(?:ngày|day)\s*"
        r"(?:nửa\s*(?:tiếng|giờ)|nua\s*(?:tieng|gio)|half\s+an?\s+hour|"
        r"\d+\s*(?:tiếng|tieng|giờ|gio|h)\s*(?:rưỡi|ruoi|\d{1,2}\s*(?:phút|phut|p|m|mins?)?)?|"
        r"\d+(?:[.,]\d+)?\s*(?:tiếng|tieng|giờ|gio|h|hours?|hrs?|phút|phut|p|m|mins?|minutes?))\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:,\s*)?\b(?:\d+\s*(?:tiếng|tieng|giờ|gio|h)\s*(?:rưỡi|ruoi|\d{1,2}\s*(?:phút|phut|p|m|mins?)?)?|"
        r"\d+(?:[.,]\d+)?\s*(?:tiếng|tieng|giờ|gio|h|hours?|hrs?|phút|phut|p|m|mins?|minutes?)|"
        r"nửa\s*(?:tiếng|giờ)|nua\s*(?:tieng|gio))\s*(?:/|mỗi|moi|từng|tung|1|một|mot|per|a|each)\s*(?:ngày|day)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:,\s*)?\b(?:chia|tách|tach)(?:\s+(?:đều|deu|nhỏ|nho|ra))?(?:\s+(?:làm|lam|thành|thanh))?\s*"
        r"(?:\d{1,2}|hai|ba|bốn|bon|tư|tu|năm|nam|sáu|sau|bảy|bay)\s*(?:buổi|buoi|phần|phan|phiên|phien|ca|lần|lan)\b",
        re.IGNORECASE,
    ),
)


def parse_vn_en_int(token: Optional[str]) -> Optional[int]:
    """Parse an integer `1..14` from digits or Vietnamese/English number words."""
    if not token:
        return None
    norm = strip_accents(str(token)).lower().strip()
    if norm.isdigit():
        val = int(norm)
        return val if 1 <= val <= 14 else None
    return _VN_EN_NUMBER_WORDS.get(norm)


def _day_label_from_offset(now_idx: int, offset: int) -> Tuple[str, bool]:
    """Convert `now_idx + offset` into SmartSchedule day label (`Monday..Sunday` or `Next ...`)."""
    target_idx = max(0, min(13, now_idx + max(0, offset)))
    wd = DAYS_OF_WEEK[target_idx % 7]
    if target_idx >= 7:
        return f"Next {wd}", True
    return wd, False


def _has_today_free_capacity(profile: CommitmentsProfile, now_day: str, min_slots: int = 2) -> bool:
    """Return True if `now_day` still has at least `min_slots` (30m) free before sleep/midnight."""
    if not getattr(profile, "now", None):
        return True
    now_idx = DAYS_OF_WEEK.index(now_day) if now_day in DAYS_OF_WEEK else 0
    try:
        now_slot = BaseScheduler.resolve_now_slot(profile)
        horizon_slots = max(672, (now_idx + 2) * SLOTS_PER_DAY)
        gm = TimeGridManager(total_slots=horizon_slots)
        gm.initialize_from_profile(profile)
        day_start = now_idx * SLOTS_PER_DAY
        day_end = (now_idx + 1) * SLOTS_PER_DAY
        if now_slot >= day_end:
            return False
        free_cnt = gm.count_free_slots_in_range(start_from=max(now_slot, day_start), up_to=day_end)
        return free_cnt >= min_slots
    except Exception:
        return True


def extract_relative_day_span(
    raw_text: str,
    now_day: str,
    profile: Optional[CommitmentsProfile] = None,
) -> Optional[Dict[str, Any]]:
    """
    Resolve relative day spans deterministically from `now_day`:
      - Inclusive horizon ("trong 3 ngày", "3 ngày tới", "for 3 days"):
        span N covers `[today .. today + N - 1]` -> e.g. Tuesday + "trong 3 ngày" => Thursday 23:59.
      - Point future deadline ("sau 3 ngày nữa", "3 ngày nữa"):
        deadline at `today + N`.
    """
    norm = strip_accents(str(raw_text or "")).lower()
    if not norm:
        return None
    now_idx = DAYS_OF_WEEK.index(now_day) if now_day in DAYS_OF_WEEK else 0

    for rx in _INCLUSIVE_HORIZON_RES:
        m = rx.search(norm)
        if not m:
            continue
        span_val = parse_vn_en_int(m.group("n"))
        if span_val is None:
            continue
        span_days = max(1, min(14, span_val))
        start_offset = 0
        # Respect explicit "từ ngày mai" / "from tomorrow" start shift if paired with span
        if re.search(r"\b(?:tu\s+(?:ngay\s+)?mai|from\s+tomorrow|starting\s+tomorrow)\b", norm):
            start_offset = 1
        elif re.search(r"\b(?:tu\s+(?:ngay\s+)?(?:kia|mot))\b", norm):
            start_offset = 2

        shifted_late_night = False
        explicit_today = bool(re.search(r"\b(?:hom\s*nay|toi\s*nay|chieu\s*nay|today|tonight)\b", norm))
        if (
            profile is not None
            and start_offset == 0
            and not explicit_today
            and span_days <= 13
            and not _has_today_free_capacity(profile, now_day, min_slots=2)
        ):
            start_offset = 1
            shifted_late_night = True

        end_offset = min(13 - now_idx, start_offset + span_days - 1)
        start_day, start_is_next = _day_label_from_offset(now_idx, start_offset)
        end_day, end_is_next = _day_label_from_offset(now_idx, end_offset)
        return {
            "kind": "RELATIVE_SPAN",
            "span_days": span_days,
            "start_after_day": start_day,
            "deadline_day": end_day,
            "deadline_time": "23:59",
            "max_days_span": span_days,
            "needs_14d": bool(start_is_next or end_is_next),
            "shifted_late_night": shifted_late_night,
        }

    m_fut = _FUTURE_POINT_RE.search(norm)
    if m_fut:
        tok = m_fut.group("n1") or m_fut.group("n2") or m_fut.group("n3") or m_fut.group("n4")
        n_val = parse_vn_en_int(tok)
        if n_val is not None:
            end_offset = max(1, min(13 - now_idx, n_val))
            end_day, end_is_next = _day_label_from_offset(now_idx, end_offset)
            return {
                "kind": "FUTURE_POINT",
                "span_days": None,
                "start_after_day": None,
                "deadline_day": end_day,
                "deadline_time": "23:59",
                "max_days_span": None,
                "needs_14d": end_is_next,
                "shifted_late_night": False,
            }

    return None


def _dur_match_to_minutes(m: re.Match[str]) -> Optional[int]:
    if m.groupdict().get("half_word"):
        return 30
    if m.groupdict().get("half_h"):
        mins = int(m.group("half_h")) * 60 + 30
        return mins if mins >= 15 else None
    if m.groupdict().get("comp_h"):
        mins = int(m.group("comp_h")) * 60 + int(m.groupdict().get("comp_m") or 0)
        return mins if mins >= 15 else None
    num_s = m.groupdict().get("num")
    unit_s = (m.groupdict().get("unit") or "").lower()
    if num_s and unit_s:
        val = float(num_s.replace(",", "."))
        mins = int(round(val * 60.0)) if unit_s.startswith(("t", "g", "h")) else int(round(val))
        return mins if mins >= 10 else None
    return None


def extract_daily_quota_and_sessions(
    raw_text: str,
    span_days: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Detect per-day study quota ("mỗi ngày 1 tiếng", "45p/ngày") and explicit session counts
    ("chia thành 3 buổi"). When both `per_day_duration_min` and `span_days` exist, computes
    `total_duration_min = per_day_duration_min * span_days` and `target_chunk_count = span_days`.
    """
    norm = strip_accents(str(raw_text or "")).lower()
    norm_no_clock = _strip_clock_expressions(norm)
    per_day_min: Optional[int] = None
    m_pre = _PER_DAY_PREFIX_RE.search(norm_no_clock)
    if m_pre:
        per_day_min = _dur_match_to_minutes(m_pre)
    if per_day_min is None:
        m_suf = _PER_DAY_SUFFIX_RE.search(norm_no_clock)
        if m_suf:
            per_day_min = _dur_match_to_minutes(m_suf)

    session_count: Optional[int] = None
    for rx in _SESSION_COUNT_RES:
        m_k = rx.search(norm)
        if m_k:
            k_val = parse_vn_en_int(m_k.group("k"))
            if k_val and 2 <= k_val <= 14:
                session_count = k_val
                break

    eff_chunks: Optional[int] = session_count
    total_min: Optional[int] = None
    if per_day_min is not None:
        days_mult = max(1, int(span_days)) if span_days else 1
        total_min = min(1440, per_day_min * days_mult)
        if span_days and span_days >= 2 and eff_chunks is None:
            eff_chunks = int(span_days)

    return {
        "per_day_duration_min": per_day_min,
        "total_duration_min": total_min,
        "target_chunk_count": eff_chunks,
        "has_per_day_quota": per_day_min is not None,
    }


def _strip_clock_expressions(norm: str) -> str:
    cleaned = re.sub(
        r"\b(?:tu\s+)?\d{1,2}\s*(?:h|gio|:)\s*\d{0,2}\s*(?:-|–|—|den|toi|to)\s*\d{1,2}\s*(?:h|gio|:)\s*\d{0,2}\b",
        " ",
        norm,
    )
    cleaned = re.sub(
        r"\b(?:truoc|before|by|at|luc|han|deadline|vao)\s+\d{1,2}\s*(?:h|gio|:)\s*(?:\d{1,2}|ruoi)?\s*(?:sang|trua|chieu|toi|dem)?\b",
        " ",
        cleaned,
    )
    cleaned = re.sub(r"\b\d{1,2}:\d{2}\s*(?:am|pm)?\b", " ", cleaned)
    cleaned = re.sub(r"\b\d{1,2}\s*(?:am|pm)\b", " ", cleaned)
    cleaned = re.sub(r"\b(?:1[3-9]|2[0-3])\s*(?:h|gio)\s*(?:\d{1,2}|ruoi)?\b", " ", cleaned)
    cleaned = re.sub(
        r"\b(sang|trua|chieu|toi|dem)\s+(?:nay|mai|mot|kia|t[2-7]|cn|thu\s*(?:[2-7]|hai|ba|tu|nam|sau|bay)|chu\s*nhat)?\s*\d{1,2}\s*(?:h|gio)\s*(?:\d{1,2}|ruoi)?\b",
        " ",
        cleaned,
    )
    cleaned = re.sub(r"\b\d{1,2}\s*(?:h|gio)\s*(?:\d{1,2}|ruoi)?\s*(?:sang|trua|chieu|toi|dem)\b", " ", cleaned)
    return cleaned


def has_explicit_duration_signal(raw_text: str) -> bool:
    """
    True iff `raw_text` specifies a task duration, explicit clock start-end range,
    per-item duration, or per-day quota — preventing silent `duration_min=60` fabrication.
    """
    norm = strip_accents(str(raw_text or "")).lower()
    if not norm:
        return False

    m_rng = _EXPLICIT_RANGE_RE.search(norm)
    if m_rng and re.search(r"[:hg]|am|pm", m_rng.group(0)):
        return True

    if extract_daily_quota_and_sessions(norm).get("has_per_day_quota"):
        return True

    cleaned = _strip_clock_expressions(norm)
    if re.search(r"\b(?:nua\s*(?:tieng|gio)|half\s+an?\s+hour)\b", cleaned):
        return True
    if re.search(r"\b\d+\s*(?:tieng|gio|h)\s*ruoi\b", cleaned):
        return True
    if re.search(r"\b\d+\s*(?:h|gio|tieng)\s*\d{1,2}\s*(?:m|min|phut|p)?\b", cleaned):
        return True
    if re.search(r"\b\d+(?:[.,]\d+)?\s*(?:tieng|hours?|hrs?|gio|h|phut|mins?|minutes?|m|p)\b", cleaned):
        return True
    return False


def strip_temporal_span_and_quota_clauses(raw_text: str) -> str:
    """Remove relative day-span and daily-quota phrases cleanly while preserving original Vietnamese accents."""
    out = str(raw_text or "")
    for rx in _STRIP_SPAN_QUOTA_PATTERNS:
        out = rx.sub(" ", out)
    out = re.sub(r"\s{2,}", " ", out).strip(" ,;:-.")
    return out
