# ⚡ SmartSchedule — Trợ Lý Xếp Lịch Học Tập Thông Minh (Chat-First AI Scheduler)

Đồ án môn học **Tư duy Tính toán (CS252)** — Chương trình Tiên tiến (APCS), Khoa Công nghệ Thông tin, Trường Đại học Khoa học Tự nhiên, ĐHQG-HCM (FIT-HCMUS).

---

## 1. Thông Tin Nhóm & Thành Viên

- **Tên nhóm:** Group 03 (*The Seven Dwarfs*)
- **Đề tài:** **SmartSchedule** — Hệ thống lập lịch học tập cá nhân hóa kết hợp ràng buộc công thái học và giao diện hội thoại thông minh

| Vai trò | Họ và Tên | MSSV | Email |
| :--- | :--- | :---: | :--- |
| **Leader** | Phạm Đức Minh | `25125028` | `pdminh2523@apcs.fitus.edu.vn` |
| **Thinker 1** | Trần Nguyên Khánh | `25125019` | `tnkhanh2527@apcs.fitus.edu.vn` |
| **Thinker 2** | Hoàng Minh Anh | `25125001` | `hmanh2503@apcs.fitus.edu.vn` |
| **Thinker 3** | Nguyễn Trọng Tiến | `25125037` | `nttien2530@apcs.fitus.edu.vn` |
| **Builder 1** | Lê Tiến Bình | `25125007` | `ltbinh2520@apcs.fitus.edu.vn` |
| **Builder 2** | Lê Minh Nhật | `25125032` | `lmnhat2532@apcs.fitus.edu.vn` |
| **Builder 3** | Nguyễn Nguyễn Gia Bảo | `25125006` | `nngbao2508@apcs.fitus.edu.vn` |

---

## 2. Giới Thiệu Sơ Bộ Về Ứng Dụng

**SmartSchedule** là ứng dụng lập lịch học tập thông minh dành cho sinh viên đại học, giúp khắc phục tình trạng ước lượng thiếu thời gian (*Planning Fallacy*), dồn bài sát hạn chót và xếp lịch chồng chéo lên giờ ngủ hoặc giờ học cố định:

- **Giao diện Chat-First tự nhiên:** Sinh viên trò chuyện bằng tiếng Việt đời thường tại màn hình **Trợ lý xếp lịch** hoặc khung **Trợ lý tinh chỉnh** bên phải **Lịch Trình Tuần** (2 luồng hội thoại độc lập) thay vì phải điền các biểu mẫu kỹ thuật phức tạp.
- **Lưới thời gian 15 phút & 6 Thuật toán Công thái học:** Chia tuần thành `672` ô (7 ngày) hoặc `1344` ô (14 ngày) cùng 6 bộ giải (`SCORED_GREEDY`, `HYBRID_ALNS`, `BACKTRACK`, `EDF`, `LST`, `WSPT`). Ứng dụng khóa cứng giờ ngủ ($\ge 6\text{h}$/đêm) và lịch cố định, tự động chèn quãng nghỉ phục hồi $15\text{ phút}$ sau ca học dài và giới hạn số phiên nặng mỗi ngày.
- **Cá nhân hóa Nhịp sinh học & Tự trừ hao thời gian:** Trắc nghiệm thói quen ngắn gọn cùng biểu đồ năng lượng 24 giờ giúp ưu tiên bài khó vào khung giờ tỉnh táo nhất và tự động cộng khoảng đệm thời gian theo thói quen thực tế.
- **Đề xuất phương án, Kéo thả thủ công & Đọc tài liệu đính kèm:** Đưa ra 1–3 phương án xếp lịch trực quan kèm hoàn tác 1 chạm (`Undo`), hỗ trợ bảng kéo thả thủ công (Manual Workbench), nhập thời khóa biểu `.ics` và tự động đọc tách các bước công việc từ tệp đề bài `.pdf`, `.md`, `.txt`.

---

## 3. Hướng Dẫn Cài Đặt (Setup) & Gắn API Key

### 3.1. Yêu cầu hệ thống
- **Python:** Phiên bản **`3.10` trở lên** (khuyến nghị Python `3.11` hoặc `3.12`), đã tích chọn *Add Python to PATH*.
- Thực hiện các lệnh dưới đây tại **thư mục gốc của dự án** (`Computational-Thinking---Group-Project/`).

### 3.2. Cài đặt thư viện môi trường
- **Cách 1 — Cài đặt tự động 1 chạm trên Windows:**
  ```powershell
  .\tools\scripts\setup_env.bat
  ```
- **Cách 2 — Cài đặt thủ công bằng Terminal (Windows / macOS / Linux):**
  ```powershell
  python -m venv .venv

  # Kích hoạt môi trường ảo trên Windows (PowerShell):
  .\.venv\Scripts\Activate.ps1
  # (Trên macOS / Linux: source .venv/bin/activate)

  pip install -r environments/requirements.txt
  ```

### 3.3. Cài đặt API Key cho AI Chatbot vào ứng dụng
Ứng dụng hỗ trợ gắn khóa API của **Google Gemini** (lấy miễn phí tại https://aistudio.google.com/apikey) hoặc **DeepSeek** theo **1 trong 2 cách** sau:

- **Cách A — Dán trực tiếp ngay trên Giao diện Web (Khuyên dùng):**
  1. Khởi chạy ứng dụng và mở trình duyệt (xem mục 4 bên dưới).
  2. Nhấn vào biểu tượng **⚙️ (Cài đặt)** ở góc trên bên phải màn hình.
  3. Tại mục **🤖 AI Chatbot (Gemini / DeepSeek)**, chọn nhà cung cấp (`Gemini (Google AI Studio)` hoặc `DeepSeek`).
  4. Dán mã API Key vào ô nhập và bấm **Lưu Key** — ứng dụng sẽ tự động xác thực, lưu cấu hình vào `environments/.env` và kích hoạt ngay lập tức.

- **Cách B — Cấu hình sẵn qua tệp `environments/.env`:**
  1. Sao chép tệp mẫu `environments/.env.example` thành `environments/.env`:
     ```powershell
     Copy-Item environments/.env.example environments/.env
     ```
  2. Mở tệp `environments/.env` và điền khóa API tương ứng của bạn:
     ```env
     GEMINI_API_KEY=AIzaSy...
     ```
     *(Hoặc điền `DEEPSEEK_API_KEY=sk-...` và đổi `LLM_PROVIDER=deepseek` nếu sử dụng DeepSeek).*

---

## 4. Hướng Dẫn Khởi Chạy Ứng Dụng (Cách Chạy)

Tại thư mục gốc của dự án, bạn có thể khởi chạy ứng dụng bằng một trong hai cách:

- **Cách 1 — Khởi chạy nhanh 1 chạm trên Windows** *(tự động bật server và mở trình duyệt)*:
  ```powershell
  .\tools\scripts\run_app.bat
  ```

- **Cách 2 — Khởi chạy bằng lệnh Python trong Terminal** *(trên Windows / macOS / Linux)*:
  ```powershell
  python -B -m smartschedule.main --serve
  ```

Sau khi máy chủ khởi động, mở trình duyệt Web và truy cập địa chỉ:
👉 **`http://127.0.0.1:8000`**

*(Mặc định ứng dụng chạy ở cổng `8000`; nếu muốn đổi sang cổng khác, dùng tham số `--port`, ví dụ: `python -B -m smartschedule.main --serve --port 8080`).*

---

## 5. Tổng Quan Cấu Trúc Thư Mục

```text
Computational-Thinking---Group-Project/
├── .gitignore                             # Quy tắc loại trừ .env, CSDL tạm và bộ nhớ đệm cache
├── README.md                              # Tài liệu hướng dẫn cài đặt & chạy ứng dụng (tệp này)
│
├── smartschedule/                         # ⭐ MÃ NGUỒN ỨNG DỤNG CHÍNH
│   ├── main.py                            # Điểm khởi chạy máy chủ Web FastAPI (--serve) & CLI
│   ├── core/                              # Tầng lõi: mô hình dữ liệu, lưới 672/1344 ô, bộ đệm thời gian,
│   │   │                                  #           lưu trữ SQLite, nhập/xuất .ics và điều phối lịch
│   │   └── solvers/                       # 6 thuật toán xếp lịch (EDF, LST, WSPT, Backtrack, Greedy, ALNS)
│   ├── nlp/                               # Điều phối AI Chatbot, phân tích ngôn ngữ & bóc tách tệp .pdf/.md/.txt
│   ├── api/                               # Máy chủ FastAPI, điểm cuối Chatbot & cố vấn nhịp sinh học
│   └── ui/                                # Giao diện Web người dùng (HTML, CSS, các module ES6 JS)
│
├── data/                                  # Dữ liệu đầu vào chuẩn của ứng dụng
│   ├── presets/                           # Hồ sơ tuần mẫu và tệp thời khóa biểu .ics mẫu
│   ├── scenarios/                         # Các kịch bản dữ liệu mẫu (T01 – T10)
│   └── calibration/                       # Tham số hiệu chuẩn hệ số thời gian mặc định
│
├── environments/                          # Cấu hình cài đặt môi trường & khóa API
│   ├── requirements.txt                   # Danh sách thư viện Python cốt lõi
│   ├── requirements-nllb.txt              # Gói thư viện dịch máy bổ sung
│   ├── requirements-nlp-extra.txt         # Công cụ NLP bổ trợ
│   ├── pyproject.toml                     # Cấu hình đóng gói module Python
│   └── .env.example                       # Tệp mẫu khai báo API Key (GEMINI_API_KEY / DEEPSEEK_API_KEY)
│
├── tests/                                 # Bộ kiểm thử tự động các tầng giao diện, kiến trúc & logic
├── tools/                                 # Tệp .bat cài đặt & khởi chạy nhanh ứng dụng (tools/scripts/)
└── v1.0-alpha-plan/
    └── Testing_System/                    # Module đánh giá chất lượng lịch trình 4 trụ cột
```
