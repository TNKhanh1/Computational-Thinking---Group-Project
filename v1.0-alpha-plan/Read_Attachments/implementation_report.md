# Task 2 Implementation Report — Document Attachment Decomposition (`.pdf`, `.md`, `.txt`)

> **Branch:** `v1.0-alpha-plan/read-attachments`  
> **Scope:** Zero-cost, low-latency attachment extraction and multi-step decomposition into DAG-linked scheduled tasks with Student Review Checklists.

---

## 1. Architecture & Components Delivered

1. **Promoted Open-Source PDF Extractor ([requirements.txt](../../environments/requirements.txt)):**
   - Added `pypdf>=4.0.0` (already available as `6.21.4` in runtime environment), strictly **lazy-imported** inside [`doc_attachment_parser.py`](../../smartschedule/nlp/doc_attachment_parser.py) functions to keep baseline memory delta near `0 KB` (`INV-5`).

2. **Upgraded Local Extractor, Boilerplate Compressor & Dual-Mode Decomposer ([doc_attachment_parser.py](../../smartschedule/nlp/doc_attachment_parser.py)):**
   - **`extract_attachment_text_with_meta`:** Multi-encoding support (`utf-8-sig`, `utf-16`, `latin-1`) for `.md`/`.txt`, lazy `pypdf` + stdlib stream extraction for `.pdf`, and fast **Scanned Image-PDF Detection** (`SCANNED_IMAGE_PDF` when `page_count >= 1` and `< 5` selectable words, never scraping PDF structure headers like `/MediaBox` or `/Pages`).
   - **`compress_document_for_decomposition`:** Strips administrative boilerplate (*Academic Integrity, Plagiarism Policy, Late Submission, References*) while preserving headings, bullets, checklists, weights/points, dates, and duration hints up to `6000` chars.
   - **3-Tier Deterministic Segmentation (`_segment_milestones`):**
     1. Priority 1: Numbered milestone headings (`Part 1`, `Bài 2`, `Step 1`).
     2. Priority 2 fallback: Unnumbered Markdown headings (`## ...` / `### ...` / `#### ...`).
     3. Priority 3 fallback: Actionable checklist / bullet lines (`- [ ] ...` while skipping already checked `- [x] ...`).
   - **`extract_document_deadline_hint`:** Extracts `YYYY-MM-DD`, `DD/MM/YYYY`, or `DD/MM` + `HH:MM` near deadline cues.
   - **`decompose_attachment_to_tasks`:** Bounded 32-entry **SHA-256 LRU cache** (`0 ms` cache hits), 1-call structured Gemini Flash breakdown (`LLMDocDecompositionPayload`, through `GeminiRateGuard`) when online key is active, and instant `$0` offline rule fallback.

3. **Backend API & Chat Integration ([app.py](../../smartschedule/api/app.py), [handlers.py](../../smartschedule/api/chat/handlers.py)):**
   - Added `POST /api/attachments/decompose` returning editable `subtasks`, `detected_deadline_date`, and scanned-PDF diagnostics.
   - Added `POST /api/attachments/commit-subtasks` converting approved subtasks into `15m`-quantized `Task` items with sequential `depends_on` edges, expanding `horizon_days` to `14` if deadline lands in Week 2, solving via `ScheduleController.solve_schedule` (with `HYBRID_ALNS` escalation when needed), and persisting state.
   - Updated `handle_chat_turn` to detect `SCANNED_IMAGE_PDF` early and return interactive `DECOMPOSE_ATTACHMENT` checklists (`attachment_plan`) while keeping all `P14a` underestimate flows intact.

4. **Dual UI Checklists ([quick-add-task.js](../../smartschedule/ui/js/quick-add-task.js), [chat-assistant.js](../../smartschedule/ui/js/chat-assistant.js), [app.js](../../smartschedule/ui/app.js), [api.js](../../smartschedule/ui/js/api.js), [state.js](../../smartschedule/ui/js/state.js), [shell.css](../../smartschedule/ui/css/shell.css)):**
   - **Quick Add Modal (`#btnQuickUploadDoc`):** Upload `.pdf`/`.md`/`.txt`, uncheck completed steps, edit durations in `15m` steps, set deadline, and click **✨ Thêm & Xếp lịch các bước đã chọn**.
   - **Chat Assistant (`attachmentPlan`):** Attach via `📎` or drag-and-drop and approve the inline checklist directly in chat with 1-click Undo support (`handleUndo`).

---

## 2. Verification Summary

- **JS Syntax (`node --check` on `app.js` & `smartschedule/ui/js/*.js`):** Passed (`ALL_JS_OK`).
- **Doc Parser, Attachment Pipeline, Lifecycle, UI & Architecture Pytest Suite (`85` tests including new [test_attachment_decomposition_pipeline.py](../../tests/logical/test_attachment_decomposition_pipeline.py)):** **85 passed, 0 failed** in `4.58s`.
- **Testing System v2.1 (`PYTHONPATH=.;v1.0-alpha-plan pytest v1.0-alpha-plan/Testing_System/tests -q`):** **39 passed, 0 failed** in `15.10s`.
- **Hybrid NL 200-Case Suite (`verify_hybrid_200.py`):** **200/200 passed (100.0%)** in `449.5 ms`.
