"""
Schedule Controller & Orchestration Engine (Pure Domain Service).
Routes solve requests across EDF, LST, WSPT, SCORED_GREEDY (Pattern 3+4+7), Backtracking,
Local Repair (M4), Estimate Buffer (Feature 001 + Presentation2 COGNITIVE_LOAD), and Overload Triage (Feature 002).
"""

from datetime import datetime, timedelta, timezone
import math
from typing import Any, Dict, List, Optional, Tuple, Type

from smartschedule.core.config import ALPHA_HEAVY_DEFAULT, ALPHA_LIGHT_DEFAULT
from smartschedule.core.estimate_buffer import (
    alphas_for_estimate_habit,
    buffer_reason,
    multiplier_for_habit,
    multiplier_for_load,
)
from smartschedule.core.grid_manager import TimeGridManager
from smartschedule.core.models import (
    WORK_RHYTHM_BOUNDS,
    CommitmentsProfile,
    DisruptionEvent,
    ScheduleBlock,
    ScheduleOutput,
    SleepSchedule,
    Task,
)
from smartschedule.core.overload_triage import OverloadTriageEngine
from smartschedule.core.solvers.base_solver import BaseScheduler
from smartschedule.core.solvers.local_repair import LocalRepairEngine
from smartschedule.core.solvers.registry import SOLVER_REGISTRY, resolve_solver
from smartschedule.core.utils import (
    SLOTS_PER_WEEK,
    day_time_to_slot,
    iso_to_slot,
    parse_time_to_slot_offset,
    resolve_avoid_day_rules,
    round_up_to_15,
    slot_to_day_time,
    slot_to_iso,
)


class ScheduleController:
    """Central domain facade used by both CLI benchmarks and FastAPI endpoints."""

    SOLVER_REGISTRY: Dict[str, Type[BaseScheduler]] = SOLVER_REGISTRY

    @classmethod
    def get_solver(cls, algorithm: str = "EDF") -> BaseScheduler:
        key = (algorithm or "EDF").strip().upper()
        if cls.SOLVER_REGISTRY is not SOLVER_REGISTRY:
            solver_cls = cls.SOLVER_REGISTRY.get(key)
            if solver_cls is not None:
                return solver_cls()
        return resolve_solver(key)

    @classmethod
    def expand_personal_habits(cls, profile: CommitmentsProfile, tasks: List[Task]) -> List[Task]:
        """
        Presentation2.pdf Slide 6: Convert structured PersonalHabit tuples
        (Name, PreferredWindow, Frequency, Duration) into flexible HABIT tasks if not already included.
        """
        habits = getattr(profile, "personal_habits", None) or []
        if not habits:
            return list(tasks)

        existing_ids = {t.task_id for t in tasks}
        expanded: List[Task] = list(tasks)
        day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        now_slot = BaseScheduler.resolve_now_slot(profile)
        now_day = min(6, max(0, now_slot // 96))
        span_days = max(1, 7 - now_day)

        for h in habits:
            # Spread habit occurrences cleanly across remaining days and honor preferred_window (Q7.3 = A3)
            freq = max(1, int(h.frequency_per_week))
            pref_win = (h.preferred_window or "ANYTIME").strip().upper()
            avoid_list = list(getattr(h, "avoid_days", None) or [])
            excl_weekdays, excl_exact = resolve_avoid_day_rules(avoid_list)
            candidate_days = [
                d
                for d in range(now_day, 7)
                if d not in excl_exact and (d % 7) not in excl_weekdays
            ]
            if not candidate_days:
                candidate_days = list(range(now_day, 7))
            for occ in range(1, freq + 1):
                tid = f"{h.habit_id}_{occ}" if freq > 1 else h.habit_id
                if tid in existing_ids:
                    continue
                existing_ids.add(tid)
                if len(candidate_days) >= freq:
                    target_day_idx = candidate_days[((occ - 1) * len(candidate_days)) // freq]
                else:
                    target_day_idx = candidate_days[(occ - 1) % len(candidate_days)]
                start_after_str = f"{day_names[target_day_idx]} 00:00" if target_day_idx > now_day else None
                expanded.append(
                    Task(
                        task_id=tid,
                        title=f"{h.name} (#{occ})" if freq > 1 else h.name,
                        duration_min=h.duration_min,
                        deadline_day=None,
                        priority=1,
                        category=h.category or "HABIT",
                        is_splittable=False,
                        cognitive_load=h.cognitive_load,
                        start_after=start_after_str,
                        preferred_window=pref_win,
                        avoid_days=list(avoid_list),
                    )
                )
        return expanded

    @classmethod
    def apply_profile_work_rhythm(cls, profile: CommitmentsProfile, tasks: List[Task]) -> List[Task]:
        """Apply profile.default_work_rhythm chunk bounds to tasks without explicit per-task chunk bounds."""
        rhythm = str(getattr(profile, "default_work_rhythm", None) or "").strip().upper()
        if rhythm not in WORK_RHYTHM_BOUNDS:
            return list(tasks)
        lo_m, hi_m = WORK_RHYTHM_BOUNDS[rhythm]
        out: List[Task] = []
        for t in tasks:
            if str(getattr(t, "category", "") or "").strip().upper() == "HABIT":
                out.append(t)
                continue
            if (
                t.work_rhythm is None
                and getattr(t, "target_chunk_count", None) is None
                and "max_chunk_min" not in t.model_fields_set
            ):
                upd: Dict[str, Any] = {
                    "work_rhythm": rhythm,
                    "min_chunk_min": lo_m,
                    "max_chunk_min": hi_m,
                }
                if "is_splittable" not in t.model_fields_set and t.get_planned_duration_min() > hi_m:
                    upd["is_splittable"] = True
                t_copy = t.model_copy(update=upd, deep=True)
                t_copy.model_fields_set.update(upd.keys())
                out.append(t_copy)
            else:
                out.append(t)
        return out

    @classmethod
    def solve_schedule(
        cls,
        profile: CommitmentsProfile,
        tasks: List[Task],
        algorithm: str = "EDF",
        pinned_blocks: Optional[List[ScheduleBlock]] = None,
    ) -> Tuple[ScheduleOutput, TimeGridManager]:
        solver = cls.get_solver(algorithm)
        all_tasks = cls.expand_personal_habits(profile, tasks)
        buffered_tasks = cls.apply_estimate_buffer(profile, all_tasks)
        rhythm_tasks = cls.apply_profile_work_rhythm(profile, buffered_tasks)
        out, grid = solver.solve(profile, rhythm_tasks, pinned_blocks=pinned_blocks)
        seen_bids: set[str] = set()
        for blk in out.blocks:
            if blk.block_id in seen_bids:
                suffix = 2
                while f"{blk.task_id}_P{suffix}" in seen_bids:
                    suffix += 1
                blk.block_id = f"{blk.task_id}_P{suffix}"
            seen_bids.add(blk.block_id)
        cls.annotate_estimate_buffer(profile, rhythm_tasks, out)
        OverloadTriageEngine.enrich_schedule_overload(out, profile, rhythm_tasks)
        return out, grid

    @classmethod
    def solve_adaptive(
        cls,
        profile: CommitmentsProfile,
        tasks: List[Task],
        algorithm: Optional[str] = None,
        pinned_blocks: Optional[List[ScheduleBlock]] = None,
    ) -> Tuple[ScheduleOutput, TimeGridManager, bool]:
        """
        Production-grade adaptive solver routing (Pattern P11 / Fix M-7):
        Defaults to `SCORED_GREEDY` and automatically escalates to `HYBRID_ALNS` when
        tasks remain unplaced under non-overloaded capacity, while keeping `solve_schedule`
        100% unchanged for deterministic benchmark suites.
        """
        req_algo = (algorithm or "SCORED_GREEDY").strip().upper()
        out, grid = cls.solve_schedule(
            profile=profile,
            tasks=tasks,
            algorithm=req_algo,
            pinned_blocks=pinned_blocks,
        )
        escalated = False
        is_hard_capacity_overload = (
            out.overload is not None
            and getattr(out.overload, "error_type", "") == "CAPACITY_SHORTAGE"
            and int(getattr(out.overload, "shortage_minutes", 0) or 0) > 120
        )
        if (
            req_algo == "SCORED_GREEDY"
            and out.summary.tasks_unplaced > 0
            and "HYBRID_ALNS" in cls.SOLVER_REGISTRY
            and not is_hard_capacity_overload
        ):
            alns_out, alns_grid = cls.solve_schedule(
                profile=profile,
                tasks=tasks,
                algorithm="HYBRID_ALNS",
                pinned_blocks=pinned_blocks,
            )
            if (
                alns_out.summary.tasks_unplaced < out.summary.tasks_unplaced
                or alns_out.summary.deadline_satisfaction_rate > out.summary.deadline_satisfaction_rate
            ):
                out, grid, escalated = alns_out, alns_grid, True
        return out, grid, escalated

    @classmethod
    def build_empty_current_week_profile(
        cls,
        student_id: str = "STUDENT_USER",
        daily_start_time: str = "23:30",
        daily_end_time: str = "06:30",
        focus_preference: str = "BALANCED",
        estimate_habit: Optional[str] = "SOMETIMES",
        reference_dt: Optional[datetime] = None,
    ) -> CommitmentsProfile:
        """
        Build a clean, empty current-week CommitmentsProfile anchored to local Monday 00:00:00+07:00
        without touching `data/presets/*` (enforces biological >= 6h sleep floor, Pattern P6).
        """
        tz_vn = timezone(timedelta(hours=7))
        now_dt = reference_dt.astimezone(tz_vn) if reference_dt is not None else datetime.now(tz_vn)
        monday_dt = (now_dt - timedelta(days=now_dt.weekday())).replace(
            hour=0, minute=0, second=0, microsecond=0
        )

        s_slot = parse_time_to_slot_offset(daily_start_time, is_end_or_deadline=False)
        e_slot = parse_time_to_slot_offset(daily_end_time, is_end_or_deadline=False)
        sleep_min = ((e_slot - s_slot) % 96) * 15
        if sleep_min == 0:
            sleep_min = 24 * 60
        if sleep_min < 360:
            raise ValueError(
                f"Thời lượng giấc ngủ ({sleep_min} phút) thấp hơn mức an toàn sinh học tối thiểu 6 tiếng (360 phút)."
            )

        alpha_light, alpha_heavy = alphas_for_estimate_habit(estimate_habit)
        return CommitmentsProfile(
            student_id=student_id,
            planning_week_start=monday_dt.isoformat(),
            now=now_dt.replace(second=0, microsecond=0).isoformat(),
            sleep_schedule=SleepSchedule(
                daily_start_time=daily_start_time,
                daily_end_time=daily_end_time,
                is_hard_lock=True,
            ),
            fixed_events=[],
            estimate_habit=estimate_habit,
            focus_preference=focus_preference,
            buffer_mode="COGNITIVE_LOAD",
            alpha_light=alpha_light,
            alpha_heavy=alpha_heavy,
            personal_habits=[],
        )

    @classmethod
    def inspect_repair_ergonomics(
        cls,
        profile: CommitmentsProfile,
        repair_out: Any,
    ) -> Dict[str, Any]:
        """
        Post-check moved blocks after `LocalRepairEngine` (`LOCAL_INSERTION`, Pattern P8)
        to detect whether any heavy (`load >= 3`) block landed in an energy trough (`E <= 1.25`).
        """
        energy_prof = profile.get_energy_profile()
        moved_ids = {
            ch.block_id
            for ch in (getattr(repair_out, "changes", None) or [])
            if getattr(ch, "status", "") == "MOVED"
        }
        blocks = getattr(getattr(repair_out, "schedule", None), "blocks", None) or []
        low_energy_heavy_moves: List[Dict[str, Any]] = []

        for blk in blocks:
            if blk.block_id not in moved_ids:
                continue
            load = blk.cognitive_load if blk.cognitive_load is not None else 2
            span = max(1, blk.end_slot - blk.start_slot)
            avg_e = sum(energy_prof.level_for_slot(s) for s in range(blk.start_slot, blk.end_slot)) / float(span)
            if load >= 3 and avg_e <= 1.25:
                low_energy_heavy_moves.append(
                    {
                        "block_id": blk.block_id,
                        "task_id": blk.task_id,
                        "title": blk.title,
                        "day": blk.day,
                        "start_time": blk.start_time,
                        "end_time": blk.end_time,
                        "avg_energy": round(avg_e, 2),
                    }
                )

        unplaced_list = getattr(getattr(repair_out, "schedule", None), "unplaced_tasks", None) or []
        return {
            "has_ergonomic_degradation": len(low_energy_heavy_moves) > 0,
            "low_energy_heavy_moves": low_energy_heavy_moves,
            "unplaced_count": len(unplaced_list),
        }

    # ------------------------------------------------------------------
    # Pattern 1 / Feature 001 — Estimate buffer (HABIT + COGNITIVE_LOAD)
    # ------------------------------------------------------------------
    @staticmethod
    def _has_custom_task_cognitive_buffer(t: Task, profile: CommitmentsProfile) -> bool:
        """Detect per-task calibrated category buffers (`CrossWeekPreferenceAdapter`, Fix M-1 / B6)."""
        if str(getattr(t, "buffer_mode", "HABIT")).strip().upper() != "COGNITIVE_LOAD":
            return False
        return (
            abs(float(t.alpha_light) - ALPHA_LIGHT_DEFAULT) > 1e-6
            or abs(float(t.alpha_heavy) - ALPHA_HEAVY_DEFAULT) > 1e-6
        )

    @staticmethod
    def _normalize_post_buffer_chunking(t: Task) -> Task:
        """
        Keep chunk bounds legal & ergonomic AFTER buffer expansion:
          - If `target_chunk_count >= 2` and `is_splittable`: calibrate `min_chunk_min`/`max_chunk_min`
            so `split_task_into_chunks()` emits `target_chunk_count` balanced sessions.
          - If user did not lock `is_splittable` and post-buffer duration exceeds 180m
            (L2 streak hard cap), enable `is_splittable=True` with 45-90m chunks.
        """
        planned_min = t.get_planned_duration_min()
        t_cur = t
        if (
            "is_splittable" not in t_cur.model_fields_set
            and t_cur.work_rhythm is None
            and planned_min > 180
        ):
            upd_auto: Dict[str, Any] = {
                "is_splittable": True,
                "min_chunk_min": 45,
                "max_chunk_min": 90,
            }
            t_cur = t_cur.model_copy(update=upd_auto, deep=True)
            t_cur.model_fields_set.update(upd_auto.keys())

        k_target = getattr(t_cur, "target_chunk_count", None)
        if k_target and int(k_target) >= 2 and t_cur.is_splittable and planned_min >= 30:
            k = min(int(k_target), max(2, planned_min // 15))
            total_slots = max(2, (planned_min + 14) // 15)
            ideal_hi_slots = max(1, math.ceil(total_slots / float(k)))
            ideal_lo_slots = max(1, total_slots // k)
            new_max = max(15, min(180, ideal_hi_slots * 15))
            new_min = max(15, min(new_max, ideal_lo_slots * 15))
            upd_k = {"min_chunk_min": new_min, "max_chunk_min": new_max}
            t_cur = t_cur.model_copy(update=upd_k, deep=True)
            t_cur.model_fields_set.update(upd_k.keys())
        return t_cur

    @classmethod
    def apply_estimate_buffer(cls, profile: CommitmentsProfile, tasks: List[Task]) -> List[Task]:
        """
        Return copies of `tasks` with duration buffer settings derived from `profile`
        while strictly preserving per-task category-calibrated `alpha_light`/`alpha_heavy` (Fix M-1):
          * buffer_mode == 'COGNITIVE_LOAD': sets α_light (1.20) / α_heavy (1.35) + RoundUp_15.
          * buffer_mode == 'HABIT' (default): Feature 001 (`RARELY` / `SOMETIMES` / `OFTEN`), V0 unchanged if None.
        """
        buf_mode = getattr(profile, "buffer_mode", "HABIT")
        if buf_mode == "COGNITIVE_LOAD":
            a_light = getattr(profile, "alpha_light", ALPHA_LIGHT_DEFAULT)
            a_heavy = getattr(profile, "alpha_heavy", ALPHA_HEAVY_DEFAULT)
            out_tasks: List[Task] = []
            for t in tasks:
                if str(getattr(t, "buffer_mode", "HABIT")).strip().upper() == "NONE":
                    t_b = t.model_copy(update={"buffer_mode": "NONE", "buffer_multiplier": 1.0}, deep=True)
                elif cls._has_custom_task_cognitive_buffer(t, profile):
                    t_b = t.model_copy(
                        update={
                            "buffer_mode": "COGNITIVE_LOAD",
                            "buffer_multiplier": multiplier_for_load(t.cognitive_load, t.alpha_light, t.alpha_heavy),
                        },
                        deep=True,
                    )
                    t_b.model_fields_set.update({"buffer_mode", "alpha_light", "alpha_heavy", "buffer_multiplier"})
                else:
                    t_b = t.model_copy(
                        update={
                            "buffer_mode": "COGNITIVE_LOAD",
                            "alpha_light": a_light,
                            "alpha_heavy": a_heavy,
                            "buffer_multiplier": multiplier_for_load(t.cognitive_load, a_light, a_heavy),
                        },
                        deep=True,
                    )
                out_tasks.append(cls._normalize_post_buffer_chunking(t_b))
            return out_tasks

        habit = getattr(profile, "estimate_habit", None)
        out_tasks = []
        for t in tasks:
            if str(getattr(t, "buffer_mode", "HABIT")).strip().upper() == "NONE":
                t_b = t.model_copy(update={"buffer_mode": "NONE", "buffer_multiplier": 1.0}, deep=True)
            elif cls._has_custom_task_cognitive_buffer(t, profile):
                t_b = t.model_copy(
                    update={
                        "buffer_mode": "COGNITIVE_LOAD",
                        "buffer_multiplier": multiplier_for_load(t.cognitive_load, t.alpha_light, t.alpha_heavy),
                    },
                    deep=True,
                )
                t_b.model_fields_set.update({"buffer_mode", "alpha_light", "alpha_heavy", "buffer_multiplier"})
            elif habit:
                multiplier = multiplier_for_habit(habit)
                t_b = t.model_copy(update={"buffer_mode": "HABIT", "buffer_multiplier": multiplier}, deep=True)
            else:
                t_b = t
            out_tasks.append(cls._normalize_post_buffer_chunking(t_b))
        return out_tasks

    @classmethod
    def annotate_estimate_buffer(
        cls, profile: CommitmentsProfile, buffered_tasks: List[Task], out: ScheduleOutput
    ) -> None:
        """Attach an ESTIMATE_BUFFER reason to every block whose planned time was increased."""
        habit = getattr(profile, "estimate_habit", None)
        buf_mode = getattr(profile, "buffer_mode", "HABIT")
        has_task_cog = any(
            str(getattr(t, "buffer_mode", "")).strip().upper() == "COGNITIVE_LOAD" for t in buffered_tasks
        )
        if not habit and buf_mode != "COGNITIVE_LOAD" and not has_task_cog:
            return
        task_map = {t.task_id: t for t in buffered_tasks}
        for block in out.blocks:
            task = task_map.get(block.task_id)
            if task is None or task.buffer_multiplier <= 1.0:
                continue
            planned = task.get_planned_duration_min()
            if planned <= round_up_to_15(task.duration_min):
                continue
            if any(r.get("code") == "ESTIMATE_BUFFER" for r in block.reasons):
                continue
            block.reasons.append(buffer_reason(task.duration_min, planned, task.buffer_multiplier, habit))

    @classmethod
    def verify_determinism(
        cls,
        profile: CommitmentsProfile,
        tasks: List[Task],
        algorithm: str = "EDF",
        runs: int = 3,
    ) -> Dict[str, Any]:
        hashes: List[str] = []
        latencies: List[float] = []
        first_output: Optional[ScheduleOutput] = None

        for _ in range(max(2, runs)):
            out, _ = cls.solve_schedule(profile, tasks, algorithm=algorithm)
            hashes.append(out.determinism_hash)
            latencies.append(out.execution_time_ms)
            if first_output is None:
                first_output = out

        return {
            "is_deterministic": len(set(hashes)) == 1,
            "runs": len(hashes),
            "hashes": hashes,
            "unique_hash": hashes[0] if hashes else "",
            "latencies_ms": latencies,
            "avg_latency_ms": round(sum(latencies) / float(len(latencies)), 4) if latencies else 0.0,
            "schedule": first_output,
        }

    @classmethod
    def compute_schedule_insights(
        cls,
        profile: CommitmentsProfile,
        out: ScheduleOutput,
    ) -> Dict[str, Any]:
        """Compute Circadian energy alignment and category-batching insights for UI/Lab telemetry."""
        energy_prof = profile.get_energy_profile()
        sorted_blocks = sorted(out.blocks, key=lambda b: (b.start_slot, b.end_slot))
        block_energies: Dict[str, float] = {}

        total_energy_sum = 0.0
        peak_matched = 0
        deep_total = 0
        deep_peak_matched = 0

        for b in sorted_blocks:
            span = max(1, b.end_slot - b.start_slot)
            avg_e = sum(energy_prof.level_for_slot(s) for s in range(b.start_slot, b.end_slot)) / float(span)
            avg_e_round = round(avg_e, 2)
            block_energies[b.block_id] = avg_e_round
            total_energy_sum += avg_e
            if avg_e >= 2.5:
                peak_matched += 1
            load = b.cognitive_load if b.cognitive_load is not None else 2
            if load >= 2:
                deep_total += 1
                if avg_e >= 2.5:
                    deep_peak_matched += 1

        context_switches = 0
        batched_pairs = 0
        for idx in range(1, len(sorted_blocks)):
            prev_b = sorted_blocks[idx - 1]
            cur_b = sorted_blocks[idx]
            same_day = (prev_b.start_slot // 96) == (cur_b.start_slot // 96)
            gap = cur_b.start_slot - prev_b.end_slot
            if same_day and 0 <= gap <= 2:
                if (prev_b.category or "").upper() == (cur_b.category or "").upper():
                    batched_pairs += 1
                else:
                    context_switches += 1

        total_blocks = len(sorted_blocks)
        peak_rate = round(100.0 * peak_matched / total_blocks, 1) if total_blocks > 0 else 100.0
        deep_rate = round(100.0 * deep_peak_matched / deep_total, 1) if deep_total > 0 else peak_rate
        avg_lvl = round(total_energy_sum / total_blocks, 2) if total_blocks > 0 else 0.0

        return {
            "block_energies": block_energies,
            "peak_match_rate_pct": peak_rate,
            "deep_peak_match_pct": deep_rate,
            "avg_energy_level": avg_lvl,
            "context_switches": context_switches,
            "batched_pairs": batched_pairs,
        }

    @classmethod
    def compare_algorithms(
        cls,
        profile: CommitmentsProfile,
        tasks: List[Task],
        algo_left: str = "GREEDY_EDF_FIRST_FIT",
        algo_right: str = "GREEDY_LST_BEST_FIT",
    ) -> Dict[str, Any]:
        out_left, _ = cls.solve_schedule(profile, tasks, algorithm=algo_left)
        out_right, _ = cls.solve_schedule(profile, tasks, algorithm=algo_right)

        ins_left = cls.compute_schedule_insights(profile, out_left)
        ins_right = cls.compute_schedule_insights(profile, out_right)

        left_blk_map = {(b.task_id, b.chunk_index): b for b in out_left.blocks}
        right_blk_map = {(b.task_id, b.chunk_index): b for b in out_right.blocks}
        all_keys = sorted(set(left_blk_map.keys()) | set(right_blk_map.keys()))

        block_diffs: List[Dict[str, Any]] = []
        diff_blocks = 0
        for k in all_keys:
            lb = left_blk_map.get(k)
            rb = right_blk_map.get(k)
            l_span = (lb.start_slot, lb.end_slot) if lb else None
            r_span = (rb.start_slot, rb.end_slot) if rb else None
            changed = l_span != r_span
            if changed:
                diff_blocks += 1
            ref = lb or rb
            block_diffs.append(
                {
                    "task_id": k[0],
                    "chunk_index": k[1],
                    "total_chunks": ref.total_chunks if ref else 1,
                    "title": ref.title if ref else k[0],
                    "category": ref.category if ref else "DEADLINE",
                    "cognitive_load": ref.cognitive_load if ref else 2,
                    "priority": ref.priority if ref else 3,
                    "changed": changed,
                    "left_slot": lb.start_slot if lb else None,
                    "left_day": lb.day if lb else None,
                    "left_time": f"{lb.start_time}–{lb.end_time}" if lb else "UNPLACED",
                    "left_start_iso": lb.start_iso if lb else None,
                    "left_energy": ins_left["block_energies"].get(lb.block_id) if lb else None,
                    "left_reasons": [r.get("code") for r in (lb.reasons or []) if isinstance(r, dict) and r.get("code")] if lb else [],
                    "right_slot": rb.start_slot if rb else None,
                    "right_day": rb.day if rb else None,
                    "right_time": f"{rb.start_time}–{rb.end_time}" if rb else "UNPLACED",
                    "right_start_iso": rb.start_iso if rb else None,
                    "right_energy": ins_right["block_energies"].get(rb.block_id) if rb else None,
                    "right_reasons": [r.get("code") for r in (rb.reasons or []) if isinstance(r, dict) and r.get("code")] if rb else [],
                    "delta_slots": (rb.start_slot - lb.start_slot) if (lb and rb) else None,
                }
            )

        highlights: List[str] = []
        if out_right.summary.deadline_satisfaction_rate != out_left.summary.deadline_satisfaction_rate:
            dl_d = out_right.summary.deadline_satisfaction_rate - out_left.summary.deadline_satisfaction_rate
            highlights.append(
                f"Đạt hạn chót: {out_right.solver_used} {'+' if dl_d > 0 else ''}{dl_d:.1f}% "
                f"({out_left.summary.deadline_satisfaction_rate:.1f}% → {out_right.summary.deadline_satisfaction_rate:.1f}%)."
            )
        if ins_right["deep_peak_match_pct"] != ins_left["deep_peak_match_pct"]:
            pk_d = ins_right["deep_peak_match_pct"] - ins_left["deep_peak_match_pct"]
            highlights.append(
                f"Khớp khung giờ đỉnh Circadian (Load≥2): {out_right.solver_used} {'+' if pk_d > 0 else ''}{pk_d:.1f}% "
                f"({ins_left['deep_peak_match_pct']:.1f}% → {ins_right['deep_peak_match_pct']:.1f}%)."
            )
        if ins_right["context_switches"] != ins_left["context_switches"]:
            sw_d = ins_right["context_switches"] - ins_left["context_switches"]
            verb = "giảm" if sw_d < 0 else "tăng"
            highlights.append(
                f"Chuyển ngữ cảnh (Context Switches): {out_right.solver_used} {verb} {abs(sw_d)} lần "
                f"({ins_left['context_switches']} → {ins_right['context_switches']})."
            )
        if round(out_right.summary.experience_rating, 2) != round(out_left.summary.experience_rating, 2):
            exp_d = out_right.summary.experience_rating - out_left.summary.experience_rating
            highlights.append(
                f"Chỉ số trải nghiệm / độ mỏi (1=Thoải mái): {out_left.summary.experience_rating:.2f} → {out_right.summary.experience_rating:.2f} "
                f"({'nhẹ nhàng hơn' if exp_d < 0 else 'căng hơn'})."
            )
        if not highlights:
            highlights.append(
                f"Hai thuật toán cho kết quả tương đồng về chỉ số chính ({diff_blocks}/{len(all_keys)} phiên khác vị trí)."
            )

        def _side_quality_score(out_obj: ScheduleOutput, ins_obj: Dict[str, Any]) -> float:
            return (
                out_obj.summary.deadline_satisfaction_rate * 10.0
                - out_obj.summary.hard_constraint_violations * 500.0
                + ins_obj["deep_peak_match_pct"] * 0.5
                - ins_obj["context_switches"] * 2.0
                - out_obj.summary.experience_rating * 10.0
            )

        left_q = _side_quality_score(out_left, ins_left)
        right_q = _side_quality_score(out_right, ins_right)
        if right_q - left_q >= 1.0:
            verdict_winner = "RIGHT"
        elif left_q - right_q >= 1.0:
            verdict_winner = "LEFT"
        else:
            verdict_winner = "TIE"

        return {
            "left": out_left,
            "right": out_right,
            "comparison": {
                "algo_left": out_left.solver_used,
                "algo_right": out_right.solver_used,
                "different_block_placements": diff_blocks,
                "total_chunks_compared": len(all_keys),
                "left_exec_ms": out_left.execution_time_ms,
                "right_exec_ms": out_right.execution_time_ms,
                "left_deadline_rate": out_left.summary.deadline_satisfaction_rate,
                "right_deadline_rate": out_right.summary.deadline_satisfaction_rate,
                "left_fragmentation": out_left.summary.fragmentation_index,
                "right_fragmentation": out_right.summary.fragmentation_index,
                "left_hard_violations": out_left.summary.hard_constraint_violations,
                "right_hard_violations": out_right.summary.hard_constraint_violations,
                "left_experience_rating": out_left.summary.experience_rating,
                "right_experience_rating": out_right.summary.experience_rating,
                "left_peak_match_pct": ins_left["peak_match_rate_pct"],
                "right_peak_match_pct": ins_right["peak_match_rate_pct"],
                "left_deep_peak_match_pct": ins_left["deep_peak_match_pct"],
                "right_deep_peak_match_pct": ins_right["deep_peak_match_pct"],
                "left_avg_energy": ins_left["avg_energy_level"],
                "right_avg_energy": ins_right["avg_energy_level"],
                "left_context_switches": ins_left["context_switches"],
                "right_context_switches": ins_right["context_switches"],
                "left_batched_pairs": ins_left["batched_pairs"],
                "right_batched_pairs": ins_right["batched_pairs"],
                "left_rest_slots": out_left.summary.rest_slots,
                "right_rest_slots": out_right.summary.rest_slots,
                "left_placed_tasks": out_left.summary.tasks_placed,
                "right_placed_tasks": out_right.summary.tasks_placed,
                "total_tasks": out_left.summary.total_tasks_requested,
                "verdict_winner": verdict_winner,
                "verdict_highlights": highlights,
                "block_diffs": block_diffs,
            },
        }

    @classmethod
    def compare_repair_modes(
        cls,
        profile: CommitmentsProfile,
        tasks: List[Task],
        current_schedule: ScheduleOutput,
        disruption: DisruptionEvent,
        algorithm: Optional[str] = None,
    ) -> Dict[str, Any]:
        tasks = cls.apply_estimate_buffer(profile, tasks)
        eff_algo = algorithm or getattr(current_schedule, "solver_used", None) or "EDF"
        local_res = LocalRepairEngine.repair_disruption(
            profile, tasks, current_schedule, disruption, mode="LOCAL_INSERTION", algorithm=eff_algo
        )
        rebuild_res = LocalRepairEngine.repair_disruption(
            profile, tasks, current_schedule, disruption, mode="FULL_REBUILD", algorithm=eff_algo
        )
        return {
            "local_repair": local_res,
            "full_rebuild": rebuild_res,
            "comparison": {
                "local_stability_pct": local_res.stability_score,
                "rebuild_stability_pct": rebuild_res.stability_score,
                "local_moved_blocks": local_res.moved_blocks_count,
                "rebuild_moved_blocks": rebuild_res.moved_blocks_count,
                "directly_hit_blocks": local_res.directly_hit_blocks,
                "total_unaffected_blocks": local_res.total_unaffected_blocks,
            },
        }

    @classmethod
    def validate_manual_move(
        cls,
        profile: CommitmentsProfile,
        tasks: List[Task],
        current_blocks: List[ScheduleBlock],
        block_id: str,
        new_start_slot: Optional[int] = None,
        new_start_iso: Optional[str] = None,
        new_day: Optional[str] = None,
        new_time: Optional[str] = None,
    ) -> Dict[str, Any]:
        week_start_iso = profile.planning_week_start
        if new_start_slot is None:
            if new_start_iso:
                new_start_slot = iso_to_slot(new_start_iso, week_start_iso=week_start_iso)
            elif new_day and new_time:
                new_start_slot = day_time_to_slot(new_day, new_time)
            else:
                return {"ok": False, "violations": [{"code": "MISSING_TARGET", "message": "Thiếu vị trí đích."}]}

        target_block: Optional[ScheduleBlock] = None
        other_blocks: List[ScheduleBlock] = []
        for b in current_blocks:
            if b.block_id == block_id or (b.task_id == block_id and b.total_chunks == 1):
                target_block = b
            else:
                other_blocks.append(b)

        if target_block is None:
            return {"ok": False, "violations": [{"code": "NOT_FOUND", "message": f"Không tìm thấy block {block_id}."}]}

        horizon = BaseScheduler.resolve_horizon_slots(
            tasks,
            week_start_iso=week_start_iso,
            horizon_days=getattr(profile, "horizon_days", 7),
        )
        grid = TimeGridManager(total_slots=horizon)
        grid.initialize_from_profile(profile)
        for ob in other_blocks:
            length = ob.end_slot - ob.start_slot
            if grid.is_range_free(ob.start_slot, length):
                grid.place_block(ob.start_slot, length, ob.task_id, ob.title)

        task_map = {t.task_id: t for t in tasks}
        t_obj = task_map.get(target_block.task_id)
        earliest_start = BaseScheduler.resolve_now_slot(profile)
        if t_obj and t_obj.depends_on:
            prereq_ends = [ob.end_slot for ob in other_blocks if ob.task_id in t_obj.depends_on]
            if prereq_ends:
                earliest_start = max(earliest_start, max(prereq_ends))

        length_slots = target_block.end_slot - target_block.start_slot
        violations = grid.explain_violation(
            start_slot=new_start_slot,
            length_slots=length_slots,
            deadline_slot=target_block.deadline_slot,
            earliest_start_slot=earliest_start,
        )
        new_end_slot = new_start_slot + length_slots
        proposed_block: Optional[Dict[str, Any]] = None
        if len(violations) == 0:
            p_day, p_start_str = slot_to_day_time(new_start_slot, is_end_time=False)
            _, p_end_str = slot_to_day_time(new_end_slot, is_end_time=True)
            moved_copy = target_block.model_copy(
                update={
                    "day": p_day,
                    "start_time": p_start_str,
                    "end_time": p_end_str,
                    "start_slot": new_start_slot,
                    "end_slot": new_end_slot,
                    "start_iso": slot_to_iso(new_start_slot, week_start_iso=week_start_iso),
                    "end_iso": slot_to_iso(new_end_slot, week_start_iso=week_start_iso),
                    "state": "PINNED",
                },
                deep=True,
            )
            proposed_block = moved_copy.model_dump(mode="json")

        return {
            "ok": len(violations) == 0,
            "new_start_slot": new_start_slot,
            "new_end_slot": new_end_slot,
            "violations": violations,
            "proposed_block": proposed_block,
        }

    @classmethod
    def suggest_block_moves(
        cls,
        profile: CommitmentsProfile,
        tasks: List[Task],
        current_blocks: List[ScheduleBlock],
        block_id: str,
        max_suggestions: int = 3,
        pinned_blocks: Optional[List[ScheduleBlock]] = None,
    ) -> Dict[str, Any]:
        """Suggest up to `max_suggestions` valid, future, conflict-free slots to move a block."""
        target_block: Optional[ScheduleBlock] = None
        other_blocks: List[ScheduleBlock] = []
        for b in current_blocks:
            if target_block is None and (b.block_id == block_id or (b.task_id == block_id and b.total_chunks == 1)):
                target_block = b
            else:
                other_blocks.append(b)

        if target_block is None:
            return {"ok": False, "suggestions": [], "error": f"Không tìm thấy block {block_id}."}

        known_tids = {t.task_id for t in cls.expand_personal_habits(profile, tasks)}
        pinned_ids: set[str] = {
            pb.block_id for pb in (pinned_blocks or []) if getattr(pb, "block_id", None)
        }
        for ob in other_blocks:
            if str(getattr(ob, "state", "") or "").upper() == "PINNED" or ob.task_id not in known_tids:
                pinned_ids.add(ob.block_id)
        pinned_other = [ob for ob in other_blocks if ob.block_id in pinned_ids]
        unpinned_other = [ob for ob in other_blocks if ob.block_id not in pinned_ids]

        length_slots = max(1, target_block.end_slot - target_block.start_slot)
        week_start_iso = profile.planning_week_start
        base_horizon = BaseScheduler.resolve_horizon_slots(
            tasks,
            week_start_iso=week_start_iso,
            horizon_days=getattr(profile, "horizon_days", 7),
        )
        search_horizon = max(base_horizon, 14 * 96)

        grid = TimeGridManager(total_slots=search_horizon)
        grid.initialize_from_profile(profile)
        for ob in other_blocks:
            ob_len = ob.end_slot - ob.start_slot
            if ob_len > 0 and grid.is_range_free(ob.start_slot, ob_len):
                grid.place_block(ob.start_slot, ob_len, ob.task_id, ob.title)

        task_map = {t.task_id: t for t in tasks}
        t_obj = task_map.get(target_block.task_id)
        earliest_start = BaseScheduler.resolve_now_slot(profile)
        if t_obj and t_obj.depends_on:
            prereq_ends = [ob.end_slot for ob in other_blocks if ob.task_id in t_obj.depends_on]
            if prereq_ends:
                earliest_start = max(earliest_start, max(prereq_ends))

        energy_prof = profile.get_energy_profile()
        load = int(target_block.cognitive_load or (t_obj.cognitive_load if t_obj and t_obj.cognitive_load else 2))

        def _time_bucket(slot_in_day: int) -> str:
            hour = (slot_in_day * 15) / 60.0
            if 6.0 <= hour < 12.0:
                return "MORNING"
            if 12.0 <= hour < 18.0:
                return "AFTERNOON"
            if 18.0 <= hour < 24.0:
                return "EVENING"
            return "NIGHT"

        candidates: List[Dict[str, Any]] = []
        last_start = search_horizon - length_slots
        for s in range(earliest_start, last_start + 1):
            if s == target_block.start_slot:
                continue
            if (s // 96) != ((s + length_slots - 1) // 96):
                continue
            if not grid.is_range_free(s, length_slots):
                continue
            avg_e = sum(energy_prof.level_for_slot(k) for k in range(s, s + length_slots)) / float(length_slots)
            within_dl = (target_block.deadline_slot is None) or (s + length_slots <= target_block.deadline_slot)
            candidates.append(
                {
                    "slot": s,
                    "day_idx": s // 96,
                    "slot_in_day": s % 96,
                    "bucket": _time_bucket(s % 96),
                    "avg_energy": round(avg_e, 2),
                    "within_deadline": within_dl,
                    "on_half_hour": (s % 2 == 0),
                }
            )

        in_dl = [c for c in candidates if c["within_deadline"]]
        after_dl = [c for c in candidates if not c["within_deadline"]]

        # Tier-2 unhighlighted-aware search: only triggered when completely free within-deadline slots
        # are exhausted (or no free slots exist at all) and there are unpinned blocks that can shift.
        tier2_in_dl: List[Dict[str, Any]] = []
        tier2_after_dl: List[Dict[str, Any]] = []
        if unpinned_other and (not in_dl or not candidates):
            pins_grid = TimeGridManager(total_slots=search_horizon)
            pins_grid.initialize_from_profile(profile)
            for pb in pinned_other:
                pb_len = pb.end_slot - pb.start_slot
                if pb_len > 0 and pins_grid.is_range_free(pb.start_slot, pb_len):
                    pins_grid.place_block(pb.start_slot, pb_len, pb.task_id, pb.title)

            tier1_slots = {c["slot"] for c in candidates}
            raw_t2: List[Dict[str, Any]] = []
            search_after_dl = not candidates
            for s in range(earliest_start, last_start + 1):
                if s == target_block.start_slot or s in tier1_slots:
                    continue
                if (s // 96) != ((s + length_slots - 1) // 96):
                    continue
                within_dl = (target_block.deadline_slot is None) or (s + length_slots <= target_block.deadline_slot)
                if not search_after_dl and not within_dl:
                    continue
                if not pins_grid.is_range_free(s, length_slots):
                    continue
                avg_e = sum(energy_prof.level_for_slot(k) for k in range(s, s + length_slots)) / float(length_slots)
                raw_t2.append(
                    {
                        "slot": s,
                        "day_idx": s // 96,
                        "slot_in_day": s % 96,
                        "bucket": _time_bucket(s % 96),
                        "avg_energy": round(avg_e, 2),
                        "within_deadline": within_dl,
                        "on_half_hour": (s % 2 == 0),
                        "displaces_unpinned": True,
                    }
                )

            # Pick a diverse, bounded set of Tier-2 candidates (<= 10) to verify via solve_adaptive
            probe_pool: List[Dict[str, Any]] = []
            seen_probe_slots: set[int] = set()

            def _add_probe(cand: Optional[Dict[str, Any]]) -> None:
                if cand is not None and cand["slot"] not in seen_probe_slots and len(probe_pool) < 10:
                    seen_probe_slots.add(cand["slot"])
                    probe_pool.append(cand)

            if raw_t2:
                half_hour_t2 = [c for c in raw_t2 if c["on_half_hour"]] or raw_t2
                _add_probe(half_hour_t2[0])
                _add_probe(
                    max(
                        half_hour_t2,
                        key=lambda c: (
                            c["avg_energy"] if load >= 2 else (2.5 if c["avg_energy"] >= 2.0 else c["avg_energy"]),
                            1 if c["on_half_hour"] else 0,
                            -c["slot"],
                        ),
                    )
                )
                seen_days_t2: set[int] = set()
                for c in half_hour_t2:
                    if c["day_idx"] not in seen_days_t2:
                        _add_probe(c)
                        seen_days_t2.add(c["day_idx"])
                step_t2 = max(1, len(half_hour_t2) // 6)
                for c in half_hour_t2[::step_t2]:
                    _add_probe(c)

            cur_placed_tids = {b.task_id for b in current_blocks}
            previously_unplaced = known_tids - cur_placed_tids
            cur_target_chunks = len([b for b in current_blocks if b.task_id == target_block.task_id])
            pinned_other_models = [pb.model_copy(update={"state": "PINNED"}, deep=True) for pb in pinned_other]

            for cand in probe_pool:
                s = cand["slot"]
                e = s + length_slots
                p_day, p_start_str = slot_to_day_time(s, is_end_time=False)
                _, p_end_str = slot_to_day_time(e, is_end_time=True)
                target_at_s = target_block.model_copy(
                    update={
                        "day": p_day,
                        "start_time": p_start_str,
                        "end_time": p_end_str,
                        "start_slot": s,
                        "end_slot": e,
                        "start_iso": slot_to_iso(s, week_start_iso=week_start_iso),
                        "end_iso": slot_to_iso(e, week_start_iso=week_start_iso),
                        "state": "PINNED",
                    },
                    deep=True,
                )
                try:
                    t2_out, _, _ = cls.solve_adaptive(
                        profile=profile,
                        tasks=tasks,
                        algorithm="SCORED_GREEDY",
                        pinned_blocks=pinned_other_models + [target_at_s],
                    )
                except Exception:
                    continue
                unplaced_tids = {
                    str(u.get("task_id") or "")
                    for u in (t2_out.unplaced_tasks or [])
                    if isinstance(u, dict) and u.get("task_id")
                }
                newly_unplaced = unplaced_tids - previously_unplaced
                new_target_chunks = len([b for b in t2_out.blocks if b.task_id == target_block.task_id])
                if not newly_unplaced and new_target_chunks >= cur_target_chunks:
                    if cand["within_deadline"]:
                        tier2_in_dl.append(cand)
                    else:
                        tier2_after_dl.append(cand)

        chosen: List[Tuple[Dict[str, Any], str, str]] = []
        chosen_slots: List[int] = []

        def _far_enough(slot_val: int) -> bool:
            return all(abs(slot_val - prev) >= 4 for prev in chosen_slots)

        def _pick_from_pools(selector) -> Optional[Dict[str, Any]]:
            for pool in (in_dl, tier2_in_dl, after_dl, tier2_after_dl):
                picked = selector([c for c in pool if _far_enough(c["slot"])])
                if picked is not None:
                    return picked
            return None

        # 1. Earliest valid slot (prefer crisp :00/:30 within 2 slots on same day)
        def _sel_earliest(pool: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
            if not pool:
                return None
            first = pool[0]
            aligned = [
                c
                for c in pool
                if c["on_half_hour"] and c["day_idx"] == first["day_idx"] and (c["slot"] - first["slot"]) <= 2
            ]
            return aligned[0] if aligned else first

        p1 = _pick_from_pools(_sel_earliest)
        if p1 is not None:
            chosen.append((p1, "⚡ Sớm nhất", "Khung giờ trống gần nhất phù hợp lịch hiện tại."))
            chosen_slots.append(p1["slot"])

        # 2. Best circadian energy slot
        def _sel_best_energy(pool: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
            if not pool:
                return None
            return max(
                pool,
                key=lambda c: (
                    c["avg_energy"] if load >= 2 else (2.5 if c["avg_energy"] >= 2.0 else c["avg_energy"]),
                    1 if c["on_half_hour"] else 0,
                    -c["slot"],
                ),
            )

        if len(chosen) < max_suggestions:
            p2 = _pick_from_pools(_sel_best_energy)
            if p2 is not None:
                e_desc = (
                    "Đúng khung giờ tỉnh táo nhất theo nhịp sinh học."
                    if p2["avg_energy"] >= 2.5
                    else "Khung giờ cân bằng tốt để tập trung."
                )
                chosen.append((p2, "🧠 Hợp năng lượng nhất", e_desc))
                chosen_slots.append(p2["slot"])

        # 3. Alternative day or alternative time-of-day bucket
        used_days = {c["day_idx"] for c, _, _ in chosen}
        used_buckets = {c["bucket"] for c, _, _ in chosen}

        def _sel_alt_window(pool: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
            if not pool:
                return None
            diff_day = [c for c in pool if c["day_idx"] not in used_days]
            target_pool = diff_day if diff_day else [c for c in pool if c["bucket"] not in used_buckets] or pool
            return max(
                target_pool,
                key=lambda c: (1 if c["on_half_hour"] else 0, c["avg_energy"], -c["slot"]),
            )

        while len(chosen) < max_suggestions:
            p3 = _pick_from_pools(_sel_alt_window)
            if p3 is None:
                break
            tag = "📅 Sang ngày khác" if p3["day_idx"] not in used_days else "🕒 Khung giờ khác"
            reason = (
                "Chuyển sang ngày mới thoáng hơn, tránh dồn lịch."
                if p3["day_idx"] not in used_days
                else "Buổi khác trong ngày để dễ sắp xếp thời gian."
            )
            chosen.append((p3, tag, reason))
            chosen_slots.append(p3["slot"])
            used_days.add(p3["day_idx"])
            used_buckets.add(p3["bucket"])

        formatted: List[Dict[str, Any]] = []
        for idx, (cand, tag_vi, reason_vi) in enumerate(chosen, start=1):
            s = cand["slot"]
            e = s + length_slots
            day_str, start_str = slot_to_day_time(s, is_end_time=False)
            _, end_str = slot_to_day_time(e, is_end_time=True)
            extends_dl = not cand["within_deadline"]
            displaces_unpinned = bool(cand.get("displaces_unpinned"))
            full_reason = reason_vi
            if displaces_unpinned:
                full_reason = f"{full_reason} (Tự dời khối chưa highlight sang giờ trống khác)"
            if extends_dl:
                full_reason = f"{full_reason} (Nới hạn chót sang {day_str} {end_str})"
            formatted.append(
                {
                    "id": f"M{idx}",
                    "tag_vi": tag_vi,
                    "reason_vi": full_reason,
                    "day": day_str,
                    "start_time": start_str,
                    "end_time": end_str,
                    "start_slot": s,
                    "end_slot": e,
                    "avg_energy": cand["avg_energy"],
                    "extends_deadline": extends_dl,
                    "displaces_unpinned": displaces_unpinned,
                    "needs_horizon_14": e > 672,
                }
            )

        return {
            "ok": True,
            "block_id": target_block.block_id,
            "now_slot": earliest_start,
            "suggestions": formatted,
        }

    @classmethod
    def handle_task_overrun(
        cls,
        profile: CommitmentsProfile,
        tasks: List[Task],
        task_id: str,
        extra_minutes: int = 0,
        overrun_pct: float = 0.0,
        algorithm: str = "EDF",
        target_duration_min: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Fix A9 (Scenario T05 / Use Case UC9):
        1. Re-compute buffered estimate after adding overrun (or setting target duration) to raw estimate (Feature 001 FR7).
        2. Repair the schedule locally using LocalRepairEngine.repair_overrun() instead of Full Rebuild
           so unaffected blocks keep high stability (>= 90% Pattern 8).
        """
        buffered_tasks = cls.apply_estimate_buffer(profile, tasks)
        before_out, _ = cls.solve_schedule(profile, buffered_tasks, algorithm=algorithm)

        updated_raw_tasks: List[Task] = []
        target_old_min = 0
        target_new_estimate = 0

        for t in buffered_tasks:
            t_copy = t.model_copy(deep=True)
            if t_copy.task_id == task_id:
                target_old_min = t_copy.get_planned_duration_min()
                if target_duration_min is not None and target_duration_min > 0:
                    raw_new = max(15, int(target_duration_min))
                elif extra_minutes > 0:
                    raw_new = t_copy.duration_min + extra_minutes
                elif overrun_pct > 0:
                    raw_new = int(round(t_copy.duration_min * (1.0 + overrun_pct / 100.0)))
                else:
                    raw_new = int(round(t_copy.duration_min * 1.30))
                t_copy.duration_min = round_up_to_15(raw_new)
                target_new_estimate = t_copy.duration_min
            updated_raw_tasks.append(t_copy)

        updated_buffered = cls.apply_estimate_buffer(profile, updated_raw_tasks)
        target_new_min = next(
            (t.get_planned_duration_min() for t in updated_buffered if t.task_id == task_id),
            target_new_estimate,
        )

        repair_res = LocalRepairEngine.repair_overrun(
            profile=profile,
            updated_tasks=updated_buffered,
            current_schedule=before_out,
            target_task_id=task_id,
        )
        after_out = repair_res.schedule
        cls.annotate_estimate_buffer(profile, updated_buffered, after_out)

        before_map = {(b.task_id, b.chunk_index): (b.start_slot, b.end_slot) for b in before_out.blocks}
        after_map = {(b.task_id, b.chunk_index): (b.start_slot, b.end_slot) for b in after_out.blocks}
        shifted_blocks = sum(1 for k, v in after_map.items() if k in before_map and before_map[k] != v)

        return {
            "task_id": task_id,
            "old_duration_min": target_old_min,
            "new_duration_min": target_new_min,
            "new_estimate_min": target_new_estimate,
            "shifted_blocks_count": shifted_blocks,
            "stability_score": repair_res.stability_score,
            "before_schedule": before_out,
            "after_schedule": after_out,
        }

    @classmethod
    def preview_overload_resolution(
        cls,
        profile: CommitmentsProfile,
        tasks: List[Task],
        option_id: Optional[str] = None,
        option_code: Optional[str] = None,
        target_task_id: Optional[str] = None,
        algorithm: str = "EDF",
        current_schedule: Optional[ScheduleOutput] = None,
        pinned_blocks: Optional[List[ScheduleBlock]] = None,
    ) -> Dict[str, Any]:
        """Feature 002 (F15): Simulate an overload resolution option in memory and return PROPOSED blocks."""
        expanded_tasks = cls.expand_personal_habits(profile, tasks)
        if current_schedule is not None:
            before_out = current_schedule.model_copy(deep=True)
            OverloadTriageEngine.enrich_schedule_overload(before_out, profile, expanded_tasks)
        else:
            before_out, _ = cls.solve_schedule(profile, expanded_tasks, algorithm=algorithm, pinned_blocks=pinned_blocks)

        shortage_min = 0
        available_options: List[Dict[str, Any]] = []
        if before_out.overload is not None:
            shortage_min = int(before_out.overload.shortage_minutes or 0)
            available_options = list(before_out.overload.options or [])

        resolved_tasks, applied_change = OverloadTriageEngine.apply_triage_option(
            profile=profile,
            tasks=expanded_tasks,
            option_id=option_id,
            option_code=option_code,
            target_task_id=target_task_id,
            shortage_min=shortage_min,
            available_options=available_options,
        )

        # Keep highlighted/pinned blocks locked unless their underlying task was removed by triage
        kept_tids = {t.task_id for t in resolved_tasks}
        active_pins = [pb for pb in (pinned_blocks or []) if pb.task_id in kept_tids] or None

        # Avoid duplicate habit expansion inside solve_schedule when habits were already expanded cleanly
        preview_profile = profile.model_copy(update={"personal_habits": []}, deep=True)
        after_out, _ = cls.solve_schedule(
            preview_profile,
            resolved_tasks,
            algorithm=algorithm,
            pinned_blocks=active_pins,
        )

        before_map = {
            (b.task_id, b.chunk_index): (b.start_slot, b.end_slot, b.duration_min)
            for b in before_out.blocks
        }
        changed_target_id = str(applied_change.get("task_id", ""))
        proposed_block_ids: List[str] = []

        for b in after_out.blocks:
            key = (b.task_id, b.chunk_index)
            val = (b.start_slot, b.end_slot, b.duration_min)
            if key not in before_map or before_map[key] != val or b.task_id == changed_target_id:
                b.state = "PROPOSED"
                proposed_block_ids.append(b.block_id)

        if not proposed_block_ids and after_out.blocks:
            for b in after_out.blocks:
                b.state = "PROPOSED"
                proposed_block_ids.append(b.block_id)

        return {
            "status": "OK",
            "preview_mode": True,
            "option_id": applied_change.get("option_id", option_id or "O1"),
            "option_code": applied_change.get("code", option_code or ""),
            "target_task_id": changed_target_id,
            "option_applied": applied_change,
            "resolved_tasks": [t.model_dump() for t in resolved_tasks],
            "before_summary": before_out.summary.model_dump(),
            "after_summary": after_out.summary.model_dump(),
            "blocks": [b.model_dump() for b in after_out.blocks],
            "proposed_block_ids": proposed_block_ids,
            "changes": [applied_change],
            "schedule": after_out,
        }
