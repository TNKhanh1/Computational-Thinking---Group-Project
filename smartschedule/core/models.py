"""
Pydantic Data Models & Schemas for SmartSchedule Baseline (V0).
Supports both:
  1. Baseline Schema (baseline_plan.md §6: deadline_day, deadline_time, commitments.json, tasks.json)
  2. Improve Plan Contract (improve_plan.md §7: ISO-8601 datetimes, explicit `now`, reason codes)
"""

import re
from typing import Any, Dict, List, Optional, Tuple, Union
from pydantic import BaseModel, Field, field_validator, model_validator

from smartschedule.core.config import (
    ALPHA_HEAVY_DEFAULT,
    ALPHA_LIGHT_DEFAULT,
    WAKE_UP_BUFFER_MIN,
)
from smartschedule.core.estimate_buffer import (
    normalize_habit,
    planned_duration_for_task_mode,
    planned_duration_min,
)
from smartschedule.core.utils import (
    MINUTES_PER_SLOT,
    SLOTS_PER_WEEK,
    day_time_to_slot,
    iso_to_slot,
    iso_to_slot_with_status,
    minutes_to_slots,
    parse_time_to_slot_offset,
    round_up_to_15,
    slot_to_day_time,
    slot_to_iso,
)

WORK_RHYTHM_BOUNDS: Dict[str, Tuple[int, int]] = {
    "LIGHT": (30, 45),
    "BALANCED": (45, 90),
    "FLOW": (60, 120),
}

GRADE_WEIGHT_TO_PRIORITY = {
    "30+": 5,
    "20-29": 4,
    "10-19": 3,
    "<10": 2,
    "none": 1,
    "not_graded": 1,
}

EFFORT_TO_LOAD = {
    "DEEP": 3,
    "MEDIUM": 2,
    "MED": 2,
    "LIGHT": 1,
    "SHALLOW": 1,
}


class SleepSchedule(BaseModel):
    daily_start_time: str = Field(default="23:30", description="Nightly sleep start time HH:MM")
    daily_end_time: str = Field(default="06:30", description="Morning wake-up time HH:MM")
    is_hard_lock: bool = Field(default=True, description="Hard constraint H2/H5: never schedule over sleep")
    wake_up_buffer_min: int = Field(
        default=WAKE_UP_BUFFER_MIN,
        ge=0,
        le=60,
        description="Post-wake-up recovery buffer in minutes (default 15m; no study/task work scheduled)",
    )

    @model_validator(mode="before")
    @classmethod
    def normalize_fields(cls, data: Any) -> Any:
        if isinstance(data, dict):
            if "start" in data and "daily_start_time" not in data:
                data["daily_start_time"] = data["start"]
            if "end" in data and "daily_end_time" not in data:
                data["daily_end_time"] = data["end"]
        return data


class FixedEvent(BaseModel):
    event_id: str = Field(default="EVENT_1")
    title: str = Field(default="Fixed Commitment")
    day_of_week: Union[str, List[str]] = Field(default="Monday")
    start_time: str = Field(default="08:00")
    end_time: str = Field(default="10:00")
    category: str = Field(default="ACADEMIC_CLASS")

    @model_validator(mode="before")
    @classmethod
    def normalize_fields(cls, data: Any) -> Any:
        if isinstance(data, dict):
            out = dict(data)
            if out.get("id") and not out.get("event_id"):
                out["event_id"] = out["id"]
            if out.get("days") and not out.get("day_of_week"):
                out["day_of_week"] = out["days"]
            elif out.get("day") and not out.get("day_of_week"):
                out["day_of_week"] = out["day"]
            if out.get("event_type") and not out.get("category"):
                out["category"] = out["event_type"]
            if out.get("start") and not out.get("start_time"):
                out["start_time"] = out["start"]
            if out.get("end") and not out.get("end_time"):
                out["end_time"] = out["end"]
            return out
        return data


CIRCADIAN_PROFILE_DEFAULTS: Dict[str, Tuple[int, int, int, int]] = {
    "MORNING": (3, 2, 1, 1),    # Morning peak 06:00-12:00
    "AFTERNOON": (2, 3, 1, 1),  # Afternoon peak 12:00-18:00
    "EVENING": (1, 2, 3, 2),    # Evening / Night-owl peak 18:00-24:00
    "BALANCED": (3, 2, 2, 1),   # Default balanced student curve
}


class PersonalHabit(BaseModel):
    """Presentation2.pdf Slide 6: Personal Habits tuple (Name, PreferredWindow, Frequency, Duration)."""

    habit_id: str = Field(default="HABIT_1")
    name: str = Field(default="Personal Habit")
    preferred_window: str = Field(default="MORNING", description="MORNING | AFTERNOON | EVENING | ANYTIME")
    frequency_per_week: int = Field(default=3, ge=1, le=7)
    duration_min: int = Field(default=30, ge=15)
    category: str = Field(default="HABIT")
    cognitive_load: int = Field(default=1, ge=1, le=3)
    avoid_days: List[str] = Field(
        default_factory=list,
        description="Day labels to exclude, e.g. ['Thursday'] or ['Next Thursday']",
    )

    @field_validator("avoid_days", mode="before")
    @classmethod
    def validate_habit_avoid_days(cls, value: Any) -> List[str]:
        if isinstance(value, list):
            return [str(d).strip() for d in value if str(d or "").strip()]
        return []


class CircadianEnergyProfile(BaseModel):
    """Presentation2.pdf Slide 6 & 14: Hourly/period student alertness curve (Levels 1=Low, 2=Med, 3=Peak)."""

    focus_preference: str = Field(default="BALANCED", description="MORNING | AFTERNOON | EVENING | BALANCED")
    morning_level: int = Field(default=3, ge=1, le=3)    # 06:00 - 11:59
    afternoon_level: int = Field(default=2, ge=1, le=3)  # 12:00 - 17:59
    evening_level: int = Field(default=2, ge=1, le=3)    # 18:00 - 23:59
    night_level: int = Field(default=1, ge=1, le=3)      # 00:00 - 05:59
    hourly_levels: Optional[Dict[int, int]] = Field(default=None)

    @classmethod
    def from_preference(cls, preference: Optional[str]) -> "CircadianEnergyProfile":
        raw = str(preference or "BALANCED").strip().upper()
        alias = {
            "EARLY_BIRD": "MORNING",
            "MORNING_LARK": "MORNING",
            "NIGHT_OWL": "EVENING",
            "NIGHT": "EVENING",
        }.get(raw, raw)
        if alias not in CIRCADIAN_PROFILE_DEFAULTS:
            alias = "BALANCED"
        m, a, e, n = CIRCADIAN_PROFILE_DEFAULTS[alias]
        return cls(
            focus_preference=alias,
            morning_level=m,
            afternoon_level=a,
            evening_level=e,
            night_level=n,
        )

    def level_for_hour(self, hour: int) -> int:
        h = int(hour) % 24
        if self.hourly_levels and h in self.hourly_levels:
            return max(1, min(3, int(self.hourly_levels[h])))
        if 6 <= h < 12:
            return self.morning_level
        if 12 <= h < 18:
            return self.afternoon_level
        if 18 <= h < 24:
            return self.evening_level
        return self.night_level

    def level_for_slot(self, slot: int) -> int:
        slot_in_day = int(slot) % 96
        hour = slot_in_day // 4
        return self.level_for_hour(hour)


class CommitmentsProfile(BaseModel):
    student_id: str = Field(default="STUDENT_SAMPLE_01")
    planning_week_start: str = Field(default="2026-11-02T00:00:00+07:00")
    now: Optional[str] = Field(default=None, description="Explicit current time (ISO-8601 or Day HH:MM)")
    sleep_schedule: SleepSchedule = Field(default_factory=SleepSchedule)
    fixed_events: List[FixedEvent] = Field(default_factory=list)
    estimate_habit: Optional[str] = Field(
        default=None,
        description="Feature 001: RARELY | SOMETIMES | OFTEN (None = no estimate buffer, V0 behaviour)",
    )
    focus_preference: Optional[str] = Field(
        default=None,
        description="Circadian peak window: MORNING | AFTERNOON | EVENING | BALANCED",
    )
    energy_profile: Optional[CircadianEnergyProfile] = Field(
        default=None,
        description="Explicit CircadianEnergyProfile overriding focus_preference preset",
    )
    buffer_mode: str = Field(
        default="HABIT",
        description="HABIT (Feature 001) | COGNITIVE_LOAD (Presentation2 alpha_light=1.20 / alpha_heavy=1.35)",
    )
    alpha_light: float = Field(default=ALPHA_LIGHT_DEFAULT, ge=1.0, le=2.0)
    alpha_heavy: float = Field(default=ALPHA_HEAVY_DEFAULT, ge=1.0, le=2.0)
    horizon_days: int = Field(
        default=7,
        ge=7,
        le=14,
        description="Planning horizon in days (7 for single week, 14 for multi-week)",
    )
    personal_habits: List[PersonalHabit] = Field(default_factory=list)
    default_work_rhythm: Optional[str] = Field(
        default=None,
        description="LIGHT | BALANCED | FLOW",
    )
    pacing_style: Optional[str] = Field(
        default=None,
        description="EARLY_FINISH | EVEN_SPREAD | DEADLINE_DRIVEN",
    )
    recovery_style: Optional[str] = Field(
        default=None,
        description="SHORT_BREAK | MODERATE_BREAK | SEPARATE_SESSION",
    )
    late_evening_energy: Optional[str] = Field(
        default=None,
        description="LOW | MEDIUM | HIGH",
    )
    bio_quiz_meta: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Biorhythm quiz & weekly review metadata",
    )

    @field_validator("estimate_habit", mode="before")
    @classmethod
    def validate_estimate_habit(cls, value: Any) -> Optional[str]:
        return normalize_habit(value)

    @field_validator("focus_preference", mode="before")
    @classmethod
    def validate_focus_preference(cls, value: Any) -> Optional[str]:
        if value is None:
            return None
        cleaned = str(value).strip().upper()
        if not cleaned or cleaned in ("NONE", "NULL"):
            return None
        return cleaned

    @field_validator("buffer_mode", mode="before")
    @classmethod
    def validate_buffer_mode(cls, value: Any) -> str:
        cleaned = str(value or "HABIT").strip().upper()
        return cleaned if cleaned in ("HABIT", "COGNITIVE_LOAD") else "HABIT"

    @field_validator("default_work_rhythm", mode="before")
    @classmethod
    def validate_default_work_rhythm(cls, value: Any) -> Optional[str]:
        if value is None:
            return None
        cleaned = str(value).strip().upper()
        return cleaned if cleaned in ("LIGHT", "BALANCED", "FLOW") else None

    @field_validator("pacing_style", mode="before")
    @classmethod
    def validate_pacing_style(cls, value: Any) -> Optional[str]:
        if value is None:
            return None
        cleaned = str(value).strip().upper()
        return cleaned if cleaned in ("EARLY_FINISH", "EVEN_SPREAD", "DEADLINE_DRIVEN") else None

    @field_validator("recovery_style", mode="before")
    @classmethod
    def validate_recovery_style(cls, value: Any) -> Optional[str]:
        if value is None:
            return None
        cleaned = str(value).strip().upper()
        return cleaned if cleaned in ("SHORT_BREAK", "MODERATE_BREAK", "SEPARATE_SESSION") else None

    @field_validator("late_evening_energy", mode="before")
    @classmethod
    def validate_late_evening_energy(cls, value: Any) -> Optional[str]:
        if value is None:
            return None
        cleaned = str(value).strip().upper()
        return cleaned if cleaned in ("LOW", "MEDIUM", "HIGH") else None

    @model_validator(mode="after")
    def sync_bio_quiz_meta(self) -> "CommitmentsProfile":
        meta = dict(self.bio_quiz_meta) if isinstance(self.bio_quiz_meta, dict) else None
        if meta is not None:
            if self.default_work_rhythm is None and meta.get("work_rhythm"):
                self.default_work_rhythm = self.validate_default_work_rhythm(meta.get("work_rhythm"))
            if self.pacing_style is None and meta.get("pacing_style"):
                self.pacing_style = self.validate_pacing_style(meta.get("pacing_style"))
            if self.recovery_style is None and meta.get("recovery_style"):
                self.recovery_style = self.validate_recovery_style(meta.get("recovery_style"))
            if self.late_evening_energy is None and meta.get("late_evening_energy"):
                self.late_evening_energy = self.validate_late_evening_energy(meta.get("late_evening_energy"))

            if self.default_work_rhythm is not None:
                meta["work_rhythm"] = self.default_work_rhythm
            if self.pacing_style is not None:
                meta["pacing_style"] = self.pacing_style
            if self.recovery_style is not None:
                meta["recovery_style"] = self.recovery_style
            if self.late_evening_energy is not None:
                meta["late_evening_energy"] = self.late_evening_energy
            self.bio_quiz_meta = meta
        return self

    def get_energy_profile(self) -> CircadianEnergyProfile:
        if self.energy_profile is not None:
            return self.energy_profile
        return CircadianEnergyProfile.from_preference(self.focus_preference)


class TaskAttachment(BaseModel):
    """Lightweight metadata and decomposed step preview of a document attached to a task."""

    filename: str
    file_type: str = Field(default="FILE", description="PDF | MD | TXT | ICS | FILE")
    doc_title: Optional[str] = Field(default=None)
    step_title: Optional[str] = Field(default=None)
    step_index: Optional[int] = Field(default=None)
    total_steps: Optional[int] = Field(default=None)
    estimated_min: Optional[int] = Field(default=None)
    page_count: Optional[int] = Field(default=None)
    subtasks_preview: List[str] = Field(default_factory=list)
    summary_excerpt: Optional[str] = Field(default=None)


class Task(BaseModel):
    task_id: str = Field(..., description="Unique task identifier")
    title: str = Field(default="", description="Human-readable task title")
    duration_min: int = Field(..., gt=0, description="Estimated duration in minutes (raw T_estimate in V0)")
    deadline_day: Optional[str] = Field(default=None, description="Weekday name (e.g. Wednesday, Next Monday) or None")
    deadline_time: Optional[str] = Field(default="23:59", description="Deadline time HH:MM")
    due: Optional[str] = Field(default=None, description="ISO-8601 deadline datetime (Improve Plan §7)")
    priority: int = Field(default=3, ge=1, le=5, description="Task importance priority (1=Lowest .. 5=Highest)")
    grade_weight: Optional[str] = Field(default=None, description="Optional grade weight mapping to priority")
    category: str = Field(default="DEADLINE", description="DEADLINE, HABIT, ASSIGNMENT, EXAM, PROJECT")
    is_splittable: bool = Field(default=False, description="Whether task can be split into chunks")
    min_chunk_min: int = Field(default=45, ge=15, description="Minimum chunk length in minutes")
    max_chunk_min: int = Field(default=90, ge=15, description="Maximum chunk length in minutes")
    depends_on: List[str] = Field(default_factory=list, description="Prerequisite task_ids that must finish first")
    start_after: Optional[str] = Field(
        default=None,
        description="Optional release lower bound (ISO-8601 datetime, 'Day HH:MM', or 'HH:MM')",
    )
    work_rhythm: Optional[str] = Field(
        default=None,
        description="Optional chunking preset (LIGHT | BALANCED | FLOW | CUSTOM)",
    )
    preferred_window: Optional[str] = Field(
        default=None,
        description="Optional preferred time-of-day window (MORNING | AFTERNOON | EVENING | ANYTIME)",
    )
    avoid_windows: List[str] = Field(
        default_factory=list,
        description="Time-of-day windows to avoid (MORNING | AFTERNOON | EVENING)",
    )
    avoid_days: List[str] = Field(
        default_factory=list,
        description="Day labels to exclude, e.g. ['Thursday'] or ['Next Thursday']",
    )
    max_days_span: Optional[int] = Field(
        default=None,
        ge=1,
        le=14,
        description="Optional max calendar-day span across which chunks may spread (e.g. 3 for 'trong 3 ngày')",
    )
    target_chunk_count: Optional[int] = Field(
        default=None,
        ge=1,
        le=14,
        description="Optional target session count when user specifies per-day quota or 'chia thành K buổi'",
    )
    cognitive_load: Optional[int] = Field(default=None, description="Optional 1..3 load (ignored by pure V0 EDF/LST)")
    buffer_multiplier: float = Field(
        default=1.0,
        ge=1.0,
        le=2.0,
        description="Feature 001: estimate buffer set by the controller from profile.estimate_habit",
    )
    buffer_mode: str = Field(
        default="HABIT",
        description="HABIT (Feature 001) | COGNITIVE_LOAD (Presentation2 RoundUp_15 alpha scaling) | NONE (per-task opt-out)",
    )

    @field_validator("buffer_mode", mode="before")
    @classmethod
    def validate_task_buffer_mode(cls, value: Any) -> str:
        cleaned = str(value or "HABIT").strip().upper()
        if cleaned in ("NONE", "OFF", "DISABLED", "NO_BUFFER"):
            return "NONE"
        return cleaned if cleaned in ("HABIT", "COGNITIVE_LOAD") else "HABIT"
    alpha_light: float = Field(default=ALPHA_LIGHT_DEFAULT, ge=1.0, le=2.0)
    alpha_heavy: float = Field(default=ALPHA_HEAVY_DEFAULT, ge=1.0, le=2.0)
    actual_duration_min: Optional[int] = Field(
        default=None,
        gt=0,
        description="Observed actual duration (minutes) logged upon task completion for Actual/Estimated calibration",
    )
    attachments: List[TaskAttachment] = Field(
        default_factory=list,
        description="Source document attachments and decomposition previews linked to this task",
    )

    @model_validator(mode="before")
    @classmethod
    def normalize_task_input(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        out = dict(data)
        # Map Improve Plan keys -> Baseline keys
        if "id" in out and "task_id" not in out:
            out["task_id"] = str(out["id"])
        if "estimate_min" in out and "duration_min" not in out:
            out["duration_min"] = int(out["estimate_min"])
        if "splittable" in out and "is_splittable" not in out:
            out["is_splittable"] = bool(out["splittable"])
        if "min_part_min" in out and "min_chunk_min" not in out:
            out["min_chunk_min"] = int(out["min_part_min"])
        if "after" in out and "depends_on" not in out:
            out["depends_on"] = list(out["after"] or [])
        if "type" in out and "category" not in out:
            out["category"] = str(out["type"]).upper()
        if "deadline_iso" in out and ("due" not in out or out["due"] is None) and out["deadline_iso"]:
            out["due"] = str(out["deadline_iso"])

        # Priority inference from grade_weight if priority not explicitly set
        if "priority_override" in out and out["priority_override"] is not None:
            out["priority"] = int(out["priority_override"])
        elif "priority" not in out or out["priority"] is None:
            gw = str(out.get("grade_weight") or "").strip().lower()
            out["priority"] = GRADE_WEIGHT_TO_PRIORITY.get(gw, 3)

        # Effort / cognitive load normalization
        if "effort" in out and "cognitive_load" not in out and out["effort"]:
            out["cognitive_load"] = EFFORT_TO_LOAD.get(str(out["effort"]).upper(), 2)

        # Clean empty deadline_day
        dd = out.get("deadline_day")
        if isinstance(dd, str) and dd.strip().lower() in ("", "none", "null", "empty", "(empty)"):
            out["deadline_day"] = None
            if out.get("category", "DEADLINE") == "DEADLINE":
                out["category"] = "HABIT"

        if not out.get("title"):
            out["title"] = out.get("task_id", "Untitled Task")

        raw_rhythm = str(out.get("work_rhythm") or "").strip().upper()
        if raw_rhythm in WORK_RHYTHM_BOUNDS:
            out["work_rhythm"] = raw_rhythm
            if out.get("min_chunk_min") is None and out.get("max_chunk_min") is None:
                out["min_chunk_min"], out["max_chunk_min"] = WORK_RHYTHM_BOUNDS[raw_rhythm]
        elif raw_rhythm == "CUSTOM":
            out["work_rhythm"] = "CUSTOM"
        else:
            out["work_rhythm"] = None if not out.get("work_rhythm") else raw_rhythm

        if out.get("preferred_window") is not None:
            pw = str(out.get("preferred_window") or "").strip().upper()
            out["preferred_window"] = pw if pw in ("MORNING", "AFTERNOON", "EVENING", "ANYTIME") else None

        if "avoid_windows" in out:
            raw_aw = out.get("avoid_windows")
            if isinstance(raw_aw, list):
                out["avoid_windows"] = [
                    str(w).strip().upper()
                    for w in raw_aw
                    if str(w or "").strip().upper() in ("MORNING", "AFTERNOON", "EVENING")
                ]
            else:
                out["avoid_windows"] = []

        if "avoid_days" in out:
            raw_ad = out.get("avoid_days")
            if isinstance(raw_ad, list):
                out["avoid_days"] = [str(d).strip() for d in raw_ad if str(d or "").strip()]
            else:
                out["avoid_days"] = []

        if out.get("start_after") is not None and not str(out.get("start_after")).strip():
            out["start_after"] = None

        if out.get("min_chunk_min") is None or int(out.get("min_chunk_min", 0) or 0) < 15:
            out["min_chunk_min"] = 45

        if "attachments" in out:
            raw_atts = out.get("attachments")
            norm_atts: List[Dict[str, Any]] = []
            if isinstance(raw_atts, list):
                for item in raw_atts:
                    if isinstance(item, TaskAttachment):
                        norm_atts.append(item.model_dump(mode="json"))
                    elif isinstance(item, dict) and (item.get("filename") or item.get("name")):
                        fname = str(item.get("filename") or item.get("name")).strip()
                        lower_f = fname.lower()
                        inferred_ext = (
                            "PDF"
                            if lower_f.endswith(".pdf")
                            else "MD"
                            if lower_f.endswith((".md", ".markdown"))
                            else "TXT"
                            if lower_f.endswith(".txt")
                            else "ICS"
                            if lower_f.endswith(".ics")
                            else "FILE"
                        )
                        att_copy = dict(item)
                        att_copy["filename"] = fname
                        att_copy["file_type"] = str(att_copy.get("file_type") or inferred_ext).upper()
                        norm_atts.append(att_copy)
                    elif isinstance(item, str) and item.strip():
                        fname = item.strip()
                        lower_f = fname.lower()
                        inferred_ext = (
                            "PDF"
                            if lower_f.endswith(".pdf")
                            else "MD"
                            if lower_f.endswith((".md", ".markdown"))
                            else "TXT"
                            if lower_f.endswith(".txt")
                            else "ICS"
                            if lower_f.endswith(".ics")
                            else "FILE"
                        )
                        norm_atts.append({"filename": fname, "file_type": inferred_ext})
            out["attachments"] = norm_atts

        return out

    @model_validator(mode="after")
    def apply_auto_splitting_default(self) -> "Task":
        """Apply explicit work_rhythm bounds when omitted, then auto-split >max_chunk_min unless locked."""
        rhythm = (self.work_rhythm or "").strip().upper()
        if (
            rhythm in WORK_RHYTHM_BOUNDS
            and "min_chunk_min" not in self.model_fields_set
            and "max_chunk_min" not in self.model_fields_set
        ):
            self.min_chunk_min, self.max_chunk_min = WORK_RHYTHM_BOUNDS[rhythm]
        if "is_splittable" not in self.model_fields_set and self.duration_min > self.max_chunk_min:
            self.is_splittable = True
        return self

    def get_planned_duration_min(self) -> int:
        """
        T_planned for the solvers.
        * buffer_mode == 'HABIT' (default): Feature 001 / V0 behaviour via planned_duration_min.
        * buffer_mode == 'COGNITIVE_LOAD': Presentation2 RoundUp_15(duration * α_load).
        """
        return planned_duration_for_task_mode(
            estimate_min=self.duration_min,
            buffer_multiplier=self.buffer_multiplier,
            cognitive_load=self.cognitive_load,
            buffer_mode=self.buffer_mode,
            alpha_light=self.alpha_light,
            alpha_heavy=self.alpha_heavy,
        )

    def get_planned_slots(self) -> int:
        return minutes_to_slots(self.get_planned_duration_min())

    def resolve_deadline_status(
        self, week_start_iso: str = "2026-11-02T00:00:00+07:00"
    ) -> Tuple[Optional[int], bool, bool]:
        """
        A12: Resolve task deadline into (slot, is_past_due, beyond_horizon).
        Allows callers to distinguish genuine past-due ISO timestamps from Monday 00:00.
        """
        if self.due:
            return iso_to_slot_with_status(
                self.due, week_start_iso=week_start_iso, is_end_or_deadline=True
            )
        if self.deadline_day:
            d_time = self.deadline_time if self.deadline_time else "23:59"
            return day_time_to_slot(self.deadline_day, d_time, is_end_or_deadline=True), False, False
        return None, False, False

    def resolve_start_after_slot(self, week_start_iso: str = "2026-11-02T00:00:00+07:00") -> Optional[int]:
        """Resolve optional release lower bound (`start_after`) into a 0-based slot index."""
        raw = (self.start_after or "").strip()
        if not raw:
            return None
        try:
            if re.match(r"^\d{4}-\d{2}-\d{2}", raw):
                return iso_to_slot(raw, week_start_iso=week_start_iso, is_end_or_deadline=False)
            if re.match(r"^\d{1,2}:\d{2}$", raw):
                return parse_time_to_slot_offset(raw, is_end_or_deadline=False)
            if " " in raw:
                day_part, time_part = raw.rsplit(" ", 1)
                if re.match(r"^\d{1,2}:\d{2}$", time_part):
                    return day_time_to_slot(day_part.strip(), time_part.strip(), is_end_or_deadline=False)
            return day_time_to_slot(raw, "00:00", is_end_or_deadline=False)
        except Exception:
            return None

    def resolve_deadline_slot(self, week_start_iso: str = "2026-11-02T00:00:00+07:00") -> Optional[int]:
        """
        Resolve task deadline into a 0-based slot index.
        Returns None if the task has no deadline (e.g., HABIT / chores).
        Supports both `due` (ISO-8601) and (`deadline_day`, `deadline_time`).
        """
        if self.due:
            return iso_to_slot(self.due, week_start_iso=week_start_iso, is_end_or_deadline=True)
        if self.deadline_day:
            d_time = self.deadline_time if self.deadline_time else "23:59"
            return day_time_to_slot(self.deadline_day, d_time, is_end_or_deadline=True)
        return None

    def format_deadline_label(self, week_start_iso: str = "2026-11-02T00:00:00+07:00") -> str:
        slot = self.resolve_deadline_slot(week_start_iso=week_start_iso)
        if slot is None:
            return "No deadline (Flexible / Habit)"
        if self.deadline_day:
            return f"{self.deadline_day} {self.deadline_time or '23:59'}"
        day_name, time_str = slot_to_day_time(slot, is_end_time=True)
        return f"{day_name} {time_str}"


class TaskChunk(BaseModel):
    """Represents a schedulable unit (either an atomic task or one chunk of a splittable task)."""
    chunk_id: str
    task_id: str
    title: str
    chunk_index: int = 1
    total_chunks: int = 1
    duration_min: int
    duration_slots: int
    deadline_slot: Optional[int] = None
    deadline_str: str = "No deadline"
    priority: int = 3
    depends_on: List[str] = Field(default_factory=list)
    original_order: int = 0
    is_splittable: bool = False
    min_chunk_min: int = 45
    cognitive_load: Optional[int] = None
    category: str = "DEADLINE"
    preferred_window: Optional[str] = None


class ScheduleBlock(BaseModel):
    block_id: str = Field(default="")
    task_id: str
    title: str
    day: str
    start_time: str
    end_time: str
    start_iso: str = Field(default="")
    end_iso: str = Field(default="")
    start_slot: int
    end_slot: int
    duration_min: int = 0
    priority: int = 3
    category: str = "DEADLINE"
    cognitive_load: Optional[int] = None
    actual_duration_min: Optional[int] = None
    deadline_str: str = ""
    deadline_slot: Optional[int] = None
    chunk_index: int = 1
    total_chunks: int = 1
    part: int = 1
    parts: int = 1
    state: str = "ACCEPTED"  # ACCEPTED | PROPOSED | PINNED | DONE
    reason: str = ""
    reasons: List[Dict[str, Any]] = Field(default_factory=list)
    allowed_starts: List[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def populate_computed_fields(self) -> "ScheduleBlock":
        if not self.block_id:
            self.block_id = f"{self.task_id}_P{self.chunk_index}"
        if self.duration_min <= 0:
            self.duration_min = (self.end_slot - self.start_slot) * MINUTES_PER_SLOT
        self.part = self.chunk_index
        self.parts = self.total_chunks
        return self


class OverloadReport(BaseModel):
    error_type: str = Field(..., description="CAPACITY_SHORTAGE | FRAGMENTATION_FAILURE")
    type: str = Field(default="NOT_ENOUGH_TIME", description="NOT_ENOUGH_TIME | NO_SCHEDULE_FOUND")
    message: str
    deadline: str
    deadline_slot: Optional[int] = None
    total_free_minutes_available: int
    total_planned_work_minutes: int
    shortage_minutes: int
    unplaced_tasks: List[str] = Field(default_factory=list)
    suggested_actions: List[str] = Field(default_factory=list)
    options: List[Dict[str, Any]] = Field(default_factory=list)


class ScheduleSummary(BaseModel):
    total_tasks_requested: int
    tasks_placed: int
    tasks_unplaced: int
    parts_total: int = 0
    parts_placed: int = 0
    parts_unplaced: int = 0
    hard_constraint_violations: int = 0
    deadline_satisfaction_rate: float = 100.0
    free_slots_remaining: int = 0
    occupied_slots: int = 0
    sleep_slots: int = 0
    block_slots: int = 0
    rest_slots: int = 0
    fragmentation_index: float = 0.0
    experience_rating: float = 1.0
    experience_label: str = "1 - Comfortable"
    crunch_tier_used: int = 0
    early_extension_alerts: List[Dict[str, Any]] = Field(default_factory=list)


class ScheduleOutput(BaseModel):
    status: str = Field(..., description="SUCCESS | PARTIAL_OVERLOAD | INFEASIBLE_CAPACITY | NO_SCHEDULE_FOUND")
    solver_used: str
    execution_time_ms: float
    determinism_hash: str = ""
    summary: ScheduleSummary
    blocks: List[ScheduleBlock] = Field(default_factory=list)
    unplaced_tasks: List[Dict[str, Any]] = Field(default_factory=list)
    overload_reports: List[OverloadReport] = Field(default_factory=list)
    overload: Optional[OverloadReport] = None
    warnings: List[str] = Field(default_factory=list)
    grid_states: Optional[List[str]] = None


class DisruptionEvent(BaseModel):
    event_id: str = Field(default="DISRUPTION_1")
    title: str = Field(default="Urgent Interruption")
    day_of_week: str = Field(default="Wednesday")
    start_time: str = Field(default="08:00")
    end_time: str = Field(default="10:00")
    now_day: Optional[str] = Field(default=None)
    now_time: Optional[str] = Field(default=None)
    now_iso: Optional[str] = Field(default=None)


class RepairChange(BaseModel):
    block_id: str
    task_id: str
    title: str
    old_day: str
    old_start_time: str
    old_end_time: str
    old_start_slot: int
    old_end_slot: int
    new_day: Optional[str] = None
    new_start_time: Optional[str] = None
    new_end_time: Optional[str] = None
    new_start_slot: Optional[int] = None
    new_end_slot: Optional[int] = None
    status: str = "MOVED"  # MOVED | UNPLACED | UNCHANGED


class RepairOutput(BaseModel):
    status: str
    repair_mode: str  # LOCAL_INSERTION | FULL_REBUILD | RIPPLE_SHIFT
    execution_time_ms: float
    stability_score: float
    total_unaffected_blocks: int
    unchanged_unaffected_blocks: int
    directly_hit_blocks: int
    moved_blocks_count: int
    unplaced_blocks_count: int
    changes: List[RepairChange] = Field(default_factory=list)
    schedule: ScheduleOutput

