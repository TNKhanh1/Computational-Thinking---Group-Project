# ⚡ SmartSchedule — Trợ Lý Xếp Lịch Học Tập Thông Minh (Chat-First AI Scheduler)

Đồ án môn học **Tư duy Tính toán (CS252)** — Chương trình Tiên tiến (APCS), Khoa Công nghệ Thông tin, Trường Đại học Khoa học Tự nhiên, ĐHQG-HCM (FIT-HCMUS).

---

## 1. Thông Tin Nhóm & Thành Viên

- **Tên nhóm:** Group 03 (*The Seven Dwarfs*)
- **Đề tài:** **SmartSchedule** — Hệ thống lập lịch học tập cá nhân hóa kết hợp ràng buộc công thái học và giao diện hội thoại thông minh

| Vai trò | Họ và Tên | MSSV | Email | Phụ trách chính |
| :--- | :--- | :---: | :--- | :--- |
| **Leader** | Phạm Đức Minh | `25125028` | `pdminh2523@apcs.fitus.edu.vn` | Điều phối kỹ thuật, thiết kế hiệu chuẩn & benchmark, tích hợp hệ thống |
| **Thinker 1** | Trần Nguyên Khánh | `25125019` | `tnkhanh2527@apcs.fitus.edu.vn` | Mô hình hóa bài toán xếp lịch, hàm mục tiêu năng lượng sinh học & chấm điểm |
| **Thinker 2** | Hoàng Minh Anh | `25125001` | `hmanh2503@apcs.fitus.edu.vn` | Tổng hợp nghiên cứu hành vi, hệ số trừ hao *Planning Fallacy*, xử lý quá tải |
| **Thinker 3** | Nguyễn Trọng Tiến | `25125037` | `nttien2530@apcs.fitus.edu.vn` | Quy trình xử lý ngôn ngữ tự nhiên (NLP), đặc tả ràng buộc & hệ mã chẩn đoán |
| **Builder 1** | Lê Tiến Bình | `25125007` | `ltbinh2520@apcs.fitus.edu.vn` | Bộ giải thuật toán cốt lõi (Solvers), `LocalRepairEngine`, thích nghi xuyên tuần |
| **Builder 2** | Lê Minh Nhật | `25125032` | `lmnhat2532@apcs.fitus.edu.vn` | Backend FastAPI, giao diện Web, lưu trữ SQLite, nhập/xuất lịch `.ics`/`.csv` |
| **Builder 3** | Nguyễn Nguyễn Gia Bảo | `25125006` | `nngbao2508@apcs.fitus.edu.vn` | Hệ thống kiểm thử tự động, máy chấm độc lập `Testing_System`, phân rã tài liệu |

---

## 2. Giới Thiệu Sơ Bộ Về Ứng Dụng

**SmartSchedule** là ứng dụng lập lịch học tập dành cho sinh viên đại học, giải quyết tình trạng ước lượng thiếu thời gian (*Planning Fallacy*), dồn việc sát hạn chót và xếp lịch chồng chéo lên giờ ngủ hoặc giờ học cố định:

- **Giao diện Chat-First tự nhiên:** Thay vì bắt người dùng điền hàng loạt biểu mẫu kỹ thuật phức tạp, sinh viên chỉ cần trò chuyện bằng tiếng Việt đời thường ở màn hình **Trợ lý xếp lịch** hoặc thanh **Trợ lý tinh chỉnh** ngay cạnh **Lịch Trình Tuần** (2 luồng hội thoại độc lập).
- **Lưới thời gian 15 phút & 6 Thuật toán Công thái học:** Chia tuần thành `672` ô (7 ngày) hoặc `1344` ô (14 ngày), triển khai 6 bộ giải (`SCORED_GREEDY`, `HYBRID_ALNS`, `BACKTRACK`, `EDF`, `LST`, `WSPT`). Hệ thống khóa cứng giờ ngủ ($\ge 6\text{h}$/đêm) và lịch học trên trường, tự động chèn quãng nghỉ phục hồi $15\text{ phút}$ sau ca học dài và giới hạn số phiên nặng mỗi ngày.
- **Cá nhân hóa Nhịp sinh học & Tự trừ hao thời gian:** Trắc nghiệm thói quen ngắn gọn cùng biểu đồ năng lượng 24 giờ giúp ưu tiên bài khó vào khung giờ tỉnh táo nhất và tự động cộng khoảng đệm thời gian theo thói quen thực tế.
- **Đề xuất phương án, Kéo thả thủ công & Đọc tài liệu đính kèm:** Đưa ra 1–3 phương án xếp lịch trực quan kèm hoàn tác 1 chạm (`Undo`), hỗ trợ bảng kéo thả thủ công (Manual Workbench), nhập thời khóa biểu `.ics` và tự động đọc tách các bước công việc từ tệp đề bài `.pdf`, `.md`, `.txt`.

---

## 3. Hướng Dẫn Cài Đặt (Setup)

### Yêu cầu hệ thống
- **Python:** Phiên bản **`3.10` trở lên** (khuyến nghị Python `3.11` hoặc `3.12`), đã tích chọn *Add Python to PATH*.
- Tất cả các lệnh bên dưới đều chạy tại **thư mục gốc của dự án** (`Computational-Thinking---Group-Project/`).

### Cách 1: Cài đặt tự động 1 chạm (Dành cho Windows)
Chạy tệp cài đặt tự động (tự tạo môi trường ảo `.venv` và cài toàn bộ thư viện cần thiết):
```powershell
.\tools\scripts\setup_env.bat
```

### Cách 2: Cài đặt thủ công bằng Terminal (Windows / macOS / Linux)
```powershell
# 1. Tạo và kích hoạt môi trường ảo .venv
python -m venv .venv

# Trên Windows (PowerShell):
.\.venv\Scripts\Activate.ps1
# (Trên macOS / Linux: source .venv/bin/activate)

# 2. Cài đặt danh sách thư viện cốt lõi
pip install -r environments/requirements.txt
```

### Cấu hình AI API Key (Tùy chọn — Không bắt buộc)
- **Chế độ mặc định (Offline Fallback):** Nếu **không có API key**, ứng dụng vẫn chạy đầy đủ 100% tính năng nhờ bộ phân tích ngôn ngữ tiếng Việt tất định cục bộ.
- **Bật mô hình AI trực tuyến (Gemini / DeepSeek):** Sao chép tệp mẫu rồi điền khóa API của bạn (hoặc dán trực tiếp trong mục **Cài đặt ⚙️** trên giao diện Web):
  ```powershell
  Copy-Item environments/.env.example environments/.env
  # Mở tệp environments/.env và điền GEMINI_API_KEY=...
  ```

---

## 4. Hướng Dẫn Khởi Chạy (Cách Chạy)

### 4.1. Khởi chạy Giao diện Web chính (Khuyên dùng)
- **Cách nhanh nhất trên Windows** *(tự mở trình duyệt tại `http://127.0.0.1:8000`)*:
  ```powershell
  .\tools\scripts\run_app.bat
  ```
- **Hoặc khởi chạy trực tiếp bằng lệnh Python** *(trên mọi hệ điều hành)*:
  ```powershell
  python -B -m smartschedule.main --serve
  ```
  Sau khi máy chủ chạy, mở trình duyệt truy cập địa chỉ: **`http://127.0.0.1:8000`**

### 4.2. Chạy bằng Giao diện Dòng lệnh (CLI) & Xuất tệp lịch
Bạn có thể chạy trực tiếp bộ giải trên dữ liệu mẫu (`minh`, `lan`) hoặc kịch bản chuẩn (`T01`–`T10`) và xuất kết quả ra `.ics` / `.csv` / `.json`:
```powershell
# Giải lịch mẫu bằng thuật toán công thái học SCORED_GREEDY
python -B -m smartschedule.main --preset minh --solver SCORED_GREEDY

# Chạy kịch bản kiểm thử T01 kèm kiểm tra tính tất định 3 lần liên tiếp (SHA-256)
python -B -m smartschedule.main --scenario T01 --solver SCORED_GREEDY --check-determinism

# Xuất lịch trình ra tệp lịch chuẩn iCalendar (.ics)
python -B -m smartschedule.main --preset minh --solver SCORED_GREEDY --export-ics schedule_minh.ics
```

### 4.3. Chạy Bộ Kiểm Thử Tự Động & Benchmark
```powershell
# 1. Chạy toàn bộ bộ kiểm thử hệ thống (UI, Kiến trúc, Logic & Kịch bản T01-T10)
python -B tests/clean_runner.py --pass

# 2. Chạy bộ chấm điểm tự động 4 Trụ Cột độc lập (Testing_System)
python -B -m pytest -c environments/pyproject.toml v1.0-alpha-plan/Testing_System/tests -q

# 3. (Tùy chọn) Mở cửa sổ giao diện Test Studio trực quan trên Desktop
.\tools\scripts\run_test_studio.bat
```

---

## 5. Tổng Quan Cấu Trúc Thư Mục

```text
Computational-Thinking---Group-Project/
├── .gitignore                             # Quy tắc loại trừ .env, CSDL tạm và bộ nhớ đệm cache
├── README.md                              # Tài liệu hướng dẫn tổng quan của dự án (tệp này)
│
├── smartschedule/                         # ⭐ MÃ NGUỒN ỨNG DỤNG CHÍNH
│   ├── main.py                            # Điểm vào CLI & khởi chạy máy chủ Web FastAPI (--serve)
│   ├── core/                              # Tầng lõi: mô hình dữ liệu, lưới 672/1344 ô, bộ đệm thời gian,
│   │   │                                  #           lưu trữ SQLite, nhập/xuất .ics và điều phối lịch
│   │   └── solvers/                       # 6 thuật toán xếp lịch (EDF, LST, WSPT, Backtrack, Greedy, ALNS)
│   ├── nlp/                               # Xử lý ngôn ngữ tự nhiên tiếng Việt & bóc tách tệp .pdf/.md/.txt
│   ├── api/                               # Máy chủ FastAPI, luồng xử lý Chatbot, cố vấn nhịp sinh học
│   └── ui/                                # Giao diện Web người dùng (HTML, CSS, các module ES6 JS)
│
├── data/                                  # Dữ liệu đầu vào chuẩn của ứng dụng
│   ├── presets/                           # Hồ sơ tuần mẫu (Minh, Lan, tệp .ics mẫu)
│   ├── scenarios/                         # 10 kịch bản chuẩn kiểm chứng biên (T01 – T10)
│   └── calibration/                       # Tham số hiệu chuẩn hệ số thời gian mặc định
│
├── environments/                          # Cấu hình cài đặt môi trường
│   ├── requirements.txt                   # Danh sách thư viện Python cốt lõi
│   ├── requirements-nllb.txt              # (Tùy chọn) Thư viện dịch máy offline
│   ├── requirements-nlp-extra.txt         # (Tùy chọn) Công cụ NLP bổ trợ
│   ├── pyproject.toml                     # Cấu hình đóng gói module & đường dẫn kiểm thử pytest
│   └── .env.example                       # Tệp mẫu khai báo biến môi trường API key
│
├── tests/                                 # Bộ kiểm thử tự động phân theo 4 tầng
│   ├── clean_runner.py                    # Trình chạy kiểm thử tổng hợp có báo cáo trực quan
│   ├── test_studio.py                     # Giao diện cửa sổ kiểm thử trực quan (Tkinter GUI)
│   ├── ui/                                # Kiểm thử hợp đồng giao diện & điểm cuối Web
│   ├── architecture/                      # Kiểm thử tính phân tầng, bất biến bộ nhớ & khóa lưới
│   ├── logical/                           # Kiểm thử logic thuật toán, NLP, Chatbot & các trường hợp biên
│   └── benchmark/                         # Kiểm thử ràng buộc và kịch bản chuẩn T01–T10
│
├── tools/                                 # Công cụ hỗ trợ vận hành & đánh giá
│   ├── scripts/                           # Các tệp .bat cài đặt & chạy nhanh 1 chạm trên Windows
│   ├── benchmarks/                        # Công cụ đo lường hiệu năng đối sánh các thuật toán
│   └── member_eval/                       # Cổng đánh giá mù đối chiếu chất lượng lịch trình
│
└── v1.0-alpha-plan/
    └── Testing_System/                    # Module đánh giá độc lập 4 trụ cột & bộ sinh dữ liệu ngẫu nhiên (Fuzz)
```
