/**
 * Biorhythm Tab ("Nhịp Sinh Học") — Clean Separated Human-Language Layout:
 *   - Card 1 (Standalone): Bài Trắc Nghiệm Khám Phá Bản Thân (opens elevated 1-by-1 Spotlight Modal)
 *   - Card 2 (Standalone, visually separated): Bảng Tổng Kết Gu Học Tập & Thói Quen Của Bạn (100% everyday language)
 *   - Card 3: Biểu đồ Nhịp Năng Lượng Trong Ngày (24h wave)
 */

import { api } from "./api.js";
import { state } from "./state.js";
import {
  FOCUS_PROFILES,
  WINDOW_LABELS,
  computeSleepHours,
  esc,
  getEnergyForHour,
  getSleepSegmentsForDay,
  humanizeWeekdaysVi,
  parseHHMMToMin,
} from "./utils.js";

const ICONS = {
  leaf: `<svg class="bio-ico" viewBox="0 0 24 24"><path d="M11 20A7 7 0 0 1 9.8 6.1C15.5 5 17 4.48 19 2c1 2 2 4.18 2 8 0 5.5-4.78 10-10 10Z"/><path d="M2 21c0-3 1.85-5.36 5.08-6C9.5 14.52 12 13 13 12"/></svg>`,
  calendar: `<svg class="bio-ico" viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/></svg>`,
  moon: `<svg class="bio-ico" viewBox="0 0 24 24"><path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/></svg>`,
  spark: `<svg class="bio-ico" viewBox="0 0 24 24"><path d="M13 2 3 14h9l-1 8 10-12h-9l1-8z"/></svg>`,
  utensils: `<svg class="bio-ico" viewBox="0 0 24 24"><path d="M3 2v7c0 1.1.9 2 2 2h4a2 2 0 0 0 2-2V2M7 2v20M21 15V2a5 5 0 0 0-5 5v6c0 1.1.9 2 2 2h3Zm0 0v7"/></svg>`,
  repeat: `<svg class="bio-ico" viewBox="0 0 24 24"><path d="m17 2 4 4-4 4"/><path d="M3 11v-1a4 4 0 0 1 4-4h14M7 22l-4-4 4-4"/><path d="M21 13v1a4 4 0 0 1-4 4H3"/></svg>`,
};

const CHRONOTYPE_HUMAN = {
  MORNING: "Tỉnh táo buổi sáng",
  AFTERNOON: "Tỉnh táo buổi chiều",
  EVENING: "Hợp học buổi tối",
  BALANCED: "Năng lượng đều",
};

const WAVE_ZONES = [
  { key: "night_level", label: "Đêm", startMin: 0, endMin: 360, sampleHour: 2 },
  { key: "morning_level", label: "Sáng", startMin: 360, endMin: 720, sampleHour: 9 },
  { key: "afternoon_level", label: "Chiều", startMin: 720, endMin: 1080, sampleHour: 15 },
  { key: "evening_level", label: "Tối", startMin: 1080, endMin: 1440, sampleHour: 20 },
];

export const BIO_QUIZ_QUESTIONS = [
  {
    id: "q1_peak_window",
    q: "Buổi nào bạn dễ tập trung học nhất?",
    opts: [
      { val: "MORNING", label: "🌅 Buổi sáng sớm" },
      { val: "AFTERNOON", label: "☀️ Buổi trưa – chiều" },
      { val: "EVENING", label: "🌙 Buổi tối yên tĩnh" },
      { val: "BALANCED", label: "⚖️ Đều cả ngày" },
    ],
  },
  {
    id: "q2_focus_stamina",
    q: "Mỗi lần ngồi học, bạn thích học liền bao lâu rồi nghỉ?",
    opts: [
      { val: "LIGHT", label: "🍃 30 – 45 phút" },
      { val: "BALANCED", label: "🎯 Khoảng 1 tiếng" },
      { val: "FLOW", label: "🔥 1.5 – 2 tiếng liền mạch" },
    ],
  },
  {
    id: "q3_estimate_habit",
    q: "Bài tự nhẩm 1 tiếng thường mất thực tế bao lâu?",
    opts: [
      { val: "RARELY", label: "⏱️ Đúng 1 tiếng" },
      { val: "SOMETIMES", label: "⏳ Khoảng 1 tiếng 15 phút" },
      { val: "OFTEN", label: "🛋️ Tầm 1 tiếng rưỡi" },
    ],
  },
  {
    id: "q4_post_class_recovery",
    q: "Sau giờ học cố định, bạn muốn nghỉ thế nào?",
    opts: [
      { val: "SHORT_BREAK", label: "⚡ Nghỉ ngắn rồi học tiếp" },
      { val: "MODERATE_BREAK", label: "☕ Nghỉ thư giãn thoải mái" },
      { val: "SEPARATE_SESSION", label: "🌿 Để sang hẳn buổi khác" },
    ],
  },
  {
    id: "q5_pacing_style",
    q: "Có bài hạn cuối tuần, bạn thích làm kiểu nào?",
    opts: [
      { val: "EARLY_FINISH", label: "🏁 Làm gọn từ đầu tuần" },
      { val: "EVEN_SPREAD", label: "📊 Chia đều mỗi ngày một ít" },
      { val: "DEADLINE_DRIVEN", label: "🚀 Gần hạn mới dồn sức" },
    ],
  },
  {
    id: "q6_late_evening_energy",
    q: "Sau 21h30 tối, bạn thường thấy thế nào?",
    opts: [
      { val: "LOW", label: "😴 Muốn nghỉ sớm" },
      { val: "MEDIUM", label: "📖 Làm việc nhẹ được" },
      { val: "HIGH", label: "🦉 Rất tỉnh táo" },
    ],
  },
];

const HABIT_COGNITIVE_ALPHAS = {
  RARELY: { light: 1.0, heavy: 1.0 },
  SOMETIMES: { light: 1.15, heavy: 1.25 },
  OFTEN: { light: 1.25, heavy: 1.5 },
};

const PACING_LABELS = {
  EARLY_FINISH: "Xong sớm đầu tuần",
  EVEN_SPREAD: "Chia đều mỗi ngày",
  DEADLINE_DRIVEN: "Tăng tốc gần hạn",
};

const RECOVERY_LABELS = {
  SHORT_BREAK: "Nghỉ ngắn rồi học",
  MODERATE_BREAK: "Nghỉ thoải mái",
  SEPARATE_SESSION: "Tách sang buổi khác",
};

const LATE_ENERGY_LABELS = {
  LOW: "Muốn nghỉ sớm",
  MEDIUM: "Làm việc nhẹ",
  HIGH: "Rất tỉnh táo",
};

function _snap15(m) {
  return Math.max(15, Math.round(Number(m || 60) / 15) * 15);
}

function _buildLiveHumanSummary(comm) {
  const focus = String(comm?.focus_preference || "BALANCED").toUpperCase();
  const bioMeta = comm?.bio_quiz_meta || {};
  const mLvl = getEnergyForHour(comm, 9);
  const aLvl = getEnergyForHour(comm, 15);
  const eLvl = getEnergyForHour(comm, 20);
  const nLvl = getEnergyForHour(comm, 2);
  const toPct = (lvl, bonus = 0) => Math.min(96, ({ 1: 42, 2: 68, 3: 90 }[lvl] || 68) + bonus);
  const bars = [
    { label_vi: "Buổi sáng", pct: toPct(mLvl, focus === "MORNING" ? 4 : 0) },
    { label_vi: "Buổi trưa – chiều", pct: toPct(aLvl, focus === "AFTERNOON" ? 4 : 0) },
    { label_vi: "Buổi tối", pct: toPct(eLvl, focus === "EVENING" ? 4 : 0) },
    { label_vi: "Đêm muộn", pct: toPct(nLvl, nLvl === 1 ? -6 : 0) },
  ];
  const top = [...bars].sort((a, b) => b.pct - a.pct)[0];
  const rhythm = String(comm?.default_work_rhythm || bioMeta.work_rhythm || "BALANCED").toUpperCase();
  const rhythmTitle =
    rhythm === "LIGHT"
      ? "30–45 phút / ca"
      : rhythm === "FLOW"
        ? "1.5–2 tiếng liền mạch"
        : "~1 tiếng / ca";

  const est = String(comm?.estimate_habit || "SOMETIMES").toUpperCase();
  const bufMode = String(comm?.buffer_mode || "HABIT").toUpperCase();
  const habitMult = est === "OFTEN" ? 1.25 : est === "RARELY" ? 1.0 : 1.1;
  const effMult =
    bufMode === "COGNITIVE_LOAD"
      ? Number(comm?.alpha_heavy ?? (HABIT_COGNITIVE_ALPHAS[est]?.heavy || 1.35))
      : habitMult;
  const extraPct = Math.max(0, Math.round((effMult - 1.0) * 100));
  const ex60 = _snap15(60 * effMult);
  const ex60Str =
    ex60 >= 60 && ex60 % 60 > 0
      ? `${Math.floor(ex60 / 60)} tiếng ${ex60 % 60} phút`
      : ex60 >= 60
        ? `${Math.floor(ex60 / 60)} tiếng`
        : `${ex60} phút`;
  const bufferTitle = extraPct === 0 || ex60 <= 60 ? "1 tiếng → đúng 1 tiếng" : `1 tiếng → dành ${ex60Str}`;

  const pacingKey = String(comm?.pacing_style || bioMeta.pacing_style || "EARLY_FINISH").toUpperCase();
  const recoveryKey = String(comm?.recovery_style || bioMeta.recovery_style || "MODERATE_BREAK").toUpperCase();
  const sleep = comm?.sleep_schedule || { daily_start_time: "23:30", daily_end_time: "06:30" };

  return {
    headline_vi: `Hợp học nhất: ${top.label_vi}`,
    period_mood_bars: bars,
    cards: [
      { icon: "🌟", title_vi: "Khung giờ vàng", value_vi: `${top.label_vi} (${top.pct}%)` },
      { icon: "⏳", title_vi: "Trừ hao thời gian", value_vi: bufferTitle },
      { icon: "🎯", title_vi: "Nhịp mỗi ca", value_vi: rhythmTitle },
      { icon: "🏁", title_vi: "Tiến độ hạn chót", value_vi: PACING_LABELS[pacingKey] || PACING_LABELS.EARLY_FINISH },
      { icon: "☕", title_vi: "Nghỉ sau giờ học", value_vi: RECOVERY_LABELS[recoveryKey] || RECOVERY_LABELS.MODERATE_BREAK },
      { icon: "😴", title_vi: "Giờ ngủ đêm", value_vi: `${sleep.daily_start_time || "23:30"} – ${sleep.daily_end_time || "06:30"}` },
    ],
  };
}

function _build24hWaveSvg(comm, sleep, mealEvents) {
  const W = 960;
  const H = 162;
  const left = 18;
  const right = 942;
  const top = 26;
  const bottom = 126;
  const plotW = right - left;
  const plotH = bottom - top;
  const minToX = (m) => +(left + (Math.max(0, Math.min(1440, m)) / 1440) * plotW).toFixed(1);
  const valToY = (v) => +(bottom - ((v - 0.15) / 3.05) * plotH).toFixed(1);

  const sleepSegs = getSleepSegmentsForDay(sleep);
  const isSleepMin = (m) => {
    const wrapped = ((m % 1440) + 1440) % 1440;
    return sleepSegs.some((seg) => wrapped >= seg.startMin && wrapped < seg.endMin);
  };

  let vals = Array.from({ length: 49 }, (_, i) => {
    const m = i * 30;
    if (isSleepMin(m)) return 0.28;
    const h = Math.floor((m % 1440) / 60);
    return getEnergyForHour(comm, h);
  });
  for (let pass = 0; pass < 2; pass++) {
    vals = vals.map((v, i) => {
      if (i === 0 || i === vals.length - 1) return v;
      return 0.25 * vals[i - 1] + 0.5 * v + 0.25 * vals[i + 1];
    });
  }

  const pts = vals.map((v, i) => [minToX(i * 30), valToY(v)]);
  let linePath = `M ${pts[0][0]} ${pts[0][1]}`;
  for (let i = 0; i < pts.length - 1; i++) {
    const [x0, y0] = pts[i];
    const [x1, y1] = pts[i + 1];
    const mx = +((x0 + x1) / 2).toFixed(1);
    linePath += ` C ${mx} ${y0}, ${mx} ${y1}, ${x1} ${y1}`;
  }
  const areaPath = `${linePath} L ${pts[pts.length - 1][0]} ${bottom} L ${pts[0][0]} ${bottom} Z`;

  const sleepBandsHtml = sleepSegs
    .map((seg) => {
      const x1 = minToX(seg.startMin);
      const x2 = minToX(seg.endMin);
      const w = Math.max(4, +(x2 - x1).toFixed(1));
      const showLbl = w >= 60;
      return `
        <rect class="bio-wave-sleep-band" x="${x1}" y="${top}" width="${w}" height="${plotH}" rx="6" />
        ${showLbl ? `<text class="bio-wave-sleep-label" x="${+(x1 + w / 2).toFixed(1)}" y="${top + 15}" text-anchor="middle">Ngủ</text>` : ""}`;
    })
    .join("");

  const zoneHitsHtml = WAVE_ZONES.map((z) => {
    const x1 = minToX(z.startMin);
    const x2 = minToX(z.endMin);
    const curLvl = getEnergyForHour(comm, z.sampleHour);
    const moodWord = curLvl === 3 ? "Rất tỉnh táo" : curLvl === 2 ? "Vừa phải" : "Nghỉ nhẹ";
    return `
      <rect class="bio-wave-period-hit" x="${x1}" y="${top}" width="${+(x2 - x1).toFixed(1)}" height="${plotH}"
        data-wave-period="${z.key}" data-wave-cur="${curLvl}">
        <title>Buổi ${esc(z.label.toLowerCase())}: ${moodWord} — Nhấp để thay đổi</title>
      </rect>
      <text class="bio-wave-zone-label" x="${+((x1 + x2) / 2).toFixed(1)}" y="14" text-anchor="middle">${esc(z.label)}</text>`;
  }).join("");

  const gridLinesHtml = [1, 2, 3]
    .map((lvl) => `<line class="bio-wave-gridline" x1="${left}" y1="${valToY(lvl)}" x2="${right}" y2="${valToY(lvl)}" />`)
    .join("");

  const ticksHtml = [0, 3, 6, 9, 12, 15, 18, 21, 24]
    .map((h) => {
      const x = minToX(h * 60);
      return `<text class="bio-wave-tick" x="${x}" y="${bottom + 18}" text-anchor="middle">${String(h).padStart(2, "0")}h</text>`;
    })
    .join("");

  const mealsHtml = mealEvents
    .map((ev) => {
      const s = parseHHMMToMin(ev.start_time);
      const e = parseHHMMToMin(ev.end_time);
      const mid = (s + e) / 2;
      const cx = minToX(mid);
      const idx = Math.min(48, Math.max(0, Math.round(mid / 30)));
      const cy = pts[idx][1];
      return `
        <g>
          <circle class="bio-wave-meal-dot" cx="${cx}" cy="${cy}" r="5">
            <title>${esc(ev.title)} (${esc(ev.start_time)}–${esc(ev.end_time)})</title>
          </circle>
          <text class="bio-wave-meal-tag" x="${cx}" y="${bottom - 5}" text-anchor="middle">${esc(ev.title)}</text>
        </g>`;
    })
    .join("");

  return `
    <svg class="bio-wave-svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="Biểu đồ nhịp sinh học 24 giờ">
      <defs>
        <linearGradient id="bioWaveGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="var(--p-accent)" stop-opacity="0.30" />
          <stop offset="100%" stop-color="var(--p-accent)" stop-opacity="0.03" />
        </linearGradient>
      </defs>
      ${gridLinesHtml}
      ${sleepBandsHtml}
      <path class="bio-wave-area" d="${areaPath}" fill="url(#bioWaveGrad)" />
      <path class="bio-wave-line" d="${linePath}" />
      ${zoneHitsHtml}
      <line class="bio-wave-axis" x1="${left}" y1="${bottom}" x2="${right}" y2="${bottom}" />
      ${mealsHtml}
      ${ticksHtml}
    </svg>`;
}

export function openBioQuizSpotlightModal(container, callbacks) {
  const modal = document.getElementById("bioQuizSpotlightModal");
  const body = document.getElementById("bioQuizSpotlightBody");
  if (!modal || !body) return;

  const comm = state.commitments || {};
  const hasDoneOnce = Boolean(
    state.bioQuizCompletedOnce || comm?.bio_quiz_meta?.completed || localStorage.getItem("smartschedule_bio_quiz_done")
  );

  let step = 0;
  let busy = false;
  let autoAdvanceTimer = null;
  const runAnswers = {}; // Must answer current question before moving to next!

  const renderStep = () => {
    const total = BIO_QUIZ_QUESTIONS.length;
    const curQ = BIO_QUIZ_QUESTIONS[step];
    const chosenVal = runAnswers[curQ.id] || null;

    const dotsHtml = BIO_QUIZ_QUESTIONS.map((_, i) => {
      const cls = i < step ? "is-done" : i === step ? "is-active" : "";
      return `<div class="quiz-step-dot ${cls}"></div>`;
    }).join("");

    const optsHtml = curQ.opts
      .map((o) => {
        const isChosen = chosenVal === o.val;
        return `
          <button type="button"
                  class="quiz-spotlight-opt ${isChosen ? "is-chosen" : ""}"
                  data-spot-quiz-val="${o.val}">
            <span>${esc(o.label)}</span>
            <span class="quiz-opt-radio">${isChosen ? "✓" : ""}</span>
          </button>`;
      })
      .join("");

    body.innerHTML = `
      <div style="display:flex;flex-direction:column;gap:16px;padding:4px 2px;">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;">
          <span class="badge badge-info" style="font-size:12px;padding:3px 10px;">Câu hỏi ${step + 1} / ${total}</span>
          ${
            hasDoneOnce
              ? `<button type="button" class="btn btn-sm btn-ghost" id="btnBioSkipQuizToEnd">⏭️ Bỏ qua tới bảng tổng kết</button>`
              : `<span style="font-size:12px;color:var(--p-muted);">Hãy chọn điều giống bạn nhất nhé</span>`
          }
        </div>
        <div class="quiz-step-dots">${dotsHtml}</div>
        <div class="quiz-question-box">${esc(curQ.q)}</div>
        <div class="quiz-spotlight-options">${optsHtml}</div>
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding-top:6px;">
          <button type="button" class="btn" id="btnSpotQuizPrev" ${step === 0 || busy ? "disabled" : ""}>← Quay lại</button>
          ${
            step < total - 1
              ? `<button type="button" class="btn btn-primary" id="btnSpotQuizNext" ${!chosenVal ? "disabled" : ""}>Tiếp theo →</button>`
              : `<button type="button" class="btn btn-primary" id="btnSpotQuizFinish" ${!chosenVal || busy ? "disabled" : ""}>${
                  busy ? "Đang lưu lại cho bạn..." : "✨ Xem kết quả của bạn"
                }</button>`
          }
        </div>
      </div>
    `;

    body.querySelector("#btnBioSkipQuizToEnd")?.addEventListener("click", () => {
      if (autoAdvanceTimer) {
        window.clearTimeout(autoAdvanceTimer);
        autoAdvanceTimer = null;
      }
      modal.classList.remove("open");
      const sumEl = container?.querySelector("#bioQuizSummarySection");
      sumEl?.scrollIntoView({ behavior: "smooth", block: "start" });
    });

    body.querySelector("#btnSpotQuizPrev")?.addEventListener("click", () => {
      if (autoAdvanceTimer) {
        window.clearTimeout(autoAdvanceTimer);
        autoAdvanceTimer = null;
      }
      if (step > 0) {
        step -= 1;
        renderStep();
      }
    });

    body.querySelector("#btnSpotQuizNext")?.addEventListener("click", () => {
      if (autoAdvanceTimer) {
        window.clearTimeout(autoAdvanceTimer);
        autoAdvanceTimer = null;
      }
      if (runAnswers[curQ.id] && step < total - 1) {
        step += 1;
        renderStep();
      }
    });

    body.querySelectorAll("[data-spot-quiz-val]").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (busy) return;
        if (autoAdvanceTimer) {
          window.clearTimeout(autoAdvanceTimer);
          autoAdvanceTimer = null;
        }
        runAnswers[curQ.id] = btn.getAttribute("data-spot-quiz-val");
        renderStep();
        if (step < total - 1) {
          const expectedStep = step;
          autoAdvanceTimer = window.setTimeout(() => {
            autoAdvanceTimer = null;
            if (step === expectedStep && modal.classList.contains("open") && step < total - 1 && runAnswers[curQ.id]) {
              step += 1;
              renderStep();
            }
          }, 240);
        }
      });
    });

    body.querySelector("#btnSpotQuizFinish")?.addEventListener("click", async () => {
      if (autoAdvanceTimer) {
        window.clearTimeout(autoAdvanceTimer);
        autoAdvanceTimer = null;
      }
      if (!runAnswers[curQ.id] || busy) return;
      busy = true;
      renderStep();
      try {
        const res = await api.evaluateBioQuiz({
          commitments: state.commitments,
          answers: runAnswers,
        });
        state.bioQuizCompletedOnce = true;
        try {
          localStorage.setItem("smartschedule_bio_quiz_done", "1");
        } catch {}
        modal.classList.remove("open");
        if (res.updated_commitments) {
          await callbacks.onMutateCommitments?.(
            () => {
              state.commitments = res.updated_commitments;
            },
            "cập nhật gu học tập",
            "✨ Đã lưu gu học tập mới và sắp xếp lại lịch vừa sức cho bạn!"
          );
        }
        renderBiorhythmView(container, callbacks);
      } catch (err) {
        busy = false;
        renderStep();
        callbacks.onToast?.(`Chưa lưu được kết quả: ${err.message}`, "danger");
      }
    });
  };

  renderStep();
  modal.classList.add("open");
}

function _moodWordVi(pct) {
  if (pct >= 82) return `Rất hợp (${pct}%)`;
  if (pct >= 62) return `Thoải mái (${pct}%)`;
  return `Nghỉ nhẹ (${pct}%)`;
}

export function renderBiorhythmView(container, callbacks) {
  if (!container) return;

  const comm = state.commitments || {};
  const sleep = { daily_start_time: "23:30", daily_end_time: "06:30", is_hard_lock: true, ...(comm.sleep_schedule || {}) };
  const sleepHours = computeSleepHours(sleep.daily_start_time, sleep.daily_end_time);
  const focusKey = String(comm.focus_preference || "BALANCED").toUpperCase();
  const fixedEvents = Array.isArray(comm.fixed_events) ? comm.fixed_events : [];
  const mealEvents = fixedEvents.filter((e) => String(e.category || "").toUpperCase() === "MEAL");
  const habits = Array.isArray(comm.personal_habits) ? comm.personal_habits : [];
  const totalHabitSessions = habits.reduce((acc, h) => acc + Number(h.frequency_per_week || 0), 0);

  const hasDoneOnce = Boolean(
    state.bioQuizCompletedOnce || comm?.bio_quiz_meta?.completed || localStorage.getItem("smartschedule_bio_quiz_done")
  );
  const summary = _buildLiveHumanSummary(comm);
  const bioMeta = comm.bio_quiz_meta || {};
  const estHabit = String(comm.estimate_habit || "SOMETIMES").toUpperCase();
  const bufMode = String(comm.buffer_mode || "COGNITIVE_LOAD").toUpperCase();
  const alphaLight = Number(comm.alpha_light ?? HABIT_COGNITIVE_ALPHAS[estHabit]?.light ?? 1.2);
  const alphaHeavy = Number(comm.alpha_heavy ?? HABIT_COGNITIVE_ALPHAS[estHabit]?.heavy ?? 1.35);
  const workRhythm = String(comm.default_work_rhythm || bioMeta.work_rhythm || "BALANCED").toUpperCase();
  const pacingStyle = String(comm.pacing_style || bioMeta.pacing_style || "EARLY_FINISH").toUpperCase();
  const recoveryStyle = String(comm.recovery_style || bioMeta.recovery_style || "MODERATE_BREAK").toUpperCase();
  const lateEnergy = String(comm.late_evening_energy || bioMeta.late_evening_energy || (getEnergyForHour(comm, 23) >= 2 ? "HIGH" : "MEDIUM")).toUpperCase();
  const horizonDays = Number(comm.horizon_days || 14);

  const habitChipsHtml = habits.length
    ? habits
        .map((h) => {
          const avoid = Array.isArray(h.avoid_days) && h.avoid_days.length ? ` · né ${humanizeWeekdaysVi(h.avoid_days.join(", "))}` : "";
          return `<button type="button" class="bio-meta-chip" data-bio-edit-habit="${esc(h.habit_id)}" style="cursor:pointer;" title="Nhấn để sửa thói quen">🔁 ${esc(h.name)} (${h.frequency_per_week}b/tuần · ${h.duration_min}p · ${esc(WINDOW_LABELS[h.preferred_window] || h.preferred_window)}${esc(avoid)}) ✏️</button>`;
        })
        .join("")
    : `<span class="bio-meta-chip is-muted">Chưa có thói quen lặp</span>`;

  const mealChipsHtml = mealEvents.length
    ? mealEvents
        .map((m) => `<button type="button" class="bio-meta-chip" data-bio-edit-fixed="${esc(m.event_id)}" style="cursor:pointer;" title="Nhấn để sửa khung giờ ăn">🍽️ ${esc(m.title)} (${esc(m.start_time)}–${esc(m.end_time)}) ✏️</button>`)
        .join("")
    : `<span class="bio-meta-chip is-muted">Chưa đặt giờ bữa ăn</span>`;

  const barsHtml = (summary.period_mood_bars || [])
    .map(
      (b) => `
      <div class="bio-mood-bar-row" style="grid-template-columns:125px 1fr 118px;">
        <span style="font-weight:500;">${esc(b.label_vi)}</span>
        <div class="bio-mood-track"><div class="bio-mood-fill" style="width:${b.pct}%;"></div></div>
        <span style="text-align:right;font-size:12px;font-weight:600;color:var(--p-text);">${esc(_moodWordVi(b.pct))}</span>
      </div>`
    )
    .join("");

  const cardsHtml = (summary.cards || [])
    .map(
      (c) => `
      <div class="bio-human-item">
        <div style="font-size:11.5px;color:var(--p-muted);font-weight:600;">${esc(c.icon)} ${esc(c.title_vi)}</div>
        <strong style="font-size:13.5px;color:var(--p-text);line-height:1.3;">${esc(c.value_vi)}</strong>
      </div>`
    )
    .join("");

  // PART 1 (Standalone Card): Bài Trắc Nghiệm (compact, zero prose wall)
  const quizLaunchCardHtml = `
    <section class="bio-quiz-card" id="bioQuizHeroBanner" style="margin-bottom:18px;padding:15px 18px;border-style:solid;background:linear-gradient(135deg, color-mix(in srgb, var(--p-accent) 11%, var(--p-surface)), var(--p-surface));">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;">
        <div style="display:flex;align-items:center;gap:12px;min-width:200px;flex:1;">
          <div style="width:40px;height:40px;border-radius:12px;background:color-mix(in srgb, var(--p-accent) 18%, var(--p-surface));display:flex;align-items:center;justify-content:center;font-size:21px;flex-shrink:0;">
            🧭
          </div>
          <div>
            <h3 style="margin:0;font-size:15.5px;">1. Trắc nghiệm thói quen (6 câu)</h3>
            <span style="font-size:12px;color:var(--p-muted);">${hasDoneOnce ? "Bấm làm lại khi đổi nhịp sinh hoạt" : "Chọn nhanh từng câu để cá nhân hóa lịch"}</span>
          </div>
        </div>
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
          <button type="button" class="btn btn-primary" id="btnOpenBioQuizSpotlight" style="padding:9px 16px;font-size:13px;">
            ${hasDoneOnce ? "🔄 Làm lại" : "🚀 Bắt đầu"}
          </button>
        </div>
      </div>
    </section>
  `;

  // PART 2 (Standalone Card, clearly separated): Bảng Tổng Kết ngắn gọn
  const separatedSummaryCardHtml = `
    <section class="card" id="bioQuizSummarySection" style="padding:16px 18px;margin-bottom:18px;border-radius:16px;border:1.5px solid var(--p-border);display:flex;flex-direction:column;gap:12px;">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <h3 style="margin:0;font-size:15.5px;">✨ 2. Gu học tập của bạn</h3>
          <span class="badge ${hasDoneOnce ? "badge-ok" : "badge-neutral"}">${hasDoneOnce ? "Đã cá nhân hóa" : "Mặc định"}</span>
        </div>
        <span style="font-size:12.5px;color:var(--p-muted);font-weight:600;">${esc(summary.headline_vi)}</span>
      </div>

      <div style="display:flex;flex-direction:column;gap:7px;padding:10px 12px;border-radius:11px;background:var(--p-surface-2, var(--p-surface));border:1px solid var(--p-border);">
        ${barsHtml}
      </div>

      <div class="bio-human-summary-grid">
        ${cardsHtml}
      </div>

      <div class="bio-profile-editor" id="bioProfileEditorSection">
        <div class="bio-profile-editor-head">
          <div>
            <strong>Hồ sơ cá nhân &amp; Hệ số xếp lịch</strong>
            <span class="bio-profile-alpha-pill mono" id="bioAlphaCoeffBadge">
              ${bufMode === "COGNITIVE_LOAD" ? `Đệm hiện tại: ×${alphaLight.toFixed(2)} nhẹ · ×${alphaHeavy.toFixed(2)} nặng` : `Đệm theo thói quen (${esc(estHabit)})`}
            </span>
          </div>
          <span class="badge ${sleepHours < 6 ? "badge-danger" : "badge-ok"} mono" id="bioProfileSleepBadge">${sleepHours} giờ ngủ/đêm</span>
        </div>

        <div class="bio-profile-grid">
          <div class="field">
            <label for="inpUserSleepStart">Giờ đi ngủ</label>
            <input type="time" id="inpUserSleepStart" class="input mono" value="${esc(sleep.daily_start_time || "23:30")}" />
          </div>
          <div class="field">
            <label for="inpUserSleepEnd">Thức dậy</label>
            <input type="time" id="inpUserSleepEnd" class="input mono" value="${esc(sleep.daily_end_time || "06:30")}" />
          </div>
          <div class="field">
            <label for="selUserFocusPref">Khung giờ tỉnh táo</label>
            <select id="selUserFocusPref" class="select">
              <option value="BALANCED" ${focusKey === "BALANCED" ? "selected" : ""}>Cân bằng cả ngày</option>
              <option value="MORNING" ${focusKey === "MORNING" ? "selected" : ""}>Tỉnh táo sáng</option>
              <option value="AFTERNOON" ${focusKey === "AFTERNOON" ? "selected" : ""}>Tỉnh táo chiều</option>
              <option value="EVENING" ${focusKey === "EVENING" ? "selected" : ""}>Tỉnh táo tối</option>
            </select>
          </div>
          <div class="field">
            <label for="selUserEstimateHabit">Thói quen ước lượng</label>
            <select id="selUserEstimateHabit" class="select">
              <option value="RARELY" ${estHabit === "RARELY" ? "selected" : ""}>Hiếm khi trễ (×1.00)</option>
              <option value="SOMETIMES" ${estHabit === "SOMETIMES" ? "selected" : ""}>Thỉnh thoảng lố (×1.15–1.25)</option>
              <option value="OFTEN" ${estHabit === "OFTEN" ? "selected" : ""}>Hay làm lâu hơn (×1.25–1.50)</option>
            </select>
          </div>
          <div class="field">
            <label for="selUserWorkRhythm">Nhịp mỗi ca</label>
            <select id="selUserWorkRhythm" class="select">
              <option value="LIGHT" ${workRhythm === "LIGHT" ? "selected" : ""}>30–45 phút / ca</option>
              <option value="BALANCED" ${workRhythm === "BALANCED" ? "selected" : ""}>~1 tiếng / ca</option>
              <option value="FLOW" ${workRhythm === "FLOW" ? "selected" : ""}>1.5–2 tiếng liền mạch</option>
            </select>
          </div>
          <div class="field">
            <label for="selUserPacingStyle">Tiến độ hạn chót</label>
            <select id="selUserPacingStyle" class="select">
              <option value="EARLY_FINISH" ${pacingStyle === "EARLY_FINISH" ? "selected" : ""}>Xong sớm đầu tuần</option>
              <option value="EVEN_SPREAD" ${pacingStyle === "EVEN_SPREAD" ? "selected" : ""}>Chia đều mỗi ngày</option>
              <option value="DEADLINE_DRIVEN" ${pacingStyle === "DEADLINE_DRIVEN" ? "selected" : ""}>Tăng tốc gần hạn</option>
            </select>
          </div>
          <div class="field">
            <label for="selUserRecoveryStyle">Nghỉ sau giờ học</label>
            <select id="selUserRecoveryStyle" class="select">
              <option value="SHORT_BREAK" ${recoveryStyle === "SHORT_BREAK" ? "selected" : ""}>Nghỉ ngắn rồi học</option>
              <option value="MODERATE_BREAK" ${recoveryStyle === "MODERATE_BREAK" ? "selected" : ""}>Nghỉ thoải mái</option>
              <option value="SEPARATE_SESSION" ${recoveryStyle === "SEPARATE_SESSION" ? "selected" : ""}>Tách sang buổi khác</option>
            </select>
          </div>
          <div class="field bio-profile-save-wrap">
            <label>&nbsp;</label>
            <button type="button" class="btn btn-primary" id="btnSaveUserProfile">💾 Lưu hồ sơ</button>
          </div>
        </div>
      </div>

      <div class="bio-supplement-strip">
        <div class="bio-supplement-row">
          <span class="bio-meta-chip">🦉 Sau 21h30: <strong>${esc(LATE_ENERGY_LABELS[lateEnergy] || LATE_ENERGY_LABELS.MEDIUM)}</strong></span>
          <span class="bio-meta-chip">📆 Cửa sổ lập lịch: <strong>${horizonDays} ngày</strong></span>
          ${mealChipsHtml}
          ${habitChipsHtml}
        </div>
      </div>
    </section>
  `;

  container.innerHTML = `
    <div class="bio-page">
      <header class="bio-topbar">
        <div class="bio-topbar-title">
          <h2>${ICONS.leaf} Nhịp Sinh Học</h2>
        </div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <button type="button" class="btn btn-sm" id="btnBioPresetMorning" title="Ưu tiên buổi sáng">🌅 Sáng sớm</button>
          <button type="button" class="btn btn-sm" id="btnBioPresetEvening" title="Ưu tiên buổi tối">🌙 Cú đêm</button>
          <button type="button" class="btn btn-sm" id="btnBioManageHabits" title="Chỉnh thói quen & giấc ngủ">⚙️ Thói quen</button>
          <button type="button" class="btn btn-sm" id="btnBioExportPdf" title="Xuất hồ sơ mô phỏng nhịp sinh học ra file PDF">📄 Xuất PDF</button>
          <button type="button" class="btn btn-primary" id="btnBioJumpCalendar">${ICONS.calendar} Xem lịch tuần</button>
        </div>
      </header>

      ${quizLaunchCardHtml}

      ${separatedSummaryCardHtml}

      <section class="bio-wave-card">
        <div class="bio-wave-head">
          <strong>3. Biểu đồ năng lượng 24h</strong>
          <span class="bio-wave-hint">Nhấp Sáng / Chiều / Tối / Đêm để đổi nhanh</span>
        </div>
        ${_build24hWaveSvg(comm, sleep, mealEvents)}
        <div class="bio-wave-footer">
          <div class="bio-wave-stats">
            <span class="bio-wave-stat">${ICONS.moon} Ngủ ${esc(sleep.daily_start_time)}–${esc(sleep.daily_end_time)} (${sleepHours}h)</span>
            <span class="bio-wave-stat">${ICONS.spark} ${esc(CHRONOTYPE_HUMAN[focusKey] || "Năng lượng đều")}</span>
            <span class="bio-wave-stat">${ICONS.utensils} ${mealEvents.length} bữa ăn</span>
            <span class="bio-wave-stat">${ICONS.repeat} ${totalHabitSessions} buổi thói quen/tuần</span>
          </div>
          <div class="bio-wave-legend">
            <span><span class="bio-legend-dot" style="background:var(--st-info);"></span>Giờ ngủ</span>
            <span><span class="bio-legend-dot" style="background:var(--st-warn);"></span>Bữa ăn</span>
            <span><span class="bio-legend-dot" style="background:var(--p-accent);"></span>Độ tỉnh táo</span>
          </div>
        </div>
      </section>
    </div>
  `;

  container.querySelector("#btnBioJumpCalendar")?.addEventListener("click", () => {
    callbacks.onOpenCalendarView?.();
  });

  const applyBioPreset = async (focusPref, label) => {
    const curve = (FOCUS_PROFILES[focusPref] || FOCUS_PROFILES.BALANCED).curve;
    await callbacks.onMutateCommitments?.(
      () => {
        state.commitments.focus_preference = focusPref;
        state.commitments.energy_profile = {
          focus_preference: focusPref,
          morning_level: curve[0],
          afternoon_level: curve[1],
          evening_level: curve[2],
          night_level: curve[3],
          hourly_levels: null,
        };
      },
      `đặt nhịp ${label}`,
      `Đã chuyển nhịp sinh học sang ${label}!`
    );
  };
  container.querySelector("#btnBioPresetMorning")?.addEventListener("click", () => applyBioPreset("MORNING", "Sáng sớm"));
  container.querySelector("#btnBioPresetEvening")?.addEventListener("click", () => applyBioPreset("EVENING", "Buổi tối"));
  container.querySelector("#btnBioManageHabits")?.addEventListener("click", () => callbacks.onOpenHabitsTab?.());
  container.querySelector("#btnBioExportPdf")?.addEventListener("click", () => callbacks.onExportFile?.("pdf_biorhythm"));

  const sleepStartInp = container.querySelector("#inpUserSleepStart");
  const sleepEndInp = container.querySelector("#inpUserSleepEnd");
  const sleepBadgeEl = container.querySelector("#bioProfileSleepBadge");
  const updateSleepBadgePreview = () => {
    if (!sleepBadgeEl) return;
    const hrs = computeSleepHours(sleepStartInp?.value || "23:30", sleepEndInp?.value || "06:30");
    sleepBadgeEl.className = `badge ${hrs < 6 ? "badge-danger" : "badge-ok"} mono`;
    sleepBadgeEl.textContent = `${hrs} giờ ngủ/đêm`;
  };
  sleepStartInp?.addEventListener("input", updateSleepBadgePreview);
  sleepEndInp?.addEventListener("input", updateSleepBadgePreview);

  const estSel = container.querySelector("#selUserEstimateHabit");
  const alphaBadgeEl = container.querySelector("#bioAlphaCoeffBadge");
  estSel?.addEventListener("change", () => {
    if (!alphaBadgeEl) return;
    const pair = HABIT_COGNITIVE_ALPHAS[estSel.value] || HABIT_COGNITIVE_ALPHAS.SOMETIMES;
    alphaBadgeEl.textContent = `Đệm áp dụng: ×${pair.light.toFixed(2)} nhẹ · ×${pair.heavy.toFixed(2)} nặng`;
  });

  container.querySelector("#btnSaveUserProfile")?.addEventListener("click", async () => {
    const sTime = sleepStartInp?.value || "23:30";
    const eTime = sleepEndInp?.value || "06:30";
    if (!/^\d{1,2}:\d{2}$/.test(sTime) || !/^\d{1,2}:\d{2}$/.test(eTime)) {
      callbacks.onToast?.("Định dạng giờ ngủ chưa hợp lệ (HH:MM).", "danger");
      return;
    }
    const [sh, sm] = sTime.split(":").map(Number);
    const [eh, em] = eTime.split(":").map(Number);
    const sMin = sh * 60 + (sm || 0);
    const eMin = eh * 60 + (em || 0);
    if (sTime === eTime || sMin === eMin) {
      callbacks.onToast?.("Giờ đi ngủ và giờ thức dậy phải khác nhau.", "danger");
      return;
    }
    const diffMin = eMin > sMin ? eMin - sMin : 1440 - sMin + eMin;
    if (diffMin < 360 || diffMin > 16 * 60) {
      callbacks.onToast?.("Giờ ngủ phải nằm trong khoảng 6 đến 16 tiếng mỗi đêm.", "danger");
      return;
    }

    const nextFocus = container.querySelector("#selUserFocusPref")?.value || "BALANCED";
    const nextEst = container.querySelector("#selUserEstimateHabit")?.value || "SOMETIMES";
    const nextRhythm = container.querySelector("#selUserWorkRhythm")?.value || "BALANCED";
    const nextPacing = container.querySelector("#selUserPacingStyle")?.value || "EARLY_FINISH";
    const nextRecovery = container.querySelector("#selUserRecoveryStyle")?.value || "MODERATE_BREAK";

    await callbacks.onMutateCommitments?.(
      () => {
        const curComm = state.commitments || {};
        const focusChanged = String(curComm.focus_preference || "BALANCED").toUpperCase() !== nextFocus;
        const estChanged = String(curComm.estimate_habit || "").toUpperCase() !== nextEst;

        curComm.sleep_schedule = {
          ...(curComm.sleep_schedule || {}),
          daily_start_time: sTime,
          daily_end_time: eTime,
          is_hard_lock: true,
        };
        curComm.focus_preference = nextFocus;
        if (focusChanged || !curComm.energy_profile) {
          const curve = (FOCUS_PROFILES[nextFocus] || FOCUS_PROFILES.BALANCED).curve;
          curComm.energy_profile = {
            focus_preference: nextFocus,
            morning_level: curve[0],
            afternoon_level: curve[1],
            evening_level: curve[2],
            night_level: curve[3],
            hourly_levels: null,
          };
        }
        curComm.estimate_habit = nextEst;
        curComm.buffer_mode = "COGNITIVE_LOAD";
        if (estChanged || curComm.alpha_light == null || curComm.alpha_heavy == null) {
          const pair = HABIT_COGNITIVE_ALPHAS[nextEst] || HABIT_COGNITIVE_ALPHAS.SOMETIMES;
          curComm.alpha_light = pair.light;
          curComm.alpha_heavy = pair.heavy;
        }
        curComm.default_work_rhythm = nextRhythm;
        curComm.pacing_style = nextPacing;
        curComm.recovery_style = nextRecovery;
        curComm.bio_quiz_meta = {
          ...(curComm.bio_quiz_meta || {}),
          work_rhythm: nextRhythm,
          pacing_style: nextPacing,
          recovery_style: nextRecovery,
        };
      },
      "cập nhật hồ sơ & nhịp sinh học",
      "✅ Đã cập nhật giờ ngủ, nhịp sinh học & hệ số xếp lịch!"
    );
  });

  container.querySelectorAll("[data-bio-edit-habit]").forEach((btn) => {
    btn.addEventListener("click", () => {
      callbacks.onEditHabit?.(btn.getAttribute("data-bio-edit-habit"));
    });
  });

  container.querySelectorAll("[data-bio-edit-fixed]").forEach((btn) => {
    btn.addEventListener("click", () => {
      callbacks.onEditFixedEvent?.(btn.getAttribute("data-bio-edit-fixed"));
    });
  });

  container.querySelector("#btnScrollToBioSummary")?.addEventListener("click", () => {
    container.querySelector("#bioQuizSummarySection")?.scrollIntoView({ behavior: "smooth", block: "start" });
  });

  container.querySelector("#btnOpenBioQuizSpotlight")?.addEventListener("click", () => {
    openBioQuizSpotlightModal(container, callbacks);
  });

  // Interactive SVG wave click (cycles 1 -> 2 -> 3 -> 1)
  container.querySelectorAll("[data-wave-period]").forEach((rect) => {
    rect.addEventListener("click", () => {
      const fieldKey = rect.getAttribute("data-wave-period");
      const cur = Number(rect.getAttribute("data-wave-cur") || 2);
      const nextLvl = cur === 3 ? 1 : cur + 1;
      const nextEp = {
        focus_preference: focusKey,
        morning_level: getEnergyForHour(comm, 9),
        afternoon_level: getEnergyForHour(comm, 15),
        evening_level: getEnergyForHour(comm, 20),
        night_level: getEnergyForHour(comm, 2),
        hourly_levels: null,
      };
      nextEp[fieldKey] = nextLvl;
      callbacks.onMutateCommitments?.(
        () => {
          state.commitments.energy_profile = nextEp;
        },
        "đổi mức tỉnh táo trong ngày",
        `Đã đổi cảm giác buổi này sang: ${nextLvl === 3 ? "Rất tỉnh táo" : nextLvl === 2 ? "Vừa phải" : "Nghỉ nhẹ"}.`
      );
    });
  });
}
