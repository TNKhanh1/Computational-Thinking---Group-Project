# Ghi chú tối ưu thuật toán xếp lịch (nhánh `improve-algorithm`)

> **Phạm vi:** chỉ tối ưu **thuật toán duy nhất đang chạy trong sản phẩm**: `ScheduleController.solve_adaptive(algorithm="SCORED_GREEDY")`
> (lõi `SCORED_GREEDY` dùng engine chung `ergonomic_engine.py`, tự leo thang sang `HYBRID_ALNS` khi còn sót việc).
> Các thuật toán đối chứng cũ (EDF / LST / WSPT / BACKTRACK) **không bị sửa**.
>
> **Máy chấm (oracle):** `Testing_System v2.1` (`ScheduleEvaluator`) — **không sửa một dòng nào**, nên số liệu trước/sau so sánh trực tiếp được.

---

## 1. Cách đo

| Thành phần | Mô tả |
| :-- | :-- |
| Công cụ mới | `v1.0-alpha-plan/Testing_System/production_bench.py` — chạy đúng hàm sản phẩm `solve_adaptive`, chấm bằng `ScheduleEvaluator`, xuất JSON + so sánh trước/sau (`--compare`). |
| Bộ đề chính (60 đề) | 6 Regime × seed `42, 101, 202, 303, 404` + Fuzz v2 `LOOSE / TIGHT / OVERLOAD` × seed `1001–1010`. Dùng để **tìm lỗi và tinh chỉnh**. |
| Bộ đề holdout (100 đề) | Fuzz v2 seed **chưa từng nhìn khi tinh chỉnh**: `LOOSE/TIGHT 2001–2040`, `OVERLOAD 2001–2020`. Dùng để kiểm tra cải tiến **tổng quát hóa**, không phải "học thuộc" bộ đề chính. |
| Trần tham chiếu | Fuzz `LOOSE/TIGHT` có lịch chứng nhân (*witness*) ⇒ biết chắc **có lời giải xếp đủ việc**. |
| Kết quả lưu tại | `v1.0-alpha-plan/Testing_System/reports/algo_opt/` (`baseline.json`, `final.json`, `holdout_baseline.json`, `holdout_final.json`, `compare_main.txt`, `compare_holdout.txt`). |

Lệnh tái lập (từ thư mục `v1.0-alpha-plan/`, dùng venv baseline, **máy rảnh, không chạy song song 2 benchmark**):

```powershell
..\group03-smartschedule-baseline\.venv\Scripts\python.exe -B -m Testing_System.production_bench --out Testing_System/reports/algo_opt/final.json
..\group03-smartschedule-baseline\.venv\Scripts\python.exe -B -m Testing_System.production_bench --corpus holdout --out Testing_System/reports/algo_opt/holdout_final.json
..\group03-smartschedule-baseline\.venv\Scripts\python.exe -B -m Testing_System.production_bench --compare Testing_System/reports/algo_opt/baseline.json Testing_System/reports/algo_opt/final.json
```

---

## 2. Chẩn đoán ban đầu (baseline, commit `1493982`)

1. **Hàm mục tiêu nội bộ lệch với máy chấm.** So số lỗi nghiêm trọng (CRITICAL) mà engine *tự tính* với số máy chấm báo trên cùng một lịch: **lệch ở 19/60 đề**. Thuật toán tối ưu "nhầm thước đo":
   - nghĩ có lỗi **SHOCK-SAFE** trong khi máy chấm không báo (TIGHT #1001/#1004/#1007, Regime 5…), nên hy sinh chỗ khác để "sửa" một lỗi ảo;
   - không thấy lỗi **BIO-SYNC** thật (Regime 2 #303/#404: giờ đỉnh khả thi chỉ 18–21%), và báo **off-peak** ảo (TIGHT #1009, OVERLOAD #1001).
2. **Bỏ sót việc trên đề có lời giải:** FUZZ_TIGHT#1007 sót 1 thói quen; quét rộng 80 seed TIGHT: 5/80 đề sót thói quen dù witness xếp đủ.
3. **Vượt SLA 1000 ms:** OVERLOAD #1004/#1005/#1008 = 1015 / 1097 / 1117 ms. Nguyên nhân: khi còn sót việc, controller chạy thêm **một lượt HYBRID_ALNS "lạnh"** cố định ~650 ms, dựng lại toàn bộ danh mục từ đầu; điều kiện "quá tải cứng" (`shortage_minutes > 120`) gần như không bao giờ đúng nên lượt này chạy cả khi vô ích.
4. **Leo thang ALNS hầu như không giúp:** 0/60 lần cải thiện trên bộ đề chính.

---

## 3. Các tối ưu (O1–O9)

### O1 — Mô phỏng sốc +25% khớp chính xác máy chấm
**File:** `ergonomic_engine.py` — `_simulate_shock25_rate`, `ErgonomicContext.shock25_slots / shock25_overflow_slots / span_has_hard_lock`.

| Engine cũ | Máy chấm (và engine mới) |
| :-- | :-- |
| Sốc +25% trên thời lượng **đã đệm** (1.20/1.35) ⇒ đệm bị tính 2 lần | Sốc +25% trên **ước lượng thô** `duration_min`; phần đệm hấp thụ được thì không tràn |
| Tỷ lệ = số việc **đã xếp** sống sót (tính cả thói quen, bỏ qua việc chưa xếp) | Tỷ lệ = **tổng độ ưu tiên việc có hạn** sống sót (việc chưa xếp = thất bại) |
| Không xét trễ hạn và chuỗi tiền đề (DAG) | Trễ hạn ⇒ thất bại; tiền đề thất bại/kết thúc muộn ⇒ việc sau thất bại (domino) |
| Va vào bất kỳ ô không-FREE | Chỉ va vào SLEEP / OCCUPIED (lớp, bữa ăn); kiểm tra O(1) bằng tổng tiền tố `pref_hard` |

Thói quen sinh từ `profile.personal_habits` không có "ước lượng thô" trong máy chấm ⇒ engine cũng sốc trên thời lượng kế hoạch của chúng (khớp 1-1).

### O2 — Mô hình nhịp sinh học (P2.1) khớp chính xác máy chấm
**File:** `ergonomic_engine.py` — `evaluate_state_lex_key`, `ErgonomicContext.has_peak_window / has_better_energy_window`, `_has_counterfactual_better_window`.

- **"Giờ đỉnh khả thi":** cũ = chuẩn hóa *năng lượng trung bình* ⇒ việc nặng đặt toàn ở mức năng lượng 2 được chấm 50% (không lỗi). Máy chấm: tỷ lệ **ô năng lượng 3** trong các block mà **có tồn tại** một khe đỉnh liền mạch trong cửa sổ `[sẵn sàng, hạn)` của chính việc đó ⇒ 0% ⇒ **CRITICAL**. Mới: mảng `peak_run` (độ dài chuỗi ô FREE & năng lượng 3 kết thúc tại mỗi ô) + cache truy vấn.
- **Off-peak:** cũ = "toàn lưới có chỗ năng lượng ≥ 2 là lỗi" (bỏ qua hạn chót của việc và chỗ các việc khác đang chiếm). Mới = phản thực tế đúng như máy chấm: nhấc riêng block đó ra, giữ nguyên mọi block khác, chỉ tìm trong cửa sổ của việc.

### O3 — Đồng bộ heuristic xếp chỗ & bộ dò "thủ phạm" của ALNS
**File:** `ergonomic_engine.py` — `score_candidate_unit` (mục 1 & 7), `_identify_culprit_tasks`.
Hàm chấm điểm từng vị trí và toán tử phá "worst-pillar" của ALNS dùng cùng mô hình mới: chỉ phạt phần **tràn thật** sau đệm (+ phạt nếu tràn qua hạn chót), off-peak chỉ phạt khi **cửa sổ của việc** có chỗ tốt hơn.

### O4 — Một cảnh báo DAILY-CAP cho "việc nặng sát nhau / kẹp bữa ăn"
Máy chấm gộp hai trường hợp thành **một** cảnh báo và chỉ khi chưa có lỗi "dồn > 2 phiên nặng/ngày" (`elif`). Engine cũ đếm 2 cảnh báo riêng.

> **Kết quả O1–O4:** số CRITICAL engine tự tính **khớp máy chấm 60/60 đề** (trước: 41/60), kiểm lại trên code cuối cùng. Đây là nền cho mọi tối ưu sau: thuật toán giờ tối ưu đúng thứ được chấm.

### O5 — Sàn "xếp chặt" cho tuần quá tải (ρ > 1)
**File:** `scored_greedy.py`, `ergonomic_engine.build_feasibility_first_fit_state(order_key_fn, prefer_recovery)`.
Sau O1–O3, Regime 5 bị **lùi** (rớt thêm 1 việc: 74% → 67% giá trị hạn chót) vì lịch công thái học để lại nhiều khe vụn ≤ 90 phút. Bổ sung 4 ứng viên first-fit không khe hở (~10 ms mỗi cái): thứ tự **giá trị/phút** (knapsack) hoặc **EDF**, mỗi loại có biến thể **ưu tiên chừa ô nghỉ sau việc nặng**. Tất cả cạnh tranh trên cùng khóa từ điển, nên chỉ thắng khi thực sự cứu được độ ưu tiên hạn chót.

### O6 — ALNS "khởi động ấm" bên trong SCORED_GREEDY + leo thang theo ngân sách SLA
**File:** `scored_greedy.py`, `controller.py` (`solve_schedule(time_budget_sec=…)`, `solve_adaptive`), `hybrid_alns.py` (`time_budget_override`).
- Khi còn việc có hạn chưa xếp (hoặc thói quen chưa xếp trên tuần chưa quá tải), SCORED_GREEDY chạy ALNS **bắt đầu từ chính lịch greedy đã polish**, dùng phần còn lại của ngân sách tổng **0.80 s**.
- Lượt HYBRID_ALNS "lạnh" ở controller chỉ chạy khi còn ≥ 0.30 s trong ngân sách **0.90 s** và nhận đúng phần thời gian còn lại.

### O7 — Cùng pha tinh chỉnh nhắm vào lỗi CRITICAL trên tuần khả thi
Nếu ρ_deadline ≤ 1 mà lịch còn CRITICAL, chạy pha ALNS ấm (toán tử phá "ngày quá tải", "thủ phạm nặng nhất" làm được những hoán đổi nhiều việc giữa các ngày mà greedy + polish cục bộ không làm được).

### O8 — Dừng sớm khi ALNS "giậm chân"
`run_alns_deterministic(stall_limit=20, polish_if_unchanged=False)`: dừng sau 20 vòng liên tiếp không cải thiện (đếm theo vòng lặp, không theo đồng hồ) và bỏ lượt polish lặp lại khi không có gì mới. Đo trên 40 đề TIGHT holdout: thời gian TB **672 → 510 ms**, chất lượng gần như giữ nguyên (CRITICAL 65 → 64, WARNING 88 → 93).

### O9 — Lượt cuối "lấp thói quen"
`fill_unplaced_flexible_tasks`: thử chèn thói quen còn sót vào 12 vị trí tốt nhất, **chỉ chấp nhận nếu không tăng** việc trễ hạn / CRITICAL / WARNING. Thói quen nằm gần cuối khóa từ điển nên trước đây có thể bị đánh đổi lấy một chỉ số phụ. Trên 78 đề thử (18 Regime + 60 Fuzz), lượt này được gọi 5 lần và xếp lại thêm 4 thói quen ở 2 đề. Một số đề TIGHT vẫn bỏ 1 thói quen (holdout: 1/40) vì mọi vị trí còn lại đều sinh thêm CRITICAL/WARNING — đây là đánh đổi có chủ đích (thói quen nhường sức khỏe), không phải lỗi.

---

## 4. Kết quả

### 4.1 Bộ đề chính (60 đề, `compare_main.txt`)

| Chỉ số | Trước | Sau |
| :-- | --: | --: |
| HIGH_PRODUCTIVITY | 29 | **30** |
| Vi phạm ràng buộc cứng (G1) | 0 | 0 |
| Việc bị sót trên đề khả thi | 1 | **0** |
| Giá trị hạn chót trung bình | 93.94% | **95.87%** |
| CRITICAL trên **45 đề khả thi** | 42 | **33** (−21%) |
| WARNING trên 45 đề khả thi | 73 | **53** (−27%) |
| Việc nặng ở giờ năng lượng thấp (off-peak) | 45 | **17** |
| Ép "cú đêm" học sáng (forced advance) | 13 | **0** |
| Sống sót sốc +25% (TB) | 86.36% | **88.78%** |
| Thời gian **lớn nhất** | 1117 ms | **856 ms** (≤ SLA 1000 ms) |
| Thời gian p95 | 1015 ms | **811 ms** |
| Thời gian trung bình | 268 ms | 308 ms |

Theo nhóm đề:

| Nhóm | HIGH | CRITICAL | WARNING | Giá trị hạn chót | Việc sót | Nghỉ sau việc nặng | Sốc +25% | Off-peak | ms TB | ms max |
| :-- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: |
| R1 LOOSE | 4 → 5 | 0 → 0 | 4 → 1 | 100 → 100 | 0 → 0 | 100 → 100 | 100 → 100 | 0 → 0 | 194 → 175 | 237 → 243 |
| R2 TIGHT cluster | 0 → 0 | 19 → 18 | 30 → 27 | 100 → 100 | 0 → 0 | 73.5 → 83.4 | 78.4 → 80.2 | 12 → 5 | 222 → 417 | 245 → 528 |
| R3 Circadian | 5 → 5 | 0 → 0 | 0 → 0 | 100 → 100 | 0 → 0 | 100 → 100 | 100 → 100 | 0 → 0 | 57 → 38 | 89 → 40 |
| R4 DAG | 5 → 5 | 0 → 0 | 0 → 0 | 100 → 100 | 0 → 0 | 100 → 100 | 100 → 100 | 0 → 0 | 39 → 29 | 49 → 29 |
| R5 OVERLOAD | 0 → 0 | 10 → 20 | 20 → 17 | 74.1 → **81.5** | 25 → 20 | 80 → 60 | 74.1 → 81.5 | 0 → 0 | 69 → 126 | 85 → 127 |
| R6 Disruption | 5 → 5 | 0 → 0 | 0 → 0 | 100 → 100 | 0 → 0 | 100 → 100 | 100 → 100 | 0 → 0 | 27 → 22 | 29 → 25 |
| Fuzz LOOSE | 10 → 10 | 0 → 0 | 1 → 1 | 100 → 100 | 0 → 0 | 100 → 100 | 100 → 100 | 0 → 0 | 167 → 104 | 369 → 236 |
| Fuzz TIGHT | 0 → 0 | 23 → **15** | 38 → **24** | 100 → 100 | 1 → **0** | 80.7 → **99.2** | 79.0 → **88.5** | 23 → **2** | 408 → 637 | 745 → 811 |
| Fuzz OVERLOAD | 0 → 0 | 38 → 47 | 23 → 25 | 76.6 → **84.5** | 160 → **124** | 92.5 → 72.5 | 62.8 → 63.3 | 10 → 10 | 730 → 707 | **1117 → 856** |

### 4.2 Bộ đề holdout (100 đề chưa dùng khi tinh chỉnh, `compare_holdout.txt`)

| Nhóm | HIGH | CRITICAL | WARNING | Giá trị hạn chót | Việc sót | Nghỉ sau việc nặng | Sốc +25% | Off-peak | ms TB | ms max |
| :-- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: |
| LOOSE (40) | 39 → **40** | 1 → **0** | 14 → **11** | 100 → 100 | 0 → 0 | 100 → 100 | 99.7 → 99.7 | 0 → 0 | 115 → 129 | 345 → 425 |
| TIGHT (40) | 0 → 0 | 90 → **64** (−29%) | 111 → **93** | 100 → 100 | 3 → **1** | 92.1 → **98.7** | 81.8 → **89.4** | 33 → **5** | 360 → 506 | 910 → 829 |
| OVERLOAD (20) | 0 → 0 | 88 → 101 | 37 → 50 | 75.3 → **85.0** | 350 → **247** | 93.5 → 59.4 | 60.6 → 52.7 | 49 → 5 | 563 → 725 | **1043 → 857** |

Tổng holdout: CRITICAL **179 → 165**, giá trị hạn chót **95.05% → 97.0%**, ép "cú đêm" học sáng **30 → 1**, vượt SLA **4 → 0**.

### 4.3 Đánh đổi cần biết (trung thực)

1. **Tuần quá tải (ρ > 1): giữ được nhiều việc hơn nhưng nghỉ ít hơn.** Máy chấm xếp hạng theo thứ tự `#2 DEADLINE-VAL` trước `#4 BREAK-SAFE`, nên lịch cứu thêm ~10 điểm % độ ưu tiên hạn chót (holdout: 247 thay vì 350 việc bị bỏ) được coi là tốt hơn dù có thêm lỗi nghỉ / việc nặng sát nhau. Biến thể "chừa ô nghỉ" của O5 đã kéo tỷ lệ nghỉ từ 51% lên 59% (holdout) nhưng vẫn thấp hơn baseline (93.5%). **Hướng tiếp:** pha sửa riêng cho tuần quá tải — chèn ô nghỉ sau việc nặng mà không đổi tập việc được chọn.
2. **Thời gian trung bình tăng trên tuần chật** (TIGHT holdout 360 → 506 ms) vì pha ALNS ấm (O6/O7) dùng thời gian còn dư để sửa lỗi; thời gian **tối đa giảm** và luôn < 1000 ms. Tuần thoáng (LOOSE, R3, R4, R6) **nhanh hơn hoặc như cũ** vì không kích hoạt pha này.
3. **Tính tất định:** pha ALNS bị giới hạn theo đồng hồ (giống HYBRID_ALNS cũ), nên trên máy chậm / bận có thể ra lịch hơi khác. Tuần không cần tinh chỉnh (LOOSE sạch) vẫn tất định tuyệt đối (có test). Khi benchmark: **không chạy 2 benchmark song song** — chạy song song làm chất lượng TIGHT/OVERLOAD giảm thấy rõ.
4. **Sốc +50%** (chỉ số phụ, máy chấm không dùng để phân loại) giảm 75.3% → 67.5%: thuật toán giờ tối ưu đúng mức +25% mà máy chấm dùng, không còn "đệm thừa" cho +50% như khi mô hình cũ sốc trên thời lượng đã đệm.

---

## 5. Kiểm thử

### 5.1 Test mới: `tests/logical/test_production_algorithm_optimizations.py` (41 test, ~8 s)

| Nhóm | Test | Bảo vệ |
| :-- | :-- | :-- |
| Khớp máy chấm | `test_o1_engine_shock25_equals_checker` ×11, `test_o1_o2_engine_critical_count_equals_checker` ×11 | Sốc +25% và số CRITICAL engine tự tính **bằng đúng** máy chấm trên 11 đề đại diện (O1–O4) |
| Cặp đối chứng | `test_o2_energy_two_is_not_peak_contrast`, `test_o2_off_peak_only_when_task_window_has_better_slot`, `test_o1_buffer_absorbs_raw_shock_but_synthesized_habit_does_not` | Các phản ví dụ cụ thể mà mô hình cũ chấm sai |
| Hành vi sản phẩm | `test_feasible_fuzz_places_every_task` ×4, `test_o5_regime5_overload_keeps_more_deadline_value` ×2, `test_o5_overload_never_worse_than_dense_pack_floor`, `test_o6_overload_respects_sla` ×2 | Không sót việc trên đề khả thi; quá tải giữ ≥ 81% giá trị; không tệ hơn sàn xếp chặt; < 1000 ms end-to-end |
| Cơ chế | `test_o6_escalation_receives_remaining_budget`, `test_o6_no_cold_escalation_when_budget_is_spent`, `test_o6_o8_warm_alns_never_returns_worse_than_start` ×2, `test_o9_habit_fill_never_adds_breach`, `test_loose_week_is_deterministic` | Ngân sách leo thang, ALNS ấm không bao giờ làm tệ hơn, lấp thói quen không thêm lỗi, tính tất định |
| Chốt chất lượng | `test_corpus_quality_guard` | Ngưỡng tổng hợp trên bộ đề nhỏ (không vi phạm cứng, không sót việc khả thi, HIGH ở các regime thoáng, không lùi CRITICAL ở TIGHT/R2) |

**Kiểm chứng ngược:** chạy cùng file test trên code baseline ⇒ **25/41 test FAIL** (đúng kỳ vọng: test bắt được khác biệt), 16 test còn lại là bất biến chung vẫn đúng ở cả hai phiên bản.

### 5.2 Hồi quy toàn bộ (sau thay đổi)

| Bộ test | Kết quả |
| :-- | :-- |
| `pytest tests + Testing_System/tests` | **354 passed** (313 cũ + 41 mới) |
| `tests/clean_runner.py --pass` | **309 passed** (268 cũ + 41 mới) |
| `Testing_System.cli --mode full --seeds 42 101` | **ALL PASS** |
| `Testing_System.cli --mode fuzz --count 20` | **ALL PASS** |

---

## 6. File thay đổi

| File | Thay đổi |
| :-- | :-- |
| `smartschedule/core/solvers/ergonomic_engine.py` | O1–O4, O5 (`build_feasibility_first_fit_state` nhận `order_key_fn`, `prefer_recovery`), O8 (`stall_limit`, `polish_if_unchanged`), O9 (`fill_unplaced_flexible_tasks`) |
| `smartschedule/core/solvers/scored_greedy.py` | O5 (4 ứng viên xếp chặt), O6/O7 (ALNS ấm, `total_budget_sec = 0.80`), O8 (`refine_stall_limit = 20`), O9 |
| `smartschedule/core/controller.py` | `solve_schedule(time_budget_sec=…)`; `solve_adaptive` leo thang theo ngân sách (`ADAPTIVE_SLA_BUDGET_SEC = 0.90`, `ADAPTIVE_MIN_ESCALATION_SEC = 0.30`) |
| `smartschedule/core/solvers/hybrid_alns.py` | Nhận `time_budget_override` (≤ 0.65 s) |
| `v1.0-alpha-plan/Testing_System/production_bench.py` | Công cụ benchmark thuật toán sản phẩm (mới) |
| `tests/logical/test_production_algorithm_optimizations.py` | 41 test mới |
| `v1.0-alpha-plan/Testing_System/reports/algo_opt/` | Số liệu trước/sau (JSON + bảng so sánh) |
