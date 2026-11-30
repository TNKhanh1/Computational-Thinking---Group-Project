# Kế Hoạch Xây Mới Toàn Bộ Web UI Độc Lập — SmartSchedule (`UI v3`)

> **Yêu cầu gốc của chủ dự án (giữ nguyên làm kim chỉ nam):**
> *"Tôi cần đập đi xây mới hoàn toàn UI của nguyên project này. App web tôi cần có 1 nút để chuyển đổi giữa các thuật xem cùng 1 input các task của người dùng thì các thuật xếp lịch như thế nào. Và tôi cần 1 nút để chấm điểm nếu tất cả thuật cùng chạy và thống kê như bảng `Solver_Benchmark_Report.md`, đầy đủ các tiêu chí và phụ lục cụ thể ở phía dưới tên gọi các biến đã xài. Ý nghĩa con số trả ra ở từng cột có ý nghĩa gì với mục đích để dev so sánh.*
> *UI có thể chọn các bộ test đã nạp sẵn để quan sát cách xếp lịch, phải trình bày thật gọn, đừng quá lộn xộn.*
> *Bảng lịch sẽ hiển thị theo các chế độ:*
> *+ Bảng xếp lịch theo từng ngày, có thể kéo trượt để quan sát các task đã xếp trước và sau. Có cách để phân biệt các task trong quá khứ, hiện tại và tương lai.*
> *+ Chế độ list các task theo trình tự thời gian thay vì là nhìn dạng lịch."*

---

## I. Kiểm Toán UI Hiện Tại: Vì Sao Phải Đập Đi Xây Mới & Lấy Lại Được Gì Cho 1 User Thật?

UI hiện tại ([`web/index.html`](../group03-smartschedule-baseline/web/index.html) `1.770` dòng + [`web/app.js`](../group03-smartschedule-baseline/web/app.js) `5.676` dòng) phình to do ghép nhiều giai đoạn, gây rối cả cho sinh viên dùng thật lẫn dev kiểm tra thuật toán:

### 1. Các lỗi tổ chức ở UI cũ cần dẹp bỏ hoàn toàn
* **Tách đôi làm 2 giao diện chồng chéo (`Student` vs `Lab`):** Lặp biểu mẫu, lặp lịch tuần, lặp bảng chỉ số, khiến giao diện rối rắm và nặng nề.
* **Khung Input quá lộn xộn & thiếu cho user thật:**
  * Lab có một thanh nhập nhanh (`Regex` / `Hybrid`), Modal Thêm Việc lại có thêm một khung nhập tự nhiên khác kèm nhiều nút kỹ thuật nội bộ (`Rule 2ms` vs `NLLB-200`, khung kéo-thả trích dẫn `[[tên tệp]]`, `+ Khung [[ ]]`).
  * Các trường `Nhịp độ (work_rhythm)` và `Cắt nhỏ (is_splittable)` bị **nhân bản trùng nhau** ở 2 vùng trong cùng 1 modal; `start_after` bắt gõ chữ tự do (`"Wednesday 14:00"`), `deadline_day` chỉ có dropdown `"Monday..Sunday, Next Monday"` không thân thiện cho lịch 14 ngày, và **thiếu chọn `preferred_window` cho từng Task** dù model & máy chấm có hỗ trợ.
  * **Lịch cố định (`FixedEvent` — lớp học, bữa ăn, đi làm thêm)** bị giấu sâu trong một thẻ `<details>` ở Lab Mode; user bình thường không có chỗ nhập thời khóa biểu cố định hằng tuần của mình.
  * **Thói quen lặp (`PersonalHabit`)** bị lặp 2 nơi (`View Tasks` & `Settings Modal`).
* **Chưa có 2 tính năng trọng tâm theo yêu cầu mới:** Chưa có nút chuyển 1-click giữa **cả 6 thuật toán** trên cùng input và chưa có nút **chấm điểm tất cả 6 thuật toán** thành bảng chuẩn `Solver_Benchmark_Report.md` kèm phụ lục cho Dev.

### 2. Nguyên tắc "Đập đi xây mới UI độc lập"
* **Xây mới 100% tầng giao diện Frontend** (bố cục mới, chia module JS/HTML/CSS sạch sẽ, **không** kế thừa cấu trúc DOM cũ hay các portal tách rời khác).
* **Tái sử dụng trọn vẹn phần Backend API & Lõi tính toán đã chuẩn hóa**, đồng thời chắt lọc giữ lại đúng những **tính năng thực sự hữu ích cho 1 user thật** + các **tính năng backend sẵn có nhưng UI cũ chưa nối**.

### 3. Bảng lọc: Cái gì ĐÁNG GIỮ LẠI (Tính năng & Backend) vs BỎ HẲN

| Hạng mục | Giữ lại (cho UI mới) | Bỏ / Không mang sang UI mới |
| :--- | :--- | :--- |
| **Backend API (`web/api.py`, `health_v21.py`, `auth.py`)** | **Giữ nguyên các endpoint cốt lõi:** `/api/plan`, `/api/evaluate`, `/api/validate-move`, `/api/repair`, `/api/overrun`, `/api/overload/preview`, `/api/tasks/natural-add`, `/api/tasks/complete`, `/api/tasks/calibration`, `/api/state`, `/api/presets`, `/api/scenarios`, `/api/export/{ics,csv,json}`, `/api/auth/*`, `/api/import/ics`. | Bỏ phụ thuộc vào layout kép; chỉ giữ API dữ liệu sạch. |
| **Tính năng cho User Thật** | • Lịch `7 / 14 ngày` theo ngày thực `DD/MM/YYYY`, chuyển `Hôm nay / Tuần này`.<br>• Phân biệt rõ **Quá khứ / Hiện tại (`NOW`) / Tương lai**.<br>• Kéo-thả dời giờ & **📌 Ghim cố định (`PINNED`)** (có kiểm tra `H1–H5`).<br>• Xem giải thích ***"💡 Tại sao xếp giờ này?"*** cho từng block.<br>• **✔️ Check-in thời gian thực tế (`M7`) + Focus Timer (`25/45/90p`)**.<br>• **⚡ Báo sự cố đột xuất / Overrun** (`Local Repair`) & **Gợi ý giải cứu quá tải (`Overload O1–O4`)**.<br>• Hiển thị **Dải sức khỏe `v2.1`** đơn giản + gợi ý cải thiện tiếng Việt (`ICEE`).<br>• Xuất `.ics / .csv / .json`, lưu SQLite qua F5. | • Bỏ giao diện chọn `VI→EN Rule / NLLB-200` trong modal thêm việc.<br>• Bỏ hộp kéo-thả & kiểm lỗi cú pháp `[[tên tệp]] / @[path]`.<br>• Bỏ việc lặp 2 form nhập NL (`quickAddInput` vs `stNlPrompt`) & lặp 2 form `PersonalHabit`.<br>• Bỏ các panel debug rời rạc (`3x SHA-256 Ledger`, `Fixed Inspector`, bảng `672` ô thô dày đặc). |
| **Đóng góp mới trình lên UI** *(đã có dưới Backend / `Testing_System`)* | • **Import TKB `.ics` / Moodle–Canvas** (`POST /api/import/ics` — đã có backend, UI cũ chưa làm).<br>• **Đăng nhập / Tách tài khoản cá nhân** (`POST /api/auth/*` — đã có backend, UI cũ chưa làm).<br>• **Nạp cả `6 Regimes` & `FuzzGenerator v2`** từ `Testing_System` vào cùng 1 Bộ Chọn Test gọn.<br>• **Chấm & xếp hạng 6 thuật toán cùng lúc** (`POST /api/benchmark-all`) chuẩn [`Solver_Benchmark_Report.md`](Solver_Benchmark_Report.md).<br>• **Vẽ nền Năng lượng sinh học & Thanh tải `Lớp + Tự học / 540p`** trên mỗi ngày. | — |

---

## II. Thiết Kế Chi Tiết Khung Input Của Người Dùng (Rõ Ràng, Không Rối, Đủ Trường Thực Tế)

Để sửa triệt để tình trạng khung nhập ở UI cũ bị rối và thiếu chỗ nhập Lịch cố định cho người dùng thật, toàn bộ đầu vào của user được gom vào **1 khu vực quản lý thống nhất ("Thiết lập & Dữ liệu đầu vào")** chia đúng **3 Tab rõ nghĩa** + **1 thanh Nhập nhanh duy nhất**:

### Tab 1 — Công Việc & Bài Tập (`Tasks`) — Hỗ Trợ Song Song "Tự Điền Tay Đầy Đủ" & "Nhập Nhanh AI"

Người dùng có **2 cách nhập ngang hàng ngay trong cùng 1 màn hình/modal** *(không ép buộc dùng thanh nhập nhanh)*:
* **Cách A — Tự điền trực tiếp toàn bộ thông số (Mặc định luôn mở sẵn):** Bỏ qua ô nhập nhanh ở trên, điền thẳng từng ô thông số bên dưới rồi bấm **`➕ Thêm / Lưu`**.
* **Cách B — Hỗ trợ điền sẵn từ câu tự nhiên (Tùy chọn):** Gõ câu tiếng Việt/Anh ở thanh **`✨ Nhập nhanh`** phía trên *(vd: `"Ôn Toán rời rạc 2 tiếng trước 21:00 thứ 5, ưu tiên cao"`)* → bấm **`✨ Điền vào biểu mẫu`** (`POST /api/tasks/natural-add`, `engine="auto"`) để tự điền vào toàn bộ các ô thông số bên dưới; user vẫn xem và sửa lại từng thông số bằng tay trước khi lưu *(LoA Level 4; bỏ sạch NLLB selector, bỏ nút Regex riêng, bỏ hộp `[[filename]]`)*.

Các ô thông số cho user tự điền/chỉnh tay gồm **2 nhóm gọn**:

1. **4 Trường Cốt Lõi (Luôn hiển thị — tạo xong việc trong 5 giây):**
   * **Tên công việc (`title`):** Ô văn bản rõ ràng.
   * **Thời lượng dự kiến (`duration_min`):** Nhập số phút (`bội số 15p`) kèm nút chọn nhanh `30p · 45p · 60p · 90p · 120p`.
   * **Hạn chót (`due` / `deadline_day` + `deadline_time`):** Dùng **Date Picker (`DD/MM/YYYY`) trong cửa sổ tuần + ô chọn giờ (`HH:MM`)** kèm checkbox *"Không có hạn chót (việc linh hoạt)"* — thay thế dropdown thứ mơ hồ ở UI cũ.
   * **Độ ưu tiên & Phân loại (`priority`, `category`):**
     * Ưu tiên 5 mức dễ hiểu cho người dùng: `5 Khẩn cấp nhất` · `4 Cao` · `3 Trung bình` · `2 Thấp` · `1 Rất thấp` (tránh nhảy ngược thang `1..4` vs `1..5` gây nhầm lẫn).
     * Phân loại: `Thi cử (EXAM)` · `Đồ án (PROJECT)` · `Bài tập (ASSIGNMENT)` · `Thực hành (LAB)` · `Đọc tài liệu (READING)` · `Thói quen (HABIT)`.
2. **Mục "Tùy chọn nâng cao" (Đóng gọn mặc định, mở khi cần tinh chỉnh):**
   * **Độ nặng đầu óc (`cognitive_load`):** `1 Nhẹ` / `2 Trung bình` / `3 Tập trung sâu (Deep Work)` *(quyết định ghép giờ Peak & tính đệm an toàn)*.
   * **Khung giờ muốn làm (`preferred_window`):** `Bất kỳ` · `Sáng (06–12h)` · `Chiều (12–18h)` · `Tối (18–23h)` *(UI cũ bỏ sót dù backend & checker có tính)*.
   * **Cách chia buổi học (`is_splittable` + `work_rhythm` — GỘP THÀNH 1 NHÓM DUY NHẤT):**
     * Chọn radio: `🔒 Làm liền 1 buổi` **hoặc** `✂️ Chia nhiều phiên` → khi chọn chia nhiều phiên mới hiện chọn nhịp: `Nhẹ (30–45p)` / `Vừa (45–90p)` / `Sâu (60–120p)` / `Tùy chỉnh min–max`.
   * **Ràng buộc thời gian & thứ tự (`start_after` + `depends_on`):**
     * `Không làm trước (start_after)`: Chọn **Ngày + Giờ** trực quan (thay vì gõ tay chuỗi `"Wednesday 14:00"`).
     * `Phải làm sau công việc (depends_on)`: Multi-select theo **Tên công việc** đang có (không bắt nhớ `task_id`).
   * **Đệm phòng phát sinh cho riêng việc này (`buffer_mode`):** Bật/Tắt dùng hệ số đệm theo cấu hình hồ sơ (hiển thị ngay preview: *"90p gốc → 120p dự phòng trên lịch"*).

### Tab 2 — Thời Khóa Biểu Cố Định & Giờ Ngủ (`Commitments`)

*(Điểm bổ sung quan trọng giúp 1 sinh viên thật dùng được ngay app hằng ngày)*:
1. **Giờ Ngủ Cố Định (`sleep_schedule`):** Chọn `Giờ đi ngủ` → `Giờ thức dậy`; hiển thị ngay số giờ ngủ mỗi đêm và cảnh báo đỏ nếu `< 6 giờ` (luật cứng $H_2$).
2. **Danh sách Sự kiện Cố Định (`fixed_events`):**
   * Thêm/sửa/xóa trực tiếp: `Tên` (vd: *Lý thuyết CTDL*, *Ăn trưa*, *Làm thêm*), **Chọn nhiều thứ lặp (`T2 T3 T4 T5 T6 T7 CN`)**, `Từ giờ – Đến giờ`, `Loại` (`Lớp học ACADEMIC_CLASS` · `Bữa ăn MEAL` · `Làm thêm WORK` · `Họp CLB MEETING`).
   * Có nút **"+ Tạo nhanh 3 bữa ăn mẫu (Sáng / Trưa / Tối)"** giúp user khởi tạo lịch sạch nhanh chóng.
3. **Nhập nhanh Thời khóa biểu / Lịch học từ file `.ics` (`POST /api/import/ics`):**
   * Upload file `.ics` xuất từ cổng sinh viên, Google Calendar hoặc Moodle/Canvas → hiện danh sách Preview các ca học & deadline để user chọn và nạp vào lịch trong 1 click.

### Tab 3 — Nhịp Sinh Học, Thói Quen & Cửa Sổ Lập Lịch (`Profile & Habits`)

1. **Nhịp tỉnh táo cá nhân (`focus_preference`):** Chọn `Sáng (Early Bird)` / `Chiều` / `Tối (Night Owl)` / `Cân bằng` — hiện chú thích giờ Peak tương ứng để user dễ chọn.
2. **Thói quen lặp hằng tuần (`personal_habits`):** `Tên thói quen` + `Buổi ưu tiên (Sáng/Chiều/Tối/Linh hoạt)` + `Số buổi/tuần (1–7)` + `Phút/buổi` (duy nhất 1 chỗ quản lý).
3. **Cửa sổ & Bộ đệm chung (`horizon_days`, `buffer_mode`, `now`):**
   * Độ dài lịch: `7 ngày` hoặc `14 ngày`; `Bắt đầu tính từ`: *Giờ hiện tại thực tế* hoặc *Đầu tuần*.
   * Bộ đệm sai lệch thời gian: diễn đạt dễ hiểu (*Tự động theo độ nặng não `1.20x / 1.35x`* · *Theo thói quen cá nhân* · *Không dùng đệm*) + gợi ý tự hiệu chỉnh `α` từ lịch sử check-in M7 (`GET /api/tasks/calibration`) nếu user đã check-in đủ `>= 5` việc.

### Tóm tắt danh sách đã nhập (Input Summary Strip)
* Ở phần dưới hoặc bên cạnh khung Input luôn có bảng tóm gọn danh sách Task / Lịch cố định / Thói quen hiện hành kèm 3 thao tác trực tiếp: **`✏️ Sửa`**, **`🗑️ Xóa`**, và thanh báo mật độ tải dự kiến (`ρ%` — báo trước nếu input đang sắp quá tải để user tự cân nhắc).

---

## III. Kiến Trúc Giao Diện Chính & 5 Tính Năng Cốt Lõi Theo Prompt

Màn hình chính thiết kế thật thoáng, gồm **3 tầng rõ ràng**:

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│ [1] TOP BAR (1 hàng gọn)                                                     │
│ ⚡ SmartSchedule | [📂 Bộ Test ▼] | [Tuần DD/MM–DD/MM · 7d/14d · Hôm nay]     │
│ [📝 Đầu Vào (X việc)] | [🎛️ Trọng Số] | [📊 Chấm Điểm 6 Thuật] | [💾] | [👤] │
├──────────────────────────────────────────────────────────────────────────────┤
│ [2] THANH CHUYỂN THUẬT TOÁN & CHỈ SỐ NHANH (1 dải mỏng ngay dưới Top Bar)    │
│ Chạy trên cùng input:                                                        │
│ [EDF] [WSPT] [LST] [SCORED_GREEDY ★] [BACKTRACK] [HYBRID_ALNS] (+Witness*)   │
│ Verdict: [HIGH_PRODUCTIVITY] · Kịp hạn 100% · Chịu sốc 98% · 42ms · [Top Gợi Ý] │
│                         Chế độ xem: [📅 Lịch | 📋 List | 🎛️ Trọng Số | 📊 Bảng Chấm] │
├──────────────────────────────────────────────────────────────────────────────┤
│ [3] VÙNG HIỂN THỊ CHÍNH (Chỉ mở 1 chế độ tại 1 thời điểm — không chồng chéo) │
│  • Chế độ 1: 📅 Lịch Theo Từng Ngày (Kéo trượt ngang + Past / Now / Future)  │
│  • Chế độ 2: 📋 Danh Sách Theo Trình Tự Thời Gian (Chronological List)       │
│  • Chế độ 3: 🎛️ Trọng Số Đầu Vào Của Thuật Toán & Phụ Lục Định Nghĩa         │
│  • Chế độ 4: 📊 Bảng Chấm 6 Thuật Toán & Phụ Lục Biến Cho Dev So Sánh        │
└──────────────────────────────────────────────────────────────────────────────┘
```

### 1. Bộ Chọn Đề Test Đã Nạp Sẵn — Gọn Trong 1 Popover (`📂 Bộ Test ▼`)
Không trải dài nhiều dropdown lên header; bấm 1 nút mở popover gồm **4 nhóm**:
* **Mẫu thực tế (`Presets`):** Tuần của Minh, Tuần bận rộn của Lan, Lịch Trống.
* **Kịch bản đồ án (`T01–T10`):** Kèm nhãn kỳ vọng (`Thường` / `Quá tải` / `Sự cố`) và mô tả 1 dòng.
* **6 Regimes chuẩn (`R1–R6`):** Chọn Regime `1..6` + `Seed` để nạp trực tiếp từ `Testing_System`.
* **Bộ sinh vô hạn `FuzzGenerator v2`:** Chọn mức tải (`Auto` / `LOOSE` / `TIGHT` / `OVERLOAD`) + `Seed` (hoặc nút `🎲 Sinh ngẫu nhiên`) — nếu đề có lời giải chứng từ `witness_blocks`, bật sẵn tùy chọn xem nghiệm `Witness` trên thanh chuyển thuật toán để đối chiếu.

### 2. Nút Chuyển Đổi Giữa 6 Thuật Toán Trên Cùng 1 Input
* Nhóm 6 nút gạt nằm cố định ngay đầu vùng lịch: **`EDF` · `WSPT` · `LST` · `SCORED_GREEDY` · `BACKTRACK` · `HYBRID_ALNS`**.
* Giữ nguyên 100% dữ liệu input user vừa nhập hoặc bộ test vừa nạp:
  * Khi người dùng bấm sang thuật toán khác: gọi `/api/plan` (hoặc **đọc tức thì `0ms` từ cache** nếu trước đó đã bấm *"📊 Chấm Điểm 6 Thuật"*).
  * Trên mỗi nút thuật toán có chấm màu trạng thái (`Xanh = HIGH`, `Vàng = FEASIBLE/LOW`, `Đỏ = Rớt hạn khả thi / Lỗi cứng`, `Tím = Quá tải`) + thời gian chạy `ms` sau khi đã chạy qua.

### 3. Nút Chấm Điểm 6 Thuật Toán & Bảng Thống Kê + Phụ Lục Chi Tiết Cho Dev

Khi bấm **`📊 Chấm Điểm 6 Thuật`**, UI gọi 1 request duy nhất tới endpoint mới `POST /api/benchmark-all` (chạy & chấm đủ 6 thuật toán theo [`rank_cross_solver_reports`](../Testing_System/evaluator/verdict_and_icee.py#L538-L630)) và mở **Chế độ 4 — Bảng Chấm Điểm & Đối Chiếu Dev**:

#### Phần A — Bảng Thống Kê 6 Thuật Toán (Đầy đủ tiêu chí chuẩn `Solver_Benchmark_Report.md`)
Các hàng tự động sắp từ `#1` đến `#6` theo **Thứ tự Từ Điển `v2.1` (Cổng `#0` + 10 cấp)**. Các cột hiển thị gồm:

| Nhóm cột hiển thị | Cột trên bảng | Ý nghĩa tóm tắt |
| :--- | :--- | :--- |
| **Xếp hạng & Kết luận** | `Hạng (#1..#6)` · `Thuật toán` · `Verdict` | Vị trí xếp hạng tổng thể & nhãn Đậu/Rớt (`HIGH`, `LOW`, `SUBOPT`, `OVLD`, `INV`). *(Click vào tên thuật toán để nhảy thẳng sang xem lịch chi tiết của thuật đó).* |
| **Cổng `#0` & Kịp hạn (`#2`)** | `(G1)` · `P1.1%` | Số lỗi ràng buộc cứng (phải = `0`) & `%` điểm Priority các việc có hạn hoàn thành đúng hạn. |
| **Độ an toàn & Nghỉ ngơi (`#3–#4`)** | `Shk25%` · `Rec / Stk / PCl` | `%` Priority còn kịp hạn khi mọi việc lố `+25%`; Tỷ lệ nghỉ `>10p` sau `load=3` / Chuỗi `load>=2` thông mạch tối đa (phút) / Số lần xếp nặng sát sau lớp dài. |
| **Sinh học & Chống dồn (`#5–#6`)** | `OffP / APk%` · `<10h%` | Số block nặng đặt ngược khung `energy=1` (khi còn khe tốt hơn) / `%` khớp giờ Peak khả dụng; `%` việc cửa sổ rộng bị dồn `<10h` sát hạn. |
| **Giới hạn ngày & Tập trung (`#7–#8`)** | `Crn (d/a/m) / MxD` · `Ctx` | Số ngày `>2` ca nặng / Cặp nặng sát nhau / Kẹp bữa ăn `load>=2` / Tổng giờ `Lớp + Tự học` ngày cao nhất (phút); Số lần đổi môn sát nhau. |
| **Thói quen, Đều tuần & SLA (`#9–#10`, `#0`)** | `Hab / Prf%` · `SJL / TStd` · `ms` | `%` giữ thói quen / `%` khớp khung giờ ưa thích; Lệch pha `Social Jetlag` (phút) / Độ lệch chuẩn tổng tải ngày (phút); Thời gian chạy (`ms <= 1000`). |

* **Hỗ trợ đọc nhanh cho Dev:** Tô màu từng ô (`Xanh` đạt chuẩn / `Vàng` dính `WARNING` / `Đỏ` dính `CRITICAL`); mỗi hàng có nút mở **Top cảnh báo `ICEE` tiếng Việt** để thấy ngay thuật toán mất chuẩn `HIGH` ở đâu.

#### Phần B — Phụ Lục Cụ Thể Bên Dưới Bảng Chấm (Giải nghĩa biến + Con số + Cách Dev so sánh)
Ngay phía dưới bảng chấm điểm, hiển thị gọn 3 khối phụ lục có thể cuộn/lọc:
1. **Thứ tự ưu tiên xếp hạng `v2.1` (Cổng `#0` + 10 cấp Từ Điển có dung sai):** Giải thích quy tắc phân thắng–bại giữa `#1` và `#2` (cấp trên thắng quyết định; trong cùng bậc dung sai như `Shk25%` bậc `5%`, `APk%` bậc `10%`, `SJL/TStd` bậc `30p` thì mới xét tiếp xuống cấp dưới).
2. **Từ Điển Biến & Ý Nghĩa Con Số Cho Dev (lấy đầy đủ 13 nhóm cột):** Với mỗi cột trên bảng, trình bày rõ 5 thông tin:
   * **Ký hiệu cột** *(vd: `OffP / APk%`, `Rec / Stk / PCl`, `Crn / MxD`, `Ctx`, `SJL / TStd`, `Shk25%`...)*
   * **Tên biến gốc trong code JSON (`schemas.py` / `health_v21.py`)** *(vd: `off_peak_heavy_mismatch_count`, `achievable_heavy_peak_match_pct`, `max_multi_block_streak_l2_min`, `max_daily_total_min`, `focus_context_switches`, `sjl_minutes`, `total_daily_load_std_min`, `shock_25_pct`)*
   * **Ngưỡng `CRITICAL` (Thẻ đỏ) & `WARNING` (Thẻ vàng)**
   * **Con số trả ra có ý nghĩa gì để Dev so sánh thuật toán** *(vd: "`Rec < 100%` hoặc `Stk > 180m` nghĩa là hàm xếp khe chưa trừ khoảng nghỉ sau `load=3` / chưa ngắt chuỗi học ghép; `MxD > 600m` nghĩa là thuật chưa cộng dồn cả giờ học lớp trên trường vào ngân sách ngày")*
   * **Tác dụng thực tế với học sinh / sinh viên.**
3. **Bảng giải thích 5 nhãn `Verdict`** (`HIGH_PRODUCTIVITY`, `FEASIBLE_BUT_LOW_PRODUCTIVITY`, `OVERLOAD_TRIAGE`, `SUBOPTIMAL_ALGORITHM_FAILURE`, `INVALID`).

### 4. Nút Xem Trọng Số Thuật Toán (`🎛️ Trọng Số`) & Phụ Lục Định Nghĩa Các Con Số

* **Mục đích:** Trả lời minh bạch cho Dev và User: *"Từ đống thông số tôi vừa nhập (`Tasks`, `Profile`, `Commitments`), thuật toán đang quy đổi ra những **trọng số & con số nào** để quyết định xếp việc nào trước, đặt vào giờ nào?"*
* **Kích hoạt:** Bấm nút **`🎛️ Trọng Số`** trên Top Bar (hoặc chuyển sang **Chế độ 3**) → gọi `POST /api/solver-weights` (tính trực tiếp từ `prepare_solver_context` & [`src/config.py`](../group03-smartschedule-baseline/src/config.py), hoàn toàn tách bạch với logic giải).

#### Phần A — 2 Bảng Trọng Số Đang Áp Dụng Trên Input Hiện Tại
1. **Bảng 1 — Trọng Số Từng Task Mà Thuật Toán Nhìn Thấy (`Per-Task Solver Weights`):**
   * `duration_min` (phút gốc) → **`buffer_multiplier` ($\alpha$)** → **`planned_duration_min` / `slots`** (sau đệm & làm tròn 15p).
   * **`priority` (`1..5`)** · **`slack_hours`** *(giờ dư tính đến hạn hiệu dụng)* · **`descendant_count`** *(số task phụ thuộc phía sau qua DAG)*.
   * **Khóa / Điểm ưu tiên theo từng thuật toán:**
     * **`Urgency Score` (`SCORED_GREEDY` / `BACKTRACK` / `HYBRID_ALNS`):** $\exp(-\max(0, \text{slack\_hours}) / \gamma) \times \text{priority}$ *(trần quá hạn `OVERDUE_URGENCY_CAP = 1.50`; Habit dùng `HABIT_BASE_URGENCY = 0.20`)*.
     * **`Smith Ratio` (`WSPT`):** $(\text{priority} + 1) / \text{planned\_slots}$ *(và chuyển thành $\text{priority} / \text{planned\_slots}$ khi quá tải `rho_deadline > 1.0`)*.
     * **`Dynamic Slack` (`LST`):** $\text{eff\_deadline} - \text{eff\_earliest} - \text{planned\_slots}$ *(theo slot 15p)*.
     * **`EDF`:** `(has_deadline, eff_deadline, -load, -priority)`.
   * **`cognitive_load` (`1..3`)** · **`preferred_window`** · **`min/max_chunk_min`**.
2. **Bảng 2 — Bản Đồ Hồ Sơ Sinh Học, Mật Độ Lưới & Hệ Số Thưởng/Phạt Hệ Thống:**
   * **Mật độ tải tuần (`G2`):** `rho_total`, `rho_deadline`, `free_slots` vs `usable_free_slots`.
   * **Đường cong Năng lượng 4 buổi (`CircadianEnergyProfile` từ `focus_preference`):** Sáng (`06–12h`) · Chiều (`12–18h`) · Tối (`18–24h`) · Đêm (`00–06h`) với mức `1 / 2 / 3` cụ thể (vd: `MORNING=(3,2,1,1)`, `AFTERNOON=(2,3,1,1)`, `EVENING=(1,2,3,2)`, `BALANCED=(3,2,2,1)`).
   * **Hệ số cố định từ [`src/config.py`](../group03-smartschedule-baseline/src/config.py) & `score_candidate_unit` ([`ergonomic_engine.py`](../group03-smartschedule-baseline/src/solvers/ergonomic_engine.py#L863-L947)):**
     * *Đệm & Khẩn cấp:* `ALPHA_LIGHT_DEFAULT = 1.20`, `ALPHA_HEAVY_DEFAULT = 1.35`, `GAMMA_URGENCY_HOURS = 24.0h`, `OVERDUE_URGENCY_CAP = 1.50`, `HABIT_BASE_URGENCY = 0.20`.
     * *Nghỉ & Trần công thái học:* `MANDATORY_REST_SLOTS = 1` (`15p`), `DEAD_ZONE_MAX_SLOTS = 1` (`<30p`), `ERGONOMIC_DAILY_HEAVY_CAP = 2` (`load=3`/ngày), `ERGONOMIC_DAILY_TOTAL_SOFT/HARD = 540p / 600p`, `ERGONOMIC_L2_STREAK_SOFT/HARD = 120p / 180p`, `ERGONOMIC_CRAM_WINDOW_SLOTS = 40` (`10h`).
     * *Trọng số chọn khe (`slot scoring`):* `CATEGORY_BATCH_BONUS = 0.35`, `CONTEXT_SWITCH_PENALTY = 0.25`; thưởng Peak cho `load=3` (`-20.0 × avg_e - 24.0 × peak_ratio`); phạt vi phạm `crit_pen` (`+50` đặt `load=3` vào `energy=1`, `+60` thiếu nghỉ sau `load=3`, `+55` vượt 2 ca `load=3`/ngày, `+45` vượt `600p`/ngày).
     * *Ngân sách tìm kiếm:* `BACKTRACK` (`3000` nodes, `0.55s`), `HYBRID_ALNS` (`80` vòng, `0.65s`).

#### Phần B — Phụ Lục Định Nghĩa Các Con Số Trọng Số (Ngay Dưới 2 Bảng Trên)
Trình bày bảng tra cứu rõ ràng cho từng hệ số & công thức ở Phần A theo 4 cột cố định:
`Tên trọng số / Biến` · `Giá trị / Công thức` · `Định nghĩa dễ hiểu` · `Thuật toán dựa vào con số này để quyết định điều gì?` *(ví dụ: `γ = 24.0h` là hằng số dốc đường cong trì hoãn — nếu bài còn `48h` thì độ khẩn cấp bằng `e^-2 ≈ 0.135`, còn `24h` tăng lên `e^-1 ≈ 0.368`, còn `0h` đạt `1.00`, từ đó xác định thứ tự ưu tiên giữa bài khẩn và bài quan trọng nhưng còn xa hạn)*.

### 5. Hai Chế Độ Hiển Thị Lịch Cho Người Dùng

#### Chế độ 1 — Lịch Theo Từng Ngày (Kéo Trượt Ngang + `Quá Khứ / Hiện Tại / Tương Lai`)
* **Thanh kéo trượt (*Timeline Scrubber*):** Hỗ trợ xuyên suốt `7` hoặc `14 ngày` gồm thanh range kéo mượt, nút lùi/tiến ngày `◀ ▶`, dải nút chọn nhanh từng ngày (`T2 02/11`..), nút **`📍 Về Hôm Nay`** và tùy chọn thu gọn số ngày hiển thị.
* **Phân biệt rõ 3 trạng thái thời gian (dựa theo mốc `now`):**
  1. **QUÁ KHỨ (`PAST`):** Làm dịu độ tương phản, gắn nhãn `Đã qua` hoặc `✔️ Hoàn thành (thực tế XXp)`; block đã qua nhưng chưa ghi nhận hiện nút **`✔️ Check-in M7`** nhẹ nhàng.
  2. **HIỆN TẠI (`TODAY` & `NOW`):** Cột ngày hôm nay có viền nổi & huy hiệu **`HÔM NAY`**; có **đường vạch ngang đỏ `🔴 BÂY GIỜ (HH:MM)`** cắt đúng vị trí thời gian hiện tại; block đang chạy được tô viền nổi + huy hiệu **`▶ ĐANG DIỄN RA`** kèm nút mở **Focus Timer** / **Báo phát sinh**.
  3. **TƯƠNG LAI (`FUTURE`):** Hiển thị sắc nét theo màu loại việc/độ nặng (`L1/L2/L3`), badge **`📌 Ghim`** (nếu đã khóa), mức năng lượng sinh học (`Peak ⚡` / `Medium` / `Low`) và đếm ngược hạn chót (`Còn Xd Yh`); hỗ trợ **kéo-thả** sang khung giờ khác qua `/api/validate-move`.
* **Trực quan bổ sung gọn:** Nút bật/tắt ẩn giờ ngủ, bật/tắt dải nền năng lượng sinh học trên trục giờ, thanh báo **`Lớp + Tự học / 540p`** ở đầu mỗi cột ngày, và dải **Công việc chưa xếp được (`unplaced_tasks`)** nếu tuần bị thiếu giờ.

#### Chế độ 2 — Danh Sách Theo Trình Tự Thời Gian (`Chronological List View`)
* **Hiển thị tuyến tính liên tục** toàn bộ lịch từ ngày đầu đến ngày cuối cửa sổ (`7d/14d`), nhóm theo từng ngày (`Thứ Ba, DD/MM/YYYY — Tổng tải Lớp+Học: XXXp`).
* Trong mỗi ngày, gộp cả **Lịch cố định (`ACADEMIC_CLASS`, `MEAL`, `WORK`)**, **Khối tự học (`ScheduleBlock`)**, **Khoảng nghỉ phục hồi (`REST 15p`)** và **Giờ ngủ (tùy chọn ẩn/hiện)** sắp tăng dần theo giờ bắt đầu `HH:MM`.
* Mỗi dòng hiển thị gọn: `[Quá khứ / ▶ ĐANG DIỄN RA / Sắp tới]` · `HH:MM – HH:MM (XXp)` · `Tên việc & Phân loại` · `L1/L2/L3` · `Năng lượng E1/E2/E3` · tóm tắt lý do xếp giờ + các nút thao tác nhanh (`📌 Ghim`, `✔️ Check-in`, `⏱️ Đếm giờ`, `💡 Chi tiết`).
* Có thanh lọc nhanh ngay trên đầu List View: `Tất cả` | `Chỉ việc tự học` | `Quá khứ / Hôm nay / Sắp tới` | `Chỉ mục có cảnh báo` + ô tìm kiếm nhanh.

---

## IV. Việc Cần Làm Ở Backend Để Phục Vụ UI Mới (Chỉ Bổ Sung 3 Cụm API Gọn)

Phần cốt lõi `web/api.py` giữ nguyên, chỉ viết thêm 3 cụm endpoint gọn trong tầng `web/` (bảo toàn ranh giới `INV-1..INV-6`, không đụng vào `src/solvers/` hay sửa logic `Testing_System/`):

1. **`POST /api/benchmark-all`:**
   * Chạy tuần tự cả 6 thuật toán (`EDF`, `WSPT`, `LST`, `SCORED_GREEDY`, `BACKTRACK`, `HYBRID_ALNS`) trên cùng input; lưu ý đưa **`raw_tasks` chưa áp buffer** vào `ScheduleEvaluator.evaluate()` + `rank_cross_solver_reports()` để không bị nhân buffer kép ở `P4.1`.
   * Trả về cùng lúc `ranking` (6 hàng chuẩn `CrossSolverEntry`), `schedules_by_solver` (để Frontend chuyển đổi 6 thuật toán `0ms` từ cache), và `column_glossary` (dữ liệu phụ lục biến cho Chế độ Bảng Chấm Điểm).
2. **`POST /api/solver-weights`:**
   * Nhận cùng payload input (`commitments`, `tasks`), gọi hàm đọc ngữ cảnh (không cần chạy full search) để trả về: `per_task_weights` (`α`, `planned_min`, `slack_hours`, `urgency_score`, `smith_ratio`, `dynamic_slack`, `descendant_count`), `profile_weights` (`rho_total`, `rho_deadline`, `circadian_curve`), `config_constants` từ [`src/config.py`](../group03-smartschedule-baseline/src/config.py), và `weights_glossary` (phụ lục định nghĩa đầy đủ cho UI).
3. **`GET /api/test-suites/catalog` & `POST /api/test-suites/load`:**
   * Trả danh mục & nạp dữ liệu từ cả 4 nguồn: `Presets`, `T01–T10`, `InputGenerator` (`Regime 1..6` + `seed`), và `FuzzGenerator v2` (`LOOSE`/`TIGHT`/`OVERLOAD` + `seed`, trả kèm `witness_schedule` đã chấm nếu có).

---

## V. Lộ Trình Triển Khai Cho Teammate & Tiêu Chí Nghiệm Thu (`DoD`)

1. **Pha 1 — Backend Mở Rộng & Tách Static Module:**
   * Bổ sung `POST /api/benchmark-all`, `POST /api/solver-weights` và `/api/test-suites/*` vào [`web/api.py`](../group03-smartschedule-baseline/web/api.py); viết unit test kiểm tra khớp số liệu với `Testing_System` và `src/config.py`.
   * Cấu hình serve thư mục `web/js/` (ES Modules sạch, không cần bước build phức tạp để `uvicorn` & `Dockerfile` chạy trực tiếp).
2. **Pha 2 — Xây Mới Khung UI Gọn & Khung Input 3 Tab (Song Song Tự Điền Tay + Nhập Nhanh AI):**
   * Dựng Top Bar + Thanh chuyển 6 thuật toán + Modal/Drawer **Input 3 Tab** (Tab Tasks hỗ trợ tự điền tay đủ trường lẫn điền sẵn từ câu tự nhiên; Tab Commitments có giờ ngủ + Lịch cố định + Import `.ics`; Tab Profile/Habits + Thói quen/Nhịp sinh học/EWMA).
3. **Pha 3 — Xây 2 Chế Độ Xem Lịch (`Lịch Kéo Trượt` & `List Trình Tự Thời Gian`) + Tương Tác Trực Tiếp:**
   * Kéo trượt mượt `7/14 ngày`, phân tách `Quá khứ / Hiện tại (vạch NOW) / Tương lai`, kéo-thả `PINNED`, *"Tại sao xếp giờ này?"*, Focus Timer → Check-in M7, Báo sự cố (`Local Repair`) & Overload Rescue, Export `.ics/.csv/.json`, Auth Tài khoản.
4. **Pha 4 — Xây Chế Độ Soi Trọng Số & Bảng Chấm Điểm 6 Thuật + 2 Phụ Lục Dev:**
   * Nút `🎛️ Trọng Số` → hiển thị trọng số từng task, đường cong sinh học, guardrails [`src/config.py`](../group03-smartschedule-baseline/src/config.py) kèm Phụ lục định nghĩa công thức/con số bên dưới.
   * Nút `📊 Chấm Điểm 6 Thuật` → Bảng đầy đủ cột chuẩn [`Solver_Benchmark_Report.md`](Solver_Benchmark_Report.md) + tô màu cảnh báo + mở Top `ICEE` + **Phụ lục giải nghĩa biến gốc, ngưỡng & ý nghĩa cho Dev** ngay bên dưới.
5. **Pha 5 — Cập Nhật Kiểm Thử UI & Chạy Nghiệm Thu Toàn Dự Án:**
   * Vì UI mới xây độc lập, cập nhật lại các test cũ đang kiểm tra chuỗi DOM/ID của giao diện cũ (nếu có trong `verification_tests/`) cho khớp cấu trúc module mới, giữ nguyên toàn bộ test API & nghiệp vụ.
   * Nghiệm thu bắt buộc xanh 100%: `python -B -m pytest Testing_System/tests -v`, `clean_runner.py --all`, `benchmark_runner.py`, và test tay mọi luồng trên desktop & mobile.
