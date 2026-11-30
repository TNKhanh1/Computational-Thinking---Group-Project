# Attachment Reading & Task Decomposition Pipeline (`.pdf`, `.md`, `.txt`)

> **Branch:** `v1.0-alpha-plan/read-attachments`  
> **Scope:** Task 2 — Zero-cost, low-latency document attachment extraction and structured subtask decomposition across `.pdf`, `.md`, and `.txt`, with interactive Student Checklist approval before scheduling.  
> **Excluded:** `v1.0-alpha-plan/summary.md` MUST NEVER be committed or pushed.

---

## 1. Design Goals & Architectural Invariants

1. **Zero Extra Paid Cost (`$0.00`):**
   - Local extraction uses built-in UTF-8/UTF-16/Latin-1 text/Markdown decoders + lazy-imported open-source `pypdf` (plus pure stdlib PDF stream fallback).
   - Structured semantic decomposition uses **at most 1 free-tier Gemini Flash call** (through `GeminiRateGuard`) with an automatic **instant `$0` offline rule/structural fallback**.
2. **INV-5 Memory & Startup Protection:**
   - `pypdf` and `google.genai` remain **strictly lazy-imported inside function scope**, keeping module import heap delta near `0 KB` and solver memory untouched (`INV-1` zero changes to `smartschedule/core/solvers/*`).
3. **Zero Silent Failures on Scanned Image PDFs:**
   - Digital PDFs with `page_count >= 1` and `< 5` selectable words trigger an explicit `SCANNED_IMAGE_PDF` diagnostic in `< 30 ms` rather than producing empty tasks, while corrupt binary blobs safely degrade (`EMPTY_OR_UNREADABLE`).

---

## 2. Five-Stage Pipeline Architecture

1. **Stage 1 — Dual UI Entry & Size Validation (`<= 20 MB`):**
   - **Quick Add Modal (`quick-add-task.js`):** Clean upload button (`#btnQuickUploadDoc`) for `.pdf`/`.md`/`.txt`.
   - **Chat Composer (`chat-assistant.js`):** Attach via `📎` / drag-and-drop and click `Gửi` even without extra prompt text.
2. **Stage 2 — Local Text Extraction & Boilerplate Compression (`< 60 ms`):**
   - `extract_attachment_text_with_meta(filename, raw_bytes_or_text)` handles UTF-8 BOM / UTF-16 / Latin-1 text, PDF data-URIs, lazy `pypdf`, and stdlib `FlateDecode` fallback, returning `{ text, page_count, is_scanned_pdf, warning_vi }`.
   - `compress_document_for_decomposition(text, max_chars=6000)` strips academic integrity, plagiarism, late-submission rules, and reference lists, retaining headings, bullets, checklists, weights/points, and time cues.
3. **Stage 3 — Structural & Dual-Mode Subtask Decomposer (`decompose_attachment_to_tasks`):**
   - Keeps numbered milestones (`Part 1`, `Bài 2`, `Step 1`), adds **Priority 2 Markdown heading fallback** (`## Setup`, `## Core Engine`, `## Unit Tests`), and **Priority 3 checkbox/bullet fallback** (`- [ ] ...` while skipping already checked `- [x] ...`).
   - Extracts explicit deadline hints (`extract_document_deadline_hint`).
   - Checks a **32-entry SHA-256 LRU cache** (`0 ms` cache hits) before attempting 1 free Gemini Flash call (`LLMDocDecompositionPayload`), falling back cleanly to `offline_heuristic`.
4. **Stage 4 — Human-in-the-Loop Student Review Card (`5-second approval`):**
   - Both Chat (`_renderAttachmentPlanCard`) and Quick Add (`quickTaskAiPanel`) render editable subtasks (`checkbox`, `duration_min` in `15m` multiples, `Nhẹ`/`Vừa`/`Sâu`, `Sau #k`, and detected deadline picker) before mutating the calendar.
5. **Stage 5 — Topological DAG Commit & Schedule (`POST /api/attachments/commit-subtasks`):**
   - Chains checked `depends_on_prev` items into `depends_on` DAG edges, auto-expands `horizon_days` to `14` if deadline lands in week 2, runs `ScheduleController.solve_schedule` (with `HYBRID_ALNS` escalation when needed), persists workspace, and registers a 1-click Undo snapshot.
