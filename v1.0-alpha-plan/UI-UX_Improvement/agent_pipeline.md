# UI/UX Improvement Agent Execution Pipeline (Task 1)

> **Branch:** `v1.0-alpha-plan/ui-ux` (against `main`)  
> **Scope:** Task 1 ONLY — fixing UI/UX lag, misalignment, information overload, missing core workflows, and implementing 4 practical low-cost algorithmic upgrades.  
> **Explicit Exclusion:** Task 2 (document/attachment `.pdf`/`.md`/`.txt` semantic decomposition upgrade) is **deferred** per user instruction and MUST NOT be implemented in this sprint. `v1.0-alpha-plan/summary.md` MUST NEVER be staged or committed.

---

## 1. Architectural Invariants & Test Contract Guardrails

1. **INV-1 (Zero Solver Edits):** Do NOT edit `smartschedule/core/solvers/*`.
2. **INV-2 (Zero Testing_System Edits):** Do NOT edit `v1.0-alpha-plan/Testing_System/*`.
3. **INV-3 (Core Layer Purity):** `smartschedule/core/*` must not import `smartschedule.api`, `smartschedule.nlp`, or FastAPI/HTTP modules.
4. **INV-4 (Memory Footprint):** Keep runtime RSS / heap delta strictly `< 350 KB` for all new helpers.
5. **INV-5 (Preserve Frozen DOM & Test Contracts):**
   - `modals.js` MUST NOT contain the substring `"secFocusTimer"` (`tests/ui/test_ui_v3_endpoints.py`). Use `#btnStartLiveFocusSession` and floating `#liveFocusFloatingBar` instead.
   - `render-list.js` MUST NOT contain `"data-list-timer"`. Use `data-list-edit-task` and open the block/task modal cleanly.
   - `index.html` MUST NOT expose `"Nền năng lượng sinh học"` or `"Chuyển nhanh tuần"` as visible strings, and `#viewChat` MUST keep `class="view-panel active"`.
   - All 14 `#stFocus*` / `#stCalibration*` / `#btnStNotifyToggle` DOM IDs and focus helper functions referenced by `tests/logical/test_p3_3_focus_timer_ui.py` MUST remain intact.
   - Existing backend API contracts where callers explicitly pass `"propose_options": true` (`tests/logical/test_chat_options_and_workbench.py`, `tests/logical/test_m5_more02_features.py`) MUST continue returning `status: "PROPOSED_OPTIONS"`. Smart Confidence-Gated Triage activates on `propose_options === "SMART"`.

---

## 2. UI/UX Issues & Root-Cause Fixes

### 2.1 Lagging & Frame Drops
- **Issue 1 — Stacked GPU `backdrop-filter: blur(...)` & `filter` overdraw:** Multiple nested translucent surfaces (`.topbar`, `.card`, `.calendar-sheet`, `.calendar-copilot-drawer`, `body::before`) apply heavy live blurs/filters during scroll.
  - *Fix:* Remove `backdrop-filter` from high-frequency scrolling containers (`.card`, `.calendar-sheet`, `.calendar-copilot-drawer`), remove `filter` from `body::before`, and keep subtle solid/tinted backgrounds.
- **Issue 2 — Range Scrubber / Search Full Re-render Loops:** `#calScrubberRange` (`input` listener) and `#inpListSearch` rebuild the whole view on every keystroke/tick, causing frame drops and focus/caret loss; `startRealTimeClockTicker()` runs `renderAll()` every minute.
  - *Fix:* Debounce/throttle `#calScrubberRange` live redraws via `requestAnimationFrame` + pointer-up commit; preserve `#inpListSearch` focus and `selectionStart`/`selectionEnd` across re-renders; update `[data-live-now-line]` and countdown text directly on 1-minute ticks without full `renderAll()`.
- **Issue 3 — Chat Draft Loss & Workbench Listener Leaks / Scroll Reset:** `chat-assistant.js` overwrites `[data-chat-input]` on state refresh; `chat-options-workbench.js` attaches `document` capture click listeners without cleanup and resets `.wb-grid-scroll` scroll offsets on every re-render.
  - *Fix:* Preserve `[data-chat-input]` value and caret across `renderChatAssistant`; clean up Workbench document click listeners on close (`AbortController` / explicit `removeEventListener`); save and restore `.wb-grid-scroll` `scrollTop`/`scrollLeft` on Workbench re-renders.

### 2.2 Misalignment & Z-Index Stacking
- **Issue 4 — Missing CSS Token Aliases:** `workbench.css` references `--p-surface-2`, `--p-border`, `--p-text`, `--p-ok-bg`, `--p-danger`, `--p-accent-bg` which were undefined in `tokens.css`.
  - *Fix:* Define semantic aliases in `:root` / `[data-theme="light"]`, `[data-theme="botanical"]`, and `[data-theme="dark"]` in `tokens.css`.
- **Issue 5 — Sticky Topbar & Chat Viewport Math:** `.daily-progress-strip` (`sticky top: 0`) sits above `.topbar` (`sticky top: 0`), making them overlap on scroll; `.chat-surface.is-full` (`100dvh - 96px`) and `.calendar-copilot-drawer` (`top: 72px`) clip or misalign.
  - *Fix:* Expose `--progress-strip-h: 32px` dynamically/via token, set `.topbar { top: var(--progress-strip-h, 0px); }`, and size `.chat-surface.is-full` and `.calendar-copilot-drawer` cleanly.
- **Issue 6 — Z-Index Inversion & Narrow Workbench Column Overflow:** `.unconfirmed-past-drawer` (`z-index: 940`) sits above `.modal-backdrop` (`z-index: 80`); `.wb-compact-grid` enforces `min-width: 820px` causing horizontal squeeze on tablet viewports.
  - *Fix:* Set `.modal-backdrop { z-index: 900; }` and `.unconfirmed-past-drawer { z-index: 55; }`; make `.wb-compact-grid` responsive (`minmax(88px, 1fr)` / flexible width) without breaking desktop 7-day layout.
- **Issue 7 — Overlapping Fixed/Study Calendar Blocks & 15m Label Clipping:** Simultaneous or stacked calendar blocks overlap visually (`left: 4px; right: 4px`), and 15-minute blocks (`28px`) clip two-line text.
  - *Fix:* Sweep-line overlap lane assignment (`computeDayOverlapLanes`) + compact styling `.is-compact-15m` for blocks `<= 25` minutes.

### 2.3 Information Overload & Harsh Difficulty Curve
- **Issue 8 — Hidden Core Actions & Extra Friction:** `⚡ Báo bận đột xuất` (`#btnOpenDisruption`) is `sr-only hidden`; Chat option cards require opening a preview modal before choosing; Biorhythm tab has only a single jump button; `#blockModal` lacks direct Task Edit and Live Focus triggers.
  - *Fix:* Unhide `#btnOpenDisruption` directly in `#topUtilityActions` / settings; add direct `✓ Chọn ngay` action buttons on `.chat-option-card`; add quick Biorhythm routine preset actions; add `#btnModalEditTask` and `#btnStartLiveFocusSession` to `#blockModal`; allow clicking study rows in List View (`data-list-edit-task`) to edit directly.

### 2.4 Missing Practical Features & Correctness Bugs
- **Bug 1 — Workbench Save Drops Tray Items & Hardcodes `buffer_mode: "NONE"`:** `#btnWbSaveCommit` only loops over `wbState.scheduledBlocks` with `buffer_mode: "NONE"`, ignoring unscheduled `trayCells` and configured break buffers.
  - *Fix:* Preserve both `scheduledBlocks` and tray edits safely (converting remaining tray blocks cleanly / honoring configured `buffer_mode` from block/workspace state instead of hardcoding `"NONE"`).
- **Bug 2 — Calendar Drag Only Snaps to Whole Hours (`:00`):** `render-calendar.js` computes `targetHour * 4` without sub-hour Y offset.
  - *Fix:* Use 15-minute slot snapping (`targetHour * 4 + quarterOffset`) with live visual snap ghost + conflict preview.
- **Bug 3 — Quick Pin Toggle Missing & Dependency Cycles Silent:** No one-click Pin/Unpin icon on calendar/workbench cards; dependency cycle validation is only server-side or missing client-side; `input-drawer` max date off-by-one (`horizonDays - 1`).
  - *Fix:* Add inline `.cal-pin-toggle-btn` / `.wb-pin-toggle-btn`, client-side 3-color DFS dependency cycle guard (`findClientDependencyCycle`), and accurate horizon date bounds (`horizonDays`).
- **Bug 4 — Disruption Repair Category Mismatch:** `handleRunRepair` adds disruptions with `category: "MEETING"` or omits explicit disruption labeling; align clean event defaults.

---

## 3. Four Practical Algorithmic Upgrades (Core Ideas & Formal Spec)

### Upgrade 1 —Sweep-Line Interval Partitioning (Overlap Lanes)
- **Core Idea:** Sort blocks in a day by start minute, greedily place each block into the earliest lane column whose previous block has ended, and compute `(lane, totalLanes)` per connected overlap cluster so overlapping blocks sit cleanly side-by-side.
- **Formal:** Events $B = \{[s_i, e_i)\}$ sorted lexicographically by $(s_i, e_i)$; min-heap / active column end array yields $O(N \log N)$ time and $O(N)$ space (`computeDayOverlapLanes` in `calendar-layout-and-snap.js`).

### Upgrade 2 — Bitmask / Slot-Array $15$-Minute Drag-Snap Ghost & Collision Engine
- **Core Idea:** Precompute a $96$-slot/day occupancy array (`0 = FREE`, `1 = SOFT`, `2 = LOCKED/SLEEP`), map pointer Y offset inside each hour cell to $15$-minute steps ($\lfloor \Delta y / (\text{pxPerMin} \cdot 15) \rfloor$), and evaluate snap validity in $O(D)$ slots ($\le 16$) per frame.
- **Formal:** `buildSlotOccupancyMasks(state, excludeId)` + `evaluateSnapPlacement(masks, targetDay, startSlot, durationSlots)` returning `{ status: "VALID" | "DISPLACES_STUDY" | "BLOCKED_HARD", targetStartSlot, conflictTitles }`.

### Upgrade 3 — Smart Confidence-Gated Auto-Apply + One-Click Rollback Triage (`propose_options="SMART"`)
- **Core Idea:** For trivial, single-slot, low-perturbation edits (e.g., $\le 2$ moved blocks, $0$ dropped tasks, score gap $\ge \tau$), auto-apply the top plan immediately and return `status: "AUTO_APPLIED"` with `alt_proposal_bundle` + `undo_snapshot_id` so the user can swap options or undo in one click instead of facing a 3-card chooser wall every time.
- **Formal:** Let moved count $\Delta M$, dropped count $\Delta D = 0$, and perturbation metric $P = \Delta M + 2\Delta D$. Gate triggers when `propose_options == "SMART"` AND $\Delta D = 0$ AND $\Delta M \le 2$ AND valid options exist (`compute_proposal_perturbation_gate` in `smartschedule/api/chat/schedule_options.py`). Explicit `propose_options is True` preserves `PROPOSED_OPTIONS`.

### Upgrade 4 — Drift-Proof Monotonic Live Focus Floating Bar + 3-Color DFS Client Cycle Guard
- **Core Idea:**
  1. Live Focus bar updates countdown using monotonic `Date.now()` deltas (`startEpochMs`, `accumulatedPausedMs`) without mutating global app state or calling `renderAll()` every second, plus estimates raw focus duration subtracting buffers (`computeUnbufferedChunkEstimate`).
  2. Client dependency selector checks `findClientDependencyCycle(tasks, sourceId, candidateDeps)` via $O(|V| + |E|)$ 3-color DFS (`0 = UNVISITED`, `1 = VISITING`, `2 = DONE`) before submitting, blocking cycles with the exact cycle chain message.

---

## 4. Verification Checklist

Run after implementation completes:
1. `node --check smartschedule/ui/app.js` and `node --check` on every `smartschedule/ui/js/*.js`
2. `.venv\Scripts\python.exe -B -m pytest tests/ui/ tests/architecture/ tests/logical/test_chat_options_and_workbench.py tests/logical/test_m5_more02_features.py tests/logical/test_p3_3_focus_timer_ui.py tests/logical/test_slice1_bugfixes.py tests/logical/test_chat_first_ui_and_task_tracer.py -q`
3. `.venv\Scripts\python.exe -B tests/clean_runner.py --pass`
4. `.venv\Scripts\python.exe -B -m pytest v1.0-alpha-plan/Testing_System/tests -q`
5. `.venv\Scripts\python.exe -B v1.0-alpha-plan/Testing_System/scripts/verify_hybrid_200.py`
6. Confirm `git status --short` shows `?? v1.0-alpha-plan/summary.md` untouched and NEVER staged.

---

## 5. Round 2 User Testing Feedback Fixes

1. **Reliable Rollback (`hoàn tác`) Across Button, Option Banner & Chat:**
   - `undo-history.js` now captures and restores `unconfirmedPastBlocks` plus `proposalStates` (`PENDING` / `ACCEPTED` on option cards).
   - `handleUndo()` restores the exact pre-option `currentSchedule` snapshot instead of re-invoking `solveActiveSolver(true)` (which previously recomputed and hid the rollback effect), and `handleChatPrompt()` intercepts standalone `"hoàn tác"` / `"undo"` / `"rollback"` messages deterministically (`UNDO_NOTICE` pre-LLM guard on backend).
2. **Zero Chat Scroll Bounce & Instant Scroll-to-Bottom:**
   - Changed `.chat-scroll-area` from `scroll-behavior: smooth` to `scroll-behavior: auto`.
   - Preserved scroll position cleanly when re-renders do not add/change messages (`_chatScrollSig` guard in `chat-assistant.js`), jumping instantly to the latest message only when a new message arrives.
3. **Accurate Today Progress Strip (`0/2 -> 1/2 -> 2/2`):**
   - `_completeBlockAndFreeSchedule()` updates `state.currentSchedule` in-place (removing only the completed block instead of re-running solver and dragging future-day blocks into today), keeping today's fixed events like `"Ăn tối"` separate from user-task completion ratios and replacing ambiguous `"Chưa có phiên việc nào (0/0)"` copy.
4. **Minimal Finished & Unfinished User Task Tracker (`#taskTrackerModal` + Chat):**
   - Created `smartschedule/ui/js/task-tracker.js` paired with a minimal progress-strip pill (`#btnStripOpenTaskTracker`) and chat `post_actions` (`OPEN_TASK_TRACKER_FINISHED` / `OPEN_TASK_TRACKER_UNFINISHED`).
   - Updated `intent_classifier.py`, `lifecycle_intents.py`, and `handlers.py` so queries asking for finished/unfinished tasks deterministically summarize ONLY user-given tasks without misrouting to `COMPLETE_TASK` or including fixed events.
