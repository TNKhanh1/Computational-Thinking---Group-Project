"""
Regression tests for UI - fix:
  1. Collapsible 'Chưa xếp được' strip (matching 'Những việc quá hạn').
  2. Uniform compact height for unplaced tray cards in Manual Workbench.
  3. Hidden context menu `.wb-context-menu[hidden]` rule preventing lingering right-half horizontal bar.
  4. Pin/Highlight lock preservation:
     - Highlighted blocks never silently dropped or moved when dropped/repacked past old deadlines.
     - Non-overlapping unhighlighted blocks stay calmly in place when dropping a block into a free slot.
     - Solver (`ergonomic_engine`) does not duplicate or shift pinned tasks when chunk_index or adaptive splits differ.
"""

from pathlib import Path
from fastapi.testclient import TestClient

from smartschedule.api.app import app
from smartschedule.core.controller import ScheduleController
from smartschedule.core.models import CommitmentsProfile, FixedEvent, ScheduleBlock, SleepSchedule, Task


REPO_ROOT = Path(__file__).resolve().parents[2]
UI_DIR = REPO_ROOT / "smartschedule" / "ui"
client = TestClient(app)


def test_unplaced_strip_is_collapsible_like_past_due():
    state_js = (UI_DIR / "js" / "state.js").read_text(encoding="utf-8")
    render_cal = (UI_DIR / "js" / "render-calendar.js").read_text(encoding="utf-8")
    cal_css = (UI_DIR / "css" / "calendar.css").read_text(encoding="utf-8")

    assert "unplacedExpanded: false" in state_js
    assert 'id="btnToggleUnplaced"' in render_cal
    assert "unplaced-collapsible-strip" in render_cal
    assert "state.unplacedExpanded = !state.unplacedExpanded" in render_cal
    assert ".unplaced-collapsible-strip.is-collapsed" in cal_css
    assert ".unplaced-collapsible-strip:not(.is-collapsed) .past-due-chevron" in cal_css


def test_manual_workbench_tray_cards_uniform_compact_and_context_menu_hidden():
    wb_js = (UI_DIR / "js" / "chat-options-workbench.js").read_text(encoding="utf-8")
    wb_css = (UI_DIR / "css" / "workbench.css").read_text(encoding="utf-8")

    # Tray cards must NOT use proportional variable min-height inline style
    assert "style=\"min-height:${propHeight}px;\"" not in wb_js
    assert "height: 54px;" in wb_css
    assert "min-height: 54px;" in wb_css

    # Floating context menu must have explicit [hidden] display:none !important so no empty bar lingers
    assert ".wb-context-menu[hidden]" in wb_css
    assert "display: none !important;" in wb_css
    assert 'menu.style.left = ""' in wb_js
    assert 'menu.style.top = ""' in wb_js


def test_workbench_drop_preserves_highlighted_past_deadline_and_non_colliding_blocks():
    commitments = {
        "student_id": "STU_PIN_TEST",
        "planning_week_start": "2026-11-02T00:00:00+07:00",
        "now": "2026-11-02T08:00:00+07:00",
        "horizon_days": 7,
        "sleep_schedule": {"daily_start_time": "23:00", "daily_end_time": "06:30", "is_hard_lock": True},
        "fixed_events": [
            {
                "event_id": "CLS_1",
                "title": "Toán cao cấp",
                "day_of_week": "Monday",
                "start_time": "09:00",
                "end_time": "11:00",
                "category": "ACADEMIC_CLASS",
            }
        ],
        "focus_preference": "BALANCED",
        "buffer_mode": "COGNITIVE_LOAD",
    }

    # Block 1 is highlighted on Thursday 14:00-15:00 even though its old deadline_day was Tuesday!
    pinned_past_dl = {
        "block_id": "BLK_PINNED_THU",
        "task_id": "T_PINNED",
        "title": "Bài tập đã ghim Thứ 5",
        "day": "Thursday",
        "start_time": "14:00",
        "end_time": "15:00",
        "start_slot": 3 * 96 + 56,
        "end_slot": 3 * 96 + 60,
        "duration_min": 60,
        "category": "ASSIGNMENT",
        "priority": 2,
        "cognitive_load": 2,
        "deadline_day": "Tuesday",
        "deadline_time": "23:59",
        "state": "PINNED",
    }
    # Block 2 is UNHIGHLIGHTED on Wednesday 10:00-11:00 (does NOT overlap our Monday 14:00 drop)
    unrelated_unpinned = {
        "block_id": "BLK_UNREL_WED",
        "task_id": "T_UNREL",
        "title": "Đọc sách Thứ 4",
        "day": "Wednesday",
        "start_time": "10:00",
        "end_time": "11:00",
        "start_slot": 2 * 96 + 40,
        "end_slot": 2 * 96 + 44,
        "duration_min": 60,
        "category": "SELF_STUDY",
        "priority": 3,
        "cognitive_load": 1,
        "state": "ACCEPTED",
    }
    tray_cell = {
        "cell_id": "CELL_NEW_MON",
        "task_id": "T_NEW_MON",
        "title": "Ôn Lý thuyết",
        "duration_min": 60,
        "category": "ASSIGNMENT",
        "priority": 2,
        "cognitive_load": 2,
    }

    res = client.post(
        "/api/workbench/drop-place",
        json={
            "commitments": commitments,
            "scheduled_blocks": [pinned_past_dl, unrelated_unpinned],
            "tray_cells": [tray_cell],
            "highlighted_ids": ["BLK_PINNED_THU"],
            "source_type": "TRAY",
            "item_id": "CELL_NEW_MON",
            "day": "Monday",
            "start_time": "14:00",
        },
    ).json()

    assert res["ok"] is True
    assert res["tray_cells"] == []
    by_id = {b["block_id"]: b for b in res["scheduled_blocks"]}

    # Pinned block must NOT be moved or dropped even though its old deadline_day was Tuesday
    assert "BLK_PINNED_THU" in by_id
    assert by_id["BLK_PINNED_THU"]["start_slot"] == 3 * 96 + 56
    assert by_id["BLK_PINNED_THU"]["end_slot"] == 3 * 96 + 60
    assert by_id["BLK_PINNED_THU"]["state"] == "PINNED"

    # Unrelated non-colliding unhighlighted block must stay calmly in its original slot
    assert "BLK_UNREL_WED" in by_id
    assert by_id["BLK_UNREL_WED"]["start_slot"] == 2 * 96 + 40
    assert by_id["BLK_UNREL_WED"]["end_slot"] == 2 * 96 + 44
    assert by_id["BLK_UNREL_WED"]["state"] == "ACCEPTED"

    # Newly dropped block is at Monday 14:00 and highlighted
    new_bid = res["placed_block_id"]
    assert by_id[new_bid]["start_slot"] == 56
    assert by_id[new_bid]["end_slot"] == 60
    assert new_bid in res["highlighted_ids"]


def test_solver_does_not_duplicate_fully_pinned_splittable_task():
    profile = CommitmentsProfile(
        student_id="STU_SOLVER_PIN",
        planning_week_start="2026-11-02T00:00:00+07:00",
        now="2026-11-02T08:00:00+07:00",
        horizon_days=7,
        sleep_schedule=SleepSchedule(daily_start_time="23:00", daily_end_time="06:30", is_hard_lock=True),
        fixed_events=[
            FixedEvent(
                event_id="F1",
                title="Lớp sáng",
                day_of_week="Monday",
                start_time="08:30",
                end_time="10:30",
                category="ACADEMIC_CLASS",
            )
        ],
        buffer_mode="HABIT",
        estimate_habit=None,
    )
    # 120m splittable task (default splits into 2 chunks: 60m + 60m),
    # but user pinned a single 120m block on Tuesday 14:00-16:00 (chunk_index=1).
    t1 = Task(
        task_id="T_SPLIT_PIN",
        title="Đồ án lớn",
        duration_min=120,
        category="ASSIGNMENT",
        priority=1,
        cognitive_load=3,
        is_splittable=True,
        max_chunk_min=90,
        deadline_day="Friday",
        deadline_time="23:59",
        buffer_mode="NONE",
        buffer_multiplier=1.0,
    )
    t2 = Task(
        task_id="T_OTHER",
        title="Đọc slide",
        duration_min=60,
        category="SELF_STUDY",
        priority=3,
        cognitive_load=1,
        deadline_day="Friday",
        deadline_time="23:59",
        buffer_mode="NONE",
        buffer_multiplier=1.0,
    )
    pinned_full = ScheduleBlock(
        block_id="T_SPLIT_PIN_P1",
        task_id="T_SPLIT_PIN",
        title="Đồ án lớn",
        day="Tuesday",
        start_time="14:00",
        end_time="16:00",
        start_slot=96 + 56,
        end_slot=96 + 64,
        duration_min=120,
        chunk_index=1,
        total_chunks=1,
        priority=1,
        category="ASSIGNMENT",
        cognitive_load=3,
        state="PINNED",
    )

    out, _, _ = ScheduleController.solve_adaptive(
        profile=profile,
        tasks=[t1, t2],
        algorithm="SCORED_GREEDY",
        pinned_blocks=[pinned_full],
    )
    t1_blocks = [b for b in out.blocks if b.task_id == "T_SPLIT_PIN"]
    assert len(t1_blocks) == 1
    assert t1_blocks[0].start_slot == 96 + 56
    assert t1_blocks[0].end_slot == 96 + 64
    assert t1_blocks[0].state == "PINNED"


def test_open_manual_workbench_highlights_all_left_tab_tasks_by_default():
    import subprocess

    script = r"""
    globalThis.localStorage = { getItem: () => null };
    const noop = () => {};
    const makeEl = () => ({
      innerHTML: '',
      hidden: false,
      style: {},
      classList: { add: noop, remove: noop, toggle: noop },
      querySelector: () => null,
      querySelectorAll: () => [],
      addEventListener: noop,
    });
    const modal = makeEl();
    const root = makeEl();
    const ctxMenu = makeEl();
    globalThis.document = {
      getElementById: (id) => (
        id === 'manualWorkbenchModal' ? modal :
        id === 'manualWorkbenchBody' ? root :
        id === 'wbContextMenu' ? ctxMenu : null
      ),
      addEventListener: noop,
      removeEventListener: noop,
      documentElement: { style: { setProperty: noop } },
    };

    const { state } = await import('./smartschedule/ui/js/state.js');
    const { openManualWorkbenchModal } = await import('./smartschedule/ui/js/chat-options-workbench.js');

    // Case 1: Opened from calendar/toolbar with unpinned existing task + habit block
    state.pinnedBlocks = [];
    state.tasks = [];
    state.currentSchedule = {
      blocks: [
        {
          block_id: 'T1_P1',
          task_id: 'T1',
          title: 'Ôn Giải tích',
          day: 'Monday',
          start_time: '09:00',
          end_time: '10:00',
          start_slot: 36,
          end_slot: 40,
          duration_min: 60,
          state: 'ACCEPTED',
        },
        {
          block_id: 'HAB1_1_P1',
          task_id: 'HAB1_1',
          title: 'Chạy bộ',
          day: 'Tuesday',
          start_time: '07:00',
          end_time: '07:30',
          start_slot: 96 + 28,
          end_slot: 96 + 30,
          duration_min: 30,
          state: 'ACCEPTED',
        },
      ],
      unplaced_tasks: [],
    };
    openManualWorkbenchModal({}, {});
    const html1 = root.innerHTML;
    if (!html1.includes('Khóa Highlight: <strong class="mono">2</strong>')) {
      throw new Error('Expected Khóa Highlight count = 2, got:\n' + html1.slice(0, 600));
    }
    for (const bid of ['T1_P1', 'HAB1_1_P1']) {
      const re = new RegExp(`wb-cal-block wb-interactive-task is-lock-highlighted[\\s\\S]*?data-wb-cal-block="${bid}"`);
      if (!re.test(html1)) {
        throw new Error(`Expected ${bid} to have is-lock-highlighted in Case 1`);
      }
    }

    // Case 2: Opened from chat proposal bundle where baseline blocks were ACCEPTED and unpinned
    openManualWorkbenchModal({
      msgId: 'MSG_1',
      bundle: {
        baseline_commitments: state.commitments,
        baseline_pinned_blocks: [],
        baseline_blocks: [
          {
            block_id: 'OLD_1_P1',
            task_id: 'OLD_1',
            title: 'Làm Lab',
            day: 'Wednesday',
            start_time: '14:00',
            end_time: '15:00',
            start_slot: 2 * 96 + 56,
            end_slot: 2 * 96 + 60,
            duration_min: 60,
            state: 'ACCEPTED',
          },
        ],
        workbench_tray_cells: [
          {
            cell_id: 'CELL_NEW',
            task_id: 'T_NEW',
            title: 'Học Toán',
            duration_min: 90,
          },
        ],
      },
    }, {});
    const html2 = root.innerHTML;
    if (!html2.includes('Khóa Highlight: <strong class="mono">1</strong>')) {
      throw new Error('Expected Khóa Highlight count = 1 in Case 2');
    }
    if (!/wb-cal-block wb-interactive-task is-lock-highlighted[\s\S]*?data-wb-cal-block="OLD_1_P1"/.test(html2)) {
      throw new Error('Expected OLD_1_P1 to have is-lock-highlighted in Case 2');
    }
    """
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"Node check failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"


def test_ui_interactions_runtime_audit_checks():
    import subprocess

    script = r"""
    globalThis.localStorage = { getItem: () => null };
    const noop = () => {};
    const makeEl = () => {
      const listeners = {};
      const el = {
        innerHTML: '',
        textContent: '',
        value: '60',
        hidden: false,
        style: {},
        classList: { add: noop, remove: noop, toggle: noop },
        setAttribute: noop,
        removeAttribute: noop,
        hasAttribute: () => true,
        focus: noop,
        scrollIntoView: noop,
        _listeners: listeners,
        addEventListener: (ev, fn) => {
          listeners[ev] = listeners[ev] || [];
          listeners[ev].push(fn);
        },
        querySelector: (sel) => {
          if (!el._children) el._children = {};
          if (!el._children[sel]) el._children[sel] = makeEl();
          return el._children[sel];
        },
        querySelectorAll: () => [],
      };
      return el;
    };

    const wbModal = makeEl();
    const wbRoot = makeEl();
    const previewModal = makeEl();
    const previewBody = makeEl();
    const previewTitle = makeEl();
    const blockModal = makeEl();
    const ctxMenu = makeEl();

    globalThis.document = {
      getElementById: (id) => {
        if (id === 'manualWorkbenchModal') return wbModal;
        if (id === 'manualWorkbenchBody') return wbRoot;
        if (id === 'optionPreviewModal') return previewModal;
        if (id === 'optionPreviewModalBody') return previewBody;
        if (id === 'optionPreviewModalTitle') return previewTitle;
        if (id === 'blockModal') return blockModal;
        if (id === 'wbContextMenu') return ctxMenu;
        return null;
      },
      addEventListener: noop,
      removeEventListener: noop,
      documentElement: { style: { setProperty: noop } },
    };

    const { state } = await import('./smartschedule/ui/js/state.js');
    const { openOptionPreviewModal, openManualWorkbenchModal } = await import('./smartschedule/ui/js/chat-options-workbench.js');
    const { renderBlockInspectorModal } = await import('./smartschedule/ui/js/modals.js');

    // 1) Option Preview highlights ONLY target tasks and switches window to Week 2 if target is placed in Week 2
    state.chatMessages = [
      {
        id: 'M_PREV',
        role: 'assistant',
        proposalBundle: {
          target_task_ids: ['T_W2'],
          options: [
            {
              option_id: 'OPT_1',
              title_vi: 'Phương án 1',
              placement_summary_vi: 'Thứ 2 tuần sau 09:00-10:00',
              target_task_ids: ['T_W2'],
              highlight_block_ids: ['T_OLD_P1', 'T_W2_P1'], // stale/erroneous old highlight id intentionally included
              schedule: {
                blocks: [
                  {
                    block_id: 'T_OLD_P1',
                    task_id: 'T_OLD',
                    title: 'Việc cũ',
                    day: 'Monday',
                    start_time: '09:00',
                    end_time: '10:00',
                    start_slot: 36,
                    end_slot: 40,
                    duration_min: 60,
                  },
                  {
                    block_id: 'T_W2_P1',
                    task_id: 'T_W2',
                    title: 'Việc mới tuần sau',
                    day: 'Next Monday',
                    start_time: '09:00',
                    end_time: '10:00',
                    start_slot: 7 * 96 + 36,
                    end_slot: 7 * 96 + 40,
                    duration_min: 60,
                  },
                ],
              },
            },
          ],
        },
      },
    ];
    openOptionPreviewModal('M_PREV', 'OPT_1', {});
    if (!previewBody.innerHTML.includes('prev-cell-new') || !previewBody.innerHTML.includes('Việc mới tuần sau')) {
      throw new Error('Option preview should render Week 2 window with highlighted target task');
    }
    if (/prev-cell-new[\s\S]*?Việc cũ/.test(previewBody.innerHTML)) {
      throw new Error('Option preview must NOT highlight non-target task T_OLD');
    }

    // 2) Block inspector modal matches recurring habit (freq > 1) and has NO countdown timer button
    state.commitments.personal_habits = [
      { habit_id: 'HAB1', name: 'Chạy bộ', preferred_window: 'MORNING', frequency_per_week: 3, duration_min: 30 },
    ];
    state.tasks = [];
    renderBlockInspectorModal(
      blockModal,
      {
        block_id: 'HAB1_2_P1',
        task_id: 'HAB1_2',
        title: 'Chạy bộ (#2)',
        day: 'Wednesday',
        start_time: '07:00',
        end_time: '07:30',
        start_slot: 2 * 96 + 28,
        end_slot: 2 * 96 + 30,
        duration_min: 30,
        category: 'HABIT',
      },
      null,
      {}
    );
    const blkHtml = blockModal.querySelector('#blockModalBody').innerHTML;
    if (blkHtml.includes('btnStartLiveFocusSession')) {
      throw new Error('Live focus timer button must remain removed from #blockModal');
    }
    if (!blkHtml.includes('id="btnModalEditHabit"') || !blkHtml.includes('id="btnModalDeleteHabit"')) {
      throw new Error('Multi-occurrence habit block should expose Edit/Delete habit buttons');
    }

    // 3) Saving Manual Workbench preserves habit blocks on calendar without injecting phantom habit tasks into state.tasks
    state.tasks = [
      { task_id: 'T_REAL', title: 'Làm bài tập', duration_min: 60, category: 'ASSIGNMENT' },
    ];
    state.currentSchedule = {
      blocks: [
        {
          block_id: 'T_REAL_P1',
          task_id: 'T_REAL',
          title: 'Làm bài tập',
          day: 'Monday',
          start_time: '14:00',
          end_time: '15:00',
          start_slot: 56,
          end_slot: 60,
          duration_min: 60,
          category: 'ASSIGNMENT',
          state: 'ACCEPTED',
        },
        {
          block_id: 'HAB1_1_P1',
          task_id: 'HAB1_1',
          title: 'Chạy bộ (#1)',
          day: 'Monday',
          start_time: '07:00',
          end_time: '07:30',
          start_slot: 28,
          end_slot: 30,
          duration_min: 30,
          category: 'HABIT',
          state: 'ACCEPTED',
        },
      ],
      unplaced_tasks: [],
    };
    let savedPayload = null;
    openManualWorkbenchModal({}, {
      onSaveManualWorkbench: (p) => { savedPayload = p; },
    });
    const saveBtn = wbRoot.querySelector('#btnWbSaveCommit');
    (saveBtn._listeners.click || [])[0]?.();
    if (!savedPayload) {
      throw new Error('Save callback did not fire');
    }
    const savedTids = savedPayload.tasks.map((t) => t.task_id);
    if (!savedTids.includes('T_REAL') || savedTids.includes('HAB1_1')) {
      throw new Error('Manual workbench save polluted tasks list with profile habit occurrence: ' + JSON.stringify(savedTids));
    }
    if (savedPayload.blocks.length !== 2 || savedPayload.pinnedBlocks.length !== 2) {
      throw new Error('Expected both left-tab blocks to remain placed & pinned after default-highlighted save');
    }

    // 4) Adding a fixed event inside Manual Workbench evicts colliding left-calendar blocks to Right Tray
    let toastMsgs = [];
    state.tasks = [{ task_id: 'T_OVERLAP', title: 'Làm bài tập', duration_min: 60, category: 'ASSIGNMENT' }];
    state.currentSchedule = {
      blocks: [
        {
          block_id: 'T_OVERLAP_P1',
          task_id: 'T_OVERLAP',
          title: 'Làm bài tập',
          day: 'Tuesday',
          start_time: '12:00',
          end_time: '13:00',
          start_slot: 96 + 48,
          end_slot: 96 + 52,
          duration_min: 60,
          category: 'ASSIGNMENT',
          state: 'ACCEPTED',
        },
      ],
      unplaced_tasks: [],
    };
    wbRoot.querySelector = (sel) => {
      if (!wbRoot._children) wbRoot._children = {};
      if (!wbRoot._children[sel]) wbRoot._children[sel] = makeEl();
      return wbRoot._children[sel];
    };
    wbRoot._children = {};
    wbRoot.querySelectorAll = (sel) => {
      if (sel === '[data-wb-fixed-day]:checked') {
        return [{ getAttribute: () => 'Tuesday' }];
      }
      return [];
    };
    openManualWorkbenchModal({}, { onToast: (msg) => toastMsgs.push(msg) });
    wbRoot.querySelector('#inpWbFixedTitle').value = 'Ăn trưa';
    wbRoot.querySelector('#selWbFixedCat').value = 'MEAL';
    wbRoot.querySelector('#inpWbFixedStart').value = '12:00';
    wbRoot.querySelector('#inpWbFixedEnd').value = '12:45';
    (wbRoot.querySelector('#btnWbConfirmAddFixed')._listeners.click || [])[0]?.();
    if (!toastMsgs.some((m) => m.includes('bị trùng về khay phải'))) {
      throw new Error('Expected eviction notice toast when fixed event overlaps left-tab block, got: ' + JSON.stringify(toastMsgs));
    }
    if (!wbRoot.innerHTML.includes('Khay Task Cell (1)') || !wbRoot.innerHTML.includes('Khóa Highlight: <strong class="mono">0</strong>')) {
      throw new Error('Colliding block was not evicted to tray and unhighlighted cleanly');
    }

    // 5) Dense-schedule warning banner, day-header badge/dot, and chat card are completely removed
    globalThis.window = { innerWidth: 1280 };
    const calContainer = makeEl();
    const origGetById = globalThis.document.getElementById;
    globalThis.document.getElementById = (id) => (id === 'viewCalendar' ? calContainer : origGetById(id));
    const { renderCalendarView } = await import('./smartschedule/ui/js/render-calendar.js');
    const { renderChatWorkspaces } = await import('./smartschedule/ui/js/chat-assistant.js');
    state.visibleDaysCount = 3;
    state.developerMode = false;
    state.edgeCaseBanner = { type: 'DENSE_WARNING', severity: 'warn', message_vi: 'Lịch khá dày ở Thứ 2' };
    state.currentSchedule = {
      blocks: [
        { block_id: 'B_D1', task_id: 'T1', title: 'Buổi 1', day: 'Monday', start_time: '08:00', end_time: '12:00', start_slot: 32, end_slot: 48, duration_min: 240, category: 'ASSIGNMENT' },
        { block_id: 'B_D2', task_id: 'T2', title: 'Buổi 2', day: 'Monday', start_time: '13:00', end_time: '17:00', start_slot: 52, end_slot: 68, duration_min: 240, category: 'ASSIGNMENT' },
      ],
      unplaced_tasks: [],
    };
    renderCalendarView(calContainer, {});
    for (const forbidden of ['Cảnh báo lịch trình dày đặc', 'Khá dày', 'user-dense-dot', 'is-dense-day']) {
      if (calContainer.innerHTML.includes(forbidden)) {
        throw new Error('Forbidden dense warning marker still rendered in calendar: ' + forbidden);
      }
    }
    state.edgeCaseBanner = { type: 'DEADLOCK', severity: 'danger', message_vi: 'Thiếu 60 phút' };
    renderCalendarView(calContainer, {});
    if (!calContainer.innerHTML.includes('Lịch bị kẹt / Trùng hạn chót:')) {
      throw new Error('DEADLOCK banner stopped rendering when edgeCaseBanner.type === DEADLOCK');
    }
    const chatContainer = makeEl();
    globalThis.document.getElementById = (id) => (id === 'viewChat' ? chatContainer : origGetById(id));
    state.chatMessages = [
      { id: 'M_DENSE', role: 'assistant', text: 'Ok', edgeCase: { type: 'DENSE_WARNING', severity: 'warn', message_vi: 'Lịch khá dày' } },
      { id: 'M_DEAD', role: 'assistant', text: 'Err', edgeCase: { type: 'DEADLOCK', severity: 'danger', message_vi: 'Kẹt lịch' } },
    ];
    renderChatWorkspaces({});
    if (chatContainer.innerHTML.includes('Cảnh báo lịch trình dày đặc') || chatContainer.innerHTML.includes('Lịch khá dày')) {
      throw new Error('DENSE_WARNING card still rendered in chat workspace');
    }

    // 6) Busy fixed events (DISRUPTION) including Week-2 Next-<Day> render as non-editable cal-event with Vietnamese label
    const { CATEGORY_LABELS, expandFixedEventsForDay } = await import('./smartschedule/ui/js/utils.js');
    if (CATEGORY_LABELS.DISRUPTION !== 'Lịch bận cố định') {
      throw new Error('Expected CATEGORY_LABELS.DISRUPTION to be Lịch bận cố định, got: ' + CATEGORY_LABELS.DISRUPTION);
    }
    const nextBusyEv = {
      event_id: 'DISR_NEXT_1',
      title: 'Bận đi khám',
      day_of_week: 'Next Monday',
      start_time: '14:00',
      end_time: '16:00',
      category: 'DISRUPTION',
    };
    if (expandFixedEventsForDay([nextBusyEv], 0).length !== 0) {
      throw new Error('Next Monday busy event should NOT match Week 1 Monday (dayIdx=0)');
    }
    if (expandFixedEventsForDay([nextBusyEv], 7).length !== 1) {
      throw new Error('Next Monday busy event MUST match Week 2 Monday (dayIdx=7)');
    }
    state.commitments.horizon_days = 14;
    state.commitments.fixed_events = [nextBusyEv];
    state.viewWeekOffset = 1;
    state.visibleDaysCount = 3;
    state.currentSchedule = { blocks: [], unplaced_tasks: [] };
    renderCalendarView(calContainer, {});
    if (!calContainer.innerHTML.includes('data-cal-fixed-id="DISR_NEXT_1"') || !calContainer.innerHTML.includes('Lịch bận cố định')) {
      throw new Error('Week 2 Next Monday busy fixed event did not render cleanly as non-editable fixed event');
    }
    if (calContainer.innerHTML.includes('data-block-id="DISR_NEXT_1"')) {
      throw new Error('Busy fixed event rendered as editable task block');
    }

    // Week-1 one-off DISRUPTION ('Wednesday') MUST NOT leak into Week 2 (dayIdx=9)
    const w1Disr = {
      event_id: 'DISR_W1_ONLY',
      title: 'Lịch bận cố định',
      day_of_week: 'Wednesday',
      start_time: '14:00',
      end_time: '16:00',
      category: 'DISRUPTION',
    };
    if (expandFixedEventsForDay([w1Disr], 2).length !== 1 || expandFixedEventsForDay([w1Disr], 9).length !== 0) {
      throw new Error('Week-1 DISRUPTION fixed event incorrectly repeated into Week 2');
    }

    // 7) Task list scheduled rows keep only Delete button (no Khóa Highlight badge, Tắt khóa, Chi tiết, or ✏️)
    //    and Block Inspector hides dense-schedule "Lịch dày" tag in user mode.
    const { renderListView } = await import('./smartschedule/ui/js/render-list.js');
    state.developerMode = false;
    state.listCategoryTab = 'tasks';
    state.listFilter = 'all';
    state.listSearch = '';
    state.commitments.horizon_days = 7;
    state.commitments.fixed_events = [];
    state.pinnedBlocks = [{
      block_id: 'B_PIN_LIST', task_id: 'T_LIST_1', title: 'Làm Lab List',
      day: 'Monday', start_time: '09:00', end_time: '10:00',
      start_slot: 36, end_slot: 40, duration_min: 60, state: 'PINNED',
    }];
    state.tasks = [{
      task_id: 'T_LIST_1', title: 'Làm Lab List', duration_min: 60,
      deadline_day: 'Monday', deadline_time: '23:59', priority: 4, category: 'LAB', cognitive_load: 3,
    }];
    state.currentSchedule = {
      blocks: [{
        block_id: 'B_PIN_LIST', task_id: 'T_LIST_1', title: 'Làm Lab List',
        day: 'Monday', start_time: '09:00', end_time: '10:00',
        start_slot: 36, end_slot: 40, duration_min: 60, priority: 4, category: 'LAB', cognitive_load: 3,
        state: 'PINNED',
        reasons: [{ code: 'CRUNCH_RELAXED', text: 'Sprint' }, { code: 'ENERGY_MATCH', energy_level: 3, focus_preference: 'MORNING' }],
      }],
      unplaced_tasks: [],
    };
    const listContainer = makeEl();
    renderListView(listContainer, { onInspectBlock() {}, onTogglePin() {}, onEditTask() {}, onDeleteTask() {} });
    const listHtml = listContainer.innerHTML;
    if (listHtml.includes('Khóa Highlight') || listHtml.includes('data-list-pin=') || listHtml.includes('data-list-inspect=') || listHtml.includes('data-list-edit-task="T_LIST_1"')) {
      throw new Error('Scheduled row in Danh sách việc still shows removed pin/detail/edit controls: ' + listHtml);
    }
    if (!listHtml.includes('data-list-del-task="T_LIST_1"')) {
      throw new Error('Delete button missing from Danh sách việc scheduled row');
    }

    renderBlockInspectorModal(blockModal, state.currentSchedule.blocks[0], null, {});
    const inspBodyHtml = blockModal.querySelector('#blockModalBody').innerHTML;
    if (inspBodyHtml.includes('Lịch dày')) {
      throw new Error('Block Inspector modal still displays Lịch dày badge in user mode');
    }

    // 7) Workbench drag fallback & early-morning visibility + stale pending proposal guard
    const earlyComm = {
      ...state.commitments,
      sleep_schedule: { daily_start_time: '23:30', daily_end_time: '05:00', is_hard_lock: true },
    };
    state.commitments = earlyComm;
    state.currentSchedule = {
      blocks: [{
        block_id: 'EARLY_1', task_id: 'T_EARLY', title: 'Chạy sáng sớm',
        day: 'Monday', start_time: '05:00', end_time: '06:00',
        start_slot: 20, end_slot: 24, duration_min: 60, state: 'ACCEPTED',
      }],
      unplaced_tasks: [],
    };
    openManualWorkbenchModal({}, {});
    if (!wbRoot.innerHTML.includes('data-wb-cal-block="EARLY_1"')) {
      throw new Error('Early-morning <06:00 block vanished in Workbench when showSleep=false');
    }
    """
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"Node UI audit failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"


def test_app_ignores_stale_pending_proposal_bundle_after_revision_bump():
    app_js = (UI_DIR / "app.js").read_text(encoding="utf-8")
    wb_js = (UI_DIR / "js" / "chat-options-workbench.js").read_text(encoding="utf-8")
    assert "b._baseRevision && b._baseRevision !== state.scheduleRevision" in app_js
    assert "const dragSnapshot = activeWbDrag" in wb_js
    assert "overflowedCells" in wb_js


def test_clear_chat_dynamic_sleep_highlight_persistence_and_help_tooltip_contracts():
    import subprocess

    index_html = (UI_DIR / "index.html").read_text(encoding="utf-8")
    app_js = (UI_DIR / "app.js").read_text(encoding="utf-8")
    chat_css = (UI_DIR / "css" / "chat.css").read_text(encoding="utf-8")
    shell_css = (UI_DIR / "css" / "shell.css").read_text(encoding="utf-8")

    # 1) No Clear Chat button in Topbar + sticky/unclipped full chat header + disabled state styles
    assert 'id="btnTopbarClearChat"' not in index_html
    assert ".chat-surface.is-full .chat-full-head" in shell_css
    assert "152px" in chat_css

    # 2) Dynamic Sleep Controls + Label in Settings Popover
    assert 'id="lblSettingHideSleep"' in index_html
    assert 'id="lblSettingSleepHint"' in index_html
    assert 'id="inpSettingSleepStart"' in index_html
    assert 'id="inpSettingSleepEnd"' in index_html
    assert 'id="btnSaveSettingSleep"' in index_html
    assert "function syncSleepScheduleSettingsDom(" in app_js

    # 3) Second `?` help button for Cell Highlight Mechanism
    assert 'id="btnScheduleRulesHelp"' in index_html
    assert 'id="btnHighlightRulesHelp"' in index_html
    assert "function buildHighlightMechanismHelpHtml()" in app_js

    # 4) Weekly Calendar Highlight persists across tab switches & past-checkin cleans pinnedBlocks
    set_view_section = app_js.split("function setActiveView(", 1)[1].split("function renderAll()", 1)[0]
    assert "resetAllBlockHighlights()" not in set_view_section
    assert "pastBlk.block_id" in app_js and "state.pinnedBlocks" in app_js

    # 5) Functional Node DOM + Utility tests
    node_script = r"""
    const makeEl = () => ({
      innerHTML: '',
      hidden: false,
      value: '',
      checked: false,
      disabled: false,
      style: {},
      classList: { toggle() {}, add() {}, remove() {}, contains() { return false; } },
      setAttribute() {},
      getAttribute() { return ''; },
      addEventListener() {},
      querySelector() { return null; },
      querySelectorAll() { return []; },
      scrollIntoView() {},
    });
    const chatFull = makeEl();
    const copilotBox = makeEl();
    const calBox = makeEl();
    const wbModal = makeEl();
    const wbRoot = makeEl();
    wbModal.querySelector = () => makeEl();
    globalThis.document = {
      getElementById(id) {
        if (id === 'viewChat') return chatFull;
        if (id === 'calendarCopilotDrawer') return copilotBox;
        if (id === 'manualWorkbenchModal') return wbModal;
        if (id === 'manualWorkbenchBody') return wbRoot;
        return null;
      },
      querySelector() { return null; },
      querySelectorAll() { return []; },
      addEventListener() {},
      removeEventListener() {},
      body: { classList: { toggle() {} }, setAttribute() {} },
    };
    globalThis.window = { innerWidth: 1280, addEventListener() {}, setTimeout() { return 1; } };
    globalThis.localStorage = { getItem() { return ''; }, setItem() {} };

    const { computeVisibleCalendarHourRange } = await import('./smartschedule/ui/js/utils.js');
    const { renderCalendarView } = await import('./smartschedule/ui/js/render-calendar.js');
    const { renderChatWorkspaces } = await import('./smartschedule/ui/js/chat-assistant.js');
    const { openManualWorkbenchModal } = await import('./smartschedule/ui/js/chat-options-workbench.js');
    const { state } = await import('./smartschedule/ui/js/state.js');

    // A) Dynamic sleep hour range calculation
    const rDefault = computeVisibleCalendarHourRange({ daily_start_time: '23:30', daily_end_time: '06:30' }, true);
    if (rDefault.startHour !== 6 || rDefault.endHour !== 24) throw new Error('Expected 6..24, got ' + JSON.stringify(rDefault));

    const rEarly = computeVisibleCalendarHourRange({ daily_start_time: '22:00', daily_end_time: '05:00' }, true);
    if (rEarly.startHour !== 5 || rEarly.endHour !== 22) throw new Error('Expected 5..22 for 22:00-05:00, got ' + JSON.stringify(rEarly));

    const rHalf = computeVisibleCalendarHourRange({ daily_start_time: '22:30', daily_end_time: '05:30' }, true);
    if (rHalf.startHour !== 5 || rHalf.endHour !== 23) throw new Error('Expected 5..23 for 22:30-05:30, got ' + JSON.stringify(rHalf));

    const rMid = computeVisibleCalendarHourRange({ daily_start_time: '00:00', daily_end_time: '07:00' }, true);
    if (rMid.startHour !== 7 || rMid.endHour !== 24) throw new Error('Expected 7..24 for 00:00-07:00, got ' + JSON.stringify(rMid));

    const rLate = computeVisibleCalendarHourRange({ daily_start_time: '01:00', daily_end_time: '08:00' }, true);
    if (rLate.startHour !== 8 || rLate.endHour !== 24) throw new Error('Expected 8..24 for 01:00-08:00, got ' + JSON.stringify(rLate));

    const rLateEv = computeVisibleCalendarHourRange({ daily_start_time: '01:00', daily_end_time: '08:00' }, true, [{ startMin: 15, endMin: 45 }]);
    if (rLateEv.startHour !== 0 || rLateEv.endHour !== 24) throw new Error('Midnight event should prevent hiding 00:00-01:00, got ' + JSON.stringify(rLateEv));

    const rShown = computeVisibleCalendarHourRange({ daily_start_time: '22:00', daily_end_time: '05:00' }, false);
    if (rShown.startHour !== 0 || rShown.endHour !== 24) throw new Error('hideSleepHours=false must show 0..24');

    // B) Calendar view omits 00..04 and 22..23 when sleep is 22:00-05:00, and leaves new tasks unpinned by default
    state.commitments = {
      planning_week_start: '2026-11-30T00:00:00+07:00',
      now: '2026-11-30T08:00:00+07:00',
      horizon_days: 7,
      sleep_schedule: { daily_start_time: '22:00', daily_end_time: '05:00', is_hard_lock: true },
      fixed_events: [],
      personal_habits: [],
    };
    state.hideSleepHours = true;
    state.visibleDaysCount = 1;
    state.scrubberStartDay = 0;
    state.viewWeekOffset = 0;
    state.tasks = [
      { task_id: 'T_PINNED', title: 'Ghim cố định', duration_min: 60 },
      { task_id: 'T_FREE', title: 'Mới thêm', duration_min: 60 },
    ];
    state.pinnedBlocks = [{ block_id: 'B_PIN', task_id: 'T_PINNED', day: 'Monday', start_slot: 36, end_slot: 40, duration_min: 60 }];
    state.currentSchedule = {
      blocks: [
        { block_id: 'B_PIN', task_id: 'T_PINNED', title: 'Ghim cố định', day: 'Monday', start_time: '09:00', end_time: '10:00', start_slot: 36, end_slot: 40, duration_min: 60 },
        { block_id: 'B_FREE', task_id: 'T_FREE', title: 'Mới thêm', day: 'Monday', start_time: '14:00', end_time: '15:00', start_slot: 56, end_slot: 60, duration_min: 60 },
      ],
      unplaced_tasks: [],
    };
    renderCalendarView(calBox, {});
    if (!calBox.innerHTML.includes('>05:00<') || !calBox.innerHTML.includes('>21:00<')) {
      throw new Error('Calendar missing expected awake hours 05:00 / 21:00');
    }
    if (calBox.innerHTML.includes('>04:00<') || calBox.innerHTML.includes('>22:00<') || calBox.innerHTML.includes('>23:00<')) {
      throw new Error('Calendar failed to hide sleep hours for 22:00-05:00');
    }
    // B_PIN should be pinned while B_FREE remains unpinned on Weekly Calendar
    const pinBtnPinned = calBox.innerHTML.match(/<button[^>]*data-cal-pin-btn="B_PIN"[^>]*>/)?.[0] || '';
    const pinBtnFree = calBox.innerHTML.match(/<button[^>]*data-cal-pin-btn="B_FREE"[^>]*>/)?.[0] || '';
    if (!pinBtnPinned.includes('is-pinned') || pinBtnFree.includes('is-pinned')) {
      throw new Error('Weekly calendar pin state mismatch: ' + pinBtnPinned + ' vs ' + pinBtnFree);
    }

    // C) Manual Workbench MUST still default ALL left-calendar blocks to highlighted (demo mode)
    openManualWorkbenchModal({}, {});
    const wbPinFreeBtn = wbRoot.innerHTML.match(/<button[^>]*data-wb-pin-btn="B_FREE"[^>]*>/)?.[0] || '';
    if (
      !wbRoot.innerHTML.includes('data-wb-cal-block="B_FREE"') ||
      !wbRoot.innerHTML.includes('is-lock-highlighted') ||
      !wbPinFreeBtn.includes('is-pinned')
    ) {
      throw new Error('Manual Workbench did not default calendar blocks to highlighted');
    }

    // D) Clear chat button rendered in both empty (disabled) and active (enabled) full chat & copilot views
    state.chatMessages = [];
    state.copilotMessages = [];
    renderChatWorkspaces({});
    if (!chatFull.innerHTML.includes('data-clear-chat-history') || !copilotBox.innerHTML.includes('data-clear-chat-history')) {
      throw new Error('Clear chat button missing when chat has 0 messages');
    }
    if (!chatFull.innerHTML.includes('disabled') || !copilotBox.innerHTML.includes('disabled')) {
      throw new Error('Empty chat Clear chat button should be visibly disabled');
    }
    state.chatMessages = [{ id: 'U1', role: 'user', text: 'Xin chào' }];
    state.copilotMessages = [{ id: 'C1', role: 'user', text: 'Đổi giờ' }];
    renderChatWorkspaces({});
    const fullClearLine = chatFull.innerHTML.match(/<button[^>]*data-clear-chat-history[^>]*>/)[0];
    const copilotClearLine = copilotBox.innerHTML.match(/<button[^>]*data-clear-chat-history[^>]*>/)[0];
    if (fullClearLine.includes('disabled') || copilotClearLine.includes('disabled')) {
      throw new Error('Clear chat button stayed disabled after messages were added');
    }
    """
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", node_script],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"Node UI contract test failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"


def test_conflict_preview_modal_and_workbench_rename():
    """Conflict quick-chips & edge-case PROMPT buttons defer resolution until preview confirm,
    preview modal highlights changed fixed events, and Manual Workbench supports renaming everywhere."""
    import subprocess

    node_script = r"""
    const noop = () => {};
    const makeEl = () => {
      const listeners = {};
      const attrs = {};
      const el = {
        innerHTML: '',
        textContent: '',
        value: '',
        checked: false,
        disabled: false,
        hidden: false,
        style: {},
        _listeners: listeners,
        _children: {},
        classList: {
          _set: new Set(),
          add(...cls) { cls.forEach((c) => this._set.add(c)); },
          remove(...cls) { cls.forEach((c) => this._set.delete(c)); },
          toggle(c, force) {
            if (force === undefined) {
              if (this._set.has(c)) this._set.delete(c); else this._set.add(c);
            } else if (force) this._set.add(c); else this._set.delete(c);
          },
          contains(c) { return this._set.has(c); },
        },
        setAttribute(k, v) { attrs[k] = String(v); },
        getAttribute(k) { return attrs[k] ?? null; },
        hasAttribute(k) { return Object.prototype.hasOwnProperty.call(attrs, k); },
        removeAttribute(k) { delete attrs[k]; },
        focus: noop,
        select: noop,
        scrollIntoView: noop,
        closest: () => null,
        getBoundingClientRect: () => ({ left: 100, top: 100, bottom: 120, right: 200 }),
        addEventListener(ev, fn) {
          listeners[ev] = listeners[ev] || [];
          listeners[ev].push(fn);
        },
        querySelector(sel) {
          if (!el._children[sel]) el._children[sel] = makeEl();
          return el._children[sel];
        },
        querySelectorAll(sel) {
          const out = [];
          const attrMatch = sel.match(/^\[([a-zA-Z0-9_-]+)\]$/);
          if (attrMatch && el.innerHTML) {
            const attrName = attrMatch[1];
            const tagRe = new RegExp('<[^>]+' + attrName + '="[^"]+"[^>]*>', 'g');
            const oneAttrRe = /([a-zA-Z0-9_-]+)="([^"]*)"/g;
            let tm;
            while ((tm = tagRe.exec(el.innerHTML)) !== null) {
              const child = makeEl();
              let am;
              while ((am = oneAttrRe.exec(tm[0])) !== null) {
                child.setAttribute(am[1], am[2]);
              }
              out.push(child);
            }
            el._lastAll = el._lastAll || {};
            el._lastAll[sel] = out;
          }
          return out;
        },
      };
      return el;
    };

    const chatFull = makeEl();
    const copilotBox = makeEl();
    const previewModal = makeEl();
    const previewBody = makeEl();
    const previewTitle = makeEl();
    const wbModal = makeEl();
    const wbRoot = makeEl();
    const ctxMenu = makeEl();
    const blockModal = makeEl();

    globalThis.document = {
      getElementById(id) {
        if (id === 'viewChat') return chatFull;
        if (id === 'calendarCopilotDrawer') return copilotBox;
        if (id === 'optionPreviewModal') return previewModal;
        if (id === 'optionPreviewModalBody') return previewBody;
        if (id === 'optionPreviewModalTitle') return previewTitle;
        if (id === 'manualWorkbenchModal') return wbModal;
        if (id === 'manualWorkbenchBody') return wbRoot;
        if (id === 'wbContextMenu') return ctxMenu;
        if (id === 'blockModal') return blockModal;
        return null;
      },
      querySelector: () => null,
      querySelectorAll: () => [],
      addEventListener: noop,
      removeEventListener: noop,
      body: { classList: { toggle: noop }, setAttribute: noop },
    };
    globalThis.window = { innerWidth: 1280, addEventListener: noop, removeEventListener: noop, setTimeout: () => 1 };
    globalThis.localStorage = { getItem: () => null, setItem: noop };

    const { state } = await import('./smartschedule/ui/js/state.js');
    const { renderChatWorkspaces } = await import('./smartschedule/ui/js/chat-assistant.js');
    const { openOptionPreviewModal, openManualWorkbenchModal } = await import('./smartschedule/ui/js/chat-options-workbench.js');

    // 1) Chat quick-chips for DEFINITION_OVERLAP & PROMPT edge-case actions pass isConflictFix & wait for confirmation
    let sentPrompts = [];
    const originMsg = {
      id: 'MSG_CONF',
      role: 'ai',
      text: 'Khung giờ bị trùng.',
      conflict: 'DEFINITION_OVERLAP',
      quickChips: [
        { label: 'Thứ 3 08:00-10:00', prompt: 'Học Anh từ 08:00 đến 10:00 Thứ 3', is_conflict_fix: true },
      ],
      edgeCase: {
        type: 'DEADLOCK',
        message_vi: 'Kẹt lịch',
        suggestions: [{ action: 'PROMPT', label: 'Nới hạn', prompt: 'Dời hạn sang Chủ Nhật' }],
      },
    };
    state.chatMessages = [originMsg];
    state.copilotMessages = [];
    renderChatWorkspaces({
      onSendChatPrompt: (prompt, modeHint, _atts, _ch, meta) => sentPrompts.push({ prompt, modeHint, meta }),
    });
    if (!chatFull.innerHTML.includes('data-chat-chip-conflict="1"')) {
      throw new Error('Conflict chip must render data-chat-chip-conflict="1"');
    }
    const chipStub = (chatFull._lastAll['[data-chat-chip-prompt]'] || [])[0];
    if (!chipStub) throw new Error('Expected conflict chip element');
    (chipStub._listeners.click || [])[0]?.({ preventDefault: noop });
    if (sentPrompts.length !== 1 || !sentPrompts[0].meta?.isConflictFix || sentPrompts[0].meta?.sourceMsgId !== 'MSG_CONF') {
      throw new Error('Conflict chip must pass isConflictFix & sourceMsgId: ' + JSON.stringify(sentPrompts));
    }
    if (originMsg.conflictResolved) {
      throw new Error('conflictResolved must stay false before user confirms preview');
    }

    originMsg.conflictResolved = true;
    renderChatWorkspaces({});
    if (!chatFull.innerHTML.includes('Đã áp dụng phương án xử lý xung đột') || chatFull.innerHTML.includes('data-chat-chip-conflict="1"')) {
      throw new Error('Resolved conflict message should hide conflict chips and show resolved badge');
    }

    // 2) openOptionPreviewModal highlights fixed events & executes custom onAccept only upon confirm click
    let customAccepted = 0;
    const customCfg = {
      modalTitle: 'Xem trước đề xuất gỡ xung đột',
      confirmLabel: '✅ Đồng ý & Cập nhật vào lịch',
      hideManualBtn: true,
      bundle: {
        baseline_commitments: {
          planning_week_start: '2026-11-30T00:00:00+07:00',
          sleep_schedule: { daily_start_time: '23:30', daily_end_time: '06:30' },
          fixed_events: [],
        },
        baseline_blocks: [],
        options: [],
      },
      opt: {
        option_id: 'CUSTOM_FE',
        label: 'Phương án gỡ xung đột',
        highlight_fixed_ids: ['FE_NEW'],
        commitments: {
          planning_week_start: '2026-11-30T00:00:00+07:00',
          sleep_schedule: { daily_start_time: '23:30', daily_end_time: '06:30' },
          fixed_events: [
            {
              event_id: 'FE_NEW',
              title: 'Học thêm Anh',
              day_of_week: ['Tuesday'],
              start_time: '08:00',
              end_time: '10:00',
              category: 'CLASS',
            },
          ],
        },
        schedule: { blocks: [] },
      },
      onAccept: () => { customAccepted += 1; },
    };
    openOptionPreviewModal(null, null, {}, customCfg);
    if (!previewBody.innerHTML.includes('prev-cell-new') || !previewBody.innerHTML.includes('Học thêm Anh')) {
      throw new Error('Preview modal failed to highlight new fixed event FE_NEW');
    }
    const backBtn = previewBody.querySelector('#btnPreviewBackToChat');
    (backBtn._listeners.click || [])[0]?.();
    if (customAccepted !== 0) {
      throw new Error('Canceling preview modal must not run onAccept');
    }
    openOptionPreviewModal(null, null, {}, customCfg);
    const acceptBtn = previewBody.querySelector('#btnPreviewAcceptOption');
    (acceptBtn._listeners.click || [])[0]?.();
    if (customAccepted !== 1) {
      throw new Error('Confirming preview modal must invoke custom onAccept once');
    }

    // 3) Manual Workbench rename across + Ô việc, Tray card, and Split Calendar blocks
    state.commitments = {
      planning_week_start: '2026-11-30T00:00:00+07:00',
      now: '2026-11-30T08:00:00+07:00',
      horizon_days: 7,
      sleep_schedule: { daily_start_time: '23:30', daily_end_time: '06:30', is_hard_lock: true },
      fixed_events: [],
      personal_habits: [],
    };
    state.tasks = [
      { task_id: 'T_SPLIT', title: 'Code Lab', duration_min: 120, category: 'ASSIGNMENT', is_splittable: true },
      { task_id: 'T_TRAY', title: 'Việc Tray Cũ', duration_min: 60, category: 'ASSIGNMENT' },
    ];
    state.currentSchedule = {
      blocks: [
        {
          block_id: 'B_S1',
          task_id: 'T_SPLIT',
          title: 'Code Lab (Phần 1/2)',
          day: 'Monday',
          start_time: '14:00',
          end_time: '15:00',
          start_slot: 56,
          end_slot: 60,
          duration_min: 60,
          chunk_index: 1,
          total_chunks: 2,
          category: 'ASSIGNMENT',
          state: 'ACCEPTED',
        },
        {
          block_id: 'B_S2',
          task_id: 'T_SPLIT',
          title: 'Code Lab (Phần 2/2)',
          day: 'Tuesday',
          start_time: '14:00',
          end_time: '15:00',
          start_slot: 96 + 56,
          end_slot: 96 + 60,
          duration_min: 60,
          chunk_index: 2,
          total_chunks: 2,
          category: 'ASSIGNMENT',
          state: 'ACCEPTED',
        },
      ],
      unplaced_tasks: [
        { task_id: 'T_TRAY', title: 'Việc Tray Cũ', duration_min: 60, category: 'ASSIGNMENT', reason_code: 'NO_FREE_SLOT' },
      ],
    };
    let savedWb = null;
    openManualWorkbenchModal({}, {
      onSaveManualWorkbench: (payload) => { savedWb = payload; },
    });

    // 3a) Click + Ô việc -> opens RENAME inline tool immediately with quick durations
    const addBlankBtn = wbRoot.querySelector('#btnWbAddBlankCell');
    (addBlankBtn._listeners.click || [])[0]?.();
    if (!wbRoot.innerHTML.includes('id="inpWbRenameTitle"') || !wbRoot.innerHTML.includes('id="btnWbSaveRename"')) {
      throw new Error('+ Ô việc must open inline RENAME tool automatically');
    }
    const inpBlank = wbRoot.querySelector('#inpWbRenameTitle');
    inpBlank.value = 'Ôn Toán Rời Rạc';
    const dur90 = (wbRoot._lastAll['[data-wb-quick-dur]'] || []).find((b) => b.getAttribute('data-wb-quick-dur') === '90');
    if (!dur90) throw new Error('Expected 90m quick duration button inside new blank cell rename tool');
    (dur90._listeners.click || [])[0]?.();
    wbRoot.querySelector('#inpWbRenameTitle').value = 'Ôn Toán Rời Rạc';
    const saveRenameBlank = wbRoot.querySelector('#btnWbSaveRename');
    (saveRenameBlank._listeners.click || [])[0]?.();
    if (!wbRoot.innerHTML.includes('Ôn Toán Rời Rạc') || !wbRoot.innerHTML.includes('90p')) {
      throw new Error('Saving new blank cell rename & duration failed');
    }

    // 3b) Rename existing tray cell via [data-wb-rename-cell]
    const renameTrayBtn = (wbRoot._lastAll['[data-wb-rename-cell]'] || []).find((b) => b.getAttribute('data-wb-rename-cell') === 'wb_unplaced_T_TRAY');
    if (!renameTrayBtn) throw new Error('Expected inline rename button on tray cell');
    (renameTrayBtn._listeners.click || [])[0]?.({ stopPropagation: noop });
    wbRoot.querySelector('#inpWbRenameTitle').value = 'Đọc Tài Liệu Mới';
    (wbRoot.querySelector('#btnWbSaveRename')._listeners.click || [])[0]?.();
    if (!wbRoot.innerHTML.includes('Đọc Tài Liệu Mới') || wbRoot.innerHTML.includes('Việc Tray Cũ')) {
      throw new Error('Renaming tray cell did not update title');
    }

    // 3c) Rename placed split block via [data-wb-rename-block] -> syncs all chunks keeping (Phần X/Y)
    const renameBlkBtn = (wbRoot._lastAll['[data-wb-rename-block]'] || []).find((b) => b.getAttribute('data-wb-rename-block') === 'B_S1');
    if (!renameBlkBtn) throw new Error('Expected inline rename button on left calendar block');
    (renameBlkBtn._listeners.click || [])[0]?.({ stopPropagation: noop });
    if (!wbRoot.innerHTML.includes('value="Code Lab"')) {
      throw new Error('Block rename input should strip (Phần 1/2) suffix when prefilling');
    }
    wbRoot.querySelector('#inpWbRenameTitle').value = 'Viết Báo Cáo';
    (wbRoot.querySelector('#btnWbSaveRename')._listeners.click || [])[0]?.();
    if (!wbRoot.innerHTML.includes('Viết Báo Cáo (Phần 1/2)') || !wbRoot.innerHTML.includes('Viết Báo Cáo (Phần 2/2)')) {
      throw new Error('Renaming split block must update both sibling chunks while preserving (Phần X/Y)');
    }

    // 3d) Commit save & verify clean persisted task/block/unplaced titles
    (wbRoot.querySelector('#btnWbSaveCommit')._listeners.click || [])[0]?.();
    if (!savedWb) throw new Error('Save callback did not fire');
    const splitTaskSaved = savedWb.tasks.find((t) => t.task_id === 'T_SPLIT');
    const trayTaskSaved = savedWb.tasks.find((t) => t.task_id === 'T_TRAY');
    const blankTaskSaved = savedWb.tasks.find((t) => t.title === 'Ôn Toán Rời Rạc');
    if (!splitTaskSaved || splitTaskSaved.title !== 'Viết Báo Cáo') {
      throw new Error('Expected renamed split task title in saved.tasks: ' + JSON.stringify(splitTaskSaved));
    }
    if (!trayTaskSaved || trayTaskSaved.title !== 'Đọc Tài Liệu Mới') {
      throw new Error('Expected renamed tray task title in saved.tasks: ' + JSON.stringify(trayTaskSaved));
    }
    if (!blankTaskSaved || blankTaskSaved.duration_min !== 90) {
      throw new Error('Expected new renamed 90m task in saved.tasks: ' + JSON.stringify(blankTaskSaved));
    }
    """
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", node_script],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"Conflict preview & workbench rename UI test failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"


def test_recurring_fixed_event_collision_flashes_exact_target_day():
    import subprocess

    wb_js = (REPO_ROOT / "smartschedule" / "ui" / "js" / "chat-options-workbench.js").read_text(encoding="utf-8")
    app_js = (REPO_ROOT / "smartschedule" / "ui" / "app.js").read_text(encoding="utf-8")
    assert 'data-wb-fixed-day="${d}"' in wb_js
    assert '[data-wb-fixed-day="${collision.day_index}"][data-wb-fixed-id="${CSS.escape(collision.target_id)}"]' in wb_js
    assert '[data-cal-fixed-day="${day_index}"][data-cal-fixed-id="${escapedFixedId}"]' in app_js

    node_script = r"""
    globalThis.localStorage = { getItem: () => null };
    globalThis.CSS = { escape: (s) => String(s) };
    const noop = () => {};
    const makeEl = () => ({
      innerHTML: '',
      hidden: false,
      style: {},
      classList: { add: noop, remove: noop, toggle: noop },
      querySelector: () => null,
      querySelectorAll: () => [],
      addEventListener: noop,
    });
    const modal = makeEl();
    const root = makeEl();
    const ctxMenu = makeEl();
    globalThis.document = {
      getElementById: (id) => (
        id === 'manualWorkbenchModal' ? modal :
        id === 'manualWorkbenchBody' ? root :
        id === 'wbContextMenu' ? ctxMenu : null
      ),
      addEventListener: noop,
      removeEventListener: noop,
      documentElement: { style: { setProperty: noop } },
    };

    const { state } = await import('./smartschedule/ui/js/state.js');
    const { openManualWorkbenchModal } = await import('./smartschedule/ui/js/chat-options-workbench.js');

    state.commitments = {
      planning_week_start: '2026-12-07T00:00:00+07:00',
      now: '2026-12-07T08:00:00+07:00',
      horizon_days: 7,
      sleep_schedule: { daily_start_time: '23:30', daily_end_time: '06:30' },
      fixed_events: [
        {
          event_id: 'ICS-E02',
          title: 'Ăn trưa',
          day_of_week: 'ALL',
          start_time: '12:00',
          end_time: '12:45',
          category: 'MEAL',
        },
      ],
    };
    state.tasks = [];
    state.pinnedBlocks = [];
    state.currentSchedule = { blocks: [], unplaced_tasks: [] };

    openManualWorkbenchModal({}, {});
    const html = root.innerHTML;
    for (let d = 0; d < 7; d++) {
      const marker = `data-wb-fixed-day="${d}"`;
      if (!html.includes(marker)) {
        throw new Error(`Missing recurring fixed day marker: ${marker}`);
      }
    }
    """
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", node_script],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"Recurring fixed-day marker check failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"



