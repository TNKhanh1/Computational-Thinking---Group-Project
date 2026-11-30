# M5_more01 — Staged Build Roadmap (Chatbot 1–3 Options Preview, Manual 2/3+1/3 Workbench, Right-Click Pin & Top Daily Progress Bar)
**Branch:** `ltbinh` (based on `origin/minhfinal` `b3d4294`)  
**Source Spec:** [`M5_more01.md`](./M5_more01.md) + User Confirmed Answers (`Q1`–`Q6`)

---

## Confirmed Specification Summary (`Q1`–`Q6`)
1. **`Q1` (1–3 Option Cards & Floating Preview Tab):**
   - Queries, deletions, completions, and profile updates execute immediately.
   - Task additions & task rescheduling/placements (including explicit clock-locked requests) return `status="PROPOSED_OPTIONS"` (when UI passes `propose_options=True`, preserving 100% backward compatibility with legacy pytest suites) with **1–3 clickable Option Cards**.
   - Clicking an Option Card opens a **Floating Preview Tab Modal** showing existing schedule cells in soft theme-muted colors and newly added/moved task cells highlighted; live schedule remains untouched until user clicks **Accept** (or returns to chatbot).
   - Footer of every option message includes **"🔄 Đề xuất thêm 1–3 option khác"** (`0` extra LLM calls via slot-exclusion solver diversity) and **"🛠️ Tự chỉnh thủ công"**.
2. **`Q2` (Right-Click Semantics in Manual Workbench):**
   - **Right Tab (`1/3` width — Pending Task Cell Tray):** Right-click opens Cell Tool Context Menu (`Split`, `Change Duration`, `Merge Selected Cells` with new title, `Delete`). Multi-select supported for merging.
   - **Left Tab (`2/3` width — Compact Calendar):** Cells dragged from Right Tab default to **Highlight Border ON** (`PINNED` — immovable by solver). Right-click on any task cell on Left Tab toggles Highlight Border ON/OFF. Cells can also be dragged from Left Tab back to Right Tab.
3. **`Q3` (Collision Feedback & Solver Re-Pack on Drop):**
   - Dropping onto a **hard-fixed slot (Sleep, Fixed Class/Meal, or Highlighted/Pinned Task)** is **blocked**, and the collided target cell on the calendar flashes a **glowing red border for `1.5s`** before returning to normal.
   - Dropping onto free space or an **unhighlighted (movable) task cell** pins the dropped cell at that slot and runs the scheduling algorithm so unhighlighted tasks automatically relocate to valid free slots.
4. **`Q4` (`15-Minute` Grid Quantization):** All `Split` parts and `Set Duration` values snap/validate to `15-minute` multiples (`>= 15m`).
5. **`Q5` ("Lịch Trình Tuần" Main View Right-Click):** Default task blocks are unhighlighted; right-click toggles Highlight Border (`pinnedBlocks`), while left-click still opens Block Inspector.
6. **`Q6` (Always-Visible Top Progress Bar):** Fixed thin bar at the very top of the screen showing `%` of **today's task sessions** completed: `completedToday / (completedToday + remainingToday) * 100%`.

---

## Stage Tracker (Agent-Handoff Ready)
- `[x]` **Stage 1:** Create `smartschedule/api/chat/schedule_options.py` (`1–3` distinct option generator, `regenerate-options`, and `workbench/chat-tool` direct tool executor) + wire endpoints into `smartschedule/api/app.py`.
- `[x]` **Stage 2:** Add Always-Visible Top Daily Session Progress Bar (`index.html`, `workbench.css`, `app.js`) + Right-Click Highlight Toggle & Collision Red Flash on Main Weekly Calendar (`render-calendar.js`, `workbench.css`, `app.js`).
- `[x]` **Stage 3:** Render 1–3 Clickable Option Cards + `"Đề xuất thêm 1–3 option khác"` + `"Tự chỉnh thủ công"` in `chat-assistant.js` + Floating Option Preview Tab Modal (`smartschedule/ui/js/chat-options-workbench.js` + `smartschedule/ui/css/workbench.css`).
- `[x]` **Stage 4:** Complete the `2/3 + 1/3` Interactive Manual Workbench (bidirectional drag-and-drop, `1.5s` red collision flash, right-click Split / Duration / Multi-Select Merge, and Right-Tab Tool Mini-Chat) + Automated Backend & UI Contract Tests (`tests/logical/test_chat_options_and_workbench.py`).
