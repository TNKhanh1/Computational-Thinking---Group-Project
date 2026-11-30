"""
Regression Tests for Calendar Red Now-Line Accuracy & Live Clock Sync.

Guards against:
  1. Clamping `todayDayIdx` into `[0, horizonDays - 1]`, which falsely drew the red line
     on Monday of future weeks or Sunday of past weeks.
  2. Freezing the live clock whenever `developerMode` is toggled ON on a real user schedule.
  3. Overwriting real-time `commitments.now` with a hardcoded `08:00` timestamp during
     week shifts or chat updates.
  4. Missing tab-wake (`visibilitychange` / `focus`) clock sync and visual distinction
     for frozen sample presets (`is-sample`).
"""

from __future__ import annotations

from pathlib import Path


UI_DIR = Path("smartschedule/ui")


def test_utils_exposes_unclamped_calendar_day_offset():
    utils_js = (UI_DIR / "js" / "utils.js").read_text(encoding="utf-8")
    assert "export function resolveNowDayOffset(" in utils_js
    assert "Date.UTC(" in utils_js
    assert "export function resolveNowExactMinute(" in utils_js


def test_calendar_and_list_do_not_clamp_today_day_index():
    cal_js = (UI_DIR / "js" / "render-calendar.js").read_text(encoding="utf-8")
    list_js = (UI_DIR / "js" / "render-list.js").read_text(encoding="utf-8")

    assert "resolveNowDayOffset" in cal_js
    assert "resolveNowDayOffset" in list_js
    assert "Math.min(horizonDays - 1, Math.max(0, slotToDayIndex(nowSlot)))" not in cal_js
    assert "Math.min(horizonDays - 1, Math.max(0, slotToDayIndex(nowSlot)))" not in list_js
    assert "is-sample" in cal_js
    assert "Mẫu ·" in cal_js


def test_live_clock_ticker_and_real_time_preservation_in_app_js():
    app_js = (UI_DIR / "app.js").read_text(encoding="utf-8")

    # Live ticker must NOT freeze just because developerMode is toggled on a real user schedule
    assert "if (state.developerMode || state.isDevSample || state.chatBusy) return;" not in app_js
    assert "if (state.isDevSample || state.chatBusy) return;" in app_js

    # Immediate sync when returning to tab or focusing window
    assert 'addEventListener("visibilitychange"' in app_js
    assert 'addEventListener("focus"' in app_js

    # Midnight day-rollover detection & real-time preservation after chat/week shifts
    assert "dayChanged" in app_js
    assert "formatLocalIsoWithOffset(new Date())" in app_js


def test_now_line_css_centering_and_sample_style():
    css = (UI_DIR / "css" / "calendar.css").read_text(encoding="utf-8")
    assert "transform: translateY(-1px);" in css
    assert ".now-line.is-sample" in css
