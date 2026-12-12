/**
 * Conversational Scheduling Assistant (Main Spacious Chat View + Right Calendar Copilot).
 * Synchronizes state across #viewChat and #calendarCopilotDrawer in real time, supports
 * multi-turn slot filling, SHA-256 task keyword traceability, hidden criteria tuning,
 * remaining-time + habit buffer re-estimation, and Deadlock/Past-Time edge cases.
 */

import { findChatMessageById, state } from "./state.js";
import { CATEGORY_LABELS, WINDOW_LABELS, computeBufferPreview, esc, renderAttachmentBoxHtml } from "./utils.js";

function _renderThinkingStage(thinkingSummary) {
  if (!state.developerMode || !thinkingSummary) return "";
  const pruned = Array.isArray(thinkingSummary.pruned_algorithms)
    ? thinkingSummary.pruned_algorithms.map((p) => (typeof p === "string" ? p : p?.key || "")).filter(Boolean).join(", ")
    : "EDF, WSPT, LST";
  const selected = thinkingSummary.selected_algorithm || state.activeSolver || "SCORED_GREEDY";

  const patternRules = Array.isArray(thinkingSummary.pattern_rules) ? thinkingSummary.pattern_rules : [];
  const patternRulesHtml = patternRules.length
    ? `<div class="thinking-pattern-rules">
         <div class="thinking-pattern-title">🔗 Pattern → Quy tắc Logic Tất định:</div>
         <div class="thinking-pattern-list">
           ${patternRules
             .map(
               (r) => `
             <div class="thinking-pattern-item">
               <span class="badge badge-info mono">${esc(r.pattern_id || "P?")}</span>
               <strong>${esc(r.pattern_name || "")}</strong>
               <code class="mono">${esc(r.deterministic_rule || "")}</code>
             </div>`
             )
             .join("")}
         </div>
       </div>`
    : "";

  return `
    <details class="chat-thinking-stage" open>
      <summary class="chat-thinking-summary">
        <span class="chat-thinking-title">💭 ${esc(thinkingSummary.headline_vi || "Quá trình suy nghĩ & chọn thuật toán")}</span>
        <span class="badge badge-info mono">${esc(selected)}</span>
      </summary>
      <div class="chat-thinking-body">
        <div class="chat-thinking-step">
          <strong>1. Đọc ngữ cảnh & tiêu chí ẩn:</strong>
          <span>${esc(thinkingSummary.context_summary_vi || "")}</span>
        </div>
        <div class="chat-thinking-step">
          <strong>2. Sàng lọc tập thuật toán:</strong>
          <span>${esc(thinkingSummary.algorithm_summary_vi || "")}</span>
        </div>
        <div class="chat-thinking-step">
          <strong>3. Kết quả thực thi:</strong>
          <span>${esc(thinkingSummary.outcome_summary_vi || "")}</span>
        </div>
        ${patternRulesHtml}
        <div class="chat-thinking-pills mono">
          <span class="thinking-pill is-pruned" title="Trường hợp tốt nhất của nhóm này vẫn kém hơn trường hợp tệ nhất của nhóm có nhịp sinh học">Đã loại: ${esc(pruned)}</span>
          <span class="thinking-pill is-selected">Tối ưu: ${esc(selected)}</span>
        </div>
      </div>
    </details>`;
}

function _renderHiddenParamDebugCard(task) {
  if (!state.developerMode || !task) return "";
  const prev = computeBufferPreview(task.duration_min, task.cognitive_load || 2, state.commitments);
  const effectiveMult = task.buffer_mode === "NONE" ? 1.0 : Number(task.buffer_multiplier > 1 ? task.buffer_multiplier : prev.mult);
  const plannedMin = task.buffer_mode === "NONE" ? task.duration_min : Math.ceil((Number(task.duration_min || 60) * effectiveMult) / 15) * 15;
  const hashShort = task.trace_hash ? String(task.trace_hash).slice(0, 10) : "—";
  const splitTxt = task.is_splittable
    ? `Chia nhỏ (${task.work_rhythm || "BALANCED"}: ${task.min_chunk_min || 45}–${task.max_chunk_min || 90}p)`
    : "Giữ liền 1 khối (Atomic)";

  const dagTxt = Array.isArray(task.depends_on) && task.depends_on.length ? task.depends_on.join(", ") : "Độc lập";
  const avoidTxt = Array.isArray(task.avoid_windows) && task.avoid_windows.length ? task.avoid_windows.join(", ") : "";

  return `
    <div class="dev-hidden-card">
      <div class="dev-hidden-title">🛠️ Thông số ẩn của công việc</div>
      <div class="dev-hidden-grid mono">
        <span>SHA-256: <strong>${esc(hashShort)}</strong></span>
        <span>Nhịp sinh học: <strong>${esc(WINDOW_LABELS[task.preferred_window || "ANYTIME"] || task.preferred_window || "ANYTIME")}</strong></span>
        <span>Cường độ: <strong>L${task.cognitive_load || 2} · P${task.priority || 3}</strong></span>
        <span>Fallacy Buffer: <strong>${task.duration_min}p → ${plannedMin}p (×${effectiveMult.toFixed(2)})</strong></span>
        <span>Tách task: <strong>${esc(splitTxt)}</strong></span>
        <span>Phụ thuộc DAG: <strong>${esc(dagTxt)}</strong></span>
        ${avoidTxt ? `<span>Khung né: <strong>${esc(avoidTxt)}</strong></span>` : ""}
      </div>
    </div>`;
}

function _renderEdgeCaseCard(edgeCase, msgId = "") {
  if (!edgeCase || !["DEADLOCK", "PAST_TIME"].includes(edgeCase.type)) return "";
  if (edgeCase.resolved) {
    return `
      <div class="chat-alert-card chat-alert-ok">
        <strong>✅ Đã xử lý gỡ kẹt</strong>
        <p>Đã áp dụng: <strong>${esc(edgeCase.resolved.label || "Phương án gỡ kẹt")}</strong></p>
      </div>`;
  }
  const isDeadlock = edgeCase.type === "DEADLOCK";
  const cls = isDeadlock ? "chat-alert-danger" : "chat-alert-warn";
  const title = isDeadlock
    ? "🚨 Lịch bị kẹt / Trùng hạn chót"
    : "⏰ Thời gian đặt lịch đã qua";
  const buttons = (edgeCase.suggestions || [])
    .map(
      (s, i) => `
      <button type="button"
              class="btn btn-sm ${i === 0 ? "btn-primary" : ""}"
              data-edge-msg-id="${esc(msgId || "")}"
              data-edge-label="${esc(s.label || "")}"
              data-edge-action="${esc(s.action || "PROMPT")}"
              data-edge-prompt="${esc(s.prompt || "")}"
              data-edge-opt-id="${esc(s.option_id || "")}"
              data-edge-opt-code="${esc(s.option_code || "")}"
              data-edge-opt-task="${esc(s.target_task_id || "")}">
        ${esc(s.label)}
      </button>`
    )
    .join("");

  return `
    <div class="chat-alert-card ${cls}">
      <strong>${title}</strong>
      <p>${esc(edgeCase.message_vi)}</p>
      ${buttons ? `<div class="chat-chip-row">${buttons}</div>` : ""}
    </div>`;
}

function _renderProposalBundle(msg) {
  const bundle = msg.proposalBundle;
  if (!bundle) return "";
  if (bundle.status === "SUPERSEDED") {
    return `
      <div class="chat-meta-card" style="margin-top:8px;opacity:0.75;">
        🔄 Đã thay thế bằng bộ phương án mới bên dưới theo yêu cầu của bạn.
      </div>`;
  }
  if (bundle.status === "ACCEPTED") {
    return `
      <div class="chat-meta-card" style="margin-top:8px;border-color:rgba(46,111,64,.35);background:var(--p-ok-bg);display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
        <span>✅ Đã xác nhận cập nhật lịch: <strong>${esc(bundle.acceptedLabel || "Phương án đã chọn")}</strong></span>
        <button type="button" class="btn btn-sm btn-ghost" data-undo-accepted-option title="Khôi phục lại lịch trước đó">↩ Hoàn tác</button>
      </div>`;
  }

  const opts = Array.isArray(bundle.options) ? bundle.options : [];
  const cardsHtml = opts
    .map(
      (opt, idx) => {
        const changesList = Array.isArray(opt.changes_vi) && opt.changes_vi.length
          ? opt.changes_vi
              .map((line) => `<div>${esc(line).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")}</div>`)
              .join("")
          : esc(opt.diff_tag_vi || opt.placement_summary_vi || "");
        return `
      <div class="chat-option-card">
        <div class="chat-option-card-top">
          <span class="chat-option-title">Phương án ${opt.option_number || idx + 1}</span>
          ${opt.badge_vi ? `<span class="chat-option-eye">${esc(opt.badge_vi)}</span>` : ""}
        </div>
        <div class="chat-option-diff">${changesList}</div>
        <div class="chat-option-card-actions">
          <button type="button"
                  class="btn btn-sm btn-ghost chat-option-direct-btn"
                  data-preview-opt-id="${esc(opt.option_id)}"
                  data-preview-msg-id="${esc(msg.id)}">👁️ Xem trước</button>
          <button type="button"
                  class="btn btn-sm btn-primary chat-option-direct-btn"
                  data-accept-opt-id="${esc(opt.option_id)}"
                  data-accept-msg-id="${esc(msg.id)}">✓ Chọn ngay</button>
        </div>
      </div>`;
      }
    )
    .join("");

  return `
    <div class="chat-proposal-wrap">
      ${cardsHtml ? `<div class="chat-option-cards-grid">${cardsHtml}</div>` : ""}
      <div class="chat-options-footer">
        ${
          opts.length > 0
            ? `<button type="button" class="btn btn-sm btn-tonal" data-regen-options-msg="${esc(msg.id)}">
                 🔄 Đề xuất thêm 1–3 option khác
               </button>`
            : ""
        }
        <button type="button" class="btn btn-sm" data-open-workbench-msg="${esc(msg.id)}">
          🛠️ Tự chỉnh thủ công
        </button>
      </div>
    </div>`;
}

function _renderMessageBubble(msg) {
  if (msg.role === "user") {
    const userAtts = Array.isArray(msg.attachments) ? msg.attachments : [];
    const attsHtml = userAtts.length
      ? `<div class="chat-user-attachments">${userAtts
          .map((att) => renderAttachmentBoxHtml(att, { compact: true }))
          .join("")}</div>`
      : "";
    const textTrim = String(msg.text || "").trim();
    const bubbleHtml = textTrim ? `<div class="chat-bubble user">${esc(textTrim)}</div>` : "";
    return `
      <div class="chat-msg chat-msg-user">
        ${attsHtml}
        ${bubbleHtml}
      </div>`;
  }

  const chipsHtml = msg.conflictResolved
    ? `<div class="chat-chip-row"><span class="badge badge-ok">✅ Đã áp dụng phương án xử lý xung đột</span></div>`
    : (msg.quickChips || [])
        .map(
          (ch) => `
      <button type="button"
              class="chat-quick-chip"
              data-chat-chip-prompt="${esc(ch.prompt || ch.label)}"
              data-chat-chip-mode="${esc(ch.mode_hint || "")}"
              data-chat-chip-msg="${esc(msg.id)}"
              data-chat-chip-conflict="${(msg.conflict === "DEFINITION_OVERLAP" || ch.is_conflict_fix) ? "1" : "0"}">
        ${esc(ch.label)}
      </button>`
        )
        .join("");

  const postActionsHtml = (msg.postActions || [])
    .filter((act) => !(act.action === "OPEN_CALENDAR" && state.activeView === "calendar"))
    .map((act) => {
      const isPrimary = act.action === "OPEN_CALENDAR";
      return `
        <button type="button"
                class="btn btn-sm ${isPrimary ? "btn-primary" : ""}"
                data-chat-post-action="${esc(act.action)}"
                data-chat-post-task="${esc(act.task_id || "")}">
          ${esc(act.label)}
        </button>`;
    })
    .join("");

  const remHtml = msg.remainingEstimation?.explanation_vi
    ? `<div class="chat-meta-card" style="font-size:12px;">⏱️ ${esc(msg.remainingEstimation.explanation_vi)}</div>`
    : "";

  const finalizedHtml = "";

  const tracedTaskObj = msg.tracedTaskId
    ? (state.tasks || []).find((t) => t.task_id === msg.tracedTaskId)
    : null;

  const metaParts = [];
  if (msg.attachmentDigest?.filename) {
    const msCount = Array.isArray(msg.attachmentDigest.milestones) ? msg.attachmentDigest.milestones.length : 0;
    const dgFiles = Array.isArray(msg.attachmentDigest.filenames) && msg.attachmentDigest.filenames.length
      ? msg.attachmentDigest.filenames
      : [msg.attachmentDigest.filename];
    metaParts.push(
      `<div class="chat-meta-card">
         <div class="att-file-tray" style="margin-bottom:6px;">
           ${dgFiles.map((fn) => renderAttachmentBoxHtml({ filename: fn }, { compact: true })).join("")}
         </div>
         <div><strong>Đề bài đính kèm:</strong> ${msCount} phần · gợi ý ~<strong>${esc(msg.attachmentDigest.suggested_total_min || 0)}p</strong></div>
       </div>`
    );
  }
  if (msg.attachmentPlan?.ok && Array.isArray(msg.attachmentPlan.subtasks) && msg.attachmentPlan.subtasks.length) {
    const plan = msg.attachmentPlan;
    const planFiles = Array.isArray(plan.filenames) && plan.filenames.length ? plan.filenames : [plan.filename];
    if (plan.committed) {
      const totalC = plan.committedCount || plan.subtasks.length;
      const unplacedC = Number(plan.unplacedCount || 0);
      const placedC = plan.placedCount !== undefined ? Number(plan.placedCount) : totalC;
      const isPartialOrZero = unplacedC > 0;
      metaParts.push(
        `<div class="chat-meta-card${isPartialOrZero ? " is-warn" : ""}" style="${isPartialOrZero ? "" : "background:var(--p-ok-bg);border-color:rgba(46,111,64,.35);"}">
           <div class="att-file-tray" style="margin-bottom:6px;">
             ${planFiles.map((fn) => renderAttachmentBoxHtml({ filename: fn }, { compact: true })).join("")}
           </div>
           <div>${
             isPartialOrZero
               ? `⚠️ Đã xếp <strong>${placedC}/${totalC} bước</strong> từ ${planFiles.length > 1 ? `${planFiles.length} tệp` : `tệp <strong>${esc(plan.filename)}</strong>`} (${unplacedC} bước không đủ giờ trống trước hạn — xem mục <strong>Chưa xếp được</strong> / Đề xuất gia hạn).`
               : `✅ Đã xếp <strong>${totalC} bước</strong> từ ${planFiles.length > 1 ? `${planFiles.length} tệp` : `tệp <strong>${esc(plan.filename)}</strong>`} vào lịch trình!`
           }</div>
         </div>`
      );
    } else {
      const stepRows = plan.subtasks
        .map(
          (st, idx) => `
        <div class="doc-plan-row">
          <input type="checkbox" data-doc-plan-chk="${esc(msg.id)}:${idx}" ${st.checked !== false ? "checked" : ""} />
          <div class="doc-plan-row-title">
            ${idx + 1}. ${esc(st.title)}
            ${st.depends_on_prev ? `<span class="badge badge-info" style="font-size:10px;padding:1px 5px;margin-left:4px;">Sau #${idx}</span>` : ""}
          </div>
          <span class="badge badge-neutral" style="font-size:10px;">${st.cognitive_load === 3 ? "Sâu" : st.cognitive_load === 1 ? "Nhẹ" : "Vừa"}</span>
          <input type="number" class="input mono doc-plan-dur" data-doc-plan-dur="${esc(msg.id)}:${idx}" min="15" max="240" step="15" value="${Number(st.estimated_min || 60)}" />
          <span style="font-size:11px;color:var(--p-muted);">p</span>
        </div>`
        )
        .join("");
      const docWarnMsg = plan.deadline_warning_vi || plan.capacity_warning_vi || "";
      metaParts.push(`
        <div class="doc-plan-card" data-doc-plan-wrap="${esc(msg.id)}">
          <div class="doc-plan-head">
            <strong>📋 Checklist các bước (${planFiles.length > 1 ? `${planFiles.length} tệp` : esc(plan.filename)})</strong>
            <span style="font-size:11px;color:var(--p-muted);">${plan.engine === "gemini" ? "✨ AI phân tích" : "⚙️ Tự động cục bộ"}</span>
          </div>
          <div class="att-file-tray">${planFiles.map((fn) => renderAttachmentBoxHtml({ filename: fn }, { compact: true })).join("")}</div>
          <div class="doc-plan-list">${stepRows}</div>
          ${docWarnMsg ? `<div class="chat-meta-card is-warn" style="margin:6px 0 2px;">${esc(docWarnMsg)}</div>` : ""}
          <div class="doc-plan-footer">
            <label style="font-size:11.5px;display:inline-flex;align-items:center;gap:6px;">
              <span>Hạn chót:</span>
              <input type="date" class="input mono" data-doc-plan-date="${esc(msg.id)}" value="${esc(plan.detected_deadline_date || "")}" style="min-height:28px;padding:2px 6px;font-size:11.5px;" />
            </label>
            <button type="button" class="btn btn-sm btn-primary" data-commit-doc-plan="${esc(msg.id)}">✨ Xếp lịch các bước đã chọn</button>
          </div>
        </div>`);
    }
  }
  if (msg.adaptation?.preference_shifts?.length) {
    const shiftText = msg.adaptation.preference_shifts
      .map((s) => s.message_vi || s.reason_vi || s.shift || "")
      .filter(Boolean)
      .slice(0, 2)
      .join(" · ");
    if (shiftText) {
      metaParts.push(`<div class="chat-meta-card">🔄 ${esc(shiftText)}</div>`);
    }
  }
  if (msg.unplacedNote) {
    metaParts.push(
      `<div class="chat-meta-card is-warn">${esc(msg.unplacedNote)}</div>`
    );
  }
  if (msg.chatEngine?.error_vi) {
    const simpleErr = msg.chatEngine.error_code === "INVALID_API_KEY" ? "API key không hợp lệ." : "Hệ thống quá tải.";
    metaParts.push(
      `<div class="chat-meta-card is-warn">${esc(simpleErr)}</div>`
    );
  }

  const engineTagHtml =
    state.developerMode && msg.chatEngine
      ? `<div style="margin-top:6px;font-size:11px;color:var(--p-muted);display:flex;align-items:center;gap:6px;">
           ${
             msg.chatEngine.mode === "gemini" || msg.chatEngine.mode === "deepseek"
               ? `<span>✨ ${esc(msg.chatEngine.model || (msg.chatEngine.mode === "deepseek" ? "DeepSeek AI" : "Gemini AI"))}</span>`
               : `<span>⚙️ Offline${msg.chatEngine.error_code ? ` (${esc(msg.chatEngine.error_code)})` : ""}</span>`
           }
         </div>`
      : "";

  const hasPendingProposal = Boolean(msg.proposalBundle && msg.proposalBundle.status !== "ACCEPTED");

  return `
    <div class="chat-msg chat-msg-ai">
      <div class="chat-avatar" aria-hidden="true">AI</div>
      <div class="chat-bubble ai">
        ${_renderThinkingStage(msg.thinkingSummary)}
        ${finalizedHtml}
        <div class="chat-ai-text">${esc(msg.text).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/\n/g, "<br>")}</div>
        ${metaParts.join("")}
        ${remHtml}
        ${_renderProposalBundle(msg)}
        ${_renderHiddenParamDebugCard(tracedTaskObj)}
        ${chipsHtml ? `<div class="chat-chip-row">${chipsHtml}</div>` : ""}
        ${!hasPendingProposal && postActionsHtml ? `<div class="chat-post-actions">${postActionsHtml}</div>` : ""}
        ${engineTagHtml}
      </div>
    </div>`;
}

function _getChannelSlice(channel = "main") {
  const isCopilot = channel === "copilot";
  return {
    isCopilot,
    messages: isCopilot ? (state.copilotMessages || []) : (state.chatMessages || []),
    modeHint: isCopilot ? (state.copilotModeHint || "AUTO") : (state.chatModeHint || "AUTO"),
    pendingDraft: isCopilot ? state.copilotPendingDraft : state.pendingChatDraft,
    pendingAttachments: isCopilot ? (state.copilotPendingAttachments || []) : (state.pendingAttachments || []),
    setModeHint: (v) => {
      if (isCopilot) state.copilotModeHint = v;
      else state.chatModeHint = v;
    },
    setPendingDraft: (v) => {
      if (isCopilot) state.copilotPendingDraft = v;
      else state.pendingChatDraft = v;
    },
    setPendingAttachments: (v) => {
      if (isCopilot) state.copilotPendingAttachments = v;
      else state.pendingAttachments = v;
    },
  };
}

function _renderSuggestionCards(compact = false, activeModeHint = "AUTO") {
  return `
    <div class="chat-suggestions ${compact ? "is-compact" : ""}">
      <button type="button" class="chat-suggest-card ${activeModeHint === "ADD_RECURRING" ? "active" : ""}" data-suggest-mode="ADD_RECURRING">
        <div class="chat-suggest-icon">🔁</div>
        <div class="chat-suggest-copy">
          <strong>Thêm / Đổi lịch lặp hằng ngày</strong>
          <span>Lớp học, bữa ăn, giờ ngủ, tập thể dục lặp lại theo tuần</span>
        </div>
      </button>
      <button type="button" class="chat-suggest-card ${activeModeHint === "ADD_TASK" ? "active" : ""}" data-suggest-mode="ADD_TASK">
        <div class="chat-suggest-icon">📌</div>
        <div class="chat-suggest-copy">
          <strong>Thêm / Chỉnh 1 công việc riêng biệt</strong>
          <span>Bài tập, ôn thi, đồ án với thời gian bắt đầu – kết thúc hoặc hạn chót</span>
        </div>
      </button>
    </div>`;
}

function _renderChatSurface(container, { compact = false, channel = "main" } = {}) {
  if (!container) return;
  const ch = _getChannelSlice(channel);
  const hasMessages = ch.messages.length > 0;
  const modeLabels = {
    AUTO: "Tự động hiểu",
    ADD_RECURRING: "🔁 Lịch lặp hằng ngày",
    ADD_TASK: "📌 Công việc riêng",
    MODIFY_HIDDEN: "🧠 Chỉnh tiêu chí ẩn",
    ADJUST_DEADLINE: "⏳ Đổi deadline",
  };
  const modePlaceholders = {
    AUTO: "VD: Làm bài tập môn Computational Thinking, từ 19h ngày thứ 3, tới 21h ngày thứ 5, cần thực hiện trong 2 tiếng...",
    ADD_RECURRING: "Nhập tên lịch lặp & khung giờ (VD: Tập gym từ 17:30 đến 18:30 thứ 2, 4, 6)...",
    ADD_TASK: "Nhập việc cần làm, khung giờ hoặc thời lượng & hạn chót (VD: Làm bài tập Giải tích 2 tiếng trước 21h thứ 5)...",
  };

  const aiStatus = state.chatBrainStatus || {};
  const hasLocalKey = Boolean(
    localStorage.getItem("smartschedule_gemini_key") || localStorage.getItem("smartschedule_deepseek_key")
  );
  const keyFailed = aiStatus.key_valid === false;
  const llmOn = !keyFailed && Boolean(aiStatus.llm_active || hasLocalKey);
  const activeProvider =
    aiStatus.provider === "deepseek" ||
    (aiStatus.provider !== "gemini" && localStorage.getItem("smartschedule_ai_provider") === "deepseek")
      ? "deepseek"
      : "gemini";
  const providerLabel = activeProvider === "deepseek" ? "DeepSeek" : "Gemini";
  const defaultModelLabel = activeProvider === "deepseek" ? "deepseek-chat" : "flash";
  const aiBadgeHtml = keyFailed
    ? `<span class="badge badge-danger" title="${esc(aiStatus.error_vi || "API Key không hợp lệ")}">❌ ${providerLabel} Key lỗi · Mở ⚙️ để kiểm tra</span>`
    : llmOn
      ? `<span class="badge badge-ok" title="Chatbot đang dùng ${providerLabel} AI để hiểu ngữ cảnh tự nhiên">✨ AI ${providerLabel} (${esc(aiStatus.model || defaultModelLabel)})</span>`
      : `<span class="badge badge-warn" title="Chưa có API Key — mở Cài đặt (⚙️) để dán Gemini hoặc DeepSeek Key">⚙️ Chế độ Offline (Regex) · Dán Gemini/DeepSeek Key ở ⚙️</span>`;

  const heroHtml = !hasMessages && !compact
    ? `
      <div class="chat-empty-hero">
        <div class="chat-hero-badge">Trợ lý xếp lịch · ${aiBadgeHtml}</div>
        <h1>Hôm nay bạn muốn sắp xếp lịch trình thế nào?</h1>
        <p>Nhắn tự nhiên việc cần làm cùng khung giờ (hoặc hạn chót). Nếu thiếu thông tin, mình sẽ hỏi lại ngắn gọn.</p>
        ${_renderSuggestionCards(false, ch.modeHint)}
      </div>`
    : "";

  const clearBtnDisabled = hasMessages ? "" : "disabled";
  const clearBtnTitle = hasMessages
    ? "Xóa lịch sử đoạn chat này (giữ nguyên lịch)"
    : "Chưa có tin nhắn nào trong đoạn chat này";
  const copilotHeaderHtml = compact
    ? `
      <div class="copilot-head">
        <div>
          <strong>Trợ lý tinh chỉnh lịch tuần</strong>
          <div style="font-size:11.5px;color:var(--p-muted);">Khung trò chuyện riêng trên lịch tuần</div>
        </div>
        <div style="display:flex;gap:6px;align-items:center;">
          <button type="button" class="btn btn-sm btn-clear-chat" data-clear-chat-history title="${clearBtnTitle}" ${clearBtnDisabled}>🧹 Xóa chat</button>
          <button type="button" class="btn btn-sm btn-ghost" id="btnToggleCopilotDrawer" title="Thu gọn trợ lý để mở rộng lịch trình" aria-label="Thu gọn trợ lý">⇥</button>
        </div>
      </div>
      ${!hasMessages ? _renderSuggestionCards(true, ch.modeHint) : ""}`
    : `<div class="chat-full-head">
         <span style="font-size:12px;color:var(--p-muted);display:flex;align-items:center;gap:8px;flex-wrap:wrap;">Lịch sử trò chuyện được giữ tự động qua F5 ${aiBadgeHtml}</span>
         <button type="button" class="btn btn-sm btn-clear-chat" data-clear-chat-history title="${clearBtnTitle}" ${clearBtnDisabled}>🧹 Xóa chat</button>
       </div>`;

  const streamHtml = hasMessages
    ? `<div class="chat-messages-stream" data-chat-stream>${ch.messages.map(_renderMessageBubble).join("")}</div>`
    : compact
      ? `<div class="chat-messages-stream is-empty-compact" data-chat-stream>
           <div class="chat-compact-hint">Chọn một gợi ý ở trên hoặc gõ yêu cầu chỉnh sửa lịch vào ô bên dưới nhé.</div>
         </div>`
      : "";

  const activeModeBadge = ch.modeHint !== "AUTO"
    ? `<div class="chat-mode-pill">
         <span>Chế độ: <strong>${esc(modeLabels[ch.modeHint] || ch.modeHint)}</strong></span>
         <button type="button" data-clear-chat-mode aria-label="Bỏ chế độ">✕</button>
       </div>`
    : "";

  const pendingBadge = ch.pendingDraft
    ? `<div class="chat-mode-pill is-pending">
         <span>Đang bổ sung thông tin cho: <strong>${esc(ch.pendingDraft.title || "lịch mới")}</strong></span>
         <button type="button" data-cancel-pending-draft aria-label="Hủy thao tác đang dở">✕ Hủy</button>
       </div>`
    : "";

  const pendingAttachBoxes = ch.pendingAttachments.length
    ? `<div class="att-file-tray">${ch.pendingAttachments
        .map((att, idx) =>
          renderAttachmentBoxHtml(att, {
            removeAttr: "data-remove-attachment",
            removeVal: idx,
            compact,
          })
        )
        .join("")}</div>`
    : "";

  const prevInput = container.querySelector("[data-chat-input]");
  const preservedDraft = prevInput ? prevInput.value : "";
  const hadFocus = Boolean(prevInput && document.activeElement === prevInput);
  const selStart = prevInput?.selectionStart ?? preservedDraft.length;
  const selEnd = prevInput?.selectionEnd ?? preservedDraft.length;

  const prevScrollBox = container.querySelector("[data-chat-scroll]");
  const hadPrevScroll = Boolean(prevScrollBox);
  const prevScrollTop = prevScrollBox ? prevScrollBox.scrollTop : 0;
  const wasNearBottom =
    !prevScrollBox ||
    prevScrollBox.scrollHeight - prevScrollBox.scrollTop - prevScrollBox.clientHeight <= 36;
  const msgs = ch.messages;
  const lastMsg = msgs[msgs.length - 1];
  const nextSig = `${channel}:${msgs.length}:${lastMsg?.id || ""}:${state.chatBusy ? 1 : 0}`;
  const prevSig = container._chatScrollSig;
  container._chatScrollSig = nextSig;

  container.innerHTML = `
    <div class="chat-surface ${compact ? "is-copilot" : "is-full"}">
      ${copilotHeaderHtml}
      <div class="chat-scroll-area" data-chat-scroll>
        ${heroHtml}
        ${streamHtml}
      </div>
      <div class="chat-composer-wrap" data-chat-dropzone>
        ${pendingAttachBoxes}
        ${activeModeBadge || pendingBadge ? `<div class="chat-status-pills">${activeModeBadge}${pendingBadge}</div>` : ""}
        <form class="chat-composer-form" data-chat-form>
          <input type="file" data-chat-file-input accept=".ics,.txt,.md,.pdf" multiple hidden />
          <button type="button" class="btn btn-ghost btn-icon chat-attach-btn" data-chat-attach-trigger title="Đính kèm lịch .ics hoặc nhiều đề bài (.pdf, .md, .txt)" aria-label="Đính kèm tệp" ${state.chatBusy ? "disabled" : ""}>📎</button>
          <textarea class="chat-input"
                    data-chat-input
                    rows="${compact ? 2 : 1}"
                    placeholder="${esc(modePlaceholders[ch.modeHint] || modePlaceholders.AUTO)}"
                    ${state.chatBusy ? "disabled" : ""}></textarea>
          <button type="submit" class="btn btn-primary chat-send-btn" ${state.chatBusy ? "disabled" : ""}>
            ${state.chatBusy ? "Đang xếp..." : "Gửi"}
          </button>
        </form>
      </div>
    </div>`;

  const nextInput = container.querySelector("[data-chat-input]");
  if (nextInput && preservedDraft) {
    nextInput.value = preservedDraft;
  }
  if (nextInput && hadFocus && !state.chatBusy) {
    nextInput.focus();
    try {
      nextInput.setSelectionRange(selStart, selEnd);
    } catch {}
  }

  const scrollBox = container.querySelector("[data-chat-scroll]");
  if (scrollBox) {
    scrollBox.style.scrollBehavior = "auto";
    if (!hadPrevScroll || nextSig !== prevSig) {
      scrollBox.scrollTop = scrollBox.scrollHeight;
    } else {
      scrollBox.scrollTop = wasNearBottom ? scrollBox.scrollHeight : prevScrollTop;
    }
  }
}

function _wireChatContainer(container, callbacks, channel = "main") {
  if (!container) return;
  const ch = _getChannelSlice(channel);
  const inputEl = container.querySelector("[data-chat-input]");
  const formEl = container.querySelector("[data-chat-form]");
  const fileInp = container.querySelector("[data-chat-file-input]");
  const attachBtn = container.querySelector("[data-chat-attach-trigger]");
  const dropZone = container.querySelector("[data-chat-dropzone]");

  const _readFilePayload = (file) =>
    new Promise((resolve) => {
      const lowerName = String(file?.name || "").toLowerCase();
      const reader = new FileReader();
      reader.onload = () => resolve({ file, lowerName, content: String(reader.result || "") });
      reader.onerror = () => resolve(null);
      if (lowerName.endsWith(".pdf")) {
        reader.readAsDataURL(file);
      } else {
        reader.readAsText(file);
      }
    });

  const handleFilesSelected = async (files) => {
    const fileList = Array.from(files || []).filter(Boolean);
    if (!fileList.length) return;
    const loaded = (await Promise.all(fileList.map(_readFilePayload))).filter(Boolean);
    const nonIcs = [];
    for (const item of loaded) {
      if (item.lowerName.endsWith(".ics")) {
        callbacks.onImportIcsFile?.(item.file.name, item.content, channel);
      } else {
        nonIcs.push({ filename: item.file.name, content: item.content });
      }
    }
    if (nonIcs.length) {
      const curAtts = _getChannelSlice(channel).pendingAttachments;
      const merged = [...curAtts];
      for (const att of nonIcs) {
        const existIdx = merged.findIndex((a) => a.filename === att.filename);
        if (existIdx >= 0) merged[existIdx] = att;
        else merged.push(att);
      }
      ch.setPendingAttachments(merged);
      renderChatWorkspaces(callbacks);
    }
  };

  attachBtn?.addEventListener("click", () => fileInp?.click());
  fileInp?.addEventListener("change", (e) => {
    handleFilesSelected(e.target.files);
    e.target.value = "";
  });
  dropZone?.addEventListener("dragover", (e) => {
    if (e.dataTransfer?.types?.includes("Files")) {
      e.preventDefault();
      dropZone.classList.add("is-drag-over");
    }
  });
  dropZone?.addEventListener("dragleave", () => dropZone.classList.remove("is-drag-over"));
  dropZone?.addEventListener("drop", (e) => {
    if (e.dataTransfer?.files?.length) {
      e.preventDefault();
      dropZone.classList.remove("is-drag-over");
      handleFilesSelected(e.dataTransfer.files);
    }
  });

  container.querySelectorAll("[data-remove-attachment]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const idx = Number(btn.getAttribute("data-remove-attachment"));
      const curAtts = _getChannelSlice(channel).pendingAttachments;
      ch.setPendingAttachments(curAtts.filter((_, i) => i !== idx));
      renderChatWorkspaces(callbacks);
    });
  });

  container.querySelectorAll("[data-clear-chat-history]").forEach((btn) => {
    btn.addEventListener("click", () => callbacks.onClearChat?.(channel));
  });

  container.querySelector("#btnToggleCopilotDrawer")?.addEventListener("click", () => {
    callbacks.onToggleCopilotDrawer?.();
  });

  formEl?.addEventListener("submit", (e) => {
    e.preventDefault();
    const curSlice = _getChannelSlice(channel);
    const val = inputEl?.value.trim() || "";
    const atts = [...curSlice.pendingAttachments];
    if ((!val && atts.length === 0) || state.chatBusy) return;
    if (inputEl) inputEl.value = "";
    ch.setPendingAttachments([]);
    callbacks.onSendChatPrompt(val, curSlice.modeHint, atts, channel);
  });

  inputEl?.addEventListener("input", () => {
    inputEl.style.height = "auto";
    inputEl.style.height = `${Math.min(130, Math.max(36, inputEl.scrollHeight))}px`;
  });

  inputEl?.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      formEl?.requestSubmit();
    }
  });

  container.querySelectorAll("[data-suggest-mode]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const mode = btn.getAttribute("data-suggest-mode");
      const curMode = _getChannelSlice(channel).modeHint;
      ch.setModeHint(curMode === mode ? "AUTO" : mode);
      ch.setPendingDraft(null);
      renderChatWorkspaces(callbacks);
      const nextInp = container.querySelector("[data-chat-input]");
      if (nextInp) {
        nextInp.focus();
      }
    });
  });

  container.querySelector("[data-clear-chat-mode]")?.addEventListener("click", () => {
    ch.setModeHint("AUTO");
    renderChatWorkspaces(callbacks);
  });

  container.querySelector("[data-cancel-pending-draft]")?.addEventListener("click", () => {
    const curMode = _getChannelSlice(channel).modeHint;
    callbacks.onSendChatPrompt("hủy", curMode, [], channel);
  });

  container.querySelectorAll("[data-chat-chip-prompt]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const p = btn.getAttribute("data-chat-chip-prompt");
      const m = btn.getAttribute("data-chat-chip-mode") || _getChannelSlice(channel).modeHint;
      const isConflictFix = btn.getAttribute("data-chat-chip-conflict") === "1";
      const sourceMsgId = btn.getAttribute("data-chat-chip-msg") || "";
      if (p) callbacks.onSendChatPrompt(p, m, [], channel, { isConflictFix, sourceMsgId });
    });
  });

  container.querySelectorAll("[data-chat-post-action]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const act = btn.getAttribute("data-chat-post-action");
      if (act === "OPEN_CALENDAR") {
        callbacks.onOpenCalendarView?.();
      } else if (act === "OPEN_TASK_TRACKER_FINISHED") {
        callbacks.onOpenTaskTracker?.("finished");
      } else if (act === "OPEN_TASK_TRACKER_UNFINISHED") {
        callbacks.onOpenTaskTracker?.("unfinished");
      }
    });
  });

  container.querySelectorAll("[data-undo-accepted-option]").forEach((btn) => {
    btn.addEventListener("click", () => {
      callbacks.onUndo?.();
    });
  });

  container.querySelectorAll("[data-commit-doc-plan]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const mId = btn.getAttribute("data-commit-doc-plan");
      const targetMsg = findChatMessageById(mId);
      const plan = targetMsg?.attachmentPlan;
      if (!plan || !Array.isArray(plan.subtasks)) return;

      const selectedSubtasks = plan.subtasks
        .map((st, idx) => {
          const chk = container.querySelector(`[data-doc-plan-chk="${mId}:${idx}"]`)?.checked;
          const durVal = Number(container.querySelector(`[data-doc-plan-dur="${mId}:${idx}"]`)?.value) || st.estimated_min || 60;
          return { ...st, checked: Boolean(chk), estimated_min: Math.max(15, Math.ceil(durVal / 15) * 15) };
        })
        .filter((s) => s.checked);

      if (selectedSubtasks.length === 0) {
        callbacks.onToast?.("Hãy chọn ít nhất 1 bước công việc để xếp lịch.", "warn");
        return;
      }
      const dateVal = container.querySelector(`[data-doc-plan-date="${mId}"]`)?.value || plan.detected_deadline_date || null;
      await callbacks.onCommitAttachmentSubtasks?.({
        msgId: mId,
        subtasks: selectedSubtasks,
        doc_title: plan.doc_title,
        deadline_date: dateVal,
        deadline_time: plan.detected_deadline_time || "23:59",
        suggested_priority: plan.suggested_priority || 4,
        source: "chat",
      });
    });
  });

  container.querySelectorAll("[data-preview-opt-id]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const mId = btn.getAttribute("data-preview-msg-id");
      const oId = btn.getAttribute("data-preview-opt-id");
      if (mId && oId) callbacks.onPreviewChatOption?.(mId, oId);
    });
  });

  container.querySelectorAll("[data-accept-opt-id]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const mId = btn.getAttribute("data-accept-msg-id");
      const oId = btn.getAttribute("data-accept-opt-id");
      const targetMsg = findChatMessageById(mId);
      const chosen = (targetMsg?.proposalBundle?.options || []).find((o) => o.option_id === oId);
      if (mId && chosen) callbacks.onAcceptChatOption?.(mId, chosen);
    });
  });

  container.querySelectorAll("[data-regen-options-msg]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const mId = btn.getAttribute("data-regen-options-msg");
      if (mId) callbacks.onRegenerateChatOptions?.(mId);
    });
  });

  container.querySelectorAll("[data-open-workbench-msg]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const mId = btn.getAttribute("data-open-workbench-msg");
      if (mId) callbacks.onOpenManualWorkbench?.(mId);
    });
  });

  container.querySelectorAll("[data-edge-action]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const act = btn.getAttribute("data-edge-action");
      const msgId = btn.getAttribute("data-edge-msg-id") || "";
      const label = btn.getAttribute("data-edge-label") || btn.textContent.trim();
      if (act === "OVERLOAD_OPTION") {
        callbacks.onApplyChatOverloadOption?.({
          msgId,
          label,
          optionId: btn.getAttribute("data-edge-opt-id"),
          optionCode: btn.getAttribute("data-edge-opt-code"),
          targetTaskId: btn.getAttribute("data-edge-opt-task"),
          channel,
        });
      } else if (act === "PROMPT") {
        const p = btn.getAttribute("data-edge-prompt");
        if (p) {
          callbacks.onSendChatPrompt(p, "AUTO", [], channel, {
            isConflictFix: true,
            edgeCaseMsgId: msgId,
            edgeCaseLabel: label,
          });
        }
      } else if (act === "DISMISS") {
        const targetMsg = findChatMessageById(msgId);
        if (targetMsg?.edgeCase) targetMsg.edgeCase.resolved = { label: "Giữ nguyên lịch hiện tại", appliedAt: Date.now() };
        state.edgeCaseBanner = null;
        renderChatWorkspaces(callbacks);
      }
    });
  });
}

export function renderChatWorkspaces(callbacks) {
  const mainChatEl = document.getElementById("viewChat");
  if (mainChatEl) {
    _renderChatSurface(mainChatEl, { compact: false, channel: "main" });
    _wireChatContainer(mainChatEl, callbacks, "main");
  }

  const copilotEl = document.getElementById("calendarCopilotDrawer");
  if (copilotEl) {
    _renderChatSurface(copilotEl, { compact: true, channel: "copilot" });
    _wireChatContainer(copilotEl, callbacks, "copilot");
  }
}

export function renderDevHiddenTaskInspector() {
  const box = document.getElementById("devTaskHiddenInspectorList");
  if (!box) return;
  if (!state.developerMode) {
    box.innerHTML = "";
    return;
  }
  const tasks = state.tasks || [];
  if (!tasks.length) {
    box.innerHTML = `<div style="font-size:11.5px;color:var(--p-muted);">Chưa có công việc nào để kiểm tra thông số ẩn.</div>`;
    return;
  }
  box.innerHTML = tasks
    .map((t) => {
      const hashShort = t.trace_hash ? String(t.trace_hash).slice(0, 8) : "—";
      const prev = computeBufferPreview(t.duration_min, t.cognitive_load || 2, state.commitments);
      const mult = t.buffer_mode === "NONE" ? 1.0 : Number(t.buffer_multiplier > 1 ? t.buffer_multiplier : prev.mult);
      const planMin = t.buffer_mode === "NONE" ? t.duration_min : Math.ceil((Number(t.duration_min || 60) * mult) / 15) * 15;
      return `
        <div class="dev-task-inspect-item">
          <div style="display:flex;justify-content:space-between;gap:6px;align-items:center;">
            <strong>${esc(t.title)}</strong>
            <span class="badge badge-neutral mono">#${esc(hashShort)}</span>
          </div>
          <div class="mono" style="font-size:11px;color:var(--p-muted);margin-top:3px;">
            ${esc(CATEGORY_LABELS[t.category] || t.category)} · L${t.cognitive_load || 2} · ${esc(t.preferred_window || "ANYTIME")} · ${t.duration_min}p→${planMin}p (×${mult.toFixed(2)}) · ${t.is_splittable ? `Split ${t.min_chunk_min || 45}–${t.max_chunk_min || 90}p` : "Atomic"}
          </div>
        </div>`;
    })
    .join("");
}
