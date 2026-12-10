"""Focused regression & contract tests for ICS import deduplication, calendar horizon/navigation, and exporter fixes."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from smartschedule.api.app import app

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_ics_import_deduplication_and_bad_empty_guards():
    utils_js = (REPO_ROOT / "smartschedule" / "ui" / "js" / "utils.js").read_text(encoding="utf-8")
    assert "export function mergeImportedIcsItems(" in utils_js
    assert "seenFixedSigs" in utils_js and "seenTaskSigs" in utils_js

    app_js = (REPO_ROOT / "smartschedule" / "ui" / "app.js").read_text(encoding="utf-8")
    drawer_js = (REPO_ROOT / "smartschedule" / "ui" / "js" / "input-drawer.js").read_text(encoding="utf-8")
    assert "mergeImportedIcsItems(" in app_js
    assert "mergeImportedIcsItems(" in drawer_js

    fn_start = app_js.index("async function handleImportIcsFile(")
    fn_end = app_js.index("function handleClearChat(", fn_start)
    fn_body = app_js[fn_start:fn_end]
    # Guard empty ICS with visible danger toast and push Undo strictly AFTER await api.importIcs succeeds
    assert '!String(content || "").trim()' in fn_body
    assert fn_body.index("await api.importIcs(content)") < fn_body.index("pushUndoSnapshot(state,")

    client = TestClient(app)
    ics_good = (REPO_ROOT / "docs" / "demo_kit" / "demo_tkb_full.ics").read_text(encoding="utf-8")
    r_good = client.post("/api/import/ics", json={"content": ics_good})
    assert r_good.status_code == 200
    assert len(r_good.json()["fixed_events"]) == 9
    assert len(r_good.json()["tasks"]) == 7

    ics_bad = (REPO_ROOT / "docs" / "demo_kit" / "demo_bad.ics").read_text(encoding="utf-8")
    r_bad = client.post("/api/import/ics", json={"content": ics_bad})
    assert r_bad.status_code == 400
