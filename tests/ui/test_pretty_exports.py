"""Tests for styled human-language Excel (.xlsx), Schedule PDF, and Biorhythm PDF exports."""

from __future__ import annotations

import io
from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile

from fastapi.testclient import TestClient
import pymupdf

from smartschedule.api.app import app

REPO_ROOT = Path(__file__).resolve().parents[2]
client = TestClient(app)


def _sample_payload(horizon_days: int = 7) -> dict:
    res_presets = client.get("/api/presets")
    minh = res_presets.json()["presets"]["minh"]
    comm = dict(minh["commitments"])
    comm["horizon_days"] = horizon_days
    comm["focus_preference"] = "EVENING"
    comm["estimate_habit"] = "SOMETIMES"
    comm["personal_habits"] = [
        {
            "habit_id": "H_JOG",
            "name": "Chạy bộ buổi chiều",
            "frequency_per_week": 2,
            "duration_min": 45,
            "preferred_window": "AFTERNOON",
            "avoid_days": ["Thursday"],
        }
    ]
    tasks = list(minh["tasks"])
    plan = client.post(
        "/api/plan",
        json={"commitments": comm, "tasks": tasks, "algorithm": "SCORED_GREEDY"},
    ).json()
    return {
        "commitments": comm,
        "tasks": tasks,
        "schedule": plan,
        "algorithm": "SCORED_GREEDY",
    }


def test_export_xlsx_is_valid_styled_human_language_workbook():
    payload = _sample_payload(horizon_days=7)
    res = client.post("/api/export/xlsx", json=payload)
    assert res.status_code == 200
    assert "spreadsheetml.sheet" in res.headers.get("content-type", "")

    with zipfile.ZipFile(io.BytesIO(res.content)) as zf:
        names = set(zf.namelist())
        assert {
            "[Content_Types].xml",
            "_rels/.rels",
            "xl/workbook.xml",
            "xl/_rels/workbook.xml.rels",
            "xl/styles.xml",
            "xl/worksheets/sheet1.xml",
            "xl/worksheets/sheet2.xml",
        }.issubset(names)
        for name in names:
            if name.endswith((".xml", ".rels")):
                ET.fromstring(zf.read(name))

        sheet1 = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
        sheet2 = zf.read("xl/worksheets/sheet2.xml").decode("utf-8")
        assert "LỊCH TRÌNH HỌC TẬP" in sheet1
        assert "Thói quen cá nhân" in sheet1
        assert "HỒ SƠ NHỊP SINH HỌC" in sheet2
        for jargon in ("SCORED_GREEDY", "start_slot", "end_slot", "chunk_index"):
            assert jargon not in sheet1
            assert jargon not in sheet2


def test_export_pdf_schedule_and_biorhythm_vector_pdfs():
    payload_7 = _sample_payload(horizon_days=7)

    r_sched = client.post("/api/export/pdf_schedule", json=payload_7)
    assert r_sched.status_code == 200
    assert r_sched.headers.get("content-type", "").startswith("application/pdf")
    assert r_sched.content.startswith(b"%PDF")
    doc_s = pymupdf.open(stream=r_sched.content, filetype="pdf")
    assert len(doc_s) >= 1
    txt_s = "\n".join(p.get_text() for p in doc_s)
    assert "Lịch Trình Học Tập" in txt_s
    assert "Thói quen" in txt_s
    assert "SCORED_GREEDY" not in txt_s
    doc_s.close()

    # 14-day schedule produces Week 1 + Week 2 pages cleanly
    payload_14 = _sample_payload(horizon_days=14)
    r_sched_14 = client.post("/api/export/pdf_schedule", json=payload_14)
    assert r_sched_14.status_code == 200
    doc_14 = pymupdf.open(stream=r_sched_14.content, filetype="pdf")
    assert len(doc_14) >= 2
    doc_14.close()

    # Biorhythm simulation PDF
    r_bio = client.post("/api/export/pdf_biorhythm", json=payload_7)
    assert r_bio.status_code == 200
    assert r_bio.headers.get("content-type", "").startswith("application/pdf")
    assert r_bio.content.startswith(b"%PDF")
    doc_b = pymupdf.open(stream=r_bio.content, filetype="pdf")
    assert len(doc_b) >= 1
    txt_b = doc_b[0].get_text()
    assert "Hồ Sơ Mô Phỏng Nhịp Sinh Học" in txt_b
    assert "Chạy bộ buổi chiều" in txt_b
    assert len(doc_b[0].get_drawings()) > 0
    doc_b.close()


def test_export_ui_buttons_and_handlers_wired():
    html = (REPO_ROOT / "smartschedule" / "ui" / "index.html").read_text(encoding="utf-8")
    app_js = (REPO_ROOT / "smartschedule" / "ui" / "app.js").read_text(encoding="utf-8")
    bio_js = (REPO_ROOT / "smartschedule" / "ui" / "js" / "render-biorhythm.js").read_text(encoding="utf-8")

    for btn_id in ("btnExportXlsx", "btnExportPdfSchedule", "btnExportPdfBiorhythm"):
        assert btn_id in html
        assert btn_id in app_js
    assert "btnBioExportPdf" in bio_js
    assert 'onExportFile?.("pdf_biorhythm")' in bio_js
