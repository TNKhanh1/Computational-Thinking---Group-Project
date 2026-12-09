[← Phần 5: Trợ lý Chat AI, Intents & Gatekeepers](./05_chat_agent_intents_gatekeepers.md) | [Mục lục (README.md)](./README.md) | [Phần 7: Đường ống NLP, LLM & Hybrid Pipeline →](./07_nlp_llm_attachments_hybrid.md)

# Phần 6: Core Scheduling Engine, Mô hình Dữ liệu, 6 Thuật toán & Lưu trữ

Nguồn chính: toàn bộ 25 file trong `smartschedule/core/` (`models.py`, `config.py`, `utils.py`, `grid_manager.py`, `controller.py`, `storage.py`, `exporter.py`, `ics_importer.py`, `metrics.py`, `calibration.py`, `estimate_buffer.py`, `overload_triage.py`, `cross_week_adapter.py`, `student_simulator.py`, `task_tracer.py`) và `smartschedule/core/solvers/` (`registry.py`, `base_solver.py`, `ergonomic_engine.py`, `greedy_edf.py`, `greedy_wspt.py`, `greedy_lst.py`, `scored_greedy.py`, `backtracking.py`, `hybrid_alns.py`, `local_repair.py`).

---

## 1. Mô hình Dữ liệu, Cấu hình & Lưới Thời gian 15 Phút

### 1.1 15 Mô hình Dữ liệu (`models.py`) & Cấu hình (`config.py`)
- **Hằng số chuẩn**: `WORK_RHYTHM_BOUNDS` (`LIGHT: 30–45p`, `BALANCED: 45–90p`, `FLOW: 60–120p`), `GRADE_WEIGHT_TO_PRIORITY` (`30+: 5`, `20-29: 4`, `10-19: 3`, `<10: 2`, `none: 1`), `EFFORT_TO_LOAD` (`DEEP: 3`, `MEDIUM: 2`, `LIGHT: 1`), và `CIRCADIAN_PROFILE_DEFAULTS` (4 buổi `morning/afternoon/evening/night` cho `MORNING`, `AFTERNOON`, `EVENING`, `BALANCED`).
- **Các thực thể chính**:
  - `SleepSchedule`: giờ ngủ/dậy mặc định `23:30–06:30`, `is_hard_lock=True`, `wake_up_buffer_min=15` (0–60p).
  - `FixedEvent`: hỗ trợ 1 thứ, chuỗi cách phẩy, mảng thứ hoặc `"ALL"`.
  - `PersonalHabit`: buổi ưu tiên, `frequency_per_week` (1–7), `duration_min` (≥15), `cognitive_load` (1–3), `avoid_days`.
  - `CircadianEnergyProfile`: 4 mức buổi + tùy chỉnh từng giờ `hourly_levels[0..23]` (`1..3`).
  - `CommitmentsProfile`: `planning_week_start`, `now`, `estimate_habit`, `focus_preference`, `buffer_mode`, `alpha_light`, `alpha_heavy`, `horizon_days` (7–14), các trường quiz (`default_work_rhythm`, `pacing_style`, `recovery_style`, `late_evening_energy`, `bio_quiz_meta` tự đồng bộ hai chiều).
  - `Task` & `TaskAttachment`: hỗ trợ cả schema Baseline lẫn Improve Plan §7; tự bật `is_splittable=True` khi `duration_min > max_chunk_min` (nếu không khóa); giữ `start_after`, `depends_on`, `preferred_window`, `avoid_windows`, `avoid_days`, `max_days_span`, `target_chunk_count`, `buffer_mode` (`HABIT`/`COGNITIVE_LOAD`/`NONE`), `attachments`.
  - `TaskChunk`, `ScheduleBlock` (gồm `state`: `ACCEPTED | PROPOSED | PINNED | DONE`, `reasons`, `allowed_starts`), `OverloadReport`, `ScheduleSummary`, `ScheduleOutput`, `DisruptionEvent`, `RepairChange`, `RepairOutput`.
- **Tham số hành vi (`config.py`)**: `ALPHA_LIGHT_DEFAULT=1.20`, `ALPHA_HEAVY_DEFAULT=1.35`, `MAX_DEEP_WORK_MIN=90`, `MANDATORY_REST_SLOTS=1` (15p), `CATEGORY_BATCH_BONUS=0.35`, `CONTEXT_SWITCH_PENALTY=0.25`, `DEAD_ZONE_MAX_SLOTS=1`, `MIN_SLEEP_HOURS=6` (24 slot), `WAKE_UP_BUFFER_MIN=15`, `GAMMA_URGENCY_HOURS=24.0`, `STABILITY_TARGET_PCT=90.0`, trần công thái học (`2` việc nặng/ngày, `540p` mềm / `600p` cứng/ngày, chuỗi `120p` mềm / `180p` cứng, giãn cách `30p` giữa 2 việc nặng, cửa sổ nhồi nhét `10h` cuối), và ngân sách thời gian cho Greedy (`0.35s`), Backtracking (`3000` nút / `0.55s`), ALNS (`80` vòng / `0.65s`).

### 1.2 Tiện ích Thời gian (`utils.py`) & Lưới Rời rạc `TimeGridManager` (`grid_manager.py`)
- **Lưới 15 phút (`UTC+7`)**: `96 slot/ngày`, `672 slot/tuần` (tối đa `1344 slot` cho 14 ngày); nhận diện bí danh thứ song ngữ Anh–Việt (`t2–t7`, `thứ hai–chủ nhật`, `next monday..sunday`).
- **6 Trạng thái slot**: `FREE`, `SLEEP`, `WAKE_BUFFER`, `OCCUPIED:<event_id>`, `BLOCK:<task_id>`, `REST` (`REST:DEAD_ZONE` cho khe `<30p`, `REST:BREAK:<task_id>` cho nghỉ 15p sau phiên sâu).
- **Ràng buộc cứng được cưỡng chế 100%**:
  - **H1**: không đè lên `OCCUPIED` (hỗ trợ sự kiện qua đêm; `DISRUPTION` chỉ nằm ở tuần 1 còn lịch cố định lặp sang tuần 2).
  - **H2 / Pattern 6**: luôn khóa ngủ sinh học tối thiểu `≥ 6 giờ` (24 slot/đêm) kể cả khi tắt `is_hard_lock`.
  - **H2B**: khoảng đệm 15p ngay sau thức dậy (`WAKE_BUFFER`) chặn xếp việc học (nhưng vẫn nhường cho lịch cố định).
  - **H3**: không chồng chéo giữa các khối học.
  - **H4**: `end_slot <= deadline_slot`.
  - **H5**: `start_slot >= max(now, start_after, prereq_ends)`.
- **Chẩn đoán vi phạm (`explain_violation`)**: trả về mã cấu trúc `OUT_OF_BOUNDS`, `H5_DEPENDENCY_OR_PAST`, `H4_DEADLINE_VIOLATION`, `H2_SLEEP_VIOLATION`, `H2B_WAKE_BUFFER_VIOLATION`, `H1_COMMITMENT_OVERLAP`, `H3_TASK_OVERLAP`.

---

## 2. Bộ điều phối `ScheduleController` (`controller.py`)

- **Pipeline `solve_schedule`**: mở rộng `PersonalHabit` (trải đều các ngày còn lại không bị tránh) → áp dụng đệm ước lượng (`apply_estimate_buffer`) & chuẩn hóa chia nhỏ sau buffer → áp dụng `default_work_rhythm` → giải bằng solver → khử trùng `block_id` → gắn lý do `ESTIMATE_BUFFER` → làm giàu gợi ý quá tải (`OverloadTriageEngine`).
- **Tự leo thang (`solve_adaptive`)**: chạy `SCORED_GREEDY` mặc định; nếu còn việc chưa xếp và không phải thiếu sức chứa cứng (`shortage_minutes <= 120`), tự chạy thêm `HYBRID_ALNS` và nhận kết quả mới nếu xếp được nhiều việc hơn hoặc đạt hạn cao hơn.
- **Các nghiệp vụ bổ sung**:
  - `build_empty_current_week_profile`: dựng hồ sơ tuần hiện tại (Thứ 2 `00:00+07:00`) có sàn ngủ 6h.
  - `verify_determinism`: chạy 3 lần đối chiếu trùng khớp 100% mã băm SHA-256.
  - `compute_schedule_insights`: tính `peak_match_rate_pct`, `deep_peak_match_pct`, `avg_energy_level`, `context_switches`, `batched_pairs`.
  - `compare_algorithms` & `compare_repair_modes`: so sánh đối đầu hai thuật toán hoặc `LOCAL_INSERTION` vs `FULL_REBUILD`.
  - `validate_manual_move` & `suggest_block_moves` (tìm tối đa 3–6 khung giờ trống dời phiên 2 tầng: Tier-1 trống hoàn toàn + Tier-2 thăm dò đẩy khối không ghim qua `solve_adaptive`).
  - `handle_task_overrun` & `preview_overload_resolution` (mô phỏng What-If trả về khối `PROPOSED`).

---

## 3. Toàn bộ 6 Thuật toán Xếp lịch & Động cơ Công thái học

### 3.1 Sáu Thuật toán trong `SOLVER_REGISTRY` (`registry.py`)
1. **`EDF` (`GreedyEDFSolver`, `greedy_edf.py`)**: baseline mù năng lượng, sắp hạn chót sớm nhất trước, First-Fit, 2 tầng (`Tier 0` có nghỉ 15p → `Tier 1 Sprint` bỏ nghỉ nếu cứu được thêm việc).
2. **`WSPT` (`GreedyWSPTSolver`, `greedy_wspt.py`)**: mù năng lượng (bất biến Q10), sắp theo quy tắc Smith `-(priority+1)/duration`, fallback quá tải + sàn First-Fit + đánh bóng 1 lượt.
3. **`LST` (`GreedyLSTSolver`, `greedy_lst.py`)**: mù năng lượng (Q10), tính lại Dynamic Least Slack Time ở từng bước + cứu hộ chia tách & Kempe ejection + đánh bóng 1 lượt.
4. **`SCORED_GREEDY` (`ScoredGreedySolver`, `scored_greedy.py` — Mặc định sản xuất)**: nhận biết nhịp sinh học, danh mục đa chiến lược (`edf_ergonomic`, `heavy_peak_first`, `dag_slack_urgency` hoặc `overload_knapsack` khi `ρ > 1`), dừng sớm nếu đạt khóa hoàn hảo, sàn First-Fit, đánh bóng 3 lượt (`0.42s`); đồng thời cung cấp công thức Urgency hàm mũ `exp(-slack/24h) * priority`.
5. **`BACKTRACK` (`BacktrackingSolver`, `backtracking.py`)**: nhận biết nhịp sinh học, khởi động ấm từ portfolio rồi chạy **Branch-and-Bound DFS** trên trạng thái sống (tối đa 16 việc đơn chunk, `3000` nút, tỉa nhánh, `0.52s`) + đánh bóng 2 lượt.
6. **`HYBRID_ALNS` (`HybridALNSSolver`, `hybrid_alns.py`)**: nhận biết nhịp sinh học, portfolio 4 chiến lược + **ALNS tất định** (seed cố định `20261120`, 80 vòng, `0.65s`) + đánh bóng 3 lượt.

### 3.2 Lớp nền `BaseScheduler` (`base_solver.py`) & Động cơ Công thái học (`ergonomic_engine.py`)
- **`BaseScheduler`**: mở rộng cửa sổ 7→14 ngày, chia chunk đồng đều không vượt `max_chunk_min`, **cô lập vòng lặp DAG bằng DFS 3 màu** (`CIRCULAR_DEPENDENCY` / `MISSING_PREREQUISITE`), phát hiện quá hạn (`DEADLINE_IN_PAST`), kiểm tra sức chứa toán học (`CAPACITY_SHORTAGE`), khóa pin trước, và xuất mã lý do giải thích (`BEFORE_DEADLINE`, `ENERGY_MATCH`, `ENERGY_FALLBACK`, `AFTER_PREREQ`, `ESTIMATE_BUFFER`, `BREAK_AFTER`, `BATCHED_CATEGORY`, `CRUNCH_RELAXED`).
- **Động cơ Công thái học (`ergonomic_engine.py`, dùng chung cho 5 solver nâng cao)**:
  - Tiền tính tổng tiền tố O(1) (`pref_free`, `pref_peak`, `pref_tod_sin/cos`...) và lan truyền biên DAG (`eff_earliest`, `eff_deadline`, `descendant_count`).
  - **15 thành phần chấm điểm ứng viên**: khớp nhịp sinh học & giữ chỗ giờ vàng (`E=3`) cho việc `L3`, nghỉ bắt buộc 15p sau `L3`/`≥90p`, đệm sau lớp dài `≥90p` (15p hoặc 60p), trần 2 việc nặng/ngày, trần tổng tải ngày `540p`/`600p`, trần chuỗi `load ≥ 2` (`120p`/`180p`), giãn cách `30p` giữa 2 việc nặng, chống kẹp bữa ăn (`Meal-L2 Sandwich Guard`), phạt chuyển ngữ cảnh & thưởng gom danh mục, khoảng đệm chịu sốc **`+25%` (`Shock@+25%`)**, tránh buổi `avoid_windows` & chống trùng thói quen trong ngày, chống nhồi nhét 10h cuối & chống trì hoãn khởi động việc nặng, cân bằng độ lệch chuẩn tải ngày (`TStd`), và giảm **Social Jetlag vòng tròn (`SJL`)**.
  - **Hàm mục tiêu từ điển 27 phần tử (`evaluate_state_lex_key`)**: tối ưu đúng theo 9 điều kiện `CRIT` → 14 điều kiện `WARN` → các chỉ số liên tục.
  - **Tối ưu cấu trúc**: chia tách hợp lệ G1, **Kempe ejection rescue** (tháo tạm 1–2 khối chặn), hoán đổi ưu tiên quá tải, đánh bóng đơn/cặp, và **ALNS tất định** với **5 toán tử phá roulette thích ứng** (*Worst-Pillar*, *Day-Congestion*, *Shaw-Related*, *Dependency/Deadline Cluster*, *Random+Unplaced*) + **2 toán tử sửa** (*Regret-2* & *Critical Ergonomic Ordered*) theo tiêu chuẩn Record-to-Record.

---

## 4. Động cơ Sửa lịch Cục bộ (`local_repair.py`)

- **3 Chế độ sửa sự cố đột xuất (`repair_disruption`, mục tiêu ổn định `≥ 90%`)**:
  1. `LOCAL_INSERTION` (mặc định): chèn `DISRUPTION_EVENT`, bảo vệ khối `PINNED`/`DONE` (**Pin Guard**, phát cảnh báo `PIN_CONFLICT` nếu bị đè), đóng băng mọi khối không đụng, dời các khối va chạm về khe gần nhất, dùng **Tháo băng lũy tiến (Progressive Unfreezing)** ưu tiên việc quan trọng hơn, và quét lại thứ tự DAG sau khi dời.
  2. `RIPPLE_SHIFT`: đẩy gợn sóng theo thứ tự thời gian các khối sau sự cố.
  3. `FULL_REBUILD`: đặt `now = d_end`, giữ khối Pin không đụng và giải lại toàn bộ.
- **Sửa lịch khi lố giờ (`repair_overrun`)**: mở rộng khối ngay tại vị trí cũ và chỉ dời cục bộ các khối linh hoạt va chạm trực tiếp.

---

## 5. Các Mô-đun Phân tích, Thích ứng, Mô phỏng, Tracer & Lưu xuất

1. **Đệm ước lượng (`estimate_buffer.py`)**: 3 chế độ `HABIT` (`RARELY 1.00`, `SOMETIMES 1.10`, `OFTEN 1.25`), `COGNITIVE_LOAD` (`alpha_light` / `alpha_heavy`) và `NONE`.
2. **Hiệu chuẩn EWMA M7 (`calibration.py`)**: tính EWMA theo thời gian (`λ=0.25`, kẹp tỉ lệ `[0.50, 2.50]`), mở khóa sau `≥ 5` mẫu, tách nhóm Nhẹ/Nặng và từng danh mục, xuất báo cáo Markdown.
3. **Gỡ quá tải (`overload_triage.py`)**: bảo vệ việc tiên quyết có `priority >= 3`, đề xuất theo thứ tự ít hại nhất `O1 SKIP_HABIT → O2 SHORTEN_TASK → O3 ALLOW_SPLIT → O4 POSTPONE_LOWEST`.
4. **Thích ứng xuyên tuần Pattern P13 (`cross_week_adapter.py`)**:
   - *Rule 1*: Empirical Bayes Shrinkage (`κ=3.0`, `λ=0.30`) cập nhật `α` từng danh mục mà không làm thay đổi `duration_min` gốc.
   - *Rule 2*: Phát hiện Chronotype thực tế nếu buổi khác có hiệu suất tuân thủ vượt trội `≥ 0.22`.
   - *Rule 3*: Kích hoạt nhịp `BALANCED` (chia phiên `45–75p`) khi mệt mỏi cao hoặc hay lố ở phiên dài.
   - *Rule 4*: Tự chèn `ADVISORY_BUFFER` đúng ngày nếu vùng gián đoạn lặp `≥ 2` lần và tải tuần `ρ ≤ 0.90`.
5. **Mô phỏng sinh viên In-Silico (`student_simulator.py`)**: 5 phương trình tâm lý học (Đồng bộ sinh học MCTQ, Thiên lệch Log-Normal Buehler 1994, Động lực thời gian Steel 2007 TMT, Tuân thủ Logit McFadden 1974, Mệt mỏi Ultradian + nợ ngủ + gián đoạn Poisson/mạn tính Albulescu 2022).
6. **Metrics (`metrics.py`)**: kiểm toán vi phạm cứng, tỉ lệ đúng hạn, chỉ số ổn định `S_stability`, chỉ số phân mảnh, mã băm tất định **SHA-256 16 ký tự**, thang điểm trải nghiệm `1.0–5.0` (5 mức), và cảnh báo xin gia hạn sớm (`0–48h`).
7. **SHA-256 Task Tracer (`task_tracer.py`)**: băm unigram/bigram tiếng Việt bỏ dấu, khớp mã `#sha256:` / `[trace:]`, giải đại từ hồi chỉ (*"việc đó"*, *"nó"*), và trích xuất tiêu chí ẩn từ câu nói.
8. **Lưu trữ SQLite (`storage.py`)**: 3 bảng `workspace_state`, `completion_logs` (tối đa 1000 dòng/truy vấn), và `users` (mật khẩu băm `PBKDF2-HMAC-SHA256` 120.000 vòng + salt 16 byte).
9. **Xuất & Nhập lịch (`exporter.py`, `ics_importer.py`)**: xuất `.json`, `.csv` (15 cột) và `.ics` RFC 5545 (`Asia/Ho_Chi_Minh`); nhập `.ics` chuẩn RFC 5545 quy đổi UTC+7, bung `RRULE FREQ=WEEKLY BYDAY=...` thành `FixedEvent` và phân loại hạn nộp LMS thành `Task`.

---

[← Phần 5: Trợ lý Chat AI, Intents & Gatekeepers](./05_chat_agent_intents_gatekeepers.md) | [Mục lục (README.md)](./README.md) | [Phần 7: Đường ống NLP, LLM & Hybrid Pipeline →](./07_nlp_llm_attachments_hybrid.md)
