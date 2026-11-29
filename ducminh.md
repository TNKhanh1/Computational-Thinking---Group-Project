# Tổng Hợp Thay Đổi & Cải Tiến SmartSchedule (`ducminh.md`)

- **Nhánh Git:** `minhfinal` (dựa trên commit `84d4a1a` — `fix team plan`)
- **Phạm vi thay đổi:** **28 file chỉnh sửa** (`+2989 / -211` dòng) và **14 file thêm mới**
- **Nguyên tắc kiến trúc được đảm bảo:** Giữ nguyên toàn bộ `smartschedule/core/solvers/*` và `v1.0-alpha-plan/Testing_System/*`; không phá vỡ các DOM ID và contract kiểm thử hiện có.

---

## 1. Chi tiết các hạng mục đã hoàn thành

### 1.1. Khởi tạo Real-Time mặc định, Onboarding & Cô lập Developer Mode
- Chuyển lịch mặc định sang **thời gian thực (Real-Time)** theo tuần hiện tại thay vì nạp cứng dữ liệu mẫu (`isDevSample`).
- Thêm modal Onboarding 30 giây giúp người dùng bắt đầu nhanh tuần trống theo giờ thực hoặc chuyển sang bộ test mẫu khi bật Developer Mode.
- Thêm vạch thời gian thực & cơ chế cô lập dữ liệu mẫu (`#btnResetRealWeek`, `dev-mode-only` trên `#btnResetState`) để người dùng thật không bị lẫn dữ liệu benchmark.
- **File chính:** `smartschedule/ui/js/utils.js`, `smartschedule/ui/js/onboarding.js`, `smartschedule/ui/css/onboarding.css`, `smartschedule/ui/index.html`, `smartschedule/ui/js/state.js`, `smartschedule/ui/app.js`.

### 1.2. Chat AI LLM-First với Gemini 3.x, Xác thực API Key & Fallback Offline
- Xây dựng bộ lập kế hoạch hội thoại `ChatBrainPlan` (structured JSON) kèm ngữ cảnh thời gian thực, tra cứu lịch 14 ngày, các việc đang xếp, sự kiện cố định, **việc chưa xếp được (unplaced tasks)** và 8 lượt hội thoại gần nhất trong `smartschedule/nlp/chat_brain.py`.
- Xây dựng bộ thực thi xác định (`brain_executor.py`) hỗ trợ đầy đủ 9 nhóm hành động (`ADD_TASKS`, `ADD_FIXED_EVENT`, `UPDATE_TASK`, `DELETE_ITEM`, `COMPLETE_TASK`, `REPORT_DISRUPTION`, `UPDATE_PROFILE`, `QUERY_OR_CHAT`, `ASK_CLARIFICATION`), bao gồm tự động nới `deadline_time` cho task đặt giờ cố định khi tăng thời lượng.
- Cập nhật hỗ trợ dòng model **Gemini 3.x** (`gemini-3.5-flash` mặc định, cùng khả năng xác thực trực tiếp khóa AI Studio qua `verify_gemini_api_key` và phân loại lỗi rõ ràng qua `_classify_gemini_error`).
- Bổ sung endpoint `GET /api/chat/status` và `POST /api/chat/config` trong `smartschedule/api/app.py` để lưu/kiểm tra `GEMINI_API_KEY` trực tiếp từ giao diện cài đặt, đồng thời giữ fallback offline tự nhiên (`free_context_engine.py`, `profile_habit_chat.py`, `doc_attachment_parser.py`).

### 1.3. Xử lý thời gian quá khứ, chống deadlock giả & gỡ kẹt 1 chạm trong Chat
- Chặn đặt lịch hoặc điều chỉnh hạn chót về thời điểm **đã qua trong quá khứ** ngay tại parser/handler (`_build_past_time_clarification`, phân biệt rõ `PAST_TIME` và `DEADLOCK` trong `edge_cases.py`, chặn form quá hạn trong `input-drawer.js`).
- Sửa thứ tự thông báo khi lịch bị kẹt/thiếu slot: luôn ưu tiên cảnh báo xung đột/kẹt lịch trước (`reply_vi`) thay vì báo "đã thêm hoàn tất" gây hiểu nhầm.
- Sửa cơ chế **gỡ kẹt (Overload Option) 1 chạm** ngay trong khung chat (`handleApplyChatOverloadOption` trong `smartschedule/ui/app.js` & `chat-assistant.js`):
  - Bấm chọn phương án → áp dụng ngay, giải lại lịch, chuyển thẻ cảnh báo cũ sang trạng thái xanh **`✅ Đã xử lý gỡ kẹt — Đã áp dụng: ...`** (tránh bấm lại gây lỗi) và gửi tin nhắn xác nhận kết quả vào luồng chat.

### 1.4. Quản lý việc chưa xếp được (Unplaced Tasks) & Hoàn tác 1 chạm (Undo)
- Hiển thị rõ các công việc chưa xếp được lên lịch dưới dạng chip trên Lịch (`render-calendar.js`) và mục **`⚠️ Việc chưa xếp được lên lịch`** (`#listUnplacedSection`) trong Danh Sách Việc (`render-list.js`) kèm nút **`✏️ Sửa`** và **`🗑️ Xóa`** trực tiếp.
- Xây dựng bộ nhớ hoàn tác `undo-history.js` (`pushUndoSnapshot`, `popUndoSnapshot`, tối đa 10 bước) tích hợp nút **`↩ Hoàn tác`** trên thông báo Toast cho thao tác xóa, dời lịch, hoàn thành, đổi thời lượng và gỡ kẹt.

### 1.5. Thiết kế lại Hộp thoại Chi tiết Task (`#blockModal`) & Gợi ý 3 khung giờ dời lịch
- **Backend (`ScheduleController.suggest_block_moves` trong `smartschedule/core/controller.py` & `POST /api/blocks/suggest-moves` trong `smartschedule/api/app.py`):**
  - Quét `TimeGridManager` trên horizon tối đa 14 ngày (tôn trọng giờ ngủ, sự kiện cố định, các block khác và mốc hiện tại `now_slot`) để đề xuất **tối đa 3 khung giờ trống hợp lệ** (`⚡ Sớm nhất`, `🧠 Hợp năng lượng nhất`, `📅 Sang ngày khác` / `🕒 Khung giờ khác`), tự đánh dấu `extends_deadline` / `needs_horizon_14` nếu cuối tuần hiện tại đã hết chỗ.
- **Frontend (`modals.js`, `api.js`, `shell.css`, `app.js`):**
  - Rút gọn giao diện mặc định khi bấm vào task: chỉ hiển thị tiêu đề + các badge mô tả ngắn gọn và **4 nút hành động chính**:
    1. **`✅ Đã hoàn thành`** (`#btnQuickCompleteBlock`): bấm 1 lần để xác nhận xong ngay theo thời lượng phiên.
    2. **`⏳ Chưa hoàn thành`** (`#btnToggleIncompletePanel`): mở bảng chọn **2 hướng**:
       - *1. Kéo dài thêm giờ:* chip nhanh `+15p`, `+30p`, `+60p` hoặc nhập số phút phát sinh.
       - *2. Dời sang khung giờ khác:* tự tải **3 đề xuất từ thuật toán** + bộ chọn **Ngày & Giờ thủ công** (`#inpMoveCustomDay`, `#inpMoveCustomTime`, `#btnApplyCustomMove`), kiểm tra qua `/api/validate-move` và hỗ trợ Hoàn tác.
    3. **`📌 Ghim`** / **`Bỏ ghim`** (`#btnModalTogglePin`).
    4. **`🗑️ Xóa task`** (`#btnModalDeleteTask`).
  - Ẩn các phần chi tiết dài (*"Vì sao ứng dụng chọn khung giờ này?"*, *"Nhập số phút thực tế"*, *"Đổi tổng thời lượng"*) vào khối thu gọn mặc định `<details id="blockModalDetails">` (giữ nguyên toàn bộ ID hợp đồng `inpSetTaskDuration`, `btnSetTaskDuration`, `_humanizeBlockReason`, `btnModalDeleteTask`, không có `secFocusTimer`).

### 1.6. Cải thiện UI/UX Khung Chat & Tab Danh sách việc
- **Cố định thanh nhập Chat & sửa lỗi cuộn Copilot (`smartschedule/ui/css/chat.css`):**
  - Khóa chiều cao khung chat theo viewport (`100dvh`) và cố định `.chat-composer-wrap` ở đáy để không phải cuộn hết trang mới thấy ô nhập.
  - Sửa lỗi khung chat ở màn hình Lịch trình (`.calendar-copilot-drawer`) không cuộn lên được bằng cách bỏ `justify-content: flex-end` trên `.chat-scroll-area`, thêm `overscroll-behavior: contain` và `flex-shrink: 0` cho `.chat-messages-stream`.
- **Tối ưu Tab Danh sách việc (`render-list.js`, `shell.css`, `tokens.css`, `state.js`, `app.js`):**
  - Bỏ nút **Hoàn thành** (`data-list-checkin`) khỏi từng dòng task.
  - Sửa lỗi animation/hover bị ngược màu giữa dòng và nút (`.chrono-item.is-clickable`, `.btn:hover`, `.btn-danger:hover`).
  - Cho phép **bấm vào bất kỳ vùng nào trên dòng task** (`data-list-row-inspect`) để mở hộp thoại **Chi tiết**.
  - Lưu lịch sử các việc đã hoàn thành vào **`state.completedHistory`** (đồng bộ SQLite qua `/api/state`, hỗ trợ Undo khi hoàn thành nhầm, ghi nhận cả hoàn thành từ UI lẫn từ Chat `COMPLETE_TASK`) và hiển thị trong bộ lọc **`Quá khứ`** (`#listCompletedSection`), kèm nút xóa từng mục lịch sử (`data-list-del-completed`).

---

## 2. Danh sách file đã thêm mới & chỉnh sửa

### 2.1. Backend, Core & NLP
- **Thêm mới:**
  - `smartschedule/nlp/chat_brain.py`
  - `smartschedule/nlp/free_context_engine.py`
  - `smartschedule/api/chat/brain_executor.py`
  - `smartschedule/api/chat/profile_habit_chat.py`
  - `environments/requirements-nlp-extra.txt`
- **Chỉnh sửa:**
  - `smartschedule/core/controller.py`
  - `smartschedule/api/app.py`
  - `smartschedule/api/chat/handlers.py`
  - `smartschedule/api/chat/edge_cases.py`
  - `smartschedule/api/chat/disruption_chat.py`
  - `smartschedule/api/chat/thinking_stage.py`
  - `smartschedule/main.py`
  - `smartschedule/nlp/context_router.py`
  - `smartschedule/nlp/parser_controller.py`
  - `smartschedule/nlp/clause_condenser.py`
  - `smartschedule/nlp/doc_attachment_parser.py`
  - `environments/.env.example`

### 2.2. Frontend UI (`smartschedule/ui`)
- **Thêm mới:**
  - `smartschedule/ui/js/onboarding.js`
  - `smartschedule/ui/css/onboarding.css`
  - `smartschedule/ui/js/undo-history.js`
- **Chỉnh sửa:**
  - `smartschedule/ui/index.html`
  - `smartschedule/ui/app.js`
  - `smartschedule/ui/js/state.js`
  - `smartschedule/ui/js/api.js`
  - `smartschedule/ui/js/utils.js`
  - `smartschedule/ui/js/modals.js`
  - `smartschedule/ui/js/chat-assistant.js`
  - `smartschedule/ui/js/input-drawer.js`
  - `smartschedule/ui/js/render-calendar.js`
  - `smartschedule/ui/js/render-list.js`
  - `smartschedule/ui/css/app.css`
  - `smartschedule/ui/css/chat.css`
  - `smartschedule/ui/css/shell.css`
  - `smartschedule/ui/css/tokens.css`

### 2.3. Kiểm thử & Tài liệu
- **Thêm mới:**
  - `docs/solo_vibe_execution_plan.md`
  - `tests/logical/test_chat_brain.py`
  - `tests/logical/test_free_context_engine.py`
  - `tests/logical/test_profile_habit_chat.py`
  - `tests/logical/test_slice1_bugfixes.py`
  - `tests/ui/test_v1_alpha_user_journeys.py`
- **Chỉnh sửa:**
  - `tests/architecture/test_system_architecture.py`
  - `tests/ui/test_ui_v3_endpoints.py`

---

## 3. Kết quả kiểm thử đã chạy

1. **Bộ kiểm thử hệ thống tổng hợp (sau khi hoàn tất thiết kế lại `#blockModal` & API `/api/blocks/suggest-moves`):**
   - `.venv\Scripts\python.exe -B tests/clean_runner.py --pass` → **292 Passed | 0 Failed** (Total: 292 Tests).
2. **Bộ kiểm thử chuẩn lõi (`Testing_System`):**
   - `.venv\Scripts\python.exe -B -m pytest -c environments/pyproject.toml v1.0-alpha-plan/Testing_System/tests -q` → **39 passed**.
3. **Bộ kiểm thử UI endpoints & user journeys (sau các chỉnh sửa cuối cho Tab Danh sách việc, hover, scroll Copilot & tab Quá khứ):**
   - `.venv\Scripts\python.exe -B -m pytest -c environments/pyproject.toml tests/ui/test_ui_v3_endpoints.py tests/ui/test_v1_alpha_user_journeys.py -q` → **9 passed**.
4. **Kiểm tra cú pháp JavaScript (`node --check`):**
   - Tất cả các file JS đã chỉnh sửa (`api.js`, `modals.js`, `state.js`, `undo-history.js`, `render-list.js`, `app.js`) đều trả về **exit code `0`**.

---

## 4. Hướng dẫn chạy & lưu ý sử dụng
- Khởi động server bằng Python trong virtualenv `.venv` (để có đầy đủ `google-genai` và các thư viện dự án):
  ```powershell
  .venv\Scripts\python.exe -B -m smartschedule.main --serve
  ```
- Sau khi cập nhật UI/CSS/JS, nhấn **`Ctrl + F5`** trên trình duyệt để nạp bản mới nhất.
- *(Ghi chú về tab Quá khứ)*: Lịch sử hoàn thành bắt đầu được ghi nhận kể từ các lần hoàn thành mới sau khi nạp phiên bản này; các việc đã xóa trước đó không có bản ghi hồi tố.
