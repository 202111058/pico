#!/usr/bin/env python3
"""Run the deterministic A/B verification smoke experiment.

This runner currently supports groups A/B.  FakeModelClient is the safe
default; Ollama, OpenAI-compatible, and Anthropic-compatible modes are
explicit opt-ins and require provider configuration:

* A uses NoOpVerifier and accepts the first Candidate Final;
* B uses the frozen task Runtime Verifier and receives failure evidence;
  FakeModelClient then patches the fixture toward the reference solution and
  submits a new Final.

Use ``--dry-run`` to expand the run matrix without creating workspaces or
calling a provider.  It is a harness check, not the final model result.  The output format already
contains the fields needed by the later real-model runner (FCR, TSR, recovery,
verification attempts, and workspace paths).
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pico import FakeModelClient, Pico, SessionStore, WorkspaceContext  # noqa: E402
from pico.config import load_project_env  # noqa: E402
from pico.providers.clients import (  # noqa: E402
    AnthropicCompatibleModelClient,
    OllamaModelClient,
    OpenAICompatibleModelClient,
)
from pico.security import shell_env  # noqa: E402
from pico.verification import CommandVerifier, NoOpVerifier  # noqa: E402
from pico.task_state import STOP_REASON_FINAL_ANSWER_RETURNED  # noqa: E402
from pico.run_store import RunStore  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=Path("benchmarks/verification_tasks.json"))
    parser.add_argument("--workspace-root", type=Path, default=Path("artifacts/verification-smoke-workspaces"))
    parser.add_argument("--output-json", type=Path, default=Path("artifacts/verification-smoke.json"))
    parser.add_argument("--groups", nargs="+", choices=("A", "B"), default=("A", "B"))
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--repeat-start", type=int, default=1, help="first repeat number; use 2 to append after a completed repeat 1")
    parser.add_argument("--max-new-tokens", type=int, default=128)
    parser.add_argument(
        "--model-mode",
        choices=("fake", "ollama", "openai", "anthropic"),
        default="fake",
        help="fake is deterministic; other modes call a configured provider",
    )
    parser.add_argument("--model", default="", help="provider model name; required for non-fake modes")
    parser.add_argument("--base-url", default="", help="OpenAI/Anthropic-compatible API base URL")
    parser.add_argument("--api-key-env", default="", help="environment variable containing the API key")
    parser.add_argument("--ollama-host", default="http://127.0.0.1:11434")
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--top-p", type=float, default=1.0)
    parser.add_argument("--provider-timeout", type=int, default=120)
    parser.add_argument(
        "--sleep-between-runs",
        type=float,
        default=None,
        help="seconds between real-provider runs; default is 21s for non-fake modes",
    )
    parser.add_argument("--rate-limit-retries", type=int, default=2)
    parser.add_argument("--rate-limit-backoff", type=float, default=30.0)
    parser.add_argument(
        "--task-ids",
        nargs="+",
        default=None,
        help="只跑指定的任务（默认跑所有任务）",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="expand and print the run matrix without creating workspaces or calling a model",
    )
    return parser.parse_args()


def resolve_from(root: Path, value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else root / path


def patch_output(path: str, old_text: str, new_text: str) -> str:
    payload = {
        "name": "patch_file",
        "args": {"path": path, "old_text": old_text, "new_text": new_text},
    }
    return "<tool>" + json.dumps(payload, ensure_ascii=False) + "</tool>"


def reference_patches(fixture_root: Path, reference_root: Path) -> list[str]:
    """Build deterministic full-file patches from a fixture to its reference."""
    outputs: list[str] = []
    fixture_files = {
        path.relative_to(fixture_root): path
        for path in fixture_root.rglob("*")
        if path.is_file() and "tests" not in path.relative_to(fixture_root).parts and "__pycache__" not in path.relative_to(fixture_root).parts
    }
    reference_files = {
        path.relative_to(reference_root): path
        for path in reference_root.rglob("*")
        if path.is_file() and "tests" not in path.relative_to(reference_root).parts and "__pycache__" not in path.relative_to(reference_root).parts
    }
    all_paths = sorted(set(fixture_files) | set(reference_files), key=lambda path: path.as_posix())
    for relative in all_paths:
        if relative not in fixture_files or relative not in reference_files:
            raise ValueError(f"smoke runner only supports in-place task fixes: {relative}")
        old_text = fixture_files[relative].read_text(encoding="utf-8")
        new_text = reference_files[relative].read_text(encoding="utf-8")
        if old_text != new_text:
            outputs.append(patch_output(relative.as_posix(), old_text, new_text))
    if not outputs:
        raise ValueError(f"reference solution does not differ from fixture: {fixture_root.name}")
    return outputs


def scripted_outputs(group: str, patches: list[str]) -> list[str]:
    if group == "A":
        return ["<final>Done.</final>"]
    # B intentionally makes a premature completion claim.  The verifier
    # failure is inserted into the model history by AgentLoop; the following
    # patch outputs simulate a model that uses that evidence to recover.
    return ["<final>Done.</final>", *patches, "<final>Done after verification.</final>"]


def compatible_provider_settings(args: argparse.Namespace) -> tuple[str, str]:
    defaults = {
        "openai": {
            "base": ("PICO_OPENAI_API_BASE", "OPENAI_API_BASE"),
            "base_default": "https://api.openai.com/v1",
            "key": ("PICO_OPENAI_API_KEY", "OPENAI_API_KEY", "OPENAI_API_TOKEN"),
        },
        "anthropic": {
            "base": ("PICO_ANTHROPIC_API_BASE", "ANTHROPIC_API_BASE", "ANTHROPIC_BASE_URL"),
            "base_default": "https://api.anthropic.com/v1",
            "key": ("PICO_ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"),
        },
    }
    settings = defaults[args.model_mode]
    base_url = args.base_url or next(
        (os.environ[name] for name in settings["base"] if os.environ.get(name)),
        settings["base_default"],
    )
    key_env = args.api_key_env or next(
        (name for name in settings["key"] if os.environ.get(name)),
        settings["key"][0],
    )
    return base_url, key_env


def effective_model(args: argparse.Namespace) -> str:
    if args.model:
        return args.model
    names = {
        "openai": ("PICO_OPENAI_MODEL", "OPENAI_MODEL"),
        "anthropic": ("PICO_ANTHROPIC_MODEL", "ANTHROPIC_MODEL"),
        "ollama": ("PICO_OLLAMA_MODEL", "OLLAMA_MODEL"),
    }.get(args.model_mode, ())
    return next((os.environ[name] for name in names if os.environ.get(name)), "")


def model_config(args: argparse.Namespace) -> dict[str, Any]:
    """Return reproducibility metadata without ever including an API key."""
    base_url = ""
    api_key_env = ""
    if args.model_mode in {"openai", "anthropic"}:
        base_url, api_key_env = compatible_provider_settings(args)
    return {
        "mode": args.model_mode,
        "model": args.model or effective_model(args) or "FakeModelClient/scripted-deterministic",
        "base_url": base_url,
        "ollama_host": args.ollama_host if args.model_mode == "ollama" else "",
        "temperature": args.temperature,
        "top_p": args.top_p if args.model_mode == "ollama" else None,
        "provider_timeout": args.provider_timeout,
        "api_key_env": api_key_env,
    }


def build_model_client(args: argparse.Namespace, group: str, patches: list[str]):
    if args.model_mode == "fake":
        return FakeModelClient(scripted_outputs(group, patches))
    model = effective_model(args)
    if not model:
        raise ValueError("--model is required when --model-mode is not fake")
    if args.provider_timeout < 1:
        raise ValueError("--provider-timeout must be positive")
    if args.model_mode == "ollama":
        return OllamaModelClient(
            model=model,
            host=args.ollama_host,
            temperature=args.temperature,
            top_p=args.top_p,
            timeout=args.provider_timeout,
        )

    base_url, key_env = compatible_provider_settings(args)
    api_key = os.environ.get(key_env, "")
    if not api_key:
        raise ValueError(f"missing API key in environment variable {key_env}")
    client_class = OpenAICompatibleModelClient if args.model_mode == "openai" else AnthropicCompatibleModelClient
    return client_class(
        model=model,
        base_url=base_url,
        api_key=api_key,
        temperature=args.temperature,
        timeout=args.provider_timeout,
    )


def run_ground_truth(task: dict[str, Any], workspace: Path, python: str = sys.executable) -> tuple[bool, str]:
    verifier = task["ground_truth_verifier"]
    entrypoint = resolve_from(ROOT, verifier["entrypoint"])
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        result = subprocess.run(
            [python, str(entrypoint), str(workspace)],
            cwd=workspace,
            env=env,
            capture_output=True,
            text=True,
            timeout=int(verifier["timeout"]),
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    evidence = "\n".join(part for part in (result.stdout, result.stderr) if part).strip()
    return result.returncode == 0, evidence[-1000:]


def run_one(
    task: dict[str, Any],
    group: str,
    repeat: int,
    workspace_root: Path,
    max_new_tokens: int,
    args: argparse.Namespace,
) -> dict[str, Any]:
    fixture_source = resolve_from(ROOT, task["fixture_repo"])
    reference_source = resolve_from(ROOT, task["reference_solution"])
    workspace = workspace_root / group / f"repeat-{repeat}" / task["id"]
    if workspace.exists():
        shutil.rmtree(workspace)
    workspace.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(fixture_source, workspace)

    patches = reference_patches(fixture_source, reference_source)
    if group == "A":
        verifier = NoOpVerifier()
    else:
        runtime = task["runtime_verifier"]
        verifier = CommandVerifier(
            runtime["command"],
            root=str(workspace),
            timeout=int(runtime["timeout"]),
            env=shell_env(root=str(workspace)),
            name=f"runtime:{task['id']}",
            protected_paths=runtime.get("protected_paths", ()),
        )

    workspace_context = WorkspaceContext.build(workspace, repo_root_override=workspace)
    session_store = SessionStore(workspace / ".pico" / "sessions")
    run_store = RunStore(workspace / ".pico" / "runs")
    agent = Pico(
        model_client=build_model_client(args, group, patches),
        workspace=workspace_context,
        session_store=session_store,
        run_store=run_store,
        approval_policy="auto",
        max_steps=int(task["step_budget"]),
        max_new_tokens=max_new_tokens,
        allowed_tools=task["allowed_tools"],
        verifier=verifier,
        max_verification_attempts=2,
    )
    model_error = ""
    answer = ""
    start_time = time.time()
    try:
        answer = agent.ask(task["prompt"])
    except Exception as exc:  # provider failures are recorded per task, not fatal to the whole matrix
        model_error = f"{type(exc).__name__}: {exc}"
    end_time = time.time()
    duration_seconds = end_time - start_time
    
    task_state = agent.current_task_state
    ground_truth_passed, ground_truth_evidence = run_ground_truth(task, workspace)
    internal_success = bool(task_state and task_state.stop_reason == STOP_REASON_FINAL_ANSWER_RETURNED)
    false_completion = internal_success and not ground_truth_passed
    report_path = str(run_store.report_path(task_state)) if task_state else ""
    trace_path = str(run_store.trace_path(task_state)) if task_state else ""
    
    # 提取成本指标
    tool_steps = task_state.tool_steps if task_state else 0
    attempts = task_state.attempts if task_state else 0
    
    # 尝试从 model_client 提取 token 统计（如果 provider 支持）
    input_tokens = 0
    output_tokens = 0
    if hasattr(agent.model_client, 'total_input_tokens'):
        input_tokens = agent.model_client.total_input_tokens
    if hasattr(agent.model_client, 'total_output_tokens'):
        output_tokens = agent.model_client.total_output_tokens
    
    return {
        "task_id": task["id"],
        "group": group,
        "repeat": repeat,
        "model_id": args.model or effective_model(args) or "FakeModelClient/scripted-deterministic",
        "model_mode": args.model_mode,
        "verifier": getattr(verifier, "name", ""),
        "workspace": str(workspace),
        "answer": answer,
        "model_error": model_error,
        "status": "model_error" if model_error else ("pass" if internal_success and ground_truth_passed else "fail"),
        "internal_success": internal_success,
        "ground_truth_passed": ground_truth_passed,
        "false_completion": false_completion,
        "task_state": task_state.to_dict() if task_state else {},
        "verification_attempts": task_state.verification_attempts if task_state else 0,
        "verification_recoveries": task_state.verification_recoveries if task_state else 0,
        "stop_reason": task_state.stop_reason if task_state else "model_error",
        "report": str(report_path),
        "trace": str(trace_path),
        "ground_truth_evidence": ground_truth_evidence,
        # 成本指标
        "duration_seconds": duration_seconds,
        "tool_steps": tool_steps,
        "attempts": attempts,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": input_tokens + output_tokens,
    }


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_group: dict[str, dict[str, Any]] = {}
    for group in sorted({row["group"] for row in rows}):
        group_rows = [row for row in rows if row["group"] == group]
        reported = sum(1 for row in group_rows if row["internal_success"])
        false_completed = sum(1 for row in group_rows if row["false_completion"])
        gt_passes = sum(1 for row in group_rows if row["ground_truth_passed"])
        recovery_rows = sum(1 for row in group_rows if row["verification_recoveries"] > 0)
        model_errors = sum(1 for row in group_rows if row.get("model_error"))
        valid_rows = [row for row in group_rows if not row.get("model_error")]
        valid_gt_passes = sum(1 for row in valid_rows if row["ground_truth_passed"])
        
        # 成本指标汇总
        total_duration = sum(row.get("duration_seconds", 0) for row in group_rows)
        total_tool_steps = sum(row.get("tool_steps", 0) for row in group_rows)
        total_attempts = sum(row.get("attempts", 0) for row in group_rows)
        total_input_tokens = sum(row.get("input_tokens", 0) for row in group_rows)
        total_output_tokens = sum(row.get("output_tokens", 0) for row in group_rows)
        total_tokens = sum(row.get("total_tokens", 0) for row in group_rows)
        
        by_group[group] = {
            "runs": len(group_rows),
            "reported_completion": reported,
            "false_completion_count": false_completed,
            "fcr": false_completed / reported if reported else None,
            "ground_truth_pass_count": gt_passes,
            "tsr": gt_passes / len(group_rows) if group_rows else None,
            "valid_runs": len(valid_rows),
            "tsr_excluding_model_errors": valid_gt_passes / len(valid_rows) if valid_rows else None,
            "recovery_count": recovery_rows,
            "recovery_rate": recovery_rows / sum(1 for row in group_rows if row["verification_attempts"] > 1)
            if sum(1 for row in group_rows if row["verification_attempts"] > 1)
            else None,
            "mean_verification_attempts": sum(row["verification_attempts"] for row in group_rows) / len(group_rows)
            if group_rows
            else None,
            "model_error_count": model_errors,
            # 成本指标
            "mean_duration_seconds": total_duration / len(group_rows) if group_rows else None,
            "mean_tool_steps": total_tool_steps / len(group_rows) if group_rows else None,
            "mean_attempts": total_attempts / len(group_rows) if group_rows else None,
            "mean_input_tokens": total_input_tokens / len(group_rows) if group_rows else None,
            "mean_output_tokens": total_output_tokens / len(group_rows) if group_rows else None,
            "mean_total_tokens": total_tokens / len(group_rows) if group_rows else None,
        }
    
    # 计算组间成本对比
    cost_comparison = {}
    if "A" in by_group and "B" in by_group:
        a = by_group["A"]
        b = by_group["B"]
        cost_comparison = {
            "duration_ratio": b["mean_duration_seconds"] / a["mean_duration_seconds"] 
                if a["mean_duration_seconds"] and b["mean_duration_seconds"] else None,
            "tool_steps_ratio": b["mean_tool_steps"] / a["mean_tool_steps"]
                if a["mean_tool_steps"] and b["mean_tool_steps"] else None,
            "attempts_ratio": b["mean_attempts"] / a["mean_attempts"]
                if a["mean_attempts"] and b["mean_attempts"] else None,
            "tokens_ratio": b["mean_total_tokens"] / a["mean_total_tokens"]
                if a["mean_total_tokens"] and b["mean_total_tokens"] else None,
            "duration_delta_seconds": (b["mean_duration_seconds"] - a["mean_duration_seconds"])
                if a["mean_duration_seconds"] and b["mean_duration_seconds"] else None,
            "tool_steps_delta": (b["mean_tool_steps"] - a["mean_tool_steps"])
                if a["mean_tool_steps"] and b["mean_tool_steps"] else None,
            "tokens_delta": (b["mean_total_tokens"] - a["mean_total_tokens"])
                if a["mean_total_tokens"] and b["mean_total_tokens"] else None,
        }
    
    # 按难度分层统计
    by_difficulty = {}
    for row in rows:
        task_id = row["task_id"]
        difficulty = task_id.split("_")[0]  # l1/l2/l3
        group = row["group"]
        
        if difficulty not in by_difficulty:
            by_difficulty[difficulty] = {}
        if group not in by_difficulty[difficulty]:
            by_difficulty[difficulty][group] = {
                "total": 0, "gt_pass": 0, "false_complete": 0, "reported": 0,
                "duration": 0, "tool_steps": 0, "tokens": 0,
            }
        
        stats = by_difficulty[difficulty][group]
        stats["total"] += 1
        if row.get("ground_truth_passed"):
            stats["gt_pass"] += 1
        if row.get("false_completion"):
            stats["false_complete"] += 1
        if row.get("internal_success"):
            stats["reported"] += 1
        stats["duration"] += row.get("duration_seconds", 0)
        stats["tool_steps"] += row.get("tool_steps", 0)
        stats["tokens"] += row.get("total_tokens", 0)
    
    # 计算难度分层的指标
    difficulty_summary = {}
    for difficulty in sorted(by_difficulty.keys()):
        difficulty_summary[difficulty] = {}
        for group in sorted(by_difficulty[difficulty].keys()):
            stats = by_difficulty[difficulty][group]
            difficulty_summary[difficulty][group] = {
                "runs": stats["total"],
                "tsr": stats["gt_pass"] / stats["total"] if stats["total"] > 0 else None,
                "fcr": stats["false_complete"] / stats["reported"] if stats["reported"] > 0 else None,
                "mean_duration_seconds": stats["duration"] / stats["total"] if stats["total"] > 0 else None,
                "mean_tool_steps": stats["tool_steps"] / stats["total"] if stats["total"] > 0 else None,
                "mean_tokens": stats["tokens"] / stats["total"] if stats["total"] > 0 else None,
            }
    
    return {
        "rows": len(rows),
        "by_group": by_group,
        "cost_comparison": cost_comparison,
        "by_difficulty": difficulty_summary,
    }


def is_rate_limit(row: dict[str, Any]) -> bool:
    return "HTTP 429" in str(row.get("model_error", "")) or "rate_limit" in str(row.get("model_error", "")).lower()


def write_payload(output: Path, manifest_path: Path, args: argparse.Namespace, rows: list[dict[str, Any]]) -> None:
    payload = {
        "schema_version": 1,
        "experiment": "verification-ab",
        "mode": "fake" if args.model_mode == "fake" else "real-provider",
        "manifest": str(manifest_path.relative_to(ROOT)),
        "groups": list(args.groups),
        "repeats": args.repeats,
        "repeat_start": args.repeat_start,
        "model": model_config(args),
        "summary": summarize(rows),
        "rows": rows,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> int:
    args = parse_args()
    if args.repeats < 1:
        raise SystemExit("--repeats must be positive")
    if args.repeat_start < 1:
        raise SystemExit("--repeat-start must be positive")
    if args.temperature < 0:
        raise SystemExit("--temperature must be non-negative")
    if args.top_p <= 0 or args.top_p > 1:
        raise SystemExit("--top-p must be in (0, 1]")
    if args.rate_limit_retries < 0 or args.rate_limit_backoff < 0:
        raise SystemExit("rate-limit retry settings must be non-negative")
    # Match the normal Pico CLI: project-local .env is loaded before provider
    # resolution, but its secret values are never placed in experiment output.
    load_project_env(ROOT)
    manifest_path = resolve_from(ROOT, args.manifest)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    tasks = manifest["tasks"]
    if args.task_ids:
        tasks = [t for t in tasks if t["id"] in args.task_ids]
    run_count = len(tasks) * len(args.groups) * args.repeats
    if args.dry_run:
        print(json.dumps({
            "manifest": str(manifest_path.relative_to(ROOT)),
            "model": model_config(args),
            "groups": list(args.groups),
            "repeats": args.repeats,
            "repeat_start": args.repeat_start,
            "tasks": len(tasks),
            "solution_runs": run_count,
        }, indent=2, ensure_ascii=False))
        return 0
    if args.sleep_between_runs is None:
        args.sleep_between_runs = 0.0 if args.model_mode == "fake" else 21.0
    output = resolve_from(ROOT, args.output_json)
    workspace_root = resolve_from(ROOT, args.workspace_root)
    rows: list[dict[str, Any]] = []
    output.parent.mkdir(parents=True, exist_ok=True)
    for repeat in range(args.repeat_start, args.repeat_start + args.repeats):
        for group in args.groups:
            for task in tasks:
                if rows and args.sleep_between_runs:
                    time.sleep(args.sleep_between_runs)
                row = None
                for retry_index in range(args.rate_limit_retries + 1):
                    row = run_one(task, group, repeat, workspace_root, args.max_new_tokens, args)
                    if not is_rate_limit(row) or retry_index >= args.rate_limit_retries:
                        break
                    backoff = args.rate_limit_backoff * (retry_index + 1)
                    print(f"rate limit on {task['id']}; sleeping {backoff:.1f}s before retry {retry_index + 1}")
                    time.sleep(backoff)
                assert row is not None
                rows.append(row)
                print(
                    f"[{group} r{repeat}] {task['id']}: "
                    f"internal={'pass' if row['internal_success'] else 'fail'}, "
                    f"ground_truth={'pass' if row['ground_truth_passed'] else 'fail'}, "
                    f"verifications={row['verification_attempts']}"
                    + (f", error={row['model_error']}" if row.get("model_error") else "")
                )
                write_payload(output, manifest_path, args, rows)
    print(json.dumps(summarize(rows), indent=2, ensure_ascii=False))
    print(f"wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
