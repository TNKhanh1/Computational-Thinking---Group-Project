"""
Production-Algorithm Benchmark (`improve-algorithm` branch).

Measures ONLY the single production pipeline the app actually ships:
    ScheduleController.solve_adaptive(algorithm="SCORED_GREEDY")
    (SCORED_GREEDY core -> automatic HYBRID_ALNS escalation when tasks remain unplaced)

Every case is graded by the unchanged Testing_System v2.1 ScheduleEvaluator, so numbers
before / after an algorithm change are directly comparable.

Corpus (deterministic):
  - 6 Regimes x REGIME_SEEDS            (InputGenerator)
  - Fuzz v2 LOOSE / TIGHT / OVERLOAD x FUZZ_SEEDS  (FuzzGenerator, Plant-a-Witness => LOOSE/TIGHT are provably feasible)

  - `--corpus holdout`: 100 fresh fuzz seeds (LOOSE/TIGHT 2001-2040, OVERLOAD 2001-2020) that were
    never looked at while tuning, to check the gains generalise.

Usage (from the `v1.0-alpha-plan/` folder, baseline venv):
  python -B -m Testing_System.production_bench --out Testing_System/reports/algo_opt/final.json
  python -B -m Testing_System.production_bench --corpus holdout --out Testing_System/reports/algo_opt/holdout_final.json
  python -B -m Testing_System.production_bench --compare BEFORE.json AFTER.json

Note: the warm ALNS refinement is wall-clock bounded, so run benchmarks on an idle machine
(two benchmarks in parallel starve each other and degrade TIGHT/OVERLOAD quality).
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

from Testing_System.evaluator.schedule_evaluator import ScheduleEvaluator
from Testing_System.generator.fuzz_generator import FuzzGenerator
from Testing_System.generator.input_generator import InputGenerator
from Testing_System.schemas import RegimeName, VerdictLabel
from Testing_System.sut_adapter import ScheduleController

REGIME_SEEDS: Tuple[int, ...] = (42, 101, 202, 303, 404)
FUZZ_TIERS: Tuple[str, ...] = ("LOOSE", "TIGHT", "OVERLOAD")
FUZZ_SEEDS: Tuple[int, ...] = tuple(range(1001, 1011))

VERDICT_RANK = {
    VerdictLabel.HIGH_PRODUCTIVITY.value: 0,
    VerdictLabel.OVERLOAD_TRIAGE.value: 1,
    VerdictLabel.FEASIBLE_BUT_LOW_PRODUCTIVITY.value: 2,
    VerdictLabel.SUBOPTIMAL_ALGORITHM_FAILURE.value: 3,
    VerdictLabel.INVALID.value: 4,
}


HOLDOUT_SPEC: Tuple[Tuple[str, int, int], ...] = (("LOOSE", 2001, 2041), ("TIGHT", 2001, 2041), ("OVERLOAD", 2001, 2021))


def iter_holdout_cases():
    """Fresh fuzz seeds never used while tuning the algorithm (guards against over-fitting the main corpus)."""
    for tier, a, b in HOLDOUT_SPEC:
        for s in range(a, b):
            yield f"FUZZ_{tier}#{s}", (lambda tier=tier, s=s: FuzzGenerator.generate(s, tier=tier))


def iter_cases(quick: bool = False):
    r_seeds = REGIME_SEEDS[:2] if quick else REGIME_SEEDS
    f_seeds = FUZZ_SEEDS[:3] if quick else FUZZ_SEEDS
    for reg in RegimeName:
        for s in r_seeds:
            yield f"{reg.value}#{s}", (lambda reg=reg, s=s: InputGenerator.generate(reg, seed=s))
    for tier in FUZZ_TIERS:
        for s in f_seeds:
            yield f"FUZZ_{tier}#{s}", (lambda tier=tier, s=s: FuzzGenerator.generate(s, tier=tier))


def run_production(bundle) -> Tuple[Any, bool, float]:
    prof = bundle.profile.model_copy(deep=True)
    tasks = [t.model_copy(deep=True) for t in bundle.tasks]
    pins = [b.model_copy(deep=True) for b in bundle.pinned_blocks] if bundle.pinned_blocks else None
    t0 = time.perf_counter()
    out, _grid, escalated = ScheduleController.solve_adaptive(prof, tasks, algorithm="SCORED_GREEDY", pinned_blocks=pins)
    wall_ms = (time.perf_counter() - t0) * 1000.0
    return out, escalated, wall_ms


def case_metrics(bundle, out, escalated: bool, wall_ms: float) -> Dict[str, Any]:
    rep = ScheduleEvaluator.evaluate(
        bundle.profile, bundle.tasks, out, input_pinned_blocks=bundle.pinned_blocks
    )
    p1, p2, p3, p4 = rep.p1_value_timeliness, rep.p2_cognitive_biology, rep.p3_sustainable_pacing, rep.p4_robustness_stability
    shock25 = next((s.survived_priority_pct for s in p4.shock_results if abs(s.shock_pct - 25.0) < 1e-6), None)
    shock50 = next((s.survived_priority_pct for s in p4.shock_results if abs(s.shock_pct - 50.0) < 1e-6), None)
    return {
        "verdict": rep.verdict.value,
        "rho_total": round(rep.gates.rho_total, 3),
        "overloaded": rep.gates.is_structurally_overloaded,
        "g1_violations": rep.gates.g1_total_violations,
        "tasks_unplaced": out.summary.tasks_unplaced,
        "deadline_value_pct": round(p1.deadline_value_rate_pct, 2),
        "missed_deadline_priority": p1.missed_deadline_priority,
        "habit_value_pct": p1.habit_value_rate_pct,
        "last10h_crowding_pct": round(p1.unjustified_last_10h_crowding_pct, 2),
        "heavy_onset_delay_pct": p1.heavy_onset_delay_pct,
        "heavy_peak_pct": p2.heavy_peak_match_pct,
        "achievable_peak_pct": p2.achievable_heavy_peak_match_pct,
        "off_peak_heavy": p2.off_peak_heavy_mismatch_count,
        "recovery_pct": p2.heavy_recovery_rate_pct,
        "forced_advance": p2.forced_phase_advance_count,
        "preferred_window_pct": p2.preferred_window_match_pct,
        "max_streak_l2_min": p2.max_multi_block_streak_l2_min,
        "post_class_viol": p2.post_class_buffer_violations,
        "sjl_min": p2.sjl_minutes,
        "corne": list(p3.corne_lexicographic_vector),
        "heavy_day_overload": p3.heavy_day_overload_days,
        "adjacent_heavy": p3.adjacent_heavy_pairs,
        "context_switches": p3.focus_context_switches,
        "max_daily_total_min": p3.max_daily_total_min,
        "daily_std_min": round(p3.total_daily_load_std_min, 1),
        "shock25_pct": shock25,
        "shock50_pct": shock50,
        "critical_breaches": len(rep.critical_breaches),
        "moderate_warnings": len(rep.moderate_warnings),
        "critical_list": list(rep.critical_breaches),
        "moderate_list": list(rep.moderate_warnings),
        "escalated_to_alns": escalated,
        "solver_used": out.solver_used,
        "wall_ms": round(wall_ms, 1),
    }


def _mean(vals: List[Optional[float]]) -> Optional[float]:
    v = [x for x in vals if x is not None]
    return round(statistics.fmean(v), 2) if v else None


def aggregate(cases: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    rows = list(cases.values())
    verdicts: Dict[str, int] = {}
    for r in rows:
        verdicts[r["verdict"]] = verdicts.get(r["verdict"], 0) + 1
    feasible = [r for r in rows if not r["overloaded"]]
    walls = sorted(r["wall_ms"] for r in rows)
    return {
        "cases": len(rows),
        "verdicts": verdicts,
        "high_productivity": verdicts.get("HIGH_PRODUCTIVITY", 0),
        "g1_violations_total": sum(r["g1_violations"] for r in rows),
        "unplaced_on_feasible": sum(r["tasks_unplaced"] for r in feasible),
        "mean_deadline_value_pct": _mean([r["deadline_value_pct"] for r in rows]),
        "mean_heavy_peak_pct": _mean([r["heavy_peak_pct"] for r in rows]),
        "off_peak_heavy_total": sum(r["off_peak_heavy"] for r in rows),
        "mean_recovery_pct": _mean([r["recovery_pct"] for r in rows]),
        "forced_advance_total": sum(r["forced_advance"] for r in rows),
        "mean_last10h_crowding_pct": _mean([r["last10h_crowding_pct"] for r in rows]),
        "mean_shock25_pct": _mean([r["shock25_pct"] for r in rows]),
        "mean_shock50_pct": _mean([r["shock50_pct"] for r in rows]),
        "context_switches_total": sum(r["context_switches"] for r in rows),
        "adjacent_heavy_total": sum(r["adjacent_heavy"] for r in rows),
        "post_class_viol_total": sum(r["post_class_viol"] for r in rows),
        "mean_daily_std_min": _mean([r["daily_std_min"] for r in rows]),
        "mean_preferred_window_pct": _mean([r["preferred_window_pct"] for r in rows]),
        "critical_breaches_total": sum(r["critical_breaches"] for r in rows),
        "moderate_warnings_total": sum(r["moderate_warnings"] for r in rows),
        "escalations": sum(1 for r in rows if r["escalated_to_alns"]),
        "wall_ms_mean": round(statistics.fmean(walls), 1) if walls else 0.0,
        "wall_ms_p95": walls[min(len(walls) - 1, int(0.95 * len(walls)))] if walls else 0.0,
        "wall_ms_max": walls[-1] if walls else 0.0,
    }


def run_bench(quick: bool = False, verbose: bool = True, corpus: str = "main") -> Dict[str, Any]:
    cases: Dict[str, Dict[str, Any]] = {}
    source = iter_holdout_cases() if corpus == "holdout" else iter_cases(quick=quick)
    for name, gen in source:
        bundle = gen()
        out, esc, wall = run_production(bundle)
        cases[name] = case_metrics(bundle, out, esc, wall)
        if verbose:
            m = cases[name]
            print(
                f"{name:<42} {m['verdict']:<30} unpl={m['tasks_unplaced']:<2} dl={m['deadline_value_pct']:>6} "
                f"peak={m['heavy_peak_pct']!s:>6} rec={m['recovery_pct']!s:>6} s25={m['shock25_pct']!s:>6} "
                f"crit={m['critical_breaches']} mod={m['moderate_warnings']} {m['wall_ms']:>7.1f}ms"
                f"{' ESC' if esc else ''}",
                flush=True,
            )
    return {"summary": aggregate(cases), "cases": cases}


def compare(a_path: str, b_path: str) -> None:
    with open(a_path, encoding="utf-8") as f:
        a = json.load(f)
    with open(b_path, encoding="utf-8") as f:
        b = json.load(f)
    sa, sb = a["summary"], b["summary"]
    print(f"{'metric':<30}{'before':>16}{'after':>16}")
    for k in sa:
        if k == "verdicts":
            continue
        print(f"{k:<30}{sa[k]!s:>16}{sb.get(k)!s:>16}")
    print("verdicts before:", sa["verdicts"])
    print("verdicts after: ", sb["verdicts"])
    print("\nPer-case verdict changes:")
    for name, ca in a["cases"].items():
        cb = b["cases"].get(name)
        if not cb:
            continue
        ra, rb = VERDICT_RANK[ca["verdict"]], VERDICT_RANK[cb["verdict"]]
        diff_crit = set(cb["critical_list"]) ^ set(ca["critical_list"])
        diff_mod = set(cb["moderate_list"]) ^ set(ca["moderate_list"])
        if ra != rb or diff_crit or diff_mod or ca["tasks_unplaced"] != cb["tasks_unplaced"]:
            tag = "BETTER" if rb < ra else ("WORSE" if rb > ra else "same-tier")
            print(f"  [{tag}] {name}: {ca['verdict']} -> {cb['verdict']} | unplaced {ca['tasks_unplaced']}->{cb['tasks_unplaced']}")
            for x in sorted(set(ca["critical_list"]) - set(cb["critical_list"])):
                print(f"      - fixed CRIT: {x[:110]}")
            for x in sorted(set(cb["critical_list"]) - set(ca["critical_list"])):
                print(f"      + new   CRIT: {x[:110]}")
            for x in sorted(set(ca["moderate_list"]) - set(cb["moderate_list"])):
                print(f"      - fixed MOD : {x[:110]}")
            for x in sorted(set(cb["moderate_list"]) - set(ca["moderate_list"])):
                print(f"      + new   MOD : {x[:110]}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Benchmark the single production scheduling algorithm")
    ap.add_argument("--out", default=None)
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--corpus", choices=["main", "holdout"], default="main")
    ap.add_argument("--compare", nargs=2, metavar=("BEFORE", "AFTER"))
    args = ap.parse_args()
    if args.compare:
        compare(*args.compare)
        return 0
    res = run_bench(quick=args.quick, corpus=args.corpus)
    print(json.dumps(res["summary"], indent=2, ensure_ascii=False))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(res, f, indent=2, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
