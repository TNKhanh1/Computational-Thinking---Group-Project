# SmartSchedule — Plan Vibe Code 4 Đợt (Gộp `v1.0-alpha` + Flow Mới)

> **Cách làm (Cách 1 — Vibe cuốn chiếu):** Team 7 người dùng AI vibe code hết → **làm tuần tự từng Đợt (mỗi Đợt AI làm trọn gói cả Backend + Frontend → mở web bấm thử thật + chạy test xanh → merge vào `main` rồi mới sang Đợt tiếp theo)**. Cách này tránh 100% lỗi lệch API/mock giữa các bạn.
> **Nền sẵn có trên `main`:** Wave 1A/1B (`M5`, `M7`, `M4`) đã xong & xanh `274` tests (`39/39` `Testing_System v2.1`).

---

## Phần 1: 4 Đợt Vibe Code Cuốn Chiếu (Làm từ Đợt 1 → Đợt 4)

| Đợt | Mục tiêu | Việc cần nhờ AI làm (BE + FE trọn gói) | Tiêu chí xong (Test thật) |
| :--- | :--- | :--- | :--- |
| **Đợt 1**<br>*(Chốt nền `v1.0-alpha`)* | Khóa bản nộp an toàn chuẩn học thuật CS252 | • Ghép nốt phần còn thiếu của `v1.0-alpha`: phủ định `avoid_windows` + `Pattern->Rule` (`M2`), chat đổi giờ ngủ/thói quen (`M3`), Undo 1 chạm + giữ chat qua `F5` + nút `📎` `.ics/.pdf` + xóa lẻ (`M6`), Onboarding lịch trống tuần này + chỉnh giờ ngủ Settings + phím `Enter` (`M1`), Mobile CSS.<br>• Sửa nốt lỗi tồn `B6`, `B7`, `U1–U6`. | • `clean_runner.py --pass` & `Testing_System 39/39` xanh 100%.<br>• Xong chấm mù 7 người (`:8010`). |
| **Đợt 2**<br>*(Quá khứ, Progress, Nhắc giờ & Thống kê)* | Hoàn thiện vòng đời thực thi & theo dõi task | • **Lịch Quá khứ vs Tương lai:** Task quá khứ đã Finish tự ẩn cho gọn; task quá khứ chưa xác nhận được highlight (bấm vào ra 2 nút *Hoàn thành / Chưa hoàn thành* → xếp bù vào tương lai).<br>• **Thanh bar ẩn góc dưới trái (`^`):** Đếm số task quá khứ chưa xác nhận, bấm `^` bung list để xử lý nhanh.<br>• **Thanh Progress ngày / tuần:** Finish task → cập nhật progress + modify lịch.<br>• **Nhắc nhở:** Báo trước 30 phút & đúng giờ Start (Web Notification + Toast).<br>• **Tab Thống kê:** Danh sách đã xong, chưa xong, tỉ lệ kịp hạn. | • Bấm Finish trên web → ô quá khứ biến mất, thanh Progress nhảy %, Tab Thống kê cập nhật ngay.<br>• Bấm Chưa xong → ô mới tự nhảy vào tương lai. |
| **Đợt 3**<br>*(Chat File/Ảnh → 3 Options & Tab 2 / Split-Merge)* | Luồng lập lịch AI tương tác trực quan (cụm nặng nhất) | • **Upload File + Ảnh trong Chat:** Đọc `.pdf/.md/.txt` + ảnh bài tập (`.png/.jpg`) bằng Gemini Vision.<br>• **So sánh 3 Options:** Hiện 3 mini-calendar cạnh nhau (cell mới tô xanh, cell cũ làm nhạt) + lý do bên dưới mỗi lịch.<br>• **Reject → Tab 2 & Kéo thả:** Reject cả 3 thì đẩy task sang Tab 2; kéo thả qua Tab 1 (đè cell cũ tự đẩy + Undo), click cell trên lịch đẩy về Tab 2, nút *Gợi ý / Hủy*.<br>• **Split / Merge & Copilot `<`:** Bấm cell dài để Split (bội 15p), chọn nhiều cell cùng title để Merge, dùng Chatbox gộp 2 cell khác title thành task mới; nút `<` mở Copilot chỉnh/suggest lại 3 Options. | • Gửi ảnh/file bài tập → ra 3 lịch cạnh nhau.<br>• Reject → kéo tay qua lại được, Split/Merge/Chatbox đổi được lịch thật trên DB. |
| **Đợt 4**<br>*(Settings Trọng số, Quiz & Review 1 tuần)* | Cá nhân hóa & vòng lặp tự học sau 1 tuần | • **Settings Trọng số & Quiz:** Mục *Hồ sơ nhịp sinh học & Trọng số* cho xem/chỉnh trực tiếp hoặc làm bài trắc nghiệm → AI đánh giá & đề xuất trọng số → user sửa tay lại ngay nếu thấy chưa chuẩn.<br>• **Nút Đánh giá lại (chu kỳ 1 tuần báo chấm đỏ):** Mở popup hỏi nhanh khối lượng sáng/chiều/tối → nối `cross_week_adapter.py` + `calibration.py` tính và hiện thay đổi từng trọng số dạng **`+X% / -Y%`**. | • Làm xong Quiz thấy trọng số đổi và áp dụng vào lần xếp lịch mới.<br>• Bấm nút báo đỏ → trả lời popup → hiện rõ bảng `+X% / -Y%`. |

---

## Phần 2: Chia Vai Cho 7 Thành Viên (Kiểu Vibe Code — Không Dẫm Chân Nhau)

Vì cả nhóm đều vibe AI, chia theo **người cầm prompt từng Đợt + người test/làm nội dung + người gác cổng kiểm định** (tránh 7 người cùng prompt 1 lúc vào cùng file):

| Thành viên | Vai trò chính trong 4 Đợt |
| :--- | :--- |
| **M1 · Phạm Đức Minh** *(Leader)* | Giữ nhánh `main`, ghép PR sau mỗi Đợt; cầm prompt AI **Đợt 1 (phần vỏ UI)** & **Đợt 2** (Quá khứ, Progress, bar `^`, nhắc giờ); tổng hợp slide & tag release. |
| **M5 · Lê Tiến Bình** & **M7 · Nguyễn Gia Bảo** | Đã xong lõi Wave 1A; phối hợp cầm prompt AI **Đợt 3** (3 Options, Vision đọc ảnh, Tab 2, Split/Merge, CSS) & fix nhanh `B6`, `B7`. |
| **M6 · Lê Minh Nhật** | Cầm prompt AI phần Chat/Undo/Stats ở **Đợt 1–2** và test UI toàn bộ thao tác kéo thả / so sánh 3 Options. |
| **M2 · Trần Nguyên Khánh** & **M3 · Hoàng Minh Anh** | Cầm prompt AI **Đợt 4** (Quiz nhịp sinh học, Review tuần `+/- %`, lời giải thích lý do 3 Options), soạn bộ câu hỏi trắc nghiệm tiếng Việt tự nhiên & điều phối chấm mù 7 người (`:8010`). |
| **M4 · Nguyễn Trọng Tiến** *(Gác cổng QA)* | Đã xong router Wave 1B; sau **mỗi Đợt** kéo code về chạy bộ test kiểm định, test tay các ca biên để chắc chắn không vỡ tính năng cũ & phụ trách slide §5 Abstraction. |

---

## Phần 3: 4 Luật Bắt Buộc Dán Vào Prompt AI Mỗi Lần Vibe Code

Trước khi bảo AI code bất kỳ Đợt nào, dán kèm 4 dòng này vào cuối prompt:

```text
LUẬT BẮT BUỘC KHI CODE TRONG REPO NÀY:
1. Không sửa smartschedule/core/solvers/* và v1.0-alpha-plan/Testing_System/*.
2. Không xóa các DOM ID có sẵn trong smartschedule/ui/index.html.
3. Nối thật vào API/solver (không viết mock giả); thư viện nặng (Vision/PDF/NLP) phải lazy-import trong hàm để RAM < 350 KB.
4. Code xong tự chạy xanh 3 lệnh sau rồi mới báo xong:
   - python -B tests/clean_runner.py --pass
   - python -B -m pytest -c environments/pyproject.toml v1.0-alpha-plan/Testing_System/tests -q
   - node --check smartschedule/ui/app.js
```

---

## Phần 4: Tham Chiếu Chốt Phương Án

Trước khi chạy AI từ Đợt 2 trở đi, team xem nhanh và chốt bảng `Q1`–`Q8` tại [`app_flow_and_feature_decisions.md`](app_flow_and_feature_decisions.md) (nếu không đổi gì thì dùng mặc định các phương án **Recommended**).
