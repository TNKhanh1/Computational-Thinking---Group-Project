# 🎬 Kế Hoạch Quay Video Demo & Kịch Bản Lời Thoại — Group 03 (Seven Dwarfs)

**Đồ án:** SmartSchedule — Personal Productivity Assistant for Automated Task & Timetable Scheduling  
**Yêu cầu chấm điểm bắt buộc:**
- **1 tính năng = 1 video riêng** (End-to-End cả Frontend + Backend), upload YouTube ở chế độ **Unlisted** hoặc **Public** *(tuyệt đối không để Private)*.
- **Đầy đủ luồng (Flow):** Mỗi video bắt đầu bằng **Happy Flow** → sau đó bắt buộc demo các **Alternative / Exceptional Flows** *(luồng nào không xuất hiện trong video sẽ bị tính là chưa xử lý và trừ điểm)*.
- **Đủ 7/7 thành viên tham gia**, mỗi người có ít nhất **1 video riêng**, thuyết trình bằng **giọng thật** *(không dùng giọng AI)*.

---

## 1. Setup Lịch Đầy Trong 10 Giây Chỉ Với 1 File `.ics` (Không Cần Gõ Chat Setup)

> [!TIP]
> Cả nhóm chỉ cần nhập đúng **1 file `.ics` duy nhất** là lịch tuần lập tức đầy đủ, đẹp mắt (**30 khung lịch cố định gồm 3 bữa ăn mỗi ngày + 6 môn học/ca làm + 7 bài tập/ôn thi + giờ ngủ bảo vệ**).

### Bộ file mẫu dùng chung cho cả nhóm:
- **File lịch đầy đủ 1 chạm (dùng cho mọi video):** [demo_tkb_full.ics](./demo_tkb_full.ics)
  - **3 bữa ăn cố định hằng ngày (T2–CN):** `Ăn sáng (07:00–07:30)`, `Ăn trưa (12:00–12:45)`, `Ăn tối (18:30–19:15)` *(loại `MEAL`, tự động khóa cứng không cho bài tập ghi đè)*.
  - **6 lớp học & ca làm thêm (T2–T7):** `CS252 Tư duy tính toán`, `Cấu trúc dữ liệu & Giải thuật`, `Giải tích 2`, `Thực hành Lab Lập trình`, `Tiếng Anh học thuật`, `Ca làm thêm Thư viện`.
  - **7 bài tập & ôn thi tự xếp (hạn T5–CN):** `Làm đề cương ôn thi Toán`, `Làm bài tập Vật Lý`, `Lập trình Lab Cấu trúc dữ liệu`, `Viết bài nghị luận Văn`, `Làm đề Tiếng Anh`, `Ôn thi giữa kỳ Hệ điều hành`, `Làm slide thuyết trình CS252`.
- **Giờ ngủ (tự động có sẵn, không cần nhập):** Ngay khi bấm **Đặt lại tuần hiện tại**, app tự khóa mặc định **Giờ ngủ `23:30 – 06:30`** (7 tiếng/đêm, hard-lock) kèm **15 phút đệm thức dậy (`06:30 – 06:45`)**.
- **File bổ trợ cho luồng đặc biệt:**
  - [demo_lab03_bst.md](./demo_lab03_bst.md) — Đề bài Lab 4 bước *(Video 3)*
  - [demo_empty.txt](./demo_empty.txt) — File rỗng test lỗi đọc đề *(Video 3)*
  - [demo_bad.ics](./demo_bad.ics) — File `.ics` hỏng định dạng *(Video 10)*

### 2 bước chuẩn bị trước khi bấm quay (10 giây):
1. Mở `http://127.0.0.1:8000` → **⚙️ Cài đặt → 🔄 Đặt lại tuần hiện tại (Real-time)**.
2. Vào **⚙️ Cài đặt → 📅 Nhập .ics** → chọn [demo_tkb_full.ics](./demo_tkb_full.ics) → bấm xác nhận nạp. *(Lịch tuần sẽ tự xếp kín và đẹp ngay lập tức!)*

---

## 2. Bảng Tổng Hợp Nhanh Feature 1 → Feature 10

| Feature | Tên chức năng (1 Video riêng) | Thành viên phụ trách | Happy Flow chính | Alternative / Exceptional Flows bắt buộc | Patterns |
| :---: | :--- | :--- | :--- | :--- | :---: |
| **F1** | **Trợ lý Chat tự nhiên, Smart Triage, 3 phương án & Guardrails** | **Phạm Đức Minh** (`25125028`) | Giới thiệu nhanh 2 nút `?` quy tắc → Nhắn thêm nhiều việc linh hoạt (xem trước 3 phương án, đề xuất thêm, tự chia phiên/buffer/15p sau ngủ) → Smart Triage tự xếp ngay khi chốt rõ giờ trống (`AUTO_APPLIED`) | • Hỏi bổ sung nhiều lượt (`pending_draft`, DEF-1 chống bịa giờ & `❌ Hủy`)<br>• Sắp xếp lại theo độ khó (3 chiến lược Pareto)<br>• Hỏi lịch tự nhiên & Copilot né ngày + Hoàn tác (`↩`)<br>• **Scope Guard**, **giờ đã qua**, **trùng lớp cố định** & **đụng bữa ăn (DEF-2/DEF-4)** | P1, P2, P6, P7, P14, P15, P17 |
| **F2** | **Thêm việc nhanh (Quick Add 3 trường + AI gợi ý tách buổi) & Quản lý Lịch cố định/Thói quen** | **Phạm Đức Minh** (`25125028`) | Nhập đủ 3 trường bằng Quick Pills (Tên, Thời lượng, Hạn) → tự xếp lên lịch + kéo-thả trực tiếp trên Lịch chính | • Bỏ trống thời lượng/hạn → **Gợi ý AI (3 phương án + `✂️ Tách N buổi` ≥150p + `↻ Làm mới`)**<br>• Tab Lịch cố định (**`+ Thêm nhanh 3 bữa ăn`**) & Tab Thói quen (**4 Preset** + cập nhật `né Thứ 5` qua Copilot chống trùng DEF-6)<br>• **Validation**: trống tên, deadline quá khứ, lịch cố định đè giờ ngủ & **chặn giờ ngủ < 6 tiếng** | P1, P6 |
| **F3** | **Phân tích tệp đề bài (`.pdf`/`.md`/`.txt`) & Chuỗi phụ thuộc P10** | **Nguyễn Nguyễn Gia Bảo** (`25125006`) | Upload `demo_lab03_bst.md` → tự tách 4 bước checklist → sửa thời lượng → xếp lịch đúng thứ tự | • Nối thứ tự phụ thuộc P10 qua Chat (`làm B sau khi xong A`)<br>• **P10 Cycle Guard** chặn vòng lặp (`A sau B, B sau A`)<br>• **File rỗng / sai định dạng** báo lỗi an toàn | P10, P14 |
| **F4** | **Bàn xếp lịch thủ công (Manual Workbench 2/3–1/3) & Undo 10 bước** | **Lê Tiến Bình** (`25125007`) | Kéo thả khối học trên lưới 2/3 (snap 15p) → Lưu | • Khay phải (`⋮`/chuột phải): **Tách phiên, Đổi tên/thời lượng, Đặt hạn & Gộp phiên** + **Mini-Chat thao tác ô**<br>• Chuột phải lưới trái / `📌`: **Khóa Highlight**<br>• **10-Step Undo** nối tiếp (`↩ Hoàn tác` Topbar/Toast/`Ctrl+Z`)<br>• **Chặn thả đè giờ ngủ / lớp cố định / ô Highlight (nháy đỏ)**<br>• **Tự dời mềm (Rescue)** khi thả đè khối thường chưa Highlight | P8, P15 |
| **F5** | **Xử lý sự cố đột xuất & Sửa lịch cục bộ (Local Repair)** | **Nguyễn Trọng Tiến** (`25125037`) | Bấm nút `⚡ Báo bận đột xuất` trên thanh tiêu đề (cạnh `🔔 Cảm nhận tuần`) → chỉ dời khối bị đụng, giữ nguyên các ngày khác (`stability_score`) | • Báo bận đột xuất bằng câu Chat qua Copilot<br>• Hoàn tác sau khi sửa lịch<br>• **Đột xuất sát hạn gây hết chỗ trống** → vẫn bảo vệ giờ ngủ, báo rõ việc không đủ chỗ | P8, P10 |
| **F6** | **Phát hiện quá tải & Gỡ kẹt lịch trình tương tác (Overload Triage O1–O4)** | **Hoàng Minh Anh** (`25125001`) | Thêm dồn bài tập vượt quỹ trống → hiện Overload Report & Modal 4 phương án O1–O4 (không crash, không cắt ngủ) | • Áp dụng **`SKIP_HABIT`** hoặc **`POSTPONE_LOWEST`** giải cứu bài bị kẹt<br>• Hoàn tác quyết định gỡ kẹt<br>• **Yêu cầu AI xếp lúc 2h–4h sáng** → từ chối bảo vệ giấc ngủ | P11 |
| **F7** | **Theo dõi thực thi hằng ngày: Thanh tiến độ, Check-in M7, Kéo dài giờ (Overrun) & Khay việc quá khứ (`^`)** | **Hoàng Minh Anh** (`25125001`) | Click phiên học hôm nay → mở **Nhập số phút thực tế (M7)** & bấm **`Xác nhận theo số phút này`** (hoặc **`✅ Đã hoàn thành`**) → Thanh tiến độ tăng `%` & mở modal **`📋 Việc của bạn`** | • Báo hoàn thành kèm phút thực tế qua Chat<br>• Bấm **`⏳ Chưa hoàn thành`** trên block → **`+30 phút`** (Overrun) / dời khe trống<br>• **Khay việc quá khứ (`^`) góc dưới trái**: **`✅ Xong`** / **`⏳ Chưa xong`**<br>• **Cứu việc quá khứ sát/quá deadline** → Modal **3 phương án cứu** | P12, P16 |
| **F8** | **Cá nhân hóa Nhịp sinh học: Trắc nghiệm 6 câu, Sóng năng lượng 24h & Giờ ngủ** | **Lê Minh Nhật** (`25125032`) | Làm **Trắc nghiệm 6 câu** → Bảng tổng kết đời thường + Sóng 24h đổi đỉnh → bài nặng tự ưu tiên khung năng lượng cao | • Đổi giờ ngủ & thêm thói quen qua Chat → tự đồng bộ tab Nhịp sinh học<br>• **Chặn đổi giờ ngủ < 6 tiếng/đêm** | P3, P6, P13 |
| **F9** | **Cảm nhận cuối tuần (Weekly Review) & Tự học thói quen xuyên tuần** | **Lê Minh Nhật** (`25125032`) | Bấm `🔔 Cảm nhận tuần` (4 câu + telemetry M7) → Áp dụng cập nhật hồ sơ | • Lệnh Chat **`Lập lịch cho tuần sau`** khi đã có log M7 → tự học buffer theo môn (`Empirical Bayes`)<br>• **Cold-Start** (chưa có log) → giữ nguyên hệ số mặc định an toàn | P12, P13 |
| **F10** | **Lịch đa góc nhìn (1/3/5/7 ngày, 7/14 ngày, xuyên nửa đêm), Nhập/Xuất `.ics` & AI/Theme** | **Trần Nguyên Khánh** (`25125019`) | Đổi góc nhìn 1/3/5/7 ngày, 7/14 ngày, ẩn giờ ngủ xuyên nửa đêm, 3 Theme; Nhập & Xuất `.ics`/`.csv`/`.json` + Lưu SQLite (`F5`) | • **Nhập file `demo_bad.ics` hỏng** → cảnh báo an toàn, không mất lịch<br>• **Chế độ Offline Fallback** (khi xóa/sai API key) vẫn xếp lịch được<br>• **Xóa tất cả lịch** có hộp thoại xác nhận | P9, System UX |

---

## 3. Kịch Bản Thao Tác & Lời Thoại Chi Tiết Cho Từng Thành Viên

> [!IMPORTANT]
> **Mẹo quay đẹp:** Mở trình duyệt toàn màn hình (zoom 100%), nói chậm rãi tự nhiên bằng **giọng thật**, mỗi video dài **2.5 – 4 phút**. Đặt tên YouTube: `Group03_SmartSchedule_Video[XX]_[TenChucNang]_[HoTen]` (chế độ **Unlisted** hoặc **Public**).

---

### 🎥 VIDEO 1 (F1) — Phạm Đức Minh (`25125028`)
**Chức năng:** Trợ lý Chat ngôn ngữ tự nhiên, Smart Triage, Đề xuất 3 phương án & Hàng rào an toàn  

#### Bước 1 — Mở đầu & Tổng quan quy tắc (15s)
- **Thao tác:** Đứng ở tab `💬 Trợ lý xếp lịch` *(đã nhập `demo_tkb_full.ics`)*. Click mở nhanh **2 nút `?`** nổi ở góc dưới Sidebar trái (`Quy tắc hiện tại` & `Cơ chế Highlight cell`), và chỉ qua **2 thẻ gợi ý chế độ** (`🔁 Thêm/Đổi lịch lặp hằng ngày` vs `📌 Thêm/Chỉnh 1 công việc riêng biệt`).
- **🎙️ Lời thoại:** *"Chào thầy, em là Phạm Đức Minh, MSSV 25125028, thành viên Nhóm 03. Trong video này em sẽ demo chức năng Trợ lý Chat ngôn ngữ tự nhiên, cơ chế Smart Triage phân luồng tự xếp hay đề xuất 3 phương án, cùng các hàng rào an toàn của SmartSchedule. Ở góc trái luôn có 2 nút trợ giúp nhanh giúp người dùng nắm ngay các quy tắc bảo vệ giấc ngủ, 15 phút nghỉ sau thức dậy và ý nghĩa màu sắc trên lịch."*

#### Bước 2 — Happy Flow: Thêm nhiều việc linh hoạt (3 phương án) + Smart Triage tự xếp khi chốt rõ giờ (75s)
- **Thao tác 1 (Việc linh hoạt → 3 phương án):** Gõ vào ô Chat:
  > `Ôn thi Giải tích 2 tiếng trước 22h thứ 6, bài nặng nên chia nhỏ giúp mình; và đọc tài liệu Lịch sử 45 phút trước 20h thứ 5, tránh buổi sáng`
  - Bấm **👁️ Xem trước** trên 1 phương án → bấm **🔄 Đề xuất thêm** → bấm **✓ Chọn ngay** → chuyển sang **🗓️ Lịch Trình Tuần** chỉ các phiên đã chia, buffer và đệm 15p thức dậy.
- **Thao tác 2 (Smart Triage `AUTO_APPLIED`):** Gõ 1 câu có khung giờ trống cố định rõ ràng:
  > `Đọc tài liệu CS252 từ 15h30 đến 16h30 ngày mai`
  - Hệ thống tự xếp thẳng vào lịch không cần hỏi 3 phương án, kèm nút **↩ Hoàn tác** 1 chạm.
- **🎙️ Lời thoại:** *"Đầu tiên là Happy Flow. Với các công việc linh hoạt, sinh viên chỉ cần nhắn tiếng Việt kèm thời lượng, hạn chót và yêu cầu né buổi — hệ thống không áp đặt một lịch cứng nhắc mà đề xuất 3 phương án để xem trước trực quan hoặc sinh thêm phương án khác. Khi em chọn phương án, bài Giải tích nặng tự động được cộng đệm thời gian, chia phiên vừa sức, giữ khoảng nghỉ 15 phút sau khi thức dậy và tuyệt đối không đè lên giờ ăn, giờ ngủ hay lớp cố định. Ngược lại, với những việc em đã chốt rõ khung giờ trống cụ thể, cơ chế Smart Triage tự xếp thẳng vào lịch ngay trong một lượt kèm nút Hoàn tác một chạm."*

#### Bước 3 — Alternative Flows: Hỏi bổ sung nhiều lượt (DEF-1), Sắp xếp theo độ khó, Hỏi lịch & Copilot (75s)
- **Thao tác 1 (Hỏi bổ sung nhiều lượt & DEF-1 chống bịa giờ):** Gõ thiếu thời lượng:
  > `Thêm lịch học thêm Tiếng Anh thứ 3, 5 lúc 19h`
  - Chỉ pill `Đang bổ sung thông tin...` và các chip thời lượng an toàn (AI không tự bịa giờ kết thúc) → trả lời nhanh `90 phút` *(hoặc bấm `❌ Hủy` để thoát nháp)*.
- **Thao tác 2 (Sắp xếp lại theo độ khó — 3 chiến lược Pareto):** Gõ:
  > `Sắp xếp lại các bài tập theo độ khó giúp mình`
  - Chỉ 3 phương án đối lập (**Dễ → Khó**, **Khó → Dễ**, **Theo nhịp sinh học**) → có thể chọn 1 phương án hoặc đóng xem trước.
- **Thao tác 3 (Hỏi lịch tự nhiên & Copilot bên Lịch + Hoàn tác):** Trên tab **🗓️ Lịch Trình Tuần**, mở khung **Copilot bên phải** (chỉ nhanh nút thu gọn `⇥` và nút `🧹 Xóa chat` chỉ xóa hội thoại, giữ nguyên lịch). Hỏi:
  > `Thứ 5 tuần này mình có lịch gì?`
  - Sau khi AI trả lời từ lịch thật, tiếp tục nhắn:
  > `Đừng xếp việc làm slide thuyết trình CS252 vào thứ 4`
  - Sau khi lịch dời chỗ, bấm nút **↩ Hoàn tác**.
- **🎙️ Lời thoại:** *"Tiếp theo là các luồng phụ. Thứ nhất, nếu người dùng nhắn thiếu thời lượng, AI tuyệt đối không tự bịa giờ kết thúc mà chuyển sang chế độ hỏi bổ sung nhiều lượt kèm các gợi ý thời lượng an toàn, trả lời nhanh 90 phút hoặc bấm Hủy bất cứ lúc nào. Thứ hai, khi em yêu cầu sắp xếp lại bài tập theo độ khó, hệ thống tạo 3 chiến lược tối ưu đối lập để lựa chọn. Thứ ba, ngay trên lịch tuần, em có thể hỏi lịch trực tiếp ở Copilot bên phải, yêu cầu né ngày cho một môn học và bấm Hoàn tác để khôi phục nếu đổi ý."*

#### Bước 4 — Exceptional Flows: Scope Guard, Giờ đã qua, Trùng lớp cố định & Đụng bữa ăn (DEF-2/DEF-4) (60s)
- **Thao tác 1 (Scope Guard):** Gõ `Giải phương trình bậc 2 x^2 - 5x + 6 = 0 giúp mình`
- **Thao tác 2 (Giờ đã qua):** Gõ `Học bài 1 tiếng vào 7h sáng hôm nay` *(chọn giờ trước giờ hiện tại)*
- **Thao tác 3 (Trùng lớp cố định):** Gõ `Học nhóm CS252 từ 8h đến 10h thứ 4`
- **Thao tác 4 (Đụng bữa ăn — DEF-2 & DEF-4):** Gõ `Họp nhóm đồ án từ 12h đến 12h45 ngày mai` → chỉ chip **🍽️ Dời bữa ăn để xếp...** kèm 3 khung giờ trống thật được hệ thống kiểm chứng.
- **🎙️ Lời thoại:** *"Về các luồng ngoại lệ: Thứ nhất, khi hỏi giải toán ngoài phạm vi lập lịch, Scope Guard lập tức từ chối lịch sự. Thứ hai, khi đặt lịch vào khung giờ đã trôi qua trong ngày, hệ thống cảnh báo ngay thay vì xếp vào quá khứ. Thứ ba, khi cố đặt trùng giờ lớp CS252 cố định, hệ thống phát hiện xung đột và không ghi đè lớp học. Cuối cùng, khi đặt trùng giờ ăn trưa, AI không âm thầm xóa bữa ăn mà đưa ra tùy chọn dời bữa ăn kèm 3 khung giờ trống thật đã kiểm chứng. Em cảm ơn thầy!"*

> [!TIP]
> **Lưu ý nhanh cho Minh trước khi bấm quay Video 1:**
> - Kiểm tra bật sẵn nút **Tự động xếp khi đủ giờ (Smart Triage)** trong **⚙️ Cài đặt** để Thao tác 2 ở Bước 2 chạy thẳng `AUTO_APPLIED`.
> - Ở Thao tác 2 của Bước 4 (*Giờ đã qua*), nhớ chọn mốc giờ **sớm hơn đồng hồ thực tế** lúc quay.

---

### 🎥 VIDEO 2 (F2) — Phạm Đức Minh (`25125028`)
**Chức năng:** Thêm việc nhanh (Quick Add 3 trường + AI gợi ý tách buổi) & Quản lý Lịch cố định / Thói quen  

#### Bước 1 — Mở đầu (10s)
- **🎙️ Lời thoại:** *"Chào thầy, em là Phạm Đức Minh, MSSV 25125028. Video thứ 2 này em demo chức năng Thêm việc nhanh 3 trường có AI gợi ý tách buổi, thao tác trực tiếp trên lịch tuần và quản lý Lịch cố định, Giờ ngủ, Thói quen."*

#### Bước 2 — Happy Flow: Nhập đủ 3 trường bằng Quick Pills & Kéo-thả trực tiếp trên Lịch chính (45s)
- **Thao tác:** Bấm **+ Thêm việc** → nhập Tên `Làm báo cáo thí nghiệm Vật Lý`, bấm chip nhanh Thời lượng `90p` *(chỉ các pill `30/45/60/90/120p`)* và chọn hạn `Thứ 6 20:00` *(chỉ qua các chip nhanh `Hôm nay / Ngày mai / Cuối tuần / Không hạn`)* → bấm Lưu → chỉ ô mới hiện trên lịch.
  - Ngay trên **🗓️ Lịch Trình Tuần** *(không mở Workbench của F4)*, kéo-thả nhanh khối vừa tạo sang 1 ô trống gần đó *(bám mốc 15p)*, rồi thử kéo vào 1 ô quá khứ để thấy hệ thống khóa không cho thả vào quá khứ.
- **🎙️ Lời thoại:** *"Với người dùng thích nhập thủ công nhanh gọn, nút Thêm việc chỉ cần 3 thông tin cơ bản cùng các nút chọn nhanh thời lượng và hạn chót chỉ trong vài giây. Sau khi lưu và xếp lên lịch, em có thể kéo thả trực tiếp khối học ngay trên màn hình Lịch tuần theo từng bước 15 phút, và hệ thống tự động khóa không cho kéo thả ngược về khung giờ đã qua."*

#### Bước 3 — Alternative Flows: AI gợi ý 3 phương án tách buổi + Lịch cố định (`+ Thêm nhanh 3 bữa ăn`) + Thói quen (4 Preset & Né ngày qua Copilot) (75s)
- **Thao tác 1 (AI gợi ý & tự tách nhiều buổi):** Mở lại **+ Thêm việc** → chỉ gõ `Ôn thi giữa kỳ Giải tích`, bỏ trống Thời lượng & Hạn → bấm **Gợi ý AI** → chỉ 3 phương án, nút `↻ Làm mới`, và phương án sâu (`≥ 150p`) có badge **`✂️ Tách N buổi`** tự chia thành chuỗi phiên liên tiếp vào slot trống thật → chọn phương án này. *(Lưu ý: không bấm nút `📎 Tạo các bước từ file` để tránh trùng F3 của Gia Bảo.)*
- **Thao tác 2 (Lịch cố định & 3 bữa ăn 1 chạm):** Chuyển sang tab **📌 Lịch cố định** → chỉ nút **`+ Thêm nhanh 3 bữa ăn`** → thêm `Học thêm IELTS` (`T3, T5`, `19:00–20:30`).
- **Thao tác 3 (Thói quen, 4 Preset & DEF-6 Né ngày không tạo trùng):** Chuyển sang tab **🔁 Thói quen** → chỉ **4 preset 1 chạm** (`🏃 Thể dục`, `📖 Đọc sách`, `🌐 Ngoại ngữ`, `🧘 Giãn cơ`) → thêm `Tập gym` (`3 buổi/tuần`, `60 phút`, buổi `Chiều`). Sau đó đóng modal, nhắn vào Copilot:
  > `Không tập gym vào thứ 5`
  - Chỉ trên tab Thói quen / lịch rằng thói quen `Tập gym` đã được cập nhật `né Thứ 5` mà không tạo bản sao trùng lặp (DEF-6 Anti-Echo).
- **🎙️ Lời thoại:** *"Nếu chưa ước lượng được thời gian, em chỉ cần nhập tên việc rồi bấm Gợi ý AI để nhận 3 phương án theo quỹ trống thật, có nút Làm mới và tự động tách nhiều buổi cho bài nặng. Ngay trong modal này, người dùng có thể thêm nhanh 3 bữa ăn chỉ bằng một nút bấm, quản lý lớp cố định, chọn 4 mẫu thói quen có sẵn hoặc thêm thói quen mới rồi tinh chỉnh né ngày qua Copilot mà không bị tạo trùng."*

#### Bước 4 — Exceptional Flows: Validation trống tên, Deadline quá khứ, Lịch cố định đè giờ ngủ & Chặn giờ ngủ < 6 tiếng (45s)
- **Thao tác 1 (Trống tên):** Để trống tên việc bấm Lưu → chỉ cảnh báo bắt buộc.
- **Thao tác 2 (Deadline quá khứ):** Nhập tên việc nhưng chọn deadline trong quá khứ bấm Lưu → chặn lỗi hạn chót đã qua.
- **Thao tác 3 (Lịch cố định đè giờ ngủ & Ngủ < 6 tiếng):** Sang tab **📌 Lịch cố định**, thử thêm lịch cố định đè vào khung giờ ngủ *(vd `00:00–01:00`)* → báo lỗi bảo vệ giấc ngủ; sau đó chỉnh giờ ngủ thành `02:00 → 06:00` (4 tiếng) → bấm Lưu → chỉ thông báo chặn.
- **🎙️ Lời thoại:** *"Về các luồng ngoại lệ, form kiểm tra đầy đủ việc bỏ trống tên hoặc chọn hạn chót trong quá khứ. Tại tab Lịch cố định và Giờ ngủ, hệ thống từ chối nếu thêm lịch trùng vào khung giờ ngủ và kiên quyết chặn khi em thử ép thời lượng ngủ xuống dưới ngưỡng tối thiểu 6 tiếng mỗi đêm. Em cảm ơn thầy!"*

---

### 🎥 VIDEO 3 (F3) — Nguyễn Nguyễn Gia Bảo (`25125006`)
**Chức năng:** Phân tích tệp đề bài (`.pdf`/`.md`/`.txt`) thành Checklist & Chuỗi phụ thuộc (P10)  

#### Bước 1 — Mở đầu (10s)
- **🎙️ Lời thoại:** *"Chào thầy, em là Nguyễn Nguyễn Gia Bảo, MSSV 25125006, Nhóm 03. Video này em demo tính năng phân tích tệp đề bài tự động thành Checklist và quản lý chuỗi phụ thuộc công việc theo Pattern 10 và 14."*

#### Bước 2 — Happy Flow: Upload đề bài `.md` → Tách 4 bước Checklist → Xếp lịch (70s)
- **Thao tác:** Bấm nút `📎` trong khung Chat → chọn [demo_lab03_bst.md](./demo_lab03_bst.md) → chỉ 4 bước tự tách kèm thời lượng & thứ tự → sửa bước 2 từ `90` thành `75` phút → bấm **✨ Xếp lịch các bước đã chọn** → mở Lịch, click vào 1 khối của Lab 03 để show tài liệu đính kèm & danh sách bước.
- **🎙️ Lời thoại:** *"Sinh viên thường đọc lướt đề bài dài rồi ước lượng sai thời gian. Với SmartSchedule, em chỉ cần đính kèm file đề bài Lab 03 dạng Markdown hoặc PDF có chữ. Hệ thống tự động phân rã thành 4 bước nhỏ kèm ước lượng thời lượng và thứ tự trước sau. Em có thể chỉnh nhanh thời lượng bước 2 rồi bấm Xếp lịch các bước đã chọn. Trên lịch tuần, 4 bước được xếp đúng trình tự, và khi bấm vào khối học em xem lại được ngay file đính kèm cùng các bước cần làm."*

#### Bước 3 — Alternative Flow: Nối thứ tự phụ thuộc P10 bằng ngôn ngữ tự nhiên (35s)
- **Thao tác:** Nhắn vào Chat:
  > `Làm bài tập Vật Lý sau khi xong làm đề cương ôn thi Toán`
- **🎙️ Lời thoại:** *"Ngoài đề bài đính kèm, người dùng có thể tự nối thứ tự phụ thuộc giữa các việc sẵn có qua câu chat tự nhiên. Hệ thống tự động gắn ràng buộc xong Toán mới làm Lý và kéo hạn việc trước sớm hơn để đảm bảo đủ thời gian cho việc sau."*

#### Bước 4 — Exceptional Flows: Chặn vòng lặp phụ thuộc (Cycle Guard) & File rỗng (50s)
- **Thao tác 1 (Cycle Guard):** Nhắn ngược lại: `Làm đề cương ôn thi Toán sau khi xong làm bài tập Vật Lý`
- **Thao tác 2 (File lỗi):** Bấm `📎` chọn [demo_empty.txt](./demo_empty.txt) (hoặc 1 file ảnh `.png`).
- **🎙️ Lời thoại:** *"Về luồng ngoại lệ: Thứ nhất, nếu em cố tình tạo phụ thuộc ngược chiều làm Toán sau khi xong Lý, bộ kiểm tra đồ thị phụ thuộc lập tức phát hiện vòng lặp và chặn lại để thuật toán không bị treo. Thứ hai, khi em tải lên tệp rỗng hoặc file ảnh không có lớp chữ, hệ thống báo lỗi rõ ràng thay vì bị crash. Em cảm ơn thầy!"*

---

### 🎥 VIDEO 4 (F4) — Lê Tiến Bình (`25125007`)
**Chức năng:** Bàn xếp lịch thủ công (Manual Workbench 2/3–1/3), Kéo thả, Tách/Gộp, Mini-Chat ô, Khóa Highlight & Undo 10 bước  

#### Bước 1 — Mở đầu (10s)
- **🎙️ Lời thoại:** *"Chào thầy, em là Lê Tiến Bình, MSSV 25125007, Nhóm 03. Video này em demo Bàn xếp lịch thủ công Manual Workbench 2/3–1/3 — giúp người dùng toàn quyền kéo thả theo từng bước 15 phút, tách gộp qua khay hoặc mini-chat, khóa Highlight và hoàn tác tới 10 bước an toàn."*

#### Bước 2 — Happy Flow: Kéo thả snap 15 phút trên lưới 2/3 & Lưu (35s)
- **Thao tác:** Bấm **🛠️ Sửa thủ công** → kéo 1 khối học sang khung trống ngày hôm sau *(chỉ bóng snap 15 phút hiện giờ dự kiến)* → thả ra → bấm **💾 Save — Cập nhật vào lịch hiện tại**.
- **🎙️ Lời thoại:** *"Để giải quyết tâm lý khó chịu khi bị AI ép lịch cứng nhắc, em mở Bàn sửa thủ công gồm 2/3 lưới tuần bên trái và 1/3 khay việc cùng trợ lý thao tác bên phải. Khi em kéo thả một phiên học sang khung giờ trống, hệ thống tự căn chính xác theo bước nhảy 15 phút và cập nhật ngay lên lịch chính khi bấm Save."*

#### Bước 3 — Alternative Flows: Khay phải (Tách/Đổi tên/Gộp), Mini-Chat, Khóa Highlight & Undo nối tiếp (75s)
- **Thao tác:** Mở lại **🛠️ Sửa thủ công**:
  1. **Tách, Đổi tên & Gộp ở Khay phải:** Kéo 1 khối học dài từ Lịch trái thả sang **`📦 Khay Task Cell`** bên phải → chuột phải ô trong khay *(hoặc bấm `⋮`)* chọn **✂️ Tách nhỏ ô này (Split)** thành 2 phần → bấm `✏️` đổi tên → tích chọn 2 ô trong khay bấm **🔗 Gộp (2)** đặt tên mới *(hoặc gõ thẳng vào Mini-Chat bên dưới: `Tách bài ... thành 2 phần`)*.
  2. **Đưa lên lịch & Khóa Highlight:** Kéo ô từ khay thả lên Lịch trái *(hoặc bấm `✨ Tự xếp nốt ... ô còn lại`)* → **chuột phải trực tiếp lên một ô trên Lịch trái** *(hoặc bấm icon `📍`→`📌`)* để bật **Khóa Highlight** → bấm **💾 Save**.
  3. **10-Step Undo liên tiếp:** Trên Lịch chính, bấm nút **↩ Hoàn tác** ngay trên Toast *(hoặc nút **↩ Hoàn tác** trên Topbar / phím `Ctrl+Z`)* **2 lần liên tiếp** để lùi về trước Bước 2.
- **🎙️ Lời thoại:** *"Với các thao tác nâng cao: khi đưa một phiên học dài sang khay bên phải, em có thể tách nhỏ, đổi tên, chỉnh thời lượng hoặc tích chọn nhiều ô để gộp lại thành một khối — ngoài ra ngay dưới khay còn có trợ lý mini-chat thao tác trực tiếp bằng câu lệnh. Trên lưới lịch trái, chuột phải vào ô quan trọng sẽ bật viền Khóa Highlight để giữ cứng vị trí. Đặc biệt, nếu chỉnh nhầm qua nhiều lần, nút Hoàn tác hỗ trợ bấm liên tiếp lùi tối đa 10 bước."*

#### Bước 4 — Exceptional Flows: Nháy đỏ chặn Giờ ngủ/Lớp cố định/Ô Highlight & Tự dời khối thường (55s)
- **Thao tác 1 (Chặn ràng buộc cứng — nháy đỏ):** Mở lại **🛠️ Sửa thủ công**, tích **Hiện 00–06h** ở góc trên phải → kéo 1 khối học thả đè vào **Giờ ngủ** hoặc **Lớp học cố định** *(hoặc ô có `📌` Highlight)* → chỉ **viền nháy đỏ & toast từ chối `🚫`**; thử chỉnh hạn chót ô trong khay về ngày quá khứ cũng bị chặn cảnh báo an toàn.
- **Thao tác 2 (Thả đè khối thường sau khi tắt Highlight):** Chuột phải *(hoặc bấm `📌`→`📍`)* vào khối tự học B để **tắt Khóa Highlight**, sau đó kéo khối A thả đè lên khung giờ của khối B → chỉ cho thấy khối A nằm đúng chỗ mới, còn khối B tự động dời sang khe trống hợp lệ khác *(hoặc sang khay phải nếu hết chỗ)*.
- **🎙️ Lời thoại:** *"Về các tình huống ngoại lệ: khi em cố kéo bài tập đè vào giờ ngủ, lớp cố định hoặc ô đang khóa Highlight, hệ thống nháy đỏ chặn ngay lập tức; đặt hạn chót quá khứ trong khay cũng bị chặn cảnh báo. Còn nếu em thả đè lên một khối tự học linh hoạt chưa khóa, bộ giải tự động dời khối cũ sang khe trống hợp lệ gần nhất thay vì làm mất việc của người dùng. Em cảm ơn thầy!"*

---

### 🎥 VIDEO 5 (F5) — Nguyễn Trọng Tiến (`25125037`)
**Chức năng:** Xử lý sự cố đột xuất & Sửa lịch cục bộ ổn định (Disruption & Local Repair)  

#### Bước 1 — Mở đầu (10s)
- **🎙️ Lời thoại:** *"Chào thầy, em là Nguyễn Trọng Tiến, MSSV 25125037, Nhóm 03. Video này em demo tính năng Xử lý sự cố đột xuất và Sửa lịch cục bộ Local Repair theo Pattern 8."*

#### Bước 2 — Happy Flow: Báo bận đột xuất qua Modal & Giữ ổn định các ngày khác (60s)
- **Thao tác:** Chỉ rõ 2 khối không liên quan ở Thứ 6/Thứ 7 → bấm nút **⚡ Báo bận đột xuất** trên thanh tiêu đề *(cạnh nút **🔔 Cảm nhận tuần**)* → nhập `"Đi khám bệnh đột xuất"`, chọn ngày & giờ **trùng đúng 1–2 khối học chiều Thứ 4 hoặc Thứ 5** → bấm Áp dụng → chỉ toast điểm ổn định `stability_score` và so sánh các ngày khác đứng yên.
- **🎙️ Lời thoại:** *"Vấn đề của nhiều phần mềm xếp lịch là khi sinh viên bận đột xuất 2 tiếng, cả tuần bị đảo lộn hoàn toàn. Ở đây thầy lưu ý các phiên học ở Thứ 6 và Thứ 7 đang nằm yên. Em mở Báo bận đột xuất, thêm lịch đi khám bệnh đè đúng vào khung giờ học. Như thầy thấy, hệ thống khóa sự cố mới, chỉ dời cục bộ đúng phiên bị đụng sang khe trống gần nhất, còn toàn bộ các khối không liên quan giữ nguyên vị trí với điểm ổn định rất cao."*

#### Bước 3 — Alternative Flow: Báo bận đột xuất bằng Chat & Hoàn tác (40s)
- **Thao tác:** Nhắn vào Copilot bên phải:
  > `Chiều thứ 5 từ 14h đến 16h mình bị kẹt họp CLB đột xuất`
  - Sau khi cập nhật, bấm **↩ Hoàn tác** để khôi phục.
- **🎙️ Lời thoại:** *"Ngoài nút Báo bận đột xuất trên thanh tiêu đề, người dùng có thể nhắn trực tiếp bằng câu tự nhiên vào khung Copilot để báo bận đột xuất, và nếu lịch họp bị hủy thì hoàn tác lại chỉ trong 1 chạm."*

#### Bước 4 — Exceptional Flow: Đột xuất sát hạn làm tràn quỹ trống (40s)
- **Thao tác:** Tạo 1 sự cố dài chắn kín buổi tối ngay trước deadline của 1 bài gấp → chỉ hệ thống không cắt giờ ngủ, báo rõ việc không đủ chỗ dời trước hạn.
- **🎙️ Lời thoại:** *"Trong trường hợp ngoại lệ khi sự cố đột xuất chiếm hết quỹ thời gian trước deadline của một bài tập gấp, hệ thống tuyệt đối không xâm phạm giờ ngủ hay lớp cố định, mà cảnh báo minh bạch để người dùng chọn hướng xử lý. Em cảm ơn thầy!"*

---

### 🎥 VIDEO 6 (F6) — Hoàng Minh Anh (`25125001`)
**Chức năng:** Phát hiện quá tải & Gỡ kẹt lịch trình tương tác (Overload Report & Triage O1–O4)  

#### Bước 1 — Mở đầu (10s)
- **Thao tác:** *(Trước khi quay thêm nhanh 1 thói quen `Tập gym 3 buổi/tuần` để lát demo được `SKIP_HABIT`)*
- **🎙️ Lời thoại:** *"Chào thầy, em là Hoàng Minh Anh, MSSV 25125001, Nhóm 03. Video này em demo tính năng Phát hiện quá tải và Gỡ kẹt lịch trình tương tác theo Pattern 11."*

#### Bước 2 — Happy Flow: Kích hoạt quá tải tuần thi & Mở Modal Gợi ý gỡ kẹt O1–O4 (60s)
- **Thao tác:** Nhắn thêm dồn bài nặng sát hạn:
  > `Thêm đồ án Hệ điều hành 6 tiếng, đồ án Mạng máy tính 6 tiếng, và ôn thi Xác suất 5 tiếng đều trước 22h thứ 5`
  - Chỉ vào **khay việc chưa xếp được (Unplaced strip)** & báo cáo thiếu giờ → bấm mở Modal **Gợi ý gỡ kẹt lịch trình**.
- **🎙️ Lời thoại:** *"Vào tuần thi cuối kỳ khi tổng khối lượng vượt quá quỹ giờ trống, nhiều hệ thống sẽ bị lỗi hoặc cắt bớt giờ ngủ. Ở SmartSchedule, hệ thống vẫn bảo vệ cứng 7 tiếng ngủ và toàn bộ lớp học, ưu tiên giữ các môn thi quan trọng nhất, đưa phần dư vào khay việc chưa xếp kèm báo cáo thiếu thời gian. Khi mở Gợi ý gỡ kẹt, hệ thống cung cấp 4 phương án xem trước: giãn hạn việc ưu tiên thấp, rút gọn thời lượng, chia nhỏ phiên hoặc tạm nghỉ thói quen cá nhân."*

#### Bước 3 — Alternative Flow: Áp dụng `SKIP_HABIT` / `POSTPONE_LOWEST` & Hoàn tác (45s)
- **Thao tác:** Chọn áp dụng **Tạm bỏ thói quen (`SKIP_HABIT`)** hoặc **Giãn hạn việc ưu tiên thấp (`POSTPONE_LOWEST`)** → chỉ bài bị kẹt vừa được giải cứu lên lịch → bấm **↩ Hoàn tác**.
- **🎙️ Lời thoại:** *"Em chọn phương án tạm nghỉ thói quen tuần này — lịch lập tức tính lại và giải cứu thành công bài tập đang bị kẹt vào khung giờ trống vừa mở ra. Nếu muốn đổi phương án khác, em bấm Hoàn tác để quay lại ngay."*

#### Bước 4 — Exceptional Flow: Yêu cầu AI cắt giờ ngủ để nhét bài (35s)
- **Thao tác:** Nhắn vào Chat:
  > `Tuần này nhiều bài quá, xếp bài ôn thi Toán vào lúc 2h đến 4h sáng thứ 3 giúp mình`
- **🎙️ Lời thoại:** *"Ở luồng ngoại lệ, kể cả khi sinh viên chủ động yêu cầu AI xếp bài vào lúc 2h đến 4h sáng để kịp deadline, hệ thống vpẫn kiên quyết từ chối vì vi hạm khung giờ ngủ bảo vệ, đồng thời gợi ý các khung giờ trống hợp lệ khác. Em cảm ơn thầy!"*

---

### 🎥 VIDEO 7 (F7) — Hoàng Minh Anh (`25125001`)
**Chức năng:** Theo dõi thực thi hằng ngày: Thanh tiến độ, Check-in phút thực tế (M7), Kéo dài giờ (Overrun) & Khay cứu việc quá khứ (`^`)  

#### Bước 1 — Mở đầu (10s)
- **Thao tác:** Đứng ở tab **🗓️ Lịch Trình Tuần** *(đã có ít nhất 1–2 phiên học trong hôm nay và sẵn 2 việc quá khứ trong khay góc dưới bên trái)*.
- **🎙️ Lời thoại:** *"Chào thầy, em là Hoàng Minh Anh, MSSV 25125001. Video thứ 2 này em demo nhóm tính năng theo dõi thực thi hằng ngày theo Pattern 12 và 16, gồm Thanh tiến độ ngày, Check-in thời gian thực tế M7, xử lý kéo dài giờ làm và Khay cứu việc quá khứ."*

#### Bước 2 — Happy Flow: Thanh tiến độ ngày, Check-in phút thực tế (M7) & Trình theo dõi việc (55s)
- **Thao tác:** Chỉ thanh tiến độ trên cùng (`0%`) và badge **`📋 Việc của bạn: ... chưa xong · ... đã xong`** → click vào 1 phiên học hôm nay trên lịch → trong hộp thoại chi tiết phiên học, chỉ nút **`✅ Đã hoàn thành`** để đánh dấu nhanh, sau đó mở mục **`Xem lý do xếp lịch & tùy chỉnh nâng cao`** → nhập số phút thực tế vào ô **`Số phút thực tế bạn đã làm`** (ví dụ `75`) → bấm **`Xác nhận theo số phút này`** → chỉ thanh tiến độ tăng `%` và click vào **`📋 Việc của bạn`** mở 2 tab **`⏳ Chưa hoàn thành`** / **`✅ Đã hoàn thành`**.
- **🎙️ Lời thoại:** *"Phía trên cùng là Thanh tiến độ theo dõi số phiên học cần làm trong ngày hôm nay. Khi học xong một phiên, em bấm vào khối lịch để mở chi tiết: người dùng có thể bấm ngay Đã hoàn thành, hoặc mở phần tùy chỉnh nâng cao để nhập chính xác số phút thực tế đã làm. Thời gian thực tế này được ghi thẳng vào nhật ký M7 giúp hệ thống học thói quen ước lượng, đồng thời thanh tiến độ cập nhật phần trăm ngay lập tức và mục Việc của bạn lưu lại đầy đủ danh sách đã xong để đối chiếu."*

#### Bước 3 — Alternative Flows: Báo hoàn thành qua Chat & Kéo dài giờ khi chưa làm xong (45s)
- **Thao tác 1 (Chat):** Nhắn vào ô Chat:
  > `Mình làm xong bài tập Vật Lý rồi, thực tế mất 75 phút`
- **Thao tác 2 (Overrun trên block):** Click vào 1 phiên học khác hôm nay → bấm nút **`⏳ Chưa hoàn thành`** → chỉ 2 tùy chọn **`⏱️ 1. Kéo dài thêm giờ`** và **`📅 2. Dời sang khung giờ khác`** → bấm chip **`+30 phút`** để hệ thống tự nối giờ & sắp xếp lại lịch.
- **🎙️ Lời thoại:** *"Nếu không bấm trên lịch, sinh viên có thể nhắn trực tiếp vào khung chat để báo đã xong kèm số phút thực tế. Ngược lại nếu tới giờ mà bài vẫn chưa làm xong, em bấm Chưa hoàn thành ngay trên phiên học để chọn kéo dài thêm 30 phút hoặc dời sang 3 khung giờ trống gợi ý — hệ thống tự động xếp lại phần giờ phát sinh mà không làm vỡ lịch."*

#### Bước 4 — Alternative & Exceptional Flow: Khay cứu việc quá khứ (`^`) ở góc dưới trái & Cứu deadline sát hạn (55s)
- **Thao tác:** Đưa chuột xuống **góc dưới bên trái** màn hình → bấm mở khay **`⚠️ ... công việc trong quá khứ chưa xác nhận ^`** → ở việc thứ 1 bấm **`✅ Xong`** → ở việc thứ 2 bấm **`⏳ Chưa xong`** *(nếu việc đã sát/quá hạn không còn chỗ trống, chỉ Modal `⚠️ Không đủ giờ trống trước hạn chót` với 3 phương án cứu deadline)*.
- **🎙️ Lời thoại:** *"Theo Pattern 16, các phiên học đã trôi qua giờ mà người dùng quên xác nhận sẽ không bị đẩy bừa vào tương lai hay để ngổn ngang trên lịch, mà tự thu gọn vào khay góc dưới bên trái. Ở đây chỉ cần một chạm để bấm Xong cho việc đã hoàn thành, hoặc bấm Chưa xong để máy dời lại vào khe trống tương lai. Trong trường hợp ngoại lệ khi việc quá khứ đã sát hạn và không còn đủ chỗ trống, hệ thống sẽ hiện hộp thoại với 3 phương án cứu deadline thay vì âm thầm xóa mất bài. Em cảm ơn thầy!"*

---

### 🎥 VIDEO 8 (F8) — Lê Minh Nhật (`25125032`)
**Chức năng:** Cá nhân hóa Nhịp sinh học: Trắc nghiệm 6 câu, Sóng năng lượng 24h, Giờ ngủ & Thói quen  

#### Bước 1 — Mở đầu (10s)
- **🎙️ Lời thoại:** *"Chào thầy, em là Lê Minh Nhật, MSSV 25125032, Nhóm 03. Video này em demo tính năng Cá nhân hóa Nhịp sinh học qua bài trắc nghiệm 6 câu, biểu đồ sóng năng lượng 24 giờ và bảo vệ giờ ngủ."*

#### Bước 2 — Happy Flow: Làm trắc nghiệm 6 câu → Đổi sóng năng lượng & ảnh hưởng lên Lịch (65s)
- **Thao tác:** Mở tab **🌿 Nhịp Sinh Học** → bấm bắt đầu **Trắc nghiệm 6 câu** → chọn cấu hình **Buổi tối yên tĩnh** & **Thường ước lượng thiếu thời gian** → hoàn tất câu 6 → chỉ **Bảng tổng kết đời thường** (% tỉnh táo + ví dụ thời gian đệm) và **Biểu đồ sóng 24h** đổi đỉnh sang buổi tối → sang tab Lịch chỉ các bài nặng ưu tiên vào buổi tối.
- **🎙️ Lời thoại:** *"Thay vì bắt sinh viên chỉnh các tham số toán học khó hiểu, hệ thống dùng bài trắc nghiệm 6 câu đời thường. Khi em chọn gu học tập trung buổi tối và hay ước lượng thiếu thời gian, bảng tổng kết hiển thị ngay bằng ngôn ngữ dễ hiểu kèm biểu đồ sóng năng lượng 24 giờ có đỉnh vào buổi tối. Nhờ đó, bộ xếp lịch tự động ưu tiên đặt các môn nặng vào buổi tối và cộng thêm thời gian đệm phù hợp."*

#### Bước 3 — Alternative Flow: Cập nhật giờ ngủ & thêm thói quen qua Chat (40s)
- **Thao tác:** Nhắn lần lượt 2 câu *(đã test pass 100%)*:
  - Câu 1: `Đổi giờ ngủ của mình thành 23h đến 6h30 sáng`
  - Câu 2: `Thêm thói quen chạy bộ 3 buổi/tuần, mỗi buổi 45 phút vào buổi chiều`
  - Mở lại tab **🌿 Nhịp Sinh Học** chứng minh dữ liệu đã đồng bộ.
- **🎙️ Lời thoại:** *"Ngoài chỉnh tay trên giao diện, em cũng có thể nhắn trực tiếp qua Chat để đổi giờ ngủ hoặc thêm thói quen mới — mọi thay đổi đều tự đồng bộ sang tab Nhịp sinh học."*

#### Bước 4 — Exceptional Flow: Chặn vi phạm giấc ngủ tối thiểu 6 tiếng (30s)
- **Thao tác:** Nhắn vào Chat: `Đổi giờ ngủ thành 2h sáng đến 6h sáng giúp mình`
- **🎙️ Lời thoại:** *"Ở luồng ngoại lệ, khi em thử rút giờ ngủ xuống còn 4 tiếng từ 2h đến 6h sáng, hệ thống lập tức từ chối và nhắc rõ giới hạn bảo vệ tối thiểu 6 tiếng ngủ mỗi đêm. Em cảm ơn thầy!"*

> [!WARNING]
> **Ghi chú lỗi cần sửa ở Video 8 (phát hiện khi test thực tế):**
> - Nếu gộp cả đổi giờ ngủ + thêm thói quen trong **cùng 1 câu**, LLM hiện có thể gán nhầm mốc `23:00` của giờ ngủ làm giờ chạy bộ. **Khi quay nhớ nhắn tách 2 câu như trên** (đã test pass 100%), và team member phụ trách NLP (`chat_brain.py` / `brain_executor.py`) cần sửa tách `sleep_schedule` khỏi `personal_habits` trong câu ghép.

---

### 🎥 VIDEO 9 (F9) — Lê Minh Nhật (`25125032`)
**Chức năng:** Cảm nhận cuối tuần (Weekly Review) & Tự học thói quen xuyên tuần (Cross-Week Adaptation)  

#### Bước 1 — Mở đầu (10s)
- **🎙️ Lời thoại:** *"Chào thầy, em là Lê Minh Nhật, MSSV 25125032. Video thứ 2 này em demo tính năng Nhìn lại tuần vừa qua và Tự học thói quen xuyên tuần theo Pattern 12 và 13."*

#### Bước 2 — Happy Flow: Weekly Sunday Review (`🔔 Cảm nhận tuần`) (55s)
- **Thao tác:** Bấm nút **🔔 Cảm nhận tuần** trên thanh tiêu đề → trả lời 4 câu cảm nhận tuần qua (chọn *"Hơi quá tải"*, *"Thường làm lâu hơn dự kiến"*) → chỉ kết luận kết hợp cảm nhận + dữ liệu thực tế → bấm **Áp dụng**.
- **🎙️ Lời thoại:** *"Mỗi cuối tuần, nút Cảm nhận tuần cho phép sinh viên phản hồi nhanh 4 câu về mức độ vừa sức. Hệ thống kết hợp cảm nhận chủ quan này với dữ liệu thực tế tuần qua như tỷ lệ bỏ lỡ phiên và thời gian làm thực tế, từ đó đề xuất cập nhật hồ sơ nhịp sinh học chỉ với một nút Áp dụng."*

#### Bước 3 — Alternative Flow: Tự học hệ số đệm theo môn khi sang tuần sau (45s)
- **Thao tác:** Nhắn hoàn thành 1 bài có vượt thời gian (`Mình làm xong đề Tiếng Anh rồi, thực tế mất 105 phút`), sau đó nhắn:
  > `Lập lịch cho tuần sau giúp mình`
- **🎙️ Lời thoại:** *"Khi em yêu cầu lập lịch cho tuần sau và hệ thống đã có nhật ký hoàn thành thực tế M7, thuật toán Empirical Bayes tự động điều chỉnh hệ số dự phòng riêng cho từng nhóm môn học — ví dụ nhóm STUDY được đề xuất tinh chỉnh hệ số đệm việc nhẹ và việc nặng sát thực tế hơn."*

#### Bước 4 — Exceptional Flow: Cold-Start khi chưa có dữ liệu hoàn thành (35s)
- **Thao tác:** Bấm **⚙️ Cài đặt → 🔄 Đặt lại tuần hiện tại** (trạng thái chưa có log hoàn thành) → nhắn `Lập lịch cho tuần sau giúp mình`.
- **🎙️ Lời thoại:** *"Còn trong luồng ngoại lệ Cold-Start khi tuần mới tinh chưa có dữ liệu hoàn thành nào, hệ thống thông báo chưa đủ mẫu và giữ nguyên hệ số mặc định an toàn thay vì tự ý suy diễn sai lệch. Em cảm ơn thầy!"*

---

### 🎥 VIDEO 10 (F10) — Trần Nguyên Khánh (`25125019`)
**Chức năng:** Xem lịch đa góc nhìn (1/3/5/7 ngày, 7/14 ngày, xuyên nửa đêm), Nhập/Xuất `.ics` & Cấu hình AI/Theme  

#### Bước 1 — Mở đầu (10s)
- **🎙️ Lời thoại:** *"Chào thầy, em là Trần Nguyên Khánh, MSSV 25125019, Nhóm 03. Video cuối này em demo các chế độ xem lịch đa góc nhìn, nhập xuất thời khóa biểu chuẩn ICS và cài đặt AI/giao diện."*

#### Bước 2 — Happy Flow 1: Đa góc nhìn, 7/14 ngày, Ẩn giờ ngủ xuyên nửa đêm & 3 Chủ đề (55s)
- **Thao tác:** Đổi góc nhìn **7 ngày → 3 ngày → 1 ngày → 7 ngày**, chuyển tab **📋 Danh Sách Việc**; vào **⚙️ Cài đặt** bật **14 ngày** và bật/tắt **Ẩn khung giờ ngủ** (giờ ngủ `23:30–06:30` xuyên nửa đêm hiển thị mượt); đổi 3 theme **Botanical → Light → Dark**.
- **🎙️ Lời thoại:** *"SmartSchedule hỗ trợ xem linh hoạt theo 1, 3, 5 hoặc 7 ngày, mở rộng cửa sổ lập lịch lên 14 ngày, cùng chế độ Danh sách việc gọn gàng. Tính năng ẩn khung giờ ngủ xử lý chính xác cả khoảng ngủ vắt qua nửa đêm 00:00 theo Pattern 9, và người dùng có thể đổi nhanh 3 chủ đề Botanical, Sáng và Rừng đêm."*

#### Bước 3 — Happy Flow 2: Nhập/Xuất `.ics`, `.csv`, `.json` & Lưu bền vững SQLite (50s)
- **Thao tác:** Vào **⚙️ Cài đặt → 📅 Nhập .ics** chọn [demo_tkb_full.ics](./demo_tkb_full.ics) → bấm **Lưu lịch** → ấn `F5` tải lại trang (lịch còn nguyên) → bấm **Xuất `.ics`** và **Xuất `.csv`** → mở nhanh file `.ics` vừa tải cho thấy chuẩn RFC 5545.
- **🎙️ Lời thoại:** *"Người dùng có thể nhập toàn bộ thời khóa biểu, bữa ăn và deadline từ file chuẩn ICS chỉ trong một chạm. Dữ liệu được lưu bền vững vào SQLite nên tải lại trang vẫn giữ nguyên, đồng thời hỗ trợ xuất ngược ra file ICS chuẩn RFC 5545 để đồng bộ thẳng lên Google Calendar hoặc Apple Calendar."*

#### Bước 4 — Exceptional Flows: File `.ics` hỏng, Chế độ Offline Fallback & Xác nhận Xóa tất cả (55s)
- **Thao tác 1 (Bad ICS):** Nhập file [demo_bad.ics](./demo_bad.ics) → chỉ thông báo cảnh báo an toàn, không mất lịch hiện tại.
- **Thao tác 2 (Offline Mode):** Vào **⚙️ → 🤖 AI Chatbot**, xóa key (hoặc nhập key sai) để sang chế độ Offline → nhắn `"Ôn bài Hóa 1 tiếng trước 22h thứ 6"` → vẫn xếp lịch thành công.
- **Thao tác 3 (Delete Guard):** Bấm **Xóa tất cả lịch…** → chỉ modal xác nhận bảo vệ có tùy chọn giữ lại lịch cố định → bấm **Hủy**.
- **🎙️ Lời thoại:** *"Về các luồng ngoại lệ: Thứ nhất, khi nhập file ICS lỗi định dạng, hệ thống cảnh báo an toàn và không làm mất lịch đang có. Thứ hai, khi không có API Key hoặc key bị lỗi, ứng dụng tự chuyển sang chế độ Offline vẫn xếp lịch bình thường. Cuối cùng, thao tác Xóa tất cả lịch luôn có hộp thoại xác nhận để chống bấm nhầm. Em cảm ơn thầy!"*

---

## 4. Checklist Nộp Bài Trước 23:59 Thứ Bảy Tuần Sau

- [ ] **10 video tách riêng** trên YouTube ở chế độ **Unlisted** hoặc **Public** *(kiểm tra mở thử bằng tab ẩn danh)*.
- [ ] **Đủ 7/7 thành viên** nói bằng **giọng thật**.
- [ ] **File nén `Group03.zip`** (nếu > **20MB** phải chia nhỏ nộp trực tiếp, không nộp link Drive):
  1. *(Tùy chọn)* Minh chứng phân công công việc.
  2. **Git Commit Log:** Section 0 tổng hợp (MSSV, Họ tên, **đủ tất cả Git username** — nhớ ghi cả `TrendBattles` và `Nguyen Nguyen Gia Bao` cho Gia Bảo, số commit, `%` đóng góp tổng = `100%`, giải thích *reasoning* nếu `%` lệch nhiều so với commit, tóm tắt công việc, **link YouTube các video của từng người**) + Section 1–7 full commit log.
  3. **AI Usage:** Section 0 tổng hợp + Section 1–7 full log AI.
  4. **Source Code sạch:** Link Git + code sạch *(nhớ xóa `.venv/`, `__pycache__/`, `.pytest_cache/`, `environments/.env`, `data/runtime/*.db` trước khi nén)*.

