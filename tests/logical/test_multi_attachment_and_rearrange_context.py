"""
Regression Suite for Multi-File Attachment Cards, Task Attachments, & Multi-Turn Context Window:
  1. Gemini/Antigravity-style attachment box helpers (`truncateMiddleFilename`, colored badges)
     and multi-file `<input multiple>` + `Promise.all` UI contracts.
  2. Task detail inspector (`#blockAttachmentsSection`) & calendar preservation (`.cal-ev-top`).
  3. 5-PDF Computer Systems Programming revision upload -> multi-option triage (`PROPOSED_OPTIONS`)
     + Task.attachments provenance persisted on every task.
  4. Multi-turn pending proposal context window -> "other arrangements" -> "arrange the task
     sorted by difficulty or not?" -> chronological difficulty ordering via H5/P10 DAGs.
"""

from __future__ import annotations

import base64
import json
import re
import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from smartschedule.api.app import app

ROOT = Path(__file__).resolve().parents[2]
UI_DIR = ROOT / "smartschedule" / "ui"
CSS_DIR = UI_DIR / "css"
JS_DIR = UI_DIR / "js"

client = TestClient(app)


def _make_digital_pdf_b64(lines: list[str]) -> str:
    ops = " ".join(f"({ln}) Tj 0 -18 Td" for ln in lines)
    stream = f"BT /F1 12 Tf 72 720 Td {ops} ET".encode("latin-1", errors="ignore")
    pdf = (
        b"%PDF-1.4\n"
        b"1 0 obj << /Type /Catalog >> endobj\n"
        + f"2 0 obj << /Length {len(stream)} >> stream\n".encode("ascii")
        + stream
        + b"\nendstream\nendobj\n%%EOF\n"
    )
    return "data:application/pdf;base64," + base64.b64encode(pdf).decode("ascii")


def _sample_profile() -> dict:
    return {
        "student_id": "CS_MULTI_ATT_TEST",
        "planning_week_start": "2026-11-02T00:00:00+07:00",
        "now": "2026-11-02T08:00:00+07:00",
        "sleep_schedule": {"daily_start_time": "23:30", "daily_end_time": "06:30", "is_hard_lock": True},
        "fixed_events": [
            {
                "event_id": "CLS_MON",
                "title": "Computer Systems Lecture",
                "day_of_week": "Monday",
                "start_time": "09:00",
                "end_time": "11:00",
                "category": "ACADEMIC_CLASS",
            },
            {
                "event_id": "DINNER",
                "title": "Dinner",
                "day_of_week": "ALL",
                "start_time": "19:00",
                "end_time": "20:00",
                "category": "MEAL",
            },
        ],
        "focus_preference": "BALANCED",
        "estimate_habit": "RARELY",
        "horizon_days": 14,
    }


def _pending_payload_from_bundle(bundle: dict) -> dict:
    return {
        "msg_id": bundle.get("bundle_id"),
        "baseline_commitments": bundle.get("baseline_commitments"),
        "baseline_tasks": bundle.get("baseline_tasks"),
        "baseline_pinned_blocks": bundle.get("baseline_pinned_blocks"),
        "baseline_blocks": bundle.get("baseline_blocks"),
        "candidate_commitments": bundle.get("candidate_commitments"),
        "candidate_tasks": bundle.get("candidate_tasks"),
        "candidate_pinned_blocks": bundle.get("candidate_pinned_blocks"),
        "target_task_ids": bundle.get("target_task_ids") or [],
        "shown_signatures": bundle.get("shown_signatures") or [],
    }


def _chronological_task_loads(option: dict) -> list[tuple[int, int, str]]:
    tasks_by_id = {str(t.get("task_id")): t for t in (option.get("tasks") or [])}
    earliest_by_tid: dict[str, int] = {}
    for b in option.get("schedule", {}).get("blocks") or []:
        tid = str(b.get("task_id") or "")
        st = int(b.get("start_slot") or 0)
        if tid in tasks_by_id and (tid not in earliest_by_tid or st < earliest_by_tid[tid]):
            earliest_by_tid[tid] = st
    rows = [
        (slot, int(tasks_by_id[tid].get("cognitive_load") or 2), tid)
        for tid, slot in earliest_by_tid.items()
    ]
    rows.sort(key=lambda r: r[0])
    return rows


def test_ui_attachment_boxes_multifile_and_inspector_contracts():
    utils_js = JS_DIR / "utils.js"
    chat_js = (JS_DIR / "chat-assistant.js").read_text(encoding="utf-8")
    quick_js = (JS_DIR / "quick-add-task.js").read_text(encoding="utf-8")
    modals_js = (JS_DIR / "modals.js").read_text(encoding="utf-8")
    app_js = (UI_DIR / "app.js").read_text(encoding="utf-8")
    shell_css = (CSS_DIR / "shell.css").read_text(encoding="utf-8")
    cal_js = (JS_DIR / "render-calendar.js").read_text(encoding="utf-8")

    # 1. Node ESM verification of attachment UI helpers
    node_script = f"""
import assert from 'node:assert/strict';
import {{
  truncateMiddleFilename,
  getAttachmentTypeMeta,
  renderAttachmentBoxHtml,
}} from {utils_js.as_uri()!r};

const trunc = truncateMiddleFilename('Computer_Systems_Programming_Revision_Test_05_Final.pdf', 24, 9, 9);
assert.ok(trunc.includes('…'));
assert.ok(trunc.startsWith('Computer_'));
assert.ok(trunc.endsWith('Final.pdf'));
assert.equal(truncateMiddleFilename('short.pdf'), 'short.pdf');

assert.equal(getAttachmentTypeMeta('Exam1.pdf').cls, 'att-type-pdf');
assert.equal(getAttachmentTypeMeta('Spec.md').cls, 'att-type-md');
assert.equal(getAttachmentTypeMeta('Notes.txt').cls, 'att-type-txt');
assert.equal(getAttachmentTypeMeta('Cal.ics').cls, 'att-type-ics');

const box = renderAttachmentBoxHtml({{ filename: 'Computer_Systems_Programming_Test5.pdf' }}, {{ removeAttr: 'data-remove-attachment', removeVal: 0 }});
assert.ok(box.includes('att-file-card'));
assert.ok(box.includes('att-type-pdf'));
assert.ok(box.includes('PDF'));
assert.ok(box.includes('…'));
assert.ok(box.includes('data-remove-attachment="0"'));
console.log(JSON.stringify({{ ok: true }}));
"""
    proc = subprocess.run(["node", "--input-type=module", "-e", node_script], capture_output=True, text=True, check=True)
    assert json.loads(proc.stdout.strip())["ok"] is True

    # 2. Multi-file inputs, no raw filename dump in userDisplay, task attachment modal & calendar integrity
    assert re.search(r'data-chat-file-input[^>]*multiple', chat_js)
    assert re.search(r'id="inpQuickDocFile"[^>]*multiple', quick_js)
    assert "Promise.all" in chat_js and "Promise.all" in quick_js
    assert "[📎" not in app_js
    assert "pending_proposal_bundle" in app_js
    assert "blockAttachmentsSection" in modals_js
    assert "att-type-pdf" in shell_css and "att-type-md" in shell_css and "att-type-txt" in shell_css
    assert '<div class="cal-ev-top">' in cal_js


def test_five_pdf_upload_context_window_and_difficulty_sorting():
    ws_id = "test_5pdf_context_rearrange"
    client.delete(f"/api/state?workspace_id={ws_id}")
    profile = _sample_profile()

    five_pdfs = [
        {
            "filename": "CSP_Test_01_Binary_And_Data_Representation_Intro.pdf",
            "content": _make_digital_pdf_b64([
                "Test 1: Binary Representation Basics (Intro)",
                "Part 1: Read basic two complement overview (30 min)",
            ]),
        },
        {
            "filename": "CSP_Test_02_Assembly_And_Pointers_Practice.pdf",
            "content": _make_digital_pdf_b64([
                "Test 2: x86-64 Registers and Stack Frame (45 min)",
                "Part 1: Trace basic pointer arithmetic exercise (45 min)",
            ]),
        },
        {
            "filename": "CSP_Test_03_Cache_And_Memory_Hierarchy_Analysis.pdf",
            "content": _make_digital_pdf_b64([
                "Test 3: Cache Locality & Replacement (60 min)",
                "Part 1: Analyze direct-mapped cache miss rate (60 min)",
            ]),
        },
        {
            "filename": "CSP_Test_04_Dynamic_Memory_Allocator_Malloc.pdf",
            "content": _make_digital_pdf_b64([
                "Test 4: Custom Malloc Allocator Implementation (75 min)",
                "Part 1: Implement explicit free list malloc and coalesce (75 min)",
            ]),
        },
        {
            "filename": "CSP_Test_05_Kernel_Shell_Concurrency_Hard.pdf",
            "content": _make_digital_pdf_b64([
                "Test 5: Concurrency, Signals & Unix Shell Kernel (90 min)",
                "Part 1: Implement multithreading deadlock-free concurrency shell (90 min)",
            ]),
        },
    ]

    # Turn 1: 5 PDFs for Computer Systems Programming revision under SMART triage
    r1 = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Computer Systems Programming revision before Sunday",
            "commitments": profile,
            "tasks": [],
            "pinned_blocks": [],
            "attachments": five_pdfs,
            "workspace_id": ws_id,
            "auto_save": True,
            "propose_options": "SMART",
        },
    )
    assert r1.status_code == 200
    b1 = r1.json()
    assert b1["status"] == "PROPOSED_OPTIONS"
    bundle1 = b1["proposal_bundle"]
    assert len(bundle1["options"]) >= 2
    cand_tasks1 = bundle1["candidate_tasks"]
    assert len(cand_tasks1) == 5
    for idx, t in enumerate(cand_tasks1):
        atts = t.get("attachments") or []
        assert len(atts) == 1
        assert atts[0]["filename"] == five_pdfs[idx]["filename"]
        assert atts[0]["file_type"] == "PDF"
        assert len(atts[0].get("subtasks_preview") or []) >= 1

    # Distinct difficulties should be inferred across basic vs implementation/concurrency tests
    loads1 = {t["cognitive_load"] for t in cand_tasks1}
    assert 1 in loads1 and 3 in loads1

    # Turn 2: User asks for other arrangements BEFORE accepting Turn 1
    r2 = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Can you show me other arrangements?",
            "commitments": profile,
            "tasks": [],
            "pinned_blocks": [],
            "pending_proposal_bundle": _pending_payload_from_bundle(bundle1),
            "workspace_id": ws_id,
            "auto_save": True,
            "propose_options": "SMART",
        },
    )
    assert r2.status_code == 200
    b2 = r2.json()
    assert b2["status"] == "PROPOSED_OPTIONS"
    assert b2["intent"] == "REARRANGE_TASKS"
    assert b2.get("supersedes_pending_proposal") is True
    bundle2 = b2["proposal_bundle"]
    assert len(bundle2["candidate_tasks"]) == 5
    assert len(bundle2["options"]) >= 1
    assert set(bundle2["shown_signatures"]) != set(bundle1["shown_signatures"])

    # Turn 3: User asks the exact phrase that previously triggered ADD_TASK bug!
    r3 = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Can you arrange the task sorted by difficulty or not?",
            "commitments": profile,
            "tasks": [],
            "pinned_blocks": [],
            "pending_proposal_bundle": _pending_payload_from_bundle(bundle2),
            "workspace_id": ws_id,
            "auto_save": True,
            "propose_options": "SMART",
        },
    )
    assert r3.status_code == 200
    b3 = r3.json()
    assert b3["status"] == "PROPOSED_OPTIONS"
    assert b3["intent"] == "REARRANGE_TASKS"
    assert b3.get("supersedes_pending_proposal") is True
    bundle3 = b3["proposal_bundle"]
    assert len(bundle3["candidate_tasks"]) == 5
    assert not any("arrange" in str(t.get("title", "")).lower() for t in bundle3["candidate_tasks"])
    assert len(bundle3["options"]) >= 2

    # Option 1 should place easiest -> hardest chronologically; Option 2 should place hardest -> easiest
    opt1_order = [ld for _, ld, _ in _chronological_task_loads(bundle3["options"][0])]
    opt2_order = [ld for _, ld, _ in _chronological_task_loads(bundle3["options"][1])]
    assert opt1_order == sorted(opt1_order), f"Expected Easy->Hard chronological order, got {opt1_order}"
    assert opt2_order == sorted(opt2_order, reverse=True), f"Expected Hard->Easy chronological order, got {opt2_order}"

    # Turn 4: Accept Option 1 tasks into live workspace, then sort descending in Vietnamese
    accepted_tasks = bundle3["options"][0]["tasks"]
    r4 = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Sắp xếp lại các bài từ khó đến dễ giúp mình",
            "commitments": profile,
            "tasks": accepted_tasks,
            "pinned_blocks": [],
            "workspace_id": ws_id,
            "auto_save": False,
            "propose_options": "SMART",
        },
    )
    assert r4.status_code == 200
    b4 = r4.json()
    assert b4["status"] == "PROPOSED_OPTIONS"
    assert b4["intent"] == "REARRANGE_TASKS"
    assert len(b4["proposal_bundle"]["candidate_tasks"]) == 5
    desc_order = [ld for _, ld, _ in _chronological_task_loads(b4["proposal_bundle"]["options"][0])]
    assert desc_order == sorted(desc_order, reverse=True), f"Expected descending difficulty order, got {desc_order}"


def test_five_practice_tests_per_item_exact_75m_vi_no_false_conflict():
    ws_id = "test_5_tests_per_item_vi"
    client.delete(f"/api/state?workspace_id={ws_id}")
    profile = _sample_profile()

    # Exact shape that previously exploded to "14 phần việc · 1185 phút" and triggered false conflict
    five_tests = [
        {
            "filename": "Test_1_Easy.pdf",
            "content": _make_digital_pdf_b64([
                "Question 1 (35 points): Basic pointer arithmetic",
                "Question 2 (35 points): Bitwise flags and masks",
                "Question 3 (30 points): Memory layout sections",
            ]),
        },
        {
            "filename": "Test_2_Easy_Medium.pdf",
            "content": _make_digital_pdf_b64([
                "Question 1 (30 points): Stack frame trace",
                "Question 2 (35 points): Struct alignment and padding",
                "Question 3 (35 points): Implement linked list helpers",
            ]),
        },
        {
            "filename": "Test_3_Medium.pdf",
            "content": _make_digital_pdf_b64([
                "Question 1 (40 points): Direct-mapped cache hit rate",
                "Question 2 (30 points): Fork and waitpid output",
                "Question 3 (30 points): Unix pipe redirection",
            ]),
        },
        {
            "filename": "Test_4_Medium_Hard.pdf",
            "content": _make_digital_pdf_b64([
                "Question 1 (50 points): Implement allocator coalescing",
                "Question 2 (50 points): Virtual memory page table walk",
            ]),
        },
        {
            "filename": "Test_5_Hard_Edge_Case.pdf",
            "content": _make_digital_pdf_b64([
                "Question 1 (35 points): Deadlock hazard in semaphore graph",
                "Question 2 (35 points): Signal handler race condition",
                "Question 3 (30 points): Kernel shell zombie reaping edge case",
            ]),
        },
    ]

    r = client.post(
        "/api/chat/turn",
        json={
            "prompt": (
                "Mình muốn dành thời gian luyện đề môn lập trình hệ thống từ 5 bài test này, "
                "mỗi đề kéo dài đúng 75 phút. Làm xong hết hạn là ngày mai."
            ),
            "commitments": profile,
            "tasks": [],
            "pinned_blocks": [],
            "attachments": five_tests,
            "workspace_id": ws_id,
            "auto_save": True,
            "propose_options": "SMART",
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body.get("conflict") is None, f"Unexpected conflict: {body.get('conflict')} -> {body.get('reply_vi')}"
    assert body["status"] == "PROPOSED_OPTIONS"
    assert body["intent"] in ("ADD_TASK", "ADD_TASKS", "PROPOSE_SCHEDULE")

    bundle = body["proposal_bundle"]
    cand_tasks = bundle["candidate_tasks"]
    assert len(cand_tasks) == 5
    for idx, t in enumerate(cand_tasks):
        title_lower = str(t.get("title") or "").lower()
        assert "mình muốn" not in title_lower
        assert "dành thời gian" not in title_lower
        assert "5 bài test này" not in title_lower
        assert t["duration_min"] == 75
        assert t["buffer_mode"] == "NONE"
        assert t["is_splittable"] is False
        assert t["deadline_day"] == "Tuesday"
        atts = t.get("attachments") or []
        assert len(atts) == 1
        assert atts[0]["filename"] == five_tests[idx]["filename"]
        assert atts[0]["estimated_min"] == 75

    loads = {t["cognitive_load"] for t in cand_tasks}
    assert loads == {1, 2, 3}, f"Expected graded loads {{1, 2, 3}} across Easy..Edge Case, got {loads}"

    opt0_blocks = bundle["options"][0]["schedule"]["blocks"]
    placed_slots_total = sum(int(b["end_slot"]) - int(b["start_slot"]) for b in opt0_blocks)
    assert placed_slots_total == 5 * 5, f"Expected exact 25 slots (375m, no buffer inflation), got {placed_slots_total}"


def test_english_per_test_prompt_with_and_without_attachments():
    profile = _sample_profile()

    # 1. Without attachments: "5 tests, each test needs 75 minutes before Friday" -> 5 tasks x 75m
    r_no_att = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Computer Systems Programming revision with 5 tests, each test needs 75 minutes before Friday",
            "commitments": profile,
            "tasks": [],
            "pinned_blocks": [],
            "auto_save": False,
        },
    )
    assert r_no_att.status_code == 200
    b_no = r_no_att.json()
    assert b_no["status"] == "APPLIED"
    assert len(b_no["updated_tasks"]) == 5
    for t in b_no["updated_tasks"]:
        assert t["duration_min"] == 75
        assert t["is_splittable"] is False
        assert t["deadline_day"] == "Friday"

    # 2. Genuine multi-file underestimate (tiny total duration on 2 large project specs without per-item cues)
    two_projects = [
        {
            "filename": "Project_Part_A.md",
            "content": "# Project Part A\n## Module 1: Build Parser (2 hours)\n## Module 2: Build Evaluator (2 hours)\n",
        },
        {
            "filename": "Project_Part_B.md",
            "content": "# Project Part B\n## Module 3: Build Benchmarks (2 hours)\n## Module 4: Write Report (1 hour)\n",
        },
    ]
    r_conf = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Làm xong toàn bộ đồ án lớn này trong 20 phút trước Thứ 6",
            "commitments": profile,
            "tasks": [],
            "pinned_blocks": [],
            "attachments": two_projects,
            "auto_save": False,
        },
    )
    assert r_conf.status_code == 200
    b_conf = r_conf.json()
    assert b_conf["status"] == "NEEDS_CLARIFICATION"
    assert b_conf.get("conflict") == "USER_VS_DOC_UNDERESTIMATE"
    assert "2 tệp đính kèm" in b_conf["reply_vi"]
    assert "Project_Part_A.md" not in b_conf["reply_vi"]
