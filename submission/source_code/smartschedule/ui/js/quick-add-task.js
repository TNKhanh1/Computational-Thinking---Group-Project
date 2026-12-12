/**
 * User-First Quick Add Task Modal:
 *  - Clean 3-field form: Title, Duration (minutes), and Deadline (date/time or flexible).
 *  - If any field is omitted (or user clicks "Gợi ý AI"), calls POST /api/tasks/suggest-options
 *    and renders 3 selectable AI options grounded in real free slots.
 */

import { api } from "./api.js";
import { state } from "./state.js";
import {
  CATEGORY_LABELS,
  USER_LOAD_LABELS,
  WEEKDAYS_EN,
  WEEKDAYS_VI_SHORT,
  WINDOW_LABELS,
  addDays,
  computeSleepHours,
  dateAndTimeToDeadlineDay,
  esc,
  fmtDDMM,
  fmtISODate,
  getSleepSegmentsForDay,
  humanizeWeekdaysVi,
  parseHHMMToMin,
  parseWeekStartDate,
  renderAttachmentBoxHtml,
  resolveNowSlot,
  slotToDayIndex,
} from "./utils.js";

let activeQuickTab = "task"; // "task" | "fixed" | "habit"
let editingQuickFixedId = null;
let editingQuickHabitId = null;

function _renderQuickFixedPane(bodyEl, modalRoot, callbacks) {
  const comm = state.commitments || {};
  const sleep = comm.sleep_schedule || { daily_start_time: "23:30", daily_end_time: "06:30" };
  const sleepHrs = computeSleepHours(sleep.daily_start_time, sleep.daily_end_time);
  const fixedList = Array.isArray(comm.fixed_events) ? comm.fixed_events : [];
  const editingEv = editingQuickFixedId ? fixedList.find((e) => e.event_id === editingQuickFixedId) : null;
  const selDays = editingEv
    ? Array.isArray(editingEv.day_of_week)
      ? new Set(editingEv.day_of_week)
      : String(editingEv.day_of_week || "").toUpperCase() === "ALL"
        ? new Set(WEEKDAYS_EN)
        : new Set(String(editingEv.day_of_week || "").split(",").map((d) => d.trim()).filter(Boolean))
    : new Set(WEEKDAYS_EN);

  const rowsHtml = fixedList.length
    ? fixedList
        .map((ev) => {
          const dayTxt =
            String(ev.day_of_week || "").toUpperCase() === "ALL"
              ? "Hằng ngày (T2–CN)"
              : humanizeWeekdaysVi(Array.isArray(ev.day_of_week) ? ev.day_of_week.join(", ") : ev.day_of_week);
          return `
            <div class="summary-row" style="padding:8px 10px;">
              <div>
                <strong>${esc(ev.title)}</strong>
                <div class="mono" style="font-size:11px;color:var(--p-muted);">${esc(CATEGORY_LABELS[ev.category] || ev.category)} · ${esc(dayTxt)} · ${esc(ev.start_time)}–${esc(ev.end_time)}</div>
              </div>
              <div style="display:flex;gap:5px;flex-shrink:0;">
                <button type="button" class="btn btn-sm" data-quick-edit-fixed="${esc(ev.event_id)}">✏️ Sửa</button>
                <button type="button" class="btn btn-sm btn-danger" data-quick-del-fixed="${esc(ev.event_id)}">🗑️</button>
              </div>
            </div>`;
        })
        .join("")
    : `<div style="padding:12px;text-align:center;color:var(--p-muted);font-size:12.5px;">Chưa có bữa ăn hoặc lịch cố định nào.</div>`;

  const pane = bodyEl.querySelector("#quickSubPaneBody");
  if (!pane) return;
  pane.innerHTML = `
    <div style="display:flex;flex-direction:column;gap:12px;">
      <div class="card" style="padding:12px 14px;display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <span>😴 <strong>Giờ ngủ hằng đêm:</strong></span>
          <input type="time" id="inpQuickSleepStart" class="input mono" value="${esc(sleep.daily_start_time || "23:30")}" style="width:108px;min-height:32px;padding:3px 6px;" />
          <span>→</span>
          <input type="time" id="inpQuickSleepEnd" class="input mono" value="${esc(sleep.daily_end_time || "06:30")}" style="width:108px;min-height:32px;padding:3px 6px;" />
          <span class="badge ${sleepHrs < 6 ? "badge-danger" : "badge-ok"} mono">${sleepHrs}h/đêm</span>
        </div>
        <button type="button" class="btn btn-sm btn-primary" id="btnQuickSaveSleep">💾 Lưu giờ ngủ</button>
      </div>

      <form id="frmQuickFixedInline" class="card" style="padding:13px 14px;display:flex;flex-direction:column;gap:10px;">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
          <strong>${editingEv ? `✏️ Đang sửa: ${esc(editingEv.title)}` : "📌 Thêm lịch cố định (Ăn uống, Lớp học, Ca làm...)"}</strong>
          ${
            editingEv
              ? `<button type="button" class="btn btn-sm" id="btnQuickCancelEditFixed">Hủy sửa</button>`
              : `<button type="button" class="btn btn-sm btn-tonal" id="btnQuickAdd3Meals">+ Thêm nhanh 3 bữa ăn (Sáng/Trưa/Tối)</button>`
          }
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit, minmax(145px, 1fr));gap:8px;">
          <div class="field">
            <label>Tên hoạt động *</label>
            <input type="text" id="inpQuickFixedTitle" class="input" value="${esc(editingEv?.title || "")}" placeholder="VD: Ăn trưa, Lớp Giải tích..." required />
          </div>
          <div class="field">
            <label>Phân loại</label>
            <select id="selQuickFixedCat" class="select">
              <option value="MEAL" ${(editingEv?.category || "MEAL") === "MEAL" ? "selected" : ""}>🍽️ Bữa ăn hằng ngày</option>
              <option value="ACADEMIC_CLASS" ${editingEv?.category === "ACADEMIC_CLASS" ? "selected" : ""}>🏫 Lớp học trên trường</option>
              <option value="WORK" ${editingEv?.category === "WORK" ? "selected" : ""}>💼 Làm thêm / Họp</option>
              <option value="PERSONAL" ${editingEv?.category === "PERSONAL" ? "selected" : ""}>🏠 Sinh hoạt cố định</option>
            </select>
          </div>
          <div class="field">
            <label>Từ giờ</label>
            <input type="time" id="inpQuickFixedStart" class="input mono" value="${esc(editingEv?.start_time || "12:00")}" required />
          </div>
          <div class="field">
            <label>Đến giờ</label>
            <input type="time" id="inpQuickFixedEnd" class="input mono" value="${esc(editingEv?.end_time || "12:45")}" required />
          </div>
        </div>
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
          <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
            <span style="font-size:12px;color:var(--p-muted);">Lặp vào:</span>
            ${WEEKDAYS_EN.map(
              (en, i) => `<label style="display:inline-flex;align-items:center;gap:3px;font-size:12px;cursor:pointer;">
                <input type="checkbox" data-quick-fixed-day="${en}" ${selDays.has(en) ? "checked" : ""} />
                <span>${WEEKDAYS_VI_SHORT[i]}</span>
              </label>`
            ).join("")}
          </div>
          <button type="submit" class="btn btn-sm btn-primary">${editingEv ? "💾 Lưu thay đổi" : "➕ Thêm vào lịch"}</button>
        </div>
      </form>

      <div style="display:flex;flex-direction:column;gap:6px;max-height:190px;overflow-y:auto;">
        <strong style="font-size:12.5px;">Danh sách lịch cố định hiện có (${fixedList.length})</strong>
        ${rowsHtml}
      </div>
    </div>
  `;

  pane.querySelector("#btnQuickSaveSleep")?.addEventListener("click", async () => {
    const s = pane.querySelector("#inpQuickSleepStart")?.value || "23:30";
    const e = pane.querySelector("#inpQuickSleepEnd")?.value || "06:30";
    const hrs = computeSleepHours(s, e);
    if (hrs < 6) {
      callbacks.onToast?.("Giờ ngủ cần ít nhất 6 tiếng mỗi đêm.", "danger");
      return;
    }
    await callbacks.onMutateCommitments?.(
      () => {
        state.commitments.sleep_schedule = {
          ...(state.commitments.sleep_schedule || {}),
          daily_start_time: s,
          daily_end_time: e,
          is_hard_lock: true,
        };
      },
      "cập nhật giờ ngủ",
      `😴 Đã lưu khung giờ ngủ ${s} – ${e}!`
    );
    _renderQuickFixedPane(bodyEl, modalRoot, callbacks);
  });

  pane.querySelector("#btnQuickAdd3Meals")?.addEventListener("click", async () => {
    const meals = [
      { event_id: "MEAL_BREAKFAST", title: "Ăn sáng", day_of_week: "ALL", start_time: "07:00", end_time: "07:30", category: "MEAL" },
      { event_id: "MEAL_LUNCH", title: "Ăn trưa", day_of_week: "ALL", start_time: "12:00", end_time: "12:45", category: "MEAL" },
      { event_id: "MEAL_DINNER", title: "Ăn tối", day_of_week: "ALL", start_time: "18:30", end_time: "19:15", category: "MEAL" },
    ];
    await callbacks.onMutateCommitments?.(
      () => {
        const list = [...(state.commitments.fixed_events || [])];
        const ids = new Set(list.map((x) => x.event_id));
        for (const m of meals) {
          if (!ids.has(m.event_id)) list.push(m);
        }
        state.commitments.fixed_events = list;
      },
      "thêm 3 bữa ăn hằng ngày",
      "🍽️ Đã thêm khung 3 bữa ăn hằng ngày vào lịch!"
    );
    _renderQuickFixedPane(bodyEl, modalRoot, callbacks);
  });

  pane.querySelector("#btnQuickCancelEditFixed")?.addEventListener("click", () => {
    editingQuickFixedId = null;
    _renderQuickFixedPane(bodyEl, modalRoot, callbacks);
  });

  pane.querySelector("#frmQuickFixedInline")?.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const title = pane.querySelector("#inpQuickFixedTitle")?.value.trim();
    const category = pane.querySelector("#selQuickFixedCat")?.value || "MEAL";
    const start_time = pane.querySelector("#inpQuickFixedStart")?.value || "12:00";
    const end_time = pane.querySelector("#inpQuickFixedEnd")?.value || "12:45";
    const days = [...pane.querySelectorAll("[data-quick-fixed-day]:checked")].map((c) => c.getAttribute("data-quick-fixed-day"));
    if (!title || days.length === 0 || end_time <= start_time) {
      callbacks.onToast?.("Vui lòng nhập tên, chọn ít nhất 1 ngày và giờ kết thúc sau giờ bắt đầu.", "warn");
      return;
    }
    const evStartMin = parseHHMMToMin(start_time);
    const evEndMin = parseHHMMToMin(end_time);
    const sleepCfg = state.commitments?.sleep_schedule || { daily_start_time: "23:30", daily_end_time: "06:30" };
    const overlapsSleep = getSleepSegmentsForDay(sleepCfg).some((seg) => evStartMin < seg.endMin && evEndMin > seg.startMin);
    if (overlapsSleep) {
      callbacks.onToast?.(
        `⏰ Khung giờ ${start_time}–${end_time} bị trùng với giờ ngủ cố định (${sleepCfg.daily_start_time || "23:30"}–${sleepCfg.daily_end_time || "06:30"}).`,
        "danger"
      );
      return;
    }
    const day_of_week = days.length === 7 ? "ALL" : days.length === 1 ? days[0] : days;
    const editId = editingQuickFixedId;
    editingQuickFixedId = null;
    await callbacks.onMutateCommitments?.(
      () => {
        const list = [...(state.commitments.fixed_events || [])];
        if (editId) {
          const idx = list.findIndex((x) => x.event_id === editId);
          if (idx >= 0) list[idx] = { ...list[idx], title, category, start_time, end_time, day_of_week };
        } else {
          list.push({ event_id: `FE_${Date.now().toString().slice(-5)}`, title, category, start_time, end_time, day_of_week });
        }
        state.commitments.fixed_events = list;
      },
      editId ? `sửa lịch cố định "${title}"` : `thêm lịch cố định "${title}"`,
      `📌 Đã lưu lịch cố định "${title}"!`
    );
    _renderQuickFixedPane(bodyEl, modalRoot, callbacks);
  });

  pane.querySelectorAll("[data-quick-edit-fixed]").forEach((btn) =>
    btn.addEventListener("click", () => {
      editingQuickFixedId = btn.getAttribute("data-quick-edit-fixed");
      _renderQuickFixedPane(bodyEl, modalRoot, callbacks);
    })
  );
  pane.querySelectorAll("[data-quick-del-fixed]").forEach((btn) =>
    btn.addEventListener("click", async () => {
      const id = btn.getAttribute("data-quick-del-fixed");
      if (editingQuickFixedId === id) editingQuickFixedId = null;
      await callbacks.onMutateCommitments?.(
        () => {
          state.commitments.fixed_events = (state.commitments.fixed_events || []).filter((e) => e.event_id !== id);
        },
        "xóa lịch cố định",
        "🗑️ Đã xóa lịch cố định."
      );
      _renderQuickFixedPane(bodyEl, modalRoot, callbacks);
    })
  );
}

function _renderQuickHabitPane(bodyEl, modalRoot, callbacks) {
  const habits = Array.isArray(state.commitments?.personal_habits) ? state.commitments.personal_habits : [];
  const editingH = editingQuickHabitId ? habits.find((h) => h.habit_id === editingQuickHabitId) : null;
  const presets = [
    { label: "🏃 Thể dục · 4×45p", name: "Tập thể dục", win: "AFTERNOON", freq: 4, dur: 45 },
    { label: "📖 Đọc sách · 7×30p", name: "Đọc sách hằng ngày", win: "EVENING", freq: 7, dur: 30 },
    { label: "🌐 Ngoại ngữ · 5×30p", name: "Ôn ngoại ngữ", win: "MORNING", freq: 5, dur: 30 },
    { label: "🧘 Giãn cơ · 7×15p", name: "Thiền / Giãn cơ", win: "MORNING", freq: 7, dur: 15 },
  ];

  const rowsHtml = habits.length
    ? habits
        .map(
          (h) => `
          <div class="summary-row" style="padding:8px 10px;">
            <div>
              <strong>${esc(h.name)}</strong>
              <div class="mono" style="font-size:11px;color:var(--p-muted);">${h.frequency_per_week === 7 ? "Hằng ngày (7 buổi/tuần)" : `${h.frequency_per_week} buổi/tuần`} · ${h.duration_min}p/buổi · ${esc(WINDOW_LABELS[h.preferred_window] || h.preferred_window)}</div>
            </div>
            <div style="display:flex;gap:5px;flex-shrink:0;">
              <button type="button" class="btn btn-sm" data-quick-edit-habit="${esc(h.habit_id)}">✏️ Sửa</button>
              <button type="button" class="btn btn-sm btn-danger" data-quick-del-habit="${esc(h.habit_id)}">🗑️</button>
            </div>
          </div>`
        )
        .join("")
    : `<div style="padding:12px;text-align:center;color:var(--p-muted);font-size:12.5px;">Chưa có thói quen nào — chọn mẫu nhanh ở trên hoặc điền bên dưới nhé.</div>`;

  const pane = bodyEl.querySelector("#quickSubPaneBody");
  if (!pane) return;
  pane.innerHTML = `
    <div style="display:flex;flex-direction:column;gap:12px;">
      <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;">
        <span style="font-size:12px;color:var(--p-muted);">Mẫu nhanh:</span>
        ${presets.map((p, i) => `<button type="button" class="btn btn-sm btn-tonal" data-quick-habit-preset="${i}">+ ${esc(p.label)}</button>`).join("")}
      </div>

      <form id="frmQuickHabitInline" class="card" style="padding:13px 14px;display:flex;flex-direction:column;gap:10px;">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
          <strong>${editingH ? `✏️ Đang sửa thói quen: ${esc(editingH.name)}` : "🔁 Thêm thói quen hằng ngày / hằng tuần"}</strong>
          ${editingH ? `<button type="button" class="btn btn-sm" id="btnQuickCancelEditHabit">Hủy sửa</button>` : ""}
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit, minmax(140px, 1fr));gap:8px;align-items:end;">
          <div class="field">
            <label>Tên thói quen *</label>
            <input type="text" id="inpQuickHabitName" class="input" value="${esc(editingH?.name || "")}" placeholder="VD: Chạy bộ, Học từ vựng..." required />
          </div>
          <div class="field">
            <label>Buổi ưu tiên</label>
            <select id="selQuickHabitWin" class="select">
              <option value="MORNING" ${editingH?.preferred_window === "MORNING" ? "selected" : ""}>Buổi sáng</option>
              <option value="AFTERNOON" ${editingH?.preferred_window === "AFTERNOON" ? "selected" : ""}>Buổi chiều</option>
              <option value="EVENING" ${(editingH?.preferred_window || "EVENING") === "EVENING" ? "selected" : ""}>Buổi tối</option>
              <option value="ANYTIME" ${editingH?.preferred_window === "ANYTIME" ? "selected" : ""}>Linh hoạt</option>
            </select>
          </div>
          <div class="field">
            <label>Số buổi/tuần (7 = hằng ngày)</label>
            <input type="number" id="inpQuickHabitFreq" class="input mono" min="1" max="7" value="${editingH?.frequency_per_week || 7}" required />
          </div>
          <div class="field">
            <label>Phút / buổi</label>
            <input type="number" id="inpQuickHabitDur" class="input mono" min="15" max="180" step="15" value="${editingH?.duration_min || 30}" required />
          </div>
        </div>
        <div style="display:flex;justify-content:flex-end;">
          <button type="submit" class="btn btn-sm btn-primary">${editingH ? "💾 Lưu thay đổi" : "➕ Thêm thói quen"}</button>
        </div>
      </form>

      <div style="display:flex;flex-direction:column;gap:6px;max-height:195px;overflow-y:auto;">
        <strong style="font-size:12.5px;">Danh sách thói quen hiện có (${habits.length})</strong>
        ${rowsHtml}
      </div>
    </div>
  `;

  pane.querySelectorAll("[data-quick-habit-preset]").forEach((btn) =>
    btn.addEventListener("click", async () => {
      const p = presets[Number(btn.getAttribute("data-quick-habit-preset"))];
      if (!p) return;
      await callbacks.onMutateCommitments?.(
        () => {
          state.commitments.personal_habits = [
            ...(state.commitments.personal_habits || []),
            { habit_id: `HABIT_${Date.now().toString().slice(-4)}`, name: p.name, preferred_window: p.win, frequency_per_week: p.freq, duration_min: p.dur, category: "HABIT", cognitive_load: 1 },
          ];
        },
        `thêm thói quen "${p.name}"`,
        `🔁 Đã thêm thói quen "${p.name}"!`
      );
      _renderQuickHabitPane(bodyEl, modalRoot, callbacks);
    })
  );

  pane.querySelector("#btnQuickCancelEditHabit")?.addEventListener("click", () => {
    editingQuickHabitId = null;
    _renderQuickHabitPane(bodyEl, modalRoot, callbacks);
  });

  pane.querySelector("#frmQuickHabitInline")?.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const name = pane.querySelector("#inpQuickHabitName")?.value.trim();
    if (!name) return;
    const preferred_window = pane.querySelector("#selQuickHabitWin")?.value || "EVENING";
    const frequency_per_week = Math.max(1, Math.min(7, Number(pane.querySelector("#inpQuickHabitFreq")?.value || 7)));
    const duration_min = Math.max(15, Math.ceil(Number(pane.querySelector("#inpQuickHabitDur")?.value || 30) / 15) * 15);
    const editId = editingQuickHabitId;
    editingQuickHabitId = null;
    await callbacks.onMutateCommitments?.(
      () => {
        const list = [...(state.commitments.personal_habits || [])];
        if (editId) {
          const idx = list.findIndex((h) => h.habit_id === editId);
          if (idx >= 0) list[idx] = { ...list[idx], name, preferred_window, frequency_per_week, duration_min };
        } else {
          list.push({ habit_id: `HABIT_${Date.now().toString().slice(-4)}`, name, preferred_window, frequency_per_week, duration_min, category: "HABIT", cognitive_load: 1 });
        }
        state.commitments.personal_habits = list;
      },
      editId ? `sửa thói quen "${name}"` : `thêm thói quen "${name}"`,
      `🔁 Đã lưu thói quen "${name}"!`
    );
    _renderQuickHabitPane(bodyEl, modalRoot, callbacks);
  });

  pane.querySelectorAll("[data-quick-edit-habit]").forEach((btn) =>
    btn.addEventListener("click", () => {
      editingQuickHabitId = btn.getAttribute("data-quick-edit-habit");
      _renderQuickHabitPane(bodyEl, modalRoot, callbacks);
    })
  );
  pane.querySelectorAll("[data-quick-del-habit]").forEach((btn) =>
    btn.addEventListener("click", async () => {
      const id = btn.getAttribute("data-quick-del-habit");
      if (editingQuickHabitId === id) editingQuickHabitId = null;
      await callbacks.onMutateCommitments?.(
        () => {
          state.commitments.personal_habits = (state.commitments.personal_habits || []).filter((h) => h.habit_id !== id);
        },
        "xóa thói quen",
        "🗑️ Đã xóa thói quen."
      );
      _renderQuickHabitPane(bodyEl, modalRoot, callbacks);
    })
  );
}

function parseLocalDateTime(ymd, hhmm) {
  const m = String(ymd || "").match(/^(\d{4})-(\d{2})-(\d{2})$/);
  const t = String(hhmm || "23:59").match(/^(\d{1,2}):(\d{2})$/);
  if (!m || !t) return null;
  return new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]), Number(t[1]), Number(t[2]), 0, 0);
}

function resolveNowDate() {
  const nowMatch = String(state.commitments?.now || "").match(
    /^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})/
  );
  if (nowMatch) {
    return new Date(
      Number(nowMatch[1]),
      Number(nowMatch[2]) - 1,
      Number(nowMatch[3]),
      Number(nowMatch[4]),
      Number(nowMatch[5]),
      0,
      0
    );
  }
  return new Date();
}

function _parseDaysToSet(dayOfWeek, daysVi = "") {
  const out = new Set();
  const mapToken = (tok) => {
    const clean = String(tok || "").trim().toLowerCase();
    if (!clean) return null;
    if (clean === "all") return "ALL";
    const enMatch = WEEKDAYS_EN.find(
      (w) => w.toLowerCase() === clean || clean.startsWith(w.toLowerCase())
    );
    if (enMatch) return enMatch;
    if (clean.includes("thứ hai") || clean === "t2" || clean === "thu 2") return "Monday";
    if (clean.includes("thứ ba") || clean === "t3" || clean === "thu 3") return "Tuesday";
    if (clean.includes("thứ tư") || clean.includes("thứ tu") || clean === "t4" || clean === "thu 4") return "Wednesday";
    if (clean.includes("thứ năm") || clean.includes("thứ nam") || clean === "t5" || clean === "thu 5") return "Thursday";
    if (clean.includes("thứ sáu") || clean.includes("thứ sau") || clean === "t6" || clean === "thu 6") return "Friday";
    if (clean.includes("thứ bảy") || clean.includes("thứ bay") || clean === "t7" || clean === "thu 7") return "Saturday";
    if (clean.includes("chủ nhật") || clean.includes("chu nhat") || clean === "cn") return "Sunday";
    return null;
  };

  if (Array.isArray(dayOfWeek)) {
    for (const d of dayOfWeek) {
      const m = mapToken(d);
      if (m === "ALL") return new Set(WEEKDAYS_EN);
      if (m) out.add(m);
    }
  } else if (dayOfWeek) {
    for (const part of String(dayOfWeek).split(/[,;|]+/)) {
      const m = mapToken(part);
      if (m === "ALL") return new Set(WEEKDAYS_EN);
      if (m) out.add(m);
    }
  }

  if (out.size === 0 && daysVi) {
    for (const part of String(daysVi).split(/[,;|]+/)) {
      const m = mapToken(part);
      if (m === "ALL") return new Set(WEEKDAYS_EN);
      if (m) out.add(m);
    }
  }
  return out;
}

function _findFixedEventOverlap(days, startMin, endMin, excludeEventId = null) {
  const daySet = new Set((days || []).map((d) => String(d).trim().toLowerCase()));
  const fixedList = Array.isArray(state.commitments?.fixed_events) ? state.commitments.fixed_events : [];
  for (const ev of fixedList) {
    if (!ev || (excludeEventId && ev.event_id === excludeEventId)) continue;
    const evDays = _parseDaysToSet(ev.day_of_week);
    const sharesDay = [...evDays].some((d) => daySet.has(d.toLowerCase()));
    if (!sharesDay) continue;
    const exStart = parseHHMMToMin(ev.start_time || "00:00");
    const exEnd = parseHHMMToMin(ev.end_time || "00:00");
    if (startMin < exEnd && endMin > exStart) {
      return ev;
    }
  }
  return null;
}

export function renderQuickAddTaskModal(modalRoot, callbacks, { editingTask = null, prefillFixedEvent = null } = {}) {
  const bodyEl = modalRoot.querySelector("#quickAddTaskModalBody");
  if (!bodyEl) return;

  const wireCloseButtons = () => {
    modalRoot.querySelectorAll('[data-close-modal="quickAddTaskModal"]').forEach((btn) => {
      btn.onclick = () => modalRoot.classList.remove("open");
    });
  };

  const titleHeadEl = modalRoot.querySelector("#quickAddTaskModalTitle");
  if (prefillFixedEvent) {
    if (titleHeadEl) {
      titleHeadEl.textContent = "Sửa lịch cố định chưa xếp được";
    }
    const selDays = _parseDaysToSet(prefillFixedEvent.day_of_week, prefillFixedEvent.days_vi);
    const initCat = prefillFixedEvent.category || "ACADEMIC_CLASS";
    const initStart = prefillFixedEvent.start_time || "19:00";
    const initEnd = prefillFixedEvent.end_time || "21:00";
    const conflictNoticeHtml = prefillFixedEvent.conflictReason
      ? `<div class="alert-banner warn" style="margin-bottom:4px;">
           <div>⚠️ Lý do chưa xếp được: ${esc(prefillFixedEvent.conflictReason)} — Hãy đổi khung giờ hoặc ngày lặp khác bên dưới rồi lưu.</div>
         </div>`
      : "";

    bodyEl.innerHTML = `
      <form id="frmDeferredFixedEdit" class="quick-add-form" novalidate>
        ${conflictNoticeHtml}
        <div class="field">
          <label for="inpQuickFixedTitle">Tên hoạt động *</label>
          <input type="text" id="inpQuickFixedTitle" class="input" value="${esc(prefillFixedEvent.title || "")}" placeholder="VD: Học thêm Toán, Đá bóng..." required />
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit, minmax(145px, 1fr));gap:10px;">
          <div class="field">
            <label for="selQuickFixedCat">Phân loại</label>
            <select id="selQuickFixedCat" class="select">
              <option value="ACADEMIC_CLASS" ${initCat === "ACADEMIC_CLASS" ? "selected" : ""}>🏫 Lớp học / Học thêm</option>
              <option value="MEAL" ${initCat === "MEAL" ? "selected" : ""}>🍽️ Bữa ăn hằng ngày</option>
              <option value="WORK" ${initCat === "WORK" ? "selected" : ""}>💼 Làm thêm / Họp</option>
              <option value="PERSONAL" ${initCat === "PERSONAL" ? "selected" : ""}>🏠 Sinh hoạt / Thể thao</option>
            </select>
          </div>
          <div class="field">
            <label for="inpQuickFixedStart">Từ giờ</label>
            <input type="time" id="inpQuickFixedStart" class="input mono" value="${esc(initStart)}" required />
          </div>
          <div class="field">
            <label for="inpQuickFixedEnd">Đến giờ</label>
            <input type="time" id="inpQuickFixedEnd" class="input mono" value="${esc(initEnd)}" required />
          </div>
        </div>
        <div class="field">
          <label>Lặp vào các ngày *</label>
          <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
            ${WEEKDAYS_EN.map(
              (en, i) => `<label style="display:inline-flex;align-items:center;gap:4px;font-size:13px;cursor:pointer;">
                <input type="checkbox" data-deferred-fixed-day="${en}" ${selDays.has(en) ? "checked" : ""} />
                <span>${WEEKDAYS_VI_SHORT[i]}</span>
              </label>`
            ).join("")}
          </div>
        </div>
        <div class="quick-add-actions" style="justify-content:flex-end;">
          <button type="button" class="btn btn-ghost" data-close-modal="quickAddTaskModal">Hủy</button>
          <button type="submit" class="btn btn-primary" id="btnSaveDeferredFixed">💾 Lưu &amp; Xếp lên lịch</button>
        </div>
      </form>
    `;
    wireCloseButtons();

    bodyEl.querySelector("#frmDeferredFixedEdit")?.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const title = bodyEl.querySelector("#inpQuickFixedTitle")?.value.trim();
      const category = bodyEl.querySelector("#selQuickFixedCat")?.value || "ACADEMIC_CLASS";
      const start_time = bodyEl.querySelector("#inpQuickFixedStart")?.value || "19:00";
      const end_time = bodyEl.querySelector("#inpQuickFixedEnd")?.value || "21:00";
      const days = [...bodyEl.querySelectorAll("[data-deferred-fixed-day]:checked")].map((c) =>
        c.getAttribute("data-deferred-fixed-day")
      );
      if (!title || days.length === 0 || end_time <= start_time) {
        callbacks.onToast?.("Vui lòng nhập tên, chọn ít nhất 1 ngày và giờ kết thúc sau giờ bắt đầu.", "warn");
        return;
      }
      const evStartMin = parseHHMMToMin(start_time);
      const evEndMin = parseHHMMToMin(end_time);
      const sleepCfg = state.commitments?.sleep_schedule || { daily_start_time: "23:30", daily_end_time: "06:30" };
      const overlapsSleep = getSleepSegmentsForDay(sleepCfg).some((seg) => evStartMin < seg.endMin && evEndMin > seg.startMin);
      if (overlapsSleep) {
        callbacks.onToast?.(
          `⏰ Khung giờ ${start_time}–${end_time} bị trùng với giờ ngủ cố định (${sleepCfg.daily_start_time || "23:30"}–${sleepCfg.daily_end_time || "06:30"}).`,
          "danger"
        );
        return;
      }
      const hit = _findFixedEventOverlap(days, evStartMin, evEndMin);
      if (hit) {
        callbacks.onToast?.(
          `⏰ Khung giờ ${start_time}–${end_time} vẫn bị trùng với "${hit.title}" (${hit.start_time}–${hit.end_time}). Hãy chọn khung giờ khác hoặc đổi lịch kia trước.`,
          "warn"
        );
        return;
      }
      const day_of_week = days.length === 7 ? "ALL" : days.length === 1 ? days[0] : days;
      await callbacks.onSaveDeferredFixedEvent?.(
        {
          event_id: `FE_${Date.now().toString().slice(-5)}`,
          title,
          category,
          start_time,
          end_time,
          day_of_week,
        },
        prefillFixedEvent.deferredId
      );
    });
    return;
  }

  if (titleHeadEl) {
    titleHeadEl.textContent = editingTask ? "Sửa công việc" : "Thêm công việc mới";
  }

  const horizonDays = Math.max(7, Math.min(14, Number(state.commitments?.horizon_days) || 7));
  const wsDate = parseWeekStartDate(state.commitments?.planning_week_start);
  const nowSlot = resolveNowSlot(state.commitments);
  const todayIdx = Math.min(horizonDays - 1, Math.max(0, slotToDayIndex(nowSlot)));

  const todayDateObj = addDays(wsDate, todayIdx);
  const tomorrowDateObj = addDays(wsDate, Math.min(horizonDays - 1, todayIdx + 1));
  const weekendIdx = Math.min(horizonDays - 1, Math.max(todayIdx, 6));
  const weekendDateObj = addDays(wsDate, weekendIdx);

  const todayIso = fmtISODate(todayDateObj);
  const tomorrowIso = fmtISODate(tomorrowDateObj);
  const weekendIso = fmtISODate(weekendDateObj);

  let initTitle = "";
  let initDur = "";
  let initDueDate = "";
  let initDueTime = "";
  let explicitNoDeadline = false;
  if (editingTask) {
    initTitle = String(editingTask.title || "");
    initDur = editingTask.duration_min ? String(editingTask.duration_min) : "60";
    if (!editingTask.deadline_day && !editingTask.due) {
      explicitNoDeadline = true;
    } else if (editingTask.due) {
      const m = String(editingTask.due).match(/^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})/);
      if (m) {
        initDueDate = m[1];
        initDueTime = m[2];
      }
    } else if (editingTask.deadline_day) {
      const isNext = String(editingTask.deadline_day).toLowerCase().startsWith("next ");
      const dayClean = String(editingTask.deadline_day).replace(/^next\s+/i, "").trim();
      const dIdx = WEEKDAYS_EN.findIndex((w) => w.toLowerCase() === dayClean.toLowerCase());
      if (dIdx >= 0) initDueDate = fmtISODate(addDays(wsDate, dIdx + (isNext ? 7 : 0)));
      initDueTime = editingTask.deadline_time || "23:59";
    }
  }

  let lastOptions = [];
  let selectedOptionId = null;
  let selectedMeta = null;
  let busySuggest = false;
  let currentTaskAttachments = Array.isArray(editingTask?.attachments)
    ? editingTask.attachments.map((a) => ({ ...a }))
    : [];

  if (editingTask) {
    activeQuickTab = "task";
  }

  const tabsHtml = !editingTask
    ? `<div class="tracker-tabs" style="margin-bottom:14px;">
         <button type="button" class="tracker-tab ${activeQuickTab === "task" ? "active" : ""}" data-quick-mode-tab="task">📋 Nhiệm vụ mới</button>
         <button type="button" class="tracker-tab ${activeQuickTab === "fixed" ? "active" : ""}" data-quick-mode-tab="fixed">📌 Lịch cố định (Ăn, Ngủ, Lớp)</button>
         <button type="button" class="tracker-tab ${activeQuickTab === "habit" ? "active" : ""}" data-quick-mode-tab="habit">🔁 Thói quen hằng ngày</button>
       </div>`
    : "";

  if (!editingTask && activeQuickTab !== "task") {
    bodyEl.innerHTML = `${tabsHtml}<div id="quickSubPaneBody"></div>`;
    wireCloseButtons();
    bodyEl.querySelectorAll("[data-quick-mode-tab]").forEach((tBtn) =>
      tBtn.addEventListener("click", () => {
        activeQuickTab = tBtn.getAttribute("data-quick-mode-tab") || "task";
        renderQuickAddTaskModal(modalRoot, callbacks, { editingTask });
      })
    );
    if (activeQuickTab === "fixed") {
      _renderQuickFixedPane(bodyEl, modalRoot, callbacks);
    } else {
      _renderQuickHabitPane(bodyEl, modalRoot, callbacks);
    }
    return;
  }

  const taskConflictNoticeHtml = editingTask?._conflictReason
    ? `<div class="alert-banner warn" style="margin-bottom:4px;">
         <div>⚠️ Lý do chưa xếp được: ${esc(editingTask._conflictReason)}</div>
       </div>`
    : "";

  bodyEl.innerHTML = `
    ${tabsHtml}
    <form id="frmQuickAddTask" class="quick-add-form" novalidate>
      ${taskConflictNoticeHtml}
      <div class="doc-upload-bar">
        <span>📄 Có đề bài / đề cương (<code>.pdf</code>, <code>.md</code>, <code>.txt</code>)?</span>
        <div>
          <input type="file" id="inpQuickDocFile" accept=".pdf,.md,.txt" multiple hidden />
          <button type="button" class="btn btn-sm btn-tonal" id="btnQuickUploadDoc">📎 Tạo các bước từ file</button>
        </div>
      </div>
      <div id="quickTaskAttachmentsTray" class="att-file-tray" hidden></div>

      <div class="field">
        <label for="inpQuickTaskTitle">1. Tên công việc</label>
        <input
          type="text"
          id="inpQuickTaskTitle"
          class="input"
          value="${esc(initTitle)}"
          placeholder="VD: Ôn thi Giải tích, Làm Lab 04, Đọc tài liệu..."
          autocomplete="off"
        />
      </div>

      <div class="field">
        <label for="inpQuickTaskDuration">2. Thời lượng dự kiến (phút, bội số 15p)</label>
        <div class="quick-add-duration-row">
          <input
            type="number"
            id="inpQuickTaskDuration"
            class="input mono"
            min="15"
            max="720"
            step="15"
            value="${esc(initDur)}"
            placeholder="Để trống để AI gợi ý"
            style="width:185px;"
          />
          <div class="pill-choices" id="quickDurationPills">
            ${[30, 45, 60, 90, 120]
              .map(
                (m) =>
                  `<button type="button" class="pill-choice mono" data-quick-dur="${m}">${m}p</button>`
              )
              .join("")}
          </div>
        </div>
      </div>

      <div class="field">
        <label for="inpQuickTaskDueDate">3. Hạn chót (Deadline)</label>
        <div class="quick-add-deadline-row">
          <input
            type="date"
            id="inpQuickTaskDueDate"
            class="input mono"
            value="${esc(initDueDate)}"
            aria-label="Ngày hạn chót"
          />
          <input
            type="time"
            id="inpQuickTaskDueTime"
            class="input mono"
            value="${esc(initDueTime)}"
            aria-label="Giờ hạn chót"
          />
          <button type="button" class="btn btn-sm btn-ghost" id="btnQuickClearDeadline" title="Xóa hạn chót để AI gợi ý" hidden>
            Xóa hạn
          </button>
        </div>
        <div class="pill-choices" id="quickDeadlineChips" style="margin-top:4px;">
          <button type="button" class="pill-choice" data-quick-dl="today">Hôm nay (${fmtDDMM(todayDateObj)})</button>
          <button type="button" class="pill-choice" data-quick-dl="tomorrow">Ngày mai (${fmtDDMM(tomorrowDateObj)})</button>
          <button type="button" class="pill-choice" data-quick-dl="weekend">Cuối tuần (${fmtDDMM(weekendDateObj)})</button>
          <button type="button" class="pill-choice" data-quick-dl="none">Không hạn (linh hoạt)</button>
        </div>
      </div>

      <div id="quickTaskAiPanel" class="quick-add-ai-panel" hidden></div>

      <div class="quick-add-actions">
        <button type="button" class="btn btn-tonal" id="btnQuickTaskSuggest">
          ✨ Gợi ý AI
        </button>
        <div style="display:flex;gap:8px;align-items:center;">
          <button type="button" class="btn btn-ghost" data-close-modal="quickAddTaskModal">Hủy</button>
          <button type="submit" class="btn btn-primary" id="btnQuickTaskSubmit">
            ${editingTask ? "💾 Lưu &amp; Xếp lịch" : "➕ Thêm &amp; Xếp lịch"}
          </button>
        </div>
      </div>
    </form>
  `;

  const formEl = bodyEl.querySelector("#frmQuickAddTask");
  const titleEl = bodyEl.querySelector("#inpQuickTaskTitle");
  const durEl = bodyEl.querySelector("#inpQuickTaskDuration");
  const dueDateEl = bodyEl.querySelector("#inpQuickTaskDueDate");
  const dueTimeEl = bodyEl.querySelector("#inpQuickTaskDueTime");
  const clearDlBtn = bodyEl.querySelector("#btnQuickClearDeadline");
  const aiPanelEl = bodyEl.querySelector("#quickTaskAiPanel");
  const suggestBtn = bodyEl.querySelector("#btnQuickTaskSuggest");
  const uploadDocBtn = bodyEl.querySelector("#btnQuickUploadDoc");
  const uploadDocInp = bodyEl.querySelector("#inpQuickDocFile");
  const attachmentsTrayEl = bodyEl.querySelector("#quickTaskAttachmentsTray");

  const renderQuickAttachmentsTray = () => {
    if (!attachmentsTrayEl) return;
    if (!currentTaskAttachments.length) {
      attachmentsTrayEl.hidden = true;
      attachmentsTrayEl.innerHTML = "";
      return;
    }
    attachmentsTrayEl.hidden = false;
    attachmentsTrayEl.innerHTML = currentTaskAttachments
      .map((att, idx) =>
        renderAttachmentBoxHtml(att, {
          removeAttr: "data-remove-quick-att",
          removeVal: idx,
          compact: true,
        })
      )
      .join("");
    attachmentsTrayEl.querySelectorAll("[data-remove-quick-att]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const idx = Number(btn.getAttribute("data-remove-quick-att"));
        currentTaskAttachments = currentTaskAttachments.filter((_, i) => i !== idx);
        renderQuickAttachmentsTray();
      });
    });
  };
  renderQuickAttachmentsTray();

  const renderDocChecklistPanel = (plan) => {
    if (!plan || !plan.ok || !Array.isArray(plan.subtasks) || plan.subtasks.length === 0) {
      aiPanelEl.hidden = false;
      aiPanelEl.innerHTML = `<div class="quick-add-ai-notice" style="color:var(--st-danger);">⚠️ ${esc(plan?.warning_vi || "Không tìm thấy các bước công việc rõ ràng trong tệp này.")}</div>`;
      return;
    }

    if (plan.doc_title && !titleEl.value.trim()) {
      titleEl.value = plan.doc_title;
    }
    if (plan.detected_deadline_date && !dueDateEl.value) {
      dueDateEl.value = plan.detected_deadline_date;
      dueTimeEl.value = plan.detected_deadline_time || "23:59";
      explicitNoDeadline = false;
    }

    const stepsHtml = plan.subtasks
      .map(
        (st, idx) => `
      <div class="doc-plan-row" data-quick-doc-row="${idx}">
        <input type="checkbox" data-quick-doc-chk="${idx}" ${st.checked !== false ? "checked" : ""} />
        <div class="doc-plan-row-title">
          ${idx + 1}. ${esc(st.title)}
          ${st.depends_on_prev ? `<span class="badge badge-info" style="font-size:10px;padding:1px 5px;margin-left:4px;">Sau #${idx}</span>` : ""}
        </div>
        <span class="badge badge-neutral" style="font-size:10px;">${st.cognitive_load === 3 ? "Sâu" : st.cognitive_load === 1 ? "Nhẹ" : "Vừa"}</span>
        <input type="number" class="input mono doc-plan-dur" data-quick-doc-dur="${idx}" min="15" max="240" step="15" value="${Number(st.estimated_min || 60)}" aria-label="Phút" />
        <span style="font-size:11px;color:var(--p-muted);">p</span>
      </div>`
      )
      .join("");

    aiPanelEl.hidden = false;
    aiPanelEl.innerHTML = `
      <div class="doc-plan-card" style="margin-top:0;">
        <div class="doc-plan-head">
          <strong>📑 ${esc(plan.filename)} (${plan.subtasks.length} bước)</strong>
          <span style="color:var(--p-muted);font-size:11.5px;">${plan.engine === "gemini" ? "✨ AI phân tích" : plan.engine === "cache" ? "⚡ Cache 0ms" : "⚙️ Phân tích cục bộ"}</span>
        </div>
        <div class="doc-plan-list">${stepsHtml}</div>
        <div class="doc-plan-footer">
          <span style="font-size:11.5px;color:var(--p-muted);">Bỏ tick bước đã xong hoặc sửa số phút trước khi xếp lịch</span>
          <button type="button" class="btn btn-sm btn-primary" id="btnQuickCommitDocSteps">✨ Thêm &amp; Xếp lịch các bước đã chọn</button>
        </div>
      </div>`;

    aiPanelEl.querySelector("#btnQuickCommitDocSteps")?.addEventListener("click", async () => {
      const selectedSubtasks = plan.subtasks
        .map((st, idx) => {
          const chk = aiPanelEl.querySelector(`[data-quick-doc-chk="${idx}"]`)?.checked;
          const durVal = Number(aiPanelEl.querySelector(`[data-quick-doc-dur="${idx}"]`)?.value) || st.estimated_min || 60;
          return { ...st, checked: Boolean(chk), estimated_min: Math.max(15, Math.ceil(durVal / 15) * 15) };
        })
        .filter((s) => s.checked);

      if (selectedSubtasks.length === 0) {
        callbacks.onToast?.("Bạn hãy chọn ít nhất 1 bước công việc để xếp lịch.", "warn");
        return;
      }
      await callbacks.onCommitAttachmentSubtasks?.({
        subtasks: selectedSubtasks,
        doc_title: plan.doc_title || titleEl.value.trim(),
        deadline_date: explicitNoDeadline ? null : dueDateEl.value || weekendIso,
        deadline_time: explicitNoDeadline ? null : dueTimeEl.value || "23:59",
        suggested_priority: plan.suggested_priority || 4,
        source: "quick_add",
      });
    });
  };

  bodyEl.querySelectorAll("[data-quick-mode-tab]").forEach((tBtn) =>
    tBtn.addEventListener("click", () => {
      activeQuickTab = tBtn.getAttribute("data-quick-mode-tab") || "task";
      renderQuickAddTaskModal(modalRoot, callbacks, { editingTask });
    })
  );
  const _readQuickFile = (file) =>
    new Promise((resolve) => {
      const lowerName = String(file?.name || "").toLowerCase();
      const reader = new FileReader();
      reader.onload = () => resolve({ filename: file.name, content: String(reader.result || "") });
      reader.onerror = () => resolve(null);
      if (lowerName.endsWith(".pdf")) reader.readAsDataURL(file);
      else reader.readAsText(file);
    });

  uploadDocBtn?.addEventListener("click", () => uploadDocInp?.click());
  uploadDocInp?.addEventListener("change", async (e) => {
    const fileList = Array.from(e.target.files || []).filter(Boolean);
    e.target.value = "";
    if (!fileList.length) return;
    aiPanelEl.hidden = false;
    aiPanelEl.innerHTML = `<div class="quick-add-ai-loading">📄 Đang đọc &amp; tách việc từ ${fileList.length > 1 ? `<strong>${fileList.length} tệp</strong>` : `"${esc(fileList[0].name)}"`}...</div>`;
    try {
      const loadedFiles = (await Promise.all(fileList.map(_readQuickFile))).filter(Boolean);
      if (!loadedFiles.length) return;
      const savedGeminiKey = localStorage.getItem("smartschedule_gemini_key") || "";
      const apiBody =
        loadedFiles.length > 1
          ? {
              attachments: loadedFiles,
              prompt_hint: titleEl.value.trim(),
              gemini_api_key: !state.chatBrainStatus?.has_gemini_key && savedGeminiKey ? savedGeminiKey : undefined,
            }
          : {
              filename: loadedFiles[0].filename,
              content: loadedFiles[0].content,
              prompt_hint: titleEl.value.trim(),
              gemini_api_key: !state.chatBrainStatus?.has_gemini_key && savedGeminiKey ? savedGeminiKey : undefined,
            };
      const res = await api.decomposeAttachment(apiBody);
      if (res?.ok) {
        const incomingMeta = Array.isArray(res.attachments_meta) && res.attachments_meta.length
          ? res.attachments_meta
          : [
              {
                filename: res.filename || loadedFiles[0].filename,
                file_type: res.file_type || "FILE",
                doc_title: res.doc_title || null,
                subtasks_preview: (res.subtasks || []).slice(0, 6).map((s, idx) => `${idx + 1}. ${s.title} (${s.estimated_min || 60}p)`),
                summary_excerpt: res.summary_excerpt || null,
              },
            ];
        for (const m of incomingMeta) {
          const existIdx = currentTaskAttachments.findIndex((a) => a.filename === m.filename);
          if (existIdx >= 0) currentTaskAttachments[existIdx] = m;
          else currentTaskAttachments.push(m);
        }
        renderQuickAttachmentsTray();
      }
      renderDocChecklistPanel(res);
    } catch (err) {
      aiPanelEl.innerHTML = `<div class="quick-add-ai-notice" style="color:var(--st-danger);">Lỗi đọc tệp: ${esc(err.message)}</div>`;
    }
  });

  const syncDurationPills = () => {
    const val = Number(durEl.value);
    bodyEl.querySelectorAll("[data-quick-dur]").forEach((btn) => {
      btn.classList.toggle("active", Boolean(durEl.value) && Number(btn.getAttribute("data-quick-dur")) === val);
    });
  };

  const syncDeadlineChips = () => {
    const dVal = dueDateEl.value;
    clearDlBtn.hidden = !dVal && !dueTimeEl.value && !explicitNoDeadline;
    bodyEl.querySelectorAll("[data-quick-dl]").forEach((btn) => {
      const kind = btn.getAttribute("data-quick-dl");
      let active = false;
      if (kind === "none") active = explicitNoDeadline;
      else if (kind === "today") active = !explicitNoDeadline && dVal === todayIso;
      else if (kind === "tomorrow") active = !explicitNoDeadline && dVal === tomorrowIso;
      else if (kind === "weekend") active = !explicitNoDeadline && dVal === weekendIso;
      btn.classList.toggle("active", active);
    });
  };

  syncDurationPills();
  syncDeadlineChips();

  // Wire duration pills (toggle off if clicked twice)
  bodyEl.querySelectorAll("[data-quick-dur]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.getAttribute("data-quick-dur");
      if (durEl.value === target) {
        durEl.value = "";
      } else {
        durEl.value = target;
      }
      syncDurationPills();
    });
  });
  durEl.addEventListener("input", syncDurationPills);

  // Wire deadline chips & inputs
  bodyEl.querySelectorAll("[data-quick-dl]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const kind = btn.getAttribute("data-quick-dl");
      if (kind === "none") {
        if (explicitNoDeadline) {
          explicitNoDeadline = false;
        } else {
          explicitNoDeadline = true;
          dueDateEl.value = "";
          dueTimeEl.value = "";
        }
      } else {
        explicitNoDeadline = false;
        if (kind === "today") {
          dueDateEl.value = todayIso;
          dueTimeEl.value = dueTimeEl.value || "23:59";
        } else if (kind === "tomorrow") {
          dueDateEl.value = tomorrowIso;
          dueTimeEl.value = dueTimeEl.value || "21:00";
        } else if (kind === "weekend") {
          dueDateEl.value = weekendIso;
          dueTimeEl.value = dueTimeEl.value || "23:59";
        }
      }
      syncDeadlineChips();
    });
  });

  titleEl.addEventListener("input", () => {
    if (selectedMeta?.session_parts) selectedMeta = { ...selectedMeta, session_parts: null };
  });
  dueDateEl.addEventListener("change", () => {
    if (selectedMeta?.session_parts) selectedMeta = { ...selectedMeta, session_parts: null };
    if (dueDateEl.value) {
      explicitNoDeadline = false;
      if (!dueTimeEl.value) dueTimeEl.value = "23:59";
    }
    syncDeadlineChips();
  });
  dueTimeEl.addEventListener("change", () => {
    if (selectedMeta?.session_parts) selectedMeta = { ...selectedMeta, session_parts: null };
    if (dueTimeEl.value && !dueDateEl.value) {
      dueDateEl.value = todayIso;
      explicitNoDeadline = false;
    }
    syncDeadlineChips();
  });
  clearDlBtn.addEventListener("click", () => {
    explicitNoDeadline = false;
    dueDateEl.value = "";
    dueTimeEl.value = "";
    syncDeadlineChips();
  });

  const applyOptionToForm = (opt) => {
    if (!opt) return;
    selectedOptionId = opt.id;
    selectedMeta = opt;
    if (opt.title) titleEl.value = opt.title;
    if (opt.duration_min) durEl.value = String(opt.duration_min);
    if (opt.deadline_date) {
      explicitNoDeadline = false;
      dueDateEl.value = opt.deadline_date;
      dueTimeEl.value = opt.deadline_time || "23:59";
    } else {
      explicitNoDeadline = true;
      dueDateEl.value = "";
      dueTimeEl.value = "";
    }
    syncDurationPills();
    syncDeadlineChips();
    aiPanelEl.querySelectorAll(".quick-add-option-card").forEach((card) => {
      card.classList.toggle("selected", card.getAttribute("data-opt-id") === selectedOptionId);
    });
  };

  const buildNewTaskAndSubmit = ({ forceDefaults = false } = {}) => {
    const title = titleEl.value.trim();
    if (!title) {
      callbacks.onToast?.("Bạn hãy nhập tên công việc hoặc chọn 1 gợi ý AI nhé.", "warn");
      titleEl.focus();
      return;
    }

    const rawDurNum = Number(durEl.value);
    const durMin =
      rawDurNum > 0
        ? Math.max(15, Math.min(720, Math.ceil(rawDurNum / 15) * 15))
        : forceDefaults
          ? 60
          : null;

    if (!durMin) return;

    const useNoDl = explicitNoDeadline || (forceDefaults && !dueDateEl.value);
    const dueDate = useNoDl ? "" : dueDateEl.value;
    const dueTime = useNoDl ? "" : dueTimeEl.value || "23:59";

    if (dueDate) {
      const nowDt = resolveNowDate();
      const dueDt = parseLocalDateTime(dueDate, dueTime);
      if (dueDt && dueDt.getTime() <= nowDt.getTime()) {
        callbacks.onToast?.(
          "⏰ Hạn chót bạn chọn đã qua thời gian hiện tại rồi. Vui lòng chọn ngày/giờ ở tương lai.",
          "danger"
        );
        return;
      }
    }

    if (editingTask) {
      const nextSplit =
        selectedMeta && typeof selectedMeta.is_splittable === "boolean"
          ? selectedMeta.is_splittable
          : Boolean(editingTask.is_splittable);
      const updatedTask = {
        ...editingTask,
        title,
        duration_min: durMin,
        deadline_day: dueDate ? dateAndTimeToDeadlineDay(dueDate, state.commitments?.planning_week_start) : null,
        deadline_time: dueDate ? dueTime : null,
        due: dueDate ? `${dueDate}T${dueTime}:00+07:00` : null,
        priority: Number(selectedMeta?.priority) || editingTask.priority || 3,
        category: selectedMeta?.category || editingTask.category || "ASSIGNMENT",
        cognitive_load: Number(selectedMeta?.cognitive_load) || editingTask.cognitive_load || 2,
        preferred_window: selectedMeta?.preferred_window || editingTask.preferred_window || "ANYTIME",
        is_splittable: nextSplit,
        min_chunk_min: nextSplit ? editingTask.min_chunk_min || 45 : durMin,
        max_chunk_min: nextSplit ? editingTask.max_chunk_min || 90 : durMin,
        attachments: currentTaskAttachments,
      };
      callbacks.onSaveTask?.(updatedTask);
      return;
    }

    const isSplit =
      selectedMeta && typeof selectedMeta.is_splittable === "boolean"
        ? selectedMeta.is_splittable
        : durMin >= 90;

    const sessionParts =
      Array.isArray(selectedMeta?.session_parts) &&
      selectedMeta.session_parts.length >= 2 &&
      Number(selectedMeta?.duration_min || 0) === durMin
        ? selectedMeta.session_parts
        : null;

    if (sessionParts && typeof callbacks.onAddTasks === "function") {
      const baseTs = Date.now().toString().slice(-5);
      const batchTasks = [];
      let prevTid = null;
      sessionParts.forEach((part, idx) => {
        const tid = `T${baseTs}_${idx + 1}`;
        const pDur = Math.max(15, Math.min(240, Math.ceil(Number(part.duration_min || 60) / 15) * 15));
        const pDlDate = explicitNoDeadline ? "" : part.deadline_date || dueDate;
        const pDlTime = explicitNoDeadline ? "" : part.deadline_time || dueTime || "23:59";
        batchTasks.push({
          task_id: tid,
          title: String(part.title || `${title} (Buổi ${idx + 1}/${sessionParts.length})`).trim(),
          duration_min: pDur,
          deadline_day: pDlDate ? dateAndTimeToDeadlineDay(pDlDate, state.commitments?.planning_week_start) : null,
          deadline_time: pDlDate ? pDlTime : null,
          due: pDlDate ? `${pDlDate}T${pDlTime}:00+07:00` : null,
          priority: Number(selectedMeta?.priority) || 3,
          category: selectedMeta?.category || "ASSIGNMENT",
          cognitive_load: Number(selectedMeta?.cognitive_load) || 2,
          preferred_window: part.preferred_window || selectedMeta?.preferred_window || "ANYTIME",
          is_splittable: false,
          work_rhythm: null,
          min_chunk_min: pDur,
          max_chunk_min: Math.max(180, pDur),
          start_after: null,
          depends_on: prevTid ? [prevTid] : [],
          buffer_mode: state.commitments?.buffer_mode || "HABIT",
          attachments: idx === 0 ? currentTaskAttachments : [],
        });
        prevTid = tid;
      });
      callbacks.onAddTasks(batchTasks);
      return;
    }

    const newTask = {
      task_id: `T${Date.now().toString().slice(-5)}`,
      title,
      duration_min: durMin,
      deadline_day: dueDate ? dateAndTimeToDeadlineDay(dueDate, state.commitments?.planning_week_start) : null,
      deadline_time: dueDate ? dueTime : null,
      due: dueDate ? `${dueDate}T${dueTime}:00+07:00` : null,
      priority: Number(selectedMeta?.priority) || 3,
      category: selectedMeta?.category || "ASSIGNMENT",
      cognitive_load: Number(selectedMeta?.cognitive_load) || 2,
      preferred_window: selectedMeta?.preferred_window || "ANYTIME",
      is_splittable: isSplit,
      work_rhythm: isSplit ? "BALANCED" : null,
      min_chunk_min: isSplit ? 45 : durMin,
      max_chunk_min: isSplit ? 90 : durMin,
      start_after: null,
      depends_on: [],
      buffer_mode: state.commitments?.buffer_mode || "HABIT",
      attachments: currentTaskAttachments,
    };

    callbacks.onAddTask?.(newTask);
  };

  const renderAiOptionsPanel = (res, { autoTriggered = false, missingLabels = [] } = {}) => {
    lastOptions = Array.isArray(res?.options) ? res.options : [];

    const missingNotice =
      autoTriggered && missingLabels.length
        ? `<div class="quick-add-ai-notice">
             <span>Chọn 1 khung giờ gợi ý bên dưới:</span>
             ${
               titleEl.value.trim()
                 ? `<button type="button" class="btn btn-sm btn-ghost" id="btnQuickTaskForceAdd">Bỏ qua &amp; thêm mặc định (60p)</button>`
                 : ""
             }
           </div>`
        : "";

    const formatOptionTime = (opt) => {
      const raw = String(opt?.deadline_label_vi || "").trim();
      if (!raw || raw.toLowerCase().includes("linh hoạt")) {
        return "Tự chọn giờ trống";
      }
      return raw;
    };

    const applyBtnLabel = editingTask ? "Chọn" : "Chọn &amp; Thêm";

    aiPanelEl.hidden = false;
    aiPanelEl.innerHTML = `
      <div class="quick-add-ai-head">
        <strong style="font-size:15px;">Gợi ý khung giờ</strong>
        <button type="button" class="btn btn-sm btn-ghost" id="btnQuickRefreshSuggest" title="Tạo lại gợi ý khác">↻ Làm mới</button>
      </div>
      ${missingNotice}
      <div class="quick-add-options-list">
        ${lastOptions
          .map(
            (opt) => `
            <div class="quick-add-option-card ${selectedOptionId === opt.id ? "selected" : ""}" data-opt-id="${esc(opt.id)}" role="button" tabindex="0">
              <div class="quick-add-option-top">
                <div class="quick-add-option-title">${esc(opt.title)}</div>
                <button type="button" class="btn btn-sm btn-primary" data-apply-option="${esc(opt.id)}">${applyBtnLabel}</button>
              </div>
              <div class="quick-add-option-meta">
                <span>📅 ${esc(formatOptionTime(opt))}</span>
                <span class="mono">⏱️ ${Number(opt.duration_min || 60)}p</span>
                ${
                  Array.isArray(opt.session_parts) && opt.session_parts.length >= 2
                    ? `<span class="badge badge-info">✂️ Tách ${opt.session_parts.length} buổi (${opt.session_parts
                        .map((p) => `${Number(p.duration_min || 60)}p`)
                        .join(" + ")})</span>`
                    : ""
                }
              </div>
            </div>`
          )
          .join("")}
      </div>
    `;

    aiPanelEl.querySelector("#btnQuickTaskForceAdd")?.addEventListener("click", () => {
      buildNewTaskAndSubmit({ forceDefaults: true });
    });
    aiPanelEl.querySelector("#btnQuickRefreshSuggest")?.addEventListener("click", () => {
      fetchAiSuggestions({ autoTriggered: false });
    });

    aiPanelEl.querySelectorAll(".quick-add-option-card").forEach((card) => {
      const optId = card.getAttribute("data-opt-id");
      const opt = lastOptions.find((o) => o.id === optId);
      if (!opt) return;
      card.addEventListener("click", (e) => {
        if (e.target.closest("[data-apply-option]")) return;
        applyOptionToForm(opt);
      });
      card.addEventListener("keydown", (e) => {
        if (e.isComposing) return;
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          applyOptionToForm(opt);
        }
      });
    });

    aiPanelEl.querySelectorAll("[data-apply-option]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const optId = btn.getAttribute("data-apply-option");
        const opt = lastOptions.find((o) => o.id === optId);
        if (!opt) return;
        applyOptionToForm(opt);
        buildNewTaskAndSubmit({ forceDefaults: false });
      });
    });
  };

  const fetchAiSuggestions = async ({ autoTriggered = false, missingLabels = [] } = {}) => {
    if (busySuggest) return;
    busySuggest = true;
    suggestBtn.disabled = true;
    aiPanelEl.hidden = false;
    aiPanelEl.innerHTML = `<div class="quick-add-ai-loading">✨ Đang phân tích công việc &amp; quét lịch trống để gợi ý 3 phương án...</div>`;

    try {
      const savedGeminiKey = localStorage.getItem("smartschedule_gemini_key") || "";
      const durNum = Number(durEl.value);
      const res = await api.suggestTaskOptions({
        title: titleEl.value.trim(),
        duration_min: durNum > 0 ? durNum : null,
        deadline_date: explicitNoDeadline ? null : dueDateEl.value || null,
        deadline_time: explicitNoDeadline ? null : dueTimeEl.value || null,
        commitments: state.commitments,
        tasks: state.tasks,
        pinned_blocks: state.pinnedBlocks,
        current_schedule: state.currentSchedule,
        gemini_api_key: (!state.chatBrainStatus?.has_gemini_key && savedGeminiKey) ? savedGeminiKey : undefined,
      });
      renderAiOptionsPanel(res, { autoTriggered, missingLabels });
    } catch (err) {
      aiPanelEl.innerHTML = `<div class="quick-add-ai-notice" style="color:var(--st-danger);">Không tải được gợi ý AI: ${esc(err.message)}</div>`;
    } finally {
      busySuggest = false;
      suggestBtn.disabled = false;
    }
  };

  suggestBtn.addEventListener("click", () => fetchAiSuggestions({ autoTriggered: false }));

  // Close buttons inside this modal
  wireCloseButtons();

  formEl.addEventListener("submit", (e) => {
    e.preventDefault();
    const title = titleEl.value.trim();
    const durNum = Number(durEl.value);
    const hasDur = Boolean(durEl.value) && durNum > 0;
    const hasDl = Boolean(dueDateEl.value) || explicitNoDeadline;

    const missingLabels = [];
    if (!title) missingLabels.push("tên việc");
    if (!hasDur) missingLabels.push("thời lượng");
    if (!hasDl) missingLabels.push("hạn chót");

    if (missingLabels.length > 0) {
      fetchAiSuggestions({ autoTriggered: true, missingLabels });
      return;
    }

    buildNewTaskAndSubmit({ forceDefaults: false });
  });
}
