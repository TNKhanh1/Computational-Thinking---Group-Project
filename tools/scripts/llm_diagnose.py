"""
Live LLM diagnostics for the Chat Brain (`tools/scripts/llm_diagnose.py`).

Answers two questions with real API calls (keys are read from `environments/.env` / env vars and are
NEVER printed):
  1. Why does Gemini keep falling back to `-lite`?  (`gemini` sub-command)
     For each model it sends the REAL ChatBrain request (system instruction + JSON schema + context)
     with and without `thinking_level=LOW` and prints latency, thought tokens and the error class.
     A full Flash reply > 12s without thinking config confirms the ReadTimeout -> cooldown -> -lite chain.
  2. Is DeepSeek (or another OpenAI-compatible model) better for this app?  (`bench` sub-command)
     Runs a fixed set of Vietnamese prompts through every configured provider and scores
     JSON validity + correct `action` + key fields, with latency. Scheduling quality itself is
     identical for every provider (the solver decides), so only understanding is compared.

Usage (from repo root, PowerShell):
  .venv\\Scripts\\python.exe -I tools\\scripts\\llm_diagnose.py gemini
  .venv\\Scripts\\python.exe -I tools\\scripts\\llm_diagnose.py bench --providers gemini,deepseek
Each `gemini` run costs about 2 calls per model; `bench` costs len(CASES) calls per provider.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_ROOT))

from smartschedule.core.models import CommitmentsProfile, FixedEvent, SleepSchedule  # noqa: E402
from smartschedule.nlp import chat_brain, llm_providers  # noqa: E402
from smartschedule.nlp.parser_controller import _load_local_env  # noqa: E402

# (prompt, expected action, expected field checks)
CASES: List[Tuple[str, str, Dict[str, Any]]] = [
    ("Thêm việc ôn Giải tích 2 tiếng trước thứ 5", "ADD_TASKS", {"duration_min": 120, "deadline_day": "Thursday"}),
    ("Học nhóm từ 19h đến 21h tối nay", "ADD_TASKS", {"start_time": "19:00", "end_time": "21:00"}),
    ("Mỗi thứ 2, 4, 6 mình đi gym 17h30 đến 18h30", "ADD_FIXED_EVENT", {}),
    ("Xóa việc đọc sách đi", "DELETE_ITEM", {}),
    ("Mình vừa làm xong bài lab rồi, mất 90 phút", "COMPLETE_TASK", {}),
    ("Dời hạn bài tập Toán sang thứ 7", "UPDATE_TASK", {}),
    ("Chiều nay 3h đến 5h mình bị kẹt việc nhà đột xuất", "REPORT_DISRUPTION", {}),
    ("Hôm nay mình còn rảnh lúc nào?", "QUERY_OR_CHAT", {}),
    ("Thêm việc làm đồ án", "ASK_CLARIFICATION", {}),
    ("Viết báo cáo 1 tiếng rưỡi, không làm buổi sáng, hạn thứ 6", "ADD_TASKS", {"duration_min": 90}),
]


def _profile() -> CommitmentsProfile:
    return CommitmentsProfile(
        student_id="DIAG",
        planning_week_start="2026-11-02T00:00:00+07:00",
        now="2026-11-02T08:00:00+07:00",
        sleep_schedule=SleepSchedule(daily_start_time="23:30", daily_end_time="06:30", is_hard_lock=True),
        fixed_events=[
            FixedEvent(event_id="MEAL_LUNCH", title="Ăn trưa", day_of_week="ALL", start_time="12:00", end_time="12:45", category="MEAL"),
        ],
        horizon_days=7,
    )


_TASKS = [
    {"task_id": "T_READ", "title": "Đọc sách", "duration_min": 30, "deadline_day": "Friday", "deadline_time": "23:59"},
    {"task_id": "T_LAB", "title": "Bài lab", "duration_min": 60, "deadline_day": "Wednesday", "deadline_time": "23:59"},
    {"task_id": "T_MATH", "title": "Bài tập Toán", "duration_min": 60, "deadline_day": "Thursday", "deadline_time": "23:59"},
]


def _ctx(prompt: str) -> Tuple[str, str]:
    sys_inst = chat_brain.build_chat_brain_system_instruction()
    user_ctx = chat_brain.build_chat_brain_user_context(prompt=prompt, profile=_profile(), tasks_raw=_TASKS)
    return sys_inst, user_ctx


def cmd_gemini(args: argparse.Namespace) -> int:
    key = str(os.getenv("GEMINI_API_KEY") or "").strip()
    if not key or chat_brain.genai is None:
        print("GEMINI_API_KEY chưa có trong environments/.env hoặc chưa cài google-genai.")
        return 2
    print(f"GEMINI_MODEL trong .env: {os.getenv('GEMINI_MODEL') or '(trống)'}")
    if "lite" in str(os.getenv("GEMINI_MODEL") or "").lower():
        print("  -> .env đang ghim một model -lite: bản cũ tự lưu model dự phòng; đổi lại gemini-3.5-flash nếu muốn dùng Flash.")
    models = chat_brain.discover_available_models(key, force_refresh=True)
    print(f"Model khả dụng (đã xếp hạng): {models[:8]}")
    targets = args.models.split(",") if args.models else [m for m in models if "flash" in m][:2]
    client = chat_brain._build_genai_client(key)
    sys_inst, user_ctx = _ctx(args.prompt)
    base = chat_brain.genai_types.GenerateContentConfig(
        system_instruction=sys_inst,
        response_mime_type="application/json",
        response_schema=chat_brain.ChatBrainPlan,
        temperature=0.1,
        max_output_tokens=2048,
    )
    long_http = chat_brain.genai_types.HttpOptions(timeout=60000, retry_options=chat_brain.genai_types.HttpRetryOptions(attempts=1))
    print(f"\n{'model':28} {'cấu hình':22} {'giây':>6} {'thought tok':>11}  kết quả")
    for m in targets:
        variants = [("mặc định SDK (bản cũ)", base.model_copy(update={"http_options": long_http}))]
        tuned = chat_brain.config_for_model(base, m)
        if getattr(tuned, "thinking_config", None) is not None:
            variants.append(("thinking=LOW (bản mới)", tuned.model_copy(update={"http_options": long_http})))
        for label, cfg in variants:
            t0 = time.perf_counter()
            try:
                resp = client.models.generate_content(model=m, contents=user_ctx, config=cfg)
                dt = time.perf_counter() - t0
                plan = chat_brain._parse_brain_plan_response(resp)
                thoughts = getattr(getattr(resp, "usage_metadata", None), "thoughts_token_count", None)
                verdict = f"OK action={plan.action}" if plan else "JSON lỗi"
                if dt > 12:
                    verdict += "  (>12s: bản cũ sẽ ReadTimeout -> cooldown -> chuyển -lite)"
                print(f"{m:28} {label:22} {dt:6.1f} {str(thoughts):>11}  {verdict}")
            except Exception as exc:
                dt = time.perf_counter() - t0
                code, _ = chat_brain._classify_gemini_error(exc)
                daily = " (hết hạn mức NGÀY)" if code == "QUOTA_EXCEEDED" and "perday" in str(exc).lower().replace(" ", "") else ""
                print(f"{m:28} {label:22} {dt:6.1f} {'-':>11}  {code}{daily}")
            time.sleep(args.gap)
    return 0


def _score(plan: Any, expected_action: str, checks: Dict[str, Any]) -> Tuple[bool, bool]:
    if plan is None:
        return False, False
    action_ok = plan.action == expected_action
    fields_ok = True
    if checks and plan.tasks_to_add:
        t = plan.tasks_to_add[0]
        for k, v in checks.items():
            if getattr(t, k, None) != v:
                fields_ok = False
    elif checks:
        fields_ok = False
    return action_ok, fields_ok


def cmd_bench(args: argparse.Namespace) -> int:
    providers = [p.strip() for p in args.providers.split(",") if p.strip()]
    for prov in providers:
        rows = []
        for prompt, exp_action, checks in CASES[: args.limit]:
            sys_inst, user_ctx = _ctx(prompt)
            t0 = time.perf_counter()
            err: Dict[str, Any] = {}
            plan = None
            if prov == "gemini":
                key = str(os.getenv("GEMINI_API_KEY") or "").strip()
                if not key:
                    print("gemini: chưa có GEMINI_API_KEY")
                    break
                res = chat_brain._plan_with_gemini(prompt=prompt, profile=_profile(), tasks_raw=_TASKS, error_out=err, workspace_id=f"bench_{time.time()}")
                plan = res[0] if res else None
            else:
                if not llm_providers.is_provider_configured(prov):
                    print(f"{prov}: chưa cấu hình key/model trong environments/.env")
                    break
                res = llm_providers.plan_with_openai_compatible(
                    prov, system_instruction=sys_inst, user_context=user_ctx, prompt=prompt,
                    workspace_id=f"bench_{time.time()}", parse_fn=chat_brain._parse_plan_from_text, error_out=err,
                )
                plan = res[0] if res else None
            dt = time.perf_counter() - t0
            a_ok, f_ok = _score(plan, exp_action, checks)
            rows.append((dt, plan is not None, a_ok, f_ok))
            got = plan.action if plan else err.get("code", "NONE")
            print(f"[{prov}] {dt:5.1f}s {'✓' if a_ok else '✗'} {'✓' if f_ok else '✗'}  {exp_action:18} <- {got:18} | {prompt}")
            time.sleep(args.gap)
        if rows:
            n = len(rows)
            lat = sorted(r[0] for r in rows)
            print(
                f"== {prov}: JSON hợp lệ {sum(r[1] for r in rows)}/{n}, đúng action {sum(r[2] for r in rows)}/{n}, "
                f"đúng trường {sum(r[3] for r in rows)}/{n}, độ trễ trung vị {lat[n // 2]:.1f}s, max {lat[-1]:.1f}s\n"
            )
    return 0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    os.environ.pop("PYTEST_CURRENT_TEST", None)
    _load_local_env()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("gemini", help="đo độ trễ / thinking của từng model Gemini")
    g.add_argument("--models", default="", help="danh sách model, mặc định 2 model flash đầu bảng")
    g.add_argument("--prompt", default=CASES[0][0])
    g.add_argument("--gap", type=float, default=7.0, help="giây nghỉ giữa các call (Free Tier 10 RPM)")
    b = sub.add_parser("bench", help="so sánh hiểu ý giữa các nhà cung cấp")
    b.add_argument("--providers", default="gemini,deepseek")
    b.add_argument("--limit", type=int, default=len(CASES))
    b.add_argument("--gap", type=float, default=7.0)
    args = ap.parse_args()
    return cmd_gemini(args) if args.cmd == "gemini" else cmd_bench(args)


if __name__ == "__main__":
    raise SystemExit(main())
