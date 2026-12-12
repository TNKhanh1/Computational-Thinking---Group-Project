# AI Usage Declaration — Group 03 (*The Seven Dwarfs*)

**Course - Class:** Computational Thinking (`CS252`) — Class `25A01`  
**Project:** **SmartSchedule** — Personal Productivity Assistant for Automated Task & Timetable Scheduling

---

## Part 1 — Section 0: Summary of AI Tools & Rationale Across All 7 Members

| No. | Student ID | Full Name | Role | Git Username | AI Tools Used | Purpose & AI Usage Workflow | Rationale for Selection |
| :---: | :---: | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | `25125028` | **Phạm Đức Minh** | Leader | `dmkev777`, `Pham Duc Minh` | **Antigravity IDE** *(Gemini 3.x / 4.x)*<br>**Google Gemini API** *(runtime integration)* | **1. Architectural Audit & Critique:** Verified real repository code (`src/models.py`, `smartschedule/`) against proposals to expose UX/logic gaps prior to implementation.<br>**2. Specification & Coordination:** Authored UX flow specs, the `Q1–Q8` decision matrix, the 4-wave 7-member rollout plan, and 7 Vertical Slices.<br>**3. Full-Stack Implementation (BE + NLP + FE):** Built the natural-language Chat Assistant (`chat_brain.py`, `brain_executor.py`, `free_context_engine.py`), 3-field Quick Add (`task_suggester.py`, `quick-add-task.js`), Biorhythm Tab, Onboarding & `#blockModal`; synchronized `incompletePastLogs`/pins snapshots for Undo and co-audited `.ics` (`VALARM`) parsing.<br>**4. Testing & Deep Audit:** Authored isolated unit/UI test suites (`tests/logical/`, `tests/ui/`) and ran comprehensive boundary audits prior to release.<br>**5. Feature Inventory:** Compiled an 8-part technical verification inventory (`ducminh/01..08`) strictly grounded in actual source code. | `smartschedule/` has 5 tightly coupled layers (UI, Chat Agent, API/Auth, Core Solvers, NLP/LLM) governed by strict formal invariants. **Antigravity IDE** enabled AI to inspect the full repository, verify real Pydantic/SQLite schemas, and immediately run test gates (`clean_runner.py`, `pytest`, `node --check`) without breaking teammates' core solvers. Concurrently, **Gemini API** powered natural Vietnamese parsing with an offline fallback tier. |
| 2 | `25125006` | **Nguyễn Nguyễn Gia Bảo** | Builder 3 | `TrendBattles`, `Nguyen Nguyen Gia Bao` | **Antigravity IDE** *(Gemini / Claude models)*<br>**Google Gemini API** *(runtime configuration verification)* | **1. Verification & Architecture Documentation:** Built layered `verification_tests/` with `clean_runner.py`, refined the `672`-slot discrete problem formulation, and synchronized bilingual `agents/` & `docs/` hubs.<br>**2. Chat-First UI & Attachment Decomposition:** Modularized `smartschedule/` into clean packages, redesigned the Chat-First landing screen, implemented SHA-256 task tracing, attachment card UI, and the zero-cost `.pdf`/`.md`/`.txt` checklist extraction pipeline.<br>**3. 6-Stage Hybrid NLP & Context Integrity:** Co-built the 6-stage Hybrid EN–VI NLP pipeline, lightweight online context router, inclusive temporal normalizer (`CanonicalTemporalNormalizer`), conversational edit handler (`DEF-6`), and `gemini-4-hydrogen` runtime hardening.<br>**4. Solver Coordination & Behavioral Simulation:** Collaborated with Lê Tiến Bình & Nguyễn Trọng Tiến on `ergonomic_engine.py`, `HYBRID_ALNS`, and `InSilicoStudentSimulator`; built the initial `member_eval` foundation (extended with Hoàng Minh Anh) plus `200` YAML NLP test cases. | SmartSchedule spans optimization engines, bilingual translation/NLP, modular ES frontend components, and multi-tier testing. Using **Antigravity IDE** provided codebase-wide visibility, enabled conflict-free file-ownership slicing across 7 members, and allowed immediate regression verification via `clean_runner.py` and `pytest` before merging into `main`. |
| 3 | `25125032` | **Lê Minh Nhật** | Builder 2 | `lmn2007` | **Antigravity IDE** *(Gemini models)* | **1. Core Features & Security:** Built sliding `EWMA` time calibration (`calibration.py`), multi-tenant HS256 JWT authentication, initial `.ics` importer (`ics_importer.py`), Focus Timer, Docker, and GitHub Actions CI.<br>**2. Baseline UI & Chat/Calendar UX:** Integrated DeepSeek API alongside Gemini, initialized `undo-history.js` & chat persistence, built collapsible overdue/unscheduled task bars, fixed the live red now-line, and preserved pinned blocks inside `ergonomic_engine.py`.<br>**3. Vietnamese Comprehension & Biorhythm Rules:** Added reasoning-first schema outputs, habit deduplication, partial-batch deferral on schedule collision, and the 15-minute post-wake buffer rule.<br>**4. Testing & Documentation:** Ran `alpha >= 1.70` stress tests, authored the 42-case Vietnamese chatbot benchmark plus UI tests, and wrote `USER_GUIDE.md` alongside test `.ics` fixtures (aligned with `38` commits on `main`). | Required an AI environment capable of reasoning across Python FastAPI, SQLite, Docker/CI, and Vanilla JS simultaneously. Using **Antigravity IDE (Gemini models)** accelerated exact specification work (`HS256 JWT`, `RFC 5545 .ics`, 24h SVG plots) while validating every incremental change via `pytest` and `node --check` for clean branch integration. |
| 4 | `25125007` | **Lê Tiến Bình** | Builder 1 | `ltbinh812` | **Gemini Web** *(Theoretical Critique & Review)*<br>**Antigravity IDE** *(Gemini models)* | **1. Independent Formulation & Edge-Case Critique (Gemini Web):** Selected the `672/1344`-slot discrete grid, 4 baseline solvers (`EDF`, `LST`, `WSPT`, Branch-and-Bound), Lexicographic Anti-Goodhart ranking, Plant-a-Witness generation, and Bayes–EWMA shrinkage; challenged hypotheses on Gemini Web to uncover mathematical blind spots before coding.<br>**2. Reasoning-First Validation & Implementation (Antigravity):** Stated architectural assumptions, complexity bounds, and 4-stage plans for AI evaluation before building Baseline solvers, `Testing_System Checker v2.1` + `FuzzGenerator v2`, ergonomic kernel enhancements, `CrossWeekPreferenceAdapter`, and `LocalRepairEngine`.<br>**3. UX Mechanics & Collision Design (Antigravity):** Specified the `2/3–1/3` Manual Workbench layout, two-tier collision model (hard-block with per-day-slot red flash vs Week-1 soft-shift with conflict preview modal), bidirectional Mini-Chat, 10-step Undo (`resolvedPastBlockId` + `Ctrl+Z`), single-row Topbar at `100%` zoom, and human-language Excel/PDF exports before delegating code generation.<br>**4. Adversarial Testing, Red-Teaming & Output Auditing:** Defined Red-Team vectors (`NaN/Inf/Bool`, Vietnamese midnight parsing), 2–4 difficulty-tiered sample inputs, Gemini API long-chat context compression, live `100%` zoom acceptance testing, and final `README.md` auditing. | **1. Separating Theoretical Critique from Implementation:** Used **Gemini Web** to stress-test mathematical soundness and edge-case assumptions without codebase noise, moving to **Antigravity** only once the logic was locked.<br>**2. Maintaining Full Design Authority Across Layers:** Tight coupling across solvers, FastAPI, SQLite, and the Workbench meant using **Antigravity IDE** as an evaluator and spec-guided implementer preserved module boundaries, automatically ran `pytest` and JS syntax checks, and verified behavior end-to-end. |
| 5 | `25125019` | **Trần Nguyên Khánh** | Thinker 1 | `TNKhanh1` | **Antigravity IDE** *(Plan Mode, multi-file audits)* | **1. Literature Grounding & Verification Framework:** Cross-referenced academic papers to structure `Testing_System` and standardize Proposal/MVP documentation.<br>**2. Chatbot API Optimization & Rule Enforcement:** Designed `GeminiRateGuard`, model failover policies, and strict separation of deterministic scheduling definitions from free-form LLM replies.<br>**3. Comprehensive System Audits (2 Rounds):** Audited repository-wide diffs and co-patched edge cases across `.ics` (`BYDAY`, `UTC -> VN_TZ`), overload triage, biorhythm alignment, XSS, and API authorization.<br>**4. Multi-View Calendar & Import/Export Polish:** Completed `1/3/5/7`-day navigation, overnight sleep hiding, coordinated landscape A4 PDF schedule prints, workbook overview sheets in `.xlsx`, fixed `Export failed (400)`, and implemented lossless `.ics` pin round-tripping. | Needed an AI tool capable of holding large multi-file project context, enforcing **Plan Mode** constraint gates before modifying code, immediately verifying test outcomes after edits, and safely resolving Git merge conflicts in a 7-person team. |
| 6 | `25125037` | **Nguyễn Trọng Tiến** | Thinker 3 | `nttien255` | **Claude Code** *(Plan Mode on repo)*<br>**Claude Plan** *(Independent Verification)* | **1. Estimate Buffer Spec & Implementation:** Authored specs, diagrams, and *Planning Fallacy* multipliers from `models` through `controller` and Workbench without touching core solvers.<br>**2. `Testing_System` Alignment & UI Modularization:** Aligned `Testing_System` metrics with source papers; modularized ES frontend (`Renew UI`) with a suite picker and solver comparison table.<br>**3. Cross-Branch Independent Auditing:** Acted as independent reviewer auditing the Cross-Week Adaptation (Lê Tiến Bình) and In-Silico Simulator (Nguyễn Nguyễn Gia Bảo) integrations against 5 mathematical invariants.<br>**4. Grounded Chat Router, Local Repair Coordination & LLM Stability:** Built the *Grounded Chat Router*, DAG cycle detection, coordinated disruption business rules (`delete beats busy`, live time anchor) atop `LocalRepairEngine`, prevented `-lite` model lock-in, hardened `Scope Guard`, and added OpenAI-compatible fallback. | Needed an agent operating directly on a multi-module repo capable of running `pytest` for self-verification and enforcing *Plan Mode* review before edits. Used **Claude Plan** as an independent "second reader" to expose cross-branch contract mismatches without authoring the implementation itself. |
| 7 | `25125001` | **Hoàng Minh Anh** | Thinker 2 | `hmanh0201` | **Antigravity IDE** *(Multi-step reasoning)* | **1. Spec & Design Prior to Coding:** Surveyed team Git branches, authored *Master Plan & Tech Spec* for overload triage, and defined commercial-grade quality invariants.<br>**2. Codebase Comprehension & Tracing:** Traced code evolution across incremental releases to synchronize FastAPI backend routes, solvers, JS UI, and SQLite state.<br>**3. Plan-Driven Subsystem Implementation:** Built the blind evaluation utility `member_eval` (port `8010`), real-time 4-pillar `Testing_System v2.1` API/UI monitor, exposed `HYBRID_ALNS` across UI/CLI, and wired daily execution check-ins (*Actual-Time Check-in*) + Overload Triage (`O1–O4`).<br>**4. Independent Verification & Cross-Auditing:** Authored *Test-Before-Fix* reproduction tests, a 12-bug local regression suite, and co-led Round-2 cross-audits covering `.ics`, biorhythm, and Undo.<br>**5. Handoff Docs & Runtime Environment:** Produced self-contained handoff docs (`HANDOFF_V3_MEMBER_EVAL_AND_P1.md`), configured `.venv`, and verified full scenarios live in browser. | **1. Project-Wide Context Fidelity:** SmartSchedule couples multiple layers, making direct repository and Git branch inspection far safer than snippet copy-pasting.<br>**2. Closed-Loop Execution:** Running `git`, `pytest`, diagnostic scripts, and local FastAPI directly verified real runtime behavior.<br>**3. Plan → Test → Implement → Audit Discipline:** Enforced read-only survey phases, test-first bug confirmation, and clean ownership boundaries across all 7 members. |

---

## Part 2 — Full AI Prompt Logs (Section 1 → Section 7)

### Section 1: Phạm Đức Minh (`25125028`) — Leader

- **AI Tools Used:** **Antigravity IDE** *(Gemini 3.x / 4.x)* and **Google Gemini API** *(integrated at runtime)*

#### 1.1. AI Workflow & Output Verification

In this project, I operated AI as a tightly governed engineering collaborator following a closed-loop workflow across **6 strategic pillars**:

**6 Strategic Pillars When Working with AI:**

1. **Codebase Verification Before Design (*Verify-Before-Build*)**
   - Before requesting any new implementation, I always required AI to **read existing source code** and cross-check it against proposal documents to distinguish what genuinely ran in code from what only existed on paper.
   - **Concrete Example (Week 4):** When auditing `Baseline_Plan` against the baseline codebase, I challenged AI regarding the *Planning Fallacy* buffers ($\times 1.2 / \times 1.35$). AI had to extract concrete evidence from `group03-smartschedule-baseline/src/models.py` proving that the baseline deliberately disabled buffers on normal task creation (enabling them only for simulation scenario `T05`). Based on that finding, I decided to activate the $\times 1.2$ buffer directly inside Student Mode's task-creation flow.

2. **Spec-Driven Thinking & Decision Gates (Proposing Complete Logic Before Coding)**
   - Rather than letting AI guess UX flows, I drafted complete end-to-end user journeys, edge cases, and BE–FE contracts across 3 core design specs before coding:
     - `docs/app_flow_and_feature_decisions.md`: Specified **7 End-to-End flow clusters** and an **8-question Decision Matrix (`Q1–Q8`)** with pros/cons for team consensus.
     - `docs/unified_team7_plan.md`: Partitioned development into **4 rolling Waves (full-stack BE + FE per wave)** across all 7 members to avoid file collisions or API contract drift.
     - `docs/solo_vibe_execution_plan.md`: Sliced the system into **7 Vertical Slices**, each running from Backend → Frontend → Browser verification.
   - Whenever AI asked back on ambiguous options (e.g., Week 4 Lab vs Student layout, whether DB persistence was needed yet, UI styling), I issued firm architectural choices (*Dual-Mode Switch*, *in-memory state for the first sprint*, *minimalist UI*) to lock scope prior to code generation.

3. **Invariant Rules Block in Prompts (*Invariant Prompting*)**
   - To prevent AI from ever modifying core scheduling solvers or breaking the official grading test suite, I designed a **4-Invariant Rules Block** appended to every implementation prompt *(referenced in `1.2` as `Dán Khối 4 Luật Bất Biến`)*:

   ```text
   MANDATORY RULES WHEN CODING IN THIS REPO:
   1. Do NOT modify smartschedule/core/solvers/* or Testing_System/*.
   2. Do NOT remove existing DOM IDs in smartschedule/ui/index.html.
   3. Wire real Backend <-> Frontend paths and real solvers (no fake mocks);
      heavyweight libraries (Vision/PDF/NLP) must lazy-import inside functions (RAM < 350 KB).
   4. After edits, run and confirm green status on all 3 commands before reporting completion:
      - python -B tests/clean_runner.py --pass
      - python -B -m pytest -c environments/pyproject.toml v1.0-alpha-plan/Testing_System/tests -q
      - node --check smartschedule/ui/app.js
   ```

4. **Context Governance & Git Checkpoint Discipline**
   - **Per-Slice Session Isolation:** Each major feature cluster or Vertical Slice ran in a clean session (or via `/compact`) to prevent stale context bleed from earlier edits.
   - **2-Round Rule & Rollback:** Whenever AI caused cascading regressions across two fix attempts, instead of patching on top, I reverted to the cleanest Git checkpoint (`git checkout -- .`) and decomposed the task further.
   - **Atomic Commits During Audits:** During final hardening (`2026-12-10`), each boundary-bug cluster was isolated into clean, purposefully scoped atomic commits for straightforward diff inspection and selective reverts.

5. **Multi-Layer Output Verification & Systematic Deep Audit**
   - Every feature completed with AI passed through **3 mandatory verification gates**:
     1. **Isolated Unit & Journey Tests per Module:** Required AI to write dedicated tests covering owned components (`test_chat_brain.py`, `test_free_context_engine.py`, `test_profile_habit_chat.py`, `test_slice1_bugfixes.py`, `test_task_suggester.py`, `test_biorhythm_tab.py`, `test_ui_v3_endpoints.py`, `test_v1_alpha_user_journeys.py`).
     2. **System-Wide Regression Gate:** Executed full regressions via `tests/clean_runner.py --pass` (**292/292 passed**), `Testing_System/tests` (**39/39 passed**), and syntax checks across all modified JS modules via `node --check`.
     3. **Manual Browser Exception Testing (`http://127.0.0.1:8000`):** Manually verified live edge cases: `Ctrl + F5` state/chat persistence, past-time slot rejection, dragging over sleep/meal bounds, sleep `< 6` hours, out-of-scope prompts (`Scope Guard`), and duplicate habit safeguards (`DEF-6`).

**6. Division of Contribution: Human (Phạm Đức Minh) vs AI:**

| Dimension | Human Contribution (Phạm Đức Minh) | AI Contribution (Antigravity / Gemini) |
| :--- | :--- | :--- |
| **Problem Framing & UX** | Identified baseline Lab UI clutter; proposed Student Mode, Real-Time default start, 30s Onboarding, 3-field Quick Add, 1-click Smart Triage, `#blockModal` 3-slot move suggestions, and relocating the Disruption button to the topbar. | Analyzed legacy UI bottlenecks in detail and proposed corresponding HTML/CSS layouts. |
| **Architecture & Constraints** | Locked the `Dual-Mode Switch`, `Q1–Q8` matrix, 4-Wave & 7 Vertical-Slice plan, and defined the **4 Mandatory Invariants** safeguarding `solvers/*` and `Testing_System/*`. | Cross-read the repo to align schemas across Python/FastAPI/SQLite and JS state (`state.js`), preserving DOM ID compatibility. |
| **Business Logic & Edge Cases** | Directed anti-past rules (`PAST_TIME`), `DEF-1..DEF-6` distinctions, anti-hallucination constraints, habit deduplication, 6–16h sleep bounds, and 14-day horizon handling without `% 7` wrap-around. | Implemented detailed logic in `chat_brain.py`, `brain_executor.py`, `task_suggester.py`, `render-biorhythm.js`, and frontend JS modules. |
| **Testing & Deep Audit** | Defined practical manual test scenarios (Chat Assistant, Quick Add happy + exceptional flows), reproduced Copilot scroll bugs, List hover inversion, chat clear bugs, and 7-week grid issues in browser, and mandated a full codebase Deep Audit. | Generated 8 automated `pytest` suites, statically audited source code to uncover 27 boundary bug clusters (`2026-12-10`), and ran post-fix regressions. |
| **Technical Documentation** | Defined the 8-part inventory structure and verified E2E user workflows against live UI behavior. | Compiled code-grounded specifications into `ducminh/01..08`, `ducminh.md`, `Week4DucMinh.md`, and `AIWeek4.md`. |

#### 1.2. Representative Prompt Logs (Full Prompt Log — 69 Prompts)

> **Transparency Note:** The log below compiles **69 representative prompts** across the features I led (preserved verbatim in their original Vietnamese phrasing where written in Vietnamese, while categorizing each prompt's scope and summarizing verified outcomes in English).

##### Topic 1: Ideation, Gap Analysis & Product Flow Design (`P01` – `P12` · 12 Prompts)

- **`P01`** `[Short · Week 4]`  
  > Theo nhận định ban đầu của tôi, `group03-smartschedule-baseline` hiện thiên về giao diện thử nghiệm thuật toán hơn là ứng dụng sinh viên dùng hằng ngày. Hãy đọc toàn bộ mã nguồn để thẩm định nhận định này, chỉ ra các điểm nghẽn UX/ràng buộc cốt lõi trước khi tôi đề xuất luồng Student Mode.
  - **Result:** Identified 5 bottlenecks in the baseline Lab UI (raw 672-slot matrix, 196 sleep slots causing visual clutter, 8-field input form, missing $\times 1.2$ buffer, and lack of check-in/pinning).

- **`P02`** `[Short · Week 4]`  
  > Tôi nghi ngờ công thức buffer $\times 1.2$, $\times 1.35$ trong `Baseline_Plan` và `T05` chưa được nối vào luồng tạo task thường trên UI. Hãy kiểm tra mã nguồn thật để xác nhận giả thiết này.
  - **Result:** Verified via `src/models.py` that the baseline intentionally disabled buffers during normal task creation (`T_planned = round_up_to_15(T_estimate)`), enabling them only in scenario `T05`.

- **`P03`** `[Medium · Week 4]`  
  > Lập luận của tôi là giao diện sinh viên hằng ngày phải gọn nhẹ, ít nút và tách bạch khỏi chế độ Lab chấm điểm cũ để không làm hỏng cấu trúc kiểm định. Hãy phản biện các lựa chọn kiến trúc (Dual-Mode Switch, lưu trữ tạm thời, phong cách tối giản) để tôi chốt phạm vi trước khi triển khai.
  - **Result:** AI outlined 3 architectural decision points (Dual-Mode Switch, temporary in-memory storage vs DB, minimalist styling) for my formal approval prior to implementation.

- **`P04`** `[Short · Week 4 Design Lock]`  
  > Chốt 3 điểm bạn vừa hỏi nhé:
  > 1. Đồng ý Dual-Mode Switch tách Student Mode với Lab Mode.
  > 2. Cho phép F5 mất dữ liệu trong sprint này, chưa cần DB local.
  > 3. Theo minimalist style. Triển khai luôn đi.
  - **Result:** Locked Week 4 sprint scope and authorized AI to scaffold `#studentAppLayout`.

- **`P05`** `[Detailed · Flow Architecture]`  
  > Mình muốn chuẩn hóa lại toàn bộ luồng trải nghiệm của SmartSchedule trước khi chia cho nhóm 7 người làm. Hãy dựa trên những gì `smartschedule/` đang có sẵn để viết một bản đặc tả hoàn chỉnh gồm:
  > - Sơ đồ tổng quan End-to-End bằng Mermaid (từ nhập chat/ảnh/file → so sánh 3 Option tô xanh/làm nhạt + lý do → Reject sang Tab 2 kéo thả → Split/Merge & Copilot `<` → thực thi, thanh Progress, nhắc giờ 30p/0p → khay việc quá khứ `^` → Settings trọng số & Review tuần `+X%/-Y%`).
  > - Một bảng câu hỏi chốt phương án (`Q1–Q8`) có sẵn phân tích ưu/nhược điểm và phương án Recommended để cả team tick chọn. Xuất ra `docs/app_flow_and_feature_decisions.md`.
  - **Result:** Produced the backbone specification `docs/app_flow_and_feature_decisions.md` (333 lines) for team alignment.

- **`P06`** `[Medium · 7-Member Coordination]`  
  > Dựa trên `app_flow_and_feature_decisions.md` và nền Wave 1A/1B đang xanh 274 tests trên `main`, hãy lập kế hoạch làm việc cuốn chiếu 4 Đợt cho cả 7 thành viên theo vai trò từng phân hệ. Mỗi Đợt phải nêu rõ phần việc BE+FE trọn gói, tiêu chí test thật trên web và phân công vai trò sao cho không ai dẫm chân vào cùng file của nhau.
  - **Result:** Created `docs/unified_team7_plan.md` defining 4 rolling Waves and non-overlapping per-member responsibilities.

- **`P07`** `[Detailed · Vertical Slices Plan]`  
  > Tổng hợp kế hoạch triển khai thành 7 lát cắt dọc (`Vertical Slices`) từ `bản thử nghiệm alpha` đến tính năng Review tuần, để một người cầm trịch cũng có thể dẫn dắt AI build tuần tự từ BE → FE → Test thật mà không bị vỡ code. Kèm sẵn quy tắc tách phiên chat, rollback sau 2 vòng kẹt bug, và khối 4 Luật Bất Biến để dán vào mọi prompt sau này.
  - **Result:** Created `docs/solo_vibe_execution_plan.md` organizing 7 Vertical Slices and the 4-Invariant Rules Block.

- **`P08`** `[Medium · Smart Triage Chat Design]`  
  > Lập luận của tôi là không nên ép người dùng chọn 3 phương án mỗi lần nhắn chat nếu họ đã chốt rõ khung giờ trống, nhưng cũng không được xếp bừa khi thiếu dữ liệu. Hãy thẩm định mô hình Smart Triage (`AUTO_APPLIED` kèm Hoàn tác vs `PROPOSE_OPTIONS` 3 phương án + Đề xuất thêm) xem có gây xung đột luồng không rồi mới cài đặt.
  - **Result:** Finalized the `AUTO_APPLIED` vs `PROPOSE_OPTIONS` branching model in `handlers.py` and `schedule_options.py`.

- **`P09`** `[Medium · Quick Add Design]`  
  > Để bỏ form nhập 8 trường rườm rà, tôi chốt thiết kế `+ Thêm việc` tối giản 3 trường (Tên việc, Thời lượng với quick pills, Hạn chót) kết hợp nút **Gợi ý AI** quét slot thật trả 3 phương án (gắn badge `Tách N buổi` nếu $\ge 150$p). Hãy đánh giá xem khi bỏ trống thời lượng/hạn thì bước quét slot có vi phạm giờ ngủ không rồi mới triển khai cùng `task_suggester.py`.
  - **Result:** Defined the architecture pairing `task_suggester.py` with `quick-add-task.js`.

- **`P10`** `[Medium · #blockModal Redesign]`  
  > Hộp thoại chi tiết `#blockModal` hiện thiếu thông tin kiểm soát. Theo thiết kế tôi định hình, cần hiển thị đủ metadata, nút hoàn thành / chưa xong và tích hợp "Gợi ý 3 khung giờ dời lịch" quét từ `TimeGridManager` (khóa giờ ngủ, lịch cố định, `now_slot`); hãy kiểm tra tính nhất quán hợp đồng API trước khi cài đặt.
  - **Result:** Designed the revamped `#blockModal` UI and `POST /api/blocks/suggest-moves` API contract.

- **`P11`** `[Short · Topbar UI Optimization]`  
  > Nút "Báo bận đột xuất" hiện nằm hơi khuất khiến người dùng dễ bỏ sót thao tác khẩn cấp; cần chuyển nút này lên thanh tiêu đề topbar cạnh nút `Cảm nhận tuần` cho cân đối.
  - **Result:** Updated topbar button layout in `smartschedule/ui/index.html`.

- **`P12`** `[Short · List Tab Redesign]`  
  > Ở Tab Danh sách việc, bỏ bớt nút Hoàn thành lặp lại trên từng dòng đi, cho phép bấm thẳng vào cả dòng task để mở Chi tiết, và gom các việc đã hoàn thành vào bộ lọc `Quá khứ` thay vì xóa mất dấu vết.
  - **Result:** Finalized behavioral design for `render-list.js` and `state.completedHistory`.

##### Topic 2: Concept Explanations, Technical Mechanisms & Architecture Verification (`P13` – `P22` · 10 Prompts)

- **`P13`** `[Short · Core Grid]`  
  > Trình bày rõ cơ chế đánh chỉ số slot của `TimeGridManager` (`672` slots cho 7 ngày và `1344` slots cho 14 ngày), cách hàm `slotToDayIndex` quy đổi và kiểm tra các điểm giới hạn biên.
  - **Result:** Clarified slot $\leftrightarrow$ day/hour mapping across 7-day and 14-day horizons to pinpoint hardcoded `672` or `% 7` wrapping hazards.

- **`P14`** `[Medium · Buffer Formulas]`  
  > Cho mình bảng đối chiếu chính xác các chế độ tính đệm thời gian (`COGNITIVE_LOAD`, `HABIT`, `NONE`) giữa Backend Python (`models.py` / `biorhythm_advisor.py`) và Frontend (`utils.js` `computeBufferPreview`). Có chỗ nào UI và Solver đang làm tròn hoặc lấy hệ số `alpha` khác nhau không?
  - **Result:** Uncovered misalignment between `HABIT` (`1.00 / 1.10 / 1.25`) and `COGNITIVE_LOAD` (`1.20 / 1.35`) in UI vs Backend and aligned both to a single contract.

- **`P15`** `[Short · Invariant Solvers]`  
  > Vì sao không được sửa trực tiếp các file trong `smartschedule/core/solvers/*` mà chỉ truyền `pinned_blocks` và `avoid_windows` từ ngoài vào? Giải thích tác động lên bộ chấm `Testing_System v2.1`.
  - **Result:** Clarified the formal grading boundary: hard constraints `H1–H5` and benchmarks `P1–P4 / ICEE` depend directly on the 6 reference solvers.

- **`P16`** `[Medium · 4-Layer Chat Architecture]`  
  > Vẽ lại luồng đi của một câu chat tiếng Việt từ lúc gọi `POST /api/chat` đến lúc trả JSON cho UI: qua những tầng nào (`scope_guard`, `context_router`, `chat_brain`, `brain_executor`, fallback offline `free_context_engine`) và khi nào nó chuyển từ LLM sang offline?
  - **Result:** Mapped the complete 4-layer chat routing pipeline for test scenario design and `05_chat_agent_intents_gatekeepers.md`.

- **`P17`** `[Short · DEF-1..DEF-6 Guardrails]`  
  > Tóm tắt nhanh mục đích của 6 luật phòng vệ `DEF-1` đến `DEF-6` và `Scope Guard` trong cụm chat, kèm ví dụ câu chat nào sẽ kích hoạt từng luật.
  - **Result:** Standardized a mapping table of all 6 defensive guardrails for exception testing and E2E acceptance verification.

- **`P18`** `[Medium · Atomicity & Pending Draft]`  
  > Trong `brain_executor.py`, nếu một câu chat yêu cầu vừa thêm task mới vừa sửa task cũ nhưng bước thứ hai bị xung đột hoặc lỗi validation thì xử lý rollback nguyên tử thế nào? Còn `pending_draft` lưu trạng thái hỏi bổ sung nhiều lượt ở đâu?
  - **Result:** Verified snapshot rollback semantics in `brain_executor.py` and the `pending_draft` lifecycle in `handlers.py`.

- **`P19`** `[Short · Undo & SQLite Sync]`  
  > Cơ chế Undo 10 bước trong `undo-history.js` đang snapshot những trường nào của `state`? Nếu hoàn tác một thao tác vừa chạy xong thì có đồng bộ lại xuống SQLite qua `/api/state` không?
  - **Result:** Audited snapshot fields in `undo-history.js` (exposing missing `incompletePastLogs` and `edgeCaseBanner` fields addressed in the subsequent audit).

- **`P20`** `[Short · RFC 5545 .ICS Standard]`  
  > Khi nhập file `.ics` chứa block `VALARM` lồng bên trong `VEVENT` hoặc sự kiện cả ngày (`VALUE=DATE`), vì sao parser có thể đọc nhầm giờ `TRIGGER` hoặc ra khung `00:00–00:00`?
  - **Result:** Pinpointed root causes so fixes could be synchronized across both `ics_importer.py` and `v3_services.py`.

- **`P21`** `[Short · Auth & Ephemeral Secret]`  
  > Tôi nghi ngờ nếu bật `AUTH_REQUIRED=true` mà thiếu `SECRET_KEY` trong `.env` thì `smartschedule/api/auth.py` đang dùng khóa mặc định kém an toàn. Hãy kiểm tra và đánh giá lỗ hổng bảo mật này trước khi đề xuất bản vá.
  - **Result:** Exposed the risk of static default secrets and transitioned to a safer ephemeral per-process secret mechanism.

- **`P22`** `[Short · 14-Day Horizon]`  
  > Nếu người dùng mở chế độ 14 ngày mà ở `utils.js` hàm quy đổi deadline lại dùng phép chia lấy dư `% 7`, chuyện gì xảy ra với các việc hạn vào tuần sau hoặc tuần thứ 3?
  - **Result:** Confirmed the `% 7` Week-1 wrap bug, leading to returning `null` for deadlines beyond the 14-day horizon.

##### Topic 3: Spec-Driven Feature Implementation (`P23` – `P36` · 14 Prompts)

- **`P23`** `[Detailed · Week 4 Student Mode]`  
  > Triển khai Student Mode vào `group03-smartschedule-baseline/web/index.html` và `app.js` theo đúng 3 quyết định đã chốt:
  > - Thanh header có pill chuyển qua lại giữa `[Chế Độ Sinh Viên (Gọn)]` và `[Chế Độ Lab (Benchmark)]` không ảnh hưởng logic Lab cũ.
  > - Bên trong `#studentAppLayout` có 3 góc nhìn: Lịch tuần gọn (ẩn slot ngủ mặc định), Hôm nay (Now & Next), và Hàng đợi việc.
  > - Modal thêm việc tối giản 3 trường có tính trực tiếp hệ số buffer $\times 1.2$, hỗ trợ Ghim (`pinnedBlocks`), Đánh dấu xong (`doneBlocks`) và nút giải thích "Vì sao xếp vào giờ này?".
  - **Result:** Completed Week 4 Student Mode (+1,033 lines), verified stable across both modes.

- **`P24`** `[Detailed · Slice 1: Real-Time & Onboarding]`  
  > Thực hiện phần mở đầu của Slice 1: chuyển lịch khởi tạo mặc định sang tuần thực tế hiện tại (`Real-Time`) thay vì nạp cứng dữ liệu benchmark. Tạo màn hình Onboarding 30s (`onboarding.js`, `onboarding.css`) cho phép người dùng mới chọn bắt đầu tuần trống ngay, chỉ hiện nút reset dữ liệu mẫu khi bật Developer Mode, và bổ sung vạch thời gian thực trên lưới lịch.
  > *(Dán Khối 4 Luật Bất Biến)*
  - **Result:** Created `onboarding.js` and `onboarding.css`, updating `state.js`, `utils.js`, and `app.js` to keep new user workspaces clean.

- **`P25`** `[Detailed · LLM-First Gemini 3.x Chat Assistant]`  
  > Xây dựng bộ lập kế hoạch hội thoại `ChatBrainPlan` trong `smartschedule/nlp/chat_brain.py` và bộ thực thi xác định `brain_executor.py`:
  > - Hỗ trợ Gemini 3.x (`gemini-3.5-flash` mặc định), truyền ngữ cảnh giờ hiện tại, lịch 14 ngày, các việc đang xếp, sự kiện cố định, việc unplaced và 8 lượt hội thoại gần nhất.
  > - Hỗ trợ đủ 9 nhóm hành động có cấu trúc (`ADD_TASKS`, `ADD_FIXED_EVENT`, `UPDATE_TASK`, `DELETE_ITEM`, `COMPLETE_TASK`, `REPORT_DISRUPTION`, `UPDATE_PROFILE`, `QUERY_OR_CHAT`, `ASK_CLARIFICATION`).
  > - Thêm `GET /api/chat/status`, `POST /api/chat/config` để nhập & xác thực `GEMINI_API_KEY` trực tiếp từ UI Settings kèm phân loại lỗi rõ ràng.
  > *(Dán Khối 4 Luật Bất Biến)*
  - **Result:** Completed the LLM-first core of the Chat Assistant supporting 9 structured actions and in-app key management endpoints.

- **`P26`** `[Medium · Offline Chat Fallback]`  
  > Trường hợp người dùng chưa nhập API key hoặc mạng/quota Gemini gặp sự cố, không được để Chat bị liệt. Hãy hoàn thiện tầng fallback offline gồm `free_context_engine.py` (bóc tách phủ định `avoid_windows`, `prerequisite_hint`, lazy-load nhẹ RAM) và `profile_habit_chat.py` (chat đổi giờ ngủ $\ge 6$h và thêm/sửa thói quen) nối vào `context_router.py`.
  > *(Dán Khối 4 Luật Bất Biến)*
  - **Result:** Enabled smooth Offline fallback operation while enforcing all core safety constraints.

- **`P27`** `[Medium · Anti-Past & 1-Click Overload Triage]`  
  > Nâng cấp `edge_cases.py`, `handlers.py` và `chat-assistant.js`:
  > 1. Tách rạch ròi `PAST_TIME` với `DEADLOCK`: chặn đặt lịch hoặc kéo hạn chót về thời điểm đã trôi qua ngay từ parser/handler và input drawer.
  > 2. Khi thêm việc bị kẹt chỗ, luôn ưu tiên đưa cảnh báo xung đột lên `reply_vi` trước thay vì báo "đã thêm thành công".
  > 3. Làm cơ chế gỡ kẹt (`handleApplyChatOverloadOption`) 1 chạm ngay trong khung chat: bấm chọn phương án → giải lại lịch → đổi thẻ cảnh báo cũ sang badge xanh `Đã xử lý gỡ kẹt` để không bấm trùng, rồi đẩy tin xác nhận vào luồng chat.
  > *(Dán Khối 4 Luật Bất Biến)*
  - **Result:** Eliminated false deadlocks and enabled one-click overload triage resolution directly inside chat bubbles.

- **`P28`** `[Medium · Unplaced Tasks & 10-Step Undo]`  
  > Phối hợp mở rộng trên nền khung `undo-history.js` sẵn có (do Lê Minh Nhật khởi tạo ban đầu) để lưu tối đa 10 snapshot trạng thái toàn app, gắn nút `Hoàn tác` trên Toast cho đồng bộ với các thao tác xóa, dời, hoàn thành, đổi thời lượng và gỡ kẹt (sau đó Lê Tiến Bình sẽ tiếp tục hoàn thiện cho Bàn xếp lịch thủ công). Đồng thời hiển thị rõ các việc chưa xếp được lên lịch ở 2 nơi: chip trên lịch (`render-calendar.js`) và mục `Việc chưa xếp được lên lịch` trong Danh sách việc (`render-list.js`) kèm nút `Sửa` và `Xóa` tại chỗ.
  > *(Dán Khối 4 Luật Bất Biến)*
  - **Result:** Enhanced `undo-history.js` and delivered visual controls for managing `unplaced_tasks`.

- **`P29`** `[Detailed · #blockModal & Suggest Moves]`  
  > Thiết kế lại hoàn toàn hộp thoại chi tiết task `#blockModal` (`modals.js`) và viết thêm endpoint gợi ý dời lịch:
  > - Backend: Viết `ScheduleController.suggest_block_moves` trong `core/controller.py` và `POST /api/blocks/suggest-moves` trong `api/app.py` quét `TimeGridManager` tối đa 14 ngày (tránh giờ ngủ, sự kiện cố định, block khác và `now_slot`) để đề xuất tối đa 3 khung giờ trống thay thế hợp lệ.
  > - Frontend: Bấm vào bất kỳ block nào trên lịch sẽ xem được đủ thông tin, chọn dời nhanh theo 3 gợi ý, sửa thời lượng hoặc đánh dấu hoàn thành/chưa xong.
  > *(Dán Khối 4 Luật Bất Biến)*
  - **Result:** Verified `/api/blocks/suggest-moves` and the redesigned `#blockModal` using real slot availability.

- **`P30`** `[Detailed · 3-Field Quick Add & Task Suggester]`  
  > Triển khai **tính năng Thêm việc nhanh (Quick Add) + AI gợi ý tách buổi**:
  > - Backend (`smartschedule/nlp/task_suggester.py` + endpoint gợi ý trong `api/app.py`): Khi người dùng chỉ nhập tên việc, phân tích quỹ slot trống thật trên lịch để đề xuất 3 phương án thời lượng/hạn chót khác nhau; với phương án sâu $\ge 150$ phút tự động chia chuỗi phiên liên tiếp (`Tách N buổi`), kèm nút làm mới gợi ý.
  > - Frontend (`quick-add-task.js`): Form 3 trường có quick pills thời lượng (`30/45/60/90/120p`) và quick pills hạn chót (`Hôm nay / Ngày mai / Cuối tuần / Không hạn`), giữ đầy đủ validation trống tên và deadline quá khứ.
  > *(Dán Khối 4 Luật Bất Biến)*
  - **Result:** Completed `task_suggester.py` (+884 lines) and `quick-add-task.js` (+481 lines).

- **`P31`** `[Medium · Quick Add — Fixed Events & Habits]`  
  > Ngay trong modal thêm việc / quản lý lịch của tính năng Thêm việc nhanh, bổ sung 2 tab gọn:
  > - Tab **Lịch cố định**: Có nút `+ Thêm nhanh 3 bữa ăn` (Sáng/Trưa/Tối), kiểm tra không cho phép đặt lịch cố định đè lên giờ ngủ, và chặn chỉnh giờ ngủ dưới 6 tiếng hoặc trên 16 tiếng.
  > - Tab **Thói quen**: Có 4 Preset 1 chạm (`Thể dục`, `Đọc sách`, `Ngoại ngữ`, `Giãn cơ`), cho chọn tần suất/buổi ưu tiên, và đảm bảo khi chat cập nhật `né Thứ 5` thì sửa trực tiếp thói quen sẵn có chứ không nhân bản (DEF-6).
  > *(Dán Khối 4 Luật Bất Biến)*
  - **Result:** Integrated Fixed Schedules, Sleep Bounds, and Habits cleanly into the Quick Add drawer (`input-drawer.js`).

- **`P32`** `[Detailed · Biorhythm Tab]`  
  > Xây dựng hoàn chỉnh Tab **Nhịp sinh học** (`smartschedule/ui/js/render-biorhythm.js` + `css/biorhythm.css` + nút mở nhanh):
  > - Hiển thị sóng năng lượng 24h bằng SVG cho phép kéo điều chỉnh trực tiếp theo giờ hoặc chọn Preset có sẵn.
  > - Hiển thị bảng tóm tắt đời thường (hệ số đệm, số phút dự phòng cho 1 tiếng học, khung giờ ngủ) đồng bộ real-time với `energy_profile`, `sleep_schedule` và `buffer_mode`.
  > *(Dán Khối 4 Luật Bất Biến)*
  - **Result:** Created `render-biorhythm.js` (+1,363 lines) and `biorhythm.css` (+612 lines) wired directly to backend solver weights.

- **`P33`** `[Medium · List Tab & Completed History]`  
  > Cập nhật Tab Danh sách việc (`render-list.js`, `shell.css`, `tokens.css`, `state.js`, `app.js`):
  > - Bỏ nút Hoàn thành trên từng dòng task; cho phép click cả dòng (`data-list-row-inspect`) để mở `#blockModal`.
  > - Ghi lại mọi lần hoàn thành từ UI hoặc Chat `COMPLETE_TASK` vào `state.completedHistory` (lưu SQLite qua `/api/state`, có hỗ trợ Undo), hiển thị ở bộ lọc `Quá khứ` (`#listCompletedSection`) kèm nút xóa từng mục lịch sử.
  > *(Dán Khối 4 Luật Bất Biến)*
  - **Result:** Delivered a cleaner List interface with auditable completion history and safe Undo support.

- **`P34`** `[Medium · 100dvh Chat Layout & Copilot Drawer]`  
  > Sửa layout khung Chat (`chat.css`, `shell.css`, `index.html`, `app.js`): cố định chiều cao khung chat theo `100dvh` để ô nhập `.chat-composer-wrap` luôn neo ở đáy không bị cuộn mất; đồng thời bổ sung nút thu gọn `<` và nút `Xóa chat` trên Copilot bên Lịch sao cho chỉ xóa hội thoại chứ tuyệt đối không làm mất lịch đang xếp.
  > *(Dán Khối 4 Luật Bất Biến)*
  - **Result:** Stabilized both main Chat and Calendar Copilot layouts across viewport sizes.

- **`P35`** `[Medium · Locking Past Drag-and-Drop Slots]`  
  > Chặn triệt để thao tác kéo-thả hoặc xếp khối học vào các ô thời gian đã qua trước `now_slot`:
  > - Trên Lịch chính (`calendar-layout-and-snap.js`, `render-calendar.js`): đưa toàn bộ slot quá khứ vào occupancy mask để snap tự chặn không cho thả.
  > - Trên Bàn xếp lịch thủ công (`schedule_options.py`): từ chối đặt hoặc kéo task vào slot `< now_slot` ngay từ backend.
  > *(Dán Khối 4 Luật Bất Biến)*
  - **Result:** Synchronized past-slot protection across both the main Calendar grid and Manual Workbench.

- **`P36`** `[Short · Topbar UI Refinement]`  
  > Di chuyển nút `Báo bận đột xuất` lên nằm cạnh `Cảm nhận tuần` trên thanh topbar ở `smartschedule/ui/index.html`, kiểm tra lại CSS để không bị rớt dòng ở màn hình laptop 1366px.
  - **Result:** Completed and verified on the active branch.

##### Topic 4: Independent Per-Module Test Suites (`P37` – `P47` · 11 Prompts)

- **`P37`** `[Medium · Chat Brain Unit Tests]`  
  > Viết bộ kiểm thử độc lập `tests/logical/test_chat_brain.py` kiểm tra `ChatBrainPlan` và `brain_executor.py` (dùng mock/stub phản hồi LLM có cấu trúc, không phụ thuộc mạng thật): phủ đủ 9 action, tự động nới `deadline_time` cho fixed-time task khi tăng thời lượng, và rollback nguyên tử khi action trong batch bị lỗi.
  - **Result:** Created `tests/logical/test_chat_brain.py` (504 lines), passing completely offline.

- **`P38`** `[Short · Offline Context Unit Tests]`  
  > Viết `tests/logical/test_free_context_engine.py` kiểm tra riêng engine tiếng Việt offline: tách nhiều task trong một câu, bắt phủ định `avoid_windows` (*"né buổi sáng"*, *"không xếp thứ 4"*), và gợi ý thứ tự phụ thuộc `prerequisite_hint`.
  - **Result:** Created `tests/logical/test_free_context_engine.py` (70 lines), verifying fallback without an API key.

- **`P39`** `[Short · Profile & Habit Chat Unit Tests]`  
  > Viết `tests/logical/test_profile_habit_chat.py` test độc lập luồng chat đổi giờ ngủ và thêm/sửa thói quen: phải chặn giờ ngủ `< 6` tiếng, chuẩn hóa thứ tiếng Việt có dấu, và không tạo bản sao thói quen trùng lặp khi cập nhật ngày tránh (`DEF-6`).
  - **Result:** Created `tests/logical/test_profile_habit_chat.py` (84 lines).

- **`P40`** `[Medium · Slice 1 Regression Tests]`  
  > Viết bộ test hồi quy `tests/logical/test_slice1_bugfixes.py` khóa chặt các lỗi đã sửa ở đợt đầu: `PAST_TIME` không bị nhận nhầm thành `DEADLOCK`, ưu tiên câu trả lời cảnh báo xung đột trước câu xác nhận, và `POST /api/blocks/suggest-moves` chỉ trả về các khung giờ trống hợp lệ trên 14 ngày.
  - **Result:** Created `tests/logical/test_slice1_bugfixes.py` (244 lines).

- **`P41`** `[Medium · Task Suggester Unit Tests]`  
  > Tạo `tests/logical/test_task_suggester.py` kiểm tra độc lập `task_suggester.py` của tính năng Thêm việc nhanh: khi input chỉ có tên việc, phải trả tối đa 3 phương án khớp slot trống thật, phương án $\ge 150$p có chia `session_parts`, và không xếp đè vào giờ ngủ hay sự kiện cố định.
  - **Result:** Created `tests/logical/test_task_suggester.py` (140 lines).

- **`P42`** `[Short · Biorhythm Tab Tests]`  
  > Tạo `tests/ui/test_biorhythm_tab.py` kiểm tra các hợp đồng dữ liệu giữa UI Tab Nhịp sinh học (`render-biorhythm.js`) và API backend: render đủ đường sóng 24h, tính đúng thông số đệm cho 3 chế độ và bảo vệ ràng buộc giờ ngủ.
  - **Result:** Created `tests/ui/test_biorhythm_tab.py` (122 lines).

- **`P43`** `[Medium · New UI & User Journey Integration Tests]`  
  > Bổ sung test vào `tests/ui/test_ui_v3_endpoints.py` và viết mới `tests/ui/test_v1_alpha_user_journeys.py` để test hành trình End-to-End qua FastAPI TestClient: khởi tạo tuần Real-Time, chat thêm/xóa/hoàn thành task, lưu `completedHistory` qua `/api/state`, và gọi `/api/blocks/suggest-moves`.
  - **Result:** All 9/9 tests across both UI journey suites passed after UI stabilization.

- **`P44`** `[Short · Architectural & Academic Gate]`  
  > Chạy kiểm tra lại `tests/architecture/test_system_architecture.py` và toàn bộ 39 test của `v1.0-alpha-plan/Testing_System/tests` để chứng minh tất cả các file mới thêm (`chat_brain.py`, `task_suggester.py`, `render-biorhythm.js`) không vi phạm ràng buộc kiến trúc hay hiệu năng bộ nhớ.
  - **Result:** `Testing_System` held at **39/39 passed** with zero architectural violations.

- **`P45`** `[Short · 3-Command Verification Gate]`  
  > Tự chạy đủ 3 lệnh cổng kiểm định (`tests/clean_runner.py --pass`, `pytest` trên `Testing_System/tests`, và `node --check` cho toàn bộ file JS đã sửa) rồi in nguyên văn kết quả từng lệnh cho mình kiểm tra.
  - **Result:** Confirmed **292/292** (`clean_runner.py`), **39/39** (`Testing_System`), and **exit code 0** across all JS files.

- **`P46`** `[Medium · Chat Assistant Exception Scenarios]`  
  > Dựa trên code thật hiện tại, tổng hợp bộ ca test tay cho 4 luồng ngoại lệ của tính năng Trợ lý Chat để tự kiểm tra trực tiếp trên trình duyệt: (1) `Scope Guard` giải toán ngoài lề, (2) đặt giờ đã qua trong ngày, (3) đặt trùng lớp cố định `CS252`, (4) đặt đụng giờ ăn trưa kích hoạt `DEF-2 / DEF-4` kèm 3 khung giờ trống thật.
  - **Result:** Verified all 4 exception flows cleanly in live browser testing and added them to user-flow QA coverage.

- **`P47`** `[Medium · Quick Add Exception Scenarios]`  
  > Xác minh 5 ca ngoại lệ của tính năng Thêm việc nhanh trên giao diện: bỏ trống tên việc, chọn deadline quá khứ, thêm lịch cố định trùng giờ ngủ (`00:00–01:00`), chỉnh giờ ngủ xuống 4 tiếng (`02:00–06:00`), và nhắn Copilot `"Không tập gym vào thứ 5"` xem có làm nhân đôi thói quen (`DEF-6`) không.
  - **Result:** Uncovered additional missing validation checks in the modal/drawer and fed them directly into the Deep Audit bugfix pass.

##### Topic 5: Tracing, Deep Auditing & Edge-Case Bug Fixes (`P48` – `P61` · 14 Prompts)

- **`P48`** `[Medium · Copilot Scroll & List Hover Fix]`  
  > Ở màn hình Lịch trình, khung Copilot bên phải không cuộn ngược lên đọc tin cũ được; còn ở Tab Danh sách việc khi rê chuột lên dòng task thì màu nút và màu nền bị đảo ngược khó nhìn. Truy vết CSS của `.chat-scroll-area`, `.calendar-copilot-drawer` và `.chrono-item` để sửa dứt điểm.
  - **Result:** Removed `justify-content: flex-end` on `.chat-scroll-area`, added `overscroll-behavior: contain`, and fixed hover CSS in `shell.css` / `chat.css`.

- **`P49`** `[Short · 7-Week UI & Clear Chat Fix]`  
  > Sửa nhanh 2 lỗi giao diện vừa thấy lúc test tay: (1) nhãn/khung hiển thị 7 tuần bị lệch bố cục ở `index.html` & `shell.css`, và (2) bỏ phần dư thừa ở nút xóa chat trong `app.js` / `index.html` đồng thời cập nhật lại selector test trong `test_ui_fix_unplaced_workbench_and_pin.py`.
  - **Result:** Completed and verified on the active branch.

- **`P50`** `[Medium · Deep Audit: Chat Executor & Scope Guard]`  
  > Bắt đầu đợt Deep Audit toàn bộ mã nguồn: kiểm tra phần chat handler xem có lỗi biên nào khi tìm `target_ids` trong `UPDATE_TASK`, lúc xác thực thói quen chỉ 1 ngày/tuần, lúc user gõ các câu hủy `pending_draft` mở rộng, hoặc lúc `scope_guard` chặn nhầm chữ `"import"` nằm giữa câu tiếng Việt hay không.
  - **Result:** Resolved across the audit commit series (including accented Vietnamese verb stripping in habit naming and relative RESIZE).

- **`P51`** `[Medium · Deep Audit: .ICS Parsers]`  
  > Phối hợp cùng Trần Nguyên Khánh và Hoàng Minh Anh kiểm toán lớp đọc `.ics`: kiểm tra xem khối `VALARM` lồng trong `VEVENT` và sự kiện cả ngày (`all-day`) ở `core/ics_importer.py` cùng `api/v3_services.py` có đang đọc nhầm thành `00:00–00:00` hoặc đè `DTSTART/DTEND` không rồi đồng bộ bản vá ở cả hai tệp.
  - **Result:** Completed and verified on the active branch.

- **`P52`** `[Detailed · Deep Audit: API, Auth & Security]`  
  > Kiểm tra kỹ lớp bảo mật và endpoint trong `api/app.py` và `api/auth.py`:
  > - Nếu bật `AUTH_REQUIRED` mà không có `SECRET_KEY` thì dùng ephemeral per-process secret thay vì secret tĩnh.
  > - Validate chặt tham số seed/ICS, forward override của DeepSeek, xóa rate cache đúng lúc, siết CORS, schema profile, format export, `commit-subtasks`, `Actual-Time Check-in` log và hàm `adapt-next-week`.
  > Mỗi cụm lỗi tách commit gọn sạch để dễ review.
  - **Result:** Completed and verified on the active branch.

- **`P53`** `[Detailed · Deep Audit: UI Modal & Drawer Validation]`  
  > Rà soát toàn bộ form nhập liệu trên UI (`modals.js`, `render-list.js`, `input-drawer.js`):
  > 1. Modal báo bận đột xuất phải kiểm tra rỗng tiêu đề và `start < end`.
  > 2. Form Giờ ngủ & Lịch cố định phải khóa cứng khoảng `6–16` tiếng ngủ, chặn sự kiện cố định chồng lấn giờ ngủ, và không tự đổi mất `buffer_mode="NONE"` khi mở lại drawer.
  > 3. Ở Tab Danh sách, nếu xóa hết việc unplaced thì phải reset filter unplaced đang rỗng.
  - **Result:** Completed and verified on the active branch.

- **`P54`** `[Detailed · Deep Audit: Race Conditions & UI State Sync]`  
  > Kiểm tra các lỗi trạng thái ngầm trong JS (`quick-add-task.js`, `chat-options-workbench.js`, `app.js`):
  > - Sửa kiểm tra key Gemini bằng `has_gemini_key` chuẩn và xóa `session_parts` cũ nếu user tự sửa tay thời lượng.
  > - Chống đếm trùng tiến độ ngày, khóa giới hạn giờ ngủ trong Workbench, khôi phục `due` nếu drop thất bại.
  > - Bảo vệ race condition khi gọi solver liên tiếp, giữ nguyên post-actions của nhánh `INFO_ONLY`, sửa regex pin thói quen, và giữ undo cho thao tác past-task.
  - **Result:** Completed and verified on the active branch.

- **`P55`** `[Medium · Deep Audit: Blocking Past Slots Across Grid & Workbench]`  
  > Kiểm tra lại xem sau khi sửa calendar drag-snap thì ở Bàn xếp lịch thủ công (`schedule_options.py`) người dùng còn lách kéo hoặc đặt task vào ô trước `now_slot` được không. Nếu còn, chặn luôn ở cả backend Workbench lẫn occupancy mask của lịch chính.
  - **Result:** Completed and verified on the active branch.

- **`P56`** `[Medium · Deep Audit: 14-Day Horizon & Modulo-7 Fix]`  
  > Rà soát mọi chỗ quy đổi thứ `"Next Monday".."Next Sunday"` và deadline qua tuần sau trong `lifecycle_intents.py`, `schedule_edit_handler.py` và `ui/js/utils.js`. Đảm bảo batch add, truy vấn lịch, dời giờ và helper JS đều hiểu đúng horizon 14 ngày thay vì dùng `% 7` làm gập ngược về Tuần 1.
  - **Result:** Completed and verified on the active branch.

- **`P57`** `[Medium · Deep Audit: Disruption & Biorhythm Rescue]`  
  > Kiểm tra `disruption_chat.py` và `biorhythm_advisor.py`: khi báo bận đột xuất trên lịch 14 ngày có bị cắt mất dữ liệu tuần 2 hoặc để lại trạng thái nửa vời khi giải cứu thất bại (`0 moved`) không? Đồng thời rà xem tất cả các chế độ rescue trong `biorhythm_advisor.py` đã kiểm tra `unplaced_tasks` và khử trùng tỷ lệ weekly review chưa.
  - **Result:** Completed and verified on the active branch.

- **`P58`** `[Short · Deep Audit: Undo Snapshot & Cleanup]`  
  > Phối hợp gia cố `undo-history.js` và `input-drawer.js`: kiểm tra khi xóa task thì các `pinnedBlocks` và phụ thuộc `deps` trỏ tới task đó đã được dọn sạch kèm snapshot Undo chưa, đồng thời xác nhận bổ sung đủ `incompletePastLogs` và `edgeCaseBanner` vào snapshot.
  - **Result:** Completed and verified on the active branch.

- **`P59`** `[Medium · Deep Audit: Past-Task Lifecycle & Chat Explanation]`  
  > Còn 3 lỗi UX nhỏ: (1) Chat bubble chưa render phần giải thích `remaining_estimation` trong `chat-assistant.js`; (2) Xóa task quá khứ vội quá khi vừa mở Workbench thay vì đợi lúc bấm Lưu, và modal past ở chế độ Dev còn lệch; (3) Làm mất các mục unplaced đã hoãn (`deferred`). Kiểm tra và vá nốt 3 điểm này.
  - **Result:** Completed and verified on the active branch.

- **`P60`** `[Short · Deep Audit: Cross-Check After 27 Commits]`  
  > Sau chuỗi 27 commit vá lỗi biên ngày hôm nay, chạy lại toàn bộ bộ test hồi quy `clean_runner.py --pass`, `Testing_System` và `node --check` để bảo đảm không có commit nào đá nhau.
  - **Result:** All test suites and JS syntax checks passed cleanly with zero regressions.

- **`P61`** `[Short · Dead Code Sweep & Empty-State UI Edge Cases]`  
  > Quét lại các hàm render trên lịch và workbench xem có sự kiện click/drag nào còn ném lỗi console khi `tasks` hoặc `pinnedBlocks` rỗng không.
  - **Result:** Confirmed UI stability on an empty Real-Time reset week.

##### Topic 6: 100% Feature Inventory & Technical Documentation (`P62` – `P69` · 8 Prompts)

- **`P62`** `[Short · Week 4 Feature Report]`  
  > Viết báo cáo phát triển tính năng Student Mode (kiến trúc, công thức buffer, kiểm thử không hồi quy Lab Mode) xuất thành `group03-smartschedule-baseline/Week4DucMinh.md`, và viết tuyên bố sử dụng AI kèm log timestamp xuất thành `AIWeek4.md`.
  - **Result:** Created `Week4DucMinh.md` (176 lines) and `AIWeek4.md` (149 lines).

- **`P63`** `[Short · Week 4 Git Log]`  
  > Trích xuất nhật ký git và đối chiếu tiến độ Week 4 vào `group03-smartschedule-baseline/web/Log.md` để lưu vết minh bạch cho nhóm.
  - **Result:** Exported `Log.md` (357 lines).

- **`P64`** `[Medium · Branch Summary (minhfinal)]`  
  > Đọc toàn bộ `git diff` trên nhánh `minhfinal` để viết file tổng kết `ducminh.md`: liệt kê đủ các hạng mục đã làm (Real-Time, Onboarding, Chat Gemini 3.x, Unplaced, `#blockModal`, Copilot scroll, Danh sách việc), danh sách chính xác 42 file thêm/sửa, và các lệnh test đã chạy kèm số pass thực tế.
  - **Result:** Exported `ducminh.md` (135 lines) as an accurate baseline verification reference for the team.

- **`P65`** `[Detailed · UI Layer Inventory (Parts 1–2)]`  
  > Mình muốn lập bộ tài liệu kiểm kê **100% tính năng thật** đang có trong `smartschedule/`. Đợt 1 hãy đọc kỹ mã nguồn `smartschedule/ui/` (không đoán mò) và viết 2 tài liệu:
  > - `ducminh/01_ui_shell_navigation_themes.md`: App Shell, thanh tiến độ ngày, Topbar & Popovers, Sidebar trái, 2 nút `?` quy tắc, 3 Theme, Phím tắt, Undo 10 bước, Đồng hồ 15s & SQLite sync.
  > - `ducminh/02_ui_tabs_views.md`: Chi tiết 7 tab/view (Chat + Copilot, Lịch tuần 1/3/5/7 ngày & snap 15p, Danh sách 3 sub-tab, Nhịp sinh học SVG, và 3 tab Dev).
  - **Result:** Authored `01_ui_shell_navigation_themes.md` and `02_ui_tabs_views.md`.

- **`P66`** `[Detailed · Dev Panel & 14 Modals Inventory (Parts 3–4)]`  
  > Tiếp tục bộ kiểm kê từ code thật:
  > - `ducminh/03_dev_panel_focus_calibration.md`: Bảng Dev thu gọn, chuyển 6 thuật toán `0ms`, nạp Test Suite (Presets / Regimes R1–R6 / Fuzz v2 / T01–T10), Telemetry v2.1, Focus Timer Pomodoro $\rightarrow$ `Actual-Time Check-in`, Hiệu chuẩn EWMA $\alpha$.
  > - `ducminh/04_modals_workbench_hud.md`: Toàn bộ 14 Modal & HUD gồm Quick Add 3 trường + AI, Settings 3 tab, Chi tiết phiên, Xem trước phương án, Bàn thủ công 2/3+1/3 & Mini-Chat, Đóng băng & Cứu hộ quá giờ, Cảm nhận tuần, Quiz, Live Focus Bar, Báo sự cố, Gỡ quá tải, Onboarding 30s.
  - **Result:** Authored `03_dev_panel_focus_calibration.md` and `04_modals_workbench_hud.md`.

- **`P67`** `[Detailed · Chat, Core, NLP & API Inventory (Parts 5–8)]`  
  > Hoàn tất 4 phần kiểm kê kỹ thuật chuyên sâu còn lại bám sát đúng tên hàm, đường dẫn HTTP và ràng buộc trong code:
  > - `05_chat_agent_intents_gatekeepers.md` (Định tuyến 4 tầng, 13 action `ChatBrainPlan`, DEF-1..DEF-6, Scope Guard).
  > - `06_core_engine_solvers_storage.md` (15 Data Models, Lưới 15p, 6 thuật toán, `LocalRepairEngine`, `Actual-Time Check-in`, O1–O4, P13, SQLite, `.ics`).
  > - `07_nlp_llm_attachments_hybrid.md` (Đa provider, `GeminiRateGuard`, đọc PDF 3 tầng, chuẩn hóa thời gian, đường ống lai 6 giai đoạn & CTranslate2).
  > - `08_backend_api_auth_health_cli.md` (56 routes FastAPI, HS256 JWT, Health v2.1, Showcase 12 tầng từ điển, 11 cờ CLI).
  - **Result:** Completed parts `05` through `08`.

- **`P68`** `[Short · Authoring Index (ducminh/README.md)]`  
  > Tạo file `ducminh/README.md` tổng hợp kiến trúc 5 tầng của `smartschedule/` kèm bảng mục lục liên kết đầy đủ 8 tài liệu kiểm kê (`01` → `08`) phục vụ nghiệm thu kỹ thuật.
  - **Result:** Created `ducminh/README.md`.

- **`P69`** `[Short · Final Pre-Submission Check]`  
  > Kiểm tra `git status`, xác nhận working tree sạch sẽ, không còn file tạm hay thay đổi ngoài ý muốn, xác nhận toàn bộ mã nguồn sạch sẽ và sẵn sàng tích hợp.
  - **Result:** `git status` clean (`nothing to commit, working tree clean`), with all 52 commits synchronized on `main`.

---

### Section 2: Nguyễn Nguyễn Gia Bảo (`25125006`) — Builder 3

- **AI Tools Used:** **Antigravity IDE** *(Gemini / Claude models)* and **Google Gemini API** *(runtime configuration verification)*

#### 2.1. AI Workflow & Output Verification

During SmartSchedule development, Nguyễn Nguyễn Gia Bảo (`25125006` — Builder 3) used **Antigravity IDE** *(pairing Gemini and Claude models by design, refactoring, or debugging task)* to establish verification architecture, build the bilingual NL/document attachment pipelines, redesign the Chat-First UI, and co-optimize the scheduling core. The `25` representative prompts below are curated from `7` actual technical engineering sessions (`2026-11-04` → `2026-12-01`, synchronized with `63` commits across `TrendBattles` and `Nguyen Nguyen Gia Bao` in `git_commit_log.md`), excluding out-of-scope exploratory conversations, script drafts, and deliverable-packaging logs.

- **Key AI Usage & Verification Principles:**
  1. **Branch Isolation & Clear Module Ownership:** Prior to implementing major subsystems (`smartschedule/` modularization, `InSilicoStudentSimulator`, `.pdf`/`.md`/`.txt` checklist extraction), isolated feature branches were created with exclusive file-ownership slices so 7 members could integrate concurrently without overwrite conflicts.
  2. **Quantitative Verification via Edge-Case Quotas & Clean Diagnostics:** Enforced an intentional ~`40%` adversarial edge-case quota in `verification_tests/`, authored a `200`-case YAML NLP benchmark, and built `clean_runner.py` to output clear per-directory `PASSED`/`FAILED` failure diagnostics instead of raw noisy tracebacks.
  3. **Reproducing Context Failures on Real Inputs Before Core Edits:** For subtle NLP/state regressions (such as mis-splitting inclusive multi-day horizons into multiple tasks, `'môn'` vs `'Monday'` collisions, dropping active proposal state on difficulty sorting, or skipped `Undo` rollbacks), live failing inputs were verified directly against UI/API behavior to trace root causes before locking fixes with regression tests.
  4. **Coordinated Boundaries Across Shared Team Subsystems:** Collaborated with Lê Tiến Bình and Nguyễn Trọng Tiến on `ergonomic_engine.py`, `HYBRID_ALNS`, and closed-loop multi-week simulation; built the initial `member_eval` foundation extended into standalone port `8010` with Hoàng Minh Anh; and co-patched remaining edge regressions on `undo-history.js` and Copilot scroll with Phạm Đức Minh and Lê Minh Nhật.

#### 2.2. Representative Prompt Logs (Full Prompt Log — 25 Prompts)

> *Synchronization Note: The English prompts below (`P01`–`P25`, spanning `2026-11-04` → `2026-12-01`) were extracted and academically refined from Nguyễn Nguyễn Gia Bảo's Antigravity IDE session history, omitting out-of-scope or script/packaging sessions, stripping local workstation paths and commit hashes, removing internal codes, and aligning teammate collaboration boundaries.*

##### Phase 1 — Verification Architecture, CT Formulation & Documentation Hubs (`2026-11-04` → `2026-11-14`)

- **`P01`** `[Testing & Architecture · 2026-11-04]` — **Categorized `verification_tests/` Suite & Test Studio MVP**  
  > "Given my responsibility for system architecture and deployment readiness checks, propose pre-flight verification gates beyond basic scenario tests to catch configuration, runtime, and structural defects early. Organize all unit and benchmark tests under a unified `verification_tests/` directory separated into `ui_tests/`, `architecture_tests/`, `logical_tests/`, and `benchmark_tests/`, paired with an MVP Tkinter Test Studio GUI for adding, modifying, and running validations against test generation errors, circular dependencies, memory leaks, and undefined behaviors."
  - **Result & Files:** Structured `verification_tests/` (`ui_tests/`, `architecture_tests/`, `logical_tests/`, `benchmark_tests/`, `development_gap_tests/`) alongside `test_studio.py`, `run_test_studio.bat`, and `run_verification_tests.bat`.
  - **Check:** Verified directory test discovery and launched Test Studio GUI locally to confirm test execution flow.

- **`P02`** `[Testing · 2026-11-04]` — **40% Edge-Case Gap Coverage & Interpretable Diagnosis Console**  
  > "Nominal scenarios alone conceal boundary failures, so expand our verification plan to include `40%` adversarial edge cases covering both scheduling infeasibility and runtime code failures across baseline and improvement specs. Additionally, since raw test logs are difficult to parse during team reviews, implement an interpretable console runner (`clean_runner.py`) that suppresses noisy warnings and prints strictly the running signal, active phase, directory-level `PASSED`/`FAILED` summary, and direct failure diagnostics."
  - **Result & Files:** Implemented `clean_runner.py` with `InterpretableConsolePlugin`, added edge-case gap tests under `development_gap_tests/`, setup scripts, and `Progress/04_11_26_Builder 3.md`.
  - **Check:** Executed `clean_runner.py` on passing and intentional-failure test cases to verify concise diagnostic output.

- **`P03`** `[Documentation · 2026-11-04 & 2026-11-14]` — **Bilingual `agents/` + `docs/` Hubs & Relative Repository Paths**  
  > "Structure project documentation across two synchronized directories: `agents/` containing technical specifications and agent progress logs in English, and `docs/` containing concise Vietnamese guides so every teammate can quickly understand design decisions and continue work. Audit all `README.md` navigation links and replace any hardcoded local workstation paths with portable relative paths so every reference resolves cleanly on GitHub, while keeping course metadata standardized as `CS252`."
  - **Result & Files:** Authored parallel technical specs in `agents/` and plain-Vietnamese guides in `docs/`, converted local `file:///` links to relative paths, and merged Week 4 specification docs.
  - **Check:** Audited markdown links across `README.md`, `agents/`, and `docs/` to verify portable relative navigation.

- **`P04`** `[CT Formulation · 2026-11-11]` — **Semi-Structured Computational Problem Formulation**  
  > "Review our draft SmartSchedule problem statement from a Computational Thinking standpoint. We need an explicit input/output contract, project boundaries, and formal constraints without sacrificing clarity. Refine Option 2 into a concise, objective semi-structured formulation that models the 7-day horizon as `672` discrete 15-minute slots, separates inviolable fixed blocks $F \subset T$ from flexible tasks $J$, and defines infeasibility and disruption boundaries rigorously."
  - **Result & Files:** Refined the Computational Thinking problem specification (`672`-slot discrete horizon, $F \subset T$ vs $J$, explicit input/output schema, and overload/disruption boundaries).
  - **Check:** Cross-checked notation consistency and constraint coverage against the baseline data model.

##### Phase 2 — 6-Stage Hybrid EN/VI NL Parser, Solver Overhaul & UI Stabilization (`2026-11-16` → `2026-11-21`)

- **`P05`** `[NLP & Architecture · 2026-11-16]` — **6-Stage Hybrid EN/VI NL Parser & Local Translation Model Selection**  
  > "Inspect `NL_Parser_Package` alongside the baseline Vietnamese parser and design a unified Hybrid EN/VI NLP pipeline, explicitly comparing the strengths and limitations of both approaches. Keep numeric priority polarity inverted so lower numeric values denote higher urgency (`1` = Urgent, `4` = Low). Since `NL_Parser_Package` expects English input, evaluate lightweight, zero-cost, permissive/educational-licensed Vietnamese-to-English translation models that run reliably on CPU before integrating the translation stage into the pipeline."
  - **Result & Files:** Designed the 6-stage Hybrid EN/VI pipeline, aligned `1..4` urgency weighting with the solver layer, and benchmarked `opus-mt-vi-en-ct2-int8` vs `NLLB-200-distilled-600M-ct2-int8` (`CTranslate2` CPU inference).
  - **Check:** Verified CPU inference latency and priority-mapping parity across representative EN/VI test sentences.

- **`P06`** `[Testing & NLP · 2026-11-16]` — **200-Case Golden YAML NLP Benchmark & Hybrid Rollout**  
  > "Before finalizing the frontend integration of the hybrid parser, generate a comprehensive `200`-case YAML verification suite anchored on `NL_Parser_Package/test_cases` covering nominal intents, priority edge cases, and compressed sprint recovery. Once the verification benchmark passes baseline expectations, integrate the Hybrid EN/VI NL Parser cleanly into the live application workflow."
  - **Result & Files:** Authored the `200`-case golden YAML test suite, implemented the full hybrid parser integration, and verified compressed-sprint recovery behavior (`test_fail_edge_sprint_mode_compression_recovery`).
  - **Check:** Executed the `200`-case YAML verification benchmark and confirmed zero regressions on priority and intent parsing.

- **`P07`** `[UI & Bug Fix · 2026-11-16]` — **Student Task Modal UX, `[[file]]` Citation Alerts & Edge Drag-Drop Fix**  
  > "Refine the Add/Edit Task modal for usability and data safety: widen `#stTaskModal` horizontally to eliminate cramped scrolling, add a top-right close (`×`) button, and persist unsaved draft fields across accidental dismissals. Add visible red validation highlights for missing file citations or malformed formatting, support `[[file]]` double-bracket linking without data loss, and fix the file drag-and-drop handler so Microsoft Edge no longer intercepts drops by opening a new browser tab."
  - **Result & Files:** Expanded `#stTaskModal` layout with draft persistence, implemented red citation error highlights + interactive `[[file]]` attachment box, and fixed drag/drop `preventDefault` handling for Edge.
  - **Check:** Tested modal draft retention, invalid citation warnings, and file drag-and-drop directly in Microsoft Edge.

- **`P08`** `[Audit · 2026-11-16 → 2026-11-17]` — **`PR #4` Decision Cross-Audit & Live `.env` Verification**  
  > "Audit `PR4_Review_Report.pdf` against the current codebase and technical constraints to evaluate open design questions `Q1–Q10`—specifically verifying compatibility between `HABIT` and `COGNITIVE_LOAD` buffers, deterministic behavior, and runtime dependency gaps—and document the justified trade-offs in `Production_Readiness_And_Decision_Analysis.md`. After updating `environments/.env` with API credentials, re-verify both live Gemini execution and deterministic offline fallback, updating the readiness report accordingly."
  - **Result & Files:** Authored and updated `Production_Readiness_And_Decision_Analysis.md` addressing `Q1–Q10`, installed missing `google-genai` / `python-dotenv` dependencies, and verified live Gemini vs Offline repeatability.
  - **Check:** Executed live and offline verification runs to confirm reproducible scheduling outputs.

- **`P09`** `[Core Solvers · 2026-11-20]` — **Shared `ergonomic_engine.py`, `HYBRID_ALNS` & Solver Benchmarking *(Sub-Team with Bình & Tiến)***  
  > "Building on the classical baseline solvers implemented by teammates, consolidate duplicate constraint and scoring routines into a shared `ergonomic_engine.py` core while preserving hard invariants and solver interface contracts. Integrate `HYBRID_ALNS` with fast grid lookup and dependency deadline auto-shifting—coordinating on architecture and objective tuning with Lê Tiến Bình and Nguyễn Trọng Tiến—run comparative benchmarks across all `6` solvers, and document the technical findings in `testing_plan/ultimate_plan.md`."
  - **Result & Files:** Extracted shared `ergonomic_engine.py`, integrated `HYBRID_ALNS` alongside upgraded solvers, benchmarked `220` scenarios × `6` solvers (`0 INVALID`), and documented comparisons in `testing_plan/ultimate_plan.md`.
  - **Check:** Ran the `220`-scenario × `6`-solver benchmark suite confirming zero invalid schedules.

- **`P10`** `[Tooling · 2026-11-20]` — **Initial Blind Multi-Solver `member_eval` Foundation *(Extended Later with Minh Anh)***  
  > "Benchmark scores alone do not prove whether generated timetables feel practical for students in daily use. Design an intermediate blind evaluation utility (`member_eval`) that lets team members inspect and rate anonymized multi-solver outputs side by side so empirical UX feedback directly informs subsequent solver tuning, and summarize the evaluation workflow in Vietnamese (`summary_plan.md`)."
  - **Result & Files:** Built the initial blind multi-solver evaluation workbench foundation (`member_eval`, later expanded into the standalone port `8010` service with Hoàng Minh Anh) and authored `summary_plan.md`.
  - **Check:** Verified blind multi-solver output generation and localized Vietnamese summary review.

- **`P11`** `[Bug Fix · 2026-11-21]` — **Modular ES Frontend Cleanup & Stripping Residual Merge Artifacts**  
  > "Inspect the frontend modules in `group03-smartschedule-baseline/web/` (`index.html`, `app.js`) and `api.py` for syntax breaks and leftover Git conflict markers (`origin/main`, `HEAD`) introduced during multi-branch integration. Cleanly remove interleaved legacy fragments without reverting modular ES structure, and record any remaining UI clock or week-skip issues in `REVIEW_SUMMARY.md`."
  - **Result & Files:** Stripped conflict markers and legacy JS fragments from `index.html`, `app.js`, and `api.py`, and logged follow-up UX items in `REVIEW_SUMMARY.md`.
  - **Check:** Verified clean UI boot and logged remaining clock/navigation edge cases for follow-up.

##### Phase 3 — Chat-First Redesign, Online Context Router & Architectural Decomposition (`2026-11-21` → `2026-11-26`)

- **`P12`** `[Architecture & UI · 2026-11-21]` — **Chat-First UI Redesign, Taskbar, Copilot, SHA-256 Tracer & Developer Mode**  
  > "Author a complete UI refactoring plan that strips developer clutter from the default workspace and presents an uncluttered Chat-First entry screen (`#viewChat`), complemented by a collapsible left vertical sidebar for switching between chat conversations and weekly schedules. Add a side-by-side Calendar Copilot panel on schedule views, implement SHA-256 prompt-to-task provenance tracing in SQLite (`task_tracer.py`) so follow-up prompts can resolve hidden task attributes, and expose advanced diagnostics exclusively behind a collapsible Developer Mode drawer."
  - **Result & Files:** Authored `agent_pipeline.md` and `proposal_pipeline.md`; implemented `task_tracer.py` + `/api/chat/turn`, Chat-First `#viewChat`, collapsible left sidebar, Calendar Copilot, and Developer Mode.
  - **Check:** Tested Chat-First navigation, task provenance lookup via SHA-256 hashes, and Developer Mode toggling in the browser.

- **`P13`** `[Bug Fix & NLP · 2026-11-21]` — **Context Mis-Splitting, Navigation/Alignment Fixes & Lightweight Online Context Router**  
  > "Resolve three concrete UX and parsing regressions discovered during live testing: (1) clicking the SmartSchedule brand header should return to `#viewChat`, the `'Hôm nay'` summary box alignment must be fixed, and `'Mở trợ lý'` must hide when the Copilot drawer is already open; (2) single multi-day prompts such as `'Làm bài tập môn Computational Thinking, từ 19h ngày thứ 3, tới 21h ngày thứ 5, cần thực hiện trong 2 tiếng'` must not erroneously split into `3` tasks; and (3) upgrade context extraction and Vietnamese task-title generation using a lightweight, low-memory online context router."
  - **Result & Files:** Implemented the lightweight online context-parsing router, Vietnamese clause title condenser, Developer Mode thinking summary, and fixed `"Hôm nay"` alignment plus header/Copilot navigation.
  - **Check:** Re-tested the exact multi-day 2-hour prompt and header navigation flows in the live UI.

- **`P14`** `[Refactoring · 2026-11-21]` — **Repository Modularization (`smartschedule/` Packages & Archiving Drafts)**  
  > "The legacy folder structure mixes application code, raw drafts, and datasets inside one monolithic directory, obscuring module boundaries and inflating agent context token usage. First draft a clear reorganization spec in `folder_division_plan.md`, then execute the refactor to separate `smartschedule/` (`core/`, `nlp/`, `api/`, `ui/`), `data/`, `tests/`, `tools/`, and `environments/`, archive early planning directories (`Improve_Plan`, `Baseline_Plan`, `Proposal`) under `Project_Drafts/`, and update `agents/`, `docs/`, and the root `README.md`."
  - **Result & Files:** Decomposed the codebase into layered `smartschedule/` packages, `data/`, `tests/`, `tools/`, `environments/`, and `Project_Drafts/`, and synchronized package maps across `agents/`, `docs/`, and `README.md`.
  - **Check:** Verified clean module imports across backend and tests after directory restructuring.

- **`P15`** `[Coordination · 2026-11-26]` — **Exclusive File-Ownership Sprint Slices & Wave Sequencing *(Building on Minh's Team Plan)***  
  > "Building upon Phạm Đức Minh's overall 7-member rollout plan and `work_division` assignments, partition our active sprint checklist into 7 non-overlapping file-ownership briefs with explicit agent guidelines and a 4-wave merge sequence so every member can implement and test in parallel with minimal Git merge conflicts."
  - **Result & Files:** Audited `main` for 7 UX gaps and structured non-overlapping `Sprint_Tasks/` briefs with a 4-wave merge order to eliminate concurrent edit conflicts.
  - **Check:** Cross-checked file ownership matrices against `work_division` so no two active slices claimed conflicting files.

- **`P16`** `[Design & Modeling · 2026-11-26]` — **Instructor Feedback Audit: Raising Algorithmic Depth with Attachment Parsing & Task DAGs**  
  > "Instructor feedback notes that standard task placement alone lacks sufficient algorithmic depth. Audit our current runtime pipeline to verify whether attachment-driven logical constraint extraction and cross-task prerequisite DAG ordering are actually implemented yet, and formulate a concrete upgrade specification in `Formal_Spec_And_Patterns.md` covering formal I/O abstraction justification, explicit trade-off matrices, and multi-task dependency modeling."
  - **Result & Files:** Verified that runtime attachment constraint parsing and cross-task DAG chains were missing; authored `Formal_Spec_And_Patterns.md` with formal I/O specification, trade-off tables, and prerequisite DAG modeling.
  - **Check:** Cross-checked the specification against existing solver contracts to confirm backward compatibility.

- **`P17`** `[Design & Modeling · 2026-11-26]` — **Closed-Loop Cross-Week Adaptation & In-Silico Behavioral Twin**  
  > "Two essential components must connect explicitly in our design specification: adaptive fallacy-buffer refinement across consecutive weeks (built on Empirical Bayes–EWMA adaptation) and an `In-Silico` behavioral simulation model based on psychological literature so we can validate multi-week convergence without waiting weeks for longitudinal logs. Document how the Document-to-Constraint compiler, Cross-Week Preference Adapter, and `InSilicoStudentSimulator` interact as a closed validation loop in `Formal_Spec_And_Patterns.md` and update the corresponding sprint briefs."
  - **Result & Files:** Formalized the closed-loop integration between Cross-Week Preference Adaptation, Document-to-Constraint parsing, and `InSilicoStudentSimulator` in `Formal_Spec_And_Patterns.md` and updated team sprint briefs.
  - **Check:** Reviewed contract consistency across the 3 connected components prior to implementation.

##### Phase 4 — Simulator Implementation, Attachment Pipeline & Temporal/Edit Invariants (`2026-11-27` → `2026-12-01`)

- **`P18`** `[Feature · 2026-11-27]` — **Wave 1A Branch Implementation of `InSilicoStudentSimulator` & Initial Doc Parser**  
  > "Following the repository modular boundaries in `agents/` and my assigned Wave 1A checklist, implement `InSilicoStudentSimulator` (`smartschedule/core/student_simulator.py`), the initial `doc_attachment_parser` (`smartschedule/nlp/doc_attachment_parser.py`), and comprehensive unit tests (`test_student_simulator_and_doc_parser.py`) on an isolated feature branch so `main` stays clean during cross-team review."
  - **Result & Files:** Delivered `smartschedule/core/student_simulator.py`, initial `smartschedule/nlp/doc_attachment_parser.py`, and `tests/.../test_student_simulator_and_doc_parser.py` on an isolated branch (later reviewed with Nguyễn Trọng Tiến and merged cleanly).
  - **Check:** Passed targeted simulator and parser unit tests before opening the PR.

- **`P19`** `[Audit · 2026-11-30]` — **UI/UX Performance Audit & Zero-Cost Document Decomposition Feasibility**  
  > "Compile a focused diagnostic report covering two areas: (1) pinpoint sources of UI/UX lag, full-DOM re-render jitter, layout misalignment, and information overload in the current web interface; and (2) evaluate the technical feasibility of extracting task checklists from `.pdf`, `.md`, and `.txt` attachments strictly with zero paid dependencies, balancing parsing accuracy, cold-start latency, and implementation complexity."
  - **Result & Files:** Pinpointed full-DOM re-render jitter and layout overlaps; specified the zero-cost deterministic-first + lazy-import `.pdf`/`.md`/`.txt` checklist pipeline.
  - **Check:** Validated zero external paid API assumptions and measured cold-start import overhead.

- **`P20`** `[Bug Fix · 2026-11-30]` — **Live Testing Fixes: Undo Rollback, Chat Scroll Bounce & Completed Counter *(Coordinated on Shared UI)***  
  > "Address four regressions surfaced during round-2 live UI testing without breaking teammates' existing Undo and Copilot structures: (1) clicking `'Hoàn tác'` after selecting a chatbot schedule option restores stale state and appears to skip the rollback (`undo-history.js`, `app.js`); (2) opening or interacting with Copilot triggers unwanted smooth-scroll bounce (`chat.css`, `chat-assistant.js`); (3) checking off daily tasks miscalculates the remaining-task ratio in place; and (4) add a minimal finished-tasks tracker component (`task-tracker.js`) for immediate completion visibility."
  - **Result & Files:** Patched snapshot restoration in `undo-history.js` / `app.js`, eliminated scroll bounce in `chat.css` / `chat-assistant.js`, fixed in-place progress counters, and added `task-tracker.js`.
  - **Check:** Re-verified Undo rollback after option selection, stationary Copilot scroll, and sequential task check-off counts in browser testing.

- **`P21`** `[Feature · 2026-11-30]` — **Shipping Zero-Cost `.pdf`/`.md`/`.txt` Attachment Decomposition Pipeline**  
  > "On a dedicated feature branch (`read-attachments`), implement the approved zero-cost `.pdf`/`.md`/`.txt` attachment decomposition pipeline and wire interactive decomposed checklists directly into scheduled task blocks, keeping parsing deterministic-first with minimal CPU/memory overhead and fast response times."
  - **Result & Files:** Implemented the `.pdf`/`.md`/`.txt` task decomposition pipeline and interactive calendar-block checklist inspection cards on an isolated branch and integrated cleanly via PR.
  - **Check:** Tested `.pdf`, `.md`, and `.txt` uploads end-to-end from chat input to clickable calendar block checklists.

- **`P22`** `[Feature & Bug Fix · 2026-12-01]` — **Gemini-Style Attachment Chips, Multi-File Upload & Difficulty Re-Sort Context**  
  > "Upgrade attachment UX and multi-turn proposal memory across four requirements: (1) render uploaded files inside compact Gemini-style chips featuring a left color-coded type badge and middle-truncated filenames instead of raw parsed text dumps; (2) bind attached files and decomposed subtasks to persisted task records; (3) enable selecting and uploading multiple files simultaneously; and (4) fix multi-turn proposal context loss so asking to sort an active 5-PDF exam study plan by difficulty modifies the active proposal rather than spawning a brand-new task."
  - **Result & Files:** Added styled multi-file attachment chips, persisted task attachments and decomposed checklists, and fixed multi-turn proposal retention for difficulty sorting.
  - **Check:** Re-tested uploading 5 exam PDFs followed by conversational difficulty re-sorting in one session.

- **`P23`** `[Bug Fix & Testing · 2026-12-01]` — **Per-Item Duration (`5 × 75m`) & Vietnamese `'môn'` vs `'Monday'` Parsing**  
  > "Debug and fix two Vietnamese context-parsing failures: specifying `'5 tests, each test needs 75 minutes'` miscomputes total duration instead of aggregating per-item work, and Vietnamese `'môn'` (`subject`) collides with substring matching for `'Monday'`. Enforce word-boundary disambiguation, parse per-unit counts accurately, and lock both fixes with regression tests."
  - **Result & Files:** Added per-item duration multiplication and strict `'môn'` vs `'Monday'` word-boundary guards, accompanied by new unit regression tests.
  - **Check:** Ran `pytest` regression tests covering multiplicative counts and `'môn'` word boundaries; all passed.

- **`P24`** `[Config & Hardening · 2026-12-01]` — **Auditing `gemini-4-hydrogen` Config, Thinking Overrides & Model Cache**  
  > "Audit `environments/.env` and our LLM request pipeline (`smartschedule/nlp/chat_brain.py`) after enabling `gemini-4-hydrogen` for live inference. Verify that model candidates, thinking-level overrides, request timeouts, and live model cache invalidation behave safely without silent fallback stalls or invalid parameter errors, and add unit coverage for these configuration paths."
  - **Result & Files:** Hardened `gemini-4-hydrogen` thinking-level handling, timeouts, and live cache invalidation in `chat_brain.py` and verified behavior with mocked unit tests.
  - **Check:** Ran logical LLM provider/config tests to confirm safe overrides and cache refresh behavior.

- **`P25`** `[Core NLP & Solvers · 2026-12-01]` — **`CanonicalTemporalNormalizer`, Conversational Edit Router (`DEF-6`) & Solver Window Invariants**  
  > "Reproduce and fix two systemic pipeline defects using explicit temporal and state invariants: (1) relative Vietnamese horizons such as `'trong 3 ngày'` (intended as the next 3 inclusive days starting today) leak across 5 calendar days up to Saturday; and (2) conversational requests to modify a scheduled item create a duplicate task echoing the edit prompt. Build `CanonicalTemporalNormalizer` (`temporal_normalizer.py`) for exact inclusive horizon and daily-quota mapping, enforce `avoid_windows`, `max_days_span`, and post-buffer chunk splitting across solvers, implement `schedule_edit_handler.py` with `DEF-6` anti-echo guards and proposal superseding, and cover all invariants with regression tests."
  - **Result & Files:** Shipped `temporal_normalizer.py` (`CanonicalTemporalNormalizer`), solver `avoid_windows` / `max_days_span` / chunk-splitting enforcement, `schedule_edit_handler.py` (`DEF-6` anti-echo & superseding), and full regression tests.
  - **Check:** Ran regression tests verifying inclusive 3-day boundaries, non-echoing conversational edits, and strict solver `avoid_windows` enforcement.

---

### Section 3: Lê Minh Nhật (`25125032`) — Builder 2

- **AI Tools Used:** **Antigravity IDE** *(Gemini models)*

#### 3.1. AI Workflow & Output Verification

Per his individual declaration, Lê Minh Nhật used **Antigravity IDE (Gemini models)** to build core subsystems, fix boundary defects, author automated test suites, and write end-user documentation. Because early chat transcripts were not archived verbatim, the `33` entries below reconstruct his workflow across development milestones (**13** new features, **13** bugfix clusters, **4** test suites, and **3** technical docs — aligned with `38` commits under `lmn2007` on `main` in `git_commit_log.md`, where initial UI and Undo helpers were iteratively consolidated through cross-team Pull Requests).

- **Practical Usage & Verification Principles:**
  1. **Manual Testing Remains Essential for Subtle Edge Cases:** While AI accelerated code authoring, hands-on browser and chat testing uncovered edge defects such as `"1h30 phút"` being misinterpreted as `1:30 AM`, `"Không tập gym vào thứ 5"` duplicating habits, blocks scrolling over the fixed left hour column, and unplaced tasks disappearing when saving the Manual Workbench.
  2. **Automated Regression Checks After Every Major Edit:** After each AI-assisted change, `pytest`, JavaScript syntax validation (`node --check`), and interactive browser checks were executed before committing or merging.
  3. **Strict Scope Boundaries Reduce Merge Conflicts:** Explicitly constraining AI from overwriting shared core files (preserving primary files and avoiding unnecessary third-party Python dependencies) kept multi-branch integration clean across all 7 members.

#### 3.2. Representative Prompt Logs (Full Prompt Log — 33 Prompts)

> *Synchronization Note: The prompts below preserve Lê Minh Nhật's original reconstructed English wording (`P01`–`P33`, matching original `Entry 01`–`Entry 33`), with teammate collaboration boundaries aligned and raw commit hashes removed per group formatting standards.*

##### Phase 1 — Core Features, Login, `.ics` Import, Timer & CI (Nov 20, 2026)
- **`P01`** `[Feature · 2026-11-20]` — **Testing Docs, Buffer Stress Test & Calibration API**  
  > "I want to add a few new things for our baseline project. First, update our testing README to match the new v2.1 version. Second, add hard stress tests to check what happens when the extra time buffer is too high (1.70 or more). Third, add a time calibration feature and API so the app can learn from a student's real study time after 7 days, and write tests for it."
  - **Result & Files:** Updated `Testing_System/README.md`, `benchmark_alpha_grid.py`, `alpha_grid_calibration.json`, added `src/calibration.py`, `test_p2_alpha_calibration.py`, and API route in `web/api.py`.
  - **Check:** Ran pytest (`171/171` baseline tests and `39/39` Testing_System tests passed).

- **`P02`** `[Feature · 2026-11-20]` — **User Login & Separate User Data**  
  > "I want to add a new feature for user sign-up and login so each student has their own private schedule data. Please build it using only built-in Python libraries (no extra packages), make sure users cannot access other people's workspaces, make CORS safer, and add tests."
  - **Result & Files:** Added `web/auth.py`, `test_p3_1_auth_multitenant.py`; updated `src/storage.py` and `web/api.py`.
  - **Check:** Ran `test_p3_1_auth_multitenant.py` (`3/3` passed).

- **`P03`** `[Feature · 2026-11-20]` — **Import `.ics` Timetable & Deadlines**  
  > "We need an initial built-in `.ics` timetable importer so students can upload university/LMS schedules without external packages. Handle basic timezone offset, weekly expansion, fixed-vs-deadline separation, preview before save, and tests (keeping the parser clean so teammates can harden RFC 5545 edge cases later)."
  - **Result & Files:** Added `src/ics_importer.py`, `test_p3_2_ics_importer.py`, and `/api/import/ics` in `web/api.py`.
  - **Check:** Ran `test_p3_2_ics_importer.py` (`3/3` passed).

- **`P04`** `[Feature · 2026-11-20]` — **Focus Timer, Calibration Card & Notifications**  
  > "I want to add new features to the Today page: a Focus Timer with 25, 45, and 90 minute options that saves the real time when a student finishes, a small card that suggests a new time buffer with an Apply button, and browser reminders before a study block starts. Please add UI tests too."
  - **Result & Files:** Updated `web/index.html`, `web/app.js`; added `test_p3_3_focus_timer_ui.py`.
  - **Check:** Ran UI tests (`7/7` passed).

- **`P05`** `[Feature + Bug Fix · 2026-11-20]` — **Docker, GitHub Actions CI & Test Client Fix**  
  > "I want to add Docker files so anyone can run the app easily, and add a GitHub Actions workflow to run our tests automatically on every push. Also, I found that our test client stopped working after the login update because of the parameter order in the API functions. I want to fix that so all tests pass again."
  - **Result & Files:** Added `Dockerfile`, `docker-compose.yml`, `.github/workflows/ci.yml`; fixed `web/api.py` and `web/auth.py`.
  - **Check:** Ran all tests (`39/39` Testing_System and `178` baseline tests passed).

- **`P06`** `[Documentation · 2026-11-20]` — **Design Rationale Log**  
  > "I want to add a short note to our project log explaining why we tested the 1.70 time buffer limit, why users confirm calibration changes, and why we avoided extra Python packages for login and `.ics` import."
  - **Result & Files:** Updated `Testing_Plan/CT_Rationale_Log.md`.
  - **Check:** Read through the log to make sure all numbers matched our test results.

##### Phase 2 — UI & Undo Foundation: Undo Skeleton, Saved Chat & File Upload (Nov 28, 2026)
- **`P07`** `[Feature · 2026-11-28]` — **Undo History, Saved Chat State & API Helpers**  
  > "To start our shared UI & Undo improvements without touching main app files yet, build the initial 10-step undo history base in `undo-history.js` (to be integrated and extended with full app snapshots and Manual Workbench `Ctrl+Z` later by teammates), persist the last 30 chat messages across reloads, and add API helpers to edit/delete tasks and fixed classes."
  - **Result & Files:** Added `undo-history.js`; updated `state.js` and `api.js`.
  - **Check:** Checked JS syntax with `node --check`.

- **`P08`** `[Feature · 2026-11-28]` — **Undo Button on Popup & Edit/Delete Controls**  
  > "Wire an initial Undo trigger into schedule-change toast popups on top of the shared `undo-history.js` base, plus Delete in the task detail popup and Edit/Delete controls for fixed classes in the list view."
  - **Result & Files:** Updated `modals.js` and `render-list.js`.
  - **Check:** Checked JS syntax and button actions.

- **`P09`** `[Feature · 2026-11-28]` — **Chat File Upload, Clear Chat & Dev Badges**  
  > "I want to add a file upload button and drag-and-drop to the chat box so users can drop `.ics` timetable files (with a confirm button) or `.pdf`, `.md`, `.txt` assignment files. I also want a button to clear chat messages without deleting tasks, restore chat messages after F5, and show rule and task order badges in Developer Mode."
  - **Result & Files:** Updated `chat-assistant.js`.
  - **Check:** Tested dropping files and reloading the page in the browser.

- **`P10`** `[Testing · 2026-11-28]` — **UI/Undo Integration Tests & Checklist**  
  > "Add regression tests for the initial undo base, saved chat, file upload, delete/edit buttons, and developer-mode badges, and mark the milestone checklist complete."
  - **Result & Files:** Added `tests/ui/test_ics_undo_and_persistence.py`; updated the UI/Undo task checklist.
  - **Check:** Ran pytest and `clean_runner.py --pass`; all passed.

##### Phase 3 — DeepSeek AI Support & UI Bug Fixes (Nov 29 – Nov 30, 2026)
- **`P11`** `[Bug Fix · 2026-11-29]` — **Missing Add Button in User Mode**  
  > "I found that the button to add a task or schedule manually is missing in normal User Mode. I want to fix it so users can see and use it again."
  - **Result & Files:** Updated `index.html`, `app.js`, `render-list.js`.
  - **Check:** Tested the button in the browser.

- **`P12`** `[Feature · 2026-11-29]` — **Add DeepSeek API Support**  
  > "Since Gemini Free Tier can hit rate limits, co-design multi-provider routing so users can switch to DeepSeek API and store their key in Settings alongside Gemini, keeping a shared provider interface for later rate-guard and OpenAI-compatible hardening."
  - **Result & Files:** Updated `chat_brain.py`, `api/app.py`, `ui/app.js`, `index.html`, `chat-assistant.js`, `.env.example`, and `test_chat_brain.py`.
  - **Check:** Tested switching between Gemini and DeepSeek in Settings and ran pytest.

- **`P13`** `[Bug Fix · 2026-11-30]` — **Wrong Day Offset for Current Time**  
  > "I found that the date helper for today's position on the calendar is not working right because it forces the day number to stay inside the current week. I want to fix it so it returns the real day offset."
  - **Result & Files:** Updated `smartschedule/ui/js/utils.js`.
  - **Check:** Checked dates across different weeks.

- **`P14`** `[Bug Fix · 2026-11-30]` — **Red Current-Time Line Bug**  
  > "I found that the red current-time line on the calendar is not working well. Sometimes it shows on the wrong day or stops moving. I want to fix it so it only shows on today's real date and updates live with the clock."
  - **Result & Files:** Updated `app.js`, `render-calendar.js`, `calendar.css`, `render-list.js`.
  - **Check:** Tested across 1/3/5/7-day views in the browser.

- **`P15`** `[Testing · 2026-11-30]` — **Tests for Red Time Line**  
  > "I want to add tests to make sure the red time line always shows on the right day and stays updated with the live clock."
  - **Result & Files:** Added `tests/ui/test_now_line_accuracy.py`.
  - **Check:** Ran pytest; all passed.

- **`P16`** `[Feature · 2026-11-30]` — **Collapsible Overdue Bar & Smaller Date Bar**  
  > "I want to add a UI update so the overdue tasks bar can open and close to save space, add a green Done button to finish tasks faster, and make the date bar smaller."
  - **Result & Files:** Updated `app.js`, `render-calendar.js`, `state.js`, `calendar.css`, `tokens.css`.
  - **Check:** Tested opening, closing, and clicking Done in the browser.

- **`P17`** `[Bug Fix · 2026-11-30]` — **Task Edit Popup & Unsaved Changes Bug**  
  > "I found that editing a task is not working nicely. It opens a big form instead of the small popup, and closing the popup loses my changes. I want to fix it to use the small popup and save changes when closing."
  - **Result & Files:** Updated `app.js`, `index.html`, `input-drawer.js`, `quick-add-task.js`.
  - **Check:** Edited a task, closed the popup, and checked that the edits stayed saved.

- **`P18`** `[Testing · 2026-11-30]` — **Tests for Overdue Bar & Task Edit Fix**  
  > "I want to add tests for the collapsible overdue bar, the smaller date bar, and saving task edits when closing the popup."
  - **Result & Files:** Added `tests/ui/test_overdue_scrubber_and_edit_fix.py`.
  - **Check:** Ran pytest; all passed.

- **`P19`** `[Bug Fix / Cleanup · 2026-11-30]` — **Remove Extra Add Buttons**  
  > "I found that there are extra 'Thêm việc / Lịch' buttons that we don't need anymore. I want to remove them and update any tests that check for them."
  - **Result & Files:** Updated `index.html`, `render-list.js`, and 3 test files.
  - **Check:** Checked the UI and ran tests.

- **`P20`** `[Bug Fix · 2026-11-30]` — **Broken Day-Chip Style in Calendar Popover**  
  > "I found that the day buttons inside the start-day calendar popup lost their style and look broken. I want to fix their CSS so they look clean again."
  - **Result & Files:** Updated `smartschedule/ui/css/calendar.css`.
  - **Check:** Opened the popover in the browser to confirm the buttons looked right.

##### Phase 4 — Manual Workbench Fixes, Better AI Chat & UI Polish (Dec 1, 2026)
- **`P21`** `[Feature · 2026-12-01]` — **Collapsible Unscheduled Tasks Bar**  
  > "I want to add a UI update so the unscheduled tasks bar can open and close just like the overdue tasks bar."
  - **Result & Files:** Updated `calendar.css`, `render-calendar.js`, `state.js`.
  - **Check:** Tested expanding and collapsing the bar in the browser.

- **`P22`** `[Bug Fix · 2026-12-01]` — **Manual Workbench UI & Pin Save Bugs**  
  > "I found a few bugs in the Manual Workbench that are not working right: the side cards have uneven sizes, the right-click menu gets cut off, and pinned tasks lose their pin after I click Save. I want to fix all three."
  - **Result & Files:** Updated `workbench.css` and `chat-options-workbench.js`.
  - **Check:** Tested dragging, right-clicking, pinning, and saving in the browser.

- **`P23`** `[Bug Fix · 2026-12-01]` — **Pinned Tasks Moving During Re-Schedule**  
  > "I found that when the app updates or re-builds the schedule, tasks that I already pinned and other tasks that don't clash with anything still get moved around. I want to fix the scheduler so pinned and non-clashing tasks stay in place."
  - **Result & Files:** Updated `schedule_options.py`, `ergonomic_engine.py`, `app.js`.
  - **Check:** Pinned tasks, added a new task via chat, and checked that pinned tasks did not move.

- **`P24`** `[Testing · 2026-12-01]` — **Tests for Unplaced Bar, Workbench & Pins**  
  > "I want to add tests for the collapsible unscheduled bar, the workbench UI fixes, and keeping pinned tasks locked."
  - **Result & Files:** Added `tests/ui/test_ui_fix_unplaced_workbench_and_pin.py`.
  - **Check:** Ran pytest; all passed.

- **`P25`** `[Feature · 2026-12-01]` — **Better Vietnamese Chatbot Understanding & Test Script**  
  > "I want to make the AI chatbot understand Vietnamese much better. Right now it still gets confused by natural wording, dates like 'ngày mai' or 'cuối tuần này', and words like 'nó' or 'việc vừa tạo'. Make the AI think step by step before picking an action, give it a clear 14-day date list, add more Vietnamese examples, handle messy JSON safely, and build a 42-case Vietnamese test script so we can check its accuracy."
  - **Result & Files:** Updated `chat_brain.py`, `brain_executor.py`, `handlers.py`, `scope_guard.py`, `task_tracer.py`, `llm_providers.py`, `llm_diagnose.py`; added `test_understanding_improvements.py`.
  - **Check:** Ran offline tests and tested with `llm_diagnose.py`.

- **`P26`** `[Bug Fix · 2026-12-01]` — **Chatbot Guessing Duration & Mixing Up Chat Turns**  
  > "I found that multi-turn chat is not working right for weekly classes. When I say 'Tôi cần đi học tiếng anh vào 19h40 mỗi tối', the bot guesses 60 minutes instead of asking how long it is. Then when I reply 'Thời gian là 90 phút', it gets confused and applies 90 minutes to an older PDF task from earlier. I want to fix this so the bot asks when duration is missing, can update fixed events, and always connects short replies to the last message."
  - **Result & Files:** Updated `brain_executor.py`, `handlers.py`, `chat_brain.py`, `llm_diagnose.py`, and `test_understanding_improvements.py`.
  - **Check:** Re-tested the exact 2-message flow and ran pytest.

- **`P27`** `[Bug Fix · 2026-12-01]` — **Clock Time Parsing & Profile Validation Bug**  
  > "I found a bug where some clock times are not parsed properly in the chat executor, and duration is not passed to the validator when updating a user profile. I want to fix both and add tests."
  - **Result & Files:** Fixed `brain_executor.py` and added test cases to `test_understanding_improvements.py`.
  - **Check:** Ran pytest; all passed.

- **`P28`** `[Feature + Bug Fix · 2026-12-01]` — **Fix "1h30" Mistaken for 1:30 AM & Give AI More Context**  
  > "I found that when I type 'Mình cần tập gym 3 buổi trong tuần, mỗi buổi khoảng 1h30 phút', the app is not working right. It thinks '1h30' means 1:30 AM and blocks it because that is sleep time. I want to fix this so duration like '1h30 phút' is not mixed up with clock time, and also send more schedule info and recent messages to the AI so it understands the full picture."
  - **Result & Files:** Updated `brain_executor.py`, `handlers.py`, `chat_brain.py`, `llm_diagnose.py`, and `test_understanding_improvements.py`.
  - **Check:** Tested `"1h30 phút"` again and confirmed no false sleep error.

- **`P29`** `[Bug Fix + Feature · 2026-12-01]` — **Fix "Avoid Day" Prompts Creating Duplicate Habits**  
  > "I found that telling the bot not to do a habit on a certain day is not working right. After I add gym 3 times a week and say 'Không tập gym vào thứ 5', the app adds extra duplicate gym blocks and shows 3 options that move my other tasks. I want to add a real 'avoid days' feature across the whole app so saying not to do a habit on Thursday simply updates the old habit without making duplicates or moving other tasks, and grow our test list to 52 cases."
  - **Result & Files:** Updated 10 files across models, controller, solvers, chat executor, `chat_brain.py`, `llm_diagnose.py`, and `test_understanding_improvements.py`.
  - **Check:** Ran `76` offline logical tests (all passed) and re-tested `"Không tập gym vào thứ 5"`.

- **`P30`** `[Documentation · 2026-12-01]` — **Write QA Bug & Fix Summary**  
  > "I want to put all the UI bugs, chatbot fixes, and tricky prompt cases I tested into one clear Vietnamese summary file so my team can read everything easily."
  - **Result & Files:** Added `v1.0-alpha-plan/UI-UX_Improvement/LMN_feedback_final.md`.
  - **Check:** Checked all notes and test counts against our actual runs.

- **`P31`** `[Feature + Bug Fix · 2026-12-01]` — **Big UI Polish, Biorhythm Sync & Multi-Item Chat Fixes**  
  - *UI Fixes:*
    > "I found a few UI bugs while testing and want to fix them: status tags on calendar blocks hide the task name, so move them to the bottom; tasks slide over the left time column when scrolling sideways; toast popups need a centered close button, click-to-close, and a max of 5 at once; the 'Set new duration' button sticks out of its box; hide Developer Mode from normal users; make the Quick-Add popup bigger and cleaner; remove duplicate error popups; and add a 'Manual Edit' button in the top bar that keeps unscheduled tasks so they don't vanish on Save."
  - *Biorhythm & Profile Sync:*
    > "I found that Personal Profile is shown twice in Settings and Biorhythm, and changing settings or taking the quiz does not always update the real scheduler. I want to move Personal Profile into the Biorhythm tab, stop showing old cached info, and make sure every profile setting actually works with the solver."
  - *Multi-Item Chat & Cleaner Replies:*
    > "I found that writing multiple tasks with commas only adds the first one, saying 'xóa các task học lý thuyết' only deletes one task, fixed daily classes like 'Học bài mỗi ngày vào 21h' get moved to random times, and bot replies have too many technical terms and error codes. I want to fix adding and deleting multiple items at once, keep fixed-time classes at their exact time, make Vietnamese replies short and friendly, keep error messages to one simple line, and add a sample `.ics` file plus tests."
  - **Result & Files:** Updated 37 files across UI, NLP, API, and Core; added `sample_test_schedule.ics`, `Chat_Test_Suites.md`, `test_profile_coefficients_sync.py`, and `test_ui_ux_improvements.py`.
  - **Check:** Ran `34` UI tests and `79` profile/logic tests (all passed), and tested all flows in the browser.

##### Phase 5 — Wake-Up Break, Partial Batch Save, Smarter Chat (Dec 4 – Dec 9, 2026)
- **`P32`** `[Feature + Bug Fix · 2026-12-04]` — **15-Minute Wake-Up Break, Partial Batch Save, Smarter Chat & Calendar Visibility Fix**  
  - *Wake-Up Break:*
    > "I want to add a new rule so the app never puts a task right at the exact minute a student wakes up. Please add a 15-minute wake-up break right after sleep across the whole scheduler and evaluator, and write tests for it."
  - *Partial Batch Save & Smarter Chat:*
    > "I found that when a user adds several tasks at once and just one of them clashes with another event, the whole group fails. I want to fix this so the valid tasks get saved right away, and the clashing ones wait cleanly for the user to fix in the next turn. I also want to upgrade the chatbot to send real multi-turn chat history and better daily workload info."
  - *Calendar Block Visibility:*
    > "I found that some scheduled blocks do not show up on the calendar because of a day-index bug, and users can miss blocks placed outside their current screen view. I want to fix the bug, add a banner that jumps to off-screen blocks, and add tests."
  - **Result & Files:** Updated 31 files across Core, API, NLP, UI, and Evaluator; added 4 new test files (`test_wake_up_buffer_rule.py`, `test_batch_partial_conflict_deferral.py`, `test_chat_brain_smart_upgrade.py`, `test_calendar_block_visibility.py`).
  - **Check:** Ran all 4 new test suites plus benchmark and edge-case tests; merged PR #21 cleanly.

- **`P33`** `[Documentation · 2026-12-09]` — **User Guide & Prompt Tips**  
  > "I want to add a simple, clear Vietnamese User Guide and Prompt Handbook so new students can learn the app in 60 seconds, see how all 6 main screens work, and read good example prompts that match our in-app Guide tab."
  - **Result & Files:** Added `docs/USER_GUIDE.md`.
  - **Check:** Checked every button name and step against the live web app.

---

### Section 4: Lê Tiến Bình (`25125007`) — Builder 1

- **AI Tools Used:** **Gemini Web** *(Theoretical Cross-Checking & Critique)* and **Antigravity IDE** *(Gemini models)*

#### 4.1. AI Workflow & Output Verification

Throughout the project, I never granted AI unrestricted authority to guess architecture or pick designs autonomously and generate bulk code. Every instruction operated strictly under a **User Reasoning First → AI Audit, Blind-Spot Critique & Feasibility Verdict → Implementation Only After Approval** loop: **Gemini Web** served as the theoretical reviewer, while **Antigravity IDE** (Gemini models) evaluated codebase impact and implemented changes strictly within the approved design boundaries.

- **Key Principles & Practical Workflow:**
  1. **Separating Theoretical Critique (Gemini Web) from Implementation (Antigravity):** Always selected core mathematical models independently (`672/1344` slots, *Lexicographic Ranking*, *Plant-a-Witness*, Bayes–EWMA shrinkage) and challenged Gemini Web to expose edge-case blind spots before opening the IDE.
  2. **Leading with Personal Diagnosis & Reasoning Before Any Build/Fix:** Prior to authoring or fixing any module (*Cross-Week Adapter*, *Local Repair*, `2/3–1/3` Workbench, Week-1 bounded two-tier collision rules, 10-step Undo, natural-language Excel/PDF exports), always stated explicit causal hypotheses or root-cause diagnoses for AI to evaluate side effects before touching files.
  3. **Specifying Independent Verification & Adversarial Red-Team Vectors:** Instead of asking for generic tests, pre-defined concrete criteria including *Contrast Pairs*, 7 *Red-Team* attack vectors (`NaN/Inf/Bool`, `"nửa đêm"`/`"bây giờ"`), light/heavy benchmark comparisons, and multi-turn Gemini API stability audits.
  4. **Direct Live Acceptance at `100%` Zoom & Regression Locking:** Every deliverable was manually verified at `100%` browser zoom (exact day-slot red collision flash, bidirectional Mini-Chat tray/grid targeting, visual PDF/Excel output inspection) and locked with regression tests.

#### 4.2. Representative Prompt Logs (Full Prompt Log — 57 Prompts)

> Below are `57` representative prompts across `5` development phases (ordered chronologically, combining **Hypothesis Critique & Boundary Verdicts on Gemini Web** with **Reasoning Presentation → AI Evaluation → Implementation / Verification / Red-Teaming on Antigravity IDE**). Each entry preserves the original Vietnamese prompt verbatim, illustrating active authorial control prior to AI evaluation and implementation.

##### Phase 1: Baseline Foundation, Discrete Time Grid & 4 Classical Solvers (`P01` – `P10`)

- **`P01`** `[Gemini Web · Representation Model Verdict]`  
  Với bài toán lập lịch học tập cá nhân 7 ngày, tôi chọn biểu diễn thời gian dạng mảng rời rạc `672` slots (`15` phút/slot) thay vì danh sách khoảng thời gian liên tục vì cho rằng mảng rời rạc kiểm tra va chạm trực tiếp nhanh và dễ khóa bất biến hơn. Hãy phản biện và phán quyết xem lập luận này có bị phá sản trước các ca biên (phiên học vắt qua nửa đêm, tác vụ thời lượng lẻ) hay ảnh hưởng thế nào đến độ phức tạp của `EDF`, `LST`, `WSPT` và *Branch-and-Bound Backtracking*.

- **`P02`** `[Gemini Web · Data Architecture Evaluation]`  
  Tôi lập luận rằng phải tách rạch ròi thực thể đầu vào (`Task`, `FixedEvent`, `CommitmentsProfile`) khỏi 4 trạng thái lưới giải thuật (`FREE`, `OCCUPIED`, `SLEEP`, `BLOCK`) ngay từ bản Baseline thuần tất định, để sau này khi gắn hệ số đệm và nhịp sinh học vào không làm vỡ chữ ký hàm. Hãy đánh giá xem cách tách lớp dữ liệu này còn thiếu trường ràng buộc kiểu nào trước khi tôi chốt bản vẽ dữ liệu.

- **`P03`** `[Antigravity · Hard-Invariant Rationale → Evaluation & Build]`  
  Theo nguyên tắc thiết kế của tôi, mọi nghiệm lịch xuất ra đều phải đi qua một cửa lọc 5 ràng buộc cứng trước khi tối ưu (không đè lịch cố định, khóa giờ ngủ tối thiểu, chỉ đặt vào khe `FREE`, xong trước hạn chót và tôn trọng thứ tự `A -> B`), thà báo bất khả thi chứ không xuất lịch sai thực tế. Hãy phán quyết xem 5 bất biến này còn kẽ hở nào ở ca chuyển ngày hay chuỗi phụ thuộc dài không; nếu đã kín, hãy cài đặt `TimeGridManager` (lưới `672` slots) và lớp nền `BaseScheduler` theo đúng khung này.

- **`P04`** `[Antigravity · 4-Solver Baseline Rationale → Evaluation & Build]`  
  Để đánh giá khách quan giữa tốc độ heuristic và chất lượng cận tối ưu trong khung thời gian phản hồi nhanh, tôi chọn cài 4 bộ giải kế thừa chung `BaseScheduler`: `GreedyEDFSolver`, `GreedyLSTSolver`, `GreedyWSPTSolver` (đại diện cho 3 luật ưu tiên kinh điển theo hạn chót, độ rảnh và mật độ trọng số) cùng `BacktrackingSolver` đặt ngưỡng cắt `500` nút duyệt để tránh treo luồng. Hãy thẩm định xem ngưỡng `500` nút có đủ an toàn trên lưới `672` slots và hợp đồng `ScheduleOutput` đã đồng nhất chưa rồi mới triển khai đủ 4 bộ giải theo đúng thiết kế đó.

- **`P05`** `[Antigravity · Tiered Repair Rationale → Evaluation & Build]`  
  Khi người dùng phát sinh việc bận mới, tôi lập luận rằng tái tạo lại toàn bộ lịch ngay lập tức sẽ phá vỡ thói quen người dùng; do đó `LocalRepairEngine` phải đi qua 3 tầng leo thang: *Local Insertion* (nhét khe trống giữ nguyên mọi khối khác) → *Ripple-Shift* (chỉ đẩy nhẹ việc lân cận) → *Full Rebuild* (bất khả kháng), đo chất lượng bằng `stability_score`. Hãy đánh giá điều kiện chuyển tầng xem có nguy cơ lặp vô hạn hay giảm ổn định ngoài ý muốn không rồi mới cài đặt đúng mô-đun này.

- **`P06`** `[Antigravity · Isolated Unit Testing Rationale → Evaluation & Testing]`  
  Tôi cho rằng chạy thử tổng thể dễ che giấu lỗi sai từng tầng, nên bắt buộc phải viết test đơn vị cô lập 3 rủi ro cốt lõi của Baseline: ánh xạ ngày/giờ và ngủ vắt qua nửa đêm (`test_time_grid`), cửa chặn 5 bất biến cứng (`test_constraints`), và tính tất định cùng seed cho kết quả cùng mã băm trên `T01–T10` (`test_edf_solver` qua `benchmark_runner.py`). Hãy phán quyết xem 3 nhóm khẳng định này đã bao phủ đủ ca biên Baseline chưa rồi mới tạo và chạy bộ test.

- **`P07`** `[Gemini Web · Infeasibility Classification Verdict]`  
  Khi tôi áp đặt thêm khoảng nghỉ bắt buộc `15` phút sau phiên sâu và đánh dấu các vùng đệm ngắn dưới `30` phút (*Dead-Zone*), tôi suy đoán sẽ xuất hiện tình trạng tổng giờ rảnh còn dư nhưng không thể xếp bất kỳ phiên nào vào khe hở. Hãy phán quyết ranh giới toán học giữa lỗi thiếu tổng quỹ giờ (`CAPACITY_SHORTAGE`) và lỗi phân mảnh khe trống (`FRAGMENTATION_FAILURE`) để tôi đưa vào mã phân loại lỗi cho chuẩn.

- **`P08`** `[Antigravity · Shared Registry Rationale → Evaluation & Refactor]`  
  Theo tôi, việc để `ScheduleController` và `LocalRepairEngine` tự khởi tạo rời rạc từng bộ giải sẽ dẫn tới lệch cấu hình khi nhóm thêm thuật toán mới; đồng thời phải tách `EDF` làm mốc đối chứng năng lượng-mù (*Energy-Blind*) bất biến thì mới đo được giá trị thật của `SCORED_GREEDY`. Hãy rà soát toàn bộ điểm gọi trong repo để đánh giá rủi ro đứt gãy luồng hiện tại, nếu an toàn mới tái cấu trúc sang `SOLVER_REGISTRY` dùng chung theo hướng này.

- **`P09`** `[Antigravity · 14-Day Horizon Rationale → Evaluation & Build]`  
  Từ thực tế sinh viên thường bị mù trước hạn chót đầu tuần sau nếu giao diện chỉ hiện 7 ngày, tôi quyết định mở rộng lưới tối đa lên `14` ngày (`1344` slots) gắn định dạng ngày tường minh `DD/MM/YYYY` và gắn thanh trượt ngang (*horizontal scrubber*) đồng bộ hai chiều trên Lab Workbench thay vì co hẹp bề rộng cột. Hãy đánh giá xem việc đồng bộ cuộn ngang trên `14` cột có gây giật khung hình hay lệch trục ngày không rồi mới build theo bố cục này.

- **`P10`** `[Antigravity · Week-Boundary Offset Diagnosis → Verdict & Patch]`  
  Qua suy luận trên lưới `1344` slots, tôi nghi ngờ điểm gãy dễ xảy ra nhất là phép tính chỉ số ở ranh giới chuyển từ ngày 7 sang ngày 8 (tràn slot `671 -> 672`) và nguy cơ `EDF` đọc nhầm trọng số nhịp sinh học khi đổi hồ sơ. Hãy thẩm định mã nguồn để phán quyết xem hai giả thiết lệch chỉ số này có đúng là nguyên nhân gốc không; nếu đúng, viết test quy đổi `DD/MM/YYYY` + test bất biến `EDF` rồi mới vá dứt điểm theo đúng chẩn đoán này.

##### Phase 2: Upgrading `Checker v2.1`, `FuzzGenerator v2` & Ergonomic Optimization (`P11` – `P20`)

- **`P11`** `[Gemini Web · Anti-Goodhart Ranking Verdict]`  
  Tôi nhận thấy thang điểm trung bình cộng (`0–100`) dễ tạo hiệu ứng Goodhart: một lịch khớp giờ vàng rất cao có thể bù điểm để che giấu lỗi bỏ giờ nghỉ giải lao hay dồn tải quá mức trong ngày. Vì vậy tôi chuyển sang xếp hạng từ điển phân tầng (*Lexicographic Ranking*). Hãy đóng vai phản biện để phán quyết xem vector ưu tiên nhiều cấp này còn sót tình huống nào cho phép lịch vi phạm mềm vượt mặt lịch chuẩn mực không.

- **`P12`** `[Gemini Web · Plant-a-Witness Generator Verdict]`  
  Nếu sinh đề ngẫu nhiên thuần túy thì không biết chắc một đề xếp thất bại là do bộ giải yếu hay do đề vốn vô nghiệm. Tôi chọn cơ chế **Plant-a-Witness** (cấy một nghiệm mẫu hợp lệ lên lưới trước rồi mới sinh hạn chót xoay quanh nghiệm đó) để chia dứt điểm `LOOSE`, `TIGHT`, `OVERLOAD`. Hãy thẩm định các điều kiện biên của cách sinh này xem còn trường hợp nào khiến đề `OVERLOAD` thật vẫn lọt nghiệm hay đề `TIGHT` bị mâu thuẫn ngầm không.

- **`P13`** `[Antigravity · Judge Isolation Rationale → Audit & Spec Lock]`  
  Theo nguyên tắc kiểm định khách quan của tôi, mã bộ chấm điểm trong `Testing_System` tuyệt đối không được dùng chung hàm hay giả thiết ngầm từ `smartschedule/`, nếu không thì kết quả benchmark sẽ tự thiên vị. Hãy kiểm tra toàn bộ `Testing_System` hiện tại, phán quyết từng cổng kiểm tra xem chỗ nào còn dính logic của bộ giải, tách sạch và khóa thành bản đặc tả `Problem_Statement_And_Checker_Spec.md`.

- **`P14`** `[Antigravity · Checker v2.1 4-Pillar Rationale → Evaluation & Build]`  
  Tôi chốt thiết kế **`Testing_System Checker v2.1`** trên 4 trụ cột kiểm định từ nặng đến nhẹ: (1) bất biến cứng & Cổng mật độ quá tải, (2) khoảng nghỉ 15p & kiểm tra giấc ngủ trên vòng 24 giờ liên tục qua nửa đêm (tính *Social Jetlag* theo chuẩn Smarr & Schirmer), (3) điểm sinh học – gom cụm – chuyển ngữ cảnh, và (4) bộ so sánh từ điển 10 cấp. Hãy thẩm định toán học của phép xoay vòng 24 giờ qua nửa đêm và thứ tự ưu tiên 10 cấp trước khi build theo đúng đặc tả này.

- **`P15`** `[Antigravity · Multi-Profile Fuzzing Rationale → Evaluation & Build]`  
  Để bộ giải không học vẹt vài ca test đẹp tự tạo, tôi thiết kế **`FuzzGenerator v2`** mô phỏng các hồ sơ sinh viên khác nhau (*tuần thi cử, tuần bận, lịch bất đối xứng, học sinh*), chạy được khung `7` hoặc `14` ngày, kèm đồ thị phụ thuộc DAG và cờ `witness_verified`. Hãy đánh giá tính hợp lý của phân phối ràng buộc trong từng hồ sơ xem có tự mâu thuẫn DAG không rồi mới build bộ sinh này.

- **`P16`** `[Antigravity · Contrast Pairs Rationale → Evaluation & Test]`  
  Lập luận của tôi là cách chắc chắn nhất để chứng minh `Checker v2.1` không bị nghịch lý thứ hạng là dùng phép thử *Contrast Pairs*: tạo hai lịch y hệt nhau về điểm giờ học, chỉ khác ở việc một lịch cắt xén giờ nghỉ giải lao — lịch vi phạm nghỉ bắt buộc phải xếp dưới tuyệt đối. Hãy phản biện và thẩm định xem cặp đối chứng này còn kẽ hở nào khiến bộ chấm bị đánh lừa không rồi mới viết test xác nhận `0` nghịch lý trên `Testing_System/tests`.

- **`P17`** `[Antigravity · Algorithmic Bottleneck Diagnosis → Verdict & Kernel Build]`  
  Quan sát nhật ký lỗi từ `FuzzGenerator v2`, tôi chẩn đoán các bộ giải tham lam rớt hạn chót sát và dính cảnh báo dồn ngày là do hai điểm nghẽn: kiểm tra khe trống tuyến tính quá chậm và xếp việc cha không tính áp lực hạn chót của các việc con phía sau trên DAG. Phương án tôi đề xuất cho hạt nhân công thái học mới là dùng **prefix-sum `O(1)`**, **đẩy lùi hạn chót theo DAG ngược**, kết hợp **cứu hạn *Kempe ejection*** trong `HYBRID_ALNS`. Hãy phán quyết xem cơ chế *Kempe ejection* có nguy cơ phá bất biến cứng hay vượt ngưỡng thời gian không rồi mới cài đặt theo đúng kiến trúc này.

- **`P18`** `[Antigravity · Fair 6-Solver Comparison Rationale → Evaluation & Benchmark]`  
  Để khẳng định hạt nhân công thái học mới thực sự vượt trội chứ không đánh đổi bằng cách vi phạm ràng buộc, tôi yêu cầu chạy cùng lúc cả 6 bộ giải trên cùng bộ kịch bản chuẩn và fuzz ngẫu nhiên, ghi nhận đủ tỷ lệ vi phạm cứng, `SUBOPT`, thứ hạng trung bình và thời gian thực thi. Hãy đánh giá và xác nhận tính công bằng đầu vào giữa 6 bộ giải (cùng seed, cùng ràng buộc) rồi mới chạy benchmark trích xuất bảng đối chứng.

- **`P19`** `[Antigravity · Team Invariant Boundary Lock → Evaluation & Handoff]`  
  Nhằm ngăn đồng đội vô tình nới lỏng ràng buộc cứng của bộ chấm điểm khi phát triển các tính năng khác, tôi chủ trương khóa lại lệnh kiểm định, hợp đồng JSON của `Checker v2.1` và danh sách bất biến cấm sửa vào tài liệu `HANDOFF_SUMMARY_AND_NEXT_TASKS.md`. Hãy thẩm định độ chính xác của danh sách bất biến, tên hàm và đường dẫn thực tế trong repo xem có bị lệch không rồi mới xuất bản tài liệu bàn giao này.

- **`P20`** `[Antigravity · UX Clutter Reduction Rationale → Evaluation & Edits]`  
  Theo đánh giá UX của tôi, người dùng cuối bị rối mắt bởi khối đã hoàn thành vẫn nằm chắn chỗ, áp lực bởi đồng hồ đếm thừa trong hộp chi tiết và khó hiểu trước các thông báo mã lỗi kỹ thuật; đồng thời họ cần tự chỉnh được thời lượng mục tiêu. Hãy đánh giá xem việc tự ẩn/dọn khối đã xong có làm sai lệch dữ liệu thống kê ở backend không rồi mới cập nhật đúng các điểm UX này.

##### Phase 3: Cross-Week Adaptation (`CrossWeekPreferenceAdapter`), Conversational Local Repair & Red-Team Testing (`P21` – `P31`)

- **`P21`** `[Gemini Web · Bayes–EWMA Boundary Verdict]`  
  Để lịch tự học tốc độ làm bài của từng sinh viên mà không bị nhảy hệ số quá lố chỉ sau một tuần trễ hạn cá biệt, tôi thiết kế công thức co rút Bayes–EWMA ($\hat{\alpha}_{c,\ell}$ với $\kappa = 3$ và chặn trần $[1.00,\, 1.60]$). Hãy thử nghiệm trên 3 kịch bản giả lập ($n_c = 1, 3, 10$ tuần kèm một ngoại lai làm lố giờ gấp đôi) rồi phán quyết xem độ nhạy công thức đã an toàn hay có nguy cơ tiến sát ngưỡng gãy $\alpha \ge 1.70$.

- **`P22`** `[Gemini Web · Multi-Week Adaptation Activation Threshold Verdict]`  
  Tôi lập luận nên kết hợp đối chiếu khung giờ sinh học tự khai ban đầu với hiệu suất làm việc thật trích từ nhật ký (`completion_logs`, `timeline_logs`), đồng thời khoanh vùng các khung giờ gián đoạn lặp (`chronic_disruption_zones`); nhưng điều tôi lo ngại là tuần đầu ít mẫu hoặc một sự cố bất khả kháng đơn lẻ sẽ đánh lừa hệ thống. Hãy phân tích và phán quyết ngưỡng mẫu tối thiểu để chặn hiện tượng nhận diện nhầm trước khi tôi chốt đặc tả.

- **`P23`** `[Antigravity · Layered 4-Stage Plan Rationale → Evaluation & Roadmap Lock]`  
  Để tránh lỗi tầng web làm hỏng logic toán học phức tạp của thích nghi đa tuần, tôi tự chia kế hoạch tích hợp làm 4 chặng kiểm chứng nối tiếp trong `smartschedule/core/` và `smartschedule/api/`: `Stage 1: CrossWeekPreferenceAdapter` thuần lõi → `Stage 2: Conversational LocalRepair` → `Stage 3: FastAPI Endpoints & Multi-Week Sim` → `Stage 4: Audit Gate & Regression Tests`. Hãy đọc mã nguồn hiện tại, phán quyết xem ranh giới chia 4 chặng này có phát sinh phụ thuộc vòng hay thừa bước nào không rồi mới khóa lộ trình build theo kế hoạch này.

- **`P24`** `[Antigravity · Pure-Core Stage 1 Rationale → Evaluation & Build]`  
  Đúng theo thiết kế `Stage 1` tôi đã chốt là lớp thuần toán học độc lập hoàn toàn với FastAPI hay SQLite để dễ kiểm thử hồi quy, tôi định hình `CrossWeekPreferenceAdapter` thực hiện co rút Bayes–EWMA theo nhóm môn & độ nặng, phát hiện dịch chuyển khung giờ tỉnh táo kèm lời giải thích, tự điều chỉnh nhịp nghỉ sau tuần quá sức và khoanh vùng gián đoạn lặp. Hãy thẩm định xem ranh giới dữ liệu vào/ra giữa lớp lõi này và nhật ký có thiếu trường nào so với spec không rồi mới build đúng theo đặc tả này.

- **`P25`** `[Antigravity · Schedule Stability Stage 2 Rationale → Evaluation & Build]`  
  Ở `Stage 2`, lập luận của tôi khi nối hội thoại sự cố đột xuất (`disruption_chat.py`) vào `LocalRepairEngine` là: bất kể bận 1 buổi hay nhiều ngày, hệ thống tuyệt đối không được xê dịch các khối đã ghim hoặc đã hoàn thành, chỉ nới bớt các việc ưu tiên thấp khi thiếu khe trống nhằm giữ `stability_score` $\ge 90\%$. Hãy phán quyết các tình huống biên khi toàn bộ khung thay thế đều kẹt lịch rồi mới triển khai theo nguyên tắc này.

- **`P26`** `[Antigravity · API Safety Stage 3 Rationale → Critique & Build]`  
  Với `Stage 3`, tôi yêu cầu các endpoint FastAPI (khởi tạo tuần hiện tại, chỉnh sửa/xóa lẻ tác vụ và chạy mô phỏng đa tuần) không được đẩy thẳng dữ liệu thô từ client vào lõi tính toán mà phải qua tầng chuẩn hóa và ràng buộc hợp lệ. Hãy phản biện và đánh giá lược đồ schema đầu vào/đầu ra tôi đưa ra xem còn khe hở dữ liệu nào không rồi mới cài đặt đúng các endpoint này.

- **`P27`** `[Antigravity · Red-Team Audit Against Self-Defined Attack Vectors]`  
  Áp dụng góc nhìn **Red-Team**, tôi phán đoán việc tin vào type hint Python ở tầng lõi và API sẽ gãy ngay trước 4 nhóm đầu vào độc hại: số thực đặc biệt (`NaN`, `Inf`), kiểu `bool` lọt qua kiểm tra số nguyên, các cụm giờ tiếng Việt dễ hiểu nhầm như `"nửa đêm"`, và phép cắt trừ khoảng chồng lấn hoặc đồng bộ `OverloadReport`. Hãy tấn công trực diện `cross_week_adapter.py`, `disruption_chat.py` và các endpoint mới theo đúng những giả thiết này để phán quyết rõ chỗ nào đang vỡ.

- **`P28`** `[Antigravity · 7 Red-Team Patch Rules → Verification & Fix]`  
  Từ 7 lỗ hổng Red-Team vừa phát hiện, tôi chốt hướng xử lý chuẩn cho từng điểm (chuẩn hóa `OverloadReport`, từ chối thẳng `NaN/Inf/Bool`, bóc tách chuẩn `"nửa đêm"`/`"bây giờ"` tiếng Việt, trừ khoảng trống không sinh độ dài âm và đồng bộ hook kiểm định). Hãy đánh giá xem các bản vá này có phá vỡ caller cũ không rồi mới sửa code và nâng bộ test độc lập vượt mốc 25 test pass `100%`.

- **`P29`** `[Antigravity · Dual-Chat Isolation UX Rationale → Verdict & Build]`  
  Từ góc độ người dùng, tôi nhận định việc đổ chung lịch sử chat giữa Trợ lý chính và Calendar Copilot cạnh lịch tuần sẽ gây loạn ngữ cảnh; hơn nữa đoạn giải thích nhịp sinh học quá dài làm người dùng ngại đọc và thiếu thông báo quy tắc bảo vệ dễ gây hiểu lầm app tự ý đổi lịch. Hãy thẩm định kiến trúc quản lý state giao diện hiện tại để phán quyết xem việc tách riêng 2 kho lịch sử chat, rút gọn tóm tắt nhịp sinh học và gắn tooltip bảo vệ có gây lệch luồng gọi API không rồi mới chỉnh sửa theo đúng hướng này.

- **`P30`** `[Antigravity · Isolated Dual-Chat Test Rationale → Evaluation & Test]`  
  Để bảo đảm sửa đổi UX ở trên không tái lỗi ngầm, tôi quy định test độc lập phải chứng minh được: thực hiện các thao tác thêm/sửa lịch liên hoàn tuyệt đối không làm trộn chéo lịch sử của hai khung chat, tóm tắt nhịp sinh học hiển thị đúng chuẩn ngắn gọn và tooltip bảo vệ khớp dữ liệu thật. Hãy đánh giá xem kịch bản kiểm thử tôi đặt ra còn sót trạng thái rẽ nhánh nào không rồi mới viết và chạy kiểm thử độc lập.

- **`P31`** `[Antigravity · 4-Week Contract Consistency Rationale → Cross-Check & Verdict]`  
  Trước khi ghép nhánh, tôi lo ngại hợp đồng dữ liệu giữa `CrossWeekPreferenceAdapter` và trình mô phỏng hành vi học sinh đa tuần có thể lệch nhau về tên trường hoặc đơn vị khi chạy qua nhiều vòng lặp liên tiếp. Hãy đối chiếu và đánh giá hợp đồng dữ liệu vào/ra qua trọn chu trình tự học 4 tuần để phán quyết xem hai mô-đun đã khớp hoàn toàn hay còn điểm vênh nào cần chỉnh.

##### Phase 4: Gemini API Quality Audit & Building the `2/3–1/3` Manual Workbench (`P32` – `P42`)

- **`P32`** `[Antigravity · Gemini API Audit Hypothesis → Live Probing & Findings]`  
  Tôi đặt giả thiết rằng dù API trả về HTTP 200 nhưng khi nhét ngữ cảnh app phức tạp gồm nhịp sinh học, lịch lặp và ràng buộc giấc ngủ, Gemini vẫn có thể bỏ sót tham số biên. Hãy kéo nhánh mới nhất về, gửi thử các tình huống thực tế và phán quyết trung thực mức độ hiểu đúng ngữ cảnh ứng dụng của lời gọi API hiện tại trước khi bàn hướng tối ưu.

- **`P33`** `[Antigravity · Context Dilution Diagnosis & Compressed Payload Spec → Critique & Fix]`  
  Từ kết quả đối chiếu, tôi nhận định lỗi trôi ngữ cảnh và vỡ cấu trúc JSON khi lịch sử chat dài ra bắt nguồn từ việc nhồi toàn bộ hội thoại thô cùng JSON lịch dày đặc khiến mô hình bị phân tán chú ý. Phương án tôi chốt là nén trạng thái lịch hiện tại thành một bản tóm tắt cấu trúc gọn đặt ngay trước cửa sổ các lượt chat gần nhất và khóa chặt ràng buộc đầu ra. Hãy phản biện xem cách nén ngữ cảnh này có làm rơi ý định của người dùng ở lượt trước đó không rồi mới sửa lại format prompt gửi API theo đúng cấu trúc này.

- **`P34`** `[Antigravity · Long-Conversation Acceptance Standard → Multi-Turn Test & Verdict]`  
  Tôi không tin kết quả kiểm thử một lượt đơn lẻ vì độ ổn định của LLM chỉ lộ ra khi hội thoại dài kết hợp đổi trạng thái liên tục. Hãy thực thi kịch bản kiểm chứng lặp đi lặp lại trên nhiều hội thoại dài nhiều lượt xen kẽ bấm trực tiếp các nút chức năng chính trên giao diện để đánh giá độ ổn định đầu ra của AI và phán quyết xem format prompt mới đã đạt chuẩn chưa.

- **`P35`** `[Antigravity · 2/3–1/3 Manual Workbench Architecture Rationale → Evaluation & Build]`  
  Tôi lập luận rằng người dùng cần quyền chủ động cuối cùng khi không ưng các lịch tự xếp; do đó phải dựng **Bàn xếp lịch thủ công (`Manual Workbench`)** theo tỷ lệ không gian `2/3` lưới lịch tuần bên trái để nhìn toàn cảnh tuần và `1/3` khay chờ bên phải chứa việc cần kéo-thả theo nấc 15 phút, hỗ trợ tách/gộp, đổi tên và sửa hạn chót trực tiếp. Hãy đánh giá rủi ro lệch đồng bộ dữ liệu giữa khay phải và lưới trái trước khi cài đặt đúng theo kiến trúc này.

- **`P36`** `[Antigravity · Manual Edit Safeguards Rationale → Evaluation & Build]`  
  Để việc chỉnh tay và chọn phương án không phá vỡ sức khỏe người dùng, tôi đặt ra 5 quy tắc khóa chặt: luôn đưa đủ 3 phương án linh hoạt, tự chia nhỏ tác vụ quá dài trước khi đặt lên lưới, cấm sửa trực tiếp khối cố định, khóa cứng bảo vệ giờ ngủ và ẩn bớt giờ ngủ động gây nhiễu. Hãy phán quyết xem các quy tắc này có va chạm với nhau khi xử lý các tác vụ vượt khung ngày không rồi mới triển khai đúng 5 chốt chặn này.

- **`P37`** `[Antigravity · Two-Tier Collision Rationale → Edge-Case Verdict & Build]`  
  Với thao tác kéo-thả trên Workbench, tôi thiết kế **quy tắc va chạm 2 tầng** xuất phát từ mức độ cam kết của từng khối: tầng 1 bắt buộc chặn cứng và nháy đỏ khi đè lên lịch cố định, giờ ngủ hoặc khối đã Highlight; tầng 2 tự dời mềm các việc linh hoạt chưa Highlight nhưng phải bật hộp thoại xem trước xung đột cho người dùng xác nhận thay vì âm thầm đẩy lịch làm mất lòng tin. Hãy phản biện xem nếu một lần thả đè lên cả khối Highlight lẫn khối thường thì thứ tự ưu tiên phải phán quyết ra sao rồi mới cài đặt theo đúng mô hình va chạm 2 tầng này.

- **`P38`** `[Antigravity · Duplicate Highlight Name & Conflict Modal Diagnosis → Evaluation & Build]`  
  Tôi phát hiện nếu chỉ lưu trạng thái Highlight theo tên công việc thì khi lịch có nhiều phiên cùng tên, thao tác xếp lại hoặc tách khối sẽ ghim nhầm sang khối khác; đồng thời luồng dời mềm bắt buộc phải đi qua hộp thoại xem trước xung đột (*Conflict Preview Modal*) và hỗ trợ đổi tên trực tiếp trên Workbench. Hãy thẩm định xem cơ chế lưu/hủy trạng thái của modal và mô hình định danh `ID` riêng theo từng khối tôi đưa ra còn lỗi hoàn nguyên nào không rồi mới triển khai đúng như vậy.

- **`P39`** `[Antigravity · Workbench Spatial Optimization Rationale → Evaluation & Edits]`  
  Để lưới lịch luôn dễ quan sát, tôi chủ trương đẩy thanh việc quá khứ xuống góc dưới phải bên dưới Copilot nhằm giảm phân tâm, thay thế thao tác mở nhiều lớp hộp thoại cho lịch cố định/ngủ/thói quen bằng form chỉnh sửa trực tiếp, và cắt bỏ nút/tiêu đề phụ dư thừa. Hãy đánh giá lại bố cục DOM theo phương án tôi đề xuất để phán quyết xem còn khu vực nào bị chèn lấn khi chuyển màn hình nhỏ không rồi mới sắp xếp lại giao diện.

- **`P40`** `[Antigravity · Boot-Blocking JS Syntax Diagnosis → Evaluation & Patch]`  
  Khi giao diện không tải lên được trên trình duyệt, tôi suy đoán có lỗi cú pháp JavaScript ở một mô-đun nạp đầu gây sập toàn bộ script. Hãy truy vết các tệp JS để thẩm định giả thiết thiếu dấu ngoặc ở `quick-add-task.js` và phán quyết xem đây có phải nguyên nhân duy nhất chặn tải UI không rồi mới vá dứt điểm và chạy kiểm tra cú pháp toàn bộ tệp JS.

- **`P41`** `[Antigravity · Workbench Regression Gate Rationale → Evaluation & Test]`  
  Nhằm bảo đảm các luật bảo vệ trên Workbench không bị vỡ về sau, tôi yêu cầu viết 2 bộ test tự động độc lập bám sát 4 trục vừa xây: va chạm 2 tầng, cô lập `ID` khi Highlight, đổi tên tác vụ và khóa giờ ngủ. Hãy đánh giá xem các ca test dự kiến đã đủ bắt lỗi chuyển trạng thái modal hủy/lưu chưa rồi mới viết và chạy đủ hai bộ test.

- **`P42`** `[Antigravity · README Standardization Standard → Cross-Check & Evaluation]`  
  Theo tiêu chuẩn nộp dự án tôi đặt ra, `README.md` phải dùng tiếng Anh học thuật, đồng bộ đủ bảng thành viên, hướng dẫn cấu hình API key trực tiếp trong ứng dụng và cây thư mục phản ánh đúng trạng thái hiện tại. Hãy đối chiếu từng mục trong repo thật để đánh giá xem những phần nào trên README đang cũ hoặc lệch tên thư mục rồi mới cập nhật đúng theo chuẩn này.

##### Phase 5: 10-Step Undo Chain, Bidirectional Mini-Chat, Stylized Excel/PDF Exports & Final Verification (`P43` – `P57`)

- **`P43`** `[Antigravity · Undo Limitation Diagnosis & New Spec → Evaluation & Build]`  
  Trên Bàn xếp lịch thủ công, việc chỉ hoàn tác ổn định 1 bước gần nhất khiến người dùng không dám thử nghiệm kéo-thả nhiều lần; phương án tôi chốt là phối hợp mở rộng nền `undo-history.js` sẵn có thành **chuỗi Undo nối tiếp 10 bước cho trọn luồng Workbench**, đồng bộ cả nút Hoàn tác trên thanh công cụ, Toast thông báo và phím tắt `Ctrl+Z`, nhưng nhất quyết **không hiển thị bộ đếm N bước** lên nhãn nút để giữ thanh công cụ gọn gàng. Hãy thẩm định cơ chế sao lưu state xem ngăn xếp 10 bước theo cấu trúc tôi chốt có gây phình bộ nhớ hay lệch đồng bộ với backend không rồi mới cài đặt đúng như vậy.

- **`P44`** `[Antigravity · Past-Task Undo Regression Diagnosis → Evaluation & Patch]`  
  Khi thử nghiệm khôi phục lại khối từng được xử lý từ danh sách việc quá khứ, tôi nghi ngờ snapshot Undo đang làm mất liên kết gốc hoặc bỏ qua kiểm tra hạn chót cũ đã hết hạn. Phương án tôi đề xuất là gắn thêm `resolvedPastBlockId` vào từng snapshot hoàn tác và kiểm định lại tính hợp lệ hạn chót quá khứ trước khi phục hồi. Hãy kiểm chứng giả thiết lỗi này trong mã nguồn và đánh giá xem hướng gắn `resolvedPastBlockId` kết hợp kiểm tra hạn chót có xử lý triệt để không rồi mới vá theo đúng hướng đó.

- **`P45`** `[Antigravity · 100% Zoom Topbar Wrap Diagnosis → Verdict & CSS Tuning]`  
  Trên màn hình chuẩn ở mức thu phóng `100%`, thanh Topbar bị rớt xuống 2 hàng và chỉ gom về 1 hàng khi thu nhỏ `80%`; điều này cho thấy tổng bề rộng đệm, khoảng cách và nhãn nút đang vượt nhẹ ngưỡng độ rộng khung nhìn. Tôi yêu cầu giữ nguyên đủ nút chức năng nhưng thu gọn padding, gap và nhãn nút ở mức hợp lý để ép trọn vẹn lên **1 hàng ở zoom `100%`** mà không bị chồng chữ. Hãy đo lại chính xác kích thước các phần tử và phán quyết mức co giãn an toàn trước khi sửa CSS.

- **`P46`** `[Antigravity · Bidirectional Mini-Chat Parity Rationale → Evaluation & Build]`  
  Từ quan sát thao tác chỉnh tay trên Workbench, tôi lập luận trợ lý **Mini-Chat** bắt buộc phải thực thi lệnh `SPLIT` đồng nhất trên **cả khối lịch bên trái lẫn khối trong khay chờ bên phải**, đồng thời phân tích được cả số phút lẫn cách nói tự nhiên theo số `"phiên"`. Hãy thẩm định cách ánh xạ giữa hai kho dữ liệu trái/phải xem có gây lệch trạng thái khi lưu lịch không rồi mới mở rộng lệnh `SPLIT` theo đúng logic này.

- **`P47`** `[Gemini Web · Human-Language Export Schema Verdict]`  
  Khi kiểm tra các định dạng xuất hiện có (`.ics`, `.csv`, `.json`), tôi nhận thấy CSV thô chứa quá nhiều thông số kỹ thuật khó đọc với người dùng thông thường còn `.ics` thì thiếu thông tin nhịp sinh học. Tôi đề xuất chuyển bảng sang **ngôn ngữ tự nhiên (*human language*)** cho file Excel và tách riêng đầu ra PDF thành hai tài liệu trực quan. Hãy phán quyết cách phân nhóm các trường dữ liệu 2 chiều sao cho giữ đủ ngữ nghĩa mà không làm phình bảng khi xuất ra file cho người dùng đọc.

- **`P48`** `[Antigravity · Stylized Excel & Dual-PDF Export Spec → Evaluation & Build]`  
  Từ cấu trúc trường đã chốt ở `P47`, tôi quy định thiết kế mới như sau: tệp **Excel (`.xlsx`)** phải dùng hoàn toàn ngôn ngữ tự nhiên, có bảng màu phân loại, phân cấp kích thước chữ và độ đậm nhạt thẩm mỹ; đồng thời tách **2 mẫu PDF riêng biệt** đều theo chuẩn ngôn ngữ tự nhiên (một PDF Lịch trình tuần và một PDF Mô phỏng Nhịp sinh học 24 giờ). Hãy đánh giá khả năng hỗ trợ font tiếng Việt và ngắt trang của thư viện xuất file theo bản thiết kế tôi chốt rồi mới cài đặt đủ cả 3 mẫu xuất.

- **`P49`** `[Antigravity · PDF Visual Acceptance Standard → Trial Export & Polish]`  
  Không thể đánh giá thẩm mỹ PDF chỉ qua mã nguồn; tôi yêu cầu chạy xuất thử cả 2 tệp PDF Lịch tuần và Nhịp sinh học 24 giờ, tự kiểm tra kỹ lề trang, độ vừa vặn bảng 7 ngày, chống cắt chữ tiêu đề tiếng Việt và độ rõ của đường cong năng lượng, phán quyết điểm còn thô rồi mới tinh chỉnh hoàn chỉnh trước khi chốt.

- **`P50`** `[Antigravity · Recurring Slot Collision Highlight Diagnosis → Verdict & Patch]`  
  Khi kéo-thả đè lên một sự kiện cố định lặp nhiều ngày (như 5 buổi ăn trưa Thứ 2–Thứ 6), thả đè ở Thứ 3 lại nháy đỏ nhầm vào ô Thứ 2 đầu tiên. Tôi chẩn đoán hàm đánh dấu đang khớp bằng mã định danh nhóm gốc thay vì khóa định danh theo đúng ngày/slot của ô đang va chạm. Hãy kiểm tra trong mã nguồn để phán quyết xem giả thiết khớp nhầm mã nhóm gốc có đúng không; nếu đúng, chỉ sửa logic khớp theo khóa ngày/slot đang va chạm để **nháy đỏ đúng ô Thứ 3 bị trùng**.

- **`P51`** `[Antigravity · Mini-Chat Target Resolver Priority Rationale → Verdict & Patch]`  
  Trước lỗi ra lệnh Mini-Chat tách một việc bên phải vào hôm thứ cụ thể nhưng hệ thống lại tác động nhầm vào khối vừa chọn trước đó hoặc khối trùng tên bên trái, tôi chốt thứ tự ưu tiên phân giải mục tiêu bắt buộc phải là: **tên chỉ định tường minh trong câu lệnh → khớp đúng ngày → phân biệt khay phải và lịch trái → sau cùng mới xét khối đang chọn**. Hãy phản biện xem thứ tự ưu tiên này còn trường hợp nhập nhằng ngữ nghĩa nào không rồi mới cập nhật bộ phân giải theo đúng thứ tự này.

- **`P52`** `[Antigravity · Truncated Titles & Unhighlighted Grid Block Loss Diagnosis → Evaluation & Patch]`  
  Đối với hai lỗi hiển thị trên lưới trái (tên công việc bị cắt cụt không đọc được và khối sau khi kéo rồi bấm bỏ Highlight bị biến mất), tôi nhận định nguyên nhân nằm ở quy tắc cắt dòng CSS và điều kiện lọc trạng thái ghim làm rơi khối mới kéo. Hãy thẩm định đúng hai vị trí này trên mã giao diện để xác nhận chẩn đoán của tôi rồi mới sửa dứt điểm hiển thị tiêu đề nhiều dòng và giữ nguyên khối sau khi unhighlight.

- **`P53`** `[Antigravity · Week-1 Bounded Soft-Shift Rationale → Verdict & Patch]`  
  Tôi thấy các khối Tuần 1 chưa Highlight khi bị dời mềm đang bị đẩy trôi sang Tuần 2 khiến người dùng tưởng việc biến mất. Lập luận của tôi là mọi thao tác dời mềm cho khối vốn thuộc Tuần 1 bắt buộc phải giới hạn vòng tìm khe trống **nằm gọn trong Tuần 1**, chỉ cảnh báo tràn khi thực sự kín chỗ. Hãy phán quyết phương án dự phòng nếu Tuần 1 đã chật cứng rồi mới sửa thuật toán dịch chuyển theo đúng giới hạn này.

- **`P54`** `[Antigravity · Final Upgrade Regression Suite Rationale → Evaluation & Test]`  
  Theo kỷ luật hồi quy tôi áp dụng, mỗi lỗi vừa vá trong Giai đoạn 5 (nháy đỏ đúng ô lặp, phân giải Mini-Chat đúng trái/phải và thứ ngày, tách theo `"phiên"`, dời mềm giữ trong Tuần 1, Undo 10 bước và font tiếng Việt Excel/PDF) phải được khóa bằng ca kiểm thử tự động riêng để tránh sửa phần này làm hỏng phần kia. Hãy đánh giá xem danh sách khẳng định test tôi liệt kê đã chạm đúng hết các điểm gãy chưa rồi mới viết và chạy đủ bộ test tổng hợp.

- **`P55`** `[Antigravity · 2–4 Tiered Difficulty Test Matrix Rationale → Evaluation & Prep]`  
  Tôi nhận định kịch bản demo chỉ thử các ca thuận lợi sẽ sụp đổ nếu gặp kiểm thử gắt (Highlight/Unhighlight liên tiếp, kéo-thả gây quá tải, chat dài dần); hơn nữa chỉ chạy được nút thôi chưa chứng minh được hiệu quả thuật toán mà phải có tệp bài nhẹ và bài nặng để đối chứng. Hãy thẩm định xem ma trận **2–4 ca từ nhẹ đến nặng** cho từng tính năng và bộ file mẫu tôi lên đã đủ độ khó chưa rồi mới hoàn thiện dữ liệu test.

- **`P56`** `[Antigravity · Live E2E Browser Acceptance Gate → Execution & Evaluation]`  
  Để khẳng định sản phẩm chạy thật chứ không chỉ đúng trên unit test, tôi đặt tiêu chuẩn nghiệm thu End-to-End trên trình duyệt ở đúng mức thu phóng `100%`: vận hành liên hoàn Bàn xếp lịch thủ công, Mini-Chat, Highlight và Undo 10 bước, đồng thời đối chiếu dữ liệu lưu ở backend bảo đảm khớp `1-1`. Hãy thực hiện kiểm chứng vận hành trực tiếp theo đúng quy trình tôi đặt ra và đánh giá trung thực xem giao diện lẫn backend đã khớp hoàn toàn chưa.

- **`P57`** `[Antigravity · Final README Ground-Truth Cross-Audit → Evaluation & Completion]`  
  Tôi yêu cầu tài liệu nộp đi tuyệt đối không phóng đại tính năng hay thiếu bước cài đặt làm người chấm chạy lỗi; hãy đối chiếu trực tiếp toàn bộ `README.md` và `environments/requirements.txt` với mã nguồn thực tế để đánh giá chỗ nào chưa khớp, chỉ chốt danh sách tính năng đã chạy thông và bổ sung rõ lưu ý vận hành ở chế độ **Offline Fallback** theo đúng tiêu chuẩn tôi đưa ra.

---

### Section 5: Trần Nguyên Khánh (`25125019`) — Thinker 1

- **AI Tools Used:** **Antigravity IDE** *(Plan Mode, multi-file auditing, and automated output verification)*

#### 5.1. AI Workflow & Output Verification

Rather than giving broad, open-ended requests to AI and immediately accepting generated outputs, my workflow with **Antigravity** followed an explicit **6-step governance loop**:

1. **Grounding with Real Codebase Context Before Analysis (*Context Grounding*):**
   - Before every new workstream (`Testing_System`, MVP Report writing, API optimization, code auditing, or end-to-end verification setup), I always instructed AI to re-read prior context, pull the latest GitHub state, and inspect live source files instead of guessing from memory. Whenever facts were missing for a conclusion, AI was strictly required to **ask clarifying questions** rather than inventing assumptions.
2. **Multi-Round Planning Before Touching Code (*Plan-First & Iterative Review*):**
   - For subsystems with cascading side effects (such as Gemini API rate-limit optimization or `.ics` import/export round-tripping), I enforced a strict *"keep planning only, modify no code yet"* lock. AI had to double-check root causes, cover missing edge cases, and evaluate architectural trade-offs (payload context size vs RPM quota limits) before implementation approval.
3. **Architectural Guardrails & Business-Rule Separation (*Constraint-Driven Engineering*):**
   - I enforced a strict boundary between in-app LLM logic and core scheduling algorithms: all scheduling invariants (deadlines, conflict avoidance, meal preservation, sleep bounds) had to be enforced deterministically by code and formal Definitions rather than free-form API key outputs.
   - During whole-system audits, I set strict boundaries: fix only verified local defects **without altering UI/UX flows or core features**; log major architectural observations for team discussion rather than unilaterally rewriting modules.
4. **Cross-Auditing & Anti-Hallucination Verification (*Anti-Hallucination & Verification*):**
   - While authoring reports (`pre_report.md`, `MVP/report.md`) and patching code, strict truthfulness applied: never fabricate benchmark statistics without live execution; trace every mathematical formula to an academic citation; and never leak "prompt-style phrasing" into formal academic prose.
5. **Real Output Testing & Screenshot-Driven Root-Cause Analysis (*Closed-Loop Testing*):**
   - Completion never stopped at AI claiming *"done"*. Every change required: (a) AI performing a second self-review pass, (b) spinning up the local server for hands-on browser verification, and (c) feeding real UI screenshots back to AI (e.g., default model falling back to `-lite`, truncated/redundant PDF table layouts, `Export failed (400)` in Biorhythm PDF, schedules mutating after `.ics` export-and-reimport), forcing root-cause fixes locked permanently via regression tests.
6. **Safe Git Source Control in a 7-Member Team:**
   - Consistently maintained team Git hygiene: commit verified work before pulling, guard against lost changes and resolve *merge conflicts* cleanly when teammates pushed to `main`, and keep commit messages strictly technical.

#### 5.2. Representative Prompt Logs (Full Prompt Log — 64 Prompts)

> The entries below compile and preserve the `64` Vietnamese prompts refined from live **Antigravity IDE** sessions across `6` topics (`P01` – `P64`, ranging from quick inspection queries to detailed technical constraints).

##### Topic 1: Context Bootstrapping, System Exploration & Ideation (`P01` – `P11`)

- **`P01`**  
  Hãy đọc lại tệp ngữ cảnh cũ kết hợp rà soát toàn bộ mã nguồn mới nhất từ GitHub để đồng bộ hiện trạng trước khi chúng ta bắt đầu phân tích.

- **`P02`**  
  Tôi chỉ muốn tập trung hoàn thiện phân hệ kiểm thử (`Testing_System`), không làm thay đổi hay ảnh hưởng tới mã nguồn Baseline đang chạy ổn định.

- **`P03`**  
  Kéo nhánh `main` mới nhất về, đối chiếu tài liệu phân công và đặc tả luồng tính năng trong repo để xác định rõ phạm vi đầu việc của Trần Nguyên Khánh.

- **`P04`**  
  Đọc đặc tả luồng tính năng của các thành viên khác xem đã có ai phụ trách phần nhập lịch bằng tệp chưa để tránh chồng chéo phạm vi.

- **`P05`**  
  Tôi nhận định cơ chế gọi API hiện tại đang gặp đánh đổi hai chiều: truyền ít ngữ cảnh thì AI suy luận thiếu thông tin, còn gọi dày đặc lại chạm giới hạn tốc độ (*rate limit*). Hãy thẩm định toàn bộ luật gọi API hiện hành để phán quyết điểm cân bằng trước khi chỉnh sửa.

- **`P06`**  
  Hiện tại chatbot còn khá yếu — ví dụ khi tôi yêu cầu *"xếp lịch học từ vựng vào tối mai"* nhưng hệ thống lại xếp vào buổi sáng. Hãy rà soát nguyên nhân gốc và lên kế hoạch khắc phục thật chi tiết.

- **`P07`**  
  Nếu tôi tích hợp thêm API Key từ nhà cung cấp khác như DeepSeek làm phương án dự phòng thì có thực sự cải thiện chất lượng phản hồi hay chỉ giải quyết bài toán dự phòng khi hết quota? Hãy phân tích rõ lợi – hại trước khi quyết định.

- **`P08`**  
  Theo tôi, tệp xuất cho người dùng cuối cần trực quan dạng thời khóa biểu để xem và in chứ không nên là bảng log kỹ thuật thô. Hãy đánh giá toàn bộ cơ chế xuất tệp hiện tại trước khi phối hợp nâng cấp (chưa sửa code ở bước này).

- **`P09`**  
  Kiểm tra xem các luồng ngoại lệ (Offline Fallback, Xóa lịch) đã gắn đúng vào phạm vi Lịch đa góc nhìn và Nhập/Xuất lịch hay đang chồng lấn với phân hệ thành viên khác.

- **`P10`**  
  Phân tích các tình huống ngoại lệ thực tế còn thiếu trong luồng hiển thị đa góc nhìn, ẩn/hiện giờ ngủ, Nhập/Xuất `.ics` và Lưu/Cài đặt để bổ sung vào bộ ca kiểm thử và nội dung bảo vệ đồ án.

- **`P11`**  
  Đối chiếu tài liệu luồng người dùng tổng thể của nhóm trưởng để trích lọc các chặng thao tác gắn với phần việc của tôi thành một luồng kiểm thử thống nhất.

##### Topic 2: Concept Explanations, Algorithmic Mechanisms & Feature Rationale (`P12` – `P20`)

- **`P12`**  
  Tại sao sau khi kết nối thành công mà model mặc định vẫn chọn `gemini-3.5-flash-lite` thay vì `gemini-3.5-flash`? Giải thích rõ cơ chế chọn và fallback model hiện tại trong code.

- **`P13`**  
  Phân tích giá trị thực tế đối với sinh viên của cụm tính năng tôi phụ trách: đa góc nhìn lịch, ẩn giờ ngủ xuyên nửa đêm, lưu trạng thái SQLite và nhập/xuất `.ics`.

- **`P14`**  
  Khi trình bày với giảng viên về tính năng nhập lịch, tôi cần giải thích rõ định dạng `.ics` là gì, cấu trúc `VCALENDAR`/`VEVENT` gồm những trường cốt lõi nào và tại sao nên dùng chuẩn này.

- **`P15`**  
  Vậy thao tác **Nhập `.ics`** có tác dụng gì khác so với việc người dùng tự gõ tay hoặc nhắn chat từng việc? Dữ liệu sau khi đọc từ file đi qua những bước xử lý nào của bộ giải?

- **`P16`**  
  Nút **Lưu lịch** có tác dụng gì khác với việc xuất file ra ngoài hoặc cơ chế tự lưu ngầm của trình duyệt, và những thành phần dữ liệu nào thực chất được ghi xuống SQLite?

- **`P17`**  
  Hãy giải thích rõ cơ sở toán học và nguồn gốc bài báo tham chiếu cho các công thức tính điểm, hệ số buffer và ngưỡng đánh giá để tôi đưa vào báo cáo một cách có căn cứ khoa học.

- **`P18`**  
  Cơ chế ẩn khung giờ ngủ hoạt động ra sao khi giờ ngủ bắt đầu trước `00:00` và thức dậy sau `06:00`, đồng thời làm sao đảm bảo nó không vô tình che mất sự kiện diễn ra vào rạng sáng hay đêm muộn?

- **`P19`**  
  Việc gắn thêm các trường metadata mở rộng khi xuất `.ics` có làm hỏng khả năng nhập file đó lên Google Calendar hoặc Apple Calendar không? Giải thích chuẩn RFC 5545 ở chỗ này.

- **`P20`**  
  Với yêu cầu giữ lại nút **Xuất `.csv`**, hãy phân tích rõ khi nào sinh viên vẫn cần CSV song song với Excel `.xlsx` và liệu giữ nút này có gây dư thừa giao diện hay không.

##### Topic 3: Planning & Constraint-Driven Feature Construction (`P21` – `P32`)

- **`P21`**  
  Chưa viết code vội: hãy lập bản kế hoạch chi tiết cải tiến luồng gọi Gemini API và bộ lọc ràng buộc cho Chatbot, phân tích rõ điểm nghẽn hiện tại và mức trần `RPM` an toàn cho Free Tier.

- **`P22`**  
  Tiếp tục hoàn thiện bản kế hoạch (chưa code): tạm thời giữ nguyên lỗi 1 chưa xử lý, rà soát kỹ lại toàn bộ các lỗi còn lại và kiểm chứng xem bản thân phương án sửa có nguy cơ đẻ thêm bug mới không.

- **`P23`**  
  Hoàn thiện tiếp bản kế hoạch với hai nguyên tắc bắt buộc:
    - Mọi quy tắc xếp lịch (deadline, không xung đột, giữ giờ ăn, giờ ngủ) phải thuộc về thuật toán trong code theo đúng Definition, không phụ thuộc câu trả lời cảm tính của API Key.
    - Tuyệt đối không làm xáo trộn UI/UX hiện có.

- **`P24`**  
  Theo tôi, không thể để AI gợi ý khung giờ tự do mà phải khóa cứng luật không đè bữa ăn, lớp học và giờ ngủ ngay trong tầng code đồng thời giới hạn ngưỡng RPM an toàn cho Free Tier; hãy kiểm tra hạn mức thực tế và thẩm định rào chặn trước khi cài đặt.

- **`P25`**  
  Hãy triển khai trọn vẹn bản kế hoạch vừa được duyệt và xuất ra một báo cáo Markdown chi tiết toàn bộ thay đổi đã thực hiện.

- **`P26`**  
  Phối hợp nâng cấp cụm xuất tệp cùng hướng ngôn ngữ tự nhiên của nhóm: trình bày CSV dạng lưới thời khóa biểu tuần có cấu trúc thay vì block thô và bổ sung tinh chỉnh bản in PDF trực quan.

- **`P27`**  
  Trước khi sửa phần xuất CSV và PDF, hãy suy nghĩ thật kỹ mọi trường hợp biên (nhiều việc trùng khung giờ, tiêu đề dài, tuần 14 ngày) để đảm bảo nâng cấp xong không gây thêm lỗi cho các chức năng sẵn có.

- **`P28`**  
  Điều chỉnh lại bản xuất PDF Thời khóa biểu theo 3 yêu cầu cụ thể từ bản xem trước thực tế:
    - Lược bỏ danh sách việc cần làm ở trang phụ và phần tiêu đề/thống kê dư thừa ở đầu trang.
    - Không được cắt cụt hay nuốt chữ bên trong các ô lịch nhỏ.
    - Đồng bộ theo tùy chọn trên giao diện: nếu người dùng đang bật hiện giờ ngủ thì bản PDF xuất ra cũng phải hiển thị khung giờ ngủ tương ứng.

- **`P29`**  
  Mở rộng tệp xuất Excel (`.xlsx`) đã có của nhóm bằng cách thêm một sheet tổng quan `Thoi Khoa Bieu` ở đầu tệp theo dạng bảng lưới để người dùng mở lên thấy ngay toàn cảnh tuần.

- **`P30`**  
  Phát hiện hai nút xuất PDF lịch tuần đang bị trùng trên bảng Cài đặt gây rối giao diện; đánh giá tác động UI giữa giữ hoặc ẩn nút Xuất CSV rồi gộp về một nút thống nhất gọn gàng.

- **`P31`**  
  Nâng cấp cơ chế **Xuất `.ics` → Nhập lại `.ics`** thành khép kín (*lossless round-trip*): lưu kèm thông tin nhận diện khối đã ghim, thời lượng gốc chưa cộng đệm, hạn chót thật và loại sự kiện để khi nhập lại chính file vừa xuất thì toàn bộ lịch trình và các ô ghim không bị xáo trộn.

- **`P32`**  
  Hãy chạy thử nghiệm giao diện `Testing_System` ngay tại đây để tôi kiểm tra trực quan trước khi chuyển sang bước hoàn thiện báo cáo.

##### Topic 4: Authoring Academic Reports & Audit Documentation (`P33` – `P39`)

- **`P33`**  
  Đối chiếu mã nguồn thực tế với `Proposal` để bảo đảm mọi mô tả tính năng và kết quả trong báo cáo tiền bảo vệ khớp hoàn toàn với phiên bản vận hành.

- **`P34`**  
  Kiểm tra và chỉnh lại bản nháp `pre_report.md`: mọi bảng số liệu thống kê hay hiệu năng tuyệt đối không được tự suy đoán nếu chưa chạy đo thực tế, đồng thời chú thích rõ nguồn tham khảo cho các công thức và quyết định thiết kế quan trọng.

- **`P35`**  
  Trước khi viết `report.md` trong thư mục `MVP`, hãy liệt kê mọi câu hỏi cần tôi xác nhận — hỏi thật kỹ những điểm chưa rõ về thay đổi sau buổi demo trên lớp, tuyệt đối không tự điền thông tin giả định.

- **`P36`**  
  Cập nhật trực tiếp các phản hồi chỉnh sửa giao diện của giảng viên vào `MVP/report.md`: làm rõ bài toán người dùng bị rối do quá nhiều trường nhập liệu kỹ thuật ở bản cũ và các phương án tinh giản đã triển khai, giữ nguyên bảng phân công thành viên.

- **`P37`**  
  Chuẩn hóa `MVP/report.md` theo văn phong báo cáo khoa học và đúng cú pháp Markdown: bảo đảm nhất quán thuật ngữ kỹ thuật, bảng biểu và lược bỏ toàn bộ ghi chú nháp nội bộ chưa phù hợp báo cáo chính thức.

- **`P38`**  
  Xuất báo cáo sang PDF nhưng xử lý lại bố cục hai bảng đầu tiên bị tràn khung trang khi xem trên Markdown Preview để tài liệu trình bày sạch đẹp, không bị cắt lề.

- **`P39`**  
  Viết toàn bộ các lỗi đã phát hiện và khắc phục trong đợt kiểm toán thành một file báo cáo Markdown chi tiết (mô tả rõ nguyên nhân, vị trí sửa và kết quả kiểm chứng) rồi đẩy lên GitHub.

##### Topic 5: Independent Per-Module Testing & Whole-System Cross-Audits (`P40` – `P52`)

- **`P40`**  
  Chạy thử nghiệm một lượt `Testing_System` và phân tích cụ thể xem các chỉ số, cổng kiểm tra ở lần chạy vừa rồi trả về kết quả gì.

- **`P41`**  
  Hãy kiểm tra thật kỹ lại toàn bộ những thay đổi vừa áp dụng cho Chatbot và API Rate Guard xem còn phát sinh bất kỳ lỗi logic nào không; nếu có hãy vá triệt để và cập nhật lại báo cáo tối ưu.

- **`P42`**  
  Kiểm tra lại trạng thái nền xem có tiến trình nào còn chạy dở hay chưa hoàn tất sau khi thực thi kế hoạch trước đó không.

- **`P43`**  
  Kiểm tra kỹ lại bản sửa vừa rồi theo ảnh chụp lỗi tôi gửi (tôi không hề sửa tay gì thêm trên giao diện): xác minh xem còn điểm bất hợp lý nào bị bỏ sót không.

- **`P44`**  
  Hãy kiểm tra lại ảnh xác nhận trạng thái model trên giao diện cài đặt xem đã hiển thị đúng chưa.

- **`P45`**  
  Khởi chạy server cục bộ để tôi trực tiếp kiểm thử toàn bộ luồng vừa chỉnh sửa trên trình duyệt.

- **`P46`**  
  Đọc kỹ lại toàn bộ dự án để rà tìm các lỗi nhỏ hoặc chi tiết thiếu chính xác giúp tăng độ hoàn thiện và đóng góp commit sạch; lưu ý chỉ tinh chỉnh cục bộ, tuyệt đối không làm gãy luồng chính hay phát sinh bug dây chuyền.

- **`P47`**  
  Kiểm tra kỹ lại toàn bộ các chỗ vừa chỉnh nhỏ ở đợt kiểm toán xem có lỗi phát sinh nào không; nếu phát hiện lỗi hãy sửa lại ngay thành commit bổ sung sạch sẽ.

- **`P48`**  
  Đọc sâu lại mã nguồn một lần nữa (đọc kỹ chứ không lướt qua loa) để kiểm toán các kịch bản ép tải gây xung đột và độ nhạy trọng số nhịp sinh học — ví dụ khi đổi nhẹ một trọng số sinh học thì lịch đầu ra có dịch chuyển hợp lý tương ứng hay không; lỗi nhỏ tự vá chuẩn chỉnh, lỗi lớn ghi chú lại.

- **`P49`**  
  Rà soát toàn bộ phân hệ tôi phụ trách (hiển thị đa góc nhìn, ẩn giờ ngủ, nhập/xuất lịch) để xác minh đầy đủ các Happy Flows và Exception Flows đang thực sự hoạt động trong mã nguồn.

- **`P50`**  
  Kiểm tra lại một lượt nữa toàn bộ cụm tính năng tôi phụ trách xem còn sót bug nào không; mỗi lần sửa xong bắt buộc phải kiểm chứng hồi quy để chắc chắn không làm hỏng phần của các thành viên khác.

- **`P51`**  
  Đọc lại lần cuối toàn bộ nội dung báo cáo xem còn sai sót số liệu, chính tả hay mâu thuẫn logic nào không trước khi xuất bản.

- **`P52`**  
  Tạo các bộ test độc lập kiểm chứng từng phần cho những thay đổi mới (từ CSV Thời khóa biểu, PDF không nuốt chữ, Excel 3 sheet không trùng ô gộp đến vòng tròn xuất/nhập lại `.ics` giữ nguyên khối ghim và dịch tuần sang tương lai).

##### Topic 6: Screenshot-Driven Debugging & Safe Git Governance (`P53` – `P64`)

- **`P53`**  
  Tôi chuyển sang làm việc trên nhánh mới `minhfinal` cho tách biệt — hãy kiểm tra trạng thái, commit toàn bộ thay đổi hiện tại và đẩy lên nhánh `minhfinal`.

- **`P54`**  
  Đồng đội của tôi vừa commit code mới lên GitHub: hãy lưu giữ toàn bộ những gì chúng ta đã làm rồi mới pull về, kiểm tra xem có bị mất code hay xảy ra xung đột không và xử lý conflict triệt để.

- **`P55`**  
  Đã xong hết các bước kiểm tra sau merge chưa? Nếu mọi kiểm định đều sạch sẽ thì hãy push lên nhánh cho tôi.

- **`P56`**  
  Chuyển về nhánh `main`, pull toàn bộ commit mới nhất của nhóm về và khởi động lại server kiểm thử.

- **`P57`**  
  Phối hợp hợp nhất chỉnh sửa xuất tệp từ Lê Tiến Bình trên nhánh chung: giữ trọn thiết kế Excel ngôn ngữ tự nhiên & 2 mẫu PDF của bạn ấy đồng thời bảo toàn các tinh chỉnh bản in PDF A4 ngang của tôi.

- **`P58`**  
  Sau khi tách Excel, phần **Xuất PDF Nhịp sinh học** bị báo lỗi `Export failed (400)` như trong ảnh chụp màn hình tôi gửi. Hãy truy nguyên nhân gốc (môi trường thiếu thư viện hay lỗi endpoint) và sửa triệt để để chạy ổn định trên mọi máy.

- **`P59`**  
  Khi xuất file `.ics` rồi dùng chính file đó nhập lại vào ứng dụng thì lịch bị biến đổi sai lệch, đặc biệt các phiên học tôi đã ghim bị mất trạng thái khóa và nhảy sang giờ khác. Hãy tìm chính xác nguyên nhân và xử lý dứt điểm.

- **`P60`**  
  Kiểm tra kỹ lại bộ test và build sạch rồi hãy push lên GitHub; nhớ đặt tên commit theo chuẩn kỹ thuật thông thường, không gắn các từ ngữ phục vụ quay demo vào lịch sử Git.

- **`P61`**  
  Kéo `main` về đồng bộ, chạy lại server và kiểm tra thực tế endpoint hoạt động ổn định rồi mới bàn giao.

- **`P62`**  
  Hãy đẩy các bản vá hoàn thiện xuất/nhập lịch vừa kiểm định lên GitHub; nếu phát sinh conflict với commit mới của đồng đội thì chủ động merge cẩn trọng, chạy test lại toàn bộ rồi mới push.

- **`P63`**  
  Từ ảnh chụp popover Lưu & Xuất lịch bị trùng nút chức năng, tôi chọn giữ lại đúng bộ định dạng cốt lõi (`.ics`, `.csv`, `.xlsx`, 2 PDF) theo một trật tự duy nhất; hãy kiểm tra binding sự kiện trên UI rồi sắp xếp lại cho gọn.

- **`P64`**  
  Nếu một tệp `.ics` nhập vào có khối ghim bị đè lên lớp cố định hoặc có hạn nộp từ tuần trước, hãy đảm bảo hệ thống giữ vững rào bảo vệ luật cứng và phân loại rõ thay vì ghi đè sai hoặc báo lỗi chung chung.

---

### Section 6: Nguyễn Trọng Tiến (`25125037`) — Thinker 3

- **AI Tools Used:** **Claude Code** *(Plan Mode on repo)* and **Claude Plan** *(Independent Auditing)*

#### 6.1. AI Workflow & Output Verification

Rather than issuing vague requests and blindly accepting outputs, my workflow with **Claude Code / Claude Plan** operated under a **6-step governance loop**: AI acted as executor, while I acted as architect and final verifier.

1. **Spec First, Code Second (*Abstraction First*):**
   - For Estimate Buffer, I authored `spec.md`, `plan.md`, and `diagrams.md` before authorizing implementation. Every design trade-off was personally locked and justified in a *Clarifications* table—for instance, choosing **round-to-nearest with floor** over double rounding-up (preventing `15m × 1.25 = 18.75m` from inflating twice to `30m`), and defaulting to "unbuffered" rather than `OFTEN` so `T01–T10` and historical benchmarks stayed untouched.
   - *Given / When / Then* acceptance criteria (`AC1–AC7`) defined the exact tests AI had to generate, with integer arithmetic guaranteeing deterministic results.
2. **Bounding AI Scope Before Delegation (*Constraint-Driven Engineering*):**
   - Every build prompt carried explicit structural invariants: `INV-1/2/3` (`models.py` cannot import `web`/`fastapi`/`solvers`, stateless solvers, buffers applied only to task **copies**), a strict **DO NOT TOUCH** list (`core/solvers/*`, teammates' parsers, `ui/*` during backend changes), and zero unapproved dependencies.
   - As primary owner of `handlers.py`, I mandated conditional `try/except ImportError` + `inspect.signature` guards around teammate modules (Biorhythm, Cross-Week Adaptation, Student Simulator) so suites stayed green regardless of branch merge order.
3. **Incremental Layer-by-Layer Commits:**
   - The Estimate Buffer rollout followed a fixed dependency order: spec → models/controller → Workbench → tests → overrun logs → changelog, running all legacy tests (requiring all 50 baseline tests to remain intact) before advancing to the next layer.
4. **Using AI as an Independent Auditor (*Verification Gate*):**
   - Beyond code generation, I used AI in read-only mode to **audit teammates' branches** against 5 mathematical invariants, requiring exact code line citations and hand-verified numerical proofs (e.g., `0.25·2.5 + 0.75·1.35 = 1.6375 → clamped 1.60`) without modifying source files.
5. **Rejecting Easy Shortcuts — Finding Root Causes (*Anti-Shortcut*):**
   - **B3:** When AI suggested relaxing `>` to `>=` so tests passed, I rejected it because single-student luck remained flaky; I separated deterministic + SLA assertions from 10-student convergence checks while keeping strict inequalities.
   - **B1:** Instead of weakening the multi-week adapter's `≥ 2` threshold, I ran seed sweeps `40..49` across 7 weeks to prove the algorithm was sound and the flaw lay in how convergence was measured.
   - **B5:** Because `"Huy"` is both the Vietnamese verb *hủy* (cancel) and a personal name, bare unanchored matching on `huy` was prohibited.
   - **Testing System:** Every evaluation criterion had to cite an exact page in its source paper; unverified weights (such as `10:3:1`) were stripped in favor of paper-faithful lexicographic comparisons.
6. **Closed-Loop Output Verification (*Closed-Loop Testing*):**
   - Verification followed a strict 6-gate sequence: (a) inspect diffs for out-of-scope edits; (b) confirm AC reproduction tests **fail before fixing** (marking blocked cross-branch bugs with `xfail(strict=True)`); (c) pass full suites (`pytest tests/`, `clean_runner.py --pass`, `Testing_System` `39/39`); (d) run adversarial fuzzing verified against an **independent occupancy grid**; (e) measure live API stability with `llm_diagnose.py` rather than trusting explanations; and (f) manually execute disruption flows end-to-end on the web app.

#### 6.2. Representative Prompt Logs (Full Prompt Log — 67 Prompts)

> The `67` Vietnamese prompts below summarize direct work alongside **Claude Code / Claude Plan** across `6` topics (`P01` – `P67`), preserving concise directives, paper alignment audits, and explicit technical constraints in their original Vietnamese form.

##### Topic 1: Context Bootstrapping, Problem Analysis & Ideation (`P01` – `P11`)

- **`P01`**  
  Đọc `Baseline_Plan` và bộ test bản Baseline nền của nhóm. Liệt kê những chỗ người dùng thật sẽ thấy khó chịu nhất khi dùng lịch này một tuần, xếp theo mức độ ảnh hưởng. Chưa đề xuất code.

- **`P02`**  
  Để chuẩn hóa Improvement Plan cho UI/UX trước khi sửa code, tôi dự kiến cấu trúc từng mục gồm 4 phần: vấn đề thực tế, tính năng giải quyết, field bổ sung vào profile/task và tiêu chí kiểm thử. Hãy thẩm định khung cấu trúc này xem còn thiếu ràng buộc dữ liệu nào không.

- **`P03`**  
  Sinh viên thường đánh giá thiếu thời gian làm bài khiến lịch gốc vỡ theo ngày. Tôi khoanh vùng 3 hướng xử lý khả dĩ (hỏi 1 câu onboarding, học từ Actual-Time Check-in, hệ số theo môn); hãy phản biện độ phức tạp và rủi ro kỹ thuật của 3 hướng này trước khi tôi chọn hướng cài đặt cho MVP.

- **`P04`**  
  Tôi chọn hướng "hỏi 1 câu thói quen ước lượng, nhân hệ số" vì gọn thao tác; hãy phản biện nghiêm ngặt hai rủi ro tôi nghi ngờ: liệu có làm phình các task nhỏ 5–10 phút và có làm sai lệch kết quả benchmark `T01–T10` không.

- **`P05`**  
  Đọc bản phân công phân hệ của tôi (`Thinker 3`) để liệt kê chính xác phạm vi tệp được tạo, được sửa và cấm đụng; đối chiếu chéo với kế hoạch của các nhánh Nhịp sinh học, Thích nghi đa tuần (Lê Tiến Bình) và Giả lập sinh viên (Nguyễn Nguyễn Gia Bảo) nhằm tránh chồng lấn file.

- **`P06`**  
  Router chat hiện xử lý rời rạc từng câu đơn lẻ vì chưa đối chiếu trạng thái `workspace`; theo hướng của tôi, cần "neo" câu chat vào danh sách task đang có trước khi phân tích ý định để xử lý chính xác xóa, hoàn thành và chuỗi "xong A rồi làm B". Hãy đánh giá cách tiếp cận này trước khi viết đặc tả.

- **`P07`**  
  Liệt kê các tình huống người dùng có thể báo bận (qua form, qua chat, sự cố một lần, sự cố lặp lại, khung đã trôi qua) và cho biết hệ thống hiện tại xử lý từng tình huống ra sao.

- **`P08`**  
  Khi phối hợp hoàn thiện luồng sự cố đột xuất trên nền `LocalRepairEngine` của Lê Tiến Bình, theo lập luận UX thì người dùng đã quen lịch tuần nên việc ưu tiên giữ ổn định (`stability_score`) quan trọng hơn tái tối ưu lại toàn bộ; hãy phân tích rõ điểm đánh đổi này.

- **`P09`**  
  Vì `app.js` cũ dồn gần 6.000 dòng gây khó bảo trì khi ghép nhiều nhánh, tôi chủ trương tách nhỏ thành các module ES theo chức năng UI nhưng giữ nguyên toàn bộ hợp đồng endpoint backend. Hãy thẩm định sơ đồ chia module trước khi tách tệp.

- **`P10`**  
  Nếu muốn trình bày Testing System trên web để thầy thấy được, nên hiển thị những gì? Mình đang nghĩ tới bộ chọn suite và bảng so sánh solver, góp ý thêm.

- **`P11`**  
  Thêm DeepSeek hay một nhà cung cấp OpenAI-compatible có làm chatbot "mạnh" hơn thật không, hay chỉ giúp lúc Gemini hết quota? Phân tích lợi – hại (chi phí, ép schema, quyền riêng tư) trước khi mình quyết.

##### Topic 2: Concept Explanations, Algorithms & Literature Grounding (`P12` – `P22`)

- **`P12`**  
  Planning fallacy là gì? Có nghiên cứu nào cho biết sinh viên thường vượt ước lượng khoảng bao nhiêu phần trăm không?

- **`P13`**  
  Giải thích khác nhau giữa `LOCAL_INSERTION`, `RIPPLE_SHIFT` và `FULL_REBUILD`. Khi nào nên dùng cái nào?

- **`P14`**  
  "Độ ổn định lịch" (schedule stability) được tính thế nào? Tại sao mẫu số chỉ tính các khối không bị sự cố đè trực tiếp?

- **`P15`**  
  Giải thích Bayes shrinkage kết hợp EWMA để học α theo môn. Vì sao khi `n=0` thì α phải bằng α₀, và `κ` ảnh hưởng thế nào khi gặp một ngoại lai?

- **`P16`**  
  Phương trình Temporal Motivation Theory của Steel (2007) gồm những biến nào? Nếu đặt nhầm `Γ` lên tử số thì mô phỏng sai theo hướng nào?

- **`P17`**  
  RUM của McFadden (1974) được dùng trong mô phỏng sinh viên để làm gì?

- **`P18`**  
  Social Jetlag theo Smarr & Schirmer tính như thế nào? Dấu của SJL tương ứng phase advance hay phase delay?

- **`P19`**  
  Giải thích DFS 3 màu để phát hiện chu trình trong đồ thị phụ thuộc. Viết dạng lặp thay vì đệ quy thì cần lưu gì trên stack?

- **`P20`**  
  Vì sao làm tròn lên hai lần về lưới 15 phút lại biến task 15 phút thành 30 phút? Cho ví dụ bằng số.

- **`P21`**  
  `thinking_level` của Gemini ảnh hưởng gì tới độ trễ? Tại sao chỉ một lần `ReadTimeout` lại khiến app chạy `flash-lite` suốt 5 phút?

- **`P22`**  
  Quy tắc xếp lịch thật sự nằm ở đâu trong code — trong câu trả lời của LLM hay trong solver? Liệt kê từng lớp chặn (gatekeeper, solver, lưới thời gian) và nói rõ lớp nào chặn được gì.

##### Topic 3: Authoring Specs, Planning & Constraint-Driven Builds (`P23` – `P35`)

- **`P23`**  
  Viết `spec.md` cho Estimate Buffer theo khung: Problem, User stories, Functional requirements, Clarifications, Acceptance criteria, Out of scope. Dùng đúng quyết định của mình: `RARELY 1.00 / SOMETIMES 1.10 / OFTEN 1.25`, để trống = bản Baseline nền, làm tròn gần nhất có sàn.

- **`P24`**  
  Thêm bảng Clarifications: câu hỏi – quyết định – lý do. Mục C2 phải giải thích vì sao mình sửa input của test gap thay vì đổi mặc định sang OFTEN.

- **`P25`**  
  Viết `plan.md`: bảng thay đổi theo tầng (Models / Controller / Web API / Web UI / Tests), các ràng buộc INV-1..3, công thức làm tròn dạng số nguyên và bảng rủi ro. Vẽ thêm 3 sơ đồ Mermaid: luồng dữ liệu, sequence khi overrun, flowchart quy tắc làm tròn.

- **`P26`**  
  Làm theo `plan.md`, bước 1: tạo `src/estimate_buffer.py` chỉ gồm hàm thuần `normalize_habit`, `multiplier_for_habit`, `planned_duration_min`, `buffer_reason`. Dùng số nguyên phần trăm. Không import gì từ `web`, `fastapi`, `controller`, `solvers`.

- **`P27`**  
  Bước 2: thêm `estimate_habit` vào `CommitmentsProfile` (nhận cả chữ thường và field `profile.estimate_habit`), thêm `buffer_multiplier` vào `Task` trong khoảng 1.0–2.0. **Không sửa bất kỳ file nào trong `src/solvers/`.**

- **`P28`**  
  `apply_estimate_buffer` phải idempotent và chạy trên bản sao: gọi 2 lần ra cùng kết quả, object của người gọi không đổi. Gắn reason code `ESTIMATE_BUFFER` kèm `estimate_min`, `planned_min`, `multiplier`.

- **`P29`**  
  Overrun phải cộng vào **ước lượng thô** rồi mới đệm lại; API trả thêm `new_estimate_min` để UI lưu ước lượng chứ không lưu giá trị đã đệm. Trên Workbench thêm selector "Thói quen ước lượng", dòng xem trước "dự trù X phút" và cột "Ước lượng → Dự trù".

- **`P30`**  
  Tạo `intent_classifier.py` tất định, dưới 2 ms mỗi lượt. Quy tắc ưu tiên: xóa luôn thắng báo bận; "xong A rồi mới làm B" không được hiểu là "đã xong A".

- **`P31`**  
  Khi người dùng nói "sau khi xong X", tìm X trong `tasks_raw` và kiểm tra chu trình trước khi thêm `depends_on`. Nếu tạo vòng thì trả `NEEDS_CLARIFICATION` giải thích vòng lặp, không được âm thầm bỏ qua.

- **`P32`**  
  Có file đính kèm và người dùng gõ thời lượng nhỏ hơn 0.5 × `suggested_total_min` → trả `USER_VS_DOC_UNDERESTIMATE` với 2 quick chip (dùng mốc từ đề bài / giữ thời lượng của mình). Không gõ thời lượng thì tự điền từ digest.

- **`P33`**  
  Ở `handlers.py`, import có điều kiện các module từ nhánh đồng đội (Nhịp sinh học, Thích nghi đa tuần của Bình, Giả lập của Bảo) bằng `try/except ImportError` và kiểm `inspect.signature` của `build_thinking_summary`, bảo đảm test luôn xanh bất kể thứ tự merge nhánh.

- **`P34`**  
  Tách `app.js` thành các module ES (`state`, `api`, `render-calendar`, `render-list`, `modals`, `input-drawer`), giữ nguyên toàn bộ endpoint; sau đó chỉnh UI cho khớp hợp đồng đánh giá mới và thêm bộ chọn suite + bảng so sánh solver qua `v3_services.py`.

- **`P35`**  
  Viết `llm_providers.py` hỗ trợ `deepseek` và `openai_compat` theo `LLM_PROVIDER_ORDER`. Mỗi provider tối đa 1 call mỗi lượt, có bucket rate guard riêng, key không bao giờ trả về client, và plan từ provider nào cũng phải đi qua đúng gatekeeper + solver như Gemini.

##### Topic 4: Paper Alignment & Verification Documentation (`P36` – `P43`)

- **`P36`**  
  Đối chiếu từng tiêu chí trong `Testing_Plan.md` với bài báo nguồn. Tiêu chí nào không trích được trang cụ thể thì đánh dấu để mình quyết định bỏ hay giữ.

- **`P37`**  
  Trọng số Corne `10:3:1` lấy từ đâu? Nếu Schaerf §4.2 chỉ cho thứ tự giảm dần thì đổi sang so sánh theo vector từ điển, đừng tự bịa số.

- **`P38`**  
  Tính lại Social Jetlag đúng theo Smarr & Schirmer: dùng hoạt động khối học, ngày theo lịch, median vòng gộp, `SJL = class − non-class`. Sau đó kiểm lại nhãn PHASE_ADVANCE/DELAY.

- **`P39`**  
  Bất biến của Regime 2 hình như luôn pass. Chứng minh bằng một input lẽ ra phải fail, rồi viết lại bất biến cho đúng.

- **`P40`**  
  Ghi kết quả rà soát vào `M4_Verification_Notes.md`: bảng test trước/sau khi gộp, cổng 5 bất biến kèm bằng chứng, danh sách lỗi B1–B8 có mức độ và đề xuất sửa, lỗi UI↔API U1–U6 kèm cách tái hiện.

- **`P41`**  
  Viết tài liệu audit nhánh `minhfinal`: quy tắc xếp lịch có thật sự nằm trong thuật toán không, bảng 3 lớp chặn, lỗ hổng tìm thấy và cách vá, giới hạn còn lại. Không viết là "đã giải quyết" nếu chưa đo trên key thật.

- **`P42`**  
  Ghi thêm một mục vào `CT_Rationale_Log.md` cho mỗi lần sửa B1–B5, B8: vì sao chọn cách sửa này mà không chọn cách khác.

- **`P43`**  
  Chuẩn bị nội dung 4 slide "Abstraction of Problem Definition into Formal Specification" từ `Formal_Spec_And_Patterns.md`, mỗi slide một ý, có ví dụ từ tính năng của nhóm.

##### Topic 5: Isolated Module Testing & Cross-Branch Auditing (`P44` – `P55`)

- **`P44`**  
  Viết `test_estimate_buffer.py` phủ đủ AC1–AC7. Riêng AC2: chạy T01–T10 không có `estimate_habit` và so với kết quả bản Baseline nền.

- **`P45`**  
  Thêm test: OFTEN với ước lượng 5, 10, 15 phút → block đều 15 phút và **không** có reason `ESTIMATE_BUFFER`. Thêm test tất định: cùng input chạy 3 lần, so hash.

- **`P46`**  
  Test overrun qua `/api/progress`: ước lượng 60, vượt 30 → `new_estimate_min == 90`, `new_duration_min == 120`.

- **`P47`**  
  Viết `test_chat_lifecycle_and_grounding.py`: mỗi ý định có câu dương và câu âm. "Huy rủ mình họp khẩn" vẫn là báo bận; "Thứ 5 hủy lịch họp CLB nhé" là xóa. A→B→C rồi thêm C→A phải trả `CIRCULAR_DEPENDENCY`, `depends_on` không đổi.

- **`P48`**  
  Lỗi `B5` hiện vẫn bị `app.py` chặn trước router; viết test qua HTTP đánh dấu `xfail(strict=True)` để tự động báo nhắc khi phối hợp xử lý xong lớp route ở nhánh liên quan.

- **`P49`**  
  Viết 21 test cho quy tắc LLM: 7 plan đối kháng, 1 khung qua đêm, 1 UPDATE vào giờ ngủ, fuzz 60 plan ngẫu nhiên seed cố định. Mỗi lịch kiểm lại trên **lưới dựng độc lập**: không đè SLEEP/bữa ăn/lớp/khối khác, không trước `now`, không sau deadline.

- **`P50`**  
  Test scope guard: 10 câu ngoài phạm vi (giải phương trình, viết code, dịch, thời tiết…) phải trả câu từ chối với **0 lần gọi API**; 10 câu xếp lịch như "Làm bài tập giải phương trình 1 tiếng trước thứ 5" không bị chặn.

- **`P51`**  
  Đây là 2 nhánh Wave 1A của thích nghi đa tuần (Lê Tiến Bình) và giả lập sinh viên (Nguyễn Nguyễn Gia Bảo). Không sửa code; chỉ đọc diff so với `main`, lập bảng tệp thay đổi và kiểm tra xung đột chéo.

- **`P52`**  
  Kiểm bất biến 1 và 2 bằng code và bằng số: adapter có bao giờ nhân lên `planned_duration_min` đã đệm không? α có luôn bị kẹp trong `[1.00, 1.60]`? Với `n=0` và một ngoại lai `A/E = 5.0` thì α ra bao nhiêu? Trích dòng code làm bằng chứng.

- **`P53`**  
  Kiểm `student_simulator.py`: RNG có cô lập bằng `random.Random(seed)` không? Chạy 3 lần `seed=42` và so SHA-256. `Γ` có nằm ở mẫu số không? Nghỉ ≥ 15 phút có hồi mệt không?

- **`P54`**  
  Khi chạy lẻ nhánh thích nghi đa tuần pass `25/25` và nhánh giả lập pass `5/5`, nhưng khi gộp chung lại phát sinh `2` test fail. Truy tìm nguyên nhân gốc gây lệch hợp đồng chứ tuyệt đối không nới assertion cho test xanh.

- **`P55`**  
  Quét seed `40..49`, `weeks=4` với `n_students = 1, 5, 10` và báo tỉ lệ hội tụ từng trường hợp. Mình muốn biết kết luận "Tuần 4 tốt hơn Tuần 1" có ổn định không hay phụ thuộc seed.

##### Topic 6: Live Bugfixes, Root-Cause Tracing & Merge Governance (`P56` – `P67`)

- **`P56`**  
  Sửa `B1` để simulator đọc khớp khóa `chronic_disruption_window`, **không** làm thay đổi ngưỡng `≥ 2` trong thuật toán thích nghi đa tuần của Lê Tiến Bình. Chạy chẩn đoán 7 tuần seed 42 và cho mình xem từ tuần nào trở đi không còn block nào rơi vào Thứ 5 19:30–21:00.

- **`P57`**  
  Với B3, đừng nới `>` thành `>=`. Tách test: 1 sinh viên chỉ kiểm tất định + SLA `< 1000 ms`; phần hội tụ chạy trên nhóm 10 sinh viên và kiểm thêm backend là simulator thật, không phải bản giả.

- **`P58`**  
  B4: sự cố một lần đang được lưu thành `FixedEvent` lặp mỗi tuần. Sang tuần mới hãy bỏ cả `DISRUPTION` lẫn `ADVISORY_BUFFER`, nhưng giữ `disruption_logs` để vẫn học được vùng bận mãn tính.

- **`P59`**  
  B5 + B8: "Hủy lịch họp CLB thứ 5" đang bị hiểu là báo bận, còn "Tối nay mình bận đột xuất họp nhóm 19h-21h" thì vẫn hỏi lại ngày. Sửa cả hai; "tối mai" vẫn phải là ngày mai, tiêu đề làm sạch thành "Họp nhóm đột xuất". Không sửa vào `clause_condenser.py` thuộc cụm NLP đồng đội.

- **`P60`**  
  Bộ test đang tính sai tuần quá hạn khi chuyển tuần trên web. Viết test tái hiện trước rồi mới sửa chỗ tính `week_offset`. Tiện thể chuyển điều hướng tuần sang chỉ xem và thêm nút "Xóa toàn bộ lịch" có hộp thoại xác nhận.

- **`P61`**  
  Gemini cứ tụt xuống `flash-lite`. Đọc `chat_brain.py`, `llm_rate_guard.py` và luồng "Lưu Key", liệt kê chuỗi nguyên nhân trước, chưa sửa. Mình cần biết lỗi nào làm `-lite` bị ghim vĩnh viễn vào `.env`.

- **`P62`**  
  Sửa theo 4 nguyên nhân vừa tìm: gửi `thinking_level=LOW` cho Flash, cooldown theo từng model tăng dần 30→60→120→300s, `-lite` chỉ là dự phòng tạm không được promote, 429 theo ngày thì khóa đến giờ reset quota. Viết thêm `llm_diagnose.py` để mình tự đo trên key thật.

- **`P63`**  
  Chatbot đang giải phương trình "x^2-4=0" khi người dùng hỏi. Chặn bằng code cho mọi provider: kiểm trước khi gọi API và kiểm `reply_vi` sau khi gọi. Không được chặn câu xếp lịch có chữ "phương trình".

- **`P64`**  
  Phối hợp đồng bộ nhánh `/api/repair` trên web với chốt bảo vệ quá khứ của nhóm: neo chặt kiểm tra vào `profile.now` giống luồng chat hội thoại, trả HTTP 400 tiếng Việt rõ ràng nếu khung báo bận đã trôi qua.

- **`P65`**  
  Task bị chia nhiều phiên và cùng bị dời thì câu trả lời đang liệt kê task đó nhiều lần. Gom theo task ("dời 3 phiên của 2 việc bị trùng"); nếu không còn đủ giờ trước hạn thì nói rõ đã giữ nguyên giờ ngủ và lịch cố định, việc được đưa vào "Chưa xếp được" — mỗi task hiện một lần, cộng dồn thời lượng. Hạn chót trong lý do phải hiện bằng tiếng Việt.

- **`P66`**  
  Gộp nhánh thích nghi đa tuần (Lê Tiến Bình) và nhánh giả lập sinh viên (Nguyễn Nguyễn Gia Bảo) vào nhánh `verification` tách từ `main`, chạy lại toàn bộ `tests/`, `clean_runner.py --pass` và `Testing_System` rồi báo số pass/fail **trước khi** mình viết thêm bất cứ gì vào `handlers.py`.

- **`P67`**  
  Merge `feat/v3-solvers-and-member-eval` vào `main` cùng Renew UI. Nếu conflict ở `web/api.py` hay `app.js` thì giữ hợp đồng đánh giá mới của backend, chạy lại `test_ui_v3_endpoints.py` rồi mới commit; đặt tên commit theo chuẩn kỹ thuật, không gắn ghi chú nội bộ không mang tính kỹ thuật.

---

### Section 7: Hoàng Minh Anh (`25125001`) — Thinker 2

- **AI Tools Used:** **Antigravity IDE** *(Multi-step reasoning models)*

#### 7.1. AI Workflow & Output Verification

Instead of handing over open-ended implementation authority ("blind vibe-coding"), every step with **Antigravity** operated under strict software engineering discipline: **the engineer owns architectural design, business invariants, and final sign-off; AI executes under continuous verification.**

**Six Strategic Principles Applied Throughout the Project:**

1. **Locking Design Before Execution (*Read-Only Planning Gate*):**
   - Prior to every major deliverable (Lab 04 overload triage preview, optimization solvers + `member_eval`, or the `>10`-bug cleanup sweep on `main`), Antigravity was locked in read-only discovery: fetching all Git branches (`git fetch --all`), surveying teammates' files to prevent conflicts, and presenting a *Master Plan & Spec* for approval. Zero source edits were permitted before plan lock.
2. **Commercial-Grade Standards & Hard Invariant Protection (*Commercial-Grade Constraints*):**
   - Prompts explicitly mandated production reliability for students rather than fragile demo scripts: hard-locking sleep schedules (blocking `02:00–04:00 AM` allocations), preserving fixed events during overloads, handling timezone-naive inputs/multi-day strings safely, and isolating local persistence cleanly.
3. **Test-First Bug Confirmation (*Test-Before-Fix*):**
   - When auditing anomalies or targeting `10+` bugs, AI always had to produce independent failing reproduction tests for manual inspection—and explain exact PowerShell/`pytest` diagnostic commands—before authorization to fix source code.
4. **Atomic Scope & Commit Granularity Governance (*Atomic Commit Governance*):**
   - Commit cadence matched task nature: the `12`-bug sweep enforced `12` clean, standalone fix commits plus `1` regression suite commit, whereas the Round-2 cross-audit consolidated all hardening fixes into **1 clean summary commit** to preserve readable Git history.
5. **Multi-Source Cross-Verification (*Live Code vs Spec Docs vs Browser Testing*):**
   - Never trusted stale docs blindly: continuously verified flows live in browser (`http://127.0.0.1:8000`), catching drift immediately (e.g., transitioning from `Live Focus Timer` to manual *Actual-Time Check-in* entry, past-tasks tray `^` placement, `Triage Suggestions`, `Undo`) so specifications mirrored live code 100%.
6. **Self-Contained Handoff Documentation (*Self-Contained Handoff*):**
   - Following intensive sessions, always compiled code status, executed test metrics, and next steps into standalone handoff docs (`HANDOFF_V3_MEMBER_EVAL_AND_P1.md`) so any teammate could resume seamlessly without reading prior chat history.

#### 7.2. Representative Prompt Logs (Full Prompt Log — 55 Prompts)

> Below are `55` strategic prompts preserved in their original Vietnamese phrasing from **Antigravity IDE** sessions (`28/10/2026 – 11/12/2026`) across `6` topics (`P01` – `P55`), spanning **Overload Detection & Triage (`Overload Triage`)**, **Daily Execution Tracking (*Actual-Time Check-in*)**, **`member_eval`**, **`Testing_System v2.1`**, and **Cross-Audit & Regression Testing**.

##### Topic 1: Ideation, UI/UX Direction & Architectural Planning (`P01` – `P09`)

- **`P01`**  
  Theo định hướng trải nghiệm người dùng của tôi, giao diện nền tảng phải tách gọn giữa màn hình lập lịch chính, khay việc chưa xếp và cảnh báo trực quan khi lịch quá tải. Hãy thẩm định lộ trình chuyển màn hình này trước khi chốt bản kế hoạch UI/UX tổng thể.

- **`P02`**  
  Tôi vừa tải lên đề bài Lab 04 (*From Spec to Code*). Hãy đóng vai trò kỹ sư phần mềm phụ trách chính, đọc kỹ tài liệu kết hợp khảo sát toàn bộ workspace và mọi nhánh Git remote (`git fetch --all`, `git branch -r`) để lập *Master Plan & Tech Spec* cho tính năng của tôi. Trong pha này tuyệt đối không sửa code hay cài thêm thư viện — chỉ xuất bản đặc tả chi tiết để tôi duyệt trước.

- **`P03`**  
  Khi khảo sát nhánh của các thành viên khác (đặc biệt nhánh có bộ test và nhánh `estimate-buffer`), hãy đối chiếu chính xác những file nào họ đã chỉnh sửa để thiết kế ranh giới module cho Feature 002 (`002-overload-triage-preview`), đảm bảo khi merge sau này không gây xung đột kiến trúc.

- **`P04`**  
  Với mục tiêu đưa SmartSchedule lên mức **thương mại hóa thực tế cho học sinh, sinh viên** chứ không chỉ để demo bề nổi, hãy rà soát nhánh `feat/v3-solvers-and-member-eval`, đọc toàn bộ `Testing_Plan/summary_plan.md` cùng các tài liệu thiết kế của nhóm, rồi đề xuất lộ trình hành động kết hợp song song giữa phát triển tính năng và tiêu chuẩn đánh giá chất lượng.

- **`P05`**  
  Để đánh giá khách quan chất lượng các bộ giải mà không bị thiên vị bởi tên thuật toán, tôi chốt thiết kế công cụ chấm mù `member_eval` chạy cô lập trên cổng riêng `8010` và ẩn danh tính solver. Hãy thẩm định kiến trúc cách ly dữ liệu này rồi mới triển khai.

- **`P06`**  
  Tôi chủ trương đưa bảng giám sát **4 trụ cột `Testing_System v2.1`** trực tiếp lên API và Web theo thời gian thực đồng thời mở `HYBRID_ALNS` làm solver mặc định. Hãy đánh giá tác động độ trễ và tiêu chí an toàn trên web trước khi tích hợp.

- **`P07`**  
  Nhằm giúp người dùng kiểm soát hệ quả trước khi thay đổi lịch quá tải, tôi chọn mô hình Trade-off Preview cho 4 phương án **O1–O4** (`SKIP_HABIT`, `SHORTEN_TASK`, `ALLOW_SPLIT`, `POSTPONE_LOWEST`) thay vì tự áp dụng ngầm. Hãy phản biện ca biên xâm phạm giờ ngủ trước khi hoàn thiện bản kế hoạch.

- **`P08`**  
  Dựa trên mẫu các commit sửa lỗi cục bộ chuẩn chỉnh mà nhóm vừa đẩy lên `main`, hãy lập kế hoạch rà soát và xử lý từ 10 lỗi thực tế trở lên: phân nhóm lỗi theo mức độ ảnh hưởng người dùng, dự kiến bài test chứng minh cho từng lỗi và quy tắc đặt tên commit rõ ràng, tuyệt đối không làm phát sinh bug dây chuyền.

- **`P09`**  
  Theo tiêu chuẩn nghiệm thu sản phẩm thực tế tôi đặt ra, mọi tính năng đều phải giữ 4 chốt an toàn: khóa cứng giờ ngủ ≥ 6 tiếng, giữ nguyên lịch cố định, không âm thầm xóa việc và luôn cho phép `Undo`; hãy thẩm định xem có luồng nào đang vi phạm các chốt này không.

##### Topic 2: Codebase Comprehension, Theoretical Grounding & Reporting Analysis (`P10` – `P20`)

- **`P10`**  
  Kiểm tra lại thật kỹ vì sao file kế hoạch tôi cần lại chưa thấy trong thư mục local — xác minh xem thao tác `git fetch` và `git pull` trên đúng nhánh `feat/v3-solvers-and-member-eval` từ GitHub đã lấy đủ bản mới nhất chưa, rồi báo cáo chính xác trạng thái đồng bộ.

- **`P11`**  
  Kéo toàn bộ các nhánh từ GitHub về máy và trả lời rành mạch hai câu hỏi: (1) File chia công việc giai đoạn tiếp theo đang nằm ở nhánh nào, thư mục nào, yêu cầu tôi làm những đầu việc gì? (2) Các tính năng mới nhất mà Đức Minh vừa cập nhật lên app có ảnh hưởng gì đến phân hệ tôi đang giữ không?

- **`P12`**  
  Tổng hợp ngắn gọn bằng tiếng Việt toàn bộ phạm vi kỹ thuật đã hoàn thành cho Feature 002 (từ đặc tả, cài đặt đến bộ test độc lập) kèm danh sách các tệp mã nguồn cốt lõi tương ứng.

- **`P13`**  
  Truy vết lịch sử các commit cũ từ commit nền `c8ae039` qua các mốc *chuỗi nâng cấp từ bản nền đến bản hoàn thiện*, kể lại quá trình tiến hóa của SmartSchedule: mỗi phiên bản bổ sung tính năng gì, giải quyết vướng mắc thực tế nào của bản trước và vì sao nhóm quyết định thiết kế bước cải tiến đó.

- **`P14`**  
  Rà soát các trọng số đang dùng trong bộ giải và hồ sơ người dùng (`alpha_light`, `alpha_heavy`, hệ số tải nhận thức `COGNITIVE_LOAD`, điểm sóng nhịp sinh học 24h, `stability_score`) để đối chiếu nguồn gốc bài toán thực tế của từng tham số.

- **`P15`**  
  Tổng hợp toàn bộ các *edge cases* đặc biệt của ứng dụng thành bảng 3 cột *Human Behavioral Pattern → Real-World Impact → Deterministic Logic Rule* để đối chiếu chéo lý thuyết *Pattern Recognition* với quy tắc tất định trong mã nguồn.

- **`P16`**  
  Dựa vào các commit vá lỗi vừa được push lên nhánh `main`, hãy đọc diff của từng commit và phân tích ngắn gọn: mỗi commit đã sửa đúng lỗi gì, nguyên nhân gốc rễ nằm ở hàm nào và có tạo thay đổi về contract API/UI không.

- **`P17`**  
  Giải thích chi tiết kiến trúc chạy ứng dụng cục bộ (`FastAPI + Uvicorn + SQLite`), cách đọc trạng thái qua UI và câu hỏi quan trọng: khi tôi chỉnh sửa dữ liệu, nhập lịch hoặc test thao tác trên trình duyệt local thì có gì bị thay đổi lên repository GitHub hay ảnh hưởng nhánh của thành viên khác không?

- **`P18`**  
  Khi tôi yêu cầu bài test tái hiện bug, vì sao kết quả lại là các câu lệnh PowerShell chạy script Python thay vì file rời, và tôi cần đọc những dòng output nào để tự mình đánh giá được lỗi đó là thật (FAIL trước khi sửa / PASS sau khi sửa)?

- **`P19`**  
  Giải thích tường tận cơ chế chấm điểm **4 trụ cột trong `Testing_System v2.1`** và cách thuật toán **`HYBRID_ALNS`** kết hợp tìm kiếm lân cận thích nghi với các ràng buộc cứng của sinh viên để đạt điểm cao hơn các bộ giải Greedy thông thường.

- **`P20`**  
  Phân tích rõ luồng dữ liệu khép kín của hai tính năng **Gỡ kẹt quá tải** và **Theo dõi thực thi hằng ngày** trên UI hiện tại: từ lúc Chat/UI gửi request quá tải, tính toán `OverloadReport` ở Backend, áp dụng phương án O1–O4 hoặc Undo, cho tới lúc ghi nhận **Actual-Time Check-in** (`check-in phút thực tế`) và cập nhật thanh tiến độ ngày + khay việc quá khứ `^`.

##### Topic 3: Plan-Driven Feature Implementation (`P21` – `P31`)

- **`P21`**  
  Tôi chính thức phê duyệt Bản kế hoạch & Đặc tả kỹ thuật cho Feature 002 (`002-overload-triage-preview`). Hãy chuyển sang Pha Thực Thi: tạo nhánh `hmanh` từ đúng nhánh nền có sẵn bộ test (`origin/verification_tests_ver1` hoặc `main` kèm `verification_tests`) và triển khai tuần tự từ **Task 1 đến Task 7**, kiểm thử xong từng bước mới chuyển tiếp.

- **`P22`**  
  Triển khai trọn vẹn tầng tính toán của **Overload Triage Engine (`O1–O4`)**: phát hiện thiếu hụt ngân sách giờ trống trước hạn chót, mô phỏng trước kết quả của 4 phương án (`SKIP_HABIT`, `SHORTEN_TASK`, `ALLOW_SPLIT`, `POSTPONE_LOWEST`) kèm số liệu so sánh giờ được giải phóng, và tuyệt đối không xâm phạm khung giờ ngủ hay lịch cố định.

- **`P23`**  
  Xây dựng công cụ đánh giá mù **`member_eval`** chạy độc lập ở cổng `8010`: hỗ trợ nạp kịch bản đa dạng, giấu tên thuật toán sinh lịch để thành viên nhóm chấm điểm khách quan qua giao diện HTML Viewer, ghi kết quả về aggregator và kèm bộ unit test xác minh hoạt động của evaluator.

- **`P24`**  
  Tích hợp **API và giao diện Web theo dõi sức khỏe 4 trụ cột `Testing_System v2.1` theo thời gian thực**, đồng thời cấu hình **`HYBRID_ALNS`** làm bộ giải được công khai đầy đủ cả trên giao diện web lẫn danh sách `--solver` của CLI `main.py`.

- **`P25`**  
  Kết nối trơn tru Modal **Gợi ý gỡ kẹt lịch trình** trên Frontend với các endpoint xử lý quá tải ở Backend: hiển thị rõ badge tác vụ bị kẹt, giải thích ngắn gọn lý do thiếu giờ, nút áp dụng ngay từng phương án O1–O4 và tích hợp thẳng vào hàng đợi `Undo` để người dùng hoàn tác chỉ với 1 lần bấm.

- **`P26`**  
  Kiểm tra và đảm bảo phương án **`SKIP_HABIT`** khi được người dùng chọn không chỉ tạm ẩn khối thói quen trên lịch tuần hiện tại mà còn cập nhật đồng bộ tần suất trong `personal_habits`, giúp các lần giải lịch tiếp theo trong tuần không tự sinh lại thói quen vừa tạm nghỉ.

- **`P27`**  
  Hoàn thiện kết nối đầu-cuối cho luồng **Theo dõi thực thi hằng ngày**: thanh tiến độ ngày đếm chính xác cả khối hiện tại lẫn khối quá khứ trong ngày, hộp thoại chi tiết cho phép bấm hoàn thành nhanh hoặc nhập chính xác số phút thực tế (*Actual-Time Check-in*), và đồng bộ ngay lập tức với bảng `Việc của bạn`.

- **`P28`**  
  Đảm bảo luồng **Kéo dài giờ làm (`Overrun`)** khi bấm `Chưa hoàn thành` trên một phiên học cho phép chọn nhanh mức `+30 phút` hoặc dời khe trống, tự động điều chỉnh các phiên phía sau bằng *Local Repair* mà vẫn giữ điểm ổn định cao và không đẩy bài vào giờ ngủ.

- **`P29`**  
  Triển khai chuẩn xác luồng **Khay cứu việc quá khứ (`^`)**: tự động gom các phiên quá giờ chưa xác nhận vào thanh góc dưới trái, hỗ trợ thao tác 1 chạm `Xong` / `Chưa xong`, và kích hoạt hộp thoại `DEADLINE_CONFLICT` với tối đa 3 phương án cứu (dời khe trống sớm nhất, xếp phần kịp làm trước hạn, hoặc chuyển vào Bảng tự chỉnh thủ công) khi việc quá khứ đã sát hạn.

- **`P30`**  
  Đối chiếu lại toàn bộ `Testing_Plan/summary_plan.md` sau khi hoàn thành `member_eval` và tích hợp `v2.1`: cập nhật trạng thái các đầu việc đã hoàn tất, chạy lại toàn bộ bộ test tự động để xác nhận không có phần nào bị bỏ sót.

- **`P31`**  
  Rà soát và hoàn thiện cả hai lớp thông số trên `LocalRepair` và `CrossWeekPreferenceAdapter` sao cho các trạng thái hoàn thành thực tế (*Actual-Time Check-in*), điều chỉnh thói quen và lịch sử sửa lịch đột xuất đều được lưu bền vững vào SQLite (`data/runtime/local_state.db`) sau mỗi lần reload `F5`.

##### Topic 4: Systematic Defect Discovery & Isolated Per-Module Tests (`P32` – `P42`)

- **`P32`**  
  Đọc toàn bộ dự án trên nhánh `main`, hướng dẫn tôi cách chạy và quan sát từng màn hình, sau đó thực hiện một lượt khảo sát **chỉ đọc** để liệt kê các bug thực sự tồn tại trong codebase kèm vị trí file và hướng khắc phục đề xuất. Tuyệt đối không sửa code trong bước này.

- **`P33`**  
  Hãy đồng bộ sạch sẽ toàn bộ source code mới nhất từ GitHub (`git pull` hoặc reset khớp hoàn toàn với `origin/main`, loại bỏ sai lệch local nếu có), rồi xác nhận lại với tôi danh sách những lỗi còn tồn đọng thực tế sau các bản cập nhật mới nhất của đồng đội.

- **`P34`**  
  Cung cấp cho tôi một bộ kịch bản kiểm thử nhanh (cả thao tác UI trên trình duyệt lẫn test script) nhắm thẳng vào những điểm dễ phát sinh lỗi nhất: nhập `.ics` nhiều múi giờ, kéo thả khối lịch, gỡ kẹt quá tải, sửa lịch cố định lặp nhiều thứ và hoàn tác `Undo`.

- **`P35`**  
  Đối với nhóm `12` lỗi đã khoanh vùng trên `main`, nguyên tắc bắt buộc là: **mỗi lỗi nghi ngờ phải có một bài test độc lập tái hiện được lỗi trước (ra trạng thái FAIL với code hiện tại)** để tôi tự kiểm chứng rồi mới được phép viết code sửa. Hãy dựng toàn bộ các test tái hiện này trước.

- **`P36`**  
  Viết unit test độc lập kiểm chứng lớp đọc trường dữ liệu trong **Live Focus Timer**, chứng minh trường hợp `ScheduleBlock` trả về key dạng `snake_case` (`start_time`, `end_time`, `block_id`) khiến bộ đếm bị lệch hoặc không đọc được thông tin phiên học.

- **`P37`**  
  Phối hợp mở rộng bộ test độc lập cho **module `.ics` (RFC 5545)** ở cả tầng API (`parse_ics_content`) và tầng Core (`FixedEvent` / `Task` importer): kiểm tra đầu vào chứa timestamp `UTC Z`, ký tự escape `\,` `\;` `\n`, chuẩn hóa `day`, `event_type` và `deadline_iso`.

- **`P38`**  
  Xây dựng test tái hiện cho phân hệ **Nhịp sinh học & Thích nghi xuyên tuần**: chứng minh trường hợp hồ sơ chuyển sang khung giờ tập trung tốt nhất mới trong tuần nhưng khung giờ đỉnh cũ không bị hạ điểm (`stale peak window`) hoặc bị tự trừ điểm sai, cũng như trường hợp `api_adapt_next_week` gặp timestamp thiếu múi giờ (`tz-naive`) gây crash.

- **`P39`**  
  Tạo test độc lập kiểm chứng **tính toàn vẹn trạng thái khi thao tác Lịch, Repair & Undo**: (a) áp dụng kết quả từ `POST /api/repair` phải cập nhật lịch và đẩy được Undo snapshot; (b) kéo thả/di chuyển khối trên lịch không được làm mất `unplaced_tasks` và metadata sẵn có; (c) bấm `Undo` phải khôi phục đúng trạng thái `edgeCase` đã giải quyết trên khung chat.

- **`P40`**  
  Viết test kiểm chứng cho các lỗi dữ liệu biên ở UI/CLI/API: (a) sửa sự kiện cố định có chuỗi `day_of_week` ngăn cách bằng dấu phẩy bị lỗi tách thứ; (b) chọn `HYBRID_ALNS` trên CLI `--solver` và trạng thái mặc định UI chưa khớp; (c) các endpoint có xác thực workspace nuốt nhầm `HTTPException` thành lỗi 500 thay vì giữ nguyên HTTP status code gốc.

- **`P41`**  
  Sau khi kiểm chứng xong từng bài test lẻ cho 12 lỗi, hãy tổng hợp tất cả thành một **bộ Regression Test suite thống nhất, chạy độc lập không phụ thuộc mạng hay API ngoài** để lưu vĩnh viễn vào repo.

- **`P42`**  
  Xây dựng thêm bộ test kiểm chứng sau kiểm toán chéo lần 2 cho các luồng tương tác chéo giữa **Biorhythm, ICS, Local Repair và Overload Triage**, đảm bảo chạy toàn bộ suite đạt `0` failure trước khi chốt bản sửa cuối.

##### Topic 5: Controlled Bug Fixing, Cross-Regression Auditing & Git Governance (`P43` – `P53`)

- **`P43`**  
  Tất cả bài test tái hiện 12 lỗi đều đã được xác nhận. Bây giờ hãy tiến hành sửa chính xác từng lỗi một theo kế hoạch đã duyệt; cứ sửa xong một lỗi thì chạy lại bài test tương ứng + regression test liên quan, đặt tên commit rõ ràng theo chuẩn Conventional Commits rồi commit tuần tự từng lỗi lên nhánh `main`.

- **`P44`**  
  Sau khi đẩy xong cả 12 commit sửa lỗi cùng commit bộ regression test, hãy thực hiện một đợt **kiểm toán chéo toàn diện (Post-Fix Cross-Audit)**: đọc lại toàn bộ `12` diff vừa sửa, kiểm tra xem có gây tác dụng phụ hay làm hỏng giả định của các phân hệ lân cận nào không.

- **`P45`**  
  Lưu ý quan trọng cho đợt kiểm toán chéo lần 2: mọi lỗi biên mới phát hiện ra (across biorhythm, ICS, repair, overload triage) phải sửa gọn dứt điểm, chạy toàn bộ bộ test để chứng minh an toàn rồi **gom tất cả thành duy nhất 1 commit tổng hợp dễ hiểu** trước khi push lên GitHub — tuyệt đối không tạo thêm hàng loạt commit vụn.

- **`P46`**  
  Kiểm tra lại toàn bộ cơ chế bảo vệ dữ liệu và xử lý lỗi trong nhóm endpoint được bảo vệ theo `workspace_id`: đảm bảo khi thiếu quyền, sai token hoặc sai tham số đầu vào thì luôn trả đúng mã lỗi `HTTPException` ban đầu (`401`/`403`/`404`/`422`) thay vì bị khối `except Exception` bao trùm biến thành `500`.

- **`P47`**  
  Phối hợp kiểm tra chéo các kịch bản thời gian nhạy cảm trong `api_adapt_next_week` và bộ đọc `.ics`: xử lý nhất quán giữa datetime có múi giờ (`VN_TZ`/`UTC Z`) và datetime không gắn múi giờ (`tz-naive`) để không xảy ra `TypeError: can't compare offset-naive and offset-aware datetimes`.

- **`P48`**  
  Khi áp dụng `SKIP_HABIT` hoặc sửa sự kiện cố định trên UI, kiểm tra cẩn thận việc chuẩn hóa kiểu dữ liệu giữa Frontend JS và Backend Python (mảng thứ vs chuỗi thứ phân cách dấu phẩy, danh sách `personal_habits` tần suất/tuần) để hai bên không lệch format sau khi lưu xuống SQLite.

- **`P49`**  
  Kiểm tra chéo hàng rào **bảo vệ giấc ngủ (Hard-Lock Sleep Guard)** trong hai tình huống nguy hiểm nhất: (a) người dùng chủ động chat ép AI xếp bài vào `2h–4h` sáng khi lịch tuần thi quá tải; (b) mở rộng hoặc nối giờ làm (`Overrun`) chạm vào sát giờ ngủ — hệ thống phải từ chối phần vi phạm và gợi ý khe trống hợp lệ thay thế.

- **`P50`**  
  Đồng bộ tất cả các nhánh làm việc từ GitHub (`git fetch --all` & `git pull`) một cách an toàn; nếu có ghi chú nháp cá nhân chưa kiểm chứng thì giữ ở trạng thái cục bộ, không để lẫn vào lệnh `git add` đẩy lên nhánh chung của nhóm.

- **`P51`**  
  Trước mỗi lần chuẩn bị commit và push lên `main`, luôn chạy `git status` và `git diff` kiểm tra danh sách file đã sửa để chắc chắn không đẩy nhầm file tạm (`.db`, `.env`, `__pycache__/`, dữ liệu test nháp) lên repository.

- **`P52`**  
  Kiểm tra tính toàn vẹn của cơ chế `Undo` khi người dùng thực hiện chuỗi thao tác hỗn hợp: vừa gỡ kẹt quá tải trên Chat/Modal, vừa sửa lịch bằng `POST /api/repair`, vừa kéo thả khối trên lưới — đảm bảo trạng thái lịch, `unplaced_tasks` và banner/chat `edgeCase` đều quay ngược chính xác.

- **`P53`**  
  Xác minh sau khi hoàn tất toàn bộ chuỗi sửa lỗi rằng cả Web UI (`HYBRID_ALNS` mặc định), CLI (`main.py --solver HYBRID_ALNS`) và các bộ test của nhóm đều chạy thông suốt trên nhánh `main` sạch sẽ, không còn conflict hay uncommitted garbage.

##### Topic 6: Technical Handoff & Environment Standardization (`P54` – `P55`)

- **`P54`**  
  Đóng gói hiện trạng kỹ thuật đã kiểm chứng (`member_eval` cổng `8010`, `Testing_System v2.1 4-Pillar`, `CT Log #18`, `Entry 016`) thành **tài liệu bàn giao độc lập** (`HANDOFF_V3_MEMBER_EVAL_AND_P1.md`) kèm tóm tắt ngắn các điều kiện chạy tiếp để đồng đội tích hợp thuận lợi.

- **`P55`**  
  Để bảo đảm môi trường chạy kiểm thử ổn định trên Windows, tôi cần tạo môi trường ảo `.venv`, cài đủ phụ thuộc qua `tools\scripts\setup_env.bat` và khởi động lại FastAPI server tại `http://127.0.0.1:8000`. Hãy kiểm tra biến môi trường và thực thi khởi chạy để xác minh không còn thiếu thư viện nào.
