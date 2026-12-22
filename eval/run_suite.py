"""Sequential benchmark suite runner for cad-sentry-lab."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

load_dotenv()

import sentry_sdk

from agent.runner import TELEMETRY_TRACKER, init_agent_sentry, require_env, run_task
from eval.verify_stl import grade_stl


def _build_aggregate(results: list[dict[str, Any]]) -> dict[str, Any]:
    count = len(results)
    if count == 0:
        return {}

    passed_count = sum(1 for r in results if r["grade"]["passed"])
    watertight_count = sum(1 for r in results if r["grade"]["checks"]["is_watertight"])
    single_body_count = sum(1 for r in results if r["grade"]["checks"]["single_body"])
    bbox_ok_count = sum(1 for r in results if r["grade"]["checks"]["bbox_within_tolerance"])

    total_prompt = sum(r["usage"]["prompt_tokens"] for r in results)
    total_cached = sum(r["usage"]["cached_tokens"] for r in results)
    total_completion = sum(r["usage"]["completion_tokens"] for r in results)
    total_tokens = sum(r["usage"]["total_tokens"] for r in results)
    total_cost_usd = sum(r["usage"]["estimated_cost_usd"] for r in results)
    total_duration_s = sum(r["duration_s"] for r in results)
    total_tool_calls = sum(r["tool_calls"] for r in results)
    total_tool_errors = sum(r["tool_errors"] for r in results)
    total_tool_timeouts = sum(r.get("tool_timeouts", 0) for r in results)
    total_payload_chars = sum(r["tool_payload_chars"] for r in results)

    return {
        "tasks_total": count,
        "tasks_passed": passed_count,
        "pass_rate_pct": round((passed_count / count) * 100.0, 2),
        "watertight_count": watertight_count,
        "single_body_count": single_body_count,
        "bbox_ok_count": bbox_ok_count,
        "total_duration_s": round(total_duration_s, 3),
        "total_tool_calls": total_tool_calls,
        "total_tool_errors": total_tool_errors,
        "total_tool_timeouts": total_tool_timeouts,
        "total_tool_payload_chars": total_payload_chars,
        "total_prompt_tokens": total_prompt,
        "total_cached_tokens": total_cached,
        "cache_hit_pct": round((total_cached / total_prompt) * 100.0, 2) if total_prompt > 0 else 0.0,
        "total_completion_tokens": total_completion,
        "total_tokens": total_tokens,
        "estimated_cost_usd": round(total_cost_usd, 8),
    }


def _print_summary(report: dict[str, Any]) -> None:
    meta = report["meta"]
    agg = report["aggregate"]
    hook = report["sentry_cost_hook"]

    print(
        f"\n=== cad-sentry-lab Summary ({meta['mode']} | release={meta['release']} | "
        f"model={meta['model_id']}) ==="
    )
    header = (
        f"{'Task':<18} {'Pass':<5} {'WT':<4} {'B':<2} {'Vol(mm3)':>10} "
        f"{'BBox(mm)':<22} {'Tools':>5} {'Err':>4} {'TO':>3} {'Prompt':>7} {'Cached':>7} {'USD':>10} {'Time':>6}"
    )
    print(header)
    print("-" * len(header))
    for r in report["tasks"]:
        g = r["grade"]
        m = g["metrics"]
        u = r["usage"]
        bbox_str = "x".join(f"{x:g}" for x in m["sorted_bbox_mm"])
        print(
            f"{r['task_id']:<18} "
            f"{'PASS' if g['passed'] else 'FAIL':<5} "
            f"{'Y' if m['is_watertight'] else 'N':<4} "
            f"{m['body_count']:>2} "
            f"{m['volume_mm3']:>10.1f} "
            f"{bbox_str:<22} "
            f"{r['tool_calls']:>5} "
            f"{r['tool_errors']:>4} "
            f"{r.get('tool_timeouts', 0):>3} "
            f"{u['prompt_tokens']:>7} "
            f"{u['cached_tokens']:>7} "
            f"${u['estimated_cost_usd']:>9.6f} "
            f"{r['duration_s']:>5.1f}s"
        )
    print("-" * len(header))
    print(
        f"Aggregate: {agg.get('tasks_passed', 0)}/{agg.get('tasks_total', 0)} passed | "
        f"tokens={agg.get('total_tokens', 0)} (cached={agg.get('total_cached_tokens', 0)}, "
        f"{agg.get('cache_hit_pct', 0.0)}%) | cost=${agg.get('estimated_cost_usd', 0.0):.6f} | "
        f"duration={agg.get('total_duration_s', 0.0):.2f}s | "
        f"errs={agg.get('total_tool_errors', 0)} timeouts={agg.get('total_tool_timeouts', 0)}"
    )
    distinct_task_traces = len({r.get("trace_id") for r in report["tasks"] if r.get("trace_id")})
    print(
        f"Sentry before_send_span: spans={hook['span_count']} | "
        f"cost_spans={hook['gen_ai_cost_spans']} | "
        f"tool_spans_with_payload={hook.get('tool_spans_with_payload', 0)} "
        f"(max_out={hook.get('max_tool_output_bytes', 0)} B) | "
        f"hook_total_usd=${hook['total_usd_cost']:.6f} | "
        f"distinct_trace_ids={distinct_task_traces}/{len(report['tasks'])}"
    )


async def _async_main(args: argparse.Namespace) -> None:
    mode = (args.mode or os.getenv("AGENT_MODE", "v1")).strip().lower()
    if mode not in {"v1", "v2", "v3", "v4"}:
        raise ValueError(f"Unsupported mode={mode!r}; expected 'v1', 'v2', 'v3', or 'v4'.")

    default_releases = {
        "v1": "cad-agent@v1-baseline",
        "v2": "cad-agent@v2-fixed",
        "v3": "cad-agent@v3-unmasked",
        "v4": "cad-agent@v4-optimized",
    }
    default_release = default_releases[mode]
    release = os.getenv("SENTRY_RELEASE", default_release).strip()
    mcp_url = (args.mcp_url or os.getenv("MCP_URL", "http://127.0.0.1:8000/mcp")).strip()
    env = require_env("MODEL_ID", "LLM_BASE_URL", "LLM_API_KEY")
    model_id = env["MODEL_ID"]
    artifacts_dir = Path(args.artifacts_dir or os.getenv("ARTIFACTS_DIR", str(REPO_ROOT / "artifacts"))).resolve()
    tasks_path = Path(args.tasks_file).resolve()
    concurrency = args.concurrency if args.concurrency is not None else (5 if mode == "v4" else 1)
    concurrency = max(1, int(concurrency))

    all_tasks: list[dict[str, Any]] = json.loads(tasks_path.read_text(encoding="utf-8"))
    if args.task:
        tasks = [t for t in all_tasks if t["id"] == args.task]
        if not tasks:
            available = ", ".join(t["id"] for t in all_tasks)
            raise ValueError(f"Unknown task '{args.task}'. Available: {available}")
    else:
        tasks = all_tasks

    TELEMETRY_TRACKER.reset()
    init_agent_sentry(mode=mode, release=release)
    run_tag = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:6]

    mode_dir = artifacts_dir / mode
    mode_dir.mkdir(parents=True, exist_ok=True)

    suite_t0 = time.perf_counter()

    async def _run_and_grade(task: dict[str, Any]) -> dict[str, Any]:
        print(f"[run_suite] Running {task['id']} ({task['part_id']}) in mode={mode}...", flush=True)
        agent_result = await run_task(
            task=task,
            mode=mode,
            mcp_url=mcp_url,
            model_id=model_id,
            run_tag=run_tag,
            max_steps_per_turn=args.max_steps,
        )
        stl_path = mode_dir / f"{task['part_id']}.stl"
        grade = grade_stl(
            stl_path=stl_path,
            target_bbox_mm=task["target_bbox_mm"],
            tolerance_mm=float(task.get("tolerance_mm", 1.5)),
        )
        agent_result["target_bbox_mm"] = task["target_bbox_mm"]
        agent_result["failure_mode"] = task.get("failure_mode", "")
        agent_result["grade"] = grade

        print(
            f"[run_suite] Finished {task['id']}: passed={grade['passed']} "
            f"wt={grade['metrics']['is_watertight']} bodies={grade['metrics']['body_count']} "
            f"bbox={grade['metrics']['sorted_bbox_mm']} tools={agent_result['tool_calls']} "
            f"errs={agent_result['tool_errors']} time={agent_result['duration_s']}s",
            flush=True,
        )
        return agent_result

    if concurrency > 1 and len(tasks) > 1:
        sem = asyncio.Semaphore(concurrency)

        async def _bounded(task: dict[str, Any]) -> dict[str, Any]:
            async with sem:
                return await _run_and_grade(task)

        results = list(await asyncio.gather(*(_bounded(t) for t in tasks)))
    else:
        results = []
        for task in tasks:
            results.append(await _run_and_grade(task))

    wall_clock_duration_s = round(time.perf_counter() - suite_t0, 3)
    sentry_sdk.flush(timeout=10.0)

    aggregate = _build_aggregate(results)
    aggregate["wall_clock_duration_s"] = wall_clock_duration_s

    report = {
        "meta": {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "run_tag": run_tag,
            "mode": mode,
            "release": release,
            "model_id": model_id,
            "mcp_url": mcp_url,
            "concurrency": concurrency,
            "sentry_sdk_version": sentry_sdk.VERSION,
            "selected_tasks": [t["id"] for t in tasks],
        },
        "aggregate": aggregate,
        "sentry_cost_hook": TELEMETRY_TRACKER.snapshot(),
        "tasks": results,
    }

    report_path = mode_dir / "eval_report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    _print_summary(report)
    print(f"Wall-clock duration: {wall_clock_duration_s:.2f}s (concurrency={concurrency})")
    print(f"\nReport written to: {report_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run cad-sentry-lab CAD benchmark suite.")
    parser.add_argument("--task", default=None, help="Run only a single task ID (e.g. t1_l_bracket)")
    parser.add_argument("--mode", default=None, choices=["v1", "v2", "v3", "v4"], help="Override AGENT_MODE")
    parser.add_argument("--mcp-url", default=None, help="Override MCP_URL")
    parser.add_argument(
        "--tasks-file",
        default=str(REPO_ROOT / "benchmarks" / "tasks.json"),
        help="Path to tasks.json",
    )
    parser.add_argument("--artifacts-dir", default=None, help="Override ARTIFACTS_DIR")
    parser.add_argument("--max-steps", type=int, default=8, help="Max LLM steps per turn")
    parser.add_argument(
        "--concurrency",
        type=int,
        default=None,
        help="Max concurrent tasks (default: 1 for v1-v3, 5 for v4)",
    )
    args = parser.parse_args()
    asyncio.run(_async_main(args))


if __name__ == "__main__":
    main()
