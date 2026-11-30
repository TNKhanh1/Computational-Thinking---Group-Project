# Feedback 03 — Post-`main` Workbench, Biorhythm Tab & Full UI/UX Audit

**Covered Timeline:** `bf4209f` → `b3d20d6` → `7a03021` → `b3d4294` → `0947730`

---

## 1. Major Features Added on Pre-Audit Branch (`ltbinh`)
- **Quick Add AI & Biorhythm Tab:** Introduced AI-assisted task parsing inside Quick Add, the dedicated `Nhịp Sinh Học` tab with an interactive 24-hour energy wave, a 6-question Spotlight quiz, and Sunday `+1` review prompts.
- **1–3 Schedule Option Proposals (`M5_more01`) & `2/3 + 1/3` Manual Workbench (`M5_more02`):** Changed chat task mutations into safe non-mutating 1–3 option previews (`PROPOSED_OPTIONS`) backed by an interactive compact weekly grid + tray tool (`SPLIT`, `MERGE`, `RESIZE`, Highlight Lock).
- **Daily Progress Strip & Unconfirmed Past Drawer:** Added `#dailyProgressStrip` pinned at the top and `.unconfirmed-past-drawer` (`^`) for `PAST_UNCONFIRMED` blocks.

## 2. Severe UI/UX Pain Points Discovered in Audit
Despite rich functional depth, the combined feature additions exposed four systemic UI/UX categories audited prior to `v1.0-alpha-plan/ui-ux`:
1. **Rendering Lag & Input Disruption:**
   - Stacked `backdrop-filter: blur(...)` across `.topbar`, `.card`, `.calendar-sheet`, `.calendar-copilot-drawer`, and `.chat-bubble.ai`, plus `filter: saturate(...)` on `body::before`.
   - Chat refreshes dropped unsent `[data-chat-input]` drafts; List search re-renders cleared focus/caret; Workbench interactions leaked capture click listeners and jumped `.wb-cal-scroll` back to `y = 0`; 30s ticker ran full `renderAll()`.
2. **Visual Misalignment & Z-Index Collisions:**
   - `workbench.css` referenced undefined CSS tokens (`--p-border`, `--p-surface-2`, `--p-text`, `--p-ok-bg`, `--p-danger`).
   - `.daily-progress-strip` and `.topbar` both used `sticky; top: 0;` and overlapped vertically; `.unconfirmed-past-drawer` (`z-index: 940`) sat *above* `.modal-backdrop` (`z-index: 80`).
   - `.wb-compact-grid` forced `min-width: 820px`, clipping inside narrow split panes; simultaneous calendar blocks overlapped invisibly and `15m` blocks clipped text.
3. **Cognitive Overload / Steep Workflow Friction:**
   - Every trivial single-task add forced a 3-card preview modal detour before saving; `#btnOpenDisruption` was invisible (`sr-only hidden`); `#blockModal` lacked direct Task Edit and Live Focus buttons; Biorhythm tab lacked quick circadian presets.
4. **Functional Bugs:**
   - Calendar drag only snapped to whole hours (`:00`); Workbench Save discarded unscheduled tray items and hardcoded `buffer_mode: "NONE"`; missing client-side dependency cycle check before API submit.
