# Báo Cáo Rà Soát & Sửa Lỗi Cục Bộ Trên Nhánh `main`

**Nhánh Git:** `main`  
**Điểm xuất phát (base commit):** `71334d5`  
**Commit hoàn thiện sau kiểm tra chéo:** `827bf30` (gồm **9 commit sửa lỗi nhỏ** + 1 commit tài liệu này)  
**Nguyên tắc thực hiện:** Chỉ sửa các lỗi rõ ràng, phạm vi hẹp, **tuyệt đối không can thiệp** thuật toán cốt lõi (`smartschedule/core/solvers/*`) hay hệ thống chấm điểm chuẩn (`v1.0-alpha-plan/Testing_System/*`), mọi sửa đổi đều có test hồi quy đi kèm và đối chiếu trực tiếp với baseline trước khi sửa.

---

## 1. Tổng Quan Phạm Vi Thay Đổi (Từ `71334d5` → `827bf30`)

Tổng khối lượng thay đổi trước tài liệu này chỉ chạm đúng **9 tập tin** (`414` dòng thêm, `58` dòng bớt — trong đó `282` dòng là test hồi quy mới):

| Nhóm / Tập tin | Thay đổi | Mục đích |
| :--- | :---: | :--- |
| `smartschedule/api/chat/lifecycle_intents.py` | `+2 / -2` | Sửa `NameError: _fold` ở nhánh xóa hàng loạt offline |
| `smartschedule/nlp/doc_attachment_parser.py` | `+49 / -7` | Sửa lỗi chữ ký hàm Gemini + `rate_guard` + parse JSON bọc Markdown |
| `smartschedule/core/ics_importer.py` | `+7 / -8` | Giải mã RFC 5545 một lượt tránh hỏng chuỗi `\\n` |
| `smartschedule/core/exporter.py` | `+27 / -8` | Escape RFC 5545, hỗ trợ chuỗi thứ cách dấu phẩy & sự kiện qua đêm |
| `smartschedule/ui/js/render-calendar.js` | `+9 / -12` | Tính vùng giờ bận theo slot chuẩn + cắt biên qua nửa đêm cho `hideSleepHours` |
| `smartschedule/ui/js/modals.js` | `+11 / -9` | Đọc đúng `sched.overload.options`, mã tác vụ & tên field thật từ backend |
| `smartschedule/ui/app.js` | `+23 / -10` | Đọc `stability_score`, tách nhãn + cờ `.env` riêng cho Gemini / DeepSeek |
| `smartschedule/api/app.py` | `+4 / -2` | Áp dụng `resolve_workspace_id` và giữ nguyên `HTTPException` ở `/api/repair` |
| `tests/logical/test_small_bugfixes_audit.py` | `+282` | Bổ sung 6 nhóm test hồi quy phủ toàn bộ các lỗi đã sửa |

---

## 2. Đợt 1 — 6 Commit Sửa Lỗi Nhỏ Ban Đầu (`9f3152c` → `8326cff`)

### 2.1. `9f3152c` — Sửa `NameError: _fold` khi xóa nhóm công việc ở chế độ Offline
- **Tệp:** [lifecycle_intents.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/api/chat/lifecycle_intents.py#L409-L424)
- **Nguyên nhân:** Đầu tệp import `fold` từ `smartschedule.nlp.intent_classifier` (dòng `43`), nhưng nhánh xóa nhiều công việc cùng lúc (`"Xóa các task ..."`, dòng `421–422`) lại gọi `_fold(...)` vốn không tồn tại, gây crash `NameError` ngay lúc chạy offline.
- **Cách sửa:** Đổi `_fold(...)` thành `fold(...)`.

### 2.2. `b2c4d42` — Sửa `TypeError` & `AttributeError` trong `_try_gemini_doc_decomposition`
- **Tệp:** [doc_attachment_parser.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/nlp/doc_attachment_parser.py#L983-L1085)
- **Nguyên nhân:**
  1. Gọi `_generate_with_thinking_retry(client, model=model_name, contents=..., config=...)` bằng keyword arguments, trong khi hàm tại [chat_brain.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/nlp/chat_brain.py#L2148-L2156) nhận tham số vị trí `(client, model_name, contents, base_config, *, prompt="", pending_draft=None)` → luôn văng `TypeError`.
  2. Gọi `rate_guard.record_call(...)` không tồn tại trên `GeminiRateGuard` → văng `AttributeError` ở cả nhánh thành công lẫn `except Exception`.
- **Cách sửa:** Gọi đúng tham số vị trí kèm `prompt=prompt_hint or filename`; thay bằng `record_attempt`, `record_success`, `_classify_gemini_error` và `record_rate_or_server_failure` (kèm dừng vòng lặp ngay ở lỗi `429`/`503`/`504` để tuân thủ `API-1`).

### 2.3. `beb4171` — Chuẩn hóa giải mã & xuất file `.ics` (RFC 5545)
- **Tệp:** [ics_importer.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/core/ics_importer.py#L59-L67), [exporter.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/core/exporter.py#L66-L165)
- **Nguyên nhân:**
  1. `_unescape_ics_text` trước đây nối chuỗi `.replace("\\n", " ")...replace("\\\\", "\\")`, làm chuỗi đường dẫn hợp lệ `C:\\notes` bị thay `\n` trước thành `"C:\ otes"`.
  2. `export_to_ics` nội suy trực tiếp `title`, `reason`, `deadline_str`, `category` mà không escape `\`, `;`, `,`, xuống dòng; chưa tách chuỗi `day_of_week` có dấu phẩy (`"Monday, Wednesday"`); và với sự kiện cố định qua đêm (`e_off <= s_off`, VD `22:00–02:00`) xuất `DTEND <= DTSTART`.
- **Cách sửa:** Dùng regex một lượt `_ICS_UNESCAPE_RE = re.compile(r"\\([nN,;\\])")`; bổ sung `_escape_ics_text`, tách `day_of_week.split(",")`, và cộng `SLOTS_PER_DAY` cho `e_off` khi ca cố định vắt qua nửa đêm.

### 2.4. `5a63e2a` — Sửa kiểm tra ngày khi thu gọn giờ ngủ & lấy điểm ổn định lúc repair
- **Tệp:** [render-calendar.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/js/render-calendar.js#L88-L103), [app.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/app.js#L1674)
- **Nguyên nhân:**
  1. Khi bật `hideSleepHours`, vòng lặp kiểm tra khối bận so sánh `blk.day === d` và `pb.day === d` (`blk.day` là chuỗi `"Monday"`, còn `d` là số nguyên `0..13`) nên luôn `false`, khiến các block học hoặc past-block rơi gần giờ ngủ không được mở rộng biên hiển thị.
  2. Toast sau `/api/repair` đọc `res.stability_pct` thay vì trường thật `stability_score` của [RepairOutput](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/core/models.py#L752).
- **Cách sửa:** Chuyển sang `slotToDayIndex` theo slot và đọc `res.stability_score ?? res.stability_pct ?? res.summary?.stability_pct`.

### 2.5. `0e789fe` — Đồng bộ schema modal gỡ kẹt quá tải & trạng thái DeepSeek
- **Tệp:** [modals.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/js/modals.js#L806-L837), [app.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/app.js#L659-L678)
- **Nguyên nhân:**
  1. `renderOverloadModal` đọc sai `sched?.overload_options`, `opt.option_id`, `opt.target_task_id` và fallback dùng 4 mã cũ (`DEFER_LOW_PRIORITY`, `REDUCE_SCOPE`, `SPLIT_CHUNKS`, `RELAX_BUFFER`) không khớp với [OverloadTriageEngine](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/core/overload_triage.py#L25-L260) (`sched.overload.options` gồm `{id, code, task, label, title}`).
  2. `renderGeminiKeyStatusBadge()` luôn in `"Đang bật AI Gemini (...)"` kể cả khi đang dùng DeepSeek, và nhánh `INVALID_API_KEY` luôn xóa `smartschedule_gemini_key` thay vì xóa đúng key của nhà cung cấp đang chọn.
- **Cách sửa:** Đọc ưu tiên `sched?.overload?.options` / `sched?.overload_reports?.[0]?.options` cùng 4 mã chuẩn (`POSTPONE_LOWEST`, `SHORTEN_TASK`, `ALLOW_SPLIT`, `SKIP_HABIT`), hiển thị đúng tên provider (`DeepSeek` / `Vertex AI` / `Gemini`) và xóa đúng key tương ứng trong `localStorage`.

### 2.6. `8326cff` — Bảo vệ cô lập tenant trong `POST /api/repair`
- **Tệp:** [app.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/api/app.py#L554-L624)
- **Nguyên nhân:** Endpoint `/api/repair` trước đó lấy thẳng `payload["workspace_id"]` mà không gọi `resolve_workspace_id(request, ...)` như các endpoint lưu state khác, đồng thời khối `except Exception` bắt cả `HTTPException(401)` thành `400`.
- **Cách sửa:** Nhận `request: Request = None`, gọi `resolve_workspace_id` khi có `workspace_id`, và `except HTTPException: raise` trước `except Exception`.

---

## 3. Đợt 2 — Kiểm Tra Chéo & 3 Commit Sửa Lỗi Biên Phát Sinh (`a669abb` → `827bf30`)

Khi rà soát lại chi tiết toàn bộ diff của 6 commit trên đối chiếu với các hàm gọi liên quan, phát hiện **3 lỗi biên tinh vi mới** và đã xử lý dứt điểm thành 3 commit kế tiếp:

### 3.1. `a669abb` — Cờ `has_env_key` dùng chung giữa Gemini & DeepSeek gây nhận nhầm trạng thái
- **Tệp:** [app.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/app.js#L659-L678), [app.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/app.js#L3265-L3276), [modals.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/js/modals.js#L830)
- **Lỗi phát hiện:** Trên máy đã cấu hình `GEMINI_API_KEY` trong `.env` (`has_env_key=true`, `has_gemini_key=true`, `has_deepseek_key=false`), `if (isInvalidKey && !state.chatBrainStatus?.has_env_key)` bị `false`, làm key DeepSeek sai không được xóa khỏi `localStorage` và badge báo nhầm đang bật DeepSeek dù `.env` chỉ có Gemini key. Ngoài ra ở `modals.js`, khi `opt.label` đã chứa tên việc thì dòng phụ `"Công việc: ..."` bị lặp lại.
- **Khắc phục:** Dùng đúng cờ theo provider (`has_deepseek_key` vs `has_gemini_key ?? has_env_key`) ở cả `handleChatPrompt` lẫn `renderGeminiKeyStatusBadge()`, và chỉ hiện dòng `"Công việc: ..."` nếu `opt.label` chưa chứa `opt.title`.

### 3.2. `6541e11` — JSON bọc Markdown code-fence hoặc trường `null` ở `_try_gemini_doc_decomposition`
- **Tệp:** [doc_attachment_parser.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/nlp/doc_attachment_parser.py#L1057-L1079)
- **Lỗi phát hiện:** Nhánh fallback đọc `resp.text` trước đó gọi thẳng `LLMDocDecompositionPayload.model_validate_json(resp.text)`. Nếu model trả JSON bọc trong ```` ```json ... ``` ```` (như khi tắt `thinking_config` hoặc fallback text) hay trả `"subtasks": null` / `"doc_title": null`, lệnh này sẽ ném `ValidationError` và đánh hỏng kết quả dù model vừa trả lời đúng.
- **Khắc phục:** Gỡ hàng rào ```` ``` ````, trích đoạn `{...}` ngoài cùng, chuẩn hóa `doc_title`/`subtasks` nếu `None` rồi mới validate Pydantic.

### 3.3. `827bf30` — Chống bỏ sót block vắt qua nửa đêm & loại bỏ vòng lặp trùng trên lịch
- **Tệp:** [render-calendar.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/js/render-calendar.js#L88-L100)
- **Lỗi phát hiện:** [utils.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/js/utils.js#L442) bỏ qua mọi khoảng có `endMin <= startMin`. Cách tính `slotToMinuteInDay(blk.end_slot) || 1440` trước đó chỉ xử lý được trường hợp kết thúc đúng `00:00`; nếu một block hoặc past-block kết thúc sau `00:00` ngày kế tiếp (VD `23:30–00:30`), `endMin = 30 < startMin = 1410` khiến `computeVisibleCalendarHourRange` bỏ qua hoàn toàn. Đồng thời hai vòng `scheduleBlocks` và `pastBlocks` bị lặp logic giống nhau.
- **Khắc phục:** Gộp thành một vòng lặp qua `[...scheduleBlocks, ...pastBlocks]`, cắt giao chính xác với cửa sổ `[d * 96, (d + 1) * 96]` để tính `startMin`/`endMin` cho từng ngày `d`.

---

## 4. Kết Quả Kiểm Chứng Sau Commit Cuối (`827bf30`)

Toàn bộ các bộ kiểm định được chạy lại sau commit `827bf30` trên cùng môi trường để đối chiếu trực tiếp với baseline ban đầu ở `71334d5`:

| Bộ kiểm định | Baseline (`71334d5`) | Sau sửa (`827bf30`) | Ghi chú đối chiếu |
| :--- | :---: | :---: | :--- |
| `Testing_System\.venv\Scripts\python.exe tests/clean_runner.py --pass` | `460 Passed / 13 Failed / 473 Total` | **`466 Passed / 13 Failed / 479 Total`** | Toàn bộ **6/6** test mới ở `test_small_bugfixes_audit.py` đạt 100%; `13` fail giữ nguyên y hệt baseline (8 lỗi thiếu `node` trên `PATH`, 2 lỗi `.venv` thiếu `pypdf`, 3 test chuỗi copy cũ ở `test_chat_brain.py` / `test_chat_lifecycle_and_grounding.py`), **0 lỗi mới**. |
| `Testing_System\.venv\Scripts\python.exe tests/fixtures/nl_cases/verify_hybrid_200.py` | — | **`200/200 passed (100.0%)`** | Tổng thời gian `1558.6 ms` (`7.79 ms/case`). |
| `git diff --stat 71334d5..HEAD -- smartschedule/core/solvers/ v1.0-alpha-plan/Testing_System/` | `0` thay đổi | **`0` thay đổi (trống)** | Bảo toàn tuyệt đối lõi solver & hệ thống chấm chuẩn. |
