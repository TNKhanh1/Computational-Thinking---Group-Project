/**
 * 1-Click Undo Ring Buffer for SmartSchedule UI (`smartschedule/ui/js/undo-history.js`).
 */

const MAX_UNDO_HISTORY = 10;
const _undoStack = [];

function _cloneSnapshotData(data) {
  return JSON.parse(JSON.stringify(data));
}

export function captureUndoSnapshot(appState) {
  if (!appState) return null;
  const allMsgs = [...(appState.chatMessages || []), ...(appState.copilotMessages || [])];
  const proposalStates = allMsgs
    .filter((m) => m && m.proposalBundle)
    .map((m) => ({
      id: m.id,
      status: m.proposalBundle.status || "PENDING",
      acceptedLabel: m.proposalBundle.acceptedLabel || "",
    }));
  const attachmentPlanStates = allMsgs
    .filter((m) => m && m.attachmentPlan)
    .map((m) => ({
      id: m.id,
      committed: Boolean(m.attachmentPlan.committed),
      committedCount: m.attachmentPlan.committedCount || 0,
    }));
  const edgeCaseStates = allMsgs
    .filter((m) => m && m.edgeCase)
    .map((m) => ({
      id: m.id,
      resolved: m.edgeCase.resolved || null,
    }));
  return _cloneSnapshotData({
    commitments: appState.commitments,
    tasks: appState.tasks || [],
    pinnedBlocks: appState.pinnedBlocks || [],
    completedBlocks: appState.completedBlocks || {},
    completedHistory: appState.completedHistory || [],
    unconfirmedPastBlocks: appState.unconfirmedPastBlocks || [],
    incompletePastLogs: appState.incompletePastLogs || [],
    deferredUnplacedItems: appState.deferredUnplacedItems || [],
    currentSchedule: appState.currentSchedule || null,
    edgeCaseBanner: appState.edgeCaseBanner || null,
    proposalStates,
    attachmentPlanStates,
    edgeCaseStates,
  });
}

export function commitUndoSnapshot(snapshot, actionLabel = "thao tác vừa rồi") {
  if (!snapshot) return;
  _undoStack.push({
    actionLabel: String(actionLabel || "thao tác vừa rồi"),
    snapshot: _cloneSnapshotData(snapshot),
  });
  if (_undoStack.length > MAX_UNDO_HISTORY) {
    _undoStack.shift();
  }
}

export function pushUndoSnapshot(appState, actionLabel = "thao tác vừa rồi") {
  const snapshot = captureUndoSnapshot(appState);
  commitUndoSnapshot(snapshot, actionLabel);
}

export function popUndoSnapshot(appState) {
  if (!_undoStack.length) return null;
  const entry = _undoStack.pop();
  if (appState && entry?.snapshot) {
    appState.commitments = entry.snapshot.commitments;
    appState.tasks = entry.snapshot.tasks || [];
    appState.pinnedBlocks = entry.snapshot.pinnedBlocks || [];
    appState.completedBlocks = entry.snapshot.completedBlocks || {};
    appState.completedHistory = entry.snapshot.completedHistory || [];
    appState.unconfirmedPastBlocks = entry.snapshot.unconfirmedPastBlocks || [];
    appState.incompletePastLogs = entry.snapshot.incompletePastLogs || [];
    appState.deferredUnplacedItems = entry.snapshot.deferredUnplacedItems || [];
    appState.currentSchedule = entry.snapshot.currentSchedule || null;
    appState.edgeCaseBanner = entry.snapshot.edgeCaseBanner || null;
    const propMap = new Map((entry.snapshot.proposalStates || []).map((p) => [p.id, p]));
    const attMap = new Map((entry.snapshot.attachmentPlanStates || []).map((a) => [a.id, a]));
    const edgeMap = new Map((entry.snapshot.edgeCaseStates || []).map((e) => [e.id, e]));
    const allMsgs = [...(appState.chatMessages || []), ...(appState.copilotMessages || [])];
    for (const msg of allMsgs) {
      const savedProp = msg?.id ? propMap.get(msg.id) : null;
      if (savedProp && msg.proposalBundle) {
        msg.proposalBundle.status = savedProp.status || "PENDING";
        msg.proposalBundle.acceptedLabel = savedProp.acceptedLabel || "";
      }
      const savedAtt = msg?.id ? attMap.get(msg.id) : null;
      if (savedAtt && msg.attachmentPlan) {
        msg.attachmentPlan.committed = Boolean(savedAtt.committed);
        msg.attachmentPlan.committedCount = savedAtt.committedCount || 0;
      }
      const savedEdge = msg?.id ? edgeMap.get(msg.id) : null;
      if (savedEdge && msg.edgeCase) {
        msg.edgeCase.resolved = savedEdge.resolved || null;
      }
    }
  }
  return entry;
}

export function canUndo() {
  return _undoStack.length > 0;
}

export function clearUndoHistory() {
  _undoStack.length = 0;
}
