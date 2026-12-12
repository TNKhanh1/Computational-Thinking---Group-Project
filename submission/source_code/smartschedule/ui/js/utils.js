/**
 * Pure formatting, temporal math, and label utilities for SmartSchedule UI v3.
 */

export const WEEKDAYS_EN = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];

export const WEEKDAYS_VI_SHORT = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"];
export const WEEKDAYS_VI_FULL = [
  "Thứ Hai",
  "Thứ Ba",
  "Thứ Tư",
  "Thứ Năm",
  "Thứ Sáu",
  "Thứ Bảy",
  "Chủ Nhật",
];

export const WEEKDAY_VI_BY_EN = {
  monday: "Thứ Hai",
  tuesday: "Thứ Ba",
  wednesday: "Thứ Tư",
  thursday: "Thứ Năm",
  friday: "Thứ Sáu",
  saturday: "Thứ Bảy",
  sunday: "Chủ Nhật",
};

export function humanizeWeekdaysVi(text) {
  let out = String(text ?? "");
  out = out.replace(
    /\bNext\s+(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\b/gi,
    (_, d) => `${WEEKDAY_VI_BY_EN[d.toLowerCase()] || d} tuần sau`
  );
  out = out.replace(
    /\b(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\b/gi,
    (m) => WEEKDAY_VI_BY_EN[m.toLowerCase()] || m
  );
  return out;
}

export const CATEGORY_LABELS = {
  EXAM: "Thi cử",
  PROJECT: "Đồ án",
  ASSIGNMENT: "Bài tập",
  LAB: "Thực hành",
  READING: "Đọc tài liệu",
  HABIT: "Thói quen",
  DEADLINE: "Công việc",
  ACADEMIC_CLASS: "Lớp học",
  MEAL: "Bữa ăn",
  WORK: "Làm thêm",
  MEETING: "Họp / CLB",
  DISRUPTION: "Lịch bận cố định",
  DISRUPTION_EVENT: "Lịch bận cố định",
  OTHER: "Khác",
};

export const PRIORITY_LABELS = {
  5: "5 · Khẩn cấp nhất",
  4: "4 · Cao",
  3: "3 · Trung bình",
  2: "2 · Thấp",
  1: "1 · Rất thấp",
};

export const LOAD_LABELS = {
  3: "L3 · Tập trung sâu",
  2: "L2 · Trung bình",
  1: "L1 · Nhẹ",
};

export const USER_LOAD_LABELS = {
  3: "Tập trung sâu",
  2: "Mức vừa",
  1: "Nhẹ nhàng",
};

export const WINDOW_LABELS = {
  ANYTIME: "Bất kỳ",
  MORNING: "Sáng (06–12h)",
  AFTERNOON: "Chiều (12–18h)",
  EVENING: "Tối (18–23h)",
};

export const FOCUS_PROFILES = {
  MORNING: { label: "Sáng (Early Bird)", peak: "Peak 06:00–12:00", curve: [3, 2, 1, 1] },
  AFTERNOON: { label: "Chiều", peak: "Peak 12:00–18:00", curve: [2, 3, 1, 1] },
  EVENING: { label: "Tối (Night Owl)", peak: "Peak 18:00–24:00", curve: [1, 2, 3, 2] },
  BALANCED: { label: "Cân bằng", peak: "Peak 06:00–12:00, ổn định chiều/tối", curve: [3, 2, 2, 1] },
};

export function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function parseWeekStartDate(isoStr) {
  const m = String(isoStr || "2026-11-02").match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (!m) return new Date(2026, 10, 2);
  return new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
}

export function addDays(baseDate, days) {
  const d = new Date(baseDate.getTime());
  d.setDate(d.getDate() + days);
  return d;
}

export function fmtDDMM(dateObj) {
  const dd = String(dateObj.getDate()).padStart(2, "0");
  const mm = String(dateObj.getMonth() + 1).padStart(2, "0");
  return `${dd}/${mm}`;
}

export function fmtDDMMYYYY(dateObj) {
  return `${fmtDDMM(dateObj)}/${dateObj.getFullYear()}`;
}

export function fmtISODate(dateObj) {
  const yyyy = dateObj.getFullYear();
  const mm = String(dateObj.getMonth() + 1).padStart(2, "0");
  const dd = String(dateObj.getDate()).padStart(2, "0");
  return `${yyyy}-${mm}-${dd}`;
}

export function parseHHMMToMin(hhmm) {
  const parts = String(hhmm || "00:00").split(":");
  const h = Math.max(0, Math.min(24, Number(parts[0]) || 0));
  const m = Math.max(0, Math.min(59, Number(parts[1]) || 0));
  return h * 60 + m;
}

export function minToHHMM(totalMin) {
  const clamped = Math.max(0, Math.min(1440, Math.round(totalMin)));
  const h = Math.floor(clamped / 60);
  const m = clamped % 60;
  return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}`;
}

export function slotToDayIndex(slot) {
  return Math.floor(Number(slot || 0) / 96);
}

export function slotToMinuteInDay(slot) {
  return (Number(slot || 0) % 96) * 15;
}

export function formatLocalIsoWithOffset(dt = new Date()) {
  const yyyy = dt.getFullYear();
  const mm = String(dt.getMonth() + 1).padStart(2, "0");
  const dd = String(dt.getDate()).padStart(2, "0");
  const hh = String(dt.getHours()).padStart(2, "0");
  const min = String(dt.getMinutes()).padStart(2, "0");
  const tzMin = -dt.getTimezoneOffset();
  const sign = tzMin >= 0 ? "+" : "-";
  const absMin = Math.abs(tzMin);
  const tzH = String(Math.floor(absMin / 60)).padStart(2, "0");
  const tzM = String(absMin % 60).padStart(2, "0");
  return `${yyyy}-${mm}-${dd}T${hh}:${min}:00${sign}${tzH}:${tzM}`;
}

export function getCurrentRealWeekAnchors(dt = new Date()) {
  const diffToMon = (dt.getDay() + 6) % 7;
  const mon = new Date(dt.getFullYear(), dt.getMonth(), dt.getDate() - diffToMon, 0, 0, 0, 0);
  return {
    planning_week_start: formatLocalIsoWithOffset(mon),
    now: formatLocalIsoWithOffset(dt),
    todayDayIdx: diffToMon,
  };
}

export function resolveNowExactMinute(commitments) {
  const nowStr = commitments?.now;
  if (nowStr) {
    const isoMatch = String(nowStr).match(/^(\d{4})-(\d{2})-(\d{2})[T ](\d{1,2}):(\d{2})/);
    if (isoMatch) {
      return Math.max(0, Math.min(1439, Number(isoMatch[4]) * 60 + Number(isoMatch[5])));
    }
    const dayMatch = String(nowStr).match(/^(Next\s+)?([A-Za-z]+)\s+(\d{1,2}):(\d{2})/i);
    if (dayMatch) {
      return Math.max(0, Math.min(1439, Number(dayMatch[3]) * 60 + Number(dayMatch[4])));
    }
  }
  return slotToMinuteInDay(resolveNowSlot(commitments));
}

/**
 * Return the signed, UNCLAMPED integer day offset of `commitments.now` relative to
 * `commitments.planning_week_start` (0 = Monday of planning week, < 0 = before planning week,
 * >= horizonDays = after planning week). Uses local calendar dates (UTC-midnight math)
 * so DST transitions never shift the day index by 1.
 */
export function resolveNowDayOffset(commitments) {
  const nowStr = commitments?.now;
  if (!nowStr) return null;
  const ws = parseWeekStartDate(commitments?.planning_week_start);

  const isoMatch = String(nowStr).match(/^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{1,2}):(\d{2}))?/);
  if (isoMatch) {
    const wsUtc = Date.UTC(ws.getFullYear(), ws.getMonth(), ws.getDate());
    const nowUtc = Date.UTC(Number(isoMatch[1]), Number(isoMatch[2]) - 1, Number(isoMatch[3]));
    return Math.round((nowUtc - wsUtc) / 86400000);
  }

  const dayMatch = String(nowStr).match(/^(Next\s+)?([A-Za-z]+)\s+(\d{1,2}):(\d{2})/i);
  if (dayMatch) {
    const isNext = Boolean(dayMatch[1]);
    const dayIdx = WEEKDAYS_EN.findIndex((w) => w.toLowerCase() === dayMatch[2].toLowerCase());
    if (dayIdx >= 0) return dayIdx + (isNext ? 7 : 0);
  }
  return null;
}

export function resolveNowSlot(commitments) {
  const nowStr = commitments?.now;
  if (!nowStr) return 0;
  const ws = parseWeekStartDate(commitments?.planning_week_start);

  // Try ISO string YYYY-MM-DDTHH:MM
  const isoMatch = String(nowStr).match(/^(\d{4})-(\d{2})-(\d{2})[T ](\d{1,2}):(\d{2})/);
  if (isoMatch) {
    const dayOffset = resolveNowDayOffset(commitments);
    const mins = Number(isoMatch[4]) * 60 + Number(isoMatch[5]);
    const totalMin = (dayOffset ?? 0) * 1440 + mins;
    return Math.max(0, Math.floor(totalMin / 15));
  }

  // Try "Monday 09:00"
  const dayMatch = String(nowStr).match(/^(Next\s+)?([A-Za-z]+)\s+(\d{1,2}):(\d{2})/i);
  if (dayMatch) {
    const isNext = Boolean(dayMatch[1]);
    const dayIdx = WEEKDAYS_EN.findIndex((w) => w.toLowerCase() === dayMatch[2].toLowerCase());
    if (dayIdx >= 0) {
      const totalDay = dayIdx + (isNext ? 7 : 0);
      const mins = Number(dayMatch[3]) * 60 + Number(dayMatch[4]);
      return totalDay * 96 + Math.floor(mins / 15);
    }
  }
  return 0;
}

export function getEnergyForHour(focusPrefOrCommitments, hour) {
  const h = (((Number(hour) || 0) % 24) + 24) % 24;
  if (focusPrefOrCommitments && typeof focusPrefOrCommitments === "object") {
    const ep = focusPrefOrCommitments.energy_profile;
    if (ep && typeof ep === "object") {
      if (ep.hourly_levels && ep.hourly_levels[h] != null) {
        return Math.max(1, Math.min(3, Number(ep.hourly_levels[h]) || 2));
      }
      if (h >= 6 && h < 12 && ep.morning_level != null) return Math.max(1, Math.min(3, Number(ep.morning_level)));
      if (h >= 12 && h < 18 && ep.afternoon_level != null) return Math.max(1, Math.min(3, Number(ep.afternoon_level)));
      if (h >= 18 && h < 24 && ep.evening_level != null) return Math.max(1, Math.min(3, Number(ep.evening_level)));
      if (h < 6 && ep.night_level != null) return Math.max(1, Math.min(3, Number(ep.night_level)));
    }
    return getEnergyForHour(focusPrefOrCommitments.focus_preference, h);
  }
  const key = String(focusPrefOrCommitments || "BALANCED").toUpperCase();
  const profile = FOCUS_PROFILES[key] || FOCUS_PROFILES.BALANCED;
  const [m, a, e, n] = profile.curve;
  if (h >= 6 && h < 12) return m;
  if (h >= 12 && h < 18) return a;
  if (h >= 18 && h < 24) return e;
  return n;
}

export function getVerdictBadge(verdict) {
  switch (verdict) {
    case "HIGH_PRODUCTIVITY":
      return { short: "HIGH", label: "HIGH_PRODUCTIVITY", cls: "badge-ok", dot: "ok" };
    case "FEASIBLE_BUT_LOW_PRODUCTIVITY":
      return { short: "LOW", label: "LOW_PRODUCTIVITY", cls: "badge-warn", dot: "warn" };
    case "OVERLOAD_TRIAGE":
      return { short: "OVLD", label: "OVERLOAD_TRIAGE", cls: "badge-info", dot: "info" };
    case "SUBOPTIMAL_ALGORITHM_FAILURE":
      return { short: "SUBOPT", label: "SUBOPTIMAL", cls: "badge-danger", dot: "danger" };
    case "INVALID":
      return { short: "INV", label: "INVALID", cls: "badge-danger", dot: "danger" };
    default:
      return { short: "—", label: verdict || "Chưa chấm", cls: "badge-neutral", dot: "" };
  }
}

/**
 * Normalize any evaluation payload into the full Testing_System EvaluationReport shape
 * the UI reads (`p1_value_timeliness`, `p4_robustness_stability.shock_results`, `d1_icee_critiques`).
 *  - Full report (from /api/benchmark-all `evaluation`) → returned as-is.
 *  - Compact v2.1 health (from /api/plan `health_v21` or /api/evaluate) → mapped.
 *  - `{available:false}` / empty → null.
 */
export function normalizeEvaluation(rep) {
  if (!rep || typeof rep !== "object") return null;
  if (rep.p1_value_timeliness || rep.d1_icee_critiques) return rep;
  if (rep.available === false || !rep.verdict) return null;
  const p = rep.pillars || {};
  const p4 = p.p4 || {};
  return {
    ...rep,
    p1_value_timeliness: { ...(p.p1 || {}) },
    p2_cognitive_biology: { ...(p.p2 || {}) },
    p3_sustainable_pacing: { ...(p.p3 || {}) },
    p4_robustness_stability: {
      ...p4,
      shock_results: [
        { shock_pct: 25, survived_priority_pct: p4.shock_25_pct ?? 100 },
        { shock_pct: 50, survived_priority_pct: p4.shock_50_pct ?? 100 },
      ],
    },
    d1_icee_critiques: rep.top_critiques || [],
  };
}

export function expandFixedEventsForDay(fixedEvents, dayIdx) {
  const safeIdx = Number.isFinite(Number(dayIdx)) ? Number(dayIdx) : 0;
  const weekdayEn = WEEKDAYS_EN[((safeIdx % 7) + 7) % 7];
  const isNextWeek = safeIdx >= 7;
  const matchToken = (token) => {
    const raw = String(token || "").trim().toLowerCase();
    if (!raw) return false;
    if (raw === "all") return true;
    if (raw.startsWith("next ")) {
      return isNextWeek && raw === `next ${weekdayEn.toLowerCase()}`;
    }
    return raw === weekdayEn.toLowerCase();
  };
  const out = [];
  for (const ev of fixedEvents || []) {
    const isOneOffDisruption = ["DISRUPTION", "DISRUPTION_EVENT"].includes(String(ev.category || "").toUpperCase());
    const matchEvToken = (token) => {
      const raw = String(token || "").trim().toLowerCase();
      if (!raw) return false;
      if (isOneOffDisruption && isNextWeek && !raw.startsWith("next ")) {
        return false;
      }
      return matchToken(raw);
    };
    const rawDays = ev.day_of_week;
    let matches = false;
    if (Array.isArray(rawDays)) {
      matches = rawDays.some(matchEvToken);
    } else {
      const s = String(rawDays || "").trim();
      matches = s.includes(",") ? s.split(",").some(matchEvToken) : matchEvToken(s);
    }
    if (!matches) continue;
    const startMin = parseHHMMToMin(ev.start_time);
    const endMin = parseHHMMToMin(ev.end_time);
    if (endMin > startMin) {
      out.push({
        ...ev,
        startMin,
        endMin,
        durationMin: endMin - startMin,
      });
    }
  }
  out.sort((a, b) => a.startMin - b.startMin);
  return out;
}

export function getSleepSegmentsForDay(sleepSchedule) {
  const startMin = parseHHMMToMin(sleepSchedule?.daily_start_time || "23:30");
  const endMin = parseHHMMToMin(sleepSchedule?.daily_end_time || "06:30");
  if (startMin > endMin) {
    // Overnight sleep: 00:00..endMin and startMin..24:00
    return [
      { startMin: 0, endMin, label: `Ngủ (00:00–${minToHHMM(endMin)})` },
      { startMin, endMin: 1440, label: `Ngủ (${minToHHMM(startMin)}–24:00)` },
    ];
  }
  if (endMin > startMin) {
    return [{ startMin, endMin, label: `Ngủ (${minToHHMM(startMin)}–${minToHHMM(endMin)})` }];
  }
  return [];
}

export function getWakeBufferSegmentsForDay(sleepSchedule) {
  const endMin = parseHHMMToMin(sleepSchedule?.daily_end_time || "06:30");
  const rawBuf = sleepSchedule?.wake_up_buffer_min;
  const bufMin =
    rawBuf !== undefined && rawBuf !== null && Number.isFinite(Number(rawBuf))
      ? Math.max(0, Math.round(Number(rawBuf)))
      : 15;
  if (bufMin <= 0) return [];
  const startMin = ((endMin % 1440) + 1440) % 1440;
  const rawEnd = startMin + bufMin;
  if (rawEnd <= 1440) {
    return [
      {
        startMin,
        endMin: rawEnd,
        label: `Nghỉ sau thức dậy (${minToHHMM(startMin)}–${minToHHMM(rawEnd)})`,
        shortLabel: `Nghỉ sau thức dậy · ${bufMin}p`,
      },
    ];
  }
  const rem = rawEnd - 1440;
  return [
    {
      startMin,
      endMin: 1440,
      label: `Nghỉ sau thức dậy (${minToHHMM(startMin)}–24:00)`,
      shortLabel: `Nghỉ sau thức dậy · ${1440 - startMin}p`,
    },
    {
      startMin: 0,
      endMin: rem,
      label: `Nghỉ sau thức dậy (00:00–${minToHHMM(rem)})`,
      shortLabel: `Nghỉ sau thức dậy · ${rem}p`,
    },
  ];
}

export function computeSleepHours(startHHMM, endHHMM) {
  const s = parseHHMMToMin(startHHMM);
  const e = parseHHMMToMin(endHHMM);
  const mins = s > e ? 1440 - s + e : Math.max(0, e - s);
  return +(mins / 60).toFixed(2);
}

/**
 * Compute visible [startHour, endHour) integer hour window for the timeline calendar.
 * Strips hours completely inside `sleep_schedule` when `hideSleepHours` is true,
 * while preserving any partial-hour awake boundary and never clipping placed events.
 */
export function computeVisibleCalendarHourRange(sleepSchedule, hideSleepHours, extraOccupiedRanges = []) {
  if (!hideSleepHours) {
    return { startHour: 0, endHour: 24 };
  }
  const segs = getSleepSegmentsForDay(sleepSchedule);
  const isFullHourSleep = (h) => {
    const hStart = h * 60;
    const hEnd = (h + 1) * 60;
    return segs.some((seg) => seg.startMin <= hStart && seg.endMin >= hEnd);
  };

  let startHour = 0;
  let endHour = 24;

  // Trim contiguous leading sleep hours from midnight (e.g. 23:30–06:30 -> 6, 22:00–05:00 -> 5, 00:00–07:00 -> 7)
  while (startHour < 23 && isFullHourSleep(startHour)) {
    startHour += 1;
  }
  // Handle sleep starting shortly after midnight (e.g. 01:00–08:00 -> hide 00:00–08:00 unless events sit before sleep)
  if (startHour === 0 && segs.length > 0) {
    const morningSeg = segs.find((seg) => seg.startMin > 0 && seg.startMin <= 240 && seg.endMin <= 14 * 60);
    if (morningSeg) {
      const hasOccupiedBefore = (extraOccupiedRanges || []).some(
        (r) =>
          Number.isFinite(r?.startMin) &&
          Number.isFinite(r?.endMin) &&
          r.startMin < morningSeg.startMin &&
          r.endMin > 0
      );
      if (!hasOccupiedBefore) {
        startHour = Math.max(startHour, Math.min(23, Math.floor(morningSeg.endMin / 60)));
      }
    }
  }

  // Trim contiguous trailing sleep hours back from 24:00 (e.g. 22:00–05:00 -> 22, 22:30–05:30 -> 23)
  while (endHour > startHour + 1 && isFullHourSleep(endHour - 1)) {
    endHour -= 1;
  }

  // Never clip actual scheduled study blocks or fixed events outside sleep-trimmed bounds
  for (const r of extraOccupiedRanges || []) {
    if (!r || !Number.isFinite(r.startMin) || !Number.isFinite(r.endMin) || r.endMin <= r.startMin) continue;
    startHour = Math.min(startHour, Math.max(0, Math.floor(r.startMin / 60)));
    endHour = Math.max(endHour, Math.min(24, Math.ceil(r.endMin / 60)));
  }

  if (endHour <= startHour) {
    return { startHour: 0, endHour: 24 };
  }
  return { startHour, endHour };
}

export function formatDeadlineCountdown(deadlineSlot, nowSlot) {
  if (deadlineSlot == null) return "Không giới hạn hạn nộp";
  const diffMin = (deadlineSlot - nowSlot) * 15;
  if (diffMin <= 0) return "Đã tới hạn";
  const days = Math.floor(diffMin / 1440);
  const hours = Math.floor((diffMin % 1440) / 60);
  if (days > 0) return `Còn ${days} ngày ${hours} giờ`;
  return `Còn ${hours} giờ ${diffMin % 60} phút`;
}

export function formatMinutesLabel(min) {
  const m = Math.round(Number(min || 0));
  if (m < 60) return `${m}p`;
  const h = Math.floor(m / 60);
  const rem = m % 60;
  return rem ? `${h}h${rem}p` : `${h}h`;
}

export function computeBufferPreview(durationMin, cognitiveLoad, profile) {
  const raw = Math.max(15, Number(durationMin) || 60);
  const mode = String(profile?.buffer_mode || "HABIT").toUpperCase();
  let mult = 1.0;
  if (mode === "COGNITIVE_LOAD") {
    mult = Number(cognitiveLoad) === 3 ? Number(profile?.alpha_heavy || 1.35) : Number(profile?.alpha_light || 1.2);
  } else if (mode === "NONE" || mode === "OFF" || mode === "DISABLED" || mode === "NO_BUFFER") {
    mult = 1.0;
  } else if (profile?.estimate_habit === "OFTEN") {
    mult = 1.25;
  } else if (profile?.estimate_habit === "SOMETIMES") {
    mult = 1.1;
  }
  const planned =
    mode === "COGNITIVE_LOAD"
      ? Math.ceil((raw * mult) / 15) * 15
      : Math.max(Math.ceil(raw / 15) * 15, Math.round((raw * mult) / 15) * 15);
  return { raw, mult, planned };
}

export function dateAndTimeToDeadlineDay(dateStr, weekStartIso) {
  if (!dateStr) return null;
  const ws = parseWeekStartDate(weekStartIso);
  const target = parseWeekStartDate(dateStr);
  const diffDays = Math.round((target.getTime() - ws.getTime()) / 86400000);
  if (diffDays >= 0 && diffDays < 7) {
    return WEEKDAYS_EN[diffDays];
  }
  if (diffDays >= 7 && diffDays < 14) {
    return `Next ${WEEKDAYS_EN[diffDays - 7]}`;
  }
  return null;
}

export function truncateMiddleFilename(filename, maxLen = 24, headLen = 9, tailLen = 9) {
  const full = String(filename || "attachment").trim() || "attachment";
  if (full.length <= maxLen) return full;
  const effHead = Math.max(3, Number(headLen) || 9);
  const effTail = Math.max(4, Number(tailLen) || 9);
  if (full.length <= effHead + effTail + 1) return full;
  return `${full.slice(0, effHead)}…${full.slice(-effTail)}`;
}

export function getAttachmentTypeMeta(filename) {
  const lower = String(filename || "").trim().toLowerCase();
  if (lower.endsWith(".pdf")) {
    return { ext: "PDF", cls: "att-type-pdf", label: "Tài liệu PDF", glyph: "📕" };
  }
  if (lower.endsWith(".md") || lower.endsWith(".markdown")) {
    return { ext: "MD", cls: "att-type-md", label: "Markdown", glyph: "📘" };
  }
  if (lower.endsWith(".txt")) {
    return { ext: "TXT", cls: "att-type-txt", label: "Văn bản TXT", glyph: "📝" };
  }
  if (lower.endsWith(".ics")) {
    return { ext: "ICS", cls: "att-type-ics", label: "Lịch ICS", glyph: "📅" };
  }
  return { ext: "FILE", cls: "att-type-file", label: "Tệp đính kèm", glyph: "📎" };
}

export function renderAttachmentBoxHtml(
  att,
  { removeAttr = "", removeVal = "", subtitle = "", compact = false } = {}
) {
  const fullName = String(
    typeof att === "string" ? att : att?.filename || att?.name || "attachment"
  ).trim() || "attachment";
  const meta = getAttachmentTypeMeta(fullName);
  const shortName = truncateMiddleFilename(fullName, compact ? 20 : 24, compact ? 7 : 9, compact ? 8 : 9);
  const subText = subtitle || (typeof att === "object" && (att?.step_title || att?.doc_title)) || meta.label;
  const removeBtn = removeAttr
    ? `<button type="button" class="att-file-remove" ${removeAttr}="${esc(String(removeVal))}" aria-label="Bỏ tệp ${esc(fullName)}">✕</button>`
    : "";

  return `
    <div class="att-file-card${compact ? " is-compact" : ""}" title="${esc(fullName)}">
      <div class="att-file-badge ${meta.cls}" aria-hidden="true">
        <span class="att-file-badge-ext">${esc(meta.ext)}</span>
      </div>
      <div class="att-file-info">
        <span class="att-file-name">${esc(shortName)}</span>
        <span class="att-file-sub">${esc(subText)}</span>
      </div>
      ${removeBtn}
    </div>`;
}


export function mergeImportedIcsItems(
  existingFixed = [],
  existingTasks = [],
  importedFixed = [],
  importedTasks = [],
  existingPinned = [],
  importedPinned = []
) {
  const baseFixed = Array.isArray(existingFixed) ? [...existingFixed] : [];
  const baseTasks = Array.isArray(existingTasks) ? [...existingTasks] : [];
  const basePinned = Array.isArray(existingPinned) ? [...existingPinned] : [];

  const canonDays = (daySpec) => {
    const raw = Array.isArray(daySpec) ? daySpec : String(daySpec || "").split(",");
    const toks = raw.map((d) => String(d || "").trim().toLowerCase()).filter(Boolean);
    if (toks.length === 1 && toks[0] === "all") {
      return WEEKDAYS_EN.map((d) => d.toLowerCase()).sort().join(",");
    }
    return toks.sort().join(",");
  };
  const fixedSig = (ev) =>
    `${String(ev?.title || "").trim().toLowerCase()}|${String(ev?.start_time || "").trim()}|${String(ev?.end_time || "").trim()}|${canonDays(ev?.day_of_week)}`;
  const taskSig = (t) =>
    `${String(t?.title || "").trim().toLowerCase()}|${t?.due ? String(t.due).trim() : `${String(t?.deadline_day || "").trim().toLowerCase()}@${String(t?.deadline_time || "23:59").trim()}`}`;

  const seenFixedSigs = new Set(baseFixed.map(fixedSig));
  const usedFixedIds = new Set(baseFixed.map((e) => String(e?.event_id || "")).filter(Boolean));
  const existingTaskIdBySig = new Map();
  for (const t of baseTasks) {
    const sig = taskSig(t);
    if (!existingTaskIdBySig.has(sig) && t?.task_id) {
      existingTaskIdBySig.set(sig, String(t.task_id));
    }
  }
  const seenTaskSigs = new Set(baseTasks.map(taskSig));
  const usedTaskIds = new Set(baseTasks.map((t) => String(t?.task_id || "")).filter(Boolean));
  const taskIdMap = new Map();

  const nextUniqueId = (rawId, usedSet, fallbackPrefix) => {
    const base = String(rawId || `${fallbackPrefix}_${usedSet.size + 1}`).trim() || `${fallbackPrefix}_1`;
    if (!usedSet.has(base)) {
      usedSet.add(base);
      return base;
    }
    let idx = 2;
    while (usedSet.has(`${base}_${idx}`)) idx += 1;
    const candidate = `${base}_${idx}`;
    usedSet.add(candidate);
    return candidate;
  };

  let addedFixedCount = 0;
  let skippedFixedCount = 0;
  for (const ev of importedFixed || []) {
    if (!ev || typeof ev !== "object") continue;
    const sig = fixedSig(ev);
    if (seenFixedSigs.has(sig)) {
      skippedFixedCount += 1;
      continue;
    }
    seenFixedSigs.add(sig);
    const eid = nextUniqueId(ev.event_id, usedFixedIds, "ICS_EV");
    baseFixed.push({ ...ev, event_id: eid });
    addedFixedCount += 1;
  }

  let addedTaskCount = 0;
  let skippedTaskCount = 0;
  for (const t of importedTasks || []) {
    if (!t || typeof t !== "object") continue;
    const sig = taskSig(t);
    const origId = String(t.task_id || "");
    if (seenTaskSigs.has(sig)) {
      if (origId && existingTaskIdBySig.has(sig)) {
        taskIdMap.set(origId, existingTaskIdBySig.get(sig));
      }
      skippedTaskCount += 1;
      continue;
    }
    seenTaskSigs.add(sig);
    const tid = nextUniqueId(t.task_id, usedTaskIds, "ICS_T");
    existingTaskIdBySig.set(sig, tid);
    if (origId) taskIdMap.set(origId, tid);
    baseTasks.push({ ...t, task_id: tid });
    addedTaskCount += 1;
  }

  const seenPinKeys = new Set(
    basePinned.map((p) => `${String(p?.task_id || "")}|${Number(p?.chunk_index || p?.part || 1)}`)
  );
  const seenPinSlots = new Set(
    basePinned
      .filter((p) => p?.start_slot != null && p?.end_slot != null)
      .map((p) => `${p.start_slot}-${p.end_slot}`)
  );
  let addedPinnedCount = 0;
  let skippedPinnedCount = 0;
  for (const pb of importedPinned || []) {
    if (!pb || typeof pb !== "object") continue;
    const origTid = String(pb.task_id || "");
    const mappedTid = taskIdMap.get(origTid) || origTid;
    const chunkIdx = Math.max(1, Number(pb.chunk_index || pb.part || 1));
    const pinKey = `${mappedTid}|${chunkIdx}`;
    const slotKey =
      pb.start_slot != null && pb.end_slot != null ? `${pb.start_slot}-${pb.end_slot}` : "";
    if (seenPinKeys.has(pinKey) || (slotKey && seenPinSlots.has(slotKey))) {
      skippedPinnedCount += 1;
      continue;
    }
    seenPinKeys.add(pinKey);
    if (slotKey) seenPinSlots.add(slotKey);
    const mappedBlockId =
      mappedTid === origTid && pb.block_id ? String(pb.block_id) : `${mappedTid}_P${chunkIdx}`;
    basePinned.push({
      ...pb,
      task_id: mappedTid,
      block_id: mappedBlockId,
      chunk_index: chunkIdx,
      part: chunkIdx,
      state: "PINNED",
    });
    addedPinnedCount += 1;
  }

  return {
    fixedEvents: baseFixed,
    tasks: baseTasks,
    pinnedBlocks: basePinned,
    addedFixedCount,
    addedTaskCount,
    addedPinnedCount,
    skippedFixedCount,
    skippedTaskCount,
    skippedPinnedCount,
  };
}
