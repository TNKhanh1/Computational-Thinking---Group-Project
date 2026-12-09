"""
Conversational Schedule Modification & Anti-Echo Handler (`smartschedule.api.chat.schedule_edit_handler`).

Handles custom user edits over both unaccepted `PROPOSED_OPTIONS` bundles and live schedules
without ever turning a modification prompt into a duplicate `Task` (`DEF-6` Anti-Echo Guard):
  - Relative horizon compression/expansion ("chỉ làm trong 3 ngày thôi")
  - Day exclusions ("đừng xếp thứ 6, thứ 7", "tránh thứ 5")
  - Block/day relocations ("dời buổi thứ 7 sang tối thứ 5", "chuyển sang 19h-20h30 thứ 4")
  - Daily quota / session / window / splitting updates ("chia mỗi ngày 1 tiếng", "đổi sang buổi tối")
"""

from __future__ import annotations

import copy
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

from smartschedule.api.chat.thinking_stage import build_post_actions
from smartschedule.core.models import CommitmentsProfile
from smartschedule.core.task_tracer import (
    _ANAPHORA_RE,
    _PRONOUN_NO_FOLDED_RE,
    _PRONOUN_NO_RAW_RE,
    canonicalize_keywords,
    enrich_task_trace_metadata,
    extract_hidden_criteria_updates,
    resolve_target_task_from_prompt,
)
from smartschedule.core.utils import DAYS_OF_WEEK, parse_day_to_index, round_up_to_15
from smartschedule.nlp.clause_condenser import (
    _OFFLINE_NL,
    _WEEKDAY_VI_MAP,
    _date_iso_for_weekday,
    _extract_flexible_duration_min,
    _extract_time_range,
    _resolve_day_token,
)
from smartschedule.nlp.free_context_engine import extract_avoid_windows
from smartschedule.nlp.parser_controller import WEEKDAYS, _strip_accents
from smartschedule.nlp.temporal_normalizer import (
    extract_daily_quota_and_sessions,
    extract_relative_day_span,
)

_DAY_TOKEN_EXPR = (
    r"(?:ngay\s+)?(?:next\s+)?"
    r"(?:thu\s*(?:[2-7]|hai|ba|tu|nam|sau|bay)|t[2-7]|chu\s*nhat|cn|"
    r"hom\s*nay|ngay\s*mai|mai|ngay\s*kia|ngay\s*mot|"
    r"monday|mon|tuesday|tues?|wednesday|wed|thursday|thurs?|friday|fri|saturday|sat|sunday|sun)"
    r"(?:\s+tuan\s*(?:sau|toi))?"
)

_EXPLICIT_NEW_TASK_RE = re.compile(
    r"^\s*(?:them|tao|add|create)\s+(?:1|mot|a)?\s*(?:viec|cong\s*viec|task|nhiem\s*vu|lich\s*moi)\s+moi\b",
    re.IGNORECASE,
)

_EDIT_VERB_RE = re.compile(
    r"\b(?:sua|chinh|cap\s*nhat|dieu\s*chinh|thay\s*doi|doi\s*(?:lich|sang|thanh|ve|qua|buoi|gio|ngay|han)|"
    r"chuyen\s*(?:lich|sang|qua|ve|len|xuong|thanh|buoi|gio|ngay)|"
    r"doi\s+buoi|chuyen\s+buoi|xep\s*lai|sap\s*(?:xep\s*)?lai|chia\s*lai|gom\s*lai|don\s*lai|"
    r"rut\s*gon|goi\s*gon|lui\s*(?:lich|buoi|sang)|day\s*(?:len|sang)|bo\s*khoa|mo\s*khoa|"
    r"change|modify|edit|adjust|update|reschedule|rearrange|re-?schedule|compress|shorten|move|shift)\b",
    re.IGNORECASE,
)

_RELOCATE_NAMED_TASK_RE = re.compile(
    r"\b(?:chuyen|doi|lui|day)\s+(?!(?:no|it|that|this|(?:viec|task|cai)\s*(?:nay|do|vua\s*(?:tao|xep)))\s+(?:sang|qua|ve|len|xuong|thanh|vao|luc)\b)[^\n.;]{1,60}?\b(?:sang|qua|ve|len|xuong|thanh|vao|luc)\b",
    re.IGNORECASE,
)

_EXISTING_TASK_PLACE_RE = re.compile(
    r"\b(?:xep|dat|dua|bo\s*tri)\s+(?!(?:them|mot|1)\b)[^\n.;]{1,60}?\b(?:sang|qua|ve|vao|luc)\b",
    re.IGNORECASE,
)


def is_existing_task_placement_edit(
    prompt: str,
    tasks_raw: Optional[List[Dict[str, Any]]],
    *,
    last_task_id: Optional[str] = None,
) -> bool:
    """
    Detect prompts such as 'Xếp Làm Lab vào 09:00-11:00 Thứ Ba' when 'Làm Lab' already exists
    in `tasks_raw`, avoiding duplicate task creation.
    """
    if not tasks_raw:
        return False
    raw = str(prompt or "").strip()
    norm = _strip_accents(raw).lower()
    if not norm or re.match(r"^\s*(?:them|tao|add|create)\b", norm):
        return False
    if not _EXISTING_TASK_PLACE_RE.search(norm):
        return False
    try:
        from smartschedule.api.chat.disruption_chat import is_disruption_intent

        if is_disruption_intent(raw):
            return False
    except Exception:
        pass
    trace = resolve_target_task_from_prompt(raw, tasks_raw, last_task_id=last_task_id)
    return bool(trace.get("matched") and float(trace.get("confidence") or 0.0) >= 0.70)

_CRITIQUE_RE = re.compile(
    r"\b(?:minh\s+(?:noi|bao)(?:\s+la)?|minh\s+muon\s+la|y\s+minh\s+la|sao\s+lai\s+(?:xep|chia|keo)|"
    r"khong\s+phai(?:\s+vay|\s+the)?|chi\s+(?:lam|hoc|xep|chia)\s+trong|chi\s+trong\s+\d+|"
    r"i\s+meant|i\s+said|why\s+did\s+you\s+(?:put|schedule|divide|split)|"
    r"instead\s+of|keep\s+it\s+within|compress\s+into|don'?t\s+(?:put|schedule)\s+(?:on|in))\b",
    re.IGNORECASE,
)

_ADD_NEW_WORK_CUE_RE = re.compile(
    r"(?:^\s*(?:them|tao|xep\s+them|dat\s+them|len\s+lich\s+them|bo\s+sung|"
    r"hay\s+de\s+nghi(?:\s+phuong\s+an)?\s+cho|add|create|schedule\s+(?:a|an|new|another))\b|"
    r"\b(?:minh|toi|em)?\s*(?:co|dang\s+co|phat\s+sinh)\s+them\s+(?:\d+\s*)?(?:viec|cong\s*viec|task|nhiem\s*vu|bai|de|thoi\s*quen)\b|"
    r"\b(?:them|bo\s+sung|duy\s+tri)\s+(?:\d+\s*)?(?:viec|cong\s*viec|task|nhiem\s*vu|thoi\s*quen)\b)",
    re.IGNORECASE,
)

def _mask_non_day_homographs(raw: str) -> str:
    """Protect accented 'đúng' (correct) and 'thứ tự' (order) from folding into 'đừng' / 'Thứ Tư'."""
    safe_raw = re.sub(r"\bđúng\b", " chinh_xac ", str(raw or ""), flags=re.IGNORECASE)
    safe_raw = re.sub(r"\bthứ\s*tự\b", " trinh_tu ", safe_raw, flags=re.IGNORECASE)
    out = _strip_accents(safe_raw).lower()
    out = re.sub(
        r"\b(?:chinh_xac|lam|xep|sap\s*xep|theo)\s+thu\s+tu\b",
        " theo trinh_tu ",
        out,
        flags=re.IGNORECASE,
    )
    return out

_NEG_DAY_EXCLUSION_RE = re.compile(
    rf"\b(?:dung|khong|ko|tranh|ne|bo|tru|don'?t|avoid|skip|not)\b[^.,;\n]{{0,20}}?\b{_DAY_TOKEN_EXPR}\b",
    re.IGNORECASE,
)

_NON_SUBJECT_FILLER_KW: frozenset[str] = frozenset(
    {
        "moi", "noi", "thoi", "nua", "lai", "khac", "cap", "giao",
        "dieu", "truoc", "sau", "het", "xong", "chi", "duoc", "roi",
        "vay", "the",
    }
)

_RELOCATION_RE = re.compile(
    rf"\b(?:buoi|lich|phan|ca|tiet|block|session)?\s*(?:sang|chieu|toi)?\s*(?P<src>{_DAY_TOKEN_EXPR})\s+"
    rf"(?:sang|qua|ve|len|xuong|thanh|to|into)\s+"
    rf"(?:(?P<dst_win>(?:buoi\s+)?(?:sang|chieu|toi|dem|morning|afternoon|evening|night))\s*)?"
    rf"(?P<dst>{_DAY_TOKEN_EXPR}|(?:\d{{1,2}}\s*(?::|h|gio)[^\n,;]*))",
    re.IGNORECASE,
)

_ALL_SCOPE_RE = re.compile(
    r"\b(?:tat\s*ca|toan\s*bo|het\s+(?:cac|nhung)?\s*(?:viec|task|buoi)|ca\s+lich|all\s+tasks?|everything)\b",
    re.IGNORECASE,
)

_CLEAR_AVOID_DAY_RE = re.compile(
    rf"\b(?:cho\s*phep|bo\s*(?:tranh|ne)|xep\s*lai\s*vao|allow)\b[^.;\n]{{0,25}}?\b(?P<day>{_DAY_TOKEN_EXPR})\b",
    re.IGNORECASE,
)

_DAY_PATTERNS_ORDERED: Tuple[Tuple[str, str], ...] = (
    (r"\b(?:thu\s*(?:2|hai)|t2|monday|mon)\b", "Monday"),
    (r"\b(?:thu\s*(?:3|ba)|t3|tuesday|tue)\b", "Tuesday"),
    (r"\b(?:thu\s*(?:4|tu)|t4|wednesday|wed)\b", "Wednesday"),
    (r"\b(?:thu\s*(?:5|nam)|t5|thursday|thu)\b", "Thursday"),
    (r"\b(?:thu\s*(?:6|sau)|t6|friday|fri)\b", "Friday"),
    (r"\b(?:thu\s*(?:7|bay)|t7|saturday|sat)\b", "Saturday"),
    (r"\b(?:chu\s*nhat|cn|sunday|sun)\b", "Sunday"),
)


def _extract_day_labels_in_fragment(frag_norm: str, now_day: str) -> List[str]:
    out: List[str] = []
    if not frag_norm:
        return out
    has_next = bool(re.search(r"\b(?:tuan\s*(?:sau|toi)|next)\b", frag_norm))
    for pat, wd in _DAY_PATTERNS_ORDERED:
        if re.search(pat, frag_norm):
            lbl = f"Next {wd}" if has_next else wd
            if lbl not in out:
                out.append(lbl)
    # Also support "thứ 6, 7" / "thứ 6 và 7"
    seq_m = re.search(r"\b(?:thu|t)\s*([2-7](?:\s*(?:,|va|&|-)\s*[2-7])+)", frag_norm)
    if seq_m:
        num_map = {
            "2": "Monday",
            "3": "Tuesday",
            "4": "Wednesday",
            "5": "Thursday",
            "6": "Friday",
            "7": "Saturday",
        }
        for d in re.findall(r"[2-7]", seq_m.group(0)):
            wd = num_map.get(d)
            if wd:
                lbl = f"Next {wd}" if has_next else wd
                if lbl not in out:
                    out.append(lbl)
    if not out:
        tok = _resolve_day_token(frag_norm, now_day)
        if tok:
            out.append(tok)
    return out


def _extract_excluded_days(prompt: str, now_day: str) -> List[str]:
    norm = _mask_non_day_homographs(prompt or "")
    # Ignore non-day constraint negations such as "không cắt nhỏ" / "không chia nhỏ" / "không tách"
    norm = re.sub(
        r"\b(?:khong|ko)\s+(?:cat(?:\s+nho)?|chia(?:\s+nho)?|tach(?:\s+nho)?|gian\s*doan|ngat(?:\s+quang)?)\b",
        " ",
        norm,
        flags=re.IGNORECASE,
    )
    excluded: List[str] = []
    for m in re.finditer(
        r"\b(?:dung|khong(?:\s+(?:xep|lam|hoc|chia))?|ko(?:\s+(?:xep|lam|hoc))?|tranh|ne|bo|tru|don'?t\s+(?:put|schedule)|avoid|skip|not\s+on)\b([^.;\n]{1,55})",
        norm,
    ):
        frag = m.group(1)
        # Stop at destination / deadline cues ("hạn 22h Chủ Nhật", "sang thứ 5")
        frag = re.split(r"\b(?:han|deadline|truoc|before|by|nop|sang|qua|ve|len|de\s+lam|thay\s+vao)\b", frag)[0]
        for lbl in _extract_day_labels_in_fragment(frag, now_day):
            if lbl not in excluded:
                excluded.append(lbl)
    return excluded


def _extract_session_window(norm_text: str) -> Optional[str]:
    if re.search(r"\b(?:buoi\s*sang|sang\s+som|vao\s+sang|sang|morning)\b", norm_text):
        return "MORNING"
    if re.search(r"\b(?:buoi\s*chieu|vao\s+chieu|chieu|afternoon)\b", norm_text):
        return "AFTERNOON"
    if re.search(r"\b(?:buoi\s*toi|vao\s+toi|toi|dem|evening|night)\b", norm_text):
        return "EVENING"
    return None


def _is_distinct_new_task_prompt(
    raw: str,
    norm: str,
    tasks_raw: Optional[List[Dict[str, Any]]] = None,
    *,
    last_task_id: Optional[str] = None,
) -> bool:
    """True when `prompt` clearly introduces a brand-new/different task rather than modifying existing ones."""
    safe_norm = _mask_non_day_homographs(raw)
    explicit_existing_ref = bool(
        re.search(
            r"\b(?:viec\s*(?:do|nay|vua)|task\s*(?:do|nay|vua)|lich\s*(?:nay|do|vua)|phuong\s*an|buoi\s+thu)\b",
            safe_norm,
        )
    )
    if (
        _ADD_NEW_WORK_CUE_RE.search(safe_norm)
        and not explicit_existing_ref
        and not _CRITIQUE_RE.search(safe_norm)
        and not _RELOCATION_RE.search(safe_norm)
        and not _EDIT_VERB_RE.search(safe_norm)
    ):
        return True

    if (
        _ANAPHORA_RE.search(norm)
        or _PRONOUN_NO_RAW_RE.search(raw)
        or _PRONOUN_NO_FOLDED_RE.search(norm)
        or _ALL_SCOPE_RE.search(norm)
        or _CRITIQUE_RE.search(norm)
    ):
        return False

    has_ref = bool(
        re.search(
            r"\b(?:no|viec\s*(?:do|nay|vua)|task\s*(?:do|nay|vua)|lich\s*(?:nay|do|vua)|phuong\s*an|buoi\s+thu)\b",
            norm,
        )
    )
    if has_ref:
        return False

    if tasks_raw:
        trace = resolve_target_task_from_prompt(raw, tasks_raw, last_task_id=last_task_id)
        if trace.get("matched") and float(trace.get("confidence") or 0.0) >= 0.45:
            return False

    starts_add = bool(
        re.match(
            r"^\s*(?:them|tao|xep\s+them|dat\s+them|len\s+lich\s+them|bo\s+sung|"
            r"hay\s+de\s+nghi(?:\s+phuong\s+an)?\s+cho|add|create|schedule\s+(?:a|an|new|another))\b",
            norm,
        )
    )
    if starts_add and not _RELOCATION_RE.search(norm):
        return True

    if not tasks_raw:
        return False

    existing_kw = {
        w
        for t in tasks_raw
        if isinstance(t, dict)
        for w in canonicalize_keywords(str(t.get("title") or ""))
    }
    prompt_kw = canonicalize_keywords(raw)
    unmatched_kw = [
        w
        for w in prompt_kw
        if w not in existing_kw and w not in _NON_SUBJECT_FILLER_KW
    ]

    dur_v, dur_inf = _extract_flexible_duration_min(norm)
    has_dur_or_range = (not dur_inf and dur_v is not None) or (_extract_time_range(norm) != (None, None))
    switch_m = re.search(
        r"\b(?:doi\s+(?:sang|qua)|chuyen\s+(?:sang|qua)|sang|qua)\s+"
        r"(?:hoc|on(?:\s+thi)?|lam|viet|doc|code|tap|luyen|xep)\s+([a-z0-9 ]{2,40})",
        norm,
    )
    has_switch_activity = False
    if switch_m:
        # Exclude pure schedule-parameter fillers (e.g. "làm buổi tối", "học mỗi ngày 1 tiếng")
        tail_tokens = [
            tok
            for tok in re.findall(r"[a-z0-9]+", switch_m.group(1))
            if not tok.isdigit()
            and tok
            not in {
                "buoi", "sang", "trua", "chieu", "toi", "dem", "khuya", "som", "muon",
                "nay", "mai", "mot", "kia", "thu", "chu", "nhat", "ngay", "tuan",
                "lien", "tach", "nho", "moi", "phut", "tieng", "gio", "trong", "vao",
                "luc", "tu", "den", "toi", "truoc", "sau", "han", "cho", "minh", "no",
            }
        ]
        existing_raw_words = {
            w
            for t in tasks_raw
            if isinstance(t, dict)
            for w in re.findall(r"[a-z0-9]+", _strip_accents(str(t.get("title") or "")).lower())
        }
        if any(tok not in existing_raw_words for tok in tail_tokens):
            has_switch_activity = True

    if not unmatched_kw and not has_switch_activity:
        return False

    return bool(has_dur_or_range or has_switch_activity)


def is_schedule_modification_prompt(
    prompt: str,
    *,
    has_tasks_or_proposal: bool,
    tasks_raw: Optional[List[Dict[str, Any]]] = None,
    last_task_id: Optional[str] = None,
) -> bool:
    """
    Detect whether `prompt` is editing/refining an existing schedule or pending proposal (`DEF-6`),
    rather than creating a brand-new unrelated task.
    """
    if not has_tasks_or_proposal:
        return False
    raw = str(prompt or "").strip()
    if not raw:
        return False
    norm = _strip_accents(raw).lower()

    if re.search(
        r"\b(?:gio\s*(?:ngu|di\s*ngu|thuc\s*day|day)|di\s*ngu|thuc\s*day|giac\s*ngu|sleep\s*(?:schedule|time)|nhip\s*sinh\s*hoc|cu\s*dem|day\s*som)\b",
        norm,
    ):
        return False

    try:
        from smartschedule.api.chat.disruption_chat import is_disruption_intent

        if is_disruption_intent(raw):
            return False
    except Exception:
        pass

    if _EXPLICIT_NEW_TASK_RE.match(norm) and not _EDIT_VERB_RE.search(norm) and not _CRITIQUE_RE.search(norm):
        return False

    # Pure add-prefixed prompts or clear new-subject task prompts remain ADD_TASK
    if _is_distinct_new_task_prompt(raw, norm, tasks_raw, last_task_id=last_task_id):
        return False

    starts_add = bool(re.match(r"^\s*(?:them|tao|xep\s+them|dat\s+them|bo\s+sung|add|create)\b", norm))
    has_anaphora_or_ref = bool(
        re.search(r"\b(?:no|viec\s*(?:do|nay|vua)|task\s*(?:do|nay|vua)|lich\s*(?:nay|do|vua)|phuong\s*an|buoi\s+thu)\b", norm)
    )
    if starts_add and not has_anaphora_or_ref and not _CRITIQUE_RE.search(norm) and not _RELOCATION_RE.search(norm):
        return False

    if _CRITIQUE_RE.search(norm):
        return True
    safe_norm = _mask_non_day_homographs(raw)
    if _RELOCATION_RE.search(safe_norm):
        return True
    if _NEG_DAY_EXCLUSION_RE.search(safe_norm) and not starts_add:
        return True
    if _EDIT_VERB_RE.search(norm):
        return True
    if (
        _RELOCATE_NAMED_TASK_RE.search(norm)
        and not starts_add
        and not re.search(
            r"\b(?:deadline|han\s*(?:chot|nop)|con\s*lai|lam\s*tiep|moi\s*lam\s*(?:duoc|xong)|uoc\s*luong)\b",
            norm,
        )
    ):
        return True
    # Short follow-up refinement when modifying proposal/task without repeating title
    if re.search(
        r"^\s*(?:chi\s+(?:xep|lam|hoc)|doi\s+sang|chuyen\s+sang|chia\s+(?:moi\s+ngay|thanh|lai)|"
        r"tach\s+(?:thanh|lam)|lam\s+lien|khong\s+chia\s+nho|goi\s+gon)\b",
        norm,
    ):
        return True
    return False


def _day_matches_block(block_day: str, target_day: str) -> bool:
    bd = str(block_day or "").strip()
    td = str(target_day or "").strip()
    if not bd or not td:
        return False
    if bd.lower() == td.lower():
        return True
    try:
        return parse_day_to_index(bd) % 7 == parse_day_to_index(td) % 7
    except Exception:
        return False


def resolve_modification_targets(
    prompt: str,
    tasks_raw: List[Dict[str, Any]],
    *,
    now_day: str,
    current_schedule: Optional[Dict[str, Any]] = None,
    pending_target_ids: Optional[List[str]] = None,
    last_task_id: Optional[str] = None,
    is_pending_proposal_edit: bool = False,
) -> Dict[str, Any]:
    """
    6-Tier Target Resolution Hierarchy for conversational schedule modifications:
      1. Explicit task keyword/hash trace match
      2. Scheduled-block day/window lookup (e.g. "dời buổi thứ 7 sang thứ 5")
      3. Active pending proposal target_task_ids
      4. Explicit all-tasks scope ("tất cả", "toàn bộ", "all tasks")
      5. Valid `last_task_id`
      6. Sole task in workspace (`len(tasks_raw) == 1`)
    """
    valid_ids = {str(t.get("task_id") or "") for t in tasks_raw if isinstance(t, dict) and t.get("task_id")}
    if not valid_ids:
        return {"matched": False, "ambiguous": False, "target_ids": [], "candidates": []}

    # Tier 1: Explicit task title/trace match
    trace = resolve_target_task_from_prompt(prompt, tasks_raw, last_task_id=last_task_id)
    if trace.get("matched") and float(trace.get("confidence") or 0.0) >= 0.55 and trace.get("task_id") in valid_ids:
        return {
            "matched": True,
            "ambiguous": False,
            "target_ids": [str(trace["task_id"])],
            "tier": "TRACE_MATCH",
            "candidates": [],
        }

    # Tier 2: Scheduled-block day lookup from relocation source day or mentioned block day
    norm = _mask_non_day_homographs(prompt or "")
    blocks = list((current_schedule or {}).get("blocks") or [])
    src_days: List[str] = []
    m_reloc = _RELOCATION_RE.search(norm)
    if m_reloc:
        src_tok = _resolve_day_token(m_reloc.group("src"), now_day)
        if src_tok:
            src_days.append(src_tok)
    if not src_days and re.search(
        r"\b(?:buoi|phan|ca|block|session)\b(?!\s*(?:/|moi|mot|1)?\s*(?:tuan|ngay|thang)\b)",
        re.sub(r"\b\d+\s*buoi\s*(?:/|moi|mot|1)?\s*(?:tuan|ngay|thang)\b", " ", norm),
    ):
        src_days.extend(_extract_day_labels_in_fragment(norm, now_day))

    if src_days and blocks:
        matched_tids: List[str] = []
        matched_bids: List[str] = []
        for blk in blocks:
            if not isinstance(blk, dict):
                continue
            b_tid = str(blk.get("task_id") or "")
            if b_tid not in valid_ids:
                continue
            if any(_day_matches_block(str(blk.get("day") or ""), sd) for sd in src_days):
                if b_tid not in matched_tids:
                    matched_tids.append(b_tid)
                if blk.get("block_id"):
                    matched_bids.append(str(blk["block_id"]))
        if matched_tids:
            return {
                "matched": True,
                "ambiguous": False,
                "target_ids": matched_tids,
                "matched_block_ids": matched_bids,
                "source_days": src_days,
                "tier": "BLOCK_DAY_MATCH",
                "candidates": [],
            }

    # Guard against hijacking a brand-new task prompt onto an old pending or last_task_id target
    if _is_distinct_new_task_prompt(prompt, norm, tasks_raw, last_task_id=last_task_id):
        cands = trace.get("candidates") or [
            {"task_id": t.get("task_id"), "title": t.get("title"), "trace_hash": t.get("trace_hash")}
            for t in tasks_raw[:5]
            if isinstance(t, dict)
        ]
        return {"matched": False, "ambiguous": True, "new_task_suspected": True, "target_ids": [], "candidates": cands}

    # Tier 3: Pending proposal target_task_ids
    if is_pending_proposal_edit and pending_target_ids:
        pend_valid = [str(tid) for tid in pending_target_ids if str(tid) in valid_ids]
        if pend_valid:
            return {
                "matched": True,
                "ambiguous": False,
                "target_ids": pend_valid,
                "tier": "PENDING_PROPOSAL",
                "candidates": [],
            }

    # Tier 4: Explicit all-scope
    if _ALL_SCOPE_RE.search(norm):
        return {
            "matched": True,
            "ambiguous": False,
            "target_ids": [str(t["task_id"]) for t in tasks_raw if isinstance(t, dict) and t.get("task_id")],
            "tier": "ALL_SCOPE",
            "candidates": [],
        }

    # Tier 5: Valid last_task_id
    if last_task_id and str(last_task_id) in valid_ids:
        return {
            "matched": True,
            "ambiguous": False,
            "target_ids": [str(last_task_id)],
            "tier": "LAST_TASK",
            "candidates": [],
        }

    # Tier 6: Sole active task
    if len(tasks_raw) == 1 and tasks_raw[0].get("task_id"):
        return {
            "matched": True,
            "ambiguous": False,
            "target_ids": [str(tasks_raw[0]["task_id"])],
            "tier": "SOLE_TASK",
            "candidates": [],
        }

    cands = trace.get("candidates") or [
        {"task_id": t.get("task_id"), "title": t.get("title"), "trace_hash": t.get("trace_hash")}
        for t in tasks_raw[:5]
        if isinstance(t, dict)
    ]
    return {"matched": False, "ambiguous": True, "target_ids": [], "candidates": cands}


def apply_conversational_schedule_edit(
    *,
    prompt: str,
    profile: CommitmentsProfile,
    tasks_raw: List[Dict[str, Any]],
    pinned_raw: List[Dict[str, Any]],
    completed_blocks: Dict[str, Any],
    now_day: str,
    t0: float,
    finalize_fn: Callable[..., Dict[str, Any]],
    current_schedule: Optional[Dict[str, Any]] = None,
    pending_target_ids: Optional[List[str]] = None,
    last_task_id: Optional[str] = None,
    is_pending_proposal_edit: bool = False,
    past_time_checker: Optional[Callable[..., Optional[Dict[str, Any]]]] = None,
    parser_engine_used: Optional[str] = None,
    parse_ms: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Deterministically edit target task(s)/schedule constraints from a natural-language
    modification prompt and re-solve without ever creating a duplicate prompt-echo task.
    """
    res = resolve_modification_targets(
        prompt,
        tasks_raw,
        now_day=now_day,
        current_schedule=current_schedule,
        pending_target_ids=pending_target_ids,
        last_task_id=last_task_id,
        is_pending_proposal_edit=is_pending_proposal_edit,
    )
    if not res.get("matched"):
        cands = res.get("candidates") or []
        chips = [
            {"label": f"📌 {c['title']}", "prompt": f"[trace:{str(c.get('trace_hash') or '')[:8]}] {prompt}"}
            for c in cands
            if c.get("title")
        ]
        return {
            "status": "NEEDS_CLARIFICATION",
            "intent": "MODIFY_SCHEDULE",
            "new_task_suspected": bool(res.get("new_task_suspected")),
            "reply_vi": "Bạn muốn áp dụng thay đổi lịch này cho công việc nào?",
            "pending_draft": {"intent": "MODIFY_SCHEDULE", "original_prompt": prompt},
            "missing_fields": ["target_task"],
            "quick_chips": chips,
            "post_actions": build_post_actions(),
            "updated_commitments": profile.model_dump(mode="json"),
            "updated_tasks": tasks_raw,
            "updated_pinned_blocks": pinned_raw,
            "execution_time_ms": round((__import__("time").perf_counter() - t0) * 1000.0, 2),
        }

    target_ids = list(res["target_ids"])
    target_set = set(target_ids)
    norm = _strip_accents(prompt or "").lower()

    rel_span = extract_relative_day_span(prompt, now_day, profile=profile)
    quota = extract_daily_quota_and_sessions(
        prompt,
        span_days=rel_span.get("span_days") if rel_span else None,
    )
    excl_days = _extract_excluded_days(prompt, now_day)

    clear_days: List[str] = []
    for m_clr in _CLEAR_AVOID_DAY_RE.finditer(norm):
        for lbl in _extract_day_labels_in_fragment(m_clr.group("day"), now_day):
            if lbl not in clear_days:
                clear_days.append(lbl)

    reloc_src_days: List[str] = []
    reloc_dst_day: Optional[str] = None
    reloc_dst_win: Optional[str] = None
    reloc_clock_range: Tuple[Optional[str], Optional[str]] = (None, None)
    m_reloc = _RELOCATION_RE.search(norm)
    if m_reloc:
        s_tok = _resolve_day_token(m_reloc.group("src"), now_day)
        if s_tok:
            reloc_src_days.append(s_tok)
        dst_raw = m_reloc.group("dst") or ""
        dst_win_raw = m_reloc.group("dst_win") or ""
        reloc_dst_day = _resolve_day_token(dst_raw, now_day)
        reloc_dst_win = _extract_session_window(_strip_accents(f"{dst_win_raw} {dst_raw}").lower())
        reloc_clock_range = _extract_time_range(_strip_accents(dst_raw).lower())

    avoid_wins = extract_avoid_windows(prompt)
    hidden = extract_hidden_criteria_updates(prompt, focus_preference=profile.focus_preference)
    pref_win_explicit = hidden["updates"].get("preferred_window") or reloc_dst_win
    if not pref_win_explicit and not avoid_wins and re.search(r"\b(?:doi|chuyen|xep)\s+(?:sang|vao)\b", norm):
        pref_win_explicit = _extract_session_window(norm)

    # Explicit deadline update when prompt has no relative span, no relocation-only source, and no exclusion-only day
    explicit_dl_day: Optional[str] = None
    explicit_dl_time: Optional[str] = None
    single_start_anchor_hhmm: Optional[str] = None
    if rel_span is None and not m_reloc:
        # Strip negative-day clauses so "đừng xếp thứ 7" never sets deadline_day=Saturday
        pos_norm = re.sub(
            r"\b(?:dung|khong(?:\s+(?:xep|lam|hoc|chia))?|ko|tranh|ne|bo|tru|don'?t|avoid|skip|not\s+on)\b[^.;,\n]{0,45}",
            " ",
            norm,
        )
        d_cand, d_inf = _OFFLINE_NL.extract_deadline_day(pos_norm, now_day)
        if not d_inf and d_cand:
            explicit_dl_day = d_cand
        t_cand, t_inf, dl_is_explicit_dl, clk_is_anchor = _OFFLINE_NL.extract_clock_time(pos_norm)
        has_single_start_cue = bool(
            not t_inf
            and t_cand
            and not _extract_time_range(pos_norm)[0]
            and not dl_is_explicit_dl
            and not re.search(
                r"\b(?:deadline|han(?:\s*chot|\s*nop)?|truoc|before|by|nop)\b[^.;,\n]{0,35}\b(?:luc|vao|tu|\d)",
                pos_norm,
            )
            and (
                clk_is_anchor
                or re.search(r"\b(?:sang|qua|vao|luc|ve|tu)\b", pos_norm)
            )
        )
        if has_single_start_cue:
            single_start_anchor_hhmm = t_cand
        elif not t_inf and t_cand:
            explicit_dl_time = t_cand

    explicit_clock_range = reloc_clock_range if (reloc_clock_range[0] and reloc_clock_range[1]) else _extract_time_range(norm)
    dur_val, dur_inf = _extract_flexible_duration_min(norm)
    if quota.get("total_duration_min"):
        dur_val, dur_inf = int(quota["total_duration_min"]), False

    work_profile = profile
    work_tasks = [copy.deepcopy(t) for t in tasks_raw]
    changes_summary: List[str] = []
    has_forced_clock_edit = False
    forced_tids: List[str] = []

    for idx, t in enumerate(work_tasks):
        if str(t.get("task_id") or "") not in target_set:
            continue
        upd = dict(t)

        if rel_span is not None:
            if rel_span.get("start_after_day"):
                sa_iso = _date_iso_for_weekday(work_profile, str(rel_span["start_after_day"]))
                upd["start_after"] = f"{sa_iso}T06:30:00+07:00"
            if rel_span.get("deadline_day"):
                upd["deadline_day"] = str(rel_span["deadline_day"])
                upd["deadline_time"] = str(rel_span.get("deadline_time") or "23:59")
                upd["due"] = None
            if rel_span.get("max_days_span"):
                span_n = int(rel_span["max_days_span"])
                upd["max_days_span"] = span_n
                if span_n >= 2 and "is_splittable" not in hidden["updates"]:
                    upd["is_splittable"] = True
                    upd["target_chunk_count"] = upd.get("target_chunk_count") or span_n
            if rel_span.get("needs_14d") and int(getattr(work_profile, "horizon_days", 7) or 7) < 14:
                work_profile = work_profile.model_copy(update={"horizon_days": 14})
            changes_summary.append(
                f"gói gọn trong {rel_span.get('span_days') or ''} ngày (đến {_WEEKDAY_VI_MAP.get(upd.get('deadline_day', ''), upd.get('deadline_day', ''))})"
            )

        if explicit_dl_day:
            now_idx = WEEKDAYS.index(now_day) if now_day in WEEKDAYS else 0
            eff_dl = explicit_dl_day
            if eff_dl in WEEKDAYS and WEEKDAYS.index(eff_dl) < now_idx:
                eff_dl = f"Next {eff_dl}"
            upd["deadline_day"] = eff_dl
            upd["due"] = None
            if explicit_dl_time:
                upd["deadline_time"] = explicit_dl_time
            if eff_dl.startswith("Next ") and int(getattr(work_profile, "horizon_days", 7) or 7) < 14:
                work_profile = work_profile.model_copy(update={"horizon_days": 14})
            changes_summary.append(f"hạn chót {_WEEKDAY_VI_MAP.get(eff_dl, eff_dl)}")

        # Relocation: exclude source day(s) so solver moves off that day, and ensure destination day is reachable
        combined_excl = list(excl_days)
        for sd in reloc_src_days:
            if sd != reloc_dst_day and sd not in combined_excl:
                combined_excl.append(sd)

        if combined_excl or clear_days:
            cur_ad = [str(d) for d in (upd.get("avoid_days") or []) if str(d) not in clear_days]
            for d_ex in combined_excl:
                if d_ex not in cur_ad:
                    cur_ad.append(d_ex)
            upd["avoid_days"] = cur_ad
            if combined_excl:
                changes_summary.append(
                    "tránh " + ", ".join(_WEEKDAY_VI_MAP.get(d, d) for d in combined_excl)
                )

        if reloc_dst_day:
            try:
                dst_idx = parse_day_to_index(reloc_dst_day)
                cur_dl_idx = parse_day_to_index(str(upd.get("deadline_day") or "Sunday"))
                # Explicit block relocation ("dời buổi thứ 7 sang tối thứ 5"):
                # anchor destination day directly when non-splittable or moving single-day target.
                if not upd.get("is_splittable", True) or not rel_span:
                    dst_iso = _date_iso_for_weekday(work_profile, reloc_dst_day)
                    if not explicit_clock_range[0]:
                        win_bounds = {
                            "MORNING": ("06:30", "12:00"),
                            "AFTERNOON": ("12:00", "17:30"),
                            "EVENING": ("17:30", "23:59"),
                        }
                        sa_hhmm, dl_hhmm = win_bounds.get(
                            str(reloc_dst_win or ""),
                            ("00:00", str(upd.get("deadline_time") or "23:59")),
                        )
                        upd["start_after"] = f"{dst_iso}T{sa_hhmm}:00+07:00"
                        upd["deadline_time"] = dl_hhmm
                    else:
                        upd["start_after"] = f"{dst_iso}T00:00:00+07:00"
                    upd["deadline_day"] = reloc_dst_day
                    upd["due"] = None
                elif dst_idx > cur_dl_idx:
                    upd["deadline_day"] = reloc_dst_day
                    upd["due"] = None
                if reloc_dst_day.startswith("Next ") and int(getattr(work_profile, "horizon_days", 7) or 7) < 14:
                    work_profile = work_profile.model_copy(update={"horizon_days": 14})
            except Exception:
                pass
            if reloc_dst_day in (upd.get("avoid_days") or []):
                upd["avoid_days"] = [d for d in upd["avoid_days"] if d != reloc_dst_day]
            changes_summary.append(f"chuyển sang {_WEEKDAY_VI_MAP.get(reloc_dst_day, reloc_dst_day)}")

        if quota.get("per_day_duration_min") and not rel_span:
            # Compute span from existing task start_after -> deadline_day
            try:
                s_idx = (
                    parse_day_to_index(str(upd.get("start_after") or now_day).split("T")[0])
                    if not str(upd.get("start_after") or "").startswith("20")
                    else WEEKDAYS.index(now_day)
                )
            except Exception:
                s_idx = WEEKDAYS.index(now_day) if now_day in WEEKDAYS else 0
            try:
                e_idx = parse_day_to_index(str(upd.get("deadline_day") or now_day))
            except Exception:
                e_idx = s_idx
            eff_days = max(1, min(14, int(upd.get("max_days_span") or (e_idx - s_idx + 1))))
            upd["duration_min"] = max(15, round_up_to_15(int(quota["per_day_duration_min"]) * eff_days))
            upd["is_splittable"] = eff_days >= 2
            upd["target_chunk_count"] = eff_days
            changes_summary.append(f"{quota['per_day_duration_min']}p/ngày (tổng {upd['duration_min']}p)")
        elif not dur_inf and dur_val is not None:
            upd["duration_min"] = max(15, round_up_to_15(int(dur_val)))
            changes_summary.append(f"thời lượng {upd['duration_min']}p")

        if quota.get("target_chunk_count") and int(quota["target_chunk_count"]) >= 2:
            upd["is_splittable"] = True
            upd["target_chunk_count"] = int(quota["target_chunk_count"])

        eff_s_t, eff_e_t = explicit_clock_range
        if not (eff_s_t and eff_e_t) and single_start_anchor_hhmm:
            sh_a, sm_a = map(int, single_start_anchor_hhmm.split(":"))
            dur_anchor = max(15, round_up_to_15(int(upd.get("duration_min") or 60)))
            end_min_a = sh_a * 60 + sm_a + dur_anchor
            if end_min_a <= 23 * 60 + 59 and end_min_a > (sh_a * 60 + sm_a):
                eff_s_t = single_start_anchor_hhmm
                eff_e_t = f"{end_min_a // 60:02d}:{end_min_a % 60:02d}"

        if eff_s_t and eff_e_t and (reloc_dst_day or explicit_dl_day or len(target_ids) == 1 or single_start_anchor_hhmm):
            s_t, e_t = eff_s_t, eff_e_t
            anchor_day = reloc_dst_day or explicit_dl_day or str(upd.get("deadline_day") or now_day)
            day_iso = _date_iso_for_weekday(work_profile, anchor_day)
            if not upd.get("is_splittable", True) or not rel_span:
                from smartschedule.api.chat.brain_executor import validate_fixed_interval_against_definition

                sh_e, sm_e = map(int, s_t.split(":"))
                eh_e, em_e = map(int, e_t.split(":"))
                dur_e = max(15, round_up_to_15((eh_e * 60 + em_e) - (sh_e * 60 + sm_e)))
                overlap_edit = validate_fixed_interval_against_definition(
                    title=str(upd.get("title") or "công việc"),
                    days_to_check=[anchor_day],
                    start_time=s_t,
                    end_time=e_t,
                    duration_min=dur_e,
                    profile=work_profile,
                    pinned_raw=pinned_raw,
                    now_day=now_day,
                    intent="MODIFY_SCHEDULE",
                    t0=t0,
                    meta=None,
                    exclude_task_id=str(upd.get("task_id") or ""),
                    blocks_raw=(current_schedule or {}).get("blocks") if isinstance(current_schedule, dict) else None,
                    tasks_raw=tasks_raw,
                    pending_draft={
                        "intent": "LLM_FOLLOWUP",
                        "action": "UPDATE_TASK",
                        "pending_task_update": {
                            "target_task_id": str(upd.get("task_id") or ""),
                            "target_title_hint": str(upd.get("title") or ""),
                        },
                    },
                    prompt_prefix=f"Chuyển {upd.get('title') or 'công việc'} sang ",
                )
                if overlap_edit is not None:
                    overlap_edit["updated_tasks"] = tasks_raw
                    return overlap_edit
                upd["start_after"] = f"{day_iso}T{s_t}:00+07:00"
                upd["deadline_day"] = anchor_day
                upd["deadline_time"] = e_t
                upd["duration_min"] = dur_e
                upd["buffer_mode"] = "NONE"
                upd["is_splittable"] = False
                upd["due"] = None
                changes_summary.append(f"khung {s_t}–{e_t}")
                has_forced_clock_edit = True
                if upd.get("task_id") and str(upd["task_id"]) not in forced_tids:
                    forced_tids.append(str(upd["task_id"]))

        if past_time_checker is not None and (explicit_dl_day or explicit_dl_time or reloc_dst_day or (eff_s_t and eff_e_t)):
            has_ew = bool(eff_s_t and eff_e_t)
            past_resp = past_time_checker(
                intent="ADJUST_DEADLINE",
                title=str(upd.get("title") or "công việc"),
                target_day=str(upd.get("deadline_day") or now_day),
                deadline_time=str(upd.get("deadline_time") or "23:59"),
                start_time=eff_s_t if has_ew else None,
                end_time=eff_e_t if has_ew else None,
                has_explicit_window=has_ew,
                profile=work_profile,
                now_day=now_day,
                draft={
                    "intent": "ADJUST_DEADLINE",
                    "target_task_id": str(upd.get("task_id") or ""),
                    "title": str(upd.get("title") or ""),
                },
                tasks_raw=tasks_raw,
                pinned_raw=pinned_raw,
                t0=t0,
            )
            if past_resp is not None:
                return past_resp

        if avoid_wins:
            cur_aw = list(upd.get("avoid_windows") or [])
            for w in avoid_wins:
                if w not in cur_aw:
                    cur_aw.append(w)
            upd["avoid_windows"] = cur_aw
            if upd.get("preferred_window") in cur_aw:
                upd["preferred_window"] = "ANYTIME"
            changes_summary.append("tránh buổi " + ", ".join(avoid_wins))

        if pref_win_explicit and pref_win_explicit not in (upd.get("avoid_windows") or []):
            upd["preferred_window"] = pref_win_explicit
            changes_summary.append(f"ưu tiên {pref_win_explicit}")

        for hk, hv in hidden["updates"].items():
            if hk == "preferred_window" and hv in (upd.get("avoid_windows") or []):
                continue
            upd[hk] = hv
        if hidden["updates"].get("is_splittable") is False:
            upd["min_chunk_min"] = max(15, int(upd.get("duration_min") or 60))
            upd["max_chunk_min"] = max(180, upd["min_chunk_min"])
            upd["target_chunk_count"] = 1

        upd = enrich_task_trace_metadata(upd)
        work_tasks[idx] = upd

    # Unpin any previously pinned blocks belonging to modified tasks so the solver moves them freely
    work_pins = [p for p in (pinned_raw or []) if str(p.get("task_id") or "") not in target_set]
    dedup_changes = list(dict.fromkeys(changes_summary)) or ["cập nhật ràng buộc lịch trình"]
    first_title = next((str(t.get("title") or "") for t in work_tasks if str(t.get("task_id") or "") in target_set), "lịch trình")
    lead_tid = target_ids[0]
    lead_task = next((t for t in work_tasks if str(t.get("task_id") or "") == lead_tid), {})

    return finalize_fn(
        intent="MODIFY_SCHEDULE",
        profile=work_profile,
        tasks_raw=work_tasks,
        pinned_raw=work_pins,
        completed_blocks=completed_blocks,
        mutated_task_id=lead_tid,
        context_note_vi=(
            f"DEF-6 Chỉnh sửa lịch trực tiếp cho {len(target_ids)} công việc "
            f"(tier={res.get('tier')}): {', '.join(dedup_changes)}."
        ),
        reply_vi=f"Đã cập nhật **{first_title}** ({', '.join(dedup_changes)}) và xếp lại lịch.",
        traced_task={
            "task_id": lead_tid,
            "title": lead_task.get("title"),
            "trace_hash": lead_task.get("trace_hash"),
        },
        avoided_windows=list(lead_task.get("avoid_windows") or []) or None,
        parser_engine_used=parser_engine_used,
        parse_ms=parse_ms,
        extra_fields={
            "target_task_ids": target_ids,
            **(
                {"forced_clock_slot": True, "forced_task_ids": forced_tids}
                if has_forced_clock_edit
                else {}
            ),
        },
    )
