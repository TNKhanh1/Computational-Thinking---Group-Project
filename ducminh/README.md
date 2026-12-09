Đây là folder của Đức Minh 

# Tài liệu Kiểm kê Toàn bộ Tính năng — SmartSchedule (`smartschedule/`)

Bộ tài liệu này tổng hợp đầy đủ **100% tính năng** của ứng dụng **SmartSchedule** (bao quát toàn bộ mã nguồn thuộc 5 tầng kiến trúc: Giao diện Web `ui/`, Trợ lý Hội thoại `api/chat/`, Backend FastAPI & Dịch vụ `api/`, Động cơ Xếp lịch & Thuật toán `core/`, và Đường ống NLP/LLM `nlp/`).

## Kiến trúc tổng quan (`smartschedule/`)

| Tầng (Layer) | Thư mục chính | Vai trò cốt lõi |
|---|---|---|
| **Presentation / UI** | `smartschedule/ui/` | Shell ứng dụng, 7 view panel (Chat, Lịch, Danh sách, Nhịp sinh học + 3 view Dev), 14 modal, Bàn thủ công 2/3+1/3, Live Focus HUD, 3 theme |
| **Chat Agent & Gatekeepers** | `smartschedule/api/chat/` | Định tuyến hội thoại 4 tầng, 13 hành động `ChatBrainPlan` + rollback nguyên tử, sinh 1–3 phương án, Smart Triage, DEF-1..DEF-6, Scope Guard |
| **API, Auth & Telemetry** | `smartschedule/api/` | 56 đường dẫn HTTP FastAPI, HS256 JWT đa người dùng, Kiểm định sức khỏe v2.1 (`G1/G2`, `P1–P4`, `ICEE`), Showcase 7 đề, Cố vấn nhịp sinh học |
| **Core Engine & Solvers** | `smartschedule/core/` | Lưới 15 phút (672/1344 slot), ràng buộc cứng `H1–H5` & `H2B`, 6 thuật toán (`EDF`, `WSPT`, `LST`, `SCORED_GREEDY`, `BACKTRACK`, `HYBRID_ALNS`), Sửa lịch cục bộ, Hiệu chuẩn M7, P13 Cross-week, Simulator |
| **NLP, LLM & Hybrid Pipeline** | `smartschedule/nlp/` | Gemini / Vertex / DeepSeek / OpenAI-compat + Offline fallback, Rate Guard & Circuit Breaker, Đọc `.pdf`/`.md`/`.txt`, Chuẩn hóa thời gian, Đường ống lai 6 giai đoạn & Dịch CPU VI→EN |

---

## Mục lục chi tiết (8 Phần)

| Phần | Tài liệu | Nội dung chính |
|---|---|---|
| **Phần 1** | [01_ui_shell_navigation_themes.md](./01_ui_shell_navigation_themes.md) | Giao diện chung (App Shell), Thanh tiến độ ngày, Topbar & Popovers, Sidebar trái, Thẻ quy tắc `?`, 3 Theme, Hiệu ứng, Phím tắt, Trợ năng, Responsive, Undo 10 bước, Đồng hồ thực 15s, Toast & SQLite/`localStorage` |
| **Phần 2** | [02_ui_tabs_views.md](./02_ui_tabs_views.md) | Chi tiết 7 màn hình/tab chính: Trợ lý Chat + Copilot, Lịch Trình Tuần (1/3/5/7 ngày, kéo-thả snap 15p), Danh Sách Việc (3 sub-tab), Nhịp Sinh Học (Sóng 24h SVG), cùng 3 tab Dev (Trọng số, Benchmark 6 thuật toán, Showcase 7 bộ test) |
| **Phần 3** | [03_dev_panel_focus_calibration.md](./03_dev_panel_focus_calibration.md) | Bảng Dev thu gọn (`#devSidePanel`), Bộ chuyển 6 thuật toán `0ms`, Nạp Test Suite (Presets/Regimes R1–R6/Fuzz v2/T01–T10), Telemetry & 4 Trụ cột v2.1, Focus Timer Pomodoro → M7, Hiệu chuẩn EWMA `α`, Nhắc giờ Desktop |
| **Phần 4** | [04_modals_workbench_hud.md](./04_modals_workbench_hud.md) | Toàn bộ 14 Modal & HUD: Thêm việc nhanh 3 trường + AI, Thiết lập 3 tab, Chi tiết phiên học, Xem trước phương án, Bàn xếp lịch thủ công 2/3+1/3 & Mini-Chat, Đóng băng & Cứu hộ việc quá giờ, Cảm nhận tuần Chủ Nhật, Quiz Spotlight, Task Tracker, Live Focus Bar, Báo sự cố, Gỡ quá tải, Onboarding 30s, Xóa tất cả |
| **Phần 5** | [05_chat_agent_intents_gatekeepers.md](./05_chat_agent_intents_gatekeepers.md) | Kiến trúc định tuyến 4 tầng, 13 hành động có cấu trúc & Thực thi gộp nguyên tử, Sửa lịch hội thoại (6 tầng + Anti-Hijack), SHA-256 `MODIFY_HIDDEN`, `ADJUST_DEADLINE`, 7 chế độ `REARRANGE_TASKS`, Sự cố P8, Hồ sơ M3, DAG P10, Đính kèm P14a, 1–3 Phương án & Smart Triage, Edge-cases, Scope Guard & DEF-1..DEF-6 |
| **Phần 6** | [06_core_engine_solvers_storage.md](./06_core_engine_solvers_storage.md) | 15 Data Models, Config, Tiện ích múi giờ `UTC+7`, Lưới 15 phút `TimeGridManager`, `ScheduleController`, 6 Thuật toán tối ưu & Động cơ Công thái học (15 tiêu chí + 27-tuple Lex), `LocalRepairEngine`, Buffer & EWMA M7, O1–O4 Triage, P13 Cross-week, Student Simulator, Metrics/SHA-256, SQLite, Export & Import `.ics` |
| **Phần 7** | [07_nlp_llm_attachments_hybrid.md](./07_nlp_llm_attachments_hybrid.md) | Đa nhà cung cấp LLM & Khám phá model 0-token, Thinking thích ứng, `GeminiRateGuard` & Circuit Breaker, Trình đọc tài liệu 3 tầng PDF, Phân loại 12 ý định, Cô đọng mệnh đề, Chuẩn hóa thời gian tương đối, Gợi ý 3 phương án theo slot trống, Đường ống lai 6 giai đoạn & Cầu dịch CPU CTranslate2 VI→EN |
| **Phần 8** | [08_backend_api_auth_health_cli.md](./08_backend_api_auth_health_cli.md) | Toàn bộ 56 HTTP routes FastAPI, Dual-schema payload, CORS & Static no-cache, Dịch vụ V3 & Biorhythm Advisor, Xác thực HS256 JWT & cô lập đa người dùng, Health v2.1, Showcase 12 tầng từ điển, và 3 chế độ + 11 cờ dòng lệnh CLI |
| **Kịch bản Demo** | [demo_user_flow.md](./demo_user_flow.md) | Hướng dẫn chuẩn bị & kịch bản demo 12 Chặng (36 Cases) theo đúng User Flow (tắt Developer Mode) quét qua 100% tính năng người dùng |