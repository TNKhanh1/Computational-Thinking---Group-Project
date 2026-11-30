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
  return _cloneSnapshotData({
    commitments: appState.commitments,
    tasks: appState.tasks || [],
    pinnedBlocks: appState.pinnedBlocks || [],
    completedBlocks: appState.completedBlocks || {},
    completedHistory: appState.completedHistory || [],
    currentSchedule: appState.currentSchedule || null,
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
    appState.currentSchedule = entry.snapshot.currentSchedule || null;
  }
  return entry;
}

export function canUndo() {
  return _undoStack.length > 0;
}

export function clearUndoHistory() {
  _undoStack.length = 0;
}
