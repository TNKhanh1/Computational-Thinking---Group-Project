# Báo Cáo Rà Soát Sâu & Sửa Lỗi Cục Bộ Trên Nhánh `main` (Đợt Deep Audit)

**Nhánh Git:** `main`  
**Điểm xuất phát (base commit):** `75d8ccf`  
**Chuỗi commit sửa lỗi:** `33845d9` → `a1b48ce` (**12 commit sửa lỗi nhỏ**) + commit tài liệu này (**tổng 13 commit**)  
**Nguyên tắc thực hiện:** Chỉ sửa các lỗi nhỏ, rõ ràng, phạm vi hẹp, **tuyệt đối không can thiệp** thuật toán cốt lõi (`smartschedule/core/solvers/*`), hệ thống chấm chuẩn (`v1.0-alpha-plan/Testing_System/*`), bố cục giao diện UI hay luồng tương tác người dùng; mọi sửa đổi đều có kiểm thử hồi quy đi kèm trong [test_deep_audit_small_fixes.py](file:///E:/Computational%20Thinking/Project%20Repository/tests/logical/test_deep_audit_small_fixes.py) và đối chiếu trực tiếp với baseline `75d8ccf`. Các vấn đề kiến trúc / thiết kế lớn được **ghi chú giữ nguyên** tại Mục 4.

---

## 1. Tổng Quan Phạm Vi Thay Đổi (`75d8ccf` → `a1b48ce`)

Tổng khối lượng thay đổi trước tài liệu này gồm **32 tập tin** (`+1171` dòng thêm, `-140` dòng bớt — trong đó `+788` dòng là bộ test hồi quy `test_deep_audit_small_fixes.py`, và **0 dòng** trong `smartschedule/core/solvers/` hay `v1.0-alpha-plan/Testing_System/`):

| Nhóm / Tập tin | Thay đổi | Mục đích |
| :--- | :---: | :--- |
| [smartschedule/api/app.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/api/app.py#L188-L199) | `+11` | Chuyển tiếp 6 trường nhịp sinh học trong nhánh `/api/plan` chuẩn §7.3 |
| [smartschedule/api/biorhythm_advisor.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/api/biorhythm_advisor.py#L68-L700) | `+20 / -14` | Sửa crash `dict.task_id`, đồng bộ tóm tắt `HABIT`, default `AFTERNOON`, fallback alpha & tiêu đề |
| [smartschedule/api/chat/brain_executor.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/api/chat/brain_executor.py#L1044-L3810) | `+2 / -1` | Giữ `tasks_raw` trong phản hồi chặn `DEF-2`; xóa `hourly_levels` cũ khi LLM cập nhật mức năng lượng theo buổi |
| [smartschedule/api/chat/disruption_chat.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/api/chat/disruption_chat.py#L207-L1074) | `+6 / -5` | Giữ tiêu đề `pending_draft`, đọc đúng key `id`/`task`/`label` ở gợi ý overload, đổi UTC→`VN_TZ` |
| [smartschedule/api/chat/handlers.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/api/chat/handlers.py#L613-L625) | `+7` | Bảo toàn khung giờ của `deferred_conflicts` qua bộ lọc `DEF-3` |
| [smartschedule/api/chat/lifecycle_intents.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/api/chat/lifecycle_intents.py#L373-L735) | `+11 / -3` | Tách chuỗi `day_of_week` ngăn cách bởi dấu phẩy nhất quán qua `_split_event_days` |
| [smartschedule/api/chat/schedule_edit_handler.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/api/chat/schedule_edit_handler.py#L924-L927) | `+2` | Không cho `hidden["updates"]` ghi đè `preferred_window` vào chính `avoid_windows` |
| [smartschedule/api/chat/schedule_options.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/api/chat/schedule_options.py#L2497-L2525) | `+7 / -4` | Sửa `AUTO_PLACE_TRAY` dùng `start_slot=-1` và đếm đúng số block từ `tray_bids` |
| [smartschedule/api/v3_services.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/api/v3_services.py#L462-L870) | `+8 / -3` | Áp dụng `apply_profile_work_rhythm` trong `compute_solver_weights`, sửa glossary `HABIT`, hỗ trợ `BYDAY` có số thứ tự |
| [smartschedule/core/cross_week_adapter.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/core/cross_week_adapter.py#L35) | `+1 / -1` | Thêm `"DISRUPTION_EVENT"` vào `ONE_WEEK_FIXED_EVENT_CATEGORIES` |
| [smartschedule/core/grid_manager.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/core/grid_manager.py#L144-L268) | `+2 / -2` | Bọc `% SLOTS_PER_DAY` cho wake-up buffer qua nửa đêm ngày 0 & sửa thông báo `0..{total_slots}` |
| [smartschedule/core/ics_importer.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/core/ics_importer.py#L112) | `+1 / -1` | Cho phép `BYDAY` dạng thứ tự (`1MO`, `-1FR`) trong `_extract_bydays` |
| [smartschedule/core/overload_triage.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/core/overload_triage.py#L31-L493) | `+73 / -18` | Chống nhân đôi buffer ở `SHORTEN_TASK`, chặn `target_task_id` sai trả `NO_OP`, giới hạn `ALLOW_SPLIT` & sửa `POSTPONE_LOWEST` Tuần 2 |
| [smartschedule/nlp/chat_brain.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/nlp/chat_brain.py#L1947-L2395) | `+49 / -38` | Sanitize `fixed_events_to_add` & `delete_target.target_ids`; truyền `api_key_override` thread-safe thay vì sửa `os.environ` |
| [smartschedule/nlp/clause_condenser.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/nlp/clause_condenser.py#L533) | `+2 / -1` | Dùng `parse_iso_datetime` quy đổi UTC→`VN_TZ` trong `_resolve_now_weekday` |
| [smartschedule/nlp/context_router.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/nlp/context_router.py#L12-L210) | `+6 / -1` | Gỡ Markdown code-fence ```` ```json ```` ở nhánh fallback đọc `resp.text` |
| [smartschedule/nlp/hybrid_pipeline/hybrid_parser.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/nlp/hybrid_pipeline/hybrid_parser.py#L350-L435) | `+23 / -4` | Bọc `try/except ValueError` cho 4 chỗ khởi tạo `datetime(...)` từ ngày không hợp lệ |
| [smartschedule/nlp/hybrid_pipeline/parser.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/nlp/hybrid_pipeline/parser.py#L1125-L1150) | `+4 / -1` | Sửa `UnboundLocalError: fl_notes` khi phát hiện chu trình phụ thuộc `E_DAG_CYCLE` |
| [smartschedule/nlp/llm_providers.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/nlp/llm_providers.py#L65-L185) | `+9 / -7` | Hỗ trợ tham số `api_key_override` trong `_provider_settings`, `is_provider_configured`, `plan_with_openai_compatible` |
| [smartschedule/nlp/parser_controller.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/nlp/parser_controller.py#L157) | `+2 / -1` | Dùng `parse_iso_datetime` quy đổi UTC→`VN_TZ` trong `_resolve_now_day` |
| [smartschedule/ui/app.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/app.js#L2030-L4285) | `+20 / -3` | Kiểm tra hợp lệ + undo M7, đồng bộ `effMult` `HABIT`, dọn `pinnedBlocks` habit dư tần suất |
| [smartschedule/ui/js/api.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/js/api.js#L10-L27) | `+7 / -5` | Đọc `await res.text()` đúng 1 lượt tránh `TypeError: body stream already read` |
| [smartschedule/ui/js/chat-assistant.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/js/chat-assistant.js#L314-L321) | `+8 / -3` | Đọc `s.message_vi \|\| s.reason_vi \|\| s.shift` cho thẻ `preference_shifts` & ẩn nếu rỗng |
| [smartschedule/ui/js/input-drawer.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/js/input-drawer.js#L975-L980) | `+2` | Khôi phục `alpha_light=1.2`, `alpha_heavy=1.35` khi chuyển từ `HABIT_RARELY` sang `COGNITIVE_LOAD` |
| [smartschedule/ui/js/onboarding.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/js/onboarding.js#L13-L99) | `+11 / -6` | Chặn giờ ngủ trùng nhau (`diff === 0 → 0`) & ngoài 6–16h; đồng bộ nhãn hệ số `estimate_habit` |
| [smartschedule/ui/js/past-and-weekly-review.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/js/past-and-weekly-review.js#L455-L565) | `+21 / -2` | Chống race `autoAdvanceTimer` / `expectedStep` trong modal Weekly Bio Review |
| [smartschedule/ui/js/quick-add-task.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/js/quick-add-task.js#L435-L442) | `+7 / -7` | Map thứ tiếng Việt (`"thứ hai"`..`"cn"`) sang chuẩn `"Monday".."Sunday"` thay vì `"Mon".."Sun"` |
| [smartschedule/ui/js/render-benchmark.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/js/render-benchmark.js#L260-L273) | `+9` | Giữ focus & vị trí con trỏ `setSelectionRange` cho `#inpGlossaryFilter` khi re-render |
| [smartschedule/ui/js/render-biorhythm.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/js/render-biorhythm.js#L139-L734) | `+42 / -9` | Sửa night `%`, `"đúng 1 tiếng"`, escape `estHabit`, chặn ngủ trùng/ngoài 6–16h, merge `sleep_schedule`, guard `autoAdvanceTimer` |
| [smartschedule/ui/js/render-weights.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/js/render-weights.js#L202-L215) | `+9` | Giữ focus & vị trí con trỏ `setSelectionRange` cho `#inpWeightsGlossaryFilter` khi re-render |
| [smartschedule/ui/js/utils.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/js/utils.js#L508-L526) | `+6 / -1` | Hỗ trợ `buffer_mode="NONE"` và làm tròn gần nhất bội 15 cho `HABIT` trong `computeBufferPreview` |
| [tests/logical/test_deep_audit_small_fixes.py](file:///E:/Computational%20Thinking/Project%20Repository/tests/logical/test_deep_audit_small_fixes.py) | `+788` | 21 test hồi quy & hợp đồng thuần Python cho toàn bộ 12 commit |

---

## 2. Chi Tiết 12 Commit Sửa Lỗi Cục Bộ (`33845d9` → `a1b48ce`)

### 2.1. `33845d9` — `fix(overload): prevent SHORTEN_TASK double-buffering and guard stale target_task_id`
- **Tệp:** [overload_triage.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/core/overload_triage.py#L356-L410)
- **Nguyên nhân:**
  1. Khi áp dụng `SHORTEN_TASK`, `apply_triage_option` gán thẳng thời lượng *đã trừ hao* (`new_dur = old_dur - cut`, vốn tính từ `get_planned_duration_min()`) ngược lại vào `target_task.duration_min` nhưng giữ nguyên `buffer_mode="COGNITIVE_LOAD"` và `buffer_multiplier > 1.0`. Khi `solve_schedule` chạy lại, task bị nhân buffer **lần 2** (VD: task 90p L3 → đệm thành 135p → rút 15p xuống 120p → solver nhân tiếp `×1.35` thành **165p**, làm quá tải nặng hơn). Ngoài ra nhánh `else` fallback thiếu chốt giảm tối thiểu 15p khi `round_up_to_15(int(old_dur * 0.7))` không giảm.
  2. Khi `resolved_target_id` không có trong `cloned_tasks` (ID cũ/stale từ preview trước), `target_idx` khởi tạo là `0` nên âm thầm xóa hoặc sửa nhầm `cloned_tasks[0]`.
- **Cách sửa:**
  1. Đặt `target_task.buffer_mode = "NONE"`, `target_task.buffer_multiplier = 1.0`, cập nhật `model_fields_set`; đảm bảo nhánh fallback luôn rút ít nhất 15p nếu `old_dur > 15`.
  2. Khởi tạo `target_idx: Optional[int] = None`; nếu không tìm thấy `resolved_target_id`, trả về `action="NO_OP"` nguyên vẹn `cloned_tasks`.
- **Test hồi quy:** `test_shorten_task_no_double_buffer`, `test_apply_triage_stale_target_task_id_returns_noop`.

### 2.2. `ea8b083` — `fix(overload): cap ALLOW_SPLIT max_chunk_min and fix POSTPONE_LOWEST Week-2 progression`
- **Tệp:** [overload_triage.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/core/overload_triage.py#L31-L493)
- **Nguyên nhân:**
  1. `ALLOW_SPLIT` đặt `is_splittable = True`, `min_chunk_min = 45` nhưng giữ nguyên `max_chunk_min` (thường là `180+` ở task atomic tạo từ chat) hoặc không hạ cho task 60–90p (khiến `45 <= dur <= 90` vẫn nguyên 1 cục), nên giải thuật chia không phát huy tác dụng.
  2. `POSTPONE_LOWEST` chỉ kiểm tra chuỗi thô `deadline_day.lower() in ("sunday", "next monday")` thay vì slot thật (`resolve_deadline_slot`), nên task ở `"Next Tuesday".."Next Sunday"` hoặc dùng trường ISO `due` ở Tuần 2 bị kéo **lùi ngược về Tuần 1 `"Sunday"`**, `"Next Monday"` đứng yên no-op, vẫn gợi ý dời ở `"Next Sunday"`, và không xóa `start_after` nếu bị kẹt sau hạn mới.
- **Cách sửa:**
  1. Tính `planned_min`: `> 90` → `(45, 90)`; `>= 60` → chia đôi làm tròn 15 `(min, max <= 45)`; `< 60` → `(min(45, planned), min(90, planned))`; đặt `work_rhythm = None` và cập nhật `model_fields_set`.
  2. Bổ sung helper `_next_postpone_day(task, week_start_iso)` tiến dần theo slot (`< 672 → "Sunday"`, `< 768 → "Next Monday"`, `< 1344 → "Next Sunday"`, `>= 1344 → None`), lọc ứng viên trong `build_triage_options`, và xóa `start_after` trong `apply_triage_option` nếu `sa_slot + planned_slots > new_dl_slot`.
- **Test hồi quy:** `test_allow_split_caps_max_chunk_for_atomic_and_short_tasks`, `test_postpone_lowest_week2_progression_and_horizon_guard`.

### 2.3. `12d164c` — `fix(chat,grid): fix disruption suggestion keys/title preservation, DEF-3 deferred times, tray auto-place, and 14-day bounds message`
- **Tệp:** [disruption_chat.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/api/chat/disruption_chat.py#L373-L1074), [handlers.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/api/chat/handlers.py#L613-L625), [schedule_options.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/api/chat/schedule_options.py#L2497-L2525), [grid_manager.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/core/grid_manager.py#L266-L268), [brain_executor.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/api/chat/brain_executor.py#L1044)
- **Nguyên nhân & Cách sửa:**
  1. `disruption_chat.py` đọc `opt.get("option_id")` / `opt.get("target_task_id")` thay vì key thật `opt.get("id")` / `opt.get("task")` → chuyển sang ưu tiên `id`/`task`/`label` với fallback tương thích ngược. Đồng thời mở rộng điều kiện giữ `draft["title"]` khi câu follow-up chỉ có giờ nên bị làm sạch thành `"Lịch bận cố định"`.
  2. `handlers.py` bộ lọc `DEF-3` cắt nhầm khung giờ của các lịch trùng đã dời (`deferred_conflicts`) khỏi câu trả lời AI → thêm `start_time`/`end_time` của `deferred_conflicts` vào `actual_clock_tokens`.
  3. `schedule_options.py` `AUTO_PLACE_TRAY` gán nhầm `start_slot: 0, end_slot: 4` cho ô trong khay phải và tính `placed_cnt = len(tray_cells) - len(overflow)` → đổi sang `-1, -1` và đếm đúng bằng tập `tray_bids` có mặt trong `repacked`.
  4. `grid_manager.py` báo cứng `"0..672"` kể cả trên lưới 14 ngày → đổi sang `0..{self.total_slots}`.
  5. `brain_executor.py` phản hồi chặn `DEF-2` truyền `tasks_raw=[]` làm mất danh sách việc khi cập nhật UI → truyền `list(tasks_raw or [])`.
- **Test hồi quy:** `test_disruption_draft_keeps_title_and_14_day_bounds_message`, `test_disruption_overload_suggestion_mapping_and_tray_auto_place_source`.

### 2.4. `e314d5c` — `fix(biorhythm): fix unplaced dict crash in reschedule-unconfirmed and align HABIT buffer summary and defaults`
- **Tệp:** [biorhythm_advisor.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/api/biorhythm_advisor.py#L68-L700)
- **Nguyên nhân & Cách sửa:**
  1. `reschedule_unconfirmed_past_task` truy cập `{u.task_id for u in out.unplaced_tasks}` dù `out.unplaced_tasks` chứa `dict`, gây sập `AttributeError` → đọc an toàn cả `dict` lẫn object (`isinstance(u, dict)`).
  2. `build_human_biorhythm_summary` kiểm tra `alpha_heavy` trước `buffer_mode`, khiến chế độ `HABIT` hiển thị sai hệ số `1.35/1.50`, và in `"1 tiếng → dành 1 tiếng"` khi `ex_60_min == 60` (`HABIT + SOMETIMES = 1.10`) → kiểm tra `buf_mode` trước (`COGNITIVE_LOAD`, `NONE`, `HABIT: 1.25 / 1.10 / 1.00`) và dùng `"1 tiếng → đúng 1 tiếng"` khi `ex_60_min <= 60`.
  3. Chỉnh fallback `"AFTERNOON"` ở dòng `70` & `304` thành `(2, 3, 1, 1)` khớp `CircadianEnergyProfile`; lấy `HABIT_COGNITIVE_ALPHAS[cur_est_habit][1]` cho `alpha_heavy` tại dòng `386`; bỏ dấu cách thừa đầu `headline_vi` tại dòng `463`.
- **Test hồi quy:** `test_reschedule_unconfirmed_past_task_handles_unplaced_dict`, `test_biorhythm_summary_habit_multipliers_and_afternoon_default`.

### 2.5. `57d77f3` — `fix(biorhythm,api): clear stale hourly_levels on LLM profile edit, forward §7.3 profile fields, sync solver-weights rhythm, and wrap midnight wake-up buffer`
- **Tệp:** [brain_executor.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/api/chat/brain_executor.py#L3808-L3809), [app.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/api/app.py#L188-L199), [v3_services.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/api/v3_services.py#L462-L592), [grid_manager.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/core/grid_manager.py#L144)
- **Nguyên nhân & Cách sửa:**
  1. `brain_executor.py` khi LLM sửa `morning_level`/`afternoon_level`/`evening_level`/`night_level` nhưng không xóa `base_ep["hourly_levels"]`, thì `get_energy_for_slot` tiếp tục ưu tiên `hourly_levels` cũ → đặt `base_ep["hourly_levels"] = None`.
  2. `app.py` nhánh `/api/plan` theo format §7.3 bỏ qua 6 trường `energy_profile`, `default_work_rhythm`, `pacing_style`, `recovery_style`, `late_evening_energy`, `bio_quiz_meta` → chuyển tiếp đầy đủ từ `profile` / `payload`.
  3. `v3_services.py` `compute_solver_weights` thiếu bước gọi `ScheduleController.apply_profile_work_rhythm` làm độ dài chunk hiển thị ở bảng trọng số lệch với solver thật, và glossary ghi nhầm `HABIT: 1.0 / 1.15 / 1.30` → gọi đủ `apply_profile_work_rhythm` và sửa thành `1.00 / 1.10 / 1.25`.
  4. `grid_manager.py` tính `idx = day_base + effective_end_offset + k` nên khi dậy sát nửa đêm (VD `23:45` + 30p đệm), slot đệm tràn sang ngày hôm sau ở Ngày 0 hoặc ra ngoài lưới → bọc modulo `% SLOTS_PER_DAY`.
- **Test hồi quy:** `test_parse_plan_request_section_7_3_forwards_biorhythm_fields`, `test_compute_solver_weights_applies_work_rhythm_and_habit_glossary`, `test_grid_manager_wake_up_buffer_wraps_day0_midnight`, `test_llm_update_profile_clears_stale_hourly_levels`.

### 2.6. `98b648e` — `fix(ui): guard biorhythm night pct, sleep validation, XSS escaping, and quiz auto-advance timer race`
- **Tệp:** [render-biorhythm.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/js/render-biorhythm.js#L139-L734), [past-and-weekly-review.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/js/past-and-weekly-review.js#L455-L565)
- **Nguyên nhân & Cách sửa:**
  1. `render-biorhythm.js`: trừ cố định `-6%` cho Đêm muộn kể cả khi `night_level` bằng 2 hoặc 3 (`nLvl === 1 ? -6 : 0`); sửa `"1 tiếng → đúng 1 tiếng"` khi `ex60 <= 60`; merge default `sleep_schedule` khi object rỗng; bọc `esc(estHabit)`; chặn `sTime === eTime` hoặc `diffMin` ngoài khoảng 6–16 tiếng.
  2. Chặn lỗi bấm nhanh / bấm Prev khi `setTimeout` chuyển câu tự động trong Quiz & Weekly Review vẫn chạy bằng biến `autoAdvanceTimer` (`clearTimeout`) + đối chiếu `step === expectedStep`.
- **Test hồi quy:** `test_biorhythm_ui_night_pct_sleep_validation_and_timer_guards`.

### 2.7. `13686f8` — `fix(ui): restore COGNITIVE_LOAD alphas in input-drawer, align buffer preview/onboarding/calibration guards`
- **Tệp:** [input-drawer.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/js/input-drawer.js#L975-L980), [app.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/app.js#L3055-L4285), [utils.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/js/utils.js#L508-L526), [onboarding.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/js/onboarding.js#L13-L99)
- **Nguyên nhân & Cách sửa:**
  1. `input-drawer.js`: chuyển từ `HABIT_RARELY` (`alpha=1.0`) quay lại `COGNITIVE_LOAD` giữ nguyên `alpha=1.0` (không đệm gì cả) → tự khôi phục `1.2 / 1.35` nếu `<= 1.0`.
  2. `app.js`: `applyRecommendedCalibrationAlpha` bổ sung kiểm tra `Number.isFinite(...) && >= 1.0` và `pushUndoSnapshot(state, "áp dụng hệ số đệm M7")`; phần tóm tắt đồng bộ `effMult` cho `HABIT`/`NONE` thay vì ưu tiên `comm.alpha_heavy` trước.
  3. `utils.js` `computeBufferPreview`: hỗ trợ `NONE`/`OFF`/`DISABLED`/`NO_BUFFER` (`mult=1.0`) và làm tròn gần nhất bội 15 trong chế độ `HABIT`.
  4. `onboarding.js`: trả `0` khi `sMin === eMin` để chặn `sleep_start == sleep_end` lọt thành 24h, giới hạn `6–16` tiếng, và chỉnh nhãn thành `(×1.00)`, `(×1.15–1.25)`, `(×1.25–1.50)`.
- **Test hồi quy:** `test_ui_buffer_preview_onboarding_calibration_and_input_drawer_guards`.

### 2.8. `aa1e8bc` — `fix(nlp): prevent UnboundLocalError on cyclic subtask DAG and guard invalid dates in hybrid_parser`
- **Tệp:** [parser.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/nlp/hybrid_pipeline/parser.py#L1125-L1150), [hybrid_parser.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/nlp/hybrid_pipeline/hybrid_parser.py#L350-L435)
- **Nguyên nhân & Cách sửa:**
  1. `parser.py` gọi `fl_notes.append(...)` tại Bước 7b trước khi biến `fl_notes` được gán ở Bước 8 (`detect_first_layer_input_anomalies`), nên hễ đồ thị subtask có chu trình là văng `UnboundLocalError` → dời thao tác thêm ghi chú chu trình xuống sau Bước 8.
  2. `hybrid_parser.py` dựng `datetime(...)` trực tiếp từ số ngày/tháng bắt được (VD `February 30` hoặc `02/31`), gây văng `ValueError` → bọc `try/except ValueError` để gắn `E_DEADLINE_CONTRADICTION` an toàn.
- **Test hồi quy:** `test_cyclic_subtasks_no_unbound_local_error`, `test_hybrid_parser_invalid_calendar_date_no_crash` (+ 200/200 `verify_hybrid_200.py`).

### 2.9. `c9739fb` — `fix(chat,core): preserve avoid_windows over hidden updates, split comma FixedEvent days, and include DISRUPTION_EVENT in one-week filter`
- **Tệp:** [schedule_edit_handler.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/api/chat/schedule_edit_handler.py#L924-L927), [lifecycle_intents.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/api/chat/lifecycle_intents.py#L373-L735), [cross_week_adapter.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/core/cross_week_adapter.py#L35)
- **Nguyên nhân & Cách sửa:**
  1. `schedule_edit_handler.py`: nếu `hidden["updates"]` chứa `preferred_window` trùng vào buổi user yêu cầu tránh (`avoid_windows`), vẫn ghi đè ngược lại → bỏ qua cập nhật `preferred_window` nếu nằm trong `avoid_windows`.
  2. `lifecycle_intents.py`: 3 điểm xử lý `FixedEvent.day_of_week` bọc `[event_days]` khi là string `"Monday, Wednesday, Friday"`, làm không khớp từng thứ khi xóa/tìm kiếm → tách qua helper `_split_event_days`.
  3. `cross_week_adapter.py`: `ONE_WEEK_FIXED_EVENT_CATEGORIES` thiếu `"DISRUPTION_EVENT"`, khiến sự cố loại này lọt sang Tuần 2 → bổ sung vào `frozenset`.
- **Test hồi quy:** `test_split_event_days_and_disruption_event_one_week_strip`.

### 2.10. `d93ad0b` — `fix(nlp): sanitize fixed_events_to_add/target_ids, strip context_router JSON fences, and pass DeepSeek key override thread-safely`
- **Tệp:** [chat_brain.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/nlp/chat_brain.py#L1947-L2395), [llm_providers.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/nlp/llm_providers.py#L65-L185), [context_router.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/nlp/context_router.py#L12-L210)
- **Nguyên nhân & Cách sửa:**
  1. `_sanitize_plan_payload_dict` mới sanitize `fixed_event_to_add` (số ít), bỏ sót danh sách `fixed_events_to_add` và trường `delete_target.target_ids` nếu LLM trả `str` hoặc `null` → chuẩn hóa đầy đủ cả hai.
  2. `chat_brain.py` trước đây ghi/xóa `os.environ["DEEPSEEK_API_KEY"]` theo biến toàn cục của process (không an toàn khi nhiều request đồng thời) → truyền thẳng tham số `api_key_override` vào `is_provider_configured` và `plan_with_openai_compatible`.
  3. `context_router.py` đọc fallback `resp.text` không bóc ```` ```json ... ``` ```` → strip hàng rào Markdown trước khi gọi `model_validate_json`.
- **Test hồi quy:** `test_chat_brain_sanitizes_fixed_events_and_target_ids`, `test_deepseek_api_key_override_threadsafe_and_context_router_fences`.

### 2.11. `0bc1250` — `fix(core,nlp): support ordinal BYDAY in ICS parsers and convert UTC timestamps to VN_TZ consistently`
- **Tệp:** [ics_importer.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/core/ics_importer.py#L112), [v3_services.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/api/v3_services.py#L861-L870), [clause_condenser.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/nlp/clause_condenser.py#L533), [parser_controller.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/nlp/parser_controller.py#L157), [disruption_chat.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/api/chat/disruption_chat.py#L207)
- **Nguyên nhân & Cách sửa:**
  1. Regex `BYDAY=([A-Z,]+)` bỏ qua quy tắc lặp có số thứ tự như `1MO`, `-1FR`, `2TU` → mở rộng regex `([0-9A-Z,+\-]+)` và lấy 2 ký tự cuối `[-2:]`.
  2. 3 hàm lấy thứ từ `now`/`planning_week_start` (`_resolve_now_weekday`, `_resolve_now_day`, `_resolve_immediate_now_window`) dùng `datetime.fromisoformat(...replace("Z", "+00:00"))` nhưng quên chuyển sang múi giờ Việt Nam `+07:00`, làm sai thứ khi chuỗi đầu vào là UTC tối muộn (VD `2026-11-02T20:00:00Z` là `03:00` Thứ Ba giờ VN nhưng vẫn trả về Thứ Hai) → thống nhất gọi `parse_iso_datetime` từ `smartschedule.core.utils`.
- **Test hồi quy:** `test_ordinal_byday_ics_and_utc_vntz_day_resolution`.

### 2.12. `a1b48ce` — `fix(ui): fix Vietnamese weekday map in quick-add-task, single-read error body in api.js, preference_shifts message, glossary focus, and stale habit pins`
- **Tệp:** [quick-add-task.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/js/quick-add-task.js#L435-L442), [chat-assistant.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/js/chat-assistant.js#L314-L321), [api.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/js/api.js#L10-L27), [render-benchmark.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/js/render-benchmark.js#L260-L273), [render-weights.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/js/render-weights.js#L202-L215), [app.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/app.js#L2030-L2047)
- **Nguyên nhân & Cách sửa:**
  1. `quick-add-task.js` ánh xạ thứ tiếng Việt sang viết tắt `"Mon".."Sun"` → đổi sang `"Monday".."Sunday"`.
  2. `chat-assistant.js` đọc thiếu `s.message_vi` của `preference_shifts` và vẫn chèn thẻ rỗng nếu không có text → ưu tiên `s.message_vi || s.reason_vi || s.shift`, chỉ render khi có nội dung.
  3. `api.js` nhánh `!res.ok` gọi `await res.json()` rồi fallback `await res.text()` khiến body bị đọc 2 lần (`TypeError: body stream already read`) khi server trả text/HTML → đọc `await res.text()` đúng 1 lần rồi `JSON.parse`.
  4. `render-benchmark.js` & `render-weights.js` gõ mỗi chữ vào ô lọc thì re-render toàn view làm mất focus → lưu `selectionStart/End` và khôi phục focus + con trỏ sau khi render.
  5. `app.js` sau khi áp dụng profile / solve, các khối `PINNED` cũ của thói quen có dạng `<HABIT_ID>_H<k>` không bị dọn nếu giảm `frequency_per_week` hoặc xóa thói quen → lọc đối chiếu theo `habitFreqMap`.
- **Test hồi quy:** `test_commit12_ui_contracts`.

---

## 3. Phân Tích Chuyên Sâu 2 Chủ Đề Trọng Tâm

### 3.1. Khi ép xếp nhiều việc cho conflict → gợi ý sửa có hợp lý không?
- **Những điểm bất hợp lý đã xử lý ở Commits 1–3:**
  - Chọn rút ngắn việc (`SHORTEN_TASK`) có thể làm task **phình giờ ngược trở lại** do bị nhân đệm lần 2.
  - Chọn chia nhỏ (`ALLOW_SPLIT`) không giảm `max_chunk_min`, khiến nhiều task tạo từ chat (`max_chunk_min=180+`) hay task `60–90p` vẫn không chia được.
  - Chọn dời hạn (`POSTPONE_LOWEST`) kéo **lùi ngược** task Tuần 2 về `Sunday` Tuần 1, vẫn gợi ý dời ở `Next Sunday`, và không gỡ `start_after` trễ.
  - ID cũ hết hiệu lực âm thầm tác động lên `tasks[0]`; còn ở luồng `disruption_chat`, chip gợi ý overload mất `id`/`task`/`label` do đọc sai tên field.
- **Hiện trạng sau sửa:** Bộ gợi ý O1–O4 nhất quán về thời lượng, chia chặng, tiến trình Tuần 1→Tuần 2, và map đúng chip thao tác từ Disruption & Overload Modal; phần bất cập còn lại thuộc thiết kế lớp chat/solver được liệt kê ở Mục 4.

### 3.2. Nhịp sinh học: chỉnh 1 trọng số nhỏ thì lịch có đổi theo không?
- **Có — đường truyền đã thông suốt ở các điểm chính (đã vá thêm bằng Commits 4–7):**
  - Chỉnh mức năng lượng từng buổi (`morning/afternoon/evening/night_level`, chọn Preset hoặc kéo sóng SVG) chảy xuyên suốt tới điểm xếp slot của `SCORED_GREEDY`, `HYBRID_ALNS` và `BACKTRACK`, tác động mạnh nhất lên bài nặng `cognitive_load == 3`. Trước đây bị nghẽn khi sửa bằng Chat LLM (vì `hourly_levels` cũ không được xóa) và endpoint §7.3 (rơi 6 trường sinh học) — hiện đã thông.
  - Chỉnh `alpha_light`, `alpha_heavy`, `estimate_habit`, `sleep_schedule` ảnh hưởng trực tiếp tới `planned_duration_min` và lưới khả dụng; các sai lệch hiển thị `HABIT` vs `COGNITIVE_LOAD` và tụt alpha ở Input Drawer đã được đồng bộ.
- **Những trường hợp chỉnh xong lịch VẪN không đổi (do thiết kế hiện tại, xem thêm Mục 4):**
  1. Thuật toán đang chọn là `EDF`, `LST` hoặc `WSPT` (chủ đích chỉ dùng hạn chót / slack / Smith ratio).
  2. Task chỉ có `cognitive_load == 1` hoặc `2` (trọng số sinh học của L2 rất nhỏ so với ưu tiên làm sớm `EARLY_FINISH`).
  3. Đổi `default_work_rhythm` (`LIGHT`/`BALANCED`/`FLOW`) với task tạo từ UI/Chat đã serialize sẵn `max_chunk_min: 90` vào `model_fields_set`.

---

## 4. Ghi Chú Các Lỗi Lớn / Thiết Kế (NOTE ONLY — Không Tự Ý Sửa)

Các điểm sau có phạm vi ảnh hưởng tới thiết kế sản phẩm, UI flow hoặc lõi thuật toán trong `smartschedule/core/solvers/*` nên chỉ ghi nhận để cân nhắc ở phase riêng:

- **Conflict & Overload Triage:**
  - `DEF-2` ở [brain_executor.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/api/chat/brain_executor.py#L952-L978): Khi UI gửi kèm `current_schedule`, `validate_fixed_interval_against_definition` có thể chặn sớm việc xếp giờ cố định trước khi xuống tới nhánh mở khóa/dời ô ở [handlers.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/api/chat/handlers.py#L400-L480).
  - Thẻ overload ngay trong khung chat (`_renderEdgeCaseCard` tại [chat-assistant.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/js/chat-assistant.js#L93)) hiện là dead-code vì [app.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/app.js#L838) gán `edgeCase: null` (trừ luồng Disruption).
  - `SHORTEN_TASK` với `new_dur > 90` vẫn chia `min_chunk_min = max_chunk_min = 15` (giữ theo yêu cầu benchmark `T06`).
  - `SKIP_HABIT` preview xóa task tạm nhưng commit sau đó chưa tự tắt tương ứng trong `personal_habits`; `/api/overload/preview` cũng trả task đã nhân buffer về `resolved_tasks`.
  - [local_repair.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/core/solvers/local_repair.py): `total_free` đếm cả slot quá khứ trước `now_slot` (`L1066`), `tasks_unplaced` có thể âm khi có habit (`L1051-1053`), và `_repair_ripple_shift` có thể chạm khối `PINNED` (`L718`).

- **Nhịp Sinh Học & Trọng Số Solver:**
  - `default_work_rhythm` bị bỏ qua ngầm trên task đã mang sẵn `min_chunk_min`/`max_chunk_min` trong `model_fields_set`.
  - Trọng số sinh học của task `cognitive_load == 2` yếu (`-1.2 * avg_e`), dễ bị `EARLY_FINISH` (`4.5 * pos_frac`) lấn át và vắng mặt trong `evaluate_state_lex_key`.
  - Hai trường `late_evening_energy` và `daily_cap_prefer_min` mới dừng ở UI/metadata, chưa đi vào các solver.
  - [ergonomic_engine.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/core/ergonomic_engine.py): khối L3 bị `PINNED` vào giờ thấp điểm vẫn được tính như thể giữ slot Peak (`L563-566`, `L812-836`); sự cố 1 tuần `DISRUPTION` còn bị đếm trong `week_over_week` (`L391`).
  - `ScheduleController.expand_personal_habits` chỉ sinh habit cho Tuần 1 (dù `horizon_days = 14`) và habit vẫn bị nhân buffer khi `buffer_mode="COGNITIVE_LOAD"`.
  - Kéo sóng SVG đổi `energy_profile` nhưng nhãn `focus_preference` tổng hợp không tự nhảy theo đỉnh mới.
  - Test có sẵn [test_student_simulator_and_doc_parser.py::test_closed_loop_4_week_adaptation_convergence_and_latency](file:///E:/Computational%20Thinking/Project%20Repository/tests/logical/test_student_simulator_and_doc_parser.py) đang fail sẵn trên `main` (`assert 26.67 > 60.0`).

- **Kiến Trúc & Trạng Thái Khác:**
  - [storage.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/core/storage.py): các kết nối SQLite qua `_get_conn()` chưa bọc `contextlib.closing` đồng đều.
  - [cross_week_adapter.py](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/core/cross_week_adapter.py#L258-L271): bộ ước lượng tải chưa xét đủ vỡ mảnh khe trống theo ngày.
  - [input-drawer.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/js/input-drawer.js#L502-L511): xóa task trong drawer chưa tự dọn `depends_on` của các task khác và `pinnedBlocks` liên quan.
  - [undo-history.js](file:///E:/Computational%20Thinking/Project%20Repository/smartschedule/ui/js/undo-history.js): snapshot undo chưa lưu `incompletePastLogs`.

---

## 5. Kết Quả Kiểm Chứng Hồi Quy (So Với Baseline `75d8ccf`)

| Kiểm định / Lệnh | Baseline (`75d8ccf`) | Sau 12 Commit (`a1b48ce`) | Kết luận |
| :--- | :---: | :---: | :--- |
| `py_compile` (21 file `.py` đã sửa) | — | **21/21 OK** | Không lỗi cú pháp |
| `pytest tests/logical/test_deep_audit_small_fixes.py` | — | **21/21 Passed** (`2.70s`) | Phủ đủ toàn bộ 12 commit |
| `pytest tests/architecture tests/benchmark v1.0-alpha-plan/Testing_System/tests` | — | **68/68 Passed** (`49.46s`) | Bảo toàn toàn bộ kiến trúc & T01–T10 |
| `tests/fixtures/nl_cases/verify_hybrid_200.py` | — | **200/200 (100.0%)** (`1512.7 ms`) | Bộ 200 test NL đạt tuyệt đối |
| `tests/clean_runner.py --pass` | `497 Passed / 19 Failed / 516` | **`519 Passed / 18 Failed / 537`** | **0 lỗi phát sinh mới** (18 fail nền: 12 thiếu `node`, 2 thiếu `pypdf`, 3 test copy cũ, 1 test mô phỏng 4 tuần sẵn trên `main`) |
| `git diff --stat 75d8ccf..HEAD -- smartschedule/core/solvers/ v1.0-alpha-plan/Testing_System/` | `0` | **`0` (trống hoàn toàn)** | Không sửa bất kỳ dòng nào trong solver hay Testing_System |
