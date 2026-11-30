# Feedback 01 — Foundation (`v1.0-alpha-plan/` Creation) & Chat-First UI Rebuild

**Covered Timeline:** `1e12040` → `398540f` → `e56ab06` → `8f334b1`

---

## 1. Starting Point (`1e12040`)
When `v1.0-alpha-plan/` was first created in commit `1e12040`, the planning directory held `Testing_Plan/` and `Testing_System/`. At that stage, the legacy application UI still centered on form-heavy controls and fragmented views rather than a unified workspace, while `Testing_System` established strict architectural invariants (`INV-1`–`INV-6`) and objective schedule quality grading (`G1`/`G2`, `P1`–`P4`, `ICEE`).

## 2. Chat-First UI Rebuild & Alignment Fixes (`c7d1f4d`..`398540f`)
- **What Changed:** Guided by `v1.0-alpha-plan/Completed_Blueprints/UI_Rebuild_Plan/agent_pipeline.md`, the UI shifted from dashboard forms to a Chat-First entry view (`#viewChat` active by default) paired with a synchronized right-hand calendar copilot drawer (`#calendarCopilotDrawer`), `"Hôm nay"` timeline anchoring, `"💬 Mở trợ lý"` controls, and initial merge/alignment work in `v1.0-alpha/ui-ux-chat` (PRs `#9`, `#10`).
- **What Worked Well:**
  - Lowered initial onboarding barrier by letting students describe tasks in natural Vietnamese directly on first paint.
  - Kept developer metrics and raw debug internals gated behind Developer Mode so standard student flows felt calmer.
- **Residual Gaps Identified Later:**
  -Viewport height assumptions (`100vh` vs dynamic bars) and translucent glass layering began stacking `backdrop-filter: blur(...)` rules across parent/child containers.

## 3. Modularization & 7-Member Conflict-Free Structure (`e56ab06`..`8f334b1`)
- Commit `e56ab06` and `7a76ef3` modularized the monolith baseline into clean package boundaries: `smartschedule/{core,nlp,api,ui}`, `tests/`, `tools/`, and `environments/`.
- Commits `0e3bb28`, `1813032`, `00a1d74`, `8f334b1` (PRs `#11`, `#12`) organized feature sprints across 7 member briefs in `Sprint_Tasks/` and formal pattern contracts (`Formal_Spec_And_Patterns.md`).
- **Takeaway:** Separating `ui/css/`, `ui/js/`, and `api/chat/` prevented direct merge collisions while making future per-module UI diagnostics tractable.
