"""
Schedule Exporter Module (baseline_plan.md §7.6 item 9 & §8).
Exports schedules to:
  1. JSON (standardized schedule_output.json & overload_report.json)
  2. CSV (both raw tabular format and Excel-ready Vietnamese weekly timetable)
  3. ICS (RFC 5545 iCalendar format with VTIMEZONE for Google / Apple Calendar / Outlook)
  4. Printable HTML (A4 landscape visual weekly timetable + checklist for PDF printing)
"""

import csv
from datetime import datetime, timedelta, timezone
import html
import io
import json
import re
from typing import Any, Dict, List, Optional, Tuple

from smartschedule.core.models import CommitmentsProfile, FixedEvent, ScheduleBlock, ScheduleOutput, Task
from smartschedule.core.utils import SLOTS_PER_DAY, parse_day_to_index, parse_iso_datetime, parse_time_to_slot_offset

_WEEKDAYS_VI = ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ Nhật"]
_WEEKDAYS_EN = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

_FIXED_CAT_VI: Dict[str, str] = {
    "ACADEMIC_CLASS": "Lớp học",
    "MEAL": "Bữa ăn",
    "WORK": "Làm thêm",
    "WORK_SHIFT": "Làm thêm",
    "MEETING": "Họp / CLB",
    "DISRUPTION": "Bận đột xuất",
    "DISRUPTION_EVENT": "Bận đột xuất",
    "EXAM": "Kỳ thi",
}

_DEADLINE_VI_REPLACEMENTS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bNext\s+Monday\b", re.IGNORECASE), "Thứ 2 tuần sau"),
    (re.compile(r"\bNext\s+Tuesday\b", re.IGNORECASE), "Thứ 3 tuần sau"),
    (re.compile(r"\bNext\s+Wednesday\b", re.IGNORECASE), "Thứ 4 tuần sau"),
    (re.compile(r"\bNext\s+Thursday\b", re.IGNORECASE), "Thứ 5 tuần sau"),
    (re.compile(r"\bNext\s+Friday\b", re.IGNORECASE), "Thứ 6 tuần sau"),
    (re.compile(r"\bNext\s+Saturday\b", re.IGNORECASE), "Thứ 7 tuần sau"),
    (re.compile(r"\bNext\s+Sunday\b", re.IGNORECASE), "Chủ Nhật tuần sau"),
    (re.compile(r"\bMonday\b", re.IGNORECASE), "Thứ 2"),
    (re.compile(r"\bTuesday\b", re.IGNORECASE), "Thứ 3"),
    (re.compile(r"\bWednesday\b", re.IGNORECASE), "Thứ 4"),
    (re.compile(r"\bThursday\b", re.IGNORECASE), "Thứ 5"),
    (re.compile(r"\bFriday\b", re.IGNORECASE), "Thứ 6"),
    (re.compile(r"\bSaturday\b", re.IGNORECASE), "Thứ 7"),
    (re.compile(r"\bSunday\b", re.IGNORECASE), "Chủ Nhật"),
)

_VTIMEZONE_VN = (
    "BEGIN:VTIMEZONE",
    "TZID:Asia/Ho_Chi_Minh",
    "BEGIN:STANDARD",
    "DTSTART:19700101T000000",
    "TZOFFSETFROM:+0700",
    "TZOFFSETTO:+0700",
    "TZNAME:+07",
    "END:STANDARD",
    "END:VTIMEZONE",
)


def export_to_json(schedule: ScheduleOutput, indent: int = 2) -> str:
    """Serialize ScheduleOutput to formatted JSON string."""
    return json.dumps(schedule.model_dump(), ensure_ascii=False, indent=indent)


def _format_deadline_vi(deadline_str: Optional[str]) -> str:
    """Translate English weekday labels inside a deadline string into concise Vietnamese."""
    text = str(deadline_str or "").strip()
    if not text:
        return "Không giới hạn"
    for pattern, repl in _DEADLINE_VI_REPLACEMENTS:
        text = pattern.sub(repl, text)
    return text


def _parse_hhmm_min(hhmm: Optional[str], default: int = 0) -> int:
    """Parse HH:MM time string into minute offset [0..1440]."""
    raw = str(hhmm or "").strip()
    m = re.match(r"^(\d{1,2}):(\d{2})$", raw)
    if not m:
        return default
    h = int(m.group(1))
    mins = int(m.group(2))
    if h == 24 and mins == 0:
        return 1440
    return max(0, min(1439, h * 60 + mins))


def _fmt_min(total_min: int) -> str:
    """Format minute offset [0..1440] as HH:MM."""
    clamped = max(0, min(1440, int(total_min)))
    if clamped == 1440:
        return "24:00"
    return f"{clamped // 60:02d}:{clamped % 60:02d}"


def _fixed_category_kind(cat: str) -> str:
    """Normalize a fixed event category to a visual/display bucket."""
    up = str(cat or "").strip().upper()
    if up == "MEAL":
        return "MEAL"
    if up == "ACADEMIC_CLASS":
        return "ACADEMIC_CLASS"
    if up in ("DISRUPTION", "DISRUPTION_EVENT"):
        return "DISRUPTION"
    return "FIXED_OTHER"


def _expand_fixed_for_day(
    fixed_events: List[FixedEvent],
    day_idx: int,
    total_days: int = 7,
) -> List[Dict[str, Any]]:
    """Expand fixed events matching `day_idx` (including overnight spill from previous day)."""
    weekday_en = _WEEKDAYS_EN[day_idx % 7].lower()
    is_next_week = day_idx >= 7
    out: List[Dict[str, Any]] = []

    def _tokens(ev: FixedEvent) -> List[str]:
        if isinstance(ev.day_of_week, list):
            return [str(t or "").strip() for t in ev.day_of_week if str(t or "").strip()]
        return [p.strip() for p in str(ev.day_of_week or "").split(",") if p.strip()]

    def _matches(tok: str, is_one_off: bool, target_day: int) -> bool:
        low = tok.lower()
        target_wd = _WEEKDAYS_EN[target_day % 7].lower()
        target_next = target_day >= 7
        if low == "all":
            return True
        if low.startswith("next "):
            return target_next and low == f"next {target_wd}"
        if is_one_off and target_next:
            return False
        return low == target_wd

    for ev in fixed_events:
        cat_raw = str(ev.category or "ACADEMIC_CLASS").strip().upper()
        is_one_off = cat_raw in ("DISRUPTION", "DISRUPTION_EVENT")
        toks = _tokens(ev)
        s_min = _parse_hhmm_min(ev.start_time, 0)
        e_min = _parse_hhmm_min(ev.end_time, 0)
        overnight = e_min <= s_min and ev.end_time != ev.start_time

        if any(_matches(t, is_one_off, day_idx) for t in toks):
            if overnight:
                out.append({
                    "event": ev,
                    "start_min": s_min,
                    "end_min": 1440,
                    "start_time": _fmt_min(s_min),
                    "end_time": "24:00",
                    "duration_min": 1440 - s_min,
                })
            elif e_min > s_min:
                out.append({
                    "event": ev,
                    "start_min": s_min,
                    "end_min": e_min,
                    "start_time": _fmt_min(s_min),
                    "end_time": _fmt_min(e_min),
                    "duration_min": e_min - s_min,
                })

        if overnight and day_idx > 0 and e_min > 0:
            prev_day = day_idx - 1
            if any(_matches(t, is_one_off, prev_day) for t in toks):
                out.append({
                    "event": ev,
                    "start_min": 0,
                    "end_min": e_min,
                    "start_time": "00:00",
                    "end_time": _fmt_min(e_min),
                    "duration_min": e_min,
                })

    _ = (weekday_en, is_next_week, total_days)
    out.sort(key=lambda item: (item["start_min"], item["end_min"], str(item["event"].title)))
    return out


def _get_sleep_segments(sleep_start: str, sleep_end: str) -> List[Tuple[int, int]]:
    """Split daily sleep schedule into within-day minute segments [0..1440]."""
    sl_start = _parse_hhmm_min(sleep_start, 23 * 60 + 30)
    sl_end = _parse_hhmm_min(sleep_end, 6 * 60 + 30)
    if sl_start > sl_end:
        return [(0, sl_end), (sl_start, 1440)]
    if sl_end > sl_start:
        return [(sl_start, sl_end)]
    return []


def _compute_visible_hour_bounds(
    profile: Optional[CommitmentsProfile],
    entries: List[Dict[str, Any]],
    hide_sleep: bool = True,
) -> Tuple[int, int]:
    """Mirror frontend sleep-trimming window while never clipping any scheduled or fixed entry."""
    if not hide_sleep:
        return 0, 24

    sleep_start = profile.sleep_schedule.daily_start_time if profile and profile.sleep_schedule else "23:30"
    sleep_end = profile.sleep_schedule.daily_end_time if profile and profile.sleep_schedule else "06:30"
    segs = _get_sleep_segments(sleep_start, sleep_end)

    def _is_full_sleep(hour: int) -> bool:
        hs, he = hour * 60, (hour + 1) * 60
        return any(seg_s <= hs and seg_e >= he for seg_s, seg_e in segs)

    start_h = 0
    end_h = 24
    while start_h < 23 and _is_full_sleep(start_h):
        start_h += 1
    while end_h > start_h + 1 and _is_full_sleep(end_h - 1):
        end_h -= 1

    for entry in entries:
        s_min = int(entry["start_min"])
        e_min = int(entry["end_min"])
        if e_min <= s_min:
            continue
        start_h = min(start_h, max(0, s_min // 60))
        end_h = max(end_h, min(24, (e_min + 59) // 60))

    if end_h <= start_h:
        return 0, 24
    return start_h, end_h


def _collect_timetable_data(
    schedule: ScheduleOutput,
    profile: Optional[CommitmentsProfile],
    hide_sleep: bool = True,
) -> Dict[str, Any]:
    """Assemble sorted, human-friendly timetable entries across Week 1 (and Week 2 if active)."""
    week_start_str = profile.planning_week_start if profile else "2026-11-02T00:00:00+07:00"
    ws_dt = parse_iso_datetime(week_start_str)
    max_block_day = max((b.start_slot // SLOTS_PER_DAY for b in schedule.blocks), default=0)
    profile_h = int(getattr(profile, "horizon_days", 7) or 7) if profile else 7

    has_w2_fixed = False
    if profile:
        for ev in profile.fixed_events:
            toks = ev.day_of_week if isinstance(ev.day_of_week, list) else str(ev.day_of_week or "").split(",")
            if any(str(t or "").strip().lower().startswith("next ") for t in toks):
                has_w2_fixed = True
                break

    show_week2 = (profile_h >= 14 or max_block_day >= 7) and (max_block_day >= 7 or has_w2_fixed)
    total_days = 14 if show_week2 else 7

    entries: List[Dict[str, Any]] = []
    fixed_count = len(profile.fixed_events) if profile else 0

    if profile:
        for d_idx in range(total_days):
            day_dt = ws_dt + timedelta(days=d_idx)
            for item in _expand_fixed_for_day(profile.fixed_events, d_idx, total_days=total_days):
                ev: FixedEvent = item["event"]
                cat_up = str(ev.category or "ACADEMIC_CLASS").strip().upper()
                kind = _fixed_category_kind(cat_up)
                entries.append({
                    "day_idx": d_idx,
                    "date_str": day_dt.strftime("%d/%m/%Y"),
                    "date_short": day_dt.strftime("%d/%m"),
                    "weekday_vi": _WEEKDAYS_VI[d_idx % 7],
                    "start_min": item["start_min"],
                    "end_min": item["end_min"],
                    "start_time": item["start_time"],
                    "end_time": item["end_time"],
                    "duration_min": item["duration_min"],
                    "kind": kind,
                    "category_vi": _FIXED_CAT_VI.get(cat_up, "Lịch cố định"),
                    "title": str(ev.title or "").strip(),
                    "note": "Cố định hằng tuần" if cat_up not in ("DISRUPTION", "DISRUPTION_EVENT") else "Sự cố / Bận đột xuất",
                    "is_fixed": True,
                })

    study_count = 0
    total_study_min = 0
    for b in schedule.blocks:
        study_count += 1
        total_study_min += int(b.duration_min or 0)
        cat_up = str(getattr(b, "category", "") or "").strip().upper()
        is_habit = cat_up == "HABIT" or str(b.task_id or "").startswith("HABIT_")
        load = int(getattr(b, "cognitive_load", 2) or 2)
        if is_habit:
            kind = "HABIT"
            cat_vi = "Thói quen"
        elif load >= 3:
            kind = "STUDY_HIGH"
            cat_vi = "Tự học (Cao)"
        elif load <= 1:
            kind = "STUDY_LOW"
            cat_vi = "Tự học (Nhẹ)"
        else:
            kind = "STUDY_MED"
            cat_vi = "Tự học (Vừa)"

        part_tag = f" ({b.chunk_index}/{b.total_chunks})" if int(b.total_chunks or 1) > 1 else ""
        display_title = f"{b.title}{part_tag}"
        note = f"Hạn: {_format_deadline_vi(b.deadline_str)}" if not is_habit else "Thói quen linh hoạt"

        d_start = max(0, int(b.start_slot) // SLOTS_PER_DAY)
        if d_start >= total_days:
            continue
        start_min_day = (int(b.start_slot) % SLOTS_PER_DAY) * 15
        dur_slots = max(1, int(b.end_slot) - int(b.start_slot))
        end_min_raw = start_min_day + dur_slots * 15

        if end_min_raw <= 1440:
            day_dt = ws_dt + timedelta(days=d_start)
            entries.append({
                "day_idx": d_start,
                "date_str": day_dt.strftime("%d/%m/%Y"),
                "date_short": day_dt.strftime("%d/%m"),
                "weekday_vi": _WEEKDAYS_VI[d_start % 7],
                "start_min": start_min_day,
                "end_min": end_min_raw,
                "start_time": _fmt_min(start_min_day),
                "end_time": _fmt_min(end_min_raw),
                "duration_min": end_min_raw - start_min_day,
                "kind": kind,
                "category_vi": cat_vi,
                "title": display_title,
                "note": note,
                "is_fixed": False,
            })
        else:
            day_dt = ws_dt + timedelta(days=d_start)
            entries.append({
                "day_idx": d_start,
                "date_str": day_dt.strftime("%d/%m/%Y"),
                "date_short": day_dt.strftime("%d/%m"),
                "weekday_vi": _WEEKDAYS_VI[d_start % 7],
                "start_min": start_min_day,
                "end_min": 1440,
                "start_time": _fmt_min(start_min_day),
                "end_time": "24:00",
                "duration_min": 1440 - start_min_day,
                "kind": kind,
                "category_vi": cat_vi,
                "title": display_title,
                "note": note,
                "is_fixed": False,
            })
            if d_start + 1 < total_days:
                next_dt = ws_dt + timedelta(days=d_start + 1)
                spill_end = min(1440, end_min_raw - 1440)
                if spill_end > 0:
                    entries.append({
                        "day_idx": d_start + 1,
                        "date_str": next_dt.strftime("%d/%m/%Y"),
                        "date_short": next_dt.strftime("%d/%m"),
                        "weekday_vi": _WEEKDAYS_VI[(d_start + 1) % 7],
                        "start_min": 0,
                        "end_min": spill_end,
                        "start_time": "00:00",
                        "end_time": _fmt_min(spill_end),
                        "duration_min": spill_end,
                        "kind": kind,
                        "category_vi": cat_vi,
                        "title": display_title,
                        "note": note,
                        "is_fixed": False,
                    })

    entries.sort(key=lambda e: (e["day_idx"], e["start_min"], e["end_min"], not e["is_fixed"], e["title"]))
    visible_start_h, visible_end_h = _compute_visible_hour_bounds(profile, entries, hide_sleep=hide_sleep)
    sleep_start = profile.sleep_schedule.daily_start_time if profile and profile.sleep_schedule else "23:30"
    sleep_end = profile.sleep_schedule.daily_end_time if profile and profile.sleep_schedule else "06:30"

    return {
        "ws_dt": ws_dt,
        "total_days": total_days,
        "show_week2": show_week2,
        "entries": entries,
        "visible_start_hour": visible_start_h,
        "visible_end_hour": visible_end_h,
        "sleep_start": sleep_start,
        "sleep_end": sleep_end,
        "sleep_segments": _get_sleep_segments(sleep_start, sleep_end),
        "hide_sleep": bool(hide_sleep),
        "fixed_count": fixed_count,
        "study_count": study_count,
        "total_study_min": total_study_min,
    }


def _extract_unplaced_fields(item: Any) -> Dict[str, Any]:
    """Read unplaced task metadata safely from either dicts or attribute objects."""
    if isinstance(item, dict):
        return {
            "title": str(item.get("title") or item.get("task_id") or ""),
            "duration_min": int(item.get("duration_min") or 0),
            "deadline": str(item.get("deadline") or item.get("deadline_str") or ""),
            "reason": str(item.get("reason") or item.get("reason_code") or ""),
        }
    return {
        "title": str(getattr(item, "title", None) or getattr(item, "task_id", "") or ""),
        "duration_min": int(getattr(item, "duration_min", 0) or 0),
        "deadline": str(getattr(item, "deadline", None) or getattr(item, "deadline_str", "") or ""),
        "reason": str(getattr(item, "reason", None) or getattr(item, "reason_code", "") or ""),
    }


def export_to_csv(
    schedule: ScheduleOutput,
    profile: Optional[CommitmentsProfile] = None,
    *,
    layout: str = "raw",
    hide_sleep: bool = True,
) -> str:
    """
    Serialize schedule to CSV.
    - `layout="raw"` (default): preserves machine-readable ScheduleBlock rows (`block_id,task_id,...`).
    - `layout="timetable"`: returns UTF-8 BOM Excel-friendly Vietnamese weekly timetable grid + detail rows.
    """
    if str(layout or "raw").strip().lower() != "timetable":
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            "block_id",
            "task_id",
            "title",
            "day",
            "start_time",
            "end_time",
            "start_slot",
            "end_slot",
            "duration_min",
            "priority",
            "deadline",
            "chunk_index",
            "total_chunks",
            "state",
            "reason",
        ])
        for b in schedule.blocks:
            writer.writerow([
                b.block_id,
                b.task_id,
                b.title,
                b.day,
                b.start_time,
                b.end_time,
                b.start_slot,
                b.end_slot,
                b.duration_min,
                b.priority,
                b.deadline_str,
                b.chunk_index,
                b.total_chunks,
                b.state,
                b.reason,
            ])
        return output.getvalue()

    data = _collect_timetable_data(schedule, profile, hide_sleep=hide_sleep)
    ws_dt: datetime = data["ws_dt"]
    total_days: int = data["total_days"]
    entries: List[Dict[str, Any]] = data["entries"]
    start_h: int = data["visible_start_hour"]
    end_h: int = data["visible_end_hour"]
    end_dt = ws_dt + timedelta(days=total_days - 1)

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow(["THỜI KHÓA BIỂU TUẦN — SMARTSCHEDULE"])
    writer.writerow([
        "Kỳ lập lịch",
        f"{ws_dt.strftime('%d/%m/%Y')} - {end_dt.strftime('%d/%m/%Y')}",
        "Giờ ngủ bảo vệ",
        f"{data['sleep_start']} - {data['sleep_end']}",
        "Phiên tự học",
        f"{data['study_count']} phiên ({data['total_study_min'] / 60:.1f} giờ)",
        "Lịch cố định",
        f"{data['fixed_count']} mục",
    ])
    writer.writerow([])

    by_day: Dict[int, List[Dict[str, Any]]] = {d: [] for d in range(total_days)}
    for entry in entries:
        by_day.setdefault(entry["day_idx"], []).append(entry)

    week_count = 2 if data["show_week2"] else 1
    for w_idx in range(week_count):
        w_start_day = w_idx * 7
        w_start_dt = ws_dt + timedelta(days=w_start_day)
        w_end_dt = ws_dt + timedelta(days=w_start_day + 6)
        writer.writerow([f"BẢNG THỜI KHÓA BIỂU — TUẦN {w_idx + 1} ({w_start_dt.strftime('%d/%m/%Y')} - {w_end_dt.strftime('%d/%m/%Y')})"])
        day_headers = ["Khung giờ"] + [
            f"{_WEEKDAYS_VI[d]} ({(ws_dt + timedelta(days=w_start_day + d)).strftime('%d/%m')})"
            for d in range(7)
        ]
        writer.writerow(day_headers)

        for h in range(start_h, end_h):
            h_s = h * 60
            h_e = (h + 1) * 60
            row = [f"{h:02d}:00 - {h + 1:02d}:00"]
            for d_off in range(7):
                d_abs = w_start_day + d_off
                cell_lines: List[str] = []
                if not hide_sleep:
                    for seg_s, seg_e in data["sleep_segments"]:
                        if seg_e > h_s and seg_s < h_e:
                            if h_s <= seg_s < h_e:
                                cell_lines.append(
                                    f"[Giờ ngủ] {_fmt_min(seg_s)}-{_fmt_min(seg_e)} Giờ ngủ"
                                )
                            else:
                                cell_lines.append(f"↳ Giờ ngủ (đến {_fmt_min(seg_e)})")
                for entry in by_day.get(d_abs, []):
                    if entry["end_min"] > h_s and entry["start_min"] < h_e:
                        if h_s <= entry["start_min"] < h_e:
                            cell_lines.append(
                                f"[{entry['category_vi']}] {entry['start_time']}-{entry['end_time']} {entry['title']}"
                            )
                        else:
                            cell_lines.append(f"↳ {entry['title']} (đến {entry['end_time']})")
                row.append("\n".join(cell_lines))
            writer.writerow(row)

        writer.writerow(["Giờ ngủ bảo vệ"] + [f"{data['sleep_start']} - {data['sleep_end']}"] * 7)
        writer.writerow([])

    writer.writerow(["CHI TIẾT LỊCH TRÌNH THEO THỨ TỰ THỜI GIAN"])
    writer.writerow(["Ngày", "Thứ", "Từ giờ", "Đến giờ", "Thời lượng (phút)", "Phân loại", "Tên hoạt động", "Hạn chót / Ghi chú"])
    for entry in entries:
        writer.writerow([
            entry["date_str"],
            entry["weekday_vi"],
            entry["start_time"],
            entry["end_time"],
            entry["duration_min"],
            entry["category_vi"],
            entry["title"],
            entry["note"],
        ])

    if schedule.unplaced_tasks:
        writer.writerow([])
        writer.writerow(["CÔNG VIỆC CHƯA XẾP ĐƯỢC / QUÁ HẠN"])
        writer.writerow(["Tên công việc", "Thời lượng (phút)", "Hạn chót", "Lý do"])
        for u in schedule.unplaced_tasks:
            uf = _extract_unplaced_fields(u)
            writer.writerow([
                uf["title"],
                uf["duration_min"],
                _format_deadline_vi(uf["deadline"]),
                uf["reason"],
            ])

    return "\ufeff" + output.getvalue()


def _escape_ics_text(text: object) -> str:
    """Escape RFC 5545 TEXT property special characters (`\\`, newline, `;`, `,`)."""
    s = str(text or "")
    return (
        s.replace("\\", "\\\\")
        .replace("\r\n", "\\n")
        .replace("\r", "\\n")
        .replace("\n", "\\n")
        .replace(";", "\\;")
        .replace(",", "\\,")
    )


def _format_ics_dt(dt: datetime) -> str:
    """Format datetime as YYYYMMDDTHHMMSS in local time."""
    return dt.strftime("%Y%m%dT%H%M%S")


def export_to_ics(
    schedule: ScheduleOutput,
    profile: Optional[CommitmentsProfile] = None,
    *,
    friendly: bool = False,
    tasks: Optional[List[Task]] = None,
    pinned_blocks: Optional[List[ScheduleBlock]] = None,
) -> str:
    """
    Generate an RFC 5545 iCalendar (.ics) file string containing placed task blocks
    (and optionally fixed commitment events from profile), including lossless
    `X-SMARTSCHEDULE-*` round-trip metadata for tasks, fixed events, and pinned blocks.
    """
    week_start_str = profile.planning_week_start if profile else "2026-11-02T00:00:00+07:00"
    ws_dt = parse_iso_datetime(week_start_str)
    now_stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    task_map: Dict[str, Task] = {t.task_id: t for t in (tasks or []) if getattr(t, "task_id", None)}
    block_dur_sum_by_tid: Dict[str, int] = {}
    for blk in schedule.blocks:
        dur_val = int(blk.duration_min or ((blk.end_slot - blk.start_slot) * 15))
        block_dur_sum_by_tid[blk.task_id] = block_dur_sum_by_tid.get(blk.task_id, 0) + max(15, dur_val)

    pinned_block_ids = {
        str(getattr(pb, "block_id", "") or "").strip()
        for pb in (pinned_blocks or [])
        if str(getattr(pb, "block_id", "") or "").strip()
    }
    pinned_pairs = {
        (str(getattr(pb, "task_id", "") or "").strip(), int(getattr(pb, "chunk_index", 1) or 1))
        for pb in (pinned_blocks or [])
        if str(getattr(pb, "task_id", "") or "").strip()
    }

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:{'-//FIT-HCMUS Group 03//SmartSchedule//VI' if friendly else '-//FIT-HCMUS Group 03//SmartSchedule Baseline V0//EN'}",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{'Thời khóa biểu SmartSchedule' if friendly else 'SmartSchedule Weekly Plan'}",
        "X-WR-TIMEZONE:Asia/Ho_Chi_Minh",
        f"X-SMARTSCHEDULE-WEEK-START:{_escape_ics_text(week_start_str)}",
        *_VTIMEZONE_VN,
    ]

    # 1. Export placed task blocks
    for b in schedule.blocks:
        start_dt = ws_dt + timedelta(minutes=b.start_slot * 15)
        end_dt = ws_dt + timedelta(minutes=b.end_slot * 15)
        uid = f"smartschedule-{b.block_id}-{start_dt.strftime('%Y%m%d%H%M')}@fithcmus.edu.vn"
        chunk_idx = int(b.chunk_index or 1)
        total_chunks = max(chunk_idx, int(b.total_chunks or 1))
        is_pinned = (
            str(b.state or "").strip().upper() == "PINNED"
            or b.block_id in pinned_block_ids
            or (b.task_id, chunk_idx) in pinned_pairs
        )
        orig_task = task_map.get(b.task_id)

        if friendly:
            part_tag = f" (Phần {chunk_idx}/{total_chunks})" if total_chunks > 1 else ""
            summary = _escape_ics_text(f"{b.title}{part_tag}")
            pin_note = " | Đã ghim cố định" if is_pinned else ""
            desc = _escape_ics_text(
                f"Loại: Tự học | Ưu tiên: {b.priority}/5 | Hạn chót: {_format_deadline_vi(b.deadline_str)}{pin_note}"
            )
        else:
            part_tag = f" ({chunk_idx}/{total_chunks})" if total_chunks > 1 else ""
            summary = _escape_ics_text(f"[{b.task_id}] {b.title}{part_tag}")
            desc = (
                f"Priority: {b.priority}/5 | Deadline: {_escape_ics_text(b.deadline_str)}\\n"
                f"Solver: {_escape_ics_text(schedule.solver_used)}\\n"
                f"Reason: {_escape_ics_text(b.reason)}"
            )

        task_title = orig_task.title if orig_task is not None else b.title
        task_dur_min = (
            int(orig_task.duration_min)
            if orig_task is not None
            else int(block_dur_sum_by_tid.get(b.task_id, max(15, b.duration_min)))
        )
        task_cat = (orig_task.category if orig_task is not None else b.category) or "DEADLINE"
        task_prio = int(orig_task.priority if orig_task is not None else b.priority)
        raw_load = orig_task.cognitive_load if (orig_task is not None and orig_task.cognitive_load is not None) else b.cognitive_load
        task_load = int(raw_load) if raw_load is not None else 2
        is_splittable = bool(orig_task.is_splittable) if orig_task is not None else (total_chunks > 1)
        min_chunk = int(orig_task.min_chunk_min) if orig_task is not None else 45
        max_chunk = int(orig_task.max_chunk_min) if orig_task is not None else 90

        ev_lines = [
            "BEGIN:VEVENT",
            f"UID:{uid}",
            f"DTSTAMP:{now_stamp}",
            f"DTSTART;TZID=Asia/Ho_Chi_Minh:{_format_ics_dt(start_dt)}",
            f"DTEND;TZID=Asia/Ho_Chi_Minh:{_format_ics_dt(end_dt)}",
            f"SUMMARY:{summary}",
            f"DESCRIPTION:{desc}",
            "CATEGORIES:STUDY_TASK",
            "X-SMARTSCHEDULE-TYPE:STUDY_BLOCK",
            f"X-SMARTSCHEDULE-TASK-ID:{_escape_ics_text(b.task_id)}",
            f"X-SMARTSCHEDULE-BLOCK-ID:{_escape_ics_text(b.block_id)}",
            f"X-SMARTSCHEDULE-TITLE:{_escape_ics_text(task_title)}",
            f"X-SMARTSCHEDULE-TASK-DURATION:{task_dur_min}",
            f"X-SMARTSCHEDULE-CATEGORY:{_escape_ics_text(task_cat)}",
            f"X-SMARTSCHEDULE-PRIORITY:{task_prio}",
            f"X-SMARTSCHEDULE-LOAD:{task_load}",
            f"X-SMARTSCHEDULE-SPLITTABLE:{1 if is_splittable else 0}",
            f"X-SMARTSCHEDULE-CHUNK-BOUNDS:{min_chunk}-{max_chunk}",
            f"X-SMARTSCHEDULE-CHUNK:{chunk_idx}/{total_chunks}",
            f"X-SMARTSCHEDULE-DAY:{_escape_ics_text(b.day)}",
            f"X-SMARTSCHEDULE-SLOTS:{int(b.start_slot)}-{int(b.end_slot)}",
            f"X-SMARTSCHEDULE-PINNED:{1 if is_pinned else 0}",
        ]
        if b.deadline_str:
            ev_lines.append(f"X-SMARTSCHEDULE-DEADLINE:{_escape_ics_text(b.deadline_str)}")
        if orig_task is not None:
            if orig_task.deadline_day:
                ev_lines.append(f"X-SMARTSCHEDULE-DEADLINE-DAY:{_escape_ics_text(orig_task.deadline_day)}")
            if orig_task.deadline_time:
                ev_lines.append(f"X-SMARTSCHEDULE-DEADLINE-TIME:{_escape_ics_text(orig_task.deadline_time)}")
            if orig_task.due:
                ev_lines.append(f"X-SMARTSCHEDULE-DUE:{_escape_ics_text(orig_task.due)}")
            if orig_task.preferred_window:
                ev_lines.append(f"X-SMARTSCHEDULE-PREFERRED-WINDOW:{_escape_ics_text(orig_task.preferred_window)}")
            if orig_task.start_after:
                ev_lines.append(f"X-SMARTSCHEDULE-START-AFTER:{_escape_ics_text(orig_task.start_after)}")
            if orig_task.depends_on:
                ev_lines.append(f"X-SMARTSCHEDULE-DEPENDS-ON:{_escape_ics_text(','.join(orig_task.depends_on))}")
            if orig_task.avoid_windows:
                ev_lines.append(f"X-SMARTSCHEDULE-AVOID-WINDOWS:{_escape_ics_text(','.join(orig_task.avoid_windows))}")
            if orig_task.avoid_days:
                ev_lines.append(f"X-SMARTSCHEDULE-AVOID-DAYS:{_escape_ics_text(','.join(orig_task.avoid_days))}")
        ev_lines.append("END:VEVENT")
        lines.extend(ev_lines)

    # 2. Export fixed events if profile is provided
    if profile:
        max_export_days = 14 if int(getattr(profile, "horizon_days", 7) or 7) >= 14 else 7
        for ev in profile.fixed_events:
            days = (
                ev.day_of_week
                if isinstance(ev.day_of_week, list)
                else [part.strip() for part in str(ev.day_of_week).split(",") if part.strip()]
            )
            raw_days_str = "ALL" if any(str(d).strip().upper() == "ALL" for d in days) else ",".join(str(d).strip() for d in days if str(d).strip())
            expanded_pairs: List[Tuple[int, bool]] = []
            for d in days:
                tok = str(d).strip()
                if tok.upper() == "ALL":
                    expanded_pairs = [(idx, True) for idx in range(7)]
                    break
                try:
                    d_idx = parse_day_to_index(tok)
                    is_recurring_w1 = d_idx < 7 and not tok.lower().startswith("next ")
                    expanded_pairs.append((d_idx, is_recurring_w1))
                except ValueError:
                    pass
            s_off = parse_time_to_slot_offset(ev.start_time, is_end_or_deadline=False)
            e_off = parse_time_to_slot_offset(ev.end_time, is_end_or_deadline=True)
            if e_off <= s_off and ev.end_time != ev.start_time:
                e_off += SLOTS_PER_DAY
            cat_up = str(ev.category or "ACADEMIC_CLASS").strip().upper()
            is_disruption = cat_up in ("DISRUPTION", "DISRUPTION_EVENT")

            for d_idx, is_recurring_w1 in expanded_pairs:
                if d_idx >= max_export_days:
                    continue
                s_slot = d_idx * SLOTS_PER_DAY + s_off
                e_slot = d_idx * SLOTS_PER_DAY + e_off
                s_dt = ws_dt + timedelta(minutes=s_slot * 15)
                e_dt = ws_dt + timedelta(minutes=e_slot * 15)
                uid = f"smartschedule-fixed-{ev.event_id}-d{d_idx}@fithcmus.edu.vn"
                summary = _escape_ics_text(ev.title if friendly else f"[FIXED] {ev.title}")
                desc = _escape_ics_text(
                    f"Loại: {_FIXED_CAT_VI.get(cat_up, 'Lịch cố định')}" if friendly else f"Category: {ev.category}"
                )
                ev_lines = [
                    "BEGIN:VEVENT",
                    f"UID:{uid}",
                    f"DTSTAMP:{now_stamp}",
                    f"DTSTART;TZID=Asia/Ho_Chi_Minh:{_format_ics_dt(s_dt)}",
                    f"DTEND;TZID=Asia/Ho_Chi_Minh:{_format_ics_dt(e_dt)}",
                ]
                if friendly and max_export_days >= 14 and is_recurring_w1 and not is_disruption:
                    ev_lines.append("RRULE:FREQ=WEEKLY;COUNT=2")
                ev_lines.extend([
                    f"SUMMARY:{summary}",
                    f"DESCRIPTION:{desc}",
                    f"CATEGORIES:{_escape_ics_text(ev.category)}",
                    "X-SMARTSCHEDULE-TYPE:FIXED_EVENT",
                    f"X-SMARTSCHEDULE-EVENT-ID:{_escape_ics_text(ev.event_id)}",
                    f"X-SMARTSCHEDULE-TITLE:{_escape_ics_text(ev.title)}",
                    f"X-SMARTSCHEDULE-CATEGORY:{_escape_ics_text(ev.category)}",
                    f"X-SMARTSCHEDULE-DAYS:{_escape_ics_text(raw_days_str)}",
                    "END:VEVENT",
                ])
                lines.extend(ev_lines)

    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


def _assign_overlap_lanes(day_entries: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Assign non-overlapping horizontal columns (`lane`, `lane_count`) for entries in one day."""
    if not day_entries:
        return []
    ordered = sorted(day_entries, key=lambda e: (e["start_min"], e["end_min"], not e["is_fixed"], e["title"]))
    clusters: List[List[Dict[str, Any]]] = []
    current_cluster: List[Dict[str, Any]] = []
    cluster_max_end = -1

    for entry in ordered:
        s_min = int(entry["start_min"])
        e_min = max(s_min + 15, int(entry["end_min"]))
        if not current_cluster or s_min < cluster_max_end:
            current_cluster.append(entry)
            cluster_max_end = max(cluster_max_end, e_min)
        else:
            clusters.append(current_cluster)
            current_cluster = [entry]
            cluster_max_end = e_min
    if current_cluster:
        clusters.append(current_cluster)

    positioned: List[Dict[str, Any]] = []
    for cluster in clusters:
        lane_ends: List[int] = []
        assigned: List[Tuple[Dict[str, Any], int]] = []
        for entry in cluster:
            s_min = int(entry["start_min"])
            e_min = max(s_min + 15, int(entry["end_min"]))
            chosen_lane = None
            for idx, l_end in enumerate(lane_ends):
                if l_end <= s_min:
                    chosen_lane = idx
                    lane_ends[idx] = e_min
                    break
            if chosen_lane is None:
                chosen_lane = len(lane_ends)
                lane_ends.append(e_min)
            assigned.append((entry, chosen_lane))
        total_lanes = max(1, len(lane_ends))
        for entry, lane in assigned:
            copy_e = dict(entry)
            copy_e["lane"] = lane
            copy_e["lane_count"] = total_lanes
            positioned.append(copy_e)

    return positioned


def export_to_printable_html(
    schedule: ScheduleOutput,
    profile: Optional[CommitmentsProfile] = None,
    *,
    hide_sleep: bool = True,
) -> str:
    """
    Generate an offline-ready A4-landscape printable HTML weekly timetable grid
    so users can print directly or choose "Save as PDF" cleanly from any browser.
    """
    data = _collect_timetable_data(schedule, profile, hide_sleep=hide_sleep)
    ws_dt: datetime = data["ws_dt"]
    total_days: int = data["total_days"]
    entries: List[Dict[str, Any]] = data["entries"]
    start_h: int = data["visible_start_hour"]
    end_h: int = data["visible_end_hour"]
    span_min = max(60, (end_h - start_h) * 60)
    hours_span = max(1, end_h - start_h)
    grid_height_px = 648 if not hide_sleep else max(560, min(656, hours_span * 38))
    grid_24h_cls = " is-24h" if not hide_sleep else ""

    by_day: Dict[int, List[Dict[str, Any]]] = {d: [] for d in range(total_days)}
    for entry in entries:
        by_day.setdefault(entry["day_idx"], []).append(entry)

    week_count = 2 if data["show_week2"] else 1
    week_pages_html: List[str] = []
    for w_idx in range(week_count):
        w_start_day = w_idx * 7
        w_start_dt = ws_dt + timedelta(days=w_start_day)
        w_end_dt = ws_dt + timedelta(days=w_start_day + 6)
        week_range = f"{w_start_dt.strftime('%d/%m/%Y')} – {w_end_dt.strftime('%d/%m/%Y')}"
        week_prefix = f"Tuần {w_idx + 1}: " if week_count > 1 else "Tuần: "

        day_headers_html = []
        day_cols_html = []
        week_has_entries = False

        for d_off in range(7):
            d_abs = w_start_day + d_off
            d_dt = ws_dt + timedelta(days=d_abs)
            day_headers_html.append(
                f'<div class="tt-day-head"><strong>{html.escape(_WEEKDAYS_VI[d_off])}</strong>'
                f'<span>{html.escape(d_dt.strftime("%d/%m"))}</span></div>'
            )

            hour_lines = "".join(
                f'<div class="tt-hour-line" style="top:{((h - start_h) * 60 / span_min) * 100:.4f}%"></div>'
                for h in range(start_h, end_h)
            )
            sleep_bands_html: List[str] = []
            if not hide_sleep:
                for seg_s, seg_e in data["sleep_segments"]:
                    s_c = max(start_h * 60, seg_s)
                    e_c = min(end_h * 60, seg_e)
                    if e_c <= s_c:
                        continue
                    s_top = ((s_c - start_h * 60) / span_min) * 100.0
                    s_h = ((e_c - s_c) / span_min) * 100.0
                    sleep_label = f"🌙 Ngủ {_fmt_min(seg_s)}–{_fmt_min(seg_e)}"
                    sleep_bands_html.append(
                        f'<div class="tt-sleep" style="top:{s_top:.3f}%;height:{s_h:.3f}%;">'
                        f'<span class="tt-sleep-label">{html.escape(sleep_label)}</span>'
                        f'</div>'
                    )

            positioned = _assign_overlap_lanes(by_day.get(d_abs, []))
            if positioned:
                week_has_entries = True
            cards_html: List[str] = []
            for item in positioned:
                s_clamped = max(start_h * 60, int(item["start_min"]))
                e_clamped = min(end_h * 60, int(item["end_min"]))
                if e_clamped <= s_clamped:
                    continue
                top_pct = ((s_clamped - start_h * 60) / span_min) * 100.0
                height_pct = ((e_clamped - s_clamped) / span_min) * 100.0
                lane_w = 100.0 / max(1, int(item["lane_count"]))
                left_pct = int(item["lane"]) * lane_w
                kind_cls = {
                    "ACADEMIC_CLASS": "ev-class",
                    "MEAL": "ev-meal",
                    "DISRUPTION": "ev-disrupt",
                    "FIXED_OTHER": "ev-fixed",
                    "HABIT": "ev-habit",
                    "STUDY_HIGH": "ev-study-high",
                    "STUDY_LOW": "ev-study-low",
                }.get(item["kind"], "ev-study-med")
                is_inline = int(item["duration_min"]) <= 60
                time_txt = f"{item['start_time']}–{item['end_time']}"
                title_esc = html.escape(item["title"], quote=True)
                cat_esc = html.escape(item["category_vi"], quote=True)
                if is_inline:
                    inner_html = (
                        f'<span class="tt-ev-time">{html.escape(time_txt)}</span> '
                        f'<span class="tt-ev-title">{title_esc}</span>'
                    )
                    mode_cls = " is-inline"
                else:
                    inner_html = (
                        f'<div class="tt-ev-time">{html.escape(time_txt)}</div>'
                        f'<div class="tt-ev-title">{title_esc}</div>'
                    )
                    mode_cls = ""
                cards_html.append(
                    f'<div class="tt-ev {kind_cls}{mode_cls}" '
                    f'style="top:{top_pct:.3f}%;height:{height_pct:.3f}%;'
                    f'left:calc({left_pct:.2f}% + 2px);width:calc({lane_w:.2f}% - 4px);" '
                    f'title="{title_esc} ({html.escape(time_txt)} · {cat_esc})">'
                    f'{inner_html}'
                    f'</div>'
                )

            day_cols_html.append(
                f'<div class="tt-day-col">{hour_lines}{"".join(sleep_bands_html)}{"".join(cards_html)}</div>'
            )

        time_axis_html = "".join(
            f'<div class="tt-time-tick" style="top:{((h - start_h) * 60 / span_min) * 100:.4f}%">{h:02d}:00</div>'
            for h in range(start_h, end_h + 1)
        )

        empty_banner = (
            '<div class="tt-empty-note">Tuần này hiện chưa có lịch học hoặc công việc nào được xếp.</div>'
            if not week_has_entries and hide_sleep
            else ""
        )

        sleep_legend = '<span class="leg"><i class="sw sw-sleep"></i>Giờ ngủ</span>' if not hide_sleep else ""
        break_cls = " sheet-break-after" if w_idx < week_count - 1 else ""

        week_pages_html.append(f"""
        <section class="sheet-page{break_cls}">
          <header class="sheet-header">
            <div class="sheet-range">{html.escape(week_prefix)}{html.escape(week_range)}</div>
            <div class="legend-strip">
              <span class="leg"><i class="sw sw-class"></i>Lớp học</span>
              <span class="leg"><i class="sw sw-meal"></i>Bữa ăn</span>
              <span class="leg"><i class="sw sw-fixed"></i>Làm thêm / Khác</span>
              <span class="leg"><i class="sw sw-high"></i>Tự học (Cao)</span>
              <span class="leg"><i class="sw sw-med"></i>Tự học (Vừa)</span>
              <span class="leg"><i class="sw sw-low"></i>Tự học (Nhẹ / Thói quen)</span>
              {sleep_legend}
            </div>
          </header>
          {empty_banner}
          <div class="tt-grid-wrap{grid_24h_cls}">
            <div class="tt-head-row">
              <div class="tt-corner">Giờ</div>
              {''.join(day_headers_html)}
            </div>
            <div class="tt-body-row" style="height:{grid_height_px}px;">
              <div class="tt-time-axis">{time_axis_html}</div>
              {''.join(day_cols_html)}
            </div>
          </div>
        </section>
        """)

    ws_label = f"{ws_dt.strftime('%d/%m/%Y')} – {(ws_dt + timedelta(days=total_days - 1)).strftime('%d/%m/%Y')}"

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Thời khóa biểu SmartSchedule ({html.escape(ws_label)})</title>
  <style>
    @page {{
      size: A4 landscape;
      margin: 6mm;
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
      color: #16241a;
      background: #eef3ef;
      font-size: 11px;
      line-height: 1.3;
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
    .toolbar-tip {{
      font-size: 12px;
      opacity: 0.92;
    }}
    .toolbar-actions {{
      display: flex;
      gap: 8px;
      flex-shrink: 0;
    }}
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
    .tb-btn-primary {{
      background: #38a169;
      border-color: #48bb78;
    }}
    .sheet-page {{
      max-width: 1160px;
      margin: 10px auto;
      padding: 10px 12px;
      background: #ffffff;
      border-radius: 10px;
      box-shadow: 0 4px 18px rgba(15, 23, 42, 0.08);
    }}
    .sheet-header {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      flex-wrap: wrap;
      gap: 8px;
      margin-bottom: 6px;
      padding-bottom: 5px;
      border-bottom: 1.5px solid #2e6f40;
    }}
    .sheet-range {{
      font-size: 12px;
      font-weight: 700;
      color: #173b24;
    }}
    .legend-strip {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      align-items: center;
      font-size: 10px;
      color: #334155;
    }}
    .leg {{
      display: inline-flex;
      align-items: center;
      gap: 4px;
    }}
    .sw {{
      display: inline-block;
      width: 10px;
      height: 10px;
      border-radius: 3px;
    }}
    .sw-class {{ background: #3b7ddd; }}
    .sw-meal {{ background: #2c8c8c; }}
    .sw-fixed {{ background: #64748b; }}
    .sw-high {{ background: #d46256; }}
    .sw-med {{ background: #d4952a; }}
    .sw-low {{ background: #359464; }}
    .sw-sleep {{ background: #cbd5e1; border: 1px dashed #64748b; }}
    .tt-empty-note {{
      padding: 6px 10px;
      margin-bottom: 6px;
      border-radius: 6px;
      background: #f8fafc;
      border: 1px dashed #cbd5e1;
      color: #475569;
      font-size: 11px;
    }}
    .tt-grid-wrap {{
      border: 1px solid #cbd5e1;
      border-radius: 8px;
      overflow: hidden;
    }}
    .tt-head-row {{
      display: grid;
      grid-template-columns: 44px repeat(7, minmax(0, 1fr));
      background: #f1f7f3;
      border-bottom: 1px solid #cbd5e1;
    }}
    .tt-corner {{
      padding: 5px 4px;
      text-align: center;
      font-weight: 700;
      color: #475569;
      border-right: 1px solid #cbd5e1;
      font-size: 10px;
    }}
    .tt-day-head {{
      padding: 4px 6px;
      text-align: center;
      border-right: 1px solid #e2e8f0;
      display: flex;
      flex-direction: column;
      gap: 1px;
      font-size: 11px;
      color: #173b24;
    }}
    .tt-day-head span {{
      font-size: 9.5px;
      color: #64748b;
      font-weight: 500;
    }}
    .tt-day-head:last-child {{ border-right: none; }}
    .tt-body-row {{
      display: grid;
      grid-template-columns: 44px repeat(7, minmax(0, 1fr));
      position: relative;
      background: #ffffff;
    }}
    .tt-time-axis {{
      position: relative;
      border-right: 1px solid #cbd5e1;
      background: #f8fafc;
    }}
    .tt-time-tick {{
      position: absolute;
      left: 0;
      right: 4px;
      text-align: right;
      font-size: 8.5px;
      color: #64748b;
      transform: translateY(-50%);
      font-family: "Cascadia Mono", Consolas, monospace;
    }}
    .tt-time-tick:first-child {{ transform: translateY(1px); }}
    .tt-time-tick:last-child {{ transform: translateY(-100%); }}
    .tt-day-col {{
      position: relative;
      border-right: 1px solid #e2e8f0;
    }}
    .tt-day-col:last-child {{ border-right: none; }}
    .tt-hour-line {{
      position: absolute;
      left: 0;
      right: 0;
      border-top: 1px dashed #e2e8f0;
      pointer-events: none;
    }}
    .tt-sleep {{
      position: absolute;
      left: 1px;
      right: 1px;
      z-index: 1;
      background: repeating-linear-gradient(
        -45deg,
        #eef2f7,
        #eef2f7 5px,
        #e2e8f0 5px,
        #e2e8f0 10px
      );
      border: 1px dashed #cbd5e1;
      border-radius: 4px;
      padding: 2px 4px;
      font-size: 7.5px;
      line-height: 1.1;
      color: #475569;
      overflow: hidden;
      pointer-events: none;
    }}
    .tt-sleep-label {{
      font-weight: 600;
    }}
    .tt-ev {{
      position: absolute;
      z-index: 2;
      border-radius: 4px;
      padding: 3px 5px;
      overflow: hidden;
      border-left: 3px solid transparent;
      font-size: 9px;
      line-height: 1.18;
      display: flex;
      flex-direction: column;
      justify-content: flex-start;
    }}
    .tt-ev.is-inline {{
      display: block;
      padding: 1.5px 4px;
      font-size: 8.2px;
      line-height: 1.13;
    }}
    .tt-grid-wrap.is-24h .tt-ev {{
      padding: 2px 4px;
      font-size: 8px;
      line-height: 1.12;
    }}
    .tt-grid-wrap.is-24h .tt-ev.is-inline {{
      padding: 1px 3px;
      font-size: 7.3px;
      line-height: 1.08;
    }}
    .tt-ev-time {{
      font-weight: 700;
      opacity: 0.92;
      white-space: nowrap;
    }}
    .tt-ev-title {{
      font-weight: 600;
      white-space: normal;
      word-break: break-word;
      overflow-wrap: anywhere;
    }}
    .tt-grid-wrap.is-24h .tt-ev-time {{
      font-size: 7.2px;
    }}
    .ev-class {{ background: #e8f1fc; border-left-color: #2f6cc0; color: #163a6b; }}
    .ev-meal {{ background: #e3f4f4; border-left-color: #247878; color: #134747; }}
    .ev-fixed {{ background: #f1f5f9; border-left-color: #475569; color: #1e293b; }}
    .ev-disrupt {{ background: #fee2e2; border-left-color: #dc2626; color: #7f1d1d; }}
    .ev-study-high {{ background: #fdecea; border-left-color: #c94a3f; color: #701d16; }}
    .ev-study-med {{ background: #fef5e4; border-left-color: #c2821a; color: #694408; }}
    .ev-study-low, .ev-habit {{ background: #e7f6ee; border-left-color: #2b8356; color: #14492d; }}
    @media print {{
      body {{ background: #ffffff; }}
      .print-toolbar {{ display: none !important; }}
      .sheet-page {{
        margin: 0;
        padding: 0;
        max-width: none;
        border-radius: 0;
        box-shadow: none;
      }}
      .sheet-break-after {{
        page-break-after: always;
        break-after: page;
      }}
    }}
  </style>
</head>
<body>
  <div class="print-toolbar">
    <div class="toolbar-tip">
      <strong>Bản xem trước để in / lưu PDF</strong> — Trong hộp thoại In, chọn đích là <em>"Lưu dưới dạng PDF (Save as PDF)"</em> và bật <em>"Đồ họa nền (Background graphics)"</em> để giữ màu.
    </div>
    <div class="toolbar-actions">
      <button type="button" class="tb-btn tb-btn-primary" onclick="window.print()">🖨️ In / Lưu thành PDF</button>
      <button type="button" class="tb-btn" onclick="window.close()">✕ Đóng</button>
    </div>
  </div>
  {''.join(week_pages_html)}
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
