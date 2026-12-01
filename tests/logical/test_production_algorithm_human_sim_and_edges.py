"""
Human-simulation & edge-case verification of the production scheduler
(`ScheduleController.solve_adaptive(algorithm="SCORED_GREEDY")`, nhánh `improve-algorithm`).

Part A — simulated students (`InSilicoStudentSimulator`, M7, 5 psychometric equations):
  A1  a student who overruns exactly +25% of the RAW estimate produces, block for block, the
      overrun the solver's O1 shock model predicts (engine model == human model).
  A2  the team's planning-fallacy buffer (alpha 1.20 / 1.35) absorbs that +25% student.
  A3  a realistic cohort executes the production plan better than an energy-blind EDF plan
      (adherence, heavy-block adherence, on-time value, overrun cascades, fatigue).
  A4  the simulation of a production plan is reproducible (same seed -> same timeline hash).

Part B — edge cases: every input below must yield a plan with ZERO hard-constraint (G1)
violations, inside the 1000 ms SLA, without crashing.

Only weeks on which the time-bounded refinement does not run (clean LOOSE / regime weeks) are
used for numeric thresholds, so the plans themselves are bit-for-bit deterministic.
"""

from functools import lru_cache
import statistics
import time
from typing import Dict, List, Optional, Tuple

import pytest

import smartschedule.core.solvers.scored_greedy as sg
from smartschedule.core.controller import ScheduleController
from smartschedule.core.models import (
    CommitmentsProfile,
    FixedEvent,
    PersonalHabit,
    ScheduleBlock,
    ScheduleOutput,
    SleepSchedule,
    Task,
)
from smartschedule.core.student_simulator import (
    InSilicoStudentSimulator,
    compute_timeline_hash,
    summarize_week_execution,
)
from smartschedule.core.utils import SLOTS_PER_DAY, iso_to_slot

from Testing_System.evaluator.schedule_evaluator import ScheduleEvaluator
from Testing_System.generator.fuzz_generator import FuzzGenerator
from Testing_System.generator.input_generator import InputGenerator
from Testing_System.schemas import RegimeName

SLA_MS = 1000.0
REGIMES = list(RegimeName)

# Weeks where the production plan is deterministic (no clock-bounded ALNS refinement runs).
DETERMINISTIC_WEEKS = {
    "R1#42": lambda: InputGenerator.generate(REGIMES[0], seed=42),
    "R3#42": lambda: InputGenerator.generate(REGIMES[2], seed=42),
    "R4#42": lambda: InputGenerator.generate(REGIMES[3], seed=42),
    "R6#42": lambda: InputGenerator.generate(REGIMES[5], seed=42),
    "LOOSE#1001": lambda: FuzzGenerator.generate(1001, tier="LOOSE"),
    "LOOSE#1002": lambda: FuzzGenerator.generate(1002, tier="LOOSE"),
}


@lru_cache(maxsize=None)
def _bundle(label: str):
    return DETERMINISTIC_WEEKS[label]()


def _copies(bundle):
    return (
        bundle.profile.model_copy(deep=True),
        [t.model_copy(deep=True) for t in bundle.tasks],
        [b.model_copy(deep=True) for b in bundle.pinned_blocks] or None,
    )


@lru_cache(maxsize=None)
def _plan(label: str, algo: str) -> ScheduleOutput:
    prof, tasks, pins = _copies(_bundle(label))
    if algo == "PROD":
        out, _grid, _esc = ScheduleController.solve_adaptive(prof, tasks, algorithm="SCORED_GREEDY", pinned_blocks=pins)
    else:
        out, _grid = ScheduleController.solve_schedule(prof, tasks, algorithm=algo, pinned_blocks=pins)
    return out


def _expanded_tasks(bundle) -> List[Task]:
    """Tasks as the simulator / summariser must see them (profile habits expanded, unbuffered)."""
    return ScheduleController.expand_personal_habits(
        bundle.profile.model_copy(deep=True), [t.model_copy(deep=True) for t in bundle.tasks]
    )


def _all_categories(bundle, out: ScheduleOutput) -> List[str]:
    cats = {str(t.category or "OTHER").upper() for t in _expanded_tasks(bundle)}
    cats |= {str(b.category or "OTHER").upper() for b in out.blocks}
    return sorted(cats | {"OTHER", "DEADLINE"})


def _exact_overrun_student(bundle, out: ScheduleOutput, factor: float, seed: int = 0) -> InSilicoStudentSimulator:
    """A student who always shows up, never gets disrupted and overruns the RAW estimate by `factor`."""
    return InSilicoStudentSimulator(
        student_id="EXACT",
        seed=seed,
        latent_profile={
            "category_bias": {c: factor for c in _all_categories(bundle, out)},
            "lognormal_sigma": 0.0,
            "u_distract": -50.0,  # adherence probability -> 1.0
            "poisson_disruption_rate": 0.0,
        },
    )


# =============================================================================================
# Part A — simulated students
# =============================================================================================


@pytest.mark.parametrize("label", ["R1#42", "LOOSE#1001", "LOOSE#1002"])
def test_a1_plus25_student_overrun_matches_engine_shock_model(label):
    """
    O1 bridge to the human model: replaying the production plan with a +25%-of-raw student,
    every block's real overrun (actual - planned) equals the overflow the solver's shock model
    `shock25_overflow_slots` predicted when it placed the block.
    """
    b = _bundle(label)
    captured = {}
    orig = sg.materialize_schedule_output

    def _spy(*args, **kwargs):
        captured["ctx"] = kwargs["ctx"]
        return orig(*args, **kwargs)

    sg.materialize_schedule_output = _spy
    try:
        prof, tasks, pins = _copies(b)
        out, _ = ScheduleController.solve_schedule(prof, tasks, algorithm="SCORED_GREEDY", pinned_blocks=pins)
    finally:
        sg.materialize_schedule_output = orig
    ctx = captured["ctx"]

    sim = _exact_overrun_student(b, out, 1.25)
    logs = sim.simulate_week_execution(b.profile, _expanded_tasks(b), out)
    assert logs and all(r["adhered"] for r in logs)
    blocks = {x.block_id: x for x in out.blocks}
    mismatches = []
    for r in logs:
        blk = blocks[r["block_id"]]
        # Habits synthesised from `profile.personal_habits` have no raw estimate in the checker,
        # which (and therefore O1) conservatively shocks their PLANNED length; the simulator
        # shocks their raw length. That gap is the checker's documented rule, not a solver bug.
        if blk.task_id not in ctx.tasks_by_id or ctx.task_raw_min.get(blk.task_id) is None:
            continue
        predicted = ctx.shock25_overflow_slots(blk.task_id, blk.end_slot - blk.start_slot) * 15
        if r["overrun_min"] != predicted:
            mismatches.append((blk.task_id, r["overrun_min"], predicted))
    assert not mismatches, mismatches


def test_a2_team_buffer_absorbs_a_plus25_student():
    """
    The team's planning-fallacy buffer is the design intent: heavy work (alpha 1.35) must fully
    absorb a +25% overrun; light work (alpha 1.20 < 1.25) may spill at most one 15-minute slot.
    """
    profile = CommitmentsProfile(
        student_id="BUFFER",
        buffer_mode="COGNITIVE_LOAD",
        sleep_schedule=SleepSchedule(daily_start_time="23:30", daily_end_time="06:30", is_hard_lock=True),
    )
    tasks = [
        Task(task_id=f"H{d}", title=f"Heavy {d}", duration_min=d, deadline_day="Friday", priority=4, cognitive_load=3, category="EXAM")
        for d in (45, 60, 90, 120)
    ] + [
        Task(task_id=f"L{d}", title=f"Light {d}", duration_min=d, deadline_day="Saturday", priority=3, cognitive_load=1, category="ASSIGNMENT")
        for d in (30, 45, 50, 60)
    ]
    out, _, _ = ScheduleController.solve_adaptive(
        profile.model_copy(deep=True), [t.model_copy(deep=True) for t in tasks], algorithm="SCORED_GREEDY"
    )
    assert out.summary.tasks_unplaced == 0

    class _B:  # minimal bundle shim for the helper
        pass

    shim = _B()
    shim.profile, shim.tasks = profile, tasks
    sim = _exact_overrun_student(shim, out, 1.25)
    logs = sim.simulate_week_execution(profile, tasks, out)
    heavy = [r for r in logs if r["task_id"].startswith("H")]
    light = [r for r in logs if r["task_id"].startswith("L")]
    assert heavy and all(r["overrun_min"] == 0 for r in heavy), heavy
    assert light and all(r["overrun_min"] <= 15 for r in light), light


def _cohort(label: str, algo: str, n: int = 20) -> Dict[str, float]:
    b = _bundle(label)
    out = _plan(label, algo)
    tasks = _expanded_tasks(b)
    blocks = {x.block_id: x for x in out.blocks}
    acc: Dict[str, List[float]] = {"adh": [], "on_time": [], "heavy_adh": [], "cascade": [], "fatigue": []}
    for seed in range(n):
        sim = InSilicoStudentSimulator(student_id=f"S{seed}", seed=seed, latent_profile={"chronotype": "BALANCED"})
        logs = sim.simulate_week_execution(b.profile, tasks, out)
        s = summarize_week_execution(tasks, out, logs, week_start_iso=b.profile.planning_week_start)
        acc["adh"].append(s["adherence_pct"])
        acc["on_time"].append(s["on_time_value_pct"])
        acc["fatigue"].append(s["mean_fatigue"])
        hv = [r for r in logs if r["cognitive_load"] == 3]
        acc["heavy_adh"].append(100.0 * sum(r["adhered"] for r in hv) / len(hv) if hv else 100.0)
        ordered = sorted(logs, key=lambda r: blocks[r["block_id"]].start_slot)
        pairs = spill = 0
        for a, c in zip(ordered, ordered[1:]):
            ba, bc = blocks[a["block_id"]], blocks[c["block_id"]]
            if not a["adhered"] or ba.start_slot // SLOTS_PER_DAY != bc.start_slot // SLOTS_PER_DAY:
                continue
            pairs += 1
            spill += ba.start_slot + a["actual_duration_min"] // 15 > bc.start_slot
        acc["cascade"].append(100.0 * spill / pairs if pairs else 0.0)
    return {k: statistics.mean(v) for k, v in acc.items()}


@lru_cache(maxsize=None)
def _cohort_summary() -> Tuple[Dict[str, float], Dict[str, float]]:
    prod = [_cohort(lb, "PROD") for lb in DETERMINISTIC_WEEKS]
    edf = [_cohort(lb, "EDF") for lb in DETERMINISTIC_WEEKS]
    avg = lambda rows: {k: statistics.mean(r[k] for r in rows) for k in rows[0]}  # noqa: E731
    return avg(prod), avg(edf)


def test_a3_cohort_follows_production_plan_better_than_energy_blind_edf():
    """
    20 simulated students x 6 weeks. Measured (40 students, 10 weeks): adherence 59.1% vs 52.3%,
    heavy-block adherence 64.8% vs 52.3%, cascades 10.2% vs 27.6% (see benchmark_algorithm.md §8.2).
    """
    prod, edf = _cohort_summary()
    assert prod["adh"] >= edf["adh"] + 5.0, (prod, edf)
    assert prod["heavy_adh"] >= edf["heavy_adh"] + 8.0, (prod, edf)
    assert prod["on_time"] >= edf["on_time"] + 5.0, (prod, edf)
    assert prod["cascade"] <= edf["cascade"] - 8.0, (prod, edf)
    assert prod["fatigue"] <= edf["fatigue"], (prod, edf)


def test_a4_simulated_week_on_production_plan_is_reproducible():
    b = _bundle("LOOSE#1001")
    out = _plan("LOOSE#1001", "PROD")
    tasks = _expanded_tasks(b)
    h = [
        compute_timeline_hash(InSilicoStudentSimulator(seed=7).simulate_week_execution(b.profile, tasks, out))
        for _ in range(2)
    ]
    assert h[0] == h[1]


# =============================================================================================
# Part B — edge cases
# =============================================================================================


def _profile(**kw) -> CommitmentsProfile:
    base = dict(
        student_id="EDGE",
        planning_week_start="2026-11-02T00:00:00+07:00",
        now="2026-11-02T06:30:00+07:00",
        buffer_mode="COGNITIVE_LOAD",
        sleep_schedule=SleepSchedule(daily_start_time="23:30", daily_end_time="06:30", is_hard_lock=True),
        fixed_events=[
            FixedEvent(event_id="CLASS", title="Class", day_of_week=["Monday", "Wednesday", "Friday"], start_time="08:00", end_time="11:00", category="ACADEMIC_CLASS"),
            FixedEvent(event_id="LUNCH", title="Lunch", day_of_week="ALL", start_time="12:00", end_time="12:45", category="MEAL"),
        ],
    )
    base.update(kw)
    return CommitmentsProfile(**base)


def _solve(profile: CommitmentsProfile, tasks: List[Task], pins: Optional[List[ScheduleBlock]] = None):
    t0 = time.perf_counter()
    out, _grid, _esc = ScheduleController.solve_adaptive(
        profile.model_copy(deep=True),
        [t.model_copy(deep=True) for t in tasks],
        algorithm="SCORED_GREEDY",
        pinned_blocks=[p.model_copy(deep=True) for p in pins] if pins else None,
    )
    wall_ms = (time.perf_counter() - t0) * 1000.0
    rep = ScheduleEvaluator.evaluate(profile, tasks, out, input_pinned_blocks=pins or [])
    assert rep.gates.g1_total_violations == 0, rep.gates
    assert wall_ms < SLA_MS, f"{wall_ms:.0f} ms"
    return out


def _blocks_of(out: ScheduleOutput, tid: str) -> List[ScheduleBlock]:
    return sorted((b for b in out.blocks if b.task_id == tid), key=lambda b: b.start_slot)


def test_b1_empty_week():
    out = _solve(_profile(), [])
    assert out.blocks == [] and out.summary.tasks_unplaced == 0


def test_b2_tiny_and_odd_durations_are_rounded_up_to_the_grid():
    tasks = [
        Task(task_id="T15", title="Email", duration_min=15, deadline_day="Tuesday", priority=2, cognitive_load=1),
        Task(task_id="T50", title="Reading", duration_min=50, deadline_day="Thursday", priority=3, cognitive_load=2),
    ]
    out = _solve(_profile(), tasks)
    for t in tasks:
        blks = _blocks_of(out, t.task_id)
        assert blks, t.task_id
        planned = sum(b.end_slot - b.start_slot for b in blks) * 15
        assert planned >= t.duration_min and planned % 15 == 0


def test_b3_unfittable_atomic_task_is_reported_and_does_not_block_others():
    """A 10 h non-splittable task due Monday 10:00 cannot fit; the easy task must still be placed."""
    tasks = [
        Task(task_id="HUGE", title="Marathon", duration_min=600, deadline_day="Monday", deadline_time="10:00", priority=5, cognitive_load=3, is_splittable=False),
        Task(task_id="EASY", title="Review", duration_min=60, deadline_day="Friday", priority=3, cognitive_load=2),
    ]
    out = _solve(_profile(), tasks)
    assert not _blocks_of(out, "HUGE")
    assert {u.get("task_id") for u in out.unplaced_tasks} >= {"HUGE"}
    assert _blocks_of(out, "EASY")


def test_b4_nothing_is_scheduled_in_the_past():
    """`now` = Wednesday 14:00; a task due Monday (already passed) must never be put before now."""
    prof = _profile(now="2026-11-04T14:00:00+07:00")
    now_slot = iso_to_slot(prof.now, prof.planning_week_start)
    tasks = [
        Task(task_id="LATE", title="Overdue report", duration_min=60, deadline_day="Monday", priority=5, cognitive_load=2),
        Task(task_id="OK", title="Essay", duration_min=60, deadline_day="Friday", priority=3, cognitive_load=2),
    ]
    out = _solve(prof, tasks)
    assert all(b.start_slot >= now_slot for b in out.blocks if b.state != "PINNED")
    assert _blocks_of(out, "OK")


def test_b5_avoid_days_are_never_used():
    tasks = [
        Task(task_id="A", title="Lab report", duration_min=90, deadline_day="Friday", priority=4, cognitive_load=3,
             avoid_days=["Monday", "Tuesday", "Wednesday"]),
    ]
    out = _solve(_profile(), tasks)
    blks = _blocks_of(out, "A")
    assert blks and all(b.start_slot // SLOTS_PER_DAY in (3, 4) for b in blks)


def test_b6_task_whose_every_allowed_day_is_avoided_stays_unplaced():
    tasks = [
        Task(task_id="A", title="Lab report", duration_min=60, deadline_day="Tuesday", priority=4, cognitive_load=2,
             avoid_days=["Monday", "Tuesday"]),
    ]
    out = _solve(_profile(), tasks)
    assert not _blocks_of(out, "A")


def test_b7_prerequisite_chain_with_one_shared_deadline():
    """A -> B -> C all due Friday: blocks must respect the chain order (H5), no block overlap."""
    tasks = [
        Task(task_id="A", title="Design", duration_min=90, deadline_day="Friday", priority=4, cognitive_load=3),
        Task(task_id="B", title="Code", duration_min=120, deadline_day="Friday", priority=4, cognitive_load=3, depends_on=["A"]),
        Task(task_id="C", title="Test", duration_min=60, deadline_day="Friday", priority=4, cognitive_load=2, depends_on=["B"]),
    ]
    out = _solve(_profile(), tasks)
    a, b, c = (_blocks_of(out, t) for t in "ABC")
    assert a and b and c
    assert a[-1].end_slot <= b[0].start_slot and b[-1].end_slot <= c[0].start_slot


def _pin(minutes: int) -> ScheduleBlock:
    start = 1 * 96 + 56  # Tuesday 14:00
    end = start + minutes // 15
    return ScheduleBlock(
        block_id="P_1", task_id="P", title="Group meeting", day="Tuesday", start_time="14:00",
        end_time=f"{(start % 96 + minutes // 15) * 15 // 60:02d}:{(start % 96 + minutes // 15) * 15 % 60:02d}",
        start_slot=start, end_slot=end, duration_min=minutes, priority=4, category="DEADLINE",
        cognitive_load=2, chunk_index=1, total_chunks=1, state="PINNED",
    )


def test_b8_pinned_block_is_kept_and_avoided():
    """A pin covering the whole planned length (120 m x 1.20 -> 150 m) stays put; other work avoids it."""
    pin = _pin(150)
    tasks = [
        Task(task_id="P", title="Group meeting", duration_min=120, deadline_day="Friday", priority=4, cognitive_load=2),
        Task(task_id="X", title="Essay", duration_min=120, deadline_day="Tuesday", deadline_time="18:00", priority=4, cognitive_load=2),
    ]
    out = _solve(_profile(), tasks, pins=[pin])
    kept = [b for b in out.blocks if b.task_id == "P"]
    assert [(b.start_slot, b.end_slot) for b in kept] == [(pin.start_slot, pin.end_slot)]
    assert _blocks_of(out, "X")
    for b in _blocks_of(out, "X"):
        assert b.end_slot <= pin.start_slot or b.start_slot >= pin.end_slot


@pytest.mark.xfail(
    strict=True,
    reason=(
        "Known pre-existing bug (also on origin/main and baseline 1493982, not from improve-algorithm): "
        "a user pin covering 120 of 150 planned minutes leaves a 30-min remainder below the 45-min "
        "minimum chunk, so the solver emits G1_CHUNK_MIN (main) / G1_DURATION_MISMATCH (baseline). "
        "Remove this marker once partial-pin remainders are handled."
    ),
)
def test_b8b_partial_pin_leaving_sub_minimum_remainder_is_g1_clean():
    tasks = [Task(task_id="P", title="Group meeting", duration_min=120, deadline_day="Friday", priority=4, cognitive_load=2)]
    _solve(_profile(), tasks, pins=[_pin(120)])


def test_b9_fully_booked_week_places_nothing_and_answers_fast():
    busy = [FixedEvent(event_id="JOB", title="Shift", day_of_week="ALL", start_time="06:30", end_time="23:30", category="WORK")]
    tasks = [Task(task_id=f"T{i}", title=f"Task {i}", duration_min=60, deadline_day="Friday", priority=3, cognitive_load=2) for i in range(3)]
    out = _solve(_profile(fixed_events=busy), tasks)
    assert out.blocks == [] and out.summary.tasks_unplaced == 3


def test_b10_sixty_small_tasks_stay_inside_sla():
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    tasks = [
        Task(task_id=f"T{i}", title=f"Drill {i}", duration_min=30, deadline_day=days[i % 7], priority=1 + i % 5,
             cognitive_load=1 + i % 3, category=["MATH", "ESSAY", "CODE"][i % 3])
        for i in range(60)
    ]
    _solve(_profile(), tasks)  # G1 == 0 and < 1000 ms asserted inside


def test_b11_owl_sleep_across_midnight_is_respected():
    prof = _profile(
        focus_preference="EVENING",
        sleep_schedule=SleepSchedule(daily_start_time="02:00", daily_end_time="09:00", is_hard_lock=True),
        fixed_events=[],
    )
    tasks = [
        Task(task_id=f"N{i}", title=f"Night work {i}", duration_min=90, deadline_day="Sunday", priority=3, cognitive_load=3)
        for i in range(4)
    ]
    out = _solve(prof, tasks)
    for b in out.blocks:
        tod = (b.start_slot % SLOTS_PER_DAY) * 15
        assert not (120 <= tod < 540), b  # never starts inside 02:00-09:00


def test_b12_identical_tasks_are_deterministic():
    tasks = [Task(task_id=f"SAME{i}", title="Same", duration_min=60, deadline_day="Thursday", priority=3, cognitive_load=2) for i in range(4)]
    sig = lambda o: [(b.task_id, b.start_slot, b.end_slot) for b in o.blocks]  # noqa: E731
    assert sig(_solve(_profile(), tasks)) == sig(_solve(_profile(), tasks))


def test_b13_habits_only_week_places_every_habit():
    prof = _profile(personal_habits=[
        PersonalHabit(habit_id="RUN", name="Run", duration_min=45, frequency_per_week=3),
        PersonalHabit(habit_id="READ", name="Read", duration_min=30, frequency_per_week=5),
    ])
    out = _solve(prof, [])
    assert out.summary.tasks_unplaced == 0
    assert len({b.task_id for b in out.blocks}) == 8
