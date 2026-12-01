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
    """
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"Node UI audit failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
