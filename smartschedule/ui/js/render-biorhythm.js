/**
 * Biorhythm Tab ("Nhịp Sinh Học") — Clean Separated Human-Language Layout:
 *   - Card 1 (Standalone): Bài Trắc Nghiệm Khám Phá Bản Thân (opens elevated 1-by-1 Spotlight Modal)
 *   - Card 2 (Standalone, visually separated): Bảng Tổng Kết Gu Học Tập & Thói Quen Của Bạn (100% everyday language)
 *   - Card 3: Biểu đồ Nhịp Năng Lượng Trong Ngày (24h wave)
 */

import { api } from "./api.js";
import { state } from "./state.js";
import {
  computeSleepHours,
  esc,
  getEnergyForHour,
  getSleepSegmentsForDay,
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
  MORNING: "Tỉnh táo nhất buổi sáng",
  AFTERNOON: "Tỉnh táo nhất buổi chiều",
  EVENING: "Hợp học nhất buổi tối",
  BALANCED: "Năng lượng đều cả ngày",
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
    q: "Trong ngày, buổi nào bạn thấy đầu óc thoải mái và dễ tập trung vào bài nhất?",
    opts: [
      { val: "MORNING", label: "🌅 Buổi sáng sớm — đầu óc tỉnh táo, học nhanh vào" },
      { val: "AFTERNOON", label: "☀️ Buổi trưa – chiều — quen nhịp làm việc ban ngày" },
      { val: "EVENING", label: "🌙 Buổi tối yên tĩnh — lúc này mới thật sự có mood" },
      { val: "BALANCED", label: "⚖️ Cả ngày đều ổn, buổi nào cũng học được" },
    ],
  },
  {
    id: "q2_focus_stamina",
    q: "Mỗi lần ngồi vào bàn học, bạn thích ngồi liên tục khoảng bao lâu rồi nghỉ?",
    opts: [
      { val: "LIGHT", label: "🍃 Khoảng nửa tiếng – 45 phút rồi nghỉ một lát cho đỡ ngợp" },
      { val: "BALANCED", label: "🎯 Vừa đẹp khoảng 1 tiếng rồi đứng dậy vươn vai" },
      { val: "FLOW", label: "🔥 Thích ngồi liền một mạch dài 1 tiếng rưỡi – 2 tiếng" },
    ],
  },
  {
    id: "q3_estimate_habit",
    q: "Khi tự nhẩm 'bài này làm chừng 1 tiếng là xong', thực tế bạn thường mất bao lâu?",
    opts: [
      { val: "RARELY", label: "⏱️ Xong đúng khoảng 1 tiếng như đã tính" },
      { val: "SOMETIMES", label: "⏳ Hay rề rà thêm một chút thành tầm 1 tiếng 15 phút" },
      { val: "OFTEN", label: "🛋️ Thường kéo dài thành 1 tiếng rưỡi mới xong hẳn" },
    ],
  },
  {
    id: "q4_post_class_recovery",
    q: "Sau khi vừa đi học hoặc làm việc cố định về, bạn muốn nghỉ xả hơi thế nào?",
    opts: [
      { val: "SHORT_BREAK", label: "⚡ Nghỉ ngơi chút xíu là bắt tay học tiếp được ngay" },
      { val: "MODERATE_BREAK", label: "☕ Cần nghỉ thư giãn thong thả rồi mới mở sách vở" },
      { val: "SEPARATE_SESSION", label: "🌿 Muốn để việc tự học sang hẳn buổi khác cho nhẹ đầu" },
    ],
  },
  {
    id: "q5_pacing_style",
    q: "Khi có bài tập hạn cuối tuần, cách làm nào khiến bạn thấy dễ chịu nhất?",
    opts: [
      { val: "EARLY_FINISH", label: "🏁 Làm gọn từ đầu tuần luôn để cuối tuần thảnh thơi" },
      { val: "EVEN_SPREAD", label: "📊 Chia ra mỗi ngày làm một ít cho nhẹ nhàng" },
      { val: "DEADLINE_DRIVEN", label: "🚀 Đầu tuần nghỉ ngơi, gần tới hạn mới dồn sức làm" },
    ],
  },
  {
    id: "q6_late_evening_energy",
    q: "Tầm sau 9 rưỡi tối, bạn thường cảm thấy thế nào?",
    opts: [
      { val: "LOW", label: "😴 Mắt bắt đầu díp lại, chỉ muốn nghỉ ngơi sớm" },
      { val: "MEDIUM", label: "📖 Vẫn đọc bài nhẹ nhàng hoặc dọn dẹp việc nhỏ được" },
      { val: "HIGH", label: "🦉 Càng về khuya càng tỉnh táo, học rất vào" },
    ],
  },
];

let bioQuizSummaryCache = null;

function _snap15(m) {
  return Math.max(15, Math.round(Number(m || 60) / 15) * 15);
}

function _buildLocalHumanSummaryFallback(comm) {
  const focus = String(comm?.focus_preference || "BALANCED").toUpperCase();
  const mLvl = getEnergyForHour(comm, 9);
  const aLvl = getEnergyForHour(comm, 15);
  const eLvl = getEnergyForHour(comm, 20);
  const nLvl = getEnergyForHour(comm, 2);
  const toPct = (lvl, bonus = 0) => Math.min(96, ({ 1: 42, 2: 68, 3: 90 }[lvl] || 68) + bonus);
  const bars = [
    { label_vi: "Buổi sáng", pct: toPct(mLvl, focus === "MORNING" ? 4 : 0) },
    { label_vi: "Buổi trưa – chiều", pct: toPct(aLvl, focus === "AFTERNOON" ? 4 : 0) },
    { label_vi: "Buổi tối", pct: toPct(eLvl, focus === "EVENING" ? 4 : 0) },
    { label_vi: "Đêm muộn", pct: toPct(nLvl, -6) },
  ];
  const top = [...bars].sort((a, b) => b.pct - a.pct)[0];
  const rhythm = String(comm?.default_work_rhythm || comm?.bio_quiz_meta?.work_rhythm || "BALANCED").toUpperCase();
  const rhythmTitle =
    rhythm === "LIGHT"
      ? "Chia từng chặng ngắn cho nhẹ nhàng"
      : rhythm === "FLOW"
        ? "Thích ngồi liền một mạch dài"
        : "Vừa học vừa nghỉ cân bằng";
  const rhythmDesc =
    rhythm === "LIGHT"
      ? "Ngồi khoảng nửa tiếng đến 45 phút rồi nghỉ giải lao một lát cho đỡ ngợp."
      : rhythm === "FLOW"
        ? "Khi đã vào guồng là làm sâu suốt 1 tiếng rưỡi – 2 tiếng cho thật trôi chảy."
        : "Mỗi lần ngồi khoảng 1 tiếng rồi đứng dậy vươn vai nghỉ ngơi trước khi làm tiếp.";

  const est = String(comm?.estimate_habit || "SOMETIMES").toUpperCase();
  const bufMode = String(comm?.buffer_mode || "HABIT").toUpperCase();
  const effMult = Number(
    comm?.alpha_heavy ||
      (bufMode === "COGNITIVE_LOAD" ? 1.35 : est === "OFTEN" ? 1.5 : est === "RARELY" ? 1.0 : 1.25)
  );
  const extraPct = Math.max(0, Math.round((effMult - 1.0) * 100));
  const ex60 = _snap15(60 * effMult);
  const ex60Str =
    ex60 >= 60 && ex60 % 60 > 0
      ? `${Math.floor(ex60 / 60)} tiếng ${ex60 % 60} phút`
      : ex60 >= 60
        ? `${Math.floor(ex60 / 60)} tiếng`
        : `${ex60} phút`;
  const bufferTitle =
    extraPct === 0
      ? "Chuẩn sát giờ (Bạn nhẩm 1 tiếng → Mình xếp đúng 1 tiếng)"
      : extraPct <= 25
        ? `Trừ hao vừa phải (Nhẩm 1 tiếng → Mình dành ${ex60Str})`
        : `Thong thả dư dả (Nhẩm 1 tiếng → Mình dành ${ex60Str})`;

  const sleep = comm?.sleep_schedule || { daily_start_time: "23:30", daily_end_time: "06:30" };

  return {
    headline_vi: `Bạn hợp học nhất vào ${top.label_vi} · Lịch được sắp vừa sức theo thói quen riêng của bạn`,
    period_mood_bars: bars,
    cards: [
      {
        icon: "🌟",
        title_vi: "Lúc đầu óc vào guồng nhất",
        value_vi: `${top.label_vi} (Mức độ hợp gu: ${top.pct}%)`,
        detail_vi: "Những bài khó hoặc cần suy nghĩ nhiều sẽ được mình ưu tiên để dành vào buổi này.",
      },
      {
        icon: "⏳",
        title_vi: "Cách trừ hao thời gian",
        value_vi: bufferTitle,
        detail_vi: "Lỡ bài tập có khó hơn dự tính một chút thì bạn vẫn làm thong thả, không lo trễ việc kế tiếp.",
      },
      {
        icon: "🎯",
        title_vi: "Nhịp ngồi học mỗi lần",
        value_vi: rhythmTitle,
        detail_vi: rhythmDesc,
      },
      {
        icon: "🏁",
        title_vi: "Thói quen giải quyết hạn chót",
        value_vi: "Làm xong sớm cho nhẹ đầu",
        detail_vi: "Tránh dồn đống bài vở vào sát giờ chót khiến bạn bị áp lực.",
      },
      {
        icon: "☕",
        title_vi: "Khoảng thở sau giờ lên lớp",
        value_vi: "Nghỉ thư giãn thoải mái sau giờ học",
        detail_vi: "Chừa khoảng nghỉ dễ chịu sau các buổi học trên trường để bạn nạp lại năng lượng.",
      },
      {
        icon: "😴",
        title_vi: "Giờ nghỉ ngơi ban đêm",
        value_vi: `Ngủ ngon từ ${sleep.daily_start_time || "23:30"} đến ${sleep.daily_end_time || "06:30"}`,
        detail_vi: "Khoảng thời gian này luôn được giữ trống hoàn toàn để bạn nghỉ ngơi đủ giấc.",
      },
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
      modal.classList.remove("open");
      const sumEl = container?.querySelector("#bioQuizSummarySection");
      sumEl?.scrollIntoView({ behavior: "smooth", block: "start" });
    });

    body.querySelector("#btnSpotQuizPrev")?.addEventListener("click", () => {
      if (step > 0) {
        step -= 1;
        renderStep();
      }
    });

    body.querySelector("#btnSpotQuizNext")?.addEventListener("click", () => {
      if (runAnswers[curQ.id] && step < total - 1) {
        step += 1;
        renderStep();
      }
    });

    body.querySelectorAll("[data-spot-quiz-val]").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (busy) return;
        runAnswers[curQ.id] = btn.getAttribute("data-spot-quiz-val");
        renderStep();
        if (step < total - 1) {
          window.setTimeout(() => {
            if (modal.classList.contains("open") && step < total - 1 && runAnswers[curQ.id]) {
              step += 1;
              renderStep();
            }
          }, 240);
        }
      });
    });

    body.querySelector("#btnSpotQuizFinish")?.addEventListener("click", async () => {
      if (!runAnswers[curQ.id] || busy) return;
      busy = true;
      renderStep();
      try {
        const res = await api.evaluateBioQuiz({
          commitments: state.commitments,
          answers: runAnswers,
        });
        bioQuizSummaryCache = res.human_summary || null;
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
  if (pct >= 82) return `Rất hợp gu (${pct}%)`;
  if (pct >= 62) return `Khá thoải mái (${pct}%)`;
  return `Nên làm nhẹ / nghỉ (${pct}%)`;
}

export function renderBiorhythmView(container, callbacks) {
  if (!container) return;

  const comm = state.commitments || {};
  const sleep = comm.sleep_schedule || { daily_start_time: "23:30", daily_end_time: "06:30", is_hard_lock: true };
  const sleepHours = computeSleepHours(sleep.daily_start_time, sleep.daily_end_time);
  const focusKey = String(comm.focus_preference || "BALANCED").toUpperCase();
  const fixedEvents = Array.isArray(comm.fixed_events) ? comm.fixed_events : [];
  const mealEvents = fixedEvents.filter((e) => String(e.category || "").toUpperCase() === "MEAL");
  const habits = Array.isArray(comm.personal_habits) ? comm.personal_habits : [];
  const totalHabitSessions = habits.reduce((acc, h) => acc + Number(h.frequency_per_week || 0), 0);

  const hasDoneOnce = Boolean(
    state.bioQuizCompletedOnce || comm?.bio_quiz_meta?.completed || localStorage.getItem("smartschedule_bio_quiz_done")
  );
  const summary = bioQuizSummaryCache || _buildLocalHumanSummaryFallback(comm);

  const barsHtml = (summary.period_mood_bars || [])
    .map(
      (b) => `
      <div class="bio-mood-bar-row" style="grid-template-columns:135px 1fr 150px;">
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
        <div style="font-size:12px;color:var(--p-muted);font-weight:600;">${esc(c.icon)} ${esc(c.title_vi)}</div>
        <strong style="font-size:13.5px;color:var(--p-text);line-height:1.35;">${esc(c.value_vi)}</strong>
        <div style="font-size:12px;color:var(--p-muted);line-height:1.42;">${esc(c.detail_vi)}</div>
      </div>`
    )
    .join("");

  // PART 1 (Standalone Card): Bài Trắc Nghiệm Khám Phá Bản Thân — visually separated from Summary!
  const quizLaunchCardHtml = `
    <section class="bio-quiz-card" id="bioQuizHeroBanner" style="margin-bottom:22px;padding:20px 22px;border-style:solid;background:linear-gradient(135deg, color-mix(in srgb, var(--p-accent) 11%, var(--p-surface)), var(--p-surface));">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap;">
        <div style="display:flex;align-items:center;gap:14px;min-width:240px;flex:1;">
          <div style="width:46px;height:46px;border-radius:14px;background:color-mix(in srgb, var(--p-accent) 18%, var(--p-surface));display:flex;align-items:center;justify-content:center;font-size:24px;flex-shrink:0;">
            🧭
          </div>
          <div>
            <h3 style="margin:0 0 4px;font-size:16px;">1. Bài Trắc Nghiệm Hiểu Thói Quen Của Bạn</h3>
            <p style="margin:0;font-size:13px;color:var(--p-muted);line-height:1.45;">
              ${
                hasDoneOnce
                  ? "Bất cứ khi nào nhịp sinh hoạt thay đổi, bạn có thể bấm làm lại vài câu hỏi nhỏ để mình hiểu và sắp lịch vừa ý bạn hơn."
                  : "Trả lời nhanh 6 câu hỏi đời thường (từng câu một) để mình biết lúc nào bạn học vào nhất và nên chừa thời gian thong thả ra sao."
              }
            </p>
          </div>
        </div>
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
          ${
            hasDoneOnce
              ? `<button type="button" class="btn btn-sm btn-ghost" id="btnScrollToBioSummary">👇 Xem bảng tổng kết bên dưới</button>`
              : ""
          }
          <button type="button" class="btn btn-primary" id="btnOpenBioQuizSpotlight" style="padding:10px 18px;font-size:13.5px;">
            ${hasDoneOnce ? "🔄 Làm lại bài trắc nghiệm" : "🚀 Bắt đầu khám phá ngay"}
          </button>
        </div>
      </div>
    </section>
  `;

  // PART 2 (Standalone Card, clearly separated): Bảng Tổng Kết Gu Học Tập & Sinh Hoạt
  const separatedSummaryCardHtml = `
    <section class="card" id="bioQuizSummarySection" style="padding:20px 22px;margin-bottom:22px;border-radius:16px;border:1.5px solid var(--p-border);display:flex;flex-direction:column;gap:14px;">
      <div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <h3 style="margin:0;font-size:16px;">✨ 2. Bảng Tổng Kết Gu Học Tập Của Bạn</h3>
          ${
            !hasDoneOnce
              ? `<span class="badge badge-neutral">Đang để mức cân bằng tạm thời</span>`
              : `<span class="badge badge-ok">Đã cá nhân hóa theo bạn</span>`
          }
        </div>
        <p style="margin:4px 0 0;font-size:13px;color:var(--p-muted);">
          ${esc(summary.headline_vi)}
        </p>
      </div>

      <div style="display:flex;flex-direction:column;gap:8px;padding:12px 14px;border-radius:12px;background:var(--p-surface-2, var(--p-surface));border:1px solid var(--p-border);">
        <strong style="font-size:12.5px;color:var(--p-muted);">Mức độ thoải mái &amp; vào việc theo từng buổi trong ngày:</strong>
        ${barsHtml}
      </div>

      <div class="bio-human-summary-grid">
        ${cardsHtml}
      </div>
    </section>
  `;

  container.innerHTML = `
    <div class="bio-page">
      <header class="bio-topbar">
        <div class="bio-topbar-title">
          <h2>${ICONS.leaf} Nhịp Sinh Học &amp; Gu Học Tập</h2>
          <p>Hiểu thói quen riêng của bạn để xếp lịch học nhẹ nhàng, không bị quá sức.</p>
        </div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <button type="button" class="btn btn-sm" id="btnBioPresetMorning" title="Ưu tiên buổi sáng">🌅 Sáng sớm</button>
          <button type="button" class="btn btn-sm" id="btnBioPresetEvening" title="Ưu tiên buổi tối">🌙 Cú đêm</button>
          <button type="button" class="btn btn-sm" id="btnBioManageHabits" title="Chỉnh thói quen & giấc ngủ">⚙️ Thói quen</button>
          <button type="button" class="btn btn-primary" id="btnBioJumpCalendar">${ICONS.calendar} Xem lịch tuần</button>
        </div>
      </header>

      ${quizLaunchCardHtml}

      ${separatedSummaryCardHtml}

      <section class="bio-wave-card">
        <div class="bio-wave-head">
          <strong>3. Biểu Đồ Năng Lượng Trong Ngày</strong>
          <span class="bio-wave-hint">Bạn cũng có thể nhấp trực tiếp vào vùng Sáng / Chiều / Tối / Đêm để đổi nhanh cảm giác tỉnh táo</span>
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
    await callbacks.onMutateCommitments?.(
      () => {
        state.commitments.focus_preference = focusPref;
      },
      `đặt nhịp ${label}`,
      `Đã chuyển nhịp sinh học sang ${label}!`
    );
  };
  container.querySelector("#btnBioPresetMorning")?.addEventListener("click", () => applyBioPreset("MORNING", "Sáng sớm"));
  container.querySelector("#btnBioPresetEvening")?.addEventListener("click", () => applyBioPreset("EVENING", "Buổi tối"));
  container.querySelector("#btnBioManageHabits")?.addEventListener("click", () => callbacks.onOpenHabitsTab?.());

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
