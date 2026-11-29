/**
 * View 2: Chronological List View — linear day-by-day sequence merging
 * Fixed Events, ScheduleBlocks, 15m Recovery Rests, and optional Sleep.
 */

import { state } from "./state.js";
import {
  CATEGORY_LABELS,
  WEEKDAYS_VI_FULL,
  addDays,
  esc,
  expandFixedEventsForDay,
  fmtDDMMYYYY,
  getEnergyForHour,
  getSleepSegmentsForDay,
  humanizeWeekdaysVi,
  minToHHMM,
  parseWeekStartDate,
  resolveNowSlot,
  slotToDayIndex,
  slotToMinuteInDay,
} from "./utils.js";

export function renderListView(container, callbacks) {
  const horizonDays = Math.max(7, Math.min(14, Number(state.commitments.horizon_days) || 7));
  const wsDate = parseWeekStartDate(state.commitments.planning_week_start);
  const nowSlot = resolveNowSlot(state.commitments);
  const todayDayIdx = Math.min(horizonDays - 1, Math.max(0, slotToDayIndex(nowSlot)));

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

    // 1. Sleep (optional)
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

    // 2. Fixed events
    const fixedEvs = expandFixedEventsForDay(state.commitments.fixed_events, d);
    const classMin = fixedEvs
      .filter((e) => String(e.category || "").toUpperCase() === "ACADEMIC_CLASS")
      .reduce((acc, e) => acc + e.durationMin, 0);

    for (const ev of fixedEvs) {
      const sSlot = d * 96 + Math.floor(ev.startMin / 15);
      const eSlot = d * 96 + Math.floor(ev.endMin / 15);
      items.push({
        kind: "fixed",
        eventId: ev.event_id || null,
        startMin: ev.startMin,
        endMin: ev.endMin,
        durationMin: ev.durationMin,
        title: ev.title,
        category: ev.category || "ACADEMIC_CLASS",
        temporal: eSlot <= nowSlot ? "past" : sSlot <= nowSlot ? "now" : "future",
        hasWarning: false,
      });
    }

    // 3. Study blocks + automatic 15m recovery rest rows after load=3 or >=90m sessions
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
      const energy = b.energy_level || getEnergyForHour(state.commitments.focus_preference, Math.floor(startMin / 60));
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
        isPinned: pinnedIds.has(b.block_id) || b.state === "PINNED",
        doneInfo: state.completedBlocks[b.block_id],
        reasonSummary,
        temporal,
        hasWarning: warningBlockIds.has(b.block_id) || (load === 3 && energy === 1),
      });

      const restEnd = endMin + 15;
      const overlapsFixed = fixedEvs.some((fe) => fe.startMin < restEnd && fe.endMin > endMin);
      if ((load === 3 || dur >= 90) && restEnd <= 1440 && !overlapsFixed) {
        items.push({
          kind: "rest",
          startMin: endMin,
          endMin: restEnd,
          durationMin: 15,
          title: "Nghỉ phục hồi nhận thức (Albulescu > 10p)",
          category: "REST",
          temporal: b.end_slot + 1 <= nowSlot ? "past" : "future",
          hasWarning: false,
        });
      }
    }

    items.sort((a, b) => a.startMin - b.startMin);

    // Filter items
    const filtered = items.filter((it) => {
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

    if (filtered.length === 0) continue;

    const totalLoad = classMin + studyMin;
    if (filter === "unplaced") continue;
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
            <div class="chrono-item is-rest">
              <div><span class="badge badge-teal">Nghỉ 15p</span></div>
              <div class="mono">${minToHHMM(it.startMin)} – ${minToHHMM(it.endMin)}</div>
              <div>${esc(it.title)}</div>
              <div></div>
            </div>`;
        }

        if (it.kind === "fixed" || it.kind === "sleep") {
          const catBadgeCls =
            it.category === "ACADEMIC_CLASS"
              ? "badge-info"
              : it.category === "MEAL"
                ? "badge-teal"
                : "badge-neutral";
          return `
            <div class="chrono-item ${it.temporal === "past" ? "is-past" : ""} ${it.temporal === "now" ? "is-now" : ""}">
              <div>${temporalBadge}</div>
              <div class="mono" style="font-weight:600;">${minToHHMM(it.startMin)} – ${minToHHMM(it.endMin)} <span style="color:var(--p-muted);font-weight:400;">(${it.durationMin}p)</span></div>
              <div>
                <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
                  <strong>${esc(it.title)}</strong>
                  <span class="badge ${catBadgeCls}">${esc(CATEGORY_LABELS[it.category] || it.category)}</span>
                </div>
              </div>
              <div class="chrono-item-actions" style="color:var(--p-muted);font-size:12px;">
                <span>Cố định</span>
                ${it.eventId ? `<button type="button" class="btn btn-sm btn-danger" data-list-del-fixed="${esc(it.eventId)}" title="Xóa lịch cố định này">🗑️</button>` : ""}
              </div>
            </div>`;
        }

        const b = it.block;
        const loadCls = it.load === 3 ? "badge-danger" : it.load === 2 ? "badge-warn" : "badge-ok";
        return `
          <div class="chrono-item is-clickable ${it.temporal === "past" ? "is-past" : ""} ${it.temporal === "now" ? "is-now" : ""}" data-list-row-inspect="${esc(b.block_id)}">
            <div>${temporalBadge}</div>
            <div class="mono" style="font-weight:600;">${minToHHMM(it.startMin)} – ${minToHHMM(it.endMin)} <span style="color:var(--p-muted);font-weight:400;">(${it.durationMin}p)</span></div>
            <div style="display:flex;flex-direction:column;gap:3px;">
              <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
                <strong>${esc(it.title)}</strong>
                <span class="badge badge-neutral">${esc(CATEGORY_LABELS[it.category] || it.category)}</span>
                ${state.developerMode ? `<span class="badge ${loadCls}">L${it.load}</span><span class="badge ${it.energy === 3 ? "badge-info" : "badge-neutral"}">${it.energy === 3 ? "Peak E3" : `E${it.energy}`}</span>` : ""}
                ${it.isPinned ? `<span class="badge badge-dark">Ghim</span>` : ""}
                ${it.doneInfo ? `<span class="badge badge-ok">Xong ${it.doneInfo.actual_min}p</span>` : ""}
                ${it.hasWarning ? `<span class="badge badge-warn">Cần chú ý</span>` : ""}
              </div>
              ${state.developerMode && it.reasonSummary ? `<div style="font-size:12px;color:var(--p-muted);">${esc(it.reasonSummary)}</div>` : ""}
            </div>
            <div class="chrono-item-actions">
              <button type="button" class="btn btn-sm" data-list-pin="${esc(b.block_id)}">${it.isPinned ? "Bỏ ghim" : "Ghim"}</button>
              <button type="button" class="btn btn-sm btn-tonal" data-list-inspect="${esc(b.block_id)}">Chi tiết</button>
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
              ? `<div class="mono" style="font-size:12px;color:var(--p-ink-soft);">Tổng tải Lớp + Tự học: <strong>${totalLoad}p</strong> / 540p (Lớp ${classMin}p · Tự học ${studyMin}p)</div>`
              : `<div class="mono" style="font-size:12px;color:var(--p-muted);">${dayBlocks.length + fixedEvs.length} hoạt động</div>`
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
              <strong>⚠️ Việc chưa xếp được lên lịch (${filteredUnplaced.length})</strong>
              <span class="badge badge-danger">Cần sửa giờ hoặc xóa bớt</span>
            </div>
            <div class="mono" style="font-size:12px;color:var(--p-muted);">${filteredUnplaced.length} việc chờ xử lý</div>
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
              <strong>✅ Việc đã hoàn thành (${filteredCompleted.length})</strong>
              <span class="badge badge-ok">Đã lưu lịch sử</span>
            </div>
            <div class="mono" style="font-size:12px;color:var(--p-muted);">${filteredCompleted.length} việc đã xong</div>
          </header>
          <div>
            ${filteredCompleted
              .map((c) => {
                const slotTxt = c.day && c.start_time ? `${humanizeWeekdaysVi(c.day)} ${c.start_time}–${c.end_time || ""}` : "";
                const doneDt = c.completed_at ? new Date(c.completed_at) : null;
                const doneAtTxt =
                  doneDt && !Number.isNaN(doneDt.getTime())
                    ? `${String(doneDt.getHours()).padStart(2, "0")}:${String(doneDt.getMinutes()).padStart(2, "0")} · ${String(doneDt.getDate()).padStart(2, "0")}/${String(doneDt.getMonth() + 1).padStart(2, "0")}`
                    : "";
                const timeNote = [slotTxt, doneAtTxt ? `Xong lúc ${doneAtTxt}` : ""].filter(Boolean).join(" · ");
                return `
                  <div class="chrono-item is-past">
                    <div><span class="badge badge-ok">Đã hoàn thành</span></div>
                    <div class="mono" style="font-weight:600;">${Number(c.actual_min || c.planned_min || 60)}p${
                      c.planned_min && Number(c.actual_min) !== Number(c.planned_min)
                        ? `<div style="font-size:11px;color:var(--p-muted);font-weight:400;">Dự kiến: ${c.planned_min}p</div>`
                        : ""
                    }</div>
                    <div style="display:flex;flex-direction:column;gap:3px;">
                      <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
                        <strong>${esc(c.title || c.task_id)}</strong>
                        <span class="badge badge-neutral">${esc(CATEGORY_LABELS[c.category] || c.category || "Khác")}</span>
                      </div>
                      ${timeNote ? `<div style="font-size:12px;color:var(--p-muted);">${esc(timeNote)}</div>` : ""}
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
    ["all", "Tất cả"],
    ["study", "Chỉ việc tự học"],
    ...(allUnplaced.length > 0 ? [["unplaced", `Chưa xếp được (${allUnplaced.length})`]] : []),
    ["past", completedHistory.length > 0 ? `Quá khứ (${completedHistory.length})` : "Quá khứ"],
    ["today", "Hôm nay"],
    ["future", "Sắp tới"],
    ["warning", "Có cảnh báo"],
  ];

  container.innerHTML = `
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
        <button type="button" class="btn btn-primary btn-sm" id="btnListOpenInputModal">+ Thêm việc / Lịch</button>
        <label class="toggle-label">
          <input type="checkbox" id="chkListSleep" ${state.listShowSleep ? "checked" : ""} />
          <span>Hiện giờ ngủ</span>
        </label>
        <input type="search" class="input" id="inpListSearch" placeholder="Tìm tên việc, môn học..." value="${esc(state.listSearch)}" style="width:220px;min-height:32px;" />
      </div>
    </div>

    ${completedSectionHtml}
    ${unplacedSectionHtml}

    ${
      dayGroupsHtml.length > 0 || unplacedSectionHtml || completedSectionHtml
        ? dayGroupsHtml.join("")
        : `<div class="card" style="padding:28px;text-align:center;color:var(--p-muted);">Không có mục nào khớp với bộ lọc hiện tại.</div>`
    }
  `;

  container.querySelectorAll("[data-list-filter]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.listFilter = btn.getAttribute("data-list-filter");
      renderListView(container, callbacks);
    });
  });
  container.querySelector("#btnListOpenInputModal")?.addEventListener("click", () => {
    callbacks.onOpenInputModal?.("tasks");
  });
  container.querySelector("#chkListSleep")?.addEventListener("change", (e) => {
    state.listShowSleep = e.target.checked;
    renderListView(container, callbacks);
  });
  container.querySelector("#inpListSearch")?.addEventListener("input", (e) => {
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
  container.querySelectorAll("[data-list-del-fixed]").forEach((btn) =>
    btn.addEventListener("click", () => callbacks.onDeleteFixedEvent?.(btn.getAttribute("data-list-del-fixed")))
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
