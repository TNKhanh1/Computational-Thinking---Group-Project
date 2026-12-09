[← Phần 6: Core Engine, Solvers & Lưu trữ](./06_core_engine_solvers_storage.md) | [Mục lục (README.md)](./README.md) | [Phần 8: Backend FastAPI, Auth, Health & CLI →](./08_backend_api_auth_health_cli.md)

# Phần 7: Đường ống NLP, LLM Routing, Đọc Tài liệu & Hybrid Pipeline

Nguồn chính: toàn bộ 17 file trong `smartschedule/nlp/` (`chat_brain.py`, `llm_providers.py`, `llm_rate_guard.py`, `doc_attachment_parser.py`, `intent_classifier.py`, `clause_condenser.py`, `temporal_normalizer.py`, `free_context_engine.py`, `context_router.py`, `task_suggester.py`, `parser_controller.py`) và `smartschedule/nlp/hybrid_pipeline/` (`hybrid_parser.py`, `parser.py`, `regex_parser.py`, `schema.py`, `tokenizer.py`, `translator.py`).

---

## 1. Đa nhà cung cấp LLM, Tự khám phá Model & Thinking Thích ứng (`chat_brain.py`, `llm_providers.py`)

- **Chuỗi nhà cung cấp & Fallback (`LLM_PROVIDER_ORDER`)**: **Google Gemini AI Studio** (`google-genai`) → **Vertex AI Express** (`GEMINI_USE_VERTEX=1`) → **DeepSeek** (`deepseek-chat`) → **OpenAI-compatible tùy ý** (`LLM_FALLBACK_*`: OpenRouter, Groq, Ollama...) → **Offline 100% tất định**. Trong `pytest`, tự tắt gọi mạng trừ khi bật `ENABLE_CHAT_BRAIN_IN_TESTS=1`.
- **Khám phá Model 0-Token (`discover_available_models`)**: gọi `models.list()`, loại bỏ nhóm không phải văn bản (`embedding`, `imagen`, `veo`, `tts`, `audio`, `live`, `gemma`...) và các đời cũ (`2.0`, `2.5`, `3-flash-preview`), xếp hạng ưu tiên `gemini-3.5-flash`..`3.8-flash` và `flash-lite`, cache 30 phút và theo dõi lỗi 404 runtime.
- **Phân loại độ phức tạp & Thinking thích ứng**:
  - `assess_prompt_complexity` phân loại `SIMPLE` vs `COMPLEX` theo dấu hiệu phụ thuộc, tư vấn/quá tải, đa hành động, mệnh đề ghép, phủ định, hồi chỉ hoặc khung đa ngày.
  - `_resolve_thinking_level` chọn `MEDIUM` cho `COMPLEX` và `LOW` cho `SIMPLE` (tắt trên `-lite`); tự hạ bậc hoặc tắt `thinking_config` nếu API trả lỗi `400 INVALID_ARGUMENT`.
  - Timeout HTTP tự co giãn: `12s` (`-lite`), `20s` (Flash `LOW`), `25s` (Gemini 4 hoặc `MEDIUM`/`HIGH`).
- **Bơm ngữ cảnh sống xác thực (`build_chat_brain_user_context`)**: tính bảng ngày 14 ngày kèm nhãn `[HÔM NAY]`/`[NGÀY MAI]`/`[NGÀY KIA]`, chạy `TimeGridManager` lấy khung giờ trống xác thực (`>= 30p`), tải từng ngày, đệm thức dậy 15p, 4 band năng lượng, top 50 task ưu tiên, 40 lịch cố định, 25 thói quen, 50 khối lịch, bản nháp đề xuất đang mở và 14 lượt chat gần nhất.
- **Trình phân tích & ép kiểu bền bỉ**: bóc markdown fence, ánh xạ hơn 35 bí danh hành động, chuẩn hóa thứ/giờ/thời lượng/ưu tiên song ngữ Việt–Anh; lưu và xác thực key Gemini/DeepSeek vào `environments/.env` bằng ping nhỏ 8 token + `models.list()`.

---

## 2. Lá chắn Giới hạn Tốc độ & Circuit Breaker (`llm_rate_guard.py`)

- **Phân tách theo Key (`key_fingerprint`)**: tạo tối đa 8 xô (LRU) băm SHA-256 một chiều theo từng API key.
- **Kiểm soát lưu lượng**: trần cửa sổ trượt 60s (`8 RPM` cho Flash, `12 RPM` cho Flash-Lite, tùy chỉnh qua `GEMINI_SAFE_RPM`), khoảng nghỉ tối thiểu `1.0s` giữa hai lần gọi.
- **Chống gửi đúp 5 giây & Khóa In-Flight**: bấm gửi lặp trong 5s trả về ngay kết quả cache với `0` chi phí API; luôn giải phóng khóa `in_flight_prompts` trong khối `finally`.
- **Circuit Breaker & Hạ nhiệt thông minh**:
  - Đọc `retryDelay` từ phản hồi lỗi server (`[5s..180s]`).
  - Backoff hàm mũ riêng cho `MODEL_BUSY` (`10/20/45/90s`) và `QUOTA_EXCEEDED` (`15/30/60/120s`).
  - **Nhận diện cạn hạn mức ngày (RPD)**: tính thời điểm reset đúng nửa đêm giờ Pacific (`America/Los_Angeles`) để hạ nhiệt model hết RPD.
  - Làm mát tạm thời các model anh em khi quá tải để lượt kế tự xoay sang `-lite`; chỉ ngắt cầu dao cả API key khi không còn model nào khả dụng.

---

## 3. Trình Phân tích & Tách việc từ Tài liệu Đính kèm (`doc_attachment_parser.py`)

- **Định dạng & Giới hạn**: hỗ trợ `.pdf`, `.md`/`.markdown`, `.txt` (cùng nhận diện loại `.ics` ở metadata), giới hạn `20 MB`, nhận bytes/text/data-URI/base64, tự dò bảng mã `UTF-16 / UTF-8-SIG / Latin-1`.
- **Trích xuất PDF 3 tầng lazy (~0 KB RAM nền)**: `pypdf` → `docling` (tùy chọn) → bộ giải nén luồng `FlateDecode` & khối `BT..ET` thuần Python; **tự phát hiện PDF scan ảnh** (`SCANNED_IMAGE_PDF`).
- **Phân đoạn cột mốc 4 mức ưu tiên**: tiêu đề đánh số (`Phần/Part/Step/Bước/Bài/Câu`, tự lọc bỏ các mục hành chính như *Submission guidelines, Plagiarism, Grading rubric*), tiêu đề Markdown, checklist `- [ ]`, và mục dự phòng.
- **Trích xuất định lượng**: đọc trọng số điểm (`%`, `pts`, thang `/10`) suy ra độ ưu tiên, nhận diện **đề thi / bài kiểm tra** và lấy thời gian trên đề để chia tỉ lệ bước, chấm tải nhận thức `1–3`, lọc bỏ thời gian thuyết trình/Q&A, bắt từ khóa phụ thuộc tuần tự (`sau khi`, `dựa trên`, `tích hợp`), dò ngày hạn trong văn bản, và nén tài liệu `<= 6000` ký tự.
- **Tách việc song song & lô nhiều tệp**: dùng Gemini JSON (fallback Heuristic ngoại tuyến) kèm bộ đệm LRU SHA-256 32 mục; hỗ trợ batch nhiều tệp giữ phụ thuộc nội bộ từng tệp, tự tắt LLM từng tệp nếu `> 2` tệp, và phát hiện người dùng ước lượng thiếu `< 50%` tổng thời lượng đề xuất.

---

## 4. Các Mô-đun Phân tích & Chuẩn hóa Ngôn ngữ Chuyên biệt

1. **Phân loại 12 ý định ngoại tuyến (`intent_classifier.py`)**: `< 2ms`, không gọi mạng; chuyển đổi tiếng Việt có dấu ↔ không dấu bảo toàn nguyên chỉ số cắt chuỗi (`fold_with_index`); tách danh sách gạch đầu dòng/dấu phẩy thành `BATCH_ADD_TASKS`, tách mệnh đề tiên quyết, lọc trạng thái làm dở (`mới làm được`, `%`) tránh nhầm với hoàn thành.
2. **Cô đọng mệnh đề & Khung giờ xuyên ngày (`clause_condenser.py`)**: đọc khung xuyên ngày (`từ 14h thứ 3 đến 18h thứ 5`), thứ lặp gọn (`t2, 4, 6`, `trong tuần`, `cuối tuần`), phân biệt thời lượng từng đề (`mỗi đề 75p`) với tổng thời lượng, khóa thời lượng chính xác (`đúng 90 phút`, `luyện đề thi thử`), và rút gọn tiêu đề tự nhiên bỏ từ thừa.
3. **Chuẩn hóa thời gian tương đối & Định mức ngày (`temporal_normalizer.py`)**: hiểu số bằng chữ Việt–Anh (`1..14`, `vài`, `couple`), khung ngày tương đối (`trong 3 ngày`, `3 ngày tới`), **tự dời ngày bắt đầu sang ngày mai nếu đêm khuya hôm nay còn `< 30p` trống**, đọc định mức mỗi ngày (`mỗi ngày 1 tiếng`) và số buổi chia (`chia làm 4 buổi`), đồng thời cung cấp `has_explicit_duration_signal` tránh bịa thời lượng.
4. **Ngữ cảnh miễn phí & Định tuyến ngữ cảnh online (`free_context_engine.py`, `context_router.py`)**: bắt câu phủ định né buổi (`tránh tối`, `không làm sáng`), gợi ý tiên quyết, tín hiệu `tuần sau`, tùy chọn `spaCy` tiếng Việt; ghép kết quả với Gemini Flash-Lite khi online.
5. **Bộ gợi ý 3 phương án cho Thêm việc nhanh (`task_suggester.py`)**: quét khung giờ trống thực từ `TimeGridManager`, chạy Gemini hoặc Heuristic 6 danh mục (`EXAM`, `PROJECT`, `LAB`, `READING`, `HABIT`, `ASSIGNMENT`) cho đủ 5 tình huống bỏ trống ô, **tự chia `2–6` buổi** nối tiếp cho việc `>= 150p`, luôn khóa chặt mọi trường người dùng đã nhập.
6. **Trình phân tích 2 động cơ (`parser_controller.py`)**: kết hợp Gemini + Offline Regex (lọc nhiễu, chuyện quá khứ, câu châm biếm tiếng Việt `"chắc chết"`, hashtag `#p1..#p5`/`#deep`/`#exam`, địa điểm `ở/tại`, gợi ý lịch cố định) + làm giàu 6 giai đoạn qua Hybrid Pipeline.

---

## 5. Đường ống Lai 6 Giai đoạn (`smartschedule/nlp/hybrid_pipeline/*`)

- **Bảo mật & Lọc rác (`hybrid_parser.py`)**: chặn Prompt Injection, SQL Injection, spam lặp dài, thời lượng âm/0, kịch bản giả tưởng/meme, gõ loạn phím (`asdfgh`), sửa 16 lỗi chính tả tiếng Anh, xử lý câu tự đính chính giữa chừng (`actually wait...`), tách lời than vãn.
- **Cầu dịch Việt → Anh miễn phí trên CPU (`translator.py`, 0 PyTorch)**: 3 tầng (`CTranslate2 int8 NLLB-200` → `Opus-MT vi-en` → từ điển quy tắc 20 cụm), bypass `0ms` cho tiếng Anh thuần, bảo toàn nguyên vẹn bullet, hashtag (`#tag`), `~<min>`, `after:<ids>` và chuẩn hóa giờ giấc sang 12h AM/PM trước khi dịch.
- **Kiểm tra chéo trích dẫn tệp (`hybrid_parser.py`, `schema.py`)**: đối chiếu `[[filename]]`, `@[path]` và tên file trần với danh sách đính kèm (`.txt`, `.pdf`, `.html`, `.md`, `<= 20 MB`), báo thiếu tệp, dư tệp hoặc sai định dạng.
- **Phân tích việc con, Đồ thị DAG & 6 Quy tắc quá tải (`parser.py`, `regex_parser.py`)**:
  - Nhận diện trạng thái (`TODO`/`IN_PROGRESS`/`DONE`/`WAITING`), loại trừ thời gian chờ thụ động (`để khô 2 tiếng`) và khoảng cách thể thao (`500m bơi`).
  - Dựng mạng đồ thị DAG `G = (V, E)` + sắp xếp topo Kahn + phát hiện vòng lặp và mâu thuẫn ngữ nghĩa/ngày–thứ.
  - Bật `breakdown_required` theo 6 ngưỡng: `> 6` bước, chuỗi `> 5` mắt xích, nhiều `Phase`, `>= 3` hạn chót trải `>= 10` ngày, `>= 3` lĩnh vực khác nhau, hoặc phiên `> 480p`.
- **Hòa giải UI & Ngân sách Token (`hybrid_parser.py`, `tokenizer.py`)**: đồng bộ ưu tiên/pacing/session từ UI với văn bản, ước lượng token BPE và nén ngữ cảnh chặt chẽ theo giới hạn `max_budget`.

---

[← Phần 6: Core Engine, Solvers & Lưu trữ](./06_core_engine_solvers_storage.md) | [Mục lục (README.md)](./README.md) | [Phần 8: Backend FastAPI, Auth, Health & CLI →](./08_backend_api_auth_health_cli.md)
