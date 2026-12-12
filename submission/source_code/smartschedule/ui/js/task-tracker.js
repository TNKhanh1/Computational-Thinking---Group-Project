/**
 * Minimal Finished & Unfinished User Task Tracker Modal (`#taskTrackerModal`).
 * Displays ONLY user-given tasks (never fixed commitments like classes/meals/sleep).
 */

import { state } from "./state.js";
import { CATEGORY_LABELS, esc, humanizeWeekdaysVi } from "./utils.js";

let _activeTab = "unfinished"; // "unfinished" | "finished"
let _lastCallbacks = {};

function _collectUnfinishedUserTasks() {
  const activeTasks = Array.isArray(state.tasks) ? state.tasks : [];
  const activeIds = new Set(activeTasks.map((t) => String(t.task_id || "")));
  const schedBlocks = Array.isArray(state.currentSchedule?.blocks) ? state.currentSchedule.blocks : [];

  const items = activeTasks.map((t) => {
    const blk = schedBlocks.find((b) => b.task_id === t.task_id) || null;
    const slotText = blk
      ? `${humanizeWeekdaysVi(blk.day)} ${blk.start_time}–${blk.end_time}`
      : t.deadline_day
        ? `Hạn: ${humanizeWeekdaysVi(t.deadline_day)} ${t.deadline_time || "23:59"}`
        : "Chưa xếp lịch";
    return {
      source: "ACTIVE_TASK",
      task_id: String(t.task_id || ""),
      block_id: blk?.block_id || null,
      title: String(t.title || t.task_id || "Công việc"),
      category: t.category || "ASSIGNMENT",
      duration_min: Math.max(15, Number(t.duration_min || 60)),
      attachmentCount: Array.isArray(t.attachments) ? t.attachments.length : 0,
      slotText,
      isPastUnconfirmed: false,
    };
  });

  // Include any unconfirmed past study blocks whose parent task is no longer in state.tasks
  for (const ub of state.unconfirmedPastBlocks || []) {
    const tid = String(ub.task_id || ub.block_id || "");
    if (!tid || activeIds.has(tid)) continue;
    activeIds.add(tid);
    items.push({
      source: "PAST_UNCONFIRMED",
      task_id: tid,
      block_id: ub.block_id || null,
      title: String(ub.title || tid),
      category: ub.category || "ASSIGNMENT",
      duration_min: Math.max(15, Number(ub.duration_min || 60)),
      slotText: `${humanizeWeekdaysVi(ub.day || "")} ${ub.start_time || ""}–${ub.end_time || ""} (Đã qua giờ)`,
      isPastUnconfirmed: true,
    });
  }

  return items;
}

export function renderTaskTrackerModal(callbacks = _lastCallbacks) {
  _lastCallbacks = callbacks || _lastCallbacks;
  const modal = document.getElementById("taskTrackerModal");
  const body = document.getElementById("taskTrackerModalBody");
  if (!modal || !body) return;

  const unfinished = _collectUnfinishedUserTasks();
  const finished = Array.isArray(state.completedHistory) ? state.completedHistory : [];

  const listHtml =
    _activeTab === "unfinished"
      ? unfinished.length > 0
        ? `<div class="tracker-list">
            ${unfinished
              .map(
                (item) => `
              <div class="tracker-row">
                <div class="tracker-row-main">
                  <div class="tracker-row-title">
                    <strong>${esc(item.title)}</strong>
                    <span class="badge badge-neutral">${esc(CATEGORY_LABELS[item.category] || item.category)}</span>
                    ${item.attachmentCount > 0 ? `<span class="badge badge-info">📎 ${item.attachmentCount} tệp</span>` : ""}
                    ${item.isPastUnconfirmed ? `<span class="badge badge-danger">Quá giờ</span>` : ""}
                  </div>
                  <div class="tracker-row-meta mono">${item.duration_min}p · ${esc(item.slotText)}</div>
                </div>
                <div class="tracker-row-actions">
                  <button type="button" class="btn btn-sm btn-primary" data-tracker-done="${esc(item.task_id)}" data-tracker-block="${esc(item.block_id || "")}">✓ Xong</button>
                  ${
                    item.source === "ACTIVE_TASK"
                      ? `<button type="button" class="btn btn-sm btn-ghost" data-tracker-edit="${esc(item.task_id)}" title="Sửa công việc">✏️</button>`
                      : ""
                  }
                </div>
              </div>`
              )
              .join("")}
          </div>`
        : `<div class="tracker-empty">🎉 Bạn không còn công việc nào chưa hoàn thành!</div>`
      : finished.length > 0
        ? `<div class="tracker-list">
            ${finished
              .map((c) => {
                const when = c.day && c.start_time ? `${humanizeWeekdaysVi(c.day)} ${c.start_time}–${c.end_time || ""}` : c.scheduled_date_ymd || "";
                return `
                  <div class="tracker-row is-done">
                    <div class="tracker-row-main">
                      <div class="tracker-row-title">
                        <strong>${esc(c.title || c.task_id)}</strong>
                        <span class="badge badge-ok">Đã xong</span>
                      </div>
                      <div class="tracker-row-meta mono">${Number(c.actual_min || c.planned_min || 60)}p${when ? ` · ${esc(when)}` : ""}</div>
                    </div>
                    <div class="tracker-row-actions">
                      <button type="button" class="btn btn-sm btn-ghost" data-tracker-del-done="${esc(c.id)}" title="Xóa khỏi lịch sử">🗑️</button>
                    </div>
                  </div>`;
              })
              .join("")}
          </div>`
        : `<div class="tracker-empty">Chưa có công việc nào được đánh dấu hoàn thành.</div>`;

  body.innerHTML = `
    <div class="tracker-tabs" role="tablist">
      <button type="button" class="tracker-tab ${_activeTab === "unfinished" ? "active" : ""}" data-tracker-tab="unfinished">
        ⏳ Chưa hoàn thành <span class="badge badge-neutral mono">${unfinished.length}</span>
      </button>
      <button type="button" class="tracker-tab ${_activeTab === "finished" ? "active" : ""}" data-tracker-tab="finished">
        ✅ Đã hoàn thành <span class="badge badge-ok mono">${finished.length}</span>
      </button>
    </div>
    ${listHtml}
  `;

  body.querySelectorAll("[data-tracker-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      _activeTab = btn.getAttribute("data-tracker-tab") === "finished" ? "finished" : "unfinished";
      renderTaskTrackerModal(_lastCallbacks);
    });
  });

  body.querySelectorAll("[data-tracker-done]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const tid = btn.getAttribute("data-tracker-done");
      const bid = btn.getAttribute("data-tracker-block") || null;
      await _lastCallbacks.onCompleteTaskFromTracker?.({ task_id: tid, block_id: bid });
      if (modal.classList.contains("open")) {
        renderTaskTrackerModal(_lastCallbacks);
      }
    });
  });

  body.querySelectorAll("[data-tracker-edit]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const tid = btn.getAttribute("data-tracker-edit");
      modal.classList.remove("open");
      if (tid) _lastCallbacks.onEditTask?.(tid);
    });
  });

  body.querySelectorAll("[data-tracker-del-done]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = btn.getAttribute("data-tracker-del-done");
      if (id) await _lastCallbacks.onDeleteCompletedHistory?.(id);
      if (modal.classList.contains("open")) {
        renderTaskTrackerModal(_lastCallbacks);
      }
    });
  });
}

export function openTaskTrackerModal(initialTab = "unfinished", callbacks = {}) {
  _activeTab = initialTab === "finished" ? "finished" : "unfinished";
  renderTaskTrackerModal(callbacks);
  document.getElementById("taskTrackerModal")?.classList.add("open");
}
