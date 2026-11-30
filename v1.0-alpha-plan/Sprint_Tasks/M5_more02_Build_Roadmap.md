# M5_more02 — Staged Build Roadmap (Unconfirmed Past Tasks & Bottom-Left Bar, 6-Question Biorhythm Quiz & Sunday `+1` Weekly Review, and `M5_more01` UI/Deadline Refinements)
**Branch:** `ltbinh`  
**Source Spec:** [`M5_more02.md`](./M5_more02.md) + Confirmed Answers (`Q1`–`Q6`)

---

## Confirmed Specification Summary (`Q1`–`Q6`)
1. **`Q1` — Past vs. Present/Future Calendar & Unconfirmed Past Tasks:**
   - Past daily fixed events (`Sleep`, `Meal`, `Class`) stay softly dimmed and **non-clickable** (no completion prompt needed).
   - Completed tasks are deleted so finished past space stays clean and empty.
   - Any scheduled task session whose end time has passed (`end_slot <= nowSlot`) without user confirmation is **frozen in the past** (`unconfirmedPastBlocks`) with a red/amber warning highlight (`.state-past-unconfirmed`).
   - Clicking an unconfirmed past cell opens a compact 2-button confirmation dialog (`✅ Đã hoàn thành` -> deletes task & logs M7 completion; `⏳ Chưa hoàn thành` -> logs missed time-of-day window & reschedules into present/future).
   - **Bottom-Left Hidden Bar (`#unconfirmedPastDrawer`):** Displays count of unconfirmed past tasks (`⚠️ N việc qua giờ chưa xác nhận`) with `^` expand toggle listing task title, past time, duration, and inline `Hoàn thành` / `Chưa xong` actions.
2. **`Q2` — Deadline Shortage Rescue When Rescheduling Incomplete Past Task:**
   - Step 1: Automatically tries fitting (with chunk splitting if needed) into free slots before the task's deadline.
   - Step 2: If free time before deadline is insufficient (or deadline already passed), presents 3 1-click rescue actions:
     1) **🕒 Tự dời hạn sang khe trống sớm nhất** (extends ISO deadline to earliest valid slot & schedules it),
     2) **✂️ Xếp phần kịp làm trước hạn (`Xp`), bỏ phần dư**,
     3) **🛠️ Đưa vào Bảng tự chỉnh thủ công** (places cell into Right-Tab Tray).
3. **`Q3` — 6-Question Biorhythm Quiz + Skip-to-Summary + Header Weekly Notification (`+1` every Sunday):**
   - **6-Question Multiple-Choice Quiz** inside **Nhịp Sinh Học** mapping user answers to solver weights (`energy_profile`, `focus_preference`, `work_rhythm`, `estimate_habit`/`alpha`, `daily_cap`) and rendering a **100% Human-Language Summary** (`%` mood/productivity by Sáng/Chiều/Tối, session stamina, buffer `%`). Users who completed the quiz `>= 1` time get a **Skip to Summary** button.
   - **Header Notification Button (`#btnWeeklyBioReview`)** visible on both **Trợ lý** and **Lịch trình tuần** headers: increments `+1` once per Sunday (`countedSundays`). Clicking opens **4 feeling multiple-choice questions** combined with past-week behavioral logs (unfinished past windows + overrun ratios) to recommend clear human-language adjustments.
4. **`Q4` — Sleek Minimal 1–3 Option Cards (Option A):**
   - Strip verbose weekday/hour text off the 3 chat Option Cards; display concise generalized strategy differentiators (e.g., *Đúng khung năng lượng cao*, *Đổi buổi trống khác*, *Chia chặng ngắn vừa sức*).
5. **`Q5` — Proportional-Height Cells in Manual Workbench Right Tab:**
   - Render Right-Tab pending task cells visually like unplaced calendar cells with height proportional to `duration_min`.
6. **`Q6` — Rolling `14-Day` Window & Rolling ISO Date Deadlines (`due`):**
   - Support `14-day` rolling horizon across week boundaries (e.g. when today is Saturday, visible 7-day window spans recent past days + next week).
   - 3-tier deadline rule using real ISO dates (`YYYY-MM-DDTHH:MM:00+07:00`): `Split`/Chat inherits original deadline; `Merge` inherits earliest (`min`) deadline; new/unspecified manual cells default to `max(today + 7 days, end of visible window) 23:59` + right-click `📅 Đặt hạn chót`.

---

## Stage Tracker (Agent-Handoff Ready)
- `[x]` **Stage 1:** Create `smartschedule/api/biorhythm_advisor.py` (6-question quiz evaluator, Sunday weekly behavioral+feeling advisor, and `reschedule-unconfirmed` deadline-shortage rescue engine) + wire endpoints into `smartschedule/api/app.py` & `schedule_options.py`.
- `[x]` **Stage 2:** Refine `M5_more01` UI (`chat-assistant.js`, `chat-options-workbench.js`, `workbench.css`) for `Q4` sleek Option Cards, `Q5` proportional-height Right-Tab cells, and `Q6` rolling `14-day` window + ISO date deadlines.
- `[x]` **Stage 3:** Implement Unconfirmed Past Task freeze, `#pastConfirmModal` (with `Q2` 3-choice deadline rescue), non-clickable dimmed past routines (`Q1`), and Bottom-Left `^` Unconfirmed Drawer (`#unconfirmedPastDrawer`).
- `[x]` **Stage 4:** Build 6-Question Biorhythm Quiz + Skip-to-Summary in `render-biorhythm.js` + Header Sunday `+1` Weekly Review Button & Modal (`#btnWeeklyBioReview`, `#weeklyBioReviewModal`).
- `[x]` **Stage 5:** Add automated test suite `tests/logical/test_m5_more02_features.py` & run full JS + Python verification (`clean_runner.py` + `Testing_System`).
