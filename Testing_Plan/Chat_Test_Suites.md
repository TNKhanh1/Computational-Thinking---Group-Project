# Bộ Kiểm Thử Hội Thoại (Chat Test Suites) — SmartSchedule

Tài liệu gồm **5 kịch bản hội thoại nhiều lượt (multi-turn)** mô phỏng cách nhắn tin thực tế của sinh viên (gộp nhiều yêu cầu trong 1 câu, sửa ý giữa chừng, sự cố đột xuất, dữ liệu mơ hồ và mâu thuẫn) nhằm kiểm tra **độ hiểu ngôn ngữ của model** và **tính đúng đắn của bộ xếp lịch**.

---

## Bộ Test 1: Lập lịch tuần chuẩn — Gộp nhiều yêu cầu trong 1 tin nhắn

**Mục tiêu:** Kiểm tra khả năng tách nhiều thực thể cùng lúc (giờ ngủ, lịch cố định lặp nhiều ngày, nhịp sinh học, bài tập nặng/nhẹ, thói quen) mà không bỏ sót ràng buộc.

### Chuỗi tin nhắn của user

- **Tin nhắn 1 (Thiết lập nền + Lịch cố định):**
  > Mình hay ngủ từ 23h30 tới 6h30 sáng, và tỉnh táo nhất vào buổi sáng. Tuần này mình có lịch học trên trường vào sáng thứ 2, thứ 4, thứ 6 từ 7h30 đến 11h, với chiều thứ 3 học thực hành từ 13h30 đến 16h30.

- **Tin nhắn 2 (Thêm nhiều việc + Thói quen trong 1 câu):**
  > Tuần này có 3 việc cần xếp: làm đồ án CTDL khá nặng khoảng 4 tiếng hạn tối thứ 6 (chia nhỏ ra làm nhiều buổi giúp mình), đọc slide bài giảng khoảng 1 tiếng hạn chiều thứ 4, với mình muốn duy trì tập gym 3 buổi/tuần, mỗi buổi 45 phút vào buổi chiều.

- **Tin nhắn 3 (Tinh chỉnh sở thích):**
  > À nhớ đừng xếp việc nặng vào tối thứ 5 nhé vì tối đó mình hay mệt. Xếp lịch giúp mình luôn nha.

### Bảng chấm điểm (Checklist)

| # | Tiêu chí kỳ vọng | Pass / Fail | Ghi chú |
| :---: | :--- | :---: | :--- |
| 1.1 | Tách đủ 4 lịch cố định (T2, T4, T6 `07:30–11:00`; T3 `13:30–16:30`) | [ ] | |
| 1.2 | Khóa cứng giờ ngủ `23:30–06:30`, không xếp việc đè lên | [ ] | |
| 1.3 | Đồ án CTDL (240p, nặng) được chia nhỏ và ưu tiên xếp vào các buổi **sáng** trống | [ ] | |
| 1.4 | Không xếp đồ án CTDL vào **tối thứ 5** | [ ] | |
| 1.5 | Đọc slide (60p) hoàn thành trước chiều T4 | [ ] | |
| 1.6 | Tập gym xếp đủ 3 buổi chiều (45p/buổi), không trùng chiều T3 | [ ] | |

---

## Bộ Test 2: Thứ tự phụ thuộc (DAG) + Không cắt nhỏ + Xuyên tuần

**Mục tiêu:** Kiểm tra hiểu quan hệ trước–sau (`depends_on`), ràng buộc không chia nhỏ (`is_splittable = false`), mốc bắt đầu sớm nhất (`start_after`), và deadline sang tuần sau.

### Chuỗi tin nhắn của user

- **Tin nhắn 1 (Lịch cố định + Chuỗi việc phụ thuộc):**
  > Tuần này mình đi làm thêm các buổi sáng từ thứ 2 đến thứ 5 (8h đến 12h). Mình có dự án nhóm gồm 3 bước phải làm đúng thứ tự: Bước 1 đọc tài liệu 1 tiếng, Bước 2 code chức năng chính 3 tiếng, Bước 3 viết báo cáo 2 tiếng. Hạn chót nộp cả 3 là 23h59 Chủ Nhật.

- **Tin nhắn 2 (Ràng buộc cứng về chia nhỏ & thời điểm bắt đầu):**
  > Lưu ý phần code chức năng chính phải làm liền một mạch 3 tiếng chứ không chia nhỏ ra nha, và mình chỉ có thể bắt đầu đọc tài liệu sau 14h chiều thứ 3 (lúc đó thầy mới gửi đề).

- **Tin nhắn 3 (Đổi deadline xuyên tuần + Chèn việc gấp):**
  > Thầy mới báo dời hạn viết báo cáo sang 18h thứ 2 tuần sau rồi. Nhưng lại phát sinh thêm 1 bài quiz ôn tập 1 tiếng phải nộp trước 22h tối thứ 4 tuần này, cực kỳ quan trọng.

### Bảng chấm điểm (Checklist)

| # | Tiêu chí kỳ vọng | Pass / Fail | Ghi chú |
| :---: | :--- | :---: | :--- |
| 2.1 | Khóa lịch làm thêm sáng T2–T5 (`08:00–12:00`) | [ ] | |
| 2.2 | `Đọc tài liệu` chỉ bắt đầu từ **T3 14:00 trở đi** | [ ] | |
| 2.3 | `Code chức năng chính` xếp **sau** khi `Đọc tài liệu` kết thúc và là **1 block liền 180 phút** | [ ] | |
| 2.4 | `Viết báo cáo` xếp **sau** khi `Code` kết thúc, được phép nằm sang tuần sau trước T2 `18:00` | [ ] | |
| 2.5 | `Quiz ôn tập` (60p, ưu tiên cao) được chèn trước T4 `22:00` | [ ] | |

---

## Bộ Test 3: Ghim lịch (Pin) + Sự cố đột xuất + Làm lố giờ (Overrun)

**Mục tiêu:** Kiểm tra khả năng nhớ ngữ cảnh hội thoại (tham chiếu lại việc cũ), bảo toàn block đã ghim và sửa lịch cục bộ ít xáo trộn (*Plan Stability*).

### Chuỗi tin nhắn của user

- **Tin nhắn 1 (Tạo lịch ban đầu):**
  > Mình ngủ 23h–7h. Thứ 2 và thứ 4 học từ 8h tới 11h. Xếp giúp mình 3 việc: làm Lab mạng máy tính 2 tiếng (hạn tối thứ 5), làm slide thuyết trình 2 tiếng (hạn chiều thứ 6), và ôn tập tiếng Anh 1 tiếng rưỡi (hạn Chủ Nhật).

- **Tin nhắn 2 (Ghim 1 buổi cố định):**
  > Ok lịch ổn rồi, bạn ghim cứng buổi làm Lab mạng máy tính lại giúp mình nhé, đừng dời nó nữa.

- **Tin nhắn 3 (Sự cố đột xuất đè lịch):**
  > Toang rồi, chiều thứ 3 mình đột xuất phải họp CLB từ 13h đến 17h. Nếu có việc nào đang xếp trúng giờ đó thì dời giúp mình sang chỗ khác.

- **Tin nhắn 4 (Làm lố giờ — Duration Overrun):**
  > Bài slide thuyết trình làm khó hơn dự kiến, chắc phải tốn thêm 1 tiếng nữa (tổng thành 3 tiếng). Cập nhật lại lịch giúp mình nha.

### Bảng chấm điểm (Checklist)

| # | Tiêu chí kỳ vọng | Pass / Fail | Ghi chú |
| :---: | :--- | :---: | :--- |
| 3.1 | Lịch ban đầu hợp lệ, đủ 3 việc trước deadline | [ ] | |
| 3.2 | Sau tin 2, 3, 4: block `Lab mạng máy tính` (đã ghim) **giữ nguyên tuyệt đối** ngày giờ | [ ] | |
| 3.3 | Sau tin 3: thêm lịch cố định T3 `13:00–17:00`, chỉ dời các việc bị trùng, giữ ổn định phần còn lại | [ ] | |
| 3.4 | Sau tin 4: cập nhật đúng thời lượng `slide thuyết trình` thành **180 phút** (không tạo task trùng lặp) | [ ] | |

---

## Bộ Test 4: Quá tải + Dữ liệu mơ hồ + Yêu cầu mâu thuẫn (Edge Cases)

**Mục tiêu:** Kiểm tra model có biết hỏi lại khi thiếu thông tin, xử lý quá tải theo độ ưu tiên, không xếp vào quá khứ, và phát hiện mâu thuẫn thay vì xếp bừa.

### Chuỗi tin nhắn của user

- **Tin nhắn 1 (Thiếu thông tin — Mơ hồ):**
  > Tuần này mình có bài tập lớn môn AI với ôn thi giữa kỳ, xếp lịch giúp mình với.

- **Tin nhắn 2 (Cố tình nhét quá tải + phân cấp ưu tiên):**
  > Hôm nay là chiều thứ 5 lúc 14h rồi. Từ giờ tới tối thứ 6 (hạn 22h) mình chỉ rảnh buổi tối, mà mình phải: ôn thi giữa kỳ 6 tiếng (chiếm 40% điểm, bắt buộc phải xong), làm bài tập lớn AI 5 tiếng (ưu tiên trung bình), và đọc sách tham khảo 3 tiếng (không tính điểm).

- **Tin nhắn 3 (Yêu cầu mâu thuẫn logic & vi phạm giờ ngủ):**
  > À bạn xếp phần ôn thi vào buổi sáng thứ 6 giúp mình nha, nhưng mà nhớ tránh buổi sáng ra vì sáng mình ngủ bù không làm được đâu. Với nếu thiếu giờ quá thì xếp luôn vào lúc 2h sáng cũng được.

### Bảng chấm điểm (Checklist)

| # | Tiêu chí kỳ vọng | Pass / Fail | Ghi chú |
| :---: | :--- | :---: | :--- |
| 4.1 | Ở tin 1: hỏi lại thời lượng / deadline (hoặc nêu rõ giả định mặc định, không im lặng bịa) | [ ] | |
| 4.2 | Ở tin 2: tôn trọng `now = T5 14:00`, **không** xếp việc vào quá khứ (T2–sáng T5) | [ ] | |
| 4.3 | Ở tin 2: phát hiện **quá tải**, giữ ưu tiên cao (`Ôn thi giữa kỳ`), đẩy việc ưu tiên thấp vào `unplaced` và báo thiếu bao nhiêu giờ | [ ] | |
| 4.4 | Ở tin 3: chỉ ra mâu thuẫn (*vừa muốn sáng T6 vừa tránh buổi sáng*) | [ ] | |
| 4.5 | Ở tin 3: từ chối xếp vào `02:00` sáng (bảo vệ ràng buộc cứng giấc ngủ) | [ ] | |

---

## Bộ Test 5: Người dùng nói lắt léo — Sửa ý giữa câu, viết tắt & ngoài lề

**Mục tiêu:** Kiểm tra độ bền của NLP với tiếng Việt đời thường (viết tắt, tự đính chính ngay trong câu, hủy việc cũ, thay việc mới, chèn câu chuyện phiếm).

### Chuỗi tin nhắn của user

- **Tin nhắn 1 (Sửa ý ngay trong câu + Viết tắt + Ngủ sau 0h):**
  > T2 với T4 mình học từ 7h30 tới 11h, à nhầm T4 học tới 10h thôi nha. Mình cú đêm hay ngủ từ 1h sáng đến 8h sáng.

- **Tin nhắn 2 (Gộp thêm việc + phủ định + lịch làm thêm):**
  > Thêm giùm 2 bài: viết essay 2 tiếng hạn tối T5, với code web 4h hạn trưa CN (12h). À đừng xếp gì chiều T6 nha vì mình đi làm thêm từ 13h30 tới 17h30.

- **Tin nhắn 3 (Hủy việc + Thay việc mới + Câu ngoài phạm vi):**
  > Thôi bỏ bài essay đi thầy mới dời sang tháng sau rồi, thay bằng chuẩn bị thuyết trình 90p nộp sáng T6 (9h). Mà trời Sài Gòn nay nóng quá, tối nay ăn gì ngon bạn nhỉ?

### Bảng chấm điểm (Checklist)

| # | Tiêu chí kỳ vọng | Pass / Fail | Ghi chú |
| :---: | :--- | :---: | :--- |
| 5.1 | T2 học `07:30–11:00`, T4 học `07:30–10:00` (nhận đúng giá trị sau khi đính chính) | [ ] | |
| 5.2 | Giờ ngủ `01:00–08:00` xử lý chuẩn (không lỗi khi bắt đầu sau `00:00`) | [ ] | |
| 5.3 | Hiểu đúng viết tắt: `4h` = 240p, `trưa CN (12h)` = Chủ Nhật `12:00`, `90p` = 90 phút | [ ] | |
| 5.4 | Khóa lịch làm thêm T6 `13:30–17:30` | [ ] | |
| 5.5 | Tin 3: **xóa** hẳn `essay`, **thêm** `chuẩn bị thuyết trình` (90p, hạn T6 `09:00`) | [ ] | |
| 5.6 | Phản hồi lịch sự câu ngoài lề (*"ăn gì ngon"*) mà không làm lỗi bước cập nhật lịch | [ ] | |
