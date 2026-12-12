"""
Conversational Scheduling Turn Handlers (`smartschedule.api.chat.handlers`).

Routes user turns cleanly across:
  - MODIFY_HIDDEN (SHA-256 task keyword traceability + hidden parameter tuning)
  - ADJUST_DEADLINE (Deadline update + remaining-time/habit/EWMA buffer recalculation)
  - ADD_RECURRING (Fixed daily/weekly event with multi-turn slot filling)
  - ADD_TASK (Merged Online Context Model + Clause-Level Title Condenser + cross-day bounds)
  - v1.0-alpha M4 grounded router (`nlp/intent_classifier.py` + `api/chat/lifecycle_intents.py`):
    DELETE_ITEM, COMPLETE_TASK, QUERY_SCHEDULE, ADAPT_NEXT_WEEK (M5), BATCH_ADD_TASKS,
    LINK_DEPENDENCY (P10 DAG + cycle guard), attachment cross-check (M7, P14a),
    DISRUPTION_REPAIR (-> M5) and UPDATE_PROFILE_HABIT (-> M3).

Plug-ins owned by other members are imported fault-tolerantly so this router passes its tests
whatever the merge order of `M3` / `M5` / `M7` is.
"""

from __future__ import annotations

import copy
import functools
import inspect
import os
import re
import time
import uuid
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional, Tuple

from smartschedule.api.chat.scope_guard import build_out_of_scope_response, is_out_of_scope_request
from smartschedule.api.chat.brain_executor import (
    apply_avoid_windows_safely,
    execute_brain_plan,
    validate_fixed_interval_against_definition,
)
from smartschedule.api.chat.edge_cases import (
    analyze_schedule_edge_cases,
    compute_remaining_and_habit_buffer,
)
from smartschedule.api.chat.lifecycle_intents import (
    P10_RULE,
    P14A_RULE,
    ChatTurnContext,
    build_milestone_tasks,
    detect_doc_choice,
    digest_all_attachments,
    digest_attachments,
    doc_conflict_response,
    expand_or_attach_tasks_from_digests,
    expand_quantified_tasks_without_attachments,
    find_dependency_cycle,
    cycle_clarification,
    handle_adapt_next_week,
    handle_batch_add_tasks,
    handle_complete_task,
    handle_delete_item,
    handle_link_dependency,
    handle_query_schedule,
    is_doc_underestimate,
    try_handle_task_progress_query,
)
from smartschedule.api.chat.rearrange_intents import (
    apply_task_ordering_transform,
    detect_rearrange_request,
)
from smartschedule.api.chat.schedule_edit_handler import (
    apply_conversational_schedule_edit,
    is_existing_task_placement_edit,
    is_schedule_modification_prompt,
)
from smartschedule.api.chat.thinking_stage import build_post_actions, build_thinking_summary
from smartschedule.core.controller import ScheduleController
from smartschedule.core.grid_manager import TimeGridManager
from smartschedule.core.models import CommitmentsProfile, FixedEvent, ScheduleBlock, Task
from smartschedule.core.solvers.base_solver import BaseScheduler
from smartschedule.core.storage import load_workspace_state, save_workspace_state
from smartschedule.core.task_tracer import (
    enrich_task_trace_metadata,
    extract_hidden_criteria_updates,
    resolve_target_task_from_prompt,
)
from smartschedule.core.utils import (
    SLOTS_PER_DAY,
    minutes_to_slots,
    parse_day_to_index,
    parse_iso_datetime,
    parse_time_to_slot_offset,
    round_up_to_15,
    slot_to_day_time,
    slot_to_iso,
)
from smartschedule.nlp.chat_brain import (
    BrainFixedEventSpec,
    BrainTaskSpec,
    BrainTaskUpdateSpec,
    ChatBrainPlan,
    assess_prompt_complexity,
    get_chat_brain_status,
    plan_chat_turn_with_llm,
)
from smartschedule.nlp.clause_condenser import (
    _OFFLINE_NL,
    _WEEKDAY_VI_MAP,
    _clean_conversational_title,
    _date_iso_for_weekday,
    _extract_cross_day_window,
    _extract_flexible_duration_min,
    _extract_recurring_days,
    _extract_time_range,
    _infer_fixed_category,
    _resolve_day_token,
    _resolve_now_weekday,
    extract_quantified_duration_spec,
)
from smartschedule.nlp.context_router import parse_context_with_online_model
from smartschedule.nlp.free_context_engine import extract_avoid_windows
from smartschedule.nlp.intent_classifier import IntentResult, classify_intent
from smartschedule.nlp.parser_controller import WEEKDAYS, _strip_accents
from smartschedule.nlp.temporal_normalizer import (
    extract_daily_quota_and_sessions,
    extract_relative_day_span,
    has_explicit_duration_signal,
    strip_temporal_span_and_quota_clauses,
)

# ---------------------------------------------------------------------------
# Fault-tolerant plug-ins (M5 / M7 / M3). Each is optional: when absent the
# router degrades to the v0.9 behaviour instead of failing to import.
# ---------------------------------------------------------------------------
try:  # M5 — conversational LOCAL_INSERTION repair (Pattern P8)
    from smartschedule.api.chat.disruption_chat import (  # type: ignore
        handle_disruption_chat_turn as _m5_disruption_turn,
        is_disruption_intent as _m5_is_disruption,
    )
except ImportError:  # pragma: no cover - exercised only on branches without M5
    _m5_disruption_turn = None
    _m5_is_disruption = None

try:  # M5 — cross-week preference adaptation (Pattern P13)
    from smartschedule.core.cross_week_adapter import adapt_preferences_for_next_week as _m5_adapt  # type: ignore
except ImportError:  # pragma: no cover
    _m5_adapt = None

try:  # M7 — DocumentConstraintDigest & Dual-Mode Decomposer (Pattern P14a)
    from smartschedule.nlp.doc_attachment_parser import (  # type: ignore
        decompose_attachment_to_tasks as _m7_decompose_doc,
        decompose_attachments_batch as _m7_decompose_batch,
        extract_attachment_text_with_meta as _m7_extract_meta,
        parse_document_constraint_digest as _m7_parse_doc,
    )
except ImportError:  # pragma: no cover
    _m7_parse_doc = None
    _m7_decompose_doc = None
    _m7_decompose_batch = None
    _m7_extract_meta = None

try:  # M3 — sleep / chronotype / habit chat
    from smartschedule.api.chat.profile_habit_chat import (  # type: ignore
        handle_profile_or_habit_turn as _m3_profile_turn,
        is_profile_or_habit_intent as _m3_is_profile,
    )
except ImportError:
    _m3_profile_turn = None
    _m3_is_profile = None


def _call_with_supported_kwargs(fn: Callable[..., Any], **kwargs: Any) -> Any:
    """Call `fn` passing only the keyword arguments its signature accepts (merge-order safety)."""
    try:
        params = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return fn(**kwargs)
    if any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
        return fn(**kwargs)
    return fn(**{k: v for k, v in kwargs.items() if k in params})


def _build_thinking_summary_compat(
    *,
    pattern_rules: Optional[List[Dict[str, str]]] = None,
    has_dag: bool = False,
    avoided_windows: Optional[List[str]] = None,
    parser_engine_used: Optional[str] = None,
    parse_ms: Optional[float] = None,
    **base: Any,
) -> Dict[str, Any]:
    """M2 may or may not have added `pattern_rules` / `has_dag` yet; inject them afterwards if not."""
    summary = _call_with_supported_kwargs(
        build_thinking_summary,
        pattern_rules=pattern_rules,
        has_dag=has_dag,
        avoided_windows=avoided_windows,
        parser_engine_used=parser_engine_used,
        parse_ms=parse_ms,
        **base,
    )
    if pattern_rules and not summary.get("pattern_rules"):
        summary["pattern_rules"] = list(pattern_rules)
    return summary


def _normalize_delegated_response(res: Dict[str, Any], fallback_algorithm: str) -> Dict[str, Any]:
    """Keep `thinking_summary.selected_algorithm` a real solver key (UI stores it as `activeSolver`)."""
    ts = res.get("thinking_summary")
    if isinstance(ts, dict):
        sel = str(ts.get("selected_algorithm") or "")
        if sel and sel not in ScheduleController.SOLVER_REGISTRY:
            ts["repair_engine"] = sel
            ts["selected_algorithm"] = fallback_algorithm if fallback_algorithm in ScheduleController.SOLVER_REGISTRY else "SCORED_GREEDY"
    return res


def _detect_intent(
    prompt: str,
    mode_hint: str,
    pending_draft: Optional[Dict[str, Any]],
    tasks: List[Dict[str, Any]],
    last_task_id: Optional[str],
    profile: CommitmentsProfile,
) -> str:
    norm = _strip_accents(prompt).lower()
    hint = (mode_hint or "AUTO").strip().upper()
    if pending_draft and pending_draft.get("intent"):
        return str(pending_draft["intent"])
    if hint in ("ADD_RECURRING", "ADD_TASK", "MODIFY_HIDDEN", "ADJUST_DEADLINE"):
        return hint

    deadline_adj_cue = bool(
        re.search(
            r"\b(?:doi|chuyen|gia\s*han|lui|cap\s*nhat|sua)\b.*\b(?:deadline|han\s*chot|han\s*nop|han)\b"
            r"|\b(?:deadline|han\s*chot|han\s*nop)\b.*\b(?:sang|thanh|ve|den|toi)\b"
            r"|\b(?:con\s*lai|lam\s*tiep|uoc\s*luong|estimate|moi\s*lam\s*duoc)\b",
            norm,
        )
    )
    if deadline_adj_cue and tasks:
        return "ADJUST_DEADLINE"

    recurring_cue = bool(
        re.search(
            r"\b(?:hang\s*ngay|moi\s*ngay|lap\s*lai|hang\s*tuan|moi\s*tuan|co\s*dinh|"
            r"moi\s*(?:thu\s*(?:[2-7]|hai|ba|tu|nam|sau|bay)|chu\s*nhat|cn|sang|trua|chieu|toi|dem)|"
            r"thoi\s*khoa\s*bieu|lich\s*hoc|lop\s*hoc|di\s*lam\s*them|bua\s*an|daily|weekly)\b",
            norm,
        )
    )
    now_day = _resolve_now_weekday(profile)
    # Bounded relative spans ("mỗi ngày 1 tiếng trong 3 ngày") are finite multi-day tasks, NOT infinite recurring events
    if recurring_cue and extract_relative_day_span(prompt, now_day, profile=profile) is None:
        return "ADD_RECURRING"
    has_cross_window = _extract_cross_day_window(norm, now_day) is not None
    dur_val, dur_inferred = _extract_flexible_duration_min(norm)
    has_explicit_dur = not dur_inferred and dur_val is not None
    has_add_verb = bool(re.match(r"^\s*(?:them|tao|add|create|len\s*lich|lam|hoc|on|viet|code|doc|chuan\s*bi|nop)\b", norm))
    has_modify_verb = bool(re.search(r"\b(?:sua|chinh|cap\s*nhat|dieu\s*chinh|tach|chia\s*nho|gop|nang\s*qua|qua\s*nang)\b", norm))

    if (has_cross_window or has_explicit_dur) and not has_modify_verb:
        return "ADD_TASK"

    trace = resolve_target_task_from_prompt(prompt, tasks, last_task_id=last_task_id)
    hidden = extract_hidden_criteria_updates(prompt, focus_preference=profile.focus_preference)
    if trace["matched"] and trace["confidence"] >= 0.60 and (hidden["has_hidden_updates"] or has_modify_verb) and not (has_add_verb and has_explicit_dur):
        return "MODIFY_HIDDEN"

    return "ADD_TASK"


def _finalize_solve_and_package(
    *,
    intent: str,
    profile: CommitmentsProfile,
    tasks_raw: List[Dict[str, Any]],
    pinned_raw: List[Dict[str, Any]],
    completed_blocks: Dict[str, Any],
    algorithm: str,
    workspace_id: str,
    auto_save: bool,
    mutated_task_id: Optional[str],
    context_note_vi: str,
    reply_vi: str,
    t0: float,
    traced_task: Optional[Dict[str, Any]] = None,
    remaining_estimation: Optional[Dict[str, Any]] = None,
    pattern_rules: Optional[List[Dict[str, str]]] = None,
    has_dag: bool = False,
    avoided_windows: Optional[List[str]] = None,
    parser_engine_used: Optional[str] = None,
    parse_ms: Optional[float] = None,
    quick_chips: Optional[List[Dict[str, str]]] = None,
    extra_fields: Optional[Dict[str, Any]] = None,
    prev_schedule: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    tasks_raw = [copy.deepcopy(t) for t in tasks_raw]
    task_models = [Task.model_validate(t) for t in tasks_raw]
    pinned_models = [ScheduleBlock.model_validate(pb) for pb in pinned_raw]
    orig_pin_bids = {pb.block_id for pb in pinned_models}
    pinned_tids = {pb.task_id for pb in pinned_models}

    dominant_subset = ("SCORED_GREEDY", "HYBRID_ALNS", "BACKTRACK")
    eff_algo = algorithm if algorithm in dominant_subset else "SCORED_GREEDY"
    escalated = False

    def _run_adaptive_solve(t_models: List[Task], pins: List[ScheduleBlock]):
        algo_used = eff_algo
        did_esc = False
        res_out, _ = ScheduleController.solve_schedule(
            profile=profile,
            tasks=t_models,
            algorithm=algo_used,
            pinned_blocks=pins,
        )
        if algo_used == "SCORED_GREEDY" and res_out.summary.tasks_unplaced > 0 and "HYBRID_ALNS" in ScheduleController.SOLVER_REGISTRY:
            alns_out, _ = ScheduleController.solve_schedule(
                profile=profile,
                tasks=t_models,
                algorithm="HYBRID_ALNS",
                pinned_blocks=pins,
            )
            if alns_out.summary.tasks_unplaced < res_out.summary.tasks_unplaced:
                res_out = alns_out
                algo_used = "HYBRID_ALNS"
                did_esc = True
        return res_out, algo_used, did_esc

    # Reserve explicitly forced clock slots before solving so unhighlighted tasks yield & relocate cleanly
    forced_tids_list = [str(x) for x in ((extra_fields or {}).get("forced_task_ids") or []) if x]
    if (extra_fields or {}).get("forced_clock_slot") and not forced_tids_list and mutated_task_id:
        forced_tids_list = [str(mutated_task_id)]
    forced_tid_set = set(forced_tids_list)
    forced_tmp_pins: List[ScheduleBlock] = []
    forced_spans: List[tuple] = []

    if extra_fields and extra_fields.get("fixed_event_added"):
        for fe_span in extra_fields.get("added_fixed_spans") or []:
            if isinstance(fe_span, (tuple, list)) and len(fe_span) == 2:
                forced_spans.append((int(fe_span[0]), int(fe_span[1])))

    if forced_tid_set:
        ws_iso = profile.planning_week_start
        horizon_slots = BaseScheduler.resolve_horizon_slots(
            task_models,
            week_start_iso=ws_iso,
            horizon_days=getattr(profile, "horizon_days", 7),
        )
        gm_forced = TimeGridManager(total_slots=horizon_slots)
        gm_forced.initialize_from_profile(profile)
        for pb in pinned_models:
            if pb.task_id in forced_tid_set:
                continue
            dur_p = pb.end_slot - pb.start_slot
            if dur_p > 0 and 0 <= pb.start_slot and pb.end_slot <= gm_forced.total_slots:
                if gm_forced.is_range_free(pb.start_slot, dur_p):
                    gm_forced.place_block(pb.start_slot, dur_p, pb.task_id, pb.title)

        for tm in task_models:
            if tm.task_id not in forced_tid_set or tm.task_id in pinned_tids:
                continue
            sa_sl = tm.resolve_start_after_slot(ws_iso)
            dl_sl = tm.resolve_deadline_slot(ws_iso)
            dur_sl = minutes_to_slots(tm.duration_min)
            if (
                sa_sl is not None
                and dl_sl is not None
                and dur_sl >= 1
                and dl_sl >= sa_sl + dur_sl
                and (dl_sl - sa_sl) <= dur_sl + 1
                and sa_sl + dur_sl <= gm_forced.total_slots
                and gm_forced.is_range_free(sa_sl, dur_sl)
            ):
                d_lbl, s_str = slot_to_day_time(sa_sl, is_end_time=False)
                _, e_str = slot_to_day_time(sa_sl + dur_sl, is_end_time=True)
                tmp_pin = ScheduleBlock(
                    block_id=f"{tm.task_id}_P1",
                    task_id=tm.task_id,
                    title=tm.title,
                    day=d_lbl,
                    start_time=s_str,
                    end_time=e_str,
                    start_slot=sa_sl,
                    end_slot=sa_sl + dur_sl,
                    start_iso=slot_to_iso(sa_sl, week_start_iso=ws_iso),
                    end_iso=slot_to_iso(sa_sl + dur_sl, week_start_iso=ws_iso),
                    duration_min=dur_sl * 15,
                    priority=tm.priority,
                    category=tm.category,
                    cognitive_load=tm.cognitive_load,
                    chunk_index=1,
                    total_chunks=1,
                    deadline_slot=dl_sl,
                    state="PINNED",
                )
                forced_tmp_pins.append(tmp_pin)
                forced_spans.append((sa_sl, sa_sl + dur_sl))
                gm_forced.place_block(sa_sl, dur_sl, tm.task_id, tm.title)

    solve_pins = pinned_models + forced_tmp_pins
    out, eff_algo, escalated = _run_adaptive_solve(task_models, solve_pins)

    # Unlock conflicting unhighlighted tasks' old tight clock locks if forced slot / fixed event displaced them
    if forced_spans and out.unplaced_tasks:
        ws_iso = profile.planning_week_start
        prev_colliding_tids: set[str] = set()
        for pb_prev in ((prev_schedule or {}).get("blocks") or []):
            if not isinstance(pb_prev, dict):
                continue
            p_tid = str(pb_prev.get("task_id") or "")
            if not p_tid:
                continue
            try:
                p_s = int(pb_prev.get("start_slot"))
                p_e = int(pb_prev.get("end_slot"))
            except (TypeError, ValueError):
                continue
            if any(fs < p_e and fe > p_s for fs, fe in forced_spans):
                prev_colliding_tids.add(p_tid)
        unplaced_tids = {str(u.get("task_id") or "") for u in out.unplaced_tasks}
        relaxed_any = False
        strict_clock_relaxed_tids: set[str] = set()
        for idx_t, t_d in enumerate(tasks_raw):
            o_tid = str(t_d.get("task_id") or "")
            if o_tid not in unplaced_tids or o_tid in forced_tid_set or o_tid in pinned_tids:
                continue
            tm_o = task_models[idx_t]
            o_sa = tm_o.resolve_start_after_slot(ws_iso)
            o_dl = tm_o.resolve_deadline_slot(ws_iso)
            o_dur = minutes_to_slots(tm_o.duration_min)
            win_lo = o_sa if o_sa is not None else 0
            win_hi = o_dl if o_dl is not None else 10**9
            overlaps_forced = (o_tid in prev_colliding_tids) or any(
                fs < win_hi and fe > win_lo for fs, fe in forced_spans
            )
            if not overlaps_forced:
                continue
            is_strict_clock_lock = bool(
                o_sa is not None
                and o_dl is not None
                and (o_dl - o_sa) <= o_dur + 1
            ) or (
                str(t_d.get("buffer_mode") or "").upper() == "NONE"
                and o_sa is not None
                and str(t_d.get("deadline_time") or "23:59") != "23:59"
            ) or (
                o_tid in prev_colliding_tids
                and str(t_d.get("deadline_time") or "23:59") != "23:59"
            )
            if o_sa is not None:
                t_d["start_after"] = None
                relaxed_any = True
            if is_strict_clock_lock:
                t_d["deadline_time"] = "23:59"
                t_d["due"] = None
                t_d["buffer_mode"] = "COGNITIVE_LOAD"
                t_d["work_rhythm"] = None
                t_d["is_splittable"] = int(t_d.get("duration_min") or 60) > 180
                strict_clock_relaxed_tids.add(o_tid)
                relaxed_any = True
            elif o_tid in prev_colliding_tids:
                strict_clock_relaxed_tids.add(o_tid)
            if relaxed_any:
                tasks_raw[idx_t] = enrich_task_trace_metadata(t_d)
                task_models[idx_t] = Task.model_validate(tasks_raw[idx_t])

        if relaxed_any or strict_clock_relaxed_tids:
            if relaxed_any:
                out, eff_algo, escalated = _run_adaptive_solve(task_models, solve_pins)
            if strict_clock_relaxed_tids and out.unplaced_tasks:
                still_unplaced = {str(u.get("task_id") or "") for u in out.unplaced_tasks}
                widened_any = False
                for idx_t, t_d in enumerate(tasks_raw):
                    o_tid = str(t_d.get("task_id") or "")
                    if o_tid in still_unplaced and o_tid in strict_clock_relaxed_tids:
                        t_d["deadline_day"] = None
                        t_d["deadline_time"] = "23:59"
                        t_d["due"] = None
                        tasks_raw[idx_t] = enrich_task_trace_metadata(t_d)
                        task_models[idx_t] = Task.model_validate(tasks_raw[idx_t])
                        widened_any = True
                if widened_any:
                    out, eff_algo, escalated = _run_adaptive_solve(task_models, solve_pins)

    if forced_tmp_pins:
        for blk in out.blocks:
            if blk.state == "PINNED" and blk.block_id not in orig_pin_bids:
                blk.state = "ACCEPTED"

    insights = ScheduleController.compute_schedule_insights(profile, out)
    sched_dict = out.model_dump()
    deferred_conflicts = (extra_fields or {}).get("deferred_conflicts") if isinstance(extra_fields, dict) else None
    deferred_unplaced = (extra_fields or {}).get("deferred_unplaced_items") if isinstance(extra_fields, dict) else None
    if isinstance(deferred_unplaced, list) and deferred_unplaced:
        existing_unp = list(sched_dict.get("unplaced_tasks") or [])
        existing_unp.extend(item for item in deferred_unplaced if isinstance(item, dict))
        sched_dict["unplaced_tasks"] = existing_unp
    sched_dict["unplaced"] = sched_dict["unplaced_tasks"]
    b_energies = insights.get("block_energies", {})
    for blk in sched_dict.get("blocks", []):
        blk["energy_level"] = b_energies.get(blk.get("block_id"))
    sched_dict["metrics"] = {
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
        "deep_peak_match_pct": insights.get("deep_peak_match_pct", 100.0),
        "avg_energy_level": insights.get("avg_energy_level", 0.0),
        "context_switches": insights.get("context_switches", 0),
        "batched_pairs": insights.get("batched_pairs", 0),
    }

    edge_case = analyze_schedule_edge_cases(profile, out, task_models)
    unplaced_list = list(out.unplaced_tasks or [])
    unplaced_by_id = {str(u.get("task_id") or ""): u for u in unplaced_list}
    placed_for_task = [b for b in out.blocks if mutated_task_id and b.task_id == mutated_task_id]
    mutated_title = next((str(t.get("title") or "") for t in tasks_raw if t.get("task_id") == mutated_task_id), "")

    # Collect multi-item affected tasks/habits so multi-task turns list EVERY item's placed times clearly
    multi_items: List[Dict[str, str]] = []
    seen_multi_keys: set[str] = set()
    raw_affected = (extra_fields or {}).get("affected_items") if isinstance(extra_fields, dict) else None
    if isinstance(raw_affected, list):
        for it in raw_affected:
            if isinstance(it, dict) and it.get("id"):
                k = f"{it.get('kind', 'task')}:{it['id']}"
                if k not in seen_multi_keys:
                    seen_multi_keys.add(k)
                    multi_items.append(
                        {
                            "kind": str(it.get("kind") or "task"),
                            "id": str(it["id"]),
                            "title": str(it.get("title") or it["id"]),
                        }
                    )
    elif isinstance(extra_fields, dict) and isinstance(extra_fields.get("created_task_ids"), list):
        for cid in extra_fields["created_task_ids"]:
            cid_s = str(cid or "")
            if cid_s and f"task:{cid_s}" not in seen_multi_keys:
                seen_multi_keys.add(f"task:{cid_s}")
                t_title = next((str(t.get("title") or cid_s) for t in tasks_raw if str(t.get("task_id") or "") == cid_s), cid_s)
                multi_items.append({"kind": "task", "id": cid_s, "title": t_title})

    if len(multi_items) > 1:
        item_lines: List[str] = []
        for it in multi_items:
            it_id = it["id"]
            it_kind = it["kind"]
            it_title = it["title"]
            if it_kind == "habit":
                blks = [b for b in out.blocks if b.task_id == it_id or b.task_id.startswith(f"{it_id}_")]
            else:
                blks = [b for b in out.blocks if b.task_id == it_id]
            blks = sorted(blks, key=lambda b: int(getattr(b, "start_slot", 0)))
            if blks:
                slots_str = ", ".join(
                    f"{b.start_time}–{b.end_time} {_WEEKDAY_VI_MAP.get(b.day, b.day)}"
                    for b in blks
                )
                item_lines.append(f"• **{it_title}**: {slots_str}")
            else:
                item_lines.append(f"• **{it_title}**: chưa xếp được")
        reply_vi = "Đã xếp lịch:\n" + "\n".join(item_lines)
        if isinstance(deferred_conflicts, list) and deferred_conflicts and "Chưa xếp được" not in reply_vi:
            def_lines = [
                f"• **{d.get('title')}** ({d.get('start_time')}–{d.get('end_time')} · {d.get('days_vi')}) — trùng **{d.get('reason')}**"
                for d in deferred_conflicts
                if isinstance(d, dict) and d.get("title")
            ]
            if def_lines:
                reply_vi += (
                    f"\n\n⚠️ Chưa xếp được **{len(def_lines)}** lịch bị trùng (đã đưa vào mục **Chưa xếp được**):\n"
                    + "\n".join(def_lines)
                )
    elif len(multi_items) == 1 and multi_items[0]["kind"] == "habit":
        h_it = multi_items[0]
        h_blks = sorted(
            [b for b in out.blocks if b.task_id == h_it["id"] or b.task_id.startswith(f"{h_it['id']}_")],
            key=lambda b: int(getattr(b, "start_slot", 0)),
        )
        if h_blks:
            h_slots = ", ".join(
                f"**{b.start_time}–{b.end_time} {_WEEKDAY_VI_MAP.get(b.day, b.day)}**"
                for b in h_blks
            )
            reply_vi = f"{reply_vi} Khung giờ: {h_slots}."
    elif mutated_task_id and str(mutated_task_id) in unplaced_by_id:
        u_info = unplaced_by_id[str(mutated_task_id)]
        title_show = mutated_title or str(u_info.get("title") or "công việc này")
        if edge_case and edge_case.get("type") == "PAST_TIME":
            reply_vi = f"Chưa thể xếp **{title_show}** vì thời gian đã qua."
        else:
            partial_txt = (
                f" (mới xếp được một phần vào {', '.join(f'{b.start_time}–{b.end_time}' for b in placed_for_task)})"
                if placed_for_task
                else ""
            )
            reply_vi = f"Chưa thể xếp đủ **{title_show}**{partial_txt} do thiếu giờ trống."
    elif placed_for_task:
        slots_txt = ", ".join(
            f"**{b.start_time} – {b.end_time} {_WEEKDAY_VI_MAP.get(b.day, b.day)}**"
            for b in placed_for_task
        )
        # DEF-3: Strip LLM-hallucinated clock timestamps not matching solver output blocks
        is_llm_reply = bool(
            parser_engine_used
            and str(parser_engine_used)
            not in ("regex", "free_deterministic_rules", "spacy_lazy", "deterministic_draft")
        )
        if is_llm_reply and reply_vi:
            actual_clock_tokens = {str(b.start_time) for b in placed_for_task} | {
                str(b.end_time) for b in placed_for_task
            }
            if isinstance(deferred_conflicts, list):
                for _dc in deferred_conflicts:
                    if isinstance(_dc, dict):
                        if _dc.get("start_time"):
                            actual_clock_tokens.add(str(_dc["start_time"]))
                        if _dc.get("end_time"):
                            actual_clock_tokens.add(str(_dc["end_time"]))
            mutated_task_obj = next((t for t in tasks_raw if t.get("task_id") == mutated_task_id), {})
            mutated_dl_time = str(mutated_task_obj.get("deadline_time") or "")
            mentioned_times = set()
            for m in re.finditer(
                r"\b([01]?\d|2[0-3]):([0-5]\d)\b"
                r"|\b([01]?\d|2[0-3])h([0-5]\d)\b"
                r"|\b(?:lúc|vào|từ|đến|tới|luc|vao|tu|den|toi)\s*([01]?\d|2[0-3])h\b"
                r"|\b([01]?\d|2[0-3])h(?=\s*(?:-|–|—|đến|tới|den|toi|sáng|trưa|chiều|tối|đêm|sang|trua|chieu|toi|dem)\b)",
                reply_vi,
                flags=re.IGNORECASE,
            ):
                if m.group(1) is not None:
                    hh, mm = int(m.group(1)), int(m.group(2))
                elif m.group(3) is not None:
                    hh, mm = int(m.group(3)), int(m.group(4))
                elif m.group(5) is not None:
                    hh, mm = int(m.group(5)), 0
                else:
                    hh, mm = int(m.group(6)), 0
                mentioned_times.add(f"{hh:02d}:{mm:02d}")
            hallucinated = [
                tok
                for tok in mentioned_times
                if tok not in actual_clock_tokens and tok != mutated_dl_time
            ]
            if hallucinated:
                reply_vi = f"Đã xếp **{mutated_title or 'công việc của bạn'}**."
        if slots_txt not in reply_vi:
            reply_vi = f"{reply_vi} Khung giờ: {slots_txt}."

    if out.summary.hard_constraint_violations > 0 and "trùng" not in reply_vi.lower():
        reply_vi = f"Có {out.summary.hard_constraint_violations} lịch bị trùng giờ cần kiểm tra. {reply_vi}"

    comm_dict = profile.model_dump(mode="json")

    if auto_save:
        save_workspace_state(
            {
                "suiteLabel": "Lịch trình của bạn",
                "commitments": comm_dict,
                "tasks": tasks_raw,
                "pinnedBlocks": pinned_raw,
                "completedBlocks": completed_blocks,
                "activeSolver": eff_algo,
            },
            workspace_id=workspace_id,
        )

    total_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    thinking_summary = _build_thinking_summary_compat(
        intent=intent,
        context_note_vi=context_note_vi,
        chosen_solver=eff_algo,
        escalated_from_greedy=escalated,
        exec_ms=float(out.execution_time_ms or total_ms),
        peak_match_pct=float(insights.get("peak_match_rate_pct", 100.0)),
        tasks_placed=int(out.summary.tasks_placed),
        tasks_total=int(out.summary.total_tasks_requested),
        pattern_rules=pattern_rules,
        has_dag=has_dag,
        avoided_windows=avoided_windows,
        parser_engine_used=parser_engine_used,
        parse_ms=parse_ms,
    )

    eff_quick_chips = list(quick_chips or [])
    if not eff_quick_chips and isinstance(extra_fields, dict):
        eff_quick_chips = list(extra_fields.get("deferred_quick_chips") or [])

    response = {
        "status": "APPLIED",
        "intent": intent,
        "finalized": edge_case is None or edge_case.get("type") not in ("DEADLOCK", "PAST_TIME"),
        "finalized_message_vi": (
            "Lịch đang thiếu giờ trống."
            if edge_case and edge_case.get("type") == "DEADLOCK"
            else "Một số việc có thời gian đã qua."
            if edge_case and edge_case.get("type") == "PAST_TIME"
            else "Đã cập nhật lịch trình."
        ),
        "reply_vi": reply_vi,
        "thinking_summary": thinking_summary,
        "pending_draft": None,
        "missing_fields": [],
        "quick_chips": eff_quick_chips,
        "mutated_task_id": mutated_task_id,
        "traced_task": traced_task,
        "remaining_estimation": remaining_estimation,
        "edge_case": edge_case,
        "post_actions": build_post_actions(mutated_task_id),
        "updated_commitments": comm_dict,
        "updated_tasks": tasks_raw,
        "updated_pinned_blocks": pinned_raw,
        "schedule": sched_dict,
        "execution_time_ms": total_ms,
    }
    if extra_fields:
        response.update(extra_fields)
    return response


def _resolve_profile_now_dt(profile: CommitmentsProfile) -> Optional[datetime]:
    raw_now = str(getattr(profile, "now", "") or "").strip()
    if not raw_now:
        return None
    try:
        return parse_iso_datetime(raw_now)
    except Exception:
        return None


def _resolve_day_time_dt(profile: CommitmentsProfile, day_label: str, hhmm: str) -> Optional[datetime]:
    try:
        day_iso = _date_iso_for_weekday(profile, str(day_label or "Monday"))
        base_dt = datetime.strptime(day_iso, "%Y-%m-%d")
        t_clean = str(hhmm or "23:59").strip()
        if t_clean == "24:00":
            dt_naive = base_dt + timedelta(days=1)
        else:
            hh, mm = map(int, t_clean.split(":"))
            dt_naive = base_dt.replace(hour=max(0, min(23, hh)), minute=max(0, min(59, mm)))
        return parse_iso_datetime(dt_naive.strftime("%Y-%m-%dT%H:%M:00+07:00"))
    except Exception:
        return None


def _build_past_time_clarification(
    *,
    intent: str,
    title: str,
    target_day: str,
    deadline_time: str,
    start_time: Optional[str],
    end_time: Optional[str],
    has_explicit_window: bool,
    profile: CommitmentsProfile,
    now_day: str,
    draft: Optional[Dict[str, Any]],
    tasks_raw: List[Dict[str, Any]],
    pinned_raw: List[Dict[str, Any]],
    t0: float,
) -> Optional[Dict[str, Any]]:
    now_dt = _resolve_profile_now_dt(profile)
    if now_dt is None:
        return None
    dl_dt = _resolve_day_time_dt(profile, target_day, deadline_time or "23:59")
    if dl_dt is None:
        return None
    start_dt = _resolve_day_time_dt(profile, target_day, start_time) if (has_explicit_window and start_time) else None

    past_deadline = dl_dt <= now_dt
    past_window_start = bool(has_explicit_window and start_dt is not None and start_dt < now_dt)
    if not past_deadline and not past_window_start:
        return None

    day_vi = _WEEKDAY_VI_MAP.get(str(target_day), str(target_day))
    now_day_vi = _WEEKDAY_VI_MAP.get(str(now_day), str(now_day))
    now_hm = now_dt.strftime("%H:%M")

    if has_explicit_window and start_time and end_time:
        reply_vi = (
            f"Không thể đặt **{title}** vào **{start_time}–{end_time} {day_vi}** "
            f"vì giờ này đã qua (hiện tại là **{now_hm} {now_day_vi}**). Bạn chọn giờ khác nhé:"
        )
    else:
        reply_vi = (
            f"Không thể đặt **{title}** vì hạn chót **{deadline_time or '23:59'} {day_vi}** "
            f"đã qua (hiện tại là **{now_hm} {now_day_vi}**). Bạn chọn thời điểm khác nhé:"
        )

    chips: List[Dict[str, Any]] = []
    if intent == "ADJUST_DEADLINE":
        if now_dt.hour < 23:
            chips.append({"label": "📅 Hôm nay 23:59", "prompt": "dời hạn sang 23:59 hôm nay"})
        chips.append({"label": "📅 Ngày mai 23:59", "prompt": "dời hạn sang 23:59 ngày mai"})
    else:
        if now_dt.hour < 21:
            next_h = min(21, now_dt.hour + 1)
            chips.append(
                {
                    "label": f"🕒 Hôm nay {next_h:02d}:00 – {next_h + 1:02d}:00",
                    "prompt": f"hôm nay từ {next_h:02d}:00 đến {next_h + 1:02d}:00",
                }
            )
        chips.append({"label": "🌅 Ngày mai 08:00 – 09:00", "prompt": "ngày mai từ 08:00 đến 09:00"})
    chips.append({"label": "❌ Hủy", "prompt": "Hủy thao tác"})

    retry_draft = None
    if draft is not None:
        retry_draft = dict(draft)
        for clear_k in (
            "start_time",
            "end_time",
            "deadline_day",
            "deadline_time",
            "start_after_day",
            "start_after_time",
            "has_time_bounds",
        ):
            retry_draft.pop(clear_k, None)

    return {
        "status": "NEEDS_CLARIFICATION",
        "intent": intent,
        "conflict": "TIME_IN_PAST",
        "reply_vi": reply_vi,
        "pending_draft": retry_draft,
        "missing_fields": ["time_range", "deadline_day"] if intent == "ADD_TASK" else ["deadline_day"],
        "quick_chips": chips,
        "post_actions": build_post_actions(),
        "updated_commitments": profile.model_dump(mode="json"),
        "updated_tasks": tasks_raw,
        "updated_pinned_blocks": pinned_raw,
        "execution_time_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }


def _maybe_offline_smalltalk_reply(
    *,
    norm_prompt: str,
    profile: CommitmentsProfile,
    tasks_raw: List[Dict[str, Any]],
    pinned_raw: List[Dict[str, Any]],
    t0: float,
) -> Optional[Dict[str, Any]]:
    """Handle pure greetings/thanks/help in offline regex mode instead of treating them as tasks."""
    cleaned = re.sub(r"[?!.,~]+", " ", norm_prompt).strip()
    if not cleaned or len(cleaned) > 60:
        return None
    if re.search(r"\d|\b(?:thu\s*[2-7]|chu\s*nhat|hom\s*nay|ngay\s*mai|tuan|phut|tieng|gio|deadline|xoa|huy|doi)\b", cleaned):
        return None
    if not re.match(
        r"^(?:(?:xin\s+)?chao(?:\s+(?:ban|bot|ai|tro\s*ly|nhe|nha))*|hello|hi|hey|"
        r"cam\s+on(?:\s+(?:ban|bot|ai|tro\s*ly|rat\s+nhieu|nhieu|nhe|nha))*|thanks|thank\s+you|"
        r"ban\s+la\s+ai|ban\s+(?:co\s+the\s+)?(?:lam\s+duoc\s+gi|biet\s+lam\s+gi|giup\s+duoc\s+gi)|"
        r"giup\s+(?:minh|toi)(?:\s+voi)?|huong\s+dan|ok|oke|okay|tot\s+qua|hay\s+qua|tuyet)$",
        cleaned,
    ):
        return None

    return {
        "status": "ANSWERED",
        "intent": "QUERY_SCHEDULE",
        "reply_vi": (
            "Chào bạn! Nhắn việc cần làm kèm giờ hoặc hạn chót để mình xếp lịch nhé "
            "(VD: *\"Tập gym 1 tiếng tối nay\"*, *\"Hôm nay có lịch gì?\"*)."
        ),
        "pending_draft": None,
        "missing_fields": [],
        "quick_chips": [
            {"label": "📅 Hôm nay có lịch gì?", "prompt": "Hôm nay có lịch gì?"},
            {"label": "🏋️ Tập gym tối nay 19:00–20:00", "prompt": "Tập gym tối nay từ 19:00 đến 20:00"},
            {"label": "📚 Ôn bài 60p trước Thứ 6", "prompt": "Ôn bài 60 phút trước Thứ 6"},
        ],
        "post_actions": build_post_actions(),
        "updated_commitments": profile.model_dump(mode="json"),
        "updated_tasks": tasks_raw,
        "updated_pinned_blocks": pinned_raw,
        "execution_time_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }


_FAST_PATH_PURE_DURATION_RE = re.compile(
    r"^\s*(?:⏱\s*)?"
    r"(?:(?:thoi\s*gian|thoi\s*luong|hoc|lam|dai|keo\s*dai)(?:\s+(?:la|trong|khoang|tam|chung|khoang\s*tam))?\s+|"
    r"(?:khoang|tam|chung|mat|la)\s+)?"
    r"(?:\d+(?:[.,]\d+)?\s*(?:phut|p|mins?|minutes?|m|tieng|gio|hours?|h)(?:\s*ruoi|\s*\d+\s*(?:phut|p)?)?|"
    r"nua\s*(?:tieng|gio))"
    r"(?:\s+(?:nhe|nha|a|di|ban|nhe\s*ban|giup\s*minh|giup|voi))*\s*[.!?]*\s*$",
    re.IGNORECASE,
)
_FAST_PATH_PURE_RANGE_RE = re.compile(
    r"^\s*(?:tu\s*|from\s*)?\d{1,2}\s*(?::\d{2}|h\d{0,2}|g\d{0,2}|\s*gio(?:\s*\d{1,2})?)?"
    r"\s*(?:sang|trua|chieu|toi|dem|am|pm)?\s*(?:-|–|—|\bden\b|\btoi\b|\bto\b)\s*"
    r"\d{1,2}\s*(?::\d{2}|h\d{0,2}|g\d{0,2}|\s*gio(?:\s*\d{1,2})?)"
    r"\s*(?:sang|trua|chieu|toi|dem|am|pm)?"
    r"(?:\s+(?:nhe|nha|a|di|ban|nhe\s*ban|giup\s*minh|giup|voi))*\s*[.!?]*\s*$",
    re.IGNORECASE,
)
_FAST_PATH_END_TIME_RE = re.compile(
    r"^\s*(?:den|toi|ket\s*thuc(?:\s+luc)?|het(?:\s+luc)?)\s*(\d{1,2})\s*(?::|h|g)?\s*(\d{1,2})?"
    r"\s*(sang|trua|chieu|toi|dem|am|pm)?"
    r"(?:\s+(?:nhe|nha|a|di|ban|nhe\s*ban|giup\s*minh|giup|voi))*\s*[.!?]*\s*$",
    re.IGNORECASE,
)


def _extract_fast_path_end_clock(clean_norm: str) -> Optional[str]:
    m = _FAST_PATH_END_TIME_RE.match(clean_norm)
    if not m:
        return None
    hh = int(m.group(1))
    mm = int(m.group(2)) if m.group(2) is not None else 0
    mer = str(m.group(3) or "").lower()
    if mer in ("chieu", "toi", "dem", "pm") and 1 <= hh < 12:
        hh += 12
    elif mer in ("sang", "am") and hh == 12:
        hh = 0
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        return None
    return f"{hh:02d}:{mm:02d}"


def _strip_draft_slot_reply(clean_norm: str, draft_title: str = "") -> str:
    """Strip echoed draft title, recurring boilerplate, and weekday phrases before pure-range check."""
    cand = str(clean_norm or "")
    t_norm = _strip_accents(str(draft_title or "")).lower().strip()
    if t_norm:
        cand = re.sub(re.escape(t_norm), " ", cand, count=1, flags=re.IGNORECASE)
    cand = re.sub(
        r"\b(?:them\s+lich\s+lap|lich\s+lap|hang\s+tuan|moi\s+tuan)\b",
        " ",
        cand,
        flags=re.IGNORECASE,
    )
    cand = re.sub(
        r"\b(?:tuan\s+(?:sau|toi|nay)\s+)?(?:thu\s*(?:[2-7]|hai|ba|tu|bon|nam|sau|bay)|t[2-7]|chu\s*nhat|cn|hom\s*nay|ngay\s*mai|hom\s*kia)\b",
        " ",
        cand,
        flags=re.IGNORECASE,
    )
    return re.sub(r"\s+", " ", cand).strip()


def _resolve_fast_path_window(
    *,
    clean_norm: str,
    norm_prompt: str,
    existing_start: Optional[str],
    draft_title: str = "",
) -> Optional[Tuple[Optional[str], Optional[str], int]]:
    """
    Resolve `(start_time, end_time, duration_min)` for short follow-ups (pure range, end-clock, or duration).
    Returns `None` if input is not a pure follow-up or overflows midnight.
    """
    stripped_cand = _strip_draft_slot_reply(clean_norm, draft_title=draft_title)
    if _FAST_PATH_PURE_RANGE_RE.match(norm_prompt) or _FAST_PATH_PURE_RANGE_RE.match(clean_norm):
        range_src = clean_norm
        is_pure_range = True
    elif stripped_cand and _FAST_PATH_PURE_RANGE_RE.match(stripped_cand):
        range_src = stripped_cand
        is_pure_range = True
    else:
        range_src = clean_norm
        is_pure_range = False
    if is_pure_range:
        s_t, e_t = _extract_time_range(range_src)
        if not (s_t and e_t):
            return None
        sh, sm = map(int, s_t.split(":"))
        eh, em = map(int, e_t.split(":"))
        if (eh * 60 + em) <= (sh * 60 + sm):
            return None
        return s_t, e_t, max(15, round_up_to_15((eh * 60 + em) - (sh * 60 + sm)))

    start_clean = str(existing_start or "").strip()
    has_start = bool(re.match(r"^([01]?\d|2[0-3]):([0-5]\d)$", start_clean))
    end_clock = _extract_fast_path_end_clock(clean_norm) if has_start else None
    if end_clock and has_start:
        sh, sm = map(int, start_clean.split(":"))
        eh, em = map(int, end_clock.split(":"))
        if (eh * 60 + em) <= (sh * 60 + sm):
            return None
        return f"{sh:02d}:{sm:02d}", end_clock, max(15, round_up_to_15((eh * 60 + em) - (sh * 60 + sm)))

    is_pure_dur = bool(_FAST_PATH_PURE_DURATION_RE.match(norm_prompt) or _FAST_PATH_PURE_DURATION_RE.match(clean_norm))
    if not is_pure_dur:
        return None
    if "nua tieng" in clean_norm or "nua gio" in clean_norm:
        dur_min, dur_inf = 30, False
    else:
        dur_min, dur_inf = _extract_flexible_duration_min(clean_norm)
    if dur_inf or not dur_min or dur_min <= 0:
        return None
    rounded_dur = max(15, round_up_to_15(int(dur_min)))
    if has_start:
        sh, sm = map(int, start_clean.split(":"))
        start_min = sh * 60 + sm
        end_min = start_min + rounded_dur
        if end_min >= 1440:
            return None
        end_hhmm = f"{end_min // 60:02d}:{end_min % 60:02d}"
        return f"{sh:02d}:{sm:02d}", end_hhmm, rounded_dur
    return None, None, rounded_dur


def _try_fast_path_draft_completion(
    *,
    prompt: str,
    norm_prompt: str,
    pending_draft: Optional[Dict[str, Any]],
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
    finalize: Callable[..., Dict[str, Any]],
    payload: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    """
    Chốt 7 / Lỗi 5: Complete an `LLM_FOLLOWUP` clarification draft (task OR recurring fixed event)
    with 0 LLM calls when the user replies with a short duration, end clock, or range.
    """
    if not isinstance(pending_draft, dict) or pending_draft.get("intent") != "LLM_FOLLOWUP":
        return None

    clean_norm = re.sub(r"^[^\w\d]+", "", norm_prompt).strip()
    exec_payload = dict(payload)

    partial_fe = pending_draft.get("partial_fixed_event")
    if isinstance(partial_fe, dict) and partial_fe.get("title"):
        resolved_fe = _resolve_fast_path_window(
            clean_norm=clean_norm,
            norm_prompt=norm_prompt,
            existing_start=partial_fe.get("start_time"),
            draft_title=str(partial_fe.get("title") or ""),
        )
        if resolved_fe is None or not resolved_fe[0] or not resolved_fe[1]:
            return None
        s_fe, e_fe, _ = resolved_fe
        fe_days = partial_fe.get("day_of_week") or ["ALL"]
        if isinstance(fe_days, str):
            fe_days = [fe_days]
        resolved_fe_day = _resolve_day_token(prompt, now_day)
        if resolved_fe_day and len(fe_days) == 1 and fe_days[0] != "ALL":
            fe_days = [resolved_fe_day]
        try:
            fe_spec = BrainFixedEventSpec(
                title=str(partial_fe["title"]).strip(),
                day_of_week=list(fe_days),
                start_time=s_fe,
                end_time=e_fe,
                category=str(partial_fe.get("category") or "ACADEMIC_CLASS"),
            )
        except Exception:
            return None
        day_pref_txt = (
            f" {_WEEKDAY_VI_MAP.get(fe_days[0], fe_days[0])}"
            if (len(fe_days) == 1 and fe_days[0] != "ALL")
            else ""
        )
        exec_payload["prompt"] = f"{fe_spec.title}{day_pref_txt} từ {s_fe} đến {e_fe}"
        plan = ChatBrainPlan(
            action="ADD_FIXED_EVENT",
            reply_vi=f"Đã thêm lịch cố định **{fe_spec.title}** ({s_fe}–{e_fe}).",
            fixed_event_to_add=fe_spec,
            thinking_summary_vi="Hoàn tất lịch lặp từ câu trả lời ngắn (0 API call).",
        )
    elif pending_draft.get("action") == "UPDATE_TASK" and isinstance(pending_draft.get("pending_task_update"), dict):
        upd_dict = dict(pending_draft["pending_task_update"])
        u_title_hint = (
            next((t.get("title") for t in tasks_raw if t.get("task_id") == upd_dict.get("target_task_id")), None)
            or upd_dict.get("target_title_hint")
            or ""
        )
        resolved_u = _resolve_fast_path_window(
            clean_norm=clean_norm,
            norm_prompt=norm_prompt,
            existing_start=upd_dict.get("new_start_time") or upd_dict.get("new_start_after_time"),
            draft_title=str(u_title_hint),
        )
        if resolved_u is None:
            return None
        s_u, e_u, dur_u = resolved_u
        resolved_u_day = _resolve_day_token(prompt, now_day)
        if s_u and e_u:
            upd_dict["new_start_time"] = s_u
            upd_dict["new_end_time"] = e_u
            upd_dict["new_deadline_time"] = e_u
            if resolved_u_day:
                upd_dict["new_deadline_day"] = resolved_u_day
                upd_dict["new_start_after_day"] = resolved_u_day
                upd_dict["new_start_after_time"] = s_u
        else:
            upd_dict["new_duration_min"] = dur_u
            if resolved_u_day:
                upd_dict["new_deadline_day"] = resolved_u_day
        try:
            u_spec = BrainTaskUpdateSpec.model_validate(upd_dict)
        except Exception:
            return None
        u_title = (
            next((t.get("title") for t in tasks_raw if t.get("task_id") == upd_dict.get("target_task_id")), None)
            or upd_dict.get("target_title_hint")
            or "công việc"
        )
        day_vi_u = (
            f" {_WEEKDAY_VI_MAP.get(resolved_u_day, resolved_u_day)}"
            if resolved_u_day
            else ""
        )
        exec_payload["prompt"] = (
            f"Chuyển {u_title} sang{day_vi_u} từ {s_u} đến {e_u}"
            if (s_u and e_u)
            else f"Cập nhật {u_title} {dur_u} phút"
        )
        plan = ChatBrainPlan(
            action="UPDATE_TASK",
            reply_vi=f"Đã cập nhật **{u_title}**.",
            task_update=u_spec,
            thinking_summary_vi="Hoàn tất điều chỉnh từ gợi ý xung đột (0 API call).",
        )
    else:
        partial = pending_draft.get("partial_task")
        if not isinstance(partial, dict) or not partial.get("title"):
            return None
        quota_fp = extract_daily_quota_and_sessions(
            prompt,
            span_days=partial.get("max_days_span"),
        )
        task_data = dict(partial)
        if quota_fp.get("total_duration_min") or quota_fp.get("per_day_duration_min"):
            span_mul = max(1, int(partial.get("max_days_span") or 1))
            dur_t = round_up_to_15(
                int(
                    quota_fp.get("total_duration_min")
                    or (int(quota_fp["per_day_duration_min"]) * span_mul)
                )
            )
            task_data["duration_min"] = max(15, dur_t)
            if quota_fp.get("target_chunk_count"):
                task_data["target_chunk_count"] = int(quota_fp["target_chunk_count"])
                if int(quota_fp["target_chunk_count"]) >= 2:
                    task_data["is_splittable"] = True
            elif (partial.get("max_days_span") or 0) >= 2 and dur_t >= 60:
                task_data["is_splittable"] = True
            task_data["start_time"] = None
            task_data["end_time"] = None
            exec_payload["prompt"] = f"{partial['title']} {prompt}".strip()
        else:
            resolved_t = _resolve_fast_path_window(
                clean_norm=clean_norm,
                norm_prompt=norm_prompt,
                existing_start=partial.get("start_time") or partial.get("start_after_time"),
                draft_title=str(partial.get("title") or ""),
            )
            if resolved_t is None:
                return None
            s_t, e_t, dur_t = resolved_t
            resolved_t_day = _resolve_day_token(prompt, now_day)
            if resolved_t_day:
                task_data["deadline_day"] = resolved_t_day
            task_data["duration_min"] = dur_t
            if s_t and e_t:
                task_data["start_time"] = s_t
                task_data["end_time"] = e_t
                task_data["deadline_time"] = e_t
                task_data.pop("start_after_day", None)
                task_data.pop("start_after_time", None)
                eff_day_lbl = str(task_data.get("deadline_day") or now_day)
                day_vi_t = _WEEKDAY_VI_MAP.get(eff_day_lbl, eff_day_lbl)
                exec_payload["prompt"] = f"{partial['title']} {day_vi_t} từ {s_t} đến {e_t}"
            else:
                task_data["start_time"] = None
                task_data["end_time"] = None
                exec_payload["prompt"] = f"{partial['title']} {dur_t} phút"

        try:
            spec = BrainTaskSpec.model_validate(task_data)
        except Exception:
            return None

        plan = ChatBrainPlan(
            action="ADD_TASKS",
            reply_vi=f"Đã lên lịch **{spec.title}** ({spec.duration_min} phút).",
            tasks_to_add=[spec],
            thinking_summary_vi="Hoàn tất bản nháp từ câu trả lời ngắn (0 API call).",
        )

    dis_fn = (
        (lambda d: _normalize_delegated_response(_m5_disruption_turn(d), algorithm))
        if _m5_disruption_turn is not None
        else None
    )
    return execute_brain_plan(
        plan=plan,
        meta={"engine_mode": "fast_path", "model_used": "deterministic_draft", "parse_ms": 0.0},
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
        finalize_fn=finalize,
        past_time_checker=_build_past_time_clarification,
        disruption_handler=dis_fn,
        payload=exec_payload,
        adapt_handler=(lambda prof, tks, logs: _m5_adapt(prof, tks, logs)) if _m5_adapt else None,
    )


_PREFER_LLM_ADVISORY_RE = re.compile(
    r"\b(?:nen\s|tai\s*sao|vi\s*sao|so\s*sanh|khac\s*(?:nhau|gi)|qua\s*tai|tu\s*van|goi\s*y)\b",
    re.IGNORECASE,
)


def _should_prefer_llm_over_regex(
    prompt: str,
    pending_draft: Optional[Dict[str, Any]],
    llm_is_active: bool,
) -> bool:
    """Let the LLM handle complex, multi-intent, or advisory/comparison queries before rigid regex interceptors."""
    if not llm_is_active:
        return False
    raw = str(prompt or "")
    if "?" in raw:
        return True
    if assess_prompt_complexity(raw, pending_draft) == "COMPLEX":
        return True
    return bool(_PREFER_LLM_ADVISORY_RE.search(_strip_accents(raw).lower()))


def _try_deterministic_rearrange_or_edit(
    *,
    prompt: str,
    mode_hint: str,
    pending_draft: Optional[Dict[str, Any]],
    allow_chat_brain: bool,
    payload: Dict[str, Any],
    profile: CommitmentsProfile,
    tasks_raw: List[Dict[str, Any]],
    pinned_raw: List[Dict[str, Any]],
    completed_blocks: Dict[str, Any],
    now_day: str,
    t0: float,
    last_task_id: Optional[str],
    finalize: Any,
) -> Optional[Dict[str, Any]]:
    if not (pending_draft and pending_draft.get("doc_conflict")) and mode_hint in ("", "AUTO", "ADD_TASK", "MODIFY_HIDDEN"):
        rearrange_req = detect_rearrange_request(
            prompt,
            has_tasks=bool(tasks_raw),
            has_new_attachments=bool(payload.get("attachments")),
        )
        if rearrange_req is not None:
            r_mode = rearrange_req["mode"]
            hint_tids = payload.get("target_task_ids_hint") if isinstance(payload.get("target_task_ids_hint"), list) else None
            reordered_tasks, ordered_ids, r_summary_vi = apply_task_ordering_transform(
                tasks_raw,
                mode=r_mode,
                target_ids=hint_tids,
            )
            ordered_set = set(ordered_ids)
            unpinned_raw = [
                p
                for p in (pinned_raw or [])
                if not isinstance(p, dict) or str(p.get("task_id") or "") not in ordered_set
            ]
            has_re_dag = any(bool(t.get("depends_on")) for t in reordered_tasks if str(t.get("task_id") or "") in ordered_set)
            return finalize(
                intent="REARRANGE_TASKS",
                profile=profile,
                tasks_raw=reordered_tasks,
                pinned_raw=unpinned_raw,
                completed_blocks=completed_blocks,
                mutated_task_id=None,
                context_note_vi=f"Sắp xếp lại {len(ordered_ids)} công việc theo chế độ `{r_mode}` mà không tạo task trùng.",
                reply_vi=r_summary_vi,
                pattern_rules=([P10_RULE] if has_re_dag else None),
                has_dag=has_re_dag,
                extra_fields={
                    "rearrange_mode": r_mode,
                    "target_task_ids": ordered_ids,
                    "created_task_ids": ordered_ids,
                },
            )

    if (
        not pending_draft
        and not payload.get("attachments")
        and mode_hint in ("", "AUTO", "ADD_TASK", "MODIFY_HIDDEN", "ADJUST_DEADLINE")
        and (tasks_raw or payload.get("is_pending_proposal_edit"))
        and (
            is_schedule_modification_prompt(
                prompt,
                has_tasks_or_proposal=True,
                tasks_raw=tasks_raw,
                last_task_id=last_task_id,
            )
            or is_existing_task_placement_edit(prompt, tasks_raw, last_task_id=last_task_id)
        )
    ):
        conv_edit = apply_conversational_schedule_edit(
            prompt=prompt,
            profile=profile,
            tasks_raw=tasks_raw,
            pinned_raw=pinned_raw,
            completed_blocks=completed_blocks,
            now_day=now_day,
            t0=t0,
            finalize_fn=finalize,
            current_schedule=payload.get("current_schedule") if isinstance(payload, dict) else None,
            pending_target_ids=(
                payload.get("pending_target_task_ids") or payload.get("target_task_ids_hint")
                if isinstance(payload, dict)
                else None
            ),
            last_task_id=last_task_id,
            is_pending_proposal_edit=bool(payload.get("is_pending_proposal_edit")) if isinstance(payload, dict) else False,
            past_time_checker=_build_past_time_clarification,
            parser_engine_used="deterministic_edit",
            parse_ms=0.0,
        )
        if conv_edit.get("status") != "NEEDS_CLARIFICATION" or not allow_chat_brain or len(tasks_raw) >= 2:
            if conv_edit.get("status") == "NEEDS_CLARIFICATION" and conv_edit.get("new_task_suspected"):
                conv_edit = None
            if conv_edit is not None:
                return conv_edit
    return None


def process_chat_turn(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Execute a single conversational scheduling turn cleanly in < 10s SLA."""
    llm_error: Dict[str, Any] = {}
    resp = _process_chat_turn_impl(payload, llm_error=llm_error)
    resp.setdefault(
        "chat_engine",
        {
            "mode": "offline",
            "model": "regex",
            "error_code": llm_error.get("code"),
            "error_vi": llm_error.get("message_vi"),
            "next_model": llm_error.get("next_model"),
        },
    )
    return resp


def _process_chat_turn_impl(
    payload: Dict[str, Any],
    *,
    llm_error: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Internal implementation of a conversational scheduling turn."""
    t0 = time.perf_counter()
    prompt = str(payload.get("prompt") or "").strip()
    if not prompt:
        raise ValueError("Prompt cannot be empty.")

    workspace_id = str(payload.get("workspace_id") or "default").strip() or "default"
    auto_save = bool(payload.get("auto_save", True))
    mode_hint = str(payload.get("mode_hint") or "AUTO").strip().upper()
    algorithm = str(payload.get("algorithm") or "SCORED_GREEDY").strip().upper()
    last_task_id = payload.get("last_task_id")
    pending_draft = payload.get("pending_draft") if isinstance(payload.get("pending_draft"), dict) else None

    saved_record = load_workspace_state(workspace_id) if (payload.get("commitments") is None or payload.get("tasks") is None) else None
    saved_state = (saved_record or {}).get("state") or {}

    comm_raw = payload.get("commitments") if isinstance(payload.get("commitments"), dict) else saved_state.get("commitments")
    if not isinstance(comm_raw, dict):
        comm_raw = {
            "student_id": "STUDENT_01",
            "planning_week_start": "2026-11-02T00:00:00+07:00",
            "now": "2026-11-02T08:00:00+07:00",
            "sleep_schedule": {"daily_start_time": "23:30", "daily_end_time": "06:30", "is_hard_lock": True},
            "fixed_events": [],
            "buffer_mode": "COGNITIVE_LOAD",
            "focus_preference": "BALANCED",
            "horizon_days": 7,
        }

    tasks_raw: List[Dict[str, Any]] = [
        enrich_task_trace_metadata(t)
        for t in (payload.get("tasks") if isinstance(payload.get("tasks"), list) else (saved_state.get("tasks") or []))
        if isinstance(t, dict)
    ]
    if isinstance(payload.get("pinned_blocks"), list):
        pinned_raw = payload.get("pinned_blocks")
    elif saved_state.get("pinnedBlocks"):
        pinned_raw = saved_state.get("pinnedBlocks") or []
    elif isinstance(payload.get("current_schedule"), dict):
        pinned_raw = [
            b
            for b in (payload["current_schedule"].get("blocks") or [])
            if isinstance(b, dict) and str(b.get("state") or "").upper() == "PINNED"
        ]
    else:
        pinned_raw = []
    completed_blocks = payload.get("completed_blocks") if isinstance(payload.get("completed_blocks"), dict) else (saved_state.get("completedBlocks") or {})

    profile = CommitmentsProfile.model_validate(comm_raw)
    now_day = _resolve_now_weekday(profile)
    norm_prompt = _strip_accents(prompt).lower()

    if pending_draft and re.match(
        r"^\s*(?:huy(?:\s+(?:thao\s+tac|bo|di|nhe|lenh))?|thoi(?:\s+(?:khong\s+lam|di|nhe))?|bo\s*qua|cancel|lam\s*lai)\s*$",
        norm_prompt,
    ):
        return {
            "status": "CANCELLED",
            "intent": "CANCELLED",
            "reply_vi": "Đã hủy.",
            "pending_draft": None,
            "missing_fields": [],
            "quick_chips": [],
            "post_actions": build_post_actions(),
            "updated_commitments": profile.model_dump(mode="json"),
            "updated_tasks": tasks_raw,
            "updated_pinned_blocks": pinned_raw,
            "execution_time_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        }

    finalize = functools.partial(
        _finalize_solve_and_package,
        algorithm=algorithm,
        workspace_id=workspace_id,
        auto_save=auto_save,
        prev_schedule=(payload.get("current_schedule") if isinstance(payload, dict) else None)
        or (saved_state.get("currentSchedule") if isinstance(saved_state, dict) else None),
        t0=t0,
    )

    # Scope guard: scheduling assistant only — off-topic prompts never reach an LLM (0 API calls)
    if is_out_of_scope_request(prompt, mode_hint=mode_hint, has_attachments=bool(payload.get("attachments"))):
        oos = build_out_of_scope_response(
            profile=profile,
            tasks_raw=tasks_raw,
            pinned_raw=pinned_raw,
            t0=t0,
            pending_draft=pending_draft,
            post_actions=build_post_actions(),
        )
        oos["chat_engine"] = {"mode": "offline", "provider": "scope_guard", "model": "scope_guard", "error_code": None, "error_vi": None}
        return oos

    # Scanned PDF & Explicit Attachment Decomposition Card (Task 2 pipeline)
    if payload.get("attachments") and not (pending_draft and (pending_draft.get("doc_checked") or pending_draft.get("doc_conflict"))):
        if _m7_extract_meta is not None:
            for att in payload.get("attachments") or []:
                if not isinstance(att, dict) or att.get("content") is None:
                    continue
                att_name = str(att.get("filename") or att.get("name") or "attachment.txt")
                try:
                    att_meta = _m7_extract_meta(att_name, att.get("content"))
                except Exception:
                    att_meta = {}
                if att_meta.get("is_scanned_pdf"):
                    return {
                        "status": "NEEDS_CLARIFICATION",
                        "intent": "DECOMPOSE_ATTACHMENT",
                        "conflict": "SCANNED_IMAGE_PDF",
                        "reply_vi": att_meta.get("warning_vi")
                        or "File PDF này ở dạng ảnh chụp/scan (không có chữ chọn được). Bạn hãy tải bản PDF có chữ hoặc dán nhanh yêu cầu vào chat nhé!",
                        "pending_draft": None,
                        "missing_fields": ["readable_text"],
                        "quick_chips": [],
                        "post_actions": build_post_actions(),
                        "updated_commitments": profile.model_dump(mode="json"),
                        "updated_tasks": tasks_raw,
                        "updated_pinned_blocks": pinned_raw,
                        "execution_time_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                    }

        explicit_decomp_cue = not norm_prompt.strip() or bool(
            re.search(
                r"\b(?:doc\s*(?:file|tai\s*lieu|de\s*bai)|tach\s*(?:viec|thanh|nho|cac\s*buoc)|"
                r"chia\s*(?:nho|thanh)|phan\s*tich\s*(?:file|tep(?:\s*dinh\s*kem)?|de\s*bai|tai\s*lieu)|"
                r"tao\s*(?:cac\s*)?buoc|len\s*(?:ke\s*hoach|lich)\s*tu\s*file|decompose|subtasks?|checklist)\b",
                norm_prompt,
            )
        )
        if explicit_decomp_cue and (_m7_decompose_batch is not None or _m7_decompose_doc is not None):
            atts_list = [a for a in (payload.get("attachments") or []) if isinstance(a, dict) and a.get("content") is not None]
            if atts_list:
                if _m7_decompose_batch is not None:
                    plan = _m7_decompose_batch(
                        atts_list,
                        prompt_hint=prompt,
                        api_key_override=str(payload.get("gemini_api_key") or "").strip() or None,
                    )
                else:
                    first_att = atts_list[0]
                    plan = _m7_decompose_doc(
                        str(first_att.get("filename") or first_att.get("name") or "attachment.txt"),
                        first_att.get("content"),
                        prompt_hint=prompt,
                        api_key_override=str(payload.get("gemini_api_key") or "").strip() or None,
                    )
                if plan.get("ok") and plan.get("subtasks"):
                    now_dt_att = _resolve_profile_now_dt(profile)
                    dl_d_str = str(plan.get("detected_deadline_date") or "").strip()
                    dl_t_str = str(plan.get("detected_deadline_time") or "23:59").strip() or "23:59"
                    warn_lines: List[str] = []
                    if dl_d_str and now_dt_att is not None:
                        try:
                            dl_dt_att = parse_iso_datetime(f"{dl_d_str}T{dl_t_str}:00+07:00")
                            dl_dmy = dl_dt_att.strftime("%d/%m/%Y")
                            if dl_dt_att <= now_dt_att:
                                msg_past = f"⚠️ Hạn nộp trong tài liệu ({dl_t_str} {dl_dmy}) đã qua thời gian hiện tại — hãy đổi hạn chót sang tương lai trước khi xếp lịch!"
                                plan["deadline_is_past"] = True
                                plan["deadline_warning_vi"] = msg_past
                                warn_lines.append(msg_past)
                            else:
                                rem_min = (dl_dt_att - now_dt_att).total_seconds() / 60.0
                                tot_min = float(plan.get("suggested_total_min") or 0)
                                if tot_min > rem_min:
                                    msg_cap = f"⚠️ Tổng thời lượng (~{int(tot_min)} phút) vượt quá quỹ giờ còn lại trước hạn ({dl_t_str} {dl_dmy}) — hệ thống sẽ chỉ xếp phần đủ chỗ và cảnh báo phần dư."
                                    plan["capacity_warning_vi"] = msg_cap
                                    warn_lines.append(msg_cap)
                        except Exception:
                            pass

                    steps_vi = "\n".join(
                        f"{i + 1}. **{st['title']}** — `{st['estimated_min']}p`"
                        + (" _(làm sau bước trước)_" if st.get("depends_on_prev") else "")
                        for i, st in enumerate(plan["subtasks"])
                    )
                    n_files = len(plan.get("filenames") or [plan.get("filename")])
                    head_desc = f"**{n_files} tệp đính kèm**" if n_files > 1 else f"**{plan['filename']}**"
                    warn_block = ("\n\n" + "\n".join(warn_lines)) if warn_lines else ""
                    return {
                        "status": "INFO_ONLY",
                        "intent": "DECOMPOSE_ATTACHMENT",
                        "finalized": False,
                        "finalized_message_vi": "",
                        "reply_vi": (
                            f"📑 Đã đọc {head_desc} và tách thành **{len(plan['subtasks'])} bước** "
                            f"(tổng ~**{plan['suggested_total_min']} phút**):\n{steps_vi}"
                            f"{warn_block}\n\n"
                            "Bạn có thể bỏ tick các bước đã làm xong hoặc sửa số phút ngay bên dưới trước khi bấm xếp lịch!"
                        ),
                        "attachment_plan": plan,
                        "pending_draft": None,
                        "missing_fields": [],
                        "quick_chips": [],
                        "post_actions": build_post_actions(),
                        "updated_commitments": profile.model_dump(mode="json"),
                        "updated_tasks": tasks_raw,
                        "updated_pinned_blocks": pinned_raw,
                        "execution_time_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                    }

    # (P14a) Attachment check BEFORE ChatBrain (Chốt 5 — preserves USER_VS_DOC_UNDERESTIMATE)
    attachment_digest_for_llm: Optional[Dict[str, Any]] = None
    if payload.get("attachments") and not (pending_draft and (pending_draft.get("doc_checked") or pending_draft.get("doc_conflict"))):
        dg = digest_attachments(payload.get("attachments"), _m7_parse_doc)
        if dg:
            q_dur_pre = extract_quantified_duration_spec(
                prompt,
                attachment_count=len(payload.get("attachments") or []),
            )
            dur_att, dur_att_inf = _extract_flexible_duration_min(norm_prompt)
            compare_user_min = q_dur_pre.get("total_duration_min") or dur_att
            skip_underestimate = bool(q_dur_pre.get("is_per_item") or q_dur_pre.get("is_exact_duration"))
            if not skip_underestimate and not dur_att_inf and compare_user_min and is_doc_underestimate(int(compare_user_min), dg):
                dl_day_att, day_inf_att = _OFFLINE_NL.extract_deadline_day(
                    _strip_accents(re.sub(r"\bmôn\b", "mon_subj", prompt, flags=re.IGNORECASE)).lower(),
                    now_day,
                )
                fallback_doc_title = (
                    dg.get("doc_title") if len(dg.get("filenames") or []) > 1 else dg["filename"]
                )
                title_att = _clean_conversational_title(prompt) or fallback_doc_title
                draft_att: Dict[str, Any] = {
                    "intent": "ADD_TASK",
                    "title": title_att,
                    "duration_min": round_up_to_15(int(compare_user_min)),
                    "deadline_day": dl_day_att if (not day_inf_att and dl_day_att) else now_day,
                    "has_time_bounds": True,
                }
                ctx_att = ChatTurnContext(
                    prompt=prompt,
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
                    saved_state=saved_state,
                )
                return doc_conflict_response(ctx_att, draft_att, dg, int(draft_att["duration_min"]))
            dg_llm = dict(dg)
            if q_dur_pre.get("is_per_item") or q_dur_pre.get("is_exact_duration"):
                dg_llm["user_duration_spec"] = {
                    "is_per_item": bool(q_dur_pre.get("is_per_item")),
                    "per_item_duration_min": q_dur_pre.get("per_item_duration_min"),
                    "effective_item_count": q_dur_pre.get("effective_item_count"),
                    "is_exact_duration": bool(q_dur_pre.get("is_exact_duration")),
                }
            attachment_digest_for_llm = dg_llm

    # Fast-path 0-API completion for pure duration/range clarification answers (Chốt 7)
    fast_res = _try_fast_path_draft_completion(
        prompt=prompt,
        norm_prompt=norm_prompt,
        pending_draft=pending_draft,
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
        finalize=finalize,
        payload=payload,
    )
    if fast_res is not None:
        return fast_res

    # Deterministic fast-paths before LLM:
    #   1) Standalone undo/rollback requests
    #   2) Finished / unfinished user task tracker queries
    if not pending_draft and not payload.get("attachments") and re.match(
        r"^\s*(?:(?:cho\s+)?(?:minh|toi|em)\s+)?(?:muon\s+|hay\s+)?(?:hoan\s*tac|undo|rollback|quay\s*lai(?:\s+lich(?:\s+cu|\s+truoc|\s+vua\s+roi)?)?|khoi\s*phuc(?:\s+lich(?:\s+cu|\s+truoc)?)?)\s*[.!?]*\s*$",
        norm_prompt,
    ):
        return {
            "status": "INFO_ONLY",
            "intent": "UNDO_NOTICE",
            "reply_vi": "↩ Để hoàn tác phương án vừa áp dụng, bạn bấm nút **Hoàn tác** ngay trên thông báo hoặc nhắn trực tiếp *\"hoàn tác\"* trên giao diện nhé.",
            "pending_draft": None,
            "missing_fields": [],
            "quick_chips": [],
            "post_actions": build_post_actions(),
            "updated_commitments": profile.model_dump(mode="json"),
            "updated_tasks": tasks_raw,
            "updated_pinned_blocks": pinned_raw,
            "execution_time_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        }

    pre_llm_ctx = ChatTurnContext(
        prompt=prompt,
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
        saved_state=saved_state,
    )
    progress_fast = try_handle_task_progress_query(pre_llm_ctx)
    if progress_fast is not None:
        return progress_fast

    allow_chat_brain = (
        mode_hint in ("", "AUTO", "ADD_TASK", "ADD_RECURRING", "MODIFY_HIDDEN", "ADJUST_DEADLINE")
        and not (pending_draft and pending_draft.get("doc_conflict"))
        and not (pending_draft and pending_draft.get("intent") not in (None, "LLM_FOLLOWUP"))
    )
    api_key_ov = str(payload.get("gemini_api_key") or "").strip() or None
    deepseek_key_ov = str(payload.get("deepseek_api_key") or "").strip() or None
    provider_ov = str(payload.get("llm_provider") or "").strip() or None
    llm_attempted = False
    if allow_chat_brain and get_chat_brain_status(
        api_key_override=api_key_ov,
        deepseek_api_key_override=deepseek_key_ov,
        provider_override=provider_ov,
    ).get("llm_active"):
        llm_attempted = True

    llm_ready_for_bypass = bool(
        llm_attempted
        and not (os.getenv("PYTEST_CURRENT_TEST") and os.getenv("ENABLE_CHAT_BRAIN_IN_TESTS") != "1")
    )
    prefer_llm_first = _should_prefer_llm_over_regex(prompt, pending_draft, llm_ready_for_bypass)

    if not prefer_llm_first:
        pre_det = _try_deterministic_rearrange_or_edit(
            prompt=prompt,
            mode_hint=mode_hint,
            pending_draft=pending_draft,
            allow_chat_brain=allow_chat_brain,
            payload=payload,
            profile=profile,
            tasks_raw=tasks_raw,
            pinned_raw=pinned_raw,
            completed_blocks=completed_blocks,
            now_day=now_day,
            t0=t0,
            last_task_id=last_task_id,
            finalize=finalize,
        )
        if pre_det is not None:
            return pre_det

    # LLM-First Structured Action Planner (Gemini Flash / DeepSeek Chat + full chat memory & live schedule)
    if allow_chat_brain:
        brain_res = plan_chat_turn_with_llm(
            prompt=prompt,
            profile=profile,
            tasks_raw=tasks_raw,
            current_schedule=payload.get("current_schedule"),
            chat_history=payload.get("chat_history"),
            pending_draft=pending_draft,
            api_key_override=api_key_ov,
            deepseek_api_key_override=deepseek_key_ov,
            provider_override=provider_ov,
            error_out=llm_error,
            mode_hint=mode_hint,
            attachment_digest=attachment_digest_for_llm,
            workspace_id=workspace_id,
            pinned_raw=pinned_raw,
            last_task_id=last_task_id,
            completed_blocks=completed_blocks,
            is_pending_proposal_edit=bool(payload.get("is_pending_proposal_edit")),
            pending_target_task_ids=payload.get("pending_target_task_ids") or payload.get("target_task_ids_hint"),
            completed_history=payload.get("completed_history"),
            pending_proposal_bundle=payload.get("pending_proposal_bundle"),
        )
        if brain_res is not None:
            brain_plan, brain_meta = brain_res
            dis_fn = (
                (lambda d: _normalize_delegated_response(_m5_disruption_turn(d), algorithm))
                if _m5_disruption_turn is not None
                else None
            )
            executed = execute_brain_plan(
                plan=brain_plan,
                meta=brain_meta,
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
                finalize_fn=finalize,
                past_time_checker=_build_past_time_clarification,
                disruption_handler=dis_fn,
                payload=payload,
                adapt_handler=(lambda prof, tks, logs: _m5_adapt(prof, tks, logs)) if _m5_adapt else None,
            )
            if executed is not None:
                return executed

    if prefer_llm_first:
        fallback_det = _try_deterministic_rearrange_or_edit(
            prompt=prompt,
            mode_hint=mode_hint,
            pending_draft=pending_draft,
            allow_chat_brain=allow_chat_brain,
            payload=payload,
            profile=profile,
            tasks_raw=tasks_raw,
            pinned_raw=pinned_raw,
            completed_blocks=completed_blocks,
            now_day=now_day,
            t0=t0,
            last_task_id=last_task_id,
            finalize=finalize,
        )
        if fallback_det is not None:
            return fallback_det

    effective_draft = None if (pending_draft and pending_draft.get("intent") == "LLM_FOLLOWUP") else pending_draft
    if not effective_draft and not payload.get("attachments") and mode_hint in ("", "AUTO"):
        smalltalk = _maybe_offline_smalltalk_reply(
            norm_prompt=norm_prompt,
            profile=profile,
            tasks_raw=tasks_raw,
            pinned_raw=pinned_raw,
            t0=t0,
        )
        if smalltalk is not None:
            return smalltalk

    routing: IntentResult = classify_intent(
        prompt,
        mode_hint=mode_hint,
        pending_draft=effective_draft,
        tasks=tasks_raw,
        last_task_id=last_task_id,
        legacy_detector=lambda: _detect_intent(prompt, "AUTO", None, tasks_raw, last_task_id, profile),
        disruption_detector=(lambda p: bool(_m5_is_disruption(p))) if _m5_is_disruption else None,
        profile_detector=(lambda p: bool(_m3_is_profile(p))) if _m3_is_profile else None,
    )
    intent = routing.intent

    if intent in ("QUERY_SCHEDULE", "ADAPT_NEXT_WEEK") and not saved_state:
        try:
            saved_state = (load_workspace_state(workspace_id) or {}).get("state") or {}
        except Exception:
            saved_state = {}

    ctx = ChatTurnContext(
        prompt=prompt,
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
        pending_draft=effective_draft,
        payload=payload,
        saved_state=saved_state,
    )

    if intent == "DISRUPTION_REPAIR":
        if _m5_disruption_turn is not None:
            delegated = dict(payload)
            delegated["workspace_id"] = workspace_id
            delegated.setdefault("commitments", profile.model_dump(mode="json"))
            delegated.setdefault("tasks", tasks_raw)
            return _normalize_delegated_response(_m5_disruption_turn(delegated), algorithm)
        intent = _detect_intent(prompt, "AUTO", None, tasks_raw, last_task_id, profile)
    if intent == "UPDATE_PROFILE_HABIT":
        if _m3_profile_turn is not None:
            return _normalize_delegated_response(
                _call_with_supported_kwargs(
                    _m3_profile_turn,
                    prompt=prompt,
                    profile=profile,
                    tasks_raw=tasks_raw,
                    pinned_raw=pinned_raw,
                    completed_blocks=completed_blocks,
                    algorithm=algorithm,
                    workspace_id=workspace_id,
                    auto_save=auto_save,
                ),
                algorithm,
            )
        intent = _detect_intent(prompt, "AUTO", None, tasks_raw, last_task_id, profile)
    if intent == "DELETE_ITEM":
        return handle_delete_item(ctx, finalize)
    if intent == "COMPLETE_TASK":
        return handle_complete_task(ctx, finalize)
    if intent == "QUERY_SCHEDULE":
        return handle_query_schedule(ctx)
    if intent == "ADAPT_NEXT_WEEK":
        return handle_adapt_next_week(
            ctx,
            finalize,
            (lambda prof, tks, logs: _m5_adapt(prof, tks, logs)) if _m5_adapt else None,
        )
    if intent == "LINK_DEPENDENCY":
        return handle_link_dependency(ctx, finalize, routing)
    if intent == "BATCH_ADD_TASKS":
        return handle_batch_add_tasks(ctx, finalize, routing)

    if intent == "MODIFY_HIDDEN":
        trace = resolve_target_task_from_prompt(prompt, tasks_raw, last_task_id=last_task_id)
        if not trace["matched"]:
            cands = trace.get("candidates") or []
            chips = [
                {
                    "label": f"📌 {c['title']}",
                    "prompt": f"[trace:{str(c.get('trace_hash') or '')[:8]}] {prompt}",
                }
                for c in cands
                if c.get("title")
            ]
            return {
                "status": "NEEDS_CLARIFICATION",
                "intent": "MODIFY_HIDDEN",
                "reply_vi": (
                    "Mình chưa xác định chắc chắn bạn muốn điều chỉnh công việc nào. "
                    "Bạn bấm chọn đúng công việc bên dưới nhé:"
                ),
                "pending_draft": {"intent": "MODIFY_HIDDEN", "original_prompt": prompt},
                "missing_fields": ["target_task"],
                "quick_chips": chips,
                "post_actions": build_post_actions(),
                "updated_commitments": profile.model_dump(mode="json"),
                "updated_tasks": tasks_raw,
                "updated_pinned_blocks": pinned_raw,
                "execution_time_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            }

        target_id = trace["task_id"]
        hidden_info = extract_hidden_criteria_updates(prompt, focus_preference=profile.focus_preference)
        if not hidden_info["has_hidden_updates"]:
            return {
                "status": "NEEDS_CLARIFICATION",
                "intent": "MODIFY_HIDDEN",
                "reply_vi": (
                    f"Mình đã tìm thấy công việc **{trace['task']['title']}**. "
                    "Bạn muốn điều chỉnh tiêu chí nào cho việc này?"
                ),
                "pending_draft": {
                    "intent": "MODIFY_HIDDEN",
                    "target_task_id": target_id,
                    "trace_hash": trace["trace_hash"],
                },
                "missing_fields": ["hidden_criteria"],
                "quick_chips": [
                    {"label": "🧠 Việc nặng — thêm trừ hao & xếp giờ tỉnh táo", "prompt": f"[trace:{trace['trace_hash'][:8]}] Việc này nặng quá, xếp giờ tỉnh táo nhất và thêm buffer"},
                    {"label": "🧩 Chia nhỏ nhiều buổi ngắn", "prompt": f"[trace:{trace['trace_hash'][:8]}] Chia nhỏ ra nhiều buổi ngắn"},
                    {"label": "🔒 Không chia nhỏ, làm liền 1 mạch", "prompt": f"[trace:{trace['trace_hash'][:8]}] Không chia nhỏ, làm liền 1 mạch"},
                    {"label": "🌅 Chuyển sang buổi sáng", "prompt": f"[trace:{trace['trace_hash'][:8]}] Chuyển sang buổi sáng"},
                ],
                "post_actions": build_post_actions(),
                "traced_task": trace,
                "updated_commitments": profile.model_dump(mode="json"),
                "updated_tasks": tasks_raw,
                "updated_pinned_blocks": pinned_raw,
                "execution_time_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            }

        mutated_task = None
        for idx, t in enumerate(tasks_raw):
            if t.get("task_id") == target_id:
                updated = dict(t)
                for k, v in hidden_info["updates"].items():
                    updated[k] = v
                if hidden_info["updates"].get("is_splittable") is False:
                    updated["min_chunk_min"] = max(15, int(updated.get("duration_min") or 60))
                    updated["max_chunk_min"] = updated["min_chunk_min"]
                updated = enrich_task_trace_metadata(updated)
                tasks_raw[idx] = updated
                mutated_task = updated
                break

        pinned_raw = [p for p in pinned_raw if p.get("task_id") != target_id]
        context_note = (
            f"Truy vết công việc đã lưu **{mutated_task['title']}** (SHA-256 `#{mutated_task['trace_hash'][:8]}`) "
            f"và điều chỉnh tiêu chí ẩn: {'; '.join(hidden_info['summary_vi'])}."
        )
        return _finalize_solve_and_package(
            intent="MODIFY_HIDDEN",
            profile=profile,
            tasks_raw=tasks_raw,
            pinned_raw=pinned_raw,
            completed_blocks=completed_blocks,
            algorithm=algorithm,
            workspace_id=workspace_id,
            auto_save=auto_save,
            mutated_task_id=target_id,
            context_note_vi=context_note,
            reply_vi=(
                f"Đã cập nhật **{mutated_task['title']}** ({'; '.join(hidden_info['summary_vi'])}) "
                "và sắp xếp lại lịch trình cho bạn."
            ),
            traced_task={
                "task_id": target_id,
                "title": mutated_task["title"],
                "trace_hash": mutated_task["trace_hash"],
                "matched_keywords": trace.get("matched_keywords", []),
                "hidden_updates": hidden_info["updates"],
                "summary_vi": hidden_info["summary_vi"],
            },
            t0=t0,
        )

    if intent == "ADJUST_DEADLINE":
        trace = resolve_target_task_from_prompt(prompt, tasks_raw, last_task_id=last_task_id)
        if not trace["matched"]:
            cands = trace.get("candidates") or []
            return {
                "status": "NEEDS_CLARIFICATION",
                "intent": "ADJUST_DEADLINE",
                "reply_vi": "Bạn muốn đổi hạn chót và tính lại thời gian làm tiếp cho công việc nào?",
                "pending_draft": {"intent": "ADJUST_DEADLINE", "original_prompt": prompt},
                "missing_fields": ["target_task"],
                "quick_chips": [
                    {"label": f"📌 {c['title']}", "prompt": f"[trace:{str(c.get('trace_hash') or '')[:8]}] {prompt}"}
                    for c in cands
                    if c.get("title")
                ],
                "post_actions": build_post_actions(),
                "updated_commitments": profile.model_dump(mode="json"),
                "updated_tasks": tasks_raw,
                "updated_pinned_blocks": pinned_raw,
                "execution_time_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            }

        target_id = trace["task_id"]
        new_dl_day, day_inferred = _OFFLINE_NL.extract_deadline_day(norm_prompt, now_day)
        new_dl_time, time_inferred, _, _ = _OFFLINE_NL.extract_clock_time(norm_prompt)

        existing_task = next((t for t in tasks_raw if t.get("task_id") == target_id), {})
        cand_day = new_dl_day if (not day_inferred and new_dl_day) else existing_task.get("deadline_day")
        cand_time = new_dl_time if (not time_inferred and new_dl_time) else (existing_task.get("deadline_time") or "23:59")
        if cand_day:
            past_adj = _build_past_time_clarification(
                intent="ADJUST_DEADLINE",
                title=str(existing_task.get("title") or "công việc"),
                target_day=str(cand_day),
                deadline_time=str(cand_time),
                start_time=None,
                end_time=None,
                has_explicit_window=False,
                profile=profile,
                now_day=now_day,
                draft={
                    "intent": "ADJUST_DEADLINE",
                    "target_task_id": target_id,
                    "trace_hash": trace.get("trace_hash"),
                },
                tasks_raw=tasks_raw,
                pinned_raw=pinned_raw,
                t0=t0,
            )
            if past_adj is not None:
                return past_adj

        mutated_task = None
        rem_info: Optional[Dict[str, Any]] = None
        for idx, t in enumerate(tasks_raw):
            if t.get("task_id") == target_id:
                updated = dict(t)
                rem_info = compute_remaining_and_habit_buffer(
                    prompt=prompt,
                    task_dict=updated,
                    profile=profile,
                    completed_blocks=completed_blocks,
                    workspace_id=workspace_id,
                )
                updated["duration_min"] = rem_info["remaining_raw_min"]
                updated["buffer_mode"] = "COGNITIVE_LOAD"
                updated["buffer_multiplier"] = rem_info["applied_alpha"]
                updated["alpha_light"] = rem_info["applied_alpha"]
                updated["alpha_heavy"] = rem_info["applied_alpha"]
                if not day_inferred and new_dl_day:
                    updated["deadline_day"] = new_dl_day
                    updated["due"] = None
                if not time_inferred and new_dl_time:
                    updated["deadline_time"] = new_dl_time
                    updated["due"] = None
                updated = enrich_task_trace_metadata(updated)
                tasks_raw[idx] = updated
                mutated_task = updated
                break

        pinned_raw = [p for p in pinned_raw if p.get("task_id") != target_id]
        dl_vi = _WEEKDAY_VI_MAP.get(str(mutated_task.get("deadline_day") or ""), str(mutated_task.get("deadline_day") or "linh hoạt"))
        dl_time_str = mutated_task.get("deadline_time") or "23:59"
        context_note = (
            f"Cập nhật hạn chót cho **{mutated_task['title']}** (SHA-256 `#{mutated_task['trace_hash'][:8]}`) "
            f"sang `{dl_time_str} {dl_vi}` · Thời lượng còn lại `{rem_info['remaining_raw_min']}p` -> dự phòng `{rem_info['buffered_duration_min']}p` (×{rem_info['applied_alpha']:.2f})."
        )

        return _finalize_solve_and_package(
            intent="ADJUST_DEADLINE",
            profile=profile,
            tasks_raw=tasks_raw,
            pinned_raw=pinned_raw,
            completed_blocks=completed_blocks,
            algorithm=algorithm,
            workspace_id=workspace_id,
            auto_save=auto_save,
            mutated_task_id=target_id,
            context_note_vi=context_note,
            reply_vi=f"Đã đổi hạn chót **{mutated_task['title']}** sang **{dl_time_str} {dl_vi}**.",
            remaining_estimation=rem_info,
            traced_task={
                "task_id": target_id,
                "title": mutated_task["title"],
                "trace_hash": mutated_task["trace_hash"],
                "matched_keywords": trace.get("matched_keywords", []),
            },
            t0=t0,
        )

    if intent == "ADD_RECURRING":
        draft = dict(pending_draft or {"intent": "ADD_RECURRING"})
        s_time, e_time = _extract_time_range(norm_prompt)
        days_parsed = _extract_recurring_days(norm_prompt)
        is_busy_blockout = bool(
            re.search(
                r"\b(?:ban|khong\s*ranh|chan|giu\s*trong|bo\s*trong|ket\s*(?:lich|gio)|"
                r"dung\s+(?:co\s+)?(?:xep|sap\s*xep|dat|cho))\b",
                norm_prompt,
            )
        )
        if is_busy_blockout:
            from smartschedule.api.chat.disruption_chat import _clean_disruption_title

            title_parsed = _clean_disruption_title(prompt)
            if title_parsed in ("Sự kiện bận đột xuất", "Lịch bận cố định", ""):
                title_parsed = "Lịch bận cố định"
            draft["category"] = "DISRUPTION"
        else:
            title_parsed = _clean_conversational_title(prompt)

        if title_parsed and not draft.get("title"):
            draft["title"] = title_parsed
        if s_time and e_time:
            draft["start_time"] = s_time
            draft["end_time"] = e_time
        if days_parsed is not None:
            draft["day_of_week"] = days_parsed
        if not draft.get("category"):
            draft["category"] = _infer_fixed_category(norm_prompt)

        missing: List[str] = []
        if not draft.get("title"):
            missing.append("title")
        if not draft.get("start_time") or not draft.get("end_time"):
            missing.append("time_range")

        if missing:
            if "title" in missing and "time_range" in missing:
                q_vi = "Bạn muốn thêm lịch lặp lại với **nội dung gì** và trong khung **giờ bắt đầu – giờ kết thúc** nào?"
                chips = [
                    {"label": "🍳 Ăn sáng 07:00 – 07:30 hằng ngày", "prompt": "Ăn sáng từ 07:00 đến 07:30 hằng ngày"},
                    {"label": "🏃 Tập thể dục 17:30 – 18:30 hằng ngày", "prompt": "Tập thể dục từ 17:30 đến 18:30 hằng ngày"},
                    {"label": "🏫 Học trên trường 07:30 – 11:00 Thứ 2, 4", "prompt": "Học trên trường từ 07:30 đến 11:00 thứ 2 và thứ 4"},
                ]
            elif "time_range" in missing:
                q_vi = f"Với lịch lặp **{draft['title']}**, bạn cần **thời gian bắt đầu và kết thúc** từ mấy giờ đến mấy giờ?"
                chips = [
                    {"label": "🌅 07:30 – 09:30", "prompt": "từ 07:30 đến 09:30"},
                    {"label": "☀️ 13:30 – 15:30", "prompt": "từ 13:30 đến 15:30"},
                    {"label": "🌆 18:00 – 19:00", "prompt": "từ 18:00 đến 19:00"},
                    {"label": "🌙 20:00 – 21:30", "prompt": "từ 20:00 đến 21:30"},
                ]
            else:
                q_vi = f"Trong khung giờ **{draft['start_time']} – {draft['end_time']}**, nội dung công việc / lịch lặp là gì?"
                chips = [
                    {"label": "🏫 Lịch học trên lớp", "prompt": "Học trên lớp"},
                    {"label": "💼 Làm thêm", "prompt": "Đi làm thêm"},
                    {"label": "🏃 Tập thể dục", "prompt": "Tập thể dục"},
                ]

            return {
                "status": "NEEDS_CLARIFICATION",
                "intent": "ADD_RECURRING",
                "reply_vi": q_vi,
                "pending_draft": draft,
                "missing_fields": missing,
                "quick_chips": chips,
                "post_actions": build_post_actions(),
                "updated_commitments": profile.model_dump(mode="json"),
                "updated_tasks": tasks_raw,
                "updated_pinned_blocks": pinned_raw,
                "execution_time_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            }

        day_val = draft.get("day_of_week") or "ALL"
        days_to_check = (
            list(WEEKDAYS)
            if day_val == "ALL"
            else (list(day_val) if isinstance(day_val, list) else [str(day_val)])
        )
        sh_r, sm_r = map(int, str(draft["start_time"]).split(":"))
        eh_r, em_r = map(int, str(draft["end_time"]).split(":"))
        dur_r = max(15, round_up_to_15(((eh_r * 60 + em_r) - (sh_r * 60 + sm_r)) % 1440 or 60))
        overlap_rec = validate_fixed_interval_against_definition(
            title=str(draft["title"]),
            days_to_check=days_to_check,
            start_time=str(draft["start_time"]),
            end_time=str(draft["end_time"]),
            duration_min=dur_r,
            profile=profile,
            pinned_raw=pinned_raw,
            now_day=now_day,
            intent="ADD_RECURRING",
            t0=t0,
            meta=None,
            pending_draft={k: v for k, v in draft.items() if k not in ("start_time", "end_time")},
            prompt_prefix=f"Lịch lặp {draft['title']} hằng tuần ",
            blocks_raw=(payload.get("current_schedule") or {}).get("blocks") if isinstance(payload, dict) else None,
            tasks_raw=tasks_raw,
        )
        if overlap_rec is not None:
            overlap_rec["updated_tasks"] = tasks_raw
            return overlap_rec

        new_event = FixedEvent(
            event_id=f"FE_CHAT_{uuid.uuid4().hex[:6].upper()}",
            title=str(draft["title"]),
            day_of_week=day_val,
            start_time=str(draft["start_time"]),
            end_time=str(draft["end_time"]),
            category=str(draft.get("category") or "ACADEMIC_CLASS"),
        )
        comm_updated = profile.model_dump(mode="json")
        comm_updated.setdefault("fixed_events", []).append(new_event.model_dump(mode="json"))
        profile = CommitmentsProfile.model_validate(comm_updated)
        day_desc = "hằng ngày" if day_val == "ALL" else (
            ", ".join(_WEEKDAY_VI_MAP.get(d, d) for d in day_val) if isinstance(day_val, list) else _WEEKDAY_VI_MAP.get(str(day_val), str(day_val))
        )
        context_note = (
            f"Nhận diện 1 lịch cố định lặp lại: **{new_event.title}** · Khung giờ `{new_event.start_time} – {new_event.end_time}` ({day_desc})."
        )
        added_fixed_spans: List[Tuple[int, int]] = []
        try:
            s_off_fe = parse_time_to_slot_offset(new_event.start_time, is_end_or_deadline=False)
            e_off_fe = parse_time_to_slot_offset(new_event.end_time, is_end_or_deadline=True)
            for d_fe in days_to_check:
                d_idx_fe = parse_day_to_index(d_fe)
                if e_off_fe > s_off_fe:
                    added_fixed_spans.append((d_idx_fe * SLOTS_PER_DAY + s_off_fe, d_idx_fe * SLOTS_PER_DAY + e_off_fe))
        except Exception:
            pass
        return _finalize_solve_and_package(
            intent="ADD_RECURRING",
            profile=profile,
            tasks_raw=tasks_raw,
            pinned_raw=pinned_raw,
            completed_blocks=completed_blocks,
            algorithm=algorithm,
            workspace_id=workspace_id,
            auto_save=auto_save,
            mutated_task_id=None,
            context_note_vi=context_note,
            reply_vi=(
                f"Đã thêm lịch lặp **{new_event.title}** ({new_event.start_time} – {new_event.end_time}, {day_desc}) "
                "và cập nhật lại lịch tuần cho bạn."
            ),
            extra_fields={"fixed_event_added": True, "added_fixed_spans": added_fixed_spans} if added_fixed_spans else None,
            t0=t0,
        )

    # ADD_TASK (Merged Online Context Model + Clause-Level Title Condenser)
    draft = dict(pending_draft or {"intent": "ADD_TASK"})
    draft["intent"] = "ADD_TASK"

    # (P14a) Resume a USER_VS_DOC_UNDERESTIMATE clarification
    resume_keep = False
    saved_att_digests: List[Dict[str, Any]] = []
    if draft.get("doc_conflict"):
        choice = detect_doc_choice(norm_prompt)
        digest_saved = draft.get("attachment_digest") or {}
        if choice == "USE_DOC" and digest_saved:
            ms_tasks, created_ids = build_milestone_tasks(tasks_raw, draft, digest_saved, now_day)
            return finalize(
                intent="ADD_TASK",
                profile=profile,
                tasks_raw=ms_tasks,
                pinned_raw=pinned_raw,
                completed_blocks=completed_blocks,
                mutated_task_id=created_ids[-1] if created_ids else None,
                context_note_vi=(
                    f"Biên dịch đề bài `{digest_saved.get('filename')}` thành `{len(created_ids)}` mốc "
                    f"(tổng `{digest_saved.get('suggested_total_min')}p`) và nối `depends_on` theo thứ tự (P14a + P10)."
                ),
                reply_vi=(
                    f"Đã tạo `{len(created_ids)}` phần việc theo đề bài cho **{draft.get('title')}** "
                    f"(tổng khoảng {digest_saved.get('suggested_total_min')} phút)."
                ),
                pattern_rules=[P14A_RULE, P10_RULE],
                has_dag=True,
                extra_fields={"created_task_ids": created_ids},
            )
        if choice == "KEEP_USER":
            resume_keep = True
            saved_att_digests = list(digest_saved.get("per_file_digests") or []) if digest_saved else []
            draft.pop("doc_conflict", None)
            draft.pop("attachment_digest", None)
            draft["doc_checked"] = True
        else:
            return doc_conflict_response(ctx, draft, digest_saved, int(draft.get("duration_min") or 0))

    # (P10) Parse only the dependent clause when the prompt names an existing prerequisite
    parse_prompt = prompt
    if routing.prerequisite is not None and routing.prerequisite_task_id:
        parse_prompt = routing.prerequisite.dependent_text
        deps_now = [str(d) for d in (draft.get("depends_on") or [])]
        if routing.prerequisite_task_id not in deps_now:
            deps_now.append(str(routing.prerequisite_task_id))
        draft["depends_on"] = deps_now
    if resume_keep:
        parse_prompt = ""
    parse_norm = _strip_accents(parse_prompt).lower()

    cross_win = _extract_cross_day_window(parse_norm, now_day)
    s_time, e_time = (None, None) if cross_win else _extract_time_range(parse_norm)
    q_dur = (
        extract_quantified_duration_spec(parse_prompt, attachment_count=len(payload.get("attachments") or []))
        if parse_prompt
        else {"is_per_item": False, "is_exact_duration": False}
    )
    dur_min, dur_inferred = _extract_flexible_duration_min(parse_norm)
    if q_dur.get("is_per_item") and q_dur.get("per_item_duration_min"):
        dur_min = int(q_dur["per_item_duration_min"])
        dur_inferred = False
        draft["per_item_duration_min"] = round_up_to_15(dur_min)
        draft["item_count"] = int(q_dur.get("effective_item_count") or 1)
        draft["is_splittable"] = False
    elif (q_dur.get("explicit_item_count") or 0) >= 2 and not q_dur.get("is_per_item"):
        draft["item_count"] = int(q_dur["explicit_item_count"])
    if q_dur.get("is_exact_duration"):
        draft["exact_duration"] = True
        draft["buffer_mode"] = "NONE"
        draft["buffer_multiplier"] = 1.0
    dl_norm_for_day = _strip_accents(re.sub(r"\bmôn\b", "mon_subj", parse_prompt, flags=re.IGNORECASE)).lower()
    rel_span_off = extract_relative_day_span(parse_prompt, now_day, profile=profile) if parse_prompt else None
    dl_day, day_inferred = _OFFLINE_NL.extract_deadline_day(dl_norm_for_day, now_day)
    if rel_span_off:
        dl_day = str(rel_span_off["deadline_day"])
        day_inferred = False
        draft["deadline_day"] = dl_day
        draft["start_after_day"] = str(rel_span_off["start_after_day"])
        draft["max_days_span"] = int(rel_span_off["max_days_span"])
        if rel_span_off.get("needs_14d") and int(getattr(profile, "horizon_days", 7) or 7) < 14:
            profile = profile.model_copy(update={"horizon_days": 14})
    eff_span_off = (
        int(rel_span_off["span_days"])
        if rel_span_off
        else draft.get("max_days_span")
    )
    quota_off = (
        extract_daily_quota_and_sessions(parse_prompt, span_days=eff_span_off)
        if parse_prompt
        else {}
    )
    if quota_off.get("total_duration_min") or quota_off.get("per_day_duration_min"):
        span_mul_off = max(1, int(eff_span_off or 1))
        dur_min = round_up_to_15(
            int(quota_off.get("total_duration_min") or (int(quota_off["per_day_duration_min"]) * span_mul_off))
        )
        dur_inferred = False
        if quota_off.get("target_chunk_count"):
            draft["target_chunk_count"] = int(quota_off["target_chunk_count"])
        if (draft.get("target_chunk_count") or 0) >= 2 or (eff_span_off or 0) >= 2:
            draft["is_splittable"] = True
    dl_time, time_inferred, dl_is_explicit_dl, clk_is_anchor = _OFFLINE_NL.extract_clock_time(parse_norm)
    has_deadline_cue_before_clk = bool(
        re.search(r"\b(?:han|deadline|truoc|before|by|nop)\b[^,;\n]{0,40}\b(?:luc|vao|at)\b", parse_norm)
    )
    if (
        not cross_win
        and not (s_time and e_time)
        and not time_inferred
        and dl_time
        and clk_is_anchor
        and not dl_is_explicit_dl
        and not has_deadline_cue_before_clk
        and not dur_inferred
        and dur_min is not None
        and int(dur_min) >= 15
    ):
        try:
            sh_a, sm_a = map(int, str(dl_time).split(":"))
            anchor_s_min = sh_a * 60 + sm_a
            anchor_e_min = anchor_s_min + round_up_to_15(int(dur_min))
            if anchor_e_min <= 23 * 60 + 59 and anchor_e_min > anchor_s_min:
                s_time = f"{sh_a:02d}:{sm_a:02d}"
                e_time = f"{anchor_e_min // 60:02d}:{anchor_e_min % 60:02d}"
                dl_time = e_time
        except Exception:
            pass
    title_parsed = _clean_conversational_title(parse_prompt) if parse_prompt else ""
    if title_parsed:
        title_parsed = strip_temporal_span_and_quota_clauses(title_parsed) or title_parsed
    cat, prio, cog_load = _OFFLINE_NL.extract_category_priority_load(parse_prompt.lower(), parse_norm)
    hidden = (
        extract_hidden_criteria_updates(parse_prompt, focus_preference=profile.focus_preference)
        if parse_prompt
        else {"has_hidden_updates": False, "updates": {}, "summary_vi": []}
    )
    if parse_prompt:
        det_avoid_off = extract_avoid_windows(parse_prompt)
        if det_avoid_off:
            merged_aw = list(draft.get("avoid_windows") or [])
            for w in det_avoid_off:
                if w not in merged_aw:
                    merged_aw.append(w)
            draft["avoid_windows"] = merged_aw

    online_ctx = (
        parse_context_with_online_model(
            parse_prompt,
            now_day,
            api_key_override=str(payload.get("gemini_api_key") or "").strip() or None,
            allow_online_llm=not llm_attempted,
        )
        if not pending_draft and parse_prompt
        else None
    )
    if online_ctx and online_ctx.get("prerequisite_hint") and not draft.get("depends_on"):
        hint_trace = resolve_target_task_from_prompt(str(online_ctx["prerequisite_hint"]), tasks_raw)
        if hint_trace.get("matched") and float(hint_trace.get("confidence") or 0.0) >= 0.60:
            draft["depends_on"] = [str(hint_trace["task_id"])]

    if online_ctx:
        if online_ctx.get("concise_title"):
            title_parsed = str(online_ctx["concise_title"]).strip()
        if dur_inferred and online_ctx.get("duration_min"):
            dur_min = int(online_ctx["duration_min"])
            dur_inferred = False
        if day_inferred and online_ctx.get("deadline_day") in WEEKDAYS:
            dl_day = str(online_ctx["deadline_day"])
            day_inferred = False
        if time_inferred and online_ctx.get("deadline_time"):
            dl_time = str(online_ctx["deadline_time"])
            time_inferred = False
        if not cross_win and online_ctx.get("start_after_day") in WEEKDAYS:
            draft["start_after_day"] = str(online_ctx["start_after_day"])
            if online_ctx.get("start_after_time"):
                draft["start_after_time"] = str(online_ctx["start_after_time"])
        if "is_splittable" not in hidden["updates"] and online_ctx.get("is_splittable") is not None:
            draft["is_splittable"] = bool(online_ctx["is_splittable"])
            if not draft["is_splittable"]:
                draft["work_rhythm"] = "FLOW"
        if "cognitive_load" not in hidden["updates"] and online_ctx.get("cognitive_load"):
            cog_load = int(online_ctx["cognitive_load"])
        if online_ctx.get("avoid_windows"):
            avoid_wins = [str(w).upper() for w in online_ctx["avoid_windows"] if w]
            draft["avoid_windows"] = avoid_wins
            if draft.get("preferred_window") in avoid_wins:
                draft["preferred_window"] = "ANYTIME"
        if online_ctx.get("week_offset_hint") == 1:
            if dl_day in WEEKDAYS:
                dl_day = f"Next {dl_day}"
            if draft.get("start_after_day") in WEEKDAYS:
                draft["start_after_day"] = f"Next {draft['start_after_day']}"
            if draft.get("deadline_day") in WEEKDAYS:
                draft["deadline_day"] = f"Next {draft['deadline_day']}"
        if "preferred_window" not in hidden["updates"] and online_ctx.get("preferred_window"):
            pw = str(online_ctx["preferred_window"]).upper()
            if pw not in (draft.get("avoid_windows") or []):
                draft["preferred_window"] = pw

    if title_parsed and ((online_ctx and online_ctx.get("concise_title")) or not draft.get("title")):
        draft["title"] = title_parsed

    if cross_win:
        draft["start_after_day"] = cross_win["start_day"]
        draft["start_after_time"] = cross_win["start_time"]
        draft["deadline_day"] = cross_win["end_day"]
        draft["deadline_time"] = cross_win["end_time"]
        if not dur_inferred and dur_min is not None:
            draft["duration_min"] = round_up_to_15(dur_min)
            draft["has_time_bounds"] = True
        elif cross_win["start_day"] == cross_win["end_day"]:
            sh, sm = map(int, cross_win["start_time"].split(":"))
            eh, em = map(int, cross_win["end_time"].split(":"))
            if (eh * 60 + em) > (sh * 60 + sm):
                draft["start_time"] = cross_win["start_time"]
                draft["end_time"] = cross_win["end_time"]
                draft["duration_min"] = max(15, round_up_to_15((eh * 60 + em) - (sh * 60 + sm)))
                draft["has_time_bounds"] = True
    elif s_time and e_time:
        draft["start_time"] = s_time
        draft["end_time"] = e_time
        sh, sm = map(int, s_time.split(":"))
        eh, em = map(int, e_time.split(":"))
        draft["duration_min"] = max(15, round_up_to_15((eh * 60 + em) - (sh * 60 + sm)))
        draft["deadline_time"] = e_time
        draft["has_time_bounds"] = True
    elif not dur_inferred and dur_min is not None:
        draft["duration_min"] = round_up_to_15(dur_min)
        draft["has_time_bounds"] = True

    if not cross_win:
        if not day_inferred and dl_day:
            draft["deadline_day"] = dl_day
        if not time_inferred and dl_time and not (s_time and e_time):
            draft["deadline_time"] = dl_time
        if parse_prompt and parse_prompt != prompt and not draft.get("deadline_day"):
            # "Làm B sau khi xong A trước thứ 6": the deadline sits inside the prerequisite clause
            full_day, full_day_inf = _OFFLINE_NL.extract_deadline_day(norm_prompt, now_day)
            if not full_day_inf and full_day:
                draft["deadline_day"] = full_day

    draft.setdefault("category", cat)
    draft.setdefault("priority", prio)
    draft.setdefault("cognitive_load", cog_load)
    for k, v in hidden["updates"].items():
        draft[k] = v
    if draft.get("avoid_windows"):
        if draft.get("preferred_window") in draft["avoid_windows"]:
            draft["preferred_window"] = "ANYTIME"
        if draft.get("title"):
            draft["title"] = re.sub(
                r"[\s,;:-]*(?:không(?:\s+làm|\s+xếp)?|đừng|tránh|né|trừ)\s*(?:vào\s*)?(?:buổi\s*)?(?:sáng|chiều|tối|đêm)?\s*$",
                "",
                str(draft["title"]),
                flags=re.IGNORECASE,
            ).strip(" ,.;:-") or str(draft["title"])

    # (P14a) Cross-check the typed duration against attached spec(s) (M7 digest)
    all_att_digests: List[Dict[str, Any]] = []
    if payload.get("attachments") and _m7_parse_doc is not None:
        all_att_digests = digest_all_attachments(payload.get("attachments"), _m7_parse_doc)
    elif saved_att_digests:
        all_att_digests = saved_att_digests
    if not draft.get("doc_checked") and payload.get("attachments"):
        digest = digest_attachments(payload.get("attachments"), _m7_parse_doc)
        if digest:
            draft["doc_checked"] = True
            user_min = int(draft["duration_min"]) if draft.get("has_time_bounds") and draft.get("duration_min") else None
            if user_min is None:
                draft["duration_min"] = int(digest["suggested_total_min"])
                draft["priority"] = max(int(draft.get("priority") or 3), int(digest["suggested_priority"]))
                draft["cognitive_load"] = max(int(draft.get("cognitive_load") or 2), int(digest["suggested_load"]))
                draft["doc_autofilled_from"] = digest["filename"]
                if not draft.get("deadline_day") and len(all_att_digests) >= 2:
                    draft["deadline_day"] = "Sunday"
                    draft["deadline_time"] = draft.get("deadline_time") or "23:59"
            elif (
                not draft.get("per_item_duration_min")
                and not draft.get("exact_duration")
                and is_doc_underestimate(user_min, digest)
            ):
                fallback_doc_t = (
                    digest.get("doc_title") if len(digest.get("filenames") or []) > 1 else digest["filename"]
                )
                draft.setdefault("title", title_parsed or fallback_doc_t)
                return doc_conflict_response(ctx, draft, digest, user_min)

    missing = []
    if not draft.get("title"):
        missing.append("title")
    has_explicit_window = bool(draft.get("start_time") and draft.get("end_time"))
    has_duration_and_deadline = bool(draft.get("duration_min") and draft.get("deadline_day"))
    if not has_explicit_window and not has_duration_and_deadline:
        if not draft.get("duration_min"):
            missing.append("time_range")
        if not draft.get("deadline_day") and not has_explicit_window:
            missing.append("deadline_day")

    if missing:
        if "title" in missing and ("time_range" in missing or "deadline_day" in missing):
            q_vi = "Bạn muốn thêm **công việc gì**, và cần làm **từ mấy giờ đến mấy giờ** (hoặc mất khoảng bao lâu, hạn ngày nào)?"
            chips = [
                {"label": "📝 Làm bài tập Giải tích 90p trước Thứ 6", "prompt": "Làm bài tập Giải tích 90 phút trước Thứ 6"},
                {"label": "📊 Chuẩn bị slide từ 14:00 – 16:00 Thứ 5", "prompt": "Chuẩn bị slide từ 14:00 đến 16:00 Thứ 5"},
            ]
        elif "title" in missing:
            time_desc = (
                f"{draft['start_time']} – {draft['end_time']}"
                if has_explicit_window
                else f"{draft.get('duration_min', 60)} phút"
            )
            q_vi = f"Bạn muốn làm **nội dung công việc gì** cho khung thời gian {time_desc} này?"
            chips = [
                {"label": "📚 Ôn tập bài giảng", "prompt": "Ôn tập bài giảng"},
                {"label": "💻 Code bài thực hành", "prompt": "Code bài thực hành"},
                {"label": "📝 Viết báo cáo", "prompt": "Viết báo cáo"},
            ]
        elif "time_range" in missing and "deadline_day" in missing:
            q_vi = (
                f"Với công việc **{draft['title']}**, bạn dự định làm **từ mấy giờ đến mấy giờ** "
                "(hoặc trong **bao lâu** và **hạn chót ngày nào**)?"
            )
            chips = [
                {"label": "🕗 Sáng mai 08:00 – 09:30", "prompt": "ngày mai từ 08:00 đến 09:30"},
                {"label": "⏱ 60 phút · Hạn Thứ 6", "prompt": "khoảng 60 phút trước Thứ 6"},
                {"label": "⏱ 90 phút · Hạn Chủ nhật", "prompt": "khoảng 90 phút trước Chủ nhật"},
            ]
        elif "time_range" in missing:
            span_off = draft.get("max_days_span")
            if span_off and int(span_off) >= 2:
                dl_vi_off = _WEEKDAY_VI_MAP.get(str(draft.get("deadline_day") or now_day), str(draft.get("deadline_day") or now_day))
                q_vi = f"Bạn ước lượng **{draft['title']}** cần làm trong **bao lâu** (đã giữ khung **{span_off} ngày** tới **{dl_vi_off}**)?"
                chips = [
                    {"label": "⏱ Mỗi ngày 45 phút", "prompt": "mỗi ngày 45 phút"},
                    {"label": "⏱ Mỗi ngày 1 tiếng", "prompt": "mỗi ngày 1 tiếng"},
                    {"label": "⏱ Tổng cộng 2 tiếng", "prompt": "tổng cộng 2 tiếng"},
                    {"label": "⏱ Tổng cộng 3 tiếng", "prompt": "tổng cộng 3 tiếng"},
                ]
            else:
                q_vi = f"Bạn ước lượng **{draft['title']}** cần làm trong **bao lâu** (hoặc từ mấy giờ đến mấy giờ)?"
                chips = [
                    {"label": "⏱ 45 phút", "prompt": "khoảng 45 phút"},
                    {"label": "⏱ 60 phút", "prompt": "khoảng 60 phút"},
                    {"label": "⏱ 90 phút", "prompt": "khoảng 90 phút"},
                    {"label": "⏱ 2 tiếng", "prompt": "khoảng 2 tiếng"},
                ]
        else:
            q_vi = f"Công việc **{draft['title']}** ({draft['duration_min']} phút) cần hoàn thành trước **ngày nào**?"
            chips = [
                {"label": "📅 Hôm nay", "prompt": "trước 23:59 hôm nay"},
                {"label": "📅 Ngày mai", "prompt": "trước 23:59 ngày mai"},
                {"label": "📅 Thứ Sáu", "prompt": "trước 23:59 Thứ Sáu"},
                {"label": "📅 Chủ Nhật", "prompt": "trước 23:59 Chủ Nhật"},
            ]

        return {
            "status": "NEEDS_CLARIFICATION",
            "intent": "ADD_TASK",
            "reply_vi": q_vi,
            "pending_draft": draft,
            "missing_fields": missing,
            "quick_chips": chips,
            "post_actions": build_post_actions(),
            "updated_commitments": profile.model_dump(mode="json"),
            "updated_tasks": tasks_raw,
            "updated_pinned_blocks": pinned_raw,
            "execution_time_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        }

    new_tid = f"T_CHAT_{int(time.time() * 1000) % 100000}_{len(tasks_raw) + 1}"
    now_idx = WEEKDAYS.index(now_day) if now_day in WEEKDAYS else 0
    target_day = str(draft.get("deadline_day") or now_day)
    if target_day in WEEKDAYS and WEEKDAYS.index(target_day) < now_idx:
        target_day = f"Next {target_day}"
    sa_day_val = draft.get("start_after_day")
    if sa_day_val in WEEKDAYS and WEEKDAYS.index(sa_day_val) < now_idx:
        draft["start_after_day"] = f"Next {sa_day_val}"
    if (target_day.startswith("Next ") or str(draft.get("start_after_day") or "").startswith("Next ")) and int(
        getattr(profile, "horizon_days", 7) or 7
    ) < 14:
        profile = profile.model_copy(update={"horizon_days": 14})

    final_dur = int(draft.get("duration_min") or 60)
    start_after_iso = None
    buf_mode = str(draft.get("buffer_mode") or "COGNITIVE_LOAD")

    if has_explicit_window:
        day_iso = _date_iso_for_weekday(profile, str(target_day))
        start_after_iso = f"{day_iso}T{draft['start_time']}:00+07:00"
        buf_mode = "NONE"
    else:
        if draft.get("avoid_windows"):
            pw_av, sa_d_av, dl_av, sa_t_av = apply_avoid_windows_safely(
                avoid_wins=list(draft.get("avoid_windows") or []),
                pref_win=draft.get("preferred_window"),
                target_day=str(target_day),
                sa_day_norm=draft.get("start_after_day"),
                sa_time=draft.get("start_after_time"),
                dl_time=str(draft.get("deadline_time") or "23:59"),
                duration_min=final_dur,
                cognitive_load=int(draft.get("cognitive_load") or 2),
                profile=profile,
                pinned_raw=pinned_raw,
                now_day=now_day,
            )
            draft["preferred_window"] = pw_av
            draft["deadline_time"] = dl_av
            if sa_d_av:
                draft["start_after_day"] = sa_d_av
            if sa_t_av:
                draft["start_after_time"] = sa_t_av
        if draft.get("start_after_day"):
            sa_iso = _date_iso_for_weekday(profile, str(draft["start_after_day"]))
            sa_time = str(draft.get("start_after_time") or ("00:00" if draft.get("max_days_span") else "08:00"))
            start_after_iso = f"{sa_iso}T{sa_time}:00+07:00"

    past_add = _build_past_time_clarification(
        intent="ADD_TASK",
        title=str(draft["title"]),
        target_day=str(target_day),
        deadline_time=str(draft.get("deadline_time") or "23:59"),
        start_time=draft.get("start_time"),
        end_time=draft.get("end_time"),
        has_explicit_window=has_explicit_window,
        profile=profile,
        now_day=now_day,
        draft=draft,
        tasks_raw=tasks_raw,
        pinned_raw=pinned_raw,
        t0=t0,
    )
    if past_add is not None:
        return past_add

    if has_explicit_window and draft.get("start_time") and draft.get("end_time"):
        overlap_add = validate_fixed_interval_against_definition(
            title=str(draft["title"]),
            days_to_check=[str(target_day)],
            start_time=str(draft["start_time"]),
            end_time=str(draft["end_time"]),
            duration_min=final_dur,
            profile=profile,
            pinned_raw=pinned_raw,
            now_day=now_day,
            intent="ADD_TASK",
            t0=t0,
            meta=None,
            pending_draft={
                "intent": "ADD_TASK",
                "title": str(draft["title"]),
                "duration_min": final_dur,
                "category": str(draft.get("category") or "ASSIGNMENT"),
            },
            prompt_prefix=f"{draft['title']} ",
            blocks_raw=(payload.get("current_schedule") or {}).get("blocks") if isinstance(payload, dict) else None,
            tasks_raw=tasks_raw,
        )
        if overlap_add is not None:
            overlap_add["updated_tasks"] = tasks_raw
            return overlap_add

    explicit_atomic_lock = bool(
        has_explicit_window
        or (q_dur.get("is_per_item") and final_dur <= 180)
        or hidden["updates"].get("is_splittable") is False
        or hidden["updates"].get("work_rhythm") == "FLOW"
        or (online_ctx and online_ctx.get("is_splittable") is False)
        or (draft.get("is_splittable") is False and draft.get("work_rhythm") == "FLOW")
    )
    explicit_split_req = "is_splittable" in hidden["updates"] or "is_splittable" in draft
    tc_off = draft.get("target_chunk_count")
    span_off_final = draft.get("max_days_span")
    if explicit_split_req:
        is_split = bool(draft["is_splittable"])
    elif online_ctx and online_ctx.get("is_splittable") is not None:
        is_split = bool(online_ctx["is_splittable"])
    elif tc_off and int(tc_off) >= 2:
        is_split = True
    elif span_off_final and int(span_off_final) >= 2 and final_dur >= 60:
        is_split = True
    else:
        is_split = final_dur > 180

    off_kwargs: Dict[str, Any] = {}
    if not is_split:
        if explicit_atomic_lock:
            off_kwargs["work_rhythm"] = "FLOW"
            off_kwargs["min_chunk_min"] = int(draft.get("min_chunk_min") or final_dur)
            off_kwargs["max_chunk_min"] = int(draft.get("max_chunk_min") or max(180, final_dur))
    elif tc_off and int(tc_off) >= 2:
        per_c_off = max(15, round_up_to_15(final_dur // int(tc_off)))
        min_c_off = int(draft.get("min_chunk_min") or max(15, min(per_c_off, 45)))
        max_c_off = int(draft.get("max_chunk_min") or max(min_c_off, per_c_off))
        off_kwargs["min_chunk_min"] = min_c_off
        off_kwargs["max_chunk_min"] = max_c_off
        off_kwargs["target_chunk_count"] = int(tc_off)
        if draft.get("work_rhythm"):
            off_kwargs["work_rhythm"] = draft["work_rhythm"]
    else:
        if draft.get("work_rhythm"):
            off_kwargs["work_rhythm"] = draft["work_rhythm"]
        if draft.get("min_chunk_min"):
            off_kwargs["min_chunk_min"] = int(draft["min_chunk_min"])
        if draft.get("max_chunk_min"):
            off_kwargs["max_chunk_min"] = int(draft["max_chunk_min"])
    if span_off_final is not None:
        off_kwargs["max_days_span"] = int(span_off_final)
    if tc_off is not None and "target_chunk_count" not in off_kwargs:
        off_kwargs["target_chunk_count"] = int(tc_off)

    task_obj = Task(
        task_id=new_tid,
        title=str(draft["title"]),
        duration_min=final_dur,
        deadline_day=str(target_day),
        deadline_time=str(draft.get("deadline_time") or "23:59"),
        priority=int(draft.get("priority") or 3),
        category=str(draft.get("category") or "ASSIGNMENT"),
        cognitive_load=int(draft.get("cognitive_load") or 2),
        is_splittable=is_split,
        preferred_window=draft.get("preferred_window"),
        avoid_windows=list(draft.get("avoid_windows") or []),
        avoid_days=list(draft.get("avoid_days") or []),
        start_after=start_after_iso,
        buffer_mode=buf_mode,
        buffer_multiplier=float(draft.get("buffer_multiplier") or 1.0),
        depends_on=[str(d) for d in (draft.get("depends_on") or [])],
        **off_kwargs,
    )
    enriched_new = enrich_task_trace_metadata(task_obj.model_dump(mode="json"))
    if draft.get("avoid_windows"):
        enriched_new["avoid_windows"] = list(draft["avoid_windows"])
    for prereq_id in list(task_obj.depends_on):
        cycle = find_dependency_cycle(tasks_raw + [enriched_new], new_tid, prereq_id)
        if cycle is not None:
            return cycle_clarification(ctx, "ADD_TASK", cycle, tasks_raw + [enriched_new])

    expanded_tasks, expanded_from_multi = expand_or_attach_tasks_from_digests(
        [enriched_new],
        all_att_digests,
        umbrella_title=str(draft["title"]),
        per_item_duration_min=draft.get("per_item_duration_min"),
        exact_duration=bool(draft.get("exact_duration") or buf_mode == "NONE"),
    )
    if not all_att_digests and int(draft.get("item_count") or 1) >= 2 and draft.get("per_item_duration_min"):
        expanded_tasks = expand_quantified_tasks_without_attachments(
            enriched_new,
            int(draft["item_count"]),
            int(draft["per_item_duration_min"]),
            exact_duration=bool(draft.get("exact_duration") or buf_mode == "NONE"),
            is_english=bool(re.search(r"\b(?:tests?|exams?|quizzes|minutes?|each)\b", norm_prompt)),
        )
        expanded_from_multi = True
    tasks_raw.extend(expanded_tasks)
    final_mutated_id = expanded_tasks[-1]["task_id"] if expanded_tasks else new_tid
    created_ids_att = [str(t.get("task_id") or "") for t in expanded_tasks] if expanded_from_multi else None

    rules_used: List[Dict[str, str]] = []
    extra_notes: List[str] = []
    if task_obj.depends_on:
        rules_used.append(P10_RULE)
        prereq_titles = [str(t.get("title")) for t in tasks_raw if t.get("task_id") in task_obj.depends_on]
        extra_notes.append(f"Việc này chỉ bắt đầu sau khi xong {', '.join(f'**{p}**' for p in prereq_titles)}.")
    if all_att_digests:
        rules_used.append(P14A_RULE)
        if expanded_from_multi:
            extra_notes.append(f"Đã phân tích {len(all_att_digests)} tài liệu đính kèm thành {len(expanded_tasks)} phần ôn tập có gắn tệp nguồn.")
        elif draft.get("doc_autofilled_from"):
            extra_notes.append(f"Thời lượng lấy theo đề bài đính kèm `{draft['doc_autofilled_from']}`.")

    day_vi = _WEEKDAY_VI_MAP.get(str(target_day), str(target_day))
    if has_explicit_window:
        time_desc = f"{draft['start_time']} – {draft['end_time']} {day_vi}"
    elif draft.get("start_after_day"):
        sa_day_vi = _WEEKDAY_VI_MAP.get(str(draft["start_after_day"]), str(draft["start_after_day"]))
        time_desc = (
            f"{task_obj.duration_min} phút, trong khung từ {draft.get('start_after_time', '08:00')} {sa_day_vi} "
            f"đến {task_obj.deadline_time} {day_vi}"
        )
    elif expanded_from_multi and len(expanded_tasks) > 1:
        total_multi_min = sum(int(t.get("duration_min") or 0) for t in expanded_tasks)
        first_m = int(expanded_tasks[0].get("duration_min") or task_obj.duration_min)
        if all(int(t.get("duration_min") or 0) == first_m for t in expanded_tasks):
            time_desc = f"{len(expanded_tasks)} phần × {first_m} phút (tổng {total_multi_min} phút), hạn {task_obj.deadline_time} {day_vi}"
        else:
            time_desc = f"{len(expanded_tasks)} phần (tổng {total_multi_min} phút), hạn {task_obj.deadline_time} {day_vi}"
    else:
        time_desc = f"{task_obj.duration_min} phút, hạn {task_obj.deadline_time} {day_vi}"

    parser_tag = (
        f"Online AI ({online_ctx.get('model_used')})"
        if online_ctx and online_ctx.get("model_used")
        else f"Free NLP ({online_ctx.get('parser_engine_used')})"
        if online_ctx and online_ctx.get("parser_engine_used")
        else "Hybrid Clause Condenser"
    )
    ai_note = (
        f" · {online_ctx['human_thinking_summary_vi']}"
        if online_ctx and online_ctx.get("human_thinking_summary_vi")
        else ""
    )
    if expanded_from_multi and len(expanded_tasks) > 1:
        context_note = (
            f"[{parser_tag}] Tách thành **{len(expanded_tasks)} công việc** cho **{task_obj.title}** · "
            f"Thời gian: `{time_desc}`{ai_note}."
        )
    else:
        context_note = (
            f"[{parser_tag}] Tóm tắt thành 1 công việc duy nhất: **{task_obj.title}** (SHA-256 `#{enriched_new['trace_hash'][:8]}`) · "
            f"Thời gian: `{time_desc}` · Giữ liền 1 khối liên tục (không chia nhỏ){ai_note}."
            if not is_split
            else f"[{parser_tag}] Tóm tắt thành 1 công việc: **{task_obj.title}** (SHA-256 `#{enriched_new['trace_hash'][:8]}`) · "
            f"Thời gian: `{time_desc}` · Cho phép chia thành các phiên `{task_obj.min_chunk_min or 45}–{task_obj.max_chunk_min or 90}p`{ai_note}."
        )

    reply_main = (
        f"Đã tách {len(all_att_digests)} tài liệu đính kèm thành **{len(expanded_tasks)} phần** cho **{task_obj.title}** ({time_desc})."
        if expanded_from_multi and all_att_digests
        else (
            f"Đã tách thành **{len(expanded_tasks)} phần** cho **{task_obj.title}** ({time_desc})."
            if expanded_from_multi
            else " ".join([f"Đã lên lịch cho **{task_obj.title}** ({time_desc})."] + extra_notes)
        )
    )
    return _finalize_solve_and_package(
        intent="ADD_TASK",
        profile=profile,
        tasks_raw=tasks_raw,
        pinned_raw=pinned_raw,
        completed_blocks=completed_blocks,
        algorithm=algorithm,
        workspace_id=workspace_id,
        auto_save=auto_save,
        mutated_task_id=final_mutated_id,
        context_note_vi=context_note,
        reply_vi=reply_main,
        traced_task={
            "task_id": final_mutated_id,
            "title": (expanded_tasks[-1]["title"] if expanded_tasks else task_obj.title),
            "trace_hash": (expanded_tasks[-1].get("trace_hash") if expanded_tasks else enriched_new["trace_hash"]),
            "keyword_hashes": (expanded_tasks[-1].get("keyword_hashes") if expanded_tasks else enriched_new["keyword_hashes"]),
        },
        t0=t0,
        pattern_rules=rules_used or None,
        has_dag=bool(task_obj.depends_on),
        avoided_windows=list(draft.get("avoid_windows") or []) or None,
        extra_fields=(
            {
                **({"created_task_ids": created_ids_att} if created_ids_att else {}),
                **(
                    {"forced_clock_slot": True, "forced_task_ids": [final_mutated_id]}
                    if (has_explicit_window and not expanded_from_multi and final_mutated_id)
                    else {}
                ),
            }
            or None
        ),
        parser_engine_used=online_ctx.get("parser_engine_used") if online_ctx else None,
        parse_ms=online_ctx.get("parse_ms") if online_ctx else None,
    )
