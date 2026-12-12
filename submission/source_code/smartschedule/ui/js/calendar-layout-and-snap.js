/**
 * Sweep-line calendar interval partitioning, O(D) 15-minute drag-snap ghost,
 * and O(V + E) 3-color DFS client dependency cycle guard.
 */

export const SLOTS_PER_DAY = 96;
export const SLOT_FREE = 0;
export const SLOT_SOFT = 1;
export const SLOT_LOCKED = 2;

/**
 * Partition same-day intervals into non-overlapping visual lanes per connected cluster.
 * @param {Array<{id: string, startMin: number, endMin: number}>} items
 * @returns {Map<string, {lane: number, totalLanes: number}>}
 */
export function computeDayOverlapLanes(items) {
  const result = new Map();
  if (!Array.isArray(items) || items.length === 0) return result;

  const sorted = items
    .map((item) => ({
      id: String(item.id),
      startMin: Number(item.startMin) || 0,
      endMin: Math.max((Number(item.startMin) || 0) + 15, Number(item.endMin) || 0),
    }))
    .sort((a, b) => a.startMin - b.startMin || a.endMin - b.endMin);

  let cluster = [];
  let clusterEnd = -1;
  let laneEnds = [];

  const flushCluster = () => {
    const totalLanes = Math.max(1, laneEnds.length);
    for (const entry of cluster) {
      result.set(entry.id, { lane: entry.lane, totalLanes });
    }
    cluster = [];
    laneEnds = [];
  };

  for (const item of sorted) {
    if (cluster.length > 0 && item.startMin >= clusterEnd) {
      flushCluster();
    }
    let assignedLane = -1;
    for (let i = 0; i < laneEnds.length; i++) {
      if (laneEnds[i] <= item.startMin) {
        assignedLane = i;
        laneEnds[i] = item.endMin;
        break;
      }
    }
    if (assignedLane < 0) {
      assignedLane = laneEnds.length;
      laneEnds.push(item.endMin);
    }
    clusterEnd = Math.max(clusterEnd, item.endMin);
    cluster.push({ id: item.id, lane: assignedLane });
  }
  if (cluster.length > 0) flushCluster();

  return result;
}

/**
 * Convert a pointer Y coordinate inside a column rectangle to a 15-minute slot-of-day.
 */
export function computePointerQuarterSlot(clientY, colRect, startHour, pxPerMin) {
  const relY = Math.max(0, (Number(clientY) || 0) - (Number(colRect?.top) || 0));
  const totalMinutes = (Number(startHour) || 0) * 60 + relY / Math.max(0.25, Number(pxPerMin) || 1);
  const slotOfDay = Math.round(totalMinutes / 15);
  return Math.max(0, Math.min(SLOTS_PER_DAY - 1, slotOfDay));
}

/**
 * Precompute O(1) slot occupancy array across the horizon for drag-snap previews.
 */
export function buildSlotOccupancyMasks(state, options = {}) {
  const numDays = Math.max(7, Number(options.numDays || state?.horizonDays) || 14);
  const grid = new Uint8Array(numDays * SLOTS_PER_DAY);
  const titles = new Map();
  const excludeBlockId = options.excludeBlockId ? String(options.excludeBlockId) : null;

  const markRange = (startSlot, endSlot, level, title) => {
    const lo = Math.max(0, Math.floor(startSlot));
    const hi = Math.min(numDays * SLOTS_PER_DAY, Math.ceil(endSlot));
    for (let s = lo; s < hi; s++) {
      if (level >= grid[s]) {
        grid[s] = level;
        if (title) titles.set(s, title);
      }
    }
  };

  if (Number.isFinite(Number(options.nowSlot)) && Number(options.nowSlot) > 0) {
    markRange(0, Number(options.nowSlot), SLOT_LOCKED, "Đã qua giờ hiện tại");
  }

  // Sleep window
  const sleepSegments = Array.isArray(options.sleepSegments) && options.sleepSegments.length > 0
    ? options.sleepSegments
    : [
        {
          startMin: Number(options.sleepStartMin ?? state?.sleepStartMin ?? 0),
          endMin: Number(options.sleepEndMin ?? state?.sleepEndMin ?? 360),
        },
      ];
  for (const seg of sleepSegments) {
    const sleepStartSlot = Math.floor(Number(seg.startMin || 0) / 15);
    const sleepEndSlot = Math.ceil(Number(seg.endMin || 0) / 15);
    for (let d = 0; d < numDays; d++) {
      const base = d * SLOTS_PER_DAY;
      if (sleepEndSlot >= sleepStartSlot) {
        markRange(base + sleepStartSlot, base + sleepEndSlot, SLOT_LOCKED, "Giờ ngủ");
      } else {
        markRange(base, base + sleepEndSlot, SLOT_LOCKED, "Giờ ngủ");
        markRange(base + sleepStartSlot, base + SLOTS_PER_DAY, SLOT_LOCKED, "Giờ ngủ");
      }
    }
  }

  // Post-wake-up 15-min recovery buffer (locked against study tasks; fixedEvents below may overlap)
  for (const wSeg of options.wakeBufferSegments || []) {
    const wStartSlot = Math.floor(Number(wSeg.startMin || 0) / 15);
    const wEndSlot = Math.ceil(Number(wSeg.endMin || 0) / 15);
    if (wEndSlot <= wStartSlot) continue;
    for (let d = 0; d < numDays; d++) {
      const base = d * SLOTS_PER_DAY;
      markRange(base + wStartSlot, base + wEndSlot, SLOT_LOCKED, wSeg.label || "15p nghỉ sau thức dậy");
    }
  }

  for (const ev of state?.fixedEvents || []) {
    const dayOffset = Number(ev.day ?? ev.dayIndex ?? 0) * SLOTS_PER_DAY;
    const s = Number(ev.startSlot ?? ev.start_slot ?? (dayOffset + (Number(ev.startMin) || 0) / 15));
    const e = Number(ev.endSlot ?? ev.end_slot ?? (dayOffset + (Number(ev.endMin) || 0) / 15));
    markRange(s, e, SLOT_LOCKED, ev.title || "Lịch cố định");
  }

  for (const blk of state?.blocks || []) {
    const bid = blk.blockId || blk.block_id || blk.id;
    if (excludeBlockId && String(bid) === excludeBlockId) continue;
    if (blk.status === "completed") continue;
    const isPinned = Boolean(blk.pinned || blk.state === "PINNED");
    const level = isPinned ? SLOT_LOCKED : SLOT_SOFT;
    const s = Number(blk.startSlot ?? blk.start_slot);
    const e = Number(blk.endSlot ?? blk.end_slot);
    if (Number.isFinite(s) && Number.isFinite(e)) {
      markRange(s, e, level, blk.title || "Khối học");
    }
  }

  return { numDays, grid, titles };
}

/**
 * Evaluate placement validity in O(durationSlots) steps.
 * @returns {{status: "VALID"|"DISPLACES_STUDY"|"BLOCKED_HARD", targetStartSlot: number, conflictTitles: string[]}}
 */
export function evaluateSnapPlacement(masks, targetDay, slotOfDay, durationSlots) {
  const dur = Math.max(1, Math.round(Number(durationSlots) || 4));
  const clampedStartOfDay = Math.max(0, Math.min(SLOTS_PER_DAY - dur, Math.round(Number(slotOfDay) || 0)));
  const targetStartSlot = Math.max(0, targetDay * SLOTS_PER_DAY + clampedStartOfDay);
  const targetEndSlot = targetStartSlot + dur;

  let maxLevel = SLOT_FREE;
  const conflicts = new Set();

  for (let s = targetStartSlot; s < targetEndSlot; s++) {
    const level = s < masks.grid.length ? masks.grid[s] : SLOT_LOCKED;
    if (level > maxLevel) maxLevel = level;
    if (level > SLOT_FREE) {
      const title = masks.titles.get(s);
      if (title) conflicts.add(title);
    }
  }

  const status =
    maxLevel === SLOT_LOCKED
      ? "BLOCKED_HARD"
      : maxLevel === SLOT_SOFT
        ? "DISPLACES_STUDY"
        : "VALID";

  return {
    status,
    targetStartSlot,
    slotOfDay: clampedStartOfDay,
    conflictTitles: Array.from(conflicts).slice(0, 3),
  };
}

/**
 * 3-color DFS cycle detection on dependency DAG (prereq -> dependent or task -> dependencies).
 * Returns the cycle path of task IDs if adding candidateDeps introduces a cycle, otherwise null.
 */
export function findClientDependencyCycle(tasks, sourceTaskId, candidateDepIds) {
  const sourceId = String(sourceTaskId || "__new_task__");
  const candList = Array.isArray(candidateDepIds) ? candidateDepIds.map(String).filter(Boolean) : [];
  if (candList.includes(sourceId)) {
    return [sourceId, sourceId];
  }

  const adj = new Map();
  for (const t of tasks || []) {
    const tid = String(t.task_id || t.id || t.taskId || "");
    if (!tid) continue;
    const rawDeps = t.depends_on ?? t.dependencies;
    const deps = Array.isArray(rawDeps) ? rawDeps.map(String) : [];
    adj.set(tid, deps);
  }
  adj.set(sourceId, candList);

  const color = new Map(); // 0/undef = unvisited, 1 = visiting, 2 = done
  const stack = [];

  const dfs = (node) => {
    color.set(node, 1);
    stack.push(node);
    const neighbors = adj.get(node) || [];
    for (const nxt of neighbors) {
      const c = color.get(nxt) || 0;
      if (c === 1) {
        const idx = stack.indexOf(nxt);
        return idx >= 0 ? [...stack.slice(idx), nxt] : [node, nxt];
      }
      if (c === 0) {
        const found = dfs(nxt);
        if (found) return found;
      }
    }
    stack.pop();
    color.set(node, 2);
    return null;
  };

  for (const node of adj.keys()) {
    if ((color.get(node) || 0) === 0) {
      const cycle = dfs(node);
      if (cycle) return cycle;
    }
  }
  return null;
}
