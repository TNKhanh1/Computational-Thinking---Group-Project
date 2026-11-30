# Feedback 05 — User Testing Round 2 Fixes (`v1.0-alpha-plan/ui-ux`)

**Trigger:** Live user testing feedback on PR #16 reporting 5 concrete UX bugs.

---

## 1. Summary of User Issues & Root Causes

1. **Rollback (`"hoàn tác"`) appeared skipped after accepting a chatbot schedule option:**
   - *Root Cause:* Two issues compounded: (a) `handleUndo()` called `await solveActiveSolver(true)` immediately after popping the snapshot, overwriting the exact saved `currentSchedule` whenever solver output matched the post-option state; (b) `undo-history.js` did not restore `proposalBundle.status` back from `"ACCEPTED"` to `"PENDING"`, and typing `"hoàn tác"` in chat went to `plan_chat_turn_with_llm` / `ADD_TASK` instead of executing client rollback.
   - *Fix:* Extended `captureUndoSnapshot` / `popUndoSnapshot` (`undo-history.js`) to snapshot `unconfirmedPastBlocks` and `proposalStates`; updated `handleUndo()` (`app.js`) to restore the saved `currentSchedule` directly; added `_isChatUndoPrompt` client rollback handling + inline `↩ Hoàn tác` on accepted option cards (`chat-assistant.js`); and added a pre-LLM `UNDO_NOTICE` guard in `handlers.py`.

2. **Calendar Copilot chat scrolled up and bounced down on every button click:**
   - *Root Cause:* `renderChatWorkspaces()` replaced `container.innerHTML` and unconditionally executed `scrollBox.scrollTop = scrollBox.scrollHeight` while `.chat-scroll-area` had `scroll-behavior: smooth`. Every unrelated click in the calendar section (`renderAll()`) tore down scroll state from `0` and animated down.
   - *Fix:* Switched `.chat-scroll-area` to `scroll-behavior: auto` (`chat.css`) and tracked transcript signature `_chatScrollSig` + `prevScrollTop` / `wasNearBottom` (`chat-assistant.js`) so same-transcript re-renders never jump/bounce, and new messages snap straight to the bottom without animation.

3. **Confusing Daily Counter (`"1/3"` then `"Chưa có phiên việc nào (0/0)"`) on 2-task day with `"Ăn tối"`:**
   - *Root Cause:* Calling `await solveActiveSolver(true)` inside `_completeBlockAndFreeSchedule` (`app.js`) pulled future-week blocks into today's newly freed slot, altering the denominator mid-flow, and clearing today's remaining study block while `"Ăn tối"` (a `FixedEvent`) stayed visible triggered the confusing `"Chưa có phiên việc nào (0/0)"` string. Also `loadSuite` / `persistWorkspace` leaked or reset `completedHistory` / `isDevSample`.
   - *Fix:* Updated `_completeBlockAndFreeSchedule` to remove the completed block in-place (keeping subsequent days untouched); cleared `completedHistory`/`unconfirmedPastBlocks` inside `loadSuite`; persisted `isDevSample`; and updated `renderDailyProgressBar()` (`chat-options-workbench.js`) to state clearly when today's tasks are all completed vs empty.

4. **Remove Chatbot Scroll Animation:**
   - *Fix:* Removed `scroll-behavior: smooth` from `.chat-scroll-area` (`chat.css`) and forced `scrollBox.style.scrollBehavior = "auto"` before snapping to the latest message when new messages arrive.

5. **Minimal Finished & Unfinished User Task Tracker (UI Pill + Chat Query + Modal):**
   - *Root Cause:* Previously, `"danh sách việc đã hoàn thành"` was intercepted by `_COMPLETE_RE` (`intent_classifier.py`) as `COMPLETE_TASK`, and there was no dedicated minimal UI view listing ONLY user-added finished/unfinished tasks (separate from fixed commitments like meals/classes).
   - *Fix:* Built `smartschedule/ui/js/task-tracker.js` (`#taskTrackerModal` in `index.html`) triggered from a minimal `#btnStripOpenTaskTracker` pill on the top strip (`chat-options-workbench.js`) or `OPEN_TASK_TRACKER_FINISHED` / `OPEN_TASK_TRACKER_UNFINISHED` action buttons from chat (`chat-assistant.js`). Added `_TASK_LIST_QUERY_RE` (evaluated before `_COMPLETE_RE`) in `intent_classifier.py` and `try_handle_task_progress_query()` in `lifecycle_intents.py` + `handlers.py`.
