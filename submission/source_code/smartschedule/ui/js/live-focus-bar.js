/**
 * Drift-proof floating Live Focus timer bar.
 * Tracks monotonic elapsed time using Date.now() without forcing full app re-renders.
 */

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

/**
 * Estimate pure study duration (excluding short break allowance on long blocks).
 */
export function computeUnbufferedChunkEstimate(block, breakMin = 5) {
  if (!block) return 25;
  const startVal = Number(block.startSlot ?? block.start_slot);
  const endVal = Number(block.endSlot ?? block.end_slot);
  const slotSpanMin =
    Number.isFinite(startVal) && Number.isFinite(endVal) && endVal > startVal
      ? (endVal - startVal) * 15
      : 0;
  const rawMin =
    Number(block.rawMinutes ?? block.raw_duration_min ?? block.duration_min) ||
    Math.max(15, slotSpanMin);
  if (rawMin >= 50) {
    return Math.max(15, rawMin - Math.max(0, Number(breakMin) || 0));
  }
  return Math.max(15, rawMin);
}

function formatClock(totalSeconds) {
  const safe = Math.max(0, Math.floor(totalSeconds));
  const mins = Math.floor(safe / 60);
  const secs = safe % 60;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

/**
 * Controller for #liveFocusFloatingBar.
 */
export function createLiveFocusController(barEl, callbacks = {}) {
  let session = null;
  let intervalId = null;

  const getElapsedMs = (nowMs = Date.now()) => {
    if (!session) return 0;
    const pausedSpan = session.pausedAtMs ? nowMs - session.pausedAtMs : 0;
    return Math.max(0, nowMs - session.startedAtMs - session.pausedAccumMs - pausedSpan);
  };

  const renderClockOnly = () => {
    if (!barEl || !session) return;
    const elapsedSec = Math.floor(getElapsedMs() / 1000);
    const totalSec = session.plannedMin * 60;
    const remainingSec = Math.max(0, totalSec - elapsedSec);
    const clockEl = barEl.querySelector("[data-live-focus-clock]");
    const subEl = barEl.querySelector("[data-live-focus-sub]");
    if (clockEl) {
      clockEl.textContent = remainingSec > 0 ? formatClock(remainingSec) : `+${formatClock(elapsedSec - totalSec)}`;
    }
    if (subEl) {
      const doneMin = Math.floor(elapsedSec / 60);
      subEl.textContent = session.running
        ? `Đang tập trung · ${doneMin}/${session.plannedMin}p`
        : `Tạm dừng · ${doneMin}/${session.plannedMin}p`;
    }
  };

  const stopInterval = () => {
    if (intervalId !== null) {
      clearInterval(intervalId);
      intervalId = null;
    }
  };

  const renderFull = () => {
    if (!barEl) return;
    if (!session) {
      barEl.hidden = true;
      barEl.innerHTML = "";
      stopInterval();
      return;
    }
    barEl.hidden = false;
    barEl.innerHTML = `
      <div class="live-focus-meta">
        <div class="live-focus-title">⏱ ${escapeHtml(session.title)}</div>
        <div class="live-focus-sub" data-live-focus-sub></div>
      </div>
      <div class="live-focus-clock" data-live-focus-clock>00:00</div>
      <div class="live-focus-actions">
        <button type="button" class="btn btn-sm btn-ghost" data-live-focus-toggle style="color:#fff;border-color:rgba(255,255,255,0.28);">
          ${session.running ? "Tạm dừng" : "Tiếp tục"}
        </button>
        <button type="button" class="btn btn-sm btn-primary" data-live-focus-done>✓ Hoàn thành</button>
        <button type="button" class="btn btn-sm btn-ghost" data-live-focus-stop style="color:#fff;" aria-label="Đóng timer">✕</button>
      </div>
    `;
    renderClockOnly();

    barEl.querySelector("[data-live-focus-toggle]")?.addEventListener("click", () => {
      if (!session) return;
      const now = Date.now();
      if (session.running) {
        session.running = false;
        session.pausedAtMs = now;
      } else {
        if (session.pausedAtMs) {
          session.pausedAccumMs += Math.max(0, now - session.pausedAtMs);
          session.pausedAtMs = null;
        }
        session.running = true;
      }
      renderFull();
    });

    barEl.querySelector("[data-live-focus-done]")?.addEventListener("click", async () => {
      if (!session) return;
      const elapsedMin = Math.max(5, Math.round(getElapsedMs() / 60000) || session.plannedMin);
      const finishedBlock = session.block;
      stopInterval();
      session = null;
      renderFull();
      if (callbacks.onComplete) {
        await callbacks.onComplete(finishedBlock, elapsedMin);
      }
    });

    barEl.querySelector("[data-live-focus-stop]")?.addEventListener("click", () => {
      stopInterval();
      session = null;
      renderFull();
    });
  };

  return {
    start(block, breakMin = 5) {
      if (!block) return;
      stopInterval();
      const plannedMin = computeUnbufferedChunkEstimate(block, breakMin);
      session = {
        block,
        blockId: block.blockId || block.block_id || block.id,
        title: block.title || "Phiên tập trung",
        plannedMin,
        startedAtMs: Date.now(),
        pausedAccumMs: 0,
        pausedAtMs: null,
        running: true,
      };
      renderFull();
      intervalId = setInterval(() => {
        if (session?.running) renderClockOnly();
      }, 1000);
    },
    stop() {
      stopInterval();
      session = null;
      renderFull();
    },
    isActive() {
      return Boolean(session);
    },
  };
}
