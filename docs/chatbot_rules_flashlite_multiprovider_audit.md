# Rà soát nhánh `minhfinal`: quy tắc xếp lịch, Gemini rơi về flash-lite, thêm DeepSeek

Ngày 30/11/2026 · phạm vi: `origin/minhfinal` @ `1f869d2` · 0 thay đổi UI-UX (`smartschedule/ui/` không đổi).

## 1. Quy tắc xếp lịch có nằm trong thuật toán không?

**Có, và đã kiểm bằng test đối kháng.** LLM chỉ trả về `ChatBrainPlan` (ý định + trường trích xuất). Quyền xếp lịch nằm ở 3 lớp code:

| Lớp | Chặn cái gì | Ở đâu |
| --- | --- | --- |
| Gatekeeper | DEF-1 xoá giờ AI tự bịa khi câu gốc không có giờ; DEF-2 chặn khung cố định đè giờ ngủ / bữa ăn / lớp / khối ghim; DEF-3 sửa giờ sai trong `reply_vi` sau khi solve; DEF-4 lọc quick chips | `api/chat/brain_executor.py`, `handlers.py` |
| Solver | Chỉ đặt khối vào slot `FREE` trong `[max(now, start_after), deadline)`; không đủ chỗ → `unplaced`, **không bao giờ ép** | `core/solvers/base_solver.py::place_task_with_constraints`, `find_valid_start_slots` |
| Lưới thời gian | SLEEP (H2), sự kiện cố định gồm bữa ăn/lớp (H1), khối ghim (H3) khoá trước khi xếp | `core/grid_manager.py` |

Vì solver chỉ đọc lưới, kể cả khi một cổng DEF bị lọt thì lịch cuối vẫn không thể đè giờ ngủ/bữa ăn hay quá deadline.

**Lỗ hổng tìm thấy và đã vá**

| Mã | Lỗ hổng | Sửa |
| --- | --- | --- |
| DEF-5 | `reply_vi` của `QUERY_OR_CHAT` / `ASK_CLARIFICATION` không qua solver: AI có thể *gợi ý* "bạn rảnh 12:00–13:00" đè bữa trưa, hoặc giờ đã qua | `guard_advisory_reply_times`: câu có từ gợi ý (*có thể, nên, rảnh, gợi ý…*) mà khung giờ đè SLEEP/MEAL/CLASS/khối đã xếp hoặc ở quá khứ → bỏ câu đó, thêm ghi chú + khe trống thật từ `TimeGridManager`. Câu mô tả lịch thật giữ nguyên |
| OVN | Khung qua đêm "23h đến 1h sáng" bị bỏ âm thầm (vì `end < start`), việc bị xếp sang 12:45 mà không báo | Kiểm DEF-2 cho khung qua đêm → báo trùng giờ ngủ + gợi ý khe trống |
| QA | Quick Add: AI chọn deadline hợp lệ về ngày nhưng không đủ thời gian trống trước đó (VD 6 tiếng trước 23:00 khi chỉ còn 3,5 tiếng) | Tổng phút trống thật đến hết ngày deadline < thời lượng → dùng phương án tất định |

**Giới hạn còn lại (không sửa được bằng luật):** LLM vẫn quyết định *người dùng muốn gì* (VD đọc "thứ 5" thành Thursday). Nếu AI hiểu sai giá trị deadline, solver sẽ tuân thủ đúng giá trị sai đó. Câu mô tả không có từ gợi ý thì không bị kiểm.

## 2. Vì sao Gemini thường xuyên chuyển về flash-lite

Chuỗi nguyên nhân (đọc code, chưa đo trên key thật – xem mục 4 để đo):

1. **FL-1 — Không gửi `thinking_config`.** A20 gỡ `ThinkingConfig` cho mọi model, nên Gemini 3.x Flash dùng mức thinking mặc định (cao). Với system instruction dài + JSON schema, câu trả lời dễ vượt **timeout 12s** → `ReadTimeout` → phân loại `MODEL_BUSY` (A17).
2. **FL-2 — Cooldown quá tay.** Một lần `MODEL_BUSY`/429 bất kỳ → Flash bị khoá **≥ 300s**, mọi model non-lite khác **≥ 180s** → 5 phút liền chạy `-lite`. Hết cooldown, lượt kế lại chậm → lại khoá.
3. **FL-3 — Ghim `-lite` vĩnh viễn.** Khi bấm "Lưu Key" lúc Flash bận, `verify_gemini_api_key` thử `-lite`, rồi `promote_model(-lite)` + ghi `GEMINI_MODEL=...-lite` vào `.env`; `_rank_discovered_models` cho model trong `.env` hạng 0 → **từ đó luôn dùng lite, kể cả sau khi khởi động lại**.
4. **FL-4 — Hết hạn mức ngày (RPD).** 429 theo ngày bị coi như 429 theo phút: thử lại Flash mỗi 5 phút, mỗi lần tốn 1 call rồi lại rơi về lite.

**Sửa**

| Mã | Sửa | File |
| --- | --- | --- |
| FL-1 | Flash non-lite gửi `thinking_level=LOW` (env `GEMINI_THINKING_LEVEL`), timeout từng request 20s (lite 12s, env `GEMINI_TIMEOUT_SEC`). Model nào trả 400 vì thinking → ghi nhớ, thử lại **cùng model** 1 lần không có thinking | `nlp/chat_brain.py`, `nlp/task_suggester.py` |
| FL-2 | Cooldown theo từng model và theo mức lỗi: `MODEL_BUSY` 30→60→120→300s theo số lần lỗi liên tiếp của *chính model đó*; 429 theo phút = `retryDelay` (≥15s); anh em non-lite chỉ nghỉ ngắn theo delay của key | `nlp/llm_rate_guard.py` |
| FL-3 | `-lite` chỉ là dự phòng tạm: verify trả `fallback=True`, không promote, `/api/chat/config` không ghi vào `.env` | `nlp/chat_brain.py`, `api/app.py` |
| FL-4 | 429 có `PerDay` → khoá model đến giờ reset hạn mức (0h giờ Thái Bình Dương) | `nlp/llm_rate_guard.py` |

> Ai đã bị ghim: mở `environments/.env`, nếu thấy `GEMINI_MODEL=gemini-3.5-flash-lite` thì đổi lại `gemini-3.5-flash`.

## 3. Thêm DeepSeek / nhiều nhà cung cấp – có làm chatbot "mạnh" hơn không?

**Đánh giá:** ở app này LLM chỉ *hiểu câu* → JSON; chất lượng lịch do solver quyết định, như nhau với mọi LLM. Một model mạnh hơn chỉ giúp hiểu đúng hơn ở câu khó (nhiều việc, phủ định, ngày tương đối). Lợi ích chắc chắn là **độ sẵn sàng**: khi Gemini Free Tier hết hạn mức/quá tải, chatbot vẫn hiểu ngôn ngữ tự nhiên thay vì rơi xuống Offline Regex. Cần lưu ý:
- DeepSeek **không có free tier** (trả theo token, rẻ) → phải nạp tiền.
- DeepSeek dùng JSON mode (`json_object`), **không ép schema** như `response_schema` của Gemini → sai cấu trúc thì bị loại bởi Pydantic và rơi về Offline.
- Gửi lịch + tên việc của sinh viên sang thêm một nhà cung cấp → nêu trong báo cáo quyền riêng tư.

**Đã cài (chỉ cấu hình qua `.env`, không đổi UI):** `nlp/llm_providers.py`, gồm `deepseek` + `openai_compat` (OpenRouter, Groq, Ollama…). Thứ tự thử: `LLM_PROVIDER_ORDER` (mặc định `gemini,deepseek,openai_compat`). Mỗi nhà cung cấp tối đa 1 call/lượt, có bucket rate guard riêng, key không bao giờ trả về client. Plan từ DeepSeek đi qua **đúng** gatekeeper + solver như Gemini. UI hiển thị `✨ deepseek-chat`, vì `chat_engine.mode` vẫn là `"gemini"` (nghĩa là "LLM online") và có thêm trường `provider`.

**Chưa đo được độ "mạnh"** vì chưa có key DeepSeek. Chạy benchmark (mục 4) trước khi chốt.

## 4. Đo trên key thật (nhóm tự chạy)

```powershell
.venv\Scripts\python.exe -I tools\scripts\llm_diagnose.py gemini
.venv\Scripts\python.exe -I tools\scripts\llm_diagnose.py bench --providers gemini,deepseek
```
- `gemini`: với mỗi model, gửi đúng request ChatBrain, so sánh *mặc định SDK (bản cũ)* với *thinking=LOW (bản mới)*, in số giây và số thought token. Nếu bản cũ > 12s là đã xác nhận nguyên nhân FL-1.
- `bench`: 10 câu tiếng Việt có đáp án `action`, in JSON hợp lệ / đúng action / đúng trường / độ trễ cho từng nhà cung cấp.

## 5. Kiểm thử

- Mới: `tests/logical/test_llm_rules_and_providers.py` (21 test): 7 plan đối kháng + 1 qua đêm + 1 UPDATE vào giờ ngủ + **fuzz 60 plan ngẫu nhiên (seed cố định)**; mỗi lịch được kiểm độc lập trên lưới dựng lại: không đè SLEEP/bữa ăn/lớp/khối khác, không trước `now`/`start_after`, không sau deadline. Kèm FL-1..FL-4, DEF-5, Quick Add, PROV-1..3.
- Sửa 1 assert cũ (`test_audit_504...`) vốn khẳng định hành vi FL-3 (ghim lite lên đầu).

## 6. Chỉ trả lời về xếp lịch (scope guard, bổ sung 30/11)

Lỗi: hỏi "giải x^2-4=0" thì chatbot giải phương trình (nhánh `QUERY_OR_CHAT` cho LLM trả lời tự do). Sửa bằng code, áp dụng cho mọi nhà cung cấp (`smartschedule/api/chat/scope_guard.py`):
1. **Trước khi gọi API:** câu có dấu hiệu ngoài phạm vi (phương trình/biểu thức, viết code, dịch, làm thơ, kiến thức chung, thời tiết...) và **không** có dấu hiệu xếp lịch (thời lượng, giờ, thứ, deadline, thêm/xếp/dời/xóa...) → trả câu từ chối cố định, **0 lần gọi API**. Câu như "Làm bài tập giải phương trình 1 tiếng trước thứ 5" vẫn được xếp lịch bình thường.
2. **Sau khi gọi API:** nếu `reply_vi` của `QUERY_OR_CHAT`/`ASK_CLARIFICATION` chứa LaTeX, công thức, code, hoặc câu hỏi ngoài phạm vi mà trả lời không có nội dung lịch → thay bằng câu từ chối.
3. System instruction thêm mục `SCOPE (STRICT)`.

Test: 10 câu ngoài phạm vi (0 call) + 10 câu xếp lịch không bị chặn + đúng câu trả lời trong ảnh chụp bị thay.
