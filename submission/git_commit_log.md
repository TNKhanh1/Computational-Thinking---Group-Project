# Git Commit Log — Group 03 (*The Seven Dwarfs*)

**Course – Class:** Computational Thinking (`CS252`) — Class `25A01`  
**Project:** **SmartSchedule** — Personal Productivity Assistant for Automated Task & Timetable Scheduling

---

## Section 0: Contribution Summary & Task Overview

| No. | Student ID | Full Name | Role | Git Username | Commit Count | Contribution Share | Main Work Summary |
| :---: | :---: | :--- | :--- | :--- | :---: | :---: | :--- |
| 1 | `25125028` | **Phạm Đức Minh** | Leader | `Pham Duc Minh` | 52 | **14.3%** | Team coordination; built Chat-First UI, 3-field Quick Add, and sleep/fixed-class/meal protection rules; cross-audited & patched 28+ Workbench/ICS/API/NLP edge cases and ran 3-tier testing. |
| 2 | `25125006` | **Nguyễn Nguyễn Gia Bảo** | Builder 3 | `TrendBattles`, `Nguyen Nguyen Gia Bao` | 63 | **14.3%** | Modularized repository & rebuilt Chat-First UI; built `HYBRID_ALNS` solver, 6-stage Hybrid NLP, `.pdf`/`.md`/`.txt` decomposition pipeline (ordered steps, past-deadline & overload checklist alerts), `InSilicoStudentSimulator`, Verification App & 200-case benchmark. |
| 3 | `25125032` | **Lê Minh Nhật** | Builder 2 | `lmn2007` | 38 | **14.3%** | Initialized repository, HS256 JWT/SQLite, Docker/CI; built 24h Biorhythm, Weekly Review, Focus Timer, DeepSeek API, live now-line, 42-case Vietnamese benchmark & `USER_GUIDE.md`. |
| 4 | `25125007` | **Lê Tiến Bình** | Builder 1 | `ltbinh812` | 35 | **14.3%** | Built Manual Workbench, left/right Mini-Chat, Highlight locking, 10-step Undo; styled Excel (`.xlsx`) & Schedule/Biorhythm PDF exports; finalized `Testing_System Checker v2.1` & `FuzzGenerator v2`; standardized `README.md`. |
| 5 | `25125019` | **Trần Nguyên Khánh** | Thinker 1 | `TNKhanh1` | 36 | **14.3%** | Built multi-view calendar & overnight sleep hiding, RFC 5545 `.ics` & UTC→GMT+7 handling, export refinements & pin-preserving round-trip; created `Testing_System` skeleton (completed with Tiến, Bình, Minh Anh) & Rate Guard/Failover; led 2 Deep Audits & authored Reports. |
| 6 | `25125037` | **Nguyễn Trọng Tiến** | Thinker 3 | `nttien255` | 23 | **14.3%** | Implemented `EstimateBuffer` & `LocalRepair`; aligned `Testing_System` with source papers & surfaced suite picker/solver comparison UI; built Grounded Chat Router, Scope Guard, `Abstraction Report` & CT Pillars research. |
| 7 | `25125001` | **Hoàng Minh Anh** | Thinker 2 | `hmanh0201` | 19 | **14.2%** | Implemented overload triage & daily execution/Overrun/past-tasks tray; built `member_eval` (port `8010`) & co-integrated real-time 4-pillar `Testing_System` monitoring; built 12-bugfix regression suite, cross-fixes & Pillars/Patterns research. |
| — | — | **Total (7/7 Members)** | — | — | **266** | **100.0%** | **Complete End-to-End SmartSchedule (FE + BE + AI/Solver + Testing_System)** |

*(Rounding note: `100% / 7 ≈ 14.2857%`. The team agreed that the actual contribution of all 7 members is **equal**, with a `0.1%` difference between `14.3%` and `14.2%` solely to keep the sum at exactly `100.0%`.)*

### Rationale for Contribution Allocation

Although raw Git commit counts across the 7 members range from `19` to `63`, **the actual engineering, testing, and substantive contribution to the final product is equivalent across all members (`~14.3%` per member)** due to four concrete factors:

1. **Differences in Commit Granularity:**
   - **Phạm Đức Minh (`52`)**, **Nguyễn Nguyễn Gia Bảo (`63`)**, **Lê Minh Nhật (`38`)**, and **Lê Tiến Bình (`35`)** followed an *incremental commit* workflow — splitting UI tweaks, individual NLP rule refinements, edge-case fixes, or documentation updates into small separate commits. Additionally, Bảo managed Pull Request reviews and merges on GitHub, which adds integration merge commits to his count.
   - Conversely, **Trần Nguyên Khánh (`36`)**, **Nguyễn Trọng Tiến (`23`)**, and **Hoàng Minh Anh (`19`)** followed a *feature-complete commit* workflow — completing and testing entire subsystems end-to-end (spanning Frontend UI, Backend API, Solver/Engine, and regression suites) before pushing consolidated commits (e.g., the complete `member_eval` blind-evaluation app, `Renew UI`, real-time 4-pillar health dashboard, or the 12-bugfix regression suite). Thus, their commit counts are lower while each commit carries substantially larger code volume and technical complexity.
2. **Balanced End-to-End Ownership, Cross-Functional Pairing on Algorithms & Cross-Support:**
   - All 7 members directly owned complete Frontend–Backend–AI/Solver flows for their primary feature clusters while collaborating in **cross-functional sub-teams (*Builder–Thinker pairing*)** to design, implement, optimize, and audit each core algorithm:
     - *Classical Solvers & Ergonomic Optimization (`EDF`, `LST`, `WSPT`, `Backtracking`, `SCORED_GREEDY`, `Ergonomic Engine`, `HYBRID_ALNS`):* **Trần Nguyên Khánh** (Baseline logic), **Lê Tiến Bình** & **Nguyễn Nguyễn Gia Bảo** (classical solvers implementation, major overhaul of `ergonomic_engine.py` & `HYBRID_ALNS`), in coordination with **Nguyễn Trọng Tiến** (`SCORED_GREEDY` objective tuning & `< 1s` SLA), **Lê Minh Nhật** (Highlight/Pin preservation & `15m` post-wake buffer), and **Hoàng Minh Anh** (exposing `HYBRID_ALNS` on UI/CLI).
     - *Local Schedule Repair (`LocalRepairEngine`) & Duration Buffer Estimation (`EstimateBuffer`):* **Lê Tiến Bình** & **Nguyễn Trọng Tiến** (with boundary review support from **Phạm Đức Minh**, **Trần Nguyên Khánh**, and **Lê Minh Nhật**).
     - *Overload Detection & Triage (`OverloadTriageEngine`):* **Hoàng Minh Anh** (design & core algorithm) & **Trần Nguyên Khánh** (boundary audits for `SHORTEN_TASK`, `ALLOW_SPLIT`, `POSTPONE_LOWEST`), in coordination with **Lê Tiến Bình** & **Phạm Đức Minh**.
     - *Biorhythm & `EWMA` Drift Calibration (`calibration.py`, `biorhythm_advisor.py`):* **Lê Minh Nhật** (`EWMA`, `Energy_Curve`, Focus Timer, `15m` post-wake buffer) & **Hoàng Minh Anh** (`Baseline_Plan` roadmap & `evaluate_weekly_biorhythm_review` implementation), supported by **Phạm Đức Minh** & **Trần Nguyên Khánh**.
     - *Cross-Week Adaptation & Student Simulation (`CrossWeekPreferenceAdapter`, `InSilicoStudentSimulator`):* **Lê Tiến Bình**, **Nguyễn Nguyễn Gia Bảo**, & **Nguyễn Trọng Tiến** (further synchronized with **Nhật**, **Minh Anh**, and **Khánh**).
     - *6-Stage Hybrid NLP System, `DAG` Dependencies & Attachments (`smartschedule/nlp/`):* **Nguyễn Nguyễn Gia Bảo**, **Nguyễn Trọng Tiến**, **Lê Minh Nhật**, **Trần Nguyên Khánh**, & **Phạm Đức Minh**.
   - In parallel, each member contributed usability enhancements (Quick Add pills, manual controls, Focus Timer, live now-line, Excel/PDF exports, Clear All Schedule, DeepSeek fallback, Scope Guard) and cross-audited and patched edge cases across teammates' subsystems.
3. **Joint Construction & Refinement of the Testing System (`Testing_System`):**
   - Based on Git history, all 7 members contributed engineering effort to `Testing_System` as a shared technical artifact: **Trần Nguyên Khánh** researched the foundational papers and built the initial codebase skeleton; **Nguyễn Trọng Tiến** aligned the system with the source papers and surfaced the test suite picker on the Web UI; **Lê Tiến Bình** completed the `Checker v2.1` scoring core & `FuzzGenerator v2`; **Hoàng Minh Anh** integrated the real-time 4-pillar monitoring dashboard, the `member_eval` blind evaluation app, & the 12-bugfix regression suite; **Nguyễn Nguyễn Gia Bảo** built the `Verification App`, `InSilicoStudentSimulator`, & 200 YAML NLP test cases; **Lê Minh Nhật** authored the `alpha >= 1.70` stress test, EWMA calibration verification, & 42 Vietnamese cases; and **Phạm Đức Minh** conducted 3-tier empirical testing and drove cross-app bugfix feedback.
4. **Research on the 4 Pillars of Computational Thinking, Literature Search & Academic Content (*Reports / Presentation*):**
   - Alongside equal engineering and testing workloads, **Hoàng Minh Anh**, **Trần Nguyên Khánh**, and **Nguyễn Trọng Tiến** carried a higher share of **academic 4 Pillars research** (*Abstraction, Pattern Recognition, Decomposition, Algorithm Design*), **scientific reference paper discovery**, and authoring **Reports (Proposal, Baseline Plan, Abstraction Report, Testing Paper, MVP Report)** as well as class presentation materials; **Phạm Đức Minh** led the synthesis of the system's evolution from the initial baseline to the final product (**`From Baseline to Final`**).

---

# Full Git Commit Logs (Section 1 → Section 7)

> *Below is the complete verbatim commit history extracted from `git log` on the `main` branch (latest commit `597063e`, `266` commits total), grouped by team member. All commit messages below are preserved verbatim from Git history.*


---

## Section 1: Phạm Đức Minh (`25125028`) — Leader

- **Git Username:** `Pham Duc Minh`

| # | Commit Hash | Timestamp | Git Author | Commit Message |
| :---: | :--- | :---: | :--- | :--- |
| 1 | `2d3be4b` | `2026-12-10 15:37` | `Pham Duc Minh` | docs: update F1, F2, and F5 scripts in demo plan |
| 2 | `b406ede` | `2026-12-10 15:36` | `Pham Duc Minh` | ui: move disruption button next to weekly review in topbar |
| 3 | `024b119` | `2026-12-10 15:20` | `Pham Duc Minh` | update ducminh video |
| 4 | `cf87354` | `2026-12-10 09:04` | `Pham Duc Minh` | fix(ui): defer past-task removal until workbench save, fix dev past modal, and preserve deferred unplaced items |
| 5 | `55fc32b` | `2026-12-10 09:04` | `Pham Duc Minh` | fix(ui): return null for deadlines beyond 14-day horizon instead of modulo-7 wrap |
| 6 | `d1e7cdf` | `2026-12-10 09:04` | `Pham Duc Minh` | fix(ui): render remaining_estimation explanation in chat bubbles |
| 7 | `31497f1` | `2026-12-10 09:04` | `Pham Duc Minh` | fix(ui): clean pins and deps with undo on task delete and check sleep overlap on fixed events |
| 8 | `04015e9` | `2026-12-10 09:04` | `Pham Duc Minh` | fix(ui): include incompletePastLogs and edgeCaseBanner in undo snapshots |
| 9 | `bc9b39f` | `2026-12-10 09:04` | `Pham Duc Minh` | fix(api): harden CORS, profile schema, export fmt, commit-subtasks, M7 log, and adapt-next-week |
| 10 | `fa33612` | `2026-12-10 09:03` | `Pham Duc Minh` | fix(auth): use ephemeral per-process secret when AUTH_REQUIRED is enabled without SECRET_KEY |
| 11 | `73617a5` | `2026-12-10 09:03` | `Pham Duc Minh` | fix(biorhythm): check unplaced tasks on all rescue modes and deduplicate weekly review ratios |
| 12 | `a301abe` | `2026-12-10 09:03` | `Pham Duc Minh` | fix(chat): preserve wrapped Next weekday deadline on clock relocation |
| 13 | `798f0fa` | `2026-12-10 09:03` | `Pham Duc Minh` | fix(chat): preserve 14-day base schedule, rollback failed rescue, and fix 0-moved reply |
| 14 | `b422a6f` | `2026-12-10 09:03` | `Pham Duc Minh` | fix(chat): support 14-day Next weekday deadlines in batch add and schedule query |
| 15 | `efe8373` | `2026-12-10 09:03` | `Pham Duc Minh` | fix(ui): lock past slots in calendar drag-snap occupancy mask |
| 16 | `ae57c68` | `2026-12-10 09:03` | `Pham Duc Minh` | fix(workbench): block placing or dragging tasks into past slots before now_slot |
| 17 | `f5155c1` | `2026-12-10 08:54` | `Pham Duc Minh` | fix(ui): keep INFO_ONLY post-actions, guard solver races, fix habit pin regex, workbench cleanup, and past-task undo |
| 18 | `1c9129c` | `2026-12-10 08:54` | `Pham Duc Minh` | fix(ui): deduplicate progress count, enforce workbench sleep bounds, and restore due on drop fail |
| 19 | `9422851` | `2026-12-10 08:54` | `Pham Duc Minh` | fix(ui): use has_gemini_key check and clear stale session_parts on manual edits |
| 20 | `1c3d225` | `2026-12-10 08:54` | `Pham Duc Minh` | fix(ui): enforce 6-16h sleep bounds and preserve NONE buffer mode in input drawer |
| 21 | `f40e222` | `2026-12-10 08:54` | `Pham Duc Minh` | fix(ui): validate sleep/fixed-event times and reset empty unplaced filter in list view |
| 22 | `a84700e` | `2026-12-10 08:54` | `Pham Duc Minh` | fix(ui): validate title and time range in disruption modal |
| 23 | `5bb9662` | `2026-12-10 08:53` | `Pham Duc Minh` | fix(api): validate seed/ICS params, forward DeepSeek overrides, and clear rate cache |
| 24 | `33c424b` | `2026-12-10 08:53` | `Pham Duc Minh` | fix(ics): ignore nested VALARM blocks in core ICS importer |
| 25 | `70aba0c` | `2026-12-10 08:53` | `Pham Duc Minh` | fix(ics): skip VALARM blocks and prevent 00:00-00:00 all-day events in v3 parser |
| 26 | `23e84f8` | `2026-12-10 08:53` | `Pham Duc Minh` | fix(workbench): handle relative add/subtract durations in mini-chat RESIZE |
| 27 | `a96a764` | `2026-12-10 08:53` | `Pham Duc Minh` | fix(chat): strip accented Vietnamese verbs in habit name extraction |
| 28 | `39f3bbd` | `2026-12-10 08:53` | `Pham Duc Minh` | fix(chat): restrict scope_guard import check to line-start Python imports |
| 29 | `81585d7` | `2026-12-10 08:53` | `Pham Duc Minh` | fix(chat): accept extended cancel phrases for pending drafts |
| 30 | `3dbf471` | `2026-12-10 08:53` | `Pham Duc Minh` | fix(chat): fix UPDATE_TASK target_ids fallback and single-weekday habit validation |
| 31 | `cc667da` | `2026-12-09 23:22` | `Pham Duc Minh` | fix UI xoa chat |
| 32 | `37cf75e` | `2026-12-09 23:09` | `Pham Duc Minh` | fix UI 7 tuần |
| 33 | `48a38f3` | `2026-12-09 23:05` | `Pham Duc Minh` | propose demo ducminh |
| 34 | `651984f` | `2026-12-09 22:59` | `Pham Duc Minh` | add readme ducminh |
| 35 | `07bdc00` | `2026-12-09 22:59` | `Pham Duc Minh` | list feat 8 |
| 36 | `735e713` | `2026-12-09 22:59` | `Pham Duc Minh` | list feat 7 |
| 37 | `1ded442` | `2026-12-09 22:59` | `Pham Duc Minh` | list feat 6 |
| 38 | `013b02b` | `2026-12-09 22:58` | `Pham Duc Minh` | list feat 5 |
| 39 | `2348eed` | `2026-12-09 22:58` | `Pham Duc Minh` | list feat 4 |
| 40 | `801e127` | `2026-12-09 22:58` | `Pham Duc Minh` | list feat 3 |
| 41 | `0d9b484` | `2026-12-09 22:58` | `Pham Duc Minh` | list feat 2 |
| 42 | `827e92b` | `2026-12-09 22:58` | `Pham Duc Minh` | list feat 1 |
| 43 | `85f21e3` | `2026-11-30 08:06` | `Pham Duc Minh` | Merge branch 'minhfinal' of https://github.com/TNKhanh1/Computational-Thinking---Group-Project into minhfinal |
| 44 | `b3d20d6` | `2026-11-30 08:06` | `Pham Duc Minh` | thêm nút thủ công và thêm tab nhịp sinh học |
| 45 | `515e904` | `2026-11-29 18:32` | `Pham Duc Minh` | add chatbot Gemini and fix small bugs |
| 46 | `84d4a1a` | `2026-11-29 09:33` | `Pham Duc Minh` | fix team plan |
| 47 | `3eb123f` | `2026-11-29 09:26` | `Pham Duc Minh` | finished team plan |
| 48 | `3da5900` | `2026-11-28 20:42` | `Pham Duc Minh` | flow proposal |
| 49 | `f35e4f7` | `2026-11-06 18:54` | `Pham Duc Minh` | add gitlog w4 |
| 50 | `b513adc` | `2026-11-06 15:22` | `Pham Duc Minh` | AIUsage |
| 51 | `8c90b11` | `2026-11-06 15:12` | `Pham Duc Minh` | report w4 |
| 52 | `3b11ff1` | `2026-11-06 15:07` | `Pham Duc Minh` | student mode |

---

## Section 2: Nguyễn Nguyễn Gia Bảo (`25125006`) — Builder 3

- **Git Usernames:** `TrendBattles`, `Nguyen Nguyen Gia Bao`

| # | Commit Hash | Timestamp | Git Author | Commit Message |
| :---: | :--- | :---: | :--- | :--- |
| 1 | `597063e` | `2026-12-12 14:49` | `TrendBattles` | docs(demo): add past-deadline and impossible-schedule demo fixtures for F3 |
| 2 | `50756cb` | `2026-12-12 14:49` | `TrendBattles` | fix(api,ui): add past-deadline and capacity-overload alerts for attachment checklists |
| 3 | `f32196d` | `2026-12-12 14:49` | `TrendBattles` | fix(nlp): preserve sequential task order on ordered attachment documents |
| 4 | `eeaf3ba` | `2026-12-01 15:53` | `TrendBattles` | test(logical): add regression suite for inclusive horizons, conversational edits, DEF-6, and solver invariants |
| 5 | `1ecb98f` | `2026-12-01 15:53` | `TrendBattles` | feat(chat,ui): add conversational schedule modification router, DEF-6 anti-echo guard, and proposal superseding |
| 6 | `f1f8811` | `2026-12-01 15:53` | `TrendBattles` | fix(core): enforce avoid_windows, max_days_span, and post-buffer chunk splitting across solvers |
| 7 | `20a9489` | `2026-12-01 15:53` | `TrendBattles` | feat(nlp): add canonical temporal normalizer for inclusive horizons and daily quotas |
| 8 | `30f3e80` | `2026-12-01 12:54` | `TrendBattles` | fix(llm,env): harden Gemini 4 thinking-level/timeout handling, model cache refresh, and context router config |
| 9 | `9c847a5` | `2026-12-01 12:09` | `TrendBattles` | fix(nlp,chat): support per-test durations, prevent false P14a conflicts, and fix 'môn' vs Monday deadline parsing |
| 10 | `4e91108` | `2026-12-01 11:41` | `TrendBattles` | test(ui,logical): add regression suite for attachment cards, multi-file upload, task attachments, and difficulty rearrangement |
| 11 | `08d8bf5` | `2026-12-01 11:37` | `TrendBattles` | fix(chat,nlp): fix multi-turn proposal context window, multi-file triage, and difficulty/arrangement sorting |
| 12 | `df8fb73` | `2026-12-01 11:33` | `TrendBattles` | feat(ui): surface task attachments & decomposed steps when clicking tasks in schedule management |
| 13 | `3605def` | `2026-12-01 11:30` | `TrendBattles` | feat(core,api): link decomposed attachments onto tasks and support multi-file attachment compilation |
| 14 | `6a4458d` | `2026-12-01 11:26` | `TrendBattles` | feat(ui): add Gemini-style attachment boxes, colored file badges, middle truncation, and multi-file upload |
| 15 | `2830195` | `2026-11-30 18:15` | `TrendBattles` | feat(attachments): add zero-cost .pdf/.md/.txt task decomposition pipeline & UI checklists |
| 16 | `d266ca8` | `2026-11-30 18:02` | `Nguyen Nguyen Gia Bao` | Merge pull request #16 from TNKhanh1/v1.0-alpha-plan/ui-ux |
| 17 | `32d50bc` | `2026-11-30 17:55` | `TrendBattles` | fix(ui-ux): fix undo rollback, chat scroll bounce, progress counter & add user task tracker |
| 18 | `961240d` | `2026-11-30 17:05` | `TrendBattles` | chore(ui-ux): rename UI/UX_Improvement folder to UI-UX_Improvement |
| 19 | `ed0868e` | `2026-11-30 16:54` | `TrendBattles` | docs(ui-ux): add chronological UI/UX improvement feedback logs |
| 20 | `57c9f91` | `2026-11-30 16:53` | `TrendBattles` | feat(ui-ux): fix UI lag/alignment/workflows and add 4 scheduling UX upgrades |
| 21 | `7e6d486` | `2026-11-30 16:42` | `TrendBattles` | docs(ui-ux): add UI/UX_Improvement agent_pipeline.md execution blueprint |
| 22 | `5fde9d9` | `2026-11-28 17:45` | `Nguyen Nguyen Gia Bao` | Merge pull request #13 from TNKhanh1/verification |
| 23 | `c3a68bf` | `2026-11-27 20:05` | `TrendBattles` | feat(m7-wave1a): add InSilicoStudentSimulator (P14b) and doc_attachment_parser (P14a) |
| 24 | `8f334b1` | `2026-11-27 01:51` | `Nguyen Nguyen Gia Bao` | Merge pull request #12 from TNKhanh1/v1.0-alpha-restructured-plan |
| 25 | `1813032` | `2026-11-27 01:45` | `TrendBattles` | docs(plan): add 14-pattern formal spec, cross-week adaptation & in-silico sim plan |
| 26 | `00a1d74` | `2026-11-26 22:41` | `Nguyen Nguyen Gia Bao` | Merge pull request #11 from TNKhanh1/v1.0-alpha-restructured-plan |
| 27 | `0e3bb28` | `2026-11-26 22:37` | `TrendBattles` | docs(plan): restructure v1.0-alpha-plan into 7-member conflict-free sprint tasks |
| 28 | `398540f` | `2026-11-21 20:48` | `Nguyen Nguyen Gia Bao` | Merge pull request #10 from TNKhanh1/v1.0-alpha/ui-ux-chat |
| 29 | `49f9908` | `2026-11-21 20:47` | `TrendBattles` | docs(plan): update v1.0-alpha context-parsing model roadmap and collaboration notes |
| 30 | `3fe275f` | `2026-11-21 20:32` | `Nguyen Nguyen Gia Bao` | Merge pull request #9 from TNKhanh1/v1.0-alpha/ui-ux-chat |
| 31 | `aa90c05` | `2026-11-21 20:27` | `TrendBattles` | docs(root): update README.md with modular layout and v1.0-alpha commit log |
| 32 | `7a76ef3` | `2026-11-21 20:26` | `TrendBattles` | docs(sync): overhaul agents, docs, and v1.0-alpha-plan hubs for v1.0-alpha |
| 33 | `5a96211` | `2026-11-21 20:25` | `TrendBattles` | docs(drafts): group Baseline_Plan, Improve_Plan, and Proposal into Project_Drafts |
| 34 | `e56ab06` | `2026-11-21 20:24` | `TrendBattles` | refactor(repo): modularize codebase into smartschedule, data, tests, tools, and environments |
| 35 | `1049d83` | `2026-11-21 19:21` | `TrendBattles` | test,docs: add context-condensation & copilot FAB tests and sync Entry 023 changelogs |
| 36 | `1d0974f` | `2026-11-21 19:21` | `TrendBattles` | fix(ui): align Today header/pill and hide copilot expand button when drawer is open |
| 37 | `2fdd7de` | `2026-11-21 19:21` | `TrendBattles` | feat(nlp,chat): add online lightweight context-parsing router and clause title condenser |
| 38 | `25c36e0` | `2026-11-21 19:21` | `TrendBattles` | docs(plan): merge Chat-First UI/UX plan with online context-parsing model upgrade |
| 39 | `9e78d6d` | `2026-11-21 18:37` | `TrendBattles` | feat(ui-chat): refine minimal UI, fix cross-day single-task parsing, and add dev thinking stage |
| 40 | `c22be86` | `2026-11-21 17:46` | `TrendBattles` | test,docs(v1.0-alpha): add Chat-First UI & tracer tests and sync Entry 021 changelogs |
| 41 | `322cc84` | `2026-11-21 17:46` | `TrendBattles` | feat(ui): rebuild frontend with empty chat entry, left taskbar, calendar copilot, and Developer Mode |
| 42 | `3cbb90a` | `2026-11-21 17:46` | `TrendBattles` | feat(nlp,api): add SHA-256 task tracer and /api/chat/turn conversational scheduler |
| 43 | `c7d1f4d` | `2026-11-21 17:46` | `TrendBattles` | docs(plan): add Chat-First UI rebuild plans and folder division blueprint |
| 44 | `1e12040` | `2026-11-21 17:46` | `TrendBattles` | chore(repo): group Docker configs, move Testing_Plan/Testing_System into v1.0-alpha-plan, and clean stale files |
| 45 | `9fa2f23` | `2026-11-21 10:59` | `TrendBattles` | fix(web): repair UI v3 ES module app.js, index.html, and API v3 endpoints |
| 46 | `8a5bb3e` | `2026-11-21 10:33` | `Nguyen Nguyen Gia Bao` | Merge pull request #7 from TNKhanh1/testing-system/v2.1-fuzz-handoff |
| 47 | `bb37baf` | `2026-11-20 15:03` | `TrendBattles` | docs(testing-plan): add Vietnamese summary plan and agent improvement guide |
| 48 | `e3117de` | `2026-11-20 10:38` | `TrendBattles` | feat(member-eval): add blind multi-solver member evaluation workbench and tests |
| 49 | `3425f06` | `2026-11-20 10:27` | `TrendBattles` | docs(testing-plan): add member-in-the-loop evaluation plan and CT Log #14-#17 |
| 50 | `95b1dd4` | `2026-11-20 10:27` | `TrendBattles` | docs(benchmark): record V3 solver benchmarks, upgrade plan, and Entry 015 logs |
| 51 | `a6a7630` | `2026-11-20 10:27` | `TrendBattles` | feat(solvers): rebuild V3 ergonomic solver suite and add HYBRID_ALNS |
| 52 | `a24dc26` | `2026-11-16 15:54` | `TrendBattles` | docs: sync agents/, docs/, and README.md with Hybrid NL Parser and Q9 Option A |
| 53 | `c58e4fd` | `2026-11-16 15:54` | `TrendBattles` | test(nlp): add 200-case YAML benchmark, hybrid generalization suites, and resolve Q9 Option A |
| 54 | `8ad6b3f` | `2026-11-16 15:54` | `TrendBattles` | feat(ui): upgrade Student Modal with WorkRhythm, cross-browser [[file]] drag-drop citations, Task ID, and draft persistence |
| 55 | `3b39c3c` | `2026-11-16 15:54` | `TrendBattles` | feat(api): wire M1 parser and API to Hybrid pipeline, citation checks, and 1-4 urgency mapping |
| 56 | `c3010fd` | `2026-11-16 15:54` | `TrendBattles` | feat(nlp): integrate core 6-stage Hybrid EN/VI NL Parser package and align dependencies |
| 57 | `4c0a85a` | `2026-11-15 02:23` | `Nguyen Nguyen Gia Bao` | Merge pull request #3 from TNKhanh1/Documentation-Updates |
| 58 | `44fb86d` | `2026-11-15 02:19` | `TrendBattles` | docs: update documentation hub, merge week 4 specs, and fix dynamic links |
| 59 | `b979443` | `2026-11-15 00:27` | `Nguyen Nguyen Gia Bao` | Merge pull request #1 from TNKhanh1/verification_tests_ver1 |
| 60 | `4f9da85` | `2026-11-15 00:25` | `Nguyen Nguyen Gia Bao` | Merge pull request #2 from TNKhanh1/feature/estimate-buffer |
| 61 | `dcd7072` | `2026-11-06 02:15` | `TrendBattles` | Restoring the batch file to run the app window. |
| 62 | `0f2a515` | `2026-11-04 21:04` | `TrendBattles` | Verification App Version 1.1: - Modified some unit tests. - Clearer unit test diagnosis: Removing noises |
| 63 | `cc15014` | `2026-11-04 14:42` | `TrendBattles` | Verification App Version 1: - Run in both console / app window - Available unit tests - Allowing to create more unit tests - Console Log Description |

---

## Section 3: Lê Minh Nhật (`25125032`) — Builder 2

- **Git Username:** `lmn2007`

| # | Commit Hash | Timestamp | Git Author | Commit Message |
| :---: | :--- | :---: | :--- | :--- |
| 1 | `2f7aa31` | `2026-12-09 04:06` | `lmn2007` | docs(demo): add 10-video demo plan, member scripts, and 1-click full .ics demo kit |
| 2 | `1cbfe51` | `2026-12-09 03:06` | `lmn2007` | Merge pull request #21 from TNKhanh1/new-rule |
| 3 | `a0d7379` | `2026-12-09 02:18` | `lmn2007` | Merge remote-tracking branch 'origin/main' into new-rule |
| 4 | `c373442` | `2026-12-09 02:17` | `lmn2007` | docs: add SmartSchedule user guide and prompt writing handbook |
| 5 | `0e1f80c` | `2026-12-04 00:58` | `lmn2007` | feat(core,nlp,ui): add 15m wake-up buffer rule, partial-batch conflict deferral, smart chat upgrade, and calendar visibility fixes |
| 6 | `c528785` | `2026-12-01 07:11` | `lmn2007` | feat(ui,nlp,core): polish calendar/toast/workbench/biorhythm UI, hide Developer Mode, and upgrade multi-item AI understanding & profile sync |
| 7 | `73ef6c1` | `2026-12-01 06:58` | `lmn2007` | Merge pull request #20 from TNKhanh1/understanding-improvement |
| 8 | `205c9cf` | `2026-12-01 06:58` | `lmn2007` | Merge pull request #19 from TNKhanh1/feat/fix |
| 9 | `423077c` | `2026-12-01 06:57` | `lmn2007` | docs(feedback): add consolidated LMN_feedback_final.md summary |
| 10 | `970050c` | `2026-12-01 04:21` | `lmn2007` | fix(scheduling): add avoid_days support, habit upsert, and negative-prompt anti-duplication guards |
| 11 | `cceb3b1` | `2026-12-01 04:00` | `lmn2007` | feat(nlp): enrich LLM context & fix XhY duration-vs-clock collision (checkpoint 2fec7c7) |
| 12 | `cc182b5` | `2026-12-01 03:46` | `lmn2007` | fix(chat): pass 4 clock regex groups to _parse_clock_token and duration_min to validator in UPDATE_PROFILE |
| 13 | `2fec7c7` | `2026-12-01 03:26` | `lmn2007` | fix(nlp): add UPDATE_FIXED_EVENT, DEF-1 recurring gate, recency anchoring, and generalized short follow-ups |
| 14 | `c8e2a2a` | `2026-12-01 03:00` | `lmn2007` | feat(nlp): upgrade chatbot intent understanding, reasoning-first schema, and 42-case Vietnamese benchmark |
| 15 | `7745125` | `2026-12-01 02:58` | `lmn2007` | test(ui): add regression tests for collapsible unplaced strip, workbench UI, and pin locks |
| 16 | `a21cc96` | `2026-12-01 02:58` | `lmn2007` | fix(scheduler): preserve highlighted/pinned blocks and non-colliding tasks during repack and re-solve |
| 17 | `5939143` | `2026-12-01 02:58` | `lmn2007` | fix(ui): uniform compact workbench tray cards, fix hidden context menu bar, and preserve pins on save |
| 18 | `818142f` | `2026-12-01 02:58` | `lmn2007` | feat(ui): make unscheduled tasks strip collapsible like overdue tasks |
| 19 | `0c80e14` | `2026-11-30 21:05` | `lmn2007` | fix(ui): restore day-chip pill styles for calendar range start-day popover |
| 20 | `7500e18` | `2026-11-30 21:02` | `lmn2007` | Merge pull request #18 from TNKhanh1/feat/fix |
| 21 | `368b3c2` | `2026-11-30 20:38` | `lmn2007` | Merge remote-tracking branch 'origin/main' into feat/fix |
| 22 | `c406159` | `2026-11-30 20:34` | `lmn2007` | chore(ui): remove redundant 'Thêm việc / Lịch' buttons |
| 23 | `fee4118` | `2026-11-30 20:28` | `lmn2007` | test(ui): add regression tests for overdue collapse, scrubber info row, and task edit save |
| 24 | `ea31d0b` | `2026-11-30 20:27` | `lmn2007` | fix(ui): use compact modal for task editing and save pending edits on inputModal close |
| 25 | `400078c` | `2026-11-30 20:26` | `lmn2007` | feat(ui): collapse overdue tasks bar with green done button and compact date scrubber |
| 26 | `ea94417` | `2026-11-30 19:52` | `lmn2007` | test(ui): add regression tests for red now-line day accuracy and live clock sync |
| 27 | `2d7a0ee` | `2026-11-30 19:52` | `lmn2007` | fix(calendar): render red now-line strictly on true calendar day and keep live clock synced |
| 28 | `ce73135` | `2026-11-30 19:50` | `lmn2007` | fix(time): compute exact unclamped calendar-day offset for now indicator |
| 29 | `db8293c` | `2026-11-30 19:45` | `lmn2007` | merge: pull latest origin/main (PR #16 UI/UX + multi-provider) into feat/fix |
| 30 | `cf53973` | `2026-11-29 22:45` | `lmn2007` | feat(chat): add DeepSeek API support alongside Gemini in chat brain and settings UI |
| 31 | `a8bf35f` | `2026-11-29 22:03` | `lmn2007` | fix(ui): restore manual add task/schedule button in user mode |
| 32 | `67dc23d` | `2026-11-20 18:09` | `lmn2007` | docs(ct-log): record CT Rationale Log #19 covering alpha>=1.70 cliff, LoA-4 EWMA, and zero-dep P3 design trade-offs |
| 33 | `6f18e81` | `2026-11-20 18:05` | `lmn2007` | feat(p3.4): add Docker, docker-compose, GitHub Actions CI, and Entry 018 logs |
| 34 | `f1d08c0` | `2026-11-20 18:01` | `lmn2007` | feat(p3.3): add Focus Timer (Pomodoro -> M7), EWMA calibration card, and Web Notifications |
| 35 | `62880c5` | `2026-11-20 17:59` | `lmn2007` | feat(p3.2): add RFC 5545 .ics university timetable and Moodle/Canvas LMS importer |
| 36 | `77e975b` | `2026-11-20 17:58` | `lmn2007` | feat(p3.1): add multi-tenant HS256 JWT auth, SQLite user isolation, and CORS hardening |
| 37 | `24b32b8` | `2026-11-20 17:55` | `lmn2007` | feat(p1.3-p2): sync Testing_System v2.1 README, add alpha>=1.70 cliff stress test, and M7 EWMA calibration API |
| 38 | `78b93d7` | `2026-10-16 21:17` | `lmn2007` | Initial commit |

---

## Section 4: Lê Tiến Bình (`25125007`) — Builder 1

- **Git Username:** `ltbinh812`

| # | Commit Hash | Timestamp | Git Author | Commit Message |
| :---: | :--- | :---: | :--- | :--- |
| 1 | `02d788c` | `2026-12-11 14:43` | `ltbinh812` | fix(workbench): disambiguate same-title tray vs calendar blocks by day and side hint |
| 2 | `36fb418` | `2026-12-11 14:22` | `ltbinh812` | fix(workbench): keep displaced Week-1 unhighlighted blocks within Week 1 |
| 3 | `6d08997` | `2026-12-11 12:49` | `ltbinh812` | fix(workbench): show full multi-line task titles on left calendar blocks |
| 4 | `75a918e` | `2026-12-11 11:19` | `ltbinh812` | fix(workbench): prioritize explicit task names over stale selection and support 'phiên' splits |
| 5 | `9b3da7d` | `2026-12-11 11:11` | `ltbinh812` | fix(ui): flash exact day instance on recurring fixed-event drop collision |
| 6 | `3e6848a` | `2026-12-11 01:51` | `ltbinh812` | feat(export): add styled human-language Excel (.xlsx) and Schedule/Biorhythm PDF exports |
| 7 | `b8abc40` | `2026-12-10 23:30` | `ltbinh812` | fix(ui): keep topbar controls on single row at 100% desktop zoom |
| 8 | `baecdc4` | `2026-12-10 21:36` | `ltbinh812` | docs(demo): align Video 4 (F4) script with real Workbench UI, Highlight, and Undo flows |
| 9 | `6f81b9e` | `2026-12-10 21:36` | `ltbinh812` | test(f4): add unit, collision, Mini-Chat, and 10-step Undo UI tests |
| 10 | `bcf5b29` | `2026-12-10 21:36` | `ltbinh812` | feat(workbench): allow Mini-Chat SPLIT tool directly from left calendar blocks |
| 11 | `55b2559` | `2026-12-10 21:36` | `ltbinh812` | feat(undo): chain 10-step Undo toast, add clean Topbar Undo button, and Ctrl+Z shortcut |
| 12 | `42116ca` | `2026-12-10 21:36` | `ltbinh812` | fix(workbench): store resolvedPastBlockId in wbState and validate past deadlines |
| 13 | `71334d5` | `2026-12-02 12:46` | `ltbinh812` | fix(chat,ui,scheduler): add conflict preview modal before commit, workbench task rename, two-tier overlap displacement, and multi-task/habit fixes |
| 14 | `4e360ef` | `2026-12-01 23:48` | `ltbinh812` | fix(ui,chat,scheduler): refine highlight rules, dynamic sleep hiding, clear chat UI, forced overlap displacement, and chat/workbench fixes |
| 15 | `e5ece84` | `2026-12-01 20:41` | `ltbinh812` | fix(ui,chat,nlp): always propose 3 flexible options, split long tasks, non-editable fixed blocks, fix option/workbench highlights, and guard sleep edits |
| 16 | `1c003eb` | `2026-12-01 11:08` | `ltbinh812` | docs(readme): translate README into English |
| 17 | `d92bec6` | `2026-12-01 11:03` | `ltbinh812` | chore(ui): remove redundant topbar Fixed/Habits button |
| 18 | `5dbee01` | `2026-12-01 11:00` | `ltbinh812` | fix(ui): fix missing parenthesis in quick-add-task.js preventing app bootstrap |
| 19 | `1d13a30` | `2026-12-01 10:54` | `ltbinh812` | fix(ui,core): isolate block highlight IDs, reset pins on calendar tab, add inline fixed/sleep/habit forms & dock past bar below copilot |
| 20 | `d6494b1` | `2026-12-01 10:27` | `ltbinh812` | fix(ui): move past bar to bottom-right, add manual edit for fixed/habits, remove workbench subtitle & M7 box |
| 21 | `92f9407` | `2026-12-01 10:02` | `ltbinh812` | docs(readme): refine member table, in-app API key setup, and app startup guide |
| 22 | `9f8a75c` | `2026-12-01 09:56` | `ltbinh812` | docs(readme): structure README with team info, app overview, setup, run guide & folder tree |
| 23 | `15913b9` | `2026-12-01 09:51` | `ltbinh812` | chore(submission): trim internal planning docs, drafts, and agent artifacts for clean submission |
| 24 | `b9fa6ea` | `2026-11-30 20:00` | `ltbinh812` | feat(m5): split dual chat streams, concise biorhythm copy, rules tooltip & edge-case guards |
| 25 | `a9e4467` | `2026-11-30 19:56` | `ltbinh812` | Merge pull request #17 from TNKhanh1/v1.0-alpha-plan/read-attachments |
| 26 | `0947730` | `2026-11-30 12:45` | `ltbinh812` | making format for chatbot ouput and modifying some UI issue |
| 27 | `0234d69` | `2026-11-28 01:35` | `ltbinh812` | fix(m5): harden 7 red-team edge cases (OverloadReport, NaN/Inf/Bool guard, VI midnight/now NLP, overlap trim, M7 inspect hook) + expand to 25 tests |
| 28 | `7230af4` | `2026-11-28 01:23` | `ltbinh812` | feat(m5): implement CrossWeekPreferenceAdapter (P13), conversational LocalRepair (P8), CRUD & multi-week simulation APIs |
| 29 | `786efc9` | `2026-11-21 21:51` | `ltbinh812` | feat(ui,api): add target task duration setter, auto-delete completed tasks, remove modal timer, and humanize user-mode text |
| 30 | `8b93bae` | `2026-11-20 03:16` | `ltbinh812` | move file |
| 31 | `ba2aa41` | `2026-11-20 03:15` | `ltbinh812` | feat(testing-system): finalize Checker v2.1, FuzzGenerator v2, docs and teammate handoff |
| 32 | `e631bee` | `2026-11-17 22:52` | `ltbinh812` | Merge pull request #5 from TNKhanh1/ltbinh/ui-timeline-workbench |
| 33 | `f88d3b4` | `2026-11-17 13:12` | `ltbinh812` | wip: Milestone 2 readiness, temporal DD/MM/YYYY UI, horizontal scrubber, and Lab workbench redesign |
| 34 | `4a9d0b5` | `2026-11-16 02:30` | `ltbinh812` | feat(sync): sync Proposal/Presentation2 patterns, M1 dual-engine NL parser, and README guides |
| 35 | `c8ae039` | `2026-10-29 10:14` | `ltbinh812` | finished baseline |

---

## Section 5: Trần Nguyên Khánh (`25125019`) — Thinker 1

- **Git Username:** `TNKhanh1`

| # | Commit Hash | Timestamp | Git Author | Commit Message |
| :---: | :--- | :---: | :--- | :--- |
| 1 | `da1a38b` | `2026-12-11 20:37` | `TNKhanh1` | Merge remote-tracking branch 'origin/main' |
| 2 | `442f518` | `2026-12-11 20:36` | `TNKhanh1` | fix(export,ics): refine timetable CSV/PDF/Excel exports and preserve pins on ICS round-trip |
| 3 | `18a6b6c` | `2026-12-10 22:47` | `TNKhanh1` | fix(calendar,export): sync range navigation, preserve 7-day horizon, clear past blocks, and extend 14-day ICS export |
| 4 | `1188e79` | `2026-12-10 22:47` | `TNKhanh1` | fix(ics): deduplicate imported events, defer undo snapshot, and guard empty files |
| 5 | `f7e24ab` | `2026-12-09 22:55` | `TNKhanh1` | docs: add detailed deep-audit bugfix report for commits 33845d9..a1b48ce |
| 6 | `a1b48ce` | `2026-12-09 22:49` | `TNKhanh1` | fix(ui): fix Vietnamese weekday map in quick-add-task, single-read error body in api.js, preference_shifts message, glossary focus, and stale habit pins |
| 7 | `0bc1250` | `2026-12-09 22:48` | `TNKhanh1` | fix(core,nlp): support ordinal BYDAY in ICS parsers and convert UTC timestamps to VN_TZ consistently |
| 8 | `d93ad0b` | `2026-12-09 22:47` | `TNKhanh1` | fix(nlp): sanitize fixed_events_to_add/target_ids, strip context_router JSON fences, and pass DeepSeek key override thread-safely |
| 9 | `c9739fb` | `2026-12-09 22:46` | `TNKhanh1` | fix(chat,core): preserve avoid_windows over hidden updates, split comma FixedEvent days, and include DISRUPTION_EVENT in one-week filter |
| 10 | `aa1e8bc` | `2026-12-09 22:45` | `TNKhanh1` | fix(nlp): prevent UnboundLocalError on cyclic subtask DAG and guard invalid dates in hybrid_parser |
| 11 | `13686f8` | `2026-12-09 22:42` | `TNKhanh1` | fix(ui): restore COGNITIVE_LOAD alphas in input-drawer, align buffer preview/onboarding/calibration guards |
| 12 | `98b648e` | `2026-12-09 22:41` | `TNKhanh1` | fix(ui): guard biorhythm night pct, sleep validation, XSS escaping, and quiz auto-advance timer race |
| 13 | `57d77f3` | `2026-12-09 22:40` | `TNKhanh1` | fix(biorhythm,api): clear stale hourly_levels on LLM profile edit, forward §7.3 profile fields, sync solver-weights rhythm, and wrap midnight wake-up buffer |
| 14 | `e314d5c` | `2026-12-09 22:38` | `TNKhanh1` | fix(biorhythm): fix unplaced dict crash in reschedule-unconfirmed and align HABIT buffer summary and defaults |
| 15 | `12d164c` | `2026-12-09 22:37` | `TNKhanh1` | fix(chat,grid): fix disruption suggestion keys/title preservation, DEF-3 deferred times, tray auto-place, and 14-day bounds message |
| 16 | `ea8b083` | `2026-12-09 22:34` | `TNKhanh1` | fix(overload): cap ALLOW_SPLIT max_chunk_min and fix POSTPONE_LOWEST Week-2 progression |
| 17 | `33845d9` | `2026-12-09 22:33` | `TNKhanh1` | fix(overload): prevent SHORTEN_TASK double-buffering and guard stale target_task_id |
| 18 | `64771cf` | `2026-12-06 22:48` | `TNKhanh1` | docs: add audit report for localized bugfix commits on main |
| 19 | `827bf30` | `2026-12-06 22:45` | `TNKhanh1` | fix(ui): clamp cross-midnight block intervals in calendar hideSleepHours check |
| 20 | `6541e11` | `2026-12-06 22:45` | `TNKhanh1` | fix(nlp): parse Markdown-fenced JSON and nullable fields in doc attachment LLM fallback |
| 21 | `a669abb` | `2026-12-06 22:44` | `TNKhanh1` | fix(ui): check provider-specific env key flags and deduplicate overload option subtitle |
| 22 | `8326cff` | `2026-12-06 22:38` | `TNKhanh1` | fix(api): enforce resolve_workspace_id tenant isolation on POST /api/repair |
| 23 | `0e789fe` | `2026-12-06 22:37` | `TNKhanh1` | fix(ui): align overload modal options schema and DeepSeek status/key handling |
| 24 | `5a63e2a` | `2026-12-06 22:36` | `TNKhanh1` | fix(ui): use slotToDayIndex for hideSleepHours range and read RepairOutput.stability_score |
| 25 | `beb4171` | `2026-12-06 22:36` | `TNKhanh1` | fix(core): make ICS text unescaping single-pass and handle escaped, comma-day, and overnight export |
| 26 | `b2c4d42` | `2026-12-06 22:35` | `TNKhanh1` | fix(nlp): fix _generate_with_thinking_retry call and rate guard tracking in doc_attachment_parser |
| 27 | `9f3152c` | `2026-12-06 22:34` | `TNKhanh1` | fix(chat): replace undefined _fold with fold in offline plural deletion |
| 28 | `1f869d2` | `2026-11-30 08:26` | `TNKhanh1` | fix(merge): wire Quick Add task_suggester into GeminiRateGuard and isolate GEMINI_MODEL test env |
| 29 | `bf4209f` | `2026-11-30 01:10` | `TNKhanh1` | feat(chat,nlp): optimize Gemini API rate guard, model failover, and Definition laws |
| 30 | `88df131` | `2026-11-29 21:43` | `TNKhanh1` | Merge branch 'minhfinal' into main (PR #14: add chatbot Gemini and fix small bugs) |
| 31 | `16a9144` | `2026-11-21 23:39` | `TNKhanh1` | MVP report |
| 32 | `51e6df9` | `2026-11-18 07:01` | `TNKhanh1` | testing system |
| 33 | `64297ec` | `2026-11-17 23:52` | `TNKhanh1` | update paper and plan |
| 34 | `3324938` | `2026-11-17 22:59` | `TNKhanh1` | paper for testing system |
| 35 | `808f137` | `2026-10-28 19:42` | `TNKhanh1` | Baseline Plan (logic and algorithm) |
| 36 | `859c9c7` | `2026-10-28 18:39` | `TNKhanh1` | Proposal |

---

## Section 6: Nguyễn Trọng Tiến (`25125037`) — Thinker 3

- **Git Username:** `nttien255`

| # | Commit Hash | Timestamp | Git Author | Commit Message |
| :---: | :--- | :---: | :--- | :--- |
| 1 | `b3d4294` | `2026-11-30 09:44` | `nttien255` | fix(chat): scheduling-only scope guard for the chatbot |
| 2 | `7a03021` | `2026-11-30 09:28` | `nttien255` | fix(chat): stop Gemini drifting to flash-lite, guard AI advisory replies, add OpenAI-compatible fallback |
| 3 | `1493982` | `2026-11-28 16:05` | `nttien255` | fix(m5): one-off disruptions stay in their week, delete beats busy, "tối nay" means today (B4, B5, B8) |
| 4 | `65bcc64` | `2026-11-28 14:32` | `nttien255` | fix(m5/m7): align disruption key and adapter profile contract, evaluate convergence on a cohort |
| 5 | `acdd1f9` | `2026-11-28 11:19` | `nttien255` | feat(m4): grounded chat router with lifecycle intents, P10 DAG cycle guard and P14a attachment check |
| 6 | `a1f8c62` | `2026-11-28 11:04` | `nttien255` | docs(m4): verification audit notes for M5 + M7 Wave 1A merge |
| 7 | `2b14b9f` | `2026-11-28 11:03` | `nttien255` | merge(verification): M7 in-silico simulator & doc attachment parser (Wave 1A) |
| 8 | `b45431b` | `2026-11-28 11:03` | `nttien255` | merge(verification): M5 cross-week adaptation & local repair (Wave 1A) |
| 9 | `1e5e494` | `2026-11-21 12:42` | `nttien255` | fix(web): make week navigation view-only and add "clear all schedule" |
| 10 | `f0ec940` | `2026-11-21 12:14` | `nttien255` | feat(web): Testing_System suite picker, solver showcase tables, past-due week fix |
| 11 | `2e7a461` | `2026-11-21 11:47` | `nttien255` | fix(web): adapt Renew UI to backend v3 evaluation contract |
| 12 | `d0489b3` | `2026-11-21 11:47` | `nttien255` | Merge feat/v3-solvers-and-member-eval into main (backend v3 + Renew UI) |
| 13 | `bc978d2` | `2026-11-21 07:50` | `nttien255` | Renew UI |
| 14 | `ed3679d` | `2026-11-21 07:50` | `nttien255` | Renew UI |
| 15 | `e261e42` | `2026-11-18 20:52` | `nttien255` | Merge pull request #6 from TNKhanh1/testing-system/paper-alignment |
| 16 | `bcac08d` | `2026-11-18 11:40` | `nttien255` | Align testing plan and Testing_System with source papers |
| 17 | `3b3e7cc` | `2026-11-06 13:26` | `nttien255` | Log estimate buffer feature in team change logs and add task breakdown |
| 18 | `2093416` | `2026-11-06 13:26` | `nttien255` | Show raw estimate change in the overrun log |
| 19 | `10b5460` | `2026-11-06 13:22` | `nttien255` | Add estimate buffer tests and give the buffer gap test its missing input |
| 20 | `d3940d1` | `2026-11-06 13:22` | `nttien255` | Show estimate habit and planned duration in the workbench |
| 21 | `b3b663b` | `2026-11-06 13:22` | `nttien255` | Add estimate buffer to models and controller without touching solvers |
| 22 | `09579ac` | `2026-11-06 13:19` | `nttien255` | Add spec, plan and Mermaid diagrams for estimate buffer feature |
| 23 | `1db18ba` | `2026-10-28 20:46` | `nttien255` | Add improvement plan for UI/UX and user-facing features |

---

## Section 7: Hoàng Minh Anh (`25125001`) — Thinker 2

- **Git Username:** `hmanh0201`

| # | Commit Hash | Timestamp | Git Author | Commit Message |
| :---: | :--- | :---: | :--- | :--- |
| 1 | `75d8ccf` | `2026-12-09 15:59` | `hmanh0201` | docs(demo): update Video 7 script to match current UI flows |
| 2 | `3dca7a9` | `2026-12-07 18:54` | `hmanh0201` | fix(audit): harden cross-audit edge cases across biorhythm, ICS, repair, and overload triage |
| 3 | `c4535ab` | `2026-12-07 18:40` | `hmanh0201` | test(audit): add regression test suite for 12 localized bugfixes on main |
| 4 | `99b868d` | `2026-12-07 18:38` | `hmanh0201` | fix(api): preserve HTTPException status codes across authenticated workspace endpoints |
| 5 | `5244ae5` | `2026-12-07 18:37` | `hmanh0201` | fix(api): handle timezone-naive due and start_after timestamps in api_adapt_next_week |
| 6 | `ca75d75` | `2026-12-07 18:36` | `hmanh0201` | fix(cli,ui): register HYBRID_ALNS in main.py --solver choices and default UI solver state |
| 7 | `4d8abfb` | `2026-12-07 18:36` | `hmanh0201` | fix(ui): split comma-separated day_of_week strings when editing fixed events |
| 8 | `5d33ce5` | `2026-12-07 18:35` | `hmanh0201` | fix(ui): snapshot and restore chat edgeCase resolved state on undo |
| 9 | `c2c10d5` | `2026-12-07 18:35` | `hmanh0201` | fix(ui): preserve existing unplaced_tasks and task metadata when moving calendar blocks |
| 10 | `ec363d4` | `2026-12-07 18:35` | `hmanh0201` | fix(ui): update personal_habits frequency when applying SKIP_HABIT overload triage |
| 11 | `f7486a8` | `2026-12-07 18:35` | `hmanh0201` | fix(ui): apply repaired schedule from POST /api/repair and record undo snapshot |
| 12 | `14b84a4` | `2026-12-07 18:34` | `hmanh0201` | fix(biorhythm): demote stale peak window and skip self-penalty on weekly best focus shift |
| 13 | `1d39ce2` | `2026-12-07 18:34` | `hmanh0201` | fix(core): normalize ICS importer day, event_type, and deadline_iso fields in FixedEvent and Task |
| 14 | `01c5a3e` | `2026-12-07 18:34` | `hmanh0201` | fix(api): convert UTC Z timestamps and unescape RFC 5545 text in parse_ics_content |
| 15 | `0c7e202` | `2026-12-07 18:33` | `hmanh0201` | fix(ui): support snake_case ScheduleBlock fields in Live Focus timer |
| 16 | `f02fdad` | `2026-11-20 16:02` | `hmanh0201` | docs(handoff): add standalone V3+member_eval+P1 handoff, CT Log #18, Entry 016 and README update |
| 17 | `46d12fa` | `2026-11-20 16:02` | `hmanh0201` | feat(web): expose HYBRID_ALNS and real-time Testing_System v2.1 4-pillar health API/UI |
| 18 | `def43d3` | `2026-11-20 16:02` | `hmanh0201` | feat(member-eval): implement standalone blind human-in-the-loop evaluator (port 8010) and tests |
| 19 | `45a4979` | `2026-10-28 19:52` | `hmanh0201` | Baseline Plane (ui-ux) |
