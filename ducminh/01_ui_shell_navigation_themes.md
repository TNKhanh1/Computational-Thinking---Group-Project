[← Mục lục (README.md)](./README.md) | [Phần 2: Các Tab & Màn hình chính →](./02_ui_tabs_views.md)

# Phần 1: Giao diện chung (App Shell), Điều hướng, Theme & Tiện ích toàn cục

Nguồn chính: `smartschedule/ui/index.html`, `smartschedule/ui/app.js`, `smartschedule/ui/js/state.js`, `smartschedule/ui/js/api.js`, `smartschedule/ui/js/utils.js`, `smartschedule/ui/js/modals.js`, `smartschedule/ui/js/undo-history.js`, và hệ thống CSS (`tokens.css`, `app.css`, `shell.css`, `calendar.css`, `chat.css`, `biorhythm.css`, `workbench.css`, `dev-panel.css`, `onboarding.css`) cùng ảnh nền trong `smartschedule/ui/assets/`.

---

## 1. Khung tài liệu & Kiến trúc CSS nền

- **Ngôn ngữ & Theme mặc định**: `<html lang="vi" data-theme="botanical">`, favicon SVG nội tuyến chữ `SS` trên nền `#2e6f40`.
- **Kiểu chữ**: Google Fonts `Plus Jakarta Sans` và `Inter` (400/500/600/700), bật Open oval zero (`font-feature-settings: "zero" 0`) và số thẳng hàng cho chỉ số (`.mono`).
- **CSS dạng mô-đun (`app.css`)**: nạp `tokens.css` trước, sau đó `app.css` import 7 module chuyên biệt (`shell.css`, `dev-panel.css`, `calendar.css`, `chat.css`, `onboarding.css`, `biorhythm.css`, `workbench.css`).

---

## 2. Thanh tiến độ hoàn thành trong ngày (Sticky Daily Progress Strip)

- **Phần tử**: `#dailyProgressStrip` (`role="region"`, `position: sticky; top: 0; z-index: 65`, chiều cao `--progress-strip-h: 32px`), luôn hiển thị phía trên Topbar.
- **Chức năng (`renderDailyProgressBar`)**:
  - Tự động tính tổng phiên đã hoàn thành hôm nay (cộng cả `completedBlocks` lẫn `completedHistory` khớp ngày/thứ hôm nay) trên tổng phiên hôm nay (gồm các khối chưa xong và `unconfirmedPastBlocks` của hôm nay).
  - Hiển thị tóm tắt trạng thái tiếng Việt động, thanh tiến độ `0–100%` (`role="progressbar"`), nhãn phần trăm.
  - Nút pill bấm được `#btnStripOpenTaskTracker` (`📋 Việc của bạn: U chưa xong · F đã xong`), phát sự kiện `smartschedule:open-task-tracker` để mở ngay Modal `#taskTrackerModal`.
  - Tự cập nhật mỗi khi `renderAll()` chạy và theo nhịp đồng hồ thực (`updateLiveNowIndicatorInPlace()`).

---

## 3. Thanh tiêu đề trên cùng (Topbar) & Các Popover điều khiển

### 3.1 Cụm bên trái (`.brand-group`)
- **`#btnToggleLeftSidebar`**: nút hamburger đóng/mở thanh điều hướng trái (`#leftNavSidebar.collapsed`, `body.left-sidebar-open`, `aria-expanded`).
- **`#btnBrandHome`**: nút logo thương hiệu (`SS` + **SmartSchedule**), hỗ trợ click chuột và bàn phím (`Enter`/`Space`), đưa người dùng về màn hình `#viewChat`. Chứa badge `#activeSuiteBadge.dev-mode-only` hiển thị `state.suiteLabel` khi ở Developer Mode.
- **Cụm điều hướng tuần `#topbarWeekPill.calendar-context-only`** (hiện trong view `calendar`/`list` hoặc khi bật Dev Mode):
  - `#btnWeekToday` (**Hôm nay**): đặt lại `viewWeekOffset = 0`, nhảy `scrubberStartDay` về chỉ số ngày hôm nay và chuyển sang view `calendar`.
  - `#btnWeekPrev` / `#btnWeekNext`: lùi/tiến tuần chỉ ở tầng hiển thị (`viewWeekOffset ± 1`), không kích hoạt xếp lại lịch.
  - `#txtWeekRange.mono`: hiển thị khoảng ngày `DD/MM – DD/MM/YYYY`.

### 3.2 Cụm tab chuyển chế độ giữa Topbar (`.view-tabs.dev-mode-only`)
- Ẩn hoàn toàn đối với người dùng thông thường; chỉ hiện khi `body.app-developer-mode` bật.
- Gồm 4 tab (`[data-view-tab]`): `chat` (**Trợ lý Chat**), `calendar` (**Lịch**), `list` (**Danh sách**), `biorhythm` (**Nhịp sinh học**).

### 3.3 Cụm hành động bên phải (`.topbar-actions`)
1. **Popover phạm vi hiển thị Lịch (`#calendarRangeAnchor.calendar-context-only` → `#btnToggleCalendarRange` / `#calendarRangePopover`)**:
   - Nhãn động `#txtCalendarRangeLabel` (vd: `Tuần (7 ngày)`, `Theo ngày · T2 02/11`, `3 ngày · từ T4 04/11`).
   - 4 lựa chọn số ngày (`[data-range-days]`): `1` (Theo ngày), `3` (3 ngày), `5` (5 ngày), `7` (Cả tuần).
   - Dải chip chọn ngày bắt đầu (`[data-range-start-day="0..horizon-1"]`, 7 hoặc 14 chip `T2 DD/MM`).
   - Bộ chọn ngày neo đầu tuần `#inpRangeWeekStart.dev-mode-only` (`type="date"`, chỉ Dev Mode): đổi `planning_week_start`, xóa cache, giải lại và lưu.
2. **Nút Cảm nhận tuần (`#btnWeeklyBioReview.chat-or-calendar-only`)**:
   - Chỉ hiện trên tab `chat` và `calendar`. Nhãn `🔔 Cảm nhận tuần` kèm badge đỏ `#weeklyReviewBadge.mono` (ẩn khi bằng 0). Bấm để mở `#weeklyBioReviewModal`.
3. **Nút Xóa chat (`#btnTopbarClearChat.chat-or-calendar-only`)**:
   - Nhãn `🧹 Xóa chat`. Xóa luồng `copilot` khi đang ở view `calendar`, ngược lại xóa luồng `main`. Giữ nguyên mọi công việc & lịch đã xếp; tự vô hiệu hóa khi luồng đang trống.
4. **Nút Sửa thủ công (`#btnOpenManualWorkbench.chat-or-calendar-only`)**:
   - Nhãn `🛠️ Sửa thủ công`. Mở Bàn xếp lịch thủ công `#manualWorkbenchModal`.
5. **Nút Thêm việc nhanh (`#btnOpenQuickAddTask.btn-primary`)**:
   - Nhãn `+ Thêm việc`. Mở `#quickAddTaskModal` và focus tự động vào `#inpQuickTaskTitle`.
6. **Popover Đổi chủ đề (`#btnToggleTheme` + `#themePopover`)**:
   - Cho phép chuyển 1 chạm giữa 3 giao diện (`[data-set-theme]`): `botanical`, `light`, `dark`. Lưu vào `localStorage["smartschedule_theme"]`, cập nhật `document.documentElement[data-theme]` và hiển thị toast xác nhận.
7. **Popover Cài đặt & Lưu xuất (`#btnToggleSettings` + `#settingsPopover`)**:
   - **Mục 1 — Hiển thị lịch**:
     - Cửa sổ lập lịch: `#btnHorizon7` (`7 ngày`) / `#btnHorizon14` (`14 ngày`) — cập nhật `commitments.horizon_days`, xóa cache, xếp lại và lưu.
     - Ẩn khung giờ ngủ: `#chkSettingHideSleep` (mặc định bật) + nhãn động `#lblSettingHideSleep` (`Ẩn khung giờ ngủ (HH:MM–HH:MM)`).
     - Chỉnh giờ ngủ trực tiếp (`.settings-sleep-row`): hiển thị gợi ý `#lblSettingSleepHint`, hai ô `#inpSettingSleepStart` & `#inpSettingSleepEnd`, nút `#btnSaveSettingSleep` (**Lưu**). Kiểm tra định dạng `HH:MM`, cưỡng chế tổng ngủ từ `6h` (360 phút) đến `16h` (960 phút), lưu Undo trước khi áp dụng.
     - Công tắc **Smart Triage** (`#chkSettingSmartTriage` — *Tự xếp liền khi ép giờ làm cụ thể*, lưu `localStorage["smartschedule_smart_triage"]`, mặc định bật): bật gửi `propose_options: "SMART"`, tắt gửi `propose_options: true` (luôn đưa 3 phương án).
     - Checkbox ẩn `#chkSettingEnergy.sr-only` (đồng bộ `state.showEnergyBackdrop`).
     - Nút `#btnOpenDisruption` (`⚡ Báo bận đột xuất`) → mở `#disruptionModal`.
   - **Mục 2 — AI Chatbot (`#aiConfigSettingsSection`)**:
     - Nhãn trạng thái `#txtGeminiKeyStatus` (hiện nhà cung cấp + model đang chạy, chế độ Offline Regex hoặc báo lỗi Key màu đỏ).
     - Select `#selAiProvider`: `gemini` (*Gemini - Google AI Studio*) hoặc `deepseek` (*DeepSeek - api.deepseek.com*), lưu `localStorage["smartschedule_ai_provider"]`.
     - Ô mật khẩu `#inpGeminiApiKey` (lưu `localStorage["smartschedule_gemini_key"]` hoặc `smartschedule_deepseek_key`).
     - Nút `#btnSaveGeminiKey` (**Lưu Key**, gửi `POST /api/chat/config` để xác thực trên server, có cờ chống bấm đúp `_savingGeminiKey`) và `#btnClearGeminiKey` (**Xóa**, gỡ key và chuyển về Offline).
   - **Mục 3 — Lưu & Xuất lịch (`#exportPopover`)**:
     - Lưới 2×2: `#btnSaveSqlState` (**Lưu lịch** → `PUT /api/state`), `#btnExportIcs` (**Xuất .ics**), `#btnExportCsv` (**Xuất .csv**), `#btnExportJson` (**Xuất .json**) — tải file `smartschedule_<solver>.<fmt>` qua `POST /api/export/<fmt>`.
     - Nhập `.ics`: `#btnSettingsImportIcs` (`📅 Nhập .ics`) kích hoạt `#inpSettingsIcsFile`, gọi `POST /api/import/ics`, đẩy Undo snapshot, thêm sự kiện cố định & công việc, ghi tin nhắn thông báo vào chat, xếp lại và lưu.
     - `#btnClearAllChats` (`🧹 Xóa lịch sử trò chuyện`): dọn sạch cả `chatMessages` lẫn `copilotMessages`, bản nháp và tệp chờ, giữ nguyên lịch.
     - `#btnClearAllSchedule.btn-danger` (`Xóa tất cả lịch…`): thống kê số lượng vào `#clearAllSummary` và mở `#clearAllModal`.
     - `#btnResetRealWeek` (`🔄 Đặt lại tuần hiện tại (Real-time)`): gọi `initRealTimeEmptyWeek({ keepProfile: true, resetStorage: true, notify: true })`.
     - `#btnResetState.dev-mode-only` (`Đặt lại về lịch mẫu`): nạp preset `"minh"` (chỉ hiện ở Dev Mode).
8. **Nút Bảng Dev (`#btnToggleDevPanel.dev-mode-only`)**:
   - Đóng/mở `#devSidePanel`, kèm chấm màu `#devToggleDot` phản ánh Verdict hiện tại.

---

## 4. Thanh điều hướng bên trái (`#leftNavSidebar`) & Thẻ quy tắc nổi

- **4 nút không gian làm việc (`[data-view-tab]`)**:
  1. `#navBtnChat` (`chat`): `💬 Trợ lý xếp lịch` *(mặc định khi mở app)*
  2. `#navBtnCalendar` (`calendar`): `🗓️ Lịch Trình Tuần`
  3. `#navBtnList` (`list`): `📋 Danh Sách Việc`
  4. `#navBtnBiorhythm` (`biorhythm`): `🌿 Nhịp Sinh Học`
- **Khu vực chân Sidebar (`.left-nav-footer`)**:
  - **2 hàng trợ giúp `?` gắn thẻ nổi `#scheduleRulesFloatingCard` (`role="tooltip"`, `z-index: 880`)**:
    1. `#btnScheduleRulesHelp` (*Quy tắc hiện tại*): sinh HTML động `buildUltraShortRulesHtml()` tổng hợp giờ ngủ (≥6h), đệm 15p sau thức dậy (`getWakeBufferSegmentsForDay`), số lịch cố định & ô đang khóa, quy tắc nghỉ 15p / giãn cách 30p giữa 2 việc nặng, trần tải ngày (tối đa 2 việc nặng, giới hạn giờ học), giờ vàng sinh học và hệ số trừ hao (`1h → Xh`).
    2. `#btnHighlightRulesHelp` (*Cơ chế Highlight cell*): sinh `buildHighlightMechanismHelpHtml()` giải thích khác biệt giữa ô Highlight (đã khóa/ghim) vs không Highlight (linh hoạt), cơ chế chặn va chạm vs tự đẩy, và mặc định tại Lịch tuần (mở khóa) vs Bàn thủ công (khóa sẵn các khối hiện có).
    - Hỗ trợ mở khi hover/focus, trễ ẩn 120ms khi rời chuột (di chuột vào thẻ sẽ giữ thẻ), click để ghim/bỏ ghim, `Escape`/click ngoài để đóng, tự tính tọa độ không tràn màn hình (`positionCard`).
  - **Công tắc Developer Mode (`#chkDeveloperMode`)**: ẩn trong DOM ở bản người dùng (`hidden style="display:none;"`), đã nối hoàn chỉnh hàm `setDeveloperMode` để bật/tắt toàn bộ `.dev-mode-only` (khi tắt sẽ đóng `#devSidePanel`, thoát khỏi view Dev về `chat` và khôi phục workspace người dùng nếu đang xem đề mẫu `state.isDevSample`).
  - **Trình kiểm tra thông số ẩn từng việc (`.dev-task-inspector-wrap.dev-mode-only` → `#devTaskHiddenInspectorList`)**: do `renderDevHiddenTaskInspector()` dựng trong Dev Mode.

---

## 5. Vùng hiển thị chính (`#mainWorkspace` — 7 View Panels)

Hàm `setActiveView` đồng bộ `body[data-active-view]` và bật `body.view-calendar-active` cho `calendar`/`list`:
1. `#viewChat` *(active mặc định)*: giao diện Chat toàn màn hình.
2. `#viewCalendar`: bố cục 2 cột `#calendarCopilotLayout`:
   - `#calendarMainStage` (Lịch chính).
   - `#calendarRightRail` (cột phải 360px): chứa `#calendarCopilotDrawer` và thanh thu gọn `#unconfirmedPastDrawer` (ẩn khi trống; tự nổi góc dưới phải `bottom: 72px` khi thu gọn Copilot).
   - `#btnExpandCopilotDrawer.copilot-expand-fab` (`💬 Mở trợ lý`, hiện khi `.copilot-collapsed`).
3. `#viewList`: danh sách công việc theo ngày.
4. `#viewBiorhythm`: bảng điều khiển nhịp sinh học (tự gọi `refreshCalibrationAdvisory` nếu chưa có dữ liệu `state.calibration`).
5. `#viewWeights` *(Dev)*: trọng số thuật toán (tự gọi `POST /api/solver-weights`).
6. `#viewBenchmark` *(Dev)*: chấm điểm 6 thuật toán (tự gọi `POST /api/benchmark-all`).
7. `#viewShowcase` *(Dev)*: so sánh trên 7 bộ test phân kỳ.

---

## 6. Giao diện Theme, Hiệu ứng, Phím tắt, Trợ năng & Responsive

### 6.1 Ba chủ đề (Themes) & Tài nguyên ảnh nền (`tokens.css`, `assets/`)
- **`botanical` (mặc định)**: tông xanh rêu dịu mắt (`#eef4ec`, accent `#2e6f40`, kính mờ `rgba(251,253,249,0.94)`), ảnh nền rừng cây cố định `/assets/theme-botanical.webp` (`opacity: 0.24`).
- **`light`**: nền sáng trắng xanh kiểu Google Calendar (`#f8fafd`, accent `#1a73e8`), không dùng ảnh nền.
- **`dark`**: nền tối xanh thông (`#111815`, accent `#52b778`, kính mờ `rgba(22,32,28,0.94)`), ảnh nền rừng đêm `/assets/theme-dark-forest.webp` (`opacity: 0.30`).

### 6.2 Hiệu ứng động (Animations & Transitions)
- `@keyframes calBlockEnterPulse` (720ms): phóng nhẹ + vòng sáng xanh cho khối mới thêm.
- `@keyframes calBlockMovedPulse` (720ms): nhích dọc + vòng sáng accent cho khối mới dời.
- `@keyframes collisionRedPulse` (1.55s): rung ngang `±3px` + viền đỏ nhấp nháy khi kéo thả đụng ràng buộc cứng.
- Chuyển màu theme (`260ms`), độ mờ ảnh nền (`320ms`), thanh tiến độ (`350ms`), hiệu ứng nhấc nút/thẻ khi hover, xoay mũi tên thu gọn, mờ dần Toast (`180ms`).

### 6.3 Phím tắt & Trợ năng (Accessibility)
- `Escape`: đóng tất cả `.popover-menu`, `.modal-backdrop` đang mở và ẩn `#scheduleRulesFloatingCard`.
- `Enter` / `Space` trên `#btnBrandHome`: quay về `#viewChat`.
- Tự focus input khi mở `#quickAddTaskModal` và `#blockModal` (chế độ check-in).
- Hỗ trợ đầy đủ ARIA (`role`, `aria-modal`, `aria-expanded`, `aria-controls`, `aria-selected`, `aria-live="polite"`, `aria-describedby`), lớp `.sr-only`, viền `:focus-visible` 2px, và tôn trọng `@media (prefers-reduced-motion: reduce)`.
- *(Lưu ý: Frontend hiện không có màn hình Đăng nhập/Đăng ký; mọi thao tác giao diện dùng `workspaceId: "default"`, chỉ có phần cấu hình API Key Gemini/DeepSeek trong Cài đặt.)*

### 6.4 Responsive Breakpoints
- `≤ 1180px` (`calendar.css`): Lịch + Copilot xếp 1 cột (Copilot cao `460px`); Sidebar trái thành thanh rộng 100%.
- `≤ 1120px` (`shell.css`): `.workspace-layout` xếp dọc; `.dev-side-panel` rộng 100%; các nút hành động trong danh sách tự xuống dòng.
- `≤ 960px` (`workbench.css`): Bàn thủ công 2/3+1/3 xếp dọc trên–dưới.
- `≤ 900px` (`shell.css`): Sidebar trái & Bảng Dev biến thành ngăn kéo trượt cố định (`top: 58px; bottom: 0; z-index: 60`, rộng tối đa 85vw/92vw).
- `≤ 820px` (`biorhythm.css`): lưới chọn Chronotype/hồ sơ thu còn 2 cột; thanh buổi/buffer còn 1 cột.
- `≤ 768px` (`shell.css`, `onboarding.css`, `app.js`): form & onboarding 1 cột; thanh nhịp sinh học 2 cột; Copilot Lịch thành bottom sheet `62vh`; `ensureCalendarShowsBlocks` giới hạn lịch còn 1 hoặc 3 ngày.
- `≤ 760px` / `≤ 680px` / `≤ 640px` / `≤ 520px`: thu gọn bảng Showcase, thẻ gợi ý chat 1 cột, tab Biorhythm thành lưới 2×2, `min-width` lưới lịch giảm từ `680px → 460px`.

---

## 7. Hoàn tác (Undo), Đồng hồ thực, Thông báo Toast & Lưu trữ

- **Hệ thống Undo (`undo-history.js`, `MAX_UNDO_HISTORY = 10`)**:
  - Bộ đệm vòng 10 bước chụp sâu JSON toàn bộ: `commitments`, `tasks`, `pinnedBlocks`, `completedBlocks`, `completedHistory`, `unconfirmedPastBlocks`, `deferredUnplacedItems`, `currentSchedule`, và trạng thái các thẻ tương tác trong cả `chatMessages` lẫn `copilotMessages`.
  - Hỗ trợ chụp 2 pha (`captureUndoSnapshot` + `commitUndoSnapshot` quanh lượt chat bất đồng bộ) và chụp tức thì (`pushUndoSnapshot`).
  - Kích hoạt qua nút `↩ Hoàn tác` trên Toast hoặc gõ câu lệnh hoàn tác vào Chat/Copilot (`_isChatUndoPrompt`: `hoàn tác`, `undo`, `rollback`, `quay lại lịch cũ`, `khôi phục lịch trước`, `hủy phương án vừa rồi`). *(Không có Redo hay `Ctrl+Z`.)*
- **Đồng hồ thời gian thực (`startRealTimeClockTicker` trong `app.js`)**:
  - Chạy định kỳ mỗi `15 giây`, khi chuyển tab quay lại (`visibilitychange`) và khi cửa sổ lấy tiêu điểm (`window.focus`); tự tạm dừng khi xem đề mẫu Dev hoặc đang chờ AI (`chatBusy`).
  - Tự dịch chuyển vạch đỏ hiện tại + nhãn `HH:MM`, cập nhật thanh tiến độ ngày, đóng băng việc vừa qua giờ sang `unconfirmedPastBlocks` và tự mở tuần mới khi sang thứ Hai kế tiếp.
- **Ngăn xếp Toast (`#toastStack`, `modals.js`)**:
  - Tối đa 5 toast đồng thời (`MAX_VISIBLE_TOASTS = 5`, đầy tự đẩy toast cũ nhất); tự nâng vị trí `bottom: 20px → 66px` nhờ CSS `:has()` khi thanh việc quá giờ xuất hiện.
  - 3 mức (`ok`, `warn`, `danger`), click thân hoặc `×` để tắt, thời gian tự ẩn `3600ms` (tự kéo dài lên `6000ms` nếu kèm nút `↩ Hoàn tác`).
- **Tự lưu & `localStorage` (`state.js`, `api.js`, `app.js`)**:
  - Tự gọi `PUT /api/state` (bỏ qua khi `isDevSample = true`), lưu tối đa 30 tin nhắn mỗi kênh chat.
  - Các khóa `localStorage`: `smartschedule_theme`, `smartschedule_onboarded`, `smartschedule_bio_quiz_done`, `smartschedule_smart_triage`, `smartschedule_ai_provider`, `smartschedule_gemini_key`, `smartschedule_deepseek_key`.

---

[← Mục lục (README.md)](./README.md) | [Phần 2: Các Tab & Màn hình chính →](./02_ui_tabs_views.md)
