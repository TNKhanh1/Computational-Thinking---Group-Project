# Tổng kết sửa lỗi & cải tiến UI + AI Understanding (Phiên kiểm thử Calendar, Toast, Workbench & Chat AI)

**Ngày ghi nhận:** 2026-12-01  
**Phạm vi:** Giao diện lịch (Calendar), thông báo pop-up (Toast), modal chi tiết khung giờ (Block Inspector), Bàn xếp lịch thủ công (Manual Workbench), và nâng cấp AI Understanding / Executor / Solver trên branch `understanding-improvement` (commits `c8e2a2a`, `2fec7c7`, `cceb3b1`, `970050c`).

---

## Phần 1: Các thay đổi & lỗi đã khắc phục

### 1.1. Thay đổi / Bug về mặt UI

1. **Nhãn trạng thái (`Mới thêm`, `Đã dời`, `Ghim`, `Đang làm`, `Chưa xác nhận`, `Xong`) che mất tên công việc trên ô lịch**
   - **Lỗi phát hiện:** Các nhãn chip được đặt cùng hàng tiêu đề `.cal-ev-top` với tên task và nút ghim khiến ở cột hẹp hoặc ô thời lượng ngắn, tên công việc bị ép còn vài ký tự (ví dụ chỉ thấy `Gh...`) hoặc bị mất hẳn. Ngoài ra selector `.cal-block.is-compact-15m` không khớp với class thực tế `.cal-event.task-block.is-compact-15m`.
   - **Cách sửa:**
     - [smartschedule/ui/js/render-calendar.js](../../../smartschedule/ui/js/render-calendar.js): Giữ `.cal-ev-top` chỉ hiển thị `.cal-ev-title` (chừa `padding-right: 22px` khi có nút ghim `.has-pin-btn`). Đưa nhóm nhãn xuống cuối ô trong `.cal-ev-tags` và chỉ hiển thị khi ô đủ dài (`visibleMin >= 75` và `height >= 68`, hoặc `visibleMin >= 90` và `height >= 84` nếu đang bật dòng thông số dev). Vẫn giữ thông tin trạng thái trong thuộc tính `title` (tooltip khi rê chuột).
     - [smartschedule/ui/css/calendar.css](../../../smartschedule/ui/css/calendar.css): Thêm `.cal-ev-tags` (`margin-top: auto`, `flex-wrap: wrap`, `overflow: hidden`, `.is-single-row`), `.is-short-block`, và sửa selector `.cal-event.task-block.is-compact-15m`.
     - [smartschedule/ui/js/chat-options-workbench.js](../../../smartschedule/ui/js/chat-options-workbench.js): Trong modal xem trước phương án (`_buildCompactGridHtml`), đưa nhãn `Mới` xuống đáy ô và chỉ hiện khi `height >= 52`.

2. **Task ở các ngày trước bị kẹt / đè lên cột khung giờ khi kéo thanh cuộn ngang sang phải**
   - **Lỗi phát hiện:** `.cal-time-col` (`z-index: 5`) và `.cal-corner` (`z-index: 6`) nằm cùng stacking context với các phần tử con trong `.cal-day-col` (chưa có `z-index` riêng), nên các khối task (`z-index: 10`, `:hover` `20`, `cal-block-enter`/`moved` `18`) và đường giờ hiện tại (`15`) nổi đè lên cột giờ bên trái khi cuộn ngang `.calendar-shell`.
   - **Cách sửa** ([smartschedule/ui/css/calendar.css](../../../smartschedule/ui/css/calendar.css)):
     - Thêm `isolation: isolate;` cho `.calendar-grid`.
     - Thêm `z-index: 1;` cho `.cal-day-col` để mọi task/sự kiện trong từng ngày nằm trong stacking context thấp hơn cột giờ.
     - Nâng `z-index` của `.cal-time-col` lên `35` và `.cal-corner` lên `36`.

3. **Thông báo pop-up (Toast) bên phải: thêm nút đóng, nhấn để đóng, căn giữa dấu `×` và giới hạn 5 thông báo**
   - **Thay đổi & lỗi đã sửa:**
     - [smartschedule/ui/js/modals.js](../../../smartschedule/ui/js/modals.js): Thêm nút đóng `.toast-close-btn`, cho phép nhấn trực tiếp vào thân toast để đóng ngay (hủy timer bằng `clearTimeout(timerId)`), và giới hạn stack tối đa `MAX_VISIBLE_TOASTS = 5` thông báo mới nhất (gỡ ngay thông báo cũ nhất khi vượt quá 5).
     - **Sửa lệch tâm dấu `×`:** Thay ký tự chữ `×` (bị lệch xuống dưới tâm vòng tròn do baseline của font) bằng SVG đối xứng `.toast-close-icon` (`12×12`, `viewBox="0 0 12 12"`).
     - [smartschedule/ui/css/shell.css](../../../smartschedule/ui/css/shell.css) & [smartschedule/ui/css/chat.css](../../../smartschedule/ui/css/chat.css): Chuyển `.toast` sang flex layout (`cursor: pointer`), thêm `.toast-msg`, `.toast-close-btn`, `.toast-close-icon` (`display: block`), và chỉnh `.toast-undo-btn`.

4. **Nút "Đặt thời lượng mới" bị tràn khỏi khung card trong modal "Vì sao ứng dụng chọn khung giờ này?"**
   - **Lỗi phát hiện:** `#inpSetTaskDuration` (`width: 90px`) và nút `#btnSetTaskDuration` xếp chung một hàng flex ngang bên trong card cột đôi `.form-grid-2`, làm chữ nút dài tràn ra ngoài viền phải của card.
   - **Cách sửa** ([smartschedule/ui/js/modals.js](../../../smartschedule/ui/js/modals.js)): Thêm `min-width: 0;` cho cả 2 card trong `.form-grid-2`, đặt input `#inpSetTaskDuration` và nút `#btnSetTaskDuration` (`width: 100%`) xếp dọc đồng bộ với card "Nhập số phút thực tế" bên trái.

5. **Thêm nút "🛠️ Sửa thủ công" bên phải "🔔 Cảm nhận tuần" & giữ nguyên Trợ lý thao tác**
   - **Thay đổi:**
     - [smartschedule/ui/index.html](../../../smartschedule/ui/index.html): Thêm nút `#btnOpenManualWorkbench` (`chat-or-calendar-only`) ngay bên phải nút `#btnWeeklyBioReview` trên thanh header.
     - [smartschedule/ui/app.js](../../../smartschedule/ui/app.js): Gắn sự kiện click cho `#btnOpenManualWorkbench` để mở `openManualWorkbenchModal` trực tiếp từ màn hình Chat/Lịch.
     - [smartschedule/ui/js/chat-options-workbench.js](../../../smartschedule/ui/js/chat-options-workbench.js) & [smartschedule/ui/css/workbench.css](../../../smartschedule/ui/css/workbench.css): Giữ lại phần **🤖 Trợ lý thao tác ô trực tiếp** (`.wb-minichat-section`), đồng thời tự động nạp các task chưa xếp (không quá hạn trước tuần) vào khay bên phải khi mở Bàn xếp thủ công độc lập.

6. **Sửa nguyên nhân backend làm UI hiển thị nhầm block trùng và dời task không liên quan**
   - **Lỗi hiển thị gặp trên UI:** Khi nhắn `"Không tập gym vào thứ 5"`, giao diện lịch xuất hiện thêm 2 ô `Tập gym` (`13:00–13:45 Mới thêm`) ngay dưới 2 ô `Tập gym` cũ (`12:00–12:45`), đồng thời bật hộp chọn **3 phương án** khiến việc khác (`Đọc slide bài giảng`) bị dời sang `17:45–19:00` Thứ Ba.
   - **Khắc phục:** Xử lý ở tầng schema/executor/solver (`avoid_days`, upsert thói quen, chống tạo trùng và thực thi trực tiếp `UPDATE_PROFILE_HABIT`) để UI cập nhật đúng lịch mới mà không sinh ô trùng hay bật đề xuất 3 phương án xáo trộn task khác.

---

### 1.2. Thay đổi liên quan Understanding của AI

1. **Nâng cấp suy luận reasoning-first & giải mã tiếng Việt (`c8e2a2a`)**
   - [smartschedule/nlp/chat_brain.py](../../../smartschedule/nlp/chat_brain.py): Đưa `thinking_summary_vi` lên trường đầu tiên trong `ChatBrainPlan` để AI phân tích ý định, đối tượng, mốc thời gian và phủ định trước khi chọn `action`.
   - Bổ sung bảng tra cứu 14 ngày gắn nhãn `[HOM NAY]`, `[NGAY MAI]`, `[NGAY KIA / MOT]`, `[CUOI TUAN NAY]`, bộ giải mã ngữ cảnh tiếng Việt (lóng ngày/giờ, mức độ nặng/nhẹ, chia nhỏ/làm liền, phủ định) và nâng lên 14 ví dụ few-shot (`Ex1`–`Ex14`).
   - Bật adaptive thinking (`LOW` → `MEDIUM` qua `assess_prompt_complexity`), mềm hóa ép kiểu JSON lỗi trong `_sanitize_plan_payload_dict`, hỗ trợ đại từ hồi chỉ tiếng Việt (`"nó"`, `"cái đó"`, `"việc vừa tạo"`) qua `last_task_id` & [smartschedule/core/task_tracer.py](../../../smartschedule/core/task_tracer.py), và mở rộng [smartschedule/api/chat/scope_guard.py](../../../smartschedule/api/chat/scope_guard.py).

2. **Sửa hiểu lịch lặp & câu trả lời ngắn nối tiếp lượt trước (`2fec7c7`)**
   - Thêm action `UPDATE_FIXED_EVENT` (`BrainFixedEventUpdateSpec`) và `clarification_fixed_event` để cập nhật lịch cố định sẵn có.
   - Bổ sung cổng **DEF-1 cho lịch lặp**: khi người dùng chỉ nêu giờ bắt đầu (vd. `19h40 mỗi tối`) mà thiếu thời lượng/giờ kết thúc, AI không được đoán bừa 60 phút mà phải hỏi lại kèm `pending_draft`.
   - Tách lịch sử hội thoại thành `EARLIER CONVERSATION` vs `IMMEDIATELY PREVIOUS TURN` + `Last interacted fixed event` để câu nối tiếp ngắn (vd. `"Thời gian là 90 phút"`, `"đến 21h10 nhé"`) neo đúng vào lượt ngay trước thay vì nhảy nhầm sang chủ đề cũ; mở rộng fast-path hoàn tất draft trong [smartschedule/api/chat/handlers.py](../../../smartschedule/api/chat/handlers.py).

3. **Làm giàu ngữ cảnh gửi LLM & sửa đụng độ thời lượng `XhY` vs giờ đồng hồ (`cceb3b1`)**
   - Mở rộng `build_chat_brain_user_context`: tăng ngưỡng gửi lên 50 tasks (kèm `category`, `cognitive_load`, `is_splittable`, `time_locked`, `status`), 40 fixed events, 25 habits, 50 blocks, 30 unplaced, 14 lượt chat (lượt ngay trước giữ tới 800 ký tự) và truyền `completed_blocks`.
   - Thêm `_strip_duration_h_tokens()` trong [smartschedule/api/chat/brain_executor.py](../../../smartschedule/api/chat/brain_executor.py) và quy tắc prompt để cụm `"1h30 phút"` / `"khoảng 1h30"` được hiểu là **thời lượng 90 phút**, không bị nhận nhầm thành giờ `01:30` sáng.

4. **Hỗ trợ hiểu câu phủ định né ngày (`avoid_days`) & bộ benchmark tiếng Việt (`970050c`)**
   - Thêm `avoid_days`, `new_avoid_days`, `add_habit_avoid_days` vào schema/context/sanitizer cùng quy tắc **ANTI-DUPLICATION & DAY-AVOIDANCE RULE** và `Ex14` trong [smartschedule/nlp/chat_brain.py](../../../smartschedule/nlp/chat_brain.py) để câu `"Không <habit/task> vào <thứ X>"` cập nhật thói quen/công việc hiện có thay vì gọi nhầm `ADD_TASKS`.
   - Mở rộng bộ benchmark đánh giá LLM trong [tools/scripts/llm_diagnose.py](../../../tools/scripts/llm_diagnose.py) lên **52 cases** trên 12 nhóm tình huống.

---

### 1.3. Thay đổi về mặt Output

- **Thay đổi cách hiển thị đầu ra trên giao diện:**
  - Ô lịch ưu tiên hiển thị tên task; nhãn trạng thái chỉ xuất hiện ở đáy ô khi đủ dài và vẫn có trong tooltip khi rê chuột.
  - Ngăn xếp thông báo góc dưới phải chỉ hiển thị tối đa 5 toast mới nhất.
- **Thay đổi về mặt dữ liệu & lịch đầu ra từ Solver / Executor (`970050c`):**
  - Thêm trường `avoid_days: List[str]` vào `PersonalHabit` và `Task` ([smartschedule/core/models.py](../../../smartschedule/core/models.py)) cùng hàm chuẩn hóa chung `resolve_avoid_day_rules` / `is_slot_span_on_avoided_days` trong [smartschedule/core/utils.py](../../../smartschedule/core/utils.py).
  - Cập nhật `ScheduleController.expand_personal_habits()` ([smartschedule/core/controller.py](../../../smartschedule/core/controller.py)) để loại các ngày thuộc `avoid_days` khi chia đều buổi thói quen.
  - Ép cứng `avoid_days` trong cả [smartschedule/core/solvers/base_solver.py](../../../smartschedule/core/solvers/base_solver.py) (`EDF`...) và [smartschedule/core/solvers/ergonomic_engine.py](../../../smartschedule/core/solvers/ergonomic_engine.py) (`SCORED_GREEDY` mặc định và `HYBRID_ALNS`); trả mã `AVOID_DAYS_CONFLICT` nếu không còn khe trống ngoài ngày tránh.
  - Trong [smartschedule/api/chat/brain_executor.py](../../../smartschedule/api/chat/brain_executor.py): `UPDATE_PROFILE` **upsert** `PersonalHabit` theo tên (bảo toàn thông số cũ nếu chỉ thêm `avoid_days`), còn `ADD_TASKS` có lớp chặn tự động chuyển hướng câu phủ định ngày trùng habit/task sẵn có sang cập nhật `avoid_days` thay vì tạo block trùng.
  - Thêm `"UPDATE_PROFILE_HABIT"` vào `_IMMEDIATE_EXEC_INTENTS` trong [smartschedule/api/chat/schedule_options.py](../../../smartschedule/api/chat/schedule_options.py) để áp dụng trực tiếp (`APPLIED`) thay vì sinh `PROPOSED_OPTIONS`.
- **Kiểm thử hồi quy đã bổ sung & chạy sau chỉnh sửa cuối:**
  - UI: Thêm `test_calendar_sticky_time_column_and_bottom_task_badges` và `test_toast_dismiss_button_and_click_to_close` trong [tests/ui/test_ui_ux_improvements.py](../../../tests/ui/test_ui_ux_improvements.py). Kết quả chạy `.\group03-smartschedule-baseline\.venv\Scripts\python.exe -m pytest tests/ui/ -k "not test_node and not test_round2_scroll_removal" -v`: **34 passed, 2 deselected** (2 test gọi subprocess `node` được tách ra do môi trường máy chưa cài `node` trong `PATH`).
  - NLP / Logic / Executor / Solver (100% offline, bổ sung trong [tests/logical/test_understanding_improvements.py](../../../tests/logical/test_understanding_improvements.py)): chạy `uv run --no-project --with-requirements environments/requirements.txt pytest tests/logical/test_understanding_improvements.py tests/logical/test_llm_rules_and_providers.py tests/logical/test_chat_options_and_workbench.py -q` → **76 passed in 1.91s**.

---

## Phần 2: Các trường hợp trong prompt / tương tác làm chương trình chạy chưa ổn

- **Các trường hợp trong prompt ngôn ngữ tự nhiên đã phát hiện lỗi (và đã xử lý trên `understanding-improvement`):**
  1. **Lịch lặp chỉ nêu giờ bắt đầu + câu trả lời ngắn nối tiếp:** Lượt 1 `"Tôi cần đi học tiếng anh vào 19h40 mỗi tối"` → Lượt 2 `"Thời gian là 90 phút"`. Trước đó AI tự đoán 60 phút (`19:40–20:40`) ở lượt 1, rồi sang lượt 2 lại nhảy nhầm về ngữ cảnh cũ (*"dành 90 phút cho việc làm đề trong file PDF"*). Đã khắc phục bằng DEF-1 recurring gate, `UPDATE_FIXED_EVENT`, `IMMEDIATELY PREVIOUS TURN` và fast-path draft.
  2. **Thói quen theo tuần dùng thời lượng dạng `XhY`:** `"Mình cần tập gym 3 buổi trong tuần, mỗi buổi khoảng 1h30 phút."` Regex giờ đồng hồ bắt nhầm `1h30` thành mốc `01:30–03:00` sáng và báo trùng giờ ngủ (`00:00–07:00`). Đã khắc phục bằng `_strip_duration_h_tokens()` và quy tắc phân biệt duration vs clock.
  3. **Câu phủ định né ngày cho thói quen / task sẵn có:** Sau khi có thói quen `Tập gym` 3 buổi/tuần, nhắn `"Không tập gym vào thứ 5"` làm hệ thống chèn trùng thêm 2 ô `Tập gym` ở Thứ Năm & Thứ Sáu và bật 3 phương án dời `Đọc slide bài giảng`. Đã khắc phục bằng `avoid_days` xuyên suốt model/solver/LLM, habit upsert, anti-duplication guard và thực thi trực tiếp `UPDATE_PROFILE_HABIT`.
- **Về luồng tương tác & môi trường phát hiện được:**
  1. **Mở Bàn Xếp Lịch Thủ Công trực tiếp từ nút mới `#btnOpenManualWorkbench` khi đang có việc chưa xếp (`unplaced_tasks`):** Nếu không nạp sẵn `unplaced_tasks` (loại trừ các việc đã quá hạn trước tuần) vào khay Task Cell bên phải, khi người dùng nhấn *Save* từ chế độ sửa thủ công sẽ tái tạo danh sách `tasks` chỉ từ các ô đã đặt trên lịch và làm mất các việc chưa xếp. Đã bổ sung bước seed `rawTray` từ `state.currentSchedule?.unplaced_tasks` trong `openManualWorkbenchModal` để giữ nguyên dữ liệu.
  2. **Chạy full test UI trên máy thiếu Node.js:** Hai test cũ trong `tests/ui/test_ui_ux_improvements.py` (`test_node_layout_snap_and_cycle_guard_algorithms` và `test_round2_scroll_removal_undo_and_task_tracker_contracts`) gọi trực tiếp lệnh `node` qua `subprocess.run`, nên sẽ báo `FileNotFoundError` nếu chạy trên môi trường chưa có `node` trong `PATH`.
  3. **Reload backend vs `Ctrl+F5`:** `Ctrl+F5` chỉ làm mới mã frontend (HTML/JS/CSS); các thay đổi ở tầng Python (AI understanding, executor, solver) chỉ có hiệu lực sau khi server backend reload/khởi động lại. Ngoài ra, trong working tree hiện còn một số sửa đổi chưa commit ở phần khác (vd. [smartschedule/nlp/intent_classifier.py](../../../smartschedule/nlp/intent_classifier.py)), được giữ tách biệt không gộp vào các commit của `understanding-improvement`.


---

# Tổng kết sửa lỗi & cải tiến Chatbot (Output, UI & AI Understanding)

**Ngày ghi nhận:** 2026-12-01  
**Phạm vi:** Luồng output của chatbot, giao diện bong bóng chat & thông báo, modal Thêm/Sửa công việc, và khả năng hiểu lệnh nhiều đối tượng của AI.

---

## Phần 1: Các thay đổi & lỗi đã khắc phục

### 1.1. Thay đổi / Bug về mặt UI

1. **Phóng to modal "Sửa / Thêm công việc" và tăng cỡ chữ**
   - **Thay đổi** ([smartschedule/ui/index.html](../../../smartschedule/ui/index.html), [smartschedule/ui/css/shell.css](../../../smartschedule/ui/css/shell.css)):
     - Mở rộng chiều rộng `.modal-dialog.modal-quick-add` từ `640px` lên `780px` (`min(780px, 95vw)`) và tăng padding.
     - Tăng cỡ chữ tiêu đề lên `20px`, chữ form & ô nhập liệu lên `15px` (chiều cao ô `42px`), tiêu đề thẻ gợi ý `16px`, dòng thời gian `14.5px`.

2. **Rút gọn phần Gợi ý khung giờ (AI Suggestions) trong modal Thêm/Sửa công việc**
   - **Thay đổi** ([smartschedule/ui/js/quick-add-task.js](../../../smartschedule/ui/js/quick-add-task.js)):
     - Bỏ các nhãn thừa (`Xong sớm`, `Cân bằng`, `Linh hoạt`, `🎯 Nhẹ nhàng`, `📂 Thói quen`), đoạn `Lịch trống sắp tới...`, badge tên model và câu giải thích dài `reason_vi`.
     - Mỗi thẻ gợi ý chỉ hiển thị tên công việc, nút `Chọn` / `Chọn & Thêm`, ngày giờ đề xuất và thời lượng.

3. **Giảm nhiễu trong bong bóng chat AI & bỏ các notification trùng lặp**
   - **Thay đổi** ([smartschedule/ui/js/chat-assistant.js](../../../smartschedule/ui/js/chat-assistant.js), [smartschedule/ui/app.js](../../../smartschedule/ui/app.js)):
     - Bỏ khung đỏ `🚨 Lịch bị kẹt / Trùng hạn chót` kèm 4 nút gỡ rối và box `⏳ Tính lại thời gian` trong bong bóng chat; thay bằng 1 dòng lưu ý ngắn định kỳ sau mỗi 3 tin nhắn nếu vẫn còn việc chưa xếp được (`Lưu ý: Có một số việc chưa thể xếp được. Vui lòng giải quyết.`).
     - Không hiển thị thêm 3 thẻ Phương án khi hệ thống đã tự áp dụng (`AUTO_APPLIED`) — chỉ hiển thị thẻ Phương án khi trạng thái là `PROPOSED_OPTIONS`.
     - Bỏ pill `finalizedMessage` và các thẻ conflict trùng nội dung với `reply_vi`; ẩn tag engine (`✨ gemini-...` / `⚙️ Offline Regex`) ở chế độ người dùng thường (chỉ hiện khi bật Developer Mode).
     - Bỏ Toast trùng lặp khi đã báo lỗi API trong chat và bỏ Toast thừa khi `AUTO_APPLIED`; chỉ hiện nút `🗓️ Kiểm tra lịch trình` khi lịch vừa thay đổi và người dùng không đang ở sẵn màn hình Lịch tuần.
     - Hỗ trợ xuống dòng (`\n` → `<br>`) trong `.chat-ai-text` để danh sách nhiều việc hiển thị rõ ràng.
     - Đổi thông báo lỗi kết nối `Failed to fetch` thành `Không kết nối được máy chủ. Vui lòng thử lại.` (thay vì khuyên người dùng diễn đạt lại ngắn gọn hơn) và bỏ toast lỗi trùng lặp.

---

### 1.2. Thay đổi liên quan Understanding của AI

1. **Phân biệt lịch lặp có giờ cố định với thói quen linh hoạt**
   - **Lỗi phát hiện:** Câu có giờ cụ thể như `"Học bài mỗi ngày vào 21h, kéo dài 2 tiếng"` bị AI đưa vào `PersonalHabit` (chỉ lưu buổi, mất giờ `21:00`), dẫn đến xếp lệch sang khung giờ khác và sinh ra 3 phương án thừa.
   - **Cách sửa** ([smartschedule/nlp/chat_brain.py](../../../smartschedule/nlp/chat_brain.py), [smartschedule/api/chat/brain_executor.py](../../../smartschedule/api/chat/brain_executor.py), [smartschedule/api/chat/schedule_options.py](../../../smartschedule/api/chat/schedule_options.py)):
     - Siết hướng dẫn prompt: lịch lặp có giờ cụ thể luôn vào `ADD_FIXED_EVENT`.
     - Thêm chốt chặn trong `brain_executor.py`: nếu LLM vẫn trả về `add_habit_name` nhưng câu người dùng có giờ cụ thể thì tự chuyển thành `FixedEvent` đúng khung giờ đó.
     - Đưa `ADD_RECURRING` vào `_IMMEDIATE_EXEC_INTENTS` để thực thi thẳng, không sinh 3 phương án.

2. **Tạo nhiều công việc / nhiều lịch cố định trong cùng 1 tin nhắn**
   - **Lỗi phát hiện:** Viết nhiều việc trên cùng 1 dòng ngăn cách bởi dấu phẩy (`"chạy bộ lúc ..., dạy học lúc ..."`) chỉ tạo được task đầu tiên; schema `ADD_FIXED_EVENT` trước đó chỉ có 1 trường đơn `fixed_event_to_add`.
   - **Cách sửa** ([smartschedule/nlp/intent_classifier.py](../../../smartschedule/nlp/intent_classifier.py), [smartschedule/nlp/chat_brain.py](../../../smartschedule/nlp/chat_brain.py), [smartschedule/api/chat/brain_executor.py](../../../smartschedule/api/chat/brain_executor.py)):
     - Nâng cấp `extract_batch_lines()` tách các vế độc lập ngăn cách bởi `,` / `;` cho chế độ Offline.
     - Bổ sung danh sách `fixed_events_to_add` và nhắc rõ trong prompt phải tách đủ mọi việc vào `tasks_to_add` / `fixed_events_to_add`.

3. **Xóa nhiều công việc cùng lúc theo nhóm / từ khóa**
   - **Lỗi phát hiện:** Câu số nhiều như `"xóa các task học lý thuyết"` chỉ xóa đúng 1 task (`lt1`) mỗi lượt vì `DELETE_ITEM` chỉ xử lý 1 `target_id`.
   - **Cách sửa** ([smartschedule/nlp/chat_brain.py](../../../smartschedule/nlp/chat_brain.py), [smartschedule/api/chat/brain_executor.py](../../../smartschedule/api/chat/brain_executor.py), [smartschedule/api/chat/lifecycle_intents.py](../../../smartschedule/api/chat/lifecycle_intents.py)):
     - Thêm trường danh sách `target_ids` vào `BrainDeleteSpec`.
     - Bổ sung logic nhận diện từ số nhiều (`các`, `những`, `tất cả`, `hết`, `toàn bộ`, `mấy`) để quét và xóa toàn bộ các task khớp từ khóa trong 1 lượt (cả chế độ AI và Offline).

---

### 1.3. Thay đổi về mặt Output

1. **Rút ngắn toàn bộ câu trả lời và loại bỏ thuật ngữ kỹ thuật**
   - **Cách sửa** ([smartschedule/api/chat/handlers.py](../../../smartschedule/api/chat/handlers.py), [smartschedule/api/chat/brain_executor.py](../../../smartschedule/api/chat/brain_executor.py), [smartschedule/api/chat/disruption_chat.py](../../../smartschedule/api/chat/disruption_chat.py), [smartschedule/api/chat/lifecycle_intents.py](../../../smartschedule/api/chat/lifecycle_intents.py), [smartschedule/api/chat/profile_habit_chat.py](../../../smartschedule/api/chat/profile_habit_chat.py), [smartschedule/api/chat/edge_cases.py](../../../smartschedule/api/chat/edge_cases.py), [smartschedule/api/chat/scope_guard.py](../../../smartschedule/api/chat/scope_guard.py)):
     - Xóa toàn bộ mã/thuật ngữ nội bộ (`H1/H2/H3`, `quy tắc bảo vệ giờ ngủ...`, `ràng buộc cứng`, `nhịp sinh học`, `năng lượng`, `×1.20/×1.35`, `Offline Regex`, `429/503/504`).
     - Dùng câu xác nhận cố định ngắn gọn từ `default_replies` cho các thao tác cập nhật lịch thay vì dùng văn bản tự do của LLM (chặn triệt để việc LLM tự giải thích *"nằm gọn trong giờ tự do..."* hoặc tự nhắc bữa ăn / việc cũ chưa xếp được).

2. **Chuẩn hóa thông báo lỗi API về 1 dòng đơn giản**
   - **Cách sửa** ([smartschedule/nlp/chat_brain.py](../../../smartschedule/nlp/chat_brain.py), [smartschedule/nlp/llm_providers.py](../../../smartschedule/nlp/llm_providers.py)):
     - Mọi lỗi quá tải / quota / timeout / lỗi mạng / JSON trả về đúng 1 dòng: **`Hệ thống quá tải.`** (riêng sai key: **`API key không hợp lệ.`**).

3. **Chuẩn hóa `PROPOSED_OPTIONS` và phạm vi hiển thị từng Phương án**
   - **Cách sửa** ([smartschedule/api/chat/schedule_options.py](../../../smartschedule/api/chat/schedule_options.py), [smartschedule/ui/js/chat-assistant.js](../../../smartschedule/ui/js/chat-assistant.js)):
     - Câu mở đầu rút gọn thành `"Đã chuẩn bị {n} phương án xếp lịch phù hợp."`
     - Bỏ toàn bộ nhãn `"Tối ưu #1"`, `"Linh hoạt"`, `"Chia chặng"`, `"Thoáng đầu tuần"`.
     - Trong mỗi thẻ Phương án, chỉ hiển thị đúng đối tượng (`target_ids`) của tin nhắn hiện tại kèm ngày giờ đề xuất — không liệt kê các task cũ từ các tin nhắn trước.

4. **Liệt kê đầy đủ khung giờ khi 1 tin nhắn thêm/sửa nhiều việc**
   - **Lỗi phát hiện:** Khi 1 tin nhắn tạo nhiều việc + thói quen, bot chỉ in khung giờ của đúng 1 task cuối cùng.
   - **Cách sửa** ([smartschedule/api/chat/brain_executor.py](../../../smartschedule/api/chat/brain_executor.py), [smartschedule/api/chat/handlers.py](../../../smartschedule/api/chat/handlers.py)):
     - Gom tất cả task và thói quen vừa tác động vào `affected_items` và in danh sách gạch đầu dòng `• **Tên việc**: khung giờ` cho từng mục.

5. **Ưu tiên kết quả thao tác hiện tại khi lịch đang có việc cũ chưa xếp được**
   - **Cách sửa** ([smartschedule/api/chat/handlers.py](../../../smartschedule/api/chat/handlers.py)):
     - Không ghi đè `reply_vi` bằng cảnh báo các việc cũ chưa xếp được; chỉ báo ngắn 1 dòng nếu chính công việc vừa thêm không xếp được.

---

## Phần 2: Các trường hợp trong prompt làm chương trình chạy chưa ổn

1. **Prompt chỉ định làm đúng vào một ngày cụ thể ở tương lai** *(đã phát hiện nguyên nhân, chưa sửa theo yêu cầu giữ nguyên)*
   - **Ví dụ:** `"Tạo 5 task học lý thuyết vào ngày mai, tổng thời gian khoảng 3 tiếng"`
   - **Biểu hiện & nguyên nhân:** AI chỉ gán `deadline_day = ngày mai` và để trống `start_after_day = null`, nên bộ xếp lịch hiểu thành *"làm từ hôm nay đến hết ngày mai"* và xếp luôn một phần task vào **ngày hôm nay**.

2. **Prompt chỉ đổi cài đặt cá nhân khi đang có việc cũ chưa xếp được** *(đã khắc phục)*
   - **Ví dụ:** Chỉ cài giờ ngủ `00:00–07:00`, nhưng trước đó LLM vẫn tự ý kể thêm bữa ăn và nhắc việc cũ `Làm bài tập` chưa xếp được.

3. **Prompt lịch lặp có giờ cố định** *(đã khắc phục)*
   - **Ví dụ:** `"Học bài mỗi ngày vào 21h, kéo dài 2 tiếng"` từng bị nhận nhầm thành thói quen linh hoạt, mất giờ `21:00` và sinh 3 phương án bị lệch giờ.

4. **Prompt gộp nhiều việc trên 1 dòng ngăn cách bởi dấu phẩy** *(đã khắc phục)*
   - **Ví dụ:** `"chạy bộ lúc ..., dạy học lúc ..."` từng chỉ tạo task đầu tiên.

5. **Prompt xóa nhóm nhiều việc bằng từ số nhiều** *(đã khắc phục)*
   - **Ví dụ:** `"xóa các task học lý thuyết"` từng chỉ xóa 1 task mỗi lượt.

6. **Gửi prompt khi server backend chưa chạy / đang restart** *(đã sửa thông báo lỗi rõ hơn)*
   - Gây lỗi `Failed to fetch` ở trình duyệt; trước đây giao diện báo sai hướng là khuyên người dùng diễn đạt lại ngắn gọn hơn.


---

# Tổng kết sửa lỗi & tích hợp Hồ sơ cá nhân vào Nhịp Sinh Học + Đồng bộ hệ số

**Ngày ghi nhận:** 2026-12-01  
**Phạm vi:** Cài đặt (Settings), tab Nhịp Sinh Học (Biorhythm), hồ sơ cá nhân (`CommitmentsProfile`), trắc nghiệm thói quen 6 câu, trắc nghiệm cảm nhận tuần, cập nhật/đánh giá hồ sơ qua Chat, bộ điều phối/solver và tệp `.ics` mẫu.

---

## Phần 1: Các thay đổi & lỗi đã khắc phục

### 1.1. Thay đổi / Bug về mặt UI

1. **Gỡ mục "Hồ sơ cá nhân" khỏi Settings và tích hợp không trùng lặp vào mục "Nhịp Sinh Học"**
   - **Thay đổi:**
     - [smartschedule/ui/index.html](../../../smartschedule/ui/index.html): Xóa toàn bộ khối `#userProfileSettingsSection` khỏi `#settingsPopover`; chuyển nút **📅 Nhập `.ics`** (`#btnSettingsImportIcs` + `#inpSettingsIcsFile`) vào mục **Lưu & Xuất lịch** (`#exportPopover`) để giữ thao tác nhập lịch 1 chạm.
     - [smartschedule/ui/app.js](../../../smartschedule/ui/app.js): Dọn bỏ `handleSaveUserProfile`, listener cũ của `#btnSaveUserProfile` và các input hồ sơ cũ trong `syncUserProfileSettingsInputs`.
     - [smartschedule/ui/js/render-biorhythm.js](../../../smartschedule/ui/js/render-biorhythm.js) & [smartschedule/ui/css/biorhythm.css](../../../smartschedule/ui/css/biorhythm.css): Tích hợp khối **Hồ sơ cá nhân & Hệ số xếp lịch** (`#bioProfileEditorSection`) ngay trong thẻ `#bioQuizSummarySection` gồm: giờ đi ngủ (`#inpUserSleepStart`), thức dậy (`#inpUserSleepEnd` + badge kiểm tra tối thiểu 6 tiếng H2), khung giờ tỉnh táo (`#selUserFocusPref`), thói quen ước lượng (`#selUserEstimateHabit` + badge hệ số đệm `#bioAlphaCoeffBadge`), nhịp mỗi ca (`#selUserWorkRhythm`), tiến độ hạn chót (`#selUserPacingStyle`), nghỉ sau giờ học (`#selUserRecoveryStyle`) và nút `#btnSaveUserProfile`.

2. **Hiển thị đầy đủ các thông số bị thiếu hoặc từng gán cứng ở mục Nhịp Sinh Học**
   - **Lỗi phát hiện:** Biến `bioQuizSummaryCache` giữ kết quả cũ nên bảng tổng kết không tự cập nhật sau khi đổi qua review tuần, chat, preset hay biểu đồ 24h; `_buildLocalHumanSummaryFallback` còn gán cứng `"Xong sớm đầu tuần"` và `"Nghỉ thoải mái"`; thiếu hiển thị hệ số `α_light`/`α_heavy`, năng lượng sau 21h30, danh sách thói quen/bữa ăn và trạng thái hiệu chuẩn M7 EWMA.
   - **Cách sửa** ([smartschedule/ui/js/render-biorhythm.js](../../../smartschedule/ui/js/render-biorhythm.js)):
     - Bỏ `bioQuizSummaryCache`, luôn tính trực tiếp từ `state.commitments` qua `_buildLiveHumanSummary(comm)`.
     - Thêm dải `.bio-supplement-strip` hiển thị mức năng lượng sau 21h30 (`late_evening_energy`), cửa sổ lập lịch (`horizon_days`), chip bữa ăn cố định (`MEAL`), danh sách chip thói quen lặp (`personal_habits` kèm `avoid_days`), và dòng **Hiệu chuẩn M7 (EWMA)** kèm nút 1 chạm `#btnBioApplyCalibrationAlpha` khi đủ mẫu.

3. **Sửa lỗi lệch đồng bộ đường cong năng lượng, bộ đệm xem trước và lưu trạng thái UI**
   - **Lỗi phát hiện:** Bấm preset Sáng sớm / Cú đêm (`applyBioPreset`) hoặc đổi radio `radFocusPref` chỉ đổi `focus_preference` mà không cập nhật `energy_profile`, nên biểu đồ 24h và solver vẫn giữ đường cong cũ; `computeBufferPreview` dùng `1.15 / 1.30` lệch với backend `1.10 / 1.25`; chat trả `AUTO_APPLIED` chưa gọi `persistWorkspace(true)`.
   - **Cách sửa:** Đồng bộ `energy_profile` và `alpha_light`/`alpha_heavy` trong [smartschedule/ui/js/render-biorhythm.js](../../../smartschedule/ui/js/render-biorhythm.js), [smartschedule/ui/js/input-drawer.js](../../../smartschedule/ui/js/input-drawer.js), [smartschedule/ui/js/utils.js](../../../smartschedule/ui/js/utils.js) và [smartschedule/ui/app.js](../../../smartschedule/ui/app.js) (bao gồm đồng bộ `estimate_habit` khi áp dụng hiệu chuẩn M7 và lưu workspace khi `isAutoApplied`).

---

### 1.2. Thay đổi liên quan Understanding của AI

1. **Mở rộng schema & thực thi `UPDATE_PROFILE` cho cả Chat LLM và Chat Offline**
   - [smartschedule/nlp/chat_brain.py](../../../smartschedule/nlp/chat_brain.py): Bổ sung vào `BrainProfileSpec` và system prompt các trường `default_work_rhythm`, `pacing_style`, `recovery_style` và mức năng lượng từng buổi (`morning_level`, `afternoon_level`, `evening_level`, `night_level`).
   - [smartschedule/api/chat/brain_executor.py](../../../smartschedule/api/chat/brain_executor.py): Khi thực thi `UPDATE_PROFILE`, đồng bộ `energy_profile` theo `focus_preference` (và ưu tiên buổi vừa cập nhật khi phá hòa điểm năng lượng giữa các buổi), đồng bộ `buffer_mode = "COGNITIVE_LOAD"` + `alpha_light`/`alpha_heavy` khi đổi `estimate_habit`, và cập nhật `default_work_rhythm`, `pacing_style`, `recovery_style` kèm phản chiếu vào `bio_quiz_meta`.
   - [smartschedule/api/chat/profile_habit_chat.py](../../../smartschedule/api/chat/profile_habit_chat.py): Sửa `_extract_sleep_bounds` để bắt đúng khoảng giờ ngủ qua đêm (`"23:00 đến 06:30"`), đặt tường minh `CircadianEnergyProfile.from_preference(win)` khi đổi chronotype, cập nhật `buffer_mode` + `alpha_light`/`alpha_heavy` khi đổi `estimate_habit`, và bổ sung nhận diện từ khóa tiếng Việt cho nhịp mỗi ca, tiến độ hạn chót và nghỉ sau giờ học.

2. **Sửa lỗi phân loại sai intent cho câu mô tả thói quen/nhịp sinh học có dấu phẩy**
   - [smartschedule/nlp/intent_classifier.py](../../../smartschedule/nlp/intent_classifier.py): Kiểm tra `profile_detector` (khi không phải danh sách gạch đầu dòng) trước `extract_batch_lines` để không tách nhầm sang `BATCH_ADD_TASKS`.

3. **Sửa thiếu dữ liệu lịch sử khi chạy `ADAPT_NEXT_WEEK` trong Chat**
   - [smartschedule/api/chat/brain_executor.py](../../../smartschedule/api/chat/brain_executor.py): Nạp `saved_state` từ `load_workspace_state(workspace_id)` thay vì truyền `{}`.
   - [smartschedule/api/chat/lifecycle_intents.py](../../../smartschedule/api/chat/lifecycle_intents.py): `collect_timeline_logs` đọc thêm `completed_history` từ payload / `saved_state` khi bảng `completion_logs` chưa có dòng.

---

### 1.3. Thay đổi về mặt Output

1. **Giữ nguyên & đồng bộ các thông số hồ sơ cá nhân qua toàn bộ luồng API**
   - [smartschedule/core/models.py](../../../smartschedule/core/models.py): Khai báo tường minh `default_work_rhythm`, `pacing_style`, `recovery_style`, `late_evening_energy`, `bio_quiz_meta` trên `CommitmentsProfile` kèm validator đồng bộ 2 chiều với `bio_quiz_meta` (trước đây Pydantic cắt bỏ các trường này khi validate qua `/api/plan` hoặc `/api/chat/turn`).
   - [smartschedule/api/app.py](../../../smartschedule/api/app.py) & [smartschedule/api/v3_services.py](../../../smartschedule/api/v3_services.py): Forward đầy đủ các trường mới của `CommitmentsProfile` và xuất vào `profile_weights`.

2. **Kết nối thật sự các hệ số từ Trắc nghiệm thói quen, Trắc nghiệm tuần & Cross-Week Adapter vào đầu ra của Solver**
   - [smartschedule/core/estimate_buffer.py](../../../smartschedule/core/estimate_buffer.py): Thêm `HABIT_COGNITIVE_ALPHAS`, `alphas_for_estimate_habit`, `habit_for_alpha_heavy` (giữ nguyên `HABIT_MULTIPLIER`).
   - [smartschedule/api/biorhythm_advisor.py](../../../smartschedule/api/biorhythm_advisor.py): Chuyển `buffer_mode` sang `"COGNITIVE_LOAD"` ở cả `evaluate_biorhythm_quiz` và `evaluate_weekly_biorhythm_review` để solver áp dụng đúng `alpha_light`/`alpha_heavy`; sửa lỗi đọc sai tên cột SQLite M7 (`estimated_min` → `estimated_duration_min`); sửa lỗi bước giảm nhịp khi đang ở `LIGHT` lại nhảy lên `BALANCED`.
   - [smartschedule/core/controller.py](../../../smartschedule/core/controller.py): Khởi tạo `alpha_light`/`alpha_heavy` đúng theo `estimate_habit` trong `build_empty_current_week_profile`; thêm `apply_profile_work_rhythm` để `default_work_rhythm` áp khung chia chặng cho các việc chưa đặt nhịp riêng.
   - [smartschedule/core/solvers/ergonomic_engine.py](../../../smartschedule/core/solvers/ergonomic_engine.py): Kết nối `pacing_style` và `recovery_style` vào chấm điểm & vùng đệm sau lớp (không đổi hành vi khi các trường này để trống).
   - [smartschedule/core/cross_week_adapter.py](../../../smartschedule/core/cross_week_adapter.py): Đồng bộ thêm `estimate_habit` theo `alpha_heavy` và đặt `default_work_rhythm = "BALANCED"` khi kích hoạt giãn nhịp mỏi.

3. **Tạo file `.ics` mẫu & kiểm thử hồi quy**
   - Tạo [data/presets/sample_test_schedule.ics](../../../data/presets/sample_test_schedule.ics) (kiểm tra qua `parse_ics_calendar`: 7 `VEVENT` → 13 lịch cố định & 3 deadline, 0 cảnh báo).
   - Cập nhật [tests/ui/test_v1_alpha_user_journeys.py](../../../tests/ui/test_v1_alpha_user_journeys.py) và bổ sung [tests/logical/test_profile_coefficients_sync.py](../../../tests/logical/test_profile_coefficients_sync.py).
   - Kết quả kiểm thử:
     - `.\group03-smartschedule-baseline\.venv\Scripts\python.exe -m pytest tests/ui/test_biorhythm_tab.py tests/ui/test_v1_alpha_user_journeys.py tests/logical/test_m5_more02_features.py tests/logical/test_profile_habit_chat.py tests/logical/test_estimate_buffer.py tests/logical/test_disruption_and_cross_week_adapter.py tests/logical/test_profile_coefficients_sync.py -q`: **79 passed**.
     - `.\group03-smartschedule-baseline\.venv\Scripts\python.exe -m pytest tests/logical/test_m5_more03_features.py -k "not dual_independent" -q`: **3 passed, 1 deselected** (bỏ qua 1 test subprocess `node` do máy chưa cài `node`).

---

## Phần 2: Các trường hợp trong prompt / tương tác làm chương trình chạy chưa ổn

1. **Prompt đổi giờ ngủ qua đêm ở chế độ offline (`"Đổi giờ ngủ từ 23:00 đến 06:30"`):** *(đã khắc phục)*
   - `_extract_time_range` loại khoảng có giờ kết thúc nhỏ hơn giờ bắt đầu (`06:30 < 23:00`), còn `m_wake` chỉ bắt từ `"dậy"` / `"thức dậy"` nên bỏ sót `06:30` và giữ nguyên giờ thức dậy cũ (`07:00`). Đã sửa bằng regex bắt trực tiếp khoảng ngủ qua đêm trong `_extract_sleep_bounds`.

2. **Prompt mô tả nhịp sinh học có dấu phẩy ở chế độ offline (`"Mình là cú đêm, tỉnh táo nhất vào buổi tối"`):** *(đã khắc phục)*
   - Cả hai vế đều chứa từ chỉ buổi (`"đêm"`, `"tối"`) nên `extract_batch_lines` hiểu nhầm thành 2 task riêng lẻ (`BATCH_ADD_TASKS`: `"Mình là cú"`, `"Tỉnh táo nhất"`) rồi hỏi ngược lại hạn chót (`NEEDS_CLARIFICATION`). Đã sửa bằng cách ưu tiên `profile_detector` trước `extract_batch_lines` cho câu không có gạch đầu dòng.

3. **Prompt `"Mình là cú đêm, tỉnh táo nhất vào buổi tối"` khi chạy qua LLM (`deepseek-chat`) trên hồ sơ cũ là `MORNING`:** *(đã khắc phục)*
   - LLM chỉ xuất `evening_level = 3, night_level = 2` mà không xuất `focus_preference = "EVENING"`, dẫn đến hòa điểm với `morning_level = 3` cũ và giữ nhầm `focus_preference = "MORNING"`. Đã sửa cơ chế phá hòa trong `brain_executor.py` để ưu tiên buổi vừa được cập nhật.

4. **Tương tác nội bộ với `Task.normalize_task_input` khi bật `default_work_rhythm`:** *(đã khắc phục)*
   - Validator `mode="before"` tự gán `min_chunk_min = 45` trước khi Pydantic tạo `model_fields_set`, khiến kiểm tra `"min_chunk_min" not in t.model_fields_set` luôn sai và không áp được nhịp `LIGHT` (30–45p) vào task. Đã sửa sang kiểm tra `t.work_rhythm is None and "max_chunk_min" not in t.model_fields_set`.
