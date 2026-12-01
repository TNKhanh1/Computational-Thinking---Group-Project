"""
AI-Assisted Quick Add Task Option Suggester (`smartschedule.nlp.task_suggester`).

Generates 3 tailored Vietnamese task configuration options whenever a user leaves
task title, duration, or deadline blank (or requests AI suggestions) in the
Quick Add Task modal:
  - Uses Gemini structured JSON output when GEMINI_API_KEY is configured and active.
  - Seamlessly falls back to accent-insensitive keyword heuristics combined with
    actual free-slot capacity computed on `TimeGridManager`.
  - Heavy SDK imports (`google.genai`) are strictly lazy-loaded inside functions.
"""

from __future__ import annotations

import os
import re
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple

from pydantic import BaseModel, Field

from smartschedule.core.grid_manager import TimeGridManager
from smartschedule.core.models import CommitmentsProfile, SleepSchedule
from smartschedule.core.utils import (
    SLOTS_PER_DAY,
    VN_TZ,
    day_time_to_slot,
    parse_iso_datetime,
    round_up_to_15,
)

_WEEKDAY_FULL_VI = (
    "Thứ Hai",
    "Thứ Ba",
    "Thứ Tư",
    "Thứ Năm",
    "Thứ Sáu",
    "Thứ Bảy",
    "Chủ Nhật",
)
_VALID_CATEGORIES = ("EXAM", "PROJECT", "ASSIGNMENT", "LAB", "READING", "HABIT")
_VALID_WINDOWS = ("MORNING", "AFTERNOON", "EVENING", "ANYTIME")
_WINDOW_LABEL_VI = {
    "MORNING": "buổi sáng",
    "AFTERNOON": "buổi chiều",
    "EVENING": "buổi tối",
    "ANYTIME": "linh hoạt trong ngày",
}


class TaskSessionPart(BaseModel):
    """Single session sub-task when a long task is split across multiple sessions."""

    title: str
    duration_min: int = Field(default=60, ge=15, le=240)
    deadline_date: Optional[str] = Field(default=None, description="YYYY-MM-DD or null")
    deadline_time: Optional[str] = Field(default=None, description="HH:MM (24h) or null")
    preferred_window: Literal["MORNING", "AFTERNOON", "EVENING", "ANYTIME"] = "ANYTIME"


class TaskOptionSuggestion(BaseModel):
    """Single AI-generated preset option for Quick Add Task."""

    id: str = Field(default="opt_1")
    label: str = Field(description="Short Vietnamese badge/title for this option")
    title: str = Field(description="Clean task title in Vietnamese")
    duration_min: int = Field(default=60, ge=15, le=720)
    deadline_date: Optional[str] = Field(default=None, description="YYYY-MM-DD or null for flexible")
    deadline_time: Optional[str] = Field(default=None, description="HH:MM (24h) or null")
    deadline_label_vi: str = Field(default="Linh hoạt (không hạn cứng)")
    priority: int = Field(default=3, ge=1, le=5)
    category: Literal["EXAM", "PROJECT", "ASSIGNMENT", "LAB", "READING", "HABIT"] = "ASSIGNMENT"
    cognitive_load: int = Field(default=2, ge=1, le=3)
    is_splittable: bool = True
    preferred_window: Literal["MORNING", "AFTERNOON", "EVENING", "ANYTIME"] = "ANYTIME"
    session_parts: List[TaskSessionPart] = Field(
        default_factory=list,
        description="Optional multi-session decomposition when duration_min >= 150 (sums to duration_min).",
    )
    reason_vi: str = Field(default="", description="1 concise Vietnamese sentence explaining the recommendation")


class LLMTaskOptionsPayload(BaseModel):
    """Structured Gemini response wrapper containing 3 task options."""

    options: List[TaskOptionSuggestion] = Field(default_factory=list)


def _strip_accents(text: str) -> str:
    normalized = unicodedata.normalize("NFD", str(text or ""))
    no_marks = "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")
    return no_marks.replace("đ", "d").replace("Đ", "D").lower().strip()


def _clamp_duration_15(minutes: Optional[int], default: int = 60) -> int:
    try:
        val = int(minutes) if minutes is not None else default
    except (TypeError, ValueError):
        val = default
    val = max(15, min(720, val))
    return max(15, round_up_to_15(val))


def _build_session_parts(
    title: str,
    total_dur: int,
    days: List[Dict[str, Any]],
    deadline_date: Optional[str],
    deadline_time: Optional[str],
    preferred_window: str = "ANYTIME",
) -> List[TaskSessionPart]:
    """Decompose long tasks (`>= 150m`) into balanced 45-90m multi-session tasks across free days."""
    dur = _clamp_duration_15(total_dur)
    total_q = max(2, dur // 15)
    if dur < 150 or total_q < 4:
        return []
    k = min(6, max(2, round(total_q / 4.0)))
    if dur >= 180 and k < 3:
        k = min(total_q // 2, 3)
    k = max(2, min(k, total_q // 2))
    base_s, rem_s = divmod(total_q, k)
    part_mins = [(base_s + (1 if idx < rem_s else 0)) * 15 for idx in range(k)]

    eligible_days = [
        d for d in (days or [])
        if (not deadline_date or str(d.get("date_iso") or "") <= str(deadline_date))
        and int(d.get("free_min") or 0) >= 30
    ]
    if not eligible_days:
        eligible_days = [
            d for d in (days or [])
            if not deadline_date or str(d.get("date_iso") or "") <= str(deadline_date)
        ] or list(days or [])

    clean_t = str(title or "Công việc").strip()[:72]
    parts: List[TaskSessionPart] = []
    for idx, p_min in enumerate(part_mins):
        if eligible_days:
            day_idx = min(len(eligible_days) - 1, (idx * len(eligible_days)) // k)
            day_obj = eligible_days[day_idx]
            d_iso = day_obj["date_iso"] if (deadline_date or eligible_days) else deadline_date
            t_hhmm = (
                (deadline_time or "23:59")
                if (deadline_date and d_iso == deadline_date)
                else str(day_obj.get("suggested_time") or "23:59")
            )
            win = (
                str(day_obj.get("best_window") or preferred_window or "ANYTIME")
                if preferred_window == "ANYTIME"
                else preferred_window
            )
        else:
            d_iso = deadline_date
            t_hhmm = deadline_time
            win = preferred_window
        if win not in _VALID_WINDOWS:
            win = "ANYTIME"
        parts.append(
            TaskSessionPart(
                title=f"{clean_t} (Buổi {idx + 1}/{k})",
                duration_min=p_min,
                deadline_date=d_iso if deadline_date is not None else None,
                deadline_time=t_hhmm if deadline_date is not None else None,
                preferred_window=win,  # type: ignore[arg-type]
            )
        )
    return parts


def _format_deadline_label_vi(date_iso: Optional[str], time_hhmm: Optional[str]) -> str:
    if not date_iso:
        return "Linh hoạt (không hạn cứng)"
    try:
        dt = datetime.strptime(date_iso, "%Y-%m-%d")
        wd = _WEEKDAY_FULL_VI[dt.weekday()]
        ddmm = dt.strftime("%d/%m")
        t_clean = time_hhmm or "23:59"
        return f"{wd} ({ddmm}) · {t_clean}"
    except ValueError:
        return f"{date_iso} · {time_hhmm or '23:59'}"


def _build_profile_from_payload(payload: Dict[str, Any]) -> CommitmentsProfile:
    comm_raw = payload.get("commitments")
    if isinstance(comm_raw, dict) and comm_raw:
        try:
            return CommitmentsProfile.model_validate(comm_raw)
        except Exception:
            pass
    now_dt = datetime.now(VN_TZ)
    monday_dt = (now_dt - timedelta(days=now_dt.weekday())).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return CommitmentsProfile(
        student_id="STUDENT_01",
        planning_week_start=monday_dt.isoformat(),
        now=now_dt.replace(second=0, microsecond=0).isoformat(),
        sleep_schedule=SleepSchedule(),
        fixed_events=[],
    )


def _resolve_week_and_now(profile: CommitmentsProfile) -> Tuple[datetime, datetime]:
    try:
        ws_dt = parse_iso_datetime(profile.planning_week_start)
    except Exception:
        base = datetime.now(VN_TZ)
        ws_dt = (base - timedelta(days=base.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)

    now_dt: Optional[datetime] = None
    if profile.now:
        try:
            now_dt = parse_iso_datetime(profile.now)
        except Exception:
            m = re.match(r"^(Next\s+)?([A-Za-z]+)\s+(\d{1,2}):(\d{2})$", str(profile.now).strip(), re.I)
            if m:
                try:
                    slot = day_time_to_slot(f"{m.group(1) or ''}{m.group(2)}", f"{m.group(3)}:{m.group(4)}")
                    now_dt = ws_dt + timedelta(minutes=slot * 15)
                except Exception:
                    now_dt = None
    if now_dt is None:
        now_dt = datetime.now(VN_TZ)
    return ws_dt, now_dt


def _compute_upcoming_free_days(
    profile: CommitmentsProfile,
    current_schedule: Optional[Dict[str, Any]] = None,
    pinned_blocks: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[List[Dict[str, Any]], datetime, datetime, str]:
    horizon_days = max(7, min(14, int(profile.horizon_days or 7)))
    total_slots = horizon_days * SLOTS_PER_DAY
    grid = TimeGridManager(total_slots=total_slots)
    grid.initialize_from_profile(profile)

    if isinstance(pinned_blocks, list):
        for pin in pinned_blocks:
            if not isinstance(pin, dict):
                continue
            try:
                ps = max(0, int(pin.get("start_slot", 0)))
                pe = min(total_slots, int(pin.get("end_slot", 0)))
            except (TypeError, ValueError):
                continue
            for idx in range(ps, pe):
                if grid.grid[idx] == grid.STATE_FREE:
                    grid.grid[idx] = f"{grid.STATE_BLOCK}:PINNED"

    blocks = current_schedule.get("blocks") if isinstance(current_schedule, dict) else None
    if isinstance(blocks, list):
        for blk in blocks:
            if not isinstance(blk, dict):
                continue
            try:
                s_slot = max(0, int(blk.get("start_slot", 0)))
                e_slot = min(total_slots, int(blk.get("end_slot", 0)))
            except (TypeError, ValueError):
                continue
            for idx in range(s_slot, e_slot):
                if grid.grid[idx] == grid.STATE_FREE:
                    grid.grid[idx] = f"{grid.STATE_BLOCK}:EXISTING"

    ws_dt, now_dt = _resolve_week_and_now(profile)
    now_slot = max(0, min(total_slots - 1, int((now_dt - ws_dt).total_seconds() // 900)))
    today_idx = max(0, min(horizon_days - 1, now_slot // SLOTS_PER_DAY))

    focus_pref = str(profile.focus_preference or "BALANCED").upper()
    pref_window_map = {
        "MORNING": "MORNING",
        "AFTERNOON": "AFTERNOON",
        "EVENING": "EVENING",
        "BALANCED": "MORNING",
    }
    preferred_default = pref_window_map.get(focus_pref, "MORNING")

    days: List[Dict[str, Any]] = []
    for d in range(today_idx, horizon_days):
        day_dt = ws_dt + timedelta(days=d)
        day_start = d * SLOTS_PER_DAY
        day_end = (d + 1) * SLOTS_PER_DAY
        scan_start = max(day_start, now_slot + 1 if d == today_idx else day_start)
        free_min = 0
        win_free = {"MORNING": 0, "AFTERNOON": 0, "EVENING": 0}
        for s in range(scan_start, day_end):
            if grid.grid[s] == grid.STATE_FREE:
                free_min += 15
                hour = (s % SLOTS_PER_DAY) // 4
                if 6 <= hour < 12:
                    win_free["MORNING"] += 15
                elif 12 <= hour < 18:
                    win_free["AFTERNOON"] += 15
                elif 18 <= hour < 24:
                    win_free["EVENING"] += 15

        best_win = preferred_default
        best_win_min = -1
        for win_key in (preferred_default, "MORNING", "AFTERNOON", "EVENING"):
            if win_free.get(win_key, 0) > best_win_min:
                best_win_min = win_free.get(win_key, 0)
                best_win = win_key
        if best_win_min <= 0:
            best_win = "ANYTIME"

        is_viable_today = True
        suggested_time = "21:00"
        if d == today_idx:
            cand_21 = day_dt.replace(hour=21, minute=0, second=0, microsecond=0)
            cand_2359 = day_dt.replace(hour=23, minute=59, second=0, microsecond=0)
            if cand_21 > now_dt + timedelta(minutes=45):
                suggested_time = "21:00"
            elif cand_2359 > now_dt + timedelta(minutes=30):
                suggested_time = "23:59"
            else:
                is_viable_today = False

        if not is_viable_today or free_min < 15:
            continue

        days.append(
            {
                "day_idx": d,
                "date_iso": day_dt.strftime("%Y-%m-%d"),
                "ddmm": day_dt.strftime("%d/%m"),
                "weekday_full_vi": _WEEKDAY_FULL_VI[day_dt.weekday()],
                "free_min": free_min,
                "win_free": win_free,
                "best_window": best_win,
                "suggested_time": suggested_time,
            }
        )

    if not days:
        fallback_dt = max(now_dt + timedelta(days=1), ws_dt + timedelta(days=min(horizon_days - 1, today_idx + 1)))
        days.append(
            {
                "day_idx": min(horizon_days - 1, today_idx + 1),
                "date_iso": fallback_dt.strftime("%Y-%m-%d"),
                "ddmm": fallback_dt.strftime("%d/%m"),
                "weekday_full_vi": _WEEKDAY_FULL_VI[fallback_dt.weekday()],
                "free_min": 120,
                "win_free": {"MORNING": 60, "AFTERNOON": 60, "EVENING": 0},
                "best_window": preferred_default,
                "suggested_time": "21:00",
            }
        )

    top_days = sorted(days, key=lambda x: x["free_min"], reverse=True)[:2]
    top_desc = ", ".join(
        f"{item['weekday_full_vi']} ({item['ddmm']}) trống {item['free_min'] / 60:.1f}h"
        for item in top_days
    )
    schedule_context_vi = f"Lịch trống sắp tới: {top_desc}."
    return days, ws_dt, now_dt, schedule_context_vi


def _classify_task_heuristic(title: str) -> Dict[str, Any]:
    norm = _strip_accents(title)
    if any(kw in norm for kw in ("thi", "kiem tra", "quiz", "giua ky", "cuoi ky", "midterm", "final", "on tap")):
        return {
            "category": "EXAM",
            "priority": 5,
            "cognitive_load": 3,
            "durations": [60, 120, 180],
            "desc": "môn thi/kiểm tra cần tập trung sâu",
        }
    if any(kw in norm for kw in ("do an", "project", "bao cao", "report", "slide", "thuyet trinh", "tieu luan", "essay")):
        return {
            "category": "PROJECT",
            "priority": 4,
            "cognitive_load": 3,
            "durations": [90, 150, 210],
            "desc": "đầu việc dự án nên chia phiên rõ ràng",
        }
    if any(kw in norm for kw in ("lab", "code", "lap trinh", "debug", "thuc hanh", "demo", "implement")):
        return {
            "category": "LAB",
            "priority": 4,
            "cognitive_load": 3,
            "durations": [60, 90, 150],
            "desc": "bài thực hành/lập trình cần mạch tập trung liền",
        }
    if any(kw in norm for kw in ("doc", "reading", "tai lieu", "tom tat", "ghi chu", "sach", "paper")):
        return {
            "category": "READING",
            "priority": 2,
            "cognitive_load": 2,
            "durations": [30, 60, 90],
            "desc": "việc đọc hiểu vừa sức",
        }
    if any(kw in norm for kw in ("tap", "gym", "chay bo", "the duc", "tieng anh", "tu vung", "thien", "habit")):
        return {
            "category": "HABIT",
            "priority": 2,
            "cognitive_load": 1,
            "durations": [30, 45, 60],
            "desc": "thói quen đều đặn nhẹ nhàng",
        }
    return {
        "category": "ASSIGNMENT",
        "priority": 3,
        "cognitive_load": 2,
        "durations": [45, 90, 120],
        "desc": "bài tập thông thường",
    }


def _pick_day_slots(days: List[Dict[str, Any]], min_free_min: int) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    viable = [d for d in days if d["free_min"] >= min_free_min] or days
    early_day = viable[0]
    roomiest_day = max(viable[: min(len(viable), 5)], key=lambda d: d["free_min"])
    later_candidates = [d for d in viable if d["day_idx"] >= early_day["day_idx"] + 2]
    balanced_day = later_candidates[0] if later_candidates else (viable[min(1, len(viable) - 1)])
    if roomiest_day["date_iso"] == early_day["date_iso"] and len(viable) > 1:
        roomiest_day = viable[-1]
    return early_day, balanced_day, roomiest_day


def _build_heuristic_options(
    *,
    title: str,
    duration_min: Optional[int],
    deadline_date: Optional[str],
    deadline_time: Optional[str],
    days: List[Dict[str, Any]],
) -> List[TaskOptionSuggestion]:
    clean_title = str(title or "").strip()
    has_title = bool(clean_title)
    has_dur = duration_min is not None
    has_dl = bool(deadline_date)

    info = _classify_task_heuristic(clean_title)
    durs = info["durations"]
    cat = info["category"]
    base_load = info["cognitive_load"]
    base_prio = info["priority"]
    dl_time_user = deadline_time or "23:59"

    early_day, balanced_day, roomiest_day = _pick_day_slots(days, duration_min or durs[0])

    # Case 1: Title is blank -> suggest 3 realistic student tasks
    if not has_title:
        sample_specs = [
            (
                "Ôn tập & hệ thống kiến thức tuần",
                "EXAM",
                3,
                4,
                _clamp_duration_15(duration_min, 90),
                balanced_day,
                "Ôn tập trọng tâm giúp củng cố kiến thức sớm và tránh dồn cuối tuần.",
            ),
            (
                "Hoàn thành bài tập / Lab môn học",
                "LAB",
                3,
                4,
                _clamp_duration_15(duration_min, 60),
                early_day,
                "Phù hợp xử lý gọn trong khoảng trống gần nhất của bạn.",
            ),
            (
                "Đọc tài liệu & ghi chú chuẩn bị bài mới",
                "READING",
                2,
                2,
                _clamp_duration_15(duration_min, 45),
                roomiest_day,
                "Nhịp nhẹ nhàng, linh hoạt chen vào ngày còn nhiều thời gian rảnh.",
            ),
        ]
        out: List[TaskOptionSuggestion] = []
        for idx, (s_title, s_cat, s_load, s_prio, s_dur, s_day, s_reason) in enumerate(sample_specs, start=1):
            use_dl_date = deadline_date if has_dl else (None if idx == 3 else s_day["date_iso"])
            use_dl_time = dl_time_user if has_dl else (None if idx == 3 else s_day["suggested_time"])
            out.append(
                TaskOptionSuggestion(
                    id=f"opt_{idx}",
                    label=f"Gợi ý {idx}",
                    title=s_title,
                    duration_min=s_dur,
                    deadline_date=use_dl_date,
                    deadline_time=use_dl_time,
                    deadline_label_vi=_format_deadline_label_vi(use_dl_date, use_dl_time),
                    priority=s_prio,
                    category=s_cat,  # type: ignore[arg-type]
                    cognitive_load=s_load,
                    is_splittable=s_dur >= 90,
                    preferred_window=s_day["best_window"],  # type: ignore[arg-type]
                    reason_vi=f"{s_reason} ({s_day['weekday_full_vi']} trống {s_day['free_min'] / 60:.1f}h).",
                )
            )
        return out

    # Case 2: Title + Duration given, Deadline missing
    if has_dur and not has_dl:
        fixed_dur = _clamp_duration_15(duration_min)
        return [
            TaskOptionSuggestion(
                id="opt_1",
                label="Xong sớm",
                title=clean_title,
                duration_min=fixed_dur,
                deadline_date=early_day["date_iso"],
                deadline_time=early_day["suggested_time"],
                deadline_label_vi=_format_deadline_label_vi(early_day["date_iso"], early_day["suggested_time"]),
                priority=min(5, base_prio + 1),
                category=cat,  # type: ignore[arg-type]
                cognitive_load=base_load,
                is_splittable=fixed_dur >= 90,
                preferred_window=early_day["best_window"],  # type: ignore[arg-type]
                reason_vi=(
                    f"Chốt sớm trước {early_day['weekday_full_vi']} ({early_day['ddmm']}) — "
                    f"hôm đó còn trống {early_day['free_min'] / 60:.1f}h, hợp {_WINDOW_LABEL_VI[early_day['best_window']]}."
                ),
            ),
            TaskOptionSuggestion(
                id="opt_2",
                label="Cân bằng",
                title=clean_title,
                duration_min=fixed_dur,
                deadline_date=roomiest_day["date_iso"],
                deadline_time=roomiest_day["suggested_time"],
                deadline_label_vi=_format_deadline_label_vi(roomiest_day["date_iso"], roomiest_day["suggested_time"]),
                priority=base_prio,
                category=cat,  # type: ignore[arg-type]
                cognitive_load=base_load,
                is_splittable=fixed_dur >= 90,
                preferred_window=roomiest_day["best_window"],  # type: ignore[arg-type]
                session_parts=(
                    _build_session_parts(
                        clean_title,
                        fixed_dur,
                        days,
                        roomiest_day["date_iso"],
                        roomiest_day["suggested_time"],
                        roomiest_day["best_window"],
                    )
                    if fixed_dur >= 150
                    else []
                ),
                reason_vi=(
                    f"Đặt hạn vào {roomiest_day['weekday_full_vi']} ({roomiest_day['ddmm']}) "
                    f"với quỹ trống {roomiest_day['free_min'] / 60:.1f}h để xếp vào giờ tỉnh táo."
                ),
            ),
            TaskOptionSuggestion(
                id="opt_3",
                label="Linh hoạt",
                title=clean_title,
                duration_min=fixed_dur,
                deadline_date=None,
                deadline_time=None,
                deadline_label_vi="Linh hoạt (không hạn cứng)",
                priority=max(1, base_prio - 1),
                category=cat,  # type: ignore[arg-type]
                cognitive_load=base_load,
                is_splittable=fixed_dur >= 90,
                preferred_window="ANYTIME",
                session_parts=(
                    _build_session_parts(clean_title, fixed_dur, days, None, None, "ANYTIME")
                    if fixed_dur >= 150
                    else []
                ),
                reason_vi=f"Không ép hạn cứng, để bộ xếp lịch tự chen {fixed_dur}p vào các khe rảnh nhất.",
            ),
        ]

    # Case 3: Title + Deadline given, Duration missing
    if not has_dur and has_dl:
        dl_label = _format_deadline_label_vi(deadline_date, dl_time_user)
        matched_day = next((d for d in days if d["date_iso"] == deadline_date), early_day)
        presets = [
            ("Nhanh gọn", durs[0], max(1, base_load - 1), "Làm nhanh phần cốt lõi trong 1 phiên gọn trước hạn."),
            ("Tiêu chuẩn", durs[1], base_load, f"Thời lượng cân đối cho {info['desc']}, đủ để làm chỉn chu."),
            ("Chuyên sâu", durs[2], 3, "Dành thêm thời gian rà soát kỹ và tự động chia phiên nếu cần."),
        ]
        return [
            TaskOptionSuggestion(
                id=f"opt_{idx}",
                label=lbl,
                title=clean_title,
                duration_min=dur,
                deadline_date=deadline_date,
                deadline_time=dl_time_user,
                deadline_label_vi=dl_label,
                priority=base_prio,
                category=cat,  # type: ignore[arg-type]
                cognitive_load=load,
                is_splittable=dur >= 90,
                preferred_window=matched_day["best_window"],  # type: ignore[arg-type]
                session_parts=(
                    _build_session_parts(clean_title, dur, days, deadline_date, dl_time_user, matched_day["best_window"])
                    if dur >= 150
                    else []
                ),
                reason_vi=f"{reason} (ưu tiên {_WINDOW_LABEL_VI[matched_day['best_window']]}).",
            )
            for idx, (lbl, dur, load, reason) in enumerate(presets, start=1)
        ]

    # Case 4: Title given, BOTH Duration and Deadline missing
    if not has_dur and not has_dl:
        return [
            TaskOptionSuggestion(
                id="opt_1",
                label="Nhanh gọn · Xong sớm",
                title=clean_title,
                duration_min=durs[0],
                deadline_date=early_day["date_iso"],
                deadline_time=early_day["suggested_time"],
                deadline_label_vi=_format_deadline_label_vi(early_day["date_iso"], early_day["suggested_time"]),
                priority=min(5, base_prio + 1),
                category=cat,  # type: ignore[arg-type]
                cognitive_load=base_load,
                is_splittable=durs[0] >= 90,
                preferred_window=early_day["best_window"],  # type: ignore[arg-type]
                reason_vi=(
                    f"Xử lý nhanh {durs[0]}p và chốt trước {early_day['weekday_full_vi']} "
                    f"({early_day['free_min'] / 60:.1f}h trống)."
                ),
            ),
            TaskOptionSuggestion(
                id="opt_2",
                label="Tiêu chuẩn · Cân bằng",
                title=clean_title,
                duration_min=durs[1],
                deadline_date=roomiest_day["date_iso"],
                deadline_time=roomiest_day["suggested_time"],
                deadline_label_vi=_format_deadline_label_vi(roomiest_day["date_iso"], roomiest_day["suggested_time"]),
                priority=base_prio,
                category=cat,  # type: ignore[arg-type]
                cognitive_load=base_load,
                is_splittable=durs[1] >= 90,
                preferred_window=roomiest_day["best_window"],  # type: ignore[arg-type]
                session_parts=(
                    _build_session_parts(
                        clean_title,
                        durs[1],
                        days,
                        roomiest_day["date_iso"],
                        roomiest_day["suggested_time"],
                        roomiest_day["best_window"],
                    )
                    if durs[1] >= 150
                    else []
                ),
                reason_vi=(
                    f"Khối lượng vừa tay {durs[1]}p, hợp với {info['desc']} vào {roomiest_day['weekday_full_vi']}."
                ),
            ),
            TaskOptionSuggestion(
                id="opt_3",
                label="Chuyên sâu · Thong thả",
                title=clean_title,
                duration_min=durs[2],
                deadline_date=None,
                deadline_time=None,
                deadline_label_vi="Linh hoạt (không hạn cứng)",
                priority=max(2, base_prio - 1),
                category=cat,  # type: ignore[arg-type]
                cognitive_load=3,
                is_splittable=True,
                preferred_window="ANYTIME",
                session_parts=(
                    _build_session_parts(clean_title, durs[2], days, None, None, "ANYTIME")
                    if durs[2] >= 150
                    else []
                ),
                reason_vi=f"Đầu tư sâu {durs[2]}p và chia nhỏ thành các phiên dễ thở khi lịch còn trống.",
            ),
        ]

    # Case 5: All 3 fields present -> suggest 3 execution/pacing variants (including multi-session split when long)
    fixed_dur = _clamp_duration_15(duration_min)
    matched_day = next((d for d in days if d["date_iso"] == deadline_date), early_day)
    earlier_day = next((d for d in days if d["date_iso"] < str(deadline_date)), None)
    buffer_dur = _clamp_duration_15(fixed_dur + 30)
    compact_dur = _clamp_duration_15(max(30, fixed_dur - 15))
    long_parts = _build_session_parts(clean_title, fixed_dur, days, deadline_date, dl_time_user, "ANYTIME")
    return [
        TaskOptionSuggestion(
            id="opt_1",
            label="Đúng thông số · Giờ vàng",
            title=clean_title,
            duration_min=fixed_dur,
            deadline_date=deadline_date,
            deadline_time=dl_time_user,
            deadline_label_vi=_format_deadline_label_vi(deadline_date, dl_time_user),
            priority=base_prio,
            category=cat,  # type: ignore[arg-type]
            cognitive_load=base_load,
            is_splittable=fixed_dur >= 90,
            preferred_window=matched_day["best_window"],  # type: ignore[arg-type]
            reason_vi=f"Giữ nguyên thông số bạn nhập và ưu tiên xếp vào {_WINDOW_LABEL_VI[matched_day['best_window']]}.",
        ),
        TaskOptionSuggestion(
            id="opt_2",
            label=(f"Tách {len(long_parts)} buổi nối tiếp" if len(long_parts) >= 2 else "Dư thời gian + Chia phiên"),
            title=clean_title,
            duration_min=(fixed_dur if len(long_parts) >= 2 else buffer_dur),
            deadline_date=deadline_date,
            deadline_time=dl_time_user,
            deadline_label_vi=_format_deadline_label_vi(deadline_date, dl_time_user),
            priority=base_prio,
            category=cat,  # type: ignore[arg-type]
            cognitive_load=base_load,
            is_splittable=True,
            preferred_window="ANYTIME",
            session_parts=long_parts,
            reason_vi=(
                f"Tách {fixed_dur}p thành {len(long_parts)} buổi riêng ({long_parts[0].duration_min}p/buổi) rải đều theo lịch trống."
                if len(long_parts) >= 2
                else f"Tăng nhẹ lên {buffer_dur}p và cho phép chia nhỏ để tránh bị lố giờ sát hạn."
            ),
        ),
        TaskOptionSuggestion(
            id="opt_3",
            label="Gọn & Xong sớm hơn",
            title=clean_title,
            duration_min=compact_dur,
            deadline_date=earlier_day["date_iso"] if earlier_day else deadline_date,
            deadline_time=earlier_day["suggested_time"] if earlier_day else dl_time_user,
            deadline_label_vi=_format_deadline_label_vi(
                earlier_day["date_iso"] if earlier_day else deadline_date,
                earlier_day["suggested_time"] if earlier_day else dl_time_user,
            ),
            priority=min(5, base_prio + 1),
            category=cat,  # type: ignore[arg-type]
            cognitive_load=base_load,
            is_splittable=compact_dur >= 90,
            preferred_window=early_day["best_window"],  # type: ignore[arg-type]
            session_parts=(
                _build_session_parts(
                    clean_title,
                    compact_dur,
                    days,
                    earlier_day["date_iso"] if earlier_day else deadline_date,
                    earlier_day["suggested_time"] if earlier_day else dl_time_user,
                    early_day["best_window"],
                )
                if compact_dur >= 180
                else []
            ),
            reason_vi=(
                f"Đẩy xong trước hạn 1 nhịp ({earlier_day['weekday_full_vi']} {earlier_day['ddmm']}) để giữ khoảng đệm an toàn."
                if earlier_day
                else f"Rút gọn còn {compact_dur}p để chốt nhanh trong một mạch tập trung."
            ),
        ),
    ]


def _has_configured_gemini_key(api_key_override: Optional[str]) -> bool:
    if str(api_key_override or "").strip():
        return True
    if str(os.getenv("GEMINI_API_KEY") or "").strip():
        return True
    repo_root = Path(__file__).resolve().parent.parent.parent
    for env_path in (repo_root / "environments" / ".env", repo_root / ".env"):
        if env_path.is_file():
            try:
                content = env_path.read_text(encoding="utf-8", errors="ignore")
                if re.search(r"^\s*GEMINI_API_KEY\s*=\s*\S+", content, flags=re.M):
                    return True
            except OSError:
                pass
    return False


def _sanitize_gemini_options(
    raw_options: List[TaskOptionSuggestion],
    *,
    user_title: str,
    user_duration: Optional[int],
    user_deadline_date: Optional[str],
    user_deadline_time: Optional[str],
    days: List[Dict[str, Any]],
    now_dt: datetime,
    fallback_options: List[TaskOptionSuggestion],
) -> List[TaskOptionSuggestion]:
    valid_dates = {d["date_iso"] for d in days}
    min_future_dt = now_dt + timedelta(minutes=20)
    horizon_end_iso = days[-1]["date_iso"]
    horizon_start_iso = days[0]["date_iso"]

    sanitized: List[TaskOptionSuggestion] = []
    for idx, item in enumerate(raw_options[:3]):
        fb = fallback_options[min(idx, len(fallback_options) - 1)]
        final_title = user_title or (str(item.title or "").strip() or fb.title)
        final_dur = _clamp_duration_15(user_duration if user_duration is not None else item.duration_min, fb.duration_min)

        if user_deadline_date:
            final_dl_date: Optional[str] = user_deadline_date
            final_dl_time: Optional[str] = user_deadline_time or "23:59"
        else:
            cand_date = str(item.deadline_date or "").strip() or None
            cand_time = str(item.deadline_time or "").strip() or None
            if cand_date:
                if cand_date not in valid_dates and not (horizon_start_iso <= cand_date <= horizon_end_iso):
                    cand_date = fb.deadline_date
                    cand_time = fb.deadline_time
                else:
                    t_str = cand_time if re.match(r"^\d{2}:\d{2}$", str(cand_time or "")) else "21:00"
                    try:
                        cand_dt = datetime.strptime(f"{cand_date} {t_str}", "%Y-%m-%d %H:%M").replace(tzinfo=VN_TZ)
                        # Upper bound of real free minutes (TimeGridManager: sleep, meals, classes, pins,
                        # existing blocks already excluded) from now until the end of the deadline day.
                        free_until = sum(int(d.get("free_min") or 0) for d in days if str(d["date_iso"]) <= cand_date)
                        if cand_dt <= min_future_dt or free_until < final_dur:
                            # AI deadline is in the past or leaves no room for the task -> deterministic option
                            cand_date = fb.deadline_date
                            cand_time = fb.deadline_time
                        else:
                            cand_time = t_str
                    except ValueError:
                        cand_date = fb.deadline_date
                        cand_time = fb.deadline_time
            else:
                cand_time = None
            final_dl_date = cand_date
            final_dl_time = cand_time

        final_cat = item.category if item.category in _VALID_CATEGORIES else fb.category
        final_win = item.preferred_window if item.preferred_window in _VALID_WINDOWS else fb.preferred_window
        final_prio = max(1, min(5, int(item.priority or fb.priority)))
        final_load = max(1, min(3, int(item.cognitive_load or fb.cognitive_load)))
        final_label = str(item.label or "").strip()[:36] or fb.label
        final_reason = str(item.reason_vi or "").strip() or fb.reason_vi

        final_session_parts: List[TaskSessionPart] = []
        raw_parts = getattr(item, "session_parts", None) or []
        if final_dur >= 150 and len(raw_parts) >= 2:
            raw_sum = sum(max(15, round_up_to_15(int(p.duration_min or 45))) for p in raw_parts)
            if raw_sum == final_dur:
                for p_idx, p in enumerate(raw_parts[:6], start=1):
                    p_dl = str(p.deadline_date or "").strip() or final_dl_date
                    if final_dl_date and p_dl and p_dl > final_dl_date:
                        p_dl = final_dl_date
                    p_win = p.preferred_window if p.preferred_window in _VALID_WINDOWS else final_win
                    final_session_parts.append(
                        TaskSessionPart(
                            title=str(p.title or f"{final_title} (Buổi {p_idx}/{len(raw_parts)})").strip()[:80],
                            duration_min=max(15, round_up_to_15(int(p.duration_min or 45))),
                            deadline_date=p_dl,
                            deadline_time=(str(p.deadline_time or "").strip() or final_dl_time) if p_dl else None,
                            preferred_window=p_win,  # type: ignore[arg-type]
                        )
                    )
        if not final_session_parts and final_dur >= 150 and idx >= 1:
            final_session_parts = _build_session_parts(
                final_title, final_dur, days, final_dl_date, final_dl_time, final_win
            )

        sanitized.append(
            TaskOptionSuggestion(
                id=f"opt_{idx + 1}",
                label=final_label,
                title=final_title,
                duration_min=final_dur,
                deadline_date=final_dl_date,
                deadline_time=final_dl_time,
                deadline_label_vi=_format_deadline_label_vi(final_dl_date, final_dl_time),
                priority=final_prio,
                category=final_cat,  # type: ignore[arg-type]
                cognitive_load=final_load,
                is_splittable=bool(item.is_splittable) if final_dur >= 60 else False,
                preferred_window=final_win,  # type: ignore[arg-type]
                session_parts=final_session_parts,
                reason_vi=final_reason,
            )
        )

    while len(sanitized) < 3:
        fb = fallback_options[len(sanitized)]
        sanitized.append(fb.model_copy(update={"id": f"opt_{len(sanitized) + 1}"}))
    return sanitized[:3]


def _try_gemini_options(
    *,
    title: str,
    duration_min: Optional[int],
    deadline_date: Optional[str],
    deadline_time: Optional[str],
    profile: CommitmentsProfile,
    days: List[Dict[str, Any]],
    now_dt: datetime,
    existing_tasks: List[Dict[str, Any]],
    api_key_override: Optional[str],
    fallback_options: List[TaskOptionSuggestion],
) -> Tuple[Optional[List[TaskOptionSuggestion]], Optional[str], Optional[str]]:
    if os.getenv("PYTEST_CURRENT_TEST") and os.getenv("ENABLE_CHAT_BRAIN_IN_TESTS") != "1":
        return None, None, None
    if not _has_configured_gemini_key(api_key_override):
        return None, None, None

    # Lazy-load Gemini & RateGuard dependencies only when a key is actually configured
    from smartschedule.nlp.chat_brain import (
        _UNAVAILABLE_BRAIN_MODELS,
        _build_genai_client,
        _generate_with_thinking_retry,
        _classify_gemini_error,
        _clean_api_key_input,
        _get_model_candidates,
        _is_vertex_express_key,
        discover_available_models,
    )
    from smartschedule.nlp.llm_rate_guard import get_rate_guard, key_fingerprint
    from smartschedule.nlp.parser_controller import _load_local_env, genai, genai_types

    _load_local_env()
    api_key = _clean_api_key_input(str(api_key_override or "") or str(os.getenv("GEMINI_API_KEY") or ""))
    if not api_key or genai is None or genai_types is None:
        return None, None, None

    fp = key_fingerprint("vertex" if _is_vertex_express_key(api_key) else "gemini", api_key)
    rate_guard = get_rate_guard()
    if not rate_guard.get_cached_models(fp) and (
        not os.getenv("PYTEST_CURRENT_TEST") or os.getenv("TEST_LIVE_MODEL_DISCOVERY") == "1"
    ):
        discover_available_models(api_key, force_refresh=False, raise_on_error=False)

    candidates = _get_model_candidates(api_key)
    first_model = candidates[0] if candidates else "gemini-3.5-flash"
    can_call, _, guard_msg = rate_guard.check_can_call(fp, active_model=first_model, check_dedupe=False)
    if not can_call:
        return None, None, guard_msg

    free_table = "\n".join(
        f"- {d['date_iso']} ({d['weekday_full_vi']}): trống {d['free_min']} phút "
        f"(Sáng {d['win_free']['MORNING']}p, Chiều {d['win_free']['AFTERNOON']}p, Tối {d['win_free']['EVENING']}p)"
        for d in days[:10]
    )
    existing_titles = [
        str(t.get("title") or "").strip()
        for t in (existing_tasks or [])[:15]
        if isinstance(t, dict) and str(t.get("title") or "").strip()
    ]

    prompt = (
        "Bạn là trợ lý lập lịch học tập thông minh SmartSchedule. Hãy sinh ĐÚNG 3 phương án (options) "
        "tiếng Việt tự nhiên, thực tế cho biểu mẫu Thêm việc.\n"
        f"- Thời gian hiện tại: {now_dt.strftime('%Y-%m-%d %H:%M')}\n"
        f"- Nhịp sinh học người dùng: {profile.focus_preference or 'BALANCED'}\n"
        f"- Tên việc người dùng nhập: {title!r} (nếu rỗng -> gợi ý 3 đầu việc sinh viên hữu ích)\n"
        f"- Thời lượng người dùng nhập (phút): {duration_min if duration_min is not None else 'BỎ TRỐNG'}\n"
        f"- Hạn chót người dùng nhập: {deadline_date or 'BỎ TRỐNG'} {deadline_time or ''}\n"
        f"- Các việc hiện có trong tuần: {existing_titles}\n"
        f"- Quỹ thời gian trống thực tế sắp tới:\n{free_table}\n\n"
        "QUY TẮC BẮT BUỘC:\n"
        "1. Bất kỳ trường nào người dùng ĐÃ NHẬP (title, duration_min, deadline_date) thì giữ nguyên giá trị đó ở cả 3 phương án.\n"
        "2. duration_min phải là bội số của 15 trong khoảng 15..720.\n"
        "3. Nếu gợi ý deadline_date, chỉ chọn ngày trong danh sách lịch trống phía trên và sau thời gian hiện tại; "
        "nếu muốn phương án linh hoạt không hạn cứng thì đặt deadline_date=null, deadline_time=null.\n"
        "4. Nếu duration_min >= 150 phút, hãy điền `session_parts` (2-6 buổi, mỗi buổi 45-90 phút, tổng duration_min bằng đúng duration_min của phương án) ở ít nhất 1-2 phương án để tách nhỏ thành nhiều buổi/task dễ làm hơn.\n"
        "5. Mỗi option có label ngắn gọn (2-4 từ), reason_vi 1 câu ngắn nêu rõ lý do theo tính chất việc & lịch trống."
    )

    try:
        client = _build_genai_client(api_key)
        gen_config = genai_types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=LLMTaskOptionsPayload,
            temperature=0.3,
        )
    except Exception as exc:
        _, msg = _classify_gemini_error(exc)
        return None, None, msg

    last_err: Optional[str] = None
    attempts_made = 0
    for model_name in candidates:
        attempts_made += 1
        rate_guard.record_attempt(fp)
        try:
            resp = _generate_with_thinking_retry(client, model_name, prompt, gen_config)
            raw_text = str(getattr(resp, "text", "") or "").strip()
            if not raw_text:
                break
            if raw_text.startswith("```"):
                lines = [ln for ln in raw_text.splitlines() if not ln.strip().startswith("```")]
                raw_text = "\n".join(lines).strip()
            parsed = LLMTaskOptionsPayload.model_validate_json(raw_text)
            if parsed.options:
                sanitized = _sanitize_gemini_options(
                    parsed.options,
                    user_title=title,
                    user_duration=duration_min,
                    user_deadline_date=deadline_date,
                    user_deadline_time=deadline_time,
                    days=days,
                    now_dt=now_dt,
                    fallback_options=fallback_options,
                )
                rate_guard.record_success(fp, model_name)
                return sanitized, model_name, None
            break
        except Exception as exc:
            err_txt = str(exc).lower()
            code, msg = _classify_gemini_error(exc)
            last_err = msg
            if code == "INVALID_API_KEY":
                break
            is_not_found = "404" in err_txt or "not_found" in err_txt or "not found" in err_txt or "no longer available" in err_txt
            if is_not_found:
                _UNAVAILABLE_BRAIN_MODELS.add(model_name)
                if attempts_made < 2:
                    continue
                break
            if code in ("QUOTA_EXCEEDED", "MODEL_BUSY"):
                rate_guard.record_rate_or_server_failure(
                    fp,
                    model_name,
                    code,
                    msg,
                    exc,
                    unavailable=_UNAVAILABLE_BRAIN_MODELS,
                )
            break

    return None, None, last_err


def suggest_task_options(payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Generate 3 suggested task configurations for missing fields in Quick Add Task.
    Uses Gemini AI when configured, with automatic fallback to real free-slot heuristics.
    """
    raw_title = str(payload.get("title") or "").strip()
    raw_dur = payload.get("duration_min")
    parsed_dur: Optional[int] = None
    if raw_dur not in (None, "", 0, "0"):
        try:
            dur_num = int(raw_dur)
            if dur_num > 0:
                parsed_dur = _clamp_duration_15(dur_num)
        except (TypeError, ValueError):
            parsed_dur = None

    raw_dl_date = str(payload.get("deadline_date") or "").strip() or None
    if raw_dl_date and not re.match(r"^\d{4}-\d{2}-\d{2}$", raw_dl_date):
        raw_dl_date = None
    raw_dl_time = str(payload.get("deadline_time") or "").strip() or None
    if raw_dl_time and not re.match(r"^\d{1,2}:\d{2}$", raw_dl_time):
        raw_dl_time = None
    elif raw_dl_time and len(raw_dl_time) == 4:
        raw_dl_time = f"0{raw_dl_time}"

    missing_fields: List[str] = []
    if not raw_title:
        missing_fields.append("title")
    if parsed_dur is None:
        missing_fields.append("duration_min")
    if not raw_dl_date:
        missing_fields.append("deadline")

    profile = _build_profile_from_payload(payload)
    current_schedule = payload.get("current_schedule") if isinstance(payload.get("current_schedule"), dict) else None
    pinned_blocks = payload.get("pinned_blocks") if isinstance(payload.get("pinned_blocks"), list) else None
    existing_tasks = payload.get("tasks") if isinstance(payload.get("tasks"), list) else []
    days, _, now_dt, schedule_context_vi = _compute_upcoming_free_days(profile, current_schedule, pinned_blocks)

    heuristic_options = _build_heuristic_options(
        title=raw_title,
        duration_min=parsed_dur,
        deadline_date=raw_dl_date,
        deadline_time=raw_dl_time,
        days=days,
    )

    api_key_override = str(payload.get("gemini_api_key") or "").strip() or None
    gemini_options, model_used, fallback_reason_vi = _try_gemini_options(
        title=raw_title,
        duration_min=parsed_dur,
        deadline_date=raw_dl_date,
        deadline_time=raw_dl_time,
        profile=profile,
        days=days,
        now_dt=now_dt,
        existing_tasks=existing_tasks,
        api_key_override=api_key_override,
        fallback_options=heuristic_options,
    )

    final_options = gemini_options or heuristic_options
    source = "gemini" if gemini_options else "heuristic"

    return {
        "source": source,
        "model": model_used,
        "missing_fields": missing_fields,
        "schedule_context_vi": schedule_context_vi,
        "options": [opt.model_dump() for opt in final_options],
        "fallback_reason_vi": fallback_reason_vi,
    }
