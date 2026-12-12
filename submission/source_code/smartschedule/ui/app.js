/**
 * SmartSchedule UI — Chat-First Workspace Coordinator + Synchronized Weekly Copilot & Developer Mode.
 * Wires:
 *   - Left Vertical Collapsible Taskbar Slider (#leftNavSidebar) + Developer Mode toggle (#chkDeveloperMode)
 *   - Default Spacious Chat Frame (#viewChat) & Right Calendar Copilot (#calendarCopilotDrawer) via /api/chat/turn
 *   - Weekly Calendar with live transition animations, Overload Rescue, & Past-Time Alerts
 *   - Developer Side Panel (6 solvers incl. HYBRID_ALNS, Testing_System v2.1, Focus Timer M7/EWMA)
 */

import { api } from "./js/api.js";
import { renderChatWorkspaces, renderDevHiddenTaskInspector } from "./js/chat-assistant.js";
import {
  openManualWorkbenchModal,
  openOptionPreviewModal,
  regenerateProposalOptions,
  renderDailyProgressBar,
} from "./js/chat-options-workbench.js";
import {
  harvestUnconfirmedPastBlocks,
  openPastConfirmModal,
  openWeeklyBioReviewModal,
  renderUnconfirmedPastDrawer,
  renderWeeklyReviewBadge,
} from "./js/past-and-weekly-review.js";
import { renderInputModal } from "./js/input-drawer.js";
import {
  renderBlockInspectorModal,
  renderDisruptionModal,
  renderOverloadModal,
  renderTestSuitePopover,
  showToast,
} from "./js/modals.js";
import { renderOnboardingModal } from "./js/onboarding.js";
import { createLiveFocusController } from "./js/live-focus-bar.js";
import { renderQuickAddTaskModal } from "./js/quick-add-task.js";
import { openTaskTrackerModal, renderTaskTrackerModal } from "./js/task-tracker.js";
import { renderBenchmarkView } from "./js/render-benchmark.js";
import { renderBiorhythmView } from "./js/render-biorhythm.js";
import { renderCalendarView } from "./js/render-calendar.js";
import { renderListView } from "./js/render-list.js";
import { renderShowcaseView } from "./js/render-showcase.js";
import { renderWeightsView } from "./js/render-weights.js";
import { buildApiPayload, findChatMessageById, invalidateSolverCaches, serializeChatMessages, state } from "./js/state.js";
import { canUndo, captureUndoSnapshot, commitUndoSnapshot, popUndoSnapshot, pushUndoSnapshot } from "./js/undo-history.js";
import {
  WEEKDAYS_EN,
  WEEKDAYS_VI_FULL,
  WEEKDAYS_VI_SHORT,
  addDays,
  computeSleepHours,
  computeVisibleCalendarHourRange,
  esc,
  fmtDDMM,
  fmtISODate,
  formatLocalIsoWithOffset,
  getAttachmentTypeMeta,
  getCurrentRealWeekAnchors,
  getVerdictBadge,
  getWakeBufferSegmentsForDay,
  humanizeWeekdaysVi,
  mergeImportedIcsItems,
  minToHHMM,
  normalizeEvaluation,
  parseHHMMToMin,
  parseWeekStartDate,
  resolveNowDayOffset,
  resolveNowExactMinute,
  resolveNowSlot,
  slotToDayIndex,
} from "./js/utils.js";

// ============================================================================
// BOOTSTRAP, REAL-TIME CLOCK & PERSISTENCE
// ============================================================================

let realTimeTickerId = null;
let liveFocusController = null;

function ensureLiveFocusController() {
  if (!liveFocusController) {
    const barEl = document.getElementById("liveFocusFloatingBar");
    liveFocusController = createLiveFocusController(barEl, {
      onComplete: async (blk, elapsedMin) => {
        await _completeBlockAndFreeSchedule(blk, elapsedMin, { closeInspector: false });
      },
    });
  }
  return liveFocusController;
}

function updateLiveNowIndicatorInPlace() {
  const nowMinInDay = resolveNowExactMinute(state.commitments);
  const nowDayOffset = resolveNowDayOffset(state.commitments);
  const lines = document.querySelectorAll("[data-live-now-line]");
  const isSampleClock = Boolean(state.isDevSample);
  if (state.activeView === "calendar" && lines.length === 0 && !isSampleClock) {
    // Line may have just entered visible hours (e.g. 05:59 -> 06:00 or dynamic wake time)
    const { startHour, endHour } = computeVisibleCalendarHourRange(
      state.commitments.sleep_schedule,
      state.hideSleepHours
    );
    if (nowMinInDay >= startHour * 60 && nowMinInDay <= endHour * 60) {
      renderAll();
      return;
    }
  }
  lines.forEach((lineEl) => {
    const renderedDay = Number(lineEl.getAttribute("data-live-now-line"));
    if (nowDayOffset !== null && Number.isFinite(renderedDay) && renderedDay !== nowDayOffset) {
      renderAll();
      return;
    }
    const startHour = Number(lineEl.getAttribute("data-start-hour") || 6);
    const pxPerMin = Number(lineEl.getAttribute("data-px-per-min") || 58 / 60);
    lineEl.style.top = `${Math.max(0, (nowMinInDay - startHour * 60) * pxPerMin)}px`;
    const pill = lineEl.querySelector("[data-live-now-pill]");
    if (pill) {
      pill.textContent = isSampleClock ? `Mẫu · ${minToHHMM(nowMinInDay)}` : minToHHMM(nowMinInDay);
    }
  });
  renderDailyProgressBar();
}

function syncCommitmentsToRealTime() {
  if (!state.commitments) return { weekChanged: false, dayChanged: false, minuteChanged: false };
  const anchors = getCurrentRealWeekAnchors();
  const prevDay = resolveNowDayOffset(state.commitments);
  const weekChanged = state.commitments.planning_week_start !== anchors.planning_week_start;
  const minuteChanged = state.commitments.now !== anchors.now;
  state.commitments.planning_week_start = anchors.planning_week_start;
  state.commitments.now = anchors.now;
  const nextDay = resolveNowDayOffset(state.commitments);
  const dayChanged = prevDay !== nextDay;
  return { weekChanged, dayChanged, minuteChanged };
}

async function _tickRealTimeClock() {
  if (state.isDevSample || state.chatBusy) return;
  const { weekChanged, dayChanged, minuteChanged } = syncCommitmentsToRealTime();
  if (weekChanged) {
    invalidateSolverCaches();
    await solveActiveSolver(true);
    await persistWorkspace(true);
  } else if (dayChanged) {
    harvestUnconfirmedPastBlocks();
    await persistWorkspace(true);
    renderAll();
  } else if (minuteChanged) {
    if (harvestUnconfirmedPastBlocks()) {
      await persistWorkspace(true);
      renderAll();
    } else {
      updateLiveNowIndicatorInPlace();
    }
  }
}

function startRealTimeClockTicker() {
  if (realTimeTickerId !== null) return;
  realTimeTickerId = window.setInterval(() => {
    _tickRealTimeClock();
  }, 15000);
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") _tickRealTimeClock();
  });
  window.addEventListener("focus", () => {
    _tickRealTimeClock();
  });
}

async function initRealTimeEmptyWeek({
  keepProfile = false,
  openOnboardingIfNew = false,
  resetStorage = false,
  notify = false,
} = {}) {
  const sleep = keepProfile ? state.commitments?.sleep_schedule || {} : {};
  const sleepStart = sleep.daily_start_time || "23:30";
  const sleepEnd = sleep.daily_end_time || "06:30";
  const focusPref = (keepProfile ? state.commitments?.focus_preference : null) || "BALANCED";
  const estHabit = (keepProfile ? state.commitments?.estimate_habit : null) || "SOMETIMES";

  if (resetStorage) {
    await api.deleteState(state.workspaceId).catch(() => { });
  }

  try {
    const res = await api.initRealWeek({
      workspace_id: state.workspaceId,
      sleep_start: sleepStart,
      sleep_end: sleepEnd,
      focus_preference: focusPref,
      estimate_habit: estHabit,
    });
    state.commitments = res.commitments || state.commitments;
    state.tasks = res.tasks || [];
    state.pinnedBlocks = res.pinned_blocks || [];
  } catch {
    state.tasks = [];
    state.pinnedBlocks = [];
  }

  syncCommitmentsToRealTime();
  if (state.commitments) {
    state.commitments.horizon_days = Math.max(14, Number(state.commitments.horizon_days) || 14);
  }
  state.completedBlocks = {};
  state.completedHistory = [];
  state.unconfirmedPastBlocks = [];
  state.incompletePastLogs = [];
  state.deferredUnplacedItems = [];
  state.chatMessages = [];
  state.copilotMessages = [];
  state.pendingChatDraft = null;
  state.copilotPendingDraft = null;
  state.pendingAttachments = [];
  state.copilotPendingAttachments = [];
  state.disruptionPreset = null;
  state.overrunPreset = null;
  state.edgeCaseBanner = null;
  state.overloadPreview = null;
  state.isDevSample = false;
  state.suiteLabel = "Lịch tuần hiện tại";
  state.suiteMeta = null;
  state.viewWeekOffset = 0;
  const initTodayIdx = Math.max(0, slotToDayIndex(resolveNowSlot(state.commitments)));
  state.scrubberStartDay = initTodayIdx >= 4 ? Math.min(7, Math.max(0, initTodayIdx - 2)) : 0;
  invalidateSolverCaches();

  await solveActiveSolver(true);
  await persistWorkspace(true);

  if (notify) {
    showToast("🔄 Đã đặt lại lịch trống tuần hiện tại (Real-time).", "ok");
  }
  if (openOnboardingIfNew && !localStorage.getItem("smartschedule_onboarded")) {
    openOnboardingModal();
  }
}

async function restoreNormalRealTimeWorkspace() {
  state.isDevSample = false;
  try {
    const saved = await api.loadState(state.workspaceId);
    if (saved?.exists && saved.state?.commitments && Array.isArray(saved.state?.tasks) && !saved.state?.isDevSample) {
      applyLoadedState(saved.state, saved.state.suiteLabel || "Lịch trình của bạn");
      state.isDevSample = false;
      syncCommitmentsToRealTime();
      state.viewWeekOffset = 0;
      state.scrubberStartDay = 0;
      await solveActiveSolver(true);
      return;
    }
  } catch {
    // Fall through to clean real-time week initialization
  }
  await initRealTimeEmptyWeek({ keepProfile: false, openOnboardingIfNew: false, notify: false });
}

async function bootstrap() {
  applyTheme(state.theme, false);
  setLeftSidebarOpen(state.leftSidebarOpen);
  setCopilotCollapsed(state.copilotCollapsed);
  setDeveloperMode(state.developerMode, false);
  wireStaticListeners();
  setActiveView(state.activeView || "chat", false);

  try {
    const [solversRes, catalogRes, calRes, chatStatusRes] = await Promise.all([
      api.getSolvers(),
      api.getCatalog(),
      api.getCalibration(state.workspaceId).catch(() => null),
      api.getChatStatus().catch(() => null),
    ]);
    if (solversRes?.solvers?.length) state.solvers = solversRes.solvers;
    state.catalog = catalogRes;
    state.calibration = calRes;
    if (chatStatusRes) state.chatBrainStatus = chatStatusRes;
    renderCalibrationAdvisory();
  } catch (err) {
    showToast(`Không tải được danh mục khởi tạo: ${err.message}`, "danger");
  }

  try {
    const saved = await api.loadState(state.workspaceId);
    if (saved?.exists && saved.state?.commitments && Array.isArray(saved.state?.tasks) && !saved.state?.isDevSample) {
      applyLoadedState(saved.state, saved.state.suiteLabel || "Lịch trình của bạn");
      state.hasCompletedOnboarding = true;
      state.isDevSample = false;
      syncCommitmentsToRealTime();
      state.scrubberStartDay = 0;
      await solveActiveSolver(true);
      startRealTimeClockTicker();
      return;
    }
  } catch {
    // Fall through to real-time empty week init
  }

  await initRealTimeEmptyWeek({ openOnboardingIfNew: true });
  startRealTimeClockTicker();
}

function applyLoadedState(savedObj, label) {
  state.commitments = savedObj.commitments;
  if (state.commitments && !savedObj.isDevSample) {
    const savedH = Number(state.commitments.horizon_days);
    state.commitments.horizon_days = savedH === 7 || savedH === 14 ? savedH : 14;
  }
  state.tasks = savedObj.tasks || [];
  state.pinnedBlocks = savedObj.pinnedBlocks || savedObj.pinned_blocks || [];
  state.completedBlocks = savedObj.completedBlocks || {};
  state.completedHistory = Array.isArray(savedObj.completedHistory) ? savedObj.completedHistory.slice(0, 100) : [];
  state.unconfirmedPastBlocks = Array.isArray(savedObj.unconfirmedPastBlocks) ? savedObj.unconfirmedPastBlocks : [];
  state.incompletePastLogs = Array.isArray(savedObj.incompletePastLogs) ? savedObj.incompletePastLogs.slice(0, 60) : [];
  state.deferredUnplacedItems = Array.isArray(savedObj.deferredUnplacedItems) ? savedObj.deferredUnplacedItems : [];
  if (typeof savedObj.bioQuizCompletedOnce === "boolean") {
    state.bioQuizCompletedOnce = savedObj.bioQuizCompletedOnce;
  }
  if (typeof savedObj.weeklyReviewPendingCount === "number") {
    state.weeklyReviewPendingCount = savedObj.weeklyReviewPendingCount;
  }
  if (Array.isArray(savedObj.countedSundayKeys)) {
    state.countedSundayKeys = savedObj.countedSundayKeys;
  }
  state.chatMessages = Array.isArray(savedObj.chatMessages) ? savedObj.chatMessages.slice(-30) : [];
  state.copilotMessages = Array.isArray(savedObj.copilotMessages) ? savedObj.copilotMessages.slice(-30) : [];
  state.activeSolver = savedObj.activeSolver || savedObj.algorithm || "SCORED_GREEDY";
  state.isDevSample = Boolean(savedObj.isDevSample);
  state.suiteLabel = label || "Tùy chỉnh";
  state.disruptionPreset = savedObj.disruption || null;
  state.overrunPreset = savedObj.overrun_config || null;
  invalidateSolverCaches();
}

async function persistWorkspace(silent = true) {
  if (state.isDevSample && silent) return;
  try {
    await api.saveState(
      {
        suiteLabel: state.suiteLabel,
        isDevSample: Boolean(state.isDevSample),
        commitments: state.commitments,
        tasks: state.tasks,
        pinnedBlocks: state.pinnedBlocks,
        completedBlocks: state.completedBlocks,
        completedHistory: state.completedHistory || [],
        unconfirmedPastBlocks: state.unconfirmedPastBlocks || [],
        incompletePastLogs: state.incompletePastLogs || [],
        deferredUnplacedItems: state.deferredUnplacedItems || [],
        bioQuizCompletedOnce: Boolean(state.bioQuizCompletedOnce),
        weeklyReviewPendingCount: Number(state.weeklyReviewPendingCount || 0),
        countedSundayKeys: state.countedSundayKeys || [],
        chatMessages: serializeChatMessages(state.chatMessages, 30),
        copilotMessages: serializeChatMessages(state.copilotMessages, 30),
        activeSolver: state.activeSolver,
        currentSchedule: state.currentSchedule,
      },
      state.workspaceId
    );
    if (!silent) showToast("Đã lưu trạng thái lịch vào hệ thống.", "ok");
  } catch (err) {
    if (!silent) showToast(`Lỗi lưu trạng thái: ${err.message}`, "danger");
  }
}

// ============================================================================
// CHAT-FIRST CONVERSATIONAL TURN & LIVE CALENDAR TRANSITIONS
// ============================================================================

function computeScheduleDiff(prevBlocks, nextBlocks) {
  const prevById = new Map((prevBlocks || []).map((b) => [b.block_id, b]));
  const added = [];
  const moved = [];
  for (const b of nextBlocks || []) {
    const old = prevById.get(b.block_id);
    if (!old) {
      added.push(b.block_id);
    } else if (old.start_slot !== b.start_slot || old.end_slot !== b.end_slot || old.day !== b.day) {
      moved.push(b.block_id);
    }
  }
  return { added, moved };
}

function ensureCalendarShowsBlocks(candidateBlocks = []) {
  const list = Array.isArray(candidateBlocks) ? candidateBlocks : [];
  if (!list.length) return;
  const maxBlockDay = (state.currentSchedule?.blocks || []).reduce(
    (mx, b) => Math.max(mx, slotToDayIndex(b?.start_slot)),
    -1
  );
  const horizonDays = Math.max(
    7,
    Math.min(14, Math.max(Number(state.commitments?.horizon_days) || 7, maxBlockDay >= 7 ? 14 : 7))
  );
  const validDays = list
    .map((b) => (b && b.start_slot != null ? slotToDayIndex(b.start_slot) : -1))
    .filter((d) => d >= 0 && d < horizonDays)
    .sort((a, b) => a - b);
  if (!validDays.length) return;

  const isNarrow = window.innerWidth < 768;
  const requestedDays = Number(state.visibleDaysCount) || 7;
  const visibleCount = isNarrow ? Math.min(requestedDays, requestedDays === 1 ? 1 : 3) : requestedDays;
  const maxStart = horizonDays - 1;
  const clampedScrub = Math.max(0, Math.min(maxStart, Number(state.scrubberStartDay) || 0));
  const curOffset = Number(state.viewWeekOffset) || 0;
  const curStart = curOffset !== 0 ? curOffset * 7 : clampedScrub;
  const curEnd = curStart + visibleCount - 1;

  if (validDays.some((d) => d >= curStart && d <= curEnd)) return;

  const targetDay = validDays[0];
  if (visibleCount >= 7) {
    state.viewWeekOffset = Math.floor(targetDay / 7);
    state.scrubberStartDay = 0;
  } else {
    state.viewWeekOffset = 0;
    state.scrubberStartDay = Math.max(0, Math.min(maxStart, targetDay));
  }
}

function _foldViText(txt) {
  return String(txt || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[đĐ]/g, "d")
    .toLowerCase()
    .trim();
}

function _deferredDedupeKey(item) {
  return `${String(item?.kind || "TASK").toUpperCase()}::${_foldViText(item?.title || "")}::${String(item?.start_time || "")}::${String(item?.end_time || "")}`;
}

function mergeDeferredIntoSchedule(sched) {
  if (!sched || typeof sched !== "object") return sched;
  const deferred = Array.isArray(state.deferredUnplacedItems) ? state.deferredUnplacedItems : [];
  if (!deferred.length) return sched;

  const existing = Array.isArray(sched.unplaced_tasks) ? [...sched.unplaced_tasks] : [];
  const seenIds = new Set(existing.map((u) => String(u?.task_id || "")).filter(Boolean));
  const seenKeys = new Set(existing.map((u) => _deferredDedupeKey(u)));

  let changed = false;
  for (const item of deferred) {
    if (!item) continue;
    const tid = String(item.task_id || "");
    if (!tid) continue;
    const dk = _deferredDedupeKey(item);
    if (seenIds.has(tid) || seenKeys.has(dk)) continue;
    existing.push({ ...item });
    seenIds.add(tid);
    seenKeys.add(dk);
    changed = true;
  }

  if (changed) {
    sched.unplaced_tasks = existing;
    if ("unplaced" in sched || Array.isArray(sched.unplaced)) sched.unplaced = existing;
    if ("unscheduled_tasks" in sched || Array.isArray(sched.unscheduled_tasks)) sched.unscheduled_tasks = existing;
    if (sched.summary && typeof sched.summary === "object") {
      if ("unscheduled_count" in sched.summary) sched.summary.unscheduled_count = existing.length;
      if ("tasks_unplaced" in sched.summary) sched.summary.tasks_unplaced = existing.length;
    }
  }
  return sched;
}

function syncDeferredUnplacedFromResponse(res, prevFixedIds, prevTaskIds) {
  const newTitles = new Set();
  for (const ev of state.commitments?.fixed_events || []) {
    if (ev && !prevFixedIds.has(String(ev.event_id || ""))) {
      const f = _foldViText(ev.title || "");
      if (f) newTitles.add(f);
    }
  }
  for (const tk of state.tasks || []) {
    if (tk && !prevTaskIds.has(String(tk.task_id || ""))) {
      const f = _foldViText(tk.title || "");
      if (f) newTitles.add(f);
    }
  }

  let current = Array.isArray(state.deferredUnplacedItems) ? [...state.deferredUnplacedItems] : [];
  if (newTitles.size > 0) {
    current = current.filter((item) => !newTitles.has(_foldViText(item?.title || "")));
  }

  const incoming = [];
  if (Array.isArray(res?.deferred_unplaced_items)) {
    for (const item of res.deferred_unplaced_items) {
      if (item && item.task_id) incoming.push({ ...item });
    }
  }
  for (const u of res?.schedule?.unplaced_tasks || []) {
    if (u && u.reason_code === "CONFLICT_DEFERRED" && u.task_id) {
      incoming.push({ ...u });
    }
  }

  if (incoming.length > 0) {
    const incomingSeenKeys = new Set();
    const keyToIdx = new Map(current.map((item, idx) => [_deferredDedupeKey(item), idx]));
    const usedIds = new Set(current.map((item) => String(item.task_id || "")));
    let seq = 1;
    for (const item of incoming) {
      const dk = _deferredDedupeKey(item);
      if (incomingSeenKeys.has(dk)) continue;
      incomingSeenKeys.add(dk);
      if (keyToIdx.has(dk)) {
        const idx = keyToIdx.get(dk);
        current[idx] = { ...current[idx], ...item, task_id: current[idx].task_id };
      } else {
        let tid = String(item.task_id);
        while (usedIds.has(tid)) {
          tid = `${String(item.task_id)}_${Date.now().toString().slice(-4)}_${seq++}`;
        }
        usedIds.add(tid);
        keyToIdx.set(dk, current.length);
        current.push({ ...item, task_id: tid });
      }
    }
  }

  state.deferredUnplacedItems = current;
}

function removeDeferredUnplacedItem(taskId) {
  const tid = String(taskId || "");
  if (!tid) return;
  state.deferredUnplacedItems = (state.deferredUnplacedItems || []).filter(
    (item) => String(item?.task_id || "") !== tid
  );
  if (state.currentSchedule && Array.isArray(state.currentSchedule.unplaced_tasks)) {
    const filtered = state.currentSchedule.unplaced_tasks.filter(
      (u) => String(u?.task_id || "") !== tid
    );
    state.currentSchedule.unplaced_tasks = filtered;
    if ("unplaced" in state.currentSchedule) state.currentSchedule.unplaced = filtered;
    if ("unscheduled_tasks" in state.currentSchedule) state.currentSchedule.unscheduled_tasks = filtered;
    if (state.currentSchedule.summary && typeof state.currentSchedule.summary === "object") {
      if ("unscheduled_count" in state.currentSchedule.summary) {
        state.currentSchedule.summary.unscheduled_count = filtered.length;
      }
      if ("tasks_unplaced" in state.currentSchedule.summary) {
        state.currentSchedule.summary.tasks_unplaced = filtered.length;
      }
    }
  }
}

function findHabitForTaskId(taskId) {
  const tid = String(taskId || "");
  if (!tid) return null;
  return (
    (state.commitments?.personal_habits || []).find((h) => {
      const hid = String(h?.habit_id || "");
      return hid && (tid === hid || tid.startsWith(`${hid}_`));
    }) || null
  );
}

function findUnplacedEntryById(taskId) {
  const tid = String(taskId || "");
  if (!tid) return null;
  return (
    (state.deferredUnplacedItems || []).find((u) => String(u?.task_id || "") === tid) ||
    (state.currentSchedule?.unplaced_tasks || []).find((u) => String(u?.task_id || "") === tid) ||
    null
  );
}

function _isChatUndoPrompt(cleanPrompt) {
  const norm = _foldViText(cleanPrompt);
  return /^(?:(?:cho\s+)?(?:minh|toi|em)\s+)?(?:muon\s+|hay\s+)?(?:hoan\s*tac|undo|rollback|quay\s*lai(?:\s+lich(?:\s+cu|\s+truoc|\s+vua\s+roi)?)?|khoi\s*phuc(?:\s+lich(?:\s+cu|\s+truoc)?)?|huy\s+(?:phuong\s*an|lua\s*chon|thay\s*doi)(?:\s+vua\s*roi|\s+vua\s*chon)?)\s*[.!?]*$/i.test(
    norm
  );
}

async function handleChatPrompt(promptText, modeHint = "AUTO", attachments = [], channel = "main", metaOpts = {}) {
  const cleanPrompt = String(promptText || "").trim();
  const safeAtts = Array.isArray(attachments) ? attachments : [];
  if ((!cleanPrompt && safeAtts.length === 0) || state.chatBusy) return;
  harvestUnconfirmedPastBlocks();

  const isCopilot = channel === "copilot";
  const targetStream = isCopilot ? state.copilotMessages : state.chatMessages;
  const activeDraft = isCopilot ? state.copilotPendingDraft : state.pendingChatDraft;
  const activeMode = modeHint || (isCopilot ? state.copilotModeHint : state.chatModeHint) || "AUTO";

  if (safeAtts.length === 0 && _isChatUndoPrompt(cleanPrompt)) {
    targetStream.push({
      id: `u_${Date.now()}`,
      role: "user",
      text: cleanPrompt,
    });
    if (canUndo()) {
      const undone = await handleUndo({ silentToast: false });
      targetStream.push({
        id: `a_${Date.now()}`,
        role: "assistant",
        text: `↩ Đã hoàn tác **${undone?.actionLabel || "thao tác vừa rồi"}** và khôi phục lại thời khóa biểu trước đó cho bạn!`,
        postActions: [{ action: "OPEN_CALENDAR", label: "🗓️ Kiểm tra lịch trình" }],
      });
      renderAll();
      await persistWorkspace(true);
    } else {
      targetStream.push({
        id: `a_${Date.now()}`,
        role: "assistant",
        text: "Hiện chưa có thay đổi lịch nào trước đó trong phiên này để hoàn tác.",
      });
      renderAll();
    }
    return;
  }

  const userAttMeta = safeAtts.map((a) => ({
    filename: String(a?.filename || a?.name || "attachment"),
    file_type: getAttachmentTypeMeta(a?.filename || a?.name).ext,
  }));

  targetStream.push({
    id: `u_${Date.now()}`,
    role: "user",
    text: cleanPrompt,
    attachments: userAttMeta,
  });
  state.chatBusy = true;
  renderAll();

  const prevBlocks = state.currentSchedule?.blocks || [];
  const prevTasks = (state.tasks || []).map((t) => ({ ...t }));
  const preChatUndoSnap = captureUndoSnapshot(state);
  try {
    const altStream = isCopilot ? (state.chatMessages || []) : (state.copilotMessages || []);
    const findPendingMsg = (stream) =>
      [...stream]
        .reverse()
        .find((m) => {
          const b = m?.proposalBundle;
          if (!b || b.status !== "PENDING") return false;
          // Ignore stale pending proposals invalidated by manual calendar/task mutations
          if (b._baseRevision && b._baseRevision !== state.scheduleRevision) return false;
          return true;
        });
    const latestPendingMsg =
      findPendingMsg(targetStream.slice(0, -1)) || findPendingMsg(altStream);
    const pendBundlePayload = latestPendingMsg
      ? {
          msg_id: latestPendingMsg.id,
          baseline_commitments: latestPendingMsg.proposalBundle.baseline_commitments,
          baseline_tasks: latestPendingMsg.proposalBundle.baseline_tasks,
          baseline_pinned_blocks: latestPendingMsg.proposalBundle.baseline_pinned_blocks,
          baseline_blocks: latestPendingMsg.proposalBundle.baseline_blocks,
          candidate_commitments: latestPendingMsg.proposalBundle.candidate_commitments,
          candidate_tasks: latestPendingMsg.proposalBundle.candidate_tasks,
          candidate_pinned_blocks: latestPendingMsg.proposalBundle.candidate_pinned_blocks,
          mutated_task_id: latestPendingMsg.proposalBundle.mutated_task_id || null,
          options: latestPendingMsg.proposalBundle.options || [],
          target_task_ids:
            latestPendingMsg.proposalBundle.target_task_ids ||
            latestPendingMsg.proposalBundle.options?.[0]?.target_task_ids ||
            [],
          shown_signatures: latestPendingMsg.proposalBundle.shown_signatures || [],
        }
      : null;

    const recentHistory = targetStream.slice(-13, -1).map((m) => {
      let histText = String(m.text || "").trim();
      if (m.role === "user" && Array.isArray(m.attachments) && m.attachments.length) {
        histText = `${histText} (Đính kèm: ${m.attachments.map((a) => a.filename).join(", ")})`.trim();
      } else if (m.role === "assistant" && m.proposalBundle?.options?.length) {
        const candTitles = (m.proposalBundle.candidate_tasks || []).map((t) => t.title).filter(Boolean).slice(0, 6);
        const optSummaries = m.proposalBundle.options
          .map((o) => `PA${o.option_number || ""}: ${o.diff_tag_vi || o.placement_summary_vi || ""}`)
          .join(" | ");
        histText = `${histText} [Đang đề xuất (${candTitles.join(", ")}): ${optSummaries}]`.trim();
      }
      return {
        role: m.role,
        text: histText.slice(0, 700),
      };
    });
    const savedProvider = localStorage.getItem("smartschedule_ai_provider") || state.chatBrainStatus?.provider || "gemini";
    const savedGeminiKey = localStorage.getItem("smartschedule_gemini_key") || "";
    const savedDeepseekKey = localStorage.getItem("smartschedule_deepseek_key") || "";
    const apiPrompt = cleanPrompt || `Phân tích tệp đính kèm ${safeAtts[0]?.filename || ""}`.trim();
    const res = await api.chatTurn({
      prompt: apiPrompt,
      mode_hint: activeMode,
      pending_draft: activeDraft,
      pending_proposal_bundle: pendBundlePayload,
      commitments: state.commitments,
      tasks: state.tasks,
      pinned_blocks: state.pinnedBlocks,
      completed_blocks: state.completedBlocks,
      completed_history: state.completedHistory || [],
      current_schedule: state.currentSchedule,
      chat_history: recentHistory,
      llm_provider: savedProvider === "deepseek" || savedProvider === "gemini" ? savedProvider : undefined,
      gemini_api_key: (!state.chatBrainStatus?.has_gemini_key && savedGeminiKey) ? savedGeminiKey : undefined,
      deepseek_api_key: (!state.chatBrainStatus?.has_deepseek_key && savedDeepseekKey) ? savedDeepseekKey : undefined,
      attachments: Array.isArray(attachments) ? attachments : [],
      last_task_id: state.lastMutatedTaskId,
      algorithm: state.activeSolver || "SCORED_GREEDY",
      workspace_id: state.workspaceId,
      auto_save: true,
      propose_options: state.smartTriageMode ? "SMART" : true,
      preview_conflict_resolution: Boolean(metaOpts?.isConflictFix),
    });

    const isProposedOptions = res.status === "PROPOSED_OPTIONS" && res.proposal_bundle;
    const isAutoApplied = res.status === "AUTO_APPLIED";

    if (res.status === "APPLIED" || isAutoApplied) {
      commitUndoSnapshot(preChatUndoSnap, isAutoApplied ? "tự động xếp lịch thông minh" : "cập nhật qua trợ lý");
    }
    if (isCopilot) {
      state.copilotPendingDraft = res.pending_draft || null;
      if (res.status === "CANCELLED" || res.status === "APPLIED" || isProposedOptions || isAutoApplied) {
        state.copilotModeHint = "AUTO";
      }
    } else {
      state.pendingChatDraft = res.pending_draft || null;
      if (res.status === "CANCELLED" || res.status === "APPLIED" || isProposedOptions || isAutoApplied) {
        state.chatModeHint = "AUTO";
      }
    }

    if (!isProposedOptions) {
      const prevFixedIds = new Set(
        (state.commitments?.fixed_events || []).map((e) => String(e?.event_id || ""))
      );
      const prevTaskIds = new Set(
        (state.tasks || []).map((t) => String(t?.task_id || ""))
      );
      if (res.updated_commitments) {
        state.commitments = res.updated_commitments;
        if (!state.isDevSample) {
          state.commitments.now = formatLocalIsoWithOffset(new Date());
        }
        syncUserProfileSettingsInputs();
      }
      if (Array.isArray(res.updated_tasks)) state.tasks = res.updated_tasks;
      if (Array.isArray(res.updated_pinned_blocks)) state.pinnedBlocks = res.updated_pinned_blocks;
      if (res.mutated_task_id) state.lastMutatedTaskId = res.mutated_task_id;
      syncDeferredUnplacedFromResponse(res, prevFixedIds, prevTaskIds);

      const selAlgo = res.thinking_summary?.selected_algorithm;
      if (selAlgo && state.solvers.some((s) => s.key === selAlgo)) {
        state.activeSolver = selAlgo;
      }

      if (res.schedule) {
        mergeDeferredIntoSchedule(res.schedule);
        const nextBlocks = res.schedule.blocks || [];
        const diff = computeScheduleDiff(prevBlocks, nextBlocks);
        const evalReport = await evaluateCurrentScheduleV21(res.schedule, state.activeSolver);
        res.schedule.evaluation = evalReport;
        invalidateSolverCaches();
        state.schedulesBySolver[state.activeSolver] = res.schedule;
        state.currentSchedule = res.schedule;
        state.currentEvaluation = evalReport;
        state.edgeCaseBanner =
          res.edge_case && ["DEADLOCK", "PAST_TIME"].includes(res.edge_case.type) ? res.edge_case : null;
        state.lastScheduleDiff = {
          ...diff,
          finalizedAt: Date.now(),
          finalizedMessage: res.finalized_message_vi || "✅ Đã hoàn tất và chốt lịch trình mới!",
        };
        const focusBlocks =
          diff.added.length > 0
            ? nextBlocks.filter((b) => diff.added.includes(b.block_id))
            : res.mutated_task_id
              ? nextBlocks.filter((b) => b.task_id === res.mutated_task_id)
              : [];
        ensureCalendarShowsBlocks(focusBlocks);
      }
    }

    const scheduleMutated = res.status === "APPLIED" || isAutoApplied;
    const defaultPostActions =
      Array.isArray(res.post_actions) && res.post_actions.length
        ? res.post_actions
        : scheduleMutated
          ? [{ action: "OPEN_CALENDAR", label: "🗓️ Kiểm tra lịch trình" }]
          : [];

    const attachedBundle = isProposedOptions ? res.proposal_bundle : null;
    if (attachedBundle) {
      attachedBundle._baseRevision = state.scheduleRevision;
      if (metaOpts?.sourceMsgId) attachedBundle.conflictOriginMsgId = metaOpts.sourceMsgId;
      if (metaOpts?.edgeCaseMsgId) {
        attachedBundle.edgeCaseResolution = {
          msgId: metaOpts.edgeCaseMsgId,
          label: metaOpts.edgeCaseLabel || "Phương án xử lý xung đột",
        };
      }
    }
    if (res.mutated_task_id) {
      state.lastMutatedTaskId = res.mutated_task_id;
    } else if (attachedBundle?.mutated_task_id) {
      state.lastMutatedTaskId = attachedBundle.mutated_task_id;
    }
    if (
      latestPendingMsg &&
      (res.supersedes_pending_proposal || isProposedOptions || isAutoApplied || res.finalized)
    ) {
      latestPendingMsg.proposalBundle.status = "SUPERSEDED";
    }

    const unplacedNow = (state.currentSchedule?.unplaced_tasks || []);
    const mutatedFailed = Boolean(
      res.mutated_task_id && unplacedNow.some((u) => String(u.task_id || "") === String(res.mutated_task_id))
    );
    let unplacedNote = "";
    if (unplacedNow.length === 0) {
      state._turnsSinceUnplacedNote = 0;
    } else if (mutatedFailed) {
      state._turnsSinceUnplacedNote = 0;
    } else {
      state._turnsSinceUnplacedNote = (state._turnsSinceUnplacedNote || 0) + 1;
      if (state._turnsSinceUnplacedNote >= 3) {
        state._turnsSinceUnplacedNote = 0;
        unplacedNote = "Lưu ý: Có một số việc chưa thể xếp được. Vui lòng giải quyết.";
      }
    }

    const pushedMsgId = `a_${Date.now()}`;
    targetStream.push({
      id: pushedMsgId,
      role: "assistant",
      text: res.reply_vi || "Đã cập nhật lịch trình.",
      quickChips: res.quick_chips || [],
      postActions: defaultPostActions,
      proposalBundle: attachedBundle,
      edgeCase: null,
      unplacedNote,
      remainingEstimation: res.remaining_estimation || null,
      thinkingSummary: res.thinking_summary || null,
      finalizedMessage: "",
      tracedTaskId: res.traced_task?.task_id || res.mutated_task_id || null,
      conflict: res.conflict || null,
      attachmentDigest: res.attachment_digest || null,
      attachmentPlan: res.attachment_plan || null,
      adaptation: res.adaptation || null,
      chatEngine: res.chat_engine || null,
    });
    if (res.open_preview_modal && attachedBundle?.options?.length > 0) {
      const previewOptId = attachedBundle.options[0].option_id;
      setTimeout(() => {
        openOptionPreviewModal(pushedMsgId, previewOptId, _latestSharedCallbacks || {});
      }, 40);
    }
    if (res.conflict === "DEFINITION_OVERLAP") {
      showToast(res.reply_vi || "Khung giờ này trùng với lịch đang khóa Highlight hoặc lịch cố định.", "danger");
    }
    if (res.chat_engine?.error_vi) {
      const isInvalidKey = res.chat_engine.error_code === "INVALID_API_KEY";
      const curProv = state.chatBrainStatus?.provider || localStorage.getItem("smartschedule_ai_provider") || "gemini";
      const isDeepseekProv = curProv === "deepseek";
      const localKeyName = isDeepseekProv ? "smartschedule_deepseek_key" : "smartschedule_gemini_key";
      const hasEnvForProv = isDeepseekProv
        ? Boolean(state.chatBrainStatus?.has_deepseek_key)
        : Boolean(state.chatBrainStatus?.has_gemini_key ?? state.chatBrainStatus?.has_env_key);
      const hasValidStoredKey = !isInvalidKey && Boolean(hasEnvForProv || localStorage.getItem(localKeyName));
      state.chatBrainStatus = {
        ...(state.chatBrainStatus || {}),
        llm_active: hasValidStoredKey,
        provider: hasValidStoredKey ? curProv : "offline",
        model: res.chat_engine.next_model || state.chatBrainStatus?.model || (isDeepseekProv ? "deepseek-chat" : "gemini-flash"),
        key_valid: isInvalidKey ? false : (state.chatBrainStatus?.key_valid ?? true),
        error_code: res.chat_engine.error_code,
        error_vi: res.chat_engine.error_vi,
      };
      if (isInvalidKey && !hasEnvForProv) {
        localStorage.removeItem(localKeyName);
      }
      renderGeminiKeyStatusBadge();
      if (isInvalidKey) {
        showToast("API key không hợp lệ.", "danger");
      }
    } else if (res.chat_engine?.mode === "gemini" || res.chat_engine?.mode === "deepseek") {
      const modeProvider = res.chat_engine.provider || res.chat_engine.mode;
      state.chatBrainStatus = {
        ...(state.chatBrainStatus || {}),
        llm_active: true,
        provider: modeProvider,
        model: res.chat_engine.model || state.chatBrainStatus?.model || (modeProvider === "deepseek" ? "deepseek-chat" : "gemini-flash"),
        key_valid: true,
        error_code: null,
        error_vi: null,
      };
      renderGeminiKeyStatusBadge();
    }
    if (res.status === "APPLIED" && res.intent === "COMPLETE_TASK") {
      const doneTid =
        res.completion_log?.task_id ||
        res.traced_task?.task_id ||
        prevTasks.find((pt) => !(res.updated_tasks || []).some((nt) => nt.task_id === pt.task_id))?.task_id ||
        null;
      const prevTask = doneTid ? prevTasks.find((pt) => pt.task_id === doneTid) || null : null;
      const prevBlock = doneTid ? prevBlocks.find((pb) => pb.task_id === doneTid) || null : null;
      if (prevTask || prevBlock || doneTid) {
        _recordCompletedHistoryEntry({
          block: prevBlock,
          task: prevTask,
          actualMin: res.completion_log?.actual_duration_min || prevTask?.duration_min || prevBlock?.duration_min,
        });
      }
    }
    if (res.status === "APPLIED" || isAutoApplied || res.status === "ANSWERED" || res.status === "INFO_ONLY" || isProposedOptions) {
      await persistWorkspace(true);
    }
  } catch (err) {
    const isNetErr = /failed to fetch|networkerror|load failed/i.test(String(err?.message || ""));
    targetStream.push({
      id: `e_${Date.now()}`,
      role: "assistant",
      text: isNetErr ? "Không kết nối được máy chủ. Vui lòng thử lại." : "Hệ thống gặp lỗi, vui lòng thử lại.",
    });
  } finally {
    state.chatBusy = false;
    renderAll();
  }
}

async function handleAcceptChatOption(msgId, opt) {
  if (!opt) return;
  const prevBlocks = state.currentSchedule?.blocks || [];
  pushUndoSnapshot(state, `áp dụng "${opt.title_vi || "phương án lịch"}"`);

  const msg = findChatMessageById(msgId);
  const bundle = msg?.proposalBundle || null;
  const isStaleBundle = Boolean(
    bundle?._baseRevision && bundle._baseRevision !== state.scheduleRevision
  );

  if (isStaleBundle) {
    // Edge Case 1: Live schedule changed in the other chat/view since this option was proposed!
    // Merge ONLY the newly mutated/added tasks & commitments onto current state so we never lose interim tasks.
    const targetIds = new Set(opt.target_task_ids || bundle?.target_task_ids || []);
    const incomingTasks = Array.isArray(opt.tasks) ? opt.tasks : [];
    const mergedTasksMap = new Map((state.tasks || []).map((t) => [t.task_id, t]));
    for (const it of incomingTasks) {
      if (targetIds.size === 0 || targetIds.has(it.task_id) || !mergedTasksMap.has(it.task_id)) {
        mergedTasksMap.set(it.task_id, it);
      }
    }
    state.tasks = [...mergedTasksMap.values()];
    if (opt.commitments?.fixed_events) {
      const curEvIds = new Set((state.commitments.fixed_events || []).map((e) => e.event_id));
      for (const fe of opt.commitments.fixed_events) {
        if (!curEvIds.has(fe.event_id)) state.commitments.fixed_events.push(fe);
      }
    }
    if (opt.commitments?.personal_habits) {
      const curHabIds = new Set((state.commitments.personal_habits || []).map((h) => h.habit_id));
      for (const hb of opt.commitments.personal_habits) {
        if (!curHabIds.has(hb.habit_id)) state.commitments.personal_habits.push(hb);
      }
    }
  } else {
    if (opt.commitments) state.commitments = opt.commitments;
    if (Array.isArray(opt.tasks)) state.tasks = opt.tasks;
    state.pinnedBlocks = Array.isArray(opt.pinned_blocks) ? opt.pinned_blocks : [];
    syncUserProfileSettingsInputs();
  }

  if (bundle) {
    bundle.status = "ACCEPTED";
    bundle.acceptedLabel = `${opt.title_vi || "Phương án đã chọn"} — ${opt.placement_summary_vi || ""}`;
    if (bundle.mutated_task_id) {
      state.lastMutatedTaskId = bundle.mutated_task_id;
    }
    if (bundle.conflictOriginMsgId) {
      const originMsg = findChatMessageById(bundle.conflictOriginMsgId);
      if (originMsg) originMsg.conflictResolved = true;
    }
    if (bundle.edgeCaseResolution?.msgId) {
      const ecMsg = findChatMessageById(bundle.edgeCaseResolution.msgId);
      if (ecMsg?.edgeCase) {
        ecMsg.edgeCase.resolved = {
          label: bundle.edgeCaseResolution.label || "Đã xử lý xung đột",
          appliedAt: Date.now(),
        };
      }
      state.edgeCaseBanner = null;
    }
  }

  if (opt.schedule && !isStaleBundle) {
    const schedCopy = JSON.parse(JSON.stringify(opt.schedule));
    mergeDeferredIntoSchedule(schedCopy);
    const nextBlocks = schedCopy.blocks || [];
    const diff = computeScheduleDiff(prevBlocks, nextBlocks);
    const evalReport = await evaluateCurrentScheduleV21(schedCopy, state.activeSolver);
    schedCopy.evaluation = evalReport;
    invalidateSolverCaches();
    state.schedulesBySolver[state.activeSolver] = schedCopy;
    state.currentSchedule = schedCopy;
    state.currentEvaluation = evalReport;
    state.lastScheduleDiff = {
      ...diff,
      finalizedAt: Date.now(),
      finalizedMessage: `✅ Đã xác nhận áp dụng ${opt.title_vi || "phương án đã chọn"}!`,
    };
    ensureCalendarShowsBlocks(nextBlocks.filter((b) => diff.added.includes(b.block_id)));
  } else {
    invalidateSolverCaches();
    await solveActiveSolver(true);
    const nextBlocks = state.currentSchedule?.blocks || [];
    const diff = computeScheduleDiff(prevBlocks, nextBlocks);
    const targetIds = new Set(opt.target_task_ids || bundle?.target_task_ids || []);
    const focusBlocks =
      diff.added.length > 0
        ? nextBlocks.filter((b) => diff.added.includes(b.block_id))
        : bundle?.mutated_task_id
          ? nextBlocks.filter((b) => b.task_id === bundle.mutated_task_id)
          : targetIds.size > 0
            ? nextBlocks.filter((b) => targetIds.has(b.task_id))
            : [];
    ensureCalendarShowsBlocks(focusBlocks);
  }

  renderAll();
  await persistWorkspace(true);
  showToast(`✅ Đã cập nhật lịch trình theo ${opt.title_vi || "phương án đã chọn"}!`, "ok", {
    onUndo: handleUndo,
  });
}

async function handleSaveManualWorkbench({ msgId, commitments, tasks, pinnedBlocks, blocks, unplacedTasks = [], resolvedPastBlockId = null }) {
  const prevBlocks = state.currentSchedule?.blocks || [];
  pushUndoSnapshot(state, "lưu bảng tự chỉnh thủ công");

  if (resolvedPastBlockId) {
    state.unconfirmedPastBlocks = (state.unconfirmedPastBlocks || []).filter(
      (b) => b.block_id !== resolvedPastBlockId
    );
  }
  if (commitments) state.commitments = commitments;
  state.tasks = Array.isArray(tasks) ? tasks : [];
  state.pinnedBlocks = Array.isArray(pinnedBlocks) ? pinnedBlocks : [];

  const msg = msgId ? findChatMessageById(msgId) : null;
  if (msg?.proposalBundle) {
    msg.proposalBundle.status = "ACCEPTED";
    msg.proposalBundle.acceptedLabel = "Tự chỉnh thủ công (Đã lưu)";
  }

  const placedBlocks = Array.isArray(blocks) ? blocks : [];
  const safeUnplaced = Array.isArray(unplacedTasks) ? unplacedTasks : [];
  if (safeUnplaced.length > 0) {
    state.unplacedExpanded = true;
  }
  const totalMin = placedBlocks.reduce(
    (acc, b) => acc + Number(b.duration_min || Math.max(15, (b.end_slot - b.start_slot) * 15)),
    0
  );
  const manualSched = {
    ...(state.currentSchedule || {}),
    solver_used: state.activeSolver || "SCORED_GREEDY",
    status: "FEASIBLE",
    blocks: placedBlocks,
    unplaced_tasks: safeUnplaced,
    unscheduled_tasks: safeUnplaced,
    summary: {
      ...(state.currentSchedule?.summary || {}),
      scheduled_blocks: placedBlocks.length,
      total_scheduled_minutes: totalMin,
      unscheduled_count: safeUnplaced.length,
    },
  };

  const diff = computeScheduleDiff(prevBlocks, placedBlocks);
  mergeDeferredIntoSchedule(manualSched);
  const evalReport = await evaluateCurrentScheduleV21(manualSched, state.activeSolver);
  manualSched.evaluation = evalReport;
  invalidateSolverCaches();
  state.schedulesBySolver[state.activeSolver] = manualSched;
  state.currentSchedule = manualSched;
  state.currentEvaluation = evalReport;
  state.lastScheduleDiff = {
    ...diff,
    finalizedAt: Date.now(),
    finalizedMessage: "✅ Đã lưu lịch trình tự chỉnh thủ công!",
  };
  ensureCalendarShowsBlocks(placedBlocks.filter((b) => diff.added.includes(b.block_id)));

  renderAll();
  await persistWorkspace(true);
  showToast("✅ Đã lưu bảng tự chỉnh thủ công vào lịch trình!", "ok", {
    onUndo: handleUndo,
  });
}

// ============================================================================
// SOLVING, EVALUATING, BENCHMARKING & WEIGHTS
// ============================================================================

/**
 * Testing_System v2.1 evaluation (G1/G2 + P1–P4 + ICEE) for one schedule.
 * Reuses inline /api/plan `health_v21` when present, falling back to POST /api/evaluate.
 */
async function evaluateCurrentScheduleV21(sched = state.currentSchedule, algorithm = state.activeSolver) {
  if (!sched) return null;
  const inline = normalizeEvaluation(sched.health_v21);
  if (inline) return inline;
  try {
    return normalizeEvaluation(
      await api.evaluate({
        commitments: state.commitments,
        tasks: state.tasks,
        pinned_blocks: state.pinnedBlocks,
        algorithm,
        schedule: sched,
      })
    );
  } catch {
    return null;
  }
}

let _solveRequestSeq = 0;

async function solveActiveSolver(forceFresh = false) {
  const reqId = ++_solveRequestSeq;
  const key = state.activeSolver;
  if (!forceFresh && state.schedulesBySolver[key]) {
    mergeDeferredIntoSchedule(state.schedulesBySolver[key]);
    state.currentSchedule = state.schedulesBySolver[key];
    state.currentEvaluation = normalizeEvaluation(state.schedulesBySolver[key].evaluation);
    renderAll();
    return true;
  }

  let succeeded = false;
  setBusyState(true);
  try {
    const payload = buildApiPayload(key);
    const sched = await api.plan(payload);
    if (reqId !== _solveRequestSeq) return false;
    mergeDeferredIntoSchedule(sched);
    const evalReport = await evaluateCurrentScheduleV21(sched, key);
    if (reqId !== _solveRequestSeq) return false;
    sched.evaluation = evalReport;
    state.schedulesBySolver[key] = sched;
    state.currentSchedule = sched;
    state.currentEvaluation = evalReport;
    if ((sched?.unplaced_tasks || []).length === 0 && ["DEADLOCK", "PAST_TIME"].includes(state.edgeCaseBanner?.type)) {
      state.edgeCaseBanner = null;
    }
    succeeded = true;
  } catch (err) {
    if (reqId === _solveRequestSeq) {
      showToast(`Lỗi chạy thuật toán ${key}: ${err.message}`, "danger");
    }
  } finally {
    if (reqId === _solveRequestSeq) {
      setBusyState(false);
      renderAll();
    }
  }
  return succeeded;
}

async function runBenchmarkAll(switchToView = true) {
  setBusyState(true);
  showToast("Đang chạy & chấm điểm tất cả thuật toán trên cùng input...", "ok");
  try {
    const res = await api.benchmarkAll({
      commitments: state.commitments,
      tasks: state.tasks,
      pinned_blocks: state.pinnedBlocks,
    });
    state.benchmarkData = res;
    state.schedulesBySolver = res.schedules_by_solver || {};
    if (state.schedulesBySolver[state.activeSolver]) {
      state.currentSchedule = state.schedulesBySolver[state.activeSolver];
      state.currentEvaluation = normalizeEvaluation(state.currentSchedule.evaluation);
    }
    if (switchToView) {
      setActiveView("benchmark");
    } else {
      renderAll();
    }
    const top = res.ranking?.[0];
    if (top) {
      showToast(`Hoàn tất chấm ${res.ranking.length} thuật toán! Hạng #1: ${top.solver_key} (${top.verdict}).`, "ok");
    }
  } catch (err) {
    showToast(`Lỗi chấm điểm thuật toán: ${err.message}`, "danger");
  } finally {
    setBusyState(false);
    renderAll();
  }
}

async function fetchSolverWeights(switchToView = false) {
  setBusyState(true);
  try {
    state.weightsData = await api.solverWeights({
      commitments: state.commitments,
      tasks: state.tasks,
      pinned_blocks: state.pinnedBlocks,
    });
    if (switchToView) {
      setActiveView("weights");
    } else {
      renderAll();
    }
  } catch (err) {
    showToast(`Lỗi đọc trọng số thuật toán: ${err.message}`, "danger");
  } finally {
    setBusyState(false);
    renderAll();
  }
}

async function loadSuite(source, id, seed = 42, notify = true, horizonDays = null) {
  closeAllPopovers();
  if (!state.developerMode) {
    showToast("Hãy bật Developer Mode để nạp lịch mẫu / bộ test.", "warn");
    return;
  }
  setBusyState(true);
  try {
    const res = await api.loadSuite(source, id, seed, horizonDays);
    state.commitments = res.commitments || state.commitments;
    state.tasks = res.tasks || [];
    state.pinnedBlocks = res.pinned_blocks || [];
    state.completedBlocks = {};
    state.completedHistory = [];
    state.unconfirmedPastBlocks = [];
    state.incompletePastLogs = [];
    state.deferredUnplacedItems = [];
    state.viewWeekOffset = 0;
    state.isDevSample = true;
    state.suiteLabel = res.name || id;
    state.suiteMeta = res.metadata || null;
    state.disruptionPreset = res.disruption || null;
    state.overrunPreset = res.overrun_config || null;
    state.edgeCaseBanner = null;
    state.scrubberStartDay = Math.min(
      Math.max(0, (Number(state.commitments.horizon_days) || 7) - state.visibleDaysCount),
      slotToDayIndex(resolveNowSlot(state.commitments))
    );
    invalidateSolverCaches();
    await solveActiveSolver(true);
    if (notify) showToast(`Đã nạp bộ test (Dev): ${state.suiteLabel}`, "ok");
  } catch (err) {
    showToast(`Không nạp được bộ test: ${err.message}`, "danger");
  } finally {
    setBusyState(false);
  }
}

// ============================================================================
// INTERACTIVE ACTIONS (Drag/Drop, Pin, Check-in, Overrun, Repair, Overload, Export)
// ============================================================================

async function shiftWeek(deltaDays) {
  const ws = parseWeekStartDate(state.commitments.planning_week_start);
  const nextWs = addDays(ws, deltaDays);
  state.commitments.planning_week_start = `${fmtISODate(nextWs)}T00:00:00+07:00`;
  state.commitments.now = state.isDevSample
    ? `${fmtISODate(nextWs)}T08:00:00+07:00`
    : formatLocalIsoWithOffset(new Date());
  state.scrubberStartDay = 0;
  state.viewWeekOffset = 0;
  invalidateSolverCaches();
  await solveActiveSolver(true);
  await persistWorkspace(true);
}

function setViewWeek(offsetWeeks) {
  state.viewWeekOffset = offsetWeeks;
  if (offsetWeeks === 0) state.scrubberStartDay = 0;
  setActiveView("calendar");
}

async function clearAllSchedule({ includeFixed = false } = {}) {
  const counts = {
    tasks: state.tasks.length,
    fixed: (state.commitments.fixed_events || []).length,
    habits: (state.commitments.personal_habits || []).length,
  };
  state.tasks = [];
  state.pinnedBlocks = [];
  state.completedBlocks = {};
  state.overloadPreview = null;
  state.disruptionPreset = null;
  state.overrunPreset = null;
  state.edgeCaseBanner = null;
  state.pendingChatDraft = null;
  state.copilotPendingDraft = null;
  state.unconfirmedPastBlocks = [];
  state.deferredUnplacedItems = [];
  if (includeFixed) {
    state.commitments.fixed_events = [];
    state.commitments.personal_habits = [];
  }
  if (!state.developerMode) {
    state.isDevSample = false;
    syncCommitmentsToRealTime();
  }
  state.suiteLabel = "Lịch trống";
  state.suiteMeta = null;
  state.viewWeekOffset = 0;
  state.scrubberStartDay = 0;
  invalidateSolverCaches();
  closeModal("clearAllModal");
  await solveActiveSolver(true);
  await persistWorkspace(true);
  showToast(
    includeFixed
      ? `Đã xóa ${counts.tasks} việc, ${counts.fixed} lịch cố định và ${counts.habits} thói quen.`
      : `Đã xóa ${counts.tasks} việc (giữ lại lịch cố định & thói quen).`,
    "ok"
  );
}

function _formatMoveViolations(violations) {
  return (violations || [])
    .map((v) => (typeof v === "string" ? v : v?.message || v?.code || ""))
    .filter(Boolean)
    .join(" · ");
}

function _flashMainCalendarCollision(collision) {
  if (!collision) return;
  const stage = document.getElementById("calendarMainStage") || document.getElementById("viewCalendar");
  if (!stage) return;

  const { target_type, target_id, day_index } = collision;
  let targetEls = [];
  if (target_type === "SLEEP") {
    targetEls = [...stage.querySelectorAll(`[data-cal-sleep-day="${day_index}"]`)];
  } else if (target_type === "WAKE_BUFFER") {
    targetEls = [...stage.querySelectorAll(`[data-cal-wake-day="${day_index}"]`)];
  } else if (target_type === "FIXED_EVENT") {
    const escapedFixedId = CSS.escape(String(target_id || ""));
    const dayScopedEls = Number.isInteger(day_index)
      ? [...stage.querySelectorAll(`[data-cal-fixed-day="${day_index}"][data-cal-fixed-id="${escapedFixedId}"]`)]
      : [];
    targetEls = dayScopedEls.length
      ? dayScopedEls
      : [...stage.querySelectorAll(`[data-cal-fixed-id="${escapedFixedId}"]`)];
  } else if (target_type === "HIGHLIGHTED_BLOCK") {
    targetEls = [...stage.querySelectorAll(`.task-block[data-block-id="${CSS.escape(String(target_id || ""))}"]`)];
  }

  for (const el of targetEls) {
    el.classList.remove("flash-collision-red");
    void el.offsetWidth;
    el.classList.add("flash-collision-red");
    setTimeout(() => el.classList.remove("flash-collision-red"), 1600);
  }
}

function _mergeCalendarMoveUnplacedTasks(trayCells, nextBlocks) {
  const placedTaskIds = new Set((nextBlocks || []).map((b) => String(b.task_id || "")).filter(Boolean));
  const taskById = new Map((state.tasks || []).map((t) => [String(t.task_id || ""), t]));
  const merged = [];
  const seen = new Set();

  for (const c of trayCells || []) {
    const tid = String(c?.task_id || "");
    if (!tid || seen.has(tid)) continue;
    seen.add(tid);
    const src = taskById.get(tid) || {};
    merged.push({
      task_id: tid,
      title: c.title || src.title || tid,
      duration_min: c.duration_min || src.duration_min || 60,
      priority: c.priority ?? src.priority ?? 3,
      cognitive_load: c.cognitive_load ?? src.cognitive_load ?? 2,
      category: c.category || src.category || "ASSIGNMENT",
      deadline_day: c.deadline_day ?? src.deadline_day ?? null,
      deadline_time: c.deadline_time ?? src.deadline_time ?? null,
      due: c.due ?? src.due ?? null,
      reason: "Không còn khe trống phù hợp sau khi dời khối khác đè vào vị trí cũ.",
    });
  }

  for (const prev of state.currentSchedule?.unplaced_tasks || []) {
    const tid = String(prev?.task_id || "");
    if (!tid || seen.has(tid) || placedTaskIds.has(tid)) continue;
    seen.add(tid);
    merged.push(prev);
  }
  return merged;
}

async function handleDropMoveBlock(blockId, newStartSlot, dayLabel, timeLabel) {
  const blocks = state.currentSchedule?.blocks || [];
  const blk = blocks.find((b) => b.block_id === blockId);
  if (!blk) return;

  try {
    const targetDay = Math.floor(Number(newStartSlot) / 96);
    const dropRes = await api.workbenchDropPlace({
      commitments: state.commitments,
      tasks: state.tasks,
      scheduled_blocks: blocks,
      tray_cells: [],
      highlighted_block_ids: (state.pinnedBlocks || []).map((p) => p.block_id),
      source: "CALENDAR",
      item_id: blockId,
      target_day: targetDay,
      target_start_slot: Number(newStartSlot),
      algorithm: state.activeSolver || "SCORED_GREEDY",
    });

    if (!dropRes.ok) {
      _flashMainCalendarCollision(dropRes.collision);
      const msg = dropRes.collision?.reason_vi || "Khung giờ này trùng lịch cố định hoặc khối đang khóa Highlight.";
      showToast(`⚠️ ${msg}`, "danger");
      return;
    }

    pushUndoSnapshot(state, `dời "${blk.title}"`);
    const hiIds = new Set(dropRes.highlighted_block_ids || []);
    const nextBlocks = (dropRes.scheduled_blocks || []).map((b) => ({
      ...b,
      state: hiIds.has(b.block_id) ? "PINNED" : "ACCEPTED",
    }));
    state.pinnedBlocks = nextBlocks.filter((b) => hiIds.has(b.block_id));

    // Sync any extended deadline from the moved block into state.tasks so future solves never drop the pin
    const movedOut = nextBlocks.find((b) => b.block_id === blockId);
    if (movedOut && movedOut.due) {
      const taskObj = (state.tasks || []).find((t) => t.task_id === movedOut.task_id);
      if (taskObj && (!taskObj.due || String(movedOut.due) > String(taskObj.due))) {
        taskObj.due = movedOut.due;
        taskObj.deadline_day = null;
      }
    }
    if (targetDay >= 7 && Number(state.commitments?.horizon_days || 7) < 14) {
      state.commitments.horizon_days = 14;
    }

    const newlyDisplaced = (dropRes.tray_cells || []).length;
    const mergedUnplaced = _mergeCalendarMoveUnplacedTasks(dropRes.tray_cells, nextBlocks);
    const nextSched = {
      ...(state.currentSchedule || {}),
      blocks: nextBlocks,
      unplaced_tasks: mergedUnplaced,
      unplaced: mergedUnplaced,
      summary: state.currentSchedule?.summary
        ? { ...state.currentSchedule.summary, tasks_unplaced: mergedUnplaced.length }
        : state.currentSchedule?.summary,
    };
    const diff = computeScheduleDiff(blocks, nextBlocks);
    const evalReport = await evaluateCurrentScheduleV21(nextSched, state.activeSolver);
    nextSched.evaluation = evalReport;
    invalidateSolverCaches();
    state.schedulesBySolver[state.activeSolver] = nextSched;
    state.currentSchedule = nextSched;
    state.currentEvaluation = evalReport;
    state.lastScheduleDiff = {
      ...diff,
      finalizedAt: Date.now(),
      finalizedMessage: `✅ Đã dời & khóa Highlight "${blk.title}" sang ${humanizeWeekdaysVi(dayLabel)} ${timeLabel}.`,
    };
    renderAll();
    await persistWorkspace(true);
    if (newlyDisplaced > 0) {
      showToast(`📌 Đã dời "${blk.title}", nhưng có ${newlyDisplaced} việc chưa tìm được giờ trống mới.`, "warn", {
        onUndo: handleUndo,
      });
    } else {
      showToast(`📌 Đã dời & khóa Highlight "${blk.title}" sang ${humanizeWeekdaysVi(dayLabel)} ${timeLabel}.`, "ok", {
        onUndo: handleUndo,
      });
    }
  } catch (err) {
    showToast(`Lỗi kiểm tra di chuyển: ${err.message}`, "danger");
  }
}

async function handleFetchMoveSuggestions(block) {
  const res = await api.suggestBlockMoves({
    commitments: state.commitments,
    tasks: state.tasks,
    current_blocks: state.currentSchedule?.blocks || [],
    pinned_blocks: state.pinnedBlocks || [],
    block_id: block.block_id,
    max_suggestions: 3,
  });
  return res?.suggestions || [];
}

async function handleMoveBlockToSlot(block, target) {
  const blocks = state.currentSchedule?.blocks || [];
  const blk = blocks.find((b) => b.block_id === block.block_id) || block;
  if (!blk || !target) return false;

  const durSlots = Math.max(
    1,
    Number(blk.end_slot || 0) - Number(blk.start_slot || 0) || Math.ceil((blk.duration_min || 60) / 15)
  );
  const startSlot = Number(target.start_slot);
  const endSlot = Number(target.end_slot || startSlot + durSlots);
  const needsHorizon14 = Boolean(target.needs_horizon_14 || endSlot > 672);
  const extendsDeadline = Boolean(
    target.extends_deadline || (blk.deadline_slot != null && endSlot > Number(blk.deadline_slot))
  );

  const commitmentsCopy = JSON.parse(JSON.stringify(state.commitments || {}));
  if (needsHorizon14 && Number(commitmentsCopy.horizon_days || 7) < 14) {
    commitmentsCopy.horizon_days = 14;
  }

  const tasksCopy = JSON.parse(JSON.stringify(state.tasks || []));
  const matchingTask = tasksCopy.find((t) => t.task_id === blk.task_id);
  let adjustedDeadlineEndSlot = blk.deadline_slot ?? null;

  if (matchingTask) {
    if (extendsDeadline) {
      const endDayIdx = Math.max(0, Math.min(13, Math.floor((endSlot - 1) / 96)));
      const endDayEn = endDayIdx < 7 ? WEEKDAYS_EN[endDayIdx] : `Next ${WEEKDAYS_EN[endDayIdx - 7]}`;
      const endMin = ((endSlot - 1) % 96 + 1) * 15;
      const endTimeStr = endMin >= 1440 ? "23:59" : minToHHMM(endMin);
      matchingTask.deadline_day = endDayEn;
      matchingTask.deadline_time = endTimeStr;
      matchingTask.due = null;
      adjustedDeadlineEndSlot = Math.max(Number(blk.deadline_slot || 0), endSlot);
    }
    if (matchingTask.start_after) {
      const startAfterSlot = resolveNowSlot({
        planning_week_start: commitmentsCopy.planning_week_start,
        now: matchingTask.start_after,
      });
      if (startAfterSlot > startSlot) {
        matchingTask.start_after = `${target.day} ${target.start_time}`;
      }
    }
  } else if (extendsDeadline) {
    adjustedDeadlineEndSlot = Math.max(Number(blk.deadline_slot || 0), endSlot);
  }

  const validationBlocks = blocks.map((b) =>
    b.block_id === blk.block_id && adjustedDeadlineEndSlot != null
      ? { ...b, deadline_slot: adjustedDeadlineEndSlot }
      : b
  );

  try {
    const targetDay = Math.floor(startSlot / 96);
    const dropRes = await api.workbenchDropPlace({
      commitments: commitmentsCopy,
      tasks: tasksCopy,
      scheduled_blocks: validationBlocks,
      tray_cells: [],
      highlighted_block_ids: (state.pinnedBlocks || []).map((p) => p.block_id),
      source: "CALENDAR",
      item_id: blk.block_id,
      target_day: targetDay,
      target_start_slot: startSlot,
      algorithm: state.activeSolver || "SCORED_GREEDY",
    });
    if (!dropRes.ok) {
      const msg = dropRes.collision?.reason_vi || "Khung giờ này trùng lịch cố định, giờ ngủ hoặc khối đang khóa Highlight.";
      showToast(`Không thể dời công việc: ${msg}`, "danger");
      return false;
    }

    pushUndoSnapshot(state, `dời "${blk.title}"`);
    state.commitments = commitmentsCopy;
    state.tasks = tasksCopy;

    const hiIds = new Set(dropRes.highlighted_block_ids || []);
    const nextBlocks = (dropRes.scheduled_blocks || []).map((b) => ({
      ...b,
      state: hiIds.has(b.block_id) ? "PINNED" : "ACCEPTED",
    }));
    state.pinnedBlocks = nextBlocks.filter((b) => hiIds.has(b.block_id));
    const movedOut = nextBlocks.find((b) => b.block_id === blk.block_id);
    if (movedOut && movedOut.due) {
      const taskObj = (state.tasks || []).find((t) => t.task_id === movedOut.task_id);
      if (taskObj && (!taskObj.due || String(movedOut.due) > String(taskObj.due))) {
        taskObj.due = movedOut.due;
        taskObj.deadline_day = null;
      }
    }
    const newlyDisplaced = (dropRes.tray_cells || []).length;
    const mergedUnplaced = _mergeCalendarMoveUnplacedTasks(dropRes.tray_cells, nextBlocks);
    const nextSched = {
      ...(state.currentSchedule || {}),
      blocks: nextBlocks,
      unplaced_tasks: mergedUnplaced,
      unplaced: mergedUnplaced,
      summary: state.currentSchedule?.summary
        ? { ...state.currentSchedule.summary, tasks_unplaced: mergedUnplaced.length }
        : state.currentSchedule?.summary,
    };
    const diff = computeScheduleDiff(blocks, nextBlocks);
    const evalReport = await evaluateCurrentScheduleV21(nextSched, state.activeSolver);
    nextSched.evaluation = evalReport;
    invalidateSolverCaches();
    state.schedulesBySolver[state.activeSolver] = nextSched;
    state.currentSchedule = nextSched;
    state.currentEvaluation = evalReport;
    state.lastScheduleDiff = {
      ...diff,
      finalizedAt: Date.now(),
      finalizedMessage: `✅ Đã dời "${blk.title}" sang ${humanizeWeekdaysVi(target.day)} ${target.start_time}.`,
    };
    closeModal("blockModal");
    renderAll();
    await persistWorkspace(true);
    if (newlyDisplaced > 0) {
      showToast(`📌 Đã dời "${blk.title}", nhưng có ${newlyDisplaced} việc chưa tìm được giờ trống mới.`, "warn", {
        onUndo: handleUndo,
      });
    } else {
      showToast(`📌 Đã dời "${blk.title}" sang ${humanizeWeekdaysVi(target.day)} ${target.start_time}.`, "ok", {
        onUndo: handleUndo,
      });
    }
    return true;
  } catch (err) {
    showToast(`Lỗi khi dời công việc: ${err.message}`, "danger");
    return false;
  }
}

async function handleTogglePin(blockId) {
  ensureUniqueCurrentScheduleBlockIds();
  const exists = state.pinnedBlocks.some((p) => p.block_id === blockId);
  const blk = (state.currentSchedule?.blocks || []).find((b) => b.block_id === blockId);
  if (exists) {
    state.pinnedBlocks = state.pinnedBlocks.filter((p) => p.block_id !== blockId);
    if (blk) blk.state = "ACCEPTED";
    showToast(`🔓 Đã tắt viền khóa Highlight${blk ? ` cho "${blk.title}"` : ""}.`, "ok");
  } else {
    if (!blk) return;
    blk.state = "PINNED";
    state.pinnedBlocks = [
      ...state.pinnedBlocks.filter((p) => p.block_id !== blockId),
      { ...blk, state: "PINNED" },
    ];
    showToast(`📌 Đã bật viền khóa Highlight cố định "${blk.title}".`, "ok");
  }
  const activePinSet = new Set(state.pinnedBlocks.map((p) => p.block_id));
  for (const b of state.currentSchedule?.blocks || []) {
    if (b.state === "PINNED" && !activePinSet.has(b.block_id)) {
      b.state = "ACCEPTED";
    }
  }
  closeModal("blockModal");
  invalidateSolverCaches();
  renderAll();
  await persistWorkspace(true);
}

function _recordCompletedHistoryEntry({ block = null, task = null, actualMin = null } = {}) {
  const tid = String(block?.task_id || task?.task_id || "");
  const title = String(block?.title || task?.title || tid || "Công việc đã xong");
  const plannedMin = Math.max(15, Number(block?.duration_min || task?.duration_min || actualMin || 60));
  const actual = Math.max(5, Number(actualMin || plannedMin));
  const wsDate = parseWeekStartDate(state.commitments?.planning_week_start);
  const schedDayIdx =
    block?.start_slot != null
      ? slotToDayIndex(block.start_slot)
      : slotToDayIndex(resolveNowSlot(state.commitments));
  const scheduledDateYmd = fmtISODate(addDays(wsDate, Math.max(0, schedDayIdx)));

  const entry = {
    id: `done_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
    block_id: block?.block_id || null,
    task_id: tid,
    title,
    category: block?.category || task?.category || "OTHER",
    day: block?.day || WEEKDAYS_EN[Math.max(0, schedDayIdx) % 7] || "",
    scheduled_date_ymd: scheduledDateYmd,
    start_time: block?.start_time || "",
    end_time: block?.end_time || "",
    planned_min: plannedMin,
    actual_min: actual,
    completed_at: new Date().toISOString(),
  };
  state.completedHistory = [entry, ...(state.completedHistory || [])].slice(0, 100);
}

async function handleDeleteCompletedHistory(entryId) {
  if (!entryId) return;
  state.completedHistory = (state.completedHistory || []).filter((c) => c.id !== entryId);
  renderAll();
  await persistWorkspace(true);
  showToast("🗑️ Đã xóa khỏi lịch sử hoàn thành.", "ok");
}

async function _completeBlockAndFreeSchedule(block, actualMin, { closeInspector = false } = {}) {
  const res = await api.completeTask({
    task_id: block.task_id,
    category: block.category,
    workspace_id: state.workspaceId,
    estimated_min: block.duration_min,
    actual_duration_min: actualMin,
    completed: true,
  });

  const allBlocks = state.currentSchedule?.blocks || [];
  const sameTaskBlocks = allBlocks.filter((b) => b.task_id === block.task_id);
  const taskIdx = state.tasks.findIndex((t) => t.task_id === block.task_id);
  const taskSnapshot = taskIdx >= 0 ? { ...state.tasks[taskIdx] } : null;
  let fullyRemoved = false;

  if (taskIdx >= 0) {
    const task = state.tasks[taskIdx];
    if (sameTaskBlocks.length <= 1) {
      state.tasks.splice(taskIdx, 1);
      state.pinnedBlocks = (state.pinnedBlocks || []).filter((p) => p.task_id !== block.task_id);
      fullyRemoved = true;
    } else {
      const totalPlannedMin = Math.max(
        15,
        sameTaskBlocks.reduce((acc, b) => acc + Math.max(15, Number(b.duration_min || 0)), 0)
      );
      const completedShareRaw = Math.round(Number(task.duration_min || totalPlannedMin) * (Number(block.duration_min || 0) / totalPlannedMin));
      const remainingRaw = Number(task.duration_min || 0) - Math.max(15, completedShareRaw);
      if (remainingRaw < 15) {
        state.tasks.splice(taskIdx, 1);
        state.pinnedBlocks = (state.pinnedBlocks || []).filter((p) => p.task_id !== block.task_id);
        fullyRemoved = true;
      } else {
        task.duration_min = Math.ceil(remainingRaw / 15) * 15;
        state.pinnedBlocks = (state.pinnedBlocks || []).filter((p) => p.block_id !== block.block_id);
      }
    }
  } else {
    const habits = state.commitments.personal_habits || [];
    const hIdx = habits.findIndex(
      (h) => block.task_id === h.habit_id || String(block.task_id || "").startsWith(`${h.habit_id}_`)
    );
    if (hIdx >= 0) {
      if (Number(habits[hIdx].frequency_per_week || 1) <= 1) {
        habits.splice(hIdx, 1);
      } else {
        habits[hIdx].frequency_per_week = Number(habits[hIdx].frequency_per_week) - 1;
      }
      state.pinnedBlocks = (state.pinnedBlocks || []).filter((p) => p.block_id !== block.block_id);
      fullyRemoved = true;
    }
  }

  _recordCompletedHistoryEntry({ block, task: taskSnapshot, actualMin });
  delete state.completedBlocks[block.block_id];
  if (closeInspector) closeModal("blockModal");
  invalidateSolverCaches();
  await refreshCalibrationAdvisory();

  if (state.currentSchedule?.blocks) {
    const nextBlocks = (state.currentSchedule.blocks || []).filter((b) => b.block_id !== block.block_id);
    const totalMin = nextBlocks.reduce(
      (acc, b) => acc + Math.max(15, Number(b.duration_min || (b.end_slot - b.start_slot) * 15)),
      0
    );
    const nextSched = {
      ...state.currentSchedule,
      blocks: nextBlocks,
      summary: {
        ...(state.currentSchedule.summary || {}),
        scheduled_blocks: nextBlocks.length,
        total_scheduled_minutes: totalMin,
      },
    };
    const evalReport = await evaluateCurrentScheduleV21(nextSched, state.activeSolver);
    nextSched.evaluation = evalReport;
    state.schedulesBySolver[state.activeSolver] = nextSched;
    state.currentSchedule = nextSched;
    state.currentEvaluation = evalReport;
    renderAll();
  } else {
    await solveActiveSolver(true);
  }
  await persistWorkspace(true);
  if (document.getElementById("taskTrackerModal")?.classList.contains("open")) {
    renderTaskTrackerModal(_latestSharedCallbacks || {});
  }

  const ratioSuffix = state.developerMode ? ` (tỷ lệ ${res.overrun_ratio}x)` : "";
  if (fullyRemoved) {
    showToast(`✔️ Đã hoàn thành "${block.title}" (${actualMin}p)${ratioSuffix} — đã xóa khỏi danh sách chưa xong.`, "ok", {
      onUndo: handleUndo,
    });
  } else {
    showToast(`✔️ Đã xong 1 phần "${block.title}" (${actualMin}p)${ratioSuffix} — đã cập nhật phần còn lại.`, "ok", {
      onUndo: handleUndo,
    });
  }
  return res;
}

async function handleCompleteTaskFromTracker({ task_id, block_id } = {}) {
  const blocks = state.currentSchedule?.blocks || [];
  const liveBlock = (block_id && blocks.find((b) => b.block_id === block_id)) || blocks.find((b) => b.task_id === task_id);
  if (liveBlock) {
    await handleCheckinBlock(liveBlock, Math.max(15, Number(liveBlock.duration_min || 60)));
    return;
  }

  const pastBlk = (state.unconfirmedPastBlocks || []).find((b) => b.block_id === block_id || b.task_id === task_id);
  if (pastBlk) {
    const dur = Math.max(15, Number(pastBlk.duration_min || 60));
    pushUndoSnapshot(state, `hoàn thành "${pastBlk.title}"`);
    state.unconfirmedPastBlocks = (state.unconfirmedPastBlocks || []).filter((b) => b.block_id !== pastBlk.block_id);
    state.pinnedBlocks = (state.pinnedBlocks || []).filter(
      (p) => p.block_id !== pastBlk.block_id && (!pastBlk.task_id || p.task_id !== pastBlk.task_id)
    );
    await api.completeTask({
      task_id: pastBlk.task_id,
      category: pastBlk.category || "ASSIGNMENT",
      workspace_id: state.workspaceId,
      estimated_min: dur,
      actual_duration_min: dur,
      completed: true,
    }).catch(() => {});
    _recordCompletedHistoryEntry({ block: pastBlk, task: null, actualMin: dur });
    renderAll();
    await persistWorkspace(true);
    showToast(`✔️ Đã hoàn thành "${pastBlk.title}".`, "ok", { onUndo: handleUndo });
    return;
  }

  const task = (state.tasks || []).find((t) => t.task_id === task_id);
  if (!task) return;
  const dur = Math.max(15, Number(task.duration_min || 60));
  pushUndoSnapshot(state, `hoàn thành "${task.title}"`);
  state.tasks = (state.tasks || []).filter((t) => t.task_id !== task_id);
  state.pinnedBlocks = (state.pinnedBlocks || []).filter((p) => p.task_id !== task_id);
  if (Array.isArray(state.currentSchedule?.unplaced_tasks)) {
    state.currentSchedule.unplaced_tasks = state.currentSchedule.unplaced_tasks.filter(
      (u) => u.task_id !== task_id
    );
  }
  invalidateSolverCaches();
  await api.completeTask({
    task_id: task.task_id,
    category: task.category || "ASSIGNMENT",
    workspace_id: state.workspaceId,
    estimated_min: dur,
    actual_duration_min: dur,
    completed: true,
  }).catch(() => {});
  _recordCompletedHistoryEntry({ block: null, task, actualMin: dur });
  renderAll();
  await persistWorkspace(true);
  showToast(`✔️ Đã hoàn thành "${task.title}".`, "ok", { onUndo: handleUndo });
}

async function handleCheckinBlock(block, actualMin) {
  pushUndoSnapshot(state, `hoàn thành "${block.title}"`);
  try {
    await _completeBlockAndFreeSchedule(block, actualMin, { closeInspector: true });
  } catch (err) {
    showToast(`Lỗi ghi nhận hoàn thành: ${err.message}`, "danger");
  }
}

async function _applyTaskDurationMutation(block, { extraMin = 0, targetDurationMin = null } = {}) {
  const isSetMode = Number.isFinite(targetDurationMin) && targetDurationMin > 0;
  const task = state.tasks.find((t) => t.task_id === block.task_id);
  const habit = !task
    ? (state.commitments.personal_habits || []).find(
      (h) => block.task_id === h.habit_id || String(block.task_id || "").startsWith(`${h.habit_id}_`)
    )
    : null;

  if (!task && !habit) {
    showToast("Không tìm thấy công việc gốc để điều chỉnh thời lượng.", "danger");
    return;
  }

  pushUndoSnapshot(
    state,
    isSetMode ? `đặt lại thời lượng "${block.title}"` : `thêm +${extraMin}p cho "${block.title}"`
  );

  let shiftedCount = 0;
  let updatedEstimateMin = isSetMode ? targetDurationMin : Math.max(15, Number(block.duration_min || 60) + extraMin);

  if (task) {
    const payload = {
      commitments: state.commitments,
      tasks: state.tasks,
      algorithm: state.activeSolver,
      task_id: block.task_id,
    };
    if (isSetMode) {
      payload.target_duration_min = targetDurationMin;
    } else {
      payload.extra_min = extraMin;
    }
    const res = await api.overrun(payload);
    updatedEstimateMin = res.new_estimate_min ?? res.new_duration_min ?? updatedEstimateMin;
    task.duration_min = updatedEstimateMin;
    shiftedCount = res.shifted_blocks_count || 0;
  } else if (habit) {
    const prevHabitDur = Math.max(15, Number(habit.duration_min || 30));
    updatedEstimateMin = isSetMode ? targetDurationMin : prevHabitDur + extraMin;
    habit.duration_min = updatedEstimateMin;
  }

  // Drop stale pins on the modified task so H1/duration checks remain consistent when re-solving
  state.pinnedBlocks = (state.pinnedBlocks || []).filter((p) => p.task_id !== block.task_id);

  closeModal("blockModal");
  invalidateSolverCaches();
  await solveActiveSolver(true);
  await persistWorkspace(true);

  if (isSetMode) {
    showToast(
      `⏱️ Đã đặt lại thời lượng "${block.title}" thành ${updatedEstimateMin}p (${shiftedCount} phiên điều chỉnh).`,
      "ok"
    );
  } else {
    showToast(
      `Đã cập nhật thêm +${extraMin}p cho "${block.title}" (${shiftedCount} phiên được điều chỉnh).`,
      "warn"
    );
  }
}

async function handleOverrunBlock(block, extraMin) {
  try {
    await _applyTaskDurationMutation(block, { extraMin });
  } catch (err) {
    showToast(`Lỗi xử lý tràn giờ: ${err.message}`, "danger");
  }
}

async function handleSetTaskDuration(block, targetDurationMin) {
  try {
    await _applyTaskDurationMutation(block, { targetDurationMin });
  } catch (err) {
    showToast(`Lỗi đặt lại thời lượng: ${err.message}`, "danger");
  }
}

async function handleRunRepair({ new_event, mode }) {
  try {
    const res = await api.repair({
      workspace_id: state.workspaceId,
      commitments: state.commitments,
      tasks: state.tasks,
      algorithm: state.activeSolver,
      schedule: state.currentSchedule,
      pinned_blocks: state.pinnedBlocks || [],
      new_event,
      mode,
    });
    pushUndoSnapshot(state, `chèn sự cố "${new_event.title}"`);
    state.commitments.fixed_events = [
      ...(state.commitments.fixed_events || []),
      { ...new_event, category: new_event.category || "DISRUPTION" },
    ];
    closeModal("disruptionModal");
    const repairedSched = res?.schedule || res?.local_repair?.schedule || null;
    invalidateSolverCaches();
    if (repairedSched && Array.isArray(repairedSched.blocks)) {
      const pinnedIds = new Set((state.pinnedBlocks || []).map((p) => p.block_id));
      repairedSched.blocks = repairedSched.blocks.map((b) =>
        pinnedIds.has(b.block_id) ? { ...b, state: "PINNED" } : b
      );
      state.pinnedBlocks = repairedSched.blocks.filter((b) => pinnedIds.has(b.block_id));
      mergeDeferredIntoSchedule(repairedSched);
      const evalReport = await evaluateCurrentScheduleV21(repairedSched, state.activeSolver);
      repairedSched.evaluation = evalReport;
      state.schedulesBySolver[state.activeSolver] = repairedSched;
      state.currentSchedule = repairedSched;
      state.currentEvaluation = evalReport;
      renderAll();
    } else {
      await solveActiveSolver(true);
    }
    await persistWorkspace(true);
    const stab = res.stability_score ?? res.stability_pct ?? res.local_repair?.stability_score ?? res.comparison?.local_stability_pct ?? res.summary?.stability_pct;
    showToast(
      `Đã chèn sự cố "${new_event.title}"${stab != null ? ` · Độ ổn định: ${stab}%` : ""}.`,
      "ok"
    );
  } catch (err) {
    showToast(`Lỗi sửa lịch: ${err.message}`, "danger");
  }
}

function markChatEdgeCasesResolved(label, targetMsgId = null) {
  const cleanLabel = String(label || "Phương án gỡ kẹt").trim();
  const hasUnplaced = (state.currentSchedule?.unplaced_tasks || []).length > 0;
  for (const m of [...(state.chatMessages || []), ...(state.copilotMessages || [])]) {
    if (!m?.edgeCase || m.edgeCase.resolved) continue;
    const isTarget = Boolean(targetMsgId && m.id === targetMsgId);
    const shouldResolveOld = !hasUnplaced && ["DEADLOCK", "PAST_TIME"].includes(m.edgeCase.type);
    if (isTarget || shouldResolveOld) {
      m.edgeCase = { ...m.edgeCase, resolved: { label: cleanLabel, appliedAt: Date.now() } };
    }
  }
}

function _isHabitOccurrenceTaskId(taskId, habitId) {
  const tid = String(taskId || "");
  const hid = String(habitId || "").trim();
  if (!tid || !hid) return false;
  if (tid === hid) return true;
  if (!tid.startsWith(`${hid}_`)) return false;
  return /^\d+$/.test(tid.slice(hid.length + 1));
}

function _applyResolvedOverloadState(res) {
  const allHabitIds = new Set(
    (state.commitments?.personal_habits || [])
      .map((h) => String(h?.habit_id || "").trim())
      .filter(Boolean)
  );
  const opCode = String(res?.option_applied?.code || res?.option_code || "").toUpperCase();
  const skippedTid = String(res?.option_applied?.task_id || res?.target_task_id || "");
  if (opCode === "SKIP_HABIT" && skippedTid && Array.isArray(state.commitments?.personal_habits)) {
    const resolvedList = Array.isArray(res?.resolved_tasks) ? res.resolved_tasks : null;
    const skippedBlk = (state.currentSchedule?.blocks || []).find(
      (b) => String(b?.task_id || "") === skippedTid
    );
    state.commitments.personal_habits = state.commitments.personal_habits
      .map((h) => {
        const hid = String(h?.habit_id || "").trim();
        if (!hid || !_isHabitOccurrenceTaskId(skippedTid, hid)) return h;
        const remainingFreq = resolvedList
          ? resolvedList.filter((t) => _isHabitOccurrenceTaskId(t?.task_id, hid)).length
          : Math.max(0, Number(h.frequency_per_week || 1) - 1);
        if (remainingFreq <= 0) return null;
        const nextAvoid = Array.isArray(h.avoid_days) ? [...h.avoid_days] : [];
        if (skippedBlk?.day && !nextAvoid.includes(skippedBlk.day) && nextAvoid.length < 7 - remainingFreq) {
          nextAvoid.push(skippedBlk.day);
        }
        return { ...h, frequency_per_week: remainingFreq, avoid_days: nextAvoid };
      })
      .filter(Boolean);
  }
  if (Array.isArray(res?.resolved_tasks)) {
    state.tasks = res.resolved_tasks.filter((t) => {
      const tid = String(t.task_id || "");
      for (const hid of allHabitIds) {
        if (_isHabitOccurrenceTaskId(tid, hid)) return false;
      }
      return true;
    });
    // Also retain normal tasks if none were stripped
    if (state.tasks.length === 0 && res.resolved_tasks.length > 0 && allHabitIds.size === 0) {
      state.tasks = res.resolved_tasks;
    }
  }
  const hasNextWeekTask = (state.tasks || []).some((t) => String(t.deadline_day || "").startsWith("Next "));
  if (hasNextWeekTask && Number(state.commitments.horizon_days || 7) < 14) {
    state.commitments.horizon_days = 14;
  }
  if (Array.isArray(state.pinnedBlocks) && state.pinnedBlocks.length > 0) {
    const keptTaskIds = new Set((state.tasks || []).map((t) => String(t.task_id || "")));
    const activePreviewTaskIds = new Set(
      (res?.blocks || res?.schedule?.blocks || []).map((b) => String(b.task_id || "")).filter(Boolean)
    );
    const habitFreqMap = new Map(
      (state.commitments?.personal_habits || []).map((h) => [String(h.habit_id || ""), Number(h.frequency_per_week || 0)])
    );
    state.pinnedBlocks = state.pinnedBlocks.filter((pb) => {
      const pid = String(pb?.task_id || "");
      const hMatch = pid.match(/^(.+?)_(\d+)$/);
      if (hMatch && habitFreqMap.has(hMatch[1])) {
        const freq = habitFreqMap.get(hMatch[1]);
        if (!freq || Number(hMatch[2]) > freq) return false;
      }
      if (habitFreqMap.has(pid) && habitFreqMap.get(pid) <= 0) return false;
      return keptTaskIds.has(pid) || activePreviewTaskIds.has(pid);
    });
  }
}

async function handleApplyChatOverloadOption({ msgId, label, optionId, optionCode, targetTaskId, channel = "main" }) {
  if (state.chatBusy) return;
  const targetMsg = findChatMessageById(msgId);
  if (targetMsg?.edgeCase?.resolved) return;

  state.chatBusy = true;
  renderAll();
  let previewRes = null;
  try {
    previewRes = await api.overloadPreview({
      commitments: state.commitments,
      tasks: state.tasks,
      algorithm: state.activeSolver,
      schedule: state.currentSchedule,
      pinned_blocks: state.pinnedBlocks || [],
      option_id: optionId,
      option_code: optionCode,
      target_task_id: targetTaskId,
    });
  } catch (err) {
    state.chatBusy = false;
    renderAll();
    showToast(`Lỗi xem trước phương án gỡ kẹt: ${err.message}`, "danger");
    return;
  }
  state.chatBusy = false;
  renderAll();

  const chosenText = label || previewRes?.option_applied?.description || optionCode || "Phương án gỡ kẹt";
  const prevMap = new Map(
    (state.currentSchedule?.blocks || []).map((b) => [
      String(b.block_id || `${b.task_id}_${b.chunk_index || 1}`),
      `${b.start_slot}-${b.end_slot}-${b.duration_min}`,
    ])
  );
  const previewBlocks = previewRes?.blocks || previewRes?.schedule?.blocks || [];
  const hiBlockIds = new Set((previewRes?.proposed_block_ids || []).map((x) => String(x)));
  for (const b of previewBlocks) {
    const bid = String(b.block_id || `${b.task_id}_${b.chunk_index || 1}`);
    const sig = `${b.start_slot}-${b.end_slot}-${b.duration_min}`;
    if (!prevMap.has(bid) || prevMap.get(bid) !== sig) {
      hiBlockIds.add(bid);
    }
  }

  const commitOverloadFix = async () => {
    pushUndoSnapshot(state, chosenText);
    state.chatBusy = true;
    renderAll();
    try {
      _applyResolvedOverloadState(previewRes);
      state.overloadPreview = null;
      state.edgeCaseBanner = null;
      state.lastScheduleDiff = {
        added: [],
        moved: [],
        finalizedAt: Date.now(),
        finalizedMessage: "✅ Đã hoàn tất và chốt lịch trình mới sau khi gỡ kẹt!",
      };
      invalidateSolverCaches();
      await solveActiveSolver(true);

      const remaining = state.currentSchedule?.unplaced_tasks || [];
      markChatEdgeCasesResolved(chosenText, msgId);
      let replyText;
      let nextEdgeCase = null;
      if (remaining.length === 0) {
        replyText = `✅ **Đã resolve (gỡ kẹt) xong!** Mình đã áp dụng: **${chosenText}** và cập nhật lại lịch trình cho bạn.`;
      } else {
        const remTitles = remaining.map((u) => u.title || u.task_id).slice(0, 3).join(", ");
        replyText = `✅ Đã áp dụng: **${chosenText}**. Tuy nhiên vẫn còn **${remaining.length} việc** chưa xếp được (${remTitles}) — bạn có thể chọn xử lý tiếp hoặc xóa bớt trong Danh Sách Việc nhé.`;
        if (state.currentSchedule?.overload?.options?.length) {
          nextEdgeCase = {
            type: "DEADLOCK",
            severity: "danger",
            message_vi: `Vẫn còn ${remaining.length} việc chưa xếp được (${remTitles}). Chọn thêm một hướng gỡ rối bên dưới:`,
            suggestions: state.currentSchedule.overload.options.slice(0, 4).map((opt) => ({
              action: "OVERLOAD_OPTION",
              option_id: opt.id || "O1",
              option_code: opt.code || "",
              target_task_id: opt.task || "",
              label: opt.label || "Điều chỉnh lịch",
            })),
          };
        }
      }

      const outStream = channel === "copilot" ? state.copilotMessages : state.chatMessages;
      outStream.push({
        id: `a_${Date.now()}`,
        role: "assistant",
        text: replyText,
        edgeCase: nextEdgeCase,
        postActions: [{ action: "OPEN_CALENDAR", label: "🗓️ Kiểm tra lịch trình" }],
      });
      await persistWorkspace(true);
      showToast(`✔️ Đã áp dụng: ${chosenText}`, "ok", { onUndo: handleUndo });
    } catch (err) {
      showToast(`Lỗi áp dụng phương án gỡ kẹt: ${err.message}`, "danger");
    } finally {
      state.chatBusy = false;
      renderAll();
    }
  };

  openOptionPreviewModal(null, null, _latestSharedCallbacks || {}, {
    modalTitle: `Xem trước xử lý xung đột — ${chosenText}`,
    newLegendLabel: "Khối được thêm / dời mới (Highlight)",
    confirmLabel: "✅ Đồng ý & Cập nhật vào lịch",
    hideManualBtn: true,
    opt: {
      option_id: previewRes?.option_id || optionId || "OVERLOAD",
      title_vi: chosenText,
      placement_summary_vi: chosenText,
      highlight_block_ids: [...hiBlockIds],
      target_task_ids: [],
      commitments: state.commitments,
      schedule: previewRes?.schedule || { blocks: previewBlocks },
    },
    bundle: {
      baseline_commitments: state.commitments,
      baseline_blocks: state.currentSchedule?.blocks || [],
    },
    onAccept: commitOverloadFix,
  });
}

async function handlePreviewOverload(optionId, optionCode, targetTaskId, optionLabel = "") {
  try {
    const res = await api.overloadPreview({
      commitments: state.commitments,
      tasks: state.tasks,
      algorithm: state.activeSolver,
      schedule: state.currentSchedule,
      pinned_blocks: state.pinnedBlocks || [],
      option_id: optionId,
      option_code: optionCode,
      target_task_id: targetTaskId,
    });
    res._optionLabel = optionLabel || res.option_applied?.description || optionCode || "Phương án gỡ kẹt";
    state.overloadPreview = res;
    closeModal("overloadModal");
    setActiveView("calendar");
    showToast("👁️ Đang xem thử phương án gỡ kẹt (các khối nét đứt trên lịch).", "ok");
  } catch (err) {
    showToast(`Lỗi xem thử gỡ kẹt: ${err.message}`, "danger");
  }
}

async function handleApplyOverloadPreview() {
  if (!state.overloadPreview) return;
  const label = state.overloadPreview._optionLabel || state.overloadPreview.option_applied?.description || "Phương án gỡ kẹt";
  pushUndoSnapshot(state, label);
  _applyResolvedOverloadState(state.overloadPreview);
  state.overloadPreview = null;
  state.edgeCaseBanner = null;
  state.lastScheduleDiff = {
    added: [],
    moved: [],
    finalizedAt: Date.now(),
    finalizedMessage: "✅ Đã hoàn tất và chốt lịch trình mới sau khi gỡ kẹt!",
  };
  invalidateSolverCaches();
  await solveActiveSolver(true);
  markChatEdgeCasesResolved(label);
  const remaining = state.currentSchedule?.unplaced_tasks || [];
  state.chatMessages.push({
    id: `a_${Date.now()}`,
    role: "assistant",
    text:
      remaining.length === 0
        ? `✅ **Đã resolve (gỡ kẹt) xong!** Mình đã áp dụng phương án: **${label}**.`
        : `✅ Đã áp dụng phương án: **${label}** (còn ${remaining.length} việc chưa xếp được).`,
    postActions: [{ action: "OPEN_CALENDAR", label: "🗓️ Kiểm tra lịch trình" }],
  });
  await persistWorkspace(true);
  renderAll();
  showToast("✔️ Đã áp dụng phương án gỡ kẹt và chốt lịch mới.", "ok", { onUndo: handleUndo });
}

function _resolveExportDateTag() {
  try {
    return fmtISODate(parseWeekStartDate(state.commitments?.planning_week_start));
  } catch {
    return "schedule";
  }
}

function _openPrintableHtmlDocument(htmlText, preOpenedWin, toastMsg) {
  if (preOpenedWin && !preOpenedWin.closed) {
    preOpenedWin.document.open();
    preOpenedWin.document.write(htmlText);
    preOpenedWin.document.close();
    preOpenedWin.focus();
    showToast(toastMsg || "🖨️ Đã mở bản in — chọn 'Lưu dưới dạng PDF' để tải file PDF.", "ok");
    return;
  }

  const iframe = document.createElement("iframe");
  iframe.style.position = "fixed";
  iframe.style.right = "0";
  iframe.style.bottom = "0";
  iframe.style.width = "0";
  iframe.style.height = "0";
  iframe.style.border = "0";
  iframe.setAttribute("aria-hidden", "true");
  iframe.onload = () => {
    try {
      const w = iframe.contentWindow;
      const cleanup = () => {
        setTimeout(() => iframe.remove(), 500);
      };
      if (w) {
        w.addEventListener?.("afterprint", cleanup, { once: true });
        w.focus();
        w.print();
        setTimeout(cleanup, 60000);
      } else {
        cleanup();
      }
    } catch {
      iframe.remove();
    }
  };
  iframe.srcdoc = htmlText;
  document.body.appendChild(iframe);
  showToast("🖨️ Đang mở hộp thoại In / Lưu PDF...", "ok");
}

function _preOpenPrintWindow() {
  let printWin = null;
  try {
    printWin = window.open("", "SMARTSCHEDULE_AUTOPRINT");
    if (printWin && !printWin.closed) {
      printWin.document.open();
      printWin.document.write(
        '<!DOCTYPE html><html lang="vi"><head><meta charset="UTF-8"><title>Đang chuẩn bị bản PDF...</title></head><body style="font-family:sans-serif;padding:24px;color:#173b24;">⏳ Đang tạo bản xem trước để in / lưu PDF...</body></html>'
      );
      printWin.document.close();
    }
  } catch {
    printWin = null;
  }
  return printWin;
}

async function handleExport(fmt) {
  closeAllPopovers();
  const prettyDownloadMeta = {
    xlsx: { filename: "smartschedule_lich_tuan.xlsx", label: "Excel (.xlsx)" },
    pdf_schedule: { filename: "smartschedule_lich_tuan.pdf", label: "PDF Lịch tuần" },
    pdf: { filename: "smartschedule_lich_tuan.pdf", label: "PDF Lịch tuần" },
    pdf_biorhythm: { filename: "smartschedule_nhip_sinh_hoc.pdf", label: "PDF Nhịp sinh học" },
  }[fmt];
  const isPdfVariant = fmt === "pdf_biorhythm" || fmt === "pdf_schedule" || fmt === "pdf";
  let printWin = isPdfVariant ? _preOpenPrintWindow() : null;
  try {
    const payload = {
      commitments: state.commitments,
      tasks: state.tasks,
      algorithm: state.activeSolver,
      schedule: state.currentSchedule,
      pinned_blocks: state.pinnedBlocks || [],
    };
    if (fmt === "csv" || fmt === "xlsx") {
      if (fmt === "csv") payload.layout = "timetable";
      payload.hide_sleep = Boolean(state.hideSleepHours);
    }
    if (fmt === "ics") {
      payload.friendly = true;
    }
    if (isPdfVariant) {
      payload.allow_html_fallback = true;
      payload.hide_sleep = Boolean(state.hideSleepHours);
    }

    const blob = await api.exportFile(fmt, payload);
    if (isPdfVariant && String(blob.type || "").toLowerCase().includes("text/html")) {
      const htmlText = await blob.text();
      _openPrintableHtmlDocument(
        htmlText,
        printWin,
        `🖨️ Đã mở bản ${prettyDownloadMeta ? prettyDownloadMeta.label : "PDF"} — chọn 'Lưu dưới dạng PDF' để lưu.`
      );
      return;
    }
    try {
      if (printWin && !printWin.closed) printWin.close();
    } catch { }

    const dateTag = _resolveExportDateTag();
    const defaultFilename =
      fmt === "ics"
        ? `SmartSchedule_TKB_${dateTag}.ics`
        : fmt === "csv"
          ? `SmartSchedule_TKB_${dateTag}.csv`
          : `SmartSchedule_${dateTag}.${fmt}`;
    const filename = prettyDownloadMeta ? prettyDownloadMeta.filename : defaultFilename;

    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    showToast(
      prettyDownloadMeta
        ? `Đã xuất ${prettyDownloadMeta.label} thành công.`
        : `Đã xuất tệp ${filename} thành công.`,
      "ok"
    );
  } catch (err) {
    try {
      if (printWin && !printWin.closed) printWin.close();
    } catch { }
    showToast(`Lỗi xuất ${prettyDownloadMeta ? prettyDownloadMeta.label : `.${fmt}`}: ${err.message}`, "danger");
  }
}

async function handleExportPrintablePdf() {
  closeAllPopovers();
  const printWin = _preOpenPrintWindow();
  try {
    const blob = await api.exportFile("html", {
      commitments: state.commitments,
      tasks: state.tasks,
      algorithm: state.activeSolver,
      schedule: state.currentSchedule,
      hide_sleep: Boolean(state.hideSleepHours),
    });
    const htmlText = await blob.text();
    _openPrintableHtmlDocument(
      htmlText,
      printWin,
      "🖨️ Đã mở Thời khóa biểu — chọn 'Lưu dưới dạng PDF' để tải file PDF."
    );
  } catch (err) {
    try {
      if (printWin && !printWin.closed) printWin.close();
    } catch { }
    showToast(`Lỗi xuất bản in / PDF: ${err.message}`, "danger");
  }
}

// ============================================================================
// NAVIGATION, SIDEBAR SLIDER, DEVELOPER MODE & RENDERING ORCHESTRATION
// ============================================================================

function setLeftSidebarOpen(open) {
  state.leftSidebarOpen = Boolean(open);
  document.body.classList.toggle("left-sidebar-open", state.leftSidebarOpen);
  const sidebar = document.getElementById("leftNavSidebar");
  const btn = document.getElementById("btnToggleLeftSidebar");
  sidebar?.classList.toggle("collapsed", !state.leftSidebarOpen);
  btn?.setAttribute("aria-expanded", String(state.leftSidebarOpen));
}

function setCopilotCollapsed(collapsed) {
  state.copilotCollapsed = Boolean(collapsed);
  const layout = document.getElementById("calendarCopilotLayout") || document.querySelector(".calendar-with-copilot-layout");
  const expandBtn = document.getElementById("btnExpandCopilotDrawer");
  layout?.classList.toggle("copilot-collapsed", state.copilotCollapsed);
  if (expandBtn) {
    expandBtn.hidden = !state.copilotCollapsed;
  }
}

function setDeveloperMode(enabled, notify = false) {
  state.developerMode = Boolean(enabled);
  document.body.classList.toggle("app-developer-mode", state.developerMode);
  const chk = document.getElementById("chkDeveloperMode");
  if (chk) chk.checked = state.developerMode;

  if (!state.developerMode) {
    setDevPanelOpen(false);
    if (["weights", "benchmark", "showcase"].includes(state.activeView)) {
      setActiveView("chat");
    }
    if (state.isDevSample) {
      restoreNormalRealTimeWorkspace();
    } else if (state.commitments) {
      syncCommitmentsToRealTime();
    }
  }
  renderAll();
  if (notify) {
    showToast(
      state.developerMode
        ? "🛠️ Đã bật Developer Mode: Hiển thị thông số ẩn (SHA-256, nhịp sinh học, buffer, chia nhỏ)."
        : "Đã chuyển về giao diện Người dùng tối giản.",
      "ok"
    );
  }
}

async function handleMutateCommitments(mutatorFn, actionLabel = "cập nhật nhịp sinh học", toastMsg = "") {
  pushUndoSnapshot(state, actionLabel);
  await mutatorFn();
  syncUserProfileSettingsInputs();
  invalidateSolverCaches();
  const ok = await solveActiveSolver(true);
  if (!ok) return;
  await persistWorkspace(true);
  if (toastMsg) {
    showToast(toastMsg, "ok", { onUndo: handleUndo });
  }
}

function resetAllBlockHighlights() {
  state.pinnedBlocks = [];
  if (Array.isArray(state.currentSchedule?.blocks)) {
    for (const b of state.currentSchedule.blocks) {
      if (b.state === "PINNED") b.state = "ACCEPTED";
    }
  }
}

function ensureUniqueCurrentScheduleBlockIds() {
  const blocks = state.currentSchedule?.blocks;
  if (!Array.isArray(blocks) || blocks.length <= 1) return;
  const seen = new Set();
  for (const b of blocks) {
    let bid = String(b.block_id || `${b.task_id || "BLK"}_P1`);
    if (seen.has(bid)) {
      let suf = 2;
      while (seen.has(`${b.task_id || "BLK"}_P${suf}`)) suf += 1;
      bid = `${b.task_id || "BLK"}_P${suf}`;
      b.block_id = bid;
    }
    seen.add(bid);
  }
}

function setActiveView(viewName, renderNow = true) {
  state.activeView = viewName;
  document.body.setAttribute("data-active-view", viewName);
  document.body.classList.toggle("view-calendar-active", viewName === "calendar" || viewName === "list");

  document.querySelectorAll("[data-view-tab]").forEach((btn) => {
    const active = btn.getAttribute("data-view-tab") === viewName;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-selected", String(active));
  });
  const map = {
    chat: "viewChat",
    calendar: "viewCalendar",
    list: "viewList",
    biorhythm: "viewBiorhythm",
    weights: "viewWeights",
    benchmark: "viewBenchmark",
    showcase: "viewShowcase",
  };
  Object.entries(map).forEach(([k, id]) => {
    document.getElementById(id)?.classList.toggle("active", k === viewName);
  });
  if (viewName === "calendar") {
    setCopilotCollapsed(state.copilotCollapsed);
  }
  if (viewName === "biorhythm" && !state.calibration) {
    refreshCalibrationAdvisory().then(() => {
      if (state.activeView === "biorhythm") renderAll();
    });
  }

  if (viewName === "weights" && !state.weightsData) {
    fetchSolverWeights(false);
    return;
  }
  if (renderNow) renderAll();
}

let _latestSharedCallbacks = null;

function renderAll() {
  ensureUniqueCurrentScheduleBlockIds();
  harvestUnconfirmedPastBlocks();
  renderDailyProgressBar();
  renderWeeklyReviewBadge();
  renderTopBar();
  renderSolverRibbon();
  renderCalendarRangeLabel();
  renderTelemetryStrip();
  renderHealthV21Panels();
  renderDevHiddenTaskInspector();

  const sharedCallbacks = {
    onInspectBlock: (blockId, focusSection = null) => openBlockModal(blockId, focusSection),
    onClickPastUnconfirmedBlock: (blockId) => openPastConfirmModal(blockId, sharedCallbacks),
    onRecordFrozenPastCompleted: async (blk, actualMin) => {
      _recordCompletedHistoryEntry({ block: blk, task: null, actualMin });
      await refreshCalibrationAdvisory();
      renderAll();
      await persistWorkspace(true);
      showToast(`✔️ Đã xác nhận hoàn thành "${blk.title}" — đã xóa khỏi lịch quá khứ.`, "ok");
    },
    onCompleteLivePastBlock: async (blk) => {
      const dur = Math.max(15, Number(blk.duration_min || (blk.end_slot - blk.start_slot) * 15));
      await handleCheckinBlock(blk, dur);
    },
    onApplyRescheduledPastTask: async (pastBlk, res) => {
      pushUndoSnapshot(state, `xếp lại "${pastBlk.title}"`);
      state.unconfirmedPastBlocks = (state.unconfirmedPastBlocks || []).filter(
        (b) => b.block_id !== pastBlk.block_id
      );
      if (res.updated_commitments) state.commitments = res.updated_commitments;
      if (Array.isArray(res.updated_tasks)) state.tasks = res.updated_tasks;
      if (Array.isArray(res.updated_pinned_blocks)) state.pinnedBlocks = res.updated_pinned_blocks;
      if (res.schedule) {
        mergeDeferredIntoSchedule(res.schedule);
        const evalReport = await evaluateCurrentScheduleV21(res.schedule, state.activeSolver);
        res.schedule.evaluation = evalReport;
        invalidateSolverCaches();
        state.schedulesBySolver[state.activeSolver] = res.schedule;
        state.currentSchedule = res.schedule;
        state.currentEvaluation = evalReport;
      } else {
        invalidateSolverCaches();
        await solveActiveSolver(true);
      }
      ensureCalendarShowsBlocks(
        (state.currentSchedule?.blocks || []).filter((b) => b.task_id === pastBlk.task_id)
      );
      renderAll();
      await persistWorkspace(true);
      showToast(`⏳ Đã đưa "${pastBlk.title}" sang lịch hiện tại & tương lai!`, "ok", { onUndo: handleUndo });
    },
    onApplyBioCommitmentsPatch: async (nextComm, msg) => {
      await handleMutateCommitments(
        () => {
          state.commitments = nextComm;
        },
        "cập nhật trọng số nhịp sinh học tuần",
        msg || "Đã cập nhật trọng số Nhịp sinh học!"
      );
    },
    onPersistAndRender: async () => {
      renderAll();
      await persistWorkspace(true);
    },
    onTogglePin: (blockId) => handleTogglePin(blockId),
    onOpenInputModal: (tab = "tasks") => openInputModal(tab),
    onPreviewChatOption: (msgId, optId) => openOptionPreviewModal(msgId, optId, sharedCallbacks),
    onAcceptChatOption: (msgId, opt) => handleAcceptChatOption(msgId, opt),
    onRegenerateChatOptions: (msgId) => regenerateProposalOptions(msgId, sharedCallbacks),
    onOpenManualWorkbench: (msgId) => {
      const targetMsg = findChatMessageById(msgId);
      openManualWorkbenchModal({ msgId, bundle: targetMsg?.proposalBundle || null }, sharedCallbacks);
    },
    onSaveManualWorkbench: (payload) => handleSaveManualWorkbench(payload),
    onRerenderChat: () => {
      renderUnconfirmedPastDrawer(sharedCallbacks);
      renderChatWorkspaces(sharedCallbacks);
      persistWorkspace(true);
    },
    onEditTask: (taskId) => {
      openQuickEditTaskModal(taskId);
    },
    onEditFixedEvent: (eventId) => {
      state.editingFixedEventId = eventId;
      openInputModal("commitments");
    },
    onEditHabit: (habitId) => {
      state.editingHabitId = habitId;
      openInputModal("profile");
    },
    onDeleteHabit: (habitId) => {
      if (!habitId) return;
      handleMutateCommitments(
        () => {
          state.commitments.personal_habits = (state.commitments.personal_habits || []).filter(
            (h) => h.habit_id !== habitId
          );
        },
        "xóa thói quen",
        "🗑️ Đã xóa thói quen khỏi lịch tuần."
      );
    },
    onDeleteTask: (taskId) => handleDeleteTask(taskId),
    onDeleteCompletedHistory: (entryId) => handleDeleteCompletedHistory(entryId),
    onDeleteFixedEvent: (eventId) => handleDeleteFixedEvent(eventId),
    onImportIcsFile: (filename, content, channel = "main") => handleImportIcsFile(filename, content, channel),
    onClearChat: (channel = "main") => handleClearChat(channel),
    onDropMoveBlock: (bid, slot, day, time) => handleDropMoveBlock(bid, slot, day, time),
    onOpenOverloadRescue: () => openOverloadModal(),
    onApplyOverloadPreview: () => handleApplyOverloadPreview(),
    onCancelOverloadPreview: () => {
      state.overloadPreview = null;
      renderAll();
    },
    onRefreshWeights: () => fetchSolverWeights(false),
    onRunBenchmarkAll: () => runBenchmarkAll(true),
    onSelectSolver: async (solverKey, jumpToCalendar = false) => {
      state.activeSolver = solverKey;
      if (jumpToCalendar) setActiveView("calendar");
      await solveActiveSolver(false);
    },
    onSyncRangeLabel: () => {
      renderTopBar();
      renderCalendarRangeLabel();
    },
    onBackToCalendar: () => setActiveView("calendar"),
    onShiftWeek: (deltaDays) => shiftWeek(deltaDays),
    onSetViewWeek: (offsetWeeks) => setViewWeek(offsetWeeks),
    onLoadSuite: async (src, id, seed, horizon = null) => {
      await loadSuite(src, id, seed, true, horizon);
      setActiveView("calendar");
    },
    onSendChatPrompt: (prompt, modeHint, attachments = [], channel = "main", metaOpts = {}) =>
      handleChatPrompt(prompt, modeHint, attachments, channel, metaOpts),
    onOpenCalendarView: () => setActiveView("calendar"),
    onOpenChatView: () => setActiveView("chat"),
    onOpenListView: () => setActiveView("list"),
    onOpenBiorhythmView: () => setActiveView("biorhythm"),
    onOpenHabitsTab: () => openInputModal("profile"),
    onExportFile: (fmt) => handleExport(fmt),
    onOpenTaskTracker: (tab = "unfinished") => openTaskTrackerModal(tab, sharedCallbacks),
    onCompleteTaskFromTracker: (item) => handleCompleteTaskFromTracker(item),
    onCommitAttachmentSubtasks: (pl) => handleCommitAttachmentSubtasks(pl),
    onUndo: () => handleUndo(),
    onToggleCopilotDrawer: () => setCopilotCollapsed(!state.copilotCollapsed),
    onPreviewOverloadOption: (optId, code, tid) => handlePreviewOverload(optId, code, tid),
    onApplyChatOverloadOption: (opts) => handleApplyChatOverloadOption(opts),
    onMutateCommitments: (fn, label, msg) => handleMutateCommitments(fn, label, msg),
    onApplyCalibrationAlpha: () => applyRecommendedCalibrationAlpha(),
    onToast: (msg, tone) => showToast(msg, tone),
  };
  _latestSharedCallbacks = sharedCallbacks;

  renderUnconfirmedPastDrawer(sharedCallbacks);
  renderChatWorkspaces(sharedCallbacks);

  if (state.activeView === "calendar") {
    const stage = document.getElementById("calendarMainStage") || document.getElementById("viewCalendar");
    renderCalendarView(stage, sharedCallbacks);
  } else if (state.activeView === "list") {
    renderListView(document.getElementById("viewList"), sharedCallbacks);
  } else if (state.activeView === "biorhythm") {
    renderBiorhythmView(document.getElementById("viewBiorhythm"), sharedCallbacks);
  } else if (state.activeView === "weights") {
    renderWeightsView(document.getElementById("viewWeights"), sharedCallbacks);
  } else if (state.activeView === "benchmark") {
    renderBenchmarkView(document.getElementById("viewBenchmark"), sharedCallbacks);
  } else if (state.activeView === "showcase") {
    renderShowcaseView(document.getElementById("viewShowcase"), sharedCallbacks);
  }
}

function applyTheme(themeKey, notify = false) {
  const valid = ["botanical", "light", "dark"].includes(themeKey) ? themeKey : "botanical";
  state.theme = valid;
  document.documentElement.setAttribute("data-theme", valid);
  try {
    localStorage.setItem("smartschedule_theme", valid);
  } catch { }
  document.querySelectorAll("[data-set-theme]").forEach((btn) => {
    btn.classList.toggle("active", btn.getAttribute("data-set-theme") === valid);
  });
  if (notify) {
    const names = { botanical: "Rừng cây (Botanical)", light: "Sáng tối giản", dark: "Rừng đêm (Dark)" };
    showToast(`Đã chuyển sang giao diện ${names[valid]}.`, "ok");
  }
}

function setDevPanelOpen(open) {
  state.devPanelOpen = Boolean(open);
  const panel = document.getElementById("devSidePanel");
  const btn = document.getElementById("btnToggleDevPanel");
  panel?.classList.toggle("open", state.devPanelOpen);
  btn?.classList.toggle("active", state.devPanelOpen);
  btn?.setAttribute("aria-expanded", String(state.devPanelOpen));
}

function renderTopBar() {
  const suiteBadge = document.getElementById("activeSuiteBadge");
  if (suiteBadge) suiteBadge.textContent = state.suiteLabel;
  const devLbl = document.getElementById("devSuiteLabel");
  if (devLbl) devLbl.textContent = state.suiteLabel;
  const taskCnt = document.getElementById("txtInputTaskCount");
  if (taskCnt) taskCnt.textContent = String(state.tasks.length);
  const sideBadge = document.getElementById("leftSidebarTaskBadge");
  if (sideBadge) sideBadge.textContent = `${state.tasks.length} công việc đang theo dõi`;

  const horizon = Number(state.commitments.horizon_days || 7);
  const planWs = parseWeekStartDate(state.commitments.planning_week_start);
  const offset = Number(state.viewWeekOffset) || 0;
  const ws = addDays(planWs, offset * 7);
  const we = addDays(ws, offset === 0 ? horizon - 1 : 6);
  const weekTxt = document.getElementById("txtWeekRange");
  if (weekTxt) weekTxt.textContent = `${fmtDDMM(ws)} – ${fmtDDMM(we)}/${we.getFullYear()}`;
  document.getElementById("btnHorizon7")?.classList.toggle("active", horizon === 7);
  document.getElementById("btnHorizon14")?.classList.toggle("active", horizon === 14);

  const chkSleep = document.getElementById("chkSettingHideSleep");
  const chkSmart = document.getElementById("chkSettingSmartTriage");
  const chkEnergy = document.getElementById("chkSettingEnergy");
  const chkTech = document.getElementById("chkSettingTechMeta");
  if (chkSleep) chkSleep.checked = Boolean(state.hideSleepHours);
  if (chkSmart) chkSmart.checked = Boolean(state.smartTriageMode);
  const undoBtn = document.getElementById("btnTopbarUndo");
  if (undoBtn) {
    const hasUndo = canUndo();
    undoBtn.hidden = !hasUndo;
    undoBtn.disabled = !hasUndo;
  }
  if (chkEnergy) chkEnergy.checked = Boolean(state.showEnergyBackdrop);
  if (chkTech) chkTech.checked = Boolean(state.showTechMetaOnBlocks);
  syncSleepScheduleSettingsDom();
}

function renderCalendarRangeLabel() {
  const lbl = document.getElementById("txtCalendarRangeLabel");
  if (!lbl) return;
  const count = Number(state.visibleDaysCount) || 7;
  const ws = parseWeekStartDate(state.commitments.planning_week_start);
  if (Number(state.viewWeekOffset)) {
    const offStart = addDays(ws, Number(state.viewWeekOffset) * 7);
    lbl.textContent =
      count === 1
        ? `Theo ngày · T2 ${fmtDDMM(offStart)}`
        : count === 7
          ? `Tuần · từ T2 ${fmtDDMM(offStart)}`
          : `${count} ngày · từ T2 ${fmtDDMM(offStart)}`;
    return;
  }
  const startDt = addDays(ws, state.scrubberStartDay);
  const dayShort = WEEKDAYS_VI_SHORT[state.scrubberStartDay % 7];
  if (count === 1) {
    lbl.textContent = `Theo ngày · ${dayShort} ${fmtDDMM(startDt)}`;
  } else if (count === 7) {
    lbl.textContent = state.scrubberStartDay === 0 ? "Tuần (7 ngày)" : `7 ngày · từ ${dayShort} ${fmtDDMM(startDt)}`;
  } else {
    lbl.textContent = `${count} ngày · từ ${dayShort} ${fmtDDMM(startDt)}`;
  }
}

function renderCalendarRangePopover() {
  const pop = document.getElementById("calendarRangePopover");
  if (!pop) return;
  const count = Number(state.visibleDaysCount) || 7;
  const horizon = Math.max(7, Math.min(14, Number(state.commitments.horizon_days) || 7));
  const ws = parseWeekStartDate(state.commitments.planning_week_start);
  const wsIso = fmtISODate(ws);

  const modes = [
    { days: 1, label: "Theo ngày (1 ngày)", sub: "Tập trung chi tiết từng ngày" },
    { days: 3, label: "3 ngày", sub: "Gọn, dễ đọc trên màn nhỏ" },
    { days: 5, label: "5 ngày", sub: "Cân bằng giữa rộng và chi tiết" },
    { days: 7, label: "Cả tuần (7 ngày)", sub: "Toàn cảnh 7 ngày liên tiếp" },
  ];

  const startDayChips = Array.from({ length: horizon }, (_, d) => {
    const dt = addDays(ws, d);
    const active = d === state.scrubberStartDay;
    return `<button type="button" class="day-chip ${active ? "is-today" : ""}" data-range-start-day="${d}" title="Bắt đầu từ ${WEEKDAYS_VI_FULL[d % 7]} ${fmtDDMM(dt)}">
      ${WEEKDAYS_VI_SHORT[d % 7]} <span class="mono">${fmtDDMM(dt)}</span>
    </button>`;
  }).join("");

  pop.innerHTML = `
    <div class="settings-section">
      <div class="popover-section-title">Chế độ hiển thị lịch</div>
      <div style="display:flex;flex-direction:column;gap:2px;">
        ${modes
      .map(
        (m) => `
          <button type="button" class="range-option ${count === m.days ? "active" : ""}" data-range-days="${m.days}">
            <div>
              <div>${m.label}</div>
              <div style="font-size:11px;color:var(--p-muted);font-weight:400;">${m.sub}</div>
            </div>
            ${count === m.days ? `<span class="badge badge-info">Đang chọn</span>` : ""}
          </button>`
      )
      .join("")}
      </div>
    </div>

    <div class="settings-section">
      <div class="popover-section-title">Chọn ngày bắt đầu hiển thị</div>
      <div class="day-chips">${startDayChips}</div>
      <div class="field dev-mode-only" style="margin-top:6px;">
        <label for="inpRangeWeekStart" style="font-size:11.5px;color:var(--p-muted);">Hoặc dời ngày mốc đầu tuần (DD/MM/YYYY)</label>
        <input type="date" id="inpRangeWeekStart" class="input mono" value="${wsIso}" style="min-height:34px;font-size:12.5px;" />
      </div>
    </div>
  `;

  pop.querySelectorAll("[data-range-days]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.visibleDaysCount = Number(btn.getAttribute("data-range-days"));
      closeAllPopovers();
      setActiveView("calendar");
    });
  });

  pop.querySelectorAll("[data-range-start-day]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.viewWeekOffset = 0;
      state.scrubberStartDay = Number(btn.getAttribute("data-range-start-day"));
      closeAllPopovers();
      setActiveView("calendar");
    });
  });

  pop.querySelector("#inpRangeWeekStart")?.addEventListener("change", async (e) => {
    if (!state.developerMode) return;
    const val = e.target.value;
    if (!val) return;
    state.commitments.planning_week_start = `${val}T00:00:00+07:00`;
    state.commitments.now = state.isDevSample
      ? `${val}T08:00:00+07:00`
      : formatLocalIsoWithOffset(new Date());
    state.scrubberStartDay = 0;
    closeAllPopovers();
    invalidateSolverCaches();
    await solveActiveSolver(true);
    await persistWorkspace(true);
    setActiveView("calendar");
  });
}

function renderSolverRibbon() {
  const bar = document.getElementById("solverSwitcherBar");
  if (!bar) return;
  const activeMeta = state.solvers.find((s) => s.key === state.activeSolver) || {
    key: state.activeSolver,
    label: state.activeSolver,
    full_name: "",
  };
  const activeCached = state.schedulesBySolver[state.activeSolver];
  const activeVb = getVerdictBadge(activeCached?.evaluation?.verdict);
  const activeMs = activeCached ? `${Number(activeCached.execution_time_ms || 0).toFixed(0)}ms` : "";

  const optionsHtml = state.solvers
    .map((s) => {
      const isSelected = s.key === state.activeSolver;
      const cached = state.schedulesBySolver[s.key];
      const evalRep = cached?.evaluation;
      const vb = getVerdictBadge(evalRep?.verdict);
      const msText = cached ? `${Number(cached.execution_time_ms || 0).toFixed(0)}ms` : "";
      return `
        <button type="button" class="solver-option ${isSelected ? "active" : ""}" data-solver-key="${esc(s.key)}">
          <div style="display:flex;align-items:center;gap:9px;min-width:0;">
            <span class="status-dot ${vb.dot}"></span>
            <div style="min-width:0;">
              <div style="font-weight:600;font-size:13px;color:var(--p-ink);">${esc(s.label)}</div>
              <div style="font-size:11.5px;color:var(--p-muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:220px;">${esc(s.full_name)}</div>
            </div>
          </div>
          <div style="display:inline-flex;align-items:center;gap:6px;flex-shrink:0;">
            ${evalRep ? `<span class="badge ${vb.cls}">${vb.short}</span>` : ""}
            ${msText ? `<span class="mono" style="font-size:11.5px;color:var(--p-muted);">${msText}</span>` : ""}
          </div>
        </button>`;
    })
    .join("");

  bar.innerHTML = `
    <button type="button" class="solver-select-trigger" id="btnToggleSolverMenu" aria-expanded="false" aria-controls="solverDropdownMenu" title="Chuyển đổi thuật toán trên cùng dữ liệu đầu vào">
      <span class="status-dot ${activeVb.dot}"></span>
      <span style="color:var(--p-muted);font-weight:500;">Thuật toán:</span>
      <span>${esc(activeMeta.label)}</span>
      ${activeMs ? `<span class="mono" style="font-size:11.5px;color:var(--p-muted);font-weight:500;">${activeMs}</span>` : ""}
      <svg class="icon" viewBox="0 0 24 24" style="width:14px;height:14px;color:var(--p-muted);"><path d="m6 9 6 6 6-6"/></svg>
    </button>
    <div class="popover-menu solver-dropdown-menu" id="solverDropdownMenu" role="listbox" aria-label="Danh sách thuật toán">
      <div class="popover-section-title" style="padding:4px 8px 2px;">Chọn thuật toán (cùng input)</div>
      ${optionsHtml}
    </div>
  `;

  const trigger = bar.querySelector("#btnToggleSolverMenu");
  const menu = bar.querySelector("#solverDropdownMenu");
  trigger?.addEventListener("click", (e) => {
    e.stopPropagation();
    const willOpen = !menu.classList.contains("open");
    closeAllPopovers();
    if (willOpen) {
      menu.classList.add("open");
      trigger.setAttribute("aria-expanded", "true");
    }
  });

  bar.querySelectorAll("[data-solver-key]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      closeAllPopovers();
      state.activeSolver = btn.getAttribute("data-solver-key");
      await solveActiveSolver(false);
    });
  });
}

function renderTelemetryStrip() {
  const el = document.getElementById("telemetryMetrics");
  const actionsEl = document.getElementById("telemetryActions");
  const devDot = document.getElementById("devToggleDot");
  if (!el || !actionsEl) return;
  const sched = state.currentSchedule;
  const rep = state.currentEvaluation;

  if (!sched) {
    el.innerHTML = `<span class="badge badge-neutral">Chưa có lịch</span>`;
    actionsEl.innerHTML = "";
    return;
  }

  const vb = getVerdictBadge(rep?.verdict);
  if (devDot) devDot.className = `status-dot ${vb.dot}`;

  const p1 = rep?.p1_value_timeliness?.deadline_value_rate_pct ?? sched.metrics?.deadline_satisfaction_pct ?? 100;
  const shk25 = rep?.p4_robustness_stability?.shock_results?.[0]?.survived_priority_pct;
  const g1 = rep?.gates?.g1_total_violations ?? sched.metrics?.hard_violations ?? 0;
  const rho = rep?.gates?.rho_deadline;
  const ms = Number(sched.execution_time_ms || 0).toFixed(1);
  const topCrit = rep?.d1_icee_critiques?.[0];
  const cachedTag = state.benchmarkData ? `<span class="badge badge-info">Cache 0ms</span>` : "";

  el.innerHTML = `
    <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap;margin-bottom:8px;">
      <span class="badge ${vb.cls}" title="${esc(vb.label)}">${esc(vb.label)}</span>
      ${cachedTag}
    </div>
    <div class="dev-metric-grid">
      <div class="dev-stat"><span>Vi phạm cứng (G1)</span><strong class="mono">${g1}</strong></div>
      <div class="dev-stat"><span>Kịp hạn (P1.1)</span><strong class="mono">${Number(p1).toFixed(1)}%</strong></div>
      <div class="dev-stat"><span>Chịu sốc +25%</span><strong class="mono">${shk25 !== undefined ? `${Number(shk25).toFixed(1)}%` : "—"}</strong></div>
      <div class="dev-stat"><span>Mật độ ρ · Tốc độ</span><strong class="mono">${rho !== undefined ? `${(rho * 100).toFixed(0)}%` : "—"} · ${ms}ms</strong></div>
    </div>
  `;

  actionsEl.innerHTML = topCrit
    ? `<button type="button" class="settings-action" id="btnViewTopIcee" title="${esc(topCrit.rationale_vi)}">
        <div style="min-width:0;">
          <div style="font-size:11px;font-weight:700;color:var(--st-warn);text-transform:uppercase;">Top cảnh báo ICEE</div>
          <div style="font-size:12px;color:var(--p-ink);margin-top:2px;">${esc(topCrit.summary_vi)}</div>
        </div>
        <svg class="icon" viewBox="0 0 24 24"><path d="m9 18 6-6-6-6"/></svg>
      </button>`
    : `<div style="font-size:12px;color:var(--st-ok);font-weight:600;padding:4px 2px;">Đạt chuẩn sạch — không có cảnh báo ICEE.</div>`;

  actionsEl.querySelector("#btnViewTopIcee")?.addEventListener("click", () => {
    if (!state.benchmarkData) {
      runBenchmarkAll(true);
    } else {
      state.expandedIceeSolvers[state.activeSolver] = true;
      setActiveView("benchmark");
    }
  });
}

// ============================================================================
// TESTING_SYSTEM v2.1 4-PILLAR HEALTH PANEL
// ============================================================================

function renderHealthV21Panels(rep = state.currentEvaluation) {
  const badge = document.getElementById("stHealthVerdictBadge");
  const rhoEl = document.getElementById("stHealthRhoBadge");
  const sumEl = document.getElementById("stHealthSummaryText");
  const iceeSum = document.getElementById("stHealthIceeSummary");
  const grid = document.getElementById("labHealthVectorGrid");
  const iceeList = document.getElementById("labHealthIceeList");
  if (!badge || !grid) return;

  if (!rep) {
    badge.textContent = "Chưa chấm";
    badge.className = "badge badge-neutral mono";
    if (rhoEl) rhoEl.textContent = "";
    if (sumEl) sumEl.textContent = "Đang chờ chấm điểm lịch hiện tại...";
    if (iceeSum) iceeSum.textContent = "Cảnh báo ICEE";
    grid.innerHTML = "";
    if (iceeList) iceeList.innerHTML = "";
    return;
  }

  const vb = getVerdictBadge(rep.verdict);
  badge.textContent = rep.verdict_label_vi || vb.label;
  badge.className = `badge ${vb.cls} mono`;
  const rho = rep.gates?.rho_deadline;
  if (rhoEl) rhoEl.textContent = rho !== undefined ? `ρ_deadline = ${(rho * 100).toFixed(0)}%` : "";
  if (sumEl) {
    sumEl.textContent =
      rep.verdict_reasons_vi?.[0] ||
      (rep.verdict === "HIGH_PRODUCTIVITY" ? "Đạt chuẩn năng suất & nhịp sinh học." : "Xem gợi ý ICEE để tối ưu lịch.");
  }

  const p2 = rep.p2_cognitive_biology || {};
  const p3 = rep.p3_sustainable_pacing || {};
  const p4 = rep.p4_robustness_stability || {};
  const shock50 = p4.shock_results?.find((s) => Number(s.shock_pct) === 50)?.survived_priority_pct;
  const p3MaxDay = p3.max_daily_total_min ?? (Array.isArray(p3.daily_load_minutes) ? Math.max(0, ...p3.daily_load_minutes) : undefined);
  const fmtPct = (v) => (v != null ? `${Number(v).toFixed(1)}%` : "—");
  grid.innerHTML = `
    <div class="dev-stat"><span>P2 Việc nặng đúng giờ vàng</span><strong class="mono">${fmtPct(p2.achievable_heavy_peak_match_pct ?? p2.heavy_peak_match_pct)}</strong></div>
    <div class="dev-stat"><span>P2 Lệch nhịp ngủ (SJL)</span><strong class="mono">${p2.sjl_minutes != null ? `${Number(p2.sjl_minutes).toFixed(0)}p` : "—"}</strong></div>
    <div class="dev-stat"><span>P3 Tải ngày cao nhất</span><strong class="mono">${p3MaxDay != null ? `${p3MaxDay}p` : "—"}</strong></div>
    <div class="dev-stat"><span>P4 Chịu sốc +50%</span><strong class="mono">${fmtPct(shock50)}</strong></div>
  `;

  const crits = rep.d1_icee_critiques || [];
  if (iceeSum) iceeSum.textContent = `Cảnh báo ICEE (${crits.length})`;
  if (iceeList) {
    iceeList.innerHTML = crits.length
      ? crits
        .slice(0, 5)
        .map(
          (c) =>
            `<li title="${esc(c.rationale_vi || "")}"><span class="mono">${esc(c.pillar || c.severity || "")}</span> · ${esc(
              c.summary_vi || ""
            )}${c.suggested_action_vi ? `<div class="health-icee-action">→ ${esc(c.suggested_action_vi)}</div>` : ""}</li>`
        )
        .join("")
      : `<li>Không có cảnh báo ICEE.</li>`;
  }
}

// ============================================================================
// P3.3 FOCUS TIMER (Pomodoro → M7) · EWMA α CALIBRATION · BLOCK REMINDERS
// ============================================================================

const focusTimerState = {
  targetSec: 25 * 60,
  remainingSec: 25 * 60,
  elapsedSec: 0,
  intervalId: null,
  running: false,
  notifyEnabled: false,
  notifyIntervalId: null,
  notifiedBlockKeys: new Set(),
};

function _formatMmSs(totalSec) {
  const safe = Math.max(0, Math.floor(totalSec));
  return `${String(Math.floor(safe / 60)).padStart(2, "0")}:${String(safe % 60).padStart(2, "0")}`;
}

function _renderFocusTimerUI() {
  const disp = document.getElementById("stFocusTimerDisplay");
  const st = document.getElementById("stFocusTimerStatus");
  if (disp) disp.textContent = _formatMmSs(focusTimerState.remainingSec);
  if (st) {
    const elapsedMin = Math.round(focusTimerState.elapsedSec / 60);
    st.textContent = focusTimerState.running
      ? `Đang tập trung… (~${elapsedMin}p)`
      : focusTimerState.elapsedSec > 0
        ? `Đã tạm dừng · ${elapsedMin}p`
        : "Sẵn sàng";
  }
  const startBtn = document.getElementById("btnFocusStart");
  if (startBtn) startBtn.disabled = focusTimerState.running;
}

function changeFocusTimerPreset() {
  const sel = document.getElementById("stFocusPresetSelect");
  const mins = Math.max(5, parseInt(sel ? sel.value : "25", 10) || 25);
  pauseFocusTimer();
  focusTimerState.targetSec = mins * 60;
  focusTimerState.remainingSec = mins * 60;
  focusTimerState.elapsedSec = 0;
  _renderFocusTimerUI();
}

function startFocusTimer() {
  if (focusTimerState.running) return;
  focusTimerState.running = true;
  focusTimerState.intervalId = setInterval(() => {
    focusTimerState.elapsedSec += 1;
    if (focusTimerState.remainingSec > 0) focusTimerState.remainingSec -= 1;
    if (focusTimerState.remainingSec <= 0) {
      pauseFocusTimer();
      _sendDesktopNotification("SmartSchedule Focus Timer", "Hết phiên tập trung! Bấm 'Lưu M7' để ghi nhận thời lượng thực tế.");
      showToast("⏱️ Hết phiên tập trung — bấm “Lưu M7” để ghi nhận.", "ok");
      return;
    }
    _renderFocusTimerUI();
  }, 1000);
  _renderFocusTimerUI();
}

function pauseFocusTimer() {
  focusTimerState.running = false;
  if (focusTimerState.intervalId) {
    clearInterval(focusTimerState.intervalId);
    focusTimerState.intervalId = null;
  }
  _renderFocusTimerUI();
}

function resetFocusTimer() {
  pauseFocusTimer();
  focusTimerState.remainingSec = focusTimerState.targetSec;
  focusTimerState.elapsedSec = 0;
  _renderFocusTimerUI();
}

async function completeFocusTimerToM7() {
  pauseFocusTimer();
  if (focusTimerState.elapsedSec < 60) {
    showToast("Phiên tập trung chưa đủ 1 phút để ghi nhận M7.", "warn");
    return;
  }
  const measuredMin = Math.round(focusTimerState.elapsedSec / 60);
  const nowSlot = resolveNowSlot(state.commitments);
  const studyBlocks = (state.currentSchedule?.blocks || []).filter(
    (b) => !state.completedBlocks[b.block_id] && b.category !== "FIXED" && b.category !== "SLEEP"
  );
  const activeBlock =
    studyBlocks.find((b) => b.start_slot <= nowSlot && nowSlot < b.end_slot) ||
    studyBlocks.find((b) => b.end_slot > nowSlot) ||
    null;
  const estimatedMin = activeBlock?.duration_min || Math.round(focusTimerState.targetSec / 60);

  try {
    focusTimerState.elapsedSec = 0;
    focusTimerState.remainingSec = focusTimerState.targetSec;
    if (activeBlock) {
      await _completeBlockAndFreeSchedule(activeBlock, measuredMin, { closeInspector: false });
    } else {
      const res = await api.completeTask({
        task_id: "FOCUS-SESSION",
        category: "STUDY",
        workspace_id: state.workspaceId,
        estimated_duration_min: estimatedMin,
        actual_duration_min: measuredMin,
        completed: true,
      });
      await refreshCalibrationAdvisory();
      renderAll();
      showToast(
        `✔️ Đã lưu thời gian tập trung ${measuredMin}p / ${estimatedMin}p${state.developerMode ? ` (tỷ lệ ${res.overrun_ratio}x)` : ""}.`,
        "ok"
      );
    }
  } catch (err) {
    showToast(`Lỗi lưu thời gian từ Focus Timer: ${err.message}`, "danger");
  }
}

function renderCalibrationAdvisory() {
  const metricsEl = document.getElementById("stCalibrationMetrics");
  const noteEl = document.getElementById("stCalibrationNote");
  const applyBtn = document.getElementById("btnApplyCalibrationAlpha");
  const cal = state.calibration?.calibration;
  if (!metricsEl) return;
  if (!cal) {
    metricsEl.textContent = `Mẫu M7: ${state.calibration?.sample_count ?? 0}/5`;
    if (applyBtn) applyBtn.disabled = true;
    return;
  }
  const ratioTxt = cal.mean_ratio != null ? ` · TB thực/ước = ${cal.mean_ratio}x` : "";
  metricsEl.textContent = `Mẫu M7: ${cal.sample_count}/${cal.min_samples_required}${ratioTxt} · Đề xuất α ${Number(
    cal.recommended_alpha_light
  ).toFixed(2)} / ${Number(cal.recommended_alpha_heavy).toFixed(2)}`;
  if (noteEl && cal.advisory_note) noteEl.textContent = cal.advisory_note;
  if (applyBtn) applyBtn.disabled = !cal.ready_to_apply;
}

/** GET /api/tasks/calibration (EWMA λ=0.25, ≥5 samples) — shared by Dev Mode & Profile tab. */
async function refreshCalibrationAdvisory() {
  state.calibration = await api.getCalibration(state.workspaceId).catch(() => state.calibration);
  renderCalibrationAdvisory();
}

async function applyRecommendedCalibrationAlpha() {
  const cal = state.calibration?.calibration;
  if (!cal?.ready_to_apply || !state.commitments) return;
  const recLight = Number(cal.recommended_alpha_light);
  const recHeavy = Number(cal.recommended_alpha_heavy);
  if (!Number.isFinite(recLight) || !Number.isFinite(recHeavy) || recLight < 1.0 || recHeavy < 1.0) return;
  pushUndoSnapshot(state, "áp dụng hệ số đệm M7");
  state.commitments.buffer_mode = "COGNITIVE_LOAD";
  state.commitments.alpha_light = recLight;
  state.commitments.alpha_heavy = recHeavy;
  state.commitments.estimate_habit = recHeavy <= 1.05 ? "RARELY" : recHeavy < 1.35 ? "SOMETIMES" : "OFTEN";
  invalidateSolverCaches();
  await solveActiveSolver(true);
  await persistWorkspace(true);
  showToast(`✨ Đã áp dụng α_light=${cal.recommended_alpha_light}, α_heavy=${cal.recommended_alpha_heavy}.`, "ok");
}

function _sendDesktopNotification(title, body) {
  if (typeof Notification === "undefined" || Notification.permission !== "granted") return;
  try {
    new Notification(title, { body });
  } catch {
    // Restricted notification environments
  }
}

function _checkUpcomingBlockReminders() {
  if (!focusTimerState.notifyEnabled) return;
  const nowMs = Date.now();
  for (const blk of state.currentSchedule?.blocks || []) {
    if (state.completedBlocks[blk.block_id] || !blk.start_iso) continue;
    const startMs = Date.parse(blk.start_iso);
    if (Number.isNaN(startMs)) continue;
    const diffMin = Math.round((startMs - nowMs) / 60000);
    const key = `${blk.block_id}@${blk.start_iso}`;
    if (diffMin >= 1 && diffMin <= 10 && !focusTimerState.notifiedBlockKeys.has(key)) {
      focusTimerState.notifiedBlockKeys.add(key);
      _sendDesktopNotification(`Sắp tới phiên học (${diffMin} phút nữa)`, `${blk.title || blk.task_id} (${blk.start_time} – ${blk.end_time})`);
    }
  }
}

async function toggleScheduleNotifications() {
  const btn = document.getElementById("btnStNotifyToggle");
  if (focusTimerState.notifyEnabled) {
    focusTimerState.notifyEnabled = false;
    clearInterval(focusTimerState.notifyIntervalId);
    focusTimerState.notifyIntervalId = null;
    if (btn) btn.textContent = "🔔 Nhắc giờ: Tắt";
    return;
  }
  if (typeof Notification === "undefined") {
    showToast("Trình duyệt này không hỗ trợ thông báo.", "warn");
    return;
  }
  if (Notification.permission === "default") {
    try {
      await Notification.requestPermission();
    } catch {
      // ignore
    }
  }
  if (Notification.permission !== "granted") {
    showToast("Chưa được cấp quyền thông báo — hãy cho phép trong trình duyệt.", "warn");
    return;
  }
  focusTimerState.notifyEnabled = true;
  if (btn) btn.textContent = "🔔 Nhắc giờ: Bật";
  _checkUpcomingBlockReminders();
  focusTimerState.notifyIntervalId = setInterval(_checkUpcomingBlockReminders, 60000);
}

function setBusyState(busy) {
  document.body.style.cursor = busy ? "progress" : "";
}

// ============================================================================
// MODALS & STATIC EVENT LISTENERS
// ============================================================================

function openModal(id) {
  closeAllPopovers();
  document.getElementById(id)?.classList.add("open");
}

function closeModal(id) {
  document.getElementById(id)?.classList.remove("open");
}

function closeAllPopovers() {
  document.querySelectorAll(".popover-menu.open").forEach((p) => p.classList.remove("open"));
  document.getElementById("btnToggleSuites")?.setAttribute("aria-expanded", "false");
  document.getElementById("btnToggleSettings")?.setAttribute("aria-expanded", "false");
  document.getElementById("btnToggleTheme")?.setAttribute("aria-expanded", "false");
  document.getElementById("btnToggleCalendarRange")?.setAttribute("aria-expanded", "false");
  document.getElementById("btnToggleSolverMenu")?.setAttribute("aria-expanded", "false");
}

function openInputModal(tab = null) {
  if (tab) state.inputTab = tab;
  const modal = document.getElementById("inputModal");
  const hint = modal.querySelector("#inputModalLoadHint");
  const rho = state.currentEvaluation?.gates?.rho_deadline;
  hint.textContent =
    rho !== undefined
      ? `Mật độ tải hạn chót hiện tại: ρ = ${(rho * 100).toFixed(0)}% ${rho > 1 ? "(Quá tải)" : "(Ổn định)"}`
      : `${state.tasks.length} việc · ${(state.commitments.fixed_events || []).length} lịch cố định`;

  renderInputModal(modal, {
    onDataMutated: async (msg) => {
      const prevBlocks = state.currentSchedule?.blocks || [];
      await solveActiveSolver(true);
      const nextBlocks = state.currentSchedule?.blocks || [];
      const diff = computeScheduleDiff(prevBlocks, nextBlocks);
      if (diff.added.length > 0) {
        ensureCalendarShowsBlocks(nextBlocks.filter((b) => diff.added.includes(b.block_id)));
        renderAll();
      }
      await persistWorkspace(true);
      if (state.activeView === "weights") fetchSolverWeights(false);
      showToast(msg, "ok");
    },
    onToast: (msg, tone) => showToast(msg, tone),
  });
  openModal("inputModal");
}

function openQuickAddTaskModal() {
  const modal = document.getElementById("quickAddTaskModal");
  if (!modal) return;
  renderQuickAddTaskModal(modal, {
    onAddTask: (newTask) => handleQuickAddTask(newTask),
    onAddTasks: (taskList) => handleQuickAddTasksBatch(taskList),
    onCommitAttachmentSubtasks: (pl) => handleCommitAttachmentSubtasks(pl),
    onMutateCommitments: (fn, label, msg) => handleMutateCommitments(fn, label, msg),
    onOpenCommitmentsEditor: () => {
      closeModal("quickAddTaskModal");
      state.editingFixedEventId = null;
      openInputModal("commitments");
    },
    onOpenHabitsEditor: () => {
      closeModal("quickAddTaskModal");
      state.editingHabitId = null;
      openInputModal("profile");
    },
    onToast: (msg, tone) => showToast(msg, tone),
  });
  openModal("quickAddTaskModal");
  window.requestAnimationFrame(() => {
    modal.querySelector("#inpQuickTaskTitle")?.focus();
  });
}

function openQuickEditTaskModal(taskId) {
  const modal = document.getElementById("quickAddTaskModal");
  const tid = String(taskId || "");
  if (!modal || !tid) return;

  const task = (state.tasks || []).find((t) => String(t?.task_id || "") === tid);
  if (task) {
    closeModal("blockModal");
    renderQuickAddTaskModal(
      modal,
      {
        onSaveTask: (updatedTask) => handleQuickEditTask(updatedTask),
        onCommitAttachmentSubtasks: (opts) => handleCommitAttachmentSubtasks(opts),
        onToast: (msg, tone) => showToast(msg, tone),
      },
      { editingTask: task }
    );
    openModal("quickAddTaskModal");
    window.requestAnimationFrame(() => {
      modal.querySelector("#inpQuickTaskTitle")?.focus();
    });
    return;
  }

  const habit = findHabitForTaskId(tid);
  if (habit) {
    closeModal("blockModal");
    state.editingHabitId = habit.habit_id;
    openInputModal("profile");
    return;
  }

  const unplacedItem = findUnplacedEntryById(tid);
  if (unplacedItem) {
    closeModal("blockModal");
    if (unplacedItem.kind === "FIXED_EVENT" || tid.startsWith("DEFERRED_FE_")) {
      renderQuickAddTaskModal(
        modal,
        {
          onSaveDeferredFixedEvent: (newEv, deferredId) => handleSaveDeferredFixedEvent(newEv, deferredId),
          onToast: (msg, tone) => showToast(msg, tone),
        },
        {
          prefillFixedEvent: {
            ...unplacedItem,
            deferredId: String(unplacedItem.task_id || tid),
            conflictReason: unplacedItem.reason || "",
          },
        }
      );
      openModal("quickAddTaskModal");
      window.requestAnimationFrame(() => {
        modal.querySelector("#inpQuickFixedTitle")?.focus();
      });
      return;
    }

    const durVal = Math.max(15, Number(unplacedItem.duration_min || 60));
    const dlDay = unplacedItem.deadline_day || unplacedItem.day_of_week || null;
    const dlTime = unplacedItem.deadline_time || (dlDay ? "23:59" : null);
    let dueIso = unplacedItem.due || null;
    if (!dueIso && dlDay && typeof dlDay === "string") {
      const wsDate = parseWeekStartDate(state.commitments?.planning_week_start);
      const isNext = dlDay.toLowerCase().startsWith("next ");
      const dayClean = dlDay.replace(/^next\s+/i, "").trim();
      const dIdx = WEEKDAYS_EN.findIndex((w) => w.toLowerCase() === dayClean.toLowerCase());
      if (dIdx >= 0) {
        const ymd = fmtISODate(addDays(wsDate, dIdx + (isNext ? 7 : 0)));
        dueIso = `${ymd}T${dlTime || "23:59"}:00+07:00`;
      }
    }
    const deferredDraft = {
      _isDeferredDraft: true,
      _deferredId: String(unplacedItem.task_id || tid),
      _conflictReason: unplacedItem.reason || "",
      task_id: String(unplacedItem.task_id || tid),
      title: String(unplacedItem.title || tid),
      duration_min: durVal,
      category: unplacedItem.category || "ASSIGNMENT",
      priority: Number(unplacedItem.priority || 3),
      cognitive_load: Number(unplacedItem.cognitive_load || 2),
      preferred_window: unplacedItem.preferred_window || "ANYTIME",
      deadline_day: typeof dlDay === "string" ? dlDay : null,
      deadline_time: dlTime,
      due: dueIso,
      is_splittable: durVal >= 90,
      min_chunk_min: durVal >= 90 ? 45 : durVal,
      max_chunk_min: durVal >= 90 ? 90 : durVal,
      attachments: [],
    };
    renderQuickAddTaskModal(
      modal,
      {
        onSaveTask: (updatedTask) => handleQuickEditTask(updatedTask),
        onCommitAttachmentSubtasks: (opts) => handleCommitAttachmentSubtasks(opts),
        onToast: (msg, tone) => showToast(msg, tone),
      },
      { editingTask: deferredDraft }
    );
    openModal("quickAddTaskModal");
    window.requestAnimationFrame(() => {
      modal.querySelector("#inpQuickTaskTitle")?.focus();
    });
    return;
  }

  showToast("Không tìm thấy công việc để sửa.", "warn");
}

async function handleSaveDeferredFixedEvent(newEv, deferredId) {
  if (!newEv) return;
  pushUndoSnapshot(state, `lưu lịch cố định "${newEv.title}"`);
  const prevBlocks = state.currentSchedule?.blocks || [];
  const nextFixed = [...(state.commitments?.fixed_events || []), newEv];
  state.commitments = {
    ...(state.commitments || {}),
    fixed_events: nextFixed,
  };
  removeDeferredUnplacedItem(deferredId);
  closeModal("quickAddTaskModal");
  invalidateSolverCaches();
  syncUserProfileSettingsInputs();

  if (state.activeView === "chat") {
    setActiveView("calendar", false);
  }
  await solveActiveSolver(true);

  const nextBlocks = state.currentSchedule?.blocks || [];
  const diff = computeScheduleDiff(prevBlocks, nextBlocks);
  state.lastScheduleDiff = {
    ...diff,
    finalizedAt: Date.now(),
    finalizedMessage: `✅ Đã lưu lịch cố định "${newEv.title}" vào lịch!`,
  };
  await persistWorkspace(true);
  renderAll();
  showToast(`✅ Đã lưu lịch cố định "${newEv.title}" vào lịch!`, "ok", { onUndo: handleUndo });
}

async function handleQuickEditTask(updatedTask) {
  if (!updatedTask) return;
  const idx = (state.tasks || []).findIndex((t) => String(t?.task_id || "") === String(updatedTask.task_id || ""));
  const isDeferredDraft = Boolean(updatedTask._isDeferredDraft) || (idx < 0 && Boolean(updatedTask._deferredId));
  if (idx < 0 && !isDeferredDraft) return;

  pushUndoSnapshot(
    state,
    isDeferredDraft ? `sửa & xếp việc "${updatedTask.title}"` : `sửa việc "${updatedTask.title}"`
  );
  const prevBlocks = state.currentSchedule?.blocks || [];
  let savedTask = updatedTask;
  if (isDeferredDraft) {
    const deferredId = updatedTask._deferredId || updatedTask.task_id;
    const { _isDeferredDraft, _deferredId, _conflictReason, ...cleanTask } = updatedTask;
    savedTask = {
      ...cleanTask,
      task_id: `T${Date.now().toString().slice(-5)}`,
    };
    state.tasks = [...(state.tasks || []), savedTask];
    removeDeferredUnplacedItem(deferredId);
  } else {
    state.tasks[idx] = savedTask;
  }

  state.lastMutatedTaskId = savedTask.task_id;
  closeModal("quickAddTaskModal");
  invalidateSolverCaches();

  if (state.activeView === "chat") {
    setActiveView("calendar", false);
  }
  await solveActiveSolver(true);

  const nextBlocks = state.currentSchedule?.blocks || [];
  const diff = computeScheduleDiff(prevBlocks, nextBlocks);
  state.lastScheduleDiff = {
    ...diff,
    finalizedAt: Date.now(),
    finalizedMessage: `✅ Đã cập nhật "${savedTask.title}" vào lịch!`,
  };
  ensureCalendarShowsBlocks(nextBlocks.filter((b) => b.task_id === savedTask.task_id));
  await persistWorkspace(true);
  renderAll();

  const isUnplaced = (state.currentSchedule?.unplaced_tasks || []).some(
    (u) => String(u.task_id || "") === String(savedTask.task_id)
  );
  if (isUnplaced) {
    showToast(
      `⚠️ Đã cập nhật "${savedTask.title}", nhưng khung giờ trước hạn hiện đang kín. Hãy xem gợi ý gỡ kẹt trên lịch.`,
      "warn",
      { onUndo: handleUndo }
    );
  } else {
    showToast(`✅ Đã cập nhật "${savedTask.title}" (${savedTask.duration_min}p) vào lịch!`, "ok", {
      onUndo: handleUndo,
    });
  }
}

async function handleCommitAttachmentSubtasks({
  msgId = null,
  subtasks = [],
  doc_title = "",
  deadline_date = null,
  deadline_time = "23:59",
  suggested_priority = 4,
  source = "chat",
} = {}) {
  if (!Array.isArray(subtasks) || subtasks.length === 0) return;
  const prevBlocks = state.currentSchedule?.blocks || [];
  pushUndoSnapshot(state, `xếp ${subtasks.length} bước từ tệp đính kèm`);

  try {
    const res = await api.commitAttachmentSubtasks({
      subtasks,
      doc_title,
      deadline_date,
      deadline_time,
      suggested_priority,
      commitments: state.commitments,
      tasks: state.tasks,
      pinned_blocks: state.pinnedBlocks,
      algorithm: state.activeSolver || "SCORED_GREEDY",
      workspace_id: state.workspaceId,
      auto_save: true,
    });

    if (res.updated_commitments) state.commitments = res.updated_commitments;
    if (Array.isArray(res.updated_tasks)) state.tasks = res.updated_tasks;
    if (Array.isArray(res.updated_pinned_blocks)) state.pinnedBlocks = res.updated_pinned_blocks;

    const totalAdded = Number(res.added_count || subtasks.length);
    const unplacedCreated = Number(res.unplaced_created_count || 0);
    const placedCreated = res.placed_count !== undefined ? Number(res.placed_count) : (totalAdded - unplacedCreated);

    if (msgId) {
      const targetMsg = findChatMessageById(msgId);
      if (targetMsg?.attachmentPlan) {
        targetMsg.attachmentPlan.committed = true;
        targetMsg.attachmentPlan.committedCount = totalAdded;
        targetMsg.attachmentPlan.placedCount = placedCreated;
        targetMsg.attachmentPlan.unplacedCount = unplacedCreated;
      }
    }

    if (res.schedule) {
      mergeDeferredIntoSchedule(res.schedule);
      const nextBlocks = res.schedule.blocks || [];
      const diff = computeScheduleDiff(prevBlocks, nextBlocks);
      const evalReport = await evaluateCurrentScheduleV21(res.schedule, state.activeSolver);
      res.schedule.evaluation = evalReport;
      invalidateSolverCaches();
      state.schedulesBySolver[state.activeSolver] = res.schedule;
      state.currentSchedule = res.schedule;
      state.currentEvaluation = evalReport;
      state.lastScheduleDiff = {
        ...diff,
        finalizedAt: Date.now(),
        finalizedMessage: unplacedCreated > 0
          ? `⚠️ Đã xếp ${placedCreated}/${totalAdded} bước từ tệp (${unplacedCreated} bước vượt quỹ giờ trống).`
          : `✅ Đã tách và xếp ${totalAdded} bước từ tệp vào lịch!`,
      };
      ensureCalendarShowsBlocks(nextBlocks.filter((b) => diff.added.includes(b.block_id)));
    }

    if (source === "quick_add") {
      closeModal("quickAddTaskModal");
    }
    await persistWorkspace(true);
    renderAll();
    if (unplacedCreated > 0) {
      showToast(
        `⚠️ Đã xếp ${placedCreated}/${totalAdded} bước; còn ${unplacedCreated} bước không đủ chỗ trước hạn chót (xem Lịch Tuần / Chưa xếp được).`,
        "warn",
        { onUndo: handleUndo }
      );
    } else {
      showToast(`✨ Đã xếp ${totalAdded} bước từ tài liệu vào lịch!`, "ok", {
        onUndo: handleUndo,
      });
    }
  } catch (err) {
    showToast(`Lỗi xếp các bước từ tệp: ${err.message}`, "danger");
  }
}

async function _commitQuickAddedTasks(taskList, undoLabel) {
  const validTasks = (Array.isArray(taskList) ? taskList : []).filter(Boolean);
  if (!validTasks.length) return;
  pushUndoSnapshot(state, undoLabel);
  const prevBlocks = state.currentSchedule?.blocks || [];
  state.tasks.push(...validTasks);
  state.lastMutatedTaskId = validTasks[validTasks.length - 1].task_id;
  closeModal("quickAddTaskModal");
  invalidateSolverCaches();

  if (state.activeView === "chat") {
    setActiveView("calendar", false);
  }
  await solveActiveSolver(true);

  const nextBlocks = state.currentSchedule?.blocks || [];
  const diff = computeScheduleDiff(prevBlocks, nextBlocks);
  const leadTitle = validTasks.length > 1 ? `${validTasks.length} buổi` : `"${validTasks[0].title}"`;
  state.lastScheduleDiff = {
    ...diff,
    finalizedAt: Date.now(),
    finalizedMessage: `✅ Đã thêm ${leadTitle} vào lịch!`,
  };
  const addedIds = new Set(validTasks.map((t) => t.task_id));
  ensureCalendarShowsBlocks(nextBlocks.filter((b) => addedIds.has(b.task_id)));
  await persistWorkspace(true);
  renderAll();

  const unplacedAdded = (state.currentSchedule?.unplaced_tasks || []).filter((u) => addedIds.has(u.task_id));
  if (unplacedAdded.length) {
    showToast(
      `⚠️ Đã thêm ${leadTitle}, nhưng khung giờ trước hạn hiện đang kín. Hãy xem gợi ý gỡ kẹt trên lịch.`,
      "warn",
      { onUndo: handleUndo }
    );
  } else if (validTasks.length > 1) {
    const totalP = validTasks.reduce((acc, t) => acc + Number(t.duration_min || 0), 0);
    showToast(`✅ Đã tách thành ${validTasks.length} buổi (${totalP}p) và xếp vào lịch!`, "ok", {
      onUndo: handleUndo,
    });
  } else {
    showToast(`✅ Đã thêm "${validTasks[0].title}" (${validTasks[0].duration_min}p) vào lịch!`, "ok", {
      onUndo: handleUndo,
    });
  }
}

async function handleQuickAddTask(newTask) {
  if (!newTask) return;
  await _commitQuickAddedTasks([newTask], `thêm việc "${newTask.title}"`);
}

async function handleQuickAddTasksBatch(taskList) {
  const valid = (Array.isArray(taskList) ? taskList : []).filter(Boolean);
  if (!valid.length) return;
  if (valid.length === 1) return handleQuickAddTask(valid[0]);
  await _commitQuickAddedTasks(valid, `thêm ${valid.length} buổi công việc`);
}

function openBlockModal(blockId, focusSection = null) {
  const blocks = state.currentSchedule?.blocks || [];
  const block = blocks.find((b) => b.block_id === blockId);
  if (!block) return;
  const modal = document.getElementById("blockModal");
  renderBlockInspectorModal(modal, block, focusSection, {
    onTogglePin: (bid) => handleTogglePin(bid),
    onStartLiveFocus: (blk) => ensureLiveFocusController()?.start(blk),
    onEditTask: (tid) => {
      openQuickEditTaskModal(tid);
    },
    onEditHabit: (hid) => {
      state.editingHabitId = hid;
      openInputModal("profile");
    },
    onDeleteHabit: (hid) => {
      if (!hid) return;
      handleMutateCommitments(
        () => {
          state.commitments.personal_habits = (state.commitments.personal_habits || []).filter(
            (h) => h.habit_id !== hid
          );
        },
        "xóa thói quen",
        "🗑️ Đã xóa thói quen khỏi lịch tuần."
      );
    },
    onDeleteTask: (tid) => handleDeleteTask(tid),
    onCheckinBlock: (blk, mins) => handleCheckinBlock(blk, mins),
    onOverrunBlock: (blk, extra) => handleOverrunBlock(blk, extra),
    onSetTaskDuration: (blk, targetMin) => handleSetTaskDuration(blk, targetMin),
    onFetchMoveSuggestions: (blk) => handleFetchMoveSuggestions(blk),
    onMoveBlockToSlot: (blk, target) => handleMoveBlockToSlot(blk, target),
    onClose: () => closeModal("blockModal"),
  });
  openModal("blockModal");
}

function openOnboardingModal() {
  const modal = document.getElementById("onboardingModal");
  if (!modal) return;
  renderOnboardingModal(modal, {
    onStartEmptyWeek: async (opts) => {
      try {
        const res = await api.initRealWeek({ workspace_id: state.workspaceId, ...opts });
        state.commitments = res.commitments || state.commitments;
        if (state.commitments) {
          state.commitments.horizon_days = Math.max(14, Number(state.commitments.horizon_days) || 14);
        }
        state.tasks = res.tasks || [];
        state.pinnedBlocks = res.pinned_blocks || [];
        state.completedBlocks = {};
        state.completedHistory = [];
        state.chatMessages = [];
        state.copilotMessages = [];
        state.isDevSample = false;
        state.suiteLabel = "Lịch tuần hiện tại";
        localStorage.setItem("smartschedule_onboarded", "1");
        invalidateSolverCaches();
        closeModal("onboardingModal");
        await solveActiveSolver(true);
        await persistWorkspace(true);
        showToast("🚀 Đã tạo lịch trống tuần này cho bạn!", "ok");
      } catch (err) {
        showToast(`Lỗi khởi tạo tuần mới: ${err.message}`, "danger");
      }
    },
    onStartSampleWeek: async () => {
      localStorage.setItem("smartschedule_onboarded", "1");
      closeModal("onboardingModal");
      await loadSuite("preset", "minh", 42, true);
    },
  });
  openModal("onboardingModal");
}

async function handleUndo({ silentToast = false } = {}) {
  const entry = popUndoSnapshot(state);
  if (!entry) return null;
  invalidateSolverCaches();
  state.lastScheduleDiff = { added: [], moved: [], finalizedAt: null, finalizedMessage: "" };

  if (entry.snapshot?.currentSchedule) {
    const restoredSched = entry.snapshot.currentSchedule;
    const evalReport = await evaluateCurrentScheduleV21(restoredSched, state.activeSolver);
    restoredSched.evaluation = evalReport;
    state.schedulesBySolver[state.activeSolver] = restoredSched;
    state.currentSchedule = restoredSched;
    state.currentEvaluation = evalReport;
    renderAll();
  } else {
    await solveActiveSolver(true);
  }
  await persistWorkspace(true);
  if (document.getElementById("taskTrackerModal")?.classList.contains("open")) {
    renderTaskTrackerModal(_latestSharedCallbacks || {});
  }
  if (!silentToast) {
    showToast(
      `↩ Đã hoàn tác ${entry.actionLabel}.`,
      "ok",
      canUndo() ? { onUndo: handleUndo } : undefined
    );
  }
  return entry;
}

async function handleDeleteTask(taskId) {
  const tid = String(taskId || "");
  if (!tid) return;
  const existsInTasks = (state.tasks || []).some((t) => String(t?.task_id || "") === tid);
  if (!existsInTasks) {
    const habit = findHabitForTaskId(tid);
    if (habit) {
      await handleMutateCommitments(
        () => {
          state.commitments.personal_habits = (state.commitments.personal_habits || []).filter(
            (h) => String(h?.habit_id || "") !== String(habit.habit_id || "")
          );
        },
        `xóa thói quen "${habit.name || habit.habit_id}"`,
        `🗑️ Đã xóa thói quen "${habit.name || habit.habit_id}".`
      );
      closeModal("blockModal");
      return;
    }
    const unplacedItem = findUnplacedEntryById(tid);
    if (unplacedItem) {
      pushUndoSnapshot(state, `xóa mục chưa xếp "${unplacedItem.title || tid}"`);
      removeDeferredUnplacedItem(tid);
      closeModal("blockModal");
      await persistWorkspace(true);
      renderAll();
      showToast("🗑️ Đã xóa khỏi danh sách chưa xếp được.", "ok", { onUndo: handleUndo });
      return;
    }
  }

  pushUndoSnapshot(state, "xóa công việc");
  try {
    const res = await api.deleteTask({
      workspace_id: state.workspaceId,
      commitments: state.commitments,
      tasks: state.tasks,
      pinned_blocks: state.pinnedBlocks,
      task_id: taskId,
      algorithm: state.activeSolver,
    });
    state.tasks = res.updated_tasks || state.tasks.filter((t) => t.task_id !== taskId);
    state.pinnedBlocks = res.updated_pinned_blocks || state.pinnedBlocks.filter((p) => p.task_id !== taskId);
    closeModal("blockModal");
    invalidateSolverCaches();
    await solveActiveSolver(true);
    await persistWorkspace(true);
    showToast("🗑️ Đã xóa công việc khỏi lịch.", "ok", { onUndo: handleUndo });
  } catch (err) {
    showToast(`Lỗi xóa công việc: ${err.message}`, "danger");
  }
}

async function handleDeleteFixedEvent(eventId) {
  if (!eventId) return;
  pushUndoSnapshot(state, "xóa lịch cố định");
  try {
    const res = await api.deleteFixedEvent({
      workspace_id: state.workspaceId,
      commitments: state.commitments,
      tasks: state.tasks,
      pinned_blocks: state.pinnedBlocks,
      event_id: eventId,
      algorithm: state.activeSolver,
    });
    if (res.updated_commitments) state.commitments = res.updated_commitments;
    invalidateSolverCaches();
    await solveActiveSolver(true);
    await persistWorkspace(true);
    showToast("🗑️ Đã xóa lịch cố định.", "ok", { onUndo: handleUndo });
  } catch (err) {
    showToast(`Lỗi xóa lịch cố định: ${err.message}`, "danger");
  }
}

async function handleImportIcsFile(filename, content, channel = "main") {
  if (!String(content || "").trim()) {
    showToast("Tệp .ics trống hoặc không chứa nội dung hợp lệ.", "danger");
    return;
  }
  try {
    const parsed = await api.importIcs(content, state.commitments?.planning_week_start || null);
    const fixedAdded = Array.isArray(parsed.fixed_events) ? parsed.fixed_events : [];
    const tasksAdded = Array.isArray(parsed.tasks) ? parsed.tasks : [];
    const pinnedAdded = Array.isArray(parsed.pinned_blocks) ? parsed.pinned_blocks : [];
    const merged = mergeImportedIcsItems(
      state.commitments.fixed_events,
      state.tasks,
      fixedAdded,
      tasksAdded,
      state.pinnedBlocks,
      pinnedAdded
    );
    const targetStream = channel === "copilot" ? state.copilotMessages : state.chatMessages;
    if (merged.addedFixedCount === 0 && merged.addedTaskCount === 0 && merged.addedPinnedCount === 0) {
      showToast("📅 Toàn bộ sự kiện trong tệp .ics đã có sẵn trên lịch (không thêm trùng).", "ok");
      return;
    }
    pushUndoSnapshot(state, `nhập lịch ${filename}`);
    state.commitments.fixed_events = merged.fixedEvents;
    state.tasks = merged.tasks;
    state.pinnedBlocks = merged.pinnedBlocks;
    const skippedTotal = merged.skippedFixedCount + merged.skippedTaskCount + merged.skippedPinnedCount;
    const skipNote = skippedTotal > 0 ? ` (bỏ qua **${skippedTotal}** mục trùng)` : "";
    const pinText = merged.addedPinnedCount > 0 ? ` và **${merged.addedPinnedCount}** phiên đã ghim` : "";
    const pinToast = merged.addedPinnedCount > 0 ? ` & ${merged.addedPinnedCount} phiên ghim` : "";
    targetStream.push({
      id: `a_${Date.now()}`,
      role: "assistant",
      text: `Đã đọc tệp **${filename}**: thêm **${merged.addedFixedCount}** lịch cố định, **${merged.addedTaskCount}** công việc/deadline${pinText} vào lịch tuần của bạn${skipNote}.`,
      postActions: [{ action: "OPEN_CALENDAR", label: "🗓️ Kiểm tra lịch trình" }],
    });
    invalidateSolverCaches();
    await solveActiveSolver(true);
    await persistWorkspace(true);
    showToast(`📅 Đã nhập ${merged.addedFixedCount} lịch cố định, ${merged.addedTaskCount} công việc${pinToast}.`, "ok", {
      onUndo: handleUndo,
    });
  } catch (err) {
    showToast(`Lỗi đọc file .ics: ${err.message}`, "danger");
  }
}

function handleClearChat(channel = "main") {
  if (channel === "copilot") {
    state.copilotMessages = [];
    state.copilotPendingDraft = null;
    state.copilotPendingAttachments = [];
  } else {
    state.chatMessages = [];
    state.pendingChatDraft = null;
    state.pendingAttachments = [];
  }
  renderAll();
  persistWorkspace(true);
  showToast("🧹 Đã làm mới đoạn hội thoại này (giữ nguyên lịch).", "ok");
}

function renderGeminiKeyStatusBadge() {
  const keyStatus = document.getElementById("txtGeminiKeyStatus");
  if (!keyStatus) return;
  const prov = state.chatBrainStatus?.provider;
  const prefProv = prov && prov !== "offline" ? prov : (localStorage.getItem("smartschedule_ai_provider") || "gemini");
  const isDeepseekProv = prefProv === "deepseek";
  const localKey = localStorage.getItem(isDeepseekProv ? "smartschedule_deepseek_key" : "smartschedule_gemini_key") || "";
  const hasEnvForProv = isDeepseekProv
    ? Boolean(state.chatBrainStatus?.has_deepseek_key)
    : Boolean(state.chatBrainStatus?.has_gemini_key ?? state.chatBrainStatus?.has_env_key);
  const keyFailed = state.chatBrainStatus?.key_valid === false;
  const active = !keyFailed && Boolean(hasEnvForProv || localKey || (state.chatBrainStatus?.llm_active && prov === prefProv));
  const mdl = state.chatBrainStatus?.model || (isDeepseekProv ? "deepseek-chat" : "gemini-flash");
  const provName = isDeepseekProv ? "DeepSeek" : prefProv === "vertex-ai" ? "Vertex AI" : "Gemini";
  if (keyFailed && state.chatBrainStatus?.error_vi) {
    keyStatus.textContent = `❌ ${state.chatBrainStatus.error_vi}`;
    keyStatus.style.color = "var(--st-danger)";
  } else if (active) {
    keyStatus.textContent = `✨ Đang bật AI ${provName} (${mdl})`;
    keyStatus.style.color = "var(--st-ok)";
  } else {
    keyStatus.textContent = "⚙️ Chế độ Offline (chưa có Key — đang dùng Regex cơ bản)";
    keyStatus.style.color = "var(--p-muted)";
  }
}

function syncSleepScheduleSettingsDom({ forceInputs = false } = {}) {
  const sleep = state.commitments?.sleep_schedule || {};
  const slStart = sleep.daily_start_time || "23:30";
  const slEnd = sleep.daily_end_time || "06:30";
  const lblSleep = document.getElementById("lblSettingHideSleep");
  if (lblSleep) lblSleep.textContent = `Ẩn khung giờ ngủ (${slStart}–${slEnd})`;
  const lblSleepHint = document.getElementById("lblSettingSleepHint");
  if (lblSleepHint) lblSleepHint.textContent = `${slStart} – ${slEnd}`;
  const inpSleepStart = document.getElementById("inpSettingSleepStart");
  const inpSleepEnd = document.getElementById("inpSettingSleepEnd");
  if (inpSleepStart && (forceInputs || document.activeElement !== inpSleepStart)) {
    inpSleepStart.value = slStart;
  }
  if (inpSleepEnd && (forceInputs || document.activeElement !== inpSleepEnd)) {
    inpSleepEnd.value = slEnd;
  }
}

function syncUserProfileSettingsInputs() {
  syncSleepScheduleSettingsDom({ forceInputs: true });
  const provSel = document.getElementById("selAiProvider");
  const keyInp = document.getElementById("inpGeminiApiKey");
  const storedProvider = localStorage.getItem("smartschedule_ai_provider");
  const activeProv =
    storedProvider === "deepseek" || storedProvider === "gemini"
      ? storedProvider
      : state.chatBrainStatus?.provider === "deepseek"
        ? "deepseek"
        : "gemini";
  if (provSel) provSel.value = activeProv;

  const localGemKey = localStorage.getItem("smartschedule_gemini_key") || "";
  const localDsKey = localStorage.getItem("smartschedule_deepseek_key") || "";
  const currentLocalKey = activeProv === "deepseek" ? localDsKey : localGemKey;
  if (keyInp) {
    keyInp.value = currentLocalKey;
    keyInp.placeholder =
      activeProv === "deepseek"
        ? "Dán DEEPSEEK_API_KEY (sk-...)..."
        : "Dán GEMINI_API_KEY miễn phí...";
  }
  renderGeminiKeyStatusBadge();
}

let _savingGeminiKey = false;

async function handleSaveGeminiKey(clear = false) {
  if (_savingGeminiKey) return;
  const provSel = document.getElementById("selAiProvider");
  const inp = document.getElementById("inpGeminiApiKey");
  const btn = document.getElementById("btnSaveGeminiKey");
  const provider = provSel?.value === "deepseek" ? "deepseek" : "gemini";
  const nextKey = clear ? "" : String(inp?.value || "").trim();
  const keyName = provider === "deepseek" ? "DEEPSEEK_API_KEY" : "GEMINI_API_KEY";
  const provLabel = provider === "deepseek" ? "DeepSeek" : "Gemini";
  if (!clear && !nextKey) {
    showToast(`Bạn hãy dán ${keyName} vào ô trước khi lưu nhé.`, "warn");
    return;
  }
  _savingGeminiKey = true;
  if (btn) btn.disabled = true;
  try {
    const storageKey = provider === "deepseek" ? "smartschedule_deepseek_key" : "smartschedule_gemini_key";
    const payload =
      provider === "deepseek"
        ? { provider: "deepseek", deepseek_api_key: nextKey }
        : { provider: "gemini", gemini_api_key: nextKey };
    const statusRes = await api.saveChatConfig(payload);
    const rejected = !clear && (statusRes?.saved === false || statusRes?.key_valid === false);
    if (clear || statusRes?.key_valid === false) {
      localStorage.removeItem(storageKey);
    } else if (nextKey && !rejected) {
      localStorage.setItem("smartschedule_ai_provider", provider);
      localStorage.setItem(storageKey, nextKey);
    }
    state.chatBrainStatus = statusRes || { llm_active: Boolean(nextKey), provider: nextKey ? provider : "offline" };
    syncUserProfileSettingsInputs();
    renderAll();
    if (rejected) {
      showToast(
        statusRes?.error_vi || `❌ Không xác thực được ${keyName} (không ghi đè cấu hình cũ).`,
        statusRes?.key_valid === false ? "danger" : "warn"
      );
    } else {
      showToast(
        nextKey
          ? `✨ Key hợp lệ! Đã bật AI ${provLabel} (${statusRes?.model || (provider === "deepseek" ? "deepseek-chat" : "flash")}).`
          : `Đã xóa ${keyName}, chuyển về chế độ Offline.`,
        "ok"
      );
    }
  } catch (err) {
    showToast(`Lỗi lưu ${provLabel} Key: ${err.message}`, "danger");
  } finally {
    _savingGeminiKey = false;
    if (btn) btn.disabled = false;
  }
}

function openDisruptionModal() {
  const modal = document.getElementById("disruptionModal");
  renderDisruptionModal(modal, {
    onRunRepair: (payload) => handleRunRepair(payload),
    onClose: () => closeModal("disruptionModal"),
  });
  openModal("disruptionModal");
}

function openOverloadModal() {
  const modal = document.getElementById("overloadModal");
  renderOverloadModal(modal, {
    onPreviewOption: (optId, code, tid) => handlePreviewOverload(optId, code, tid),
  });
  openModal("overloadModal");
}

function wireStaticListeners() {
  // Brand Logo Home Click -> Transit back to Trợ lý xếp lịch (#viewChat)
  const brandHome = document.getElementById("btnBrandHome");
  brandHome?.addEventListener("click", () => setActiveView("chat"));
  brandHome?.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      setActiveView("chat");
    }
  });

  // Left Vertical Taskbar Slider, Copilot Collapse & Developer Mode Toggle
  document.getElementById("btnWeeklyBioReview")?.addEventListener("click", () => {
    openWeeklyBioReviewModal({
      onApplyBioCommitmentsPatch: async (nextComm, msg) => {
        await handleMutateCommitments(
          () => {
            state.commitments = nextComm;
          },
          "cập nhật trọng số nhịp sinh học tuần",
          msg || "Đã cập nhật trọng số Nhịp sinh học!"
        );
      },
      onPersistAndRender: async () => {
        renderAll();
        await persistWorkspace(true);
      },
      onToast: (msg, tone) => showToast(msg, tone),
    });
  });
  document.getElementById("btnOpenManualWorkbench")?.addEventListener("click", () => {
    openManualWorkbenchModal(
      {},
      {
        onSaveManualWorkbench: (payload) => handleSaveManualWorkbench(payload),
        onToast: (msg, tone, opts) => showToast(msg, tone, opts),
      }
    );
  });
  document.getElementById("btnTopbarUndo")?.addEventListener("click", () => {
    handleUndo();
  });
  document.addEventListener("keydown", (ev) => {
    if (!(ev.ctrlKey || ev.metaKey) || ev.altKey || ev.shiftKey) return;
    if (String(ev.key || "").toLowerCase() !== "z") return;
    const tgt = ev.target;
    const tag = String(tgt?.tagName || "").toUpperCase();
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || tgt?.isContentEditable) return;
    if (document.querySelector(".modal-backdrop.open")) return;
    if (!canUndo()) return;
    ev.preventDefault();
    handleUndo();
  });
  document.getElementById("btnToggleLeftSidebar")?.addEventListener("click", () => {
    setLeftSidebarOpen(!state.leftSidebarOpen);
  });
  document.getElementById("btnExpandCopilotDrawer")?.addEventListener("click", () => {
    setCopilotCollapsed(false);
  });
  document.getElementById("chkDeveloperMode")?.addEventListener("change", (e) => {
    setDeveloperMode(e.target.checked, true);
  });

  // Focus Timer · Calibration · Reminders (Dev panel)
  document.getElementById("stFocusPresetSelect")?.addEventListener("change", changeFocusTimerPreset);
  document.getElementById("btnFocusStart")?.addEventListener("click", startFocusTimer);
  document.getElementById("btnFocusPause")?.addEventListener("click", pauseFocusTimer);
  document.getElementById("btnFocusReset")?.addEventListener("click", resetFocusTimer);
  document.getElementById("btnFocusCompleteM7")?.addEventListener("click", completeFocusTimerToM7);
  document.getElementById("btnRefreshCalibration")?.addEventListener("click", refreshCalibrationAdvisory);
  document.getElementById("btnApplyCalibrationAlpha")?.addEventListener("click", applyRecommendedCalibrationAlpha);
  document.getElementById("btnStNotifyToggle")?.addEventListener("click", toggleScheduleNotifications);

  // View tabs (sidebar + topbar)
  document.querySelectorAll("[data-view-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.getAttribute("data-view-tab");
      if (target === "benchmark" && !state.benchmarkData) {
        runBenchmarkAll(true);
      } else if (target === "weights" && !state.weightsData) {
        fetchSolverWeights(true);
      } else {
        setActiveView(target);
      }
    });
  });

  // Top bar & Settings buttons
  document.getElementById("btnOpenQuickAddTask")?.addEventListener("click", () => openQuickAddTaskModal());
  document.getElementById("btnTopWeights")?.addEventListener("click", () => {
    closeAllPopovers();
    fetchSolverWeights(true);
  });
  document.getElementById("btnTopBenchmark")?.addEventListener("click", () => {
    closeAllPopovers();
    runBenchmarkAll(true);
  });
  document.getElementById("btnTopShowcase")?.addEventListener("click", () => {
    closeAllPopovers();
    setActiveView("showcase");
  });
  document.getElementById("btnOpenDisruption")?.addEventListener("click", () => openDisruptionModal());

  // Week navigation (view-only) & 7d/14d horizon
  document.getElementById("btnWeekPrev")?.addEventListener("click", () => setViewWeek((Number(state.viewWeekOffset) || 0) - 1));
  document.getElementById("btnWeekNext")?.addEventListener("click", () => setViewWeek((Number(state.viewWeekOffset) || 0) + 1));
  document.getElementById("btnWeekToday")?.addEventListener("click", () => {
    const nowSlot = resolveNowSlot(state.commitments);
    state.viewWeekOffset = 0;
    state.scrubberStartDay = Math.max(0, slotToDayIndex(nowSlot));
    setActiveView("calendar");
  });

  const setHorizon = async (days) => {
    state.commitments.horizon_days = days;
    if (state.scrubberStartDay > days - 1) {
      state.scrubberStartDay = Math.max(0, days - 1);
    }
    invalidateSolverCaches();
    await solveActiveSolver(true);
    await persistWorkspace(true);
  };
  document.getElementById("btnHorizon7")?.addEventListener("click", () => setHorizon(7));
  document.getElementById("btnHorizon14")?.addEventListener("click", () => setHorizon(14));

  // Test Suites Popover
  document.getElementById("btnToggleSuites")?.addEventListener("click", (e) => {
    e.stopPropagation();
    const pop = document.getElementById("suitesPopover");
    const willOpen = !pop.classList.contains("open");
    closeAllPopovers();
    if (willOpen) {
      renderTestSuitePopover(pop, {
        onLoadSuite: (src, id, seed, horizon = null) => loadSuite(src, id, seed, true, horizon),
        onOpenShowcase: () => {
          closeAllPopovers();
          setActiveView("showcase");
        },
      });
      pop.classList.add("open");
      e.currentTarget.setAttribute("aria-expanded", "true");
    }
  });

  // Theme Switcher Popover
  document.getElementById("btnToggleTheme")?.addEventListener("click", (e) => {
    e.stopPropagation();
    const pop = document.getElementById("themePopover");
    const willOpen = !pop.classList.contains("open");
    closeAllPopovers();
    if (willOpen) {
      pop.classList.add("open");
      e.currentTarget.setAttribute("aria-expanded", "true");
    }
  });
  document.querySelectorAll("[data-set-theme]").forEach((btn) => {
    btn.addEventListener("click", () => {
      applyTheme(btn.getAttribute("data-set-theme"), true);
      closeAllPopovers();
    });
  });

  // Collapsible Dev Side Panel
  document.getElementById("btnToggleDevPanel")?.addEventListener("click", () => {
    setDevPanelOpen(!state.devPanelOpen);
  });
  document.getElementById("btnCloseDevPanel")?.addEventListener("click", () => {
    setDevPanelOpen(false);
  });

  // Calendar Range & Start Day Popover
  document.getElementById("btnToggleCalendarRange")?.addEventListener("click", (e) => {
    e.stopPropagation();
    const pop = document.getElementById("calendarRangePopover");
    const willOpen = !pop.classList.contains("open");
    closeAllPopovers();
    if (willOpen) {
      renderCalendarRangePopover();
      pop.classList.add("open");
      e.currentTarget.setAttribute("aria-expanded", "true");
    }
  });

  // Unified Settings & Tools Gear Popover
  document.getElementById("btnToggleSettings")?.addEventListener("click", (e) => {
    e.stopPropagation();
    const pop = document.getElementById("settingsPopover");
    const willOpen = !pop.classList.contains("open");
    closeAllPopovers();
    if (willOpen) {
      syncUserProfileSettingsInputs();
      pop.classList.add("open");
      e.currentTarget.setAttribute("aria-expanded", "true");
    }
  });
  document.getElementById("selAiProvider")?.addEventListener("change", (e) => {
    const prov = e.target.value === "deepseek" ? "deepseek" : "gemini";
    localStorage.setItem("smartschedule_ai_provider", prov);
    syncUserProfileSettingsInputs();
  });
  document.getElementById("btnSaveGeminiKey")?.addEventListener("click", () => handleSaveGeminiKey(false));
  document.getElementById("btnClearGeminiKey")?.addEventListener("click", () => handleSaveGeminiKey(true));
  document.getElementById("btnSettingsImportIcs")?.addEventListener("click", () => {
    document.getElementById("inpSettingsIcsFile")?.click();
  });
  document.getElementById("inpSettingsIcsFile")?.addEventListener("change", (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      closeAllPopovers();
      handleImportIcsFile(file.name, String(reader.result || ""));
    };
    reader.readAsText(file);
    e.target.value = "";
  });

  document.getElementById("chkSettingHideSleep")?.addEventListener("change", (e) => {
    state.hideSleepHours = e.target.checked;
    renderAll();
  });

  document.getElementById("btnSaveSettingSleep")?.addEventListener("click", async () => {
    const inpStart = document.getElementById("inpSettingSleepStart");
    const inpEnd = document.getElementById("inpSettingSleepEnd");
    const slStart = String(inpStart?.value || "").trim();
    const slEnd = String(inpEnd?.value || "").trim();
    if (!/^\d{2}:\d{2}$/.test(slStart) || !/^\d{2}:\d{2}$/.test(slEnd)) {
      showToast("Vui lòng nhập đầy đủ giờ ngủ & giờ thức dậy (HH:MM).", "warn");
      return;
    }
    const sMin = parseHHMMToMin(slStart);
    const eMin = parseHHMMToMin(slEnd);
    const durMin = eMin > sMin ? eMin - sMin : 1440 - sMin + eMin;
    if (durMin < 360) {
      showToast("Giờ ngủ tối thiểu phải đạt 6 tiếng (theo quy tắc nghỉ ngơi).", "warn");
      return;
    }
    if (durMin > 16 * 60) {
      showToast("Khung giờ ngủ vượt quá 16 tiếng, vui lòng kiểm tra lại.", "warn");
      return;
    }
    await handleMutateCommitments(
      () => {
        state.commitments.sleep_schedule = {
          ...(state.commitments.sleep_schedule || {}),
          daily_start_time: slStart,
          daily_end_time: slEnd,
        };
      },
      `cập nhật giờ ngủ ${slStart}–${slEnd}`,
      `Đã cập nhật giờ ngủ ${slStart}–${slEnd}.`
    );
    syncUserProfileSettingsInputs();
  });
  document.getElementById("chkSettingSmartTriage")?.addEventListener("change", (e) => {
    state.smartTriageMode = Boolean(e.target.checked);
    localStorage.setItem("smartschedule_smart_triage", state.smartTriageMode ? "1" : "0");
    showToast(
      state.smartTriageMode
        ? "⚡ Chỉ tự xếp liền khi bạn ép giờ làm cụ thể; còn lại luôn đưa 3 phương án."
        : "📋 Luôn hiện 3 phương án cho mọi yêu cầu để bạn tự chọn trước khi lưu.",
      "ok"
    );
  });
  document.getElementById("chkSettingEnergy")?.addEventListener("change", (e) => {
    state.showEnergyBackdrop = e.target.checked;
    renderAll();
  });
  document.getElementById("chkSettingTechMeta")?.addEventListener("change", (e) => {
    state.showTechMetaOnBlocks = e.target.checked;
    renderAll();
  });

  document.getElementById("btnSaveSqlState")?.addEventListener("click", () => {
    closeAllPopovers();
    persistWorkspace(false);
  });
  document.getElementById("btnExportIcs")?.addEventListener("click", () => handleExport("ics"));
  document.getElementById("btnExportCsv")?.addEventListener("click", () => handleExport("csv"));
  document.getElementById("btnExportJson")?.addEventListener("click", () => handleExport("json"));
  document.getElementById("btnExportXlsx")?.addEventListener("click", () => handleExport("xlsx"));
  document.getElementById("btnExportPdfSchedule")?.addEventListener("click", () => handleExportPrintablePdf());
  document.getElementById("btnExportPdfBiorhythm")?.addEventListener("click", () => handleExport("pdf_biorhythm"));
  document.getElementById("btnClearAllChats")?.addEventListener("click", async () => {
    closeAllPopovers();
    state.chatMessages = [];
    state.copilotMessages = [];
    state.pendingChatDraft = null;
    state.copilotPendingDraft = null;
    state.pendingAttachments = [];
    state.copilotPendingAttachments = [];
    await persistWorkspace(true);
    renderAll();
    showToast("🧹 Đã xóa sạch toàn bộ lịch sử trò chuyện (giữ nguyên lịch trình).", "ok");
  });
  document.getElementById("btnClearAllSchedule")?.addEventListener("click", () => {
    closeAllPopovers();
    const chk = document.getElementById("chkClearIncludeFixed");
    if (chk) chk.checked = false;
    const sum = document.getElementById("clearAllSummary");
    if (sum) {
      sum.textContent = `${state.tasks.length} việc · ${(state.pinnedBlocks || []).length} khối ghim · ${Object.keys(state.completedBlocks || {}).length
        } check-in · ${(state.commitments.fixed_events || []).length} lịch cố định · ${(state.commitments.personal_habits || []).length} thói quen`;
    }
    openModal("clearAllModal");
  });
  document.getElementById("btnConfirmClearAll")?.addEventListener("click", () =>
    clearAllSchedule({ includeFixed: Boolean(document.getElementById("chkClearIncludeFixed")?.checked) })
  );

  document.getElementById("btnResetRealWeek")?.addEventListener("click", async () => {
    closeAllPopovers();
    await initRealTimeEmptyWeek({ keepProfile: true, resetStorage: true, notify: true });
  });

  document.getElementById("btnResetState")?.addEventListener("click", async () => {
    closeAllPopovers();
    if (!state.developerMode) {
      showToast("Hãy bật Developer Mode để đặt lại về lịch mẫu.", "warn");
      return;
    }
    await loadSuite("preset", "minh", 42, true);
  });

  // Input modal tabs
  document.querySelectorAll("[data-input-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.inputTab = btn.getAttribute("data-input-tab");
      openInputModal(state.inputTab);
    });
  });

  // Close modals & popovers on backdrop/button/Escape
  document.querySelectorAll("[data-close-modal]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const targetModalId = btn.getAttribute("data-close-modal");
      if (btn.id === "btnInputModalDone" && targetModalId === "inputModal" && state.editingTaskId) {
        const pendingForm = document.querySelector("#inputModal #frmTaskV3");
        if (pendingForm) {
          pendingForm.dispatchEvent(new Event("submit", { cancelable: true, bubbles: true }));
          if (state.editingTaskId) return;
        }
      }
      closeModal(targetModalId);
    });
  });
  const cleanupIfManualWorkbench = (modalEl) => {
    if (modalEl?.id === "manualWorkbenchModal") {
      modalEl._cleanupClick?.();
      const cm = document.getElementById("wbContextMenu");
      if (cm) cm.hidden = true;
    }
  };
  document.querySelectorAll(".modal-backdrop").forEach((bg) => {
    bg.addEventListener("click", (e) => {
      if (e.target === bg) {
        bg.classList.remove("open");
        cleanupIfManualWorkbench(bg);
      }
    });
  });
  document.addEventListener("click", (e) => {
    if (!e.target.closest(".popover-anchor")) closeAllPopovers();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      closeAllPopovers();
      document.querySelectorAll(".modal-backdrop.open").forEach((m) => {
        m.classList.remove("open");
        cleanupIfManualWorkbench(m);
      });
    }
  });
  window.addEventListener("smartschedule:open-task-tracker", (e) => {
    const tab = e?.detail?.tab || "unfinished";
    openTaskTrackerModal(tab, _latestSharedCallbacks || {});
  });

  wireScheduleRulesHelpTooltip();
}

function buildUltraShortRulesHtml() {
  const comm = state.commitments || {};
  const sleep = comm.sleep_schedule || { daily_start_time: "23:30", daily_end_time: "06:30" };
  const slStart = esc(sleep.daily_start_time || "23:30");
  const slEnd = esc(sleep.daily_end_time || "06:30");
  const fixedCount = Array.isArray(comm.fixed_events) ? comm.fixed_events.length : 0;

  const focusKey = String(comm.focus_preference || "BALANCED").toUpperCase();
  const peakVi =
    focusKey === "MORNING"
      ? "Buổi sáng"
      : focusKey === "AFTERNOON"
        ? "Buổi chiều"
        : focusKey === "EVENING"
          ? "Buổi tối"
          : "Đều cả ngày";

  const est = String(comm.estimate_habit || "SOMETIMES").toUpperCase();
  const bufMode = String(comm.buffer_mode || "HABIT").toUpperCase();
  const effMult =
    bufMode === "COGNITIVE_LOAD"
      ? Number(comm.alpha_heavy || 1.35)
      : bufMode === "NONE" || bufMode === "OFF" || bufMode === "DISABLED" || bufMode === "NO_BUFFER"
        ? 1.0
        : est === "OFTEN"
          ? 1.25
          : est === "RARELY"
            ? 1.0
            : 1.1;
  const exMin = Math.max(60, Math.round((60 * effMult) / 15) * 15);
  const bufStr =
    exMin === 60
      ? "1h"
      : exMin % 60 === 0
        ? `${exMin / 60}h`
        : `${Math.floor(exMin / 60)}h${exMin % 60}p`;

  const capMin = Number(comm.daily_cap_prefer_min || 540);
  const capHours = Math.max(4, Math.round((capMin / 60) * 10) / 10);
  const wakeSegs = getWakeBufferSegmentsForDay(sleep);
  const wakeRange =
    wakeSegs.length > 0
      ? `${minToHHMM(wakeSegs[0].startMin)}–${minToHHMM(wakeSegs[wakeSegs.length - 1].endMin)}`
      : "15p";

  return `
    <div class="schedule-rules-floating-title">📋 Quy tắc xếp lịch hiện tại</div>
    <ul class="schedule-rules-floating-list">
      <li><span>😴</span><span>Ngủ: <strong>${slStart}–${slEnd}</strong> (ít nhất 6h)</span></li>
      <li><span>☀️</span><span>Sau thức dậy: <strong>Nghỉ 15p đầu</strong> (${esc(wakeRange)}) · Tôn trọng lịch cố định</span></li>
      <li><span>📌</span><span>Không đè: <strong>${fixedCount} lịch cố định</strong> &amp; ô khóa</span></li>
      <li><span>☕</span><span>Nghỉ: <strong>15p</strong> sau ca dài · <strong>30p</strong> giữa 2 bài nặng</span></li>
      <li><span>⚖️</span><span>Mỗi ngày: Tối đa <strong>2 bài nặng</strong> · Học <strong>&lt; ${capHours}h</strong></span></li>
      <li><span>⏳</span><span>Ưu tiên: <strong>${peakVi}</strong> · Trừ hao <strong>1h → ${bufStr}</strong></span></li>
    </ul>
  `;
}

function buildHighlightMechanismHelpHtml() {
  return `
    <div class="schedule-rules-floating-title">📌 Cơ chế Highlight ô lịch (Cell)</div>
    <ul class="schedule-rules-floating-list">
      <li><span>📌</span><span><strong>Được Highlight (Khóa):</strong> Cố định đúng thứ &amp; giờ đó; Chatbot hoặc xếp lịch mới sẽ không đổi vị trí cho đến khi bạn tự tắt, hoàn thành hoặc xóa.</span></li>
      <li><span>📍</span><span><strong>Không Highlight (Linh hoạt):</strong> Hệ thống được phép tự dời ô sang khung giờ trống khác khi tối ưu.</span></li>
      <li><span>⚡</span><span><strong>Khi xếp task khác đè vào giờ đó:</strong> Đụng ô <strong>Highlight</strong> → chặn xếp &amp; báo xung đột; đụng ô <strong>không Highlight</strong> → xếp được và dời ô cũ sang chỗ khác.</span></li>
      <li><span>🗓️</span><span><strong>Mặc định theo màn hình:</strong> Ở <em>Lịch trình tuần</em>, việc mới mặc định <strong>không</strong> highlight; ở <em>Sửa thủ công</em>, ô sẵn trên lịch mặc định <strong>bật</strong> highlight để demo.</span></li>
    </ul>
  `;
}

function wireScheduleRulesHelpTooltip() {
  const card = document.getElementById("scheduleRulesFloatingCard");
  if (!card) return;

  const entries = [
    { btn: document.getElementById("btnScheduleRulesHelp"), buildHtml: buildUltraShortRulesHtml },
    { btn: document.getElementById("btnHighlightRulesHelp"), buildHtml: buildHighlightMechanismHelpHtml },
  ].filter((item) => item.btn);
  if (entries.length === 0) return;

  let hideTimer = null;
  let activeBtn = null;
  let pinnedBtn = null;

  const clearAllActive = () => {
    for (const item of entries) item.btn.classList.remove("is-active");
  };

  const positionCard = (btn) => {
    const rect = btn.getBoundingClientRect();
    const cardW = card.offsetWidth || 292;
    const cardH = card.offsetHeight || 180;
    let left = rect.right + 10;
    if (left + cardW > window.innerWidth - 12) {
      left = Math.max(12, rect.left - cardW - 10);
    }
    let top = rect.bottom - cardH;
    if (top < 12) top = 12;
    if (top + cardH > window.innerHeight - 12) {
      top = Math.max(12, window.innerHeight - cardH - 12);
    }
    card.style.left = `${Math.round(left)}px`;
    card.style.top = `${Math.round(top)}px`;
  };

  const showCard = (btn, buildHtml) => {
    if (hideTimer) {
      clearTimeout(hideTimer);
      hideTimer = null;
    }
    clearAllActive();
    activeBtn = btn;
    btn.classList.add("is-active");
    card.innerHTML = buildHtml();
    card.hidden = false;
    positionCard(btn);
  };

  const hideCard = (force = false) => {
    if (!force && pinnedBtn && activeBtn === pinnedBtn) return;
    if (hideTimer) clearTimeout(hideTimer);
    hideTimer = setTimeout(() => {
      card.hidden = true;
      clearAllActive();
      activeBtn = null;
      if (force) pinnedBtn = null;
    }, force ? 0 : 120);
  };

  for (const { btn, buildHtml } of entries) {
    btn.addEventListener("mouseenter", () => showCard(btn, buildHtml));
    btn.addEventListener("focus", () => showCard(btn, buildHtml));
    btn.addEventListener("mouseleave", () => hideCard(false));
    btn.addEventListener("blur", () => hideCard(false));
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      if (!card.hidden && pinnedBtn === btn) {
        pinnedBtn = null;
        hideCard(true);
      } else {
        pinnedBtn = btn;
        showCard(btn, buildHtml);
      }
    });
  }

  card.addEventListener("mouseenter", () => {
    if (hideTimer) {
      clearTimeout(hideTimer);
      hideTimer = null;
    }
  });
  card.addEventListener("mouseleave", () => hideCard(false));

  document.addEventListener("click", (e) => {
    const clickedTrigger = entries.some((item) => e.target === item.btn || item.btn.contains(e.target));
    if (!card.hidden && !card.contains(e.target) && !clickedTrigger) {
      pinnedBtn = null;
      hideCard(true);
    }
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !card.hidden) {
      pinnedBtn = null;
      hideCard(true);
    }
  });
}

bootstrap();
