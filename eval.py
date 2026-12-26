import argparse
from datetime import datetime
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.error

from evals.humaneval_tasks import load_humaneval_tasks
from evals.polyglot_tasks import load_polyglot_tasks
from evals.repo_tasks import load_repo_tasks
from harness.context import ContextEngine
from harness.gateway import APIError, MODEL, URL
from harness.loop import MAX_STEPS, run_agent

RESULTS_DIR = Path(__file__).parent / "evals" / "results"


# Write all starter files for a task into a fresh temporary workspace.
def write_workspace(root: Path, files: dict[str, str]) -> None:
    for rel_path, content in files.items():
        path = root / rel_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


# Run the task's hidden grading script (and optional hidden test files) in a clean subprocess.
def grade_workspace(
    root: Path,
    grade_code: str,
    grade_files: dict[str, str] | None = None,
) -> tuple[bool, str]:
    if grade_files:
        write_workspace(root, grade_files)
    try:
        res = subprocess.run(
            [sys.executable, "-c", grade_code],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=15,
        )
        if res.returncode == 0:
            return True, ""
        err = (res.stderr or res.stdout).strip().splitlines()
        return False, err[-1] if err else f"exit_code={res.returncode}"
    except subprocess.TimeoutExpired:
        return False, "grader timed out"


# Execute one benchmark task through the real agent harness and grade it.
def run_task(task: dict, max_steps: int) -> tuple[dict, dict]:
    start = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="ness_eval_") as tmp:
        root = Path(tmp)
        write_workspace(root, task["files"])

        context = ContextEngine(cwd=str(root))
        context.add_user(task["prompt"])
        agent_stats = run_agent(
            context,
            cwd=str(root),
            auto_approve=True,
            sandbox=True,
            quiet=True,
            max_steps=max_steps,
        )
        passed, error = grade_workspace(
            root, task["grade_code"], task.get("grade_files")
        )

    result = {
        "id": task["id"],
        "suite": task["suite"],
        "passed": passed,
        "error": error,
        "steps": agent_stats["steps"],
        "tool_calls": agent_stats["tool_calls"],
        "peak_prompt_tokens": agent_stats["peak_prompt_tokens"],
        "total_tokens": agent_stats["total_tokens"],
        "seconds": round(time.perf_counter() - start, 2),
    }
    trace = {
        "id": task["id"],
        "passed": passed,
        "error": error,
        "messages": context.messages,
    }
    return result, trace


# Compute aggregate pass rate, token usage, steps, and duration for a list of results.
def summarize(rows: list[dict]) -> dict:
    n = len(rows)
    passed = sum(1 for r in rows if r["passed"])
    return {
        "total": n,
        "passed": passed,
        "pass_rate": round(100.0 * passed / n, 1) if n else 0.0,
        "avg_steps": round(sum(r["steps"] for r in rows) / n, 2) if n else 0.0,
        "avg_tools": round(sum(r["tool_calls"] for r in rows) / n, 2) if n else 0.0,
        "avg_peak_tokens": round(sum(r["peak_prompt_tokens"] for r in rows) / n) if n else 0,
        "max_peak_tokens": max((r["peak_prompt_tokens"] for r in rows), default=0),
        "total_tokens": sum(r["total_tokens"] for r in rows),
        "seconds": round(sum(r["seconds"] for r in rows), 1),
    }


def print_summary(report: dict) -> None:
    print("\n" + "=" * 74)
    print(f"SUMMARY  ({report['name']})")
    print("-" * 74)
    for label, stats in [*report["by_suite"].items(), ("OVERALL", report["overall"])]:
        print(
            f"  {label:<10} "
            f"{stats['passed']:>2}/{stats['total']:<2} ({stats['pass_rate']:5.1f}%)  │  "
            f"avg steps {stats['avg_steps']:4.1f}  │  "
            f"peak tok avg {stats['avg_peak_tokens']:>5} (max {stats['max_peak_tokens']:>5})  │  "
            f"{stats['seconds']:5.1f}s"
        )
    print("=" * 74)


def print_comparison(current: dict, baseline_name: str) -> None:
    base_path = RESULTS_DIR / f"{baseline_name}.json"
    if not base_path.exists():
        print(f"\nBaseline not found: {base_path}")
        return

    base = json.loads(base_path.read_text(encoding="utf-8"))
    b, c = base["overall"], current["overall"]
    print(f"\nCOMPARE vs '{baseline_name}'")
    print("-" * 74)
    print(
        f"  Pass rate:       {b['pass_rate']:5.1f}% -> {c['pass_rate']:5.1f}% "
        f"({c['pass_rate'] - b['pass_rate']:+5.1f}%)"
    )
    print(
        f"  Avg peak tokens: {b['avg_peak_tokens']:>5} -> {c['avg_peak_tokens']:>5} "
        f"({c['avg_peak_tokens'] - b['avg_peak_tokens']:+d})"
    )
    print(
        f"  Avg steps:       {b['avg_steps']:4.1f}  -> {c['avg_steps']:4.1f}  "
        f"({c['avg_steps'] - b['avg_steps']:+4.1f})"
    )

    # Show any tasks that flipped between pass and fail.
    base_map = {r["id"]: r["passed"] for r in base["tasks"]}
    flips = []
    for r in current["tasks"]:
        if r["id"] in base_map and base_map[r["id"]] != r["passed"]:
            arrow = "✗ -> ✓" if r["passed"] else "✓ -> ✗"
            flips.append(f"    {arrow}  {r['id']}")
    if flips:
        print("  Task flips:")
        print("\n".join(flips))


# Pretty-print saved traces for failed tasks (or a single task by ID).
def inspect_traces(run_name: str, task_id: str | None = None) -> None:
    trace_path = RESULTS_DIR / f"{run_name}_traces.json"
    if not trace_path.exists():
        print(f"Traces not found: {trace_path}")
        return

    traces = json.loads(trace_path.read_text(encoding="utf-8"))
    if task_id:
        selected = [t for t in traces if t["id"] == task_id]
    else:
        selected = [t for t in traces if not t["passed"]]

    if not selected:
        print("No matching traces to inspect.")
        return

    for t in selected:
        status = "PASS" if t["passed"] else f"FAIL ({t['error']})"
        print("\n" + "=" * 74)
        print(f"TRACE: {t['id']}  [{status}]")
        print("=" * 74)
        for msg in t["messages"]:
            role = msg.get("role", "?")
            if role == "system":
                continue
            if role == "user":
                print(f"\n[user]\n{msg.get('content', '')}")
            elif role == "assistant":
                if msg.get("content"):
                    print(f"\n[assistant]\n{msg['content']}")
                for call in msg.get("tool_calls") or []:
                    fn = call.get("function", {})
                    print(f"\n[tool_call] {fn.get('name')}({fn.get('arguments')})")
            elif role == "tool":
                body = (msg.get("content") or "").strip()
                if len(body) > 600:
                    body = body[:600] + "\n... (clipped in viewer)"
                print(f"\n[tool]\n{body}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark the Ness coding harness.")
    parser.add_argument(
        "--suite", choices=["all", "repo", "humaneval", "polyglot"], default="all"
    )
    parser.add_argument("--limit", type=int, default=None, help="Max tasks per suite.")
    parser.add_argument("--max-steps", type=int, default=MAX_STEPS)
    parser.add_argument("--name", default=None, help="Label for saving results JSON.")
    parser.add_argument("--compare", default=None, help="Baseline label to compare against.")
    parser.add_argument("--inspect", default=None, help="Inspect saved traces for a run label.")
    parser.add_argument("--task", default=None, help="Optional task ID filter for --inspect.")
    args = parser.parse_args()

    if args.inspect:
        inspect_traces(args.inspect, args.task)
        return

    # Load selected benchmark suites.
    tasks: list[dict] = []
    if args.suite in {"all", "repo"}:
        repo = load_repo_tasks()
        tasks.extend(repo[: args.limit] if args.limit else repo)
    if args.suite in {"all", "humaneval"}:
        he_count = args.limit or 10
        tasks.extend(load_humaneval_tasks(count=he_count))
    if args.suite in {"all", "polyglot"}:
        pg_limit = args.limit if args.suite == "polyglot" else (args.limit or 10)
        tasks.extend(load_polyglot_tasks(limit=pg_limit))

    run_name = args.name or datetime.now().strftime("run-%Y%m%d-%H%M%S")
    active_model = MODEL or "local (Qwen3-4B)"
    print(
        f"Running {len(tasks)} task(s) "
        f"[model={active_model}, suite={args.suite}, max_steps={args.max_steps}]...\n"
    )

    results: list[dict] = []
    traces: list[dict] = []
    for i, task in enumerate(tasks, 1):
        try:
            res, trace = run_task(task, max_steps=args.max_steps)
        except APIError as err:
            print(f"\n✗ API error: {err}\n  Check NESS_API_KEY and NESS_MODEL in .env")
            sys.exit(1)
        except urllib.error.URLError:
            print(f"\n✗ Could not reach {URL}. Start ./serve.sh or check NESS_API_URL in .env")
            sys.exit(1)

        results.append(res)
        traces.append(trace)
        mark = "✓" if res["passed"] else "✗"
        err = f"  ({res['error']})" if res["error"] else ""
        print(
            f"  [{i:>2}/{len(tasks)}] {mark} {res['id']:<24} "
            f"{res['steps']} steps · {res['tool_calls']} tools · "
            f"peak {res['peak_prompt_tokens']:>5} tok · {res['seconds']:4.1f}s{err}"
        )

    # Group stats by suite and save scorecard + full message traces.
    suites = sorted({r["suite"] for r in results})
    report = {
        "name": run_name,
        "model": active_model,
        "api_url": URL,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "overall": summarize(results),
        "by_suite": {s: summarize([r for r in results if r["suite"] == s]) for s in suites},
        "tasks": results,
    }

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = RESULTS_DIR / f"{run_name}.json"
    trace_path = RESULTS_DIR / f"{run_name}_traces.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    trace_path.write_text(json.dumps(traces, indent=2), encoding="utf-8")

    print_summary(report)
    print(f"\nSaved scorecard to: {out_path}")
    print(f"Saved traces to:    {trace_path}")
    if args.compare:
        print_comparison(report, args.compare)


if __name__ == "__main__":
    main()
