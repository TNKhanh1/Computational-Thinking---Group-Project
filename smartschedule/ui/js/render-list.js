/**
 * View 2: "Danh sách việc" — 3 Organized Category Tabs:
 *   1. `tasks` (Default): Danh sách nhiệm vụ (công việc riêng theo ngày, việc chưa xếp, lịch sử đã xong)
 *   2. `habits`: Thói quen hằng tuần (`personal_habits` — thêm nhanh mẫu, thêm/sửa/xóa trực tiếp)
 *   3. `fixed`: Lịch cố định & Sinh hoạt (`sleep_schedule`, bữa ăn, lớp học/ca cố định, nhập `.ics`)
 */

import { state } from "./state.js";
import {
  CATEGORY_LABELS,
  WEEKDAYS_EN,
  WEEKDAYS_VI_FULL,
  WEEKDAYS_VI_SHORT,
  WINDOW_LABELS,
  addDays,
  computeSleepHours,
  esc,
  expandFixedEventsForDay,
  fmtDDMMYYYY,
  getEnergyForHour,
  getSleepSegmentsForDay,
  humanizeWeekdaysVi,
  minToHHMM,
  parseWeekStartDate,
  resolveNowDayOffset,
  resolveNowSlot,
  slotToDayIndex,
  slotToMinuteInDay,
} from "./utils.js";

const HABIT_PRESETS = [
  { label: "🏃 Chạy bộ · 3×45p", name: "Chạy bộ / Thể dục", window: "AFTERNOON", freq: 3, dur: 45, load: 1 },
  { label: "📖 Đọc sách · 4×30p", name: "Đọc sách", window: "EVENING", freq: 4, dur: 30, load: 1 },
  { label: "🌐 Ngoại ngữ · 5×30p", name: "Ôn ngoại ngữ", window: "MORNING", freq: 5, dur: 30, load: 2 },
  { label: "🧘 Thiền · 7×15p", name: "Thiền / Giãn cơ", window: "MORNING", freq: 7, dur: 15, load: 1 },
];

let showListHabitForm = false;
let editingListHabitId = null;
let showListFixedForm = false;
let editingListFixedId = null;

function _formatDaysVi(dayOfWeek) {
  if (!Array.isArray(dayOfWeek)) {
    const s = String(dayOfWeek || "").trim();
    if (s.toUpperCase() === "ALL") return "Hằng ngày (T2–CN)";
    return humanizeWeekdaysVi(s);
  }
  if (dayOfWeek.length === 7) return "Hằng ngày (T2–CN)";
  return dayOfWeek
    .map((d) => {
      const idx = WEEKDAYS_EN.findIndex((w) => w.toLowerCase() === String(d).toLowerCase());
      return idx >= 0 ? WEEKDAYS_VI_SHORT[idx] : d;
    })
    .join(", ");
}

function _renderCategoryTabsBar(activeCat, tasksCount, habitsCount, fixedCount) {
  return `
    <div class="list-category-tabs" role="tablist" aria-label="Phân loại danh sách công việc">
      <button type="button" class="list-cat-tab ${activeCat === "tasks" ? "active" : ""}" role="tab" aria-selected="${activeCat === "tasks"}" data-list-cat-tab="tasks">
        <span>📋 Danh sách nhiệm vụ</span>
        <span class="badge badge-info mono">${tasksCount}</span>
      </button>
      <button type="button" class="list-cat-tab ${activeCat === "habits" ? "active" : ""}" role="tab" aria-selected="${activeCat === "habits"}" data-list-cat-tab="habits">
        <span>🔁 Thói quen</span>
        <span class="badge badge-neutral mono">${habitsCount}</span>
      </button>
      <button type="button" class="list-cat-tab ${activeCat === "fixed" ? "active" : ""}" role="tab" aria-selected="${activeCat === "fixed"}" data-list-cat-tab="fixed">
        <span>📌 Lịch cố định</span>
        <span class="badge badge-neutral mono">${fixedCount}</span>
      </button>
    </div>`;
}

function _renderHabitsCategoryTab(habits) {
  const editingH = editingListHabitId ? habits.find((h) => h.habit_id === editingListHabitId) : null;
  const presetsHtml = HABIT_PRESETS.map(
    (p, idx) => `<button type="button" class="btn btn-sm btn-tonal" data-list-habit-preset="${idx}">+ ${esc(p.label)}</button>`
  ).join("");

  const formHtml =
    showListHabitForm || editingH
      ? `
      <form id="frmListHabit" class="card" style="padding:14px 16px;margin-bottom:12px;display:flex;flex-direction:column;gap:10px;">
        <strong>${editingH ? `✏️ Chỉnh sửa thói quen "${esc(editingH.name)}"` : "➕ Thêm thói quen lặp hằng tuần"}</strong>
        <div style="display:grid;grid-template-columns:repeat(auto-fit, minmax(150px, 1fr));gap:10px;align-items:end;">
          <div class="field">
            <label>Tên thói quen</label>
            <input type="text" id="inpListHabitName" class="input" value="${esc(editingH?.name || "")}" placeholder="VD: Chạy bộ, Học từ vựng..." required />
          </div>
          <div class="field">
            <label>Buổi ưu tiên</label>
            <select id="selListHabitWin" class="select">
              ${["MORNING", "AFTERNOON", "EVENING", "ANYTIME"]
                .map(
                  (w) => `<option value="${w}" ${(editingH?.preferred_window || "EVENING") === w ? "selected" : ""}>${esc(WINDOW_LABELS[w] || w)}</option>`
                )
                .join("")}
            </select>
          </div>
          <div class="field">
            <label>Số buổi / tuần</label>
            <input type="number" id="inpListHabitFreq" class="input mono" min="1" max="7" value="${editingH?.frequency_per_week || 3}" required />
          </div>
          <div class="field">
            <label>Thời lượng (phút, bội số 15p)</label>
            <input type="number" id="inpListHabitDur" class="input mono" min="15" max="180" step="15" value="${editingH?.duration_min || 30}" required />
          </div>
        </div>
        <div style="display:flex;justify-content:flex-end;gap:8px;">
          <button type="button" class="btn btn-sm btn-ghost" id="btnCancelListHabit">Hủy</button>
          <button type="submit" class="btn btn-sm btn-primary">${editingH ? "Lưu thay đổi" : "Thêm thói quen"}</button>
        </div>
      </form>`
      : "";

  const rowsHtml = habits.length
    ? habits
        .map(
          (h) => `
        <div class="chrono-item">
          <div><span class="badge badge-teal">Thói quen</span></div>
          <div class="mono" style="font-weight:600;">${h.frequency_per_week} buổi/tuần · ${h.duration_min}p</div>
          <div>
            <strong>${esc(h.name)}</strong>
            <span class="badge badge-neutral" style="margin-left:6px;">${esc(WINDOW_LABELS[h.preferred_window] || h.preferred_window)}</span>
          </div>
          <div class="chrono-item-actions">
            <button type="button" class="btn btn-sm" data-edit-list-habit="${esc(h.habit_id)}">✏️ Sửa</button>
            <button type="button" class="btn btn-sm btn-danger" data-del-list-habit="${esc(h.habit_id)}">🗑️ Xóa</button>
          </div>
        </div>`
        )
        .join("")
    : `<div style="padding:24px;text-align:center;color:var(--p-muted);">Chưa có thói quen nào. Hãy chọn nhanh mẫu ở trên hoặc bấm <strong>+ Tạo thói quen riêng</strong>.</div>`;

  return `
    <div class="card list-toolbar" style="margin-bottom:12px;">
      <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;">
        <span style="font-size:12.5px;color:var(--p-muted);margin-right:4px;">Thêm nhanh:</span>
        ${presetsHtml}
      </div>
      <button type="button" class="btn btn-sm btn-primary" id="btnOpenListHabitForm">+ Tạo thói quen riêng</button>
    </div>
    ${formHtml}
    <section class="card chrono-day-group">
      <header class="chrono-day-head">
        <strong>🔁 Danh sách thói quen hằng tuần (${habits.length})</strong>
        <span style="font-size:12px;color:var(--p-muted);">Tự động xếp vào các khe trống phù hợp mỗi tuần</span>
      </header>
      <div>${rowsHtml}</div>
    </section>
  `;
}

function _renderFixedCategoryTab(commitments, fixedEvents) {
  const sleep = commitments?.sleep_schedule || { daily_start_time: "23:30", daily_end_time: "06:30" };
  const sleepHours = computeSleepHours(sleep.daily_start_time, sleep.daily_end_time);
  const editingEv = editingListFixedId ? fixedEvents.find((e) => e.event_id === editingListFixedId) : null;
  const editingDays = Array.isArray(editingEv?.day_of_week)
    ? new Set(editingEv.day_of_week)
    : editingEv?.day_of_week === "ALL"
      ? new Set(WEEKDAYS_EN)
      : editingEv?.day_of_week
        ? new Set([editingEv.day_of_week])
        : new Set(["Monday", "Wednesday", "Friday"]);

  const formHtml =
    showListFixedForm || editingEv
      ? `
      <form id="frmListFixed" class="card" style="padding:14px 16px;margin-bottom:12px;display:flex;flex-direction:column;gap:10px;">
        <strong>${editingEv ? `✏️ Sửa lịch cố định "${esc(editingEv.title)}"` : "➕ Thêm lịch cố định (Lớp học / Giờ ăn / Ca làm)"}</strong>
        <div style="display:grid;grid-template-columns:repeat(auto-fit, minmax(150px, 1fr));gap:10px;align-items:end;">
          <div class="field">
            <label>Tên hoạt động cố định</label>
            <input type="text" id="inpListFixedTitle" class="input" value="${esc(editingEv?.title || "")}" placeholder="VD: Lớp Giải tích, Ăn trưa..." required />
          </div>
          <div class="field">
            <label>Phân loại</label>
            <select id="selListFixedCat" class="select">
              ${[
                ["ACADEMIC_CLASS", "Lớp học trên trường"],
                ["MEAL", "Bữa ăn hằng ngày"],
                ["WORK", "Ca làm thêm / Họp"],
                ["PERSONAL", "Sinh hoạt cố định khác"],
              ]
                .map(([k, lbl]) => `<option value="${k}" ${(editingEv?.category || "ACADEMIC_CLASS") === k ? "selected" : ""}>${lbl}</option>`)
                .join("")}
            </select>
          </div>
          <div class="field">
            <label>Từ giờ</label>
            <input type="time" id="inpListFixedStart" class="input mono" value="${esc(editingEv?.start_time || "08:00")}" required />
          </div>
          <div class="field">
            <label>Đến giờ</label>
            <input type="time" id="inpListFixedEnd" class="input mono" value="${esc(editingEv?.end_time || "10:00")}" required />
          </div>
        </div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <span style="font-size:12px;color:var(--p-muted);">Các ngày lặp:</span>
          ${WEEKDAYS_EN.map(
            (dEn, i) => `
            <label style="display:inline-flex;align-items:center;gap:4px;font-size:12.5px;cursor:pointer;">
              <input type="checkbox" data-list-fixed-day="${dEn}" ${editingDays.has(dEn) ? "checked" : ""} />
              <span>${WEEKDAYS_VI_SHORT[i]}</span>
            </label>`
          ).join("")}
        </div>
        <div style="display:flex;justify-content:flex-end;gap:8px;">
          <button type="button" class="btn btn-sm btn-ghost" id="btnCancelListFixed">Hủy</button>
          <button type="submit" class="btn btn-sm btn-primary">${editingEv ? "Lưu thay đổi" : "Thêm lịch cố định"}</button>
        </div>
      </form>`
      : "";

  const rowsHtml = fixedEvents.length
    ? fixedEvents
        .map((ev) => {
          const cat = String(ev.category || "ACADEMIC_CLASS").toUpperCase();
          const badgeCls = cat === "MEAL" ? "badge-teal" : cat === "ACADEMIC_CLASS" ? "badge-info" : "badge-neutral";
          return `
            <div class="chrono-item">
              <div><span class="badge ${badgeCls}">${esc(CATEGORY_LABELS[cat] || cat)}</span></div>
              <div class="mono" style="font-weight:600;">${esc(ev.start_time)} – ${esc(ev.end_time)}</div>
              <div>
                <strong>${esc(ev.title)}</strong>
                <span style="font-size:12px;color:var(--p-muted);margin-left:8px;">${esc(_formatDaysVi(ev.day_of_week))}</span>
              </div>
              <div class="chrono-item-actions">
                <button type="button" class="btn btn-sm" data-edit-list-fixed="${esc(ev.event_id)}">✏️ Sửa</button>
                <button type="button" class="btn btn-sm btn-danger" data-list-del-fixed="${esc(ev.event_id)}">🗑️ Xóa</button>
              </div>
            </div>`;
        })
        .join("")
    : `<div style="padding:24px;text-align:center;color:var(--p-muted);">Chưa có lớp học, bữa ăn hoặc ca cố định nào.</div>`;

  return `
    <div class="card list-toolbar" style="margin-bottom:12px;">
      <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
        <span>💤 <strong>Giờ ngủ hằng đêm:</strong></span>
        <input type="time" id="inpListSleepStart" class="input mono" value="${esc(sleep.daily_start_time || "23:30")}" style="width:106px;min-height:30px;padding:2px 6px;" />
        <span>→</span>
        <input type="time" id="inpListSleepEnd" class="input mono" value="${esc(sleep.daily_end_time || "06:30")}" style="width:106px;min-height:30px;padding:2px 6px;" />
        <span class="badge badge-ok mono">${sleepHours}h/đêm</span>
        <button type="button" class="btn btn-sm" id="btnSaveListSleep">Lưu giờ ngủ</button>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        <input type="file" id="inpListIcsUpload" accept=".ics" hidden />
        <button type="button" class="btn btn-sm btn-tonal" id="btnTriggerListIcs">📥 Nhập lịch .ics</button>
        <button type="button" class="btn btn-sm btn-primary" id="btnOpenListFixedForm">+ Thêm lịch cố định</button>
      </div>
    </div>
    ${formHtml}
    <section class="card chrono-day-group">
      <header class="chrono-day-head">
        <strong>📌 Danh sách lịch cố định &amp; Bữa ăn (${fixedEvents.length})</strong>
        <span style="font-size:12px;color:var(--p-muted);">Khóa cứng — thuật toán tự động tránh đè lên các khung giờ này</span>
      </header>
      <div>${rowsHtml}</div>
    </section>
  `;
}

export function renderListView(container, callbacks) {
  if (!container) return;

  const activeCat = state.listCategoryTab || "tasks"; // Default tab is "tasks" (Danh sách nhiệm vụ)
  const habits = Array.isArray(state.commitments?.personal_habits) ? state.commitments.personal_habits : [];
  const fixedEvents = Array.isArray(state.commitments?.fixed_events) ? state.commitments.fixed_events : [];
  const tasksCount = (state.tasks || []).length;

  const tabsHeaderHtml = _renderCategoryTabsBar(activeCat, tasksCount, habits.length, fixedEvents.length);

  if (activeCat === "habits") {
    container.innerHTML = `${tabsHeaderHtml}${_renderHabitsCategoryTab(habits)}`;
    _wireCategoryTabs(container, callbacks);
    _wireHabitsTab(container, callbacks);
    return;
  }

  if (activeCat === "fixed") {
    container.innerHTML = `${tabsHeaderHtml}${_renderFixedCategoryTab(state.commitments, fixedEvents)}`;
    _wireCategoryTabs(container, callbacks);
    _wireFixedTab(container, callbacks);
    return;
  }

  // Default Tab: `tasks` — Danh sách nhiệm vụ
  const horizonDays = Math.max(7, Math.min(14, Number(state.commitments.horizon_days) || 7));
  const wsDate = parseWeekStartDate(state.commitments.planning_week_start);
  const nowSlot = resolveNowSlot(state.commitments);
  const rawNowDayOffset = resolveNowDayOffset(state.commitments);
  const todayDayIdx = rawNowDayOffset !== null ? rawNowDayOffset : slotToDayIndex(nowSlot);

  const blocks = state.currentSchedule?.blocks || [];
  const placedTaskIds = new Set(blocks.map((b) => String(b.task_id || "")));
  const taskById = new Map((state.tasks || []).map((t) => [String(t.task_id || ""), t]));
  const unplacedMap = new Map();
  for (const u of state.currentSchedule?.unplaced_tasks || []) {
    const tid = String(u.task_id || "");
    if (!tid) continue;
    const rawT = taskById.get(tid);
    unplacedMap.set(tid, {
      task_id: tid,
      title: u.title || rawT?.title || tid,
      duration_min: Number(u.duration_min || rawT?.duration_min || 60),
      category: rawT?.category || u.category || "ASSIGNMENT",
      deadline_day: rawT?.deadline_day || u.deadline_day || "",
      deadline_time: rawT?.deadline_time || u.deadline_time || "",
      reason: u.reason || "Chưa tìm được khe trống phù hợp",
      reason_code: u.reason_code || "",
    });
  }
  for (const t of state.tasks || []) {
    const tid = String(t.task_id || "");
    if (!tid || placedTaskIds.has(tid) || unplacedMap.has(tid)) continue;
    unplacedMap.set(tid, {
      task_id: tid,
      title: t.title || tid,
      duration_min: Number(t.duration_min || 60),
      category: t.category || "ASSIGNMENT",
      deadline_day: t.deadline_day || "",
      deadline_time: t.deadline_time || "",
      reason: "Chưa được xếp lên lịch",
      reason_code: "",
    });
  }
  const allUnplaced = Array.from(unplacedMap.values());
  const pinnedIds = new Set((state.pinnedBlocks || []).map((b) => b.block_id));
  const warningBlockIds = new Set();
  for (const c of state.currentEvaluation?.d1_icee_critiques || []) {
    for (const bid of c.block_ids || []) warningBlockIds.add(bid);
  }

  const filter = state.listFilter || "all";
  const search = (state.listSearch || "").trim().toLowerCase();
  const completedHistory = Array.isArray(state.completedHistory) ? state.completedHistory : [];

  const dayGroupsHtml = [];

  for (let d = 0; d < horizonDays; d++) {
    const dt = addDays(wsDate, d);
    const isToday = d === todayDayIdx;
    const isPastDay = d < todayDayIdx;

    const items = [];
    if (state.listShowSleep) {
      for (const seg of getSleepSegmentsForDay(state.commitments.sleep_schedule)) {
        items.push({
          kind: "sleep",
          startMin: seg.startMin,
          endMin: seg.endMin,
          durationMin: seg.endMin - seg.startMin,
          title: seg.label,
          category: "SLEEP",
          temporal: d * 96 + Math.floor(seg.endMin / 15) <= nowSlot ? "past" : d * 96 + Math.floor(seg.startMin / 15) <= nowSlot ? "now" : "future",
          hasWarning: false,
        });
      }
    }

    const fixedEvs = expandFixedEventsForDay(state.commitments.fixed_events, d % 7);
    const classMin = fixedEvs
      .filter((e) => String(e.category || "").toUpperCase() === "ACADEMIC_CLASS")
      .reduce((acc, e) => acc + e.durationMin, 0);

    const dayBlocks = blocks
      .filter((b) => slotToDayIndex(b.start_slot) === d)
      .sort((a, b) => a.start_slot - b.start_slot);
    const studyMin = dayBlocks.reduce((acc, b) => acc + Number(b.duration_min || 0), 0);

    for (const b of dayBlocks) {
      const startMin = slotToMinuteInDay(b.start_slot);
      const dur = Number(b.duration_min || (b.end_slot - b.start_slot) * 15);
      const endMin = startMin + dur;
      const temporal = b.end_slot <= nowSlot ? "past" : b.start_slot <= nowSlot ? "now" : "future";
      const load = Number(b.cognitive_load || 2);
      const energy = b.energy_level || getEnergyForHour(state.commitments, Math.floor(startMin / 60));
      const firstReason = (b.reasons || [])[0];
      const reasonSummary = typeof firstReason === "string" ? firstReason : firstReason?.text || firstReason?.code || "";

      items.push({
        kind: "study",
        block: b,
        startMin,
        endMin,
        durationMin: dur,
        title: b.title,
        category: b.category || "DEADLINE",
        load,
        energy,
        isPinned: pinnedIds.has(b.block_id),
        doneInfo: state.completedBlocks[b.block_id],
        reasonSummary,
        temporal,
        hasWarning: warningBlockIds.has(b.block_id) || (load === 3 && energy === 1),
      });

      const restEnd = endMin + 15;
      const overlapsFixedOrNext =
        fixedEvs.some((fe) => fe.startMin < restEnd && fe.endMin > endMin) ||
        dayBlocks.some((nb) => nb.block_id !== b.block_id && slotToMinuteInDay(nb.start_slot) < restEnd && slotToMinuteInDay(nb.start_slot) >= endMin);
      if ((load === 3 || dur >= 90) && restEnd <= 1440 && !overlapsFixedOrNext) {
        items.push({
          kind: "rest",
          startMin: endMin,
          endMin: restEnd,
          durationMin: 15,
          title: "Nghỉ giải lao ngắn",
          category: "REST",
          temporal: d * 96 + Math.floor(restEnd / 15) <= nowSlot ? "past" : d * 96 + Math.floor(endMin / 15) <= nowSlot ? "now" : "future",
          hasWarning: false,
        });
      }
    }

    items.sort((a, b) => a.startMin - b.startMin);

    const filtered = items.filter((it) => {
      if (it.kind === "rest" && (filter === "study" || filter === "warning" || search)) return false;
      if (filter === "study" && it.kind !== "study") return false;
      if (filter === "past" && it.temporal !== "past") return false;
      if (filter === "today" && !isToday) return false;
      if (filter === "future" && it.temporal !== "future") return false;
      if (filter === "warning" && !it.hasWarning) return false;
      if (search) {
        const hay = `${it.title} ${it.category} ${it.reasonSummary || ""}`.toLowerCase();
        if (!hay.includes(search)) return false;
      }
      return true;
    });

    if (filtered.length === 0 || filter === "unplaced") continue;

    const totalLoad = classMin + studyMin;
    const rowsHtml = filtered
      .map((it) => {
        const temporalBadge =
          it.temporal === "now"
            ? `<span class="badge badge-danger">Đang diễn ra</span>`
            : it.temporal === "past"
              ? `<span class="badge badge-neutral">Đã qua</span>`
              : `<span class="badge badge-ok">Sắp tới</span>`;

        if (it.kind === "rest") {
          return `
            <div class="chrono-item is-rest ${it.temporal === "past" ? "is-past" : ""}" style="opacity:0.75;">
              <div><span class="badge badge-teal">Nghỉ 15p</span></div>
              <div class="mono" style="font-size:12px;">${minToHHMM(it.startMin)} – ${minToHHMM(it.endMin)}</div>
              <div style="color:var(--p-muted);font-size:12.5px;">☕ ${esc(it.title)}</div>
              <div></div>
            </div>`;
        }

        if (it.kind === "sleep") {
          return `
            <div class="chrono-item ${it.temporal === "past" ? "is-past" : ""}">
              <div>${temporalBadge}</div>
              <div class="mono" style="font-weight:600;">${minToHHMM(it.startMin)} – ${minToHHMM(it.endMin)}</div>
              <div><strong>${esc(it.title)}</strong></div>
              <div style="color:var(--p-muted);font-size:12px;">Cố định</div>
            </div>`;
        }

        const b = it.block;
        const srcTask = (state.tasks || []).find((t) => t.task_id === b.task_id);
        const attCount = Array.isArray(srcTask?.attachments) ? srcTask.attachments.length : 0;
        const loadCls = it.load === 3 ? "badge-danger" : it.load === 2 ? "badge-warn" : "badge-ok";
        return `
          <div class="chrono-item is-clickable ${it.temporal === "past" ? "is-past" : ""} ${it.temporal === "now" ? "is-now" : ""}" data-list-row-inspect="${esc(b.block_id)}">
            <div>${temporalBadge}</div>
            <div class="mono" style="font-weight:600;">${minToHHMM(it.startMin)} – ${minToHHMM(it.endMin)} <span style="color:var(--p-muted);font-weight:400;">(${it.durationMin}p)</span></div>
            <div style="display:flex;flex-direction:column;gap:3px;">
              <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
                <strong>${esc(b.title)}</strong>
                <span class="badge badge-neutral">${esc(CATEGORY_LABELS[it.category] || it.category)}</span>
                ${attCount > 0 ? `<span class="badge badge-info">📎 ${attCount} tệp</span>` : ""}
                ${state.developerMode ? `<span class="badge ${loadCls}">L${it.load}</span><span class="badge ${it.energy === 3 ? "badge-info" : "badge-neutral"}">${it.energy === 3 ? "Peak E3" : `E${it.energy}`}</span>` : ""}
                ${it.isPinned ? `<span class="badge badge-dark">Khóa Highlight</span>` : ""}
                ${it.doneInfo ? `<span class="badge badge-ok">Xong ${it.doneInfo.actual_min}p</span>` : ""}
                ${it.hasWarning ? `<span class="badge badge-warn">Cần chú ý</span>` : ""}
              </div>
              ${state.developerMode && it.reasonSummary ? `<div style="font-size:12px;color:var(--p-muted);">${esc(it.reasonSummary)}</div>` : ""}
            </div>
            <div class="chrono-item-actions">
              <button type="button" class="btn btn-sm" data-list-pin="${esc(b.block_id)}">${it.isPinned ? "Tắt khóa" : "Khóa"}</button>
              <button type="button" class="btn btn-sm btn-tonal" data-list-inspect="${esc(b.block_id)}">Chi tiết</button>
              <button type="button" class="btn btn-sm" data-list-edit-task="${esc(b.task_id)}" title="Sửa công việc này">✏️</button>
              <button type="button" class="btn btn-sm btn-danger" data-list-del-task="${esc(b.task_id)}" title="Xóa công việc này">🗑️</button>
            </div>
          </div>`;
      })
      .join("");

    dayGroupsHtml.push(`
      <section class="card chrono-day-group">
        <header class="chrono-day-head ${isToday ? "is-today" : ""}">
          <div style="display:flex;align-items:center;gap:8px;">
            <strong>${WEEKDAYS_VI_FULL[d % 7]}, <span class="mono">${fmtDDMMYYYY(dt)}</span></strong>
            ${isToday ? `<span class="badge badge-ok">HÔM NAY</span>` : isPastDay ? `<span class="badge badge-neutral">Quá khứ</span>` : ""}
          </div>
          ${
            state.developerMode
              ? `<div class="mono" style="font-size:12px;color:var(--p-ink-soft);">Tổng tải Lớp + Tự học: <strong>${totalLoad}p</strong> / 540p</div>`
              : `<div class="mono" style="font-size:12px;color:var(--p-muted);">${dayBlocks.length} phiên nhiệm vụ</div>`
          }
        </header>
        <div>${rowsHtml}</div>
      </section>`);
  }

  const filteredUnplaced = allUnplaced.filter((u) => {
    if (!["all", "study", "warning", "unplaced"].includes(filter)) return false;
    if (search) {
      const hay = `${u.title} ${u.category} ${u.reason} ${u.deadline_day}`.toLowerCase();
      if (!hay.includes(search)) return false;
    }
    return true;
  });

  const unplacedSectionHtml =
    filteredUnplaced.length > 0
      ? `<section class="card chrono-day-group" id="listUnplacedSection">
          <header class="chrono-day-head">
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <strong>⚠️ Nhiệm vụ chưa xếp được lên lịch (${filteredUnplaced.length})</strong>
              <span class="badge badge-danger">Cần sửa giờ hoặc xóa bớt</span>
            </div>
          </header>
          <div>
            ${filteredUnplaced
              .map(
                (u) => `
              <div class="chrono-item">
                <div><span class="badge badge-danger">Chưa xếp</span></div>
                <div class="mono" style="font-weight:600;">${u.duration_min}p${u.deadline_day ? `<div style="font-size:11px;color:var(--p-muted);font-weight:400;">Hạn: ${esc(u.deadline_day)} ${esc(u.deadline_time || "")}</div>` : ""}</div>
                <div style="display:flex;flex-direction:column;gap:3px;">
                  <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
                    <strong>${esc(u.title)}</strong>
                    <span class="badge badge-neutral">${esc(CATEGORY_LABELS[u.category] || u.category)}</span>
                  </div>
                  <div style="font-size:12px;color:var(--p-muted);">${esc(u.reason)}</div>
                </div>
                <div class="chrono-item-actions">
                  <button type="button" class="btn btn-sm" data-list-edit-task="${esc(u.task_id)}">✏️ Sửa</button>
                  <button type="button" class="btn btn-sm btn-danger" data-list-del-task="${esc(u.task_id)}">🗑️ Xóa</button>
                </div>
              </div>`
              )
              .join("")}
          </div>
        </section>`
      : "";

  const filteredCompleted =
    filter === "past"
      ? completedHistory.filter((c) => {
          if (!search) return true;
          const hay = `${c.title || ""} ${c.category || ""} ${c.day || ""}`.toLowerCase();
          return hay.includes(search);
        })
      : [];

  const completedSectionHtml =
    filteredCompleted.length > 0
      ? `<section class="card chrono-day-group" id="listCompletedSection">
          <header class="chrono-day-head">
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <strong>✅ Nhiệm vụ đã hoàn thành (${filteredCompleted.length})</strong>
              <span class="badge badge-ok">Đã lưu lịch sử</span>
            </div>
          </header>
          <div>
            ${filteredCompleted
              .map((c) => {
                const slotTxt = c.day && c.start_time ? `${humanizeWeekdaysVi(c.day)} ${c.start_time}–${c.end_time || ""}` : "";
                return `
                  <div class="chrono-item is-past">
                    <div><span class="badge badge-ok">Đã hoàn thành</span></div>
                    <div class="mono" style="font-weight:600;">${Number(c.actual_min || c.planned_min || 60)}p</div>
                    <div>
                      <strong>${esc(c.title || c.task_id)}</strong>
                      ${slotTxt ? `<div style="font-size:12px;color:var(--p-muted);">${esc(slotTxt)}</div>` : ""}
                    </div>
                    <div class="chrono-item-actions">
                      <button type="button" class="btn btn-sm btn-danger" data-list-del-completed="${esc(c.id)}" title="Xóa khỏi lịch sử">🗑️</button>
                    </div>
                  </div>`;
              })
              .join("")}
          </div>
        </section>`
      : "";

  const filterOptions = [
    ["all", "Tất cả nhiệm vụ"],
    ...(allUnplaced.length > 0 ? [["unplaced", `Chưa xếp được (${allUnplaced.length})`]] : []),
    ["today", "Hôm nay"],
    ["future", "Sắp tới"],
    ["past", completedHistory.length > 0 ? `Đã xong (${completedHistory.length})` : "Đã xong"],
    ["warning", "Có cảnh báo"],
  ];

  const prevSearchEl = container.querySelector("#inpListSearch");
  const hadSearchFocus = Boolean(prevSearchEl && document.activeElement === prevSearchEl);
  const searchSelStart = prevSearchEl?.selectionStart ?? String(state.listSearch || "").length;
  const searchSelEnd = prevSearchEl?.selectionEnd ?? String(state.listSearch || "").length;

  container.innerHTML = `
    ${tabsHeaderHtml}
    <div class="card list-toolbar">
      <div class="filter-pills">
        ${filterOptions
          .map(
            ([k, lbl]) =>
              `<button type="button" class="filter-pill ${filter === k ? "active" : ""}" data-list-filter="${k}">${lbl}</button>`
          )
          .join("")}
      </div>
      <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
        <label class="toggle-label">
          <input type="checkbox" id="chkListSleep" ${state.listShowSleep ? "checked" : ""} />
          <span>Hiện giờ ngủ</span>
        </label>
        <input type="search" class="input" id="inpListSearch" placeholder="Tìm tên nhiệm vụ..." value="${esc(state.listSearch)}" style="width:210px;min-height:32px;" />
      </div>
    </div>

    ${completedSectionHtml}
    ${unplacedSectionHtml}

    ${
      dayGroupsHtml.length > 0 || unplacedSectionHtml || completedSectionHtml
        ? dayGroupsHtml.join("")
        : `<div class="card" style="padding:28px;text-align:center;color:var(--p-muted);">Chưa có nhiệm vụ riêng nào khớp bộ lọc. (Chuyển sang tab <strong>Thói quen</strong> hoặc <strong>Lịch cố định</strong> ở trên để xem lịch lặp hằng tuần).</div>`
    }
  `;

  _wireCategoryTabs(container, callbacks);

  container.querySelectorAll("[data-list-filter]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.listFilter = btn.getAttribute("data-list-filter");
      renderListView(container, callbacks);
    });
  });
  container.querySelector("#chkListSleep")?.addEventListener("change", (e) => {
    state.listShowSleep = e.target.checked;
    renderListView(container, callbacks);
  });
  const searchInp = container.querySelector("#inpListSearch");
  if (hadSearchFocus && searchInp) {
    searchInp.focus();
    try {
      searchInp.setSelectionRange(searchSelStart, searchSelEnd);
    } catch {}
  }
  searchInp?.addEventListener("input", (e) => {
    state.listSearch = e.target.value;
    renderListView(container, callbacks);
  });

  container.querySelectorAll("[data-list-row-inspect]").forEach((row) =>
    row.addEventListener("click", (e) => {
      if (e.target.closest("button, a, input, select, textarea")) return;
      callbacks.onInspectBlock(row.getAttribute("data-list-row-inspect"));
    })
  );
  container.querySelectorAll("[data-list-inspect]").forEach((btn) =>
    btn.addEventListener("click", () => callbacks.onInspectBlock(btn.getAttribute("data-list-inspect")))
  );
  container.querySelectorAll("[data-list-pin]").forEach((btn) =>
    btn.addEventListener("click", () => callbacks.onTogglePin(btn.getAttribute("data-list-pin")))
  );
  container.querySelectorAll("[data-list-edit-task]").forEach((btn) =>
    btn.addEventListener("click", () => callbacks.onEditTask?.(btn.getAttribute("data-list-edit-task")))
  );
  container.querySelectorAll("[data-list-del-task]").forEach((btn) =>
    btn.addEventListener("click", () => callbacks.onDeleteTask?.(btn.getAttribute("data-list-del-task")))
  );
  container.querySelectorAll("[data-list-del-completed]").forEach((btn) =>
    btn.addEventListener("click", () => callbacks.onDeleteCompletedHistory?.(btn.getAttribute("data-list-del-completed")))
  );
}

function _wireCategoryTabs(container, callbacks) {
  container.querySelectorAll("[data-list-cat-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.listCategoryTab = btn.getAttribute("data-list-cat-tab") || "tasks";
      renderListView(container, callbacks);
    });
  });
}

function _wireHabitsTab(container, callbacks) {
  container.querySelector("#btnOpenListHabitForm")?.addEventListener("click", () => {
    editingListHabitId = null;
    showListHabitForm = true;
    renderListView(container, callbacks);
  });
  container.querySelector("#btnCancelListHabit")?.addEventListener("click", () => {
    editingListHabitId = null;
    showListHabitForm = false;
    renderListView(container, callbacks);
  });

  container.querySelectorAll("[data-list-habit-preset]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const p = HABIT_PRESETS[Number(btn.getAttribute("data-list-habit-preset"))];
      if (!p) return;
      callbacks.onMutateCommitments?.(
        () => {
          state.commitments.personal_habits = [
            ...(state.commitments.personal_habits || []),
            {
              habit_id: `HABIT_${Date.now()}`,
              name: p.name,
              preferred_window: p.window,
              frequency_per_week: p.freq,
              duration_min: p.dur,
              category: "HABIT",
              cognitive_load: p.load,
            },
          ];
        },
        `thêm thói quen "${p.name}"`,
        `🔁 Đã thêm thói quen "${p.name}".`
      );
    });
  });

  container.querySelectorAll("[data-edit-list-habit]").forEach((btn) => {
    btn.addEventListener("click", () => {
      editingListHabitId = btn.getAttribute("data-edit-list-habit");
      showListHabitForm = true;
      renderListView(container, callbacks);
    });
  });

  container.querySelectorAll("[data-del-list-habit]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const hid = btn.getAttribute("data-del-list-habit");
      callbacks.onMutateCommitments?.(
        () => {
          state.commitments.personal_habits = (state.commitments.personal_habits || []).filter((h) => h.habit_id !== hid);
        },
        "xóa thói quen",
        "🗑️ Đã xóa thói quen khỏi lịch tuần."
      );
    });
  });

  container.querySelector("#frmListHabit")?.addEventListener("submit", (ev) => {
    ev.preventDefault();
    const name = container.querySelector("#inpListHabitName")?.value.trim();
    const win = container.querySelector("#selListHabitWin")?.value || "EVENING";
    const freq = Math.max(1, Math.min(7, Number(container.querySelector("#inpListHabitFreq")?.value || 3)));
    const dur = Math.max(15, Math.round(Number(container.querySelector("#inpListHabitDur")?.value || 30) / 15) * 15);
    if (!name) return;

    const editId = editingListHabitId;
    editingListHabitId = null;
    showListHabitForm = false;

    callbacks.onMutateCommitments?.(
      () => {
        const list = [...(state.commitments.personal_habits || [])];
        if (editId) {
          const idx = list.findIndex((h) => h.habit_id === editId);
          if (idx >= 0) {
            list[idx] = { ...list[idx], name, preferred_window: win, frequency_per_week: freq, duration_min: dur };
          }
        } else {
          list.push({
            habit_id: `HABIT_${Date.now()}`,
            name,
            preferred_window: win,
            frequency_per_week: freq,
            duration_min: dur,
            category: "HABIT",
            cognitive_load: 1,
          });
        }
        state.commitments.personal_habits = list;
      },
      editId ? `sửa thói quen "${name}"` : `thêm thói quen "${name}"`,
      `✅ Đã lưu thói quen "${name}".`
    );
  });
}

function _wireFixedTab(container, callbacks) {
  container.querySelector("#btnSaveListSleep")?.addEventListener("click", () => {
    const sStart = container.querySelector("#inpListSleepStart")?.value || "23:30";
    const sEnd = container.querySelector("#inpListSleepEnd")?.value || "06:30";
    callbacks.onMutateCommitments?.(
      () => {
        state.commitments.sleep_schedule = {
          ...(state.commitments.sleep_schedule || {}),
          daily_start_time: sStart,
          daily_end_time: sEnd,
          is_hard_lock: true,
        };
      },
      "cập nhật giờ ngủ",
      `💤 Đã lưu khung giờ ngủ ${sStart} – ${sEnd}.`
    );
  });

  container.querySelector("#btnTriggerListIcs")?.addEventListener("click", () => {
    container.querySelector("#inpListIcsUpload")?.click();
  });
  container.querySelector("#inpListIcsUpload")?.addEventListener("change", (ev) => {
    const file = ev.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      callbacks.onImportIcsFile?.(file.name, String(reader.result || ""));
    };
    reader.readAsText(file);
    ev.target.value = "";
  });

  container.querySelector("#btnOpenListFixedForm")?.addEventListener("click", () => {
    editingListFixedId = null;
    showListFixedForm = true;
    renderListView(container, callbacks);
  });
  container.querySelector("#btnCancelListFixed")?.addEventListener("click", () => {
    editingListFixedId = null;
    showListFixedForm = false;
    renderListView(container, callbacks);
  });

  container.querySelectorAll("[data-edit-list-fixed]").forEach((btn) => {
    btn.addEventListener("click", () => {
      editingListFixedId = btn.getAttribute("data-edit-list-fixed");
      showListFixedForm = true;
      renderListView(container, callbacks);
    });
  });

  container.querySelectorAll("[data-list-del-fixed]").forEach((btn) => {
    btn.addEventListener("click", () => {
      callbacks.onDeleteFixedEvent?.(btn.getAttribute("data-list-del-fixed"));
    });
  });

  container.querySelector("#frmListFixed")?.addEventListener("submit", (ev) => {
    ev.preventDefault();
    const title = container.querySelector("#inpListFixedTitle")?.value.trim();
    const category = container.querySelector("#selListFixedCat")?.value || "ACADEMIC_CLASS";
    const start_time = container.querySelector("#inpListFixedStart")?.value || "08:00";
    const end_time = container.querySelector("#inpListFixedEnd")?.value || "10:00";
    const checkedDays = [...container.querySelectorAll("[data-list-fixed-day]:checked")].map((c) =>
      c.getAttribute("data-list-fixed-day")
    );
    if (!title || checkedDays.length === 0) return;
    const day_of_week = checkedDays.length === 7 ? "ALL" : checkedDays;

    const editId = editingListFixedId;
    editingListFixedId = null;
    showListFixedForm = false;

    callbacks.onMutateCommitments?.(
      () => {
        const list = [...(state.commitments.fixed_events || [])];
        if (editId) {
          const idx = list.findIndex((e) => e.event_id === editId);
          if (idx >= 0) {
            list[idx] = { ...list[idx], title, category, start_time, end_time, day_of_week };
          }
        } else {
          list.push({
            event_id: `FIXED_${Date.now()}`,
            title,
            category,
            start_time,
            end_time,
            day_of_week,
          });
        }
        state.commitments.fixed_events = list;
      },
      editId ? `sửa lịch cố định "${title}"` : `thêm lịch cố định "${title}"`,
      `📌 Đã lưu lịch cố định "${title}".`
    );
  });
}
