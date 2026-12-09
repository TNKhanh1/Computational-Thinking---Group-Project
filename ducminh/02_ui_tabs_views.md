[← Phần 1: Giao diện chung & Tiện ích](./01_ui_shell_navigation_themes.md) | [Mục lục (README.md)](./README.md) | [Phần 3: Bảng Dev, Focus Timer & Hiệu chuẩn →](./03_dev_panel_focus_calibration.md)

# Phần 2: Các Tab & Màn hình chính (7 View Panels)

Nguồn chính: `smartschedule/ui/js/chat-assistant.js`, `render-calendar.js`, `calendar-layout-and-snap.js`, `render-list.js`, `render-biorhythm.js`, `render-weights.js`, `render-benchmark.js`, `render-showcase.js`, và các CSS tương ứng.

---

## 1. Tab 1: Trợ lý xếp lịch (`#viewChat`) & Copilot gắn cạnh Lịch (`#calendarCopilotDrawer`)

Nguồn: `smartschedule/ui/js/chat-assistant.js`, `smartschedule/ui/css/chat.css`.

- **2 kênh hội thoại đồng bộ độc lập (`renderChatWorkspaces`)**:
  - **Chat chính (`#viewChat`, `channel: "main"`)**: giao diện rộng toàn trang với màn hình chào mở đầu (*"Hôm nay bạn muốn sắp xếp lịch trình thế nào?"*).
  - **Copilot bên phải Lịch (`#calendarCopilotDrawer`, `channel: "copilot"`)**: bảng phụ gắn cạnh Lịch tuần, có nút thu gọn `#btnToggleCopilotDrawer` (`⇥`) và nút nổi `#btnExpandCopilotDrawer` (`💬 Mở trợ lý`). Mỗi kênh giữ riêng lịch sử tin nhắn, chế độ gợi ý, bản nháp đang hỏi và tệp chờ gửi.
- **Trạng thái AI & Bộ chọn chế độ**:
  - Badge hiển thị trạng thái thực tế: tên provider (`Gemini` / `DeepSeek`) + model đang hoạt động, cảnh báo `❌ Key lỗi`, hoặc `⚙️ Chế độ Offline (Regex)`.
  - 2 thẻ gợi ý chế độ bật/tắt (`data-suggest-mode`): `ADD_RECURRING` (`🔁 Thêm / Đổi lịch lặp hằng ngày`) và `ADD_TASK` (`📌 Thêm / Chỉnh 1 công việc riêng biệt`), kèm pill chế độ hoạt động cho `MODIFY_HIDDEN` (*🧠 Chỉnh tiêu chí ẩn*) và `ADJUST_DEADLINE` (*⏳ Đổi deadline*) có nút xóa.
  - Pill hiển thị khi đang ở giữa hội thoại hỏi thêm (`Đang bổ sung thông tin cho: ...`) kèm nút `✕ Hủy` (`data-cancel-pending-draft`).
- **Bộ soạn thảo & Đính kèm đa tệp**:
  - Nút `📎` (`data-chat-attach-trigger`) nhận nhiều tệp `.ics,.txt,.md,.pdf` và toàn bộ khung soạn thảo là vùng kéo-thả (`[data-chat-dropzone]`, hiệu ứng `.is-drag-over`).
  - Tệp `.ics` được định tuyến nhập thẳng vào lịch (`onImportIcsFile`); các tệp `.pdf`/`.md`/`.txt` vào khay xem trước có nút gỡ từng tệp (`data-remove-attachment`) để gửi kèm prompt.
  - Ô nhập tự giãn chiều cao (`36–130px`), `Enter` gửi / `Shift+Enter` xuống dòng, hỗ trợ bộ gõ tiếng Việt (IME), tự bảo toàn chữ đang gõ, vị trí con trỏ và cuộn dính đáy thông minh khi re-render.
- **Các thành phần hiển thị bên trong bong bóng AI (`_renderMessageBubble`)**:
  1. **Thẻ Phương án lịch (`_renderProposalBundle`)**:
     - Hiển thị 1–3 phương án (`Phương án N`), `badge_vi` (nếu có), các dòng thay đổi `changes_vi` định dạng in đậm, nút `👁️ Xem trước` (`data-preview-opt-id`) mở `#optionPreviewModal`, nút `✓ Chọn ngay` (`data-accept-opt-id`) có logic gộp thông minh khi lịch gốc vừa thay đổi (`handleAcceptChatOption`).
     - Chân thẻ có nút `🔄 Đề xuất thêm 1–3 option khác` (`data-regen-options-msg`, 0 lần gọi LLM) và `🛠️ Tự chỉnh thủ công` (`data-open-workbench-msg`).
     - Hỗ trợ trạng thái `SUPERSEDED` (đã thay thế) và `ACCEPTED` (kèm nút `↩ Hoàn tác` `data-undo-accepted-option`).
  2. **Thẻ Checklist tài liệu đính kèm (`attachmentPlan`)**: hiện hộp kiểm từng bước (`data-doc-plan-chk`), nhãn thứ tự `Sau #idx`, nhãn tải nhận thức, ô chỉnh số phút bước nhảy 15p (`data-doc-plan-dur`), ô chọn ngày hạn (`data-doc-plan-date`), và nút `✨ Xếp lịch các bước đã chọn` (`data-commit-doc-plan`); đổi thành banner xác nhận màu xanh sau khi nạp.
  3. **Thẻ Tóm tắt tài liệu (`attachmentDigest`)**, **Thông báo thích ứng tuần mới (`preference_shifts`)**, **Cảnh báo việc chưa xếp**, **Thẻ lỗi engine**.
  4. **Chip trả lời nhanh & Sửa xung đột (`data-chat-chip-prompt`)**: chuyển sang `✅ Đã áp dụng phương án xử lý xung đột` khi giải quyết xong.
  5. **Nút hành động sau lệnh (`data-chat-post-action`)**: `OPEN_CALENDAR` (tự ẩn khi đang ở Calendar), `OPEN_TASK_TRACKER_FINISHED`, `OPEN_TASK_TRACKER_UNFINISHED`.
  6. **Thành phần chỉ hiện ở Developer Mode**:
     - **Thinking Stage (`_renderThinkingStage`)**: thẻ `<details open>` gồm tiêu đề, badge thuật toán được chọn, 3 bước suy luận (Ngữ cảnh → Chọn thuật toán & loại bỏ nhóm mù năng lượng → Kết quả), danh sách `Pattern → Quy tắc Logic Tất định`, và thẻ thuật toán bị loại vs được chọn.
     - **Hidden Parameter Debug Card (`_renderHiddenParamDebugCard`)**: mã SHA-256 10 ký tự, `preferred_window`, cường độ `L` & `P`, Fallacy Buffer (`raw → planned ×mult`), Split vs Atomic, DAG `depends_on`, `avoid_windows`.
     - **Nhãn Engine tag**: tên model Gemini/DeepSeek hoặc mã lỗi Offline.
  *(Ghi chú kỹ thuật: helper `_renderEdgeCaseCard` và handler cho `OVERLOAD_OPTION`/`PROMPT`/`DISMISS` đã được viết trong `chat-assistant.js`, tuy nhiên chưa được nội suy trực tiếp vào template return của `_renderMessageBubble`.)*

---

## 2. Tab 2: Lịch Trình Tuần (`#viewCalendar`)

Nguồn: `smartschedule/ui/js/render-calendar.js`, `calendar-layout-and-snap.js`, `calendar.css`.

### 2.1 Lưới thời gian & Phạm vi động
- Hiển thị `1 / 3 / 5 / 7` ngày (`HOUR_HEIGHT = 58px/giờ`, góc trên `GMT+7`, cột giờ `HH:00`); tự giới hạn tối đa 3 ngày trên màn hình `< 768px`.
- Tự động mở rộng cửa sổ hiển thị lên `14 ngày` nếu có khối việc rơi vào ngày `>= 7`.
- **Thu gọn giờ ngủ thông minh (`state.hideSleepHours`)**: tính qua `computeVisibleCalendarHourRange` — ẩn các giờ ngủ thuần túy nhưng luôn tự giữ mở khung giờ nào có sự kiện cố định, khối việc hoặc `unconfirmedPastBlocks` nằm đè.

### 2.2 Bảy (7) thanh thông báo & dải thu gọn ngữ cảnh
1. **Banner cập nhật mới hoàn tất (`#calendarFinalizedBanner`)**: hiện 8 giây sau khi Chat/Copilot chốt lịch (`diffFresh`), đếm `X khối mới · Y khối đã chuyển chỗ`, nút `#btnDismissFinalized` (*Đã hiểu*), và tự cuộn mượt tới khối `.cal-block-enter` / `.cal-block-moved` đầu tiên.
2. **Banner Edge Case**: `DEADLOCK` (`🚨 Lịch bị kẹt / Trùng hạn chót` + nút `#btnOpenOverloadRescueFromBanner` *Xem hướng gỡ rối*) hoặc `PAST_TIME` (`⏰ Thời gian đặt lịch đã qua`).
3. **Banner Tuần ngoài kế hoạch (`.out-of-plan-banner`)**: hiện khi chuyển sang tuần chưa nằm trong cửa sổ lập lịch (lịch cố định/thói quen lặp vẫn hiển thị), có nút `#btnBackToPlanWeek` (*← Về tuần đang lập lịch*) và `#btnPlanViewedWeek` (*Lập kế hoạch cho tuần này*).
4. **Banner Khối việc ngoài khung đang xem (`#calendarOffscreenBlocksBanner`)**: báo khi có khối trong kế hoạch rơi vào các ngày đang ẩn (vd: tuần sau) kèm nút `#btnJumpToOffscreenBlocks` (*Xem ngay →*).
5. **Banner Xem trước Gỡ quá tải What-If**: hiện khi `state.overloadPreview` bật, vẽ các khối đề xuất nét đứt kèm nút `#btnApplyOverloadPreview` (*Áp dụng phương án*) và `#btnCancelOverloadPreview` (*Hoàn tác*).
6. **Dải thu gọn Việc chưa xếp được (`.unplaced-collapsible-strip`)**: đóng/mở qua `#btnToggleUnplaced`, hiển thị số lượng `Chưa xếp được (N)`, nút `#btnOpenOverloadRescue` (*Gợi ý gỡ kẹt nhẹ nhàng*), và từng chip việc kèm `✏️ Sửa` / `🗑️ Xóa`.
7. **Dải thu gọn Việc quá hạn (`.past-due-strip`)**: tách riêng các việc `PAST_DUE` / `DEADLINE_IN_PAST`, nút `#btnJumpToDueWeek` (*← Về tuần có hạn*), và từng chip với `✓ Xong` / `✏️ Sửa` / `🗑️ Xóa`.

### 2.3 Thanh trượt ngày (Scrubber Bar) & Các lớp trên lưới
- **Scrubber Bar**: nút lùi/tiến 1 ngày (`#btnScrubPrev` / `#btnScrubNext`), thanh trượt `#calScrubberRange` (`0..horizonDays-1`) tối ưu mượt bằng `requestAnimationFrame`, hiển thị ngày hôm nay & khoảng đang xem, nút `#btnJumpToday` (*Về hôm nay*).
- **Tiêu đề cột ngày (`.cal-day-head`)**: số ngày, thứ tiếng Việt, trạng thái `Hôm nay`/`Đã qua`/`out-of-plan`, và **Thanh đo tải ngày `.load-meter` (Dev Mode)** hiển thị tổng phút `Lớp + Tự học` so với trần `540p` (vàng `>= 420p`, đỏ `> 600p`).
- **Các lớp nội dung**:
  - **Nền nhịp sinh học**: các ô giờ tô màu `energy-1` / `energy-2` / `energy-3` khi `state.showEnergyBackdrop = true`.
  - **Giờ ngủ (`.cal-event.sleep`)** và **Đệm hồi phục 15 phút sau thức dậy (`.cal-event.wake-buffer`, `☀️`)** (tự mờ `past-routine-dim` khi đã qua).
  - **Sự kiện cố định**: `.fixed-class`, `.fixed-meal`, `.fixed-other` chia làn song song tự động cùng các khối học (`computeDayOverlapLanes`).
  - **Khối công việc (`.task-block`)**: gộp cả khối lịch sống và `unconfirmedPastBlocks`; màu 3 mức tải (`load-1/2/3`), chế độ thu gọn (`is-compact-15m`, `is-short-block`), các trạng thái (`state-past-unconfirmed`, `state-past`, `state-now`, `state-pinned is-lock-highlighted`, `state-proposed`, `cal-block-enter`, `cal-block-moved`), nhãn trạng thái (`Chưa xác nhận`, `Đang làm`, `Mới thêm`, `Đã dời`, `Xong`, `Ghim`, `📎 N tệp`), nhãn kỹ thuật Dev Mode (`.dev-hidden-param-badge`), và nút ghim inline `📌`/`📍` (`data-cal-pin-btn`).
  - **Vạch thời gian hiện tại (`.now-line`)**: đường kẻ ngang màu đỏ + pill `HH:MM` (hoặc nét đứt xám `Mẫu · HH:MM` trong đề mẫu Dev).

### 2.4 Tương tác trực tiếp & Kéo-thả Snap 15 phút
- **Click trái**: mở `#pastConfirmModal` nếu là khối quá giờ chưa xác nhận; ngược lại mở `#blockModal`.
- **Click nút `📌` hoặc Click chuột phải (`contextmenu`)**: bật/tắt khóa Highlight (Pin).
- **Kéo-thả HTML5**:
  - Khi bắt đầu kéo (`dragstart`), tính trước mặt nạ chiếm chỗ O(1) (`buildSlotOccupancyMasks`) gồm giờ ngủ, đệm dậy 15p, lịch cố định, khối ghim (`SLOT_LOCKED`) và khối chưa ghim (`SLOT_SOFT`).
  - Khi rê chuột (`dragover`), quy đổi tọa độ Y sang slot 15 phút (`computePointerQuarterSlot`) và hiện khung bóng `.cal-snap-ghost` theo 3 trạng thái: `VALID` (`📌 HH:MM–HH:MM`), `DISPLACES_STUDY` (`⚡ HH:MM–HH:MM (đẩy ô khác)`), `BLOCKED_HARD` (`🚫 HH:MM–HH:MM`).
  - Khi thả (`drop`), gửi server xác thực và thực thi; nếu va chạm cứng sẽ nháy viền đỏ đúng đối tượng chặn.
- **Chú giải màu sắc (`.calendar-legend`)** ở chân lịch.

---

## 3. Tab 3: Danh Sách Việc (`#viewList`)

Nguồn: `smartschedule/ui/js/render-list.js`.

Gồm **3 sub-tab** có badge đếm số lượng (`[data-list-cat-tab]`):

1. **`📋 Danh sách nhiệm vụ` (`tasks`, mặc định)**:
   - **6 bộ lọc pill (`[data-list-filter]`)**: `all` (*Tất cả nhiệm vụ*), `unplaced` (*Chưa xếp được (N)*), `today` (*Hôm nay*), `future` (*Sắp tới*), `past` (*Đã xong (N)*), `warning` (*Có cảnh báo* — gồm các khối bị phê bình ICEE hoặc việc nặng L3 rơi vào giờ năng lượng thấp E1).
   - **Thanh công cụ**: checkbox `#chkListSleep` (*Hiện giờ ngủ*) và ô tìm kiếm tức thì `#inpListSearch` (tìm theo tên, danh mục, lý do, ngày hạn; giữ nguyên focus và vị trí con trỏ khi gõ).
   - **Khu vực Lịch sử hoàn thành (`#listCompletedSection`)** (khi chọn lọc `past`): hiện badge `Đã hoàn thành`, thời lượng, giờ đã làm và nút xóa (`data-list-del-completed`).
   - **Khu vực Việc chưa xếp (`#listUnplacedSection`)**: tổng hợp từ `unplaced_tasks` + task thiếu khối trên lịch, kèm nút `✏️ Sửa` và `🗑️ Xóa`.
   - **Danh sách gộp theo ngày (7–14 ngày)**:
     - Tiêu đề ngày hiển thị số phiên (User Mode) hoặc tổng tải `Lớp + Tự học / 540p` (Dev Mode).
     - Click vào dòng việc học để mở Modal `#blockModal`; hiển thị nhãn thời gian (`Đang diễn ra` / `Đã qua` / `Sắp tới`), danh mục, `📎 N tệp`, `Xong Xm`, `Cần chú ý`, nút xóa, và thông số Dev (`L{load}`, `Peak E3`, `reasonSummary`).
     - **Tự động chèn dòng `☕ Nghỉ giải lao ngắn` (15p)** ngay sau các khối có `load === 3` hoặc `duration >= 90p` khi khoảng tiếp theo trống.
2. **`🔁 Thói quen` (`habits`)**:
   - **4 mẫu thêm nhanh 1 chạm**: `🏃 Chạy bộ · 3×45p`, `📖 Đọc sách · 4×30p`, `🌐 Ngoại ngữ · 5×30p`, `🧘 Thiền · 7×15p`.
   - Form tạo/sửa/xóa inline (`#frmListHabit`): tên, buổi ưu tiên (`MORNING`/`AFTERNOON`/`EVENING`/`ANYTIME`), số buổi/tuần (`1–7`), thời lượng (`15–180p` làm tròn 15p).
3. **`📌 Lịch cố định` (`fixed`)**:
   - Form chỉnh nhanh giờ ngủ (`#inpListSleepStart`, `#inpListSleepEnd`, hiển thị số giờ/đêm).
   - Nút `📥 Nhập lịch .ics` (`#btnTriggerListIcs`).
   - Form tạo/sửa/xóa sự kiện cố định inline (`#frmListFixed`): tên, danh mục (`ACADEMIC_CLASS`, `MEAL`, `WORK`, `PERSONAL`), giờ bắt đầu–kết thúc, 7 ô tích chọn thứ trong tuần.

---

## 4. Tab 4: Nhịp Sinh Học (`#viewBiorhythm`)

Nguồn: `smartschedule/ui/js/render-biorhythm.js`, `smartschedule/ui/css/biorhythm.css`.

- **Thanh nút nhanh trên cùng**: `🌅 Sáng sớm` (áp dụng nhanh chronotype `MORNING`), `🌙 Cú đêm` (`EVENING`), `⚙️ Thói quen` (mở tab Thói quen trong `#inputModal`), `Xem lịch tuần`.
- **Thẻ 1 — Khởi chạy Trắc nghiệm 6 câu (`#bioQuizHeroBanner`)**: nút `#btnOpenBioQuizSpotlight` (`🚀 Bắt đầu` hoặc `🔄 Làm lại` dựa trên `bioQuizCompletedOnce`) mở Modal Spotlight `#bioQuizSpotlightModal`.
- **Thẻ 2 — Hồ sơ học tập bằng ngôn ngữ đời thường & Bộ chỉnh trực tiếp (`#bioQuizSummarySection`)**:
  - Badge `Đã cá nhân hóa` / `Mặc định` + tiêu đề tổng kết (`Hợp học nhất: ...`).
  - **4 thanh tâm trạng theo buổi**: `Buổi sáng`, `Buổi trưa – chiều`, `Buổi tối`, `Đêm muộn` kèm % và mức đánh giá (`Rất hợp` >= 82%, `Thoải mái` >= 62%, `Nghỉ nhẹ`).
  - **6 thẻ tóm tắt**: Khung giờ vàng, Trừ hao thời gian (quy đổi `1 giờ → Xh Yp`), Nhịp mỗi ca, Tiến độ hạn chót, Nghỉ sau giờ học, Giờ ngủ đêm.
  - **Form chỉnh trực tiếp hệ số (`#bioProfileEditorSection`)**: hiển thị badge sống `#bioAlphaCoeffBadge` (`×α_light · ×α_heavy`) và `#bioProfileSleepBadge` (cảnh báo đỏ nếu `< 6h`); cho sửa giờ ngủ, `focus_preference`, `estimate_habit`, `default_work_rhythm`, `pacing_style`, `recovery_style` và bấm `#btnSaveUserProfile` (tự động cập nhật `COGNITIVE_LOAD` + `energy_profile` + `bio_quiz_meta`).
  - **Dải chip phụ trợ**: năng lượng sau 21h30, cửa sổ lập lịch (7/14 ngày), chip từng Bữa ăn (`data-bio-edit-fixed`) và chip từng Thói quen (`data-bio-edit-habit`, hiện cả `avoid_days`) bấm để sửa ngay.
- **Thẻ 3 — Biểu đồ Sóng Năng Lượng 24 Giờ SVG (`.bio-wave-card`, `_build24hWaveSvg`)**:
  - Đồ thị SVG `960×162` vẽ đường cong Bézier mượt qua 49 điểm nửa giờ kèm dải tô giờ ngủ và chấm mốc các bữa ăn trong ngày.
  - **Tương tác trực tiếp**: bấm vào 1 trong 4 vùng buổi (`Đêm 00–06h`, `Sáng 06–12h`, `Chiều 12–18h`, `Tối 18–24h`) để xoay vòng mức tỉnh táo `1 → 2 → 3 → 1` (`Nghỉ nhẹ` / `Vừa phải` / `Rất tỉnh táo`) và xếp lại lịch ngay lập tức.

---

## 5. Tab 5 (Dev Mode): Trọng số & Hệ số Thuật toán (`#viewWeights`)

Nguồn: `smartschedule/ui/js/render-weights.js`.

- **4 thẻ KPI**: `ρ_deadline` (cảnh báo vàng >80%, đỏ >100%), `ρ_total`, chế độ đệm phòng vệ (`buffer_mode`, `α_light`, `α_heavy`, `estimate_habit`), và thông số cửa sổ lập lịch (`horizon_days`, `horizon_slots`, `now_slot`, `free_slots`).
- **Bảng đường cong sinh học (Table 2A)**: 4 buổi với nhãn `3 · Peak`, `2 · Vừa`, `1 · Thấp`.
- **Bảng trọng số đầu vào từng việc 9 cột (Table 1)**: Tên/ID/Danh mục, `Gốc × α → Planned (slots)`, `P / Load`, `Hạn chót · Slack · DAG↓`, `Urgency (SCORED)`, `Smith (WSPT)`, `Dyn. Slack (LST)`, `EDF Key`, và `Khung giờ / Chia phiên`.
- **Bảng hằng số sống từ `config.py` (Table 2B)** & **Từ điển công thức có ô tìm kiếm lọc trực tiếp (`#inpWeightsGlossaryFilter`)**.

---

## 6. Tab 6 (Dev Mode): Chấm điểm Tất cả Thuật toán (`#viewBenchmark`)

Nguồn: `smartschedule/ui/js/render-benchmark.js`.

- Chạy `POST /api/benchmark-all` chấm điểm toàn bộ 6 thuật toán trên cùng đầu vào bằng `Testing_System.ScheduleEvaluator` và lưu cache `0ms`.
- **Bảng xếp hạng từ điển 14 cột**: Hạng (`#lexicographic_rank`), Thuật toán (bấm để nhảy thẳng sang lịch của thuật toán đó trong `0ms`), `Verdict`, `(G1)`, `P1.1%`, `Shk25%`, `Rec%`, `Adv / Pk%`, `<10h%`, `Crn (d/a/m)`, `Ctx / Bch`, `Hab / Prf%`, `SJL / Std`, `ms & ICEE`.
- **Hàng con mở rộng ICEE (`.icee-row`)**: hiển thị lý do Verdict tiếng Việt và từng phê bình chi tiết (mức độ, trụ cột, tóm tắt, lý do, đề xuất sửa và `paper_reference`).
- **Phụ lục đối chiếu Dev**: 11 tầng thứ tự ưu tiên từ điển (`Gate #0 → Criterion #11`), Từ điển cột & trường JSON có ô tìm kiếm (`#inpGlossaryFilter`, kèm ngưỡng CRITICAL/WARNING và tác động sinh viên), và định nghĩa 5 nhãn Verdict.

---

## 7. Tab 7 (Dev Mode): Bảng so sánh 7 Bộ Test Nổi bật (`#viewShowcase`)

Nguồn: `smartschedule/ui/js/render-showcase.js`, `smartschedule/api/test_showcase.py`.

- Tự động nạp lần lượt 7 đề test phân kỳ (`GET /api/test-showcase` rồi `GET /api/test-showcase/{i}`) với bộ đếm tiến độ `Đang chạy done/total...`.
- **Mỗi thẻ đề (`.sc-case`) gồm**:
  - Thông tin đề (`source`, `focus`, `id`, `seed`, độ chặt `ρ`, số task/habit/pinned, giải thích `why`).
  - Nút `↻ Chạy lại` (`refresh=true`, bỏ cache server) và nút `Nạp đề vào lịch` (nạp thẳng bộ test vào không gian Lịch chính).
  - **Bảng so sánh 16 cột (`.sc-table`)**: Hạng, Thuật toán, Verdict, `P1.1%` (↑), `Shk25%` (↑), `Nghỉ%` (↑), `Chuỗi` (↓), `Đỉnh%` (↑), `Ngược` (↓), `<10h%` (↓), `MaxNgày` (↓), `Ctx` (↓), `SJL` (↓), `Std` (↓), `ms`, và `Thẻ` (`N🟥` / `M🟨` / `Sạch`). Tự động tô xanh ô tốt nhất (`.sc-best`) và tô đỏ ô tệ nhất (`.sc-worst`) trên các cột có phân kỳ.
  - **Bảng giải thích sinh tự động từ số liệu server (`.sc-explain`)**: tóm tắt hạng #1, câu giải thích từng thuật toán, các tầng từ điển phân định (`decisive_levels`), so sánh từng cặp hạng kề nhau (`pairs`), và biên độ chênh lệch lớn nhất (`spread`).
- **Chú giải thu gọn (`<details class="sc-legend">`)** giải thích chiều tối ưu, thẻ đỏ/vàng, và ghi chú ổn định thời gian chạy.

---

[← Phần 1: Giao diện chung & Tiện ích](./01_ui_shell_navigation_themes.md) | [Mục lục (README.md)](./README.md) | [Phần 3: Bảng Dev, Focus Timer & Hiệu chuẩn →](./03_dev_panel_focus_calibration.md)
