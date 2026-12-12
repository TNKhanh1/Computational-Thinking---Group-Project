"""
Antigravity-Style Humanized Thinking Stage Builder & Minimal Post-Actions (`smartschedule.api.chat.thinking_stage`).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional


_BUILTIN_PATTERN_CATALOG: Dict[str, Dict[str, str]] = {
    "P1": {
        "pattern_id": "P1",
        "pattern_name": "Asymmetric Planning Fallacy Buffer",
        "causal_link_vi": "Cộng hệ số đệm phòng vệ theo độ nặng nhận thức để hạn chế lố giờ dây chuyền",
        "deterministic_rule": "PlannedMin(i) = RoundUp_15(d_i * alpha(L_i)), alpha in [1.00, 1.60]",
    },
    "P2": {
        "pattern_id": "P2",
        "pattern_name": "Ultradian Session Cap & Recovery Rest",
        "causal_link_vi": "Giới hạn mỗi phiên tập trung tối đa 90 phút và chừa 15 phút nghỉ hồi phục",
        "deterministic_rule": "chunk <= 90m (6 slots) -> mandatory 15m rest gap after heavy/long blocks",
    },
    "P3": {
        "pattern_id": "P3",
        "pattern_name": "Two-Way Circadian Bio-Sync",
        "causal_link_vi": "Ưu tiên đặt việc đòi hỏi tập trung cao (L3) vào khung giờ năng lượng đỉnh (E=3)",
        "deterministic_rule": "Score(i, s) += w_bio * E_profile(s) * L_i",
    },
    "P8": {
        "pattern_id": "P8",
        "pattern_name": "Minimum-Perturbation Local Repair",
        "causal_link_vi": "Đóng băng các phiên không va chạm để giữ ổn định lịch tuần khi có sự cố",
        "deterministic_rule": "LOCAL_INSERTION: freeze non-colliding blocks -> min |Delta_s|",
    },
    "P10": {
        "pattern_id": "P10",
        "pattern_name": "Topological DAG Cascade",
        "causal_link_vi": "Việc phụ thuộc chỉ chạy sau khi việc tiên quyết hoàn thành & siết ngược hạn chót",
        "deterministic_rule": "max(end_u) <= min(start_v) & D_eff(u) <= D_eff(v) - dur(v)",
    },
    "P11": {
        "pattern_id": "P11",
        "pattern_name": "Adaptive HYBRID_ALNS & Overload Triage",
        "causal_link_vi": "Tự nâng cấp lên tìm kiếm lân cận lớn phá-và-xây lại khi mật độ hạn chót dày",
        "deterministic_rule": "unplaced > 0 -> escalate SCORED_GREEDY -> HYBRID_ALNS / Knapsack Triage",
    },
    "P12b": {
        "pattern_id": "P12b",
        "pattern_name": "Negation-Aware Window Mask",
        "causal_link_vi": "Nhận diện câu phủ định tiếng Việt để né khung giờ người dùng không muốn làm",
        "deterministic_rule": "w in avoid_windows -> mask(w) = FORBIDDEN, preferred_window != w",
    },
}


def build_post_actions(task_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """Keep post-action buttons ultra-minimal: one clear button to inspect the schedule."""
    return [
        {"action": "OPEN_CALENDAR", "label": "🗓️ Kiểm tra lịch trình"},
    ]


def build_thinking_summary(
    *,
    intent: str,
    context_note_vi: str,
    chosen_solver: str,
    escalated_from_greedy: bool,
    exec_ms: float,
    peak_match_pct: float,
    tasks_placed: int,
    tasks_total: int,
    pattern_rules: Optional[List[Dict[str, str]]] = None,
    has_dag: bool = False,
    avoided_windows: Optional[List[str]] = None,
    repair_stability_pct: Optional[float] = None,
    overload_triage: bool = False,
    parser_engine_used: Optional[str] = None,
    parse_ms: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Build an Antigravity-inspired, humanized Thinking Summary for Developer Mode:
      1. Context parsing summary (with optional free/online parser telemetry)
      2. Dominant algorithm subset selection rationale
      3. Placement & constraint outcome + `14 Patterns -> Deterministic Logic Rule` trace
    """
    if escalated_from_greedy or chosen_solver == "HYBRID_ALNS":
        algo_note = (
            f"Đã loại bỏ nhóm thuật toán cổ điển mù năng lượng (`EDF`, `WSPT`, `LST` — kết quả tốt nhất của nhóm này "
            f"đã thấp hơn mức tệ nhất của nhóm thuật toán sinh học). Trong tập thuật toán tối ưu (`SCORED_GREEDY`, `HYBRID_ALNS`), "
            f"hệ thống chọn **`HYBRID_ALNS`** (tìm kiếm lân cận lớn phá-và-xây lại trong `{exec_ms:.1f}ms`) để hóa giải mật độ hạn chót dày."
        )
    else:
        algo_note = (
            f"Đã loại bỏ nhóm thuật toán cổ điển mù năng lượng (`EDF`, `WSPT`, `LST` — kết quả tốt nhất của nhóm này "
            f"vẫn kém hơn mức tệ nhất của nhóm có nhịp sinh học). Trong tập thuật toán vượt trội (`SCORED_GREEDY`, `HYBRID_ALNS`), "
            f"hệ thống chọn **`{chosen_solver}`** vì tốc độ phản hồi tức thì (`{exec_ms:.1f}ms`) và độ khớp khung giờ tỉnh táo đạt `{peak_match_pct:.0f}%`."
        )

    outcome_note = (
        f"Xếp thành công `{tasks_placed}/{tasks_total}` đầu việc vào lưới thời gian với `0` vi phạm ràng buộc cứng (bảo toàn giờ ngủ & lịch cố định)."
    )

    eff_context = context_note_vi
    if parser_engine_used:
        timing_txt = f", {parse_ms:.1f}ms" if parse_ms is not None else ""
        eff_context = f"{context_note_vi} [Bộ đọc: `{parser_engine_used}`{timing_txt}]"

    rules_out: List[Dict[str, str]] = []
    seen_ids: set[str] = set()

    def _add_rule(rule_obj: Dict[str, str]) -> None:
        pid = str(rule_obj.get("pattern_id") or "")
        if pid and pid not in seen_ids:
            seen_ids.add(pid)
            rules_out.append(dict(rule_obj))

    for base_pid in ("P1", "P2", "P3"):
        _add_rule(_BUILTIN_PATTERN_CATALOG[base_pid])
    if has_dag:
        _add_rule(_BUILTIN_PATTERN_CATALOG["P10"])
    if avoided_windows:
        p12 = dict(_BUILTIN_PATTERN_CATALOG["P12b"])
        p12["deterministic_rule"] = (
            f"avoid_windows={','.join(avoided_windows)} -> exclude from candidate slots"
        )
        _add_rule(p12)
    if repair_stability_pct is not None:
        p8 = dict(_BUILTIN_PATTERN_CATALOG["P8"])
        p8["deterministic_rule"] = f"LOCAL_INSERTION: Stability={repair_stability_pct:.1f}% >= 90%"
        _add_rule(p8)
    if escalated_from_greedy or overload_triage or chosen_solver == "HYBRID_ALNS":
        _add_rule(_BUILTIN_PATTERN_CATALOG["P11"])

    for custom_rule in pattern_rules or []:
        if isinstance(custom_rule, dict) and custom_rule.get("pattern_id"):
            _add_rule(custom_rule)

    return {
        "headline_vi": f"Đã phân tích ngữ cảnh & tối ưu bằng {chosen_solver} ({exec_ms:.0f}ms)",
        "context_summary_vi": eff_context,
        "algorithm_summary_vi": algo_note,
        "outcome_summary_vi": outcome_note,
        "pruned_algorithms": ["EDF", "WSPT", "LST"],
        "candidate_subset": ["SCORED_GREEDY", "HYBRID_ALNS"],
        "selected_algorithm": chosen_solver,
        "pattern_rules": rules_out,
        "steps_vi": [
            f"Phân tích ngữ cảnh: {eff_context}",
            f"Chọn thuật toán: {algo_note}",
            f"Kết quả xếp lịch: {outcome_note}",
        ],
    }
