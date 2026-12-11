"""
Interactive 1-3 Schedule Option Generator & Manual Workbench Tool Engine
(`smartschedule.api.chat.schedule_options`).

Implements M5_more01 specification (confirmed Q1-Q6):
  1. Converts task-adding / task-rescheduling chat turns into `status="PROPOSED_OPTIONS"`
     with 1-3 genuinely distinct schedule placements in < 80ms (0 extra LLM API calls),
     keeping live workspace untouched until user clicks Accept.
  2. Supports `POST /api/chat/regenerate-options` to propose 1-3 fresh non-repeating options
     by masking previously shown slot signatures.
  3. Powers the Manual 2/3+1/3 Workbench (`POST /api/workbench/drop-place` &
     `POST /api/workbench/chat-tool`):
       - Hard collision detection against Sleep, FixedEvents, and Highlighted (pinned) blocks
         returning exact `collided_target` metadata for the 1.5s red border flash (Q3).
       - Automatic solver relocation of unhighlighted movable blocks when overlapped (Q3).
       - Direct cell tools (`SPLIT`, `MERGE`, `RESIZE`, `PIN/UNPIN`, `MOVE_TO_TRAY`, `PLACE`,
         `AUTO_PLACE_TRAY`) strictly quantized to 15-minute multiples (Q4).
"""

from __future__ import annotations

import copy
import re
import time
import uuid
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from smartschedule.core.controller import ScheduleController
from smartschedule.core.grid_manager import TimeGridManager
from smartschedule.core.models import (
    CommitmentsProfile,
    FixedEvent,
    ScheduleBlock,
    ScheduleOutput,
    Task,
)
from smartschedule.core.storage import load_workspace_state, save_workspace_state
from smartschedule.core.utils import (
    MINUTES_PER_SLOT,
    SLOTS_PER_DAY,
    day_time_to_slot,
    parse_day_to_index,
    parse_iso_datetime,
    parse_time_to_slot_offset,
    round_up_to_15,
    slot_to_day_time,
    slot_to_iso,
)
from smartschedule.nlp.clause_condenser import (
    _WEEKDAY_VI_MAP,
    _extract_flexible_duration_min,
    _extract_time_range,
    _parse_clock_token,
    _resolve_day_token,
    _resolve_now_weekday,
)
from smartschedule.nlp.parser_controller import WEEKDAYS, _strip_accents

_IMMEDIATE_EXEC_INTENTS = frozenset(
    {
        "DELETE_ITEM",
        "COMPLETE_TASK",
        "QUERY_SCHEDULE",
        "ADAPT_NEXT_WEEK",
        "ADD_RECURRING",
        "UPDATE_PROFILE_HABIT",
        "DISRUPTION_REPAIR",
    }
)


def _snap_15(minutes: Any, minimum: int = 15) -> int:
    try:
        raw = int(round(float(minutes)))
    except (TypeError, ValueError):
        raw = minimum
    snapped = int(round(raw / 15.0) * 15)
    return max(minimum, snapped)


def _enrich_schedule_for_option(
    profile: CommitmentsProfile,
    out: ScheduleOutput,
    enrich_fn: Optional[Callable[..., Dict[str, Any]]] = None,
    raw_tasks: Optional[List[Task]] = None,
    pinned_blocks: Optional[List[ScheduleBlock]] = None,
) -> Dict[str, Any]:
    if enrich_fn is not None:
        return enrich_fn(out, profile=profile, raw_tasks=raw_tasks, pinned_blocks=pinned_blocks)
    insights = ScheduleController.compute_schedule_insights(profile, out)
    data = out.model_dump()
    data["unplaced"] = data["unplaced_tasks"]
    b_energies = insights.get("block_energies", {})
    for blk in data.get("blocks", []):
        blk["energy_level"] = b_energies.get(blk.get("block_id"))
    data["metrics"] = {
        "hard_violations": out.summary.hard_constraint_violations,
        "deadline_rate": round(out.summary.deadline_satisfaction_rate / 100.0, 4),
        "deadline_satisfaction_pct": out.summary.deadline_satisfaction_rate,
        "exec_ms": out.execution_time_ms,
        "free_slots": out.summary.free_slots_remaining,
        "rest_slots": out.summary.rest_slots,
        "fragmentation_index": out.summary.fragmentation_index,
        "experience_rating": out.summary.experience_rating,
        "experience_label": out.summary.experience_label,
        "crunch_tier_used": out.summary.crunch_tier_used,
        "peak_match_rate_pct": insights.get("peak_match_rate_pct", 100.0),
    }
    return data


def _identify_target_task_ids(
    baseline_tasks: List[Dict[str, Any]],
    candidate_tasks: List[Dict[str, Any]],
    mutated_task_id: Optional[str] = None,
    explicit_target_ids: Optional[List[str]] = None,
    has_changed_fixed: bool = False,
) -> List[str]:
    cand_id_set = {str(t.get("task_id")) for t in (candidate_tasks or []) if isinstance(t, dict) and t.get("task_id")}
    if explicit_target_ids:
        matched = [str(tid) for tid in explicit_target_ids if str(tid) in cand_id_set]
        if matched:
            return matched

    base_by_id = {str(t.get("task_id")): t for t in (baseline_tasks or []) if isinstance(t, dict) and t.get("task_id")}
    added_ids: List[str] = []
    changed_ids: List[str] = []
    for ct in candidate_tasks or []:
        if not isinstance(ct, dict) or not ct.get("task_id"):
            continue
        tid = str(ct["task_id"])
        if tid not in base_by_id:
            added_ids.append(tid)
        elif ct != base_by_id[tid]:
            changed_ids.append(tid)

    mut_str = str(mutated_task_id or "").strip()
    if mut_str and mut_str in cand_id_set:
        if mut_str in added_ids and len(added_ids) > 1:
            return added_ids
        return [mut_str]
    if added_ids:
        return added_ids
    if changed_ids:
        return changed_ids
    if has_changed_fixed:
        return []
    return [str(candidate_tasks[-1]["task_id"])] if candidate_tasks else []


def _compute_placement_signature_and_summary(
    blocks: List[Dict[str, Any]],
    target_ids: Set[str],
    baseline_blocks: List[Dict[str, Any]],
    changed_fixed_events: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[str, str, List[str]]:
    base_map = {
        str(b.get("block_id")): (b.get("day"), b.get("start_time"), b.get("end_time"))
        for b in (baseline_blocks or [])
        if isinstance(b, dict) and b.get("block_id")
    }
    highlighted_ids: List[str] = []
    target_spans: List[Tuple[int, str, str, str, str]] = []

    for b in sorted(blocks or [], key=lambda x: int(x.get("start_slot", 0))):
        bid = str(b.get("block_id") or "")
        tid = str(b.get("task_id") or "")
        tup = (b.get("day"), b.get("start_time"), b.get("end_time"))
        is_target = (tid in target_ids) if target_ids else (bid not in base_map or base_map[bid] != tup)
        if is_target:
            highlighted_ids.append(bid)
            target_spans.append(
                (
                    int(b.get("start_slot", 0)),
                    tid,
                    str(b.get("day") or ""),
                    str(b.get("start_time") or ""),
                    str(b.get("end_time") or ""),
                )
            )

    if not target_spans and changed_fixed_events:
        fe_sigs: List[str] = []
        fe_parts: List[str] = []
        for fe in changed_fixed_events:
            if not isinstance(fe, dict):
                continue
            raw_days = fe.get("day_of_week")
            days = (
                list(raw_days)
                if isinstance(raw_days, list)
                else (["Hằng ngày"] if str(raw_days or "").upper() == "ALL" else [str(raw_days or "")])
            )
            st = str(fe.get("start_time") or "")
            en = str(fe.get("end_time") or "")
            fe_sigs.append(f"FE:{fe.get('event_id', fe.get('title', 'EV'))}@{','.join(days)}:{st}-{en}")
            d_vi = ", ".join(_WEEKDAY_VI_MAP.get(d, d) for d in days[:3] if d)
            fe_parts.append(f"{d_vi} {st}–{en}".strip())
        if fe_sigs:
            return "|".join(fe_sigs), " · ".join(fe_parts[:3]), highlighted_ids

    if not target_spans:
        return "", "Giữ nguyên cấu trúc lịch hiện tại", highlighted_ids

    use_tid_prefix = len(target_ids) > 1
    sig = "|".join(
        f"{tid}@{d}:{s}-{e}" if use_tid_prefix and tid else f"{d}:{s}-{e}"
        for _, tid, d, s, e in target_spans
    )
    summary_parts = []
    for _, _, d, s, e in target_spans[:3]:
        d_vi = _WEEKDAY_VI_MAP.get(d, d)
        summary_parts.append(f"{d_vi} {s}–{e}")
    if len(target_spans) > 3:
        summary_parts.append(f"+{len(target_spans) - 3} phiên nữa")
    return sig, " · ".join(summary_parts), highlighted_ids


def _compute_option_changes_vi(
    blocks: List[Dict[str, Any]],
    baseline_blocks: List[Dict[str, Any]],
    target_ids: Set[str],
    unplaced_tasks: Optional[List[Dict[str, Any]]] = None,
    changed_fixed_events: Optional[List[Dict[str, Any]]] = None,
) -> List[str]:
    """Build concise per-task lines showing placed times and any unplaced target warnings."""
    def _group(blks: List[Dict[str, Any]]) -> Tuple[Dict[str, List[Tuple[int, str, str, str]]], Dict[str, str]]:
        grouped: Dict[str, List[Tuple[int, str, str, str]]] = {}
        titles: Dict[str, str] = {}
        for b in sorted(blks or [], key=lambda x: int(x.get("start_slot", 0))):
            if not isinstance(b, dict):
                continue
            tid = str(b.get("task_id") or "")
            if not tid:
                continue
            titles[tid] = str(b.get("title") or tid)
            grouped.setdefault(tid, []).append(
                (
                    int(b.get("start_slot", 0)),
                    str(b.get("day") or ""),
                    str(b.get("start_time") or ""),
                    str(b.get("end_time") or ""),
                )
            )
        return grouped, titles

    base_grp, base_titles = _group(baseline_blocks)
    new_grp, new_titles = _group(blocks)

    def _fmt_spans(spans: List[Tuple[int, str, str, str]]) -> str:
        prefix = f"(Tách {len(spans)} buổi) " if len(spans) >= 2 and len(new_grp) == 1 else ""
        parts = [f"{_WEEKDAY_VI_MAP.get(d, d)} {s}–{e}" for _, d, s, e in spans[:4]]
        if len(spans) > 4:
            parts.append(f"+{len(spans) - 4} buổi")
        return prefix + ", ".join(parts)

    target_lines: List[str] = []
    for fe in changed_fixed_events or []:
        if not isinstance(fe, dict):
            continue
        raw_days = fe.get("day_of_week")
        days = (
            ["Hằng ngày"]
            if str(raw_days or "").upper() == "ALL"
            else (list(raw_days) if isinstance(raw_days, list) else [str(raw_days or "")])
        )
        d_vi = ", ".join(_WEEKDAY_VI_MAP.get(d, d) for d in days[:3] if d)
        target_lines.append(
            f"• **{fe.get('title') or 'Lịch cố định'}** (Lịch cố định): {d_vi} {fe.get('start_time', '')}–{fe.get('end_time', '')}".strip()
        )
    for tid, new_spans in new_grp.items():
        if target_ids:
            if tid not in target_ids:
                continue
        else:
            if tid in base_grp and new_spans == base_grp[tid]:
                continue
        title = new_titles.get(tid) or base_titles.get(tid) or tid
        label_suffix = " (dời chỗ)" if (not target_ids and tid in base_grp) else ""
        target_lines.append(f"• **{title}**{label_suffix}: {_fmt_spans(new_spans)}")

    seen_unplaced: Set[str] = set()
    for u in unplaced_tasks or []:
        if not isinstance(u, dict):
            continue
        tid = str(u.get("task_id") or "")
        if not tid or tid in new_grp or tid in seen_unplaced:
            continue
        if target_ids and tid not in target_ids:
            continue
        seen_unplaced.add(tid)
        u_title = str(u.get("title") or tid)
        u_reason = str(u.get("reason") or "Thiếu giờ trống trước hạn").strip()
        if len(u_reason) > 68:
            u_reason = u_reason[:65].rstrip() + "..."
        target_lines.append(f"• ⚠️ **Chưa xếp được — {u_title}**: {u_reason}")

    if len(target_lines) > 8:
        shown = target_lines[:7]
        shown.append(f"• và {len(target_lines) - 7} buổi/việc khác")
        return shown
    return target_lines


def _parse_signature_masks(signatures: List[str]) -> List[FixedEvent]:
    masks: List[FixedEvent] = []
    idx = 0
    for sig in signatures or []:
        for part in str(sig or "").split("|"):
            part = part.strip()
            m = re.match(r"^(?:[^@|]+@)?([A-Za-z ]+):(\d{2}:\d{2})-(\d{2}:\d{2})$", part)
            if not m:
                continue
            day_s, st_s, en_s = m.group(1).strip(), m.group(2), m.group(3)
            if st_s == en_s:
                continue
            idx += 1
            masks.append(
                FixedEvent(
                    event_id=f"_OPT_MASK_{idx}",
                    title="Mask",
                    day_of_week=day_s,
                    start_time=st_s,
                    end_time=en_s,
                    category="ADVISORY_BUFFER",
                )
            )
    return masks


def _is_task_atomic_locked(tm: Task) -> bool:
    """True when task must remain a single continuous block (explicit clock lock or atomic/FLOW lock)."""
    if str(getattr(tm, "work_rhythm", "") or "").upper() == "FLOW":
        return True
    if "is_splittable" in tm.model_fields_set and not tm.is_splittable and str(getattr(tm, "buffer_mode", "")).upper() == "NONE":
        return True
    if tm.start_after and tm.deadline_time and str(tm.deadline_time) != "23:59" and not tm.is_splittable:
        try:
            sa_dt = parse_iso_datetime(str(tm.start_after))
            dl_off = parse_time_to_slot_offset(str(tm.deadline_time), is_end_or_deadline=True)
            sa_off = (sa_dt.hour * 60 + sa_dt.minute) // 15
            span_min = (dl_off - sa_off) * 15
            if 15 <= span_min <= int(tm.duration_min) + 15:
                return True
        except Exception:
            pass
    return False


def _build_multi_session_subtasks(tm: Task, *, chained: bool = True) -> List[Task]:
    """
    Decompose a long Task (`duration_min >= 120`) into 2-6 balanced 15-minute-aligned
    session sub-tasks (`(Buổi 1/K)`, `(Buổi 2/K)`, ...). Keeps `tm.task_id` on Part 1 so
    callers tracking `target_task_ids` retain provenance while allowing separate task items.
    """
    dur = max(15, round_up_to_15(int(tm.duration_min or 60)))
    total_q = max(2, dur // 15)
    if total_q < 4:
        return []
    k_hint = getattr(tm, "target_chunk_count", None)
    if k_hint and int(k_hint) >= 2:
        k = min(6, int(k_hint), total_q // 2)
    elif dur >= 300:
        k = min(6, max(4, round(total_q / 4.0)))
    elif dur >= 180:
        k = min(5, max(3, round(total_q / 4.0)))
    else:
        # 120-165 min -> 2-3 balanced sessions of 45-60 min
        k = min(3, max(2, total_q // 3))
    k = max(2, min(k, total_q // 2))
    base_s, rem_s = divmod(total_q, k)
    part_mins = [(base_s + (1 if idx < rem_s else 0)) * 15 for idx in range(k)]

    base_title = re.sub(r"\s*\(Buổi\s*\d+/\d+\)\s*$", "", str(tm.title or "Công việc"), flags=re.IGNORECASE).strip()
    out: List[Task] = []
    prev_tid: Optional[str] = None
    for idx, p_min in enumerate(part_mins):
        tid_i = tm.task_id if idx == 0 else f"{tm.task_id}_S{idx + 1}"
        deps = list(tm.depends_on) if idx == 0 else ([prev_tid] if (chained and prev_tid) else list(tm.depends_on))
        t_part = tm.model_copy(
            update={
                "task_id": tid_i,
                "title": f"{base_title[:72]} (Buổi {idx + 1}/{k})",
                "duration_min": p_min,
                "is_splittable": False,
                "work_rhythm": None,
                "min_chunk_min": p_min,
                "max_chunk_min": max(180, p_min),
                "target_chunk_count": None,
                "depends_on": deps,
            },
            deep=True,
        )
        t_part.model_fields_set.update({"is_splittable", "min_chunk_min", "max_chunk_min"})
        out.append(t_part)
        prev_tid = tid_i
    return out


def _has_forced_clock_slot(
    res: Dict[str, Any],
    candidate_tasks: List[Dict[str, Any]],
    candidate_profile: CommitmentsProfile,
    explicit_tids: List[str],
) -> bool:
    """
    True ONLY when the user explicitly forced specific clock start-end hours for this scheduling turn
    (e.g. '14:00 đến 16:00', 'lúc 19h làm 2 tiếng'), rather than flexible duration/deadline requests.
    """
    if res.get("forced_clock_slot"):
        return True
    intent = str(res.get("intent") or "")
    if intent not in ("ADD_TASK", "ADD_TASKS", "MODIFY_TASK", "MODIFY_SCHEDULE", "ADJUST_DEADLINE"):
        return False
    if not explicit_tids:
        return False
    t_map = {str(t.get("task_id") or ""): t for t in (candidate_tasks or []) if isinstance(t, dict) and t.get("task_id")}
    matched = [t_map[tid] for tid in explicit_tids if tid in t_map]
    if not matched:
        return False
    for t in matched:
        if t.get("is_splittable") or (t.get("max_days_span") and int(t["max_days_span"]) >= 2):
            return False
        sa_raw = str(t.get("start_after") or "").strip()
        dl_day = str(t.get("deadline_day") or "").strip()
        dl_time = str(t.get("deadline_time") or "").strip()
        if not sa_raw or not dl_day or not dl_time or dl_time == "23:59":
            return False
        try:
            sa_dt = parse_iso_datetime(sa_raw)
            ws_dt = parse_iso_datetime(candidate_profile.planning_week_start)
            sa_day_idx = (sa_dt.date() - ws_dt.date()).days
            dl_day_idx = parse_day_to_index(dl_day)
            if sa_day_idx != dl_day_idx:
                return False
            sa_min = sa_dt.hour * 60 + sa_dt.minute
            dl_min = int(dl_time.split(":")[0]) * 60 + int(dl_time.split(":")[1])
            dur = int(t.get("duration_min") or 0)
            if dur <= 0 or abs((dl_min - sa_min) - dur) > 15:
                return False
        except Exception:
            return False
    return True


def generate_schedule_proposal_options(
    *,
    candidate_profile: CommitmentsProfile,
    baseline_tasks_raw: List[Dict[str, Any]],
    candidate_tasks_raw: List[Dict[str, Any]],
    baseline_pinned_raw: List[Dict[str, Any]],
    candidate_pinned_raw: List[Dict[str, Any]],
    baseline_blocks_raw: List[Dict[str, Any]],
    mutated_task_id: Optional[str] = None,
    explicit_target_ids: Optional[List[str]] = None,
    rearrange_mode: str = "",
    primary_schedule_dict: Optional[Dict[str, Any]] = None,
    excluded_signatures: Optional[List[str]] = None,
    changed_fixed_events: Optional[List[Dict[str, Any]]] = None,
    algorithm: str = "SCORED_GREEDY",
    max_options: int = 3,
    enrich_fn: Optional[Callable[..., Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """
    Produce 1-3 genuinely distinct, constraint-valid schedule options without extra LLM calls.
    """
    baseline_id_set = {str(t.get("task_id") or "") for t in (baseline_tasks_raw or []) if isinstance(t, dict) and t.get("task_id")}
    target_id_list = _identify_target_task_ids(
        baseline_tasks_raw,
        candidate_tasks_raw,
        mutated_task_id,
        explicit_target_ids=explicit_target_ids,
        has_changed_fixed=bool(changed_fixed_events),
    )
    target_ids = set(target_id_list)
    excl_list = [s for s in (excluded_signatures or []) if s]
    seen_sigs: Set[str] = set(excl_list)

    base_pin_models = [ScheduleBlock.model_validate(pb) for pb in (baseline_pinned_raw or [])]
    cand_pin_models = [ScheduleBlock.model_validate(pb) for pb in (candidate_pinned_raw or [])]
    cand_task_models = [Task.model_validate(t) for t in (candidate_tasks_raw or [])]
    cand_id_set = {tm.task_id for tm in cand_task_models}

    # Clean output commitments (strip any temporary mask events)
    clean_comm_dump = candidate_profile.model_dump(mode="json")
    # Per M5_more01 rule: newly added AI cells default to UNHIGHLIGHTED on "Lịch Trình Tuần";
    # only previously user-highlighted (`baseline_pinned_raw`) blocks stay locked!
    clean_pins_dump = [pb.model_dump(mode="json") for pb in base_pin_models]

    options: List[Dict[str, Any]] = []

    def _unplaced_target_count(sched_dict: Dict[str, Any], t_set: Set[str]) -> int:
        unplaced_list = sched_dict.get("unplaced_tasks") or []
        if not t_set:
            return len(unplaced_list)
        return sum(
            1
            for u in unplaced_list
            if isinstance(u, dict) and str(u.get("task_id") or "") in t_set
        )

    def _try_register_option(
        sched_dict: Dict[str, Any],
        tasks_models_used: List[Task],
        title_vi: str,
        badge_vi: str,
        desc_vi: str,
        diff_tag_vi: str = "",
        extra_target_ids: Optional[List[str]] = None,
    ) -> bool:
        blocks = sched_dict.get("blocks") or []
        unplaced_list = sched_dict.get("unplaced_tasks") or []
        unplaced_ids = {str(u.get("task_id")) for u in unplaced_list if isinstance(u, dict)}
        eff_target_list = list(dict.fromkeys(list(target_id_list) + list(extra_target_ids or [])))
        for tm_u in tasks_models_used:
            if tm_u.task_id not in cand_id_set and tm_u.task_id not in baseline_id_set and tm_u.task_id not in eff_target_list:
                eff_target_list.append(tm_u.task_id)
        eff_target_set = set(eff_target_list)
        if eff_target_set and eff_target_set.issubset(unplaced_ids):
            return False
        # Require at least all newly decomposed parts when registering a multi-session split option
        if extra_target_ids and any(tid in unplaced_ids for tid in extra_target_ids):
            return False

        unplaced_targets_cnt = _unplaced_target_count(sched_dict, eff_target_set)
        if options:
            best_u = min(int(o.get("_unplaced_targets_cnt", 0)) for o in options)
            if unplaced_targets_cnt > best_u:
                return False

        sig, summary_vi, hi_ids = _compute_placement_signature_and_summary(
            blocks,
            eff_target_set,
            baseline_blocks_raw,
            changed_fixed_events=changed_fixed_events,
        )
        if not sig or sig in seen_sigs:
            return False
        seen_sigs.add(sig)

        # If this option places strictly MORE target tasks (e.g. SPLIT_PACED achieves 0 unplaced),
        # prune dominated incomplete candidates so partial options never crowd out complete ones.
        if options:
            best_u = min(int(o.get("_unplaced_targets_cnt", 0)) for o in options)
            if unplaced_targets_cnt < best_u:
                options[:] = [
                    o for o in options if int(o.get("_unplaced_targets_cnt", 0)) <= unplaced_targets_cnt
                ]

        opt_num = len(options) + 1
        changes_vi = _compute_option_changes_vi(
            blocks,
            baseline_blocks_raw,
            eff_target_set,
            unplaced_tasks=unplaced_list,
            changed_fixed_events=changed_fixed_events,
        )
        is_single_task = len(eff_target_list) <= 1
        eff_diff_tag = summary_vi if is_single_task else (diff_tag_vi or title_vi)
        eff_badge = badge_vi
        hi_fixed_ids = [
            str(fe["event_id"])
            for fe in (changed_fixed_events or [])
            if isinstance(fe, dict) and fe.get("event_id")
        ]
        options.append(
            {
                "option_id": f"OPT_{opt_num}_{uuid.uuid4().hex[:4].upper()}",
                "option_number": opt_num,
                "title_vi": f"Phương án {opt_num}",
                "diff_tag_vi": eff_diff_tag,
                "changes_vi": changes_vi,
                "badge_vi": eff_badge,
                "placement_summary_vi": summary_vi,
                "description_vi": summary_vi if is_single_task else desc_vi,
                "slot_signature": sig,
                "highlight_block_ids": hi_ids,
                "highlight_fixed_ids": hi_fixed_ids,
                "target_task_ids": eff_target_list,
                "unplaced_target_ids": sorted(eff_target_set & unplaced_ids),
                "_unplaced_targets_cnt": unplaced_targets_cnt,
                "commitments": clean_comm_dump,
                "tasks": [t.model_dump(mode="json") for t in tasks_models_used],
                "pinned_blocks": clean_pins_dump,
                "schedule": sched_dict,
            }
        )
        return True

    # Special mode: DIFFICULTY_PARETO produces genuine difficulty-graded orderings (Easy->Hard, Hard->Easy, Bio-Sync)
    if rearrange_mode == "DIFFICULTY_PARETO" and candidate_tasks_raw:
        from smartschedule.api.chat.rearrange_intents import apply_task_ordering_transform

        pareto_variants: List[Tuple[str, str, str, str]] = [
            ("Dễ → Khó (Khởi động tăng dần)", "Dễ → Khó", "Xếp việc nhẹ/dễ làm trước rồi tăng dần lên bài khó.", "DIFFICULTY_ASC"),
            ("Khó → Dễ (Giải quyết bài nặng trước)", "Khó → Dễ", "Ưu tiên bài khó trước khi còn tỉnh táo rồi tới bài nhẹ.", "DIFFICULTY_DESC"),
            ("Cân bằng theo nhịp sinh học", "Bio-Sync", "Gỡ chuỗi phụ thuộc để khớp đỉnh năng lượng sinh học.", "UNCHAINED"),
        ]
        target_set_local = set(target_id_list)
        base_pins_unpinned = [pb for pb in base_pin_models if pb.task_id not in target_set_local]
        for p_title, p_badge, p_desc, p_mode in pareto_variants:
            if len(options) >= max_options:
                break
            if p_mode == "UNCHAINED":
                variant_raw = []
                for tr in candidate_tasks_raw:
                    tc = copy.deepcopy(tr)
                    if str(tc.get("task_id") or "") in target_set_local:
                        tc["depends_on"] = [d for d in (tc.get("depends_on") or []) if str(d) not in target_set_local]
                    variant_raw.append(tc)
            else:
                variant_raw, _, _ = apply_task_ordering_transform(
                    candidate_tasks_raw,
                    mode=p_mode,
                    target_ids=target_id_list,
                )
            variant_models = [Task.model_validate(t) for t in variant_raw]
            try:
                out, _, _ = ScheduleController.solve_adaptive(
                    profile=candidate_profile,
                    tasks=variant_models,
                    algorithm=algorithm,
                    pinned_blocks=base_pins_unpinned,
                )
                enriched = _enrich_schedule_for_option(
                    candidate_profile,
                    out.model_copy(deep=True),
                    enrich_fn=enrich_fn,
                    raw_tasks=variant_models,
                    pinned_blocks=base_pins_unpinned,
                )
                _try_register_option(enriched, variant_models, p_title, p_badge, p_desc, diff_tag_vi=p_title)
            except Exception:
                continue

    # Strategy 1: Primary ergonomic / user-requested slot solution
    if primary_schedule_dict and not excl_list and len(options) < max_options:
        _try_register_option(
            primary_schedule_dict,
            cand_task_models,
            "Khung giờ phù hợp nhất",
            "",
            "Xếp vào khung giờ phù hợp và giữ ổn định lịch hiện tại.",
            diff_tag_vi="Xếp vào khung giờ phù hợp nhất",
        )

    has_tight_span = any(
        tm.task_id in target_ids and getattr(tm, "max_days_span", None) is not None and int(tm.max_days_span) <= 4
        for tm in cand_task_models
    )
    alt2_title = "Khung giờ thay thế trong hạn" if has_tight_span else "Giãn về nửa sau tuần"
    alt2_desc = (
        "Xếp vào khung giờ thay thế trong khoảng ngày đã chọn."
        if has_tight_span
        else "Để thoáng đầu tuần, xếp gọn vào nửa sau."
    )
    alt2_diff = "Khung giờ thay thế trong hạn" if has_tight_span else "Để thoáng đầu tuần, làm nửa sau"

    # Helper to solve & attempt registering one option variant with incremental signature masking
    def _attempt_variant_solve(
        tasks_try: List[Task],
        *,
        s_title: str,
        s_badge: str = "",
        s_desc: str = "",
        s_diff: str = "",
        pacing_override: Optional[str] = None,
        solver_override: Optional[str] = None,
        mask_mode: str = "FULL",
        extra_target_ids: Optional[List[str]] = None,
    ) -> bool:
        if len(options) >= max_options:
            return False
        pins_try = cand_pin_models if (len(options) == 0 and not excl_list) else base_pin_models
        if rearrange_mode:
            pins_try = [pb for pb in base_pin_models if pb.task_id not in target_ids]

        is_multi_target = len(target_ids) >= 2
        if mask_mode == "NONE" or not seen_sigs:
            mask_batches = [[]]
        elif is_multi_target:
            # For multi-task batches, solve UNMASKED first so tight-deadline slots aren't stolen
            # by hard mask events; only try masking if unmasked duplicated an existing option.
            mask_batches = [[]]
            if mask_mode == "ALLOW_UNMASKED":
                latest_sig = excl_list[-1] if excl_list else next(iter(seen_sigs))
                mask_batches.append([latest_sig])
        else:
            mask_batches = [list(seen_sigs)]
            if len(seen_sigs) > 1 and (excl_list or extra_target_ids):
                latest_sig = excl_list[-1] if excl_list else next(iter(seen_sigs))
                mask_batches.append([latest_sig])
            if mask_mode == "ALLOW_UNMASKED":
                mask_batches.append([])

        for sig_batch in mask_batches:
            mask_events = _parse_signature_masks(sig_batch) if sig_batch else []
            prof_try = candidate_profile.model_copy(deep=True)
            if pacing_override:
                prof_try = prof_try.model_copy(update={"pacing_style": pacing_override}, deep=True)
            prof_try.fixed_events = list(prof_try.fixed_events) + mask_events
            try:
                out, _, _ = ScheduleController.solve_adaptive(
                    profile=prof_try,
                    tasks=tasks_try,
                    algorithm=solver_override or algorithm,
                    pinned_blocks=pins_try,
                )
                clean_out = out.model_copy(deep=True)
                enriched = _enrich_schedule_for_option(
                    candidate_profile,
                    clean_out,
                    enrich_fn=enrich_fn,
                    raw_tasks=tasks_try,
                    pinned_blocks=pins_try,
                )
                if _try_register_option(
                    enriched,
                    tasks_try,
                    s_title,
                    s_badge,
                    s_desc,
                    diff_tag_vi=s_diff,
                    extra_target_ids=extra_target_ids,
                ):
                    return True
            except Exception:
                continue
        return False

    # Detect dominant placed window of PA 1 so ALTERNATE_1/2 genuinely shift to other times of day
    def _infer_sched_window(sched_d: Optional[Dict[str, Any]]) -> str:
        for blk in (sched_d or {}).get("blocks") or []:
            if not target_ids or str(blk.get("task_id") or "") in target_ids:
                st = str(blk.get("start_time") or "")
                try:
                    hm = st.split("T")[-1][:5]
                    hh, mm = map(int, hm.split(":"))
                    tot = hh * 60 + mm
                    if tot < 12 * 60:
                        return "MORNING"
                    if tot < 17 * 60 + 30:
                        return "AFTERNOON"
                    return "EVENING"
                except Exception:
                    continue
        return ""

    primary_placed_win = _infer_sched_window(options[0]["schedule"] if options else primary_schedule_dict)

    # Build solver variants masking already-proposed target spans to guarantee distinct placements
    single_target_tm = next(
        (tm for tm in cand_task_models if len(target_id_list) == 1 and tm.task_id == target_id_list[0]),
        None,
    )
    has_long_unlocked_single = bool(
        single_target_tm is not None
        and not _is_task_atomic_locked(single_target_tm)
        and int(single_target_tm.duration_min or 0) >= 120
    )
    multi_task_unlocked = bool(
        single_target_tm is not None
        and not _is_task_atomic_locked(single_target_tm)
        and int(single_target_tm.duration_min or 0) >= 150
    )

    primary_has_unplaced = bool(
        options and int(options[0].get("_unplaced_targets_cnt", 0)) > 0
    )
    strategy_templates: List[Tuple[str, str, str, str, str]] = []
    if not options:
        strategy_templates.append(
            ("Khung giờ phù hợp nhất", "", "Xếp vào khung giờ phù hợp và có khoảng nghỉ.", "REGULAR", "Xếp vào khung giờ phù hợp nhất")
        )
    if primary_has_unplaced:
        strategy_templates.append(
            ("Chia thành các phiên ngắn", "", "Tách việc dài thành nhiều phiên ngắn để xếp trọn vẹn mọi đầu việc.", "SPLIT_PACED", "Chia thành các phiên ngắn hơn")
        )
    strategy_templates.append(
        ("Đổi sang buổi trống khác", "", "Dời sang buổi trống hợp lệ tiếp theo.", "ALTERNATE_1", "Đổi sang buổi trống khác trong tuần")
    )
    if multi_task_unlocked:
        # Offer multi-session task decomposition among the top 3 options for very long tasks (>= 2.5h)
        strategy_templates.append(
            ("Tách thành nhiều buổi riêng", "✂️ Tách nhiều buổi", "Chia việc dài thành nhiều buổi nối tiếp để dễ theo dõi.", "MULTI_TASK_SESSIONS", "Tách nhỏ thành nhiều buổi riêng")
        )
    if not primary_has_unplaced:
        strategy_templates.append(
            ("Chia thành các phiên ngắn", "", "Tách thành các phiên ngắn cho đỡ căng.", "SPLIT_PACED", "Chia thành các phiên ngắn hơn")
        )
    strategy_templates.append((alt2_title, "", alt2_desc, "ALTERNATE_2", alt2_diff))

    for s_title, s_badge, s_desc, s_kind, s_diff in strategy_templates:
        if len(options) >= max_options:
            break

        if s_kind == "MULTI_TASK_SESSIONS" and single_target_tm is not None:
            for chained_try in (True, False):
                parts = _build_multi_session_subtasks(single_target_tm, chained=chained_try)
                if len(parts) < 2:
                    continue
                tasks_multi: List[Task] = []
                for tm in cand_task_models:
                    if tm.task_id == single_target_tm.task_id:
                        tasks_multi.extend(parts)
                    else:
                        tasks_multi.append(tm.model_copy(deep=True))
                part_ids = [p.task_id for p in parts]
                if _attempt_variant_solve(
                    tasks_multi,
                    s_title=s_title,
                    s_badge=s_badge,
                    s_desc=s_desc,
                    s_diff=s_diff,
                    pacing_override="EVEN_SPREAD",
                    mask_mode="NONE",
                    extra_target_ids=part_ids,
                ):
                    break
            continue

        tasks_try: List[Task] = []
        mutated_for_split = False
        for tm in cand_task_models:
            if s_kind == "SPLIT_PACED" and tm.task_id in target_ids and tm.duration_min >= 60 and not _is_task_atomic_locked(tm):
                if tm.duration_min >= 180:
                    lo_c, hi_c = 45, 60
                elif tm.duration_min >= 120:
                    lo_c, hi_c = 45, 60
                else:
                    lo_c, hi_c = 30, _snap_15(max(30, tm.duration_min // 2))
                if hi_c < tm.duration_min:
                    t_sp = tm.model_copy(
                        update={
                            "is_splittable": True,
                            "min_chunk_min": lo_c,
                            "max_chunk_min": hi_c,
                            "work_rhythm": "BALANCED",
                            "target_chunk_count": None,
                        },
                        deep=True,
                    )
                    t_sp.model_fields_set.update({"is_splittable", "min_chunk_min", "max_chunk_min", "work_rhythm"})
                    tasks_try.append(t_sp)
                    mutated_for_split = True
                    continue
            # Clear single-window lock on alternate tries while NEVER rotating into an avoided window!
            if s_kind in ("ALTERNATE_1", "ALTERNATE_2") and tm.task_id in target_ids:
                avoid_set = {str(w).upper() for w in (getattr(tm, "avoid_windows", None) or [])}
                cur_pw = str(tm.preferred_window or "").upper()
                skip_wins = {w for w in (cur_pw, primary_placed_win) if w}
                allowed_wins = [w for w in ("MORNING", "AFTERNOON", "EVENING") if w not in avoid_set]
                other_wins = [w for w in allowed_wins if w not in skip_wins]
                if other_wins:
                    alt_win = other_wins[0] if (s_kind == "ALTERNATE_1" or len(other_wins) == 1) else other_wins[-1]
                elif allowed_wins:
                    alt_win = allowed_wins[0]
                else:
                    alt_win = "ANYTIME"
                t_alt = tm.model_copy(update={"preferred_window": alt_win}, deep=True)
                tasks_try.append(t_alt)
            else:
                tasks_try.append(tm.model_copy(deep=True))

        if s_kind == "SPLIT_PACED" and not mutated_for_split:
            continue

        pacing_use = "EVEN_SPREAD" if s_kind == "ALTERNATE_2" and not has_tight_span else None
        mask_use = "ALLOW_UNMASKED" if s_kind in ("ALTERNATE_1", "SPLIT_PACED", "ALTERNATE_2") else "FULL"
        _attempt_variant_solve(
            tasks_try,
            s_title=s_title,
            s_badge=s_badge,
            s_desc=s_desc,
            s_diff=s_diff,
            pacing_override=pacing_use,
            mask_mode=mask_use,
        )

    # Guarantee 3 genuinely distinct options whenever feasible in the horizon
    if len(options) < max_options:
        fallback_attempts: List[Tuple[Optional[str], Optional[str], Optional[str], str, Optional[Tuple[int, int]]]] = [
            ("ANYTIME", "EVEN_SPREAD", None, "Khung giờ rảnh xen kẽ", None),
            ("MORNING", None, None, "Ưu tiên buổi sáng", None),
            ("AFTERNOON", None, None, "Ưu tiên buổi chiều", None),
            ("EVENING", None, None, "Ưu tiên buổi tối", None),
            ("ANYTIME", "DEADLINE_DRIVEN", None, "Xếp gọn về nửa sau", None),
            ("ANYTIME", "EARLY_FINISH", "EDF", "Ưu tiên hoàn thành sớm", None),
            ("ANYTIME", "EVEN_SPREAD", "LST", "Phương án dự phòng linh hoạt", (30, 60)),
            ("ANYTIME", None, "WSPT", "Khung giờ trống tiếp theo", (45, 75)),
            ("ANYTIME", "EARLY_FINISH", "SCORED_GREEDY", "Chia phiên hoàn thành sớm", (45, 60)),
            ("ANYTIME", "EVEN_SPREAD", "HYBRID_ALNS", "Chia phiên tối ưu toàn tuần", (45, 60)),
            ("ANYTIME", "DEADLINE_DRIVEN", "EDF", "Chia phiên ưu tiên sát hạn", (45, 75)),
        ]
        for win_fb, pace_fb, algo_fb, lbl_fb, split_bounds in fallback_attempts:
            if len(options) >= max_options:
                break
            tasks_fb: List[Task] = []
            for tm in cand_task_models:
                if tm.task_id in target_ids:
                    avoid_set = {str(w).upper() for w in (getattr(tm, "avoid_windows", None) or [])}
                    eff_win = win_fb if (win_fb and win_fb not in avoid_set) else "ANYTIME"
                    upd_fb: Dict[str, Any] = {"preferred_window": eff_win}
                    if split_bounds and tm.duration_min >= 60 and not _is_task_atomic_locked(tm):
                        lo_b, hi_b = split_bounds
                        if hi_b < tm.duration_min:
                            upd_fb.update(
                                {
                                    "is_splittable": True,
                                    "min_chunk_min": lo_b,
                                    "max_chunk_min": hi_b,
                                    "work_rhythm": "BALANCED",
                                    "target_chunk_count": None,
                                }
                            )
                    t_fb = tm.model_copy(update=upd_fb, deep=True)
                    t_fb.model_fields_set.update(upd_fb.keys())
                    tasks_fb.append(t_fb)
                else:
                    tasks_fb.append(tm.model_copy(deep=True))
            _attempt_variant_solve(
                tasks_fb,
                s_title=lbl_fb,
                s_desc=lbl_fb,
                s_diff=lbl_fb,
                pacing_override=pace_fb,
                solver_override=algo_fb,
                mask_mode="FULL",
            )

        # Last-resort multi-session task split for medium-long tasks (120-135m) if still < 3 options
        if len(options) < max_options and has_long_unlocked_single and single_target_tm is not None:
            parts = _build_multi_session_subtasks(single_target_tm, chained=False)
            if len(parts) >= 2:
                tasks_m_fb = []
                for tm in cand_task_models:
                    if tm.task_id == single_target_tm.task_id:
                        tasks_m_fb.extend(parts)
                    else:
                        tasks_m_fb.append(tm.model_copy(deep=True))
                _attempt_variant_solve(
                    tasks_m_fb,
                    s_title="Tách thành nhiều buổi riêng",
                    s_badge="✂️ Tách nhiều buổi",
                    s_desc="Chia việc dài thành các buổi ngắn độc lập.",
                    s_diff="Tách nhỏ thành nhiều buổi riêng",
                    mask_mode="ALLOW_UNMASKED",
                    extra_target_ids=[p.task_id for p in parts],
                )

    for idx_opt, opt in enumerate(options, start=1):
        opt.pop("_unplaced_targets_cnt", None)
        opt["option_number"] = idx_opt
        opt["title_vi"] = f"Phương án {idx_opt}"
    return options


def build_workbench_seed_tray_cells(
    baseline_tasks_raw: List[Dict[str, Any]],
    candidate_tasks_raw: List[Dict[str, Any]],
    mutated_task_id: Optional[str] = None,
    candidate_profile: Optional[CommitmentsProfile] = None,
    explicit_target_ids: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """Build initial pending task cells for the Right 1/3 Tray when opening Manual Workbench (`Q6` rolling ISO `due`)."""
    target_ids = set(
        _identify_target_task_ids(
            baseline_tasks_raw,
            candidate_tasks_raw,
            mutated_task_id,
            explicit_target_ids=explicit_target_ids,
        )
    )
    default_rolling_due: Optional[str] = None
    if candidate_profile is not None:
        now_sl = 0
        if candidate_profile.now:
            try:
                from smartschedule.core.utils import iso_to_slot

                parsed_sl = iso_to_slot(candidate_profile.now, candidate_profile.planning_week_start, is_end_or_deadline=False)
                if parsed_sl is not None:
                    now_sl = max(0, int(parsed_sl))
            except Exception:
                now_sl = 0
        now_day = now_sl // SLOTS_PER_DAY
        end_rolling_day = min(13, max(6, now_day + 7))
        default_rolling_due = slot_to_iso((end_rolling_day + 1) * SLOTS_PER_DAY, week_start_iso=candidate_profile.planning_week_start)

    tray: List[Dict[str, Any]] = []
    for ct in candidate_tasks_raw or []:
        if not isinstance(ct, dict):
            continue
        tid = str(ct.get("task_id") or "")
        if tid in target_ids:
            dur = _snap_15(ct.get("duration_min") or 60)
            due_val = ct.get("due")
            if not due_val and ct.get("deadline_day") and candidate_profile is not None:
                d_idx = parse_day_to_index(str(ct["deadline_day"]))
                t_off = parse_time_to_slot_offset(str(ct.get("deadline_time") or "23:59"), is_end_or_deadline=True)
                due_val = slot_to_iso(d_idx * SLOTS_PER_DAY + t_off, week_start_iso=candidate_profile.planning_week_start)
            if not due_val:
                due_val = default_rolling_due
            tray.append(
                {
                    "cell_id": f"CELL_{uuid.uuid4().hex[:6].upper()}",
                    "task_id": tid,
                    "title": str(ct.get("title") or tid),
                    "duration_min": dur,
                    "category": str(ct.get("category") or "ASSIGNMENT"),
                    "priority": int(ct.get("priority") or 3),
                    "cognitive_load": int(ct.get("cognitive_load") or 2),
                    "deadline_day": ct.get("deadline_day"),
                    "deadline_time": ct.get("deadline_time") or "23:59",
                    "due": due_val,
                    "preferred_window": ct.get("preferred_window"),
                }
            )
    return tray


def compute_proposal_perturbation_gate(
    options: List[Dict[str, Any]],
    baseline_blocks: List[Dict[str, Any]],
    max_moved_blocks: int = 2,
) -> Tuple[bool, Dict[str, Any]]:
    """
    Confidence & perturbation gate for Smart Triage (`propose_options="SMART"`).
    Returns (should_auto_apply, metrics) where should_auto_apply is True only when
    unplaced_count == 0 and the top option changes at most `max_moved_blocks` existing blocks.
    """
    if not options:
        return False, {"moved_count": 0, "unplaced_count": 0, "perturbation": 0}

    top = options[0]
    top_sched = top.get("schedule") if isinstance(top.get("schedule"), dict) else {}
    top_blocks = list(top_sched.get("blocks") or [])
    unplaced_count = len(top_sched.get("unplaced_tasks") or [])

    base_slots = {
        str(b.get("block_id") or b.get("id") or f"{b.get('task_id')}_{b.get('start_slot')}"): (
            int(b.get("start_slot") or 0),
            int(b.get("end_slot") or 0),
        )
        for b in (baseline_blocks or [])
    }
    moved_count = 0
    for blk in top_blocks:
        bid = str(blk.get("block_id") or blk.get("id") or f"{blk.get('task_id')}_{blk.get('start_slot')}")
        prev = base_slots.get(bid)
        cur = (int(blk.get("start_slot") or 0), int(blk.get("end_slot") or 0))
        if prev is not None and prev != cur:
            moved_count += 1

    perturbation = moved_count + 2 * unplaced_count
    should_auto_apply = unplaced_count == 0 and moved_count <= max_moved_blocks
    return should_auto_apply, {
        "moved_count": moved_count,
        "unplaced_count": unplaced_count,
        "perturbation": perturbation,
    }


def intercept_chat_turn_for_options(
    payload: Dict[str, Any],
    run_inner_turn: Callable[[Dict[str, Any]], Dict[str, Any]],
    enrich_fn: Optional[Callable[..., Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Wrap `/api/chat/turn` when `payload.get("propose_options")` is enabled:
      - Immediate execution for queries, deletions, completions, clarifications, or pure profile edits (Q1).
      - Strict `propose_options=True`: always returns 1-3 Option Proposal (`status="PROPOSED_OPTIONS"`),
        leaving live SQLite state untouched until user confirms.
      - `propose_options="SMART"`: runs Smart Triage (`compute_proposal_perturbation_gate`) and
        auto-applies low-perturbation single-pass plans with one-click Undo + `alt_proposal_bundle`.
    """
    raw_propose_mode = payload.get("propose_options", False)
    if not raw_propose_mode:
        return run_inner_turn(payload)
    smart_triage = isinstance(raw_propose_mode, str) and raw_propose_mode.strip().upper() == "SMART"

    ws_id = str(payload.get("workspace_id") or "default")
    orig_auto_save = bool(payload.get("auto_save", True))
    saved_rec = load_workspace_state(workspace_id=ws_id)
    saved_state = (saved_rec.get("state") or {}) if isinstance(saved_rec, dict) else {}

    baseline_comm = copy.deepcopy(
        payload.get("commitments") or payload.get("profile") or saved_state.get("commitments") or {}
    )
    baseline_tasks = copy.deepcopy(
        payload.get("tasks") if payload.get("tasks") is not None else (saved_state.get("tasks") or [])
    )
    baseline_pinned = copy.deepcopy(
        payload.get("pinned_blocks")
        if payload.get("pinned_blocks") is not None
        else (saved_state.get("pinnedBlocks") or [])
    )
    baseline_sched = copy.deepcopy(
        payload.get("current_schedule")
        or payload.get("schedule")
        or saved_state.get("currentSchedule")
        or {}
    )
    baseline_blocks = list(baseline_sched.get("blocks") or []) if isinstance(baseline_sched, dict) else []

    pend_bundle = payload.get("pending_proposal_bundle") if isinstance(payload.get("pending_proposal_bundle"), dict) else None
    hydrated_from_pending = False
    abandoned_pending = False
    pend_excl_sigs: List[str] = []
    live_baseline_comm = copy.deepcopy(baseline_comm)
    live_baseline_tasks = copy.deepcopy(baseline_tasks)
    live_baseline_pinned = copy.deepcopy(baseline_pinned)
    live_baseline_blocks = copy.deepcopy(baseline_blocks)
    live_inner_payload = dict(payload)
    live_inner_payload["auto_save"] = False
    pend_tids_set: Set[str] = set()
    pend_cand_id_set: Set[str] = set()
    pend_only_id_set: Set[str] = set()

    inner_payload = dict(payload)
    inner_payload["auto_save"] = False
    if (
        pend_bundle
        and isinstance(pend_bundle.get("candidate_tasks"), list)
        and pend_bundle.get("candidate_tasks")
        and not payload.get("attachments")
    ):
        pre_pend_base_ids = {
            str(t.get("task_id") or "")
            for t in (pend_bundle.get("baseline_tasks") or baseline_tasks or [])
            if isinstance(t, dict) and t.get("task_id")
        }
        pend_cand_id_set = {
            str(t.get("task_id") or "")
            for t in pend_bundle["candidate_tasks"]
            if isinstance(t, dict) and t.get("task_id")
        }
        pend_only_id_set = pend_cand_id_set - pre_pend_base_ids

        hydrated_from_pending = True
        inner_payload["is_pending_proposal_edit"] = True
        inner_payload["tasks"] = copy.deepcopy(pend_bundle["candidate_tasks"])
        if isinstance(pend_bundle.get("candidate_commitments"), dict):
            inner_payload["commitments"] = copy.deepcopy(pend_bundle["candidate_commitments"])
        if isinstance(pend_bundle.get("candidate_pinned_blocks"), list):
            inner_payload["pinned_blocks"] = copy.deepcopy(pend_bundle["candidate_pinned_blocks"])
        pend_tids = [str(x) for x in (pend_bundle.get("target_task_ids") or []) if x]
        pend_tids_set = set(pend_tids)
        if pend_tids:
            inner_payload["target_task_ids_hint"] = list(pend_tids)
            inner_payload["pending_target_task_ids"] = list(pend_tids)
        if not inner_payload.get("last_task_id"):
            inner_payload["last_task_id"] = (
                pend_bundle.get("mutated_task_id")
                or (pend_tids[0] if pend_tids else None)
            )
        pend_opts = pend_bundle.get("options")
        if (
            isinstance(pend_opts, list)
            and pend_opts
            and isinstance(pend_opts[0], dict)
            and isinstance(pend_opts[0].get("schedule"), dict)
        ):
            inner_payload["current_schedule"] = copy.deepcopy(pend_opts[0]["schedule"])
        pend_excl_sigs = [str(s) for s in (pend_bundle.get("shown_signatures") or []) if s]

        # Preserve true pre-proposal baseline while user hasn't clicked Accept yet
        if isinstance(pend_bundle.get("baseline_commitments"), dict):
            baseline_comm = copy.deepcopy(pend_bundle["baseline_commitments"])
        if isinstance(pend_bundle.get("baseline_tasks"), list):
            baseline_tasks = copy.deepcopy(pend_bundle["baseline_tasks"])
        if isinstance(pend_bundle.get("baseline_pinned_blocks"), list):
            baseline_pinned = copy.deepcopy(pend_bundle["baseline_pinned_blocks"])
        if isinstance(pend_bundle.get("baseline_blocks"), list):
            baseline_blocks = copy.deepcopy(pend_bundle["baseline_blocks"])

    res = run_inner_turn(inner_payload)

    # Isolate unrelated turns from stale unaccepted `pending_proposal_bundle` so abandoned
    # pending tasks never leak into a new task's options or Manual Workbench tray.
    if hydrated_from_pending and str(res.get("status") or "") == "APPLIED":
        res_intent_chk = str(res.get("intent") or "")
        res_tasks_chk = res.get("updated_tasks") if isinstance(res.get("updated_tasks"), list) else []
        res_task_ids_chk = {
            str(t.get("task_id") or "")
            for t in res_tasks_chk
            if isinstance(t, dict) and t.get("task_id")
        }
        newly_created_vs_pend = res_task_ids_chk - pend_cand_id_set
        res_target_chk = {
            str(x)
            for x in (res.get("target_task_ids") or res.get("created_task_ids") or [])
            if x
        }
        if res.get("mutated_task_id"):
            res_target_chk.add(str(res["mutated_task_id"]))
        switched_to_new_task = bool(newly_created_vs_pend) and res_intent_chk != "REARRANGE_TASKS"
        switched_to_other_existing = bool(
            res_target_chk
            and not (res_target_chk & pend_tids_set)
            and not (res_target_chk & pend_only_id_set)
        )
        if switched_to_new_task or switched_to_other_existing:
            abandoned_pending = True
            hydrated_from_pending = False
            pend_excl_sigs = []
            baseline_comm = copy.deepcopy(live_baseline_comm)
            baseline_tasks = copy.deepcopy(live_baseline_tasks)
            baseline_pinned = copy.deepcopy(live_baseline_pinned)
            baseline_blocks = copy.deepcopy(live_baseline_blocks)
            clean_payload = dict(live_inner_payload)
            clean_payload.pop("pending_proposal_bundle", None)
            clean_payload["is_pending_proposal_edit"] = False
            clean_payload.pop("target_task_ids_hint", None)
            clean_payload.pop("pending_target_task_ids", None)
            clean_payload["commitments"] = copy.deepcopy(live_baseline_comm)
            clean_payload["tasks"] = copy.deepcopy(live_baseline_tasks)
            clean_payload["pinned_blocks"] = copy.deepcopy(live_baseline_pinned)
            clean_payload["current_schedule"] = copy.deepcopy(baseline_sched)
            live_tid_set = {
                str(t.get("task_id") or "")
                for t in live_baseline_tasks
                if isinstance(t, dict) and t.get("task_id")
            }
            if clean_payload.get("last_task_id") not in live_tid_set:
                clean_payload["last_task_id"] = None
            res = run_inner_turn(clean_payload)

    preview_conflict = bool(payload.get("preview_conflict_resolution"))
    status = str(res.get("status") or "")
    intent = str(res.get("intent") or "")
    cand_tasks = res.get("updated_tasks") if isinstance(res.get("updated_tasks"), list) else (inner_payload.get("tasks") if hydrated_from_pending else baseline_tasks)
    cand_comm = res.get("updated_commitments") if isinstance(res.get("updated_commitments"), dict) else baseline_comm
    cand_pinned = (
        res.get("updated_pinned_blocks") if isinstance(res.get("updated_pinned_blocks"), list) else baseline_pinned
    )

    base_fe_map = {
        str(fe.get("event_id") or ""): fe
        for fe in (baseline_comm.get("fixed_events") or [])
        if isinstance(fe, dict) and fe.get("event_id")
    }
    changed_fixed_events = [
        fe
        for fe in (cand_comm.get("fixed_events") or [])
        if isinstance(fe, dict)
        and (
            str(fe.get("event_id") or "") not in base_fe_map
            or fe != base_fe_map.get(str(fe.get("event_id") or ""))
        )
    ]

    added_task_count = max(0, len(cand_tasks) - len(baseline_tasks))
    added_habit_count = max(
        0,
        len(cand_comm.get("personal_habits") or []) - len(baseline_comm.get("personal_habits") or []),
    )
    is_pure_profile_without_new_work = (
        intent == "UPDATE_PROFILE_HABIT" and added_task_count == 0 and added_habit_count == 0 and not changed_fixed_events
    )

    # Non-proposal turns execute immediately & persist if requested (Q1), unless previewing a conflict fix
    should_bypass_options = (
        status != "APPLIED"
        or (
            not preview_conflict
            and (
                (intent in _IMMEDIATE_EXEC_INTENTS and added_task_count == 0)
                or is_pure_profile_without_new_work
            )
        )
    )
    if should_bypass_options:
        if orig_auto_save and status == "APPLIED":
            next_state = dict(saved_state)
            next_state.update(
                {
                    "commitments": cand_comm,
                    "tasks": cand_tasks,
                    "pinnedBlocks": cand_pinned,
                    "currentSchedule": res.get("schedule") or saved_state.get("currentSchedule"),
                }
            )
            save_workspace_state(next_state, workspace_id=ws_id)
        if hydrated_from_pending and status != "APPLIED":
            res["updated_commitments"] = baseline_comm
            res["updated_tasks"] = baseline_tasks
            res["updated_pinned_blocks"] = baseline_pinned
        return res

    # Build 1-3 distinct schedule options without mutating live workspace!
    cand_profile = CommitmentsProfile.model_validate(cand_comm)
    algo = str(payload.get("algorithm") or "SCORED_GREEDY")
    rearrange_mode = str(res.get("rearrange_mode") or "")
    explicit_tids = [
        str(x)
        for x in (res.get("target_task_ids") or res.get("created_task_ids") or [])
        if x
    ]
    if not explicit_tids and res.get("mutated_task_id"):
        explicit_tids = [str(res["mutated_task_id"])]

    excl_for_gen = list(pend_excl_sigs) if (rearrange_mode == "ALTERNATIVE_SLOTS" and pend_excl_sigs) else []
    options = generate_schedule_proposal_options(
        candidate_profile=cand_profile,
        baseline_tasks_raw=baseline_tasks,
        candidate_tasks_raw=cand_tasks,
        baseline_pinned_raw=baseline_pinned,
        candidate_pinned_raw=cand_pinned,
        baseline_blocks_raw=baseline_blocks,
        mutated_task_id=res.get("mutated_task_id"),
        explicit_target_ids=explicit_tids or None,
        rearrange_mode=rearrange_mode,
        primary_schedule_dict=res.get("schedule") if isinstance(res.get("schedule"), dict) else None,
        excluded_signatures=excl_for_gen,
        changed_fixed_events=changed_fixed_events or None,
        algorithm=algo,
        max_options=3,
        enrich_fn=enrich_fn,
    )

    # If no valid placement exists at all (e.g. severe deadlock / unplaced), keep immediate diagnostic turn
    if not options:
        return res

    seed_tray = build_workbench_seed_tray_cells(
        baseline_tasks,
        cand_tasks,
        mutated_task_id=res.get("mutated_task_id"),
        candidate_profile=cand_profile,
        explicit_target_ids=options[0].get("target_task_ids") or explicit_tids or None,
    )
    deferred_conflicts = res.get("deferred_conflicts") or []
    if isinstance(deferred_conflicts, list) and deferred_conflicts:
        seen_tray_titles = {str(c.get("title") or "").strip().lower() for c in seed_tray if isinstance(c, dict)}
        for df_i, df_item in enumerate(deferred_conflicts):
            if not isinstance(df_item, dict) or df_item.get("kind") != "TASK":
                continue
            df_title = str(df_item.get("title") or "").strip()
            if not df_title or df_title.lower() in seen_tray_titles:
                continue
            seen_tray_titles.add(df_title.lower())
            seed_tray.append(
                {
                    "cell_id": f"DEFERRED_{df_i + 1}_{uuid.uuid4().hex[:4].upper()}",
                    "task_id": f"DEFERRED_TASK_{df_i + 1}",
                    "title": df_title,
                    "duration_min": int(df_item.get("duration_min") or 60),
                    "category": str(df_item.get("category") or "ASSIGNMENT"),
                    "priority": int(df_item.get("priority") or 3),
                    "cognitive_load": int(df_item.get("cognitive_load") or 2),
                    "deadline_day": df_item.get("deadline_day"),
                    "deadline_time": df_item.get("deadline_time") or "23:59",
                }
            )
    opt_count = len(options)
    if hydrated_from_pending and intent in ("MODIFY_SCHEDULE", "MODIFY_TASK", "MODIFY_HIDDEN", "ADJUST_DEADLINE", "REARRANGE_TASKS"):
        base_reply = str(res.get("reply_vi") or "").strip()
        if base_reply:
            proposal_reply = f"{base_reply}\n\nĐã cập nhật lại {opt_count} phương án theo chỉnh sửa của bạn."
        else:
            proposal_reply = f"Đã cập nhật lại {opt_count} phương án theo chỉnh sửa của bạn."
    elif rearrange_mode == "DIFFICULTY_PARETO":
        proposal_reply = f"Đã chuẩn bị {opt_count} phương án sắp xếp theo độ khó cho bạn lựa chọn."
    elif rearrange_mode == "DIFFICULTY_ASC":
        proposal_reply = f"Đã sắp xếp từ dễ đến khó với {opt_count} phương án khung giờ."
    elif rearrange_mode == "DIFFICULTY_DESC":
        proposal_reply = f"Đã sắp xếp từ khó đến dễ với {opt_count} phương án khung giờ."
    elif rearrange_mode == "ALTERNATIVE_SLOTS":
        proposal_reply = f"Đây là {opt_count} phương án sắp xếp khác cho bạn lựa chọn."
    else:
        proposal_reply = f"Đã chuẩn bị {opt_count} phương án xếp lịch phù hợp."

    best_unplaced_titles: List[str] = []
    if options:
        top_sched = options[0].get("schedule") or {}
        top_tids = set(options[0].get("target_task_ids") or [])
        for u in top_sched.get("unplaced_tasks") or []:
            if isinstance(u, dict) and (not top_tids or str(u.get("task_id") or "") in top_tids):
                u_title = str(u.get("title") or u.get("task_id") or "").strip()
                if u_title and u_title not in best_unplaced_titles:
                    best_unplaced_titles.append(u_title)
    if best_unplaced_titles:
        missing_str = ", ".join(f"**{t}**" for t in best_unplaced_titles)
        proposal_reply = (
            f"Đã chuẩn bị {opt_count} phương án khả thi nhất "
            f"(lưu ý: chưa xếp được {missing_str} do thiếu giờ trống trước hạn)."
        )

    if isinstance(deferred_conflicts, list) and deferred_conflicts:
        def_lines = [
            f"• **{d.get('title')}** ({d.get('start_time')}–{d.get('end_time')} · {d.get('days_vi')}) — trùng **{d.get('reason')}**"
            for d in deferred_conflicts
            if isinstance(d, dict) and d.get("title")
        ]
        if def_lines:
            def_notice = (
                f"⚠️ Chưa xếp được **{len(def_lines)}** lịch bị trùng (đã đưa vào mục **Chưa xếp được**):\n"
                + "\n".join(def_lines)
            )
            proposal_reply = f"{proposal_reply}\n\n{def_notice}"

    skipped_past = res.get("skipped_past_tasks") or []
    if isinstance(skipped_past, list) and skipped_past:
        past_notes = "; ".join(
            f"**{x.get('title')}** (hạn {x.get('deadline_label')} đã qua)"
            for x in skipped_past
            if isinstance(x, dict) and x.get("title")
        )
        if past_notes:
            proposal_reply = f"⚠️ Đã bỏ qua vì quá hạn: {past_notes}.\n\n{proposal_reply}"

    proposal_bundle = {
        "bundle_id": f"PROP_{uuid.uuid4().hex[:8].upper()}",
        "status": "PENDING",
        "options": options,
        "shown_signatures": [opt["slot_signature"] for opt in options],
        "baseline_commitments": baseline_comm,
        "baseline_tasks": baseline_tasks,
        "baseline_pinned_blocks": baseline_pinned,
        "baseline_blocks": baseline_blocks,
        "candidate_commitments": cand_comm,
        "candidate_tasks": cand_tasks,
        "candidate_pinned_blocks": cand_pinned,
        "mutated_task_id": res.get("mutated_task_id"),
        "target_task_ids": options[0].get("target_task_ids") or explicit_tids,
        "workbench_tray_cells": seed_tray,
        "algorithm": algo,
    }

    if preview_conflict:
        proposal_reply = (
            f"Mình đã chuẩn bị bảng xem trước phương án xử lý xung đột ({opt_count} phương án). "
            "Bạn kiểm tra trên lịch nháp và bấm **Xác nhận cập nhật vào lịch** nếu đồng ý nhé."
        )
    has_forced_clock = _has_forced_clock_slot(res, cand_tasks, cand_profile, explicit_tids)
    force_propose = (
        bool(payload.get("attachments"))
        or preview_conflict
        or (len(explicit_tids) >= 2 and not has_forced_clock)
        or (added_task_count >= 2 and not has_forced_clock)
        or intent == "REARRANGE_TASKS"
        or hydrated_from_pending
    )

    if smart_triage and not force_propose:
        _, gate_metrics = compute_proposal_perturbation_gate(options, baseline_blocks)
        can_auto = bool(has_forced_clock) and int(gate_metrics.get("unplaced_count", 0)) == 0
        if can_auto:
            top_opt = options[0]
            chosen_sched = top_opt.get("schedule") if isinstance(top_opt.get("schedule"), dict) else res.get("schedule")
            def_unp = res.get("deferred_unplaced_items") or []
            if isinstance(chosen_sched, dict) and isinstance(def_unp, list) and def_unp:
                chosen_sched = dict(chosen_sched)
                existing_ids = {str(u.get("task_id") or "") for u in (chosen_sched.get("unplaced_tasks") or []) if isinstance(u, dict)}
                merged_unp = list(chosen_sched.get("unplaced_tasks") or []) + [
                    item for item in def_unp if isinstance(item, dict) and str(item.get("task_id") or "") not in existing_ids
                ]
                chosen_sched["unplaced_tasks"] = merged_unp
                chosen_sched["unplaced"] = merged_unp
            if orig_auto_save:
                next_state = dict(saved_state)
                next_state.update(
                    {
                        "commitments": cand_comm,
                        "tasks": cand_tasks,
                        "pinnedBlocks": cand_pinned,
                        "currentSchedule": chosen_sched,
                    }
                )
                save_workspace_state(next_state, workspace_id=ws_id)
            out_res = dict(res)
            out_res.update(
                {
                    "status": "AUTO_APPLIED",
                    "finalized": True,
                    "finalized_message_vi": "Đã cập nhật lịch trình.",
                    "auto_applied_option_id": top_opt.get("option_id"),
                    "triage_metrics": gate_metrics,
                    "alt_proposal_bundle": proposal_bundle if len(options) > 1 else None,
                    "hydrated_from_pending_proposal": hydrated_from_pending,
                    "supersedes_pending_proposal": hydrated_from_pending or abandoned_pending,
                    "baseline_snapshot": {
                        "commitments": baseline_comm,
                        "tasks": baseline_tasks,
                        "pinnedBlocks": baseline_pinned,
                        "currentSchedule": baseline_sched,
                    },
                    "updated_commitments": cand_comm,
                    "updated_tasks": cand_tasks,
                    "updated_pinned_blocks": cand_pinned,
                    "schedule": chosen_sched,
                    "deferred_conflicts": deferred_conflicts,
                    "quick_chips": list(res.get("quick_chips") or res.get("deferred_quick_chips") or []),
                }
            )
            return out_res

    out_res = dict(res)
    out_res.update(
        {
            "status": "PROPOSED_OPTIONS",
            "finalized": False,
            "finalized_message_vi": "",
            "open_preview_modal": bool(preview_conflict),
            "reply_vi": proposal_reply,
            "original_ai_reply_vi": res.get("reply_vi") or "",
            "proposal_bundle": proposal_bundle,
            "hydrated_from_pending_proposal": hydrated_from_pending,
            "supersedes_pending_proposal": hydrated_from_pending or abandoned_pending,
            # Keep live workspace untouched until user clicks Accept!
            "updated_commitments": baseline_comm,
            "updated_tasks": baseline_tasks,
            "updated_pinned_blocks": baseline_pinned,
            "schedule": None,
            "deferred_conflicts": deferred_conflicts,
            "quick_chips": list(res.get("deferred_quick_chips") or []) if deferred_conflicts else [],
            "post_actions": [],
        }
    )
    return out_res


# ===========================================================================
# Manual 2/3 + 1/3 Workbench Collision, Solver Re-Pack & Mini-Chat Tool Engine
# ===========================================================================

def _check_hard_slot_collision(
    profile: CommitmentsProfile,
    scheduled_blocks: List[Dict[str, Any]],
    highlighted_ids: Set[str],
    day_label: str,
    start_hhmm: str,
    duration_min: int,
    moving_block_id: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Q3 Rule: Check if `[start_slot, start_slot + dur_slots)` hits:
      1) Biological Sleep (`SLEEP`)
      2) Hard FixedEvents (`ACADEMIC_CLASS`, `MEAL`, `WORK`, `MEETING`, `DISRUPTION`)
      3) Another task block on the calendar that is HIGHLIGHTED (`block_id in highlighted_ids`)!
    Unhighlighted task blocks are NOT hard collisions — they will be relocated by the solver!
    """
    horizon_days = max(7, min(14, int(getattr(profile, "horizon_days", 7) or 7)))
    total_slots = horizon_days * SLOTS_PER_DAY
    d_idx = parse_day_to_index(day_label)
    s_off = parse_time_to_slot_offset(start_hhmm, is_end_or_deadline=False)
    dur_slots = max(1, _snap_15(duration_min) // MINUTES_PER_SLOT)
    start_slot = d_idx * SLOTS_PER_DAY + s_off
    end_slot = start_slot + dur_slots

    if d_idx < 0 or d_idx >= horizon_days or end_slot > (d_idx + 1) * SLOTS_PER_DAY or end_slot > total_slots:
        return {
            "blocked": True,
            "target_type": "OUT_OF_BOUNDS",
            "target_id": "DAY_BOUNDARY",
            "day_index": d_idx,
            "reason_vi": "Khung giờ vượt quá giới hạn ngày (24:00).",
        }

    from smartschedule.core.solvers.base_solver import BaseScheduler

    now_slot = BaseScheduler.resolve_now_slot(profile)
    if start_slot < now_slot:
        return {
            "blocked": True,
            "target_type": "PAST_TIME",
            "target_id": f"PAST_DAY_{d_idx}",
            "day_index": d_idx,
            "reason_vi": "Không thể xếp hoặc kéo công việc vào khung giờ đã qua.",
        }

    gm = TimeGridManager(total_slots=total_slots)
    gm.initialize_from_profile(profile)

    for s in range(start_slot, end_slot):
        cell_state = gm.grid[s]
        if cell_state == gm.STATE_SLEEP:
            return {
                "blocked": True,
                "target_type": "SLEEP",
                "target_id": f"SLEEP_DAY_{d_idx}",
                "day_index": d_idx,
                "reason_vi": f"Không thể đè lên khung Giờ ngủ cố định ({profile.sleep_schedule.daily_start_time}–{profile.sleep_schedule.daily_end_time}).",
            }
        if cell_state == gm.STATE_WAKE_BUFFER:
            return {
                "blocked": True,
                "target_type": "WAKE_BUFFER",
                "target_id": f"WAKE_BUFFER_DAY_{d_idx}",
                "day_index": d_idx,
                "reason_vi": f"Không thể xếp công việc vào {gm.labels[s] or '15 phút đầu tiên sau khi thức dậy'}.",
            }
        if cell_state.startswith(f"{gm.STATE_OCCUPIED}:"):
            ev_id = cell_state.split(":", 1)[1]
            return {
                "blocked": True,
                "target_type": "FIXED_EVENT",
                "target_id": ev_id,
                "day_index": d_idx,
                "reason_vi": f"Không thể đè lên lịch cố định ({gm.labels[s] or ev_id}).",
            }

    for blk in scheduled_blocks or []:
        bid = str(blk.get("block_id") or "")
        if not bid or bid == moving_block_id:
            continue
        if bid not in highlighted_ids:
            continue
        b_start = int(blk.get("start_slot", 0))
        b_end = int(blk.get("end_slot", b_start + 1))
        if start_slot < b_end and end_slot > b_start:
            return {
                "blocked": True,
                "target_type": "HIGHLIGHTED_BLOCK",
                "target_id": bid,
                "day_index": d_idx,
                "reason_vi": f"Ô \"{blk.get('title') or bid}\" đang được khóa cố định (viền Highlight) nên không thể xếp đè lên.",
            }
    return None


def _ensure_deadline_covers_slot(
    item: Dict[str, Any],
    end_slot: int,
    week_start_iso: str,
) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """
    Ensure a user-pinned or user-dropped item's deadline (`due` / `deadline_day`) never lies
    earlier than its explicitly placed `end_slot`, preventing `prepare_pinned_blocks` from
    silently rejecting the pin on subsequent solves.
    """
    d_day = item.get("deadline_day")
    d_time = item.get("deadline_time") or "23:59"
    due = item.get("due")
    try:
        probe = Task(
            task_id="_PROBE",
            title="_PROBE",
            duration_min=15,
            deadline_day=d_day,
            deadline_time=d_time,
            due=due,
        )
        d_slot = probe.resolve_deadline_slot(week_start_iso=week_start_iso)
    except Exception:
        d_slot = None
    if d_slot is not None and d_slot < end_slot:
        # Extend rolling ISO `due` to end of the placed day (or exact end_slot if at day boundary)
        placed_day = max(0, (end_slot - 1) // SLOTS_PER_DAY)
        day_end_slot = max(end_slot, (placed_day + 1) * SLOTS_PER_DAY)
        new_due = slot_to_iso(day_end_slot, week_start_iso=week_start_iso)
        return None, "23:59", new_due
    return d_day, d_time, due


def _repack_workbench_calendar(
    profile: CommitmentsProfile,
    placed_cells_raw: List[Dict[str, Any]],
    highlighted_ids: Set[str],
    algorithm: str = "SCORED_GREEDY",
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Re-solve blocks on the Left 2/3 Workbench Calendar with minimal perturbation:
      - Every block in `highlighted_ids` is ALWAYS locked as an immovable `PINNED` block
        (with its synthetic deadline relaxed if needed so the solver can never reject it).
      - Every unhighlighted block that does NOT overlap any highlighted block, hard constraint,
        or already-kept block is also preserved in its current slot so unrelated tasks do not
        randomly jump around!
      - Only unhighlighted blocks that actually collide with a highlighted/newly-dropped block
        or hard constraint are unlocked for the solver to relocate to a valid free slot (Q3).
    """
    week_start_iso = profile.planning_week_start
    horizon_days = max(7, min(14, int(getattr(profile, "horizon_days", 7) or 7)))
    total_slots = horizon_days * SLOTS_PER_DAY

    # Build occupancy grid of hard constraints + highlighted blocks to detect true collisions
    check_grid = TimeGridManager(total_slots=total_slots)
    check_grid.initialize_from_profile(profile)

    highlighted_list: List[Tuple[int, Dict[str, Any]]] = []
    unhighlighted_list: List[Tuple[int, Dict[str, Any]]] = []
    for idx, blk in enumerate(placed_cells_raw or []):
        orig_bid = str(blk.get("block_id") or f"WB_BLK_{idx + 1}")
        if orig_bid in highlighted_ids:
            highlighted_list.append((idx, blk))
        else:
            unhighlighted_list.append((idx, blk))

    # Reserve highlighted blocks on check_grid first
    for idx, blk in highlighted_list:
        dur_min = _snap_15(blk.get("duration_min") or ((int(blk.get("end_slot", 4)) - int(blk.get("start_slot", 0))) * 15))
        s_slot = int(blk.get("start_slot", 0))
        dur_slots = max(1, dur_min // MINUTES_PER_SLOT)
        if 0 <= s_slot and s_slot + dur_slots <= total_slots:
            for s in range(s_slot, s_slot + dur_slots):
                check_grid.grid[s] = f"{check_grid.STATE_BLOCK}:HI_{idx}"

    # Determine which unhighlighted blocks have NO collision and should stay calmly in place
    preserved_unhi_bids: Set[str] = set()
    for idx, blk in unhighlighted_list:
        orig_bid = str(blk.get("block_id") or f"WB_BLK_{idx + 1}")
        dur_min = _snap_15(blk.get("duration_min") or ((int(blk.get("end_slot", 4)) - int(blk.get("start_slot", 0))) * 15))
        s_slot = int(blk.get("start_slot", 0))
        dur_slots = max(1, dur_min // MINUTES_PER_SLOT)
        if 0 <= s_slot and s_slot + dur_slots <= total_slots and check_grid.is_range_free(s_slot, dur_slots):
            preserved_unhi_bids.add(orig_bid)
            check_grid.place_block(s_slot, dur_slots, orig_bid, str(blk.get("title") or orig_bid))

    synth_tasks: List[Task] = []
    pinned_models: List[ScheduleBlock] = []
    meta_by_synth_tid: Dict[str, Dict[str, Any]] = {}
    forced_hi_entries: Dict[str, Dict[str, Any]] = {}

    for idx, blk in enumerate(placed_cells_raw or []):
        orig_bid = str(blk.get("block_id") or f"WB_BLK_{idx + 1}")
        synth_tid = f"WBUNIT_{idx + 1}_{re.sub(r'[^A-Za-z0-9_]', '', orig_bid)[:18]}"
        dur_min = _snap_15(blk.get("duration_min") or ((int(blk.get("end_slot", 4)) - int(blk.get("start_slot", 0))) * 15))
        s_slot = int(blk.get("start_slot", 0))
        e_slot = s_slot + max(1, dur_min // MINUTES_PER_SLOT)

        is_hi = orig_bid in highlighted_ids
        should_pin = is_hi or (orig_bid in preserved_unhi_bids)

        orig_s_slot = int(blk.get("start_slot") or 0)
        eff_d_day, eff_d_time, eff_due = (
            _ensure_deadline_covers_slot(blk, e_slot, week_start_iso)
            if should_pin
            else (blk.get("deadline_day"), blk.get("deadline_time") or "23:59", blk.get("due"))
        )
        if not should_pin and not eff_d_day and not eff_due and blk.get("deadline_slot") is not None:
            try:
                dl_s = int(blk["deadline_slot"])
                if dl_s > 0:
                    eff_d_day, eff_d_time = slot_to_day_time(dl_s, is_end_time=True)
            except Exception:
                pass
        initial_dl_day = None if should_pin else (eff_d_day or ("Sunday" if orig_s_slot < 7 * SLOTS_PER_DAY else "Next Sunday"))
        initial_dl_time = "23:59" if should_pin else (eff_d_time or "23:59")
        initial_due = None if should_pin else eff_due
        # Keep displaced Week-1 unhighlighted tasks within Week 1 on the initial pass
        # whenever their deadline falls in Week 1 (or if no explicit Week-2 deadline exists).
        meta_by_synth_tid[synth_tid] = dict(
            blk,
            block_id=orig_bid,
            duration_min=dur_min,
            deadline_day=eff_d_day,
            deadline_time=eff_d_time,
            due=eff_due,
        )

        # For highlighted/preserved blocks, clear any past-due/stale deadline on synthetic task
        # so prepare_pinned_blocks and detect_past_due_tasks never reject them.
        synth_tasks.append(
            Task(
                task_id=synth_tid,
                title=str(blk.get("title") or orig_bid),
                duration_min=dur_min,
                category=str(blk.get("category") or "ASSIGNMENT"),
                priority=int(blk.get("priority") or 3),
                cognitive_load=int(blk.get("cognitive_load") or 2),
                deadline_day=initial_dl_day,
                deadline_time=initial_dl_time,
                due=initial_due,
                is_splittable=False,
                buffer_mode="NONE",
                buffer_multiplier=1.0,
            )
        )

        if should_pin:
            d_lbl, s_str = slot_to_day_time(s_slot, is_end_time=False)
            _, e_str = slot_to_day_time(e_slot, is_end_time=True)
            pb_model = ScheduleBlock(
                block_id=f"{synth_tid}_P1",
                task_id=synth_tid,
                title=str(blk.get("title") or orig_bid),
                day=d_lbl,
                start_time=s_str,
                end_time=e_str,
                start_slot=s_slot,
                end_slot=e_slot,
                start_iso=slot_to_iso(s_slot, week_start_iso=week_start_iso),
                end_iso=slot_to_iso(e_slot, week_start_iso=week_start_iso),
                duration_min=dur_min,
                priority=int(blk.get("priority") or 3),
                category=str(blk.get("category") or "ASSIGNMENT"),
                cognitive_load=int(blk.get("cognitive_load") or 2),
                state="PINNED",
            )
            pinned_models.append(pb_model)
            if is_hi:
                forced_hi_entries[synth_tid] = {
                    **pb_model.model_dump(mode="json"),
                    "block_id": orig_bid,
                    "task_id": str(blk.get("task_id") or orig_bid),
                    "deadline_day": eff_d_day,
                    "deadline_time": eff_d_time or "23:59",
                    "due": eff_due,
                    "state": "PINNED",
                }

    has_week2_blocks = any(int(b.get("start_slot") or 0) >= 7 * SLOTS_PER_DAY for b in (placed_cells_raw or []))
    clean_prof = profile.model_copy(
        update={"personal_habits": [], "buffer_mode": "HABIT", "estimate_habit": None},
        deep=True,
    )
    initial_prof = clean_prof if has_week2_blocks else clean_prof.model_copy(update={"horizon_days": 7}, deep=True)
    out, _, _ = ScheduleController.solve_adaptive(
        profile=initial_prof,
        tasks=synth_tasks,
        algorithm=algorithm,
        pinned_blocks=pinned_models,
    )

    accumulated_blocks: List[ScheduleBlock] = list(out.blocks)
    placed_synth_ids: Set[str] = {b.task_id for b in accumulated_blocks}

    # Ensure highlighted blocks are locked before running rescue passes on unhighlighted blocks
    for synth_tid, hi_entry in forced_hi_entries.items():
        if synth_tid not in placed_synth_ids:
            placed_synth_ids.add(synth_tid)
            accumulated_blocks.append(ScheduleBlock.model_validate({**hi_entry, "task_id": synth_tid}))

    def _run_unhi_rescue_pass(
        missing_tids: List[str],
        *,
        allow_next_week: bool,
        allow_split: bool,
        unlock_other_unhi: bool = False,
    ) -> None:
        if not missing_tids:
            return
        missing_set = set(missing_tids)
        pass_tasks: List[Task] = []
        pass_pins: List[ScheduleBlock] = []
        seen_task_ids: Set[str] = set()
        rearranged_tids: List[str] = list(missing_tids)

        for b_idx, pb_blk in enumerate(accumulated_blocks):
            b_tid = pb_blk.task_id
            t_meta = meta_by_synth_tid.get(b_tid, {})
            orig_bid = str(t_meta.get("block_id") or pb_blk.block_id)
            is_true_hi = orig_bid in highlighted_ids
            if unlock_other_unhi and not is_true_hi:
                if b_tid not in missing_set and b_tid not in rearranged_tids:
                    rearranged_tids.append(b_tid)
                continue
            b_dur = max(15, (pb_blk.end_slot - pb_blk.start_slot) * MINUTES_PER_SLOT)
            if b_tid not in seen_task_ids:
                seen_task_ids.add(b_tid)
                pass_tasks.append(
                    Task(
                        task_id=b_tid,
                        title=str(pb_blk.title or t_meta.get("title") or b_tid),
                        duration_min=_snap_15(t_meta.get("duration_min") or b_dur),
                        category=str(pb_blk.category or "ASSIGNMENT"),
                        priority=int(pb_blk.priority or 3),
                        cognitive_load=int(pb_blk.cognitive_load or 2),
                        deadline_day=None,
                        deadline_time="23:59",
                        due=None,
                        is_splittable=False,
                        buffer_mode="NONE",
                        buffer_multiplier=1.0,
                    )
                )
            pb_locked = pb_blk.model_copy(
                update={
                    "block_id": f"{b_tid}_LCK_{b_idx + 1}",
                    "chunk_index": 1,
                    "total_chunks": 1,
                    "state": "PINNED",
                },
                deep=True,
            )
            pass_pins.append(pb_locked)

        # Ensure locked Task duration covers sum of locked chunks for prepare_pinned_blocks
        dur_by_locked_tid: Dict[str, int] = {}
        for pb_l in pass_pins:
            dur_by_locked_tid[pb_l.task_id] = dur_by_locked_tid.get(pb_l.task_id, 0) + (
                pb_l.end_slot - pb_l.start_slot
            ) * MINUTES_PER_SLOT
        for t_l in pass_tasks:
            if dur_by_locked_tid.get(t_l.task_id, 0) > t_l.duration_min:
                t_l.duration_min = dur_by_locked_tid[t_l.task_id]

        for sid in rearranged_tids:
            if sid in seen_task_ids:
                continue
            seen_task_ids.add(sid)
            m_meta = meta_by_synth_tid[sid]
            m_dur = _snap_15(m_meta.get("duration_min") or 60)
            orig_s_slot = int(m_meta.get("start_slot") or 0)
            dl_day_rescue = (
                None
                if allow_next_week
                else ("Sunday" if orig_s_slot < 7 * SLOTS_PER_DAY else "Next Sunday")
            )
            dl_time_rescue = "23:59"
            due_rescue = None
            can_split_here = bool(allow_split and m_dur >= 30)
            pass_tasks.append(
                Task(
                    task_id=sid,
                    title=str(m_meta.get("title") or sid),
                    duration_min=m_dur,
                    category=str(m_meta.get("category") or "ASSIGNMENT"),
                    priority=int(m_meta.get("priority") or 3),
                    cognitive_load=int(m_meta.get("cognitive_load") or 2),
                    deadline_day=dl_day_rescue,
                    deadline_time=dl_time_rescue,
                    due=due_rescue,
                    is_splittable=can_split_here,
                    min_chunk_min=15 if can_split_here else m_dur,
                    max_chunk_min=max(30, m_dur // 2) if can_split_here else max(180, m_dur),
                    buffer_mode="NONE",
                    buffer_multiplier=1.0,
                )
            )

        pass_prof = (
            clean_prof
            if (allow_next_week or any(pb.end_slot > 7 * SLOTS_PER_DAY for pb in pass_pins))
            else clean_prof.model_copy(update={"horizon_days": 7}, deep=True)
        )
        rescue_out, _, _ = ScheduleController.solve_adaptive(
            profile=pass_prof,
            tasks=pass_tasks,
            algorithm=algorithm,
            pinned_blocks=pass_pins,
        )
        if unlock_other_unhi:
            # Accept global unhighlighted rearrangement only if strictly fewer tasks remain missing
            next_placed = {rb.task_id for rb in rescue_out.blocks}
            prev_missing = sum(1 for sid in meta_by_synth_tid if sid not in placed_synth_ids)
            next_missing = sum(1 for sid in meta_by_synth_tid if sid not in next_placed)
            if next_missing < prev_missing:
                accumulated_blocks[:] = list(rescue_out.blocks)
                placed_synth_ids.clear()
                placed_synth_ids.update(next_placed)
        else:
            for rb in rescue_out.blocks:
                if rb.task_id in missing_set:
                    accumulated_blocks.append(rb)
                    placed_synth_ids.add(rb.task_id)

    missing_unhi = [
        sid
        for sid, orig_meta in meta_by_synth_tid.items()
        if sid not in placed_synth_ids and str(orig_meta.get("block_id") or "") not in highlighted_ids
    ]
    if missing_unhi:
        _run_unhi_rescue_pass(missing_unhi, allow_next_week=False, allow_split=False, unlock_other_unhi=False)
        still_missing_unhi = [sid for sid in missing_unhi if sid not in placed_synth_ids]
        if still_missing_unhi:
            _run_unhi_rescue_pass(still_missing_unhi, allow_next_week=False, allow_split=False, unlock_other_unhi=True)
        still_missing_w1_split = [sid for sid in missing_unhi if sid not in placed_synth_ids]
        if still_missing_w1_split:
            _run_unhi_rescue_pass(still_missing_w1_split, allow_next_week=False, allow_split=True, unlock_other_unhi=False)
        still_missing_next = [sid for sid in missing_unhi if sid not in placed_synth_ids]
        if still_missing_next:
            _run_unhi_rescue_pass(still_missing_next, allow_next_week=True, allow_split=False, unlock_other_unhi=False)
        still_missing_split = [sid for sid in missing_unhi if sid not in placed_synth_ids]
        if still_missing_split:
            _run_unhi_rescue_pass(still_missing_split, allow_next_week=True, allow_split=True, unlock_other_unhi=False)

    new_blocks: List[Dict[str, Any]] = []
    reserved_bids = {str(orig_meta.get("block_id") or "") for orig_meta in meta_by_synth_tid.values()}
    seen_out_bids: Set[str] = set()
    placed_synth_ids = set()
    for b in accumulated_blocks:
        placed_synth_ids.add(b.task_id)
        orig_meta = meta_by_synth_tid.get(b.task_id, {})
        orig_bid = str(orig_meta.get("block_id") or b.block_id)
        orig_tid = str(orig_meta.get("task_id") or b.task_id)
        is_hi = orig_bid in highlighted_ids
        if orig_bid in seen_out_bids:
            suf = 2
            while f"{orig_tid}_P{suf}" in seen_out_bids or f"{orig_tid}_P{suf}" in reserved_bids:
                suf += 1
            orig_bid = f"{orig_tid}_P{suf}"
        seen_out_bids.add(orig_bid)
        b_dict = b.model_dump(mode="json")
        b_dict.update(
            {
                "block_id": orig_bid,
                "task_id": orig_tid,
                "title": orig_meta.get("title") or b.title,
                "category": orig_meta.get("category") or b.category,
                "priority": orig_meta.get("priority") or b.priority,
                "cognitive_load": orig_meta.get("cognitive_load") or b.cognitive_load,
                "deadline_day": orig_meta.get("deadline_day"),
                "deadline_time": orig_meta.get("deadline_time") or "23:59",
                "due": orig_meta.get("due"),
                "state": "PINNED" if is_hi else "ACCEPTED",
            }
        )
        new_blocks.append(b_dict)

    # Safety net: a highlighted block must NEVER be silently dropped to overflow_tray
    for synth_tid, hi_entry in forced_hi_entries.items():
        if synth_tid not in placed_synth_ids:
            placed_synth_ids.add(synth_tid)
            new_blocks.append(hi_entry)

    new_blocks.sort(key=lambda b: (int(b.get("start_slot", 0)), str(b.get("block_id", ""))))

    overflow_tray: List[Dict[str, Any]] = []
    for synth_tid, orig_meta in meta_by_synth_tid.items():
        if synth_tid not in placed_synth_ids:
            overflow_tray.append(
                {
                    "cell_id": str(orig_meta.get("cell_id") or orig_meta.get("block_id") or f"CELL_{uuid.uuid4().hex[:5]}"),
                    "task_id": str(orig_meta.get("task_id") or f"TASK_{uuid.uuid4().hex[:5]}"),
                    "title": str(orig_meta.get("title") or "Công việc"),
                    "duration_min": _snap_15(orig_meta.get("duration_min") or 60),
                    "category": str(orig_meta.get("category") or "ASSIGNMENT"),
                    "priority": int(orig_meta.get("priority") or 3),
                    "cognitive_load": int(orig_meta.get("cognitive_load") or 2),
                    "deadline_day": orig_meta.get("deadline_day"),
                    "deadline_time": orig_meta.get("deadline_time") or "23:59",
                    "due": orig_meta.get("due"),
                }
            )
    return new_blocks, overflow_tray


def execute_workbench_drop_place(payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Handle dropping a Right-Tray cell or existing Left-Calendar block onto `(day, start_time)`.
    Enforces Q2 (dragged tray cells default to Highlighted) & Q3 (hard collision red flash vs
    automatic solver relocation of unhighlighted blocks).
    """
    profile = CommitmentsProfile.model_validate(payload.get("commitments") or {})
    scheduled_blocks = [dict(b) for b in (payload.get("scheduled_blocks") or []) if isinstance(b, dict)]
    tray_cells = [dict(c) for c in (payload.get("tray_cells") or []) if isinstance(c, dict)]
    raw_hi = payload.get("highlighted_ids") if payload.get("highlighted_ids") is not None else payload.get("highlighted_block_ids")
    highlighted_ids = {str(x) for x in (raw_hi or []) if x}
    algorithm = str(payload.get("algorithm") or "SCORED_GREEDY")

    source_type = str(payload.get("source_type") or payload.get("source") or "TRAY").upper()  # TRAY | CALENDAR
    item_id = str(payload.get("item_id") or "").strip()

    if payload.get("target_start_slot") is not None and not payload.get("day") and not payload.get("start_time"):
        day_label, start_hhmm = slot_to_day_time(int(payload["target_start_slot"]), is_end_time=False)
    else:
        day_label = str(payload.get("day") or "Monday").strip()
        start_hhmm = str(payload.get("start_time") or "08:00").strip()

    if parse_day_to_index(day_label) >= 7 and int(getattr(profile, "horizon_days", 7) or 7) < 14:
        profile = profile.model_copy(update={"horizon_days": 14}, deep=True)

    if source_type == "TRAY":
        cell = next((c for c in tray_cells if str(c.get("cell_id")) == item_id), None)
        if cell is None:
            raise ValueError(f"Tray cell '{item_id}' not found.")
        dur_min = _snap_15(cell.get("duration_min") or 60)
        collision = _check_hard_slot_collision(
            profile, scheduled_blocks, highlighted_ids, day_label, start_hhmm, dur_min, moving_block_id=None
        )
        if collision is not None:
            hi_list = sorted(highlighted_ids)
            return {
                "ok": False,
                "collision": collision,
                "scheduled_blocks": scheduled_blocks,
                "tray_cells": tray_cells,
                "highlighted_ids": hi_list,
                "highlighted_block_ids": hi_list,
            }

        s_slot = day_time_to_slot(day_label, start_hhmm, is_end_or_deadline=False)
        dur_slots = max(1, dur_min // MINUTES_PER_SLOT)
        e_slot = s_slot + dur_slots
        _, e_hhmm = slot_to_day_time(e_slot, is_end_time=True)
        new_bid = f"{cell.get('task_id') or 'WB'}_{uuid.uuid4().hex[:5].upper()}"

        eff_d_day, eff_d_time, eff_due = _ensure_deadline_covers_slot(
            cell, e_slot, profile.planning_week_start
        )
        placed_entry = {
            "block_id": new_bid,
            "task_id": str(cell.get("task_id") or new_bid),
            "title": str(cell.get("title") or "Công việc mới"),
            "day": day_label,
            "start_time": start_hhmm,
            "end_time": e_hhmm,
            "start_slot": s_slot,
            "end_slot": e_slot,
            "duration_min": dur_min,
            "category": str(cell.get("category") or "ASSIGNMENT"),
            "priority": int(cell.get("priority") or 3),
            "cognitive_load": int(cell.get("cognitive_load") or 2),
            "deadline_day": eff_d_day,
            "deadline_time": eff_d_time or "23:59",
            "due": eff_due,
            "state": "PINNED",
        }
        remaining_tray = [c for c in tray_cells if str(c.get("cell_id")) != item_id]
        # Default rule (M5_more01 line 8 & Q2): cell dragged from Right Tab is HIGHLIGHTED by default!
        highlighted_ids.add(new_bid)
        repacked_blocks, overflow = _repack_workbench_calendar(
            profile, scheduled_blocks + [placed_entry], highlighted_ids, algorithm=algorithm
        )
        hi_list = sorted(highlighted_ids)
        return {
            "ok": True,
            "collision": None,
            "placed_block_id": new_bid,
            "scheduled_blocks": repacked_blocks,
            "tray_cells": remaining_tray + overflow,
            "highlighted_ids": hi_list,
            "highlighted_block_ids": hi_list,
        }

    # Moving an existing block on Left Calendar
    blk = next((b for b in scheduled_blocks if str(b.get("block_id")) == item_id), None)
    if blk is None:
        raise ValueError(f"Calendar block '{item_id}' not found.")
    dur_min = _snap_15(blk.get("duration_min") or ((int(blk.get("end_slot", 4)) - int(blk.get("start_slot", 0))) * 15))
    collision = _check_hard_slot_collision(
        profile, scheduled_blocks, highlighted_ids, day_label, start_hhmm, dur_min, moving_block_id=item_id
    )
    if collision is not None:
        hi_list = sorted(highlighted_ids)
        return {
            "ok": False,
            "collision": collision,
            "scheduled_blocks": scheduled_blocks,
            "tray_cells": tray_cells,
            "highlighted_ids": hi_list,
            "highlighted_block_ids": hi_list,
        }

    s_slot = day_time_to_slot(day_label, start_hhmm, is_end_or_deadline=False)
    e_slot = s_slot + max(1, dur_min // MINUTES_PER_SLOT)
    _, e_hhmm = slot_to_day_time(e_slot, is_end_time=True)
    updated_list: List[Dict[str, Any]] = []
    for b in scheduled_blocks:
        if str(b.get("block_id")) == item_id:
            eff_d_day, eff_d_time, eff_due = _ensure_deadline_covers_slot(
                b, e_slot, profile.planning_week_start
            )
            b_upd = dict(
                b,
                day=day_label,
                start_time=start_hhmm,
                end_time=e_hhmm,
                start_slot=s_slot,
                end_slot=e_slot,
                duration_min=dur_min,
                deadline_day=eff_d_day,
                deadline_time=eff_d_time or "23:59",
                due=eff_due,
            )
            updated_list.append(b_upd)
        else:
            updated_list.append(b)

    # Pin at user-dropped slot so solver relocates any overlapped unhighlighted block around it
    was_highlighted = item_id in highlighted_ids
    temp_hi = set(highlighted_ids) | {item_id}
    repacked_blocks, overflow = _repack_workbench_calendar(
        profile, updated_list, temp_hi, algorithm=algorithm
    )
    if was_highlighted:
        highlighted_ids.add(item_id)
    else:
        highlighted_ids.add(item_id)

    hi_list = sorted(highlighted_ids)
    return {
        "ok": True,
        "collision": None,
        "placed_block_id": item_id,
        "scheduled_blocks": repacked_blocks,
        "tray_cells": tray_cells + overflow,
        "highlighted_ids": hi_list,
        "highlighted_block_ids": hi_list,
    }


_WB_TITLE_STOPWORDS = frozenset({
    "bai", "tap", "lam", "viec", "phan", "buoi", "phien", "ngay", "tuan",
    "trong", "thanh", "gio", "phut", "cho", "cua", "nay", "de", "va", "voi",
})


def _extract_item_day_lower(item: Dict[str, Any]) -> str:
    raw_day = str(item.get("day") or item.get("deadline_day") or "").strip().lower()
    if raw_day:
        return raw_day
    due_val = str(item.get("due") or "").strip()
    if due_val:
        try:
            dt = parse_iso_datetime(due_val)
            return WEEKDAYS[dt.weekday()].lower()
        except Exception:
            pass
    return ""


def _detect_workbench_side_hint(prompt_norm: str) -> Optional[str]:
    if re.search(r"\b(?:ben\s*phai|khay\s*phai|o\s*phai|trong\s*khay|khay\s*cho|tab\s*phai)\b", prompt_norm):
        return "TRAY"
    if re.search(r"\b(?:ben\s*trai|lich\s*trai|o\s*trai|tren\s*lich|tab\s*trai|khung\s*lich)\b", prompt_norm):
        return "CALENDAR"
    return None


def _score_workbench_item(
    prompt_norm: str,
    item: Dict[str, Any],
    prefer_day: Optional[str] = None,
) -> int:
    raw_title = str(item.get("title") or "")
    cleaned_title = re.sub(r"\s*\(Phần\s*\d+/\d+\)\s*", " ", raw_title)
    title_norm = _strip_accents(cleaned_title).lower()
    tokens = [w for w in re.findall(r"[a-z0-9]+", title_norm) if len(w) >= 2]
    if not tokens:
        return 0
    hits = [tok for tok in tokens if re.search(rf"\b{re.escape(tok)}\b", prompt_norm)]
    if not hits:
        return 0
    meaningful_hits = [tok for tok in hits if tok not in _WB_TITLE_STOPWORDS]
    if not meaningful_hits and len(hits) < len(tokens):
        return 0
    score = len(meaningful_hits) * 10 + len(hits) * 2
    if prefer_day:
        item_day = _extract_item_day_lower(item)
        pref_low = prefer_day.strip().lower()
        if item_day:
            if item_day == pref_low:
                score += 4
            elif item_day.replace("next ", "") == pref_low.replace("next ", ""):
                score += 2
    return score


def _match_item_scored(
    prompt_norm: str,
    items: List[Dict[str, Any]],
    prefer_day: Optional[str] = None,
    selected_ids: Optional[Set[str]] = None,
    id_key: str = "cell_id",
) -> Tuple[Optional[Dict[str, Any]], int]:
    best_item = None
    best_score = 0
    for it in items:
        sc = _score_workbench_item(prompt_norm, it, prefer_day=prefer_day)
        if sc > 0 and selected_ids and str(it.get(id_key) or "") in selected_ids:
            sc += 1
        if sc > best_score:
            best_score = sc
            best_item = it
    return best_item, best_score


def _match_item_by_text(
    prompt_norm: str,
    items: List[Dict[str, Any]],
    id_key: str,
    *,
    allow_single_fallback: bool = False,
    prefer_day: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    best_item, best_score = _match_item_scored(prompt_norm, items, prefer_day=prefer_day, id_key=id_key)
    if best_item is not None and best_score > 0:
        return best_item
    return items[0] if (allow_single_fallback and len(items) == 1) else None


def _resolve_workbench_target(
    prompt_norm: str,
    tray_cells: List[Dict[str, Any]],
    scheduled_blocks: List[Dict[str, Any]],
    selected_tray_ids: Set[str],
    *,
    prefer_day: Optional[str] = None,
    action_override: str = "",
    allow_cal: bool = True,
) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """
    Resolve target cell/block prioritizing explicit text mentions, day hints, and side hints
    ("khay phải"/"bên trái") over stale checkbox selection.
    """
    side_hint = _detect_workbench_side_hint(prompt_norm)
    tray_best, tray_score = _match_item_scored(
        prompt_norm,
        tray_cells,
        prefer_day=prefer_day,
        selected_ids=selected_tray_ids,
        id_key="cell_id",
    )
    cal_best, cal_score = (
        _match_item_scored(prompt_norm, scheduled_blocks, prefer_day=prefer_day, id_key="block_id")
        if allow_cal
        else (None, 0)
    )
    if tray_score > 0 or cal_score > 0:
        if side_hint == "TRAY" and tray_score > 0 and tray_best is not None:
            return tray_best, None
        if side_hint == "CALENDAR" and cal_score > 0 and cal_best is not None:
            return None, cal_best
        if tray_score >= cal_score and tray_best is not None:
            return tray_best, None
        if cal_best is not None:
            return None, cal_best

    selected_tray = next((c for c in tray_cells if str(c.get("cell_id")) in selected_tray_ids), None)
    if selected_tray is not None and side_hint != "CALENDAR":
        return selected_tray, None
    if len(tray_cells) == 1 and side_hint != "CALENDAR" and (action_override or not scheduled_blocks):
        return tray_cells[0], None
    return None, None


def execute_workbench_chat_tool(payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Direct Action Mini-Chat for Manual Workbench Right Tab (`M5_more01.md` Line 14):
    Executes cell tools (`SPLIT`, `MERGE`, `RESIZE`, `HIGHLIGHT/UNHIGHLIGHT`, `RETURN_TO_TRAY`,
    `PLACE_AT_SLOT`, `AUTO_PLACE_TRAY`) directly on draft state — NEVER emits suggestion cards!
    """
    t0 = time.perf_counter()
    action_override = str(payload.get("action") or "").strip().upper()
    prompt = str(payload.get("prompt") or "").strip()
    if action_override == "SPLIT" and not prompt:
        prompt = f"tách thành {int(payload.get('parts') or 2)} phần"
    elif action_override == "RESIZE" and not prompt:
        prompt = f"đổi thời lượng thành {int(payload.get('duration_min') or 60)} phút"
    elif action_override == "MERGE" and not prompt:
        prompt = f"gộp tất cả thành {payload.get('new_title') or 'Công việc gộp'}"
    norm = _strip_accents(prompt).lower()
    profile = CommitmentsProfile.model_validate(payload.get("commitments") or {})
    scheduled_blocks = [dict(b) for b in (payload.get("scheduled_blocks") or []) if isinstance(b, dict)]
    tray_cells = [dict(c) for c in (payload.get("tray_cells") or []) if isinstance(c, dict)]
    raw_hi = payload.get("highlighted_ids") if payload.get("highlighted_ids") is not None else payload.get("highlighted_block_ids")
    highlighted_ids = {str(x) for x in (raw_hi or []) if x}
    raw_sel = payload.get("selected_tray_ids") if payload.get("selected_tray_ids") is not None else payload.get("target_ids")
    selected_tray_ids = {str(x) for x in (raw_sel or []) if x}
    algorithm = str(payload.get("algorithm") or "SCORED_GREEDY")

    now_day = _resolve_now_weekday(profile)
    day_tok = _resolve_day_token(prompt, now_day)

    # 1. SPLIT tool: "tách / chia [ô] thành N phần/phiên" or "mỗi phần 30 phút"
    if re.search(r"\b(?:tach|chia(?:\s*nho)?|split)\b", norm):
        target, cal_target = _resolve_workbench_target(
            norm,
            tray_cells,
            scheduled_blocks,
            selected_tray_ids,
            prefer_day=day_tok,
            action_override=action_override,
            allow_cal=True,
        )
        src_item = target if target is not None else cal_target
        if src_item is None:
            return {
                "ok": False,
                "tool_used": "SPLIT",
                "reply_vi": "Mình chưa rõ bạn muốn tách ô nào. Hãy nêu tên công việc trên lịch hoặc tích chọn ô trong khay bên phải nhé!",
                "scheduled_blocks": scheduled_blocks,
                "tray_cells": tray_cells,
                "highlighted_ids": sorted(highlighted_ids),
                "collision": None,
            }
        total_dur = _snap_15(src_item.get("duration_min") or 60)
        if total_dur < 30:
            return {
                "ok": False,
                "tool_used": "SPLIT",
                "reply_vi": f"Ô \"{src_item['title']}\" chỉ dài {total_dur} phút (tối thiểu 15 phút/ô) nên không thể tách nhỏ hơn.",
                "scheduled_blocks": scheduled_blocks,
                "tray_cells": tray_cells,
                "highlighted_ids": sorted(highlighted_ids),
                "collision": None,
            }
        m_parts = re.search(r"\b(?:thanh\s*)?(\d+)\s*(?:phan|phien|o|cell|buoi|chang|khuc|dot|lan)\b", norm)
        dur_hint, dur_inferred = _extract_flexible_duration_min(norm)
        if m_parts:
            n_parts = max(2, min(total_dur // 15, int(m_parts.group(1))))
        elif not dur_inferred and dur_hint and dur_hint >= 15:
            chunk_sz = _snap_15(dur_hint)
            n_parts = max(2, min(total_dur // 15, int(round(total_dur / float(chunk_sz)))))
        else:
            n_parts = 2

        total_slots = total_dur // 15
        base_s, rem_s = divmod(total_slots, n_parts)
        part_durs = [(base_s + (1 if i < rem_s else 0)) * 15 for i in range(n_parts)]

        base_title = re.sub(r"\s*\(Phần\s*\d+/\d+\)\s*$", "", str(src_item.get("title") or "Công việc")).strip()
        split_parts = [
            {
                "cell_id": f"CELL_{uuid.uuid4().hex[:6].upper()}",
                "task_id": f"{src_item.get('task_id') or 'T'}_S{idx}_{uuid.uuid4().hex[:3].upper()}",
                "title": f"{base_title} (Phần {idx}/{n_parts})",
                "duration_min": pd,
                "category": str(src_item.get("category") or "ASSIGNMENT"),
                "priority": int(src_item.get("priority") or 3),
                "cognitive_load": int(src_item.get("cognitive_load") or 2),
                "deadline_day": src_item.get("deadline_day"),
                "deadline_time": src_item.get("deadline_time") or "23:59",
                "due": src_item.get("due"),
            }
            for idx, pd in enumerate(part_durs, start=1)
        ]

        if target is not None:
            new_tray: List[Dict[str, Any]] = []
            for c in tray_cells:
                if str(c.get("cell_id")) == str(target.get("cell_id")):
                    new_tray.extend(split_parts)
                else:
                    new_tray.append(c)
            new_blocks = scheduled_blocks
            reply_txt = f"✂️ Đã tách **\"{base_title}\"** ({total_dur}p) thành **{n_parts} ô** ({' + '.join(f'{d}p' for d in part_durs)}) trong khay chờ."
        else:
            cal_bid = str(cal_target.get("block_id") or "")
            new_blocks = [b for b in scheduled_blocks if str(b.get("block_id")) != cal_bid]
            highlighted_ids.discard(cal_bid)
            new_tray = list(tray_cells) + split_parts
            reply_txt = f"✂️ Đã đưa **\"{base_title}\"** ({total_dur}p) từ lịch về khay chờ và tách thành **{n_parts} ô** ({' + '.join(f'{d}p' for d in part_durs)})."

        return {
            "ok": True,
            "tool_used": "SPLIT",
            "reply_vi": reply_txt,
            "scheduled_blocks": new_blocks,
            "tray_cells": new_tray,
            "highlighted_ids": sorted(highlighted_ids),
            "collision": None,
            "execution_time_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        }

    # 2. MERGE tool: "gộp ... thành <Tên mới>"
    if re.search(r"\b(?:gop|hop\s*nhat|merge|gom)\b", norm):
        chosen = [c for c in tray_cells if str(c.get("cell_id")) in selected_tray_ids]
        if len(chosen) < 2:
            matched_all = [
                c
                for c in tray_cells
                if any(
                    len(tok) >= 3 and re.search(rf"\b{re.escape(tok)}\b", norm)
                    for tok in re.findall(r"[a-z0-9]+", _strip_accents(str(c.get("title") or "")).lower())
                )
            ]
            chosen = matched_all if len(matched_all) >= 2 else (tray_cells if len(tray_cells) >= 2 and "tat ca" in norm else chosen)
        if len(chosen) < 2:
            return {
                "ok": False,
                "tool_used": "MERGE",
                "reply_vi": "Hãy tích chọn ít nhất 2 ô ở khay bên phải (hoặc nêu rõ tên các ô) để mình gộp lại nhé!",
                "scheduled_blocks": scheduled_blocks,
                "tray_cells": tray_cells,
                "highlighted_ids": sorted(highlighted_ids),
                "collision": None,
            }
        m_title = re.search(
            r"(?:thành|thanh|tên\s*là|ten\s*la|với\s*tên|voi\s*ten|\bas\b)\s+[\"']?([^\"'\n]+?)[\"']?\s*$",
            prompt,
            flags=re.IGNORECASE,
        )
        merged_title = (
            m_title.group(1).strip(" .,:;-")
            if m_title and m_title.group(1).strip()
            else " + ".join(str(c.get("title") or "") for c in chosen[:2])
        )
        merged_dur = _snap_15(sum(int(c.get("duration_min") or 30) for c in chosen))
        chosen_ids = {str(c.get("cell_id")) for c in chosen}
        merged_cell = {
            "cell_id": f"CELL_{uuid.uuid4().hex[:6].upper()}",
            "task_id": f"TASK_MRG_{uuid.uuid4().hex[:5].upper()}",
            "title": merged_title,
            "duration_min": merged_dur,
            "category": str(chosen[0].get("category") or "ASSIGNMENT"),
            "priority": max(int(c.get("priority") or 3) for c in chosen),
            "cognitive_load": max(int(c.get("cognitive_load") or 2) for c in chosen),
            "deadline_day": next((c.get("deadline_day") for c in chosen if c.get("deadline_day")), None),
            "deadline_time": next((c.get("deadline_time") for c in chosen if c.get("deadline_time")), "23:59"),
            "due": min([str(c["due"]) for c in chosen if c.get("due")], default=None),
        }
        kept_tray = [c for c in tray_cells if str(c.get("cell_id")) not in chosen_ids] + [merged_cell]
        return {
            "ok": True,
            "tool_used": "MERGE",
            "reply_vi": f"🔗 Đã gộp {len(chosen)} ô thành **\"{merged_title}\"** (tổng thời lượng `{merged_dur}p`).",
            "scheduled_blocks": scheduled_blocks,
            "tray_cells": kept_tray,
            "highlighted_ids": sorted(highlighted_ids),
            "collision": None,
            "execution_time_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        }

    # 3. RESIZE duration tool: "đổi thời lượng ... thành 90 phút"
    if re.search(r"\b(?:thoi\s*luong|doi\s*gio\s*lam|tang\s*them|giam\s*xuong|set\s*duration|keo\s*dai)\b", norm):
        dur_val, dur_inferred = _extract_flexible_duration_min(norm)
        target_tray, _ = _resolve_workbench_target(
            norm,
            tray_cells,
            scheduled_blocks,
            selected_tray_ids,
            prefer_day=day_tok,
            action_override=action_override,
            allow_cal=False,
        )
        if target_tray and not dur_inferred and dur_val:
            cur_dur = int(target_tray.get("duration_min") or 60)
            if re.search(r"\b(?:tang\s*them|cong\s*them|them)\b", norm):
                snapped = _snap_15(cur_dur + dur_val)
            elif re.search(r"\b(?:giam\s*bot|bot\s*di|tru\s*bot)\b", norm):
                snapped = max(15, _snap_15(cur_dur - dur_val))
            else:
                snapped = _snap_15(dur_val)
            target_tray["duration_min"] = snapped
            return {
                "ok": True,
                "tool_used": "RESIZE",
                "reply_vi": f"⏱️ Đã cập nhật thời lượng của **\"{target_tray['title']}\"** thành `{snapped} phút`.",
                "scheduled_blocks": scheduled_blocks,
                "tray_cells": tray_cells,
                "highlighted_ids": sorted(highlighted_ids),
                "collision": None,
            }

    # 4. HIGHLIGHT / UNHIGHLIGHT lock toggle via chat
    if re.search(r"\b(?:bo\s*khoa|mo\s*khoa|tat\s*highlight|bo\s*ghim|unpin)\b", norm):
        blk = _match_item_by_text(norm, scheduled_blocks, "block_id", prefer_day=day_tok)
        if blk:
            highlighted_ids.discard(str(blk["block_id"]))
            return {
                "ok": True,
                "tool_used": "UNHIGHLIGHT",
                "reply_vi": f"🔓 Đã tắt viền Highlight (mở khóa di chuyển) cho **\"{blk['title']}\"**.",
                "scheduled_blocks": scheduled_blocks,
                "tray_cells": tray_cells,
                "highlighted_ids": sorted(highlighted_ids),
                "collision": None,
            }
    if re.search(r"\b(?:khoa\s*co\s*dinh|bat\s*highlight|ghim\s*o|ghim\s*bai|khoa\s*o)\b", norm):
        blk = _match_item_by_text(norm, scheduled_blocks, "block_id", prefer_day=day_tok)
        if blk:
            highlighted_ids.add(str(blk["block_id"]))
            return {
                "ok": True,
                "tool_used": "HIGHLIGHT",
                "reply_vi": f"📌 Đã bật viền Highlight (khóa cố định) cho **\"{blk['title']}\"**.",
                "scheduled_blocks": scheduled_blocks,
                "tray_cells": tray_cells,
                "highlighted_ids": sorted(highlighted_ids),
                "collision": None,
            }

    # 5. Move block back from Left Calendar -> Right Tray
    if re.search(r"\b(?:dua\s*ve|keo\s*ve|tra\s*ve|bo\s*ra\s*khay|sang\s*tab\s*phai|sang\s*ben\s*phai)\b", norm):
        blk = _match_item_by_text(norm, scheduled_blocks, "block_id", prefer_day=day_tok)
        if blk:
            bid = str(blk["block_id"])
            scheduled_blocks = [b for b in scheduled_blocks if str(b.get("block_id")) != bid]
            highlighted_ids.discard(bid)
            tray_cells.append(
                {
                    "cell_id": f"CELL_{uuid.uuid4().hex[:6].upper()}",
                    "task_id": str(blk.get("task_id") or bid),
                    "title": str(blk.get("title") or "Công việc"),
                    "duration_min": _snap_15(blk.get("duration_min") or 60),
                    "category": str(blk.get("category") or "ASSIGNMENT"),
                    "priority": int(blk.get("priority") or 3),
                    "cognitive_load": int(blk.get("cognitive_load") or 2),
                    "deadline_day": blk.get("deadline_day"),
                    "deadline_time": blk.get("deadline_time") or "23:59",
                    "due": blk.get("due"),
                }
            )
            return {
                "ok": True,
                "tool_used": "RETURN_TO_TRAY",
                "reply_vi": f"↩️ Đã chuyển **\"{blk['title']}\"** từ lịch về lại khay chờ bên phải.",
                "scheduled_blocks": scheduled_blocks,
                "tray_cells": tray_cells,
                "highlighted_ids": sorted(highlighted_ids),
                "collision": None,
            }

    # 6. Place cell at specific day + time ("xếp/đặt ... vào 8h sáng thứ 4")
    s_range, _ = _extract_time_range(norm)
    single_m = re.search(
        r"\b(?:luc|vao|tu)?\s*(\d{1,2})\s*(?::|h|gio)\s*(\d{1,2}|ruoi)?\s*(am|pm)?\s*(sang|trua|chieu|toi|dem)?\b",
        norm,
    )
    start_hhmm = s_range
    if not start_hhmm and single_m:
        start_hhmm = _parse_clock_token(
            single_m.group(1), single_m.group(2), single_m.group(3), single_m.group(4)
        )
        if start_hhmm:
            hh, mm = map(int, start_hhmm.split(":"))
            if 1 <= hh <= 11 and re.search(r"\b(?:chieu|toi|dem)\b", norm) and not re.search(r"\b(?:sang|am)\b", norm):
                start_hhmm = f"{hh + 12:02d}:{mm:02d}"

    if day_tok and start_hhmm:
        tray_item, cal_item = _resolve_workbench_target(
            norm,
            tray_cells,
            scheduled_blocks,
            selected_tray_ids,
            prefer_day=day_tok,
            action_override=action_override,
            allow_cal=True,
        )
        if tray_item is not None:
            drop_res = execute_workbench_drop_place(
                {
                    "commitments": profile.model_dump(mode="json"),
                    "scheduled_blocks": scheduled_blocks,
                    "tray_cells": tray_cells,
                    "highlighted_ids": list(highlighted_ids),
                    "source_type": "TRAY",
                    "item_id": tray_item["cell_id"],
                    "day": day_tok,
                    "start_time": start_hhmm,
                    "algorithm": algorithm,
                }
            )
            if not drop_res["ok"]:
                return {
                    "ok": False,
                    "tool_used": "PLACE_AT_SLOT",
                    "reply_vi": f"🚫 {drop_res['collision']['reason_vi']}",
                    "scheduled_blocks": drop_res["scheduled_blocks"],
                    "tray_cells": drop_res["tray_cells"],
                    "highlighted_ids": drop_res["highlighted_ids"],
                    "collision": drop_res["collision"],
                }
            day_vi = _WEEKDAY_VI_MAP.get(day_tok, day_tok)
            return {
                "ok": True,
                "tool_used": "PLACE_AT_SLOT",
                "reply_vi": f"📌 Đã đặt **\"{tray_item['title']}\"** vào **{day_vi} lúc {start_hhmm}** (mặc định bật khóa Highlight) và tự động sắp lại các ô không khóa.",
                "scheduled_blocks": drop_res["scheduled_blocks"],
                "tray_cells": drop_res["tray_cells"],
                "highlighted_ids": drop_res["highlighted_ids"],
                "collision": None,
            }

        if cal_item is None:
            cal_item = _match_item_by_text(norm, scheduled_blocks, "block_id", prefer_day=day_tok)
        if cal_item is not None:
            drop_res = execute_workbench_drop_place(
                {
                    "commitments": profile.model_dump(mode="json"),
                    "scheduled_blocks": scheduled_blocks,
                    "tray_cells": tray_cells,
                    "highlighted_ids": list(highlighted_ids),
                    "source_type": "CALENDAR",
                    "item_id": cal_item["block_id"],
                    "day": day_tok,
                    "start_time": start_hhmm,
                    "algorithm": algorithm,
                }
            )
            if not drop_res["ok"]:
                return {
                    "ok": False,
                    "tool_used": "PLACE_AT_SLOT",
                    "reply_vi": f"🚫 {drop_res['collision']['reason_vi']}",
                    "scheduled_blocks": drop_res["scheduled_blocks"],
                    "tray_cells": drop_res["tray_cells"],
                    "highlighted_ids": drop_res["highlighted_ids"],
                    "collision": drop_res["collision"],
                }
            day_vi = _WEEKDAY_VI_MAP.get(day_tok, day_tok)
            return {
                "ok": True,
                "tool_used": "PLACE_AT_SLOT",
                "reply_vi": f"📌 Đã chuyển **\"{cal_item['title']}\"** sang **{day_vi} lúc {start_hhmm}** và khóa Highlight.",
                "scheduled_blocks": drop_res["scheduled_blocks"],
                "tray_cells": drop_res["tray_cells"],
                "highlighted_ids": drop_res["highlighted_ids"],
                "collision": None,
            }

    # 7. Auto-place all remaining tray cells respecting highlighted locks!
    if tray_cells and re.search(r"\b(?:xep\s*tu\s*dong|tu\s*dong\s*xep|xep\s*het|sap\s*xep\s*het|xep\s*vao\s*lich|auto)\b", norm):
        combined_units = list(scheduled_blocks)
        tray_bids: Set[str] = set()
        for tc in tray_cells:
            tray_bid = f"{tc.get('task_id') or 'WB'}_{uuid.uuid4().hex[:5].upper()}"
            tray_bids.add(tray_bid)
            combined_units.append(
                {
                    "block_id": tray_bid,
                    "task_id": str(tc.get("task_id") or f"TASK_{uuid.uuid4().hex[:5]}"),
                    "title": str(tc.get("title") or "Công việc"),
                    "duration_min": _snap_15(tc.get("duration_min") or 60),
                    "category": str(tc.get("category") or "ASSIGNMENT"),
                    "priority": int(tc.get("priority") or 3),
                    "cognitive_load": int(tc.get("cognitive_load") or 2),
                    "deadline_day": tc.get("deadline_day"),
                    "deadline_time": tc.get("deadline_time") or "23:59",
                    "due": tc.get("due"),
                    "start_slot": -1,
                    "end_slot": -1,
                }
            )
        repacked, overflow = _repack_workbench_calendar(
            profile, combined_units, highlighted_ids, algorithm=algorithm
        )
        placed_cnt = sum(1 for b in repacked if str(b.get("block_id") or "") in tray_bids)
        return {
            "ok": True,
            "tool_used": "AUTO_PLACE_TRAY",
            "reply_vi": f"✨ Đã xếp tự động **{placed_cnt}/{len(tray_cells)} ô** từ khay phải vào chỗ trống hợp lệ (giữ cố định toàn bộ các ô đang Highlight).",
            "scheduled_blocks": repacked,
            "tray_cells": overflow,
            "highlighted_ids": sorted(highlighted_ids),
            "collision": None,
        }

    return {
        "ok": False,
        "tool_used": "HELP",
        "reply_vi": (
            "Ở chế độ chỉnh thủ công, mình hỗ trợ thực thi công cụ trực tiếp thay bạn:\n"
            "• **Tách ô:** *\"Tách bài Giải tích thành 2 phần\"*\n"
            "• **Gộp ô:** *\"Gộp các ô đang chọn thành Ôn tập tổng hợp\"*\n"
            "• **Đổi thời lượng:** *\"Đổi thời lượng bài Giải tích thành 90 phút\"*\n"
            "• **Đặt thẳng vào lịch:** *\"Đặt bài Giải tích vào 8h sáng Thứ 4\"* hoặc *\"Xếp tự động hết các ô bên phải\"*"
        ),
        "scheduled_blocks": scheduled_blocks,
        "tray_cells": tray_cells,
        "highlighted_ids": sorted(highlighted_ids),
        "collision": None,
    }
