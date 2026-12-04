"""
Deterministic Action Executor & Definition Gatekeeper for the LLM Chat Brain
(`smartschedule.api.chat.brain_executor`).

Enforces strict separation between LLM language understanding and deterministic
scheduling authority (`DEF-1..DEF-4`, Hard Constraints `H1-H5`, Soft Patterns `P1-P3`,
atomic compound execution, DAG cycle prevention, and >= 6h biological sleep locks).
"""

from __future__ import annotations

import copy
import re
import time
import uuid
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from smartschedule.api.chat.lifecycle_intents import (
    P10_RULE,
    P14A_RULE,
    ChatTurnContext,
    append_completion_log,
    digest_all_attachments,
    expand_or_attach_tasks_from_digests,
    expand_quantified_tasks_without_attachments,
    find_dependency_cycle,
    handle_adapt_next_week,
)
from smartschedule.api.chat.rearrange_intents import apply_task_ordering_transform
from smartschedule.api.chat.schedule_edit_handler import (
    _is_distinct_new_task_prompt,
    apply_conversational_schedule_edit,
    is_schedule_modification_prompt,
    resolve_modification_targets,
)
from smartschedule.nlp.doc_attachment_parser import parse_document_constraint_digest
from smartschedule.api.chat.scope_guard import OUT_OF_SCOPE_CHIPS, OUT_OF_SCOPE_REPLY_VI, reply_is_out_of_scope
from smartschedule.api.chat.thinking_stage import build_post_actions, build_thinking_summary
from smartschedule.core.estimate_buffer import alphas_for_estimate_habit
from smartschedule.core.grid_manager import TimeGridManager
from smartschedule.core.models import (
    CircadianEnergyProfile,
    CommitmentsProfile,
    FixedEvent,
    PersonalHabit,
    ScheduleBlock,
    SleepSchedule,
    Task,
)
from smartschedule.core.solvers.base_solver import BaseScheduler
from smartschedule.core.storage import load_workspace_state
from smartschedule.core.task_tracer import canonicalize_keywords, enrich_task_trace_metadata, resolve_target_task_from_prompt
from smartschedule.core.utils import (
    SLOTS_PER_DAY,
    parse_day_to_index,
    parse_iso_datetime,
    parse_time_to_slot_offset,
    round_up_to_15,
)
from smartschedule.nlp.chat_brain import BrainTaskSpec, ChatBrainPlan
from smartschedule.nlp.clause_condenser import (
    _WEEKDAY_VI_MAP,
    _clean_conversational_title,
    _date_iso_for_weekday,
    _extract_flexible_duration_min,
    _extract_recurring_days,
    _extract_time_range,
    _parse_clock_token,
    _resolve_day_token,
    extract_quantified_duration_spec,
)
from smartschedule.nlp.free_context_engine import extract_avoid_windows
from smartschedule.nlp.parser_controller import WEEKDAYS, _strip_accents
from smartschedule.nlp.temporal_normalizer import (
    extract_daily_quota_and_sessions,
    extract_relative_day_span,
    has_explicit_duration_signal,
    strip_temporal_span_and_quota_clauses,
)

_VALID_WINDOWS = {"MORNING", "AFTERNOON", "EVENING", "ANYTIME"}
_VALID_CATEGORIES = {"EXAM", "QUIZ", "PROJECT", "LAB", "ASSIGNMENT", "READING", "HABIT"}
_VALID_FIXED_CATEGORIES = {"ACADEMIC_CLASS", "MEAL", "WORK", "MEETING", "PERSONAL"}
_VALID_FOCUS = {"BALANCED", "MORNING", "AFTERNOON", "EVENING"}
_HHMM_RE = re.compile(r"^([01]?\d|2[0-4]):([0-5]\d)$")

_EXPLICIT_CLOCK_RE = re.compile(
    r"(?:"
    r"\b[01]?\d:[0-5]\d\b"
    r"|\b2[0-3]:[0-5]\d\b"
    r"|\b\d{1,2}h[0-5]\d\b"
    r"|\b\d{1,2}\s*(?:h|gio|g)?\s*(?:sang|trua|chieu|toi|dem|am|pm)\b"
    r"|\b(?:tu|luc|vao|den|toi|at|from)\s*\d{1,2}\s*(?:h|gio|g)\b"
    r"|\b\d{1,2}\s*(?:h|gio|g)\s*(?:-|–|—|\bden\b|\btoi\b|\bto\b)\s*\d{1,2}"
    r")",
    re.IGNORECASE,
)
_CHIP_CLOCK_RE = re.compile(r"\b([01]?\d|2[0-3]):([0-5]\d)\b|\b([01]?\d|2[0-3])h([0-5]\d)?\b", re.IGNORECASE)
_NEGATION_HINT_RE = re.compile(
    r"\b(?:khong|ko|dung|tranh|ne|tru|bo|avoid|not|no)\b",
    re.IGNORECASE,
)
_DAY_ORDER = {wd: idx for idx, wd in enumerate(WEEKDAYS)} | {f"Next {wd}": 7 + idx for idx, wd in enumerate(WEEKDAYS)}
_VI_WEEKDAY_PATTERNS = (
    (
        "Monday",
        re.compile(
            r"\b(?:thu\s*(?:2|hai)|t2|monday)\b|"
            r"(?<!\bde\s)(?<!\bhoc\s)(?<!\blam\s)(?<!\bon\s)(?<!\bthi\s)(?<!\bbai\s)(?<!\btap\s)(?<!\bcua\s)(?<!\bcac\s)"
            r"\bmon\b(?!\s+(?:hoc|phan|nay|do|kia|lap|toan|ly|hoa|van|anh|tin|triet|giai|xac|csdl|he|ktmt|ctdl|co|nhap)\b)",
            re.IGNORECASE,
        ),
    ),
    ("Tuesday", re.compile(r"\b(?:thu\s*(?:3|ba)|t3|tuesday|tue)\b", re.IGNORECASE)),
    ("Wednesday", re.compile(r"\b(?:thu\s*(?:4|tu)|t4|wednesday|wed)\b", re.IGNORECASE)),
    ("Thursday", re.compile(r"\b(?:thu\s*(?:5|nam)|t5|thursday)\b", re.IGNORECASE)),
    ("Friday", re.compile(r"\b(?:thu\s*(?:6|sau)|t6|friday|fri)\b", re.IGNORECASE)),
    ("Saturday", re.compile(r"\b(?:thu\s*(?:7|bay)|t7|saturday|sat)\b", re.IGNORECASE)),
    ("Sunday", re.compile(r"\b(?:chu\s*nhat|cn|sunday|sun)\b", re.IGNORECASE)),
)


def _norm_name_key(text: Any) -> str:
    return re.sub(r"\s+", " ", _strip_accents(str(text or "")).lower()).strip()


def _names_match_loosely(a: Any, b: Any) -> bool:
    ka, kb = _norm_name_key(a), _norm_name_key(b)
    if not ka or not kb:
        return False
    if ka == kb:
        return True
    if min(len(ka), len(kb)) >= 3 and (ka in kb or kb in ka):
        return True
    return False


def _extract_weekdays_from_vi_prompt(raw_prompt: str) -> List[str]:
    norm = _strip_accents(str(raw_prompt or "")).lower()
    if not norm:
        return []
    found: List[str] = []
    for wd, rx in _VI_WEEKDAY_PATTERNS:
        if rx.search(norm) and wd not in found:
            found.append(wd)
    return found


def _normalize_avoid_days(days: Optional[Sequence[str]]) -> List[str]:
    out: List[str] = []
    for raw in days or ():
        txt = str(raw or "").strip()
        if not txt:
            continue
        try:
            idx = parse_day_to_index(txt)
        except ValueError:
            continue
        canonical = f"Next {WEEKDAYS[idx % 7]}" if idx >= 7 else WEEKDAYS[idx]
        if canonical not in out:
            out.append(canonical)
    return out

_ACTION_EXEC_ORDER = {
    "DELETE_ITEM": 0,
    "COMPLETE_TASK": 1,
    "UPDATE_TASK": 2,
    "UPDATE_FIXED_EVENT": 2,
    "ADD_FIXED_EVENT": 3,
    "ADD_TASKS": 4,
    "LINK_DEPENDENCY": 5,
    "UPDATE_PROFILE": 6,
}
_FIXED_CAT_VI = {
    "MEAL": "bữa ăn",
    "ACADEMIC_CLASS": "lịch học cố định",
    "WORK": "ca làm cố định",
    "MEETING": "lịch họp cố định",
    "DISRUPTION": "sự kiện bận",
}


def _normalize_hhmm(raw: Optional[str], default: Optional[str] = None) -> Optional[str]:
    txt = str(raw or "").strip()
    m = _HHMM_RE.match(txt)
    if not m:
        return default
    hh, mm = int(m.group(1)), int(m.group(2))
    if hh == 24 and mm > 0:
        return default
    return f"{hh:02d}:{mm:02d}"


def _hhmm_to_min(hhmm: str) -> int:
    hh, mm = map(int, hhmm.split(":"))
    return hh * 60 + mm


def _slot_offset_to_hhmm(slot_off: int) -> str:
    if slot_off >= SLOTS_PER_DAY:
        return "23:59"
    mins = max(0, int(slot_off) * 15)
    return f"{mins // 60:02d}:{mins % 60:02d}"


def _normalize_day_label(raw: Optional[str], now_day: str, *, allow_wrap_past: bool = True) -> str:
    txt = str(raw or "").strip()
    if not txt:
        return now_day
    is_next = txt.lower().startswith("next ")
    base = txt[5:].strip() if is_next else txt
    matched = next((w for w in WEEKDAYS if w.lower() == base.lower()), None)
    if not matched:
        return now_day
    label = f"Next {matched}" if is_next else matched
    now_idx = WEEKDAYS.index(now_day) if now_day in WEEKDAYS else 0
    if allow_wrap_past and label in WEEKDAYS and WEEKDAYS.index(label) < now_idx:
        label = f"Next {label}"
    return label


def _fold_1to1(text: str) -> str:
    """Fold Vietnamese accents character-by-character so regex match indices match `text`."""
    return "".join((_strip_accents(ch)[:1] or " ").lower() for ch in text)


_BATCH_LEAD_IN_RE = re.compile(
    r"^(?:(?:trong\s+)?tuan\s+nay\s+can\s+(?:co\s+thoi\s+gian\s+)?(?:cho|de)?\s*(?:nhung|cac)?\s*(?:viec|cong\s+viec)\s*(?:sau)?|"
    r"can\s+(?:co\s+thoi\s+gian\s+)?(?:cho|lam)?\s*(?:nhung|cac)?\s*(?:viec|cong\s+viec)\s*(?:sau)?|"
    r"danh\s+sach(?:\s+cong\s+viec|\s+viec)?)\s*:\s*",
    re.IGNORECASE,
)


def _split_raw_batch_clauses(raw_prompt: str) -> List[str]:
    if not raw_prompt:
        return []
    parts = re.split(r"(?<!\d)\.(?!\d)|;|\r?\n", raw_prompt)
    out: List[str] = []
    for p in parts:
        c = p.strip()
        if not c:
            continue
        folded = _fold_1to1(c)
        m_lead = _BATCH_LEAD_IN_RE.match(folded)
        if m_lead:
            c = c[m_lead.end() :].strip()
        c = re.sub(r"^(?:[-•*]|\d+[.)])\s*", "", c).strip()
        if c:
            out.append(c)
    return out


_BATCH_CONTENT_STOP = frozenset(
    {
        "lam", "bai", "tap", "hoc", "soan", "viet", "on", "thi", "kiem", "tra", "mon",
        "han", "den", "toi", "truoc", "tu", "luc", "vao", "thu", "ngay", "tuan", "nay",
        "tieng", "gio", "phut", "ruoi", "sang", "chieu", "dem", "khuya", "cho", "va",
    }
)


def _subject_tokens(text: str) -> set[str]:
    toks = [t for t in re.findall(r"[a-z0-9]+", _strip_accents(text or "").lower()) if len(t) >= 2]
    core = {t for t in toks if t not in _BATCH_CONTENT_STOP}
    return core or set(toks)


def _find_matching_batch_clause(clauses: List[str], title: str) -> Optional[str]:
    if not clauses or not title:
        return None
    t_core = _subject_tokens(title)
    best_clause: Optional[str] = None
    best_score = 0.0
    for c in clauses:
        if _names_match_loosely(c, title):
            return c
        c_core = _subject_tokens(c)
        if not t_core or not c_core:
            continue
        inter = len(t_core & c_core)
        score = inter / float(max(1, min(len(t_core), len(c_core))))
        if inter >= 1 and score > best_score and score >= 0.5:
            best_score = score
            best_clause = c
    return best_clause


def _extract_clause_duration_and_title(clause: str) -> Tuple[Optional[int], str]:
    folded = _fold_1to1(clause)
    m_dl = re.search(r"(?:,\s*)?\b(?:han|deadline|truoc|before|by|nop)\b", folded)
    body = clause[: m_dl.start()].strip() if m_dl else clause.strip()
    body_fold = _fold_1to1(body)
    # Mask exam labels such as "kiem tra 15 phut" when scanning for task duration
    scan = re.sub(
        r"\b(?:kiem\s*tra|kt|bai\s*test|test)\s+\d{1,2}\s*(?:phut|p)\b",
        lambda m: " " * len(m.group(0)),
        body_fold,
    )
    dur_pat = re.compile(
        r"\b(?:(\d+)\s*(?:tieng|gio|h)\s*ruoi|"
        r"(\d+)\s*(?:tieng|gio|h)\s*(\d{1,2})\s*(?:phut|p)?|"
        r"(\d+(?:[.,]\d+)?)\s*(tieng|gio|phut|h\b|p\b))",
        re.IGNORECASE,
    )
    matches = list(dur_pat.finditer(scan))
    if not matches:
        return None, ""
    m = matches[-1]
    dur_min: Optional[int] = None
    if m.group(1) is not None:
        dur_min = int(m.group(1)) * 60 + 30
    elif m.group(2) is not None:
        dur_min = int(m.group(2)) * 60 + int(m.group(3) or 0)
    elif m.group(4) is not None and m.group(5) is not None:
        val = float(m.group(4).replace(",", "."))
        unit = m.group(5).lower()
        dur_min = int(round(val * 60.0)) if unit.startswith(("t", "g", "h")) else int(round(val))
    if dur_min is None or dur_min < 15:
        return None, ""
    raw_title = (body[: m.start()] + " " + body[m.end() :]).strip()
    raw_title = re.sub(r"\b(?:trong|khoang|mat|tam|keo\s*dai)\s*$", "", raw_title, flags=re.IGNORECASE).strip(" ,:-")
    clean_t = _clean_conversational_title(raw_title) or raw_title
    return max(15, round_up_to_15(dur_min)), clean_t.strip()


def _extract_clause_deadline_fields(clause: str, now_day: str) -> Tuple[Optional[str], Optional[str]]:
    folded = _fold_1to1(clause)
    m_dl = re.search(r"\b(?:han|deadline|truoc|before|by|nop)\b(.*)$", folded)
    if not m_dl:
        return None, None
    tail = m_dl.group(1)
    dl_day = _resolve_day_token(tail, now_day)
    tod_hint = ""
    if re.search(r"\bsang\b", tail):
        tod_hint = "sang"
    elif re.search(r"\bchieu\b", tail):
        tod_hint = "chieu"
    elif re.search(r"\btoi\b|\bkhuya\b", tail):
        tod_hint = "toi"
    elif re.search(r"\btrua\b", tail):
        tod_hint = "trua"
    dl_time: Optional[str] = None
    m_clk = re.search(
        r"(\d{1,2})\s*(?::|h|gio)\s*(\d{1,2}|ruoi)?\s*(am|pm)?\s*(sang|trua|chieu|toi|dem)?",
        tail,
    )
    if m_clk:
        dl_time = _parse_clock_token(m_clk.group(1), m_clk.group(2), m_clk.group(3), m_clk.group(4) or tod_hint)
    elif tod_hint == "sang":
        dl_time = "11:30"
    elif tod_hint == "chieu":
        dl_time = "17:30"
    elif tod_hint == "toi":
        dl_time = "22:00"
    return dl_day, dl_time or "23:59"


def _extract_missing_batch_specs(
    raw_prompt: str,
    existing_specs: Sequence[BrainTaskSpec],
    now_day: str,
    this_week_framed: bool,
    extra_known_titles: Sequence[str] = (),
) -> List[BrainTaskSpec]:
    clauses = _split_raw_batch_clauses(raw_prompt)
    if len(clauses) < 2:
        return []
    recovered: List[BrainTaskSpec] = []
    known_titles = [str(getattr(s, "title", "") or "") for s in existing_specs] + [
        str(t or "") for t in (extra_known_titles or ()) if t
    ]
    for cl in clauses:
        cl_norm = _strip_accents(cl).lower()
        if extra_known_titles and re.search(
            r"\b(?:thoi\s*quen|duy\s+tri|\d+\s*buoi\s*(?:/|moi|mot|1)?\s*tuan)\b",
            cl_norm,
        ):
            continue
        dur_min, cand_title = _extract_clause_duration_and_title(cl)
        if dur_min is None or len(cand_title) < 3:
            continue
        if any(
            _names_match_loosely(cand_title, kt)
            or _names_match_loosely(cl, kt)
            or _find_matching_batch_clause([cl], kt) is not None
            or (
                len(_subject_tokens(cand_title) & _subject_tokens(kt))
                >= max(1, min(len(_subject_tokens(cand_title)), len(_subject_tokens(kt))))
            )
            for kt in known_titles
            if kt
        ):
            continue
        dl_day, dl_time = _extract_clause_deadline_fields(cl, now_day)
        if dl_day is None and this_week_framed:
            dl_day = "Sunday"
            dl_time = dl_time or "23:59"
        recovered.append(
            BrainTaskSpec(
                title=cand_title,
                duration_min=dur_min,
                deadline_day=dl_day,
                deadline_time=dl_time or "23:59",
            )
        )
        known_titles.append(cand_title)
    return recovered


def _chips_to_dicts(plan: ChatBrainPlan) -> List[Dict[str, str]]:
    return [
        {"label": ch.label, "prompt": ch.prompt}
        for ch in (plan.quick_chips or [])
        if ch.label and ch.prompt
    ]


_DURATION_H_TOKEN_RES = (
    re.compile(r"\b\d{1,2}\s*h\s*[0-5]\d\s*(?:phut|p|mins?|minutes?)\b", re.IGNORECASE),
    re.compile(
        r"\b(?:khoang|tam|chung|mat|keo\s*dai|trong|moi\s*buoi|moi\s*lan|"
        r"thoi\s*gian(?:\s*la)?|thoi\s*luong(?:\s*la)?)\s+\d{1,2}\s*h\s*[0-5]\d\b",
        re.IGNORECASE,
    ),
)


def _strip_duration_h_tokens(norm: str) -> str:
    """Remove `<X>h<Y>` duration phrases (e.g. '1h30 phút', 'khoảng 1h30') before clock-time detection."""
    cleaned = norm
    for rx in _DURATION_H_TOKEN_RES:
        cleaned = rx.sub(" ", cleaned)
    return cleaned


def _prompt_has_explicit_clock_token(raw_prompt: str) -> bool:
    norm = _strip_accents(raw_prompt or "").lower().strip()
    if not norm:
        return False
    cleaned = _strip_duration_h_tokens(norm)
    if _EXPLICIT_CLOCK_RE.search(cleaned):
        return True
    s_t, e_t = _extract_time_range(cleaned)
    return bool(s_t and e_t)


def _strip_hallucinated_explicit_times(
    raw_prompt: str,
    start_time: Optional[str],
    end_time: Optional[str],
    pending_draft: Optional[Dict[str, Any]] = None,
) -> Tuple[Optional[str], Optional[str]]:
    """
    DEF-1: When user prompt does NOT specify explicit clock times, discard any AI-invented
    `start_time`/`end_time` so the deterministic solver selects slots with P1/P2/P3.
    Empty `raw_prompt` (direct unit test invocation) is left untouched.
    """
    if not str(raw_prompt or "").strip():
        return start_time, end_time
    if _prompt_has_explicit_clock_token(raw_prompt):
        return start_time, end_time
    if isinstance(pending_draft, dict):
        part = pending_draft.get("partial_task") or pending_draft
        if isinstance(part, dict) and (part.get("start_time") or part.get("end_time")):
            return start_time, end_time
    return None, None


def _build_grid_with_pins(
    profile: CommitmentsProfile,
    pinned_raw: List[Dict[str, Any]],
    *,
    horizon_days: int = 7,
    exclude_task_id: Optional[str] = None,
    blocks_raw: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[TimeGridManager, Dict[int, str], int]:
    """Initialize `TimeGridManager` with H2 SLEEP, H1 fixed_events, H3 PINNED, and optional busy blocks."""
    eff_days = min(14, max(7, int(horizon_days or getattr(profile, "horizon_days", 7) or 7)))
    gm = TimeGridManager(total_slots=eff_days * SLOTS_PER_DAY)
    gm.initialize_from_profile(profile)
    reason_by_slot: Dict[int, str] = {}

    sleep = profile.sleep_schedule
    sleep_desc = f"giờ ngủ ({sleep.daily_start_time}–{sleep.daily_end_time})"

    # Map fixed events cleanly for human-readable conflict messages
    ev_by_id = {ev.event_id: ev for ev in (profile.fixed_events or [])}
    for idx, state in enumerate(gm.grid):
        if state == gm.STATE_SLEEP:
            reason_by_slot[idx] = sleep_desc
        elif state == gm.STATE_WAKE_BUFFER:
            reason_by_slot[idx] = gm.labels[idx] or "15 phút nghỉ sau khi thức dậy"
        elif state.startswith(f"{gm.STATE_OCCUPIED}:"):
            eid = state.split(":", 1)[1]
            ev = ev_by_id.get(eid)
            if ev is not None:
                cat_vi = _FIXED_CAT_VI.get(str(ev.category or "").upper(), "lịch cố định")
                reason_by_slot[idx] = f'{cat_vi} "{ev.title}" ({ev.start_time}–{ev.end_time})'
            else:
                reason_by_slot[idx] = f"lịch cố định ({gm.labels[idx] or eid})"

    from smartschedule.core.utils import slot_to_day_time

    for pb in pinned_raw or []:
        if not isinstance(pb, dict):
            continue
        if exclude_task_id and str(pb.get("task_id") or "") == str(exclude_task_id):
            continue
        day_s = str(pb.get("day") or "").strip()
        st_s = str(pb.get("start_time") or "").strip()
        en_s = str(pb.get("end_time") or "").strip()
        if (not day_s or not st_s or not en_s) and pb.get("start_slot") is not None and pb.get("end_slot") is not None:
            try:
                day_s, st_s = slot_to_day_time(int(pb["start_slot"]), is_end_time=False)
                _, en_s = slot_to_day_time(int(pb["end_slot"]), is_end_time=True)
            except Exception:
                pass
        if not (day_s and st_s and en_s):
            continue
        try:
            d_idx = parse_day_to_index(day_s)
            s_off = parse_time_to_slot_offset(st_s, is_end_or_deadline=False)
            e_off = parse_time_to_slot_offset(en_s, is_end_or_deadline=True)
        except Exception:
            continue
        if 0 <= d_idx < eff_days and e_off > s_off:
            pin_title = str(pb.get("title") or pb.get("task_id") or "lịch đã ghim")
            pin_desc = f'khối lịch đang highlight/ghim "{pin_title}" ({st_s}–{en_s})'
            base = d_idx * SLOTS_PER_DAY
            for idx in range(base + s_off, min(gm.total_slots, base + e_off)):
                if gm.grid[idx] == gm.STATE_FREE:
                    gm.grid[idx] = f"{gm.STATE_BLOCK}:PINNED_{pb.get('task_id') or 'PIN'}"
                    reason_by_slot[idx] = pin_desc

    for blk in blocks_raw or []:
        if not isinstance(blk, dict):
            continue
        if exclude_task_id and str(blk.get("task_id") or "") == str(exclude_task_id):
            continue
        day_s = str(blk.get("day") or "").strip()
        st_s = str(blk.get("start_time") or "").strip()
        en_s = str(blk.get("end_time") or "").strip()
        if not (day_s and st_s and en_s):
            continue
        try:
            d_idx = parse_day_to_index(day_s)
            s_off = parse_time_to_slot_offset(st_s, is_end_or_deadline=False)
            e_off = parse_time_to_slot_offset(en_s, is_end_or_deadline=True)
        except Exception:
            continue
        if 0 <= d_idx < eff_days and e_off > s_off:
            base = d_idx * SLOTS_PER_DAY
            for idx in range(base + s_off, min(gm.total_slots, base + e_off)):
                if gm.grid[idx] == gm.STATE_FREE:
                    gm.grid[idx] = f"{gm.STATE_BLOCK}:{blk.get('task_id') or 'BLK'}"
                    reason_by_slot[idx] = f'việc "{blk.get("title") or blk.get("task_id")}" ({st_s}–{en_s})'

    now_slot = BaseScheduler.resolve_now_slot(profile)
    return gm, reason_by_slot, now_slot


def find_free_slot_chips(
    gm: TimeGridManager,
    now_slot: int,
    preferred_day_indices: List[int],
    duration_min: int,
    *,
    prompt_prefix: str = "",
    max_chips: int = 3,
) -> List[Dict[str, str]]:
    """Suggest real conflict-free intervals (`>= duration_min` and `>= now_slot`) from `TimeGridManager`."""
    need_slots = max(1, (max(15, int(duration_min or 60)) + 14) // 15)
    num_days = gm.total_slots // SLOTS_PER_DAY
    ordered_days = [d for d in preferred_day_indices if 0 <= d < num_days]
    for d in range(num_days):
        if d not in ordered_days:
            ordered_days.append(d)

    chips: List[Dict[str, str]] = []
    for d_idx in ordered_days:
        if len(chips) >= max_chips:
            break
        wd = WEEKDAYS[d_idx % 7]
        day_label = wd if d_idx < 7 else f"Next {wd}"
        day_vi = _WEEKDAY_VI_MAP.get(day_label, day_label)
        base = d_idx * SLOTS_PER_DAY
        s = 0
        while s <= SLOTS_PER_DAY - need_slots and len(chips) < max_chips:
            abs_s = base + s
            if abs_s >= now_slot and gm.is_range_free(abs_s, need_slots, max_slot=base + SLOTS_PER_DAY):
                st_str = _slot_offset_to_hhmm(s)
                en_str = _slot_offset_to_hhmm(s + need_slots)
                label = f"🟢 {day_vi} {st_str}–{en_str}"
                cmd = f"{prompt_prefix}{day_vi} từ {st_str} đến {en_str}".strip()
                chips.append({"label": label, "prompt": cmd})
                s += max(need_slots + 2, 8)
            else:
                s += 1
    return chips


def sanitize_ai_quick_chips(
    chips: List[Dict[str, str]],
    profile: CommitmentsProfile,
    pinned_raw: List[Dict[str, Any]],
    *,
    now_day: str,
    blocks_raw: Optional[List[Dict[str, Any]]] = None,
    min_dur_min: int = 60,
) -> List[Dict[str, str]]:
    """
    DEF-4: Filter AI `quick_chips` that reference sleep (`H2`), fixed commitments (`H1`),
    pinned/scheduled busy slots, or past clock times relative to `now`, replacing dropped
    time chips with verified free windows from `TimeGridManager`.
    """
    if not chips:
        return []
    horizon_days = max(7, int(getattr(profile, "horizon_days", 7) or 7))
    gm, _, now_slot = _build_grid_with_pins(
        profile,
        pinned_raw,
        horizon_days=horizon_days,
        blocks_raw=blocks_raw,
    )

    kept: List[Dict[str, str]] = []
    dropped_time_chip = False
    for ch in chips:
        label = str(ch.get("label") or "").strip()
        prompt_txt = str(ch.get("prompt") or "").strip()
        if not label or not prompt_txt:
            continue
        combined = f"{label} {prompt_txt}"
        norm = _strip_accents(combined).lower()
        s_t, e_t = _extract_time_range(norm)
        single_m = None if (s_t and e_t) else _CHIP_CLOCK_RE.search(norm)

        if not (s_t and e_t) and single_m is None:
            kept.append({"label": label, "prompt": prompt_txt})
            continue

        day_tok = _resolve_day_token(combined, now_day) or now_day
        try:
            d_idx = parse_day_to_index(day_tok)
        except Exception:
            d_idx = parse_day_to_index(now_day) if now_day in WEEKDAYS else 0
        if d_idx >= horizon_days:
            d_idx = d_idx % 7

        if s_t and e_t:
            try:
                s_off = parse_time_to_slot_offset(s_t, is_end_or_deadline=False)
                e_off = parse_time_to_slot_offset(e_t, is_end_or_deadline=True)
            except Exception:
                dropped_time_chip = True
                continue
        else:
            hh = int(single_m.group(1) or single_m.group(3) or 0)
            mm = int(single_m.group(2) or single_m.group(4) or 0)
            s_off = (hh * 60 + mm) // 15
            e_off = min(SLOTS_PER_DAY, s_off + max(2, (min_dur_min + 14) // 15))

        abs_s = d_idx * SLOTS_PER_DAY + s_off
        need = max(1, e_off - s_off)
        if abs_s < now_slot or not gm.is_range_free(abs_s, need, max_slot=(d_idx + 1) * SLOTS_PER_DAY):
            dropped_time_chip = True
            continue
        kept.append({"label": label, "prompt": prompt_txt})

    if dropped_time_chip and len(kept) < 2:
        now_idx = parse_day_to_index(now_day) if now_day in WEEKDAYS else 0
        replacements = find_free_slot_chips(
            gm,
            now_slot,
            [now_idx, (now_idx + 1) % 7],
            min_dur_min,
            max_chips=max(1, 2 - len(kept)),
        )
        # Tier 2 fallback: if truly empty slots are scarce, allow slots touching movable unhighlighted blocks
        if len(kept) + len(replacements) < 2 and blocks_raw:
            gm_pins, _, _ = _build_grid_with_pins(
                profile,
                pinned_raw,
                horizon_days=horizon_days,
                blocks_raw=None,
            )
            seen_tier1 = {c["prompt"] for c in replacements}
            tier2 = find_free_slot_chips(
                gm_pins,
                now_slot,
                [now_idx, (now_idx + 1) % 7],
                min_dur_min,
                max_chips=max(1, 2 - len(kept) - len(replacements)),
            )
            replacements.extend(c for c in tier2 if c["prompt"] not in seen_tier1)
        seen_prompts = {c["prompt"] for c in kept}
        for rep in replacements:
            if rep["prompt"] not in seen_prompts:
                kept.append(rep)
                seen_prompts.add(rep["prompt"])
    return kept


_SUGGESTION_CUE_RE = re.compile(
    # accent-folded cues; avoid ambiguous folds ("thu" = thứ/thử, "trong" = trong/trống, "hay" = hay/hãy)
    r"\b(?:co\s*the|nen|goi\s*y|de\s*xuat|ranh|xep|doi\s*(?:sang|qua|lich|gio)|chuyen\s*(?:sang|qua)|"
    r"(?:khung|gio|thoi\s*gian|khoang|slot|con)\s*trong|hay\s*(?:xep|danh|chon|thu|dat|hoc|lam)|"
    r"phu\s*hop|toi\s*uu|ly\s*tuong|tranh\s*thu|danh\s*(?:ra|thoi\s*gian)|suggest|recommend|free|available)\b",
    re.IGNORECASE,
)
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?…])\s+|\n+")
_FRAGMENT_SPLIT_RE = re.compile(
    r"\s*(?:,|;|\||\bhoặc\b|\bhoac\b|\bhay\b|\bcòn\b|\bcon\b|\bso\s+với\b|\bso\s+voi\b|\bvs\.?\b|\bor\b|\bvà\b|\bva\b)\s*",
    re.IGNORECASE,
)


def _range_restates_one_item(gm: TimeGridManager, abs_start: int, abs_end: int) -> bool:
    """True when `[abs_start, abs_end)` is exactly one existing item (block/fixed event), i.e. a restatement."""
    if abs_end <= abs_start:
        return False
    tag = gm.grid[abs_start]
    if tag == gm.STATE_FREE or tag == gm.STATE_SLEEP or tag == gm.STATE_WAKE_BUFFER or tag.startswith(gm.STATE_REST):
        return False
    if any(gm.grid[s] != tag for s in range(abs_start, abs_end)):
        return False
    before_differs = abs_start == 0 or gm.grid[abs_start - 1] != tag
    after_differs = abs_end >= gm.total_slots or gm.grid[abs_end] != tag
    return before_differs and after_differs


def guard_advisory_reply_times(
    reply_vi: str,
    profile: CommitmentsProfile,
    pinned_raw: List[Dict[str, Any]],
    *,
    now_day: str,
    blocks_raw: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[str, List[Dict[str, str]]]:
    """
    DEF-5: AI advisory text (QUERY_OR_CHAT / ASK_CLARIFICATION) is shown without going through the
    solver, so it must not *recommend* a time range that overlaps sleep (H2), meals/classes (H1),
    pinned or already scheduled blocks (H3), or that already lies in the past.

    Only sentences carrying a suggestion cue ("có thể", "nên", "rảnh", "gợi ý", ...) are checked, so
    plain descriptions of the real schedule ("bạn có lớp 09:00–11:00") are kept. Offending sentences
    are removed and replaced by a deterministic note listing verified FREE windows.
    Returns `(reply_vi, replacement_chips)`.
    """
    txt = str(reply_vi or "")
    if not txt.strip():
        return txt, []
    horizon_days = max(7, int(getattr(profile, "horizon_days", 7) or 7))
    gm = None
    reasons: Dict[int, str] = {}
    now_slot = 0
    kept_sentences: List[str] = []
    dropped: List[Tuple[str, str, str, int, int]] = []  # (range_txt, reason, day_label, d_idx, dur_min)

    for sentence in _SENTENCE_SPLIT_RE.split(txt):
        if not sentence.strip():
            continue
        norm_sent = _strip_accents(sentence).lower()
        if not _SUGGESTION_CUE_RE.search(norm_sent):
            kept_sentences.append(sentence)
            continue
        bad_here: Optional[Tuple[str, str, str, int, int]] = None
        sent_day_tok = _resolve_day_token(sentence, now_day) or now_day
        last_frag_day: Optional[str] = None
        for frag in _FRAGMENT_SPLIT_RE.split(norm_sent):
            frag_day_tok = _resolve_day_token(frag, now_day)
            if frag_day_tok:
                last_frag_day = frag_day_tok
            day_tok = frag_day_tok or last_frag_day or sent_day_tok
            s_t, e_t = _extract_time_range(frag)
            if not (s_t and e_t):
                continue
            if gm is None:
                gm, reasons, now_slot = _build_grid_with_pins(
                    profile, pinned_raw, horizon_days=horizon_days, blocks_raw=blocks_raw
                )
            try:
                d_idx = parse_day_to_index(day_tok)
                s_off = parse_time_to_slot_offset(s_t, is_end_or_deadline=False)
                e_off = parse_time_to_slot_offset(e_t, is_end_or_deadline=True)
            except Exception:
                continue
            if d_idx >= horizon_days or e_off <= s_off:
                continue
            base = d_idx * SLOTS_PER_DAY
            reason: Optional[str] = None
            if base + s_off < now_slot:
                reason = "thời điểm đã qua"
            elif not _range_restates_one_item(gm, base + s_off, base + e_off):
                for abs_s in range(base + s_off, base + e_off):
                    if gm.grid[abs_s] != gm.STATE_FREE and not gm.grid[abs_s].startswith(gm.STATE_REST):
                        reason = reasons.get(abs_s) or "lịch đã có"
                        break
            if reason:
                bad_here = (f"{s_t}–{e_t}", reason, day_tok, d_idx, max(15, (e_off - s_off) * 15))
                break
        if bad_here:
            dropped.append(bad_here)
        else:
            kept_sentences.append(sentence)

    if not dropped:
        return txt, []

    rng_txt, reason, day_lbl, d_idx, dur_min = dropped[0]
    now_idx = parse_day_to_index(now_day) if now_day in WEEKDAYS else 0
    chips = find_free_slot_chips(gm, now_slot, [d_idx, now_idx], dur_min, max_chips=2)
    if len(chips) < 2 and blocks_raw:
        gm_pins, _, _ = _build_grid_with_pins(profile, pinned_raw, horizon_days=horizon_days, blocks_raw=None)
        seen_c = {c["prompt"] for c in chips}
        tier2_c = find_free_slot_chips(gm_pins, now_slot, [d_idx, now_idx], dur_min, max_chips=2 - len(chips))
        chips.extend(c for c in tier2_c if c["prompt"] not in seen_c)
    day_vi = _WEEKDAY_VI_MAP.get(day_lbl, day_lbl)
    note = f"⚠️ Mình bỏ gợi ý **{rng_txt} ({day_vi})** vì trùng **{reason}** (không xếp đè giờ ngủ, bữa ăn, lịch cố định hay việc đã xếp)."
    if chips:
        note += " Khung trống thực tế: " + ", ".join(c["label"].replace("🟢 ", "") for c in chips) + "."
    body = " ".join(s.strip() for s in kept_sentences if s.strip())
    return (f"{body} {note}".strip() if body else note), chips


def validate_fixed_interval_against_definition(
    *,
    title: str,
    days_to_check: List[str],
    start_time: str,
    end_time: str,
    duration_min: int,
    profile: CommitmentsProfile,
    pinned_raw: List[Dict[str, Any]],
    now_day: str,
    intent: str,
    t0: float,
    meta: Optional[Dict[str, Any]],
    exclude_task_id: Optional[str] = None,
    pending_draft: Optional[Dict[str, Any]] = None,
    prompt_prefix: str = "",
    blocks_raw: Optional[List[Dict[str, Any]]] = None,
    tasks_raw: Optional[List[Dict[str, Any]]] = None,
    allow_wake_buffer: bool = False,
) -> Optional[Dict[str, Any]]:
    """
    DEF-2: Strictly prevent explicit fixed intervals or fixed recurring events from overlapping
    SLEEP (`H2`), MEAL/ACADEMIC_CLASS/OCCUPIED (`H1`), or PINNED blocks (`H3`).
    Study tasks are also prevented from overlapping `WAKE_BUFFER` (15m after waking up),
    whereas recurring fixed commitments / official classes (`ADD_RECURRING` / `FIXED_EVENT`) are allowed.
    When overlapping only UNHIGHLIGHTED blocks, verify whether rearranging unhighlighted blocks
    keeps them feasible before ever reporting a conflict.
    """
    eff_days = 14 if (any(d.startswith("Next ") for d in days_to_check) or int(getattr(profile, "horizon_days", 7) or 7) >= 14) else 7
    gm, reason_by_slot, now_slot = _build_grid_with_pins(
        profile,
        pinned_raw,
        horizon_days=eff_days,
        exclude_task_id=exclude_task_id,
    )
    try:
        s_off = parse_time_to_slot_offset(start_time, is_end_or_deadline=False)
        e_off = parse_time_to_slot_offset(end_time, is_end_or_deadline=True)
    except Exception:
        return None
    if e_off == s_off:
        return None

    is_fixed_commitment = (
        allow_wake_buffer
        or str(intent or "").upper() == "ADD_RECURRING"
        or (isinstance(pending_draft, dict) and pending_draft.get("target_kind") == "FIXED_EVENT")
    )
    conflict_day_idx: Optional[int] = None
    conflict_day_label: Optional[str] = None
    conflict_reason: Optional[str] = None
    req_slot_ranges: List[Tuple[str, int, List[range]]] = []

    for day_lbl in days_to_check:
        try:
            d_idx = parse_day_to_index(day_lbl)
        except Exception:
            continue
        if d_idx >= eff_days:
            continue
        base = d_idx * SLOTS_PER_DAY
        if e_off > s_off:
            slot_ranges = [range(base + s_off, base + e_off)]
        else:
            # Overnight fixed interval: rest of d_idx + early morning of next day (H2 SLEEP check)
            next_base = (d_idx + 1) * SLOTS_PER_DAY
            slot_ranges = [range(base + s_off, base + SLOTS_PER_DAY)]
            if next_base < gm.total_slots:
                slot_ranges.append(range(next_base, min(gm.total_slots, next_base + e_off)))
        req_slot_ranges.append((day_lbl, d_idx, slot_ranges))
        for s_rng in slot_ranges:
            for abs_s in s_rng:
                cell_st = gm.grid[abs_s]
                if cell_st == gm.STATE_WAKE_BUFFER and is_fixed_commitment:
                    continue
                if cell_st != gm.STATE_FREE:
                    conflict_day_idx = d_idx
                    conflict_day_label = day_lbl
                    conflict_reason = reason_by_slot.get(abs_s) or "lịch cố định, giờ ngủ hoặc 15 phút nghỉ sau khi thức dậy"
                    break
            if conflict_reason:
                break
        if conflict_reason:
            break

    # Tier 2 check: if free of Sleep/Fixed/PINNED, check if overlapping unhighlighted blocks can relocate
    if not conflict_reason and blocks_raw and tasks_raw and e_off > s_off:
        pinned_bids = {str(pb.get("block_id") or "") for pb in (pinned_raw or []) if isinstance(pb, dict) and pb.get("block_id")}
        pinned_tids = {str(pb.get("task_id") or "") for pb in (pinned_raw or []) if isinstance(pb, dict) and pb.get("task_id")}
        overlapped_unhi_tids: set[str] = set()
        placed_unhi_tids: set[str] = set()
        overlapped_titles: Dict[str, str] = {}
        overlapped_day_meta: Optional[Tuple[int, str]] = None
        for blk in blocks_raw:
            if not isinstance(blk, dict):
                continue
            bid = str(blk.get("block_id") or "")
            tid = str(blk.get("task_id") or "")
            if not tid or (exclude_task_id and tid == str(exclude_task_id)):
                continue
            if bid in pinned_bids or tid in pinned_tids or str(blk.get("state") or "").upper() == "PINNED":
                continue
            placed_unhi_tids.add(tid)
            overlapped_titles.setdefault(tid, str(blk.get("title") or tid))
            b_s = blk.get("start_slot")
            b_e = blk.get("end_slot")
            if b_s is None or b_e is None:
                continue
            b_s_int, b_e_int = int(b_s), int(b_e)
            for day_lbl, d_idx, slot_ranges in req_slot_ranges:
                for s_rng in slot_ranges:
                    if b_e_int > s_rng.start and b_s_int < s_rng.stop:
                        overlapped_unhi_tids.add(tid)
                        overlapped_titles[tid] = str(blk.get("title") or tid)
                        if overlapped_day_meta is None:
                            overlapped_day_meta = (d_idx, day_lbl)

        if overlapped_unhi_tids:
            try:
                from smartschedule.core.controller import ScheduleController

                test_prof = profile.model_copy(deep=True)
                for idx_d, d_lbl in enumerate(days_to_check):
                    test_prof.fixed_events.append(
                        FixedEvent(
                            event_id=f"_DEF2_PROBE_{idx_d}",
                            title=title,
                            day_of_week=d_lbl,
                            start_time=start_time,
                            end_time=end_time,
                            category="DISRUPTION",
                        )
                    )
                task_models: List[Task] = []
                for tr in tasks_raw:
                    if not isinstance(tr, dict):
                        continue
                    if exclude_task_id and str(tr.get("task_id") or "") == str(exclude_task_id):
                        continue
                    task_models.append(Task.model_validate(tr))
                pin_models: List[ScheduleBlock] = []
                for pb in pinned_raw or []:
                    if not isinstance(pb, dict):
                        continue
                    if exclude_task_id and str(pb.get("task_id") or "") == str(exclude_task_id):
                        continue
                    pin_models.append(ScheduleBlock.model_validate(pb))
                test_out, _, _ = ScheduleController.solve_adaptive(
                    profile=test_prof,
                    tasks=task_models,
                    algorithm="SCORED_GREEDY",
                    pinned_blocks=pin_models,
                )
                unplaced_after = {
                    str(u.get("task_id") or "")
                    for u in (test_out.unplaced_tasks or [])
                    if isinstance(u, dict) and u.get("task_id")
                }
                stuck_overlapped = sorted((overlapped_unhi_tids | placed_unhi_tids) & unplaced_after)
                if stuck_overlapped:
                    stuck_names = ", ".join(overlapped_titles.get(tid, tid) for tid in stuck_overlapped[:2])
                    if overlapped_day_meta:
                        conflict_day_idx, conflict_day_label = overlapped_day_meta
                    conflict_reason = (
                        f"các ô chưa khóa ({stuck_names}) và đã thử dời những ô chưa khóa khác nhưng không còn giờ trống hợp lệ trước hạn"
                    )
            except Exception:
                pass

    if not conflict_reason:
        return None

    now_idx = parse_day_to_index(now_day) if now_day in WEEKDAYS else 0
    pref_days = [conflict_day_idx] if conflict_day_idx is not None else [now_idx]
    if (now_idx + 1) < eff_days and (now_idx + 1) not in pref_days:
        pref_days.append(now_idx + 1)

    gm_empty, _, _ = _build_grid_with_pins(
        profile,
        pinned_raw,
        horizon_days=eff_days,
        exclude_task_id=exclude_task_id,
        blocks_raw=blocks_raw,
    )
    safe_chips = find_free_slot_chips(
        gm_empty,
        now_slot,
        pref_days,
        duration_min,
        prompt_prefix=prompt_prefix,
        max_chips=3,
    )
    if len(safe_chips) < 3 and blocks_raw:
        seen_c = {c["prompt"] for c in safe_chips}
        tier2_chips = find_free_slot_chips(
            gm,
            now_slot,
            pref_days,
            duration_min,
            prompt_prefix=prompt_prefix,
            max_chips=3 - len(safe_chips),
        )
        safe_chips.extend(c for c in tier2_chips if c["prompt"] not in seen_c)
    if "bữa ăn" in str(conflict_reason or "").lower() and len(safe_chips) < 4:
        meal_chip_prompt = f"Dời bữa ăn bị trùng sang khung khác để xếp {title} ({start_time}–{end_time})"
        if not any(isinstance(c, dict) and c.get("prompt") == meal_chip_prompt for c in safe_chips):
            safe_chips.append(
                {
                    "label": f"🍽️ Dời bữa ăn để xếp {title}",
                    "prompt": meal_chip_prompt,
                }
            )
    for ch in safe_chips:
        if isinstance(ch, dict):
            ch["is_conflict_fix"] = True
    day_vi = _WEEKDAY_VI_MAP.get(conflict_day_label or now_day, conflict_day_label or now_day)
    reply_vi = (
        f"Không thể xếp **{title}** vào **{start_time}–{end_time} ({day_vi})** vì trùng với **{conflict_reason}**. "
        "Bạn chọn khung giờ khác bên dưới nhé:"
    )
    out = _non_applied(
        status="NEEDS_CLARIFICATION",
        intent=intent,
        reply_vi=reply_vi,
        profile=profile,
        tasks_raw=[],
        pinned_raw=pinned_raw,
        t0=t0,
        pending_draft=pending_draft,
        missing_fields=["time_range"],
        quick_chips=safe_chips,
        meta=meta,
        plan_summary_vi=f"Chặn DEF-2 do trùng {conflict_reason}.",
    )
    out["conflict"] = "DEFINITION_OVERLAP"
    out["conflict_detail"] = {
        "title": title,
        "start_time": start_time,
        "end_time": end_time,
        "day_vi": day_vi,
        "reason": conflict_reason,
    }
    return out


def apply_avoid_windows_safely(
    *,
    avoid_wins: List[str],
    pref_win: Optional[str],
    target_day: str,
    sa_day_norm: Optional[str],
    sa_time: Optional[str],
    dl_time: str,
    duration_min: int,
    cognitive_load: int,
    profile: CommitmentsProfile,
    pinned_raw: List[Dict[str, Any]],
    now_day: str,
) -> Tuple[Optional[str], Optional[str], str, Optional[str]]:
    """
    Enforce `avoid_windows` (`Chốt 4`, `Lỗi 2`) without breaking multi-day spans or causing infeasible H4 deadlocks.
    Returns `(pref_window, start_after_day, dl_time, start_after_time)`.
    """
    eff_avoid = [str(w).upper() for w in (avoid_wins or []) if str(w).upper() in ("MORNING", "AFTERNOON", "EVENING")]
    if not eff_avoid:
        return pref_win, sa_day_norm, dl_time, sa_time

    clean_pref = pref_win if (pref_win and pref_win not in eff_avoid) else "ANYTIME"
    est_planned_min = max(15, round_up_to_15(int(round(duration_min * (1.2 if cognitive_load >= 3 else 1.0)))))

    eff_sa_day = sa_day_norm or now_day
    is_single_day = eff_sa_day == target_day
    ep = profile.get_energy_profile()
    band_scores = {"MORNING": ep.morning_level, "AFTERNOON": ep.afternoon_level, "EVENING": ep.evening_level}

    horizon_days = 14 if target_day.startswith("Next ") else max(7, int(getattr(profile, "horizon_days", 7) or 7))
    gm, _, now_slot = _build_grid_with_pins(profile, pinned_raw, horizon_days=horizon_days)

    def _free_slots_in_span(day_lbl: str, start_hhmm: str, end_hhmm: str) -> int:
        try:
            d_i = parse_day_to_index(day_lbl)
            s_o = parse_time_to_slot_offset(start_hhmm, is_end_or_deadline=False)
            e_o = parse_time_to_slot_offset(end_hhmm, is_end_or_deadline=True)
        except Exception:
            return 0
        if d_i < 0 or d_i >= horizon_days or e_o <= s_o:
            return 0
        base = d_i * SLOTS_PER_DAY
        cnt = 0
        for idx in range(base + s_o, base + e_o):
            if idx >= now_slot and gm.grid[idx] == gm.STATE_FREE:
                cnt += 1
        return cnt

    need_slots = max(1, (est_planned_min + 14) // 15)

    if not is_single_day:
        # Multi-day task: never narrow start_after to deadline day; pick highest-energy safe window
        if clean_pref in (None, "ANYTIME"):
            allowed = [w for w in ("MORNING", "AFTERNOON", "EVENING") if w not in eff_avoid]
            if allowed:
                clean_pref = max(allowed, key=lambda w: band_scores.get(w, 1))
        return clean_pref, sa_day_norm, dl_time, sa_time

    # Single-day bounds analysis
    cand_sa = sa_time or "06:30"
    cand_dl = dl_time or "23:59"
    try:
        now_dt = parse_iso_datetime(profile.now or "2026-11-02T08:00:00+07:00")
        now_min = now_dt.hour * 60 + now_dt.minute
    except Exception:
        now_min = 0

    def _can_use_span(s_h: str, e_h: str) -> bool:
        s_m, e_m = _hhmm_to_min(s_h), _hhmm_to_min(e_h)
        if e_m - s_m < est_planned_min:
            return False
        if target_day == now_day and e_m < now_min + est_planned_min:
            return False
        return _free_slots_in_span(target_day, s_h, e_h) >= need_slots

    set_sa_day = sa_day_norm
    set_sa_time = sa_time
    set_dl_time = dl_time

    if "MORNING" in eff_avoid and "AFTERNOON" not in eff_avoid:
        min_sa = "12:00" if _hhmm_to_min(cand_sa) < _hhmm_to_min("12:00") else cand_sa
        if _can_use_span(min_sa, cand_dl):
            set_sa_day = target_day
            set_sa_time = min_sa
    elif "MORNING" in eff_avoid and "AFTERNOON" in eff_avoid:
        min_sa = "18:00" if _hhmm_to_min(cand_sa) < _hhmm_to_min("18:00") else cand_sa
        if _can_use_span(min_sa, cand_dl):
            set_sa_day = target_day
            set_sa_time = min_sa

    if "EVENING" in eff_avoid and "AFTERNOON" not in eff_avoid:
        max_dl = "18:00" if _hhmm_to_min(cand_dl) > _hhmm_to_min("18:00") else cand_dl
        cur_sa = set_sa_time or cand_sa
        if _can_use_span(cur_sa, max_dl):
            set_dl_time = max_dl
    elif "EVENING" in eff_avoid and "AFTERNOON" in eff_avoid:
        max_dl = "12:00" if _hhmm_to_min(cand_dl) > _hhmm_to_min("12:00") else cand_dl
        cur_sa = set_sa_time or cand_sa
        if _can_use_span(cur_sa, max_dl):
            set_dl_time = max_dl

    if eff_avoid == ["AFTERNOON"]:
        morn_free = _free_slots_in_span(target_day, cand_sa, "12:00")
        eve_dl = cand_dl if _hhmm_to_min(cand_dl) <= _hhmm_to_min("23:30") else "23:30"
        eve_free = _free_slots_in_span(target_day, "18:00", eve_dl)
        morn_ok = morn_free >= need_slots and _can_use_span(cand_sa, "12:00")
        eve_ok = eve_free >= need_slots and _can_use_span("18:00", eve_dl)
        if morn_ok and eve_ok:
            clean_pref = "MORNING" if band_scores["MORNING"] >= band_scores["EVENING"] else "EVENING"
        elif eve_ok:
            clean_pref = "EVENING"
            if _hhmm_to_min(cand_sa) < _hhmm_to_min("18:00"):
                set_sa_day = target_day
                set_sa_time = "18:00"
        elif morn_ok:
            clean_pref = "MORNING"
            if _hhmm_to_min(cand_dl) > _hhmm_to_min("12:00"):
                set_dl_time = "12:00"

    if clean_pref in (None, "ANYTIME"):
        allowed = [w for w in ("MORNING", "AFTERNOON", "EVENING") if w not in eff_avoid]
        if allowed:
            clean_pref = max(allowed, key=lambda w: band_scores.get(w, 1))

    return clean_pref, set_sa_day, set_dl_time, set_sa_time


def _normalize_fixed_event_days(raw_days_in: Optional[List[str]]) -> Tuple[Any, List[str]]:
    raw_days = [str(d).strip() for d in (raw_days_in or []) if str(d).strip()]
    if not raw_days or any(d.upper() == "ALL" for d in raw_days):
        return "ALL", list(WEEKDAYS)
    valid_days = [w for d in raw_days for w in WEEKDAYS if w.lower() == d.lower()]
    valid_days = list(dict.fromkeys(valid_days))
    if not valid_days or len(valid_days) == 7:
        return "ALL", list(WEEKDAYS)
    if len(valid_days) == 1:
        return valid_days[0], [valid_days[0]]
    return valid_days, list(valid_days)


def _text_has_duration_or_time_range(raw_text: str) -> bool:
    norm = _strip_accents(raw_text).lower().strip()
    if not norm:
        return False
    s_t, e_t = _extract_time_range(norm)
    if s_t and e_t:
        return True
    dur_val, dur_inf = _extract_flexible_duration_min(norm)
    if not dur_inf and dur_val:
        return True
    if any(rx.search(norm) for rx in _DURATION_H_TOKEN_RES):
        return True
    if re.search(r"\b(?:nua\s*(?:tieng|gio)|(?:den|toi|ket\s*thuc|het\s*luc)\s*\d{1,2}(?::\d{2}|h|g)?)\b", norm):
        return True
    return False


def _prompt_has_duration_or_time_range(
    raw_prompt: str,
    pending_draft: Optional[Dict[str, Any]] = None,
    *,
    chat_history: Optional[List[Dict[str, Any]]] = None,
    has_explicit_end_time: bool = False,
) -> bool:
    """DEF-1 check for recurring events: ensure user gave either an explicit range, end clock, or duration."""
    if not str(raw_prompt or "").strip():
        return True
    if isinstance(pending_draft, dict):
        part = pending_draft.get("partial_fixed_event") or pending_draft.get("partial_task") or pending_draft
        if isinstance(part, dict) and (part.get("end_time") or part.get("duration_min")):
            return True
    if _text_has_duration_or_time_range(raw_prompt):
        return True
    if has_explicit_end_time and chat_history:
        norm_cur = _strip_accents(raw_prompt).lower().strip()
        has_new_clock = bool(re.search(r"\b\d{1,2}\s*(?::\d{2}|h\d{0,2}|g\d{0,2})\b", norm_cur))
        if not has_new_clock:
            user_hist = [
                str(m.get("text") or m.get("content") or "")
                for m in list(chat_history)
                if isinstance(m, dict) and str(m.get("role") or "").lower() == "user"
            ]
            for prev_txt in reversed(user_hist[-2:]):
                if _text_has_duration_or_time_range(prev_txt):
                    return True
    return False


def _format_deferred_conflicts_vi(deferred_items: List[Dict[str, Any]]) -> str:
    """Format a concise Vietnamese notice for conflicting items deferred out of a batch."""
    if not deferred_items:
        return ""
    lines = []
    for item in deferred_items:
        title = str(item.get("title") or "Công việc")
        st = str(item.get("start_time") or "")
        en = str(item.get("end_time") or "")
        days_vi = str(item.get("days_vi") or "")
        reason = str(item.get("reason") or "trùng lịch")
        span = f"{st}–{en}" if (st and en) else ""
        where = f"{span} · {days_vi}".strip(" ·")
        loc_part = f" ({where})" if where else ""
        lines.append(f"• **{title}**{loc_part} — trùng **{reason}**")
    return (
        f"⚠️ Chưa xếp được **{len(deferred_items)}** lịch bị trùng (đã đưa vào mục **Chưa xếp được**):\n"
        + "\n".join(lines)
        + "\nBạn có thể đổi giờ cho các lịch này hoặc dời khung giờ bị trùng nhé."
    )


def _build_fixed_event_duration_chips(
    start_time: str,
    days_to_check: List[str],
    profile: CommitmentsProfile,
    pinned_raw: List[Dict[str, Any]],
) -> List[Dict[str, str]]:
    """Build quick duration chips (`60p`, `90p`, `2h`) filtering out intervals that collide with sleep/fixed events."""
    s_min = _hhmm_to_min(start_time)
    eff_days = 14 if (any(d.startswith("Next ") for d in days_to_check) or int(getattr(profile, "horizon_days", 7) or 7) >= 14) else 7
    gm, _, _ = _build_grid_with_pins(profile, pinned_raw, horizon_days=eff_days)
    candidates = [(30, "⏱ 30 phút", "Thời gian là 30 phút"), (60, "⏱ 60 phút", "Thời gian là 60 phút"), (90, "⏱ 90 phút", "Thời gian là 90 phút"), (120, "⏱ 2 tiếng", "Thời gian là 2 tiếng")]
    chips: List[Dict[str, str]] = []
    for dur, label, chip_prompt in candidates:
        e_min = s_min + dur
        if e_min >= 1440:
            continue
        end_hhmm = f"{e_min // 60:02d}:{e_min % 60:02d}"
        try:
            s_off = parse_time_to_slot_offset(start_time, is_end_or_deadline=False)
            e_off = parse_time_to_slot_offset(end_hhmm, is_end_or_deadline=True)
        except Exception:
            continue
        ok = True
        for d_lbl in days_to_check:
            try:
                d_idx = parse_day_to_index(d_lbl)
            except Exception:
                continue
            if 0 <= d_idx < eff_days:
                base = d_idx * SLOTS_PER_DAY
                if any(gm.grid[idx] != gm.STATE_FREE for idx in range(base + s_off, min(gm.total_slots, base + e_off))):
                    ok = False
                    break
        if ok:
            chips.append({"label": label, "prompt": chip_prompt})
    return chips[:3] or [
        {"label": "⏱ 60 phút", "prompt": "Thời gian là 60 phút"},
        {"label": "⏱ 90 phút", "prompt": "Thời gian là 90 phút"},
    ]


def _resolve_target_fixed_event(
    fe_upd: Any,
    fixed_events: List[FixedEvent],
    raw_prompt: str,
    chat_history: Any,
) -> Optional[FixedEvent]:
    if not fixed_events:
        return None
    if getattr(fe_upd, "target_event_id", None):
        by_id = next((ev for ev in fixed_events if ev.event_id == fe_upd.target_event_id), None)
        if by_id is not None:
            return by_id

    for candidate_txt in (getattr(fe_upd, "target_title_hint", None), raw_prompt):
        norm = _strip_accents(str(candidate_txt or "")).lower().strip()
        if len(norm) >= 2:
            exact = [ev for ev in fixed_events if _strip_accents(ev.title).lower().strip() == norm]
            if exact:
                return exact[-1]
            sub = [
                ev
                for ev in fixed_events
                if len(_strip_accents(ev.title).strip()) >= 3
                and (_strip_accents(ev.title).lower() in norm or norm in _strip_accents(ev.title).lower())
            ]
            if sub:
                chat_sub = [ev for ev in sub if str(ev.event_id or "").startswith("FE_CHAT_")]
                return chat_sub[-1] if chat_sub else sub[-1]

    # Recency fallback: check immediately preceding assistant/user turns
    if isinstance(chat_history, list):
        for msg in reversed(chat_history[-2:]):
            if not isinstance(msg, dict):
                continue
            m_norm = _strip_accents(str(msg.get("text") or "")).lower()
            if not m_norm:
                continue
            by_hist_id = [ev for ev in fixed_events if ev.event_id and _strip_accents(ev.event_id).lower() in m_norm]
            if by_hist_id:
                return by_hist_id[-1]
            by_hist_title = [
                ev
                for ev in fixed_events
                if ev.title and len(_strip_accents(ev.title).strip()) >= 3 and _strip_accents(ev.title).lower() in m_norm
            ]
            if by_hist_title:
                chat_hist = [ev for ev in by_hist_title if str(ev.event_id or "").startswith("FE_CHAT_")]
                return chat_hist[-1] if chat_hist else by_hist_title[-1]
    return None


def _non_applied(
    *,
    status: str,
    intent: str,
    reply_vi: str,
    profile: CommitmentsProfile,
    tasks_raw: List[Dict[str, Any]],
    pinned_raw: List[Dict[str, Any]],
    t0: float,
    pending_draft: Optional[Dict[str, Any]] = None,
    missing_fields: Optional[List[str]] = None,
    quick_chips: Optional[List[Dict[str, str]]] = None,
    meta: Optional[Dict[str, Any]] = None,
    plan_summary_vi: str = "",
) -> Dict[str, Any]:
    total_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    thinking = None
    if meta:
        thinking = build_thinking_summary(
            intent=intent,
            context_note_vi=plan_summary_vi or "Phân tích ngữ cảnh hội thoại tự nhiên qua Gemini AI.",
            chosen_solver="SCORED_GREEDY",
            escalated_from_greedy=False,
            exec_ms=0.0,
            peak_match_pct=100.0,
            tasks_placed=len(tasks_raw),
            tasks_total=len(tasks_raw),
            parser_engine_used=meta.get("model_used"),
            parse_ms=meta.get("parse_ms"),
        )
    return {
        "status": status,
        "intent": intent,
        "reply_vi": reply_vi,
        "thinking_summary": thinking,
        "pending_draft": pending_draft,
        "missing_fields": list(missing_fields or []),
        "quick_chips": list(quick_chips or []),
        "post_actions": build_post_actions(),
        "updated_commitments": profile.model_dump(mode="json"),
        "updated_tasks": tasks_raw,
        "updated_pinned_blocks": pinned_raw,
        "execution_time_ms": total_ms,
    }


def _attach_chat_engine(resp: Optional[Dict[str, Any]], meta: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if resp is not None:
        resp.setdefault(
            "chat_engine",
            {
                # `mode="gemini"` means "online LLM plan" for the existing UI tag; `provider` tells which one.
                "mode": str(meta.get("engine_mode") or "gemini"),
                "provider": str(meta.get("provider") or ("gemini" if not meta.get("engine_mode") else meta.get("engine_mode"))),
                "model": str(meta.get("model_used") or "gemini-flash"),
                "parse_ms": float(meta.get("parse_ms") or 0.0),
                "error_code": None,
                "error_vi": None,
            },
        )
    return resp


def execute_brain_plan(
    *,
    plan: ChatBrainPlan,
    meta: Dict[str, Any],
    profile: CommitmentsProfile,
    tasks_raw: List[Dict[str, Any]],
    pinned_raw: List[Dict[str, Any]],
    completed_blocks: Dict[str, Any],
    algorithm: str,
    workspace_id: str,
    auto_save: bool,
    now_day: str,
    t0: float,
    last_task_id: Optional[str],
    finalize_fn: Callable[..., Dict[str, Any]],
    past_time_checker: Callable[..., Optional[Dict[str, Any]]],
    disruption_handler: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]],
    payload: Dict[str, Any],
    adapt_handler: Optional[Callable[..., Any]] = None,
) -> Optional[Dict[str, Any]]:
    """
    Execute a `ChatBrainPlan` deterministically against domain state and solvers.
    Returns `None` only if an unexpected payload shape requires legacy fallback.
    """
    out = _execute_brain_plan_inner(
        plan=plan,
        meta=meta,
        profile=profile,
        tasks_raw=tasks_raw,
        pinned_raw=pinned_raw,
        completed_blocks=completed_blocks,
        algorithm=algorithm,
        workspace_id=workspace_id,
        auto_save=auto_save,
        now_day=now_day,
        t0=t0,
        last_task_id=last_task_id,
        finalize_fn=finalize_fn,
        past_time_checker=past_time_checker,
        disruption_handler=disruption_handler,
        payload=payload,
        adapt_handler=adapt_handler,
    )
    return _attach_chat_engine(out, meta)


def _check_h4_window_feasibility(
    *,
    title: str,
    start_after_iso: Optional[str],
    target_day: str,
    dl_time: str,
    dur_min: int,
    profile: CommitmentsProfile,
    tasks_raw: List[Dict[str, Any]],
    pinned_raw: List[Dict[str, Any]],
    t0: float,
    meta: Dict[str, Any],
    intent: str,
) -> Optional[Dict[str, Any]]:
    if not start_after_iso:
        return None
    try:
        sa_dt = parse_iso_datetime(start_after_iso)
        dl_iso = _date_iso_for_weekday(profile, target_day)
        dl_hhmm = "23:59" if dl_time in ("24:00", "23:59") else dl_time
        dl_dt = parse_iso_datetime(f"{dl_iso}T{dl_hhmm}:00+07:00")
        avail_min = int((dl_dt - sa_dt).total_seconds() // 60)
    except Exception:
        return None
    if avail_min <= 0:
        return _non_applied(
            status="NEEDS_CLARIFICATION",
            intent=intent,
            reply_vi=(
                f"⚠️ Thời điểm bắt đầu ({sa_dt.strftime('%H:%M')}) không hợp lệ vì bằng hoặc muộn hơn hạn chót **{dl_time} {_WEEKDAY_VI_MAP.get(target_day, target_day)}**. "
                f"Bạn hãy nới hạn chót để xếp **{title}** ({dur_min} phút) nhé."
            ),
            profile=profile,
            tasks_raw=tasks_raw,
            pinned_raw=pinned_raw,
            t0=t0,
            missing_fields=["deadline_time"],
            meta=meta,
            plan_summary_vi="Chặn H4: start_after >= deadline.",
        )
    return None


def _execute_brain_plan_inner(
    *,
    plan: ChatBrainPlan,
    meta: Dict[str, Any],
    profile: CommitmentsProfile,
    tasks_raw: List[Dict[str, Any]],
    pinned_raw: List[Dict[str, Any]],
    completed_blocks: Dict[str, Any],
    algorithm: str,
    workspace_id: str,
    auto_save: bool,
    now_day: str,
    t0: float,
    last_task_id: Optional[str],
    finalize_fn: Callable[..., Dict[str, Any]],
    past_time_checker: Callable[..., Optional[Dict[str, Any]]],
    disruption_handler: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]],
    payload: Dict[str, Any],
    adapt_handler: Optional[Callable[..., Any]] = None,
) -> Optional[Dict[str, Any]]:
    raw_prompt = str(payload.get("prompt") or "").strip()
    pending_draft = payload.get("pending_draft") if isinstance(payload.get("pending_draft"), dict) else None
    current_blocks = (payload.get("current_schedule") or {}).get("blocks") if isinstance(payload.get("current_schedule"), dict) else None
    raw_chips = _chips_to_dicts(plan)
    chips = sanitize_ai_quick_chips(
        raw_chips,
        profile,
        pinned_raw,
        now_day=now_day,
        blocks_raw=current_blocks,
    )
    model_used = str(meta.get("model_used") or "gemini-flash")
    parse_ms = float(meta.get("parse_ms") or 0.0)
    action = plan.action

    # Guard against LLM returning ASK_CLARIFICATION/QUERY_OR_CHAT despite emitting a concrete profile_update
    if (
        action in ("ASK_CLARIFICATION", "QUERY_OR_CHAT")
        and plan.profile_update is not None
        and plan.clarification_draft is None
        and plan.clarification_fixed_event is None
        and not plan.tasks_to_add
        and plan.fixed_event_to_add is None
        and "?" not in str(plan.reply_vi or "")
    ):
        action = "UPDATE_PROFILE"

    if action in ("QUERY_OR_CHAT", "ASK_CLARIFICATION") and reply_is_out_of_scope(plan.reply_vi, raw_prompt):
        # Scope guard (post-LLM): never relay off-topic answers (math, code, general knowledge)
        return _non_applied(
            status="ANSWERED",
            intent="QUERY_SCHEDULE",
            reply_vi=OUT_OF_SCOPE_REPLY_VI,
            profile=profile,
            tasks_raw=tasks_raw,
            pinned_raw=pinned_raw,
            t0=t0,
            pending_draft=pending_draft,
            quick_chips=[dict(c) for c in OUT_OF_SCOPE_CHIPS],
            meta=meta,
            plan_summary_vi="Câu hỏi ngoài phạm vi xếp lịch — không trả lời nội dung.",
        ) | {"out_of_scope": True}

    if action in ("QUERY_OR_CHAT", "ASK_CLARIFICATION") and plan.reply_vi:
        # DEF-5: advisory text never reaches the solver -> verify any suggested time range here
        guarded_reply, guard_chips = guard_advisory_reply_times(
            plan.reply_vi,
            profile,
            pinned_raw,
            now_day=now_day,
            blocks_raw=current_blocks,
        )
        if guarded_reply != plan.reply_vi:
            plan = plan.model_copy(update={"reply_vi": guarded_reply})
            seen = {c["prompt"] for c in chips}
            chips = chips + [c for c in guard_chips if c["prompt"] not in seen][: max(0, 3 - len(chips))]

    if action == "QUERY_OR_CHAT":
        return _non_applied(
            status="ANSWERED",
            intent="QUERY_SCHEDULE",
            reply_vi=plan.reply_vi or "Mình sẵn sàng hỗ trợ sắp xếp lịch cho bạn!",
            profile=profile,
            tasks_raw=tasks_raw,
            pinned_raw=pinned_raw,
            t0=t0,
            quick_chips=chips,
            meta=meta,
            plan_summary_vi=plan.thinking_summary_vi or "Trả lời hội thoại / tra cứu lịch theo ngữ cảnh trực tiếp.",
        )

    if action == "ASK_CLARIFICATION":
        draft_payload: Dict[str, Any] = {
            "intent": "LLM_FOLLOWUP",
            "hint": plan.thinking_summary_vi,
            "missing_fields": list(plan.missing_fields or ["duration_min"]),
        }
        src_draft = plan.clarification_draft or (plan.tasks_to_add[0] if plan.tasks_to_add else None)
        src_fe = plan.clarification_fixed_event or (
            plan.fixed_event_to_add
            if plan.fixed_event_to_add is not None and not _normalize_hhmm(plan.fixed_event_to_add.end_time)
            else None
        )
        if src_draft is not None and str(src_draft.title or "").strip():
            s_t, e_t = _strip_hallucinated_explicit_times(
                raw_prompt,
                _normalize_hhmm(src_draft.start_time),
                _normalize_hhmm(src_draft.end_time),
                pending_draft,
            )
            dl_d = _normalize_day_label(src_draft.deadline_day, now_day) if src_draft.deadline_day else None
            sa_d = _normalize_day_label(src_draft.start_after_day, now_day) if src_draft.start_after_day else None
            rel_span_cl = extract_relative_day_span(raw_prompt, now_day, profile=profile) if raw_prompt else None
            max_span_cl = getattr(src_draft, "max_days_span", None)
            if rel_span_cl:
                dl_d = rel_span_cl["deadline_day"]
                sa_d = rel_span_cl["start_after_day"]
                max_span_cl = rel_span_cl["max_days_span"]
            clean_src_title = (
                strip_temporal_span_and_quota_clauses(str(src_draft.title).strip()) or str(src_draft.title).strip()
            )
            partial: Dict[str, Any] = {
                "title": clean_src_title,
                "deadline_day": dl_d,
                "deadline_time": _normalize_hhmm(src_draft.deadline_time, "23:59") or "23:59",
                "category": str(src_draft.category or "ASSIGNMENT").upper(),
                "priority": max(1, min(5, int(src_draft.priority or 3))),
                "cognitive_load": max(1, min(3, int(src_draft.cognitive_load or 2))),
                "preferred_window": str(src_draft.preferred_window or "").upper() or None,
                "avoid_windows": [str(w).upper() for w in (src_draft.avoid_windows or []) if str(w).upper() in _VALID_WINDOWS],
                "avoid_days": _normalize_avoid_days(getattr(src_draft, "avoid_days", None)),
                "start_after_day": sa_d,
                "start_after_time": _normalize_hhmm(src_draft.start_after_time),
                "max_days_span": max_span_cl,
                "target_chunk_count": getattr(src_draft, "target_chunk_count", None),
                "start_time": s_t,
                "end_time": e_t,
            }
            draft_payload["partial_task"] = {k: v for k, v in partial.items() if v is not None and v != []}
            if "duration_min" in (plan.missing_fields or []) and max_span_cl and not chips:
                chips = [
                    {"label": "⏱ Mỗi ngày 45 phút", "prompt": "mỗi ngày 45 phút"},
                    {"label": "⏱ Mỗi ngày 1 tiếng", "prompt": "mỗi ngày 1 tiếng"},
                    {"label": "⏱ Tổng cộng 2 tiếng", "prompt": "tổng cộng 2 tiếng"},
                    {"label": "⏱ Tổng cộng 3 tiếng", "prompt": "tổng cộng 3 tiếng"},
                ]
        elif src_fe is not None and str(src_fe.title or "").strip():
            day_val, days_to_check = _normalize_fixed_event_days(src_fe.day_of_week)
            fe_s = _normalize_hhmm(src_fe.start_time)
            fe_e = _normalize_hhmm(src_fe.end_time)
            fe_cat = str(src_fe.category or "ACADEMIC_CLASS").upper()
            if fe_cat not in _VALID_FIXED_CATEGORIES:
                fe_cat = "ACADEMIC_CLASS"
            partial_fe: Dict[str, Any] = {
                "title": str(src_fe.title).strip(),
                "day_of_week": day_val,
                "start_time": fe_s,
                "end_time": fe_e,
                "category": fe_cat,
            }
            draft_payload["target_kind"] = "FIXED_EVENT"
            draft_payload["partial_fixed_event"] = {k: v for k, v in partial_fe.items() if v is not None}
            if not chips and fe_s:
                chips = _build_fixed_event_duration_chips(fe_s, days_to_check, profile, pinned_raw)
        return _non_applied(
            status="NEEDS_CLARIFICATION",
            intent="ADD_RECURRING" if draft_payload.get("target_kind") == "FIXED_EVENT" else "ADD_TASK",
            reply_vi=plan.reply_vi or "Bạn cho mình biết thêm thời gian hoặc hạn chót nhé?",
            profile=profile,
            tasks_raw=tasks_raw,
            pinned_raw=pinned_raw,
            t0=t0,
            pending_draft=draft_payload,
            missing_fields=plan.missing_fields or ["time_range"],
            quick_chips=chips,
            meta=meta,
            plan_summary_vi=plan.thinking_summary_vi or "Cần hỏi thêm thông tin trước khi chốt lịch.",
        )

    if action == "REPORT_DISRUPTION" and plan.disruption is not None and disruption_handler is not None:
        dis = plan.disruption
        s_t = _normalize_hhmm(dis.start_time)
        e_t = _normalize_hhmm(dis.end_time)
        day_norm = _normalize_day_label(dis.day_of_week, now_day)
        if not s_t or not e_t or _hhmm_to_min(e_t) <= _hhmm_to_min(s_t):
            day_vi = _WEEKDAY_VI_MAP.get(day_norm, day_norm)
            eff_h = 14 if day_norm.startswith("Next ") else max(7, int(getattr(profile, "horizon_days", 7) or 7))
            gm, _, now_slot = _build_grid_with_pins(profile, pinned_raw, horizon_days=eff_h)
            try:
                d_idx = parse_day_to_index(day_norm)
            except Exception:
                d_idx = parse_day_to_index(now_day) if now_day in WEEKDAYS else 0
            sug_chips = chips or find_free_slot_chips(gm, now_slot, [d_idx], 60, max_chips=3)
            return _non_applied(
                status="NEEDS_CLARIFICATION",
                intent="DISRUPTION_REPAIR",
                reply_vi=(
                    plan.reply_vi
                    or f"Mình đã ghi nhận sự kiện đột xuất **{dis.title}** vào **{day_vi}**. Bạn bị bận từ mấy giờ đến mấy giờ?"
                ),
                profile=profile,
                tasks_raw=tasks_raw,
                pinned_raw=pinned_raw,
                t0=t0,
                pending_draft={
                    "intent": "DISRUPTION_REPAIR",
                    "title": str(dis.title or "Sự kiện bận đột xuất").strip(),
                    "day_of_week": day_norm if dis.day_of_week else None,
                    "start_time": s_t,
                    "end_time": e_t,
                },
                missing_fields=["time_range"],
                quick_chips=sug_chips,
                meta=meta,
            )

        prof_for_dis = (
            profile.model_copy(update={"horizon_days": 14})
            if day_norm.startswith("Next ") and int(getattr(profile, "horizon_days", 7) or 7) < 14
            else profile
        )
        day_vi = _WEEKDAY_VI_MAP.get(day_norm, day_norm)
        delegated = dict(payload)
        delegated["workspace_id"] = workspace_id
        delegated["prompt"] = f"{day_vi} từ {s_t} đến {e_t} {dis.title} đột xuất"
        delegated["disruption_override"] = {
            "title": str(dis.title or "Lịch bận cố định").strip(),
            "day_of_week": day_norm,
            "start_time": s_t,
            "end_time": e_t,
        }
        delegated["commitments"] = prof_for_dis.model_dump(mode="json")
        delegated["tasks"] = tasks_raw
        return disruption_handler(delegated)

    if action == "ADAPT_NEXT_WEEK":
        try:
            loaded_ws = (load_workspace_state(workspace_id) or {}).get("state") or {}
        except Exception:
            loaded_ws = {}
        ctx = ChatTurnContext(
            prompt=raw_prompt or "cập nhật thói quen cho tuần sau",
            profile=profile,
            tasks_raw=tasks_raw,
            pinned_raw=pinned_raw,
            completed_blocks=completed_blocks,
            algorithm=algorithm,
            workspace_id=workspace_id,
            auto_save=auto_save,
            now_day=now_day,
            t0=t0,
            last_task_id=last_task_id,
            pending_draft=pending_draft,
            payload=payload,
            saved_state=loaded_ws,
        )
        return handle_adapt_next_week(ctx, finalize_fn, adapt_handler)

    mutating_actions = {
        "ADD_TASKS",
        "ADD_FIXED_EVENT",
        "UPDATE_FIXED_EVENT",
        "UPDATE_TASK",
        "REARRANGE_TASKS",
        "DELETE_ITEM",
        "COMPLETE_TASK",
        "LINK_DEPENDENCY",
        "UPDATE_PROFILE",
    }
    if action not in mutating_actions:
        return None

    extra_list = [a for a in (plan.additional_actions or []) if a in mutating_actions and a != action][:2]
    ordered_actions = sorted([action] + extra_list, key=lambda a: _ACTION_EXEC_ORDER.get(a, 99))

    # Execute on deep copies for atomic rollback guarantee (Chốt 8)
    work_profile = profile.model_copy(deep=True)
    work_tasks = [copy.deepcopy(t) for t in tasks_raw]
    if pinned_raw:
        work_pins = [dict(p) for p in pinned_raw]
    elif current_blocks:
        work_pins = [dict(b) for b in current_blocks if isinstance(b, dict) and str(b.get("state") or "").upper() == "PINNED"]
    else:
        work_pins = []
    work_completed = dict(completed_blocks)

    mutated_tid: Optional[str] = None
    created_ids: List[str] = []
    affected_items: List[Dict[str, str]] = []
    traced_task: Optional[Dict[str, Any]] = None
    pattern_rules: List[Dict[str, str]] = []
    has_any_dag = False
    avoided_all: List[str] = []
    extra_fields: Dict[str, Any] = {}
    notes_vi: List[str] = []
    pending_completion_logs: List[Dict[str, Any]] = []
    primary_intent = {
        "ADD_TASKS": "ADD_TASK",
        "ADD_FIXED_EVENT": "ADD_RECURRING",
        "UPDATE_FIXED_EVENT": "ADD_RECURRING",
        "UPDATE_TASK": "ADJUST_DEADLINE",
        "REARRANGE_TASKS": "REARRANGE_TASKS",
        "DELETE_ITEM": "DELETE_ITEM",
        "COMPLETE_TASK": "COMPLETE_TASK",
        "LINK_DEPENDENCY": "LINK_DEPENDENCY",
        "UPDATE_PROFILE": "UPDATE_PROFILE_HABIT",
    }.get(action, "ADD_TASK")
    default_replies: List[str] = []

    def _rollback(err_resp: Dict[str, Any]) -> Dict[str, Any]:
        err_resp["updated_commitments"] = profile.model_dump(mode="json")
        err_resp["updated_tasks"] = tasks_raw
        err_resp["updated_pinned_blocks"] = pinned_raw
        return err_resp

    for act in ordered_actions:
        if act == "DELETE_ITEM":
            dt = plan.delete_target
            if dt is None:
                return _rollback(
                    _non_applied(
                        status="NEEDS_CLARIFICATION",
                        intent="DELETE_ITEM",
                        reply_vi=plan.reply_vi or "Bạn muốn xóa công việc hay lịch nào?",
                        profile=profile,
                        tasks_raw=tasks_raw,
                        pinned_raw=pinned_raw,
                        t0=t0,
                        quick_chips=chips,
                        meta=meta,
                    )
                )
            if dt.target_type == "ALL_TASKS":
                work_tasks = []
                work_pins = []
                notes_vi.append("Xóa toàn bộ công việc theo yêu cầu.")
                default_replies.append("Đã xóa toàn bộ công việc khỏi lịch (giữ nguyên lịch cố định).")
                continue

            hint_folded = _strip_accents(str(dt.target_title_hint or "")).lower()
            if dt.target_type == "FIXED_EVENT":
                events = list(work_profile.fixed_events or [])
                rem_ev = None
                kept_ev = []
                for ev in events:
                    if rem_ev is None and (
                        (dt.target_id and ev.event_id == dt.target_id)
                        or (hint_folded and hint_folded in _strip_accents(ev.title).lower())
                    ):
                        rem_ev = ev
                        continue
                    kept_ev.append(ev)
                if rem_ev is None:
                    return _rollback(
                        _non_applied(
                            status="NEEDS_CLARIFICATION",
                            intent="DELETE_ITEM",
                            reply_vi=plan.reply_vi or "Mình chưa tìm thấy lịch cố định nào khớp tên bạn nêu để xóa.",
                            profile=profile,
                            tasks_raw=tasks_raw,
                            pinned_raw=pinned_raw,
                            t0=t0,
                            quick_chips=chips,
                            meta=meta,
                        )
                    )
                comm_up = work_profile.model_dump(mode="json")
                comm_up["fixed_events"] = [e.model_dump(mode="json") for e in kept_ev]
                work_profile = CommitmentsProfile.model_validate(comm_up)
                notes_vi.append(f"Xóa lịch cố định **{rem_ev.title}**.")
                default_replies.append(f"Đã xóa lịch cố định **{rem_ev.title}**.")
                continue

            if dt.target_type == "HABIT":
                habits = list(work_profile.personal_habits or [])
                rem_h = None
                kept_h = []
                for h in habits:
                    if rem_h is None and (
                        (dt.target_id and h.habit_id == dt.target_id)
                        or (hint_folded and hint_folded in _strip_accents(h.name).lower())
                    ):
                        rem_h = h
                        continue
                    kept_h.append(h)
                if rem_h is None:
                    return _rollback(
                        _non_applied(
                            status="NEEDS_CLARIFICATION",
                            intent="DELETE_ITEM",
                            reply_vi=plan.reply_vi or "Mình chưa thấy thói quen nào khớp để xóa.",
                            profile=profile,
                            tasks_raw=tasks_raw,
                            pinned_raw=pinned_raw,
                            t0=t0,
                            quick_chips=chips,
                            meta=meta,
                        )
                    )
                comm_up = work_profile.model_dump(mode="json")
                comm_up["personal_habits"] = [h.model_dump(mode="json") for h in kept_h]
                work_profile = CommitmentsProfile.model_validate(comm_up)
                notes_vi.append(f"Gỡ thói quen **{rem_h.name}**.")
                default_replies.append(f"Đã xóa thói quen **{rem_h.name}**.")
                continue

            # TASK deletion (supports both single and plural/group deletion like "xóa các task học lý thuyết")
            valid_task_ids = {str(t.get("task_id") or "") for t in work_tasks}
            target_tids: List[str] = []
            for cid in (getattr(dt, "target_ids", None) or []):
                cid_s = str(cid or "")
                if cid_s in valid_task_ids and cid_s not in target_tids:
                    target_tids.append(cid_s)
            if dt.target_id and str(dt.target_id) in valid_task_ids and str(dt.target_id) not in target_tids:
                target_tids.append(str(dt.target_id))

            norm_del_prompt = _strip_accents(raw_prompt or "").lower()
            is_plural_delete = bool(
                re.search(r"\b(?:cac|nhung|tat\s*ca|het|toan\s*bo|may|all)\b", norm_del_prompt)
            )
            if is_plural_delete and len(target_tids) <= 1:
                search_phrase = hint_folded
                if not search_phrase:
                    cleaned_p = re.sub(
                        r"\b(?:xoa|bo|huy|go|delete|remove|cac|nhung|tat\s*ca|het|toan\s*bo|may|all|task|cong\s*viec|viec|giup|minh|di|nhe|nha)\b",
                        " ",
                        norm_del_prompt,
                    )
                    search_phrase = re.sub(r"\s+", " ", cleaned_p).strip()
                if not search_phrase and len(target_tids) == 1:
                    first_title = next((str(t.get("title") or "") for t in work_tasks if str(t.get("task_id") or "") == target_tids[0]), "")
                    search_phrase = re.sub(r"[\s#\-_]*\d+\s*$", "", _strip_accents(first_title).lower()).strip()
                if len(search_phrase) >= 2:
                    kw_tokens = [w for w in re.findall(r"[a-z0-9]+", search_phrase) if len(w) >= 2]
                    for t in work_tasks:
                        tid_s = str(t.get("task_id") or "")
                        t_fold = _strip_accents(str(t.get("title") or "")).lower()
                        if search_phrase in t_fold or (kw_tokens and all(w in t_fold for w in kw_tokens)):
                            if tid_s and tid_s not in target_tids:
                                target_tids.append(tid_s)

            if not target_tids and hint_folded:
                tr = resolve_target_task_from_prompt(dt.target_title_hint or "", work_tasks, last_task_id=last_task_id)
                if tr.get("matched") and float(tr.get("confidence") or 0.0) >= 0.50:
                    target_tids.append(str(tr.get("task_id")))
            if not target_tids and raw_prompt:
                tr = resolve_target_task_from_prompt(raw_prompt, work_tasks, last_task_id=last_task_id)
                if tr.get("matched") and float(tr.get("confidence") or 0.0) >= 0.50:
                    target_tids.append(str(tr.get("task_id")))
            if not target_tids:
                return _rollback(
                    _non_applied(
                        status="NEEDS_CLARIFICATION",
                        intent="DELETE_ITEM",
                        reply_vi=plan.reply_vi or "Bạn muốn xóa công việc nào trên lịch?",
                        profile=profile,
                        tasks_raw=tasks_raw,
                        pinned_raw=pinned_raw,
                        t0=t0,
                        quick_chips=chips,
                        meta=meta,
                    )
                )
            target_tid_set = set(target_tids)
            removed_titles = [
                str(t.get("title") or t.get("task_id"))
                for t in work_tasks
                if str(t.get("task_id") or "") in target_tid_set
            ]
            kept_tasks: List[Dict[str, Any]] = []
            for t in work_tasks:
                if str(t.get("task_id") or "") in target_tid_set:
                    continue
                item = dict(t)
                if item.get("depends_on"):
                    item["depends_on"] = [d for d in item["depends_on"] if str(d) not in target_tid_set]
                kept_tasks.append(item)
            work_tasks = kept_tasks
            work_pins = [p for p in work_pins if str(p.get("task_id") or "") not in target_tid_set]
            if len(removed_titles) == 1:
                notes_vi.append(f"Đã xóa **{removed_titles[0]}**.")
                default_replies.append(f"Đã xóa **{removed_titles[0]}**.")
            else:
                notes_vi.append(f"Đã xóa {len(removed_titles)} công việc: {', '.join(removed_titles)}.")
                shown_names = ", ".join(f"**{nm}**" for nm in removed_titles[:3])
                more_txt = f" và {len(removed_titles) - 3} việc khác" if len(removed_titles) > 3 else ""
                default_replies.append(f"Đã xóa {len(removed_titles)} công việc ({shown_names}{more_txt}).")

        elif act == "COMPLETE_TASK":
            ct = plan.complete_target
            if ct is None:
                return _rollback(
                    _non_applied(
                        status="NEEDS_CLARIFICATION",
                        intent="COMPLETE_TASK",
                        reply_vi=plan.reply_vi or "Bạn vừa hoàn thành công việc nào?",
                        profile=profile,
                        tasks_raw=tasks_raw,
                        pinned_raw=pinned_raw,
                        t0=t0,
                        quick_chips=chips,
                        meta=meta,
                    )
                )
            target_task = next((t for t in work_tasks if ct.target_task_id and t.get("task_id") == ct.target_task_id), None)
            if target_task is None and ct.target_title_hint:
                tr = resolve_target_task_from_prompt(ct.target_title_hint, work_tasks, last_task_id=last_task_id)
                if tr.get("matched") and float(tr.get("confidence") or 0.0) >= 0.50:
                    target_task = dict(tr.get("task") or {})
            if target_task is None and raw_prompt:
                tr = resolve_target_task_from_prompt(raw_prompt, work_tasks, last_task_id=last_task_id)
                if tr.get("matched") and float(tr.get("confidence") or 0.0) >= 0.50:
                    target_task = dict(tr.get("task") or {})
            if target_task is None:
                return _rollback(
                    _non_applied(
                        status="NEEDS_CLARIFICATION",
                        intent="COMPLETE_TASK",
                        reply_vi=plan.reply_vi or "Bạn vừa hoàn thành công việc nào để mình đánh dấu nhé?",
                        profile=profile,
                        tasks_raw=tasks_raw,
                        pinned_raw=pinned_raw,
                        t0=t0,
                        quick_chips=chips,
                        meta=meta,
                    )
                )
            tid = str(target_task["task_id"])
            est_min = int(target_task.get("duration_min") or 60)
            act_min = int(ct.actual_min) if ct.actual_min else est_min
            if payload.get("record_completion", True):
                pending_completion_logs.append(
                    {
                        "task_id": tid,
                        "category": str(target_task.get("category") or "OTHER"),
                        "estimated_duration_min": est_min,
                        "actual_duration_min": act_min,
                        "workspace_id": workspace_id,
                    }
                )
            kept_tasks = []
            for t in work_tasks:
                if t.get("task_id") == tid:
                    continue
                item = dict(t)
                if item.get("depends_on"):
                    item["depends_on"] = [d for d in item["depends_on"] if d != tid]
                kept_tasks.append(item)
            work_tasks = kept_tasks
            work_pins = [p for p in work_pins if p.get("task_id") != tid]
            notes_vi.append(f"Đánh dấu hoàn thành **{target_task.get('title')}** (`{act_min}p`).")
            default_replies.append(f"Đã đánh dấu hoàn thành **{target_task.get('title')}**.")

        elif act == "UPDATE_TASK":
            upd = plan.task_update
            if upd is None:
                return None
            if (
                raw_prompt
                and work_tasks
                and len(ordered_actions) == 1
                and not pending_draft
                and _is_distinct_new_task_prompt(
                    raw_prompt,
                    _strip_accents(raw_prompt).lower(),
                    work_tasks,
                    last_task_id=last_task_id,
                )
            ):
                return None
            target_idx = None
            if upd.target_task_id:
                target_idx = next((i for i, t in enumerate(work_tasks) if t.get("task_id") == upd.target_task_id), None)
            if target_idx is None:
                hint = upd.target_title_hint or plan.reply_vi or ""
                trace = resolve_target_task_from_prompt(hint, work_tasks, last_task_id=last_task_id)
                if trace.get("matched") and float(trace.get("confidence") or 0.0) >= 0.50:
                    tid_match = trace["task_id"]
                    target_idx = next((i for i, t in enumerate(work_tasks) if t.get("task_id") == tid_match), None)
            if target_idx is None and raw_prompt:
                trace = resolve_target_task_from_prompt(raw_prompt, work_tasks, last_task_id=last_task_id)
                if trace.get("matched") and float(trace.get("confidence") or 0.0) >= 0.50:
                    tid_match = trace["task_id"]
                    target_idx = next((i for i, t in enumerate(work_tasks) if t.get("task_id") == tid_match), None)
            if target_idx is None and raw_prompt and work_tasks:
                mod_trace = resolve_modification_targets(
                    raw_prompt,
                    work_tasks,
                    now_day=now_day,
                    current_schedule=payload.get("current_schedule") if isinstance(payload, dict) else None,
                    pending_target_ids=(
                        payload.get("pending_target_task_ids") or payload.get("target_task_ids_hint")
                        if isinstance(payload, dict)
                        else None
                    ),
                    last_task_id=last_task_id,
                    is_pending_proposal_edit=bool(payload.get("is_pending_proposal_edit")) if isinstance(payload, dict) else False,
                )
                if mod_trace.get("matched") and mod_trace.get("target_task_ids"):
                    tid_match = str(mod_trace["target_task_ids"][0])
                    target_idx = next((i for i, t in enumerate(work_tasks) if t.get("task_id") == tid_match), None)

            if target_idx is None:
                task_chips = [
                    {"label": f"📌 {t.get('title')}", "prompt": f"Sửa việc {t.get('title')}"}
                    for t in work_tasks[:4]
                    if t.get("title")
                ]
                return _rollback(
                    _non_applied(
                        status="NEEDS_CLARIFICATION",
                        intent="MODIFY_HIDDEN",
                        reply_vi=plan.reply_vi or "Bạn muốn chỉnh công việc nào trên lịch? Chọn nhanh bên dưới nhé:",
                        profile=profile,
                        tasks_raw=tasks_raw,
                        pinned_raw=pinned_raw,
                        t0=t0,
                        pending_draft={
                            "intent": "LLM_FOLLOWUP",
                            "action": "UPDATE_TASK",
                            "pending_task_update": upd.model_dump(exclude_none=True),
                        },
                        missing_fields=["target_task"],
                        quick_chips=chips or task_chips,
                        meta=meta,
                    )
                )

            updated = dict(work_tasks[target_idx])
            rel_span_upd = extract_relative_day_span(raw_prompt, now_day, profile=work_profile) if raw_prompt else None
            cand_day = _normalize_day_label(upd.new_deadline_day, now_day) if upd.new_deadline_day else str(updated.get("deadline_day") or now_day)
            raw_ns, raw_ne = _strip_hallucinated_explicit_times(
                raw_prompt,
                _normalize_hhmm(upd.new_start_time),
                _normalize_hhmm(upd.new_end_time),
                pending_draft,
            )
            if (
                raw_ns
                and not raw_ne
                and not upd.clear_time_lock
                and _prompt_has_explicit_clock_token(raw_prompt)
            ):
                dur_upd_tmp = max(15, round_up_to_15(int(upd.new_duration_min or updated.get("duration_min") or 60)))
                sh_u, sm_u = map(int, raw_ns.split(":"))
                e_min_u = sh_u * 60 + sm_u + dur_upd_tmp
                if (sh_u * 60 + sm_u) < e_min_u <= 23 * 60 + 59:
                    raw_ne = f"{e_min_u // 60:02d}:{e_min_u % 60:02d}"
            has_win = bool(raw_ns and raw_ne and _hhmm_to_min(raw_ne) > _hhmm_to_min(raw_ns))
            cand_dl_time = raw_ne if has_win else (_normalize_hhmm(upd.new_deadline_time) or str(updated.get("deadline_time") or "23:59"))

            sa_day_norm = _normalize_day_label(upd.new_start_after_day, now_day) if upd.new_start_after_day else None
            if rel_span_upd and upd.new_deadline_day is None:
                cand_day = str(rel_span_upd["deadline_day"])
                sa_day_norm = str(rel_span_upd["start_after_day"])
            if (cand_day.startswith("Next ") or (sa_day_norm and sa_day_norm.startswith("Next ")) or (rel_span_upd and rel_span_upd.get("needs_14d"))) and int(
                getattr(work_profile, "horizon_days", 7) or 7
            ) < 14:
                work_profile = work_profile.model_copy(update={"horizon_days": 14})

            if any(
                x is not None
                for x in (upd.new_deadline_day, upd.new_deadline_time, raw_ns, raw_ne)
            ):
                past_resp = past_time_checker(
                    intent="ADJUST_DEADLINE",
                    title=str(updated.get("title") or "công việc"),
                    target_day=cand_day,
                    deadline_time=cand_dl_time,
                    start_time=raw_ns,
                    end_time=raw_ne,
                    has_explicit_window=has_win,
                    profile=work_profile,
                    now_day=now_day,
                    draft={"intent": "ADJUST_DEADLINE", "target_task_id": updated.get("task_id")},
                    tasks_raw=tasks_raw,
                    pinned_raw=pinned_raw,
                    t0=t0,
                )
                if past_resp is not None:
                    return _rollback(past_resp)

            tid = str(updated.get("task_id"))
            if has_win and raw_ns and raw_ne:
                dur_win = max(15, round_up_to_15(_hhmm_to_min(raw_ne) - _hhmm_to_min(raw_ns)))
                cur_blks_u = (payload.get("current_schedule") or {}).get("blocks") if isinstance(payload, dict) else None
                overlap_resp = validate_fixed_interval_against_definition(
                    title=str(upd.new_title or updated.get("title") or "công việc"),
                    days_to_check=[cand_day],
                    start_time=raw_ns,
                    end_time=raw_ne,
                    duration_min=dur_win,
                    profile=work_profile,
                    pinned_raw=work_pins,
                    now_day=now_day,
                    intent="ADJUST_DEADLINE",
                    t0=t0,
                    meta=meta,
                    exclude_task_id=tid,
                    blocks_raw=cur_blks_u,
                    tasks_raw=work_tasks,
                    pending_draft={
                        "intent": "LLM_FOLLOWUP",
                        "action": "UPDATE_TASK",
                        "pending_task_update": upd.model_dump(exclude_none=True),
                    },
                    prompt_prefix=f"Chuyển việc {updated.get('title')} sang ",
                )
                if overlap_resp is not None:
                    return _rollback(overlap_resp)

            if upd.clear_time_lock:
                updated["start_after"] = None
                updated["buffer_mode"] = "COGNITIVE_LOAD"
                updated["due"] = None
                if not has_win and upd.new_deadline_time is None:
                    updated["deadline_time"] = "23:59"
                    cand_dl_time = "23:59"

            if upd.new_title:
                updated["title"] = upd.new_title.strip()
            if upd.new_duration_min:
                new_dur = max(15, round_up_to_15(int(upd.new_duration_min)))
                updated["duration_min"] = new_dur
                if not updated.get("is_splittable", True):
                    updated["min_chunk_min"] = new_dur
                    updated["max_chunk_min"] = max(180, new_dur)
                if not has_win and upd.new_deadline_time is None and updated.get("start_after"):
                    sa_match = re.match(r"^(\d{4}-\d{2}-\d{2})[T ](\d{2}):(\d{2})", str(updated.get("start_after") or ""))
                    cand_iso = _date_iso_for_weekday(work_profile, cand_day)
                    if sa_match and sa_match.group(1) == cand_iso:
                        sa_min = int(sa_match.group(2)) * 60 + int(sa_match.group(3))
                        sa_hhmm_auto = f"{int(sa_match.group(2)):02d}:{int(sa_match.group(3)):02d}"
                        cur_dl_min = _hhmm_to_min(_normalize_hhmm(updated.get("deadline_time"), "23:59") or "23:59")
                        if updated.get("buffer_mode") == "NONE" or (cur_dl_min - sa_min) < new_dur:
                            new_end_min = min(23 * 60 + 59, sa_min + new_dur)
                            new_end_hhmm = f"{new_end_min // 60:02d}:{new_end_min % 60:02d}"
                            if updated.get("buffer_mode") == "NONE":
                                cur_blks_ext = (payload.get("current_schedule") or {}).get("blocks") if isinstance(payload, dict) else None
                                ext_overlap = validate_fixed_interval_against_definition(
                                    title=str(updated.get("title") or "công việc"),
                                    days_to_check=[cand_day],
                                    start_time=sa_hhmm_auto,
                                    end_time=new_end_hhmm,
                                    duration_min=new_dur,
                                    profile=work_profile,
                                    pinned_raw=work_pins,
                                    now_day=now_day,
                                    intent="ADJUST_DEADLINE",
                                    t0=t0,
                                    meta=meta,
                                    exclude_task_id=tid,
                                    blocks_raw=cur_blks_ext,
                                    tasks_raw=work_tasks,
                                    pending_draft={
                                        "intent": "LLM_FOLLOWUP",
                                        "action": "UPDATE_TASK",
                                        "pending_task_update": upd.model_dump(exclude_none=True),
                                    },
                                    prompt_prefix=f"Chuyển việc {updated.get('title')} sang ",
                                )
                                if ext_overlap is not None:
                                    return _rollback(ext_overlap)
                            updated["deadline_time"] = new_end_hhmm
                            cand_dl_time = updated["deadline_time"]
                            updated["due"] = None
            if upd.new_deadline_day or rel_span_upd:
                updated["deadline_day"] = cand_day
                updated["due"] = None
            if rel_span_upd:
                updated["max_days_span"] = int(rel_span_upd["max_days_span"])
                if not upd.new_start_after_day and not has_win:
                    sa_iso_rel = _date_iso_for_weekday(work_profile, str(rel_span_upd["start_after_day"]))
                    updated["start_after"] = f"{sa_iso_rel}T00:00:00+07:00"
            if upd.new_max_days_span is not None:
                updated["max_days_span"] = int(upd.new_max_days_span)
            if upd.new_target_chunk_count is not None:
                updated["target_chunk_count"] = int(upd.new_target_chunk_count)
                if int(upd.new_target_chunk_count) >= 2:
                    updated["is_splittable"] = True
            eff_span_upd = (
                int(rel_span_upd["span_days"])
                if rel_span_upd
                else (upd.new_max_days_span or updated.get("max_days_span"))
            )
            quota_upd = (
                extract_daily_quota_and_sessions(raw_prompt, span_days=eff_span_upd)
                if raw_prompt
                else {}
            )
            if quota_upd.get("total_duration_min") and upd.new_duration_min is None:
                q_tot = max(15, round_up_to_15(int(quota_upd["total_duration_min"])))
                updated["duration_min"] = q_tot
                if quota_upd.get("target_chunk_count"):
                    tc_upd = int(quota_upd["target_chunk_count"])
                    updated["target_chunk_count"] = tc_upd
                    if tc_upd >= 2:
                        updated["is_splittable"] = True
                        per_c_upd = max(15, round_up_to_15(q_tot // tc_upd))
                        updated["min_chunk_min"] = max(15, min(per_c_upd, 45))
                        updated["max_chunk_min"] = max(updated["min_chunk_min"], per_c_upd)
            if upd.new_deadline_time or has_win:
                updated["deadline_time"] = cand_dl_time
                updated["due"] = None
            if has_win and raw_ns and raw_ne:
                day_iso = _date_iso_for_weekday(work_profile, cand_day)
                updated["start_after"] = f"{day_iso}T{raw_ns}:00+07:00"
                updated["duration_min"] = max(15, round_up_to_15(_hhmm_to_min(raw_ne) - _hhmm_to_min(raw_ns)))
                updated["buffer_mode"] = "NONE"
                updated["is_splittable"] = False
            elif not upd.clear_time_lock and (sa_day_norm or upd.new_start_after_time):
                eff_sa_day = sa_day_norm or cand_day
                sa_iso = _date_iso_for_weekday(work_profile, eff_sa_day)
                sa_t = _normalize_hhmm(upd.new_start_after_time, "08:00") or "08:00"
                updated["start_after"] = f"{sa_iso}T{sa_t}:00+07:00"

            h4_resp = _check_h4_window_feasibility(
                title=str(updated.get("title") or "công việc"),
                start_after_iso=updated.get("start_after"),
                target_day=str(updated.get("deadline_day") or cand_day),
                dl_time=str(updated.get("deadline_time") or "23:59"),
                dur_min=int(updated.get("duration_min") or 60),
                profile=work_profile,
                tasks_raw=tasks_raw,
                pinned_raw=pinned_raw,
                t0=t0,
                meta=meta,
                intent="ADJUST_DEADLINE",
            )
            if h4_resp is not None:
                return _rollback(h4_resp)

            if upd.new_priority:
                updated["priority"] = max(1, min(5, int(upd.new_priority)))
            if upd.new_cognitive_load:
                updated["cognitive_load"] = max(1, min(3, int(upd.new_cognitive_load)))
            if upd.new_is_splittable is not None:
                updated["is_splittable"] = bool(upd.new_is_splittable)
                dur_now = max(15, int(updated.get("duration_min") or 60))
                if not updated["is_splittable"]:
                    updated["min_chunk_min"] = dur_now
                    updated["max_chunk_min"] = max(180, dur_now)
                else:
                    # Reset stale atomic locking so the solver can actually split this task again
                    if str(updated.get("work_rhythm") or "").upper() == "FLOW":
                        updated["work_rhythm"] = "BALANCED"
                    cur_min_c = int(updated.get("min_chunk_min") or 0)
                    if cur_min_c <= 0 or cur_min_c >= dur_now:
                        updated["min_chunk_min"] = 45 if dur_now >= 90 else 30
                    cur_max_c = int(updated.get("max_chunk_min") or 0)
                    if cur_max_c <= 0 or cur_max_c < int(updated["min_chunk_min"]):
                        updated["max_chunk_min"] = max(90, dur_now if dur_now < 90 else 90)
            if upd.new_preferred_window and upd.new_preferred_window.upper() in _VALID_WINDOWS:
                updated["preferred_window"] = upd.new_preferred_window.upper()
            if upd.new_avoid_windows is not None:
                updated["avoid_windows"] = [w.upper() for w in upd.new_avoid_windows if w.upper() in _VALID_WINDOWS]
                if not has_win and updated["avoid_windows"]:
                    tgt_day_up = str(updated.get("deadline_day") or cand_day)
                    eff_sa_day_up = sa_day_norm
                    eff_sa_time_up = _normalize_hhmm(upd.new_start_after_time)
                    if not eff_sa_day_up and updated.get("start_after"):
                        sa_m = re.match(
                            r"^(\d{4}-\d{2}-\d{2})[T ](\d{2}):(\d{2})",
                            str(updated.get("start_after") or ""),
                        )
                        if sa_m and sa_m.group(1) == _date_iso_for_weekday(work_profile, tgt_day_up):
                            eff_sa_day_up = tgt_day_up
                            eff_sa_time_up = eff_sa_time_up or f"{int(sa_m.group(2)):02d}:{int(sa_m.group(3)):02d}"
                    pw_up, sa_d_up, dl_up, sa_t_up = apply_avoid_windows_safely(
                        avoid_wins=updated["avoid_windows"],
                        pref_win=updated.get("preferred_window"),
                        target_day=tgt_day_up,
                        sa_day_norm=eff_sa_day_up,
                        sa_time=eff_sa_time_up,
                        dl_time=str(updated.get("deadline_time") or "23:59"),
                        duration_min=int(updated.get("duration_min") or 60),
                        cognitive_load=int(updated.get("cognitive_load") or 2),
                        profile=work_profile,
                        pinned_raw=work_pins,
                        now_day=now_day,
                    )
                    prev_dl_time = str(updated.get("deadline_time") or "23:59")
                    updated["preferred_window"] = pw_up
                    updated["deadline_time"] = dl_up
                    if dl_up != prev_dl_time:
                        updated["due"] = None
                    if sa_d_up and sa_t_up:
                        updated["start_after"] = f"{_date_iso_for_weekday(work_profile, sa_d_up)}T{sa_t_up}:00+07:00"
                avoided_all.extend(w for w in updated["avoid_windows"] if w not in avoided_all)
            clr_val = getattr(upd, "clear_avoid_days", None)
            if clr_val is True:
                updated["avoid_days"] = []
            elif isinstance(clr_val, (list, tuple, set)):
                clr_set = set(_normalize_avoid_days(list(clr_val)))
                updated["avoid_days"] = [d for d in (updated.get("avoid_days") or []) if d not in clr_set]
            if upd.new_avoid_days is not None:
                merged_ad = _normalize_avoid_days(list(updated.get("avoid_days") or []) + list(upd.new_avoid_days))
                updated["avoid_days"] = merged_ad

            updated = enrich_task_trace_metadata(updated)
            work_tasks[target_idx] = updated
            work_pins = [p for p in work_pins if p.get("task_id") != tid]
            if has_win and raw_ns and raw_ne and not upd.clear_time_lock and len(ordered_actions) == 1:
                extra_fields["forced_clock_slot"] = True
                extra_fields["forced_task_ids"] = [tid]
            mutated_tid = tid
            affected_items.append({"kind": "task", "id": tid, "title": str(updated.get("title") or tid)})
            traced_task = {"task_id": tid, "title": updated["title"], "trace_hash": updated.get("trace_hash")}
            notes_vi.append(f"Cập nhật công việc **{updated['title']}**.")
            default_replies.append(f"Đã cập nhật **{updated['title']}**.")

        elif act == "UPDATE_FIXED_EVENT":
            fe_upd = plan.fixed_event_update
            if fe_upd is None:
                return _rollback(
                    _non_applied(
                        status="NEEDS_CLARIFICATION",
                        intent="ADD_RECURRING",
                        reply_vi=plan.reply_vi or "Bạn muốn sửa lịch cố định nào?",
                        profile=profile,
                        tasks_raw=tasks_raw,
                        pinned_raw=pinned_raw,
                        t0=t0,
                        quick_chips=chips,
                        meta=meta,
                    )
                )
            existing_events = list(work_profile.fixed_events or [])
            target_ev = _resolve_target_fixed_event(
                fe_upd,
                existing_events,
                raw_prompt,
                payload.get("chat_history"),
            )
            if target_ev is None:
                ev_chips = [
                    {"label": f"🔁 {e.title} ({e.start_time}–{e.end_time})", "prompt": f"Sửa lịch {e.title}"}
                    for e in existing_events[:4]
                    if e.title
                ]
                return _rollback(
                    _non_applied(
                        status="NEEDS_CLARIFICATION",
                        intent="ADD_RECURRING",
                        reply_vi=plan.reply_vi or "Mình chưa xác định được lịch cố định nào cần sửa. Bạn chọn bên dưới nhé:",
                        profile=profile,
                        tasks_raw=tasks_raw,
                        pinned_raw=pinned_raw,
                        t0=t0,
                        quick_chips=chips or ev_chips,
                        meta=meta,
                    )
                )

            new_title = fe_upd.new_title.strip() if fe_upd.new_title and fe_upd.new_title.strip() else target_ev.title
            new_start = _normalize_hhmm(fe_upd.new_start_time) or target_ev.start_time
            explicit_end = _normalize_hhmm(fe_upd.new_end_time)
            if explicit_end is not None:
                new_end = explicit_end
            elif fe_upd.new_duration_min is not None:
                dur_upd = max(15, round_up_to_15(int(fe_upd.new_duration_min)))
                end_m = _hhmm_to_min(new_start) + dur_upd
                if end_m >= 1440:
                    return _rollback(
                        _non_applied(
                            status="NEEDS_CLARIFICATION",
                            intent="ADD_RECURRING",
                            reply_vi=f"Không thể kéo dài **{new_title}** từ **{new_start}** thêm {dur_upd} phút vì sẽ vượt qua nửa đêm.",
                            profile=profile,
                            tasks_raw=tasks_raw,
                            pinned_raw=pinned_raw,
                            t0=t0,
                            quick_chips=chips,
                            meta=meta,
                        )
                    )
                new_end = f"{end_m // 60:02d}:{end_m % 60:02d}"
            elif fe_upd.new_start_time and new_start != target_ev.start_time:
                orig_span = (_hhmm_to_min(target_ev.end_time) - _hhmm_to_min(target_ev.start_time)) % 1440 or 60
                end_m = _hhmm_to_min(new_start) + orig_span
                if end_m >= 1440:
                    return _rollback(
                        _non_applied(
                            status="NEEDS_CLARIFICATION",
                            intent="ADD_RECURRING",
                            reply_vi=f"Khung giờ bắt đầu **{new_start}** cho **{new_title}** bị tràn sang ngày hôm sau.",
                            profile=profile,
                            tasks_raw=tasks_raw,
                            pinned_raw=pinned_raw,
                            t0=t0,
                            quick_chips=chips,
                            meta=meta,
                        )
                    )
                new_end = f"{end_m // 60:02d}:{end_m % 60:02d}"
            else:
                new_end = target_ev.end_time

            if _hhmm_to_min(new_end) == _hhmm_to_min(new_start):
                return _rollback(
                    _non_applied(
                        status="NEEDS_CLARIFICATION",
                        intent="ADD_RECURRING",
                        reply_vi="Giờ kết thúc cần khác giờ bắt đầu nhé.",
                        profile=profile,
                        tasks_raw=tasks_raw,
                        pinned_raw=pinned_raw,
                        t0=t0,
                        quick_chips=chips,
                        meta=meta,
                    )
                )

            if fe_upd.new_day_of_week is not None:
                new_day_val, days_to_check = _normalize_fixed_event_days(fe_upd.new_day_of_week)
            else:
                new_day_val = target_ev.day_of_week
                days_to_check = (
                    list(WEEKDAYS)
                    if new_day_val == "ALL"
                    else (list(new_day_val) if isinstance(new_day_val, list) else [str(new_day_val)])
                )

            new_cat = str(fe_upd.new_category or target_ev.category or "ACADEMIC_CLASS").upper()
            if new_cat not in _VALID_FIXED_CATEGORIES:
                new_cat = target_ev.category or "ACADEMIC_CLASS"

            # Validate DEF-2 against a temp profile with the target event itself removed (avoid self-conflict)
            temp_comm = work_profile.model_dump(mode="json")
            temp_comm["fixed_events"] = [e.model_dump(mode="json") for e in existing_events if e.event_id != target_ev.event_id]
            temp_profile = CommitmentsProfile.model_validate(temp_comm)
            span_ev_upd = (_hhmm_to_min(new_end) - _hhmm_to_min(new_start)) % 1440
            dur_ev_upd = max(15, round_up_to_15(span_ev_upd or 60))
            cur_blks_fe_u = (payload.get("current_schedule") or {}).get("blocks") if isinstance(payload, dict) else None
            overlap_upd = validate_fixed_interval_against_definition(
                title=new_title,
                days_to_check=days_to_check,
                start_time=new_start,
                end_time=new_end,
                duration_min=dur_ev_upd,
                profile=temp_profile,
                pinned_raw=work_pins,
                now_day=now_day,
                intent="ADD_RECURRING",
                t0=t0,
                meta=meta,
                blocks_raw=cur_blks_fe_u,
                tasks_raw=work_tasks,
                prompt_prefix=f"Lịch lặp {new_title} hằng tuần ",
            )
            if overlap_upd is not None:
                return _rollback(overlap_upd)

            updated_ev = FixedEvent(
                event_id=target_ev.event_id,
                title=new_title,
                day_of_week=new_day_val,
                start_time=new_start,
                end_time=new_end,
                category=new_cat,
            )
            comm_updated = work_profile.model_dump(mode="json")
            comm_updated["fixed_events"] = [
                (updated_ev if e.event_id == target_ev.event_id else e).model_dump(mode="json")
                for e in existing_events
            ]
            work_profile = CommitmentsProfile.model_validate(comm_updated)
            notes_vi.append(f"Cập nhật lịch lặp **{updated_ev.title}** ({new_start}–{new_end}).")
            default_replies.append(f"Đã cập nhật **{updated_ev.title}** ({new_start}–{new_end}).")

        elif act == "ADD_FIXED_EVENT":
            ev_specs: List[Any] = []
            if plan.fixed_event_to_add is not None:
                ev_specs.append(plan.fixed_event_to_add)
            for extra_ev in (plan.fixed_events_to_add or []):
                if extra_ev is not None:
                    ev_specs.append(extra_ev)
            if not ev_specs:
                return _rollback(
                    _non_applied(
                        status="NEEDS_CLARIFICATION",
                        intent="ADD_RECURRING",
                        reply_vi=plan.reply_vi or "Bạn cho mình biết tên và khung giờ của lịch lặp lại này nhé?",
                        profile=profile,
                        tasks_raw=tasks_raw,
                        pinned_raw=pinned_raw,
                        t0=t0,
                        quick_chips=chips,
                        meta=meta,
                    )
                )
            added_fixed_events: List[Dict[str, Any]] = []
            skipped_conflict_events: List[Dict[str, Any]] = []
            first_fe_overlap_resp: Optional[Dict[str, Any]] = None
            chat_hist_fe = payload.get("chat_history") if isinstance(payload, dict) else None
            for idx_ev, ev in enumerate(ev_specs):
                s_t = _normalize_hhmm(ev.start_time)
                e_t = _normalize_hhmm(ev.end_time)
                day_val, days_to_check = _normalize_fixed_event_days(ev.day_of_week)
                cat = str(ev.category or "ACADEMIC_CLASS").upper()
                if cat not in _VALID_FIXED_CATEGORIES:
                    cat = "ACADEMIC_CLASS"

                if (
                    ev.title
                    and s_t
                    and not _prompt_has_duration_or_time_range(
                        raw_prompt,
                        pending_draft,
                        chat_history=chat_hist_fe,
                        has_explicit_end_time=bool(e_t),
                    )
                ):
                    fe_chips = _build_fixed_event_duration_chips(s_t, days_to_check, work_profile, work_pins)
                    return _rollback(
                        _non_applied(
                            status="NEEDS_CLARIFICATION",
                            intent="ADD_RECURRING",
                            reply_vi=f"Bạn dự định **{ev.title.strip()}** lúc **{s_t}** trong bao lâu?",
                            profile=profile,
                            tasks_raw=tasks_raw,
                            pinned_raw=pinned_raw,
                            t0=t0,
                            pending_draft={
                                "intent": "LLM_FOLLOWUP",
                                "target_kind": "FIXED_EVENT",
                                "partial_fixed_event": {
                                    "title": ev.title.strip(),
                                    "day_of_week": day_val,
                                    "start_time": s_t,
                                    "category": cat,
                                },
                            },
                            missing_fields=["duration_min"],
                            quick_chips=fe_chips,
                            meta=meta,
                            plan_summary_vi="DEF-1: Chặn tự đoán thời lượng lịch lặp khi user chỉ nêu giờ bắt đầu.",
                        )
                    )

                if not ev.title or not s_t or not e_t or _hhmm_to_min(e_t) == _hhmm_to_min(s_t):
                    fe_chips = _build_fixed_event_duration_chips(s_t, days_to_check, work_profile, work_pins) if (ev.title and s_t) else chips
                    clar_msg = (
                        f"Bạn dự định **{ev.title.strip()}** lúc **{s_t}** trong bao lâu?"
                        if (ev.title and s_t and (not e_t or _hhmm_to_min(e_t) == _hhmm_to_min(s_t)))
                        else "Bạn cho mình biết rõ tên và khung giờ bắt đầu–kết thúc của lịch lặp này nhé?"
                    )
                    return _rollback(
                        _non_applied(
                            status="NEEDS_CLARIFICATION",
                            intent="ADD_RECURRING",
                            reply_vi=clar_msg,
                            profile=profile,
                            tasks_raw=tasks_raw,
                            pinned_raw=pinned_raw,
                            t0=t0,
                            pending_draft=(
                                {
                                    "intent": "LLM_FOLLOWUP",
                                    "target_kind": "FIXED_EVENT",
                                    "partial_fixed_event": {
                                        "title": ev.title.strip(),
                                        "day_of_week": day_val,
                                        "start_time": s_t,
                                        "category": cat,
                                    },
                                }
                                if (ev.title and s_t)
                                else None
                            ),
                            missing_fields=["duration_min"] if (ev.title and s_t) else ["time_range"],
                            quick_chips=fe_chips,
                            meta=meta,
                        )
                    )

                span_ev = (_hhmm_to_min(e_t) - _hhmm_to_min(s_t)) % 1440
                dur_ev = max(15, round_up_to_15(span_ev or 60))
                cur_blocks_raw = (payload.get("current_schedule") or {}).get("blocks") if isinstance(payload, dict) else None
                overlap_resp = validate_fixed_interval_against_definition(
                    title=ev.title.strip(),
                    days_to_check=days_to_check,
                    start_time=s_t,
                    end_time=e_t,
                    duration_min=dur_ev,
                    profile=work_profile,
                    pinned_raw=work_pins,
                    now_day=now_day,
                    intent="ADD_RECURRING",
                    t0=t0,
                    meta=meta,
                    pending_draft={
                        "intent": "LLM_FOLLOWUP",
                        "target_kind": "FIXED_EVENT",
                        "partial_fixed_event": {
                            "title": ev.title.strip(),
                            "day_of_week": day_val,
                            "category": cat,
                        },
                    },
                    prompt_prefix=f"Lịch lặp {ev.title.strip()} hằng tuần ",
                    blocks_raw=cur_blocks_raw,
                    tasks_raw=work_tasks,
                )
                if overlap_resp is not None:
                    if len(ev_specs) >= 2:
                        if first_fe_overlap_resp is None:
                            first_fe_overlap_resp = overlap_resp
                        c_detail = overlap_resp.get("conflict_detail") or {}
                        days_vi_str = ", ".join(_WEEKDAY_VI_MAP.get(d, d) for d in days_to_check)
                        skipped_conflict_events.append(
                            {
                                "kind": "FIXED_EVENT",
                                "title": ev.title.strip(),
                                "day_of_week": day_val,
                                "days_vi": str(c_detail.get("day_vi") or days_vi_str),
                                "start_time": s_t,
                                "end_time": e_t,
                                "duration_min": dur_ev,
                                "category": cat,
                                "reason": str(c_detail.get("reason") or "lịch cố định"),
                                "quick_chips": list(overlap_resp.get("quick_chips") or []),
                            }
                        )
                        continue
                    return _rollback(overlap_resp)

                # Overnight recurring events (e.g. 22:00-02:00) are valid per A11/TimeGridManager;
                # equal start/end was already rejected above and DEF-2 overlap across both days was verified.

                new_event = FixedEvent(
                    event_id=f"FE_CHAT_{uuid.uuid4().hex[:6].upper()}_{idx_ev}",
                    title=ev.title.strip(),
                    day_of_week=day_val,
                    start_time=s_t,
                    end_time=e_t,
                    category=cat,
                )
                comm_updated = work_profile.model_dump(mode="json")
                comm_updated.setdefault("fixed_events", []).append(new_event.model_dump(mode="json"))
                work_profile = CommitmentsProfile.model_validate(comm_updated)
                added_fixed_events.append(new_event.model_dump(mode="json"))
                try:
                    s_off_fe = parse_time_to_slot_offset(s_t, is_end_or_deadline=False)
                    e_off_fe = parse_time_to_slot_offset(e_t, is_end_or_deadline=True)
                    if e_off_fe > s_off_fe:
                        fe_spans = list(extra_fields.get("added_fixed_spans") or [])
                        for d_fe in days_to_check:
                            d_idx_fe = parse_day_to_index(d_fe)
                            fe_spans.append([d_idx_fe * SLOTS_PER_DAY + s_off_fe, d_idx_fe * SLOTS_PER_DAY + e_off_fe])
                        extra_fields["fixed_event_added"] = True
                        extra_fields["added_fixed_spans"] = fe_spans
                except Exception:
                    pass
                notes_vi.append(f"Thêm lịch lặp **{new_event.title}** ({s_t}–{e_t}).")
                default_replies.append(f"Đã thêm lịch lặp **{new_event.title}** ({s_t}–{e_t}).")

            if not added_fixed_events and skipped_conflict_events:
                if len(skipped_conflict_events) == 1 and first_fe_overlap_resp is not None:
                    return _rollback(first_fe_overlap_resp)
                combined_msg = _format_deferred_conflicts_vi(skipped_conflict_events)
                combined_chips = list(
                    (first_fe_overlap_resp or {}).get("quick_chips")
                    or (skipped_conflict_events[0].get("quick_chips") or [])
                )
                out_all_fe = _non_applied(
                    status="NEEDS_CLARIFICATION",
                    intent="ADD_RECURRING",
                    reply_vi=combined_msg,
                    profile=profile,
                    tasks_raw=tasks_raw,
                    pinned_raw=pinned_raw,
                    t0=t0,
                    pending_draft=(first_fe_overlap_resp or {}).get("pending_draft"),
                    missing_fields=["time_range"],
                    quick_chips=combined_chips,
                    meta=meta,
                    plan_summary_vi="Chặn DEF-2: toàn bộ lịch lặp đều trùng lịch cố định.",
                )
                out_all_fe["conflict"] = "DEFINITION_OVERLAP"
                out_all_fe["deferred_conflicts"] = list(skipped_conflict_events)
                return _rollback(out_all_fe)

            if added_fixed_events and skipped_conflict_events:
                existing_def = list(extra_fields.get("deferred_conflicts") or [])
                existing_unp = list(extra_fields.get("deferred_unplaced_items") or [])
                base_idx_fe = len(existing_unp)
                for off_i, d_item in enumerate(skipped_conflict_events):
                    existing_def.append(d_item)
                    existing_unp.append(
                        {
                            "task_id": f"DEFERRED_FE_{base_idx_fe + off_i + 1}",
                            "title": d_item["title"],
                            "duration_min": d_item["duration_min"],
                            "reason_code": "CONFLICT_DEFERRED",
                            "reason": f"Trùng {d_item['reason']} ({d_item['start_time']}–{d_item['end_time']} · {d_item['days_vi']})",
                            "kind": "FIXED_EVENT",
                            "start_time": d_item["start_time"],
                            "end_time": d_item["end_time"],
                            "days_vi": d_item["days_vi"],
                            "day_of_week": d_item.get("day_of_week"),
                            "category": d_item.get("category") or "ACADEMIC_CLASS",
                        }
                    )
                extra_fields["deferred_conflicts"] = existing_def
                extra_fields["deferred_unplaced_items"] = existing_unp
                extra_fields["deferred_quick_chips"] = list(
                    (skipped_conflict_events[0].get("quick_chips") or [])[:4]
                )
                def_msg_fe = _format_deferred_conflicts_vi(skipped_conflict_events)
                notes_vi.append(def_msg_fe)
                default_replies.append(def_msg_fe)

        elif act == "ADD_TASKS":
            specs = list(plan.tasks_to_add or [])
            if not specs:
                return _rollback(
                    _non_applied(
                        status="NEEDS_CLARIFICATION",
                        intent="ADD_TASK",
                        reply_vi=plan.reply_vi or "Bạn muốn thêm công việc gì và làm vào lúc nào nhỉ?",
                        profile=profile,
                        tasks_raw=tasks_raw,
                        pinned_raw=pinned_raw,
                        t0=t0,
                        pending_draft={"intent": "LLM_FOLLOWUP"},
                        missing_fields=["title", "time_range"],
                        quick_chips=chips,
                        meta=meta,
                    )
                )

            redirected_avoid_update = False
            norm_add_prompt = _strip_accents(raw_prompt or "").lower()
            is_neg_day_prompt = bool(raw_prompt and _NEGATION_HINT_RE.search(norm_add_prompt))
            neg_weekdays = _extract_weekdays_from_vi_prompt(raw_prompt) if is_neg_day_prompt else []
            redirected_habit_keys: set[str] = set()
            redirected_task_ids: set[str] = set()

            raw_payload_atts = payload.get("attachments") if isinstance(payload, dict) else None
            if (
                not raw_payload_atts
                and len(ordered_actions) == 1
                and (work_tasks or (isinstance(payload, dict) and payload.get("is_pending_proposal_edit")))
                and raw_prompt
                and not pending_draft
                and is_schedule_modification_prompt(
                    raw_prompt,
                    has_tasks_or_proposal=True,
                    tasks_raw=work_tasks,
                    last_task_id=last_task_id,
                )
            ):
                edit_res = apply_conversational_schedule_edit(
                    prompt=raw_prompt,
                    profile=work_profile,
                    tasks_raw=work_tasks,
                    pinned_raw=work_pins,
                    completed_blocks=completed_blocks,
                    now_day=now_day,
                    t0=t0,
                    finalize_fn=finalize_fn,
                    current_schedule=payload.get("current_schedule") if isinstance(payload, dict) else None,
                    pending_target_ids=(
                        payload.get("pending_target_task_ids") or payload.get("target_task_ids_hint")
                        if isinstance(payload, dict)
                        else None
                    ),
                    last_task_id=last_task_id,
                    is_pending_proposal_edit=bool(payload.get("is_pending_proposal_edit")) if isinstance(payload, dict) else False,
                    past_time_checker=past_time_checker,
                    parser_engine_used=model_used,
                    parse_ms=parse_ms,
                )
                return edit_res

            has_next_week_kw = bool(re.search(r"\btuan\s+(?:sau|toi)\b|\bsang\s+tuan\b|\bnext\s+week\b", norm_add_prompt))
            this_week_framed = bool(
                raw_prompt
                and re.search(r"\btuan\s+nay\b|\bthis\s+week\b", norm_add_prompt)
                and not has_next_week_kw
            )
            raw_batch_clauses = _split_raw_batch_clauses(raw_prompt or "")
            if raw_prompt and len(raw_batch_clauses) >= 2 and not pending_draft and not raw_payload_atts:
                extra_known: List[str] = []
                if getattr(plan, "profile_update", None) and getattr(plan.profile_update, "add_habit_name", None):
                    extra_known.append(str(plan.profile_update.add_habit_name))
                if getattr(plan, "fixed_event_to_add", None) and getattr(plan.fixed_event_to_add, "title", None):
                    extra_known.append(str(plan.fixed_event_to_add.title))
                for fe_ex in getattr(plan, "fixed_events_to_add", None) or []:
                    if getattr(fe_ex, "title", None):
                        extra_known.append(str(fe_ex.title))
                recovered_specs = _extract_missing_batch_specs(
                    raw_prompt,
                    specs,
                    now_day=now_day,
                    this_week_framed=this_week_framed,
                    extra_known_titles=extra_known,
                )
                if recovered_specs:
                    specs = specs + recovered_specs
            skipped_past_tasks: List[Dict[str, str]] = []
            first_past_resp: Optional[Dict[str, Any]] = None
            skipped_conflict_tasks: List[Dict[str, Any]] = []
            first_task_conflict_resp: Optional[Dict[str, Any]] = None

            base_ts = int(time.time() * 1000) % 100000
            start_work_idx = len(work_tasks)
            newly_added_tasks: List[Dict[str, Any]] = []
            spec_forced_clock_flags: List[bool] = []
            q_dur_exec = extract_quantified_duration_spec(
                raw_prompt or "",
                attachment_count=len(raw_payload_atts or []),
            )
            rel_span_prompt = (
                extract_relative_day_span(raw_prompt, now_day, profile=work_profile)
                if raw_prompt
                else None
            )
            for idx_s, spec in enumerate(specs):
                title = str(spec.title or "").strip()
                if not title:
                    continue
                if re.match(
                    r"^(?:(?:cho\s+)?(?:minh|toi|em)\s+)?(?:muon\s+)?danh\s+thoi\s+gian\b|^i\s+(?:want|need)\s+to\s+spend\s+time\b",
                    _strip_accents(title).lower(),
                ):
                    title = _clean_conversational_title(title) or title
                cleaned_span_title = strip_temporal_span_and_quota_clauses(title)
                if cleaned_span_title and len(cleaned_span_title) >= 2:
                    title = cleaned_span_title

                if is_neg_day_prompt and neg_weekdays:
                    matched_habit_idx = next(
                        (
                            i
                            for i, h in enumerate(work_profile.personal_habits or [])
                            if _names_match_loosely(
                                title,
                                h.get("name", "") if isinstance(h, dict) else getattr(h, "name", ""),
                            )
                        ),
                        None,
                    )
                    if matched_habit_idx is not None:
                        comm = work_profile.model_dump(mode="json")
                        h_dict = dict(comm["personal_habits"][matched_habit_idx])
                        h_dict["avoid_days"] = _normalize_avoid_days(
                            list(h_dict.get("avoid_days") or []) + neg_weekdays
                        )
                        comm["personal_habits"][matched_habit_idx] = h_dict
                        work_profile = CommitmentsProfile.model_validate(comm)
                        redirected_avoid_update = True
                        primary_intent = "UPDATE_PROFILE_HABIT"
                        h_name = str(h_dict.get("name") or title)
                        h_key = _norm_name_key(h_name)
                        if h_key not in redirected_habit_keys:
                            redirected_habit_keys.add(h_key)
                            days_vi = ", ".join(_WEEKDAY_VI_MAP.get(d, d) for d in neg_weekdays)
                            notes_vi.append(f"Chuyển hướng câu phủ định sang cập nhật thói quen **{h_name}** (tránh {days_vi}).")
                            default_replies.append(f"Đã cập nhật thói quen **{h_name}**: tránh {days_vi}.")
                        continue

                    matched_task_idx = next(
                        (
                            i
                            for i, t_ex in enumerate(work_tasks)
                            if _names_match_loosely(title, t_ex.get("title", ""))
                        ),
                        None,
                    )
                    if matched_task_idx is not None:
                        t_upd = dict(work_tasks[matched_task_idx])
                        t_upd["avoid_days"] = _normalize_avoid_days(
                            list(t_upd.get("avoid_days") or []) + neg_weekdays
                        )
                        t_upd = enrich_task_trace_metadata(t_upd)
                        work_tasks[matched_task_idx] = t_upd
                        tid_m = str(t_upd.get("task_id") or "")
                        work_pins = [p for p in work_pins if p.get("task_id") != tid_m]
                        redirected_avoid_update = True
                        primary_intent = "MODIFY_TASK"
                        mutated_tid = tid_m or mutated_tid
                        if tid_m not in redirected_task_ids:
                            redirected_task_ids.add(tid_m)
                            days_vi = ", ".join(_WEEKDAY_VI_MAP.get(d, d) for d in neg_weekdays)
                            notes_vi.append(f"Chuyển hướng câu phủ định sang cập nhật **{t_upd.get('title')}** (tránh {days_vi}).")
                            default_replies.append(f"Đã cập nhật **{t_upd.get('title')}**: tránh {days_vi}.")
                        continue

                item_clause = _find_matching_batch_clause(raw_batch_clauses, title) or ""
                clause_has_next = bool(
                    item_clause
                    and re.search(
                        r"\b(?:tuan\s*(?:sau|toi)|sang\s*tuan|next)\b",
                        _strip_accents(item_clause).lower(),
                    )
                )
                raw_dl_day = spec.deadline_day
                raw_dl_time_override: Optional[str] = None
                if this_week_framed and not clause_has_next:
                    if isinstance(raw_dl_day, str) and raw_dl_day.lower().startswith("next "):
                        raw_dl_day = raw_dl_day[5:].strip()
                    if item_clause:
                        cl_dl_day, cl_dl_time = _extract_clause_deadline_fields(item_clause, now_day)
                        if cl_dl_day:
                            raw_dl_day = cl_dl_day
                            if cl_dl_time and cl_dl_time != "23:59":
                                raw_dl_time_override = cl_dl_time
                allow_wrap_past_dl = not (this_week_framed and not clause_has_next)
                if raw_dl_day is None and (
                    (this_week_framed and len(specs) >= 2)
                    or (
                        isinstance(pending_draft, dict)
                        and isinstance(pending_draft.get("partial_task"), dict)
                        and not (spec.start_time and spec.end_time)
                    )
                ):
                    raw_dl_day = "Sunday"
                target_day = _normalize_day_label(raw_dl_day, now_day, allow_wrap_past=allow_wrap_past_dl)
                sa_day_norm = _normalize_day_label(spec.start_after_day, now_day) if spec.start_after_day else None
                max_days_span_val: Optional[int] = getattr(spec, "max_days_span", None)
                target_chunks_val: Optional[int] = getattr(spec, "target_chunk_count", None)
                if rel_span_prompt and len(specs) == 1:
                    target_day = str(rel_span_prompt["deadline_day"])
                    sa_day_norm = str(rel_span_prompt["start_after_day"])
                    max_days_span_val = int(rel_span_prompt["max_days_span"])
                eff_span_exec = (
                    int(rel_span_prompt["span_days"])
                    if (rel_span_prompt and len(specs) == 1)
                    else max_days_span_val
                )
                quota_exec = (
                    extract_daily_quota_and_sessions(raw_prompt, span_days=eff_span_exec)
                    if (raw_prompt and len(specs) == 1)
                    else {}
                )
                if (
                    target_day.startswith("Next ")
                    or (sa_day_norm and sa_day_norm.startswith("Next "))
                    or (rel_span_prompt and len(specs) == 1 and rel_span_prompt.get("needs_14d"))
                ) and int(getattr(work_profile, "horizon_days", 7) or 7) < 14:
                    work_profile = work_profile.model_copy(update={"horizon_days": 14})

                # DEF-1: strip hallucinated clock windows when raw_prompt didn't give clock times
                s_time, e_time = _strip_hallucinated_explicit_times(
                    raw_prompt,
                    _normalize_hhmm(spec.start_time),
                    _normalize_hhmm(spec.end_time),
                    pending_draft,
                )
                if (
                    s_time
                    and not e_time
                    and spec.duration_min
                    and not rel_span_prompt
                    and _prompt_has_explicit_clock_token(raw_prompt)
                ):
                    norm_clk_chk = _strip_accents(raw_prompt or "").lower()
                    sh_c, sm_c = map(int, s_time.split(":"))
                    has_dl_before_s = bool(
                        re.search(
                            rf"\b(?:han|deadline|truoc|before|by|nop)\b[^,;\n]{{0,40}}\b(?:{sh_c}|0?{sh_c})\s*(?::|h|gio)",
                            norm_clk_chk,
                        )
                    )
                    if not has_dl_before_s:
                        e_min_c = sh_c * 60 + sm_c + round_up_to_15(int(spec.duration_min))
                        if sh_c * 60 + sm_c < e_min_c <= 23 * 60 + 59:
                            e_time = f"{e_min_c // 60:02d}:{e_min_c % 60:02d}"
                has_explicit_window = bool(s_time and e_time and _hhmm_to_min(e_time) > _hhmm_to_min(s_time))
                dl_time = (
                    e_time
                    if has_explicit_window
                    else (raw_dl_time_override or _normalize_hhmm(spec.deadline_time, "23:59") or "23:59")
                )

                past_resp = past_time_checker(
                    intent="ADD_TASK",
                    title=title,
                    target_day=target_day,
                    deadline_time=dl_time,
                    start_time=s_time,
                    end_time=e_time,
                    has_explicit_window=has_explicit_window,
                    profile=work_profile,
                    now_day=now_day,
                    draft={
                        "intent": "ADD_TASK",
                        "title": title,
                        "duration_min": int(spec.duration_min or 60),
                        "category": str(spec.category or "ASSIGNMENT"),
                    },
                    tasks_raw=tasks_raw,
                    pinned_raw=pinned_raw,
                    t0=t0,
                )
                if past_resp is not None:
                    if len(specs) >= 2:
                        if first_past_resp is None:
                            first_past_resp = past_resp
                        day_vi_p = _WEEKDAY_VI_MAP.get(str(target_day), str(target_day))
                        skipped_past_tasks.append(
                            {"title": title, "deadline_label": f"{dl_time} {day_vi_p}"}
                        )
                        continue
                    return _rollback(past_resp)

                cat = str(spec.category or "ASSIGNMENT").upper()
                if cat not in _VALID_CATEGORIES:
                    cat = "ASSIGNMENT"
                pref_win = str(spec.preferred_window or "").upper()
                if pref_win not in _VALID_WINDOWS:
                    pref_win = None

                # Confirm avoid_windows via deterministic negation check when raw_prompt exists
                spec_avoid = [str(w).upper() for w in (spec.avoid_windows or []) if str(w).upper() in _VALID_WINDOWS]
                if raw_prompt:
                    det_avoid = extract_avoid_windows(raw_prompt)
                    if det_avoid:
                        avoid_wins = list(dict.fromkeys(det_avoid + [w for w in spec_avoid if w not in det_avoid]))
                    elif _NEGATION_HINT_RE.search(_strip_accents(raw_prompt)):
                        avoid_wins = spec_avoid
                    else:
                        avoid_wins = []
                else:
                    avoid_wins = spec_avoid

                if s_time and e_time and not has_explicit_window and _hhmm_to_min(e_time) < _hhmm_to_min(s_time):
                    # Overnight window (e.g. "23h đến 1h sáng"): previously dropped silently and the task was
                    # re-placed elsewhere. Check it against sleep/fixed events (H2/H1) and explain instead.
                    over_dur = max(15, round_up_to_15(24 * 60 - _hhmm_to_min(s_time) + _hhmm_to_min(e_time)))
                    cur_blocks_raw = (payload.get("current_schedule") or {}).get("blocks") if isinstance(payload, dict) else None
                    over_resp = validate_fixed_interval_against_definition(
                        title=title,
                        days_to_check=[target_day],
                        start_time=s_time,
                        end_time=e_time,
                        duration_min=over_dur,
                        profile=work_profile,
                        pinned_raw=work_pins,
                        now_day=now_day,
                        intent="ADD_TASK",
                        t0=t0,
                        meta=meta,
                        pending_draft={
                            "intent": "LLM_FOLLOWUP",
                            "partial_task": {
                                "title": title,
                                "duration_min": over_dur,
                                "deadline_day": target_day,
                                "category": cat,
                                "priority": int(spec.priority or 3),
                                "cognitive_load": int(spec.cognitive_load or 2),
                            },
                        },
                        prompt_prefix=f"{title} ",
                        blocks_raw=cur_blocks_raw,
                        tasks_raw=work_tasks,
                    )
                    if over_resp is not None:
                        if len(specs) >= 2:
                            if first_task_conflict_resp is None:
                                first_task_conflict_resp = over_resp
                            c_det = over_resp.get("conflict_detail") or {}
                            skipped_conflict_tasks.append(
                                {
                                    "kind": "TASK",
                                    "title": title,
                                    "day_of_week": target_day,
                                    "days_vi": str(c_det.get("day_vi") or _WEEKDAY_VI_MAP.get(target_day, target_day)),
                                    "start_time": s_time,
                                    "end_time": e_time,
                                    "duration_min": over_dur,
                                    "category": cat,
                                    "priority": max(1, min(5, int(spec.priority or 3))),
                                    "cognitive_load": max(1, min(3, int(spec.cognitive_load or 2))),
                                    "deadline_day": target_day,
                                    "deadline_time": dl_time,
                                    "reason": str(c_det.get("reason") or "lịch cố định hoặc giờ ngủ"),
                                    "quick_chips": list(over_resp.get("quick_chips") or []),
                                }
                            )
                            continue
                        return _rollback(over_resp)

                if has_explicit_window and s_time and e_time:
                    dur_min = max(15, round_up_to_15(_hhmm_to_min(e_time) - _hhmm_to_min(s_time)))
                    cur_blocks_raw = (payload.get("current_schedule") or {}).get("blocks") if isinstance(payload, dict) else None
                    overlap_resp = validate_fixed_interval_against_definition(
                        title=title,
                        days_to_check=[target_day],
                        start_time=s_time,
                        end_time=e_time,
                        duration_min=dur_min,
                        profile=work_profile,
                        pinned_raw=work_pins,
                        now_day=now_day,
                        intent="ADD_TASK",
                        t0=t0,
                        meta=meta,
                        pending_draft={
                            "intent": "LLM_FOLLOWUP",
                            "partial_task": {
                                "title": title,
                                "duration_min": dur_min,
                                "deadline_day": target_day,
                                "category": cat,
                                "priority": int(spec.priority or 3),
                                "cognitive_load": int(spec.cognitive_load or 2),
                            },
                        },
                        prompt_prefix=f"{title} ",
                        blocks_raw=cur_blocks_raw,
                        tasks_raw=work_tasks,
                    )
                    if overlap_resp is not None:
                        if len(specs) >= 2:
                            if first_task_conflict_resp is None:
                                first_task_conflict_resp = overlap_resp
                            c_det = overlap_resp.get("conflict_detail") or {}
                            skipped_conflict_tasks.append(
                                {
                                    "kind": "TASK",
                                    "title": title,
                                    "day_of_week": target_day,
                                    "days_vi": str(c_det.get("day_vi") or _WEEKDAY_VI_MAP.get(target_day, target_day)),
                                    "start_time": s_time,
                                    "end_time": e_time,
                                    "duration_min": dur_min,
                                    "category": cat,
                                    "priority": max(1, min(5, int(spec.priority or 3))),
                                    "cognitive_load": max(1, min(3, int(spec.cognitive_load or 2))),
                                    "deadline_day": target_day,
                                    "deadline_time": dl_time,
                                    "reason": str(c_det.get("reason") or "lịch cố định hoặc giờ ngủ"),
                                    "quick_chips": list(overlap_resp.get("quick_chips") or []),
                                }
                            )
                            continue
                        return _rollback(overlap_resp)

                    day_iso = _date_iso_for_weekday(work_profile, target_day)
                    start_after_iso = f"{day_iso}T{s_time}:00+07:00"
                    buf_mode = "NONE"
                    is_split = False
                else:
                    if (
                        raw_prompt
                        and len(specs) == 1
                        and not raw_payload_atts
                        and not pending_draft
                        and not quota_exec.get("total_duration_min")
                        and not quota_exec.get("per_day_duration_min")
                        and not q_dur_exec.get("per_item_duration_min")
                        and not has_explicit_duration_signal(raw_prompt)
                    ):
                        partial_cl = {
                            "title": title,
                            "deadline_day": target_day,
                            "deadline_time": dl_time,
                            "category": cat,
                            "priority": max(1, min(5, int(spec.priority or 3))),
                            "cognitive_load": max(1, min(3, int(spec.cognitive_load or 2))),
                            "preferred_window": pref_win,
                            "avoid_windows": avoid_wins,
                            "avoid_days": _normalize_avoid_days(getattr(spec, "avoid_days", None)),
                            "start_after_day": sa_day_norm,
                            "start_after_time": _normalize_hhmm(spec.start_after_time),
                            "max_days_span": max_days_span_val,
                            "target_chunk_count": getattr(spec, "target_chunk_count", None),
                        }
                        clean_partial = {k: v for k, v in partial_cl.items() if v is not None and v != []}
                        span_note = (
                            f" trong **{max_days_span_val} ngày** (tới {_WEEKDAY_VI_MAP.get(target_day, target_day)})"
                            if max_days_span_val
                            else f" (hạn **{_WEEKDAY_VI_MAP.get(target_day, target_day)}**)"
                        )
                        dur_chips = (
                            [
                                {"label": "⏱ Mỗi ngày 45 phút", "prompt": "mỗi ngày 45 phút"},
                                {"label": "⏱ Mỗi ngày 1 tiếng", "prompt": "mỗi ngày 1 tiếng"},
                                {"label": "⏱ Tổng cộng 2 tiếng", "prompt": "tổng cộng 2 tiếng"},
                                {"label": "⏱ Tổng cộng 3 tiếng", "prompt": "tổng cộng 3 tiếng"},
                            ]
                            if max_days_span_val and max_days_span_val >= 2
                            else [
                                {"label": "⏱ 45 phút", "prompt": "khoảng 45 phút"},
                                {"label": "⏱ 60 phút", "prompt": "khoảng 60 phút"},
                                {"label": "⏱ 90 phút", "prompt": "khoảng 90 phút"},
                                {"label": "⏱ 2 tiếng", "prompt": "khoảng 2 tiếng"},
                            ]
                        )
                        return _rollback(
                            _non_applied(
                                status="NEEDS_CLARIFICATION",
                                intent="ADD_TASK",
                                reply_vi=f"Bạn dự kiến dành **bao lâu** cho **{title}**{span_note}?",
                                profile=profile,
                                tasks_raw=tasks_raw,
                                pinned_raw=pinned_raw,
                                t0=t0,
                                pending_draft={
                                    "intent": "LLM_FOLLOWUP",
                                    "missing_fields": ["duration_min"],
                                    "partial_task": clean_partial,
                                },
                                missing_fields=["duration_min"],
                                quick_chips=dur_chips,
                                meta=meta,
                                plan_summary_vi="Thiếu thời lượng làm việc — hỏi 1 bước nhưng vẫn giữ nguyên hạn và khung ngày đã hiểu.",
                            )
                        )

                    if quota_exec.get("total_duration_min"):
                        dur_min = max(15, round_up_to_15(int(quota_exec["total_duration_min"])))
                    elif q_dur_exec.get("is_per_item") and q_dur_exec.get("per_item_duration_min"):
                        dur_min = max(15, round_up_to_15(int(q_dur_exec["per_item_duration_min"])))
                    else:
                        dur_min = max(15, round_up_to_15(int(spec.duration_min or 60)))
                    cog_val = max(1, min(3, int(spec.cognitive_load or 2)))
                    sa_time_norm = _normalize_hhmm(spec.start_after_time)
                    if avoid_wins:
                        pref_win, sa_day_norm, dl_time, sa_time_norm = apply_avoid_windows_safely(
                            avoid_wins=avoid_wins,
                            pref_win=pref_win,
                            target_day=target_day,
                            sa_day_norm=sa_day_norm,
                            sa_time=sa_time_norm,
                            dl_time=dl_time,
                            duration_min=dur_min,
                            cognitive_load=cog_val,
                            profile=work_profile,
                            pinned_raw=work_pins,
                            now_day=now_day,
                        )
                    start_after_iso = None
                    if sa_day_norm:
                        sa_iso = _date_iso_for_weekday(work_profile, sa_day_norm)
                        sa_t = sa_time_norm or "00:00"
                        start_after_iso = f"{sa_iso}T{sa_t}:00+07:00"
                    buf_mode = "NONE" if q_dur_exec.get("is_exact_duration") else "COGNITIVE_LOAD"
                    target_chunks_val: Optional[int] = (
                        int(quota_exec["target_chunk_count"])
                        if quota_exec.get("target_chunk_count")
                        else getattr(spec, "target_chunk_count", None)
                    )
                    if q_dur_exec.get("is_per_item") and dur_min <= 180:
                        is_split = False
                    elif target_chunks_val and target_chunks_val >= 2:
                        is_split = True
                    elif max_days_span_val and max_days_span_val >= 2 and dur_min >= 60 and spec.is_splittable is not False:
                        is_split = True
                    elif spec.is_splittable is not None:
                        is_split = bool(spec.is_splittable)
                    else:
                        is_split = dur_min > 180

                h4_resp = _check_h4_window_feasibility(
                    title=title,
                    start_after_iso=start_after_iso,
                    target_day=target_day,
                    dl_time=dl_time,
                    dur_min=dur_min,
                    profile=work_profile,
                    tasks_raw=tasks_raw,
                    pinned_raw=pinned_raw,
                    t0=t0,
                    meta=meta,
                    intent="ADD_TASK",
                )
                if h4_resp is not None:
                    return _rollback(h4_resp)

                if pref_win and pref_win in avoid_wins:
                    pref_win = "ANYTIME"
                avoided_all.extend(w for w in avoid_wins if w not in avoided_all)

                deps: List[str] = []
                if spec.depends_on_task_id:
                    dep_raw = str(spec.depends_on_task_id).strip()
                    if any(t.get("task_id") == dep_raw for t in work_tasks):
                        deps = [dep_raw]
                    else:
                        tr_dep = resolve_target_task_from_prompt(dep_raw, work_tasks, last_task_id=last_task_id)
                        if tr_dep.get("matched") and float(tr_dep.get("confidence") or 0.0) >= 0.50:
                            deps = [str(tr_dep["task_id"])]
                elif newly_added_tasks and raw_prompt and len(specs) >= 2:
                    norm_seq_raw = re.sub(r"\s+", " ", _strip_accents(raw_prompt).lower())
                    prev_t = newly_added_tasks[-1]
                    prev_kw = [w for w in canonicalize_keywords(str(prev_t.get("title") or "")) if len(w) >= 3]
                    prev_kw_set = set(prev_kw)
                    cur_kw = [w for w in canonicalize_keywords(title) if len(w) >= 3]
                    uniq_cur_kw = [w for w in cur_kw if w not in prev_kw_set] or cur_kw
                    prev_pos = min((norm_seq_raw.find(w) for w in prev_kw if w in norm_seq_raw), default=-1)
                    if prev_pos >= 0:
                        tail = norm_seq_raw[prev_pos + 1 :]
                        cur_rel = min((tail.find(w) for w in uniq_cur_kw if w in tail), default=-1)
                        if cur_rel > 0:
                            cur_pos = prev_pos + 1 + cur_rel
                            between = norm_seq_raw[prev_pos:cur_pos]
                            after_cur = norm_seq_raw[cur_pos : cur_pos + 100]
                            if (
                                re.search(
                                    r"\b(?:roi\s+(?:xong\s+)?moi|xong\s+(?:thi\s+)?moi|truoc\s+roi|sau\s+do\s+moi|tiep\s+theo\s+moi|then\s+(?:do|after))\b",
                                    between,
                                )
                                or (
                                    not re.search(r"[.;!?]", between)
                                    and re.search(
                                        r"\b(?:dung\s+thu\s+tu|theo\s+thu\s+tu|lien\s+tiep|in\s+(?:this|that)\s+order)\b",
                                        between + " " + after_cur,
                                    )
                                )
                            ):
                                deps = [str(prev_t["task_id"])]
                if deps:
                    has_any_dag = True

                explicit_atomic_exec = bool(
                    has_explicit_window
                    or (q_dur_exec.get("is_per_item") and dur_min <= 180)
                    or spec.is_splittable is False
                )
                new_tid = f"T_CHAT_{base_ts}_{len(work_tasks) + 1}_{idx_s + 1}"
                if not is_split:
                    if explicit_atomic_exec:
                        task_kwargs: Dict[str, Any] = {
                            "work_rhythm": "FLOW",
                            "min_chunk_min": dur_min,
                            "max_chunk_min": max(180, dur_min),
                        }
                    else:
                        task_kwargs = {}
                elif target_chunks_val and target_chunks_val >= 2:
                    per_c = max(15, round_up_to_15(dur_min // target_chunks_val))
                    min_c = max(15, min(per_c, 45))
                    max_c = max(min_c, per_c)
                    task_kwargs = {
                        "min_chunk_min": min_c,
                        "max_chunk_min": max_c,
                        "target_chunk_count": target_chunks_val,
                    }
                else:
                    # Leave work_rhythm / chunk bounds unset on Task so profile.default_work_rhythm applies cleanly
                    task_kwargs = {}
                if max_days_span_val is not None:
                    task_kwargs["max_days_span"] = max_days_span_val
                if target_chunks_val is not None and "target_chunk_count" not in task_kwargs:
                    task_kwargs["target_chunk_count"] = target_chunks_val

                task_obj = Task(
                    task_id=new_tid,
                    title=title,
                    duration_min=dur_min,
                    deadline_day=target_day,
                    deadline_time=dl_time,
                    priority=max(1, min(5, int(spec.priority or 3))),
                    category=cat,
                    cognitive_load=max(1, min(3, int(spec.cognitive_load or 2))),
                    is_splittable=is_split,
                    preferred_window=pref_win,
                    avoid_windows=avoid_wins,
                    avoid_days=_normalize_avoid_days(getattr(spec, "avoid_days", None)),
                    start_after=start_after_iso,
                    buffer_mode=buf_mode,
                    depends_on=deps,
                    **task_kwargs,
                )
                enriched = enrich_task_trace_metadata(task_obj.model_dump(mode="json"))

                if deps:
                    cycle = find_dependency_cycle(work_tasks + [enriched], new_tid, deps[0])
                    if cycle is not None:
                        enriched["depends_on"] = []

                work_tasks.append(enriched)
                newly_added_tasks.append(enriched)
                spec_forced_clock_flags.append(bool(has_explicit_window))
                created_ids.append(new_tid)
                affected_items.append({"kind": "task", "id": new_tid, "title": str(enriched.get("title") or title)})
                mutated_tid = new_tid
                traced_task = {
                    "task_id": new_tid,
                    "title": enriched.get("title"),
                    "trace_hash": enriched.get("trace_hash"),
                    "keyword_hashes": enriched.get("keyword_hashes"),
                }

            # Attach parsed PDF/MD/TXT metadata & expand 1 umbrella task into N tasks for N attachments
            if newly_added_tasks and raw_payload_atts:
                all_digests_exec = digest_all_attachments(raw_payload_atts, parse_document_constraint_digest)
                if all_digests_exec:
                    raw_umb_name = str(newly_added_tasks[0].get("title") or "")
                    umb_name = _clean_conversational_title(raw_umb_name) or raw_umb_name
                    linked_tasks, expanded_multi = expand_or_attach_tasks_from_digests(
                        newly_added_tasks,
                        all_digests_exec,
                        umbrella_title=umb_name,
                        per_item_duration_min=q_dur_exec.get("per_item_duration_min"),
                        exact_duration=bool(q_dur_exec.get("is_exact_duration")),
                    )
                    if linked_tasks:
                        work_tasks[start_work_idx : start_work_idx + len(newly_added_tasks)] = linked_tasks
                        old_set = {str(t.get("task_id") or "") for t in newly_added_tasks}
                        created_ids = [c for c in created_ids if c not in old_set] + [
                            str(t.get("task_id") or "") for t in linked_tasks
                        ]
                        affected_items = [it for it in affected_items if it.get("id") not in old_set] + [
                            {"kind": "task", "id": str(t.get("task_id") or ""), "title": str(t.get("title") or "")}
                            for t in linked_tasks
                        ]
                        last_lt = linked_tasks[-1]
                        mutated_tid = str(last_lt.get("task_id") or mutated_tid)
                        traced_task = {
                            "task_id": mutated_tid,
                            "title": last_lt.get("title"),
                            "trace_hash": last_lt.get("trace_hash"),
                            "keyword_hashes": last_lt.get("keyword_hashes"),
                        }
                        if P14A_RULE not in pattern_rules:
                            pattern_rules.append(P14A_RULE)
                        if expanded_multi:
                            notes_vi.append(
                                f"Tự động phân rã {len(all_digests_exec)} tệp đính kèm thành {len(linked_tasks)} công việc có gắn tệp."
                            )
            elif (
                not raw_payload_atts
                and q_dur_exec.get("is_per_item")
                and q_dur_exec.get("per_item_duration_min")
                and len(newly_added_tasks) == 1
                and int(q_dur_exec.get("explicit_item_count") or 0) >= 2
            ):
                linked_no_att = expand_quantified_tasks_without_attachments(
                    newly_added_tasks[0],
                    int(q_dur_exec["explicit_item_count"]),
                    int(q_dur_exec["per_item_duration_min"]),
                    exact_duration=bool(q_dur_exec.get("is_exact_duration")),
                    is_english=bool(re.search(r"\b(?:tests?|exams?|quizzes|minutes?|each)\b", norm_add_prompt)),
                )
                work_tasks[start_work_idx : start_work_idx + 1] = linked_no_att
                old_set = {str(t.get("task_id") or "") for t in newly_added_tasks}
                created_ids = [c for c in created_ids if c not in old_set] + [
                    str(t.get("task_id") or "") for t in linked_no_att
                ]
                affected_items = [it for it in affected_items if it.get("id") not in old_set] + [
                    {"kind": "task", "id": str(t.get("task_id") or ""), "title": str(t.get("title") or "")}
                    for t in linked_no_att
                ]
                last_lt = linked_no_att[-1]
                mutated_tid = str(last_lt.get("task_id") or mutated_tid)
                traced_task = {
                    "task_id": mutated_tid,
                    "title": last_lt.get("title"),
                    "trace_hash": last_lt.get("trace_hash"),
                    "keyword_hashes": last_lt.get("keyword_hashes"),
                }
            if not created_ids:
                if skipped_conflict_tasks:
                    if len(skipped_conflict_tasks) == 1 and first_task_conflict_resp is not None:
                        return _rollback(first_task_conflict_resp)
                    comb_task_msg = _format_deferred_conflicts_vi(skipped_conflict_tasks)
                    comb_task_chips = list(
                        (first_task_conflict_resp or {}).get("quick_chips")
                        or (skipped_conflict_tasks[0].get("quick_chips") or [])
                    )
                    out_all_tk = _non_applied(
                        status="NEEDS_CLARIFICATION",
                        intent="ADD_TASK",
                        reply_vi=comb_task_msg,
                        profile=profile,
                        tasks_raw=tasks_raw,
                        pinned_raw=pinned_raw,
                        t0=t0,
                        pending_draft=(first_task_conflict_resp or {}).get("pending_draft"),
                        missing_fields=["time_range"],
                        quick_chips=comb_task_chips,
                        meta=meta,
                        plan_summary_vi="Chặn DEF-2: toàn bộ công việc đều trùng lịch cố định.",
                    )
                    out_all_tk["conflict"] = "DEFINITION_OVERLAP"
                    out_all_tk["deferred_conflicts"] = list(skipped_conflict_tasks)
                    return _rollback(out_all_tk)
                if skipped_past_tasks and first_past_resp is not None:
                    return _rollback(first_past_resp)
                if redirected_avoid_update:
                    continue
                return None
            if created_ids:
                extra_fields["created_task_ids"] = list(created_ids)
            if skipped_past_tasks:
                extra_fields["skipped_past_tasks"] = skipped_past_tasks
                past_str = "; ".join(
                    f"**{x['title']}** (hạn {x['deadline_label']} đã qua)" for x in skipped_past_tasks
                )
                notes_vi.append(f"Đã bỏ qua việc quá hạn: {past_str}.")
                default_replies.insert(0, f"⚠️ Đã bỏ qua vì quá hạn: {past_str}.")
            if skipped_conflict_tasks:
                existing_def = list(extra_fields.get("deferred_conflicts") or [])
                existing_unp = list(extra_fields.get("deferred_unplaced_items") or [])
                base_idx_tk = len(existing_unp)
                for off_i, d_item in enumerate(skipped_conflict_tasks):
                    existing_def.append(d_item)
                    existing_unp.append(
                        {
                            "task_id": f"DEFERRED_TASK_{base_idx_tk + off_i + 1}",
                            "title": d_item["title"],
                            "duration_min": d_item["duration_min"],
                            "reason_code": "CONFLICT_DEFERRED",
                            "reason": f"Trùng {d_item['reason']} ({d_item['start_time']}–{d_item['end_time']} · {d_item['days_vi']})",
                            "kind": "TASK",
                            "start_time": d_item["start_time"],
                            "end_time": d_item["end_time"],
                            "days_vi": d_item["days_vi"],
                            "day_of_week": d_item.get("day_of_week"),
                            "category": d_item.get("category") or "ASSIGNMENT",
                            "priority": d_item.get("priority", 3),
                            "cognitive_load": d_item.get("cognitive_load", 2),
                            "deadline_day": d_item.get("deadline_day"),
                            "deadline_time": d_item.get("deadline_time"),
                        }
                    )
                extra_fields["deferred_conflicts"] = existing_def
                extra_fields["deferred_unplaced_items"] = existing_unp
                if not extra_fields.get("deferred_quick_chips"):
                    extra_fields["deferred_quick_chips"] = list(
                        (skipped_conflict_tasks[0].get("quick_chips") or [])[:4]
                    )
                def_msg_tk = _format_deferred_conflicts_vi(skipped_conflict_tasks)
                notes_vi.append(def_msg_tk)
                default_replies.append(def_msg_tk)
            if (
                spec_forced_clock_flags
                and all(spec_forced_clock_flags)
                and not (newly_added_tasks and raw_payload_atts)
            ):
                extra_fields["forced_clock_slot"] = True
                extra_fields["forced_task_ids"] = [
                    tid for tid, flg in zip(created_ids[len(created_ids) - len(spec_forced_clock_flags):], spec_forced_clock_flags) if flg
                ]
            if has_any_dag and P10_RULE not in pattern_rules:
                pattern_rules.append(P10_RULE)
            notes_vi.append(f"[Gemini {model_used}] Thêm {len(created_ids)} công việc mới vào lịch.")
            if len(created_ids) == 1 and traced_task and traced_task.get("title"):
                default_replies.append(f"Đã thêm **{traced_task['title']}**.")
            else:
                default_replies.append(f"Đã thêm {len(created_ids)} công việc.")

        elif act == "REARRANGE_TASKS":
            spec_r = getattr(plan, "rearrange_spec", None)
            r_mode = str(getattr(spec_r, "mode", None) or "ALTERNATIVE_SLOTS")
            hint_tids = payload.get("target_task_ids_hint") if isinstance(payload, dict) else None
            work_tasks, ordered_ids, r_summary = apply_task_ordering_transform(
                work_tasks,
                mode=r_mode,
                target_ids=hint_tids,
            )
            if not ordered_ids:
                return _rollback(
                    _non_applied(
                        status="INFO_ONLY",
                        intent="REARRANGE_TASKS",
                        reply_vi="Hiện chưa có công việc nào để sắp xếp lại.",
                        profile=profile,
                        tasks_raw=tasks_raw,
                        pinned_raw=pinned_raw,
                        t0=t0,
                        meta=meta,
                    )
                )
            ordered_set = set(ordered_ids)
            work_pins = [p for p in work_pins if str(p.get("task_id") or "") not in ordered_set]
            extra_fields["rearrange_mode"] = r_mode
            extra_fields["target_task_ids"] = ordered_ids
            extra_fields["created_task_ids"] = ordered_ids
            if any(bool(t.get("depends_on")) for t in work_tasks if str(t.get("task_id") or "") in ordered_set):
                has_any_dag = True
                if P10_RULE not in pattern_rules:
                    pattern_rules.append(P10_RULE)
            notes_vi.append(r_summary)
            default_replies.append(r_summary)

        elif act == "LINK_DEPENDENCY":
            dl = plan.dependency_link
            if dl is None:
                return _rollback(
                    _non_applied(
                        status="NEEDS_CLARIFICATION",
                        intent="LINK_DEPENDENCY",
                        reply_vi=plan.reply_vi or "Bạn muốn nối thứ tự trước–sau giữa hai công việc nào?",
                        profile=profile,
                        tasks_raw=tasks_raw,
                        pinned_raw=pinned_raw,
                        t0=t0,
                        quick_chips=chips,
                        meta=meta,
                    )
                )
            pre_task = next((t for t in work_tasks if dl.prerequisite_task_id and t.get("task_id") == dl.prerequisite_task_id), None)
            if pre_task is None and dl.prerequisite_title_hint:
                tr_p = resolve_target_task_from_prompt(dl.prerequisite_title_hint, work_tasks)
                if tr_p.get("matched") and float(tr_p.get("confidence") or 0.0) >= 0.45:
                    pre_task = dict(tr_p.get("task") or {})
            dep_task = next((t for t in work_tasks if dl.dependent_task_id and t.get("task_id") == dl.dependent_task_id), None)
            if dep_task is None and dl.dependent_title_hint:
                tr_d = resolve_target_task_from_prompt(dl.dependent_title_hint, work_tasks)
                if tr_d.get("matched") and float(tr_d.get("confidence") or 0.0) >= 0.45:
                    dep_task = dict(tr_d.get("task") or {})

            if pre_task is None or dep_task is None:
                return _rollback(
                    _non_applied(
                        status="NEEDS_CLARIFICATION",
                        intent="LINK_DEPENDENCY",
                        reply_vi=plan.reply_vi or "Mình chưa tìm thấy đủ 2 công việc để nối thứ tự phụ thuộc.",
                        profile=profile,
                        tasks_raw=tasks_raw,
                        pinned_raw=pinned_raw,
                        t0=t0,
                        quick_chips=chips,
                        meta=meta,
                    )
                )
            pre_id, dep_id = str(pre_task["task_id"]), str(dep_task["task_id"])
            cycle = find_dependency_cycle(work_tasks, dep_id, pre_id)
            if cycle is not None:
                return _rollback(
                    {
                        **_non_applied(
                            status="NEEDS_CLARIFICATION",
                            intent="LINK_DEPENDENCY",
                            reply_vi=f"Không thể nối vì sẽ tạo **vòng lặp phụ thuộc** giữa **{pre_task.get('title')}** và **{dep_task.get('title')}** (H5).",
                            profile=profile,
                            tasks_raw=tasks_raw,
                            pinned_raw=pinned_raw,
                            t0=t0,
                            missing_fields=["dependency_order"],
                            meta=meta,
                        ),
                        "conflict": "CIRCULAR_DEPENDENCY",
                        "cycle_task_ids": cycle,
                    }
                )
            for idx_t, t in enumerate(work_tasks):
                if t.get("task_id") == dep_id:
                    deps_now = [str(d) for d in (t.get("depends_on") or [])]
                    if pre_id not in deps_now:
                        deps_now.append(pre_id)
                    nt = dict(t)
                    nt["depends_on"] = deps_now
                    work_tasks[idx_t] = nt
                    break
            work_pins = [p for p in work_pins if p.get("task_id") != dep_id]
            mutated_tid = dep_id
            has_any_dag = True
            if P10_RULE not in pattern_rules:
                pattern_rules.append(P10_RULE)
            notes_vi.append(f"Nối thứ tự phụ thuộc **{pre_task.get('title')}** → **{dep_task.get('title')}** (P10).")
            default_replies.append(f"Đã nối thứ tự: xong **{pre_task.get('title')}** rồi mới làm **{dep_task.get('title')}**.")

        elif act == "UPDATE_PROFILE":
            pu = plan.profile_update
            if pu is None:
                return None
            comm = work_profile.model_dump(mode="json")
            s_start = _normalize_hhmm(pu.sleep_start) or comm["sleep_schedule"]["daily_start_time"]
            s_end = _normalize_hhmm(pu.sleep_end) or comm["sleep_schedule"]["daily_end_time"]
            diff_min = (_hhmm_to_min(s_end) - _hhmm_to_min(s_start)) % 1440 or 1440
            if diff_min < 360:
                return _rollback(
                    _non_applied(
                        status="NEEDS_CLARIFICATION",
                        intent="UPDATE_PROFILE_HABIT",
                        reply_vi=(
                            f"Giờ ngủ {s_start}–{s_end} ({diff_min / 60:.1f} tiếng) ngắn hơn mức tối thiểu 6 tiếng/đêm."
                        ),
                        profile=profile,
                        tasks_raw=tasks_raw,
                        pinned_raw=pinned_raw,
                        t0=t0,
                        meta=meta,
                    )
                )
            prev_buf = (comm.get("sleep_schedule") or {}).get("wake_up_buffer_min")
            comm["sleep_schedule"] = SleepSchedule(
                daily_start_time=s_start,
                daily_end_time=s_end,
                is_hard_lock=True,
                **({"wake_up_buffer_min": int(prev_buf)} if prev_buf is not None else {}),
            ).model_dump(mode="json")

            focus_updated = False
            if pu.focus_preference and pu.focus_preference.upper() in _VALID_FOCUS:
                fp = pu.focus_preference.upper()
                comm["focus_preference"] = fp
                comm["energy_profile"] = CircadianEnergyProfile.from_preference(fp).model_dump(mode="json")
                focus_updated = True

            period_levels_in = {
                "morning_level": getattr(pu, "morning_level", None),
                "afternoon_level": getattr(pu, "afternoon_level", None),
                "evening_level": getattr(pu, "evening_level", None),
                "night_level": getattr(pu, "night_level", None),
            }
            valid_period_levels = {
                k: max(1, min(3, int(v)))
                for k, v in period_levels_in.items()
                if v is not None
            }
            if valid_period_levels:
                base_ep = (
                    dict(comm["energy_profile"])
                    if focus_updated or isinstance(comm.get("energy_profile"), dict)
                    else work_profile.get_energy_profile().model_dump(mode="json")
                )
                base_ep.update(valid_period_levels)
                period_to_field = {
                    "MORNING": "morning_level",
                    "AFTERNOON": "afternoon_level",
                    "EVENING": "evening_level",
                }
                best_period = max(
                    (
                        (
                            p,
                            (
                                int(base_ep.get(fld, 2)),
                                1 if fld in valid_period_levels else 0,
                            ),
                        )
                        for p, fld in period_to_field.items()
                    ),
                    key=lambda x: x[1],
                )[0]
                if (
                    not pu.focus_preference
                    and base_ep.get("morning_level") == base_ep.get("afternoon_level") == base_ep.get("evening_level")
                ):
                    best_period = "BALANCED"
                base_ep["focus_preference"] = best_period
                comm["energy_profile"] = base_ep
                comm["focus_preference"] = best_period
                focus_updated = True

            est_updated = False
            if pu.estimate_habit and pu.estimate_habit.upper() in {"RARELY", "SOMETIMES", "OFTEN"}:
                eh = pu.estimate_habit.upper()
                a_light, a_heavy = alphas_for_estimate_habit(eh)
                comm["estimate_habit"] = eh
                comm["buffer_mode"] = "COGNITIVE_LOAD"
                comm["alpha_light"] = a_light
                comm["alpha_heavy"] = a_heavy
                est_updated = True

            rhythm_updated = False
            raw_rhythm = str(getattr(pu, "default_work_rhythm", None) or "").strip().upper()
            if raw_rhythm in {"LIGHT", "BALANCED", "FLOW"}:
                comm["default_work_rhythm"] = raw_rhythm
                rhythm_updated = True

            pacing_updated = False
            raw_pacing = str(getattr(pu, "pacing_style", None) or "").strip().upper()
            if raw_pacing in {"EARLY_FINISH", "EVEN_SPREAD", "DEADLINE_DRIVEN"}:
                comm["pacing_style"] = raw_pacing
                pacing_updated = True

            recovery_updated = False
            raw_recovery = str(getattr(pu, "recovery_style", None) or "").strip().upper()
            if raw_recovery in {"SHORT_BREAK", "MODERATE_BREAK", "SEPARATE_SESSION"}:
                comm["recovery_style"] = raw_recovery
                recovery_updated = True

            if rhythm_updated or pacing_updated or recovery_updated:
                bio_meta = dict(comm.get("bio_quiz_meta") or {})
                if rhythm_updated:
                    bio_meta["work_rhythm"] = comm["default_work_rhythm"]
                if pacing_updated:
                    bio_meta["pacing_style"] = comm["pacing_style"]
                if recovery_updated:
                    bio_meta["recovery_style"] = comm["recovery_style"]
                comm["bio_quiz_meta"] = bio_meta

            habits_list = list(comm.get("personal_habits") or [])
            fixed_from_habit_msg: Optional[str] = None
            upserted_habit_msg: Optional[str] = None
            if pu.remove_habit_name:
                rem_norm = _strip_accents(pu.remove_habit_name).lower()
                habits_list = [h for h in habits_list if rem_norm not in _strip_accents(h.get("name", "")).lower()]
            if pu.add_habit_name:
                # If the user gave an explicit clock hour (e.g. "Học bài mỗi ngày vào 21h, kéo dài 2 tiếng")
                # on the habit clause itself (never borrowing deadlines from other tasks in multi-item prompts),
                # store it as a FixedEvent at that exact clock interval instead of a flexible PersonalHabit!
                habit_clauses = _split_raw_batch_clauses(raw_prompt or "")
                if len(habit_clauses) >= 2:
                    habit_src_raw = _find_matching_batch_clause(habit_clauses, pu.add_habit_name) or ""
                else:
                    habit_src_raw = raw_prompt or ""
                norm_raw = _strip_accents(habit_src_raw).lower()
                norm_no_dl = re.sub(r"\b(?:han|deadline|truoc|before|by|nop)\b[^.;\n]*", " ", norm_raw)
                cleaned_raw = _strip_duration_h_tokens(norm_no_dl)
                ev_s, ev_e = _extract_time_range(cleaned_raw)
                if not (ev_s and ev_e) and cleaned_raw.strip():
                    m_clk = re.search(
                        r"\b(\d{1,2})\s*(?::|h|gio|g)\s*(\d{1,2}|ruoi)?\s*(am|pm)?\s*(sang|trua|chieu|toi|dem)?\b",
                        cleaned_raw,
                    )
                    if m_clk:
                        s_parsed = _parse_clock_token(m_clk.group(1), m_clk.group(2), m_clk.group(3), m_clk.group(4))
                        if s_parsed:
                            sh_p, sm_p = map(int, s_parsed.split(":"))
                            if 1 <= sh_p <= 11 and re.search(r"\b(?:chieu|toi|dem)\b", cleaned_raw) and not re.search(r"\b(?:sang|am)\b", cleaned_raw):
                                s_parsed = f"{sh_p + 12:02d}:{sm_p:02d}"
                            dur_p, dur_inf = _extract_flexible_duration_min(norm_raw)
                            dur_use = int(dur_p) if (dur_p and not dur_inf) else int(pu.add_habit_dur or 60)
                            dur_use = max(15, round_up_to_15(dur_use))
                            s_min = _hhmm_to_min(s_parsed)
                            e_min = min(23 * 60 + 59, s_min + dur_use)
                            if e_min > s_min:
                                ev_s = s_parsed
                                ev_e = f"{e_min // 60:02d}:{e_min % 60:02d}"
                if ev_s and ev_e and _hhmm_to_min(ev_e) > _hhmm_to_min(ev_s):
                    rec_days = _extract_recurring_days(cleaned_raw)
                    day_val: Any = "ALL" if (not rec_days or rec_days == "ALL" or len(rec_days) == 7) else rec_days
                    days_to_check = list(WEEKDAYS) if day_val == "ALL" else list(day_val)
                    tmp_prof = CommitmentsProfile.model_validate(comm)
                    dur_ev_chk = max(15, round_up_to_15(_hhmm_to_min(ev_e) - _hhmm_to_min(ev_s)))
                    cur_blocks_raw = (payload.get("current_schedule") or {}).get("blocks") if isinstance(payload, dict) else None
                    overlap_resp = validate_fixed_interval_against_definition(
                        profile=tmp_prof,
                        pinned_raw=work_pins,
                        title=pu.add_habit_name.strip(),
                        days_to_check=days_to_check,
                        start_time=ev_s,
                        end_time=ev_e,
                        duration_min=dur_ev_chk,
                        now_day=now_day,
                        intent="ADD_RECURRING",
                        t0=t0,
                        meta=meta,
                        pending_draft={
                            "intent": "LLM_FOLLOWUP",
                            "target_kind": "FIXED_EVENT",
                            "partial_fixed_event": {
                                "title": pu.add_habit_name.strip(),
                                "day_of_week": day_val,
                                "category": "ACADEMIC_CLASS",
                            },
                        },
                        prompt_prefix=f"Thêm lịch lặp {pu.add_habit_name.strip()} ",
                        blocks_raw=cur_blocks_raw,
                        tasks_raw=work_tasks,
                    )
                    if overlap_resp is not None:
                        overlap_resp["updated_tasks"] = tasks_raw
                        return _rollback(overlap_resp)
                    new_ev = FixedEvent(
                        event_id=f"EV_{uuid.uuid4().hex[:6].upper()}",
                        title=pu.add_habit_name.strip(),
                        day_of_week=day_val,
                        start_time=ev_s,
                        end_time=ev_e,
                        category="ACADEMIC_CLASS",
                    ).model_dump(mode="json")
                    comm["fixed_events"] = list(comm.get("fixed_events") or []) + [new_ev]
                    fixed_from_habit_msg = f"Đã thêm lịch lặp **{pu.add_habit_name.strip()}** ({ev_s}–{ev_e})."
                    primary_intent = "ADD_RECURRING"
                else:
                    h_name_clean = pu.add_habit_name.strip()
                    habit_avoid_days = _normalize_avoid_days(getattr(pu, "add_habit_avoid_days", None))
                    existing_idx = next(
                        (
                            i
                            for i, h in enumerate(habits_list)
                            if _names_match_loosely(h_name_clean, h.get("name", ""))
                        ),
                        None,
                    )
                    if existing_idx is not None:
                        cur_h = dict(habits_list[existing_idx])
                        if pu.add_habit_window:
                            win_up = str(pu.add_habit_window).upper()
                            if win_up in _VALID_WINDOWS:
                                cur_h["preferred_window"] = win_up
                        if pu.add_habit_freq is not None:
                            cur_h["frequency_per_week"] = max(1, min(7, int(pu.add_habit_freq)))
                        if pu.add_habit_dur is not None:
                            cur_h["duration_min"] = max(15, round_up_to_15(int(pu.add_habit_dur)))
                        if habit_avoid_days:
                            cur_h["avoid_days"] = _normalize_avoid_days(
                                list(cur_h.get("avoid_days") or []) + habit_avoid_days
                            )
                        habits_list[existing_idx] = cur_h
                        affected_items.append({"kind": "habit", "id": str(cur_h.get("habit_id") or ""), "title": str(cur_h.get("name") or h_name_clean)})
                        upserted_habit_msg = f"thói quen **{cur_h.get('name') or h_name_clean}**"
                        if habit_avoid_days:
                            days_vi = ", ".join(_WEEKDAY_VI_MAP.get(d, d) for d in habit_avoid_days)
                            upserted_habit_msg += f" (tránh {days_vi})"
                    else:
                        win = str(pu.add_habit_window or "ANYTIME").upper()
                        if win not in _VALID_WINDOWS:
                            win = "ANYTIME"
                        new_h = PersonalHabit(
                            habit_id=f"HABIT_{uuid.uuid4().hex[:6].upper()}",
                            name=h_name_clean,
                            preferred_window=win,
                            frequency_per_week=max(1, min(7, int(pu.add_habit_freq or 3))),
                            duration_min=max(15, round_up_to_15(int(pu.add_habit_dur or 30))),
                            category="HABIT",
                            cognitive_load=1,
                            avoid_days=habit_avoid_days,
                        ).model_dump(mode="json")
                        habits_list.append(new_h)
                        affected_items.append({"kind": "habit", "id": str(new_h["habit_id"]), "title": h_name_clean})
                        upserted_habit_msg = f"thêm thói quen **{h_name_clean}**"
            else:
                upserted_habit_msg = None
            comm["personal_habits"] = habits_list
            work_profile = CommitmentsProfile.model_validate(comm)
            profile_changes: List[str] = []
            if pu.sleep_start or pu.sleep_end:
                profile_changes.append(f"giờ ngủ **{s_start}–{s_end}**")
            if focus_updated:
                profile_changes.append("khung giờ tập trung")
            if est_updated:
                profile_changes.append("thói quen ước lượng")
            if rhythm_updated:
                profile_changes.append("nhịp mỗi ca học")
            if pacing_updated:
                profile_changes.append("tiến độ hạn chót")
            if recovery_updated:
                profile_changes.append("nhịp nghỉ sau giờ học")
            if upserted_habit_msg and not fixed_from_habit_msg:
                profile_changes.append(upserted_habit_msg)
            if pu.remove_habit_name:
                profile_changes.append(f"xóa thói quen **{pu.remove_habit_name.strip()}**")
            notes_vi.append("Cập nhật giờ ngủ / thói quen cá nhân.")
            if fixed_from_habit_msg and not profile_changes:
                default_replies.append(fixed_from_habit_msg)
            elif fixed_from_habit_msg and profile_changes:
                default_replies.append(f"{fixed_from_habit_msg} Đã cập nhật {', '.join(profile_changes)}.")
            elif profile_changes:
                default_replies.append(f"Đã cập nhật {', '.join(profile_changes)}.")
            else:
                default_replies.append("Đã cập nhật cài đặt cá nhân.")

    # Flush SQLite completion logs ONLY after all compound steps succeeded (Fix A5 atomic rollback)
    if pending_completion_logs:
        last_log = None
        for log_kwargs in pending_completion_logs:
            try:
                last_log = append_completion_log(**log_kwargs)
            except Exception:
                last_log = None
        extra_fields["completion_log"] = last_log

    if affected_items:
        extra_fields["affected_items"] = affected_items
        task_affected_ids = [
            str(it["id"])
            for it in affected_items
            if it.get("kind") == "task" and it.get("id")
        ]
        if task_affected_ids and "target_task_ids" not in extra_fields:
            extra_fields["target_task_ids"] = list(dict.fromkeys(task_affected_ids))

    # Single-task ADD_TASKS gets exact task id on mutated_tid; batch stays None unless 1 task
    if len(affected_items) > 1 or (action == "ADD_TASKS" and len(created_ids) > 1 and len(ordered_actions) == 1):
        effective_mutated = None
    else:
        effective_mutated = mutated_tid

    return finalize_fn(
        intent=primary_intent,
        profile=work_profile,
        tasks_raw=work_tasks,
        pinned_raw=work_pins,
        completed_blocks=work_completed,
        mutated_task_id=effective_mutated,
        context_note_vi=plan.thinking_summary_vi or " · ".join(notes_vi),
        reply_vi=" ".join(default_replies) if default_replies else (plan.reply_vi or "Đã cập nhật lịch trình."),
        traced_task=traced_task,
        pattern_rules=pattern_rules or None,
        has_dag=has_any_dag,
        avoided_windows=avoided_all or None,
        parser_engine_used=model_used,
        parse_ms=parse_ms,
        extra_fields=extra_fields or None,
    )
