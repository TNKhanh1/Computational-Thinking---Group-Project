# ⚡ SmartSchedule (`v1.0`) — Trợ Lý Xếp Lịch Học Tập Thông Minh (Chat-First AI Scheduler)

> **Môn học:** Tư duy Tính toán (CS252) — Khoa Công nghệ Thông tin, Trường Đại học Khoa học Tự nhiên, ĐHQG-HCM (FIT-HCMUS)  
> **Nhóm thực hiện:** Group 03 (*The Seven Dwarfs*)  
> **Kiến trúc hệ thống:** Mô-đun phân tầng sạch (`smartschedule/`, `data/`, `environments/`, `tests/`, `tools/`), Giao diện **Chat-First Tối Giản**, Bộ 6 Solvers Công Thái Học, Phân Tích Ngôn Ngữ Tự Nhiên Đa Tầng & Đính Kèm Tài Liệu (`.pdf`/`.md`/`.txt`/`.ics`), kèm Hệ Thống Kiểm Thử & Chấm Điểm 4 Trụ Cột Tự Động.

---

## 📂 Cấu Trúc Mã Nguồn (Repository Structure)

```text
Computational-Thinking---Group-Project/
├── .gitignore                             # Bỏ qua .env, CSDL SQLite runtime và bộ nhớ đệm cache
├── README.md                              # Hướng dẫn cài đặt, khởi chạy và kiểm thử (tệp này)
│
├── environments/                          # ⚙️ CẤU HÌNH MÔI TRƯỜNG & ĐÓNG GÓI PYTHON
│   ├── README.md                          # Hướng dẫn thiết lập môi trường chi tiết
│   ├── requirements.txt                   # Thư viện cốt lõi (FastAPI, Pydantic, PyPDF, Google GenAI...)
│   ├── requirements-nllb.txt              # (Tùy chọn) Gói dịch máy cục bộ NLLB-200
│   ├── requirements-nlp-extra.txt         # (Tùy chọn) Công cụ NLP mở rộng
│   ├── pyproject.toml                     # Cấu hình gói smartschedule* & đường dẫn pytest
│   └── .env.example                       # Mẫu cấu hình GEMINI_API_KEY (sao chép thành environments/.env)
│
├── smartschedule/                         # ⭐ MÃ NGUỒN ỨNG DỤNG CHÍNH (Installable Package)
│   ├── main.py                            # CLI & trình khởi chạy máy chủ FastAPI
│   ├── core/                              # Tầng 1–3: models, config, utils, estimate_buffer, calibration,
│   │                                      #          task_tracer, storage (SQLite), ics_importer, controller,
│   │                                      #          cross_week_adapter, overload_triage & solvers/ (6 thuật toán)
│   ├── nlp/                               # Tầng 4A: chat_brain, doc_attachment_parser, parser_controller,
│   │                                      #          context_router, clause_condenser & hybrid_pipeline/
│   ├── api/                               # Tầng 4B: FastAPI (app.py), chat/, biorhythm_advisor, auth,
│   │                                      #          health_v21, v3_services, test_showcase
│   └── ui/                                # Giao diện Web Chat-First (index.html, app.js, js/, css/)
│
├── data/                                  # Bộ dữ liệu mẫu (presets/), kịch bản chuẩn T01–T10 (scenarios/)
│                                          # và dữ liệu hiệu chuẩn (calibration/)
├── tests/                                 # Bộ kiểm thử tự động (clean_runner.py, test_studio.py,
│                                          # ui/, architecture/, logical/, benchmark/, fixtures/)
├── tools/                                 # Script cài đặt (scripts/), benchmarks/ và cổng đánh giá member_eval/
└── v1.0-alpha-plan/
    └── Testing_System/                    # Hệ thống đánh giá tự động 4 Trụ Cột v2.1 & Fuzz Generator
```

---

## 🌟 Tính Năng Cốt Lõi

1. **Giao Diện Chat-First & Lịch Trình Tuần Trực Quan:**
   - Hai luồng hội thoại độc lập giữa **Trợ lý xếp lịch** và khung tinh chỉnh trực tiếp trên **Lịch Trình Tuần**.
   - Hỗ trợ đề xuất 1–3 phương án xếp lịch, kéo thả thủ công 15 phút/ô (Manual Workbench), ghim khóa cố định (`Highlight`), hoàn tác 1 chạm (`Undo`), và đọc tách bước công việc tự động từ tệp `.pdf` / `.md` / `.txt` / `.ics`.
2. **Cá Nhân Hóa Nhịp Sinh Học & Thói Quen Học Tập:**
   - Trắc nghiệm thói quen từng bước bằng ngôn ngữ đời thường, biểu đồ sóng năng lượng 24 giờ, tự động cộng thời gian trừ hao (*Planning Fallacy Buffer*) và nhắc nhở tổng kết Chủ Nhật hằng tuần.
3. **Mô Hình Lưới 672/1344 Slots & 6 Thuật Toán Công Thái Học:**
   - Đảm bảo khóa cứng giấc ngủ ($\ge 6\text{h}$) và lịch cố định, chèn quãng nghỉ phục hồi $15\text{ phút}$ sau phiên học sâu, giới hạn tải nặng mỗi ngày và cảnh báo sớm khi quá tải hạn chót.

---

## 🚀 Hướng Dẫn Cài Đặt, Chạy Ứng Dụng & Kiểm Thử (Từ Thư Mục Gốc)

```powershell
# 1. Cài đặt môi trường ảo .venv (1 chạm trên Windows) hoặc cài thủ công:
.\tools\scripts\setup_env.bat
# (Hoặc cài trực tiếp: pip install -r environments/requirements.txt)

# 2. (Tùy chọn) Bật mô hình AI trực tuyến bằng Gemini API Key:
#    Nếu không cấu hình key, hệ thống vẫn hoạt động đầy đủ nhờ bộ phân tích tiếng Việt cục bộ (Offline Fallback).
Copy-Item environments/.env.example environments/.env
# Mở environments/.env và điền GEMINI_API_KEY=...

# 3. Khởi chạy Web App chính tại http://127.0.0.1:8000 :
python -B -m smartschedule.main --serve

# 4. Chạy bộ Kiểm thử tự động toàn hệ thống:
python -B tests/clean_runner.py --pass
python -B -m pytest -c environments/pyproject.toml v1.0-alpha-plan/Testing_System/tests -q

# 5. (Tùy chọn) Chạy Benchmark đối sánh 6 thuật toán:
python -B tools/benchmarks/benchmark_runner.py
```

---
*Đồ án học phần Tư duy Tính toán (CS252) — Khoa Công nghệ Thông tin, Trường ĐH Khoa học Tự nhiên, ĐHQG-HCM.*
