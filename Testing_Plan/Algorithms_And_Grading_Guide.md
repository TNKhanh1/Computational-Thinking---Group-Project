# Tài Liệu Kỹ Thuật Phản Biện: Hiểu Từ Gốc Đến Ngọn Bộ Thuật Toán & Trình Chấm `Testing_System v2.1`

> **Mục đích tài liệu:** Giải thích đầy đủ từ góc độ **người dùng mở app lần đầu** cho tới **chi tiết thuật toán & trình chấm**, giúp mọi thành viên Nhóm 03 (kể cả bạn chưa từng đọc dòng code nào) nắm chắc: **(0)** mọi khái niệm/ký hiệu xuất hiện trong hệ thống, **(1)** quy trình tiền xử lý và 6 thuật toán xếp lịch + động cơ sửa lịch trong `group03-smartschedule-baseline/src/solvers/`, và **(2)** bộ tiêu chí, công thức, ngưỡng phạt và cơ chế xếp hạng của `Testing_System/`.  
> **Đối chiếu mã nguồn trực tiếp:** Toàn bộ tên biến, hằng số, công thức và hành vi được trích 100% từ [`src/models.py`](../group03-smartschedule-baseline/src/models.py), [`src/config.py`](../group03-smartschedule-baseline/src/config.py), [`src/estimate_buffer.py`](../group03-smartschedule-baseline/src/estimate_buffer.py), [`src/solvers/`](../group03-smartschedule-baseline/src/solvers/registry.py) và [`Testing_System/evaluator/`](../Testing_System/evaluator/schedule_evaluator.py).

---

## Phần 0. Bối Cảnh Sử Dụng App & Từ Điển Thuật Ngữ Cho Người Mới

Hãy tưởng tượng một sinh viên/học sinh **mở SmartSchedule lần đầu tiên**. Trước khi thuật toán chạy, app cần biến những gì người dùng nhập bằng ngôn ngữ tự nhiên thành các con số chuẩn xác. Dưới đây là toàn bộ "bản đồ thuật ngữ" theo đúng 4 bước người dùng đi qua:

### 1. Hồ sơ tuần học & Nhịp sinh học cá nhân (`CommitmentsProfile`)
* **`horizon_days` (Tầm lập lịch):** Số ngày app lên lịch giúp bạn, hiện hỗ trợ **`7` ngày** (1 tuần) hoặc **`14` ngày** (2 tuần).
* **`slot` (Ô thời gian 15 phút):** Đơn vị chia nhỏ nhất của app (giống 1 ô vuông trên thời khóa biểu). Quy đổi: `1 giờ = 4 slots`, `1 ngày = 96 slots`, `7 ngày = 672 slots`, `14 ngày = 1344 slots`. Một khối học kéo dài từ `[start_slot, end_slot)`.
* **Các trạng thái của một `slot` trên lưới thời gian (`TimeGridManager`):**
  * **`SLEEP`:** Giờ ngủ ban đêm (mặc định `23:30–06:30`), là **luật cứng không bao giờ được đè lên**.
  * **`OCCUPIED`:** Giờ đã có lịch cố định không dời được (giờ học trên lớp, ca làm thêm, lịch hẹn cố định).
  * **`MEAL`:** Giờ ăn trưa/tối (nằm trong lịch cố định, nhưng được trình chấm dùng riêng để kiểm tra xem bạn có bị "kẹp" học nặng sát trước và sát sau bữa ăn hay không).
  * **`REST`:** Khe nghỉ giải lao `15 phút` (`1 slot`) được chèn giữa hoặc ngay sau phiên học nặng.
  * **`FREE`:** Ô thời gian còn trống thực sự mà thuật toán có thể dùng để xếp việc tự học.
* **`Chronotype` / `focus_preference` (Kiểu nhịp sinh học cá nhân):** Con người không tỉnh táo đều nhau suốt 24h. App phân 4 nhóm khung giờ trong ngày — Sáng (`06:00–11:59`), Chiều (`12:00–17:59`), Tối (`18:00–23:59`), Đêm (`00:00–05:59`) — theo thang năng lượng `energy` từ `1` đến `3`:
  * **`energy = 1` (*Low*):** Giờ oải/mệt, dễ mất tập trung.
  * **`energy = 2` (*Med*):** Giờ tỉnh táo trung bình.
  * **`energy = 3` (*Peak* — Giờ vàng/Đỉnh):** Giờ đầu óc minh mẫn nhất trong ngày.
  * 4 cấu hình mẫu có sẵn (`CIRCADIAN_PROFILE_DEFAULTS`): **`MORNING`** ("Chim sớm": `(3, 2, 1, 1)`), **`AFTERNOON`** (`(2, 3, 1, 1)`), **`EVENING`** ("Cú đêm": `(1, 2, 3, 2)`), **`BALANCED`** (mặc định: `(3, 2, 2, 1)`). Người dùng cũng có thể chỉnh chi tiết từng giờ qua `CircadianEnergyProfile.hourly_levels`.

### 2. Công việc cần làm & Thói quen (`Task` & `PersonalHabit`)
Khi thêm một đầu việc (bài tập, ôn thi, đồ án...), người dùng cung cấp các thông số sau:
* **`duration_min` (Thời lượng ước tính gốc, hay còn gọi là `raw duration`):** Số phút *chính người dùng tự đoán* là mình cần để làm xong việc (ví dụ: `"Làm lab 90 phút"`).
* **`priority` (Độ ưu tiên / Tầm quan trọng, thang `1..5`):** `1` = thấp nhất (việc phụ), `3` = mặc định, `5` = quan trọng nhất (ví dụ thi cuối kỳ, bài tập chiếm `>= 30%` tổng điểm môn học theo bảng `grade_weight`).
* **`cognitive_load` (viết gọn trong tài liệu là `load`, thang `1..3` — Mức nặng trí óc):** Đo độ căng não của công việc:
  * **`load = 1` (*LIGHT / SHALLOW* — Nhẹ):** Việc lặp lại, ít đòi hỏi suy nghĩ sâu (chép bài, dọn tài liệu, thói quen nhẹ).
  * **`load = 2` (*MEDIUM* — Vừa):** Bài tập thường ngày, đọc hiểu tài liệu, viết code cơ bản.
  * **`load = 3` (*DEEP / Heavy* — Nặng / Tư duy sâu):** Ôn thi khó, giải thuật, viết báo cáo chuyên sâu. Cần đặt vào giờ `Peak (energy=3)` và bắt buộc nghỉ sau khi làm xong.
* **`deadline` (`deadline_slot`):** Hạn chót phải nộp/hoàn thành. Thuật toán còn tính **`eff_deadline` (Hạn chót hiệu dụng)**: nếu việc A phải làm xong trước việc B, mà B có hạn Thứ Sáu (`120p`), thì hạn thực tế của A bị kéo lùi về trước Thứ Sáu ít nhất `120p` để còn kịp làm B.
* **`depends_on` & `DAG` (Chuỗi việc phụ thuộc trước–sau):** Ví dụ *"Đọc chương 1"* $\rightarrow$ *"Làm bài tập chương 1"*. Các mũi tên phụ thuộc một chiều không tạo vòng lặp được gọi là **đồ thị có hướng không chu trình (`DAG` — *Directed Acyclic Graph*)**. Việc đứng trước gọi là **task cha**, việc đứng sau gọi là **task con**.
* **`start_after` (Mốc mở khóa sớm nhất):** Thời điểm việc mới bắt đầu làm được (ví dụ tài liệu sáng Thứ Ba thầy mới phát thì không thể xếp làm vào Thứ Hai).
* **`now_slot` (Mốc thời gian "Bây giờ"):** Thời điểm hiện tại khi bấm xếp lịch; mọi việc mới không được xếp lùi về quá khứ trước mốc `now_slot`.
* **`is_splittable` & `chunk` (Cho phép chia nhỏ phiên học):** Nếu `is_splittable=True`, một đồ án dài `180 phút` có thể cắt thành nhiều mảnh (**`chunk`**) nằm trong giới hạn `[min_chunk_min, max_chunk_min]` (ví dụ `45–90 phút` ở chế độ `BALANCED`, hoặc `30–45p` `LIGHT`, `60–120p` `FLOW`) để chèn vừa các khe trống trong tuần.
* **`PINNED` & `DONE` (Khóa ghim & Đã xong):** Block `PINNED` là phiên tự học do người dùng tự ghim cứng trên lịch (thuật toán không được dời chỗ); `DONE` là phiên đã học xong trước `now_slot`.
* **`PersonalHabit` (Thói quen cá nhân):** Các việc lặp lại mỗi tuần **không có deadline cứng** (như đọc sách, tập thể dục, ôn từ vựng) gồm: buổi ưa thích (`preferred_window`: `MORNING`/`AFTERNOON`/`EVENING`/`ANYTIME`), số buổi/tuần (`frequency_per_week`) và số phút/buổi.

### 3. Đệm phòng hờ lố giờ (*Planning Fallacy Buffer*) & Độ căng của tuần ($\rho$)
Con người thường hay ước lượng thiếu thời gian mình thực tế cần (*Planning Fallacy* — Ngụy biện hoạch định). Vì vậy app có hệ thống **cộng thêm thời gian dự phòng (buffer)** trước khi xếp lịch:
* **`buffer_mode` (Chế độ tính đệm — 3 lựa chọn):**
  1. **`COGNITIVE_LOAD` (Đệm theo độ nặng trí óc):** Việc càng nặng đầu càng dễ phát sinh vướng mắc nên nhân hệ số lớn hơn:
     * **`alpha_light` ($\alpha_{\text{light}}$, mặc định `1.20` — tức cộng `+20%`):** Hệ số nhân áp cho việc nhẹ và vừa (`load = 1` hoặc `load = 2`). Ví dụ việc `60p` sẽ được giữ chỗ thành `72p` rồi làm tròn lên bội `15p` thành `75p`.
     * **`alpha_heavy` ($\alpha_{\text{heavy}}$, mặc định `1.35` — tức cộng `+35%`):** Hệ số nhân áp cho việc nặng (`load = 3`). Ví dụ việc `60p` giữ chỗ thành `81p` $\rightarrow$ làm tròn lên `90p`.
  2. **`HABIT` (Đệm theo thói quen hay ước lượng trễ — dựa vào `estimate_habit`):** Người dùng tự khai mức độ hay đoán thiếu giờ: **`RARELY`** (hiếm khi trễ $\rightarrow \times 1.00$, không cộng thêm), **`SOMETIMES`** (thỉnh thoảng trễ $\rightarrow \times 1.10$), **`OFTEN`** (hay trễ $\rightarrow \times 1.25$).
  3. **`NONE` (Tắt đệm cho từng việc):** Không cộng hệ số dự phòng, chỉ làm tròn lên bội `15p` gần nhất.
* **`planned_duration_min` / `planned_slots`:** Thời lượng **sau khi đã cộng buffer và làm tròn lên bội `15p`** — đây là độ dài thật mà thuật toán phải kiếm chỗ trên lưới.
* **$\rho_{\text{total}}$ và $\rho_{\text{deadline}}$ (Mật độ tải / Độ căng của tuần):**
  * Hiểu đơn giản là **tỷ lệ "tổng giờ cần học / tổng giờ rảnh còn lại"** (tính phần chưa xếp, đã trừ hết phần đã ghim `PINNED`).
  * $\rho = 0.60$ nghĩa là tuần chỉ dùng `60%` quỹ thời gian rảnh (tuần thoáng); $\rho = 0.90$ là rất sát (tuần căng); **$\rho > 1.0$** nghĩa là nhu cầu vượt quá 100% chỗ trống (tuần **quá tải thật**, chắc chắn không thuật toán nào nhét hết nổi).

### 4. Thuật ngữ Kiến trúc & Đánh giá hay gặp trong tài liệu
* **`Energy-Blind` vs `Energy-Aware` (Mù sinh học vs Hiểu sinh học):** Thuật toán `Energy-Blind` hoàn toàn không biết khung giờ nào bạn tỉnh táo hay mệt (`energy` `1..3`) — chỉ xếp sao cho vừa chỗ và kịp hạn; thuật toán `Energy-Aware` đọc biểu đồ sinh học để đặt việc nặng (`load=3`) vào giờ vàng (`Peak`).
* **`V0` vs `V3`:** `V0` là thế hệ thuật toán gốc đơn giản đầu tiên; `V3` là thế hệ thuật toán nâng cấp hiện tại có tích hợp hạt nhân công thái học (giữ giờ nghỉ, tránh kiệt sức, biết cứu hạn).
* **`Portfolio` (Danh mục đa chiến lược):** Thay vì đặt cược vào đúng 1 cách xếp từ đầu tới cuối, thuật toán V3 thử nhanh 3–4 chiến lược xếp khác nhau rồi giữ lại lịch tốt nhất.
* **`Polish` (Đánh bóng / Tinh chỉnh cục bộ):** Sau khi đã có một lịch hoàn chỉnh, thuật toán đi rà lại xem có thể dịch chuyển nhẹ 1 block hoặc đổi chỗ 2 block cho nhau để lịch mượt hơn, đều ngày hơn hay không.
* **`First-Fit` (Nhét khe vừa đầu tiên):** Chiến lược cực đơn giản: quét từ đầu tuần đến cuối tuần, gặp chỗ trống nào đủ dài thì nhét ngay vào đó.
* **`Regimes` & `Fuzz` (Hai bộ đề kiểm tra của trình chấm):**
  * **`Regimes` (6 kịch bản chuẩn hóa `R1–R6`):** Các bộ đề giả lập có chủ đích từng tình huống khó trong đời sinh viên (tuần thoáng, tuần dồn hạn, lệch nhịp ngủ–học, trì hoãn + chuỗi phụ thuộc, quá tải thật, và sự cố đột xuất/lố giờ).
  * **`Fuzz` (Đề sinh ngẫu nhiên có kiểm chứng):** Máy tự đẻ hàng chục bộ đề ngẫu nhiên với độ khó khác nhau (`LOOSE`, `TIGHT`, `OVERLOAD`) để thử sức bền thuật toán trên các tình huống chưa từng thấy trước.
* **`SLA` (*Service Level Agreement* — Ngưỡng tốc độ phản hồi):** Với web tương tác cá nhân, người dùng bấm nút xếp lịch phải có kết quả trong **`<= 1000ms` (1 giây)**.

---

## Phần I. Quy Trình Tiền Xử Lý Chung (Chạy Giống Nhau Trước Mọi Thuật Toán)

Mọi thuật toán trong hệ thống không xếp lịch trực tiếp trên văn bản rời rạc mà đều chạy trên cùng một lưới toán học chuẩn hóa (`TimeGridManager`) theo **4 bước tiền xử lý** sau:

1. **Bung thói quen cá nhân (`expand_personal_habits`):** Chuyển mỗi `PersonalHabit` (ví dụ *"Đọc sách 3 lần/tuần, mỗi lần 30p"*) thành `3` task rời không có deadline, có `start_after` rải đều trong tuần.
2. **Áp bộ đệm ước lượng sai số ([`estimate_buffer.py`](../group03-smartschedule-baseline/src/estimate_buffer.py)):**
   * `COGNITIVE_LOAD`: `planned = max(RoundUp_15(est), RoundUp_15(est * α))` với $\alpha_{\text{light}} = 1.20$ (`load = 1, 2`) và $\alpha_{\text{heavy}} = 1.35$ (`load = 3`).
   * `HABIT`: `planned = max(RoundUp_15(est), nearest_15(est * mult))` với `RARELY = 1.00`, `SOMETIMES = 1.10`, `OFTEN = 1.25`.
   * `NONE`: giữ `RoundUp_15(est)`.
3. **Chuẩn hóa `DAG`, Quá hạn & Ghim cố định (`PINNED`):**
   * Loại sớm các task lỗi dữ liệu: phụ thuộc vòng tròn (`A -> B -> A`, lỗi `CIRCULAR_DEPENDENCY`), thiếu cha (`MISSING_PREREQUISITE`), hoặc hạn đã trôi qua quá khứ (`past_due`).
   * Với chuỗi `depends_on`, đếm số việc con cháu phía sau (`descendant_count`) và truyền ngược hạn hiệu dụng `eff_deadline` (cha không được kết thúc muộn hơn `eff_deadline(con) - planned_slots(con)`).
   * Đặt trước toàn bộ block `PINNED` hợp lệ lên lưới và trừ phần thời lượng đã ghim đó khỏi cả tử số lẫn mẫu số khi tính độ căng $\rho_{\text{total}}, \rho_{\text{deadline}}$.
4. **Ranh giới tách nhóm `Energy-Blind` vs `Energy-Aware` (Quyết định `Q10`):**
   * Nhóm **`Energy-Blind` (`EDF`, `WSPT`, `LST`)** luôn truyền `energy_aware=False`: **tuyệt đối không đọc** `CircadianEnergyProfile`. Điều này bảo đảm nếu bạn đổi hồ sơ từ `"Chim sớm"` (`MORNING`) sang `"Cú đêm"` (`EVENING`), các thuật toán này cho ra lịch giống nhau từng bit ở bài kiểm định đối chứng (`T09 Controlled Ablation`).
   * Nhóm **`Energy-Aware` (`SCORED_GREEDY`, `BACKTRACK`, `HYBRID_ALNS`)** đặt `energy_aware=True`: khai thác trọn vẹn biểu đồ năng lượng cá nhân.

*Ngoài ra*, các thuật toán V3 gọi `ErgonomicContext.build` ([`ergonomic_engine.py`](../group03-smartschedule-baseline/src/solvers/ergonomic_engine.py#L339)) để tính sẵn **mảng tổng tiền tố** (`pref_free`, `pref_low`, `pref_peak`, `pref_energy_sum`, `pref_tod_sin`, `pref_tod_cos`). Nhờ mảng cộng dồn này, thuật toán kiểm tra xem một đoạn `[s, e)` bất kỳ có trống hoàn toàn không và có tổng năng lượng bao nhiêu chỉ trong **thời gian hằng số $O(1)$** (mất 1 phép trừ thay vì vòng lặp duyệt từng slot).

---

## Phần II. Định Nghĩa, Chức Năng & Cách Hoạt Động Của Các Thuật Toán Hiện Giờ

Hệ thống hiện triển khai **6 thuật toán lập lịch chính** (đăng ký trong [`registry.py`](../group03-smartschedule-baseline/src/solvers/registry.py)) và **1 động cơ sửa lịch cục bộ** ([`local_repair.py`](../group03-smartschedule-baseline/src/solvers/local_repair.py)):

### Bảng tóm tắt vai trò 6 Thuật toán Lập lịch

| # | Mã thuật toán | Triết lý dễ hiểu | Đọc Sinh học? | Vai trò thực tế trong SmartSchedule | Ngân sách chạy |
| :-: | :--- | :--- | :---: | :--- | :--- |
| **1** | **`EDF`** | Việc nào sắp hết hạn làm trước, gặp chỗ trống đầu tiên là nhét (`V0`). | Không (`V0`) | Mốc đối chứng nền (*Baseline V0*), siêu nhanh để so sánh tiến bộ. | ~`12–37ms` |
| **2** | **`WSPT`** | Việc nào "đáng giá trên mỗi phút" cao nhất làm trước (*Quy tắc Smith*). | Không (`Blind V3`) | Đối chứng chiến lược tối ưu tỷ suất giá trị và xử lý quá tải. | ~`0.16–0.18s` |
| **3** | **`LST`** | Việc nào có *độ rảnh còn lại ít nhất* làm trước, tính lại sau mỗi bước. | Không (`Blind V3`) | Đối chứng chiến lược trì hoãn có tính toán (*Dynamic Slack*). | ~`0.16–0.18s` |
| **4** | **`SCORED_GREEDY`** | Chấm điểm khẩn cấp kiểu tâm lý học + thử nhiều chiến lược + chải chuốt. | Có (`V3`) | **Thuật toán mặc định cho Web UI & API** — nhanh, mượt và đạt chuẩn sức khỏe. | `0.42s` max |
| **5** | **`BACKTRACK`** | Thử đặt – sai thì quay lui thử khe khác có cắt nhánh thông minh. | Có (`V3`) | Đối chứng tìm kiếm có hệ thống (DFS Nhánh-Cận) trên tuần `7 ngày`. | `0.52s` max / `3000` nodes |
| **6** | **`HYBRID_ALNS`** | Xếp xong rồi cố tình "phá cụm xấu để xếp lại kiểu hối tiếc" nhiều vòng. | Có (`V3`) | **Thuật toán cao cấp nhất** — chất lượng `HIGH_PRODUCTIVITY` và cân bằng tuần tối đa. | `0.65s` max / `80` vòng |

---

### Chi tiết từng thuật toán

#### 1. `EDF` — Earliest Deadline First + First-Fit ([`greedy_edf.py`](../group03-smartschedule-baseline/src/solvers/greedy_edf.py))
* **Ý tưởng đời thường:** Giống sinh viên thấy bài nào sắp đến hạn nộp nhất thì làm ngay vào khoảng trống đầu tiên nhìn thấy trên lịch, không quan tâm lúc đó mình mệt hay tỉnh táo.
* **Cách hoạt động:**
  1. Sắp xếp task theo `_edf_sort_key`: việc có deadline xếp trước việc không deadline $\rightarrow$ deadline sớm hơn đứng trước $\rightarrow$ cùng deadline thì `priority` cao hơn đứng trước $\rightarrow$ thứ tự nhập ban đầu, có sửa lại để task cha `DAG` luôn đứng trước task con.
  2. Chạy pipeline 2 tầng của `BaseScheduler`: lượt thường (`allow_breaks=True`: tránh khe vụn `<30p`, chèn `15p REST` sau phiên `>=90p` hoặc `load=3`); nếu chưa hết việc thì nới sang **Crunch Tier 1** (`allow_breaks=False` — cho phép cắt nghỉ và dùng cả khe vụn `<30p` miễn kịp hạn).
* **Điểm mạnh / Điểm yếu:** Cực nhanh (`~12–37ms`), gần như không bỏ sót việc khi tuần thoáng; nhưng vì "nhét vào chỗ trống đầu tiên", nó hay dồn việc liên tiếp gây mệt (`Stk > 180p`), làm quá nhiều trong 1 ngày (`>600p`) và không né giờ oải (`energy=1`) $\rightarrow$ thường bị chấm `FEASIBLE_BUT_LOW_PRODUCTIVITY`.

#### 2. `WSPT` — Weighted Shortest Processing Time / Quy tắc Smith ([`greedy_wspt.py`](../group03-smartschedule-baseline/src/solvers/greedy_wspt.py))
* **Ý tưởng đời thường:** Xuất phát từ **Quy tắc Smith** trong quản trị sản xuất: giả sử bạn có 1 việc ngắn `30p` điểm `5` và 1 việc dài `180p` điểm `5`, làm việc ngắn trước giúp "gặt" ngay 5 điểm chỉ sau 30 phút. Tỷ suất **"giá trị thu được / thời gian bỏ ra"** chính là `(priority + 1) / planned_slots`.
* **Cách hoạt động (`energy_aware=False` — Blind V3):**
  * *Khi tuần còn xếp đủ ($\rho_{\text{deadline}} \le 1.0$):* Sắp theo `order_key_wspt_value` (giảm dần theo `(priority + 1) / planned_slots`), đặt vào khe tốt nhất theo hạt nhân công thái học ở chế độ **`ANTI_CRAM`** (tránh dồn việc sát hạn). Nếu vẫn còn task rơi hoặc tuần quá căng ($\rho_{\text{deadline}} > 0.92$), thử thêm `EDF Ergonomic`, `Overload Knapsack`, `Priority-First`, cộng lưới an toàn `First-Fit`, rồi `Polish` (`1` lượt, trần `0.18s`).
  * *Khi tuần quá tải thật ($\rho_{\text{deadline}} > 1.0$):* Tự động chuyển sang chế độ **Ba lô ưu tiên (`OVERLOAD_PACK` / `TIGHT_PACK`)**, tối đa hóa `priority / planned_slots` và đổi chỗ để đẩy việc điểm thấp ra ngoài, giữ lại việc điểm cao.
* **Ý nghĩa bảo vệ:** Chứng minh hạt nhân công thái học V3 giúp một thuật toán cổ điển mù sinh học cũng sạch `0` lỗi bỏ sót việc vô lý (`SUBOPT`), đồng thời là mốc đối chứng khi tắt biểu đồ năng lượng.

#### 3. `LST` — Dynamic Least Slack Time ([`greedy_lst.py`](../group03-smartschedule-baseline/src/solvers/greedy_lst.py))
* **Ý tưởng đời thường:** Thay vì chỉ nhìn hạn chót, thuật toán hỏi: *"Nếu ngay bây giờ làm việc này thì từ lúc xong đến hạn nộp còn dư bao nhiêu thời gian rảnh (*slack*)?"* Việc nào còn **ít thời gian dự phòng nhất** là việc dễ trễ hạn nhất $\rightarrow$ ưu tiên làm trước. Chữ **Dynamic (Động)** nghĩa là sau mỗi lần xếp xong 1 việc, lịch đầy thêm nên thời gian mở khóa thực tế thay đổi $\rightarrow$ thuật toán tính lại độ rảnh cho tất cả các việc còn lại rồi mới chọn tiếp.
* **Công thức & Cách hoạt động (`energy_aware=False` — Blind V3):**
  1. Ở mỗi bước, chỉ xét tập task `ready` (các việc đã xếp hết task cha `DAG`).
  2. Tính `est` (mốc bắt đầu sớm nhất có thể lúc này = `max(raw_earliest, max end_slot của các cha)`), rồi tính **độ rảnh động**:
     $$\text{dyn\_slack} = \text{eff\_deadline} - \text{est} - \text{planned\_slots}$$
  3. Chọn task có `(dyn_slack nhỏ nhất, -priority, eff_deadline, -descendant_count)` đặt vào khe tốt nhất theo `ANTI_CRAM`. Nếu có việc deadline bị rơi, gọi cứu hạn 2 lớp (`_rescue_unplaced_deadlines` + `_kempe_eject_rescue`), dự phòng `First-Fit`, rồi `Polish` (`1` lượt, trần `0.18s`).
* **Ý nghĩa bảo vệ:** Khắc phục tình trạng `LST` V0 cũ hay tự làm kẹt đường khi tuần căng (`TIGHT`/`OVERLOAD`).

#### 4. `SCORED_GREEDY` — Portfolio Tham Lam Công Thái Học + Điểm Khẩn Cấp Hàm Mũ ([`scored_greedy.py`](../group03-smartschedule-baseline/src/solvers/scored_greedy.py))
* **Ý tưởng đời thường:** Mô phỏng tâm lý con người theo **Thuyết Động Lực Thời Gian (*Temporal Motivation Theory*)**: khi hạn nộp còn rất xa (ví dụ `7 ngày` nữa), ta thấy bình thường; nhưng càng sát hạn cuối (`24h` cuối), độ khẩn cấp vọt lên theo **đường cong hàm mũ**, nhân với tầm quan trọng `priority`. Kết hợp với việc biết giờ nào đầu óc tỉnh táo (`energy_aware=True`), đây là **thuật toán mặc định của sản phẩm**.
* **Cách hoạt động chi tiết (trần ngân sách `0.42s`):**
  1. **Tính điểm khẩn cấp hàm mũ (`compute_task_score`):**
     $$\text{Urgency}(t) = \begin{cases} 1.50 + \min(0.50, |\text{slack\_hours}| \times 0.01) & \text{nếu } \text{slack\_hours} \le 0 \\ \exp\left(-\frac{\text{slack\_hours}}{24.0}\right) & \text{nếu } \text{slack\_hours} > 0 \end{cases}$$
     (Thói quen không deadline dùng mức nền `0.20`), sau đó nhân với `priority` (`1..5`).
  2. **Danh mục đa chiến lược (`Portfolio`):**
     * *Tải thường ($\rho_{\text{deadline}} \le 1.0$):* Thử tối đa 3 thứ tự bổ trợ nhau: **(1) `EDF Ergonomic`**, **(2) `Heavy Peak First`** (xếp các việc `load=3` chiếm trước khung giờ vàng `Peak`), **(3) `DAG Slack Urgency [ANTI_CRAM]`**. Nếu chưa sạch lỗi/cảnh báo hoặc tuần căng ($\rho > 0.85$ / `0.92`), bổ sung thêm ứng viên `WSPT` và `Overload Knapsack`. Luôn chọn nghiệm tốt nhất theo thước đo từ điển `evaluate_state_lex_key`.
     * *Quá tải ($\rho_{\text{deadline}} > 1.0$):* Chạy bộ `OVERLOAD_PACK` để giữ tối đa điểm `priority`.
  3. **Bảo hiểm khả thi & Tinh chỉnh (`Polish`):** Kích hoạt lưới sàn `First-Fit` nếu vẫn lỡ rơi task dù $\rho \le 1.05$, sau đó chạy `Polish` tối đa `3` lượt (trong trần `0.42s`) dịch/đổi chỗ các block để tuần đều tải và giữ đệm chống trễ giờ.

#### 5. `BACKTRACK` — Live-State Ergonomic Branch-and-Bound ([`backtracking.py`](../group03-smartschedule-baseline/src/solvers/backtracking.py))
* **Ý tưởng đời thường:** Thuật toán tham lam xếp một mạch không nhìn lại, còn **Nhánh-Cận (*Branch-and-Bound*)** hoạt động như đánh cờ: đặt thử việc A vào khe 1, đi tiếp đến B, C; nếu thấy nhánh này chắc chắn tệ hơn lịch tốt nhất đang giữ thì **cắt bỏ cả nhánh (quay lui)** để thử khe 2 cho A. Điểm mới ở V3 là thuật toán theo dõi trực tiếp sức khỏe/nhịp sinh học trên **`ScheduleState` sống**, chứ không chạy mù như DFS cũ.
* **Cách hoạt động (`budget_sec = 0.52s`, `BACKTRACK_MAX_NODES = 3000`, `energy_aware=True`):**
  1. **Khởi tạo làm cận (*Warm-Start*):** Mượn danh mục của `SCORED_GREEDY` dựng sẵn 1 lịch tốt (`incumbent`) làm chuẩn so sánh ngay từ giây `0`.
  2. **Tìm kiếm có chọn lọc trên `7 ngày`:** Rút gọn phạm vi tìm kiếm vào tối đa `16` task đơn block chưa bị pin (`1 <= len(search_tids) <= 16`, `horizon <= 700`). Ở mỗi nút DFS, chỉ lấy tối đa `4` khe điểm cao nhất đại diện theo từng khung `(ngày, buổi 4h)` (`_top_k_single_candidates`) để không bùng nổ tổ hợp.
  3. **3 điều kiện cắt tỉa nhánh xấu (*Pruning*):** Cắt ngay nếu nhánh mới làm rơi deadline khi lịch chuẩn đã đủ 100%; nếu tổng điểm ưu tiên bị rơi vượt lịch chuẩn; hoặc nếu khe đặt gây cờ vi phạm sức khỏe nặng (`flags >= 35`) trong khi lịch chuẩn đang sạch lỗi đỏ.
  4. **Hậu xử lý:** Chạy `Polish` (`2` lượt) tinh chỉnh thêm.

#### 6. `HYBRID_ALNS` — Tìm Kiếm Lân Cận Lớn Thích Ứng + Regret-2 ([`hybrid_alns.py`](../group03-smartschedule-baseline/src/solvers/hybrid_alns.py))
* **Ý tưởng đời thường:** Khi đã xếp xong cả tuần mà vẫn còn chỗ gồ ghề (ví dụ Thứ Ba có 3 ca nặng làm sinh viên kiệt sức, hoặc có chỗ bị chèn sai nhịp), việc dời từng 1 block đơn lẻ dễ bị "kẹt cục bộ". **ALNS (*Adaptive Large Neighborhood Search*)** giải quyết bằng cách: **cố tình nhổ bật 2–6 việc thuộc vùng đang xấu nhất ra khỏi lịch (*Ruin* — Phá hủy)** rồi **xếp lại nhóm đó theo chiến lược "Hối tiếc bậc 2" (*Repair Regret-2*)**.
  * *Thế nào là `Regret-2`?* Giả sử có 2 việc chưa xếp: **Việc X** có chỗ 1 cực tốt và chỗ 2 cực tệ (nếu mất chỗ 1 là thảm họa $\rightarrow$ *độ hối tiếc = chênh lệch (chỗ 2 - chỗ 1) rất lớn*); còn **Việc Y** đặt đâu trong 5 chỗ cũng ổn (*độ hối tiếc nhỏ*). `Regret-2` ưu tiên đặt **Việc X** trước để không bị Việc Y cướp mất khe độc nhất!
* **Cách hoạt động 3 giai đoạn (`total_budget_sec = 0.65s`, `energy_aware=True`):**
  1. **Stage 1 (`Portfolio` 4 chiến lược):** Chạy `EDF Ergonomic`, `Heavy Peak First`, `DAG Slack`, `WSPT` (hoặc `OVERLOAD_PACK` khi quá tải) + sàn `First-Fit` để lấy nền tốt nhất.
  2. **Stage 2 (`run_alns_deterministic` — Tối đa `80` vòng cho `7 ngày`, `40` vòng cho `14 ngày`, PRNG cố định `seed=20261120` để 100% tái lập cùng mã băm `SHA-256`):**
     * **Quay Roulette thích ứng chọn 1 trong 5 cách Phá hủy (*Ruin*):** (1) *Worst-Pillar* (nhổ đúng thủ phạm gây thẻ đỏ/vàng); (2) *Day-Congestion* (nhổ việc ở ngày đông nhất để san tải); (3) *Shaw-Related* (nhổ cụm việc gần giờ và cùng môn); (4) *Dependency-Cluster* (nhổ nguyên cụm cha–con `DAG`); (5) *Random + Unplaced Injection* (nhổ ngẫu nhiên kèm nạp việc chưa xếp được).
     * **Chọn 1 trong 2 cách Tái tạo (*Repair*, luôn giữ đúng thứ tự `DAG`):** `Regret-2 Insertion` hoặc `Critical Ergonomic Greedy`.
     * **Dừng sớm thông minh:** Dừng ngay lập tức nếu lịch đạt mức hoàn hảo (`0 SUBOPT, 0 CRIT, 0 WARN, 100% Shock25, 100% APk, TStd <= 90p`).
  3. **Stage 3 (`Polish` 3 lượt):** Rà dịch 1 block / hoán đổi 2 block để tối ưu nốt độ cân bằng tuần.

#### 7. `LocalRepairEngine` — Động Cơ Sửa Lịch Cục Bộ Khi Có Sự Cố & Lố Giờ ([`local_repair.py`](../group03-smartschedule-baseline/src/solvers/local_repair.py))
* **Ý tưởng đời thường:** Thứ Hai đang chạy lịch ngon lành thì Thứ Ba đột ngột phát sinh họp nhóm 2 tiếng (`T04`), hoặc bạn làm một bài tập lố thêm 45 phút (`T05`). Nếu xóa sạch xếp lại toàn bộ tuần (*Full Rebuild*), người học sẽ bị sốc vì mọi kế hoạch cũ đảo lộn hết. `LocalRepairEngine` đóng vai "thợ sửa đồng hồ": **chỉ tháo đúng chỗ đụng sự cố rồi lắp vá khéo nhất có thể**, giữ nguyên phần lịch không liên quan (hướng tới độ ổn định lịch $\ge 90\%$).
* **3 chế độ sửa:** `LOCAL_INSERTION` (chỉ nhổ các block đè lên sự cố + bảo toàn `PINNED`/`DONE` + mở dần các task điểm thấp phía sau nếu thiếu chỗ và cập nhật dây chuyền `DAG`), `RIPPLE_SHIFT` (đẩy dây chuyền các block phía sau xuống dưới), và `FULL_REBUILD` (xếp lại toàn bộ để làm mốc đối chứng).

---

## Phần III. Tại Sao Thuật Toán V3 Né Được Thẻ Đỏ / Thẻ Vàng? (Hạt Nhân Công Thái Học)

Trái tim chung của các thuật toán V3 nằm ở hàm chấm điểm khe đặt `score_candidate_unit` trong [`ergonomic_engine.py`](../group03-smartschedule-baseline/src/solvers/ergonomic_engine.py) và hằng số trong [`config.py`](../group03-smartschedule-baseline/src/config.py). Mỗi khi cân nhắc đặt 1 block vào vị trí `[s, e)`, hàm trả về cặp `(mức_vi_phạm, chi_phí)` để thuật toán tự tránh các bẫy sức khỏe ngay lúc đang xây lịch:
* **Khớp nhịp sinh học & Đặt cọc giờ vàng (`energy_aware=True`):** Đặt việc nặng `load=3` vào giờ mệt `energy=1` (khi lưới còn khe tốt) bị cộng phạt cứng `crit_pen += 50`; ngược lại đặt vào giờ vàng `Peak` được thưởng điểm lớn (`-20.0 * avg_e - 24.0 * peak_ratio`). Thậm chí, nếu đặt việc nhẹ `load=1` vào giờ vàng khiến việc nặng còn lại có nguy cơ hết chỗ `Peak` (*Peak reservation*), thuật toán cũng phạt việc nhẹ để nhường chỗ.
* **Ép nghỉ giải lao & Đệm sau lớp dài:** Không chừa `15p` nghỉ sau ca nặng `load=3` bị phạt cứng `crit_pen += 60`; đặt `load=3` ngay sát sau ca lớp dài `>= 90p` (`>= 6` slots) bị phạt vàng `warn_pen += 12`.
* **Chặn quá tải theo ngày & Học thông mạch:** Vượt `ERGONOMIC_DAILY_HEAVY_CAP = 2` ca nặng/ngày $\rightarrow$ `crit_pen += 55`; tổng `lớp + tự học` vượt `600p` (`40` slots) $\rightarrow$ `crit_pen += 45 + 4 * vượt`, vượt `540p` (`36` slots) $\rightarrow$ `warn_pen += 8 + vượt`; học nối dài liên tiếp (`load>=2`) vượt `120p` / `180p`, xếp 2 ca `load=3` sát nhau (`< 30p`), hoặc kẹp `load>=2` vào 2 đầu bữa ăn `MEAL` đều bị cộng phạt.
* **Gom môn & Đệm chống sốc:** Thưởng xếp nối tiếp các block cùng môn (`CATEGORY_BATCH_BONUS = 0.35`), phạt nhảy môn liên tục (`CONTEXT_SWITCH_PENALTY = 0.25` — giảm dư lượng chú ý), và cố tình giữ đuôi trống `+25%` (`_shock25_extra_slots`) ngay sau các block có hạn chót.
* **Cứu hạn 2 lớp (`_rescue_unplaced_deadlines` & `_kempe_eject_rescue`):** Nếu quy tắc công thái học quá khắt khe làm rơi 1 task có deadline, thuật toán thử mọi phương án tách mảnh hợp lệ rồi dùng **hoán đổi Kempe**: tạm nhổ 1–2 task không hạn (hoặc hạn xa hơn) đang chắn giữa đường để chèn task sắp trễ hạn vào trước, sau đó tìm chỗ khác nhét lại task vừa nhổ.

---

## Phần IV. Trình Chấm `Testing_System v2.1` & Định Nghĩa Lại Các Tiêu Chí Chấm Điểm

> **Vì sao trình chấm KHÔNG cộng điểm về thang 100?** *(Bẫy Tuyến Tính Hóa — Schaerf §5.1)*  
> Nếu cộng trọng số về 100 điểm, một cái lịch xếp đúng giờ vàng 100% và chạy nhanh 10ms vẫn có thể được `85/100` điểm dù nó nhồi **4 ca học nặng trong 1 ngày không nghỉ phút nào** — tức điểm tốt của tiêu chí này che mất lỗi chí mạng ở tiêu chí khác!  
> Thay vào đó, [`ScheduleEvaluator.evaluate`](../Testing_System/evaluator/schedule_evaluator.py#L51-L135) luôn chạy trên bản sao độc lập (**bắt buộc dùng `raw_tasks` chưa qua buffer** để mô phỏng sốc `+25%` trung thực, không nhân buffer 2 lần) và chấm theo **3 Tầng tách bạch**.

### 1. Tầng 0 — Hai Cổng Chặn Bắt Buộc (`gates.py`)

* **Cổng `G1` — Luật Cứng & Toàn Vẹn Ghim (`g1_total_violations == 0` mới hợp lệ):**
  1. `H1`: Không đè lên lịch cố định `OCCUPIED`.
  2. `H2`: Không đè lên giờ ngủ `SLEEP`.
  3. `H3`: Không xếp 2 block tự học chồng lên cùng 1 slot 15p.
  4. `H4`: Không xong sau `deadline_slot` và không tràn ra khỏi `[0, horizon_slots)`.
  5. `H5`: Tôn trọng chuỗi phụ thuộc `depends_on` (cha xong trước khi con bắt đầu; cha rớt thì con không được xếp).
  6. `start_after`: Không bắt đầu trước mốc mở khóa (trừ block `DONE`/`PINNED`).
  7. `now_slot`: Không xếp lùi về quá khứ trước mốc hiện tại (trừ `DONE`/`PINNED`).
  8. Tách mảnh đúng luật: Task `is_splittable=False` không được cắt; các `chunk` phải xếp tăng dần đúng thứ tự `chunk_index` và có độ dài nằm trong `[min_chunk_min, max_chunk_min]`.
  9. Đủ thời lượng: Tổng phút các mảnh đã xếp bằng đúng `planned_duration_min` (sau buffer).
  10. Bảo toàn `PINNED`: Mọi block người dùng tự ghim phải nằm nguyên đúng `(task_id, start_slot, end_slot)`.
* **Cổng `G2` — Xác Định Độ Căng Đầu Vào ($\rho$):** Tính $\rho_{\text{total}}, \rho_{\text{deadline}}$ (đều trừ `PINNED`) và kiểm tra sức chứa theo từng mốc deadline để kết luận `is_structurally_overloaded` ($\rho_{\text{total}} > 1$ hoặc $\rho_{\text{deadline}} > 1$ hoặc thiếu chỗ cục bộ trước một hạn). **Mục đích:** Phân biệt rạch ròi rơi bài là do **đề quá tải thật (`OVERLOAD_TRIAGE`)** hay do **thuật toán dở (`SUBOPTIMAL_ALGORITHM_FAILURE`)**.

---

### 2. Tầng 1 — Định Nghĩa Lại Cổng `#0` & 10 Tiêu Chí Chấm Điểm Trên 4 Trụ Cột (`v2.1`)

*(Ghi chú ký hiệu viết tắt trong báo cáo benchmark để cả nhóm đọc bảng số không bị bỡ ngỡ: **`CRITICAL`** = Thẻ đỏ, **`WARNING`** = Thẻ vàng.)*

| Mã tiêu chí (Tên gọi / Ký hiệu bảng) | Ý nghĩa đời thường & Định nghĩa đo lường chuẩn | Ngưỡng Thẻ đỏ (`CRITICAL`) | Ngưỡng Thẻ vàng (`WARNING`) | Cơ sở khoa học & Tác dụng với sinh viên |
| :--- | :--- | :--- | :--- | :--- |
| **Cổng `#0`: `HARD-RULE` & `HARD-SLA`** (`G1`, `ms`) | Lịch có hợp lệ tuyệt đối không và thuật toán chạy mất bao lâu (`execution_time_ms`). | `g1_total_violations >= 1` $\rightarrow$ **`INVALID`** | `exec_ms > 1000ms` | Lịch sai luật cứng thì vô dụng; chạy quá `1s` gây giật lag trên web. |
| **#1 `QUALITY-TIER`** (`Verdict`) | Nhãn phân loại chất lượng độc lập của riêng lịch này (5 mức). | `SUBOPT`, `INVALID` | `LOW` | Dùng tầng chất lượng làm bộ lọc cao nhất khi so sánh nhiều thuật toán. |
| **#2 `DEADLINE-VAL`** (`P1.1%`) | `%` tổng điểm `priority` của các bài có deadline đã kịp xếp xong đúng hạn. | Rơi $\ge 1$ bài có hạn khi `G2` xác nhận đề đủ chỗ ($\rho \le 1$) | *(Chuyển đo triage `OVERLOAD` nếu đề quá tải thật)* | Chặn trò "ăn gian % số lượng": làm nhiều việc điểm `1` dễ để đạt `90%` nhưng bỏ rơi đồ án điểm `5`. |
| **#3 `SHOCK-SAFE`** (`P4.1`, `Shk25%`) | **Bài kiểm tra "trễ giờ bất ngờ":** Giả sử *mỗi bài làm bị lố thêm `+25%` thời lượng* so với giờ gốc (`raw duration`) tính từ `b.start_slot` (`[b.start_slot, eff_end)`), hỏi còn giữ được `% priority` bao nhiêu không đụng `SLEEP`/`OCCUPIED`/block sau? | `shock25_pct < 70%` | `70% <= shock25_pct < 85%` *(nếu đầu vào cố tình tắt buffer `0%` mà lịch vẫn `>= 85%` chỉ báo **`INFO`**, không phạt)* | Chống hiệu ứng domino vỡ dây chuyền cả buổi khi một bài bị lố giờ. Không phạt thuật toán vì người dùng tự tắt buffer. |
| **#4 `BREAK-SAFE`** (`P2.2`: `Rec%`, `Stk`, `PCl`) | Kiểm tra nhịp nghỉ chống kiệt sức gồm 3 chỉ số: **(a) `Rec%`:** `%` ca nặng `load=3` có ít nhất `15p` nghỉ (`>= 1` slot không phải học/lớp) ngay sau khi xong; **(b) `Stk` (Streak):** độ dài chuỗi học $\ge 2$ block `load>=2` liền tù tì không nghỉ (phút); **(c) `PCl` (Post-Class):** số lần nhồi `load=3` ngay sát sau ca lớp dài $\ge 90p$. | `Rec% < 100%` (ở Crunch Tier 0), **HOẶC** `Stk > 180p`, **HOẶC** `PCl >= 2` | `Rec% < 100%` (ở Crunch Tier 1), **HOẶC** `120p < Stk <= 180p`, **HOẶC** `PCl == 1` | Theo Albulescu et al. (2022) (nghỉ `<=10p` không hồi phục bằng `>10p`) & chu kỳ tập trung 90p Kleitman. |
| **#5 `BIO-SYNC`** (`P2.1`: `OffP`, `APk%`) | Kiểm tra khớp nhịp sinh học cho **mọi kiểu người**: **(a) `OffP`:** số ca `load=3` bị ném vào giờ mệt `energy=1` dù lưới vẫn còn chỗ khỏe `avg_energy >= 2.0`; **(b) `APk%` (Achievable Peak):** `%` thời lượng `load=3` vào đúng giờ vàng `energy=3` *chỉ tính trên những bài thực sự có thể xếp vào giờ vàng* (loại trừ trường hợp cả buổi sáng kín lịch học trường). | `OffP >= 1` **HOẶC** `APk% < 25%` | `25% <= APk% < 50%` | Dựa trên Synchrony Effect (May & Hasher 1998): bảo vệ cả Chim sớm lẫn Cú đêm mà không phạt oan học sinh THPT kín tiết sáng. |
| **#6 `NO-CRAM`** (`P1.2`, `<10h%`) | `%` thời lượng các việc có quỹ thời gian rộng (`>10h`) nhưng lại bị dồn vô lý vào `<10h` sát hạn *(được miễn nếu dời lên trước là do đang chờ giờ vàng `Peak` hoặc chờ cha `DAG`)*. Kèm `heavy_onset_delay_pct` (tỷ lệ bắt đầu muộn của ca nặng). | `unjustified_last_10h > 50%` | `> 25%`, **HOẶC** `heavy_onset_delay > 60%` | Dựa trên Svartdal et al. (2018): ngăn thói quen "nước đến chân mới nhảy", nhưng phân biệt được sự trì hoãn vô lý với chờ có chiến lược. |
| **#7 `DAILY-CAP`** (`P3.2`: `MxD`, `>2/d`, `Adj`, `MealL2`) | Giới hạn sức chịu đựng trong 1 ngày: **(a)** Số ngày có `> 2` block `load=3`; **(b) `MxD`:** tổng phút **`lớp trên trường + tự học`** cao nhất trong 1 ngày; **(c)** 2 ca `load=3` đứng sát nhau (`<= 15p` trống) & kẹp `load>=2` vào sát 2 đầu bữa ăn `MEAL`. | `heavy>2_days >= 1` **HOẶC** `MxD > 600p` (`10h`) | `adj_heavy >= 1` **HOẶC** `meal_l2 >= 1` **HOẶC** `540p < MxD <= 600p` (`9h`) | Chặn ngày học 12–13 tiếng gây burnout (tính cả giờ ngồi lớp); giữ thứ tự phạt Corne (trần ca nặng > liên tiếp > kẹp bữa ăn). |
| **#8 `FOCUS-FLOW`** (`P3.2 Ctx`) | **`Ctx` (*Context Switches*):** Số lần chuyển đổi qua lại giữa 2 môn/nhóm việc (`category`) khác nhau trong cùng ngày khi khoảng cách giữa chúng `<= 30p` (`<= 2` slots). | *(Không gắn CRITICAL)* | `Ctx >= max(4, study_days)` *(tăng tỷ lệ thuận nếu lịch dài 14 ngày)* | Giảm *Attention Residue* — hiện tượng não vẫn còn "vương" môn cũ khi nhảy liên tục giữa nhiều môn khác nhau (Leroy, 2009). |
| **#9 `USER-PREF`** (`P1.1/P2.1`: `Hab%`, `Prf%`) | Chỉ chấm khi tuần không quá căng ($\rho_{\text{total}} \le 0.85$): `Hab%` (`%` thói quen giữ được) và `Prf%` (`%` việc khớp đúng buổi ưa thích). | `Hab% < 50%` *(khi $\rho \le 0.85$)* | `Hab% < 80%` **HOẶC** `Prf% < 50%` *(khi $\rho \le 0.85$)* | Ngăn thuật toán "lười" bằng cách xóa hết thói quen cá nhân để dọn đẹp lịch, nhưng vẫn nhường chỗ cho deadline thi cử khi tuần quá tải. |
| **#10 `PACE-BALANCE`** (`P2.3 + P3.1`: `SJL`, `TStd`) | **(a) `SJL` (*Social Jetlag* — Smarr & Schirmer 2018):** Độ lệch giờ trung vị của thời điểm tự học giữa ngày đi học (có lớp) và ngày nghỉ (không lớp); miễn phạt (`sjl_neutral_unpaired=True`) khi sinh viên làm xong hết bài sớm và nghỉ cuối tuần. **(b) `TStd`:** Độ lệch chuẩn **tổng tải ngày (`lớp + tự học`)** trên $\ge 3$ ngày hoạt động. | *(Không gắn CRITICAL)* | Lệch sớm `> 60p` hoặc lệch muộn `> 180p`; **HOẶC** `TStd > max(180p, base_class_std + 45p)` | Giữ đồng hồ sinh học ổn định giữa ngày thường – cuối tuần và san đều sức học theo tuần có tính đến độ lệch sẵn có của thời khóa biểu trường. |
| **`REPAIR-STAB`** (`P4.2` — Regime 6) | Chỉ dùng khi sửa lịch có sự cố/lố giờ: đo sai khác $D(\pi_0, \pi_1)$, tỷ lệ giữ nguyên block gần nhất `Eq 1st`, tỷ lệ giữ nguyên toàn tuần `Orig%`, tỷ lệ xáo trộn `Diff%`, độ dịch trung bình $\Delta t$, số đảo thứ tự. | *(Kiểm chứng bất biến Regime 6: `LOCAL_INSERTION` phải ổn định hơn `FULL_REBUILD`)* | — | Bảo đảm khi phát sinh việc đột xuất, kế hoạch tuần không bị xáo trộn tung tóe gây hoang mang. |

---

### 3. Tầng 2 — Hai Cơ Chế Chấm & Xếp Hạng Độc Lập (`verdict_and_icee.py`)

#### Cơ chế A: Phán quyết Đậu / Rớt Độc Lập (`Verdict` — 5 Nhãn) + Chẩn đoán `ICEE`
Mỗi thuật toán được chấm **độc lập trên chính lịch của nó** theo cây quyết định ([`verdict_and_icee.py#L507-L535`](../Testing_System/evaluator/verdict_and_icee.py#L507-L535)):
1. `g1_total_violations > 0` $\longrightarrow$ **`INVALID`** *(Loại ngay — sai luật cứng, lịch không thể dùng ngoài đời)*.
2. `unplaced_deadline_count > 0` và `is_structurally_overloaded` $\longrightarrow$ **`OVERLOAD_TRIAGE`** *(Đề quá tải thật $\rho > 1$ — đánh giá khả năng giữ lại việc `priority` cao nhất)*.
3. `unplaced_deadline_count > 0` và không quá tải $\longrightarrow$ **`SUBOPTIMAL_ALGORITHM_FAILURE`** (`SUBOPT` — *Thuật toán yếu vì tuần còn chỗ mà lại làm rơi deadline)*.
4. `len(critical_breaches) >= 1` **HOẶC** `len(moderate_warnings) >= 2` $\longrightarrow$ **`FEASIBLE_BUT_LOW_PRODUCTIVITY`** (`LOW` — *Đủ hạn nhưng có thẻ đỏ hoặc quá 1 thẻ vàng gây mệt/mỏng đệm)*.
5. Ngược lại (`0 CRITICAL` và $\le 1$ `WARNING`) $\longrightarrow$ **`HIGH_PRODUCTIVITY`** (**Đạt chuẩn vàng `AC` thật sự**).

*Song song đó*, mọi lỗi tìm thấy được chấm độ nghiêm trọng `impact_rank` và lọc **tối đa Top-5 cảnh báo `ICEE`** (*Gombolay Conjecture 1* — tránh làm người dùng choáng ngợp vì quá nhiều cảnh báo vụn) kèm nguyên nhân và gợi ý sửa đích danh.

#### Cơ chế B: Xếp Hạng Nhiều Thuật Toán Theo Từ Điển Có Bậc Dung Sai (`rank_cross_solver_reports`)
Để tránh nghịch lý so sánh từng phút lẻ làm tiêu chí phụ đè tiêu chí chính (ví dụ trước đây hơn nhau `4.5 phút` `SJL` từng thắng sai trên `Regime 3`), [`rank_cross_solver_reports`](../Testing_System/evaluator/verdict_and_icee.py#L538-L630) xếp hạng giống **bảng tổng sắp huy chương Olympic** kết hợp **xô làm tròn (*epsilon-bucketed*)**:

```text
Cổng #0 : (g1_total_violations ↑, exec_ms > 1000ms: False thắng)
   ↓ hòa
  #1    : QUALITY-TIER    -> Verdict (HIGH:0 < LOW:1 < OVLD:2 < SUBOPT:3 < INVALID:4)
  #2    : DEADLINE-VAL    -> -deadline_value_rate_pct
  #3    : SHOCK-SAFE      -> -bucket_5pct(Shock@+25%)              [bậc 5%]
  #4    : BREAK-SAFE      -> (-bucket_5pct(Rec%), excess_30m(Stk>90p), PCl)
  #5    : BIO-SYNC        -> (OffP ↑, -bucket_10pct(APk%))        [bậc 10%]
  #6    : NO-CRAM         -> bucket_5pct(unjustified_<10h%)       [bậc 5%]
  #7    : DAILY-CAP       -> (heavy>2_days, excess_30m(MxD>540p), adj_heavy, meal_L2)
  #8    : FOCUS-FLOW      -> focus_context_switches ↑
  #9    : USER-PREF       -> (-bucket_10pct(Hab%), -bucket_10pct(Prf%))
 #10    : PACE-BALANCE    -> (bucket_30m(sjl_eff), bucket_30m(TStd))
```
*(Ghi chú: Khi `sjl_neutral_unpaired=True`, `sjl_eff` được gán giá trị trung tính `90.0` phút để khóa kẽ hở `SJL=None -> 0.0`.)*

---

## Phần V. Bộ Câu Hỏi Phản Biện Kỹ Thuật (Chuẩn Bị Trả Lời Giảng Viên)

1. **Hỏi: Vì sao hệ thống giữ lại `EDF`, `WSPT`, `LST` yếu hơn mà không thay tất cả bằng `SCORED_GREEDY` hoặc `HYBRID_ALNS`?**
   * *Trả lời:* Theo **Quyết định `Q10`**, `EDF` được giữ làm mốc đối chứng *Baseline V0 Energy-Blind*, còn `WSPT` và `LST` là 2 thuật toán cổ điển đã nâng cấp công thái học nhưng khóa `energy_aware=False` để thực hiện **Thí nghiệm Đối chứng có kiểm soát (*Controlled Ablation* — `T09` & `Regimes`)**, chứng minh định lượng lợi ích riêng của *Khớp nhịp sinh học* và *ALNS + Regret-2*. Trong app người dùng thật, `SCORED_GREEDY` chạy mặc định (`~263–442ms`) và `HYBRID_ALNS` phục vụ chế độ tối ưu sâu (`~539–626ms`).

2. **Hỏi: Tại sao trình chấm `Testing_System` không cộng tất cả tiêu chí về thang điểm 100 cho dễ nhìn?**
   * *Trả lời:* Để tránh **bẫy tuyến tính hóa (*Linear Scalarization Pitfall* — Schaerf §5.1)**: điểm cao ở nhịp sinh học hay tốc độ sẽ che lấp một lỗi chí mạng (ví dụ nhồi 4 ca `load=3`/ngày không nghỉ vẫn được 85/100). Hệ thống tách: **Verdict** kiểm soát sàn an toàn (`0 CRIT`, tối đa `1 WARN`) và **Rank** dùng **Thứ tự Từ Điển có bậc dung sai** như bảng huy chương.

3. **Hỏi: Nếu `HYBRID_ALNS` có bước chọn ngẫu nhiên (*Roulette wheel*), làm sao hệ thống vẫn đảm bảo 100% Tất định (`SHA-256` giống nhau tuyệt đối giữa các lần chạy)?**
   * *Trả lời:* `run_alns_deterministic` khởi tạo bộ sinh số giả ngẫu nhiên cục bộ `rng = random.Random(20261120)` tách riêng bên trong mỗi lần gọi `solve()`, sắp xếp mọi tập duyệt theo thứ tự topo `DAG` cố định, và giới hạn dừng chính bằng số vòng lặp `ALNS_MAX_ITERS` (wall-clock chỉ làm trần an toàn ngoài) — nên cùng một input luôn cho ra chính xác 1 mã băm `SHA-256`.

4. **Hỏi: Làm sao thuật toán xử lý khi tuần quá tải thật ($\rho > 1$) — có tự động cắt bớt giờ học của sinh viên không?**
   * *Trả lời:* Không tự cắt bớt thời lượng gốc (**Phương án A của `Q9`**, *Automation Level 4*). Khi $\rho > 1$, solver chuyển sang `OVERLOAD_PACK` (`Priority First` / `Overload Knapsack` / đổi chỗ ưu tiên) để giữ lại tối đa tổng điểm `priority` quan trọng nhất trong các khung hợp lệ, còn các task bị bỏ lại được trả về trong `unplaced_tasks` kèm gợi ý giải cứu để chính người dùng quyết định bỏ thói quen, rút ngắn giờ hay dời việc nào.

5. **Hỏi: Làm sao trình chấm phân biệt một task bị rơi là do thuật toán dở hay do đề quá tải? Và làm sao tránh thiên vị `EDF` khi sinh đề ngẫu nhiên?**
   * *Trả lời:* Cổng `G2` tính $\rho_{\text{total}}, \rho_{\text{deadline}}$ (trừ `PINNED` ở cả tử và mẫu) cùng kiểm tra sức chứa theo từng hạn: rơi việc khi $\rho \le 1$ bị gán **`SUBOPTIMAL_ALGORITHM_FAILURE`**, còn khi $\rho > 1$ là **`OVERLOAD_TRIAGE`**. Ở bộ sinh ngẫu nhiên `FuzzGenerator v2`, thay vì lọc đề bằng `EDF`, hệ thống dùng phương pháp ngược **Plant-a-Witness**: khắc trước một lời giải chứng từ $\pi^*$ trên lưới rảnh rồi mới suy ngược ra deadline, chuỗi `depends_on` và `PINNED` — chứng minh 100% đề giải được một cách độc lập hoàn toàn với mọi solver.

6. **Hỏi: Tại sao cần tách riêng `OffP` / `APk%` thay vì dùng thẳng tỷ lệ khớp `Peak%` thô?**
   * *Trả lời:* Nhiều học sinh THPT có lịch học chính khóa kín cả buổi sáng (`07:30–11:45`) nên buổi sáng không còn slot trống nào; dùng `Peak%` thô sẽ phạt oan ngay cả khi thuật toán đã xếp tối ưu nhất có thể. Vì vậy `v2.1` tính `APk%` chỉ trên các bài `load=3` *thực sự còn khe Peak khả dụng*, đồng thời dùng `OffP` bắt lỗi ngược nhịp 2 chiều cho mọi chronotype khi đặt `load=3` vào `energy=1` dù lưới vẫn còn chỗ khỏe `avg_energy >= 2.0`.

7. **Hỏi: Vì sao trong `Verdict` nhóm `SHOCK-SAFE` có khi đề tắt buffer (`0%`) nhưng thuật toán vẫn không bị phạt `WARNING`?**
   * *Trả lời:* Áp dụng **Nguyên lý Khả kiểm (*Controllability Principle*)**: việc bật hay tắt `buffer_mode` là tham số đầu vào của người dùng, không thuộc quyền sửa của solver. Nếu thuật toán biết cách chừa khoảng đệm tự nhiên trên lưới giúp lịch vẫn đạt `Shock@+25% >= 85%`, trình chấm chỉ ghi nhận mức `INFO` để nhắc người dùng cân nhắc bật buffer, không phạt `WARNING` làm rớt `Verdict` của thuật toán.

8. **Hỏi: Tại sao lại đánh đổi thời gian chạy từ ~`12–37ms` (nhóm heuristic đơn giản như `EDF` V0) lên ~`260–626ms` ở V3?**
   * *Trả lời:* Với bài toán web tương tác cá nhân, ngưỡng SLA phản hồi nhanh là **`<= 1000ms`**. Bản `EDF` V0 chạy TB `12.4–36.5ms` nhưng đạt **`0/120` Regimes & `0/50` Fuzz `HIGH_PRODUCTIVITY`**, còn `SCORED_GREEDY` bản cũ rớt hạn `10/18` ở nhóm Fuzz `TIGHT` và `16/20` ở `R2`; bản V3 tận dụng ngân sách `0.42–0.65s` để chạy Portfolio + Kempe Rescue + Polish/ALNS giúp xóa sạch `SUBOPT -> 0/220` và đạt **`25/25 (100%) LOOSE HIGH`** trên tập ẩn mà vẫn giữ đỉnh chạy thực tế `<= 774.8ms` (dưới trần `1000ms`).
