"""
Deterministic Action Executor for the LLM Chat Brain (`smartschedule.api.chat.brain_executor`).

Takes a validated `ChatBrainPlan` from `smartschedule.nlp.chat_brain` and safely executes
domain mutations, past-time checks, DAG cycle checks, biological sleep >= 6h guards, and
re-solving via `ScheduleController.solve_adaptive` (`finalize_fn`).
"""

from __future__ import annotations

import re
import time
from typing import Any, Callable, Dict, List, Optional

from smartschedule.api.chat.lifecycle_intents import (
    P10_RULE,
    append_completion_log,
    find_dependency_cycle,
)
from smartschedule.api.chat.thinking_stage import build_post_actions, build_thinking_summary
from smartschedule.core.models import (
    CommitmentsProfile,
    FixedEvent,
    PersonalHabit,
    SleepSchedule,
    Task,
)
from smartschedule.core.task_tracer import enrich_task_trace_metadata, resolve_target_task_from_prompt
from smartschedule.core.utils import round_up_to_15
from smartschedule.nlp.chat_brain import ChatBrainPlan
from smartschedule.nlp.clause_condenser import _WEEKDAY_VI_MAP, _date_iso_for_weekday
from smartschedule.nlp.parser_controller import WEEKDAYS, _strip_accents

_VALID_WINDOWS = {"MORNING", "AFTERNOON", "EVENING", "ANYTIME"}
_VALID_CATEGORIES = {"EXAM", "QUIZ", "PROJECT", "LAB", "ASSIGNMENT", "READING", "HABIT"}
_VALID_FIXED_CATEGORIES = {"ACADEMIC_CLASS", "MEAL", "WORK", "MEETING"}
_VALID_FOCUS = {"BALANCED", "MORNING", "AFTERNOON", "EVENING"}
_HHMM_RE = re.compile(r"^([01]?\d|2[0-4]):([0-5]\d)$")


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


def _normalize_day_label(raw: Optional[str], now_day: str) -> str:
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
    if label in WEEKDAYS and WEEKDAYS.index(label) < now_idx:
        label = f"Next {label}"
    return label


def _chips_to_dicts(plan: ChatBrainPlan) -> List[Dict[str, str]]:
    return [
        {"label": ch.label, "prompt": ch.prompt}
        for ch in (plan.quick_chips or [])
        if ch.label and ch.prompt
    ]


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
) -> Optional[Dict[str, Any]]:
    """
    Execute a `ChatBrainPlan` against domain state and solvers.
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
    )
    if out is not None:
        provider_mode = str(meta.get("provider") or "gemini").strip().lower()
        out.setdefault(
            "chat_engine",
            {
                "mode": provider_mode,
                "model": str(meta.get("model_used") or ("deepseek-chat" if provider_mode == "deepseek" else "gemini-flash")),
                "parse_ms": float(meta.get("parse_ms") or 0.0),
                "error_code": None,
                "error_vi": None,
            },
        )
    return out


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
) -> Optional[Dict[str, Any]]:
    chips = _chips_to_dicts(plan)
    model_used = str(meta.get("model_used") or "gemini-flash")
    parse_ms = float(meta.get("parse_ms") or 0.0)
    action = plan.action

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
        return _non_applied(
            status="NEEDS_CLARIFICATION",
            intent="ADD_TASK",
            reply_vi=plan.reply_vi or "Bạn cho mình biết thêm thời gian hoặc hạn chót nhé?",
            profile=profile,
            tasks_raw=tasks_raw,
            pinned_raw=pinned_raw,
            t0=t0,
            pending_draft={"intent": "LLM_FOLLOWUP", "hint": plan.thinking_summary_vi},
            missing_fields=plan.missing_fields or ["time_range"],
            quick_chips=chips,
            meta=meta,
            plan_summary_vi=plan.thinking_summary_vi or "Cần hỏi thêm thông tin trước khi chốt lịch.",
        )

    if action == "ADD_TASKS":
        specs = list(plan.tasks_to_add or [])
        if not specs:
            return _non_applied(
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

        working_profile = profile
        working_tasks = list(tasks_raw)
        created_ids: List[str] = []
        has_any_dag = False
        avoided_all: List[str] = []
        base_ts = int(time.time() * 1000) % 100000

        for idx_s, spec in enumerate(specs):
            title = str(spec.title or "").strip()
            if not title:
                continue

            target_day = _normalize_day_label(spec.deadline_day, now_day)
            sa_day_norm = _normalize_day_label(spec.start_after_day, now_day) if spec.start_after_day else None
            if (target_day.startswith("Next ") or (sa_day_norm and sa_day_norm.startswith("Next "))) and int(
                getattr(working_profile, "horizon_days", 7) or 7
            ) < 14:
                working_profile = working_profile.model_copy(update={"horizon_days": 14})

            s_time = _normalize_hhmm(spec.start_time)
            e_time = _normalize_hhmm(spec.end_time)
            has_explicit_window = bool(s_time and e_time and _hhmm_to_min(e_time) > _hhmm_to_min(s_time))
            dl_time = e_time if has_explicit_window else (_normalize_hhmm(spec.deadline_time, "23:59") or "23:59")

            past_resp = past_time_checker(
                intent="ADD_TASK",
                title=title,
                target_day=target_day,
                deadline_time=dl_time,
                start_time=s_time,
                end_time=e_time,
                has_explicit_window=has_explicit_window,
                profile=working_profile,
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
                return past_resp

            if has_explicit_window:
                dur_min = max(15, round_up_to_15(_hhmm_to_min(e_time) - _hhmm_to_min(s_time)))
                day_iso = _date_iso_for_weekday(working_profile, target_day)
                start_after_iso = f"{day_iso}T{s_time}:00+07:00"
                buf_mode = "NONE"
                is_split = False
            else:
                dur_min = max(15, round_up_to_15(int(spec.duration_min or 60)))
                start_after_iso = None
                if sa_day_norm:
                    sa_iso = _date_iso_for_weekday(working_profile, sa_day_norm)
                    sa_t = _normalize_hhmm(spec.start_after_time, "08:00") or "08:00"
                    start_after_iso = f"{sa_iso}T{sa_t}:00+07:00"
                buf_mode = "COGNITIVE_LOAD"
                is_split = bool(spec.is_splittable) if spec.is_splittable is not None else (dur_min > 180)

            cat = str(spec.category or "ASSIGNMENT").upper()
            if cat not in _VALID_CATEGORIES:
                cat = "ASSIGNMENT"
            pref_win = str(spec.preferred_window or "").upper()
            if pref_win not in _VALID_WINDOWS:
                pref_win = None
            avoid_wins = [str(w).upper() for w in (spec.avoid_windows or []) if str(w).upper() in _VALID_WINDOWS]
            if pref_win and pref_win in avoid_wins:
                pref_win = "ANYTIME"
            avoided_all.extend(w for w in avoid_wins if w not in avoided_all)

            deps: List[str] = []
            if spec.depends_on_task_id and any(t.get("task_id") == spec.depends_on_task_id for t in working_tasks):
                deps = [str(spec.depends_on_task_id)]
                has_any_dag = True

            new_tid = f"T_CHAT_{base_ts}_{len(working_tasks) + 1}_{idx_s + 1}"
            min_c = 45 if is_split else dur_min
            max_c = 90 if is_split else max(180, dur_min)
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
                work_rhythm=None if is_split else "FLOW",
                min_chunk_min=min_c,
                max_chunk_min=max_c,
                preferred_window=pref_win,
                start_after=start_after_iso,
                buffer_mode=buf_mode,
                depends_on=deps,
            )
            enriched = enrich_task_trace_metadata(task_obj.model_dump(mode="json"))
            if avoid_wins:
                enriched["avoid_windows"] = avoid_wins

            if deps:
                cycle = find_dependency_cycle(working_tasks + [enriched], new_tid, deps[0])
                if cycle is not None:
                    enriched["depends_on"] = []

            working_tasks.append(enriched)
            created_ids.append(new_tid)

        if not created_ids:
            return None

        last_tid = created_ids[-1]
        last_item = working_tasks[-1]
        note_vi = plan.thinking_summary_vi or f"[Gemini {model_used}] Thêm {len(created_ids)} công việc mới vào lịch."
        return finalize_fn(
            intent="ADD_TASK",
            profile=working_profile,
            tasks_raw=working_tasks,
            pinned_raw=pinned_raw,
            completed_blocks=completed_blocks,
            mutated_task_id=last_tid if len(created_ids) == 1 else None,
            context_note_vi=note_vi,
            reply_vi=plan.reply_vi or f"Đã thêm {len(created_ids)} công việc vào lịch của bạn.",
            traced_task={
                "task_id": last_tid,
                "title": last_item.get("title"),
                "trace_hash": last_item.get("trace_hash"),
                "keyword_hashes": last_item.get("keyword_hashes"),
            },
            pattern_rules=[P10_RULE] if has_any_dag else None,
            has_dag=has_any_dag,
            avoided_windows=avoided_all or None,
            parser_engine_used=model_used,
            parse_ms=parse_ms,
            extra_fields={"created_task_ids": created_ids} if len(created_ids) > 1 else None,
        )

    if action == "ADD_FIXED_EVENT" and plan.fixed_event_to_add is not None:
        ev = plan.fixed_event_to_add
        s_t = _normalize_hhmm(ev.start_time)
        e_t = _normalize_hhmm(ev.end_time)
        if not ev.title or not s_t or not e_t or _hhmm_to_min(e_t) <= _hhmm_to_min(s_t):
            return _non_applied(
                status="NEEDS_CLARIFICATION",
                intent="ADD_RECURRING",
                reply_vi=plan.reply_vi or "Bạn cho mình biết rõ giờ bắt đầu và kết thúc của lịch lặp này nhé?",
                profile=profile,
                tasks_raw=tasks_raw,
                pinned_raw=pinned_raw,
                t0=t0,
                quick_chips=chips,
                meta=meta,
            )

        raw_days = [str(d).strip() for d in (ev.day_of_week or []) if str(d).strip()]
        if not raw_days or any(d.upper() == "ALL" for d in raw_days):
            day_val: Any = "ALL"
        else:
            valid_days = [w for d in raw_days for w in WEEKDAYS if w.lower() == d.lower()]
            valid_days = list(dict.fromkeys(valid_days))
            if not valid_days or len(valid_days) == 7:
                day_val = "ALL"
            elif len(valid_days) == 1:
                day_val = valid_days[0]
            else:
                day_val = valid_days

        cat = str(ev.category or "ACADEMIC_CLASS").upper()
        if cat not in _VALID_FIXED_CATEGORIES:
            cat = "ACADEMIC_CLASS"
        new_event = FixedEvent(
            event_id=f"FE_CHAT_{int(time.time() * 1000) % 100000}",
            title=ev.title.strip(),
            day_of_week=day_val,
            start_time=s_t,
            end_time=e_t,
            category=cat,
        )
        comm_updated = profile.model_dump(mode="json")
        comm_updated.setdefault("fixed_events", []).append(new_event.model_dump(mode="json"))
        new_prof = CommitmentsProfile.model_validate(comm_updated)
        return finalize_fn(
            intent="ADD_RECURRING",
            profile=new_prof,
            tasks_raw=tasks_raw,
            pinned_raw=pinned_raw,
            completed_blocks=completed_blocks,
            mutated_task_id=None,
            context_note_vi=plan.thinking_summary_vi or f"Thêm lịch lặp **{new_event.title}** ({s_t}–{e_t}).",
            reply_vi=plan.reply_vi or f"Đã thêm lịch lặp **{new_event.title}** ({s_t}–{e_t}).",
            parser_engine_used=model_used,
            parse_ms=parse_ms,
        )

    if action == "UPDATE_TASK" and plan.task_update is not None:
        upd = plan.task_update
        target_idx = None
        if upd.target_task_id:
            target_idx = next((i for i, t in enumerate(tasks_raw) if t.get("task_id") == upd.target_task_id), None)
        if target_idx is None:
            hint = upd.target_title_hint or plan.reply_vi or ""
            trace = resolve_target_task_from_prompt(hint, tasks_raw, last_task_id=last_task_id)
            if trace.get("matched") and float(trace.get("confidence") or 0.0) >= 0.50:
                tid = trace["task_id"]
                target_idx = next((i for i, t in enumerate(tasks_raw) if t.get("task_id") == tid), None)

        if target_idx is None:
            task_chips = [
                {"label": f"📌 {t.get('title')}", "prompt": f"Sửa việc {t.get('title')}"}
                for t in tasks_raw[:4]
                if t.get("title")
            ]
            return _non_applied(
                status="NEEDS_CLARIFICATION",
                intent="MODIFY_HIDDEN",
                reply_vi=plan.reply_vi or "Bạn muốn chỉnh công việc nào trên lịch? Chọn nhanh bên dưới nhé:",
                profile=profile,
                tasks_raw=tasks_raw,
                pinned_raw=pinned_raw,
                t0=t0,
                quick_chips=chips or task_chips,
                meta=meta,
            )

        updated = dict(tasks_raw[target_idx])
        working_profile = profile
        cand_day = _normalize_day_label(upd.new_deadline_day, now_day) if upd.new_deadline_day else str(updated.get("deadline_day") or now_day)
        ns_t = _normalize_hhmm(upd.new_start_time)
        ne_t = _normalize_hhmm(upd.new_end_time)
        has_win = bool(ns_t and ne_t and _hhmm_to_min(ne_t) > _hhmm_to_min(ns_t))
        cand_dl_time = ne_t if has_win else (_normalize_hhmm(upd.new_deadline_time) or str(updated.get("deadline_time") or "23:59"))

        if cand_day.startswith("Next ") and int(getattr(working_profile, "horizon_days", 7) or 7) < 14:
            working_profile = working_profile.model_copy(update={"horizon_days": 14})

        if any(x is not None for x in (upd.new_deadline_day, upd.new_deadline_time, upd.new_start_time, upd.new_end_time)):
            past_resp = past_time_checker(
                intent="ADJUST_DEADLINE",
                title=str(updated.get("title") or "công việc"),
                target_day=cand_day,
                deadline_time=cand_dl_time,
                start_time=ns_t,
                end_time=ne_t,
                has_explicit_window=has_win,
                profile=working_profile,
                now_day=now_day,
                draft={"intent": "ADJUST_DEADLINE", "target_task_id": updated.get("task_id")},
                tasks_raw=tasks_raw,
                pinned_raw=pinned_raw,
                t0=t0,
            )
            if past_resp is not None:
                return past_resp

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
                cand_iso = _date_iso_for_weekday(working_profile, cand_day)
                if sa_match and sa_match.group(1) == cand_iso:
                    sa_min = int(sa_match.group(2)) * 60 + int(sa_match.group(3))
                    cur_dl_min = _hhmm_to_min(_normalize_hhmm(updated.get("deadline_time"), "23:59") or "23:59")
                    if updated.get("buffer_mode") == "NONE" or (cur_dl_min - sa_min) < new_dur:
                        new_end_min = min(23 * 60 + 59, sa_min + new_dur)
                        updated["deadline_time"] = f"{new_end_min // 60:02d}:{new_end_min % 60:02d}"
                        updated["due"] = None
        if upd.new_deadline_day:
            updated["deadline_day"] = cand_day
            updated["due"] = None
        if upd.new_deadline_time or has_win:
            updated["deadline_time"] = cand_dl_time
            updated["due"] = None
        if has_win:
            day_iso = _date_iso_for_weekday(working_profile, cand_day)
            updated["start_after"] = f"{day_iso}T{ns_t}:00+07:00"
            updated["duration_min"] = max(15, round_up_to_15(_hhmm_to_min(ne_t) - _hhmm_to_min(ns_t)))
            updated["buffer_mode"] = "NONE"
            updated["is_splittable"] = False
        if upd.new_priority:
            updated["priority"] = max(1, min(5, int(upd.new_priority)))
        if upd.new_cognitive_load:
            updated["cognitive_load"] = max(1, min(3, int(upd.new_cognitive_load)))
        if upd.new_is_splittable is not None:
            updated["is_splittable"] = bool(upd.new_is_splittable)
            if not updated["is_splittable"]:
                dur_now = max(15, int(updated.get("duration_min") or 60))
                updated["min_chunk_min"] = dur_now
                updated["max_chunk_min"] = max(180, dur_now)
        if upd.new_preferred_window and upd.new_preferred_window.upper() in _VALID_WINDOWS:
            updated["preferred_window"] = upd.new_preferred_window.upper()
        if upd.new_avoid_windows is not None:
            updated["avoid_windows"] = [w.upper() for w in upd.new_avoid_windows if w.upper() in _VALID_WINDOWS]

        tid = str(updated.get("task_id"))
        updated = enrich_task_trace_metadata(updated)
        new_tasks = list(tasks_raw)
        new_tasks[target_idx] = updated
        new_pins = [p for p in pinned_raw if p.get("task_id") != tid]

        return finalize_fn(
            intent="ADJUST_DEADLINE",
            profile=working_profile,
            tasks_raw=new_tasks,
            pinned_raw=new_pins,
            completed_blocks=completed_blocks,
            mutated_task_id=tid,
            context_note_vi=plan.thinking_summary_vi or f"Cập nhật công việc **{updated['title']}**.",
            reply_vi=plan.reply_vi or f"Đã cập nhật **{updated['title']}** và sắp xếp lại lịch.",
            traced_task={"task_id": tid, "title": updated["title"], "trace_hash": updated.get("trace_hash")},
            parser_engine_used=model_used,
            parse_ms=parse_ms,
        )

    if action == "DELETE_ITEM" and plan.delete_target is not None:
        dt = plan.delete_target
        if dt.target_type == "ALL_TASKS":
            return finalize_fn(
                intent="DELETE_ITEM",
                profile=profile,
                tasks_raw=[],
                pinned_raw=[],
                completed_blocks=completed_blocks,
                mutated_task_id=None,
                context_note_vi="Xóa toàn bộ công việc theo yêu cầu.",
                reply_vi=plan.reply_vi or "Đã xóa toàn bộ công việc khỏi lịch (giữ nguyên lịch cố định).",
                parser_engine_used=model_used,
                parse_ms=parse_ms,
            )

        hint_folded = _strip_accents(str(dt.target_title_hint or "")).lower()
        if dt.target_type == "FIXED_EVENT":
            events = list(profile.fixed_events or [])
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
                return _non_applied(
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
            comm_up = profile.model_dump(mode="json")
            comm_up["fixed_events"] = [e.model_dump(mode="json") for e in kept_ev]
            return finalize_fn(
                intent="DELETE_ITEM",
                profile=CommitmentsProfile.model_validate(comm_up),
                tasks_raw=tasks_raw,
                pinned_raw=pinned_raw,
                completed_blocks=completed_blocks,
                mutated_task_id=None,
                context_note_vi=f"Xóa lịch cố định **{rem_ev.title}**.",
                reply_vi=plan.reply_vi or f"Đã xóa lịch cố định **{rem_ev.title}**.",
                parser_engine_used=model_used,
                parse_ms=parse_ms,
            )

        if dt.target_type == "HABIT":
            habits = list(profile.personal_habits or [])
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
                return _non_applied(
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
            comm_up = profile.model_dump(mode="json")
            comm_up["personal_habits"] = [h.model_dump(mode="json") for h in kept_h]
            return finalize_fn(
                intent="DELETE_ITEM",
                profile=CommitmentsProfile.model_validate(comm_up),
                tasks_raw=tasks_raw,
                pinned_raw=pinned_raw,
                completed_blocks=completed_blocks,
                mutated_task_id=None,
                context_note_vi=f"Gỡ thói quen **{rem_h.name}**.",
                reply_vi=plan.reply_vi or f"Đã xóa thói quen **{rem_h.name}**.",
                parser_engine_used=model_used,
                parse_ms=parse_ms,
            )

        # TASK deletion
        target_tid = dt.target_id if any(t.get("task_id") == dt.target_id for t in tasks_raw) else None
        if not target_tid and hint_folded:
            tr = resolve_target_task_from_prompt(dt.target_title_hint or "", tasks_raw, last_task_id=last_task_id)
            if tr.get("matched") and float(tr.get("confidence") or 0.0) >= 0.50:
                target_tid = tr.get("task_id")
        if not target_tid:
            return _non_applied(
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
        removed_title = next((t.get("title") for t in tasks_raw if t.get("task_id") == target_tid), target_tid)
        kept_tasks: List[Dict[str, Any]] = []
        for t in tasks_raw:
            if t.get("task_id") == target_tid:
                continue
            item = dict(t)
            if item.get("depends_on"):
                item["depends_on"] = [d for d in item["depends_on"] if d != target_tid]
            kept_tasks.append(item)
        kept_pins = [p for p in pinned_raw if p.get("task_id") != target_tid]
        return finalize_fn(
            intent="DELETE_ITEM",
            profile=profile,
            tasks_raw=kept_tasks,
            pinned_raw=kept_pins,
            completed_blocks=completed_blocks,
            mutated_task_id=None,
            context_note_vi=f"Đã xóa **{removed_title}** và dọn phụ thuộc DAG.",
            reply_vi=plan.reply_vi or f"Đã xóa **{removed_title}** khỏi lịch của bạn.",
            parser_engine_used=model_used,
            parse_ms=parse_ms,
        )

    if action == "COMPLETE_TASK" and plan.complete_target is not None:
        ct = plan.complete_target
        target_task = next((t for t in tasks_raw if ct.target_task_id and t.get("task_id") == ct.target_task_id), None)
        if target_task is None and ct.target_title_hint:
            tr = resolve_target_task_from_prompt(ct.target_title_hint, tasks_raw, last_task_id=last_task_id)
            if tr.get("matched") and float(tr.get("confidence") or 0.0) >= 0.50:
                target_task = dict(tr.get("task") or {})
        if target_task is None:
            return _non_applied(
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

        tid = str(target_task["task_id"])
        est_min = int(target_task.get("duration_min") or 60)
        act_min = int(ct.actual_min) if ct.actual_min else est_min
        log_entry = None
        if payload.get("record_completion", True):
            try:
                log_entry = append_completion_log(
                    task_id=tid,
                    category=str(target_task.get("category") or "OTHER"),
                    estimated_duration_min=est_min,
                    actual_duration_min=act_min,
                    workspace_id=workspace_id,
                )
            except Exception:
                log_entry = None

        kept_tasks: List[Dict[str, Any]] = []
        for t in tasks_raw:
            if t.get("task_id") == tid:
                continue
            item = dict(t)
            if item.get("depends_on"):
                item["depends_on"] = [d for d in item["depends_on"] if d != tid]
            kept_tasks.append(item)
        kept_pins = [p for p in pinned_raw if p.get("task_id") != tid]
        return finalize_fn(
            intent="COMPLETE_TASK",
            profile=profile,
            tasks_raw=kept_tasks,
            pinned_raw=kept_pins,
            completed_blocks=completed_blocks,
            mutated_task_id=None,
            context_note_vi=f"Đánh dấu hoàn thành **{target_task.get('title')}** (`{act_min}p`).",
            reply_vi=plan.reply_vi or f"🎉 Đã ghi nhận hoàn thành **{target_task.get('title')}**!",
            parser_engine_used=model_used,
            parse_ms=parse_ms,
            extra_fields={"completion_log": log_entry},
        )

    if action == "REPORT_DISRUPTION" and plan.disruption is not None and disruption_handler is not None:
        dis = plan.disruption
        s_t = _normalize_hhmm(dis.start_time)
        e_t = _normalize_hhmm(dis.end_time)
        day_norm = _normalize_day_label(dis.day_of_week, now_day).replace("Next ", "")
        if s_t and e_t and _hhmm_to_min(e_t) > _hhmm_to_min(s_t):
            day_vi = _WEEKDAY_VI_MAP.get(day_norm, day_norm)
            delegated = dict(payload)
            delegated["workspace_id"] = workspace_id
            delegated["prompt"] = f"{day_vi} từ {s_t} đến {e_t} {dis.title} đột xuất"
            delegated["commitments"] = profile.model_dump(mode="json")
            delegated["tasks"] = tasks_raw
            return disruption_handler(delegated)

    if action == "UPDATE_PROFILE" and plan.profile_update is not None:
        pu = plan.profile_update
        comm = profile.model_dump(mode="json")
        s_start = _normalize_hhmm(pu.sleep_start) or comm["sleep_schedule"]["daily_start_time"]
        s_end = _normalize_hhmm(pu.sleep_end) or comm["sleep_schedule"]["daily_end_time"]
        diff_min = (_hhmm_to_min(s_end) - _hhmm_to_min(s_start)) % 1440 or 1440
        if diff_min < 360:
            return _non_applied(
                status="NEEDS_CLARIFICATION",
                intent="UPDATE_PROFILE_HABIT",
                reply_vi=(
                    f"⚠️ Giờ ngủ {s_start}–{s_end} chỉ có {diff_min / 60:.1f} tiếng — "
                    "hệ thống bảo vệ sức khỏe yêu cầu tối thiểu 6 tiếng (360 phút) mỗi đêm."
                ),
                profile=profile,
                tasks_raw=tasks_raw,
                pinned_raw=pinned_raw,
                t0=t0,
                meta=meta,
            )
        comm["sleep_schedule"] = SleepSchedule(
            daily_start_time=s_start,
            daily_end_time=s_end,
            is_hard_lock=True,
        ).model_dump(mode="json")

        if pu.focus_preference and pu.focus_preference.upper() in _VALID_FOCUS:
            comm["focus_preference"] = pu.focus_preference.upper()
        if pu.estimate_habit and pu.estimate_habit.upper() in {"RARELY", "SOMETIMES", "OFTEN"}:
            comm["estimate_habit"] = pu.estimate_habit.upper()

        habits_list = list(comm.get("personal_habits") or [])
        if pu.remove_habit_name:
            rem_norm = _strip_accents(pu.remove_habit_name).lower()
            habits_list = [h for h in habits_list if rem_norm not in _strip_accents(h.get("name", "")).lower()]
        if pu.add_habit_name:
            win = str(pu.add_habit_window or "ANYTIME").upper()
            if win not in _VALID_WINDOWS:
                win = "ANYTIME"
            new_h = PersonalHabit(
                habit_id=f"HABIT_{int(time.time() * 1000) % 10000}",
                name=pu.add_habit_name.strip(),
                preferred_window=win,
                frequency_per_week=max(1, min(7, int(pu.add_habit_freq or 3))),
                duration_min=max(15, round_up_to_15(int(pu.add_habit_dur or 30))),
                category="HABIT",
                cognitive_load=1,
            ).model_dump(mode="json")
            habits_list.append(new_h)
        comm["personal_habits"] = habits_list
        new_prof = CommitmentsProfile.model_validate(comm)
        return finalize_fn(
            intent="UPDATE_PROFILE_HABIT",
            profile=new_prof,
            tasks_raw=tasks_raw,
            pinned_raw=pinned_raw,
            completed_blocks=completed_blocks,
            mutated_task_id=None,
            context_note_vi=plan.thinking_summary_vi or "Cập nhật giờ ngủ / nhịp sinh học / thói quen cá nhân.",
            reply_vi=plan.reply_vi or "Đã cập nhật hồ sơ cá nhân và sắp xếp lại lịch theo nhịp sinh học mới.",
            parser_engine_used=model_used,
            parse_ms=parse_ms,
        )

    return None
