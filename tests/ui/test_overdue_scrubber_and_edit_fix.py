"""
Regression tests for:
  1. Collapsible "Những việc quá hạn" bar with green "Xong" button wired to completion.
  2. Compact date scrubber row showing today's date, displayed 7-day range, and inline "Về hôm nay".
  3. Compact task edit modal (reusing quick-add form) and saving pending edits on "Hoàn tất & Xem lịch".
"""

from __future__ import annotations

from pathlib import Path


UI_DIR = Path("smartschedule/ui")


def test_collapsible_overdue_bar_and_green_done_button():
    state_js = (UI_DIR / "js" / "state.js").read_text(encoding="utf-8")
    cal_js = (UI_DIR / "js" / "render-calendar.js").read_text(encoding="utf-8")
    cal_css = (UI_DIR / "css" / "calendar.css").read_text(encoding="utf-8")
    tokens_css = (UI_DIR / "css" / "tokens.css").read_text(encoding="utf-8")
    app_js = (UI_DIR / "app.js").read_text(encoding="utf-8")

    assert "pastDueExpanded: false" in state_js
    assert ".btn-success" in tokens_css
    assert ".past-due-strip.is-collapsed" in cal_css
    assert ".past-due-toggle" in cal_css

    assert 'id="btnTogglePastDue"' in cal_js
    assert "Những việc quá hạn (" in cal_js
    assert "past-due-strip" in cal_js
    assert "btnJumpToDueWeek" in cal_js
    assert 'class="btn btn-sm btn-success" data-done-unplaced-task=' in cal_js
    assert "onCompleteTaskFromTracker" in cal_js

    # Completing an unplaced/overdue task must also clear it from currentSchedule.unplaced_tasks
    assert "state.currentSchedule.unplaced_tasks = state.currentSchedule.unplaced_tasks.filter" in app_js


def test_compact_scrubber_replaces_14_day_chip_list():
    cal_js = (UI_DIR / "js" / "render-calendar.js").read_text(encoding="utf-8")
    cal_css = (UI_DIR / "css" / "calendar.css").read_text(encoding="utf-8")

    assert "dayChipsHtml" not in cal_js
    assert 'class="day-chips"' not in cal_js
    assert "scrubber-slider-row" in cal_js
    assert "scrubber-info-row" in cal_js
    assert "Hôm nay:" in cal_js
    assert "Đang xem (" in cal_js
    assert 'id="btnJumpToday"' in cal_js
    assert ".scrubber-info-row" in cal_css


def test_compact_edit_modal_and_input_modal_done_saves_edits():
    quick_js = (UI_DIR / "js" / "quick-add-task.js").read_text(encoding="utf-8")
    drawer_js = (UI_DIR / "js" / "input-drawer.js").read_text(encoding="utf-8")
    app_js = (UI_DIR / "app.js").read_text(encoding="utf-8")
    index_html = (UI_DIR / "index.html").read_text(encoding="utf-8")

    assert "editingTask = null" in quick_js
    assert "callbacks.onSaveTask?.(updatedTask)" in quick_js
    assert 'editingTask ? "Sửa công việc" : "Thêm công việc mới"' in quick_js

    assert "function openQuickEditTaskModal(" in app_js
    assert "async function handleQuickEditTask(" in app_js
    assert "openQuickEditTaskModal(taskId)" in app_js
    assert "openQuickEditTaskModal(tid)" in app_js

    assert 'id="btnInputModalDone"' in index_html
    assert 'btn.id === "btnInputModalDone"' in app_js
    assert "pendingForm.dispatchEvent(" in app_js
    assert '<form id="frmTaskV3" novalidate' in drawer_js
