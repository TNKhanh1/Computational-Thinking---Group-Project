"""
Biorhythm Assessment Quiz, Weekly Sunday Feeling+Behavior Review, and
Unconfirmed Past Task Reschedule/Rescue Engine (`smartschedule.api.biorhythm_advisor`).

Implements `M5_more02.md` confirmed specifications (`Q1`–`Q6`):
  1. `evaluate_biorhythm_quiz`: Maps 6 multiple-choice lifestyle/study questions to
     solver parameters (`energy_profile`, `focus_preference`, `work_rhythm`,
     `estimate_habit`, `alpha_heavy`, `alpha_light`, `daily_cap_prefer_min`) and
     produces a 100% human-language summary with friendly percentages.
  2. `evaluate_weekly_biorhythm_review`: Combines 4 weekly user-feeling multiple-choice
     answers with empirical past-week telemetry (incomplete past sessions by time-of-day
     window + M7 actual/estimated overrun ratios) to recommend human-readable profile updates.
  3. `reschedule_unconfirmed_past_task`: Re-schedules an unconfirmed past session into
     present/future (`>= nowSlot`), automatically splitting into free gaps before deadline
     when possible, or returning a 3-option deadline-shortage rescue plan (`Q2`).
"""

from __future__ import annotations

import copy
import uuid
from typing import Any, Callable, Dict, List, Optional, Tuple

from smartschedule.core.controller import ScheduleController
from smartschedule.core.estimate_buffer import HABIT_COGNITIVE_ALPHAS, habit_for_alpha_heavy
from smartschedule.core.grid_manager import TimeGridManager
from smartschedule.core.models import CommitmentsProfile, ScheduleBlock, Task
from smartschedule.core.storage import list_completion_logs
from smartschedule.core.utils import (
    MINUTES_PER_SLOT,
    SLOTS_PER_DAY,
    iso_to_slot,
    iso_to_slot_with_status,
    parse_day_to_index,
    parse_time_to_slot_offset,
    slot_to_day_time,
    slot_to_iso,
)


def _snap_15(minutes: Any, minimum: int = 15) -> int:
    try:
        raw = int(round(float(minutes)))
    except (TypeError, ValueError):
        raw = minimum
    return max(minimum, int(round(raw / 15.0) * 15))


def _level_to_mood_pct(level: int, bonus: int = 0) -> int:
    base = {1: 42, 2: 68, 3: 90}.get(max(1, min(3, int(level))), 68)
    return max(25, min(98, base + bonus))


def build_human_biorhythm_summary(
    commitments: Dict[str, Any],
    work_rhythm_pref: str = "",
    pacing_pref: str = "",
    recovery_pref: str = "",
) -> Dict[str, Any]:
    """
    Convert internal solver profile weights into friendly human-language cards & `%` bars
    so end users never have to read raw solver jargon (`M5_more02.md` Line 16).
    """
    ep = commitments.get("energy_profile") or {}
    bio_meta = commitments.get("bio_quiz_meta") or {}
    focus_pref = str(commitments.get("focus_preference") or ep.get("focus_preference") or "BALANCED").upper()

    default_levels = {
        "MORNING": (3, 2, 1, 1),
        "AFTERNOON": (2, 3, 1, 1),
        "EVENING": (1, 2, 3, 2),
        "BALANCED": (3, 2, 2, 1),
    }.get(focus_pref, (3, 2, 2, 1))

    m_lvl = int(ep.get("morning_level") or default_levels[0])
    a_lvl = int(ep.get("afternoon_level") or default_levels[1])
    e_lvl = int(ep.get("evening_level") or default_levels[2])
    n_lvl = int(ep.get("night_level") or default_levels[3])

    m_pct = _level_to_mood_pct(m_lvl, 4 if focus_pref == "MORNING" else 0)
    a_pct = _level_to_mood_pct(a_lvl, 4 if focus_pref == "AFTERNOON" else 0)
    e_pct = _level_to_mood_pct(e_lvl, 4 if focus_pref == "EVENING" else 0)
    n_pct = _level_to_mood_pct(n_lvl, -6 if n_lvl == 1 else 0)

    period_bars = [
        {"key": "MORNING", "label_vi": "Buổi sáng", "pct": m_pct, "level": m_lvl},
        {"key": "AFTERNOON", "label_vi": "Buổi trưa – chiều", "pct": a_pct, "level": a_lvl},
        {"key": "EVENING", "label_vi": "Buổi tối", "pct": e_pct, "level": e_lvl},
        {"key": "NIGHT", "label_vi": "Đêm muộn", "pct": n_pct, "level": n_lvl},
    ]
    top_period = max(period_bars, key=lambda x: x["pct"])

    rhythm_key = str(work_rhythm_pref or commitments.get("default_work_rhythm") or bio_meta.get("work_rhythm") or "BALANCED").upper()
    rhythm_map = {
        "LIGHT": ("30–45 phút / ca", "Chia chặng ngắn."),
        "BALANCED": ("~1 tiếng / ca", "Học 1h rồi nghỉ ngắn."),
        "FLOW": ("1.5–2 tiếng liền mạch", "Làm sâu liền mạch."),
    }
    rhythm_title, rhythm_desc = rhythm_map.get(rhythm_key, rhythm_map["BALANCED"])

    est_habit = str(commitments.get("estimate_habit") or "SOMETIMES").upper()
    buf_mode = str(commitments.get("buffer_mode") or "HABIT").upper()
    alpha_h = commitments.get("alpha_heavy")
    if buf_mode == "COGNITIVE_LOAD":
        if isinstance(alpha_h, (int, float)) and alpha_h >= 1.0:
            eff_mult = float(alpha_h)
        else:
            eff_mult = 1.35
    elif buf_mode in ("NONE", "OFF", "DISABLED", "NO_BUFFER"):
        eff_mult = 1.00
    elif est_habit == "OFTEN":
        eff_mult = 1.25
    elif est_habit == "RARELY":
        eff_mult = 1.00
    else:
        eff_mult = 1.10

    extra_pct = int(round((eff_mult - 1.0) * 100))
    ex_60_min = _snap_15(60 * eff_mult)
    ex_60_str = (
        f"{ex_60_min // 60} tiếng {ex_60_min % 60} phút"
        if ex_60_min >= 60 and ex_60_min % 60 > 0
        else (f"{ex_60_min // 60} tiếng" if ex_60_min >= 60 else f"{ex_60_min} phút")
    )
    if extra_pct == 0 or ex_60_min <= 60:
        buffer_title = "1 tiếng → đúng 1 tiếng"
    else:
        buffer_title = f"1 tiếng → dành {ex_60_str}"

    pacing_key = str(pacing_pref or commitments.get("pacing_style") or bio_meta.get("pacing_style") or "EARLY_FINISH").upper()
    pacing_map = {
        "EARLY_FINISH": ("Xong sớm đầu tuần", "Ưu tiên làm gọn từ sớm."),
        "EVEN_SPREAD": ("Chia đều mỗi ngày", "Rải nhẹ qua các ngày."),
        "DEADLINE_DRIVEN": ("Tăng tốc gần hạn", "Tập trung nửa cuối tuần."),
    }
    pacing_val, pacing_desc = pacing_map.get(pacing_key, pacing_map["EARLY_FINISH"])

    recovery_key = str(recovery_pref or commitments.get("recovery_style") or bio_meta.get("recovery_style") or "MODERATE_BREAK").upper()
    recovery_map = {
        "SHORT_BREAK": ("Nghỉ ngắn rồi học", "Nghỉ ít phút sau lớp."),
        "MODERATE_BREAK": ("Nghỉ thoải mái", "Chừa khoảng thở sau lớp."),
        "SEPARATE_SESSION": ("Tách sang buổi khác", "Tránh học ngay sau lớp."),
    }
    rec_val, rec_desc = recovery_map.get(recovery_key, recovery_map["MODERATE_BREAK"])

    sleep_sched = commitments.get("sleep_schedule") or {}
    sl_start = sleep_sched.get("daily_start_time") or "23:30"
    sl_end = sleep_sched.get("daily_end_time") or "06:30"

    return {
        "weight_group_count": 6,
        "headline_vi": f"Hợp học nhất: {top_period['label_vi']}",
        "period_mood_bars": period_bars,
        "cards": [
            {
                "icon": "🌟",
                "title_vi": "Khung giờ vàng",
                "value_vi": f"{top_period['label_vi']} ({top_period['pct']}%)",
                "detail_vi": "Ưu tiên bài khó vào buổi này.",
            },
            {
                "icon": "⏳",
                "title_vi": "Trừ hao thời gian",
                "value_vi": buffer_title,
                "detail_vi": "Dự phòng khi bài dài hơn dự tính.",
            },
            {
                "icon": "🎯",
                "title_vi": "Nhịp mỗi ca",
                "value_vi": rhythm_title,
                "detail_vi": rhythm_desc,
            },
            {
                "icon": "🏁",
                "title_vi": "Tiến độ hạn chót",
                "value_vi": pacing_val,
                "detail_vi": pacing_desc,
            },
            {
                "icon": "☕",
                "title_vi": "Nghỉ sau giờ học",
                "value_vi": rec_val,
                "detail_vi": rec_desc,
            },
            {
                "icon": "😴",
                "title_vi": "Giờ ngủ đêm",
                "value_vi": f"{sl_start} – {sl_end}",
                "detail_vi": "Giữ trống hoàn toàn.",
            },
        ],
    }


def evaluate_biorhythm_quiz(payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Evaluate 6 multiple-choice Biorhythm Quiz answers (`M5_more02.md` Line 16)
    and return updated commitments patch + human-language summary.
    """
    answers = payload.get("answers") if isinstance(payload.get("answers"), dict) else payload
    base_comm = copy.deepcopy(payload.get("commitments") or {})

    q1_peak = str(answers.get("q1_peak_window") or "BALANCED").upper()       # MORNING | AFTERNOON | EVENING | BALANCED
    q2_stamina = str(answers.get("q2_focus_stamina") or "BALANCED").upper()  # LIGHT | BALANCED | FLOW
    q3_est = str(answers.get("q3_estimate_habit") or "SOMETIMES").upper()    # RARELY | SOMETIMES | OFTEN
    q4_recovery = str(answers.get("q4_post_class_recovery") or "MODERATE_BREAK").upper()
    q5_pacing = str(answers.get("q5_pacing_style") or "EARLY_FINISH").upper()
    q6_late = str(answers.get("q6_late_evening_energy") or "MEDIUM").upper() # LOW | MEDIUM | HIGH

    levels_by_peak = {
        "MORNING": [3, 2, 1, 1],
        "AFTERNOON": [2, 3, 2, 1],
        "EVENING": [1, 2, 3, 2],
        "BALANCED": [3, 2, 2, 1],
    }
    m_lvl, a_lvl, e_lvl, n_lvl = levels_by_peak.get(q1_peak, [3, 2, 2, 1])

    if q6_late == "LOW":
        e_lvl = max(1, e_lvl - 1)
        n_lvl = 1
    elif q6_late == "HIGH":
        e_lvl = 3
        n_lvl = max(2, n_lvl)

    if q4_recovery == "SEPARATE_SESSION" and q1_peak == "MORNING":
        a_lvl = max(1, a_lvl - 1)

    est_habit = q3_est if q3_est in ("RARELY", "SOMETIMES", "OFTEN") else "SOMETIMES"
    alpha_light, alpha_heavy = HABIT_COGNITIVE_ALPHAS.get(est_habit, (1.15, 1.25))
    work_rhythm = q2_stamina if q2_stamina in ("LIGHT", "BALANCED", "FLOW") else "BALANCED"
    pacing_style = q5_pacing if q5_pacing in ("EARLY_FINISH", "EVEN_SPREAD", "DEADLINE_DRIVEN") else "EARLY_FINISH"
    recovery_style = q4_recovery if q4_recovery in ("SHORT_BREAK", "MODERATE_BREAK", "SEPARATE_SESSION") else "MODERATE_BREAK"
    late_energy = q6_late if q6_late in ("LOW", "MEDIUM", "HIGH") else "MEDIUM"

    updated_comm = dict(base_comm)
    updated_comm["focus_preference"] = q1_peak if q1_peak in ("MORNING", "AFTERNOON", "EVENING", "BALANCED") else "BALANCED"
    updated_comm["energy_profile"] = {
        "focus_preference": updated_comm["focus_preference"],
        "morning_level": m_lvl,
        "afternoon_level": a_lvl,
        "evening_level": e_lvl,
        "night_level": n_lvl,
    }
    updated_comm["buffer_mode"] = "COGNITIVE_LOAD"
    updated_comm["estimate_habit"] = est_habit
    updated_comm["alpha_heavy"] = alpha_heavy
    updated_comm["alpha_light"] = alpha_light
    updated_comm["default_work_rhythm"] = work_rhythm
    updated_comm["pacing_style"] = pacing_style
    updated_comm["recovery_style"] = recovery_style
    updated_comm["late_evening_energy"] = late_energy
    updated_comm["bio_quiz_meta"] = {
        "completed": True,
        "work_rhythm": work_rhythm,
        "pacing_style": pacing_style,
        "recovery_style": recovery_style,
        "late_evening_energy": late_energy,
    }

    summary = build_human_biorhythm_summary(
        updated_comm,
        work_rhythm_pref=updated_comm["default_work_rhythm"],
        pacing_pref=q5_pacing,
        recovery_pref=q4_recovery,
    )
    return {
        "ok": True,
        "updated_commitments": updated_comm,
        "human_summary": summary,
    }


def _period_from_hhmm(hhmm: str) -> str:
    try:
        h = int(str(hhmm or "09:00").split(":")[0]) % 24
    except (ValueError, IndexError):
        h = 9
    if 6 <= h < 12:
        return "MORNING"
    if 12 <= h < 18:
        return "AFTERNOON"
    if 18 <= h < 24:
        return "EVENING"
    return "NIGHT"


def evaluate_weekly_biorhythm_review(payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Weekly Sunday AI/Heuristic Biorhythm Re-Evaluation (`M5_more02.md` Line 18 & `Q3`):
    Synthesizes:
      1. Past-week incomplete past-block logs (`incomplete_past_logs`) by time window
      2. Empirical completion overrun ratios (`completion_logs` / SQLite M7 history)
      3. User's 4 short feeling multiple-choice answers (`feelings`)
    Produces concise, readable human-language conclusions & a recommended profile update.
    """
    ws_id = str(payload.get("workspace_id") or "default")
    base_comm = copy.deepcopy(payload.get("commitments") or {})
    feelings = payload.get("feelings") if isinstance(payload.get("feelings"), dict) else {}
    incomplete_logs = [x for x in (payload.get("incomplete_past_logs") or []) if isinstance(x, dict)]
    completed_history = [x for x in (payload.get("completed_history") or []) if isinstance(x, dict)]

    db_completions = list_completion_logs(workspace_id=ws_id, limit=40)
    ep_cur = copy.deepcopy(base_comm.get("energy_profile") or {})
    focus_cur = str(base_comm.get("focus_preference") or ep_cur.get("focus_preference") or "BALANCED").upper()
    defaults = {
        "MORNING": [3, 2, 1, 1],
        "AFTERNOON": [2, 3, 1, 1],
        "EVENING": [1, 2, 3, 2],
        "BALANCED": [3, 2, 2, 1],
    }.get(focus_cur, [3, 2, 2, 1])

    levels = {
        "MORNING": int(ep_cur.get("morning_level") or defaults[0]),
        "AFTERNOON": int(ep_cur.get("afternoon_level") or defaults[1]),
        "EVENING": int(ep_cur.get("evening_level") or defaults[2]),
        "NIGHT": int(ep_cur.get("night_level") or defaults[3]),
    }

    period_vi = {
        "MORNING": "buổi sáng",
        "AFTERNOON": "buổi chiều",
        "EVENING": "buổi tối",
        "NIGHT": "đêm khuya",
    }

    missed_counts = {"MORNING": 0, "AFTERNOON": 0, "EVENING": 0, "NIGHT": 0}
    for item in incomplete_logs:
        per = str(item.get("period") or _period_from_hhmm(str(item.get("start_time") or "09:00"))).upper()
        if per in missed_counts:
            missed_counts[per] += 1

    done_counts = {"MORNING": 0, "AFTERNOON": 0, "EVENING": 0, "NIGHT": 0}
    db_ratios: List[float] = []
    history_ratios: List[float] = []
    for item in completed_history:
        per = _period_from_hhmm(str(item.get("start_time") or "19:00"))
        if per in done_counts:
            done_counts[per] += 1
        est_m = float(item.get("planned_min") or 0)
        act_m = float(item.get("actual_min") or 0)
        if est_m > 0 and act_m > 0:
            history_ratios.append(act_m / est_m)

    for row in db_completions[:20]:
        est_m = float(row.get("estimated_duration_min") or row.get("estimated_min") or 0)
        act_m = float(row.get("actual_duration_min") or 0)
        if est_m > 0 and act_m > 0:
            db_ratios.append(act_m / est_m)

    ratios = db_ratios if db_ratios else history_ratios
    avg_ratio = sum(ratios) / len(ratios) if ratios else 1.0

    # Feeling answers (4 short multiple-choice questions)
    f1_best = str(feelings.get("f1_best_window") or "").upper()        # MORNING | AFTERNOON | EVENING | SAME
    f2_density = str(feelings.get("f2_density_feel") or "OK").upper()  # TOO_DENSE | OK | LIGHT
    f3_stamina = str(feelings.get("f3_session_feel") or "OK").upper()  # TOO_LONG | OK | WANT_LONGER
    f4_buffer = str(feelings.get("f4_buffer_feel") or "OK").upper()    # TOO_TIGHT | OK | TOO_LOOSE

    conclusions: List[str] = []

    # 1) Detect worst missed window vs best productive window
    best_done_period = max(done_counts.items(), key=lambda kv: kv[1])
    explicit_best = f1_best if f1_best in ("MORNING", "AFTERNOON", "EVENING") else None
    keep_same_focus = f1_best == "SAME"
    target_boost = explicit_best or (
        best_done_period[0] if (not keep_same_focus and best_done_period[1] >= 1) else None
    )

    missed_candidates = [
        (k, v) for k, v in missed_counts.items() if k != target_boost
    ]
    worst_missed_period = max(missed_candidates, key=lambda kv: kv[1]) if missed_candidates else ("MORNING", 0)
    if worst_missed_period[1] >= 1:
        w_per, w_cnt = worst_missed_period
        levels[w_per] = max(1, levels[w_per] - 1)
        conclusions.append(
            f"🌤️ Tuần vừa rồi có vài việc vào **{period_vi[w_per]}** bạn chưa kịp làm xong — tuần tới mình sẽ bớt xếp bài khó vào {period_vi[w_per]} cho bạn đỡ áp lực nhé."
        )

    if target_boost and target_boost in levels:
        for k in ("MORNING", "AFTERNOON", "EVENING"):
            if k != target_boost and levels[k] >= 3:
                levels[k] = 2
        levels[target_boost] = 3
        conclusions.append(
            f"🌟 Mình thấy bạn có mood và năng suất ở **{period_vi[target_boost]}** hơn hẳn — tuần tới mình sẽ ưu tiên để dành {period_vi[target_boost]} cho những bài quan trọng nhất!"
        )

    # 2) Overrun / Buffer calibration
    cur_est_habit = str(base_comm.get("estimate_habit") or "SOMETIMES").upper()
    cur_alpha = float(base_comm.get("alpha_heavy") or HABIT_COGNITIVE_ALPHAS.get(cur_est_habit, (1.15, 1.25))[1])
    next_alpha = cur_alpha
    next_habit = cur_est_habit

    if avg_ratio >= 1.18 or f4_buffer == "TOO_TIGHT":
        next_alpha = round(min(1.50, max(cur_alpha + 0.10, avg_ratio)), 2)
        next_habit = habit_for_alpha_heavy(next_alpha)
        conclusions.append(
            "⏳ Mấy bài tuần qua thường tốn nhiều giờ hơn dự tính — mình sẽ tự chừa dư thêm thời gian mỗi bài để bạn làm thong thả, không lo cập rập."
        )
    elif avg_ratio <= 0.95 and f4_buffer == "TOO_LOOSE" and cur_alpha > 1.0:
        next_alpha = round(max(1.0, cur_alpha - 0.10), 2)
        next_habit = habit_for_alpha_heavy(next_alpha)
        conclusions.append(
            "⚡ Tuần qua bạn giải quyết bài vở rất gọn gàng, nhanh hơn dự kiến — mình sẽ thu gọn lại khoảng giờ trừ hao để bạn có thêm nhiều buổi rảnh nhé."
        )

    # 3) Session stamina / density feel
    quiz_meta = copy.deepcopy(base_comm.get("bio_quiz_meta") or {})
    cur_rhythm = str(base_comm.get("default_work_rhythm") or quiz_meta.get("work_rhythm") or "BALANCED").upper()
    next_rhythm = cur_rhythm
    if f3_stamina == "TOO_LONG" or f2_density == "TOO_DENSE":
        next_rhythm = "BALANCED" if cur_rhythm == "FLOW" else "LIGHT"
        conclusions.append(
            "🍃 Có vẻ nhịp học tuần qua hơi căng làm bạn dễ mệt — tuần tới mình sẽ chia bài nhỏ ra và chừa thêm quãng nghỉ giải lao nhé."
        )
    elif f3_stamina == "WANT_LONGER":
        next_rhythm = "FLOW"
        conclusions.append(
            "🚀 Bạn đang giữ đà tập trung rất tốt — tuần tới mình sẽ gom các chặng học liền mạch dài hơn để bạn làm một lèo cho đã nhé!"
        )

    if not conclusions:
        conclusions.append(
            "😊 Nhịp sinh hoạt hiện tại đang rất hợp với bạn trong tuần qua — cứ giữ phong độ nhẹ nhàng, ổn định như vậy nhé!"
        )

    dominant_focus = max(("MORNING", "AFTERNOON", "EVENING"), key=lambda k: levels[k])
    if levels["MORNING"] == levels["AFTERNOON"] == levels["EVENING"]:
        dominant_focus = "BALANCED"

    pacing_style = str(base_comm.get("pacing_style") or quiz_meta.get("pacing_style") or "EARLY_FINISH").upper()
    recovery_style = str(base_comm.get("recovery_style") or quiz_meta.get("recovery_style") or "MODERATE_BREAK").upper()
    late_energy = str(base_comm.get("late_evening_energy") or quiz_meta.get("late_evening_energy") or ("HIGH" if levels["NIGHT"] >= 2 else "MEDIUM")).upper()

    updated_comm = dict(base_comm)
    updated_comm["focus_preference"] = dominant_focus
    updated_comm["energy_profile"] = {
        "focus_preference": dominant_focus,
        "morning_level": levels["MORNING"],
        "afternoon_level": levels["AFTERNOON"],
        "evening_level": levels["EVENING"],
        "night_level": levels["NIGHT"],
    }
    updated_comm["buffer_mode"] = "COGNITIVE_LOAD"
    updated_comm["estimate_habit"] = next_habit
    updated_comm["alpha_heavy"] = next_alpha
    updated_comm["alpha_light"] = round(max(1.0, 1.0 + (next_alpha - 1.0) * 0.5), 2)
    updated_comm["default_work_rhythm"] = next_rhythm
    updated_comm["pacing_style"] = pacing_style
    updated_comm["recovery_style"] = recovery_style
    updated_comm["late_evening_energy"] = late_energy
    quiz_meta["work_rhythm"] = next_rhythm
    quiz_meta["pacing_style"] = pacing_style
    quiz_meta["recovery_style"] = recovery_style
    quiz_meta["late_evening_energy"] = late_energy
    quiz_meta["completed"] = True
    updated_comm["bio_quiz_meta"] = quiz_meta

    summary = build_human_biorhythm_summary(
        updated_comm,
        work_rhythm_pref=next_rhythm,
        pacing_pref=pacing_style,
        recovery_pref=recovery_style,
    )
    return {
        "ok": True,
        "headline_vi": "Vài điều mình nhận thấy từ tuần vừa qua của bạn:",
        "conclusions_vi": conclusions,
        "telemetry": {
            "missed_by_period": missed_counts,
            "completed_by_period": done_counts,
            "avg_overrun_ratio": round(avg_ratio, 2),
        },
        "updated_commitments": updated_comm,
        "human_summary": summary,
    }


def _resolve_task_deadline_slot(task_dict: Dict[str, Any], block_dict: Dict[str, Any], profile: CommitmentsProfile, total_slots: int) -> int:
    if block_dict.get("deadline_slot") is not None:
        return min(total_slots, max(1, int(block_dict["deadline_slot"])))
    due_str = task_dict.get("due") or block_dict.get("due")
    if due_str:
        clamped_sl, is_past_due, beyond_horizon = iso_to_slot_with_status(
            str(due_str), profile.planning_week_start, is_end_or_deadline=True
        )
        if is_past_due:
            return 0
        if beyond_horizon:
            return total_slots
        return min(total_slots, max(0, int(clamped_sl)))
    d_day = task_dict.get("deadline_day") or block_dict.get("deadline_day")
    d_time = task_dict.get("deadline_time") or block_dict.get("deadline_time") or "23:59"
    if d_day:
        d_idx = parse_day_to_index(str(d_day))
        t_off = parse_time_to_slot_offset(str(d_time), is_end_or_deadline=True)
        return min(total_slots, max(0, d_idx * SLOTS_PER_DAY + t_off))
    return total_slots


def reschedule_unconfirmed_past_task(
    payload: Dict[str, Any],
    enrich_fn: Optional[Callable[..., Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Handle clicking '⏳ Chưa hoàn thành' on an unconfirmed past block (`M5_more02.md` Line 7 & `Q2`):
      - `mode="AUTO_TRY"`:
          1) Checks free schedulable minutes in `[nowSlot .. deadlineSlot)` against fixed events, sleep,
             and current future blocks.
          2) If free minutes >= needed duration, automatically schedules into present/future
             (enabling `is_splittable=True` if needed to fit scattered gaps before deadline!).
          3) If free minutes < needed duration (or `deadlineSlot <= nowSlot`), returns
             `status="DEADLINE_CONFLICT"` with 3 structured 1-click rescue actions (`Q2`):
               - `EXTEND_TO_EARLIEST_SLOT`: Extend deadline to earliest fit slot & schedule immediately
               - `FIT_PARTIAL_BEFORE_DEADLINE`: Schedule only the `available_min` that fits before deadline
               - `OPEN_MANUAL_WORKBENCH`: Send cell to Manual Workbench Right-Tab Tray
      - `mode="EXTEND_TO_EARLIEST_SLOT"` | `"FIT_PARTIAL_BEFORE_DEADLINE"`:
          Executes the chosen rescue mode and returns the updated schedule.
    """
    mode = str(payload.get("mode") or "AUTO_TRY").upper()
    comm_raw = copy.deepcopy(payload.get("commitments") or {})
    # Allow 14-day rolling horizon when extending across week boundaries (Q6)
    if int(comm_raw.get("horizon_days") or 7) < 14 and mode == "EXTEND_TO_EARLIEST_SLOT":
        comm_raw["horizon_days"] = 14

    profile = CommitmentsProfile.model_validate(comm_raw)
    horizon_days = max(7, min(14, int(getattr(profile, "horizon_days", 7) or 7)))
    total_slots = horizon_days * SLOTS_PER_DAY

    past_block = dict(payload.get("past_block") or {})
    tasks_raw = [copy.deepcopy(t) for t in (payload.get("tasks") or []) if isinstance(t, dict)]
    pinned_raw = [copy.deepcopy(p) for p in (payload.get("pinned_blocks") or []) if isinstance(p, dict)]
    current_blocks = [copy.deepcopy(b) for b in (payload.get("current_blocks") or []) if isinstance(b, dict)]
    algorithm = str(payload.get("algorithm") or "SCORED_GREEDY")

    dur_needed = _snap_15(
        past_block.get("duration_min")
        or ((int(past_block.get("end_slot", 4)) - int(past_block.get("start_slot", 0))) * 15)
        or 60
    )
    needed_slots = max(1, dur_needed // MINUTES_PER_SLOT)

    # Resolve nowSlot
    now_slot = 0
    if profile.now:
        try:
            s_now = iso_to_slot(profile.now, profile.planning_week_start, is_end_or_deadline=False)
            if s_now is not None:
                now_slot = max(0, min(total_slots, int(s_now)))
        except Exception:
            now_slot = 0

    tid = str(past_block.get("task_id") or f"TASK_PAST_{uuid.uuid4().hex[:5].upper()}")
    existing_task = next((t for t in tasks_raw if str(t.get("task_id")) == tid), None)
    deadline_slot = _resolve_task_deadline_slot(existing_task or {}, past_block, profile, total_slots)

    # Build grid occupancy for [now_slot .. total_slots) to measure free slots before deadline & earliest fit
    gm = TimeGridManager(total_slots=total_slots)
    gm.initialize_from_profile(profile)
    occupied_future = set()
    for b in current_blocks:
        bs = int(b.get("start_slot", 0))
        be = int(b.get("end_slot", bs))
        if be > now_slot:
            for s in range(max(now_slot, bs), min(total_slots, be)):
                occupied_future.add(s)

    free_slots_before_dl: List[int] = []
    if deadline_slot > now_slot:
        for s in range(now_slot, min(total_slots, deadline_slot)):
            if gm.grid[s] == gm.STATE_FREE and s not in occupied_future:
                free_slots_before_dl.append(s)

    avail_before_dl_min = len(free_slots_before_dl) * MINUTES_PER_SLOT

    # Also find earliest slot across 14-day horizon where cumulative free slots >= needed_slots
    prof_14 = profile.model_copy(update={"horizon_days": 14}, deep=True)
    gm_14 = TimeGridManager(total_slots=14 * SLOTS_PER_DAY)
    gm_14.initialize_from_profile(prof_14)
    acc_free = 0
    found_earliest = False
    earliest_finish_slot = min(14 * SLOTS_PER_DAY, max(now_slot + needed_slots, deadline_slot))
    for s in range(now_slot, 14 * SLOTS_PER_DAY):
        if gm_14.grid[s] == gm_14.STATE_FREE and s not in occupied_future:
            acc_free += 1
            if acc_free >= needed_slots:
                earliest_finish_slot = s + 1
                found_earliest = True
                break

    earliest_iso = slot_to_iso(earliest_finish_slot, week_start_iso=profile.planning_week_start)
    e_day_lbl, e_time_lbl = slot_to_day_time(earliest_finish_slot, is_end_time=True)

    if mode == "AUTO_TRY" and avail_before_dl_min < dur_needed:
        rescue_opts = []
        if found_earliest:
            rescue_opts.append(
                {
                    "code": "EXTEND_TO_EARLIEST_SLOT",
                    "label_vi": f"🕒 Tự dời hạn sang khe trống sớm nhất ({e_day_lbl} {e_time_lbl})",
                    "description_vi": "Tự nới hạn chót vừa đủ tới khe trống hợp lệ gần nhất và xếp lịch ngay.",
                }
            )
        if avail_before_dl_min >= 15:
            rescue_opts.append(
                {
                    "code": "FIT_PARTIAL_BEFORE_DEADLINE",
                    "label_vi": f"✂️ Xếp phần kịp làm trước hạn ({avail_before_dl_min} phút), bỏ phần dư",
                    "description_vi": f"Tận dụng tối đa {avail_before_dl_min} phút trống còn lại trước hạn chót cũ.",
                }
            )
        rescue_opts.append(
            {
                "code": "OPEN_MANUAL_WORKBENCH",
                "label_vi": "🛠️ Đưa vào Bảng tự chỉnh thủ công",
                "description_vi": "Đặt ô việc này sang khay phải để bạn tự gọt thời lượng hoặc kéo dời các việc khác.",
            }
        )
        return {
            "ok": False,
            "status": "DEADLINE_CONFLICT",
            "needed_min": dur_needed,
            "available_before_deadline_min": avail_before_dl_min,
            "earliest_fit_end_iso": earliest_iso,
            "earliest_fit_label_vi": f"{e_day_lbl} {e_time_lbl}",
            "message_vi": (
                f"Từ hiện tại đến hạn chót cũ chỉ còn trống **{avail_before_dl_min} phút** "
                f"(cần **{dur_needed} phút** cho \"{past_block.get('title') or 'công việc này'}\"). "
                f"Bạn muốn xử lý theo hướng nào?"
            ),
            "rescue_options": rescue_opts,
        }

    # Build/update the task in `tasks_raw` according to chosen mode
    sched_dur = dur_needed
    if mode == "FIT_PARTIAL_BEFORE_DEADLINE":
        sched_dur = _snap_15(max(15, min(dur_needed, avail_before_dl_min or 15)))

    if existing_task is not None:
        existing_task["duration_min"] = _snap_15(int(existing_task.get("duration_min") or 0) + sched_dur)
        existing_task["is_splittable"] = True
        existing_task["min_chunk_min"] = 15
        if mode == "EXTEND_TO_EARLIEST_SLOT":
            existing_task["due"] = earliest_iso
            existing_task["deadline_day"] = None
        target_task_dict = existing_task
    else:
        new_t: Dict[str, Any] = {
            "task_id": tid,
            "title": str(past_block.get("title") or "Công việc xếp lại"),
            "duration_min": sched_dur,
            "category": str(past_block.get("category") or "ASSIGNMENT"),
            "priority": int(past_block.get("priority") or 2),
            "cognitive_load": int(past_block.get("cognitive_load") or 2),
            "is_splittable": True,
            "min_chunk_min": 15,
            "buffer_mode": "NONE",
            "buffer_multiplier": 1.0,
        }
        if mode == "EXTEND_TO_EARLIEST_SLOT":
            new_t["due"] = earliest_iso
        else:
            if past_block.get("due"):
                new_t["due"] = past_block["due"]
            elif past_block.get("deadline_day"):
                new_t["deadline_day"] = past_block["deadline_day"]
                new_t["deadline_time"] = past_block.get("deadline_time") or "23:59"
            else:
                new_t["due"] = slot_to_iso(deadline_slot, week_start_iso=profile.planning_week_start)
        tasks_raw.append(new_t)
        target_task_dict = new_t

    if earliest_finish_slot > 7 * SLOTS_PER_DAY and int(comm_raw.get("horizon_days") or 7) < 14:
        comm_raw["horizon_days"] = 14
        profile = CommitmentsProfile.model_validate(comm_raw)

    # Filter out past pinned blocks of this past_block so solver places it >= now_slot
    clean_pins_raw = [
        p for p in pinned_raw
        if str(p.get("block_id")) != str(past_block.get("block_id")) and int(p.get("end_slot", 9999)) > now_slot
    ]
    task_models = [Task.model_validate(t) for t in tasks_raw]
    pin_models = [ScheduleBlock.model_validate(p) for p in clean_pins_raw]

    out, _, _ = ScheduleController.solve_adaptive(
        profile=profile,
        tasks=task_models,
        algorithm=algorithm,
        pinned_blocks=pin_models,
    )

    unplaced_ids = {
        str(u.get("task_id") if isinstance(u, dict) else getattr(u, "task_id", ""))
        for u in (out.unplaced_tasks or [])
    }
    if str(target_task_dict.get("task_id")) in unplaced_ids:
        # Even though raw free slots existed, constraints (e.g. max daily cap / min chunk) prevented placement -> offer rescue!
        rescue_opts_post: List[Dict[str, str]] = []
        if mode == "AUTO_TRY" and found_earliest:
            rescue_opts_post.append(
                {
                    "code": "EXTEND_TO_EARLIEST_SLOT",
                    "label_vi": f"🕒 Tự dời hạn sang khe trống sớm nhất ({e_day_lbl} {e_time_lbl})",
                    "description_vi": "Nới nhẹ hạn chót và cho phép xếp vào khe hợp lệ gần nhất.",
                }
            )
        rescue_opts_post.append(
            {
                "code": "OPEN_MANUAL_WORKBENCH",
                "label_vi": "🛠️ Đưa vào Bảng tự chỉnh thủ công",
                "description_vi": "Tự kéo thả hoặc điều chỉnh thời lượng trực tiếp.",
            }
        )
        return {
            "ok": False,
            "status": "DEADLINE_CONFLICT",
            "needed_min": dur_needed,
            "available_before_deadline_min": avail_before_dl_min,
            "earliest_fit_end_iso": earliest_iso,
            "earliest_fit_label_vi": f"{e_day_lbl} {e_time_lbl}",
            "message_vi": (
                f"Các khe trống trước hạn chót bị lẻ hoặc vượt ngưỡng tải trong ngày nên chưa xếp trọn **{dur_needed} phút**. "
                f"Bạn chọn hướng xử lý bên dưới nhé:"
            ),
            "rescue_options": rescue_opts_post,
        }

    sched_dict = (
        enrich_fn(out, profile=profile, raw_tasks=task_models, pinned_blocks=pin_models)
        if enrich_fn is not None
        else out.model_dump(mode="json")
    )
    return {
        "ok": True,
        "status": "RESCHEDULED",
        "updated_commitments": profile.model_dump(mode="json"),
        "updated_tasks": [t.model_dump(mode="json") for t in task_models],
        "updated_pinned_blocks": clean_pins_raw,
        "schedule": sched_dict,
        "scheduled_duration_min": sched_dur,
    }
