/**
 * 30-Second First-Time Onboarding Modal (`smartschedule/ui/js/onboarding.js` — M1).
 * Lets new users either initialize a clean real-world week (via POST /api/workspace/init-real-week)
 * or preview the standardized sample student week (`MINH_FIT_HCMUS`).
 */

import { esc } from "./utils.js";

function _sleepDurationMin(startHHMM, endHHMM) {
  const [sh, sm] = String(startHHMM || "23:30").split(":").map(Number);
  const [eh, em] = String(endHHMM || "06:30").split(":").map(Number);
  if (!Number.isFinite(sh) || !Number.isFinite(eh)) return 420;
  const sMin = sh * 60 + (sm || 0);
  const eMin = eh * 60 + (em || 0);
  const diff = (eMin - sMin + 1440) % 1440;
  return diff === 0 ? 0 : diff;
}

export function renderOnboardingModal(modalEl, callbacks) {
  const body = modalEl?.querySelector("#onboardingModalBody");
  if (!body) return;

  body.innerHTML = `
    <div class="onboard-hero">
      <div class="onboard-badge">Chào mừng đến với SmartSchedule</div>
      <h2 id="onboardingModalTitle">Bắt đầu sắp xếp tuần học của bạn trong 30 giây</h2>
      <p>Thiết lập giờ ngủ, nhịp sinh học và khởi tạo lịch tuần thực tế ngay hôm nay.</p>
    </div>

    <div class="onboard-grid">
      <form class="card onboard-card is-primary" id="frmOnboardRealWeek">
        <div class="onboard-card-head">
          <strong>🚀 Bắt đầu với lịch trống tuần này</strong>
          <span>Khởi tạo đúng ngày Thứ Hai tuần hiện tại</span>
        </div>

        <div class="form-grid-2">
          <div class="field">
            <label for="onboardSleepStart">Giờ đi ngủ</label>
            <input type="time" id="onboardSleepStart" class="input mono" value="23:30" required />
          </div>
          <div class="field">
            <label for="onboardSleepEnd">Giờ thức dậy</label>
            <input type="time" id="onboardSleepEnd" class="input mono" value="06:30" required />
          </div>
        </div>

        <div class="form-grid-2">
          <div class="field">
            <label for="onboardFocusPref">Khung giờ tỉnh táo nhất</label>
            <select id="onboardFocusPref" class="select">
              <option value="BALANCED" selected>Cân bằng cả ngày</option>
              <option value="MORNING">Buổi sáng (06:00–12:00)</option>
              <option value="AFTERNOON">Buổi chiều (12:00–18:00)</option>
              <option value="EVENING">Buổi tối (18:00–24:00)</option>
            </select>
          </div>
          <div class="field">
            <label for="onboardEstimateHabit">Thói quen ước lượng giờ</label>
            <select id="onboardEstimateHabit" class="select">
              <option value="RARELY">Hiếm khi trễ (×1.00)</option>
              <option value="SOMETIMES" selected>Thỉnh thoảng lố (×1.15–1.25)</option>
              <option value="OFTEN">Hay làm lâu hơn (×1.25–1.50)</option>
            </select>
          </div>
        </div>

        <div id="onboardSleepError" class="onboard-error" hidden></div>
        <button type="submit" class="btn btn-primary" id="btnOnboardStartEmpty">🚀 Tạo lịch trống tuần này</button>
      </form>

      <div class="card onboard-card dev-mode-only">
        <div class="onboard-card-head">
          <strong>👀 Xem thử lịch mẫu sinh viên (Sample Input → Output)</strong>
          <span>Bộ dữ liệu chuẩn FIT-HCMUS (9 công việc + đồ thị phụ thuộc DAG)</span>
        </div>
        <p class="onboard-sample-desc">
          Phù hợp để trải nghiệm nhanh cách thuật toán xếp các môn học, bảo vệ giờ ngủ và xử lý phụ thuộc thứ tự trước khi tự tạo lịch riêng.
        </p>
        <button type="button" class="btn btn-tonal" id="btnOnboardSampleWeek">👀 Nạp lịch mẫu ngay</button>
      </div>
    </div>
  `;

  const form = body.querySelector("#frmOnboardRealWeek");
  const errEl = body.querySelector("#onboardSleepError");

  form?.addEventListener("submit", (e) => {
    e.preventDefault();
    const sleepStart = body.querySelector("#onboardSleepStart")?.value || "23:30";
    const sleepEnd = body.querySelector("#onboardSleepEnd")?.value || "06:30";
    const sleepMin = _sleepDurationMin(sleepStart, sleepEnd);
    if (sleepMin < 360 || sleepMin > 16 * 60) {
      if (errEl) {
        errEl.textContent =
          sleepMin === 0
            ? "Giờ đi ngủ và giờ thức dậy phải khác nhau (6–16 tiếng mỗi đêm)."
            : sleepMin > 16 * 60
              ? `Giờ ngủ ${(sleepMin / 60).toFixed(1)} tiếng vượt quá 16 tiếng — hãy kiểm tra lại.`
              : `Giờ ngủ chỉ có ${(sleepMin / 60).toFixed(1)} tiếng — hệ thống bảo vệ tối thiểu 6 tiếng (360 phút) mỗi đêm.`;
        errEl.hidden = false;
      }
      return;
    }
    if (errEl) errEl.hidden = true;
    callbacks.onStartEmptyWeek?.({
      sleep_start: sleepStart,
      sleep_end: sleepEnd,
      focus_preference: body.querySelector("#onboardFocusPref")?.value || "BALANCED",
      estimate_habit: body.querySelector("#onboardEstimateHabit")?.value || "SOMETIMES",
    });
  });

  body.querySelector("#btnOnboardSampleWeek")?.addEventListener("click", () => {
    callbacks.onStartSampleWeek?.();
  });
}
