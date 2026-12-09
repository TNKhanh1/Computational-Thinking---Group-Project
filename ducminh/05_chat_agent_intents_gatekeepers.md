[← Phần 4: Hệ thống 14 Modal, Workbench & HUD](./04_modals_workbench_hud.md) | [Mục lục (README.md)](./README.md) | [Phần 6: Core Engine, Solvers & Lưu trữ →](./06_core_engine_solvers_storage.md)

# Phần 5: Hệ thống Trợ lý Trò chuyện AI (Chat Agent, Intents & Gatekeepers)

Nguồn chính: toàn bộ 11 file trong `smartschedule/api/chat/`: `brain_executor.py`, `handlers.py`, `schedule_options.py`, `lifecycle_intents.py`, `disruption_chat.py`, `schedule_edit_handler.py`, `profile_habit_chat.py`, `rearrange_intents.py`, `edge_cases.py`, `scope_guard.py`, `thinking_stage.py`.

---

## 1. Kiến trúc Định tuyến Hội thoại 4 Tầng (`handlers.py`)

Mỗi lượt chat đi qua hàm `process_chat_turn` theo đúng thứ tự ưu tiên:
1. **Tiền xử lý 0 lần gọi API**:
   - Nạp trạng thái workspace từ SQLite và `pinned_blocks`.
   - Hủy bản nháp đang hỏi thêm (`hủy`, `thôi`, `bỏ qua`, `cancel`, `làm lại` → `status="CANCELLED"`).
   - **Pre-LLM Scope Guard**: chặn ngay yêu cầu ngoài phạm vi lập lịch (0 API).
   - **Đường ống đính kèm (P14a)**: chặn PDF scan ảnh (`SCANNED_IMAGE_PDF`), tạo thẻ Checklist tách bước tương tác (`DECOMPOSE_ATTACHMENT`), hoặc kiểm tra ước lượng thiếu `< 50%` so với tài liệu (`USER_VS_DOC_UNDERESTIMATE`).
   - **Fast-Path hoàn tất nháp 0 API (`_try_fast_path_draft_completion`)**: khi đang có `pending_draft`, trả lời ngắn (`"45p"`, `"14h-16h"`, `"đến 17h"`, `"mỗi ngày 1 tiếng"`) sẽ hoàn thành ngay không cần gọi LLM.
   - Thông báo hoàn tác hội thoại (`UNDO_NOTICE`) và trả lời nhanh truy vấn tiến độ công việc (`try_handle_task_progress_query`).
2. **Định tuyến ưu tiên thông minh (`_should_prefer_llm_over_regex`)**: câu có dấu `?`, câu phân loại `COMPLEX`, hoặc từ khóa tư vấn/so sánh (`nên`, `tại sao`, `so sánh`, `quá tải`, `tư vấn`) được đẩy qua LLM trước; các lệnh sửa/sắp xếp rõ ràng chạy bộ tất định trước để phản hồi tức thì.
3. **LLM-First Structured Action Planner (`plan_chat_turn_with_llm` → `execute_brain_plan`)**: LLM sinh kế hoạch có cấu trúc `ChatBrainPlan`, sau đó `brain_executor.py` kiểm định cứng mọi ràng buộc và chạy solver Python.
4. **Offline Grounded Fallback**: nếu không có API key hoặc mất mạng/lỗi quota, xử lý tán gẫu cơ bản (`_maybe_offline_smalltalk_reply`) và chuyển sang bộ phân loại 12 ý định tất định hoàn toàn ngoại tuyến.

---

## 2. 13 Hành động Có cấu trúc & Thực thi Gộp Nguyên tử (`brain_executor.py`)

### 2.1 Thực thi gộp & Rollback nguyên tử
- Một câu nói có thể kích hoạt 1 hành động chính + tối đa 2 `additional_actions` (từ tập 8 hành động thay đổi dữ liệu).
- Thứ tự thực thi tất định (`_ACTION_EXEC_ORDER`): `DELETE_ITEM (0) → COMPLETE_TASK (1) → UPDATE_TASK / UPDATE_FIXED_EVENT (2) → ADD_FIXED_EVENT (3) → ADD_TASKS (4) → LINK_DEPENDENCY (5) → UPDATE_PROFILE (6)`.
- **Atomic Rollback**: chạy toàn bộ trên bản sao sâu; bất kỳ bước nào gặp lỗi hoặc cần hỏi thêm (`NEEDS_CLARIFICATION`), toàn bộ thay đổi và danh sách `pending_completion_logs` chưa ghi SQLite đều bị hoàn trả sạch sẽ.

### 2.2 Chi tiết 13 Hành động (`ChatBrainPlan.action`)
1. **`QUERY_OR_CHAT`**: kiểm tra Post-LLM Scope Guard, DEF-5 (chặn khuyên vào giờ bận), DEF-4 (lọc quick chip).
2. **`ASK_CLARIFICATION`**: giữ nguyên ngữ cảnh `pending_draft` (`partial_task` hoặc `partial_fixed_event`), sinh chip thời lượng theo khung ngày (`Mỗi ngày 45 phút / 1 tiếng`, `Tổng cộng 2 / 3 tiếng`) hoặc chip lọc xung đột cho lịch cố định.
3. **`REPORT_DISRUPTION`**: kiểm tra đủ `day_of_week + start_time + end_time`; tự mở rộng 14 ngày cho `Next *` và chuyển cho `disruption_chat.py`.
4. **`ADAPT_NEXT_WEEK`**: nạp lịch sử workspace và chuyển cho `handle_adapt_next_week`.
5. **`DELETE_ITEM`**: hỗ trợ 4 chế độ `target_type` (`ALL_TASKS`, `FIXED_EVENT`, `HABIT`, `TASK` — gồm xóa 1 ID, nhiều ID, **xóa theo nhóm/số nhiều** như `"các bài Toán"`, và khớp mờ SHA-256); tự dọn `depends_on` mồ côi.
6. **`COMPLETE_TASK`**: khớp bằng ID hoặc SHA-256 (`>= 0.50`), ghi `actual_min` vào log M7 (chỉ flush sau khi commit toàn bộ compound action), xóa pin và gỡ phụ thuộc cho việc phía sau.
7. **`UPDATE_TASK`**: có màng lọc Anti-Hijack không cướp nhầm câu thêm việc mới; hỗ trợ đổi tên, thời lượng, deadline, khung ngày tương đối (`max_days_span`), định mức ngày (`target_chunk_count`), khóa giờ cụ thể (DEF-1/DEF-2) hoặc `clear_time_lock`, `start_after`, ưu tiên, tải nhận thức, chia/không chia phiên, buổi ưu tiên, né buổi/ngày (`avoid_windows`/`avoid_days`) hoặc xóa ngày tránh, và kiểm tra H4 (`start_after < deadline`).
8. **`UPDATE_FIXED_EVENT`**: khớp qua ID, tên (ưu tiên `FE_CHAT_*`) hoặc 2 lượt chat gần nhất; sửa tên, thứ, giờ/thời lượng, loại; kiểm DEF-2 bằng cách tạm gỡ chính sự kiện đó để tránh tự đụng chính mình.
9. **`ADD_FIXED_EVENT`**: hỗ trợ thêm đơn lẻ hoặc hàng loạt; **DEF-1 Recurring Guard** chặn LLM tự đoán giờ kết thúc khi user chỉ nói giờ bắt đầu; kiểm DEF-2 và hoãn riêng từng mục trùng trong lô (`CONFLICT_DEFERRED`).
10. **`ADD_TASKS`**:
    - **DEF-6 Anti-Echo**: chuyển hướng sang sửa lịch nếu là câu chỉnh sửa, hoặc cập nhật `avoid_days` nếu là câu phủ định thói quen/việc sẵn có (`"không tập gym thứ 5"`).
    - **Khôi phục mệnh đề bị LLM sót (`_extract_missing_batch_specs`)**, xử lý `"tuần này"` (`allow_wrap_past=False`), bỏ qua mục quá hạn trong lô mà không làm hỏng mục hợp lệ, kiểm tra khung giờ qua đêm (`23:00–01:00`) với giờ ngủ H2.
    - Hỗ trợ chia nhiều ngày, định mức ngày, tách việc định lượng không đính kèm (`"5 đề, mỗi đề 75p"`), tách việc từ 1–N tài liệu (P14a), tự suy luận chuỗi DAG `depends_on` tuần tự khi có từ khóa thứ tự (`rồi mới`, `theo thứ tự`) + kiểm tra vòng lặp, và hoãn riêng mục xung đột giờ cố định trong lô.
11. **`REARRANGE_TASKS`**: gọi `apply_task_ordering_transform` theo 7 chế độ sắp xếp.
12. **`LINK_DEPENDENCY`**: nối `prerequisite → dependent` kèm kiểm tra vòng lặp DFS (`CIRCULAR_DEPENDENCY`).
13. **`UPDATE_PROFILE`**: cưỡng chế ngủ `≥ 360 phút` (6h/đêm), cập nhật `focus_preference` hoặc từng mức năng lượng 4 buổi (`1..3`), `estimate_habit`, `default_work_rhythm`, `pacing_style`, `recovery_style`; xóa hoặc thêm/cập nhật `PersonalHabit` (tự động nâng cấp thành `FixedEvent` nếu câu nói gắn kèm khung giờ đồng hồ cụ thể).

---

## 3. Các Bộ xử lý Ý định Chuyên biệt

### 3.1 Sửa lịch hội thoại & Chống lặp (`schedule_edit_handler.py`)
- **Phát hiện thông minh & Anti-Hijack**: phân biệt lời phàn nàn, dời buổi, cấm ngày (có che từ đồng âm tiếng Việt như `"đúng"` vs `"đừng"`, `"thứ tự"` vs `"Thứ Tư"`), với câu tạo môn mới hoàn toàn.
- **6 tầng tìm việc mục tiêu (`resolve_modification_targets`)**: `TRACE_MATCH` (SHA-256) → `BLOCK_DAY_MATCH` (theo ngày đang xếp) → `PENDING_PROPOSAL` → `ALL_SCOPE` (*tất cả*) → `LAST_TASK` → `SOLE_TASK`.
- **10 phép chỉnh sửa**: co/giãn khung ngày tương đối, dời hạn, cấm ngày & bỏ cấm ngày, dời từ ngày cũ sang ngày/buổi mới, chỉnh định mức ngày/tổng thời lượng, ép khung giờ mới (hoặc 1 mốc giờ bắt đầu + thời lượng), kiểm tra quá khứ, chỉnh `avoid_windows`/`preferred_window`, cập nhật tiêu chí ẩn, và bỏ ghim để giải lại.

### 3.2 Sắp xếp lại & Chuỗi DAG (`rearrange_intents.py`)
- **7 chế độ**: `DIFFICULTY_ASC` (Dễ→Khó), `DIFFICULTY_DESC` (Khó→Dễ), `DIFFICULTY_PARETO` (sinh 3 phương án tương phản), `PRIORITY_DESC`, `DURATION_ASC`, `DURATION_DESC`, `ALTERNATIVE_SLOTS` (gợi ý xếp kiểu khác).
- Khi chỉ có 1 việc duy nhất mà yêu cầu xếp theo độ khó → **tự tách thành 3 phần** (*Phần 1: Ôn nền tảng Dễ L1 → Phần 2: Luyện bài tập Vừa L2 → Phần 3: Giải đề nâng cao Khó L3*). Tự nối chuỗi `depends_on` kiểm tra vòng lặp.

### 3.3 Xử lý Sự cố Đột xuất giữa tuần (`disruption_chat.py`, Pattern P8)
- Nhận diện biến cố khẩn cấp / chặn giờ bận (an toàn không loại nhầm tên riêng `"Huy"`, hỗ trợ `"ngay bây giờ"` neo vào `profile.now` làm tròn 15p, hỗ trợ giờ bắt đầu + thời lượng).
- **Bảo vệ ô Highlight (`Pin Guard`)**: nếu sự cố đụng vào khối đang `PINNED`, dừng lại hỏi xác nhận 2 chip (`🔓 Bỏ Highlight & vẫn chặn giờ bận` / `❌ Giữ nguyên lịch cũ`) trước khi bỏ ghim.
- **Thác cứu hộ 3 tầng** cho các khối bị đẩy: (1) `LOCAL_INSERTION` giữ nguyên các khối không va chạm (`≥ 90%` ổn định) → (2) Sắp xếp lại toàn bộ khối không ghim → (3) Nới khóa giờ chặt của khối bị đẩy rồi nới hạn nếu vẫn kẹt.
- Lưu lịch sử gián đoạn (50 mục gần nhất) vào `disruption_logs` để P13 phát hiện vùng gián đoạn mạn tính, và kiểm tra công thái học sau khi dời.

### 3.4 Vòng đời Công việc, Hồ sơ, DAG & Đính kèm (`lifecycle_intents.py`, `profile_habit_chat.py`)
- **Xóa / Hoàn thành / Hỏi lịch & Tiến độ**: hỗ trợ xóa nhóm số nhiều, hỏi lịch ngày/tuần (gộp khối học + lịch cố định + deadline), hỏi tiến độ việc chưa xong/đã xong kèm nút mở Task Tracker.
- **Thích ứng tuần sau (`ADAPT_NEXT_WEEK`, LoA-4)**: tổng hợp `completion_logs`, `completedHistory` và `disruption_logs`; hiển thị bảng xem trước mức `α` mới & thay đổi thói quen kèm 2 chip `✅ Áp dụng` / `✋ Giữ nguyên`.
- **Chat Hồ sơ & Thói quen (`profile_habit_chat.py`)**: cập nhật giờ ngủ (`≥ 6h`), chronotype, thói quen ước lượng, nhịp phiên, pacing, recovery, và thêm/xóa thói quen lặp tuần.
- **Đính kèm P14a**: gộp tới 14 cột mốc cho lô nhiều file, đối chiếu ước lượng `< 50%` (`USER_VS_DOC_UNDERESTIMATE`), bung 1 task tổng thành nhiều task tương ứng từng file.

### 3.5 Đóng gói Giải pháp & Phân tích Edge Cases (`handlers.py`, `edge_cases.py`)
- **Xếp đặt khe giờ ép buộc & Gỡ khóa 2 tầng (`_finalize_solve_and_package`)**: tạm ghim khung giờ người dùng ép cứng; nếu đẩy các khối linh hoạt khác thành chưa xếp, tự nới khóa giờ chặt (tầng 1) hoặc nới hạn (tầng 2) rồi giải lại; bỏ ghim tạm sau khi hoàn tất.
- **Phân tích Edge Cases (`analyze_schedule_edge_cases`)**: nhận diện `DEADLOCK` (kèm tối đa 4 nút phương án quá tải `O1–O4`) và `PAST_TIME` (đề xuất dời sang ngày mai hoặc xóa).
- **Tính thời gian còn lại + Buffer (`compute_remaining_and_habit_buffer`)**: dùng trong `ADJUST_DEADLINE`, lấy thời gian còn lại trừ đi phần đã làm kết hợp EWMA M7 (kẹp `α ∈ [1.10, 1.60]`).

---

## 4. Công cụ Đề xuất 1–3 Phương án, Smart Triage & Bàn Thủ Công (`schedule_options.py`)

- **3 Chế độ vận hành (`intercept_chat_turn_for_options`)**:
  1. Bỏ qua trực tiếp (`_IMMEDIATE_EXEC_INTENTS`): xóa, xong, hỏi lịch, thích ứng tuần, thêm lịch cố định đơn lẻ, sửa hồ sơ thuần túy, sự cố (trừ khi bật xem trước xung đột).
  2. `propose_options=True`: luôn đưa **1–3 phương án** (`PROPOSED_OPTIONS`) chưa ghi vào lịch thật; nếu người dùng chuyển sang việc khác sẽ tự hủy bản nháp phương án cũ.
  3. `propose_options="SMART"` (**Smart Triage**): tự áp dụng ngay (`AUTO_APPLIED`) kèm snapshot hoàn tác 1 chạm khi người dùng ép giờ cụ thể (`_has_forced_clock_slot`) và không làm rơi việc nào (`unplaced == 0`).
- **Chiến lược sinh 1–3 phương án (`< 80ms`, 0 lần gọi LLM)**:
  - Chế độ đặc biệt `DIFFICULTY_PARETO`: sinh 3 phương án (Dễ→Khó, Khó→Dễ, Bio-Sync).
  - Chiến lược chuẩn: `PRIMARY` (tối ưu nhất) → `SPLIT_PACED` (chia nhỏ phiên) → `ALTERNATE_1` (đổi buổi khác) → `MULTI_TASK_SESSIONS` (tách việc `≥ 150p` thành `2–6` buổi độc lập) → `ALTERNATE_2` (giãn nửa sau tuần) → **Ma trận dự phòng 11 biến thể** đổi buổi, pacing, solver (`EDF`/`LST`/`WSPT`/`SCORED_GREEDY`/`HYBRID_ALNS`) và kích thước chunk.
  - Khử trùng lặp bằng `slot_signature` + mặt nạ `ADVISORY_BUFFER`, loại bỏ phương án kém hơn, giữ mọi khối mới thêm của AI ở trạng thái **không Highlight**, hỗ trợ `excluded_signatures` để sinh mới không lặp lại.
- **Bàn Thủ công phía Backend**: kiểm tra va chạm cứng trả về `collided_target` để UI nháy đỏ đúng phần tử; **thác cứu hộ 4 tầng** cho khối không khóa bị đẩy (trong tuần → giải toàn cục khối không khóa → tuần sau không tách → tuần sau có tách → tràn sang khay phải); cùng **7 lệnh Mini-Chat trực tiếp** (`SPLIT`, `MERGE`, `RESIZE`, `UNHIGHLIGHT/HIGHLIGHT`, `RETURN_TO_TRAY`, `PLACE_AT_SLOT`, `AUTO_PLACE_TRAY`).

---

## 5. Các Lớp Phòng vệ & Gatekeepers (`DEF-1..DEF-6`, `scope_guard.py`, `thinking_stage.py`)

- **Scope Guard 2 tầng (`scope_guard.py`)**:
  - Chặn trước LLM (0 API) và kiểm tra lại câu trả lời của LLM đối với 4 nhóm ngoài phạm vi: Giải toán/phương trình/LaTeX (`$...$`, `\frac`, `x^2`), Viết/debug code (`def`, `console.log`, SQL), Dịch thuật/viết văn/thơ, và Kiến thức chung/giá vàng/chứng khoán/bóng đá/thời tiết.
  - Bảo vệ từ đồng âm tiếng Việt không chặn nhầm: `lịch(?! sử)`, `xếp(?! mảng/danh sách/dãy số)`, `tiếng(?! anh/việt/...)`, `ngủ(?! pháp/văn)`.
- **DEF-1 (Anti-Hallucinated Clock)**: tước bỏ mọi mốc giờ đồng hồ LLM tự bịa khi prompt không hề có giờ; chặn bịa giờ kết thúc cho lịch lặp.
- **DEF-2 (Definition Overlap & Tier-2 Probe)**: kiểm tra khung giờ ép với `SLEEP`, `FIXED_EVENT`, `PINNED`, `WAKE_BUFFER`; tự chạy thử đẩy khối không khóa trước khi báo trùng; đề xuất tối đa 3 chip giờ trống xác thực + chip dời bữa ăn.
- **DEF-3 (Anti-Hallucinated Reply Timestamps)**: đối chiếu mọi giờ trong câu trả lời LLM với giờ thật từ solver cho đơn việc, tự thay thế nếu LLM nói sai giờ.
- **DEF-4 (Quick-Chip Sanitizer)**: lọc bỏ mọi chip rơi vào quá khứ hoặc giờ bận/ngủ và bù từ lưới trống thật.
- **DEF-5 (Advisory Time Guard)**: quét các câu khuyên xếp lịch trong câu trả lời tư vấn (bỏ qua câu tường thuật lịch sẵn có) để chặn gợi ý giờ đang bận.
- **DEF-6 (Anti-Echo)**: chống nhân đôi khi người dùng đang chỉnh sửa hoặc phủ định thói quen/việc sẵn có.
- **Thinking Stage (`thinking_stage.py`)**: sinh tóm tắt 3 bước suy luận và ánh xạ tường minh 7 mẫu hành vi (**P1, P2, P3, P8, P10, P11, P12b**) sang công thức logic tất định cho Developer Mode.

---

[← Phần 4: Hệ thống 14 Modal, Workbench & HUD](./04_modals_workbench_hud.md) | [Mục lục (README.md)](./README.md) | [Phần 6: Core Engine, Solvers & Lưu trữ →](./06_core_engine_solvers_storage.md)
