"""
Context-Aware Schedule Rearrangement & Difficulty Ordering (`rearrange_intents.py`).

Handles conversational follow-ups on existing or pending-proposal tasks:
  - Alternative slot proposals ("other arrangements", "cách sắp xếp khác")
  - Difficulty ordering ("sorted by difficulty", "easy to hard", "từ khó đến dễ")
  - Priority / duration ordering ("theo độ ưu tiên", "shortest first")

Crucially converts requested orderings into cycle-free topological `depends_on` chains
(Hard Constraint H5 + P10 Backward Tightening) so the deterministic solver guarantees
chronological ordering rather than merely reordering a Python list.
"""

from __future__ import annotations

import copy
import re
from typing import Any, Dict, List, Optional, Tuple

from smartschedule.api.chat.lifecycle_intents import find_dependency_cycle
from smartschedule.core.task_tracer import enrich_task_trace_metadata
from smartschedule.core.utils import round_up_to_15
from smartschedule.nlp.intent_classifier import fold

_DIFFICULTY_CUE_RE = re.compile(
    r"(?:"
    r"\b(?:sort(?:ed)?|arrange|rearrange|order(?:ed)?|schedule)\b[^.?!\n]{0,40}\bby\s+difficulty\b"
    r"|\bby\s+difficulty\b"
    r"|\bdifficulty\s+(?:order|ranking|sorting)\b"
    r"|\b(?:easiest\s+first|easy\s+to\s+hard|hardest\s+first|hard\s+to\s+easy|most\s+difficult\s+first|lightest\s+first)\b"
    r"|\btheo\s+(?:muc\s+)?do\s+kho\b"
    r"|\b(?:sap\s+xep|xep)\b[^.?!\n]{0,35}\bdo\s+kho\b"
    r"|\b(?:tu\s+de\s+(?:den|toi)\s+kho|de\s+truoc\s+kho\s+sau|de\s+lam\s+truoc|viec\s+(?:de|nhe)\s+truoc|tang\s+dan\s+do\s+kho)\b"
    r"|\b(?:tu\s+kho\s+(?:den|toi)\s+de|kho\s+truoc\s+de\s+sau|kho\s+lam\s+truoc|giam\s+dan\s+do\s+kho|uu\s+tien\s+(?:bai|viec|phan|mon)\s+kho)\b"
    r")",
    re.IGNORECASE,
)

_DIFFICULTY_ASC_RE = re.compile(
    r"\b(?:easiest\s+first|easy\s+to\s+hard|lightest\s+first|simple\s+to\s+hard|"
    r"tu\s+de\s+(?:den|toi)\s+kho|de\s+truoc\s+kho\s+sau|de\s+lam\s+truoc|viec\s+(?:de|nhe)\s+truoc|tang\s+dan\s+do\s+kho)\b",
    re.IGNORECASE,
)

_DIFFICULTY_DESC_RE = re.compile(
    r"\b(?:hardest\s+first|hard\s+to\s+easy|most\s+difficult\s+first|challenging\s+first|"
    r"tu\s+kho\s+(?:den|toi)\s+de|kho\s+truoc\s+de\s+sau|kho\s+lam\s+truoc|giam\s+dan\s+do\s+kho|uu\s+tien\s+(?:bai|viec|phan|mon)\s+kho)\b",
    re.IGNORECASE,
)

_PRIORITY_SORT_RE = re.compile(
    r"(?:\b(?:sort(?:ed)?|arrange|order)\b[^.?!\n]{0,35}\bby\s+priority\b|\bhighest\s+priority\s+first\b|\btheo\s+(?:do\s+|muc\s+)?uu\s+tien\b)",
    re.IGNORECASE,
)

_DURATION_ASC_RE = re.compile(
    r"\b(?:shortest\s+first|quickest\s+first|ngan\s+truoc\s+dai\s+sau|tu\s+ngan\s+(?:den|toi)\s+dai|nhanh\s+xong\s+truoc)\b",
    re.IGNORECASE,
)

_DURATION_DESC_RE = re.compile(
    r"\b(?:longest\s+first|dai\s+truoc\s+ngan\s+sau|tu\s+dai\s+(?:den|toi)\s+ngan|viec\s+dai\s+lam\s+truoc)\b",
    re.IGNORECASE,
)

_ALT_ARRANGEMENT_RE = re.compile(
    r"(?:"
    r"\b(?:other|another|more|different|alternative)\s+(?:schedule\s+)?(?:arrangements?|options?|suggestions?|schedules?|slots?|orders?)\b"
    r"|\b(?:show|give|suggest)\b[^.?!\n]{0,30}\b(?:other|different|more|alternative)\b[^.?!\n]{0,20}\b(?:arrangements?|options?|ways?|schedules?)\b"
    r"|\bcan\s+(?:you|we)\s+(?:rearrange|try\s+another|have\s+other)\b"
    r"|\b(?:cach|phuong\s+an|goi\s+y|lua\s+chon|lich)\s+(?:sap\s+xep\s+|xep\s+)?khac\b"
    r"|\b(?:xep\s+(?:lai|kieu\s+khac|cach\s+khac|cho\s+khac)|doi\s+(?:cach\s+(?:sap\s+)?xep|phuong\s+an|lich\s+khac))\b"
    r"|\bcon\s+(?:cach|phuong\s+an|lua\s+chon|kieu)\s+(?:sap\s+xep\s+|xep\s+)?nao\s+khac\b"
    r"|\bde\s+xuat\s+(?:phuong\s+an\s+|cach\s+xep\s+|them\s+)?khac\b"
    r")",
    re.IGNORECASE,
)


def detect_rearrange_request(
    prompt: str,
    *,
    has_tasks: bool,
    has_new_attachments: bool = False,
) -> Optional[Dict[str, Any]]:
    """
    Detect follow-up requests to re-arrange or sort existing/pending tasks
    so they are never misclassified as creating a new task (`ADD_TASK`).
    """
    if not has_tasks or has_new_attachments:
        return None
    norm = fold(prompt or "").strip()
    if not norm:
        return None

    if _DIFFICULTY_CUE_RE.search(norm):
        if _DIFFICULTY_DESC_RE.search(norm) and not _DIFFICULTY_ASC_RE.search(norm):
            mode = "DIFFICULTY_DESC"
        elif _DIFFICULTY_ASC_RE.search(norm) and not _DIFFICULTY_DESC_RE.search(norm):
            mode = "DIFFICULTY_ASC"
        else:
            mode = "DIFFICULTY_PARETO"
        return {"intent": "REARRANGE_TASKS", "mode": mode}

    if _PRIORITY_SORT_RE.search(norm):
        return {"intent": "REARRANGE_TASKS", "mode": "PRIORITY_DESC"}
    if _DURATION_ASC_RE.search(norm):
        return {"intent": "REARRANGE_TASKS", "mode": "DURATION_ASC"}
    if _DURATION_DESC_RE.search(norm):
        return {"intent": "REARRANGE_TASKS", "mode": "DURATION_DESC"}
    if _ALT_ARRANGEMENT_RE.search(norm):
        return {"intent": "REARRANGE_TASKS", "mode": "ALTERNATIVE_SLOTS"}

    return None


def _num_in_title(title: Any) -> Tuple[int, int]:
    m = re.search(r"(\d+)", str(title or ""))
    return (0, int(m.group(1))) if m else (1, 0)


def _split_single_task_for_difficulty(task: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Split 1 monolithic task into 2-3 difficulty-graded subtasks when sorting a single task by difficulty."""
    base_id = str(task.get("task_id") or "T_SPLIT")
    base_title = str(task.get("title") or "Công việc").strip()
    orig_atts = list(task.get("attachments") or [])
    total_dur = max(45, round_up_to_15(int(task.get("duration_min") or 90)))

    stages = [
        ("Phần 1: Ôn nền tảng (Dễ)", 1),
        ("Phần 2: Luyện bài tập (Vừa)", 2),
        ("Phần 3: Giải đề nâng cao (Khó)", 3),
    ]
    # Allocate 15-minute slots summing cleanly to total_dur
    total_slots = max(3, total_dur // 15)
    base_slots = total_slots // 3
    rem_slots = total_slots % 3
    allocs = [base_slots + (1 if i >= 3 - rem_slots else 0) for i in range(3)]
    out: List[Dict[str, Any]] = []
    for idx, ((stage_lbl, load), slots_cnt) in enumerate(zip(stages, allocs)):
        dur_m = max(15, slots_cnt * 15)
        t_copy = copy.deepcopy(task)
        t_copy["task_id"] = f"{base_id}_D{idx + 1}"
        t_copy["title"] = f"{base_title} · {stage_lbl}"[:110]
        t_copy["duration_min"] = dur_m
        t_copy["cognitive_load"] = load
        t_copy["is_splittable"] = False
        t_copy["min_chunk_min"] = dur_m
        t_copy["max_chunk_min"] = max(180, dur_m)
        t_copy["depends_on"] = []
        t_copy["attachments"] = copy.deepcopy(orig_atts)
        out.append(enrich_task_trace_metadata(t_copy))
    return out


def apply_task_ordering_transform(
    tasks_raw: List[Dict[str, Any]],
    *,
    mode: str,
    target_ids: Optional[List[str]] = None,
) -> Tuple[List[Dict[str, Any]], List[str], str]:
    """
    Reorder `tasks_raw` according to `mode` and chain acyclic `depends_on` edges (`H5 + P10`)
    so solvers enforce chronological execution order without inventing new tasks.
    Returns `(new_tasks_raw, ordered_target_ids, summary_vi)`.
    """
    work_tasks = [copy.deepcopy(t) for t in (tasks_raw or []) if isinstance(t, dict)]
    if not work_tasks:
        return work_tasks, [], "Hiện chưa có công việc nào để sắp xếp lại."

    hint_set = {str(tid) for tid in (target_ids or []) if tid}
    matched_indices = [
        i for i, t in enumerate(work_tasks) if str(t.get("task_id") or "") in hint_set
    ]
    if mode == "ALTERNATIVE_SLOTS":
        if not matched_indices:
            matched_indices = list(range(len(work_tasks)))
    elif len(matched_indices) < 2 and len(work_tasks) >= 2:
        matched_indices = list(range(len(work_tasks)))
    elif not matched_indices:
        matched_indices = list(range(len(work_tasks)))

    resolved_ids = [str(work_tasks[i].get("task_id") or "") for i in matched_indices]

    if mode == "ALTERNATIVE_SLOTS":
        return (
            work_tasks,
            resolved_ids,
            "Đã tạo các phương án sắp xếp khung giờ khác cho công việc hiện tại.",
        )

    # Single-task difficulty arrangement: split into 3 difficulty-graded sessions first
    if len(matched_indices) == 1 and mode.startswith("DIFFICULTY"):
        sole_idx = matched_indices[0]
        split_parts = _split_single_task_for_difficulty(work_tasks[sole_idx])
        work_tasks[sole_idx : sole_idx + 1] = split_parts
        matched_indices = list(range(sole_idx, sole_idx + len(split_parts)))
        resolved_ids = [str(work_tasks[i].get("task_id") or "") for i in matched_indices]

    target_id_set = set(resolved_ids)
    eff_mode = "DIFFICULTY_ASC" if mode == "DIFFICULTY_PARETO" else mode

    def _sort_key(pos_idx: int) -> Tuple[Any, ...]:
        t = work_tasks[pos_idx]
        load = int(t.get("cognitive_load") or 2)
        dur = int(t.get("duration_min") or 60)
        prio = int(t.get("priority") or 3)
        num_k = _num_in_title(t.get("title"))
        if eff_mode == "DIFFICULTY_DESC":
            return (-load, -prio, -dur, num_k, pos_idx)
        if eff_mode == "PRIORITY_DESC":
            return (-prio, -load, -dur, num_k, pos_idx)
        if eff_mode == "DURATION_ASC":
            return (dur, load, num_k, pos_idx)
        if eff_mode == "DURATION_DESC":
            return (-dur, -load, num_k, pos_idx)
        # DIFFICULTY_ASC default
        return (load, dur, -prio, num_k, pos_idx)

    ordered_indices = sorted(matched_indices, key=_sort_key)
    ordered_ids = [str(work_tasks[i].get("task_id") or "") for i in ordered_indices]

    # Strip old internal edges between target tasks (preserve external prerequisites intact),
    # then chain sequentially in the requested chronological order (H5 + P10 cycle-safe).
    for i in ordered_indices:
        ext_deps = [
            str(d)
            for d in (work_tasks[i].get("depends_on") or [])
            if str(d) not in target_id_set
        ]
        work_tasks[i]["depends_on"] = ext_deps

    for k in range(1, len(ordered_indices)):
        prev_id = str(work_tasks[ordered_indices[k - 1]].get("task_id") or "")
        cur_idx = ordered_indices[k]
        cur_id = str(work_tasks[cur_idx].get("task_id") or "")
        if prev_id and cur_id and prev_id != cur_id:
            if find_dependency_cycle(work_tasks, cur_id, prev_id) is None:
                work_tasks[cur_idx].setdefault("depends_on", []).append(prev_id)

    labels_vi = {
        "DIFFICULTY_PARETO": "Đã sắp xếp các phương án theo **độ khó** (Dễ → Khó, Khó → Dễ, và Đỉnh năng lượng).",
        "DIFFICULTY_ASC": "Đã sắp xếp thứ tự công việc **từ dễ đến khó**.",
        "DIFFICULTY_DESC": "Đã sắp xếp thứ tự công việc **từ khó đến dễ**.",
        "PRIORITY_DESC": "Đã sắp xếp thứ tự công việc **theo độ ưu tiên giảm dần**.",
        "DURATION_ASC": "Đã sắp xếp thứ tự công việc **từ ngắn đến dài**.",
        "DURATION_DESC": "Đã sắp xếp thứ tự công việc **từ dài đến ngắn**.",
    }
    return work_tasks, ordered_ids, labels_vi.get(mode, "Đã sắp xếp lại thứ tự các công việc.")
