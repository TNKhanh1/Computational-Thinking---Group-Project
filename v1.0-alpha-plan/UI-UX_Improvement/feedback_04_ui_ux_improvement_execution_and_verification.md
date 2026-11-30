# Feedback 04 — UI/UX Improvement Sprint Execution & Verification (`v1.0-alpha-plan/ui-ux`)

**Covered Commits:** `7e6d486` (`agent_pipeline.md`) & `57c9f91` (UI/UX fixes & 4 algorithmic upgrades)

---

## 1. What Was Fixed & Implemented
1. **Rendering Smoothness & State Preservation (`css/*.css`, `js/*.js`, `app.js`):**
   - Removed heavy `backdrop-filter` and `filter` compositing passes on `.card`, `.calendar-sheet`, `.calendar-copilot-drawer`, `.topbar`, and `body::before`.
   - Preserved chat draft + selection range across re-renders (`chat-assistant.js`), search caret across list filtering (`render-list.js`), scroll offsets + cleanup handlers in Workbench (`chat-options-workbench.js`), `rAF`-throttled scrubber updates (`render-calendar.js`), and targeted in-place `[data-live-now-line]` updates (`app.js`).
2. **Layout, Tokens & Stacking Order (`tokens.css`, `shell.css`, `chat.css`, `workbench.css`):**
   - Defined semantic tokens (`--p-border`, `--p-surface-2`, `--p-text`, `--p-ok-bg`, `--p-danger`, `--p-accent-bg`, `--progress-strip-h`) across Light, Botanical, and Dark Forest themes.
   - Aligned `.topbar` below `#dailyProgressStrip`, raised `.modal-backdrop` (`z-index: 900`) cleanly above `.unconfirmed-past-drawer` (`z-index: 55`), and fixed `.wb-compact-grid` responsive widths (`min-width: 0`).
3. **Streamlined Workflows & Bug Fixes:**
   - Exposed `⚡ Báo bận đột xuất` (`#btnOpenDisruption`) cleanly in settings without `sr-only`, added direct `✓ Chọn ngay` buttons on chat option cards, added `#btnModalEditTask` & `#btnStartLiveFocusSession` in `#blockModal`, added list edit buttons (`data-list-edit-task`), and added Biorhythm morning/evening presets + habits shortcut.
   - Fixed Workbench Save (`#btnWbSaveCommit` + `handleSaveManualWorkbench`) to preserve configured `buffer_mode` and conserve unplaced `trayCells` as `unplacedTasks`; fixed `handleRunRepair` category fallback (`"DISRUPTION"`).
4. **4 Practical Algorithmic Upgrades (`calendar-layout-and-snap.js`, `live-focus-bar.js`, `schedule_options.py`):**
   - **Sweep-line Interval Partitioning** (`computeDayOverlapLanes`) splitting overlapping calendar & workbench blocks cleanly into horizontal lanes.
   - **Occupancy-Mask 15m Drag-Snap Ghost** (`buildSlotOccupancyMasks`, `evaluateSnapPlacement`, `computePointerQuarterSlot`) with live collision status overlays.
   - **Smart Perturbation-Gated Triage** (`compute_proposal_perturbation_gate` when `propose_options="SMART"`, preserving strict `PROPOSED_OPTIONS` on `propose_options=True`) auto-applying low-perturbation edits with 1-click Undo + alternatives.
   - **Drift-Proof Live Focus Floating Bar + 3-Color DFS Cycle Guard** (`createLiveFocusController`, `computeUnbufferedChunkEstimate`, `findClientDependencyCycle`).

## 2. Verification Results
- **JS Syntax (`node --check` on `app.js` & `smartschedule/ui/js/*.js`):** All passed (`exit 0`).
- **Targeted UI / Architecture / Logical Pytest (`56 tests` incl. new `tests/ui/test_ui_ux_improvements.py`):** **56 passed, 0 failed** in `7.76s`.
- **Testing System v2.1 Suite (`PYTHONPATH=.;v1.0-alpha-plan pytest v1.0-alpha-plan/Testing_System/tests -q`):** **39 passed, 0 failed** in `15.76s`.
- **Hybrid NL 200-Case Verifier (`tests/fixtures/nl_cases/verify_hybrid_200.py`):** **200/200 passed (100.0%)** in `749.0 ms`.
- **Full Clean Runner Baseline (`tests/clean_runner.py --pass`):** **378 passed, 1 failed** out of `379` tests. The single failure (`tests/logical/test_milestone2_production_readiness.py::test_redesigned_temporal_student_and_lab_ui_contracts` asserting `"Nghỉ 15p"` in `render-list.js`) was verified via `git log` to be a pre-existing regression introduced in ancestor commit `0947730` when List View was refactored into 3 category tabs, outside the scope of this UI/UX sprint.

## 3. Next Planned Phase (Task 2 — Deferred per User Instruction)
Task 2 (upgrading `.pdf` / `.md` / `.txt` document attachment reading and semantic task decomposition) remains deferred to the next user-directed sprint.
