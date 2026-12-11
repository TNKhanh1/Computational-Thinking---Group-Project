"""
Human-Language Aesthetic Exporters for SmartSchedule:
  1. Styled Excel Workbook (.xlsx) — pure-stdlib OpenXML (colors, typography, badges, 2 sheets)
  2. Weekly Schedule PDF (A4 Landscape) — editorial Botanical visual agenda
  3. Biorhythm Simulation PDF (A4 Portrait) — 24h energy wave vector chart + human-language profile
"""

from __future__ import annotations

from datetime import datetime, timedelta
import html
import io
import math
import re
from typing import Any, Dict, List, Optional, Tuple
from xml.sax.saxutils import escape as xml_escape
import zipfile

try:
    import pymupdf
except ImportError:
    pymupdf = None

from smartschedule.core.exporter import _WEEKDAYS_VI as _TT_WEEKDAYS_VI, _collect_timetable_data, _fmt_min
from smartschedule.core.models import CommitmentsProfile, ScheduleOutput, Task
from smartschedule.core.utils import SLOTS_PER_DAY, parse_day_to_index, parse_iso_datetime, parse_time_to_slot_offset

WEEKDAYS_VI = [
    "Thứ Hai",
    "Thứ Ba",
    "Thứ Tư",
    "Thứ Năm",
    "Thứ Sáu",
    "Thứ Bảy",
    "Chủ Nhật",
]

WEEKDAYS_VI_SHORT = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"]

CATEGORY_LABELS_VI = {
    "EXAM_PREP": "Ôn thi / Kiểm tra",
    "ASSIGNMENT": "Bài tập / Đồ án",
    "CODING": "Lập trình / Thực hành",
    "READING": "Đọc tài liệu",
    "HABIT": "Thói quen cá nhân",
    "ACADEMIC_CLASS": "Lớp học cố định",
    "MEAL": "Bữa ăn",
    "WORK_SHIFT": "Ca làm việc",
    "CLUB": "Hoạt động CLB",
    "SELF_CARE": "Chăm sóc bản thân",
    "PERSONAL": "Việc cá nhân",
    "SLEEP": "Giờ ngủ bảo vệ",
}

CHRONOTYPE_LABELS_VI = {
    "MORNING": "Tỉnh táo nhất vào buổi sáng",
    "AFTERNOON": "Tỉnh táo nhất vào buổi chiều",
    "EVENING": "Tỉnh táo nhất vào buổi tối yên tĩnh",
    "BALANCED": "Năng lượng phân bổ đều cả ngày",
}

ESTIMATE_HABIT_LABELS_VI = {
    "RARELY": "Ước lượng rất sát giờ thực tế (ít khi bị lố giờ)",
    "SOMETIMES": "Thỉnh thoảng làm lâu hơn dự kiến — hệ thống tự cộng thêm khoảng đệm vừa phải",
    "OFTEN": "Thường tốn nhiều thời gian hơn dự tính — hệ thống tự chừa dư thời gian an toàn",
}

WORK_RHYTHM_LABELS_VI = {
    "LIGHT": "Phiên ngắn nhẹ nhàng (30–45 phút mỗi lượt)",
    "BALANCED": "Phiên vừa sức (~60 phút mỗi lượt)",
    "FLOW": "Phiên tập trung sâu liền mạch (1.5–2 tiếng)",
}

PACING_LABELS_VI = {
    "EARLY_FINISH": "Làm gọn sớm từ đầu tuần, tránh dồn sát hạn",
    "EVEN_SPREAD": "Chia đều tiến độ mỗi ngày một ít",
    "DEADLINE_DRIVEN": "Tăng tốc tập trung khi gần hạn chót",
}

RECOVERY_LABELS_VI = {
    "SHORT_BREAK": "Nghỉ giải lao ngắn (15 phút) rồi học tiếp",
    "MODERATE_BREAK": "Nghỉ thư giãn thoải mái giữa các ca",
    "SEPARATE_SESSION": "Tách riêng sang buổi khác để hồi sức",
}

LATE_ENERGY_LABELS_VI = {
    "LOW": "Buồn ngủ sớm — hạn chế xếp việc sau 21h30",
    "MEDIUM": "Làm việc nhẹ nhàng được sau 21h30",
    "HIGH": "Vẫn rất tỉnh táo vào buổi tối muộn",
}

WINDOW_LABELS_VI = {
    "MORNING": "Buổi sáng",
    "AFTERNOON": "Buổi chiều",
    "EVENING": "Buổi tối",
    "ANYTIME": "Linh hoạt trong ngày",
}

_TECH_WORDS_RE = re.compile(
    r"\b(SCORED_GREEDY|HYBRID_ALNS|MILP|CP_SAT|EDF|LPT|SLOT|slot\s*\d+|P\d+\b|chunk\s*\d+/\d+)\b",
    re.IGNORECASE,
)


def _clean_xml_text(value: Any) -> str:
    raw = str(value or "")
    # Strip ASCII control characters invalid in XML 1.0 except tab/LF/CR
    cleaned = "".join(ch for ch in raw if ch in ("\t", "\n", "\r") or ord(ch) >= 0x20)
    return xml_escape(cleaned)


def _format_duration_vi(minutes: int) -> str:
    mins = max(0, int(minutes or 0))
    hours, rem = divmod(mins, 60)
    if hours and rem:
        return f"{hours} giờ {rem} phút"
    if hours:
        return f"{hours} giờ"
    return f"{rem} phút"


def _format_day_label_vi(day_idx: int, ws_dt: datetime) -> str:
    dt = ws_dt + timedelta(days=day_idx)
    wd_name = WEEKDAYS_VI[dt.weekday()]
    week_suffix = " (Tuần sau)" if day_idx >= 7 else ""
    return f"{wd_name}, {dt.strftime('%d/%m')}{week_suffix}"


def _format_priority_vi(priority: int) -> str:
    p = int(priority or 3)
    if p >= 5:
        return "Rất quan trọng"
    if p == 4:
        return "Quan trọng"
    if p == 3:
        return "Trung bình"
    if p == 2:
        return "Ít gấp"
    return "Linh hoạt / Tùy chọn"


def _format_cognitive_vi(load: int) -> str:
    c = int(load or 2)
    if c >= 3:
        return "Cần tập trung cao"
    if c == 2:
        return "Mức độ vừa phải"
    return "Nhẹ nhàng / Thư giãn"


def _humanize_reason_vi(
    reason: str,
    chunk_index: int = 1,
    total_chunks: int = 1,
    is_peak_match: bool = False,
) -> str:
    parts: List[str] = []
    if total_chunks > 1:
        parts.append(f"Chia nhỏ thành {total_chunks} buổi cho đỡ ngợp (Buổi {chunk_index}/{total_chunks})")
    if is_peak_match:
        parts.append("Xếp đúng khung giờ tỉnh táo nhất của bạn")

    raw = str(reason or "").strip()
    if raw:
        # Remove raw technical identifiers before showing to humans
        low = raw.lower()
        if "peak" in low or "năng lượng" in low or "tỉnh táo" in low:
            if not is_peak_match:
                parts.append("Phù hợp mức năng lượng trong ngày")
        elif "deadline" in low or "hạn" in low:
            parts.append("Ưu tiên hoàn thành kịp hạn chót")
        elif "buffer" in low or "đệm" in low:
            parts.append("Đã chừa thêm thời gian đệm an toàn")
        elif not _TECH_WORDS_RE.search(raw) and len(raw) <= 95:
            parts.append(raw)

    if not parts:
        parts.append("Sắp xếp vào khoảng trống hợp lý trong tuần")
    # Deduplicate preserving order
    seen: set[str] = set()
    unique: List[str] = []
    for p in parts:
        if p not in seen:
            seen.add(p)
            unique.append(p)
    return " · ".join(unique)


def _compute_sleep_hours(start_hhmm: str, end_hhmm: str) -> float:
    s_off = parse_time_to_slot_offset(start_hhmm or "23:30", is_end_or_deadline=False)
    e_off = parse_time_to_slot_offset(end_hhmm or "06:30", is_end_or_deadline=False)
    slots = (e_off - s_off) % SLOTS_PER_DAY
    if slots == 0:
        slots = SLOTS_PER_DAY
    return round((slots * 15) / 60.0, 1)


def _slot_to_hhmm(slot_in_day: int) -> str:
    total_min = (int(slot_in_day) % SLOTS_PER_DAY) * 15
    return f"{total_min // 60:02d}:{total_min % 60:02d}"


def _energy_word_vi(level: int) -> str:
    if level >= 3:
        return "Rất tỉnh táo (Hợp việc khó)"
    if level == 2:
        return "Tỉnh táo vừa (Hợp việc vừa)"
    return "Năng lượng dịu (Hợp việc nhẹ / nghỉ ngơi)"


def _collect_human_schedule_data(
    schedule: ScheduleOutput,
    profile: Optional[CommitmentsProfile],
    tasks: Optional[List[Task]] = None,
) -> Dict[str, Any]:
    prof = profile or CommitmentsProfile()
    ws_dt = parse_iso_datetime(prof.planning_week_start or "2026-12-07T00:00:00+07:00")
    energy_prof = prof.get_energy_profile()
    task_by_id = {str(t.task_id): t for t in (tasks or [])}
    habit_ids = {str(h.habit_id).strip() for h in (prof.personal_habits or []) if str(h.habit_id).strip()}

    max_block_day = max((int(b.start_slot) // SLOTS_PER_DAY for b in schedule.blocks), default=-1)
    horizon_days = 14 if (int(getattr(prof, "horizon_days", 7) or 7) >= 14 or max_block_day >= 7) else 7
    we_dt = ws_dt + timedelta(days=horizon_days - 1)

    events: List[Dict[str, Any]] = []
    total_study_min = 0
    study_sessions = 0
    fixed_count = 0
    meal_count = 0

    for b in schedule.blocks:
        day_idx = int(b.start_slot) // SLOTS_PER_DAY
        start_in_day = int(b.start_slot) % SLOTS_PER_DAY
        end_in_day = int(b.end_slot) % SLOTS_PER_DAY
        if end_in_day == 0 and int(b.end_slot) > int(b.start_slot):
            end_in_day = SLOTS_PER_DAY
        tid_str = str(b.task_id or "")
        t_obj = task_by_id.get(tid_str)
        is_habit_block = (
            tid_str.startswith("HABIT_")
            or any(tid_str == hid or tid_str.startswith(f"{hid}_") for hid in habit_ids)
        )
        cog = 1 if is_habit_block else int(getattr(t_obj, "cognitive_load", 2) or 2)
        cat = "HABIT" if is_habit_block else str(getattr(t_obj, "category", "ASSIGNMENT") or "ASSIGNMENT").upper()
        hour_mid = min(23, (start_in_day + max(1, (end_in_day - start_in_day) // 2)) // 4)
        e_level = energy_prof.level_for_hour(hour_mid)
        is_peak_match = (not is_habit_block) and cog >= 3 and e_level >= 3

        kind = "HABIT" if is_habit_block or cat == "HABIT" else (
            "STUDY_HIGH" if cog >= 3 else ("STUDY_MED" if cog == 2 else "STUDY_LOW")
        )

        total_study_min += int(b.duration_min or 0)
        study_sessions += 1

        events.append({
            "day_idx": day_idx,
            "start_slot_in_day": start_in_day,
            "day_label": _format_day_label_vi(day_idx, ws_dt),
            "time_range": f"{b.start_time} – {b.end_time}",
            "duration_min": int(b.duration_min or 0),
            "duration_vi": _format_duration_vi(int(b.duration_min or 0)),
            "title": str(b.title or "Phiên học"),
            "category_vi": CATEGORY_LABELS_VI.get(cat, "Công việc học tập"),
            "priority_vi": _format_priority_vi(b.priority),
            "cognitive_vi": _format_cognitive_vi(cog),
            "note_vi": _humanize_reason_vi(
                b.reason,
                chunk_index=b.chunk_index,
                total_chunks=b.total_chunks,
                is_peak_match=is_peak_match,
            ),
            "kind": kind,
            "is_fixed": False,
        })

    # Include Fixed Events (Classes, Meals, Work Shifts) cleanly across Week 1 (and Next ... in Week 2)
    for ev in prof.fixed_events:
        raw_days = (
            ev.day_of_week
            if isinstance(ev.day_of_week, list)
            else [part.strip() for part in str(ev.day_of_week).split(",") if part.strip()]
        )
        day_indices: List[int] = []
        for d in raw_days:
            if str(d).strip().upper() == "ALL":
                day_indices = list(range(horizon_days))
                break
            try:
                idx = parse_day_to_index(str(d))
                if 0 <= idx < horizon_days:
                    day_indices.append(idx)
            except ValueError:
                pass
        s_off = parse_time_to_slot_offset(ev.start_time, is_end_or_deadline=False)
        e_off = parse_time_to_slot_offset(ev.end_time, is_end_or_deadline=True)
        dur = ((e_off - s_off) % SLOTS_PER_DAY) * 15
        if dur <= 0:
            dur = 45
        cat_u = str(ev.category or "ACADEMIC_CLASS").strip().upper()
        if cat_u == "MEAL":
            meal_count += len(day_indices)
            kind = "MEAL"
            prio_vi = "Khung giờ sinh hoạt"
            cog_vi = "Nghỉ ngơi & ăn uống"
            note_vi = "Được giữ cứng để đảm bảo sức khỏe"
        else:
            fixed_count += len(day_indices)
            kind = "FIXED"
            prio_vi = "Lịch bắt buộc"
            cog_vi = "Lịch cố định"
            note_vi = "Cố định theo thời khóa biểu"

        for d_idx in day_indices:
            events.append({
                "day_idx": d_idx,
                "start_slot_in_day": s_off,
                "day_label": _format_day_label_vi(d_idx, ws_dt),
                "time_range": f"{ev.start_time} – {ev.end_time}",
                "duration_min": dur,
                "duration_vi": _format_duration_vi(dur),
                "title": str(ev.title or "Lịch cố định"),
                "category_vi": CATEGORY_LABELS_VI.get(cat_u, "Lịch cố định"),
                "priority_vi": prio_vi,
                "cognitive_vi": cog_vi,
                "note_vi": note_vi,
                "kind": kind,
                "is_fixed": True,
            })

    events.sort(key=lambda item: (item["day_idx"], item["start_slot_in_day"], 0 if item["is_fixed"] else 1))

    unplaced_vi: List[Dict[str, str]] = []
    for u in (schedule.unplaced_tasks or []):
        title = str(u.get("title") or "Công việc chưa xếp")
        dur_vi = _format_duration_vi(int(u.get("duration_min") or 60))
        dl_raw = str(u.get("deadline") or "").strip()
        for en, vi in (
            ("Next Monday", "Thứ Hai tuần sau"),
            ("Next Tuesday", "Thứ Ba tuần sau"),
            ("Next Wednesday", "Thứ Tư tuần sau"),
            ("Next Thursday", "Thứ Năm tuần sau"),
            ("Next Friday", "Thứ Sáu tuần sau"),
            ("Next Saturday", "Thứ Bảy tuần sau"),
            ("Next Sunday", "Chủ Nhật tuần sau"),
            ("Monday", "Thứ Hai"),
            ("Tuesday", "Thứ Ba"),
            ("Wednesday", "Thứ Tư"),
            ("Thursday", "Thứ Năm"),
            ("Friday", "Thứ Sáu"),
            ("Saturday", "Thứ Bảy"),
            ("Sunday", "Chủ Nhật"),
        ):
            dl_raw = dl_raw.replace(en, vi)
        reason_raw = str(u.get("reason") or "Chưa đủ khoảng trống liên tục trước hạn chót")
        reason_raw = re.sub(r"\s*\(\d+\s*p\s*<\s*\d+\s*p\)\.?", ".", reason_raw).strip()
        if _TECH_WORDS_RE.search(reason_raw):
            reason_raw = "Chưa đủ khoảng trống phù hợp trước hạn chót"
        unplaced_vi.append({
            "title": title,
            "duration_vi": dur_vi,
            "deadline_vi": dl_raw or "Trong tuần",
            "reason_vi": reason_raw,
        })

    return {
        "profile": prof,
        "energy_profile": energy_prof,
        "ws_dt": ws_dt,
        "we_dt": we_dt,
        "horizon_days": horizon_days,
        "date_range_vi": f"{ws_dt.strftime('%d/%m/%Y')} – {we_dt.strftime('%d/%m/%Y')}",
        "sleep_start": prof.sleep_schedule.daily_start_time,
        "sleep_end": prof.sleep_schedule.daily_end_time,
        "sleep_hours": _compute_sleep_hours(prof.sleep_schedule.daily_start_time, prof.sleep_schedule.daily_end_time),
        "events": events,
        "unplaced": unplaced_vi,
        "total_study_min": total_study_min,
        "total_study_vi": _format_duration_vi(total_study_min),
        "study_sessions": study_sessions,
        "fixed_count": fixed_count,
        "meal_count": meal_count,
    }


def _collect_human_biorhythm_data(
    profile: Optional[CommitmentsProfile],
    schedule: Optional[ScheduleOutput] = None,
    tasks: Optional[List[Task]] = None,
) -> Dict[str, Any]:
    prof = profile or CommitmentsProfile()
    ep = prof.get_energy_profile()
    sleep_s = prof.sleep_schedule.daily_start_time or "23:30"
    sleep_e = prof.sleep_schedule.daily_end_time or "06:30"
    sleep_h = _compute_sleep_hours(sleep_s, sleep_e)

    focus_key = str(prof.focus_preference or ep.focus_preference or "BALANCED").upper()
    est_key = str(prof.estimate_habit or "SOMETIMES").upper()
    rhythm_key = str(prof.default_work_rhythm or "BALANCED").upper()
    pacing_key = str(prof.pacing_style or "EARLY_FINISH").upper()
    recovery_key = str(prof.recovery_style or "MODERATE_BREAK").upper()
    late_key = str(prof.late_evening_energy or ("HIGH" if ep.level_for_hour(22) >= 3 else "MEDIUM" if ep.level_for_hour(22) == 2 else "LOW")).upper()

    # Check whether night (00:00–06:00) is predominantly protected sleep
    s_slot = parse_time_to_slot_offset(sleep_s, is_end_or_deadline=False)
    e_slot = parse_time_to_slot_offset(sleep_e, is_end_or_deadline=False)
    night_sleep_slots = 0
    for sl in range(24):  # 00:00 .. 06:00
        if s_slot > e_slot:
            is_sl = sl >= s_slot or sl < e_slot
        else:
            is_sl = s_slot <= sl < e_slot
        if is_sl:
            night_sleep_slots += 1
    night_is_sleep = night_sleep_slots >= 16

    periods = [
        ("Đêm khuya (00:00 – 06:00)", 0 if night_is_sleep else ep.level_for_hour(2)),
        ("Buổi sáng (06:00 – 12:00)", ep.level_for_hour(9)),
        ("Buổi chiều (12:00 – 18:00)", ep.level_for_hour(15)),
        ("Buổi tối (18:00 – 24:00)", ep.level_for_hour(20)),
    ]
    period_rows = []
    for lbl, lvl in periods:
        if lvl == 0:
            period_rows.append({
                "label": lbl,
                "level": 0,
                "pct": 22,
                "word_vi": "Giờ ngủ bảo vệ (Nghỉ ngơi phục hồi)",
            })
        else:
            period_rows.append({
                "label": lbl,
                "level": lvl,
                "pct": 92 if lvl >= 3 else (64 if lvl == 2 else 32),
                "word_vi": _energy_word_vi(lvl),
            })

    # Collect meals & personal habits cleanly
    seen_meals: set[str] = set()
    meals: List[Dict[str, str]] = []
    for ev in prof.fixed_events:
        if str(ev.category or "").upper() == "MEAL":
            key = f"{ev.title}|{ev.start_time}|{ev.end_time}"
            if key not in seen_meals:
                seen_meals.add(key)
                meals.append({"title": ev.title, "time": f"{ev.start_time} – {ev.end_time}"})

    habits_vi: List[Dict[str, str]] = []
    for h in prof.personal_habits:
        win_label = WINDOW_LABELS_VI.get(str(h.preferred_window or "ANYTIME").upper(), "Linh hoạt")
        avoid_txt = ""
        if getattr(h, "avoid_days", None):
            mapped = [WEEKDAYS_VI_SHORT[parse_day_to_index(d) % 7] for d in h.avoid_days if _safe_day_idx(d) is not None]
            if mapped:
                avoid_txt = f" (tránh {', '.join(mapped)})"
        habits_vi.append({
            "name": h.name,
            "freq": f"{h.frequency_per_week} buổi / tuần",
            "duration": _format_duration_vi(h.duration_min),
            "window": f"{win_label}{avoid_txt}",
        })

    # Sample heavy & light study hours for 24h simulation overlay
    task_map = {str(t.task_id): t for t in (tasks or [])}
    sim_blocks: List[Dict[str, Any]] = []
    if schedule and schedule.blocks:
        for b in schedule.blocks:
            s_min = (int(b.start_slot) % SLOTS_PER_DAY) * 15
            e_min = (int(b.end_slot) % SLOTS_PER_DAY) * 15
            if e_min <= s_min:
                e_min = min(1440, s_min + int(b.duration_min or 60))
            cog = int(getattr(task_map.get(str(b.task_id)), "cognitive_load", 2) or 2)
            sim_blocks.append({
                "title": b.title,
                "start_min": s_min,
                "end_min": e_min,
                "cog": cog,
                "time_range": f"{b.start_time}–{b.end_time}",
            })

    # Personalized actionable tips in natural language
    peak_hours = [h for h in range(6, 24) if ep.level_for_hour(h) >= 3]
    peak_span = f"{min(peak_hours):02d}:00 – {max(peak_hours) + 1:02d}:00" if peak_hours else "08:00 – 11:00"
    tips = [
        f"Khung giờ vàng ({peak_span}): phù hợp nhất để giải đề, lập trình hoặc ôn thi môn khó.",
        f"Giấc ngủ {sleep_s} – {sleep_e} ({sleep_h} tiếng) kèm 15 phút tỉnh táo sau khi thức dậy luôn được giữ an toàn tuyệt đối.",
        f"Ước lượng thời gian: {ESTIMATE_HABIT_LABELS_VI.get(est_key, ESTIMATE_HABIT_LABELS_VI['SOMETIMES'])}.",
    ]

    return {
        "profile": prof,
        "energy_profile": ep,
        "sleep_start": sleep_s,
        "sleep_end": sleep_e,
        "sleep_hours": sleep_h,
        "chronotype_vi": CHRONOTYPE_LABELS_VI.get(focus_key, CHRONOTYPE_LABELS_VI["BALANCED"]),
        "estimate_vi": ESTIMATE_HABIT_LABELS_VI.get(est_key, ESTIMATE_HABIT_LABELS_VI["SOMETIMES"]),
        "work_rhythm_vi": WORK_RHYTHM_LABELS_VI.get(rhythm_key, WORK_RHYTHM_LABELS_VI["BALANCED"]),
        "pacing_vi": PACING_LABELS_VI.get(pacing_key, PACING_LABELS_VI["EARLY_FINISH"]),
        "recovery_vi": RECOVERY_LABELS_VI.get(recovery_key, RECOVERY_LABELS_VI["MODERATE_BREAK"]),
        "late_energy_vi": LATE_ENERGY_LABELS_VI.get(late_key, LATE_ENERGY_LABELS_VI["MEDIUM"]),
        "periods": period_rows,
        "meals": meals,
        "habits": habits_vi,
        "sim_blocks": sim_blocks[:8],
        "tips": tips,
    }


def _safe_day_idx(day_str: str) -> Optional[int]:
    try:
        return parse_day_to_index(str(day_str))
    except ValueError:
        return None


# ============================================================================
# 1. STYLED EXCEL (.xlsx) EXPORTER — Zero External Dependencies (Pure OOXML)
# ============================================================================

def _col_letter(col_idx_1based: int) -> str:
    res = ""
    n = col_idx_1based
    while n > 0:
        n, rem = divmod(n - 1, 26)
        res = chr(65 + rem) + res
    return res


def _xlsx_styles_xml() -> str:
    """
    Define curated Botanical palette fonts, fills, borders, and cell formats (`xf` IDs):
      0: Default body (10.5pt)
      1: Title banner (15pt bold white on #2E6F40)
      2: Subtitle banner (10.5pt italic #1B2A21 on #E8F3EB)
      3: Section heading (11.5pt bold #1E5230 on #DCEEE1)
      4: Table header (11pt bold white on #357A4B)
      5: KPI label (10pt bold #4A6353 on #F3F8F4)
      6: KPI value (12pt bold #1B2A21 on #F3F8F4)
      7: Body regular even (10.5pt #1B2A21 on #FFFFFF)
      8: Body regular odd (10.5pt #1B2A21 on #F8FBF9)
      9: Body bold center (10.5pt bold #1B2A21 on #FFFFFF)
     10: Body bold center odd (10.5pt bold #1B2A21 on #F8FBF9)
     11: High-focus / High-priority badge (#FDECEC bg, #9B2C2C bold text)
     12: Medium-focus / Warning badge (#FEF6E6 bg, #8A5300 bold text)
     13: Light-focus / Calm green badge (#EAF7EE bg, #1E6B3A bold text)
     14: Fixed class badge (#EBF3FE bg, #1E4F9C bold text)
     15: Meal / Rest badge (#E8F5F4 bg, #1D6666 bold text)
     16: Habit badge (#F3EEFD bg, #54369E bold text)
     17: Alert header (11.5pt bold #9B2C2C on #FDECEC)
     18: Alert row (10.5pt #7F1D1D on #FFF7F7)
     19: Energy High bar cell (10.5pt bold #1E6B3A on #DCF2E3)
     20: Energy Med bar cell (10.5pt bold #8A5300 on #FEF6E6)
     21: Energy Low bar cell (10.5pt #4A6353 on #F1F5F2)
    """
    fonts = [
        # 0: default
        '<font><sz val="10.5"/><color rgb="FF1B2A21"/><name val="Calibri"/></font>',
        # 1: banner white bold 15pt
        '<font><b/><sz val="15"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>',
        # 2: subtitle italic 10.5pt
        '<font><i/><sz val="10.5"/><color rgb="FF264231"/><name val="Calibri"/></font>',
        # 3: section heading 11.5pt bold
        '<font><b/><sz val="11.5"/><color rgb="FF1E5230"/><name val="Calibri"/></font>',
        # 4: table header white bold 11pt
        '<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>',
        # 5: kpi label 10pt bold muted
        '<font><b/><sz val="10"/><color rgb="FF4A6353"/><name val="Calibri"/></font>',
        # 6: kpi value 12pt bold dark
        '<font><b/><sz val="12"/><color rgb="FF1B2A21"/><name val="Calibri"/></font>',
        # 7: body bold 10.5pt
        '<font><b/><sz val="10.5"/><color rgb="FF1B2A21"/><name val="Calibri"/></font>',
        # 8: badge high coral
        '<font><b/><sz val="10.5"/><color rgb="FF9B2C2C"/><name val="Calibri"/></font>',
        # 9: badge amber
        '<font><b/><sz val="10.5"/><color rgb="FF8A5300"/><name val="Calibri"/></font>',
        # 10: badge green
        '<font><b/><sz val="10.5"/><color rgb="FF1E6B3A"/><name val="Calibri"/></font>',
        # 11: badge blue fixed
        '<font><b/><sz val="10.5"/><color rgb="FF1E4F9C"/><name val="Calibri"/></font>',
        # 12: badge teal meal
        '<font><b/><sz val="10.5"/><color rgb="FF1D6666"/><name val="Calibri"/></font>',
        # 13: badge purple habit
        '<font><b/><sz val="10.5"/><color rgb="FF54369E"/><name val="Calibri"/></font>',
        # 14: alert title
        '<font><b/><sz val="11.5"/><color rgb="FF9B2C2C"/><name val="Calibri"/></font>',
        # 15: alert body
        '<font><sz val="10.5"/><color rgb="FF7F1D1D"/><name val="Calibri"/></font>',
        # 16: muted energy low
        '<font><sz val="10.5"/><color rgb="FF4A6353"/><name val="Calibri"/></font>',
        # 17: muted sleep italic
        '<font><i/><sz val="9.5"/><color rgb="FF475569"/><name val="Calibri"/></font>',
    ]

    fills = [
        '<fill><patternFill patternType="none"/></fill>',
        '<fill><patternFill patternType="gray125"/></fill>',
        '<fill><patternFill patternType="solid"><fgColor rgb="FF2E6F40"/></patternFill></fill>',  # 2: forest header
        '<fill><patternFill patternType="solid"><fgColor rgb="FFE8F3EB"/></patternFill></fill>',  # 3: soft sage subtitle
        '<fill><patternFill patternType="solid"><fgColor rgb="FFDCEEE1"/></patternFill></fill>',  # 4: section band
        '<fill><patternFill patternType="solid"><fgColor rgb="FF357A4B"/></patternFill></fill>',  # 5: table header
        '<fill><patternFill patternType="solid"><fgColor rgb="FFF3F8F4"/></patternFill></fill>',  # 6: kpi card
        '<fill><patternFill patternType="solid"><fgColor rgb="FFFFFFFF"/></patternFill></fill>',  # 7: white
        '<fill><patternFill patternType="solid"><fgColor rgb="FFF8FBF9"/></patternFill></fill>',  # 8: zebra
        '<fill><patternFill patternType="solid"><fgColor rgb="FFFDECEC"/></patternFill></fill>',  # 9: high coral
        '<fill><patternFill patternType="solid"><fgColor rgb="FFFEF6E6"/></patternFill></fill>',  # 10: med amber
        '<fill><patternFill patternType="solid"><fgColor rgb="FFEAF7EE"/></patternFill></fill>',  # 11: low green
        '<fill><patternFill patternType="solid"><fgColor rgb="FFEBF3FE"/></patternFill></fill>',  # 12: fixed blue
        '<fill><patternFill patternType="solid"><fgColor rgb="FFE8F5F4"/></patternFill></fill>',  # 13: meal teal
        '<fill><patternFill patternType="solid"><fgColor rgb="FFF3EEFD"/></patternFill></fill>',  # 14: habit purple
        '<fill><patternFill patternType="solid"><fgColor rgb="FFFFF7F7"/></patternFill></fill>',  # 15: alert light
        '<fill><patternFill patternType="solid"><fgColor rgb="FFDCF2E3"/></patternFill></fill>',  # 16: energy high
        '<fill><patternFill patternType="solid"><fgColor rgb="FFF1F5F2"/></patternFill></fill>',  # 17: energy low
        '<fill><patternFill patternType="solid"><fgColor rgb="FFE6EDF9"/></patternFill></fill>',  # 18: sleep cool band
        '<fill><patternFill patternType="solid"><fgColor rgb="FFF1F5F9"/></patternFill></fill>',  # 19: fixed other slate
    ]

    borders = [
        '<border><left/><right/><top/><bottom/><diagonal/></border>',
        (
            '<border>'
            '<left style="thin"><color rgb="FFCFE0D4"/></left>'
            '<right style="thin"><color rgb="FFCFE0D4"/></right>'
            '<top style="thin"><color rgb="FFCFE0D4"/></top>'
            '<bottom style="thin"><color rgb="FFCFE0D4"/></bottom>'
            '<diagonal/></border>'
        ),
        (
            '<border>'
            '<left style="thin"><color rgb="FF2E6F40"/></left>'
            '<right style="thin"><color rgb="FF2E6F40"/></right>'
            '<top style="medium"><color rgb="FF2E6F40"/></top>'
            '<bottom style="medium"><color rgb="FF2E6F40"/></bottom>'
            '<diagonal/></border>'
        ),
    ]

    xfs = [
        # 0: default
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>',
        # 1: banner
        '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1"><alignment horizontal="left" vertical="center" indent="1"/></xf>',
        # 2: subtitle
        '<xf numFmtId="0" fontId="2" fillId="3" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center" indent="1" wrapText="1"/></xf>',
        # 3: section heading
        '<xf numFmtId="0" fontId="3" fillId="4" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center" indent="1"/></xf>',
        # 4: table header
        '<xf numFmtId="0" fontId="4" fillId="5" borderId="2" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>',
        # 5: kpi label
        '<xf numFmtId="0" fontId="5" fillId="6" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>',
        # 6: kpi value
        '<xf numFmtId="0" fontId="6" fillId="6" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>',
        # 7: body even
        '<xf numFmtId="0" fontId="0" fillId="7" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center" wrapText="1"/></xf>',
        # 8: body odd
        '<xf numFmtId="0" fontId="0" fillId="8" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center" wrapText="1"/></xf>',
        # 9: body bold center even
        '<xf numFmtId="0" fontId="7" fillId="7" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>',
        # 10: body bold center odd
        '<xf numFmtId="0" fontId="7" fillId="8" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>',
        # 11: high coral
        '<xf numFmtId="0" fontId="8" fillId="9" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>',
        # 12: med amber
        '<xf numFmtId="0" fontId="9" fillId="10" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>',
        # 13: low green
        '<xf numFmtId="0" fontId="10" fillId="11" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>',
        # 14: fixed blue
        '<xf numFmtId="0" fontId="11" fillId="12" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>',
        # 15: meal teal
        '<xf numFmtId="0" fontId="12" fillId="13" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>',
        # 16: habit purple
        '<xf numFmtId="0" fontId="13" fillId="14" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>',
        # 17: alert header
        '<xf numFmtId="0" fontId="14" fillId="9" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center" indent="1"/></xf>',
        # 18: alert row
        '<xf numFmtId="0" fontId="15" fillId="15" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="left" vertical="center" wrapText="1"/></xf>',
        # 19: energy high
        '<xf numFmtId="0" fontId="10" fillId="16" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>',
        # 20: energy med
        '<xf numFmtId="0" fontId="9" fillId="10" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>',
        # 21: energy low
        '<xf numFmtId="0" fontId="16" fillId="17" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>',
        # 22: timetable time axis
        '<xf numFmtId="0" fontId="5" fillId="6" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>',
        # 23: timetable sleep block
        '<xf numFmtId="0" fontId="17" fillId="18" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>',
        # 24: timetable fixed other / work
        '<xf numFmtId="0" fontId="7" fillId="19" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>',
        # 25: timetable blank grid slot
        '<xf numFmtId="0" fontId="0" fillId="7" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>',
    ]

    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<fonts count="{len(fonts)}">{"".join(fonts)}</fonts>'
        f'<fills count="{len(fills)}">{"".join(fills)}</fills>'
        f'<borders count="{len(borders)}">{"".join(borders)}</borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        f'<cellXfs count="{len(xfs)}">{"".join(xfs)}</cellXfs>'
        '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
        '</styleSheet>'
    )


def _build_worksheet_xml(
    rows: List[Tuple[Optional[float], List[Tuple[str, int]]]],
    col_widths: List[float],
    merges: Optional[List[str]] = None,
    freeze_row: Optional[int] = None,
    landscape: bool = True,
    tab_selected: bool = False,
    fit_height: int = 0,
) -> str:
    cols_xml = "".join(
        f'<col min="{idx}" max="{idx}" width="{w}" customWidth="1"/>'
        for idx, w in enumerate(col_widths, start=1)
    )

    tab_attr = ' tabSelected="1"' if tab_selected else ""
    freeze_xml = ""
    if freeze_row and freeze_row > 1:
        freeze_xml = (
            f'<sheetViews><sheetView{tab_attr} workbookViewId="0">'
            f'<pane ySplit="{freeze_row - 1}" topLeftCell="A{freeze_row}" activePane="bottomLeft" state="frozen"/>'
            '</sheetView></sheetViews>'
        )
    else:
        freeze_xml = f'<sheetViews><sheetView{tab_attr} workbookViewId="0"/></sheetViews>'

    row_xml_parts: List[str] = []
    for r_idx, (ht, cells) in enumerate(rows, start=1):
        ht_attr = f' ht="{ht:.1f}" customHeight="1"' if ht else ""
        cells_xml: List[str] = []
        for c_idx, (val, style_id) in enumerate(cells, start=1):
            ref = f"{_col_letter(c_idx)}{r_idx}"
            cells_xml.append(
                f'<c r="{ref}" s="{style_id}" t="inlineStr"><is><t xml:space="preserve">{_clean_xml_text(val)}</t></is></c>'
            )
        row_xml_parts.append(f'<row r="{r_idx}"{ht_attr}>{"".join(cells_xml)}</row>')

    merge_xml = ""
    if merges:
        merge_xml = f'<mergeCells count="{len(merges)}">' + "".join(f'<mergeCell ref="{m}"/>' for m in merges) + "</mergeCells>"

    orient = "landscape" if landscape else "portrait"
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>'
        f"{freeze_xml}"
        '<sheetFormatPr defaultRowHeight="22"/>'
        f"<cols>{cols_xml}</cols>"
        f'<sheetData>{"".join(row_xml_parts)}</sheetData>'
        f"{merge_xml}"
        f'<pageSetup paperSize="9" orientation="{orient}" fitToWidth="1" fitToHeight="{int(fit_height)}"/>'
        "</worksheet>"
    )


def _build_timetable_grid_sheet_xml(
    schedule: ScheduleOutput,
    profile: Optional[CommitmentsProfile],
    hide_sleep: bool = True,
) -> str:
    """Build a visual 2D weekly timetable grid worksheet matching the printable PDF layout."""
    data = _collect_timetable_data(schedule, profile, hide_sleep=hide_sleep)
    ws_dt: datetime = data["ws_dt"]
    total_days: int = data["total_days"]
    start_h: int = data["visible_start_hour"]
    end_h: int = data["visible_end_hour"]
    entries: List[Dict[str, Any]] = data["entries"]

    by_day: Dict[int, List[Dict[str, Any]]] = {d: [] for d in range(total_days)}
    for entry in entries:
        by_day.setdefault(entry["day_idx"], []).append(entry)

    kind_style_map = {
        "ACADEMIC_CLASS": 14,
        "MEAL": 15,
        "FIXED_OTHER": 24,
        "DISRUPTION": 11,
        "STUDY_HIGH": 11,
        "STUDY_MED": 12,
        "STUDY_LOW": 13,
        "HABIT": 16,
    }

    rows: List[Tuple[Optional[float], List[Tuple[str, int]]]] = []
    merges: List[str] = []
    used_merge_cells: set[Tuple[int, int]] = set()

    def _add_merge(r1: int, c1: int, r2: int, c2: int) -> None:
        if r2 < r1 or c2 < c1 or (r1 == r2 and c1 == c2):
            return
        coords = [(r, c) for r in range(r1, r2 + 1) for c in range(c1, c2 + 1)]
        if any(rc in used_merge_cells for rc in coords):
            return
        used_merge_cells.update(coords)
        merges.append(f"{_col_letter(c1)}{r1}:{_col_letter(c2)}{r2}")

    week_count = 2 if data["show_week2"] else 1
    slot_start = start_h * 4
    slot_end = end_h * 4
    num_slots = max(1, slot_end - slot_start)
    row_ht = 13.5 if not hide_sleep else 16.0

    for w_idx in range(week_count):
        w_start_day = w_idx * 7
        w_start_dt = ws_dt + timedelta(days=w_start_day)
        w_end_dt = ws_dt + timedelta(days=w_start_day + 6)
        week_range = f"{w_start_dt.strftime('%d/%m/%Y')} – {w_end_dt.strftime('%d/%m/%Y')}"
        week_prefix = f"Tuần {w_idx + 1}: " if week_count > 1 else "Tuần: "

        banner_r = len(rows) + 1
        rows.append((24.0, [(f"{week_prefix}{week_range}", 3)] + [("", 3)] * 7))
        _add_merge(banner_r, 1, banner_r, 8)

        day_headers = ["Khung giờ"] + [
            f"{_TT_WEEKDAYS_VI[d_off]} ({(ws_dt + timedelta(days=w_start_day + d_off)).strftime('%d/%m')})"
            for d_off in range(7)
        ]
        rows.append((26.0, [(h_txt, 4) for h_txt in day_headers]))

        first_slot_row = len(rows) + 1
        slot_cells: List[List[Tuple[str, int]]] = [
            [("", 22)] + [("", 25)] * 7
            for _ in range(num_slots)
        ]

        for h in range(start_h, end_h):
            s_off = (h - start_h) * 4
            r1 = first_slot_row + s_off
            r2 = r1 + 3
            slot_cells[s_off][0] = (f"{h:02d}:00 - {h + 1:02d}:00", 22)
            _add_merge(r1, 1, r2, 1)

        for d_off in range(7):
            d_abs = w_start_day + d_off
            day_entries = by_day.get(d_abs, [])
            day_tokens: List[Tuple[str, Any]] = []
            for s_idx in range(num_slots):
                abs_slot = slot_start + s_idx
                s_m = abs_slot * 15
                e_m = s_m + 15
                hits = [e for e in day_entries if e["start_min"] < e_m and e["end_min"] > s_m]
                if len(hits) == 1:
                    day_tokens.append(("EV", hits[0]))
                elif len(hits) > 1:
                    day_tokens.append(("MULTI", tuple(hits)))
                elif not hide_sleep:
                    sleep_hit = next(
                        ((seg_s, seg_e) for seg_s, seg_e in data["sleep_segments"] if seg_s < e_m and seg_e > s_m),
                        None,
                    )
                    if sleep_hit is not None:
                        day_tokens.append(("SLEEP", sleep_hit))
                    else:
                        day_tokens.append(("EMPTY", None))
                else:
                    day_tokens.append(("EMPTY", None))

            col0 = 1 + d_off
            col1 = col0 + 1
            s_idx = 0
            while s_idx < num_slots:
                tok_type, tok_val = day_tokens[s_idx]
                if tok_type == "EV":
                    end_idx = s_idx + 1
                    while end_idx < num_slots and day_tokens[end_idx][0] == "EV" and day_tokens[end_idx][1] is tok_val:
                        end_idx += 1
                    st_id = kind_style_map.get(tok_val["kind"], 12)
                    label = f"{tok_val['start_time']}–{tok_val['end_time']}\n{tok_val['title']}"
                    slot_cells[s_idx][col0] = (label, st_id)
                    for k in range(s_idx + 1, end_idx):
                        slot_cells[k][col0] = ("", st_id)
                    if end_idx - s_idx > 1:
                        _add_merge(first_slot_row + s_idx, col1, first_slot_row + end_idx - 1, col1)
                    s_idx = end_idx
                elif tok_type == "SLEEP":
                    end_idx = s_idx + 1
                    while end_idx < num_slots and day_tokens[end_idx][0] == "SLEEP" and day_tokens[end_idx][1] == tok_val:
                        end_idx += 1
                    label = f"🌙 Ngủ {_fmt_min(tok_val[0])}–{_fmt_min(tok_val[1])}"
                    slot_cells[s_idx][col0] = (label, 23)
                    for k in range(s_idx + 1, end_idx):
                        slot_cells[k][col0] = ("", 23)
                    if end_idx - s_idx > 1:
                        _add_merge(first_slot_row + s_idx, col1, first_slot_row + end_idx - 1, col1)
                    s_idx = end_idx
                elif tok_type == "MULTI":
                    label = "\n".join(f"{e['start_time']}–{e['end_time']} {e['title']}" for e in tok_val)
                    st_id = kind_style_map.get(tok_val[0]["kind"], 12)
                    slot_cells[s_idx][col0] = (label, st_id)
                    s_idx += 1
                else:
                    s_idx += 1

        for row_cells in slot_cells:
            rows.append((row_ht, row_cells))

        if w_idx < week_count - 1:
            rows.append((12.0, [("", 0)] * 8))

    return _build_worksheet_xml(
        rows,
        col_widths=[14, 24, 24, 24, 24, 24, 24, 24],
        merges=merges,
        freeze_row=3,
        landscape=True,
        tab_selected=True,
        fit_height=1 if week_count == 1 else 0,
    )


def export_to_xlsx(
    schedule: ScheduleOutput,
    profile: Optional[CommitmentsProfile] = None,
    tasks: Optional[List[Task]] = None,
    *,
    hide_sleep: bool = True,
) -> bytes:
    """Export a richly styled, human-language 3-sheet Excel (.xlsx) workbook (Timetable grid first)."""
    data = _collect_human_schedule_data(schedule, profile, tasks)
    bio = _collect_human_biorhythm_data(profile, schedule, tasks)

    kind_to_badge_xf = {
        "STUDY_HIGH": 11,
        "STUDY_MED": 12,
        "STUDY_LOW": 13,
        "FIXED": 14,
        "MEAL": 15,
        "HABIT": 16,
    }

    # --- Sheet 1: Lịch Trình Tuần ---
    s1_rows: List[Tuple[Optional[float], List[Tuple[str, int]]]] = []
    s1_merges: List[str] = ["A1:H1", "A2:H2"]

    s1_rows.append((34.0, [("LỊCH TRÌNH HỌC TẬP & LÀM VIỆC TUẦN — SMARTSCHEDULE", 1)] + [("", 1)] * 7))
    s1_rows.append((
        24.0,
        [(
            f"Thời gian áp dụng: {data['date_range_vi']}  |  Giấc ngủ bảo vệ: {data['sleep_start']} – {data['sleep_end']} ({data['sleep_hours']} giờ/đêm)  |  Gu học tập: {bio['chronotype_vi']}",
            2,
        )] + [("", 2)] * 7,
    ))
    s1_rows.append((10.0, [("", 0)] * 8))

    # Row 4 & 5: Summary KPI strip across pairs of columns
    s1_merges.extend(["A4:B4", "C4:D4", "E4:F4", "G4:H4", "A5:B5", "C5:D5", "E5:F5", "G5:H5"])
    s1_rows.append((20.0, [
        ("TỔNG GIỜ TỰ HỌC", 5), ("", 5),
        ("SỐ BUỔI TỰ HỌC", 5), ("", 5),
        ("LỊCH CỐ ĐỊNH & BỮA ĂN", 5), ("", 5),
        ("VIỆC CHƯA ĐỦ CHỖ", 5), ("", 5),
    ]))
    s1_rows.append((25.0, [
        (data["total_study_vi"], 6), ("", 6),
        (f"{data['study_sessions']} buổi đã xếp", 6), ("", 6),
        (f"{data['fixed_count']} lịch học/làm · {data['meal_count']} bữa ăn", 6), ("", 6),
        ("Không có" if not data["unplaced"] else f"{len(data['unplaced'])} việc cần lưu ý", 6), ("", 6),
    ]))
    s1_rows.append((10.0, [("", 0)] * 8))

    # Row 7: Table header
    headers = [
        "Thứ & Ngày",
        "Khung giờ",
        "Thời lượng",
        "Công việc / Hoạt động",
        "Phân loại",
        "Mức độ ưu tiên",
        "Nhịp tập trung",
        "Ghi chú gợi ý",
    ]
    s1_rows.append((28.0, [(h, 4) for h in headers]))

    if not data["events"]:
        s1_merges.append("A8:H8")
        s1_rows.append((28.0, [("Chưa có lịch trình nào được xếp trong tuần này.", 7)] + [("", 7)] * 7))
    else:
        for idx, ev in enumerate(data["events"]):
            is_odd = idx % 2 == 1
            body_xf = 8 if is_odd else 7
            center_bold_xf = 10 if is_odd else 9
            badge_xf = kind_to_badge_xf.get(ev["kind"], body_xf)
            est_lines = max(1, math.ceil(len(ev["note_vi"]) / 38), math.ceil(len(ev["title"]) / 28))
            row_ht = max(24.0, 16.0 + est_lines * 13.0)
            s1_rows.append((
                row_ht,
                [
                    (ev["day_label"], center_bold_xf),
                    (ev["time_range"], center_bold_xf),
                    (ev["duration_vi"], center_bold_xf),
                    (ev["title"], 9 if not ev["is_fixed"] else body_xf),
                    (ev["category_vi"], badge_xf),
                    (ev["priority_vi"], badge_xf if ev["kind"] == "STUDY_HIGH" else body_xf),
                    (ev["cognitive_vi"], body_xf),
                    (ev["note_vi"], body_xf),
                ],
            ))

    if data["unplaced"]:
        blank_r = len(s1_rows) + 1
        s1_rows.append((12.0, [("", 0)] * 8))
        head_r = blank_r + 1
        s1_merges.append(f"A{head_r}:H{head_r}")
        s1_rows.append((26.0, [(f"CÔNG VIỆC CHƯA ĐỦ CHỖ TRONG TUẦN ({len(data['unplaced'])} việc cần cân nhắc)", 17)] + [("", 17)] * 7))
        for u in data["unplaced"]:
            r_num = len(s1_rows) + 1
            s1_merges.append(f"B{r_num}:C{r_num}")
            s1_merges.append(f"D{r_num}:E{r_num}")
            s1_merges.append(f"F{r_num}:H{r_num}")
            s1_rows.append((
                26.0,
                [
                    (u["title"], 18),
                    (f"Thời lượng: {u['duration_vi']}", 18),
                    ("", 18),
                    (f"Hạn chót: {u['deadline_vi']}", 18),
                    ("", 18),
                    (u["reason_vi"], 18),
                    ("", 18),
                    ("", 18),
                ],
            ))

    sheet1_xml = _build_worksheet_xml(
        s1_rows,
        col_widths=[22, 16, 15, 32, 22, 19, 22, 42],
        merges=s1_merges,
        freeze_row=8,
        landscape=True,
    )

    # --- Sheet 2: Nhịp Sinh Học & Thói Quen ---
    s2_rows: List[Tuple[Optional[float], List[Tuple[str, int]]]] = []
    s2_merges: List[str] = ["A1:D1", "A2:D2", "A4:D4", "A11:D11"]

    s2_rows.append((34.0, [("HỒ SƠ NHỊP SINH HỌC & THÓI QUEN HỌC TẬP", 1), ("", 1), ("", 1), ("", 1)]))
    s2_rows.append((24.0, [(f"Tóm tắt: {bio['chronotype_vi']} · Ngủ {bio['sleep_start']} – {bio['sleep_end']} ({bio['sleep_hours']} giờ/đêm)", 2), ("", 2), ("", 2), ("", 2)]))
    s2_rows.append((10.0, [("", 0)] * 4))

    s2_rows.append((25.0, [("1. GU HỌC TẬP & CHĂM SÓC GIẤC NGỦ", 3), ("", 3), ("", 3), ("", 3)]))
    s2_rows.append((26.0, [("Khía cạnh", 4), ("Mô tả đời thường", 4), ("Ý nghĩa với lịch học", 4), ("Trạng thái", 4)]))

    profile_pairs = [
        ("Khung giờ vàng", bio["chronotype_vi"], "Bài tập khó và ôn thi sẽ được ưu tiên xếp vào khung giờ này", "Đã áp dụng"),
        ("Giờ ngủ bảo vệ", f"{bio['sleep_start']} – {bio['sleep_end']} ({bio['sleep_hours']} giờ/đêm)", "Khóa cứng hoàn toàn, cộng thêm 15 phút đệm sau khi thức dậy", "Luôn bảo vệ"),
        ("Độ dài mỗi phiên học", bio["work_rhythm_vi"], "Bài dài tự động chia thành nhiều phiên vừa sức", "Tối ưu tập trung"),
        ("Thói quen ước lượng", bio["estimate_vi"], "Giúp lịch không bị sít sao hay trễ dây chuyền cuối ngày", "Tự động cân chỉnh"),
        ("Cách chạy deadline", bio["pacing_vi"], "Phân bổ tiến độ các ngày theo đúng phong cách làm việc của bạn", "Theo thói quen"),
    ]
    for idx, (k, v, desc, st) in enumerate(profile_pairs):
        bxf = 8 if idx % 2 else 7
        s2_rows.append((30.0, [(k, 9 if idx % 2 == 0 else 10), (v, bxf), (desc, bxf), (st, 13)]))

    s2_rows.append((12.0, [("", 0)] * 4))
    sec2_r = len(s2_rows) + 1
    s2_merges.append(f"A{sec2_r}:D{sec2_r}")
    s2_rows.append((25.0, [("2. MỨC NĂNG LƯỢNG TRONG NGÀY (24 GIỜ)", 3), ("", 3), ("", 3), ("", 3)]))
    s2_rows.append((26.0, [("Khung giờ", 4), ("Độ tỉnh táo", 4), ("Gợi ý hoạt động phù hợp", 4), ("Mức năng lượng", 4)]))

    for p in bio["periods"]:
        lvl = p["level"]
        exf = 19 if lvl >= 3 else (20 if lvl == 2 else 21)
        sug = (
            "Học môn khó, giải đề thi, làm đồ án cần tập trung sâu"
            if lvl >= 3
            else ("Đọc tài liệu, làm bài tập nhẹ nhàng, chuẩn bị bài" if lvl == 2 else "Nghỉ ngơi, ngủ đủ giấc hoặc sinh hoạt nhẹ")
        )
        bar_txt = f"{p['pct']}% · {'Cao' if lvl >= 3 else ('Vừa' if lvl == 2 else 'Dịu')}"
        s2_rows.append((28.0, [(p["label"], 9), (p["word_vi"], exf), (sug, 7), (bar_txt, exf)]))

    if bio["habits"] or bio["meals"]:
        s2_rows.append((12.0, [("", 0)] * 4))
        sec3_r = len(s2_rows) + 1
        s2_merges.append(f"A{sec3_r}:D{sec3_r}")
        s2_rows.append((25.0, [("3. BỮA ĂN & THÓI QUEN CÁ NHÂN", 3), ("", 3), ("", 3), ("", 3)]))
        s2_rows.append((26.0, [("Tên hoạt động", 4), ("Tần suất / Giờ cố định", 4), ("Thời lượng", 4), ("Khung giờ ưu tiên", 4)]))
        for m in bio["meals"]:
            s2_rows.append((24.0, [(m["title"], 9), (f"Hằng ngày · {m['time']}", 15), ("Cố định", 15), ("Bảo vệ bữa ăn", 15)]))
        for h in bio["habits"]:
            s2_rows.append((24.0, [(h["name"], 9), (h["freq"], 16), (h["duration"], 16), (h["window"], 16)]))

    sheet2_xml = _build_worksheet_xml(
        s2_rows,
        col_widths=[28, 36, 44, 24],
        merges=s2_merges,
        freeze_row=None,
        landscape=True,
    )

    sheet3_xml = _build_timetable_grid_sheet_xml(schedule, profile, hide_sleep=hide_sleep)

    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/worksheets/sheet3.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        '</Types>'
    )
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        '</Relationships>'
    )
    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<bookViews><workbookView activeTab="0"/></bookViews>'
        '<sheets>'
        '<sheet name="Thoi Khoa Bieu" sheetId="3" r:id="rId4"/>'
        '<sheet name="Lich Trinh Tuan" sheetId="1" r:id="rId1"/>'
        '<sheet name="Nhip Sinh Hoc" sheetId="2" r:id="rId2"/>'
        '</sheets>'
        '</workbook>'
    )
    wb_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>'
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        '<Relationship Id="rId4" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet3.xml"/>'
        '</Relationships>'
    )

    out_buf = io.BytesIO()
    with zipfile.ZipFile(out_buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types.encode("utf-8"))
        zf.writestr("_rels/.rels", root_rels.encode("utf-8"))
        zf.writestr("xl/workbook.xml", workbook_xml.encode("utf-8"))
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels.encode("utf-8"))
        zf.writestr("xl/styles.xml", _xlsx_styles_xml().encode("utf-8"))
        zf.writestr("xl/worksheets/sheet1.xml", sheet1_xml.encode("utf-8"))
        zf.writestr("xl/worksheets/sheet2.xml", sheet2_xml.encode("utf-8"))
        zf.writestr("xl/worksheets/sheet3.xml", sheet3_xml.encode("utf-8"))
    return out_buf.getvalue()


# ============================================================================
# 2. VECTOR PDF RENDERER HELPERS (PyMuPDF Story + Embedded SVG Charts)
# ============================================================================

def _render_html_story_to_pdf(
    html_text: str,
    width: float,
    height: float,
    margin_x: float = 28.0,
    margin_y: float = 26.0,
) -> bytes:
    if pymupdf is None:
        raise RuntimeError("Thiếu thư viện PyMuPDF (pymupdf). Vui lòng dùng nút 'In / Xuất PDF (Thời khóa biểu)' hoặc cài pymupdf.")
    story = pymupdf.Story(html=html_text)
    buf = io.BytesIO()
    writer = pymupdf.DocumentWriter(buf)
    mediabox = pymupdf.Rect(0, 0, width, height)
    where = pymupdf.Rect(margin_x, margin_y, width - margin_x, height - margin_y)
    more = True
    while more:
        dev = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(dev, pymupdf.Identity)
        writer.end_page()
    writer.close()

    doc = pymupdf.open(stream=buf.getvalue(), filetype="pdf")
    doc.subset_fonts()
    optimized = doc.tobytes(garbage=4, deflate=True)
    doc.close()
    return optimized


def _card_colors(kind: str) -> Tuple[str, str, str]:
    """Return `(bg_hex, border_hex, tag_text)` in Botanical palette."""
    return {
        "STUDY_HIGH": ("#FDECEC", "#D46256", "Tập trung cao"),
        "STUDY_MED": ("#FEF6E6", "#D4952A", "Việc vừa"),
        "STUDY_LOW": ("#EAF7EE", "#359464", "Việc nhẹ"),
        "FIXED": ("#EBF3FE", "#3B7DDD", "Lớp học / Cố định"),
        "MEAL": ("#E8F5F4", "#3A8D8D", "Bữa ăn"),
        "HABIT": ("#F3EEFD", "#7C5AC2", "Thói quen"),
    }.get(kind, ("#F4F9F2", "#2E6F40", "Hoạt động"))


def export_schedule_to_pdf(
    schedule: ScheduleOutput,
    profile: Optional[CommitmentsProfile] = None,
    tasks: Optional[List[Task]] = None,
) -> bytes:
    """
    Export an aesthetic A4 Landscape PDF presenting the weekly timetable
    visually across 7-day columns in warm Botanical human language.
    """
    if pymupdf is None:
        raise RuntimeError("Thiếu thư viện PyMuPDF (pymupdf). Vui lòng dùng nút 'In / Xuất PDF (Thời khóa biểu)' hoặc cài pymupdf.")
    data = _collect_human_schedule_data(schedule, profile, tasks)
    bio = _collect_human_biorhythm_data(profile, schedule, tasks)
    ws_dt = data["ws_dt"]

    unplaced_html = ""
    if data["unplaced"]:
        items = "".join(
            f'<li><b>{html.escape(u["title"])}</b> ({html.escape(u["duration_vi"])} · hạn {html.escape(u["deadline_vi"])}) — {html.escape(u["reason_vi"])}</li>'
            for u in data["unplaced"]
        )
        unplaced_html = (
            f'<div class="alert-box">'
            f'<div class="alert-title">Việc cần lưu ý thêm ({len(data["unplaced"])} việc chưa đủ giờ trống trước hạn)</div>'
            f'<ul>{items}</ul>'
            f"</div>"
        )

    hero_html = f"""
  <div class="hero">
    <table class="hero-table"><tr>
      <td>
        <div class="hero-title">Lịch Trình Học Tập &amp; Làm Việc Tuần</div>
        <div class="hero-sub">Kỳ lập lịch: {html.escape(data["date_range_vi"])} · Giờ ngủ bảo vệ: {html.escape(data["sleep_start"])} – {html.escape(data["sleep_end"])} ({data["sleep_hours"]} tiếng/đêm) · {html.escape(bio["chronotype_vi"])}</div>
      </td>
      <td class="kpi-cell">
        <span class="kpi-pill"><div class="kpi-lbl">Tổng giờ tự học</div><div class="kpi-val">{html.escape(data["total_study_vi"])} ({data["study_sessions"]} buổi)</div></span>
        <span class="kpi-pill"><div class="kpi-lbl">Lịch cố định &amp; Ăn</div><div class="kpi-val">{data["fixed_count"]} ca · {data["meal_count"]} bữa</div></span>
      </td>
    </tr></table>
  </div>"""

    legend_html = """
  <table class="legend-tbl"><tr>
    <td style="text-align:left;font-weight:bold;">Chú giải:</td>
    <td><span class="swatch" style="color:#d46256;">■</span> Tập trung cao</td>
    <td><span class="swatch" style="color:#d4952a;">■</span> Việc vừa</td>
    <td><span class="swatch" style="color:#359464;">■</span> Việc nhẹ</td>
    <td><span class="swatch" style="color:#3b7ddd;">■</span> Lớp học / Cố định</td>
    <td><span class="swatch" style="color:#3a8d8d;">■</span> Bữa ăn</td>
    <td><span class="swatch" style="color:#7c5ac2;">■</span> Thói quen</td>
  </tr></table>"""

    style_block = """<style>
body { font-family: sans-serif; color: #1b2a21; margin: 0; font-size: 8.5pt; line-height: 1.35; }
.hero { background: #f3f9f4; border: 1pt solid #cfe0d4; border-left: 5pt solid #2e6f40; border-radius: 6pt; padding: 8pt 12pt; margin-bottom: 8pt; }
.hero-table { width: 100%; border-collapse: collapse; }
.hero-title { font-size: 14pt; font-weight: bold; color: #2e6f40; margin: 0 0 2pt 0; }
.hero-sub { font-size: 8.3pt; color: #435c4b; margin: 0; }
.kpi-cell { text-align: right; vertical-align: middle; }
.kpi-pill { display: inline-block; background: #ffffff; border: 1pt solid #cfe0d4; border-radius: 5pt; padding: 3pt 7pt; margin-left: 5pt; text-align: left; }
.kpi-lbl { font-size: 6.8pt; color: #5a7262; text-transform: uppercase; }
.kpi-val { font-size: 9pt; font-weight: bold; color: #1b2a21; }
.week-subhead { font-size: 9.5pt; font-weight: bold; color: #2e6f40; margin: 3pt 0 4pt 0; }
.week-grid { width: 100%; border-collapse: collapse; table-layout: fixed; }
.week-grid th { background: #2e6f40; color: #ffffff; padding: 4pt 3pt; border: 0.7pt solid #cfe0d4; text-align: center; vertical-align: middle; }
.day-name { font-size: 8.5pt; font-weight: bold; }
.day-date { font-size: 7.2pt; color: #dceee1; }
.day-col { vertical-align: top; padding: 3.5pt; border: 0.7pt solid #cfe0d4; background: #ffffff; }
.ev-card { border-radius: 3pt; padding: 3pt 4pt; margin-bottom: 3pt; }
.ev-time { font-size: 6.9pt; font-weight: bold; color: #264231; }
.ev-title { font-size: 7.6pt; font-weight: bold; color: #1b2a21; margin-top: 0.8pt; }
.ev-meta { font-size: 6.5pt; color: #4a6353; margin-top: 0.8pt; }
.empty-day { color: #7a8f81; font-size: 7.5pt; text-align: center; padding: 14pt 2pt; font-style: italic; }
.legend-tbl { width: 100%; border-collapse: collapse; margin-top: 6pt; background: #f8fbf9; border: 0.7pt solid #cfe0d4; }
.legend-tbl td { padding: 4pt 6pt; font-size: 7.5pt; color: #384f40; text-align: center; border: none; }
.swatch { font-weight: bold; font-size: 9pt; }
.alert-box { margin-top: 6pt; background: #fff5f5; border: 0.8pt solid #f1b8b5; border-left: 4pt solid #d46256; border-radius: 5pt; padding: 5pt 9pt; }
.alert-title { font-weight: bold; color: #9b2c2c; font-size: 8.3pt; margin-bottom: 2pt; }
.alert-box ul { margin: 0; padding-left: 13pt; color: #7f1d1d; font-size: 7.6pt; }
</style>"""

    merged_doc = pymupdf.open()
    num_weeks = 2 if data["horizon_days"] > 7 else 1

    for w_idx in range(num_weeks):
        start_d = w_idx * 7
        end_d = start_d + 7
        w_start_dt = ws_dt + timedelta(days=start_d)
        w_end_dt = ws_dt + timedelta(days=end_d - 1)
        week_title = (
            f"Tuần {w_idx + 1} ({w_start_dt.strftime('%d/%m')} – {w_end_dt.strftime('%d/%m/%Y')})"
            if num_weeks > 1
            else f"Tuần {w_start_dt.strftime('%d/%m')} – {w_end_dt.strftime('%d/%m/%Y')}"
        )

        head_cells = []
        body_cells = []
        for d in range(start_d, end_d):
            dt = ws_dt + timedelta(days=d)
            day_events = [ev for ev in data["events"] if ev["day_idx"] == d]
            head_cells.append(
                f'<th style="width:14.28%;">'
                f'<div class="day-name">{html.escape(WEEKDAYS_VI[dt.weekday()])}</div>'
                f'<div class="day-date">{dt.strftime("%d/%m")}</div>'
                f"</th>"
            )
            if not day_events:
                body_cells.append(
                    '<td class="day-col"><div class="empty-day">Trống cả ngày<br/>(Thoải mái nghỉ ngơi)</div></td>'
                )
            else:
                cards: List[str] = []
                for ev in day_events:
                    bg, bdr, tag = _card_colors(ev["kind"])
                    cards.append(
                        f'<div class="ev-card" style="background:{bg};border-left:3pt solid {bdr};">'
                        f'<div class="ev-time">{html.escape(ev["time_range"])}</div>'
                        f'<div class="ev-title">{html.escape(ev["title"])}</div>'
                        f'<div class="ev-meta">{html.escape(tag)} · {html.escape(ev["duration_vi"])}</div>'
                        f"</div>"
                    )
                body_cells.append(f'<td class="day-col">{"".join(cards)}</td>')

        is_last = w_idx == num_weeks - 1
        week_html = (
            f'<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8">{style_block}</head><body>'
            f'{hero_html if w_idx == 0 else ""}'
            f'<div class="week-subhead">{html.escape(week_title)}</div>'
            f'<table class="week-grid"><thead><tr>{"".join(head_cells)}</tr></thead>'
            f'<tbody><tr>{"".join(body_cells)}</tr></tbody></table>'
            f'{legend_html}'
            f'{unplaced_html if is_last else ""}'
            f'</body></html>'
        )
        # Render each week independently so PyMuPDF Story never bleeds cell backgrounds across page breaks
        week_pdf = _render_html_story_to_pdf(week_html, width=842.0, height=595.0, margin_x=22.0, margin_y=20.0)
        w_doc = pymupdf.open(stream=week_pdf, filetype="pdf")
        merged_doc.insert_pdf(w_doc)
        w_doc.close()

    merged_doc.subset_fonts()
    out_bytes = merged_doc.tobytes(garbage=4, deflate=True)
    merged_doc.close()
    return out_bytes


# ============================================================================
# 3. BIORHYTHM SIMULATION PDF EXPORTER (A4 Portrait + Vector 24h Energy Wave)
# ============================================================================

def _build_biorhythm_wave_svg(bio: Dict[str, Any]) -> bytes:
    """Build a crisp vector 24h energy wave chart with sleep shade & peak zones."""
    ep = bio["energy_profile"]
    w, h = 535, 184
    pad_l, pad_r, pad_t, pad_b = 42, 16, 26, 34
    cw = w - pad_l - pad_r
    ch = h - pad_t - pad_b

    def x_at(hour: float) -> float:
        return pad_l + (hour / 24.0) * cw

    def y_at(level: float) -> float:
        # level in [1..3] -> map cleanly inside chart area
        norm = max(0.0, min(1.0, (level - 0.6) / 2.6))
        return pad_t + ch - norm * ch

    # Sleep bands (split across midnight if overnight)
    s_min = parse_time_to_slot_offset(bio["sleep_start"], is_end_or_deadline=False) * 15
    e_min = parse_time_to_slot_offset(bio["sleep_end"], is_end_or_deadline=False) * 15
    sleep_segs: List[Tuple[float, float]] = []
    if s_min > e_min:
        sleep_segs.append((0.0, e_min / 60.0))
        sleep_segs.append((s_min / 60.0, 24.0))
    else:
        sleep_segs.append((s_min / 60.0, e_min / 60.0))

    sleep_rects = "".join(
        f'<rect x="{x_at(a):.1f}" y="{pad_t}" width="{max(2.0, x_at(b) - x_at(a)):.1f}" height="{ch}" fill="#e6edf9" opacity="0.85"/>'
        for a, b in sleep_segs
    )

    # Peak highlight bands (hourly level >= 3 outside sleep)
    peak_rects: List[str] = []
    for hr in range(24):
        if ep.level_for_hour(hr) >= 3:
            in_sleep = any(a <= hr + 0.5 <= b for a, b in sleep_segs)
            if not in_sleep:
                peak_rects.append(
                    f'<rect x="{x_at(hr):.1f}" y="{pad_t}" width="{cw / 24.0:.1f}" height="{ch}" fill="#dcf2e3" opacity="0.72"/>'
                )

    # Smooth polyline/curve across 24 hours
    pts: List[Tuple[float, float]] = []
    for hr in range(25):
        lvl = ep.level_for_hour(hr % 24)
        in_sleep = any(a <= (hr % 24) + 0.2 <= b for a, b in sleep_segs)
        eff = 0.85 if in_sleep else float(lvl)
        pts.append((x_at(hr), y_at(eff)))

    path_d = f"M {pts[0][0]:.1f} {pts[0][1]:.1f}"
    for i in range(1, len(pts)):
        x0, y0 = pts[i - 1]
        x1, y1 = pts[i]
        cx = (x0 + x1) / 2.0
        path_d += f" C {cx:.1f} {y0:.1f}, {cx:.1f} {y1:.1f}, {x1:.1f} {y1:.1f}"

    area_d = path_d + f" L {x_at(24):.1f} {pad_t + ch:.1f} L {x_at(0):.1f} {pad_t + ch:.1f} Z"

    # Overlaid simulated study blocks (small rounded pills along bottom band)
    sim_pills: List[str] = []
    for sb in bio.get("sim_blocks", []):
        xa = x_at(sb["start_min"] / 60.0)
        xb = x_at(sb["end_min"] / 60.0)
        fill_c = "#d46256" if sb["cog"] >= 3 else ("#d4952a" if sb["cog"] == 2 else "#359464")
        sim_pills.append(
            f'<rect x="{xa:.1f}" y="{pad_t + ch - 11:.1f}" width="{max(4.0, xb - xa):.1f}" height="7" rx="3" fill="{fill_c}" opacity="0.9"/>'
        )

    grid_lines = "".join(
        f'<line x1="{x_at(hr):.1f}" y1="{pad_t}" x2="{x_at(hr):.1f}" y2="{pad_t + ch}" stroke="#e3ece6" stroke-width="0.8"/>'
        f'<text x="{x_at(hr):.1f}" y="{pad_t + ch + 11:.1f}" text-anchor="middle" font-size="8.2" fill="#5a7262" font-family="sans-serif">{hr:02d}h</text>'
        for hr in (0, 3, 6, 9, 12, 15, 18, 21, 24)
    )

    y_labels = (
        f'<text x="6" y="{y_at(3.0) + 3:.1f}" font-size="8" fill="#1e6b3a" font-family="sans-serif">Đỉnh</text>'
        f'<text x="6" y="{y_at(2.0) + 3:.1f}" font-size="8" fill="#8a5300" font-family="sans-serif">Vừa</text>'
        f'<text x="6" y="{y_at(1.0) + 3:.1f}" font-size="8" fill="#5a7262" font-family="sans-serif">Nghỉ</text>'
    )

    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
        f'<rect x="0" y="0" width="{w}" height="{h}" rx="8" fill="#fbfdfb" stroke="#cfe0d4" stroke-width="1"/>'
        f'{sleep_rects}{"".join(peak_rects)}{grid_lines}'
        f'<line x1="{pad_l}" y1="{pad_t + ch}" x2="{w - pad_r}" y2="{pad_t + ch}" stroke="#b8cbbd" stroke-width="1"/>'
        f'{y_labels}'
        f'<path d="{area_d}" fill="#2e6f40" opacity="0.14"/>'
        f'<path d="{path_d}" fill="none" stroke="#2e6f40" stroke-width="2.5"/>'
        f'{"".join(sim_pills)}'
        f'<text x="{pad_l}" y="15" font-size="8.4" font-weight="bold" fill="#2e6f40" font-family="sans-serif">'
        f'Đường cong tỉnh táo 24 giờ (Xanh lá nhạt: Giờ vàng · Xanh tím: Giờ ngủ bảo vệ)</text>'
        f'<text x="{pad_l}" y="{h - 7}" font-size="7.6" fill="#5a7262" font-family="sans-serif">'
        f'Các thanh nhỏ sát trục đáy: Mô phỏng khung giờ các buổi tự học đang được xếp trong ngày</text>'
        f'</svg>'
    )
    return svg.encode("utf-8")


def export_biorhythm_to_pdf(
    profile: Optional[CommitmentsProfile] = None,
    tasks: Optional[List[Task]] = None,
    schedule: Optional[ScheduleOutput] = None,
) -> bytes:
    """
    Export an aesthetic A4 Portrait PDF simulating the user's 24h Biorhythm,
    energy zones, sleep protection, habits, and personalized advice in human language.
    """
    if pymupdf is None:
        raise RuntimeError("Thiếu thư viện PyMuPDF (pymupdf). Vui lòng dùng nút 'In / Xuất PDF (Thời khóa biểu)' hoặc cài pymupdf.")
    bio = _collect_human_biorhythm_data(profile, schedule, tasks)

    period_html = ""
    for p in bio["periods"]:
        lvl = p["level"]
        if lvl == 0:
            bar_col, badge_bg, badge_fg = "#6482b8", "#e6edf9", "#2c4a7a"
        elif lvl >= 3:
            bar_col, badge_bg, badge_fg = "#2e6f40", "#eaf7ee", "#1e6b3a"
        elif lvl == 2:
            bar_col, badge_bg, badge_fg = "#d4952a", "#fef6e6", "#8a5300"
        else:
            bar_col, badge_bg, badge_fg = "#7b9384", "#f1f5f2", "#4a6353"
        period_html += (
            f'<tr>'
            f'<td style="width:30%;font-weight:bold;">{html.escape(p["label"])}</td>'
            f'<td style="width:34%;">'
            f'<div class="bar-track"><div class="bar-fill" style="width:{p["pct"]}%;background:{bar_col};"></div></div>'
            f'</td>'
            f'<td style="width:36%;"><span class="pill" style="background:{badge_bg};color:{badge_fg};">{html.escape(p["word_vi"])}</span></td>'
            f'</tr>'
        )

    habits_rows = ""
    for m in bio["meals"]:
        habits_rows += f'<tr><td>🍽️ {html.escape(m["title"])}</td><td>Hằng ngày</td><td>{html.escape(m["time"])}</td><td>Khung bữa ăn được khóa cứng</td></tr>'
    for h in bio["habits"]:
        habits_rows += f'<tr><td>🔁 {html.escape(h["name"])}</td><td>{html.escape(h["freq"])}</td><td>{html.escape(h["duration"])}</td><td>{html.escape(h["window"])}</td></tr>'
    if not habits_rows:
        habits_rows = '<tr><td colspan="4" style="text-align:center;color:#6b8072;font-style:italic;">Chưa thêm bữa ăn hoặc thói quen lặp cá nhân</td></tr>'

    tips_html = "".join(f'<li>{html.escape(t)}</li>' for t in bio["tips"])

    # Leave an exact vertical spacer box (184pt high) where the vector SVG wave is composited onto page 1
    html_doc = f"""<!DOCTYPE html>
<html lang="vi"><head><meta charset="utf-8"><style>
body {{ font-family: sans-serif; color: #1b2a21; margin: 0; font-size: 9pt; line-height: 1.42; }}
.hero {{ background: #f3f9f4; border: 1pt solid #cfe0d4; border-left: 5pt solid #2e6f40; border-radius: 7pt; padding: 12pt 14pt; margin-bottom: 10pt; }}
.hero h1 {{ margin: 0 0 4pt 0; font-size: 15.5pt; color: #2e6f40; }}
.hero p {{ margin: 0; font-size: 9.2pt; color: #384f40; }}
.chart-slot {{ height: 184pt; margin-bottom: 10pt; }}
.sec-title {{ font-size: 10.5pt; font-weight: bold; color: #2e6f40; margin: 10pt 0 5pt 0; border-bottom: 1pt solid #dceee1; padding-bottom: 2pt; }}
.grid-2 {{ width: 100%; border-collapse: separate; border-spacing: 6pt; margin: 0 -6pt; }}
.info-card {{ background: #fbfdfb; border: 0.8pt solid #cfe0d4; border-radius: 6pt; padding: 7pt 9pt; width: 50%; vertical-align: top; }}
.info-lbl {{ font-size: 7.6pt; color: #5a7262; font-weight: bold; text-transform: uppercase; margin-bottom: 2pt; }}
.info-val {{ font-size: 9.2pt; font-weight: bold; color: #1b2a21; }}
.tbl {{ width: 100%; border-collapse: collapse; margin-top: 4pt; }}
.tbl th {{ background: #2e6f40; color: #ffffff; text-align: left; padding: 5pt 7pt; font-size: 8.5pt; border: 0.6pt solid #cfe0d4; }}
.tbl td {{ padding: 5pt 7pt; border: 0.6pt solid #cfe0d4; font-size: 8.4pt; vertical-align: middle; }}
.bar-track {{ width: 100%; height: 8pt; background: #e8efe9; border-radius: 4pt; }}
.bar-fill {{ height: 8pt; border-radius: 4pt; }}
.pill {{ display: inline-block; padding: 2pt 6pt; border-radius: 4pt; font-size: 7.8pt; font-weight: bold; }}
.tips-box {{ margin-top: 10pt; background: #f4f9f2; border: 0.8pt solid #cfe0d4; border-radius: 6pt; padding: 8pt 12pt; }}
.tips-box ul {{ margin: 4pt 0 0 0; padding-left: 14pt; }}
.tips-box li {{ margin-bottom: 3pt; font-size: 8.6pt; }}
</style></head>
<body>
  <div class="hero">
    <h1>Hồ Sơ Mô Phỏng Nhịp Sinh Học &amp; Năng Lượng 24 Giờ</h1>
    <p>Phong cách nổi bật: <b>{html.escape(bio["chronotype_vi"])}</b> · Giờ ngủ bảo vệ: <b>{html.escape(bio["sleep_start"])} – {html.escape(bio["sleep_end"])} ({bio["sleep_hours"]} tiếng/đêm)</b></p>
  </div>

  <div class="chart-slot"></div>

  <div class="sec-title">1. Mô phỏng độ tỉnh táo qua 4 buổi trong ngày</div>
  <table class="tbl"><tbody>{period_html}</tbody></table>

  <div class="sec-title">2. Gu học tập &amp; thói quen sắp xếp thời gian</div>
  <table class="grid-2">
    <tr>
      <td class="info-card"><div class="info-lbl">Thời lượng mỗi ca học</div><div class="info-val">{html.escape(bio["work_rhythm_vi"])}</div></td>
      <td class="info-card"><div class="info-lbl">Ước lượng thời gian</div><div class="info-val">{html.escape(bio["estimate_vi"])}</div></td>
    </tr>
    <tr>
      <td class="info-card"><div class="info-lbl">Phong cách chạy hạn chót</div><div class="info-val">{html.escape(bio["pacing_vi"])}</div></td>
      <td class="info-card"><div class="info-lbl">Nhịp nghỉ sau giờ học</div><div class="info-val">{html.escape(bio["recovery_vi"])}</div></td>
    </tr>
  </table>

  <div class="sec-title">3. Bữa ăn được giữ &amp; Thói quen cá nhân</div>
  <table class="tbl">
    <thead><tr><th>Hoạt động</th><th>Tần suất</th><th>Thời gian / Thời lượng</th><th>Ghi chú</th></tr></thead>
    <tbody>{habits_rows}</tbody>
  </table>

  <div class="tips-box">
    <div style="font-weight:bold;color:#2e6f40;font-size:9.3pt;">Gợi ý sắp xếp dành riêng cho bạn</div>
    <ul>{tips_html}</ul>
  </div>
</body></html>"""

    # Render Story first (A4 Portrait 595 x 842), then overlay crisp vector SVG chart into the reserved chart-slot!
    base_pdf = _render_html_story_to_pdf(html_doc, width=595.0, height=842.0, margin_x=30.0, margin_y=26.0)
    doc = pymupdf.open(stream=base_pdf, filetype="pdf")
    svg_doc = pymupdf.open(stream=_build_biorhythm_wave_svg(bio), filetype="svg")
    svg_pdf = pymupdf.open(stream=svg_doc.convert_to_pdf(), filetype="pdf")
    if len(doc) >= 1:
        anchor_hits = doc[0].search_for("1. Mô phỏng độ tỉnh táo")
        if anchor_hits:
            slot_bottom = float(anchor_hits[0].y0) - 10.0
            slot_top = max(84.0, slot_bottom - 182.0)
        else:
            slot_top, slot_bottom = 96.0, 274.0
        chart_rect = pymupdf.Rect(30.0, slot_top, 565.0, slot_bottom)
        doc[0].show_pdf_page(chart_rect, svg_pdf, 0)
    svg_pdf.close()
    svg_doc.close()
    doc.subset_fonts()
    final_bytes = doc.tobytes(garbage=4, deflate=True)
    doc.close()
    return final_bytes


def export_biorhythm_to_printable_html(
    profile: Optional[CommitmentsProfile] = None,
    tasks: Optional[List[Task]] = None,
    schedule: Optional[ScheduleOutput] = None,
) -> str:
    """
    Pure-stdlib fallback producing an A4 Portrait printable HTML report (with inline 24h
    Energy Wave SVG) so users can print or Save as PDF even when PyMuPDF is absent.
    """
    bio = _collect_human_biorhythm_data(profile, schedule, tasks)
    wave_svg = _build_biorhythm_wave_svg(bio).decode("utf-8")

    period_html = ""
    for p in bio["periods"]:
        lvl = p["level"]
        if lvl == 0:
            bar_col, badge_bg, badge_fg = "#6482b8", "#e6edf9", "#2c4a7a"
        elif lvl >= 3:
            bar_col, badge_bg, badge_fg = "#2e6f40", "#eaf7ee", "#1e6b3a"
        elif lvl == 2:
            bar_col, badge_bg, badge_fg = "#d4952a", "#fef6e6", "#8a5300"
        else:
            bar_col, badge_bg, badge_fg = "#7b9384", "#f1f5f2", "#4a6353"
        period_html += (
            "<tr>"
            f'<td style="width:30%;font-weight:700;">{html.escape(p["label"])}</td>'
            '<td style="width:34%;">'
            f'<div class="bar-track"><div class="bar-fill" style="width:{p["pct"]}%;background:{bar_col};"></div></div>'
            "</td>"
            f'<td style="width:36%;"><span class="pill" style="background:{badge_bg};color:{badge_fg};">{html.escape(p["word_vi"])}</span></td>'
            "</tr>"
        )

    habits_rows = ""
    for m in bio["meals"]:
        habits_rows += f'<tr><td>🍽️ {html.escape(m["title"])}</td><td>Hằng ngày</td><td>{html.escape(m["time"])}</td><td>Khung bữa ăn được khóa cứng</td></tr>'
    for h in bio["habits"]:
        habits_rows += f'<tr><td>🔁 {html.escape(h["name"])}</td><td>{html.escape(h["freq"])}</td><td>{html.escape(h["duration"])}</td><td>{html.escape(h["window"])}</td></tr>'
    if not habits_rows:
        habits_rows = '<tr><td colspan="4" style="text-align:center;color:#6b8072;font-style:italic;">Chưa thêm bữa ăn hoặc thói quen lặp cá nhân</td></tr>'

    tips_html = "".join(f"<li>{html.escape(t)}</li>" for t in bio["tips"])

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Hồ Sơ Nhịp Sinh Học — SmartSchedule</title>
  <style>
    @page {{
      size: A4 portrait;
      margin: 10mm;
    }}
    * {{
      box-sizing: border-box;
      -webkit-print-color-adjust: exact !important;
      print-color-adjust: exact !important;
    }}
    body {{
      margin: 0;
      padding: 0;
      font-family: "Segoe UI", "Inter", Arial, sans-serif;
      color: #1b2a21;
      background: #eef3ef;
      font-size: 11px;
      line-height: 1.42;
    }}
    .print-toolbar {{
      position: sticky;
      top: 0;
      z-index: 50;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 8px 16px;
      background: #173b24;
      color: #ffffff;
      box-shadow: 0 2px 10px rgba(0, 0, 0, 0.14);
    }}
    .toolbar-tip {{ font-size: 12px; opacity: 0.92; }}
    .toolbar-actions {{ display: flex; gap: 8px; flex-shrink: 0; }}
    .tb-btn {{
      border: 1px solid rgba(255, 255, 255, 0.25);
      background: rgba(255, 255, 255, 0.12);
      color: #ffffff;
      padding: 6px 12px;
      border-radius: 7px;
      font-size: 12.5px;
      font-weight: 600;
      cursor: pointer;
    }}
    .tb-btn-primary {{ background: #38a169; border-color: #48bb78; }}
    .sheet {{
      max-width: 760px;
      margin: 12px auto;
      padding: 18px 20px;
      background: #ffffff;
      border-radius: 10px;
      box-shadow: 0 4px 18px rgba(15, 23, 42, 0.08);
    }}
    .hero {{
      background: #f3f9f4;
      border: 1px solid #cfe0d4;
      border-left: 5px solid #2e6f40;
      border-radius: 8px;
      padding: 12px 14px;
      margin-bottom: 12px;
    }}
    .hero h1 {{ margin: 0 0 4px 0; font-size: 17px; color: #2e6f40; }}
    .hero p {{ margin: 0; font-size: 11px; color: #384f40; }}
    .chart-slot {{ margin-bottom: 12px; }}
    .chart-slot svg {{ width: 100%; height: auto; display: block; }}
    .sec-title {{
      font-size: 12px;
      font-weight: 700;
      color: #2e6f40;
      margin: 12px 0 6px 0;
      border-bottom: 1.5px solid #dceee1;
      padding-bottom: 3px;
    }}
    .grid-2 {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 8px;
    }}
    .info-card {{
      background: #fbfdfb;
      border: 1px solid #cfe0d4;
      border-radius: 6px;
      padding: 8px 10px;
    }}
    .info-lbl {{
      font-size: 9.5px;
      color: #5a7262;
      font-weight: 700;
      text-transform: uppercase;
      margin-bottom: 2px;
    }}
    .info-val {{ font-size: 11px; font-weight: 700; color: #1b2a21; }}
    .tbl {{ width: 100%; border-collapse: collapse; margin-top: 4px; }}
    .tbl th {{
      background: #2e6f40;
      color: #ffffff;
      text-align: left;
      padding: 6px 8px;
      font-size: 10.5px;
      border: 1px solid #cfe0d4;
    }}
    .tbl td {{
      padding: 6px 8px;
      border: 1px solid #cfe0d4;
      font-size: 10.5px;
      vertical-align: middle;
    }}
    .bar-track {{ width: 100%; height: 9px; background: #e8efe9; border-radius: 5px; overflow: hidden; }}
    .bar-fill {{ height: 9px; border-radius: 5px; }}
    .pill {{
      display: inline-block;
      padding: 2px 7px;
      border-radius: 4px;
      font-size: 9.5px;
      font-weight: 700;
    }}
    .tips-box {{
      margin-top: 12px;
      background: #f4f9f2;
      border: 1px solid #cfe0d4;
      border-radius: 6px;
      padding: 10px 14px;
    }}
    .tips-box ul {{ margin: 5px 0 0 0; padding-left: 16px; }}
    .tips-box li {{ margin-bottom: 4px; font-size: 10.5px; }}
    @media print {{
      body {{ background: #ffffff; }}
      .print-toolbar {{ display: none !important; }}
      .sheet {{
        margin: 0;
        padding: 0;
        max-width: none;
        border-radius: 0;
        box-shadow: none;
      }}
    }}
  </style>
</head>
<body>
  <div class="print-toolbar">
    <div class="toolbar-tip">
      <strong>Hồ sơ Nhịp sinh học — Sẵn sàng In / Lưu PDF</strong> — Chọn đích <em>"Lưu dưới dạng PDF (Save as PDF)"</em> và bật <em>"Đồ họa nền"</em> để giữ màu.
    </div>
    <div class="toolbar-actions">
      <button type="button" class="tb-btn tb-btn-primary" onclick="window.print()">🖨️ In / Lưu thành PDF</button>
      <button type="button" class="tb-btn" onclick="window.close()">✕ Đóng</button>
    </div>
  </div>
  <main class="sheet">
    <div class="hero">
      <h1>Hồ Sơ Mô Phỏng Nhịp Sinh Học &amp; Năng Lượng 24 Giờ</h1>
      <p>Phong cách nổi bật: <b>{html.escape(bio["chronotype_vi"])}</b> · Giờ ngủ bảo vệ: <b>{html.escape(bio["sleep_start"])} – {html.escape(bio["sleep_end"])} ({bio["sleep_hours"]} tiếng/đêm)</b></p>
    </div>
    <div class="chart-slot">{wave_svg}</div>
    <div class="sec-title">1. Mô phỏng độ tỉnh táo qua 4 buổi trong ngày</div>
    <table class="tbl"><tbody>{period_html}</tbody></table>
    <div class="sec-title">2. Gu học tập &amp; thói quen sắp xếp thời gian</div>
    <div class="grid-2">
      <div class="info-card"><div class="info-lbl">Thời lượng mỗi ca học</div><div class="info-val">{html.escape(bio["work_rhythm_vi"])}</div></div>
      <div class="info-card"><div class="info-lbl">Ước lượng thời gian</div><div class="info-val">{html.escape(bio["estimate_vi"])}</div></div>
      <div class="info-card"><div class="info-lbl">Phong cách chạy hạn chót</div><div class="info-val">{html.escape(bio["pacing_vi"])}</div></div>
      <div class="info-card"><div class="info-lbl">Nhịp nghỉ sau giờ học</div><div class="info-val">{html.escape(bio["recovery_vi"])}</div></div>
    </div>
    <div class="sec-title">3. Bữa ăn được giữ &amp; Thói quen cá nhân</div>
    <table class="tbl">
      <thead><tr><th>Hoạt động</th><th>Tần suất</th><th>Thời gian / Thời lượng</th><th>Ghi chú</th></tr></thead>
      <tbody>{habits_rows}</tbody>
    </table>
    <div class="tips-box">
      <div style="font-weight:700;color:#2e6f40;font-size:11.5px;">Gợi ý sắp xếp dành riêng cho bạn</div>
      <ul>{tips_html}</ul>
    </div>
  </main>
  <script>
    window.addEventListener("load", function () {{
      if (window.name === "SMARTSCHEDULE_AUTOPRINT" || window.location.hash === "#autoprint") {{
        setTimeout(function () {{
          try {{ window.print(); }} catch (e) {{}}
        }}, 250);
      }}
    }});
  </script>
</body>
</html>
"""
