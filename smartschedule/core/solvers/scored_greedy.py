"""
Algorithm 4 (V3 Upgraded Production Default): Circadian-Aware Ergonomic Portfolio Greedy + Polish.

Combines a fast deterministic 3-strategy constructive portfolio (`EFF_EDF_ERGONOMIC`,
`HEAVY_PEAK_FIRST`, `DAG_SLACK_URGENCY`) backed by:
  - Peak Energy reservation protecting energy==3 slots for cognitive_load==3 work
  - Daily heavy cap (<=2), daily total study+class cap (<=540m soft / <=600m hard)
  - Load >= 2 streak guard (<=120m soft / <=180m hard) & >=30m separation between L3 blocks
  - Post-class 15m recovery buffer, Meal-L2 sandwich guard, and mandatory Tier-0 rest breaks
  - Explicit +25% shock survival headroom, SJL phase alignment, and daily load TStd balancing
  - G1-legal adaptive splitting + Pass B Feasibility-First Rescue (Kempe ejection)
  - Overload Priority-Density Knapsack & 3-pass deterministic polish (`<= 250 ms` UI target)
"""

import math
import time
from typing import List, Optional, Tuple

from smartschedule.core.config import (
    GAMMA_URGENCY_HOURS,
    HABIT_BASE_URGENCY,
    OVERDUE_URGENCY_CAP,
)
from smartschedule.core.grid_manager import TimeGridManager
from smartschedule.core.models import CommitmentsProfile, ScheduleBlock, ScheduleOutput, Task, TaskChunk
from smartschedule.core.solvers.base_solver import BaseScheduler
from smartschedule.core.solvers.ergonomic_engine import (
    ScheduleState,
    build_constructive_solution,
    build_feasibility_first_fit_state,
    evaluate_state_lex_key,
    fill_unplaced_flexible_tasks,
    is_perfect_ergonomic_key,
    materialize_schedule_output,
    order_key_dag_slack_urgency,
    order_key_edf_ergonomic,
    order_key_heavy_peak_first,
    order_key_overload_knapsack,
    order_key_priority_first,
    order_key_wspt_value,
    polish_schedule_deterministic,
    prepare_solver_context,
    run_alns_deterministic,
)
from smartschedule.core.config import ALNS_MAX_ITERS
from smartschedule.core.utils import MINUTES_PER_SLOT


class ScoredGreedySolver(BaseScheduler):
    """Upgraded Circadian-Aware Ergonomic Portfolio Greedy Scheduler."""

    solver_name = "SCORED_GREEDY"
    # End-to-end wall budget (construct + polish + warm ALNS refinement); keeps the whole
    # production call comfortably under the 1000 ms checker SLA with headroom for triage/IO.
    total_budget_sec: float = 0.80
    # Warm ALNS stops after this many consecutive non-improving iterations (O8).
    refine_stall_limit: int = 20

    @staticmethod
    def _has_recoverable_leftovers(state: ScheduleState) -> bool:
        ctx = state.ctx
        for tid in ctx.tasks_by_id:
            if state.is_task_fully_placed(tid):
                continue
            if ctx.task_is_deadline[tid] or ctx.rho_total <= 1.0:
                return True
        return False

    @staticmethod
    def should_prefer_energy_placement(profile: CommitmentsProfile, chunk: TaskChunk) -> bool:
        """SCORED_GREEDY always applies Pattern 3 Circadian & Pattern 4 Category Batching."""
        return True

    @staticmethod
    def compute_task_score(
        task: Task,
        now_slot: int,
        week_start_iso: str = "2026-11-02T00:00:00+07:00",
    ) -> Tuple[float, Optional[int]]:
        """Compute Pattern 7 Exponential Urgency * Importance priority score."""
        d_slot = task.resolve_deadline_slot(week_start_iso=week_start_iso)
        importance = float(task.priority)
        if d_slot is None:
            return round(HABIT_BASE_URGENCY * importance, 6), None

        planned_min = task.get_planned_duration_min()
        slack_min = (d_slot - now_slot) * MINUTES_PER_SLOT - planned_min
        slack_hours = slack_min / 60.0

        if slack_hours <= 0.0:
            urgency = OVERDUE_URGENCY_CAP + min(0.50, abs(slack_hours) * 0.01)
        else:
            urgency = math.exp(-slack_hours / GAMMA_URGENCY_HOURS)

        return round(urgency * importance, 6), d_slot

    def solve(
        self,
        profile: CommitmentsProfile,
        tasks: List[Task],
        pinned_blocks: Optional[List[ScheduleBlock]] = None,
    ) -> Tuple[ScheduleOutput, TimeGridManager]:
        t0 = time.perf_counter()
        budget_sec = 0.42

        (
            ctx,
            locked_grid,
            pinned_units,
            accepted_pinned,
            blocked_map,
            capacity_reports,
            pin_warnings,
        ) = prepare_solver_context(
            solver=self,
            profile=profile,
            tasks=tasks,
            pinned_blocks=pinned_blocks,
            energy_aware=True,
        )

        # Deterministic constructive portfolio (prioritize overload knapsack immediately if rho_deadline > 1.0)
        candidates: List[ScheduleState] = []
        if ctx.rho_deadline > 1.0:
            strategies = [
                (order_key_overload_knapsack, "OVERLOAD_PACK", True),
                (order_key_priority_first, "OVERLOAD_PACK", True),
                (order_key_wspt_value, "OVERLOAD_PACK", True),
                (order_key_edf_ergonomic, "ERGONOMIC", False),
            ]
        else:
            strategies = [
                (order_key_edf_ergonomic, "ERGONOMIC", False),
                (order_key_heavy_peak_first, "ERGONOMIC", False),
                (order_key_dag_slack_urgency, "ANTI_CRAM", False),
            ]
        for key_fn, mode, ov_pack in strategies:
            if time.perf_counter() - t0 > budget_sec * 0.78 and candidates:
                break
            st = build_constructive_solution(
                ctx=ctx,
                pinned_units=pinned_units,
                order_key_fn=key_fn,
                strategy_mode=mode,
                enable_rescue=True,
                overload_pack=ov_pack,
                time_budget_sec=budget_sec * 0.78,
                start_ts=t0,
            )
            candidates.append(st)
            if is_perfect_ergonomic_key(evaluate_state_lex_key(st)):
                break

        best_state = min(candidates, key=evaluate_state_lex_key)
        best_key = evaluate_state_lex_key(best_state)

        # Extra overload / tie-break check if deadlines remain unplaced on borderline feasible (rho <= 1.0)
        if ctx.rho_deadline <= 1.0 and (best_key[0] > 0 or ctx.rho_deadline > 0.92):
            for key_fn, mode, ov_pack in (
                (order_key_wspt_value, "ANTI_CRAM", False),
                (order_key_overload_knapsack, "TIGHT_PACK", True),
            ):
                if time.perf_counter() - t0 > budget_sec * 0.85:
                    break
                cand = build_constructive_solution(
                    ctx=ctx,
                    pinned_units=pinned_units,
                    order_key_fn=key_fn,
                    strategy_mode=mode,
                    enable_rescue=True,
                    overload_pack=ov_pack,
                    time_budget_sec=budget_sec * 0.85,
                    start_ts=t0,
                )
                c_key = evaluate_state_lex_key(cand)
                if c_key < best_key:
                    best_state = cand
                    best_key = c_key
        elif ctx.rho_total > 0.85 or best_key[3] > 0 or best_key[5] > 0:
            if time.perf_counter() - t0 <= budget_sec * 0.78:
                st_wspt = build_constructive_solution(
                    ctx=ctx,
                    pinned_units=pinned_units,
                    order_key_fn=order_key_wspt_value,
                    strategy_mode="ANTI_CRAM",
                    enable_rescue=True,
                    overload_pack=False,
                    time_budget_sec=budget_sec * 0.78,
                    start_ts=t0,
                )
                if evaluate_state_lex_key(st_wspt) < best_key:
                    best_state = st_wspt
                    best_key = evaluate_state_lex_key(best_state)

        # Ultra-fast EDF Feasibility Floor whenever any deadline remains unplaced on feasible rho
        if best_key[0] > 0 and ctx.rho_deadline <= 1.05:
            ff_state = build_feasibility_first_fit_state(ctx, pinned_units)
            ff_key = evaluate_state_lex_key(ff_state)
            if ff_key < best_key:
                best_state = ff_state
                best_key = ff_key

        # O5: Overload dense-pack floor. Ergonomic construction leaves recovery gaps / sub-90m
        # crumbs; on a structurally overloaded week those crumbs can cost a whole deadline task.
        # Gap-free first-fit packs (value-density and EDF orders, ~10 ms each) compete on the same
        # lexicographic key, so they only win when they actually rescue missed priority.
        if best_key[0] > 0 and ctx.rho_deadline > 1.05:
            for ord_fn, keep_rest in (
                (order_key_overload_knapsack, True),
                (order_key_overload_knapsack, False),
                (None, True),
                (None, False),
            ):
                dense = build_feasibility_first_fit_state(
                    ctx, pinned_units, order_key_fn=ord_fn, prefer_recovery=keep_rest
                )
                d_key = evaluate_state_lex_key(dense)
                if d_key < best_key:
                    best_state = dense
                    best_key = d_key

        best_state = polish_schedule_deterministic(
            best_state,
            max_passes=3,
            time_budget_sec=budget_sec,
            start_ts=t0,
        )

        # O6: warm-started ALNS refinement. When work is still left on the table (a deadline task,
        # or a habit on a week that is not over capacity), spend what is left of the end-to-end
        # budget on ruin-and-recreate starting FROM the polished greedy plan. This replaces the old
        # cold escalation (a second, independent ~650 ms HYBRID_ALNS run that rebuilt the whole
        # portfolio from scratch and pushed overloaded weeks past the 1000 ms SLA).
        # O7: the same refinement also targets CRITICAL ergonomic breaches on weeks that fit
        # (rho_deadline <= 1): ALNS' worst-pillar / congested-day ruin operators are exactly the
        # moves greedy construction + local polish cannot make (multi-task day swaps).
        final_key = evaluate_state_lex_key(best_state)
        if self._has_recoverable_leftovers(best_state) or (ctx.rho_deadline <= 1.0 and final_key[3] > 0):
            remaining = self.total_budget_sec - (time.perf_counter() - t0)
            if remaining >= 0.12:
                refined = run_alns_deterministic(
                    initial_states=[best_state],
                    max_iters=ALNS_MAX_ITERS,
                    time_budget_sec=remaining,
                    stall_limit=self.refine_stall_limit,
                    polish_if_unchanged=False,
                )
                if evaluate_state_lex_key(refined) <= evaluate_state_lex_key(best_state):
                    best_state = refined

        # O9: never silently drop a habit that still fits without a new CRITICAL / WARNING.
        if any(
            not ctx.task_is_deadline[tid] and not best_state.has_task_placed(tid) for tid in ctx.tasks_by_id
        ):
            best_state = fill_unplaced_flexible_tasks(
                best_state, deadline_ts=t0 + self.total_budget_sec + 0.05
            )

        exec_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        return materialize_schedule_output(
            solver=self,
            ctx=ctx,
            state=best_state,
            locked_grid=locked_grid,
            profile=profile,
            tasks=tasks,
            accepted_pinned=accepted_pinned,
            blocked_map=blocked_map,
            capacity_reports=capacity_reports,
            pin_warnings=pin_warnings,
            exec_ms=exec_ms,
            algo_tag="SCORED_GREEDY",
        )
