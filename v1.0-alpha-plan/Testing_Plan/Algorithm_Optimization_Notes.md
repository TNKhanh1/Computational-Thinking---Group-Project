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
| Lấy +25% của thời lượng **đã cộng đệm** (×1.20/1.35) thay vì của ước lượng gốc ⇒ phép thử giả định mỗi việc trễ ~50–75%; đệm không bao giờ được ghi nhận là đã hấp thụ phần trễ | Sốc +25% trên **ước lượng thô** `duration_min`; phần đệm hấp thụ được thì không tràn |
| Tỷ lệ = số việc **đã xếp** sống sót (tính cả thói quen, bỏ qua việc chưa xếp) | Tỷ lệ = **tổng độ ưu tiên việc có hạn** sống sót (việc chưa xếp = thất bại) |
| Không xét trễ hạn và chuỗi tiền đề (DAG) | Trễ hạn ⇒ thất bại; tiền đề thất bại/kết thúc muộn ⇒ việc sau thất bại (domino) |
| Va vào bất kỳ ô không-FREE | Chỉ va vào SLEEP / OCCUPIED (lớp, bữa ăn); kiểm tra O(1) bằng tổng tiền tố `pref_hard` |

Thói quen sinh từ `profile.personal_habits` không có "ước lượng thô" trong máy chấm ⇒ engine cũng sốc trên thời lượng kế hoạch của chúng (khớp 1-1).

> **Lưu ý: đệm của nhóm không bị thay đổi.** Đệm planning fallacy (P1, α = 1.20 / 1.35, học dần qua EWMA / `CrossWeekPreferenceAdapter`) là ý đồ thiết kế: người dùng hay ước lượng thiếu nên lịch xếp dư thời gian. O1 **chỉ sửa phép thử sốc**, tức bước kiểm tra xem đệm đó có đủ hấp thụ một lần trễ 25% hay không.
>
> | Ví dụ: việc nặng, người dùng ước lượng 120 phút | Máy chấm (và engine mới) | Engine cũ |
> | :-- | :-- | :-- |
> | Thời lượng xếp trong lịch (đã cộng đệm ×1.35) | 165 phút | 165 phút |
> | Thời gian thực trong kịch bản sốc | 120 × 1.25 = **150 phút** | 165 + 25% ≈ **210 phút** |
> | Mức trễ so với ước lượng gốc | 25% | **~75%** |
> | Kết quả | 150 ≤ 165: đệm hấp thụ hết, không tràn | Tràn 45 phút sang khung sau, có thể va giờ học: tính là thất bại |
>
> Lỗi xảy ra giống nhau với **mọi việc** (mỗi việc chỉ được cộng đệm một lần khi xếp lịch). Vấn đề là phép thử lấy 25% trên con số đã có đệm, nên coi như đệm không tồn tại.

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
4. **Sốc +50%** (chỉ số phụ, máy chấm không dùng để phân loại) giảm 75.3% → 67.5%: phép thử cũ phòng mức trễ tưởng tượng ~50–75% nên thuật toán chừa thêm khoảng trống quanh các việc, vô tình giúp chỉ số +50%; nay thuật toán chỉ phòng đúng mức +25% mà máy chấm dùng.

---

## 5. Kiểm thử

### 5.1 Test mới: `tests/logical/test_production_algorithm_optimizations.py` (41 test, ~8 s)

| Nhóm | Test | Bảo vệ |
| :-- | :-- | :-- |
| Khớp máy chấm | `test_o1_engine_shock25_equals_checker` ×11, `test_o1_o2_engine_critical_count_equals_checker` ×11 | Sốc +25% và số CRITICAL engine tự tính **bằng đúng** máy chấm trên 11 đề đại diện (O1–O4) |
| Cặp đối chứng | `test_o2_energy_two_is_not_peak_contrast`, `test_o2_off_peak_only_when_task_window_has_better_slot`, `test_o1_buffer_absorbs_raw_shock_but_synthesized_habit_does_not` | Các phản ví dụ cụ thể mà mô hình cũ chấm sai |
| Hành vi sản phẩm | `test_feasible_fuzz_places_every_task` ×3, `test_tight_1007_core_never_drops_a_deadline_task`, `test_o5_regime5_overload_keeps_more_deadline_value` ×2, `test_o5_overload_never_worse_than_dense_pack_floor`, `test_o6_overload_respects_sla` ×2 | Không sót việc trên đề khả thi; quá tải giữ ≥ 81% giá trị; không tệ hơn sàn xếp chặt; < 1000 ms end-to-end |
| Cơ chế | `test_o6_escalation_receives_remaining_budget`, `test_o6_no_cold_escalation_when_budget_is_spent`, `test_o6_o8_warm_alns_never_returns_worse_than_start` ×2, `test_o9_habit_fill_never_adds_breach`, `test_loose_week_is_deterministic` | Ngân sách leo thang, ALNS ấm không bao giờ làm tệ hơn, lấp thói quen không thêm lỗi, tính tất định |
| Chốt chất lượng | `test_corpus_quality_guard` | Ngưỡng tổng hợp trên bộ đề nhỏ (không vi phạm cứng, không sót việc khả thi, HIGH ở các regime thoáng, không lùi CRITICAL ở TIGHT/R2) |

**Kiểm chứng ngược:** chạy cùng file test trên code baseline ⇒ **25/41 test FAIL** (đúng kỳ vọng: test bắt được khác biệt), 16 test còn lại là bất biến chung vẫn đúng ở cả hai phiên bản.

### 5.1b Test mô phỏng sinh viên & edge case: `tests/logical/test_production_algorithm_human_sim_and_edges.py`

19 test và 1 `xfail`. Gồm:
- Sinh viên ảo M7 trễ +25% ước lượng gốc: phần trễ khớp từng block với mô hình sốc O1.
- Đệm α hấp thụ trễ +25%.
- Một nhóm sinh viên ảo bám lịch sản phẩm tốt hơn lịch EDF.
- Mô phỏng tái lập được.
- 14 edge case.

Kết quả, phân tích và các phát hiện khi verify lại nằm ở [benchmark_algorithm.md](benchmark_algorithm.md) mục 8.1–8.3:
- TIGHT#1007 tệ hơn baseline.
- Ngưỡng của 2 test cũ đã được nới đúng bằng độ dao động đo được.
- Lỗi "ghim một phần việc" có sẵn trên `main`.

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

---

## 7. Tổng hợp: trước và sau cải tiến

### 7.1 Điểm giống nhau (phần nền được giữ nguyên)

| Khía cạnh | Trước = Sau |
| :-- | :-- |
| Điểm vào sản phẩm | `ScheduleController.solve_adaptive(algorithm="SCORED_GREEDY")`, cùng tên solver, cùng kiểu `ScheduleOutput` |
| Ràng buộc cứng `G1` | Không đổi: ngủ ≥ 6h, không chồng lớp/bữa ăn, hạn chót, thứ tự tiền đề (DAG), block `PINNED` |
| Tiền xử lý | Đệm planning fallacy `α = 1.20 / 1.35` (P1), tách mảnh 45–90 phút (P2), siết hạn chót ngược theo DAG (P10) |
| Luồng chính | Portfolio 3 chiến lược (4 khi ρ > 1) → cứu hạn Kempe → sàn First-Fit EDF → polish 3 lượt |
| Cấu trúc khóa từ điển | Cùng thứ tự thành phần (việc có hạn bị sót → verdict → CRITICAL → WARNING → sốc → …), không quy về điểm 100 (CT log #1) |
| Bộ toán tử ALNS | Cùng 5 toán tử phá + chèn Regret-2 |
| Máy chấm | `Testing_System v2.1` không sửa dòng nào |
| Tuần thoáng (LOOSE, R1/R3/R4/R6) | Gần như không đi vào nhánh mới; kết quả tất định, giống bản cũ |

### 7.2 Điểm khác nhau

| Khía cạnh | Trước | Sau |
| :-- | :-- | :-- |
| Mô phỏng sốc +25% (O1; phép thử, đệm α xếp lịch giữ nguyên) | Lấy +25% của thời lượng **đã cộng đệm** thay vì của ước lượng gốc ⇒ giả định trễ ~50–75%, đệm không được ghi nhận; đếm theo **số việc** | Lấy +25% của **ước lượng gốc** rồi so với thời lượng đã có đệm (đệm hấp thụ được thì không tràn); tính theo **độ ưu tiên việc có hạn**, có domino theo DAG, đúng như máy chấm |
| Giờ đỉnh cho việc nặng (O2) | Năng lượng **trung bình** ⇒ đặt ở mức 2 vẫn "đạt 50%" | Tỷ lệ ô **năng lượng 3** trong cửa sổ khả thi của chính việc đó |
| Off-peak (O2/O3) | Có chỗ năng lượng ≥ 2 **ở bất kỳ đâu** là lỗi | Phản thực tế: chỉ lỗi khi **cửa sổ của việc** (trước hạn, trừ chỗ việc khác chiếm) có khe tốt hơn |
| Cảnh báo "việc nặng sát nhau / kẹp bữa" (O4) | 2 cảnh báo riêng | 1 cảnh báo, chỉ khi chưa có lỗi dồn > 2 phiên nặng (giống máy chấm) |
| Độ khớp với máy chấm | CRITICAL lệch ở **19/60** đề | Khớp **60/60** đề |
| Tuần quá tải (O5) | Chỉ có lịch công thái học (để lại khe vụn) | Thêm 4 ứng viên "xếp chặt" (giá trị/phút hoặc EDF, có/không chừa ô nghỉ) cạnh tranh trên cùng khóa |
| ALNS (O6–O8) | Leo thang **lạnh** cố định ~650 ms, dựng lại từ đầu; cải thiện 0/60 lần | ALNS **ấm** chạy tiếp từ lịch greedy, dùng thời gian còn lại, dừng sau 20 vòng không cải thiện |
| Ngân sách thời gian | Mỗi giai đoạn có ngân sách riêng, tổng có thể > 1 s | Một ngân sách end-to-end: 0.80 s cho SCORED_GREEDY, 0.90 s cho cả `solve_adaptive` |
| Thói quen bị sót (O9) | Có thể bị đổi lấy chỉ số phụ | Lượt cuối chèn lại nếu không làm tăng lỗi |
| `avoid_days` (từ `main`) | — | Bước lấp thói quen mới cũng tôn trọng ngày người dùng muốn tránh |

### 7.3 Tối ưu được gì (holdout 100 đề chưa dùng khi tinh chỉnh)

| Chỉ số | Trước | Sau |
| :-- | --: | --: |
| CRITICAL tổng | 179 | **165** |
| CRITICAL nhóm TIGHT | 90 | **64** (−29%) |
| Việc nặng ở giờ năng lượng thấp (TIGHT) | 33 | **5** |
| Giá trị hạn chót giữ được (OVERLOAD) | 75.3% | **85.0%** |
| Việc bị bỏ (OVERLOAD) | 350 | **247** |
| LOOSE đạt HIGH_PRODUCTIVITY | 39/40 | **40/40** |
| Ép "cú đêm" học sáng | 30 | **1** |
| Thời gian lớn nhất / số lần > 1000 ms | 1043 ms / 4 | **857 ms / 0** |

Đánh đổi: xem mục 4.3 (nghỉ sau việc nặng ở tuần quá tải 93.5% → 59%, thời gian TB tuần chật 360 → 506 ms).

---

## 8. Lập luận Tư duy Tính toán (4 trụ cột) và pattern đã dùng

### 8.1 Decomposition — tách "thuật toán chưa tốt" thành 3 câu hỏi đo được

Thay vì tinh chỉnh trọng số mò mẫm, bài toán được tách thành 3 câu hỏi độc lập, mỗi câu có phép đo riêng:

1. **Đo đúng chưa?** Khóa nội bộ của engine có xếp hạng lịch giống máy chấm không? Đo: so số CRITICAL engine tự tính với máy chấm trên cùng lịch ⇒ lệch 19/60.
2. **Tìm đủ chưa?** Với thước đo đúng, tìm kiếm có tìm ra lịch tốt hơn không? Đo: việc sót trên đề có witness (biết chắc có lời giải), số lần ALNS cải thiện (0/60).
3. **Có kịp không?** Đo thời gian từng giai đoạn ⇒ phát hiện lượt ALNS lạnh ~650 ms đẩy tổng vượt 1000 ms.

Thứ tự sửa đi theo phụ thuộc: **(1) trước (O1–O4), rồi (2) (O5–O9), rồi (3) (O6/O8)**. Tối ưu tìm kiếm trên một thước đo sai chỉ làm thuật toán giỏi hơn ở việc sai.

Khóa từ điển của máy chấm cũng được phân rã theo từng thành phần (sốc, giờ đỉnh, off-peak, DAILY-CAP) để so riêng từng phần với engine. Nhờ vậy, chỗ lệch được khoanh vào đúng hai mô hình (sốc và giờ đỉnh) thay vì "điểm tổng thấp".

### 8.2 Pattern Recognition — nhận ra cùng một gốc lỗi đằng sau nhiều triệu chứng

Mỗi pattern được phát biểu theo khung **[Chủ thể] — lặp lại — [hành vi] ⇒ [hệ quả]**.

| Triệu chứng quan sát | Pattern nhận ra (chủ thể — lặp lại — hành vi ⇒ hệ quả) | Pattern dự án liên quan | Tối ưu |
| :-- | :-- | :-- | :-- |
| Lệch tập trung ở SHOCK-SAFE trên TIGHT/R5; engine báo lỗi máy chấm không báo | **Engine** (bộ chấm nội bộ) — *lặp lại* với **mọi việc** — khi mô phỏng sốc, lấy +25% của thời lượng **đã cộng đệm α** thay vì của **ước lượng gốc** ⇒ phép thử giả định mỗi việc trễ ~50–75%, phần đệm không được ghi nhận là đã hấp thụ trễ, nên báo lỗi sốc không có thật trên tuần chật (bản thân đệm α là ý đồ đúng của nhóm và giữ nguyên) | P1 Planning Fallacy | O1 |
| Lệch BIO-SYNC ở R2 #303/#404; việc nặng toàn ở mức năng lượng 2 vẫn "đạt" | **Engine** — *lặp lại* với **mọi block việc nặng** — lấy **trung bình** năng lượng thay vì đếm ô đỉnh (E = 3) ⇒ block toàn mức 2 vẫn được 50%, che mất lỗi BIO-SYNC thật | P3 Circadian (phản thực tế) | O2 |
| Off-peak ảo ở TIGHT #1009, OVERLOAD #1001 | **Engine** — *lặp lại* mỗi khi **kiểm tra một block việc nặng ở giờ thấp** — tìm "chỗ tốt hơn" trên **cả tuần** (kể cả sau hạn chót và chỗ việc khác đang chiếm) ⇒ phạt vì những lựa chọn không thể thực hiện | P3 Counterfactual BIO-SYNC | O2/O3 |
| Sau O1–O3, Regime 5 tụt 74% → 67% | **Lịch công thái học** — *lặp lại* ở **mỗi tuần quá tải** — chừa khoảng nghỉ và để lại **khe vụn ≤ 90 phút** giữa các block ⇒ không còn khe đủ dài cho một việc có hạn, mất trọn việc đó | P5 Dead-Time, P11 ρ > 1 | O5 |
| ALNS leo thang cải thiện 0/60 lần nhưng tốn ~650 ms | **Controller** — *lặp lại* mỗi khi **còn việc bị sót** — chạy ALNS **lạnh, dựng lại từ đầu** với ngân sách cố định; còn **ALNS** thì *lặp lại* nhiều vòng không cải thiện sau vài vòng đầu ⇒ bỏ phí lời giải greedy, vượt 1 giây | P11 Non-Monotone Greedy Trap | O6/O8 |
| Thói quen bị bỏ dù witness xếp đủ | **Bộ tối ưu** — *lặp lại* mỗi khi **phải đánh đổi giữa các tiêu chí** — hy sinh **thói quen** (thành phần cuối khóa từ điển) để đổi lấy chỉ số phụ cao hơn ⇒ thói quen bị bỏ dù vẫn còn chỗ (Goodhart) | CT log #7 | O9 |
| Việc nặng sát nhau và kẹp bữa bị đếm 2 cảnh báo | **Engine** — *lặp lại* mỗi khi **gặp một vi phạm DAILY-CAP** — đếm **2 cảnh báo riêng** cho điều máy chấm gộp thành 1 ⇒ phạt trùng, lệch số cảnh báo | P2, P4 | O4 |

### 8.3 Abstraction — giữ đúng chi tiết máy chấm dùng, bỏ phần không ảnh hưởng

- **Mô hình sốc:** giữ đúng những gì quyết định "sống/chết" (ước lượng thô, va vào ô SLEEP/OCCUPIED, trễ hạn, domino DAG). Bỏ phần va vào ô FREE (không phải lỗi). Va chạm được trừu tượng thành 1 mảng tổng tiền tố `pref_hard` ⇒ kiểm tra O(1) thay vì quét từng ô.
- **Giờ đỉnh:** trừu tượng thành mảng `peak_run[s]` (độ dài chuỗi ô năng lượng 3 kết thúc tại `s`) ⇒ hỏi "có khe đỉnh dài `k` trong `[a, b)`?" bằng một lần quét, có cache.
- **Thời gian:** gộp các ngân sách rời rạc thành **một đại lượng duy nhất "thời gian còn lại đến SLA"**, truyền xuống từng giai đoạn. Đây là cách trừu tượng biến SLA 1000 ms thành bất biến có thể kiểm tra.
- **Thước đo:** vẫn dùng khóa từ điển (không gộp điểm), nên giữ nguyên nguyên tắc "hơn cấp trên là thắng" của máy chấm (CT log #1, #3).

### 8.4 Algorithm Design — các mẫu thiết kế thuật toán đã dùng

| Mẫu thiết kế | Áp dụng ở đâu | Vì sao chọn |
| :-- | :-- | :-- |
| **Căn chỉnh hàm mục tiêu thay thế với mục tiêu thật** (*surrogate alignment*) | O1–O4 | Thuật toán chỉ tốt bằng thước đo nó tối ưu |
| **Portfolio + chọn theo cùng khóa** | O5 | Các ứng viên xếp chặt chỉ thắng khi thật sự cứu được việc; không cần luật "khi nào dùng gì" |
| **Chấp nhận chỉ khi không tệ hơn** (*monotone acceptance / elitism*) | O5, O6 (`key ≤ key cũ`), O9 (`k[:6] ≤ base[:6]`) | Đảm bảo mỗi bước mới không thể làm lịch tệ đi ⇒ an toàn khi thêm bước |
| **Khởi động ấm** (*warm start*) | O6 | Tái sử dụng lời giải greedy đã polish thay vì dựng lại |
| **Thuật toán anytime + dừng sớm** | O6/O8 (`stall_limit = 20`, ngân sách theo đồng hồ) | Luôn có lời giải hợp lệ khi hết giờ, không lãng phí vòng lặp vô ích |
| **Phân bổ ngân sách theo phần còn lại** | Controller (0.90 s, chỉ leo thang khi còn ≥ 0.30 s) | Biến SLA thành bất biến cứng |
| **Tiền tố tổng + ghi nhớ** (*prefix sums / memoization*) | `pref_hard`, `peak_run`, 3 cache | Giữ chi phí mô hình chính xác hơn ở mức O(1) mỗi truy vấn |
| **Lập luận phản thực tế** | `_has_counterfactual_better_window` | Chỉ phạt khi có lựa chọn tốt hơn **thật sự khả thi** |

---

## 9. Cách đảm bảo kết quả chạy đúng

| Lớp kiểm thử | Làm gì | Bắt được loại lỗi nào |
| :-- | :-- | :-- |
| **Kiểm thử vi sai** (*differential*) | Engine vs máy chấm trên 11 đề đại diện: sốc +25% và số CRITICAL phải **bằng đúng** | Mô hình nội bộ trôi khỏi máy chấm |
| **Cặp đối chứng** | Ví dụ dựng tay: năng lượng 2 không phải đỉnh; off-peak chỉ khi cửa sổ có khe tốt hơn; đệm hấp thụ sốc nhưng thói quen tổng hợp thì không | Đúng các phản ví dụ mà mô hình cũ chấm sai |
| **Thuộc tính / bất biến** | ALNS ấm không bao giờ trả lịch tệ hơn; lấp thói quen không thêm lỗi; quá tải không tệ hơn sàn xếp chặt; đề khả thi xếp đủ việc; tuần LOOSE tất định | Hồi quy hành vi khi sửa sau này |
| **SLA đo bằng đồng hồ thật** | `perf_counter` quanh `solve_adaptive` < 1000 ms (OVERLOAD #1005, #1008) | Code cũ fail (1100 ms) ⇒ test thực sự bắt được lỗi |
| **Kiểm chứng ngược test** | Chạy 41 test mới trên code baseline ⇒ **25/41 fail** | Chứng minh test không "luôn xanh" |
| **Tập holdout** | 100 đề fuzz seed `2001–2040` chưa từng xem khi tinh chỉnh | Học vẹt bộ đề chính (CT log #6, #16) |
| **Đề có witness** | Fuzz LOOSE/TIGHT có lịch chứng nhân xếp đủ việc | Biết chắc "sót việc" là lỗi thuật toán, không phải đề vô nghiệm |
| **Hồi quy toàn bộ** | 354 pytest + 309 `clean_runner` + CLI full/fuzz ALL PASS (trước merge); sau merge `main`: 512 pass, 7 fail **trùng y hệt** trên `main` gốc (thiếu `pypdf`, test chat/LLM) | Không phá tính năng khác |
| **Benchmark sau merge** | So `final.json` với lần chạy sau merge: cùng verdict 30/15/15, cùng 100 CRITICAL, max 856 ms | Merge không làm mất tối ưu |
| **Đo cô lập** | Không chạy 2 benchmark song song (ALNS phụ thuộc đồng hồ) | Kết quả nhiễu do CPU bận |
