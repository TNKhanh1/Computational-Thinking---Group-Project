import base64
import io
import time

from fastapi.testclient import TestClient

from smartschedule.api.app import app
from smartschedule.nlp.doc_attachment_parser import (
    compress_document_for_decomposition,
    decompose_attachment_to_tasks,
    extract_document_deadline_hint,
    parse_document_constraint_digest,
)

client = TestClient(app)


def _sample_commitments() -> dict:
    return {
        "student_id": "DOC_DECOMP_TEST",
        "planning_week_start": "2026-11-02T00:00:00+07:00",
        "now": "2026-11-02T08:00:00+07:00",
        "sleep_schedule": {"daily_start_time": "23:30", "daily_end_time": "06:30", "is_hard_lock": True},
        "fixed_events": [
            {
                "event_id": "CLS_MON",
                "title": "Hệ điều hành",
                "day_of_week": "Monday",
                "start_time": "09:00",
                "end_time": "11:00",
                "category": "ACADEMIC_CLASS",
            }
        ],
        "focus_preference": "BALANCED",
        "estimate_habit": "RARELY",
        "horizon_days": 14,
    }


def _make_blank_one_page_pdf_bytes() -> bytes:
    import pypdf

    writer = pypdf.PdfWriter()
    writer.add_blank_page(width=300, height=300)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def test_markdown_unnumbered_headings_checkboxes_boilerplate_compression_and_cache():
    md_doc = """# Đồ án Hệ Quản Trị Cơ Sở Dữ Liệu
Hạn nộp bài: 2026-11-08 21:00

## Academic Integrity
Strict zero-plagiarism policy. Copying code will receive 0 grade.

## Database Schema & Indexing
Design ER diagram and implement B-Tree index in Python. Worth 40%. (2 hours)

## REST Backend API
Build FastAPI routes based on the database layer. Worth 30%.

## Write Evaluation Report
Compare query throughput and summarize findings after API testing. Worth 30%.

## References
- Silberschatz Database System Concepts 7th Edition.
"""
    compressed = compress_document_for_decomposition(md_doc, max_chars=2500)
    assert "zero-plagiarism" not in compressed.lower()
    assert "Silberschatz" not in compressed
    assert "Database Schema & Indexing" in compressed

    dl_date, dl_time = extract_document_deadline_hint(md_doc)
    assert dl_date == "2026-11-08"
    assert dl_time == "21:00"

    digest = parse_document_constraint_digest("db_project.md", md_doc)
    titles = [m["title"] for m in digest["milestones"]]
    assert titles == ["Database Schema & Indexing", "REST Backend API", "Write Evaluation Report"]

    plan1 = decompose_attachment_to_tasks("db_project.md", md_doc)
    assert plan1["ok"] is True
    assert len(plan1["subtasks"]) == 3
    assert plan1["detected_deadline_date"] == "2026-11-08"
    assert plan1["subtasks"][0]["estimated_min"] == 120
    assert plan1["subtasks"][0]["cognitive_load"] == 3

    # Cache hit check
    t0 = time.perf_counter()
    plan2 = decompose_attachment_to_tasks("db_project.md", md_doc)
    cache_ms = (time.perf_counter() - t0) * 1000.0
    assert plan2["engine"] == "cache"
    assert plan2["cache_hit"] is True
    assert cache_ms < 50.0

    # Markdown checklist skips [x] already completed items
    checklist_txt = """
Checklist bài tập tuần 4 (Hạn: 06/11/2026):
- [x] Cài đặt môi trường Python và tải dataset
- [ ] Cài đặt thuật toán phân cụm K-Means (90 phút)
- [ ] Viết kiểm thử unit tests đánh giá độ đo Silhouette
- [ ] Hoàn thiện báo cáo ngắn kết quả thực nghiệm
"""
    plan_chk = decompose_attachment_to_tasks("checklist.txt", checklist_txt)
    assert plan_chk["ok"] is True
    chk_titles = [s["title"] for s in plan_chk["subtasks"]]
    assert not any("dataset" in t.lower() for t in chk_titles)
    assert len(chk_titles) == 3
    assert plan_chk["detected_deadline_date"] == "2026-11-06"


def test_scanned_image_pdf_detection_and_api_decompose_commit_flow():
    blank_pdf = _make_blank_one_page_pdf_bytes()
    b64_blank = "data:application/pdf;base64," + base64.b64encode(blank_pdf).decode("ascii")

    t0 = time.perf_counter()
    scan_res = client.post(
        "/api/attachments/decompose",
        json={"filename": "scanned_photo.pdf", "content": b64_blank},
    )
    scan_ms = (time.perf_counter() - t0) * 1000.0
    assert scan_res.status_code == 200
    scan_body = scan_res.json()
    assert scan_body["ok"] is False
    assert scan_body["error_code"] == "SCANNED_IMAGE_PDF"
    assert scan_body["is_scanned_pdf"] is True
    assert scan_ms < 250.0

    # Real digital PDF stream decompose + commit into schedule with DAG depends_on
    digital_pdf = (
        b"%PDF-1.4\n"
        b"1 0 obj << /Type /Catalog >> endobj\n"
        b"2 0 obj << /Length 160 >> stream\n"
        b"BT /F1 12 Tf 72 720 Td (Part 1: Build Graph Solver in Python (50%)) Tj "
        b"0 -20 Td (Part 2: Benchmark After Part 1 and Write Report (50%)) Tj ET\n"
        b"endstream\nendobj\n%%EOF\n"
    )
    b64_dig = "data:application/pdf;base64," + base64.b64encode(digital_pdf).decode("ascii")
    dec_res = client.post(
        "/api/attachments/decompose",
        json={"filename": "lab_graph.pdf", "content": b64_dig},
    )
    assert dec_res.status_code == 200
    dec_body = dec_res.json()
    assert dec_body["ok"] is True
    assert len(dec_body["subtasks"]) == 2
    assert dec_body["subtasks"][1]["depends_on_prev"] is True

    ws_id = "test_attach_commit_ws"
    client.delete(f"/api/state?workspace_id={ws_id}")
    commit_res = client.post(
        "/api/attachments/commit-subtasks",
        json={
            "subtasks": dec_body["subtasks"],
            "doc_title": "Lab Đồ Thị",
            "deadline_date": "2026-11-11",  # Next Wednesday (Week 2 -> expands horizon to 14!)
            "deadline_time": "22:00",
            "suggested_priority": dec_body["suggested_priority"],
            "commitments": _sample_commitments(),
            "tasks": [],
            "pinned_blocks": [],
            "workspace_id": ws_id,
            "auto_save": True,
        },
    )
    assert commit_res.status_code == 200
    c_body = commit_res.json()
    assert c_body["ok"] is True
    assert c_body["added_count"] == 2
    t1, t2 = c_body["updated_tasks"]
    assert t2["depends_on"] == [t1["task_id"]]
    assert t1["deadline_day"] == "Next Wednesday"
    assert c_body["updated_commitments"]["horizon_days"] == 14
    assert len(c_body["schedule"]["blocks"]) >= 2


def test_chat_turn_returns_interactive_attachment_plan_and_scanned_warning():
    ws_id = "test_chat_decomp_ws"
    client.delete(f"/api/state?workspace_id={ws_id}")

    md = """## Phân tích yêu cầu & Thiết kế
Xác định kiến trúc và cấu trúc dữ liệu. (45 phút)

## Cài đặt thuật toán chính
Lập trình thuật toán giải bài toán. (90 phút)

## Kiểm thử & Nộp báo cáo
Viết unit test sau khi xong phần cài đặt. (60 phút)
"""
    chat_res = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Đọc file đính kèm và tách thành các bước",
            "commitments": _sample_commitments(),
            "tasks": [],
            "pinned_blocks": [],
            "attachments": [{"filename": "Spec.md", "content": md}],
            "workspace_id": ws_id,
            "auto_save": False,
            "propose_options": "SMART",
        },
    )
    assert chat_res.status_code == 200
    body = chat_res.json()
    assert body["status"] == "INFO_ONLY"
    assert body["intent"] == "DECOMPOSE_ATTACHMENT"
    plan = body.get("attachment_plan")
    assert plan and plan["ok"] is True and len(plan["subtasks"]) == 3

    # Scanned image PDF over /api/chat/turn returns SCANNED_IMAGE_PDF conflict cleanly
    blank_pdf = _make_blank_one_page_pdf_bytes()
    b64_blank = "data:application/pdf;base64," + base64.b64encode(blank_pdf).decode("ascii")
    scan_chat = client.post(
        "/api/chat/turn",
        json={
            "prompt": "Đọc file này giúp mình",
            "commitments": _sample_commitments(),
            "tasks": [],
            "pinned_blocks": [],
            "attachments": [{"filename": "photo_only.pdf", "content": b64_blank}],
            "workspace_id": ws_id,
            "auto_save": False,
        },
    )
    assert scan_chat.status_code == 200
    s_body = scan_chat.json()
    assert s_body["status"] == "NEEDS_CLARIFICATION"
    assert s_body["conflict"] == "SCANNED_IMAGE_PDF"
