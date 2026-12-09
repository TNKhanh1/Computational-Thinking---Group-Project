[← Phần 2: Các Tab & Màn hình chính](./02_ui_tabs_views.md) | [Mục lục (README.md)](./README.md) | [Phần 4: Hệ thống 14 Modal, Workbench & HUD →](./04_modals_workbench_hud.md)

# Phần 3: Bảng Dev thu gọn (Dev Side Panel), Focus Timer & Hiệu chuẩn M7

Nguồn chính: `smartschedule/ui/index.html`, `smartschedule/ui/app.js`, `smartschedule/ui/js/modals.js`, `smartschedule/ui/css/dev-panel.css`.

`#devSidePanel` là thanh công cụ nổi bên phải rộng `340px` dạng kính mờ (chỉ hiện trong Developer Mode thông qua nút `#btnToggleDevPanel`), cung cấp **7 khu vực chức năng** phục vụ kiểm thử, chấm điểm thuật toán và hiệu chuẩn học tập.

---

## 1. Bộ chuyển đổi 6 Thuật toán (`#solverSwitcherBar`)

- Dropdown `#btnToggleSolverMenu` + danh sách `#solverDropdownMenu` (`role="listbox"`).
- Liệt kê đầy đủ 6 thuật toán chính thức:
  1. `EDF` (`GreedyEDFSolver`)
  2. `WSPT` (`GreedyWSPTSolver`)
  3. `LST` (`GreedyLSTSolver`)
  4. `SCORED_GREEDY` (`ScoredGreedySolver` — mặc định sản xuất)
  5. `BACKTRACK` (`BacktrackingSolver`)
  6. `HYBRID_ALNS` (`HybridALNSSolver`)
- Mỗi dòng hiển thị chấm trạng thái màu, tên đầy đủ, badge Verdict (`HIGH` / `LOW` / `OVLD` / `SUBOPT` / `INV`) và thời gian chạy `ms`.
- Chuyển thuật toán tức thì trong **`0ms`** nếu kết quả đã được cache trong `state.schedulesBySolver` (sau khi chạy Benchmark).

---

## 2. Bộ nạp Test Suite hợp nhất (`#btnToggleSuites` + `#suitesPopover`)

Triển khai bởi `renderTestSuitePopover` trong `modals.js`:

- Nút banner lối tắt `#btnSuiteOpenShowcase`: chuyển thẳng sang màn hình `#viewShowcase`.
- **Nhóm 1 — Presets (`data-load-source="preset"`)**: nạp các bộ dữ liệu mẫu (`minh`, `lan`, `empty`) kèm số lượng việc & sự kiện cố định.
- **Nhóm 2 — 6 Regimes chuẩn của Testing System (`InputGenerator`, `data-load-source="regime"`)**:
  - Ô nhập Seed `#inpRegimeSeed` (mặc định `42`) + nút tung xúc xắc ngẫu nhiên `[data-random-seed]`.
  - Bộ chọn cửa sổ lập lịch `#inpRegimeHorizon` (`Mặc định` / `7 ngày` / `14 ngày`).
  - Danh sách 6 regime (`R1 LOOSE_FEASIBLE` → `R6 DISRUPTION_AND_OVERRUN_SERIES`).
- **Nhóm 3 — 4 Tầng Fuzz v2 (`FuzzGenerator`, `data-load-source="fuzz"`)**:
  - Ô nhập Seed `#inpFuzzSeed` (mặc định `1001`) + nút ngẫu nhiên.
  - Danh sách 4 tầng (`RANDOM`, `LOOSE`, `TIGHT`, `OVERLOAD`) kèm khoảng mật độ `rho_range` và badge mức độ.
- **Nhóm 4 — 10 Kịch bản Đồ án (`T01–T10`, `data-load-source="scenario"`)**:
  - Hiển thị số lượng task và tag đặc biệt (trạng thái kỳ vọng, có disruption, có overrun).
- Bảo vệ dữ liệu thật: chỉ chạy trong `state.developerMode`, tự gán `state.isDevSample = true` để không ghi đè workspace của người dùng trong SQLite.

---

## 3. Chỉ số đánh giá nhanh (`#telemetryMetrics` + `#telemetryActions`)

- Hiển thị badge Verdict hiện tại và nhãn `Cache 0ms` nếu đã có dữ liệu benchmark; đồng bộ màu với `#devToggleDot`.
- Lưới 2×2 các chỉ số nhanh:
  1. Vi phạm ràng buộc cứng (`G1`)
  2. Tỉ lệ giá trị đúng hạn (`P1.1 %`)
  3. Độ bền chống sốc (`Shock +25%`)
  4. Mật độ tải `ρ %` kèm thời gian thực thi `ms`
- Nút cảnh báo `#btnViewTopIcee`: hiện phê bình ICEE nghiêm trọng nhất của thuật toán đang chọn (bấm để mở Benchmark và xổ sẵn ICEE; tự chạy `benchmark-all` nếu chưa chấm).

---

## 4. Chi tiết Sức khỏe 4 Trụ cột v2.1 (`#stHealthV21Panel`)

Khối thu gọn `<details>` nhận dữ liệu từ `Testing_System` / `/api/evaluate`:
- Tiêu đề hiển thị `#stHealthVerdictBadge`, tóm tắt `#stHealthSummaryText` và `#stHealthRhoBadge` (`ρ_deadline = X%`).
- Lưới 2×2 `#labHealthVectorGrid`:
  - `P2`: Tỉ lệ việc nặng khớp giờ đỉnh (%)
  - `P2`: Độ lệch nhịp xã hội Social Jetlag (`SJL` phút)
  - `P3`: Tải ngày lớn nhất (phút)
  - `P4`: Tỉ lệ sống sót khi lố `+50%` thời lượng (`Shock +50%`)
- Danh sách thu gọn lồng nhau `#stHealthIceeDetails` (`#labHealthIceeList`): liệt kê tối đa 5 phê bình `ICEE` hàng đầu với mức độ/trụ cột, tóm tắt, giải thích (tooltip) và gợi ý hành động khắc phục.

---

## 5. Focus Timer (Pomodoro → M7) & Hiệu chuẩn hệ số đệm EWMA `α`

### 5.1 Focus Timer (`#stFocusTimerPanel`)
- Đồng hồ đếm ngược `#stFocusTimerDisplay` (mặc định `25:00`), dropdown chọn phiên `#stFocusPresetSelect` (`25 phút`, `45 phút`, `90 phút`), nhãn trạng thái `#stFocusTimerStatus` (*Sẵn sàng* / *Đang tập trung…* / *Đã tạm dừng*).
- 4 nút điều khiển: `#btnFocusStart` (`▶ Bắt đầu`), `#btnFocusPause` (`⏸ Dừng`), `#btnFocusReset` (`↺ Đặt lại`), `#btnFocusCompleteM7` (`✔ Lưu M7`).
- Cơ chế ghi nhận M7: yêu cầu đã chạy tối thiểu `60 giây`; tự gắn thời lượng thực tế vào khối đang diễn ra hoặc khối sắp tới qua `_completeBlockAndFreeSchedule` (hoặc ghi log mã `"FOCUS-SESSION"` vào `POST /api/tasks/complete`). Bắn thông báo Desktop `Notification` + Toast khi hết giờ.

### 5.2 Thẻ tư vấn Hiệu chuẩn EWMA (`#stCalibrationAdvisoryCard`)
- Hiển thị `#stCalibrationMetrics` (`Mẫu M7: X/5`, tỉ lệ trung bình thực tế/ước lượng, cặp `α_light` / `α_heavy` khuyến nghị) và ghi chú `#stCalibrationNote`.
- Nút `#btnRefreshCalibration`: gọi `GET /api/tasks/calibration` làm mới dữ liệu.
- Nút `#btnApplyCalibrationAlpha` (mở khóa khi đủ `≥ 5` mẫu, `ready_to_apply = true`): áp dụng cặp `α_light` / `α_heavy` mới lên hồ sơ, bật `buffer_mode = "COGNITIVE_LOAD"`, cập nhật `estimate_habit`, giải lại lịch và lưu.

### 5.3 Nhắc giờ học qua Desktop Notification (`#btnStNotifyToggle`)
- Công tắc `🔔 Nhắc giờ: Tắt / Bật`, xin quyền `Notification.requestPermission()`.
- Khi bật, kiểm tra định kỳ mỗi `60 giây` (`_checkUpcomingBlockReminders`) và gửi thông báo trình duyệt đúng 1 lần cho mỗi phiên học sắp bắt đầu trong khoảng `1–10 phút`.

---

## 6. Nút mở các màn hình phân tích toàn trang & Overlay kỹ thuật

- **3 nút phân tích Dev**:
  - `#btnTopBenchmark` (*Chấm điểm tất cả thuật toán*) → `#viewBenchmark`
  - `#btnTopShowcase` (*Bảng so sánh trên 7 bộ test nổi bật*) → `#viewShowcase`
  - `#btnTopWeights` (*Xem trọng số & hệ số thuật toán*) → `#viewWeights`
- **Công tắc hiển thị kỹ thuật trên ô lịch (`#chkSettingTechMeta`)**: bật/tắt nhãn `L1–L3`, `Peak`, hash và đếm ngược hạn chót ngay trên từng khối của Lịch tuần.

---

[← Phần 2: Các Tab & Màn hình chính](./02_ui_tabs_views.md) | [Mục lục (README.md)](./README.md) | [Phần 4: Hệ thống 14 Modal, Workbench & HUD →](./04_modals_workbench_hud.md)
