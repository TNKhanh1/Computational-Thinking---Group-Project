/**
 * User-First Quick Add Task Modal:
 *  - Clean 3-field form: Title, Duration (minutes), and Deadline (date/time or flexible).
 *  - If any field is omitted (or user clicks "Gợi ý AI"), calls POST /api/tasks/suggest-options
 *    and renders 3 selectable AI options grounded in real free slots.
 */

import { api } from "./api.js";
import { state } from "./state.js";
import {
  CATEGORY_LABELS,
  USER_LOAD_LABELS,
  WEEKDAYS_EN,
  addDays,
  dateAndTimeToDeadlineDay,
  esc,
  fmtDDMM,
  fmtISODate,
  parseWeekStartDate,
  resolveNowSlot,
  slotToDayIndex,
} from "./utils.js";

function parseLocalDateTime(ymd, hhmm) {
  const m = String(ymd || "").match(/^(\d{4})-(\d{2})-(\d{2})$/);
  const t = String(hhmm || "23:59").match(/^(\d{1,2}):(\d{2})$/);
  if (!m || !t) return null;
  return new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]), Number(t[1]), Number(t[2]), 0, 0);
}

function resolveNowDate() {
  const nowMatch = String(state.commitments?.now || "").match(
    /^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})/
  );
  if (nowMatch) {
    return new Date(
      Number(nowMatch[1]),
      Number(nowMatch[2]) - 1,
      Number(nowMatch[3]),
      Number(nowMatch[4]),
      Number(nowMatch[5]),
      0,
      0
    );
  }
  return new Date();
}

export function renderQuickAddTaskModal(modalRoot, callbacks, { editingTask = null } = {}) {
  const bodyEl = modalRoot.querySelector("#quickAddTaskModalBody");
  if (!bodyEl) return;

  const titleHeadEl = modalRoot.querySelector("#quickAddTaskModalTitle");
  if (titleHeadEl) {
    titleHeadEl.textContent = editingTask ? "Sửa công việc" : "Thêm công việc mới";
  }

  const horizonDays = Math.max(7, Math.min(14, Number(state.commitments?.horizon_days) || 7));
  const wsDate = parseWeekStartDate(state.commitments?.planning_week_start);
  const nowSlot = resolveNowSlot(state.commitments);
  const todayIdx = Math.min(horizonDays - 1, Math.max(0, slotToDayIndex(nowSlot)));

  const todayDateObj = addDays(wsDate, todayIdx);
  const tomorrowDateObj = addDays(wsDate, Math.min(horizonDays - 1, todayIdx + 1));
  const weekendIdx = Math.min(horizonDays - 1, Math.max(todayIdx, 6));
  const weekendDateObj = addDays(wsDate, weekendIdx);

  const todayIso = fmtISODate(todayDateObj);
  const tomorrowIso = fmtISODate(tomorrowDateObj);
  const weekendIso = fmtISODate(weekendDateObj);

  let initTitle = "";
  let initDur = "";
  let initDueDate = "";
  let initDueTime = "";
  let explicitNoDeadline = false;
  if (editingTask) {
    initTitle = String(editingTask.title || "");
    initDur = editingTask.duration_min ? String(editingTask.duration_min) : "60";
    if (!editingTask.deadline_day && !editingTask.due) {
      explicitNoDeadline = true;
    } else if (editingTask.due) {
      const m = String(editingTask.due).match(/^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})/);
      if (m) {
        initDueDate = m[1];
        initDueTime = m[2];
      }
    } else if (editingTask.deadline_day) {
      const isNext = String(editingTask.deadline_day).toLowerCase().startsWith("next ");
      const dayClean = String(editingTask.deadline_day).replace(/^next\s+/i, "").trim();
      const dIdx = WEEKDAYS_EN.findIndex((w) => w.toLowerCase() === dayClean.toLowerCase());
      if (dIdx >= 0) initDueDate = fmtISODate(addDays(wsDate, dIdx + (isNext ? 7 : 0)));
      initDueTime = editingTask.deadline_time || "23:59";
    }
  }

  let lastOptions = [];
  let selectedOptionId = null;
  let selectedMeta = null;
  let busySuggest = false;

  bodyEl.innerHTML = `
    <form id="frmQuickAddTask" class="quick-add-form" novalidate>
      ${
        !editingTask
          ? `<div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;padding:8px 10px;border-radius:10px;background:var(--p-surface-2, var(--p-bg));border:1px solid var(--p-border);font-size:12px;">
               <span style="color:var(--p-muted);">Chỉnh lịch lặp hằng ngày / hằng tuần:</span>
               <div style="display:flex;gap:6px;flex-wrap:wrap;">
                 <button type="button" class="btn btn-sm" id="btnQuickGoFixed">📌 Sửa/Thêm lịch cố định</button>
                 <button type="button" class="btn btn-sm" id="btnQuickGoHabits">🔁 Sửa/Thêm thói quen</button>
               </div>
             </div>`
          : ""
      }
      <div class="doc-upload-bar">
        <span>📄 Có đề bài / đề cương (<code>.pdf</code>, <code>.md</code>, <code>.txt</code>)?</span>
        <div>
          <input type="file" id="inpQuickDocFile" accept=".pdf,.md,.txt" hidden />
          <button type="button" class="btn btn-sm btn-tonal" id="btnQuickUploadDoc">📎 Tạo các bước từ file</button>
        </div>
      </div>

      <div class="field">
        <label for="inpQuickTaskTitle">1. Tên công việc</label>
        <input
          type="text"
          id="inpQuickTaskTitle"
          class="input"
          value="${esc(initTitle)}"
          placeholder="VD: Ôn thi Giải tích, Làm Lab 04, Đọc tài liệu..."
          autocomplete="off"
        />
      </div>

      <div class="field">
        <label for="inpQuickTaskDuration">2. Thời lượng dự kiến (phút, bội số 15p)</label>
        <div class="quick-add-duration-row">
          <input
            type="number"
            id="inpQuickTaskDuration"
            class="input mono"
            min="15"
            max="360"
            step="15"
            value="${esc(initDur)}"
            placeholder="Để trống để AI gợi ý"
            style="width:185px;"
          />
          <div class="pill-choices" id="quickDurationPills">
            ${[30, 45, 60, 90, 120]
              .map(
                (m) =>
                  `<button type="button" class="pill-choice mono" data-quick-dur="${m}">${m}p</button>`
              )
              .join("")}
          </div>
        </div>
      </div>

      <div class="field">
        <label for="inpQuickTaskDueDate">3. Hạn chót (Deadline)</label>
        <div class="quick-add-deadline-row">
          <input
            type="date"
            id="inpQuickTaskDueDate"
            class="input mono"
            value="${esc(initDueDate)}"
            aria-label="Ngày hạn chót"
          />
          <input
            type="time"
            id="inpQuickTaskDueTime"
            class="input mono"
            value="${esc(initDueTime)}"
            aria-label="Giờ hạn chót"
          />
          <button type="button" class="btn btn-sm btn-ghost" id="btnQuickClearDeadline" title="Xóa hạn chót để AI gợi ý" hidden>
            Xóa hạn
          </button>
        </div>
        <div class="pill-choices" id="quickDeadlineChips" style="margin-top:4px;">
          <button type="button" class="pill-choice" data-quick-dl="today">Hôm nay (${fmtDDMM(todayDateObj)})</button>
          <button type="button" class="pill-choice" data-quick-dl="tomorrow">Ngày mai (${fmtDDMM(tomorrowDateObj)})</button>
          <button type="button" class="pill-choice" data-quick-dl="weekend">Cuối tuần (${fmtDDMM(weekendDateObj)})</button>
          <button type="button" class="pill-choice" data-quick-dl="none">Không hạn (linh hoạt)</button>
        </div>
      </div>

      <div id="quickTaskAiPanel" class="quick-add-ai-panel" hidden></div>

      <div class="quick-add-actions">
        <button type="button" class="btn btn-tonal" id="btnQuickTaskSuggest">
          ✨ Gợi ý AI
        </button>
        <div style="display:flex;gap:8px;align-items:center;">
          <button type="button" class="btn btn-ghost" data-close-modal="quickAddTaskModal">Hủy</button>
          <button type="submit" class="btn btn-primary" id="btnQuickTaskSubmit">
            ${editingTask ? "💾 Lưu &amp; Xếp lịch" : "➕ Thêm &amp; Xếp lịch"}
          </button>
        </div>
      </div>
    </form>
  `;

  const formEl = bodyEl.querySelector("#frmQuickAddTask");
  const titleEl = bodyEl.querySelector("#inpQuickTaskTitle");
  const durEl = bodyEl.querySelector("#inpQuickTaskDuration");
  const dueDateEl = bodyEl.querySelector("#inpQuickTaskDueDate");
  const dueTimeEl = bodyEl.querySelector("#inpQuickTaskDueTime");
  const clearDlBtn = bodyEl.querySelector("#btnQuickClearDeadline");
  const aiPanelEl = bodyEl.querySelector("#quickTaskAiPanel");
  const suggestBtn = bodyEl.querySelector("#btnQuickTaskSuggest");
  const uploadDocBtn = bodyEl.querySelector("#btnQuickUploadDoc");
  const uploadDocInp = bodyEl.querySelector("#inpQuickDocFile");

  const renderDocChecklistPanel = (plan) => {
    if (!plan || !plan.ok || !Array.isArray(plan.subtasks) || plan.subtasks.length === 0) {
      aiPanelEl.hidden = false;
      aiPanelEl.innerHTML = `<div class="quick-add-ai-notice" style="color:var(--st-danger);">⚠️ ${esc(plan?.warning_vi || "Không tìm thấy các bước công việc rõ ràng trong tệp này.")}</div>`;
      return;
    }

    if (plan.doc_title && !titleEl.value.trim()) {
      titleEl.value = plan.doc_title;
    }
    if (plan.detected_deadline_date && !dueDateEl.value) {
      dueDateEl.value = plan.detected_deadline_date;
      dueTimeEl.value = plan.detected_deadline_time || "23:59";
      explicitNoDeadline = false;
    }

    const stepsHtml = plan.subtasks
      .map(
        (st, idx) => `
      <div class="doc-plan-row" data-quick-doc-row="${idx}">
        <input type="checkbox" data-quick-doc-chk="${idx}" ${st.checked !== false ? "checked" : ""} />
        <div class="doc-plan-row-title">
          ${idx + 1}. ${esc(st.title)}
          ${st.depends_on_prev ? `<span class="badge badge-info" style="font-size:10px;padding:1px 5px;margin-left:4px;">Sau #${idx}</span>` : ""}
        </div>
        <span class="badge badge-neutral" style="font-size:10px;">${st.cognitive_load === 3 ? "Sâu" : st.cognitive_load === 1 ? "Nhẹ" : "Vừa"}</span>
        <input type="number" class="input mono doc-plan-dur" data-quick-doc-dur="${idx}" min="15" max="240" step="15" value="${Number(st.estimated_min || 60)}" aria-label="Phút" />
        <span style="font-size:11px;color:var(--p-muted);">p</span>
      </div>`
      )
      .join("");

    aiPanelEl.hidden = false;
    aiPanelEl.innerHTML = `
      <div class="doc-plan-card" style="margin-top:0;">
        <div class="doc-plan-head">
          <strong>📑 ${esc(plan.filename)} (${plan.subtasks.length} bước)</strong>
          <span style="color:var(--p-muted);font-size:11.5px;">${plan.engine === "gemini" ? "✨ AI phân tích" : plan.engine === "cache" ? "⚡ Cache 0ms" : "⚙️ Phân tích cục bộ"}</span>
        </div>
        <div class="doc-plan-list">${stepsHtml}</div>
        <div class="doc-plan-footer">
          <span style="font-size:11.5px;color:var(--p-muted);">Bỏ tick bước đã xong hoặc sửa số phút trước khi xếp lịch</span>
          <button type="button" class="btn btn-sm btn-primary" id="btnQuickCommitDocSteps">✨ Thêm &amp; Xếp lịch các bước đã chọn</button>
        </div>
      </div>`;

    aiPanelEl.querySelector("#btnQuickCommitDocSteps")?.addEventListener("click", async () => {
      const selectedSubtasks = plan.subtasks
        .map((st, idx) => {
          const chk = aiPanelEl.querySelector(`[data-quick-doc-chk="${idx}"]`)?.checked;
          const durVal = Number(aiPanelEl.querySelector(`[data-quick-doc-dur="${idx}"]`)?.value) || st.estimated_min || 60;
          return { ...st, checked: Boolean(chk), estimated_min: Math.max(15, Math.ceil(durVal / 15) * 15) };
        })
        .filter((s) => s.checked);

      if (selectedSubtasks.length === 0) {
        callbacks.onToast?.("Bạn hãy chọn ít nhất 1 bước công việc để xếp lịch.", "warn");
        return;
      }
      await callbacks.onCommitAttachmentSubtasks?.({
        subtasks: selectedSubtasks,
        doc_title: plan.doc_title || titleEl.value.trim(),
        deadline_date: explicitNoDeadline ? null : dueDateEl.value || weekendIso,
        deadline_time: explicitNoDeadline ? null : dueTimeEl.value || "23:59",
        suggested_priority: plan.suggested_priority || 4,
        source: "quick_add",
      });
    });
  };

  bodyEl.querySelector("#btnQuickGoFixed")?.addEventListener("click", () => callbacks.onOpenCommitmentsEditor?.());
  bodyEl.querySelector("#btnQuickGoHabits")?.addEventListener("click", () => callbacks.onOpenHabitsEditor?.());
  uploadDocBtn?.addEventListener("click", () => uploadDocInp?.click());
  uploadDocInp?.addEventListener("change", (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const lowerName = String(file.name || "").toLowerCase();
    const reader = new FileReader();
    aiPanelEl.hidden = false;
    aiPanelEl.innerHTML = `<div class="quick-add-ai-loading">📄 Đang đọc &amp; tách việc từ "${esc(file.name)}"...</div>`;
    reader.onload = async () => {
      try {
        const savedGeminiKey = localStorage.getItem("smartschedule_gemini_key") || "";
        const res = await api.decomposeAttachment({
          filename: file.name,
          content: String(reader.result || ""),
          prompt_hint: titleEl.value.trim(),
          gemini_api_key: (!state.chatBrainStatus?.has_env_key && savedGeminiKey) ? savedGeminiKey : undefined,
        });
        renderDocChecklistPanel(res);
      } catch (err) {
        aiPanelEl.innerHTML = `<div class="quick-add-ai-notice" style="color:var(--st-danger);">Lỗi đọc tệp: ${esc(err.message)}</div>`;
      }
    };
    if (lowerName.endsWith(".pdf")) reader.readAsDataURL(file);
    else reader.readAsText(file);
    e.target.value = "";
  });

  const syncDurationPills = () => {
    const val = Number(durEl.value);
    bodyEl.querySelectorAll("[data-quick-dur]").forEach((btn) => {
      btn.classList.toggle("active", Boolean(durEl.value) && Number(btn.getAttribute("data-quick-dur")) === val);
    });
  };

  const syncDeadlineChips = () => {
    const dVal = dueDateEl.value;
    clearDlBtn.hidden = !dVal && !dueTimeEl.value && !explicitNoDeadline;
    bodyEl.querySelectorAll("[data-quick-dl]").forEach((btn) => {
      const kind = btn.getAttribute("data-quick-dl");
      let active = false;
      if (kind === "none") active = explicitNoDeadline;
      else if (kind === "today") active = !explicitNoDeadline && dVal === todayIso;
      else if (kind === "tomorrow") active = !explicitNoDeadline && dVal === tomorrowIso;
      else if (kind === "weekend") active = !explicitNoDeadline && dVal === weekendIso;
      btn.classList.toggle("active", active);
    });
  };

  syncDurationPills();
  syncDeadlineChips();

  // Wire duration pills (toggle off if clicked twice)
  bodyEl.querySelectorAll("[data-quick-dur]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.getAttribute("data-quick-dur");
      if (durEl.value === target) {
        durEl.value = "";
      } else {
        durEl.value = target;
      }
      syncDurationPills();
    });
  });
  durEl.addEventListener("input", syncDurationPills);

  // Wire deadline chips & inputs
  bodyEl.querySelectorAll("[data-quick-dl]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const kind = btn.getAttribute("data-quick-dl");
      if (kind === "none") {
        if (explicitNoDeadline) {
          explicitNoDeadline = false;
        } else {
          explicitNoDeadline = true;
          dueDateEl.value = "";
          dueTimeEl.value = "";
        }
      } else {
        explicitNoDeadline = false;
        if (kind === "today") {
          dueDateEl.value = todayIso;
          dueTimeEl.value = dueTimeEl.value || "23:59";
        } else if (kind === "tomorrow") {
          dueDateEl.value = tomorrowIso;
          dueTimeEl.value = dueTimeEl.value || "21:00";
        } else if (kind === "weekend") {
          dueDateEl.value = weekendIso;
          dueTimeEl.value = dueTimeEl.value || "23:59";
        }
      }
      syncDeadlineChips();
    });
  });

  dueDateEl.addEventListener("change", () => {
    if (dueDateEl.value) {
      explicitNoDeadline = false;
      if (!dueTimeEl.value) dueTimeEl.value = "23:59";
    }
    syncDeadlineChips();
  });
  dueTimeEl.addEventListener("change", () => {
    if (dueTimeEl.value && !dueDateEl.value) {
      dueDateEl.value = todayIso;
      explicitNoDeadline = false;
    }
    syncDeadlineChips();
  });
  clearDlBtn.addEventListener("click", () => {
    explicitNoDeadline = false;
    dueDateEl.value = "";
    dueTimeEl.value = "";
    syncDeadlineChips();
  });

  const applyOptionToForm = (opt) => {
    if (!opt) return;
    selectedOptionId = opt.id;
    selectedMeta = opt;
    if (opt.title) titleEl.value = opt.title;
    if (opt.duration_min) durEl.value = String(opt.duration_min);
    if (opt.deadline_date) {
      explicitNoDeadline = false;
      dueDateEl.value = opt.deadline_date;
      dueTimeEl.value = opt.deadline_time || "23:59";
    } else {
      explicitNoDeadline = true;
      dueDateEl.value = "";
      dueTimeEl.value = "";
    }
    syncDurationPills();
    syncDeadlineChips();
    aiPanelEl.querySelectorAll(".quick-add-option-card").forEach((card) => {
      card.classList.toggle("selected", card.getAttribute("data-opt-id") === selectedOptionId);
    });
  };

  const buildNewTaskAndSubmit = ({ forceDefaults = false } = {}) => {
    const title = titleEl.value.trim();
    if (!title) {
      callbacks.onToast?.("Bạn hãy nhập tên công việc hoặc chọn 1 gợi ý AI nhé.", "warn");
      titleEl.focus();
      return;
    }

    const rawDurNum = Number(durEl.value);
    const durMin =
      rawDurNum > 0
        ? Math.max(15, Math.min(360, Math.ceil(rawDurNum / 15) * 15))
        : forceDefaults
          ? 60
          : null;

    if (!durMin) return;

    const useNoDl = explicitNoDeadline || (forceDefaults && !dueDateEl.value);
    const dueDate = useNoDl ? "" : dueDateEl.value;
    const dueTime = useNoDl ? "" : dueTimeEl.value || "23:59";

    if (dueDate) {
      const nowDt = resolveNowDate();
      const dueDt = parseLocalDateTime(dueDate, dueTime);
      if (dueDt && dueDt.getTime() <= nowDt.getTime()) {
        callbacks.onToast?.(
          "⏰ Hạn chót bạn chọn đã qua thời gian hiện tại rồi. Vui lòng chọn ngày/giờ ở tương lai.",
          "danger"
        );
        return;
      }
    }

    if (editingTask) {
      const nextSplit =
        selectedMeta && typeof selectedMeta.is_splittable === "boolean"
          ? selectedMeta.is_splittable
          : Boolean(editingTask.is_splittable);
      const updatedTask = {
        ...editingTask,
        title,
        duration_min: durMin,
        deadline_day: dueDate ? dateAndTimeToDeadlineDay(dueDate, state.commitments?.planning_week_start) : null,
        deadline_time: dueDate ? dueTime : null,
        due: dueDate ? `${dueDate}T${dueTime}:00+07:00` : null,
        priority: Number(selectedMeta?.priority) || editingTask.priority || 3,
        category: selectedMeta?.category || editingTask.category || "ASSIGNMENT",
        cognitive_load: Number(selectedMeta?.cognitive_load) || editingTask.cognitive_load || 2,
        preferred_window: selectedMeta?.preferred_window || editingTask.preferred_window || "ANYTIME",
        is_splittable: nextSplit,
        min_chunk_min: nextSplit ? editingTask.min_chunk_min || 45 : durMin,
        max_chunk_min: nextSplit ? editingTask.max_chunk_min || 90 : durMin,
      };
      callbacks.onSaveTask?.(updatedTask);
      return;
    }

    const isSplit =
      selectedMeta && typeof selectedMeta.is_splittable === "boolean"
        ? selectedMeta.is_splittable
        : durMin >= 90;

    const newTask = {
      task_id: `T${Date.now().toString().slice(-5)}`,
      title,
      duration_min: durMin,
      deadline_day: dueDate ? dateAndTimeToDeadlineDay(dueDate, state.commitments?.planning_week_start) : null,
      deadline_time: dueDate ? dueTime : null,
      due: dueDate ? `${dueDate}T${dueTime}:00+07:00` : null,
      priority: Number(selectedMeta?.priority) || 3,
      category: selectedMeta?.category || "ASSIGNMENT",
      cognitive_load: Number(selectedMeta?.cognitive_load) || 2,
      preferred_window: selectedMeta?.preferred_window || "ANYTIME",
      is_splittable: isSplit,
      work_rhythm: isSplit ? "BALANCED" : null,
      min_chunk_min: isSplit ? 45 : durMin,
      max_chunk_min: isSplit ? 90 : durMin,
      start_after: null,
      depends_on: [],
      buffer_mode: state.commitments?.buffer_mode || "HABIT",
    };

    callbacks.onAddTask?.(newTask);
  };

  const renderAiOptionsPanel = (res, { autoTriggered = false, missingLabels = [] } = {}) => {
    lastOptions = Array.isArray(res?.options) ? res.options : [];

    const missingNotice =
      autoTriggered && missingLabels.length
        ? `<div class="quick-add-ai-notice">
             <span>Chọn 1 khung giờ gợi ý bên dưới:</span>
             ${
               titleEl.value.trim()
                 ? `<button type="button" class="btn btn-sm btn-ghost" id="btnQuickTaskForceAdd">Bỏ qua &amp; thêm mặc định (60p)</button>`
                 : ""
             }
           </div>`
        : "";

    const formatOptionTime = (opt) => {
      const raw = String(opt?.deadline_label_vi || "").trim();
      if (!raw || raw.toLowerCase().includes("linh hoạt")) {
        return "Tự chọn giờ trống";
      }
      return raw;
    };

    const applyBtnLabel = editingTask ? "Chọn" : "Chọn &amp; Thêm";

    aiPanelEl.hidden = false;
    aiPanelEl.innerHTML = `
      <div class="quick-add-ai-head">
        <strong style="font-size:15px;">Gợi ý khung giờ</strong>
        <button type="button" class="btn btn-sm btn-ghost" id="btnQuickRefreshSuggest" title="Tạo lại gợi ý khác">↻ Làm mới</button>
      </div>
      ${missingNotice}
      <div class="quick-add-options-list">
        ${lastOptions
          .map(
            (opt) => `
            <div class="quick-add-option-card ${selectedOptionId === opt.id ? "selected" : ""}" data-opt-id="${esc(opt.id)}" role="button" tabindex="0">
              <div class="quick-add-option-top">
                <div class="quick-add-option-title">${esc(opt.title)}</div>
                <button type="button" class="btn btn-sm btn-primary" data-apply-option="${esc(opt.id)}">${applyBtnLabel}</button>
              </div>
              <div class="quick-add-option-meta">
                <span>📅 ${esc(formatOptionTime(opt))}</span>
                <span class="mono">⏱️ ${Number(opt.duration_min || 60)}p</span>
              </div>
            </div>`
          )
          .join("")}
      </div>
    `;

    aiPanelEl.querySelector("#btnQuickTaskForceAdd")?.addEventListener("click", () => {
      buildNewTaskAndSubmit({ forceDefaults: true });
    });
    aiPanelEl.querySelector("#btnQuickRefreshSuggest")?.addEventListener("click", () => {
      fetchAiSuggestions({ autoTriggered: false });
    });

    aiPanelEl.querySelectorAll(".quick-add-option-card").forEach((card) => {
      const optId = card.getAttribute("data-opt-id");
      const opt = lastOptions.find((o) => o.id === optId);
      if (!opt) return;
      card.addEventListener("click", (e) => {
        if (e.target.closest("[data-apply-option]")) return;
        applyOptionToForm(opt);
      });
      card.addEventListener("keydown", (e) => {
        if (e.isComposing) return;
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          applyOptionToForm(opt);
        }
      });
    });

    aiPanelEl.querySelectorAll("[data-apply-option]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const optId = btn.getAttribute("data-apply-option");
        const opt = lastOptions.find((o) => o.id === optId);
        if (!opt) return;
        applyOptionToForm(opt);
        buildNewTaskAndSubmit({ forceDefaults: false });
      });
    });
  };

  const fetchAiSuggestions = async ({ autoTriggered = false, missingLabels = [] } = {}) => {
    if (busySuggest) return;
    busySuggest = true;
    suggestBtn.disabled = true;
    aiPanelEl.hidden = false;
    aiPanelEl.innerHTML = `<div class="quick-add-ai-loading">✨ Đang phân tích công việc &amp; quét lịch trống để gợi ý 3 phương án...</div>`;

    try {
      const savedGeminiKey = localStorage.getItem("smartschedule_gemini_key") || "";
      const durNum = Number(durEl.value);
      const res = await api.suggestTaskOptions({
        title: titleEl.value.trim(),
        duration_min: durNum > 0 ? durNum : null,
        deadline_date: explicitNoDeadline ? null : dueDateEl.value || null,
        deadline_time: explicitNoDeadline ? null : dueTimeEl.value || null,
        commitments: state.commitments,
        tasks: state.tasks,
        pinned_blocks: state.pinnedBlocks,
        current_schedule: state.currentSchedule,
        gemini_api_key: (!state.chatBrainStatus?.has_env_key && savedGeminiKey) ? savedGeminiKey : undefined,
      });
      renderAiOptionsPanel(res, { autoTriggered, missingLabels });
    } catch (err) {
      aiPanelEl.innerHTML = `<div class="quick-add-ai-notice" style="color:var(--st-danger);">Không tải được gợi ý AI: ${esc(err.message)}</div>`;
    } finally {
      busySuggest = false;
      suggestBtn.disabled = false;
    }
  };

  suggestBtn.addEventListener("click", () => fetchAiSuggestions({ autoTriggered: false }));

  // Close buttons inside this modal
  modalRoot.querySelectorAll('[data-close-modal="quickAddTaskModal"]').forEach((btn) => {
    btn.addEventListener("click", () => modalRoot.classList.remove("open"));
  });

  formEl.addEventListener("submit", (e) => {
    e.preventDefault();
    const title = titleEl.value.trim();
    const durNum = Number(durEl.value);
    const hasDur = Boolean(durEl.value) && durNum > 0;
    const hasDl = Boolean(dueDateEl.value) || explicitNoDeadline;

    const missingLabels = [];
    if (!title) missingLabels.push("tên việc");
    if (!hasDur) missingLabels.push("thời lượng");
    if (!hasDl) missingLabels.push("hạn chót");

    if (missingLabels.length > 0) {
      fetchAiSuggestions({ autoTriggered: true, missingLabels });
      return;
    }

    buildNewTaskAndSubmit({ forceDefaults: false });
  });
}
