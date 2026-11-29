# SmartSchedule — Kế Hoạch Tổng Thể Team 7 Thành Viên (Gộp `v1.0-alpha` & Luồng Sản Phẩm Mới)

> **Dự án:** SmartSchedule (CS252 — Group 03 *The Seven Dwarfs*)  
> **Mục tiêu:** Hợp nhất trọn vẹn kế hoạch lõi học thuật **`v1.0-alpha-plan`** (của Bảo & team) với toàn bộ luồng trải nghiệm sản phẩm mới trong **[`app_flow_and_feature_decisions.md`](app_flow_and_feature_decisions.md)** thành **1 lộ trình duy nhất cho 7 thành viên (`M1`–`M7`)**, đảm bảo **`0%` xung đột Git** và không làm lại từ đầu.

---

## Định Hướng Gộp 2 Kế Hoạch (2 Milestone Nối Tiếp)

Thay vì bỏ phần cũ hay code chồng chéo, kế hoạch gộp tổ chức công việc thành **2 Milestone nối tiếp**:

1. **Milestone 1 (`v1.0-alpha` — Bản lõi chuẩn học thuật CS252):**
   - Hoàn tất nốt các phần việc còn lại của `v1.0-alpha-plan` (`M2`, `M3`, `M6`, `M1`, `M7-UI` + Chấm mù 7 thành viên) trên nền **Wave 1A/1B (`M5`, `M7`, `M4`) đã merge xanh `274/274` tests & `39/39` `Testing_System v2.1`**.
   - Khóa vững các yêu cầu phản hồi giảng viên: `CrossWeekPreferenceAdapter` (`P13`), `InSilicoStudentSimulator` (`P14b`), `doc_attachment_parser` (`P14a`), đồ thị `DAG` (`P10`), phủ định `avoid_windows` (`P12b`), và `14 Patterns -> Deterministic Logic Rule`.
2. **Milestone 2 (`v1.1 / v2.0` — Trải nghiệm Sản phẩm Đầy đủ theo Flow mới):**
   - Xây dựng trọn vẹn 12 tính năng UX mới (`F1`–`F12` từ [`app_flow_and_feature_decisions.md`](app_flow_and_feature_decisions.md)) cắm thẳng lên các module lõi đã có (`cross_week_adapter.py`, `local_repair.py`, `doc_attachment_parser.py`, `handlers.py`).
   - *Lưu ý:* Kế hoạch này mặc định áp dụng các phương án **`Recommended` (`Option A` ở `Q1`–`Q8`)**; nếu team họp chốt đổi phương án nào trong [`app_flow_and_feature_decisions.md`](app_flow_and_feature_decisions.md), chỉ cần cập nhật đúng phần của thành viên tương ứng.

---

## Phần 1: Trạng thái hiện tại trên `main` (Baseline đã hoàn thành)

Đối chiếu thực tế lịch sử Git và [`M4_Verification_Notes.md`](../v1.0-alpha-plan/Sprint_Tasks/M4_Verification_Notes.md):

| Trạng thái | Thành viên / Phạm vi | Chi tiết thực tế trong repo |
| :--- | :--- | :--- |
| ✅ **Đã merge & qua kiểm định** | **`M5`** (Tiến Bình), **`M7-Core`** (Gia Bảo), **`M4`** (Trọng Tiến) | • `M5`: `cross_week_adapter.py`, `disruption_chat.py`, 6 endpoint trong `app.py`, đã sửa `B4`, `B5`, `B8`.<br>• `M7`: `student_simulator.py`, `doc_attachment_parser.py`.<br>• `M4`: `intent_classifier.py`, `lifecycle_intents.py`, `handlers.py`, audit 5 bất biến (`274 passed`, `clean_runner 268/268`, `Testing_System 39/39`). |
| ⚠️ **Tồn đọng nhỏ từ kiểm định** | `B6` (`M5`), `B7` (`M7`), `U1–U6` (`M1/M6/M5`) | • `B6`: α riêng từng task dính sau `model_dump()`/`model_validate()`.<br>• `B7`: `doc_attachment_parser` cộng nhầm cụm `"N phút"` và `.pdf` rác trả `60p`.<br>• `U1–U6`: Nối 6 API mới vào UI, tránh `LOCAL_INSERTION` ghi đè `activeSolver` (`U1`), gắn `edge_case.type` (`U5`), hiển thị chip `conflict`/`adaptation` (`U6`). |
| ⏳ **Chưa merge ở Milestone 1** | **`M2`**, **`M3`**, **`M6`**, **`M1`**, **`M7-UI`** | • `M2`: `free_context_engine.py`, `context_router.py`, `thinking_stage.py`.<br>• `M3`: `profile_habit_chat.py` + Chấm mù cổng `8010` (`Calibration_Report.md`).<br>• `M6`: `undo-history.js`, F5 chat, nút `📎` `.ics/.pdf`, xóa lẻ UI.<br>• `M1`: `onboarding.js`, cài đặt ngủ user, phím `Enter`, ghép `app.js` & `index.html`.<br>• `M7-UI`: Mobile CSS (`shell/calendar/chat.css`) & `test_v1_alpha_user_journeys.py`. |

---

## Phần 2: Sơ đồ Lộ trình 2 Milestone — 6 Wave (`0%` Merge Conflict)

```mermaid
flowchart LR
    subgraph MS1["Milestone 1: Hoàn tất v1.0-alpha (Lõi Học Thuật)"]
        W1["Wave 1A/1B\nM5, M7-Core, M4 (Xong)\n+ M2, M3 (Merge nốt)"] --> W2A["Wave 2A\nM6: Undo, F5 Chat,\nNut dinh kem, Xoa le"]
        W2A --> W2B["Wave 2B\nM1: Onboarding, index/app.js\n+ M7-UI: Mobile CSS, E2E"]
        W2B --> W3["Wave 3\nM3: Cham mu 8010\nM7+M4: QA Gate\nM1: Tag v1.0-alpha"]
    end

    W3 --> W4

    subgraph MS2["Milestone 2: Trải Nghiệm Sản Phẩm Mới (F1–F12)"]
        W4["Wave 4: Backend & NLP\nM5: Options, Split/Merge, Quiz/Review API\nM7: Image Vision Parser\nM2: Reason Explainer\nM4: Chat Options & Merge"] --> W5["Wave 5: UI Độc Lập\nM6: Compare 3 Options, Stats Tab, Anh\nM3: Settings Quiz & Weekly Review\nM1: Lich Qua Khu/Progress/Tab2/Nhac gio"]
        W5 --> W6["Wave 6: Ghép Nối & Kiểm Định\nM1: Wire app.js & index.html\nM7: features-v2.css & E2E\nM4: Final Audit INV-1..6"]
    end
```

---

## Phần 3: Bảng Phân Công Toàn Diện 7 Thành Viên & Khóa File Độc Quyền

**Nguyên tắc vàng:** Mỗi file mã nguồn chỉ có **ĐÚNG 1 người sở hữu (`Exclusive File Ownership`)** xuyên suốt cả 2 Milestone — tuyệt đối không hai bạn sửa cùng một file trên nhánh khác nhau.

| Mã & Thành viên | Trạng thái | Phần việc Milestone 1 (từ `v1.0-alpha-plan`) | Phần việc Milestone 2 (từ Flow mới `F1`–`F12`) | File Sở Hữu Độc Quyền (`0%` Trùng) |
| :-: | :-: | :--- | :--- | :--- |
| **M1 · Phạm Đức Minh**<br>`25125028`<br>*(Leader & Main Calendar)* | ⏳ | • Tạo `onboarding.js` (Lịch trống tuần này vs Lịch mẫu).<br>• Thêm chỉnh Giờ ngủ & Năng lượng trong `#settingsPopover`.<br>• Phím `Enter`/`Shift+Enter` hỗ trợ Unikey; fix `U1` (`LOCAL_INSERTION` không đè `activeSolver`).<br>• Ghép `app.js` + `index.html`, gộp PR & tag `v1.0-alpha`. | • **Định hình lại Lịch (`F1`–`F3`, `F10`):** Ẩn task quá khứ đã Finish, highlight cell quá khứ chưa xác nhận (click ra 2 nút *Hoàn thành / Chưa hoàn thành*), thanh bar ẩn góc dưới trái `^`, thanh Progress ngày/tuần, nút `<` mở Copilot.<br>• **Tab 2 Staging + Split/Merge UI (`F8`, `F9`):** Kéo thả 2 chiều Tab 2 ↔ Tab 1 (đè cell cũ gọi Local Repair + Undo), nút *Gợi ý / Hủy*, Split cell dài (bội 15p), Merge nhiều cell cùng title.<br>• **Nhắc nhở (`F4`):** Báo trước 30p & đúng giờ Start (Web Notification + Toast). | **Tạo:** `ui/js/onboarding.js`, `ui/css/onboarding.css`, `ui/js/calendar-staging.js`, `ui/js/notifications.js`, `tests/ui/test_onboarding_and_user_profile.py`<br>**Sửa:** `ui/index.html`, `ui/app.js`, `ui/js/render-calendar.js` |
| **M2 · Trần Nguyên Khánh**<br>`25125019`<br>*(NLP & AI Explanations)* | ⏳ | • Tạo `free_context_engine.py` (lazy-load `< 350 KB`, phủ định `avoid_windows` `P12b`, tiền điều kiện `prerequisite_hint` `P10`).<br>• Nâng cấp `context_router.py` & `thinking_stage.py` (`14 Patterns -> Deterministic Logic Rule`). | • **Giải thích so sánh & Nhận xét AI:** Tạo `reason_explainer.py` sinh lý do ưu/nhược điểm dễ hiểu dưới **Option 1, 2, 3** và sinh lời nhận xét AI cho **Quiz nhịp sinh học** + **Popup Review tuần** (Hybrid: deterministic + Gemini tùy chọn, fallback offline 100%). | **Tạo:** `nlp/free_context_engine.py`, `nlp/reason_explainer.py`, `environments/requirements-nlp-extra.txt`, `tests/logical/test_free_context_engine.py`<br>**Sửa:** `nlp/context_router.py`, `api/chat/thinking_stage.py` |
| **M3 · Hoàng Minh Anh**<br>`25125001`<br>*(Coach, Quiz/Review UI & Blind Eval)* | ⏳ | • Tạo `profile_habit_chat.py` (chat đổi giờ ngủ $\ge 6\text{h}$, chronotype, `PersonalHabit`).<br>• Tổ chức chấm mù 7 thành viên cổng `8010` và xuất `Calibration_Report.md`. | • **Settings Trọng số, Quiz & Review tuần (`F11`, `F12`):** Giao diện *Hồ sơ nhịp sinh học & Trọng số cá nhân* (xem/chỉnh 5 nhóm trọng số, làm bài trắc nghiệm, xem AI đánh giá + kéo thanh trượt sửa tay lại) và **Nút Đánh giá lại sau 1 tuần** (chấm đỏ + popup hỏi nhanh + bảng biến động `+X% / -Y%`). | **Tạo:** `api/chat/profile_habit_chat.py`, `ui/js/profile-quiz-review.js`, `tools/member_eval/Calibration_Report.md`, `tests/logical/test_profile_habit_chat.py`<br>**Sửa:** `tools/member_eval/*` |
| **M4 · Nguyễn Trọng Tiến**<br>`25125037`<br>*(Router & Audit Lead)* | ✅ | • Đã xong `intent_classifier.py`, `lifecycle_intents.py`, `handlers.py` (DAG, `P14a`, `ADAPT_NEXT_WEEK`) & audit `M5+M7`.<br>• Chuẩn bị 4 slide §5 Abstraction. | • **Điều phối Chat mở rộng (`F6`, `F7`, `F9`, `F10`):** Nối đọc **file + ảnh** vào `handlers.py`, trả payload kích hoạt bảng **3 Options**, xử lý lệnh chat **gộp 2 cell khác title thành 1 task mới**, tách cell qua chat, và lệnh **suggest lại vị trí khác** từ Copilot `<`.<br>• Chạy **Audit cuối** bảo vệ `INV-1..6` & `39/39` máy chấm `v2.1`. | **Sửa:** `nlp/intent_classifier.py`, `api/chat/lifecycle_intents.py`, `api/chat/handlers.py`, `tests/logical/test_chat_lifecycle_and_grounding.py` |
| **M5 · Lê Tiến Bình**<br>`25125007`<br>*(Core Adapters & APIs)* | ✅ | • Đã xong `cross_week_adapter.py`, `disruption_chat.py`, 6 endpoint mới trong `app.py`, fix `B4/B5/B8`.<br>• Cần fix nốt `B6` (α serialize), `U2` (nhận `current_schedule`), `U5` (`edge_case.type`). | • **Core Engines & APIs mới:** Tạo `option_generator.py` sinh **3 Options** (*Cân bằng nhịp sinh học / Xong sớm / Gom khối tập trung*, không đụng `core/solvers/*`) và `weight_quiz.py` tính bộ trọng số từ Quiz + diff `+X% / -Y%` khi Review tuần (nối `calibration.py` & `cross_week_adapter.py`).<br>• Mở API: `/api/plan/options`, `/api/blocks/split`, `/api/blocks/merge`, `/api/tasks/reschedule-incomplete`, `/api/profile/quiz-evaluate`, `/api/profile/weekly-review`. | **Tạo:** `core/cross_week_adapter.py`, `core/option_generator.py`, `core/weight_quiz.py`, `api/chat/disruption_chat.py`, `tests/logical/test_disruption_and_cross_week_adapter.py`<br>**Sửa:** `core/controller.py`, `api/app.py` |
| **M6 · Lê Minh Nhật**<br>`25125032`<br>*(Chat UX, Compare, Undo & Stats)* | ⏳ | • Tạo `undo-history.js` (Undo 1 chạm trên Toast).<br>• Lưu 30 tin nhắn qua `F5` (`state.js`), nút `📎` `.ics/.pdf/.md/.txt`, xóa lẻ trong `modals.js` & `render-list.js`, hiển thị `Pattern -> Rule`, `DAG` & xử lý `U6`, cập nhật `api.js`. | • **Upload Ảnh & Màn hình So sánh + Thống kê (`F5`, `F6`, `F7`):** Mở rộng nút `📎` nhận ảnh (`.png/.jpg/.webp`); tạo `options-compare.js` hiển thị **3 cửa sổ lịch mini cạnh nhau** (tô xanh cell mới, làm nhạt cell cũ, lý do bên dưới, chọn Option hoặc Reject sang Tab 2); tạo `render-stats.js` (**Tab Thống kê** hoàn thành / chưa xong / tỉ lệ kịp hạn). | **Tạo:** `ui/js/undo-history.js`, `ui/js/options-compare.js`, `ui/js/render-stats.js`, `tests/ui/test_ics_undo_and_persistence.py`<br>**Sửa:** `ui/js/{chat-assistant,modals,render-list,state,api}.js` |
| **M7 · Nguyễn Nguyễn Gia Bảo**<br>`25125006`<br>*(Simulator, Parsers, CSS & QA Gate)* | ✅ | • Đã xong `student_simulator.py` & `doc_attachment_parser.py`.<br>• Fix `B7` (lọc nhiễu thời lượng & PDF rác), hoàn thiện Mobile CSS (`shell/calendar/chat.css`), khóa `INV-1..6`, chạy `test_v1_alpha_user_journeys.py`. | • **Image Parser & CSS giao diện mới (`F6`–`F12`):** Tạo `image_attachment_parser.py` đọc ảnh bài tập qua Gemini Vision lazy-loaded (giữ RAM `< 350 KB`, fallback rõ khi offline); viết `features-v2.css` cho 3 mini-calendar, Tab 2 staging, highlight quá khứ, thanh bar `^`, thanh Progress, chấm đỏ Review, Tab Thống kê; cập nhật E2E & kiểm định cuối. | **Tạo:** `core/student_simulator.py`, `nlp/doc_attachment_parser.py`, `nlp/image_attachment_parser.py`, `ui/css/features-v2.css`, `tests/ui/test_v1_alpha_user_journeys.py`<br>**Sửa:** `ui/css/{shell,calendar,chat}.css`, `tests/architecture/*`, `tests/logical/test_student_simulator_and_doc_parser.py` |

*(Ghi chú: File CSS mới `features-v2.css` của `M7` và 4 file JS mới của `M1/M3/M6` sẽ được `M1` gắn vào `index.html` / `app.js` ở Wave ghép nối cuối mỗi Milestone để không bao giờ tranh chấp `index.html`.)*

---

## Phần 4: Hợp đồng API Đóng Băng cho Milestone 2 (Wave 4 ↔ Wave 5)

Để nhóm Backend (`M5`, `M7`, `M2`, `M4`) và nhóm Frontend (`M6`, `M3`, `M1`) làm song song được ngay, các API mới tuân theo hợp đồng sau:

1. **`POST /api/plan/options`** (`M5` + `M2`)
   - *Request:* `{ commitments, tasks, pinned_blocks, target_task_ids?, algorithm? }`
   - *Response:* `{ options: [{ option_id: "BALANCED"|"EARLIEST"|"BATCHED", title_vi, reasons_vi: [...], pros_cons_vi, added_block_ids: [...], schedule }] }`
2. **`POST /api/blocks/split` & `POST /api/blocks/merge`** (`M5`)
   - *Split Request:* `{ commitments, tasks, pinned_blocks, block_id, chunk_durations_min: [45, 45] }` *(mỗi phần là bội số 15p)* → trả `{ updated_tasks, updated_pinned_blocks, schedule }`.
   - *Merge Request:* `{ commitments, tasks, pinned_blocks, block_ids: [...], new_title? }` → gộp các cell cùng title (qua UI) hoặc khác title thành task mới (qua chatbox), trả `{ updated_tasks, updated_pinned_blocks, schedule }`.
3. **`POST /api/tasks/reschedule-incomplete`** (`M5`)
   - *Request:* `{ commitments, tasks, pinned_blocks, block_id, remaining_min?: int }` → dời phần việc chưa xong ở quá khứ sang lịch hiện tại/tương lai, trả `{ updated_tasks, schedule }`.
4. **`POST /api/profile/quiz-evaluate` & `POST /api/profile/weekly-review`** (`M5` + `M2`)
   - *Request:* `{ commitments, answers: {...}, completion_logs?: [...] }`
   - *Response:*
     ```json
     {
       "updated_commitments": {},
       "weight_diffs": [
         { "key": "morning_energy", "label_vi": "Năng lượng buổi sáng", "before": 2, "after": 3, "delta_pct": 25.0 },
         { "key": "alpha_heavy", "label_vi": "Đệm thời gian việc nặng", "before": 1.35, "after": 1.45, "delta_pct": 7.4 }
       ],
       "ai_summary_vi": "Nhận xét từ AI về nhịp sinh học và khối lượng tuần qua..."
     }
     ```
5. **Mở rộng `POST /api/chat/turn`** (`M4` + `M7`)
   - `attachments` nhận thêm `{ filename, mime_type, content_base64 }` cho ảnh `.png/.jpg/.webp`.
   - Response thêm optional `options_proposal` (khi intent là lập lịch từ file/ảnh hoặc *"suggest lại vị trí khác"* từ Copilot `<`) để UI bật ngay cửa sổ so sánh 3 Options (`options-compare.js`).

---

## Phần 5: Quy tắc Bất biến & Kiểm định bắt buộc (`INV-1..6`)

Kế thừa nguyên vẹn từ [`README_agents.md`](../v1.0-alpha-plan/README_agents.md) cho cả 2 Milestone:

1. **`INV-1` & `INV-2` Tách tầng sạch:** `smartschedule/core/*` tuyệt đối không import `api`, `nlp`, `fastapi`, `spacy`, `docling`, hoặc `google-genai`.
2. **`INV-3` & `INV-4` Khóa bộ giải lõi:** Không sửa `smartschedule/core/solvers/*` và `v1.0-alpha-plan/Testing_System/*`. Mọi tính năng mới (`option_generator.py`, `split/merge`, `reschedule`) chỉ gọi/bọc quanh solver hiện có, giữ nguyên `determinism_hash` và giờ ngủ $\ge 6\text{h}$.
3. **`INV-5` Trần RAM & Tốc độ:** Mọi thư viện nặng (Vision SDK, PDF parser, NLP) phải **lazy-import** trong hàm; kiểm tra `test_memory_leaks.py` (`< 350 KB` heap delta); solver `< 1000 ms`.
4. **Giữ nguyên DOM ID hợp đồng trong `index.html`:** Không xóa `#viewChat`, `#viewCalendar`, `#viewList`, `#viewWeights`, `#viewBenchmark`, `#viewShowcase`, `#inputModal`, `#devSidePanel`, `#stFocusTimerPanel`, `#stHealthV21Panel`, `#chkSettingEnergy`, `#btnOpenDisruption`.
5. **Chốt kiểm định trước mỗi PR:**
   ```powershell
   python -B tests/clean_runner.py --pass
   python -B -m pytest -c environments/pyproject.toml v1.0-alpha-plan/Testing_System/tests -q
   python -B tests/fixtures/nl_cases/verify_hybrid_200.py
   node --check smartschedule/ui/app.js
   ```

---

## Phần 6: Checklist Tiến Độ Gộp Theo Từng Thành Viên (`M1`–`M7`)

- **M1 — Phạm Đức Minh (`Leader`):**
  - [ ] `[MS1]` Tạo `onboarding.js/.css` + mục Giờ ngủ & Năng lượng trong `#settingsPopover` + phím `Enter`/Unikey + fix `U1` + ghép `app.js`/`index.html` & tag `v1.0-alpha`.
  - [ ] `[MS2]` Lịch quá khứ/tương lai (`F1`, `F2` bar `^`) + Thanh Progress (`F3`) + Tab 2 Staging & Split/Merge UI (`F8`, `F9`) + Thông báo 30p/0p (`F4`) + Nút `<` (`F10`).
- **M2 — Trần Nguyên Khánh (`Thinker 1`):**
  - [ ] `[MS1]` `free_context_engine.py` (phủ định `P12b`, tiền điều kiện `P10`, `< 350 KB`) + `context_router.py` + `thinking_stage.py` (`14 Patterns -> Rule`).
  - [ ] `[MS2]` `reason_explainer.py`: sinh lý do 3 Options + lời nhận xét AI cho Quiz & Weekly Review.
- **M3 — Hoàng Minh Anh (`Thinker 2`):**
  - [ ] `[MS1]` `profile_habit_chat.py` + chạy chấm mù 7 người (`:8010`) xuất `Calibration_Report.md`.
  - [ ] `[MS2]` `profile-quiz-review.js`: UI Settings Trọng số + Quiz nhịp sinh học + Nút Đánh giá lại báo đỏ sau 1 tuần & bảng diff `+X% / -Y%` (`F11`, `F12`).
- **M4 — Nguyễn Trọng Tiến (`Thinker 3`):**
  - [x] `[MS1]` `intent_classifier.py`, `lifecycle_intents.py`, `handlers.py` (DAG, P14a, `ADAPT_NEXT_WEEK`) & Audit Wave 1A.
  - [ ] `[MS1]` Hoàn thiện 4 slide §5 Abstraction.
  - [ ] `[MS2]` Mở rộng chat router cho ảnh bài tập, payload 3 Options, gộp khác title & resuggest `<` + Audit cuối `INV-1..6`.
- **M5 — Lê Tiến Bình (`Builder 1`):**
  - [x] `[MS1]` `cross_week_adapter.py`, `disruption_chat.py`, 6 endpoint `app.py`, fix `B4/B5/B8`.
  - [ ] `[MS1]` Fix `B6`, `U2`, `U5`.
  - [ ] `[MS2]` `option_generator.py` + `weight_quiz.py` + 6 API mới (`plan/options`, `blocks/split`, `blocks/merge`, `reschedule-incomplete`, `quiz-evaluate`, `weekly-review`).
- **M6 — Lê Minh Nhật (`Builder 2`):**
  - [ ] `[MS1]` `undo-history.js` + lưu 30 tin chat qua `F5` + nút `📎` `.ics/.pdf` + xóa lẻ + hiển thị `Pattern -> Rule`/`DAG` & `U6`.
  - [ ] `[MS2]` Upload ảnh ở `📎` + `options-compare.js` (3 mini-calendar tô xanh/nhạt + lý do + Reject) + `render-stats.js` (Tab Thống kê `F5`).
- **M7 — Nguyễn Nguyễn Gia Bảo (`Builder 3`):**
  - [x] `[MS1]` `student_simulator.py` + `doc_attachment_parser.py`.
  - [ ] `[MS1]` Fix `B7` + Mobile CSS (`shell/calendar/chat.css`) + khóa `INV-1..6` + `test_v1_alpha_user_journeys.py`.
  - [ ] `[MS2]` `image_attachment_parser.py` (Vision lazy-load) + `features-v2.css` + E2E kiểm định toàn bộ flow mới.

> **Tham chiếu chốt phương án:** Nếu team muốn đổi lựa chọn ở `Q1`–`Q8` (ví dụ cách chia 3 Options, hành vi kéo đè cell, hoặc thứ tự Wave trong Milestone 2), xem và tick trực tiếp tại [`app_flow_and_feature_decisions.md`](app_flow_and_feature_decisions.md).
