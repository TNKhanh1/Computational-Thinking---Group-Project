"""
Regression & property tests for the `improve-algorithm` optimisations of the single production
scheduling algorithm (`ScheduleController.solve_adaptive` -> SCORED_GREEDY core).

Each block maps to one optimisation documented in
`v1.0-alpha-plan/Testing_Plan/Algorithm_Optimization_Notes.md`:

  O1  evaluator-exact +25% shock model (raw estimate, deadline-priority weighted, DAG/deadline aware)
  O2  evaluator-exact circadian model ("achievable peak" share + counterfactual off-peak window)
  O4  single DAILY-CAP warning for adjacent-heavy / meal-sandwich (checker `elif`)
  O5  overload dense-pack floor (value-density & EDF first-fit candidates)
  O6  warm-started ALNS refinement inside SCORED_GREEDY + SLA-bounded escalation
  O7  the same refinement aimed at CRITICAL breaches on feasible weeks
  O8  ALNS stagnation stop
  O9  last-chance habit fill that never adds a CRITICAL / WARNING

The checker (`Testing_System` ScheduleEvaluator v2.1) is the oracle: the solver's internal
objective must agree with it, otherwise the optimiser optimises the wrong thing.
"""

from functools import lru_cache
import time
from typing import Dict, List, Tuple

import pytest

import smartschedule.core.solvers.scored_greedy as sg
from smartschedule.core.controller import ScheduleController
from smartschedule.core.models import CommitmentsProfile, FixedEvent, PersonalHabit, ScheduleOutput, ScheduleSummary, SleepSchedule, Task
from smartschedule.core.solvers.ergonomic_engine import (
    ScheduleState,
    UnitPlacement,
    _simulate_shock25_rate,
    build_feasibility_first_fit_state,
    evaluate_state_lex_key,
    fill_unplaced_flexible_tasks,
    order_key_overload_knapsack,
    prepare_solver_context,
    run_alns_deterministic,
)
from smartschedule.core.solvers.hybrid_alns import HybridALNSSolver
from smartschedule.core.solvers.scored_greedy import ScoredGreedySolver
from smartschedule.core.utils import slot_to_day_time

from Testing_System.evaluator.schedule_evaluator import ScheduleEvaluator
from Testing_System.generator.fuzz_generator import FuzzGenerator
from Testing_System.generator.input_generator import InputGenerator
from Testing_System.schemas import RegimeName, VerdictLabel
from Testing_System.sut_adapter import preprocess_tasks

REGIMES = list(RegimeName)

# (label, generator) — a small, deterministic slice of the production benchmark corpus.
CORPUS: List[Tuple[str, object]] = [
    ("R1#42", lambda: InputGenerator.generate(REGIMES[0], seed=42)),
    ("R2#42", lambda: InputGenerator.generate(REGIMES[1], seed=42)),
    ("R2#303", lambda: InputGenerator.generate(REGIMES[1], seed=303)),
    ("R3#42", lambda: InputGenerator.generate(REGIMES[2], seed=42)),
    ("R4#42", lambda: InputGenerator.generate(REGIMES[3], seed=42)),
    ("R5#42", lambda: InputGenerator.generate(REGIMES[4], seed=42)),
    ("R6#42", lambda: InputGenerator.generate(REGIMES[5], seed=42)),
    ("LOOSE#1001", lambda: FuzzGenerator.generate(1001, tier="LOOSE")),
    ("TIGHT#1001", lambda: FuzzGenerator.generate(1001, tier="TIGHT")),
    ("TIGHT#1004", lambda: FuzzGenerator.generate(1004, tier="TIGHT")),
    ("OVERLOAD#1005", lambda: FuzzGenerator.generate(1005, tier="OVERLOAD")),
]
CORPUS_BY_LABEL = dict(CORPUS)


def _copies(bundle):
    return (
        bundle.profile.model_copy(deep=True),
        [t.model_copy(deep=True) for t in bundle.tasks],
        [b.model_copy(deep=True) for b in bundle.pinned_blocks] or None,
    )


def _adaptive(bundle):
    """The production entry point used by /api/plan & the chat router."""
    prof, tasks, pins = _copies(bundle)
    return ScheduleController.solve_adaptive(prof, tasks, algorithm="SCORED_GREEDY", pinned_blocks=pins)


@lru_cache(maxsize=None)
def _bundle(label: str):
    return CORPUS_BY_LABEL[label]()


_STATE_CACHE: Dict[str, Tuple[ScheduleOutput, ScheduleState]] = {}


def _solve_with_state(label: str) -> Tuple[ScheduleOutput, ScheduleState]:
    """Run the production pipeline once per label and capture the solver's final internal state."""
    if label in _STATE_CACHE:
        return _STATE_CACHE[label]
    captured = {}
    orig = sg.materialize_schedule_output

    def _spy(*args, **kwargs):
        captured["state"] = kwargs["state"]
        return orig(*args, **kwargs)

    sg.materialize_schedule_output = _spy
    try:
        prof, tasks, pins = _copies(_bundle(label))
        # Disable the cold HYBRID_ALNS second opinion so the captured state IS the returned plan.
        out, _ = ScheduleController.solve_schedule(prof, tasks, algorithm="SCORED_GREEDY", pinned_blocks=pins)
    finally:
        sg.materialize_schedule_output = orig
    _STATE_CACHE[label] = (out, captured["state"])
    return _STATE_CACHE[label]


@lru_cache(maxsize=None)
def _report(label: str):
    out, _ = _solve_with_state(label)
    b = _bundle(label)
    return ScheduleEvaluator.evaluate(b.profile, b.tasks, out, input_pinned_blocks=b.pinned_blocks)


# ---------------------------------------------------------------------------------------------
# O1 / O2 / O4 — the solver's objective must agree with the checker
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("label", [c[0] for c in CORPUS])
def test_o1_engine_shock25_equals_checker(label):
    """Internal +25% shock survival == checker P4.1 survived-priority % (was off by up to 30 pts)."""
    _out, state = _solve_with_state(label)
    rep = _report(label)
    checker = next(s.survived_priority_pct for s in rep.p4_robustness_stability.shock_results if s.shock_pct == 25.0)
    assert _simulate_shock25_rate(state) == pytest.approx(checker, abs=0.01)


@pytest.mark.parametrize("label", [c[0] for c in CORPUS])
def test_o1_o2_engine_critical_count_equals_checker(label):
    """Every CRITICAL breach the checker reports is one the optimiser could see (and vice versa)."""
    _out, state = _solve_with_state(label)
    rep = _report(label)
    checker_crit = [c for c in rep.critical_breaches if not c.startswith(("G1", "P1.1"))]
    assert evaluate_state_lex_key(state)[3] == len(checker_crit), rep.critical_breaches


def _owl_profile(**kw) -> CommitmentsProfile:
    return CommitmentsProfile(
        student_id="OPT_OWL",
        focus_preference="EVENING",  # 06-12 -> 1, 12-18 -> 2, 18-24 -> 3
        buffer_mode="COGNITIVE_LOAD",
        sleep_schedule=SleepSchedule(daily_start_time="23:30", daily_end_time="06:30", is_hard_lock=True),
        fixed_events=[FixedEvent(event_id="MEAL", title="Lunch", day_of_week="ALL", start_time="12:00", end_time="12:45", category="MEAL")],
        **kw,
    )


def _ctx_for(profile: CommitmentsProfile, tasks: List[Task]):
    prepared = preprocess_tasks(profile, tasks)
    ctx, *_rest = prepare_solver_context(
        solver=ScoredGreedySolver(), profile=profile, tasks=prepared, pinned_blocks=None, energy_aware=True
    )
    return ctx, prepared


def _unit(ctx, tid: str, start: int, dur: int) -> UnitPlacement:
    t = ctx.tasks_by_id[tid]
    return UnitPlacement(
        task_id=tid, chunk_index=1, total_chunks=1, start_slot=start, end_slot=start + dur, duration_slots=dur,
        cognitive_load=ctx.task_load[tid], priority=t.priority, category=t.category,
        preferred_window=t.preferred_window, deadline_slot=ctx.raw_deadline[tid],
    )


def _output_from_units(units: List[UnitPlacement], ctx, n_tasks: int) -> ScheduleOutput:
    from smartschedule.core.models import ScheduleBlock

    blocks = []
    for u in units:
        day, st = slot_to_day_time(u.start_slot, is_end_time=False)
        _, en = slot_to_day_time(u.end_slot, is_end_time=True)
        t = ctx.tasks_by_id[u.task_id]
        blocks.append(
            ScheduleBlock(
                block_id=f"{u.task_id}_P1", task_id=u.task_id, title=t.title, day=day, start_time=st, end_time=en,
                start_slot=u.start_slot, end_slot=u.end_slot, duration_min=u.duration_slots * 15, priority=t.priority,
                category=t.category, cognitive_load=t.cognitive_load, deadline_slot=u.deadline_slot,
                chunk_index=1, total_chunks=1, state="ACCEPTED",
            )
        )
    return ScheduleOutput(
        status="SUCCESS", solver_used="HAND", execution_time_ms=1.0, blocks=blocks,
        summary=ScheduleSummary(total_tasks_requested=n_tasks, tasks_placed=len(blocks), tasks_unplaced=0),
    )


def test_o2_energy_two_is_not_peak_contrast():
    """
    Contrast pair: a heavy task parked in the energy-2 afternoon while the energy-3 evening is free.
    Old engine: avg-energy normalisation scored this 50% (no breach). Checker: 0% achievable peak (CRITICAL).
    Moving it to the evening must clear the breach in BOTH models.
    """
    profile = _owl_profile()
    tasks = [Task(task_id="H", title="Proof", duration_min=60, deadline_day="Friday", priority=5, cognitive_load=3, category="EXAM")]
    ctx, _prep = _ctx_for(profile, tasks)
    dur = ctx.task_planned_slots["H"]  # 60m * 1.35 -> 90m = 6 slots

    for start, expect_crit in ((1 * 96 + 56, 1), (1 * 96 + 76, 0)):  # Tue 14:00 (energy 2) vs Tue 19:00 (energy 3)
        st = ScheduleState(ctx)
        u = _unit(ctx, "H", start, dur)
        st.add_unit(u)
        rep = ScheduleEvaluator.evaluate(profile, tasks, _output_from_units([u], ctx, 1))
        assert evaluate_state_lex_key(st)[3] == expect_crit
        assert len([c for c in rep.critical_breaches if c.startswith("BIO-SYNC")]) == expect_crit


def test_o2_off_peak_only_when_task_window_has_better_slot():
    """
    A heavy task due Monday 09:00 can only run in the energy-1 early morning. That is NOT an
    off-peak mistake (no better window exists before its deadline); the old global test flagged it.
    """
    profile = _owl_profile(planning_week_start="2026-11-02T00:00:00+07:00", now="2026-11-02T06:30:00+07:00")
    tasks = [Task(task_id="H", title="Quiz prep", duration_min=60, deadline_day="Monday", deadline_time="09:00", priority=5, cognitive_load=3, category="EXAM")]
    ctx, _prep = _ctx_for(profile, tasks)
    st = ScheduleState(ctx)
    u = _unit(ctx, "H", 0 * 96 + 27, ctx.task_planned_slots["H"])  # Mon 06:45 -> 08:15
    st.add_unit(u)
    rep = ScheduleEvaluator.evaluate(profile, tasks, _output_from_units([u], ctx, 1))
    assert rep.p2_cognitive_biology.off_peak_heavy_mismatch_count == 0
    assert evaluate_state_lex_key(st)[11] == 0  # engine off_peak_heavy_mismatch


def test_o1_buffer_absorbs_raw_shock_but_synthesized_habit_does_not():
    """+25% of the RAW 60m estimate (75m) fits inside the 1.35 buffer (90m); a profile habit has no raw estimate."""
    profile = _owl_profile(personal_habits=[PersonalHabit(habit_id="RUN", name="Run", duration_min=60, frequency_per_week=1)])
    tasks = [Task(task_id="H", title="Proof", duration_min=60, deadline_day="Friday", priority=5, cognitive_load=3)]
    expanded = ScheduleController.expand_personal_habits(profile, tasks)
    ctx, _prep = _ctx_for(profile, expanded)
    assert ctx.shock25_overflow_slots("H", ctx.task_planned_slots["H"]) == 0
    hab = next(tid for tid in ctx.tasks_by_id if tid.startswith("RUN"))
    assert ctx.shock25_overflow_slots(hab, ctx.task_planned_slots[hab]) >= 1


# ---------------------------------------------------------------------------------------------
# Production behaviour (solve_adaptive) — accuracy
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("tier,seed", [("TIGHT", 1020), ("LOOSE", 1001), ("LOOSE", 1003)])
def test_feasible_fuzz_places_every_task(tier, seed):
    """Witness-feasible weeks: the baseline dropped a habit on TIGHT#1020; now everything is placed."""
    b = FuzzGenerator.generate(seed, tier=tier)
    out, _, _ = _adaptive(b)
    rep = ScheduleEvaluator.evaluate(b.profile, b.tasks, out, input_pinned_blocks=b.pinned_blocks)
    assert rep.gates.g1_total_violations == 0
    assert out.summary.tasks_unplaced == 0, out.unplaced_tasks


def test_tight_1007_core_never_drops_a_deadline_task():
    """
    Known limitation (benchmark_algorithm.md §8.3): on TIGHT#1007 the warm ALNS stalls in a local
    optimum and the SCORED_GREEDY core drops one habit; only the cold HYBRID_ALNS escalation places
    it, and only when the clock leaves it enough budget. So the end-to-end result is NOT asserted;
    what must hold on every run is that no deadline task is ever the one dropped.
    """
    b = FuzzGenerator.generate(1007, tier="TIGHT")
    prof, tasks, pins = _copies(b)
    core, _ = ScheduleController.solve_schedule(prof, tasks, algorithm="SCORED_GREEDY", pinned_blocks=pins)
    ids = {u.get("task_id") for u in core.unplaced_tasks}
    deadline_ids = {t.task_id for t in b.tasks if t.deadline_day or t.due}
    assert len(ids) <= 1 and not (ids & deadline_ids), ids


@pytest.mark.parametrize("seed", [42, 101])
def test_o5_regime5_overload_keeps_more_deadline_value(seed):
    """Regime 5 (rho > 1): baseline kept 74.07% of deadline priority; dense-pack floor keeps >= 81%."""
    b = InputGenerator.generate(REGIMES[4], seed=seed)
    out, _, _ = _adaptive(b)
    rep = ScheduleEvaluator.evaluate(b.profile, b.tasks, out, input_pinned_blocks=b.pinned_blocks)
    assert rep.verdict == VerdictLabel.OVERLOAD_TRIAGE
    assert rep.gates.g1_total_violations == 0
    assert rep.p1_value_timeliness.deadline_value_rate_pct >= 81.0


def test_o5_overload_never_worse_than_dense_pack_floor():
    """Missed deadline priority of the production plan <= that of the plain value-density first-fit pack."""
    _out, state = _solve_with_state("OVERLOAD#1005")
    floor = build_feasibility_first_fit_state(state.ctx, [u for u in state.all_units() if u.is_pinned], order_key_fn=order_key_overload_knapsack)
    assert evaluate_state_lex_key(state)[2] <= evaluate_state_lex_key(floor)[2]


@pytest.mark.parametrize("seed", [1005, 1008])
def test_o6_overload_respects_sla(seed):
    """FUZZ_OVERLOAD#1005/#1008 took 1097/1117 ms end-to-end before (cold ALNS escalation)."""
    b = FuzzGenerator.generate(seed, tier="OVERLOAD")
    t0 = time.perf_counter()
    out, _, _ = _adaptive(b)
    wall_ms = (time.perf_counter() - t0) * 1000.0
    # Whole request (greedy + any escalation), not just the last solver's own exec_ms.
    assert wall_ms < 1000.0, f"solve_adaptive took {wall_ms:.0f} ms"
    assert out.execution_time_ms < 1000.0


# ---------------------------------------------------------------------------------------------
# Mechanism-level properties
# ---------------------------------------------------------------------------------------------


def test_o6_escalation_receives_remaining_budget(monkeypatch):
    seen = {}
    orig = HybridALNSSolver.solve

    def _spy(self, *a, **k):
        seen["budget"] = getattr(self, "time_budget_override", None)
        return orig(self, *a, **k)

    monkeypatch.setattr(HybridALNSSolver, "solve", _spy)
    prof, tasks, pins = _copies(_bundle("R1#42"))
    ScheduleController.solve_schedule(prof, tasks, algorithm="HYBRID_ALNS", pinned_blocks=pins, time_budget_sec=0.2)
    assert seen["budget"] == pytest.approx(0.2)


def test_o6_no_cold_escalation_when_budget_is_spent(monkeypatch):
    calls = []
    orig = HybridALNSSolver.solve

    def _spy(self, *a, **k):
        calls.append(1)
        return orig(self, *a, **k)

    monkeypatch.setattr(HybridALNSSolver, "solve", _spy)
    monkeypatch.setattr(ScheduleController, "ADAPTIVE_SLA_BUDGET_SEC", 0.0)
    out, _, escalated = _adaptive(_bundle("R5#42"))
    assert out.summary.tasks_unplaced > 0  # genuinely overloaded
    assert calls == [] and escalated is False


@pytest.mark.parametrize("label", ["TIGHT#1001", "R2#42"])
def test_o6_o8_warm_alns_never_returns_worse_than_start(label):
    _out, state = _solve_with_state(label)
    start_key = evaluate_state_lex_key(state)
    refined = run_alns_deterministic([state.clone()], time_budget_sec=0.25, stall_limit=5, polish_if_unchanged=False)
    assert evaluate_state_lex_key(refined) <= start_key


def test_o9_habit_fill_never_adds_breach():
    """Remove placed habits from a real plan, then refill: verdict-relevant key never gets worse."""
    _out, state = _solve_with_state("R1#42")
    ctx = state.ctx
    habits = [tid for tid in ctx.tasks_by_id if not ctx.task_is_deadline[tid] and state.has_task_placed(tid)]
    assert habits, "corpus case should contain placed habits"
    stripped = state.clone()
    for tid in habits:
        stripped.remove_task(tid)
    before = evaluate_state_lex_key(stripped)
    filled = fill_unplaced_flexible_tasks(stripped.clone())
    after = evaluate_state_lex_key(filled)
    assert after[:6] <= before[:6]
    assert sum(filled.has_task_placed(t) for t in habits) >= 1


def test_loose_week_is_deterministic():
    """No refinement runs on a clean LOOSE week, so the plan is bit-for-bit reproducible."""
    b = FuzzGenerator.generate(1001, tier="LOOSE")
    out1, _, _ = _adaptive(b)
    out2, _, _ = _adaptive(b)
    sig = lambda o: [(x.task_id, x.start_slot, x.end_slot) for x in o.blocks]  # noqa: E731
    assert sig(out1) == sig(out2)


# ---------------------------------------------------------------------------------------------
# Corpus-level quality guard (thresholds = measured improve-algorithm results, small margin)
# ---------------------------------------------------------------------------------------------


def test_corpus_quality_guard():
    labels = [c[0] for c in CORPUS]
    reps = {lb: _report(lb) for lb in labels}
    assert sum(r.gates.g1_total_violations for r in reps.values()) == 0
    feasible = [lb for lb in labels if not reps[lb].gates.is_structurally_overloaded]
    assert all(_solve_with_state(lb)[0].summary.tasks_unplaced == 0 for lb in feasible)
    assert all(reps[lb].verdict == VerdictLabel.HIGH_PRODUCTIVITY for lb in ("R1#42", "R3#42", "R4#42", "R6#42", "LOOSE#1001"))
    # Baseline on these two TIGHT weeks: 1 + 1 criticals (8/8 runs). The warm ALNS is clock-bounded:
    # measured 1 + 1 in 7/8 runs and 1 + 2 in 1/8, so the guard allows that one-step jitter.
    assert len(reps["TIGHT#1001"].critical_breaches) + len(reps["TIGHT#1004"].critical_breaches) <= 3
    # R2#42/#303: baseline 4 + 4, now 4 + 3 in 8/8 runs.
    assert len(reps["R2#42"].critical_breaches) + len(reps["R2#303"].critical_breaches) <= 7
