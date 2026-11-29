# SmartSchedule — Kế Hoạch Vibe Code 1 Mình (7 Lát Cắt Dọc Từ Đầu Đến Cuối)

> **Dành cho:** 1 người cầm trịch Vibe Code toàn bộ app cùng AI (`BE + FE + Test`).  
> **Chiến lược:** Không làm 1 phát cả cục to — chia thành **7 lát cắt dọc (Vertical Slices)** chạy thẳng từ Backend → Frontend → Test thật trên trình duyệt.

---

## 4 Nguyên Tắc Vibe Code 1 Mình (Để Không Bao Giờ Vỡ Code)

1. **Mỗi Slice = 1 phiên chat AI mới** (hoặc gõ `/compact` giữa các Slice) để AI không bị loãng ngữ cảnh.
2. **Xong 1 Slice → Chạy 3 lệnh test + Mở web bấm thử thật → `git commit` chốt checkpoint** rồi mới qua Slice tiếp.
3. **Nếu AI sửa 2 vòng vẫn kẹt bug:** Chạy `git checkout -- .` quay về checkpoint sạch vừa commit, rồi chia nhỏ Slice đó ra làm đôi.
4. **Luôn dán Khối 4 Luật Bất Biến (`INV-1..6`)** vào cuối mọi prompt.

---

## Bước 0: Chuẩn Bị Trước Khi Bắt Đầu (2 phút)

Mở PowerShell tại thư mục gốc repo và chạy các lệnh sau:

```powershell
# 1. Tách nhánh riêng để không đụng main cho tới khi chạy ngon
git checkout -b vibe/full-app

# 2. Kiểm tra nền hiện tại đang xanh sẵn
python -B tests/clean_runner.py --pass
python -B -m pytest -c environments/pyproject.toml v1.0-alpha-plan/Testing_System/tests -q

# 3. (Để AI đọc ảnh bài tập & nhận xét thông minh) Kiểm tra file environments/.env có GEMINI_API_KEY chưa
# Nếu chưa có: Copy-Item environments/.env.example environments/.env rồi dán key vào

# 4. Lệnh bật web để bấm thử sau mỗi Slice (http://127.0.0.1:8000)
python -B -m smartschedule.main --serve
```

---

## Khối 4 Luật Bất Biến (Copy Dán Vào Cuối MỌI Prompt)

```text
LUẬT BẮT BUỘC KHI CODE TRONG REPO NÀY:
1. Không sửa smartschedule/core/solvers/* và v1.0-alpha-plan/Testing_System/*.
2. Không xóa các DOM ID có sẵn trong smartschedule/ui/index.html.
3. Code nối thật Backend <-> Frontend và nối vào solver thật (không viết mock giả); thư viện nặng (Vision/PDF/NLP) phải lazy-import trong hàm (RAM < 350 KB).
4. Sau khi sửa xong, tự chạy xanh cả 3 lệnh sau rồi mới báo hoàn tất:
   - python -B tests/clean_runner.py --pass
   - python -B -m pytest -c environments/pyproject.toml v1.0-alpha-plan/Testing_System/tests -q
   - node --check smartschedule/ui/app.js
```

---

## 7 Lát Cắt Dọc (Vertical Slices) — Làm Theo Thứ Tự 1 → 7

### - [ ] Slice 1 — Chốt nền `v1.0-alpha` (Bản nộp an toàn 100%)
- **File chính liên quan:** `smartschedule/ui/js/onboarding.js`, `undo-history.js`, `chat-assistant.js`, `modals.js`, `render-list.js`, `state.js`, `api.js`, `app.js`, `index.html`, `smartschedule/nlp/free_context_engine.py`, `context_router.py`, `doc_attachment_parser.py`, `smartschedule/api/chat/thinking_stage.py`, `profile_habit_chat.py`, `smartschedule/core/cross_week_adapter.py`, `smartschedule/api/chat/disruption_chat.py`.
- **Prompt mẫu cho AI:**
  > Đọc `v1.0-alpha-plan/README_agents.md` và `v1.0-alpha-plan/Sprint_Tasks/M4_Verification_Notes.md`. Hoàn tất toàn bộ phần `v1.0-alpha` chưa merge lên nhánh hiện tại:
  > 1) Tạo `onboarding.js` (màn hình chào mừng 30s chọn Lịch trống tuần này vs Lịch mẫu) + mục chỉnh nhanh Giờ ngủ & Nhịp sinh học trong `#settingsPopover` + phím `Enter`/`Shift+Enter` (hỗ trợ Unikey `!e.isComposing`).
  > 2) Tạo `undo-history.js` (nút `↩ Hoàn tác` trên Toast) + lưu 30 tin chat qua `F5` + nút `📎` nhập `.ics/.pdf/.md/.txt` + xóa lẻ task/lịch cố định ở `modals.js` & `render-list.js` + hiển thị `Pattern -> Rule` & `DAG`.
  > 3) Thêm `free_context_engine.py` (phủ định `avoid_windows`, `prerequisite_hint`, lazy-load), `profile_habit_chat.py` (chat đổi giờ ngủ >= 6h, thói quen), và Mobile CSS (`shell/calendar/chat.css`).
  > 4) Sửa nốt các lỗi tồn đọng `B6`, `B7`, `U1–U6` ghi trong `M4_Verification_Notes.md`.
  > *(Dán Khối 4 Luật Bất Biến)*
- **Tự bấm thử trên web:** Mở `http://127.0.0.1:8000` → hiện Onboarding chọn lịch trống tuần này → nhắn chat thêm/xóa task → bấm `F5` vẫn còn chat → bấm `↩ Hoàn tác` trên Toast hoạt động.
- **Checkpoint:**
  ```powershell
  git add -A; git commit -m "feat: complete v1.0-alpha baseline and fix B6/B7/U1-U6"
  ```

---

### - [ ] Slice 2 — Lịch Quá Khứ vs Tương Lai + Thanh Bar `^` + Progress + Nhắc 30p/0p
- **File chính liên quan:** `smartschedule/ui/js/render-calendar.js`, `smartschedule/ui/js/notifications.js` *(mới)*, `smartschedule/ui/js/modals.js`, `smartschedule/ui/app.js`, `smartschedule/ui/index.html`, `smartschedule/ui/css/features-v2.css` *(mới)*, `smartschedule/api/app.py`.
- **Prompt mẫu cho AI:**
  > Nâng cấp trải nghiệm thực thi và phân tách lịch quá khứ/tương lai:
  > 1) Ở phần **quá khứ** trên lịch: các task đã xác nhận Hoàn thành (Finish) phải tự ẩn/xóa khỏi lưới quá khứ cho sạch (nhưng vẫn giữ bản ghi trong DB `completion_logs` để thống kê).
  > 2) Task quá khứ **chưa xác nhận** hiển thị với **highlight** nổi bật; bấm vào cell đó hiện 2 nút **Hoàn thành** (ẩn cell, cộng thống kê) và **Chưa hoàn thành** (chọn nhanh xếp lại 100% hoặc số phút còn lại qua API `POST /api/tasks/reschedule-incomplete` để tự xếp bù vào lịch hiện tại/tương lai).
  > 3) Thêm **thanh bar ẩn ở góc dưới trái** ghi số lượng task quá khứ chưa xác nhận; bấm **`^`** bung danh sách (tên task, thời lượng, thời điểm cũ) kèm nút Hoàn thành / Chưa hoàn thành trực tiếp.
  > 4) Thêm **thanh Progress ngày và tuần**; khi bấm Finish task thì cập nhật thanh Progress ngay và modify lại lịch.
  > 5) Tạo `notifications.js` kiểm tra lịch mỗi 30 giây: nhắc user **30 phút trước** khi task start và nhắc lại **đúng giờ start** (Browser Web Notification + Toast nổi, không báo lặp khi reload).
  > *(Dán Khối 4 Luật Bất Biến)*
- **Tự bấm thử trên web:** Đặt `now` ở giữa tuần → các task quá khứ đã xong biến mất, task chưa xác nhận sáng lên & hiện số ở bar `^` góc dưới trái → bấm `^` chọn Chưa hoàn thành thấy task tự xếp sang ngày tới; bấm Finish thấy thanh Progress tăng %.
- **Checkpoint:**
  ```powershell
  git add -A; git commit -m "feat: past-future calendar cleanup, unconfirmed bar, progress and reminders"
  ```

---

### - [ ] Slice 3 — Tab Thống Kê Task (`render-stats.js`)
- **File chính liên quan:** `smartschedule/ui/js/render-stats.js` *(mới)*, `smartschedule/ui/index.html`, `smartschedule/ui/app.js`, `smartschedule/ui/css/features-v2.css`, `smartschedule/api/app.py`.
- **Prompt mẫu cho AI:**
  > Tạo một tab/view **Thống kê** (`render-stats.js`) trên thanh điều hướng bên trái lấy dữ liệu thật từ `/api/tasks/completions` và state hiện tại:
  > - Hiển thị 3 thẻ KPI: số task **Đã hoàn thành**, **Chưa hoàn thành / Trễ**, **Tỉ lệ làm kịp hạn (%)** và so sánh tổng giờ dự kiến vs thực tế.
  > - Hiển thị danh sách chi tiết phân nhóm Đã hoàn thành / Chưa hoàn thành (lọc theo tuần/môn học).
  > *(Dán Khối 4 Luật Bất Biến)*
- **Tự bấm thử trên web:** Bấm vào tab **Thống kê** trên thanh trái → kiểm tra số task hoàn thành, chưa hoàn thành và % kịp hạn khớp với lịch đang test.
- **Checkpoint:**
  ```powershell
  git add -A; git commit -m "feat: add task statistics dashboard tab"
  ```

---

### - [ ] Slice 4 — Chatbot File/Ảnh → So Sánh 3 Options Mini-Calendar + Lý Do
- **File chính liên quan:** `smartschedule/nlp/image_attachment_parser.py` *(mới)*, `smartschedule/core/option_generator.py` *(mới)*, `smartschedule/nlp/reason_explainer.py` *(mới)*, `smartschedule/api/app.py`, `smartschedule/api/chat/handlers.py`, `smartschedule/ui/js/options-compare.js` *(mới)*, `smartschedule/ui/js/chat-assistant.js`, `smartschedule/ui/css/features-v2.css`.
- **Prompt mẫu cho AI:**
  > Xây dựng luồng Chatbot nhận file/ảnh bài tập và trả về 3 phương án lịch để so sánh:
  > 1) Backend: Tạo `image_attachment_parser.py` đọc ảnh bài tập (`.png/.jpg/.webp`) bằng Gemini Vision (lazy-import trong hàm, báo rõ nếu thiếu `GEMINI_API_KEY`); ghép cùng `doc_attachment_parser.py` cho `.pdf/.md/.txt`. Tạo `option_generator.py` + `POST /api/plan/options` chạy solver hiện có theo 3 chiến lược: **Option 1 (Cân bằng & Nhịp sinh học)**, **Option 2 (Xong sớm trước Deadline)**, **Option 3 (Gom khối tập trung)**; tạo `reason_explainer.py` viết lý do/ưu nhược điểm tiếng Việt dưới mỗi Option.
  > 2) Frontend: Mở rộng nút `📎` trong `chat-assistant.js` nhận thêm ảnh; khi nhận kết quả, tạo `options-compare.js` hiển thị **3 cửa sổ lịch mini cạnh nhau** (tô xanh nổi bật các cell sắp thêm mới, làm nhạt các cell cũ), hiển thị lý do bên dưới mỗi lịch, kèm nút **Chọn Option 1/2/3** (áp dụng ngay vào lịch) và nút **Từ chối cả 3** (chuẩn bị cho Tab 2).
  > *(Dán Khối 4 Luật Bất Biến)*
- **Tự bấm thử trên web:** Upload 1 ảnh/file bài tập + gõ yêu cầu của thầy → hiện 3 cửa sổ lịch mini cạnh nhau, cell mới tô xanh, cell cũ nhạt, bên dưới mỗi lịch có lý do → bấm Chọn 1 Option thấy lịch chính cập nhật.
- **Checkpoint:**
  ```powershell
  git add -A; git commit -m "feat: file/image chat upload and 3-option mini-calendar comparison"
  ```

---

### - [ ] Slice 5 — Reject 3 Options → Tab 2 Staging & Kéo Thả 2 Chiều
- **File chính liên quan:** `smartschedule/ui/js/calendar-staging.js` *(mới)*, `smartschedule/ui/js/render-calendar.js`, `smartschedule/ui/js/options-compare.js`, `smartschedule/ui/app.js`, `smartschedule/ui/css/features-v2.css`, `smartschedule/api/app.py`.
- **Prompt mẫu cho AI:**
  > Xây dựng luồng khi user Reject cả 3 Options:
  > 1) Khi bấm **Từ chối cả 3**, chuyển danh sách task vừa tách vào **Tab 2 (Tab nhỏ bên cạnh: Task / Thời lượng / Hạn chót chờ xếp)** cạnh Lịch chính (Tab 1).
  > 2) Cho phép **kéo cell từ Tab 2 thả vào Tab 1** để xếp vào khung giờ mong muốn; nếu ô đích trên Tab 1 đã có task, tự động gọi `LocalRepairEngine` (`/api/repair`) đẩy task cũ sang khe trống hợp lệ gần nhất và hiện Toast kèm nút **Hoàn tác**.
  > 3) Cho phép **click vào cell có task ở Tab 1 để chuyển ngược về Tab 2** sắp xếp lại.
  > 4) Trên từng task ở Tab 2 (nhất là khi user tự xếp không được), có nút **Gợi ý...** (gọi gợi ý khe trống/gỡ kẹt) và nút **Hủy task**.
  > *(Dán Khối 4 Luật Bất Biến)*
- **Tự bấm thử trên web:** Tạo task → Reject cả 3 options → thấy task nằm ở Tab 2 bên cạnh → kéo 1 task đè lên ô có sẵn ở Tab 1 thấy ô cũ tự dời đi → click 1 task trên lịch đẩy ngược lại Tab 2 → bấm nút Gợi ý & Hủy.
- **Checkpoint:**
  ```powershell
  git add -A; git commit -m "feat: tab-2 staging list with two-way drag-drop and auto repair"
  ```

---

### - [ ] Slice 6 — Split/Merge Cell + Chatbox Gộp Khác Title + Copilot `<` Suggest Lại
- **File chính liên quan:** `smartschedule/api/app.py`, `smartschedule/api/chat/handlers.py`, `smartschedule/api/chat/lifecycle_intents.py`, `smartschedule/nlp/intent_classifier.py`, `smartschedule/ui/js/render-calendar.js`, `smartschedule/ui/js/chat-assistant.js`, `smartschedule/ui/js/modals.js`, `smartschedule/ui/app.js`.
- **Prompt mẫu cho AI:**
  > Bổ sung tính năng Split/Merge cell và Copilot `<`:
  > 1) Backend: Thêm `POST /api/blocks/split` (chia 1 block dài thành N block con theo bội số 15p) và `POST /api/blocks/merge` (gộp nhiều block cùng title thành 1 task, hoặc gộp 2 block khác title thành 1 task mới với title mới). Cập nhật router chat nhận lệnh tự do như *"gộp cell A và cell B thành task C"* hoặc *"suggest lại task này ở vị trí khác"* (trả lại `options_proposal`).
  > 2) Frontend: Bấm vào 1 cell dài hiện chức năng **Chia nhỏ (Split)** thành số phần & thời lượng tùy ý (bội 15p); bật chế độ chọn nhiều cell **cùng title** để **Gộp (Merge)** thành 1 task; đảm bảo nút **`<`** trên khung lịch chính mở Chatbot Copilot để tinh chỉnh cell, dời lịch, gộp 2 cell khác title qua chatbox, hoặc bấm/nhắn yêu cầu suggest lại → mở lại bảng 3 Options.
  > *(Dán Khối 4 Luật Bất Biến)*
- **Tự bấm thử trên web:** Bấm vào 1 task 120p → Split thành 2 cell 60p; chọn 2 cell cùng title → Merge lại; mở Copilot bằng nút `<` → gõ *"gộp [task A] và [task B] thành task AB"* → lịch cập nhật đúng; gõ *"suggest lại task này chỗ khác"* → bật lại bảng 3 Options.
- **Checkpoint:**
  ```powershell
  git add -A; git commit -m "feat: split/merge blocks, cross-title chat merge and copilot resuggest"
  ```

---

### - [ ] Slice 7 — Settings Hồ Sơ Trọng Số & Quiz + Đánh Giá Lại 1 Tuần (`+X% / -Y%`)
- **File chính liên quan:** `smartschedule/core/weight_quiz.py` *(mới)*, `smartschedule/nlp/reason_explainer.py`, `smartschedule/api/app.py`, `smartschedule/ui/js/profile-quiz-review.js` *(mới)*, `smartschedule/ui/index.html`, `smartschedule/ui/app.js`, `smartschedule/ui/css/features-v2.css`.
- **Prompt mẫu cho AI:**
  > Xây dựng hệ thống Settings Trọng số, Quiz nhịp sinh học và Đánh giá lại sau 1 tuần:
  > 1) Backend (`weight_quiz.py` + `app.py`): Tạo `POST /api/profile/quiz-evaluate` và `POST /api/profile/weekly-review` nối với `calibration.py` & `cross_week_adapter.py`. Ánh xạ 5 nhóm trọng số thật của thuật toán (năng lượng Sáng/Chiều/Tối/Đêm, hệ số đệm `alpha_light`/`alpha_heavy`, độ dài phiên tập trung, ưu tiên gom khối vs rải đều, giờ ngủ/tải ngày). Trả về `weight_diffs` chứa `{ before, after, delta_pct }` để hiện `+X% / -Y%` và nhận xét AI (có fallback tiếng Việt offline).
  > 2) Frontend (`profile-quiz-review.js`): Trong Settings thêm nút **"Hồ sơ nhịp sinh học & Trọng số cá nhân"** cho xem/chỉnh trực tiếp các trọng số mặc định HOẶC làm **Bài trắc nghiệm** (nhịp sinh học, thói quen, khó khăn khi dùng lịch) → hiện đánh giá AI + bộ trọng số đề xuất → cho user kéo thanh trượt chỉnh lại ngay trước khi lưu.
  > 3) Thêm nút **"Đánh giá lại kết quả"** (mặc định chu kỳ 7 ngày sẽ báo **chấm đỏ** + thông báo; có nút bấm test ngay không cần chờ 7 ngày) → mở popup hỏi nhanh khối lượng sáng/chiều/tối tuần qua → hiện bảng thay đổi từng trọng số dạng **`+X% / -Y%`**.
  > *(Dán Khối 4 Luật Bất Biến)*
- **Tự bấm thử trên web:** Vào Settings → làm Quiz → AI đề xuất trọng số → kéo chỉnh tay 1 thanh trượt → Lưu → Lịch giải lại theo trọng số mới. Bấm nút Đánh giá lại (chấm đỏ) → trả lời popup → thấy bảng `+X% / -Y%`.
- **Checkpoint:**
  ```powershell
  git add -A; git commit -m "feat: settings weights quiz and weekly re-evaluation diff"
  ```

---

## Bước Cuối: Kiểm Định Tổng & Chạy Thử Kịch Bản Demo (5 Phút)

Sau khi xong cả 7 Slice, chạy kiểm định cuối:

```powershell
python -B tests/clean_runner.py --pass
python -B -m pytest -c environments/pyproject.toml v1.0-alpha-plan/Testing_System/tests -q
python -B tests/fixtures/nl_cases/verify_hybrid_200.py
```

Sau đó mở `http://127.0.0.1:8000` đi đúng 1 vòng demo liên hoàn:
1. Chatbot gửi ảnh/file bài tập → **So sánh 3 Options** (tô xanh/làm nhạt + lý do).
2. **Reject cả 3** → Kéo từ **Tab 2** vào lịch → **Split / Merge** → Mở **`<` Copilot** gộp 2 task khác title & suggest lại.
3. Chuyển sang chế độ ngày/tuần → **Finish 1 task** thấy **Progress** tăng → Kiểm tra **bar `^` góc dưới trái** & bấm **Chưa hoàn thành** 1 task quá khứ thấy tự xếp vào tương lai → Mở **Tab Thống kê**.
4. Vào **Settings** làm **Quiz nhịp sinh học** & chỉnh tay lại → Bấm **Đánh giá lại (chấm đỏ)** xem bảng **`+X% / -Y%`**.
