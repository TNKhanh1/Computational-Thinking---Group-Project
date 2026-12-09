"""
Deterministic Clause & Cross-Day Window Condenser (Layer 4 NLP — Layer A & C).

Handles:
  - Cross-day start-to-deadline bounds ("từ 19h tối thứ 3, đến 21h tối thứ 5")
  - Same-day start-end ranges ("18:00 - 19:00", "từ 14h đến 16h30")
  - Recurring weekday lists ("thứ 2, 4, 6", "hằng ngày")
  - Flexible duration & continuity extraction ("cần hoàn thành trong tổng thời gian 2 tiếng liên tục" -> 120m)
  - Clause-level Vietnamese subject title condensation ("Làm bài tập môn Computational Thinking..." -> "Làm bài tập Computational Thinking")
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from smartschedule.core.models import CommitmentsProfile
from smartschedule.core.utils import parse_iso_datetime
from smartschedule.nlp.parser_controller import OfflineNLParser, WEEKDAYS, _strip_accents
from smartschedule.nlp.temporal_normalizer import (
    extract_daily_quota_and_sessions,
    extract_relative_day_span,
    strip_temporal_span_and_quota_clauses,
)

_OFFLINE_NL = OfflineNLParser()

_WEEKDAY_VI_MAP: Dict[str, str] = {
    "Monday": "Thứ Hai",
    "Tuesday": "Thứ Ba",
    "Wednesday": "Thứ Tư",
    "Thursday": "Thứ Năm",
    "Friday": "Thứ Sáu",
    "Saturday": "Thứ Bảy",
    "Sunday": "Chủ Nhật",
    "Next Monday": "Thứ Hai tuần sau",
    "Next Tuesday": "Thứ Ba tuần sau",
    "Next Wednesday": "Thứ Tư tuần sau",
    "Next Thursday": "Thứ Năm tuần sau",
    "Next Friday": "Thứ Sáu tuần sau",
    "Next Saturday": "Thứ Bảy tuần sau",
    "Next Sunday": "Chủ Nhật tuần sau",
}

_DAY_CHIP_PATTERNS: Tuple[Tuple[str, str], ...] = (
    (
        r"\b(?:thu\s*(?:2|hai)|t2|monday)\b|"
        r"(?<!\bde\s)(?<!\bhoc\s)(?<!\blam\s)(?<!\bon\s)(?<!\bthi\s)(?<!\bbai\s)(?<!\btap\s)(?<!\bcua\s)(?<!\bcac\s)"
        r"\bmon\b(?!\s+(?:hoc|phan|nay|do|kia|lap|toan|ly|hoa|van|anh|tin|triet|giai|xac|csdl|he|ktmt|ctdl|co|nhap)\b)",
        "Monday",
    ),
    (r"\b(?:thu\s*(?:3|ba)|t3|tuesday|tue)\b", "Tuesday"),
    (r"\b(?:thu\s*(?:4|tu)|t4|wednesday|wed)\b", "Wednesday"),
    (r"\b(?:thu\s*(?:5|nam)|t5|thursday)\b|\bthu\b(?!\s*(?:[2-7]|hai|ba|tu|nam|sau|bay)\b)", "Thursday"),
    (r"\b(?:thu\s*(?:6|sau)|t6|friday|fri)\b", "Friday"),
    (r"\b(?:thu\s*(?:7|bay)|t7|saturday|sat)\b", "Saturday"),
    (r"\b(?:chu\s*nhat|cn|sunday|sun)\b", "Sunday"),
)

_GENERIC_TITLES = frozenset(
    {
        "",
        "lich",
        "lich trinh",
        "lich lap",
        "lap lai",
        "hang ngay",
        "cong viec",
        "viec",
        "task",
        "them",
        "sua",
        "chinh",
        "doi",
        "moi",
        "schedule",
        "event",
        "can thuc hien",
        "thuc hien",
    }
)


def _format_hhmm(hh: int, mm: int) -> Optional[str]:
    if 0 <= hh <= 23 and 0 <= mm <= 59:
        return f"{hh:02d}:{mm:02d}"
    return None


def _parse_clock_token(hour_raw: str, min_raw: Optional[str], ampm_raw: Optional[str], tod_raw: Optional[str]) -> Optional[str]:
    hh = int(hour_raw)
    if min_raw is None or min_raw == "":
        mm = 0
    elif min_raw.lower() in ("ruoi", "rưỡi"):
        mm = 30
    else:
        mm = int(min_raw)

    ampm = (ampm_raw or "").strip().lower()
    tod = (tod_raw or "").strip().lower()
    if ampm == "pm" and hh < 12:
        hh += 12
    elif ampm == "am" and hh == 12:
        hh = 0
    elif tod in ("chieu", "toi", "dem") and hh < 12:
        hh += 12
    elif tod == "trua" and hh < 11:
        hh += 12
    return _format_hhmm(hh, mm)


def _resolve_day_token(day_fragment: str, now_day: str) -> Optional[str]:
    norm = _strip_accents(day_fragment).lower()
    has_next = bool(re.search(r"\b(?:tuan\s*(?:sau|toi)|next)\b", norm))
    for pat, wd in _DAY_CHIP_PATTERNS:
        if re.search(pat, norm):
            return f"Next {wd}" if has_next else wd
    now_idx = WEEKDAYS.index(now_day) if now_day in WEEKDAYS else 0
    if re.search(r"\b(?:hom\s*nay|today)\b", norm):
        return now_day
    if re.search(r"\b(?:ngay\s*mai|mai|tomorrow)\b", norm):
        target_idx = now_idx + 1
        wd = WEEKDAYS[target_idx % 7]
        return f"Next {wd}" if target_idx >= 7 else wd
    if re.search(r"\b(?:ngay\s*kia|ngay\s*mot)\b", norm):
        target_idx = now_idx + 2
        wd = WEEKDAYS[target_idx % 7]
        return f"Next {wd}" if target_idx >= 7 else wd
    return None


def _extract_cross_day_window(norm_text: str, now_day: str) -> Optional[Dict[str, str]]:
    """Detect a start-anchor + end-deadline window spanning days."""
    day_expr = r"(?:ngay\s+)?(?:next\s+)?(?:thu\s*(?:[2-7]|hai|ba|tu|nam|sau|bay)|t[2-7]|chu\s*nhat|cn|hom\s*nay|ngay\s*mai|mai|monday|tuesday|wednesday|thursday|friday|saturday|sunday)(?:\s+tuan\s*(?:sau|toi))?"
    time_expr = r"(\d{1,2})\s*(?::|h|gio)\s*(\d{1,2}|ruoi)?\s*(am|pm)?\s*(sang|trua|chieu|toi|dem)?"

    pat_a = re.compile(
        rf"\b(?:tu|from)\s+{time_expr}\s*(?:,|\s)*({day_expr})\s*(?:,|\s)*(?:\b(?:toi|den|truoc|to|until)\b|-|–|—)\s*{time_expr}\s*(?:,|\s)*({day_expr})\b"
    )
    m = pat_a.search(norm_text)
    if m:
        t1 = _parse_clock_token(m.group(1), m.group(2), m.group(3), m.group(4)) or "08:00"
        d1 = _resolve_day_token(m.group(5), now_day)
        t2 = _parse_clock_token(m.group(6), m.group(7), m.group(8), m.group(9)) or "23:59"
        d2 = _resolve_day_token(m.group(10), now_day)
        if d1 and d2:
            return {"start_day": d1, "start_time": t1, "end_day": d2, "end_time": t2}

    pat_b = re.compile(
        rf"\b(?:tu|from)\s+({day_expr})(?:\s*(?:luc|vao)?\s*{time_expr})?\s*(?:,|\s)*(?:\b(?:toi|den|truoc|to|until)\b|-|–|—)\s*({day_expr})(?:\s*(?:luc|vao|truoc)?\s*{time_expr})?\b"
    )
    m = pat_b.search(norm_text)
    if m:
        d1 = _resolve_day_token(m.group(1), now_day)
        t1 = _parse_clock_token(m.group(2), m.group(3), m.group(4), m.group(5)) if m.group(2) else "08:00"
        d2 = _resolve_day_token(m.group(6), now_day)
        t2 = _parse_clock_token(m.group(7), m.group(8), m.group(9), m.group(10)) if m.group(7) else "23:59"
        if d1 and d2:
            return {"start_day": d1, "start_time": t1 or "08:00", "end_day": d2, "end_time": t2 or "23:59"}

    return None


def _extract_time_range(norm_text: str) -> Tuple[Optional[str], Optional[str]]:
    """Extract explicit same-day `(start_time, end_time)` pairs."""
    pattern = re.compile(
        r"(?:\b(?:tu|from|luc|vao)\s+)?"
        r"(\d{1,2})\s*(?:(?::|h|gio)\s*(\d{1,2}|ruoi)?)\s*(am|pm)?\s*(sang|trua|chieu|toi|dem)?\s*"
        r"(?:-|–|—|\bden\b|\btoi\b|\bto\b)\s*"
        r"(\d{1,2})\s*(?:(?::|h|gio)\s*(\d{1,2}|ruoi)?)\s*(am|pm)?\s*(sang|trua|chieu|toi|dem)?\b"
    )
    for m in pattern.finditer(norm_text):
        raw_span = m.group(0)
        if not re.search(r"[:hg]|am|pm", raw_span):
            continue
        s_time = _parse_clock_token(m.group(1), m.group(2), m.group(3), m.group(4))
        e_time = _parse_clock_token(m.group(5), m.group(6), m.group(7), m.group(8))
        if s_time and e_time:
            sh, sm = map(int, s_time.split(":"))
            eh, em = map(int, e_time.split(":"))
            if eh < sh and eh < 12 and sh >= 12:
                eh += 12
                e_time = _format_hhmm(eh, em)
            elif eh < sh and (m.group(8) or "").lower() in ("chieu", "toi") and sh < 12:
                sh += 12
                s_time = _format_hhmm(sh, sm)
            if e_time and (eh * 60 + em) > (sh * 60 + sm):
                return s_time, e_time
    return None, None


def _extract_recurring_days(norm_text: str) -> Optional[Any]:
    if re.search(r"\b(?:hang\s*ngay|moi\s*ngay|ngay\s*nao|tat\s*ca\s*cac\s*ngay|every\s*day|daily)\b", norm_text):
        return "ALL"
    if re.search(r"\b(?:trong\s*tuan|ngay\s*thuong|t2\s*-\s*t6|weekdays)\b", norm_text):
        return ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
    if re.search(r"\b(?:cuoi\s*tuan|weekend)\b", norm_text):
        return ["Saturday", "Sunday"]

    found: List[str] = []
    seq_m = re.search(r"\b(?:thu|t)\s*([2-7](?:\s*(?:,|va|&|-)\s*[2-7])+)", norm_text)
    if seq_m:
        digits = re.findall(r"[2-7]", seq_m.group(0))
        num_map = {"2": "Monday", "3": "Tuesday", "4": "Wednesday", "5": "Thursday", "6": "Friday", "7": "Saturday"}
        for d in digits:
            wd = num_map.get(d)
            if wd and wd not in found:
                found.append(wd)

    for pat, wd in _DAY_CHIP_PATTERNS:
        if re.search(pat, norm_text) and wd not in found:
            found.append(wd)

    if not found:
        return None
    return found[0] if len(found) == 1 else found


def _parse_dur_tokens(
    half_hours: Optional[str],
    comp_hours: Optional[str],
    comp_mins: Optional[str],
    num_raw: Optional[str],
    unit_raw: Optional[str],
) -> Optional[int]:
    if half_hours is not None:
        mins = int(half_hours) * 60 + 30
        return mins if mins >= 15 else None
    if comp_hours is not None:
        mins = int(comp_hours) * 60 + int(comp_mins or 0)
        return mins if mins >= 15 else None
    if num_raw is not None and unit_raw is not None:
        val = float(str(num_raw).replace(",", "."))
        unit = unit_raw.lower()
        mins = int(round(val * 60.0)) if unit.startswith(("t", "g", "h")) else int(round(val))
        return mins if mins >= 10 else None
    return None


def _strip_clock_spans_for_duration(norm_text: str) -> str:
    cleaned = re.sub(
        r"\b(?:tu\s+)?\d{1,2}\s*(?:h|gio|:)\s*\d{0,2}\s*(?:-|–|—|den|toi|to)\s*\d{1,2}\s*(?:h|gio|:)\s*\d{0,2}\b",
        " ",
        norm_text,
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


_ITEM_NOUN_EXPR = (
    r"(?:bai(?:\s*(?:test|thi|kiem\s*tra|tap|lab|thuc\s*hanh|on))?|"
    r"de(?:\s*(?:thi|kiem\s*tra|test|on|luyen))?|to\s*de|"
    r"practice\s*(?:tests?|exams?)|mock\s*(?:tests?|exams?)|"
    r"tests?|exams?|quizzes?|papers?|files?|pdfs?|tep(?:\s*dinh\s*kem|\s*tai\s*lieu)?|phan|tasks?|items?|ones?)"
)
_DUR_UNIT_EXPR = r"(?:tieng|gio|h|hours?|hrs?|phut|p|m|mins?|minutes?)"
_DUR_VALUE_EXPR = (
    rf"(?:(\d+)\s*(?:tieng|gio|h)\s*ruoi|"
    rf"(\d+)\s*(?:tieng|gio|h)\s*(\d{{1,2}})\s*(?:phut|p|m|mins?)?|"
    rf"(\d+(?:[.,]\d+)?)\s*({_DUR_UNIT_EXPR}))"
)
_PREFIX_PER_ITEM_RE = re.compile(
    rf"\b(?:moi|tung|each|every|per)\s+(?:mot\s+)?{_ITEM_NOUN_EXPR}\b[^.;\n]{{0,45}}?\b{_DUR_VALUE_EXPR}\b",
    re.IGNORECASE,
)
_SUFFIX_PER_ITEM_RE = re.compile(
    rf"\b{_DUR_VALUE_EXPR}\s*(?:each\b|(?:per|/|for\s+each|moi|cho\s+moi|1|mot)\s+{_ITEM_NOUN_EXPR}\b)",
    re.IGNORECASE,
)
_EXPLICIT_ITEM_COUNT_RE = re.compile(
    r"\b(\d{1,2})\s+(?:"
    r"bai\s*(?:test|thi|kiem\s*tra|tap|lab|thuc\s*hanh|on)|"
    r"de(?:\s*(?:thi|kiem\s*tra|test|luyen|on))?|to\s*de|"
    r"practice\s*(?:tests?|exams?)|mock\s*(?:tests?|exams?)|"
    r"tests?|exams?|quizzes|papers?|files?|pdfs?|"
    r"tep(?:\s*dinh\s*kem|\s*tai\s*lieu)?|problem\s*sets?)\b",
    re.IGNORECASE,
)
_WEEKLY_HABIT_FREQ_RE = re.compile(
    r"\b(?:\d+\s*(?:buoi|lan)\s*(?:/|trong|moi|mot)?\s*tuan|(?:moi|hang)\s+(?:ngay|tuan|sang|chieu|toi))\b",
    re.IGNORECASE,
)
_EXACT_DUR_CUE_RE = re.compile(
    rf"\b(?:keo\s*dai\s*dung|dung\s+\d+|chinh\s*xac\s+\d+|tron\s+\d+|exact(?:ly)?\s+\d+|strictly\s+\d+)\b[^.;\n]{{0,24}}?\b{_DUR_UNIT_EXPR}\b",
    re.IGNORECASE,
)
_TIMED_PRACTICE_RE = re.compile(
    r"\b(?:luyen\s*de|giai\s*de|lam\s*de|thi\s*thu|bai\s*test|de\s*thi|"
    r"mock\s*(?:test|exam)|practice\s*(?:test|exam)|timed\s*(?:test|exam))\b",
    re.IGNORECASE,
)


def extract_quantified_duration_spec(raw_text: str, attachment_count: int = 0) -> Dict[str, Any]:
    """
    Distill per-item vs total durations, item count, exact-duration locks ('đúng 75 phút'),
    and timed practice exam cues from accented or unaccented prompts.
    """
    norm = _strip_accents(str(raw_text or "")).lower()
    cleaned = _strip_clock_spans_for_duration(norm)

    base_dur, base_inf = _extract_flexible_duration_min(norm)
    is_exact = bool(_EXACT_DUR_CUE_RE.search(cleaned))
    is_timed_practice = bool(_TIMED_PRACTICE_RE.search(norm))

    explicit_count: Optional[int] = None
    m_cnt = _EXPLICIT_ITEM_COUNT_RE.search(cleaned)
    if m_cnt:
        cnt_val = int(m_cnt.group(1))
        if 2 <= cnt_val <= 20:
            explicit_count = cnt_val

    has_habit_freq = bool(_WEEKLY_HABIT_FREQ_RE.search(cleaned))
    per_item_min: Optional[int] = None
    m_pre = _PREFIX_PER_ITEM_RE.search(cleaned)
    if m_pre:
        per_item_min = _parse_dur_tokens(m_pre.group(1), m_pre.group(2), m_pre.group(3), m_pre.group(4), m_pre.group(5))
    if per_item_min is None:
        m_suf = _SUFFIX_PER_ITEM_RE.search(cleaned)
        if m_suf:
            per_item_min = _parse_dur_tokens(m_suf.group(1), m_suf.group(2), m_suf.group(3), m_suf.group(4), m_suf.group(5))

    # Avoid misclassifying recurring habits ("3 buổi/tuần, mỗi buổi 45p") unless test/file items exist
    is_per_item = bool(
        per_item_min is not None
        and (not has_habit_freq or explicit_count is not None or int(attachment_count or 0) >= 1 or is_timed_practice)
    )
    if not is_per_item:
        per_item_min = None

    effective_count = int(attachment_count) if int(attachment_count or 0) >= 2 else (explicit_count or 1)
    effective_dur = per_item_min if is_per_item else base_dur
    dur_inferred = False if is_per_item else base_inf

    total_min: Optional[int] = None
    if is_per_item and per_item_min is not None:
        total_min = int(per_item_min) * max(1, effective_count)
    elif base_dur is not None and not base_inf:
        total_min = int(base_dur)

    return {
        "duration_min": int(effective_dur) if effective_dur is not None else None,
        "dur_inferred": dur_inferred,
        "is_per_item": is_per_item,
        "per_item_duration_min": int(per_item_min) if per_item_min is not None else None,
        "explicit_item_count": explicit_count,
        "effective_item_count": effective_count,
        "total_duration_min": total_min,
        "is_exact_duration": is_exact,
        "is_timed_practice_exam": is_timed_practice,
    }


def _extract_flexible_duration_min(norm_text: str) -> Tuple[Optional[int], bool]:
    """Extract explicit task duration including 'X tiếng rưỡi' and phrasing with 'tổng thời gian' / 'thời lượng'."""
    half_m = re.search(r"\b(\d+)\s*(?:tieng|gio|h)\s*ruoi\b", norm_text)
    if half_m:
        mins_half = int(half_m.group(1)) * 60 + 30
        if mins_half >= 30:
            return mins_half, False

    dur_val, dur_inferred = _OFFLINE_NL.extract_duration_min(norm_text)
    if not dur_inferred and dur_val is not None:
        return dur_val, False

    m = re.search(
        r"\b(?:trong(?:\s+vong|\s+khoang)?\s+)?"
        r"(?:tong\s+)?(?:thoi\s*gian(?:\s+la)?\s+|thoi\s*luong\s+|khoang\s+|tam\s+|mat\s+|keo\s*dai(?:\s+dung)?\s+)"
        r"(\d+(?:[.,]\d+)?)\s*(tieng|gio|h|hours?|hrs?|phut|p|m|mins?|minutes?)\b",
        norm_text,
    )
    if m:
        raw_num = float(m.group(1).replace(",", "."))
        unit = m.group(2).lower()
        mins = int(round(raw_num * 60)) if unit.startswith(("t", "g", "h")) else int(round(raw_num))
        if mins >= 15:
            return mins, False
    return dur_val, dur_inferred


def _is_temporal_or_constraint_clause(clause_norm: str) -> bool:
    """Identify secondary comma/sentence-clauses describing time windows, per-item durations, or deadlines."""
    c = clause_norm.strip(" ,;:-.")
    if not c:
        return True
    has_day_or_clock = bool(
        re.search(
            r"\b(?:\d{1,2}\s*(?::|h|gio)|thu\s*(?:[2-7]|hai|ba|tu|nam|sau|bay)|t[2-7]|chu\s*nhat|cn|"
            r"hom\s*nay|ngay\s*mai|ngay\s*kia|ngay\s*mot|today|tomorrow|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
            c,
        )
    )
    if re.match(
        r"^(?:tu|from|toi|den|truoc|to|until|deadline|han\s*(?:chot|nop|cuoi|la)?|het\s*han|vao|luc|"
        r"lam\s*xong(?:\s*het)?|hoan\s*thanh(?:\s*het|\s*xong)?|xong\s*het|nop\s*bai|"
        r"due(?:\s*(?:by|on|is))?|finish(?:\s*all)?(?:\s*by)?)\b",
        c,
    ) and (has_day_or_clock or re.search(r"\b(?:sang|trua|chieu|toi|dem)\b", c)):
        return True
    if re.search(
        rf"\b(?:moi|tung|each|every|per)\b.*\b\d+(?:[.,]\d+)?\s*{_DUR_UNIT_EXPR}\b"
        rf"|\b\d+(?:[.,]\d+)?\s*{_DUR_UNIT_EXPR}\s*(?:each\b|per\b|/\s*\w+|moi\b)",
        c,
    ):
        return True
    if re.search(
        r"\b(?:tong\s*thoi\s*gian|thoi\s*luong|thuc\s*hien\s+trong|hoan\s*thanh\s+trong|lam\s+trong|keo\s*dai(?:\s+(?:dung|trong))?|trong\s+khoang)\b",
        c,
    ) and re.search(rf"\b\d+(?:[.,]\d+)?\s*{_DUR_UNIT_EXPR}\b", c):
        return True
    if re.match(
        rf"^(?:trong(?:\s+vong|\s+khoang)?\s+)?\d+(?:[.,]\d+)?\s*{_DUR_UNIT_EXPR}(?:\s+(?:lien\s*tuc|lien\s*mach))?$",
        c,
    ):
        return True
    if re.match(
        r"^(?:lam\s+)?(?:lien\s*tuc|lien\s*mach|lien\s*1\s*mach|khong\s*(?:the\s*)?chia\s*nho|hang\s*ngay|moi\s*ngay|hang\s*tuan)$",
        c,
    ):
        return True
    if re.match(r"^[2-7]$", c):
        return True
    if not strip_temporal_span_and_quota_clauses(c):
        return True
    return False


def _clean_conversational_title(raw_text: str) -> str:
    """Clause-level subject title condenser preserving clean Vietnamese/English task names."""
    first_line = str(raw_text or "").split("\n")[0].strip()
    if not first_line:
        return ""

    raw_clauses = [c.strip() for c in re.split(r"(?:[,;]+|(?<!\d)[.!?]+(?=\s|$))", first_line) if c.strip()]
    kept_clauses: List[str] = []
    for cl in raw_clauses:
        cl_norm = _strip_accents(cl).lower().strip()
        if len(raw_clauses) > 1 and _is_temporal_or_constraint_clause(cl_norm):
            continue
        kept_clauses.append(cl)

    work = ", ".join(kept_clauses) if kept_clauses else first_line

    clause_patterns = (
        r"(?:,\s*)?\b(?:từ|tu|from)\s+(?:(?!(?:tới|đến|trước|\bto\b|\buntil\b))[^;\n]){1,55}?\b(?:tới|toi|đến|den|trước|truoc|to|until)\s+[^,\n]+",
        r"(?:,\s*)?\b(?:mỗi|moi|từng|tung|each|every|per)\s+(?:một\s+|mot\s+)?(?:bài(?:\s*(?:test|thi|kiểm\s*tra|kiem\s*tra|tập|tap|lab))?|đề(?:\s*(?:thi|test))?|test|exam|quiz|paper|file|tệp|tep|phần|phan|task|item)[^,.;\n]{0,45}?\b\d+(?:[.,]\d+)?\s*(?:tiếng|tieng|giờ|gio|h|hours?|hrs?|phút|phut|p|m|mins?|minutes?)\b",
        r"(?:,\s*)?\b(?:cần\s*|can\s*|phải\s*|phai\s*)?(?:thực\s*hiện|thuc\s*hien|làm|lam|hoàn\s*thành|hoan\s*thanh|học|hoc|kéo\s*dài|keo\s*dai)?\s*(?:trong(?:\s*vòng|\s*khoảng|\s*tổng\s*thời\s*gian|\s*thời\s*gian)?|tổng\s*thời\s*gian|tong\s*thoi\s*gian|thời\s*gian|thoi\s*gian|thời\s*lượng|thoi\s*luong|kéo\s*dài(?:\s*đúng)?|keo\s*dai(?:\s*dung)?|đúng|dung|khoảng|khoang|mất|mat|tầm|tam)\s+\d+(?:[.,]\d+)?\s*(?:tiếng|tieng|giờ|gio|h|phút|phut|p|m|mins?|hours?)(?:\s+(?:liên\s*tục|lien\s*tuc|liền\s*mạch|lien\s*mach|liền|lien|không\s*chia\s*nhỏ|khong\s*chia\s*nho))?\b",
        r"(?:,\s*)?\b(?:(?:làm\s*xong|lam\s*xong|hoàn\s*thành|hoan\s*thanh)(?:\s*hết|\s*het)?\s+(?:hết\s*hạn|het\s*han|hạn|han|deadline)|hết\s*hạn(?:\s*là)?|het\s*han(?:\s*la)?|hạn(?:\s*chót|\s*nộp|\s*cuối|\s*là)?|han(?:\s*chot|\s*nop|\s*cuoi|\s*la)?|deadline(?:\s*is|\s*là)?|due(?:\s*(?:by|on|is))?)\s+(?:là\s+|la\s+)?[^,;.\n]+$",
        r"(?:,\s*)?\b(?:làm\s+|lam\s+)?(?:liên\s*tục|lien\s*tuc|liền\s*mạch|lien\s*mach|liền\s*1\s*mạch|lien\s*1\s*mach|không\s*thể\s*chia\s*nhỏ|khong\s*the\s*chia\s*nho|không\s*chia\s*nhỏ|khong\s*chia\s*nho)\b",
        r"(?:,\s*)?\b(?:từ\s+)?\d{1,2}\s*(?::|h|giờ|gio)\s*(?:\d{1,2}|rưỡi|ruoi)?\s*(?:am|pm|sáng|sang|trưa|trua|chiều|chieu|tối|toi|đêm|dem)?\s*(?:-|–|—|đến|den|tới|toi|to)\s*\d{1,2}\s*(?::|h|giờ|gio)\s*(?:\d{1,2}|rưỡi|ruoi)?\s*(?:am|pm|sáng|sang|trưa|trua|chiều|chieu|tối|toi|đêm|dem)?\b",
        r"\b(?:hằng\s*ngày|hàng\s*ngày|mỗi\s*ngày|lặp\s*lại|cố\s*định|mỗi\s*tuần|hằng\s*tuần|daily|weekly)\b",
    )
    for pat in clause_patterns:
        work = re.sub(pat, " ", work, flags=re.IGNORECASE)
    work = strip_temporal_span_and_quota_clauses(work)

    cleaned = _OFFLINE_NL.clean_title(work)
    cleaned_norm = _strip_accents(cleaned).lower().strip()

    lead_patterns = (
        r"^(?:them|tao|len\s*lich|dat\s*lich|nhac\s*minh|sua|chinh|cap\s*nhat|doi|"
        r"add|create|schedule|remind)\s+",
        r"^(?:(?:cho\s+)?(?:minh|toi|to|em|anh|chi)\s+)?(?:dang\s+)?(?:muon|can(?:\s+phai)?|dinh|du\s*dinh|tinh|nho\s+ban|giup\s+(?:minh|toi|em))\s+",
        r"^(?:danh\s+thoi\s+gian(?:\s+de|\s+cho|\s+vao)?|sap\s+xep(?:\s+thoi\s+gian|\s+lich)?(?:\s+de|\s+cho)?|bo\s+tri(?:\s+thoi\s+gian)?(?:\s+de|\s+cho)?)\s+",
        r"^(?:i\s+(?:want|need|would\s+like|plan)\s+to(?:\s+spend\s+time(?:\s+on)?)?|please\s+(?:schedule|add|plan)|help\s+me\s+(?:schedule|plan)|spend\s+time(?:\s+on)?)\s+",
        r"^(?:lich\s*(?:lap(?:\s*lai)?|co\s*dinh|hang\s*ngay)|cong\s*viec|task|viec)\s*[:\-]?\s*",
    )
    for _ in range(4):
        prev = cleaned
        for pat in lead_patterns:
            m = re.match(pat, _strip_accents(cleaned).lower())
            if m:
                cleaned = cleaned[m.end():].strip(" ,:-.")
        if cleaned == prev:
            break

    cleaned = re.sub(
        r"(?:,\s*)?\b(?:từ|tu|trong|với|voi|theo|dựa\s*trên|dua\s*tren|gồm|gom)\s+(?:các\s+|cac\s+)?(?:\d+\s+)?(?:bài\s*(?:test|thi|kiểm\s*tra|kiem\s*tra|tập|tap|lab)|đề(?:\s*thi|\s*test)?|de(?:\s*thi|\s*test)?|tờ\s*đề|to\s*de|files?|tệp(?:\s*đính\s*kèm)?|tep(?:\s*dinh\s*kem)?|tài\s*liệu|tai\s*lieu)(?:\s+(?:này|nay|đính\s*kèm|dinh\s*kem|trên|tren|đó|do|sau))?\s*$",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"(?:,\s*)?\b(?:with|from|using|across)\s+(?:these\s+|the\s+)?(?:\d+\s+)?(?:attached\s+)?(?:practice\s+)?(?:tests?|exams?|quizzes?|files?|pdfs?|papers?|documents?|attachments?)(?:\s+attached)?\s*$",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"(?:,\s*)?\b(?:cần\s*hoàn\s*thành|can\s*hoan\s*thanh|hoàn\s*thành|hoan\s*thanh|cần\s*thực\s*hiện|can\s*thuc\s*hien|thực\s*hiện|thuc\s*hien|cần\s*làm|can\s*lam|trong\s+tổng\s+thời\s+gian|tong\s+thoi\s+gian|liên\s*tục|lien\s*tuc|trong|từ|tu|tới|toi|đến|den)\s*$",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\b((?:làm|lam)\s+(?:bài|bai)\s+(?:tập|tap)|(?:bài|bai)\s+(?:tập|tap)|(?:luyện|luyen|giải|giai|làm|lam)\s+(?:đề|de)|(?:ôn|on)\s+(?:thi|tập|tap)|(?:đồ|do)\s+(?:án|an)|(?:báo|bao)\s+(?:cáo|cao)|(?:thực|thuc)\s+(?:hành|hanh)|học|hoc|lab)\s+(?:môn\s+học|mon\s+hoc|môn|mon|học\s+phần|hoc\s+phan|bộ\s+môn|bo\s+mon)\s+(?=\S)",
        r"\1 ",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" ,:-.")
    work_norm = _strip_accents(cleaned).lower().strip()
    if work_norm in _GENERIC_TITLES or len(work_norm) < 2 or cleaned_norm in _GENERIC_TITLES:
        return ""
    return cleaned[0].upper() + cleaned[1:]


def _infer_fixed_category(norm_text: str) -> str:
    if re.search(r"\b(?:an\s*sang|an\s*trua|an\s*toi|bua\s*an|com|meal|lunch|dinner|breakfast)\b", norm_text):
        return "MEAL"
    if re.search(r"\b(?:lam\s*them|part\s*time|ca\s*lam|cong\s*ty|work|shift)\b", norm_text):
        return "WORK"
    if re.search(r"\b(?:hop|meeting|clb|cau\s*lac\s*bo|team)\b", norm_text):
        return "MEETING"
    return "ACADEMIC_CLASS"


def _resolve_now_weekday(profile: CommitmentsProfile) -> str:
    ref = profile.now or profile.planning_week_start or "2026-11-02T08:00:00+07:00"
    try:
        dt = parse_iso_datetime(str(ref))
        return WEEKDAYS[dt.weekday()]
    except Exception:
        return "Monday"


def _date_iso_for_weekday(profile: CommitmentsProfile, day_label: str) -> str:
    ws_str = str(profile.planning_week_start or "2026-11-02T00:00:00+07:00")[:10]
    try:
        ws_dt = datetime.strptime(ws_str, "%Y-%m-%d")
    except ValueError:
        ws_dt = datetime(2026, 11, 2)
    clean = str(day_label or "Monday").strip()
    is_next = clean.lower().startswith("next ")
    base_day = clean[5:].strip() if is_next else clean
    idx = WEEKDAYS.index(base_day) if base_day in WEEKDAYS else 0
    target = ws_dt + timedelta(days=idx + (7 if is_next else 0))
    return target.strftime("%Y-%m-%d")
