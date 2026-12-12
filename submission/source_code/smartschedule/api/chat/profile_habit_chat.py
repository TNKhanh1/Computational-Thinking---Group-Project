"""
Conversational Sleep Schedule, Chronotype & PersonalHabit Handler (`smartschedule.api.chat.profile_habit_chat` — M3).

Supports natural Vietnamese/English turns for:
  - Sleep schedule updates (enforcing >= 6h biological minimum sleep floor, Pattern P6)
  - Chronotype / peak energy preference updates (`MORNING`, `AFTERNOON`, `EVENING`, `BALANCED`, Pattern P3)
  - Estimation habit updates (`RARELY`, `SOMETIMES`, `OFTEN`, Pattern P1)
  - Weekly `PersonalHabit` additions & removals
"""

from __future__ import annotations

import inspect
import re
import time
from typing import Any, Dict, List, Optional, Tuple

from smartschedule.api.chat.thinking_stage import build_post_actions, build_thinking_summary
from smartschedule.core.controller import ScheduleController
from smartschedule.core.estimate_buffer import alphas_for_estimate_habit
from smartschedule.core.models import CircadianEnergyProfile, CommitmentsProfile, PersonalHabit, ScheduleBlock, Task
from smartschedule.core.storage import save_workspace_state
from smartschedule.core.utils import parse_time_to_slot_offset, round_up_to_15
from smartschedule.nlp.clause_condenser import _extract_flexible_duration_min, _extract_time_range, _parse_clock_token
from smartschedule.nlp.parser_controller import _strip_accents

_SLEEP_CUE_RE = re.compile(
    r"\b(?:gio\s+ngu|di\s+ngu|ngu\s+(?:tu|luc|vao|sang|muon|som)|thuc\s+day|day\s+luc|sleep\s+(?:from|schedule|at))\b",
    re.IGNORECASE,
)
_CHRONOTYPE_CUE_RE = re.compile(
    r"\b(?:cu\s+dem|night\s+owl|nguoi\s+day\s+som|early\s+bird|tinh\s+tao\s+nhat|hoc\s+hieu\s+qua\s+nhat|"
    r"tap\s+trung\s+nhat|nhip\s+sinh\s+hoc|chronotype|uoc\s+luong\s+(?:thieu|lo|du)|hay\s+lam\s+lo\s+gio|"
    r"hoc\s+lien\s+(?:1\.?5|2)\s*tieng|chia\s+ngan\s+30|moi\s+ca\s+1\s*tieng|"
    r"lam\s+som\s+dau\s+tuan|chia\s+deu\s+moi\s+ngay|gan\s+han\s+moi\s+lam|"
    r"nghi\s+ngan\s+sau\s+lop|tach\s+sang\s+buoi\s+khac)\b",
    re.IGNORECASE,
)
_HABIT_CUE_RE = re.compile(
    r"\b(?:thoi\s+quen|personal\s+habit|hang\s+tuan|moi\s+tuan|\d+\s*(?:buoi|lan)\s*(?:/|mot)?\s*tuan)\b",
    re.IGNORECASE,
)
_EXCLUSION_RE = re.compile(
    r"\b(?:deadline|han\s*chot|han\s*nop|bai\s*tap|do\s*an|on\s*thi|dot\s*xuat|khan\s*cap|xoa\s+bai|xoa\s+viec)\b",
    re.IGNORECASE,
)
_REMOVE_HABIT_RE = re.compile(
    r"\b(?:xoa|huy|loai\s+bo|go\s+bo|bo\s+thoi\s+quen|bo\s+lich|remove|delete)\b",
    re.IGNORECASE,
)


def _is_remove_habit_prompt(raw_prompt: str, norm_prompt: str) -> bool:
    if _REMOVE_HABIT_RE.search(norm_prompt):
        return True
    return bool(re.search(r"(?:^|\s)bỏ(?:\s|$)", str(raw_prompt or "").lower()))

_WINDOW_MAP_VI: Dict[str, str] = {
    "MORNING": "buổi sáng",
    "AFTERNOON": "buổi chiều",
    "EVENING": "buổi tối",
    "BALANCED": "cân bằng cả ngày",
    "ANYTIME": "linh hoạt trong ngày",
}


def is_profile_or_habit_intent(prompt: str) -> bool:
    """Return True when the prompt mutates sleep schedule, chronotype, estimate habit, or PersonalHabit."""
    norm = _strip_accents(prompt or "").lower().strip()
    if not norm or _EXCLUSION_RE.search(norm):
        return False
    if _SLEEP_CUE_RE.search(norm):
        return True
    if _CHRONOTYPE_CUE_RE.search(norm):
        return True
    if _HABIT_CUE_RE.search(norm) and not re.search(r"\b(?:lop\s+hoc|hoc\s+phan|mon\s+hoc)\b", norm):
        return True
    return False


def _extract_sleep_bounds(norm_text: str) -> Tuple[Optional[str], Optional[str]]:
    # Overnight sleep ranges (e.g. "23:00 đến 06:30") have end < start, so parse explicit range first.
    m_rng = re.search(
        r"(?:\b(?:tu|from|luc)\s+)?"
        r"(\d{1,2})\s*(?:(?::|h|gio)\s*(\d{1,2}|ruoi)?)\s*(am|pm)?\s*(sang|trua|chieu|toi|dem)?"
        r"\s*(?:-|–|—|\bden\b|\btoi\b|\bto\b)\s*"
        r"(\d{1,2})\s*(?:(?::|h|gio)\s*(\d{1,2}|ruoi)?)\s*(am|pm)?\s*(sang|trua|chieu|toi|dem)?\b",
        norm_text,
    )
    if m_rng and re.search(r"[:hg]|am|pm", m_rng.group(0)):
        s_tod = m_rng.group(4)
        s_h_raw = int(m_rng.group(1))
        if not s_tod and not m_rng.group(3) and 7 <= s_h_raw < 12:
            s_tod = "toi"
        s_parsed = _parse_clock_token(m_rng.group(1), m_rng.group(2), m_rng.group(3), s_tod)
        e_parsed = _parse_clock_token(m_rng.group(5), m_rng.group(6), m_rng.group(7), m_rng.group(8))
        if s_parsed and e_parsed:
            return s_parsed, e_parsed

    s_time, e_time = _extract_time_range(norm_text)
    if s_time and e_time:
        return s_time, e_time

    m_sleep = re.search(
        r"\bngu\s+(?:luc\s+|tu\s+)?(\d{1,2})\s*(?::|h|gio)?\s*(\d{1,2}|ruoi)?\s*(am|pm)?\s*(sang|trua|chieu|toi|dem)?",
        norm_text,
    )
    m_wake = re.search(
        r"\b(?:thuc\s+day|day)\s+(?:luc\s+)?(\d{1,2})\s*(?::|h|gio)?\s*(\d{1,2}|ruoi)?\s*(am|pm)?\s*(sang|trua|chieu|toi|dem)?",
        norm_text,
    )
    if m_sleep:
        s_time = _parse_clock_token(m_sleep.group(1), m_sleep.group(2), m_sleep.group(3), m_sleep.group(4) or "toi")
    if m_wake:
        e_time = _parse_clock_token(m_wake.group(1), m_wake.group(2), m_wake.group(3), m_wake.group(4) or "sang")
    return s_time, e_time


def _compute_sleep_minutes(start_hhmm: str, end_hhmm: str) -> int:
    s_slot = parse_time_to_slot_offset(start_hhmm, is_end_or_deadline=False)
    e_slot = parse_time_to_slot_offset(end_hhmm, is_end_or_deadline=False)
    mins = ((e_slot - s_slot) % 96) * 15
    return 24 * 60 if mins == 0 else mins


def _extract_window_from_text(norm_text: str) -> Optional[str]:
    if re.search(r"\b(?:cu\s+dem|night\s+owl|buoi\s+toi|toi\s+muon|evening)\b", norm_text):
        return "EVENING"
    if re.search(r"\b(?:nguoi\s+day\s+som|early\s+bird|buoi\s+sang|sang\s+som|morning)\b", norm_text):
        return "MORNING"
    if re.search(r"\b(?:buoi\s+chieu|chieu|afternoon)\b", norm_text):
        return "AFTERNOON"
    if re.search(r"\b(?:can\s+bang|ca\s+ngay|balanced)\b", norm_text):
        return "BALANCED"
    return None


def _extract_habit_name(raw_prompt: str) -> str:
    clean = str(raw_prompt or "").split("\n")[0].strip()
    clean = re.sub(
        r"^(?:them|thêm|tao|tạo|xoa|xóa|xoá|bo|bỏ|huy|hủy|huỷ|add|remove|delete)?\s*(?:thoi\s+quen|thói\s+quen|personal\s+habit)\s*[:\-]?\s*",
        "",
        clean,
        flags=re.IGNORECASE,
    )
    clean = re.sub(r"\b\d+\s*(?:lần|lan|buổi|buoi)\s*(?:/|một|mot)?\s*(?:tuần|tuan)\b", " ", clean, flags=re.IGNORECASE)
    clean = re.sub(r"\b(?:mỗi|moi)\s*(?:lần|lan|buổi|buoi)\s*\d+\s*(?:phút|phut|p|tiếng|tieng|giờ|gio|h)\b", " ", clean, flags=re.IGNORECASE)
    clean = re.sub(r"\b(?:vào|vao)?\s*(?:buổi|buoi)\s*(?:sáng|sang|chiều|chieu|tối|toi)\b", " ", clean, flags=re.IGNORECASE)
    clean = re.sub(r"\s+", " ", clean).strip(" ,.;:-")
    return clean or "Thói quen cá nhân"


def handle_profile_or_habit_turn(
    prompt: str,
    profile: CommitmentsProfile,
    tasks_raw: List[Dict[str, Any]],
    pinned_raw: List[Dict[str, Any]],
    completed_blocks: Dict[str, Any],
    algorithm: str,
    workspace_id: str,
    auto_save: bool,
) -> Dict[str, Any]:
    """Mutate sleep schedule, focus preference, estimate habit, or personal habits and re-solve."""
    t0 = time.perf_counter()
    norm = _strip_accents(prompt or "").lower().strip()
    updated_profile = profile.model_copy(deep=True)
    changes_vi: List[str] = []
    pattern_rules: List[Dict[str, str]] = []

    if _SLEEP_CUE_RE.search(norm):
        s_time, e_time = _extract_sleep_bounds(norm)
        if not s_time:
            s_time = updated_profile.sleep_schedule.daily_start_time
        if not e_time:
            e_time = updated_profile.sleep_schedule.daily_end_time
        sleep_min = _compute_sleep_minutes(s_time, e_time)
        if sleep_min < 360:
            return {
                "status": "NEEDS_CLARIFICATION",
                "intent": "UPDATE_PROFILE_HABIT",
                "finalized": False,
                "finalized_message_vi": "",
                "reply_vi": (
                    f"Khung ngủ {s_time}–{e_time} ({sleep_min / 60:.1f} tiếng) ngắn hơn mức tối thiểu **6 tiếng/đêm**. "
                    "Bạn chọn khung ngủ khác nhé:"
                ),
                "thinking_summary": None,
                "pending_draft": None,
                "missing_fields": ["safe_sleep_duration"],
                "quick_chips": [
                    {"label": "🌙 Ngủ 23:30 – 06:30 (7h)", "prompt": "Đổi giờ ngủ thành 23:30 đến 06:30"},
                    {"label": "🌙 Ngủ 00:00 – 06:30 (6.5h)", "prompt": "Đổi giờ ngủ thành 00:00 đến 06:30"},
                    {"label": "🌙 Ngủ 23:00 – 06:00 (7h)", "prompt": "Đổi giờ ngủ thành 23:00 đến 06:00"},
                ],
                "mutated_task_id": None,
                "traced_task": None,
                "remaining_estimation": None,
                "edge_case": None,
                "post_actions": build_post_actions(),
                "updated_commitments": updated_profile.model_dump(mode="json"),
                "updated_tasks": tasks_raw,
                "updated_pinned_blocks": pinned_raw,
                "schedule": None,
                "execution_time_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            }
        updated_profile.sleep_schedule.daily_start_time = s_time
        updated_profile.sleep_schedule.daily_end_time = e_time
        changes_vi.append(f"cập nhật giờ ngủ **{s_time} – {e_time}** ({sleep_min / 60:.1f} tiếng)")
        pattern_rules.append(
            {
                "pattern_id": "P6",
                "pattern_name": "Biological Sleep Floor (>= 6h)",
                "causal_link_vi": "Khóa cứng tối thiểu 24 slot ngủ liên tiếp mỗi ngày để bảo vệ sức khỏe",
                "deterministic_rule": "SleepSlots >= 24 (360m) & GridMask[sleep] = LOCKED",
            }
        )

    if _CHRONOTYPE_CUE_RE.search(norm):
        win = _extract_window_from_text(norm)
        if win:
            updated_profile.focus_preference = win
            updated_profile.energy_profile = CircadianEnergyProfile.from_preference(win)
            changes_vi.append(f"đặt khung giờ tỉnh táo nhất sang **{_WINDOW_MAP_VI.get(win, win)}**")
            pattern_rules.append(
                {
                    "pattern_id": "P3",
                    "pattern_name": "Circadian Bio-Sync",
                    "causal_link_vi": "Đồng bộ độ nặng nhận thức L3 vào khung giờ năng lượng E=3",
                    "deterministic_rule": f"CircadianEnergyProfile = {win}; max(E(slot) * L(task))",
                }
            )
        if re.search(r"\b(?:hay\s+uoc\s+luong\s+thieu|hay\s+lam\s+lo|often)\b", norm):
            a_l, a_h = alphas_for_estimate_habit("OFTEN")
            updated_profile.estimate_habit = "OFTEN"
            updated_profile.buffer_mode = "COGNITIVE_LOAD"
            updated_profile.alpha_light = a_l
            updated_profile.alpha_heavy = a_h
            changes_vi.append("đặt thói quen trừ hao thời gian sang **Hay làm lố (`OFTEN`)**")
        elif re.search(r"\b(?:thinh\s+thoang|sometimes)\b", norm):
            a_l, a_h = alphas_for_estimate_habit("SOMETIMES")
            updated_profile.estimate_habit = "SOMETIMES"
            updated_profile.buffer_mode = "COGNITIVE_LOAD"
            updated_profile.alpha_light = a_l
            updated_profile.alpha_heavy = a_h
            changes_vi.append("đặt thói quen trừ hao thời gian sang **Thỉnh thoảng (`SOMETIMES`)**")
        elif re.search(r"\b(?:hiem\s+khi|chinh\s+xac|rarely)\b", norm):
            a_l, a_h = alphas_for_estimate_habit("RARELY")
            updated_profile.estimate_habit = "RARELY"
            updated_profile.buffer_mode = "COGNITIVE_LOAD"
            updated_profile.alpha_light = a_l
            updated_profile.alpha_heavy = a_h
            changes_vi.append("đặt thói quen trừ hao thời gian sang **Hiếm khi (`RARELY`)**")

        if re.search(r"\b(?:hoc\s+lien\s+(?:1\.?5|2)\s*tieng)\b", norm):
            updated_profile.default_work_rhythm = "FLOW"
            changes_vi.append("đặt nhịp mỗi ca sang **Liên mạch 1.5–2 tiếng (`FLOW`)**")
        elif re.search(r"\b(?:chia\s+ngan\s+30)\b", norm):
            updated_profile.default_work_rhythm = "LIGHT"
            changes_vi.append("đặt nhịp mỗi ca sang **Chặng ngắn 30–45 phút (`LIGHT`)**")
        elif re.search(r"\b(?:moi\s+ca\s+1\s*tieng)\b", norm):
            updated_profile.default_work_rhythm = "BALANCED"
            changes_vi.append("đặt nhịp mỗi ca sang **Cân bằng ~1 tiếng (`BALANCED`)**")

        if re.search(r"\b(?:lam\s+som\s+dau\s+tuan)\b", norm):
            updated_profile.pacing_style = "EARLY_FINISH"
            changes_vi.append("đặt tiến độ hạn chót sang **Xong sớm đầu tuần**")
        elif re.search(r"\b(?:chia\s+deu\s+moi\s+ngay)\b", norm):
            updated_profile.pacing_style = "EVEN_SPREAD"
            changes_vi.append("đặt tiến độ hạn chót sang **Chia đều mỗi ngày**")
        elif re.search(r"\b(?:gan\s+han\s+moi\s+lam)\b", norm):
            updated_profile.pacing_style = "DEADLINE_DRIVEN"
            changes_vi.append("đặt tiến độ hạn chót sang **Tăng tốc gần hạn**")

        if re.search(r"\b(?:nghi\s+ngan\s+sau\s+lop)\b", norm):
            updated_profile.recovery_style = "SHORT_BREAK"
            changes_vi.append("đặt nghỉ sau giờ học sang **Nghỉ ngắn rồi học**")
        elif re.search(r"\b(?:tach\s+sang\s+buoi\s+khac)\b", norm):
            updated_profile.recovery_style = "SEPARATE_SESSION"
            changes_vi.append("đặt nghỉ sau giờ học sang **Tách sang buổi khác**")

    if _HABIT_CUE_RE.search(norm) and not changes_vi:
        if _is_remove_habit_prompt(prompt, norm):
            target_name = _strip_accents(_extract_habit_name(prompt)).lower()
            before_cnt = len(updated_profile.personal_habits)
            updated_profile.personal_habits = [
                h
                for h in updated_profile.personal_habits
                if target_name not in _strip_accents(h.name).lower()
                and _strip_accents(h.name).lower() not in target_name
            ]
            removed_cnt = before_cnt - len(updated_profile.personal_habits)
            changes_vi.append(
                f"đã xóa `{removed_cnt}` thói quen khớp **{_extract_habit_name(prompt)}**"
                if removed_cnt > 0
                else "không tìm thấy thói quen khớp để xóa"
            )
        else:
            m_freq = re.search(r"(\d+)\s*(?:lan|buoi)\s*(?:/|mot)?\s*tuan", norm)
            freq = max(1, min(7, int(m_freq.group(1)))) if m_freq else 3
            dur_val, dur_inferred = _extract_flexible_duration_min(norm)
            dur_min = round_up_to_15(dur_val) if (not dur_inferred and dur_val) else 45
            win = _extract_window_from_text(norm) or "ANYTIME"
            if win == "BALANCED":
                win = "ANYTIME"
            h_name = _extract_habit_name(prompt)
            h_id = f"HAB_{int(time.time() * 1000) % 100000}"
            updated_profile.personal_habits.append(
                PersonalHabit(
                    habit_id=h_id,
                    name=h_name,
                    preferred_window=win,
                    frequency_per_week=freq,
                    duration_min=dur_min,
                    cognitive_load=1,
                    category="HABIT",
                )
            )
            changes_vi.append(
                f"thêm thói quen **{h_name}** (`{freq}` buổi/tuần, `{dur_min}` phút/buổi, {_WINDOW_MAP_VI.get(win, win)})"
            )

    if not changes_vi:
        return {
            "status": "NEEDS_CLARIFICATION",
            "intent": "UPDATE_PROFILE_HABIT",
            "finalized": False,
            "finalized_message_vi": "",
            "reply_vi": "Mình chưa rõ bạn muốn đổi **giờ ngủ**, **khung giờ tỉnh táo** hay **thói quen hàng tuần** nào?",
            "thinking_summary": None,
            "pending_draft": None,
            "missing_fields": ["profile_or_habit_detail"],
            "quick_chips": [
                {"label": "🌙 Ngủ 23:30 – 06:30", "prompt": "Đổi giờ ngủ thành 23:30 đến 06:30"},
                {"label": "🦉 Tỉnh táo buổi tối", "prompt": "Mình là cú đêm, tỉnh táo nhất buổi tối"},
                {"label": "🏃 Chạy bộ 3 buổi/tuần", "prompt": "Thêm thói quen chạy bộ 3 lần một tuần mỗi lần 45 phút buổi chiều"},
            ],
            "mutated_task_id": None,
            "traced_task": None,
            "remaining_estimation": None,
            "edge_case": None,
            "post_actions": build_post_actions(),
            "updated_commitments": updated_profile.model_dump(mode="json"),
            "updated_tasks": tasks_raw,
            "updated_pinned_blocks": pinned_raw,
            "schedule": None,
            "execution_time_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        }

    task_models = [Task.model_validate(t) for t in tasks_raw]
    pinned_models = [ScheduleBlock.model_validate(pb) for pb in pinned_raw]
    eff_algo = algorithm if algorithm in ScheduleController.SOLVER_REGISTRY else "SCORED_GREEDY"
    out, _, escalated = ScheduleController.solve_adaptive(
        profile=updated_profile,
        tasks=task_models,
        algorithm=eff_algo,
        pinned_blocks=pinned_models,
    )
    insights = ScheduleController.compute_schedule_insights(updated_profile, out)
    sched_dict = out.model_dump()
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
        "peak_match_rate_pct": insights.get("peak_match_rate_pct", 100.0),
        "deep_peak_match_pct": insights.get("deep_peak_match_pct", 100.0),
        "avg_energy_level": insights.get("avg_energy_level", 0.0),
    }

    comm_dict = updated_profile.model_dump(mode="json")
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

    exec_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    summary_kwargs: Dict[str, Any] = {
        "intent": "UPDATE_PROFILE_HABIT",
        "context_note_vi": f"Cập nhật hồ sơ sinh hoạt cá nhân: {', '.join(changes_vi)}.",
        "chosen_solver": eff_algo,
        "escalated_from_greedy": escalated,
        "exec_ms": exec_ms,
        "peak_match_pct": float(insights.get("peak_match_rate_pct", 100.0)),
        "tasks_placed": int(out.summary.tasks_placed),
        "tasks_total": int(out.summary.total_tasks_requested),
    }
    if "pattern_rules" in inspect.signature(build_thinking_summary).parameters:
        summary_kwargs["pattern_rules"] = pattern_rules

    thinking = build_thinking_summary(**summary_kwargs)
    if pattern_rules and not thinking.get("pattern_rules"):
        thinking["pattern_rules"] = pattern_rules

    return {
        "status": "APPLIED",
        "intent": "UPDATE_PROFILE_HABIT",
        "finalized": True,
        "finalized_message_vi": "Đã cập nhật lịch trình.",
        "reply_vi": f"Đã {', '.join(changes_vi)}.",
        "thinking_summary": thinking,
        "pending_draft": None,
        "missing_fields": [],
        "quick_chips": [],
        "mutated_task_id": None,
        "traced_task": None,
        "remaining_estimation": None,
        "edge_case": None,
        "post_actions": build_post_actions(),
        "updated_commitments": comm_dict,
        "updated_tasks": tasks_raw,
        "updated_pinned_blocks": pinned_raw,
        "schedule": sched_dict,
        "execution_time_ms": exec_ms,
    }
