#!/usr/bin/env python3
"""Best-of-N + Verifier 实验：test-time scaling 算法。

核心思想：
1. 对同一个任务生成 N 个候选答案（通过多次采样，不同 temperature）
2. 用 Verifier 对每个候选答案验证
3. 选出最优候选（第一个通过的，或得分最高的）

指标：
- Pass@1：单次生成的通过率（Baseline）
- Pass@N：N 次生成中至少一次通过的比例
- Best-of-N 准确率：选中的候选真正通过 Ground Truth 的比例
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path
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
    parser.add_argument("--workspace-root", type=Path, default=Path("artifacts/best-of-n-workspaces"))
    parser.add_argument("--output-json", type=Path, default=Path("artifacts/best-of-n.json"))
    parser.add_argument("--n", type=int, default=5, help="Best-of-N 的 N 值（生成多少个候选）")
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
    parser.add_argument("--temperature-base", type=float, default=0.0, help="第一次采样的 temperature")
    parser.add_argument("--temperature-step", type=float, default=0.2, help="每次采样增加的 temperature")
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


def build_model_client(args: argparse.Namespace, temperature: float):
    """构建指定 temperature 的 model client。"""
    if args.model_mode == "fake":
        # FakeModelClient 不支持多次采样，返回 None 表示需要外部生成脚本
        return None
    
    load_project_env(ROOT)
    
    if args.model_mode == "ollama":
        return OllamaModelClient(
            model=args.model,
            host=args.ollama_host,
            temperature=temperature,
            top_p=args.top_p,
            timeout=args.provider_timeout,
        )
    
    # OpenAI / Anthropic 兼容接口
    if not args.model:
        raise ValueError("--model is required when --model-mode is not fake")
    if args.provider_timeout < 1:
        raise ValueError("--provider-timeout must be positive")
    
    # 获取 base_url 和 api_key
    if args.model_mode == "openai":
        base_url = args.base_url or os.environ.get("PICO_OPENAI_API_BASE") or os.environ.get("OPENAI_BASE_URL", "https://api.openai.com")
        api_key_env = args.api_key_env or "PICO_OPENAI_API_KEY"
        # 向后兼容：如果 PICO_ 前缀的没有，尝试不带前缀的
        if not os.environ.get(api_key_env):
            api_key_env = "OPENAI_API_KEY"
    else:  # anthropic
        base_url = args.base_url or os.environ.get("PICO_ANTHROPIC_API_BASE") or os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com")
        api_key_env = args.api_key_env or "PICO_ANTHROPIC_API_KEY"
        # 向后兼容：如果 PICO_ 前缀的没有，尝试不带前缀的
        if not os.environ.get(api_key_env):
            api_key_env = "ANTHROPIC_API_KEY"
    
    api_key = os.environ.get(api_key_env, "")
    if not api_key:
        raise ValueError(f"missing API key in environment variable {api_key_env}")
    
    client_class = OpenAICompatibleModelClient if args.model_mode == "openai" else AnthropicCompatibleModelClient
    return client_class(
        model=args.model,
        base_url=base_url,
        api_key=api_key,
        temperature=temperature,
        timeout=args.provider_timeout,
    )


def run_ground_truth(task: dict[str, Any], workspace: Path) -> tuple[bool, str]:
    """运行外部 Ground Truth 验证。"""
    import subprocess
    
    gt_config = task.get("ground_truth_verifier", {})
    if gt_config.get("kind") != "external_python":
        return False, "unsupported ground truth kind"
    
    entrypoint = resolve_from(ROOT, gt_config["entrypoint"])
    if not entrypoint.exists():
        return False, f"ground truth script not found: {entrypoint}"
    
    try:
        result = subprocess.run(
            ["python3", str(entrypoint), str(workspace)],
            capture_output=True,
            text=True,
            timeout=int(gt_config.get("timeout", 30)),
        )
        passed = result.returncode == 0
        evidence = result.stdout + "\n" + result.stderr if not passed else ""
        return passed, evidence.strip()
    except subprocess.TimeoutExpired:
        return False, "ground truth timeout"
    except Exception as exc:
        return False, f"ground truth error: {exc}"


def run_single_candidate(
    task: dict[str, Any],
    candidate_id: int,
    temperature: float,
    workspace_root: Path,
    args: argparse.Namespace,
) -> dict[str, Any]:
    """运行单个候选（一次采样）。"""
    fixture_source = resolve_from(ROOT, task["fixture_repo"])
    workspace = workspace_root / f"candidate-{candidate_id}" / task["id"]
    
    if workspace.exists():
        shutil.rmtree(workspace)
    workspace.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(fixture_source, workspace)
    
    # 构建 Runtime Verifier
    runtime = task["runtime_verifier"]
    verifier = CommandVerifier(
        runtime["command"],
        root=str(workspace),
        timeout=int(runtime["timeout"]),
        env=shell_env(root=str(workspace)),
        name=f"runtime:{task['id']}",
        protected_paths=runtime.get("protected_paths", ()),
    )
    
    # 构建 model client
    model_client = build_model_client(args, temperature)
    if model_client is None:
        # FakeModelClient 模式：需要外部提供脚本化输出
        raise NotImplementedError("FakeModelClient mode requires scripted outputs")
    
    workspace_context = WorkspaceContext.build(workspace, repo_root_override=workspace)
    session_store = SessionStore(workspace / ".pico" / "sessions")
    run_store = RunStore(workspace / ".pico" / "runs")
    
    agent = Pico(
        model_client=model_client,
        workspace=workspace_context,
        session_store=session_store,
        run_store=run_store,
        approval_policy="auto",
        max_steps=int(task["step_budget"]),
        max_new_tokens=args.max_new_tokens,
        allowed_tools=task["allowed_tools"],
        verifier=verifier,
        max_verification_attempts=1,  # Best-of-N 中每个候选只验证一次
    )
    
    model_error = ""
    answer = ""
    start_time = time.time()
    
    try:
        answer = agent.ask(task["prompt"])
    except Exception as exc:
        model_error = f"{type(exc).__name__}: {exc}"
    
    duration = time.time() - start_time
    task_state = agent.current_task_state
    
    # 内部验证结果
    internal_passed = bool(task_state and task_state.verification_status == "passed")
    
    # 外部 Ground Truth 验证
    ground_truth_passed, ground_truth_evidence = run_ground_truth(task, workspace)
    
    return {
        "candidate_id": candidate_id,
        "temperature": temperature,
        "task_id": task["id"],
        "workspace": str(workspace),
        "answer": answer,
        "model_error": model_error,
        "internal_passed": internal_passed,
        "ground_truth_passed": ground_truth_passed,
        "ground_truth_evidence": ground_truth_evidence,
        "duration_seconds": duration,
        "tool_steps": task_state.tool_steps if task_state else 0,
        "verification_attempts": task_state.verification_attempts if task_state else 0,
        "stop_reason": task_state.stop_reason if task_state else "model_error",
    }


def select_best_candidate(candidates: list[dict[str, Any]]) -> dict[str, Any] | None:
    """从 N 个候选中选出最优的。
    
    策略：只使用内部 Verifier 结果，不看 Ground Truth。
    这是"内部 Verifier 与 Ground Truth 必须独立"原则的要求。
    
    1. 优先选第一个通过内部验证的
    2. 如果都没通过内部验证，选第一个候选（不管结果如何）
    3. 如果没有候选，返回 None
    """
    # 优先选内部验证通过的
    for candidate in candidates:
        if candidate["internal_passed"]:
            return candidate
    
    # 如果没有内部验证通过的，选第一个候选
    # 注意：这里不看 Ground Truth，因为 Ground Truth 是独立的外部评分
    if candidates:
        return candidates[0]
    
    return None


def run_best_of_n_task(
    task: dict[str, Any],
    workspace_root: Path,
    args: argparse.Namespace,
) -> dict[str, Any]:
    """对单个任务运行 Best-of-N。"""
    n = args.n
    candidates = []
    
    for i in range(n):
        temperature = args.temperature_base + i * args.temperature_step
        print(f"  [{task['id']}] candidate {i+1}/{n} (temp={temperature:.1f})...", end=" ", flush=True)
        
        candidate = run_single_candidate(
            task=task,
            candidate_id=i,
            temperature=temperature,
            workspace_root=workspace_root,
            args=args,
        )
        candidates.append(candidate)
        
        status = "✓" if candidate["ground_truth_passed"] else "✗"
        print(f"{status} (internal={'✓' if candidate['internal_passed'] else '✗'}, gt={'✓' if candidate['ground_truth_passed'] else '✗'})")
        
        # 真实 provider 模式下限速
        if args.model_mode != "fake" and args.sleep_between_runs:
            time.sleep(args.sleep_between_runs)
    
    # 选出最优候选
    best = select_best_candidate(candidates)
    
    # 计算指标
    pass_at_1 = candidates[0]["ground_truth_passed"] if candidates else False
    pass_at_n = any(c["ground_truth_passed"] for c in candidates)
    best_of_n_correct = best["ground_truth_passed"] if best else False
    
    return {
        "task_id": task["id"],
        "difficulty": task.get("difficulty", ""),
        "n": n,
        "candidates": candidates,
        "best_candidate": best,
        "pass_at_1": pass_at_1,
        "pass_at_n": pass_at_n,
        "best_of_n_correct": best_of_n_correct,
        "num_internal_passed": sum(1 for c in candidates if c["internal_passed"]),
        "num_ground_truth_passed": sum(1 for c in candidates if c["ground_truth_passed"]),
    }


def summarize(results: list[dict[str, Any]]) -> dict[str, Any]:
    """汇总所有任务的 Best-of-N 结果。"""
    total_tasks = len(results)
    
    pass_at_1_count = sum(1 for r in results if r["pass_at_1"])
    pass_at_n_count = sum(1 for r in results if r["pass_at_n"])
    best_of_n_correct_count = sum(1 for r in results if r["best_of_n_correct"])
    
    # 按难度分层
    by_difficulty = {}
    for result in results:
        difficulty = result["difficulty"]
        if difficulty not in by_difficulty:
            by_difficulty[difficulty] = {
                "total": 0,
                "pass_at_1": 0,
                "pass_at_n": 0,
                "best_of_n_correct": 0,
            }
        
        by_difficulty[difficulty]["total"] += 1
        if result["pass_at_1"]:
            by_difficulty[difficulty]["pass_at_1"] += 1
        if result["pass_at_n"]:
            by_difficulty[difficulty]["pass_at_n"] += 1
        if result["best_of_n_correct"]:
            by_difficulty[difficulty]["best_of_n_correct"] += 1
    
    # 计算比率
    for difficulty in by_difficulty:
        stats = by_difficulty[difficulty]
        total = stats["total"]
        stats["pass_at_1_rate"] = stats["pass_at_1"] / total if total else 0
        stats["pass_at_n_rate"] = stats["pass_at_n"] / total if total else 0
        stats["best_of_n_accuracy"] = stats["best_of_n_correct"] / total if total else 0
    
    return {
        "total_tasks": total_tasks,
        "n": results[0]["n"] if results else 0,
        "pass_at_1_count": pass_at_1_count,
        "pass_at_1_rate": pass_at_1_count / total_tasks if total_tasks else 0,
        "pass_at_n_count": pass_at_n_count,
        "pass_at_n_rate": pass_at_n_count / total_tasks if total_tasks else 0,
        "best_of_n_correct_count": best_of_n_correct_count,
        "best_of_n_accuracy": best_of_n_correct_count / total_tasks if total_tasks else 0,
        "by_difficulty": by_difficulty,
    }


def main() -> int:
    args = parse_args()
    
    if args.n < 1:
        raise SystemExit("--n must be positive")
    if args.temperature_base < 0:
        raise SystemExit("--temperature-base must be non-negative")
    
    # 加载任务
    manifest_path = resolve_from(ROOT, args.manifest)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    tasks = manifest["tasks"]
    
    # 过滤任务
    if args.task_ids:
        tasks = [t for t in tasks if t["id"] in args.task_ids]
    
    if not tasks:
        raise SystemExit("no tasks to run")
    
    # 设置默认 sleep
    if args.sleep_between_runs is None:
        args.sleep_between_runs = 21.0 if args.model_mode != "fake" else 0.0
    
    # Dry run：只打印运行矩阵
    if args.dry_run:
        print(f"Would run {len(tasks)} tasks with N={args.n}")
        for task in tasks:
            print(f"  - {task['id']} ({task.get('difficulty', 'unknown')})")
        return 0
    
    # 运行 Best-of-N
    workspace_root = resolve_from(ROOT, args.workspace_root)
    results = []
    
    print(f"Running Best-of-{args.n} on {len(tasks)} tasks...")
    for task in tasks:
        print(f"\n[{task['id']}]")
        result = run_best_of_n_task(task, workspace_root, args)
        results.append(result)
        
        print(f"  Pass@1: {'✓' if result['pass_at_1'] else '✗'}")
        print(f"  Pass@{args.n}: {'✓' if result['pass_at_n'] else '✗'}")
        print(f"  Best-of-{args.n} correct: {'✓' if result['best_of_n_correct'] else '✗'}")
    
    # 汇总
    summary = summarize(results)
    
    # 写入结果
    output = resolve_from(ROOT, args.output_json)
    output.parent.mkdir(parents=True, exist_ok=True)
    
    payload = {
        "schema_version": 1,
        "experiment": "best-of-n",
        "n": args.n,
        "model": {
            "mode": args.model_mode,
            "model": args.model or "FakeModelClient",
            "temperature_base": args.temperature_base,
            "temperature_step": args.temperature_step,
            "top_p": args.top_p,
        },
        "summary": summary,
        "results": results,
    }
    
    output.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\nwrote {output}")
    
    # 打印摘要
    print("\n=== Summary ===")
    print(f"Pass@1: {summary['pass_at_1_count']}/{summary['total_tasks']} ({summary['pass_at_1_rate']:.1%})")
    print(f"Pass@{args.n}: {summary['pass_at_n_count']}/{summary['total_tasks']} ({summary['pass_at_n_rate']:.1%})")
    print(f"Best-of-{args.n} accuracy: {summary['best_of_n_correct_count']}/{summary['total_tasks']} ({summary['best_of_n_accuracy']:.1%})")
    
    print("\n=== By Difficulty ===")
    for difficulty in sorted(summary["by_difficulty"].keys()):
        stats = summary["by_difficulty"][difficulty]
        print(f"{difficulty.upper()}:")
        print(f"  Pass@1: {stats['pass_at_1']}/{stats['total']} ({stats['pass_at_1_rate']:.1%})")
        print(f"  Pass@{args.n}: {stats['pass_at_n']}/{stats['total']} ({stats['pass_at_n_rate']:.1%})")
        print(f"  Best-of-{args.n}: {stats['best_of_n_correct']}/{stats['total']} ({stats['best_of_n_accuracy']:.1%})")
    
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
