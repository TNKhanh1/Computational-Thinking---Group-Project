/**
 * Biorhythm & Daily Routine Tab ("Nhịp Sinh Học"):
 *  - Interactive 24h Smooth Circadian SVG Wave (Sleep + Meals + Energy Curve)
 *  - 4 Clean Horizontal Sub-Tabs (no column height mismatch or wall of forms):
 *      1. sleep_energy: Sleep schedule (auto-save) + Chronotype + 4-Period Energy Tuner
 *      2. meals: Daily meal blocks (auto-save inline + collapsible add form)
 *      3. habits: Weekly personal habits (quick chips + collapsible add/edit form)
 *      4. fixed_buffer: Weekly fixed commitments/.ics + Estimation Buffer & M7/P13 Adaptation
 */

import { api } from "./api.js";
import { state } from "./state.js";
import {
  CATEGORY_LABELS,
  WEEKDAYS_EN,
  WEEKDAYS_VI_SHORT,
  WINDOW_LABELS,
  computeBufferPreview,
  computeSleepHours,
  esc,
  getEnergyForHour,
  getSleepSegmentsForDay,
  humanizeWeekdaysVi,
  parseHHMMToMin,
} from "./utils.js";

const ICONS = {
  leaf: `<svg class="bio-ico" viewBox="0 0 24 24"><path d="M11 20A7 7 0 0 1 9.8 6.1C15.5 5 17 4.48 19 2c1 2 2 4.18 2 8 0 5.5-4.78 10-10 10Z"/><path d="M2 21c0-3 1.85-5.36 5.08-6C9.5 14.52 12 13 13 12"/></svg>`,
  calendar: `<svg class="bio-ico" viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/></svg>`,
  moon: `<svg class="bio-ico" viewBox="0 0 24 24"><path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/></svg>`,
  sun: `<svg class="bio-ico" viewBox="0 0 24 24"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/></svg>`,
  sunset: `<svg class="bio-ico" viewBox="0 0 24 24"><path d="M12 10V2M4.93 10.93l1.41 1.41M2 18h2M20 18h2M19.07 10.93l-1.41 1.41M22 22H2M16 18a4 4 0 0 0-8 0"/></svg>`,
  spark: `<svg class="bio-ico" viewBox="0 0 24 24"><path d="M13 2 3 14h9l-1 8 10-12h-9l1-8z"/></svg>`,
  utensils: `<svg class="bio-ico" viewBox="0 0 24 24"><path d="M3 2v7c0 1.1.9 2 2 2h4a2 2 0 0 0 2-2V2M7 2v20M21 15V2a5 5 0 0 0-5 5v6c0 1.1.9 2 2 2h3Zm0 0v7"/></svg>`,
  repeat: `<svg class="bio-ico" viewBox="0 0 24 24"><path d="m17 2 4 4-4 4"/><path d="M3 11v-1a4 4 0 0 1 4-4h14M7 22l-4-4 4-4"/><path d="M21 13v1a4 4 0 0 1-4 4H3"/></svg>`,
  sliders: `<svg class="bio-ico" viewBox="0 0 24 24"><line x1="4" y1="21" x2="4" y2="14"/><line x1="4" y1="10" x2="4" y2="3"/><line x1="12" y1="21" x2="12" y2="12"/><line x1="12" y1="8" x2="12" y2="3"/><line x1="20" y1="21" x2="20" y2="16"/><line x1="20" y1="12" x2="20" y2="3"/><line x1="2" y1="14" x2="6" y2="14"/><line x1="10" y1="8" x2="14" y2="8"/><line x1="18" y1="16" x2="22" y2="16"/></svg>`,
  plus: `<svg class="bio-ico" viewBox="0 0 24 24"><path d="M12 5v14M5 12h14"/></svg>`,
  trash: `<svg class="bio-ico" viewBox="0 0 24 24"><path d="M3 6h18M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>`,
  edit: `<svg class="bio-ico" viewBox="0 0 24 24"><path d="M12 20h9M16.5 3.5a2.12 2.12 0 1 1 3 3L7 19l-4 1 1-4Z"/></svg>`,
  upload: `<svg class="bio-ico" viewBox="0 0 24 24"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M17 8l-5-5-5 5M12 3v12"/></svg>`,
  rotate: `<svg class="bio-ico" viewBox="0 0 24 24"><path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/></svg>`,
};

const CHRONOTYPE_CARDS = [
  { key: "MORNING", label: "Buổi sáng", sub: "Tỉnh táo nhất 06:00 – 12:00", icon: ICONS.sun },
  { key: "AFTERNOON", label: "Buổi chiều", sub: "Tỉnh táo nhất 12:00 – 18:00", icon: ICONS.sunset },
  { key: "EVENING", label: "Buổi tối", sub: "Tỉnh táo nhất 18:00 – 24:00", icon: ICONS.moon },
  { key: "BALANCED", label: "Cân bằng", sub: "Ổn định suốt sáng, chiều, tối", icon: ICONS.spark },
];

const SLEEP_PRESETS = [
  { label: "22:30 – 06:00 (7.5h)", start: "22:30", end: "06:00" },
  { label: "23:30 – 06:30 (7h)", start: "23:30", end: "06:30" },
  { label: "00:30 – 07:00 (6.5h)", start: "00:30", end: "07:00" },
  { label: "23:00 – 07:00 (8h)", start: "23:00", end: "07:00" },
];

const HABIT_PRESETS = [
  { label: "Chạy bộ · 3×45p", name: "Chạy bộ / Thể dục", window: "AFTERNOON", freq: 3, dur: 45, load: 1 },
  { label: "Đọc sách · 4×30p", name: "Đọc sách", window: "EVENING", freq: 4, dur: 30, load: 1 },
  { label: "Ngoại ngữ · 5×30p", name: "Ôn ngoại ngữ", window: "MORNING", freq: 5, dur: 30, load: 2 },
  { label: "Thiền · 7×15p", name: "Thiền / Giãn cơ", window: "MORNING", freq: 7, dur: 15, load: 1 },
];

const PERIOD_DEFS = [
  { key: "morning_level", label: "Buổi sáng", hours: "06:00 – 12:00", sampleHour: 9 },
  { key: "afternoon_level", label: "Buổi chiều", hours: "12:00 – 18:00", sampleHour: 15 },
  { key: "evening_level", label: "Buổi tối", hours: "18:00 – 24:00", sampleHour: 20 },
  { key: "night_level", label: "Đêm khuya", hours: "00:00 – 06:00", sampleHour: 2 },
];

const WAVE_ZONES = [
  { key: "night_level", label: "Đêm", startMin: 0, endMin: 360, sampleHour: 2 },
  { key: "morning_level", label: "Sáng", startMin: 360, endMin: 720, sampleHour: 9 },
  { key: "afternoon_level", label: "Chiều", startMin: 720, endMin: 1080, sampleHour: 15 },
  { key: "evening_level", label: "Tối", startMin: 1080, endMin: 1440, sampleHour: 20 },
];

// Preserved across re-renders triggered by solver updates
let activeBioTab = "sleep_energy"; // sleep_energy | meals | habits | fixed_buffer
let showAddMealForm = false;
let showHabitForm = false;
let editingHabitId = null;
let showFixedForm = false;
let editingOtherFixedId = null;
let bioIcsPreview = null;
let adaptPreviewResult = null;
let adaptBusy = false;

function _repeatModeFromDays(dayOfWeek) {
  if (Array.isArray(dayOfWeek)) {
    const set = new Set(dayOfWeek.map((d) => String(d).toLowerCase()));
    if (set.has("all") || set.size === 7) return "ALL";
    if (
      set.size === 5 &&
      ["monday", "tuesday", "wednesday", "thursday", "friday"].every((d) => set.has(d))
    ) {
      return "WEEKDAYS";
    }
    if (set.size === 2 && set.has("saturday") && set.has("sunday")) {
      return "WEEKEND";
    }
    return "CUSTOM";
  }
  const s = String(dayOfWeek || "ALL").trim().toUpperCase();
  return s === "ALL" ? "ALL" : "CUSTOM";
}

function _daysFromRepeatMode(mode, fallbackDays = "ALL") {
  if (mode === "ALL") return "ALL";
  if (mode === "WEEKDAYS") return ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"];
  if (mode === "WEEKEND") return ["Saturday", "Sunday"];
  return fallbackDays;
}

function _formatDaysShortVi(dayOfWeek) {
  if (!Array.isArray(dayOfWeek)) {
    const s = String(dayOfWeek || "").trim();
    if (s.toUpperCase() === "ALL") return "Hằng ngày";
    return humanizeWeekdaysVi(s);
  }
  if (dayOfWeek.length === 7) return "Hằng ngày";
  return dayOfWeek
    .map((d) => {
      const idx = WEEKDAYS_EN.findIndex((w) => w.toLowerCase() === String(d).toLowerCase());
      return idx >= 0 ? WEEKDAYS_VI_SHORT[idx] : d;
    })
    .join(", ");
}

function _resolveBufferKey(commitments) {
  const mode = String(commitments?.buffer_mode || "HABIT").toUpperCase();
  const est = String(commitments?.estimate_habit || "").toUpperCase();
  if (mode === "COGNITIVE_LOAD") return "COGNITIVE_LOAD";
  if (est === "OFTEN") return "HABIT_OFTEN";
  if (est === "SOMETIMES") return "HABIT_SOMETIMES";
  return "HABIT_RARELY";
}

function _roundTo15(val, fallback = 30) {
  const n = Number(val);
  if (!Number.isFinite(n) || n <= 0) return fallback;
  return Math.max(15, Math.ceil(n / 15) * 15);
}

/**
 * Build a smooth 24-hour cubic-Bezier SVG energy curve with sleep overlays and meal markers.
 */
function _build24hWaveSvg(comm, sleep, mealEvents) {
  const W = 960;
  const H = 156;
  const left = 18;
  const right = 942;
  const top = 26;
  const bottom = 122;
  const plotW = right - left;
  const plotH = bottom - top;
  const minToX = (m) => +(left + (Math.max(0, Math.min(1440, m)) / 1440) * plotW).toFixed(1);
  const valToY = (v) => +(bottom - ((v - 0.15) / 3.05) * plotH).toFixed(1);

  const sleepSegs = getSleepSegmentsForDay(sleep);
  const isSleepMin = (m) => {
    const wrapped = ((m % 1440) + 1440) % 1440;
    return sleepSegs.some((seg) => wrapped >= seg.startMin && wrapped < seg.endMin);
  };

  // Sample 49 points (every 30m) and smooth twice for an organic curve
  let vals = Array.from({ length: 49 }, (_, i) => {
    const m = i * 30;
    if (isSleepMin(m)) return 0.28;
    const h = Math.floor((m % 1440) / 60);
    return getEnergyForHour(comm, h);
  });
  for (let pass = 0; pass < 2; pass++) {
    vals = vals.map((v, i) => {
      if (i === 0 || i === vals.length - 1) return v;
      return 0.25 * vals[i - 1] + 0.5 * v + 0.25 * vals[i + 1];
    });
  }

  const pts = vals.map((v, i) => [minToX(i * 30), valToY(v)]);
  let linePath = `M ${pts[0][0]} ${pts[0][1]}`;
  for (let i = 0; i < pts.length - 1; i++) {
    const [x0, y0] = pts[i];
    const [x1, y1] = pts[i + 1];
    const mx = +((x0 + x1) / 2).toFixed(1);
    linePath += ` C ${mx} ${y0}, ${mx} ${y1}, ${x1} ${y1}`;
  }
  const areaPath = `${linePath} L ${pts[pts.length - 1][0]} ${bottom} L ${pts[0][0]} ${bottom} Z`;

  const sleepBandsHtml = sleepSegs
    .map((seg) => {
      const x1 = minToX(seg.startMin);
      const x2 = minToX(seg.endMin);
      const w = Math.max(4, +(x2 - x1).toFixed(1));
      const showLbl = w >= 60;
      return `
        <rect class="bio-wave-sleep-band" x="${x1}" y="${top}" width="${w}" height="${plotH}" rx="6" />
        ${showLbl ? `<text class="bio-wave-sleep-label" x="${+(x1 + w / 2).toFixed(1)}" y="${top + 15}" text-anchor="middle">Ngủ</text>` : ""}`;
    })
    .join("");

  const zoneHitsHtml = WAVE_ZONES.map((z) => {
    const x1 = minToX(z.startMin);
    const x2 = minToX(z.endMin);
    const curLvl = getEnergyForHour(comm, z.sampleHour);
    return `
      <rect class="bio-wave-period-hit" x="${x1}" y="${top}" width="${+(x2 - x1).toFixed(1)}" height="${plotH}"
        data-wave-period="${z.key}" data-wave-cur="${curLvl}">
        <title>${esc(z.label)} (${Math.floor(z.startMin / 60)}:00–${Math.floor(z.endMin / 60)}:00): Mức ${curLvl}/3 — Bấm để đổi</title>
      </rect>
      <text class="bio-wave-zone-label" x="${+((x1 + x2) / 2).toFixed(1)}" y="14" text-anchor="middle">${esc(z.label)}</text>`;
  }).join("");

  const gridLinesHtml = [1, 2, 3]
    .map((lvl) => `<line class="bio-wave-gridline" x1="${left}" y1="${valToY(lvl)}" x2="${right}" y2="${valToY(lvl)}" />`)
    .join("");

  const ticksHtml = [0, 3, 6, 9, 12, 15, 18, 21, 24]
    .map((h) => {
      const x = minToX(h * 60);
      return `<text class="bio-wave-tick" x="${x}" y="${bottom + 18}" text-anchor="middle">${String(h).padStart(2, "0")}h</text>`;
    })
    .join("");

  const mealsHtml = mealEvents
    .map((ev) => {
      const s = parseHHMMToMin(ev.start_time);
      const e = parseHHMMToMin(ev.end_time);
      const mid = (s + e) / 2;
      const cx = minToX(mid);
      const idx = Math.min(48, Math.max(0, Math.round(mid / 30)));
      const cy = pts[idx][1];
      return `
        <g>
          <circle class="bio-wave-meal-dot" cx="${cx}" cy="${cy}" r="5">
            <title>${esc(ev.title)} (${esc(ev.start_time)}–${esc(ev.end_time)})</title>
          </circle>
          <text class="bio-wave-meal-tag" x="${cx}" y="${bottom - 5}" text-anchor="middle">${esc(ev.title)}</text>
        </g>`;
    })
    .join("");

  return `
    <svg class="bio-wave-svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="Biểu đồ nhịp sinh học 24 giờ">
      <defs>
        <linearGradient id="bioWaveGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="var(--p-accent)" stop-opacity="0.30" />
          <stop offset="100%" stop-color="var(--p-accent)" stop-opacity="0.03" />
        </linearGradient>
      </defs>
      ${gridLinesHtml}
      ${sleepBandsHtml}
      <path class="bio-wave-area" d="${areaPath}" fill="url(#bioWaveGrad)" />
      <path class="bio-wave-line" d="${linePath}" />
      ${zoneHitsHtml}
      <line class="bio-wave-axis" x1="${left}" y1="${bottom}" x2="${right}" y2="${bottom}" />
      ${mealsHtml}
      ${ticksHtml}
    </svg>`;
}

function _renderSleepAndEnergyTab(comm, sleep, sleepHours, focusKey, hasCustomCurve) {
  const selectedChrono = CHRONOTYPE_CARDS.find((c) => c.key === focusKey) || CHRONOTYPE_CARDS[3];
  return `
    <!-- Block A: Sleep -->
    <div class="bio-block">
      <div class="bio-block-head">
        <div>
          <h3>${ICONS.moon} Giấc ngủ hằng đêm</h3>
          <p>Khóa tự động tối thiểu 6 giờ ngủ liên tục mỗi đêm để bảo vệ sức khỏe.${state.developerMode ? ` <span class="bio-dev-note mono">(H2)</span>` : ""}</p>
        </div>
        <span id="bioSleepHoursBadge" class="badge ${sleepHours < 6 ? "badge-danger" : "badge-ok"} mono">${sleepHours} giờ / đêm</span>
      </div>

      <div class="bio-sleep-bar">
        <div class="bio-sleep-inputs">
          <label class="bio-sleep-field" for="inpBioSleepStart">
            <span>Đi ngủ</span>
            <input type="time" id="inpBioSleepStart" class="input mono" value="${esc(sleep.daily_start_time)}" />
          </label>
          <span style="color:var(--p-muted);">→</span>
          <label class="bio-sleep-field" for="inpBioSleepEnd">
            <span>Thức dậy</span>
            <input type="time" id="inpBioSleepEnd" class="input mono" value="${esc(sleep.daily_end_time)}" />
          </label>
        </div>
        <div class="pill-choices">
          ${SLEEP_PRESETS.map(
            (p) =>
              `<button type="button" class="pill-choice mono ${
                sleep.daily_start_time === p.start && sleep.daily_end_time === p.end ? "active" : ""
              }" data-bio-sleep-preset="${p.start}|${p.end}">${esc(p.label)}</button>`
          ).join("")}
        </div>
      </div>
    </div>

    <!-- Block B: Chronotype & Period Tuning -->
    <div class="bio-block">
      <div class="bio-block-head">
        <div>
          <h3>${ICONS.spark} Khung giờ tỉnh táo nhất</h3>
          <p>Các việc đòi hỏi tập trung cao sẽ được ưu tiên xếp vào khoảng thời gian bạn sung sức nhất.${state.developerMode ? ` <span class="bio-dev-note mono">(P3 · ${esc(selectedChrono.key)})</span>` : ""}</p>
        </div>
        ${
          hasCustomCurve
            ? `<button type="button" class="btn btn-sm btn-ghost" id="btnBioResetEnergyCurve">${ICONS.rotate} Đặt lại mặc định</button>`
            : ""
        }
      </div>

      <div class="bio-chrono-row">
        ${CHRONOTYPE_CARDS.map(
          (c) => `
          <button type="button" class="bio-choice-card ${focusKey === c.key && !hasCustomCurve ? "active" : ""}" data-bio-focus="${c.key}">
            <strong>${c.icon} ${esc(c.label)}</strong>
            <span>${esc(c.sub)}</span>
          </button>`
        ).join("")}
      </div>

      <div class="bio-period-grid">
        ${PERIOD_DEFS.map((pd) => {
          const curLvl = getEnergyForHour(comm, pd.sampleHour);
          return `
            <div class="bio-period-row">
              <div class="bio-period-label">
                <strong>${esc(pd.label)}</strong>
                <small class="mono">${esc(pd.hours)}</small>
              </div>
              <div class="bio-level-seg">
                ${[
                  [1, "Thấp"],
                  [2, "Vừa"],
                  [3, "Đỉnh"],
                ]
                  .map(
                    ([lvl, lbl]) =>
                      `<button type="button" class="bio-lvl-btn ${curLvl === lvl ? "active" : ""}" data-bio-period="${pd.key}" data-lvl="${lvl}">${lbl}</button>`
                  )
                  .join("")}
              </div>
            </div>`;
        }).join("")}
      </div>
    </div>`;
}

function _renderMealsTab(mealEvents) {
  return `
    <div class="bio-block">
      <div class="bio-block-head">
        <div>
          <h3>${ICONS.utensils} Khung giờ ăn uống hằng ngày</h3>
          <p>Giữ nguyên khung giờ ăn để lịch không xếp việc chen ngang bữa cơm của bạn.</p>
        </div>
        <div class="bio-head-actions">
          <button type="button" class="btn btn-sm btn-tonal" id="btnBioQuickMeals">${ICONS.plus} Tạo nhanh 3 bữa chuẩn</button>
          <button type="button" class="btn btn-sm btn-primary" id="btnBioToggleAddMeal">${showAddMealForm ? "Đóng mẫu" : `${ICONS.plus} Thêm khung khác`}</button>
        </div>
      </div>

      ${
        showAddMealForm
          ? `<form id="frmBioAddMeal" class="bio-drawer-form">
              <strong style="font-size:13px;">Thêm khung giờ ăn hoặc nghỉ trưa</strong>
              <div class="form-grid-2">
                <div class="field">
                  <label for="inpBioMealTitle">Tên khung giờ *</label>
                  <input type="text" id="inpBioMealTitle" class="input" required placeholder="VD: Bữa xế / Nghỉ trưa" />
                </div>
                <div class="field">
                  <label for="selBioMealRepeat">Tần suất</label>
                  <select id="selBioMealRepeat" class="select">
                    <option value="ALL">Hằng ngày</option>
                    <option value="WEEKDAYS">Thứ 2 – Thứ 6</option>
                    <option value="WEEKEND">Cuối tuần (T7 – CN)</option>
                  </select>
                </div>
              </div>
              <div class="form-grid-3" style="align-items:end;">
                <div class="field">
                  <label for="inpBioMealStart">Từ giờ</label>
                  <input type="time" id="inpBioMealStart" class="input mono" value="12:00" required />
                </div>
                <div class="field">
                  <label for="inpBioMealEnd">Đến giờ</label>
                  <input type="time" id="inpBioMealEnd" class="input mono" value="12:45" required />
                </div>
                <div style="display:flex;gap:8px;justify-content:flex-end;">
                  <button type="button" class="btn btn-sm btn-ghost" id="btnBioCancelAddMeal">Hủy</button>
                  <button type="submit" class="btn btn-sm btn-primary">Thêm</button>
                </div>
              </div>
            </form>`
          : ""
      }

      ${
        mealEvents.length
          ? `<div class="bio-flat-list">
              ${mealEvents
                .map((ev) => {
                  const repMode = _repeatModeFromDays(ev.day_of_week);
                  return `
                    <div class="bio-flat-row">
                      <div class="bio-flat-main">
                        <strong>${esc(ev.title)}</strong>
                        <span class="bio-flat-meta">${esc(_formatDaysShortVi(ev.day_of_week))}</span>
                      </div>
                      <div class="bio-flat-controls">
                        <input type="time" class="input mono" data-meal-start="${esc(ev.event_id)}" value="${esc(ev.start_time)}" aria-label="Bắt đầu ${esc(ev.title)}" />
                        <span style="color:var(--p-muted);">–</span>
                        <input type="time" class="input mono" data-meal-end="${esc(ev.event_id)}" value="${esc(ev.end_time)}" aria-label="Kết thúc ${esc(ev.title)}" />
                        <select class="select" data-meal-repeat="${esc(ev.event_id)}" aria-label="Lặp lại ${esc(ev.title)}">
                          <option value="ALL" ${repMode === "ALL" ? "selected" : ""}>Hằng ngày</option>
                          <option value="WEEKDAYS" ${repMode === "WEEKDAYS" ? "selected" : ""}>T2–T6</option>
                          <option value="WEEKEND" ${repMode === "WEEKEND" ? "selected" : ""}>T7–CN</option>
                          ${repMode === "CUSTOM" ? `<option value="CUSTOM" selected>Tùy chọn</option>` : ""}
                        </select>
                        <button type="button" class="btn btn-sm btn-ghost" data-del-meal="${esc(ev.event_id)}" title="Xóa khung giờ ăn">${ICONS.trash}</button>
                      </div>
                    </div>`;
                })
                .join("")}
            </div>`
          : `<div class="bio-empty-note">Chưa có khung giờ ăn nào. Nhấn <strong>Tạo nhanh 3 bữa chuẩn</strong> để thêm Sáng, Trưa, Tối trong 1 chạm.</div>`
      }
    </div>`;
}

function _renderHabitsTab(habits) {
  const editingHabit = editingHabitId ? habits.find((h) => h.habit_id === editingHabitId) : null;
  if (editingHabitId && !editingHabit) editingHabitId = null;

  return `
    <div class="bio-block">
      <div class="bio-block-head">
        <div>
          <h3>${ICONS.repeat} Thói quen lặp hằng tuần</h3>
          <p>Tự động rải đều các buổi thể dục, đọc sách, ngoại ngữ vào đúng buổi bạn muốn trong tuần.</p>
        </div>
        <button type="button" class="btn btn-sm btn-primary" id="btnBioToggleHabitForm">
          ${showHabitForm || editingHabit ? "Đóng mẫu" : `${ICONS.plus} Thêm thói quen`}
        </button>
      </div>

      <div class="bio-preset-strip">
        <span class="bio-preset-label">Gợi ý nhanh:</span>
        ${HABIT_PRESETS.map(
          (hp, idx) => `<button type="button" class="pill-choice" data-bio-habit-preset="${idx}">${esc(hp.label)}</button>`
        ).join("")}
      </div>

      ${
        showHabitForm || editingHabit
          ? `<form id="frmBioHabit" class="bio-drawer-form">
              <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
                <strong style="font-size:13px;">${editingHabit ? `Đang sửa: ${esc(editingHabit.name)}` : "Thêm thói quen mới"}</strong>
                <button type="button" class="btn btn-sm btn-ghost" id="btnBioCancelEditHabit">Đóng</button>
              </div>
              <div class="form-grid-2">
                <div class="field">
                  <label for="inpBioHabitName">Tên thói quen *</label>
                  <input type="text" id="inpBioHabitName" class="input" required placeholder="VD: Chạy bộ / Đọc sách" value="${esc(editingHabit?.name || "")}" />
                </div>
                <div class="field">
                  <label for="selBioHabitWindow">Buổi ưu tiên</label>
                  <select id="selBioHabitWindow" class="select">
                    ${["MORNING", "AFTERNOON", "EVENING", "ANYTIME"]
                      .map(
                        (w) =>
                          `<option value="${w}" ${(editingHabit?.preferred_window || "AFTERNOON") === w ? "selected" : ""}>${esc(
                            WINDOW_LABELS[w] || w
                          )}</option>`
                      )
                      .join("")}
                  </select>
                </div>
              </div>
              <div class="form-grid-3" style="align-items:end;">
                <div class="field">
                  <label for="inpBioHabitFreq">Số buổi / tuần</label>
                  <input type="number" id="inpBioHabitFreq" class="input mono" min="1" max="7" value="${Number(editingHabit?.frequency_per_week || 3)}" />
                </div>
                <div class="field">
                  <label for="inpBioHabitDur">Phút / buổi</label>
                  <input type="number" id="inpBioHabitDur" class="input mono" min="15" max="180" step="15" value="${Number(editingHabit?.duration_min || 30)}" />
                </div>
                <div class="field">
                  <label for="selBioHabitLoad">Mức tập trung</label>
                  <select id="selBioHabitLoad" class="select">
                    <option value="1" ${(editingHabit?.cognitive_load || 1) === 1 ? "selected" : ""}>Nhẹ nhàng</option>
                    <option value="2" ${(editingHabit?.cognitive_load || 1) === 2 ? "selected" : ""}>Mức vừa</option>
                  </select>
                </div>
              </div>
              <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
                <div class="pill-choices">
                  ${[15, 30, 45, 60]
                    .map((m) => `<button type="button" class="pill-choice mono" data-bio-habit-dur="${m}">${m}p</button>`)
                    .join("")}
                </div>
                <button type="submit" class="btn btn-sm btn-primary">${editingHabit ? "Lưu thay đổi" : "Thêm thói quen"}</button>
              </div>
            </form>`
          : ""
      }

      ${
        habits.length
          ? `<div class="bio-flat-list">
              ${habits
                .map(
                  (h) => `
                  <div class="bio-flat-row">
                    <div class="bio-flat-main">
                      <strong>${esc(h.name)}</strong>
                      <span class="bio-flat-meta">${esc(WINDOW_LABELS[h.preferred_window] || h.preferred_window)} · ${h.frequency_per_week} buổi/tuần · ${h.duration_min} phút/buổi</span>
                    </div>
                    <div class="bio-flat-controls">
                      <button type="button" class="btn btn-sm btn-ghost" data-edit-habit="${esc(h.habit_id)}" title="Chỉnh sửa">${ICONS.edit} Sửa</button>
                      <button type="button" class="btn btn-sm btn-ghost" data-del-habit="${esc(h.habit_id)}" title="Xóa">${ICONS.trash}</button>
                    </div>
                  </div>`
                )
                .join("")}
            </div>`
          : `<div class="bio-empty-note">Chưa có thói quen lặp nào. Bạn có thể chọn nhanh từ các gợi ý phía trên hoặc bấm <strong>Thêm thói quen</strong>.</div>`
      }
    </div>`;
}

function _renderFixedAndBufferTab(comm, otherFixedEvents) {
  const editingOther = editingOtherFixedId
    ? otherFixedEvents.find((ev) => ev.event_id === editingOtherFixedId)
    : null;
  if (editingOtherFixedId && !editingOther) editingOtherFixedId = null;

  const editingDaysSet = new Set(
    (Array.isArray(editingOther?.day_of_week)
      ? editingOther.day_of_week
      : editingOther?.day_of_week
        ? String(editingOther.day_of_week).toUpperCase() === "ALL"
          ? WEEKDAYS_EN
          : [editingOther.day_of_week]
        : ["Monday"]
    ).map((d) => String(d).toLowerCase())
  );

  const currentBufKey = _resolveBufferKey(comm);
  const bufPrevMed = computeBufferPreview(60, 2, comm);
  const bufPrevHeavy = computeBufferPreview(60, 3, comm);
  const cal = state.calibration;
  const calInner = cal?.calibration;

  return `
    <!-- Block A: Fixed Commitments -->
    <div class="bio-block">
      <div class="bio-block-head">
        <div>
          <h3>${ICONS.calendar} Lịch cố định trong tuần</h3>
          <p>Lớp học, ca làm thêm, sinh hoạt CLB hoặc nhập trực tiếp từ tệp thời khóa biểu <code>.ics</code>.</p>
        </div>
        <div class="bio-head-actions">
          <label class="btn btn-sm btn-tonal" style="cursor:pointer;">
            ${ICONS.upload} <span>Nhập .ics</span>
            <input type="file" id="inpBioIcsFile" accept=".ics,text/calendar" hidden />
          </label>
          <button type="button" class="btn btn-sm btn-primary" id="btnBioToggleFixedForm">
            ${showFixedForm || editingOther ? "Đóng mẫu" : `${ICONS.plus} Thêm lịch cố định`}
          </button>
        </div>
      </div>

      ${
        bioIcsPreview
          ? `<div class="bio-drawer-form">
              <strong style="font-size:13px;">Xem trước tệp .ics: ${bioIcsPreview.fixed_events.length} lịch cố định &amp; ${bioIcsPreview.tasks.length} bài tập</strong>
              <div style="max-height:110px;overflow-y:auto;font-size:12px;color:var(--p-ink-soft);">
                ${bioIcsPreview.fixed_events
                  .map((e) => `<div>• ${esc(e.title)} (${esc(_formatDaysShortVi(e.day_of_week))} ${esc(e.start_time)}–${esc(e.end_time)})</div>`)
                  .join("")}
                ${bioIcsPreview.tasks.map((t) => `<div>• [Hạn chót] ${esc(t.title)}</div>`).join("")}
              </div>
              <div style="display:flex;gap:8px;justify-content:flex-end;">
                <button type="button" class="btn btn-sm btn-ghost" id="btnBioDiscardIcs">Hủy</button>
                <button type="button" class="btn btn-sm btn-primary" id="btnBioApplyIcs">Nạp vào lịch</button>
              </div>
            </div>`
          : ""
      }

      ${
        showFixedForm || editingOther
          ? `<form id="frmBioOtherFixed" class="bio-drawer-form">
              <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
                <strong style="font-size:13px;">${editingOther ? `Đang sửa: ${esc(editingOther.title)}` : "Thêm lịch cố định mới"}</strong>
                <button type="button" class="btn btn-sm btn-ghost" id="btnBioCancelEditFixed">Đóng</button>
              </div>
              <div class="form-grid-2">
                <div class="field">
                  <label for="inpBioFixedTitle">Tên lịch cố định *</label>
                  <input type="text" id="inpBioFixedTitle" class="input" required placeholder="VD: Lớp CTDL, Làm thêm..." value="${esc(editingOther?.title || "")}" />
                </div>
                <div class="field">
                  <label for="selBioFixedCat">Phân loại</label>
                  <select id="selBioFixedCat" class="select">
                    <option value="ACADEMIC_CLASS" ${(editingOther?.category || "ACADEMIC_CLASS") === "ACADEMIC_CLASS" ? "selected" : ""}>Lớp học</option>
                    <option value="WORK" ${editingOther?.category === "WORK" ? "selected" : ""}>Làm thêm</option>
                    <option value="MEETING" ${editingOther?.category === "MEETING" ? "selected" : ""}>Họp / CLB</option>
                  </select>
                </div>
              </div>
              <div class="field">
                <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
                  <label>Ngày lặp trong tuần *</label>
                  <div style="display:flex;gap:6px;">
                    <button type="button" class="btn btn-sm btn-ghost" data-bio-days-quick="WEEKDAYS">T2–T6</button>
                    <button type="button" class="btn btn-sm btn-ghost" data-bio-days-quick="ALL">Cả tuần</button>
                  </div>
                </div>
                <div class="pill-choices">
                  ${WEEKDAYS_EN.map(
                    (en, i) => `
                    <label class="pill-choice" style="display:inline-flex;align-items:center;gap:5px;cursor:pointer;">
                      <input type="checkbox" name="chkBioFixedDay" value="${en}" ${
                        editingOther ? (editingDaysSet.has(en.toLowerCase()) ? "checked" : "") : i === 0 ? "checked" : ""
                      } />
                      <span>${WEEKDAYS_VI_SHORT[i]}</span>
                    </label>`
                  ).join("")}
                </div>
              </div>
              <div class="form-grid-3" style="align-items:end;">
                <div class="field">
                  <label for="inpBioFixedStart">Từ giờ</label>
                  <input type="time" id="inpBioFixedStart" class="input mono" value="${esc(editingOther?.start_time || "08:00")}" required />
                </div>
                <div class="field">
                  <label for="inpBioFixedEnd">Đến giờ</label>
                  <input type="time" id="inpBioFixedEnd" class="input mono" value="${esc(editingOther?.end_time || "10:30")}" required />
                </div>
                <button type="submit" class="btn btn-sm btn-primary">${editingOther ? "Lưu thay đổi" : "Thêm lịch"}</button>
              </div>
            </form>`
          : ""
      }

      ${
        otherFixedEvents.length
          ? `<div class="bio-flat-list">
              ${otherFixedEvents
                .map(
                  (ev) => `
                  <div class="bio-flat-row">
                    <div class="bio-flat-main">
                      <strong>${esc(ev.title)}</strong>
                      <span class="bio-flat-meta">${esc(CATEGORY_LABELS[ev.category] || ev.category)} · ${esc(_formatDaysShortVi(ev.day_of_week))} · ${esc(ev.start_time)}–${esc(ev.end_time)}</span>
                    </div>
                    <div class="bio-flat-controls">
                      <button type="button" class="btn btn-sm btn-ghost" data-edit-other-fixed="${esc(ev.event_id)}">${ICONS.edit} Sửa</button>
                      <button type="button" class="btn btn-sm btn-ghost" data-del-other-fixed="${esc(ev.event_id)}" title="Xóa">${ICONS.trash}</button>
                    </div>
                  </div>`
                )
                .join("")}
            </div>`
          : `<div class="bio-empty-note">Chưa có lớp học hay lịch cố định nào khác.</div>`
      }
    </div>

    <!-- Block B: Buffer & Adaptation -->
    <div class="bio-block">
      <div class="bio-block-head">
        <div>
          <h3>${ICONS.sliders} Dự phòng thời gian &amp; Tự thích nghi</h3>
          <p>Tự động cộng thêm khoảng đệm để tránh trễ hạn khi bạn làm lâu hơn dự kiến.${state.developerMode ? ` <span class="bio-dev-note mono">(P1 · M7 · P13)</span>` : ""}</p>
        </div>
      </div>

      <div class="bio-buffer-grid">
        ${[
          { key: "COGNITIVE_LOAD", title: "Tự động theo độ nặng", desc: "Việc vừa ×1.20 · Việc tập trung sâu ×1.35" },
          { key: "HABIT_SOMETIMES", title: "Thỉnh thoảng làm lố", desc: "Cộng thêm ~10–15% thời gian dự phòng" },
          { key: "HABIT_OFTEN", title: "Hay làm lâu hơn dự kiến", desc: "Cộng thêm ~25–30% để giữ an toàn" },
          { key: "HABIT_RARELY", title: "Giữ đúng giờ gốc", desc: "Không cộng thêm đệm (×1.00)" },
        ]
          .map(
            (opt) => `
            <button type="button" class="bio-choice-card ${currentBufKey === opt.key ? "active" : ""}" data-bio-buffer="${opt.key}">
              <strong>${esc(opt.title)}</strong>
              <span>${esc(opt.desc)}</span>
            </button>`
          )
          .join("")}
      </div>

      <div class="bio-adapt-strip">
        <div>
          <strong>Quy đổi ví dụ (việc 60 phút):</strong>
          <span class="mono" style="color:var(--p-muted);margin-left:6px;">Mức vừa → ${bufPrevMed.planned}p (×${bufPrevMed.mult}) · Tập trung sâu → ${bufPrevHeavy.planned}p (×${bufPrevHeavy.mult})</span>
        </div>
        <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;padding-top:8px;border-top:1px solid var(--p-line);">
          <span>
            ${
              calInner && calInner.ready_to_apply
                ? `Đã ghi nhận <strong class="mono">${calInner.sample_count}</strong> phiên hoàn thành · Tỷ lệ thực/ước: <strong class="mono">${calInner.mean_ratio ?? "—"}x</strong>`
                : `Dữ liệu hoàn thành thực tế: <strong class="mono">${cal?.sample_count || 0}/5</strong> phiên (đạt ≥ 5 phiên để đề xuất hệ số đệm riêng).`
            }
          </span>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            ${
              calInner?.ready_to_apply
                ? `<button type="button" class="btn btn-sm btn-primary" id="btnBioApplyCalibration">Áp dụng hệ số đề xuất</button>`
                : ""
            }
            <button type="button" class="btn btn-sm btn-tonal" id="btnBioPreviewAdapt" ${adaptBusy ? "disabled" : ""}>
              ${adaptBusy ? "Đang phân tích..." : "Phân tích thích nghi từ lịch sử"}
            </button>
          </div>
        </div>
        ${
          adaptPreviewResult
            ? `<div style="padding:10px 12px;border-radius:var(--r-sm);background:var(--p-card);border:1px solid var(--p-accent-border);display:flex;flex-direction:column;gap:8px;">
                <strong style="font-size:12.5px;color:var(--p-accent);">Gợi ý thích nghi từ dữ liệu thực tế:</strong>
                <div style="font-size:12px;color:var(--p-ink-soft);">
                  ${
                    adaptPreviewResult.preference_shifts?.length
                      ? adaptPreviewResult.preference_shifts.map((s) => `• ${esc(s.reason_vi || s.summary || JSON.stringify(s))}`).join("<br/>")
                      : "Nhịp sinh học và mức dự phòng hiện tại đang khớp tốt với lịch sử hoàn thành của bạn."
                  }
                </div>
                <div style="display:flex;gap:8px;justify-content:flex-end;">
                  <button type="button" class="btn btn-sm btn-ghost" id="btnBioDismissAdapt">Đóng</button>
                  <button type="button" class="btn btn-sm btn-primary" id="btnBioApplyAdapt">Áp dụng gợi ý</button>
                </div>
              </div>`
            : ""
        }
      </div>
    </div>`;
}

export function renderBiorhythmView(container, callbacks) {
  if (!container) return;

  const comm = state.commitments || {};
  const sleep = comm.sleep_schedule || { daily_start_time: "23:30", daily_end_time: "06:30", is_hard_lock: true };
  const sleepHours = computeSleepHours(sleep.daily_start_time, sleep.daily_end_time);
  const focusKey = String(comm.focus_preference || "BALANCED").toUpperCase();
  const hasCustomCurve = Boolean(comm.energy_profile);
  const fixedEvents = Array.isArray(comm.fixed_events) ? comm.fixed_events : [];
  const mealEvents = fixedEvents.filter((e) => String(e.category || "").toUpperCase() === "MEAL");
  const otherFixedEvents = fixedEvents.filter((e) => String(e.category || "").toUpperCase() !== "MEAL");
  const habits = Array.isArray(comm.personal_habits) ? comm.personal_habits : [];
  const totalHabitSessions = habits.reduce((acc, h) => acc + Number(h.frequency_per_week || 0), 0);
  const selectedChrono = CHRONOTYPE_CARDS.find((c) => c.key === focusKey) || CHRONOTYPE_CARDS[3];

  const subTabs = [
    { key: "sleep_energy", label: "Ngủ & Năng lượng", icon: ICONS.moon, count: `${sleepHours}h` },
    { key: "meals", label: "Giờ ăn", icon: ICONS.utensils, count: mealEvents.length },
    { key: "habits", label: "Thói quen", icon: ICONS.repeat, count: habits.length },
    { key: "fixed_buffer", label: "Lịch cố định", icon: ICONS.calendar, count: otherFixedEvents.length },
  ];

  let tabBodyHtml = "";
  if (activeBioTab === "sleep_energy") {
    tabBodyHtml = _renderSleepAndEnergyTab(comm, sleep, sleepHours, focusKey, hasCustomCurve);
  } else if (activeBioTab === "meals") {
    tabBodyHtml = _renderMealsTab(mealEvents);
  } else if (activeBioTab === "habits") {
    tabBodyHtml = _renderHabitsTab(habits);
  } else {
    tabBodyHtml = _renderFixedAndBufferTab(comm, otherFixedEvents);
  }

  container.innerHTML = `
    <div class="bio-page">
      <header class="bio-topbar">
        <div class="bio-topbar-title">
          <h2>${ICONS.leaf} Nhịp Sinh Học &amp; Thói Quen</h2>
          <p>Mọi thay đổi tự động lưu và cập nhật lại lịch tuần theo thể trạng của bạn.</p>
        </div>
        <button type="button" class="btn btn-primary" id="btnBioJumpCalendar">${ICONS.calendar} Xem lịch tuần</button>
      </header>

      <section class="bio-wave-card">
        <div class="bio-wave-head">
          <strong>Đường cong năng lượng 24 giờ</strong>
          <span class="bio-wave-hint">Bấm trực tiếp vào các vùng Sáng / Chiều / Tối / Đêm trên biểu đồ để đổi nhanh mức tỉnh táo</span>
        </div>
        ${_build24hWaveSvg(comm, sleep, mealEvents)}
        <div class="bio-wave-footer">
          <div class="bio-wave-stats">
            <span class="bio-wave-stat">${ICONS.moon} ${esc(sleep.daily_start_time)}–${esc(sleep.daily_end_time)} (${sleepHours}h)</span>
            <span class="bio-wave-stat">${ICONS.spark} ${esc(selectedChrono.label)}${hasCustomCurve ? " (Tùy chỉnh)" : ""}</span>
            <span class="bio-wave-stat">${ICONS.utensils} ${mealEvents.length} bữa ăn</span>
            <span class="bio-wave-stat">${ICONS.repeat} ${totalHabitSessions} buổi thói quen/tuần</span>
          </div>
          <div class="bio-wave-legend">
            <span><span class="bio-legend-dot" style="background:var(--st-info);"></span>Giờ ngủ</span>
            <span><span class="bio-legend-dot" style="background:var(--st-warn);"></span>Bữa ăn</span>
            <span><span class="bio-legend-dot" style="background:var(--p-accent);"></span>Mức tỉnh táo</span>
          </div>
        </div>
      </section>

      <nav class="bio-subtabs" role="tablist" aria-label="Phân mục nhịp sinh học">
        ${subTabs
          .map(
            (t) => `
            <button type="button" class="bio-subtab ${activeBioTab === t.key ? "active" : ""}" role="tab" aria-selected="${
              activeBioTab === t.key
            }" data-bio-subtab="${t.key}">
              ${t.icon}
              <span>${esc(t.label)}</span>
              <span class="bio-subtab-count">${esc(t.count)}</span>
            </button>`
          )
          .join("")}
      </nav>

      <section class="bio-panel-card" role="tabpanel">
        ${tabBodyHtml}
      </section>
    </div>
  `;

  // Navigation & sub-tabs
  container.querySelector("#btnBioJumpCalendar")?.addEventListener("click", () => {
    callbacks.onOpenCalendarView?.();
  });
  container.querySelectorAll("[data-bio-subtab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      activeBioTab = btn.getAttribute("data-bio-subtab") || "sleep_energy";
      renderBiorhythmView(container, callbacks);
    });
  });

  // Interactive SVG wave click (cycles 1 -> 2 -> 3 -> 1)
  container.querySelectorAll("[data-wave-period]").forEach((rect) => {
    rect.addEventListener("click", () => {
      const fieldKey = rect.getAttribute("data-wave-period");
      const cur = Number(rect.getAttribute("data-wave-cur") || 2);
      const nextLvl = cur === 3 ? 1 : cur + 1;
      const nextEp = {
        focus_preference: focusKey,
        morning_level: getEnergyForHour(comm, 9),
        afternoon_level: getEnergyForHour(comm, 15),
        evening_level: getEnergyForHour(comm, 20),
        night_level: getEnergyForHour(comm, 2),
        hourly_levels: null,
      };
      nextEp[fieldKey] = nextLvl;
      callbacks.onMutateCommitments?.(
        () => {
          state.commitments.energy_profile = nextEp;
        },
        "điều chỉnh sóng năng lượng",
        `Đã chuyển mức tỉnh táo sang ${nextLvl === 3 ? "Đỉnh" : nextLvl === 2 ? "Vừa" : "Thấp"}.`
      );
    });
  });

  // Sub-tab 1: Sleep & Energy
  const applySleepUpdate = (s, e, resetOnFail = false) => {
    const hrs = computeSleepHours(s, e);
    if (hrs < 6) {
      callbacks.onToast?.("Giờ ngủ phải tối thiểu 6 tiếng (360 phút) mỗi đêm để bảo vệ sức khỏe.", "danger");
      if (resetOnFail) renderBiorhythmView(container, callbacks);
      return;
    }
    if (hrs > 14) {
      callbacks.onToast?.("Thời lượng ngủ vượt quá 14 tiếng/ngày, vui lòng kiểm tra lại.", "warn");
      if (resetOnFail) renderBiorhythmView(container, callbacks);
      return;
    }
    callbacks.onMutateCommitments?.(
      () => {
        state.commitments.sleep_schedule = { daily_start_time: s, daily_end_time: e, is_hard_lock: true };
      },
      "đổi giờ ngủ",
      `Đã cập nhật giờ ngủ ${s} – ${e} (${hrs}h/đêm).`
    );
  };

  const sleepStartEl = container.querySelector("#inpBioSleepStart");
  const sleepEndEl = container.querySelector("#inpBioSleepEnd");
  const onSleepChange = () => {
    if (!sleepStartEl || !sleepEndEl) return;
    applySleepUpdate(sleepStartEl.value || "23:30", sleepEndEl.value || "06:30", true);
  };
  sleepStartEl?.addEventListener("change", onSleepChange);
  sleepEndEl?.addEventListener("change", onSleepChange);

  container.querySelectorAll("[data-bio-sleep-preset]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const [s, e] = String(btn.getAttribute("data-bio-sleep-preset") || "").split("|");
      if (s && e) applySleepUpdate(s, e, false);
    });
  });

  container.querySelectorAll("[data-bio-focus]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const nextFocus = btn.getAttribute("data-bio-focus");
      const lbl = CHRONOTYPE_CARDS.find((c) => c.key === nextFocus)?.label || nextFocus;
      callbacks.onMutateCommitments?.(
        () => {
          state.commitments.focus_preference = nextFocus;
          state.commitments.energy_profile = null;
        },
        "đổi nhịp tỉnh táo",
        `Đã đặt khung giờ tỉnh táo nhất sang ${lbl}.`
      );
    });
  });

  container.querySelector("#btnBioResetEnergyCurve")?.addEventListener("click", () => {
    callbacks.onMutateCommitments?.(
      () => {
        state.commitments.energy_profile = null;
      },
      "đặt lại đường cong năng lượng",
      "Đã đưa đường cong năng lượng về mặc định."
    );
  });

  container.querySelectorAll("[data-bio-period]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const fieldKey = btn.getAttribute("data-bio-period");
      const lvl = Number(btn.getAttribute("data-lvl") || 2);
      const nextEp = {
        focus_preference: focusKey,
        morning_level: getEnergyForHour(comm, 9),
        afternoon_level: getEnergyForHour(comm, 15),
        evening_level: getEnergyForHour(comm, 20),
        night_level: getEnergyForHour(comm, 2),
        hourly_levels: null,
      };
      nextEp[fieldKey] = lvl;
      callbacks.onMutateCommitments?.(
        () => {
          state.commitments.energy_profile = nextEp;
        },
        "tinh chỉnh mức năng lượng",
        "Đã cập nhật mức tỉnh táo và sắp xếp lại lịch."
      );
    });
  });

  // Sub-tab 2: Meals (auto-save inline + collapsible drawer)
  container.querySelector("#btnBioToggleAddMeal")?.addEventListener("click", () => {
    showAddMealForm = !showAddMealForm;
    renderBiorhythmView(container, callbacks);
  });
  container.querySelector("#btnBioCancelAddMeal")?.addEventListener("click", () => {
    showAddMealForm = false;
    renderBiorhythmView(container, callbacks);
  });

  container.querySelector("#btnBioQuickMeals")?.addEventListener("click", () => {
    const existing = state.commitments.fixed_events || [];
    const defaults = [
      { event_id: "MEAL_BREAKFAST", title: "Bữa sáng", day_of_week: "ALL", start_time: "07:15", end_time: "07:45", category: "MEAL" },
      { event_id: "MEAL_LUNCH", title: "Bữa trưa", day_of_week: "ALL", start_time: "12:00", end_time: "12:45", category: "MEAL" },
      { event_id: "MEAL_DINNER", title: "Bữa tối", day_of_week: "ALL", start_time: "18:30", end_time: "19:15", category: "MEAL" },
    ];
    const toAdd = defaults.filter(
      (m) =>
        !existing.some(
          (e) =>
            e.event_id === m.event_id ||
            (String(e.category || "").toUpperCase() === "MEAL" &&
              String(e.title || "").trim().toLowerCase() === m.title.toLowerCase())
        )
    );
    if (!toAdd.length) {
      callbacks.onToast?.("3 bữa ăn chuẩn (Sáng / Trưa / Tối) đã có sẵn.", "info");
      return;
    }
    callbacks.onMutateCommitments?.(
      () => {
        state.commitments.fixed_events = [...existing, ...toAdd];
      },
      "tạo nhanh 3 bữa ăn",
      `Đã thêm ${toAdd.length} khung bữa ăn chuẩn hằng ngày.`
    );
  });

  const saveMealInline = (id) => {
    const st = container.querySelector(`[data-meal-start="${id}"]`)?.value || "12:00";
    const en = container.querySelector(`[data-meal-end="${id}"]`)?.value || "12:45";
    const rep = container.querySelector(`[data-meal-repeat="${id}"]`)?.value || "ALL";
    if (parseHHMMToMin(en) <= parseHHMMToMin(st)) {
      callbacks.onToast?.("Giờ kết thúc bữa ăn phải sau giờ bắt đầu.", "warn");
      renderBiorhythmView(container, callbacks);
      return;
    }
    callbacks.onMutateCommitments?.(
      () => {
        state.commitments.fixed_events = (state.commitments.fixed_events || []).map((ev) =>
          ev.event_id === id
            ? { ...ev, start_time: st, end_time: en, day_of_week: _daysFromRepeatMode(rep, ev.day_of_week) }
            : ev
        );
      },
      "cập nhật giờ ăn",
      "Đã tự động lưu khung giờ ăn."
    );
  };

  container.querySelectorAll("[data-meal-start], [data-meal-end], [data-meal-repeat]").forEach((el) => {
    el.addEventListener("change", () => {
      const id =
        el.getAttribute("data-meal-start") ||
        el.getAttribute("data-meal-end") ||
        el.getAttribute("data-meal-repeat");
      if (id) saveMealInline(id);
    });
  });

  container.querySelectorAll("[data-del-meal]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = btn.getAttribute("data-del-meal");
      callbacks.onMutateCommitments?.(
        () => {
          state.commitments.fixed_events = (state.commitments.fixed_events || []).filter((e) => e.event_id !== id);
        },
        "xóa giờ ăn",
        "Đã xóa khung giờ ăn."
      );
    });
  });

  container.querySelector("#frmBioAddMeal")?.addEventListener("submit", (ev) => {
    ev.preventDefault();
    const title = container.querySelector("#inpBioMealTitle")?.value.trim();
    const st = container.querySelector("#inpBioMealStart")?.value;
    const en = container.querySelector("#inpBioMealEnd")?.value;
    const rep = container.querySelector("#selBioMealRepeat")?.value || "ALL";
    if (!title || parseHHMMToMin(en) <= parseHHMMToMin(st)) {
      callbacks.onToast?.("Vui lòng nhập tên khung giờ và đảm bảo giờ kết thúc sau giờ bắt đầu.", "warn");
      return;
    }
    showAddMealForm = false;
    callbacks.onMutateCommitments?.(
      () => {
        state.commitments.fixed_events = [
          ...(state.commitments.fixed_events || []),
          {
            event_id: `MEAL_${Date.now().toString().slice(-5)}`,
            title,
            day_of_week: _daysFromRepeatMode(rep, "ALL"),
            start_time: st,
            end_time: en,
            category: "MEAL",
          },
        ];
      },
      "thêm khung giờ ăn",
      `Đã thêm "${title}" (${st}–${en}).`
    );
  });

  // Sub-tab 3: Habits
  container.querySelector("#btnBioToggleHabitForm")?.addEventListener("click", () => {
    if (editingHabitId || showHabitForm) {
      editingHabitId = null;
      showHabitForm = false;
    } else {
      showHabitForm = true;
    }
    renderBiorhythmView(container, callbacks);
  });
  container.querySelector("#btnBioCancelEditHabit")?.addEventListener("click", () => {
    editingHabitId = null;
    showHabitForm = false;
    renderBiorhythmView(container, callbacks);
  });

  container.querySelectorAll("[data-bio-habit-preset]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const p = HABIT_PRESETS[Number(btn.getAttribute("data-bio-habit-preset"))];
      if (!p) return;
      const existing = state.commitments.personal_habits || [];
      if (existing.some((h) => String(h.name || "").trim().toLowerCase() === p.name.toLowerCase())) {
        callbacks.onToast?.(`Thói quen "${p.name}" đã có trong danh sách.`, "info");
        return;
      }
      callbacks.onMutateCommitments?.(
        () => {
          state.commitments.personal_habits = [
            ...existing,
            {
              habit_id: `HABIT_${Date.now().toString().slice(-5)}`,
              name: p.name,
              preferred_window: p.window,
              frequency_per_week: p.freq,
              duration_min: p.dur,
              category: "HABIT",
              cognitive_load: p.load,
            },
          ];
        },
        "thêm thói quen mẫu",
        `Đã thêm thói quen "${p.name}" (${p.freq} buổi/tuần).`
      );
    });
  });

  container.querySelectorAll("[data-bio-habit-dur]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const inp = container.querySelector("#inpBioHabitDur");
      if (inp) inp.value = btn.getAttribute("data-bio-habit-dur") || "30";
    });
  });

  container.querySelector("#frmBioHabit")?.addEventListener("submit", (ev) => {
    ev.preventDefault();
    const name = container.querySelector("#inpBioHabitName")?.value.trim();
    if (!name) {
      callbacks.onToast?.("Vui lòng nhập tên thói quen.", "warn");
      return;
    }
    const win = container.querySelector("#selBioHabitWindow")?.value || "AFTERNOON";
    const freq = Math.max(1, Math.min(7, Number(container.querySelector("#inpBioHabitFreq")?.value) || 3));
    const dur = _roundTo15(container.querySelector("#inpBioHabitDur")?.value, 30);
    const load = Number(container.querySelector("#selBioHabitLoad")?.value) || 1;
    const isEdit = Boolean(editingHabitId);
    const targetId = editingHabitId || `HABIT_${Date.now().toString().slice(-5)}`;
    editingHabitId = null;
    showHabitForm = false;

    callbacks.onMutateCommitments?.(
      () => {
        const list = [...(state.commitments.personal_habits || [])];
        const nextItem = {
          habit_id: targetId,
          name,
          preferred_window: win,
          frequency_per_week: freq,
          duration_min: dur,
          category: "HABIT",
          cognitive_load: load,
        };
        const idx = isEdit ? list.findIndex((h) => h.habit_id === targetId) : -1;
        if (idx >= 0) list[idx] = nextItem;
        else list.push(nextItem);
        state.commitments.personal_habits = list;
      },
      isEdit ? "sửa thói quen" : "thêm thói quen",
      isEdit ? `Đã cập nhật thói quen "${name}".` : `Đã thêm thói quen "${name}".`
    );
  });

  container.querySelectorAll("[data-edit-habit]").forEach((btn) => {
    btn.addEventListener("click", () => {
      editingHabitId = btn.getAttribute("data-edit-habit");
      showHabitForm = true;
      renderBiorhythmView(container, callbacks);
    });
  });

  container.querySelectorAll("[data-del-habit]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = btn.getAttribute("data-del-habit");
      if (editingHabitId === id) editingHabitId = null;
      callbacks.onMutateCommitments?.(
        () => {
          state.commitments.personal_habits = (state.commitments.personal_habits || []).filter((h) => h.habit_id !== id);
        },
        "xóa thói quen",
        "Đã xóa thói quen khỏi lịch tuần."
      );
    });
  });

  // Sub-tab 4: Fixed commitments & Buffer
  container.querySelector("#btnBioToggleFixedForm")?.addEventListener("click", () => {
    if (editingOtherFixedId || showFixedForm) {
      editingOtherFixedId = null;
      showFixedForm = false;
    } else {
      showFixedForm = true;
    }
    renderBiorhythmView(container, callbacks);
  });
  container.querySelector("#btnBioCancelEditFixed")?.addEventListener("click", () => {
    editingOtherFixedId = null;
    showFixedForm = false;
    renderBiorhythmView(container, callbacks);
  });

  container.querySelectorAll("[data-bio-days-quick]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const mode = btn.getAttribute("data-bio-days-quick");
      const targetDays = mode === "ALL" ? new Set(WEEKDAYS_EN) : new Set(WEEKDAYS_EN.slice(0, 5));
      container.querySelectorAll('input[name="chkBioFixedDay"]').forEach((chk) => {
        chk.checked = targetDays.has(chk.value);
      });
    });
  });

  container.querySelector("#frmBioOtherFixed")?.addEventListener("submit", (ev) => {
    ev.preventDefault();
    const title = container.querySelector("#inpBioFixedTitle")?.value.trim();
    const category = container.querySelector("#selBioFixedCat")?.value || "ACADEMIC_CLASS";
    const days = Array.from(container.querySelectorAll('input[name="chkBioFixedDay"]:checked')).map((c) => c.value);
    const start_time = container.querySelector("#inpBioFixedStart")?.value;
    const end_time = container.querySelector("#inpBioFixedEnd")?.value;
    if (!title || days.length === 0 || parseHHMMToMin(end_time) <= parseHHMMToMin(start_time)) {
      callbacks.onToast?.("Vui lòng nhập tên, chọn ít nhất 1 thứ và đảm bảo giờ kết thúc sau giờ bắt đầu.", "warn");
      return;
    }
    const isEdit = Boolean(editingOtherFixedId);
    const targetId = editingOtherFixedId || `FE_${Date.now().toString().slice(-5)}`;
    editingOtherFixedId = null;
    showFixedForm = false;

    callbacks.onMutateCommitments?.(
      () => {
        const list = [...(state.commitments.fixed_events || [])];
        const nextEv = {
          event_id: targetId,
          title,
          day_of_week: days.length === 7 ? "ALL" : days.length === 1 ? days[0] : days,
          start_time,
          end_time,
          category,
        };
        const idx = isEdit ? list.findIndex((e) => e.event_id === targetId) : -1;
        if (idx >= 0) list[idx] = nextEv;
        else list.push(nextEv);
        state.commitments.fixed_events = list;
      },
      isEdit ? "sửa lịch cố định" : "thêm lịch cố định",
      isEdit ? `Đã cập nhật "${title}".` : `Đã thêm lịch cố định "${title}".`
    );
  });

  container.querySelectorAll("[data-edit-other-fixed]").forEach((btn) => {
    btn.addEventListener("click", () => {
      editingOtherFixedId = btn.getAttribute("data-edit-other-fixed");
      showFixedForm = true;
      renderBiorhythmView(container, callbacks);
    });
  });

  container.querySelectorAll("[data-del-other-fixed]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = btn.getAttribute("data-del-other-fixed");
      if (editingOtherFixedId === id) editingOtherFixedId = null;
      callbacks.onMutateCommitments?.(
        () => {
          state.commitments.fixed_events = (state.commitments.fixed_events || []).filter((e) => e.event_id !== id);
        },
        "xóa lịch cố định",
        "Đã xóa lịch cố định."
      );
    });
  });

  container.querySelector("#inpBioIcsFile")?.addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const text = await file.text();
      bioIcsPreview = await api.importIcs(text);
      renderBiorhythmView(container, callbacks);
    } catch (err) {
      callbacks.onToast?.(`Lỗi đọc tệp .ics: ${err.message}`, "danger");
    }
    e.target.value = "";
  });

  container.querySelector("#btnBioApplyIcs")?.addEventListener("click", () => {
    if (!bioIcsPreview) return;
    const preview = bioIcsPreview;
    bioIcsPreview = null;
    callbacks.onMutateCommitments?.(
      () => {
        state.commitments.fixed_events = [...(state.commitments.fixed_events || []), ...(preview.fixed_events || [])];
        state.tasks = [...(state.tasks || []), ...(preview.tasks || [])];
      },
      "nhập lịch từ tệp .ics",
      `Đã nạp ${preview.fixed_events?.length || 0} lịch cố định & ${preview.tasks?.length || 0} deadline từ .ics.`
    );
  });

  container.querySelector("#btnBioDiscardIcs")?.addEventListener("click", () => {
    bioIcsPreview = null;
    renderBiorhythmView(container, callbacks);
  });

  container.querySelectorAll("[data-bio-buffer]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const key = btn.getAttribute("data-bio-buffer");
      callbacks.onMutateCommitments?.(
        () => {
          if (key === "COGNITIVE_LOAD") {
            state.commitments.buffer_mode = "COGNITIVE_LOAD";
          } else if (key === "HABIT_OFTEN") {
            state.commitments.buffer_mode = "HABIT";
            state.commitments.estimate_habit = "OFTEN";
          } else if (key === "HABIT_SOMETIMES") {
            state.commitments.buffer_mode = "HABIT";
            state.commitments.estimate_habit = "SOMETIMES";
          } else {
            state.commitments.buffer_mode = "HABIT";
            state.commitments.estimate_habit = "RARELY";
          }
        },
        "đổi chiến lược đệm giờ",
        "Đã cập nhật thói quen dự phòng thời gian."
      );
    });
  });

  container.querySelector("#btnBioApplyCalibration")?.addEventListener("click", () => {
    callbacks.onApplyCalibrationAlpha?.();
  });

  container.querySelector("#btnBioPreviewAdapt")?.addEventListener("click", async () => {
    if (adaptBusy) return;
    adaptBusy = true;
    renderBiorhythmView(container, callbacks);
    try {
      adaptPreviewResult = await api.adaptNextWeek({
        workspace_id: state.workspaceId,
        commitments: state.commitments,
        next_week_tasks: state.tasks,
        apply: false,
      });
    } catch (err) {
      callbacks.onToast?.(`Không phân tích được lịch sử hoàn thành: ${err.message}`, "danger");
    } finally {
      adaptBusy = false;
      renderBiorhythmView(container, callbacks);
    }
  });

  container.querySelector("#btnBioApplyAdapt")?.addEventListener("click", () => {
    if (!adaptPreviewResult?.adapted_commitments) return;
    const nextComm = adaptPreviewResult.adapted_commitments;
    const nextTasks = adaptPreviewResult.adapted_tasks;
    adaptPreviewResult = null;
    callbacks.onMutateCommitments?.(
      () => {
        state.commitments = nextComm;
        if (Array.isArray(nextTasks)) state.tasks = nextTasks;
      },
      "áp dụng gợi ý thích nghi",
      "Đã áp dụng gợi ý thích nghi từ lịch sử thực tế."
    );
  });

  container.querySelector("#btnBioDismissAdapt")?.addEventListener("click", () => {
    adaptPreviewResult = null;
    renderBiorhythmView(container, callbacks);
  });
}
