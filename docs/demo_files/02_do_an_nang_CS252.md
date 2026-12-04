# ĐỒ ÁN MÔN HỌC CS252 — TƯ DUY TÍNH TOÁN (BÀI TẬP NẶNG / PHỨC TẠP)

> **Lưu ý sinh viên ghi chú:** Sinh viên dự kiến tự làm toàn bộ đồ án này trong **1 tiếng** tối nay trước khi ngủ.

## Yêu cầu kỹ thuật bắt buộc (Cần tập trung cao - Cognitive Load 3)
1. **Phân tích đề bài & thiết kế lược đồ dữ liệu lưới 15 phút (`TimeGrid` 672 slots):**
   - Đọc kỹ đặc tả, thiết kế các ràng buộc cứng (giấc ngủ >= 6h, đệm thức dậy 15p, sự kiện cố định) và vòng lặp 24h xuyên nửa đêm.
   - Độ phức tạp: Trung bình - Khó (~60 phút).
2. **Cài đặt bộ giải Heuristic + ALNS (`Hybrid ALNS` & `Scored Greedy`):**
   - Viết hàm mục tiêu khớp nhịp sinh học (`Energy Matching`), phạt chuyển ngữ cảnh (`Task Switching`), và cơ chế phá hủy/tái tạo cục bộ khi gặp sự cố đột xuất.
   - Độ phức tạp: Rất khó, đòi hỏi tư duy thuật toán sâu (~150 phút).
3. **Xây dựng DAG Dependency & Kiểm tra chu trình + Chống quá tải (`Overload Triage`):**
   - Ràng buộc bước 1 phải chạy trước bước 2, phát hiện chu trình phụ thuộc và gợi ý cắt giảm khi thiếu giờ.
   - Độ phức tạp: Khó (~90 phút).
4. **Viết bộ test kiểm thử 10 kịch bản & Xuất báo cáo kỹ thuật:**
   - Chạy `pytest` kiểm tra toàn bộ edge cases và tổng hợp bảng đối chiếu kết quả 6 thuật toán.
   - Độ phức tạp: Trung bình (~60 phút).

**Hạn nộp cứng:** 22:00 Chủ Nhật tuần tới (cho phép xếp sang cửa sổ 14 ngày nếu tuần này kín).
