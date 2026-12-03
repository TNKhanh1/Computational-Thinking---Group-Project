/**
 * View 1: Clean User-First Daily / Weekly Timeline Calendar (1 / 3 / 5 / 7 days),
 * Smooth Live Transitions when edited by the Right Copilot,
 * Past-Time Warnings & Red Deadlock Alerts,
 * and Hidden Parameter Debug Badges when Developer Mode is active.
 */

import {
  buildSlotOccupancyMasks,
  computeDayOverlapLanes,
  computePointerQuarterSlot,
  evaluateSnapPlacement,
} from "./calendar-layout-and-snap.js";
import { state } from "./state.js";
import {
  CATEGORY_LABELS,
  WEEKDAYS_EN,
  WEEKDAYS_VI_FULL,
  WEEKDAYS_VI_SHORT,
  addDays,
  computeBufferPreview,
  computeVisibleCalendarHourRange,
  esc,
  expandFixedEventsForDay,
  fmtDDMM,
  fmtDDMMYYYY,
  formatDeadlineCountdown,
  getEnergyForHour,
  getSleepSegmentsForDay,
  getWakeBufferSegmentsForDay,
  minToHHMM,
  parseWeekStartDate,
  resolveNowDayOffset,
  resolveNowExactMinute,
  resolveNowSlot,
  slotToDayIndex,
  slotToMinuteInDay,
} from "./utils.js";

const HOUR_HEIGHT = 58; // px per hour (matches .cal-hour-slot)

export function renderCalendarView(container, callbacks) {
  if (!container) return;
  const schedule = state.currentSchedule;
  const blocks = state.overloadPreview?.blocks || schedule?.blocks || [];
  const maxBlockDay = blocks.reduce((mx, b) => Math.max(mx, slotToDayIndex(b?.start_slot)), -1);
  const horizonDays = Math.max(
    7,
    Math.min(14, Math.max(Number(state.commitments.horizon_days) || 7, maxBlockDay >= 7 ? 14 : 7))
  );
  const wsDate = parseWeekStartDate(state.commitments.planning_week_start);
  const nowSlot = resolveNowSlot(state.commitments);
  const rawNowDayOffset = resolveNowDayOffset(state.commitments);
  const todayDayIdx = rawNowDayOffset !== null ? rawNowDayOffset : slotToDayIndex(nowSlot);
  const nowMinInDay = resolveNowExactMinute(state.commitments);

  const isNarrow = window.innerWidth < 768;
  const requestedDays = Number(state.visibleDaysCount) || 7;
  const visibleCount = isNarrow ? Math.min(requestedDays, requestedDays === 1 ? 1 : 3) : requestedDays;

  const maxStart = horizonDays - 1;
  if (state.scrubberStartDay > maxStart) state.scrubberStartDay = maxStart;
  if (state.scrubberStartDay < 0) state.scrubberStartDay = 0;

  const viewWeekOffset = Number(state.viewWeekOffset) || 0;
  const startDay = viewWeekOffset !== 0 ? viewWeekOffset * 7 : state.scrubberStartDay;
  const inPlan = (d) => d >= 0 && d < horizonDays;
  const wd = (d) => ((d % 7) + 7) % 7;
  const dayIndices = [];
  for (let i = 0; i < visibleCount; i++) {
    dayIndices.push(startDay + i);
  }
  const endDay = dayIndices[dayIndices.length - 1];

  const unplaced = schedule?.unplaced_tasks || [];
  const pinnedIds = new Set((state.pinnedBlocks || []).map((b) => b.block_id));
  const taskById = new Map((state.tasks || []).map((t) => [t.task_id, t]));

  const diffAddedSet = new Set(state.lastScheduleDiff?.added || []);
  const diffMovedSet = new Set(state.lastScheduleDiff?.moved || []);
  const diffFresh = state.lastScheduleDiff?.finalizedAt && Date.now() - state.lastScheduleDiff.finalizedAt < 8000;

  const visibleOccupiedRanges = [];
  if (state.hideSleepHours) {
    const pastBlocks = state.unconfirmedPastBlocks || [];
    for (let i = 0; i < visibleCount; i++) {
      const d = startDay + i;
      for (const fe of expandFixedEventsForDay(state.commitments.fixed_events, d >= 0 ? d : wd(d))) {
        visibleOccupiedRanges.push({ startMin: fe.startMin, endMin: fe.endMin });
      }
      if (!inPlan(d)) continue;
      for (const blk of blocks) {
        if (slotToDayIndex(blk.start_slot) === d) {
          const bStartMin = slotToMinuteInDay(blk.start_slot);
          const bDurMin = Number(blk.duration_min || (blk.end_slot - blk.start_slot) * 15);
          const bEndMin = Math.min(1440, bStartMin + Math.max(15, bDurMin));
          if (bEndMin > bStartMin) {
            visibleOccupiedRanges.push({ startMin: bStartMin, endMin: bEndMin });
          }
        }
      }
      for (const pb of pastBlocks) {
        if (slotToDayIndex(pb.start_slot) === d) {
          const pStartMin = slotToMinuteInDay(pb.start_slot);
          const pDurMin = Number(pb.duration_min || (pb.end_slot - pb.start_slot) * 15);
          const pEndMin = Math.min(1440, pStartMin + Math.max(15, pDurMin));
          if (pEndMin > pStartMin) {
            visibleOccupiedRanges.push({ startMin: pStartMin, endMin: pEndMin });
          }
        }
      }
    }
  }
  const { startHour, endHour } = computeVisibleCalendarHourRange(
    state.commitments.sleep_schedule,
    state.hideSleepHours,
    visibleOccupiedRanges
  );
  const hours = [];
  for (let h = startHour; h < endHour; h++) hours.push(h);

  const todayDate = addDays(wsDate, todayDayIdx);
  const viewStartDate = addDays(wsDate, dayIndices[0]);
  const viewEndDate = addDays(wsDate, dayIndices[dayIndices.length - 1]);

  // Finalized live transition banner when updated via Copilot/Chat
  let finalizedBannerHtml = "";
  if (diffFresh && state.lastScheduleDiff?.finalizedMessage) {
    finalizedBannerHtml = `
      <div class="alert-banner ok cal-finalized-banner" id="calendarFinalizedBanner">
        <div>
          <strong>${esc(state.lastScheduleDiff.finalizedMessage)}</strong>
          ${
            diffAddedSet.size + diffMovedSet.size > 0
              ? `<span style="margin-left:8px;color:var(--p-muted);font-size:12.5px;">(${diffAddedSet.size} khối mới · ${diffMovedSet.size} khối đã chuyển chỗ)</span>`
              : ""
          }
        </div>
        <button type="button" class="btn btn-sm btn-ghost" id="btnDismissFinalized">Đã hiểu</button>
      </div>`;
  }

  // Edge Case Banner (Past-Time Warning or Red Deadlock Banner)
  let edgeBannerHtml = "";
  if (state.edgeCaseBanner && ["DEADLOCK", "PAST_TIME"].includes(state.edgeCaseBanner.type)) {
    const isDeadlock = state.edgeCaseBanner.type === "DEADLOCK";
    const bannerTitle = isDeadlock
      ? "🚨 Lịch bị kẹt / Trùng hạn chót:"
      : "⏰ Thời gian đặt lịch đã qua:";
    edgeBannerHtml = `
      <div class="alert-banner ${isDeadlock ? "danger" : "warn"}">
        <div>
          <strong>${bannerTitle}</strong>
          <span>${esc(state.edgeCaseBanner.message_vi)}</span>
        </div>
        ${isDeadlock ? `<button type="button" class="btn btn-sm btn-primary" id="btnOpenOverloadRescueFromBanner">Xem hướng gỡ rối</button>` : ""}
      </div>`;
  }

  // Overload preview notice
  let previewBannerHtml = "";
  if (state.overloadPreview) {
    previewBannerHtml = `
      <div class="alert-banner info">
        <div>
          <strong>Đang xem thử phương án gỡ rối:</strong>
          Các khối nét đứt là lịch đề xuất. Bạn có thể áp dụng hoặc hoàn tác.
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;">
          <button type="button" class="btn btn-primary btn-sm" id="btnApplyOverloadPreview">Áp dụng phương án</button>
          <button type="button" class="btn btn-sm" id="btnCancelOverloadPreview">Hoàn tác</button>
        </div>
      </div>`;
  }

  // Out-of-plan week notice
  let outOfPlanHtml = "";
  if (dayIndices.some((d) => !inPlan(d))) {
    const viewStart = addDays(wsDate, startDay);
    const planEnd = addDays(wsDate, horizonDays - 1);
    outOfPlanHtml = `
      <div class="alert-banner info out-of-plan-banner">
        <div>
          <strong>Đang xem tuần ${fmtDDMM(viewStart)} – ${fmtDDMM(addDays(viewStart, 6))}, ngoài kỳ đang lập lịch (${fmtDDMM(wsDate)} – ${fmtDDMM(planEnd)}).</strong>
          Lớp học & thói quen lặp hằng tuần vẫn hiển thị.
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;">
          <button type="button" class="btn btn-sm" id="btnBackToPlanWeek">← Về tuần đang lập lịch</button>
          <button type="button" class="btn btn-primary btn-sm" id="btnPlanViewedWeek">Lập kế hoạch cho tuần này</button>
        </div>
      </div>`;
  }

  // Informational banner when scheduled blocks exist in the plan outside the currently visible day columns
  const visibleDaySet = new Set(dayIndices);
  const offscreenBlocks = blocks.filter((b) => {
    const d = slotToDayIndex(b?.start_slot);
    return inPlan(d) && !visibleDaySet.has(d);
  });
  let offscreenBlocksHtml = "";
  if (offscreenBlocks.length > 0 && !outOfPlanHtml) {
    const offscreenDays = [...new Set(offscreenBlocks.map((b) => slotToDayIndex(b.start_slot)))].sort((a, b) => a - b);
    const firstOffDay = offscreenDays[0];
    const firstOffLabel = `${WEEKDAYS_VI_SHORT[wd(firstOffDay)]} ${fmtDDMM(addDays(wsDate, firstOffDay))}`;
    const whereTxt =
      firstOffDay >= 7 && startDay < 7
        ? "tuần sau"
        : firstOffDay < 7 && startDay >= 7
          ? "tuần này"
          : "ngày khác";
    offscreenBlocksHtml = `
      <div class="alert-banner info" id="calendarOffscreenBlocksBanner">
        <div>
          <strong>Có ${offscreenBlocks.length} phiên học được xếp ở ${whereTxt} (từ ${esc(firstOffLabel)}).</strong>
          Khung ngày bạn đang xem (${fmtDDMM(viewStartDate)} – ${fmtDDMM(viewEndDate)}) chưa hiển thị các ngày đó.
        </div>
        <button type="button" class="btn btn-primary btn-sm" id="btnJumpToOffscreenBlocks" data-jump-day="${firstOffDay}">Xem ngay →</button>
      </div>`;
  }

  const isPastDue = (u) =>
    u.reason_code === "PAST_DUE" || u.reason_code === "DEADLINE_IN_PAST" || String(u.reason || "").includes("DEADLINE_IN_PAST");
  const pastDue = unplaced.filter(isPastDue);
  const genuineUnplaced = unplaced.filter((u) => !isPastDue(u));
  const dueOf = (u) => {
    const m = String(taskById.get(u.task_id)?.due || "").match(/^(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}):(\d{2}))?/);
    return m ? { date: new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3])), time: m[4] ? `${m[4]}:${m[5]}` : "" } : null;
  };

  let pastDueHtml = "";
  if (pastDue.length > 0) {
    const dues = pastDue.map(dueOf).filter(Boolean);
    const latest = dues.length ? new Date(Math.max(...dues.map((d) => d.date.getTime()))) : null;
    const weeksBack = latest ? Math.floor((latest.getTime() - wsDate.getTime()) / (7 * 86400000)) : 0;
    const targetWs = addDays(wsDate, weeksBack * 7);
    const expanded = Boolean(state.pastDueExpanded);
    const chips = pastDue
      .map((u) => {
        const d = dueOf(u);
        return `<div class="unplaced-chip past-due-chip">
          <strong>${esc(u.title || u.task_id)}</strong>
          <span class="mono">${u.duration_min}p</span>
          <span style="color:var(--p-muted)">· hạn ${d ? `${fmtDDMM(d.date)}${d.time ? ` ${d.time}` : ""}` : esc(u.deadline || "trước tuần này")}</span>
          <span style="display:inline-flex;gap:4px;margin-left:6px;">
            <button type="button" class="btn btn-sm btn-success" data-done-unplaced-task="${esc(u.task_id)}" title="Đánh dấu công việc này đã xong">✓ Xong</button>
            <button type="button" class="btn btn-sm" data-edit-unplaced-task="${esc(u.task_id)}" title="Sửa giờ / hạn chót công việc này">✏️ Sửa</button>
            <button type="button" class="btn btn-sm btn-danger" data-del-unplaced-task="${esc(u.task_id)}" title="Xóa công việc này khỏi lịch">🗑️ Xóa</button>
          </span>
        </div>`;
      })
      .join("");
    pastDueHtml = `
      <div class="card unplaced-strip past-due-strip ${expanded ? "" : "is-collapsed"}">
        <button type="button" class="past-due-toggle" id="btnTogglePastDue" aria-expanded="${expanded ? "true" : "false"}">
          <span class="past-due-toggle-left">
            <span class="badge badge-info">Những việc quá hạn (${pastDue.length})</span>
            <span style="font-size:12.5px;color:var(--p-muted);">Nhấn để ${expanded ? "thu gọn" : "xem chi tiết"}</span>
          </span>
          <span class="past-due-chevron" aria-hidden="true">▸</span>
        </button>
        <div class="past-due-body" ${expanded ? "" : "hidden"}>
          <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
            <span style="font-size:12.5px;color:var(--p-muted)">
              Hạn chót của các việc này nằm trước ${fmtDDMM(wsDate)} nên không xếp vào tuần đang xem.
            </span>
            ${
              latest && weeksBack < 0
                ? `<button type="button" class="btn btn-sm" id="btnJumpToDueWeek" data-week-shift="${weeksBack * 7}">← Về tuần có hạn (${fmtDDMM(targetWs)} – ${fmtDDMM(addDays(targetWs, 6))})</button>`
                : ""
            }
          </div>
          <div class="unplaced-list">${chips}</div>
        </div>
      </div>`;
  }

  let unplacedHtml = "";
  if (genuineUnplaced.length > 0) {
    const unplacedExpanded = Boolean(state.unplacedExpanded);
    const chips = genuineUnplaced
      .map(
        (u) => `<div class="unplaced-chip">
          <strong>${esc(u.title || u.task_id)}</strong>
          <span class="mono">${u.duration_min}p</span>
          <span style="color:var(--p-muted)">· ${esc(u.reason || "Chưa đủ giờ trống")}</span>
          <span style="display:inline-flex;gap:4px;margin-left:6px;">
            <button type="button" class="btn btn-sm" data-edit-unplaced-task="${esc(u.task_id)}" title="Sửa giờ / hạn chót công việc này">✏️ Sửa</button>
            <button type="button" class="btn btn-sm btn-danger" data-del-unplaced-task="${esc(u.task_id)}" title="Xóa công việc này khỏi lịch">🗑️ Xóa</button>
          </span>
        </div>`
      )
      .join("");
    unplacedHtml = `
      <div class="card unplaced-strip unplaced-collapsible-strip ${unplacedExpanded ? "" : "is-collapsed"}">
        <button type="button" class="past-due-toggle" id="btnToggleUnplaced" aria-expanded="${unplacedExpanded ? "true" : "false"}">
          <span class="past-due-toggle-left">
            <span class="badge badge-danger">Chưa xếp được (${genuineUnplaced.length})</span>
            <span style="font-size:12.5px;color:var(--p-muted);">Nhấn để ${unplacedExpanded ? "thu gọn" : "xem chi tiết"}</span>
          </span>
          <span class="past-due-chevron" aria-hidden="true">▸</span>
        </button>
        <div class="past-due-body unplaced-body" ${unplacedExpanded ? "" : "hidden"}>
          <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
            <span style="font-size:12.5px;color:var(--p-muted)">Quỹ thời gian trống trước hạn chót đang bị kẹt.</span>
            <button type="button" class="btn btn-sm btn-primary" id="btnOpenOverloadRescue">Gợi ý gỡ kẹt nhẹ nhàng</button>
          </div>
          <div class="unplaced-list">${chips}</div>
        </div>
      </div>`;
  }

  const dayHeadsHtml = dayIndices
    .map((d) => {
      const dt = addDays(wsDate, d);
      const isToday = d === todayDayIdx;
      const isPast = d < todayDayIdx;
      const fixedEvs = expandFixedEventsForDay(state.commitments.fixed_events, d >= 0 ? d : wd(d));
      const classMin = fixedEvs
        .filter((e) => String(e.category || "").toUpperCase() === "ACADEMIC_CLASS")
        .reduce((acc, e) => acc + e.durationMin, 0);
      const dayBlocks = blocks.filter((b) => slotToDayIndex(b.start_slot) === d);
      const studyMin = dayBlocks.reduce((acc, b) => acc + Number(b.duration_min || 0), 0);
      const totalLoad = classMin + studyMin;
      const pct = Math.min(100, Math.round((totalLoad / 540) * 100));
      const barCls = totalLoad > 600 ? "danger" : totalLoad >= 420 ? "warn" : "";

      const statusBadge =
        visibleCount >= 5
          ? ""
          : isToday
            ? `<span class="badge badge-info">Hôm nay</span>`
            : isPast
              ? `<span class="cal-day-sub">Đã qua</span>`
              : "";

      const devLoadMeter = state.developerMode
        ? `<div class="load-meter" title="Tổng Lớp (${classMin}p) + Tự học (${studyMin}p) / 540p">
             <div class="load-meter-label">
               <span>${visibleCount >= 7 ? "" : "Tải ngày"}</span>
               <span class="mono">${totalLoad} / 540p</span>
             </div>
             <div class="load-bar"><div class="load-bar-fill ${barCls}" style="width:${pct}%"></div></div>
           </div>`
        : "";

      return `
        <div class="cal-day-head ${isToday ? "is-today" : ""} ${isPast ? "is-past" : ""} ${inPlan(d) ? "" : "out-of-plan"}">
          <div class="cal-day-title-row">
            <div class="cal-day-identity">
              <span class="cal-date-circle mono">${String(dt.getDate()).padStart(2, "0")}</span>
              <div class="cal-day-name">${visibleCount >= 7 ? WEEKDAYS_VI_SHORT[wd(d)] : WEEKDAYS_VI_FULL[wd(d)]}</div>
            </div>
            ${statusBadge}
          </div>
          ${devLoadMeter}
        </div>`;
    })
    .join("");

  const timeLabelsHtml = hours
    .map((h) => `<div class="cal-hour-label mono">${String(h).padStart(2, "0")}:00</div>`)
    .join("");

  const dayColsHtml = dayIndices
    .map((d) => {
      const isToday = d === todayDayIdx;
      const isPast = d < todayDayIdx;
      const totalVisibleMin = (endHour - startHour) * 60;
      const pxPerMin = HOUR_HEIGHT / 60;

      const slotsHtml = hours
        .map((h) => {
          const eLevel = getEnergyForHour(state.commitments, h);
          const eCls = state.showEnergyBackdrop ? `energy-${eLevel}` : "";
          return inPlan(d)
            ? `<div class="cal-hour-slot ${eCls}" data-drop-day="${d}" data-drop-hour="${h}"></div>`
            : `<div class="cal-hour-slot ${eCls}"></div>`;
        })
        .join("");

      const eventsLayer = [];

      if (!state.hideSleepHours) {
        for (const seg of getSleepSegmentsForDay(state.commitments.sleep_schedule)) {
          const s = Math.max(startHour * 60, seg.startMin);
          const e = Math.min(endHour * 60, seg.endMin);
          if (e <= s) continue;
          const top = (s - startHour * 60) * pxPerMin;
          const height = Math.max(18, (e - s) * pxPerMin - 2);
          const segEndSlot = d * 96 + Math.floor(e / 15);
          const pastRoutineCls = inPlan(d) && segEndSlot <= nowSlot ? "past-routine-dim" : "";
          eventsLayer.push(`
            <div class="cal-event sleep ${pastRoutineCls}" data-cal-sleep-day="${d}" style="top:${top}px;height:${height}px;">
              <span style="font-weight:500;font-size:11px;">${esc(seg.label)}</span>
            </div>`);
        }
      }

      for (const wSeg of getWakeBufferSegmentsForDay(state.commitments.sleep_schedule)) {
        const s = Math.max(startHour * 60, wSeg.startMin);
        const e = Math.min(endHour * 60, wSeg.endMin);
        if (e <= s) continue;
        const top = (s - startHour * 60) * pxPerMin;
        const height = Math.max(15, (e - s) * pxPerMin - 1);
        const segEndSlot = d * 96 + Math.floor(e / 15);
        const pastRoutineCls = inPlan(d) && segEndSlot <= nowSlot ? "past-routine-dim" : "";
        eventsLayer.push(`
          <div class="cal-event wake-buffer ${pastRoutineCls}" data-cal-wake-day="${d}" style="top:${top}px;height:${height}px;" title="${esc(wSeg.label)} — Không xếp công việc tự học trong 15 phút đầu sau khi thức dậy (vẫn tôn trọng lịch cố định)">
            <span class="cal-wake-label">☀️ ${esc(wSeg.shortLabel || wSeg.label)}</span>
          </div>`);
      }

      const visibleFixedEvents = [];
      for (const ev of expandFixedEventsForDay(state.commitments.fixed_events, d >= 0 ? d : wd(d))) {
        const s = Math.max(startHour * 60, ev.startMin);
        const e = Math.min(endHour * 60, ev.endMin);
        if (e <= s) continue;
        visibleFixedEvents.push({ ev, s, e, laneId: `fx_${ev.event_id}_${s}` });
      }

      const liveDayBlocks = blocks.filter((b) => slotToDayIndex(b.start_slot) === d);
      const frozenPastDayBlocks = inPlan(d)
        ? (state.unconfirmedPastBlocks || []).filter(
            (ub) => slotToDayIndex(ub.start_slot) === d && !liveDayBlocks.some((lb) => lb.block_id === ub.block_id)
          )
        : [];
      const dayBlocks = [...frozenPastDayBlocks, ...liveDayBlocks];
      const unconfIdSet = new Set((state.unconfirmedPastBlocks || []).map((ub) => ub.block_id));

      const laneItems = visibleFixedEvents.map((x) => ({ id: x.laneId, startMin: x.s, endMin: x.e }));
      const visibleStudyBlocks = [];
      for (const b of dayBlocks) {
        const bStartMin = slotToMinuteInDay(b.start_slot);
        const bEndMin = bStartMin + Number(b.duration_min || (b.end_slot - b.start_slot) * 15);
        const s = Math.max(startHour * 60, bStartMin);
        const e = Math.min(endHour * 60, bEndMin);
        if (e <= s) continue;
        const laneId = `blk_${b.block_id}_${s}`;
        laneItems.push({ id: laneId, startMin: s, endMin: e });
        visibleStudyBlocks.push({ b, bStartMin, s, e, laneId });
      }
      const laneMap = computeDayOverlapLanes(laneItems);
      const laneStyleFor = (laneId) => {
        const info = laneMap.get(laneId);
        if (!info || info.totalLanes <= 1) return "";
        const pct = 100 / info.totalLanes;
        return `left:calc(${info.lane * pct}% + 3px);width:calc(${pct}% - 6px);right:auto;`;
      };

      for (const { ev, s, e, laneId } of visibleFixedEvents) {
        const top = (s - startHour * 60) * pxPerMin;
        const height = Math.max(22, (e - s) * pxPerMin - 2);
        const cat = String(ev.category || "ACADEMIC_CLASS").toUpperCase();
        const evCls = cat === "ACADEMIC_CLASS" ? "fixed-class" : cat === "MEAL" ? "fixed-meal" : "fixed-other";
        const evEndSlot = d * 96 + Math.floor(e / 15);
        const pastRoutineCls = inPlan(d) && evEndSlot <= nowSlot ? "past-routine-dim" : "";
        eventsLayer.push(`
          <div class="cal-event ${evCls} ${pastRoutineCls}" data-cal-fixed-day="${d}" data-cal-fixed-id="${esc(ev.event_id)}" style="top:${top}px;height:${height}px;${laneStyleFor(laneId)}" title="${esc(ev.title)} (${ev.start_time}–${ev.end_time}) — Lịch cố định">
            <div class="cal-ev-top">
              <span class="cal-ev-title">${esc(ev.title)}</span>
              ${visibleCount <= 5 ? `<span class="mono" style="font-size:10px;opacity:.75;">${esc(CATEGORY_LABELS[cat] || cat)}</span>` : ""}
            </div>
            ${height >= 36 ? `<div class="cal-ev-meta mono">${esc(ev.start_time)}–${esc(ev.end_time)}</div>` : ""}
          </div>`);
      }

      for (const { b, bStartMin, s, e, laneId } of visibleStudyBlocks) {
        const top = (s - startHour * 60) * pxPerMin;
        const height = Math.max(28, (e - s) * pxPerMin - 2);
        const visibleMin = e - s;
        const isCompact15 = height < 36 || visibleMin <= 25;
        const isShortBlock = !isCompact15 && height < 52;

        const isPastBlock = b.end_slot <= nowSlot;
        const isNowBlock = b.start_slot <= nowSlot && nowSlot < b.end_slot;
        const isPinned = pinnedIds.has(b.block_id);
        const isProposed = b.state === "PROPOSED";
        const doneInfo = state.completedBlocks[b.block_id];
        const isUnconfirmedPast = inPlan(d) && (unconfIdSet.has(b.block_id) || (isPastBlock && !doneInfo));
        const load = Number(b.cognitive_load || 2);
        const energy = b.energy_level || getEnergyForHour(state.commitments, Math.floor(bStartMin / 60));
        const countdown = !isPastBlock ? formatDeadlineCountdown(b.deadline_slot, nowSlot) : "Đã qua";

        const isEnter = diffFresh && diffAddedSet.has(b.block_id);
        const isMoved = diffFresh && diffMovedSet.has(b.block_id);

        const tagChips = [];
        const tagLabels = [];
        const pushTag = (badgeCls, label) => {
          tagChips.push(`<span class="badge ${badgeCls}">${label}</span>`);
          tagLabels.push(label);
        };
        if (isUnconfirmedPast) pushTag("badge-danger", "Chưa xác nhận");
        if (isNowBlock) pushTag("badge-danger", "Đang làm");
        if (isEnter && !isUnconfirmedPast) pushTag("badge-ok", "Mới thêm");
        if (isMoved && !isUnconfirmedPast) pushTag("badge-info", "Đã dời");
        if (doneInfo) pushTag("badge-ok", "Xong");
        if (isPinned && !isUnconfirmedPast) pushTag("badge-info", "Ghim");

        // User mode stays 100% clean & abstract; Developer Mode exposes hidden parameters right on the block
        const srcTask = taskById.get(b.task_id);
        if (Array.isArray(srcTask?.attachments) && srcTask.attachments.length > 0) {
          pushTag("badge-info", `📎 ${srcTask.attachments.length} tệp`);
        }
        let devHiddenLine = "";
        if (state.developerMode || state.showTechMetaOnBlocks) {
          const hash6 = srcTask?.trace_hash ? String(srcTask.trace_hash).slice(0, 6) : "—";
          const bufPrev = srcTask ? computeBufferPreview(srcTask.duration_min, load, state.commitments) : null;
          const mult = srcTask?.buffer_mode === "NONE" ? 1.0 : Number(srcTask?.buffer_multiplier > 1 ? srcTask.buffer_multiplier : bufPrev?.mult || 1.2);
          const splitTag = srcTask?.is_splittable ? `Split ${b.part || 1}/${b.parts || 1}` : "Atomic";
          devHiddenLine = `<div class="dev-hidden-param-badge mono">#${esc(hash6)} · L${load} · E${energy} · ×${mult.toFixed(2)} · ${esc(splitTag)} · ${esc(countdown)}</div>`;
        }

        const pinBtnHtml =
          !isPastBlock && !isUnconfirmedPast
            ? `<button type="button" class="cal-pin-toggle-btn ${isPinned ? "is-pinned" : ""}" data-cal-pin-btn="${esc(b.block_id)}" title="Bật/Tắt ghim cố định">${isPinned ? "📌" : "📍"}</button>`
            : "";

        const hasDevLine = Boolean(!isCompact15 && height >= 54 && devHiddenLine);
        const showBottomTags =
          tagChips.length > 0 &&
          !isCompact15 &&
          visibleMin >= (hasDevLine ? 90 : 75) &&
          height >= (hasDevLine ? 84 : 68);

        const stateCls = [
          `load-${load}`,
          isCompact15 ? "is-compact-15m" : "",
          isShortBlock ? "is-short-block" : "",
          pinBtnHtml ? "has-pin-btn" : "",
          isUnconfirmedPast ? "state-past-unconfirmed" : isPastBlock ? "state-past" : "",
          isNowBlock ? "state-now" : "",
          isPinned && !isUnconfirmedPast ? "state-pinned is-lock-highlighted" : "",
          isProposed ? "state-proposed" : "",
          isEnter ? "cal-block-enter" : "",
          isMoved ? "cal-block-moved" : "",
        ]
          .filter(Boolean)
          .join(" ");

        const tagSummarySuffix = tagLabels.length > 0 ? ` [${tagLabels.join(" · ")}]` : "";

        eventsLayer.push(`
          <div class="cal-event task-block ${stateCls}"
               draggable="${!isPastBlock && !isUnconfirmedPast}"
               data-block-id="${esc(b.block_id)}"
               data-duration-slots="${Math.max(1, Number(b.end_slot - b.start_slot) || 4)}"
               ${isUnconfirmedPast ? `data-past-unconfirmed="1"` : ""}
               style="top:${top}px;height:${height}px;${laneStyleFor(laneId)}"
               title="${esc(b.title)} (${b.start_time}–${b.end_time})${esc(tagSummarySuffix)} — ${isUnconfirmedPast ? "Nhấp để Xác nhận Hoàn thành hoặc Chưa hoàn thành" : "Chuột trái: Chi tiết · Chuột phải: Bật/Tắt khóa Highlight · Kéo thả để dời giờ"}">
            ${pinBtnHtml}
            <div class="cal-ev-top">
              <span class="cal-ev-title">${esc(b.title)}</span>
            </div>
            ${
              !isCompact15 && height >= 40
                ? `<div class="cal-ev-meta">
                    <span class="mono">${esc(b.start_time)}–${esc(b.end_time)}</span>
                  </div>`
                : ""
            }
            ${hasDevLine ? devHiddenLine : ""}
            ${showBottomTags ? `<div class="cal-ev-tags ${height < 92 ? "is-single-row" : ""}">${tagChips.join("")}</div>` : ""}
          </div>`);
      }

      let nowLineHtml = "";
      if (isToday && nowMinInDay >= startHour * 60 && nowMinInDay <= endHour * 60) {
        const nowTop = (nowMinInDay - startHour * 60) * pxPerMin;
        const isSampleClock = Boolean(state.isDevSample);
        const nowLabel = isSampleClock ? `Mẫu · ${minToHHMM(nowMinInDay)}` : minToHHMM(nowMinInDay);
        const nowTitle = isSampleClock
          ? `Giờ mốc của bộ dữ liệu mẫu (${minToHHMM(nowMinInDay)})`
          : `Giờ thực hiện tại (${minToHHMM(nowMinInDay)})`;
        nowLineHtml = `
          <div class="now-line ${isSampleClock ? "is-sample" : ""}" data-live-now-line="${d}" data-start-hour="${startHour}" data-px-per-min="${pxPerMin}" style="top:${nowTop}px;" title="${esc(nowTitle)}">
            <span class="now-line-pill mono" data-live-now-pill>${esc(nowLabel)}</span>
          </div>`;
      }

      return `
        <div class="cal-day-col ${isToday ? "is-today" : ""} ${isPast ? "is-past" : ""} ${inPlan(d) ? "" : "out-of-plan"}"
             ${inPlan(d) ? `data-cal-col-day="${d}" data-cal-start-hour="${startHour}"` : ""}
             style="height:${totalVisibleMin * pxPerMin}px;">
          ${slotsHtml}
          ${eventsLayer.join("")}
          ${nowLineHtml}
        </div>`;
    })
    .join("");

  const minColPx = visibleCount === 1 ? "1fr" : visibleCount >= 7 ? "minmax(108px, 1fr)" : "minmax(136px, 1fr)";
  const gridColsCss = `56px ${visibleCount === 1 ? "1fr" : `repeat(${dayIndices.length}, ${minColPx})`}`;

  container.innerHTML = `
    ${finalizedBannerHtml}
    ${edgeBannerHtml}
    ${outOfPlanHtml}
    ${offscreenBlocksHtml}
    ${previewBannerHtml}
    ${unplacedHtml}
    ${pastDueHtml}

    <div class="calendar-sheet">
      <div class="scrubber-bar">
        <div class="scrubber-slider-row">
          <button type="button" class="btn btn-sm btn-icon" id="btnScrubPrev" ${state.scrubberStartDay <= 0 && viewWeekOffset === 0 ? "disabled" : ""} title="Lùi 1 ngày" aria-label="Lùi 1 ngày">
            <svg class="icon" viewBox="0 0 24 24"><path d="m15 18-6-6 6-6"/></svg>
          </button>
          <input type="range" class="scrubber-range" id="calScrubberRange" min="0" max="${maxStart}" value="${state.scrubberStartDay}" aria-label="Thanh kéo trượt ngày" />
          <button type="button" class="btn btn-sm btn-icon" id="btnScrubNext" ${state.scrubberStartDay >= maxStart && viewWeekOffset === 0 ? "disabled" : ""} title="Tiến 1 ngày" aria-label="Tiến 1 ngày">
            <svg class="icon" viewBox="0 0 24 24"><path d="m9 18 6-6-6-6"/></svg>
          </button>
        </div>
        <div class="scrubber-info-row">
          <div class="scrubber-info-meta">
            <span>Hôm nay: <strong>${WEEKDAYS_VI_SHORT[wd(todayDayIdx)]} ${fmtDDMMYYYY(todayDate)}</strong></span>
            <span class="scrubber-info-sep">·</span>
            <span>Đang xem (${dayIndices.length} ngày): <strong class="mono">${fmtDDMM(viewStartDate)} – ${fmtDDMM(viewEndDate)}</strong></span>
          </div>
          <div class="scrubber-controls">
            <button type="button" class="btn btn-sm btn-ghost" id="btnJumpToday" title="Về ngày hôm nay">Về hôm nay</button>
            <input type="checkbox" id="chkEnergyBackdrop" ${state.showEnergyBackdrop ? "checked" : ""} class="sr-only" aria-hidden="true" tabindex="-1" />
          </div>
        </div>
      </div>

      <div class="calendar-shell">
        <div class="calendar-grid" style="grid-template-columns:${gridColsCss};${visibleCount === 1 ? "min-width:100%;" : ""}">
          <div class="cal-header-row">
            <div class="cal-corner mono">GMT+7</div>
            ${dayHeadsHtml}
          </div>
          <div class="cal-time-col">${timeLabelsHtml}</div>
          ${dayColsHtml}
        </div>
      </div>

      <div class="calendar-legend">
        <div class="legend-items">
          <span class="legend-dot"><span class="legend-swatch" style="background:#d46256"></span>Việc tập trung cao</span>
          <span class="legend-dot"><span class="legend-swatch" style="background:#d4952a"></span>Việc vừa</span>
          <span class="legend-dot"><span class="legend-swatch" style="background:#359464"></span>Việc nhẹ</span>
          <span class="legend-dot"><span class="legend-swatch" style="background:#3b7ddd"></span>Lịch cố định</span>
          <span class="legend-dot"><span class="legend-swatch" style="background:#3a8d8d"></span>Bữa ăn</span>
        </div>
        <span>Kéo thả khối để dời giờ · Hoặc nhắn trợ lý bên phải để sửa lịch tự động</span>
      </div>
    </div>
  `;

  container.querySelector("#btnDismissFinalized")?.addEventListener("click", () => {
    state.lastScheduleDiff = { added: [], moved: [], finalizedAt: null, finalizedMessage: "" };
    renderCalendarView(container, callbacks);
  });

  container.querySelector("#btnBackToPlanWeek")?.addEventListener("click", () => callbacks.onSetViewWeek?.(0));
  container.querySelector("#btnPlanViewedWeek")?.addEventListener("click", () => callbacks.onShiftWeek?.(viewWeekOffset * 7));
  container.querySelector("#btnJumpToOffscreenBlocks")?.addEventListener("click", (e) => {
    const targetDay = Number(e.currentTarget.getAttribute("data-jump-day"));
    if (!Number.isFinite(targetDay)) return;
    if (visibleCount >= 7) {
      state.viewWeekOffset = Math.floor(targetDay / 7);
      state.scrubberStartDay = 0;
    } else {
      state.viewWeekOffset = 0;
      state.scrubberStartDay = Math.max(0, Math.min(maxStart, targetDay));
    }
    renderCalendarView(container, callbacks);
    callbacks.onSyncRangeLabel?.();
  });

  container.querySelector("#btnScrubPrev")?.addEventListener("click", () => {
    state.viewWeekOffset = 0;
    state.scrubberStartDay = Math.max(0, state.scrubberStartDay - 1);
    renderCalendarView(container, callbacks);
    callbacks.onSyncRangeLabel?.();
  });
  container.querySelector("#btnScrubNext")?.addEventListener("click", () => {
    state.viewWeekOffset = 0;
    state.scrubberStartDay = Math.min(maxStart, state.scrubberStartDay + 1);
    renderCalendarView(container, callbacks);
    callbacks.onSyncRangeLabel?.();
  });
  let scrubberRafId = null;
  const scrubberEl = container.querySelector("#calScrubberRange");
  scrubberEl?.addEventListener("input", (e) => {
    state.viewWeekOffset = 0;
    state.scrubberStartDay = Number(e.target.value);
    if (scrubberRafId !== null) cancelAnimationFrame(scrubberRafId);
    scrubberRafId = requestAnimationFrame(() => {
      scrubberRafId = null;
      renderCalendarView(container, callbacks);
      callbacks.onSyncRangeLabel?.();
    });
  });
  scrubberEl?.addEventListener("change", (e) => {
    if (scrubberRafId !== null) {
      cancelAnimationFrame(scrubberRafId);
      scrubberRafId = null;
    }
    state.viewWeekOffset = 0;
    state.scrubberStartDay = Number(e.target.value);
    renderCalendarView(container, callbacks);
    callbacks.onSyncRangeLabel?.();
  });
  container.querySelector("#btnJumpToday")?.addEventListener("click", () => {
    state.viewWeekOffset = 0;
    state.scrubberStartDay = Math.max(0, Math.min(maxStart, todayDayIdx));
    renderCalendarView(container, callbacks);
    callbacks.onSyncRangeLabel?.();
  });

  container.querySelector("#btnTogglePastDue")?.addEventListener("click", () => {
    state.pastDueExpanded = !state.pastDueExpanded;
    renderCalendarView(container, callbacks);
  });

  container.querySelector("#btnToggleUnplaced")?.addEventListener("click", () => {
    state.unplacedExpanded = !state.unplacedExpanded;
    renderCalendarView(container, callbacks);
  });

  container.querySelectorAll("[data-done-unplaced-task]").forEach((btn) =>
    btn.addEventListener("click", () => {
      const tid = btn.getAttribute("data-done-unplaced-task");
      if (tid) callbacks.onCompleteTaskFromTracker?.({ task_id: tid, block_id: null });
    })
  );

  container.querySelector("#btnOpenOverloadRescue")?.addEventListener("click", () => callbacks.onOpenOverloadRescue());
  container.querySelector("#btnOpenOverloadRescueFromBanner")?.addEventListener("click", () => callbacks.onOpenOverloadRescue());
  container.querySelectorAll("[data-edit-unplaced-task]").forEach((btn) =>
    btn.addEventListener("click", () => callbacks.onEditTask?.(btn.getAttribute("data-edit-unplaced-task")))
  );
  container.querySelectorAll("[data-del-unplaced-task]").forEach((btn) =>
    btn.addEventListener("click", () => callbacks.onDeleteTask?.(btn.getAttribute("data-del-unplaced-task")))
  );
  container.querySelector("#btnJumpToDueWeek")?.addEventListener("click", (e) => {
    callbacks.onShiftWeek?.(Number(e.currentTarget.getAttribute("data-week-shift")));
  });
  container.querySelector("#btnApplyOverloadPreview")?.addEventListener("click", () => callbacks.onApplyOverloadPreview());
  container.querySelector("#btnCancelOverloadPreview")?.addEventListener("click", () => callbacks.onCancelOverloadPreview());

  // Wire block clicks, inline pin buttons, right-click highlight lock, & 15m snap ghost drag-drop
  let draggedMeta = null;
  let snapMasks = null;

  const removeSnapGhosts = () => {
    container.querySelectorAll(".cal-snap-ghost").forEach((g) => g.remove());
  };

  container.querySelectorAll("[data-cal-sleep-day]").forEach((el) => {
    el.title = "Khung giờ ngủ cố định";
  });

  container.querySelectorAll("[data-cal-pin-btn]").forEach((btn) => {
    btn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      const bid = btn.getAttribute("data-cal-pin-btn");
      if (bid) callbacks.onTogglePin?.(bid);
    });
  });

  container.querySelectorAll(".task-block[data-block-id]").forEach((el) => {
    const blockId = el.getAttribute("data-block-id");
    const durationSlots = Math.max(1, Number(el.getAttribute("data-duration-slots")) || 4);
    const isUnconf = el.getAttribute("data-past-unconfirmed") === "1";
    el.addEventListener("click", (ev) => {
      if (ev.target.closest("[data-cal-pin-btn]")) return;
      if (isUnconf) {
        callbacks.onClickPastUnconfirmedBlock?.(blockId);
      } else {
        callbacks.onInspectBlock(blockId);
      }
    });
    el.addEventListener("contextmenu", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      if (!isUnconf) callbacks.onTogglePin?.(blockId);
    });
    el.addEventListener("dragstart", (ev) => {
      draggedMeta = { blockId, durationSlots };
      el.classList.add("is-dragging-cal-block");
      const expandedFixed = [];
      for (let d = 0; d < horizonDays; d++) {
        for (const fe of expandFixedEventsForDay(state.commitments.fixed_events, d)) {
          expandedFixed.push({ day: d, startMin: fe.startMin, endMin: fe.endMin, title: fe.title });
        }
      }
      const sleepSegs = getSleepSegmentsForDay(state.commitments.sleep_schedule);
      const wakeSegs = getWakeBufferSegmentsForDay(state.commitments.sleep_schedule);
      const primarySleep = sleepSegs[0] || { startMin: 0, endMin: 360 };
      snapMasks = buildSlotOccupancyMasks(
        {
          horizonDays,
          sleepStartMin: primarySleep.startMin,
          sleepEndMin: primarySleep.endMin,
          fixedEvents: expandedFixed,
          blocks: (blocks || []).map((blk) => ({
            blockId: blk.block_id,
            title: blk.title,
            pinned: pinnedIds.has(blk.block_id),
            startSlot: blk.start_slot,
            endSlot: blk.end_slot,
          })),
        },
        { numDays: horizonDays, excludeBlockId: blockId, sleepSegments: sleepSegs, wakeBufferSegments: wakeSegs }
      );
      ev.dataTransfer.setData("text/plain", blockId);
      ev.dataTransfer.effectAllowed = "move";
    });
    el.addEventListener("dragend", () => {
      el.classList.remove("is-dragging-cal-block");
      removeSnapGhosts();
      draggedMeta = null;
      snapMasks = null;
    });
  });

  // Smooth scroll to newly animated block if present
  const firstChanged = container.querySelector(".cal-block-enter, .cal-block-moved");
  if (firstChanged) {
    firstChanged.scrollIntoView({ behavior: "smooth", block: "nearest", inline: "nearest" });
  }

  const pxPerMinSnap = HOUR_HEIGHT / 60;
  container.querySelectorAll(".cal-day-col[data-cal-col-day]").forEach((colEl) => {
    const targetDay = Number(colEl.getAttribute("data-cal-col-day"));
    const colStartHour = Number(colEl.getAttribute("data-cal-start-hour") || startHour);

    colEl.addEventListener("dragover", (ev) => {
      if (!draggedMeta) return;
      ev.preventDefault();
      const slotOfDay = computePointerQuarterSlot(ev.clientY, colEl.getBoundingClientRect(), colStartHour, pxPerMinSnap);
      const evalRes = snapMasks
        ? evaluateSnapPlacement(snapMasks, targetDay, slotOfDay, draggedMeta.durationSlots)
        : { status: "VALID", targetStartSlot: targetDay * 96 + slotOfDay, slotOfDay, conflictTitles: [] };

      let ghost = colEl.querySelector(".cal-snap-ghost");
      if (!ghost) {
        removeSnapGhosts();
        ghost = document.createElement("div");
        ghost.className = "cal-snap-ghost";
        colEl.appendChild(ghost);
      }
      const startMinDay = evalRes.slotOfDay * 15;
      const durMin = draggedMeta.durationSlots * 15;
      const top = Math.max(0, (startMinDay - colStartHour * 60) * pxPerMinSnap);
      const height = Math.max(22, durMin * pxPerMinSnap - 2);
      ghost.style.top = `${top}px`;
      ghost.style.height = `${height}px`;
      ghost.classList.toggle("is-warn", evalRes.status === "DISPLACES_STUDY");
      ghost.classList.toggle("is-blocked", evalRes.status === "BLOCKED_HARD");
      const timeRangeTxt = `${minToHHMM(startMinDay)}–${minToHHMM(Math.min(1440, startMinDay + durMin))}`;
      ghost.textContent =
        evalRes.status === "BLOCKED_HARD"
          ? `🚫 ${timeRangeTxt}`
          : evalRes.status === "DISPLACES_STUDY"
            ? `⚡ ${timeRangeTxt} (đẩy ô khác)`
            : `📌 ${timeRangeTxt}`;
    });

    colEl.addEventListener("dragleave", (ev) => {
      if (!colEl.contains(ev.relatedTarget)) {
        colEl.querySelector(".cal-snap-ghost")?.remove();
      }
    });

    colEl.addEventListener("drop", (ev) => {
      ev.preventDefault();
      removeSnapGhosts();
      const bid = draggedMeta?.blockId || ev.dataTransfer.getData("text/plain");
      if (!bid) return;
      const durSlots = draggedMeta?.durationSlots || 4;
      const slotOfDay = computePointerQuarterSlot(ev.clientY, colEl.getBoundingClientRect(), colStartHour, pxPerMinSnap);
      const evalRes = snapMasks
        ? evaluateSnapPlacement(snapMasks, targetDay, slotOfDay, durSlots)
        : { targetStartSlot: targetDay * 96 + slotOfDay, slotOfDay };
      const newStartSlot = evalRes.targetStartSlot;
      const dayLabel = (targetDay >= 7 ? "Next " : "") + WEEKDAYS_EN[targetDay % 7];
      const timeLabel = minToHHMM(evalRes.slotOfDay * 15);
      draggedMeta = null;
      snapMasks = null;
      callbacks.onDropMoveBlock(bid, newStartSlot, dayLabel, timeLabel);
    });
  });
}
