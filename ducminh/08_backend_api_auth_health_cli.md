[← Phần 7: Đường ống NLP, LLM & Hybrid Pipeline](./07_nlp_llm_attachments_hybrid.md) | [Mục lục (README.md)](./README.md)

# Phần 8: Backend FastAPI (56 Routes), Xác thực Auth, Health v2.1, Showcase & CLI

Nguồn chính: `smartschedule/main.py`, `smartschedule/__init__.py`, `smartschedule/api/app.py`, `auth.py`, `biorhythm_advisor.py`, `health_v21.py`, `test_showcase.py`, `v3_services.py`.

---

## 1. Kiến trúc FastAPI, Middleware & Tệp tĩnh (`app.py`)

- **Ứng dụng**: FastAPI đồng bộ JSON & tải tệp nhị phân (`Response` / `FileResponse`); không dùng WebSocket/SSE.
- **CORS**: bật `CORSMiddleware` theo allowlist cấu hình từ `SMARTSCHEDULE_ALLOWED_ORIGINS` (mặc định `127.0.0.1:8000/8010` và `localhost:8000/8010`).
- **Xử lý đầu vào 2 chuẩn (`_extract_profile_and_tasks`)**: hỗ trợ song song cả **Baseline Schema** (`commitments + tasks`) lẫn **Improve Plan §7.3 Contract** (`profile + sleep_schedule + fixed_events + tasks`), đồng thời tự làm giàu phản hồi với 15 chỉ số và `health_v21`.
- **Phát tệp tĩnh chống Path Traversal (5 routes, `Cache-Control: no-cache` cho HTML/CSS/JS)**:
  - `GET /` (`index.html`), `GET /app.js`, `GET /css/{file_path:path}`, `GET /js/{file_path:path}`, `GET /assets/{file_path:path}`.

---

## 2. Toàn bộ 51 API Routes (cộng 5 Static Routes = 56 Đường dẫn)

### 2.1 Presets, Kịch bản, Thuật toán & Showcase (8 routes)
| Method | Path | Chức năng |
|---|---|---|
| `GET` | `/api/presets` | Trả về 3 bộ dữ liệu mẫu (`minh`, `lan`, `empty`) |
| `GET` | `/api/scenarios` | Liệt kê 10 kịch bản `T01–T10` kèm trạng thái kỳ vọng, disruption/overrun |
| `GET` | `/api/scenarios/{scenario_id}` | Lấy chi tiết 1 kịch bản theo ID hoặc tên file |
| `GET` | `/api/solvers` | Danh sách 6 thuật toán chính thức trong `SOLVER_REGISTRY` |
| `GET` | `/api/test-suites/catalog` | Danh mục hợp nhất: Presets, Scenarios `T01–T10`, Regimes `R1–R6`, Fuzz v2 tiers & `[None, 7, 14]` |
| `POST` | `/api/test-suites/load` | Nạp và sinh bộ test theo `source`, `id`, `seed`, `horizon_days` |
| `GET` | `/api/test-showcase` | Liệt kê tức thì 7 bộ test phân kỳ & 12 tầng từ điển `LEX_LEVELS` |
| `GET` | `/api/test-showcase/{index}` | Chạy, chấm điểm & xếp hạng 6 thuật toán trên case `index` (có cache, `?refresh=true` để chạy lại) |

### 2.2 Lập lịch, So sánh, Chấm điểm & Trọng số (7 paths / 6 handlers)
| Method | Path | Chức năng |
|---|---|---|
| `POST` | `/api/plan`, `/api/solve` | Lập lịch hoàn chỉnh (hai alias) + làm giàu chỉ số & `health_v21` |
| `POST` | `/api/compare` | So sánh đối đầu 2 thuật toán (`algo_left` vs `algo_right`) |
| `POST` | `/api/evaluate` | Chấm điểm Checking Engine v2.1 (`G1/G2` + `P1–P4` + `ICEE`) trên lịch có sẵn hoặc khối thô |
| `POST` | `/api/determinism-check` | Chạy `runs` lần (mặc định 3) kiểm tra trùng khớp mã băm SHA-256 |
| `POST` | `/api/benchmark-all` | Chạy & chấm điểm toàn bộ 6 thuật toán trên cùng input + kèm từ điển giải thích |
| `POST` | `/api/solver-weights` | Tính trọng số đầu vào từng việc (`Urgency`, `Smith`, `Dyn. Slack`, `EDF`, `DAG↓`), `ρ` & hằng số `config.py` |

### 2.3 Sửa lịch, Lố giờ, Di chuyển, Gỡ quá tải & Xuất lịch (7 paths / 6 handlers)
| Method | Path | Chức năng |
|---|---|---|
| `POST` | `/api/repair` | Sửa lịch khi có sự cố (`LOCAL_INSERTION` / `RIPPLE_SHIFT` / `FULL_REBUILD` / `COMPARE_BOTH`) + ghi `disruption_logs` |
| `POST` | `/api/progress`, `/api/overrun` | Mô phỏng lố giờ (`extra_minutes` / `overrun_pct` / `target_duration_min`) & sửa cục bộ |
| `POST` | `/api/validate-move` | Kiểm tra hợp lệ khi di chuyển 1 khối theo `H1–H5` |
| `POST` | `/api/blocks/suggest-moves` | Đề xuất 1–6 khung giờ trống dời phiên khả thi tôn trọng các khối đang ghim |
| `POST` | `/api/overload/preview` | Mô phỏng What-If phương án gỡ quá tải (`O1–O4`) trả về khối `PROPOSED` |
| `POST` | `/api/export/{fmt}` | Tải xuống tệp lịch định dạng `.ics`, `.csv` hoặc `.json` |

### 2.4 NLP, Chat AI, Đính kèm & Manual Workbench (10 routes)
| Method | Path | Chức năng |
|---|---|---|
| `POST` | `/api/tasks/natural-add` | Phân tích câu nhập tự nhiên qua 2 động cơ & 6 giai đoạn Hybrid |
| `POST` | `/api/tasks/suggest-options` | Gợi ý 3 cấu hình task theo các khoảng trống thực tế |
| `POST` | `/api/chat/turn` | Xử lý 1 lượt hội thoại hoàn chỉnh (kèm Smart Triage, sinh 1–3 phương án, sự cố, đính kèm) |
| `GET` | `/api/chat/status` | Kiểm tra trạng thái bộ não AI (Gemini / DeepSeek / Offline) |
| `POST` | `/api/chat/config` | Xác thực & lưu API Key vào `environments/.env` (hoặc xóa key) |
| `POST` | `/api/chat/regenerate-options` | Sinh mới 1–3 phương án không trùng lặp tại chỗ (`0` lần gọi LLM) |
| `POST` | `/api/attachments/decompose` | Tách 1 hoặc nhiều tệp `.pdf`/`.md`/`.txt` thành danh sách bước con |
| `POST` | `/api/attachments/commit-subtasks` | Chuyển các bước đã chọn thành chuỗi task DAG (`DOC_XXXXX`), giải & tự lưu |
| `POST` | `/api/workbench/drop-place` | Xử lý kéo-thả & phát hiện va chạm cứng cho Bàn thủ công |
| `POST` | `/api/workbench/chat-tool` | Thực thi 7 lệnh Mini-Chat trực tiếp (`SPLIT`, `MERGE`, `RESIZE`, `PLACE`...) |

### 2.5 Nhịp sinh học, Check-in & Hiệu chuẩn (6 routes)
| Method | Path | Chức năng |
|---|---|---|
| `POST` | `/api/biorhythm/quiz-evaluate` | Chấm trắc nghiệm 6 câu & quy đổi sang hồ sơ ngôn ngữ đời thường |
| `POST` | `/api/biorhythm/weekly-review` | Tổng hợp 4 câu cảm nhận tuần + `completion_logs` + lịch sử trễ để hiệu chỉnh tuần tới |
| `POST` | `/api/tasks/reschedule-unconfirmed` | Xếp lại khối quá giờ chưa xác nhận hoặc trả về 3 lựa chọn cứu hộ khi kẹt deadline |
| `POST` | `/api/tasks/complete` | Ghi log hoàn thành M7 vào SQLite, tính khuyến nghị `alpha`; tự sửa overrun nếu `completed=False` |
| `GET` | `/api/tasks/completions` | Liệt kê lịch sử M7 `completion_logs` của workspace |
| `GET` | `/api/tasks/calibration` | Tính hiệu chuẩn EWMA theo nhóm & danh mục (kèm tùy chọn báo cáo Markdown) |

### 2.6 Xác thực Tài khoản (3 routes)
| Method | Path | Chức năng |
|---|---|---|
| `POST` | `/api/auth/register` | Tạo tài khoản (`PBKDF2-HMAC-SHA256`), cấp JWT HS256 7 ngày (`workspace_id: "user:<id>"`) |
| `POST` | `/api/auth/login` | Xác thực mật khẩu và cấp JWT Bearer token |
| `GET` | `/api/auth/me` | Trả thông tin người dùng hiện tại từ Bearer token |

### 2.7 Lưu Workspace, CRUD đơn lẻ, Nhập `.ics`, Thích ứng & Mô phỏng đa tuần (10 routes)
| Method | Path | Chức năng |
|---|---|---|
| `GET` / `PUT` / `DELETE` | `/api/state` | Đọc, lưu (upsert) và xóa trạng thái workspace trong SQLite |
| `POST` | `/api/import/ics` | Bộ định tuyến kép phân tích `.ics` (`v3_services.parse_ics_content` hoặc `ics_importer.parse_ics_calendar`) |
| `POST` | `/api/workspace/init-real-week` | Khởi tạo tuần trống neo theo thứ Hai thực tế (`SCORED_GREEDY`) |
| `POST` | `/api/tasks/delete` | Xóa 1 việc, dọn `depends_on` & pin, giải lại và lưu |
| `POST` | `/api/fixed-events/upsert` | Thêm/sửa sự kiện cố định, giải lại và lưu |
| `POST` | `/api/fixed-events/delete` | Xóa sự kiện cố định, giải lại và lưu |
| `POST` | `/api/workspace/adapt-next-week` | Thích ứng xuyên tuần Pattern P13 (xem trước mặc định hoặc `apply=True`, có hỗ trợ `advance_week=+7d`) |
| `POST` | `/api/simulation/multi-week` | Mô phỏng vòng kín `1–12` tuần với `1–50` sinh viên ảo In-Silico + trả về mã băm tất định |

---

## 3. Bảo mật Đa người dùng (`auth.py`), Health v2.1 (`health_v21.py`) & Showcase (`test_showcase.py`)

- **Xác thực & Cô lập Workspace (`auth.py`)**:
  - Triển khai **JWT HS256** thuần thư viện chuẩn Python (`ttl=7 ngày`, ký bằng `SMARTSCHEDULE_SECRET_KEY`).
  - Hàm `resolve_workspace_id` ép buộc mọi request có Bearer token chỉ truy cập `user:<sub_id>` trên toàn bộ 13 route thao tác workspace (chống giả mạo `workspace_id`).
  - Hỗ trợ bật chế độ bắt buộc đăng nhập qua biến môi trường `SMARTSCHEDULE_AUTH_REQUIRED=true`. *(Lưu ý: Frontend UI hiện chưa dựng màn hình Đăng nhập/Đăng ký và mặc định dùng `workspaceId="default"`.)*
- **Kiểm định Sức khỏe v2.1 (`health_v21.py`)**:
  - Đánh giá theo **2 Cổng (`G1`, `G2`)**, **4 Trụ cột (`P1–P4`)**, **Top-5 phê bình `ICEE`** và **5 mức Verdict tiếng Việt** (*Chuẩn Năng Suất Cao*, *Khả Thi — Cần Tối Ưu Nhịp Học*, *Tuần Quá Tải — Cần Phân Loại Ưu Tiên*, *Chưa Tối Ưu Hạn Chót*, *Vi Phạm Ràng Buộc Cứng*). Tự trả `{available: false}` an toàn nếu thiếu `Testing_System`.
- **Showcase 12 tầng từ điển (`test_showcase.py`)**:
  - So sánh 6 thuật toán trên 7 đề phân kỳ (`R1`, `R3`, `R2`, `R5`, Fuzz `TIGHT`/`OVERLOAD`/`LOOSE`) theo thứ bậc 12 cấp (`G1 → SLA 1000ms → QUALITY-TIER → DEADLINE-VAL → SHOCK-SAFE → BREAK-SAFE → BIO-SYNC → NO-CRAM → DAILY-CAP → FOCUS-FLOW → USER-PREF → PACE-BALANCE`) với cache an toàn đa luồng.

---

## 4. Giao diện Dòng lệnh CLI (`main.py`)

- **3 Chế độ chạy**:
  1. Khởi chạy Web Server Uvicorn (`--serve`, `--host`, `--port`, `--reload`).
  2. Chạy kịch bản test (`--scenario T01..T10`).
  3. Chạy bộ dữ liệu mẫu (`--preset minh | lan | empty`).
- **Tất cả 11 cờ CLI**: `--serve`, `--host` (`127.0.0.1`), `--port` (`8000`), `--reload`, `--preset` (`minh|lan|empty`), `--scenario`, `--solver` (`EDF|WSPT|LST|BACKTRACK|SCORED_GREEDY|HYBRID_ALNS`), `--check-determinism` (chạy 3 lần & thoát mã lỗi `1` nếu sai khác SHA-256), `--export-json`, `--export-csv`, `--export-ics`.
- In báo cáo chi tiết chuẩn UTF-8 gồm Verdict/Status, vi phạm `C_hard`, tỉ lệ đạt hạn, phân mảnh, điểm trải nghiệm, phân bổ `672 slot`, mã băm SHA-256, danh sách từng khối học, việc chưa xếp và báo cáo quá tải.

---

[← Phần 7: Đường ống NLP, LLM & Hybrid Pipeline](./07_nlp_llm_attachments_hybrid.md) | [Mục lục (README.md)](./README.md)
