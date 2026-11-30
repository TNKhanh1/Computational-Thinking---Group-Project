# Feedback 02 — Seven-Member Sprint Waves & Chat/Modal Polish

**Covered Timeline:** `c3a68bf` → `7230af4` → `acdd1f9` → `5fde9d9` (PR `#13`) → `515e904` → `88df131` (PR `#14`)

---

## 1. Key Capabilities Landed in Waves 1–3
- **30s Onboarding & Real-Time Anchoring:** Students could spin up a clean real-week schedule quickly with persistent local storage + SQLite workspace backing.
- **Gemini ChatBrain & Attachment Support (`M5`/`M7`/`M4`):** Added LLM natural-language slot parsing, `doc_attachment_parser` scaffolding, and adaptive `CrossWeekPreferenceAdapter` / `InSilicoStudentSimulator` testing feedback loops.
- **Block Inspector Enhancements (`#blockModal`) & Viewport Scroll Fixes:** Added suggested move slots inside the inspector modal, persisted `completedHistory`, and switched key chat containers toward `100dvh` height budgeting.

## 2. UI/UX Observations & Friction Patterns Emerged
1. **Focus Timer Contract Churn:** Earlier inline modal timer markup (`secFocusTimer` / `data-list-timer`) was explicitly stripped and guarded against in `tests/ui/test_ui_v3_endpoints.py`, leaving students without a lightweight distraction-free focus stopwatch during active sessions.
2. **Hidden Power Tools vs Discoverability:** Several essential actions (`#btnOpenDisruption` disruption trigger, `#chkSettingEnergy`) were hidden via `sr-only hidden` classes to declutter screenshots, inadvertently making emergency rescheduling unreachable in normal user mode.
3. **Synchronous Re-renders on High-Frequency Input:** Scrubber slider drags (`calScrubberRange`), list searches (`inpListSearch`), and the 30-second real-time ticker (`startRealTimeClockTicker`) rebuilt whole DOM subtrees indiscriminately, discarding typed chat drafts, list search cursor positions, and live scroll framing.
