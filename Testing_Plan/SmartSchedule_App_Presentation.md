# Tài Liệu Giới Thiệu Ứng Dụng SmartSchedule (Nhóm 03)

**Môn học:** Tư duy Tính toán (CS252) — Khoa Công nghệ Thông tin, Trường ĐH Khoa học Tự nhiên, ĐHQG-HCM (FIT-HCMUS)  
**Nhóm thực hiện:** Nhóm 03 (*SmartSchedule*)  
**Mục đích tài liệu:** Trình bày tổng quan về ứng dụng SmartSchedule, bài toán thực tế và công dụng đối với người học, đồng thời giải thích chuẩn hóa các khái niệm cốt lõi (`slot`, trạng thái lưới, nhịp sinh học, bộ đệm sai số, mật độ tải) làm nền tảng cho kiến trúc thuật toán và hệ thống kiểm định `Testing_System v2.1`.

---

## 1. Giới Thiệu Chung: SmartSchedule Là Gì?

### 1.1. Định nghĩa ứng dụng
**SmartSchedule** là một hệ thống **lập lịch học tập và công việc cá nhân tự động, tất định (*deterministic*)** dành cho học sinh và sinh viên. Từ danh sách đầu việc cần làm, thói quen hằng tuần, giờ ngủ và thời khóa biểu cố định của người học trong **7 ngày (1 tuần)** hoặc **14 ngày (2 tuần)**, ứng dụng tự động xây dựng thời gian biểu chi tiết theo từng mốc 15 phút với thời gian phản hồi dưới `1 giây`.

Tính **tất định** bảo đảm rằng cùng một dữ liệu đầu vào, hệ thống luôn tạo ra duy nhất một kết quả chuẩn xác (kiểm chứng qua mã băm `SHA-256`), không xảy ra tình trạng mỗi lần bấm xếp lịch lại nhảy ra một lịch ngẫu nhiên khác nhau.

### 1.2. Bài toán thực tế cần giải quyết
Trong thực tế học tập, việc tự xếp lịch bằng tay hoặc bằng các ứng dụng lịch thông thường hay thất bại vì 4 nguyên nhân phổ biến:
1. **Ước lượng thiếu thời gian (*Planning Fallacy*):** Sinh viên thường dự đoán thời gian làm bài ít hơn thực tế, khiến chỉ cần một bài tập bị kéo dài là vỡ dây chuyền cả ngày hôm sau.
2. **Dồn bài sát hạn (*Cramming*) & Kiệt sức (*Burnout*):** Xếp quá nhiều môn nặng trong cùng một ngày, học thông mạch hàng giờ không nghỉ, hoặc làm bài khó vào khung giờ đầu óc mệt mỏi.
3. **Bỏ qua sự phụ thuộc & nhịp sinh học:** Việc B cần hoàn thành việc A trước nhưng lịch không phản ánh thứ tự; người học kiểu *"Cú đêm"* bị ép xếp môn khó vào sáng sớm.
4. **Dễ sụp đổ khi có biến cố:** Khi phát sinh lịch họp đột xuất, làm một bài tập lố giờ, hoặc tuần có khối lượng vượt khả năng, các bộ xếp lịch đơn giản thường xóa xếp lại toàn bộ (gây xáo trộn tâm lý) hoặc tự ý cắt bỏ công việc mà không báo rõ lý do.

### 1.3. Công dụng chính của SmartSchedule đối với người dùng
* **Tự động lập lịch đúng hạn & an toàn sức khỏe:** Bảo đảm **0 vi phạm luật cứng** (không đè lên giờ ngủ, giờ học trên lớp, giờ ăn) đồng thời chủ động giữ khoảng nghỉ và giới hạn tải theo ngày.
* **Cá nhân hóa theo nhịp sinh học:** Khớp các công việc đòi hỏi tư duy sâu vào khung giờ tỉnh táo nhất (*Peak*) của từng kiểu người dùng (*Chim sớm*, *Buổi chiều*, *Cú đêm*, *Cân bằng*).
* **Chủ động phòng hờ trễ giờ:** Tự động cộng thời gian dự phòng (*buffer*) trước khi đặt lịch và chừa khe đệm sau các phiên gần hạn nộp.
* **Ứng phó linh hoạt ngoài đời thực:** Hỗ trợ sửa lịch cục bộ (*Local Repair*) khi phát sinh sự cố hoặc lố giờ để giữ ổn định phần lịch còn lại; khi tuần quá tải thật, hệ thống giữ lại các việc quan trọng nhất và đề xuất phương án xử lý để người dùng tự quyết định.
* **Nhập liệu tiện lợi & liên thông lịch ngoài:** Hỗ trợ vừa nhập tay chi tiết vừa nhập nhanh bằng câu tự nhiên, chọn ghim cố định (`PINNED`) theo ý muốn, và xuất/nhập chuẩn lịch `.ics`, `.csv`, `.json`.

---

## 2. Mô Hình Hóa Thời Gian, Không Gian Lưới & Thông Số Đầu Vào

Để thuật toán hiểu và xử lý chính xác lịch sinh hoạt của một con người, SmartSchedule quy đổi toàn bộ thế giới thực về một **mô hình toán học thống nhất** gồm 5 nhóm khái niệm nền tảng sau:

### 2.1. Đơn vị `slot` (`15 phút/ô`) & Lưới thời gian (`TimeGridManager`)
Ứng dụng rời rạc hóa dòng thời gian liên tục thành các ô vuông bằng nhau gọi là **`slot`**:
* **`1 slot = 15 phút`** $\Rightarrow$ **`1 giờ = 4 slots`** $\Rightarrow$ **`1 ngày = 96 slots`**.
* **Cửa sổ 1 tuần (`horizon_days = 7`):** gồm **`672 slots`** (đánh số từ `0` đến `671`).
* **Cửa sổ 2 tuần (`horizon_days = 14`):** gồm **`1344 slots`** (dành cho các hạn chót vắt sang tuần sau).
* Một phiên học (`ScheduleBlock`) luôn biểu diễn bởi cặp nửa khoảng nguyên `[start_slot, end_slot)`.

**Ý nghĩa thiết kế của bước lưới 15 phút:**
* Đủ mịn để khớp mọi độ dài phiên học thực tế (`30p`, `45p`, `60p`, `90p`) và kiểm tra được khoảng nghỉ hồi phục tối thiểu `> 10 phút` (`1 slot = 15 phút`).
* Không gian trạng thái vừa đủ nhỏ (`672–1344` ô) giúp các thuật toán tối ưu chạy hoàn tất mượt mà dưới ngưỡng phản hồi tương tác `1000ms`.

### 2.2. Năm (5) trạng thái của một `slot` trên lưới
Mỗi ô `15 phút` trong tuần mang một trạng thái rõ ràng để phân tách phần **bất khả xâm phạm** và phần **có thể xếp lịch**:

| Trạng thái `slot` | Định nghĩa & Nguồn dữ liệu | Ý nghĩa ràng buộc trong hệ thống |
| :--- | :--- | :--- |
| **`SLEEP`** | Giờ ngủ ban đêm theo thói quen người dùng (mặc định `23:30 – 06:30`). | **Luật cứng (`H2`):** Khóa tuyệt đối, thuật toán không bao giờ được xếp việc đè lên giờ ngủ. |
| **`OCCUPIED`** | Thời gian đã có lịch cố định không dời được (lớp học trên trường, ca làm thêm, lịch hẹn). | **Luật cứng (`H1`):** Bất khả xâm phạm, không được xếp trùng khối tự học vào đây. |
| **`MEAL`** | Khung giờ ăn uống cố định (trưa/tối) trong lịch sinh hoạt. | Thuộc nhóm cố định không đè lên; được theo dõi riêng để **tránh xếp việc vừa/nặng kẹp sát 2 đầu bữa ăn**. |
| **`REST`** | Khe nghỉ giải lao `15 phút` (`1 slot`) được hệ thống chừa sau phiên học nặng hoặc kéo dài. | Bảo vệ não bộ hồi phục sau căng thẳng, ngăn tình trạng học thông mạch nhiều giờ liền. |
| **`FREE`** | Ô trống thực sự còn lại trên lưới sau khi trừ các trạng thái trên. | Là **tài nguyên duy nhất** mà thuật toán được phép đặt phiên tự học mới (`ScheduleBlock`). |

### 2.3. Định nghĩa Nhịp sinh học cá nhân (`Chronotype` & Thang năng lượng `1..3`)
Con người không tỉnh táo đều nhau suốt 24 giờ. SmartSchedule mô hình hóa khả năng tập trung theo ngày bằng **`CircadianEnergyProfile`**, chia 24 giờ thành 4 khung giờ — **Sáng (`06:00–11:59`)**, **Chiều (`12:00–17:59`)**, **Tối (`18:00–23:59`)**, **Đêm (`00:00–05:59`)** — và gán mức năng lượng **`energy`** theo thang `1..3`:
* **`energy = 1` (*Low* — Giờ thấp điểm):** Khung giờ cơ thể dễ mệt, uể oải, năng suất tiếp thu kém.
* **`energy = 2` (*Med* — Giờ trung bình):** Khung giờ tỉnh táo ổn định cho các công việc thường ngày.
* **`energy = 3` (*Peak* — Giờ vàng / Đỉnh):** Khung giờ minh mẫn nhất trong ngày, cần được ưu tiên giữ lại cho việc khó.

Ứng dụng hỗ trợ 4 kiểu nhịp sinh học (`focus_preference` / `Chronotype`) kèm khả năng tùy chỉnh riêng từng giờ:
* **`MORNING` ("Chim sớm"):** `(3, 2, 1, 1)` — Đỉnh vào buổi Sáng, suy giảm dần về Chiều và Tối.
* **`AFTERNOON`:** `(2, 3, 1, 1)` — Đỉnh vào buổi Chiều.
* **`EVENING` ("Cú đêm"):** `(1, 2, 3, 2)` — Buổi Sáng mệt (`1`), đạt đỉnh vào buổi Tối (`3`).
* **`BALANCED` (Mặc định):** `(3, 2, 2, 1)` — Sáng cao, Chiều và Tối duy trì mức khá.

### 2.4. Bộ thông số mô tả Công việc (`Task`) & Thói quen (`PersonalHabit`)
Mỗi đầu việc người dùng đưa vào hệ thống mang các thuộc tính định lượng sau:

* **Thời lượng gốc (`duration_min` / *raw duration*) vs Thời lượng giữ chỗ (`planned_duration_min`):**
  * `duration_min`: Thời gian người dùng tự ước lượng ban đầu (ví dụ `"90 phút"`).
  * `planned_duration_min`: Thời lượng **sau khi cộng bộ đệm dự phòng và làm tròn lên bội `15 phút`** — đây là số slot thực tế mà thuật toán phải cấp phát trên lưới.
* **Độ ưu tiên (`priority`, thang `1..5`):** Mức độ quan trọng của công việc (`1` = thấp nhất, `3` = mặc định, `5` = quan trọng nhất, ví dụ bài thi hoặc đồ án chiếm từ `30%` điểm môn học trở lên). Dùng để quyết định việc nào được giữ lại khi quỹ thời gian bị thiếu.
* **Độ nặng trí óc (`cognitive_load` / `load`, thang `1..3`):** Đo mức độ căng thẳng nhận thức:
  * `load = 1` (*Nhẹ / Light*): Việc lặp lại, ít đòi hỏi suy nghĩ sâu (ghi chép, dọn tài liệu, thói quen nhẹ).
  * `load = 2` (*Vừa / Medium*): Bài tập thường ngày, đọc hiểu tài liệu, lập trình cơ bản.
  * `load = 3` (*Nặng / Deep Work*): Ôn thi, giải thuật khó, viết báo cáo chuyên sâu. Nhóm này được ưu tiên đặt vào giờ **`Peak (energy=3)`**, bắt buộc có `15p` nghỉ ngay sau khi làm, và bị giới hạn tối đa **`2` ca/ngày**.
* **Các mốc thời gian & điều kiện thứ tự:**
  * `deadline_slot` và **`eff_deadline` (Hạn chót hiệu dụng):** Hạn nộp gốc của công việc; nếu việc A phải làm xong trước việc B (`120p`) thì hạn hiệu dụng của A bị kéo lùi về trước hạn của B ít nhất `120p`.
  * `start_after`: Thời điểm mở khóa sớm nhất (không được làm trước khi có đề/tài liệu).
  * `now_slot`: Mốc hiện tại khi người dùng bấm xếp lịch; mọi việc mới không được xếp lùi về quá khứ trước `now_slot`.
  * `depends_on` (`DAG`): Quan hệ phụ thuộc trước–sau một chiều không tạo vòng lặp (đồ thị có hướng không chu trình — việc cha phải hoàn tất trước khi việc con bắt đầu).
* **Quy tắc chia phiên (`is_splittable` & `chunk`):** Nếu cho phép chia nhỏ (`is_splittable=True`), một tác vụ dài có thể cắt thành nhiều mảnh (`chunk`) nằm trong khoảng `[min_chunk_min, max_chunk_min]` (theo 3 mức nhịp làm việc: `LIGHT 30–45p`, `BALANCED 45–90p`, `FLOW 60–120p`).
* **Khóa ghim (`PINNED`) & Hoàn tất (`DONE`):** Block `PINNED` là phiên tự học do người dùng tự ghim cứng ở một vị trí cụ thể trên lịch (thuật toán phải giữ nguyên vị trí này); `DONE` là phiên đã hoàn thành trước `now_slot`.
* **Thói quen cá nhân (`PersonalHabit`):** Các hoạt động lặp hằng tuần không có hạn chót cứng (đọc sách, thể dục, ôn ngoại ngữ), gồm: buổi ưa thích (`preferred_window`: `MORNING`/`AFTERNOON`/`EVENING`/`ANYTIME`), số buổi/tuần (`1..7`), và thời lượng mỗi buổi.

### 2.5. Bộ đệm sai số (*Planning Fallacy Buffer*) & Mật độ tải tuần ($\rho$)
* **3 chế độ tính bộ đệm (`buffer_mode`):**
  1. **`COGNITIVE_LOAD`:** Tự động nới thời lượng tùy độ khó công việc — nhân `alpha_light = 1.20` (`+20%`) cho việc nhẹ/vừa (`load = 1, 2`) và `alpha_heavy = 1.35` (`+35%`) cho việc nặng (`load = 3`), rồi làm tròn lên bội `15p`.
  2. **`HABIT`:** Nhân theo thói quen ước lượng thời gian của người học (`RARELY = 1.00`, `SOMETIMES = 1.10`, `OFTEN = 1.25`).
  3. **`NONE`:** Tắt đệm dự phòng riêng cho từng tác vụ (chỉ làm tròn lên bội `15p`).
* **Mật độ tải / Độ căng tuần ($\rho_{\text{total}}$ và $\rho_{\text{deadline}}$):**
  $$\rho_{\text{total}} = \frac{\text{Tổng slot cần xếp còn lại (đã trừ PINNED)}}{\text{Tổng slot FREE khả dụng (đã trừ SLEEP, OCCUPIED, PINNED)}}$$
  (Tương tự, $\rho_{\text{deadline}}$ chỉ xét riêng các việc có deadline và lượng `FREE` trước hạn muộn nhất.)  
  Nếu $\rho \le 1.0$, tuần về mặt tổng lượng là xếp vừa; nếu **$\rho > 1.0$**, tuần rơi vào trạng thái **quá tải thật** (*Structural Overload*), không thuật toán nào có thể nhét hết toàn bộ mà không vi phạm giờ ngủ hoặc lịch cố định.

---

## 3. Cơ Chế Hoạt Động & Hệ Sinh Thái Thuật Toán

### 3.1. Quy trình tiền xử lý thống nhất (trước khi giải)
Trước khi bất kỳ thuật toán nào chạy, hệ thống đồng loạt thực hiện 4 bước chuẩn hóa đầu vào: **(1)** bung `PersonalHabit` thành các việc không deadline trong tuần; **(2)** cộng bộ đệm sai số để ra `planned_duration_min`; **(3)** khóa trước lịch cố định/`PINNED`, kiểm tra hợp lệ đồ thị `DAG` và tính sẵn bối cảnh năng lượng $O(1)$; **(4)** phân tách nhóm **mù sinh học (`Energy-Blind`)** và **hiểu sinh học (`Energy-Aware`)** theo quyết định `Q10` để phục vụ đối chứng khoa học.

### 3.2. Vai trò & Cơ chế khác biệt của 6 Thuật toán + Bộ sửa lịch cục bộ

| Thành phần | Phân loại | Ưu tiên chính & Cơ chế khác biệt so với các thuật còn lại | Ngân sách |
| :--- | :---: | :--- | :--- |
| **`EDF`** | `Energy-Blind V0` | **Ưu tiên:** Việc có deadline gần nhất (*Earliest Deadline*).<br>**Khác biệt:** Xếp tuần tự vào khe trống *đầu tiên* vừa khít (*First-Fit*), bỏ nghỉ nếu kẹt (*Crunch*); làm **mốc đối chứng nền V0** siêu nhanh. | `~12–37ms` |
| **`WSPT`** | `Energy-Blind V3` | **Ưu tiên:** Tỷ suất giá trị/thời gian `(priority + 1) / planned_slots` (*Quy tắc Smith* — gặt nhiều điểm trong ít phút).<br>**Khác biệt:** Gắn khung công thái học V3 (`ANTI_CRAM`), và tự chuyển sang *ba lô ưu tiên* giữ việc điểm cao khi tuần quá tải. | `~0.16–0.18s` |
| **`LST`** | `Energy-Blind V3` | **Ưu tiên:** Việc còn ít thời gian rảnh nhất (`dyn_slack = eff_deadline - est - planned_slots`).<br>**Khác biệt:** Không sắp tĩnh 1 lần như `EDF`/`WSPT`, mà **tính lại độ rảnh động** trên các việc `ready` của `DAG` sau *mỗi bước đặt*, kèm cứu hạn *Kempe*. | `~0.16–0.18s` |
| **`SCORED_GREEDY`** | **`Energy-Aware V3`** | **Ưu tiên:** Điểm khẩn cấp tăng theo **hàm mũ** khi sát hạn $\times$ `priority` $\times$ giờ vàng `Peak`.<br>**Khác biệt (Mặc định app):** Thử *danh mục 3 chiến lược* (`EDF Ergonomic`, `Heavy Peak First`, `DAG Slack`), chọn lịch tốt nhất rồi *đánh bóng* (`Polish`). | `0.42s` max |
| **`BACKTRACK`** | `Energy-Aware V3` | **Ưu tiên:** Tìm nghiệm có hệ thống trên tuần `7 ngày` (`<= 16` việc đơn).<br>**Khác biệt:** Khác nhóm tham lam đi một mạch, thuật toán duyệt trên `ScheduleState` sống (tối đa `4` khe đại diện/việc) và **cắt tỉa – quay lui** khi nhánh mới tệ hơn lịch chuẩn. | `0.52s` max / `3000` nodes |
| **`HYBRID_ALNS`** | **`Energy-Aware V3`** | **Ưu tiên:** Thoát kẹt cục bộ và tối ưu cân bằng toàn tuần.<br>**Khác biệt (Cao cấp nhất):** Sau 4 chiến lược nền, lặp tối đa `80` vòng **Phá cụm xấu (`5 Ruin`) rồi Tái tạo kiểu `Regret-2`** (ưu tiên việc dễ mất khe độc nhất), vẫn 100% tất định (`seed=20261120`). | `0.65s` max / `80` vòng |
| **`LocalRepairEngine`** | Bộ sửa cục bộ | **Ưu tiên:** Giữ ổn định phần lịch cũ ($\ge 90\%$) khi có sự cố đột xuất hoặc lố giờ.<br>**Khác biệt:** Không xóa xếp lại cả tuần (*Full Rebuild*), chỉ nhổ phần đụng biến cố (`LOCAL_INSERTION`) hoặc đẩy xuôi dây chuyền (`RIPPLE_SHIFT`). | — |

### 3.3. Hạt nhân Công thái học V3 (Tự động tránh kiệt sức)
Trong quá trình xây lịch, mọi thuật toán V3 đều đánh giá từng khe đặt bằng hàm `score_candidate_unit` để:
* **Khớp giờ vàng & đặt cọc `Peak`:** Phạt nặng khi đặt việc `load=3` vào giờ mệt `energy=1` nếu lưới còn chỗ tốt; thậm chí nhắc việc nhẹ nhường giờ vàng cho các việc `load=3` xếp sau.
* **Bảo vệ nghỉ ngơi & trần ngày:** Ép chừa `15 phút` nghỉ ngay sau ca `load=3`, tránh đặt ca nặng ngay sau lớp học dài `>= 90 phút`, giữ tối đa `2` ca `load=3`/ngày và chặn tổng tải `lớp + tự học` vượt ngưỡng mệt mỏi (`> 540p` / `> 600p`).
* **Gom môn & Đệm chống sốc:** Thưởng nối tiếp cùng môn học để giảm chi phí chuyển ngữ cảnh, đồng thời giữ khoảng trống `+25%` sau block có hạn nộp và dùng hoán đổi 2 lớp (**Kempe-eject**) để cứu deadline khi lưới chật.

---

## 4. Cách Hệ Thống Tự Kiểm Định Chất Lượng (`Testing_System v2.1`)

Thay vì gộp mọi tiêu chí về một thang điểm `100` (dễ che lấp lỗi chí mạng — ví dụ nhồi 4 ca nặng một ngày không nghỉ nhưng vẫn đạt 85/100 nhờ khớp giờ vàng), hệ thống dùng bộ chấm độc lập **3 Tầng**:

### 4.1. Tầng 0 — Hai cổng chặn bắt buộc (`G1` & `G2`)
* **`G1` (10 Luật cứng):** Kiểm tra không đè `OCCUPIED`, `SLEEP`, không chồng chéo, kịp deadline, đúng thứ tự `DAG`, tôn trọng `start_after` và `now_slot`, chia `chunk` hợp lệ, đủ `planned_duration_min`, và giữ nguyên `100% PINNED`. Vi phạm $\ge 1$ luật lập tức bị loại (**`INVALID`**).
* **`G2` (Phân định độ căng $\rho$):** Tách rạch ròi rơi bài do **đề quá tải thật** ($\rho > 1 \rightarrow$ **`OVERLOAD_TRIAGE`**) hay do **thuật toán kém** ($\rho \le 1 \rightarrow$ **`SUBOPTIMAL_ALGORITHM_FAILURE`**).

### 4.2. Tầng 1 — 10 Tiêu chí đánh giá trên 4 Trụ cột (Tổng quát & Ví dụ minh họa)
Mười tiêu chí của trình chấm được chia vào **4 trụ cột chất lượng**, mỗi tiêu chí có hai ngưỡng cảnh báo: **Thẻ đỏ (`CRITICAL`)** cho lỗi nặng ảnh hưởng trực tiếp sức khỏe/tiến độ và **Thẻ vàng (`WARNING`)** cho cảnh báo mức vừa:
1. **Hoàn thành & Chống trì hoãn:** Đảm bảo làm xong các việc quan trọng đúng hạn và không dồn bài vô lý sát giờ nộp.
2. **Nhịp sinh học & Sức khỏe:** Khớp việc nặng vào giờ tỉnh táo, bắt buộc nghỉ giải lao hợp lý và khống chế tổng tải học trong ngày.
3. **Tập trung & Cân bằng tuần:** Hạn chế nhảy môn liên tục, giữ thói quen cá nhân khi tuần thoáng, và giữ nhịp giờ học đều giữa ngày đi học – ngày nghỉ.
4. **Chống sốc & Ổn định:** Kiểm tra khả năng chịu đựng khi làm bài bị lố giờ và mức độ ít xáo trộn khi phải sửa lịch đột xuất.

**4 ví dụ tiêu chí đại diện để hình dung cách chấm:**
* **Ưu tiên theo giá trị (`DEADLINE-VAL`):** Không chỉ đếm `%` số việc xong, mà đo `% tổng priority` hoàn thành đúng hạn — ngăn tình trạng làm 9 việc nhẹ `priority=1` rồi bỏ rơi 1 đồ án `priority=5`.
* **Kiểm tra chống lố giờ (`SHOCK-SAFE` — `Shock@+25%`):** Giả lập *mỗi công việc bị làm lố thêm `+25%` thời lượng gốc* để xem có gây trễ hạn dây chuyền hay đụng lịch sau không; nếu tỷ lệ điểm giữ được `< 70%` bị thẻ đỏ, `< 85%` bị thẻ vàng.
* **Nghỉ ngơi & Trần tải ngày (`BREAK-SAFE` & `DAILY-CAP`):** Yêu cầu `100%` ca nặng `load=3` phải có ít nhất `15p` nghỉ ngay sau đó, không học liên tiếp `> 180p` (`3` tiếng) không nghỉ, tối đa `2` ca `load=3`/ngày và tổng `lớp + tự học <= 600p` (`10` tiếng) để tránh kiệt sức.
* **Khớp nhịp sinh học công bằng (`BIO-SYNC`):** Phạt thẻ đỏ nếu xếp việc nặng `load=3` vào giờ mệt `energy=1` dù lịch vẫn còn khe khỏe; tuy nhiên chỉ tính tỷ lệ giờ vàng (`APk%`) trên các việc *thực sự có chỗ trống ở giờ vàng*, tránh phạt oan học sinh học kín buổi sáng trên trường.

### 4.3. Tầng 2 — Chấm Đậu/Rớt từng lịch (`Verdict`) & Xếp hạng nhiều thuật toán
Tầng cuối thực hiện **2 nhiệm vụ tách biệt** nhằm vừa giải thích được cho người học, vừa so sánh công bằng giữa các thuật toán:

1. **Chấm độc lập từng lịch (`Verdict` 5 mức + Top-5 gợi ý `ICEE`):**
   * Mỗi lịch nhận đúng 1 nhãn kết luận: **`INVALID`** (sai luật cứng) $\cdot$ **`OVERLOAD_TRIAGE`** (đề quá tải thật) $\cdot$ **`SUBOPT`** (đề đủ chỗ nhưng thuật toán làm rơi hạn) $\cdot$ **`LOW`** (đủ hạn nhưng dính $\ge 1$ thẻ đỏ hoặc $\ge 2$ thẻ vàng) $\cdot$ **`HIGH_PRODUCTIVITY`** (**đạt chuẩn vàng**: `0` lỗi cứng, `0` thẻ đỏ, tối đa `1` thẻ vàng).
   * Đồng thời, hệ thống chọn lọc **tối đa 5 cảnh báo `ICEE` quan trọng nhất** (nêu rõ nguyên nhân và cách chỉnh) để người dùng sửa nhanh mà không bị rối vì quá nhiều thông báo nhỏ.
2. **Xếp hạng nhiều thuật toán ("Bảng tổng sắp huy chương có vùng làm tròn"):**
   * Khi đặt nhiều thuật toán lên bàn cân, hệ thống không cộng điểm trung bình mà **so sánh từng bậc từ quan trọng nhất xuống thấp hơn** (giống xếp hạng huy chương Olympic: Vàng luôn đứng trên Bạc, không thể lấy nhiều Đồng bù cho việc thua Vàng): *Luật cứng & Tốc độ `<= 1s`* $\rightarrow$ *Nhãn `Verdict`* $\rightarrow$ *Điểm kịp hạn* $\rightarrow$ *Chống sốc* $\rightarrow$ *Nghỉ ngơi* $\rightarrow$ *Nhịp sinh học* $\rightarrow$ ...
   * Ở các tiêu chí mềm phía sau, con số được gom theo **bậc dung sai** (ví dụ làm tròn theo nấc `5%`, `10%` hoặc `30 phút`) để tránh việc chênh lệch vài phút lẻ ở tiêu chí phụ lại đánh bại một lịch tốt hơn rõ rệt.
