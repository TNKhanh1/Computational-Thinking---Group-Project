[← Phần 3: Bảng Dev, Focus Timer & Hiệu chuẩn](./03_dev_panel_focus_calibration.md) | [Mục lục (README.md)](./README.md) | [Phần 5: Trợ lý Chat AI, Intents & Gatekeepers →](./05_chat_agent_intents_gatekeepers.md)

# Phần 4: Hệ thống 14 Modal, Bàn Xếp Lịch Thủ Công & Floating HUD

Nguồn chính: `smartschedule/ui/index.html`, `smartschedule/ui/js/quick-add-task.js`, `input-drawer.js`, `modals.js`, `chat-options-workbench.js`, `past-and-weekly-review.js`, `task-tracker.js`, `live-focus-bar.js`, `onboarding.js`, `app.js`.

Mọi hộp thoại `.modal-backdrop` đều hỗ trợ đóng bằng nút `✕` (`[data-close-modal]`), click ra nền tối bên ngoài hoặc phím `Escape`.

---

## 1. Modal Thêm việc nhanh 3 trường + AI (`#quickAddTaskModal`)

Nguồn: `smartschedule/ui/js/quick-add-task.js`.

### 1.1 Chế độ đa năng
- **3 Tab khi tạo mới (`[data-quick-mode-tab]`)**: `📋 Nhiệm vụ mới` (`task`), `📌 Lịch cố định (Ăn, Ngủ, Lớp)` (`fixed`), `🔁 Thói quen hằng ngày` (`habit`).
- **Chế độ sửa lịch cố định bị hoãn xung đột (`prefillFixedEvent` / `DEFERRED_FE_*`)**: hiện banner cảnh báo nguyên nhân trùng lịch, cho sửa Tên, Loại (`ACADEMIC_CLASS`, `MEAL`, `WORK`, `PERSONAL`), giờ bắt đầu/kết thúc, 7 thứ trong tuần; kiểm tra chống trùng cả Giờ ngủ lẫn mọi sự kiện cố định khác (`_findFixedEventOverlap`).

### 1.2 Tab Nhiệm vụ (`#frmQuickAddTask`)
- **Đính kèm nhiều tài liệu tách Checklist**: nút `#btnQuickUploadDoc` (`📎 Tạo các bước từ file`) nhận nhiều tệp `.pdf`/`.md`/`.txt` (đọc PDF dạng DataURL), hiện khay tệp gỡ được (`#quickTaskAttachmentsTray`), tự điền Tên & Hạn chót nếu đang trống, gọi `POST /api/attachments/decompose` và hiển thị danh sách bước con tương tác (chọn/bỏ tick, nhãn engine `AI / Cache 0ms / Cục bộ`, phụ thuộc `Sau #idx`, tải nhận thức, sửa số phút 15–240) kèm nút `#btnQuickCommitDocSteps` (*✨ Thêm & Xếp lịch các bước đã chọn*).
- **Form 3 trường gọn nhẹ**:
  1. Tên việc (`#inpQuickTaskTitle`).
  2. Thời lượng (`#inpQuickTaskDuration`, 15–720p bước 15p) + 5 pill bật/tắt (`30p`, `45p`, `60p`, `90p`, `120p` — bấm lại pill đang chọn để bỏ trống).
  3. Hạn chót (`#inpQuickTaskDueDate`, `#inpQuickTaskDueTime`, `#btnQuickClearDeadline`) + 4 chip nhanh (`Hôm nay`, `Ngày mai` 21:00, `Cuối tuần`, `Không hạn (linh hoạt)`). Chặn chọn hạn chót đã qua (`<= nowDt`).
- **Bộ gợi ý AI 3 phương án theo slot trống (`POST /api/tasks/suggest-options`)**:
  - Kích hoạt khi bấm `#btnQuickTaskSuggest` (*✨ Gợi ý AI*) hoặc **tự động khi bấm Thêm mà bỏ trống bất kỳ trường nào** trong 3 trường.
  - Hiện 3 thẻ phương án (hỗ trợ bàn phím `Enter`/`Space`) với thời lượng, hạn đề xuất, lý do, nút `↻ Làm mới` (`#btnQuickRefreshSuggest`), nút `#btnQuickTaskForceAdd` (*Bỏ qua & thêm mặc định 60p*), và badge `✂️ Tách N buổi` cho việc `>= 150p`.
  - Khi chọn phương án có `session_parts >= 2`, tự động tạo chuỗi các công việc nối tiếp nhau qua `depends_on` và chuyển sang Tab Lịch.

### 1.3 Sub-tab Lịch cố định & Thói quen trong Quick Add
- **Tab `fixed`**: chỉnh nhanh giờ ngủ (cưỡng chế `>= 6h`), nút `+ Thêm nhanh 3 bữa ăn`, CRUD sự kiện cố định kèm kiểm tra trùng giờ ngủ.
- **Tab `habit`**: 4 preset 1 chạm (`🏃 Thể dục 4×45p`, `📖 Đọc sách 7×30p`, `🌐 Ngoại ngữ 5×30p`, `🧘 Giãn cơ 7×15p`) + CRUD thói quen inline (mặc định 7 buổi/tuần).

---

## 2. Modal Thiết lập & Nhập liệu 3 Tab (`#inputModal`)

Nguồn: `smartschedule/ui/js/input-drawer.js`.

- **Tab 1 — Công việc (`tasks`)**:
  - Khung điền nhanh bằng ngôn ngữ tự nhiên (`.nl-quick-box`, `#inpNlQuickPrompt` + `#btnNlQuickFill` → `POST /api/tasks/natural-add`) tự điền vào form bên dưới.
  - Form đầy đủ (`#frmTaskV3`, hỗ trợ tạo mới & sửa): Tên, Thời lượng + 5 pill, Ngày/Giờ hạn chót hoặc `Không có hạn chót`, Độ ưu tiên (`5..1`), Danh mục (`EXAM`, `PROJECT`, `ASSIGNMENT`, `LAB`, `READING`, `HABIT`).
  - Mục **Tùy chọn nâng cao (`<details>`)**: Tải nhận thức (1–3), Buổi ưu tiên, Chế độ liền 1 buổi vs Chia nhiều phiên (`LIGHT` 30–45p / `BALANCED` 45–90p / `FLOW` 60–120p / `CUSTOM` tự nhập min–max), Thời điểm sớm nhất (`start_after`), Bật/tắt bộ đệm kèm xem trước (`Xp gốc → Yp dự phòng`), và Checkbox chọn việc tiên quyết (`depends_on`).
  - **Kiểm tra hợp lệ phía client**: chặn hạn quá khứ, chặn `start_after >= deadline`, chặn thiếu thời gian còn lại, và chạy **DFS 3 màu (`findClientDependencyCycle`)** báo rõ đường vòng lặp nếu phụ thuộc bị xoay vòng.
- **Tab 2 — Lịch cố định & Ngủ (`commitments`)**:
  - Chỉnh giờ ngủ (cảnh báo đỏ nếu `< 6h`, nhắc tự động chèn 15p đệm thức dậy).
  - Nút `+ Tạo nhanh 3 bữa ăn mẫu` (07:15–07:45, 12:00–12:45, 18:30–19:15 hằng ngày, chống trùng lặp).
  - Form CRUD lịch cố định 7 ngày.
  - **Nhập `.ics` có xem trước (`#inpIcsFile`)**: phân tích file qua `/api/import/ics`, hiển thị danh sách sự kiện cố định & hạn nộp bài tập trước khi bấm `✔️ Nạp tất cả vào lịch` hoặc `Hủy`.
- **Tab 3 — Nhịp sinh học & Thói quen (`profile`)**:
  - Chọn Chronotype (`radFocusPref`), cửa sổ lập lịch (7/14 ngày), chiến lược bộ đệm (`COGNITIVE_LOAD`, `HABIT_OFTEN`, `HABIT_SOMETIMES`, `HABIT_NONE`), và CRUD thói quen cá nhân.
  - *Riêng Dev Mode*: chỉnh ngày bắt đầu tuần `week_start`, ngày/giờ giả lập `NOW`, và xem thống kê hiệu chuẩn EWMA M7.
- Chân modal hiện `#inputModalLoadHint` (`ρ %` tải hoặc số lượng mục) và nút `Hoàn tất & Xem lịch` (tự submit form đang sửa dở nếu có).

---

## 3. Modal Chi tiết phiên học (`#blockModal`)

Nguồn: `smartschedule/ui/js/modals.js`, `smartschedule/ui/app.js`.

- **Đầu modal**: badge ngày/giờ/thời lượng, danh mục, tải nhận thức, mức năng lượng sinh học, đếm ngược hạn chót, badge `📌 Đã ghim`.
- **Cụm nút hành động chính**: `#btnQuickCompleteBlock` (`✅ Đã hoàn thành`, tự trừ tỉ lệ thời lượng nếu là việc chia nhiều buổi), `#btnToggleIncompletePanel` (`⏳ Chưa hoàn thành`), `#btnModalTogglePin` (`📌 Ghim / Bỏ ghim`), `#btnModalEditTask`/`#btnModalEditHabit`, `#btnModalDeleteTask`/`#btnModalDeleteHabit`.
- **Tài liệu đính kèm (`#blockAttachmentsSection`)**: hiển thị thẻ tệp + danh sách bước con hoặc đoạn trích.
- **Bảng Chưa hoàn thành (`#incompleteOptionsPanel`) — 2 tab**:
  1. `⏱️ 1. Kéo dài thêm giờ`: 3 nút nhanh `+15`, `+30`, `+60 phút` + ô nhập tự do `#inpOverrunExtra` → gọi `POST /api/overrun`.
  2. `📅 2. Dời sang khung giờ khác`: tự tải **3 gợi ý khung giờ trống AI** (`POST /api/blocks/suggest-moves`, ghi rõ nếu cần `Nới hạn chót`) + bộ chọn ngày/giờ thủ công (`#inpMoveCustomDay` 14 ngày, `#inpMoveCustomTime` bước 15p; kiểm tra giờ quá khứ/qua nửa đêm/trùng ô cũ và tự nới deadline/horizon khi lưu qua `/api/workbench/drop-place`).
- **Chi tiết mở rộng (`<details id="blockModalDetails">`)**:
  - Giải thích lý do xếp lịch (nhân bản hóa tiếng Việt ở User Mode; mã kỹ thuật thô ở Dev Mode).
  - Ô Check-in số phút thực tế cho M7 (`#inpActualMin` + `#btnSubmitCheckin`).
  - Ô đặt lại tổng thời lượng toàn task (`#inpSetTaskDuration` + `#btnSetTaskDuration`, xóa pin cũ và xếp lại).

---

## 4. Modal Xem trước Phương án lịch nháp (`#optionPreviewModal`)

Nguồn: `smartschedule/ui/js/chat-options-workbench.js`.

- Hiển thị lưới lịch 7 ngày gọn (`44px/giờ`, tự chuyển sang tuần chứa phần tử mới), hiển thị giờ ngủ, đệm dậy 15p, sự kiện cố định (đánh dấu `📌 Mới` nếu mới thêm), các khối lịch hiện có làm mờ (`prev-cell-existing`), và các khối đề xuất tô nổi bật (`prev-cell-new` + badge `Mới`), tự cuộn tới khối mới đầu tiên.
- 3 nút: `← Quay lại Chatbot`, `🛠️ Chuyển sang Tự chỉnh thủ công`, `✅ Xác nhận cập nhật vào lịch`.

---

## 5. Bàn Xếp Lịch Thủ Công chia đôi 2/3 + 1/3 (`#manualWorkbenchModal` & `#wbContextMenu`)

Nguồn: `smartschedule/ui/js/chat-options-workbench.js`, `smartschedule/api/chat/schedule_options.py`.

### 5.1 Nửa trái (2/3) — Lịch tương tác gọn (`.wb-left-pane`)
- Thanh điều hướng cửa sổ 7 ngày trượt trong phạm vi 14 ngày (`◀`/`▶` mỗi bước 2 ngày), checkbox `#chkWbShowSleep` (*Hiện 00–06h*), bộ đếm số khối đang *Khóa Highlight*.
- Tất cả khối hiện có mặc định được bật Khóa Highlight (`is-lock-highlighted`).
- Tương tác trên khối: bấm `✏️` đổi tên inline (đồng bộ tên tới mọi phần anh em cùng `task_id` mà vẫn giữ `(Phần X/Y)`), bấm `📌`/`📍` hoặc **Click chuột phải** để khóa/mở khóa, kéo-thả snap 15p sang slot khác hoặc **kéo ngược ra khay phải**.
- **Kiểm tra va chạm phía server (`POST /api/workbench/drop-place`)**: chặn tràn qua `24:00`; nếu va chạm `SLEEP` / `WAKE_BUFFER` / `FIXED_EVENT` / `HIGHLIGHTED_BLOCK` sẽ hiện toast lỗi + **nháy viền đỏ `1.65s` đúng phần tử va chạm** (`_flashCollisionElement`); nếu đè lên khối không khóa, tự đẩy khối đó sang ô trống (tràn quá thì chuyển ra khay phải).

### 5.2 Nửa phải (1/3) — Khay thẻ việc, 7 công cụ inline & Mini-Chat (`.wb-right-pane`)
- **Thanh công cụ khay**: `#btnWbAddBlankCell` (`+ Ô việc` 60p), `#btnWbOpenFixedTool` (`📌 + Cố định/Ngủ`), `#btnWbOpenHabitTool` (`🔁 + Thói quen`), `#btnWbMergeSelected` (`🔗 Gộp (N)` khi chọn `>= 2` ô bằng checkbox hoặc `Ctrl`/`Cmd`/`Shift`+Click).
- **Kéo-thả 2 chiều**: hỗ trợ kéo thẻ từ khay thả lên lịch trái (tự động khóa Highlight) và kéo khối từ lịch trái trả về `#wbRightTrayDropzone`.
- **Menu chuột phải `#wbContextMenu` & nút `⋮` trên thẻ khay (6 lệnh)**:
  1. `✏️ Đổi tên công việc` (`RENAME`)
  2. `✂️ Tách nhỏ ô này (Split)` (`SPLIT`, khi `>= 30p`)
  3. `⏱️ Thay đổi thời lượng` (`RESIZE`)
  4. `📅 Đặt hạn chót` (`DEADLINE`)
  5. `🔗 Gộp N ô đang chọn...` (`MERGE`, khi `>= 2` ô)
  6. `🗑️ Xóa ô này` (`DELETE`)
- **7 Thanh công cụ inline (`.wb-inline-tool-bar`)**:
  1. `RENAME`: đổi tên (`Enter` lưu, `Esc` hủy) kèm pill chọn nhanh thời lượng cho ô mới.
  2. `SPLIT`: chia `2..6` phần 15p đều nhau, giữ nguyên hạn chót, đánh nhãn `(Phần i/k)`.
  3. `RESIZE`: pill `15..120p` + ô số `15–480p` bước 15p.
  4. `DEADLINE`: chọn ngày + giờ thật.
  5. `MERGE`: đặt tên mới, cộng dồn phút, lấy max priority/load và deadline sớm nhất.
  6. `FIXED`: chỉnh giờ ngủ (`>= 6h`) hoặc thêm sự kiện cố định 7 thứ (chống trùng giờ ngủ) và **tự đẩy các khối bị đụng trên lịch ra khay phải** (`_evictCollidingBlocksToTray`).
  7. `HABIT`: tạo thói quen mới đồng thời sinh ngay `freq` thẻ kéo-thả vào khay phải.
- **Mini-Chat tác vụ trực tiếp (`#frmWbMiniChat` → `POST /api/workbench/chat-tool`)**: ra lệnh bằng chữ để tách, gộp, đổi thời lượng, bật/tắt Highlight, trả về khay, đặt vào thứ/giờ cụ thể hoặc tự xếp hết khay — thực thi thẳng vào bàn làm việc.
- **Chân modal**: `Hủy & Quay lại Chat`, `✨ Tự xếp nốt N ô còn lại`, và `💾 Save — Cập nhật vào lịch hiện tại` (khôi phục buffer gốc nếu không đổi thời lượng hoặc tắt double-buffer nếu người dùng đã tự chỉnh tay, giữ các ô còn lại trong khay dưới dạng `TRAY_UNPLACED`).

---

## 6. Thanh & Modal Công việc quá giờ chưa xác nhận (`#unconfirmedPastDrawer` & `#pastConfirmModal`)

Nguồn: `smartschedule/ui/js/past-and-weekly-review.js`, `smartschedule/api/biorhythm_advisor.py`.

- **Tự động đóng băng (`harvestUnconfirmedPastBlocks`)**: khi một khối chưa hoàn thành có `end_slot <= nowSlot` (tắt ở đề mẫu Dev), hệ thống đóng băng khối thành `PAST_UNCONFIRMED` và trừ thời lượng tương ứng khỏi `state.tasks` để solver không tự ý đẩy khối quá khứ đi.
- **Thanh thu gọn `^` màu đỏ (`#unconfirmedPastDrawer`)**: tự ẩn khi trống; khi có việc quá giờ sẽ hiện ở cột phải với 2 nút cho từng việc: `✅ Xong` (ghi log M7) và `⏳ Chưa xong` (lưu `incompletePastLogs` để phân tích cuối tuần + gọi `/api/tasks/reschedule-unconfirmed`).
- **Modal Cứu hộ 2 bước (`#pastConfirmModal`)**:
  - Bước 1: xác nhận đã làm xong hay chưa làm xong.
  - Bước 2 (khi `AUTO_TRY` báo `DEADLINE_CONFLICT` do hết chỗ trước hạn): đưa ra tối đa **3 lựa chọn cứu hộ 1 chạm**:
    1. `EXTEND_TO_EARLIEST_SLOT`: tự nới deadline đến khung giờ sớm nhất xếp vừa (tự bật cửa sổ 14 ngày nếu cần).
    2. `FIT_PARTIAL_BEFORE_DEADLINE`: xếp phần thời lượng còn nhét kịp trước hạn chót (khi còn `>= 15p`).
    3. `OPEN_MANUAL_WORKBENCH`: chuyển thẻ việc vào khay phải của Bàn thủ công.

---

## 7. Modal Cảm nhận tuần Chủ Nhật (`#weeklyBioReviewModal`)

Nguồn: `smartschedule/ui/js/past-and-weekly-review.js`, `smartschedule/api/biorhythm_advisor.py`.

- **Cơ chế chuông `+1` mỗi Chủ Nhật (`syncSundayWeeklyNotification`)**: tự cộng `+1` vào `#weeklyReviewBadge` đúng 1 lần cho mỗi ngày Chủ Nhật duy nhất (lưu `countedSundayKeys`); Dev Mode có thêm nút test `🧪 +1 Chủ Nhật`.
- **4 câu hỏi cảm nhận (`WEEKLY_FEELING_QUESTIONS`)**: buổi tập trung tốt nhất, độ dày/mệt tuần qua, độ dài mỗi ca học, độ vừa vặn thời lượng dự phòng — hỏi từng câu có thanh chấm tiến độ & tự chuyển sau `230ms`.
- **Tổng hợp kết quả**: kết hợp 4 câu trả lời với `completion_logs` (SQLite), `incomplete_past_logs` và `completed_history` để tính lại mức năng lượng theo buổi, hiệu chỉnh `alpha_heavy`/`alpha_light` và `default_work_rhythm`, trình bày kết luận tiếng Việt + thanh nhịp gợi ý; cho chọn `Cứ giữ như cũ` hoặc `👍 Đồng ý, sắp lịch tuần tới như vậy nhé!`.

---

## 8. Modal Trắc nghiệm Nhịp sinh học Spotlight (`#bioQuizSpotlightModal`)

Nguồn: `smartschedule/ui/js/render-biorhythm.js`, `smartschedule/api/biorhythm_advisor.py`.

- Hộp thoại spotlight làm mờ nền hậu cảnh, hỏi lần lượt từng câu trong **6 câu hỏi**: khung giờ tỉnh táo nhất, sức bền tập trung (`LIGHT`/`BALANCED`/`FLOW`), thói quen ước lượng (`RARELY`/`SOMETIMES`/`OFTEN`), cách nghỉ sau lớp cố định, phong cách chạy deadline, và năng lượng sau 21h30.
- Có chấm tiến độ 6 bước, khóa bắt buộc chọn trước khi sang câu, tự nhảy bước sau `240ms`, nút bỏ qua nếu đã làm trước đó, và gửi `/api/biorhythm/quiz-evaluate` cập nhật hồ sơ.

---

## 9. Modal Theo dõi Công việc của bạn (`#taskTrackerModal`)

Nguồn: `smartschedule/ui/js/task-tracker.js`.

- Chỉ hiển thị công việc của người dùng (lọc bỏ toàn bộ sự kiện cố định, lớp học, bữa ăn, giờ ngủ).
- **2 tab**:
  - `⏳ Chưa hoàn thành`: gom tất cả `state.tasks` đang hoạt động (kèm giờ đã xếp / hạn / *Chưa xếp lịch*, danh mục, `📎 N tệp`) và `state.unconfirmedPastBlocks` (badge đỏ `Quá giờ`); có nút `✓ Xong` và `✏️` mở sửa nhanh.
  - `✅ Đã hoàn thành`: lịch sử tối đa 100 công việc đã xong kèm phút thực tế/dự kiến, khung giờ đã làm và nút `🗑️` xóa khỏi lịch sử.

---

## 10. Thanh Live Focus nổi chống trôi giờ (`#liveFocusFloatingBar`)

Nguồn: `smartschedule/ui/js/live-focus-bar.js`.

- Thanh pill cố định giữa đáy màn hình (`z-index: 860`, nền tối tương phản), dùng phép trừ `Date.now()` đơn điệu (`startedAtMs`, `pausedAccumMs`) nên **không bị trôi đồng hồ khi trình duyệt bóp hiệu năng tab nền** và cập nhật từng giây mà không gây `renderAll()`.
- Tự trừ 5 phút nghỉ giải lao cho phiên `>= 50p` (`computeUnbufferedChunkEstimate`), đếm ngược `MM:SS` rồi chuyển sang đếm lố `+MM:SS`, có nút Tạm dừng/Tiếp tục, Hoàn thành (lưu M7, tối thiểu 5p) và Đóng.
- *(Ghi chú thực tế mã nguồn: `ensureLiveFocusController()` đã được nối trong `app.js` và truyền callback `onStartLiveFocus` vào `modals.js`, nhưng hiện chưa có nút bấm khởi chạy Live Focus hiển thị trong giao diện `renderBlockInspectorModal`.)*

---

## 11. Bốn Modal Xác nhận & Thiết lập chuyên biệt khác

1. **Modal Báo sự cố đột xuất (`#disruptionModal`)**: nhập tiêu đề, thứ, giờ bắt đầu–kết thúc, chọn 1 trong 3 chế độ (`LOCAL_INSERTION` Local Repair / `RIPPLE_SHIFT` Ripple Shift / `FULL_REBUILD` Full Rebuild) → gọi `POST /api/repair`, trả về `%` ổn định.
2. **Modal Gợi ý gỡ kẹt quá tải (`#overloadModal`)**: hiển thị tối đa 4 phương án `O1 POSTPONE_LOWEST`, `O2 SHORTEN_TASK`, `O3 ALLOW_SPLIT`, `O4 SKIP_HABIT` từ solver; bấm `👁️ Xem thử` để gọi `/api/overload/preview` hiển thị các khối nét đứt `PROPOSED` ngay trên Lịch chính trước khi đồng ý áp dụng.
3. **Modal Thiết lập nhanh 30 giây (`#onboardingModal`)**: tự mở khi chưa có workspace người dùng và chưa qua onboarding; nhập giờ ngủ (cảnh báo chặn nếu `< 6h`), khung giờ tập trung, thói quen ước lượng → gọi `/api/workspace/init-real-week` khởi tạo tuần thực 14 ngày. Dev Mode có thêm thẻ nạp nhanh lịch mẫu FIT-HCMUS (`preset: "minh"`).
4. **Modal Xóa tất cả lịch (`#clearAllModal`)**: thống kê số lượng task, khối ghim, check-in, lịch cố định và thói quen; có checkbox `#chkClearIncludeFixed` (*Xóa cả lịch cố định & thói quen*, mặc định không tích).

---

[← Phần 3: Bảng Dev, Focus Timer & Hiệu chuẩn](./03_dev_panel_focus_calibration.md) | [Mục lục (README.md)](./README.md) | [Phần 5: Trợ lý Chat AI, Intents & Gatekeepers →](./05_chat_agent_intents_gatekeepers.md)
