/**
 * M5_more02 Module:
 *   1. Unconfirmed Past Task Freezing, Bottom-Left Collapsible `^` Bar (`#unconfirmedPastDrawer`),
 *      and 2-Button Past Confirmation + 3-Option Deadline-Shortage Rescue Modal (`#pastConfirmModal`) (`Q1`, `Q2`).
 *   2. Weekly Sunday `+1` Notification Counter (`#btnWeeklyBioReview` in Header of Chat & Calendar)
 *      and 4-Question Weekly Feeling + Behavioral Review Modal (`#weeklyBioReviewModal`) (`Q3`).
 */

import { api } from "./api.js";
import { openManualWorkbenchModal } from "./chat-options-workbench.js";
import { state } from "./state.js";
import {
  WEEKDAYS_EN,
  WEEKDAYS_VI_SHORT,
  addDays,
  esc,
  fmtDDMM,
  fmtISODate,
  humanizeWeekdaysVi,
  parseWeekStartDate,
  resolveNowSlot,
  slotToDayIndex,
} from "./utils.js";

function _periodFromHHMM(hhmm) {
  const h = parseInt(String(hhmm || "09:00").split(":")[0], 10);
  if (!Number.isFinite(h)) return "MORNING";
  const hr = ((h % 24) + 24) % 24;
  if (hr >= 6 && hr < 12) return "MORNING";
  if (hr >= 12 && hr < 18) return "AFTERNOON";
  if (hr >= 18 && hr < 24) return "EVENING";
  return "NIGHT";
}

// ============================================================================
// 1. UNCONFIRMED PAST TASKS: FREEZE IN PAST, BOTTOM-LEFT `^` BAR & RESCUE MODAL
// ============================================================================

/**
 * Freeze any scheduled task block that has crossed into the past (`end_slot <= nowSlot`)
 * without confirmation into `state.unconfirmedPastBlocks`, removing its duration share
 * from active `state.tasks` so solver re-runs never silently push it into the future (`Q1`).
 */
export function harvestUnconfirmedPastBlocks() {
  if (state.isDevSample) return false;
  const blocks = state.currentSchedule?.blocks || [];
  if (!blocks.length) return false;

  const nowSlot = resolveNowSlot(state.commitments);
  const existingUnconfIds = new Set((state.unconfirmedPastBlocks || []).map((b) => b.block_id));
  let changed = false;

  const newlyPast = blocks.filter(
    (b) =>
      Number(b.end_slot) <= nowSlot &&
      !state.completedBlocks?.[b.block_id] &&
      !existingUnconfIds.has(b.block_id)
  );
  if (!newlyPast.length) return false;

  const wsDate = parseWeekStartDate(state.commitments?.planning_week_start);
  for (const blk of newlyPast) {
    const srcTask = (state.tasks || []).find((t) => t.task_id === blk.task_id);
    const blkDayIdx = Math.max(0, slotToDayIndex(blk.start_slot));
    const scheduledDateIso = blk.scheduled_date_iso || fmtISODate(addDays(wsDate, blkDayIdx));
    const frozen = {
      ...JSON.parse(JSON.stringify(blk)),
      scheduled_date_iso: scheduledDateIso,
      due: blk.due || srcTask?.due || null,
      deadline_day: blk.deadline_day || srcTask?.deadline_day || null,
      deadline_time: blk.deadline_time || srcTask?.deadline_time || "23:59",
      state: "PAST_UNCONFIRMED",
      frozen_at: new Date().toISOString(),
    };
    state.unconfirmedPastBlocks = [...(state.unconfirmedPastBlocks || []), frozen];

    // Hold this past session out of active tasks while awaiting user confirmation
    if (srcTask) {
      const durBlock = Math.max(15, Number(blk.duration_min || (blk.end_slot - blk.start_slot) * 15));
      const rem = Number(srcTask.duration_min || durBlock) - durBlock;
      if (rem < 15) {
        state.tasks = state.tasks.filter((t) => t.task_id !== srcTask.task_id);
      } else {
        srcTask.duration_min = Math.ceil(rem / 15) * 15;
      }
    }
    state.pinnedBlocks = (state.pinnedBlocks || []).filter((p) => p.block_id !== blk.block_id);
    changed = true;
  }

  if (changed && state.currentSchedule?.blocks) {
    const newlyIds = new Set(newlyPast.map((b) => b.block_id));
    state.currentSchedule.blocks = state.currentSchedule.blocks.filter((b) => !newlyIds.has(b.block_id));
  }
  return changed;
}

export function renderUnconfirmedPastDrawer(callbacks) {
  const drawer = document.getElementById("unconfirmedPastDrawer");
  if (!drawer) return;

  const list = state.unconfirmedPastBlocks || [];
  if (list.length === 0) {
    drawer.hidden = true;
    drawer.innerHTML = "";
    state.pastDrawerExpanded = false;
    return;
  }

  drawer.hidden = false;
  const wsDate = parseWeekStartDate(state.commitments?.planning_week_start);
  const expanded = Boolean(state.pastDrawerExpanded);

  const rowsHtml = expanded
    ? `<div class="unconfirmed-past-list">
        ${list
          .map((b) => {
            const fallbackDayIdx = Math.max(0, slotToDayIndex(b.start_slot));
            const dt = b.scheduled_date_iso
              ? new Date(`${String(b.scheduled_date_iso).slice(0, 10)}T00:00:00`)
              : addDays(wsDate, fallbackDayIdx);
            const weekdayMon0 = Number.isNaN(dt.getTime()) ? fallbackDayIdx % 7 : (dt.getDay() + 6) % 7;
            const dur = Math.max(15, Number(b.duration_min || (b.end_slot - b.start_slot) * 15));
            return `
              <div class="unconfirmed-past-row">
                <div style="min-width:0;flex:1;">
                  <div style="font-weight:600;font-size:12.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${esc(b.title)}</div>
                  <div class="mono" style="font-size:11px;color:var(--p-muted);">
                    ${WEEKDAYS_VI_SHORT[weekdayMon0]} ${fmtDDMM(dt)} · ${esc(b.start_time)}–${esc(b.end_time)} · ${dur}p
                  </div>
                </div>
                <div style="display:flex;gap:5px;flex-shrink:0;">
                  <button type="button" class="btn btn-sm btn-primary" data-past-bar-done="${esc(b.block_id)}" title="Xác nhận đã làm xong (xóa khỏi quá khứ)">✅ Xong</button>
                  <button type="button" class="btn btn-sm" data-past-bar-notdone="${esc(b.block_id)}" title="Chưa hoàn thành — xếp lại vào lịch hiện tại/tương lai">⏳ Chưa xong</button>
                </div>
              </div>`;
          })
          .join("")}
      </div>`
    : "";

  drawer.innerHTML = `
    <button type="button" class="unconfirmed-past-bar" id="btnToggleUnconfirmedPastBar" aria-expanded="${expanded}">
      <span>⚠️ <strong>${list.length}</strong> công việc trong quá khứ chưa xác nhận</span>
      <span class="unconfirmed-caret-btn" aria-hidden="true">${expanded ? "⌄" : "^"}</span>
    </button>
    ${rowsHtml}
  `;

  drawer.querySelector("#btnToggleUnconfirmedPastBar")?.addEventListener("click", () => {
    state.pastDrawerExpanded = !state.pastDrawerExpanded;
    renderUnconfirmedPastDrawer(callbacks);
  });

  drawer.querySelectorAll("[data-past-bar-done]").forEach((btn) => {
    btn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      const bid = btn.getAttribute("data-past-bar-done");
      confirmPastBlockDone(bid, callbacks);
    });
  });

  drawer.querySelectorAll("[data-past-bar-notdone]").forEach((btn) => {
    btn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      const bid = btn.getAttribute("data-past-bar-notdone");
      handlePastBlockIncomplete(bid, "AUTO_TRY", callbacks);
    });
  });
}

export async function confirmPastBlockDone(blockId, callbacks) {
  const blk =
    (state.unconfirmedPastBlocks || []).find((b) => b.block_id === blockId) ||
    (state.currentSchedule?.blocks || []).find((b) => b.block_id === blockId);
  if (!blk) return;

  const modal = document.getElementById("pastConfirmModal");
  modal?.classList.remove("open");

  // If it wasn't harvested yet (e.g. clicked directly right as time passed), remove from unconfirmed list & delegate
  const wasFrozen = (state.unconfirmedPastBlocks || []).some((b) => b.block_id === blockId);
  state.unconfirmedPastBlocks = (state.unconfirmedPastBlocks || []).filter((b) => b.block_id !== blockId);

  if (wasFrozen) {
    const dur = Math.max(15, Number(blk.duration_min || (blk.end_slot - blk.start_slot) * 15));
    await api
      .completeTask({
        task_id: blk.task_id,
        category: blk.category || "ASSIGNMENT",
        workspace_id: state.workspaceId,
        estimated_min: dur,
        actual_duration_min: dur,
        completed: true,
      })
      .catch(() => {});
    callbacks.onRecordFrozenPastCompleted?.(blk, dur);
  } else {
    callbacks.onCompleteLivePastBlock?.(blk);
  }
}

export async function handlePastBlockIncomplete(blockId, mode = "AUTO_TRY", callbacks) {
  let blk = (state.unconfirmedPastBlocks || []).find((b) => b.block_id === blockId);
  if (!blk) {
    harvestUnconfirmedPastBlocks();
    blk = (state.unconfirmedPastBlocks || []).find((b) => b.block_id === blockId);
  }
  if (!blk) return;

  const dur = Math.max(15, Number(blk.duration_min || (blk.end_slot - blk.start_slot) * 15));

  // Record missed time-of-day window on first attempt so Weekly AI Review learns from it (`M5_more02` Line 18)
  if (mode === "AUTO_TRY") {
    const alreadyLogged = (state.incompletePastLogs || []).some((x) => x.block_id === blk.block_id);
    if (!alreadyLogged) {
      state.incompletePastLogs = [
        {
          block_id: blk.block_id,
          task_id: blk.task_id,
          title: blk.title,
          day: blk.day,
          start_time: blk.start_time,
          end_time: blk.end_time,
          period: _periodFromHHMM(blk.start_time),
          duration_min: dur,
          logged_at: new Date().toISOString(),
        },
        ...(state.incompletePastLogs || []),
      ].slice(0, 60);
    }
  }

  try {
    const res = await api.rescheduleUnconfirmedTask({
      mode,
      past_block: blk,
      commitments: state.commitments,
      tasks: state.tasks,
      pinned_blocks: state.pinnedBlocks,
      current_blocks: state.currentSchedule?.blocks || [],
      algorithm: state.activeSolver || "SCORED_GREEDY",
    });

    if (res.status === "DEADLINE_CONFLICT") {
      openPastConfirmModal(blockId, callbacks, res);
      return;
    }

    // Successfully rescheduled into present/future!
    state.unconfirmedPastBlocks = (state.unconfirmedPastBlocks || []).filter((b) => b.block_id !== blockId);
    document.getElementById("pastConfirmModal")?.classList.remove("open");
    callbacks.onApplyRescheduledPastTask?.(blk, res);
  } catch (err) {
    callbacks.onToast?.(`Lỗi xếp lại công việc quá khứ: ${err.message}`, "danger");
  }
}

export function openPastConfirmModal(blockId, callbacks, conflictReport = null) {
  const modal = document.getElementById("pastConfirmModal");
  const body = document.getElementById("pastConfirmModalBody");
  const titleEl = document.getElementById("pastConfirmModalTitle");
  if (!modal || !body) return;

  const blk =
    (state.unconfirmedPastBlocks || []).find((b) => b.block_id === blockId) ||
    (state.currentSchedule?.blocks || []).find((b) => b.block_id === blockId);
  if (!blk) return;

  const dur = Math.max(15, Number(blk.duration_min || (blk.end_slot - blk.start_slot) * 15));
  if (titleEl) {
    titleEl.textContent = conflictReport
      ? "⚠️ Không đủ giờ trống trước hạn chót"
      : "Xác nhận công việc đã qua giờ";
  }

  if (!conflictReport) {
    body.innerHTML = `
      <div style="display:flex;flex-direction:column;gap:12px;">
        <div style="padding:10px 12px;border-radius:10px;background:color-mix(in srgb, #ef4444 10%, var(--p-surface));border:1px solid rgba(239,68,68,0.35);">
          <div style="font-weight:700;font-size:14px;">${esc(blk.title)}</div>
          <div class="mono" style="font-size:12px;color:var(--p-muted);margin-top:3px;">
            Khung giờ đã qua: ${esc(humanizeWeekdaysVi(blk.day))} · ${esc(blk.start_time)}–${esc(blk.end_time)} (${dur} phút)
          </div>
        </div>
        <p style="font-size:12.5px;color:var(--p-muted);margin:0;">
          Bạn đã hoàn thành phiên công việc này chưa? Nếu <strong>Đã hoàn thành</strong>, ô này sẽ được xóa gọn khỏi lịch quá khứ. Nếu <strong>Chưa hoàn thành</strong>, hệ thống sẽ tự động xếp lại vào lịch hiện tại và tương lai.
        </p>
        <div style="display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap;padding-top:4px;">
          <button type="button" class="btn btn-primary" id="btnPastModalDone">✅ Đã hoàn thành (Xóa khỏi lịch)</button>
          <button type="button" class="btn btn-tonal" id="btnPastModalNotDone">⏳ Chưa hoàn thành (Xếp lại)</button>
        </div>
      </div>
    `;
    body.querySelector("#btnPastModalDone")?.addEventListener("click", () => {
      confirmPastBlockDone(blockId, callbacks);
    });
    body.querySelector("#btnPastModalNotDone")?.addEventListener("click", () => {
      handlePastBlockIncomplete(blockId, "AUTO_TRY", callbacks);
    });
  } else {
    const rescueBtns = (conflictReport.rescue_options || [])
      .map(
        (opt, i) => `
        <button type="button"
                class="btn ${i === 0 ? "btn-primary" : ""}"
                style="justify-content:flex-start;text-align:left;padding:9px 12px;height:auto;white-space:normal;"
                data-past-rescue-code="${esc(opt.code)}">
          <div>
            <div style="font-weight:600;font-size:12.5px;">${esc(opt.label_vi)}</div>
            <div style="font-size:11.5px;opacity:0.82;font-weight:400;">${esc(opt.description_vi || "")}</div>
          </div>
        </button>`
      )
      .join("");

    body.innerHTML = `
      <div style="display:flex;flex-direction:column;gap:10px;">
        <div style="font-size:13px;line-height:1.45;">
          ${esc(conflictReport.message_vi).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")}
        </div>
        <div style="display:flex;flex-direction:column;gap:7px;">
          ${rescueBtns}
        </div>
      </div>
    `;

    body.querySelectorAll("[data-past-rescue-code]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const code = btn.getAttribute("data-past-rescue-code");
        if (code === "OPEN_MANUAL_WORKBENCH") {
          modal.classList.remove("open");
          state.unconfirmedPastBlocks = (state.unconfirmedPastBlocks || []).filter((b) => b.block_id !== blockId);
          openManualWorkbenchModal(
            {
              extraTrayCell: {
                cell_id: `CELL_${Math.random().toString(36).slice(2, 7).toUpperCase()}`,
                task_id: blk.task_id || `TASK_${Date.now()}`,
                title: blk.title || "Công việc xếp lại",
                duration_min: dur,
                category: blk.category || "ASSIGNMENT",
                priority: Number(blk.priority || 2),
                cognitive_load: Number(blk.cognitive_load || 2),
                due: blk.due || conflictReport.earliest_fit_end_iso || null,
              },
            },
            callbacks
          );
          callbacks.onPersistAndRender?.();
        } else {
          handlePastBlockIncomplete(blockId, code, callbacks);
        }
      });
    });
  }

  modal.classList.add("open");
}

// ============================================================================
// 2. HEADER WEEKLY SUNDAY `+1` NOTIFICATION & 4-QUESTION FEELING REVIEW (`Q3`)
// ============================================================================

/**
 * Rule (`Q3`): Every Sunday adds at most `+1` reminder to `weeklyReviewPendingCount`
 * (tracked by unique Sunday ISO date so refreshing on Sunday never double-counts).
 */
export function syncSundayWeeklyNotification() {
  const wsDate = parseWeekStartDate(state.commitments?.planning_week_start);
  const nowSlot = resolveNowSlot(state.commitments);
  const todayIdx = Math.max(0, slotToDayIndex(nowSlot));
  const curDate = addDays(wsDate, todayIdx);

  if (!Array.isArray(state.countedSundayKeys)) {
    state.countedSundayKeys = [];
  }
  if (typeof state.weeklyReviewPendingCount !== "number") {
    state.weeklyReviewPendingCount = 0;
  }

  if (curDate.getDay() === 0) {
    const sunKey = fmtISODate(curDate);
    if (!state.countedSundayKeys.includes(sunKey)) {
      state.countedSundayKeys.push(sunKey);
      state.weeklyReviewPendingCount += 1;
      return true;
    }
  }
  return false;
}

export function renderWeeklyReviewBadge() {
  syncSundayWeeklyNotification();
  const badge = document.getElementById("weeklyReviewBadge");
  const btn = document.getElementById("btnWeeklyBioReview");
  if (!badge || !btn) return;

  const count = Math.max(0, Number(state.weeklyReviewPendingCount || 0));
  if (count > 0) {
    badge.hidden = false;
    badge.textContent = `+${count}`;
    btn.title = `Có ${count} lời nhắc đánh giá Nhịp sinh học cuối tuần (Chủ Nhật)`;
  } else {
    badge.hidden = true;
    badge.textContent = "0";
    btn.title = "Đánh giá cảm nhận & cập nhật trọng số Nhịp sinh học hằng tuần";
  }
}

const WEEKLY_FEELING_QUESTIONS = [
  {
    id: "f1_best_window",
    q: "1. Tuần vừa rồi, buổi nào bạn thấy ngồi học dễ vào và thoải mái nhất?",
    opts: [
      { val: "MORNING", label: "🌅 Buổi sáng — đầu óc sáng suốt nhất" },
      { val: "AFTERNOON", label: "☀️ Buổi trưa – chiều — làm việc trôi chảy nhất" },
      { val: "EVENING", label: "🌙 Buổi tối — yên tĩnh, có hứng học nhất" },
      { val: "SAME", label: "😊 Mọi buổi vẫn ổn như hiện tại" },
    ],
  },
  {
    id: "f2_density_feel",
    q: "2. Lịch học tuần qua có làm bạn thấy bị ngợp hay mệt cuối ngày không?",
    opts: [
      { val: "OK", label: "🌿 Vừa sức, mình theo kịp thoải mái" },
      { val: "TOO_DENSE", label: "😮‍💨 Hơi dày quá, cuối ngày dễ bị đuối" },
      { val: "LIGHT", label: "⚡ Khá nhàn, mình vẫn còn dư sức" },
    ],
  },
  {
    id: "f3_session_feel",
    q: "3. Mỗi lần ngồi học hiện tại bạn thấy thời gian dài ngắn thế nào?",
    opts: [
      { val: "OK", label: "👍 Đang vừa vặn với mình rồi" },
      { val: "TOO_LONG", label: "✂️ Ngồi hơi lâu dễ mỏi, mình muốn chia ngắn hơn" },
      { val: "WANT_LONGER", label: "🚀 Hơi vụn, mình thích ngồi liền một mạch dài hơn" },
    ],
  },
  {
    id: "f4_buffer_feel",
    q: "4. Thời gian dành cho mỗi bài tập tuần qua có đủ thong thả cho bạn làm không?",
    opts: [
      { val: "OK", label: "🎯 Vừa khít, làm xong đúng lúc" },
      { val: "TOO_TIGHT", label: "⏳ Hơi gấp, bài hay làm lâu hơn nên cần chừa dư giờ thêm" },
      { val: "TOO_LOOSE", label: "🍃 Đang chừa hơi dư quá, thu gọn lại một chút cũng được" },
    ],
  },
];

export function openWeeklyBioReviewModal(callbacks) {
  const modal = document.getElementById("weeklyBioReviewModal");
  const body = document.getElementById("weeklyBioReviewModalBody");
  if (!modal || !body) return;

  const answers = {}; // Step-by-step: must answer current question to proceed to next!
  let step = 0;
  let resultData = null;
  let busy = false;
  let autoAdvanceTimer = null;

  const renderModalContent = () => {
    const missedCount = (state.incompletePastLogs || []).length;
    const doneCount = (state.completedHistory || []).length;

    if (!resultData) {
      const total = WEEKLY_FEELING_QUESTIONS.length;
      const curItem = WEEKLY_FEELING_QUESTIONS[step];
      const chosenVal = answers[curItem.id] || null;

      const dotsHtml = WEEKLY_FEELING_QUESTIONS.map((_, i) => {
        const cls = i < step ? "is-done" : i === step ? "is-active" : "";
        return `<div class="quiz-step-dot ${cls}"></div>`;
      }).join("");

      const optsHtml = curItem.opts
        .map((o) => {
          const isChosen = chosenVal === o.val;
          return `
            <button type="button"
                    class="quiz-spotlight-opt ${isChosen ? "is-chosen" : ""}"
                    data-wk-val="${o.val}">
              <span>${esc(o.label)}</span>
              <span class="quiz-opt-radio">${isChosen ? "✓" : ""}</span>
            </button>`;
        })
        .join("");

      body.innerHTML = `
        <div style="display:flex;flex-direction:column;gap:15px;padding:4px 2px;">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;padding:8px 12px;border-radius:10px;background:var(--p-surface-2, var(--p-surface));border:1px solid var(--p-border);font-size:12.5px;">
            <span>😊 Tuần qua bạn đã làm xong <strong>${doneCount}</strong> việc${missedCount > 0 ? ` · còn <strong>${missedCount}</strong> việc bị trễ nhịp` : ""}</span>
            <span class="badge badge-info">Câu ${step + 1} / ${total}</span>
            ${
              state.developerMode
                ? `<button type="button" class="btn btn-sm" id="btnSimSundayPlusOne">🧪 +1 Chủ Nhật</button>`
                : ""
            }
          </div>
          <div class="quiz-step-dots">${dotsHtml}</div>
          <div class="quiz-question-box">${esc(curItem.q.replace(/^\d+\.\s*/, ""))}</div>
          <div class="quiz-spotlight-options">${optsHtml}</div>
          <div class="modal-footer" style="padding:6px 0 0;border-top:none;justify-content:space-between;gap:8px;">
            <button type="button" class="btn" id="btnWkStepPrev" ${step === 0 || busy ? "disabled" : ""}>← Quay lại</button>
            ${
              step < total - 1
                ? `<button type="button" class="btn btn-primary" id="btnWkStepNext" ${!chosenVal ? "disabled" : ""}>Tiếp theo →</button>`
                : `<button type="button" class="btn btn-primary" id="btnSubmitWeeklyFeeling" ${!chosenVal || busy ? "disabled" : ""}>
                    ${busy ? "Đang xem lại tuần qua..." : "✨ Xem gợi ý cho tuần tới"}
                  </button>`
            }
          </div>
        </div>
      `;

      body.querySelector("#btnSimSundayPlusOne")?.addEventListener("click", () => {
        state.weeklyReviewPendingCount = Number(state.weeklyReviewPendingCount || 0) + 1;
        renderWeeklyReviewBadge();
        callbacks.onPersistAndRender?.();
        callbacks.onToast?.("🔔 Đã cộng +1 thông báo nhắc nhở Chủ Nhật!", "ok");
      });

      body.querySelector("#btnWkStepPrev")?.addEventListener("click", () => {
        if (autoAdvanceTimer) {
          window.clearTimeout(autoAdvanceTimer);
          autoAdvanceTimer = null;
        }
        if (step > 0) {
          step -= 1;
          renderModalContent();
        }
      });

      body.querySelector("#btnWkStepNext")?.addEventListener("click", () => {
        if (autoAdvanceTimer) {
          window.clearTimeout(autoAdvanceTimer);
          autoAdvanceTimer = null;
        }
        if (answers[curItem.id] && step < total - 1) {
          step += 1;
          renderModalContent();
        }
      });

      body.querySelectorAll("[data-wk-val]").forEach((btn) => {
        btn.addEventListener("click", () => {
          if (busy) return;
          if (autoAdvanceTimer) {
            window.clearTimeout(autoAdvanceTimer);
            autoAdvanceTimer = null;
          }
          answers[curItem.id] = btn.getAttribute("data-wk-val");
          renderModalContent();
          if (step < total - 1) {
            const expectedStep = step;
            autoAdvanceTimer = window.setTimeout(() => {
              autoAdvanceTimer = null;
              if (step === expectedStep && modal.classList.contains("open") && step < total - 1 && answers[curItem.id]) {
                step += 1;
                renderModalContent();
              }
            }, 230);
          }
        });
      });

      body.querySelector("#btnSubmitWeeklyFeeling")?.addEventListener("click", async () => {
        if (autoAdvanceTimer) {
          window.clearTimeout(autoAdvanceTimer);
          autoAdvanceTimer = null;
        }
        if (!answers[curItem.id] || busy) return;
        busy = true;
        renderModalContent();
        try {
          resultData = await api.evaluateWeeklyBioReview({
            workspace_id: state.workspaceId,
            commitments: state.commitments,
            feelings: answers,
            incomplete_past_logs: state.incompletePastLogs || [],
            completed_history: state.completedHistory || [],
          });
        } catch (err) {
          callbacks.onToast?.(`Lỗi đánh giá tuần: ${err.message}`, "danger");
        } finally {
          busy = false;
          renderModalContent();
        }
      });
      return;
    }

    // Render readable human-language conclusions (`M5_more02` Line 18)
    const bulletsHtml = (resultData.conclusions_vi || [])
      .map(
        (line) => `
        <div style="padding:10px 12px;border-radius:10px;background:color-mix(in srgb, var(--p-accent) 9%, var(--p-surface));border:1px solid color-mix(in srgb, var(--p-accent) 30%, var(--p-border));font-size:13px;line-height:1.45;">
          ${esc(line).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")}
        </div>`
      )
      .join("");

    const barsHtml = (resultData.human_summary?.period_mood_bars || [])
      .map(
        (b) => `
        <div class="bio-mood-bar-row" style="grid-template-columns:135px 1fr 125px;">
          <span>${esc(b.label_vi)}</span>
          <div class="bio-mood-track"><div class="bio-mood-fill" style="width:${b.pct}%;"></div></div>
          <strong style="text-align:right;font-size:12px;">${b.pct >= 82 ? "Rất hợp gu" : b.pct >= 62 ? "Khá ổn" : "Nghỉ nhẹ"} (${b.pct}%)</strong>
        </div>`
      )
      .join("");

    body.innerHTML = `
      <div style="display:flex;flex-direction:column;gap:13px;">
        <div style="font-size:15px;font-weight:700;color:var(--p-accent);">
          💌 Đôi điều mình rút ra cho tuần tới của bạn:
        </div>
        <div style="display:flex;flex-direction:column;gap:9px;">
          ${bulletsHtml}
        </div>
        <div style="padding:12px 14px;border-radius:12px;background:var(--p-surface-2, var(--p-surface));border:1px solid var(--p-border);display:flex;flex-direction:column;gap:8px;">
          <strong style="font-size:12.5px;color:var(--p-muted);">Nhịp học gợi ý theo từng buổi cho tuần mới:</strong>
          ${barsHtml}
        </div>
        <div class="modal-footer" style="padding:8px 0 0;border-top:none;justify-content:space-between;">
          <button type="button" class="btn btn-ghost" id="btnWkKeepCurrent">Cứ giữ như cũ</button>
          <button type="button" class="btn btn-primary" id="btnWkApplyNewWeights">👍 Đồng ý, sắp lịch tuần tới như vậy nhé!</button>
        </div>
      </div>
    `;

    body.querySelector("#btnWkKeepCurrent")?.addEventListener("click", () => {
      state.weeklyReviewPendingCount = Math.max(0, Number(state.weeklyReviewPendingCount || 0) - 1);
      modal.classList.remove("open");
      renderWeeklyReviewBadge();
      callbacks.onPersistAndRender?.();
    });

    body.querySelector("#btnWkApplyNewWeights")?.addEventListener("click", () => {
      state.weeklyReviewPendingCount = Math.max(0, Number(state.weeklyReviewPendingCount || 0) - 1);
      state.incompletePastLogs = []; // Clear reviewed logs for fresh next week
      state.bioQuizCompletedOnce = true;
      try {
        localStorage.setItem("smartschedule_bio_quiz_done", "1");
      } catch {}
      modal.classList.remove("open");
      callbacks.onApplyBioCommitmentsPatch?.(resultData.updated_commitments, "Đã cập nhật Nhịp sinh học tuần mới!");
    });
  };

  renderModalContent();
  modal.classList.add("open");
}
