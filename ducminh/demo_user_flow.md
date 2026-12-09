[← Mục lục (README.md)](./README.md)

# Kịch bản Demo SmartSchedule theo User Flow (Tắt Developer Mode)

Kịch bản được thiết kế thành **12 Chặng (36 Cases)** theo câu chuyện xuyên suốt của một sinh viên: từ lúc mở app lần đầu → cá nhân hóa nhịp sinh học → tương tác Trợ lý Chat AI → chỉnh tay trên Lịch & Bàn thủ công → xử lý sự cố/quá tải → theo dõi tiến độ → thích ứng tuần mới & xuất lịch. Đi hết kịch bản này sẽ trình diễn toàn bộ các tính năng phía người dùng (User Mode) mà không bật Developer Mode.

---

## CHUẨN BỊ TRƯỚC KHI DEMO (5 PHÚT)

1. **Khởi chạy server** ở chế độ người dùng (không bật Dev Mode):
   ```powershell
   python -m smartschedule.main --serve --host 127.0.0.1 --port 8000
   ```
2. **Làm sạch trạng thái để Onboarding tự mở**: mở trình duyệt ẩn danh (Incognito) hoặc xóa `localStorage` + bấm `⚙️ → 🔄 Đặt lại tuần hiện tại` trước đó (hoặc xóa `data/runtime/local_state.db` trước khi bật server).
3. **Chuẩn bị sẵn 3 file mẫu trong 1 thư mục `DemoFiles/`**:
   - **File 1 — Thời khóa biểu `.ics`**: dùng sẵn [sample_test_schedule.ics](../data/presets/sample_test_schedule.ics). *(Lưu ý nhỏ: 3 hạn nộp LMS trong file này đang ghi ngày `2026-12-02..04` — nếu ngày demo đã qua ngày đó thì 3 việc sẽ hiện ở dải **Việc quá hạn (`PAST_DUE`)** để bạn demo luôn tính năng đó; còn nếu muốn 3 việc tự xếp vào tuần demo thì sửa 3 ngày `DTSTART` sang Thứ 4–6 của tuần đang demo.)*
   - **File 2 — Đề bài đồ án `.md` (hoặc `.pdf`)**: tạo file `DoAn_CSDL.md` gồm 4 phần có trọng số điểm & phụ thuộc, ví dụ:
     ```markdown
     # Đồ án Cơ sở dữ liệu (chiếm 30% tổng điểm)
     Deadline: 2026-12-18 23:59
     ## Phần 1: Thiết kế lược đồ ERD (15 điểm) - khoảng 60 phút
     ## Phần 2: Cài đặt SQL & tạo bảng dựa trên Phần 1 (25 điểm) - 90 phút
     ## Phần 3: Viết truy vấn tối ưu & kiểm thử (30 điểm) - 90 phút
     ## Phần 4: Viết báo cáo tổng kết sau khi hoàn thành kiểm thử (30 điểm) - 60 phút
     ```
   - **File 3 (tùy chọn)**: 1 file PDF chỉ chứa ảnh scan (để show bộ lọc tự chặn PDF scan ảnh).
4. **Chuẩn bị sẵn API Key** (Gemini hoặc DeepSeek) để nhập trong phần Cài đặt `⚙️` ngay trước/đầu buổi demo.
5. **Mẹo show tính năng "Công việc quá giờ chưa xác nhận"** (không cần Dev Mode): nếu muốn thanh đỏ `⚠️ Công việc trong quá khứ chưa xác nhận` tự bật thật trong lúc demo, bạn có thể tạo 1 việc ngắn `15 phút` ở khung giờ sát hiện tại (vd. bắt đầu trước lúc tới Chặng 10 khoảng 15–20 phút) để đồng hồ thực tự đóng băng nó khi trôi qua giờ.

---

## CHẶNG 1: KHỞI ĐẦU LẦN ĐẦU (ONBOARDING), GIAO DIỆN & QUY TẮC

> **Features được show**: Onboarding 30s, khóa giờ ngủ tối thiểu `≥6h` (H2/P6), tạo tuần thực 14 ngày, Cấu hình AI Key, 3 Theme giao diện, Thu gọn Sidebar, 2 thẻ trợ giúp quy tắc `?`, phím `Esc`.

- **Case 1.1 — Thiết lập nhanh 30 giây & Ràng buộc giờ ngủ `≥6h`**:
  - *Thao tác*: Mở `http://127.0.0.1:8000` → Modal **Thiết lập nhanh** (`#onboardingModal`) tự bật.
  - *Thử lỗi trước*: Nhập giờ ngủ `01:00 → 05:00` (chỉ 4 tiếng) → bấm `🚀 Tạo lịch trống tuần này` → chỉ thầy thấy hệ thống **chặn lại và báo lỗi đỏ bắt buộc ngủ ≥ 6 giờ**.
  - *Nhập đúng*: Đổi lại `23:30 → 06:30`, chọn khung giờ tập trung `Cân bằng`, thói quen ước lượng `Thỉnh thoảng` → bấm `🚀 Tạo lịch trống tuần này`.
- **Case 1.2 — Nhập AI Key & Trải nghiệm Giao diện / Trợ giúp**:
  - *Thao tác*:
    1. Bấm `⚙️` (Topbar) → mục **AI Chatbot**: chọn `Gemini` (hoặc `DeepSeek`), dán API Key → bấm `Lưu Key` → chỉ thầy trạng thái xác thực live hiện tên model đang chạy.
    2. Bấm icon chiếc lá **Đổi giao diện** → lần lượt chuyển qua `Sáng tối giản (Light)` → `Rừng đêm (Dark)` → quay lại `Rừng cây (Botanical)` (có ảnh nền ambient + kính mờ).
    3. Bấm nút `☰` góc trên trái để đóng/mở **Thanh điều hướng trái**.
    4. Di chuột / click vào 2 nút `?` ở góc dưới Sidebar: **Quy tắc hiện tại** (hiện giờ ngủ, đệm 15p sau thức dậy, trần 2 việc nặng/ngày, hệ số trừ hao) và **Cơ chế Highlight cell** → bấm `Esc` để đóng nhanh.

---

## CHẶNG 2: CÁ NHÂN HÓA NHỊP SINH HỌC & NHẬP LỊCH NỀN

> **Features được show**: Tab Nhịp Sinh Học, Trắc nghiệm Spotlight 6 câu, Hồ sơ ngôn ngữ đời thường, Form chỉnh hệ số trực tiếp, Biểu đồ sóng năng lượng 24h SVG bấm xoay mức, Nút preset Sáng sớm/Cú đêm, Modal 3 tab (`#inputModal`), Tạo nhanh 3 bữa ăn, Nhập `.ics` có xem trước.

- **Case 2.1 — Trắc nghiệm Nhịp sinh học Spotlight 6 câu**:
  - *Thao tác*: Vào tab `🌿 Nhịp Sinh Học` → bấm `🚀 Bắt đầu` → trả lời lần lượt 6 câu hỏi từng bước (chỉ thầy hiệu ứng tự chuyển câu mượt + chấm tiến độ) → Hoàn tất.
  - *Chỉ thầy xem*: 4 thanh tâm trạng theo buổi (`Sáng / Trưa-chiều / Tối / Đêm muộn`) và 6 thẻ tóm tắt tự quy đổi ngôn ngữ đời thường (vd. `1 giờ dự kiến → 1 giờ 15 phút` trừ hao).
- **Case 2.2 — Tương tác Biểu đồ Sóng 24h & Chỉnh trực tiếp hệ số**:
  - *Thao tác*:
    1. Bấm trực tiếp vào vùng **Buổi sáng** / **Buổi tối** trên **Biểu đồ sóng 24h SVG** → sóng năng lượng uốn lượn đổi mức `1 → 2 → 3` tức thì.
    2. Thử 2 nút preset nhanh trên cùng (`🌅 Sáng sớm` / `🌙 Cú đêm`).
    3. Chỉnh 1 mục trong form hồ sơ (vd. phong cách chạy hạn `Làm sớm đầu tuần`) → bấm **Lưu hồ sơ**.
- **Case 2.3 — Nạp lịch cố định, 3 bữa ăn & Nhập Thời khóa biểu `.ics` có xem trước**:
  - *Thao tác*:
    1. Từ `🌿 Nhịp Sinh Học`, bấm `⚙️ Thói quen` (mở **Modal Thiết lập 3 tab `#inputModal`**).
    2. Sang tab **2. Lịch cố định & Ngủ** → bấm `+ Tạo nhanh 3 bữa ăn mẫu` (thêm Sáng/Trưa/Tối 1 chạm) → bấm chọn tệp `.ics` (`sample_test_schedule.ics`) → chỉ thầy **khung xem trước tự tách riêng Sự kiện cố định lặp tuần (RRULE) vs Hạn nộp bài tập LMS** → bấm `✔️ Nạp tất cả vào lịch`.
    3. Sang tab **3. Nhịp sinh học & Thói quen** → thêm 1 thói quen (vd. `Chạy bộ`, 3 buổi/tuần, 45p, Buổi chiều).
    4. Sang tab **1. Công việc** → gõ thử 1 câu vào ô **Điền nhanh ngôn ngữ tự nhiên**: `"Ôn tập Mạng máy tính 90 phút hạn tối thứ 6 gấp"` → bấm điền nhanh để thấy form tự điền sẵn → mở mục **Tùy chọn nâng cao** chỉ thầy xem trước bộ đệm (`90p gốc → 120p dự phòng`), chọn chia phiên / `start_after` / chọn việc tiên quyết `depends_on` (thử tạo vòng lặp nếu có 2 việc để show bộ chặn vòng lặp DFS) → bấm `Hoàn tất & Xem lịch`.

---

## CHẶNG 3: TRỢ LÝ CHAT AI — PHÒNG VỆ AN TOÀN & THÊM LỊCH LẶP

> **Features được show**: Scope Guard 2 tầng, Tán gẫu nhỏ, Thêm lịch cố định + DEF-1 chống bịa giờ kết thúc, Fast-Path hoàn tất nháp 0 API, DEF-2 chống trùng lịch + chip dời bữa ăn.

- **Case 3.1 — Scope Guard (Chặn câu hỏi ngoài phạm vi) & Chào hỏi**:
  - *Thao tác*: Bấm logo `SmartSchedule` góc trên trái về tab `💬 Trợ lý xếp lịch`.
  - *Prompt 1*: `Giải giúp mình phương trình x^2 - 5x + 6 = 0 và viết code Python sắp xếp mảng`
  - *Chỉ thầy xem*: Hệ thống chặn ngay lập tức (0 lượt gọi LLM), từ chối lịch sự và gợi ý chip quay lại lập lịch.
  - *Prompt 2*: `Chào bạn, bạn giúp gì được cho mình?` → nhận câu chào & 3 chip khởi đầu.
- **Case 3.2 — Thêm lịch cố định thiếu giờ kết thúc (DEF-1) + Trả lời nhanh Fast-Path (0 API)**:
  - *Prompt 1*: `Thêm lịch học tiếng Anh vào thứ 3 và thứ 5 lúc 18h`
  - *Chỉ thầy xem*: AI **không tự bịa giờ kết thúc** (DEF-1), hỏi lại thời lượng kèm các chip `30p / 60p / 90p / 2h` đã lọc không đụng lịch (chỉ thanh pill `Đang bổ sung thông tin...` có nút `✕ Hủy`).
  - *Prompt 2*: bấm chip hoặc gõ `90 phút` → hoàn tất tức thì bằng Fast-Path.
- **Case 3.3 — DEF-2 Chặn trùng giờ ăn / giờ ngủ & Gợi ý khung giờ trống thật**:
  - *Prompt*: `Xếp cho mình làm bài tập Triết học từ 12:00 đến 13:00 ngày mai` *(trùng bữa ăn trưa 12:00–12:45)*.
  - *Chỉ thầy xem*: Hệ thống phát hiện va chạm `FIXED_EVENT`, từ chối xếp đè, trả về tối đa **3 chip khung giờ trống xác thực** (DEF-4) kèm chip đặc biệt `🍽️ Dời bữa ăn để xếp...`.

---

## CHẶNG 4: CHAT AI — 1–3 PHƯƠNG ÁN, XEM TRƯỚC, TẠO LẠI, SMART TRIAGE & HOÀN TÁC

> **Features được show**: Sinh 1–3 phương án (`PROPOSED_OPTIONS`), Modal Xem trước (`#optionPreviewModal`), Tạo lại phương án không tốn LLM, Chọn & Hoàn tác (Toast + Chat Undo), Smart Triage (`AUTO_APPLIED`), Hỏi lại khi thiếu thời lượng & Hủy bản nháp.

- **Case 4.1 — Thêm việc linh hoạt → So sánh 1–3 phương án → Xem trước → Đề xuất thêm → Chọn & Hoàn tác**:
  - *Prompt*: `Thêm việc làm báo cáo Nhập môn AI 2 tiếng, nộp trước tối Thứ Sáu`
  - *Chỉ thầy xem*:
    1. Trợ lý trả về **2–3 thẻ phương án** (tối ưu sinh học / chia nhỏ phiên / khung giờ thay thế) kèm tóm tắt thay đổi in đậm, chưa làm xáo trộn lịch thật.
    2. Bấm `👁️ Xem trước` trên Phương án 1 → mở `#optionPreviewModal` (khối cũ làm mờ, khối mới đề xuất nổi bật + badge `Mới`) → bấm `← Quay lại Chatbot`.
    3. Bấm `🔄 Đề xuất thêm 1–3 option khác` → sinh ngay phương án mới không trùng lặp (chạy cục bộ, không gọi lại LLM).
    4. Bấm `✓ Chọn ngay` trên 1 phương án → lịch cập nhật, hiện Toast kèm nút **`↩ Hoàn tác`**.
    5. Thử gõ `hoàn tác` vào chat (hoặc bấm `↩ Hoàn tác` trên Toast) → lịch quay nguyên trạng thái cũ! Sau đó chọn lại phương án để giữ việc đó trên lịch.
- **Case 4.2 — Smart Triage (Ép giờ cụ thể → Tự xếp liền)**:
  - *Prompt*: `Xếp giúp mình đọc tài liệu Hệ điều hành từ 15:30 đến 16:30 ngày mai` *(chọn 1 khung giờ đang trống)*.
  - *Chỉ thầy xem*: Vì người dùng chỉ định rõ giờ và không gây rơi việc, Smart Triage tự động áp dụng ngay (`AUTO_APPLIED`) không bắt chọn lại 3 phương án, vẫn có nút Hoàn tác 1 chạm. *(Ghi chú với thầy: có thể tắt công tắc này trong `⚙️` nếu muốn luôn xem 3 phương án.)*
- **Case 4.3 — Hỏi bổ sung khi thiếu thông tin & Hủy nháp**:
  - *Prompt 1*: `Thêm việc chuẩn bị slide thuyết trình` *(cố tình bỏ trống cả thời lượng lẫn hạn)*.
  - *Chỉ thầy xem*: AI hỏi lại rõ ràng kèm chip thời lượng.
  - *Prompt 2*: Gõ `hủy` (hoặc bấm `✕ Hủy`) → hủy sạch bản nháp.

---

## CHẶNG 5: CHAT AI NÂNG CAO — HÀNG LOẠT, PHỦ ĐỊNH, PHỤ THUỘC DAG, ĐỊNH LƯỢNG & FILE ĐÍNH KÈM

> **Features được show**: Batch nhiều việc, Khung ngày tương đối + Định mức mỗi ngày, Phủ định né buổi/ngày (P12b), Phụ thuộc tuần tự DAG (P10), Việc định lượng & Khóa thời lượng chính xác, Phân tích tài liệu đính kèm (P14a Checklist + Cảnh báo ước lượng thiếu `<50%` + Kéo-thả `.ics`), Chặn thời gian quá khứ.

- **Case 5.1 — Khung ngày tương đối + Định mức ngày + Phủ định né buổi (P12b) + Phụ thuộc DAG (P10)**:
  - *Prompt*: `Trong 3 ngày tới, mỗi ngày ôn Giải tích 1 tiếng, tránh buổi tối, làm xong rồi mới làm bài tập lớn Giải tích 2 tiếng nộp trước Chủ Nhật`
  - *Chỉ thầy xem*: Tự hiểu khung 3 ngày, định mức `1h/ngày` (chia 3 buổi), né hoàn toàn buổi tối, và khóa thứ tự **Ôn Giải tích → Bài tập lớn Giải tích** (P10). Chọn 1 phương án để áp dụng.
- **Case 5.2 — Việc định lượng không đính kèm & Khóa thời lượng chính xác (tắt buffer)**:
  - *Prompt*: `Luyện 3 đề thi thử Tiếng Anh, mỗi đề kéo dài đúng 60 phút, hạn trước tối Thứ Bảy`
  - *Chỉ thầy xem*: Tự bung thành 3 việc `Đề 1..3`, mỗi đề đúng `60p` (không bị cộng thêm buffer vì có từ "đúng"). Chọn 1 phương án.
- **Case 5.3 — Kéo-thả Tài liệu đính kèm (`.md`/`.pdf`) tách Checklist việc con (P14a)**:
  - *Thao tác*: Kéo-thả file `DoAn_CSDL.md` vào khung chat → gõ `Phân tích file này và tách thành các bước làm giúp mình`.
  - *Chỉ thầy xem*: Hiện **Thẻ Checklist tài liệu** gồm 4 bước kèm liên kết `Sau #idx`, tải nhận thức, thời lượng sửa được và ô chọn ngày hạn. Bỏ tick Phần 1 (giả sử đã làm rồi), chỉnh phút Phần 2, rồi bấm **`✨ Xếp lịch các bước đã chọn`** → tự tạo chuỗi DAG và gắn badge `📎 1 tệp` lên các ô lịch!
- **Case 5.4 — Cảnh báo ước lượng quá thấp so với đề bài (`<50%`)**:
  - *Thao tác*: Kéo-thả lại `DoAn_CSDL.md` → gõ `Làm bài trong file này khoảng 30 phút nộp Thứ Sáu`.
  - *Chỉ thầy xem*: Hệ thống so sánh `30p < 50%` tổng đề xuất (`300p`), bật cảnh báo và đưa 2 chip cho chọn dùng theo tài liệu hay giữ 30p (chọn hủy hoặc bỏ qua để không thêm trùng).
- **Case 5.5 — Chặn đặt lịch vào quá khứ (`TIME_IN_PAST`)**:
  - *Prompt*: `Xếp cho mình ôn bài lúc 7h sáng hôm qua`
  - *Chỉ thầy xem*: Bị chặn lịch sự kèm gợi ý dời sang khung giờ tương lai.

---

## CHẶNG 6: CHỈNH SỬA HỘI THOẠI, TIÊU CHÍ ẨN, SẮP XẾP ĐỘ KHÓ, HỒ SƠ & HỎI LỊCH

> **Features được show**: Sửa tiêu chí ẩn bằng đại từ hồi chỉ (SHA-256 Tracer), Dời buổi & Cấm ngày, Sửa lịch cố định, Cập nhật thói quen & Anti-Echo (DEF-6), Lệnh gộp Compound Action, Sắp xếp lại 7 chế độ / 3 phương án Pareto, Hỏi lịch & Hỏi tiến độ việc, Xóa lịch sử chat.

- **Case 6.1 — Sửa tiêu chí ẩn bằng đại từ hồi chỉ & Dời buổi / Cấm ngày**:
  - *Prompt 1*: `Bài tập lớn Giải tích hơi nặng, chia nhỏ mỗi buổi 45 phút và ưu tiên buổi sáng`
  - *Prompt 2*: `Đừng xếp bài đó vào thứ 6, dời sang thứ 5 giúp mình`
  - *Chỉ thầy xem*: Tự nhận diện đúng bài qua ngữ cảnh/SHA-256, tách phiên 45p, đưa về buổi sáng và tránh Thứ 6.
- **Case 6.2 — Sửa lịch cố định & Chống nhân đôi thói quen (DEF-6 Anti-Echo)**:
  - *Prompt 1*: `Đổi giờ học tiếng Anh sang 18h30`
  - *Prompt 2*: `Không chạy bộ vào thứ 5 nhé`
  - *Chỉ thầy xem*: Cập nhật đúng lịch cố định và gắn `avoid_days = Thursday` cho thói quen *Chạy bộ* sẵn có chứ **không tạo thói quen thứ hai**.
- **Case 6.3 — Sắp xếp lại theo độ khó (Pareto 3 phương án)**:
  - *Prompt*: `Sắp xếp lại các bài tập theo độ khó giúp mình`
  - *Chỉ thầy xem*: Đưa ra ngay 3 phương án tương phản: **Dễ → Khó**, **Khó → Dễ**, và **Cân bằng theo nhịp sinh học (Bio-Sync)**. Chọn 1 phương án.
- **Case 6.4 — Lệnh gộp (Compound Action) & Hỏi đáp lịch / Tiến độ**:
  - *Prompt 1*: `Xóa Đề 3 tiếng Anh và đánh dấu mình đã làm xong Đề 1 trong 55 phút` *(1 câu 2 hành động nguyên tử, ghi log thực tế M7)*.
  - *Prompt 2*: `Thứ 5 tuần này mình có lịch gì?` → liệt kê đủ lớp cố định, khối học và deadline.
  - *Prompt 3*: `Mình còn những việc nào chưa xong?` → trả về danh sách việc chưa xong + nút bấm mở nhanh **Task Tracker**.
- **Case 6.5 — Xóa lịch sử đoạn chat mà giữ nguyên lịch**:
  - *Thao tác*: Bấm `🧹 Xóa chat` trên Topbar → khung chat sạch sẽ nhưng lịch trình hoàn toàn nguyên vẹn.

---

## CHẶNG 7: MODAL THÊM VIỆC NHANH 3 TRƯỜNG + AI GỢI Ý (`+ Thêm việc`)

> **Features được show**: Modal `#quickAddTaskModal` 3 tab (Nhiệm vụ / Lịch cố định / Thói quen), Tự động gợi ý 3 phương án theo slot trống thực khi bỏ trống ô, Tự tách đa buổi ≥150p nối DAG, Đính kèm tệp trong Quick Add.

- **Case 7.1 — Bỏ trống thời lượng & hạn → AI tự gợi ý 3 phương án theo slot trống thực**:
  - *Thao tác*: Bấm nút xanh `+ Thêm việc` (Topbar) → chỉ gõ Tên `Ôn thi cuối kỳ Cấu trúc dữ liệu`, **bỏ trống Thời lượng & Hạn chót** → bấm **Thêm**.
  - *Chỉ thầy xem*: Thay vì báo lỗi thiếu ô, hệ thống tự quét khung giờ trống thực và bung ra **3 phương án** (Nhanh / Tiêu chuẩn / Chuyên sâu — phương án ≥150p hiện sẵn badge `✂️ Tách N buổi`). Bấm `↻ Làm mới` thử, rồi bấm `Chọn & Thêm` phương án nhiều buổi → tự tạo chuỗi việc nối tiếp và nhảy thẳng sang Lịch tuần!
- **Case 7.2 — Lướt nhanh 2 tab còn lại trong Quick Add**: mở lại `+ Thêm việc`, cho thầy xem nhanh tab `📌 Lịch cố định (Ăn, Ngủ, Lớp)` và `🔁 Thói quen hằng ngày` (có 4 preset 1 chạm), rồi đóng bằng `Esc`.

---

## CHẶNG 8: LỊCH TRÌNH TUẦN, COPILOT, KÉO-THẢ SNAP 15P & CHI TIẾT PHIÊN HỌC

> **Features được show**: Tab Lịch (`#viewCalendar`), đổi 1/3/5/7 ngày, Scrubber ngày, Tuần ngoài kế hoạch, Ẩn/hiện giờ ngủ, Đệm 15p thức dậy, Lớp nền sinh học, Vạch đỏ thời gian thực, Thu gọn/Mở lại Copilot, Banner cập nhật 8s, Ghim Highlight chuột phải, Kéo-thả HTML5 snap 15p + nháy đỏ va chạm, Modal Chi tiết phiên học (Overrun `+30p`, 3 gợi ý dời giờ AI, Check-in M7, Hoàn thành cập nhật thanh tiến độ).

- **Case 8.1 — Điều hướng Lịch & Kiểm soát góc nhìn**:
  - *Thao tác*:
    1. Bấm nút `Tuần (7 ngày)` trên Topbar → chuyển sang `3 ngày`, rồi kéo **Thanh trượt Scrubber** ở đầu lịch, bấm `Tuần sau` (hiện **Banner tuần ngoài kế hoạch** + nút `← Về tuần đang lập lịch`), bấm `Hôm nay`, đổi lại `7 ngày`.
    2. Mở `⚙️` → bỏ tích `Ẩn khung giờ ngủ` để chỉ thầy thấy **Khung giờ ngủ** và dải màu hổ phách **`☀️ Nghỉ 15p sau thức dậy`**, rồi tích ẩn lại cho gọn.
    3. Bấm `⇥` thu gọn Copilot bên phải → chỉ nút nổi `💬 Mở trợ lý` góc dưới phải → bấm mở lại, gõ 1 câu ngắn vào Copilot (vd. `"Thêm việc đọc chương 5 trong 45 phút hạn Chủ Nhật"`) và chấp nhận → chỉ thầy **Banner cập nhật 8 giây** + ô mới nháy sáng xanh và tự cuộn tới đúng ô đó.
- **Case 8.2 — Ghim Highlight & Kéo-thả trực tiếp (Snap 15 phút + Va chạm đỏ)**:
  - *Thao tác*:
    1. **Click chuột phải** (hoặc bấm `📌`) lên 1 khối việc → viền đậm khóa Highlight hiện ra.
    2. Kéo 1 khối việc khác rà qua **Lớp học cố định** hoặc **Khối vừa ghim** → hiện khung bóng `🚫` → cố tình thả ra → **phần tử va chạm nháy đỏ rung 1.5s** và chặn thả.
    3. Kéo thả sang 1 khoảng trống (ghost `📌`) hoặc đè lên 1 ô chưa ghim (ghost `⚡ đẩy ô khác`) → ô tự chuyển chỗ và tự khóa Highlight.
- **Case 8.3 — Modal Chi tiết phiên học (`#blockModal`): Kéo dài (Overrun), Dời giờ AI & Hoàn thành**:
  - *Thao tác*:
    1. Click trái vào 1 khối việc có gắn tệp đính kèm (`DoAn_CSDL`) → chỉ thầy phần tệp đính kèm & lý do xếp lịch bằng tiếng Việt tự nhiên.
    2. Bấm `⏳ Chưa hoàn thành` → Tab `1. Kéo dài thêm giờ` → bấm `+30 phút` → bấm `Thêm giờ & xếp lại` (sửa cục bộ).
    3. Mở lại khối đó → `⏳ Chưa hoàn thành` → Tab `2. Dời sang khung giờ khác` → chỉ thầy **3 khung giờ gợi ý AI** + bộ chọn ngày/giờ thủ công → chọn 1 gợi ý để dời.
    4. Click 1 khối việc hôm nay → mở chi tiết mở rộng → nhập số phút thực tế vào ô Check-in (hoặc bấm thẳng **`✅ Đã hoàn thành`**) → chỉ thầy **Thanh tiến độ ngày trên cùng** tự động tăng `%` ngay lập tức!

---

## CHẶNG 9: BÀN XẾP LỊCH THỦ CÔNG CHIA ĐÔI 2/3 + 1/3 (MANUAL WORKBENCH)

> **Features được show**: Modal `#manualWorkbenchModal`, Lịch trái 2/3 trượt 14 ngày, Khóa/mở Highlight, Kéo ngược lịch→khay, Tạo ô việc mới, Menu chuột phải 6 lệnh (Rename / Split / Resize / Deadline / Merge nhiều ô / Delete), Thêm Cố định tự đẩy ô đụng ra khay, Thêm Thói quen sinh thẻ kéo-thả, Mini-Chat điều khiển trực tiếp, Tự xếp nốt & Lưu không nhân đôi buffer.

- **Case 9.1 — Mở Workbench & Kéo-thả 2 chiều**:
  - *Thao tác*: Bấm `🛠️ Sửa thủ công` trên Topbar.
  - *Chỉ thầy xem*: Lịch trái 2/3 (mọi khối hiện có mặc định được Khóa Highlight; nút `◀`/`▶` trượt trong 14 ngày; checkbox `Hiện 00–06h`), Khay phải 1/3 và Mini-Chat.
  - Bấm `✏️` đổi tên inline 1 khối chia nhiều phần (chỉ thầy các phần anh em tự đổi tên đồng bộ).
  - Kéo 1 khối từ **Lịch trái thả sang Khay phải** → khối biến thành thẻ chờ trong khay.
- **Case 9.2 — 6 lệnh chuột phải & 7 công cụ inline trên Khay phải**:
  - *Thao tác*:
    1. Bấm `+ Ô việc` tạo nhanh 1 ô 60p → đặt tên `Ôn tập nhanh`.
    2. **Chuột phải** (hoặc bấm `⋮`) lên 1 ô `≥60p` → chọn `✂️ Tách nhỏ ô này (Split)` → tách thành **2 phần**.
    3. Chuột phải 1 ô → thử `⏱️ Thay đổi thời lượng` & `📅 Đặt hạn chót`.
    4. Giữ `Ctrl` + click chọn **2 ô** trong khay → bấm `🔗 Gộp (2)` → nhập tên chung để gộp thành 1 ô duy nhất.
    5. Bấm `📌 + Cố định/Ngủ` → tạo nhanh 1 lịch bận đè lên 1 khối đang nằm trên lịch trái → chỉ thầy khối bị đụng **tự động bị đẩy sang Khay phải**.
    6. Bấm `🔁 + Thói quen` → thêm 1 thói quen (vd. `Đọc sách`, 2 buổi/tuần, 30p) → sinh ngay 2 thẻ kéo-thả trong khay.
- **Case 9.3 — Mini-Chat trực tiếp, Tự xếp nốt & Lưu**:
  - *Thao tác*:
    1. Kéo 1 thẻ từ khay thả thử vào ô đang khóa Highlight trên lịch trái (thấy **nháy viền đỏ**), rồi thả vào chỗ trống.
    2. Gõ vào **Mini-Chat** góc dưới phải: `tách ô đầu tiên thành 2 phần` → thực thi ngay lập tức không sinh thẻ chọn.
    3. Bấm `✨ Tự xếp nốt N ô còn lại` → hệ thống tự lấp toàn bộ khay vào chỗ trống tôn trọng mọi ô đang khóa.
    4. Bấm **`💾 Save — Cập nhật vào lịch hiện tại`** → quay về Lịch chính.

---

## CHẶNG 10: DANH SÁCH VIỆC, BÁO SỰ CỐ ĐỘT XUẤT, GỠ QUÁ TẢI & VIỆC QUÁ GIỜ

> **Features được show**: Tab Danh Sách Việc (3 sub-tab, bộ lọc, tìm kiếm, tự chèn dòng nghỉ 15p), Báo sự cố đột xuất qua Chat (bảo vệ Pin) & qua Modal (`LOCAL_INSERTION` / `RIPPLE_SHIFT` / `FULL_REBUILD`), Gỡ kẹt Quá tải O1–O4 + Xem trước What-If nét đứt, Thanh việc quá giờ chưa xác nhận & Modal Cứu hộ 3 phương án.

- **Case 10.1 — Tab Danh Sách Việc (`#viewList`)**:
  - *Thao tác*: Vào tab `📋 Danh Sách Việc`:
    - Thử các bộ lọc pill (`Hôm nay`, `Sắp tới`, `Đã xong` xem lịch sử, `Tất cả`), gõ vài chữ vào ô tìm kiếm, tích `Hiện giờ ngủ`, chỉ thầy các dòng tự động chèn **`☕ Nghỉ giải lao ngắn`** sau phiên sâu/≥90p.
    - Lướt sang sub-tab `🔁 Thói quen` (bấm 1 preset 1 chạm) và `📌 Lịch cố định` (sửa/xóa inline).
- **Case 10.2 — Báo sự cố đột xuất (Disruption & Local Repair ≥90% ổn định)**:
  - *Thao tác A (Qua Chat/Copilot — Bảo vệ ô Highlight)*: Gõ vào Copilot: `Ngày mai từ <giờ trùng với 1 khối đang Ghim Highlight> mình bận họp khẩn đột xuất 2 tiếng`.
    - *Chỉ thầy xem*: Hệ thống phát hiện va chạm ô đang khóa Highlight, **không tự ý phá khóa**, hiện 2 chip `🔓 Bỏ Highlight & vẫn chặn giờ bận` / `❌ Giữ nguyên lịch cũ`. Bấm xác nhận bỏ khóa → chỉ các khối va chạm bị dời, các khối khác đứng yên.
  - *Thao tác B (Qua Modal)*: Mở `⚙️ → ⚡ Báo bận đột xuất` (`#disruptionModal`) → chọn ngày/giờ, chỉ thầy 3 chế độ sửa (`Local Repair` / `Ripple Shift` / `Full Rebuild`) → bấm áp dụng → xem Toast báo **tỉ lệ ổn định %**.
- **Case 10.3 — Quá tải (Overload) & Xem trước Gỡ kẹt O1–O4 (What-If Preview)**:
  - *Thao tác*: Cố tình tạo quá tải bằng cách chat (hoặc thêm nhanh): `Thêm việc ôn thi tổng hợp 8 tiếng làm liền không chia nhỏ, nộp trước 22h ngày mai`.
  - *Chỉ thầy xem*:
    1. Trên Lịch tuần xuất hiện **Banner `🚨 Lịch bị kẹt`** và **Dải thu gọn `Chưa xếp được (N)`**.
    2. Bấm `Gợi ý gỡ kẹt nhẹ nhàng` → mở Modal `#overloadModal` với các phương án **O1–O4** (`Bỏ thói quen`, `Rút ngắn thời lượng`, `Cho phép chia nhỏ`, `Dời hạn việc ưu tiên thấp`).
    3. Bấm **`👁️ Xem thử`** ở phương án *Cho phép chia nhỏ* → Lịch hiển thị các **khối nét đứt What-If** kèm banner `Áp dụng phương án` / `Hoàn tác` → bấm `Áp dụng phương án` để giải cứu thành công!
- **Case 10.4 — Thanh việc quá giờ chưa xác nhận & Cứu hộ 3 phương án** *(nếu bạn đã chuẩn bị sẵn 1 phiên 15p trôi qua giờ)*:
  - *Thao tác*: Chỉ xuống thanh đỏ thu gọn `⚠️ 1 công việc trong quá khứ chưa xác nhận ^` ở góc dưới phải Lịch tuần → bấm mở rộng → bấm `⏳ Chưa xong` (nếu còn trống trước hạn sẽ tự xếp lại; nếu sát hạn/cạn slot sẽ mở **Modal Cứu hộ 3 phương án**: Nới hạn sớm nhất / Xếp một phần / Mở Bàn thủ công).

---

## CHẶNG 11: THEO DÕI CÔNG VIỆC, CẢM NHẬN TUẦN & THÍCH ỨNG TUẦN SAU

> **Features được show**: Modal Theo dõi công việc (`#taskTrackerModal`), Cảm nhận tuần (`#weeklyBioReviewModal` 4 câu + dữ liệu thực), Thích ứng xuyên tuần Pattern P13 (LoA-4).

- **Case 11.1 — Modal Theo dõi công việc (`#taskTrackerModal`)**:
  - *Thao tác*: Bấm vào pill `📋 Việc của bạn: U chưa xong · F đã xong` trên thanh tiến độ trên cùng → chỉ thầy 2 tab **`⏳ Chưa hoàn thành`** (lọc sạch lịch cố định/ăn/ngủ, cho tick `✓ Xong` hoặc `✏️ Sửa` ngay) và **`✅ Đã hoàn thành`** (lịch sử các việc vừa hoàn tất).
- **Case 11.2 — Đánh giá Cảm nhận tuần (`🔔 Cảm nhận tuần`)**:
  - *Thao tác*: Bấm nút `🔔 Cảm nhận tuần` trên Topbar → trả lời 4 câu hỏi cảm nhận (buổi học thoải mái nhất, độ dày lịch, độ dài mỗi ca, độ vừa vặn thời lượng dự phòng).
  - *Chỉ thầy xem*: Hệ thống tổng hợp câu trả lời + lịch sử hoàn thành/trễ nhịp thực tế, in ra các **kết luận cá nhân hóa** và nhịp học gợi ý tuần mới → bấm **`👍 Đồng ý, sắp lịch tuần tới như vậy nhé!`**.
- **Case 11.3 — Thích ứng xuyên tuần qua Chat (`ADAPT_NEXT_WEEK` — Pattern P13)**:
  - *Prompt*: `Tối ưu và học từ thói quen tuần này để chỉnh lịch tuần sau giúp mình`
  - *Chỉ thầy xem*: Hệ thống chạy chế độ **LoA-4 (Human-in-the-Loop)** — chỉ đề xuất trước hệ số `α` mới theo danh mục & thay đổi sở thích, kèm 2 chip `✅ Áp dụng cho tuần sau` / `✋ Giữ nguyên` (chỉ áp dụng khi người dùng đồng ý).

---

## CHẶNG 12: LƯU TRỮ BỀN VỮNG, XUẤT LỊCH & CHẾ ĐỘ OFFLINE FALLBACK

> **Features được show**: Tự lưu SQLite sống sót qua F5, Xuất `.ics`/`.csv`/`.json`, Dự phòng Offline 100% không cần API Key, Modal Xóa tất cả lịch (`#clearAllModal`).

- **Case 12.1 — Kiểm chứng lưu trữ SQLite**:
  - *Thao tác*: Nhấn **F5** tải lại toàn bộ trình duyệt → chỉ thầy toàn bộ lịch trình, nhịp sinh học, việc đã hoàn thành và lịch sử trò chuyện vẫn được khôi phục nguyên vẹn.
- **Case 12.2 — Xuất lịch đa định dạng**:
  - *Thao tác*: Mở `⚙️` → lần lượt bấm `Xuất .ics` (tải file iCalendar nhập thẳng vào Google Calendar / Apple Calendar / Outlook), `Xuất .csv`, `Xuất .json`.
- **Case 12.3 — Chốt điểm ấn tượng: Chế độ Offline Fallback (0 mạng / 0 API Key)**:
  - *Thao tác*: Mở `⚙️` → mục AI Chatbot bấm **`Xóa`** API Key → trạng thái đổi sang `⚙️ Chế độ Offline (Regex)`. Gõ thử vào Chat: `Thêm việc tổng kết tuần 45 phút hạn tối Chủ Nhật` → vẫn hiểu tiếng Việt, sinh phương án và xếp lịch bình thường!
- **Case 12.4 — Đóng màn (tùy chọn)**: Mở `⚙️ → Xóa tất cả lịch…` để chỉ thầy modal xác nhận có checkbox bảo vệ `Lịch cố định & thói quen` (nhấn `Hủy` để giữ lại lịch đẹp trên màn hình cho phần hỏi đáp với thầy).

---

## BẢNG RÀ SOÁT NHANH TRƯỚC GIỜ LÊN SÂN KHẤU

| Nhóm tính năng (User Mode) | Đã phủ ở Chặng |
|---|---|
| Onboarding 30s, Giờ ngủ `≥6h`, Theme (3 chủ đề), Sidebar, Thẻ quy tắc `?`, `Esc` | Chặng 1 |
| Tab Nhịp sinh học, Quiz 6 câu, Sóng 24h SVG, Modal 3 tab, 3 bữa ăn, Nhập `.ics` | Chặng 2 |
| Scope Guard, DEF-1 (chặn bịa giờ), Fast-Path 0 API, DEF-2 (trùng lịch + dời bữa ăn) | Chặng 3 |
| 1–3 Phương án, Modal Preview, Tạo lại 0 LLM, Smart Triage, Undo (Toast & Chat), Hủy nháp | Chặng 4 |
| Batch, Khung ngày & Định mức ngày, P12b (né buổi), P10 (DAG), Định lượng/Chính xác, P14a File đính kèm (`<50%`), Chặn quá khứ | Chặng 5 |
| SHA-256 Hồi chỉ, Dời buổi/Cấm ngày, Sửa lịch cố định, DEF-6 Anti-Echo, Pareto độ khó, Compound Action, Hỏi lịch/tiến độ, Xóa chat | Chặng 6 |
| Quick Add 3 trường + AI gợi ý 3 phương án theo slot trống + Tự tách đa buổi | Chặng 7 |
| Lịch tuần (1/3/5/7 ngày, Scrubber, Ngủ/Đệm 15p, Copilot, Banner 8s), Ghim chuột phải, Kéo-thả 15p & va chạm đỏ, Chi tiết phiên (Overrun, 3 gợi ý dời, Check-in, Hoàn thành) | Chặng 8 |
| Bàn thủ công 2/3+1/3 (Kéo 2 chiều, Đổi tên đồng bộ, 6 lệnh chuột phải, Split/Merge/Resize/Deadline, Cố định đẩy ô, Thói quen sinh thẻ, Mini-Chat, Tự xếp nốt, Save) | Chặng 9 |
| Tab Danh sách (3 sub-tab, lọc, tìm kiếm, dòng nghỉ 15p), Báo sự cố (Chat bảo vệ Pin + Modal 3 mode), Gỡ quá tải O1–O4 + What-If, Việc quá giờ & Cứu hộ 3 phương án | Chặng 10 |
| Thanh tiến độ ngày, Task Tracker 2 tab, Cảm nhận tuần 4 câu, Thích ứng tuần sau P13 | Chặng 11 |
| Bền vững SQLite (F5), Xuất `.ics`/`.csv`/`.json`, Offline Fallback không cần API Key, Clear All Modal | Chặng 12 |

---

[← Mục lục (README.md)](./README.md)
