/**
 * Central Application State for SmartSchedule UI (Chat-First + Developer Mode).
 */

export const state = {
  // Active workspace data
  workspaceId: "default",
  suiteLabel: "Lịch trình của bạn",
  suiteMeta: null,
  commitments: {
    student_id: "STUDENT_01",
    planning_week_start: "2026-11-02T00:00:00+07:00",
    now: "2026-11-02T08:00:00+07:00",
    sleep_schedule: { daily_start_time: "23:30", daily_end_time: "06:30", is_hard_lock: true },
    fixed_events: [],
    estimate_habit: "SOMETIMES",
    focus_preference: "BALANCED",
    buffer_mode: "COGNITIVE_LOAD",
    alpha_light: 1.2,
    alpha_heavy: 1.35,
    horizon_days: 14,
    personal_habits: [],
  },
  tasks: [],
  pinnedBlocks: [],
  completedBlocks: {}, // block_id -> { actual_min, completed_at }
  completedHistory: [], // persisted log of completed tasks
  unconfirmedPastBlocks: [], // past blocks awaiting user confirmation (frozen in past, red highlight)
  incompletePastLogs: [], // missed past windows logged when user clicks 'Chưa hoàn thành'
  deferredUnplacedItems: [], // deferred conflict items (DEFERRED_FE_* / DEFERRED_TASK_*) pending user adjustment
  pastDrawerExpanded: false, // bottom-left '^' bar expanded state
  pastDueExpanded: false, // collapsible 'Những việc quá hạn' bar state
  unplacedExpanded: false, // collapsible 'Chưa xếp được' bar state
  bioQuizCompletedOnce: Boolean(localStorage.getItem("smartschedule_bio_quiz_done")),
  weeklyReviewPendingCount: 0,
  countedSundayKeys: [],
  disruptionPreset: null,
  overrunPreset: null,

  // Solvers & cached outputs (enables 0ms switching after benchmark-all)
  solvers: [
    { key: "EDF", label: "EDF", full_name: "Earliest Deadline First + First-Fit" },
    { key: "WSPT", label: "WSPT", full_name: "Weighted Shortest Processing Time" },
    { key: "LST", label: "LST", full_name: "Dynamic Least Slack Time" },
    { key: "SCORED_GREEDY", label: "SCORED_GREEDY", full_name: "Hyperbolic Urgency + Circadian" },
    { key: "BACKTRACK", label: "BACKTRACK", full_name: "Backtracking Branch & Bound" },
    { key: "HYBRID_ALNS", label: "HYBRID_ALNS", full_name: "Hybrid Adaptive Large Neighborhood Search" },
  ],
  activeSolver: "SCORED_GREEDY",
  schedulesBySolver: {}, // solver_key -> enriched schedule + evaluation
  currentSchedule: null,
  currentEvaluation: null,
  benchmarkData: null, // response from /api/benchmark-all
  weightsData: null, // response from /api/solver-weights
  catalog: null, // response from /api/test-suites/catalog
  calibration: null,

  // UI view, Left Taskbar Slider & Developer Mode
  activeView: "chat", // chat (default entry) | calendar | list | biorhythm | weights | benchmark | showcase
  leftSidebarOpen: true,
  copilotCollapsed: false,
  developerMode: false,
  isDevSample: false,
  devPanelOpen: false,
  theme: localStorage.getItem("smartschedule_theme") || "botanical", // botanical | light | dark
  inputTab: "tasks", // tasks | commitments | profile
  editingTaskId: null,
  editingFixedEventId: null,
  editingHabitId: null,

  // Dual Independent Chat Streams:
  //   1) Main Assistant (`#viewChat`): `chatMessages`, `pendingAttachments`, `chatModeHint`, `pendingChatDraft`
  //   2) Calendar Copilot (`#calendarCopilotDrawer`): `copilotMessages`, `copilotPendingAttachments`, `copilotModeHint`, `copilotPendingDraft`
  chatMessages: [],
  copilotMessages: [],
  chatBrainStatus: { llm_active: false, provider: "offline", model: "" },
  pendingAttachments: [],
  copilotPendingAttachments: [],
  hasCompletedOnboarding: false,
  chatModeHint: "AUTO",
  copilotModeHint: "AUTO",
  pendingChatDraft: null,
  copilotPendingDraft: null,
  lastMutatedTaskId: null,
  chatBusy: false,
  scheduleRevision: 1,
  lastScheduleDiff: {
    added: [],
    moved: [],
    finalizedAt: null,
    finalizedMessage: "",
  },
  edgeCaseBanner: null,

  // Test-suite picker inputs
  suitePicker: { regimeSeed: 42, regimeHorizon: "", fuzzSeed: 1001 },
  showcase: { list: null, cases: {}, errors: {}, rerunning: {}, loading: false, listError: null },

  // Calendar Scrubber & Display controls
  scrubberStartDay: 0,
  viewWeekOffset: 0, // weeks from planning_week_start being *viewed* (week nav never re-plans)
  visibleDaysCount: 7, // 1 | 3 | 5 | 7
  hideSleepHours: true,
  showEnergyBackdrop: true,
  showTechMetaOnBlocks: false,
  smartTriageMode: localStorage.getItem("smartschedule_smart_triage") !== "0",

  // List view controls
  listFilter: "all", // all | study | past | today | future | warning
  listSearch: "",
  listShowSleep: false,

  // Benchmark & Weights UI state
  expandedIceeSolvers: {},
  glossaryFilter: "",
  weightsGlossaryFilter: "",
  overloadPreview: null,

  // Focus timer state
  timer: {
    blockId: null,
    totalSec: 25 * 60,
    remainingSec: 25 * 60,
    running: false,
    intervalId: null,
  },
};

export function invalidateSolverCaches() {
  state.schedulesBySolver = {};
  state.benchmarkData = null;
  state.weightsData = null;
  state.overloadPreview = null;
  state.scheduleRevision = Number(state.scheduleRevision || 1) + 1;
}

export function findChatMessageById(msgId) {
  if (!msgId) return null;
  return (
    (state.chatMessages || []).find((m) => m && m.id === msgId) ||
    (state.copilotMessages || []).find((m) => m && m.id === msgId) ||
    null
  );
}

export function serializeChatMessages(messages, maxCount = 30) {
  const list = Array.isArray(messages) ? messages.slice(-Math.max(1, maxCount)) : [];
  return list.map((m) => ({
    id: m.id,
    role: m.role,
    text: m.text || "",
    attachments: Array.isArray(m.attachments)
      ? m.attachments
          .filter((a) => a && (a.filename || a.name))
          .map((a) => ({
            filename: String(a.filename || a.name),
            file_type: String(a.file_type || ""),
          }))
      : [],
    quickChips: Array.isArray(m.quickChips) ? m.quickChips : [],
    postActions: Array.isArray(m.postActions) ? m.postActions : [],
    edgeCase: m.edgeCase || null,
    remainingEstimation: m.remainingEstimation || null,
    thinkingSummary: m.thinkingSummary || null,
    finalizedMessage: m.finalizedMessage || "",
    tracedTaskId: m.tracedTaskId || null,
    conflict: m.conflict || null,
    attachmentDigest: m.attachmentDigest || null,
    attachmentPlan: m.attachmentPlan || null,
    adaptation: m.adaptation || null,
    chatEngine: m.chatEngine || null,
    proposalBundle: m.proposalBundle || null,
  }));
}

export function buildApiPayload(algorithmOverride = null) {
  return {
    commitments: state.commitments,
    tasks: state.tasks,
    algorithm: algorithmOverride || state.activeSolver,
    pinned_blocks: state.pinnedBlocks,
  };
}
