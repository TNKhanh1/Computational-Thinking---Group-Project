/**
 * M5_more01 Interactive UI Module:
 *   1. Always-visible Top Daily Completion Progress Bar (`renderDailyProgressBar`, Q6).
 *   2. Floating Option Preview Tab Modal (`openOptionPreviewModal`, Q1: theme-muted old cells + vivid new cells).
 *   3. 1-3 Option Regeneration (`regenerateProposalOptions`: 0 extra LLM calls).
 *   4. Manual 2/3 + 1/3 Split Workbench (`openManualWorkbenchModal`, Q2-Q4):
 *      - Left 2/3 Compact Calendar: drag-drop placement (15m snap), right-click Highlight Lock toggle,
 *        1.5s red border flash on fixed/highlighted collision, solver relocation of unhighlighted blocks.
 *      - Right 1/3 Tray + Tool Mini-Chat: drag to/from Left Calendar, multi-select Merge with new Title,
 *        right-click Context Menu (Split, Set Duration in 15m steps, Merge, Delete), and direct action Mini-Chat.
 */

import { api } from "./api.js";
import { computeDayOverlapLanes, computePointerQuarterSlot } from "./calendar-layout-and-snap.js";
import { findChatMessageById, state } from "./state.js";
import {
  WEEKDAYS_EN,
  WEEKDAYS_VI_SHORT,
  addDays,
  esc,
  expandFixedEventsForDay,
  fmtDDMM,
  fmtISODate,
  getSleepSegmentsForDay,
  getWakeBufferSegmentsForDay,
  minToHHMM,
  parseHHMMToMin,
  parseWeekStartDate,
  resolveNowSlot,
  slotToDayIndex,
  slotToMinuteInDay,
} from "./utils.js";

const WB_HOUR_HEIGHT = 44; // px per hour in compact preview & workbench grids

function snap15(val, minVal = 15) {
  const n = Number(val);
  if (!Number.isFinite(n)) return minVal;
  return Math.max(minVal, Math.round(n / 15) * 15);
}

// ============================================================================
// 1. ALWAYS-VISIBLE TOP DAILY COMPLETION PROGRESS BAR (Q6 — By Session Count)
// ============================================================================

export function renderDailyProgressBar() {
  const strip = document.getElementById("dailyProgressStrip");
  if (!strip) return;

  const horizonDays = Math.max(7, Math.min(14, Number(state.commitments?.horizon_days) || 7));
  const wsDate = parseWeekStartDate(state.commitments?.planning_week_start);
  const nowSlot = resolveNowSlot(state.commitments);
  const todayDayIdx = Math.min(horizonDays - 1, Math.max(0, slotToDayIndex(nowSlot)));
  const todayDateObj = addDays(wsDate, todayDayIdx);
  const todayIso = fmtISODate(todayDateObj);
  const todayWeekdayEn = WEEKDAYS_EN[todayDayIdx % 7];

  const blocks = state.currentSchedule?.blocks || [];
  const todayLiveBlocks = blocks.filter((b) => slotToDayIndex(b.start_slot) === todayDayIdx);
  const liveIds = new Set(todayLiveBlocks.map((b) => b.block_id));
  const todayPastUnconf = (state.unconfirmedPastBlocks || []).filter(
    (ub) => slotToDayIndex(ub.start_slot) === todayDayIdx && !liveIds.has(ub.block_id)
  );
  const remainingToday =
    todayLiveBlocks.filter((b) => !state.completedBlocks?.[b.block_id]).length + todayPastUnconf.length;

  // Count sessions completed for today (scheduled on today's date/day)
  const doneInlineToday = todayLiveBlocks.filter((b) => Boolean(state.completedBlocks?.[b.block_id])).length;

  const historyToday = (state.completedHistory || []).filter((entry) => {
    if (!entry) return false;
    if (entry.scheduled_date_ymd) {
      return entry.scheduled_date_ymd === todayIso;
    }
    if (entry.day && String(entry.day) === todayWeekdayEn) {
      return true;
    }
    const completedYmd = String(entry.completed_at || "").slice(0, 10);
    return !entry.day && completedYmd === todayIso;
  }).length;

  const completedToday = doneInlineToday + historyToday;
  const totalToday = completedToday + remainingToday;
  const pct = totalToday > 0 ? Math.min(100, Math.round((completedToday / totalToday) * 100)) : 0;

  const activeTasksCount = (state.tasks || []).length;
  const totalFinishedCount = (state.completedHistory || []).length;
  const activeTaskIds = new Set((state.tasks || []).map((t) => String(t.task_id || "")));
  const uniquePastCount = new Set(
    (state.unconfirmedPastBlocks || [])
      .map((b) => String(b.task_id || b.block_id || ""))
      .filter((id) => id && !activeTaskIds.has(id))
  ).size;
  const totalUnfinishedCount = activeTasksCount + uniquePastCount;

  const statusLabel =
    totalToday > 0
      ? remainingToday === 0
        ? `🎉 Hôm nay (${fmtDDMM(todayDateObj)}): Đã hoàn thành hết ${completedToday}/${totalToday} công việc!`
        : `Hôm nay (${fmtDDMM(todayDateObj)}): Đã xong ${completedToday}/${totalToday} công việc`
      : activeTasksCount > 0
        ? `Hôm nay (${fmtDDMM(todayDateObj)}): Hôm nay trống lịch tự học · Còn ${activeTasksCount} việc trong tuần`
        : totalFinishedCount > 0
          ? `🎉 Hôm nay (${fmtDDMM(todayDateObj)}): Không còn việc tồn đọng · Đã xong ${totalFinishedCount} việc`
          : `Hôm nay (${fmtDDMM(todayDateObj)}): Chưa thêm công việc nào`;

  strip.innerHTML = `
    <div class="daily-progress-info">
      <span>📊 ${esc(statusLabel)}</span>
      ${
        remainingToday > 0
          ? `<span class="daily-progress-sub">· Còn ${remainingToday} việc cần làm</span>`
          : ""
      }
    </div>
    <div style="display:flex;align-items:center;gap:10px;flex:1;justify-content:flex-end;min-width:160px;flex-wrap:wrap;">
      <button type="button" class="daily-tracker-pill" id="btnStripOpenTaskTracker" title="Xem danh sách công việc chưa xong & đã xong">
        📋 Việc của bạn: ${totalUnfinishedCount} chưa xong · ${totalFinishedCount} đã xong
      </button>
      <div class="daily-progress-track" role="progressbar" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100">
        <div class="daily-progress-fill" style="width:${pct}%;"></div>
      </div>
      <span class="daily-progress-pct mono">${pct}%</span>
    </div>
  `;
  strip.querySelector("#btnStripOpenTaskTracker")?.addEventListener("click", () => {
    window.dispatchEvent(
      new CustomEvent("smartschedule:open-task-tracker", {
        detail: { tab: totalUnfinishedCount > 0 ? "unfinished" : "finished" },
      })
    );
  });
  const stripHeight = strip.offsetHeight || 32;
  document.documentElement.style.setProperty("--progress-strip-h", `${stripHeight}px`);
}

// ============================================================================
// 2. FLOATING OPTION PREVIEW TAB MODAL (Q1 — Theme-Muted Old + Highlighted New)
// ============================================================================

function _defaultRollingDueIso(commitments, windowStartDay = 0) {
  const wsDate = parseWeekStartDate(commitments?.planning_week_start);
  const nowSlot = resolveNowSlot(commitments);
  const todayIdx = Math.max(0, slotToDayIndex(nowSlot));
  const targetDayIdx = Math.min(13, Math.max(todayIdx + 7, windowStartDay + 6));
  const dueDate = addDays(wsDate, targetDayIdx);
  return `${fmtISODate(dueDate)}T23:59:00+07:00`;
}

function _formatDueShortVi(dueIso, commitments) {
  if (!dueIso) return " Linh hoạt (+7n)";
  const m = String(dueIso).match(/^(\d{4})-(\d{2})-(\d{2})[T\s](\d{2}:\d{2})/);
  if (m) {
    return `${m[3]}/${m[2]} ${m[4]}`;
  }
  return String(dueIso).slice(0, 16);
}

function _buildCompactGridHtml({
  commitments,
  blocks,
  highlightSet,
  highlightFixedSet = new Set(),
  interactive = false,
  showSleep = false,
  windowStartDay = 0,
}) {
  const wsDate = parseWeekStartDate(commitments?.planning_week_start);
  const nowSlot = resolveNowSlot(commitments);
  const dayList = Array.from({ length: 7 }, (_, i) => windowStartDay + i);
  const visibleDaySet = new Set(dayList);
  let earliestBlockHour = 6;
  if (!showSleep) {
    for (const b of blocks || []) {
      const d = slotToDayIndex(b?.start_slot);
      if (!visibleDaySet.has(d)) continue;
      const bHour = Math.floor(slotToMinuteInDay(b.start_slot) / 60);
      if (bHour < earliestBlockHour) earliestBlockHour = Math.max(0, bHour);
    }
  }
  const startHour = showSleep ? 0 : earliestBlockHour;
  const endHour = 24;
  const totalMin = (endHour - startHour) * 60;
  const pxPerMin = WB_HOUR_HEIGHT / 60;

  const hours = [];
  for (let h = startHour; h < endHour; h++) hours.push(h);

  const headHtml = [
    `<div class="wb-grid-head mono" style="border-right:1px solid var(--p-border);">Giờ</div>`,
    ...dayList.map((d) => {
      const dt = addDays(wsDate, d);
      return `<div class="wb-grid-head">${WEEKDAYS_VI_SHORT[d % 7]} <span class="mono" style="font-weight:400;color:var(--p-muted);">${fmtDDMM(dt)}</span></div>`;
    }),
  ].join("");

  const timeColHtml = `
    <div class="wb-time-col" style="height:${totalMin * pxPerMin}px;">
      ${hours.map((h) => `<div class="wb-time-label mono">${String(h).padStart(2, "0")}:00</div>`).join("")}
    </div>`;

  const dayColsHtml = dayList.map((d) => {
    const hourRows = hours.map((h) => `<div class="wb-hour-row" data-wb-hour="${h}"></div>`).join("");
    const cellItems = [];

    for (const seg of getSleepSegmentsForDay(commitments?.sleep_schedule)) {
      const s = Math.max(startHour * 60, seg.startMin);
      const e = Math.min(endHour * 60, seg.endMin);
      if (e <= s) continue;
      const top = (s - startHour * 60) * pxPerMin;
      const height = Math.max(16, (e - s) * pxPerMin - 1);
      const segEndSlot = d * 96 + Math.floor(e / 15);
      const pastDim = segEndSlot <= nowSlot ? "opacity:0.35;pointer-events:none;" : "";
      cellItems.push(`
        <div class="wb-cal-block prev-cell-sleep"
             data-wb-fixed-id="SLEEP_DAY_${d}"
             style="top:${top}px;height:${height}px;${pastDim}"
             title="${esc(seg.label)} (Cố định)">
          <span>💤 ${esc(seg.label)}</span>
        </div>`);
    }

    for (const wSeg of getWakeBufferSegmentsForDay(commitments?.sleep_schedule)) {
      const s = Math.max(startHour * 60, wSeg.startMin);
      const e = Math.min(endHour * 60, wSeg.endMin);
      if (e <= s) continue;
      const top = (s - startHour * 60) * pxPerMin;
      const height = Math.max(13, (e - s) * pxPerMin - 1);
      const segEndSlot = d * 96 + Math.floor(e / 15);
      const pastDim = segEndSlot <= nowSlot ? "opacity:0.35;pointer-events:none;" : "";
      cellItems.push(`
        <div class="wb-cal-block prev-cell-wake-buffer"
             data-wb-fixed-id="WAKE_BUFFER_DAY_${d}"
             style="top:${top}px;height:${height}px;${pastDim}"
             title="${esc(wSeg.label)} — Không xếp công việc trong 15 phút đầu sau khi thức dậy">
          <span>☀️ ${esc(wSeg.shortLabel || wSeg.label)}</span>
        </div>`);
    }

    const dayFixed = [];
    for (const ev of expandFixedEventsForDay(commitments?.fixed_events || [], d >= 0 ? d : ((d % 7) + 7) % 7)) {
      const s = Math.max(startHour * 60, ev.startMin);
      const e = Math.min(endHour * 60, ev.endMin);
      if (e <= s) continue;
      dayFixed.push({ ev, s, e, laneId: `wfx_${ev.event_id}_${s}` });
    }

    const dayBlocks = (blocks || []).filter((b) => slotToDayIndex(b.start_slot) === d);
    const dayStudy = [];
    for (const b of dayBlocks) {
      const bStartMin = slotToMinuteInDay(b.start_slot);
      const durMin = Number(b.duration_min || (b.end_slot - b.start_slot) * 15);
      const bEndMin = bStartMin + durMin;
      const s = Math.max(startHour * 60, bStartMin);
      const e = Math.min(endHour * 60, bEndMin);
      if (e <= s) continue;
      dayStudy.push({ b, durMin, s, e, laneId: `wb_${b.block_id}_${s}` });
    }

    const wbLaneMap = computeDayOverlapLanes([
      ...dayFixed.map((x) => ({ id: x.laneId, startMin: x.s, endMin: x.e })),
      ...dayStudy.map((x) => ({ id: x.laneId, startMin: x.s, endMin: x.e })),
    ]);
    const wbLaneStyle = (laneId) => {
      const info = wbLaneMap.get(laneId);
      if (!info || info.totalLanes <= 1) return "";
      const pct = 100 / info.totalLanes;
      return `left:calc(${info.lane * pct}% + 2px);width:calc(${pct}% - 4px);right:auto;`;
    };

    for (const { ev, s, e, laneId } of dayFixed) {
      const top = (s - startHour * 60) * pxPerMin;
      const height = Math.max(20, (e - s) * pxPerMin - 2);
      const evEndSlot = d * 96 + Math.floor(e / 15);
      const pastDim = evEndSlot <= nowSlot ? "opacity:0.38;pointer-events:none;" : "";
      const isNewFixed = !interactive && highlightFixedSet.has(String(ev.event_id || ""));
      if (isNewFixed) {
        cellItems.push(`
          <div class="wb-cal-block prev-cell-new"
               data-wb-fixed-day="${d}"
               data-wb-fixed-id="${esc(ev.event_id)}"
               style="top:${top}px;height:${height}px;display:flex;flex-direction:column;${wbLaneStyle(laneId)}${pastDim}"
               title="${esc(ev.title)} (${ev.start_time}–${ev.end_time}) — Lịch cố định [Mới]">
            <div style="font-weight:600;${height >= 38 ? "display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;word-break:break-word;" : "white-space:nowrap;overflow:hidden;text-overflow:ellipsis;"}">📌 ${esc(ev.title)}</div>
            ${height >= 42 ? `<div class="mono" style="font-size:9.5px;opacity:.85;">${esc(ev.start_time)}–${esc(ev.end_time)}</div>` : ""}
            ${height >= 54 ? `<div style="margin-top:auto;padding-top:2px;display:flex;"><span class="badge badge-ok" style="font-size:9px;padding:0 5px;">Mới</span></div>` : ""}
          </div>`);
      } else {
        cellItems.push(`
          <div class="wb-cal-block prev-cell-fixed"
               data-wb-fixed-day="${d}"
               data-wb-fixed-id="${esc(ev.event_id)}"
               style="top:${top}px;height:${height}px;${wbLaneStyle(laneId)}${pastDim}"
               title="${esc(ev.title)} (${ev.start_time}–${ev.end_time}) — Lịch cố định">
            <div style="font-weight:600;${height >= 38 ? "display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;word-break:break-word;" : "white-space:nowrap;overflow:hidden;text-overflow:ellipsis;"}">🔒 ${esc(ev.title)}</div>
            ${height >= 42 ? `<div class="mono" style="font-size:9.5px;">${esc(ev.start_time)}–${esc(ev.end_time)}</div>` : ""}
          </div>`);
      }
    }

    for (const { b, durMin, s, e, laneId } of dayStudy) {
      const top = (s - startHour * 60) * pxPerMin;
      const height = Math.max(24, (e - s) * pxPerMin - 2);
      const isHi = highlightSet.has(b.block_id);

      if (!interactive) {
        const cls = isHi ? "prev-cell-new" : "prev-cell-existing";
        const showPreviewNewTag = isHi && height >= 54;
        cellItems.push(`
          <div class="wb-cal-block ${cls}"
               style="top:${top}px;height:${height}px;display:flex;flex-direction:column;${wbLaneStyle(laneId)}"
               title="${esc(b.title)} (${b.start_time}–${b.end_time})${isHi ? " [Mới]" : ""}">
            <div style="font-weight:600;${height >= 38 ? "display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;word-break:break-word;" : "white-space:nowrap;overflow:hidden;text-overflow:ellipsis;"}">${esc(b.title)}</div>
            ${height >= 42 ? `<div class="mono" style="font-size:9.5px;opacity:.85;">${esc(b.start_time)}–${esc(b.end_time)}</div>` : ""}
            ${showPreviewNewTag ? `<div style="margin-top:auto;padding-top:2px;display:flex;"><span class="badge badge-ok" style="font-size:9px;padding:0 5px;">Mới</span></div>` : ""}
          </div>`);
      } else {
        const pinBtnHtml = `<button type="button" class="wb-pin-toggle-btn ${isHi ? "is-pinned" : ""}" data-wb-pin-btn="${esc(b.block_id)}" title="Bật/Tắt khóa Highlight">${isHi ? "📌" : "📍"}</button>`;
        const renameBtnHtml = `<button type="button" class="wb-pin-toggle-btn" data-wb-rename-block="${esc(b.block_id)}" title="Đổi tên công việc">✏️</button>`;
        const bodyHtml =
          height >= 36
            ? `<div class="wb-blk-head">
                 <span class="wb-blk-time mono">${esc(b.start_time)}–${esc(b.end_time)}</span>
                 <span class="wb-blk-actions">${renameBtnHtml}${pinBtnHtml}</span>
               </div>
               <div class="wb-blk-title">${esc(b.title)}</div>`
            : `<div class="wb-blk-head">
                 <span class="wb-blk-title-inline">${esc(b.title)}</span>
                 <span class="wb-blk-actions">${pinBtnHtml}</span>
               </div>`;
        cellItems.push(`
          <div class="wb-cal-block wb-interactive-task ${isHi ? "is-lock-highlighted" : ""}"
               draggable="true"
               data-wb-cal-block="${esc(b.block_id)}"
               data-wb-dur-min="${durMin}"
               style="top:${top}px;height:${height}px;${wbLaneStyle(laneId)}"
               title="${esc(b.title)} (${b.start_time}–${b.end_time} · ${durMin}p) — Kéo thả để dời/trả về khay phải · Chuột phải để Bật/Tắt khóa Highlight">
            ${bodyHtml}
          </div>`);
      }
    }

    return `
      <div class="wb-day-col"
           data-wb-day="${d}"
           data-wb-start-hour="${startHour}"
           style="height:${totalMin * pxPerMin}px;">
        ${hourRows}
        ${cellItems.join("")}
      </div>`;
  }).join("");

  return `
    <div class="wb-compact-grid">
      ${headHtml}
      ${timeColHtml}
      ${dayColsHtml}
    </div>`;
}

export function openOptionPreviewModal(msgId, optionId, callbacks, customCfg = null) {
  const modal = document.getElementById("optionPreviewModal");
  const body = document.getElementById("optionPreviewModalBody");
  const titleEl = document.getElementById("optionPreviewModalTitle");
  if (!modal || !body) return;

  const msg = msgId ? findChatMessageById(msgId) : null;
  const bundle = customCfg?.bundle || msg?.proposalBundle;
  const opt = customCfg?.opt || (bundle?.options || []).find((o) => o.option_id === optionId);
  if (!opt) return;

  if (titleEl) {
    titleEl.textContent = customCfg?.modalTitle || `Xem trước lịch nháp — ${opt.title_vi || "Phương án"}`;
  }

  const targetTidList =
    Array.isArray(opt.target_task_ids) && opt.target_task_ids.length
      ? opt.target_task_ids
      : Array.isArray(bundle?.target_task_ids)
        ? bundle.target_task_ids
        : [];
  const targetTidSet = new Set(targetTidList.map((x) => String(x || "")).filter(Boolean));
  const rawHiSet = new Set(opt.highlight_block_ids || []);
  const blocks = opt.schedule?.blocks || [];
  const hiSet =
    targetTidSet.size > 0
      ? new Set(
          blocks
            .filter((b) => targetTidSet.has(String(b?.task_id || "")))
            .map((b) => b.block_id)
        )
      : rawHiSet;

  const hiFixedSet = new Set((opt.highlight_fixed_ids || []).map((x) => String(x || "")).filter(Boolean));
  const previewComm = opt.commitments || state.commitments;
  if (hiFixedSet.size === 0 && bundle?.baseline_commitments?.fixed_events && previewComm?.fixed_events) {
    const baseEvMap = new Map(
      (bundle.baseline_commitments.fixed_events || []).map((fe) => [String(fe?.event_id || ""), JSON.stringify(fe)])
    );
    for (const fe of previewComm.fixed_events || []) {
      const eid = String(fe?.event_id || "");
      if (eid && (!baseEvMap.has(eid) || baseEvMap.get(eid) !== JSON.stringify(fe))) {
        hiFixedSet.add(eid);
      }
    }
  }

  const firstHiBlk = blocks.find((b) => hiSet.has(b.block_id)) || null;
  let firstHiDay = firstHiBlk ? slotToDayIndex(firstHiBlk.start_slot) : 0;
  if (!firstHiBlk && hiFixedSet.size > 0) {
    const feHi = (previewComm?.fixed_events || []).find((fe) => hiFixedSet.has(String(fe?.event_id || "")));
    const daysArr = Array.isArray(feHi?.day_of_week) ? feHi.day_of_week : [feHi?.day_of_week];
    if (daysArr.some((d) => String(d || "").startsWith("Next "))) {
      firstHiDay = 7;
    }
  }
  const previewWindowStart = firstHiDay >= 7 ? 7 : 0;
  const gridHtml = _buildCompactGridHtml({
    commitments: previewComm,
    blocks,
    highlightSet: hiSet,
    highlightFixedSet: hiFixedSet,
    interactive: false,
    showSleep: false,
    windowStartDay: previewWindowStart,
  });

  const confirmLabel = customCfg?.confirmLabel || "✅ Xác nhận cập nhật vào lịch";
  const showManualBtn = !customCfg?.hideManualBtn && Boolean(bundle && msgId);

  body.innerHTML = `
    <div class="preview-legend-bar">
      <div><strong>📍 Vị trí đề xuất:</strong> <span class="mono" style="color:var(--p-accent);font-weight:700;">${esc(opt.placement_summary_vi || opt.title_vi || "")}</span></div>
      <div style="margin-left:auto;display:flex;gap:14px;flex-wrap:wrap;">
        <span><i class="preview-legend-dot is-old"></i>Lịch có sẵn (tô dịu theo theme)</span>
        <span><i class="preview-legend-dot is-new"></i>${customCfg?.newLegendLabel || "Thay đổi / Mới thêm (Highlight)"}</span>
      </div>
    </div>
    <p style="font-size:12.5px;color:var(--p-muted);margin:0 0 8px;">
      💡 <em>Lịch hiện tại của bạn chưa thay đổi. Chỉ khi bấm <strong>${esc(confirmLabel.replace(/^✅\s*/, ""))}</strong> bên dưới thì phương án này mới được lưu vào lịch.</em>
    </p>
    <div class="preview-mini-cal-scroll">
      ${gridHtml}
    </div>
    <div class="modal-footer" style="padding:12px 0 0;border-top:none;justify-content:space-between;">
      <button type="button" class="btn" id="btnPreviewBackToChat">← Quay lại Chatbot</button>
      <div style="display:flex;gap:8px;">
        ${showManualBtn ? `<button type="button" class="btn btn-tonal" id="btnPreviewOpenManual">🛠️ Chuyển sang Tự chỉnh thủ công</button>` : ""}
        <button type="button" class="btn btn-primary" id="btnPreviewAcceptOption">${esc(confirmLabel)}</button>
      </div>
    </div>
  `;

  body.querySelector("#btnPreviewBackToChat")?.addEventListener("click", () => {
    modal.classList.remove("open");
  });
  body.querySelector("#btnPreviewOpenManual")?.addEventListener("click", () => {
    modal.classList.remove("open");
    openManualWorkbenchModal({ msgId, bundle }, callbacks);
  });
  body.querySelector("#btnPreviewAcceptOption")?.addEventListener("click", async () => {
    modal.classList.remove("open");
    if (typeof customCfg?.onAccept === "function") {
      await customCfg.onAccept();
    } else {
      callbacks.onAcceptChatOption?.(msgId, opt);
    }
  });

  modal.classList.add("open");
  const firstNew = body.querySelector(".prev-cell-new");
  if (firstNew) {
    setTimeout(() => firstNew.scrollIntoView({ behavior: "smooth", block: "center" }), 60);
  }
}

export async function regenerateProposalOptions(msgId, callbacks) {
  const msg = findChatMessageById(msgId);
  const bundle = msg?.proposalBundle;
  if (!bundle || state.chatBusy) return;

  try {
    const res = await api.regenerateChatOptions({
      candidate_commitments: bundle.candidate_commitments,
      baseline_tasks: bundle.baseline_tasks,
      candidate_tasks: bundle.candidate_tasks,
      baseline_pinned_blocks: bundle.baseline_pinned_blocks,
      candidate_pinned_blocks: bundle.candidate_pinned_blocks,
      baseline_blocks: bundle.baseline_blocks,
      mutated_task_id: bundle.mutated_task_id,
      target_task_ids: bundle.target_task_ids || [],
      excluded_signatures: bundle.shown_signatures || [],
      algorithm: bundle.algorithm || state.activeSolver || "SCORED_GREEDY",
      max_options: 3,
    });
    if (!res?.options?.length) {
      // If all distinct slots were exhausted, cycle cleanly from scratch so user is never stuck
      const freshRes = await api.regenerateChatOptions({
        candidate_commitments: bundle.candidate_commitments,
        baseline_tasks: bundle.baseline_tasks,
        candidate_tasks: bundle.candidate_tasks,
        baseline_pinned_blocks: bundle.baseline_pinned_blocks,
        candidate_pinned_blocks: bundle.candidate_pinned_blocks,
        baseline_blocks: bundle.baseline_blocks,
        mutated_task_id: bundle.mutated_task_id,
        target_task_ids: bundle.target_task_ids || [],
        excluded_signatures: [],
        algorithm: bundle.algorithm || state.activeSolver || "SCORED_GREEDY",
        max_options: 3,
      });
      if (freshRes?.options?.length) {
        bundle.options = freshRes.options;
        bundle.shown_signatures = freshRes.shown_signatures || [];
        callbacks.onToast?.("🔄 Đã làm mới vòng đề xuất phương án!", "ok");
      } else {
        callbacks.onToast?.("Không tìm thêm được khe trống khác hợp lệ trước hạn chót.", "warn");
      }
    } else {
      bundle.options = res.options;
      bundle.shown_signatures = [
        ...new Set([...(bundle.shown_signatures || []), ...(res.shown_signatures || [])]),
      ];
      callbacks.onToast?.(`✨ Đã đề xuất thêm ${res.options.length} phương án khung giờ khác!`, "ok");
    }
    callbacks.onRerenderChat?.();
  } catch (err) {
    callbacks.onToast?.(`Lỗi tạo thêm phương án: ${err.message}`, "danger");
  }
}

// ============================================================================
// 3. MANUAL 2/3 + 1/3 SPLIT WORKBENCH MODAL (Q2, Q3, Q4 & Line 5-14)
// ============================================================================

let wbState = null;

function _closeWbContextMenu() {
  const menu = document.getElementById("wbContextMenu");
  if (menu) {
    menu.hidden = true;
    menu.innerHTML = "";
    menu.style.left = "";
    menu.style.top = "";
  }
}

function _flashCollisionElement(container, collision) {
  if (!container || !collision) return;
  let el = null;
  const hasDay = Number.isInteger(collision.day_index);
  const dayScope = hasDay
    ? container.querySelector(`.wb-day-col[data-wb-day="${collision.day_index}"]`) || container
    : container;
  if (collision.target_type === "HIGHLIGHTED_BLOCK" && collision.target_id) {
    el =
      dayScope.querySelector(`[data-wb-cal-block="${CSS.escape(collision.target_id)}"]`) ||
      container.querySelector(`[data-wb-cal-block="${CSS.escape(collision.target_id)}"]`);
  } else if (
    (collision.target_type === "FIXED_EVENT" ||
      collision.target_type === "SLEEP" ||
      collision.target_type === "WAKE_BUFFER") &&
    collision.target_id
  ) {
    el =
      (hasDay
        ? container.querySelector(
            `[data-wb-fixed-day="${collision.day_index}"][data-wb-fixed-id="${CSS.escape(collision.target_id)}"]`
          )
        : null) ||
      dayScope.querySelector(`[data-wb-fixed-id="${CSS.escape(collision.target_id)}"]`) ||
      container.querySelector(`[data-wb-fixed-id="${CSS.escape(collision.target_id)}"]`);
  }
  if (!el && hasDay) {
    el = container.querySelector(`.wb-day-col[data-wb-day="${collision.day_index}"]`);
  }
  if (el) {
    el.classList.remove("flash-collision-red");
    void el.offsetWidth; // Force reflow so repeated collisions re-trigger animation cleanly
    el.classList.add("flash-collision-red");
    el.scrollIntoView({ behavior: "smooth", block: "nearest" });
    window.setTimeout(() => {
      el.classList.remove("flash-collision-red");
    }, 1650);
  }
}

export function openManualWorkbenchModal({ msgId = null, bundle = null, extraTrayCell = null, resolvedPastBlockId = null } = {}, callbacks) {
  const modal = document.getElementById("manualWorkbenchModal");
  const root = document.getElementById("manualWorkbenchBody");
  if (!modal || !root) return;

  const baseComm = JSON.parse(
    JSON.stringify(bundle?.candidate_commitments || bundle?.baseline_commitments || state.commitments || {})
  );
  baseComm.horizon_days = Math.max(14, Number(baseComm.horizon_days) || 14);
  const todayDayIdx = Math.max(0, slotToDayIndex(resolveNowSlot(baseComm)));
  const initWindowStart = todayDayIdx >= 4 ? Math.min(7, Math.max(0, todayDayIdx - 2)) : 0;
  const fallbackDue = _defaultRollingDueIso(baseComm, initWindowStart);

  const baseBlocks = JSON.parse(
    JSON.stringify(bundle?.baseline_blocks || state.currentSchedule?.blocks || [])
  );
  baseBlocks.forEach((b, idx) => {
    if (b && !b.block_id) {
      b.block_id = String(
        b.id || (b.task_id ? `${b.task_id}_P${b.chunk_index || idx + 1}` : `WB_BASE_${idx + 1}`)
      );
    }
  });
  // By default, all tasks shown on the left calendar tab start highlighted (locked).
  const initHighlightedIds = new Set(
    baseBlocks.filter((b) => b && b.block_id).map((b) => String(b.block_id))
  );
  const rawTray = JSON.parse(JSON.stringify(bundle?.workbench_tray_cells || []));
  if (!bundle && !extraTrayCell) {
    const placedTids = new Set(baseBlocks.map((b) => String(b?.task_id || "")));
    const taskById = new Map((state.tasks || []).map((t) => [String(t.task_id), t]));
    for (const u of state.currentSchedule?.unplaced_tasks || []) {
      const reasonCode = String(u?.reason_code || "");
      const reason = String(u?.reason || "");
      if (reasonCode === "PAST_DUE" || reasonCode === "DEADLINE_IN_PAST" || reason.includes("DEADLINE_IN_PAST")) {
        continue;
      }
      const tid = String(u?.task_id || "");
      if (!tid || placedTids.has(tid) || rawTray.some((c) => String(c.task_id || "") === tid)) continue;
      const t = taskById.get(tid);
      rawTray.push({
        cell_id: `wb_unplaced_${tid}`,
        task_id: tid,
        title: String(u.title || t?.title || tid),
        duration_min: Math.max(15, Number(u.duration_min || t?.duration_min || 60)),
        category: t?.category || u.category || "ASSIGNMENT",
        priority: Number(t?.priority || 3),
        cognitive_load: Number(t?.cognitive_load || 2),
        deadline_day: t?.deadline_day ?? u.deadline_day ?? null,
        deadline_time: t?.deadline_time || u.deadline_time || "23:59",
        due: t?.due || fallbackDue,
      });
    }
  }
  if (extraTrayCell) {
    rawTray.push(JSON.parse(JSON.stringify(extraTrayCell)));
  }
  const seedTray = rawTray.map((c) => ({
    ...c,
    due: c.due || fallbackDue,
  }));

  wbState = {
    msgId,
    resolvedPastBlockId: resolvedPastBlockId || null,
    commitments: baseComm,
    windowStartDay: initWindowStart,
    scheduledBlocks: baseBlocks,
    highlightedIds: initHighlightedIds,
    trayCells: seedTray,
    selectedTrayIds: new Set(),
    showSleep: false,
    inlineTool: null, // { mode: 'SPLIT' | 'RESIZE' | 'MERGE' | 'DEADLINE', targetCellId: string }
    miniChat: [
      {
        role: "ai",
        text: "Kéo ô từ khay phải thả vào lịch trái. Chuột phải ô bên phải để Tách / Đổi thời lượng / Đặt hạn chót / Gộp!",
      },
    ],
    busy: false,
  };

  _renderWorkbench(root, modal, callbacks);
  modal.classList.add("open");

  modal._cleanupClick?.();
  const onGlobalClick = (ev) => {
    if (!ev.target.closest("#wbContextMenu")) _closeWbContextMenu();
  };
  document.addEventListener("click", onGlobalClick, { capture: true, once: false });
  modal._cleanupClick = () => document.removeEventListener("click", onGlobalClick, { capture: true });
}

function _renderWorkbench(root, modal, callbacks) {
  if (!wbState || !root) return;
  _closeWbContextMenu();
  const prevCalScroll = root.querySelector("#wbLeftCalScroll");
  const prevScrollTop = prevCalScroll?.scrollTop || 0;
  const prevScrollLeft = prevCalScroll?.scrollLeft || 0;

  const gridHtml = _buildCompactGridHtml({
    commitments: wbState.commitments,
    blocks: wbState.scheduledBlocks,
    highlightSet: wbState.highlightedIds,
    interactive: true,
    showSleep: wbState.showSleep,
    windowStartDay: wbState.windowStartDay || 0,
  });
  const wsDateObj = parseWeekStartDate(wbState.commitments?.planning_week_start);
  const winStartDt = addDays(wsDateObj, wbState.windowStartDay || 0);
  const winEndDt = addDays(wsDateObj, (wbState.windowStartDay || 0) + 6);

  const selCount = wbState.selectedTrayIds.size;
  let inlineToolHtml = "";
  if (wbState.inlineTool) {
    const it = wbState.inlineTool;
    const cell = wbState.trayCells.find((c) => c.cell_id === it.targetCellId);
    const calBlk = it.targetBlockId ? wbState.scheduledBlocks.find((b) => b.block_id === it.targetBlockId) : null;
    if (it.mode === "RENAME" && (cell || calBlk)) {
      const targetItem = cell || calBlk;
      const rawT = String(targetItem.title || "").replace(/\s*\(Phần\s*\d+\/\d+\)\s*$/, "").trim();
      const durVal = Number(targetItem.duration_min || 60);
      inlineToolHtml = `
        <div class="wb-inline-tool-bar" style="display:flex;flex-direction:column;gap:6px;">
          <div><strong>✏️ Đổi tên công việc "${esc(targetItem.title)}":</strong></div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;">
            <input type="text" id="inpWbRenameTitle" class="input" value="${esc(rawT)}" placeholder="Nhập tên công việc mới..." style="flex:1;min-width:140px;min-height:30px;padding:4px 8px;font-size:12.5px;" />
            <button type="button" class="btn btn-sm btn-primary" id="btnWbSaveRename">Lưu tên</button>
            <button type="button" class="btn btn-sm btn-ghost" data-wb-cancel-tool>Hủy</button>
          </div>
          ${
            cell && it.showDurQuick
              ? `<div style="display:flex;gap:5px;flex-wrap:wrap;align-items:center;">
                   <span style="font-size:11.5px;color:var(--p-muted);">Thời lượng:</span>
                   ${[15, 30, 45, 60, 90, 120]
                     .map((m) => `<button type="button" class="btn btn-sm ${durVal === m ? "btn-primary" : ""}" data-wb-quick-dur="${m}">${m}p</button>`)
                     .join("")}
                 </div>`
              : ""
          }
        </div>`;
    } else if (it.mode === "SPLIT" && cell) {
      const maxParts = Math.max(2, Math.min(6, Math.floor(cell.duration_min / 15)));
      const partBtns = [];
      for (let k = 2; k <= maxParts; k++) {
        partBtns.push(`<button type="button" class="btn btn-sm btn-tonal" data-wb-do-split="${k}">Chia ${k} phần</button>`);
      }
      inlineToolHtml = `
        <div class="wb-inline-tool-bar">
          <div><strong>✂️ Tách nhỏ ô "${esc(cell.title)}" (${cell.duration_min}p — giữ hạn ${_formatDueShortVi(cell.due)}):</strong></div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;">
            ${partBtns.join("")}
            <button type="button" class="btn btn-sm btn-ghost" data-wb-cancel-tool>Đóng</button>
          </div>
        </div>`;
    } else if (it.mode === "RESIZE" && cell) {
      inlineToolHtml = `
        <div class="wb-inline-tool-bar">
          <div><strong>⏱️ Đổi thời lượng "${esc(cell.title)}" (bội số 15p):</strong></div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;">
            ${[15, 30, 45, 60, 90, 120]
              .map((m) => `<button type="button" class="btn btn-sm ${cell.duration_min === m ? "btn-primary" : ""}" data-wb-quick-dur="${m}">${m}p</button>`)
              .join("")}
            <input type="number" id="inpWbCustomDur" class="input mono" min="15" max="480" step="15" value="${cell.duration_min}" style="width:78px;min-height:28px;padding:2px 6px;font-size:12px;" />
            <button type="button" class="btn btn-sm btn-primary" id="btnWbApplyCustomDur">Lưu</button>
            <button type="button" class="btn btn-sm btn-ghost" data-wb-cancel-tool>Hủy</button>
          </div>
        </div>`;
    } else if (it.mode === "DEADLINE" && cell) {
      const curDue = String(cell.due || _defaultRollingDueIso(wbState.commitments, wbState.windowStartDay || 0));
      const curDatePart = curDue.slice(0, 10);
      const curTimePart = (curDue.match(/T(\d{2}:\d{2})/) || [null, "23:59"])[1];
      inlineToolHtml = `
        <div class="wb-inline-tool-bar">
          <div><strong>📅 Đặt hạn chót ngày thực cho "${esc(cell.title)}":</strong></div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;">
            <input type="date" id="inpWbDueDate" class="input mono" value="${esc(curDatePart)}" style="width:136px;min-height:28px;padding:2px 6px;font-size:12px;" />
            <input type="time" id="inpWbDueTime" class="input mono" value="${esc(curTimePart)}" style="width:98px;min-height:28px;padding:2px 6px;font-size:12px;" />
            <button type="button" class="btn btn-sm btn-primary" id="btnWbSaveDeadline">Lưu hạn</button>
            <button type="button" class="btn btn-sm btn-ghost" data-wb-cancel-tool>Hủy</button>
          </div>
        </div>`;
    } else if (it.mode === "MERGE") {
      const chosen = wbState.trayCells.filter((c) => wbState.selectedTrayIds.has(c.cell_id));
      const sumMin = snap15(chosen.reduce((acc, c) => acc + Number(c.duration_min || 30), 0));
      const defaultTitle = chosen.map((c) => c.title).slice(0, 2).join(" + ");
      const earliestDue = chosen.map((c) => c.due).filter(Boolean).sort()[0] || _defaultRollingDueIso(wbState.commitments, wbState.windowStartDay || 0);
      const mrgDate = String(earliestDue).slice(0, 10);
      inlineToolHtml = `
        <div class="wb-inline-tool-bar">
          <div><strong>🔗 Gộp ${chosen.length} ô (Tổng: ${sumMin}p · Tự lấy hạn sớm nhất):</strong></div>
          <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;">
            <input type="text" id="inpWbMergeTitle" class="input" value="${esc(defaultTitle)}" placeholder="Nhập tên công việc mới..." style="flex:1;min-width:140px;min-height:30px;padding:4px 8px;font-size:12px;" />
            <input type="date" id="inpWbMergeDueDate" class="input mono" value="${esc(mrgDate)}" title="Hạn chót sau khi gộp" style="width:128px;min-height:30px;padding:2px 6px;font-size:11.5px;" />
            <button type="button" class="btn btn-sm btn-primary" id="btnWbConfirmMerge">Gộp ngay</button>
            <button type="button" class="btn btn-sm btn-ghost" data-wb-cancel-tool>Hủy</button>
          </div>
        </div>`;
    } else if (it.mode === "FIXED") {
      const slp = wbState.commitments?.sleep_schedule || { daily_start_time: "23:30", daily_end_time: "06:30" };
      inlineToolHtml = `
        <div class="wb-inline-tool-bar" style="display:flex;flex-direction:column;gap:8px;">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap;">
            <strong>😴 Giờ ngủ &amp; 📌 Thêm lịch cố định (Ăn, Lớp, Ca làm)</strong>
            <button type="button" class="btn btn-sm btn-ghost" data-wb-cancel-tool>Đóng</button>
          </div>
          <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
            <span style="font-size:11.5px;color:var(--p-muted);">Ngủ:</span>
            <input type="time" id="inpWbSleepStart" class="input mono" value="${esc(slp.daily_start_time || "23:30")}" style="width:94px;min-height:28px;padding:2px 5px;font-size:11.5px;" />
            <span>→</span>
            <input type="time" id="inpWbSleepEnd" class="input mono" value="${esc(slp.daily_end_time || "06:30")}" style="width:94px;min-height:28px;padding:2px 5px;font-size:11.5px;" />
            <button type="button" class="btn btn-sm btn-tonal" id="btnWbSaveSleep">Lưu giờ ngủ</button>
          </div>
          <div style="display:grid;grid-template-columns:1.2fr 0.9fr 86px 86px;gap:5px;">
            <input type="text" id="inpWbFixedTitle" class="input" placeholder="Tên: Ăn trưa, Đi học..." style="min-height:28px;padding:3px 6px;font-size:11.5px;" />
            <select id="selWbFixedCat" class="select" style="min-height:28px;padding:2px 5px;font-size:11.5px;">
              <option value="MEAL">🍽️ Bữa ăn</option>
              <option value="ACADEMIC_CLASS">🏫 Lớp học</option>
              <option value="WORK">💼 Làm thêm</option>
              <option value="PERSONAL">🏠 Sinh hoạt</option>
            </select>
            <input type="time" id="inpWbFixedStart" class="input mono" value="12:00" style="min-height:28px;padding:2px 4px;font-size:11.5px;" />
            <input type="time" id="inpWbFixedEnd" class="input mono" value="12:45" style="min-height:28px;padding:2px 4px;font-size:11.5px;" />
          </div>
          <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap;">
            <div style="display:flex;gap:5px;flex-wrap:wrap;">
              ${WEEKDAYS_EN.map(
                (en, i) => `<label style="display:inline-flex;align-items:center;gap:2px;font-size:11px;cursor:pointer;">
                  <input type="checkbox" data-wb-fixed-day="${en}" checked />
                  <span>${WEEKDAYS_VI_SHORT[i]}</span>
                </label>`
              ).join("")}
            </div>
            <button type="button" class="btn btn-sm btn-primary" id="btnWbConfirmAddFixed">➕ Thêm cố định</button>
          </div>
        </div>`;
    } else if (it.mode === "HABIT") {
      inlineToolHtml = `
        <div class="wb-inline-tool-bar" style="display:flex;flex-direction:column;gap:8px;">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;">
            <strong>🔁 Thêm thói quen hằng ngày / hằng tuần</strong>
            <button type="button" class="btn btn-sm btn-ghost" data-wb-cancel-tool>Đóng</button>
          </div>
          <div style="display:grid;grid-template-columns:1.3fr 0.9fr 64px 70px;gap:5px;align-items:center;">
            <input type="text" id="inpWbHabitName" class="input" placeholder="Tên: Chạy bộ, Đọc sách..." style="min-height:28px;padding:3px 6px;font-size:11.5px;" />
            <select id="selWbHabitWin" class="select" style="min-height:28px;padding:2px 5px;font-size:11.5px;">
              <option value="MORNING">Sáng</option>
              <option value="AFTERNOON">Chiều</option>
              <option value="EVENING" selected>Tối</option>
              <option value="ANYTIME">Linh hoạt</option>
            </select>
            <input type="number" id="inpWbHabitFreq" class="input mono" min="1" max="7" value="7" title="Số buổi/tuần (7 = hằng ngày)" style="min-height:28px;padding:2px 5px;font-size:11.5px;" />
            <input type="number" id="inpWbHabitDur" class="input mono" min="15" max="180" step="15" value="30" title="Phút/buổi" style="min-height:28px;padding:2px 5px;font-size:11.5px;" />
          </div>
          <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;">
            <span style="font-size:11px;color:var(--p-muted);">Số buổi/tuần (7 = mỗi ngày) · Thời lượng phút</span>
            <button type="button" class="btn btn-sm btn-primary" id="btnWbConfirmAddHabit">➕ Thêm thói quen</button>
          </div>
        </div>`;
    }
  }

  const trayListHtml = wbState.trayCells.length
    ? wbState.trayCells
        .map((c) => {
          const isSel = wbState.selectedTrayIds.has(c.cell_id);
          const load = Math.max(1, Math.min(3, Number(c.cognitive_load || 2)));
          const dueShort = _formatDueShortVi(c.due, wbState.commitments);
          return `
            <div class="wb-tray-cell load-${load} ${isSel ? "is-selected" : ""}"
                 draggable="true"
                 data-wb-tray-cell="${esc(c.cell_id)}"
                 title="Thời lượng ${c.duration_min}p · Hạn: ${dueShort} · Kéo sang lịch trái hoặc Chuột phải để Tách / Đổi giờ / Đặt hạn / Gộp">
              <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;width:100%;">
                <label style="display:flex;align-items:center;gap:7px;min-width:0;cursor:pointer;flex:1;">
                  <input type="checkbox" data-wb-select-tray="${esc(c.cell_id)}" ${isSel ? "checked" : ""} />
                  <span style="font-weight:600;font-size:12.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${esc(c.title)}</span>
                </label>
                <div style="display:flex;align-items:center;gap:4px;flex-shrink:0;">
                  <span class="badge badge-info mono">${c.duration_min}p</span>
                  <button type="button" class="btn btn-ghost btn-icon btn-sm" data-wb-rename-cell="${esc(c.cell_id)}" title="Đổi tên công việc">✏️</button>
                  <button type="button" class="btn btn-ghost btn-icon btn-sm" data-wb-cell-menu-btn="${esc(c.cell_id)}" title="Công cụ">⋮</button>
                </div>
              </div>
              <div class="mono" style="font-size:10.5px;color:var(--p-muted);padding-left:22px;">
                📅 Hạn: ${esc(dueShort)}
              </div>
            </div>`;
        })
        .join("")
    : `<div style="padding:18px 10px;text-align:center;color:var(--p-muted);font-size:12px;border:1px dashed var(--p-border);border-radius:10px;">
         Tất cả các ô công việc đã được đưa lên lịch bên trái! (Bạn vẫn có thể kéo ngược ô từ lịch trái về đây để chỉnh/tách/gộp).
       </div>`;

  const miniChatHtml = wbState.miniChat
    .map(
      (m) => `<div class="wb-mini-msg ${m.role === "user" ? "user" : "ai"}">${esc(m.text).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/\n/g, "<br/>")}</div>`
    )
    .join("");

  root.innerHTML = `
    <div class="modal-header" style="padding:12px 18px;">
      <div>
        <h2 style="font-size:15.5px;margin:0;">🛠️ Bàn Xếp Lịch Thủ Công (Kéo-Thả & Công Cụ Trực Tiếp)</h2>
      </div>
      <div style="display:flex;align-items:center;gap:8px;">
        <label style="font-size:12px;display:flex;align-items:center;gap:5px;cursor:pointer;">
          <input type="checkbox" id="chkWbShowSleep" ${wbState.showSleep ? "checked" : ""} />
          <span>Hiện 00–06h</span>
        </label>
        <button type="button" class="btn btn-sm btn-icon" id="btnWbCloseTop" aria-label="Đóng">✕</button>
      </div>
    </div>

    <div class="wb-split-body">
      <!-- LEFT 2/3 COMPACT INTERACTIVE CALENDAR -->
      <div class="wb-left-pane">
        <div class="wb-pane-toolbar">
          <div style="display:flex;align-items:center;gap:6px;">
            <button type="button" class="btn btn-sm btn-icon" id="btnWbPrevWindow" ${(wbState.windowStartDay || 0) <= 0 ? "disabled" : ""} title="Lùi ngày">◀</button>
            <span>🗓️ <strong>${fmtDDMM(winStartDt)} – ${fmtDDMM(winEndDt)}</strong> · Khóa Highlight: <strong class="mono">${wbState.highlightedIds.size}</strong></span>
            <button type="button" class="btn btn-sm btn-icon" id="btnWbNextWindow" ${(wbState.windowStartDay || 0) >= 7 ? "disabled" : ""} title="Xem tiếp sang tuần sau">▶</button>
          </div>
          <span style="color:var(--p-muted);font-size:11.5px;">Chuột phải ô = Bật/Tắt khóa cố định</span>
        </div>
        <div class="wb-cal-scroll" id="wbLeftCalScroll">
          ${gridHtml}
        </div>
      </div>

      <!-- RIGHT 1/3 TRAY + DIRECT ACTION MINI-CHAT -->
      <div class="wb-right-pane">
        <div class="wb-tray-section">
          <div class="wb-pane-toolbar" style="flex-wrap:wrap;gap:6px;">
            <span>📦 <strong>Khay Task Cell (${wbState.trayCells.length})</strong></span>
            <div style="display:flex;gap:4px;flex-wrap:wrap;">
              <button type="button" class="btn btn-sm" id="btnWbAddBlankCell" title="Tạo thêm 1 ô công việc mới">+ Ô việc</button>
              <button type="button" class="btn btn-sm" id="btnWbOpenFixedTool" title="Thêm giờ ăn, giờ ngủ hoặc lịch cố định">📌 + Cố định/Ngủ</button>
              <button type="button" class="btn btn-sm" id="btnWbOpenHabitTool" title="Thêm thói quen hằng ngày / hằng tuần">🔁 + Thói quen</button>
              <button type="button" class="btn btn-sm ${selCount >= 2 ? "btn-primary" : ""}" id="btnWbMergeSelected" ${selCount < 2 ? "disabled" : ""}>
                🔗 Gộp (${selCount})
              </button>
            </div>
          </div>
          ${inlineToolHtml}
          <div class="wb-tray-list" id="wbRightTrayDropzone">
            ${trayListHtml}
          </div>
        </div>

        <div class="wb-minichat-section">
          <div class="wb-pane-toolbar" style="padding:6px 12px;">
            <span>🤖 <strong>Trợ lý thao tác ô trực tiếp</strong> <span style="color:var(--p-muted);font-weight:400;">(Tách / Gộp / Xếp vị trí)</span></span>
          </div>
          <div class="wb-minichat-log" id="wbMiniChatLog">
            ${miniChatHtml}
          </div>
          <form class="wb-minichat-form" id="frmWbMiniChat">
            <input type="text" id="inpWbMiniChat" class="input" placeholder="VD: Tách thành 2 phần, hoặc Đặt vào 8h sáng Thứ 4..." autocomplete="off" style="flex:1;min-height:32px;padding:4px 9px;font-size:12px;" ${wbState.busy ? "disabled" : ""} />
            <button type="submit" class="btn btn-sm btn-primary" ${wbState.busy ? "disabled" : ""}>Thực thi</button>
          </form>
        </div>
      </div>
    </div>

    <div class="modal-footer" style="padding:10px 18px;justify-content:space-between;">
      <button type="button" class="btn" id="btnWbCancel">Hủy & Quay lại Chat</button>
      <div style="display:flex;gap:8px;align-items:center;">
        ${
          wbState.trayCells.length > 0
            ? `<button type="button" class="btn btn-tonal" id="btnWbAutoPlaceRemaining">✨ Tự xếp nốt ${wbState.trayCells.length} ô còn lại</button>`
            : ""
        }
        <button type="button" class="btn btn-primary" id="btnWbSaveCommit">💾 Save — Cập nhật vào lịch hiện tại</button>
      </div>
    </div>
  `;

  const miniLog = root.querySelector("#wbMiniChatLog");
  if (miniLog) miniLog.scrollTop = miniLog.scrollHeight;

  _wireWorkbenchEvents(root, modal, callbacks);

  const restoredScroll = root.querySelector("#wbLeftCalScroll");
  if (restoredScroll) {
    restoredScroll.scrollTop = prevScrollTop;
    restoredScroll.scrollLeft = prevScrollLeft;
  }

  if (wbState.inlineTool?.mode === "RENAME" && wbState.inlineTool?.autoFocus) {
    wbState.inlineTool.autoFocus = false;
    const renameInp = root.querySelector("#inpWbRenameTitle");
    if (renameInp) {
      renameInp.focus();
      renameInp.select();
    }
  }
}

function _openTrayCellContextMenu(x, y, cellId, root, modal, callbacks) {
  const menu = document.getElementById("wbContextMenu");
  const cell = wbState?.trayCells.find((c) => c.cell_id === cellId);
  if (!menu || !cell) return;

  if (!wbState.selectedTrayIds.has(cellId) && wbState.selectedTrayIds.size < 2) {
    wbState.selectedTrayIds = new Set([cellId]);
  }
  const canSplit = Number(cell.duration_min || 0) >= 30;
  const canMerge = wbState.selectedTrayIds.size >= 2;

  menu.innerHTML = `
    <button type="button" class="wb-context-item" data-ctx-act="RENAME">✏️ Đổi tên công việc</button>
    <button type="button" class="wb-context-item" data-ctx-act="SPLIT" ${!canSplit ? "disabled" : ""}>✂️ Tách nhỏ ô này (Split)</button>
    <button type="button" class="wb-context-item" data-ctx-act="RESIZE">⏱️ Thay đổi thời lượng (${cell.duration_min}p)</button>
    <button type="button" class="wb-context-item" data-ctx-act="DEADLINE">📅 Đặt hạn chót (${_formatDueShortVi(cell.due)})</button>
    <button type="button" class="wb-context-item" data-ctx-act="MERGE" ${!canMerge ? "disabled" : ""}>🔗 Gộp ${wbState.selectedTrayIds.size} ô đang chọn...</button>
    <button type="button" class="wb-context-item" data-ctx-act="DELETE" style="color:var(--p-danger, #dc2626);">🗑️ Xóa ô này</button>
  `;
  menu.hidden = false;
  const maxLeft = Math.max(12, window.innerWidth - 240);
  const maxTop = Math.max(12, window.innerHeight - 220);
  menu.style.left = `${Math.min(x, maxLeft)}px`;
  menu.style.top = `${Math.min(y, maxTop)}px`;

  menu.querySelectorAll("[data-ctx-act]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const act = btn.getAttribute("data-ctx-act");
      _closeWbContextMenu();
      if (act === "RENAME") {
        wbState.inlineTool = { mode: "RENAME", targetCellId: cellId, autoFocus: true };
      } else if (act === "SPLIT") {
        wbState.inlineTool = { mode: "SPLIT", targetCellId: cellId };
      } else if (act === "RESIZE") {
        wbState.inlineTool = { mode: "RESIZE", targetCellId: cellId };
      } else if (act === "DEADLINE") {
        wbState.inlineTool = { mode: "DEADLINE", targetCellId: cellId };
      } else if (act === "MERGE") {
        wbState.inlineTool = { mode: "MERGE", targetCellId: cellId };
      } else if (act === "DELETE") {
        wbState.trayCells = wbState.trayCells.filter((c) => c.cell_id !== cellId);
        wbState.selectedTrayIds.delete(cellId);
      }
      _renderWorkbench(root, modal, callbacks);
    });
  });
}

function _wireWorkbenchEvents(root, modal, callbacks) {
  const closeWb = () => {
    _closeWbContextMenu();
    modal._cleanupClick?.();
    modal._cleanupClick = null;
    modal.classList.remove("open");
  };

  root.querySelector("#btnWbCloseTop")?.addEventListener("click", closeWb);
  root.querySelector("#btnWbCancel")?.addEventListener("click", closeWb);
  root.querySelector("#btnWbPrevWindow")?.addEventListener("click", () => {
    wbState.windowStartDay = Math.max(0, (wbState.windowStartDay || 0) - 2);
    _renderWorkbench(root, modal, callbacks);
  });
  root.querySelector("#btnWbNextWindow")?.addEventListener("click", () => {
    wbState.windowStartDay = Math.min(7, (wbState.windowStartDay || 0) + 2);
    _renderWorkbench(root, modal, callbacks);
  });
  root.querySelector("#chkWbShowSleep")?.addEventListener("change", (e) => {
    wbState.showSleep = Boolean(e.target.checked);
    _renderWorkbench(root, modal, callbacks);
  });

  let activeWbDrag = null;
  const clearWbGhosts = () => root.querySelectorAll(".wb-snap-ghost").forEach((g) => g.remove());

  // Inline pin toggle & rename buttons on Left Calendar blocks -> Highlight Lock / Rename
  root.querySelectorAll("[data-wb-rename-block]").forEach((btn) => {
    btn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      const bid = btn.getAttribute("data-wb-rename-block");
      if (!bid) return;
      wbState.inlineTool = { mode: "RENAME", targetBlockId: bid, autoFocus: true };
      _renderWorkbench(root, modal, callbacks);
    });
  });

  root.querySelectorAll("[data-wb-pin-btn]").forEach((btn) => {
    btn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      const bid = btn.getAttribute("data-wb-pin-btn");
      if (!bid) return;
      if (wbState.highlightedIds.has(bid)) wbState.highlightedIds.delete(bid);
      else wbState.highlightedIds.add(bid);
      _renderWorkbench(root, modal, callbacks);
    });
  });

  root.querySelectorAll("[data-wb-cal-block]").forEach((blkEl) => {
    const bid = blkEl.getAttribute("data-wb-cal-block");
    const durMin = Math.max(15, Number(blkEl.getAttribute("data-wb-dur-min")) || 60);
    blkEl.addEventListener("contextmenu", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      if (wbState.highlightedIds.has(bid)) {
        wbState.highlightedIds.delete(bid);
      } else {
        wbState.highlightedIds.add(bid);
      }
      _renderWorkbench(root, modal, callbacks);
    });
    blkEl.addEventListener("dragstart", (ev) => {
      activeWbDrag = { source: "CALENDAR", id: bid, durationMin: durMin };
      blkEl.classList.add("is-dragging-wb-block");
      ev.dataTransfer.setData("application/json", JSON.stringify({ source: "CALENDAR", id: bid }));
      ev.dataTransfer.effectAllowed = "move";
    });
    blkEl.addEventListener("dragend", () => {
      blkEl.classList.remove("is-dragging-wb-block");
      clearWbGhosts();
      activeWbDrag = null;
    });
  });

  // Tray Cell checkboxes, dragstart, and Right-Click Context Menu
  root.querySelectorAll("[data-wb-select-tray]").forEach((chk) => {
    chk.addEventListener("change", (ev) => {
      const cid = chk.getAttribute("data-wb-select-tray");
      if (ev.target.checked) wbState.selectedTrayIds.add(cid);
      else wbState.selectedTrayIds.delete(cid);
      _renderWorkbench(root, modal, callbacks);
    });
  });

  root.querySelectorAll("[data-wb-tray-cell]").forEach((cellEl) => {
    const cid = cellEl.getAttribute("data-wb-tray-cell");
    cellEl.addEventListener("click", (ev) => {
      if (ev.target.closest("input, button")) return;
      if (ev.ctrlKey || ev.metaKey || ev.shiftKey) {
        if (wbState.selectedTrayIds.has(cid)) wbState.selectedTrayIds.delete(cid);
        else wbState.selectedTrayIds.add(cid);
        _renderWorkbench(root, modal, callbacks);
      }
    });
    cellEl.addEventListener("dragstart", (ev) => {
      const tc = wbState.trayCells.find((c) => c.cell_id === cid);
      activeWbDrag = { source: "TRAY", id: cid, durationMin: Math.max(15, Number(tc?.duration_min) || 60) };
      cellEl.classList.add("is-dragging-wb-block");
      ev.dataTransfer.setData("application/json", JSON.stringify({ source: "TRAY", id: cid }));
      ev.dataTransfer.effectAllowed = "move";
    });
    cellEl.addEventListener("dragend", () => {
      cellEl.classList.remove("is-dragging-wb-block");
      clearWbGhosts();
      activeWbDrag = null;
    });
    cellEl.addEventListener("contextmenu", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      _openTrayCellContextMenu(ev.clientX, ev.clientY, cid, root, modal, callbacks);
    });
  });

  root.querySelectorAll("[data-wb-rename-cell]").forEach((btn) => {
    btn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      const cid = btn.getAttribute("data-wb-rename-cell");
      if (!cid) return;
      wbState.inlineTool = { mode: "RENAME", targetCellId: cid, autoFocus: true };
      _renderWorkbench(root, modal, callbacks);
    });
  });

  root.querySelectorAll("[data-wb-cell-menu-btn]").forEach((btn) => {
    btn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      const cid = btn.getAttribute("data-wb-cell-menu-btn");
      const rect = btn.getBoundingClientRect();
      _openTrayCellContextMenu(rect.left, rect.bottom + 4, cid, root, modal, callbacks);
    });
  });

  // Add new blank cell & Merge button
  root.querySelector("#btnWbAddBlankCell")?.addEventListener("click", () => {
    const newId = `CELL_${Math.random().toString(36).slice(2, 7).toUpperCase()}`;
    wbState.trayCells.push({
      cell_id: newId,
      task_id: `TASK_${newId}`,
      title: `Công việc mới #${wbState.trayCells.length + 1}`,
      duration_min: 60,
      category: "ASSIGNMENT",
      priority: 3,
      cognitive_load: 2,
      deadline_day: null,
      deadline_time: "23:59",
      due: _defaultRollingDueIso(wbState.commitments, wbState.windowStartDay || 0),
    });
    wbState.inlineTool = { mode: "RENAME", targetCellId: newId, showDurQuick: true, autoFocus: true };
    _renderWorkbench(root, modal, callbacks);
  });

  root.querySelector("#btnWbOpenFixedTool")?.addEventListener("click", () => {
    wbState.inlineTool = wbState.inlineTool?.mode === "FIXED" ? null : { mode: "FIXED" };
    _renderWorkbench(root, modal, callbacks);
  });

  root.querySelector("#btnWbOpenHabitTool")?.addEventListener("click", () => {
    wbState.inlineTool = wbState.inlineTool?.mode === "HABIT" ? null : { mode: "HABIT" };
    _renderWorkbench(root, modal, callbacks);
  });

  const _evictCollidingBlocksToTray = () => {
    const movedBack = [];
    const sleepSegs = getSleepSegmentsForDay(wbState.commitments?.sleep_schedule);
    const wakeSegs = getWakeBufferSegmentsForDay(wbState.commitments?.sleep_schedule);
    const kept = [];
    for (const blk of wbState.scheduledBlocks || []) {
      const dIdx = slotToDayIndex(blk.start_slot);
      const bStartMin = slotToMinuteInDay(blk.start_slot);
      const bDurMin = snap15(blk.duration_min || (blk.end_slot - blk.start_slot) * 15);
      const bEndMin = bStartMin + bDurMin;
      const fixedEvs = expandFixedEventsForDay(wbState.commitments?.fixed_events || [], dIdx >= 0 ? dIdx : ((dIdx % 7) + 7) % 7);
      const hitsSleep = sleepSegs.some((seg) => bStartMin < seg.endMin && bEndMin > seg.startMin);
      const hitsWake = wakeSegs.some((seg) => bStartMin < seg.endMin && bEndMin > seg.startMin);
      const hitsFixed = fixedEvs.some((ev) => bStartMin < ev.endMin && bEndMin > ev.startMin);
      if (hitsSleep || hitsWake || hitsFixed) {
        wbState.highlightedIds.delete(blk.block_id);
        wbState.trayCells.push({
          cell_id: `CELL_${Math.random().toString(36).slice(2, 7).toUpperCase()}`,
          task_id: blk.task_id || blk.block_id,
          title: blk.title || "Công việc",
          duration_min: bDurMin,
          category: blk.category || "ASSIGNMENT",
          priority: Number(blk.priority || 3),
          cognitive_load: Number(blk.cognitive_load || 2),
          deadline_day: blk.deadline_day || null,
          deadline_time: blk.deadline_time || "23:59",
          due: blk.due || _defaultRollingDueIso(wbState.commitments, wbState.windowStartDay || 0),
        });
        movedBack.push(blk);
      } else {
        kept.push(blk);
      }
    }
    if (movedBack.length > 0) {
      wbState.scheduledBlocks = kept;
    }
    return movedBack.length;
  };

  root.querySelector("#btnWbSaveSleep")?.addEventListener("click", () => {
    const s = root.querySelector("#inpWbSleepStart")?.value || "23:30";
    const e = root.querySelector("#inpWbSleepEnd")?.value || "06:30";
    const [sh, sm] = s.split(":").map(Number);
    const [eh, em] = e.split(":").map(Number);
    const diffMin = s === e ? 0 : ((eh * 60 + (em || 0)) - (sh * 60 + (sm || 0)) + 1440) % 1440;
    if (diffMin < 360 || diffMin > 960) {
      callbacks.onToast?.("Giờ ngủ hợp lệ phải từ 6 đến 16 tiếng mỗi đêm.", "danger");
      return;
    }
    wbState.commitments.sleep_schedule = {
      ...(wbState.commitments.sleep_schedule || {}),
      daily_start_time: s,
      daily_end_time: e,
      is_hard_lock: true,
    };
    const evicted = _evictCollidingBlocksToTray();
    wbState.inlineTool = null;
    callbacks.onToast?.(
      evicted > 0
        ? `😴 Đã đặt giờ ngủ ${s} – ${e} và đưa ${evicted} ô bị trùng về khay phải.`
        : `😴 Đã đặt giờ ngủ ${s} – ${e} trên bàn thủ công (bấm Lưu ở cuối để áp dụng).`,
      "ok"
    );
    _renderWorkbench(root, modal, callbacks);
  });

  root.querySelector("#btnWbConfirmAddFixed")?.addEventListener("click", () => {
    const title = root.querySelector("#inpWbFixedTitle")?.value.trim();
    const category = root.querySelector("#selWbFixedCat")?.value || "MEAL";
    const start_time = root.querySelector("#inpWbFixedStart")?.value || "12:00";
    const end_time = root.querySelector("#inpWbFixedEnd")?.value || "12:45";
    const days = [...root.querySelectorAll("[data-wb-fixed-day]:checked")].map((c) => c.getAttribute("data-wb-fixed-day"));
    if (!title || days.length === 0 || end_time <= start_time) {
      callbacks.onToast?.("Vui lòng nhập tên, chọn ít nhất 1 thứ và giờ kết thúc sau giờ bắt đầu.", "warn");
      return;
    }
    const evStartMin = parseHHMMToMin(start_time);
    const evEndMin = parseHHMMToMin(end_time);
    const sleepCfg = wbState.commitments?.sleep_schedule || { daily_start_time: "23:30", daily_end_time: "06:30" };
    const hitsSleep = getSleepSegmentsForDay(sleepCfg).some((seg) => evStartMin < seg.endMin && evEndMin > seg.startMin);
    if (hitsSleep) {
      callbacks.onToast?.(
        `⏰ Khung giờ ${start_time}–${end_time} bị trùng với giờ ngủ cố định (${sleepCfg.daily_start_time || "23:30"}–${sleepCfg.daily_end_time || "06:30"}).`,
        "danger"
      );
      return;
    }
    const day_of_week = days.length === 7 ? "ALL" : days.length === 1 ? days[0] : days;
    wbState.commitments.fixed_events = [
      ...(wbState.commitments.fixed_events || []),
      { event_id: `FE_${Date.now().toString().slice(-5)}`, title, category, start_time, end_time, day_of_week },
    ];
    const evicted = _evictCollidingBlocksToTray();
    wbState.inlineTool = null;
    callbacks.onToast?.(
      evicted > 0
        ? `📌 Đã thêm "${title}" và đưa ${evicted} ô bị trùng về khay phải để xếp lại.`
        : `📌 Đã thêm "${title}" lên lịch bên trái!`,
      "ok"
    );
    _renderWorkbench(root, modal, callbacks);
  });

  root.querySelector("#btnWbConfirmAddHabit")?.addEventListener("click", () => {
    const name = root.querySelector("#inpWbHabitName")?.value.trim();
    if (!name) {
      callbacks.onToast?.("Vui lòng nhập tên thói quen.", "warn");
      return;
    }
    const preferred_window = root.querySelector("#selWbHabitWin")?.value || "EVENING";
    const frequency_per_week = Math.max(1, Math.min(7, Number(root.querySelector("#inpWbHabitFreq")?.value || 7)));
    const duration_min = snap15(root.querySelector("#inpWbHabitDur")?.value || 30);
    const habit_id = `HABIT_${Date.now().toString().slice(-4)}`;
    wbState.commitments.personal_habits = [
      ...(wbState.commitments.personal_habits || []),
      { habit_id, name, preferred_window, frequency_per_week, duration_min, category: "HABIT", cognitive_load: 1 },
    ];
    for (let occ = 1; occ <= frequency_per_week; occ++) {
      const cid = `CELL_H_${Math.random().toString(36).slice(2, 7).toUpperCase()}`;
      wbState.trayCells.unshift({
        cell_id: cid,
        task_id: frequency_per_week > 1 ? `${habit_id}_${occ}` : habit_id,
        title: frequency_per_week > 1 ? `${name} (#${occ})` : name,
        duration_min,
        category: "HABIT",
        priority: 1,
        cognitive_load: 1,
        deadline_day: null,
        deadline_time: "23:59",
        due: _defaultRollingDueIso(wbState.commitments, wbState.windowStartDay || 0),
      });
    }
    wbState.inlineTool = null;
    callbacks.onToast?.(`🔁 Đã thêm thói quen "${name}" (${frequency_per_week} buổi) vào khay!`, "ok");
    _renderWorkbench(root, modal, callbacks);
  });

  root.querySelector("#btnWbMergeSelected")?.addEventListener("click", () => {
    if (wbState.selectedTrayIds.size >= 2) {
      wbState.inlineTool = { mode: "MERGE", targetCellId: [...wbState.selectedTrayIds][0] };
      _renderWorkbench(root, modal, callbacks);
    }
  });

  // Inline Tool Actions (Split / Resize / Merge)
  root.querySelector("[data-wb-cancel-tool]")?.addEventListener("click", () => {
    wbState.inlineTool = null;
    _renderWorkbench(root, modal, callbacks);
  });

  root.querySelectorAll("[data-wb-do-split]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const k = Number(btn.getAttribute("data-wb-do-split"));
      const cid = wbState.inlineTool?.targetCellId;
      const cell = wbState.trayCells.find((c) => c.cell_id === cid);
      if (!cell || k < 2) return;
      const totalSlots = Math.max(k, Math.round(cell.duration_min / 15));
      const baseS = Math.floor(totalSlots / k);
      const remS = totalSlots % k;
      const baseTitle = String(cell.title || "Công việc").replace(/\s*\(Phần\s*\d+\/\d+\)\s*$/, "").trim();
      const splitCells = [];
      for (let i = 0; i < k; i++) {
        const partMin = (baseS + (i < remS ? 1 : 0)) * 15;
        const subId = `CELL_${Math.random().toString(36).slice(2, 7).toUpperCase()}`;
        splitCells.push({
          ...cell,
          cell_id: subId,
          task_id: `${cell.task_id}_S${i + 1}_${subId.slice(-3)}`,
          title: `${baseTitle} (Phần ${i + 1}/${k})`,
          duration_min: partMin,
        });
      }
      wbState.trayCells = wbState.trayCells.flatMap((c) => (c.cell_id === cid ? splitCells : [c]));
      wbState.selectedTrayIds.delete(cid);
      wbState.inlineTool = null;
      _renderWorkbench(root, modal, callbacks);
    });
  });

  const _applyWbRename = () => {
    const rawName = root.querySelector("#inpWbRenameTitle")?.value.trim();
    if (!rawName) return;
    const it = wbState.inlineTool || {};
    const applySplitSafeTitle = (origTitle, nextBase) => {
      const mPart = String(origTitle || "").match(/\s*(\(Phần\s*\d+\/\d+\))\s*$/);
      return mPart ? `${nextBase} ${mPart[1]}` : nextBase;
    };
    if (it.targetCellId) {
      const cell = wbState.trayCells.find((c) => c.cell_id === it.targetCellId);
      if (cell) {
        cell.title = applySplitSafeTitle(cell.title, rawName);
      }
    } else if (it.targetBlockId) {
      const blk = wbState.scheduledBlocks.find((b) => b.block_id === it.targetBlockId);
      if (blk) {
        const targetTid = String(blk.task_id || "");
        blk.title = applySplitSafeTitle(blk.title, rawName);
        if (targetTid) {
          for (const sib of wbState.scheduledBlocks) {
            if (String(sib.task_id || "") === targetTid) {
              sib.title = applySplitSafeTitle(sib.title, rawName);
            }
          }
          for (const tc of wbState.trayCells) {
            if (String(tc.task_id || "") === targetTid) {
              tc.title = applySplitSafeTitle(tc.title, rawName);
            }
          }
        }
      }
    }
    wbState.inlineTool = null;
    _renderWorkbench(root, modal, callbacks);
  };
  root.querySelector("#btnWbSaveRename")?.addEventListener("click", _applyWbRename);
  root.querySelector("#inpWbRenameTitle")?.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter") {
      ev.preventDefault();
      _applyWbRename();
    } else if (ev.key === "Escape") {
      ev.preventDefault();
      wbState.inlineTool = null;
      _renderWorkbench(root, modal, callbacks);
    }
  });

  const applyDur = (mins) => {
    const cid = wbState.inlineTool?.targetCellId;
    const cell = wbState.trayCells.find((c) => c.cell_id === cid);
    if (!cell) return;
    if (wbState.inlineTool?.mode === "RENAME") {
      const typed = root.querySelector("#inpWbRenameTitle")?.value.trim();
      if (typed) cell.title = typed;
      cell.duration_min = snap15(mins);
      wbState.inlineTool.autoFocus = true;
      _renderWorkbench(root, modal, callbacks);
      return;
    }
    cell.duration_min = snap15(mins);
    wbState.inlineTool = null;
    _renderWorkbench(root, modal, callbacks);
  };
  root.querySelectorAll("[data-wb-quick-dur]").forEach((btn) => {
    btn.addEventListener("click", () => applyDur(Number(btn.getAttribute("data-wb-quick-dur"))));
  });
  root.querySelector("#btnWbApplyCustomDur")?.addEventListener("click", () => {
    const v = root.querySelector("#inpWbCustomDur")?.value;
    applyDur(v);
  });

  root.querySelector("#btnWbSaveDeadline")?.addEventListener("click", () => {
    const cid = wbState.inlineTool?.targetCellId;
    const cell = wbState.trayCells.find((c) => c.cell_id === cid);
    if (!cell) return;
    const dVal = root.querySelector("#inpWbDueDate")?.value;
    const tVal = root.querySelector("#inpWbDueTime")?.value || "23:59";
    if (dVal) {
      const candidateIso = `${dVal}T${tVal}:00+07:00`;
      if (new Date(candidateIso).getTime() <= Date.now()) {
        callbacks.onToast?.("⚠️ Hạn chót phải nằm sau thời điểm hiện tại. Vui lòng chọn lại ngày/giờ nhé!", "warn");
        return;
      }
      cell.due = candidateIso;
      cell.deadline_day = null;
    }
    wbState.inlineTool = null;
    _renderWorkbench(root, modal, callbacks);
  });

  root.querySelector("#btnWbConfirmMerge")?.addEventListener("click", () => {
    const chosen = wbState.trayCells.filter((c) => wbState.selectedTrayIds.has(c.cell_id));
    if (chosen.length < 2) return;
    const rawTitle = root.querySelector("#inpWbMergeTitle")?.value.trim();
    const newTitle = rawTitle || chosen.map((c) => c.title).slice(0, 2).join(" + ");
    const mrgDateVal = root.querySelector("#inpWbMergeDueDate")?.value;
    const earliestDue = chosen.map((c) => c.due).filter(Boolean).sort()[0] || _defaultRollingDueIso(wbState.commitments, wbState.windowStartDay || 0);
    const finalDue = mrgDateVal ? `${mrgDateVal}T23:59:00+07:00` : earliestDue;
    const sumMin = snap15(chosen.reduce((acc, c) => acc + Number(c.duration_min || 30), 0));
    const mrgId = `CELL_${Math.random().toString(36).slice(2, 7).toUpperCase()}`;
    const mergedCell = {
      cell_id: mrgId,
      task_id: `TASK_MRG_${mrgId.slice(-5)}`,
      title: newTitle,
      duration_min: sumMin,
      category: chosen[0].category || "ASSIGNMENT",
      priority: Math.max(...chosen.map((c) => Number(c.priority || 3))),
      cognitive_load: Math.max(...chosen.map((c) => Number(c.cognitive_load || 2))),
      deadline_day: null,
      deadline_time: "23:59",
      due: finalDue,
    };
    wbState.trayCells = [
      ...wbState.trayCells.filter((c) => !wbState.selectedTrayIds.has(c.cell_id)),
      mergedCell,
    ];
    wbState.selectedTrayIds.clear();
    wbState.inlineTool = null;
    _renderWorkbench(root, modal, callbacks);
  });

  // Drag-Drop onto Left Calendar Columns (15-min snap + ghost preview + Q3 collision red flash / solver repack)
  const wbPxPerMin = WB_HOUR_HEIGHT / 60;
  root.querySelectorAll(".wb-day-col[data-wb-day]").forEach((dayCol) => {
    dayCol.addEventListener("dragover", (ev) => {
      ev.preventDefault();
      dayCol.classList.add("is-drag-target");
      const startHour = Number(dayCol.getAttribute("data-wb-start-hour") || 6);
      const slotOfDay = computePointerQuarterSlot(ev.clientY, dayCol.getBoundingClientRect(), startHour, wbPxPerMin);
      const snappedMin = Math.min(23 * 60 + 45, Math.max(startHour * 60, slotOfDay * 15));
      const durMin = activeWbDrag?.durationMin || 60;
      let ghost = dayCol.querySelector(".wb-snap-ghost");
      if (!ghost) {
        clearWbGhosts();
        ghost = document.createElement("div");
        ghost.className = "wb-snap-ghost";
        dayCol.appendChild(ghost);
      }
      ghost.style.top = `${Math.max(0, (snappedMin - startHour * 60) * wbPxPerMin)}px`;
      ghost.style.height = `${Math.max(20, durMin * wbPxPerMin - 2)}px`;
      ghost.classList.toggle("is-blocked", snappedMin + durMin > 1440);
      ghost.textContent =
        snappedMin + durMin > 1440
          ? `🚫 Tràn qua 24:00 (${minToHHMM(snappedMin)}+${durMin}p)`
          : `📌 ${minToHHMM(snappedMin)}–${minToHHMM(Math.min(1440, snappedMin + durMin))}`;
    });
    dayCol.addEventListener("dragleave", (ev) => {
      if (!dayCol.contains(ev.relatedTarget)) {
        dayCol.classList.remove("is-drag-target");
        dayCol.querySelector(".wb-snap-ghost")?.remove();
      }
    });
    dayCol.addEventListener("drop", async (ev) => {
      ev.preventDefault();
      dayCol.classList.remove("is-drag-target");
      clearWbGhosts();
      const dragSnapshot = activeWbDrag;
      const draggedDurHint = Number(dragSnapshot?.durationMin || 0);
      activeWbDrag = null;
      let dragData = null;
      try {
        const rawJson = ev.dataTransfer?.getData("application/json");
        if (rawJson) dragData = JSON.parse(rawJson);
      } catch {
        dragData = null;
      }
      if (!dragData?.id && dragSnapshot?.id) {
        dragData = { source: dragSnapshot.source, id: dragSnapshot.id };
      }
      if (!dragData?.id) return;

      const dayIdx = Number(dayCol.getAttribute("data-wb-day"));
      const startHour = Number(dayCol.getAttribute("data-wb-start-hour") || 6);
      const slotOfDay = computePointerQuarterSlot(ev.clientY, dayCol.getBoundingClientRect(), startHour, wbPxPerMin);
      const snappedMinInDay = Math.min(23 * 60 + 45, Math.max(startHour * 60, slotOfDay * 15));
      const matchedItem =
        dragData.source === "TRAY"
          ? wbState.trayCells.find((c) => c.cell_id === dragData.id)
          : wbState.scheduledBlocks.find((b) => b.block_id === dragData.id);
      const itemDurMin = Math.max(15, Number(matchedItem?.duration_min || draggedDurHint || 30));
      if (snappedMinInDay + itemDurMin > 1440) {
        dayCol.classList.remove("flash-collision-red");
        void dayCol.offsetWidth;
        dayCol.classList.add("flash-collision-red");
        window.setTimeout(() => dayCol.classList.remove("flash-collision-red"), 1600);
        callbacks.onToast?.("🚫 Khung giờ vượt quá 24:00 cuối ngày. Hãy thả sớm hơn nhé!", "danger");
        return;
      }
      const startHHMM = minToHHMM(snappedMinInDay);
      const dayEn = dayIdx >= 7 ? `Next ${WEEKDAYS_EN[dayIdx % 7]}` : WEEKDAYS_EN[dayIdx % 7];
      // Ensure cell's rolling deadline covers the explicitly dropped day (`Q6`)
      const dropDayDateIso = fmtISODate(addDays(parseWeekStartDate(wbState.commitments?.planning_week_start), dayIdx));
      let prevTrayDue = null;
      if (dragData.source === "TRAY") {
        const tc = wbState.trayCells.find((c) => c.cell_id === dragData.id);
        if (tc && (!tc.due || String(tc.due).slice(0, 10) < dropDayDateIso)) {
          prevTrayDue = { tc, due: tc.due, deadline_day: tc.deadline_day };
          tc.due = `${dropDayDateIso}T23:59:00+07:00`;
          tc.deadline_day = null;
        }
      }

      try {
        const res = await api.workbenchDropPlace({
          commitments: wbState.commitments,
          scheduled_blocks: wbState.scheduledBlocks,
          tray_cells: wbState.trayCells,
          highlighted_ids: [...wbState.highlightedIds],
          source_type: dragData.source,
          item_id: dragData.id,
          day: dayEn,
          start_time: startHHMM,
          algorithm: state.activeSolver || "SCORED_GREEDY",
        });

        if (!res.ok && res.collision) {
          if (prevTrayDue) {
            prevTrayDue.tc.due = prevTrayDue.due;
            prevTrayDue.tc.deadline_day = prevTrayDue.deadline_day;
          }
          callbacks.onToast?.(`🚫 ${res.collision.reason_vi}`, "danger");
          _flashCollisionElement(root, res.collision);
          return;
        }

        const prevScroll = root.querySelector("#wbLeftCalScroll")?.scrollTop || 0;
        const winStart = wbState.windowStartDay || 0;
        const prevInWindowIds = new Set(
          (wbState.scheduledBlocks || [])
            .filter((b) => {
              const d = slotToDayIndex(b.start_slot);
              return d >= winStart && d < winStart + 7;
            })
            .map((b) => b.block_id)
        );
        const prevTrayIds = new Set((wbState.trayCells || []).map((c) => c.cell_id));
        wbState.scheduledBlocks = res.scheduled_blocks || [];
        wbState.trayCells = res.tray_cells || [];
        wbState.highlightedIds = new Set(res.highlighted_ids || []);
        wbState.selectedTrayIds.delete(dragData.id);
        _renderWorkbench(root, modal, callbacks);
        const nextScroll = root.querySelector("#wbLeftCalScroll");
        if (nextScroll) nextScroll.scrollTop = prevScroll;

        const overflowedCells = (wbState.trayCells || []).filter(
          (c) => c.cell_id !== dragData.id && !prevTrayIds.has(c.cell_id)
        );
        if (overflowedCells.length > 0) {
          const names = overflowedCells.slice(0, 2).map((c) => c.title).join(", ");
          callbacks.onToast?.(
            `⚠️ Hết giờ trống trên lịch nên "${names}" đã được chuyển sang Khay bên phải để không bị mất.`,
            "warn"
          );
        } else {
          const outOfWindowRelocs = (wbState.scheduledBlocks || []).filter((b) => {
            if (!prevInWindowIds.has(b.block_id) || b.block_id === res.placed_block_id) return false;
            const dIdx = slotToDayIndex(b.start_slot);
            return dIdx < winStart || dIdx >= winStart + 7;
          });
          if (outOfWindowRelocs.length > 0) {
            const firstReloc = outOfWindowRelocs[0];
            const dIdx = slotToDayIndex(firstReloc.start_slot);
            const dt = addDays(parseWeekStartDate(wbState.commitments?.planning_week_start), dIdx);
            const extra = outOfWindowRelocs.length > 1 ? ` (và ${outOfWindowRelocs.length - 1} ô khác)` : "";
            callbacks.onToast?.(
              `📅 Ô "${firstReloc.title}"${extra} đã dời sang ${WEEKDAYS_VI_SHORT[dIdx % 7]} ${fmtDDMM(dt)} ${firstReloc.start_time || ""}. Dùng nút ◀/▶ để xem.`,
              "ok"
            );
          }
        }
      } catch (err) {
        if (prevTrayDue) {
          prevTrayDue.tc.due = prevTrayDue.due;
          prevTrayDue.tc.deadline_day = prevTrayDue.deadline_day;
        }
        callbacks.onToast?.(`Lỗi xếp ô vào lịch: ${err.message}`, "danger");
      }
    });
  });

  // Drag-Drop BACK from Left Calendar -> Right Tray (Line 10)
  const trayZone = root.querySelector("#wbRightTrayDropzone");
  trayZone?.addEventListener("dragover", (ev) => {
    ev.preventDefault();
    trayZone.classList.add("is-drop-hover");
  });
  trayZone?.addEventListener("dragleave", () => trayZone.classList.remove("is-drop-hover"));
  trayZone?.addEventListener("drop", (ev) => {
    ev.preventDefault();
    trayZone.classList.remove("is-drop-hover");
    const dragSnapshot = activeWbDrag;
    activeWbDrag = null;
    let dragData = null;
    try {
      const rawJson = ev.dataTransfer?.getData("application/json");
      if (rawJson) dragData = JSON.parse(rawJson);
    } catch {
      dragData = null;
    }
    if (!dragData?.id && dragSnapshot?.id) {
      dragData = { source: dragSnapshot.source, id: dragSnapshot.id };
    }
    if (dragData?.source !== "CALENDAR" || !dragData.id) return;
    const blk = wbState.scheduledBlocks.find((b) => b.block_id === dragData.id);
    if (!blk) return;

    wbState.scheduledBlocks = wbState.scheduledBlocks.filter((b) => b.block_id !== dragData.id);
    wbState.highlightedIds.delete(dragData.id);
    wbState.trayCells.push({
      cell_id: `CELL_${Math.random().toString(36).slice(2, 7).toUpperCase()}`,
      task_id: blk.task_id || dragData.id,
      title: blk.title || "Công việc",
      duration_min: snap15(blk.duration_min || (blk.end_slot - blk.start_slot) * 15),
      category: blk.category || "ASSIGNMENT",
      priority: Number(blk.priority || 3),
      cognitive_load: Number(blk.cognitive_load || 2),
      deadline_day: blk.deadline_day || null,
      deadline_time: blk.deadline_time || "23:59",
      due: blk.due || null,
    });
    _renderWorkbench(root, modal, callbacks);
  });

  // Direct Tool Mini-Chat & Auto-Place Remaining
  const runMiniChatCommand = async (promptText) => {
    const clean = String(promptText || "").trim();
    if (!clean || wbState.busy) return;
    wbState.miniChat.push({ role: "user", text: clean });
    wbState.busy = true;
    _renderWorkbench(root, modal, callbacks);

    try {
      const res = await api.workbenchChatTool({
        prompt: clean,
        commitments: wbState.commitments,
        scheduled_blocks: wbState.scheduledBlocks,
        tray_cells: wbState.trayCells,
        highlighted_ids: [...wbState.highlightedIds],
        selected_tray_ids: [...wbState.selectedTrayIds],
        algorithm: state.activeSolver || "SCORED_GREEDY",
      });
      wbState.scheduledBlocks = res.scheduled_blocks || wbState.scheduledBlocks;
      wbState.trayCells = res.tray_cells || wbState.trayCells;
      wbState.selectedTrayIds = new Set(
        [...wbState.selectedTrayIds].filter((id) => wbState.trayCells.some((c) => c.cell_id === id))
      );
      wbState.highlightedIds = new Set(res.highlighted_ids || []);
      wbState.miniChat.push({ role: "ai", text: res.reply_vi || "Đã thực hiện." });
      wbState.busy = false;
      _renderWorkbench(root, modal, callbacks);
      if (res.collision) {
        _flashCollisionElement(root, res.collision);
      }
    } catch (err) {
      wbState.busy = false;
      wbState.miniChat.push({ role: "ai", text: `Lỗi thực thi công cụ: ${err.message}` });
      _renderWorkbench(root, modal, callbacks);
    }
  };

  root.querySelector("#frmWbMiniChat")?.addEventListener("submit", (ev) => {
    ev.preventDefault();
    const inp = root.querySelector("#inpWbMiniChat");
    const val = inp?.value || "";
    if (inp) inp.value = "";
    runMiniChatCommand(val);
  });

  root.querySelector("#btnWbAutoPlaceRemaining")?.addEventListener("click", () => {
    runMiniChatCommand("Xếp tự động hết các ô bên phải vào lịch");
  });

  // SAVE button -> Commit draft blocks, consolidated tasks, & highlighted pinnedBlocks to live workspace!
  root.querySelector("#btnWbSaveCommit")?.addEventListener("click", () => {
    // Reconstruct clean Task array from placed blocks (grouped by task_id, or standalone units)
    const tasksByTid = new Map();
    const origTaskMap = new Map((state.tasks || []).map((t) => [t.task_id, t]));
    const origBlocksDurByTid = new Map();
    for (const ob of state.currentSchedule?.blocks || []) {
      const otid = String(ob.task_id || "");
      if (!otid) continue;
      const odur = snap15(ob.duration_min || (ob.end_slot - ob.start_slot) * 15);
      origBlocksDurByTid.set(otid, (origBlocksDurByTid.get(otid) || 0) + odur);
    }

    // Group placed blocks by task_id sorted by start_slot so chunk_index / total_chunks are always valid & 1-based
    const blocksByTid = new Map();
    for (const blk of wbState.scheduledBlocks) {
      const tid = String(blk.task_id || blk.block_id);
      if (!blocksByTid.has(tid)) blocksByTid.set(tid, []);
      blocksByTid.get(tid).push(blk);
    }
    const normalizedBlocks = [];
    for (const [tid, grp] of blocksByTid.entries()) {
      grp.sort((a, b) => Number(a.start_slot || 0) - Number(b.start_slot || 0));
      const totalChunks = grp.length;
      grp.forEach((b, idx) => {
        normalizedBlocks.push({
          ...b,
          task_id: tid,
          chunk_index: idx + 1,
          total_chunks: totalChunks,
          state: wbState.highlightedIds.has(b.block_id) ? "PINNED" : "ACCEPTED",
        });
      });
    }
    normalizedBlocks.sort((a, b) => Number(a.start_slot || 0) - Number(b.start_slot || 0));

    const profileHabits = Array.isArray(wbState.commitments?.personal_habits)
      ? wbState.commitments.personal_habits
      : [];
    const isProfileHabitTid = (tid, category) =>
      String(category || "").toUpperCase() === "HABIT" &&
      profileHabits.some((h) => {
        const hid = String(h?.habit_id || "");
        return Boolean(hid) && (tid === hid || (tid.startsWith(`${hid}_`) && /^\d+$/.test(tid.slice(hid.length + 1))));
      });

    for (const blk of normalizedBlocks) {
      const tid = String(blk.task_id || blk.block_id);
      const dur = snap15(blk.duration_min || (blk.end_slot - blk.start_slot) * 15);
      const orig = origTaskMap.get(tid) || null;
      if (!orig && isProfileHabitTid(tid, blk.category)) continue;
      if (!tasksByTid.has(tid)) {
        tasksByTid.set(tid, {
          ...(orig || {}),
          task_id: tid,
          title: String(blk.title || orig?.title || tid).replace(/\s*\(Phần\s*\d+\/\d+\)\s*$/, ""),
          duration_min: dur,
          category: blk.category || orig?.category || "ASSIGNMENT",
          priority: Number(blk.priority || orig?.priority || 3),
          cognitive_load: Number(blk.cognitive_load || orig?.cognitive_load || 2),
          deadline_day: blk.deadline_day ?? orig?.deadline_day ?? null,
          deadline_time: blk.deadline_time || orig?.deadline_time || "23:59",
          due: blk.due ?? orig?.due ?? null,
          buffer_mode: "NONE",
          buffer_multiplier: 1.0,
          _wb_total_dur: dur,
          _wb_orig_ref: orig,
        });
      } else {
        const cur = tasksByTid.get(tid);
        cur.duration_min = snap15(cur.duration_min + dur);
        cur._wb_total_dur = cur.duration_min;
        cur.is_splittable = true;
        if (blk.due && (!cur.due || String(blk.due) > String(cur.due))) {
          cur.due = blk.due;
          cur.deadline_day = null;
        }
      }
    }

    // Conserve any unplaced tray items so saving never discards user work
    const unplacedTasks = [];
    for (const tc of wbState.trayCells || []) {
      const tid = String(tc.task_id || tc.cell_id);
      const dur = snap15(tc.duration_min || 60);
      const orig = origTaskMap.get(tid) || null;
      if (!orig && isProfileHabitTid(tid, tc.category)) continue;
      if (!tasksByTid.has(tid)) {
        tasksByTid.set(tid, {
          ...(orig || {}),
          task_id: tid,
          title: String(tc.title || orig?.title || tid),
          duration_min: dur,
          category: tc.category || orig?.category || "ASSIGNMENT",
          priority: Number(tc.priority || orig?.priority || 3),
          cognitive_load: Number(tc.cognitive_load || orig?.cognitive_load || 2),
          deadline_day: tc.deadline_day ?? orig?.deadline_day ?? null,
          deadline_time: tc.deadline_time || orig?.deadline_time || "23:59",
          due: tc.due ?? orig?.due ?? null,
          buffer_mode: "NONE",
          buffer_multiplier: 1.0,
          _wb_total_dur: dur,
          _wb_orig_ref: orig,
        });
      } else {
        const cur = tasksByTid.get(tid);
        cur.duration_min = snap15(cur.duration_min + dur);
        cur._wb_total_dur = cur.duration_min;
        cur.is_splittable = true;
      }
      unplacedTasks.push({
        task_id: tid,
        title: String(tc.title || orig?.title || tid),
        duration_min: dur,
        category: tc.category || orig?.category || "ASSIGNMENT",
        deadline_day: tc.deadline_day ?? orig?.deadline_day ?? null,
        deadline_time: tc.deadline_time || orig?.deadline_time || "23:59",
        reason: "Chưa kéo lên lịch trong Bàn xếp thủ công",
        reason_code: "TRAY_UNPLACED",
      });
    }

    // Prevent double-buffering: if task duration matches original scheduled buffered duration,
    // restore original base duration + buffer settings; otherwise keep exact manual duration with NONE.
    const cleanTasks = [...tasksByTid.values()].map((t) => {
      const orig = t._wb_orig_ref;
      const totalDur = t._wb_total_dur;
      delete t._wb_orig_ref;
      delete t._wb_total_dur;
      if (orig && origBlocksDurByTid.get(t.task_id) === totalDur) {
        t.duration_min = Number(orig.duration_min || totalDur);
        t.buffer_mode = orig.buffer_mode || wbState.commitments?.buffer_mode || "HABIT";
        t.buffer_multiplier = Number(orig.buffer_multiplier || 1.0);
      }
      return t;
    });

    const finalPinned = normalizedBlocks
      .filter((b) => wbState.highlightedIds.has(b.block_id))
      .map((b) => ({ ...b, state: "PINNED" }));

    closeWb();
    callbacks.onSaveManualWorkbench?.({
      msgId: wbState.msgId,
      commitments: wbState.commitments,
      tasks: cleanTasks,
      pinnedBlocks: finalPinned,
      blocks: normalizedBlocks,
      unplacedTasks,
      resolvedPastBlockId: wbState.resolvedPastBlockId || null,
    });
  });
}
